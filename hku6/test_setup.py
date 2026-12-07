"""Exercise fresh installs and upgrades using a temporary WorkBuddy home."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from configure_workbuddy import MODEL_URL, configure, same_connector
from gateway import TEXT_MODELS


class WorkBuddySetup(unittest.TestCase):
    def setUp(self):
        # No test can reach the user's WorkBuddy files or HKU subscription.
        files = tempfile.TemporaryDirectory()
        self.addCleanup(files.cleanup)
        home = Path(files.name)
        self.settings = home / ".workbuddy-ai"
        self.settings.mkdir()
        self.app = home / "HKU Models.app" / "Contents" / "MacOS" / "HKUModels"
        self.app.parent.mkdir(parents=True)
        self.app.touch()
        self.enterContext(patch("configure_workbuddy.Path.home", return_value=home))
        self.enterContext(patch.dict("os.environ", {"PROXY_API_KEY": "fake-local", "HKU_API_KEY": "fake-upstream"}))

    def test_fresh_setup_and_repeat(self):
        other = {"id": "other", "url": "https://example.invalid", "extra": 1}
        model_file, mcp_file = self.settings / "models.json", self.settings / "mcp.json"
        model_file.write_text(json.dumps([other]))
        unrelated = {"command": "another-tool", "args": []}
        mcp_file.write_text(json.dumps({"otherSetting": True, "mcpServers": {"other": unrelated}}))
        configure(self.app)
        result = json.loads(model_file.read_text())
        self.assertEqual(result[0], other)
        self.assertEqual({r["id"] for r in result[1:]}, set(TEXT_MODELS))
        self.assertTrue(all(r["url"] == MODEL_URL and r["apiKey"] == "fake-local" for r in result[1:]))
        # The WorkBuddy picker should start Neon at the same level as the MCP tool.
        neon = next(row for row in result if row["id"] == "gemini-4-neon")
        self.assertEqual(neon["reasoning"]["defaultEffort"], "high")
        data = json.loads(mcp_file.read_text())
        self.assertTrue(data["otherSetting"])
        self.assertEqual(data["mcpServers"]["other"], unrelated)
        self.assertEqual(data["mcpServers"]["hku-staff"]["command"], str(self.app))
        self.assertEqual(data["mcpServers"]["hku-staff"]["args"], ["--mcp"])
        for f in (model_file, mcp_file):
            self.assertEqual(f.stat().st_mode & 0o777, 0o600)
            self.assertNotIn("fake-upstream", f.read_text())
        before = [f.read_bytes() for f in (model_file, mcp_file)]
        configure(self.app)
        self.assertEqual(before, [f.read_bytes() for f in (model_file, mcp_file)])

    def test_conflict_preserves_both_files(self):
        # Existing connectors with unrelated commands belong to their user.
        model_file, mcp_file = self.settings / "models.json", self.settings / "mcp.json"
        model_file.write_text("[]")
        original = '{"mcpServers":{"hku-staff":{"command":"other"}}}'
        mcp_file.write_text(original)
        with self.assertRaisesRegex(SystemExit, "different connector"):
            configure(self.app)
        self.assertEqual(mcp_file.read_text(), original)
        self.assertEqual(model_file.read_text(), "[]")

    def test_original_project_connector_upgrade(self):
        # Both parts of the old command must point into the same project.
        legacy = {"command": "/example/project/.venv-hku6/bin/python",
                  "args": ["/example/project/hku6/connector.py"]}
        self.assertTrue(same_connector(legacy, self.app))
        legacy["args"] = ["/example/other/hku6/connector.py"]
        self.assertFalse(same_connector(legacy, self.app))


if __name__ == "__main__":
    unittest.main()
