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


if __name__ == "__main__":
    unittest.main()
