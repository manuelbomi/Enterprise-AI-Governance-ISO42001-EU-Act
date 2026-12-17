"""
EU AI Act Risk Classifier — determines which risk tier an AI system falls into.

WHAT THE EU AI ACT IS:
  The EU AI Act (Regulation 2024/1689) is the world's first comprehensive AI law.
  It became fully applicable in 2026 and applies to any company that SELLS or
  USES AI systems in the EU, even if they are based outside Europe.

  The Act classifies AI systems into four risk tiers:
    1. UNACCEPTABLE — Banned outright (e.g. real-time biometric surveillance,
                       social scoring by governments)
    2. HIGH          — Permitted but with strict obligations (e.g. AI used in
                       hiring, credit decisions, law enforcement, education)
    3. LIMITED       — Lower obligations (e.g. chatbots — just tell users it's AI)
    4. MINIMAL       — No special obligations (e.g. spam filter, game AI)

WHY THIS MODULE EXISTS:
  Instead of guessing which tier applies, this module implements the EU AI Act's
  classification logic as code. You describe your AI system, it tells you the tier
  and what you must do.

ISO/IEC 42001:  Annex A.6.1 — Risk assessment
EU AI Act:      Articles 6–8, Annex III (High-risk AI systems list)

HOW TO USE:
  from src.eu_ai_act.risk_classifier import EUAIActClassifier
  clf = EUAIActClassifier()
  result = clf.classify(
      system_name="Resume Ranker",
      use_cases=["employment-screening"],
      sectors=["employment"],
  )
  print(result.tier)        # → "HIGH"
  print(result.obligations) # → list of what you must do
"""

import logging
from dataclasses import dataclass, field
from typing import List, Optional


logger = logging.getLogger(__name__)


# ─── EU AI Act Annex III — High-risk AI use cases ─────────────────────────────
# This list comes directly from Annex III of the EU AI Act.
# If your AI system falls into ANY of these categories, it is HIGH risk.
HIGH_RISK_USE_CASES = {
    # Biometric systems
    "biometric-identification",
    "biometric-verification",
    "emotion-recognition",
    # Critical infrastructure
    "critical-infrastructure-management",
    "water-management",
    "power-grid-management",
    # Education
    "student-assessment",
    "education-access-decisions",
    # Employment
    "employment-screening",           # e.g. CV ranking, interview scoring
    "employment-decisions",           # hiring, promotion, termination
    "work-monitoring",                # tracking employee performance
    # Essential services and benefits
    "credit-scoring",
    "insurance-risk-assessment",
    "social-benefit-decisions",
    "emergency-services-dispatch",
    # Law enforcement
    "crime-prediction",
    "evidence-assessment",
    "polygraph-equivalent",
    "criminal-risk-scoring",
    # Border control
    "border-control",
    "visa-assessment",
    "asylum-decisions",
    # Justice and democracy
    "judicial-decision-support",
    "democratic-process",
    # Safety components
    "safety-critical-systems",        # AI in cars, medical devices, aircraft
}

# EU AI Act Article 5 — Absolutely prohibited AI practices
UNACCEPTABLE_USE_CASES = {
    "social-scoring",                 # Government scoring citizens
    "real-time-biometric-surveillance",  # Mass surveillance in public spaces
    "subliminal-manipulation",        # AI that manipulates below conscious awareness
    "vulnerability-exploitation",     # Targeting vulnerable groups (children, disabilities)
    "predictive-policing-individual", # Predicting individual crime before any act
}

# High-risk sectors from EU AI Act Annex III
HIGH_RISK_SECTORS = {
    "employment", "education", "credit", "insurance",
    "social-benefits", "law-enforcement", "border-control",
    "justice", "healthcare", "critical-infrastructure",
}


# ─── Data classes ─────────────────────────────────────────────────────────────

@dataclass
class ClassificationResult:
    """
    The output of EUAIActClassifier.classify().

    Fields:
      tier          — "UNACCEPTABLE" | "HIGH" | "LIMITED" | "MINIMAL"
      reasons       — Why this tier was assigned (references to the Act)
      obligations   — What the developer/deployer must do
      may_deploy    — False if the system is banned
    """
    system_name: str
    tier: str
    reasons: List[str]
    obligations: List[str]
    may_deploy: bool


# ─── Obligations per tier ─────────────────────────────────────────────────────
# These are simplified versions of the actual legal obligations.
# For the full text, see EU AI Act Articles 9–15 and 26–29.

