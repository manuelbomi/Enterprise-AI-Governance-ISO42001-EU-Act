"""
Command-line entry point: check every AI system in the registry.

HOW TO RUN (from the repository root):

    python scripts/run_governance_checks.py

OPTIONS:
    --registry ai-systems          folder with one YAML file per AI system
    --output   governance-reports  folder where the reports are written

EXIT CODES (CI uses these to pass or block a build):
    0  every system is PASS or WARN
    1  at least one system is FAIL
    2  the registry itself is broken or empty (nothing could be checked)
"""

import argparse
import logging
import sys
from pathlib import Path

# Make "import src...." work when this script is started from anywhere.
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

# These imports come after the sys.path line above on purpose.
from src.registry.assessor import (
    FAIL,
    assess_registry,
    overall_status,
    to_markdown,
    write_reports,
)
from src.registry.loader import RegistryError, load_registry


def main() -> int:
    parser = argparse.ArgumentParser(description="Run AI governance checks on every registered AI system.")
    parser.add_argument("--registry", default="ai-systems", help="folder with the registry YAML files")
    parser.add_argument("--output", default="governance-reports", help="folder for the report files")
    args = parser.parse_args()

    # Some terminals (for example on Windows) cannot print every character.
    # This makes printing safe instead of crashing.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")

    # Step 1: read the registry. A broken registry stops everything (exit 2).
    try:
        records = load_registry(REPO_ROOT / args.registry)
    except RegistryError as exc:
        print(f"REGISTRY ERROR: {exc}")
        return 2

    # Step 2: assess every system, then save and print the results.
    results = assess_registry(records, REPO_ROOT)
    write_reports(results, REPO_ROOT / args.output)
    print(to_markdown(results))

    # Step 3: tell CI whether to block.
    if overall_status(results) == FAIL:
        print("GOVERNANCE GATE: BLOCKED - fix the FAIL items above.")
        return 1
    print("GOVERNANCE GATE: passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
