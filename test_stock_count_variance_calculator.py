"""Unit tests for stock_count_variance_calculator."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal

from stock_count_variance_calculator import (
    analyse,
    is_flagged,
    load_csv,
    main,
    make_item,
    parse_item_option,
)


def item(name="Buns", expected="200", counted="176", cost="0.42"):
    return make_item(name, expected, counted, cost, "test")


class TestItemMath(unittest.TestCase):
    def test_variance_units_and_value(self):
        row = item()
        self.assertEqual(row.variance_units, Decimal("-24"))
        self.assertEqual(row.variance_value, Decimal("-10.08"))

    def test_variance_and_shrinkage_percent(self):
        row = item()
        self.assertEqual(row.variance_percent, Decimal("-12"))
        self.assertEqual(row.shrinkage_percent, Decimal("12"))

    def test_overage_is_positive_and_negative_shrinkage(self):
        row = item("Coffee kg", "12", "13", "14.50")
        self.assertEqual(row.variance_value, Decimal("14.50"))
        self.assertLess(row.shrinkage_percent, 0)

    def test_decimal_money_rounding_half_up(self):
        # 3 units x 0.335 = 1.005 -> 1.01 with half-up, not float drift.
        row = item("Sauce", "10", "13", "0.335")
        self.assertEqual(row.variance_value, Decimal("1.01"))

    def test_zero_expected_with_count_has_no_percent_but_flags(self):
        row = item("New line", "0", "5", "2.00")
        self.assertIsNone(row.variance_percent)
        self.assertTrue(is_flagged(row, Decimal("5")))

    def test_zero_expected_zero_counted_not_flagged(self):
        row = item("Empty", "0", "0", "2.00")
        self.assertEqual(row.variance_percent, Decimal("0"))
        self.assertFalse(is_flagged(row, Decimal("5")))


class TestFlaggingAndTotals(unittest.TestCase):
    def test_threshold_flagging_both_directions(self):
        self.assertTrue(is_flagged(item(), Decimal("5")))          # -12%
        self.assertFalse(is_flagged(item(), Decimal("15")))        # within 15
        over = item("Coffee kg", "12", "13", "14.50")              # +8.33%
        self.assertTrue(is_flagged(over, Decimal("5")))

    def test_totals_and_overall_shrinkage(self):
        result = analyse([item(), item("Oil", "30", "30", "1.85")],
                         Decimal("5"))
        totals = result["totals"]
        self.assertEqual(totals["item_count"], 2)
        self.assertEqual(totals["expected_value"], Decimal("139.50"))
        self.assertEqual(totals["counted_value"], Decimal("129.42"))
        self.assertEqual(totals["variance_value"], Decimal("-10.08"))
        self.assertEqual(totals["flagged_count"], 1)
        self.assertGreater(totals["shrinkage_percent"], Decimal("7"))

    def test_worst_sorted_by_value_loss(self):
        result = analyse([
            item("Small loss", "10", "9", "1.00"),
            item("Big loss", "10", "5", "10.00"),
            item("Gain", "10", "12", "3.00"),
        ], Decimal("5"))
        names = [r["item"] for r in result["worst"]]
        self.assertEqual(names, ["Big loss", "Small loss", "Gain"])


class TestParsingAndValidation(unittest.TestCase):
    def test_parse_item_option_with_comma_in_name(self):
        row = parse_item_option("Sauce, hot,10,8,1.50")
        self.assertEqual(row.name, "Sauce, hot")
        self.assertEqual(row.variance_units, Decimal("-2"))

    def test_parse_item_option_rejects_short_value(self):
        with self.assertRaises(ValueError):
            parse_item_option("Buns,200,176")

    def test_negative_values_rejected(self):
        with self.assertRaises(ValueError):
            item("Buns", "-1", "5", "0.42")
        with self.assertRaises(ValueError):
            item("Buns", "10", "5", "-0.42")

    def test_non_numeric_and_empty_name_rejected(self):
        with self.assertRaises(ValueError):
            item("Buns", "many", "5", "0.42")
        with self.assertRaises(ValueError):
            item("  ", "10", "5", "0.42")

    def test_load_csv_and_missing_column(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = os.path.join(tmp, "good.csv")
            with open(good, "w", encoding="utf-8") as fh:
                fh.write("item,expected,counted,unit_cost\n")
                fh.write("Buns,200,176,0.42\n\nOil,30,30,1.85\n")
            rows = load_csv(good)
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0].name, "Buns")

            bad = os.path.join(tmp, "bad.csv")
            with open(bad, "w", encoding="utf-8") as fh:
                fh.write("item,expected,counted\nBuns,200,176\n")
            with self.assertRaises(ValueError):
                load_csv(bad)

    def test_empty_analysis_rejected(self):
        with self.assertRaises(ValueError):
            analyse([], Decimal("5"))


class TestMain(unittest.TestCase):
    def test_main_text_output(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(["--item", "Burger buns,200,176,0.42"])
        self.assertEqual(code, 0)
        text = out.getvalue()
        self.assertIn("Stock Count Variance Report", text)
        self.assertIn("CHECK", text)
        self.assertIn("Worst value losses", text)

    def test_main_json_output(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(["--item", "Burger buns,200,176,0.42", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data["totals"]["variance_value"], "-10.08")
        self.assertEqual(data["flagged_items"], ["Burger buns"])

    def test_main_no_input_returns_error_code(self):
        err = io.StringIO()
        with redirect_stderr(err):
            code = main([])
        self.assertEqual(code, 2)
        self.assertIn("Error:", err.getvalue())


if __name__ == "__main__":
    unittest.main()
