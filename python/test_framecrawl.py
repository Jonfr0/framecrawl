import io
import json
import os
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch

import framecrawl as cli

URL = "https://example.com/film"


@patch.dict(os.environ, {"FRAMECRAWL_API_KEY": "test-key"}, clear=True)
class TestCLI(unittest.TestCase):
    def run_cli(self, *args):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(args), 0)
            return out.getvalue()

    @patch("framecrawl.call")
    def test_requires_cap(self, call):
        for args in [[], ["--max-cents", "0"], ["--max-cents", "1.5"]]:
            with self.assertRaises(SystemExit) as exc:
                self.run_cli(URL, *args)
            self.assertEqual(exc.exception.code, 2)
        call.assert_not_called()

    @patch("framecrawl.call")
    def test_discovery(self, call):
        call.return_value = {"count": 0}
        self.assertEqual(json.loads(self.run_cli("discover", URL)), {"count": 0})
        call.assert_called_once_with(cli.CLOUD, "/v1/discover", {"url": URL})

    @patch("framecrawl.call")
    def test_cap_and_poll(self, call):
        call.side_effect = [{"id": "test"}, {"status": "completed", "spent_cents": 1,
            "items": [{"status": "completed", "result": {"segments": []}}]}]
        self.assertEqual(json.loads(self.run_cli(URL, "--max-cents", "3"))["cost_cents"], 1)
        body = call.call_args_list[0].args[2]
        self.assertEqual(body["spend_limit_cents"], 3)
        self.assertTrue(body["idempotency_key"])
        self.assertEqual(call.call_args_list[1].args[1], "/v1/batch/jobs/test")

    @patch("framecrawl.call")
    def test_custom_server_no_cloud_key(self, call):
        call.return_value = {"markdown": "# Sample"}
        self.assertEqual(self.run_cli(URL, "--server", "http://localhost:8000", "--markdown"), "# Sample\n")
        self.assertNotIn("test-key", str(call.call_args))

    @patch("framecrawl.call")
    def test_free(self, call):
        os.environ.pop("FRAMECRAWL_API_KEY")
        call.return_value = {"segments": [{"start": 2, "text": "Hi"}]}
        result = json.loads(self.run_cli(URL))
        self.assertEqual(result["cost_cents"], 0)
        self.assertEqual(result["segments"][0]["text"], "Hi")
        self.assertEqual(call.call_args.args[1], "/v1/transcribe")
