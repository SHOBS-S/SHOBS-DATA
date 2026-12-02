"""0.2.0 nit (John 1 Dec 2026): the scan's status line says what it found by kind, not 'N rows'."""
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ingest  # noqa: E402


def g(kind):
    return types.SimpleNamespace(kind=kind)


class TestFoundWords(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(ingest.found_words([g("target"), g("target")]), "2 targets")
        self.assertEqual(ingest.found_words([g("target"), g("target"), g("darks"), g("bias")]),
                         "2 targets, 1 dark set and 1 bias set")
        self.assertEqual(ingest.found_words([g("target"), g("flats")]), "1 target and 1 flat set with no lights")
        self.assertEqual(ingest.found_words([g("precal"), g("precal")]), "2 sets of pre-calibrated frames")
        self.assertEqual(ingest.found_words([]), "nothing")


if __name__ == "__main__":
    unittest.main()
