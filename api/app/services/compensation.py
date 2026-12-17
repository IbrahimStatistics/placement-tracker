"""Pure compensation string parser and LPA normalizer."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Literal

CompPeriod = Literal["annual", "monthly", "unknown"]

_MISSING_TOKENS = frozenset(
    {
        "",
        "-",
        "--",
        "n/a",
        "na",
        "none",
        "null",
        "not found",
        "not stated",
        "unknown",
        "tbd",
        "undisclosed",
    }
)

_QUANT = Decimal("0.01")
_MONTHS_PER_YEAR = Decimal("12")
_LAKH = Decimal("100000")
_THOUSAND = Decimal("1000")

# Matches e.g. "4.25 LPA", "4.25 - 5.75 LPA", "4.25 LPA - 5.75 LPA", "3.0 – 3.6 lpa", "4 to 6 LPA"
_ANNUAL_RE = re.compile(
    r"^\s*(?:(?:rs\.?|inr|₹)\s*)?"
    r"(?P<min>\d+(?:\.\d+)?)\s*(?:lpa)?\s*"
    r"(?:(?:-|–|—|\bto\b)\s*(?:(?:rs\.?|inr|₹)\s*)?(?P<max>\d+(?:\.\d+)?)\s*)?"
    r"lpa\s*$",
    re.IGNORECASE,
)

# Matches e.g. "25K / month", "3K - 21K / month", "25,000 / month", "Rs 25,000 - 30,000 / month"
_MONTHLY_NUM = r"(?:(?:rs\.?|inr|₹)\s*)?(?P<{name}>[\d,]+(?:\.\d+)?)\s*(?P<{k}>k)?"
_MONTHLY_RE = re.compile(
    r"^\s*"
    + _MONTHLY_NUM.format(name="min", k="min_k")
    + r"(?:\s*(?:-|–|—|\bto\b)\s*"
    + _MONTHLY_NUM.format(name="max", k="max_k")
    + r")?\s*(?:/\s*|\bper\s+)(?:month|mon|mo)\s*$",
    re.IGNORECASE,
)


def _quantize_lpa(value: Decimal) -> Decimal:
    return value.quantize(_QUANT, rounding=ROUND_HALF_UP)


def _parse_decimal(raw_num: str) -> Decimal | None:
    cleaned = raw_num.replace(",", "").strip()
    if not cleaned:
        return None
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        return None
    if not value.is_finite() or value < 0:
        return None
    return value


def _monthly_to_lpa(raw_num: str, has_k: bool) -> Decimal | None:
    amount = _parse_decimal(raw_num)
    if amount is None:
        return None
    if has_k:
        monthly_inr = amount * _THOUSAND
    else:
        # Reject bare small numbers without 'K' (e.g. "25 / month") as ambiguous.
        if amount < Decimal("1000"):
            return None
        monthly_inr = amount
    return _quantize_lpa((monthly_inr * _MONTHS_PER_YEAR) / _LAKH)


def is_missing_compensation_text(raw: str | None) -> bool:
    """Return True when raw text is empty or one of parse_compensation's missing placeholders."""
    if raw is None or not isinstance(raw, str):
        return True
    return " ".join(raw.split()).lower() in _MISSING_TOKENS


def parse_compensation(raw: str | None) -> tuple[Decimal | None, Decimal | None, CompPeriod]:
    """Parse raw compensation text into ``(comp_min_lpa, comp_max_lpa, comp_period)``.

    - Annual values/ranges in LPA preserve bounds directly as ``Decimal`` in LPA.
    - Monthly values/ranges (e.g. ``25K / month``, ``3K - 21K / month``) are annualized
      by 12 months and converted to LPA (1 LPA = 100,000 INR).
    - Missing values (``Not found``, ``-``, blank/None) and ambiguous or invalid inputs
      (e.g. unitless numbers or inverted ranges) return ``(None, None, "unknown")``.
    """
    if raw is None or not isinstance(raw, str):
        return (None, None, "unknown")

    collapsed = " ".join(raw.split())
    if collapsed.lower() in _MISSING_TOKENS:
        return (None, None, "unknown")

    annual_match = _ANNUAL_RE.match(collapsed)
    if annual_match:
        min_val = _parse_decimal(annual_match.group("min"))
        max_raw = annual_match.group("max")
        max_val = _parse_decimal(max_raw) if max_raw is not None else min_val
        if min_val is None or max_val is None or min_val > max_val:
            return (None, None, "unknown")
        return (_quantize_lpa(min_val), _quantize_lpa(max_val), "annual")

    monthly_match = _MONTHLY_RE.match(collapsed)
    if monthly_match:
        min_lpa = _monthly_to_lpa(
            monthly_match.group("min"),
            monthly_match.group("min_k") is not None,
        )
        max_raw = monthly_match.group("max")
        if max_raw is not None:
            max_lpa = _monthly_to_lpa(
                max_raw,
                monthly_match.group("max_k") is not None,
            )
        else:
            max_lpa = min_lpa
        if min_lpa is None or max_lpa is None or min_lpa > max_lpa:
            return (None, None, "unknown")
        return (min_lpa, max_lpa, "monthly")

    return (None, None, "unknown")
