"""Tests for lead verification, radar, and the pitch pipeline (no network)."""

import json
import os
import tempfile
import unittest
from unittest import mock

from core import lead_verifier
from core.lead_verifier import (
    check_website,
    match_lead,
    normalize_phone,
    project_reach,
    verify_lead,
)

LEAD_A = {
    "name": "Daveyton Panel Beaters",
    "category": "Automotive Repair",
    "location": "Daveyton, Benoni",
    "has_website": False,
    "website_url": None,
    "phone": "+27 11 555 0192",
}

LEAD_B = {
    "name": "Etwatwa Eats Shisanyama",
    "category": "Food & Restaurant",
    "location": "Etwatwa, Benoni",
    "has_website": True,
    "website_url": "https://etwatwa-eats-example.co.za",
    "phone": "+27 11 555 0129",
}


class TestVerify(unittest.TestCase):
    def test_phone_normalization(self):
        digits, valid = normalize_phone("+27 11 555 0192")
        self.assertEqual(digits, "27115550192")
        self.assertTrue(valid)
        digits, valid = normalize_phone("082 555 0100")
        self.assertEqual(digits, "27825550100")
        self.assertTrue(valid)
        _, valid = normalize_phone("")
        self.assertFalse(valid)
        _, valid = normalize_phone("abc")
        self.assertFalse(valid)

    def test_website_probe_never_raises(self):
        self.assertEqual(check_website(None), "none")
        self.assertEqual(check_website("  "), "none")
        with mock.patch.object(lead_verifier, "requests", None):
            self.assertEqual(check_website("https://x.test"), "unknown")
        with mock.patch("core.lead_verifier.requests") as req:
            req.head.side_effect = Exception("offline")
            self.assertEqual(check_website("https://x.test"), "unknown")
            req.head.return_value.status_code = 200
            req.head.side_effect = None
            self.assertEqual(check_website("https://x.test"), "alive")

    def test_track_assignment(self):
        self.assertEqual(verify_lead(LEAD_A)["track"], "A")
        self.assertEqual(verify_lead(LEAD_A)["priority"], "high")
        verified_b = verify_lead(LEAD_B)
        self.assertEqual(verified_b["track"], "B")
        self.assertTrue(verified_b["phone_valid"])

    def test_reachable_requires_phone_or_site(self):
        self.assertTrue(verify_lead(LEAD_A)["reachable"])  # valid phone
        self.assertTrue(verify_lead(LEAD_B)["reachable"])  # phone + site
        site_only = dict(LEAD_B, phone="")
        self.assertTrue(verify_lead(site_only)["reachable"])
        ghost = {"name": "Ghost", "category": "Services",
                 "location": "Daveyton", "has_website": False,
                 "website_url": None, "phone": ""}
        self.assertFalse(verify_lead(ghost)["reachable"])

    def test_radar_matching(self):
        self.assertTrue(match_lead(LEAD_A, "daveyton", "All", "all"))
        self.assertTrue(match_lead(LEAD_A, "", "Automotive", "no_website"))
        self.assertFalse(match_lead(LEAD_A, "benoni central", "All", "all"))
        self.assertFalse(match_lead(LEAD_A, "", "All", "has_website"))
        self.assertTrue(match_lead(LEAD_B, "", "Food", "has_website"))
        self.assertFalse(match_lead(LEAD_B, "", "All", "no_website"))

    def test_reach_projection_scales_with_budget(self):
        small = project_reach(100)
        big = project_reach(1000)
        self.assertEqual(small["model"], "estimate")
        self.assertLess(small["reach_high"], big["reach_high"])
        self.assertLess(small["whatsapp_chats_high"], big["whatsapp_chats_high"])
        self.assertEqual(project_reach("junk")["reach_low"], 0)


