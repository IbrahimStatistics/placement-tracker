"""Unit tests for parse_compensation across all workbook formats and edge cases."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.services.compensation import parse_compensation


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # Single annual LPA values observed in workbook
        ("4.25 LPA", (Decimal("4.25"), Decimal("4.25"), "annual")),
        ("7 LPA", (Decimal("7.00"), Decimal("7.00"), "annual")),
        ("3.6 LPA", (Decimal("3.60"), Decimal("3.60"), "annual")),
        ("6.35 LPA", (Decimal("6.35"), Decimal("6.35"), "annual")),
        ("8.45 LPA", (Decimal("8.45"), Decimal("8.45"), "annual")),
        ("27 LPA", (Decimal("27.00"), Decimal("27.00"), "annual")),
        ("5.1 LPA", (Decimal("5.10"), Decimal("5.10"), "annual")),
        # Annual LPA ranges observed in workbook
        ("4.25 - 5.75 LPA", (Decimal("4.25"), Decimal("5.75"), "annual")),
        ("3.0 - 3.6 LPA", (Decimal("3.00"), Decimal("3.60"), "annual")),
        ("7.09 - 7.30 LPA", (Decimal("7.09"), Decimal("7.30"), "annual")),
        ("9.09 - 9.30 LPA", (Decimal("9.09"), Decimal("9.30"), "annual")),
        ("3.6 - 9.5 LPA", (Decimal("3.60"), Decimal("9.50"), "annual")),
        ("4 - 6 LPA", (Decimal("4.00"), Decimal("6.00"), "annual")),
        ("9 - 12 LPA", (Decimal("9.00"), Decimal("12.00"), "annual")),
        # Single monthly stipends observed in workbook (annualized x12 / 100,000)
        ("25K / month", (Decimal("3.00"), Decimal("3.00"), "monthly")),
        ("20K / month", (Decimal("2.40"), Decimal("2.40"), "monthly")),
        ("19K / month", (Decimal("2.28"), Decimal("2.28"), "monthly")),
        # Monthly stipend range observed in workbook
        ("3K - 21K / month", (Decimal("0.36"), Decimal("2.52"), "monthly")),
        # Whitespace, separator, currency, and decimal variations
        ("  4.25  -  5.75   lpa  ", (Decimal("4.25"), Decimal("5.75"), "annual")),
        ("8LPA", (Decimal("8.00"), Decimal("8.00"), "annual")),
        ("4.25 – 5.75 LPA", (Decimal("4.25"), Decimal("5.75"), "annual")),
        ("4 to 6 LPA", (Decimal("4.00"), Decimal("6.00"), "annual")),
        ("12.5k/month", (Decimal("1.50"), Decimal("1.50"), "monthly")),
        ("Rs. 25,000 / month", (Decimal("3.00"), Decimal("3.00"), "monthly")),
        ("₹15,000 - ₹25,000 per month", (Decimal("1.80"), Decimal("3.00"), "monthly")),
        ("0 LPA", (Decimal("0.00"), Decimal("0.00"), "annual")),
        # Missing values
        ("Not found", (None, None, "unknown")),
        ("not found", (None, None, "unknown")),
        ("-", (None, None, "unknown")),
        ("--", (None, None, "unknown")),
        ("N/A", (None, None, "unknown")),
        ("Not stated", (None, None, "unknown")),
        ("", (None, None, "unknown")),
        ("   ", (None, None, "unknown")),
        (None, (None, None, "unknown")),
        # Invalid or ambiguous inputs must not guess period or invent values
        ("8", (None, None, "unknown")),
        ("4.25 - 5.75", (None, None, "unknown")),
        ("25000", (None, None, "unknown")),
        ("25 / month", (None, None, "unknown")),
        ("8 - 5 LPA", (None, None, "unknown")),
        ("25K - 10K / month", (None, None, "unknown")),
        ("-5 LPA", (None, None, "unknown")),
        ("10 LPA + 30K / month", (None, None, "unknown")),
        ("Competitive", (None, None, "unknown")),
    ],
)
def test_parse_compensation_formats(raw, expected):
    assert parse_compensation(raw) == expected
