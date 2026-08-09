# API Monitoring Agent Implementation Roadmap

This document is an implementation specification for an AI coding agent. It turns the current local log dashboard into a tested, time-aware monitoring and incident-response system.

## Implementation status

The first execution pass has been applied to the repository:

- **Phase 1:** complete — regression suite, pure metrics module, documentation alignment, package configuration, and CI workflow.
- **Phase 2:** core complete — timestamp normalization, configurable rolling windows, freshness state, route/window payloads, and dashboard presentation.
- **Phase 3:** core complete — configurable rules, SQLite incident lifecycle, evaluator process, deduplication, acknowledgement, recovery, and dashboard incident display.
- **Phase 4:** basic endpoint check complete — opt-in single-endpoint synthetic checks are evaluated through the incident engine. Multi-step transactions remain.
- **Phase 5:** basic generic webhook complete — opening/recovery payload delivery is available. Retry history, cooldown updates, and provider adapters remain.
- **Phase 6:** redaction complete — common credential, token, cookie, and payment fields are redacted before CSV persistence. Indexed event storage, retention, and server hardening remain.
- **Phase 7:** baseline CI/package metadata complete. Deployment packaging, load testing, and operational certification remain.
- **API diagnostics Step 1:** complete — extracted `format_source_reference()` to remove the Python f-string quote conflict and added formatting regression coverage.
- **API diagnostics Step 2:** complete — `analyze_logs.py` now detects complete JSON, JSONL, and supported text logs by content, preserves malformed-input warnings, and records `input_format` in `metadata.json`.
- **API diagnostics validation:** complete — syntax compilation, focused assertions, and an end-to-end fixture analysis produced valid Markdown, HTML, and JSON artifacts. The Hermes pytest runner still requires a pytest-enabled virtual environment.

The remaining tasks below are still the authoritative follow-up specification; do not mark them complete without implementing and testing their acceptance criteria.

## 1. Current baseline

The repository already provides:

- JSONL ingestion from one or more configured files.
- Discovery of rotated log siblings.
- Stable SHA-256 record IDs and cumulative CSV storage.
- An HTML dashboard regenerated atomically when the CSV changes.
- Business, developer, and machine-readable dashboard views.
- Aggregate request, error, route, status, and latency metrics.
- Source-code search hints for failed requests.
- A local HTTP server with background dashboard refresh.
- Environment-backed paths and polling intervals.

The existing system is a useful local MVP. Its metrics are lifetime aggregates, however, so old traffic can hide a new incident. It also has no automated test suite, incident lifecycle, synthetic health checks, or external alert delivery.

## 2. Target outcome

Build a system that can:

1. Reliably ingest and normalize production-style events.
2. Calculate rolling metrics for recent time windows.
3. Evaluate configurable alert rules.
4. Open, update, deduplicate, and resolve incidents.
5. Perform optional synthetic HTTP checks.
6. Send opening and recovery notifications.
7. Protect sensitive data and operate predictably at larger volumes.

## 3. Instructions for the implementing AI

Follow these rules during every phase:

1. Inspect the relevant files and current Git status before editing.
2. Preserve unrelated user changes, especially generated fixture logs.
3. Work one phase at a time and keep each change independently testable.
4. Add or update tests with every behavior change.
5. Run the smallest relevant test set after each task and the complete suite at the end of a phase.
6. Do not modify observed application source code or input JSONL files.
7. Never put secrets or unredacted credentials in tests, logs, CSV, HTML, or error messages.
8. Preserve the current command-line interface unless a task explicitly introduces a compatible extension.
9. Prefer Python standard-library implementations unless a dependency produces a clear operational benefit.
10. Update `README.md`, `.env.example`, and `docs/ARCHITECTURE.md` whenever configuration, commands, or architecture changes.
11. Do not start the next phase until the current phase's acceptance criteria pass.

For each task, the AI should report:

- Files changed.
- Behavior implemented.
- Tests added or updated.
- Commands run and their results.
- Remaining risks or deferred work.

## 4. Proposed code organization

Refactor incrementally toward this structure; do not perform a large rewrite in one change.

