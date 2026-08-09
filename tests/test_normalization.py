import unittest
from datetime import datetime, timezone

from agent.metrics import rolling_metrics, telemetry_freshness
from agent.normalization import normalize_row, parse_timestamp


class NormalizationTests(unittest.TestCase):
    def test_timestamps_are_converted_to_utc(self):
        self.assertEqual(parse_timestamp("2026-08-09T12:00:00-03:00"), datetime(2026, 8, 9, 15, tzinfo=timezone.utc))
        self.assertIsNone(parse_timestamp("not-a-time"))
        self.assertEqual(
            normalize_row({"status": "200", "latency_ms": "1.5", "ts": "2026-08-09T12:00:00Z"})[1:],
            (200, 1.5),
        )

    def test_rolling_window_boundaries_and_freshness(self):
        now = datetime(2026, 8, 9, 12, tzinfo=timezone.utc)
        rows = [
            {
                "event": "http_request", "ts": "2026-08-09T11:59:00Z",
                "status": "500", "latency_ms": "100", "route": "/bad",
            },
            {
                "event": "http_request", "ts": "2026-08-09T11:54:59Z",
                "status": "200", "latency_ms": "20", "route": "/old",
            },
            {"event": "log", "ts": "invalid", "status": "", "latency_ms": "", "route": "/ignored"},
        ]
        windows = rolling_metrics(rows, now, (1, 5))
        self.assertEqual(windows[1].total, 1)
        self.assertEqual(windows[5].total, 1)
        self.assertEqual(telemetry_freshness(rows, now, 120)["state"], "Fresh")
        self.assertEqual(telemetry_freshness(rows, now, 30)["state"], "Stale")


if __name__ == "__main__":
    unittest.main()
