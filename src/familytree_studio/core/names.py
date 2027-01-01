"""GEDCOM personal names.

Supported shapes (5.5.1 and 7.0):

    1 NAME Андрей /Тестов/
    2 GIVN Андрей
    2 SURN Тестов

    1 NAME Иван /Иванов/ Иванович      <- patronymic after the second slash
    1 NAME Андрей                       <- no slashes at all
    1 NAME                              <- empty value, parts live in sub-tags
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Mapping

__all__ = [
    "PersonName",
    "split_name_payload",
    "format_name_payload",
    "parse_name",
    "normalize_for_search",
]

_SLASH = "/"
_SPACES = re.compile(r"\s+")
_YO = str.maketrans({"ё": "е", "Ё": "Е"})


def split_name_payload(payload: str | None) -> tuple[str, str, str]:
    """Split a raw ``NAME`` payload into ``(given, surname, extra)``.

    ``extra`` holds everything after the closing slash (patronymic, titles that
    some programs append). Malformed payloads never raise.
    """
    text = (payload or "").strip()
    if not text:
        return "", "", ""

    first = text.find(_SLASH)
    if first < 0:
        return text, "", ""

    second = text.find(_SLASH, first + 1)
    if second < 0:
        # single slash: treat the rest as the surname, keep it visible
        return text[:first].strip(), text[first + 1 :].strip(), ""

    given = text[:first].strip()
    surname = text[first + 1 : second].strip()
    extra = text[second + 1 :].strip()
    if _SLASH in extra:
        # more than two slashes: keep the remainder inside the surname
        surname = f"{surname} {extra}".strip()
        extra = ""
    return given, surname, extra


def format_name_payload(given: str, surname: str, extra: str = "") -> str:
    """Build a ``NAME`` payload: ``Given /Surname/``."""
    given = (given or "").strip()
    surname = (surname or "").strip()
    extra = (extra or "").strip()
    parts: list[str] = []
    if given:
        parts.append(given)
    if surname:
        parts.append(f"/{surname}/")
    body = " ".join(parts)
    if extra:
        body = f"{body} {extra}" if body else extra
    return body


@dataclass(frozen=True, slots=True)
class PersonName:
    """Structured view of a person's name."""

    raw: str = ""
    given: str = ""
    surname: str = ""
    prefix: str = ""
    suffix: str = ""
    nickname: str = ""
    extra: str = ""

    @property
    def display(self) -> str:
        """Human readable name, ``""`` when nothing is known."""
        bits = [self.prefix, self.given, self.extra, self.surname, self.suffix]
        return " ".join(part for part in bits if part).strip() or self.raw_name

    @property
    def raw_name(self) -> str:
        """``raw`` without slashes, used when parts are missing."""
        return (self.raw or "").replace(_SLASH, " ").strip()

    @property
    def initials(self) -> str:
        """1-2 letters for the avatar circle (given name first, then surname)."""
        letters: list[str] = []
        for source in (self.given, self.surname):
            source = (source or "").strip()
            for char in source:
                if char.isalpha():
                    letters.append(char)
                    break
        if not letters:
            for char in self.raw_name:
                if char.isalpha():
                    letters.append(char)
                    break
        return "".join(letters).upper()[:2] if letters else "?"

    @property
    def sort_key(self) -> tuple[str, str, str]:
        """Sort by surname, then given name, then raw value."""
        return (
            normalize_for_search(self.surname),
            normalize_for_search(self.given or self.raw_name),
            normalize_for_search(self.raw),
        )

    def to_payload(self) -> str:
        """Payload to write back into ``1 NAME``."""
        return format_name_payload(self.given, self.surname, self.extra)


def parse_name(payload: str | None, children: Mapping[str, str] | None = None) -> PersonName:
    """Build a :class:`PersonName` from the ``NAME`` payload and its sub-tags.

    ``children`` maps sub-tag name to payload (``{"GIVN": "Андрей", ...}``).
    Sub-tags win over the slash-split values, which is what MyHeritage expects.
    """
    children = children or {}
    given, surname, extra = split_name_payload(payload)

    given = (children.get("GIVN") or given or "").strip()
    surname = (children.get("SURN") or surname or "").strip()
    prefix = (children.get("NPFX") or "").strip()
    suffix = (children.get("NSFX") or "").strip()
    nickname = (children.get("NICK") or "").strip()
    extra = (children.get("SPFX") or extra or "").strip()

    return PersonName(
        raw=(payload or "").strip(),
        given=given,
        surname=surname,
        prefix=prefix,
        suffix=suffix,
        nickname=nickname,
        extra=extra,
    )


def normalize_for_search(text: str | None) -> str:
    """Casefold, unify ё/е, drop slashes and collapse spaces."""
    if not text:
        return ""
    cleaned = text.translate(_YO).casefold().replace(_SLASH, " ")
    return _SPACES.sub(" ", cleaned).strip()
