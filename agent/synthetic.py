"""Opt-in synthetic HTTP health checks."""

from __future__ import annotations

import time
import urllib.error
import urllib.request
from dataclasses import dataclass


@dataclass(frozen=True)
class SyntheticResult:
    """Safe, bounded result that can be converted into a monitoring event."""

    url: str
    status: int | None
    latency_ms: float
    ok: bool
    error_code: str = ""
    message: str = ""

    def event(self) -> dict[str, object]:
        return {
            "event": "synthetic_check", "ts": "", "method": "GET", "path": self.url,
            "status": self.status or "", "latency_ms": round(self.latency_ms, 2),
            "error_code": self.error_code, "message": self.message,
        }


def check_endpoint(url: str, timeout_seconds: float = 5.0, expected_status: int = 200) -> SyntheticResult:
    """Check one endpoint without persisting headers or response bodies."""
    started = time.monotonic()
    request = urllib.request.Request(url, method="GET", headers={"User-Agent": "api-monitor-synthetic/1"})
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            status = int(response.status)
            response.read(1)
        return SyntheticResult(
            url, status, (time.monotonic() - started) * 1000,
            status == expected_status,
            "" if status == expected_status else "unexpected_status",
            f"HTTP {status}",
        )
    except urllib.error.HTTPError as exc:
        return SyntheticResult(
            url, exc.code, (time.monotonic() - started) * 1000,
            False, "unexpected_status", f"HTTP {exc.code}",
        )
    except urllib.error.URLError as exc:
        reason = str(exc.reason).lower()
        code = "timeout" if "timed out" in reason or "timeout" in reason else "connection_error"
        return SyntheticResult(url, None, (time.monotonic() - started) * 1000, False, code, reason[:200])
    except TimeoutError:
        return SyntheticResult(url, None, (time.monotonic() - started) * 1000, False, "timeout", "request timed out")
