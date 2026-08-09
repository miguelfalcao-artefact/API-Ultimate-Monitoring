import importlib.util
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
