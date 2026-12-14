import argparse
import json
import sys
from pathlib import Path

from iwant_mcp.launcher import get_selected_agent
from iwant_mcp.platform import (
    check_platform_dependencies,
    get_os,
    get_screenshot_hint,
    get_watcher_pid,
    run_cli_command,
    setup_autostart,
    stop_watcher_process,
)
from iwant_mcp.server import run_server
from iwant_mcp.tracker import get_installed_history, undo_item
from iwant_mcp.watcher import run_watcher

DATA_DIR = Path.home() / ".iwant-mcp"
CONFIG_FILE = DATA_DIR / "config.json"

AGENTS = {
    "1": ("antigravity", "Google Antigravity"),
    "2": ("codex", "OpenAI Codex CLI"),
    "3": ("claude_code", "Claude Code"),
}


def _save_agent_config(agent_key: str, agent_label: str):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(
        json.dumps({"agent": agent_key, "agent_label": agent_label}, indent=2),
        encoding="utf-8",
    )


def _configure_antigravity():
    cfg_path = Path.home() / ".gemini" / "config" / "mcp_config.json"
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    data = {"mcpServers": {}}
    if cfg_path.exists():
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception:
            data = {"mcpServers": {}}

    data.setdefault("mcpServers", {})["iwant-mcp"] = {
        "command": sys.executable,
        "args": ["-m", "iwant_mcp.server"],
    }
    cfg_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"[OK] Google Antigravity MCP configured: {cfg_path}")


def _configure_codex():
    # Try official CLI registration first
    cmd = ["codex", "mcp", "add", "iwant-mcp", "--", sys.executable, "-m", "iwant_mcp.server"]
    try:
        res = run_cli_command(cmd)
        if res.returncode == 0:
            print("[OK] Codex MCP registered via `codex mcp add`.")
            return
    except OSError:
        pass

    # Fallback: write directly to ~/.codex/config.toml
    cfg_path = Path.home() / ".codex" / "config.toml"
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    exe_escaped = sys.executable.replace("\\", "\\\\")
    toml_block = (
        '\n[mcp_servers.iwant-mcp]\n'
        f'command = "{exe_escaped}"\n'
        'args = ["-m", "iwant_mcp.server"]\n'
    )
    existing = cfg_path.read_text(encoding="utf-8") if cfg_path.exists() else ""
    if "[mcp_servers.iwant-mcp]" not in existing:
        cfg_path.write_text(existing + toml_block, encoding="utf-8")
    print(f"[OK] Codex MCP configured: {cfg_path}")


def _configure_claude_code():
    # Try official CLI registration first
    cmd = ["claude", "mcp", "add", "iwant-mcp", "-s", "user", "--", sys.executable, "-m", "iwant_mcp.server"]
    try:
        res = run_cli_command(cmd)
        if res.returncode == 0:
            print("[OK] Claude Code MCP registered via `claude mcp add`.")
            return
    except OSError:
        pass

    # Fallback: write directly to ~/.claude.json
    cfg_path = Path.home() / ".claude.json"
    data = {}
    if cfg_path.exists():
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception:
            data = {}

    data.setdefault("mcpServers", {})["iwant-mcp"] = {
        "command": sys.executable,
        "args": ["-m", "iwant_mcp.server"],
    }
    cfg_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"[OK] Claude Code MCP configured: {cfg_path}")


def init_command():
    print("\n=== iwant MCP Setup ===\n")
    print("Which AI agent do you want to use with iwant MCP?")
    print("  1. Google Antigravity")
    print("  2. Codex (OpenAI Codex CLI)")
    print("  3. Claude Code")

    choice = ""
    while choice not in AGENTS:
        choice = input("\nSelect an option (1/2/3): ").strip()

    agent_key, agent_label = AGENTS[choice]
    _save_agent_config(agent_key, agent_label)
    print(f"\nConfiguring iwant MCP for {agent_label}...")

    if agent_key == "antigravity":
        _configure_antigravity()
    elif agent_key == "codex":
        _configure_codex()
    elif agent_key == "claude_code":
        _configure_claude_code()

    ok, msg = setup_autostart()
    prefix = "[OK]" if ok else "[!]"
    print(f"{prefix} {msg}")
    if ok:
        print("[OK] Background watcher is now running.")

    for warning in check_platform_dependencies():
        print(f"[!] {warning}")

    hint = get_screenshot_hint()
    print(f"\nSetup complete for {agent_label}! Press {hint} anywhere to test.\n")


def stop_command():
    ok, msg = stop_watcher_process()
    prefix = "[OK]" if ok else "[!]"
    print(f"{prefix} {msg}")


def status_command():
    os_type = get_os()
    _, agent_label = get_selected_agent()
    pid = get_watcher_pid()

    print(f"OS: {os_type}")
    print(f"Agent: {agent_label}")
    if pid is not None:
        print(f"Watcher: running (PID {pid})")
    else:
        print("Watcher: stopped")

    for warning in check_platform_dependencies():
        print(f"[!] {warning}")


def history_command(search: str = ""):
    items = get_installed_history(search=search)
    if not items:
        print("No tools installed via iwant-mcp yet.")
        return

    print("\n=== Installed via iwant-mcp ===\n")
    for item in items:
        print(f"- {item.get('name') or item['id']}  [{item['id']}]")
        if item.get("summary"):
            print(f"  Summary: {item['summary']}")
        if item.get("packages"):
            print(f"  Packages: {item['packages']}")
        if item.get("mcp_entries"):
            print(f"  MCP entries: {item['mcp_entries']}")
        if item.get("created_paths"):
            print(f"  Created paths: {item['created_paths']}")
    print()


def undo_command(snap_id: str = ""):
    ok, report = undo_item(snap_id=snap_id)
    prefix = "[OK]" if ok else "[!]"
    print(f"{prefix} {report.get('message', '')}")
    for action in report.get("actions", []):
        print(f"  - {action}")


def main():
    parser = argparse.ArgumentParser(prog="iwant", description="iwant MCP - Screenshot anything to auto-setup.")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("init", help="Select agent, configure MCP, and enable auto-startup.")
    sub.add_parser("start", help="Run the screenshot watcher in the foreground.")
    sub.add_parser("stop", help="Stop the background screenshot watcher.")
    sub.add_parser("status", help="Show watcher status, configured agent, and OS dependencies.")
    hist_p = sub.add_parser("history", help="Show everything installed via iwant-mcp.")
    hist_p.add_argument("search", nargs="?", default="", help="Optional search filter.")
    undo_p = sub.add_parser("undo", help="1-Click Undo: roll back the last (or specified) iwant setup.")
    undo_p.add_argument("snap_id", nargs="?", default="", help="Optional snap_id to undo.")
    sub.add_parser("mcp", help="Run the MCP stdio server.")

    args = parser.parse_args()
    if args.command == "init":
        init_command()
    elif args.command == "start":
        run_watcher()
    elif args.command == "stop":
        stop_command()
    elif args.command == "status":
        status_command()
    elif args.command == "history":
        history_command(args.search)
    elif args.command == "undo":
        undo_command(args.snap_id)
    elif args.command == "mcp":
        run_server()
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
