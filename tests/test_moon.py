import datetime as dt
import shutil
import tempfile
import unittest
from pathlib import Path

from printcal import ROOT, Problem, moon


class Moon(unittest.TestCase):
    def test_time_zone_moves_a_phase_to_the_previous_date(self):
        # USNO: new moon 2027-07-04 03:02 UT, which is 23:02 on 3 July in New York (UTC-4).
        first, last = dt.date(2027, 7, 1), dt.date(2027, 7, 31)
        self.assertEqual(moon.phase_map(first, last, "UTC")[dt.date(2027, 7, 4)], "New Moon")
        local = moon.phase_map(first, last)
        self.assertEqual(local[dt.date(2027, 7, 3)], "New Moon")
        self.assertNotIn(dt.date(2027, 7, 4), local)

    def test_missing_year_and_unknown_zone_are_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copy(ROOT / "data" / "moon" / "2027.json", tmp)
            with self.assertRaises(Problem) as caught:
                moon.phase_map(dt.date(2027, 7, 1), dt.date(2028, 6, 30), folder=Path(tmp))
            self.assertIn("2028.json", str(caught.exception))
        with self.assertRaises(Problem):
            moon.zone("Mars/Olympus")


if __name__ == "__main__":
    unittest.main()
