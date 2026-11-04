"""Lead-quality gate: chains, institutions, and email reachability.

Every radar result must be a pitchable small business. National chains,
franchises, and public institutions are never SMB leads, so the verifier
flags them and the radar hides them (counted, never shown). A lead is
reachable when it offers at least one line of contact: a valid phone
(call/WhatsApp), a usable website, or a valid email address.
"""

import unittest
from unittest import mock

import server
from core.lead_verifier import verify_lead


def _lead(name, category="General Retail", phone="", website=None,
          email=""):
    return {"name": name, "category": category, "location": "Daveyton",
            "has_website": bool(website), "website_url": website,
            "phone": phone, "email": email}


class ChainDetectionTests(unittest.TestCase):
    CHAINS = [
        "Pick n Pay Daveyton",
        "Shoprite Benoni",
        "Pep Stores",
        "KFC Daveyton",
        "Chicken Licken",
        "Capitec Bank",
        "Vodacom Shop",
        "Engen Garage",
        "Cashbuild",
        "Clicks Pharmacy",
        "Nando's",
        "McDonald's",
        "Standard Bank",
        "Legends Barbershop",
        "Planet Fitness",
    ]
    NOT_CHAINS = [
        "Kasi Touch Auto Repairs",
        "Pepper's Shisanyama",      # "Pepper" must not match "Pep"
        "Game Changers Barbers",    # "Game" alone is not the chain
        "Jet Wash Car Wash",        # "Jet" alone is not the chain
        "Total Auto Care",          # "Total" alone is not the fuel brand
        "Midas Touch Beauty",       # "Midas" collides with SMB names
        "Legit Cuts",               # "Legit" collides with SMB names
        "Etwatwa Eats Shisanyama",
    ]

    def test_major_chains_flagged(self):
        for name in self.CHAINS:
            with self.subTest(name=name):
                v = verify_lead(_lead(name, phone="+27 82 555 0100"))
                self.assertTrue(v["is_chain"], name)

    def test_small_businesses_not_chains(self):
        for name in self.NOT_CHAINS:
            with self.subTest(name=name):
                v = verify_lead(_lead(name, phone="+27 82 555 0100"))
                self.assertFalse(v["is_chain"], name)


class InstitutionDetectionTests(unittest.TestCase):
    INSTITUTIONS = [
        "Vaal University of Technology Daveyton Campus",
        "Daveyton Police Station",
        "Benoni Municipality Offices",
        "Kingdom Hall of Jehovah's Witnesses",
        "Daveyton Public Library",
        "Ekurhuleni Home Affairs",
    ]
    NOT_INSTITUTIONS = [
        "Daveyton Mobile Clinic",   # private clinics are pitchable
        "Chris Hani Plumbing Works",
        "Daveyton Driving School",  # private schools are pitchable
        "Smile Dental Surgery",
    ]

    def test_institutions_flagged(self):
        for name in self.INSTITUTIONS:
            with self.subTest(name=name):
                v = verify_lead(_lead(name, phone="+27 82 555 0100"))
                self.assertTrue(v["is_institution"], name)

    def test_businesses_not_institutions(self):
        for name in self.NOT_INSTITUTIONS:
            with self.subTest(name=name):
                v = verify_lead(_lead(name, phone="+27 82 555 0100"))
                self.assertFalse(v["is_institution"], name)


class EmailReachabilityTests(unittest.TestCase):
    def test_email_only_lead_is_reachable(self):
        v = verify_lead(_lead("Inbox Bakery", email="hello@inboxbakery.co.za"))
        self.assertTrue(v["email_valid"])
        self.assertTrue(v["reachable"])

    def test_invalid_email_keeps_unreachable(self):
        v = verify_lead(_lead("Ghost Shop", email="not-an-email"))
        self.assertFalse(v["email_valid"])
        self.assertFalse(v["reachable"])

    def test_phone_still_drives_reachability(self):
        v = verify_lead(_lead("Call Shop", phone="+27 82 555 0100"))
        self.assertTrue(v["reachable"])


