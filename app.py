"""Tkinter window for the password generator. Run with: python app.py"""

from __future__ import annotations

import ctypes
import math
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

import generator
import settings

MASK_CHARACTER = "\u2022"
STRENGTH_COLORS = {"weak": "#d32f2f", "fair": "#b26a00", "strong": "#2e7d32"}
# The settings that are passed straight through to generator.Options.
OPTION_FLAGS = (
    "uppercase",
    "lowercase",
    "digits",
    "symbols",
    "exclude_ambiguous",
    "require_each",
    "allow_repeats",
)


# On macOS the clipboard is used through the system, not through Tk. A Tk app in
# the background can report its own old copy after another program has replaced
# it (so auto-clear would wipe the newer content), its writes may not reach the
# clipboard, and a clear made while quitting does not stick.


def _send(receiver, selector: bytes, *arguments):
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


def _ns_string(text: str):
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


class PasswordGeneratorApp:
    """The main window: settings on top, generated passwords below."""

    def __init__(self, root: tk.Tk, settings_file: Path | None = None):
        self.root = root
        self.settings_file = settings_file
        # "aqua" on macOS, "win32" on Windows, "x11" on Linux.
        self.windowing = root.tk.call("tk", "windowingsystem")
        saved = settings.load_settings(settings_file)

        # One Tk variable per setting. Number boxes use text variables so that
        # half-typed or invalid input can be reported instead of raising.
        self.vars: dict[str, tk.Variable] = {}
        for name, default in settings.DEFAULTS.items():
            if isinstance(default, bool):
                self.vars[name] = tk.BooleanVar(root, value=saved[name])
            else:
                self.vars[name] = tk.StringVar(root, value=str(saved[name]))
        # Last valid number in each box; used when a box holds something else.
        self.numbers = {name: saved[name] for name in settings.LIMITS}
        self.strength = tk.StringVar(root)
        self.message = tk.StringVar(root)
        self.status = tk.StringVar(root)
        self.entries: list[ttk.Entry] = []
        # The password waiting to be cleared from the clipboard, and its timer.
        self._copied: str | None = None
        self._clear_job: str | None = None

        root.title("Password Generator")
        self._build_widgets()
        for variable in self.vars.values():
            variable.trace_add("write", lambda *_: self.refresh())
        self.refresh()

        # Assumption: Enter generates wherever the keyboard focus is.
        root.bind("<Return>", self.generate)
        root.bind("<KP_Enter>", self.generate)
        root.bind_all("<MouseWheel>", self._on_mousewheel)
        root.bind_all("<Button-4>", self._on_mousewheel)  # Linux wheel up
        root.bind_all("<Button-5>", self._on_mousewheel)  # Linux wheel down
        try:
            root.bind_all("<TouchpadScroll>", self._on_touchpad)  # Tk 8.7 and newer
        except tk.TclError:
            pass  # Older Tk reports trackpad scrolling as <MouseWheel>.
        root.protocol("WM_DELETE_WINDOW", self.close)
        if self.windowing == "aqua":
            # Cmd+Q and the Quit menu item do not send WM_DELETE_WINDOW.
            root.createcommand("tk::mac::Quit", self.close)

    # -- Building the window -------------------------------------------------

    def _build_widgets(self):
        """Create and lay out every widget."""
        main = ttk.Frame(self.root, padding=12)
        main.pack(fill="both", expand=True)
        main.columnconfigure(0, weight=1)
        main.rowconfigure(4, weight=1)  # The password list takes spare height.

        self._build_settings(main).grid(row=0, column=0, sticky="ew")
        self.strength_line = ttk.Label(main, textvariable=self.strength)
        self.strength_line.grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Label(
            main,
            textvariable=self.message,
            wraplength=440,
            foreground=STRENGTH_COLORS["weak"],
        ).grid(row=2, column=0, sticky="w")
        self.generate_button = ttk.Button(main, text="Generate", command=self.generate)
        self.generate_button.grid(row=3, column=0, sticky="ew", pady=(4, 8))
        self._build_results(main).grid(row=4, column=0, sticky="nsew")
        ttk.Label(main, textvariable=self.status).grid(row=5, column=0, sticky="w")

    def _build_settings(self, parent) -> ttk.LabelFrame:
        """Create the box holding all the settings controls."""
        box = ttk.LabelFrame(parent, text="Settings", padding=8)
        box.columnconfigure(1, weight=1)

        ttk.Label(box, text="Length").grid(row=0, column=0, sticky="w")
        length_row = ttk.Frame(box)
        length_row.grid(row=0, column=1, sticky="ew", pady=2)
        self._spinbox(length_row, "length").pack(side="left")
        self.length_scale = ttk.Scale(
            length_row,
            from_=generator.MIN_LENGTH,
            to=generator.MAX_LENGTH,
            command=self._on_slider,
        )
        self.length_scale.pack(side="left", fill="x", expand=True, padx=(8, 0))

        ttk.Label(box, text="Include").grid(row=1, column=0, sticky="w")
        sets_row = ttk.Frame(box)
        sets_row.grid(row=1, column=1, sticky="w", pady=2)
        for name, text in (
            ("uppercase", "A-Z"),
            ("lowercase", "a-z"),
            ("digits", "0-9"),
            ("symbols", "Symbols"),
        ):
            self._checkbox(sets_row, name, text).pack(side="left", padx=(0, 12))

        ttk.Label(box, text="Symbol set").grid(row=2, column=0, sticky="w", padx=(0, 8))
        self.symbols_entry = ttk.Entry(
            box, textvariable=self.vars["custom_symbols"], font="TkFixedFont"
        )
        self.symbols_entry.grid(row=2, column=1, sticky="ew", pady=2)

        for row, (name, text) in enumerate(
            (
                ("exclude_ambiguous", "Exclude look-alikes (0 O o 1 l I | ` ' \")"),
                ("require_each", "Require at least one from each enabled set"),
                ("allow_repeats", "Allow repeated characters"),
            ),
            start=3,
        ):
            self._checkbox(box, name, text).grid(
                row=row, column=0, columnspan=2, sticky="w"
            )

        numbers_row = ttk.Frame(box)
        numbers_row.grid(row=6, column=0, columnspan=2, sticky="w", pady=(6, 2))
        ttk.Label(numbers_row, text="Quantity").pack(side="left")
        self._spinbox(numbers_row, "quantity").pack(side="left", padx=(4, 16))
        ttk.Label(numbers_row, text="Clear clipboard after").pack(side="left")
        self._spinbox(numbers_row, "clear_seconds").pack(side="left", padx=4)
        ttk.Label(numbers_row, text="seconds (0 = off)").pack(side="left")

        ttk.Checkbutton(
            box,
            text="Show passwords",
            variable=self.vars["show_passwords"],
            command=self.apply_mask,
        ).grid(row=7, column=0, columnspan=2, sticky="w")
        return box

    def _spinbox(self, parent, name: str) -> ttk.Spinbox:
        """Create a number box for one numeric setting."""
        low, high = settings.LIMITS[name]
        return ttk.Spinbox(
            parent, from_=low, to=high, width=5, textvariable=self.vars[name]
        )

    def _checkbox(self, parent, name: str, text: str) -> ttk.Checkbutton:
        """Create a checkbox for one on/off setting."""
        return ttk.Checkbutton(parent, text=text, variable=self.vars[name])

    def _build_results(self, parent) -> ttk.Frame:
        """Create the scrollable list that holds the generated passwords."""
        area = ttk.Frame(parent)
        self.results_area = area
        area.columnconfigure(0, weight=1)
        area.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(
            area,
            width=440,
            height=160,
            highlightthickness=0,
            borderwidth=0,
            yscrollincrement=20,
        )
        background = ttk.Style(self.root).lookup("TFrame", "background")
        if background:
            self.canvas.configure(background=background)
        scrollbar = ttk.Scrollbar(area, orient="vertical", command=self.canvas.yview)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")

        def show_position(first, last):
            """Update the scrollbar, hiding it when everything already fits."""
            if float(first) <= 0 and float(last) >= 1:
                scrollbar.grid_remove()
            else:
                scrollbar.grid()
            scrollbar.set(first, last)

        self.canvas.configure(yscrollcommand=show_position)

        self.results = ttk.Frame(self.canvas)
        self.results.columnconfigure(0, weight=1)
        window = self.canvas.create_window(0, 0, window=self.results, anchor="nw")
        self.results.bind(
            "<Configure>",
            lambda event: self.canvas.configure(
                scrollregion=(0, 0, event.width, event.height)
            ),
        )
        self.canvas.bind(
            "<Configure>",
            lambda event: self.canvas.itemconfigure(window, width=event.width),
        )
        return area

    # -- Reading the settings ------------------------------------------------

    def _parse(self, name: str) -> int | None:
        """Return the whole number typed in a box, or None if it is not one."""
        try:
            return int(self.vars[name].get())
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
            custom_symbols=self.vars["custom_symbols"].get(),
            **{name: self.vars[name].get() for name in OPTION_FLAGS},
        )

    def current_settings(self) -> dict:
        """Return the settings to save, keeping the last valid value of each number."""
        return {
            name: self.numbers[name] if name in self.numbers else variable.get()
            for name, variable in self.vars.items()
        }

    def problem(self) -> str | None:
        """Return why Generate is unavailable, or None if it is available."""
        # Assumption: an invalid number is reported, never silently corrected.
        options = self.current_options()
        if options is None:
            return self._range_message("length", "Length")
        return (
            generator.find_problem(options)
            or self._range_message("quantity", "Quantity")
            or self._range_message("clear_seconds", "Clipboard auto-clear")
        )

    # -- Reacting to the user ------------------------------------------------

    def refresh(self):
        """Bring the slider, strength line, message and button up to date."""
        for name, (low, high) in settings.LIMITS.items():
            value = self._parse(name)
            if value is not None and low <= value <= high:
                self.numbers[name] = value
                if name == "length":
                    self.length_scale.set(value)
        self.symbols_entry.state(
            ["!disabled" if self.vars["symbols"].get() else "disabled"]
        )
        self._refresh_strength()
        problem = self.problem()
        self.message.set(problem or "")
        self.generate_button.state(["disabled" if problem else "!disabled"])

    def _refresh_strength(self):
        """Describe the strength of passwords made with the current settings."""
        options = self.current_options()
        # "Current settings", because passwords already on screen may be older.
        prefix = "Strength of current settings:"
        if options is None or generator.find_problem(options):
            self.strength.set(f"{prefix} -")
            self.strength_line.configure(foreground="")
            return
        bits = generator.estimate_entropy(options)
        label = generator.strength_label(bits)
        # Round down so the number shown never contradicts the label.
        self.strength.set(f"{prefix} {math.floor(bits * 10) / 10:.1f} bits ({label})")
        self.strength_line.configure(foreground=STRENGTH_COLORS[label])

    def _on_slider(self, position: str):
        """Copy the slider position into the length box."""
        length = round(float(position))
        if length != self._parse("length"):
            self.vars["length"].set(str(length))

    def _on_mousewheel(self, event):
        """Scroll the password list when the wheel turns over it."""
        self._scroll_results(event.widget, up=event.num == 4 or event.delta > 0)

    def _on_entry_wheel(self, event):
        """Scroll the list, not the password text, with the wheel over a password.

        Tk 9 would otherwise slide the text sideways at the same time. With
        nothing to scroll, the box keeps its normal behaviour.
        """
        if not self._list_overflows():
            return None
        self._on_mousewheel(event)
        return "break"

    def _list_overflows(self) -> bool:
        """Return True if the password list is taller than the space for it."""
        return self.results.winfo_height() > self.canvas.winfo_height()

    def _on_touchpad(self, event):
        """Scroll the password list on a two-finger swipe (Tk 8.7 and newer)."""
        # A swipe sends many events; act on every fifth, as Tk's own lists do.
        if event.serial % 5:
            return
        deltas = self.root.tk.call("tk::PreciseScrollDeltas", event.delta)
        vertical = int(self.root.tk.splitlist(deltas)[1])
        if vertical:
            self._scroll_results(event.widget, up=vertical > 0)

    def _scroll_results(self, widget, up: bool):
        """Move the password list one step, if `widget` is part of it."""
        path, area = str(widget), str(self.results_area)
        if path != area and not path.startswith(area + "."):
            return
        if not self._list_overflows():
            return
        self.canvas.yview_scroll(-1 if up else 1, "units")

    def generate(self, event=None):
        """Generate passwords for the current settings, if they are valid."""
        if self.problem():
            return
        self.show_results(
            generator.generate_passwords(
                self.current_options(), self._parse("quantity")
            )
        )

    def show_results(self, passwords: list[str]):
        """Replace the list of passwords, one row and Copy button each."""
        for child in self.results.winfo_children():
            child.destroy()
        self.entries = []
        for row, password in enumerate(passwords):
            entry = ttk.Entry(self.results, font="TkFixedFont", exportselection=False)
            entry.insert(0, password)
            entry.state(["readonly"])
            entry.bind("<MouseWheel>", self._on_entry_wheel)
            entry.grid(row=row, column=0, sticky="ew", pady=2)
            ttk.Button(
                self.results,
                text="Copy",
                command=lambda value=password: self.copy(value),
            ).grid(row=row, column=1, padx=8)
            self.entries.append(entry)
        self.apply_mask()
        self.canvas.yview_moveto(0)

    def apply_mask(self):
        """Show or mask every password according to the toggle."""
        mask = "" if self.vars["show_passwords"].get() else MASK_CHARACTER
        for entry in self.entries:
            entry.configure(show=mask)

    def copy(self, password: str):
        """Put one password on the clipboard and schedule its removal."""
        self._cancel_clear()
        self._write_clipboard(password)
        # Assumption: changing the delay later does not alter a running timer.
        seconds = self.numbers["clear_seconds"]
        if seconds:
            self._copied = password
            self._clear_job = self.root.after(seconds * 1000, self.clear_clipboard)
            self.status.set(f"Copied. Clipboard clears in {seconds}s.")
        else:
            self.status.set("Copied. Clipboard auto-clear is off.")

    def _cancel_clear(self):
        """Forget any scheduled clipboard clearing."""
        if self._clear_job is not None:
            self.root.after_cancel(self._clear_job)
        self._clear_job = self._copied = None

    def _write_clipboard(self, text: str | None):
        """Replace the clipboard with `text`, or empty it if None."""
        if self.windowing == "aqua":
            write_mac_clipboard(text)
        else:
            self.root.clipboard_clear()
            # Appending "" makes sure a clear reaches the system clipboard.
            self.root.clipboard_append(text or "")

    def _read_clipboard(self) -> str | None:
        """Return the clipboard text, or None if it is empty or not text."""
        if self.windowing == "aqua":
            return read_mac_clipboard()
        try:
            if self.windowing == "x11":
                return self.root.clipboard_get(type="UTF8_STRING")
            return self.root.clipboard_get()
        except tk.TclError:
            return None

    def clear_clipboard(self):
        """Empty the clipboard, but only if it still holds the copied password."""
        copied = self._copied
        self._cancel_clear()
        if copied is None:
            return
        if self._read_clipboard() == copied:
            self._write_clipboard(None)
            self.status.set("Clipboard cleared.")
        else:
            self.status.set("Clipboard has changed, so it was left alone.")

    def close(self):
        """Clear a copied password, save the settings and close the window."""
        # The timer dies with the window, so do its job now.
        if self._clear_job is not None:
            self.clear_clipboard()
            self.root.update()
        # Assumption: saving only on close is enough; a crash loses the changes.
        try:
            settings.save_settings(self.current_settings(), self.settings_file)
        except OSError as error:
            messagebox.showwarning(
                "Password Generator", f"Settings could not be saved.\n{error}"
            )
        self.root.destroy()


def main():
    """Open the window and run until it is closed."""
    root = tk.Tk()
    PasswordGeneratorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
