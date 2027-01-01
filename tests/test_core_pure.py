"""Pure-core tests: names, dates, theme. No Qt, no fastgedcom required."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from familytree_studio.core.dates import age_between, format_lifespan, parse_date  # noqa: E402
from familytree_studio.core.names import (  # noqa: E402
    PersonName,
    format_name_payload,
    normalize_for_search,
    parse_name,
    split_name_payload,
)
from familytree_studio.ui.theme import DARK, LIGHT, palette_for, stylesheet  # noqa: E402


class NameTests(unittest.TestCase):
    def test_surname_only(self) -> None:
        self.assertEqual(parse_name("/Иванов/").display, "Иванов")

    def test_split_standard(self) -> None:
        self.assertEqual(split_name_payload("Андрей /Тестов/"), ("Андрей", "Тестов", ""))

    def test_split_with_patronymic(self) -> None:
        self.assertEqual(
            split_name_payload("Иван /Иванов/ Иванович"), ("Иван", "Иванов", "Иванович")
        )

    def test_split_without_slashes(self) -> None:
        self.assertEqual(split_name_payload("Андрей"), ("Андрей", "", ""))

    def test_split_single_slash(self) -> None:
        self.assertEqual(split_name_payload("Андрей /Тестов"), ("Андрей", "Тестов", ""))

    def test_split_empty(self) -> None:
        self.assertEqual(split_name_payload(""), ("", "", ""))
        self.assertEqual(split_name_payload(None), ("", "", ""))

    def test_subtags_win_over_payload(self) -> None:
        name = parse_name("", {"GIVN": "Андрей", "SURN": "Тестов"})
        self.assertEqual((name.given, name.surname), ("Андрей", "Тестов"))
        self.assertEqual(name.display, "Андрей Тестов")

    def test_display_with_patronymic_and_prefix(self) -> None:
        name = PersonName(
            raw="Иван /Иванов/ Иванович",
            given="Иван",
            surname="Иванов",
            prefix="д-р",
            extra="Иванович",
        )
        self.assertEqual(name.display, "д-р Иван Иванович Иванов")

    def test_initials(self) -> None:
        self.assertEqual(parse_name("Андрей /Тестов/").initials, "АТ")
        self.assertEqual(PersonName(raw="Андрей").initials, "А")
        self.assertEqual(PersonName().initials, "?")

    def test_format_roundtrip(self) -> None:
        payload = format_name_payload("Иван", "Иванов")
        self.assertEqual(payload, "Иван /Иванов/")
        self.assertEqual(split_name_payload(payload), ("Иван", "Иванов", ""))

    def test_format_without_surname(self) -> None:
        self.assertEqual(format_name_payload("Андрей", ""), "Андрей")

    def test_sort_key_is_lowercase_surname_first(self) -> None:
        name = parse_name("Андрей /Тестов/")
        self.assertEqual(name.sort_key[0], "тестов")

    def test_normalize(self) -> None:
        self.assertEqual(normalize_for_search("Пётр /Тестов/"), "петр тестов")
        self.assertEqual(normalize_for_search("  АННА   ТЕСТОВА "), "анна тестова")


class DateTests(unittest.TestCase):
    def test_full_date(self) -> None:
        value = parse_date("8 JUL 1967")
        self.assertEqual((value.year, value.month, value.day), (1967, 7, 8))

    def test_month_year(self) -> None:
        value = parse_date("JUL 1967")
        self.assertEqual((value.year, value.month, value.day), (1967, 7, None))

    def test_year_only(self) -> None:
        value = parse_date("1967")
        self.assertEqual(value.year, 1967)
        self.assertIsNone(value.month)

    def test_qualifiers(self) -> None:
        self.assertEqual(parse_date("ABT 1850").year_label, "ок. 1850")
        self.assertEqual(parse_date("BEF 1900").year_label, "до 1900")
        self.assertEqual(parse_date("AFT 1900").year_label, "после 1900")

    def test_range(self) -> None:
        value = parse_date("BET 1850 AND 1860")
        self.assertEqual((value.year, value.end_year), (1850, 1860))
        self.assertEqual(value.year_label, "1850–1860")

    def test_period(self) -> None:
        value = parse_date("FROM 1850 TO 1860")
        self.assertEqual((value.year, value.end_year), (1850, 1860))

    def test_iso_and_dual_year(self) -> None:
        self.assertEqual(parse_date("1967-07-08").day, 8)
        self.assertEqual(parse_date("1731/32").year, 1731)

    def test_calendar_prefix_and_note(self) -> None:
        value = parse_date("@#DGREGORIAN@ 8 JUL 1967")
        self.assertEqual(value.year, 1967)
        self.assertEqual(parse_date("INT 8 JUL 1967 (старый стиль)").year, 1967)

    def test_garbage_is_safe(self) -> None:
        value = parse_date("???")
        self.assertFalse(value.known)
        self.assertEqual(value.sort_key[0], -1)
        self.assertEqual(parse_date(None).year_label, "")

    def test_sort_key_order(self) -> None:
        keys = [parse_date(text).sort_key for text in ("1967", "JUL 1967", "8 JUL 1967")]
        self.assertEqual(keys, sorted(keys))

    def test_lifespan(self) -> None:
        self.assertEqual(format_lifespan("8 JUL 1967", "2015"), "1967 — 2015")
        self.assertEqual(format_lifespan("1967", ""), "1967 — …")
        self.assertEqual(format_lifespan("", "2015"), "… — 2015")
        self.assertEqual(format_lifespan("", ""), "")

    def test_age(self) -> None:
        self.assertEqual(age_between("8 JUL 1967", "1 JAN 2015"), 47)
        self.assertEqual(age_between("8 JUL 1967", "8 JUL 2015"), 48)
        self.assertIsNone(age_between("1967", ""))


class ThemeTests(unittest.TestCase):
    def test_palette_lookup(self) -> None:
        self.assertIs(palette_for("light"), LIGHT)
        self.assertIs(palette_for(""), DARK)

    def test_stylesheet_uses_palette(self) -> None:
        css = stylesheet(DARK)
        self.assertIn(DARK.bg, css)
        self.assertIn(DARK.accent, css)

    def test_sex_colors(self) -> None:
        self.assertEqual(DARK.sex_color("M"), DARK.male)
        self.assertEqual(DARK.sex_color("F"), DARK.female)
        self.assertEqual(DARK.sex_color(""), DARK.unknown)


if __name__ == "__main__":
    unittest.main()