class RadarFilteringTests(unittest.TestCase):
    def test_radar_hides_chains_and_institutions(self):
        leads = [
            _lead("Pick n Pay Daveyton", phone="+27 11 555 0100"),
            _lead("Vaal University of Technology Daveyton Campus",
                  website="https://www.vut.ac.za"),
            _lead("Kasi Touch Auto Repairs", phone="+27 82 555 0117"),
        ]
        with mock.patch.object(server, "lead_store") as store:
            store.load_leads.return_value = leads
            ok, payload, status = server.validate_radar(
                {"location": "", "category": "All", "radius_km": 15,
                 "website_filter": "all", "source": "store"})
        self.assertTrue(ok)
        self.assertEqual(status, 200)
        self.assertEqual(payload["matched"], 1)
        self.assertEqual(payload["leads"][0]["name"],
                         "Kasi Touch Auto Repairs")
        self.assertEqual(payload["hidden_chains"], 1)
        self.assertEqual(payload["hidden_institutions"], 1)


class MobileNumberTests(unittest.TestCase):
    MOBILE = ["+27 82 555 0117", "+27 60 555 0155", "+27735550163",
              "+27 84 555 0100", "0825550117"]
    LANDLINE = ["+27 11 555 0192", "+27 21 555 0144", "+27 31 555 0100",
                "+27 51 555 0100", "+27 87 555 0100", "+27 860 555 100"]

    def test_mobile_ranges_detected(self):
        from core.lead_verifier import is_mobile_e164, normalize_phone

        for raw in self.MOBILE:
            with self.subTest(raw=raw):
                digits, valid = normalize_phone(raw)
                self.assertTrue(valid, raw)
                self.assertTrue(is_mobile_e164(digits), raw)

    def test_landlines_not_mobile(self):
        from core.lead_verifier import is_mobile_e164, normalize_phone

        for raw in self.LANDLINE:
            with self.subTest(raw=raw):
                digits, valid = normalize_phone(raw)
                self.assertTrue(valid, raw)
                self.assertFalse(is_mobile_e164(digits), raw)

    def test_landline_reachable_but_not_mobile(self):
        v = verify_lead(_lead("Gym", phone="+27 11 555 0144"))
        self.assertTrue(v["phone_valid"])
        self.assertFalse(v["is_mobile"])
        self.assertTrue(v["reachable"])  # callable landline stays a lead

    def test_dispatcher_gates_wa_link_on_mobile(self):
        from core.whatsapp_dispatcher import WhatsAppDispatcher

        dispatcher = WhatsAppDispatcher()
        mob = dispatcher.generate_outreach_payload(
            _lead("A", phone="+27 82 555 0117"), "http://x")
        self.assertTrue(mob["whatsapp_available"])
        self.assertIn("https://wa.me/27825550117",
                      mob["whatsapp_click_url"])
        land = dispatcher.generate_outreach_payload(
            _lead("B", phone="+27 11 555 0192"), "http://x")
        self.assertFalse(land["whatsapp_available"])
        self.assertEqual(land["whatsapp_click_url"], "")

    def test_pack_outreach_flags_landline(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            ok, pack, status = server.validate_lead_pipeline({
                "lead": {"name": "Gym", "category": "Fitness & Health",
                         "location": "Daveyton",
                         "phone": "+27 11 555 0144"},
                "monthly_budget_zar": 600, "output_dir": tmp})
        self.assertTrue(ok)
        self.assertEqual(status, 200)
        self.assertFalse(pack["outreach"]["whatsapp_available"])
        self.assertEqual(pack["outreach"]["whatsapp_url"], "")
        self.assertTrue(
            pack["outreach"]["tel_link"].startswith("tel:+2711"))


class WhatsAppLinkGatingTests(unittest.TestCase):
    def test_landline_yields_no_link(self):
        from core.whatsapp_bot import whatsapp_link

        self.assertIsNone(whatsapp_link("+27 11 555 0144", "hi"))
        self.assertIsNone(whatsapp_link("", "hi"))

    def test_mobile_yields_link(self):
        from core.whatsapp_bot import whatsapp_link

        url = whatsapp_link("+27 82 555 0117", "hi")
        self.assertTrue(url.startswith("https://wa.me/27825550117?"))

    def test_confirm_booking_landline_has_no_wa_url(self):
        from core.payments_dispatch import BookingDispatcher

        dispatcher = BookingDispatcher()
        booking = dispatcher.create_booking(
            _lead("Gym", phone="+27 11 555 0144"), "Site Deposit", 100)
        confirmed = dispatcher.confirm_booking(booking["id"])
        self.assertIsNone(confirmed["whatsapp_url"])


if __name__ == "__main__":
    unittest.main()
