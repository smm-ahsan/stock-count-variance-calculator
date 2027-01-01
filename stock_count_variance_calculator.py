#!/usr/bin/env python3
"""Stock count variance calculator for restaurants, cafes, and small shops.

Compare expected stock against a physical stock-take count, value the
difference at unit cost, measure shrinkage, and flag items whose variance
is larger than a threshold percentage.

Input comes from a CSV file with item,expected,counted,unit_cost columns
and/or repeatable --item options. Money is handled with Decimal so totals
round the way an invoice does, never with binary float drift.
"""

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENT = Decimal("0.01")


def money(value):
    """Round a Decimal to cents using half-up rounding."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def parse_decimal(text, field, context):
    """Parse a non-negative Decimal, raising ValueError with context."""
    try:
        value = Decimal(str(text).strip())
    except (InvalidOperation, ValueError, AttributeError):
        raise ValueError(f"{context}: {field} must be a number, got {text!r}")
    if not value.is_finite():
        raise ValueError(f"{context}: {field} must be a finite number, got {text!r}")
    if value < 0:
        raise ValueError(f"{context}: {field} must not be negative, got {text!r}")
    return value


@dataclass
class StockItem:
    name: str
    expected: Decimal
    counted: Decimal
    unit_cost: Decimal

    @property
    def variance_units(self):
        return self.counted - self.expected

    @property
    def variance_value(self):
        return money(self.variance_units * self.unit_cost)

    @property
    def expected_value(self):
        return money(self.expected * self.unit_cost)

    @property
    def counted_value(self):
        return money(self.counted * self.unit_cost)

    @property
    def variance_percent(self):
        """Variance as a percent of expected. None when expected is zero
        and something was counted (an overage with no baseline)."""
        if self.expected == 0:
            return Decimal("0") if self.counted == 0 else None
        return (self.variance_units / self.expected * Decimal("100"))

    @property
    def shrinkage_percent(self):
        """Shortage as a positive percent of expected stock."""
        if self.expected == 0:
            return Decimal("0")
        shortage = self.expected - self.counted
        return shortage / self.expected * Decimal("100")


def make_item(name, expected, counted, unit_cost, context):
    name = str(name).strip()
    if not name:
        raise ValueError(f"{context}: item name must not be empty")
    return StockItem(
        name=name,
        expected=parse_decimal(expected, "expected", context),
        counted=parse_decimal(counted, "counted", context),
        unit_cost=parse_decimal(unit_cost, "unit_cost", context),
    )


def parse_item_option(text):
    """Parse one --item "Name,expected,counted,unit_cost" value.

    The name may itself contain commas; the last three comma-separated
    fields are always the numbers.
    """
    parts = [p.strip() for p in str(text).split(",")]
    if len(parts) < 4:
        raise ValueError(
            '--item must look like "Name,expected,counted,unit_cost", '
            f"got {text!r}"
        )
    name = ", ".join(parts[:-3])
    return make_item(name, parts[-3], parts[-2], parts[-1], f"--item {text!r}")


def load_csv(path):
    """Load stock items from a CSV file with a header row."""
    items = []
    try:
        handle = open(path, newline="", encoding="utf-8-sig")
    except OSError as exc:
        raise ValueError(f"cannot open CSV file {path!r}: {exc.strerror or exc}")
    with handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"{path}: CSV file is empty, header row missing")
        headers = {h.strip().lower(): h for h in reader.fieldnames if h}
        required = ["item", "expected", "counted", "unit_cost"]
        missing = [c for c in required if c not in headers]
        if missing:
            raise ValueError(
                f"{path}: missing column(s): {', '.join(missing)} "
                "(need item,expected,counted,unit_cost)"
            )
        for line_no, row in enumerate(reader, start=2):
            values = [row.get(headers[c]) for c in required]
            if all(v is None or str(v).strip() == "" for v in values):
                continue  # skip blank lines
            items.append(
                make_item(values[0] or "", values[1], values[2], values[3],
                          f"{path} line {line_no}")
            )
    return items


def is_flagged(item, threshold_percent):
    """True when the item variance exceeds the threshold percentage."""
    percent = item.variance_percent
    if percent is None:
        return True  # counted stock with zero expected is always notable
    return abs(percent) > threshold_percent


def analyse(items, threshold_percent):
    """Compute per-item rows, totals, flagged items, and worst losses."""
    if not items:
        raise ValueError("no stock items supplied: use --csv and/or --item")
    if threshold_percent < 0:
        raise ValueError("--threshold-percent must not be negative")

    rows = []
    for item in items:
        rows.append({
            "item": item.name,
            "expected": item.expected,
            "counted": item.counted,
            "unit_cost": money(item.unit_cost),
            "variance_units": item.variance_units,
            "variance_value": item.variance_value,
            "variance_percent": item.variance_percent,
            "shrinkage_percent": item.shrinkage_percent,
            "flagged": is_flagged(item, threshold_percent),
        })

    total_expected_value = sum((r["expected_value"] if "expected_value" in r
                                else money(r["expected"] * r["unit_cost"])
                                for r in rows), Decimal("0"))
    total_counted_value = sum((money(r["counted"] * r["unit_cost"])
                               for r in rows), Decimal("0"))
    total_variance_value = money(total_counted_value - total_expected_value)
    if total_expected_value > 0:
        overall_shrinkage = ((total_expected_value - total_counted_value)
                             / total_expected_value * Decimal("100"))
    else:
        overall_shrinkage = Decimal("0")

    # Worst = biggest value loss first; ties broken by name for stability.
    worst = sorted(rows, key=lambda r: (r["variance_value"], r["item"].lower()))
    flagged = [r for r in rows if r["flagged"]]

    return {
        "rows": rows,
        "flagged": flagged,
        "worst": worst,
        "totals": {
            "item_count": len(rows),
            "expected_value": money(total_expected_value),
            "counted_value": money(total_counted_value),
            "variance_value": total_variance_value,
            "shrinkage_percent": overall_shrinkage,
            "flagged_count": len(flagged),
        },
    }


def fmt_units(value):
    """Format a Decimal quantity without trailing zeros: 12, -3, 2.5."""
    text = format(value.normalize(), "f") if value != 0 else "0"
    return text


def fmt_money(value, currency):
    sign = "-" if value < 0 else ""
    return f"{sign}{currency}{abs(value):,.2f}"


def fmt_percent(value):
    if value is None:
        return "n/a"
    return f"{value.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP):+}%"


def render_text(result, threshold_percent, currency, top):
    totals = result["totals"]
    lines = []
    lines.append("Stock Count Variance Report")
    lines.append("=" * 27)
    lines.append("")
    header = (f"{'Item':<28} {'Expected':>9} {'Counted':>9} "
              f"{'Var units':>10} {'Var value':>12} {'Var %':>8}  Flag")
    lines.append(header)
    lines.append("-" * len(header))
    for row in result["rows"]:
        lines.append(
            f"{row['item'][:28]:<28} {fmt_units(row['expected']):>9} "
            f"{fmt_units(row['counted']):>9} "
            f"{fmt_units(row['variance_units']):>10} "
            f"{fmt_money(row['variance_value'], currency):>12} "
            f"{fmt_percent(row['variance_percent']):>8}  "
            f"{'CHECK' if row['flagged'] else ''}".rstrip()
        )
    lines.append("")
    lines.append("Totals")
    lines.append(f"  Items counted:        {totals['item_count']}")
    lines.append(f"  Expected stock value: {fmt_money(totals['expected_value'], currency)}")
    lines.append(f"  Counted stock value:  {fmt_money(totals['counted_value'], currency)}")
    lines.append(f"  Variance value:       {fmt_money(totals['variance_value'], currency)}")
    shrinkage = totals["shrinkage_percent"].quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP)
    lines.append(f"  Overall shrinkage:    {shrinkage}% of expected value")
    lines.append(
        f"  Flagged items:        {totals['flagged_count']} "
        f"(variance beyond {fmt_units(threshold_percent)}%)"
    )
    losses = [r for r in result["worst"] if r["variance_value"] < 0][:top]
    if losses:
        lines.append("")
        lines.append(f"Worst value losses (top {len(losses)})")
        for rank, row in enumerate(losses, start=1):
            lines.append(
                f"  {rank}. {row['item']}: "
                f"{fmt_money(row['variance_value'], currency)} "
                f"({fmt_units(row['variance_units'])} units, "
                f"{fmt_percent(row['variance_percent'])})"
            )
    else:
        lines.append("")
        lines.append("No value losses: every item counted at or above expected.")
    return "\n".join(lines)


def to_jsonable(result, threshold_percent, currency, top):
    def row_json(row):
        return {
            "item": row["item"],
            "expected": fmt_units(row["expected"]),
            "counted": fmt_units(row["counted"]),
            "unit_cost": str(row["unit_cost"]),
            "variance_units": fmt_units(row["variance_units"]),
            "variance_value": str(row["variance_value"]),
            "variance_percent": (None if row["variance_percent"] is None else
                                 str(row["variance_percent"].quantize(
                                     Decimal("0.01"), rounding=ROUND_HALF_UP))),
            "shrinkage_percent": str(row["shrinkage_percent"].quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP)),
            "flagged": row["flagged"],
        }

    totals = result["totals"]
    return {
        "currency": currency,
        "threshold_percent": fmt_units(threshold_percent),
        "items": [row_json(r) for r in result["rows"]],
        "flagged_items": [r["item"] for r in result["flagged"]],
        "worst_value_losses": [row_json(r) for r in result["worst"]
                               if r["variance_value"] < 0][:top],
        "totals": {
            "item_count": totals["item_count"],
            "expected_value": str(totals["expected_value"]),
            "counted_value": str(totals["counted_value"]),
            "variance_value": str(totals["variance_value"]),
            "shrinkage_percent": str(totals["shrinkage_percent"].quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP)),
            "flagged_count": totals["flagged_count"],
        },
    }


def build_parser():
    parser = argparse.ArgumentParser(
        prog="stock_count_variance_calculator.py",
        description=(
            "Stock count variance calculator: compare expected stock with a "
            "physical stock-take count, value the variance at unit cost, "
            "measure shrinkage, and flag items beyond a threshold percentage. "
            "Built for restaurants, cafes, and small shops."
        ),
        epilog=(
            "CSV format: a header row item,expected,counted,unit_cost then "
            "one row per item. Example: "
            "python3 stock_count_variance_calculator.py --csv examples/stock_take.csv"
        ),
    )
    parser.add_argument(
        "--csv", metavar="PATH",
        help="CSV file with item,expected,counted,unit_cost columns",
    )
    parser.add_argument(
        "--item", action="append", default=[], metavar='"Name,expected,counted,unit_cost"',
        help='one stock item, e.g. --item "Chicken breast kg,40,36.5,6.20" '
             "(repeatable, can be combined with --csv)",
    )
    parser.add_argument(
        "--threshold-percent", default="5", metavar="PCT",
        help="flag items whose variance percent is beyond this (default: 5)",
    )
    parser.add_argument(
        "--currency", default="€", metavar="SYMBOL",
        help="currency symbol shown before money values (default: €)",
    )
    parser.add_argument(
        "--top", type=int, default=5, metavar="N",
        help="how many worst value losses to list (default: 5)",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="print the report as JSON instead of text",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        threshold = parse_decimal(args.threshold_percent,
                                  "threshold-percent", "options")
        if args.top < 1:
            raise ValueError("--top must be at least 1")
        items = []
        if args.csv:
            items.extend(load_csv(args.csv))
        for text in args.item:
            items.append(parse_item_option(text))
        result = analyse(items, threshold)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(to_jsonable(result, threshold, args.currency, args.top),
                         indent=2, ensure_ascii=False))
    else:
        print(render_text(result, threshold, args.currency, args.top))
    return 0


if __name__ == "__main__":
    sys.exit(main())
