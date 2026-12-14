import atexit
import hashlib
import io
import socket
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path

from PIL import ImageTk

from iwant_mcp.launcher import get_selected_agent, wake_and_trigger
from iwant_mcp.platform import (
    copy_text_to_clipboard,
    get_ui_font,
    grab_clipboard_image,
    remove_pid_file,
    write_pid_file,
)
from iwant_mcp.tracker import (
    get_latest_done_item,
    load_queue,
    save_queue,
    undo_item,
)

DATA_DIR = Path.home() / ".iwant-mcp"
IMAGES_DIR = DATA_DIR / "images"

last_image_hash = None
popup_open = False


def _save_to_queue(img_bytes: bytes) -> str:
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    snap_id = datetime.now().strftime("snap_%Y%m%d_%H%M%S")
    img_path = IMAGES_DIR / f"{snap_id}.png"
    img_path.write_bytes(img_bytes)

    items = load_queue()
    items.append({
        "id": snap_id,
        "created_at": datetime.now().isoformat(),
        "image_path": str(img_path),
        "status": "pending",
        "name": "",
        "summary": "",
    })
    save_queue(items)
    return snap_id


def _bind_hover(widget, normal_bg, hover_bg):
    widget.bind("<Enter>", lambda e: widget.config(bg=hover_bg))
    widget.bind("<Leave>", lambda e: widget.config(bg=normal_bg))


