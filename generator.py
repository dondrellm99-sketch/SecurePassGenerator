"""Password, PIN and passphrase generation, with exact entropy.

Pure functions only. Nothing here imports tkinter or touches the disk.
"""

from __future__ import annotations

import math
import secrets
import string
from collections.abc import Sequence
from dataclasses import dataclass

MIN_LENGTH = 4
MAX_LENGTH = 128
MIN_QUANTITY = 1
MAX_QUANTITY = 20
# Rejection-sampling budget for "require one from each set" (see generate_password).
MAX_ATTEMPTS = 10_000

DEFAULT_SYMBOLS = string.punctuation

PIN_LENGTHS = (4, 6, 8)

MIN_WORDS = 4
MAX_WORDS = 10
# Setting name to the text placed between words.
SEPARATORS: dict[str, str] = {"space": " ", "hyphen": "-", "period": ".", "none": ""}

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
class PassphraseOptions:
    """The settings that decide what one passphrase looks like."""

    words: int = 6
    separator: str = "hyphen"  # a key of SEPARATORS
    capitalize: bool = False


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


def _draw(allow_repeats: bool, pool: str, length: int) -> str:
    """Return a uniformly random string from the pool.

    With repeats, every position is independent. Without repeats, each draw
    removes its character from the pool, so every ordering is equally likely.
    """
    if allow_repeats:
        return "".join(secrets.choice(pool) for _ in range(length))
    remaining = list(pool)
    chosen: list[str] = []
    for _ in range(length):
        chosen.append(remaining.pop(secrets.randbelow(len(remaining))))
    return "".join(chosen)


def _covers_every_set(candidate: str, sets: list[str]) -> bool:
    """Return True if the candidate has at least one character from each set."""
    return all(any(char in characters for char in candidate) for characters in sets)


def generate_password(options: Options) -> str:
    """Return one random password. Raise GeneratorError if that is impossible.

    Uniform over valid passwords. Drawing from the whole pool and rejecting any
    candidate that misses a required set gives every valid password the same
    chance. The earlier method (pick the required characters first, then
    shuffle) was not: in a tested configuration it made some valid passwords
    33% more likely than others.
    """
    _check(options)
    sets = build_sets(options)
    pool = "".join(sets)
    for _ in range(MAX_ATTEMPTS):
        candidate = _draw(options.allow_repeats, pool, options.length)
        if not options.require_each or _covers_every_set(candidate, sets):
            return candidate
    # Measured worst case over the allowed settings: about 1 in 97 draws is
    # accepted (length 4, four sets, one symbol). The chance of 10,000 misses
    # in a row is about e^-103, so this line is effectively unreachable.
    raise GeneratorError("Could not build a password with these settings.")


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


def count_passwords(options: Options) -> int:
    """Return the exact number of distinct valid passwords for these options.

    The sets are disjoint, so inclusion-exclusion gives the count exactly. For
    each subset S of the required sets, the passwords that avoid every set in S
    number (N - sum of |S|)^length with repeats, or P(N - sum of |S|, length)
    without. Alternating sums over all subsets leave the passwords that use
    every set at least once.
    """
    _check(options)
    sizes = [len(characters) for characters in build_sets(options)]
    pool_size = sum(sizes)
    # Without "require one from each", no inclusion-exclusion is needed.
    masks = range(1 << len(sizes)) if options.require_each else [0]
    total = 0
    for mask in masks:
        removed = sum(size for bit, size in enumerate(sizes) if mask >> bit & 1)
        sign = -1 if bin(mask).count("1") % 2 else 1
        available = pool_size - removed
        if options.allow_repeats:
            ways = available**options.length
        else:
            ways = math.perm(available, options.length)
        total += sign * ways
    return total


def estimate_entropy(options: Options) -> float:
    """Return the entropy, in bits, of one password drawn from these options.

    This is log2 of the exact count from count_passwords, so it accounts for
    "require one from each set" and for "no repeated characters".
    """
    return math.log2(count_passwords(options))


def pin_options(length: int) -> Options:
    """Return the Options for a PIN: digits only, repeats allowed.

    Raise GeneratorError unless the length is 4, 6 or 8. Generating and counting
    then go through the same code as passwords.
    """
    if not _is_strict_int(length) or length not in PIN_LENGTHS:
        raise GeneratorError("PIN length must be 4, 6 or 8.")
    return Options(
        length=length,
        uppercase=False,
        lowercase=False,
        digits=True,
        symbols=False,
        exclude_ambiguous=False,
        require_each=False,
        allow_repeats=True,
    )


