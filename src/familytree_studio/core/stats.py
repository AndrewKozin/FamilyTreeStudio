"""Cheap statistics used by the CLI and by the status panel."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from .dates import parse_date

__all__ = ["Statistics", "compute"]


@dataclass(slots=True)
class Statistics:
    individuals: int = 0
    families: int = 0
    records: int = 0

    males: int = 0
    females: int = 0
    unknown_sex: int = 0

    with_birth_date: int = 0
    with_birth_place: int = 0
    with_death_date: int = 0
    with_media: int = 0
    with_notes: int = 0
    with_parents: int = 0
    isolated: int = 0

    earliest_year: int | None = None
    latest_year: int | None = None

    top_surnames: list[tuple[str, int]] = field(default_factory=list)

    @property
    def completeness(self) -> float:
        """Share of persons that have a birth date, in percent."""
        if not self.individuals:
            return 0.0
        return 100.0 * self.with_birth_date / self.individuals

    @property
    def years_span(self) -> str:
        if self.earliest_year is None or self.latest_year is None:
            return "—"
        return f"{self.earliest_year}–{self.latest_year}"

    def as_lines(self) -> list[str]:
        return [
            f"Записей:            {self.records}",
            f"Персон:             {self.individuals}",
            f"Семей:              {self.families}",
            f"Мужчины / женщины:  {self.males} / {self.females}"
            + (f" (+{self.unknown_sex} без пола)" if self.unknown_sex else ""),
            f"Дата рождения:      {self.with_birth_date} ({self.completeness:.0f}%)",
            f"Место рождения:     {self.with_birth_place}",
            f"Дата смерти:        {self.with_death_date}",
            f"С родителями:       {self.with_parents}",
            f"Без связей:         {self.isolated}",
            f"С фото:             {self.with_media}",
            f"С заметками:        {self.with_notes}",
            f"Диапазон лет:       {self.years_span}",
            "Топ фамилий:        "
            + (", ".join(f"{name} ({count})" for name, count in self.top_surnames) or "—"),
        ]

    def as_text(self) -> str:
        return "\n".join(self.as_lines())


def compute(document, top: int = 10) -> Statistics:  # noqa: ANN001
    """Walk the document once and collect counters."""
    stats = Statistics(
        individuals=document.individual_count,
        families=document.family_count,
        records=document.record_count,
    )
    surnames: Counter[str] = Counter()
    years: list[int] = []

    for person_ref in document.individuals():
        person = document.record(person_ref)
        if person is None:
            continue

        sex = document.sex_of(person_ref)
        if sex == "M":
            stats.males += 1
        elif sex == "F":
            stats.females += 1
        else:
            stats.unknown_sex += 1

        name = document.name_of(person_ref)
        if name.surname:
            surnames[name.surname] += 1

        birth = parse_date(document.event_date(person_ref, "BIRT"))
        if birth.year is not None:
            stats.with_birth_date += 1
            years.append(birth.year)
        if document.event_place(person_ref, "BIRT"):
            stats.with_birth_place += 1

        death = parse_date(document.event_date(person_ref, "DEAT"))
        if death.year is not None:
            stats.with_death_date += 1
            years.append(death.year)

        if document.subs(person, "OBJE"):
            stats.with_media += 1
        if document.subs(person, "NOTE"):
            stats.with_notes += 1
        if document.subs(person, "FAMC"):
            stats.with_parents += 1
        if not document.subs(person, "FAMS") and not document.subs(person, "FAMC"):
            stats.isolated += 1

    stats.top_surnames = surnames.most_common(top)
    if years:
        stats.earliest_year = min(years)
        stats.latest_year = max(years)
    return stats
