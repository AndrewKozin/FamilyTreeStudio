"""Tolerant GEDCOM date parser (5.5.1 with a nod to 7.0).

GEDCOM dates are a small grammar with qualifiers, ranges and periods:

    8 JUL 1967        JUL 1967        1967
    ABT 1850          BEF 1900        AFT 1900
    BET 1850 AND 1860                 FROM 1850 TO 1860
    INT 8 JUL 1967 (старый стиль)
    @#DGREGORIAN@ 8 JUL 1967          1731/32   (dual year)
    1967-07-08        (non standard, but seen in the wild)

Nothing here raises: unparsable input yields ``DateValue(raw=...)`` with empty fields.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

__all__ = ["DateValue", "parse_date", "format_lifespan", "year_of", "age_between"]

MONTHS: dict[str, int] = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12,
    # Russian short forms, met in hand-edited files
    "ЯНВ": 1, "ФЕВ": 2, "МАР": 3, "АПР": 4, "МАЯ": 5, "ИЮН": 6,
    "ИЮЛ": 7, "АВГ": 8, "СЕН": 9, "ОКТ": 10, "НОЯ": 11, "ДЕК": 12,
}

_QUALIFIERS = {"ABT", "CAL", "EST", "BEF", "AFT", "INT", "BET", "AND", "FROM", "TO", "BETWEEN"}
_CALENDAR = re.compile(r"^@#D[A-Z]+@\s*")
_PARENS = re.compile(r"\([^)]*\)")
_DUAL_YEAR = re.compile(r"^(\d{3,4})/\d{1,4}$")
_ISO = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
_DIGITS = re.compile(r"^\d{1,4}$")

_QUALIFIER_LABELS = {
    "ABT": "ок.",
    "CAL": "выч.",
    "EST": "оц.",
    "BEF": "до",
    "AFT": "после",
    "INT": "",
    "": "",
}


@dataclass(frozen=True, slots=True)
class DateValue:
    """Best-effort decomposition of a GEDCOM date string."""

    raw: str = ""
    qualifier: str = ""
    year: int | None = None
    month: int | None = None
    day: int | None = None
    end_year: int | None = None
    end_month: int | None = None
    end_day: int | None = None

    @property
    def sort_key(self) -> tuple[int, int, int, int]:
        """Chronological key; unknown dates sort first, ties broken by qualifier."""
        year = self.year if self.year is not None else -1
        month = self.month if self.month is not None else 0
        day = self.day if self.day is not None else 0
        rank = {"BEF": -1, "AFT": 1}.get(self.qualifier, 0)
        return (year, month, day, rank)

    @property
    def known(self) -> bool:
        """True when at least a year was recognised."""
        return self.year is not None

    @property
    def year_label(self) -> str:
        """``1967``, ``ок. 1850``, ``до 1900``, ``1850–1860`` or ``""``."""
        if self.year is None:
            return ""
        if self.qualifier in ("BET", "FROM") and self.end_year is not None:
            return f"{self.year}–{self.end_year}"
        prefix = _QUALIFIER_LABELS.get(self.qualifier, "")
        return f"{prefix} {self.year}".strip()

def parse_date(raw: str | None) -> DateValue:
    """Parse a GEDCOM date string without ever raising."""
    text = (raw or "").strip()
    if not text:
        return DateValue(raw="")

    cleaned = _CALENDAR.sub("", text)
    cleaned = _PARENS.sub(" ", cleaned).strip()
    tokens = cleaned.upper().split()
    if not tokens:
        return DateValue(raw=text)

    qualifier = ""
    if tokens[0] in _QUALIFIERS:
        qualifier = tokens[0]
        tokens = tokens[1:]

    if qualifier in ("BET", "FROM") and tokens:
        parts = _split_range(tokens)
        if len(parts) == 2:
            start = _parse_single(parts[0])
            end = _parse_single(parts[1])
            return DateValue(
                raw=text,
                qualifier=qualifier,
                year=start[0], month=start[1], day=start[2],
                end_year=end[0], end_month=end[1], end_day=end[2],
            )

    year, month, day = _parse_single(tokens)
    return DateValue(raw=text, qualifier=qualifier, year=year, month=month, day=day)


def _split_range(tokens: list[str]) -> list[list[str]]:
    """Split ``BET 1850 AND 1860`` / ``FROM 1850 TO 1860`` token lists."""
    for index, token in enumerate(tokens):
        if token in ("AND", "TO", "-"):
            left, right = tokens[:index], tokens[index + 1 :]
            if left and right:
                return [left, right]
    return []


def _parse_single(tokens: list[str]) -> tuple[int | None, int | None, int | None]:
    """Return ``(year, month, day)`` from tokens like ``['8', 'JUL', '1967']``."""
    if not tokens:
        return None, None, None

    iso = _ISO.match(" ".join(tokens))
    if iso:
        return int(iso.group(1)), int(iso.group(2)), int(iso.group(3))

    year: int | None = None
    month: int | None = None
    day: int | None = None

    for token in tokens:
        if token in MONTHS:
            month = MONTHS[token]
            continue

        dual = _DUAL_YEAR.match(token)
        if dual:
            year = int(dual.group(1))
            continue

        if _DIGITS.match(token):
            value = int(token)
            if value > 31:
                year = value
            elif day is None:
                day = value
            elif year is None:
                year = value
    return year, month, day


def year_of(raw: str | None) -> int | None:
    """Convenience: just the (start) year of a GEDCOM date."""
    return parse_date(raw).year


def format_lifespan(birth: str | None, death: str | None, separator: str = " — ") -> str:
    """``1967 — 2015`` / ``ок. 1860 — …`` / ``""`` when nothing is known."""
    left = parse_date(birth).year_label
    right = parse_date(death).year_label

    if not left and not right:
        return ""
    if left and right:
        return f"{left}{separator}{right}"
    if left:
        return f"{left}{separator}…"
    return f"…{separator}{right}"


def age_between(birth: str | None, death: str | None) -> int | None:
    """Full years between birth and death when both dates resolve to a year."""
    birth_value = parse_date(birth)
    death_value = parse_date(death)
    if birth_value.year is None or death_value.year is None:
        return None
    age = death_value.year - birth_value.year
    if (
        birth_value.month
        and death_value.month
        and (death_value.month, death_value.day or 0) < (birth_value.month, birth_value.day or 0)
    ):
        age -= 1
    return age if 0 <= age <= 130 else None
