"""Load and save the user's settings as JSON. Settings only, never passwords."""

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path
from typing import Any

import generator

THEMES = ("forest", "swiss")

MODES = ("password", "passphrase", "pin")

DEFAULTS: dict[str, Any] = {
    "mode": "password",
    "pin_length": 6,
    "passphrase_words": 6,
    "passphrase_separator": "hyphen",
    "passphrase_capitalize": False,
    "length": 16,
    "uppercase": True,
    "lowercase": True,
    "digits": True,
    "symbols": True,
    "custom_symbols": generator.DEFAULT_SYMBOLS,
    "exclude_ambiguous": False,
    "require_each": True,
    "allow_repeats": True,
    "quantity": 1,
    "clear_seconds": 30,
    "show_passwords": False,
    "theme": "forest",
    "reduced_motion": False,
}

# Allowed inclusive range for each numeric setting.
LIMITS: dict[str, tuple[int, int]] = {
    "length": (generator.MIN_LENGTH, generator.MAX_LENGTH),
    "quantity": (generator.MIN_QUANTITY, generator.MAX_QUANTITY),
    "clear_seconds": (0, 300),
    # Only 4, 6 and 8 are accepted. Other values inside the range use the default.
    "pin_length": (min(generator.PIN_LENGTHS), max(generator.PIN_LENGTHS)),
    "passphrase_words": (generator.MIN_WORDS, generator.MAX_WORDS),
}

# Allowed values for each text setting with a fixed list.
CHOICES: dict[str, tuple[str, ...]] = {
    "mode": MODES,
    "passphrase_separator": tuple(generator.SEPARATORS),
}


def settings_path() -> Path:
    r"""Return %APPDATA%\pwgen\settings.json, or ~/.config/pwgen/settings.json."""
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        base = Path.home() / ".config"
    return base / "pwgen" / "settings.json"


def _clamp_int(value: object, low: int, high: int, default: int) -> int:
    """Coerce a numeric value to an integer clamped within [low, high]."""
    if isinstance(value, bool):
        return default
    parsed: int | None = None
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, float):
        if math.isfinite(value):
            parsed = round(value)
    elif isinstance(value, str):
        text = value.strip()
        if text:
            try:
                parsed = int(text)
            except ValueError:
                try:
                    as_float = float(text)
                except ValueError:
                    parsed = None
                else:
                    if math.isfinite(as_float):
                        parsed = round(as_float)
    if parsed is None:
        return default
    return max(low, min(high, parsed))


def _coerce_bool(value: object, default: bool) -> bool:
    """Coerce a boolean (or canonical 'true'/'false' string) safely."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized == "true":
            return True
        if normalized == "false":
            return False
    return default


def normalize_theme(value: object) -> str:
    """Normalize any stored theme value to 'forest' or 'swiss'.

    Maps 'obsidian', 'forest', 'black_forest', '', None, and any unknown value
    to 'forest', while preserving 'swiss' as 'swiss'.
    """
    if isinstance(value, str) and value.strip().lower() == "swiss":
        return "swiss"
    return "forest"


def _coerce_theme(value: object, _default: str = "forest") -> str:
    """Normalize a saved theme identifier to 'forest' or 'swiss'."""
    return normalize_theme(value)


def _coerce_choice(value: object, choices: tuple[str, ...], default: str) -> str:
    """Match a saved word against the allowed ones, ignoring case and spaces."""
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in choices:
            return normalized
    return default


def sanitize_settings(raw: object) -> dict[str, Any]:
    """Apply Postel's law: tolerate partial, wrong-type, or out-of-range inputs.

    Unknown keys (such as accidental password or clipboard fields) are always
    dropped so only known preference keys can enter or leave settings.json.
    """
    result: dict[str, Any] = dict(DEFAULTS)
    if not isinstance(raw, dict):
        return result

    for key, default in DEFAULTS.items():
        if key not in raw:
            continue
        value = raw[key]
        if key in LIMITS:
            low, high = LIMITS[key]
            result[key] = _clamp_int(value, low, high, default)
            if key == "pin_length" and result[key] not in generator.PIN_LENGTHS:
                result[key] = default
        elif key in CHOICES:
            result[key] = _coerce_choice(value, CHOICES[key], default)
        elif key == "theme":
            result[key] = _coerce_theme(value, default)
        elif isinstance(default, bool):
            result[key] = _coerce_bool(value, default)
        elif isinstance(default, str):
            if isinstance(value, str):
                result[key] = value
    return result


def load_settings(path: Path | str | None = None) -> dict[str, Any]:
    """Return the saved settings, clamping/defaulting anything missing or invalid.

    A missing, unreadable, or damaged file is never an error: defaults apply.
    """
    try:
        target = Path(path) if path is not None else settings_path()
        saved = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        return dict(DEFAULTS)
    return sanitize_settings(saved)


def save_settings(values: dict[str, Any], path: Path | str | None = None) -> None:
    """Write sanitized known settings to disk. Unknown keys are always dropped.

    Never stores passwords, clipboard contents, or generation history.
    Raises OSError if the file cannot be written.
    """
    target = Path(path) if path is not None else settings_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    data = sanitize_settings(values)
    # Write to a temporary file in the same directory so replacement is atomic.
    temporary = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        if os.name == "posix":
            try:
                os.chmod(temporary, 0o600)
            except OSError:
                pass
        os.replace(temporary, target)
    except BaseException:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        raise
