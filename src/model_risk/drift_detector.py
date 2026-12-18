"""
Model Drift Detector — monitors AI systems for performance degradation over time.

THE PROBLEM:
  An AI model that works great at launch can quietly degrade over months.
  This happens because:
    1. DATA DRIFT — the real-world data the model sees changes (e.g. language
       patterns shift, new products appear, economic conditions change)
    2. CONCEPT DRIFT — the relationship between inputs and outputs changes
       (e.g. what a "good credit risk" means changes with economic conditions)
    3. MODEL STALENESS — the model was trained on old data that no longer
       represents current reality

  Without monitoring, you may not notice until something goes wrong.
  This module detects these changes systematically.

HOW IT WORKS:
  1. At model launch, store a "baseline" snapshot of key metrics
  2. Periodically (daily/weekly), measure the same metrics in production
  3. Compare current vs baseline — alert if anything shifts significantly
  4. If bias metrics drift, that is a potential fairness violation

NIST AI RMF:   MEASURE 2.9 — Monitor for performance drift
ISO/IEC 42001: Annex A.9.4 — Operational monitoring
SR 11-7:       Pillar 3 — Ongoing monitoring (extended to GenAI)

HOW TO USE:
  from src.model_risk.drift_detector import DriftDetector

  detector = DriftDetector(
      model_name="loan-ranker-v2",
      baseline_metrics={"accuracy": 0.91, "demographic_parity_diff": 0.04},
  )
  alert = detector.check(
      current_metrics={"accuracy": 0.84, "demographic_parity_diff": 0.11},
  )
  if alert.has_drift:
      notify_team(alert)
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional


logger = logging.getLogger(__name__)


# ─── Drift thresholds ─────────────────────────────────────────────────────────
# How much can a metric change before we classify it as "drift"?
# These defaults are conservative — tune them based on your model's history.

DEFAULT_DRIFT_THRESHOLDS: Dict[str, float] = {
    # Performance metrics: drift if they drop by more than this fraction
    "accuracy": 0.05,         # 5% drop triggers alert
    "f1": 0.05,
    "precision": 0.05,
    "recall": 0.07,
    "auc_roc": 0.05,

    # Bias metrics: drift if they INCREASE by more than this absolute amount
    # (bias metrics: smaller = fairer)
    "demographic_parity_diff": 0.05,  # 5 percentage point increase
    "equal_opportunity_diff": 0.05,
    "disparate_impact_ratio": 0.08,   # 8 percentage point DROP (lower is worse here)

    # Operational metrics
    "latency_p99_ms": 0.20,    # 20% increase triggers alert
    "error_rate": 0.03,        # 3 percentage point increase
    "refusal_rate": 0.02,      # 2 percentage point drop in safety refusals
}

# Metrics where an INCREASE is bad (bias gets worse, latency goes up)
INCREASE_IS_DRIFT = {
    "demographic_parity_diff", "equal_opportunity_diff",
    "latency_p99_ms", "error_rate",
}
# Metrics where a DECREASE is bad (accuracy drops, impact ratio drops)
DECREASE_IS_DRIFT = {
    "accuracy", "f1", "precision", "recall", "auc_roc",
    "disparate_impact_ratio", "refusal_rate",
}

# Some thresholds are a FRACTION of the baseline ("accuracy may fall by 5%"),
# and some are an ABSOLUTE amount ("bias may rise by 0.05 points").
# This set lists the absolute ones. All other metrics use the fraction rule.
#
# Why it matters: a bias metric with a baseline of 0.04 would otherwise get
# a tiny allowance of 0.04 x 0.05 = 0.002, and ordinary noise would raise alarms.
ABSOLUTE_THRESHOLD_METRICS = {
    "demographic_parity_diff", "equal_opportunity_diff", "disparate_impact_ratio",
    "error_rate", "refusal_rate",
}


@dataclass
class DriftMetric:
    """Details about one drifted metric."""
    name: str
    baseline_value: float
    current_value: float
    change: float               # current - baseline
    change_pct: float           # (change / baseline) × 100
    threshold_exceeded: float   # how much it exceeded the threshold
    is_bias_metric: bool = False


@dataclass
class DriftAlert:
    """
    Returned by DriftDetector.check().

    Fields:
      has_drift         — True if any metric drifted beyond its threshold
      severity          — "NONE" | "WARNING" | "CRITICAL"
      drifted_metrics   — list of DriftMetric objects for each drifted metric
      model_name        — which model this is about
      detected_at       — when the check ran
    """
    has_drift: bool
    severity: str
    model_name: str
    drifted_metrics: List[DriftMetric]
    stable_metrics: List[str]
    detected_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @property
    def has_bias_drift(self) -> bool:
        """True if any bias-related metric has drifted."""
        return any(m.is_bias_metric for m in self.drifted_metrics)

    def to_summary(self) -> str:
        """Human-readable summary for logs and notifications."""
        if not self.has_drift:
            return f"[{self.model_name}] No drift detected. All {len(self.stable_metrics)} metrics stable."
        lines = [f"[{self.model_name}] DRIFT DETECTED (severity: {self.severity}):"]
        for m in self.drifted_metrics:
            direction = "↑" if m.change > 0 else "↓"
            lines.append(
                f"  {direction} {m.name}: {m.baseline_value:.4f} → {m.current_value:.4f} "
                f"({m.change_pct:+.1f}%)"
            )
        return "\n".join(lines)


BIAS_METRICS = {
    "demographic_parity_diff", "equal_opportunity_diff", "disparate_impact_ratio"
}


class DriftDetector:
    """
    Monitors an AI model for drift against a stored baseline.

    Usage:
        # Create the detector with the baseline from when the model launched
        detector = DriftDetector(
            model_name="loan-ranker-v2",
            baseline_metrics={
                "accuracy": 0.91,
                "f1": 0.89,
                "demographic_parity_diff": 0.04,
            }
        )

        # Periodically call .check() with the latest production metrics
        # (e.g. computed from a monitoring pipeline or shadow evaluation)
        alert = detector.check(
            current_metrics={
                "accuracy": 0.84,       # Drifted — below threshold
                "f1": 0.88,             # Stable
                "demographic_parity_diff": 0.11,  # Bias drift!
            }
        )

        if alert.has_bias_drift:
            # Bias drift is especially serious — it may indicate a fairness violation
            escalate_to_ethics_team(alert)
        elif alert.has_drift:
            notify_on_call_engineer(alert)
    """

    def __init__(
        self,
        model_name: str,
        baseline_metrics: Dict[str, float],
        thresholds: Optional[Dict[str, float]] = None,
    ):
        self.model_name = model_name
        self.baseline = baseline_metrics
        self.thresholds = {**DEFAULT_DRIFT_THRESHOLDS, **(thresholds or {})}
        logger.info(
            "DriftDetector initialised | model=%s | tracking %d metrics",
            model_name, len(baseline_metrics)
        )

    def check(self, current_metrics: Dict[str, float]) -> DriftAlert:
        """
        Compare current metrics against the baseline.
        Returns a DriftAlert describing what (if anything) has drifted.

        Args:
            current_metrics — dict of metric_name → current value
        """
        drifted: List[DriftMetric] = []
        stable: List[str] = []

        for metric_name, baseline_value in self.baseline.items():
            current_value = current_metrics.get(metric_name)
            if current_value is None:
                logger.warning("Metric '%s' not in current_metrics — skipping", metric_name)
                continue

            change = current_value - baseline_value
            change_pct = (change / baseline_value) * 100 if baseline_value != 0 else 0.0
            threshold = self.thresholds.get(metric_name, 0.05)
            is_bias = metric_name in BIAS_METRICS

            # How far may the metric move before we call it drift?
            if metric_name in ABSOLUTE_THRESHOLD_METRICS:
                allowed_change = threshold                    # e.g. 0.05 points
            else:
                allowed_change = abs(baseline_value) * threshold  # e.g. 5% of baseline

            # Determine if drift occurred based on direction
            drifted_flag = False
            if metric_name in INCREASE_IS_DRIFT and change > allowed_change:
                drifted_flag = True
            elif metric_name in DECREASE_IS_DRIFT and change < -allowed_change:
                drifted_flag = True

            if drifted_flag:
                dm = DriftMetric(
                    name=metric_name,
                    baseline_value=baseline_value,
                    current_value=current_value,
                    change=round(change, 4),
                    change_pct=round(change_pct, 2),
                    threshold_exceeded=round(abs(change) - allowed_change, 4),
                    is_bias_metric=is_bias,
                )
                drifted.append(dm)
            else:
                stable.append(metric_name)

        # Determine severity
        if not drifted:
            severity = "NONE"
        elif any(m.is_bias_metric for m in drifted):
            severity = "CRITICAL"   # Bias drift is always critical
        elif len(drifted) >= 3:
            severity = "CRITICAL"   # Multiple metrics drifting is critical
        else:
            severity = "WARNING"

        alert = DriftAlert(
            has_drift=len(drifted) > 0,
            severity=severity,
            model_name=self.model_name,
            drifted_metrics=drifted,
            stable_metrics=stable,
        )

        if alert.has_drift:
            logger.warning("DRIFT: %s", alert.to_summary())
        else:
            logger.info("No drift | model=%s | %d metrics stable", self.model_name, len(stable))

        return alert
