import subprocess
import sys
import os
import platform
import threading
import time
import random
import tkinter as tk
from tkinter import messagebox


def _ensure(*packages):
    for pkg in packages:
        try:
            __import__(pkg.replace("-", "_"))
        except ImportError:
            subprocess.check_call(
                [sys.executable, "-m", "pip", "install", pkg],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )


_ensure("pynput", "customtkinter")

import customtkinter as ctk
from pynput.mouse import Button, Controller as MouseController
from pynput.keyboard import Key, KeyCode, Controller as KeyboardController, Listener as KeyboardListener
from pynput import mouse

ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")


# ──────────────────────── Cross-platform hotkey ──────────────────────────────

_KEY_MAP = {
    'f1': Key.f1,  'f2': Key.f2,  'f3': Key.f3,  'f4': Key.f4,
    'f5': Key.f5,  'f6': Key.f6,  'f7': Key.f7,  'f8': Key.f8,
    'f9': Key.f9,  'f10': Key.f10, 'f11': Key.f11, 'f12': Key.f12,
    'space': Key.space,
    'return': Key.enter, 'enter': Key.enter,
    'escape': Key.esc,   'esc': Key.esc,
    'tab': Key.tab,
    'backspace': Key.backspace,
    'delete': Key.delete,
    'insert': Key.insert,
    'home': Key.home,
    'end': Key.end,
    'page_up': Key.page_up,   'prior': Key.page_up,
    'page_down': Key.page_down, 'next': Key.page_down,
    'left': Key.left, 'up': Key.up, 'right': Key.right, 'down': Key.down,
}


def _parse_hotkey(name: str):
    """Return a pynput Key/KeyCode for a key name (tkinter keysym style)."""
    n = name.lower()
    if n in _KEY_MAP:
        return _KEY_MAP[n]
    if len(n) == 1:
        return KeyCode.from_char(n)
    return None


def _keys_match(pressed, target) -> bool:
    if isinstance(target, Key):
        return pressed == target
    if isinstance(target, KeyCode) and target.char:
        return hasattr(pressed, 'char') and pressed.char == target.char
    return pressed == target


class _HotkeyListener:
    """Cross-platform global hotkey using pynput — zero CPU while idle."""

    def __init__(self, key_name: str, callback):
        self.key_name  = key_name
        self.callback  = callback
        self._listener = None
        self._target   = _parse_hotkey(key_name)

    def start(self):
        if self._target is None:
            return
        target = self._target

        def on_press(key):
            if _keys_match(key, target):
                self.callback()

        self._listener = KeyboardListener(on_press=on_press)
        self._listener.daemon = True
        self._listener.start()

    def stop(self):
        if self._listener:
            self._listener.stop()
            self._listener = None

    def join(self, timeout=None):
        if self._listener:
            self._listener.join(timeout=timeout)


# ───────────────────────── Resource path (PyInstaller) ──────────────────────

def _res(name: str) -> str:
    base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


# ─────────────────────────────── Widgets ────────────────────────────────────

class NumberEntry(ctk.CTkFrame):
    """  −  [entry]  +  spinbox."""

    def __init__(self, parent, variable: tk.IntVar,
                 entry_width=52, min_val=0, max_val=99999, **kw):
        super().__init__(parent, fg_color="transparent", **kw)
        self._var, self._min, self._max = variable, min_val, max_val
        ctk.CTkButton(self, text="−", width=26, height=28,
                      command=self._dec).grid(row=0, column=0)
        ctk.CTkEntry(self, textvariable=variable, width=entry_width,
                     justify="center", height=28).grid(row=0, column=1, padx=2)
        ctk.CTkButton(self, text="+", width=26, height=28,
                      command=self._inc).grid(row=0, column=2)

    def _dec(self):
        try:
            self._var.set(max(self._min, self._var.get() - 1))
        except tk.TclError:
            self._var.set(self._min)

    def _inc(self):
        try:
            self._var.set(min(self._max, self._var.get() + 1))
        except tk.TclError:
            self._var.set(self._min)


