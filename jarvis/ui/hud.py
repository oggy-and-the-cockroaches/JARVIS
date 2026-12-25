"""Floating JARVIS Command Bar HUD + Windows Global Hotkey (Alt+Space) + System Tray."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import threading
import tkinter as tk
from tkinter import scrolledtext
from typing import Callable

from jarvis.brain.base import BrainProvider
from jarvis.tools.registry import ToolRegistry

MOD_ALT = 0x0001
MOD_NOREPEAT = 0x4000
VK_SPACE = 0x20
WM_HOTKEY = 0x0312
HOTKEY_ID = 1


class GlobalHotkeyListener:
    """Listens for Alt+Space system-wide via Win32 RegisterHotKey."""

    def __init__(self, on_trigger: Callable[[], None]) -> None:
        self.on_trigger = on_trigger
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._thread_id is not None:
            ctypes.windll.user32.PostThreadMessageW(self._thread_id, 0x0012, 0, 0)  # WM_QUIT

    def _run(self) -> None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._thread_id = kernel32.GetCurrentThreadId()

        if not user32.RegisterHotKey(None, HOTKEY_ID, MOD_ALT | MOD_NOREPEAT, VK_SPACE):
            return

        msg = ctypes.wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
                if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                    self.on_trigger()
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            user32.UnregisterHotKey(None, HOTKEY_ID)


def _create_tray_icon_image() -> "Image.Image":
    """Draw a minimal dark-and-cyan JARVIS ring icon."""
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (64, 64), (15, 23, 42, 255))
    draw = ImageDraw.Draw(img)
    draw.ellipse((8, 8, 56, 56), outline=(34, 211, 238, 255), width=5)
    draw.ellipse((22, 22, 42, 42), fill=(34, 211, 238, 255))
    return img


class JarvisHUD:
    """Floating translucent command bar + System Tray + Alt+Space hotkey."""

    def __init__(
        self,
        brain: BrainProvider,
        registry: ToolRegistry,
        voice_listener: object | None = None,
        voice_speaker: object | None = None,
    ) -> None:
        self.brain = brain
        self.registry = registry
        self.schemas = registry.schemas()
        self.voice_listener = voice_listener
        self.voice_speaker = voice_speaker

        self.root = tk.Tk()
        self.root.title("JARVIS")
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", 0.94)
        self.root.configure(bg="#0f172a")
        self.root.overrideredirect(True)

        width, height = 660, 260
        screen_w = self.root.winfo_screenwidth()
        x = (screen_w - width) // 2
        self.root.geometry(f"{width}x{height}+{x}+60")

        self._build_ui()
        self._hotkey = GlobalHotkeyListener(lambda: self.root.after(0, self.toggle_visibility))
        self._tray = None

    def _build_ui(self) -> None:
        top = tk.Frame(self.root, bg="#0f172a", padx=12, pady=8)
        top.pack(fill=tk.X)

        self.status_label = tk.Label(
            top, text="JARVIS • Ready (Alt+Space)", fg="#22d3ee", bg="#0f172a", font=("Segoe UI", 10, "bold")
        )
        self.status_label.pack(side=tk.LEFT)

        tk.Button(
            top, text="Hide", command=self.hide, bg="#1e293b", fg="#cbd5e1", relief=tk.FLAT, padx=8
        ).pack(side=tk.RIGHT)

        input_row = tk.Frame(self.root, bg="#0f172a", padx=12, pady=4)
        input_row.pack(fill=tk.X)

        self.entry = tk.Entry(
            input_row, bg="#1e293b", fg="#f8fafc", insertbackground="#22d3ee", relief=tk.FLAT, font=("Segoe UI", 12)
        )
        self.entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=6, padx=(0, 8))
        self.entry.bind("<Return>", lambda _e: self._on_submit())
        self.root.bind("<Escape>", lambda _e: self.hide())

        tk.Button(
            input_row, text="Mic", command=self._on_mic, bg="#0891b2", fg="white", relief=tk.FLAT, padx=10, pady=4
        ).pack(side=tk.RIGHT, padx=(4, 0))
        tk.Button(
            input_row, text="Ask", command=self._on_submit, bg="#0284c7", fg="white", relief=tk.FLAT, padx=12, pady=4
        ).pack(side=tk.RIGHT)

        self.output = scrolledtext.ScrolledText(
            self.root,
            bg="#020617",
            fg="#e2e8f0",
            relief=tk.FLAT,
            font=("Consolas", 10),
            wrap=tk.WORD,
            height=8,
        )
        self.output.pack(fill=tk.BOTH, expand=True, padx=12, pady=(6, 12))
        self.output.configure(state=tk.DISABLED)

    def _set_status(self, text: str) -> None:
        self.root.after(0, lambda: self.status_label.configure(text=f"JARVIS • {text}"))

    def _append_output(self, text: str) -> None:
        def _write() -> None:
            self.output.configure(state=tk.NORMAL)
            self.output.insert(tk.END, text + "\n")
            self.output.see(tk.END)
            self.output.configure(state=tk.DISABLED)

        self.root.after(0, _write)

    def toggle_visibility(self) -> None:
        if self.root.state() == "withdrawn":
            self.show()
        else:
            self.hide()

    def show(self) -> None:
        self.root.deiconify()
        self.root.lift()
        self.entry.focus_force()

    def hide(self) -> None:
        self.root.withdraw()

    def _on_submit(self) -> None:
        prompt = self.entry.get().strip()
        if not prompt:
            return
        self.entry.delete(0, tk.END)
        self._process_prompt(prompt)

    def _on_mic(self) -> None:
        if self.voice_listener is None:
            self._append_output("[Voice listener not configured]")
            return

        def _worker() -> None:
            self._set_status("Listening...")
            try:
                text = self.voice_listener.listen_vad()  # type: ignore[attr-defined]
            except Exception as exc:
                self._append_output(f"[Mic error] {exc}")
                self._set_status("Ready (Alt+Space)")
                return
            if text:
                self._process_prompt(text)
            else:
                self._set_status("Ready (Alt+Space)")

        threading.Thread(target=_worker, daemon=True).start()

    def _process_prompt(self, prompt: str) -> None:
        self._append_output(f"You: {prompt}")

        def _worker() -> None:
            self._set_status("Thinking...")
            try:
                result = self.brain.chat(prompt, self.schemas, self.registry.execute)
                for tc in result.tool_calls:
                    self._append_output(f"  [tool] {tc.name}({tc.arguments})")
                self._append_output(f"JARVIS: {result.text}\n")
                if self.voice_speaker is not None:
                    self._set_status("Speaking...")
                    self.voice_speaker.speak(result.text)  # type: ignore[attr-defined]
            except Exception as exc:
                self._append_output(f"[Error] {exc}\n")
            finally:
                self._set_status("Ready (Alt+Space)")

        threading.Thread(target=_worker, daemon=True).start()

    def _start_tray(self) -> None:
        import pystray

        menu = pystray.Menu(
            pystray.MenuItem("Show / Hide (Alt+Space)", lambda _i, _item: self.root.after(0, self.toggle_visibility)),
            pystray.MenuItem("Voice Command", lambda _i, _item: self.root.after(0, self._on_mic)),
            pystray.MenuItem("Reset Memory", lambda _i, _item: self.brain.reset()),
            pystray.MenuItem("Exit", lambda _i, _item: self.root.after(0, self.quit)),
        )
        self._tray = pystray.Icon("JARVIS", _create_tray_icon_image(), "JARVIS AI", menu)
        threading.Thread(target=self._tray.run, daemon=True).start()

    def quit(self) -> None:
        self._hotkey.stop()
        if self._tray is not None:
            self._tray.stop()
        self.root.destroy()

    def run(self) -> None:
        self._hotkey.start()
        self._start_tray()
        self.show()
        self.root.mainloop()
