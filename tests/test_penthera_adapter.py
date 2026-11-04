"""Tests for the UpTru Penthera adapter (no network, no Node needed)."""

import json
import os
import tempfile
import unittest
from unittest import mock

from core import penthera_adapter


class FakeProc:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class TestParseOutput(unittest.TestCase):
    def test_json_array_maps_to_uptru_schema(self):
        stdout = json.dumps([
            {"rule": "no-leaked-secret", "severity": "high",
             "message": "API key in file", "file": "app.js:12"},
            {"ruleId": "missing-header", "level": "low",
             "title": "no hsts", "path": "index.html"},
        ])
        findings = penthera_adapter.parse_output(stdout)
        self.assertEqual(len(findings), 2)
        self.assertEqual(findings[0]["code"], "penthera:no-leaked-secret")
        self.assertEqual(findings[0]["severity"], "high")
        self.assertEqual(findings[0]["deduction"], 25)
        self.assertEqual(findings[0]["engine"], "penthera")
        self.assertEqual(findings[0]["evidence"], "app.js:12")
        self.assertEqual(findings[1]["severity"], "low")

    def test_object_with_results_list(self):
        stdout = json.dumps({"results": [
            {"check": "xss-sink", "severity": "medium", "text": "sink found"},
        ]})
        findings = penthera_adapter.parse_output(stdout)
        self.assertEqual(len(findings), 1)
        self.assertTrue(findings[0]["code"].startswith("penthera:"))

    def test_plain_text_falls_back_to_notes(self):
        findings = penthera_adapter.parse_output("line one\n\nline two\n")
        self.assertEqual(len(findings), 2)
        self.assertEqual(findings[0]["code"], "penthera:note")

    def test_empty_and_garbage_never_raise(self):
        self.assertEqual(penthera_adapter.parse_output(""), [])
        self.assertEqual(penthera_adapter.parse_output("   "), [])
        self.assertEqual(penthera_adapter.parse_output("{}"), [])


class TestScanPath(unittest.TestCase):
    def test_missing_target_raises(self):
        with self.assertRaises(FileNotFoundError):
            penthera_adapter.scan_path("/nonexistent-target-xyz")

    def test_disabled_returns_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"UPTRU_PENTHERA_ENABLED": "0"}):
                report = penthera_adapter.scan_path(tmp)
        self.assertFalse(report["available"])
        self.assertEqual(report["findings"], [])

    def test_success_parses_findings(self):
        stdout = json.dumps([{"rule": "r1", "severity": "low", "message": "m"}])
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"UPTRU_PENTHERA_ENABLED": "1"}):
                with mock.patch("core.penthera_adapter._run",
                                return_value=(FakeProc(0, stdout), "")):
                    report = penthera_adapter.scan_path(tmp)
        self.assertTrue(report["available"])
        self.assertEqual(len(report["findings"]), 1)
        self.assertEqual(report["findings"][0]["engine"], "penthera")

    def test_tool_missing_degrades_gracefully(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"UPTRU_PENTHERA_ENABLED": "1"}):
                with mock.patch("core.penthera_adapter._run",
                                return_value=(None, "command not found: npx")):
                    report = penthera_adapter.scan_path(tmp)
        self.assertFalse(report["available"])
        self.assertEqual(report["findings"], [])
        self.assertIn("npx", report["error"])

    def test_is_available_false_when_disabled(self):
        with mock.patch.dict(os.environ, {"UPTRU_PENTHERA_ENABLED": "false"}):
            self.assertFalse(penthera_adapter.is_available())


if __name__ == "__main__":
    unittest.main()
