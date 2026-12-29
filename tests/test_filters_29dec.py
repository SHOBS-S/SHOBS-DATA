"""29 Dec 2026: the quality check knows a filter by its system's name too (John's is "Bessell V" in NINA)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import qc  # noqa: E402


class TestFilterNames(unittest.TestCase):
    def test_system_names(self):
        for band, k in (("U", 0.50), ("B", 0.30), ("V", 0.20), ("R", 0.13), ("Rc", 0.13), ("I", 0.08), ("Ic", 0.08)):
            for name in ("Bessell {}", "Bessel {}", "Johnson {}", "Cousins-{}", "{} (Bessell)",
                         "Johnson-Cousins {}", "Johnson/Cousins {}", "Kron-Cousins {}", "{}"):
                self.assertEqual(qc._extinction((name.format(band),)), k, name.format(band))

    def test_the_others_as_before(self):
        for name, k in (("Red", 0.13), ("Green", 0.20), ("Blue", 0.30), ("r'", 0.10), ("rp", 0.10), ("Sloan g", 0.18),
                        ("SDSS i'", 0.06), ("Clear", 0.20), ("L", 0.20), ("TG", 0.20), ("Bessell", 0.20), ("", 0.20)):
            self.assertEqual(qc._extinction((name,)), k, name)
        self.assertEqual(qc._extinction(None), qc.EXTINCTION)


if __name__ == "__main__":
    unittest.main()
