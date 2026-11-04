"""Tests for the five production modules (no network access)."""

import os
import re
import tempfile
import time
import unittest
import urllib.parse
from unittest import mock

import requests

from core.judge_defense import (
    get_response,
    get_trap,
    list_traps,
    tailor_response,
)
from core.payments_dispatch import (
    BookingDispatcher,
    PayfastHook,
    YocoHook,
)
from core.resilience import (
    MetaAPIError,
    ResilientClient,
    TokenBucket,
    is_retryable,
    retry_with_backoff,
    translate_errors,
)
from core.voice_bot import VoiceMemoProcessor
from core.whatsapp_bot import WhatsAppBot, render_template, whatsapp_link

LEAD = {
    "name": "Daveyton Panel Beaters",
    "category": "Automotive Repair",
    "location": "Daveyton, Benoni",
    "has_website": False,
    "website_url": None,
    "phone": "+27 11 555 0192",
}


class FakeClient:
    def __init__(self, text="AI SAYS HI", configured=True):
        self.text = text
        self.is_configured = configured
        self.model = "muse-spark-1.3"
        self.base_url = "https://api.meta.ai/v1"
        self.api_key = "k"
        self.timeout = 5
        self.prompts = []

    def generate_text(self, prompt, **kwargs):
        self.prompts.append(prompt)
        return self.text


def http_error(status):
    exc = requests.HTTPError("status %s" % status)
    exc.response = mock.Mock(status_code=status)
    return exc


class TestImports(unittest.TestCase):
    def test_all_modules_import_cleanly(self):
        import importlib
        for name in ("core.meta_client", "core.resilience", "core.voice_bot",
                     "core.payments_dispatch", "core.whatsapp_bot",
                     "core.judge_defense"):
            self.assertTrue(importlib.import_module(name))


class TestResilience(unittest.TestCase):
    def test_retry_succeeds_after_transient_failures(self):
        calls = []

        @retry_with_backoff(max_retries=3, base_delay=0, jitter=False)
        def flaky():
            calls.append(1)
            if len(calls) < 3:
                raise requests.ConnectionError("down")
            return "ok"

        self.assertEqual(flaky(), "ok")
        self.assertEqual(len(calls), 3)

    def test_retry_exhaustion_reraises(self):
        @retry_with_backoff(max_retries=2, base_delay=0, jitter=False)
        def always_down():
            raise requests.ConnectionError("down")

        with self.assertRaises(requests.ConnectionError):
            always_down()

    def test_backoff_delays_grow_exponentially(self):
        @retry_with_backoff(max_retries=2, base_delay=1.0, jitter=False)
        def always_down():
            raise requests.ConnectionError("down")

        with mock.patch("time.sleep") as slept:
            with self.assertRaises(requests.ConnectionError):
                always_down()
        self.assertEqual([c.args[0] for c in slept.call_args_list], [1.0, 2.0])

    def test_non_retryable_status_raises_immediately(self):
        calls = []

        @retry_with_backoff(max_retries=3, base_delay=0, jitter=False)
        def bad_request():
            calls.append(1)
            raise http_error(400)

        with self.assertRaises(requests.HTTPError):
            bad_request()
        self.assertEqual(len(calls), 1)

    def test_retryable_status_is_retried(self):
        self.assertTrue(is_retryable(http_error(503)))
        self.assertTrue(is_retryable(http_error(429)))
        self.assertFalse(is_retryable(http_error(400)))
        self.assertFalse(is_retryable(ValueError("nope")))

    def test_translate_errors(self):
        @translate_errors
        def http_fail():
            raise http_error(500)

        @translate_errors
        def conn_fail():
            raise requests.ConnectionError("down")

        with self.assertRaises(MetaAPIError) as ctx:
            http_fail()
        self.assertEqual(ctx.exception.status_code, 500)
        with self.assertRaises(MetaAPIError) as ctx:
            conn_fail()
        self.assertIsNone(ctx.exception.status_code)

    def test_token_bucket(self):
        now = [1000.0]
        with mock.patch("core.resilience.time.monotonic",
                        side_effect=lambda: now[0]):
            bucket = TokenBucket(capacity=2, refill_per_second=1000)
            self.assertTrue(bucket.try_acquire())
            self.assertTrue(bucket.try_acquire())
            self.assertFalse(bucket.try_acquire())
            now[0] += 0.01
            self.assertTrue(bucket.try_acquire())
        with self.assertRaises(ValueError):
            TokenBucket(capacity=0, refill_per_second=1)

    def test_token_bucket_acquire_timeout(self):
        bucket = TokenBucket(capacity=1, refill_per_second=0.000001)
        self.assertTrue(bucket.try_acquire())
        with self.assertRaises(TimeoutError):
            bucket.acquire(timeout=0.01)

    def test_resilient_client_retries_and_limits(self):
        client = mock.Mock()
        client.generate_text.side_effect = [requests.ConnectionError("down"), "ok"]
        resilient = ResilientClient(client=client, max_retries=2, base_delay=0)
        self.assertEqual(resilient.generate_text("hi"), "ok")
        self.assertEqual(client.generate_text.call_count, 2)

        limiter = mock.Mock()
        client2 = mock.Mock()
        client2.chat.return_value = "done"
        resilient2 = ResilientClient(client=client2, limiter=limiter, base_delay=0)
        self.assertEqual(resilient2.chat([{"role": "user", "content": "hi"}]), "done")
        limiter.acquire.assert_called_once_with()

    def test_resilient_client_delegates_attributes(self):
        client = mock.Mock()
        client.model = "muse-spark-1.3"
        self.assertEqual(ResilientClient(client=client).model, "muse-spark-1.3")


