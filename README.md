# Enterprise AI Governance — ISO/IEC 42001 & EU AI Act Compliance

[![Compliance CI](https://github.com/manuelbomi/Enterprise-AI-Governance-ISO42001-EU-Act/actions/workflows/compliance-checks.yml/badge.svg)](https://github.com/manuelbomi/Enterprise-AI-Governance-ISO42001-EU-Act/actions)
[![ISO 42001](https://img.shields.io/badge/ISO%2FIEC-42001%3A2023-brightgreen)](https://www.iso.org/standard/81230.html)
[![EU AI Act](https://img.shields.io/badge/EU%20AI%20Act-2024%2F1689-blue)](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32024R1689)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A production reference framework for enterprise AI governance. It automates the
compliance checks, risk assessments, and audit reports required by:

- **ISO/IEC 42001:2023** — the international AI Management System (AIMS) standard
- **EU AI Act (Regulation 2024/1689)** — the EU's binding AI regulation (risk-tiered)
- **Model Risk Management** — SR 11-7 guidance extended to generative AI systems

---

## Why AI governance?

Governance is not about slowing down AI — it is about making sure your AI keeps
working the way you intend, and that you/your company can prove it to regulators and customers.

> "80% of enterprise AI initiatives fail to deliver value." — Gartner, 2024

The failure is almost never the model. It is governance gaps:
- No one knows which model version is in production
- Nobody is tracking whether the model is drifting over time
- Risk was never formally assessed before deployment
- No audit trail exists when something goes wrong

This framework addresses all of that in code (Python and YAML). It is written to be
**read and learned from** (plain words, many comments) and also to be **used as a
starting point for real deployment**.

---

## Standards explained

### ISO/IEC 42001:2023 — AI Management System

ISO 42001 is structured like ISO 27001 (for security) but for AI. It requires:

| Annex A Control | What it means |
|---|---|
| A.4.2 — Resources | Document every software and data resource your AI uses |
| A.6.2.7 — Technical docs | Keep immutable build-time documentation |
| A.9.3 — Testing | Test before you deploy |
| A.9.4 — Operations | Monitor in production |
| A.10 — Supplier governance | Track third-party model and data risks |

### EU AI Act — Risk tiers

```mermaid
graph TD
    A[AI System] --> B{What does it do?}
    B --> C["Unacceptable risk\n(Banned outright)\nExamples: Social scoring,\nBiometric surveillance"]
    B --> D["High risk\n(Heavy obligations)\nExamples: Hiring, credit,\neducation, policing"]
    B --> E["Limited risk\n(Transparency only)\nExamples: Chatbots,\ndeepfake generators"]
    B --> F["Minimal risk\n(Voluntary code)\nExamples: AI in games,\nspam filters"]

    style C fill:#E74C3C,color:#fff
    style D fill:#E67E22,color:#fff
    style E fill:#F1C40F,color:#000
    style F fill:#27AE60,color:#fff
```

The `src/eu_ai_act/risk_classifier.py` module implements this classification automatically.

---

## How it works (the big idea)

A compliance check can only assess an AI system that it **knows about**. Software cannot
reliably guess which files in a repo are "an AI system". So this repo uses one simple rule:

> **Every AI system must be declared in a small YAML file in the `ai-systems/` folder.**
> That folder is the **registry**. One file = one AI system.

Then a script **loops over every file in the registry** and runs the same checks on each system:

```mermaid
flowchart TD
    R["ai-systems/*.yaml<br/>(the registry: one file per AI system)"] --> L[load_registry<br/>checks every file is valid]
    L --> LOOP{{"For EACH AI system"}}
    LOOP --> C1["1. EU AI Act classifier<br/>which risk tier?"]
    C1 -->|UNACCEPTABLE| FAIL1[FAIL - prohibited]
    C1 -->|HIGH / LIMITED / MINIMAL| C2["2. ISO 42001 controls<br/>do the evidence files exist?"]
    C2 --> C3["3. Drift detector<br/>are production metrics stable?"]
    C3 --> D{"4. Decide"}
    D --> P[PASS]
    D --> W[WARN]
    D --> F[FAIL]
    P --> OUT
    W --> OUT
    F --> OUT["governance-reports/<br/>summary.md, summary.json, one JSON per system"]
    OUT --> GATE{"Any FAIL?"}
    GATE -- yes --> BLOCK[Exit code 1: CI blocks the merge]
    GATE -- no --> OK[Exit code 0: gate passed]

    style FAIL1 fill:#E74C3C,color:#fff
    style F fill:#E74C3C,color:#fff
    style BLOCK fill:#E74C3C,color:#fff
    style W fill:#F1C40F,color:#000
    style P fill:#27AE60,color:#fff
    style OK fill:#27AE60,color:#fff
```

### The four steps for each AI system

| Step | Code | What it answers |
|---|---|---|
| 1. Classify | `src/eu_ai_act/risk_classifier.py` | Which EU AI Act tier is this system in? Is it banned? |
| 2. Check controls | `src/iso42001/controls_checker.py` | For each ISO 42001 control, does a **real evidence file** exist? |
| 3. Watch drift | `src/model_risk/drift_detector.py` | Have accuracy, bias or latency moved too far from the approved baseline? |
| 4. Decide | `src/registry/assessor.py` | PASS, WARN or FAIL? |

### How the result is decided

| Result | When | What happens |
|---|---|---|
| **FAIL** | The system is **prohibited** (EU AI Act Article 5), **or** a HIGH-risk system is missing a **mandatory** ISO 42001 control, **or** **critical drift** was found (any bias drift, or 3+ metrics drifting), **or** a HIGH-risk system has drift monitoring set up but its metrics cannot be read | The whole run fails. CI blocks the merge. |
| **WARN** | Something needs a human to look: a missing optional control, a mild drift, an evidence path that does not exist, or a HIGH-risk system with no drift monitoring | The run passes, but the item is shown in the report. |
| **PASS** | Nothing to report | - |

### Why "evidence" is a file path, not `true`

A flag that anyone can set to `true` proves nothing. So in the registry, each ISO 42001 control
points to a **file** (for example `evidence/hr-resume-screener/risk-assessment.md`). The control
counts as satisfied **only if that file really exists and is not empty**. The path must also stay
inside the repo, so it cannot "prove" a control with some unrelated file.

> The check proves a file **exists**. It cannot prove the file is **good**.
> A human must still review the evidence. See [What this does NOT do](#what-this-does-not-do).

---

## Add your AI system (5 steps)

1. Copy `ai-systems/_template.yaml.example` to `ai-systems/my-system.yaml`.
2. Fill in the name, owner, **use cases** and **sectors**. Use the known tags where they fit.
   If your use case is not on the EU AI Act lists, write it as `"other:your-tag"`.
3. Put your evidence documents in the repo (for example under `evidence/my-system/`) and list
   their paths under `evidence:`. Leave out any control you have no evidence for. It will show as a gap.
4. (Recommended for HIGH-risk systems) add a `drift:` block with your baseline metrics, and a
   path to a JSON file with the latest production metrics.
5. Run the checks (below), fix any FAIL, and open a pull request.

**A typo cannot hide a risky system.** If you write `employment-screning` (misspelled), the
loader **stops with an error** instead of quietly classifying the system as low risk.

A registry file looks like this (shortened):

```yaml
system_name: HR Resume Screening Tool
owner: People Analytics team
use_cases: [employment-screening]   # on the EU AI Act Annex III list -> HIGH risk
sectors: [employment]
is_chatbot: false
evidence:
  has_risk_assessment: evidence/hr-resume-screener/risk-assessment.md
  has_human_oversight: evidence/hr-resume-screener/human-oversight.md
  # ...one line per ISO 42001 control you have evidence for
drift:
  baseline_metrics: {accuracy: 0.88, demographic_parity_diff: 0.03}
  current_metrics_file: metrics/hr-resume-screener-current.json
```

---

## Run it

```bash
pip install -r requirements.txt

pytest tests -q                           # test the governance code itself
python scripts/run_governance_checks.py   # check every AI system in ai-systems/
```

Example output for the two demo systems shipped in this repo:

```
# AI Governance Report

**Overall result: WARN**  -  2 AI system(s) assessed

| AI system                | Owner                 | EU AI Act tier | ISO 42001 coverage | Drift | Result   |
|--------------------------|-----------------------|----------------|--------------------|-------|----------|
| Enterprise AI Assistant  | IT Platform team      | LIMITED        | 100.0%             | OK    | **PASS** |
| HR Resume Screening Tool | People Analytics team | HIGH           | 90.0%              | OK    | **WARN** |

## HR Resume Screening Tool
- WARN: ISO 42001 control(s) without evidence: A.12.1

GOVERNANCE GATE: passed.
```

The HR tool is classified **HIGH** because `employment-screening` is on the EU AI Act Annex III
list. It gets a WARN, not a FAIL, because the only gap (A.12.1, incident management) is not
mandatory. The reports are written to `governance-reports/` (not committed to git).

Exit codes: `0` = passed, `1` = at least one system FAILED, `2` = the registry is broken or empty.
An **empty registry is an error on purpose**: "nothing was checked" must never look like "all clear".

> **The demo systems are examples.** The files in `evidence/` are labelled
> *DEMO PLACEHOLDER*. Replace them with real documents before real use.

---

## Repository structure

```
Enterprise-AI-Governance-ISO42001-EU-Act/
│
├── ai-systems/                    <- THE REGISTRY: one YAML file per AI system
│   ├── hr-resume-screener.yaml        (demo: HIGH risk)
│   ├── enterprise-ai-assistant.yaml   (demo: LIMITED risk)
│   └── _template.yaml.example         (copy this to add a system)
│
├── evidence/                      <- the proof documents the registry points to
├── metrics/                       <- latest production metrics (JSON) for drift checks
│
├── scripts/
│   └── run_governance_checks.py   <- the command that runs everything
│
├── src/
│   ├── registry/
│   │   ├── loader.py              <- reads and validates the registry files
│   │   └── assessor.py            <- the loop: classify, check, drift, decide, report
│   ├── eu_ai_act/
│   │   └── risk_classifier.py     <- EU AI Act risk tier rules
│   ├── iso42001/
│   │   └── controls_checker.py    <- ISO 42001 Annex A controls
│   └── model_risk/
│       └── drift_detector.py      <- performance and bias drift
│
├── tests/
│   ├── test_compliance.py         <- tests for classifier, controls, drift
│   └── test_registry.py           <- tests for the registry and the loop
│
├── .github/workflows/
│   └── compliance-checks.yml      <- runs the script in CI (manual start for now)
│
└── requirements.txt
```

---

## Quick start (use the building blocks directly)

You do not need the registry to try the individual modules.

### 1 – Classify your AI system under the EU AI Act

```python
from src.eu_ai_act.risk_classifier import EUAIActClassifier

clf = EUAIActClassifier()
result = clf.classify(
    system_name="HR Resume Screening Tool",
    description="Automatically ranks job candidates based on resume content",
    use_cases=["employment-screening"],
    sectors=["employment"],
    processes_biometrics=False,
    targets_minors=False,
)

print(f"Risk tier: {result.tier}")           # → HIGH
print(f"Obligations: {result.obligations}")  # → Must register, must have human oversight, etc.
```

### 2 – Run an ISO 42001 compliance check

```python
from src.iso42001.controls_checker import ISO42001ControlsChecker

checker = ISO42001ControlsChecker()
report = checker.check_all(
    system_name="HR Resume Screening Tool",
    eu_ai_act_tier="HIGH",
    has_risk_assessment=True,
    has_human_oversight=True,
    has_sbom=True,
    has_audit_logs=True,
    has_incident_response=True,
    has_supplier_assessment=False,   # Missing — will appear in gaps
)

print(f"Coverage: {report.coverage_pct}%")
print(f"Gaps: {report.gaps}")
```

> Called directly like this, the flags are just `True`/`False`. The registry loop is
> stronger: it sets each flag from whether a **real evidence file exists**.

### 3 – Check for model drift

```python
from src.model_risk.drift_detector import DriftDetector

detector = DriftDetector(
    model_name="hr-ranker-v2",
    baseline_metrics={"accuracy": 0.91, "demographic_parity_diff": 0.04},
)
alert = detector.check(
    current_metrics={"accuracy": 0.84, "demographic_parity_diff": 0.11},
)
if alert.has_drift:
    print(alert.to_summary())
    # Trigger a re-evaluation and possible rollback
```

Drift thresholds come in two kinds. **Performance and latency** metrics use a fraction of the
baseline (accuracy may fall by 5%). **Bias and error-rate** metrics use an absolute amount
(demographic parity may rise by 0.05 points). See `ABSOLUTE_THRESHOLD_METRICS` in the code.

---

## ISO 42001 — What controls does this check?

```mermaid
graph LR
    subgraph "Annex A Controls (automated)"
        A42[A.4.2 Resources documented]
        A627[A.6.2.7 Technical documentation]
        A93[A.9.3 Pre-deployment testing]
        A94[A.9.4 Operational monitoring]
        A10[A.10 Supplier governance]
    end
    subgraph "Organisational controls (manual review required)"
        B1[A.5 — Leadership commitment]
        B2[A.6.1 — Risk assessment process]
        B3[A.8 — System lifecycle]
    end

    A42 --> checker[controls_checker.py]
    A627 --> checker
    A93 --> checker
    A94 --> checker
    A10 --> checker
    checker --> report[Compliance report]
```

The automated checks look for **evidence files** (does the SBOM file exist? Are audit-log
docs present? Are test results saved?). The manual controls require a human to review
policy documents and sign off.

---

## EU AI Act compliance obligations by tier

| Tier | Pre-deployment | In production | On request |
|---|---|---|---|
| **Unacceptable** | Do not deploy | — | — |
| **High** | Register in EU database; conformity assessment; human oversight; bias audit | Continuous monitoring; incident reporting | Full technical documentation |
| **Limited** | Transparency notice | Mark AI-generated content | — |
| **Minimal** | Nothing required | — | — |

---

## Model Risk Management (SR 11-7 for GenAI)

The Federal Reserve's SR 11-7 guidance on model risk management was originally written for
statistical models. It now extends to generative AI. The three pillars are:

```mermaid
graph TD
    P1["Development &\nImplementation\n(did you build it right?)"]
    P2["Validation\n(does it work as intended?)"]
    P3["Ongoing Monitoring\n(is it still working?)"]
    P1 --> P2 --> P3 --> P1
```

The `src/model_risk/drift_detector.py` module addresses Pillar 3 (Ongoing Monitoring)
by tracking model accuracy, bias metrics, and latency over time.

---

## CI/CD — compliance as a gate

```mermaid
sequenceDiagram
    participant Dev as Developer
    participant GHA as GitHub Actions
    participant Gate as run_governance_checks.py
    participant Rep as governance-reports/

    Dev->>GHA: Open a pull request (or start the workflow by hand)
    GHA->>GHA: Run unit tests (is the checking code itself healthy?)
    GHA->>Gate: Check EVERY system in ai-systems/
    Gate->>Gate: Classify, check ISO controls, check drift, decide
    Gate-->>Rep: summary.md, summary.json, one JSON per system
    Gate-->>GHA: Exit 0 (pass) or exit 1 (a system FAILED)
    GHA-->>Dev: Summary table on the run page + downloadable reports
```

The workflow file is `.github/workflows/compliance-checks.yml`. It has **one job** that runs the
script above, shows the summary table on the run page, and keeps the reports for one year as
audit evidence.

**It currently starts only by hand** (Actions tab → *Run workflow*). To run it automatically,
remove the `#` in front of the `push`, `pull_request` and `schedule` lines in the workflow file.

---

## Using this in production

The code is the easy part. These steps make it real:

| Step | Why |
|---|---|
| **Make the workflow a required check** (Settings → Branches → branch protection) | Without this, a FAIL is only a red mark. With it, a failing system cannot be merged. |
| **Require registry changes in AI pull requests** (use `CODEOWNERS` for `ai-systems/` and assign your governance team) | The checks only see declared systems. This is how undeclared systems are caught by people. |
| **Run on a schedule** (the weekly `cron` line in the workflow) | Drift happens over time, not only when code changes. |
| **Automate the metrics files** | A monitoring job (Prometheus, Datadog, a database query...) should write `metrics/<system>-current.json`. If the file is old, the drift check is meaningless. |
| **Replace the demo evidence** | Real risk assessments, test results, supplier reviews. Keep them version-controlled. |
| **Add alerting** | The workflow produces reports and a failed run. Sending a Slack message or opening a ticket on FAIL is a small extra step you add (for example `if: failure()`). |
| **Review the controls list** | `ANNEX_A_CONTROLS` is a subset. Ask your compliance team which controls apply to you. |

---

## What this does NOT do

Honest limits matter more than big claims:

- **It cannot find an AI system nobody registered.** It checks what is declared. A person must make sure every AI system gets a registry file.
- **It trusts the tags you write.** If a team declares `use_cases: []` for a CV-ranking tool, it will be classified as low risk. Review the registry entries as part of governance.
- **It checks that evidence exists, not that evidence is good.** A file with any content passes, even a weak or placeholder one. Humans must review the content.
- **It does not replace legal advice.** The classifier is a simplified version of the EU AI Act, and the obligation lists are summaries. For a real deployment, ask your legal counsel.
- **It has no dashboard.** Output is the report files and the GitHub run summary.
- **Drift needs fresh data.** The check compares the metrics file with the baseline. It does not collect metrics itself.

### Roadmap (ideas, not built yet)

- A formal risk-assessment module and an audit-report generator
- Risk assessment and AI impact assessment templates
- A Grafana dashboard fed from `summary.json`
- Automatic alerts (Slack / issue creation) on FAIL
- Optional detection of unregistered models (for example scanning for model files)


---


### Thank you for reading

#### Please consider giving a star if you find the repo useful. Thank you.

---

### **AUTHOR'S BACKGROUND**
### Author's Name:  Emmanuel Oyekanlu
```
Skillset:   I have experience spanning several years in data science, enterprise AI architecture and solutions, developing scalable enterprise data pipelines,
enterprise solution architecture, architecting enterprise systems data and AI applications,
software and AI solution design and deployments, data engineering, industrial intelligent vision systems, high performance computing (GPU, CUDA), machine learning,
NLP, Agentic-AI and LLM applications as well as deploying scalable solutions (apps) on-prem and in the cloud.

I can be reached through: manuelbomi@yahoo.com

Website: https://www.emmanueloyekanlu.com/
Publications:  https://scholar.google.com/citations?user=S-jTMfkAAAAJ&hl=en
LinkedIn:  https://www.linkedin.com/in/emmanuel-oyekanlu-6ba98616
Github:  https://github.com/manuelbomi

```
[![Icons](https://skillicons.dev/icons?i=aws,azure,gcp,scala,mongodb,redis,cassandra,kafka,anaconda,matlab,nodejs,django,py,c,anaconda,git,github,mysql,docker,kubernetes&theme=dark)](https://skillicons.dev)





---

## License

MIT © Emmanuel Oyekanlu. See [LICENSE](LICENSE).
