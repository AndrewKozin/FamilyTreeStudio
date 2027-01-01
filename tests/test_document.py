"""Document layer tests: parsing, editing, saving, validation.

Requires ``fastgedcom``. Until it is installed (see the project install protocol)
these tests are skipped instead of failing.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

try:  # pragma: no cover - depends on the environment
    import fastgedcom  # noqa: F401

    from familytree_studio.core.document import (  # noqa: E402
        GedcomDocument,
        GedcomError,
        autosave_path,
        format_line,
        pending_autosave,
    )

    HAS_FASTGEDCOM = True
except Exception:  # noqa: BLE001
    HAS_FASTGEDCOM = False
    GedcomDocument = None  # type: ignore[assignment,misc]
    GedcomError = Exception  # type: ignore[assignment,misc]
    autosave_path = None  # type: ignore[assignment,misc]
    format_line = None  # type: ignore[assignment,misc]
    pending_autosave = None  # type: ignore[assignment,misc]

from familytree_studio.core.validation import validate  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "mini.ged"


@unittest.skipUnless(HAS_FASTGEDCOM, "fastgedcom не установлен (см. install-protocol)")
class DocumentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="FamilyTree Studio-test-"))
        self.path = self.tmp / "mini.ged"
        shutil.copy2(FIXTURE, self.path)
        self.doc = GedcomDocument.load(self.path)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    # -- reading ----------------------------------------------------------

    def test_new_records_skip_dangling_pointers(self) -> None:
        self.doc.add_line(self.doc.record("@F1@"), "CHIL", "@I9@")
        self.doc.add_line(self.doc.record("@I2@"), "FAMS", "@F5@")
        spouse = self.doc.attach_spouse("@I1@", "Мария", sex="F")
        self.assertNotEqual(spouse, "@I9@")
        self.assertFalse(self.doc.exists("@F5@"))

    def test_counts(self) -> None:
        self.assertEqual(self.doc.individual_count, 8)
        self.assertEqual(self.doc.family_count, 4)
        self.assertGreaterEqual(self.doc.record_count, 14)

    def test_names(self) -> None:
        self.assertEqual(self.doc.display_name("@I1@"), "Иван Тестов")
        self.assertEqual(self.doc.name_of("@I1@").surname, "Тестов")
        self.assertEqual(self.doc.name_of("@I1@").initials, "ИТ")

    def test_events_and_lifespan(self) -> None:
        self.assertEqual(self.doc.event_date("@I1@", "BIRT"), "8 JUL 1967")
        self.assertEqual(self.doc.event_place("@I1@", "BIRT"), "Москва, Россия")
        self.assertEqual(self.doc.lifespan("@I5@"), "до 1945 — 1999")

    def test_relations(self) -> None:
        self.assertEqual(self.doc.parents("@I1@"), ("@I5@", "@I6@"))
        self.assertEqual(self.doc.children("@I1@"), ["@I3@", "@I4@"])
        self.assertEqual(self.doc.spouses("@I1@"), ["@I2@"])

    def test_unknown_records_are_kept(self) -> None:
        text = self.doc.to_text()
        self.assertIn("0 @A1@ ALBUM", text)
        self.assertIn("_UID 11111111-1111-1111-1111-111111111111", text)
        self.assertIn("RIN MH:I1", text)

    def test_note_with_cont(self) -> None:
        self.assertEqual(
            self.doc.note_text("@I1@"),
            "Первая строка заметки\nВторая строка заметки",
        )

    def test_fresh_document_is_clean(self) -> None:
        self.assertFalse(self.doc.dirty)
        self.assertFalse(self.doc.can_undo)

    # -- text & save ------------------------------------------------------

    def test_text_roundtrip_is_stable(self) -> None:
        first = self.doc.to_text()
        second = GedcomDocument.from_text(first, newline=self.doc.newline).to_text()
        self.assertEqual(first, second)

    def test_save_creates_backup_and_reloads(self) -> None:
        with self.doc.edit("переименование"):
            self.doc.set_name("@I1@", "Андрей", "Тестов")
        saved = self.doc.save()
        self.assertEqual(saved, self.path)
        self.assertFalse(self.doc.dirty)

        backups = list(self.tmp.glob("mini.ged.bak-*"))
        self.assertEqual(len(backups), 1)

        reloaded = GedcomDocument.load(self.path)
        self.assertEqual(reloaded.display_name("@I1@"), "Андрей Тестов")

    def test_save_preserves_bom_and_crlf(self) -> None:
        source_text = FIXTURE.read_text(encoding="utf-8")
        crlf_path = self.tmp / "crlf.ged"
        crlf_path.write_bytes(b"\xef\xbb\xbf" + source_text.replace("\n", "\r\n").encode("utf-8"))

        document = GedcomDocument.load(crlf_path)
        self.assertEqual(document.encoding, "utf-8-sig")
        self.assertEqual(document.newline, "\r\n")

        document.save(backup=False)
        data = crlf_path.read_bytes()
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
        self.assertIn(b"\r\n", data)

    # -- editing ----------------------------------------------------------

    def test_edit_and_undo_redo(self) -> None:
        with self.doc.edit("правка"):
            self.doc.set_name("@I2@", "Марина", "Тестова")
        self.assertTrue(self.doc.dirty)
        self.assertEqual(self.doc.display_name("@I2@"), "Марина Тестова")

        self.assertTrue(self.doc.undo())
        self.assertEqual(self.doc.display_name("@I2@"), "Мария Тестова")
        self.assertTrue(self.doc.redo())
        self.assertEqual(self.doc.display_name("@I2@"), "Марина Тестова")

    def test_set_sex_and_event(self) -> None:
        with self.doc.edit():
            self.doc.set_sex("@I7@", "F")
            self.doc.set_event("@I7@", "BIRT", date="1 JAN 1900", place="Казань")
        self.assertEqual(self.doc.sex_of("@I7@"), "F")
        self.assertEqual(self.doc.event_date("@I7@", "BIRT"), "1 JAN 1900")

        with self.doc.edit():
            self.doc.set_event("@I7@", "BIRT", date="", place="")
        self.assertIsNone(self.doc.event("@I7@", "BIRT"))

    def test_new_person_is_inserted_before_trailer(self) -> None:
        ref = self.doc.create_individual("Тест", "Тестов", "M")
        text = self.doc.to_text().splitlines()
        self.assertEqual(text[-1], "0 TRLR")
        self.assertIn(ref, self.doc.records)
        self.assertEqual(self.doc.display_name(ref), "Тест Тестов")

    def test_add_child_links_both_sides(self) -> None:
        family_ref = self.doc.create_family()
        child_ref = self.doc.create_individual("Новый", "Ребёнок", "F")
        self.doc.add_child(family_ref, child_ref)

        family = self.doc.record(family_ref)
        child = self.doc.record(child_ref)
        self.assertTrue(self.doc.has_pointer(family, "CHIL", child_ref))
        self.assertTrue(self.doc.has_pointer(child, "FAMC", family_ref))

        reloaded = GedcomDocument.from_text(self.doc.to_text())
        reloaded_family = reloaded.record(family_ref)
        children = [line.payload for line in reloaded.subs(reloaded_family, "CHIL")]
        self.assertIn(child_ref, children)
        self.assertTrue(reloaded.has_pointer(reloaded.record(child_ref), "FAMC", family_ref))

    def test_set_spouse_backlink(self) -> None:
        family_ref = self.doc.create_family()
        self.doc.set_spouse(family_ref, "@I1@")
        spouse = self.doc.record("@I1@")
        self.assertTrue(self.doc.has_pointer(spouse, "FAMS", family_ref))

    def test_delete_record_cleans_pointers(self) -> None:
        self.doc.delete_record("@I4@")
        self.assertIsNone(self.doc.record("@I4@"))
        self.assertNotIn("@I4@", self.doc.to_text())
        codes = [issue.code for issue in validate(self.doc)]
        self.assertNotIn("DANGLING_REF", codes)

    def test_multiline_note_uses_cont(self) -> None:
        with self.doc.edit():
            self.doc.set_note("@I2@", "Первая\nВторая")
        text = self.doc.to_text()
        self.assertIn("2 CONT Вторая", text)
        self.assertEqual(self.doc.note_text("@I2@"), "Первая\nВторая")

    def test_save_normalises_only_trailing_spaces(self) -> None:
        """MyHeritage writes ``_UPD ... -0600 `` with a trailing space: keep data, drop space."""
        original = FIXTURE.read_text(encoding="utf-8")
        noisy = original.replace("1 SEX M", "1 SEX M   ")
        document = GedcomDocument.from_text(noisy, newline="\r\n")
        target = self.tmp / "noisy.ged"

        document.save(target, backup=False)
        saved = target.read_text(encoding="utf-8").replace("\r\n", "\n")

        self.assertEqual(
            [line.rstrip() for line in saved.splitlines()],
            [line.rstrip() for line in noisy.splitlines()],
        )
        self.assertTrue(saved.startswith("0 HEAD"))
        self.assertIn("1 SEX M", saved)

    def test_attach_parent_creates_backlinks(self) -> None:
        with self.doc.edit("родитель"):
            parent_ref = self.doc.attach_parent("@I7@", "HUSB", "Иван", "Безродный", "M")

        father, mother = self.doc.parents("@I7@")
        self.assertEqual(father, parent_ref)
        self.assertIsNone(mother)

        family_ref = self.doc.parent_family("@I7@")
        self.assertIsNotNone(family_ref)
        parent = self.doc.record(parent_ref)
        self.assertTrue(self.doc.has_pointer(parent, "FAMS", family_ref))
        self.assertTrue(self.doc.has_pointer(self.doc.record("@I7@"), "FAMC", family_ref))

    def test_attach_parent_twice_is_rejected(self) -> None:
        with self.doc.edit():
            self.doc.attach_parent("@I7@", "HUSB", "Первый", "Отец", "M")
        with self.assertRaises(GedcomError):
            with self.doc.edit():
                self.doc.attach_parent("@I7@", "HUSB", "Второй", "Отец", "M")
        # у @I1@ отец уже есть в самом файле (F2/HUSB @I5@)
        with self.assertRaises(GedcomError):
            with self.doc.edit():
                self.doc.attach_parent("@I1@", "HUSB", "Третий", "Отец", "M")

    def test_attach_child_uses_existing_union(self) -> None:
        with self.doc.edit():
            child_ref = self.doc.attach_child("@I1@", "Новый", "Ребёнок", "F")
        self.assertIn(child_ref, self.doc.children("@I1@"))
        self.assertEqual(self.doc.parents(child_ref), ("@I1@", "@I2@"))

    def test_attach_spouse_creates_new_union(self) -> None:
        with self.doc.edit():
            spouse_ref = self.doc.attach_spouse("@I4@", "Супруг", "Тестов", "M")
        self.assertIn(spouse_ref, self.doc.spouses("@I4@"))
        self.assertIn("@I4@", self.doc.spouses(spouse_ref))

    def test_attach_operations_are_undoable(self) -> None:
        before = self.doc.individual_count
        with self.doc.edit():
            self.doc.attach_child("@I2@", "Временный", "Ребёнок", "M")
        self.assertEqual(self.doc.individual_count, before + 1)
        self.assertTrue(self.doc.undo())
        self.assertEqual(self.doc.individual_count, before)

    def test_thumb_path_finds_local_photo(self) -> None:
        from familytree_studio.core.media import index_local_photos, photo_id, thumb_path

        self.assertEqual(photo_id(self.doc, "@I7@"), "777777")

        folder = self.tmp / "photos"
        folder.mkdir()
        local_file = folder / "P777777_100_100.jpg"
        local_file.write_bytes(b"\xff\xd8local-photo")

        index = index_local_photos([folder])
        cache = self.tmp / "empty-cache"

        self.assertEqual(thumb_path(self.doc, "@I7@", cache, index), local_file)
        self.assertIsNone(thumb_path(self.doc, "@I1@", cache, index))

    def test_thumb_path_finds_cached_photo(self) -> None:
        from familytree_studio.core.media import (
            MediaItem,
            cache_path,
            media_urls_for_person,
            thumb_path,
        )

        urls = media_urls_for_person(self.doc, "@I7@")
        self.assertEqual(len(urls), 1)

        cache = self.tmp / "cache"
        cache.mkdir()
        target = cache_path(cache, MediaItem("@I7@", urls[0], "jpg"))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"\xff\xd8fake-jpeg")

        self.assertEqual(thumb_path(self.doc, "@I7@", cache), target)
        self.assertIsNone(thumb_path(self.doc, "@I1@", cache))

    def test_validation_flags_fixture_problems(self) -> None:
        codes = {issue.code for issue in validate(self.doc)}
        self.assertIn("ISOLATED", codes)
        self.assertIn("EMPTY_FAMILY", codes)
        self.assertNotIn("DANGLING_REF", codes)

    def test_dangling_pointer_is_detected(self) -> None:
        text = self.doc.to_text().replace("1 FAMS @F1@", "1 FAMS @F99@", 1)
        broken = GedcomDocument.from_text(text)
        issues = validate(broken)
        dangling = [issue for issue in issues if issue.code == "DANGLING_REF"]
        self.assertTrue(dangling)
        self.assertEqual(dangling[0].severity, "error")
        self.assertEqual(dangling[0].ref, "@I1@")


@unittest.skipUnless(HAS_FASTGEDCOM, "fastgedcom не установлен (см. install-protocol)")
class RawLineTests(unittest.TestCase):
    """Raw editor core: payload/tag edits, guards, undo, save → reload."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="FamilyTree Studio-raw-"))
        self.path = self.tmp / "mini.ged"
        shutil.copy2(FIXTURE, self.path)
        self.doc = GedcomDocument.load(self.path)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _name_line(self, ref: str = "@I1@"):
        return self.doc.sub(self.doc.record(ref), "NAME")

    def test_format_line(self) -> None:
        self.assertEqual(format_line(self.doc.record("@I1@")), "0 @I1@ INDI")
        self.assertEqual(format_line(self._name_line()), "1 NAME Иван /Тестов/")
        self.assertEqual(format_line(None), "")

    def test_set_payload_updates_text_and_reads_back(self) -> None:
        place_line = self.doc.sub(self.doc.sub(self.doc.record("@I1@"), "BIRT"), "PLAC")
        with self.doc.edit("raw"):
            self.doc.set_line(place_line, payload="Казань")

        self.assertIn("2 PLAC Казань", self.doc.to_text())
        self.assertEqual(self.doc.event_place("@I1@", "BIRT"), "Казань")
        self.assertTrue(self.doc.dirty)

    def test_set_line_rejects_invalid_values(self) -> None:
        name_line = self._name_line()
        with self.assertRaises(GedcomError):
            self.doc.set_line(None, payload="x")
        with self.assertRaises(GedcomError):
            self.doc.set_line(name_line, payload="Первая\nВторая")
        with self.assertRaises(GedcomError):
            self.doc.set_line(name_line, tag="")
        with self.assertRaises(GedcomError):
            self.doc.set_line(name_line, tag="BAD TAG")

    def test_record_xref_cannot_be_renamed(self) -> None:
        with self.assertRaises(GedcomError):
            self.doc.set_line(self.doc.record("@I1@"), tag="@X1@")
        self.assertIn("@I1@", self.doc.records)

    def test_sub_tag_can_be_renamed(self) -> None:
        uid_line = self.doc.sub(self.doc.record("@I1@"), "_UID")
        with self.doc.edit("raw"):
            self.doc.set_line(uid_line, tag="_UID_X", payload="11111111-1111-1111-1111-111111111111")

        self.assertIn(
            "1 _UID_X 11111111-1111-1111-1111-111111111111", self.doc.to_text()
        )

    def test_raw_edit_is_undoable(self) -> None:
        place_line = self.doc.sub(self.doc.sub(self.doc.record("@I1@"), "BIRT"), "PLAC")
        with self.doc.edit("raw"):
            self.doc.set_line(place_line, payload="Казань")
        self.assertEqual(self.doc.event_place("@I1@", "BIRT"), "Казань")
        self.assertTrue(self.doc.undo())
        self.assertEqual(self.doc.event_place("@I1@", "BIRT"), "Москва, Россия")
        self.assertTrue(self.doc.redo())
        self.assertEqual(self.doc.event_place("@I1@", "BIRT"), "Казань")

    def test_raw_edit_saves_and_reloads_without_losses(self) -> None:
        before_records = list(self.doc.records)
        place_line = self.doc.sub(self.doc.sub(self.doc.record("@I1@"), "BIRT"), "PLAC")
        with self.doc.edit("raw"):
            self.doc.set_line(place_line, payload="Казань")
        target = self.tmp / "raw.ged"
        self.doc.save(target, backup=False)

        reloaded = GedcomDocument.load(target)
        self.assertEqual(reloaded.event_place("@I1@", "BIRT"), "Казань")
        self.assertEqual(list(reloaded.records), before_records)
        self.assertIn("0 @A1@ ALBUM", reloaded.to_text())
        self.assertIn("RIN MH:I1", reloaded.to_text())
        self.assertIn("_UID 11111111-1111-1111-1111-111111111111", reloaded.to_text())

        rebuilt = GedcomDocument.from_text(reloaded.to_text(), newline=reloaded.newline)
        self.assertEqual(rebuilt.to_text(), reloaded.to_text())


