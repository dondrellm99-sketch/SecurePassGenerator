"""Tkinter desktop window for the password generator. Run with: python app.py

A quiet, flat engineering utility supporting dual toggleable themes (Black +
Forest Green and Crisp Swiss), live policy validation/regeneration, and
restrained Tkinter motion that respects the persisted `reduced_motion` setting.
"""

from __future__ import annotations

import ctypes
import math
import re
import time
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import font as tkfont
from tkinter import messagebox, ttk
from typing import Any, Callable

import generator
import settings
import wordlist

MASK_CHARACTER = "\u2022"
OPTION_FLAGS = (
    "uppercase",
    "lowercase",
    "digits",
    "symbols",
    "exclude_ambiguous",
    "require_each",
    "allow_repeats",
)
GENERATION_KEYS = frozenset(OPTION_FLAGS) | {
    "length",
    "custom_symbols",
    "quantity",
    "pin_length",
    "passphrase_words",
    "passphrase_separator",
    "passphrase_capitalize",
}
MODE_CHOICES = (("password", "Password"), ("passphrase", "Passphrase"), ("pin", "PIN"))
SEPARATOR_CHOICES = tuple((name, name.capitalize()) for name in generator.SEPARATORS)
PIN_CHOICES = tuple((str(length), str(length)) for length in generator.PIN_LENGTHS)
# Below this tallest possible window, the layout tightens so it all fits.
SHORT_SCREEN = 700
PIN_WARNING = "For systems that lock out repeated guesses. Not a password substitute."


# -- Themes & Typography -----------------------------------------------------


@dataclass(frozen=True)
class Theme:
    """Flat surface, hairline border, and restrained accent tokens."""

    name: str
    label: str
    bg: str
    surface: str
    surface_alt: str
    border: str
    divider: str
    text: str
    muted: str
    dim: str
    accent: str
    accent_hover: str
    accent_pressed: str
    accent_soft: str
    accent_text: str
    warn: str
    danger: str
    strong: str
    mono_ui: bool

    def strength_color(self, label: str) -> str:
        """Return the semantic color for a strength tier ('weak', 'fair', 'strong')."""
        if label == "weak":
            return self.danger
        if label == "fair":
            return self.warn
        if label == "strong":
            return self.strong
        return self.dim


THEMES: dict[str, Theme] = {
    "forest": Theme(
        name="forest",
        label="Forest",
        bg="#050605",
        surface="#0B0D0C",
        surface_alt="#111512",
        border="#1E2B23",
        divider="#16201A",
        text="#F2F5F3",
        muted="#8A9990",
        dim="#5E6D64",
        accent="#2E8B57",
        accent_hover="#39A368",
        accent_pressed="#236B43",
        accent_soft="#13261B",
        accent_text="#F2F5F3",
        warn="#C48A2A",
        danger="#C44545",
        strong="#2E8B57",
        mono_ui=True,
    ),
    "swiss": Theme(
        name="swiss",
        label="Swiss",
        bg="#F6F6F4",
        surface="#FFFFFF",
        surface_alt="#F6F6F4",
        border="#141414",
        divider="#DFDFD8",
        text="#141414",
        muted="#555555",
        dim="#767670",
        accent="#D61F26",
        accent_hover="#B8181E",
        accent_pressed="#961318",
        accent_soft="#ECECE8",
        accent_text="#FFFFFF",
        warn="#B45309",
        danger="#B91C1C",
        strong="#1A7F37",
        mono_ui=False,
    ),
}


@dataclass(frozen=True)
class FontSet:
    """Platform-resolved typography tokens."""

    title: tuple[str, int, str]
    label: tuple[str, int, str]
    section: tuple[str, int, str]
    vault: tuple[str, int, str]
    mono: tuple[str, int, str]
    button: tuple[str, int, str]
    small: tuple[str, int, str]


def _pick_family(available: set[str], candidates: tuple[str, ...], fallback: str) -> str:
    for name in candidates:
        if name in available:
            return name
    return fallback


def build_fonts(root: tk.Tk, theme: Theme) -> FontSet:
    """Resolve clean monospace and sans-serif fonts available on this OS."""
    try:
        available = set(tkfont.families(root))
    except tk.TclError:
        available = set()
    mono = _pick_family(
        available,
        (
            "JetBrains Mono",
            "SF Mono",
            "Menlo",
            "Cascadia Mono",
            "Consolas",
            "DejaVu Sans Mono",
            "Courier New",
        ),
        "TkFixedFont",
    )
    sans = _pick_family(
        available,
        (
            "Helvetica Neue",
            "SF Pro Text",
            "Inter",
            "Segoe UI",
            "Helvetica",
            "DejaVu Sans",
            "Liberation Sans",
            "Arial",
        ),
        "TkDefaultFont",
    )
    ui = mono if theme.mono_ui else sans
    return FontSet(
        title=(ui, 12, "bold"),
        label=(sans, 10, "normal"),
        section=(ui, 9, "bold"),
        vault=(mono, 15, "bold"),
        mono=(mono, 10, "normal"),
        button=(ui, 10, "bold"),
        small=(ui, 9, "normal"),
    )


# -- Restrained Motion Engine ------------------------------------------------


def ease_in_out_cubic(t: float) -> float:
    """Smooth slow-in, slow-out cubic curve."""
    if t < 0.5:
        return 4.0 * t * t * t
    return 1.0 - ((-2.0 * t + 2.0) ** 3) / 2.0


def damped_shake(t: float, cycles: float = 3.0, decay: float = 5.0) -> float:
    """Subtle decaying horizontal oscillation returning cleanly to 0."""
    if t >= 1.0:
        return 0.0
    return math.exp(-decay * t) * math.sin(2.0 * math.pi * cycles * t)


class Animator:
    """Channel-keyed after() scheduler with cancellation and reduced-motion bypass."""

    FRAME_MS = 16

    def __init__(self, root: tk.Tk, is_reduced_motion: Callable[[], bool]):
        self.root = root
        self._is_reduced_motion = is_reduced_motion
        self._jobs: dict[str, str] = {}
        self._timers: dict[str, str] = {}
        self._closed = False

    def cancel(self, key: str) -> None:
        job = self._jobs.pop(key, None)
        if job is not None:
            try:
                self.root.after_cancel(job)
            except tk.TclError:
                pass

    def cancel_timer(self, key: str) -> None:
        job = self._timers.pop(key, None)
        if job is not None:
            try:
                self.root.after_cancel(job)
            except tk.TclError:
                pass

    def delay(self, key: str, ms: int, callback: Callable[[], None]) -> None:
        self.cancel_timer(key)
        if self._closed:
            return

        def run() -> None:
            self._timers.pop(key, None)
            if self._closed:
                return
            try:
                callback()
            except tk.TclError:
                pass

        try:
            self._timers[key] = self.root.after(max(0, ms), run)
        except tk.TclError:
            pass

    def animate(
        self,
        key: str,
        duration_ms: int,
        step: Callable[[float], None],
        on_done: Callable[[], None] | None = None,
        easing: Callable[[float], float] = ease_in_out_cubic,
    ) -> None:
        self.cancel(key)
        if self._closed:
            return
        if duration_ms <= 0 or self._is_reduced_motion():
            try:
                step(1.0)
                if on_done is not None:
                    on_done()
            except tk.TclError:
                pass
            return

        start = time.perf_counter()
        duration_s = duration_ms / 1000.0

        def tick() -> None:
            self._jobs.pop(key, None)
            if self._closed:
                return
            raw = min(1.0, max(0.0, (time.perf_counter() - start) / duration_s))
            try:
                step(easing(raw) if raw < 1.0 else 1.0)
            except tk.TclError:
                return
            if raw < 1.0:
                try:
                    self._jobs[key] = self.root.after(self.FRAME_MS, tick)
                except tk.TclError:
                    return
            elif on_done is not None:
                try:
                    on_done()
                except tk.TclError:
                    pass

        tick()

    def cancel_all(self) -> None:
        self._closed = True
        for key in list(self._jobs):
            self.cancel(key)
        for key in list(self._timers):
            self.cancel_timer(key)


# -- macOS Native Clipboard Bridge -------------------------------------------
# On macOS the clipboard is used through the system, not through Tk. A Tk app in
# the background can report its own old copy after another program has replaced
# it (so auto-clear would wipe the newer content), its writes may not reach the
# clipboard, and a clear made while quitting does not stick.


def _send(receiver: Any, selector: bytes, *arguments: Any) -> Any:
    """Send an Objective-C message and return the result."""
    objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
    for function in (objc.objc_getClass, objc.sel_registerName):
        function.argtypes, function.restype = [ctypes.c_char_p], ctypes.c_void_p
    if isinstance(receiver, bytes):
        receiver = objc.objc_getClass(receiver)
    kinds = [
        ctypes.c_char_p if isinstance(argument, bytes) else ctypes.c_void_p
        for argument in arguments
    ]
    prototype = ctypes.CFUNCTYPE(
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, *kinds
    )
    call = prototype(("objc_msgSend", objc))
    return call(receiver, objc.sel_registerName(selector), *arguments)


def _ns_string(text: str) -> Any:
    return _send(b"NSString", b"stringWithUTF8String:", text.encode("utf-8"))


def read_mac_clipboard() -> str | None:
    pasteboard = _send(b"NSPasteboard", b"generalPasteboard")
    text = _send(pasteboard, b"stringForType:", _ns_string("public.utf8-plain-text"))
    if not text:
        return None
    return ctypes.string_at(_send(text, b"UTF8String")).decode("utf-8")


def write_mac_clipboard(text: str | None) -> None:
    pasteboard = _send(b"NSPasteboard", b"generalPasteboard")
    _send(pasteboard, b"clearContents")
    if text is not None:
        _send(
            pasteboard,
            b"setString:forType:",
            _ns_string(text),
            _ns_string("public.utf8-plain-text"),
        )


# -- Quiet Flat Controls (Cross-Platform Color Fidelity) ---------------------


