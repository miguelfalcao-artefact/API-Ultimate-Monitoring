#!/usr/bin/env python3
"""Evaluate the cumulative CSV and maintain the incident store."""

from __future__ import annotations

import argparse
import csv
import json
import time
from datetime import datetime, timezone
from pathlib import Path

try:
    from .config import (
        CSV_PATH,
        INCIDENT_DB_PATH,
        alert_webhook_url,
        incident_recovery_seconds,
        monitoring_service,
        rolling_windows_minutes,
        synthetic_settings,
    )
    from .incidents import IncidentStore
    from .metrics import rolling_metrics
    from .notifications import incident_payload, send_webhook
    from .rules import IncidentCandidate, RulePolicy, evaluate_rules
    from .synthetic import check_endpoint
except ImportError:  # pragma: no cover - exercised by direct CLI execution.
    from config import (
        CSV_PATH,
        INCIDENT_DB_PATH,
        alert_webhook_url,
        incident_recovery_seconds,
        monitoring_service,
        rolling_windows_minutes,
        synthetic_settings,
    )
    from incidents import IncidentStore
    from metrics import rolling_metrics
    from notifications import incident_payload, send_webhook
    from rules import IncidentCandidate, RulePolicy, evaluate_rules
    from synthetic import check_endpoint


def evaluate_once(csv_path: Path, database_path: Path) -> dict[str, object]:
    """Evaluate one CSV snapshot and persist current incident state."""
    with csv_path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    requests = [row for row in rows if row.get("event") == "http_request"]
    now = datetime.now(timezone.utc)
    windows = rolling_metrics(requests, now, rolling_windows_minutes())
    service, environment = monitoring_service()
    candidates = evaluate_rules(
        rows, windows, RulePolicy.from_environment(), service=service,
        environment=environment, now=now,
    )
    store = IncidentStore(database_path)
    synthetic_enabled, synthetic_url, synthetic_timeout, synthetic_expected = synthetic_settings()
    if synthetic_enabled:
        synthetic = check_endpoint(synthetic_url, synthetic_timeout, synthetic_expected)
        if not synthetic.ok:
            candidates.append(IncidentCandidate(
                "synthetic_availability", "critical", "Synthetic health check failed",
                f"synthetic:{service}:{environment}",
                {
                    "url": synthetic.url, "status": synthetic.status,
                    "error_code": synthetic.error_code, "message": synthetic.message,
                },
                (), ("Verify DNS, connectivity, TLS, and application health endpoint status.",),
            ))
    existing_keys = {incident["incident_key"] for incident in store.open_incidents()}
    incidents = [store.observe(candidate, now) for candidate in candidates]
    resolved = store.resolve_recovered((candidate.key for candidate in candidates), now, incident_recovery_seconds())
    webhook = alert_webhook_url()
    deliveries = []
    if webhook:
        for candidate, incident in zip(candidates, incidents):
            if candidate.key not in existing_keys:
                delivery = send_webhook(webhook, incident_payload(incident, "incident_opened"))
                deliveries.append({
                    "incident_id": incident["incident_id"], "event": "incident_opened",
                    "delivered": delivery.delivered, "status": delivery.status, "error": delivery.error,
                })
        for incident in resolved:
            delivery = send_webhook(webhook, incident_payload(incident, "incident_resolved"))
            deliveries.append({
                "incident_id": incident["incident_id"], "event": "incident_resolved",
                "delivered": delivery.delivered, "status": delivery.status, "error": delivery.error,
            })
    return {
        "status": "EVALUATED", "candidates": len(candidates), "opened_or_updated": incidents,
        "resolved": resolved, "deliveries": deliveries, "open": store.open_incidents(),
        "database": str(database_path),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate rolling API metrics and maintain incidents")
    parser.add_argument("--csv", type=Path, default=CSV_PATH)
    parser.add_argument("--incidents-db", type=Path, default=INCIDENT_DB_PATH)
    parser.add_argument("--interval", type=float, default=2.0)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    if args.interval < 0.2:
        parser.error("interval must be at least 0.2 seconds")
    csv_path, database_path = args.csv.resolve(), args.incidents_db.resolve()
    while True:
        try:
            if csv_path.exists():
                print(json.dumps(evaluate_once(csv_path, database_path), ensure_ascii=False), flush=True)
            else:
                print(json.dumps({"status": "WAITING_FOR_CSV", "csv": str(csv_path)}), flush=True)
                if args.once:
                    return 1
        except (OSError, ValueError) as exc:
            print(json.dumps({"status": "ERROR", "error": type(exc).__name__, "message": str(exc)}), flush=True)
            if args.once:
                return 1
        if args.once:
            return 0
        try:
            time.sleep(args.interval)
        except KeyboardInterrupt:
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