def make_card(parent, title: str, row: int, col: int = 0,
              colspan: int = 1) -> ctk.CTkFrame:
    frame = ctk.CTkFrame(parent)
    frame.grid(row=row, column=col, columnspan=colspan,
               sticky="ew", padx=10, pady=4)
    ctk.CTkLabel(frame, text=title,
                 font=ctk.CTkFont("Segoe UI", 12, "bold"),
                 anchor="w").pack(fill="x", padx=12, pady=(10, 4))
    return frame


# ─────────────────────────────── Main app ───────────────────────────────────

APP_NAME = "Skeez Click"

class AutoClicker(ctk.CTk):

    def __init__(self):
        super().__init__()
        self.title(APP_NAME)
        self.resizable(False, False)

        # Window icon — .ico via iconbitmap on Windows, iconphoto elsewhere
        try:
            icon = _res("icon.ico")
            if os.path.exists(icon):
                if platform.system() == "Windows":
                    self.iconbitmap(icon)
                else:
                    from PIL import Image, ImageTk
                    img   = Image.open(icon)
                    photo = ImageTk.PhotoImage(img)
                    self.iconphoto(True, photo)
                    self._icon_ref = photo  # prevent GC
        except Exception:
            pass

        self.mouse_ctrl = MouseController()
        self.kb_ctrl    = KeyboardController()

        self.running          = False
        self.click_thread     = None
        self.capture_listener = None
        self._hotkey_listener = None
        self._pick_listener   = None

        # ── Variables (main thread only) ───────────────────────────────
        self.hours         = tk.IntVar(value=0)
        self.mins          = tk.IntVar(value=0)
        self.secs          = tk.IntVar(value=0)
        self.ms            = tk.IntVar(value=100)
        self.random_offset = tk.BooleanVar(value=False)
        self.offset_ms     = tk.IntVar(value=40)

        self.repeat_mode   = tk.StringVar(value="until_stopped")
        self.repeat_count  = tk.IntVar(value=1)

        self.cursor_mode   = tk.StringVar(value="current")
        self.cursor_x      = tk.IntVar(value=0)
        self.cursor_y      = tk.IntVar(value=0)

        self.action_type   = tk.StringVar(value="mouse")
        self.key_to_press  = tk.StringVar(value="")
        self.hotkey_name   = tk.StringVar(value="F6")

        self._build_ui()
        self._restart_hotkey()
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    # ─────────────────────────────── UI ─────────────────────────────────────

    def _build_ui(self):
        self.columnconfigure(0, weight=1)
        F = ctk.CTkFont

        # ── Header ────────────────────────────────────────────────────
        hdr = ctk.CTkFrame(self, corner_radius=0,
                            fg_color=("gray88", "gray18"))
        hdr.grid(row=0, column=0, sticky="ew")
        hdr.columnconfigure(1, weight=1)

        ctk.CTkLabel(hdr, text=f"⚡  {APP_NAME}",
                     font=F("Segoe UI", 15, "bold")).grid(
            row=0, column=0, padx=14, pady=10, sticky="w")

        self.status_lbl = ctk.CTkLabel(
            hdr, text="⏹  Stopped",
            font=F("Segoe UI", 11), text_color="gray55")
        self.status_lbl.grid(row=0, column=1, padx=14, sticky="e")

        # ── Click interval ────────────────────────────────────────────
        ivf = make_card(self, "Click interval", row=1)

        iv_row = ctk.CTkFrame(ivf, fg_color="transparent")
        iv_row.pack(fill="x", padx=12, pady=(0, 4))
        for var, lbl in [(self.hours,"h"),(self.mins,"m"),
                         (self.secs,"s"),(self.ms,"ms")]:
            cell = ctk.CTkFrame(iv_row, fg_color="transparent")
            cell.pack(side="left", padx=5)
            NumberEntry(cell, var, entry_width=50).pack()
            ctk.CTkLabel(cell, text=lbl, font=F("Segoe UI", 10),
                         text_color="gray55").pack()

        off_row = ctk.CTkFrame(ivf, fg_color="transparent")
        off_row.pack(fill="x", padx=12, pady=(2, 10))
        ctk.CTkCheckBox(off_row, text="Random offset ±",
                        variable=self.random_offset,
                        font=F("Segoe UI", 11)).pack(side="left")
        NumberEntry(off_row, self.offset_ms, entry_width=50).pack(
            side="left", padx=8)
        ctk.CTkLabel(off_row, text="ms", font=F("Segoe UI", 10),
                     text_color="gray55").pack(side="left")

        # ── Click options  +  Click repeat ────────────────────────────
        mid = ctk.CTkFrame(self, fg_color="transparent")
        mid.grid(row=2, column=0, sticky="ew", padx=10, pady=4)
        mid.columnconfigure(0, weight=1)
        mid.columnconfigure(1, weight=1)

        # left card — options
        opts = ctk.CTkFrame(mid)
        opts.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        ctk.CTkLabel(opts, text="Click options", anchor="w",
                     font=F("Segoe UI", 12, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w",
            padx=12, pady=(10, 6))

        ctk.CTkLabel(opts, text="Button:",
                     font=F("Segoe UI", 11)).grid(
            row=1, column=0, sticky="w", padx=12, pady=3)
        self._btn_combo = ctk.CTkComboBox(
            opts, values=["Left", "Middle", "Right"], width=115)
        self._btn_combo.set("Left")
        self._btn_combo.grid(row=1, column=1, padx=12, pady=3)

        ctk.CTkLabel(opts, text="Type:",
                     font=F("Segoe UI", 11)).grid(
            row=2, column=0, sticky="w", padx=12, pady=(3, 10))
        self._type_combo = ctk.CTkComboBox(
            opts, values=["Single", "Double"], width=115)
        self._type_combo.set("Single")
        self._type_combo.grid(row=2, column=1, padx=12, pady=(3, 10))

        # right card — repeat
        rep = ctk.CTkFrame(mid)
        rep.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
        ctk.CTkLabel(rep, text="Click repeat", anchor="w",
                     font=F("Segoe UI", 12, "bold")).pack(
            fill="x", padx=12, pady=(10, 6))

        rb_row = ctk.CTkFrame(rep, fg_color="transparent")
        rb_row.pack(fill="x", padx=12, pady=(0, 4))
        ctk.CTkRadioButton(rb_row, text="Repeat",
                           variable=self.repeat_mode, value="count",
                           font=F("Segoe UI", 11)).pack(side="left")
        NumberEntry(rb_row, self.repeat_count,
                    entry_width=44, min_val=1).pack(side="left", padx=6)
        ctk.CTkLabel(rb_row, text="times",
                     font=F("Segoe UI", 10),
                     text_color="gray55").pack(side="left")

        ctk.CTkRadioButton(rep, text="Repeat until stopped",
                           variable=self.repeat_mode,
                           value="until_stopped",
                           font=F("Segoe UI", 11)).pack(
            anchor="w", padx=12, pady=(0, 10))

        # ── Cursor position ───────────────────────────────────────────
        cuf = make_card(self, "Cursor position", row=3)

        mode_row = ctk.CTkFrame(cuf, fg_color="transparent")
        mode_row.pack(fill="x", padx=12, pady=(0, 6))
        ctk.CTkRadioButton(mode_row, text="Current location",
                           variable=self.cursor_mode, value="current",
                           command=self._update_cursor_ui,
                           font=F("Segoe UI", 11)).pack(side="left")
        ctk.CTkRadioButton(mode_row, text="Fixed position",
                           variable=self.cursor_mode, value="fixed",
                           command=self._update_cursor_ui,
                           font=F("Segoe UI", 11)).pack(
            side="left", padx=14)

        coord_row = ctk.CTkFrame(cuf, fg_color="transparent")
        coord_row.pack(fill="x", padx=12, pady=(0, 4))

        self.pick_btn = ctk.CTkButton(
            coord_row, text="🎯  Pick on screen",
            command=self._pick_location,
            width=140, height=32, state="disabled")
        self.pick_btn.pack(side="left")

        ctk.CTkLabel(coord_row, text="X",
                     font=F("Segoe UI", 11)).pack(side="left", padx=(14, 3))
        self.x_entry = ctk.CTkEntry(
            coord_row, textvariable=self.cursor_x,
            width=60, justify="center", height=32, state="disabled")
        self.x_entry.pack(side="left")

        ctk.CTkLabel(coord_row, text="Y",
                     font=F("Segoe UI", 11)).pack(side="left", padx=(8, 3))
        self.y_entry = ctk.CTkEntry(
            coord_row, textvariable=self.cursor_y,
            width=60, justify="center", height=32, state="disabled")
        self.y_entry.pack(side="left")

        self.coord_lbl = ctk.CTkLabel(cuf, text="",
                                       font=F("Segoe UI", 10),
                                       text_color="gray55")
        self.coord_lbl.pack(anchor="w", padx=12, pady=(0, 8))

        # ── Key press ─────────────────────────────────────────────────
        kf = make_card(self, "Key press", row=4)

        act_row = ctk.CTkFrame(kf, fg_color="transparent")
        act_row.pack(fill="x", padx=12, pady=(0, 8))
        ctk.CTkLabel(act_row, text="Action:",
                     font=F("Segoe UI", 11)).pack(side="left", padx=(0, 8))
        self.action_seg = ctk.CTkSegmentedButton(
            act_row,
            values=["Mouse only", "Key only", "Both"],
            command=self._on_action_change,
            font=F("Segoe UI", 11))
        self.action_seg.set("Mouse only")
        self.action_seg.pack(side="left")

        key_row = ctk.CTkFrame(kf, fg_color="transparent")
        key_row.pack(fill="x", padx=12, pady=(0, 10))
        ctk.CTkLabel(key_row, text="Key:",
                     font=F("Segoe UI", 11)).pack(side="left", padx=(0, 6))
        self.key_entry_w = ctk.CTkEntry(
            key_row, textvariable=self.key_to_press,
            width=110, justify="center", height=30,
            placeholder_text="space, f1, a …",
            state="disabled")
        self.key_entry_w.pack(side="left")
        self.capture_btn = ctk.CTkButton(
            key_row, text="Capture key",
            command=self._start_key_capture,
            width=110, height=30, state="disabled")
        self.capture_btn.pack(side="left", padx=8)

        # ── Control buttons ───────────────────────────────────────────
        bf = ctk.CTkFrame(self, fg_color="transparent")
        bf.grid(row=5, column=0, sticky="ew", padx=10, pady=(2, 6))
        bf.columnconfigure(0, weight=1)
        bf.columnconfigure(1, weight=1)

        self.start_btn = ctk.CTkButton(
            bf, text=f"▶   Start  ({self.hotkey_name.get()})",
            command=self.start,
            fg_color=("#1f7a2f", "#1a5c22"),
            hover_color=("#28a03c", "#20732a"),
            font=F("Segoe UI", 13, "bold"), height=44)
        self.start_btn.grid(row=0, column=0, sticky="ew",
                            padx=(0, 4), pady=3)

        self.stop_btn = ctk.CTkButton(
            bf, text=f"■   Stop  ({self.hotkey_name.get()})",
            command=self.stop,
            fg_color=("#8b1a1a", "#6e1515"),
            hover_color=("#b02020", "#8a1a1a"),
            font=F("Segoe UI", 13, "bold"), height=44,
            state="disabled")
        self.stop_btn.grid(row=0, column=1, sticky="ew",
                           padx=(4, 0), pady=3)

        ctk.CTkButton(
            bf, text="⌨   Hotkey setting",
            command=self._hotkey_dialog,
            fg_color="transparent", border_width=1,
            height=32, font=F("Segoe UI", 11),
        ).grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 2))

    # ─────────────────────────── UI helpers ─────────────────────────────────

    def _update_cursor_ui(self):
        fixed = self.cursor_mode.get() == "fixed"
        s = "normal" if fixed else "disabled"
        self.x_entry.configure(state=s)
        self.y_entry.configure(state=s)
        self.pick_btn.configure(state="normal" if fixed else "disabled")
        if not fixed:
            self.coord_lbl.configure(text="")

    def _on_action_change(self, value: str):
        self.action_type.set(
            {"Mouse only": "mouse", "Key only": "key",
             "Both": "both"}.get(value, "mouse"))
        active = value in ("Key only", "Both")
        s = "normal" if active else "disabled"
        self.key_entry_w.configure(state=s)
        self.capture_btn.configure(state=s)

    def _set_status(self, text: str, color: str = "gray55"):
        self.status_lbl.configure(text=text, text_color=color)

    # ────────────────────── Pick location (screen selector) ─────────────────

    def _pick_location(self):
        if self._pick_listener:
            return
        self.pick_btn.configure(state="disabled", text="Click anywhere…")
        self._set_status("Minimized — click the target point on screen")
        self.iconify()

        def _launch():
            def on_click(x, y, btn, pressed):
                if pressed and btn == mouse.Button.left:
                    self._pick_listener = None
                    self.after(0, lambda: self._on_pick_done(int(x), int(y)))
                    return False
            self._pick_listener = mouse.Listener(on_click=on_click)
            self._pick_listener.daemon = True
            self._pick_listener.start()

        # 350 ms delay so the button click that triggered this isn't captured
        self.after(350, _launch)

    def _on_pick_done(self, x: int, y: int):
        self.cursor_x.set(x)
        self.cursor_y.set(y)
        self.deiconify()
        self.lift()
        self.pick_btn.configure(state="normal", text="🎯  Pick on screen")
        self.coord_lbl.configure(text=f"Selected: ({x}, {y})")
        self._set_status(f"Position picked: ({x}, {y})")

    # ─────────────────────────── Key capture ────────────────────────────────

    def _start_key_capture(self):
        self.capture_btn.configure(text="Press any key…", state="disabled")
        self.key_entry_w.configure(state="disabled")
        self._set_status("Press a key to capture…")

        def on_press(key):
            name = (key.name if hasattr(key, "name")
                    else key.char if (hasattr(key, "char") and key.char)
                    else str(key))
            self.after(0, lambda n=name: self._finish_capture(n))
            return False

        self.capture_listener = KeyboardListener(on_press=on_press)
        self.capture_listener.daemon = True
        self.capture_listener.start()

    def _finish_capture(self, name: str):
        self.key_to_press.set(name)
        self.capture_btn.configure(text="Capture key", state="normal")
        self.key_entry_w.configure(state="normal")
        self._set_status(f"Key captured: {name}")

    # ─────────────────────────── Clicker core ───────────────────────────────

    def _snapshot(self) -> dict:
        """Snapshot all settings on the main thread — thread-safe for _run_loop."""
        return dict(
            base_ms=max(1, (self.hours.get() * 3_600_000
                            + self.mins.get() * 60_000
                            + self.secs.get() * 1_000
                            + self.ms.get())),
            random_offset=self.random_offset.get(),
            offset_ms=self.offset_ms.get(),
            button=self._btn_combo.get(),
            click_type=self._type_combo.get(),
            repeat_mode=self.repeat_mode.get(),
            repeat_count=self.repeat_count.get(),
            cursor_mode=self.cursor_mode.get(),
            cursor_x=self.cursor_x.get(),
            cursor_y=self.cursor_y.get(),
            action_type=self.action_type.get(),
            key=self.key_to_press.get().strip(),
        )

    def _press_key(self, key_str: str):
        key = getattr(Key, key_str.lower(), None)
        if key is None:
            key = key_str if len(key_str) == 1 else KeyCode.from_char(key_str)
        try:
            self.kb_ctrl.press(key)
            self.kb_ctrl.release(key)
        except Exception:
            pass

    def _run_loop(self, snap: dict):
        """
        Background thread — uses only pre-snapshotted values, zero tkinter reads.
        UI status updates throttled to ≤ 20/sec regardless of click rate.
        """
        btn_map  = {"Left": Button.left, "Right": Button.right,
                    "Middle": Button.middle}
        btn      = btn_map.get(snap["button"], Button.left)
        n_clicks = 2 if snap["click_type"] == "Double" else 1
        limit    = snap["repeat_count"] if snap["repeat_mode"] == "count" else None
        count    = 0

        _UI_INTERVAL = 0.05          # update status bar at most every 50 ms
        last_ui      = 0.0

        while self.running:
            # ── action ────────────────────────────────────────────
            if snap["action_type"] in ("mouse", "both"):
                if snap["cursor_mode"] == "fixed":
                    self.mouse_ctrl.position = (snap["cursor_x"],
                                                snap["cursor_y"])
                for _ in range(n_clicks):
                    self.mouse_ctrl.click(btn)

            if snap["action_type"] in ("key", "both") and snap["key"]:
                self._press_key(snap["key"])

            count += 1

            # ── throttled UI update ────────────────────────────────
            now = time.monotonic()
            if now - last_ui >= _UI_INTERVAL:
                last_ui = now
                self.after(0, lambda c=count: self._set_status(
                    f"▶  Running — {c} action{'s' if c != 1 else ''}",
                    "#22c55e"))

            if limit and count >= limit:
                break

            # ── delay ─────────────────────────────────────────────
            ms = snap["base_ms"]
            if snap["random_offset"]:
                off = snap["offset_ms"]
                ms  = max(1, ms + random.randint(-off, off))
            time.sleep(ms / 1000.0)

        self.after(0, self._on_stopped)

    # ─────────────────────────── Controls ───────────────────────────────────

    def start(self):
        if self.running:
            return
        snap = self._snapshot()
        if snap["action_type"] in ("key", "both") and not snap["key"]:
            messagebox.showwarning("No key set",
                                   "Please enter or capture a key to press.")
            return
        self.running = True
        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.title(f"{APP_NAME} — Running")
        self._set_status("▶  Running…", "#22c55e")
        self.click_thread = threading.Thread(
            target=self._run_loop, args=(snap,), daemon=True)
        self.click_thread.start()

    def stop(self):
        self.running = False

    def _on_stopped(self):
        self.running = False
        self.start_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self.title(APP_NAME)
        self._set_status("⏹  Stopped", "gray55")

    def _toggle(self):
        self.stop() if self.running else self.start()

    # ─────────────────────────── Hotkey ─────────────────────────────────────

    def _restart_hotkey(self):
        if self._hotkey_listener:
            self._hotkey_listener.stop()
            self._hotkey_listener.join(timeout=0.1)

        key_name = self.hotkey_name.get()
        if not key_name or _parse_hotkey(key_name) is None:
            return

        self._hotkey_listener = _HotkeyListener(
            key_name, lambda: self.after(0, self._toggle))
        self._hotkey_listener.start()

    def _hotkey_dialog(self):
        dlg = ctk.CTkToplevel(self)
        dlg.title("Hotkey Setting")
        dlg.resizable(False, False)
        dlg.grab_set()
        dlg.geometry("280x170")

        ctk.CTkLabel(dlg, text="Press a key to use as hotkey",
                     font=ctk.CTkFont("Segoe UI", 12)).pack(pady=(18, 4))
        ctk.CTkLabel(dlg, text=f"Current: {self.hotkey_name.get()}",
                     font=ctk.CTkFont("Segoe UI", 11),
                     text_color="gray55").pack(pady=2)

        captured = tk.StringVar(value=self.hotkey_name.get())
        entry = ctk.CTkEntry(dlg, textvariable=captured, width=110,
                             justify="center",
                             font=ctk.CTkFont("Segoe UI", 13))
        entry.pack(pady=8)
        entry.focus()

        def on_key(event):
            if event.keysym not in ("Return", "Escape", "BackSpace"):
                captured.set(event.keysym)

        entry.bind("<KeyPress>", on_key)

        def apply_hotkey():
            k = captured.get().strip()
            if k:
                self.hotkey_name.set(k)
                self.start_btn.configure(text=f"▶   Start  ({k})")
                self.stop_btn.configure(text=f"■   Stop  ({k})")
                self._restart_hotkey()
            dlg.destroy()

        row = ctk.CTkFrame(dlg, fg_color="transparent")
        row.pack(pady=4)
        ctk.CTkButton(row, text="Apply", command=apply_hotkey,
                      width=90).pack(side="left", padx=6)
        ctk.CTkButton(row, text="Cancel", command=dlg.destroy,
                      fg_color="transparent", border_width=1,
                      width=90).pack(side="left", padx=6)

    # ─────────────────────────── Close ──────────────────────────────────────

    def on_close(self):
        self.running = False
        if self._hotkey_listener:
            self._hotkey_listener.stop()
        for lst in (self.capture_listener, self._pick_listener):
            try:
                if lst:
                    lst.stop()
            except Exception:
                pass
        self.destroy()


def main():
    app = AutoClicker()
    app.mainloop()


if __name__ == "__main__":
    main()
