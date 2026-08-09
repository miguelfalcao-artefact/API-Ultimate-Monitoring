"""Environment-backed paths shared by the monitoring agents."""

from __future__ import annotations

import os
from pathlib import Path


# Relative environment paths are anchored here so commands work from any cwd.
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def path_setting(name: str, default: str) -> Path:
    """Read a path setting, resolving relative values from the project root."""
    value = Path(os.environ.get(name, default)).expanduser()
    return value if value.is_absolute() else PROJECT_ROOT / value


def log_paths() -> list[Path]:
    """Return one or more JSONL inputs from the platform path separator list."""
    # No bundled fixture is assumed; production or test inputs must be explicit.
    configured = os.environ.get("API_LOG_PATHS", "")
    return [
        path if path.is_absolute() else PROJECT_ROOT / path
        for item in configured.split(os.pathsep)
        if item.strip()
        for path in [Path(item.strip()).expanduser()]
    ]


# Defaults keep generated data inside ignored project directories.
CSV_PATH = path_setting("MONITOR_CSV_PATH", "runtime/logs.csv")
HTML_PATH = path_setting("DASHBOARD_HTML_PATH", "reports/api/dashboard.html")
SOURCE_ROOT = path_setting("API_SOURCE_ROOT", ".")
INCIDENT_DB_PATH = path_setting("INCIDENT_DB_PATH", "runtime/incidents.sqlite")


def rolling_windows_minutes() -> tuple[int, ...]:
    """Return configured rolling windows, falling back to the MVP defaults."""
    raw = os.environ.get("ROLLING_WINDOWS_MINUTES", "1,5,15,60")
    try:
        windows = tuple(sorted({int(item.strip()) for item in raw.split(",") if item.strip()}))
    except ValueError as exc:
        raise ValueError("ROLLING_WINDOWS_MINUTES must be a comma-separated list of integers") from exc
    if not windows or any(window <= 0 for window in windows):
        raise ValueError("ROLLING_WINDOWS_MINUTES must contain positive integers")
    return windows


def telemetry_stale_after_seconds() -> int:
    """Return the maximum age before telemetry is marked stale."""
    try:
        value = int(os.environ.get("TELEMETRY_STALE_AFTER_SECONDS", "120"))
    except ValueError as exc:
        raise ValueError("TELEMETRY_STALE_AFTER_SECONDS must be an integer") from exc
    if value < 0:
        raise ValueError("TELEMETRY_STALE_AFTER_SECONDS must not be negative")
    return value


def incident_recovery_seconds() -> int:
    """Return the quiet period required before resolving an incident."""
    try:
        value = int(os.environ.get("INCIDENT_RECOVERY_SECONDS", "120"))
    except ValueError as exc:
        raise ValueError("INCIDENT_RECOVERY_SECONDS must be an integer") from exc
    if value < 0:
        raise ValueError("INCIDENT_RECOVERY_SECONDS must not be negative")
    return value


def monitoring_service() -> tuple[str, str]:
    """Return configured service and environment labels for incidents."""
    return os.environ.get("APP_NAME", "api"), os.environ.get("ENVIRONMENT_NAME", "local")


def synthetic_settings() -> tuple[bool, str, float, int]:
    """Return opt-in synthetic check settings."""
    enabled = os.environ.get("SYNTHETIC_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}
    url = os.environ.get("SYNTHETIC_URL", "").strip()
    try:
        timeout = float(os.environ.get("SYNTHETIC_TIMEOUT_SECONDS", "5"))
        expected = int(os.environ.get("SYNTHETIC_EXPECTED_STATUS", "200"))
    except ValueError as exc:
        raise ValueError("synthetic timeout and expected status must be numeric") from exc
    if enabled and not url:
        raise ValueError("SYNTHETIC_URL is required when SYNTHETIC_ENABLED is true")
    if timeout <= 0 or not 100 <= expected <= 599:
        raise ValueError("synthetic timeout must be positive and expected status must be valid")
    return enabled, url, timeout, expected


def alert_webhook_url() -> str:
    """Return an optional generic incident webhook URL."""
    return os.environ.get("ALERT_WEBHOOK_URL", "").strip()
