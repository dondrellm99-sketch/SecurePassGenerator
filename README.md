# SecurePassGenerator

A cross-platform desktop password, passphrase and PIN generator built strictly
with the Python standard library and Tkinter — no third-party runtime
dependencies, no network access, and nothing generated is ever saved.

## Modes

Choose **Password**, **Passphrase** or **PIN** at the top of the window. Each
shows only its own controls. Masking, copying and clipboard auto-clear work the
same way in all three, and the chosen mode is remembered.

- **Password:** 4–128 characters from the character sets you enable.
- **Passphrase:** 4–10 words (default 6) drawn from the EFF large wordlist,
  joined by a space, hyphen, period or nothing, optionally capitalized. Each
  word adds about 12.9 bits. The separator and capitals add none. A shown
  passphrase wraps so you can read all of it. Guessing times are shown for
  offline attackers.
- **PIN:** 4, 6 or 8 digits (default 6), for systems that lock out repeated
  guesses. **Not a password substitute.** It gets no strength label, and only
  the online, rate-limited guessing time is shown.

## Project structure

- `generator.py` — Pure functions with no GUI or disk imports. Builds character
  pools, sanitizes custom symbols, generates passwords, PINs and passphrases via
  `secrets` (CSPRNG), and computes entropy from exact counts.
- `wordlist.py` — Loads and checks `wordlists/eff_large_wordlist.txt`.
- `app.py` — Quiet, flat Tkinter GUI calling `generator.py`, featuring dual
  toggleable themes, hairline 1px grids, live policy validation/regeneration,
  keyboard shortcuts, and restrained `reduced_motion`-aware transitions.
- `settings.py` — Loads and saves user preferences only (never passwords) as
  JSON in the platform config directory, applying Postel's law to clamp or
  default partial, corrupt, or out-of-range values safely.
- `tests/test_generator.py` — `unittest` suite covering pool construction,
  constraints, impossible settings, exact entropy (checked against brute-force
  counts), chi-square uniformity of characters and words, PINs, passphrases,
  wordlist checks, crack-time estimates, architectural invariants, and
  `settings.py` clamping/security behavior.
- `build_macos.py` — Builds the macOS app.
- `docs/THREAT_MODEL.md` — adversaries, assumptions, and controls.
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

Preferences are persisted in `settings.json` as `"theme": "forest" | "swiss"`
and `"reduced_motion": true | false`.

- **Black + Forest Green (`forest`):** near-pure black canvas (`#050605`),
  dark card surface (`#0B0D0C`), inset/drawer surface (`#111512`), `1px`
  hairline borders (`#1E2B23`), high-contrast off-white ink (`#F2F5F3`), muted
  text (`#8A9990`), and forest green accent (`#2E8B57`, hover `#39A368`,
  pressed `#236B43`, soft tint `#13261B`) used sparingly for active focus,
  selection, and the primary Copy CTA.
- **Crisp Swiss (`swiss`):** off-white canvas (`#F6F6F4`), crisp white cards
  (`#FFFFFF`), `1px` hairline rules (`#141414`), primary ink (`#141414`), and
  Swiss red (`#D61F26`) used sparingly for active focus and the primary Copy CTA.
- **Motion & reduced motion:** restrained, purposeful transitions only — a
  short `Copy` / `Copied` state swap, a subtle horizontal error shake on
  invalid policy constraints, and smooth expand/collapse on the Advanced Policy
  drawer. Toggle **Motion / Static** in the header (or press `Ctrl+Shift+M` /
  `⌘⇧M`) to enable `reduced_motion`, switching transitions to instant updates.

## Keyboard shortcuts

| Action | Windows / Linux | macOS |
| --- | --- | --- |
| Regenerate password | `Enter` or `Ctrl+R` | `Enter` or `⌘R` |
| Copy primary password | `Ctrl+Shift+C` (or `Ctrl+C` without selection) | `⌘⇧C` (or `⌘C` without selection) |
| Show / hide password | `Ctrl+H` or `Ctrl+E` | `⌘E` or `⌘⇧H` |
| Switch Forest / Swiss theme | `Ctrl+T` | `⌘T` |
| Toggle reduced motion | `Ctrl+Shift+M` | `⌘⇧M` |

