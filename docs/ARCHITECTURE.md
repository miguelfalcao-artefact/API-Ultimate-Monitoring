# API Monitoring Project Architecture

The runtime has a collector, evaluator, and dashboard process. The collector polls explicitly configured JSONL logs every 30 seconds and appends unseen, redacted records to one cumulative CSV. The evaluator watches the CSV, evaluates recent windows, and maintains incident state. The dashboard watches the CSV and incident store and atomically replaces one HTML dashboard when new information arrives.

```mermaid
flowchart LR
    Log["API JSONL log"] -->|"poll every 30 seconds"| Collector["Collector agent<br/>agent/monitor.py"]
    Collector -->|"append unseen records"| CSV["runtime/logs.csv<br/>cumulative source of truth"]
    CSV -->|"watch for changes"| Dashboard["Dashboard agent<br/>agent/dashboard.py"]
    Dashboard -->|"atomic update"| HTML["reports/api/dashboard.html"]
    CSV -->|"evaluate rolling windows"| Evaluator["Rule evaluator<br/>agent/evaluator.py"]
    Evaluator -->|"persist lifecycle"| Incidents["runtime/incidents.sqlite"]
    Incidents --> Dashboard
    HTML -->|"HTTP on localhost:8000"| Browser
    Browser -->|"background fetch every 2 seconds"| HTML
```

Each CSV row has a SHA-256 `record_id`. This lets the collector safely reread the source after restarts or log rotation without duplicating records. Frequently queried values have dedicated columns; `raw_json` preserves the complete original record.

The dashboard processes `http_request` rows into three fronts: a plain-language business view, an engineering view with full error evidence, and a structured JSON payload for downstream agents. It presents cumulative request counts, success and error rates, p50/p95/p99 latency, status totals, errors, routes, and the latest 100 requests. It also calculates configurable rolling windows (default 1, 5, 15, and 60 minutes) and marks telemetry as fresh, stale, or unavailable. It never reads the JSONL input directly. Its local HTTP page fetches changed content in the background, so the browser does not reload. Request aggregation is implemented in the pure functions in `agent/metrics.py`, keeping calculations testable independently from HTML rendering.

## Runtime

```bash
./scripts/run_monitor.sh
```

The script loads `.env` when present, starts both agents, and stops both when interrupted. Configuration is environment-backed:

- `API_LOG_PATHS`: one or more JSONL logs (OS path separator delimited)
- `API_SOURCE_ROOT`: application source used for matching error codes and routes
- `MONITOR_CSV_PATH`: cumulative CSV (default `runtime/logs.csv`)
- `DASHBOARD_HTML_PATH`: generated report (default `reports/api/dashboard.html`)
- `COLLECTOR_INTERVAL_SECONDS`: collector interval (default 30)
- `DASHBOARD_INTERVAL_SECONDS`: dashboard interval (default 2)
- `DASHBOARD_HOST`: local dashboard bind address (default `127.0.0.1`)
- `DASHBOARD_PORT`: local dashboard port (default `8000`)
- `EVALUATOR_INTERVAL_SECONDS`: incident evaluation interval (default `2`)
- `INCIDENT_DB_PATH`: SQLite incident store (default `runtime/incidents.sqlite`)
- `INCIDENT_RECOVERY_SECONDS`: quiet period before resolving an incident (default `120`)
- `APP_NAME`: service label used in incidents (default `api`)
- `ENVIRONMENT_NAME`: environment label used in incidents (default `local`)
- `ERROR_RATE_LIMIT_PERCENT`: recent error-rate threshold (default `2`)
- `P95_LATENCY_LIMIT_MS`: recent p95 latency threshold (default `500`)
- `MIN_REQUESTS_PER_WINDOW`: minimum sample size before metric alerts (default `10`)
- `ALERT_WINDOW_MINUTES`: metric alert window (default `5`)
- `GATEWAY_502_PER_MINUTE`: one-minute 502 burst threshold (default `10`)
- `SYNTHETIC_ENABLED`: opt-in active health checking (default `false`)
- `SYNTHETIC_URL`: health-check URL when synthetic monitoring is enabled
- `SYNTHETIC_TIMEOUT_SECONDS`: synthetic request timeout (default `5`)
- `SYNTHETIC_EXPECTED_STATUS`: expected synthetic status (default `200`)
- `ALERT_WEBHOOK_URL`: optional generic JSON incident webhook
- `ROLLING_WINDOWS_MINUTES`: comma-separated positive windows (default `1,5,15,60`)
- `TELEMETRY_STALE_AFTER_SECONDS`: maximum event age before stale state (default `120`)

For deterministic one-shot execution:

```bash
python3 agent/monitor.py --once
python3 agent/dashboard.py --once
```
