# SecurePassGenerator

A cross-platform desktop password generator built strictly with the Python
standard library and Tkinter — no third-party runtime dependencies, no network
access, and no password persistence.

## Project structure

- `generator.py` — Pure functions with no GUI or disk imports. Builds character
  pools, sanitizes custom symbols, generates passwords via `secrets` (CSPRNG),
  and estimates entropy.
- `app.py` — Redesigned Tkinter GUI calling `generator.py`, featuring dual
  toggleable themes, beveled Canvas framing, keyboard shortcuts, and
  cancellable micro-interactions.
- `settings.py` — Loads and saves user preferences only (never passwords) as
  JSON in the platform config directory, applying Postel's law to clamp or
  default partial, corrupt, or out-of-range values safely.
- `tests/test_generator.py` — `unittest` suite covering pool construction,
  constraints, impossible settings, entropy estimation, architectural
  invariants, and `settings.py` clamping/security behavior.
- `tests/smoke_gui.py` — Optional real-window GUI and clipboard smoke tests.

## Requirements

Python 3.11 or newer with Tkinter (also tested on Python 3.9+ for pure unit
tests).

- **Windows:** the python.org installer includes Tkinter (keep "tcl/tk" ticked).
- **macOS:** the python.org installer includes Tkinter. With Homebrew, install
  the matching Tk package, for example `brew install python-tk@3.15`. Avoid
  Apple's `/usr/bin/python3` for the GUI because its legacy Tk 8.5 can freeze
  when first drawn.
- **Linux:** `sudo apt install python3-tk` (Debian/Ubuntu) or
  `sudo dnf install python3-tkinter` (Fedora).

To verify Tkinter is available, run `python3 -m tkinter`.

## Run

From the repository root:

```bash
python3 app.py
```

On Windows, use `py app.py`.

## Themes & motion

Preferences are persisted in `settings.json` as `"theme": "obsidian" | "swiss"`
and `"reduced_motion": true | false`.

- **Dark Obsidian (Cyber Telemetry):** deep slate/obsidian surfaces
  (`#090C10`, `#11161E`), hairline beveled borders, cyan accent (`#22D3EE`),
  emerald/amber/rose entropy cues, and monospace-first hierarchy.
- **Crisp Swiss Editorial (Light):** off-white canvas (`#F7F7F5`), crisp white
  cards (`#FFFFFF`), strict architectural grid alignment, Swiss red accent
  (`#E11D2A`), and high-contrast grotesque + tabular monospace typography.
- **Motion & reduced motion:** Tkinter-native eased `after()` animations
  (skeleton reveal, character lock-in, shimmer sweep, number pop-in, text state
  swaps, gooey `+` drawer reveal, animated success checkmark, damped horizontal
  error shake, stipple dissolve clear, floating toasts, and delayed "Learn
  more" hover callouts) cancel in-flight frames cleanly on rapid clicks. Toggle
  **Motion / Static** in the top bar (or press `Ctrl+Shift+M` / `⌘⇧M`) to
  enable `reduced_motion`, switching every transition to immediate static
  updates.

## Keyboard shortcuts

| Action | Windows / Linux | macOS |
| --- | --- | --- |
| Regenerate password | `Enter` or `Ctrl+R` | `Enter` or `⌘R` |
| Copy primary password | `Ctrl+Shift+C` (or `Ctrl+C` without selection) | `⌘⇧C` (or `⌘C` without selection) |
| Show / hide password | `Ctrl+H` or `Ctrl+E` | `⌘E` or `⌘⇧H` |
| Switch Obsidian / Swiss theme | `Ctrl+T` | `⌘T` |
| Toggle reduced motion | `Ctrl+Shift+M` | `⌘⇧M` |
| Dismiss tooltip / toast | `Esc` | `Esc` |

## Configuration & security invariants

- **Config path:** settings are saved atomically when closing the app to:
  - Windows: `%APPDATA%\pwgen\settings.json`
  - macOS / Linux: `~/.config/pwgen/settings.json`
- **Settings only, never passwords:** `settings.py` strictly whitelists known
  preference keys and never writes generated passwords, clipboard snapshots, or
  history to disk.
- **Postel's law:** missing, partial, wrong-type, or out-of-range values in
  `settings.json` are safely clamped or defaulted without crashing.
- **Clipboard hygiene:** copied passwords are automatically cleared after the
  configured delay (or immediately on app close), and only if the clipboard
  still matches the copied password. External clipboard managers (such as
  Windows Clipboard History, `Win+V`) may keep their own history.
- **Custom symbols & look-alikes:** custom symbols ignore spaces, control
  characters, duplicates, and glyphs already provided by other enabled classes.
  Enabling ambiguous exclusion removes ``0 O o 1 l I | ` ' "``.
- **Strength estimate:** computed as `length * log2(pool_size)` with repeats,
  or `log2(P(pool_size, length))` without repeats (`< 60` bits weak, `60–89.9`
  fair, `>= 90` strong).

## Test

Run the unit test suite (requires no display):

```bash
python -m unittest discover -s tests
```

For verbose output (use `python3` on macOS/Linux or `py` on Windows):

```bash
python3 -m unittest discover -s tests -v
```

Run the optional live-window GUI & clipboard smoke tests (**warning:** these
open real windows and overwrite your system clipboard; Linux requires `xclip`):

```bash
python3 -m unittest discover -s tests -p "smoke_*.py" -v
```

## Build a standalone executable (optional)

[PyInstaller](https://pyinstaller.org) is only needed for packaging, not for
running the app:

```bash
python3 -m pip install pyinstaller
```

- **Windows** (`dist\pwgen.exe`):
  `py -m PyInstaller --onefile --windowed --name pwgen app.py`
- **macOS** (`dist/PasswordGenerator.app`):
  `python3 -m PyInstaller --windowed --name PasswordGenerator app.py`
- **macOS single binary** (`dist/pwgen`):
  `python3 -m PyInstaller --onefile --name pwgen app.py`

Tested with PyInstaller 6.22.3 on macOS (Homebrew Python 3.15) and on Windows
by the GitHub Actions check.