On screens too short to show everything, such as 768 pixels high, the shortcut
hints at the bottom are hidden and the spacing is tighter.

## Configuration & security invariants

- **Config path:** settings are saved atomically when closing the app to:
  - Windows: `%APPDATA%\pwgen\settings.json`
  - macOS / Linux: `~/.config/pwgen/settings.json`
- **Settings only, never secrets:** `settings.py` strictly whitelists known
  preference keys and never writes generated passwords, passphrases, PINs,
  clipboard snapshots, or history to disk.
- **Postel's law:** missing, partial, wrong-type, or out-of-range values in
  `settings.json` are safely clamped or defaulted without crashing.
- **Clipboard hygiene:** copied passwords are automatically cleared after the
  configured delay (or immediately on app close), and only if the clipboard
  still matches the copied password. External clipboard managers (such as
  Windows Clipboard History, `Win+V`) may keep their own history.
- **Custom symbols & look-alikes:** custom symbols ignore spaces, control
  characters, duplicates, and glyphs already provided by other enabled classes.
  Enabling ambiguous exclusion removes ``0 O o 1 l I | ` ' "``.
- **Uniform sampling:** every valid password is equally likely. Passwords are
  drawn from the whole pool, and any draw missing a required set is rejected.
  Earlier versions chose the required characters first and then shuffled. In
  one tested configuration (length 4, two required sets) that made some valid
  passwords 33% more likely than others.
- **Strength estimate:** log2 of the exact number of valid passwords, computed
  by inclusion-exclusion over the required sets, so it accounts for "require
  one from each" and "no repeats". Labels: `< 60` bits weak, `60–89.9` fair,
  `>= 90` strong. Earlier versions ignored the required-set rule. At length 4
  with four required sets they overstated entropy by about 6.6 bits, which is
  the worst case across the settings the UI allows.
- **Threat model:** see `docs/THREAT_MODEL.md` for adversaries, assumptions,
  and the controls that address them.

## Wordlist attribution

`wordlists/eff_large_wordlist.txt` is the
[EFF large wordlist](https://www.eff.org/deeplinks/2016/07/new-wordlists-random-passphrases)
by the Electronic Frontier Foundation, used under the
[Creative Commons Attribution 4.0 International License](https://creativecommons.org/licenses/by/4.0/)
in line with [EFF's copyright policy](https://www.eff.org/copyright). The only
change is a comment header with this notice. The words are unmodified. EFF does
not endorse this project.

## Test

Run the unit test suite (requires no display):

```bash
python -m unittest discover -s tests
```

For verbose output (use `python3` on macOS/Linux or `py` on Windows):

```bash
python3 -m unittest discover -s tests -v
```

Run only the PIN, passphrase and wordlist tests:

```bash
python3 -m unittest discover -s tests -k Pin -k Passphrase -k Wordlist -v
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
  `py -m PyInstaller --onefile --windowed --name pwgen --add-data "wordlists/eff_large_wordlist.txt:wordlists" app.py`
- **macOS** (`dist/PasswordGenerator.app`):
  `python3 build_macos.py`
- **macOS single binary** (`dist/pwgen`):
  `python3 -m PyInstaller --onefile --name pwgen --add-data "wordlists/eff_large_wordlist.txt:wordlists" app.py`

`--add-data` puts the wordlist inside the build. Without it, passphrase mode
reports that the wordlist could not be read.

On macOS, build the app with the script, not with PyInstaller directly.
PyInstaller can mark the app with an older macOS SDK than your Python and Tk, and
the window then opens blank. The script raises that version to match and signs
the app again. The single binary gets the same older version and its window has
not been checked, so prefer the app.

The macOS app was checked on screen with PyInstaller 6.22.3, Homebrew Python
3.15 and macOS 27. The GitHub Actions check builds and starts the Windows
version.