TIER_OBLIGATIONS = {
    "UNACCEPTABLE": [
        "STOP: This AI system is prohibited under EU AI Act Article 5.",
        "Remove this system from service immediately.",
        "Contact legal counsel before any further deployment.",
    ],
    "HIGH": [
        "Conduct and document a conformity assessment (Art. 9–15)",
        "Register in the EU AI database before deployment",
        "Implement a risk management system (Art. 9)",
        "Use only high-quality training data with bias checks (Art. 10)",
        "Create and maintain technical documentation (Art. 11)",
        "Implement logging and audit trails (Art. 12)",
        "Provide transparency information to users (Art. 13)",
        "Ensure meaningful human oversight capability (Art. 14)",
        "Meet accuracy, robustness, and cybersecurity standards (Art. 15)",
        "Conduct post-market monitoring (Art. 61)",
        "Report serious incidents within 15 days (Art. 73)",
    ],
    "LIMITED": [
        "Inform users they are interacting with an AI system (Art. 50)",
        "If generating synthetic content: add watermarks or disclosures",
        "If generating deepfakes: label them as AI-generated",
    ],
    "MINIMAL": [
        "No mandatory obligations under the EU AI Act",
        "Consider voluntary adherence to GPAI Code of Practice",
    ],
}


class EUAIActClassifier:
    """
    Classifies an AI system according to the EU AI Act risk framework.

    Usage:
        clf = EUAIActClassifier()
        result = clf.classify(
            system_name="Loan Decision AI",
            description="Automatically approves or rejects loan applications",
            use_cases=["credit-scoring"],
            sectors=["credit"],
        )
        print(result.tier)  # → "HIGH"
    """

    def classify(
        self,
        system_name: str,
        description: str = "",
        use_cases: Optional[List[str]] = None,
        sectors: Optional[List[str]] = None,
        processes_biometrics: bool = False,
        targets_minors: bool = False,
        is_chatbot: bool = False,
        is_general_purpose: bool = False,
    ) -> ClassificationResult:
        """
        Determine the EU AI Act risk tier for an AI system.

        Args:
            system_name           — human-readable name of the system
            description           — brief description of what it does
            use_cases             — list of use-case tags (from HIGH_RISK_USE_CASES)
            sectors               — list of sector tags (from HIGH_RISK_SECTORS)
            processes_biometrics  — does it process biometric data?
            targets_minors        — does it specifically target children?
            is_chatbot            — is it primarily a conversational AI?
            is_general_purpose    — is it a general-purpose AI (GPT-style)?
        """
        use_cases = use_cases or []
        sectors = sectors or []
        reasons: List[str] = []

        # ── Step 1: Check for unacceptable uses ───────────────────────────────
        # This is the first check — unacceptable use = do not deploy, full stop.
        matched_banned = set(use_cases) & UNACCEPTABLE_USE_CASES
        if matched_banned:
            reasons.append(
                f"System falls under prohibited AI practices (Art. 5): {matched_banned}"
            )
            if targets_minors:
                reasons.append("Additional concern: system targets minors")
            return ClassificationResult(
                system_name=system_name,
                tier="UNACCEPTABLE",
                reasons=reasons,
                obligations=TIER_OBLIGATIONS["UNACCEPTABLE"],
                may_deploy=False,
            )

        # ── Step 2: Check for high-risk use cases (Annex III) ─────────────────
        matched_high_uc = set(use_cases) & HIGH_RISK_USE_CASES
        matched_high_sec = set(sectors) & HIGH_RISK_SECTORS

        if matched_high_uc:
            reasons.append(
                f"Use case matches EU AI Act Annex III high-risk list: {matched_high_uc}"
            )
        if matched_high_sec:
            reasons.append(
                f"Sector matches EU AI Act high-risk sectors: {matched_high_sec}"
            )
        if processes_biometrics:
            reasons.append("System processes biometric data (Art. 6 high-risk indicator)")
        if targets_minors:
            reasons.append("System targets minors (vulnerability exploitation risk)")

        if matched_high_uc or matched_high_sec or processes_biometrics or targets_minors:
            logger.warning(
                "HIGH RISK classification | system=%s | reasons=%s",
                system_name, reasons
            )
            return ClassificationResult(
                system_name=system_name,
                tier="HIGH",
                reasons=reasons,
                obligations=TIER_OBLIGATIONS["HIGH"],
                may_deploy=True,
            )

        # ── Step 3: Limited risk (chatbots and content generators) ────────────
        # Art. 50: transparency obligations for certain AI interactions
        if is_chatbot:
            reasons.append(
                "Chatbot system: must disclose AI identity to users (Art. 50)"
            )
            return ClassificationResult(
                system_name=system_name,
                tier="LIMITED",
                reasons=reasons,
                obligations=TIER_OBLIGATIONS["LIMITED"],
                may_deploy=True,
            )

        # ── Step 4: Minimal risk — everything else ────────────────────────────
        reasons.append(
            "No high-risk use cases, sectors, or limited-risk indicators found. "
            "Classified as minimal risk."
        )
        return ClassificationResult(
            system_name=system_name,
            tier="MINIMAL",
            reasons=reasons,
            obligations=TIER_OBLIGATIONS["MINIMAL"],
            may_deploy=True,
        )
