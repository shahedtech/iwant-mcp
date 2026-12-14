"""Cross-platform OS helpers for iwant-mcp (Windows, macOS, Linux)."""

from __future__ import annotations

import io
import os
import shlex
import shutil
import signal
import subprocess
import sys
from pathlib import Path
from typing import Literal

from PIL import Image, ImageGrab

OSType = Literal["windows", "macos", "linux"]

DATA_DIR = Path.home() / ".iwant-mcp"
PID_FILE = DATA_DIR / "watcher.pid"
LOG_FILE = DATA_DIR / "watcher.log"


def get_os() -> OSType:
    if sys.platform == "win32":
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def is_wayland() -> bool:
    if get_os() != "linux":
        return False
    session_type = os.environ.get("XDG_SESSION_TYPE", "").lower()
    return session_type == "wayland" or bool(os.environ.get("WAYLAND_DISPLAY"))


def get_ui_font() -> str:
    os_type = get_os()
    if os_type == "windows":
        return "Segoe UI"
    if os_type == "macos":
        return "Helvetica Neue"
    return "DejaVu Sans"


def get_screenshot_hint() -> str:
    os_type = get_os()
    if os_type == "windows":
        return "Win + Shift + S"
    if os_type == "macos":
        return "Cmd + Ctrl + Shift + 4"
    return "Print Screen (copy to clipboard)"


def run_cli_command(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    """Runs a CLI command safely across Windows, macOS, and Linux without shell=True bugs."""
    exe = shutil.which(cmd[0]) or cmd[0]
    if get_os() == "windows" and exe.lower().endswith((".cmd", ".bat")):
        full_cmd = ["cmd", "/c", exe, *cmd[1:]]
    else:
        full_cmd = [exe, *cmd[1:]]
    return subprocess.run(full_cmd, capture_output=True, text=True, shell=False)


def _grab_linux_clipboard_image() -> Image.Image | None:
    """Reads an image from the Linux clipboard using wl-paste (Wayland) or xclip (X11)."""
    preferred_mimes = ("image/png", "image/jpeg", "image/bmp", "image/webp")

    if is_wayland() and shutil.which("wl-paste"):
        try:
            types_res = subprocess.run(
                ["wl-paste", "--list-types"],
                capture_output=True,
                text=True,
                timeout=2,
            )
            if types_res.returncode == 0:
                available = set(types_res.stdout.splitlines())
                for mime in preferred_mimes:
                    if mime in available:
                        img_res = subprocess.run(
                            ["wl-paste", "--no-newline", "--type", mime],
                            capture_output=True,
                            timeout=3,
                        )
                        if img_res.returncode == 0 and img_res.stdout:
                            img = Image.open(io.BytesIO(img_res.stdout))
                            img.load()
                            return img
        except Exception:
            pass

    if shutil.which("xclip"):
        try:
            targets_res = subprocess.run(
                ["xclip", "-selection", "clipboard", "-t", "TARGETS", "-o"],
                capture_output=True,
                text=True,
                timeout=2,
            )
            if targets_res.returncode == 0:
                available = set(targets_res.stdout.splitlines())
                for mime in preferred_mimes:
                    if mime in available:
                        img_res = subprocess.run(
                            ["xclip", "-selection", "clipboard", "-t", mime, "-o"],
                            capture_output=True,
                            timeout=3,
                        )
                        if img_res.returncode == 0 and img_res.stdout:
                            img = Image.open(io.BytesIO(img_res.stdout))
                            img.load()
                            return img
        except Exception:
            pass

    return None


def grab_clipboard_image() -> Image.Image | None:
    """Cross-platform clipboard image grabber."""
    os_type = get_os()
    if os_type == "linux":
        img = _grab_linux_clipboard_image()
        if img is not None:
            return img

    try:
        grabbed = ImageGrab.grabclipboard()
        if isinstance(grabbed, Image.Image):
            return grabbed
    except NotImplementedError:
        return None
    except Exception:
        return None
    return None


def copy_text_to_clipboard(text: str, tk_root=None) -> bool:
    """Copies text to the system clipboard reliably across Windows, macOS, and Linux."""
    os_type = get_os()
    copied = False

    if os_type == "macos" and shutil.which("pbcopy"):
        try:
            subprocess.run(["pbcopy"], input=text.encode("utf-8"), check=True, timeout=2)
            copied = True
        except Exception:
            pass
    elif os_type == "linux":
        if is_wayland() and shutil.which("wl-copy"):
            try:
                subprocess.run(["wl-copy"], input=text.encode("utf-8"), check=True, timeout=2)
                copied = True
            except Exception:
                pass
        elif shutil.which("xclip"):
            try:
                subprocess.run(
                    ["xclip", "-selection", "clipboard"],
                    input=text.encode("utf-8"),
                    check=True,
                    timeout=2,
                )
                copied = True
            except Exception:
                pass
        elif shutil.which("xsel"):
            try:
                subprocess.run(
                    ["xsel", "--clipboard", "--input"],
                    input=text.encode("utf-8"),
                    check=True,
                    timeout=2,
                )
                copied = True
            except Exception:
                pass

    if tk_root is not None:
        try:
            tk_root.clipboard_clear()
            tk_root.clipboard_append(text)
            tk_root.update()
            copied = True
        except Exception:
            pass

    return copied


def write_pid_file() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PID_FILE.write_text(str(os.getpid()), encoding="utf-8")


def remove_pid_file() -> None:
    try:
        if PID_FILE.exists():
            PID_FILE.unlink()
    except OSError:
        pass


def get_watcher_pid() -> int | None:
    if not PID_FILE.exists():
        return None
    try:
        pid = int(PID_FILE.read_text(encoding="utf-8").strip())
    except (ValueError, OSError):
        return None

    if is_process_running(pid):
        return pid
    remove_pid_file()
    return None


def is_process_running(pid: int) -> bool:
    if pid <= 0:
        return False
    if get_os() == "windows":
        try:
            res = subprocess.run(
                ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                capture_output=True,
                text=True,
                timeout=3,
            )
            return str(pid) in res.stdout
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def stop_watcher_process() -> tuple[bool, str]:
    pid = get_watcher_pid()
    if pid is None:
        return False, "Watcher is not running."

    try:
        if get_os() == "windows":
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/F"],
                capture_output=True,
                text=True,
                check=True,
            )
        else:
            os.kill(pid, signal.SIGTERM)
        remove_pid_file()
        return True, f"Stopped watcher (PID {pid})."
    except Exception as exc:
        return False, f"Failed to stop watcher (PID {pid}): {exc}"


