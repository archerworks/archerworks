"""
budget_floor.py - budget-floor logic for ArcherWorks.

A lead is rejected before scoring only when it *states* a budget and that
budget is below the floor. If no budget is mentioned, the lead passes and
scoring decides.

The floor defaults to the lowest ArcherWorks package price and can be changed
with the BUDGET_FLOOR environment variable.

Standard library only. Python 3.9+.
"""

import os
import re

DEFAULT_BUDGET_FLOOR = 250  # lowest fixed-price ArcherWorks package


def get_budget_floor(floor=None) -> int:
    if floor is not None:
        return int(floor)
    try:
        return int(os.environ.get("BUDGET_FLOOR", DEFAULT_BUDGET_FLOOR))
    except ValueError:
        return DEFAULT_BUDGET_FLOOR


def _to_int(raw: str):
    try:
        return int(raw.replace(",", ""))
    except ValueError:
        return None


def extract_budget(text: str) -> int:
    """
    Return the highest budget amount mentioned in text, or 0 if none.
    Handles: $70, $3,000, $1.5k, $5k, 15K, "500 USD", "$50/hr", "40 USD por hora".
    Hourly rates are converted to a project-size estimate (hourly x 10 hours),
    so a small hourly job is not mistaken for a large fixed budget.
    """
    t = (text or "").lower()
    amounts = []

    # Hourly rates first: $50/hr, $50 per hour, 40 usd/hora, 40 por hora
    hourly_spans = []
    for m in re.finditer(r"(?:\$\s*)?(\d[\d,]*(?:\.\d+)?)\s*(?:usd|dollars)?\s*(?:/\s*h(?:r|our)?\b|per\s+hour|an\s+hour|por\s+hora|la\s+hora)", t):
        val = _to_int(m.group(1).split(".")[0])
        if val is not None:
            amounts.append(val * 10)
            hourly_spans.append((m.start(), m.end()))

    def in_hourly(pos):
        return any(a <= pos < b for a, b in hourly_spans)

    # $1.5k / $5k / 5k
    for m in re.finditer(r"\$?\s*(\d+(?:\.\d+)?)\s*k\b", t):
        if not in_hourly(m.start()):
            amounts.append(int(float(m.group(1)) * 1000))

    # $250, $1,200, 300 USD, 300 dollars, USD 300
    for m in re.finditer(r"\$\s*(\d[\d,]*)|\b(\d[\d,]*)\s*(?:usd|dollars|dolares|dólares)\b|\busd\s*(\d[\d,]*)", t):
        if in_hourly(m.start()):
            continue
        raw = next(g for g in m.groups() if g)
        # skip if this number is the "5" of "5k" (handled above)
        if re.match(r"\s*k\b", t[m.end():]):
            continue
        val = _to_int(raw)
        if val is not None:
            amounts.append(val)

    return max(amounts) if amounts else 0


def is_below_budget_floor(text: str, floor=None) -> bool:
    """True if a budget is mentioned AND it is below the floor."""
    budget = extract_budget(text)
    return budget > 0 and budget < get_budget_floor(floor)
