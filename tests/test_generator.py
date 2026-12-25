"""Unit tests for generator.py. Run: python -m unittest discover -s tests -v"""

import math
import secrets
import string
import unittest

import generator
from generator import GeneratorError, Options

# Written out here, not taken from generator.py, so the tests check the spec.
AMBIGUOUS = set("0Oo1lI|`'\"")


def random_options():
    """Return a random set of options that is always possible to satisfy."""
    flags = {
        name: secrets.choice([True, False])
        for name in (
            "uppercase",
            "lowercase",
            "digits",
            "symbols",
            "exclude_ambiguous",
            "require_each",
            "allow_repeats",
        )
    }
    if not any(flags[n] for n in ("uppercase", "lowercase", "digits", "symbols")):
        flags[secrets.choice(["uppercase", "lowercase", "digits", "symbols"])] = True
    longest = 128
    if not flags["allow_repeats"]:
        longest = min(longest, len(generator.build_pool(Options(**flags))))
    return Options(length=4 + secrets.randbelow(longest - 3), **flags)


def allowed_characters(options):
    """Work out, independently of generator.py, what a password may contain."""
    allowed = set()
    if options.uppercase:
        allowed |= set(string.ascii_uppercase)
    if options.lowercase:
        allowed |= set(string.ascii_lowercase)
    if options.digits:
        allowed |= set(string.digits)
    if options.symbols:
        allowed |= set(string.punctuation)
    if options.exclude_ambiguous:
        allowed -= AMBIGUOUS
    return allowed


class GenerationTests(unittest.TestCase):
    def test_length_and_characters_for_random_settings(self):
        for _ in range(2000):
            options = random_options()
            password = generator.generate_password(options)
            self.assertEqual(len(password), options.length, options)
            self.assertLessEqual(set(password), allowed_characters(options), options)

    def test_length_limits(self):
        for length in (4, 128):
            self.assertEqual(
                len(generator.generate_password(Options(length=length))), length
            )

    def test_each_single_set_only_uses_its_own_characters(self):
        cases = {
            "uppercase": string.ascii_uppercase,
            "lowercase": string.ascii_lowercase,
            "digits": string.digits,
            "symbols": string.punctuation,
        }
        for name, characters in cases.items():
            flags = {other: other == name for other in cases}
            password = generator.generate_password(Options(length=128, **flags))
            self.assertLessEqual(set(password), set(characters), name)

    def test_custom_symbols_are_used_only_when_symbols_are_enabled(self):
        only = Options(
            uppercase=False, lowercase=False, digits=False, custom_symbols="#%"
        )
        self.assertLessEqual(set(generator.generate_password(only)), set("#%"))
        off = Options(length=128, symbols=False, custom_symbols="#%")
        self.assertFalse(set(generator.generate_password(off)) & set("#%"))

    def test_custom_symbols_are_cleaned(self):
        options = Options(custom_symbols="## \t\na7Z%")
        self.assertEqual(generator.build_sets(options)[-1], "#%")

    def test_required_sets_are_always_present(self):
        groups = [
            string.ascii_uppercase,
            string.ascii_lowercase,
            string.digits,
            string.punctuation,
        ]
        for allow_repeats in (True, False):
            options = Options(length=4, allow_repeats=allow_repeats)
            for _ in range(2000):
                password = generator.generate_password(options)
                for group in groups:
                    self.assertTrue(set(password) & set(group), allow_repeats)

    def test_required_characters_are_shuffled(self):
        first = [generator.generate_password(Options(length=4))[0] for _ in range(200)]
        self.assertFalse(all(char in string.ascii_uppercase for char in first))

    def test_ambiguous_characters_are_excluded(self):
        options = Options(length=128, exclude_ambiguous=True)
        self.assertFalse(set(generator.build_pool(options)) & AMBIGUOUS)
        for password in generator.generate_passwords(options, 20):
            self.assertFalse(set(password) & AMBIGUOUS)

    def test_no_repeated_characters(self):
        for require_each in (True, False):
            options = Options(length=60, allow_repeats=False, require_each=require_each)
            for _ in range(500):
                password = generator.generate_password(options)
                self.assertEqual(len(set(password)), len(password))

    def test_no_repeats_can_use_the_whole_pool(self):
        options = Options(length=94, allow_repeats=False)
        password = generator.generate_password(options)
        self.assertEqual(sorted(password), sorted(generator.build_pool(options)))

    def test_quantity(self):
        for quantity in (1, 20):
            self.assertEqual(
                len(generator.generate_passwords(Options(), quantity)), quantity
            )


