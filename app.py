"""Tkinter desktop window for the password generator. Run with: python app.py

Features dual toggleable themes (Dark Obsidian Cyber Telemetry and Crisp Swiss
Editorial), a frequency-of-use vault hierarchy, and Tkinter-native eased
micro-interactions that honor the persisted `reduced_motion` preference.
"""

from __future__ import annotations

import ctypes
import math
import time
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import font as tkfont
from tkinter import messagebox
from typing import Any, Callable

import generator
import settings

MASK_CHARACTER = "\u2022"
SCRAMBLE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789#$%&*+/@"
OPTION_FLAGS = (
    "uppercase",
    "lowercase",
    "digits",
    "symbols",
    "exclude_ambiguous",
    "require_each",
    "allow_repeats",
)


# -- Themes & Visual System --------------------------------------------------


@dataclass(frozen=True)
class Theme:
    """Complete color and geometric token palette for one visual theme."""

    name: str
    label: str
    subtitle: str
    bg: str
    surface: str
    well: str
    surface_hover: str
    surface_active: str
    border: str
    border_strong: str
    bevel_light: str
    bevel_shadow: str
    fg: str
    fg_muted: str
    fg_dim: str
    accent: str
    accent_hover: str
    accent_pressed: str
    accent_fg: str
    accent_soft: str
    accent_border: str
    weak: str
    weak_soft: str
    fair: str
    fair_soft: str
    strong: str
    strong_soft: str
    char_upper: str
    char_lower: str
    char_digit: str
    char_symbol: str
    shimmer: str
    card_radius: int
    ctrl_radius: int
    mono_first: bool


THEMES: dict[str, Theme] = {
    "obsidian": Theme(
        name="obsidian",
        label="Obsidian",
        subtitle="CYBER TELEMETRY // LOCAL CSPRNG",
        bg="#090C10",
        surface="#11161E",
        well="#0B0F15",
        surface_hover="#18202C",
        surface_active="#1F2937",
        border="#222C3A",
        border_strong="#324155",
        bevel_light="#293547",
        bevel_shadow="#040608",
        fg="#E6EDF3",
        fg_muted="#8B9BB0",
        fg_dim="#5D6E85",
        accent="#22D3EE",
        accent_hover="#67E8F9",
        accent_pressed="#0891B2",
        accent_fg="#06141B",
        accent_soft="#0E2530",
        accent_border="#1B6476",
        weak="#F43F5E",
        weak_soft="#2A1219",
        fair="#F59E0B",
        fair_soft="#2A200E",
        strong="#10B981",
        strong_soft="#0C291E",
        char_upper="#F0F6FC",
        char_lower="#C8D4E3",
        char_digit="#22D3EE",
        char_symbol="#F59E0B",
        shimmer="#A5F3FC",
        card_radius=8,
        ctrl_radius=6,
        mono_first=True,
    ),
    "swiss": Theme(
        name="swiss",
        label="Swiss",
        subtitle="EDITORIAL GRID · LOCAL CSPRNG",
        bg="#F7F7F5",
        surface="#FFFFFF",
        well="#F1F1ED",
        surface_hover="#EBEBE6",
        surface_active="#E1E1DA",
        border="#D6D6CE",
        border_strong="#AEAEA4",
        bevel_light="#FFFFFF",
        bevel_shadow="#C9C9BF",
        fg="#111111",
        fg_muted="#555550",
        fg_dim="#82827A",
        accent="#E11D2A",
        accent_hover="#C81622",
        accent_pressed="#9F121B",
        accent_fg="#FFFFFF",
        accent_soft="#FDECEF",
        accent_border="#F2A4AB",
        weak="#E11D2A",
        weak_soft="#FDECEF",
        fair="#B45309",
        fair_soft="#FEF3C7",
        strong="#047857",
        strong_soft="#D1FAE5",
        char_upper="#111111",
        char_lower="#2D2D2A",
        char_digit="#E11D2A",
        char_symbol="#0F766E",
        shimmer="#FFFFFF",
        card_radius=2,
        ctrl_radius=2,
        mono_first=False,
    ),
}


@dataclass(frozen=True)
class FontSet:
    """Platform-resolved typography tokens for the active theme."""

    mono_family: str
    sans_family: str
    brand: tuple[str, int, str]
    section: tuple[str, int, str]
    vault: tuple[str, int, str]
    vault_small: tuple[str, int, str]
    metric_lg: tuple[str, int, str]
    metric_md: tuple[str, int, str]
    button: tuple[str, int, str]
    chip_glyph: tuple[str, int, str]
    chip_label: tuple[str, int, str]
    body: tuple[str, int, str]
    micro: tuple[str, int, str]
    tooltip_title: tuple[str, int, str]
    tooltip_body: tuple[str, int, str]
    _measure_cache: dict[tuple[str, int, str], tkfont.Font]

    def measure(self, font_spec: tuple[str, int, str], text: str) -> int:
        """Measure text width using a cached Tk Font instance (zero per-frame alloc)."""
        if not text:
            return 0
        cached = self._measure_cache.get(font_spec)
        if cached is None:
            cached = tkfont.Font(family=font_spec[0], size=font_spec[1], weight=font_spec[2])
            self._measure_cache[font_spec] = cached
        return int(cached.measure(text))


def _pick_family(available: set[str], candidates: tuple[str, ...], fallback: str) -> str:
    for name in candidates:
        if name in available:
            return name
    return fallback


def build_fonts(root: tk.Tk, theme: Theme) -> FontSet:
    """Resolve crisp monospace and sans-serif fonts available on this OS."""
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
    ui = mono if theme.mono_first else sans
    return FontSet(
        mono_family=mono,
        sans_family=sans,
        brand=(ui, 12, "bold"),
        section=(ui, 9, "bold"),
        vault=(mono, 15, "bold"),
        vault_small=(mono, 11, "normal"),
        metric_lg=(mono, 15, "bold"),
        metric_md=(mono, 10, "bold"),
        button=(ui, 10, "bold"),
        chip_glyph=(mono, 11, "bold"),
        chip_label=(sans, 9, "normal"),
        body=(sans, 10, "normal"),
        micro=(ui, 8, "normal"),
        tooltip_title=(ui, 9, "bold"),
        tooltip_body=(sans, 9, "normal"),
        _measure_cache={},
    )


# -- Color & Geometry Helpers ------------------------------------------------


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    cleaned = color.lstrip("#")
    return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def blend_hex(color_a: str, color_b: str, ratio: float) -> str:
    """Linearly interpolate two #RRGGBB colors with ratio clamped to [0, 1]."""
    t = max(0.0, min(1.0, ratio))
    r1, g1, b1 = _hex_to_rgb(color_a)
    r2, g2, b2 = _hex_to_rgb(color_b)
    return "#{:02x}{:02x}{:02x}".format(
        round(r1 + (r2 - r1) * t),
        round(g1 + (g2 - g1) * t),
        round(b1 + (b2 - b1) * t),
    )


def rounded_rect_points(
    x1: float, y1: float, x2: float, y2: float, radius: float, steps: int = 5
) -> list[float]:
    """Return polygon vertices for a geometrically exact rounded rectangle."""
    w = max(0.0, x2 - x1)
    h = max(0.0, y2 - y1)
    r = max(0.0, min(radius, w / 2.0, h / 2.0))
    if r <= 0.5:
        return [x1, y1, x2, y1, x2, y2, x1, y2]

    points: list[float] = []
    corners = (
        (x2 - r, y1 + r, -math.pi / 2.0, 0.0),
        (x2 - r, y2 - r, 0.0, math.pi / 2.0),
        (x1 + r, y2 - r, math.pi / 2.0, math.pi),
        (x1 + r, y1 + r, math.pi, 1.5 * math.pi),
    )
    for cx, cy, start_a, end_a in corners:
        for i in range(steps + 1):
            angle = start_a + (end_a - start_a) * (i / steps)
            points.append(cx + r * math.cos(angle))
            points.append(cy + r * math.sin(angle))
    return points


def draw_rounded_rect(
    canvas: tk.Canvas,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    radius: float,
    **kwargs: Any,
) -> int:
    """Draw a crisp rounded rectangle polygon without Tk spline distortion."""
    pts = rounded_rect_points(x1, y1, x2, y2, radius)
    return canvas.create_polygon(pts, smooth=False, **kwargs)


# -- Easing Curves & Cancellable Motion Engine -------------------------------


def ease_in_out_cubic(t: float) -> float:
    """Slow-in, slow-out cubic easing."""
    if t < 0.5:
        return 4.0 * t * t * t
    return 1.0 - ((-2.0 * t + 2.0) ** 3) / 2.0


def ease_out_cubic(t: float) -> float:
    """Snappy fast-out, gentle settle cubic easing."""
    return 1.0 - (1.0 - t) ** 3


def ease_out_back(t: float, overshoot: float = 1.45) -> float:
    """Subtle spring-like overshoot for number pop-ins and tactile settles."""
    c3 = overshoot + 1.0
    u = t - 1.0
    return 1.0 + c3 * (u ** 3) + overshoot * (u ** 2)


def damped_shake(t: float, cycles: float = 3.5, decay: float = 4.6) -> float:
    """Decaying horizontal sine wave returning to 0 at t=1."""
    if t >= 1.0:
        return 0.0
    return math.exp(-decay * t) * math.sin(2.0 * math.pi * cycles * t)


class Animator:
    """Channel-keyed after() animation scheduler with rapid-click preemption.

    Starting a new animation on the same `key` cancels the in-flight frame
    immediately. When `reduced_motion` is active, animations jump directly to
    their resting final state synchronously.
    """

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
        respect_reduced: bool = True,
    ) -> None:
        self.cancel(key)
        if self._closed:
            return
        if duration_ms <= 0 or (respect_reduced and self._is_reduced_motion()):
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
            elapsed = time.perf_counter() - start
            raw = min(1.0, max(0.0, elapsed / duration_s))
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
    """Send an Objective-C message and return the result.

    `receiver` is an object, or a class name as bytes. bytes arguments are
    passed as C strings and everything else as objects.
    """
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
    """Return `text` as an Objective-C string object."""
    return _send(b"NSString", b"stringWithUTF8String:", text.encode("utf-8"))


def read_mac_clipboard() -> str | None:
    """Return the text on the macOS clipboard, or None if there is none."""
    pasteboard = _send(b"NSPasteboard", b"generalPasteboard")
    text = _send(pasteboard, b"stringForType:", _ns_string("public.utf8-plain-text"))
    if not text:
        return None
    return ctypes.string_at(_send(text, b"UTF8String")).decode("utf-8")


def write_mac_clipboard(text: str | None) -> None:
    """Replace the macOS clipboard with `text`, or just empty it if None."""
    pasteboard = _send(b"NSPasteboard", b"generalPasteboard")
    _send(pasteboard, b"clearContents")
    if text is not None:
        _send(
            pasteboard,
            b"setString:forType:",
            _ns_string(text),
            _ns_string("public.utf8-plain-text"),
        )


# -- Custom Theme-Aware Beveled & Animated Widgets ---------------------------


