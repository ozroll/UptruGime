"""Tests for the GROW endpoints and the simplified console (no network)."""
import os
import unittest
from unittest import mock


def read_console():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "templates", "index.html"),
              encoding="utf-8") as f:
        return f.read()


class TestBookingEndpoint(unittest.TestCase):
    def _creds_dispatcher(self):
        from core.payments_dispatch import BookingDispatcher, PayfastHook

        return BookingDispatcher(payfast=PayfastHook(
            merchant_id="10000100", merchant_key="key123"))

    def test_create_pending_booking(self):
        import server

        with mock.patch.object(server, "booking_dispatcher",
                               self._creds_dispatcher()):
            ok, payload, status = server.validate_booking({
                "lead": {"name": "Kasi Touch Auto Repairs",
                         "phone": "+27 82 555 0117"}})
        self.assertTrue(ok)
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "pending_payment")
        self.assertEqual(payload["amount_zar"], 1500.00)
        self.assertTrue(payload["payment_url"].startswith(
            "https://sandbox.payfast.co.za/eng/process?"))

    def test_create_and_confirm_lifecycle(self):
        import server

        with mock.patch.object(server, "booking_dispatcher",
                               self._creds_dispatcher()):
            ok, created, _ = server.validate_booking({
                "lead": {"name": "Kasi", "phone": "+27 82 555 0117"}})
            self.assertTrue(ok)
            ok, confirmed, status = server.validate_booking(
                {"booking_id": created["id"]})
        self.assertTrue(ok)
        self.assertEqual(status, 200)
        self.assertEqual(confirmed["status"], "confirmed")
        self.assertTrue(confirmed["reference"].startswith("UPT-"))
        self.assertIn("wa.me", confirmed["whatsapp_url"])

    def test_payfast_requires_credentials(self):
        import server

        # Default dispatcher has no sandbox pair: honest 422, not a dead link.
        ok, payload, status = server.validate_booking({
            "lead": {"name": "Kasi", "phone": "+27 82 555 0117"}})
        self.assertFalse(ok)
        self.assertEqual(status, 422)
        self.assertIn("PAYFAST_MERCHANT_ID", payload["detail"])

    def test_confirm_unknown_booking_404(self):
        import server

        ok, _, status = server.validate_booking(
            {"booking_id": "nope1234"})
        self.assertFalse(ok)
        self.assertEqual(status, 404)

    def test_rejects_bad_gateway_and_amount(self):
        import server

        ok, _, status = server.validate_booking({
            "lead": {"name": "x", "phone": "+27820000000"},
            "amount_zar": 10, "gateway": "nope"})
        self.assertFalse(ok)
        self.assertEqual(status, 422)
        ok, _, status = server.validate_booking({
            "lead": {"name": "x", "phone": "+27820000000"},
            "amount_zar": -5})
        self.assertFalse(ok)
        self.assertEqual(status, 422)
        ok, _, status = server.validate_booking("nope")
        self.assertFalse(ok)
        self.assertEqual(status, 400)

    def test_yoco_payload_shape(self):
        import server

        ok, payload, _ = server.validate_booking({
            "lead": {"name": "x", "phone": "+27820000000"},
            "amount_zar": 3500, "gateway": "yoco"})
        self.assertTrue(ok)
        self.assertEqual(payload["yoco_payload"]["amount"], 350000)
        self.assertEqual(payload["yoco_payload"]["currency"], "ZAR")


class TestWaReplyEndpoint(unittest.TestCase):
    def test_keyword_reply(self):
        import server

        ok, payload, status = server.validate_wa_reply(
            {"text": "how much for panel beating?", "business": "Kasi"})
        self.assertTrue(ok)
        self.assertEqual(status, 200)
        self.assertIn("Kasi", payload["reply"])

    def test_rejects_non_object(self):
        import server

        ok, _, status = server.validate_wa_reply("nope")
        self.assertFalse(ok)
        self.assertEqual(status, 400)


class TestReviewLinkEndpoint(unittest.TestCase):
    def test_review_link_shape(self):
        import server

        ok, payload, status = server.validate_review_link(
            {"lead": {"name": "Kasi", "phone": "+27 82 555 0117"}})
        self.assertTrue(ok)
        self.assertEqual(status, 200)
        self.assertTrue(
            payload["whatsapp_url"].startswith("https://wa.me/27825550117?"))

    def test_rejects_missing_lead(self):
        import server

        ok, _, status = server.validate_review_link({})
        self.assertFalse(ok)
        self.assertEqual(status, 400)


class TestJudgeEndpoint(unittest.TestCase):
    def test_exact_trap(self):
        import server

        ok, payload, status = server.validate_judge({"trap_id": "low_cac"})
        self.assertTrue(ok)
        self.assertEqual(status, 200)
        self.assertEqual(payload["match"], "exact")
        self.assertIn("acquisition", payload["trap"]["response"].lower())

    def test_unknown_trap_404(self):
        import server

        ok, _, status = server.validate_judge({"trap_id": "nope"})
        self.assertFalse(ok)
        self.assertEqual(status, 404)

    def test_keyword_match(self):
        import server

        ok, payload, _ = server.validate_judge(
            {"question": "wont customer acquisition be too expensive?"})
        self.assertTrue(ok)
        self.assertEqual(payload["match"], "keyword")
        self.assertEqual(payload["trap"]["id"], "low_cac")

    def test_no_match_lists_traps(self):
        import server

        ok, payload, _ = server.validate_judge({"question": "hi there friend"})
        self.assertTrue(ok)
        self.assertEqual(payload["match"], "none")
        self.assertEqual(len(payload["traps"]), 3)


class TestGrowRoutes(unittest.TestCase):
    def test_routes_registered(self):
        import server

        paths = [getattr(r, "path", "") for r in server.app.routes]
        for route in ("/api/booking", "/api/wa-reply", "/api/review-link",
                      "/api/judge"):
            self.assertIn(route, paths)


class TestSimplifiedConsole(unittest.TestCase):
    def test_manual_options_removed(self):
        html = read_console()
        for gone in ('name="wf"', 'name="src"', 'id="rBudget"',
                     'id="pBudget"'):
            self.assertNotIn(gone, html)

    def test_ai_defaults_present(self):
        html = read_console()
        for marker in ('id="pBudgetLbl"', "aiBudgetFor",
                       'website_filter:"all"', 'source:"all"',
                       "openPitch(d.leads[0])",
                       "AI divides Track A/B automatically"):
            self.assertIn(marker, html)

    def test_grow_panel_markers(self):
        html = read_console()
        for marker in ('id="grow"', 'id="gService"', 'id="gBook"',
                       'id="gConfirm"', 'id="gRevGo"', 'id="gWaGo"',
                       'id="gJudgeGo"', 'data-trap="low_cac"',
                       "/api/booking", "/api/wa-reply", "/api/review-link",
                       "/api/judge"):
            self.assertIn(marker, html)


if __name__ == "__main__":
    unittest.main()
