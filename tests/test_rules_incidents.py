import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from agent.incidents import IncidentStore
from agent.metrics import rolling_metrics
from agent.rules import IncidentCandidate, RulePolicy, evaluate_rules


class RulesIncidentTests(unittest.TestCase):
    def test_error_rule_and_incident_deduplication(self):
        now = datetime(2026, 8, 9, 12, tzinfo=timezone.utc)
        rows = [{
            "event": "http_request", "ts": "2026-08-09T11:59:00Z",
            "status": "500", "latency_ms": "10", "route": "/checkout",
        } for _ in range(3)]
        candidates = evaluate_rules(
            rows, rolling_metrics(rows, now, (1, 5)),
            RulePolicy(error_rate_limit_percent=1, min_requests_per_window=1), now=now,
        )
        self.assertEqual([candidate.rule_id for candidate in candidates], ["error_rate"])
        with tempfile.TemporaryDirectory() as directory:
            store = IncidentStore(Path(directory) / "incidents.sqlite")
            first = store.observe(candidates[0], now)
            second = store.observe(candidates[0], now)
            self.assertEqual(first["incident_id"], second["incident_id"])
            self.assertEqual(len(store.open_incidents()), 1)
            resolved = store.resolve_recovered([], datetime(2026, 8, 9, 12, 1, tzinfo=timezone.utc), recovery_seconds=0)
            self.assertEqual(resolved[0]["status"], "RESOLVED")

    def test_candidate_is_a_side_effect_free_evidence_object(self):
        candidate = IncidentCandidate("test", "warning", "Test", "test:api", {"value": 1})
        self.assertEqual(candidate.key, "test:api")
        self.assertEqual(candidate.evidence["value"], 1)

    def test_rule_policy_reads_environment_overrides(self):
        original = {name: os.environ.get(name) for name in ("ERROR_RATE_LIMIT_PERCENT", "MIN_REQUESTS_PER_WINDOW")}
        try:
            os.environ["ERROR_RATE_LIMIT_PERCENT"] = "7.5"
            os.environ["MIN_REQUESTS_PER_WINDOW"] = "3"
            policy = RulePolicy.from_environment()
            self.assertEqual(policy.error_rate_limit_percent, 7.5)
            self.assertEqual(policy.min_requests_per_window, 3)
        finally:
            for name, value in original.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value


if __name__ == "__main__":
    unittest.main()
