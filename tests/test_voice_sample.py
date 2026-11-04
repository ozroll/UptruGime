"""Tests for the voice-to-lead sample endpoints (no network, no audio)."""
import base64
import os
import unittest


class TestVoiceBotSample(unittest.TestCase):
    def test_offline_sample_shape(self):
        from core.voice_bot import VoiceBot

        out = VoiceBot().transcribe()
        self.assertTrue(out["is_sample"])
        self.assertIn("Sample offline", out["badge"])
        self.assertIn("Kasi Touch Auto Repairs", out["transcript"])
        self.assertEqual(out["extracted_lead"]["phone"], "+27 82 555 0117")
        self.assertEqual(out["confidence"], 0.92)

    def test_live_failure_falls_back_to_sample(self):
        from unittest import mock

        from core.voice_bot import VoiceBot

        client = mock.MagicMock()
        client.is_configured = True
        client.base_url = "https://example.test/v1"
        client.api_key = "k"
        client.timeout = 5
        client.generate_text.side_effect = RuntimeError("boom")
        bot = VoiceBot(meta_client=client)
        with mock.patch("core.voice_bot.requests") as req:
            req.post.return_value.json.return_value = {"text": "hello daveyton"}
            out = bot.transcribe(audio_bytes=b"fake")
        # transcribe path ran (mocked), extraction fell back gracefully
        self.assertFalse(out["is_sample"])
        self.assertEqual(out["transcript"], "hello daveyton")

    def test_tts_sample_offline(self):
        from core.voice_bot import VoiceBot

        out = VoiceBot().text_to_speech("hello")
        self.assertTrue(out["is_sample"])
        self.assertIn("Sample offline", out["badge"])

    def test_sample_memo_file_exists(self):
        import json

        path = os.path.join(os.path.dirname(
            os.path.dirname(os.path.abspath(__file__))),
            "data", "sample_voice_memo.json")
        with open(path, encoding="utf-8") as f:
            sample = json.load(f)
        self.assertIn("Kasi Touch Auto Repairs", sample["transcript"])


class TestVoiceSampleEndpoints(unittest.TestCase):
    def test_routes_registered(self):
        import server

        paths = [getattr(r, "path", "") for r in server.app.routes]
        for route in ("/api/voice/sample", "/api/voice/transcribe",
                      "/api/voice/tts"):
            self.assertIn(route, paths)

    def test_transcribe_empty_body_serves_sample(self):
        import server

        ok, payload, status = server.validate_voice_transcribe({})
        self.assertTrue(ok)
        self.assertEqual(status, 200)
        self.assertTrue(payload["is_sample"])

    def test_transcribe_rejects_bad_body(self):
        import server

        ok, _, status = server.validate_voice_transcribe("nope")
        self.assertFalse(ok)
        self.assertEqual(status, 400)

    def test_transcribe_rejects_invalid_base64(self):
        import server

        ok, _, status = server.validate_voice_transcribe(
            {"audio_base64": "!!!not-base64!!!"})
        self.assertFalse(ok)
        self.assertEqual(status, 400)

    def test_transcribe_offline_audio_serves_sample(self):
        import server

        ok, payload, status = server.validate_voice_transcribe(
            {"audio_base64": base64.b64encode(b"fake-audio").decode()})
        self.assertTrue(ok)
        self.assertEqual(status, 200)
        self.assertTrue(payload["is_sample"])

    def test_tts_defaults_and_shape(self):
        import server

        ok, payload, status = server.validate_voice_tts({})
        self.assertTrue(ok)
        self.assertEqual(status, 200)
        self.assertTrue(payload["is_sample"])
        self.assertIn("Sample offline", payload["badge"])


class TestVoicePanelWiring(unittest.TestCase):
    def test_panel_markers_present(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "templates", "index.html"),
                  encoding="utf-8") as f:
            html = f.read()
        for marker in ('id="voice-tab"', 'data-tab="vox"', 'id="p-vox"',
                       'id="voice-badge"', 'id="transcript-text"',
                       'id="record-btn"', 'id="use-sample-btn"',
                       'id="tts-btn"', "loadVoiceSample",
                       "addVoiceLeadToRadar", "/api/voice/sample",
                       "/api/voice/tts",
                       "Muse Spark 1.3 / Muse Image 1.0 / Muse Voice"):
            self.assertIn(marker, html)

    def test_legacy_voice_tab_still_absent(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "templates", "index.html"),
                  encoding="utf-8") as f:
            html = f.read()
        for gone in ('data-tab="voice"', 'id="p-voice"', '$("vGo")',
                     "VOICE_SAMPLE"):
            self.assertNotIn(gone, html)


if __name__ == "__main__":
    unittest.main()
