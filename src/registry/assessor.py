"""
Assessor — runs ALL governance checks on every AI system in the registry.

THIS IS THE "LOOP". For each registered AI system it does four things:

  1. CLASSIFY   Which EU AI Act risk tier is it?      (risk_classifier.py)
  2. CHECK      Which ISO 42001 controls have        (controls_checker.py)
                real evidence files?
  3. WATCH      Has the model drifted in production? (drift_detector.py)
  4. DECIDE     PASS, WARN or FAIL?

THE DECISION RULES (kept deliberately simple):

  FAIL  - the system is PROHIBITED (UNACCEPTABLE tier), or
        - a HIGH-risk system is missing a MANDATORY ISO 42001 control, or
        - CRITICAL drift was found (bias drift, or 3+ metrics drifting), or
        - a HIGH-risk system has drift monitoring set up but its metrics
          cannot be read (we do not trust a system we cannot see).
  WARN  - something needs a human to look at it, but it does not block:
          a missing non-mandatory control, a WARNING-level drift, an evidence
          path that does not exist, or a HIGH-risk system with no drift setup.
  PASS  - nothing to report.

  If any system is FAIL, the whole run fails (exit code 1) and the CI gate
  blocks the merge or deploy.

IMPORTANT LIMIT:
  This code checks what has been DECLARED in the registry. It cannot find an
  AI system that nobody registered, and it cannot judge whether an evidence
  file is any good - only that it exists. A human must still review the
  evidence and sign off. See "What this does NOT do" in the README.
"""

import json
import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.eu_ai_act.risk_classifier import EUAIActClassifier
from src.iso42001.controls_checker import ISO42001ControlsChecker
from src.model_risk.drift_detector import DriftDetector
from src.registry.loader import AISystemRecord


logger = logging.getLogger(__name__)

PASS, WARN, FAIL = "PASS", "WARN", "FAIL"


# ─── Result objects ───────────────────────────────────────────────────────────

@dataclass
class SystemAssessment:
    """Everything we learned about ONE AI system."""
    system_name: str
    owner: str
    source_file: str
    status: str = PASS                       # PASS | WARN | FAIL
    tier: str = ""                           # EU AI Act tier
    may_deploy: bool = True
    tier_reasons: List[str] = field(default_factory=list)
    obligations: List[str] = field(default_factory=list)
    iso_coverage_pct: Optional[float] = None
    iso_gaps: List[str] = field(default_factory=list)
    iso_mandatory_gaps: List[str] = field(default_factory=list)
    evidence_problems: List[str] = field(default_factory=list)
    drift_status: str = "NOT_CONFIGURED"     # OK | WARNING | CRITICAL | NOT_CONFIGURED | UNREADABLE
    drift_summary: str = ""
    failures: List[str] = field(default_factory=list)   # why it FAILED
    warnings: List[str] = field(default_factory=list)   # why it got a WARN


# ─── Step 2 helper: turn evidence file paths into true/false ──────────────────

def _evidence_exists(path_text: str, repo_root: Path) -> Optional[str]:
    """
    Check one evidence path.
    Returns None if the evidence is fine, or a short text explaining the problem.
    """
    repo_root = repo_root.resolve()
    target = (repo_root / path_text).resolve()

    # Safety: an evidence path must stay INSIDE the repo. Otherwise a registry
    # entry like "../../etc/passwd" could "prove" a control with a file that
    # has nothing to do with this project.
    if repo_root != target and repo_root not in target.parents:
        return f"path '{path_text}' points outside the repository"
    if not target.exists():
        return f"file not found: {path_text}"
    if target.is_file() and target.stat().st_size == 0:
        return f"file is empty: {path_text}"
    if target.is_dir() and not any(target.iterdir()):
        return f"folder is empty: {path_text}"
    return None


# ─── Step 3 helper: drift check ───────────────────────────────────────────────

def _run_drift(record: AISystemRecord, repo_root: Path, result: SystemAssessment) -> None:
    """Compare current production metrics with the baseline. Fills in `result`."""
    if not record.drift:
        result.drift_status = "NOT_CONFIGURED"
        result.drift_summary = "No drift monitoring is configured for this system."
        return

    metrics_path = (repo_root / record.drift["current_metrics_file"]).resolve()
    try:
        if repo_root.resolve() not in metrics_path.parents:
            raise ValueError("metrics file is outside the repository")
        current = json.loads(metrics_path.read_text(encoding="utf-8"))
        if not isinstance(current, dict):
            raise ValueError("metrics file must be a JSON object")
    except (OSError, ValueError) as exc:
        # Monitoring is set up but we cannot read the numbers. That is a
        # monitoring failure, and we should not hide it.
        result.drift_status = "UNREADABLE"
        result.drift_summary = f"Cannot read current metrics: {exc}"
        return

    detector = DriftDetector(
        model_name=record.system_name,
        baseline_metrics=record.drift["baseline_metrics"],
        thresholds=record.drift.get("thresholds"),
    )
    alert = detector.check(current)
    result.drift_summary = alert.to_summary()
    result.drift_status = {"NONE": "OK"}.get(alert.severity, alert.severity)


# ─── Main function: assess ONE system ─────────────────────────────────────────

