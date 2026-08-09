import csv
import tempfile
import unittest
from pathlib import Path

from agent.dashboard import find_source_references, render
from agent.monitor import FIELDS, collect


class DashboardTests(unittest.TestCase):
    def test_collect_to_dashboard_end_to_end(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "api.jsonl"
            csv_path = root / "runtime" / "logs.csv"
            source.write_text(
                '{"event":"http_request","status":200,"latency_ms":8,"route":"/health"}\n',
                encoding="utf-8",
            )
            added, warnings = collect(source, csv_path, set())
            document, requests = render(csv_path, root)
            self.assertEqual((added, warnings, requests), (1, [], 1))
            self.assertIn("/health", document)

    def test_source_references_are_limited_and_exclude_dependencies(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "app.py").write_text("/checkout\n/checkout\n/checkout\n/checkout\n", encoding="utf-8")
            excluded = root / "node_modules"
            excluded.mkdir()
            (excluded / "bad.js").write_text("/checkout\n", encoding="utf-8")
            refs = find_source_references(root, {"/checkout"})
            self.assertEqual(len(refs["/checkout"]), 3)
            self.assertTrue(all("node_modules" not in item[0] for item in refs["/checkout"]))

    def test_render_escapes_log_controlled_html(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            csv_path = root / "logs.csv"
            row = {field: "" for field in FIELDS}
            row.update({
                "event": "http_request", "status": "500", "latency_ms": "12",
                "route": "<script>alert(1)</script>", "error_code": "internal_error",
                "raw_json": '{"message":"<img src=x>"}',
            })
            with csv_path.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=FIELDS)
                writer.writeheader()
                writer.writerow(row)
            document, requests = render(csv_path, root)
            self.assertEqual(requests, 1)
            self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", document)
            self.assertNotIn("<script>alert(1)</script>", document)
            self.assertIn("schema_version", document)

    def test_old_telemetry_is_not_reported_as_healthy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            csv_path = root / "logs.csv"
            row = {field: "" for field in FIELDS}
            row.update({
                "event": "http_request", "ts": "2020-01-01T00:00:00Z",
                "status": "200", "latency_ms": "1", "route": "/old",
            })
            with csv_path.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=FIELDS)
                writer.writeheader()
                writer.writerow(row)
            document, _ = render(csv_path, root)
            self.assertIn("Stale telemetry", document)


if __name__ == "__main__":
    unittest.main()