@unittest.skipUnless(HAS_FASTGEDCOM, "fastgedcom не установлен (см. install-protocol)")
class AutosaveTests(unittest.TestCase):
    """Recovery copies: naming, write without save, detection, cleanup."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="FamilyTree Studio-autosave-"))
        self.path = self.tmp / "mini.ged"
        shutil.copy2(FIXTURE, self.path)
        self.doc = GedcomDocument.load(self.path)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _make_dirty(self) -> None:
        place_line = self.doc.sub(self.doc.sub(self.doc.record("@I1@"), "BIRT"), "PLAC")
        with self.doc.edit("autosave"):
            self.doc.set_line(place_line, payload="Казань")

    def test_path_naming(self) -> None:
        self.assertEqual(autosave_path(self.path), self.tmp / "mini.autosave.ged")

    def test_undo_to_saved_state_clears_autosave(self) -> None:
        with self.doc.edit():
            self.doc.set_note("@I1@", "temporary")
        copy = self.doc.autosave()
        self.assertTrue(copy.exists())
        self.assertTrue(self.doc.undo())
        self.assertFalse(copy.exists())

    def test_autosave_writes_copy_without_saving(self) -> None:
        self._make_dirty()
        target = self.doc.autosave()

        self.assertIsNotNone(target)
        self.assertEqual(target, self.tmp / "mini.autosave.ged")
        self.assertTrue(target.is_file())
        # Настоящий файл и состояние документа не тронуты.
        self.assertTrue(self.doc.dirty)
        self.assertEqual(self.doc.path, self.path)
        self.assertEqual(
            GedcomDocument.load(self.path).event_place("@I1@", "BIRT"), "Москва, Россия"
        )
        # В аварийной копии — правка.
        self.assertEqual(
            GedcomDocument.load(target).event_place("@I1@", "BIRT"), "Казань"
        )

    def test_autosave_keeps_bom_and_crlf(self) -> None:
        source = FIXTURE.read_text(encoding="utf-8")
        crlf = self.tmp / "crlf.ged"
        crlf.write_bytes(b"\xef\xbb\xbf" + source.replace("\n", "\r\n").encode("utf-8"))
        document = GedcomDocument.load(crlf)

        target = document.autosave()
        data = target.read_bytes()
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
        self.assertIn(b"\r\n", data)

    def test_autosave_without_path_is_noop(self) -> None:
        document = GedcomDocument.from_text(self.doc.to_text())
        self.assertIsNone(document.autosave_path)
        self.assertIsNone(document.autosave())
        self.assertFalse(document.clear_autosave())

    def test_pending_autosave_detection(self) -> None:
        self.assertIsNone(pending_autosave(self.path))

        target = self.doc.autosave()
        self.assertIsNotNone(target)
        self.assertEqual(pending_autosave(self.path), target)

        # Старая копия (раньше последнего сохранения) не предлагается.
        stamp = self.path.stat().st_mtime + 60
        os.utime(target, (stamp, stamp))
        os.utime(self.path, (stamp + 60, stamp + 60))
        self.assertIsNone(pending_autosave(self.path))

    def test_pending_autosave_survives_missing_file(self) -> None:
        target = self.doc.autosave()
        self.assertTrue(target.is_file())
        self.path.unlink()
        self.assertEqual(pending_autosave(self.path), target)

    def test_save_clears_autosave_and_dirty(self) -> None:
        self._make_dirty()
        target = self.doc.autosave()
        self.assertTrue(target.is_file())

        self.doc.save(backup=False)
        self.assertFalse(target.exists())
        self.assertFalse(self.doc.dirty)

    def test_mark_dirty_flag(self) -> None:
        self.assertFalse(self.doc.dirty)
        self.doc.mark_dirty()
        self.assertTrue(self.doc.dirty)
        self.doc.mark_saved()
        self.assertFalse(self.doc.dirty)

    def test_clear_autosave_returns_false_when_missing(self) -> None:
        self.assertFalse(self.doc.clear_autosave())
        self.doc.autosave()
        self.assertTrue(self.doc.clear_autosave())
        self.assertFalse(self.doc.clear_autosave())


PHOTOS_GEDCOM = """0 HEAD
1 CHAR UTF-8
0 @I1@ INDI
1 NAME Иван /Тестов/
1 OBJE
2 FORM jpg
2 FILE https://example.com/media/photo_A.jpg
2 TITL Первое
1 OBJE
2 FORM png
2 FILE https://example.com/media/photo_B.png
2 TITL Второе
0 TRLR
"""


@unittest.skipUnless(HAS_FASTGEDCOM, "нужен fastgedcom")
class PhotoLineTests(unittest.TestCase):
    """Adding, removing and promoting ``OBJE`` lines keeps round-trip safety."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="fts-photo-lines-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.doc = GedcomDocument.from_text(PHOTOS_GEDCOM)
        self.image = self.tmp / "new photo.jpg"
        self.image.write_bytes(b"\xff\xd8\xff\xe0fake")

    def test_add_photo_appends_object_with_form_file_title(self) -> None:
        with self.doc.edit("фото"):
            obj = self.doc.add_photo("@I1@", self.image, title="Новое")

        self.assertEqual(obj.tag, "OBJE")
        self.assertEqual(self.doc.sub_value(obj, "FORM"), "JPG")
        self.assertEqual(self.doc.sub_value(obj, "FILE"), self.image.as_posix())
        self.assertEqual(self.doc.sub_value(obj, "TITL"), "Новое")
        self.assertEqual(len(self.doc.photo_lines("@I1@")), 3)

        self.assertTrue(self.doc.can_undo)
        self.doc.undo()
        self.assertEqual(len(self.doc.photo_lines("@I1@")), 2)

    def test_add_photo_rejects_missing_file(self) -> None:
        with self.assertRaises(GedcomError):
            self.doc.add_photo("@I1@", self.tmp / "nope.jpg")

    def test_add_photo_rejects_unsupported_format(self) -> None:
        text_file = self.tmp / "notes.txt"
        text_file.write_text("x", encoding="utf-8")
        with self.assertRaises(GedcomError):
            self.doc.add_photo("@I1@", text_file)

    def test_remove_photo_keeps_the_other_objects(self) -> None:
        self.assertTrue(self.doc.remove_photo("@I1@", 0))
        photos = self.doc.photo_lines("@I1@")
        self.assertEqual(len(photos), 1)
        self.assertEqual(self.doc.sub_value(photos[0], "TITL"), "Второе")

        self.assertFalse(self.doc.remove_photo("@I1@", 5))
        self.assertFalse(self.doc.remove_photo("@I404@", 0))

    def test_make_photo_primary_moves_object_first(self) -> None:
        self.assertTrue(self.doc.make_photo_primary("@I1@", 1))
        photos = self.doc.photo_lines("@I1@")
        self.assertEqual(len(photos), 2)
        self.assertEqual(self.doc.sub_value(photos[0], "TITL"), "Второе")
        # первое уже первое — правки нет
        self.assertFalse(self.doc.make_photo_primary("@I1@", 0))

    def test_make_photo_primary_survives_text_round_trip(self) -> None:
        self.doc.make_photo_primary("@I1@", 1)
        text = self.doc.to_text()
        self.assertLess(text.index("Второе"), text.index("Первое"))
        self.assertEqual(
            GedcomDocument.from_text(text).sub_value(
                GedcomDocument.from_text(text).photo_lines("@I1@")[0], "TITL"
            ),
            "Второе",
        )

    def test_find_parent_returns_owner_line(self) -> None:
        record = self.doc.record("@I1@")
        obj = self.doc.photo_lines("@I1@")[0]
        file_line = self.doc.sub(obj, "FILE")

        self.assertIs(self.doc.find_parent(obj), record)
        self.assertIs(self.doc.find_parent(file_line), obj)
        self.assertIsNone(self.doc.find_parent(record))


if __name__ == "__main__":
    unittest.main()

