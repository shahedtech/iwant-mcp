import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from iwant_mcp import server, tracker


class TrackerAndUndoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)
        self.queue_file = self.tmp_path / "queue.json"
        self.data_dir = self.tmp_path / ".iwant-mcp"
        self.data_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_already_have_it_checks_history_path_and_mcp_configs(self):
        antigravity_cfg = self.tmp_path / "mcp_config.json"
        antigravity_cfg.write_text(
            json.dumps({"mcpServers": {"ripgrep-mcp": {"command": "rg"}}}),
            encoding="utf-8",
        )
        codex_cfg = self.tmp_path / "config.toml"
        codex_cfg.write_text('[mcp_servers.bat-mcp]\ncommand = "bat"\n', encoding="utf-8")

        tracker.save_queue_orig = tracker.save_queue
        with (
            patch.object(tracker, "DATA_DIR", self.data_dir),
            patch.object(tracker, "QUEUE_FILE", self.queue_file),
            patch.object(
                tracker,
                "_get_mcp_config_paths",
                return_value={"antigravity": antigravity_cfg, "codex": codex_cfg},
            ),
            patch.object(tracker.shutil, "which", side_effect=lambda c: "/usr/bin/rg" if c == "rg" else None),
        ):
            tracker.save_queue([
                {
                    "id": "snap_1",
                    "status": "done",
                    "name": "ripgrep",
                    "summary": "Fast grep",
                    "installed_at": "2026-12-14T10:00:00",
                }
            ])

            res = tracker.check_already_installed(
                query="ripgrep",
                commands=["rg"],
                mcp_names=["ripgrep-mcp"],
            )
            self.assertTrue(res["already_installed"])
            self.assertEqual(len(res["history_matches"]), 1)
            self.assertEqual(res["commands_on_path"]["rg"], "/usr/bin/rg")
            self.assertEqual(res["mcp_registrations"][0]["server_name"], "ripgrep-mcp")

            res_codex = tracker.check_already_installed(query="bat-mcp", mcp_names=["bat-mcp"])
            self.assertTrue(res_codex["already_installed"])
            self.assertEqual(res_codex["mcp_registrations"][0]["agent"], "codex")

    def test_what_did_i_install_and_1click_undo(self):
        mcp_cfg = self.tmp_path / "mcp_config.json"
        mcp_cfg.write_text(
            json.dumps({
                "mcpServers": {
                    "keep-me": {"command": "keep"},
                    "demo-tool": {"command": "demo"},
                }
            }),
            encoding="utf-8",
        )
        created_dir = self.tmp_path / "demo_repo"
        created_dir.mkdir()
        (created_dir / "README.md").write_text("hi", encoding="utf-8")

        with (
            patch.object(tracker, "DATA_DIR", self.data_dir),
            patch.object(tracker, "QUEUE_FILE", self.queue_file),
            patch.object(tracker, "run_cli_command", return_value=subprocess.CompletedProcess([], 0)) as mock_cli,
        ):
            tracker.save_queue([
                {
                    "id": "snap_20261214_01",
                    "created_at": "2026-12-14T12:00:00",
                    "image_path": str(self.tmp_path / "snap.png"),
                    "status": "pending",
                    "name": "",
                    "summary": "",
                }
            ])

            ok, _ = tracker.mark_item_done(
                snap_id="snap_20261214_01",
                name="demo-tool",
                summary="Installed demo-tool via pip and registered MCP.",
                packages=[{"manager": "pip", "name": "demo-tool"}],
                mcp_entries=[{"agent": "antigravity", "server_name": "demo-tool", "config_path": str(mcp_cfg)}],
                created_paths=[str(created_dir)],
            )
            self.assertTrue(ok)

            history_json = server.what_did_i_install()
            history = json.loads(history_json)
            self.assertEqual(len(history), 1)
            self.assertEqual(history[0]["name"], "demo-tool")

            # Undo last iwant
            undo_report = json.loads(server.undo_iwant())
            self.assertTrue(undo_report["ok"])
            self.assertFalse(created_dir.exists())

            updated_cfg = json.loads(mcp_cfg.read_text(encoding="utf-8"))
            self.assertIn("keep-me", updated_cfg["mcpServers"])
            self.assertNotIn("demo-tool", updated_cfg["mcpServers"])
            mock_cli.assert_called_once()

            # History should now be empty (item marked undone)
            self.assertEqual(tracker.get_installed_history(), [])


if __name__ == "__main__":
    unittest.main()