def _start_detached_watcher() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    log_handle = open(LOG_FILE, "a", encoding="utf-8")
    subprocess.Popen(
        [sys.executable, "-m", "iwant_mcp.watcher"],
        stdin=subprocess.DEVNULL,
        stdout=log_handle,
        stderr=log_handle,
        start_new_session=True,
    )


def setup_autostart() -> tuple[bool, str]:
    """Configures OS-native login auto-startup and starts the background watcher."""
    os_type = get_os()

    if os_type == "windows":
        startup_dir = (
            Path(os.getenv("APPDATA", ""))
            / "Microsoft"
            / "Windows"
            / "Start Menu"
            / "Programs"
            / "Startup"
        )
        startup_dir.mkdir(parents=True, exist_ok=True)
        vbs_path = startup_dir / "iwant_mcp_watcher.vbs"

        pythonw = Path(sys.executable).with_name("pythonw.exe")
        exe = str(pythonw) if pythonw.exists() else sys.executable
        vbs_content = (
            'Set WshShell = CreateObject("WScript.Shell")\n'
            f'WshShell.Run """{exe}"" -m iwant_mcp.watcher", 0, False\n'
        )
        vbs_path.write_text(vbs_content, encoding="utf-8")
        subprocess.Popen(["wscript", str(vbs_path)])
        return True, f"Windows auto-startup enabled: {vbs_path}"

    if os_type == "macos":
        agents_dir = Path.home() / "Library" / "LaunchAgents"
        agents_dir.mkdir(parents=True, exist_ok=True)
        plist_path = agents_dir / "com.iwant-mcp.watcher.plist"
        DATA_DIR.mkdir(parents=True, exist_ok=True)

        plist_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.iwant-mcp.watcher</string>
    <key>ProgramArguments</key>
    <array>
        <string>{sys.executable}</string>
        <string>-m</string>
        <string>iwant_mcp.watcher</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>StandardOutPath</key>
    <string>{LOG_FILE}</string>
    <key>StandardErrorPath</key>
    <string>{LOG_FILE}</string>
</dict>
</plist>
"""
        plist_path.write_text(plist_content, encoding="utf-8")
        subprocess.run(["launchctl", "unload", str(plist_path)], capture_output=True)
        res = subprocess.run(["launchctl", "load", "-w", str(plist_path)], capture_output=True, text=True)
        if res.returncode != 0:
            _start_detached_watcher()
        return True, f"macOS LaunchAgent enabled: {plist_path}"

    # Linux: XDG Autostart (.desktop) + immediate detached background launch
    autostart_dir = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "autostart"
    autostart_dir.mkdir(parents=True, exist_ok=True)
    desktop_path = autostart_dir / "iwant-mcp-watcher.desktop"
    exec_cmd = f"{shlex.quote(sys.executable)} -m iwant_mcp.watcher"
    desktop_content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=iwant MCP Watcher\n"
        "Comment=Clipboard screenshot watcher for iwant-mcp\n"
        f"Exec={exec_cmd}\n"
        "Terminal=false\n"
        "X-GNOME-Autostart-enabled=true\n"
    )
    desktop_path.write_text(desktop_content, encoding="utf-8")
    _start_detached_watcher()
    return True, f"Linux XDG auto-startup enabled: {desktop_path}"


def check_platform_dependencies() -> list[str]:
    """Returns warnings for any missing OS-level tools needed for full functionality."""
    warnings: list[str] = []
    os_type = get_os()

    if os_type == "linux":
        if is_wayland():
            if not shutil.which("wl-paste") or not shutil.which("wl-copy"):
                warnings.append(
                    "Install `wl-clipboard` (wl-paste/wl-copy) for Wayland clipboard support."
                )
        else:
            if not shutil.which("xclip"):
                warnings.append("Install `xclip` for X11 clipboard image support (e.g. sudo apt install xclip).")
        if not shutil.which("xdotool") and not shutil.which("wmctrl"):
            warnings.append(
                "Install `xdotool` (or `wmctrl`) for automatic Antigravity window focusing on Linux."
            )

    return warnings