class FlatButton(tk.Canvas):
    """Flat 1px-bordered button with ttk-compatible .state() and short text swap."""

    def __init__(
        self,
        parent: tk.Misc,
        animator: Animator,
        text: str,
        command: Callable[[], None],
        variant: str = "secondary",
        width: int = 96,
        height: int = 34,
        surface_key: str = "surface",
        on_disabled_click: Callable[[], None] | None = None,
    ):
        super().__init__(
            parent,
            width=width,
            height=height,
            highlightthickness=0,
            borderwidth=0,
            takefocus=True,
            cursor="hand2",
        )
        self._animator = animator
        self._text = text
        self._base_text = text
        self._command = command
        self._on_disabled_click = on_disabled_click
        self._variant = variant
        self._surface_key = surface_key
        self._theme = THEMES["forest"]
        self._fonts = build_fonts(self.winfo_toplevel(), self._theme)
        self._disabled = False
        self._hovered = False
        self._pressed = False
        self._focused = False
        self._confirming = False
        self._uid = f"btn_{id(self)}"

        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<FocusIn>", lambda _e: self._set_focus(True))
        self.bind("<FocusOut>", lambda _e: self._set_focus(False))
        self.bind("<KeyPress-space>", self._on_key)
        self.bind("<KeyPress-Return>", self._on_key)

    def state(self, statespec: list[str] | tuple[str, ...] | None = None) -> tuple[str, ...]:
        if statespec is not None:
            for item in statespec:
                if item == "disabled":
                    self.set_disabled(True)
                elif item == "!disabled":
                    self.set_disabled(False)
        return ("disabled",) if self._disabled else ()

    def set_disabled(self, disabled: bool) -> None:
        if self._disabled != disabled:
            self._disabled = disabled
            self._pressed = False
            self.configure(cursor="arrow" if disabled else "hand2")
            self._redraw()

    def set_variant(self, variant: str) -> None:
        if variant != self._variant:
            self._variant = variant
            self._redraw()

    def set_text(self, text: str) -> None:
        self._base_text = text
        if not self._confirming:
            self._text = text
            self._redraw()

    def flash_state(self, confirm_text: str, duration_ms: int = 1200) -> None:
        """Short, crisp label swap (e.g., Copy -> Copied) with clean revert."""
        self._confirming = True
        self._text = confirm_text
        self._redraw()

        def revert() -> None:
            self._confirming = False
            self._text = self._base_text
            self._redraw()

        self._animator.delay(f"{self._uid}_swap", duration_ms, revert)

    def apply_theme(self, theme: Theme, fonts: FontSet) -> None:
        self._theme = theme
        self._fonts = fonts
        self.configure(bg=getattr(theme, self._surface_key))
        self._redraw()

    def _on_enter(self, _e: tk.Event) -> None:
        if not self._disabled:
            self._hovered = True
            self._redraw()

    def _on_leave(self, _e: tk.Event) -> None:
        self._hovered = False
        self._pressed = False
        self._redraw()

    def _on_press(self, _e: tk.Event) -> None:
        if self._disabled:
            if self._on_disabled_click is not None:
                self._on_disabled_click()
            return
        self._pressed = True
        self._redraw()

    def _on_release(self, event: tk.Event) -> None:
        if self._disabled:
            return
        was_pressed = self._pressed
        self._pressed = False
        self._redraw()
        if was_pressed and 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height():
            self._command()

    def _set_focus(self, focused: bool) -> None:
        self._focused = focused
        self._redraw()

    def _on_key(self, _e: tk.Event) -> str:
        if self._disabled:
            if self._on_disabled_click is not None:
                self._on_disabled_click()
        else:
            self._command()
        return "break"

    def _redraw(self) -> None:
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 4 or h < 4:
            return
        self.delete("all")
        t = self._theme

        if self._disabled:
            fill = getattr(t, self._surface_key)
            outline = t.divider
            fg = t.dim
        elif self._variant == "primary":
            fill = (
                t.accent_pressed
                if self._pressed
                else (t.accent_hover if self._hovered else t.accent)
            )
            outline = t.text if self._focused else fill
            fg = t.accent_text
        elif self._variant == "selected":
            fill = t.accent_soft
            outline = t.text if self._focused else t.accent
            fg = t.text
        elif self._variant == "ghost":
            fill = (
                t.surface_alt
                if self._pressed
                else (t.accent_soft if self._hovered else getattr(t, self._surface_key))
            )
            outline = t.accent if self._focused else t.border
            fg = t.text if (self._hovered or self._confirming) else t.muted
        else:
            fill = (
                t.surface_alt
                if self._pressed
                else (t.accent_soft if self._hovered else t.surface)
            )
            outline = t.accent if self._focused else t.border
            fg = t.text

        self.create_rectangle(
            0, 0, w - 1, h - 1, fill=fill, outline=outline, width=1, tags=("btn_bg",)
        )
        font = self._fonts.small if h <= 28 else self._fonts.button
        self.create_text(
            w / 2.0, h / 2.0, text=self._text, fill=fg, font=font, tags=("btn_label",)
        )


class FlatCheckbox(tk.Canvas):
    """Quiet, aligned flat checkbox bound bidirectionally to a tk.BooleanVar."""

    def __init__(
        self,
        parent: tk.Misc,
        variable: tk.BooleanVar,
        text: str,
        height: int = 28,
        width: int = 190,
        surface_key: str = "surface",
    ):
        super().__init__(
            parent,
            width=width,
            height=height,
            highlightthickness=0,
            borderwidth=0,
            cursor="hand2",
            takefocus=True,
        )
        self._var = variable
        self._text = text
        self._surface_key = surface_key
        self._theme = THEMES["forest"]
        self._fonts = build_fonts(self.winfo_toplevel(), self._theme)
        self._hovered = False
        self._pressed = False
        self._focused = False

        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<KeyPress-space>", self._toggle)
        self.bind("<KeyPress-Return>", self._toggle)
        self.bind("<FocusIn>", lambda _e: self._set_focus(True))
        self.bind("<FocusOut>", lambda _e: self._set_focus(False))
        variable.trace_add("write", lambda *_: self._redraw())

    def apply_theme(self, theme: Theme, fonts: FontSet) -> None:
        self._theme = theme
        self._fonts = fonts
        self.configure(bg=getattr(theme, self._surface_key))
        self._redraw()

    def _on_enter(self, _e: tk.Event) -> None:
        self._hovered = True
        self._redraw()

    def _on_leave(self, _e: tk.Event) -> None:
        self._hovered = False
        self._pressed = False
        self._redraw()

    def _on_press(self, _e: tk.Event) -> None:
        self._pressed = True

    def _on_release(self, event: tk.Event) -> None:
        was_pressed = self._pressed
        self._pressed = False
        if was_pressed and 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height():
            self._var.set(not self._var.get())

    def _toggle(self, _e: tk.Event | None = None) -> str:
        self._var.set(not self._var.get())
        return "break"

    def _set_focus(self, focused: bool) -> None:
        self._focused = focused
        self._redraw()

    def _redraw(self) -> None:
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 20 or h < 14:
            return
        self.delete("all")
        t = self._theme
        checked = bool(self._var.get())
        cy = h / 2.0

        if self._hovered:
            self.create_rectangle(
                0, 0, w - 1, h - 1, fill=t.accent_soft, outline="", tags=("cb_hover",)
            )

        bx1, by1 = 4, round(cy - 7)
        bx2, by2 = bx1 + 14, by1 + 14
        unchecked_bg = t.surface if self._surface_key == "surface_alt" else t.surface_alt
        box_fill = t.accent if checked else unchecked_bg
        box_outline = t.accent if (checked or self._focused) else t.border
        self.create_rectangle(
            bx1, by1, bx2, by2, fill=box_fill, outline=box_outline, width=1, tags=("cb_box",)
        )

        if checked:
            self.create_line(
                bx1 + 3.2,
                by1 + 7.2,
                bx1 + 6.0,
                by1 + 10.2,
                bx1 + 11.0,
                by1 + 4.2,
                fill=t.accent_text,
                width=1.8,
                capstyle=tk.PROJECTING,
                joinstyle=tk.MITER,
                tags=("cb_check",),
            )

        self.create_text(
            bx2 + 9,
            cy,
            text=self._text,
            fill=t.text if checked else t.muted,
            font=self._fonts.label,
            anchor="w",
            tags=("cb_label",),
        )


class FlatSlider(tk.Canvas):
    """Minimalist flat hairline slider for password length."""

    def __init__(
        self,
        parent: tk.Misc,
        low: int,
        high: int,
        on_change: Callable[[int], None],
    ):
        super().__init__(
            parent,
            width=180,
            height=24,
            highlightthickness=0,
            borderwidth=0,
            cursor="hand2",
            takefocus=True,
        )
        self._low = low
        self._high = high
        self._value = 16
        self._on_change = on_change
        self._theme = THEMES["forest"]
        self._dragging = False
        self._focused = False
        self._pad = 8

        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Left>", lambda _e: self._step(-1))
        self.bind("<Right>", lambda _e: self._step(1))
        self.bind("<FocusIn>", lambda _e: self._set_focus(True))
        self.bind("<FocusOut>", lambda _e: self._set_focus(False))

    def apply_theme(self, theme: Theme, _fonts: FontSet | None = None) -> None:
        self._theme = theme
        self.configure(bg=theme.surface)
        self._redraw()

    def set(self, value: int) -> None:
        clamped = max(self._low, min(self._high, int(value)))
        if clamped != self._value:
            self._value = clamped
            self._redraw()

    def _x_to_value(self, x: float) -> int:
        span = max(1, self.winfo_width() - 2 * self._pad)
        ratio = max(0.0, min(1.0, (x - self._pad) / span))
        return round(self._low + ratio * (self._high - self._low))

    def _value_to_x(self, value: float) -> float:
        span = max(1, self.winfo_width() - 2 * self._pad)
        ratio = (value - self._low) / max(1, self._high - self._low)
        return self._pad + ratio * span

    def _step(self, delta: int) -> str:
        nxt = max(self._low, min(self._high, self._value + delta))
        if nxt != self._value:
            self._value = nxt
            self._redraw()
            self._on_change(nxt)
        return "break"

    def _set_focus(self, focused: bool) -> None:
        self._focused = focused
        self._redraw()

    def _on_press(self, event: tk.Event) -> None:
        self.focus_set()
        self._dragging = True
        self._update_from_x(event.x)

    def _on_drag(self, event: tk.Event) -> None:
        if self._dragging:
            self._update_from_x(event.x)

    def _on_release(self, _e: tk.Event) -> None:
        self._dragging = False
        self._redraw()

    def _update_from_x(self, x: float) -> None:
        val = self._x_to_value(x)
        if val != self._value:
            self._value = val
            self._redraw()
            self._on_change(val)

    def _redraw(self) -> None:
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 24 or h < 10:
            return
        self.delete("all")
        t = self._theme
        cy = h / 2.0
        x1, x2 = self._pad, w - self._pad
        tx = self._value_to_x(self._value)

        self.create_line(x1, cy, x2, cy, fill=t.border, width=2, tags=("slider_track",))
        if tx > x1:
            self.create_line(x1, cy, tx, cy, fill=t.accent, width=2, tags=("slider_fill",))

        r = 5
        self.create_rectangle(
            tx - r,
            cy - r,
            tx + r,
            cy + r,
            fill=t.accent_pressed if self._dragging else (t.accent_soft if self._focused else t.surface),
            outline=t.accent,
            width=1.5,
            tags=("slider_thumb",),
        )


