"""Normalization helpers for timestamped monitoring records."""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Mapping


_SENSITIVE_KEY = re.compile(
    r"(?:authorization|proxy[-_]authorization|cookie|set-cookie|password|passwd|secret|"
    r"token|api[-_]?key|access[-_]?key|refresh[-_]?token|card[-_]?number|"
    r"security[-_]?code|cvv)",
    re.IGNORECASE,
)
_BEARER = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE)


def parse_timestamp(value: object) -> datetime | None:
    """Parse an ISO-8601 timestamp and return an aware UTC datetime.

    Invalid or absent timestamps return ``None`` so the source event can still
    be retained as evidence while being excluded from time-window metrics.
    """
    if not isinstance(value, str) or not value.strip():
        return None
    candidate = value.strip()
    if candidate.endswith("Z"):
        candidate = candidate[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def normalize_row(row: Mapping[str, object]) -> tuple[datetime | None, int | None, float | None]:
    """Return normalized timestamp, status, and latency values for a CSV row."""
    timestamp = parse_timestamp(row.get("ts"))
    try:
        status = int(str(row["status"]))
    except (KeyError, TypeError, ValueError):
        status = None
    try:
        latency = float(str(row["latency_ms"]))
    except (KeyError, TypeError, ValueError):
        latency = None
    return timestamp, status, latency


def redact_record(value: object, *, replacement: str = "[REDACTED]") -> object:
    """Return a recursively redacted copy suitable for persistence/rendering."""
    if isinstance(value, Mapping):
        return {
            str(key): replacement if _SENSITIVE_KEY.search(str(key))
            else redact_record(item, replacement=replacement)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact_record(item, replacement=replacement) for item in value]
    if isinstance(value, tuple):
        return tuple(redact_record(item, replacement=replacement) for item in value)
    if isinstance(value, str):
        return _BEARER.sub(replacement, value)
    return value
