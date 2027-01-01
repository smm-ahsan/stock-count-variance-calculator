# Stock Count Variance Calculator — Inventory Stock-Take Shrinkage Tool for Restaurants and Shops

A free, stdlib-only Python command line tool that turns a physical stock take into a clear inventory variance report. It compares expected stock against counted stock, values every difference at unit cost, measures shrinkage percentage, flags items beyond a variance threshold, and ranks the worst value losses first — so a restaurant, cafe, or small shop can see exactly where stock and money went missing.

## What it does

After a stock take, most businesses only know the count sheet numbers. This calculator answers the questions that matter:

- **Variance units** per item: counted minus expected (negative means missing stock).
- **Variance value** per item: variance units multiplied by unit cost, using `Decimal` money maths with half-up rounding, so totals match invoice-style rounding.
- **Variance and shrinkage percentage** per item, plus overall shrinkage as a percent of expected stock value.
- **Threshold flagging**: items whose variance percentage is beyond `--threshold-percent` (default 5%) are marked `CHECK` for recount, waste review, or theft and spoilage investigation.
- **Totals**: expected stock value, counted stock value, and total variance value.
- **Worst value losses**: items sorted by money lost, biggest loss first, so you fix the expensive leaks before the cheap ones.
- **JSON output** with `--json` for spreadsheets, dashboards, or scripts.

Input is a simple CSV file with `item,expected,counted,unit_cost` columns, repeatable `--item` options on the command line, or both combined. Quantities can be fractional (for example kilograms or litres), which suits kitchen and bar stock counts.

## Install

No dependencies. You only need Python 3.8 or newer.

```bash
git clone https://github.com/smm-ahsan/stock-count-variance-calculator.git
cd stock-count-variance-calculator
python3 stock_count_variance_calculator.py --help
```

## Usage

Run it on the included sample stock take:

```bash
python3 stock_count_variance_calculator.py --csv examples/stock_take.csv
```

Real output:

```text
Stock Count Variance Report
===========================

Item                          Expected   Counted  Var units    Var value    Var %  Flag
---------------------------------------------------------------------------------------
Chicken breast kg                   40      36.5       -3.5      -€21.70    -8.8%  CHECK
Minced beef kg                      25        24         -1       -€8.90    -4.0%
Cheddar slices                     120       118         -2       -€0.70    -1.7%
Burger buns                        200       176        -24      -€10.08   -12.0%  CHECK
Cooking oil litres                  30        30          0        €0.00    +0.0%
Coffee beans kg                     12        13          1       €14.50    +8.3%  CHECK
Soft drink cans                    240       228        -12       -€6.60    -5.0%
Frozen fries kg                     60        57         -3       -€4.80    -5.0%

Totals
  Items counted:        8
  Expected stock value: €1,054.00
  Counted stock value:  €1,015.72
  Variance value:       -€38.28
  Overall shrinkage:    3.63% of expected value
  Flagged items:        3 (variance beyond 5%)

Worst value losses (top 5)
  1. Chicken breast kg: -€21.70 (-3.5 units, -8.8%)
  2. Burger buns: -€10.08 (-24 units, -12.0%)
  3. Minced beef kg: -€8.90 (-1 units, -4.0%)
  4. Soft drink cans: -€6.60 (-12 units, -5.0%)
  5. Frozen fries kg: -€4.80 (-3 units, -5.0%)
```

Or pass items directly, with your own threshold and currency:

```bash
python3 stock_count_variance_calculator.py \
  --item "Chicken breast kg,40,36.5,6.20" \
  --item "Burger buns,200,176,0.42" \
  --threshold-percent 3 --currency "Rs "
```

### CSV format

```csv
item,expected,counted,unit_cost
Chicken breast kg,40,36.5,6.20
Burger buns,200,176,0.42
```

### Options

| Option | Meaning |
| --- | --- |
| `--csv PATH` | CSV file with `item,expected,counted,unit_cost` columns |
| `--item "Name,expected,counted,unit_cost"` | One stock item; repeatable, combinable with `--csv` |
| `--threshold-percent PCT` | Flag items with variance beyond this percent (default 5) |
| `--currency SYMBOL` | Currency symbol before money values (default €) |
| `--top N` | How many worst value losses to list (default 5) |
| `--json` | Print the report as JSON |

## Features

- Inventory variance, shrinkage percentage, and stock value totals in one report
- Decimal money handling — no float rounding surprises in your stock valuation
- Fractional quantities for weighed and poured stock (kg, litres)
- Threshold flagging in both directions: shortages and unexpected overages
- Counted stock with zero expected is always flagged for checking
- Clear validation errors for missing columns, negative numbers, and bad input
- Text report for people, JSON report for other tools
- Zero dependencies, single file, runs anywhere Python 3 runs

## Tests

```bash
python3 -m unittest -v
```

18 unit tests cover variance maths, shrinkage, threshold flagging, Decimal rounding, CSV loading, validation, and the CLI text and JSON output.

## License

MIT — see [LICENSE](LICENSE). Built by [SMM Ahsan](https://github.com/smm-ahsan), a Malta social media marketing agency making small free tools for restaurants, shops, and small businesses.
