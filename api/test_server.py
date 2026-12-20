from __future__ import annotations

import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from api import server


class TestOpenSourceServer(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        server.cache = server.TranscriptCache(os.path.join(self.tmp.name, "cache.db"))
        self.client = TestClient(server.app)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_health_and_platforms(self) -> None:
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")

        p = self.client.get("/v1/platforms")
        self.assertEqual(p.status_code, 200)
        self.assertTrue(len(p.json()["platforms"]) > 5)

    def test_optional_api_key_auth(self) -> None:
        with patch.dict(os.environ, {"FRAMECRAWL_API_KEY": "secret-key"}):
            res = self.client.post("/v1/discover", json={"url": "https://example.com"})
            self.assertEqual(res.status_code, 401)

    def test_mcp_initialize_and_list_tools(self) -> None:
        init = self.client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(init.status_code, 200)
        self.assertEqual(init.json()["result"]["serverInfo"]["name"], "framecrawl")

        tools = self.client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        self.assertEqual(tools.status_code, 200)
        names = [t["name"] for t in tools.json()["result"]["tools"]]
        self.assertEqual(names, ["discover_videos", "transcribe_url", "list_platforms"])

    def test_mcp_catalog(self):
        def rpc(method, **params):
            body = {"jsonrpc": "2.0", "id": 0, "method": method, "params": params}
            reply = self.client.post("/mcp", json=body).json()
            self.assertEqual(reply["id"], 0)
            return reply

        capabilities = rpc("initialize")["result"]["capabilities"]
        self.assertTrue({"tools", "prompts", "resources"} <= capabilities.keys())
        prompts = rpc("prompts/list")["result"]["prompts"]
        self.assertEqual(len(prompts), 3)
        for prompt in prompts:
            message = rpc("prompts/get", name=prompt["name"], arguments={})["result"]["messages"][0]
            self.assertEqual(message["role"], "user")
            self.assertIn("timestamp", message["content"]["text"])
        self.assertEqual(rpc("prompts/get", name="missing")["error"]["code"], -32602)
        resource = rpc("resources/list")["result"]["resources"][0]
        content = rpc("resources/read", uri=resource["uri"])["result"]["contents"][0]
        self.assertEqual(content["uri"], resource["uri"])
        self.assertIn("YouTube", content["text"])
        self.assertEqual(rpc("resources/templates/list")["result"]["resourceTemplates"], [])
        self.assertEqual(rpc("resources/read", uri="file:///etc/passwd")["error"]["code"], -32002)

    def test_ssrf_blocks_private_targets(self) -> None:
        for bad_url in ("http://127.0.0.1:8000/secret", "http://169.254.169.254/latest/meta-data/"):
            d = self.client.post("/v1/discover", json={"url": bad_url})
            self.assertEqual(d.status_code, 400)
            t = self.client.post("/v1/transcribe", json={"url": bad_url})
            self.assertEqual(t.status_code, 400)

    def test_upload_respects_size_limit(self) -> None:
        with patch.dict(os.environ, {"FRAMECRAWL_MAX_UPLOAD_MB": "1"}):
            oversized = b"0" * (1024 * 1024 + 1)
            res = self.client.post(
                "/v1/transcribe/file",
                files={"file": ("clip.mp3", oversized, "audio/mpeg")},
            )
            self.assertEqual(res.status_code, 413)

    def test_private_referer_is_rejected(self) -> None:
        res = self.client.post(
            "/v1/transcribe",
            json={"url": "https://example.com/video", "referer": "http://127.0.0.1/admin"},
        )
        self.assertEqual(res.status_code, 422)


if __name__ == "__main__":
    unittest.main()