def _check_passphrase(options: PassphraseOptions, words: Sequence[str]) -> None:
    """Raise GeneratorError if a passphrase cannot be made from these."""
    if not _is_strict_int(options.words) or not MIN_WORDS <= options.words <= MAX_WORDS:
        raise GeneratorError(
            f"Word count must be a whole number from {MIN_WORDS} to {MAX_WORDS}."
        )
    if options.separator not in SEPARATORS:
        raise GeneratorError(f"Separator must be one of: {', '.join(SEPARATORS)}.")
    if not words:
        raise GeneratorError("The wordlist is empty.")


def generate_passphrase(options: PassphraseOptions, words: Sequence[str]) -> str:
    """Return one passphrase of words drawn uniformly, with repeats allowed.

    `words` is the checked list from wordlist.load_words().
    """
    _check_passphrase(options, words)
    chosen = [secrets.choice(words) for _ in range(options.words)]
    if options.capitalize:
        chosen = [word.capitalize() for word in chosen]
    return SEPARATORS[options.separator].join(chosen)


def generate_passphrases(
    options: PassphraseOptions, words: Sequence[str], quantity: int = 1
) -> list[str]:
    """Return `quantity` independently generated passphrases (1 to 20)."""
    if not _is_strict_int(quantity) or not MIN_QUANTITY <= quantity <= MAX_QUANTITY:
        raise GeneratorError(
            f"Quantity must be a whole number from {MIN_QUANTITY} to {MAX_QUANTITY}."
        )
    return [generate_passphrase(options, words) for _ in range(quantity)]


def count_passphrases(options: PassphraseOptions, words: Sequence[str]) -> int:
    """Return the exact number of distinct passphrases for these options.

    Capitalizing and the separator are fixed choices, so they add nothing.
    """
    _check_passphrase(options, words)
    return len(words) ** options.words


def passphrase_entropy(options: PassphraseOptions, words: Sequence[str]) -> float:
    """Return the entropy, in bits, of one passphrase."""
    return math.log2(count_passphrases(options, words))


# Guesses per second for each attacker. Order-of-magnitude assumptions, not
# measurements. Change them in docs/THREAT_MODEL.md when the threat model does.
ATTACK_MODELS: tuple[tuple[str, float], ...] = (
    ("Online, rate-limited", 10.0),
    ("Offline, slow hash (bcrypt-class)", 1e4),
    ("Offline, fast hash (GPU rig, MD5/SHA-class)", 1e11),
)

SECONDS_PER_MINUTE = 60
SECONDS_PER_HOUR = 60 * SECONDS_PER_MINUTE
SECONDS_PER_DAY = 24 * SECONDS_PER_HOUR
SECONDS_PER_YEAR = 365.25 * SECONDS_PER_DAY


def expected_crack_seconds(count: int, guesses_per_second: float) -> float:
    """Return the expected time to find a password by exhaustive guessing.

    A guesser who tries candidates in random order finds the password after
    about half the space, so the expected number of guesses is count / 2.
    """
    if count < 1 or guesses_per_second <= 0:
        raise ValueError("count and guesses_per_second must be positive")
    return count / 2 / guesses_per_second


def format_duration(seconds: float) -> str:
    """Return a short, human-readable duration such as "about 3 days"."""
    if not math.isfinite(seconds):
        return "unknown"
    if seconds < 1:
        return "under 1 second"
    for size, name in (
        (SECONDS_PER_YEAR, "year"),
        (SECONDS_PER_DAY, "day"),
        (SECONDS_PER_HOUR, "hour"),
        (SECONDS_PER_MINUTE, "minute"),
    ):
        if seconds >= size:
            value = seconds / size
            if value >= 1e6:
                exponent = int(math.log10(value))
                mantissa = value / 10**exponent
                return f"about {mantissa:.1f} × 10^{exponent} {name}s"
            rounded = round(value)
            plural = "" if rounded == 1 else "s"
            return f"about {rounded:,} {name}{plural}"
    rounded = round(seconds)
    return f"about {rounded} second{'' if rounded == 1 else 's'}"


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
