import ctypes
import ctypes.wintypes
import json
import os
import shlex
import shutil
import subprocess
import time
from pathlib import Path

from iwant_mcp.platform import get_os

CONFIG_FILE = Path.home() / ".iwant-mcp" / "config.json"


def get_selected_agent() -> tuple[str, str]:
    if CONFIG_FILE.exists():
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            return data.get("agent", "antigravity"), data.get("agent_label", "Google Antigravity")
        except Exception:
            pass
    return "antigravity", "Google Antigravity"


def _launch_antigravity() -> bool:
    """Finds and launches Google Antigravity across Windows, macOS, and Linux."""
    exe_in_path = shutil.which("antigravity")
    if exe_in_path:
        subprocess.Popen([exe_in_path], start_new_session=(get_os() != "windows"))
        return True

    os_type = get_os()

    if os_type == "windows":
        local_app = Path(os.getenv("LOCALAPPDATA", ""))
        program_files = Path(os.getenv("ProgramFiles", ""))
        candidates = [
            local_app / "Programs" / "Antigravity" / "Antigravity.exe",
            local_app / "Programs" / "Google Antigravity" / "Antigravity.exe",
            program_files / "Antigravity" / "Antigravity.exe",
            program_files / "Google Antigravity" / "Antigravity.exe",
        ]
        for path in candidates:
            if path.exists():
                subprocess.Popen([str(path)])
                return True

        start_menus = [
            Path(os.getenv("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
            Path(os.getenv("ProgramData", "C:\\ProgramData")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
        ]
        for menu in start_menus:
            if menu.exists():
                for lnk in menu.rglob("*Antigravity*.lnk"):
                    os.startfile(str(lnk))
                    return True
        return False

    if os_type == "macos":
        app_candidates = [
            Path("/Applications/Antigravity.app"),
            Path("/Applications/Google Antigravity.app"),
            Path.home() / "Applications" / "Antigravity.app",
            Path.home() / "Applications" / "Google Antigravity.app",
        ]
        for app_path in app_candidates:
            if app_path.exists():
                subprocess.Popen(["open", str(app_path)])
                return True
        res = subprocess.run(["open", "-a", "Antigravity"], capture_output=True)
        return res.returncode == 0

    # Linux
    linux_candidates = [
        Path("/usr/bin/antigravity"),
        Path("/usr/local/bin/antigravity"),
        Path.home() / ".local" / "bin" / "antigravity",
        Path("/opt/Antigravity/antigravity"),
        Path("/opt/google/antigravity/antigravity"),
    ]
    for path in linux_candidates:
        if path.exists():
            subprocess.Popen([str(path)], start_new_session=True)
            return True

    desktop_dirs = [
        Path.home() / ".local" / "share" / "applications",
        Path("/usr/local/share/applications"),
        Path("/usr/share/applications"),
    ]
    if shutil.which("gtk-launch"):
        for d_dir in desktop_dirs:
            if d_dir.exists():
                for desktop_file in d_dir.glob("*antigravity*.desktop"):
                    subprocess.Popen(["gtk-launch", desktop_file.stem], start_new_session=True)
                    return True

    return False


_VK_CONTROL = 0x11
_VK_RETURN = 0x0D
_VK_L = 0x4C
_VK_V = 0x56
_INPUT_KEYBOARD = 1
_KEYEVENTF_KEYUP = 0x0002
_SW_RESTORE = 9
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def _find_antigravity_hwnd_windows() -> int | None:
    """Finds the visible Antigravity main window handle by process name (or title fallback)."""
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    enum_proc_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
    process_match: int | None = None
    title_match: int | None = None

    def _callback(hwnd, _lparam):
        nonlocal process_match, title_match
        if not user32.IsWindowVisible(hwnd):
            return True

        title_len = user32.GetWindowTextLengthW(hwnd)
        if title_len <= 0:
            return True

        pid = ctypes.wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value:
            hproc = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
            if hproc:
                try:
                    buf_len = ctypes.wintypes.DWORD(260)
                    exe_buf = ctypes.create_unicode_buffer(260)
                    if kernel32.QueryFullProcessImageNameW(hproc, 0, exe_buf, ctypes.byref(buf_len)):
                        exe_stem = Path(exe_buf.value).stem.lower()
                        if exe_stem == "antigravity":
                            process_match = int(hwnd)
                            return False
                finally:
                    kernel32.CloseHandle(hproc)

        if title_match is None:
            title_buf = ctypes.create_unicode_buffer(title_len + 1)
            user32.GetWindowTextW(hwnd, title_buf, title_len + 1)
            if "antigravity" in title_buf.value.lower():
                title_match = int(hwnd)

        return True

    user32.EnumWindows(enum_proc_type(_callback), 0)
    return process_match if process_match is not None else title_match


def _activate_hwnd_windows(hwnd: int) -> None:
    """Restores and brings a Windows window to the foreground reliably."""
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, _SW_RESTORE)

    fg_hwnd = user32.GetForegroundWindow()
    if fg_hwnd != hwnd:
        fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None) if fg_hwnd else 0
        cur_tid = kernel32.GetCurrentThreadId()
        attached = False
        if fg_tid and fg_tid != cur_tid:
            attached = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
        try:
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
        finally:
            if attached:
                user32.AttachThreadInput(cur_tid, fg_tid, False)


def _send_windows_key_combo(*vk_codes: int) -> None:
    """Sends a key combination atomically via Win32 SendInput."""
    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", ctypes.wintypes.LONG),
            ("dy", ctypes.wintypes.LONG),
            ("mouseData", ctypes.wintypes.DWORD),
            ("dwFlags", ctypes.wintypes.DWORD),
            ("time", ctypes.wintypes.DWORD),
            ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
        ]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", ctypes.wintypes.WORD),
            ("wScan", ctypes.wintypes.WORD),
            ("dwFlags", ctypes.wintypes.DWORD),
            ("time", ctypes.wintypes.DWORD),
            ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
        ]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", ctypes.wintypes.DWORD),
            ("wParamL", ctypes.wintypes.WORD),
            ("wParamH", ctypes.wintypes.WORD),
        ]

    class _INPUT_UNION(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", ctypes.wintypes.DWORD), ("union", _INPUT_UNION)]

    events = []
    for vk in vk_codes:
        events.append(INPUT(type=_INPUT_KEYBOARD, union=_INPUT_UNION(ki=KEYBDINPUT(wVk=vk, dwFlags=0))))
    for vk in reversed(vk_codes):
        events.append(
            INPUT(type=_INPUT_KEYBOARD, union=_INPUT_UNION(ki=KEYBDINPUT(wVk=vk, dwFlags=_KEYEVENTF_KEYUP)))
        )

    arr = (INPUT * len(events))(*events)
    ctypes.windll.user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))


