import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image

from iwant_mcp import cli, launcher, platform


def _make_png_bytes() -> bytes:
    img = Image.new("RGB", (4, 4), color=(10, 20, 30))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class CrossPlatformTests(unittest.TestCase):
    def test_os_detection_and_fonts_and_hints(self):
        with patch.object(platform.sys, "platform", "win32"):
            self.assertEqual(platform.get_os(), "windows")
            self.assertEqual(platform.get_ui_font(), "Segoe UI")
            self.assertEqual(platform.get_screenshot_hint(), "Win + Shift + S")

        with patch.object(platform.sys, "platform", "darwin"):
            self.assertEqual(platform.get_os(), "macos")
            self.assertEqual(platform.get_ui_font(), "Helvetica Neue")
            self.assertEqual(platform.get_screenshot_hint(), "Cmd + Ctrl + Shift + 4")

        with patch.object(platform.sys, "platform", "linux"):
            self.assertEqual(platform.get_os(), "linux")
            self.assertEqual(platform.get_ui_font(), "DejaVu Sans")
            self.assertIn("Print Screen", platform.get_screenshot_hint())

    def test_run_cli_command_uses_shell_false(self):
        with (
            patch.object(platform, "get_os", return_value="linux"),
            patch.object(platform.shutil, "which", return_value="/usr/bin/codex"),
            patch.object(platform.subprocess, "run") as mock_run,
        ):
            platform.run_cli_command(["codex", "mcp", "add", "iwant-mcp"])
            mock_run.assert_called_once_with(
                ["/usr/bin/codex", "mcp", "add", "iwant-mcp"],
                capture_output=True,
                text=True,
                shell=False,
            )

        with (
            patch.object(platform, "get_os", return_value="windows"),
            patch.object(platform.shutil, "which", return_value="C:\\bin\\codex.CMD"),
            patch.object(platform.subprocess, "run") as mock_run,
        ):
            platform.run_cli_command(["codex", "mcp", "add"])
            mock_run.assert_called_once_with(
                ["cmd", "/c", "C:\\bin\\codex.CMD", "mcp", "add"],
                capture_output=True,
                text=True,
                shell=False,
            )

    def test_linux_wayland_clipboard_image_grab(self):
        png_bytes = _make_png_bytes()

        def fake_run(cmd, **kwargs):
            if cmd == ["wl-paste", "--list-types"]:
                return subprocess.CompletedProcess(cmd, 0, stdout="text/plain\nimage/png\n", stderr="")
            if cmd == ["wl-paste", "--no-newline", "--type", "image/png"]:
                return subprocess.CompletedProcess(cmd, 0, stdout=png_bytes, stderr=b"")
            raise AssertionError(f"Unexpected cmd: {cmd}")

        with (
            patch.object(platform, "get_os", return_value="linux"),
            patch.object(platform, "is_wayland", return_value=True),
            patch.object(platform.shutil, "which", side_effect=lambda x: "/usr/bin/wl-paste" if x == "wl-paste" else None),
            patch.object(platform.subprocess, "run", side_effect=fake_run),
        ):
            img = platform.grab_clipboard_image()
            self.assertIsNotNone(img)
            self.assertEqual(img.size, (4, 4))

    def test_linux_x11_clipboard_image_grab(self):
        png_bytes = _make_png_bytes()

        def fake_run(cmd, **kwargs):
            if cmd == ["xclip", "-selection", "clipboard", "-t", "TARGETS", "-o"]:
                return subprocess.CompletedProcess(cmd, 0, stdout="TARGETS\nimage/png\n", stderr="")
            if cmd == ["xclip", "-selection", "clipboard", "-t", "image/png", "-o"]:
                return subprocess.CompletedProcess(cmd, 0, stdout=png_bytes, stderr=b"")
            raise AssertionError(f"Unexpected cmd: {cmd}")

        with (
            patch.object(platform, "get_os", return_value="linux"),
            patch.object(platform, "is_wayland", return_value=False),
            patch.object(platform.shutil, "which", side_effect=lambda x: "/usr/bin/xclip" if x == "xclip" else None),
            patch.object(platform.subprocess, "run", side_effect=fake_run),
        ):
            img = platform.grab_clipboard_image()
            self.assertIsNotNone(img)
            self.assertEqual(img.size, (4, 4))

    def test_setup_autostart_macos_and_linux(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_home = Path(tmp)
            with (
                patch.object(platform.Path, "home", return_value=tmp_home),
                patch.object(platform, "DATA_DIR", tmp_home / ".iwant-mcp"),
                patch.object(platform, "LOG_FILE", tmp_home / ".iwant-mcp" / "watcher.log"),
                patch.object(platform, "get_os", return_value="macos"),
                patch.object(platform.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)),
            ):
                ok, msg = platform.setup_autostart()
                self.assertTrue(ok)
                plist = tmp_home / "Library" / "LaunchAgents" / "com.iwant-mcp.watcher.plist"
                self.assertTrue(plist.exists())
                self.assertIn("com.iwant-mcp.watcher", plist.read_text(encoding="utf-8"))

            with (
                patch.object(platform.Path, "home", return_value=tmp_home),
                patch.dict(platform.os.environ, {"XDG_CONFIG_HOME": str(tmp_home / ".config")}),
                patch.object(platform, "DATA_DIR", tmp_home / ".iwant-mcp"),
                patch.object(platform, "LOG_FILE", tmp_home / ".iwant-mcp" / "watcher.log"),
                patch.object(platform, "get_os", return_value="linux"),
                patch.object(platform, "_start_detached_watcher") as mock_start,
            ):
                ok, msg = platform.setup_autostart()
                self.assertTrue(ok)
                mock_start.assert_called_once()
                desktop = tmp_home / ".config" / "autostart" / "iwant-mcp-watcher.desktop"
                self.assertTrue(desktop.exists())
                self.assertIn("iwant_mcp.watcher", desktop.read_text(encoding="utf-8"))

    def test_trigger_cli_agent_macos_and_linux(self):
        with (
            patch.object(launcher, "get_os", return_value="macos"),
            patch.object(launcher.subprocess, "Popen") as mock_popen,
        ):
            self.assertTrue(launcher._trigger_cli_agent("codex", 'hello "world"'))
            args = mock_popen.call_args[0][0]
            self.assertEqual(args[0], "osascript")
            self.assertIn("Terminal", args[2])

        with (
            patch.object(launcher, "get_os", return_value="linux"),
            patch.object(launcher.shutil, "which", side_effect=lambda x: "/usr/bin/gnome-terminal" if x == "gnome-terminal" else None),
            patch.object(launcher.subprocess, "Popen") as mock_popen,
        ):
            self.assertTrue(launcher._trigger_cli_agent("claude", "set up tool"))
            args = mock_popen.call_args[0][0]
            self.assertEqual(args[0], "gnome-terminal")

    def test_trigger_antigravity_windows_uses_fast_hwnd_path(self):
        sent_combos = []
        with (
            patch.object(launcher, "_find_antigravity_hwnd_windows", return_value=12345),
            patch.object(launcher, "_launch_antigravity") as mock_launch,
            patch.object(launcher, "_activate_hwnd_windows") as mock_activate,
            patch.object(launcher, "_send_windows_key_combo", side_effect=lambda *args: sent_combos.append(args)),
            patch.object(launcher.time, "sleep"),
        ):
            ok = launcher._trigger_antigravity_windows(wait_timeout=5)
            self.assertTrue(ok)
            mock_launch.assert_not_called()
            mock_activate.assert_called_once_with(12345)
            self.assertEqual(
                sent_combos,
                [
                    (launcher._VK_CONTROL, launcher._VK_L),
                    (launcher._VK_CONTROL, launcher._VK_V),
                    (launcher._VK_RETURN,),
                ],
            )

    def test_cli_status_runs_cleanly(self):
        with (
            patch.object(cli, "get_os", return_value="linux"),
            patch.object(cli, "get_selected_agent", return_value=("antigravity", "Google Antigravity")),
            patch.object(cli, "get_watcher_pid", return_value=None),
            patch.object(cli, "check_platform_dependencies", return_value=[]),
        ):
            cli.status_command()


if __name__ == "__main__":
    unittest.main()
