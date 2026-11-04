"""Unit tests for core.meta_client (no network access)."""

import os
import unittest
from unittest import mock

from core.meta_client import (
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    MetaClient,
)


class TestMetaClientDefaults(unittest.TestCase):
    def test_default_endpoint_and_model(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            client = MetaClient(api_key="dummy", config_path=None)
        self.assertEqual(client.base_url, "https://api.meta.ai/v1")
        self.assertEqual(client.base_url, DEFAULT_BASE_URL)
        self.assertEqual(client.model, "muse-spark-1.3")
        self.assertEqual(client.model, DEFAULT_MODEL)
        self.assertEqual(client.chat_url, "https://api.meta.ai/v1/chat/completions")

    def test_env_and_explicit_overrides(self):
        with mock.patch.dict(
            os.environ,
            {"MODEL_API_KEY": "env-key", "META_API_MODEL": "env-model"},
            clear=True,
        ):
            client = MetaClient(config_path=None)
        self.assertEqual(client.api_key, "env-key")
        self.assertEqual(client.model, "env-model")
        self.assertTrue(client.is_configured)

        explicit = MetaClient(
            api_key="k", base_url="https://example.test/v2/", model="m",
            config_path=None,
        )
        self.assertEqual(explicit.base_url, "https://example.test/v2")
        self.assertEqual(explicit.chat_url, "https://example.test/v2/chat/completions")
        self.assertEqual(explicit.model, "m")

    def test_unconfigured_without_key(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            client = MetaClient(config_path=None)
        self.assertFalse(client.is_configured)

    def test_chat_posts_expected_payload(self):
        client = MetaClient(api_key="k", config_path=None)
        fake_response = mock.Mock()
        fake_response.json.return_value = {
            "choices": [{"message": {"content": "hello"}}]
        }
        with mock.patch("core.meta_client.requests.post", return_value=fake_response) as post:
            result = client.chat([{"role": "user", "content": "hi"}])
        self.assertEqual(result, "hello")
        post.assert_called_once()
        _, kwargs = post.call_args
        self.assertEqual(kwargs["json"]["model"], "muse-spark-1.3")
        self.assertEqual(kwargs["json"]["messages"], [{"role": "user", "content": "hi"}])
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer k")

    def test_generate_text_delegates_to_complete(self):
        client = MetaClient(api_key="k", config_path=None)
        with mock.patch.object(client, "complete", return_value="text") as complete:
            result = client.generate_text("do it", system="sys", temperature=0.1)
        self.assertEqual(result, "text")
        complete.assert_called_once_with("do it", system="sys", temperature=0.1)

    def test_complete_builds_messages(self):
        client = MetaClient(api_key="k", config_path=None)
        with mock.patch.object(client, "chat_raw", return_value={
            "choices": [{"message": {"content": "done"}}]
        }) as chat_raw:
            result = client.complete("write this", system="be brief")
        self.assertEqual(result, "done")
        messages = chat_raw.call_args[0][0]
        self.assertEqual(messages[0], {"role": "system", "content": "be brief"})
        self.assertEqual(messages[1], {"role": "user", "content": "write this"})


    def test_generate_image_posts_expected_payload(self):
        client = MetaClient(api_key="k", config_path=None)
        fake_response = mock.Mock()
        fake_response.json.return_value = {"data": [{"url": "https://img.test/1.png"}]}
        with mock.patch("core.meta_client.requests.post", return_value=fake_response) as post:
            url = client.generate_image("a logo", size="512x512")
        self.assertEqual(url, "https://img.test/1.png")
        post.assert_called_once()
        args, kwargs = post.call_args
        self.assertEqual(args[0], "https://api.meta.ai/v1/images/generations")
        self.assertEqual(kwargs["json"]["model"], "muse-image-1.0")
        self.assertEqual(kwargs["json"]["prompt"], "a logo")
        self.assertEqual(kwargs["json"]["size"], "512x512")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer k")

    def test_generate_image_handles_b64_payload(self):
        import base64

        client = MetaClient(api_key="k", config_path=None)
        png_b64 = base64.b64encode(b"\x89PNG" + b"\x00" * 20).decode()
        fake_response = mock.Mock()
        fake_response.json.return_value = {"data": [{"b64_json": png_b64}]}
        with mock.patch("core.meta_client.requests.post", return_value=fake_response):
            uri = client.generate_image("a logo")
        self.assertTrue(uri.startswith("data:image/png;base64,"))

    def test_deep_reasoning_audit_uses_wonder(self):
        client = MetaClient(api_key="k", config_path=None)
        with mock.patch.object(client, "chat", return_value="deep") as chat:
            result = client.deep_reasoning_audit("context here")
        self.assertEqual(result, "deep")
        chat.assert_called_once()
        messages = chat.call_args.args[0]
        kwargs = chat.call_args.kwargs
        self.assertEqual(kwargs["model"], "muse-wonder-1.0")
        self.assertEqual(messages[0]["role"], "system")
        self.assertIn("Muse Wonder", messages[0]["content"])
        self.assertEqual(messages[1], {"role": "user", "content": "context here"})

    def test_segment_image_not_integrated(self):
        client = MetaClient(api_key="k", config_path=None)
        with self.assertRaises(NotImplementedError):
            client.segment_image("https://img.test/1.png")


class TestDotenvLoader(unittest.TestCase):
    def test_fills_missing_keys_only(self):
        import tempfile

        from core.meta_client import _load_dotenv

        with tempfile.NamedTemporaryFile("w", suffix=".env",
                                         delete=False) as tmp:
            tmp.write("# comment\n\nUPTRU_TEST_DOTENV_KEY=from-file\n"
                      "UPTRU_TEST_DOTENV_QUOTED=\"quoted value\"\n"
                      "MALFORMED LINE WITHOUT EQUALS\n")
            path = tmp.name
        self.addCleanup(os.remove, path)
        with mock.patch.dict(
                os.environ, {"UPTRU_TEST_DOTENV_QUOTED": "real-env"},
                clear=True):
            _load_dotenv(path)
            self.assertEqual(os.environ["UPTRU_TEST_DOTENV_KEY"], "from-file")
            self.assertEqual(os.environ["UPTRU_TEST_DOTENV_QUOTED"],
                             "real-env")
        with mock.patch.dict(os.environ, {}, clear=True):
            _load_dotenv(path)
            self.assertEqual(os.environ["UPTRU_TEST_DOTENV_QUOTED"],
                             "quoted value")

    def test_missing_file_is_silent_noop(self):
        from core.meta_client import _load_dotenv

        with mock.patch.dict(os.environ, {}, clear=True):
            _load_dotenv("does-not-exist-12345.env")
            self.assertEqual(dict(os.environ), {})


if __name__ == "__main__":
    unittest.main()