class HoverTooltipManager:
    """Manages delayed 'Learn more' hover callouts with smooth alpha reveal."""

    HOVER_DELAY_MS = 320

    def __init__(self, root: tk.Tk, animator: Animator):
        self.root = root
        self.animator = animator
        self.theme: Theme = THEMES["obsidian"]
        self.fonts: FontSet = build_fonts(root, self.theme)
        self._popup: tk.Toplevel | None = None
        self._active_owner: tk.Widget | None = None
        self._supports_alpha = True

    def apply_theme(self, theme: Theme, fonts: FontSet) -> None:
        self.theme = theme
        self.fonts = fonts
        self.hide()

    def schedule(self, owner: tk.Widget, title: str, body: str) -> None:
        self._active_owner = owner
        self.animator.delay(
            "tooltip_delay",
            self.HOVER_DELAY_MS,
            lambda: self.show(owner, title, body),
        )

    def cancel(self, owner: tk.Widget | None = None) -> None:
        if owner is None or owner is self._active_owner:
            self.animator.cancel_timer("tooltip_delay")
            self.hide()

    def show(self, owner: tk.Widget, title: str, body: str) -> None:
        self.hide()
        try:
            if not owner.winfo_exists() or not owner.winfo_viewable():
                return
        except tk.TclError:
            return

        t = self.theme
        popup = tk.Toplevel(self.root)
        popup.wm_overrideredirect(True)
        try:
            popup.wm_attributes("-topmost", True)
        except tk.TclError:
            pass
        popup.configure(bg=t.border_strong)

        outer = tk.Frame(popup, bg=t.border_strong, padx=1, pady=1)
        outer.pack(fill="both", expand=True)
        inner = tk.Frame(outer, bg=t.surface, padx=11, pady=9)
        inner.pack(fill="both", expand=True)

        accent_bar = tk.Frame(inner, bg=t.accent, width=3)
        accent_bar.pack(side="left", fill="y", padx=(0, 9))

        copy_frame = tk.Frame(inner, bg=t.surface)
        copy_frame.pack(side="left", fill="both", expand=True)

        tk.Label(
            copy_frame,
            text=title,
            bg=t.surface,
            fg=t.fg,
            font=self.fonts.tooltip_title,
            anchor="w",
            justify="left",
        ).pack(anchor="w")
        tk.Label(
            copy_frame,
            text=body,
            bg=t.surface,
            fg=t.fg_muted,
            font=self.fonts.tooltip_body,
            anchor="w",
            justify="left",
            wraplength=260,
        ).pack(anchor="w", pady=(3, 0))

        popup.update_idletasks()
        pw = popup.winfo_reqwidth()
        ph = popup.winfo_reqheight()
        ox = owner.winfo_rootx()
        oy = owner.winfo_rooty()
        ow = owner.winfo_width()
        oh = owner.winfo_height()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()

        x = max(12, min(sw - pw - 12, ox + ow // 2 - pw // 2))
        y = oy + oh + 8
        if y + ph > sh - 16:
            y = max(12, oy - ph - 8)
        popup.geometry(f"+{x}+{y}")

        self._popup = popup
        if self._supports_alpha:
            try:
                popup.wm_attributes("-alpha", 0.0)
            except tk.TclError:
                self._supports_alpha = False
                return

            def step(progress: float) -> None:
                if self._popup is popup and popup.winfo_exists():
                    popup.wm_attributes("-alpha", min(0.98, progress))

            self.animator.animate(
                "tooltip_fade",
                140,
                step,
                easing=ease_out_cubic,
            )

    def hide(self) -> None:
        self.animator.cancel("tooltip_fade")
        popup = self._popup
        self._popup = None
        if popup is not None:
            try:
                popup.destroy()
            except tk.TclError:
                pass


class LearnMoreTrigger(tk.Label):
    """Subtle 'Learn more' hover/click trigger backed by HoverTooltipManager."""

    def __init__(
        self,
        parent: tk.Misc,
        tooltips: HoverTooltipManager,
        title: str,
        body: str,
        label: str = "Learn more",
        surface_key: str = "surface",
    ):
        super().__init__(parent, text=label, cursor="hand2", padx=4, pady=1)
        self._tooltips = tooltips
        self._title = title
        self._body = body
        self._surface_key = surface_key
        self._theme = THEMES["obsidian"]
        self._hovered = False

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)

    def apply_theme(self, theme: Theme, fonts: FontSet) -> None:
        self._theme = theme
        bg = getattr(theme, self._surface_key)
        fg = theme.accent if self._hovered else theme.fg_dim
        self.configure(
            bg=bg,
            fg=fg,
            font=(fonts.micro[0], fonts.micro[1], "underline"),
        )

    def _on_enter(self, _event: tk.Event) -> None:
        self._hovered = True
        self.configure(fg=self._theme.accent)
        self._tooltips.schedule(self, self._title, self._body)

    def _on_leave(self, _event: tk.Event) -> None:
        self._hovered = False
        self.configure(fg=self._theme.fg_dim)
        self._tooltips.cancel(self)

    def _on_click(self, _event: tk.Event) -> str:
        self._tooltips.show(self, self._title, self._body)
        return "break"


class BeveledCard(tk.Frame):
    """3D-inspired beveled Canvas-framed surface with rim flash & shake support."""

    def __init__(
        self,
        parent: tk.Misc,
        animator: Animator,
        pad_x: int = 14,
        pad_y: int = 12,
    ):
        super().__init__(parent, highlightthickness=0, borderwidth=0)
        self._animator = animator
        self._pad_x = pad_x
        self._theme = THEMES["obsidian"]
        self._rim_color: str | None = None
        self._shake_dx: int = 0
        self._shadow_depth = 2

        self._bg_canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        self._bg_canvas.place(relx=0.0, rely=0.0, relwidth=1.0, relheight=1.0)

        self.body = tk.Frame(self, highlightthickness=0, borderwidth=0)
        self.body.pack(
            fill="both",
            expand=True,
            padx=(pad_x + 2, pad_x + 2),
            pady=(pad_y + 2, pad_y + self._shadow_depth + 2),
        )

        self.bind("<Configure>", self._redraw)

    def apply_theme(self, theme: Theme, _fonts: FontSet | None = None) -> None:
        self._theme = theme
        self.configure(bg=theme.bg)
        self._bg_canvas.configure(bg=theme.bg)
        self.body.configure(bg=theme.surface)
        self._redraw()

    def flash_rim(self, color: str, key: str = "card_rim_flash") -> None:
        base = self._theme.border

        def step(p: float) -> None:
            # Quick flash up, smooth decay back to normal hairline border.
            intensity = math.sin(math.pi * p) if p < 1.0 else 0.0
            self._rim_color = blend_hex(base, color, intensity) if intensity > 0.01 else None
            self._redraw()

        self._animator.animate(key, 340, step, easing=ease_out_cubic)

    def shake(self, key: str = "card_shake", amplitude: float = 7.0) -> None:
        def step(p: float) -> None:
            self._shake_dx = round(amplitude * damped_shake(p))
            left = max(0, self._pad_x + 2 + self._shake_dx)
            right = max(0, self._pad_x + 2 - self._shake_dx)
            self.body.pack_configure(padx=(left, right))
            self._redraw()

        def done() -> None:
            self._shake_dx = 0
            self.body.pack_configure(padx=(self._pad_x + 2, self._pad_x + 2))
            self._redraw()

        self._animator.animate(
            key,
            340,
            step,
            on_done=done,
            easing=lambda t: t,
        )

    def _redraw(self, _event: tk.Event | None = None) -> None:
        c = self._bg_canvas
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 10 or h < 10:
            return
        c.delete("all")
        t = self._theme
        r = t.card_radius
        dx = self._shake_dx
        x1 = 1 + dx
        y1 = 1
        x2 = w - 2 + dx
        y2 = h - 1 - self._shadow_depth

        # Layered bottom drop bevel for solid-drawing depth.
        draw_rounded_rect(
            c,
            x1 + 1,
            y1 + self._shadow_depth,
            x2 + 1,
            y2 + self._shadow_depth,
            r,
            fill=t.bevel_shadow,
            outline="",
        )
        # Main surface body with hairline or flashed rim border.
        outline = self._rim_color or t.border
        draw_rounded_rect(
            c,
            x1,
            y1,
            x2,
            y2,
            r,
            fill=t.surface,
            outline=outline,
            width=1,
        )
        # Subtle top specular edge catch-light.
        inset = max(4, r)
        if x2 - inset > x1 + inset:
            c.create_line(
                x1 + inset,
                y1 + 1,
                x2 - inset,
                y1 + 1,
                fill=t.bevel_light,
                width=1,
            )


class BeveledButton(tk.Canvas):
    """3D-beveled Canvas button with text swaps, animated checkmark & spin kick.

    Implements ttk-compatible `.state()` so existing smoke tests work cleanly.
    """

    def __init__(
        self,
        parent: tk.Misc,
        animator: Animator,
        text: str,
        command: Callable[[], None],
        variant: str = "secondary",
        icon: str | None = None,
        height: int = 38,
        width: int | None = None,
        surface_key: str = "surface",
        on_disabled_click: Callable[[], None] | None = None,
    ):
        super().__init__(
            parent,
            height=height,
            width=width or 100,
            highlightthickness=0,
            borderwidth=0,
            takefocus=True,
            cursor="hand2",
        )
        self._animator = animator
        self._text = text
        self._prev_text: str | None = None
        self._swap_progress = 1.0
        self._command = command
        self._on_disabled_click = on_disabled_click
        self._variant = variant
        self._icon = icon
        self._surface_key = surface_key
        self._theme = THEMES["obsidian"]
        self._fonts = build_fonts(self.winfo_toplevel(), self._theme)

        self._disabled = False
        self._hovered = False
        self._pressed = False
        self._focused = False

        # Animation state
        self._hover_t = 0.0
        self._check_progress = 0.0
        self._showing_check = False
        self._spin_angle = 0.0
        self._uid = f"btn_{id(self)}"

        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)
        self.bind("<KeyPress-space>", self._on_key_activate)
        self.bind("<KeyPress-Return>", self._on_key_activate)

    # ttk-compatible state() API
    def state(self, statespec: list[str] | tuple[str, ...] | None = None) -> tuple[str, ...]:
        if statespec is not None:
            for item in statespec:
                if item == "disabled":
                    self.set_disabled(True)
                elif item == "!disabled":
                    self.set_disabled(False)
        return ("disabled",) if self._disabled else ()

    def set_disabled(self, disabled: bool) -> None:
        if self._disabled == disabled:
            return
        self._disabled = disabled
        self._pressed = False
        self.configure(cursor="arrow" if disabled else "hand2")
        self._redraw()

    def set_icon(self, icon: str | None) -> None:
        self._icon = icon
        self._redraw()

    def set_text(self, new_text: str, animate: bool = True) -> None:
        if new_text == self._text:
            return
        old = self._text
        self._text = new_text
        if not animate:
            self._prev_text = None
            self._swap_progress = 1.0
            self._redraw()
            return
        self._prev_text = old
        self._swap_progress = 0.0

        def step(p: float) -> None:
            self._swap_progress = p
            self._redraw()

        def done() -> None:
            self._prev_text = None
            self._swap_progress = 1.0
            self._redraw()

        self._animator.animate(
            f"{self._uid}_swap",
            170,
            step,
            on_done=done,
            easing=ease_in_out_cubic,
        )

    def play_success_check(self, confirm_label: str = "Copied", restore_label: str | None = None) -> None:
        """Draw progressive success checkmark + halo ring + text state swap."""
        base_label = restore_label if restore_label is not None else (
            self._prev_text if self._showing_check and self._prev_text else self._text
        )
        if not self._showing_check:
            self._restore_label = base_label
        target_restore = getattr(self, "_restore_label", base_label)

        self._showing_check = True
        self._check_progress = 0.0
        self.set_text(confirm_label, animate=True)

        def step(p: float) -> None:
            self._check_progress = p
            self._redraw()

        self._animator.animate(
            f"{self._uid}_check",
            280,
            step,
            easing=ease_out_cubic,
        )

        def revert() -> None:
            self._showing_check = False
            self._check_progress = 0.0
            self.set_text(target_restore, animate=True)
            self._redraw()

        self._animator.delay(f"{self._uid}_check_revert", 1350, revert)

    def play_spin_kick(self) -> None:
        """Exaggerated snappy icon rotation recoil on regenerate."""

        def step(p: float) -> None:
            self._spin_angle = 180.0 * p
            self._redraw()

        def done() -> None:
            self._spin_angle = 0.0
            self._redraw()

        self._animator.animate(
            f"{self._uid}_spin",
            260,
            step,
            on_done=done,
            easing=ease_out_back,
        )

    def apply_theme(self, theme: Theme, fonts: FontSet) -> None:
        self._theme = theme
        self._fonts = fonts
        self.configure(bg=getattr(theme, self._surface_key))
        self._redraw()

    def _on_enter(self, _event: tk.Event) -> None:
        if self._disabled:
            return
        self._hovered = True
        self._animate_hover(1.0)

    def _on_leave(self, _event: tk.Event) -> None:
        self._hovered = False
        self._pressed = False
        self._animate_hover(0.0)

    def _animate_hover(self, target: float) -> None:
        start = self._hover_t

        def step(p: float) -> None:
            self._hover_t = start + (target - start) * p
            self._redraw()

        self._animator.animate(
            f"{self._uid}_hover",
            110,
            step,
            easing=ease_out_cubic,
        )

    def _on_press(self, _event: tk.Event) -> None:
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

    def _on_focus_in(self, _event: tk.Event) -> None:
        self._focused = True
        self._redraw()

    def _on_focus_out(self, _event: tk.Event) -> None:
        self._focused = False
        self._redraw()

    def _on_key_activate(self, _event: tk.Event) -> str:
        if self._disabled:
            if self._on_disabled_click is not None:
                self._on_disabled_click()
            return "break"
        self._command()
        return "break"

    def _colors(self) -> tuple[str, str, str, str, str]:
        """Return (fill, outline, fg, lip, top_bevel)."""
        t = self._theme
        if self._disabled:
            return (
                blend_hex(t.surface, t.well, 0.55),
                t.border,
                t.fg_dim,
                t.surface,
                t.surface,
            )
        if self._showing_check and self._variant == "primary":
            base = t.strong
            fill = t.strong if not self._pressed else blend_hex(t.strong, t.bg, 0.15)
            fg = "#FFFFFF" if t.name == "swiss" else "#051912"
            return (
                fill,
                blend_hex(base, t.fg, 0.2),
                fg,
                blend_hex(base, "#000000", 0.35),
                blend_hex(base, "#FFFFFF", 0.25),
            )
        if self._variant == "primary":
            fill = (
                t.accent_pressed
                if self._pressed
                else blend_hex(t.accent, t.accent_hover, self._hover_t)
            )
            return (
                fill,
                t.accent if not self._focused else t.fg,
                t.accent_fg,
                t.accent_pressed,
                blend_hex(fill, "#FFFFFF", 0.3),
            )
        if self._variant == "ghost":
            bg_idle = getattr(t, self._surface_key)
            fill = (
                t.surface_active
                if self._pressed
                else blend_hex(bg_idle, t.surface_hover, self._hover_t)
            )
            outline = t.accent if self._focused else blend_hex(t.border, t.border_strong, self._hover_t)
            fg = t.strong if self._showing_check else blend_hex(t.fg_muted, t.fg, self._hover_t)
            return (fill, outline, fg, bg_idle, fill)

        # Secondary beveled button
        fill = (
            t.surface_active
            if self._pressed
            else blend_hex(t.surface, t.surface_hover, self._hover_t)
        )
        outline = (
            t.accent
            if self._focused
            else blend_hex(t.border_strong, t.accent, self._hover_t * 0.55)
        )
        fg = t.strong if self._showing_check else t.fg
        return (fill, outline, fg, t.bevel_shadow, t.bevel_light)

    def _redraw(self) -> None:
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 6 or h < 6:
            return
        self.delete("all")
        t = self._theme
        fill, outline, fg, lip, top_bevel = self._colors()
        r = t.ctrl_radius
        depth = 0 if self._variant == "ghost" or self._disabled else (1 if self._pressed else 2)
        press_y = 1 if self._pressed and not self._disabled else 0

        x1, y1 = 1, 1 + press_y
        x2, y2 = w - 2, h - 2 - (2 - press_y if self._variant != "ghost" and not self._disabled else 0)

        if depth > 0:
            draw_rounded_rect(
                self,
                x1,
                y1 + depth,
                x2,
                y2 + depth,
                r,
                fill=lip,
                outline="",
            )

        draw_rounded_rect(
            self,
            x1,
            y1,
            x2,
            y2,
            r,
            fill=fill,
            outline=outline,
            width=1,
        )

        if self._variant != "ghost" and not self._disabled and x2 - x1 > 12:
            inset = max(4, r)
            self.create_line(
                x1 + inset,
                y1 + 1,
                x2 - inset,
                y1 + 1,
                fill=top_bevel,
                width=1,
            )

        cy = (y1 + y2) / 2.0
        has_icon = self._icon is not None or self._showing_check
        font = self._fonts.micro if h <= 30 else self._fonts.button
        text_width = self._fonts.measure(font, self._text) if self._text else 0
        icon_gap = 18 if has_icon and self._text else 0
        total_w = text_width + icon_gap
        start_x = (w - total_w) / 2.0

        if has_icon:
            ix = start_x + (7 if self._text else 0)
            self._draw_icon(ix, cy, fg, fill)
            tx = ix + 13 + text_width / 2.0 if self._text else w / 2.0
        else:
            tx = w / 2.0

        # Text state swap animation (old slides up/out, new eases up/in)
        if self._text:
            travel = min(11.0, (y2 - y1) * 0.42)
            if self._prev_text is not None and self._swap_progress < 1.0:
                p = self._swap_progress
                old_color = blend_hex(fg, fill, min(1.0, p * 1.35))
                new_color = blend_hex(fill, fg, min(1.0, p * 1.25))
                self.create_text(
                    tx,
                    cy - travel * p,
                    text=self._prev_text,
                    fill=old_color,
                    font=font,
                )
                self.create_text(
                    tx,
                    cy + travel * (1.0 - p),
                    text=self._text,
                    fill=new_color,
                    font=font,
                )
            else:
                self.create_text(tx, cy, text=self._text, fill=fg, font=font)

    def _draw_icon(self, cx: float, cy: float, fg: str, bg_fill: str) -> None:
        if self._showing_check:
            p = self._check_progress
            # Expanding secondary-cue success halo ring
            if 0.05 < p < 0.98:
                halo_r = 6.0 + 7.5 * p
                halo_color = blend_hex(fg, bg_fill, p)
                self.create_oval(
                    cx - halo_r,
                    cy - halo_r,
                    cx + halo_r,
                    cy + halo_r,
                    outline=halo_color,
                    width=1.4,
                )
            # Progressive two-segment vector checkmark path
            p0 = (cx - 5.0, cy + 0.5)
            p1 = (cx - 1.4, cy + 4.2)
            p2 = (cx + 5.6, cy - 3.8)
            if p <= 0.42:
                frac = p / 0.42
                mx = p0[0] + (p1[0] - p0[0]) * frac
                my = p0[1] + (p1[1] - p0[1]) * frac
                self.create_line(
                    p0[0], p0[1], mx, my, fill=fg, width=2.2, capstyle=tk.ROUND
                )
            else:
                frac = min(1.0, (p - 0.42) / 0.58)
                mx = p1[0] + (p2[0] - p1[0]) * frac
                my = p1[1] + (p2[1] - p1[1]) * frac
                self.create_line(
                    p0[0],
                    p0[1],
                    p1[0],
                    p1[1],
                    mx,
                    my,
                    fill=fg,
                    width=2.2,
                    capstyle=tk.ROUND,
                    joinstyle=tk.ROUND,
                )
            return

        if self._icon == "copy":
            self.create_rectangle(
                cx - 4.5, cy - 1.5, cx + 1.5, cy + 5.0, outline=fg, width=1.5
            )
            self.create_line(
                cx - 1.5,
                cy - 4.5,
                cx + 4.5,
                cy - 4.5,
                cx + 4.5,
                cy + 2.0,
                fill=fg,
                width=1.5,
            )
        elif self._icon == "refresh":
            rad = 5.2
            a0 = 25.0 - self._spin_angle
            self.create_arc(
                cx - rad,
                cy - rad,
                cx + rad,
                cy + rad,
                start=a0,
                extent=275,
                style=tk.ARC,
                outline=fg,
                width=1.7,
            )
            # Arrowhead at tip of arc
            tip_a = math.radians(-(a0 + 275))
            tx = cx + rad * math.cos(tip_a)
            ty = cy + rad * math.sin(tip_a)
            self.create_oval(tx - 1.7, ty - 1.7, tx + 1.7, ty + 1.7, fill=fg, outline="")
        elif self._icon == "eye":
            self.create_arc(
                cx - 6.5, cy - 4.5, cx + 6.5, cy + 4.5,
                start=0, extent=180, style=tk.ARC, outline=fg, width=1.5
            )
            self.create_arc(
                cx - 6.5, cy - 4.5, cx + 6.5, cy + 4.5,
                start=180, extent=180, style=tk.ARC, outline=fg, width=1.5
            )
            self.create_oval(cx - 2.0, cy - 2.0, cx + 2.0, cy + 2.0, fill=fg, outline="")
        elif self._icon == "eye_off":
            self.create_arc(
                cx - 6.5, cy - 4.5, cx + 6.5, cy + 4.5,
                start=0, extent=180, style=tk.ARC, outline=fg, width=1.4
            )
            self.create_arc(
                cx - 6.5, cy - 4.5, cx + 6.5, cy + 4.5,
                start=180, extent=180, style=tk.ARC, outline=fg, width=1.4
            )
            self.create_line(cx - 5.5, cy + 4.5, cx + 5.5, cy - 4.5, fill=fg, width=1.7)
        elif self._icon == "theme":
            if self._theme.name == "obsidian":
                # Minimal geometric Swiss grid icon previewing alternate theme
                self.create_rectangle(cx - 4.5, cy - 4.5, cx + 4.5, cy + 4.5, outline=fg, width=1.4)
                self.create_line(cx, cy - 4.5, cx, cy + 4.5, fill=fg, width=1.2)
                self.create_line(cx - 4.5, cy, cx + 4.5, cy, fill=fg, width=1.2)
            else:
                # Crescent / terminal dot previewing Obsidian theme
                self.create_oval(cx - 4.5, cy - 4.5, cx + 4.5, cy + 4.5, outline=fg, width=1.5)
                self.create_oval(cx - 1.5, cy - 1.5, cx + 1.5, cy + 1.5, fill=self._theme.accent, outline="")
        elif self._icon == "motion":
            self.create_line(
                cx - 5.5, cy + 2.0, cx - 2.0, cy - 3.0, cx + 2.0, cy + 3.0, cx + 5.5, cy - 2.0,
                fill=fg, width=1.6, smooth=True
            )
        elif self._icon == "motion_off":
            self.create_line(cx - 5.5, cy, cx + 5.5, cy, fill=fg, width=1.6)
            self.create_oval(cx - 1.5, cy - 1.5, cx + 1.5, cy + 1.5, fill=fg, outline="")
        elif self._icon == "clear":
            self.create_line(cx - 4.0, cy - 4.0, cx + 4.0, cy + 4.0, fill=fg, width=1.7)
            self.create_line(cx - 4.0, cy + 4.0, cx + 4.0, cy - 4.0, fill=fg, width=1.7)


