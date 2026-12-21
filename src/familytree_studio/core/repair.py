"""Safe, deterministic repairs for issues found by :mod:`validation`.

Only fixes that cannot invent data and cannot break the GEDCOM tree are offered:

* remove a pointer to a missing record (a dangling reference has no target);
* drop a family that has no spouses **and** no children (nothing to lose);
* add the missing back link ``CHIL ↔ FAMC`` / ``FAMS ↔ HUSB|WIFE``;
* derive ``SEX`` from the person's role as ``HUSB``/``WIFE`` in a family.

Everything else (bad dates, missing names, too many spouses, death before birth)
needs a human decision and is deliberately left alone. Repairs are planned from
the current document, so a stale list cannot do damage: :func:`apply_repair`
re-checks every precondition and returns ``False`` when the fix no longer applies.

Mutating functions do **not** open an undo step — call them inside
``with document.edit(...)``, like every other edit.
"""

from __future__ import annotations

from dataclasses import dataclass

from .document import FAM, INDI
from .validation import POINTER_TAGS, is_reference, walk_lines

__all__ = ["Repair", "apply_repair", "apply_repairs", "plan_repairs"]


@dataclass(frozen=True, slots=True)
class Repair:
    """One proposed fix. ``key`` selects the operation, ``ref`` is the subject."""

    key: str
    ref: str
    label: str
    issue_code: str = ""
    tag: str = ""
    value: str = ""

    def __str__(self) -> str:
        return self.label


def plan_repairs(document) -> list[Repair]:  # noqa: ANN001 - GedcomDocument
    """All safe fixes for the document as it is right now."""
    repairs: list[Repair] = []
    repairs.extend(_plan_dangling(document))
    repairs.extend(_plan_family_children(document))
    repairs.extend(_plan_person_links(document))
    repairs.extend(_plan_sex(document))
    repairs.extend(_plan_empty_families(document))
    return repairs


# --------------------------------------------------------------------- plans


def _plan_dangling(document) -> list[Repair]:  # noqa: ANN001
    repairs: list[Repair] = []
    for record_ref, record in document.records.items():
        for path in walk_lines(record):
            line = path[-1]
            if line is record or line.tag not in POINTER_TAGS:
                continue
            if not is_reference(line.payload) or document.exists(line.payload):
                continue
            repairs.append(
                Repair(
                    key="dangling",
                    ref=record_ref,
                    issue_code="DANGLING_REF",
                    tag=line.tag,
                    value=line.payload,
                    label=f"Удалить ссылку {line.tag} на {line.payload}",
                )
            )
    return repairs


def _plan_family_children(document) -> list[Repair]:  # noqa: ANN001
    repairs: list[Repair] = []
    for family_ref in document.families():
        family = document.record(family_ref)
        for child_line in document.subs(family, "CHIL"):
            child_ref = child_line.payload
            child = document.record(child_ref)
            if child is None or document.has_pointer(child, "FAMC", family_ref):
                continue
            repairs.append(
                Repair(
                    key="famc_backlink",
                    ref=child_ref,
                    issue_code="LINK_INCONSISTENT",
                    tag="FAMC",
                    value=family_ref,
                    label=f"Добавить {child_ref} FAMC {family_ref}",
                )
            )
    return repairs


def _plan_person_links(document) -> list[Repair]:  # noqa: ANN001
    repairs: list[Repair] = []
    for person_ref in document.individuals():
        person = document.record(person_ref)
        if person is None:
            continue

        for famc in document.subs(person, "FAMC"):
            family = document.record(famc.payload)
            if family is None or document.has_pointer(family, "CHIL", person_ref):
                continue
            repairs.append(
                Repair(
                    key="chil_backlink",
                    ref=famc.payload,
                    issue_code="LINK_INCONSISTENT",
                    tag="CHIL",
                    value=person_ref,
                    label=f"Добавить {person_ref} в CHIL {famc.payload}",
                )
            )

        for fams in document.subs(person, "FAMS"):
            family = document.record(fams.payload)
            if family is None:
                continue
            if document.has_pointer(family, "HUSB", person_ref) or document.has_pointer(
                family, "WIFE", person_ref
            ):
                continue
            role = _role_for(document, family, person_ref)
            if not role or document.subs(family, role):
                continue
            repairs.append(
                Repair(
                    key="fams_role",
                    ref=person_ref,
                    issue_code="LINK_INCONSISTENT",
                    tag=role,
                    value=fams.payload,
                    label=f"Добавить {person_ref} в {fams.payload} как {role}",
                )
            )
    return repairs


