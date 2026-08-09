# E-commerce API Diagnostic Agent

This project monitors an e-commerce mock API with three cooperating processes: a collector stores every new log record in one cumulative CSV, an evaluator detects rolling-window anomalies and maintains incidents, and a dashboard agent reads the CSV/incident store and updates one HTML report.

The mock API and traffic generator are local test fixtures and are excluded from version control. Production inputs are configured through environment variables, without changing agent code.

The collector checks the API log every **30 seconds**. The dashboard watches the CSV and rewrites the same HTML file only when the CSV changes.

## Project structure

```text
agent/
├── monitor.py       JSONL-to-CSV collector
├── dashboard.py     CSV-to-HTML dashboard agent
└── hermes/          Hermes Agent framework and api-log-diagnostics skill
mock_api/            Observed e-commerce API source
error_generator/
└── gen_api_logs.py  Error and traffic generator
logs/
├── api.jsonl        API and application JSONL input
└── domain-events.jsonl  Business-event fixture (not yet correlated)
scripts/
└── run_monitor.sh   Continuous 30-second testing entry point
reports/             One continuously updated HTML dashboard
runtime/             Cumulative logs.csv and SQLite incident state
docs/
└── ARCHITECTURE.md  Mermaid architecture documentation
```

## Requirements

- Python 3.11 or newer.
- The included API and error-generator logs.
- No external network connection is required for log analysis.
- Hermes model credentials are needed only when running the complete interactive Hermes framework; the deterministic monitor works without them.

## Inputs

The monitor reads:

- `logs/api.jsonl` — configured request and application events, including rotated siblings such as `api.jsonl.1`.
- Additional API JSONL files may be supplied through `API_LOG_PATHS`.
- `logs/domain-events.jsonl` is a fixture for future correlation and is not currently ingested by the collector.
- `mock_api/` — source code searched for matching routes and error definitions.

## Run one collection and dashboard update

Create a report immediately and exit:

```bash
python3 agent/monitor.py --once
python3 agent/dashboard.py --once
```

## Run continuously for testing

Check for new log content every 30 seconds:

```bash
./scripts/run_monitor.sh
```

Press `Ctrl+C` to stop.

## Configure a production API

Copy `.env.example` to `.env`, then set `API_LOG_PATHS` to the production JSONL log path (multiple paths use the operating system path separator) and `API_SOURCE_ROOT` to the application's source checkout:

```bash
cp .env.example .env
./scripts/run_monitor.sh
```

The runner loads `.env`. Command-line options such as `--api-log`, `--source-root`, `--csv`, and `--html` still override the environment-backed defaults when invoking either Python agent directly. The agent reads local or mounted log files; it does not require network access to the production API.

The two agents:

1. Read every valid JSON object from the source log.
2. Use a stable SHA-256 record ID to append only unseen records to `runtime/logs.csv`.
3. Preserve common fields as columns and every original field in `raw_json`.
4. Read the CSV independently and calculate request, error, route, and latency metrics.
5. Evaluate rolling windows and persist deduplicated incidents in `runtime/incidents.sqlite`.
6. Atomically update `reports/api/dashboard.html` instead of creating timestamped reports.
7. Serve the dashboard locally and update its content in the background without reloading the page.

## Reports

The pipeline maintains only these active artifacts:

```text
runtime/logs.csv
reports/api/dashboard.html
```

The HTML contains three fronts in the same live page: a non-technical business summary, detailed developer diagnostics, and a structured JSON payload for another agent. Recent request rows are clickable and reveal the original log JSON plus relevant application `file:line` matches for failed requests. Source matches are investigation candidates, not automatic proof of faulty code. The page has no remote scripts, fonts, or tracking. While the runner is active, open `http://127.0.0.1:8000/`; it checks for changed dashboard content every two seconds and updates without reloading.

The evaluator uses recent windows and configurable thresholds to open, deduplicate, acknowledge, and resolve incidents in `runtime/incidents.sqlite`. Input records are redacted for common credentials and payment secrets before CSV persistence; record IDs still derive from the original event so rereads remain stable.

## Change the interval

The testing runner passes `--interval 30`. For example, to check every five minutes instead:

```bash
python3 agent/monitor.py --interval 300
```

The dashboard agent checks the CSV every two seconds by default, but does no work while it is unchanged.

## Main commands

```bash
# Collect current unseen records, then update the dashboard
python3 agent/monitor.py --once
python3 agent/dashboard.py --once

# Evaluate incidents once against the current CSV
python3 agent/evaluator.py --once

# Continuous 30-second test monitoring
./scripts/run_monitor.sh

# Run the error generator when a new synthetic stream is needed
python3 error_generator/gen_api_logs.py --out-dir error_generator/logs

# Run the dependency-free regression suite
python3 -m unittest discover -s tests -v
```

The error generator runs until interrupted with `Ctrl+C`.

Synthetic checks are disabled by default. Set `SYNTHETIC_ENABLED=true` and configure `SYNTHETIC_URL` in `.env` to enable an opt-in health check. Set `ALERT_WEBHOOK_URL` to deliver new and recovered incident notifications to a generic JSON webhook.

## Safety behavior

- Input logs and mock API source code are read-only.
- The monitor does not automatically modify application code.
- HTML values are escaped.
- Duplicate source records are not appended to the CSV.
- CSV and HTML writes are flushed or atomic so the agents do not consume partial output.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the data flow and component diagrams.
See [docs/IMPLEMENTATION_ROADMAP.md](docs/IMPLEMENTATION_ROADMAP.md) for the staged implementation plan.

## Troubleshooting

- **Missing log:** set `API_LOG_PATHS` to an existing JSONL file, or pass `--api-log` directly. The collector validates each configured source at startup.
- **Invalid source root:** set `API_SOURCE_ROOT` to an existing directory. The dashboard uses it only for bounded source-code investigation hints.
- **Port already in use:** set `DASHBOARD_PORT` to another local port, or run `python3 agent/dashboard.py --once` without `--serve`.
- **No request metrics:** records are retained, but only `event=http_request` rows with numeric `status` and `latency_ms` are included in request aggregates.