class PopNumber(tk.Canvas):
    """Number pop-in Canvas readout with ease_out_back vertical rise & glow."""

    def __init__(
        self,
        parent: tk.Misc,
        animator: Animator,
        text: str = "16",
        width: int = 86,
        height: int = 24,
        anchor: str = "e",
        font_key: str = "metric_md",
        surface_key: str = "surface",
    ):
        super().__init__(
            parent,
            width=width,
            height=height,
            highlightthickness=0,
            borderwidth=0,
        )
        self._animator = animator
        self._text = text
        self._anchor = anchor
        self._font_key = font_key
        self._surface_key = surface_key
        self._theme = THEMES["obsidian"]
        self._fonts = build_fonts(self.winfo_toplevel(), self._theme)
        self._color: str | None = None
        self._flash_color: str | None = None
        self._pop_p = 1.0
        self._uid = f"pop_{id(self)}"
        self.bind("<Configure>", lambda _e: self._redraw())

    def apply_theme(self, theme: Theme, fonts: FontSet) -> None:
        self._theme = theme
        self._fonts = fonts
        self.configure(bg=getattr(theme, self._surface_key))
        self._redraw()

    def set_value(
        self,
        text: str,
        color: str | None = None,
        animate: bool = True,
    ) -> None:
        changed = text != self._text
        self._text = text
        self._color = color
        if not changed or not animate:
            self._pop_p = 1.0
            self._flash_color = None
            self._redraw()
            return

        self._flash_color = self._theme.accent

        def step(p: float) -> None:
            self._pop_p = p
            self._redraw()

        def done() -> None:
            self._pop_p = 1.0
            self._flash_color = None
            self._redraw()

        self._animator.animate(
            f"{self._uid}_pop",
            210,
            step,
            on_done=done,
            easing=ease_out_back,
        )

    def _redraw(self) -> None:
        w = max(self.winfo_width(), int(self.cget("width")))
        h = max(self.winfo_height(), int(self.cget("height")))
        self.delete("all")
        t = self._theme
        base_color = self._color or t.fg
        if self._pop_p < 1.0 and self._flash_color is not None:
            glow_ratio = max(0.0, 1.0 - min(1.0, self._pop_p))
            fill = blend_hex(base_color, self._flash_color, glow_ratio * 0.7)
            dy = (1.0 - self._pop_p) * 7.5
        else:
            fill = base_color
            dy = 0.0

        font = getattr(self._fonts, self._font_key)
        if self._anchor == "e":
            x = w - 2
        elif self._anchor == "w":
            x = 2
        else:
            x = w / 2.0
        self.create_text(
            x,
            h / 2.0 + dy,
            text=self._text,
            fill=fill,
            font=font,
            anchor=self._anchor,
        )


