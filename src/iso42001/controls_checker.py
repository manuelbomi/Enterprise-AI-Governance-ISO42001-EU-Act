"""
ISO/IEC 42001 Controls Checker — verify Annex A controls are in place.

WHAT ISO/IEC 42001 IS:
  ISO 42001:2023 is the international standard for AI Management Systems (AIMS).
  It tells organisations HOW to govern AI responsibly throughout its lifecycle.
  It is structured like ISO 27001 (information security) but specific to AI.

  The standard has mandatory clauses (sections 4–10) and optional guidance
  controls in Annex A. This module automates checking the most important ones.

HOW CONTROLS WORK:
  Each control is a statement like:
    "The organisation shall maintain technical documentation for each AI system."

  To satisfy a control, you need EVIDENCE:
    - A document, a file, a log entry, or a process record that PROVES
      you have met the control requirement.

  This module takes a set of boolean flags (does evidence exist?) and
  generates a coverage report showing which controls are satisfied.

HOW TO USE:
  from src.iso42001.controls_checker import ISO42001ControlsChecker

  checker = ISO42001ControlsChecker()
  report = checker.check_all(
      system_name="HR Screening AI",
      has_risk_assessment=True,
      has_human_oversight=True,
      has_sbom=True,
      has_audit_logs=True,
      has_incident_response=False,  # GAP — will appear in report
  )
  print(f"Coverage: {report.coverage_pct}%")
  print(f"Gaps: {report.gaps}")
"""

import logging
from dataclasses import dataclass, field
from typing import List, Optional


logger = logging.getLogger(__name__)


# ─── ISO 42001 Annex A controls ───────────────────────────────────────────────
# This is a subset of the full control set, covering the most critical
# technical controls. For a complete AIMS audit, also check the management
# system clauses (Sections 4–10).

ANNEX_A_CONTROLS = [
    {
        "id": "A.4.2",
        "title": "AI resources",
        "description": "Document all software, data, and infrastructure resources used by the AI system.",
        "evidence_field": "has_sbom",
        "mandatory_for_high_risk": True,
    },
    {
        "id": "A.6.1",
        "title": "Risk assessment process",
        "description": "Conduct and document a formal AI risk assessment before deployment.",
        "evidence_field": "has_risk_assessment",
        "mandatory_for_high_risk": True,
    },
    {
        "id": "A.6.2.7",
        "title": "AI system technical documentation",
        "description": "Create and maintain technical documentation covering system design, purpose, and performance.",
        "evidence_field": "has_technical_docs",
        "mandatory_for_high_risk": True,
    },
    {
        "id": "A.8.3",
        "title": "AI system integration",
        "description": "Test the AI system in its target environment before deployment.",
        "evidence_field": "has_integration_tests",
        "mandatory_for_high_risk": True,
    },
    {
        "id": "A.9.3",
        "title": "AI system testing",
        "description": "Run systematic tests (including adversarial tests) before deployment.",
        "evidence_field": "has_adversarial_tests",
        "mandatory_for_high_risk": True,
    },
    {
        "id": "A.9.4",
        "title": "Operational monitoring",
        "description": "Monitor AI system performance, accuracy, and bias in production.",
        "evidence_field": "has_monitoring",
        "mandatory_for_high_risk": True,
    },
    {
        "id": "A.10.1",
        "title": "Third-party AI providers",
        "description": "Assess and document the risk of third-party AI components (models, APIs, datasets).",
        "evidence_field": "has_supplier_assessment",
        "mandatory_for_high_risk": True,
    },
    {
        "id": "A.6.1.3",
        "title": "Human oversight",
        "description": "Define and implement meaningful human oversight mechanisms.",
        "evidence_field": "has_human_oversight",
        "mandatory_for_high_risk": True,
    },
    {
        "id": "A.12.1",
        "title": "Incident management",
        "description": "Have a documented process for responding to AI incidents.",
        "evidence_field": "has_incident_response",
        "mandatory_for_high_risk": False,
    },
    {
        "id": "A.6.2.5",
        "title": "Audit trail",
        "description": "Maintain an audit trail of AI system decisions and actions.",
        "evidence_field": "has_audit_logs",
        "mandatory_for_high_risk": True,
    },
]


@dataclass
class ControlResult:
    """Result for one ISO 42001 control."""
    id: str
    title: str
    satisfied: bool
    mandatory: bool
    evidence_description: str = ""


