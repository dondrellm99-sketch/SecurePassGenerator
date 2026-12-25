"""Password generation: character sets, random selection and entropy estimates.

Pure functions only. Nothing here imports tkinter or touches the disk.
"""

from __future__ import annotations

import math
import secrets
import string
from dataclasses import dataclass

MIN_LENGTH = 4
MAX_LENGTH = 128
MIN_QUANTITY = 1
MAX_QUANTITY = 20

DEFAULT_SYMBOLS = string.punctuation

# Assumption: "0 O o 1 l I | and similar look-alikes" also covers the three
# quote-like marks ` ' " which are easy to mistake for one another.
AMBIGUOUS_CHARACTERS = "0Oo1lI|`'\""
_AMBIGUOUS_SET = frozenset(AMBIGUOUS_CHARACTERS)

# Entropy below FAIR_BITS is weak; at STRONG_BITS or above it is strong.
# METER_MAX_BITS is the 100% scale reference for strength meters.
FAIR_BITS = 60
STRONG_BITS = 90
METER_MAX_BITS = 128.0


class GeneratorError(ValueError):
    """The requested settings cannot produce a password."""


@dataclass(frozen=True)
class Options:
    """The settings that decide what one password looks like."""

    length: int = 16
    uppercase: bool = True
    lowercase: bool = True
    digits: bool = True
    symbols: bool = True
    custom_symbols: str = DEFAULT_SYMBOLS
    exclude_ambiguous: bool = False
    require_each: bool = True
    allow_repeats: bool = True


@dataclass(frozen=True)
class PoolStats:
    """Usable character counts per class and total active pool size."""

    uppercase: int
    lowercase: int
    digits: int
    symbols: int
    total: int
    enabled_sets: int


def _is_strict_int(value: object) -> bool:
    """Return True only for genuine integers (excluding booleans)."""
    return isinstance(value, int) and not isinstance(value, bool)


def sanitize_custom_symbols(
    raw: str,
    taken: set[str] | frozenset[str] = frozenset(),
    exclude_ambiguous: bool = False,
) -> str:
    """Return unique printable non-space symbols not already in `taken`.

    Preserves input order. Optionally strips look-alike characters.
    """
    if not isinstance(raw, str):
        return ""
    excluded = _AMBIGUOUS_SET if exclude_ambiguous else frozenset()
    return "".join(
        char
        for char in dict.fromkeys(raw)
        if char.isprintable()
        and not char.isspace()
        and char not in taken
        and char not in excluded
    )


def build_sets(options: Options) -> list[str]:
    """Return the characters of each enabled set, one string per set.

    No character appears in two strings or twice in one string. An enabled
    symbol set with no usable characters is returned as an empty string.
    """
    sets: list[str] = []
    if options.uppercase:
        sets.append(string.ascii_uppercase)
    if options.lowercase:
        sets.append(string.ascii_lowercase)
    if options.digits:
        sets.append(string.digits)
    if options.symbols:
        # Assumption: the symbol field ignores spaces, control characters,
        # repeats, and characters that another enabled set already provides.
        taken = set("".join(sets))
        sets.append(sanitize_custom_symbols(options.custom_symbols, taken=taken))
    if options.exclude_ambiguous:
        sets = [
            "".join(char for char in characters if char not in _AMBIGUOUS_SET)
            for characters in sets
        ]
    return sets


def build_pool(options: Options) -> str:
    """Return every character a password may contain, without duplicates."""
    return "".join(build_sets(options))


def pool_stats(options: Options) -> PoolStats:
    """Return available character counts per class and active pool totals.

    Per-class counts reflect `exclude_ambiguous` (and custom symbol filtering
    against active non-symbol classes) even when a class is currently toggled
    off, so UI controls can preview how many glyphs each toggle contributes.
    """
    excluded = _AMBIGUOUS_SET if options.exclude_ambiguous else frozenset()
    upper = "".join(c for c in string.ascii_uppercase if c not in excluded)
    lower = "".join(c for c in string.ascii_lowercase if c not in excluded)
    digits = "".join(c for c in string.digits if c not in excluded)
    taken: set[str] = set()
    if options.uppercase:
        taken.update(string.ascii_uppercase)
    if options.lowercase:
        taken.update(string.ascii_lowercase)
    if options.digits:
        taken.update(string.digits)
    symbols = sanitize_custom_symbols(
        options.custom_symbols,
        taken=taken,
        exclude_ambiguous=options.exclude_ambiguous,
    )
    active_sets = build_sets(options)
    return PoolStats(
        uppercase=len(upper),
        lowercase=len(lower),
        digits=len(digits),
        symbols=len(symbols),
        total=sum(len(group) for group in active_sets),
        enabled_sets=len(active_sets),
    )


