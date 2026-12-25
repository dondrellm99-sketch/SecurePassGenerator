"""Unit tests for generator.py and settings.py.

Run: python -m unittest discover -s tests -v
"""

from __future__ import annotations

import ast
import collections
import itertools
import json
import math
import os
import pathlib
import secrets
import string
import sys
import tempfile
import unittest
from unittest import mock

import generator
import settings
import wordlist
from generator import GeneratorError, Options, PassphraseOptions

# Written out here, not taken from generator.py, so the tests check the spec.
AMBIGUOUS = set("0Oo1lI|`'\"")
PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent


def random_options() -> Options:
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


def allowed_characters(options: Options) -> set[str]:
    """Work out, independently of generator.py, what a password may contain."""
    allowed: set[str] = set()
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


def imported_modules(path: pathlib.Path) -> set[str]:
    """Return the top-level names a Python file imports."""
    imported: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    return imported


class PoolConstructionTests(unittest.TestCase):
    def test_build_pool_has_no_duplicates_and_respects_disjoint_sets(self):
        options = Options(custom_symbols="!@#aA0!! ")
        sets = generator.build_sets(options)
        pool = generator.build_pool(options)
        self.assertEqual(len(sets), 4)
        self.assertEqual(sets[-1], "!@#")
        self.assertEqual(len(pool), len(set(pool)))
        self.assertEqual(pool, "".join(sets))

    def test_sanitize_custom_symbols_filters_control_whitespace_dupes_and_taken(self):
        cleaned = generator.sanitize_custom_symbols(
            "## \t\r\n\x00\x1f!a0|%!",
            taken=set("a0"),
            exclude_ambiguous=True,
        )
        self.assertEqual(cleaned, "#!%")

    def test_sanitize_custom_symbols_handles_non_string(self):
        self.assertEqual(generator.sanitize_custom_symbols(None), "")  # type: ignore[arg-type]

    def test_pool_stats_reports_available_and_active_counts(self):
        all_on = generator.pool_stats(Options())
        self.assertEqual(all_on.uppercase, 26)
        self.assertEqual(all_on.lowercase, 26)
        self.assertEqual(all_on.digits, 10)
        self.assertEqual(all_on.symbols, 32)
        self.assertEqual(all_on.total, 94)
        self.assertEqual(all_on.enabled_sets, 4)

        no_amb = generator.pool_stats(Options(exclude_ambiguous=True, symbols=False))
        self.assertEqual(no_amb.uppercase, 24)
        self.assertEqual(no_amb.lowercase, 24)
        self.assertEqual(no_amb.digits, 8)
        self.assertEqual(no_amb.symbols, 28)
        self.assertEqual(no_amb.total, 24 + 24 + 8)
        self.assertEqual(no_amb.enabled_sets, 3)

    def test_classify_character(self):
        self.assertEqual(generator.classify_character("A"), "upper")
        self.assertEqual(generator.classify_character("z"), "lower")
        self.assertEqual(generator.classify_character("7"), "digit")
        self.assertEqual(generator.classify_character("!"), "symbol")
        self.assertEqual(generator.classify_character(""), "symbol")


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

    def test_no_repeats_with_ambiguous_excluded_full_pool(self):
        options = Options(length=84, exclude_ambiguous=True, allow_repeats=False)
        password = generator.generate_password(options)
        self.assertEqual(len(password), 84)
        self.assertEqual(len(set(password)), 84)
        self.assertFalse(set(password) & AMBIGUOUS)

    def test_quantity(self):
        for quantity in (1, 20):
            batch = generator.generate_passwords(Options(), quantity)
            self.assertEqual(len(batch), quantity)
            self.assertTrue(all(len(pw) == 16 for pw in batch))

    def test_require_each_false_allows_omitting_sets(self):
        options = Options(length=4, require_each=False)
        omitted_some_class = False
        for _ in range(300):
            pw = generator.generate_password(options)
            has_all = (
                bool(set(pw) & set(string.ascii_uppercase))
                and bool(set(pw) & set(string.ascii_lowercase))
                and bool(set(pw) & set(string.digits))
                and bool(set(pw) & set(string.punctuation))
            )
            if not has_all:
                omitted_some_class = True
                break
        self.assertTrue(omitted_some_class)

    def test_single_custom_symbol_with_require_each_and_no_repeats(self):
        options = Options(
            length=12,
            custom_symbols="@",
            require_each=True,
            allow_repeats=False,
        )
        for _ in range(200):
            pw = generator.generate_password(options)
            self.assertEqual(len(pw), 12)
            self.assertEqual(len(set(pw)), 12)
            self.assertEqual(pw.count("@"), 1)
            self.assertTrue(set(pw) & set(string.ascii_uppercase))
            self.assertTrue(set(pw) & set(string.ascii_lowercase))
            self.assertTrue(set(pw) & set(string.digits))

    def test_empty_custom_symbols_allowed_when_symbols_disabled(self):
        options = Options(length=16, symbols=False, custom_symbols="")
        self.assertIsNone(generator.find_problem(options))
        pw = generator.generate_password(options)
        self.assertEqual(len(pw), 16)
        self.assertFalse(set(pw) & set(string.punctuation))

    def test_batch_enforces_advanced_policies_per_password(self):
        options = Options(
            length=8,
            uppercase=False,
            lowercase=False,
            digits=True,
            symbols=True,
            custom_symbols="!?",
            exclude_ambiguous=True,
            require_each=True,
            allow_repeats=False,
        )
        batch = generator.generate_passwords(options, 10)
        self.assertEqual(len(batch), 10)
        for pw in batch:
            self.assertEqual(len(pw), 8)
            self.assertEqual(len(set(pw)), 8)
            self.assertFalse(set(pw) & AMBIGUOUS)
            self.assertTrue(set(pw) & set("23456789"))
            self.assertTrue(set(pw) & set("!?"))


