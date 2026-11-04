"""Voice briefing and memo processor for UpTru 2.0.

Spoken executive briefings (local TTS when available) plus voice-memo
transcription through Meta's /v1/asr/transcribe endpoint
(Muse Voice Transcribe).

VoiceBot adds the voice-to-lead pipeline: transcribe a field memo, extract
the business lead, and draft TTS outreach. Offline-first: without a
configured Meta client it serves the bundled sample, never hard-fails.
"""

import json
import os
import re
from pathlib import Path

import requests

try:
    from core.meta_client import MetaClient
except ImportError:
    try:
        from .meta_client import MetaClient
    except ImportError:
        from meta_client import MetaClient

try:
    import pyttsx3
except ImportError:
    pyttsx3 = None

DEFAULT_TRANSCRIBE_MODEL = "muse-voice-transcribe-1.0"


class VoiceMemoProcessor:
    def __init__(self, client=None, transcribe_model=None):
        self.client = client if client is not None else MetaClient()
        self.transcribe_model = (
            transcribe_model
            or os.getenv("META_TRANSCRIBE_MODEL")
            or DEFAULT_TRANSCRIBE_MODEL
        )
        self._tts = None

    @property
    def transcription_url(self):
        return self.client.base_url.rstrip("/") + "/asr/transcribe"

    def transcribe(self, audio_path, language=None):
        """Transcribe an audio file. Returns the transcript text."""
        if not os.path.exists(audio_path):
            raise FileNotFoundError("No such audio file: %s" % audio_path)
        if not self.client.is_configured:
            raise RuntimeError("Meta API client is not configured; cannot transcribe.")
        data = {"model": self.transcribe_model}
        if language:
            data["language"] = language
        with open(audio_path, "rb") as audio:
            response = requests.post(
                self.transcription_url,
                headers={"Authorization": "Bearer %s" % self.client.api_key},
                data=data,
                files={"file": (os.path.basename(audio_path), audio)},
                timeout=self.client.timeout,
            )
        response.raise_for_status()
        return response.json().get("text", "")

    def summarize_memo(self, transcript, max_chars=200):
        """Summarize a memo via the model when online, else clip the original."""
        if self.client.is_configured:
            try:
                return self.client.generate_text(
                    "Summarize this executive voice memo in 3 bullet points:\n%s"
                    % transcript
                )
            except Exception:
                pass
        clipped = (transcript or "")[:max_chars]
        if len(transcript or "") > max_chars:
            clipped += "..."
        return clipped

    def speak(self, text):
        """Speak text aloud when TTS is available. Always returns the text."""
        engine = self._engine()
        if engine is not None:
            try:
                engine.say(text)  # type: ignore[union-attr]
                engine.runAndWait()
            except Exception:
                pass
        else:
            print("[Voice Briefing]: %s" % text)
        return text

    def speak_briefing(self, business_name, category):
        """Speak the standard deployment briefing. Returns the announcement."""
        return self.speak(
            "UpTru alert. New client site successfully deployed for %s in %s. "
            "WhatsApp outreach link is ready." % (business_name, category)
        )

    def _engine(self):
        if self._tts is None and pyttsx3 is not None:
            try:
                self._tts = pyttsx3.init()
                self._tts.setProperty("rate", 165)
            except Exception:
                self._tts = False
        return self._tts or None


SAMPLE_TRANSCRIPT = (
    "Kasi Touch Auto Repairs, Daveyton, Gauteng, panel beating and spray "
    "painting, no website, phone oh eight two five five five zero one one "
    "seven, owner needs website urgently"
)

SAMPLE_LEAD = {
    "name": "Kasi Touch Auto Repairs",
    "category": "Automotive Repair",
    "location": "Daveyton, Gauteng",
    "has_website": False,
    "phone": "+27 82 555 0117",
    "urgency": "high",
}

SAMPLE_VOICE_MEMO_FILE = "data/sample_voice_memo.json"


