"""Tests for the local website builder (no network)."""

import unittest

from core.site_builder import build_website, pick_theme
from core.validator import HTMLValidator

LEAD = {
    "name": "Daveyton Mobile Clinic",
    "category": "Health Services",
    "location": "Daveyton, Benoni",
    "phone": "+27 60 555 0155",
}


class TestSiteBuilder(unittest.TestCase):
    def test_passes_validator(self):
        html = build_website(LEAD)
        valid, message = HTMLValidator().validate_html(html)
        self.assertTrue(valid, message)

    def test_uses_lead_information(self):
        html = build_website(LEAD)
        self.assertIn("Daveyton Mobile Clinic", html)
        self.assertIn("Health Services", html)
        self.assertIn("Daveyton, Benoni", html)
        self.assertIn("+27 60 555 0155", html)
        self.assertIn("wa.me/27605550155", html)

    def test_category_themes_differ(self):
        health = build_website(LEAD)
        bakery = build_website({"name": "Zemed", "category": "Food & Bakery",
                                "location": "Benoni", "phone": "+27115550188"})
        auto = build_website({"name": "Kasi", "category": "Automotive Repair",
                              "location": "Daveyton", "phone": ""})
        self.assertIn("clinic", health.lower())
        self.assertIn("fresh", bakery.lower())
        self.assertIn("vehicle", auto.lower())
        self.assertNotIn("wa.me", auto)  # no phone, no chat button
        for page in (health, bakery, auto):
            self.assertTrue(HTMLValidator().validate_html(page)[0])

    def test_theme_picker(self):
        self.assertEqual(pick_theme("Health Services")["color"], "#0f766e")
        self.assertEqual(pick_theme("Automotive Repair")["color"], "#b91c1c")
        self.assertIn("Fresh", pick_theme("Food & Bakery")["tagline"])
        self.assertEqual(pick_theme("Unknown Thing")["color"], "#b45309")

    def test_hero_image_embedded_when_supplied(self):
        html = build_website(LEAD, hero_url="https://img.test/hero.jpg")
        self.assertIn('<img src="https://img.test/hero.jpg"', html)

    def test_hero_fallback_without_image(self):
        html = build_website(LEAD)
        self.assertIn("heroflat", html)
        self.assertNotIn("<img", html)

    def test_handles_missing_fields(self):
        html = build_website({})
        self.assertIn("Local Business", html)
        self.assertTrue(HTMLValidator().validate_html(html)[0])

    def test_attractive_sections_present(self):
        html = build_website(LEAD)
        for marker in ('class="nav"', 'class="badge"', 'OUR SERVICES',
                       'WHY NEIGHBOURS CHOOSE US', 'class="testi"',
                       'sample review on this demo site', 'class="wafloat"',
                       'id="services"', 'id="visit"', 'id="contact"'):
            self.assertIn(marker, html)

    def test_service_icons_match_theme(self):
        gym = build_website({"name": "G", "category": "Fitness & Health",
                             "location": "D", "phone": ""})
        self.assertIn("\U0001F3CB", gym)  # gym icon, not clinic copy
        self.assertNotIn("Consultations", gym)

    def test_fitness_beats_health_in_match_order(self):
        self.assertEqual(pick_theme("Fitness & Health")["color"], "#4d7c0f")
        self.assertEqual(pick_theme("Health Services")["color"], "#0f766e")


if __name__ == "__main__":
    unittest.main()