```text
agent/
├── config.py                 Environment-backed configuration
├── monitor.py                Collector CLI and polling loop
├── dashboard.py              Dashboard CLI and HTTP serving
├── models.py                 Normalized event, metric, and incident models
├── normalization.py          Event parsing, validation, and redaction
├── metrics.py                Windowed aggregation and percentiles
├── rules.py                  Detection rules and evaluator
├── incidents.py              Incident lifecycle and persistence
├── synthetic.py              Optional HTTP health checks
├── notifications.py          Webhook and provider adapters
└── storage.py                Storage interface and implementations
tests/
├── fixtures/
├── test_monitor.py
├── test_dashboard.py
├── test_normalization.py
├── test_metrics.py
├── test_rules.py
├── test_incidents.py
├── test_synthetic.py
├── test_notifications.py
└── test_end_to_end.py
```

Names may be adjusted if the existing design makes another boundary clearer. Avoid circular imports and keep CLI entry points thin.

## 5. Phase 1 — Stabilize the MVP

### Goal

Create a reliable regression baseline before introducing monitoring semantics.

### Task 1.1 — Add the test foundation

Steps:

1. Create a `tests/` directory and small deterministic JSONL/CSV fixtures.
2. Configure `pytest` in a minimal `pyproject.toml` if the project has no root Python configuration.
3. Test `record_id()` with reordered JSON keys and changed values.
4. Test valid, malformed, blank, scalar, and duplicate JSONL records.
5. Test multiple inputs and rotated siblings.
6. Test CSV header creation and append behavior.
7. Test percentile boundary cases and invalid request rows.
8. Test HTML escaping for all log-controlled fields.
9. Test source matching limits and excluded directories.
10. Add an end-to-end test that collects fixtures and renders one dashboard into a temporary directory.

Acceptance criteria:

- Tests never read or write real fixture logs under `logs/`.
- Tests use temporary directories and do not leave runtime artifacts.
- Duplicate input records result in exactly one CSV row.
- Malformed input produces a warning without stopping valid ingestion.
- Generated HTML contains expected metrics and no unescaped injected markup.

### Task 1.2 — Fix configuration and documentation consistency

Steps:

1. Select `reports/api/dashboard.html` as the canonical default because it already matches `agent/config.py` and `.env.example`.
2. Replace conflicting `reports/ecommerce-mock-api/dashboard.html` references (the canonical path is now `reports/api/dashboard.html`).
3. Ensure the documented default input matches `agent/config.py`, or explain that the user must configure it.
4. Document every environment variable used by `scripts/run_monitor.sh` and the Python agents.
5. Add a short troubleshooting section for missing logs, invalid source roots, and occupied dashboard ports.

Acceptance criteria:

- All documentation names the same default CSV and HTML paths.
- Commands copied from the README work from the repository root when the documented inputs exist.
- `.env.example` contains every supported environment setting with safe example values.

### Task 1.3 — Refactor dashboard responsibilities

Steps:

1. Extract percentile and request aggregation logic into `agent/metrics.py`.
2. Introduce typed data structures for aggregate results.
3. Extract diagnostic classification and recommended actions from HTML rendering.
4. Keep HTML rendering as a pure function of aggregates, source references, and configuration.
5. Preserve the existing dashboard output and CLI behavior.

Acceptance criteria:

- Metric and diagnosis functions can be tested without generating HTML.
- `agent/dashboard.py` remains the supported CLI entry point.
- Existing end-to-end tests still pass.

### Task 1.4 — Add continuous integration

Steps:

1. Add a GitHub Actions workflow for the supported Python version.
2. Run unit and end-to-end tests.
3. Add Python linting/format checks and `shellcheck` for the runner script.
4. Ensure CI uses fixtures only and requires no network or model credentials.

Acceptance criteria:

- CI passes on a clean checkout without production secrets.
- A failing test or lint check makes the workflow fail.

## 6. Phase 2 — Rolling-window metrics

### Goal

Detect recent degradation instead of relying only on lifetime totals.

### Task 2.1 — Normalize timestamps and events

Steps:

1. Define normalized timestamp, status, and latency handling for the existing event model; the reusable parser is `agent/normalization.py`.
2. Parse ISO-8601 timestamps into timezone-aware UTC values.
3. Define behavior for missing or invalid timestamps: retain the record but exclude it from rolling-window calculations and emit a warning.
4. Normalize numeric status and latency values safely.
5. Preserve the original event for evidence after redaction.

Acceptance criteria:

- Equivalent timestamps with different offsets are compared correctly.
- Invalid timestamps cannot crash aggregation.
- Normalization behavior is fully covered by table-driven tests.

### Task 2.2 — Calculate rolling metrics

Steps:

