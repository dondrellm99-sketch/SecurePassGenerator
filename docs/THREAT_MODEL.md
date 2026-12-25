# Threat model

Version 1, covering the generator as of the uniform-sampling fix. Revise it
whenever a feature changes what is stored, what leaves the app, or how a
password is shown.

## What the app protects

- **Generated passwords and PINs** while they are on screen, on the clipboard,
  or in memory.
- **The randomness** behind them. It must come from the operating system's
  cryptographically secure generator, through Python's `secrets` module.
- **The strength claims.** A password's entropy and crack-time estimate must
  describe the sampler that really runs, not an idealised one.

The app stores only settings. Settings are never passwords, clipboard
contents, or history (see `settings.py`).

## Assets and where they live

| Asset | Lives in | Persisted? |
| --- | --- | --- |
| Generated password | Process memory, window, clipboard | No |
| Copied password | System clipboard, until cleared | Only if a clipboard manager keeps history |
| Settings (length, sets, theme) | `settings.json` in the config folder | Yes, no secrets |

## Adversaries

| # | Adversary | Capability | In scope? |
| --- | --- | --- | --- |
| A1 | Shoulder surfer or someone in the room | Reads the screen | Yes, by default. Passwords are masked on launch (`show_passwords: False`). Revealing one takes a deliberate keystroke. |
| A2 | Screen recording or screen sharing | Records what is shown | Partly. Hiding the password helps. The app can't stop a recording. |
| A3 | Another app reading the clipboard | Polls the clipboard | Yes. Copies are cleared after the configured delay, and only if the clipboard still matches. |
| A4 | Clipboard manager history (such as Windows `Win+V`) | Keeps copies after the app clears them | No. The app can't control it. The README says so. |
| A5 | Offline attacker with a leaked password hash | Guesses at billions of hashes per second | Yes, as the main threat. The app can't prevent it, so the strength estimate exists to make the risk visible. |
| A6 | Online attacker against a login form | Guesses through the site, which may rate-limit | Yes, for PINs. This is the only realistic threat for a PIN. |
| A7 | Someone with the settings file | Reads `settings.json` | Yes. It holds no secrets, so this is harmless. |
| A8 | Malware or a compromised operating system | Reads memory, keystrokes, or the RNG | No. If the machine is compromised, no generator can help. |

## Assumptions

- The operating system's CSPRNG (`os.urandom`, behind `secrets`) is sound.
- The Python interpreter and standard library are not tampered with.
- The user copies a password only into the place it's meant for.
- Attacker speeds in `generator.ATTACK_MODELS` are order-of-magnitude
  assumptions, not measurements, and the repository owner confirmed them on
  2026-12-24. Crack-time figures are only as good as these numbers.

## Attacker models for time-to-crack

Each figure is the expected time to find a password by guessing in random order,
which is half the keyspace divided by the guess rate.

| Model | Guesses per second | Applies to |
| --- | --- | --- |
| Online, rate-limited | 10 | PINs and login forms |
| Offline, slow hash (bcrypt-class) | 10,000 | Leaked hashes stored with a slow function |
| Offline, fast hash (GPU rig) | 100,000,000,000 | Leaked hashes stored with MD5 or SHA-class functions |

The UI should show the offline fast-hash figure as the headline. A password that
survives that case survives the others. Showing the online figure next to a
normal password would be misleading, since online attacks are throttled.
Phase 1 adds the functions. The UI does not display these figures yet.

## Controls, mapped to code and tests

| Control | Where | Tested by |
| --- | --- | --- |
| CSPRNG only, no `random` | `generator.py` (`secrets` throughout) | `ArchitectureInvariantTests` |
| Uniform over valid passwords | `generate_password` (rejection sampling) | `UniformityTests` (chi-square) |
| Exact entropy, not the naive formula | `count_passwords`, `estimate_entropy` | `ExactEntropyTests` (brute-force count) |
| Crack-time estimate with stated models | `expected_crack_seconds`, `ATTACK_MODELS` | `CrackTimeTests` |
| Passwords masked by default | `settings.py` (`DEFAULTS`), `app.py` (`show_passwords`) | `DefaultsTests`, GUI smoke tests |
| Clipboard cleared after delay, and on close | `app.py` (`clear_clipboard`, `close`) | GUI smoke tests |
| Settings only, unknown keys dropped | `settings.py` (`sanitize_settings`) | `SettingsTests` |
| No network access | Whole project, standard library only | `ArchitectureInvariantTests` |

## Known gaps

- Clipboard clearing only runs while the app is open. A copy made just before
  the app is force-quit stays on the clipboard.
- The entropy figure assumes the sampler is correct. The uniformity test guards
  that, but it covers small configurations only.
- Crack-time numbers depend on the attacker speeds above, which will age.
