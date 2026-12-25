# Threat model

Version 2, covering password, passphrase and PIN modes. Revise it whenever a
feature changes what is stored, what leaves the app, or how a secret is shown.

## What the app protects

- **Generated passwords, passphrases and PINs** while they are on screen, on
  the clipboard, or in memory.
- **The randomness** behind them. It must come from the operating system's
  cryptographically secure generator, through Python's `secrets` module.
- **The strength claims.** Each entropy figure and crack-time estimate must
  describe the sampler that really runs, not an idealised one.

The app stores only settings. Settings are never passwords, clipboard
contents, or history (see `settings.py`).

## Assets and where they live

| Asset | Lives in | Persisted? |
| --- | --- | --- |
| Generated password, passphrase or PIN | Process memory, window, clipboard | No |
| Copied value | System clipboard, until cleared | Only if a clipboard manager keeps history |
| Settings (mode, lengths, word count, theme) | `settings.json` in the config folder | Yes, no secrets |
| EFF wordlist | `wordlists/`, bundled with the app | Yes, public data |

## Adversaries

| # | Adversary | Capability | In scope? |
| --- | --- | --- | --- |
| A1 | Shoulder surfer or someone in the room | Reads the screen | Yes, by default. Every mode is masked on launch (`show_passwords: False`). Revealing one takes a deliberate keystroke. |
| A2 | Screen recording or screen sharing | Records what is shown | Partly. Hiding the password helps. The app can't stop a recording. |
| A3 | Another app reading the clipboard | Polls the clipboard | Yes. Copies are cleared after the configured delay, and only if the clipboard still matches. |
| A4 | Clipboard manager history (such as Windows `Win+V`) | Keeps copies after the app clears them | No. The app can't control it. The README says so. |
| A5 | Offline attacker with a leaked password hash | Guesses at billions of hashes per second | Yes, as the main threat. The app can't prevent it, so the strength estimate exists to make the risk visible. |
| A6 | Online attacker against a login form | Guesses through the site, which may rate-limit | Yes. It is the only attack a PIN is meant to withstand, and only with a lockout. |
| A7 | Someone with the settings file | Reads `settings.json` | Yes. It holds no secrets, so this is harmless. |
| A8 | Malware or a compromised operating system | Reads memory, keystrokes, or the RNG | No. If the machine is compromised, no generator can help. |

## Assumptions

- The operating system's CSPRNG (`os.urandom`, behind `secrets`) is sound.
- The Python interpreter and standard library are not tampered with.
- The user copies a password only into the place it's meant for.
- Attacker speeds in `generator.ATTACK_MODELS` are order-of-magnitude
  assumptions, not measurements, and the repository owner confirmed them on
  2026-12-24. Crack-time figures are only as good as these numbers.

## What each mode relies on

| Mode | Entropy | What its safety relies on | Time to guess shown |
| --- | --- | --- | --- |
| Password | log2 of the exact count. 104.5 bits at the defaults | Length and character sets | None yet |
| Passphrase | log2(7776), about 12.9 bits, per word. 77.5 bits for 6 words | **Attacker speed.** See below | Offline, fast and slow hash |
| PIN | 13.3, 19.9 or 26.6 bits for 4, 6 or 8 digits | **Lockout.** The system must stop the attacker after a few wrong guesses | Online only |

**The PIN relies on lockout.** Its keyspace is tiny. At 10 guesses a second,
which is rate limiting without a lockout, a 4-digit PIN is expected to fall in
about 8 minutes, a 6-digit one in 14 hours and an 8-digit one in 58 days.
Against a leaked fast hash, any of them falls in under a second. With a lockout
after k tries, the chance of success is about k in 10,000 for 4 digits. The app
cannot check that a system locks out, so it shows a permanent warning, gives a
PIN no strength label, and shows no offline figure that could suggest a PIN is
meant to face one.

**Passphrases depend on attacker speed.** With 4 words, a GPU rig against a fast
hash is expected to need about 5 hours, while the same passphrase behind a slow
hash lasts about 5,800 years. With 6 words the figures are about 35,000 years
and 350 billion years. The count assumes the attacker knows the wordlist,
separator and word count, so strength comes only from the random choice of words.

## Attacker models for time-to-crack

Each figure is the expected time to find a password by guessing in random order,
which is half the keyspace divided by the guess rate.

| Model | Guesses per second | Applies to |
| --- | --- | --- |
| Online, rate-limited | 10 | PINs and login forms |
| Offline, slow hash (bcrypt-class) | 10,000 | Leaked password or passphrase hashes stored with a slow function |
| Offline, fast hash (GPU rig) | 100,000,000,000 | Leaked password or passphrase hashes stored with MD5 or SHA-class functions |

The UI should show the offline fast-hash figure as the headline. A password that
survives that case survives the others. Showing the online figure next to a
normal password would be misleading, since online attacks are throttled.
Passphrase mode shows both offline figures, fast hash first. PIN mode shows only
the online figure. Password mode does not show a figure yet.

## Controls, mapped to code and tests

| Control | Where | Tested by |
| --- | --- | --- |
| CSPRNG only, no `random` | `generator.py` (`secrets` throughout) | `ArchitectureInvariantTests` |
| Uniform over valid passwords | `generate_password` (rejection sampling) | `UniformityTests` (chi-square) |
| Exact entropy, not the naive formula | `count_passwords`, `estimate_entropy` | `ExactEntropyTests` (brute-force count) |
| Crack-time estimate with stated models | `expected_crack_seconds`, `ATTACK_MODELS` | `CrackTimeTests` |
| Passwords masked by default | `settings.py` (`DEFAULTS`), `app.py` (`show_passwords`) | `DefaultsTests`, GUI smoke tests |
| Clipboard cleared after delay, and on close | `app.py` (`clear_clipboard`, `close`) | GUI smoke tests |
| PIN is 4, 6 or 8 digits, drawn uniformly | `pin_options` | `PinTests` |
| PIN warning always shown, no strength label, online figure only | `app.py` (`PIN_WARNING`, `_crack_text`) | GUI smoke tests |
| Words drawn uniformly | `generate_passphrase` (`secrets.choice`) | `PassphraseTests` (chi-square) |
| Wordlist checked on load: 7,776 unique lowercase words, none starting another | `wordlist.py` | `WordlistTests` |
| Settings only, unknown keys dropped | `settings.py` (`sanitize_settings`) | `SettingsTests` |
| No network access | Whole project, standard library only | `ArchitectureInvariantTests` |

## Known gaps

- Clipboard clearing only runs while the app is open. A copy made just before
  the app is force-quit stays on the clipboard.
- The entropy figure assumes the sampler is correct. The uniformity test guards
  that, but it covers small configurations only.
- Crack-time numbers depend on the attacker speeds above, which will age.
- The app cannot know whether the system a PIN is used on locks out.
- A shown passphrase is wrapped so all of it is readable, including by anyone
  looking at the screen.
