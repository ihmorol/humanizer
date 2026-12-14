import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from align_versions import flags  # noqa: E402
from textparts import sentences  # noqa: E402

TEXT = "Revenue was $5M in 2025. Costs rose to $2M. Margins held."


class PlainMode(unittest.TestCase):
    def setUp(self):
        self.old = os.environ.get("STEALTH_PLAIN")
        os.environ["STEALTH_PLAIN"] = "1"

    def tearDown(self):
        if self.old is None:
            os.environ.pop("STEALTH_PLAIN", None)
        else:
            os.environ["STEALTH_PLAIN"] = self.old

    def test_dollar_amounts_do_not_hide_sentence_ends(self):
        self.assertEqual([s for s, _ in sentences(TEXT)],
                         ["Revenue was $5M in 2025.", "Costs rose to $2M.", "Margins held."])

    def test_latex_mode_still_treats_dollars_as_math(self):
        os.environ.pop("STEALTH_PLAIN")
        self.assertEqual(len(sentences(TEXT)), 2)

    def test_semicolon_between_amounts_is_flagged(self):
        f = flags("Revenue was $5M and costs were $2M.", "Revenue was $5M; costs were $2M.",
                  False, set(), set())
        self.assertIn("SEMI", f)


if __name__ == "__main__":
    unittest.main()
