"""Deterministic anomaly rules for recent monitoring windows."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Iterable

try:
    from .metrics import WindowMetrics
    from .normalization import normalize_row
except ImportError:  # pragma: no cover - exercised by direct CLI execution.
    from metrics import WindowMetrics
    from normalization import normalize_row


@dataclass(frozen=True)
class RulePolicy:
    """Thresholds controlling alert evaluation."""

    error_rate_limit_percent: float = 2.0
    p95_latency_limit_ms: float = 500.0
    min_requests_per_window: int = 10
    alert_window_minutes: int = 5
    gateway_502_per_minute: int = 10

    @classmethod
    def from_environment(cls) -> "RulePolicy":
        """Read and validate rule thresholds from environment variables."""
        import os
        try:
            return cls(
                error_rate_limit_percent=float(os.environ.get("ERROR_RATE_LIMIT_PERCENT", "2")),
                p95_latency_limit_ms=float(os.environ.get("P95_LATENCY_LIMIT_MS", "500")),
                min_requests_per_window=int(os.environ.get("MIN_REQUESTS_PER_WINDOW", "10")),
                alert_window_minutes=int(os.environ.get("ALERT_WINDOW_MINUTES", "5")),
                gateway_502_per_minute=int(os.environ.get("GATEWAY_502_PER_MINUTE", "10")),
            )
        except ValueError as exc:
            raise ValueError("monitoring rule thresholds must be numeric") from exc

    def __post_init__(self) -> None:
        if not 0 <= self.error_rate_limit_percent <= 100:
            raise ValueError("error_rate_limit_percent must be between 0 and 100")
        if self.p95_latency_limit_ms < 0:
            raise ValueError("p95_latency_limit_ms must not be negative")
        if self.min_requests_per_window < 1 or self.alert_window_minutes < 1 or self.gateway_502_per_minute < 1:
            raise ValueError("window, sample, and gateway thresholds must be positive")


@dataclass(frozen=True)
class IncidentCandidate:
    """Evidence produced by a rule; persistence and notification are separate."""

    rule_id: str
    severity: str
    title: str
    key: str
    evidence: dict[str, object] = field(default_factory=dict)
    impacted_routes: tuple[str, ...] = ()
    recommendations: tuple[str, ...] = ()


def _window(windows: dict[int, WindowMetrics], minutes: int) -> WindowMetrics | None:
    return windows.get(minutes) or next((item for key, item in windows.items() if key >= minutes), None)


def evaluate_rules(
    rows: Iterable[dict[str, str]],
    windows: dict[int, WindowMetrics],
    policy: RulePolicy = RulePolicy(),
    *,
    service: str = "api",
    environment: str = "unknown",
    now: datetime | None = None,
) -> list[IncidentCandidate]:
    """Evaluate metric and event-pattern rules without side effects."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    current = current.astimezone(timezone.utc)
    selected = _window(windows, policy.alert_window_minutes)
    if selected is None:
        return []
    candidates: list[IncidentCandidate] = []
    scope = f"{service}:{environment}"
    if selected.total >= policy.min_requests_per_window and selected.error_rate >= policy.error_rate_limit_percent:
        candidates.append(IncidentCandidate(
            "error_rate", "critical" if selected.error_rate >= 20 else "warning",
            "Recent error rate exceeded threshold", f"error_rate:{scope}",
            {
                "window_minutes": selected.minutes,
                "error_rate_percent": round(selected.error_rate, 2),
                "threshold_percent": policy.error_rate_limit_percent,
                "requests": selected.total,
            },
            tuple(route for route, _ in selected.route_counts.most_common(5)),
            (
                "Trace affected request IDs and dependency failures around the event timestamps.",
                "Verify error rate returns below the threshold in the next evaluation window.",
            ),
        ))
    p95 = (
        sorted(selected.latencies)[max(0, math.ceil(len(selected.latencies) * .95) - 1)]
        if selected.latencies else None
    )
    if selected.total >= policy.min_requests_per_window and p95 is not None and p95 >= policy.p95_latency_limit_ms:
        candidates.append(IncidentCandidate(
            "latency_p95", "critical" if p95 >= policy.p95_latency_limit_ms * 2 else "warning",
            "Recent p95 latency exceeded threshold", f"latency_p95:{scope}",
            {
                "window_minutes": selected.minutes,
                "p95_latency_ms": p95,
                "threshold_ms": policy.p95_latency_limit_ms,
                "requests": selected.total,
            },
            tuple(route for route, _ in selected.route_counts.most_common(5)),
            (
                "Identify the slowest upstream dependency or route segment.",
                "Verify p95 latency returns below the threshold.",
            ),
        ))

    one_minute = windows.get(1)
    if one_minute and sum(
        count for status, count in one_minute.status_counts.items() if status == 502
    ) >= policy.gateway_502_per_minute:
        count = one_minute.status_counts[502]
        candidates.append(IncidentCandidate(
            "gateway_502_burst", "critical", "Gateway 502 burst detected", f"gateway_502:{scope}",
            {"window_minutes": 1, "count": count, "threshold": policy.gateway_502_per_minute},
            tuple(route for route, _ in one_minute.route_counts.most_common(5)),
            (
                "Verify upstream process health and port binding.",
                "Check for startup crashes or reverse-proxy upstream disconnects.",
            ),
        ))

    patterns = {
        "oom_kill": (
            "critical", ("oomkilled", "out of memory", "exit code 137"),
            "Inspect memory trends and increase allocation or stream large payloads.",
        ),
        "database_pool_starvation": (
            "critical", ("timeout waiting for connection", "queuepool limit reached"),
            "Inspect long-running queries and connection pool utilization.",
        ),
        "schema_mismatch": (
            "critical", ("does not exist", "schema", "migration"),
            "Compare deployed schema version with the application migration state.",
        ),
        "iam_access_denied": (
            "warning", ("accessdenied", "access denied", "403 forbidden", "signature verification failed"),
            "Check service identity, key expiry, and permission policy changes.",
        ),
    }
    cutoff = current - timedelta(minutes=selected.minutes)
    for rule_id, (severity, needles, recommendation) in patterns.items():
        evidence: list[str] = []
        for row in rows:
            timestamp, _, _ = normalize_row(row)
            if timestamp is None or not cutoff <= timestamp <= current:
                continue
            text = " ".join(str(row.get(field, "")) for field in ("message", "event", "error_code", "raw_json")).lower()
            if any(needle in text for needle in needles):
                evidence.append(text[:500])
        if evidence:
            candidates.append(IncidentCandidate(
                rule_id, severity, f"{rule_id.replace('_', ' ').title()} detected",
                f"{rule_id}:{scope}",
                {"window_minutes": selected.minutes, "matches": evidence[:5]},
                (), (recommendation,),
            ))
    return candidates