1. Add configurable windows with defaults of 1, 5, 15, and 60 minutes.
2. Calculate per window:
   - Request count.
   - Success count and rate.
   - 4xx, 5xx, and total error rates.
   - p50, p95, and p99 latency.
3. Calculate the same metrics by route and service.
4. Compare the active window with the immediately preceding equivalent window.
5. Retain lifetime totals as context, not as the health decision input.
6. Pass an explicit clock into calculation functions so tests remain deterministic.

Acceptance criteria:

- Events exactly on window boundaries follow a documented inclusion rule.
- A recent error spike is visible even when lifetime error rate is low.
- Empty windows return an explicit no-data state rather than zero health impact.

### Task 2.3 — Detect stale telemetry

Steps:

1. Add `TELEMETRY_STALE_AFTER_SECONDS` to configuration.
2. Compare the latest valid event time with the evaluation time.
3. Display `No data`, `Fresh`, or `Stale` status in all dashboard views.
4. Ensure stale telemetry is not reported as a healthy API.

Acceptance criteria:

- Old successful records produce a stale state, not a healthy state.
- The structured payload includes freshness state and latest event time.

### Task 2.4 — Update the dashboard

Steps:

1. Add a selectable or clearly separated view for the configured windows.
2. Add simple dependency-free trend visualization using HTML/CSS or inline SVG.
3. Show route-level recent error and latency hotspots.
4. Keep the business view understandable without observability jargon.
5. Increment the machine payload schema version and document the change.

Acceptance criteria:

- The dashboard clearly separates lifetime totals from recent health.
- All rendered values are derived from tested aggregate objects.
- The page remains self-contained with no remote assets.

## 7. Phase 3 — Detection rules and incident lifecycle

### Goal

Convert recent anomalies into explicit, actionable, deduplicated incidents.

### Task 3.1 — Define configurable policies

Add environment-backed policies such as:

```dotenv
ERROR_RATE_LIMIT_PERCENT=2
P95_LATENCY_LIMIT_MS=500
MIN_REQUESTS_PER_WINDOW=10
ALERT_WINDOW_MINUTES=5
INCIDENT_COOLDOWN_SECONDS=300
```

Steps:

1. Parse and validate every value at startup.
2. Reject negative values and invalid percentages with useful messages.
3. Introduce a minimum sample count to reduce low-volume false positives.
4. Document all defaults and operational tradeoffs.

Acceptance criteria:

- Invalid configuration fails before monitoring starts.
- Tests cover defaults, overrides, and invalid values.

### Task 3.2 — Implement rule evaluation

Implement rules for:

- Recent error-rate threshold.
- Recent p95/p99 latency threshold.
- More than 10 HTTP 502 responses per minute.
- HTTP 504 or gateway-timeout patterns.
- OOM, `OOMKilled`, or exit code 137 evidence.
- Database connection-pool starvation patterns.
- Database schema mismatch patterns.
- IAM/access-denied patterns.

Steps:

1. Give each rule a stable ID, severity, description, and evaluation window.
2. Return structured evidence instead of directly creating HTML or sending alerts.
3. Include affected service and routes when evidence permits.
4. Store only bounded evidence excerpts.
5. Make pattern lists configurable or easy to extend.
6. Test positive matches, near misses, insufficient samples, and recovery conditions.

Acceptance criteria:

- Each rule produces deterministic results from the same events and evaluation time.
- One event may support multiple rules without corrupting incident state.
- Pattern evidence is escaped/redacted before presentation.

### Task 3.3 — Implement incidents

Use a stable incident key composed from rule ID, service, environment, and affected route or component.

Required states:

```text
OPEN -> ACKNOWLEDGED -> RESOLVED
  |                       ^
  +------ repeated -------+
```

Steps:

1. Define incident fields: ID, key, rule, status, severity, opened time, last-seen time, resolved time, evidence, impacted routes, and recommendations.
2. Persist incidents atomically; SQLite is preferred at this stage.
3. Reuse an open incident when the same condition repeats.
4. Add a configurable recovery duration before resolving an incident.
5. Record state transitions in an append-only history table.
6. Add CLI or HTTP-safe actions for acknowledgement if needed.

Acceptance criteria:

- Repeated evaluations do not create duplicate open incidents.
- Recovery resolves the existing incident rather than creating another one.
- Restarting the agent preserves incident state and history.
- Tests exercise opening, repetition, acknowledgement, recovery, and reopening.

### Task 3.4 — Generate incident assessments

