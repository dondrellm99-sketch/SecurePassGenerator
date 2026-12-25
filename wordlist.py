"""Load and check the passphrase wordlist. No GUI work.

The list is the EFF large wordlist (CC BY 4.0). See the header of the file.
"""

from __future__ import annotations

import re
from pathlib import Path

import generator

# Next to this module, both from source and inside a PyInstaller build made with
# --add-data (see README.md).
WORDLIST_PATH = Path(__file__).resolve().parent / "wordlists" / "eff_large_wordlist.txt"
WORDLIST_SIZE = 7776

# Lowercase ASCII. A few EFF words are hyphenated, such as "t-shirt".
_WORD = re.compile(r"[a-z]+(-[a-z]+)*")


class WordlistError(generator.GeneratorError):
    """The wordlist is missing or is not the expected list."""


def check_words(words: list[str]) -> None:
    """Raise WordlistError unless these are 7,776 usable, unique words."""
    if len(words) != WORDLIST_SIZE:
        raise WordlistError(
            f"The wordlist must have {WORDLIST_SIZE:,} words, but has {len(words):,}."
        )
    if len(set(words)) != len(words):
        raise WordlistError("The wordlist contains the same word twice.")
    if not all(_WORD.fullmatch(word) for word in words):
        raise WordlistError("Every wordlist entry must be a lowercase ASCII word.")
    # If no word starts another, two different word sequences can never produce
    # the same passphrase, even without a separator. The entropy figure counts
    # word sequences, so it depends on this. Sorting puts a word directly before
    # the words it starts.
    ordered = sorted(words)
    if any(later.startswith(word) for word, later in zip(ordered, ordered[1:])):
        raise WordlistError("No wordlist word may be the start of another.")


def load_words(path: Path | str = WORDLIST_PATH) -> tuple[str, ...]:
    """Return the checked words. Raise WordlistError with a clear reason."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise WordlistError(f"The wordlist could not be read: {error}") from error
    # Lines starting with # are the license notice. Each other line is a
    # five-dice roll, a tab, and the word.
    words = [
        line.split("\t")[-1]
        for line in text.splitlines()
        if line and not line.startswith("#")
    ]
    check_words(words)
    return tuple(words)