class ImpossibleSettingsTests(unittest.TestCase):
    def assert_impossible(self, options: Options, message: str):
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
        self.assert_impossible(
            Options(custom_symbols=" \t\n\x00"),
            "no usable characters",
        )
        self.assert_impossible(
            Options(custom_symbols="AbC123"),
            "no usable characters",
        )

    def test_length_shorter_than_number_of_sets(self):
        self.assert_impossible(Options(length=3), "one character from each")
        self.assert_impossible(Options(length=0), "one character from each")

    def test_length_longer_than_pool_without_repeats(self):
        self.assert_impossible(
            Options(length=95, allow_repeats=False), "more than the 94 different"
        )
        self.assert_impossible(
            Options(length=85, exclude_ambiguous=True, allow_repeats=False),
            "more than the 84 different",
        )
        self.assert_impossible(
            Options(
                length=9,
                uppercase=False,
                lowercase=False,
                digits=True,
                symbols=False,
                exclude_ambiguous=True,
                allow_repeats=False,
            ),
            "more than the 8 different",
        )
        self.assert_impossible(
            Options(
                length=4,
                uppercase=False,
                lowercase=False,
                digits=False,
                symbols=True,
                custom_symbols="!@#",
                allow_repeats=False,
            ),
            "more than the 3 different",
        )

    def test_length_out_of_range(self):
        for length in (-5, 3, 129):
            self.assert_impossible(
                Options(length=length, require_each=False), "from 4 to 128"
            )
        self.assert_impossible(Options(length=-1, require_each=True), "from 4 to 128")

    def test_non_integer_length_rejected(self):
        for bad_length in (16.5, True, False, "16", None):
            self.assert_impossible(
                Options(length=bad_length),  # type: ignore[arg-type]
                "whole number from 4 to 128",
            )

    def test_quantity_out_of_range_and_non_integer(self):
        for bad_quantity in (-1, 0, 21, 2.5, True, False, "3", None):
            with self.assertRaisesRegex(GeneratorError, "from 1 to 20"):
                generator.generate_passwords(Options(), bad_quantity)  # type: ignore[arg-type]