class FlatStrengthBar(tk.Canvas):
    """3px flat entropy indicator bar."""

    def __init__(self, parent: tk.Misc):
        super().__init__(parent, width=180, height=3, highlightthickness=0, borderwidth=0)
        self._theme = THEMES["forest"]
        self._ratio = 0.0
        self._tone = "strong"
        self.bind("<Configure>", lambda _e: self._redraw())

    def apply_theme(self, theme: Theme, _fonts: FontSet | None = None) -> None:
        self._theme = theme
        self.configure(bg=theme.surface_alt)
        self._redraw()

    def set_level(self, ratio: float, tone: str) -> None:
        self._ratio = max(0.0, min(1.0, ratio))
        self._tone = tone
        self._redraw()

    def _redraw(self) -> None:
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 8 or h < 2:
            return
        self.delete("all")
        t = self._theme
        self.create_rectangle(0, 0, w, h, fill=t.divider, outline="", tags=("bar_track",))
        fill_w = round(w * self._ratio)
        if fill_w > 0:
            color = t.strength_color(self._tone)
            self.create_rectangle(0, 0, fill_w, h, fill=color, outline="", tags=("bar_fill",))


class DrawerHeader(tk.Canvas):
    """Flat, clickable section trigger for the expandable Advanced policy drawer."""

    def __init__(self, parent: tk.Misc, on_toggle: Callable[[], None]):
        super().__init__(
            parent,
            width=260,
            height=36,
            highlightthickness=0,
            borderwidth=0,
            cursor="hand2",
            takefocus=True,
        )
        self._on_toggle = on_toggle
        self._theme = THEMES["forest"]
        self._fonts = build_fonts(self.winfo_toplevel(), self._theme)
        self._expanded = False
        self._hovered = False
        self._pressed = False
        self._focused = False
        self._summary = ""

        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<KeyPress-space>", self._on_key)
        self.bind("<KeyPress-Return>", self._on_key)
        self.bind("<FocusIn>", lambda _e: self._set_focus(True))
        self.bind("<FocusOut>", lambda _e: self._set_focus(False))

    def apply_theme(self, theme: Theme, fonts: FontSet) -> None:
        self._theme = theme
        self._fonts = fonts
        self.configure(bg=theme.surface)
        self._redraw()

    def set_expanded(self, expanded: bool) -> None:
        self._expanded = expanded
        self._redraw()

    def set_summary(self, text: str) -> None:
        if text != self._summary:
            self._summary = text
            self._redraw()

    def _on_enter(self, _e: tk.Event) -> None:
        self._hovered = True
        self._redraw()

    def _on_leave(self, _e: tk.Event) -> None:
        self._hovered = False
        self._pressed = False
        self._redraw()

    def _on_press(self, _e: tk.Event) -> None:
        self._pressed = True

    def _on_release(self, event: tk.Event) -> None:
        was_pressed = self._pressed
        self._pressed = False
        if was_pressed and 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height():
            self._on_toggle()

    def _on_key(self, _e: tk.Event) -> str:
        self._on_toggle()
        return "break"

    def _set_focus(self, focused: bool) -> None:
        self._focused = focused
        self._redraw()

    def _redraw(self) -> None:
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 40 or h < 16:
            return
        self.delete("all")
        t = self._theme
        cy = h / 2.0

        fill = t.accent_soft if self._hovered else (t.surface_alt if self._expanded else t.surface)
        outline = t.accent if self._focused else ""
        self.create_rectangle(
            0, 0, w - 1, h - 1, fill=fill, outline=outline, width=1 if outline else 0, tags=("drawer_bg",)
        )

        # Crisp '+' or '-' indicator
        glyph = "\u2212" if self._expanded else "+"
        self.create_text(
            14,
            cy,
            text=glyph,
            fill=t.accent if self._expanded else t.text,
            font=self._fonts.button,
            anchor="w",
            tags=("drawer_glyph",),
        )
        title = "ADVANCED POLICY" if t.mono_ui else "Advanced Policy"
        self.create_text(
            32,
            cy,
            text=title,
            fill=t.text,
            font=self._fonts.section,
            anchor="w",
            tags=("drawer_title",),
        )
        if self._summary and not self._expanded:
            self.create_text(
                w - 14,
                cy,
                text=self._summary,
                fill=t.dim,
                font=self._fonts.small,
                anchor="e",
                tags=("drawer_summary",),
            )


# -- Main Application --------------------------------------------------------