Generate both structured JSON and a human-readable report containing:

- Incident ID and severity.
- Application and environment.
- Impacted routes or components.
- Triggering metric and configured threshold.
- Bounded, redacted evidence.
- Diagnostic conclusion with an explicit confidence level.
- Immediate mitigation.
- Validation plan.
- Preventative follow-up.

Do not state that a root cause is proven when evidence only establishes correlation.

Acceptance criteria:

- Every open incident appears in the dashboard and machine payload.
- Reports distinguish measured facts, inferred diagnosis, and recommendations.
- Incident formatting matches the intent of `api_monitoring_agent.md`.

## 8. Phase 4 — Active synthetic monitoring

### Goal

Detect availability failures even when no application traffic is producing logs.

### Task 4.1 — Implement HTTP health checks

Configuration example:

```dotenv
SYNTHETIC_ENABLED=false
SYNTHETIC_URL=https://api.example.test/health
SYNTHETIC_INTERVAL_SECONDS=30
SYNTHETIC_TIMEOUT_SECONDS=5
SYNTHETIC_EXPECTED_STATUS=200
```

Steps:

1. Keep synthetic monitoring disabled by default.
2. Use explicit connection/read timeouts.
3. Classify DNS, connection, TLS, timeout, unexpected-status, and invalid-response failures.
4. Emit normalized synthetic events into the normal metrics/rules pipeline.
5. Avoid logging request headers or response bodies by default.
6. Add a bounded response evidence option for non-sensitive test systems.
7. Mock all network access in unit tests.

Acceptance criteria:

- Synthetic failures open incidents through the same incident engine.
- A successful recovery resolves the relevant incident after the configured recovery period.
- Tests do not make external network requests.

### Task 4.2 — Add synthetic transaction sequences

Steps:

1. Define a declarative format for ordered request steps.
2. Support extracting only explicitly permitted non-secret values between steps.
3. Stop or continue after failure according to configuration.
4. Record duration and result per step and for the entire transaction.
5. Never persist authorization headers or tokens.

Acceptance criteria:

- A failed step identifies its name and failure class.
- Secret values are absent from persisted evidence and reports.

## 9. Phase 5 — Notifications

### Goal

Deliver actionable incident and recovery messages without alert storms.

### Task 5.1 — Create a notification interface

Steps:

1. Define provider-independent opening, update, and recovery messages.
2. Implement a generic JSON webhook first.
3. Include incident ID, severity, application/environment, impacted scope, evidence summary, recommended action, and dashboard URL.
4. Record delivery attempts and outcomes separately from monitored incidents.
5. Add bounded retry with exponential backoff and jitter.

Acceptance criteria:

- Notification delivery failure does not crash monitoring or change incident truth.
- Payload tests verify that secrets and full raw events are absent.

### Task 5.2 — Add alert deduplication and cooldowns

Steps:

1. Send one opening notification for a new incident.
2. Suppress repeated identical notifications during cooldown.
3. Optionally send updates when severity or impacted scope materially changes.
4. Send exactly one recovery notification per resolved occurrence.

Acceptance criteria:

- Repeated evaluations cannot create a notification storm.
- Notification behavior is deterministic under a fake clock.

### Task 5.3 — Add provider adapters

Add Slack, PagerDuty, or Opsgenie only after the generic webhook path is stable. Keep provider-specific payload construction behind the common interface.

Acceptance criteria:

- Provider credentials come only from environment or an approved secret provider.
- Provider adapters have mocked contract tests and actionable error messages.

## 10. Phase 6 — Security, retention, and scale

### Goal

Make the system safe and predictable for production-style data.

### Task 6.1 — Redact sensitive data before persistence

Default redaction targets should include:

- Authorization and proxy-authorization headers.
- Cookies and session identifiers.
- API keys, access tokens, refresh tokens, and passwords.
- Payment card and security-code fields.
- Configurable personal-data fields.

Steps:

1. Redact recursively by case-insensitive key name before creating `raw_json`.
2. Add configurable key patterns without allowing unsafe default disablement.
3. Consider bounded value-pattern detection for common bearer tokens and card numbers.
4. Apply redaction before CSV, database, HTML, incident, and notification writes.
5. Add adversarial nested-object and array tests.

Acceptance criteria:

- Known sensitive fixtures never appear in any generated artifact.
- Redaction does not mutate the original object supplied by the caller.

### Task 6.2 — Introduce a storage abstraction