class EntropyTests(unittest.TestCase):
    def test_with_repeats(self):
        # 16 lowercase letters: 16 * log2(26) = 16 * 4.700439718 = 75.207035
        lowercase = Options(uppercase=False, digits=False, symbols=False)
        self.assertAlmostEqual(
            generator.estimate_entropy(lowercase), 75.207035, places=5
        )
        # 8 characters from all 94 with every class required. The naive formula
        # 8 * log2(94) = 52.436711 counts passwords that omit a class, which the
        # generator never produces. The exact count is 51.318288 bits.
        sizes = [26, 26, 10, 32]
        exact = sum(
            (-1) ** len(subset) * (94 - sum(subset)) ** 8
            for mask in range(16)
            for subset in [[s for bit, s in enumerate(sizes) if mask >> bit & 1]]
        )
        self.assertAlmostEqual(
            generator.estimate_entropy(Options(length=8)), math.log2(exact), places=9
        )
        self.assertAlmostEqual(
            generator.estimate_entropy(Options(length=8)), 51.318288, places=5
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

    def test_no_repeats_is_strictly_lower_than_with_repeats(self):
        with_rep = generator.estimate_entropy(Options(length=16, allow_repeats=True))
        no_rep = generator.estimate_entropy(Options(length=16, allow_repeats=False))
        self.assertLess(no_rep, with_rep)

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

    def test_strength_ratio_clamping_and_edge_values(self):
        self.assertEqual(generator.strength_ratio(-5), 0.0)
        self.assertEqual(generator.strength_ratio(0), 0.0)
        self.assertAlmostEqual(generator.strength_ratio(64.0), 0.5)
        self.assertEqual(generator.strength_ratio(128.0), 1.0)
        self.assertEqual(generator.strength_ratio(500.0), 1.0)
        self.assertEqual(generator.strength_ratio(float("nan")), 0.0)
        self.assertEqual(generator.strength_ratio(float("inf")), 0.0)
        self.assertEqual(generator.strength_ratio(True), 0.0)  # type: ignore[arg-type]


class ArchitectureInvariantTests(unittest.TestCase):
    def test_generator_has_no_gui_or_disk_imports(self):
        source = (PROJECT_ROOT / "generator.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        forbidden = {"tkinter", "_tkinter", "ttk", "pathlib", "os", "json", "ctypes"}
        self.assertFalse(imported & forbidden, f"Forbidden imports in generator.py: {imported & forbidden}")

    def test_no_module_uses_random_or_the_network(self):
        banned = {"random", "socket", "ssl", "urllib", "http", "ftplib", "smtplib"}
        for path in PROJECT_ROOT.glob("*.py"):
            self.assertFalse(imported_modules(path) & banned, path.name)

    def test_wordlist_module_does_no_gui_work(self):
        self.assertFalse(
            imported_modules(PROJECT_ROOT / "wordlist.py") & {"tkinter", "app"}
        )


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.file = pathlib.Path(self._dir.name) / "settings.json"

    def test_missing_or_corrupt_files_fall_back_to_defaults(self):
        self.assertEqual(settings.load_settings(self.file), settings.DEFAULTS)
        for bad_content in ("", "{not json", "[]", "null", "42", '"just a string"'):
            self.file.write_text(bad_content, encoding="utf-8")
            self.assertEqual(settings.load_settings(self.file), settings.DEFAULTS, bad_content)

    def test_postels_law_clamps_out_of_range_and_coerces_partial_json(self):
        payload = {
            "length": 999,
            "quantity": -4,
            "clear_seconds": "450",
            "theme": "  SWISS ",
            "reduced_motion": "true",
            "digits": False,
        }
        self.file.write_text(json.dumps(payload), encoding="utf-8")
        loaded = settings.load_settings(self.file)
        self.assertEqual(loaded["length"], generator.MAX_LENGTH)
        self.assertEqual(loaded["quantity"], generator.MIN_QUANTITY)
        self.assertEqual(loaded["clear_seconds"], 300)
        self.assertEqual(loaded["theme"], "swiss")
        self.assertIs(loaded["reduced_motion"], True)
        self.assertIs(loaded["digits"], False)
        # Missing keys keep defaults
        self.assertIs(loaded["uppercase"], True)
        self.assertIs(loaded["require_each"], True)

    def test_postels_law_handles_wrong_types_and_theme_normalization(self):
        payload = {
            "length": True,
            "quantity": "not-a-number",
            "clear_seconds": float("nan"),
            "uppercase": 123,
            "custom_symbols": ["!"],
            "theme": "obsidian",
            "reduced_motion": "invalid",
        }
        loaded = settings.sanitize_settings(payload)
        self.assertEqual(loaded["length"], settings.DEFAULTS["length"])
        self.assertEqual(loaded["quantity"], settings.DEFAULTS["quantity"])
        self.assertEqual(loaded["clear_seconds"], settings.DEFAULTS["clear_seconds"])
        self.assertIs(loaded["uppercase"], settings.DEFAULTS["uppercase"])
        self.assertEqual(loaded["custom_symbols"], settings.DEFAULTS["custom_symbols"])
        self.assertEqual(loaded["theme"], "forest")
        self.assertIs(loaded["reduced_motion"], False)

        for fallback_theme in (
            "obsidian",
            "forest",
            "black_forest",
            "",
            None,
            "dark",
            "light",
            "neon",
            123,
        ):
            self.assertEqual(
                settings.sanitize_settings({"theme": fallback_theme})["theme"],
                "forest",
                fallback_theme,
            )
        self.assertEqual(settings.sanitize_settings({})["theme"], "forest")
        self.assertEqual(settings.sanitize_settings({"theme": "swiss"})["theme"], "swiss")
        self.assertEqual(settings.sanitize_settings({"theme": "  SWISS "})["theme"], "swiss")
        self.assertEqual(settings.sanitize_settings({"length": 1})["length"], generator.MIN_LENGTH)
        self.assertEqual(settings.sanitize_settings({"length": 24.6})["length"], 25)

    def test_save_settings_never_persists_passwords_or_unknown_keys(self):
        dirty = dict(settings.DEFAULTS)
        dirty.update(
            {
                "theme": "swiss",
                "reduced_motion": True,
                "length": 500,  # should be clamped on save too
                "password": "SuperSecretPassword123!",
                "passwords": ["a", "b"],
                "clipboard": "SuperSecretPassword123!",
                "history": ["old1", "old2"],
            }
        )
        settings.save_settings(dirty, self.file)
        saved_text = self.file.read_text(encoding="utf-8")
        self.assertNotIn("SuperSecretPassword123!", saved_text)
        saved_json = json.loads(saved_text)
        self.assertEqual(set(saved_json.keys()), set(settings.DEFAULTS.keys()))
        self.assertEqual(saved_json["length"], generator.MAX_LENGTH)
        self.assertEqual(saved_json["theme"], "swiss")
        self.assertIs(saved_json["reduced_motion"], True)

    def test_advanced_policy_settings_round_trip(self):
        values = dict(settings.DEFAULTS)
        values.update(
            {
                "custom_symbols": "@#$%",
                "require_each": False,
                "allow_repeats": False,
                "exclude_ambiguous": True,
                "quantity": 7,
                "clear_seconds": 45,
                "theme": "swiss",
                "reduced_motion": True,
            }
        )
        settings.save_settings(values, self.file)
        loaded = settings.load_settings(self.file)
        for key in (
            "custom_symbols",
            "require_each",
            "allow_repeats",
            "exclude_ambiguous",
            "quantity",
            "clear_seconds",
            "theme",
            "reduced_motion",
        ):
            self.assertEqual(loaded[key], values[key], key)

    def test_settings_path_cross_platform(self):
        with mock.patch.object(sys, "platform", "win32"):
            with mock.patch.dict(os.environ, {"APPDATA": "/fake/appdata"}, clear=False):
                self.assertEqual(
                    settings.settings_path(),
                    pathlib.Path("/fake/appdata") / "pwgen" / "settings.json",
                )
        with mock.patch.object(sys, "platform", "linux"):
            self.assertEqual(
                settings.settings_path(),
                pathlib.Path.home() / ".config" / "pwgen" / "settings.json",
            )


# Digits without 0 and 1 (the look-alikes), plus one symbol: 9 characters.
SAFE_DIGITS = "23456789"
SYMBOL = "!"


def brute_force_count(groups, length, allow_repeats, require_each):
    """Count valid passwords by listing every candidate. Written independently."""
    alphabet = "".join(groups)
    total = 0
    for candidate in itertools.product(alphabet, repeat=length):
        if not allow_repeats and len(set(candidate)) != length:
            continue
        if require_each and not all(
            any(char in group for char in candidate) for group in groups
        ):
            continue
        total += 1
    return total


class UniformityTests(unittest.TestCase):
    """Chi-square checks that every valid password is equally likely.

    The configuration has 9 usable characters (digits and one symbol), so the
    counts are small enough to test on. The threshold sits about five standard
    deviations above the chi-square mean, so a correct sampler virtually never
    fails it.
    """

    SAMPLES = 120_000

    def assert_uniform(self, options, groups, length, allow_repeats):
        valid = [
            "".join(candidate)
            for candidate in itertools.product("".join(groups), repeat=length)
            if (allow_repeats or len(set(candidate)) == length)
            and all(any(char in group for char in candidate) for group in groups)
        ]
        counts = collections.Counter(
            generator.generate_password(options) for _ in range(self.SAMPLES)
        )
        self.assertFalse(set(counts) - set(valid), "generated an invalid password")
        expected = self.SAMPLES / len(valid)
        chi_square = sum(
            (counts.get(candidate, 0) - expected) ** 2 / expected for candidate in valid
        )
        degrees = len(valid) - 1
        self.assertLess(chi_square, degrees + 5 * math.sqrt(2 * degrees))

    def test_required_sets_with_repeats_are_uniform(self):
        options = Options(
            length=4,
            uppercase=False,
            lowercase=False,
            digits=True,
            symbols=True,
            custom_symbols=SYMBOL,
            exclude_ambiguous=True,
        )
        self.assert_uniform(options, [SAFE_DIGITS, SYMBOL], 4, allow_repeats=True)

    def test_required_sets_without_repeats_are_uniform(self):
        options = Options(
            length=4,
            uppercase=False,
            lowercase=False,
            digits=True,
            symbols=True,
            custom_symbols=SYMBOL,
            exclude_ambiguous=True,
            allow_repeats=False,
        )
        self.assert_uniform(options, [SAFE_DIGITS, SYMBOL], 4, allow_repeats=False)


class ExactEntropyTests(unittest.TestCase):
    """Entropy must equal log2 of the number of distinct valid passwords."""

    def check(self, options, groups, length, allow_repeats, require_each):
        expected = math.log2(
            brute_force_count(groups, length, allow_repeats, require_each)
        )
        self.assertAlmostEqual(generator.estimate_entropy(options), expected, places=9)

    def test_required_sets_with_repeats(self):
        options = Options(
            length=4,
            uppercase=False,
            lowercase=False,
            digits=True,
            symbols=True,
            custom_symbols=SYMBOL,
            exclude_ambiguous=True,
        )
        self.check(options, [SAFE_DIGITS, SYMBOL], 4, True, True)

    def test_required_sets_without_repeats(self):
        options = Options(
            length=4,
            uppercase=False,
            lowercase=False,
            digits=True,
            symbols=True,
            custom_symbols=SYMBOL,
            exclude_ambiguous=True,
            allow_repeats=False,
        )
        self.check(options, [SAFE_DIGITS, SYMBOL], 4, False, True)

    def test_sets_not_required(self):
        options = Options(
            length=5,
            uppercase=False,
            lowercase=False,
            digits=True,
            symbols=True,
            custom_symbols="!?",
            require_each=False,
        )
        self.check(options, [string.digits, "!?"], 5, True, False)


class DefaultsTests(unittest.TestCase):
    def test_passwords_are_masked_by_default(self):
        self.assertFalse(settings.DEFAULTS["show_passwords"])


class CrackTimeTests(unittest.TestCase):
    def test_expected_guesses_is_half_the_space(self):
        self.assertEqual(generator.expected_crack_seconds(2**10, 1.0), 512.0)
        self.assertEqual(generator.expected_crack_seconds(2**20, 2**10), 512.0)

    def test_invalid_inputs_are_rejected(self):
        with self.assertRaises(ValueError):
            generator.expected_crack_seconds(0, 1.0)
        with self.assertRaises(ValueError):
            generator.expected_crack_seconds(10, 0)

    def test_attack_models_are_ordered_from_slowest_to_fastest(self):
        rates = [rate for _, rate in generator.ATTACK_MODELS]
        self.assertEqual(rates, sorted(rates))

    def test_format_duration_units(self):
        cases = {
            0.5: "under 1 second",
            1: "about 1 second",
            60: "about 1 minute",
            90: "about 2 minutes",
            5 * 3600: "about 5 hours",
            3 * 86400: "about 3 days",
            generator.SECONDS_PER_YEAR: "about 1 year",
            generator.SECONDS_PER_YEAR * 1234: "about 1,234 years",
            generator.SECONDS_PER_YEAR * 1e9: "about 1.0 × 10^9 years",
        }
        for seconds, text in cases.items():
            self.assertEqual(generator.format_duration(seconds), text, seconds)

    def test_format_duration_handles_non_finite_values(self):
        self.assertEqual(generator.format_duration(float("inf")), "unknown")
        self.assertEqual(generator.format_duration(float("nan")), "unknown")


class PinTests(unittest.TestCase):
    def test_only_4_6_and_8_are_accepted(self):
        for length in (4, 6, 8):
            self.assertEqual(generator.pin_options(length).length, length)
        for bad in (-4, 0, 3, 5, 7, 9, 10, 128, 4.0, True, "4", None):
            with self.assertRaisesRegex(GeneratorError, "4, 6 or 8"):
                generator.pin_options(bad)  # type: ignore[arg-type]

    def test_pins_are_digits_only_and_may_repeat(self):
        for length in (4, 6, 8):
            pins = [
                generator.generate_password(generator.pin_options(length))
                for _ in range(500)
            ]
            for pin in pins:
                self.assertEqual(len(pin), length)
                self.assertLessEqual(set(pin), set("0123456789"))
            self.assertEqual(set("".join(pins)), set("0123456789"))
            self.assertTrue(any(len(set(pin)) < length for pin in pins))

    def test_exact_count_and_entropy(self):
        for length, bits in ((4, 13.3), (6, 19.9), (8, 26.6)):
            options = generator.pin_options(length)
            self.assertEqual(generator.count_passwords(options), 10**length)
            self.assertEqual(round(generator.estimate_entropy(options), 1), bits)

    def test_online_crack_time(self):
        name, rate = generator.ATTACK_MODELS[0]
        self.assertEqual((name, rate), ("Online, rate-limited", 10.0))
        for length, text in ((4, "about 8 minutes"), (6, "about 14 hours"), (8, "about 58 days")):
            count = generator.count_passwords(generator.pin_options(length))
            seconds = generator.expected_crack_seconds(count, rate)
            self.assertEqual(generator.format_duration(seconds), text)


class WordlistTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.file = pathlib.Path(self._dir.name) / "words.txt"
        self.words = list(wordlist.load_words())

    def test_bundled_list_has_7776_unique_lowercase_ascii_words(self):
        self.assertEqual(len(self.words), 7776)
        self.assertEqual(len(set(self.words)), 7776)
        for word in self.words:
            self.assertTrue(word.isascii() and word == word.lower(), word)

    def test_no_word_starts_another(self):
        ordered = sorted(self.words)
        self.assertFalse(
            [(a, b) for a, b in zip(ordered, ordered[1:]) if b.startswith(a)]
        )

    def test_file_carries_the_license_notice(self):
        header = wordlist.WORDLIST_PATH.read_text(encoding="utf-8")[:600]
        self.assertIn("Electronic Frontier Foundation", header)
        self.assertIn("CC BY 4.0", header)
        self.assertIn("https://creativecommons.org/licenses/by/4.0/", header)

    def assert_rejected(self, words, message):
        self.file.write_text("\n".join(words), encoding="utf-8")
        with self.assertRaisesRegex(wordlist.WordlistError, message):
            wordlist.load_words(self.file)

    def test_bad_lists_raise_a_clear_error(self):
        words = self.words
        self.assert_rejected(words[:-1], "must have 7,776 words, but has 7,775")
        self.assert_rejected(words + ["zzzzz"], "but has 7,777")
        self.assert_rejected(words[:-1] + [words[0]], "same word twice")
        for bad in ("Zebra", "caf\u00e9", "two words", "x1"):
            self.assert_rejected(words[:-1] + [bad], "lowercase ASCII")
        self.assert_rejected(words[:-1] + [words[0] + "zz"], "start of another")
        with self.assertRaisesRegex(wordlist.WordlistError, "could not be read"):
            wordlist.load_words(self.file.with_name("missing.txt"))


class PassphraseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.words = wordlist.load_words()

    def test_word_count(self):
        known = set(self.words)
        for count in range(4, 11):
            options = PassphraseOptions(words=count, separator="space")
            for _ in range(50):
                chosen = generator.generate_passphrase(options, self.words).split(" ")
                self.assertEqual(len(chosen), count)
                self.assertLessEqual(set(chosen), known)

    def test_separators_and_capitalization(self):
        # A one-word list makes the output fully predictable.
        cases = {
            "space": "t-shirt t-shirt t-shirt t-shirt",
            "hyphen": "t-shirt-t-shirt-t-shirt-t-shirt",
            "period": "t-shirt.t-shirt.t-shirt.t-shirt",
            "none": "t-shirtt-shirtt-shirtt-shirt",
        }
        for name, expected in cases.items():
            options = PassphraseOptions(words=4, separator=name)
            self.assertEqual(generator.generate_passphrase(options, ["t-shirt"]), expected)
        capital = PassphraseOptions(words=4, separator="period", capitalize=True)
        self.assertEqual(
            generator.generate_passphrase(capital, ["t-shirt"]),
            "T-shirt.T-shirt.T-shirt.T-shirt",
        )

    def test_impossible_settings_raise(self):
        for bad in (3, 11, 0, 6.0, True, "6", None):
            with self.assertRaisesRegex(GeneratorError, "from 4 to 10"):
                generator.generate_passphrase(PassphraseOptions(words=bad), self.words)  # type: ignore[arg-type]
        with self.assertRaisesRegex(GeneratorError, "Separator"):
            generator.generate_passphrase(PassphraseOptions(separator=","), self.words)
        with self.assertRaisesRegex(GeneratorError, "empty"):
            generator.generate_passphrase(PassphraseOptions(), [])

    def test_quantity(self):
        batch = generator.generate_passphrases(PassphraseOptions(), self.words, 20)
        self.assertEqual(len(batch), 20)
        for bad in (0, 21, True):
            with self.assertRaisesRegex(GeneratorError, "from 1 to 20"):
                generator.generate_passphrases(PassphraseOptions(), self.words, bad)

    def test_exact_count_and_entropy(self):
        for count in range(4, 11):
            for separator, capitalize in (("hyphen", False), ("none", True)):
                options = PassphraseOptions(count, separator, capitalize)
                self.assertEqual(
                    generator.count_passphrases(options, self.words), 7776**count
                )
                self.assertAlmostEqual(
                    generator.passphrase_entropy(options, self.words),
                    math.log2(7776) * count,
                    places=9,
                )

    def test_word_draws_are_uniform(self):
        options = PassphraseOptions(words=10, separator="space")
        counts: collections.Counter = collections.Counter()
        for _ in range(100_000):  # 1,000,000 word draws
            counts.update(generator.generate_passphrase(options, self.words).split(" "))
        self.assertEqual(sum(counts.values()), 1_000_000)
        self.assertFalse(set(counts) - set(self.words))
        expected = 1_000_000 / len(self.words)
        chi_square = sum(
            (counts.get(word, 0) - expected) ** 2 / expected for word in self.words
        )
        degrees = len(self.words) - 1
        self.assertLess(chi_square, degrees + 5 * math.sqrt(2 * degrees))


class ModeSettingsTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.file = pathlib.Path(self._dir.name) / "settings.json"

    def test_defaults(self):
        expected = {
            "mode": "password",
            "pin_length": 6,
            "passphrase_words": 6,
            "passphrase_separator": "hyphen",
            "passphrase_capitalize": False,
            "show_passwords": False,
        }
        for key, value in expected.items():
            self.assertEqual(settings.DEFAULTS[key], value, key)

    def test_new_keys_round_trip(self):
        values = dict(
            settings.DEFAULTS,
            mode="passphrase",
            pin_length=8,
            passphrase_words=9,
            passphrase_separator="none",
            passphrase_capitalize=True,
        )
        settings.save_settings(values, self.file)
        self.assertEqual(settings.load_settings(self.file), values)

    def test_invalid_values_clamp_or_default(self):
        cases = [
            ("mode", "  PIN ", "pin"),
            ("mode", "words", "password"),
            ("mode", 2, "password"),
            ("pin_length", "8", 8),
            ("pin_length", 100, 8),
            ("pin_length", -1, 4),
            ("pin_length", 5, 6),
            ("pin_length", 7, 6),
            ("pin_length", "four", 6),
            ("passphrase_words", 1, 4),
            ("passphrase_words", 99, 10),
            ("passphrase_words", None, 6),
            ("passphrase_separator", "Period", "period"),
            ("passphrase_separator", ",", "hyphen"),
            ("passphrase_capitalize", "true", True),
            ("passphrase_capitalize", 1, False),
        ]
        for key, value, expected in cases:
            self.assertEqual(
                settings.sanitize_settings({key: value})[key], expected, (key, value)
            )

    def test_pins_and_passphrases_are_never_stored(self):
        dirty = dict(settings.DEFAULTS, pin="4821", passphrase="secret-words-here")
        settings.save_settings(dirty, self.file)
        text = self.file.read_text(encoding="utf-8")
        self.assertNotIn("4821", text)
        self.assertNotIn("secret-words-here", text)
        self.assertEqual(set(json.loads(text)), set(settings.DEFAULTS))


if __name__ == "__main__":
    unittest.main()
