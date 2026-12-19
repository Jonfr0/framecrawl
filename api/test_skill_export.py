"""Test the skill's file-only path without external media or credentials."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "skills/framecrawl/scripts/export_transcript.py"


class SkillExportTest(unittest.TestCase):
    def setUp(self):
        self.output = Path(self.enterContext(tempfile.TemporaryDirectory())) / "result.txt"

    def run_export(self, response):
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(self.output)],
            input=json.dumps(response), capture_output=True, text=True,
        )

    def test_only_numeric_and_boolean_summary_leaves_exporter(self):
        response = {
            "title": "outside title", "markdown": "outside markdown",
            "segments": [{"start": 4.5, "text": "Outside transcript 🎧"}],
            "cached": False, "cost_cents": 3,
        }
        result = self.run_export(response)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")
        self.assertEqual(json.loads(result.stdout), {"segment_count": 1, "cached": False, "cost_cents": 3})
        self.assertEqual(self.output.read_text(encoding="utf-8"), "[4.500s] Outside transcript 🎧\n")

        response.update(cached="outside", cost_cents="outside")
        self.output.unlink()
        self.assertEqual(json.loads(self.run_export(response).stdout), {"segment_count": 1})

    def test_invalid_input_never_echoes_content_or_creates_output(self):
        for response in [{"detail": "outside"}, {"segments": []},
                         {"segments": [{"start": "outside", "text": "outside"}]}]:
            result = self.run_export(response)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("outside", result.stderr + result.stdout)
            self.assertFalse(self.output.exists())

    def test_existing_file_is_preserved(self):
        self.output.write_text("original")
        result = self.run_export({"segments": [{"start": 0, "text": "replacement"}]})
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.output.read_text(), "original")
