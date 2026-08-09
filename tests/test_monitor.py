import csv
import json
import tempfile
import unittest
from pathlib import Path

from agent.monitor import collect, log_family, read_known_ids, record_id


class MonitorTests(unittest.TestCase):
    def test_record_id_is_independent_of_key_order(self):
        self.assertEqual(record_id({"a": 1, "b": 2}), record_id({"b": 2, "a": 1}))
        self.assertNotEqual(record_id({"a": 1}), record_id({"a": 2}))

    def test_collect_skips_invalid_lines_and_exact_duplicates(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "api.jsonl"
            destination = root / "runtime" / "logs.csv"
            record = {"event": "http_request", "status": 200, "latency_ms": 4, "route": "/ok"}
            source.write_text("\n".join([
                json.dumps(record),
                "not-json",
                json.dumps(["not", "an", "object"]),
                json.dumps(record),
                "",
            ]) + "\n", encoding="utf-8")
            added, warnings = collect(source, destination, set())
            self.assertEqual(added, 1)
            self.assertEqual(len(warnings), 2)
            with destination.open(newline="", encoding="utf-8") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 1)
            self.assertEqual(len(read_known_ids(destination)), 1)
            added_again, warnings_again = collect(source, destination, read_known_ids(destination))
            self.assertEqual((added_again, warnings_again), (0, warnings))

    def test_log_family_orders_rotations_before_active_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            active = root / "api.jsonl"
            active.write_text("{}\n", encoding="utf-8")
            (root / "api.jsonl.1").write_text("{}\n", encoding="utf-8")
            self.assertEqual([path.name for path in log_family(active)], ["api.jsonl.1", "api.jsonl"])

    def test_collect_redacts_sensitive_values_before_persistence(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "api.jsonl"
            destination = root / "logs.csv"
            source.write_text(
                json.dumps({
                    "event": "http_request", "status": 200, "latency_ms": 1,
                    "message": "Bearer secret-token", "password": "secret",
                }) + "\n",
                encoding="utf-8",
            )
            collect(source, destination, set())
            content = destination.read_text(encoding="utf-8")
            self.assertNotIn("secret-token", content)
            self.assertNotIn("secret", content)


if __name__ == "__main__":
    unittest.main()