def _trigger_antigravity_windows(wait_timeout: int) -> bool:
    hwnd = _find_antigravity_hwnd_windows()
    if not hwnd:
        if not _launch_antigravity():
            return False

        start = time.time()
        while time.time() - start < wait_timeout:
            time.sleep(0.25)
            hwnd = _find_antigravity_hwnd_windows()
            if hwnd:
                time.sleep(1.5)
                break

    if not hwnd:
        return False

    try:
        _activate_hwnd_windows(hwnd)
        time.sleep(0.10)

        _send_windows_key_combo(_VK_CONTROL, _VK_L)
        time.sleep(0.15)
        _send_windows_key_combo(_VK_CONTROL, _VK_V)
        time.sleep(0.08)
        _send_windows_key_combo(_VK_RETURN)
        return True
    except Exception:
        return False


def _is_macos_antigravity_running() -> bool:
    script = (
        'tell application "System Events" to '
        'count (every process whose name contains "Antigravity")'
    )
    res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    if res.returncode == 0:
        try:
            return int(res.stdout.strip()) > 0
        except ValueError:
            pass
    pgrep = subprocess.run(["pgrep", "-if", "Antigravity"], capture_output=True)
    return pgrep.returncode == 0


def _trigger_antigravity_macos(wait_timeout: int) -> bool:
    if not _is_macos_antigravity_running():
        if not _launch_antigravity():
            return False
        start = time.time()
        while time.time() - start < wait_timeout:
            time.sleep(0.3)
            if _is_macos_antigravity_running():
                time.sleep(2.0)
                break

    if not _is_macos_antigravity_running():
        return False

    activate_script = """
    tell application "System Events"
        set targetProcs to every process whose name contains "Antigravity"
        if (count of targetProcs) > 0 then
            set frontmost of item 1 of targetProcs to true
        end if
    end tell
    """
    subprocess.run(["osascript", "-e", activate_script], capture_output=True)
    time.sleep(0.2)

    paste_script = """
    tell application "System Events"
        keystroke "l" using command down
        delay 0.2
        keystroke "v" using command down
        delay 0.1
        key code 36
    end tell
    """
    res = subprocess.run(["osascript", "-e", paste_script], capture_output=True)
    return res.returncode == 0


