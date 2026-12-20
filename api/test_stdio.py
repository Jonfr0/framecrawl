import json
import os
import unittest
from unittest.mock import patch

from api.stdio import handle


class StdioTest(unittest.IsolatedAsyncioTestCase):
    async def request(self, method, **params):
        msg = {"jsonrpc": "2.0", "id": 0, "method": method, "params": params}
        reply = json.loads(await handle(json.dumps(msg)))
        self.assertEqual(reply["id"], 0)
        return reply

    @patch.dict(os.environ, FRAMECRAWL_API_KEY="")
    async def test_session(self):
        self.assertIn("tools", (await self.request("initialize"))["result"]["capabilities"])
        self.assertIsNone(await handle('{"jsonrpc":"2.0","method":"notifications/initialized"}'))
        self.assertEqual((await self.request("ping"))["result"], {})
        tools = (await self.request("tools/list"))["result"]["tools"]
        self.assertEqual({t["name"] for t in tools}, {"list_platforms", "discover_videos", "transcribe_url"})
        result = await self.request("tools/call", name="list_platforms")
        self.assertTrue(result["result"]["structuredContent"]["platforms"])
        blocked = await self.request("tools/call", name="discover_videos", arguments={"url": "http://127.0.0.1"})
        self.assertTrue(blocked["result"]["isError"])

    @patch.dict(os.environ, FRAMECRAWL_API_KEY="test")
    async def test_errors(self):
        self.assertEqual(json.loads(await handle("{"))["error"]["code"], -32700)
        self.assertEqual((await self.request("tools/list"))["error"]["code"], -32000)
