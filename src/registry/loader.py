"""
AI System Registry Loader — reads the list of AI systems your organisation runs.

THE PROBLEM THIS SOLVES:
  A compliance check can only assess an AI system that it KNOWS about.
  Software cannot reliably guess which files in a repo are "an AI system".
  So we use a simple, honest rule:

      Every AI system must be DECLARED in a small YAML file.

  The folder  ai-systems/  is the REGISTRY. One file = one AI system.
  If a system is not in the registry, it is not assessed. That is why a
  team should make "add or update the registry file" part of every pull request
  that adds or changes an AI system.

WHAT ONE REGISTRY FILE LOOKS LIKE (see ai-systems/ for real examples):

    system_name: HR Resume Screening Tool
    owner: People Analytics team
    description: Ranks job candidates using resume text.
    use_cases: [employment-screening]      # what it is used FOR
    sectors: [employment]                  # which industry area it works in
    processes_biometrics: false
    targets_minors: false
    is_chatbot: false
    evidence:                              # PROOF for each ISO 42001 control
      has_sbom: evidence/hr/sbom.json      #   -> path to a real file in the repo
      has_human_oversight: evidence/hr/oversight.md
    drift:                                 # optional: production monitoring
      baseline_metrics: {accuracy: 0.88}
      current_metrics_file: metrics/hr-current.json

HOW "EVIDENCE" WORKS:
  Each evidence entry points to a file (or a non-empty folder) in this repo.
  The check passes only if that path REALLY EXISTS. Writing "true" is not
  enough, because a flag that anyone can set to true proves nothing.

SAFETY RULE FOR TAGS (fail closed):
  If you misspell a use-case tag, for example "employment-screning", the
  classifier would not recognise it and the system could look harmless
  (MINIMAL risk). To prevent this, an unknown tag is an ERROR.
  If your use case is genuinely not on the EU AI Act lists, write it with the
  prefix "other:", for example  "other:document-summarisation".
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List

import yaml

from src.eu_ai_act.risk_classifier import (
    HIGH_RISK_SECTORS,
    HIGH_RISK_USE_CASES,
    UNACCEPTABLE_USE_CASES,
)
from src.iso42001.controls_checker import ANNEX_A_CONTROLS


logger = logging.getLogger(__name__)


# The evidence keys we accept. They come straight from the ISO 42001 checker,
# so the registry and the checker can never disagree about the names.
VALID_EVIDENCE_KEYS = {ctrl["evidence_field"] for ctrl in ANNEX_A_CONTROLS}

# Tags we recognise without the "other:" prefix.
KNOWN_USE_CASES = HIGH_RISK_USE_CASES | UNACCEPTABLE_USE_CASES
KNOWN_SECTORS = HIGH_RISK_SECTORS

# Fields every registry file must contain.
REQUIRED_FIELDS = ["system_name", "owner", "use_cases", "sectors"]

# True/false fields. If missing, they default to false.
BOOLEAN_FIELDS = [
    "processes_biometrics",
    "targets_minors",
    "is_chatbot",
    "is_general_purpose",
]


class RegistryError(Exception):
    """Raised when a registry file is missing, unreadable, or invalid."""


@dataclass
class AISystemRecord:
    """One AI system, as declared in a registry file."""
    source_file: str                      # which registry file it came from
    system_name: str
    owner: str
    description: str
    use_cases: List[str]
    sectors: List[str]
    processes_biometrics: bool = False
    targets_minors: bool = False
    is_chatbot: bool = False
    is_general_purpose: bool = False
    evidence: Dict[str, str] = field(default_factory=dict)   # key -> file path
    drift: Dict[str, Any] = field(default_factory=dict)      # optional drift config


# ─── Validation helpers ───────────────────────────────────────────────────────

def _check_tags(tags: Any, known: set, field_name: str, where: str) -> List[str]:
    """Make sure every tag is a known tag or starts with 'other:'."""
    if not isinstance(tags, list):
        raise RegistryError(f"{where}: '{field_name}' must be a list, e.g. [a, b]")

    clean: List[str] = []
    for tag in tags:
        if not isinstance(tag, str) or not tag.strip():
            raise RegistryError(f"{where}: '{field_name}' contains an empty or non-text value")
        tag = tag.strip()
        if tag in known or tag.startswith("other:"):
            clean.append(tag)
        else:
            raise RegistryError(
                f"{where}: unknown {field_name} tag '{tag}'. "
                f"Use one of the known tags, or write it as 'other:{tag}' "
                f"if it is not on the EU AI Act lists."
            )
    return clean


def _parse_record(data: Any, path: Path) -> AISystemRecord:
    """Turn the raw YAML of one file into a checked AISystemRecord."""
    where = path.name

    if not isinstance(data, dict):
        raise RegistryError(f"{where}: the file must contain 'key: value' pairs")

    missing = [f for f in REQUIRED_FIELDS if f not in data]
    if missing:
        raise RegistryError(f"{where}: missing required field(s): {', '.join(missing)}")

    for name in ("system_name", "owner"):
        if not isinstance(data[name], str) or not data[name].strip():
            raise RegistryError(f"{where}: '{name}' must be non-empty text")

    flags: Dict[str, bool] = {}
    for name in BOOLEAN_FIELDS:
        value = data.get(name, False)
        if not isinstance(value, bool):
            raise RegistryError(f"{where}: '{name}' must be true or false")
        flags[name] = value

    evidence = data.get("evidence") or {}
    if not isinstance(evidence, dict):
        raise RegistryError(f"{where}: 'evidence' must be 'key: path' pairs")
    for key, value in evidence.items():
        if key not in VALID_EVIDENCE_KEYS:
            raise RegistryError(
                f"{where}: unknown evidence key '{key}'. "
                f"Valid keys: {', '.join(sorted(VALID_EVIDENCE_KEYS))}"
            )
        # A value of false/empty simply means "no evidence". Anything else
        # must be a path written as text.
        if value not in (None, False, "") and not isinstance(value, str):
            raise RegistryError(f"{where}: evidence '{key}' must be a file path (text)")

    drift = data.get("drift") or {}
    if not isinstance(drift, dict):
        raise RegistryError(f"{where}: 'drift' must be 'key: value' pairs")
    if drift:
        baseline = drift.get("baseline_metrics")
        if not isinstance(baseline, dict) or not baseline:
            raise RegistryError(f"{where}: drift.baseline_metrics must list at least one metric")
        if not drift.get("current_metrics_file"):
            raise RegistryError(f"{where}: drift.current_metrics_file is required with drift")

    return AISystemRecord(
        source_file=where,
        system_name=data["system_name"].strip(),
        owner=data["owner"].strip(),
        description=str(data.get("description", "")).strip(),
        use_cases=_check_tags(data["use_cases"], KNOWN_USE_CASES, "use_cases", where),
        sectors=_check_tags(data["sectors"], KNOWN_SECTORS, "sectors", where),
        evidence={k: v for k, v in evidence.items() if isinstance(v, str) and v.strip()},
        drift=drift,
        **flags,
    )


# ─── Public function ──────────────────────────────────────────────────────────

def load_registry(registry_dir: Path) -> List[AISystemRecord]:
    """
    Read every  *.yaml / *.yml  file in the registry folder.

    Returns one AISystemRecord per file, sorted by file name so that
    reports always come out in the same order.

    Raises RegistryError if the folder does not exist, if it holds no systems,
    or if ANY file is invalid. We stop on the first bad file on purpose:
    a half-checked registry could hide a risky system.
    """
    registry_dir = Path(registry_dir)
    if not registry_dir.is_dir():
        raise RegistryError(f"Registry folder not found: {registry_dir}")

    files = sorted(
        p for p in registry_dir.iterdir()
        if p.is_file() and p.suffix.lower() in (".yaml", ".yml")
    )
    # An empty registry must NOT pass quietly. "Nothing to check" and
    # "nothing was declared" look the same, and the second one is dangerous.
    if not files:
        raise RegistryError(
            f"No AI systems found in {registry_dir}. "
            f"Add one YAML file per AI system (see ai-systems/_template.yaml.example)."
        )

    records: List[AISystemRecord] = []
    seen_names: Dict[str, str] = {}

    for path in files:
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise RegistryError(f"{path.name}: not valid YAML ({exc})") from exc

        record = _parse_record(data, path)

        key = record.system_name.lower()
        if key in seen_names:
            raise RegistryError(
                f"{path.name}: system_name '{record.system_name}' is already "
                f"used in {seen_names[key]}"
            )
        seen_names[key] = path.name
        records.append(record)

    logger.info("Registry loaded | %d AI system(s) from %s", len(records), registry_dir)
    return records
