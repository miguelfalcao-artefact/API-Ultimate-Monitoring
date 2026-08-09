import unittest
from unittest.mock import patch

from agent.normalization import redact_record
from agent.notifications import incident_payload
from agent.synthetic import check_endpoint


class SecuritySyntheticTests(unittest.TestCase):
    def test_redaction_is_recursive_and_does_not_mutate_input(self):
        original = {
            "headers": {"Authorization": "Bearer abc"},
            "nested": [{"password": "secret"}], "message": "Bearer xyz",
        }
        safe = redact_record(original)
        self.assertEqual(original["headers"]["Authorization"], "Bearer abc")
        self.assertNotIn("abc", str(safe))
        self.assertNotIn("secret", str(safe))
        self.assertEqual(safe["message"], "[REDACTED]")

    @patch("agent.synthetic.urllib.request.urlopen")
    def test_synthetic_success_is_classified(self, urlopen):
        response = urlopen.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = b"ok"
        result = check_endpoint("https://example.test/health")
        self.assertTrue(result.ok)
        self.assertEqual(result.error_code, "")

    def test_notification_payload_is_bounded(self):
        payload = incident_payload({
            "incident_id": "INC-1", "severity": "warning", "status": "OPEN",
            "title": "Issue", "impacted_routes": [], "evidence": {"x": 1},
            "recommendations": [],
        }, "opened")
        self.assertEqual(payload["event"], "opened")
        self.assertNotIn("raw_json", payload)


if __name__ == "__main__":
    unittest.main()