Steps:

1. Define interfaces for event and incident persistence.
2. Keep CSV export for interoperability.
3. Use SQLite as the primary indexed local store when volume warrants it.
4. Index timestamp, event type, service, route, status, request ID, and error code.
5. Store per-source file identity and byte offset to avoid full rereads.
6. Detect truncation and rotation without losing or duplicating records.
7. Provide a one-time CSV migration/import command.

Acceptance criteria:

- Restarting resumes from stored offsets.
- Rotation and truncation tests demonstrate no silent data loss.
- Queries for recent windows do not load the full historical dataset into memory.

### Task 6.3 — Add retention and bounded evidence

Steps:

1. Configure event, incident, and delivery-history retention independently.
2. Delete or archive data in bounded batches.
3. Preserve incident summaries after raw evidence expires if policy permits.
4. Expose current database size and oldest/newest event times.

Acceptance criteria:

- Retention tests use a fake clock and temporary database.
- Cleanup cannot target paths outside the configured runtime directory.

### Task 6.4 — Harden dashboard serving

Steps:

1. Continue binding to localhost by default.
2. Add security headers and a restrictive Content Security Policy.
3. Make source excerpts configurable and disabled for production by default.
4. Add optional authentication only through a reviewed design.
5. Add `/healthz` and `/readyz` endpoints that reveal no sensitive data.

Acceptance criteria:

- The server exposes only documented routes.
- Security headers are covered by HTTP handler tests.

## 11. Phase 7 — Packaging and operations

### Goal

Make deployment, upgrades, and troubleshooting repeatable.

Steps:

1. Add a root package definition and pinned supported dependency ranges.
2. Provide a container image or documented system-service configuration.
3. Run collector, evaluator, dashboard, and synthetic checks under a clear supervisor model.
4. Add graceful shutdown and startup recovery tests.
5. Emit structured operational logs for the monitoring system itself.
6. Document backup, restore, migration, retention, and rollback procedures.
7. Add load tests for expected event volume and dashboard query latency.
8. Define service-level objectives for ingestion delay, evaluation delay, and notification delivery.

Acceptance criteria:

- A clean environment can install, configure, start, verify, and stop the system using documented commands.
- Restart tests preserve events and open incidents.
- The monitor's own failure is observable through its health endpoint and process exit status.

## 12. Cross-phase test scenarios

Maintain these end-to-end scenarios as the system evolves:

1. **Healthy traffic:** successful requests produce healthy recent metrics and no incident.
2. **Recent error spike:** historical health plus recent 5xx failures opens an error-rate incident.
3. **Latency degradation:** slow successful traffic opens a latency incident without inventing an error-rate incident.
4. **Malformed telemetry:** malformed records create warnings while valid neighboring records are processed.
5. **Rotation:** records before and after rotation are ingested exactly once.
6. **Stale telemetry:** old success data produces a stale/no-data state.
7. **Gateway failure:** a 502 burst opens one deduplicated incident and later resolves it.
8. **Synthetic outage:** timeout opens an availability incident; recovery sends one recovery event.
9. **Sensitive evidence:** nested tokens, cookies, and card-like fields never reach stored or rendered output.
10. **Restart:** event offsets and incident lifecycle survive process restart.

## 13. Definition of done for every phase

A phase is complete only when:

- Its acceptance criteria pass.
- New and existing automated tests pass.
- Lint and formatting checks pass.
- Documentation and `.env.example` match behavior.
- Generated artifacts and fixture logs are not accidentally committed.
- No secrets or sensitive fixture values appear in test output.
- The AI provides a concise implementation summary and identifies any remaining limitations.

## 14. Recommended execution order

Use this order because later work depends on the models and guarantees introduced earlier:

1. Tests and documentation consistency.
2. Metrics/diagnosis refactoring.
3. Rolling windows and telemetry freshness.
4. Configurable detection rules.
5. Incident lifecycle and persistence.
6. Incident dashboard and machine payload.
7. Synthetic health checks.
8. Generic webhook notifications and cooldowns.
9. Redaction and retention hardening.
10. Indexed storage and file-offset ingestion.
11. Provider-specific integrations.
12. Deployment packaging and operational certification.

The first product milestone should include phases 1 through 3. At that point, the repository will have a tested monitoring core that detects recent incidents and tracks their lifecycle. Synthetic checks, notifications, and production hardening can then build on stable contracts rather than dashboard-specific logic.
