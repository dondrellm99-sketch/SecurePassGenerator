"""Load and save the user's settings as JSON. Settings only, never passwords."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import generator

DEFAULTS = {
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
    "show_passwords": True,
}

# Allowed range for each numeric setting.
LIMITS = {
    "length": (generator.MIN_LENGTH, generator.MAX_LENGTH),
    "quantity": (generator.MIN_QUANTITY, generator.MAX_QUANTITY),
    "clear_seconds": (0, 300),
}


def settings_path() -> Path:
    r"""Return %APPDATA%\pwgen\settings.json, or ~/.config/pwgen/settings.json."""
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    else:
        base = Path.home() / ".config"
    return base / "pwgen" / "settings.json"


def load_settings(path: Path | None = None) -> dict:
    """Return the saved settings, with defaults for anything missing or invalid.

    A missing or damaged file is not an error: the app just starts with defaults.
    """
    result = dict(DEFAULTS)
    try:
        saved = json.loads(Path(path or settings_path()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return result
    if not isinstance(saved, dict):
        return result
    for key, default in DEFAULTS.items():
        value = saved.get(key)
        # type() rather than isinstance(), because True also counts as an int.
        if type(value) is not type(default):
            continue
        if key in LIMITS and not LIMITS[key][0] <= value <= LIMITS[key][1]:
            continue
        result[key] = value
    return result


def save_settings(values: dict, path: Path | None = None) -> None:
    """Write the known settings to disk. Any other key in `values` is dropped.

    Raise OSError if the file cannot be written.
    """
    target = Path(path or settings_path())
    target.parent.mkdir(parents=True, exist_ok=True)
    data = {key: values[key] for key in DEFAULTS if key in values}
    # Write a temporary file first so a crash cannot leave half a settings file.
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(temporary, target)