class TestVoiceBot(unittest.TestCase):
    def test_transcription_url_and_model(self):
        processor = VoiceMemoProcessor(client=FakeClient())
        self.assertEqual(processor.transcription_url,
                         "https://api.meta.ai/v1/asr/transcribe")
        self.assertEqual(processor.transcribe_model, "muse-voice-transcribe-1.0")

    def test_transcribe_posts_audio(self):
        processor = VoiceMemoProcessor(client=FakeClient())
        response = mock.Mock()
        response.json.return_value = {"text": "hello there"}
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
            tmp.write(b"fake-audio-bytes")
            path = tmp.name
        self.addCleanup(os.remove, path)
        with mock.patch("core.voice_bot.requests.post", return_value=response) as post:
            text = processor.transcribe(path, language="en")
        self.assertEqual(text, "hello there")
        post.assert_called_once()
        _, kwargs = post.call_args
        self.assertTrue(post.call_args.args[0].endswith("/asr/transcribe"))
        self.assertEqual(kwargs["data"], {"model": "muse-voice-transcribe-1.0",
                                          "language": "en"})
        self.assertIn("file", kwargs["files"])
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer k")

    def test_transcribe_missing_file(self):
        processor = VoiceMemoProcessor(client=FakeClient())
        with self.assertRaises(FileNotFoundError):
            processor.transcribe("/nonexistent/memo.mp3")

    def test_transcribe_unconfigured(self):
        processor = VoiceMemoProcessor(client=FakeClient(configured=False))
        with tempfile.NamedTemporaryFile(suffix=".mp3") as tmp:
            with self.assertRaises(RuntimeError):
                processor.transcribe(tmp.name)

    def test_summarize_memo_online_and_offline(self):
        online = VoiceMemoProcessor(client=FakeClient(text="- a\n- b\n- c"))
        self.assertEqual(online.summarize_memo("long memo"), "- a\n- b\n- c")
        self.assertIn("bullet", online.client.prompts[0])
        offline = VoiceMemoProcessor(client=FakeClient(configured=False))
        self.assertEqual(offline.summarize_memo("x" * 500, max_chars=10), "x" * 10 + "...")
        self.assertEqual(offline.summarize_memo("short"), "short")

    def test_speak_briefing_returns_text(self):
        processor = VoiceMemoProcessor(client=FakeClient(configured=False))
        text = processor.speak_briefing("Daveyton Panel Beaters", "Automotive Repair")
        self.assertIn("Daveyton Panel Beaters", text)
        self.assertIn("WhatsApp", text)


