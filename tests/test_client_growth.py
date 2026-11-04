"""Tests for client-growth features: contact scripts, intake, moved flag.

Covers the outreach-script channel routing (WhatsApp for mobiles, call
scripts for landlines, email fallback), the /api/intake validation and
tier mapping, the dead-site moved hint, and the resilience wiring of the
shared Meta client. No network access.
"""

import os
import tempfile
import unittest
from unittest import mock

from core.contact_script import build_contact_script, pick_channel
from core.intake import (
    build_quote,
    recommend_tier,
    save_intake,
    validate_intake_request,
)


def _lead(**over):
    lead = {"name": "Kasi Touch Auto Repairs",
            "category": "Automotive Repair",
            "location": "Daveyton, Gauteng",
            "phone": "+27 82 555 0117",
            "email": ""}
    lead.update(over)
    return lead


class ContactScriptTests(unittest.TestCase):
    def test_mobile_gets_whatsapp(self):
        script = build_contact_script(_lead())
        self.assertEqual(script["channel"], "whatsapp")
        self.assertIn("wa.me/27825550117", script["target"])
        self.assertIn("Kasi Touch Auto Repairs", script["script_en"])
        self.assertTrue(script["script_zu"].strip())
        self.assertGreater(len(script["talking_points"]), 3)

    def test_landline_gets_call_script(self):
        script = build_contact_script(_lead(phone="+27 11 555 0144"))
        self.assertEqual(script["channel"], "call")
        self.assertIn("tel:+27115550144", script["target"])
        self.assertIn("calling", script["script_en"].lower())

    def test_email_only_gets_email(self):
        script = build_contact_script(
            _lead(phone="", email="owner@example.co.za"))
        self.assertEqual(script["channel"], "email")
        self.assertEqual(script["target"], "owner@example.co.za")
        self.assertIn("Subject:", script["script_en"])

    def test_unreachable_gets_honest_none(self):
        self.assertEqual(pick_channel(_lead(phone="", email="")), "none")
        script = build_contact_script(_lead(phone="", email=""))
        self.assertEqual(script["channel"], "none")


class IntakeValidationTests(unittest.TestCase):
    def _body(self, **over):
        body = {"business_name": "Kasi Touch", "contact_name": "Tbo",
                "phone": "+27 82 555 0117", "services": ["website"],
                "budget_zar": 0}
        body.update(over)
        return body

    def test_valid_intake_quotes_tier_1(self):
        record, errors = validate_intake_request(self._body())
        self.assertEqual(errors, [])
        self.assertEqual(record["tier"], "tier_1_website_only")
        self.assertEqual(record["quote_zar"], 1500)

    def test_budget_and_services_raise_tier(self):
        record, _ = validate_intake_request(
            self._body(budget_zar=4000, services=["website"]))
        self.assertEqual(record["tier"], "tier_2_website_and_ads")
        record, _ = validate_intake_request(
            self._body(budget_zar=0, services=["ads"]))
        self.assertEqual(record["tier"], "tier_2_website_and_ads")
        record, _ = validate_intake_request(
            self._body(budget_zar=0, services=["whatsapp"]))
        self.assertEqual(record["tier"], "tier_3_full_enterprise_loop")

    def test_recommend_tier_bounds(self):
        self.assertEqual(recommend_tier(7000, ["website"])[0],
                         "tier_3_full_enterprise_loop")
        self.assertEqual(recommend_tier("nope", ["website"])[2], 1500)

    def test_invalid_intake_lists_errors(self):
        _, errors = validate_intake_request({})
        self.assertTrue(any("business_name" in e for e in errors))
        self.assertTrue(any("contact_name" in e for e in errors))
        _, errors = validate_intake_request(
            self._body(phone="xyz", email="bad"))
        self.assertTrue(any("phone" in e for e in errors))
        _, errors = validate_intake_request(
            self._body(services=["teleportation"]))
        self.assertTrue(any("unknown services" in e for e in errors))
        _, errors = validate_intake_request(self._body(budget_zar=-5))
        self.assertTrue(any("negative" in e for e in errors))

    def test_save_and_quote_roundtrip(self):
        record, errors = validate_intake_request(self._body())
        self.assertEqual(errors, [])
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "intakes.json")
            save_intake(record, path)
            save_intake(record, path)
            import json

            with open(path, encoding="utf-8") as f:
                self.assertEqual(len(json.load(f)), 2)
        quote = build_quote(record)
        self.assertTrue(quote["reference"].startswith("INT-"))
        self.assertEqual(quote["quote_zar"], 1500)
        self.assertIn("24 hours", quote["eta"])
        self.assertGreater(len(quote["includes"]), 3)


class IntakeEndpointTests(unittest.TestCase):
    def test_accepts_valid_intake(self):
        import server

        with mock.patch.object(server, "save_intake",
                               return_value={}) as saved:
            ok, payload, status = server.validate_intake({
                "business_name": "Kasi Touch", "contact_name": "Tbo",
                "phone": "+27 82 555 0117", "services": ["website"],
                "budget_zar": 0})
        self.assertTrue(saved.called)
        self.assertTrue(ok)
        self.assertEqual(status, 200)
        self.assertTrue(payload["reference"].startswith("INT-"))

    def test_rejects_invalid_intake(self):
        import server

        ok, payload, status = server.validate_intake({"business_name": ""})
        self.assertFalse(ok)
        self.assertEqual(status, 422)
        self.assertIn("contact_name", payload["detail"])


class MovedFlagTests(unittest.TestCase):
    def test_dead_site_flags_possibly_moved(self):
        from core import lead_verifier

        lead = {"name": "X", "category": "Services", "location": "D",
                "has_website": True, "website_url": "http://dead.test",
                "phone": "+27 82 555 0117"}
        with mock.patch.object(lead_verifier, "check_website",
                               return_value="dead"):
            verified = lead_verifier.verify_lead(lead, check_site=True)
        self.assertTrue(verified["possibly_moved"])
        with mock.patch.object(lead_verifier, "check_website",
                               return_value="alive"):
            verified = lead_verifier.verify_lead(lead, check_site=True)
        self.assertFalse(verified["possibly_moved"])


class ResilienceWiringTests(unittest.TestCase):
    def test_media_client_is_resilience_wrapped(self):
        import server
        from core.resilience import ResilientClient

        prev, server.media_client = server.media_client, None
        try:
            self.assertIsInstance(server._media(), ResilientClient)
        finally:
            server.media_client = prev


if __name__ == "__main__":
    unittest.main()
