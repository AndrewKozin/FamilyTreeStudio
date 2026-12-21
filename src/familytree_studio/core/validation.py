"""Integrity checks for a GEDCOM document.

Everything here is read-only and never raises on malformed input: the goal is a
list of actionable issues for the "Проблемы" panel.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterator

from .dates import parse_date

__all__ = ["Issue", "validate", "POINTER_TAGS", "is_reference", "line_text", "walk_lines"]

POINTER_TAGS = frozenset(
    {
        "HUSB", "WIFE", "CHIL", "FAMC", "FAMS", "SUBM", "SUBN", "ALIA",
        "ANCI", "DESI", "ASSO", "SOUR", "NOTE", "REPO", "OBJE",
    }
)

_REF = re.compile(r"^@[A-Za-z0-9_]+@$")


def is_reference(payload: str) -> bool:
    """True when ``payload`` looks like a GEDCOM xref (``@I1@``)."""
    return bool(payload) and payload != "@VOID@" and bool(_REF.match(payload))

SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}


@dataclass(frozen=True, slots=True)
class Issue:
    code: str
    severity: str
    message: str
    ref: str = ""
    detail: str = ""

    def sort_key(self) -> tuple[int, str, str]:
        return (SEVERITY_ORDER.get(self.severity, 3), self.ref, self.message)

    def __str__(self) -> str:
        prefix = {"error": "ОШИБКА", "warning": "ВНИМАНИЕ", "info": "ИНФО"}.get(self.severity, "?")
        where = f" [{self.ref}]" if self.ref else ""
        return f"{prefix}{where}: {self.message}"


def validate(document) -> list[Issue]:  # noqa: ANN001 - GedcomDocument, избегаем цикла импортов
    """Run all checks and return issues sorted by severity."""
    issues: list[Issue] = []

    _check_parse_warnings(document, issues)
    _check_dangling_pointers(document, issues)
    _check_family_links(document, issues)
    _check_persons(document, issues)
    _check_events(document, issues)
    _check_families(document, issues)

    issues.sort(key=Issue.sort_key)
    return issues


def _check_parse_warnings(document, issues: list[Issue]) -> None:  # noqa: ANN001
    for warning in document.warnings[:50]:
        issues.append(
            Issue(
                code="PARSE_WARNING",
                severity="warning",
                message="Строка разобрана с замечанием",
                detail=warning,
            )
        )


def _check_dangling_pointers(document, issues: list[Issue]) -> None:  # noqa: ANN001
    for record_ref, record in document.records.items():
        for path in walk_lines(record):
            line = path[-1]
            if line is record or line.tag not in POINTER_TAGS:
                continue
            payload = line.payload
            if not is_reference(payload):
                continue
            if not document.exists(payload):
                issues.append(
                    Issue(
                        code="DANGLING_REF",
                        severity="error",
                        message=f"{line.tag} ссылается на несуществующую запись {payload}",
                        ref=record_ref,
                        detail=line_text(path),
                    )
                )


def _check_family_links(document, issues: list[Issue]) -> None:  # noqa: ANN001
    for family_ref in document.families():
        family = document.record(family_ref)
        if family is None:
            continue
        for child_line in document.subs(family, "CHIL"):
            child_ref = child_line.payload
            child = document.record(child_ref)
            if child is None:
                continue
            if not document.has_pointer(child, "FAMC", family_ref):
                issues.append(
                    Issue(
                        code="LINK_INCONSISTENT",
                        severity="warning",
                        message=(
                            f"У ребёнка {document.display_name(child_ref)} "
                            f"нет FAMC на {family_ref}"
                        ),
                        ref=child_ref,
                        detail=f"{family_ref}/CHIL {child_ref}",
                    )
                )

    for person_ref in document.individuals():
        person = document.record(person_ref)
        if person is None:
            continue
        for famc in document.subs(person, "FAMC"):
            family = document.record(famc.payload)
            if family is None:
                continue
            if not document.has_pointer(family, "CHIL", person_ref):
                issues.append(
                    Issue(
                        code="LINK_INCONSISTENT",
                        severity="warning",
                        message=f"FAMC {famc.payload} не содержит {person_ref} в CHIL",
                        ref=person_ref,
                    )
                )
        for fams in document.subs(person, "FAMS"):
            family = document.record(fams.payload)
            if family is None:
                continue
            if not (
                document.has_pointer(family, "HUSB", person_ref)
                or document.has_pointer(family, "WIFE", person_ref)
            ):
                issues.append(
                    Issue(
                        code="LINK_INCONSISTENT",
                        severity="warning",
                        message=f"FAMS {fams.payload} не содержит {person_ref} как HUSB/WIFE",
                        ref=person_ref,
                    )
                )


def _check_persons(document, issues: list[Issue]) -> None:  # noqa: ANN001
    for person_ref in document.individuals():
        person = document.record(person_ref)
        if person is None:
            continue
        names = document.subs(person, "NAME")
        if not names or not (names[0].payload or names[0].sub_lines):
            issues.append(
                Issue(code="NO_NAME", severity="error", message="У персоны нет имени", ref=person_ref)
            )
        elif len(names) > 1:
            issues.append(
                Issue(
                    code="MULTIPLE_NAME",
                    severity="info",
                    message=f"Несколько NAME ({len(names)}), первое считается основным",
                    ref=person_ref,
                )
            )

        if not document.sex_of(person_ref):
            issues.append(Issue(code="NO_SEX", severity="info", message="Не указан пол", ref=person_ref))

        if not document.subs(person, "FAMS") and not document.subs(person, "FAMC"):
            issues.append(
                Issue(
                    code="ISOLATED",
                    severity="info",
                    message="Персона не связана ни с одной семьёй",
                    ref=person_ref,
                )
            )


def _check_events(document, issues: list[Issue]) -> None:  # noqa: ANN001
    for record_ref, record in document.records.items():
        for path in walk_lines(record):
            line = path[-1]
            if line.tag != "DATE" or not line.payload.strip():
                continue
            parsed = parse_date(line.payload)
            if parsed.known or parsed.qualifier:
                continue
            issues.append(
                Issue(
                    code="BAD_DATE",
                    severity="warning",
                    message=f"Не удалось разобрать дату «{line.payload}»",
                    ref=record_ref if record.level == 0 else "",
                    detail=line_text(path),
                )
            )

    for person_ref in document.individuals():
        birth = parse_date(document.event_date(person_ref, "BIRT"))
        death = parse_date(document.event_date(person_ref, "DEAT"))
        if not (birth.year and death.year):
            continue
        if death.year < birth.year or (
            death.year == birth.year
            and birth.month
            and death.month
            and (death.month, death.day or 0) < (birth.month, birth.day or 0)
        ):
            issues.append(
                Issue(
                    code="DEATH_BEFORE_BIRTH",
                    severity="error",
                    message=f"Смерть ({death.raw}) раньше рождения ({birth.raw})",
                    ref=person_ref,
                )
            )
        elif death.year - birth.year > 125:
            issues.append(
                Issue(
                    code="SUSPICIOUS_AGE",
                    severity="warning",
                    message=f"Возраст {death.year - birth.year} лет — проверьте даты",
                    ref=person_ref,
                )
            )


def _check_families(document, issues: list[Issue]) -> None:  # noqa: ANN001
    for family_ref in document.families():
        family = document.record(family_ref)
        if family is None:
            continue
        husbands = document.subs(family, "HUSB")
        wives = document.subs(family, "WIFE")
        children = document.subs(family, "CHIL")
        if not husbands and not wives:
            issues.append(
                Issue(
                    code="EMPTY_FAMILY",
                    severity="warning",
                    message="В семье нет ни одного супруга",
                    ref=family_ref,
                )
            )
        if len(husbands) > 1 or len(wives) > 1:
            issues.append(
                Issue(
                    code="TOO_MANY_SPOUSES",
                    severity="warning",
                    message=f"В одной семье {len(husbands)} HUSB и {len(wives)} WIFE",
                    ref=family_ref,
                )
            )
        if not children and (husbands or wives):
            issues.append(
                Issue(code="NO_CHILDREN", severity="info", message="В семье нет детей", ref=family_ref)
            )


def walk_lines(line, path=None) -> Iterator[list]:  # noqa: ANN001
    """Yield every path (list of lines) from ``line`` down to each descendant."""
    path = (path or []) + [line]
    yield path
    for sub_line in line.sub_lines:
        yield from walk_lines(sub_line, path)


def line_text(path) -> str:  # noqa: ANN001
    return " / ".join(f"{line.level} {line.tag} {line.payload}".strip() for line in path)