def find_problem(options: Options) -> str | None:
    """Return why the options cannot be used, or None if they are fine."""
    sets = build_sets(options)
    if not sets:
        return "Enable at least one character set."
    if options.symbols and (
        not isinstance(options.custom_symbols, str) or not options.custom_symbols
    ):
        return "Symbols are enabled, but the custom symbol set is empty."
    if "" in sets:
        return (
            "The custom symbol set has no usable characters. Spaces, excluded "
            "look-alikes and characters from other enabled sets are ignored."
        )
    if not _is_strict_int(options.length):
        return f"Length must be a whole number from {MIN_LENGTH} to {MAX_LENGTH}."
    # With a minimum length of 4 and four sets, only an out-of-range length can
    # fail this. It comes before the range check so the message explains why.
    if options.require_each and 0 <= options.length < len(sets):
        return (
            f"Length {options.length} is too short for one character from each "
            f"of the {len(sets)} enabled sets."
        )
    if not MIN_LENGTH <= options.length <= MAX_LENGTH:
        return f"Length must be a whole number from {MIN_LENGTH} to {MAX_LENGTH}."
    pool_size = sum(len(characters) for characters in sets)
    if not options.allow_repeats and options.length > pool_size:
        return (
            f"Length {options.length} is more than the {pool_size} different "
            "characters available. Shorten it or allow repeats."
        )
    return None


def _check(options: Options) -> None:
    """Raise GeneratorError if the options cannot be used."""
    problem = find_problem(options)
    if problem:
        raise GeneratorError(problem)


def generate_password(options: Options) -> str:
    """Return one random password. Raise GeneratorError if that is impossible."""
    _check(options)
    sets = build_sets(options)
    available = list("".join(sets))
    chosen: list[str] = []

    def take(source: str | list[str]) -> None:
        char = secrets.choice(source)
        chosen.append(char)
        if not options.allow_repeats:
            available.remove(char)

    if options.require_each:
        for characters in sets:
            take(characters)
    while len(chosen) < options.length:
        take(available)
    if options.require_each:
        # Otherwise the required characters would always come first.
        secrets.SystemRandom().shuffle(chosen)
    return "".join(chosen)


def generate_passwords(options: Options, quantity: int = 1) -> list[str]:
    """Return `quantity` independently generated passwords (1 to 20).

    "No repeated characters" applies within each password, not across them.
    """
    if not _is_strict_int(quantity) or not MIN_QUANTITY <= quantity <= MAX_QUANTITY:
        raise GeneratorError(
            f"Quantity must be a whole number from {MIN_QUANTITY} to {MAX_QUANTITY}."
        )
    _check(options)
    return [generate_password(options) for _ in range(quantity)]


def estimate_entropy(options: Options) -> float:
    """Return the estimated entropy, in bits, of one password.

    With repeats: length * log2(pool size). Without repeats: log2 of the exact
    number of permutations.

    Assumption: "require one from each set" is ignored here. It rules out some
    passwords, so the estimate is a little high, mostly at short lengths.
    """
    _check(options)
    pool_size = len(build_pool(options))
    if options.allow_repeats:
        return options.length * math.log2(pool_size)
    return math.log2(math.perm(pool_size, options.length))


def strength_label(bits: float) -> str:
    """Return "weak", "fair" or "strong" for an entropy value in bits."""
    if bits < FAIR_BITS:
        return "weak"
    if bits < STRONG_BITS:
        return "fair"
    return "strong"


def strength_ratio(bits: float) -> float:
    """Map entropy bits onto [0.0, 1.0] for strength progress gauges."""
    if not isinstance(bits, (int, float)) or isinstance(bits, bool) or not math.isfinite(bits):
        return 0.0
    if bits <= 0.0:
        return 0.0
    return min(1.0, bits / METER_MAX_BITS)


def classify_character(char: str) -> str:
    """Return 'upper', 'lower', 'digit', or 'symbol' for a single character."""
    if len(char) == 1:
        if "A" <= char <= "Z":
            return "upper"
        if "a" <= char <= "z":
            return "lower"
        if "0" <= char <= "9":
            return "digit"
    return "symbol"
