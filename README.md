# Password generator

A small desktop app that makes random passwords. Python and tkinter only, no
third-party packages, no network access.

## Requirements

Python 3.11 or newer with tkinter.

- **Windows:** the python.org installer includes tkinter (keep "tcl/tk" ticked).
- **macOS:** the python.org installer includes tkinter. With Homebrew, install
  the matching add-on, for example `brew install python-tk@3.15`. Do not use
  Apple's `/usr/bin/python3`: it is too old, and its Tk 8.5 can freeze when the
  window is first drawn.
- **Linux:** `sudo apt install python3-tk` (Debian, Ubuntu) or
  `sudo dnf install python3-tkinter` (Fedora).

To check that tkinter is there, run `python3 -m tkinter`. A small test window
should open.

## Run

From this folder:

    python3 app.py

On Windows use `py app.py`.

## Test

From this folder:

    python3 -m unittest discover -s tests -v

The tests cover `generator.py` and need no display. On Windows use `py` in place
of `python3`.

A second set opens the real window. It **overwrites your clipboard**, so it only
runs when asked for (Linux also needs `xclip`):

    python3 -m unittest discover -s tests -p "smoke_*.py" -v

GitHub runs both sets on Windows, macOS and Linux for every push to `main` and
every pull request, and tries the Windows build. See
`.github/workflows/check.yml`.

## Good to know

- **Clipboard.** A copied password is removed after the chosen delay, or when
  you close the app, but only if the clipboard still holds it. Clipboard history
  tools (including Windows Clipboard History, Win+V) may keep their own copy.
  Text you select and copy by hand is not cleared.
- **Custom symbols.** Spaces, repeated characters and characters already in
  another enabled set are ignored.
- **Look-alikes.** The exclude option removes `` 0 O o 1 l I | ` ' " ``.
- **Strength.** An estimate from the length and the number of possible
  characters. It ignores "require at least one from each set", so it reads a
  little high for very short passwords: at length 4 with all sets it shows 26.2
  bits, while the true figure is 22.3.
- **Settings** are saved when you close the app, in
  `%APPDATA%\pwgen\settings.json` on Windows and `~/.config/pwgen/settings.json`
  elsewhere. Passwords are never saved.

## Build a standalone executable (optional)

[PyInstaller](https://pyinstaller.org) is needed only for building, not for
running the app. It cannot cross-compile, so build on each system you want to
support:

    python3 -m pip install pyinstaller

On Windows use `py -m pip install pyinstaller`.

If pip reports an "externally managed environment" (Homebrew and many Linux
systems), create a virtual environment first:

    python3 -m venv .venv
    source .venv/bin/activate
    python -m pip install pyinstaller

**Windows** (result: `dist\pwgen.exe`):

    py -m PyInstaller --onefile --windowed --name pwgen app.py

**macOS** (result: the single file `dist/pwgen`):

    python3 -m PyInstaller --onefile --name pwgen app.py

Opening `dist/pwgen` from Finder also opens a Terminal window. For a normal
double-clickable app, build a bundle instead (result:
`dist/PasswordGenerator.app`, which is a folder, not a single file):

    python3 -m PyInstaller --windowed --name PasswordGenerator app.py

Keep the two names different. With the same name, the second build silently
replaces the single file from the first.

Do not combine `--onefile` and `--windowed` on macOS. PyInstaller has announced
that version 7 will block it.

Tested with PyInstaller 6.22.3: on macOS with Homebrew Python 3.15, and on
Windows by the GitHub check, which opens the built `pwgen.exe` and closes it.

When building on macOS:

- A warning about ignoring `/usr/lib/libobjc.A.dylib` is expected. That library
  is part of macOS.
- The result only runs on the same kind of processor (Apple silicon or Intel).
- With Homebrew's Python it also needs your macOS version or newer: a build made
  on macOS 27 will not run on macOS 26. To support older Macs, try building with
  the python.org installer's Python (not tested).
- The result is not signed with an Apple developer certificate. On another Mac,
  a downloaded copy is blocked until it is allowed under System Settings,
  Privacy & Security.