class TestPaymentsDispatch(unittest.TestCase):
    def setUp(self):
        self.payfast = PayfastHook(merchant_id="10000100", merchant_key="key123")

    def test_payfast_url_shape_and_signature(self):
        url = self.payfast.build_payment_url(100, "Site Deposit",
                                             return_url="https://x.test/ok")
        self.assertTrue(url.startswith("https://sandbox.payfast.co.za/eng/process?"))
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        self.assertEqual(query["amount"], ["100.00"])
        self.assertEqual(query["merchant_id"], ["10000100"])
        self.assertTrue(re.fullmatch(r"[0-9a-f]{32}", query["signature"][0]))
        again = self.payfast.build_payment_url(100, "Site Deposit",
                                               return_url="https://x.test/ok")
        self.assertEqual(url, again)

    def test_payfast_rejects_bad_amounts(self):
        for bad in (0, -5, "abc", None):
            with self.assertRaises(ValueError):
                self.payfast.build_payment_url(bad, "x", return_url="https://x.test")

    def test_yoco_payload_uses_cents_and_zar(self):
        payload = YocoHook(secret_key="sk_test").build_checkout_payload(
            150.50, cancel_url="https://x.test/cancel")
        self.assertEqual(payload["amount"], 15050)
        self.assertEqual(payload["currency"], "ZAR")
        self.assertEqual(payload["cancelUrl"], "https://x.test/cancel")

    def test_yoco_create_checkout_posts_with_auth(self):
        hook = YocoHook(secret_key="sk_test")
        response = mock.Mock()
        response.json.return_value = {"id": "co_1", "redirectUrl": "https://pay.test"}
        with mock.patch("core.payments_dispatch.requests.post",
                        return_value=response) as post:
            result = hook.create_checkout(100, cancel_url="https://x.test/cancel")
        self.assertEqual(result["id"], "co_1")
        post.assert_called_once()
        _, kwargs = post.call_args
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer sk_test")
        self.assertEqual(kwargs["json"]["amount"], 10000)

    def test_yoco_requires_secret_key(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            hook = YocoHook(secret_key="")
        with self.assertRaises(RuntimeError):
            hook.create_checkout(100, cancel_url="https://x.test/cancel")

    def test_booking_lifecycle(self):
        dispatcher = BookingDispatcher(client=FakeClient(configured=False),
                                       payfast=self.payfast)
        booking = dispatcher.create_booking(
            dict(LEAD, phone="+27 82 555 0117"), "Site Deposit", 600)
        self.assertEqual(booking["status"], "pending_payment")
        self.assertEqual(booking["amount_zar"], 600)
        self.assertTrue(booking["payment_url"].startswith("https://sandbox.payfast"))
        confirmed = dispatcher.confirm_booking(booking["id"])
        self.assertEqual(confirmed["status"], "confirmed")
        self.assertIn("UPT-", confirmed["reference"])
        self.assertIn("Confirmed", confirmed["confirmation_message"])
        self.assertIn("https://wa.me/27825550117", confirmed["whatsapp_url"])
        dispatched = dispatcher.mark_dispatched(booking["id"], note="installer visit")
        self.assertEqual(dispatched["status"], "dispatched")
        with self.assertRaises(KeyError):
            dispatcher.confirm_booking("nope")

    def test_booking_rejects_unknown_gateway_and_bad_amount(self):
        dispatcher = BookingDispatcher(client=FakeClient(configured=False))
        with self.assertRaises(ValueError):
            dispatcher.create_booking(LEAD, "x", 100, gateway="nope")
        with self.assertRaises(ValueError):
            dispatcher.create_booking(LEAD, "x", -1)

    def test_yoco_booking_stores_payload(self):
        dispatcher = BookingDispatcher(client=FakeClient(configured=False))
        booking = dispatcher.create_booking(LEAD, "Deposit", 200, gateway="yoco",
                                            cancel_url="https://x.test/cancel")
        self.assertEqual(booking["yoco_payload"]["amount"], 20000)
        self.assertIsNone(booking["payment_url"])

    def test_payment_reminder_offline_and_online(self):
        offline = BookingDispatcher(client=FakeClient(configured=False),
                                    payfast=self.payfast)
        booking = offline.create_booking(LEAD, "Deposit", 600)
        reminder = offline.payment_reminder(booking)
        self.assertIn("Daveyton Panel Beaters", reminder)
        self.assertIn("R 600.00", reminder)
        online = BookingDispatcher(client=FakeClient(text="please pay"))
        self.assertEqual(online.payment_reminder(booking), "please pay")


class TestWhatsAppBot(unittest.TestCase):
    def test_render_template_and_fallback(self):
        self.assertIn("Daveyton", render_template("greeting", business="Daveyton"))
        rendered = render_template("nope", business="Daveyton")
        self.assertIn("Daveyton", rendered)
        self.assertEqual(rendered, render_template("fallback", business="Daveyton"))

    def test_whatsapp_link(self):
        link = whatsapp_link("+27 82 555 0117", "hi there")
        self.assertTrue(link.startswith("https://wa.me/27825550117?text="))
        self.assertIn("hi%20there", link)
        self.assertIsNone(whatsapp_link("", "hi"))
        self.assertIsNone(whatsapp_link("+27 11 555 0192", "hi"))

    def test_auto_reply_routing(self):
        bot = WhatsAppBot(client=FakeClient(configured=False))
        self.assertIn("prices", bot.auto_reply("How much for a wash?",
                                               business_name="Shop").lower())
        self.assertIn("open", bot.auto_reply("Are you open Sundays?",
                                             business_name="Shop").lower())
        self.assertIn("book", bot.auto_reply("I want to book", business_name="Shop").lower())
        self.assertIn("Sawubona", bot.auto_reply("Sawubona!", business_name="Shop"))
        self.assertIn("review", bot.auto_reply("Leave us a review?",
                                               business_name="Shop").lower())

    def test_auto_reply_unknown_offline_and_online(self):
        offline = WhatsAppBot(client=FakeClient(configured=False))
        self.assertIn("team member", offline.auto_reply("zxqy wobble",
                                                       business_name="Shop"))
        online = WhatsAppBot(client=FakeClient(text="AI draft"))
        self.assertEqual(online.auto_reply("zxqy wobble", business_name="Shop"),
                         "AI draft")
        self.assertIn("zxqy wobble", online.client.prompts[0])

    def test_review_request_and_trigger(self):
        bot = WhatsAppBot(client=FakeClient(configured=False))
        payload = bot.review_request(
            dict(LEAD, phone="+27 82 555 0117"),
            review_url="https://review.test/s")
        self.assertIn("https://wa.me/27825550117", payload["whatsapp_url"])
        self.assertIn("review", payload["message"].lower())
        self.assertTrue(bot.should_request_review({"status": "dispatched",
                                                   "review_requested": False}))
        self.assertFalse(bot.should_request_review({"status": "pending_payment",
                                                    "review_requested": False}))
        self.assertFalse(bot.should_request_review({"status": "confirmed",
                                                    "review_requested": True}))


class TestJudgeDefense(unittest.TestCase):
    def test_three_structured_traps(self):
        self.assertEqual(list_traps(), ["low_cac", "copycat_moat", "audit_accuracy"])
        for trap_id in list_traps():
            trap = get_trap(trap_id)
            self.assertTrue(trap["title"])
            self.assertTrue(trap["trap"])
            self.assertTrue(trap["response"])
            self.assertGreaterEqual(len(trap["talking_points"]), 3)
            self.assertTrue(trap["proof"])

    def test_responses_cover_winning_angles(self):
        self.assertIn("viral", get_response("low_cac").lower())
        moat = get_response("copycat_moat").lower()
        self.assertTrue("moat" in moat or "integration" in moat)
        self.assertIn("human", get_response("audit_accuracy").lower())

    def test_unknown_trap_raises(self):
        with self.assertRaises(KeyError):
            get_trap("nope")

    def test_tailor_response_offline_and_online(self):
        offline = tailor_response("low_cac", client=FakeClient(configured=False))
        self.assertEqual(offline, get_response("low_cac"))
        client = FakeClient(text="tailored!")
        self.assertEqual(tailor_response("low_cac", context="price judge",
                                         client=client), "tailored!")
        self.assertIn("price judge", client.prompts[0])


if __name__ == "__main__":
    unittest.main()
