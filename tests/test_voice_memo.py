"""Tests for the voice-memo endpoint (no network, no audio needed)."""

import base64
import unittest
from unittest import mock


class TestVoiceMemoEndpoint(unittest.TestCase):
    def test_rejects_bad_bodies(self):
        import server

        for bad in ("nope", {}, {"filename": "a.mp3"}):
            ok, _, status = server.validate_voice_memo(bad)
            self.assertFalse(ok)
            self.assertEqual(status, 400)

    def test_rejects_bad_extension(self):
        import server

        ok, payload, status = server.validate_voice_memo({
            "filename": "notes.txt",
            "audio_b64": base64.b64encode(b"x").decode(),
        })
        self.assertFalse(ok)
        self.assertEqual(status, 400)

    def test_rejects_invalid_base64(self):
        import server

        ok, _, status = server.validate_voice_memo({
            "filename": "memo.mp3", "audio_b64": "!!!not-base64!!!",
        })
        self.assertFalse(ok)
        self.assertEqual(status, 400)

    def test_rejects_oversize(self):
        import server

        with mock.patch.object(server, "VOICE_MAX_B64", 10):
            ok, _, status = server.validate_voice_memo({
                "filename": "memo.mp3", "audio_b64": "A" * 11,
            })
        self.assertFalse(ok)
        self.assertEqual(status, 413)

    def test_happy_path_and_cleanup(self):
        import os
        import server

        seen = {}

        def fake_transcribe(path, language=None):
            seen["path"] = path
            seen["language"] = language
            self.assertTrue(path.endswith(".mp3"))
            self.assertTrue(os.path.exists(path))
            return "client wants a website"

        with mock.patch.object(server.voice_processor, "transcribe",
                               side_effect=fake_transcribe):
            with mock.patch.object(server.voice_processor, "summarize_memo",
                                   return_value="- wants website") as summ:
                ok, payload, status = server.validate_voice_memo({
                    "filename": "visit.mp3",
                    "audio_b64": base64.b64encode(b"fake-audio").decode(),
                    "language": "en",
                })
        self.assertTrue(ok)
        self.assertEqual(status, 200)
        self.assertEqual(payload["transcript"], "client wants a website")
        self.assertEqual(payload["summary"], "- wants website")
        self.assertEqual(seen["language"], "en")
        summ.assert_called_once_with("client wants a website")
        self.assertFalse(os.path.exists(seen["path"]))  # temp file removed

    def test_unconfigured_maps_to_503(self):
        import server

        with mock.patch.object(server.voice_processor, "transcribe",
                               side_effect=RuntimeError("not configured")):
            ok, payload, status = server.validate_voice_memo({
                "filename": "memo.mp3",
                "audio_b64": base64.b64encode(b"x").decode(),
            })
        self.assertFalse(ok)
        self.assertEqual(status, 503)
        self.assertIn("MODEL_API_KEY", payload["detail"])


if __name__ == "__main__":
    unittest.main()