class TestServerEndpoints(unittest.TestCase):
    def _server(self):
        import server

        return server

    def test_radar_filters_and_sorts(self):
        server = self._server()
        ok, payload, status = server.validate_radar({
            "location": "Daveyton", "category": "All",
            "radius_km": 15, "website_filter": "no_website",
        })
        self.assertTrue(ok)
        self.assertEqual(status, 200)
        self.assertGreater(payload["matched"], 0)
        for lead in payload["leads"]:
            self.assertEqual(lead["track"], "A")
            self.assertIn("daveyton", lead["location"].lower())
        scores = [l["priority_score"] for l in payload["leads"]]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_radar_rejects_bad_body(self):
        server = self._server()
        ok, payload, status = server.validate_radar("nope")
        self.assertFalse(ok)
        self.assertEqual(status, 400)

    def test_add_lead_validation(self):
        server = self._server()
        ok, _, status = server.validate_add_lead({"name": "  "})
        self.assertFalse(ok)
        self.assertEqual(status, 422)

    def test_add_lead_roundtrip(self):
        server = self._server()
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "leads.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump([], f)
            with mock.patch.object(server.lead_store, "data_file", path):
                ok, payload, status = server.validate_add_lead({
                    "name": "Testnaires", "category": "Food",
                    "location": "Daveyton", "phone": "+27 82 555 0100",
                })
                self.assertTrue(ok)
                self.assertEqual(status, 201)
                self.assertEqual(payload["track"], "A")
                with open(path, encoding="utf-8") as f:
                    self.assertEqual(len(json.load(f)), 1)

    def test_pipeline_pack_shape_offline(self):
        server = self._server()
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch("server._generate_image", return_value=None):
                ok, pack, status = server.validate_lead_pipeline({
                    "lead": dict(LEAD_A),
                    "monthly_budget_zar": 600,
                    "output_dir": tmp,
                })
        self.assertTrue(ok)
        self.assertEqual(status, 200)
        self.assertEqual(pack["lead"]["track"], "A")
        self.assertIn("Track A", pack["routing"]["track_assigned"])
        self.assertIn("Daveyton Panel Beaters", pack["website"]["preview_html"])
        self.assertIn("<title>", pack["website"]["preview_html"])
        self.assertTrue(pack["website"]["valid"])
        self.assertTrue(pack["website"]["deployed_path"])
        # LEAD_A carries an 011 landline: callable, but wa.me cannot
        # open a chat on a landline, so no WhatsApp URL is built.
        self.assertFalse(pack["outreach"]["whatsapp_available"])
        self.assertEqual(pack["outreach"]["whatsapp_url"], "")
        self.assertTrue(pack["outreach"]["tel_link"].startswith("tel:+2711"))
        self.assertIn("mailto:", pack["outreach"]["email"]["mailto"])
        self.assertGreater(pack["reach"]["reach_high"], 0)
        self.assertEqual(len(pack["reach"]["ladder"]), 3)
        self.assertIsNone(pack["campaign"]["creative_image_url"])
        self.assertIn("trust_score", pack["trust"])
        self.assertTrue(pack["audit"]["loopholes_identified"])
        self.assertIn("tier_1_website_only", pack["routing"]["zar_pricing_tiers"])

    def test_pipeline_embeds_ai_hero_when_available(self):
        server = self._server()
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch("server._generate_image",
                            return_value="https://img.test/hero.jpg"):
                ok, pack, status = server.validate_lead_pipeline({
                    "lead": dict(LEAD_A),
                    "monthly_budget_zar": 600,
                    "output_dir": tmp,
                })
        self.assertTrue(ok)
        self.assertIn("https://img.test/hero.jpg",
                      pack["website"]["preview_html"])
        self.assertEqual(pack["campaign"]["creative_image_url"],
                         "https://img.test/hero.jpg")

    def test_pipeline_rejects_bad_lead(self):
        server = self._server()
        ok, _, status = server.validate_lead_pipeline({"lead": {"name": "x"}})
        self.assertFalse(ok)
        self.assertEqual(status, 422)
        ok, _, status = server.validate_lead_pipeline({})
        self.assertFalse(ok)
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()
