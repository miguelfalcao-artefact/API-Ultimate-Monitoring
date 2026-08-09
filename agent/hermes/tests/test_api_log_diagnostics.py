import importlib.util
import json
from pathlib import Path


SCRIPT_PATH = Path(__file__).parents[1] / "skills/devops/api-log-diagnostics/scripts/analyze_logs.py"
SPEC = importlib.util.spec_from_file_location("api_log_diagnostics_analyze_logs", SCRIPT_PATH)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_format_source_reference_replaces_backticks():
    reference = {"file": "app/routes.py", "line": 42, "excerpt": "return `unsafe`"}

    assert MODULE.format_source_reference(reference) == "  - `app/routes.py:42` — `return 'unsafe'`"
    assert reference["excerpt"] == "return `unsafe`"


def test_markdown_error_evidence_formats_multiple_references():
    details = [{
        "status": 500,
        "error_code": "internal_error",
        "endpoint": "/checkout",
        "count": 2,
        "meaning": "server failure",
        "sample": {"timestamp": "now", "request_id": "req-1", "latency_ms": 10, "chaos_event": "none"},
        "code_references": [
            {"file": "app/routes.py", "line": 42, "excerpt": "raise RuntimeError"},
            {"file": "app/payments.py", "line": 9, "excerpt": "return `failure`"},
        ],
    }]

    evidence = MODULE.markdown_error_evidence(details)

    assert "`app/routes.py:42`" in evidence
    assert "`app/payments.py:9` — `return 'failure'`" in evidence


def test_markdown_error_evidence_uses_no_reference_fallback():
    details = [{
        "status": 404,
        "error_code": "not_found",
        "endpoint": "/missing",
        "count": 1,
        "meaning": "missing resource",
        "sample": {"timestamp": "now", "request_id": "req-2", "latency_ms": 3, "chaos_event": "none"},
        "code_references": [],
    }]

    evidence = MODULE.markdown_error_evidence(details)

    assert "No matching source line was found" in evidence


def test_detect_input_format_and_parse_complete_json(tmp_path):
    path = tmp_path / "request.json"
    path.write_text(json.dumps({"status": 201, "latency_ms": 12.5, "path": "/orders"}), encoding="utf-8")

    assert MODULE.detect_input_format(path) == "json"
    records, warnings = MODULE.parse_requests(path)
    assert records[0]["status"] == 201
    assert warnings == []


def test_analysis_metadata_declares_detected_format(tmp_path):
    source = tmp_path / "request.log"
    output = tmp_path / "diagnostics"
    source.write_text("GET /health status=200 latency=2ms\n", encoding="utf-8")

    metadata = MODULE.analyze(source, output)

    assert metadata["input_format"] == "text"
    assert (output / "metadata.json").exists()


def test_detect_input_format_and_parse_jsonl_with_quality_warning(tmp_path):
    path = tmp_path / "requests.data"
    path.write_text('{"status":200,"latency_ms":3}\nnot-json\n{"status":500,"latency_ms":8}\n', encoding="utf-8")

    assert MODULE.detect_input_format(path) == "jsonl"
    records, warnings = MODULE.parse_requests(path)
    assert len(records) == 2
    assert warnings == ["line 2: malformed JSON"]


def test_detect_input_format_and_parse_text_log(tmp_path):
    path = tmp_path / "service.log"
    path.write_text("2026-08-09T12:00:00Z request_id=req-7 GET /health status=503 latency=42ms\n", encoding="utf-8")

    assert MODULE.detect_input_format(path) == "text"
    records, warnings = MODULE.parse_requests(path)
    assert records == [{
        "status": 503,
        "latency_ms": 42.0,
        "message": "2026-08-09T12:00:00Z request_id=req-7 GET /health status=503 latency=42ms",
        "ts": "2026-08-09T12:00:00Z",
        "request_id": "req-7",
        "path": "/health",
    }]
    assert warnings == []


def test_text_parser_counts_unsupported_nonblank_lines(tmp_path):
    path = tmp_path / "service.log"
    path.write_text("startup complete\nGET /health status=200 latency=2ms\n", encoding="utf-8")

    records, warnings = MODULE.parse_requests(path)
    assert len(records) == 1
    assert warnings == ["line 1: unsupported text log record"]
