import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mod"))

from phase0_wire import normalize_prompt


class DialogueInputTests(unittest.TestCase):
    def test_preserves_unicode_and_trims_outer_whitespace(self):
        self.assertEqual(normalize_prompt("  Привет, как дела?  "), "Привет, как дела?")

    def test_rejects_blank_and_oversized_lines(self):
        for value in ("", " \t", "я" * 241):
            with self.subTest(value=value), self.assertRaises(ValueError):
                normalize_prompt(value)
        self.assertEqual(normalize_prompt("я" * 240), "я" * 240)
