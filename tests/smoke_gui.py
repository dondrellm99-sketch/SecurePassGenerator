"""End-to-end checks of the window, run by the GitHub check.

These open real windows and OVERWRITE THE CLIPBOARD, so they are not part of the
normal tests. Run them on purpose:

    python -m unittest discover -s tests -p "smoke_*.py" -v

The clipboard is read and written by a separate program, to see what other apps
would see. Linux needs xclip for that. Assertions never include passwords.
"""

import os
import pathlib
import subprocess
import sys
import tempfile
import time
import tkinter as tk
import unittest
from unittest import mock
from tkinter import font as tkfont

import app
import settings

PROJECT = pathlib.Path(__file__).resolve().parent.parent
NEWER = "newer-content-from-another-program"
# Long enough for a slow PowerShell to read the clipboard before it is cleared.
CLEAR_SECONDS = "8"

if sys.platform == "win32":
    POWERSHELL = ["powershell", "-NoProfile", "-Command"]
    READ = POWERSHELL + ["Get-Clipboard -Raw"]
    WRITE = POWERSHELL + [f"Set-Clipboard -Value '{NEWER}'"]
elif sys.platform == "darwin":
    READ, WRITE = ["pbpaste"], ["pbcopy"]
else:
    READ = ["xclip", "-selection", "clipboard", "-o"]
    WRITE = ["xclip", "-selection", "clipboard", "-i"]

# Run in a separate process so that the program really exits.
COPY_THEN_CLOSE = """
import sys, tkinter as tk, app
root = tk.Tk()
window = app.PasswordGeneratorApp(root, sys.argv[1])
window.generate()
window.copy(window.entries[0].get())
root.update()
assert window._read_clipboard() == window.entries[0].get(), "nothing was copied"
window.close()
"""


class WindowTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.settings_file = pathlib.Path(folder.name) / "settings.json"
        self.errors = []
        self.open_window()
        self.addCleanup(self.close_window)

    def open_window(self, tallest=None):
        self.root = tk.Tk()
        if tallest:
            self.root.maxsize(1024, tallest)  # pretend the screen is short
        self.root.report_callback_exception = lambda *e: self.errors.append(e[1])
        screen = tallest + 80 if tallest else self.root.winfo_screenheight()
        with mock.patch.object(tk.Misc, "winfo_screenheight", return_value=screen):
            self.window = app.PasswordGeneratorApp(self.root, self.settings_file)
        self.root.update()

    def close_window(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass  # The test already closed it.
        self.assertEqual(self.errors, [])

    def put(self, name, value):
        self.window.vars[name].set(value)
        self.root.update()

    def pump_while(self, condition, seconds=30):
        """Keep the window responsive while `condition` stays true."""
        deadline = time.time() + seconds
        while condition():
            self.assertLess(time.time(), deadline, "timed out")
            self.root.update()
            time.sleep(0.02)

    def outside(self, command, data=None):
        """Run a clipboard program and return what it printed."""
        reading = command is READ
        process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            # xclip stays running after a write, so never wait on its output.
            stdout=subprocess.PIPE if reading else subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if data:
            process.stdin.write(data.encode())
        process.stdin.close()
        self.pump_while(lambda: process.poll() is None)
        if not reading:
            return ""
        with process.stdout:
            return process.stdout.read().decode(errors="replace").strip()

    def copy_first_password(self):
        self.put("clear_seconds", CLEAR_SECONDS)
        self.window.generate()
        password = self.window.entries[0].get()
        self.window.copy(password)
        self.root.update()
        return password

    def wait_for_auto_clear(self):
        self.pump_while(lambda: self.window.status.get().startswith("Copied"))

    def test_generate_and_mask(self):
        self.put("quantity", "3")
        self.window.generate()
        self.root.update()
        entries = self.window.entries
        self.assertEqual([len(entry.get()) for entry in entries], [16, 16, 16])
        self.assertTrue(entries[0].winfo_viewable())
        self.put("show_passwords", False)
        self.window.apply_mask()
        self.assertTrue(all(str(entry.cget("show")) for entry in entries))

    def test_enter_key_generates(self):
        self.root.focus_force()
        self.root.update()
        self.root.event_generate("<Return>")
        self.root.update()
        self.assertEqual(len(self.window.entries), 1)

    def test_impossible_settings_disable_generate(self):
        for name in ("uppercase", "lowercase", "digits", "symbols"):
            self.put(name, False)
        self.assertIn("disabled", self.window.generate_button.state())
        self.assertIn("at least one character set", self.window.message.get())

    def test_window_fits_a_small_screen(self):
        self.put("quantity", "20")
        for mode in settings.MODES:
            self.click("mode", mode)
            self.assertLessEqual(self.root.winfo_reqwidth(), 1024, mode)
            self.assertLessEqual(self.root.winfo_reqheight(), 720, mode)

    def click(self, setting, value):
        """Press and release the mouse on one of the choice buttons."""
        button = self.window._segments[setting][value]
        button.event_generate("<ButtonPress-1>", x=5, y=5)
        button.event_generate("<ButtonRelease-1>", x=5, y=5)
        self.root.update()

    def check_pin(self, length, duration):
        pin = self.window.entries[0].get()
        self.assertTrue(len(pin) == length and pin.isdigit(), "not the right PIN")
        self.assertEqual(
            self.window._crack_label.cget("text"),
            f"Online, rate-limited: {duration} to guess",
        )
        shown = " ".join(
            (
                self.window._entropy_label.cget("text"),
                self.window.strength.get(),
                self.window._crack_label.cget("text"),
            )
        ).lower()
        for banned in ("weak", "fair", "strong", "offline"):
            self.assertNotIn(banned, shown)

    def test_mode_switching(self):
        window = self.window
        self.assertEqual(window.mode, "password")
        self.assertFalse(window._notes.winfo_viewable())

        self.click("mode", "passphrase")
        self.click("passphrase_separator", "space")
        self.assertTrue(window.capitalize_check.winfo_viewable())
        self.assertFalse(window.length_slider.winfo_viewable())
        self.assertFalse(window.require_check.winfo_viewable())
        self.assertFalse(window._warning_label.winfo_viewable())
        self.assertEqual(len(window.entries[0].get().split(" ")), 6)
        self.assertIn("77.5 bits", window._entropy_label.cget("text"))
        self.assertIn("Offline, fast hash", window._crack_label.cget("text"))
        self.assertNotIn("Online", window._crack_label.cget("text"))

        self.click("mode", "pin")
        self.assertFalse(window.capitalize_check.winfo_viewable())
        self.assertFalse(window.strength_bar.winfo_viewable())
        self.check_pin(6, "about 14 hours")
        self.click("pin_length", "4")
        self.check_pin(4, "about 8 minutes")
        self.click("pin_length", "8")
        self.check_pin(8, "about 58 days")

        self.click("mode", "password")
        self.assertFalse(window._warning_label.winfo_viewable())
        self.assertTrue(window.length_slider.winfo_viewable())
        self.assertTrue(window.strength_bar.winfo_viewable())
        self.assertEqual(len(window.entries[0].get()), 16)

    def test_pin_warning_stays_up(self):
        self.click("mode", "pin")
        for quantity in ("1", "20", "0"):  # 0 is invalid and shows an error
            self.put("quantity", quantity)
            self.assertTrue(self.window._warning_label.winfo_viewable(), quantity)
            self.assertEqual(
                self.window._warning_label.cget("text"),
                "For systems that lock out repeated guesses. "
                "Not a password substitute.",
            )

    def test_masking_is_on_by_default_in_every_mode(self):
        self.assertFalse(self.window.vars["show_passwords"].get())
        self.put("quantity", "3")
        for mode in settings.MODES:
            self.click("mode", mode)
            shown = [str(entry.cget("show")) for entry in self.window.entries]
            self.assertEqual(shown, [app.MASK_CHARACTER] * 3, mode)

    def test_a_shown_passphrase_is_never_cut_off(self):
        self.click("mode", "passphrase")
        self.put("passphrase_words", "10")
        self.put("quantity", "2")
        for separator in ("hyphen", "none"):
            self.click("passphrase_separator", separator)
            self.put("show_passwords", True)
            for entry, label in self.window._wraps:
                self.assertTrue(label.winfo_viewable(), separator)
                self.assertFalse(entry.winfo_viewable(), separator)
                whole = label.cget("text").replace("\n", "") == entry.get()
                self.assertTrue(whole, "not the whole passphrase")
                one_line = label.winfo_reqwidth() <= label.winfo_width()
                self.assertTrue(one_line, "wider than its space")
                tall = tkfont.Font(font=label.cget("font")).metrics("linespace")
                self.assertGreater(label.winfo_reqheight(), tall * 1.5, separator)
            self.put("show_passwords", False)
            for entry, label in self.window._wraps:
                self.assertTrue(entry.winfo_viewable(), separator)
                self.assertFalse(label.winfo_viewable(), separator)
                self.assertEqual(label.cget("text"), "")

    def test_copy_and_clear_work_in_every_mode(self):
        for mode in settings.MODES:
            self.click("mode", mode)
            value = self.window.entries[0].get()
            self.window.copy_primary()
            self.root.update()
            self.assertTrue(self.outside(READ) == value, f"{mode}: not copied")
            self.window.clear_clipboard()
            self.root.update()
            self.assertTrue(self.outside(READ) == "", f"{mode}: not cleared")

    def test_mode_and_passphrase_settings_survive_a_restart(self):
        self.click("mode", "passphrase")
        self.click("passphrase_separator", "period")
        self.put("passphrase_words", "8")
        self.put("passphrase_capitalize", True)
        self.window.close()
        self.open_window()
        self.assertEqual(self.window.mode, "passphrase")
        value = self.window.entries[0].get()
        self.assertTrue(value.count(".") == 7 and value[0].isupper(), "lost settings")

    def test_switching_modes_never_cuts_off_controls(self):
        self.put("reduced_motion", True)  # the drawer opens at once
        self.window.toggle_drawer()
        self.root.update()
        self.assert_nothing_cut_off("drawer opened")
        self.assert_all_on_screen("drawer opened")
        for mode in ("pin", "passphrase", "password", "pin", "password"):
            self.click("mode", mode)
            self.assert_nothing_cut_off(mode)
            self.assert_all_on_screen(mode)
            drawer = self.window._drawer_content.winfo_reqheight()
            self.assertEqual(self.window._drawer_clip.winfo_height(), drawer, mode)

        # Content that grows later must not be cut off either.
        self.click("mode", "passphrase")
        self.put("passphrase_words", "10")
        self.put("quantity", "20")
        self.put("show_passwords", True)
        self.assert_nothing_cut_off("long passphrases shown")

    def assert_all_on_screen(self, when):
        """With one result shown, a 768-pixel-high screen must hold everything."""
        if self.root.winfo_screenheight() >= 768:
            self.assertLessEqual(
                self.root.winfo_reqheight(),
                self.root.maxsize()[1],
                f"{when}, short layout {self.window.compact}",
            )

    def test_a_short_screen_drops_the_shortcut_hints_to_make_room(self):
        def open_height():
            self.put("reduced_motion", True)
            self.window.toggle_drawer()
            self.root.update()
            return self.root.winfo_reqheight()

        # Both sizes are pretended, since some test machines have short screens.
        self.window.close()
        self.open_window(tallest=900)
        usual = open_height()
        self.window.close()
        self.open_window(tallest=645)
        self.assertGreaterEqual(usual - open_height(), 30)
        self.assertFalse(self.window._shortcut_label.winfo_ismapped())
        self.assertTrue(self.window._status_label.winfo_ismapped())

    def assert_nothing_cut_off(self, when):
        """The window must become as tall as its contents, up to the screen."""

        def missing():
            limit = min(self.root.winfo_screenheight() - 80, self.root.maxsize()[1])
            return min(self.root.winfo_reqheight(), limit) - self.root.winfo_height()

        at_once = missing()
        # The app fits the window a moment after its contents change.
        settled = time.time() + 0.5
        self.pump_while(lambda: time.time() < settled)
        if at_once > 0 and os.environ.get("GITHUB_ACTIONS"):
            print(f"\n::notice::{when}: {at_once}px short at first, "
                  f"{max(0, missing())}px after 0.5s")
        self.assertLessEqual(
            missing(),
            0,
            f"{when}: window {self.root.winfo_height()}, contents "
            f"{self.root.winfo_reqheight()}, screen {self.root.winfo_screenheight()}, "
            f"largest allowed {self.root.maxsize()}",
        )

    def test_other_programs_see_the_copy_and_the_auto_clear(self):
        password = self.copy_first_password()
        self.assertTrue(self.outside(READ) == password, "copy was not visible")
        self.wait_for_auto_clear()
        self.assertEqual(self.window.status.get(), "Clipboard cleared.")
        self.assertTrue(self.outside(READ) == "", "clipboard was not cleared")

    def test_auto_clear_leaves_newer_content_alone(self):
        self.copy_first_password()
        self.outside(WRITE, data=None if sys.platform == "win32" else NEWER)
        self.wait_for_auto_clear()
        self.assertTrue(self.outside(READ) == NEWER, "newer content was lost")

    def test_closing_clears_the_clipboard(self):
        subprocess.run(
            [sys.executable, "-c", COPY_THEN_CLOSE, str(self.settings_file)],
            cwd=PROJECT,
            check=True,
            timeout=60,
        )
        self.assertTrue(self.outside(READ) == "", "password left after closing")

    def test_settings_survive_a_restart(self):
        self.put("length", "33")
        self.put("quantity", "4")
        self.put("digits", False)
        self.window.close()
        self.open_window()
        saved = self.window.current_settings()
        self.assertEqual(
            (saved["length"], saved["quantity"], saved["digits"]), (33, 4, False)
        )

    def test_default_settings_location(self):
        if sys.platform == "win32":
            base = pathlib.Path(os.environ["APPDATA"])
        else:
            base = pathlib.Path.home() / ".config"
        self.assertEqual(settings.settings_path(), base / "pwgen" / "settings.json")


if __name__ == "__main__":
    unittest.main()
