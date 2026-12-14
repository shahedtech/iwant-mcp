"""Shared queue, installed-check, history, and 1-click rollback logic for iwant-mcp."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from iwant_mcp.platform import get_os, run_cli_command

DATA_DIR = Path.home() / ".iwant-mcp"
QUEUE_FILE = DATA_DIR / "queue.json"


def load_queue() -> list[dict[str, Any]]:
    if not QUEUE_FILE.exists():
        return []
    try:
        data = json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_queue(items: list[dict[str, Any]]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    QUEUE_FILE.write_text(json.dumps(items, indent=2), encoding="utf-8")


def get_latest_done_item() -> dict[str, Any] | None:
    items = [i for i in load_queue() if i.get("status") == "done"]
    return items[-1] if items else None


def mark_item_done(
    snap_id: str,
    name: str,
    summary: str,
    packages: list[dict[str, str] | str] | None = None,
    mcp_entries: list[dict[str, str]] | None = None,
    created_paths: list[str] | None = None,
    undo_commands: list[str] | None = None,
) -> tuple[bool, str]:
    items = load_queue()
    found = False
    for item in items:
        if item.get("id") == snap_id:
            item["status"] = "done"
            item["name"] = name
            item["summary"] = summary
            item["installed_at"] = datetime.now().isoformat()
            item["packages"] = packages or []
            item["mcp_entries"] = mcp_entries or []
            item["created_paths"] = created_paths or []
            item["undo_commands"] = undo_commands or []
            found = True
            break

    if not found:
        return False, f"Snap ID '{snap_id}' not found in queue."

    save_queue(items)
    return True, f"Marked '{snap_id}' ({name}) as done."


def _get_mcp_config_paths() -> dict[str, Path]:
    return {
        "antigravity": Path.home() / ".gemini" / "config" / "mcp_config.json",
        "claude_code": Path.home() / ".claude.json",
        "codex": Path.home() / ".codex" / "config.toml",
    }


def _find_mcp_registrations(server_names: list[str]) -> list[dict[str, str]]:
    """Checks known agent MCP config files for existing server entries."""
    matches: list[dict[str, str]] = []
    targets = {s.lower() for s in server_names if s}
    if not targets:
        return matches

    for agent, cfg_path in _get_mcp_config_paths().items():
        if not cfg_path.exists():
            continue
        try:
            text = cfg_path.read_text(encoding="utf-8")
            if cfg_path.suffix == ".json":
                data = json.loads(text)
                servers = data.get("mcpServers", {})
                if isinstance(servers, dict):
                    for key in servers:
                        if key.lower() in targets or any(t in key.lower() for t in targets):
                            matches.append({
                                "agent": agent,
                                "server_name": key,
                                "config_path": str(cfg_path),
                            })
            elif cfg_path.suffix == ".toml":
                for match in re.finditer(r"\[mcp_servers\.([^\]]+)\]", text):
                    key = match.group(1).strip().strip('"').strip("'")
                    if key.lower() in targets or any(t in key.lower() for t in targets):
                        matches.append({
                            "agent": agent,
                            "server_name": key,
                            "config_path": str(cfg_path),
                        })
        except Exception:
            continue
    return matches


def _check_package_installed(pkg: str) -> list[str]:
    """Checks common cross-platform package managers for an installed package."""
    found_in: list[str] = []
    os_type = get_os()

    # Python (pip)
    try:
        res = subprocess.run(
            [sys.executable, "-m", "pip", "show", pkg],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode == 0:
            found_in.append("pip")
    except Exception:
        pass

    # Node global (npm)
    if shutil.which("npm"):
        try:
            res = run_cli_command(["npm", "list", "-g", pkg, "--depth=0"])
            if res.returncode == 0:
                found_in.append("npm")
        except Exception:
            pass

    # OS-specific package managers
    if os_type == "windows" and shutil.which("winget"):
        try:
            res = subprocess.run(
                ["winget", "list", "--exact", "--name", pkg],
                capture_output=True,
                text=True,
                timeout=8,
            )
            if res.returncode == 0 and pkg.lower() in res.stdout.lower():
                found_in.append("winget")
        except Exception:
            pass
    elif os_type in ("macos", "linux") and shutil.which("brew"):
        try:
            res = subprocess.run(
                ["brew", "list", pkg],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if res.returncode == 0:
                found_in.append("brew")
        except Exception:
            pass

    if os_type == "linux" and shutil.which("dpkg"):
        try:
            res = subprocess.run(
                ["dpkg", "-s", pkg],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if res.returncode == 0:
                found_in.append("apt/dpkg")
        except Exception:
            pass

    return found_in


def check_already_installed(
    query: str,
    commands: list[str] | None = None,
    packages: list[str] | None = None,
    mcp_names: list[str] | None = None,
) -> dict[str, Any]:
    """Checks whether a tool/package/MCP server is already installed on this PC."""
    q_lower = query.strip().lower()

    history_matches = []
    for item in load_queue():
        if item.get("status") != "done":
            continue
        name = str(item.get("name", ""))
        summary = str(item.get("summary", ""))
        if q_lower and (q_lower in name.lower() or q_lower in summary.lower()):
            history_matches.append({
                "id": item.get("id"),
                "name": name,
                "summary": summary,
                "installed_at": item.get("installed_at") or item.get("created_at"),
            })

    command_matches = {}
    for cmd in commands or ([query.strip()] if query.strip() and " " not in query.strip() else []):
        resolved = shutil.which(cmd)
        if resolved:
            command_matches[cmd] = resolved

    mcp_targets = list(mcp_names or [])
    if query.strip() and query.strip() not in mcp_targets:
        mcp_targets.append(query.strip())
    mcp_matches = _find_mcp_registrations(mcp_targets)

    package_matches = {}
    for pkg in packages or []:
        managers = _check_package_installed(pkg)
        if managers:
            package_matches[pkg] = managers

    already_installed = bool(history_matches or command_matches or mcp_matches or package_matches)
    return {
        "already_installed": already_installed,
        "query": query,
        "history_matches": history_matches,
        "commands_on_path": command_matches,
        "mcp_registrations": mcp_matches,
        "packages_installed": package_matches,
    }


def get_installed_history(search: str = "") -> list[dict[str, Any]]:
    """Returns all items installed via iwant (excluding undone unless searched)."""
    q = search.strip().lower()
    results = []
    for item in load_queue():
        if item.get("status") != "done":
            continue
        if q:
            haystack = f"{item.get('name', '')} {item.get('summary', '')}".lower()
            if q not in haystack:
                continue
        results.append({
            "id": item.get("id"),
            "name": item.get("name", ""),
            "summary": item.get("summary", ""),
            "installed_at": item.get("installed_at") or item.get("created_at"),
            "packages": item.get("packages", []),
            "mcp_entries": item.get("mcp_entries", []),
            "created_paths": item.get("created_paths", []),
        })
    return results


def _is_safe_to_delete(target: Path) -> bool:
    """Prevents accidental deletion of root, home, or core OS directories."""
    try:
        resolved = target.resolve()
    except OSError:
        return False

    home = Path.home().resolve()
    forbidden = {
        Path("/").resolve(),
        home,
        DATA_DIR.resolve(),
    }
    if get_os() == "windows":
        drive = Path(resolved.drive + "\\") if resolved.drive else None
        if drive:
            forbidden.add(drive.resolve())
        for env_key in ("WINDIR", "ProgramFiles", "ProgramFiles(x86)", "APPDATA", "LOCALAPPDATA"):
            val = Path(str(Path(os.environ[env_key]))) if env_key in os.environ else None
            if val:
                forbidden.add(val.resolve())

    if resolved in forbidden:
        return False
    # Do not delete a parent of home
    if resolved in home.parents:
        return False
    return True


def _remove_mcp_entry(entry: dict[str, str]) -> str:
    server_name = entry.get("server_name", "")
    cfg_raw = entry.get("config_path", "")
    agent = entry.get("agent", "")

    if not cfg_raw and agent in _get_mcp_config_paths():
        cfg_path = _get_mcp_config_paths()[agent]
    else:
        cfg_path = Path(cfg_raw) if cfg_raw else None

    if not cfg_path or not cfg_path.exists() or not server_name:
        return f"Skipped MCP entry '{server_name}' (config not found)."

    try:
        if cfg_path.suffix == ".json":
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            servers = data.get("mcpServers", {})
            if isinstance(servers, dict) and server_name in servers:
                del servers[server_name]
                cfg_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
                return f"Removed MCP '{server_name}' from {cfg_path}"
            return f"MCP '{server_name}' already absent from {cfg_path}"

        if cfg_path.suffix == ".toml":
            text = cfg_path.read_text(encoding="utf-8")
            pattern = re.compile(
                rf"\n?\[mcp_servers\.{re.escape(server_name)}\][^\[]*",
                re.MULTILINE,
            )
            new_text, count = pattern.subn("\n", text)
            if count > 0:
                cfg_path.write_text(new_text.strip() + "\n", encoding="utf-8")
                return f"Removed MCP '{server_name}' from {cfg_path}"
            return f"MCP '{server_name}' already absent from {cfg_path}"
    except Exception as exc:
        return f"Failed to remove MCP '{server_name}': {exc}"

    return f"Unsupported MCP config format: {cfg_path}"


def _uninstall_package(pkg_entry: dict[str, str] | str) -> str:
    if isinstance(pkg_entry, str):
        manager, name = "pip", pkg_entry
    else:
        manager = str(pkg_entry.get("manager", "")).lower()
        name = str(pkg_entry.get("name", ""))

    if not name:
        return "Skipped empty package entry."

    cmd: list[str] | None = None
    if manager in ("pip", "pip3"):
        cmd = [sys.executable, "-m", "pip", "uninstall", "-y", name]
    elif manager == "uv":
        cmd = ["uv", "tool", "uninstall", name]
    elif manager == "npm":
        cmd = ["npm", "uninstall", "-g", name]
    elif manager == "winget":
        cmd = ["winget", "uninstall", "--id", name, "--silent"]
    elif manager == "choco":
        cmd = ["choco", "uninstall", name, "-y"]
    elif manager == "scoop":
        cmd = ["scoop", "uninstall", name]
    elif manager == "brew":
        cmd = ["brew", "uninstall", name]
    elif manager == "cargo":
        cmd = ["cargo", "uninstall", name]
    elif manager in ("apt", "apt-get"):
        return f"Manual step (requires sudo): sudo apt-get remove -y {name}"

    if cmd is None:
        return f"Unsupported package manager '{manager}' for '{name}'."

    try:
        res = run_cli_command(cmd)
        if res.returncode == 0:
            return f"Uninstalled {manager} package '{name}'."
        err = (res.stderr or res.stdout or "").strip()
        return f"Failed to uninstall {manager} '{name}': {err[:200]}"
    except Exception as exc:
        return f"Error uninstalling {manager} '{name}': {exc}"


def undo_item(snap_id: str = "") -> tuple[bool, dict[str, Any]]:
    """Rolls back a specific done item (or the latest done item if snap_id is empty)."""
    items = load_queue()
    target = None
    if snap_id:
        target = next((i for i in items if i.get("id") == snap_id), None)
    else:
        done_items = [i for i in items if i.get("status") == "done"]
        target = done_items[-1] if done_items else None

    if not target:
        msg = f"Snap ID '{snap_id}' not found." if snap_id else "No installed iwant items to undo."
        return False, {"message": msg, "actions": []}

    if target.get("status") == "undone":
        return False, {"message": f"'{target.get('name') or target.get('id')}' was already undone.", "actions": []}

    actions: list[str] = []

    # 1. Remove MCP entries
    for entry in target.get("mcp_entries", []):
        actions.append(_remove_mcp_entry(entry))

    # 2. Uninstall packages
    for pkg in target.get("packages", []):
        actions.append(_uninstall_package(pkg))

    # 3. Remove created files/folders
    for raw_path in target.get("created_paths", []):
        p = Path(raw_path).expanduser()
        if not p.exists():
            actions.append(f"Path already removed: {p}")
            continue
        if not _is_safe_to_delete(p):
            actions.append(f"Skipped unsafe path: {p}")
            continue
        try:
            if p.is_dir():
                shutil.rmtree(p)
            else:
                p.unlink()
            actions.append(f"Removed path: {p}")
        except Exception as exc:
            actions.append(f"Failed to remove {p}: {exc}")

    # 4. Run explicit undo commands if provided
    for raw_cmd in target.get("undo_commands", []):
        try:
            res = subprocess.run(raw_cmd, shell=True, capture_output=True, text=True, timeout=60)
            if res.returncode == 0:
                actions.append(f"Ran undo command: {raw_cmd}")
            else:
                actions.append(f"Undo command failed ({res.returncode}): {raw_cmd}")
        except Exception as exc:
            actions.append(f"Undo command error ({raw_cmd}): {exc}")

    target["status"] = "undone"
    target["undone_at"] = datetime.now().isoformat()
    save_queue(items)

    return True, {
        "id": target.get("id"),
        "name": target.get("name", ""),
        "message": f"Undid '{target.get('name') or target.get('id')}'.",
        "actions": actions,
    }
