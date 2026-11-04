"""Shared Meta API client for UpTru 2.0.

Centralizes the base endpoint, model name, and API-key loading so every
core module talks to the same backend instead of hardcoding URLs.
"""

import json
import os

import requests


def _load_dotenv(path=".env"):
    """Minimal .env loader (no dependency): KEY=VALUE lines only.

    Fills os.environ for keys not already set; never overrides real
    environment variables. Missing file is a silent no-op (offline-first).
    """
    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip("\"'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv()

DEFAULT_BASE_URL = "https://api.meta.ai/v1"
DEFAULT_MODEL = "muse-spark-1.3"
DEFAULT_CONFIG_PATH = "config.json"
DEFAULT_TIMEOUT = 30


def _load_key_from_config(config_path):
    """Read ``meta_api_key`` from a JSON config file. Returns "" when missing."""
    if not config_path or not os.path.exists(config_path):
        return ""
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f).get("meta_api_key", "") or ""
    except Exception:
        return ""


class MetaClient:
    """Thin wrapper over the Meta chat-completions API."""

    def __init__(self, api_key=None, base_url=None, model=None,
                 config_path=DEFAULT_CONFIG_PATH, timeout=DEFAULT_TIMEOUT):
        self.base_url = (
            base_url
            or os.getenv("META_API_BASE_URL")
            or DEFAULT_BASE_URL
        ).rstrip("/")
        self.model = model or os.getenv("META_API_MODEL") or DEFAULT_MODEL
        self.timeout = timeout
        self.api_key = (
            api_key
            or os.getenv("MODEL_API_KEY")
            or os.getenv("META_API_KEY")
            or _load_key_from_config(config_path)
        )

    @property
    def chat_url(self):
        return self.base_url + "/chat/completions"

    @property
    def is_configured(self):
        key = (self.api_key or "").strip()
        return bool(key) and "YOUR_KEY" not in key

    def _headers(self):
        return {
            "Authorization": "Bearer %s" % self.api_key,
            "Content-Type": "application/json",
        }

    def chat_raw(self, messages, model=None, temperature=0.7, **kwargs):
        """POST a chat request and return the decoded JSON payload."""
        payload = {
            "model": model or self.model,
            "messages": messages,
            "temperature": temperature,
        }
        payload.update(kwargs)
        response = requests.post(
            self.chat_url, json=payload, headers=self._headers(),
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()

    def chat(self, messages, model=None, temperature=0.7, **kwargs):
        """POST a chat request and return the assistant message content."""
        data = self.chat_raw(messages, model=model, temperature=temperature, **kwargs)
        return data["choices"][0]["message"]["content"]

    def complete(self, prompt, system=None, temperature=0.7, **kwargs):
        """Convenience wrapper for a single user prompt with optional system prompt."""
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        return self.chat(messages, temperature=temperature, **kwargs)

    def generate_text(self, prompt, system=None, **kwargs):
        """Generate a text completion for a single prompt. Returns content."""
        return self.complete(prompt, system=system, **kwargs)

    def generate_image(self, prompt: str, size: str = "1024x1024"):
        """Generates visual brand assets using Meta's Muse Image model.

        Returns a URL when the API supplies one, else a data URI built from
        the returned base64 payload (embeds directly in <img> tags).
        """
        import base64

        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        payload = {"model": "muse-image-1.0", "prompt": prompt, "size": size, "n": 1}
        response = requests.post(f"{self.base_url}/images/generations", headers=headers, json=payload,
                                 timeout=self.timeout)
        response.raise_for_status()
        item = response.json()["data"][0]
        if item.get("url"):
            return item["url"]
        raw = item.get("b64_json", "")
        try:
            head = base64.b64decode(raw[:32])
        except Exception:
            head = b""
        if head.startswith(b"\x89PNG"):
            mime = "image/png"
        elif head.startswith(b"\xff\xd8"):
            mime = "image/jpeg"
        else:
            mime = "image/webp"
        return "data:%s;base64,%s" % (mime, raw)

    def deep_reasoning_audit(self, context_data: str):
        """Uses Muse Wonder for massive context reasoning and deep analysis."""
        return self.chat([
            {"role": "system", "content": "You are Muse Wonder, an advanced high-context reasoning engine."},
            {"role": "user", "content": context_data}
        ], model="muse-wonder-1.0")

    def segment_image(self, image_url: str):
        """SAM 3.1 visual segmentation — not integrated in this release.

        Raises NotImplementedError rather than returning mock data, so no
        caller can mistake it for a working integration.
        """
        raise NotImplementedError(
            "SAM 3.1 is not wired up; UpTru 2.0 ships Muse Spark, "
            "Muse Image, and Muse Voice Transcribe integrations.")


if __name__ == "__main__":
    client = MetaClient()
    print("base_url:", client.base_url)
    print("model:", client.model)
    print("chat_url:", client.chat_url)
    print("configured:", client.is_configured)