class StatePill(tk.Canvas):
    """Status badge with vertical text state swap and semantic tinting."""

    def __init__(
        self,
        parent: tk.Misc,
        animator: Animator,
        text: str = "STRONG",
        width: int = 72,
        height: int = 22,
    ):
        super().__init__(
            parent,
            width=width,
            height=height,
            highlightthickness=0,
            borderwidth=0,
        )
        self._animator = animator
        self._text = text
        self._prev_text: str | None = None
        self._swap_p = 1.0
        self._tone = "strong"
        self._theme = THEMES["obsidian"]
        self._fonts = build_fonts(self.winfo_toplevel(), self._theme)
        self._uid = f"pill_{id(self)}"
        self.bind("<Configure>", lambda _e: self._redraw())

    def apply_theme(self, theme: Theme, fonts: FontSet) -> None:
        self._theme = theme
        self._fonts = fonts
        self.configure(bg=theme.surface)
        self._redraw()

    def set_state(self, text: str, tone: str, animate: bool = True) -> None:
        changed = text != self._text or tone != self._tone
        old = self._text
        self._text = text
        self._tone = tone
        if not changed or not animate:
            self._prev_text = None
            self._swap_p = 1.0
            self._redraw()
            return

        self._prev_text = old
        self._swap_p = 0.0

        def step(p: float) -> None:
            self._swap_p = p
            self._redraw()

        def done() -> None:
            self._prev_text = None
            self._swap_p = 1.0
            self._redraw()

        self._animator.animate(
            f"{self._uid}_swap",
            175,
            step,
            on_done=done,
            easing=ease_in_out_cubic,
        )

    def _palette(self) -> tuple[str, str, str]:
        t = self._theme
        if self._tone == "weak":
            return (t.weak_soft, t.weak, t.weak)
        if self._tone == "fair":
            return (t.fair_soft, t.fair, t.fair)
        if self._tone == "strong":
            return (t.strong_soft, t.strong, t.strong)
        return (t.well, t.border_strong, t.fg_dim)

    def _redraw(self) -> None:
        w = max(self.winfo_width(), int(self.cget("width")))
        h = max(self.winfo_height(), int(self.cget("height")))
        self.delete("all")
        bg, border, fg = self._palette()
        r = min(self._theme.ctrl_radius, h // 2)
        draw_rounded_rect(self, 1, 1, w - 2, h - 2, r, fill=bg, outline=border, width=1)
        cy = h / 2.0
        font = (self._fonts.micro[0], 8, "bold")
        if self._prev_text is not None and self._swap_p < 1.0:
            p = self._swap_p
            travel = 9.0
            self.create_text(
                w / 2.0,
                cy - travel * p,
                text=self._prev_text,
                fill=blend_hex(fg, bg, min(1.0, p * 1.3)),
                font=font,
            )
            self.create_text(
                w / 2.0,
                cy + travel * (1.0 - p),
                text=self._text,
                fill=blend_hex(bg, fg, min(1.0, p * 1.25)),
                font=font,
            )
        else:
            self.create_text(w / 2.0, cy, text=self._text, fill=fg, font=font)


class StrengthMeter(tk.Canvas):
    """Beveled Canvas entropy progress meter with 60/90-bit ticks & shimmer."""

    def __init__(self, parent: tk.Misc, animator: Animator, height: int = 10):
        super().__init__(parent, width=180, height=height, highlightthickness=0, borderwidth=0)
        self._animator = animator
        self._theme = THEMES["obsidian"]
        self._ratio = 0.0
        self._target_ratio = 0.0
        self._tone = "strong"
        self._shimmer_p = -1.0
        self.bind("<Configure>", lambda _e: self._redraw())

    def apply_theme(self, theme: Theme, _fonts: FontSet | None = None) -> None:
        self._theme = theme
        self.configure(bg=theme.surface)
        self._redraw()

    def set_level(self, ratio: float, tone: str, animate: bool = True) -> None:
        ratio = max(0.0, min(1.0, ratio))
        self._tone = tone
        start = self._ratio
        self._target_ratio = ratio
        if not animate or abs(ratio - start) < 0.002:
            self._ratio = ratio
            self._redraw()
            return

        def step(p: float) -> None:
            self._ratio = start + (ratio - start) * p
            self._redraw()

        self._animator.animate("strength_bar", 220, step, easing=ease_in_out_cubic)

    def play_shimmer(self) -> None:
        if self._ratio <= 0.05:
            return

        def step(p: float) -> None:
            self._shimmer_p = p
            self._redraw()

        def done() -> None:
            self._shimmer_p = -1.0
            self._redraw()

        self._animator.animate("strength_shimmer", 320, step, on_done=done, easing=ease_in_out_cubic)

    def _tone_color(self) -> str:
        t = self._theme
        if self._tone == "weak":
            return t.weak
        if self._tone == "fair":
            return t.fair
        if self._tone == "strong":
            return t.strong
        return t.border_strong

    def _redraw(self) -> None:
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 12 or h < 4:
            return
        self.delete("all")
        t = self._theme
        r = min(3, h // 2)
        draw_rounded_rect(self, 0, 1, w - 1, h - 1, r, fill=t.well, outline=t.border, width=1)

        fill_w = round((w - 4) * self._ratio)
        if fill_w > 2:
            bar_color = self._tone_color()
            draw_rounded_rect(
                self, 2, 2, 2 + fill_w, h - 2, max(1, r - 1), fill=bar_color, outline=""
            )
            if 0.0 <= self._shimmer_p < 1.0:
                sx = 2 + (fill_w + 36) * self._shimmer_p - 18
                x_left = max(2.0, sx - 16.0)
                x_right = min(2.0 + fill_w, sx + 16.0)
                if x_right > x_left:
                    sheen = blend_hex(bar_color, t.shimmer, 0.55)
                    self.create_rectangle(x_left, 2, x_right, h - 2, fill=sheen, outline="")

        # Threshold ticks at 60 bits (Fair) and 90 bits (Strong)
        for bits in (generator.FAIR_BITS, generator.STRONG_BITS):
            tx = round((w - 2) * (bits / generator.METER_MAX_BITS))
            self.create_line(tx, 1, tx, h - 1, fill=t.surface, width=1)


class VaultDisplay(tk.Frame):
    """Recessed beveled focal password well with skeleton, char reveal, shimmer & dissolve.

    Always keeps the real password synchronously inside `self.entry` (a viewable
    read-only `tk.Entry`) while running brief non-blocking Canvas overlays on
    `self._fx` when `reduced_motion` is off.
    """

    def __init__(
        self,
        parent: tk.Misc,
        animator: Animator,
        on_toggle_reveal: Callable[[], None],
    ):
        super().__init__(parent, height=46, highlightthickness=0, borderwidth=0)
        self.pack_propagate(False)
        self.grid_propagate(False)
        self._animator = animator
        self._theme = THEMES["obsidian"]
        self._fonts = build_fonts(self.winfo_toplevel(), self._theme)
        self._password = ""
        self._masked = False

        self._well_canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        self._well_canvas.place(relx=0.0, rely=0.0, relwidth=1.0, relheight=1.0)

        self._inner = tk.Frame(self, highlightthickness=0, borderwidth=0)
        self._inner.place(relx=0.0, rely=0.0, relwidth=1.0, relheight=1.0, x=8, y=5, width=-16, height=-10)
        self._inner.columnconfigure(0, weight=1)
        self._inner.rowconfigure(0, weight=1)

        self._entry_host = tk.Frame(self._inner, highlightthickness=0, borderwidth=0)
        self._entry_host.grid(row=0, column=0, sticky="nsew", padx=(4, 8))
        self._entry_host.columnconfigure(0, weight=1)
        self._entry_host.rowconfigure(0, weight=1)

        self.entry = tk.Entry(
            self._entry_host,
            borderwidth=0,
            highlightthickness=0,
            relief="flat",
            exportselection=False,
        )
        self.entry.configure(state="readonly")
        self.entry.grid(row=0, column=0, sticky="ew")

        # Overlay animation Canvas; mapped only while playing an active FX frame.
        self._fx = tk.Canvas(self._entry_host, highlightthickness=0, borderwidth=0)

        self.reveal_button = BeveledButton(
            self._inner,
            animator=animator,
            text="Hide",
            command=on_toggle_reveal,
            variant="ghost",
            icon="eye",
            height=30,
            width=74,
            surface_key="well",
        )
        self.reveal_button.grid(row=0, column=1, sticky="e")

        self.bind("<Configure>", lambda _e: self._draw_well())

    def apply_theme(self, theme: Theme, fonts: FontSet) -> None:
        self._theme = theme
        self._fonts = fonts
        self.configure(bg=theme.surface)
        self._well_canvas.configure(bg=theme.surface)
        self._inner.configure(bg=theme.well)
        self._entry_host.configure(bg=theme.well)
        self._fx.configure(bg=theme.well)
        self.entry.configure(
            bg=theme.well,
            readonlybackground=theme.well,
            disabledbackground=theme.well,
            fg=theme.fg,
            insertbackground=theme.accent,
            selectbackground=theme.accent,
            selectforeground=theme.accent_fg,
            font=fonts.vault,
        )
        self.reveal_button.apply_theme(theme, fonts)
        self._draw_well()

    def set_masked(self, masked: bool, animate: bool = True) -> None:
        self._masked = masked
        # Immediately cancel any reveal animation so toggling Hide never flashes plaintext.
        self._animator.cancel("vault_fx")
        self._hide_fx()
        self.entry.configure(show=MASK_CHARACTER if masked else "")
        self.reveal_button.set_icon("eye_off" if masked else "eye")
        self.reveal_button.set_text("Show" if masked else "Hide", animate=animate)

    def set_password(self, password: str, masked: bool, animate: bool = True) -> None:
        """Synchronously store password in self.entry, then run reveal choreography."""
        self._password = password
        self._masked = masked
        self.entry.configure(state="normal")
        self.entry.delete(0, tk.END)
        self.entry.insert(0, password)
        self.entry.configure(state="readonly", show=MASK_CHARACTER if masked else "")
        self.entry.xview_moveto(0)

        self._animator.cancel("vault_fx")
        if not animate or not password:
            self._hide_fx()
            return

        # Show brief skeleton -> left-to-right character reveal -> timed shimmer sweep.
        self._show_fx()
        visible_text = (MASK_CHARACTER * len(password)) if masked else password
        preview_limit = 34
        shown = visible_text[:preview_limit]
        overflow = len(visible_text) > preview_limit

        def step(p: float) -> None:
            w = self._fx.winfo_width()
            h = self._fx.winfo_height()
            if w < 10 or h < 10:
                return
            self._fx.delete("all")
            t = self._theme
            cy = h / 2.0

            # Phase 1: Brief skeleton reveal (0.0 -> 0.22)
            if p < 0.22:
                sp = p / 0.22
                bar_base = blend_hex(t.well, t.border_strong, 0.72)
                bar_hi = blend_hex(bar_base, t.accent, 0.35)
                widths = (0.36, 0.24, 0.18)
                x = 2.0
                for idx, frac in enumerate(widths):
                    bw = max(24.0, (w - 18) * frac)
                    pulse = 0.5 + 0.5 * math.sin(sp * math.pi + idx * 0.9)
                    col = blend_hex(bar_base, bar_hi, pulse)
                    draw_rounded_rect(self._fx, x, cy - 7, x + bw, cy + 7, 4, fill=col, outline="")
                    x += bw + 8.0
                return

            # Phase 2: Character text reveal (0.22 -> 0.72)
            # Phase 3: Timed shimmer sweep (0.72 -> 1.0)
            reveal_p = min(1.0, (p - 0.22) / 0.50)
            n = max(1, len(shown))
            locked_count = int(reveal_p * n)
            char_font = self._fonts.vault
            char_w = max(9, self._fonts.measure(char_font, "M"))
            max_chars = max(1, int((w - 6) // char_w))
            render_str = shown[:max_chars]

            for i, ch in enumerate(render_str):
                cx = 2 + i * char_w
                if i < locked_count:
                    if masked:
                        color = t.fg_muted
                    else:
                        kind = generator.classify_character(ch)
                        color = {
                            "upper": t.char_upper,
                            "lower": t.char_lower,
                            "digit": t.char_digit,
                            "symbol": t.char_symbol,
                        }[kind]
                    glyph = ch
                else:
                    # Never leak plaintext while masked!
                    if masked:
                        glyph = "\u00b7"
                        color = blend_hex(t.fg_dim, t.accent, 0.45)
                    else:
                        idx = (i * 7 + int(reveal_p * 37)) % len(SCRAMBLE_ALPHABET)
                        glyph = SCRAMBLE_ALPHABET[idx]
                        color = t.accent if i == locked_count else t.fg_dim
                self._fx.create_text(
                    cx,
                    cy,
                    text=glyph,
                    fill=color,
                    font=char_font,
                    anchor="w",
                )

            if overflow and locked_count >= len(render_str):
                self._fx.create_text(
                    w - 4,
                    cy,
                    text="\u2026",
                    fill=t.fg_dim,
                    font=char_font,
                    anchor="e",
                )

            if p >= 0.72:
                shimmer_p = (p - 0.72) / 0.28
                self._draw_shimmer_band(w, h, shimmer_p)

        self._animator.animate(
            "vault_fx",
            410,
            step,
            on_done=self._hide_fx,
            easing=lambda u: u,
        )

    def play_shimmer(self) -> None:
        """Run a crisp standalone diagonal shimmer sweep across the vault."""
        if not self._password:
            return
        self._animator.cancel("vault_fx")
        self._show_fx()
        visible_text = (MASK_CHARACTER * len(self._password)) if self._masked else self._password

        def step(p: float) -> None:
            w = self._fx.winfo_width()
            h = self._fx.winfo_height()
            if w < 10 or h < 10:
                return
            self._fx.delete("all")
            self._fx.create_text(
                2,
                h / 2.0,
                text=visible_text,
                fill=self._theme.fg,
                font=self._fonts.vault,
                anchor="w",
            )
            self._draw_shimmer_band(w, h, p)

        self._animator.animate(
            "vault_fx",
            270,
            step,
            on_done=self._hide_fx,
            easing=ease_in_out_cubic,
        )

    def play_dissolve(self, on_done: Callable[[], None] | None = None) -> None:
        """Dissolve/stipple clear effect over the vault well."""
        self._animator.cancel("vault_fx")
        self._show_fx()
        stipples = ("gray75", "gray50", "gray25", "gray12")

        def step(p: float) -> None:
            w = self._fx.winfo_width()
            h = self._fx.winfo_height()
            if w < 10 or h < 10:
                return
            self._fx.delete("all")
            t = self._theme
            idx = min(len(stipples) - 1, int(p * len(stipples)))
            tint = blend_hex(t.accent_soft, t.well, p)
            # Combine Tk stipple pattern + stepped fade tiles for Aqua/X11/Win32 parity.
            self._fx.create_rectangle(
                0, 0, w, h, fill=tint, outline="", stipple=stipples[idx]
            )
            cols = 14
            cell_w = max(8.0, w / cols)
            for c_i in range(cols):
                threshold = (c_i % 5) * 0.14 + 0.15
                if p < 1.0 - threshold * 0.45:
                    x1 = c_i * cell_w + 1
                    tile_color = blend_hex(t.border_strong, t.well, min(1.0, p * 1.2))
                    self._fx.create_rectangle(
                        x1, 4, x1 + cell_w - 3, h - 4, fill=tile_color, outline="", stipple=stipples[idx]
                    )

        def finish() -> None:
            self._hide_fx()
            if on_done is not None:
                on_done()

        self._animator.animate(
            "vault_fx",
            240,
            step,
            on_done=finish,
            easing=ease_out_cubic,
        )

    def _draw_shimmer_band(self, w: int, h: int, progress: float) -> None:
        band_w = 56.0
        cx = -band_w + (w + band_w * 2.0) * progress
        skew = 16.0
        sheen = blend_hex(self._theme.well, self._theme.shimmer, 0.24)
        core = blend_hex(self._theme.well, self._theme.shimmer, 0.42)
        self._fx.create_polygon(
            cx - band_w / 2, h,
            cx - band_w / 2 + skew, 0,
            cx + band_w / 2 + skew, 0,
            cx + band_w / 2, h,
            fill=sheen,
            outline="",
            stipple="gray50",
        )
        self._fx.create_polygon(
            cx - 10, h,
            cx - 10 + skew, 0,
            cx + 10 + skew, 0,
            cx + 10, h,
            fill=core,
            outline="",
            stipple="gray25",
        )

    def _show_fx(self) -> None:
        self._fx.place(relx=0.0, rely=0.0, relwidth=1.0, relheight=1.0)
        tk.Misc.lift(self._fx)

    def _hide_fx(self) -> None:
        try:
            self._fx.delete("all")
            self._fx.place_forget()
        except tk.TclError:
            pass

    def _draw_well(self) -> None:
        c = self._well_canvas
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 10 or h < 10:
            return
        c.delete("all")
        t = self._theme
        r = t.ctrl_radius
        draw_rounded_rect(c, 1, 1, w - 2, h - 2, r, fill=t.well, outline=t.border_strong, width=1)
        # Sunken top inner shadow & bottom inner highlight for authentic recessed well feel
        inset = max(4, r)
        if w - 2 - inset > 1 + inset:
            c.create_line(1 + inset, 2, w - 2 - inset, 2, fill=t.bevel_shadow, width=1)
            c.create_line(1 + inset, h - 2, w - 2 - inset, h - 2, fill=t.bevel_light, width=1)


class LengthSlider(tk.Canvas):
    """Custom sculpted beveled Canvas slider for password length (4..128)."""

    MILESTONES = (8, 16, 24, 32, 64, 96, 128)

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
            height=30,
            highlightthickness=0,
            borderwidth=0,
            cursor="hand2",
            takefocus=True,
        )
        self._low = low
        self._high = high
        self._value = 16
        self._on_change = on_change
        self._theme = THEMES["obsidian"]
        self._hovered = False
        self._dragging = False
        self._pad = 12

        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Left>", lambda _e: self._step(-1))
        self.bind("<Right>", lambda _e: self._step(1))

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
        w = max(1, self.winfo_width() - 2 * self._pad)
        ratio = max(0.0, min(1.0, (x - self._pad) / w))
        return round(self._low + ratio * (self._high - self._low))

    def _value_to_x(self, value: float) -> float:
        w = max(1, self.winfo_width() - 2 * self._pad)
        ratio = (value - self._low) / max(1, self._high - self._low)
        return self._pad + ratio * w

    def _step(self, delta: int) -> str:
        nxt = max(self._low, min(self._high, self._value + delta))
        if nxt != self._value:
            self._value = nxt
            self._redraw()
            self._on_change(nxt)
        return "break"

    def _on_enter(self, _e: tk.Event) -> None:
        self._hovered = True
        self._redraw()

    def _on_leave(self, _e: tk.Event) -> None:
        self._hovered = False
        self._redraw()

    def _on_press(self, event: tk.Event) -> None:
        self.focus_set()
        self._dragging = True
        self._update_from_x(event.x)

    def _on_drag(self, event: tk.Event) -> None:
        if self._dragging:
            self._update_from_x(event.x)

    def _on_release(self, _event: tk.Event) -> None:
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
        if w < 30 or h < 12:
            return
        self.delete("all")
        t = self._theme
        cy = h / 2.0 - 2.0
        x1 = self._pad
        x2 = w - self._pad

        # Recessed track
        draw_rounded_rect(self, x1, cy - 3, x2, cy + 3, 3, fill=t.well, outline=t.border, width=1)

        # Milestone tick marks
        for mark in self.MILESTONES:
            mx = self._value_to_x(mark)
            passed = mark <= self._value
            self.create_line(
                mx,
                cy + 6,
                mx,
                cy + 10,
                fill=t.accent if passed else t.border_strong,
                width=1,
            )

        # Active accent fill
        tx = self._value_to_x(self._value)
        if tx > x1 + 2:
            draw_rounded_rect(self, x1 + 1, cy - 2, tx, cy + 2, 2, fill=t.accent, outline="")

        # Sculpted 3D thumb
        tr = 8.0 if (self._hovered or self._dragging) else 7.0
        if self._dragging or self._hovered:
            halo = blend_hex(t.surface, t.accent, 0.28)
            self.create_oval(tx - tr - 3, cy - tr - 3, tx + tr + 3, cy + tr + 3, fill=halo, outline="")
        self.create_oval(tx - tr, cy - tr + 1.5, tx + tr, cy + tr + 1.5, fill=t.bevel_shadow, outline="")
        self.create_oval(
            tx - tr,
            cy - tr,
            tx + tr,
            cy + tr,
            fill=t.surface if t.name == "swiss" else t.surface_active,
            outline=t.accent,
            width=2.0,
        )
        self.create_oval(tx - 2.4, cy - 2.4, tx + 2.4, cy + 2.4, fill=t.accent, outline="")


class ToggleChip(tk.Canvas):
    """Generous hit-area beveled toggle card synced with a tk.BooleanVar."""

    def __init__(
        self,
        parent: tk.Misc,
        animator: Animator,
        variable: tk.BooleanVar,
        title: str,
        subtitle: str = "",
        badge: str = "",
        height: int = 48,
        surface_key: str = "surface",
    ):
        super().__init__(
            parent,
            width=220,
            height=height,
            highlightthickness=0,
            borderwidth=0,
            cursor="hand2",
            takefocus=True,
        )
        self._animator = animator
        self._var = variable
        self._title = title
        self._subtitle = subtitle
        self._badge = badge
        self._surface_key = surface_key
        self._theme = THEMES["obsidian"]
        self._fonts = build_fonts(self.winfo_toplevel(), self._theme)
        self._hovered = False
        self._focused = False
        self._active_t = 1.0 if variable.get() else 0.0
        self._uid = f"chip_{id(self)}"

        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonRelease-1>", self._toggle)
        self.bind("<KeyPress-space>", self._toggle)
        self.bind("<KeyPress-Return>", self._toggle)
        self.bind("<FocusIn>", lambda _e: self._set_focus(True))
        self.bind("<FocusOut>", lambda _e: self._set_focus(False))

        variable.trace_add("write", lambda *_: self.sync_from_var(animate=True))

    def set_badge(self, text: str) -> None:
        if text != self._badge:
            self._badge = text
            self._redraw()

    def apply_theme(self, theme: Theme, fonts: FontSet) -> None:
        self._theme = theme
        self._fonts = fonts
        self.configure(bg=getattr(theme, self._surface_key))
        self._redraw()

    def sync_from_var(self, animate: bool = True) -> None:
        target = 1.0 if self._var.get() else 0.0
        if not animate:
            self._active_t = target
            self._redraw()
            return
        start = self._active_t
        if abs(target - start) < 0.01:
            self._active_t = target
            self._redraw()
            return

        def step(p: float) -> None:
            self._active_t = start + (target - start) * p
            self._redraw()

        self._animator.animate(
            f"{self._uid}_toggle",
            150,
            step,
            easing=ease_in_out_cubic,
        )

    def _toggle(self, _event: tk.Event | None = None) -> str:
        self._var.set(not self._var.get())
        return "break"

    def _on_enter(self, _e: tk.Event) -> None:
        self._hovered = True
        self._redraw()

    def _on_leave(self, _e: tk.Event) -> None:
        self._hovered = False
        self._redraw()

    def _set_focus(self, focused: bool) -> None:
        self._focused = focused
        self._redraw()

    def _redraw(self) -> None:
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 20 or h < 16:
            return
        self.delete("all")
        t = self._theme
        a = self._active_t
        r = t.ctrl_radius

        bg_off = t.surface_hover if self._hovered else t.well
        bg_on = blend_hex(t.accent_soft, t.surface_hover, 0.25 if self._hovered else 0.0)
        fill = blend_hex(bg_off, bg_on, a)

        border_off = t.border_strong if self._hovered else t.border
        border_on = t.accent if self._hovered or self._focused else t.accent_border
        outline = t.accent if self._focused else blend_hex(border_off, border_on, a)

        # Subtle beveled drop shadow when active
        if a > 0.2:
            draw_rounded_rect(self, 1, 2, w - 2, h - 1, r, fill=t.bevel_shadow, outline="")
        draw_rounded_rect(self, 1, 1, w - 2, h - 3, r, fill=fill, outline=outline, width=1)

        cy = (h - 2) / 2.0

        # Left toggle pill switch (slides smoothly with active_t)
        sw_x1, sw_y1 = 11, cy - 8
        sw_w, sw_h = 28, 16
        track_col = blend_hex(t.border_strong, t.accent, a)
        draw_rounded_rect(self, sw_x1, sw_y1, sw_x1 + sw_w, sw_y1 + sw_h, 8, fill=track_col, outline="")
        knob_x = sw_x1 + 8 + (sw_w - 16) * a
        knob_col = t.accent_fg if a > 0.55 else t.surface
        self.create_oval(knob_x - 5.5, cy - 5.5, knob_x + 5.5, cy + 5.5, fill=knob_col, outline="")

        # Text block
        text_x = sw_x1 + sw_w + 10
        title_col = blend_hex(t.fg_muted, t.fg, a)
        if self._subtitle:
            self.create_text(
                text_x,
                cy - 7,
                text=self._title,
                fill=title_col,
                font=self._fonts.chip_glyph,
                anchor="w",
            )
            self.create_text(
                text_x,
                cy + 8,
                text=self._subtitle,
                fill=t.fg_dim if a < 0.5 else t.fg_muted,
                font=self._fonts.chip_label,
                anchor="w",
            )
        else:
            self.create_text(
                text_x,
                cy,
                text=self._title,
                fill=title_col,
                font=self._fonts.chip_glyph,
                anchor="w",
            )

        # Right count/telemetry pill
        if self._badge:
            badge_font = self._fonts.micro
            bw = max(28, self._fonts.measure(badge_font, self._badge) + 12)
            bx2 = w - 10
            bx1 = bx2 - bw
            b_bg = blend_hex(t.surface, t.accent_soft, a)
            b_fg = blend_hex(t.fg_dim, t.accent, a)
            draw_rounded_rect(
                self, bx1, cy - 9, bx2, cy + 9, min(4, r), fill=b_bg, outline=blend_hex(t.border, t.accent_border, a), width=1
            )
            self.create_text((bx1 + bx2) / 2.0, cy, text=self._badge, fill=b_fg, font=badge_font)


class GooeyDrawerToggle(tk.Canvas):
    """Expandable '+' drawer header featuring an organic gooey '+' morph animation."""

    def __init__(
        self,
        parent: tk.Misc,
        animator: Animator,
        on_toggle: Callable[[], None],
    ):
        super().__init__(
            parent,
            width=260,
            height=36,
            highlightthickness=0,
            borderwidth=0,
            cursor="hand2",
            takefocus=True,
        )
        self._animator = animator
        self._on_toggle = on_toggle
        self._theme = THEMES["obsidian"]
        self._fonts = build_fonts(self.winfo_toplevel(), self._theme)
        self._expanded = False
        self._morph_p = 0.0
        self._hovered = False
        self._summary = ""

        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonRelease-1>", self._handle_click)
        self.bind("<KeyPress-space>", self._handle_click)
        self.bind("<KeyPress-Return>", self._handle_click)

    def apply_theme(self, theme: Theme, fonts: FontSet) -> None:
        self._theme = theme
        self._fonts = fonts
        self.configure(bg=theme.surface)
        self._redraw()

    def set_summary(self, text: str) -> None:
        if text != self._summary:
            self._summary = text
            self._redraw()

    def set_expanded(self, expanded: bool, animate: bool = True) -> None:
        self._expanded = expanded
        start = self._morph_p
        target = 1.0 if expanded else 0.0
        if not animate:
            self._morph_p = target
            self._redraw()
            return

        def step(p: float) -> None:
            self._morph_p = start + (target - start) * p
            self._redraw()

        self._animator.animate(
            "gooey_plus",
            250,
            step,
            easing=ease_in_out_cubic,
        )

    def _on_enter(self, _e: tk.Event) -> None:
        self._hovered = True
        self._redraw()

    def _on_leave(self, _e: tk.Event) -> None:
        self._hovered = False
        self._redraw()

    def _handle_click(self, _e: tk.Event) -> str:
        self._on_toggle()
        return "break"

    def _redraw(self) -> None:
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 40 or h < 16:
            return
        self.delete("all")
        t = self._theme
        p = self._morph_p
        cy = h / 2.0

        fill = t.surface_hover if self._hovered else t.surface
        draw_rounded_rect(self, 0, 0, w - 1, h - 1, t.ctrl_radius, fill=fill, outline="")

        # Gooey '+' emblem on left: capsule lobes stretch with metaball waist while rotating 45 deg
        gx, gy = 18.0, cy
        goo_swell = math.sin(math.pi * p)  # peaks mid-morph for organic gooey bridge
        pill_r = 12.0 + 1.8 * goo_swell
        pill_bg = blend_hex(t.well, t.accent_soft, p)
        pill_outline = blend_hex(t.border_strong, t.accent, max(p, 0.55 if self._hovered else 0.0))

        # Subtle outer goo halo during mid-transition
        if goo_swell > 0.04:
            halo_r = pill_r + 3.5 * goo_swell
            self.create_oval(
                gx - halo_r,
                gy - halo_r,
                gx + halo_r,
                gy + halo_r,
                fill=blend_hex(t.surface, t.accent, 0.22 * goo_swell),
                outline="",
            )

        self.create_oval(
            gx - pill_r,
            gy - pill_r,
            gx + pill_r,
            gy + pill_r,
            fill=pill_bg,
            outline=pill_outline,
            width=1.2,
        )

        # Two rotating capsule arms + gooey central metaball web
        angle = math.radians(45.0 * p)
        arm = 5.4 + 0.9 * goo_swell
        glyph_col = blend_hex(t.fg, t.accent, max(p, 0.4 if self._hovered else 0.0))
        # Central gooey blob bridging the crossing bars
        blob_r = 2.0 + 2.1 * goo_swell
        self.create_oval(
            gx - blob_r, gy - blob_r, gx + blob_r, gy + blob_r, fill=glyph_col, outline=""
        )
        for base_a in (0.0, math.pi / 2.0):
            ang = base_a + angle
            dx = arm * math.cos(ang)
            dy = arm * math.sin(ang)
            self.create_line(
                gx - dx,
                gy - dy,
                gx + dx,
                gy + dy,
                fill=glyph_col,
                width=2.2,
                capstyle=tk.ROUND,
            )

        # Title + collapsed policy summary
        title_text = "ADVANCED POLICY & AUTO-CLEAR" if t.mono_first else "Advanced Policy & Auto-Clear"
        self.create_text(
            40,
            cy - (6 if self._summary and p < 0.65 else 0),
            text=title_text,
            fill=t.fg,
            font=self._fonts.section,
            anchor="w",
        )
        if self._summary and p < 0.85:
            sum_col = blend_hex(t.fg_dim, fill, p)
            self.create_text(
                40,
                cy + 8,
                text=self._summary,
                fill=sum_col,
                font=self._fonts.micro,
                anchor="w",
            )


class ClipboardBar(tk.Canvas):
    """Footer telemetry readout with countdown progress & dissolve/stipple clear."""

    def __init__(self, parent: tk.Misc, animator: Animator, status_var: tk.StringVar):
        super().__init__(parent, width=220, height=24, highlightthickness=0, borderwidth=0)
        self._animator = animator
        self._status_var = status_var
        self._theme = THEMES["obsidian"]
        self._fonts = build_fonts(self.winfo_toplevel(), self._theme)
        self._progress = 0.0
        self._dissolve_p = -1.0

        self.bind("<Configure>", lambda _e: self._redraw())
        status_var.trace_add("write", lambda *_: self._redraw())

    def apply_theme(self, theme: Theme, fonts: FontSet) -> None:
        self._theme = theme
        self._fonts = fonts
        self.configure(bg=theme.bg)
        self._redraw()

    def set_progress(self, ratio: float) -> None:
        self._progress = max(0.0, min(1.0, ratio))
        self._redraw()

    def play_dissolve(self) -> None:
        """Stipple-dissolve wipe when the clipboard clears."""

        def step(p: float) -> None:
            self._dissolve_p = p
            self._redraw()

        def done() -> None:
            self._dissolve_p = -1.0
            self._redraw()

        self._animator.animate(
            "clipboard_dissolve",
            320,
            step,
            on_done=done,
            easing=ease_out_cubic,
        )

    def _redraw(self) -> None:
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 20 or h < 10:
            return
        self.delete("all")
        t = self._theme
        text = self._status_var.get() or "Ready · Passwords stay in memory only"
        active = self._progress > 0.0

        # Subtle recessed telemetry pill when active or dissolving
        if active or self._dissolve_p >= 0.0:
            draw_rounded_rect(self, 0, 2, w - 1, h - 2, t.ctrl_radius, fill=t.surface, outline=t.border, width=1)
        if active:
            bar_w = max(4, round((w - 4) * self._progress))
            self.create_rectangle(2, h - 4, 2 + bar_w, h - 2, fill=t.accent, outline="")

        # Status dot
        dot_col = (
            t.accent
            if active
            else (t.strong if "cleared" in text.lower() else t.fg_dim)
        )
        self.create_oval(8, h / 2 - 3, 14, h / 2 + 3, fill=dot_col, outline="")
        self.create_text(
            21,
            h / 2 - (1 if active else 0),
            text=text,
            fill=t.fg if active else t.fg_muted,
            font=self._fonts.micro,
            anchor="w",
        )

        # Stipple dissolve sweep overlay when clipboard clears
        if 0.0 <= self._dissolve_p < 1.0:
            stipples = ("gray75", "gray50", "gray25", "gray12")
            idx = min(len(stipples) - 1, int(self._dissolve_p * len(stipples)))
            col = blend_hex(t.strong, t.bg, self._dissolve_p)
            self.create_rectangle(
                1, 2, w - 2, h - 2, fill=col, outline="", stipple=stipples[idx]
            )


class ToastOverlay(tk.Canvas):
    """Floating beveled toast notification with eased open/close slide transitions."""

    def __init__(self, root: tk.Tk, animator: Animator):
        super().__init__(root, width=320, height=38, highlightthickness=0, borderwidth=0)
        self._animator = animator
        self._theme = THEMES["obsidian"]
        self._fonts = build_fonts(root, self._theme)
        self._message = ""
        self._tone = "accent"
        self._open_p = 0.0
        self._visible = False
        self.bind("<Button-1>", lambda _e: self.dismiss())

    def apply_theme(self, theme: Theme, fonts: FontSet) -> None:
        self._theme = theme
        self._fonts = fonts
        self.configure(bg=theme.bg)
        if self._visible:
            self._redraw()

    def show(self, message: str, tone: str = "accent", duration_ms: int = 2100) -> None:
        self._message = message
        self._tone = tone
        self._animator.cancel_timer("toast_auto_hide")
        self._animator.cancel("toast_motion")

        text_w = self._fonts.measure(self._fonts.micro, message)
        w = max(210, min(460, text_w + 52))
        self.configure(width=w, height=38)
        self._visible = True

        start_p = self._open_p

        def step(p: float) -> None:
            self._open_p = start_p + (1.0 - start_p) * p
            self._position()
            self._redraw()

        self._animator.animate("toast_motion", 190, step, easing=ease_out_cubic)
        self._animator.delay("toast_auto_hide", duration_ms, self.dismiss)

    def dismiss(self) -> None:
        self._animator.cancel_timer("toast_auto_hide")
        if not self._visible:
            return
        start_p = self._open_p

        def step(p: float) -> None:
            self._open_p = start_p * (1.0 - p)
            self._position()
            self._redraw()

        def done() -> None:
            self._visible = False
            self._open_p = 0.0
            try:
                self.place_forget()
            except tk.TclError:
                pass

        self._animator.animate("toast_motion", 150, step, on_done=done, easing=ease_in_out_cubic)

    def _position(self) -> None:
        offset = round((1.0 - self._open_p) * 24.0)
        self.place(relx=0.5, rely=1.0, anchor="s", y=-14 + offset)
        tk.Misc.lift(self)

    def _tone_color(self) -> str:
        t = self._theme
        return {
            "strong": t.strong,
            "fair": t.fair,
            "weak": t.weak,
        }.get(self._tone, t.accent)

    def _redraw(self) -> None:
        w = int(self.cget("width"))
        h = int(self.cget("height"))
        self.delete("all")
        t = self._theme
        accent = self._tone_color()
        r = t.ctrl_radius

        draw_rounded_rect(self, 2, 4, w - 2, h - 1, r, fill=t.bevel_shadow, outline="")
        draw_rounded_rect(self, 1, 1, w - 3, h - 4, r, fill=t.surface, outline=accent, width=1)
        # Animated left accent bar wipe
        bar_h = max(4, round((h - 12) * max(0.2, self._open_p)))
        cy = (h - 3) / 2.0
        self.create_rectangle(6, cy - bar_h / 2.0, 9, cy + bar_h / 2.0, fill=accent, outline="")

        # Crisp status icon + text
        if self._tone == "strong":
            self.create_line(17, cy + 0.5, 20, cy + 3.5, 25, cy - 3.0, fill=accent, width=1.8, capstyle=tk.ROUND)
        else:
            self.create_oval(18, cy - 3, 24, cy + 3, fill=accent, outline="")

        self.create_text(
            32,
            cy,
            text=self._message,
            fill=t.fg,
            font=self._fonts.micro,
            anchor="w",
        )


# -- Main Application --------------------------------------------------------


class PasswordGeneratorApp:
    """Redesigned desktop Password Generator window with dual themes & motion."""

    def __init__(self, root: tk.Tk, settings_file: Path | str | None = None):
        self.root = root
        self.settings_file = Path(settings_file) if settings_file is not None else None
        # "aqua" on macOS, "win32" on Windows, "x11" on Linux.
        self.windowing = root.tk.call("tk", "windowingsystem")
        saved = settings.load_settings(self.settings_file)

        self.vars: dict[str, tk.Variable] = {}
        for name, default in settings.DEFAULTS.items():
            if isinstance(default, bool):
                self.vars[name] = tk.BooleanVar(root, value=saved[name])
            else:
                self.vars[name] = tk.StringVar(root, value=str(saved[name]))

        # Last valid numeric values (kept so invalid half-typed boxes never break save).
        self.numbers: dict[str, int] = {name: saved[name] for name in settings.LIMITS}
        self.strength = tk.StringVar(root)
        self.message = tk.StringVar(root)
        self.status = tk.StringVar(root)
        self.entries: list[tk.Entry] = []

        # Clipboard auto-clear tracking (stored in memory only, never persisted).
        self._copied: str | None = None
        self._clear_job: str | None = None
        self._clear_deadline: float | None = None
        self._clear_total: int = 0

        # UI state
        self._drawer_open = False
        self._last_problem: str | None = None
        self._ready = False
        self._batch_rows: list[tuple[tk.Frame, tk.Label, tk.Entry, BeveledButton]] = []

        self.theme: Theme = THEMES[saved["theme"]]
        self.fonts: FontSet = build_fonts(root, self.theme)
        self.animator = Animator(root, lambda: bool(self.vars["reduced_motion"].get()))
        self.tooltips = HoverTooltipManager(root, self.animator)

        root.title("Password Generator")
        root.minsize(580, 520)

        self._build_widgets()
        self.apply_theme(animate_toast=False)

        for name, variable in self.vars.items():
            if name == "theme":
                variable.trace_add("write", lambda *_: self._on_theme_var())
            elif name == "reduced_motion":
                variable.trace_add("write", lambda *_: self._on_motion_var())
            elif name == "show_passwords":
                variable.trace_add("write", lambda *_: self.apply_mask())
            else:
                variable.trace_add("write", lambda *_: self.refresh())

        self.refresh()
        self._ready = True

        # Generate an initial password if default/saved settings are valid.
        if not self.problem():
            self.generate(animate=False)

        self._bind_shortcuts()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Destroy>", self._on_root_destroy, add="+")
        if self.windowing == "aqua":
            # Cmd+Q and the Quit menu item do not send WM_DELETE_WINDOW.
            root.createcommand("tk::mac::Quit", self.close)

    # -- Building the Hierarchy ----------------------------------------------

    def _build_widgets(self) -> None:
        self.main = tk.Frame(self.root, padx=14, pady=8, highlightthickness=0, borderwidth=0)
        self.main.pack(fill="both", expand=True)
        self.main.columnconfigure(0, minsize=580, weight=1)

        self._build_header(self.main).grid(row=0, column=0, sticky="ew", pady=(0, 6))
        self._build_vault_card(self.main).grid(row=1, column=0, sticky="ew", pady=(0, 6))
        self._build_pool_card(self.main).grid(row=2, column=0, sticky="ew", pady=(0, 6))
        self._build_drawer_card(self.main).grid(row=3, column=0, sticky="ew", pady=(0, 6))
        self._build_footer(self.main).grid(row=4, column=0, sticky="ew")

        self.toast = ToastOverlay(self.root, self.animator)

    def _build_header(self, parent: tk.Misc) -> tk.Frame:
        bar = tk.Frame(parent, highlightthickness=0, borderwidth=0)
        bar.columnconfigure(1, weight=1)
        self._header_bar = bar

        left = tk.Frame(bar, highlightthickness=0, borderwidth=0)
        left.grid(row=0, column=0, sticky="w")
        self._brand_left = left

        self._brand_dot = tk.Canvas(left, width=12, height=12, highlightthickness=0, borderwidth=0)
        self._brand_dot.pack(side="left", padx=(0, 7))
        self._brand_title = tk.Label(left, text="PWGEN")
        self._brand_title.pack(side="left")
        self._brand_sub = tk.Label(left, text="")
        self._brand_sub.pack(side="left", padx=(10, 0))

        right = tk.Frame(bar, highlightthickness=0, borderwidth=0)
        right.grid(row=0, column=2, sticky="e")
        self._header_right = right

        self.motion_button = BeveledButton(
            right,
            animator=self.animator,
            text="Motion",
            command=self.toggle_reduced_motion,
            variant="ghost",
            icon="motion",
            height=28,
            width=84,
            surface_key="bg",
        )
        self.motion_button.pack(side="left", padx=(0, 6))

        self.theme_button = BeveledButton(
            right,
            animator=self.animator,
            text="Obsidian",
            command=self.toggle_theme,
            variant="secondary",
            icon="theme",
            height=28,
            width=96,
            surface_key="bg",
        )
        self.theme_button.pack(side="left")
        return bar

    def _build_vault_card(self, parent: tk.Misc) -> BeveledCard:
        card = BeveledCard(parent, self.animator, pad_x=14, pad_y=8)
        self.vault_card = card
        body = card.body
        body.columnconfigure(0, weight=1)

        # Row 0: Vault micro-header + live telemetry readout
        top = tk.Frame(body, highlightthickness=0, borderwidth=0)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        top.columnconfigure(1, weight=1)
        self._vault_top = top

        self._vault_heading = tk.Label(top, text="GENERATED PASSWORD")
        self._vault_heading.grid(row=0, column=0, sticky="w")

        telemetry = tk.Frame(top, highlightthickness=0, borderwidth=0)
        telemetry.grid(row=0, column=2, sticky="e")
        self._telemetry_row = telemetry

        self._pool_badge = tk.Label(telemetry, text="POOL 94")
        self._pool_badge.pack(side="left", padx=(0, 8))

        self.entropy_pop = PopNumber(
            telemetry,
            self.animator,
            text="104.9 bits",
            width=98,
            height=22,
            anchor="e",
            font_key="metric_md",
            surface_key="surface",
        )
        self.entropy_pop.pack(side="left", padx=(0, 6))

        self.strength_pill = StatePill(telemetry, self.animator, text="STRONG", width=72, height=22)
        self.strength_pill.pack(side="left")

        # Row 1: Focal password well with reveal toggle & FX overlay
        self.vault_display = VaultDisplay(body, self.animator, on_toggle_reveal=self.toggle_reveal)
        self.vault_display.grid(row=1, column=0, sticky="ew")

        # Row 2: Beveled entropy progress bar
        self.strength_meter = StrengthMeter(body, self.animator, height=8)
        self.strength_meter.grid(row=2, column=0, sticky="ew", pady=(6, 7))

        # Row 3: Inline error banner (hidden unless a constraint problem exists)
        self._error_frame = tk.Frame(body, padx=9, pady=5, highlightthickness=1)
        self._error_label = tk.Label(
            self._error_frame,
            textvariable=self.message,
            anchor="w",
            justify="left",
            wraplength=490,
        )
        self._error_label.pack(fill="x", expand=True)

        # Row 4: Primary high-frequency actions (Copy + Regenerate)
        actions = tk.Frame(body, highlightthickness=0, borderwidth=0)
        actions.grid(row=4, column=0, sticky="ew", pady=(0, 8))
        actions.columnconfigure(0, weight=3)
        actions.columnconfigure(1, weight=2)
        self._actions_row = actions

        self.copy_button = BeveledButton(
            actions,
            animator=self.animator,
            text="Copy Password",
            command=self.copy_primary,
            variant="primary",
            icon="copy",
            height=38,
            on_disabled_click=self._on_invalid_action,
        )
        self.copy_button.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.generate_button = BeveledButton(
            actions,
            animator=self.animator,
            text="Regenerate",
            command=self.generate,
            variant="secondary",
            icon="refresh",
            height=38,
            on_disabled_click=self._on_invalid_action,
        )
        self.generate_button.grid(row=0, column=1, sticky="ew")

        # Row 5: Length control (always visible in focal vault)
        length_wrap = tk.Frame(body, highlightthickness=0, borderwidth=0)
        length_wrap.grid(row=5, column=0, sticky="ew")
        length_wrap.columnconfigure(1, weight=1)
        self._length_wrap = length_wrap

        self._length_label = tk.Label(length_wrap, text="LENGTH")
        self._length_label.grid(row=0, column=0, sticky="w", padx=(0, 8))

        self.length_slider = LengthSlider(
            length_wrap,
            generator.MIN_LENGTH,
            generator.MAX_LENGTH,
            on_change=self._on_slider_change,
        )
        self.length_slider.grid(row=0, column=1, sticky="ew", padx=(0, 8))

        stepper = tk.Frame(length_wrap, highlightthickness=0, borderwidth=0)
        stepper.grid(row=0, column=2, sticky="e")
        self._length_stepper = stepper

        self._len_dec_btn = BeveledButton(
            stepper,
            animator=self.animator,
            text="\u2212",
            command=lambda: self._nudge_number("length", -1),
            variant="ghost",
            height=26,
            width=26,
        )
        self._len_dec_btn.pack(side="left")

        self.length_pop = PopNumber(
            stepper,
            self.animator,
            text=str(self.numbers["length"]),
            width=48,
            height=26,
            anchor="center",
            font_key="metric_lg",
            surface_key="surface",
        )
        self.length_pop.pack(side="left", padx=2)

        self._len_inc_btn = BeveledButton(
            stepper,
            animator=self.animator,
            text="+",
            command=lambda: self._nudge_number("length", 1),
            variant="ghost",
            height=26,
            width=26,
        )
        self._len_inc_btn.pack(side="left", padx=(0, 6))

        self.length_entry = tk.Entry(
            stepper,
            textvariable=self.vars["length"],
            width=4,
            justify="center",
            borderwidth=0,
            highlightthickness=1,
        )
        self.length_entry.pack(side="left", ipady=3)

        # Row 6: Scrollable Batch List (shown automatically only when quantity > 1)
        self.results_area = self._build_batch_results(body)
        self.results_area.grid(row=6, column=0, sticky="ew", pady=(6, 0))
        self.results_area.grid_remove()

        return card

    def _build_batch_results(self, parent: tk.Misc) -> tk.Frame:
        area = tk.Frame(parent, highlightthickness=0, borderwidth=0)
        area.columnconfigure(0, weight=1)
        area.rowconfigure(1, weight=1)

        self._batch_header = tk.Label(area, text="ADDITIONAL BATCH PASSWORDS")
        self._batch_header.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))

        self.canvas = tk.Canvas(
            area,
            width=440,
            height=84,
            highlightthickness=1,
            borderwidth=0,
            yscrollincrement=20,
        )
        self.canvas.grid(row=1, column=0, sticky="nsew")

        self._batch_scroll = tk.Scrollbar(area, orient="vertical", command=self.canvas.yview)
        self._batch_scroll.grid(row=1, column=1, sticky="ns")

        def show_position(first: str, last: str) -> None:
            if float(first) <= 0.0 and float(last) >= 1.0:
                self._batch_scroll.grid_remove()
            else:
                self._batch_scroll.grid()
            self._batch_scroll.set(first, last)

        self.canvas.configure(yscrollcommand=show_position)

        self.results = tk.Frame(self.canvas, highlightthickness=0, borderwidth=0)
        self.results.columnconfigure(1, weight=1)
        window_id = self.canvas.create_window(0, 0, window=self.results, anchor="nw")
        self.results.bind(
            "<Configure>",
            lambda event: self.canvas.configure(scrollregion=(0, 0, event.width, event.height)),
        )
        self.canvas.bind(
            "<Configure>",
            lambda event: self.canvas.itemconfigure(window_id, width=event.width),
        )
        return area

    def _build_pool_card(self, parent: tk.Misc) -> BeveledCard:
        card = BeveledCard(parent, self.animator, pad_x=14, pad_y=8)
        self.pool_card = card
        body = card.body
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=1)

        header = tk.Frame(body, highlightthickness=0, borderwidth=0)
        header.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        header.columnconfigure(1, weight=1)
        self._pool_header = header

        self._pool_title = tk.Label(header, text="CHARACTER POOL")
        self._pool_title.grid(row=0, column=0, sticky="w")

        self._pool_tip = LearnMoreTrigger(
            header,
            self.tooltips,
            title="Character Pool & Entropy",
            body=(
                "Each enabled class expands the number of symbols available per character. "
                "Entropy scales as length × log₂(pool size) with repeats, or log₂(P(pool, length)) "
                "without repeats. Longer passwords from wider pools resist brute-force search exponentially."
            ),
        )
        self._pool_tip.grid(row=0, column=2, sticky="e")

        # 2x2 generous hit-area character class chips
        self.class_chips: dict[str, ToggleChip] = {}
        specs = (
            ("uppercase", "A–Z", "Uppercase letters", 1, 0, (0, 6)),
            ("lowercase", "a–z", "Lowercase letters", 1, 1, (6, 0)),
            ("digits", "0–9", "Decimal digits", 2, 0, (0, 6)),
            ("symbols", "!@#", "Punctuation & symbols", 2, 1, (6, 0)),
        )
        for name, glyph, sub, row, col, padx in specs:
            chip = ToggleChip(
                body,
                animator=self.animator,
                variable=self.vars[name],  # type: ignore[arg-type]
                title=glyph,
                subtitle=sub,
                badge="",
                height=42,
            )
            chip.grid(row=row, column=col, sticky="ew", padx=padx, pady=(0, 5))
            self.class_chips[name] = chip

        # Ambiguous exclusion row + Learn more callout
        amb_row = tk.Frame(body, highlightthickness=0, borderwidth=0)
        amb_row.grid(row=3, column=0, columnspan=2, sticky="ew")
        amb_row.columnconfigure(0, weight=1)
        self._amb_row = amb_row

        self.ambiguous_chip = ToggleChip(
            amb_row,
            animator=self.animator,
            variable=self.vars["exclude_ambiguous"],  # type: ignore[arg-type]
            title="Exclude ambiguous look-alikes",
            subtitle="Omits  0 O o 1 l I | ` ' \"",
            badge="−10",
            height=40,
        )
        self.ambiguous_chip.grid(row=0, column=0, sticky="ew")

        self._amb_tip = LearnMoreTrigger(
            amb_row,
            self.tooltips,
            title="Unambiguous Character Set",
            body=(
                "Removes 10 glyphs that look nearly identical across fonts and paper printouts: "
                "0, O, o, 1, l, I, |, `, ', and \". Useful when typing passwords on another device "
                "while losing less than 0.2 bits of entropy per character."
            ),
            label="?",
        )
        self._amb_tip.grid(row=0, column=1, sticky="e", padx=(6, 0))
        return card

    def _build_drawer_card(self, parent: tk.Misc) -> BeveledCard:
        card = BeveledCard(parent, self.animator, pad_x=12, pad_y=4)
        self.drawer_card = card
        body = card.body
        body.columnconfigure(0, weight=1)

        # Trigger bar with Gooey '+' reveal + Learn more
        header = tk.Frame(body, highlightthickness=0, borderwidth=0)
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)
        self._drawer_header = header

        self.drawer_toggle = GooeyDrawerToggle(header, self.animator, on_toggle=self.toggle_drawer)
        self.drawer_toggle.grid(row=0, column=0, sticky="ew")

        self._drawer_tip = LearnMoreTrigger(
            header,
            self.tooltips,
            title="Advanced Policy & Hygiene",
            body=(
                "Customize the exact symbol alphabet, enforce at least one character per class, "
                "forbid repeated characters, generate batches up to 20, and control automatic "
                "clipboard wiping. Only settings are saved — passwords never touch disk."
            ),
        )
        self._drawer_tip.grid(row=0, column=1, sticky="e", padx=(6, 4))

        # Smooth height-animated container clipping the expandable drawer content
        self._drawer_clip = tk.Frame(body, height=0, highlightthickness=0, borderwidth=0)
        self._drawer_clip.pack_propagate(False)
        self._drawer_clip.grid_propagate(False)
        self._drawer_clip.grid(row=1, column=0, sticky="ew")
        self._drawer_clip.grid_remove()

        content = tk.Frame(self._drawer_clip, padx=2, pady=8, highlightthickness=0, borderwidth=0)
        content.place(x=0, y=0, relwidth=1.0)
        content.columnconfigure(0, weight=1)
        content.columnconfigure(1, weight=1)
        self._drawer_content = content

        self._drawer_divider = tk.Frame(content, height=1, highlightthickness=0, borderwidth=0)
        self._drawer_divider.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 9))

        # Custom symbol set row
        sym_head = tk.Frame(content, highlightthickness=0, borderwidth=0)
        sym_head.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 4))
        sym_head.columnconfigure(1, weight=1)
        self._sym_head = sym_head

        self._sym_label = tk.Label(sym_head, text="CUSTOM SYMBOL SET")
        self._sym_label.grid(row=0, column=0, sticky="w")

        self._sym_tip = LearnMoreTrigger(
            sym_head,
            self.tooltips,
            title="Custom Symbol Sanitization",
            body=(
                "Spaces, control characters, duplicate symbols, excluded look-alikes, and "
                "characters already supplied by enabled letter/digit classes are automatically ignored."
            ),
        )
        self._sym_tip.grid(row=0, column=2, sticky="e")

        sym_row = tk.Frame(content, highlightthickness=0, borderwidth=0)
        sym_row.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        sym_row.columnconfigure(0, weight=1)
        self._sym_row = sym_row

        self.symbols_entry = tk.Entry(
            sym_row,
            textvariable=self.vars["custom_symbols"],
            borderwidth=0,
            highlightthickness=1,
        )
        self.symbols_entry.grid(row=0, column=0, sticky="ew", ipady=5, padx=(0, 6))

        self._reset_sym_btn = BeveledButton(
            sym_row,
            animator=self.animator,
            text="Reset",
            command=self._reset_custom_symbols,
            variant="ghost",
            height=28,
            width=60,
        )
        self._reset_sym_btn.grid(row=0, column=1, sticky="e")

        # Policy rule toggles (side-by-side) with delayed Learn more callout
        pol_head = tk.Frame(content, highlightthickness=0, borderwidth=0)
        pol_head.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(0, 4))
        pol_head.columnconfigure(1, weight=1)
        self._pol_head = pol_head

        self._pol_label = tk.Label(pol_head, text="POLICY RULES")
        self._pol_label.grid(row=0, column=0, sticky="w")

        self._pol_tip = LearnMoreTrigger(
            pol_head,
            self.tooltips,
            title="Policy Rules & Entropy Trade-offs",
            body=(
                "'Require each class' guarantees at least one character from every enabled set and "
                "shuffles them uniformly. Disabling 'Allow repeats' draws without replacement so "
                "length cannot exceed the pool size; entropy becomes log₂(P(pool, length))."
            ),
        )
        self._pol_tip.grid(row=0, column=2, sticky="e")

        self.require_chip = ToggleChip(
            content,
            animator=self.animator,
            variable=self.vars["require_each"],  # type: ignore[arg-type]
            title="Require each class",
            subtitle="≥1 char per enabled set",
            height=42,
        )
        self.require_chip.grid(row=4, column=0, sticky="ew", padx=(0, 6), pady=(0, 8))

        self.repeats_chip = ToggleChip(
            content,
            animator=self.animator,
            variable=self.vars["allow_repeats"],  # type: ignore[arg-type]
            title="Allow repeats",
            subtitle="Replacement sampling",
            height=42,
        )
        self.repeats_chip.grid(row=4, column=1, sticky="ew", padx=(6, 0), pady=(0, 8))

        # Quantity & Auto-clear row
        num_row = tk.Frame(content, highlightthickness=0, borderwidth=0)
        num_row.grid(row=5, column=0, columnspan=2, sticky="ew")
        num_row.columnconfigure(0, weight=1)
        num_row.columnconfigure(1, weight=2)
        self._num_row = num_row

        # Quantity control
        qty_box = tk.Frame(num_row, highlightthickness=0, borderwidth=0)
        qty_box.grid(row=0, column=0, sticky="w")
        self._qty_box = qty_box

        self._qty_label = tk.Label(qty_box, text="QUANTITY (1–20)")
        self._qty_label.pack(anchor="w", pady=(0, 3))

        qty_ctrl = tk.Frame(qty_box, highlightthickness=0, borderwidth=0)
        qty_ctrl.pack(anchor="w")
        self._qty_ctrl = qty_ctrl

        self._qty_dec = BeveledButton(
            qty_ctrl,
            animator=self.animator,
            text="\u2212",
            command=lambda: self._nudge_number("quantity", -1),
            variant="ghost",
            height=26,
            width=26,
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
        self._qty_inc = BeveledButton(
            qty_ctrl,
            animator=self.animator,
            text="+",
            command=lambda: self._nudge_number("quantity", 1),
            variant="ghost",
            height=26,
            width=26,
        )
        self._qty_inc.pack(side="left")

        # Auto-clear control + quick presets + Learn more
        clr_box = tk.Frame(num_row, highlightthickness=0, borderwidth=0)
        clr_box.grid(row=0, column=1, sticky="e")
        self._clr_box = clr_box

        clr_head = tk.Frame(clr_box, highlightthickness=0, borderwidth=0)
        clr_head.pack(fill="x", pady=(0, 3))
        self._clr_head = clr_head

        self._clr_label = tk.Label(clr_head, text="AUTO-CLEAR CLIPBOARD (SEC)")
        self._clr_label.pack(side="left")

        self._clr_tip = LearnMoreTrigger(
            clr_head,
            self.tooltips,
            title="Safe Clipboard Auto-Clear",
            body=(
                "Clears the system clipboard after the selected delay (or immediately on exit) "
                "only if the clipboard still holds the password you copied — newer text you copy "
                "elsewhere is left untouched. Set 0 to disable."
            ),
            label="?",
        )
        self._clr_tip.pack(side="left", padx=(4, 0))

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

        self._clear_presets: list[BeveledButton] = []
        for label, secs in (("15s", 15), ("30s", 30), ("60s", 60), ("Off", 0)):
            btn = BeveledButton(
                clr_ctrl,
                animator=self.animator,
                text=label,
                command=lambda v=secs: self.vars["clear_seconds"].set(str(v)),
                variant="ghost",
                height=26,
                width=38,
            )
            btn.pack(side="left", padx=(0, 3))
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

        self.clipboard_bar = ClipboardBar(top, self.animator, self.status)
        self.clipboard_bar.grid(row=0, column=0, sticky="ew")

        self.clear_now_button = BeveledButton(
            top,
            animator=self.animator,
            text="Clear",
            command=self.clear_clipboard_now,
            variant="ghost",
            icon="clear",
            height=26,
            width=68,
            surface_key="bg",
        )
        self.clear_now_button.grid(row=0, column=1, sticky="e", padx=(8, 0))
        self.clear_now_button.grid_remove()

        mod = "\u2318" if self.windowing == "aqua" else "Ctrl+"
        reveal_key = f"{mod}E" if self.windowing == "aqua" else "Ctrl+H"
        self._shortcut_hint = tk.Label(
            footer,
            text=(
                f"Enter Regen  ·  {mod}\u21e7C Copy  ·  {reveal_key} Reveal  ·  "
                f"{mod}T Theme  ·  {mod}\u21e7M Motion"
            ),
            anchor="e",
        )
        self._shortcut_hint.grid(row=1, column=0, sticky="ew", pady=(3, 0))
        return footer

    # -- Shortcuts & Input Events --------------------------------------------

    def _bind_shortcuts(self) -> None:
        r = self.root
        # Regenerate
        r.bind("<Return>", self.generate)
        r.bind("<KP_Enter>", self.generate)
        r.bind("<Control-r>", self._shortcut_generate)
        r.bind("<Control-R>", self._shortcut_generate)

        # Copy (always works via Shift+C; plain C copies password when no text is selected)
        r.bind("<Control-Shift-C>", self._shortcut_copy_force)
        r.bind("<Control-Shift-c>", self._shortcut_copy_force)
        r.bind("<Control-c>", self._shortcut_copy_smart)
        r.bind("<Control-C>", self._shortcut_copy_smart)

        # Toggle Reveal
        r.bind("<Control-h>", self._shortcut_reveal)
        r.bind("<Control-H>", self._shortcut_reveal)
        r.bind("<Control-e>", self._shortcut_reveal)
        r.bind("<Control-E>", self._shortcut_reveal)

        # Theme Switch
        r.bind("<Control-t>", self._shortcut_theme)
        r.bind("<Control-T>", self._shortcut_theme)

        # Reduced Motion toggle & dismiss overlays
        r.bind("<Control-Shift-M>", self._shortcut_motion)
        r.bind("<Control-Shift-m>", self._shortcut_motion)
        r.bind("<Escape>", self._shortcut_escape)

        if self.windowing == "aqua":
            r.bind("<Command-r>", self._shortcut_generate)
            r.bind("<Command-R>", self._shortcut_generate)
            r.bind("<Command-Shift-C>", self._shortcut_copy_force)
            r.bind("<Command-Shift-c>", self._shortcut_copy_force)
            r.bind("<Command-c>", self._shortcut_copy_smart)
            r.bind("<Command-C>", self._shortcut_copy_smart)
            # Avoid Cmd+H (macOS Hide App) and Cmd+M (macOS Minimize)
            r.bind("<Command-e>", self._shortcut_reveal)
            r.bind("<Command-E>", self._shortcut_reveal)
            r.bind("<Command-Shift-H>", self._shortcut_reveal)
            r.bind("<Command-Shift-h>", self._shortcut_reveal)
            r.bind("<Command-t>", self._shortcut_theme)
            r.bind("<Command-T>", self._shortcut_theme)
            r.bind("<Command-Shift-M>", self._shortcut_motion)
            r.bind("<Command-Shift-m>", self._shortcut_motion)

        r.bind_all("<MouseWheel>", self._on_mousewheel)
        r.bind_all("<Button-4>", self._on_mousewheel)  # Linux wheel up
        r.bind_all("<Button-5>", self._on_mousewheel)  # Linux wheel down
        try:
            r.bind_all("<TouchpadScroll>", self._on_touchpad)  # Tk 8.7+
        except tk.TclError:
            pass

    def _shortcut_generate(self, _event: tk.Event) -> str:
        self.generate()
        return "break"

    def _shortcut_copy_force(self, _event: tk.Event) -> str:
        self.copy_primary()
        return "break"

    def _shortcut_copy_smart(self, _event: tk.Event) -> str | None:
        focused = self.root.focus_get()
        if isinstance(focused, tk.Entry):
            try:
                if focused.selection_present():
                    return None  # Let native selection copy work cleanly.
            except tk.TclError:
                pass
        self.copy_primary()
        return "break"

    def _shortcut_reveal(self, _event: tk.Event) -> str:
        self.toggle_reveal()
        return "break"

    def _shortcut_theme(self, _event: tk.Event) -> str:
        self.toggle_theme()
        return "break"

    def _shortcut_motion(self, _event: tk.Event) -> str:
        self.toggle_reduced_motion()
        return "break"

    def _shortcut_escape(self, _event: tk.Event) -> None:
        self.tooltips.hide()
        self.toast.dismiss()

    # -- Theme & Reduced Motion ----------------------------------------------

    def toggle_theme(self) -> None:
        nxt = "swiss" if self.vars["theme"].get() == "obsidian" else "obsidian"
        self.vars["theme"].set(nxt)

    def toggle_reduced_motion(self) -> None:
        self.vars["reduced_motion"].set(not self.vars["reduced_motion"].get())

    def _on_theme_var(self) -> None:
        raw = str(self.vars["theme"].get()).strip().lower()
        name = raw if raw in THEMES else "obsidian"
        if name != self.theme.name:
            self.theme = THEMES[name]
            self.fonts = build_fonts(self.root, self.theme)
            self.apply_theme(animate_toast=self._ready)

    def _on_motion_var(self) -> None:
        reduced = bool(self.vars["reduced_motion"].get())
        self.motion_button.set_icon("motion_off" if reduced else "motion")
        self.motion_button.set_text("Static" if reduced else "Motion", animate=not reduced)
        if self._ready:
            msg = "Reduced motion enabled — instant transitions" if reduced else "Smooth motion enabled"
            self.toast.show(msg, tone="accent")

    def apply_theme(self, animate_toast: bool = True) -> None:
        t = self.theme
        f = self.fonts
        self.root.configure(bg=t.bg)
        self.main.configure(bg=t.bg)
        self.tooltips.apply_theme(t, f)

        # Header & footer
        for frame in (self._header_bar, self._brand_left, self._header_right, self._footer, self._footer_top):
            frame.configure(bg=t.bg)
        self._brand_dot.configure(bg=t.bg)
        self._brand_dot.delete("all")
        if t.name == "obsidian":
            self._brand_dot.create_oval(2, 2, 10, 10, fill=t.accent, outline="")
            self._brand_title.configure(text="// PWGEN")
        else:
            self._brand_dot.create_rectangle(2, 2, 10, 10, fill=t.accent, outline="")
            self._brand_title.configure(text="PWGEN")
        self._brand_title.configure(bg=t.bg, fg=t.fg, font=f.brand)
        self._brand_sub.configure(text=t.subtitle, bg=t.bg, fg=t.fg_dim, font=f.micro)

        reduced = bool(self.vars["reduced_motion"].get())
        self.motion_button.set_icon("motion_off" if reduced else "motion")
        self.motion_button.set_text("Static" if reduced else "Motion", animate=False)
        self.motion_button.apply_theme(t, f)
        self.theme_button.set_text(t.label, animate=animate_toast)
        self.theme_button.apply_theme(t, f)

        # Cards & nested containers
        for card in (self.vault_card, self.pool_card, self.drawer_card):
            card.apply_theme(t, f)
        for frame in (
            self._vault_top,
            self._telemetry_row,
            self._actions_row,
            self._length_wrap,
            self._length_stepper,
            self.results_area,
            self.results,
            self._pool_header,
            self._amb_row,
            self._drawer_header,
            self._drawer_clip,
            self._drawer_content,
            self._sym_head,
            self._sym_row,
            self._pol_head,
            self._num_row,
            self._qty_box,
            self._qty_ctrl,
            self._clr_box,
            self._clr_head,
            self._clr_ctrl,
        ):
            frame.configure(bg=t.surface)

        self._drawer_divider.configure(bg=t.border)

        # Section headings & metadata labels
        section_labels = (
            (self._vault_heading, "GENERATED PASSWORD" if t.mono_first else "Generated Password"),
            (self._pool_title, "CHARACTER POOL" if t.mono_first else "Character Pool"),
            (self._batch_header, "BATCH PASSWORDS" if t.mono_first else "Batch Passwords"),
            (self._length_label, "LENGTH" if t.mono_first else "Length"),
            (self._sym_label, "CUSTOM SYMBOL SET" if t.mono_first else "Custom Symbol Set"),
            (self._pol_label, "POLICY RULES" if t.mono_first else "Policy Rules"),
            (self._qty_label, "QUANTITY (1–20)" if t.mono_first else "Quantity (1–20)"),
            (
                self._clr_label,
                "AUTO-CLEAR CLIPBOARD (SEC)" if t.mono_first else "Auto-Clear Clipboard (sec)",
            ),
        )
        for lbl, text in section_labels:
            lbl.configure(text=text, bg=t.surface, fg=t.fg_muted, font=f.section)

        self._pool_badge.configure(bg=t.surface, fg=t.fg_dim, font=f.micro)
        self._error_frame.configure(bg=t.weak_soft, highlightbackground=t.weak, highlightcolor=t.weak)
        self._error_label.configure(bg=t.weak_soft, fg=t.weak, font=f.body)

        # Vault & telemetry widgets
        self.vault_display.apply_theme(t, f)
        self.entropy_pop.apply_theme(t, f)
        self.strength_pill.apply_theme(t, f)
        self.strength_meter.apply_theme(t, f)
        self.copy_button.apply_theme(t, f)
        self.generate_button.apply_theme(t, f)
        self.length_slider.apply_theme(t, f)
        self.length_pop.apply_theme(t, f)
        self._len_dec_btn.apply_theme(t, f)
        self._len_inc_btn.apply_theme(t, f)

        # Entry inputs
        for entry in (self.length_entry, self.quantity_entry, self.clear_entry, self.symbols_entry):
            entry.configure(
                bg=t.well,
                disabledbackground=blend_hex(t.surface, t.well, 0.5),
                fg=t.fg,
                disabledforeground=t.fg_dim,
                insertbackground=t.accent,
                selectbackground=t.accent,
                selectforeground=t.accent_fg,
                highlightbackground=t.border_strong,
                highlightcolor=t.accent,
                font=f.vault_small,
            )

        # Pool & drawer widgets
        for chip in self.class_chips.values():
            chip.apply_theme(t, f)
        self.ambiguous_chip.apply_theme(t, f)
        self.drawer_toggle.apply_theme(t, f)
        self.require_chip.apply_theme(t, f)
        self.repeats_chip.apply_theme(t, f)
        self._reset_sym_btn.apply_theme(t, f)
        self._qty_dec.apply_theme(t, f)
        self._qty_inc.apply_theme(t, f)
        for btn in self._clear_presets:
            btn.apply_theme(t, f)

        for tip in (
            self._pool_tip,
            self._amb_tip,
            self._drawer_tip,
            self._sym_tip,
            self._pol_tip,
            self._clr_tip,
        ):
            tip.apply_theme(t, f)

        # Batch list & rows
        self.canvas.configure(bg=t.well, highlightbackground=t.border, highlightcolor=t.border)
        for row_frame, idx_lbl, row_entry, row_btn in self._batch_rows:
            row_frame.configure(bg=t.well)
            idx_lbl.configure(bg=t.well, fg=t.fg_dim, font=f.micro)
            row_entry.configure(
                bg=t.well,
                readonlybackground=t.well,
                fg=t.fg,
                selectbackground=t.accent,
                selectforeground=t.accent_fg,
                font=f.vault_small,
            )
            row_btn.apply_theme(t, f)

        # Footer & toast
        self.clipboard_bar.apply_theme(t, f)
        self.clear_now_button.apply_theme(t, f)
        self._shortcut_hint.configure(bg=t.bg, fg=t.fg_dim, font=f.micro)
        self.toast.apply_theme(t, f)

        self._refresh_strength(animate=False)
        if self._drawer_open:
            self._drawer_content.update_idletasks()
            self._drawer_clip.configure(height=self._drawer_content.winfo_reqheight())
        if animate_toast:
            self.toast.show(f"Switched to {t.label} theme", tone="accent")

    # -- Reading & Validating Settings ---------------------------------------

    def _parse(self, name: str) -> int | None:
        """Return the whole number typed in a box, or None if it is not one."""
        try:
            return int(str(self.vars[name].get()).strip())
        except ValueError:
            return None

    def _range_message(self, name: str, label: str) -> str | None:
        """Return a message if a number box is not a number within its limits."""
        low, high = settings.LIMITS[name]
        value = self._parse(name)
        if value is None or not low <= value <= high:
            return f"{label} must be a whole number from {low} to {high}."
        return None

    def current_options(self) -> generator.Options | None:
        """Return the options on screen, or None if the length is not a number."""
        length = self._parse("length")
        if length is None:
            return None
        return generator.Options(
            length=length,
            custom_symbols=str(self.vars["custom_symbols"].get()),
            **{name: bool(self.vars[name].get()) for name in OPTION_FLAGS},
        )

    def current_settings(self) -> dict[str, Any]:
        """Return sanitized settings to save, never containing passwords."""
        return {
            name: self.numbers[name] if name in self.numbers else variable.get()
            for name, variable in self.vars.items()
        }

    def problem(self) -> str | None:
        """Return why Generate is unavailable, or None if it is available."""
        options = self.current_options()
        if options is None:
            return self._range_message("length", "Length")
        return (
            generator.find_problem(options)
            or self._range_message("quantity", "Quantity")
            or self._range_message("clear_seconds", "Clipboard auto-clear")
        )

    # -- Reacting to Changes -------------------------------------------------

    def refresh(self) -> None:
        """Bring slider, pool stats, strength telemetry, error state & drawer summary up to date."""
        for name, (low, high) in settings.LIMITS.items():
            value = self._parse(name)
            if value is not None and low <= value <= high:
                self.numbers[name] = value
                if name == "length":
                    self.length_slider.set(value)
                    self.length_pop.set_value(str(value), animate=self._ready)

        symbols_on = bool(self.vars["symbols"].get())
        self.symbols_entry.configure(state="normal" if symbols_on else "disabled")
        self._reset_sym_btn.set_disabled(not symbols_on)

        # Update pool badges on character class chips
        options = self.current_options()
        preview_opts = options or generator.Options(
            length=self.numbers["length"],
            custom_symbols=str(self.vars["custom_symbols"].get()),
            **{name: bool(self.vars[name].get()) for name in OPTION_FLAGS},
        )
        stats = generator.pool_stats(preview_opts)
        self.class_chips["uppercase"].set_badge(str(stats.uppercase))
        self.class_chips["lowercase"].set_badge(str(stats.lowercase))
        self.class_chips["digits"].set_badge(str(stats.digits))
        self.class_chips["symbols"].set_badge(str(stats.symbols))
        self._pool_badge.configure(text=f"POOL {stats.total}")

        self._refresh_strength(animate=self._ready)
        self._refresh_drawer_summary()

        problem = self.problem()
        self.message.set(problem or "")
        self.generate_button.set_disabled(bool(problem))
        self.copy_button.set_disabled(not bool(self.entries))

        if problem:
            self._error_frame.grid(row=3, column=0, sticky="ew", pady=(0, 8))
            if self._ready and problem != self._last_problem:
                self.vault_card.shake("vault_error_shake", amplitude=6.0)
                self.vault_card.flash_rim(self.theme.weak, key="vault_rim")
        else:
            self._error_frame.grid_remove()
        self._last_problem = problem

    def _refresh_strength(self, animate: bool = True) -> None:
        options = self.current_options()
        prefix = "Strength of current settings:"
        if options is None or generator.find_problem(options):
            self.strength.set(f"{prefix} -")
            self.entropy_pop.set_value("-- bits", color=self.theme.fg_dim, animate=animate)
            self.strength_pill.set_state("INVALID", "invalid", animate=animate)
            self.strength_meter.set_level(0.0, "invalid", animate=animate)
            return

        bits = generator.estimate_entropy(options)
        label = generator.strength_label(bits)
        # Round down so the displayed figure never contradicts the tier label.
        floored = math.floor(bits * 10) / 10
        self.strength.set(f"{prefix} {floored:.1f} bits ({label})")

        tone_color = getattr(self.theme, label)
        self.entropy_pop.set_value(f"{floored:.1f} bits", color=tone_color, animate=animate)
        self.strength_pill.set_state(label.upper(), label, animate=animate)
        self.strength_meter.set_level(generator.strength_ratio(bits), label, animate=animate)

    def _refresh_drawer_summary(self) -> None:
        parts = [
            "Each set" if self.vars["require_each"].get() else "Any set",
            "Repeats" if self.vars["allow_repeats"].get() else "Unique chars",
            f"Qty {self.numbers['quantity']}",
            f"Clear {self.numbers['clear_seconds']}s" if self.numbers["clear_seconds"] else "Clear off",
        ]
        self.drawer_toggle.set_summary(" · ".join(parts))

    def _on_slider_change(self, length: int) -> None:
        if length != self._parse("length"):
            self.vars["length"].set(str(length))

    def _nudge_number(self, name: str, delta: int) -> None:
        low, high = settings.LIMITS[name]
        current = self._parse(name)
        base = current if current is not None else self.numbers[name]
        clamped = max(low, min(high, base + delta))
        self.vars[name].set(str(clamped))

    def _reset_custom_symbols(self) -> None:
        self.vars["custom_symbols"].set(generator.DEFAULT_SYMBOLS)
        self.toast.show("Restored default symbol set", tone="accent")

    def _on_invalid_action(self) -> None:
        problem = self.problem()
        self.vault_card.shake("vault_error_shake", amplitude=7.5)
        self.vault_card.flash_rim(self.theme.weak, key="vault_rim")
        if problem:
            self.toast.show(problem, tone="weak", duration_ms=2600)

    # -- Expandable Secondary Drawer (Gooey '+' Reveal) ----------------------

    def toggle_drawer(self) -> None:
        self._drawer_open = not self._drawer_open
        self.drawer_toggle.set_expanded(self._drawer_open, animate=True)
        self._drawer_content.update_idletasks()
        target_h = self._drawer_content.winfo_reqheight() if self._drawer_open else 0
        start_h = self._drawer_clip.winfo_height() if self._drawer_clip.winfo_ismapped() else 0

        if self._drawer_open:
            self._drawer_clip.grid()

        def step(p: float) -> None:
            h = max(0, round(start_h + (target_h - start_h) * p))
            self._drawer_clip.configure(height=h)

        def done() -> None:
            if not self._drawer_open:
                self._drawer_clip.configure(height=0)
                self._drawer_clip.grid_remove()

        self.animator.animate(
            "drawer_expand",
            230,
            step,
            on_done=done,
            easing=ease_in_out_cubic,
        )

    # -- Generating, Masking & Batch Results ---------------------------------

    def generate(self, event: tk.Event | None = None, animate: bool = True) -> None:
        """Generate passwords for the current settings, or shake if invalid."""
        if self.problem():
            if self._ready:
                self._on_invalid_action()
            return
        options = self.current_options()
        qty = self._parse("quantity")
        if options is None or qty is None:
            return
        passwords = generator.generate_passwords(options, qty)
        if animate:
            self.generate_button.play_spin_kick()
        self.show_results(passwords, animate=animate)

    def show_results(self, passwords: list[str], animate: bool = True) -> None:
        """Display password #1 in the focal vault and any additional rows below."""
        for child in self.results.winfo_children():
            child.destroy()
        self._batch_rows = []
        self.entries = []

        if not passwords:
            self.vault_display.set_password("", masked=not self.vars["show_passwords"].get(), animate=False)
            self.results_area.grid_remove()
            self.copy_button.set_disabled(True)
            return

        masked = not bool(self.vars["show_passwords"].get())
        primary = passwords[0]
        self.vault_display.set_password(primary, masked=masked, animate=animate)
        self.entries.append(self.vault_display.entry)
        self.copy_button.set_disabled(False)

        if animate:
            self.strength_meter.play_shimmer()

        extras = passwords[1:]
        if extras:
            t = self.theme
            f = self.fonts
            for idx, password in enumerate(extras, start=2):
                row_frame = tk.Frame(self.results, bg=t.well, padx=6, pady=3)
                row_frame.grid(row=idx - 2, column=0, columnspan=2, sticky="ew", pady=(0, 2))
                row_frame.columnconfigure(1, weight=1)

                num_lbl = tk.Label(
                    row_frame,
                    text=f"#{idx:02d}",
                    bg=t.well,
                    fg=t.fg_dim,
                    font=f.micro,
                    width=4,
                    anchor="w",
                )
                num_lbl.grid(row=0, column=0, sticky="w")

                entry = tk.Entry(
                    row_frame,
                    font=f.vault_small,
                    bg=t.well,
                    readonlybackground=t.well,
                    fg=t.fg,
                    selectbackground=t.accent,
                    selectforeground=t.accent_fg,
                    borderwidth=0,
                    highlightthickness=0,
                    exportselection=False,
                )
                entry.insert(0, password)
                entry.configure(state="readonly")
                entry.bind("<MouseWheel>", self._on_entry_wheel)
                entry.grid(row=0, column=1, sticky="ew", padx=(2, 8))

                copy_btn = BeveledButton(
                    row_frame,
                    animator=self.animator,
                    text="Copy",
                    command=lambda val=password, b_ref=None: None,  # bound below
                    variant="ghost",
                    icon="copy",
                    height=24,
                    width=72,
                    surface_key="well",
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

        self.apply_mask(animate=False)

    def toggle_reveal(self) -> None:
        self.vars["show_passwords"].set(not self.vars["show_passwords"].get())

    def apply_mask(self, animate: bool = True) -> None:
        """Show or mask every password entry according to `show_passwords`."""
        masked = not bool(self.vars["show_passwords"].get())
        mask = MASK_CHARACTER if masked else ""
        self.vault_display.set_masked(masked, animate=animate and self._ready)
        for entry in self.entries:
            entry.configure(show=mask)

    # -- Scrolling for Batch Passwords ---------------------------------------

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
        if not self.entries:
            self._on_invalid_action()
            return
        password = self.entries[0].get()
        if not password:
            self._on_invalid_action()
            return
        self.copy(password)
        self.copy_button.play_success_check(confirm_label="Copied", restore_label="Copy Password")
        self.vault_display.play_shimmer()
        self.vault_card.flash_rim(self.theme.strong, key="vault_rim")

    def _copy_from_row(self, password: str, button: BeveledButton) -> None:
        self.copy(password)
        button.play_success_check(confirm_label="Copied", restore_label="Copy")

    def copy(self, password: str) -> None:
        """Put one password on the clipboard and schedule its safe removal."""
        self._cancel_clear()
        self._write_clipboard(password)
        seconds = self.numbers["clear_seconds"]
        if seconds:
            self._copied = password
            self._clear_total = seconds
            self._clear_deadline = time.monotonic() + seconds
            self._clear_job = self.root.after(seconds * 1000, self.clear_clipboard)
            self.status.set(f"Copied. Clipboard clears in {seconds}s.")
            self.clipboard_bar.set_progress(1.0)
            self.clear_now_button.grid()
            self._schedule_countdown_tick()
            if self._ready:
                self.toast.show(f"Password copied · clears in {seconds}s", tone="strong")
        else:
            self.status.set("Copied. Clipboard auto-clear is off.")
            self.clipboard_bar.set_progress(0.0)
            self.clear_now_button.grid_remove()
            if self._ready:
                self.toast.show("Password copied (auto-clear off)", tone="strong")

    def _schedule_countdown_tick(self) -> None:
        if self._clear_deadline is None or self._copied is None:
            return
        remaining = self._clear_deadline - time.monotonic()
        if remaining <= 0.0:
            self.clipboard_bar.set_progress(0.0)
            return
        shown = max(1, math.ceil(remaining))
        self.status.set(f"Copied. Clipboard clears in {shown}s.")
        self.clipboard_bar.set_progress(remaining / max(1, self._clear_total))
        self.animator.delay("clipboard_tick", 250, self._schedule_countdown_tick)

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
        self._clear_total = 0

    def _write_clipboard(self, text: str | None) -> None:
        if self.windowing == "aqua":
            write_mac_clipboard(text)
        else:
            self.root.clipboard_clear()
            # Appending "" makes sure a clear reaches the system clipboard.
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

    def clear_clipboard_now(self) -> None:
        """Manually trigger clipboard clear with dissolve feedback."""
        self.clear_clipboard()
        self.vault_display.play_dissolve()

    def clear_clipboard(self) -> None:
        """Empty the clipboard, but only if it still holds the copied password."""
        copied = self._copied
        self._cancel_clear()
        self.clipboard_bar.set_progress(0.0)
        self.clear_now_button.grid_remove()
        if copied is None:
            return
        if self._read_clipboard() == copied:
            self._write_clipboard(None)
            self.status.set("Clipboard cleared.")
            self.clipboard_bar.play_dissolve()
            if self._ready:
                self.toast.show("Clipboard cleared", tone="strong")
        else:
            self.status.set("Clipboard has changed, so it was left alone.")
            if self._ready:
                self.toast.show("Clipboard changed externally — left intact", tone="fair")

    # -- Lifecycle -----------------------------------------------------------

    def _on_root_destroy(self, event: tk.Event) -> None:
        if event.widget is self.root:
            self._cancel_clear()
            self.animator.cancel_all()

    def close(self) -> None:
        """Clear any copied password, cancel animations, save settings, and close."""
        self._ready = False
        self.tooltips.hide()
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
