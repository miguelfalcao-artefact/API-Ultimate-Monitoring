import unittest

from agent.metrics import aggregate_requests, error_origin, percentile


class MetricsTests(unittest.TestCase):
    def test_percentile_uses_nearest_rank(self):
        self.assertIsNone(percentile([], 0.5))
        self.assertEqual(percentile([3, 1, 2], 0.5), 2)
        self.assertEqual(percentile([1, 2, 3, 4], 0.95), 4)
        with self.assertRaises(ValueError):
            percentile([1], 0)

    def test_aggregate_ignores_invalid_request_rows(self):
        rows = [
            {"status": "200", "latency_ms": "10", "route": "/ok"},
            {"status": "500", "latency_ms": "50", "route": "/bad", "error_code": "internal_error"},
            {"status": "bad", "latency_ms": "1", "route": "/invalid"},
        ]
        result = aggregate_requests(rows)
        self.assertEqual(result.total, 2)
        self.assertEqual(result.successes, 1)
        self.assertEqual(result.failures, 1)
        self.assertEqual(result.error_counts["internal_error"], 1)
        self.assertEqual(result.route_counts["/bad"], 1)

    def test_error_origin_is_explicitly_inferred(self):
        self.assertEqual(error_origin(500, "internal_error"), ("Server / application", "high"))
        self.assertEqual(error_origin(429, "rate_limit_exceeded")[1], "medium")


if __name__ == "__main__":
    unittest.main()
