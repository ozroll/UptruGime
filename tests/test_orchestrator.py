"""Tests for the discovery orchestrator (no network access)."""

import os
import unittest
from unittest import mock

from core.business_auditor import AIBusinessAuditor
from core.orchestrator import LocalBusinessDiscoveryOrchestrator


class FakeClient:
    def __init__(self, text="<html>ai preview</html>", configured=True):
        self.text = text
        self.is_configured = configured
        self.model = "muse-spark-1.3"
        self.prompts = []

    def generate_text(self, prompt, **kwargs):
        self.prompts.append(prompt)
        return self.text


class FakeAuditor:
    def __init__(self):
        self.calls = []

    def perform_deep_audit(self, lead):
        self.calls.append(lead)
        return {"fake": "audit"}


def profile(**overrides):
    base = {"name": "Daveyton Auto Repairs", "category": "Mechanic",
            "location": "Daveyton, Gauteng", "website": None}
    base.update(overrides)
    return base


class TestOrchestrator(unittest.TestCase):
    def test_track_a_online_builds_ai_preview(self):
        client = FakeClient()
        orch = LocalBusinessDiscoveryOrchestrator(client=client)
        result = orch.discover_and_route(profile())
        self.assertIn("Track A", result["track_assigned"])
        self.assertFalse(result["has_website"])
        self.assertEqual(result["preview_html"], "<html>ai preview</html>")
        self.assertEqual(len(client.prompts), 1)
        self.assertIn("Daveyton Auto Repairs", client.prompts[0])
        self.assertEqual(result["audit_or_preview_data"]["status"], "Greenfield Lead")

    def test_track_a_offline_uses_local_builder(self):
        orch = LocalBusinessDiscoveryOrchestrator(client=FakeClient(configured=False))
        result = orch.discover_and_route(profile())
        self.assertIn("Track A", result["track_assigned"])
        self.assertIn("Daveyton Auto Repairs", result["preview_html"])
        self.assertIn("<title>", result["preview_html"])
        self.assertIn("tailwindcss.com", result["preview_html"])

    def test_track_a_website_variants(self):
        for website in (None, "", "   ", "none", "None", "NONE"):
            with self.subTest(website=website):
                orch = LocalBusinessDiscoveryOrchestrator(
                    client=FakeClient(configured=False))
                result = orch.discover_and_route(profile(website=website))
                self.assertIn("Track A", result["track_assigned"])
                self.assertFalse(result["has_website"])

    def test_track_b_with_website(self):
        auditor = FakeAuditor()
        orch = LocalBusinessDiscoveryOrchestrator(client=FakeClient(), auditor=auditor)
        result = orch.discover_and_route(profile(website="https://shop.test"))
        self.assertIn("Track B", result["track_assigned"])
        self.assertTrue(result["has_website"])
        self.assertIsNone(result["preview_html"])
        self.assertEqual(result["audit_or_preview_data"], {"fake": "audit"})
        self.assertEqual(len(auditor.calls), 1)
        self.assertTrue(auditor.calls[0]["has_website"])
        self.assertEqual(auditor.calls[0]["website_url"], "https://shop.test")

    def test_pricing_tiers_and_meta_status(self):
        orch = LocalBusinessDiscoveryOrchestrator(client=FakeClient(configured=False),
                                                  auditor=FakeAuditor())
        result = orch.discover_and_route(profile())
        tiers = result["zar_pricing_tiers"]
        self.assertEqual(tiers["tier_1_website_only"]["price_zar"], 1500.00)
        self.assertEqual(tiers["tier_2_website_and_ads"]["price_zar"], 3500.00)
        self.assertEqual(tiers["tier_3_full_enterprise_loop"]["price_zar"], 6500.00)
        meta = result["meta_channel_verification"]
        self.assertFalse(meta["facebook_page_verified"])
        self.assertFalse(meta["whatsapp_business_api_connected"])
        self.assertIn("recommendation", meta)

    def test_defaults(self):
        orch = LocalBusinessDiscoveryOrchestrator(client=FakeClient(configured=False),
                                                  auditor=FakeAuditor())
        result = orch.discover_and_route({})
        self.assertEqual(result["business_name"], "Unknown Business")
        self.assertEqual(result["category"], "General Retail")
        self.assertIn("Track A", result["track_assigned"])

    def test_default_wiring_uses_repo_classes(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            orch = LocalBusinessDiscoveryOrchestrator()
        self.assertEqual(orch.client.model, "muse-spark-1.3")
        self.assertIsInstance(orch.auditor, AIBusinessAuditor)


if __name__ == "__main__":
    unittest.main()
