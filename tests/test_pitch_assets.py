"""Tests for Netlify deploys and the pitch PDF (no network)."""

import os
import tempfile
import unittest
from unittest import mock

from core import netlify_adapter
from core.pdf_report import build_pitch_pdf

PACK = {
    "lead": {"name": "Daveyton Panel Beaters", "category": "Automotive Repair",
             "location": "Daveyton, Benoni", "phone": "+27 11 555 0192",
             "priority": "high", "priority_reason": "No working website."},
    "routing": {"track_assigned": "Track A (No Website)",
                "zar_pricing_tiers": {
                    "tier_1_website_only": {"name": "Tier 1", "price_zar": 1500,
                                            "features": ["Landing page"]},
                    "tier_2_website_and_ads": {"name": "Tier 2",
                                               "price_zar": 3500,
                                               "features": ["Ads"]},
                    "tier_3_full_enterprise_loop": {"name": "Tier 3",
                                                    "price_zar": 6500,
                                                    "features": ["CRM"]}}},
    "audit": {"loopholes_identified": ["Zero digital footprint."],
              "strategic_recommendations": ["Deploy landing page."],
              "recommended_automations": ["AI deployer."],
              "growth_prediction": "+50 inquiries.",
              "pitch_hook": "Sawubona!",
              "compliance_notice": "POPIA compliant prospecting."},
    "campaign": {"campaign_name": "UpTru_Growth_X",
                 "objective": "OUTCOME_LEADS",
                 "targeting": {"geo_location": "15km", "age": "18-55",
                               "placement": "FB/IG"},
                 "budget": {"estimated_daily_spend": "R 20 / day"},
                 "ad_creative": {"headline": "Trusted Repairs",
                                 "primary_text": "Message us!"}},
    "reach": {"reach_low": 10000, "reach_high": 17000,
              "whatsapp_chats_low": 120, "whatsapp_chats_high": 340,
              "monthly_budget_zar": 600, "note": "Model estimate.",
              "ladder": [{"budget": 300, "reach_low": 5000, "reach_high": 8500},
                         {"budget": 600, "reach_low": 10000,
                          "reach_high": 17000}]},
    "outreach": {"target_phone": "27115550192",
                 "whatsapp_message": "Sawubona!",
                 "email": {"subject": "Your preview"}},
    "trust": {"trust_score": 95, "risk_level": "Low",
              "findings": [{"code": "x", "severity": "low",
                            "detail": "fine"}]},
}


class FakeResponse:
    def __init__(self, status_code=201, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload or {}
        self.text = text

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise Exception("HTTP %s" % self.status_code)


class TestNetlify(unittest.TestCase):
    def _env(self):
        return {"NETLIFY_AUTH_TOKEN": "tok", "NETLIFY_SITE_ID": "site1"}

    def test_missing_config_degrades(self):
        with mock.patch.dict(os.environ, {"NETLIFY_AUTH_TOKEN": "",
                                           "NETLIFY_SITE_ID": ""}):
            report = netlify_adapter.deploy_folder("generated_sites")
        self.assertFalse(report["available"])
        self.assertIn("NETLIFY_AUTH_TOKEN", report["error"])

    def test_missing_folder(self):
        with mock.patch.dict(os.environ, self._env()):
            report = netlify_adapter.deploy_folder("/nonexistent-dir-xyz")
        self.assertFalse(report["available"])

    def test_deploy_uploads_required_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "index.html"), "w") as f:
                f.write("<html></html>")
            created = {"id": "dep1", "ssl_url": "https://demo.netlify.app",
                       "required": ["/index.html"]}
            with mock.patch.dict(os.environ, self._env()):
                with mock.patch("core.netlify_adapter.requests") as req:
                    req.post.return_value = FakeResponse(201, created)
                    req.put.return_value = FakeResponse(200, {})
                    report = netlify_adapter.deploy_folder(tmp)
        self.assertTrue(report["available"])
        self.assertEqual(report["site_url"], "https://demo.netlify.app")
        self.assertEqual(req.put.call_count, 1)
        put_url = req.put.call_args.args[0]
        self.assertIn("/deploys/dep1/files/index.html", put_url)

    def test_rejected_deploy_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "index.html"), "w") as f:
                f.write("<html></html>")
            with mock.patch.dict(os.environ, self._env()):
                with mock.patch("core.netlify_adapter.requests") as req:
                    req.post.return_value = FakeResponse(401, {}, "bad")
                    report = netlify_adapter.deploy_folder(tmp)
        self.assertFalse(report["available"])
        self.assertIn("401", report["error"])

    def test_public_url_for(self):
        self.assertEqual(
            netlify_adapter.public_url_for("https://demo.netlify.app", "a_b"),
            "https://demo.netlify.app/a_b/")


class TestPitchPdf(unittest.TestCase):
    def test_pdf_structure_and_content(self):
        pdf = build_pitch_pdf(PACK)
        self.assertTrue(pdf.startswith(b"%PDF-1.4"))
        self.assertTrue(pdf.rstrip().endswith(b"%%EOF"))
        self.assertIn(b"Daveyton Panel Beaters", pdf)
        self.assertIn(b"Business audit", pdf)
        self.assertIn(b"Meta campaign", pdf)
        self.assertIn(b"Packages", pdf)

    def test_pdf_survives_empty_pack(self):
        pdf = build_pitch_pdf({})
        self.assertTrue(pdf.startswith(b"%PDF-1.4"))
        self.assertTrue(pdf.rstrip().endswith(b"%%EOF"))

    def test_endpoint_validates_and_names_file(self):
        import server

        ok, result, status = server.validate_pitch_pdf(dict(PACK))
        self.assertTrue(ok)
        self.assertEqual(status, 200)
        self.assertEqual(result["filename"], "pitch-daveyton_panel_beaters.pdf")
        self.assertTrue(result["pdf_bytes"].startswith(b"%PDF-1.4"))
        ok, _, status = server.validate_pitch_pdf({})
        self.assertFalse(ok)
        self.assertEqual(status, 400)

    def test_watermark_present_in_builder(self):
        from core.site_builder import build_website

        html = build_website({"name": "X", "category": "Services",
                              "location": "Y", "phone": ""})
        self.assertIn("Temporary Preview by UpTru 2.0", html)


if __name__ == "__main__":
    unittest.main()
