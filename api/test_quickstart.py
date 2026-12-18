"""Exercise the documented workflows without media downloads or a paid model."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from yt_dlp import parse_options

from api import server

SAMPLE = (Path(__file__).resolve().parents[1] / "examples" / "Launch.vtt").read_bytes()


class QuickstartTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"FRAMECRAWL_API_KEY": ""}))
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(server, "cache", server.TranscriptCache(Path(tmp) / "test.db")))
        self.client = self.enterContext(TestClient(server.app))

    def call(self, tool, **args):
        result = self.client.post("/mcp", json={
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": tool, "arguments": args},
        }).json()["result"]
        self.assertFalse(result.get("isError"), result)
        return result

    def test_upload_example(self):
        with patch.object(server, "transcribe_audio_file") as model:
            result = self.client.post("/v1/transcribe/file", files={"file": ("Launch.vtt", SAMPLE)}).json()
            self.assertEqual(result["source"], "webvtt")
            self.assertEqual(result["segments"][1]["start"], 4.5)
            self.assertIn("[00:04] The first customer indexed 300 interviews.", result["markdown"])
            bad = self.client.post("/v1/transcribe/file", files={"file": ("empty.VTT", b"WEBVTT")})
            self.assertEqual(bad.status_code, 422)
            model.assert_not_called()

    def test_discovery_rest_and_mcp(self):
        page = "https://example.com/watch"
        html = '<video src="https://example.com/video.mp4"></video>'
        with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]), \
             patch.object(server.website_discovery, "fetch_page_html", return_value=(page, html, False)):
            rest = self.client.post("/v1/discover", json={"url": page}).json()
            mcp = self.call("discover_videos", url=page)
        self.assertEqual(rest["videos"][0]["url"], "https://example.com/video.mp4")
        self.assertEqual(rest["videos"], mcp["structuredContent"]["videos"])
        self.assertEqual(json.loads(mcp["content"][0]["text"]), mcp["structuredContent"])

    def test_caption_first_then_cached_json(self):
        def extract(cmd, **kwargs):
            opts = parse_options(cmd[1:]).ydl_opts
            self.assertTrue(opts["skip_download"] and opts["writesubtitles"])
            self.assertFalse(opts["simulate"])
            output = Path(cmd[cmd.index("-o") + 1]).parent
            (output / "media.en.vtt").write_bytes(SAMPLE)
            return subprocess.CompletedProcess(cmd, 0, stdout='{"title":"Launch","duration":13}')

        url = "https://www.youtube.com/watch?v=samplevideo"
        with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]), \
             patch("api.transcriber.subprocess.run", side_effect=extract) as process:
            first = self.client.post("/v1/transcribe", json={"url": url}).json()
            self.assertEqual(first["platform"], "youtube")
            self.assertEqual(first["source"], "native-captions")
            self.assertFalse(first["cached"])
            second = self.call("transcribe_url", url=url, format="json")
            self.assertTrue(json.loads(second["content"][0]["text"])["cached"])
            process.assert_called_once()
