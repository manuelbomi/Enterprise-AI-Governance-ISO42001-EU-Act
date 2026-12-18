"""
Tests for the AI system registry: loading, validation, and the assessment loop.

HOW TO RUN:
    pytest tests/test_registry.py -v

Most tests build a tiny fake repo in a temporary folder (tmp_path), so they
never touch the real registry. The last test checks the REAL registry.
"""

import json
from pathlib import Path

import pytest
import yaml

from src.iso42001.controls_checker import ANNEX_A_CONTROLS
from src.registry.assessor import FAIL, PASS, WARN, assess_registry, overall_status
from src.registry.loader import RegistryError, load_registry

ALL_EVIDENCE_KEYS = [c["evidence_field"] for c in ANNEX_A_CONTROLS]
REPO_ROOT = Path(__file__).resolve().parent.parent


# ─── Helpers ──────────────────────────────────────────────────────────────────

def make_repo(tmp_path, systems):
    """
    Create a fake repo with an ai-systems/ folder.
    `systems` is a list of dicts, one per registry file.
    Returns the registry folder path.
    """
    registry = tmp_path / "ai-systems"
    registry.mkdir()
    for i, data in enumerate(systems):
        (registry / f"system{i}.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    return registry


def add_evidence(tmp_path, keys):
    """Create a real, non-empty file for each evidence key. Returns {key: path}."""
    evidence = {}
    for key in keys:
        path = tmp_path / "evidence" / f"{key}.md"
        path.parent.mkdir(exist_ok=True)
        path.write_text("real evidence", encoding="utf-8")
        evidence[key] = f"evidence/{key}.md"
    return evidence


def base_system(**overrides):
    """A valid minimal registry entry. Override any field for a test."""
    data = {
        "system_name": "Test System",
        "owner": "Test Team",
        "use_cases": ["other:testing"],
        "sectors": ["other:testing"],
    }
    data.update(overrides)
    return data


# ─── Loader: validation ───────────────────────────────────────────────────────

class TestLoader:

    def test_loads_valid_system(self, tmp_path):
        registry = make_repo(tmp_path, [base_system()])
        records = load_registry(registry)
        assert len(records) == 1
        assert records[0].system_name == "Test System"

    def test_empty_registry_is_an_error(self, tmp_path):
        """An empty registry must never pass quietly."""
        registry = tmp_path / "ai-systems"
        registry.mkdir()
        with pytest.raises(RegistryError, match="No AI systems found"):
            load_registry(registry)

    def test_missing_folder_is_an_error(self, tmp_path):
        with pytest.raises(RegistryError, match="not found"):
            load_registry(tmp_path / "does-not-exist")

    def test_missing_required_field(self, tmp_path):
        data = base_system()
        del data["owner"]
        registry = make_repo(tmp_path, [data])
        with pytest.raises(RegistryError, match="missing required field"):
            load_registry(registry)

    def test_misspelled_tag_is_rejected(self, tmp_path):
        """A typo must not silently turn a HIGH-risk system into MINIMAL."""
        registry = make_repo(tmp_path, [base_system(use_cases=["employment-screning"])])
        with pytest.raises(RegistryError, match="unknown use_cases tag"):
            load_registry(registry)

    def test_other_prefix_is_accepted(self, tmp_path):
        registry = make_repo(tmp_path, [base_system(use_cases=["other:summarising"])])
        assert load_registry(registry)[0].use_cases == ["other:summarising"]

    def test_unknown_evidence_key_is_rejected(self, tmp_path):
        registry = make_repo(tmp_path, [base_system(evidence={"has_magic": "x.md"})])
        with pytest.raises(RegistryError, match="unknown evidence key"):
            load_registry(registry)

    def test_duplicate_names_are_rejected(self, tmp_path):
        registry = make_repo(tmp_path, [base_system(), base_system(system_name="test system")])
        with pytest.raises(RegistryError, match="already used"):
            load_registry(registry)

    def test_bad_boolean_is_rejected(self, tmp_path):
        registry = make_repo(tmp_path, [base_system(is_chatbot="yes please")])
        with pytest.raises(RegistryError, match="true or false"):
            load_registry(registry)

    def test_template_file_is_ignored(self, tmp_path):
        """Only .yaml / .yml files count. A .example file is not a system."""
        registry = make_repo(tmp_path, [base_system()])
        (registry / "_template.yaml.example").write_text("not: a system", encoding="utf-8")
        assert len(load_registry(registry)) == 1


# ─── Assessor: the loop and the PASS / WARN / FAIL rules ──────────────────────

class TestAssessment:

    def run(self, tmp_path, systems):
        registry = make_repo(tmp_path, systems)
        return assess_registry(load_registry(registry), tmp_path)

    def test_high_risk_with_all_evidence_passes(self, tmp_path):
        evidence = add_evidence(tmp_path, ALL_EVIDENCE_KEYS)
        (tmp_path / "m.json").write_text(json.dumps({"accuracy": 0.90}))
        system = base_system(
            use_cases=["employment-screening"], sectors=["employment"], evidence=evidence,
            drift={"baseline_metrics": {"accuracy": 0.90}, "current_metrics_file": "m.json"},
        )
        result = self.run(tmp_path, [system])[0]
        assert result.tier == "HIGH"
        assert result.status == PASS

    def test_high_risk_missing_mandatory_control_fails(self, tmp_path):
        evidence = add_evidence(tmp_path, [k for k in ALL_EVIDENCE_KEYS if k != "has_human_oversight"])
        system = base_system(use_cases=["employment-screening"], evidence=evidence)
        result = self.run(tmp_path, [system])[0]
        assert result.status == FAIL
        assert "A.6.1.3" in result.iso_mandatory_gaps

    def test_high_risk_missing_only_optional_control_warns(self, tmp_path):
        evidence = add_evidence(tmp_path, [k for k in ALL_EVIDENCE_KEYS if k != "has_incident_response"])
        system = base_system(use_cases=["employment-screening"], evidence=evidence)
        result = self.run(tmp_path, [system])[0]
        assert result.status == WARN          # warned, because no drift monitoring either
        assert result.iso_mandatory_gaps == []

    def test_prohibited_system_fails(self, tmp_path):
        result = self.run(tmp_path, [base_system(use_cases=["social-scoring"])])[0]
        assert result.tier == "UNACCEPTABLE"
        assert result.status == FAIL
        assert result.may_deploy is False

    def test_limited_risk_system_with_gaps_only_warns(self, tmp_path):
        result = self.run(tmp_path, [base_system(is_chatbot=True)])[0]
        assert result.tier == "LIMITED"
        assert result.status == WARN

    def test_declaring_evidence_without_the_file_is_a_gap(self, tmp_path):
        """Pointing at a file that does not exist must NOT count as evidence."""
        system = base_system(use_cases=["employment-screening"],
                             evidence={"has_sbom": "evidence/ghost.md"})
        result = self.run(tmp_path, [system])[0]
        assert "A.4.2" in result.iso_gaps
        assert any("file not found" in p for p in result.evidence_problems)

    def test_empty_evidence_file_does_not_count(self, tmp_path):
        (tmp_path / "empty.md").write_text("")
        system = base_system(use_cases=["employment-screening"], evidence={"has_sbom": "empty.md"})
        result = self.run(tmp_path, [system])[0]
        assert "A.4.2" in result.iso_gaps

    def test_evidence_outside_repo_is_rejected(self, tmp_path):
        """A path like ../x must not be accepted as evidence."""
        outside = tmp_path / "outside.md"
        outside.write_text("secret")
        repo = tmp_path / "repo"
        repo.mkdir()
        registry = make_repo(repo, [base_system(evidence={"has_sbom": "../outside.md"})])
        result = assess_registry(load_registry(registry), repo)[0]
        assert "A.4.2" in result.iso_gaps
        assert any("outside the repository" in p for p in result.evidence_problems)

    def test_critical_drift_fails(self, tmp_path):
        (tmp_path / "m.json").write_text(json.dumps({"accuracy": 0.70, "demographic_parity_diff": 0.20}))
        system = base_system(
            is_chatbot=True,
            drift={"baseline_metrics": {"accuracy": 0.90, "demographic_parity_diff": 0.04},
                   "current_metrics_file": "m.json"},
        )
        result = self.run(tmp_path, [system])[0]
        assert result.drift_status == "CRITICAL"
        assert result.status == FAIL

    def test_small_normal_changes_are_not_drift(self, tmp_path):
        """Regression test: a 0.01 rise in a bias metric used to raise a CRITICAL alert."""
        (tmp_path / "m.json").write_text(json.dumps({"demographic_parity_diff": 0.05}))
        system = base_system(
            is_chatbot=True,
            drift={"baseline_metrics": {"demographic_parity_diff": 0.04},
                   "current_metrics_file": "m.json"},
        )
        assert self.run(tmp_path, [system])[0].drift_status == "OK"

    def test_unreadable_metrics_fail_for_high_risk(self, tmp_path):
        evidence = add_evidence(tmp_path, ALL_EVIDENCE_KEYS)
        system = base_system(
            use_cases=["employment-screening"], evidence=evidence,
            drift={"baseline_metrics": {"accuracy": 0.9}, "current_metrics_file": "missing.json"},
        )
        result = self.run(tmp_path, [system])[0]
        assert result.drift_status == "UNREADABLE"
        assert result.status == FAIL

    def test_one_bad_system_fails_the_whole_run(self, tmp_path):
        good = base_system(system_name="Good", is_chatbot=True)
        bad = base_system(system_name="Bad", use_cases=["social-scoring"])
        results = self.run(tmp_path, [good, bad])
        assert [r.status for r in results].count(FAIL) == 1
        assert overall_status(results) == FAIL


# ─── The real registry in this repo ───────────────────────────────────────────

def test_real_registry_loads_and_does_not_fail():
    """
    The demo systems shipped in ai-systems/ must always be valid.
    If this test fails, someone broke the registry or deleted evidence.
    """
    records = load_registry(REPO_ROOT / "ai-systems")
    assert len(records) >= 1
    assert overall_status(assess_registry(records, REPO_ROOT)) != FAIL