class PasswordGeneratorApp:
    """Main desktop window: focal password vault, flat controls, expandable policy drawer."""

    def __init__(self, root: tk.Tk, settings_file: Path | str | None = None):
        self.root = root
        self.settings_file = Path(settings_file) if settings_file is not None else None
        self.windowing = root.tk.call("tk", "windowingsystem")
        saved = settings.load_settings(self.settings_file)

        self.vars: dict[str, tk.Variable] = {}
        for name, default in settings.DEFAULTS.items():
            if isinstance(default, bool):
                self.vars[name] = tk.BooleanVar(root, value=saved[name])
            else:
                self.vars[name] = tk.StringVar(root, value=str(saved[name]))

        # Last valid numeric values (so half-typed boxes never corrupt saved settings).
        self.numbers: dict[str, int] = {name: saved[name] for name in settings.LIMITS}
        self.strength = tk.StringVar(root)
        self.message = tk.StringVar(root)
        self.status = tk.StringVar(root)
        self.entries: list[tk.Entry] = []

        # Clipboard auto-clear tracking (in-memory only; never persisted to disk).
        self._copied: str | None = None
        self._clear_job: str | None = None
        self._clear_deadline: float | None = None

        # Drawer & live-regeneration state
        self._drawer_open = False
        self._height_before_drawer: int | None = None
        self._last_problem: str | None = None
        self._last_gen_signature: tuple[generator.Options, int] | None = None
        self._ready = False
        self._batch_rows: list[tuple[tk.Frame, tk.Label, tk.Entry, FlatButton]] = []

        self.theme: Theme = THEMES[settings.normalize_theme(saved.get("theme"))]
        self.fonts: FontSet = build_fonts(root, self.theme)
        self.animator = Animator(root, lambda: bool(self.vars["reduced_motion"].get()))
        self._style = ttk.Style(root)
        try:
            self._style.theme_use("clam")
        except tk.TclError:
            pass

        root.title("Password Generator")
        root.minsize(540, 440)

        # A damaged wordlist only disables passphrase mode, with the reason shown.
        self.words: tuple[str, ...] = ()
        self.wordlist_problem: str | None = None
        try:
            self.words = wordlist.load_words()
        except wordlist.WordlistError as error:
            self.wordlist_problem = str(error)

        # Widgets that only need the card colors, collected for apply_theme.
        self._surface_frames: list[tk.Frame] = []
        self._field_labels: list[tk.Label] = []
        self._extra_buttons: list[FlatButton] = []
        self._segments: dict[str, dict[str, FlatButton]] = {}

        # Screens too short for the whole window (768 pixels high, say) get smaller
        # spacing and no shortcut hints, so Advanced Policy is not cut off.
        # Both are asked: Windows can report a generous maximum before the window
        # is shown, and the screen height alone misses a tall taskbar or Dock.
        room = min(root.maxsize()[1], root.winfo_screenheight() - 80)
        self.compact = room < SHORT_SCREEN

        self._build_widgets()
        self._apply_theme()

        for name, variable in self.vars.items():
            if name == "theme":
                variable.trace_add("write", lambda *_: self._on_theme_var())
            elif name == "reduced_motion":
                variable.trace_add("write", lambda *_: self._on_motion_var())
            elif name == "show_passwords":
                variable.trace_add("write", lambda *_: self.apply_mask())
            elif name == "mode":
                variable.trace_add("write", lambda *_: self._on_mode_changed())
            else:
                variable.trace_add(
                    "write",
                    lambda *_args, key=name: self._on_setting_changed(key),
                )

        self._show_mode_widgets()
        self.refresh()
        self._ready = True
        if not self.problem():
            self.generate()

        self._bind_shortcuts()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Destroy>", self._on_root_destroy, add="+")
        if self.windowing == "aqua":
            root.createcommand("tk::mac::Quit", self.close)

    @property
    def mode(self) -> str:
        """Return "password", "passphrase" or "pin"."""
        mode = str(self.vars["mode"].get())
        return mode if mode in settings.MODES else "password"

    # -- Layout Construction -------------------------------------------------

    def _wrapping_label(self, parent: tk.Misc) -> tk.Label:
        """Return a label that fits its column and wraps its `full_text`."""
        # width=1 lets the column, not the text, decide how wide the label is.
        label = tk.Label(
            parent, width=1, anchor="w", justify="left", borderwidth=0, padx=0
        )
        label.full_text = ""  # type: ignore[attr-defined]
        label.bind("<Configure>", lambda _e: self._wrap(label))
        return label

    def _wrap(self, label: tk.Label) -> None:
        """Break the label's text after a space, hyphen or period where possible."""
        width = label.winfo_width() - 4
        if width < 50:
            # Not laid out yet. Guess the width at the window's default size, so
            # the window opens at its final height. macOS Tk can draw a window
            # wrongly if it grows just after appearing. <Configure> corrects it.
            width = 400
        font = tkfont.Font(root=self.root, font=label.cget("font"))
        lines = [""]
        for piece in re.split(r"(?<=[ .\-])", label.full_text):  # type: ignore[attr-defined]
            if lines[-1] and font.measure(lines[-1] + piece) > width:
                lines.append("")
            lines[-1] += piece
        wrapped = "\n".join(lines)
        # wraplength breaks text that has nowhere better (the "none" separator).
        if label.cget("text") != wrapped or int(str(label.cget("wraplength"))) != width:
            label.configure(text=wrapped, wraplength=width)
            self._schedule_fit()

    def _schedule_fit(self) -> None:
        """Fit the window once layout has settled, after the content has grown."""
        if self._ready:
            self.animator.delay("fit_window", 30, self._fit_window)

    def _frame(self, parent: tk.Misc) -> tk.Frame:
        """Return a borderless frame that follows the card color."""
        frame = tk.Frame(parent, highlightthickness=0, borderwidth=0)
        self._surface_frames.append(frame)
        return frame

    def _field_label(self, parent: tk.Misc, text: str) -> tk.Label:
        label = tk.Label(parent, text=text)
        self._field_labels.append(label)
        return label

    def _segmented(
        self,
        parent: tk.Misc,
        name: str,
        choices: tuple[tuple[str, str], ...],
        width: int,
    ) -> tk.Frame:
        """Return a row of buttons that each set one value of a setting."""
        row = self._frame(parent)
        buttons: dict[str, FlatButton] = {}
        for value, label in choices:
            button = FlatButton(
                row,
                animator=self.animator,
                text=label,
                command=lambda v=value: self.vars[name].set(v),
                variant="ghost",
                width=width,
                height=26,
            )
            button.pack(side="left", padx=(0, 4))
            buttons[value] = button
            self._extra_buttons.append(button)
        self._segments[name] = buttons
        return row

    def _build_widgets(self) -> None:
        self.main = tk.Frame(self.root, padx=18, pady=6 if self.compact else 14, highlightthickness=0, borderwidth=0)
        self.main.pack(fill="both", expand=True)
        self.main.columnconfigure(0, minsize=524, weight=1)

        gap = 6 if self.compact else 10
        self._build_header(self.main).grid(row=0, column=0, sticky="ew", pady=(0, gap + 2))
        self._build_vault(self.main).grid(row=1, column=0, sticky="ew", pady=(0, gap))
        self._build_controls(self.main).grid(row=2, column=0, sticky="ew", pady=(0, gap))
        self._build_drawer(self.main).grid(row=3, column=0, sticky="ew", pady=(0, gap))
        self._build_footer(self.main).grid(row=4, column=0, sticky="ew")

    def _build_header(self, parent: tk.Misc) -> tk.Frame:
        bar = tk.Frame(parent, highlightthickness=0, borderwidth=0)
        bar.columnconfigure(1, weight=1)
        self._header_bar = bar

        self._title_label = tk.Label(bar, text="Password Generator")
        self._title_label.grid(row=0, column=0, sticky="w")

        right = tk.Frame(bar, highlightthickness=0, borderwidth=0)
        right.grid(row=0, column=2, sticky="e")
        self._header_right = right

        self.motion_button = FlatButton(
            right,
            animator=self.animator,
            text="Motion",
            command=self.toggle_reduced_motion,
            variant="ghost",
            width=76,
            height=26,
            surface_key="bg",
        )
        self.motion_button.pack(side="left", padx=(0, 6))

        self.theme_button = FlatButton(
            right,
            animator=self.animator,
            text="Forest",
            command=self.toggle_theme,
            variant="ghost",
            width=80,
            height=26,
            surface_key="bg",
        )
        self.theme_button.pack(side="left")
        return bar

    def _build_vault(self, parent: tk.Misc) -> tk.Frame:
        card = tk.Frame(parent, padx=14, pady=8 if self.compact else 12, highlightthickness=1, borderwidth=0)
        card.columnconfigure(0, weight=1)
        self._vault_card = card

        # Row 0: Mode selector + clean single entropy readout
        meta = tk.Frame(card, highlightthickness=0, borderwidth=0)
        meta.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        meta.columnconfigure(1, weight=1)
        self._vault_meta = meta

        selector = self._segmented(meta, "mode", MODE_CHOICES, width=88)
        selector.grid(row=0, column=0, sticky="w")

        self._entropy_label = tk.Label(meta, text="")
        self._entropy_label.grid(row=0, column=2, sticky="e")

        # Row 1: Monospace password field + Reveal toggle
        well = tk.Frame(card, padx=10, pady=8, highlightthickness=1, borderwidth=0)
        well.grid(row=1, column=0, sticky="ew")
        well.columnconfigure(0, weight=1)
        self._password_well = well

        self.vault_entry = tk.Entry(
            well,
            borderwidth=0,
            highlightthickness=0,
            relief="flat",
            exportselection=False,
        )
        self.vault_entry.configure(state="readonly")
        self.vault_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        # A shown passphrase takes this place, on as many lines as it needs.
        self._vault_wrap = self._wrapping_label(well)
        self._vault_wrap.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self._vault_wrap.grid_remove()
        self._wraps = [(self.vault_entry, self._vault_wrap)]

        self.reveal_button = FlatButton(
            well,
            animator=self.animator,
            text="Hide",
            command=self.toggle_reveal,
            variant="ghost",
            width=58,
            height=26,
            surface_key="surface_alt",
        )
        self.reveal_button.grid(row=0, column=1, sticky="e")

        # Row 2: 3px flat entropy bar
        self.strength_bar = FlatStrengthBar(card)
        self.strength_bar.grid(row=2, column=0, sticky="ew", pady=(6, 10))

        # Row 3: PIN warning and guessing times (PIN and passphrase modes)
        self._notes = self._frame(card)
        self._notes.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        self._warning_label = tk.Label(
            self._notes, text=PIN_WARNING, anchor="w", justify="left", wraplength=470
        )
        self._warning_label.pack(fill="x")
        self._crack_label = tk.Label(
            self._notes, anchor="w", justify="left", wraplength=490
        )
        self._crack_label.pack(fill="x")
        self._notes.grid_remove()

        # Row 4: Inline error banner (hidden unless settings are invalid)
        self._error_slot = tk.Frame(card, highlightthickness=0, borderwidth=0)
        self._error_slot.grid(row=4, column=0, sticky="ew", pady=(0, 8))
        self._error_slot.columnconfigure(0, weight=1)
        self._error_slot.grid_remove()

        self._error_box = tk.Frame(self._error_slot, padx=10, pady=6, highlightthickness=1)
        self._error_box.pack(fill="x", expand=True)
        self._error_label = tk.Label(
            self._error_box,
            textvariable=self.message,
            anchor="w",
            justify="left",
            wraplength=470,
        )
        self._error_label.pack(fill="x", expand=True)

        # Row 5: Primary CTA (Copy) + Secondary (Regenerate)
        actions = tk.Frame(card, highlightthickness=0, borderwidth=0)
        actions.grid(row=5, column=0, sticky="ew")
        actions.columnconfigure(0, weight=3)
        actions.columnconfigure(1, weight=2)
        self._actions_row = actions

        self.copy_button = FlatButton(
            actions,
            animator=self.animator,
            text="Copy",
            command=self.copy_primary,
            variant="primary",
            height=36,
            on_disabled_click=self._on_invalid_action,
        )
        self.copy_button.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.generate_button = FlatButton(
            actions,
            animator=self.animator,
            text="Regenerate",
            command=self.generate,
            variant="secondary",
            height=36,
            on_disabled_click=self._on_invalid_action,
        )
        self.generate_button.grid(row=0, column=1, sticky="ew")

        # Row 6: Scrollable batch output (auto-shown only when quantity > 1)
        self.results_area = self._build_batch_area(card)
        self.results_area.grid(row=6, column=0, sticky="ew", pady=(10, 0))
        self.results_area.grid_remove()
        return card

    def _build_batch_area(self, parent: tk.Misc) -> tk.Frame:
        area = tk.Frame(parent, highlightthickness=0, borderwidth=0)
        area.columnconfigure(0, weight=1)
        area.rowconfigure(0, weight=1)

        self.canvas = tk.Canvas(
            area,
            width=440,
            height=90,
            highlightthickness=1,
            borderwidth=0,
            yscrollincrement=20,
        )
        self.canvas.grid(row=0, column=0, sticky="nsew")

        self._batch_scroll = ttk.Scrollbar(
            area,
            orient="vertical",
            command=self.canvas.yview,
            style="Flat.Vertical.TScrollbar",
        )
        self._batch_scroll.grid(row=0, column=1, sticky="ns")

        def show_position(first: str, last: str) -> None:
            if float(first) <= 0.0 and float(last) >= 1.0:
                self._batch_scroll.grid_remove()
            else:
                self._batch_scroll.grid()
            self._batch_scroll.set(first, last)

        self.canvas.configure(yscrollcommand=show_position)

        self.results = tk.Frame(self.canvas, highlightthickness=0, borderwidth=0)
        self.results.columnconfigure(1, weight=1)
        win_id = self.canvas.create_window(0, 0, window=self.results, anchor="nw")
        self.results.bind(
            "<Configure>",
            lambda event: self.canvas.configure(scrollregion=(0, 0, event.width, event.height)),
        )
        self.canvas.bind(
            "<Configure>",
            lambda event: self.canvas.itemconfigure(win_id, width=event.width),
        )
        return area

    def _build_controls(self, parent: tk.Misc) -> tk.Frame:
        card = tk.Frame(parent, padx=14, pady=8 if self.compact else 12, highlightthickness=1, borderwidth=0)
        card.columnconfigure(0, weight=1)
        self._controls_card = card
        self._panels = {
            "password": self._build_password_panel(card),
            "passphrase": self._build_passphrase_panel(card),
            "pin": self._build_pin_panel(card),
        }
        for panel in self._panels.values():
            panel.grid(row=0, column=0, sticky="ew")
        return card

    def _build_passphrase_panel(self, parent: tk.Misc) -> tk.Frame:
        panel = self._frame(parent)
        panel.columnconfigure(0, weight=1)

        words_row = self._frame(panel)
        words_row.grid(row=0, column=0, sticky="ew")
        words_row.columnconfigure(1, weight=1)
        self._field_label(words_row, "Words").grid(row=0, column=0, sticky="w", padx=(0, 10))
        self.words_slider = FlatSlider(
            words_row,
            generator.MIN_WORDS,
            generator.MAX_WORDS,
            on_change=lambda value: self._on_slider_change("passphrase_words", value),
        )
        self.words_slider.grid(row=0, column=1, sticky="ew", padx=(0, 10))

        stepper = self._frame(words_row)
        stepper.grid(row=0, column=2, sticky="e")
        fewer, more = (
            FlatButton(
                stepper,
                animator=self.animator,
                text=text,
                command=lambda d=delta: self._nudge_number("passphrase_words", d),
                variant="ghost",
                width=26,
                height=26,
            )
            for text, delta in (("\u2212", -1), ("+", 1))
        )
        self._extra_buttons += [fewer, more]
        fewer.pack(side="left")
        self.words_entry = tk.Entry(
            stepper,
            textvariable=self.vars["passphrase_words"],
            width=4,
            justify="center",
            borderwidth=0,
            highlightthickness=1,
        )
        self.words_entry.pack(side="left", padx=4, ipady=3)
        more.pack(side="left")

        self._words_divider = tk.Frame(panel, height=1, highlightthickness=0, borderwidth=0)
        self._words_divider.grid(row=1, column=0, sticky="ew", pady=(10, 8))

        separator_row = self._frame(panel)
        separator_row.grid(row=2, column=0, sticky="ew")
        self._field_label(separator_row, "Separator").pack(side="left", padx=(0, 10))
        self._segmented(
            separator_row, "passphrase_separator", SEPARATOR_CHOICES, width=70
        ).pack(side="left")

        self.capitalize_check = FlatCheckbox(
            panel,
            self.vars["passphrase_capitalize"],  # type: ignore[arg-type]
            "Capitalize each word",
        )
        self.capitalize_check.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        return panel

    def _build_pin_panel(self, parent: tk.Misc) -> tk.Frame:
        panel = self._frame(parent)
        self._field_label(panel, "PIN length").pack(side="left", padx=(0, 10))
        self._segmented(panel, "pin_length", PIN_CHOICES, width=48).pack(side="left")
        return panel

    def _build_password_panel(self, parent: tk.Misc) -> tk.Frame:
        card = self._frame(parent)
        card.columnconfigure(0, weight=1)
        card.columnconfigure(1, weight=1)

        # Length row
        length_row = tk.Frame(card, highlightthickness=0, borderwidth=0)
        length_row.grid(row=0, column=0, columnspan=2, sticky="ew")
        length_row.columnconfigure(1, weight=1)
        self._length_row = length_row

        self._length_label = tk.Label(length_row, text="Length")
        self._length_label.grid(row=0, column=0, sticky="w", padx=(0, 10))

        self.length_slider = FlatSlider(
            length_row,
            generator.MIN_LENGTH,
            generator.MAX_LENGTH,
            on_change=lambda value: self._on_slider_change("length", value),
        )
        self.length_slider.grid(row=0, column=1, sticky="ew", padx=(0, 10))

        stepper = tk.Frame(length_row, highlightthickness=0, borderwidth=0)
        stepper.grid(row=0, column=2, sticky="e")
        self._length_stepper = stepper

        self._len_dec = FlatButton(
            stepper,
            animator=self.animator,
            text="\u2212",
            command=lambda: self._nudge_number("length", -1),
            variant="ghost",
            width=26,
            height=26,
        )
        self._len_dec.pack(side="left")

        self.length_entry = tk.Entry(
            stepper,
            textvariable=self.vars["length"],
            width=4,
            justify="center",
            borderwidth=0,
            highlightthickness=1,
        )
        self.length_entry.pack(side="left", padx=4, ipady=3)

        self._len_inc = FlatButton(
            stepper,
            animator=self.animator,
            text="+",
            command=lambda: self._nudge_number("length", 1),
            variant="ghost",
            width=26,
            height=26,
        )
        self._len_inc.pack(side="left")

        # 1px divider
        self._controls_divider = tk.Frame(card, height=1, highlightthickness=0, borderwidth=0)
        self._controls_divider.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 8))

        # 2x2 character classes
        self.class_checks: dict[str, FlatCheckbox] = {}
        specs = (
            ("uppercase", "Uppercase (A–Z)", 2, 0),
            ("lowercase", "Lowercase (a–z)", 2, 1),
            ("digits", "Digits (0–9)", 3, 0),
            ("symbols", "Symbols (!@#…)", 3, 1),
        )
        for name, label, row, col in specs:
            cb = FlatCheckbox(card, self.vars[name], label)  # type: ignore[arg-type]
            cb.grid(row=row, column=col, sticky="ew", padx=(0, 8) if col == 0 else (8, 0), pady=1)
            self.class_checks[name] = cb

        # Ambiguous characters toggle
        self.ambiguous_check = FlatCheckbox(
            card,
            self.vars["exclude_ambiguous"],  # type: ignore[arg-type]
            "Exclude ambiguous look-alikes (0 O o 1 l I | ` ' \")",
        )
        self.ambiguous_check.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        return card

    def _build_drawer(self, parent: tk.Misc) -> tk.Frame:
        card = tk.Frame(parent, highlightthickness=1, borderwidth=0)
        card.columnconfigure(0, weight=1)
        self._drawer_card = card

        self.drawer_header = DrawerHeader(card, on_toggle=self.toggle_drawer)
        self.drawer_header.grid(row=0, column=0, sticky="ew")

        # Clip container for smooth height expand/collapse
        self._drawer_clip = tk.Frame(card, height=0, highlightthickness=0, borderwidth=0)
        self._drawer_clip.pack_propagate(False)
        self._drawer_clip.grid_propagate(False)
        self._drawer_clip.grid(row=1, column=0, sticky="ew")
        self._drawer_clip.grid_remove()

        content = tk.Frame(self._drawer_clip, padx=14, pady=10, highlightthickness=0, borderwidth=0)
        content.place(x=0, y=0, relwidth=1.0)
        content.columnconfigure(0, weight=1)
        content.columnconfigure(1, weight=1)
        self._drawer_content = content

        self._drawer_divider = tk.Frame(content, height=1, highlightthickness=0, borderwidth=0)
        self._drawer_divider.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))

        # Password-only policy, hidden in the other modes
        policy = tk.Frame(content, highlightthickness=0, borderwidth=0)
        policy.grid(row=1, column=0, columnspan=2, sticky="ew")
        policy.columnconfigure(0, weight=1)
        policy.columnconfigure(1, weight=1)
        self._policy_frame = policy

        # Custom symbols
        self._sym_label = tk.Label(policy, text="Custom symbols")
        self._sym_label.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))

        sym_row = tk.Frame(policy, highlightthickness=0, borderwidth=0)
        sym_row.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        sym_row.columnconfigure(0, weight=1)
        self._sym_row = sym_row

        self.symbols_entry = tk.Entry(
            sym_row,
            textvariable=self.vars["custom_symbols"],
            borderwidth=0,
            highlightthickness=1,
        )
        self.symbols_entry.grid(row=0, column=0, sticky="ew", ipady=4, padx=(0, 6))

        self._reset_sym_btn = FlatButton(
            sym_row,
            animator=self.animator,
            text="Reset",
            command=self._reset_custom_symbols,
            variant="ghost",
            width=56,
            height=26,
            surface_key="surface_alt",
        )
        self._reset_sym_btn.grid(row=0, column=1, sticky="e")

        # Policy toggles
        self.require_check = FlatCheckbox(
            policy,
            self.vars["require_each"],  # type: ignore[arg-type]
            "Require one from each set",
            surface_key="surface_alt",
        )
        self.require_check.grid(row=2, column=0, sticky="ew", padx=(0, 8), pady=(0, 10))

        self.repeats_check = FlatCheckbox(
            policy,
            self.vars["allow_repeats"],  # type: ignore[arg-type]
            "Allow repeated characters",
            surface_key="surface_alt",
        )
        self.repeats_check.grid(row=2, column=1, sticky="ew", padx=(8, 0), pady=(0, 10))

        # Quantity & auto-clear row
        bottom = tk.Frame(content, highlightthickness=0, borderwidth=0)
        bottom.grid(row=2, column=0, columnspan=2, sticky="ew")
        bottom.columnconfigure(0, weight=1)
        bottom.columnconfigure(1, weight=2)
        self._drawer_bottom = bottom

        qty_box = tk.Frame(bottom, highlightthickness=0, borderwidth=0)
        qty_box.grid(row=0, column=0, sticky="w")
        self._qty_box = qty_box

        self._qty_label = tk.Label(qty_box, text="Quantity (1–20)")
        self._qty_label.pack(anchor="w", pady=(0, 4))

        qty_ctrl = tk.Frame(qty_box, highlightthickness=0, borderwidth=0)
        qty_ctrl.pack(anchor="w")
        self._qty_ctrl = qty_ctrl

        self._qty_dec = FlatButton(
            qty_ctrl,
            animator=self.animator,
            text="\u2212",
            command=lambda: self._nudge_number("quantity", -1),
            variant="ghost",
            width=26,
            height=26,
            surface_key="surface_alt",
        )
        self._qty_dec.pack(side="left")

        self.quantity_entry = tk.Entry(
            qty_ctrl,
            textvariable=self.vars["quantity"],
            width=4,
            justify="center",
            borderwidth=0,
            highlightthickness=1,
        )
        self.quantity_entry.pack(side="left", padx=4, ipady=3)

        self._qty_inc = FlatButton(
            qty_ctrl,
            animator=self.animator,
            text="+",
            command=lambda: self._nudge_number("quantity", 1),
            variant="ghost",
            width=26,
            height=26,
            surface_key="surface_alt",
        )
        self._qty_inc.pack(side="left")

        clr_box = tk.Frame(bottom, highlightthickness=0, borderwidth=0)
        clr_box.grid(row=0, column=1, sticky="e")
        self._clr_box = clr_box

        self._clr_label = tk.Label(clr_box, text="Auto-clear clipboard (s)")
        self._clr_label.pack(anchor="w", pady=(0, 4))

        clr_ctrl = tk.Frame(clr_box, highlightthickness=0, borderwidth=0)
        clr_ctrl.pack(anchor="w")
        self._clr_ctrl = clr_ctrl

        self.clear_entry = tk.Entry(
            clr_ctrl,
            textvariable=self.vars["clear_seconds"],
            width=4,
            justify="center",
            borderwidth=0,
            highlightthickness=1,
        )
        self.clear_entry.pack(side="left", padx=(0, 6), ipady=3)

        self._clear_presets: list[FlatButton] = []
        for label, secs in (("15s", 15), ("30s", 30), ("60s", 60), ("Off", 0)):
            btn = FlatButton(
                clr_ctrl,
                animator=self.animator,
                text=label,
                command=lambda v=secs: self.vars["clear_seconds"].set(str(v)),
                variant="ghost",
                width=36,
                height=26,
                surface_key="surface_alt",
            )
            btn.pack(side="left", padx=(0, 4))
            self._clear_presets.append(btn)

        return card

    def _build_footer(self, parent: tk.Misc) -> tk.Frame:
        footer = tk.Frame(parent, highlightthickness=0, borderwidth=0)
        footer.columnconfigure(0, weight=1)
        self._footer = footer

        top = tk.Frame(footer, highlightthickness=0, borderwidth=0)
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(0, weight=1)
        self._footer_top = top

        self._status_label = tk.Label(top, textvariable=self.status, anchor="w")
        self._status_label.grid(row=0, column=0, sticky="w")

        self.clear_now_button = FlatButton(
            top,
            animator=self.animator,
            text="Clear now",
            command=self.clear_clipboard,
            variant="ghost",
            width=74,
            height=24,
            surface_key="bg",
        )
        self.clear_now_button.grid(row=0, column=1, sticky="e")
        self.clear_now_button.grid_remove()

        mod = "\u2318" if self.windowing == "aqua" else "Ctrl+"
        reveal_key = f"{mod}E" if self.windowing == "aqua" else "Ctrl+H"
        self._shortcut_label = tk.Label(
            footer,
            text=f"Enter Regenerate  ·  {mod}\u21e7C Copy  ·  {reveal_key} Reveal  ·  {mod}T Theme",
            anchor="w",
        )
        self._shortcut_label.grid(row=1, column=0, sticky="ew", pady=(3, 0))
        if self.compact:
            self._shortcut_label.grid_remove()
        return footer

    # -- Shortcuts & Input Events --------------------------------------------

    def _bind_shortcuts(self) -> None:
        r = self.root
        r.bind("<Return>", self.generate)
        r.bind("<KP_Enter>", self.generate)
        r.bind("<Control-r>", self._shortcut_generate)
        r.bind("<Control-R>", self._shortcut_generate)
        r.bind("<Control-Shift-C>", self._shortcut_copy_force)
        r.bind("<Control-Shift-c>", self._shortcut_copy_force)
        r.bind("<Control-c>", self._shortcut_copy_smart)
        r.bind("<Control-C>", self._shortcut_copy_smart)
        r.bind("<Control-h>", self._shortcut_reveal)
        r.bind("<Control-H>", self._shortcut_reveal)
        r.bind("<Control-e>", self._shortcut_reveal)
        r.bind("<Control-E>", self._shortcut_reveal)
        r.bind("<Control-t>", self._shortcut_theme)
        r.bind("<Control-T>", self._shortcut_theme)
        r.bind("<Control-Shift-M>", self._shortcut_motion)
        r.bind("<Control-Shift-m>", self._shortcut_motion)

        if self.windowing == "aqua":
            r.bind("<Command-r>", self._shortcut_generate)
            r.bind("<Command-R>", self._shortcut_generate)
            r.bind("<Command-Shift-C>", self._shortcut_copy_force)
            r.bind("<Command-Shift-c>", self._shortcut_copy_force)
            r.bind("<Command-c>", self._shortcut_copy_smart)
            r.bind("<Command-C>", self._shortcut_copy_smart)
            r.bind("<Command-e>", self._shortcut_reveal)
            r.bind("<Command-E>", self._shortcut_reveal)
            r.bind("<Command-Shift-H>", self._shortcut_reveal)
            r.bind("<Command-Shift-h>", self._shortcut_reveal)
            r.bind("<Command-t>", self._shortcut_theme)
            r.bind("<Command-T>", self._shortcut_theme)
            r.bind("<Command-Shift-M>", self._shortcut_motion)
            r.bind("<Command-Shift-m>", self._shortcut_motion)

        r.bind_all("<MouseWheel>", self._on_mousewheel)
        r.bind_all("<Button-4>", self._on_mousewheel)
        r.bind_all("<Button-5>", self._on_mousewheel)
        try:
            r.bind_all("<TouchpadScroll>", self._on_touchpad)
        except tk.TclError:
            pass

    def _shortcut_generate(self, _e: tk.Event) -> str:
        self.generate()
        return "break"

    def _shortcut_copy_force(self, _e: tk.Event) -> str:
        self.copy_primary()
        return "break"

    def _shortcut_copy_smart(self, _e: tk.Event) -> str | None:
        focused = self.root.focus_get()
        if isinstance(focused, tk.Entry):
            try:
                if focused.selection_present():
                    return None
            except tk.TclError:
                pass
        self.copy_primary()
        return "break"

    def _shortcut_reveal(self, _e: tk.Event) -> str:
        self.toggle_reveal()
        return "break"

    def _shortcut_theme(self, _e: tk.Event) -> str:
        self.toggle_theme()
        return "break"

    def _shortcut_motion(self, _e: tk.Event) -> str:
        self.toggle_reduced_motion()
        return "break"

    # -- Theme & Motion Preferences ------------------------------------------

    def toggle_theme(self) -> None:
        nxt = "swiss" if settings.normalize_theme(self.vars["theme"].get()) == "forest" else "forest"
        self.vars["theme"].set(nxt)

    def toggle_reduced_motion(self) -> None:
        self.vars["reduced_motion"].set(not self.vars["reduced_motion"].get())

    def _on_theme_var(self) -> None:
        name = settings.normalize_theme(self.vars["theme"].get())
        if name != self.theme.name:
            self.theme = THEMES[name]
            self.fonts = build_fonts(self.root, self.theme)
            self._apply_theme()

    def _on_motion_var(self) -> None:
        reduced = bool(self.vars["reduced_motion"].get())
        self.motion_button.set_text("Static" if reduced else "Motion")

    def apply_theme(self) -> None:
        """Public alias delegating to _apply_theme()."""
        self._apply_theme()

    def _apply_theme(self) -> None:
        t = self.theme
        f = self.fonts
        self.root.configure(bg=t.bg)
        self.main.configure(bg=t.bg)

        # Configure all ttk styles and state maps from single-source tokens.
        self._style.configure(
            "TButton",
            background=t.surface,
            foreground=t.text,
            bordercolor=t.border,
            lightcolor=t.border,
            darkcolor=t.border,
            focuscolor=t.accent,
            borderwidth=1,
            relief="flat",
            font=f.button,
        )
        self._style.map(
            "TButton",
            background=[
                ("disabled", t.surface),
                ("pressed", t.accent_pressed),
                ("active", t.accent_soft),
            ],
            foreground=[("disabled", t.dim)],
            bordercolor=[("focus", t.accent), ("active", t.accent)],
        )
        self._style.configure(
            "TCheckbutton",
            background=t.surface,
            foreground=t.text,
            indicatorcolor=t.surface_alt,
            focuscolor=t.accent,
            font=f.label,
        )
        self._style.map(
            "TCheckbutton",
            background=[("active", t.accent_soft)],
            foreground=[("disabled", t.dim)],
            indicatorcolor=[("selected", t.accent), ("active", t.accent_hover)],
        )
        self._style.configure(
            "TEntry",
            fieldbackground=t.surface_alt,
            foreground=t.text,
            insertcolor=t.accent,
            bordercolor=t.border,
            lightcolor=t.border,
            darkcolor=t.border,
            selectbackground=t.accent,
            selectforeground=t.accent_text,
            borderwidth=1,
            relief="flat",
        )
        self._style.map(
            "TEntry",
            fieldbackground=[("disabled", t.surface)],
            foreground=[("disabled", t.dim)],
            bordercolor=[("focus", t.accent)],
        )
        self._style.configure(
            "Horizontal.TScale",
            background=t.accent,
            troughcolor=t.border,
            bordercolor=t.border,
            lightcolor=t.accent_hover,
            darkcolor=t.accent_pressed,
            gripcount=0,
            relief="flat",
        )
        self._style.map(
            "Horizontal.TScale",
            background=[
                ("disabled", t.dim),
                ("pressed", t.accent_pressed),
                ("active", t.accent_hover),
            ],
        )
        self._style.configure(
            "TLabelframe",
            background=t.surface,
            bordercolor=t.border,
            lightcolor=t.border,
            darkcolor=t.border,
            borderwidth=1,
            relief="solid",
        )
        self._style.configure(
            "TLabelframe.Label",
            background=t.surface,
            foreground=t.muted,
            font=f.section,
        )
        for sb_style in ("Flat.Vertical.TScrollbar", "Vertical.TScrollbar"):
            self._style.configure(
                sb_style,
                background=t.border,
                troughcolor=t.bg,
                bordercolor=t.border,
                darkcolor=t.border,
                lightcolor=t.border,
                arrowcolor=t.muted,
                gripcount=0,
                borderwidth=1,
                relief="flat",
            )
            self._style.map(
                sb_style,
                background=[
                    ("disabled", t.divider),
                    ("pressed", t.accent_pressed),
                    ("active", t.accent_hover),
                ],
                arrowcolor=[
                    ("disabled", t.dim),
                    ("active", t.text),
                ],
            )

        for frame in (self._header_bar, self._header_right, self._footer, self._footer_top):
            frame.configure(bg=t.bg)
        self._title_label.configure(bg=t.bg, fg=t.text, font=f.title)
        self._status_label.configure(bg=t.bg, fg=t.muted, font=f.small)
        self._shortcut_label.configure(bg=t.bg, fg=t.dim, font=f.small)

        reduced = bool(self.vars["reduced_motion"].get())
        self.motion_button.set_text("Static" if reduced else "Motion")
        self.motion_button.apply_theme(t, f)
        self.theme_button.set_text(t.label)
        self.theme_button.apply_theme(t, f)
        self.clear_now_button.apply_theme(t, f)

        # Flat 1px hairline surfaces
        for card in (self._vault_card, self._controls_card, self._drawer_card):
            card.configure(bg=t.surface, highlightbackground=t.border, highlightcolor=t.border)

        for frame in (
            self._vault_meta,
            self._error_slot,
            self._actions_row,
            self.results_area,
            self.results,
            self._length_row,
            self._length_stepper,
        ):
            frame.configure(bg=t.surface)

        # Subtle inset drawer surface (surface_alt)
        for frame in (
            self._drawer_clip,
            self._drawer_content,
            self._policy_frame,
            self._sym_row,
            self._drawer_bottom,
            self._qty_box,
            self._qty_ctrl,
            self._clr_box,
            self._clr_ctrl,
        ):
            frame.configure(bg=t.surface_alt)

        self._controls_divider.configure(bg=t.divider)
        self._drawer_divider.configure(bg=t.border)

        for frame in self._surface_frames:
            frame.configure(bg=t.surface)
        for label in self._field_labels:
            label.configure(bg=t.surface, fg=t.muted, font=f.small)
        for button in self._extra_buttons:
            button.apply_theme(t, f)
        self._warning_label.configure(bg=t.surface, fg=t.warn, font=f.small)
        self._crack_label.configure(bg=t.surface, fg=t.muted, font=f.small)
        self._words_divider.configure(bg=t.divider)
        self.words_slider.apply_theme(t, f)
        self.capitalize_check.apply_theme(t, f)
        self._entropy_label.configure(bg=t.surface, font=f.small)

        self._password_well.configure(
            bg=t.surface_alt,
            highlightbackground=t.border,
            highlightcolor=t.accent,
        )
        self.vault_entry.configure(
            bg=t.surface_alt,
            readonlybackground=t.surface_alt,
            disabledbackground=t.surface_alt,
            fg=t.text,
            insertbackground=t.accent,
            selectbackground=t.accent,
            selectforeground=t.accent_text,
            font=f.vault,
        )
        self.reveal_button.apply_theme(t, f)
        self.strength_bar.apply_theme(t, f)
        for entry, label in self._wraps:
            font = f.vault if entry is self.vault_entry else f.mono
            label.configure(bg=t.surface_alt, fg=t.text, font=font)

        self._error_box.configure(bg=t.surface_alt, highlightbackground=t.danger, highlightcolor=t.danger)
        self._error_label.configure(bg=t.surface_alt, fg=t.danger, font=f.small)

        for btn in (
            self.copy_button,
            self.generate_button,
            self._len_dec,
            self._len_inc,
            self._reset_sym_btn,
            self._qty_dec,
            self._qty_inc,
            *self._clear_presets,
        ):
            btn.apply_theme(t, f)

        self._length_label.configure(bg=t.surface, fg=t.muted, font=f.small)
        for lbl in (self._sym_label, self._qty_label, self._clr_label):
            lbl.configure(bg=t.surface_alt, fg=t.muted, font=f.small)

        for entry in (self.length_entry, self.words_entry):
            entry.configure(
                bg=t.surface_alt,
                disabledbackground=t.surface,
                fg=t.text,
                disabledforeground=t.dim,
                insertbackground=t.accent,
                selectbackground=t.accent,
                selectforeground=t.accent_text,
                highlightbackground=t.border,
                highlightcolor=t.accent,
                font=f.mono,
            )

        for entry in (self.symbols_entry, self.quantity_entry, self.clear_entry):
            entry.configure(
                bg=t.surface,
                disabledbackground=t.surface_alt,
                fg=t.text,
                disabledforeground=t.dim,
                insertbackground=t.accent,
                selectbackground=t.accent,
                selectforeground=t.accent_text,
                highlightbackground=t.border,
                highlightcolor=t.accent,
                font=f.mono,
            )

        self.length_slider.apply_theme(t, f)
        for cb in (
            *self.class_checks.values(),
            self.ambiguous_check,
            self.require_check,
            self.repeats_check,
        ):
            cb.apply_theme(t, f)

        self.drawer_header.apply_theme(t, f)

        self.canvas.configure(bg=t.surface_alt, highlightbackground=t.border, highlightcolor=t.border)
        for row_frame, idx_lbl, row_entry, row_btn in self._batch_rows:
            row_frame.configure(bg=t.surface_alt)
            idx_lbl.configure(bg=t.surface_alt, fg=t.dim, font=f.small)
            row_entry.configure(
                bg=t.surface_alt,
                readonlybackground=t.surface_alt,
                fg=t.text,
                selectbackground=t.accent,
                selectforeground=t.accent_text,
                font=f.mono,
            )
            row_btn.apply_theme(t, f)

        self._refresh_strength()
        if self._drawer_open:
            self._drawer_content.update_idletasks()
            self._drawer_clip.configure(height=self._drawer_content.winfo_reqheight())

    # -- Reading & Validating Settings ---------------------------------------

    def _parse(self, name: str) -> int | None:
        try:
            return int(str(self.vars[name].get()).strip())
        except ValueError:
            return None

    def _range_message(self, name: str, label: str) -> str | None:
        low, high = settings.LIMITS[name]
        value = self._parse(name)
        if value is None or not low <= value <= high:
            return f"{label} must be a whole number from {low} to {high}."
        return None

    def current_options(self) -> generator.Options | None:
        length = self._parse("length")
        if length is None:
            return None
        return generator.Options(
            length=length,
            custom_symbols=str(self.vars["custom_symbols"].get()),
            **{name: bool(self.vars[name].get()) for name in OPTION_FLAGS},
        )

    def current_passphrase_options(self) -> generator.PassphraseOptions | None:
        words = self._parse("passphrase_words")
        if words is None:
            return None
        return generator.PassphraseOptions(
            words=words,
            separator=str(self.vars["passphrase_separator"].get()),
            capitalize=bool(self.vars["passphrase_capitalize"].get()),
        )

    def current_settings(self) -> dict[str, Any]:
        """Return settings only (never passwords), preserving last valid ints."""
        return {
            name: self.numbers[name] if name in self.numbers else variable.get()
            for name, variable in self.vars.items()
        }

    def problem(self) -> str | None:
        """Return why the current mode's settings cannot be used, or None."""
        return (
            self._mode_problem()
            or self._range_message("quantity", "Quantity")
            or self._range_message("clear_seconds", "Clipboard auto-clear")
        )

    def _mode_problem(self) -> str | None:
        if self.mode == "pin":
            if self._parse("pin_length") in generator.PIN_LENGTHS:
                return None
            return "PIN length must be 4, 6 or 8."
        if self.mode == "passphrase":
            return self.wordlist_problem or self._range_message(
                "passphrase_words", "Word count"
            )
        options = self.current_options()
        if options is None:
            return self._range_message("length", "Length")
        return generator.find_problem(options)

    def _request(self) -> tuple[object, int] | None:
        """Return (options, quantity) for the current mode, or None if unusable."""
        if self.problem() is not None:
            return None
        if self.mode == "passphrase":
            options: object = self.current_passphrase_options()
        elif self.mode == "pin":
            options = generator.pin_options(self._parse("pin_length"))
        else:
            options = self.current_options()
        return options, self._parse("quantity")

    def _keyspace(self) -> int | None:
        """Return how many secrets the current settings allow, or None."""
        if self._mode_problem() is not None:
            return None
        if self.mode == "passphrase":
            return generator.count_passphrases(
                self.current_passphrase_options(), self.words
            )
        if self.mode == "pin":
            options = generator.pin_options(self._parse("pin_length"))
        else:
            options = self.current_options()
        return generator.count_passwords(options)

    def _crack_text(self, count: int) -> str:
        """Return the guessing-time lines. Password mode shows none."""
        def duration(rate: float) -> str:
            seconds = generator.expected_crack_seconds(count, rate)
            return generator.format_duration(seconds)

        if self.mode == "pin":
            name, rate = generator.ATTACK_MODELS[0]  # online only, never offline
            return f"{name}: {duration(rate)} to guess"
        if self.mode == "passphrase":
            offline = generator.ATTACK_MODELS[:0:-1]  # fastest first
            return "\n".join(
                ["Expected time to guess:"]
                + [f"{name}: {duration(rate)}" for name, rate in offline]
            )
        return ""

    # -- Reacting to User & Policy Changes -----------------------------------

    def _on_setting_changed(self, key: str) -> None:
        self.refresh()
        if not self._ready or key not in GENERATION_KEYS:
            return
        request = self._request()
        if request is not None and request != self._last_gen_signature:
            self.generate()

    def _show_mode_widgets(self) -> None:
        """Show only the controls that belong to the current mode."""
        mode = self.mode
        for name, panel in self._panels.items():
            if name == mode:
                panel.grid()
            else:
                panel.grid_remove()
        if mode == "password":
            self._policy_frame.grid()
            self._notes.grid_remove()
        else:
            self._policy_frame.grid_remove()
            self._notes.grid(pady=(8 if mode == "pin" else 0, 8))
        if mode == "pin":
            self.strength_bar.grid_remove()
            self._warning_label.pack(fill="x", before=self._crack_label)
        else:
            self.strength_bar.grid()
            self._warning_label.pack_forget()

    def _on_mode_changed(self) -> None:
        # Never leave one mode's secret on screen under another mode's controls.
        self.show_results([])
        self._last_gen_signature = None
        self._height_before_drawer = None
        self._show_mode_widgets()
        self.refresh()
        if self._ready and self.problem() is None:
            self.generate()
        self._fit_window()

    def _fit_window(self) -> None:
        """Resize an open drawer, and grow the window if controls would be cut off."""
        if self._drawer_open:
            self._drawer_content.update_idletasks()
            self._drawer_clip.configure(height=self._drawer_content.winfo_reqheight())
        self.root.update_idletasks()
        width, height = self.root.winfo_width(), self.root.winfo_height()
        limit = max(480, self.root.winfo_screenheight() - 80)
        needed = min(self.root.winfo_reqheight(), limit)
        if width > 100 and height < needed:
            self.root.geometry(f"{width}x{needed}")

    def refresh(self) -> None:
        """Sync slider, symbol field state, strength readout, drawer summary & errors."""
        for name, (low, high) in settings.LIMITS.items():
            value = self._parse(name)
            if value is not None and low <= value <= high:
                self.numbers[name] = value
                if name == "length":
                    self.length_slider.set(value)
                elif name == "passphrase_words":
                    self.words_slider.set(value)

        for name, buttons in self._segments.items():
            current = str(self.vars[name].get())
            for value, button in buttons.items():
                button.set_variant("selected" if value == current else "ghost")

        symbols_on = bool(self.vars["symbols"].get())
        self.symbols_entry.configure(state="normal" if symbols_on else "disabled")
        self._reset_sym_btn.set_disabled(not symbols_on)

        self._refresh_strength()
        self._refresh_drawer_summary()

        problem = self.problem()
        self.message.set(problem or "")
        self.generate_button.set_disabled(bool(problem))
        self.copy_button.set_disabled(bool(problem) or not bool(self.entries))

        if problem:
            self._error_slot.grid()
            if self._ready and problem != self._last_problem:
                self._shake_error()
        else:
            self._error_slot.grid_remove()
        self._last_problem = problem

    def _refresh_strength(self) -> None:
        count = self._keyspace()
        prefix = "Strength of current settings:"
        if count is None:
            self.strength.set(f"{prefix} -")
            self._entropy_label.configure(text="Invalid policy", fg=self.theme.danger)
            self.strength_bar.set_level(0.0, "weak")
            self._crack_label.configure(text="")
            return

        bits = math.log2(count)  # from the exact count, never a formula
        self._crack_label.configure(text=self._crack_text(count))
        if self.mode == "pin":
            # A PIN gets no strength label or meter: the lockout protects it.
            self.strength.set(f"{prefix} {bits:.1f} bits")
            self._entropy_label.configure(text=f"{bits:.1f} bits", fg=self.theme.muted)
            self.strength_bar.set_level(0.0, "weak")
            return
        label = generator.strength_label(bits)
        floored = math.floor(bits * 10) / 10
        self.strength.set(f"{prefix} {floored:.1f} bits ({label})")
        self._entropy_label.configure(
            text=f"{floored:.1f} bits · {label.capitalize()}",
            fg=self.theme.strength_color(label),
        )
        self.strength_bar.set_level(generator.strength_ratio(bits), label)

    def _refresh_drawer_summary(self) -> None:
        policy = []
        if self.mode == "password":
            policy = [
                "Each set" if self.vars["require_each"].get() else "Any set",
                "Repeats" if self.vars["allow_repeats"].get() else "No repeats",
            ]
        parts = [
            *policy,
            f"Qty {self.numbers['quantity']}",
            f"Clear {self.numbers['clear_seconds']}s" if self.numbers["clear_seconds"] else "Clear off",
        ]
        self.drawer_header.set_summary(" · ".join(parts))

    def _on_slider_change(self, name: str, value: int) -> None:
        if value != self._parse(name):
            self.vars[name].set(str(value))

    def _nudge_number(self, name: str, delta: int) -> None:
        low, high = settings.LIMITS[name]
        current = self._parse(name)
        base = current if current is not None else self.numbers[name]
        self.vars[name].set(str(max(low, min(high, base + delta))))

    def _reset_custom_symbols(self) -> None:
        self.vars["custom_symbols"].set(generator.DEFAULT_SYMBOLS)

    def _on_invalid_action(self) -> None:
        if self.problem():
            self._shake_error()

    def _shake_error(self) -> None:
        """Subtle damped horizontal shake on the inline error banner."""
        amp = 5.0

        def step(p: float) -> None:
            dx = round(amp * damped_shake(p))
            left = max(0, dx)
            right = max(0, -dx)
            self._error_box.pack_configure(padx=(left, right))

        def done() -> None:
            self._error_box.pack_configure(padx=(0, 0))

        self.animator.animate("error_shake", 240, step, on_done=done, easing=lambda u: u)

    # -- Expandable Advanced Policy Drawer -----------------------------------

    def toggle_drawer(self) -> None:
        self._drawer_open = not self._drawer_open
        self.drawer_header.set_expanded(self._drawer_open)
        self._drawer_content.update_idletasks()
        target_h = self._drawer_content.winfo_reqheight() if self._drawer_open else 0
        start_h = self._drawer_clip.winfo_height() if self._drawer_clip.winfo_ismapped() else 0

        # Ensure explicit window geometry never clips the expanded drawer controls.
        win_start_h = self.root.winfo_height()
        win_target_h: int | None = None
        if self._drawer_open:
            self._drawer_clip.grid()
            needed_h = self.root.winfo_reqheight() + (target_h - start_h)
            max_h = max(480, self.root.winfo_screenheight() - 80)
            if win_start_h < needed_h:
                self._height_before_drawer = win_start_h
                win_target_h = min(max_h, needed_h)
            else:
                self._height_before_drawer = None
        elif self._height_before_drawer is not None:
            win_target_h = self._height_before_drawer
            self._height_before_drawer = None

        win_w = self.root.winfo_width()

        def step(p: float) -> None:
            h = max(0, round(start_h + (target_h - start_h) * p))
            self._drawer_clip.configure(height=h)
            if win_target_h is not None and win_w > 100:
                cur_h = round(win_start_h + (win_target_h - win_start_h) * p)
                self.root.geometry(f"{win_w}x{cur_h}")

        def done() -> None:
            if not self._drawer_open:
                self._drawer_clip.configure(height=0)
                self._drawer_clip.grid_remove()
            else:
                # The window height worked out above can fall short, so check it.
                self._schedule_fit()

        self.animator.animate("drawer_expand", 180, step, on_done=done, easing=ease_in_out_cubic)

    # -- Generating, Masking & Batch Results ---------------------------------

    def generate(self, event: tk.Event | None = None) -> None:
        """Generate for the current mode and settings, or shake if invalid."""
        request = self._request()
        if request is None:
            if self._ready:
                self._shake_error()
            return
        options, quantity = request
        if isinstance(options, generator.PassphraseOptions):
            results = generator.generate_passphrases(options, self.words, quantity)
        else:
            results = generator.generate_passwords(options, quantity)
        self._last_gen_signature = request
        self.show_results(results)

    def show_results(self, passwords: list[str]) -> None:
        """Display primary password in the focal well and extra rows below."""
        for child in self.results.winfo_children():
            child.destroy()
        self._batch_rows = []
        self.entries = []
        self._wraps = [(self.vault_entry, self._vault_wrap)]
        self._vault_wrap.grid_remove()
        self._vault_wrap.full_text = ""  # type: ignore[attr-defined]
        self._vault_wrap.configure(text="")
        self.vault_entry.grid()

        if not passwords:
            self._set_vault_text("")
            self.results_area.grid_remove()
            self.copy_button.set_disabled(True)
            return

        self._set_vault_text(passwords[0])
        self.entries.append(self.vault_entry)
        self.copy_button.set_disabled(bool(self.problem()))

        extras = passwords[1:]
        if extras:
            t = self.theme
            f = self.fonts
            for idx, password in enumerate(extras, start=2):
                row_frame = tk.Frame(self.results, bg=t.surface_alt, padx=8, pady=3)
                row_frame.grid(row=idx - 2, column=0, columnspan=2, sticky="ew")
                row_frame.columnconfigure(1, weight=1)

                num_lbl = tk.Label(
                    row_frame,
                    text=f"{idx:02d}",
                    bg=t.surface_alt,
                    fg=t.dim,
                    font=f.small,
                    width=3,
                    anchor="w",
                )
                num_lbl.grid(row=0, column=0, sticky="w")

                entry = tk.Entry(
                    row_frame,
                    font=f.mono,
                    bg=t.surface_alt,
                    readonlybackground=t.surface_alt,
                    fg=t.text,
                    selectbackground=t.accent,
                    selectforeground=t.accent_text,
                    borderwidth=0,
                    highlightthickness=0,
                    exportselection=False,
                )
                entry.insert(0, password)
                entry.configure(state="readonly")
                entry.bind("<MouseWheel>", self._on_entry_wheel)
                entry.grid(row=0, column=1, sticky="ew", padx=(4, 8))
                wrap = self._wrapping_label(row_frame)
                wrap.configure(bg=t.surface_alt, fg=t.text, font=f.mono)
                wrap.grid(row=0, column=1, sticky="ew", padx=(4, 8))
                wrap.grid_remove()
                self._wraps.append((entry, wrap))

                copy_btn = FlatButton(
                    row_frame,
                    animator=self.animator,
                    text="Copy",
                    command=lambda: None,
                    variant="ghost",
                    width=54,
                    height=22,
                    surface_key="surface_alt",
                )
                copy_btn._command = lambda val=password, btn=copy_btn: self._copy_from_row(val, btn)
                copy_btn.apply_theme(t, f)
                copy_btn.grid(row=0, column=2, sticky="e")

                self.entries.append(entry)
                self._batch_rows.append((row_frame, num_lbl, entry, copy_btn))

            self.results_area.grid()
            self.canvas.yview_moveto(0)
        else:
            self.results_area.grid_remove()

        self.apply_mask()

    def _set_vault_text(self, value: str) -> None:
        self.vault_entry.configure(state="normal")
        self.vault_entry.delete(0, tk.END)
        self.vault_entry.insert(0, value)
        self.vault_entry.configure(state="readonly")
        self.vault_entry.xview_moveto(0)

    def toggle_reveal(self) -> None:
        self.vars["show_passwords"].set(not self.vars["show_passwords"].get())

    def apply_mask(self) -> None:
        masked = not bool(self.vars["show_passwords"].get())
        mask = MASK_CHARACTER if masked else ""
        self.reveal_button.set_text("Show" if masked else "Hide")
        for entry in self.entries:
            entry.configure(show=mask)
        # A passphrase is often longer than the field, so a shown one wraps.
        wrapped = not masked and self.mode == "passphrase" and bool(self.entries)
        for entry, label in self._wraps:
            label.full_text = entry.get() if wrapped else ""  # type: ignore[attr-defined]
            if wrapped:
                entry.grid_remove()
                label.grid()
                self._wrap(label)
            else:
                label.grid_remove()
                label.configure(text="")  # keep no readable copy in a hidden widget
                entry.grid()
        self._schedule_fit()

    # -- Scrolling for Batch List --------------------------------------------

    def _on_mousewheel(self, event: tk.Event) -> None:
        self._scroll_results(event.widget, up=event.num == 4 or event.delta > 0)

    def _on_entry_wheel(self, event: tk.Event) -> str | None:
        if not self._list_overflows():
            return None
        self._on_mousewheel(event)
        return "break"

    def _list_overflows(self) -> bool:
        return self.results.winfo_height() > self.canvas.winfo_height()

    def _on_touchpad(self, event: tk.Event) -> None:
        if event.serial % 5:
            return
        deltas = self.root.tk.call("tk::PreciseScrollDeltas", event.delta)
        vertical = int(self.root.tk.splitlist(deltas)[1])
        if vertical:
            self._scroll_results(event.widget, up=vertical > 0)

    def _scroll_results(self, widget: tk.Misc, up: bool) -> None:
        path, area = str(widget), str(self.results_area)
        if path != area and not path.startswith(area + "."):
            return
        if not self._list_overflows():
            return
        self.canvas.yview_scroll(-1 if up else 1, "units")

    # -- Clipboard Copy & Auto-Clear Hygiene ---------------------------------

    def copy_primary(self) -> None:
        if self.problem() or not self.entries:
            self._on_invalid_action()
            return
        password = self.entries[0].get()
        if not password:
            self._on_invalid_action()
            return
        self.copy(password)
        self.copy_button.flash_state("Copied", duration_ms=1200)

    def _copy_from_row(self, password: str, button: FlatButton) -> None:
        self.copy(password)
        button.flash_state("Copied", duration_ms=1100)

    def copy(self, password: str) -> None:
        """Copy one password to the clipboard and schedule automatic removal."""
        self._cancel_clear()
        self._write_clipboard(password)
        seconds = self.numbers["clear_seconds"]
        if seconds:
            self._copied = password
            self._clear_deadline = time.monotonic() + seconds
            self._clear_job = self.root.after(seconds * 1000, self.clear_clipboard)
            self.status.set(f"Copied. Clipboard clears in {seconds}s.")
            self.clear_now_button.grid()
            self._tick_countdown()
        else:
            self.status.set("Copied. Clipboard auto-clear is off.")
            self.clear_now_button.grid_remove()

    def _tick_countdown(self) -> None:
        if self._clear_deadline is None or self._copied is None:
            return
        remaining = self._clear_deadline - time.monotonic()
        if remaining <= 0.0:
            return
        self.status.set(f"Copied. Clipboard clears in {max(1, math.ceil(remaining))}s.")
        self.animator.delay("clipboard_tick", 250, self._tick_countdown)

    def _cancel_clear(self) -> None:
        if self._clear_job is not None:
            try:
                self.root.after_cancel(self._clear_job)
            except tk.TclError:
                pass
        self.animator.cancel_timer("clipboard_tick")
        self._clear_job = None
        self._copied = None
        self._clear_deadline = None

    def _write_clipboard(self, text: str | None) -> None:
        if self.windowing == "aqua":
            write_mac_clipboard(text)
        else:
            self.root.clipboard_clear()
            self.root.clipboard_append(text or "")

    def _read_clipboard(self) -> str | None:
        if self.windowing == "aqua":
            return read_mac_clipboard()
        try:
            if self.windowing == "x11":
                return self.root.clipboard_get(type="UTF8_STRING")
            return self.root.clipboard_get()
        except tk.TclError:
            return None

    def clear_clipboard(self) -> None:
        """Empty the clipboard only if it still holds the copied password."""
        copied = self._copied
        self._cancel_clear()
        self.clear_now_button.grid_remove()
        if copied is None:
            return
        if self._read_clipboard() == copied:
            self._write_clipboard(None)
            self.status.set("Clipboard cleared.")
        else:
            self.status.set("Clipboard has changed, so it was left alone.")

    # -- Lifecycle -----------------------------------------------------------

    def _on_root_destroy(self, event: tk.Event) -> None:
        if event.widget is self.root:
            self._cancel_clear()
            self.animator.cancel_all()

    def close(self) -> None:
        """Clear any copied password, cancel timers, save settings, and close."""
        self._ready = False
        self.animator.cancel_all()
        if self._clear_job is not None:
            self.clear_clipboard()
            try:
                self.root.update()
            except tk.TclError:
                pass
        try:
            settings.save_settings(self.current_settings(), self.settings_file)
        except OSError as error:
            messagebox.showwarning(
                "Password Generator", f"Settings could not be saved.\n{error}"
            )
        try:
            self.root.destroy()
        except tk.TclError:
            pass


def main() -> None:
    """Open the window and run until it is closed."""
    root = tk.Tk()
    PasswordGeneratorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
