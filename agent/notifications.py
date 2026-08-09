"""Provider-independent webhook notification delivery."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass


@dataclass(frozen=True)
class DeliveryResult:
    delivered: bool
    status: int | None
    error: str = ""


def incident_payload(incident: dict[str, object], event: str, dashboard_url: str = "") -> dict[str, object]:
    """Build a bounded notification payload from an incident representation."""
    return {
        "event": event,
        "incident_id": incident.get("incident_id"),
        "severity": incident.get("severity"),
        "status": incident.get("status"),
        "title": incident.get("title"),
        "impacted_routes": incident.get("impacted_routes", []),
        "evidence": incident.get("evidence", {}),
        "recommendations": incident.get("recommendations", []),
        "dashboard_url": dashboard_url,
    }


def send_webhook(url: str, payload: dict[str, object], timeout_seconds: float = 5.0) -> DeliveryResult:
    """Send JSON to a configured webhook; caller decides retry policy."""
    request = urllib.request.Request(
        url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "api-monitor/1"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            return DeliveryResult(200 <= response.status < 300, int(response.status))
    except urllib.error.HTTPError as exc:
        return DeliveryResult(False, exc.code, f"HTTP {exc.code}")
    except (urllib.error.URLError, TimeoutError) as exc:
        return DeliveryResult(False, None, str(exc)[:200])
