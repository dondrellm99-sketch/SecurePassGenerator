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

    def open_window(self):
        self.root = tk.Tk()
        self.root.report_callback_exception = lambda *e: self.errors.append(e[1])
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
        self.window.generate()
        self.root.update()
        self.assertLessEqual(self.root.winfo_reqwidth(), 1024)
        self.assertLessEqual(self.root.winfo_reqheight(), 720)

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