def _plan_sex(document) -> list[Repair]:  # noqa: ANN001
    repairs: list[Repair] = []
    for person_ref in document.individuals():
        if document.sex_of(person_ref):
            continue
        sex = ""
        for family_ref in document.families():
            family = document.record(family_ref)
            if family is None:
                continue
            if document.has_pointer(family, "HUSB", person_ref):
                sex = "M"
                break
            if document.has_pointer(family, "WIFE", person_ref):
                sex = "F"
                break
        if not sex:
            continue
        label = "мужской" if sex == "M" else "женский"
        repairs.append(
            Repair(
                key="sex_from_role",
                ref=person_ref,
                issue_code="NO_SEX",
                tag="SEX",
                value=sex,
                label=f"Указать пол: {label} (по роли в семье)",
            )
        )
    return repairs


def _plan_empty_families(document) -> list[Repair]:  # noqa: ANN001
    repairs: list[Repair] = []
    for family_ref in document.families():
        family = document.record(family_ref)
        if family is None:
            continue
        if document.subs(family, "HUSB") or document.subs(family, "WIFE"):
            continue
        if document.subs(family, "CHIL"):
            # Семья «только с детьми» законна; удаление потеряло бы их FAMC.
            continue
        repairs.append(
            Repair(
                key="empty_family",
                ref=family_ref,
                issue_code="EMPTY_FAMILY",
                tag="FAM",
                label=f"Удалить пустую семью {family_ref}",
            )
        )
    return repairs


# -------------------------------------------------------------------- apply


def apply_repair(document, repair: Repair) -> bool:  # noqa: ANN001
    """Apply one repair; ``False`` when it no longer applies. Caller opens undo."""
    handler = _HANDLERS.get(repair.key)
    if handler is None:
        return False
    return bool(handler(document, repair))


def apply_repairs(document, repairs: list[Repair]) -> int:  # noqa: ANN001
    """Apply many repairs, returning how many actually changed the document."""
    applied = 0
    for repair in repairs:
        if apply_repair(document, repair):
            applied += 1
    return applied


def _role_for(document, family, person_ref: str) -> str:  # noqa: ANN001
    sex = document.sex_of(person_ref)
    if sex == "M":
        return "HUSB"
    if sex == "F":
        return "WIFE"
    if not document.subs(family, "HUSB"):
        return "HUSB"
    if not document.subs(family, "WIFE"):
        return "WIFE"
    return ""


def _apply_dangling(document, repair: Repair) -> bool:  # noqa: ANN001
    record = document.record(repair.ref)
    if record is None or not repair.value or document.exists(repair.value):
        return False
    for path in walk_lines(record):
        if len(path) < 2:
            continue
        line = path[-1]
        if line.tag == repair.tag and line.payload == repair.value:
            document.remove_line(path[-2], line)
            return True
    return False


def _apply_famc_backlink(document, repair: Repair) -> bool:  # noqa: ANN001
    child = document.record(repair.ref)
    family = document.record(repair.value)
    if child is None or family is None:
        return False
    if child.payload != INDI or family.payload != FAM:
        return False
    if document.has_pointer(child, "FAMC", repair.value):
        return False
    document.add_line(child, "FAMC", repair.value)
    return True


def _apply_chil_backlink(document, repair: Repair) -> bool:  # noqa: ANN001
    family = document.record(repair.ref)
    child = document.record(repair.value)
    if family is None or child is None:
        return False
    if family.payload != FAM or child.payload != INDI:
        return False
    if document.has_pointer(family, "CHIL", repair.value):
        return False
    document.add_line(family, "CHIL", repair.value)
    return True


def _apply_fams_role(document, repair: Repair) -> bool:  # noqa: ANN001
    person = document.record(repair.ref)
    family = document.record(repair.value)
    if person is None or family is None or family.payload != FAM:
        return False
    role = repair.tag if repair.tag in ("HUSB", "WIFE") else ""
    if not role or document.has_pointer(family, role, repair.ref):
        return False
    if document.subs(family, role):
        return False
    document.set_spouse(repair.value, repair.ref, role)
    return True


def _apply_sex_from_role(document, repair: Repair) -> bool:  # noqa: ANN001
    if document.record(repair.ref) is None:
        return False
    if repair.value not in ("M", "F") or document.sex_of(repair.ref):
        return False
    document.set_sex(repair.ref, repair.value)
    return True


def _apply_empty_family(document, repair: Repair) -> bool:  # noqa: ANN001
    family = document.record(repair.ref)
    if family is None or family.payload != FAM:
        return False
    if (
        document.subs(family, "HUSB")
        or document.subs(family, "WIFE")
        or document.subs(family, "CHIL")
    ):
        return False
    return document.delete_record(repair.ref)


_HANDLERS = {
    "dangling": _apply_dangling,
    "famc_backlink": _apply_famc_backlink,
    "chil_backlink": _apply_chil_backlink,
    "fams_role": _apply_fams_role,
    "sex_from_role": _apply_sex_from_role,
    "empty_family": _apply_empty_family,
}
