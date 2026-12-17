"""
Tests for EU AI Act classification, ISO 42001 controls, and drift detection.

HOW TO RUN:
    pytest tests/test_compliance.py -v
"""

import pytest
from src.eu_ai_act.risk_classifier import EUAIActClassifier
from src.iso42001.controls_checker import ISO42001ControlsChecker
from src.model_risk.drift_detector import DriftDetector


# ─────────────────────────────────────────────────────────────────────────────
# EU AI Act classifier tests
# ─────────────────────────────────────────────────────────────────────────────

class TestEUAIActClassifier:

    @pytest.fixture
    def clf(self):
        return EUAIActClassifier()

    def test_employment_screening_is_high_risk(self, clf):
        result = clf.classify("Resume Ranker", use_cases=["employment-screening"])
        assert result.tier == "HIGH"
        assert result.may_deploy is True

    def test_credit_scoring_is_high_risk(self, clf):
        result = clf.classify("Loan AI", use_cases=["credit-scoring"], sectors=["credit"])
        assert result.tier == "HIGH"

    def test_social_scoring_is_unacceptable(self, clf):
        result = clf.classify("Citizen Score", use_cases=["social-scoring"])
        assert result.tier == "UNACCEPTABLE"
        assert result.may_deploy is False

    def test_chatbot_is_limited_risk(self, clf):
        result = clf.classify("Support Bot", is_chatbot=True)
        assert result.tier == "LIMITED"
        assert result.may_deploy is True

    def test_internal_tool_is_minimal_risk(self, clf):
        result = clf.classify("Code Formatter", is_chatbot=False, use_cases=[], sectors=[])
        assert result.tier == "MINIMAL"
        assert result.may_deploy is True

    def test_obligations_not_empty(self, clf):
        """Every tier should have at least one obligation listed."""
        for use_cases, kwargs in [
            (["employment-screening"], {}),
            ([], {"is_chatbot": True}),
            ([], {}),
        ]:
            result = clf.classify("test", use_cases=use_cases, **kwargs)
            assert len(result.obligations) > 0

    def test_reasons_not_empty(self, clf):
        """Classification reasons should always be provided."""
        result = clf.classify("test", use_cases=["credit-scoring"])
        assert len(result.reasons) > 0

    def test_biometrics_triggers_high_risk(self, clf):
        result = clf.classify("Face ID", processes_biometrics=True)
        assert result.tier == "HIGH"


# ─────────────────────────────────────────────────────────────────────────────
# ISO 42001 controls checker tests
# ─────────────────────────────────────────────────────────────────────────────

class TestISO42001ControlsChecker:

    @pytest.fixture
    def checker(self):
        return ISO42001ControlsChecker()

    def test_fully_compliant_system_passes(self, checker):
        """A system with all evidence in place should be compliant."""
        report = checker.check_all(
            system_name="Good AI",
            eu_ai_act_tier="HIGH",
            has_sbom=True,
            has_risk_assessment=True,
            has_technical_docs=True,
            has_integration_tests=True,
            has_adversarial_tests=True,
            has_monitoring=True,
            has_supplier_assessment=True,
            has_human_oversight=True,
            has_incident_response=True,
            has_audit_logs=True,
        )
        assert report.is_compliant is True
        assert len(report.mandatory_gaps) == 0
        assert report.coverage_pct == 100.0

    def test_missing_sbom_creates_gap(self, checker):
        """Missing SBOM should appear in gaps."""
        report = checker.check_all(
            system_name="Partial AI",
            eu_ai_act_tier="HIGH",
            has_sbom=False,  # Missing
            has_risk_assessment=True,
            has_technical_docs=True,
            has_integration_tests=True,
            has_adversarial_tests=True,
            has_monitoring=True,
            has_supplier_assessment=True,
            has_human_oversight=True,
            has_incident_response=True,
            has_audit_logs=True,
        )
        assert "A.4.2" in report.gaps

    def test_high_risk_system_has_stricter_requirements(self, checker):
        """A HIGH risk system should have more mandatory controls than MINIMAL."""
        report_high = checker.check_all(
            system_name="High Risk AI", eu_ai_act_tier="HIGH",
            has_sbom=False, has_risk_assessment=False, has_technical_docs=False,
            has_integration_tests=False, has_adversarial_tests=False,
            has_monitoring=False, has_supplier_assessment=False,
            has_human_oversight=False, has_incident_response=False,
            has_audit_logs=False,
        )
        report_minimal = checker.check_all(
            system_name="Minimal AI", eu_ai_act_tier="MINIMAL",
            has_sbom=False, has_risk_assessment=False, has_technical_docs=False,
            has_integration_tests=False, has_adversarial_tests=False,
            has_monitoring=False, has_supplier_assessment=False,
            has_human_oversight=False, has_incident_response=False,
            has_audit_logs=False,
        )
        assert len(report_high.mandatory_gaps) > len(report_minimal.mandatory_gaps)

    def test_coverage_percentage_range(self, checker):
        """Coverage should be between 0 and 100."""
        report = checker.check_all(system_name="Any", eu_ai_act_tier="HIGH")
        assert 0.0 <= report.coverage_pct <= 100.0


# ─────────────────────────────────────────────────────────────────────────────
# Drift detector tests
# ─────────────────────────────────────────────────────────────────────────────

class TestDriftDetector:

    def test_stable_metrics_no_alert(self):
        """Metrics within tolerance should not trigger an alert."""
        detector = DriftDetector(
            "my-model",
            baseline_metrics={"accuracy": 0.91, "f1": 0.89},
        )
        alert = detector.check({"accuracy": 0.90, "f1": 0.88})
        assert alert.has_drift is False
        assert alert.severity == "NONE"

    def test_large_accuracy_drop_triggers_drift(self):
        """A 10% accuracy drop should be detected."""
        detector = DriftDetector(
            "my-model",
            baseline_metrics={"accuracy": 0.91},
        )
        alert = detector.check({"accuracy": 0.80})   # ~12% drop
        assert alert.has_drift is True

    def test_bias_drift_is_critical(self):
        """Demographic parity drift should always be CRITICAL severity."""
        detector = DriftDetector(
            "loan-model",
            baseline_metrics={"demographic_parity_diff": 0.04},
        )
        alert = detector.check({"demographic_parity_diff": 0.15})   # Big jump
        assert alert.has_drift is True
        assert alert.severity == "CRITICAL"
        assert alert.has_bias_drift is True

    def test_no_drift_when_improvement(self):
        """Better accuracy than baseline should not be flagged as drift."""
        detector = DriftDetector("model", baseline_metrics={"accuracy": 0.91})
        alert = detector.check({"accuracy": 0.95})   # Improved
        assert alert.has_drift is False

    def test_summary_contains_model_name(self):
        """to_summary() should include the model name."""
        detector = DriftDetector("named-model", baseline_metrics={"accuracy": 0.91})
        alert = detector.check({"accuracy": 0.91})
        assert "named-model" in alert.to_summary()
