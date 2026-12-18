import unittest
import tempfile
from pathlib import Path

import pandas as pd

from logic import (
    DEFAULT_ROWS, DEFAULT_COLUMNS, add_animal_record, calc_fair_rate,
    check_yield_drop, get_herd_summary, get_rate_details, load_data,
    recommend_feed_plan,
)


class DoodhDostLogicTests(unittest.TestCase):
    def setUp(self):
        self.df = pd.DataFrame(DEFAULT_ROWS, columns=DEFAULT_COLUMNS)

    def test_sample_data_has_21_rows_and_three_animals(self):
        self.assertEqual(len(load_data_from_frame(self.df)), 21)
        self.assertEqual(self.df["animal"].nunique(), 3)

    def test_rani_drop_detected_on_six_record_baseline(self):
        alerts = check_yield_drop(self.df)
        rani = next(item for item in alerts if item["animal"] == "Rani")
        self.assertGreaterEqual(rani["drop_percent"], 12)
        self.assertEqual(rani["baseline_days"], 6)

    def test_gori_and_heera_not_alerted(self):
        alerts = check_yield_drop(self.df)
        names = {item["animal"] for item in alerts}
        self.assertNotIn("Gori", names)
        self.assertNotIn("Heera", names)

    def test_exact_threshold_is_alerted(self):
        frame = pd.DataFrame([
            ["2026-12-01", "Test", "Cow", 10, 6, 8.5, 22],
            ["2026-12-02", "Test", "Cow", 10, 6, 8.5, 22],
            ["2026-12-03", "Test", "Cow", 10, 6, 8.5, 22],
            ["2026-12-04", "Test", "Cow", 8.8, 6, 8.5, 22],
        ], columns=DEFAULT_COLUMNS)
        self.assertEqual(len(check_yield_drop(frame, min_history=3)), 1)

    def test_empty_frame_returns_no_alerts_and_empty_summary(self):
        self.assertEqual(check_yield_drop(pd.DataFrame()), [])
        self.assertEqual(get_herd_summary(pd.DataFrame())["total_animals"], 0)

    def test_missing_required_column_raises(self):
        with self.assertRaises(ValueError):
            check_yield_drop(pd.DataFrame({"animal": ["Rani"], "litres": [10]}))

    def test_invalid_price_input_raises(self):
        with self.assertRaises(ValueError):
            calc_fair_rate(10, 100)

    def test_zero_litres_price_is_zero(self):
        self.assertEqual(calc_fair_rate(0, 6.5), 0.0)

    def test_rate_details_never_reports_negative_loss(self):
        result = get_rate_details(10, 6, 300)
        self.assertEqual(result["daily_loss_rs"], 0.0)
        self.assertTrue(result["buyer_offer_is_higher"])

    def test_feed_budget_shortfall_is_explicit(self):
        result = recommend_feed_plan(10, "Buffalo", 1)
        self.assertFalse(result["within_budget"])
        self.assertGreater(result["budget_shortfall_rs"], 0)

    def test_feed_morning_evening_sums_to_daily(self):
        result = recommend_feed_plan(10, "Buffalo", 2000)
        self.assertAlmostEqual(
            result["morning_green_fodder_kg"] + result["evening_green_fodder_kg"],
            result["green_fodder_kg"],
        )

    def test_add_record_updates_same_animal_and_date(self):
        with tempfile.TemporaryDirectory() as folder:
            csv_path = Path(folder) / "data.csv"
            self.df.to_csv(csv_path, index=False)
            updated = add_animal_record(
                "2026-12-14", "Rani", "Nili-Ravi Buffalo", 9.9, 6.2,
                csv_path=csv_path,
            )
            rani_day = updated[
                (updated["animal"] == "Rani") & (updated["date"] == "2026-12-14")
            ]
            self.assertEqual(len(rani_day), 1)
            self.assertAlmostEqual(float(rani_day.iloc[0]["litres"]), 9.9)


def load_data_from_frame(frame):
    # Exercise the same validation/normalization path without touching a file.
    from logic import _clean_dataframe
    return _clean_dataframe(frame)


if __name__ == "__main__":
    unittest.main(verbosity=2)
