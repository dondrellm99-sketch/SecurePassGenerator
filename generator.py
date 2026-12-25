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

# Entropy below FAIR_BITS is weak; at STRONG_BITS or above it is strong.
FAIR_BITS = 60
STRONG_BITS = 90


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


def build_sets(options: Options) -> list[str]:
    """Return the characters of each enabled set, one string per set.

    No character appears in two strings or twice in one string. An enabled
    symbol set with no usable characters is returned as an empty string.
    """
    sets = []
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
        sets.append(
            "".join(
                char
                for char in dict.fromkeys(options.custom_symbols)
                if char.isprintable() and not char.isspace() and char not in taken
            )
        )
    if options.exclude_ambiguous:
        sets = [
            "".join(char for char in characters if char not in AMBIGUOUS_CHARACTERS)
            for characters in sets
        ]
    return sets


def build_pool(options: Options) -> str:
    """Return every character a password may contain, without duplicates."""
    return "".join(build_sets(options))


def find_problem(options: Options) -> str | None:
    """Return why the options cannot be used, or None if they are fine."""
    sets = build_sets(options)
    if not sets:
        return "Enable at least one character set."
    if options.symbols and not options.custom_symbols:
        return "Symbols are enabled, but the custom symbol set is empty."
    if "" in sets:
        return (
            "The custom symbol set has no usable characters. Spaces, excluded "
            "look-alikes and characters from other enabled sets are ignored."
        )
    # With a minimum length of 4 and four sets, only an out-of-range length can
    # fail this. It comes before the range check so the message explains why.
    if options.require_each and options.length < len(sets):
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

    def take(source):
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
    if not MIN_QUANTITY <= quantity <= MAX_QUANTITY:
        raise GeneratorError(
            f"Quantity must be a whole number from {MIN_QUANTITY} to {MAX_QUANTITY}."
        )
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