class ImpossibleSettingsTests(unittest.TestCase):
    def assert_impossible(self, options, message):
        with self.assertRaisesRegex(GeneratorError, message):
            generator.generate_password(options)
        with self.assertRaisesRegex(GeneratorError, message):
            generator.estimate_entropy(options)

    def test_no_sets_enabled(self):
        self.assert_impossible(
            Options(uppercase=False, lowercase=False, digits=False, symbols=False),
            "at least one character set",
        )

    def test_empty_custom_symbols(self):
        self.assert_impossible(Options(custom_symbols=""), "symbol set is empty")

    def test_custom_symbols_with_nothing_usable(self):
        self.assert_impossible(
            Options(custom_symbols="| '", exclude_ambiguous=True),
            "no usable characters",
        )

    def test_length_shorter_than_number_of_sets(self):
        self.assert_impossible(Options(length=3), "one character from each")

    def test_length_longer_than_pool_without_repeats(self):
        self.assert_impossible(
            Options(length=95, allow_repeats=False), "more than the 94 different"
        )

    def test_length_out_of_range(self):
        for length in (3, 129):
            self.assert_impossible(
                Options(length=length, require_each=False), "from 4 to 128"
            )

    def test_quantity_out_of_range(self):
        for quantity in (0, 21):
            with self.assertRaisesRegex(GeneratorError, "from 1 to 20"):
                generator.generate_passwords(Options(), quantity)


class EntropyTests(unittest.TestCase):
    def test_with_repeats(self):
        # 16 lowercase letters: 16 * log2(26) = 16 * 4.700439718 = 75.207035
        lowercase = Options(uppercase=False, digits=False, symbols=False)
        self.assertAlmostEqual(
            generator.estimate_entropy(lowercase), 75.207035, places=5
        )
        # 8 characters from all 94: 8 * log2(94) = 8 * 6.554588852 = 52.436711
        self.assertAlmostEqual(
            generator.estimate_entropy(Options(length=8)), 52.436711, places=5
        )
        # 4 characters from a 4-symbol pool: 4 * 2 = 8 bits exactly
        symbols = Options(
            length=4,
            uppercase=False,
            lowercase=False,
            digits=False,
            custom_symbols="!@#$",
        )
        self.assertEqual(generator.estimate_entropy(symbols), 8.0)

    def test_without_repeats_counts_permutations(self):
        # 4 different digits: 10 * 9 * 8 * 7 = 5040, log2(5040) = 12.299208
        digits = Options(
            length=4,
            uppercase=False,
            lowercase=False,
            symbols=False,
            allow_repeats=False,
        )
        self.assertAlmostEqual(
            generator.estimate_entropy(digits), 12.299208, places=5
        )
        # All 8 non-ambiguous digits in some order: 8! = 40320
        everything = Options(
            length=8,
            uppercase=False,
            lowercase=False,
            symbols=False,
            exclude_ambiguous=True,
            allow_repeats=False,
        )
        self.assertAlmostEqual(
            generator.estimate_entropy(everything), math.log2(40320)
        )

    def test_labels(self):
        cases = {
            0: "weak",
            59.99: "weak",
            60: "fair",
            89.99: "fair",
            90: "strong",
            500: "strong",
        }
        for bits, label in cases.items():
            self.assertEqual(generator.strength_label(bits), label, bits)


if __name__ == "__main__":
    unittest.main()
