"""Pure request aggregation helpers shared by the dashboard and tests."""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Iterable

try:  # Supports both package imports and direct CLI execution.
    from .normalization import normalize_row
except ImportError:  # pragma: no cover - exercised by the CLI entry point.
    from normalization import normalize_row


ERROR_MEANINGS = {
    "rate_limit_exceeded": "Traffic exceeded the configured API limit.",
    "payment_declined": "A payment provider or payment rule rejected the charge.",
    "insufficient_stock": "The requested quantity was not available.",
    "internal_error": "The server failed while processing the request.",
    "validation_error": "Submitted data did not satisfy the API rules.",
    "not_found": "The requested resource was not found.",
    "invalid_status_transition": "The operation was not valid for the resource's current state.",
}


def percentile(values: list[float], fraction: float) -> float | None:
    """Return the nearest-rank percentile, or ``None`` for an empty sample."""
    if not values:
        return None
    if not 0 < fraction <= 1:
        raise ValueError("fraction must be greater than 0 and at most 1")
    ordered = sorted(values)
    return round(ordered[max(0, math.ceil(len(ordered) * fraction) - 1)], 2)


def error_origin(status: int, error: str) -> tuple[str, str]:
    """Classify observable origin without claiming that a person caused an error."""
    if status >= 500 or error == "internal_error":
        return "Server / application", "high"
    if status == 429 or error == "rate_limit_exceeded":
        return "Client automation / script traffic", "medium"
    if status in (400, 402, 404, 409, 422):
        return "User or business request", "medium"
    return "Unknown", "low"


@dataclass
class RequestAggregate:
    """Validated request rows and their lifetime aggregate counters."""

    valid: list[tuple[dict[str, str], int, float]]
    total: int
    successes: int
    failures: int
    latencies: list[float]
    status_counts: Counter[int]
    error_groups: Counter[tuple[int, str, str]]
    error_counts: Counter[str]
    route_counts: Counter[str]

    @property
    def success_rate(self) -> float:
        return 100 * self.successes / self.total if self.total else 0.0

    @property
    def error_rate(self) -> float:
        return 100 * self.failures / self.total if self.total else 0.0


@dataclass
class WindowMetrics:
    """Request measurements for one inclusive recent time window."""

    minutes: int
    start: datetime
    end: datetime
    total: int
    successes: int
    failures: int
    latencies: list[float]
    status_counts: Counter[int]
    route_counts: Counter[str]
    latest_event: datetime | None

    @property
    def success_rate(self) -> float:
        return 100 * self.successes / self.total if self.total else 0.0

    @property
    def error_rate(self) -> float:
        return 100 * self.failures / self.total if self.total else 0.0

    def as_payload(self) -> dict[str, object]:
        return {
            "minutes": self.minutes,
            "start": self.start.isoformat().replace("+00:00", "Z"),
            "end": self.end.isoformat().replace("+00:00", "Z"),
            "total_requests": self.total,
            "successes": self.successes,
            "failures": self.failures,
            "success_rate_percent": round(self.success_rate, 2),
            "error_rate_percent": round(self.error_rate, 2),
            "p50_latency_ms": percentile(self.latencies, 0.50),
            "p95_latency_ms": percentile(self.latencies, 0.95),
            "p99_latency_ms": percentile(self.latencies, 0.99),
            "http_statuses": dict(sorted(self.status_counts.items())),
            "routes": [{"route": route, "count": count} for route, count in self.route_counts.most_common()],
            "latest_event": self.latest_event.isoformat().replace("+00:00", "Z") if self.latest_event else None,
        }


def rolling_metrics(
    rows: Iterable[dict[str, str]],
    now: datetime | None = None,
    windows_minutes: Iterable[int] = (1, 5, 15, 60),
) -> dict[int, WindowMetrics]:
    """Calculate request metrics for inclusive ``[now-window, now]`` windows.

    Rows with missing/invalid timestamps, status, or latency remain stored but
    are excluded from rolling request metrics. ``now`` is normalized to UTC.
    """
    end = now or datetime.now(timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    end = end.astimezone(timezone.utc)
    normalized = []
    for row in rows:
        timestamp, status, latency = normalize_row(row)
        if timestamp is not None and status is not None and latency is not None:
            normalized.append((row, timestamp, status, latency))
    result: dict[int, WindowMetrics] = {}
    for minutes in windows_minutes:
        if minutes <= 0:
            raise ValueError("window durations must be positive")
        start = end - timedelta(minutes=minutes)
        selected = [
            (row, timestamp, status, latency)
            for row, timestamp, status, latency in normalized
            if start <= timestamp <= end
        ]
        status_counts = Counter(status for _, _, status, _ in selected)
        route_counts = Counter((row.get("route") or row.get("path") or "unknown") for row, _, _, _ in selected)
        latencies = [latency for _, _, _, latency in selected]
        result[minutes] = WindowMetrics(
            minutes=minutes,
            start=start,
            end=end,
            total=len(selected),
            successes=sum(200 <= status < 300 for _, _, status, _ in selected),
            failures=sum(status >= 400 for _, _, status, _ in selected),
            latencies=latencies,
            status_counts=status_counts,
            route_counts=route_counts,
            latest_event=max((timestamp for _, timestamp, _, _ in selected), default=None),
        )
    return result


def telemetry_freshness(
    rows: Iterable[dict[str, str]], now: datetime | None = None,
    stale_after_seconds: int = 120,
) -> dict[str, object]:
    """Classify valid telemetry as ``No data``, ``Fresh``, or ``Stale``."""
    if stale_after_seconds < 0:
        raise ValueError("stale_after_seconds must not be negative")
    end = now or datetime.now(timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    end = end.astimezone(timezone.utc)
    timestamps = [timestamp for row in rows if (timestamp := normalize_row(row)[0]) is not None]
    latest = max(timestamps, default=None)
    if latest is None:
        state = "No data"
        age = None
    else:
        age = max(0.0, (end - latest).total_seconds())
        state = "Fresh" if age <= stale_after_seconds else "Stale"
    return {
        "state": state,
        "latest_event": latest.isoformat().replace("+00:00", "Z") if latest else None,
        "age_seconds": round(age, 2) if age is not None else None,
        "stale_after_seconds": stale_after_seconds,
    }


def aggregate_requests(rows: Iterable[dict[str, str]]) -> RequestAggregate:
    """Parse valid ``http_request`` rows and calculate dashboard aggregates.

    Rows with non-numeric status or latency are retained by the collector but
    excluded from request metrics, matching the MVP's documented behavior.
    """
    valid: list[tuple[dict[str, str], int, float]] = []
    for row in rows:
        try:
            status, latency = int(row["status"]), float(row["latency_ms"])
        except (KeyError, TypeError, ValueError):
            continue
        valid.append((row, status, latency))

    total = len(valid)
    successes = sum(200 <= status < 300 for _, status, _ in valid)
    failures = sum(status >= 400 for _, status, _ in valid)
    latencies = [latency for _, _, latency in valid]
    status_counts = Counter(status for _, status, _ in valid)
    error_groups = Counter(
        (status, row.get("error_code") or f"http_{status}", row.get("route") or row.get("path") or "unknown")
        for row, status, _ in valid
        if status >= 400
    )
    error_counts = Counter({
        name: sum(count for (_, error, _), count in error_groups.items() if error == name)
        for _, name, _ in error_groups
    })
    route_counts = Counter((row.get("route") or row.get("path") or "unknown") for row, _, _ in valid)
    return RequestAggregate(
        valid, total, successes, failures, latencies, status_counts,
        error_groups, error_counts, route_counts,
    )
