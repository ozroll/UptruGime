"""Tests for service-relevant Meta ad copy (offline, no network)."""
import unittest

from core.ad_generator import MetaAdCampaignEngine
from core.meta_client import MetaClient
from core.site_builder import pick_theme


def offline_engine():
    engine = MetaAdCampaignEngine(client=MetaClient())
    engine.client.api_key = ""  # force local templates, ignore repo config
    return engine


LEADS = [
    {"name": "Daveyton Panel Beaters", "category": "Automotive Repair",
     "location": "Daveyton, Benoni", "phone": "+27 11 555 0192"},
    {"name": "Ekurhuleni Fit Gym", "category": "Fitness & Health",
     "location": "Daveyton Mall Area", "phone": "+27 11 555 0144"},
    {"name": "Zemed Fresh Bakery", "category": "Food & Bakery",
     "location": "Benoni Central", "phone": "+27 11 555 0188"},
    {"name": "Benoni Braids & Beauty", "category": "Beauty & Hair",
     "location": "Benoni Central", "phone": "+27 73 555 0163"},
    {"name": "Daveyton Mobile Clinic", "category": "Health Services",
     "location": "Daveyton, Benoni", "phone": "+27 60 555 0155"},
    {"name": "Chris Hani Plumbing Works", "category": "Home Services",
     "location": "Daveyton, Gauteng", "phone": "+27 79 555 0171"},
]


class TestServiceRelevantAds(unittest.TestCase):
    def test_headline_names_real_service(self):
        engine = offline_engine()
        for lead in LEADS:
            with self.subTest(lead=lead["name"]):
                creative = engine.generate_campaign_strategy(
                    lead, 600)["ad_creative"]
                services = [t for t, _ in
                            pick_theme(lead["category"])["services"]]
                headline = creative["headline"]
                self.assertIn(lead["name"].split(":")[0][:20], headline)
                self.assertTrue(
                    any(s in headline for s in services),
                    "headline names no offered service: %s" % headline)
                self.assertLessEqual(len(headline), 60)

    def test_primary_text_names_two_services_and_cta(self):
        engine = offline_engine()
        for lead in LEADS:
            with self.subTest(lead=lead["name"]):
                creative = engine.generate_campaign_strategy(
                    lead, 600)["ad_creative"]
                services = [t.lower() for t, _ in
                            pick_theme(lead["category"])["services"]]
                text = creative["primary_text"].lower()
                hits = sum(1 for s in services if s in text)
                self.assertGreaterEqual(hits, 2)
                self.assertIn("whatsapp", text)

    def test_gym_gets_fitness_copy_not_clinic(self):
        engine = offline_engine()
        creative = engine.generate_campaign_strategy(LEADS[1], 600)[
            "ad_creative"]
        blob = (creative["headline"] + " " + creative["primary_text"]).lower()
        self.assertIn("gym", blob)
        self.assertNotIn("consultation", blob)

    def test_ai_prompt_lists_services(self):
        engine = offline_engine()
        prompt = engine._build_prompt(LEADS[0], 600)
        self.assertIn("Panel Beating", prompt)
        self.assertIn("specific service", prompt)

    def test_shape_unchanged(self):
        engine = offline_engine()
        plan = engine.generate_campaign_strategy(LEADS[0], 600)
        for key in ("campaign_name", "objective", "targeting", "budget",
                    "ad_creative"):
            self.assertIn(key, plan)
        for key in ("headline", "primary_text", "call_to_action",
                    "whatsapp_destination"):
            self.assertIn(key, plan["ad_creative"])
        self.assertIn("wa.me/27115550192",
                      plan["ad_creative"]["whatsapp_destination"])


if __name__ == "__main__":
    unittest.main()
