# iwant MCP

**Screenshot anything you want to install. Click "Setup Now". Let your AI agent handle the rest.**

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-18181B.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-18181B.svg)](LICENSE)
[![Platform: Windows | macOS | Linux](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-18181B.svg)](#prerequisites)
[![MCP Compatible](https://img.shields.io/badge/MCP-Compatible-18181B.svg)](https://modelcontextprotocol.io)
[![M8ven Score](https://m8ven.ai/badge/mcp/shahedtech/iwant-mcp)](https://m8ven.ai/mcp/shahedtech/iwant-mcp?s=readme)

---

## Why iwant MCP?

Developers constantly spot useful CLI tools, GitHub repositories, MCP servers, and AI skills on YouTube, X, or blogs—take a quick screenshot—and forget about them.

**iwant MCP** bridges your clipboard directly to your AI coding agent across **Windows, macOS, and Linux**. Take a screenshot of any tool, repo, or configuration, and a minimal bottom-left **"You Want?"** card appears. With one click, your AI agent checks if you already have it, installs dependencies, configures files, and logs every change so you can inspect history or **1-Click Undo** anytime.

---

## Key Features

- **Cross-Platform Parity (Windows, macOS, Linux):** Identical features on Windows 10/11, macOS, and Linux (X11 & Wayland).
- **Multi-Agent Support:** Interactive setup for **Google Antigravity**, **OpenAI Codex CLI**, and **Claude Code**.
- **Auto-Wake Execution:** Clicking **Setup Now** focuses your IDE (or launches it if closed) and starts setup immediately.
- **Already Have It Check:** Automatically checks `iwant` history, `PATH`, MCP configs, and package managers (`pip`, `npm`, `winget`, `brew`, `dpkg`) before installing anything twice.
- **"iwant what i install" History:** Every setup logs its name, summary, packages, MCP config entries, and created folders so you can ask your agent *"iwant what i install"* anytime.
- **1-Click Undo / Rollback:** Don't want a tool anymore? Say **"Undo last iwant"**, click **Undo** right in the popup card, or run `iwant undo` to uninstall packages, remove MCP entries, and clean up created folders.
- **Lazy Queue Mode:** Click **Save to Queue** to collect screenshots all day without interrupting your flow, then batch-install later.
- **Silent Auto-Startup:** Runs invisibly in the background on login across Windows (Startup VBS), macOS (`LaunchAgent`), and Linux (XDG Autostart).

---

## Supported Agents

| Agent | MCP Registration | "Setup Now" Behavior |
| :--- | :--- | :--- |
| **Google Antigravity** | `~/.gemini/config/mcp_config.json` | Focuses IDE (or launches if closed), opens chat, pastes prompt, and runs |
| **OpenAI Codex CLI** | `codex mcp add` / `~/.codex/config.toml` | Opens a new terminal (PowerShell / Terminal.app / Linux terminal) running `codex` |
| **Claude Code** | `claude mcp add` / `~/.claude.json` | Opens a new terminal (PowerShell / Terminal.app / Linux terminal) running `claude` |

---

## Full Setup Guide

### Prerequisites

- **Python:** `3.10` or higher
- **AI Agent:** At least one of Google Antigravity, OpenAI Codex CLI, or Claude Code

#### OS-Specific Requirements

- **Windows 10 / 11:** No extra system tools required (`pyautogui` and `pygetwindow` install automatically).
- **macOS:**
  - Grant **Accessibility** permission to Terminal / Python in **System Settings -> Privacy & Security -> Accessibility** (needed for Antigravity auto-focus and keystroke paste).
- **Linux (X11 & Wayland):**
  - Ensure Tkinter is installed (e.g. `sudo apt install python3-tk` on Debian/Ubuntu).
  - **X11:** Install `xclip` and `xdotool` (e.g. `sudo apt install xclip xdotool`).
  - **Wayland:** Install `wl-clipboard` (e.g. `sudo apt install wl-clipboard`), and `xdotool` or `wmctrl` for XWayland window focusing.

---

### Step 1: Clone and Install

```bash
git clone https://github.com/shahedtech/iwant-mcp.git
cd iwant-mcp
pip install -e .
```

> **Note:** On Windows, if `iwant` is not recognized after `pip install`, either add your Python `Scripts` folder to `PATH` or run `python -m iwant_mcp.cli <command>`.

---

### Step 2: Run Interactive Setup

```bash
iwant init  
```  
or  
```  
  python -m iwant_mcp.cli init
```

Select your AI agent:

```text
=== iwant MCP Setup ===

Which AI agent do you want to use with iwant MCP?
  1. Google Antigravity
  2. Codex (OpenAI Codex CLI)
  3. Claude Code

Select an option (1/2/3): 1
```

`iwant init` automatically:
1. Saves your agent preference to `~/.iwant-mcp/config.json`.
2. Registers `iwant-mcp` in your chosen agent's MCP configuration.
3. Enables OS-native auto-startup and starts the background clipboard watcher immediately:
   - **Windows:** `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\iwant_mcp_watcher.vbs`
   - **macOS:** `~/Library/LaunchAgents/com.iwant-mcp.watcher.plist`
   - **Linux:** `~/.config/autostart/iwant-mcp-watcher.desktop`
4. Checks for any missing OS-level dependencies and warns you if needed.

---

### Step 3: Refresh Your AI Agent

- **Google Antigravity:** Open **MCP Servers** -> **Manage MCP Servers** -> click **Refresh**. Verify `iwant-mcp` is active.
- **Codex CLI / Claude Code:** Start a new session to load the registered `iwant-mcp` tools.

---

## Usage Guide

### 1. Instant Setup Workflow

1. See any software, CLI tool, GitHub repo, MCP server, or AI Skill on your screen.
2. Copy a screenshot to your clipboard:
   - **Windows:** `Win + Shift + S`
   - **macOS:** `Cmd + Ctrl + Shift + 4`
   - **Linux:** `Print Screen` (Copy to clipboard)
3. The **"You Want?"** card appears on the bottom-left of your display (auto-dismisses after 15 seconds):
   - **Setup Now:** Saves the screenshot, wakes your configured AI agent, checks if you already have it, installs it, and logs all changes.
   - **Save to Queue:** Silently stores the screenshot for later.
   - **Undo: \<last tool\>:** Appears when a previous setup exists — click once to roll back the last installation immediately.
   - **Close:** Dismisses the popup.

### 2. Checking What You Installed

Ask your AI agent in natural language:
- *"iwant what i install"*
- *"Show me the history of tools I installed with iwant."*

Or run in your terminal:
```bash
iwant history
```

### 3. 1-Click Undo ("I Don't Want It Anymore")

Roll back any unwanted setup in three ways:
1. **In Chat:** Tell your AI agent *"Undo last iwant"* (or specify a `snap_id`).
2. **In Popup:** Click **Undo: \<name\>** on the watcher popup card.
3. **In Terminal:**
   ```bash
   iwant undo
   ```

Rollback automatically:
- Removes registered MCP server entries from Antigravity, Codex, or Claude Code configs.
- Uninstalls recorded packages (`pip`, `uv`, `npm`, `winget`, `choco`, `scoop`, `brew`, `cargo`).
- Deletes recorded folders/files created during setup.
- Runs any recorded `undo_commands` and marks the item as `undone` in history.

> **Linux `apt` Note:** Packages installed via `apt` require `sudo`, so `iwant undo` outputs the exact `sudo apt-get remove -y <pkg>` command instead of elevating privileges silently.

### 4. Working with the Queue

Whenever you want to process saved screenshots later, ask your AI agent:
- *"Check my iwant queue and set up all pending items."*
- *"What was that terminal tool I screenshotted yesterday?"*

---

## MCP Tools Reference

`iwant-mcp` exposes the following tools over standard MCP `stdio`:

| Tool | Description |
| :--- | :--- |
| `list_iwant_queue(include_done=False)` | Lists pending screenshots in the queue (set `include_done=True` to include completed/undone items). |
| `get_latest_iwant()` | Returns the most recent pending screenshot image and setup instructions. |
| `get_iwant_item(snap_id)` | Returns a specific queued screenshot by ID along with setup instructions (includes Already Have It & rollback logging steps). |
| `check_already_installed(query, commands=None, packages=None, mcp_names=None)` | Checks `iwant` history, `PATH`, MCP configs, and package managers to see if a tool is already installed. |
| `mark_iwant_done(snap_id, name, summary, packages=None, mcp_entries=None, created_paths=None, undo_commands=None)` | Marks a setup complete and saves rollback metadata for history and 1-Click Undo. |
| `what_did_i_install(search="")` | Returns everything installed via `iwant-mcp` so far (triggers on *"iwant what i install"*). |
| `undo_iwant(snap_id="")` | 1-Click Undo: rolls back packages, MCP entries, and created paths for the last (or specified) setup. |

---

## CLI Commands

| Command | Description |
| :--- | :--- |
| `iwant init` | Select AI agent, register MCP, enable OS auto-startup, and start the watcher. |
| `iwant start` | Run the clipboard watcher in the foreground (useful for debugging). |
| `iwant stop` | Stop the running background clipboard watcher. |
| `iwant status` | Show OS, configured agent, watcher PID/status, and missing OS dependencies. |
| `iwant history [search]` | List all tools installed via `iwant-mcp` (optionally filtered by keyword). |
| `iwant undo [snap_id]` | 1-Click Undo: roll back the last (or specified) setup from the terminal. |
| `iwant mcp` | Start the MCP `stdio` server directly. |

---

## Security & Privacy Facts

- **100% Local Storage:** All screenshots (`~/.iwant-mcp/images/`), config (`~/.iwant-mcp/config.json`), logs (`~/.iwant-mcp/watcher.log`), and install history (`~/.iwant-mcp/queue.json`) stay locally on your machine. `iwant-mcp` has no telemetry, analytics, or external server.
- **Localhost MCP `stdio` Only:** The MCP server communicates strictly over local `stdio` with your configured AI agent. Images are only sent to your AI agent when you explicitly click **Setup Now** or ask your agent to inspect the queue.
- **Single-Instance Lock:** The watcher binds only to loopback `127.0.0.1:47821` (not exposed to any network interface) to prevent duplicate background processes.
- **Destructive-Delete Guards:** During `iwant undo`, path deletion explicitly blocks root directories (`/`, drive roots like `C:\`), your home directory (`~`), `~/.iwant-mcp`, and core Windows system folders (`WINDIR`, `ProgramFiles`, `APPDATA`, `LOCALAPPDATA`), and never deletes parent directories of `~`.
- **Safe Subprocess Execution:** Agent CLI registration (`codex mcp add`, `claude mcp add`) runs with `shell=False` and resolved executable paths to avoid shell-quoting/injection issues across OSes.
- **No Silent Privilege Escalation:** `iwant-mcp` runs strictly under your user account and never stores passwords or runs `sudo` silently.
- **Transparent Autonomy:** Remember that when you click **Setup Now**, your AI agent executes installation commands on your machine using its own terminal/file tools—always review agent permissions if you run in a restricted environment.

---

## Troubleshooting

- **Popup does not appear after taking a screenshot:**
  - Run `iwant status` to check if the watcher is running and if any Linux helper (`xclip` or `wl-clipboard`) is missing.
  - Run `iwant start` in a terminal to see live foreground behavior.
- **Switching to a different AI agent later:**
  - Run `iwant init` again and select the new agent.
- **Stopping or removing auto-startup:**
  - Run `iwant stop` to stop the background watcher.
  - To disable auto-startup, delete:
    - **Windows:** `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\iwant_mcp_watcher.vbs`
    - **macOS:** `~/Library/LaunchAgents/com.iwant-mcp.watcher.plist`
    - **Linux:** `~/.config/autostart/iwant-mcp-watcher.desktop`