def show_popup(root: tk.Tk, pil_img, img_bytes: bytes):
    global popup_open
    if popup_open:
        return
    popup_open = True

    _, agent_label = get_selected_agent()
    ui_font = get_ui_font()

    # Clean modern palette (light Material-inspired card)
    BG = "#FFFFFF"
    SURFACE = "#F4F4F5"
    BORDER = "#E4E4E7"
    TEXT_PRIMARY = "#09090B"
    TEXT_MUTED = "#71717A"
    PRIMARY = "#18181B"
    PRIMARY_HOVER = "#27272A"
    SECONDARY = "#F4F4F5"
    SECONDARY_HOVER = "#E4E4E7"

    win = tk.Toplevel(root)
    win.overrideredirect(True)
    win.attributes("-topmost", True)
    win.lift()
    win.configure(bg=BORDER)

    w, h = 336, 250
    sh = win.winfo_screenheight()
    # Left side of the display (bottom-left with clean margin)
    x_pos = 24
    y_pos = sh - h - 72
    win.geometry(f"{w}x{h}+{x_pos}+{y_pos}")

    card = tk.Frame(win, bg=BG, padx=16, pady=14)
    card.pack(fill="both", expand=True, padx=1, pady=1)

    def close_popup():
        global popup_open
        popup_open = False
        if win.winfo_exists():
            win.destroy()

    # Header row: Title + Close button
    header = tk.Frame(card, bg=BG)
    header.pack(fill="x", pady=(0, 10))

    tk.Label(
        header, text="You Want?", fg=TEXT_PRIMARY, bg=BG,
        font=(ui_font, 12, "bold")
    ).pack(side="left")

    close_btn = tk.Label(
        header, text="Close", fg=TEXT_MUTED, bg=BG,
        font=(ui_font, 9), cursor="hand2", padx=6, pady=2
    )
    close_btn.pack(side="right")
    close_btn.bind("<Button-1>", lambda e: close_popup())
    close_btn.bind("<Enter>", lambda e: close_btn.config(fg=TEXT_PRIMARY))
    close_btn.bind("<Leave>", lambda e: close_btn.config(fg=TEXT_MUTED))

    # Preview container
    preview_box = tk.Frame(card, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
    preview_box.pack(fill="x", pady=(0, 10))

    thumb = pil_img.copy()
    thumb.thumbnail((296, 104))
    photo = ImageTk.PhotoImage(thumb)
    img_lbl = tk.Label(preview_box, image=photo, bg=SURFACE, pady=6)
    img_lbl.image = photo
    img_lbl.pack()

    # Target agent indicator + optional 1-Click Undo Last
    meta_row = tk.Frame(card, bg=BG)
    meta_row.pack(fill="x", pady=(0, 10))

    status_lbl = tk.Label(
        meta_row, text=f"Agent: {agent_label}", fg=TEXT_MUTED, bg=BG,
        font=(ui_font, 8), anchor="w"
    )
    status_lbl.pack(side="left", fill="x", expand=True)

    latest_done = get_latest_done_item()
    if latest_done:
        undo_name = (latest_done.get("name") or latest_done.get("id") or "last")[:18]
        undo_lbl = tk.Label(
            meta_row, text=f"Undo: {undo_name}", fg="#B91C1C", bg=BG,
            font=(ui_font, 8, "underline"), cursor="hand2"
        )
        undo_lbl.pack(side="right")

        def on_undo_last(_event=None):
            undo_lbl.config(text="Undoing...", fg=TEXT_MUTED)
            undo_lbl.unbind("<Button-1>")

            def _run():
                ok, report = undo_item(latest_done.get("id", ""))
                msg = report.get("message", "Done")
                if win.winfo_exists():
                    win.after(0, lambda: status_lbl.config(text=msg, fg="#166534" if ok else "#B91C1C"))
                    win.after(1800, close_popup)

            threading.Thread(target=_run, daemon=True).start()

        undo_lbl.bind("<Button-1>", on_undo_last)

    # Action buttons
    btn_frame = tk.Frame(card, bg=BG)
    btn_frame.pack(fill="x")

    def on_setup_now():
        snap_id = _save_to_queue(img_bytes)
        prompt = (
            f"Call get_iwant_item(snap_id='{snap_id}') and autonomously set up what is "
            "shown in the screenshot on my PC. Fix any errors automatically."
        )
        copy_text_to_clipboard(prompt, tk_root=root)
        close_popup()
        threading.Thread(target=wake_and_trigger, args=(prompt,), daemon=True).start()

    def on_queue():
        _save_to_queue(img_bytes)
        close_popup()

    setup_btn = tk.Button(
        btn_frame, text="Setup Now", command=on_setup_now,
        bg=PRIMARY, fg="#FFFFFF", activebackground=PRIMARY_HOVER, activeforeground="#FFFFFF",
        relief="flat", bd=0, font=(ui_font, 9, "bold"), cursor="hand2", pady=7
    )
    setup_btn.pack(side="left", expand=True, fill="x", padx=(0, 8))
    _bind_hover(setup_btn, PRIMARY, PRIMARY_HOVER)

    queue_btn = tk.Button(
        btn_frame, text="Save to Queue", command=on_queue,
        bg=SECONDARY, fg=TEXT_PRIMARY, activebackground=SECONDARY_HOVER, activeforeground=TEXT_PRIMARY,
        relief="flat", bd=0, font=(ui_font, 9), cursor="hand2", pady=7, width=13
    )
    queue_btn.pack(side="right")
    _bind_hover(queue_btn, SECONDARY, SECONDARY_HOVER)

    # Auto-dismiss after 15 seconds
    win.after(15000, close_popup)


def watch_clipboard(root: tk.Tk):
    global last_image_hash
    try:
        img = grab_clipboard_image()
        if img is not None and hasattr(img, "save"):
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            img_bytes = buf.getvalue()
            img_hash = hashlib.md5(img_bytes).hexdigest()

            if img_hash != last_image_hash:
                last_image_hash = img_hash
                show_popup(root, img, img_bytes)
    except Exception:
        pass

    root.after(1000, watch_clipboard, root)


_lock_socket = None


def _ensure_single_instance() -> bool:
    """Prevents multiple watcher instances from running at the same time."""
    global _lock_socket
    _lock_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        _lock_socket.bind(("127.0.0.1", 47821))
        return True
    except OSError:
        return False


def run_watcher():
    if not _ensure_single_instance():
        return  # Already running, exit silently

    write_pid_file()
    atexit.register(remove_pid_file)

    root = tk.Tk()
    root.withdraw()
    watch_clipboard(root)
    root.mainloop()


if __name__ == "__main__":
    run_watcher()
