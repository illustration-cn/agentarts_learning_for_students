import os
import io
import json
import unittest
from unittest.mock import patch

from app.agentarts.client import AgentArtsClient
from app.textbooks import select_pages, signed_page_url, valid_page_signature


class TextbookVisionTests(unittest.TestCase):
    def test_manual_page_selection_rejects_out_of_range(self):
        with patch("app.textbooks.page_count", return_value=100):
            self.assertEqual(select_pages("垂直是什么", "grade7_down", 12)[0]["page"], 12)
            with self.assertRaises(ValueError):
                select_pages("垂直是什么", "grade7_down", 101)

    def test_signed_url_expires_and_detects_tampering(self):
        env = {"VISION_PUBLIC_BASE_URL": "https://demo.example.org", "VISION_IMAGE_URL_SECRET": "test-secret"}
        with patch.dict(os.environ, env):
            url = signed_page_url("grade7_down", 12, now=1000)
            self.assertIn("/grade7_down/pages/12.png", url)
            sig = url.split("sig=", 1)[1]
            self.assertTrue(valid_page_signature("grade7_down", 12, "1600", sig, now=1001))
            self.assertFalse(valid_page_signature("grade7_down", 13, "1600", sig, now=1001))
            self.assertFalse(valid_page_signature("grade7_down", 12, "1600", sig, now=1601))

    def test_mock_vision_identifies_source(self):
        with patch.dict(os.environ, {"AGENTARTS_MODE": "mock"}):
            result = AgentArtsClient().invoke_vision(
                query="什么是垂线？",
                image_urls=["https://example.org/page.png"],
                page_sources=[{"title": "七年级下册", "page": 12}],
            )
        self.assertIn("PDF第12页", result["message"])
        self.assertEqual(result["mode"], "mock")

    def test_live_vision_sends_image_urls_as_array(self):
        captured = []
        def fake_urlopen(request, timeout):
            captured.append(request)
            return io.BytesIO(json.dumps({"outputs": {"responseContent": "按原页回答"}}).encode())
        env = {
            "AGENTARTS_MODE": "live",
            "AGENTARTS_VISION_ENDPOINT": "https://agentarts.example.org/invocations",
            "AGENTARTS_VISION_API_KEY": "test-key",
        }
        with patch.dict(os.environ, env), patch("urllib.request.urlopen", side_effect=fake_urlopen):
            result = AgentArtsClient().invoke_vision(
                query="什么是垂线？",
                image_urls=["https://pages.example.org/10.png"],
                page_sources=[{"title": "七年级下册", "page": 10}],
            )
        self.assertEqual(result["message"], "按原页回答")
        payload = json.loads(captured[0].data)
        self.assertEqual(payload["inputs"]["image"], ["https://pages.example.org/10.png"])
        self.assertIn("PDF第10页", payload["inputs"]["query"])


if __name__ == "__main__":
    unittest.main()
