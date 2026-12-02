"""Spanish (Argentina) number formatting: 1.234,5 and typographic minus."""

from __future__ import annotations


def num(x: float, d: int = 1) -> str:
    body = f"{abs(x):,.{d}f}".replace(",", "§").replace(".", ",").replace("§", ".")
    return "−" + body if x < 0 and float(f"{abs(x):.{d}f}") != 0 else body


def signed(x: float, d: int = 1) -> str:
    return ("+" if x > 0 else "−" if x < 0 else "") + num(abs(x), d)


def pct(p: float, d: int = 1) -> str:
    """0.0323 -> '3,2%'."""
    return num(p * 100, d) + "%"


def pp(x: float, d: int = 2) -> str:
    """A difference of two rates, in percentage points: 0.0062 -> '+0,62 pp'."""
    return signed(x * 100, d) + " pp"


def usd(x: float, d: int = 2, sign: bool = False) -> str:
    body = "US$ " + num(abs(x), d)
    if sign:
        return ("+" if x > 0 else "−" if x < 0 else "") + body
    return ("−" if x < 0 else "") + body


def pval(p: float) -> str:
    return "< 0,001" if p < 0.001 else "= " + num(p, 3)
