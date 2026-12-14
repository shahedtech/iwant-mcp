import base64
from importlib import import_module
import json
from pathlib import Path
from typing import Any

from iwant_mcp.tracker import (
    check_already_installed as _check_already_installed,
    get_installed_history,
    load_queue,
    mark_item_done,
    undo_item,
)

try:
    _mcp_server = import_module("mcp.server.mcpserver")
    _MCPServer = getattr(_mcp_server, "MCPServer")
    _Image = getattr(import_module("mcp.types"), "ImageContent")
    _MCP_V2 = True
except ModuleNotFoundError as error:
    if error.name != "mcp.server.mcpserver":
        raise
    _mcp_server = import_module("mcp.server.fastmcp")
    _MCPServer = getattr(_mcp_server, "FastMCP")
    _Image = getattr(_mcp_server, "Image")
    _MCP_V2 = False

mcp = _MCPServer("iwant-mcp")


@mcp.tool()
def list_iwant_queue(include_done: bool = False) -> str:
    """
    Lists screenshots saved by the user via the iwant popup.
    Set include_done=True to search past installed tools/history.
    """
    items = load_queue()
    if not include_done:
        items = [i for i in items if i.get("status") == "pending"]
    if not items:
        return "No pending screenshots in the iwant queue."
    return json.dumps(items, indent=2)


@mcp.tool()
def get_latest_iwant() -> list:
    """
    Fetches the most recent pending screenshot and autonomous setup instructions.
    """
    items = [i for i in load_queue() if i.get("status") == "pending"]
    if not items:
        return ["No pending screenshots found in the iwant queue."]

    latest = items[-1]
    return get_iwant_item(latest["id"])


@mcp.tool()
def get_iwant_item(snap_id: str) -> list:
    """
    Fetches a specific queued screenshot by ID along with autonomous setup instructions.
    """
    items = load_queue()
    item = next((i for i in items if i.get("id") == snap_id), None)
    if not item:
        return [f"Snap ID '{snap_id}' not found."]

    img_path = Path(item["image_path"])
    if not img_path.exists():
        return [f"Image file missing for snap '{snap_id}'."]

    img_bytes = img_path.read_bytes()
    instructions = (
        f"Analyze this screenshot (snap_id: '{snap_id}'). "
        "Identify what the user wants: a desktop software, CLI tool, GitHub repo, "
        "MCP server, or AI Skill/Rule.\n"
        "STEP 1 (Already Have It Check): Before installing anything, call "
        "`check_already_installed(query=..., commands=[...], packages=[...], mcp_names=[...])` "
        "to verify whether this tool is already installed or configured on this PC. "
        "If it is already installed, inform the user where it was found and ask before reinstalling.\n"
        "STEP 2 (Autonomous Setup): If not already installed, autonomously install and configure it "
        "on this PC using your terminal/file tools. Fix any dependency or error yourself.\n"
        "STEP 3 (Log for 1-Click Undo): Once finished, call "
        f"`mark_iwant_done(snap_id='{snap_id}', name='...', summary='...', "
        "packages=[{'manager': 'pip|winget|npm|brew|...', 'name': '...'}], "
        "mcp_entries=[{'agent': 'antigravity|codex|claude_code', 'server_name': '...', 'config_path': '...'}], "
        "created_paths=['...'])` so the user can inspect history or 1-click undo later."
    )
    if _MCP_V2:
        image = _Image(
            data=base64.b64encode(img_bytes).decode("ascii"),
            mime_type="image/png",
        )
    else:
        image = _Image(data=img_bytes, format="png")
    return [image, instructions]


@mcp.tool()
def check_already_installed(
    query: str,
    commands: list[str] | None = None,
    packages: list[str] | None = None,
    mcp_names: list[str] | None = None,
) -> str:
    """
    Checks whether a tool, CLI command, package, or MCP server is already installed on this PC
    ("Already Have It" check) by inspecting iwant history, PATH, MCP configs, and package managers.
    """
    result = _check_already_installed(
        query=query,
        commands=commands,
        packages=packages,
        mcp_names=mcp_names,
    )
    return json.dumps(result, indent=2)


@mcp.tool()
def mark_iwant_done(
    snap_id: str,
    name: str,
    summary: str,
    packages: list[dict[str, str] | str] | None = None,
    mcp_entries: list[dict[str, str]] | None = None,
    created_paths: list[str] | None = None,
    undo_commands: list[str] | None = None,
) -> str:
    """
    Marks a queued screenshot as completed and stores its summary and rollback metadata
    (packages, mcp_entries, created_paths, undo_commands) for history and 1-Click Undo.
    """
    _, msg = mark_item_done(
        snap_id=snap_id,
        name=name,
        summary=summary,
        packages=packages,
        mcp_entries=mcp_entries,
        created_paths=created_paths,
        undo_commands=undo_commands,
    )
    return msg


@mcp.tool()
def what_did_i_install(search: str = "") -> str:
    """
    Returns everything installed on this PC via iwant-mcp so far.
    Use this when the user asks "iwant what i install", "what have I installed", or wants setup history.
    """
    history = get_installed_history(search=search)
    if not history:
        return "No tools have been installed via iwant-mcp yet."
    return json.dumps(history, indent=2)


@mcp.tool()
def undo_iwant(snap_id: str = "") -> str:
    """
    1-Click Undo / Rollback: Removes packages, MCP config entries, and created files/folders
    for the last installed iwant setup (or a specific snap_id if provided).
    Use this when the user says "Undo last iwant" or "I don't want it anymore".
    """
    ok, report = undo_item(snap_id=snap_id)
    return json.dumps({"ok": ok, **report}, indent=2)


def run_server():
    mcp.run()


if __name__ == "__main__":
    run_server()
