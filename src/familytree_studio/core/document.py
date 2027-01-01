"""Thin, safe wrapper around :mod:`fastgedcom`.

Design rule (see `.cline/skills/gedcom-roundtrip`): we never build a parallel
domain model and serialize it back. We edit GEDCOM lines in place, so unknown
tags (`_UID`, `RIN`, `ALBUM`, ...) and record order survive untouched.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterator, Sequence

from fastgedcom.base import Document, TrueLine
from fastgedcom.family_link import FamilyLink
from fastgedcom.parser import guess_encoding, parse

from .dates import format_lifespan, parse_date
from .names import PersonName, normalize_for_search, parse_name

__all__ = [
    "AUTOSAVE_SUFFIX",
    "GedcomDocument",
    "LoadReport",
    "GedcomError",
    "SaveError",
    "autosave_path",
    "detect_newline",
    "format_line",
    "pending_autosave",
]

INDI = "INDI"
FAM = "FAM"

_POINTER_TAGS = frozenset({"HUSB", "WIFE", "CHIL", "FAMC", "FAMS", "SUBM", "ALIA", "ANCI", "DESI"})

# Image suffixes we accept for a locally added photo -> GEDCOM ``FORM`` value.
_PHOTO_FORM = {
    ".jpg": "JPG",
    ".jpeg": "JPG",
    ".png": "PNG",
    ".gif": "GIF",
    ".bmp": "BMP",
    ".webp": "WEBP",
    ".tif": "TIF",
    ".tiff": "TIF",
}


class GedcomError(Exception):
    """Base error for the document layer."""


class SaveError(GedcomError):
    """Raised when a save could not be verified."""


@dataclass(slots=True)
class LoadReport:
    """Everything worth showing the user after opening a file."""

    path: Path
    encoding: str
    newline: str
    records: int = 0
    individuals: int = 0
    families: int = 0
    warnings: list[str] = field(default_factory=list)
    seconds: float = 0.0

    def summary(self) -> str:
        newline_label = "CRLF" if self.newline == "\r\n" else "LF"
        return (
            f"{self.path.name}: {self.individuals} персон, {self.families} семей, "
            f"{self.records} записей; {self.encoding}, {newline_label}; "
            f"{self.seconds * 1000:.0f} мс"
        )


def detect_newline(path: Path, encoding: str) -> str:
    """Return ``"\\r\\n"`` or ``"\\n"`` based on the first chunk of the file."""
    try:
        with open(path, "r", encoding=encoding, newline="", errors="replace") as handle:
            sample = handle.read(65536)
    except OSError:
        return "\r\n"
    crlf = sample.count("\r\n")
    lf_only = sample.count("\n") - crlf
    return "\r\n" if crlf >= lf_only else "\n"


def _format_warning(warning: object) -> str:
    name = type(warning).__name__
    details = []
    for attr in ("line_number", "line_content", "xref"):
        value = getattr(warning, attr, None)
        if value is not None:
            details.append(f"{attr}={value!r}")
    suffix = ", ".join(details)
    return f"{name}({suffix})" if suffix else name


def _new_line(level: int, tag: str, payload: str = "") -> TrueLine:
    return TrueLine(level=level, tag=tag, payload=payload, sub_lines=[])


def format_line(line: TrueLine | None) -> str:
    """GEDCOM text of one line (``0 @I1@ INDI``, ``1 NAME Иван /Тестов/``)."""
    if line is None:
        return ""
    text = f"{line.level} {line.tag}"
    if line.payload:
        text += f" {line.payload}"
    return text


#: Suffix of the crash-recovery copy kept next to the real document.
AUTOSAVE_SUFFIX = ".autosave.ged"


def autosave_path(path: Path | str) -> Path:
    """``family.ged`` → ``family.autosave.ged`` (same folder)."""
    target = Path(path)
    return target.with_name(f"{target.stem}{AUTOSAVE_SUFFIX}")


def pending_autosave(path: Path | str) -> Path | None:
    """Recovery copy that is newer than ``path`` (or any copy if ``path`` is gone).

    A stale autosave (written before the last real save) is ignored: the real
    file already contains everything that copy had.
    """
    target = Path(path)
    candidate = autosave_path(target)
    if not candidate.is_file():
        return None
    if not target.is_file():
        return candidate
    try:
        if candidate.stat().st_mtime >= target.stat().st_mtime:
            return candidate
    except OSError:
        return None
    return None


def _resync_levels(line: TrueLine, level: int | None = None) -> None:
    """Make ``level`` attributes agree with the tree (needed for serialization)."""
    if level is not None:
        line.level = level
    for sub_line in line.sub_lines:
        _resync_levels(sub_line, line.level + 1)


@dataclass(slots=True)
class _History:
    label: str
    text: str


class GedcomDocument:
    """A GEDCOM file you can browse, edit, undo and save safely."""

    def __init__(
        self,
        document: Document,
        path: Path | str | None = None,
        encoding: str = "utf-8",
        newline: str = "\r\n",
        warnings: Sequence[str] = (),
        undo_limit: int = 100,
    ) -> None:
        self._doc = document
        self.path: Path | None = Path(path) if path else None
        self.encoding = encoding or "utf-8"
        self.newline = newline or "\r\n"
        self.warnings: list[str] = list(warnings)
        self.undo_limit = undo_limit
        self._links: FamilyLink | None = None
        self._last_autosave: Path | None = None
        self._undo: list[_History] = []
        self._redo: list[_History] = []
        self._text_cache: str | None = None
        self._forced_dirty = False
        self.report: LoadReport | None = None
        self._saved_text = self.to_text()

    # ------------------------------------------------------------------ load

    @classmethod
    def load(cls, path: Path | str, undo_limit: int = 100) -> "GedcomDocument":
        """Open and parse a `.ged` file, tolerating malformed lines."""
        target = Path(path)
        started = time.perf_counter()

        encoding = guess_encoding(target) or "utf-8"
        newline = detect_newline(target, encoding)

        try:
            with open(target, "r", encoding=encoding, newline="") as handle:
                document, warnings = parse(handle)
        except UnicodeDecodeError:
            # Last resort: never block the user on a broken header claim.
            encoding = "utf-8"
            with open(target, "r", encoding=encoding, errors="replace", newline="") as handle:
                document, warnings = parse(handle)

        instance = cls(
            document,
            path=target,
            encoding=encoding,
            newline=newline,
            warnings=[_format_warning(w) for w in warnings],
            undo_limit=undo_limit,
        )
        instance.report = LoadReport(
            path=target,
            encoding=encoding,
            newline=newline,
            records=instance.record_count,
            individuals=instance.individual_count,
            families=instance.family_count,
            warnings=list(instance.warnings),
            seconds=time.perf_counter() - started,
        )
        return instance

    @classmethod
    def from_text(
        cls,
        text: str,
        path: Path | str | None = None,
        encoding: str = "utf-8",
        newline: str = "\r\n",
    ) -> "GedcomDocument":
        document, warnings = parse(text.splitlines())
        return cls(
            document,
            path=path,
            encoding=encoding,
            newline=newline,
            warnings=[_format_warning(w) for w in warnings],
        )

    # ------------------------------------------------------------------ text

    def to_text(self) -> str:
        """Current GEDCOM text (newline-normalised to ``\\n``)."""
        if self._text_cache is None:
            raw = self._doc.get_source()
            self._text_cache = raw.replace("\r\n", "\n").replace("\r", "\n")
        return self._text_cache

    def _invalidate(self) -> None:
        self._text_cache = None
        self._links = None

    @property
    def dirty(self) -> bool:
        return self._forced_dirty or self.to_text() != self._saved_text

    @property
    def autosave_path(self) -> Path | None:
        """Where :meth:`autosave` keeps the recovery copy (``None`` without path)."""
        return autosave_path(self.path) if self.path is not None else None

    def mark_saved(self) -> None:
        self._saved_text = self.to_text()
        self._forced_dirty = False

    def mark_dirty(self) -> None:
        """Flag pending changes without editing (used after autosave recovery)."""
        self._forced_dirty = True

    # --------------------------------------------------------------- records

    @property
    def records(self) -> dict[str, TrueLine]:
        return self._doc.records

    @property
    def record_count(self) -> int:
        return len(self._doc.records)

    @property
    def individual_count(self) -> int:
        return sum(1 for _ in self._doc.get_records(INDI))

    @property
    def family_count(self) -> int:
        return sum(1 for _ in self._doc.get_records(FAM))

    def record(self, ref: str) -> TrueLine | None:
        """Record by xref (``@I1@``) or ``HEAD``/``TRLR``; ``None`` if missing."""
        return self._doc.records.get(ref)

    def record_type(self, ref: str) -> str:
        record = self.record(ref)
        return record.payload if record is not None else ""

    def individuals(self) -> Iterator[str]:
        for record in self._doc.get_records(INDI):
            yield record.tag

    def families(self) -> Iterator[str]:
        for record in self._doc.get_records(FAM):
            yield record.tag

    def other_records(self) -> Iterator[str]:
        for ref, record in self._doc.records.items():
            if record.payload not in (INDI, FAM):
                yield ref

    def exists(self, ref: str | None) -> bool:
        return bool(ref) and ref in self._doc.records

    # ----------------------------------------------------------- line access

    @staticmethod
    def sub(line: TrueLine | None, tag: str) -> TrueLine | None:
        """First sub-line with ``tag`` or ``None``."""
        if line is None:
            return None
        for sub_line in line.sub_lines:
            if sub_line.tag == tag:
                return sub_line
        return None

    @staticmethod
    def subs(line: TrueLine | None, tag: str) -> list[TrueLine]:
        if line is None:
            return []
        return [sub_line for sub_line in line.sub_lines if sub_line.tag == tag]

    def sub_value(self, line: TrueLine | None, tag: str, default: str = "") -> str:
        found = self.sub(line, tag)
        return found.payload if found is not None else default

    def lines(self) -> Iterator[list[TrueLine]]:
        """Flattened lines with their path from the record (for the raw editor)."""
        yield from self._doc.all_lines()

    # ---------------------------------------------------------------- persons

    def name_of(self, ref: str) -> PersonName:
        record = self.record(ref)
        name_line = self.sub(record, "NAME")
        if name_line is None:
            return PersonName()
        children = {sub_line.tag: sub_line.payload for sub_line in name_line.sub_lines}
        return parse_name(name_line.payload, children)

    def display_name(self, ref: str) -> str:
        name = self.name_of(ref).display
        return name or ref

    def sex_of(self, ref: str) -> str:
        value = self.sub_value(self.record(ref), "SEX").strip().upper()
        return value if value in ("M", "F", "U", "X") else ""

    def event(self, ref: str, tag: str) -> TrueLine | None:
        return self.sub(self.record(ref), tag)

    def event_date(self, ref: str, tag: str) -> str:
        return self.sub_value(self.event(ref, tag), "DATE")

    def event_place(self, ref: str, tag: str) -> str:
        return self.sub_value(self.event(ref, tag), "PLAC")

    def lifespan(self, ref: str) -> str:
        return format_lifespan(self.event_date(ref, "BIRT"), self.event_date(ref, "DEAT"))

    def birth_year(self, ref: str) -> int | None:
        return parse_date(self.event_date(ref, "BIRT")).year

    def search_text(self, ref: str) -> str:
        name = self.name_of(ref)
        place = self.event_place(ref, "BIRT") or self.event_place(ref, "RESI")
        return normalize_for_search(" ".join(part for part in (name.display, name.nickname, place) if part))

    def notes(self, ref: str) -> list[TrueLine]:
        record = self.record(ref)
        return self.subs(record, "NOTE")

    def media(self, ref: str) -> list[TrueLine]:
        record = self.record(ref)
        return self.subs(record, "OBJE")

    # ------------------------------------------------------------------ photos

    def photo_lines(self, ref: str) -> list[TrueLine]:
        """Every ``OBJE`` of a person, in GEDCOM order (``0`` is the primary)."""
        return self.media(ref)

    def add_photo(self, ref: str, file: Path | str, title: str = "") -> TrueLine:
        """Append ``OBJE/FORM/FILE`` pointing at a local image (undoable)."""
        record = self.record(ref)
        if record is None:
            raise GedcomError(f"Нет записи {ref}")
        path = Path(file)
        if not path.is_file():
            raise GedcomError(f"Файл не найден: {path}")
        form = _PHOTO_FORM.get(path.suffix.lower())
        if form is None:
            raise GedcomError(f"Неподдерживаемый формат: {path.suffix or path.name}")
        obj = self.add_line(record, "OBJE")
        self.add_line(obj, "FORM", form)
        self.add_line(obj, "FILE", path.as_posix())
        if title.strip():
            self.add_line(obj, "TITL", title.strip())
        self._invalidate()
        return obj

    def remove_photo(self, ref: str, index: int) -> bool:
        """Remove the ``index``-th ``OBJE`` of a person (other photos stay)."""
        record = self.record(ref)
        if record is None:
            return False
        photos = self.subs(record, "OBJE")
        if not 0 <= index < len(photos):
            return False
        self.remove_line(record, photos[index])
        return True

    def make_photo_primary(self, ref: str, index: int) -> bool:
        """Move the ``index``-th ``OBJE`` first so cards and panels pick it."""
        record = self.record(ref)
        if record is None:
            return False
        photos = self.subs(record, "OBJE")
        if not 0 <= index < len(photos) or index == 0:
            return False
        return self.make_first(record, photos[index])

    # ------------------------------------------------------------------ links

    @property
    def links(self) -> FamilyLink:
        if self._links is None:
            self._links = FamilyLink(self._doc)
        return self._links

    def parents(self, ref: str) -> tuple[str | None, str | None]:
        """``(father_ref, mother_ref)``; either may be ``None``."""
        father, mother = self.links.get_parents(ref)
        return (father.tag if father else None, mother.tag if mother else None)

    def spouses(self, ref: str) -> list[str]:
        return [record.tag for record in self.links.get_spouses(ref)]

    def children(self, ref: str) -> list[str]:
        return [record.tag for record in self.links.get_children(ref)]

    def siblings(self, ref: str) -> list[str]:
        return [record.tag for record in self.links.get_siblings(ref)]

    def unions(self, ref: str) -> list[TrueLine]:
        return list(self.links.get_unions(ref))

    def parent_family(self, ref: str) -> str | None:
        """First ``FAMC`` family of the person."""
        record = self.record(ref)
        famc = self.sub(record, "FAMC") if record is not None else None
        if famc is not None and famc.payload in self._doc.records:
            return famc.payload
        return None

    def first_union(self, ref: str) -> str | None:
        """First family where the person is a spouse, if any."""
        record = self.record(ref)
        fams = self.sub(record, "FAMS") if record is not None else None
        if fams is not None and fams.payload in self._doc.records:
            return fams.payload
        return None

    # ------------------------------------------------------------------ undo

    def snapshot(self, label: str = "правка") -> None:
        """Remember the current state; call *before* mutating."""
        self._undo.append(_History(label, self.to_text()))
        if len(self._undo) > self.undo_limit:
            self._undo.pop(0)
        self._redo.clear()

    @contextmanager
    def edit(self, label: str = "правка") -> Iterator["GedcomDocument"]:
        """Context manager that records an undo step only if something changed."""
        before = self.to_text()
        try:
            yield self
        finally:
            self._invalidate()
            if self.to_text() != before:
                self._undo.append(_History(label, before))
                if len(self._undo) > self.undo_limit:
                    self._undo.pop(0)
                self._redo.clear()

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    @property
    def undo_label(self) -> str:
        return self._undo[-1].label if self._undo else ""

    @property
    def redo_label(self) -> str:
        return self._redo[-1].label if self._redo else ""

    def undo(self) -> bool:
        if not self._undo:
            return False
        entry = self._undo.pop()
        self._redo.append(_History(entry.label, self.to_text()))
        self._restore(entry.text)
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        entry = self._redo.pop()
        self._undo.append(_History(entry.label, self.to_text()))
        self._restore(entry.text)
        return True

    def _restore(self, text: str) -> None:
        document, warnings = parse(text.splitlines())
        self._doc = document
        self.warnings = [_format_warning(w) for w in warnings]
        self._invalidate()
        if self._last_autosave and self._last_autosave == self.autosave_path and not self.dirty:
            self.clear_autosave()

    # ------------------------------------------------------------- mutation

    def _insert_record(self, ref: str, record: TrueLine) -> TrueLine:
        records = self._doc.records
        trailer = records.pop("TRLR", None)
        records[ref] = record
        if trailer is not None:
            records["TRLR"] = trailer
        self._invalidate()
        return record

    def _next_ref(self, prefix: str) -> str:
        highest = 0
        for ref in self._doc.records:
            if ref.startswith("@") and ref.endswith("@"):
                body = ref[1:-1]
                if body.startswith(prefix) and body[len(prefix) :].isdigit():
                    highest = max(highest, int(body[len(prefix) :]))
        # A dangling pointer must not silently acquire a new target.
        reserved = {path[-1].payload for path in self.lines() if path[-1].payload.startswith(f"@{prefix}")}
        while f"@{prefix}{highest + 1}@" in reserved:
            highest += 1
        return f"@{prefix}{highest + 1}@"

    def _ensure_sub(self, parent: TrueLine, tag: str) -> TrueLine:
        existing = self.sub(parent, tag)
        if existing is not None:
            return existing
        new_line = _new_line(parent.level + 1, tag)
        parent.sub_lines.append(new_line)
        self._invalidate()
        return new_line

    def add_line(self, parent: TrueLine, tag: str, payload: str = "") -> TrueLine:
        new_line = _new_line(parent.level + 1, tag, payload)
        parent.sub_lines.append(new_line)
        self._invalidate()
        return new_line

    def remove_line(self, parent: TrueLine, line: TrueLine) -> None:
        parent.sub_lines = [sub_line for sub_line in parent.sub_lines if sub_line is not line]
        self._invalidate()

    def make_first(self, parent: TrueLine, line: TrueLine) -> bool:
        """Move ``line`` before the first sub-line with the same tag.

        Order is data in GEDCOM (the first ``OBJE`` is the avatar), so this is a
        real edit, not a cosmetic one: only the position of that one line changes.
        """
        siblings = parent.sub_lines
        position = next(
            (index for index, sub_line in enumerate(siblings) if sub_line is line), -1
        )
        if position < 0:
            return False
        anchor = next(
            (
                index
                for index, sub_line in enumerate(siblings)
                if sub_line.tag == line.tag and sub_line is not line
            ),
            -1,
        )
        if anchor < 0 or anchor > position:
            return False
        siblings.insert(anchor, siblings.pop(position))
        self._invalidate()
        return True

    def set_value(self, parent: TrueLine | None, tag: str, value: str, unique: bool = True) -> TrueLine | None:
        """Set (or clear, when ``value`` is empty) a sub-line value."""
        if parent is None:
            return None
        value = (value or "").strip()
        matches = self.subs(parent, tag)

        if not value:
            if matches:
                parent.sub_lines = [line for line in parent.sub_lines if line.tag != tag]
                self._invalidate()
            return None

        target = matches[0] if matches else self.add_line(parent, tag, value)
        target.payload = value
        if unique and len(matches) > 1:
            parent.sub_lines = [line for line in parent.sub_lines if line.tag != tag or line is target]
        self._invalidate()
        return target

    def set_line(
        self,
        line: TrueLine | None,
        payload: str | None = None,
        tag: str | None = None,
    ) -> TrueLine:
        """Edit ``payload``/``tag`` of an existing line (raw editor).

        The tree structure is intentionally fixed: levels are derived from the
        document, and moving a line to another parent is not supported here.
        A level-0 ``tag`` is an ``xref``; renaming it would require rewriting
        every pointer to the record, so it is rejected instead of half-done.
        """
        if line is None:
            raise GedcomError("Строка не найдена")

        if tag is not None:
            new_tag = tag.strip()
            if not new_tag:
                raise GedcomError("Тег не может быть пустым")
            if any(character.isspace() for character in new_tag):
                raise GedcomError("Тег не может содержать пробелы")
            if line.level == 0:
                raise GedcomError("Нельзя переименовать xref записи")
            line.tag = new_tag.upper()

        if payload is not None:
            new_payload = payload.strip("\r\n")
            if "\r" in new_payload or "\n" in new_payload:
                raise GedcomError("Payload не может содержать перевод строки")
            line.payload = new_payload.rstrip()

        self._invalidate()
        return line

    # -- persons -----------------------------------------------------------

    def create_individual(
        self,
        given: str = "",
        surname: str = "",
        sex: str = "",
        birth_date: str = "",
        birth_place: str = "",
    ) -> str:
        """Create a new ``INDI`` record and return its xref."""
        ref = self._next_ref("I")
        self._insert_record(ref, _new_line(0, ref, INDI))
        if given or surname:
            self.set_name(ref, given, surname)
        if sex:
            self.set_sex(ref, sex)
        if birth_date or birth_place:
            self.set_event(ref, "BIRT", date=birth_date, place=birth_place)
        return ref

    def set_name(self, ref: str, given: str, surname: str = "", extra: str = "") -> None:
        from .names import format_name_payload

        record = self.record(ref)
        if record is None:
            raise GedcomError(f"Нет записи {ref}")
        name_line = self._ensure_sub(record, "NAME")
        name_line.payload = format_name_payload(given, surname, extra)
        self.set_value(name_line, "GIVN", given)
        self.set_value(name_line, "SURN", surname)
        self._invalidate()

    def set_sex(self, ref: str, sex: str) -> None:
        record = self.record(ref)
        if record is None:
            raise GedcomError(f"Нет записи {ref}")
        self.set_value(record, "SEX", (sex or "").upper()[:1])

    def set_event(
        self,
        ref: str,
        tag: str,
        date: str | None = None,
        place: str | None = None,
    ) -> TrueLine | None:
        """Create or update ``BIRT``/``DEAT``/``MARR``/... and drop it when empty."""
        record = self.record(ref)
        if record is None:
            raise GedcomError(f"Нет записи {ref}")
        event = self.sub(record, tag)
        if event is None:
            if not (date or place):
                return None
            event = self.add_line(record, tag)
        if date is not None:
            self.set_value(event, "DATE", date)
        if place is not None:
            self.set_value(event, "PLAC", place)
        if not event.sub_lines and not event.payload:
            self.remove_line(record, event)
            return None
        return event

    def set_note(self, ref: str, text: str, index: int = 0) -> None:
        record = self.record(ref)
        if record is None:
            raise GedcomError(f"Нет записи {ref}")
        notes = self.subs(record, "NOTE")
        if not (text or "").strip():
            if index < len(notes):
                self.remove_line(record, notes[index])
            return
        note = notes[index] if index < len(notes) else self.add_line(record, "NOTE")
        note.payload_with_cont = text
        self._invalidate()

    def note_text(self, owner_ref: str, index: int = 0) -> str:
        notes = self.notes(owner_ref)
        if index >= len(notes):
            return ""
        return notes[index].payload_with_cont

    # -- families ----------------------------------------------------------

    def create_family(self) -> str:
        ref = self._next_ref("F")
        self._insert_record(ref, _new_line(0, ref, FAM))
        return ref

    @staticmethod
    def _has_pointer(record: TrueLine, tag: str, ref: str) -> bool:
        return any(line.payload == ref for line in record.sub_lines if line.tag == tag)

    def has_pointer(self, record: TrueLine, tag: str, ref: str) -> bool:
        """True when ``record`` has a ``tag`` sub-line pointing at ``ref``."""
        return self._has_pointer(record, tag, ref)

    def add_child(self, family_ref: str, child_ref: str) -> None:
        """Link a child to a family, updating both ``FAM/CHIL`` and ``INDI/FAMC``."""
        family = self.record(family_ref)
        child = self.record(child_ref)
        if family is None or child is None:
            raise GedcomError(f"Нет записи {family_ref if family is None else child_ref}")
        if not self._has_pointer(family, "CHIL", child_ref):
            self.add_line(family, "CHIL", child_ref)
        if not self._has_pointer(child, "FAMC", family_ref):
            self.add_line(child, "FAMC", family_ref)
        self._invalidate()

    def set_spouse(self, family_ref: str, person_ref: str, role: str = "") -> str:
        """Add ``HUSB``/``WIFE`` (role guessed from sex) and the back link ``FAMS``."""
        family = self.record(family_ref)
        person = self.record(person_ref)
        if family is None or person is None:
            raise GedcomError(f"Нет записи {family_ref if family is None else person_ref}")

        role = (role or "").upper()
        if role not in ("HUSB", "WIFE"):
            sex = self.sex_of(person_ref)
            if sex == "M":
                role = "HUSB"
            elif sex == "F":
                role = "WIFE"
            else:
                role = "HUSB" if not self.subs(family, "HUSB") else "WIFE"

        if not self._has_pointer(family, role, person_ref):
            self.add_line(family, role, person_ref)
        if not self._has_pointer(person, "FAMS", family_ref):
            self.add_line(person, "FAMS", family_ref)
        self._invalidate()
        return role

    def add_parent_family(self, child_ref: str) -> str:
        """Create a new family where ``child_ref`` is the child (no parents yet)."""
        family_ref = self.create_family()
        self.add_child(family_ref, child_ref)
        return family_ref

    def add_spouse_family(self, person_ref: str, spouse_ref: str | None = None) -> str:
        """Create a union for ``person_ref`` (optionally with a known spouse)."""
        family_ref = self.create_family()
        self.set_spouse(family_ref, person_ref)
        if spouse_ref:
            self.set_spouse(family_ref, spouse_ref)
        return family_ref

    # -- high level editing (used by the GUI buttons) ----------------------

    def attach_parent(
        self,
        person_ref: str,
        role: str,
        given: str = "",
        surname: str = "",
        sex: str = "",
    ) -> str:
        """Create a parent of ``person_ref`` and link both sides."""
        family_ref = self.parent_family(person_ref)
        if family_ref is None:
            family_ref = self.add_parent_family(person_ref)
        else:
            family = self.record(family_ref)
            if family is not None and self.subs(family, role):
                raise GedcomError("В этой семье уже есть родитель с такой ролью")
        parent_ref = self.create_individual(given=given, surname=surname, sex=sex)
        self.set_spouse(family_ref, parent_ref, role)
        return parent_ref

    def attach_spouse(
        self,
        person_ref: str,
        given: str = "",
        surname: str = "",
        sex: str = "",
    ) -> str:
        """Create a new spouse and a new union with ``person_ref``."""
        spouse_ref = self.create_individual(given=given, surname=surname, sex=sex)
        self.add_spouse_family(person_ref, spouse_ref)
        return spouse_ref

    def attach_child(
        self,
        person_ref: str,
        given: str = "",
        surname: str = "",
        sex: str = "",
    ) -> str:
        """Create a child in the person's union (creating the union if needed)."""
        family_ref = self.first_union(person_ref) or self.add_spouse_family(person_ref)
        child_ref = self.create_individual(given=given, surname=surname, sex=sex)
        self.add_child(family_ref, child_ref)
        return child_ref

    # -- deletion ----------------------------------------------------------

    def find_parent(self, line: TrueLine) -> TrueLine | None:
        """Parent of ``line`` by identity (``None`` for record lines)."""
        stack = list(self._doc.records.values())
        while stack:
            parent = stack.pop()
            for sub_line in parent.sub_lines:
                if sub_line is line:
                    return parent
                stack.append(sub_line)
        return None

    def _strip_ref(self, line: TrueLine, ref: str) -> None:
        line.sub_lines = [
            sub_line
            for sub_line in line.sub_lines
            if not (sub_line.tag in _POINTER_TAGS and sub_line.payload == ref)
        ]
        for sub_line in line.sub_lines:
            self._strip_ref(sub_line, ref)

    def delete_record(self, ref: str) -> bool:
        """Delete a record and every pointer to it. Caller is responsible for undo."""
        record = self.record(ref)
        if record is None:
            return False
        for other_ref, other in self._doc.records.items():
            if other_ref == ref:
                continue
            self._strip_ref(other, ref)
        self._doc.records.pop(ref, None)
        self._invalidate()
        return True

    # ------------------------------------------------------------------ save

    def backup(self) -> Path | None:
        """Copy the file on disk to ``*.bak-YYYYMMDD-HHMMSS`` next to it."""
        if self.path is None or not self.path.exists():
            return None
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = self.path.with_name(f"{self.path.name}.bak-{stamp}")
        counter = 1
        while target.exists():
            target = self.path.with_name(f"{self.path.name}.bak-{stamp}-{counter}")
            counter += 1
        shutil.copy2(self.path, target)
        return target

    def verify(self) -> list[str]:
        """Re-parse the current text; return problems (empty list means ok).

        Parser warnings from the original file are *not* treated as errors here:
        a quirky but readable file must stay saveable. What we do check is that
        the document survives a re-parse unchanged (no lost records, stable text).
        """
        text = self.to_text()
        reparsed, _warnings = parse(text.splitlines())
        problems: list[str] = []
        if len(reparsed.records) != len(self._doc.records):
            problems.append(
                f"record count changed: {len(reparsed.records)} != {len(self._doc.records)}"
            )
        rebuilt = reparsed.get_source().replace("\r\n", "\n")
        if rebuilt != text:
            problems.append("текст не стабилен при повторном разборе")
        return problems

    def _write(self, target: Path) -> None:
        """Atomic write of the current text, keeping encoding, BOM and newlines."""
        text = self.to_text()
        data = text if self.newline == "\n" else text.replace("\n", self.newline)
        try:
            payload = data.encode(self.encoding)
        except (LookupError, UnicodeEncodeError) as exc:
            raise SaveError(f"Не удалось закодировать в {self.encoding}: {exc}") from exc

        target.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temp_name = tempfile.mkstemp(
            prefix=f"{target.stem}.", suffix=".tmp", dir=str(target.parent)
        )
        temp_path = Path(temp_name)
        try:
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, target)
        except Exception:
            temp_path.unlink(missing_ok=True)
            raise

    def autosave(self) -> Path | None:
        """Write ``*.autosave.ged`` next to the document; nothing else changes.

        The real file, :attr:`path` and :attr:`dirty` stay untouched: an autosave
        is a recovery copy, not a save. Returns ``None`` for path-less documents.
        """
        target = autosave_path(self.path) if self.path is not None else None
        if target is None:
            return None
        self._write(target)
        self._last_autosave = target
        return target

    def clear_autosave(self) -> bool:
        """Remove the recovery copy (after a real save or an explicit discard)."""
        if self.path is None:
            return False
        target = autosave_path(self.path)
        if not target.is_file():
            return False
        try:
            target.unlink()
        except OSError:
            return False
        return True

    def save(
        self,
        path: Path | str | None = None,
        backup: bool = True,
        verify: bool = True,
    ) -> Path:
        """Write the document atomically, keeping encoding, BOM and line endings."""
        target = Path(path) if path else self.path
        if target is None:
            raise SaveError("Не задан путь для сохранения")

        if verify:
            problems = self.verify()
            if problems:
                raise SaveError("Файл не прошёл самопроверку: " + "; ".join(problems[:5]))

        if backup and target.exists() and self.path is not None and target == self.path:
            self.backup()

        self._write(target)

        self.path = target
        self.mark_saved()
        self.clear_autosave()
        return target

    def save_as(self, path: Path | str, backup: bool = True) -> Path:
        return self.save(path, backup=backup)