def _find_linux_antigravity_window() -> str | None:
    if shutil.which("xdotool"):
        res = subprocess.run(
            ["xdotool", "search", "--name", "Antigravity"],
            capture_output=True,
            text=True,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip().splitlines()[0]
    if shutil.which("wmctrl"):
        res = subprocess.run(["wmctrl", "-l"], capture_output=True, text=True)
        if res.returncode == 0:
            for line in res.stdout.splitlines():
                if "antigravity" in line.lower():
                    return line.split()[0]
    return None


def _trigger_antigravity_linux(wait_timeout: int) -> bool:
    win_id = _find_linux_antigravity_window()
    if not win_id:
        if not _launch_antigravity():
            return False
        start = time.time()
        while time.time() - start < wait_timeout:
            time.sleep(0.3)
            win_id = _find_linux_antigravity_window()
            if win_id:
                time.sleep(2.0)
                break

    if not win_id:
        return False

    try:
        if shutil.which("xdotool"):
            subprocess.run(["xdotool", "windowactivate", "--sync", win_id], capture_output=True)
            time.sleep(0.2)
            subprocess.run(["xdotool", "key", "--clearmodifiers", "ctrl+l"], capture_output=True)
            time.sleep(0.2)
            subprocess.run(["xdotool", "key", "--clearmodifiers", "ctrl+v"], capture_output=True)
            time.sleep(0.1)
            subprocess.run(["xdotool", "key", "--clearmodifiers", "Return"], capture_output=True)
            return True

        if shutil.which("wmctrl"):
            subprocess.run(["wmctrl", "-i", "-a", win_id], capture_output=True)
            time.sleep(0.2)

        import pyautogui

        pyautogui.hotkey("ctrl", "l")
        time.sleep(0.2)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.1)
        pyautogui.press("enter")
        return True
    except Exception:
        return False


def _trigger_antigravity(wait_timeout: int = 30) -> bool:
    os_type = get_os()
    if os_type == "windows":
        return _trigger_antigravity_windows(wait_timeout)
    if os_type == "macos":
        return _trigger_antigravity_macos(wait_timeout)
    return _trigger_antigravity_linux(wait_timeout)


def _trigger_cli_agent(cli_cmd: str, prompt: str) -> bool:
    """Opens a new terminal window running Codex or Claude Code with the prompt."""
    os_type = get_os()

    if os_type == "windows":
        safe_prompt = prompt.replace('"', '`"')
        ps_command = f'{cli_cmd} "{safe_prompt}"'
        try:
            subprocess.Popen(
                ["powershell", "-NoExit", "-Command", ps_command],
                creationflags=subprocess.CREATE_NEW_CONSOLE,
            )
            return True
        except Exception:
            return False

    shell_line = f"{shlex.quote(cli_cmd)} {shlex.quote(prompt)}"

    if os_type == "macos":
        escaped = shell_line.replace("\\", "\\\\").replace('"', '\\"')
        script = (
            'tell application "Terminal"\n'
            f'    do script "{escaped}"\n'
            "    activate\n"
            "end tell"
        )
        try:
            subprocess.Popen(["osascript", "-e", script])
            return True
        except Exception:
            return False

    # Linux: try common terminal emulators
    keep_open_cmd = f"{shell_line}; exec bash"
    terminal_candidates: list[list[str]] = [
        ["gnome-terminal", "--", "bash", "-c", keep_open_cmd],
        ["konsole", "-e", "bash", "-c", keep_open_cmd],
        ["xfce4-terminal", "-e", f"bash -c {shlex.quote(keep_open_cmd)}"],
        ["alacritty", "-e", "bash", "-c", keep_open_cmd],
        ["kitty", "bash", "-c", keep_open_cmd],
        ["wezterm", "start", "--", "bash", "-c", keep_open_cmd],
        ["foot", "bash", "-c", keep_open_cmd],
        ["tilix", "-e", f"bash -c {shlex.quote(keep_open_cmd)}"],
        ["x-terminal-emulator", "-e", f"bash -c {shlex.quote(keep_open_cmd)}"],
        ["xterm", "-e", "bash", "-c", keep_open_cmd],
    ]
    for term_cmd in terminal_candidates:
        if shutil.which(term_cmd[0]):
            try:
                subprocess.Popen(term_cmd, start_new_session=True)
                return True
            except Exception:
                continue
    return False


def wake_and_trigger(prompt: str) -> bool:
    agent_key, _ = get_selected_agent()
    if agent_key == "codex":
        return _trigger_cli_agent("codex", prompt)
    elif agent_key == "claude_code":
        return _trigger_cli_agent("claude", prompt)
    else:
        return _trigger_antigravity()
