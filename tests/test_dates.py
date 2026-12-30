import datetime as dt
import unittest

from printcal import dates

RULES = dates.load_holidays(["us"])


class Dates(unittest.TestCase):
    def test_2027_holidays_against_a_hand_checked_list(self):
        found = dates.holiday_map(RULES, [2027])
        want = {
            (1, 1): "New Year's Day", (1, 18): "MLK Day", (2, 15): "Presidents' Day", (3, 14): "DST begins",
            (3, 28): "Easter", (5, 9): "Mother's Day", (5, 31): "Memorial Day", (6, 18): "Juneteenth (observed)",
            (6, 20): "Father's Day", (7, 5): "Independence Day (observed)", (9, 6): "Labor Day",
            (10, 11): "Columbus Day", (11, 7): "DST ends", (11, 25): "Thanksgiving",
            (12, 24): "Christmas Day (observed)", (12, 31): "New Year's Day (observed)",
        }
        for (month, day), label in want.items():
            self.assertIn(label, found[dt.date(2027, month, day)], (month, day))

    def test_two_implementations_agree_for_every_day_1990_to_2100(self):
        found = dates.holiday_map(RULES, list(range(1990, 2101)))
        day = dt.date(1990, 1, 1)
        while day.year <= 2100:
            self.assertEqual(sorted(found.get(day, [])),
                             sorted(dates.expected_labels(RULES, [], day.year, day.month, day.day)), day)
            self.assertEqual(day.weekday(), dates.zeller(day.year, day.month, day.day), day)
            day += dt.timedelta(days=1)

    def test_start_month_wraps_into_next_year(self):
        self.assertEqual(dates.month_of(2027, 7, 0), (2027, 7))
        self.assertEqual(dates.month_of(2027, 7, 6), (2028, 1))

    def test_check_cells_catches_wrong_column_missing_day_and_label(self):
        cells = []
        for row, week in enumerate(dates.month_weeks(2027, 2, "sunday")):
            for col, day in enumerate(week):
                if day:
                    labels = dates.expected_labels(RULES, [], 2027, 2, day)
                    cells.append({"row": row, "col": col, "day": day, "labels": labels})
        self.assertEqual(dates.check_cells(cells, 2027, 2, "sunday", RULES, []), [])
        moved = [dict(c) for c in cells]
        moved[0]["col"] += 1
        self.assertTrue(dates.check_cells(moved, 2027, 2, "sunday", RULES, []))
        self.assertTrue(dates.check_cells(cells[:-1], 2027, 2, "sunday", RULES, []))
        unlabelled = [dict(c, labels=[]) for c in cells]
        self.assertTrue(dates.check_cells(unlabelled, 2027, 2, "sunday", RULES, []))


if __name__ == "__main__":
    unittest.main()