@dataclass
class ComplianceReport:
    """
    Output of ISO42001ControlsChecker.check_all().
    """
    system_name: str
    eu_ai_act_tier: str
    total_controls: int
    satisfied_count: int
    gaps: List[str]              # Control IDs that are not satisfied
    satisfied: List[str]         # Control IDs that are satisfied
    mandatory_gaps: List[str]    # Mandatory controls that are missing
    control_results: List[ControlResult]
    coverage_pct: float = field(init=False)
    is_compliant: bool = field(init=False)

    def __post_init__(self):
        self.coverage_pct = round(self.satisfied_count / self.total_controls * 100, 1)
        # You are "compliant" only if all MANDATORY controls are satisfied
        self.is_compliant = len(self.mandatory_gaps) == 0


class ISO42001ControlsChecker:
    """
    Checks ISO/IEC 42001 Annex A technical controls.

    Call check_all() with boolean flags indicating whether each type of
    evidence exists for the AI system under review.

    Usage:
        checker = ISO42001ControlsChecker()
        report = checker.check_all(
            system_name="Loan Decision AI",
            eu_ai_act_tier="HIGH",
            has_sbom=True,
            has_risk_assessment=True,
            has_technical_docs=True,
            has_integration_tests=True,
            has_adversarial_tests=True,
            has_monitoring=True,
            has_supplier_assessment=False,  # GAP
            has_human_oversight=True,
            has_incident_response=False,    # GAP (but not mandatory)
            has_audit_logs=True,
        )
    """

    def check_all(
        self,
        system_name: str,
        eu_ai_act_tier: str = "MINIMAL",
        has_sbom: bool = False,
        has_risk_assessment: bool = False,
        has_technical_docs: bool = False,
        has_integration_tests: bool = False,
        has_adversarial_tests: bool = False,
        has_monitoring: bool = False,
        has_supplier_assessment: bool = False,
        has_human_oversight: bool = False,
        has_incident_response: bool = False,
        has_audit_logs: bool = False,
    ) -> ComplianceReport:
        """
        Check all Annex A controls.

        Args:
            system_name           — name of the AI system
            eu_ai_act_tier        — the system's EU AI Act risk tier
                                    ("HIGH", "LIMITED", "MINIMAL", "UNACCEPTABLE")
            has_*                 — boolean flags, one per control type
        """
        evidence = {
            "has_sbom": has_sbom,
            "has_risk_assessment": has_risk_assessment,
            "has_technical_docs": has_technical_docs,
            "has_integration_tests": has_integration_tests,
            "has_adversarial_tests": has_adversarial_tests,
            "has_monitoring": has_monitoring,
            "has_supplier_assessment": has_supplier_assessment,
            "has_human_oversight": has_human_oversight,
            "has_incident_response": has_incident_response,
            "has_audit_logs": has_audit_logs,
        }

        is_high_risk = eu_ai_act_tier == "HIGH"
        results: List[ControlResult] = []
        gaps = []
        satisfied = []
        mandatory_gaps = []

        for ctrl in ANNEX_A_CONTROLS:
            field_name = ctrl["evidence_field"]
            has_evidence = evidence.get(field_name, False)
            # For HIGH risk systems, all "mandatory_for_high_risk" controls apply
            mandatory = ctrl["mandatory_for_high_risk"] and is_high_risk

            cr = ControlResult(
                id=ctrl["id"],
                title=ctrl["title"],
                satisfied=has_evidence,
                mandatory=mandatory,
            )
            results.append(cr)

            if has_evidence:
                satisfied.append(ctrl["id"])
                logger.debug("Control %s: SATISFIED", ctrl["id"])
            else:
                gaps.append(ctrl["id"])
                logger.warning(
                    "Control %s (%s): GAP%s",
                    ctrl["id"], ctrl["title"],
                    " [MANDATORY]" if mandatory else ""
                )
                if mandatory:
                    mandatory_gaps.append(ctrl["id"])

        return ComplianceReport(
            system_name=system_name,
            eu_ai_act_tier=eu_ai_act_tier,
            total_controls=len(ANNEX_A_CONTROLS),
            satisfied_count=len(satisfied),
            gaps=gaps,
            satisfied=satisfied,
            mandatory_gaps=mandatory_gaps,
            control_results=results,
        )