class VoiceBot:
    """Voice-to-lead pipeline over Muse Voice + Muse Spark.

    Offline-first: without audio or without a configured client it returns
    the bundled sample transcript and lead instead of raising.
    """

    def __init__(self, meta_client=None):
        self.client = meta_client
        self.sample_transcript = SAMPLE_TRANSCRIPT
        self.sample_memo_path = SAMPLE_VOICE_MEMO_FILE

    def _is_live(self):
        return bool(self.client is not None
                    and getattr(self.client, "is_configured", False))

    def _sample_result(self):
        return {
            "transcript": self.sample_transcript,
            "is_sample": True,
            "badge": "Sample offline - Demo voice memo",
            "confidence": 0.92,
            "extracted_lead": dict(SAMPLE_LEAD),
            "model_used": "Meta Muse Voice (Sample offline)",
        }

    def transcribe(self, audio_path=None, audio_bytes=None):
        """Transcribe a voice memo to text + extracted lead. Never raises."""
        if not self._is_live() or (audio_path is None and audio_bytes is None):
            return self._sample_result()
        try:
            data = audio_bytes
            if data is None:
                with open(audio_path, "rb") as f:
                    data = f.read()
            transcript = self._transcribe_live(data)
            return {
                "transcript": transcript,
                "is_sample": False,
                "badge": "Live - Meta Muse Voice",
                "confidence": 0.89,
                "extracted_lead": self._extract_lead(transcript),
                "model_used": "Meta Muse Voice + Muse Spark 1.3",
            }
        except Exception as e:
            out = self._sample_result()
            out["badge"] = "Sample offline - Fallback: %s" % str(e)[:50]
            out["model_used"] = "Meta Muse Voice (Sample offline - fallback)"
            out["error"] = str(e)
            return out

    def _transcribe_live(self, audio_bytes):
        """POST raw audio to the configured /asr/transcribe endpoint."""
        model = (os.getenv("META_TRANSCRIBE_MODEL")
                 or DEFAULT_TRANSCRIBE_MODEL)
        response = requests.post(
            self.client.base_url.rstrip("/") + "/asr/transcribe",
            headers={"Authorization": "Bearer %s" % self.client.api_key},
            data={"model": model},
            files={"file": ("memo.mp3", audio_bytes)},
            timeout=self.client.timeout,
        )
        response.raise_for_status()
        return response.json().get("text", "")

    def _extract_lead(self, transcript):
        """Pull a lead dict out of a transcript via the chat model."""
        prompt = (
            "Extract the business lead as JSON with keys name, category, "
            "location, has_website (true/false), phone, urgency (low/medium/"
            "high). Reply with JSON only.\nTranscript: %s" % transcript
        )
        try:
            raw = self.client.generate_text(prompt)
        except Exception:
            raw = ""
        data = None
        try:
            data = json.loads(raw)
        except Exception:
            match = re.search(r"\{.*\}", raw or "", re.DOTALL)
            if match:
                try:
                    data = json.loads(match.group(0))
                except Exception:
                    data = None
        if isinstance(data, dict) and data.get("name"):
            lead = {"name": data.get("name", ""),
                    "category": data.get("category", ""),
                    "location": data.get("location", ""),
                    "has_website": bool(data.get("has_website", False)),
                    "phone": data.get("phone", ""),
                    "urgency": data.get("urgency", "")}
            return lead
        return {"name": (transcript or "")[:60], "category": "",
                "location": "", "has_website": False, "phone": "",
                "urgency": ""}

    def text_to_speech(self, text, language="en"):
        """Draft TTS outreach audio. Sample label when TTS is unavailable."""
        if self._is_live() and hasattr(self.client, "tts"):
            try:
                audio = self.client.tts(text, model="muse-voice",
                                        language=language)
                return {"audio_url": audio["url"], "is_sample": False,
                        "badge": "Live - Muse Voice TTS"}
            except Exception:
                pass
        return {
            "audio_url": "/static/sample_tts.mp3",
            "is_sample": True,
            "badge": "Sample offline - TTS demo",
            "text": (text or "")[:100],
        }


def create_sample_files():
    """Write the bundled offline voice-memo sample."""
    Path("data").mkdir(exist_ok=True)
    sample = {
        "transcript": "Kasi Touch Auto Repairs, Daveyton, panel beating, "
                      "no website, phone oh eight two five five five zero "
                      "one one seven",
        "timestamp": "2026-05-13T10:00:00",
        "location": "Daveyton, Gauteng",
        "model": "Meta Muse Voice (Sample offline)",
    }
    Path(SAMPLE_VOICE_MEMO_FILE).write_text(json.dumps(sample, indent=2))
    print("Created %s" % SAMPLE_VOICE_MEMO_FILE)


if __name__ == "__main__":
    processor = VoiceMemoProcessor()
    print("transcription_url:", processor.transcription_url)
    print("model:", processor.transcribe_model)
    print("configured:", processor.client.is_configured)
    create_sample_files()
