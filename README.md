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
- No one knows which model version is in productin
- Nobody is tracking whether the model is drifting over time
- Risk was never formally assessed before deployment
- No audit trail exists when something goes wrong

This framework addresses all of that in code (basically Python and .yaml)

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

## Architecture

```mermaid
flowchart TD
    A[AI System Description\nconfig/ai_system.yaml] --> B[EU AI Act Risk Classifier\nsrc/eu_ai_act/risk_classifier.py]
    B --> C{Risk tier}
    C -- Unacceptable --> STOP[Do not deploy\nSYSTEM BLOCKED]
    C -- High --> D[ISO 42001 Controls Checker\nsrc/iso42001/controls_checker.py]
    C -- Limited --> D
    C -- Minimal --> D
    D --> E[Risk Assessment\nsrc/iso42001/risk_assessment.py]
    E --> F[Model Drift Detector\nsrc/model_risk/drift_detector.py]
    F --> G[Audit Reporter\nsrc/iso42001/audit_reporter.py]
    G --> H[audit-report.json\nfor compliance review]
    G --> I[Grafana Dashboard\ndashboards/grafana_governance.json]

    style STOP fill:#E74C3C,color:#fff
    style H fill:#27AE60,color:#fff
```

---

## Repository structure

```
Enterprise-AI-Governance-ISO42001-EU-Act/
│
├── src/
│   ├── iso42001/
│   │   ├── risk_assessment.py     ← Formal AI risk assessment
│   │   ├── controls_checker.py    ← Check ISO 42001 Annex A controls
│   │   └── audit_reporter.py      ← Generate audit evidence reports
│   │
│   ├── eu_ai_act/
│   │   └── risk_classifier.py     ← Classify AI system by EU AI Act risk tier
│   │
│   └── model_risk/
│       └── drift_detector.py      ← Detect model performance drift over time
│
├── templates/
│   ├── risk_assessment_template.yaml   ← Fill this in for each AI system
│   └── ai_impact_assessment.yaml      ← AI Impact Assessment template
│
├── dashboards/
│   └── grafana_governance.json    ← Import into Grafana for live monitoring
│
├── .github/workflows/
│   └── compliance-checks.yml      ← CI/CD: compliance gate on every deploy
│
├── tests/
│   └── test_compliance.py         ← Unit tests for all governance checks
│
└── requirements.txt
```

---

## Quick start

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
    print(f"DRIFT ALERT: {alert.drifted_metrics}")
    # Trigger a re-evaluation and possible rollback
```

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

The automated checks look for evidence (SBOM exists? Audit logs present? Tests run?).
The manual controls require a human to review policy documents and sign off.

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
    participant Risk as EU AI Act Classifier
    participant ISO as ISO 42001 Checker
    participant Drift as Drift Detector

    Dev->>GHA: Push new AI system config or model version
    GHA->>Risk: Classify risk tier (from config YAML)
    Risk-->>GHA: Tier result
    GHA->>ISO: Check all Annex A controls
    ISO-->>GHA: Coverage % and gaps
    GHA->>Drift: Compare metrics vs baseline
    Drift-->>GHA: Drift detected? Yes/No
    GHA-->>Dev: Compliance gate: PASS or FAIL with specific gaps
```

---

## Grafana dashboard

The `dashboards/grafana_governance.json` file contains a pre-built Grafana dashboard with:

- EU AI Act risk tier indicator (colour-coded)
- ISO 42001 control coverage gauge (0–100%)
- Model drift time series (accuracy over time)
- Bias metrics trend (demographic parity diff)
- Incident count panel (linked to audit logs)

Import via: Grafana → Dashboards → Import → Upload JSON file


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
