import unittest

from handoverkit.report import render_html, render_markdown


class ReportTests(unittest.TestCase):
    def report(self):
        return {
            "repo": "demo",
            "head_sha": "abcd123",
            "person": "Bob",
            "truck_factor": 1,
            "risks": [
                {"path": "src/low.py", "score": 20.0, "bucket": "Low"},
                {"path": "scripts/backup.sh", "score": 90.0, "bucket": "High"},
            ],
        }

    def test_markdown_orders_risks_and_includes_high_risk_checklist(self):
        text = render_markdown(self.report())
        self.assertLess(text.index("scripts/backup.sh"), text.index("src/low.py"))
        self.assertIn("Walk through `scripts/backup.sh`", text)
        self.assertIn("only a proxy", text)

    def test_html_escapes_untrusted_repository_data(self):
        report = self.report()
        report["person"] = '<script>alert("x")</script>'
        html = render_html(report)
        self.assertNotIn("<script>alert", html)
        self.assertIn("&lt;script&gt;", html)

    def test_missing_fields_are_rejected(self):
        with self.assertRaises(ValueError):
            render_html({})