def assess_system(record: AISystemRecord, repo_root: Path) -> SystemAssessment:
    """Run steps 1-4 for one registered AI system."""
    repo_root = Path(repo_root)
    result = SystemAssessment(
        system_name=record.system_name,
        owner=record.owner,
        source_file=record.source_file,
    )

    # ── Step 1: EU AI Act classification ──────────────────────────────────────
    classification = EUAIActClassifier().classify(
        system_name=record.system_name,
        description=record.description,
        use_cases=record.use_cases,
        sectors=record.sectors,
        processes_biometrics=record.processes_biometrics,
        targets_minors=record.targets_minors,
        is_chatbot=record.is_chatbot,
        is_general_purpose=record.is_general_purpose,
    )
    result.tier = classification.tier
    result.may_deploy = classification.may_deploy
    result.tier_reasons = classification.reasons
    result.obligations = classification.obligations

    # A prohibited system stops here. There is no point scoring controls for
    # something that must not be deployed at all.
    if not classification.may_deploy:
        result.failures.append("System is PROHIBITED under EU AI Act Article 5.")
        result.status = FAIL
        return result

    # ── Step 2: ISO 42001 controls, based on REAL evidence files ──────────────
    evidence_flags: Dict[str, bool] = {}
    for key, path_text in record.evidence.items():
        problem = _evidence_exists(path_text, repo_root)
        if problem:
            result.evidence_problems.append(f"{key}: {problem}")
        evidence_flags[key] = problem is None   # True only if the file is really there

    report = ISO42001ControlsChecker().check_all(
        system_name=record.system_name,
        eu_ai_act_tier=classification.tier,
        **evidence_flags,
    )
    result.iso_coverage_pct = report.coverage_pct
    result.iso_gaps = report.gaps
    result.iso_mandatory_gaps = report.mandatory_gaps

    # ── Step 3: drift ─────────────────────────────────────────────────────────
    _run_drift(record, repo_root, result)

    # ── Step 4: decide ────────────────────────────────────────────────────────
    is_high = classification.tier == "HIGH"

    if result.iso_mandatory_gaps:
        result.failures.append(
            f"Missing MANDATORY ISO 42001 control(s) for a HIGH-risk system: "
            f"{', '.join(result.iso_mandatory_gaps)}"
        )
    elif result.iso_gaps:
        result.warnings.append(f"ISO 42001 control(s) without evidence: {', '.join(result.iso_gaps)}")

    for problem in result.evidence_problems:
        result.warnings.append(f"Evidence problem - {problem}")

    if result.drift_status == "CRITICAL":
        result.failures.append("CRITICAL model drift detected (see drift summary).")
    elif result.drift_status == "WARNING":
        result.warnings.append("Model drift detected - review before the next release.")
    elif result.drift_status == "UNREADABLE":
        message = f"Drift monitoring is set up but unreadable. {result.drift_summary}"
        (result.failures if is_high else result.warnings).append(message)
    elif result.drift_status == "NOT_CONFIGURED" and is_high:
        result.warnings.append("HIGH-risk system has no drift monitoring configured.")

    result.status = FAIL if result.failures else (WARN if result.warnings else PASS)
    return result


# ─── Assess ALL systems ───────────────────────────────────────────────────────

def assess_registry(records: List[AISystemRecord], repo_root: Path) -> List[SystemAssessment]:
    """Assess every registered system. One system's problem never hides another's."""
    return [assess_system(r, repo_root) for r in records]


def overall_status(results: List[SystemAssessment]) -> str:
    """The worst status of any system: FAIL beats WARN beats PASS."""
    if any(r.status == FAIL for r in results):
        return FAIL
    if any(r.status == WARN for r in results):
        return WARN
    return PASS


# ─── Reports ──────────────────────────────────────────────────────────────────

def _slug(text: str) -> str:
    """'HR Resume Screening Tool' -> 'hr-resume-screening-tool' (safe file name)."""
    return "".join(c.lower() if c.isalnum() else "-" for c in text).strip("-")


def to_markdown(results: List[SystemAssessment]) -> str:
    """A short, readable summary. GitHub shows this on the run page."""
    icon = {PASS: "PASS", WARN: "WARN", FAIL: "FAIL"}
    lines = [
        "# AI Governance Report",
        "",
        f"**Overall result: {icon[overall_status(results)]}**  -  {len(results)} AI system(s) assessed",
        "",
        "| AI system | Owner | EU AI Act tier | ISO 42001 coverage | Drift | Result |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        coverage = "n/a" if r.iso_coverage_pct is None else f"{r.iso_coverage_pct}%"
        lines.append(
            f"| {r.system_name} | {r.owner} | {r.tier} | {coverage} | {r.drift_status} | **{icon[r.status]}** |"
        )

    for r in results:
        if r.failures or r.warnings:
            lines += ["", f"## {r.system_name}"]
            lines += [f"- FAIL: {t}" for t in r.failures]
            lines += [f"- WARN: {t}" for t in r.warnings]
    return "\n".join(lines) + "\n"


def write_reports(results: List[SystemAssessment], output_dir: Path) -> None:
    """
    Write the evidence files an auditor can keep:
      <output_dir>/<system>.json       full detail for each system
      <output_dir>/summary.json        all systems together
      <output_dir>/summary.md          the readable table
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    for r in results:
        (output_dir / f"{_slug(r.system_name)}.json").write_text(
            json.dumps(asdict(r), indent=2), encoding="utf-8"
        )

    summary: Dict[str, Any] = {
        "overall_status": overall_status(results),
        "systems_assessed": len(results),
        "systems": [
            {"system_name": r.system_name, "tier": r.tier, "status": r.status}
            for r in results
        ],
    }
    (output_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (output_dir / "summary.md").write_text(to_markdown(results), encoding="utf-8")
