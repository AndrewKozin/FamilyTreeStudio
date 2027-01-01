"""Headless GUI smoke test: окно, граф, презентация, темы, панель проблем.

Запускается в offscreen-режиме, на экране ничего не появляется.
Требует PySide6 и fastgedcom; иначе тест пропускается.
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

from familytree_studio.layouts import CARD_H, CARD_W  # noqa: E402

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
    _fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    if _fonts.is_dir():
        os.environ.setdefault("QT_QPA_FONTDIR", str(_fonts))

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "mini.ged"

try:
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QColor, QPixmap
    from PySide6.QtWidgets import QApplication

    HAS_QT = True
except Exception:  # noqa: BLE001
    HAS_QT = False
    QApplication = None  # type: ignore[assignment,misc]

try:
    import fastgedcom  # noqa: F401

    HAS_GEDCOM = True
except Exception:  # noqa: BLE001
    HAS_GEDCOM = False


@unittest.skipUnless(HAS_QT and HAS_GEDCOM, "нужны PySide6 и fastgedcom")
class UiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")

    def setUp(self) -> None:
        from familytree_studio.ui.main_window import MainWindow

        self.window = MainWindow(palette_name="dark")
        self.window.resize(1200, 800)
        self.window.show()
        self.app.processEvents()

    def tearDown(self) -> None:
        # Правки в тестах не должны открывать модальный диалог «сохранить?» при закрытии.
        if self.window.document is not None:
            self.window.document.mark_saved()
        self.window.close()
        self.app.processEvents()

    def _open_fixture(self) -> None:
        self.assertTrue(self.window.open_path(FIXTURE))
        self.app.processEvents()

    def test_opens_file_and_builds_graph(self) -> None:
        self._open_fixture()
        self.assertIsNotNone(self.window.model)
        self.assertEqual(self.window.document.individual_count, 8)
        self.assertGreater(self.window.graph.card_count, 0)
        self.assertEqual(self.window.graph.edge_count + 1, self.window.graph.card_count)

    def test_panel_preserves_patronymic(self) -> None:
        self._open_fixture()
        doc = self.window.document
        doc.set_name("@I1@", "Иван", "Тестов", "Иванович")
        self.window._refresh_all()
        panel = self.window.person_panel
        panel.notes.setPlainText("Заметка")
        panel._on_apply()
        self.assertEqual(doc.name_of("@I1@").raw, "Иван /Тестов/ Иванович")
        panel.surname.setText("Петров")
        panel._on_apply()
        self.assertEqual(doc.name_of("@I1@").raw, "Иван /Петров/ Иванович")

    def test_person_panel_is_bound(self) -> None:
        self._open_fixture()
        self.assertEqual(self.window.person_panel.current_ref(), self.window.focus_ref)
        self.assertEqual(self.window.person_panel.given.text(), "Иван")
        self.assertEqual(self.window.person_panel.surname.text(), "Тестов")

    def test_focus_switch_rebuilds_graph(self) -> None:
        self._open_fixture()
        self.window._set_focus("@I3@")
        self.app.processEvents()
        self.assertEqual(self.window.focus_ref, "@I3@")
        self.assertGreater(self.window.graph.card_count, 0)

    def test_presentation_hides_chrome(self) -> None:
        self._open_fixture()
        self.window.toggle_presentation(True)
        self.app.processEvents()
        self.assertFalse(self.window.menuBar().isVisible())
        self.assertFalse(self.window.toolbar.isVisible())
        self.assertFalse(self.window.left_dock.isVisible())
        self.assertFalse(self.window.right_dock.isVisible())

        self.window.toggle_presentation(False)
        self.app.processEvents()
        self.assertTrue(self.window.toolbar.isVisible())
        self.assertTrue(self.window.left_dock.isVisible())

    def test_theme_switch_keeps_graph(self) -> None:
        self._open_fixture()
        before = self.window.graph.card_count
        self.window.toggle_theme(True)
        self.app.processEvents()
        self.assertEqual(self.window.graph.card_count, before)
        self.assertEqual(self.window._colors.name, "light")

    def test_validation_fills_problem_panel(self) -> None:
        self._open_fixture()
        self.window.run_validation()
        self.app.processEvents()
        self.assertGreater(self.window.problem_list.count(), 0)

    def test_edit_is_undoable(self) -> None:
        self._open_fixture()
        document = self.window.document
        with document.edit("тест"):
            document.set_name("@I1@", "Пётр", "Тестов")
        self.assertEqual(document.display_name("@I1@"), "Пётр Тестов")

        self.window.undo()
        self.app.processEvents()
        self.assertEqual(self.window.document.display_name("@I1@"), "Иван Тестов")

    def test_kinship_buttons_reflect_data(self) -> None:
        self._open_fixture()
        self.window._set_focus("@I1@")  # оба родителя известны
        self.app.processEvents()
        self.assertFalse(self.window.person_panel.add_father_button.isEnabled())
        self.assertFalse(self.window.person_panel.add_mother_button.isEnabled())

        self.window._set_focus("@I7@")  # родителей нет
        self.app.processEvents()
        self.assertTrue(self.window.person_panel.add_father_button.isEnabled())
        self.assertTrue(self.window.person_panel.add_mother_button.isEnabled())

    def test_person_panel_photo_and_gallery_switch(self) -> None:
        self._open_fixture()
        self.window._set_focus("@I7@")  # OBJE без локального файла
        self.app.processEvents()
        gallery = self.window.photo_gallery
        self.assertEqual(gallery.count, 1)
        self.assertEqual(gallery.current_ref, "@I7@")
        self.assertTrue(self.window.person_panel.gallery_button.isEnabled())
        self.assertFalse(self.window.person_panel.photo.pixmap().isNull())
        self.assertFalse(gallery.list.isHidden())
        self.assertTrue(gallery.empty.isHidden())

        self.window._set_focus("@I1@")  # медиа нет вовсе
        self.app.processEvents()
        self.assertEqual(gallery.count, 0)
        self.assertFalse(self.window.person_panel.gallery_button.isEnabled())
        self.assertTrue(gallery.list.isHidden())
        self.assertFalse(gallery.empty.isHidden())

    def test_gallery_uses_local_photo_folder(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="fts-gui-photos-"))
        photo = tmp / "P777777_800_1038.png"
        try:
            pixmap = QPixmap(64, 64)
            pixmap.fill(QColor("#3366AA"))
            self.assertTrue(pixmap.save(str(photo), "PNG"))

            self.window.media_dirs = [tmp]
            self._open_fixture()
            self.window._set_focus("@I7@")
            self.app.processEvents()

            gallery = self.window.photo_gallery
            self.assertEqual(gallery.count, 1)
            self.assertFalse(gallery.list.item(0).icon().isNull())
            self.assertEqual(gallery.list.item(0).toolTip(), str(photo))
            self.assertFalse(self.window.person_panel.photo.pixmap().isNull())
        finally:
            self.window.media_dirs = []
            shutil.rmtree(tmp, ignore_errors=True)

    def test_avatar_opens_photo_viewer(self) -> None:
        self._open_fixture()
        self.window.graph.avatarClicked.emit("@I7@")
        self.app.processEvents()

        gallery = self.window.photo_gallery
        self.assertIs(self.window.right_tabs.currentWidget(), gallery)
        self.assertEqual(gallery.current_ref, "@I7@")
        viewer = gallery.viewer
        self.assertIsNotNone(viewer)
        self.assertTrue(viewer.isVisible())
        self.assertIsNotNone(viewer.current_photo())
        self.assertEqual(viewer.photo_count, 1)

    def test_card_avatar_hit_area(self) -> None:
        self._open_fixture()
        card = self.window.graph._cards.get("@I1@")
        self.assertIsNotNone(card)
        self.assertTrue(card._hit_avatar(QPointF(30.0, CARD_H / 2)))
        self.assertFalse(card._hit_avatar(QPointF(CARD_W - 8.0, 8.0)))

    def test_gallery_lists_all_obje_and_navigates(self) -> None:
        self._open_fixture()
        document = self.window.document
        record = document.record("@I7@")
        second = document.add_line(record, "OBJE")
        document.add_line(second, "FORM", "jpg")
        document.add_line(second, "FILE", "https://example.com/media/photo_i7b.jpg")

        self.window._set_focus("@I7@")
        self.app.processEvents()
        gallery = self.window.photo_gallery
        self.assertEqual(gallery.count, 2)

        gallery.open_viewer(0)
        self.app.processEvents()
        viewer = gallery.viewer
        self.assertEqual(viewer.index, 0)
        self.assertTrue(viewer.next_button.isEnabled())
        viewer.step(1)
        self.assertEqual(viewer.index, 1)
        self.assertFalse(viewer.next_button.isEnabled())
        viewer.close()

    def test_raw_editor_toggle_and_edit(self) -> None:
        self._open_fixture()
        raw = self.window.raw_editor
        self.assertFalse(self.window.raw_dock.isVisible())

        self.window.action_raw.trigger()
        self.app.processEvents()
        self.assertTrue(self.window.raw_dock.isVisible())
        self.assertTrue(self.window.action_raw.isChecked())
        self.assertEqual(raw.tree.topLevelItemCount(), self.window.document.record_count)
        self.assertEqual(raw.line_count, len(self.window.document.to_text().splitlines()))

        record = raw.record_item("@I1@")
        self.assertIsNotNone(record)
        birth_item = raw.sub_item(record, "BIRT")
        self.assertIsNotNone(birth_item)
        place_item = raw.sub_item(birth_item, "PLAC")
        self.assertIsNotNone(place_item)
        place_item.setText(1, "Казань")
        self.app.processEvents()

        self.assertEqual(self.window.document.event_place("@I1@", "BIRT"), "Казань")
        self.assertTrue(self.window.document.can_undo)
        self.window.undo()
        self.app.processEvents()
        self.assertEqual(
            self.window.document.event_place("@I1@", "BIRT"), "Москва, Россия"
        )

    def test_raw_editor_record_line_is_read_only(self) -> None:
        self._open_fixture()
        self.window.action_raw.trigger()
        self.app.processEvents()
        raw = self.window.raw_editor
        record = raw.record_item("@I1@")
        self.assertIsNotNone(record)
        self.assertFalse(bool(record.flags() & Qt.ItemFlag.ItemIsEditable))
        name_item = raw.sub_item(record, "NAME")
        self.assertIsNotNone(name_item)
        self.assertTrue(bool(name_item.flags() & Qt.ItemFlag.ItemIsEditable))

    def test_raw_dock_hidden_in_presentation(self) -> None:
        self._open_fixture()
        self.window.action_raw.trigger()
        self.app.processEvents()
        self.assertTrue(self.window.raw_dock.isVisible())

        self.window.toggle_presentation(True)
        self.app.processEvents()
        self.assertFalse(self.window.raw_dock.isVisible())

        self.window.toggle_presentation(False)
        self.app.processEvents()
        self.assertTrue(self.window.raw_dock.isVisible())

    def _temp_ged(self, name: str = "mini.ged") -> Path:
        folder = Path(tempfile.mkdtemp(prefix="FamilyTree Studio-ui-autosave-"))
        self.addCleanup(shutil.rmtree, folder, True)
        target = folder / name
        shutil.copy2(FIXTURE, target)
        return target

    def test_autosave_writes_recovery_file(self) -> None:
        path = self._temp_ged()
        self.assertTrue(self.window.open_path(path))
        self.app.processEvents()
        self.assertTrue(self.window.autosave_timer.isActive())

        with self.window.document.edit("test"):
            self.window.document.set_note("@I2@", "Автосохранение")
        target = self.window.run_autosave()

        self.assertIsNotNone(target)
        self.assertTrue(target.is_file())
        self.assertEqual(target.name, "mini.autosave.ged")
        self.assertTrue(self.window.document.dirty)  # автосохранение ≠ сохранение
        self.assertIn("Автосохранено:", self.window.autosave_label.text())
        self.assertEqual(self.window.autosave_label.toolTip(), str(target))

    def test_autosave_skips_clean_document(self) -> None:
        path = self._temp_ged()
        self.assertTrue(self.window.open_path(path))
        self.app.processEvents()
        self.assertIsNone(self.window.run_autosave())
        self.assertFalse((path.parent / "mini.autosave.ged").exists())

    def test_autosave_toggle_and_interval(self) -> None:
        path = self._temp_ged()
        self.assertTrue(self.window.open_path(path))
        self.app.processEvents()

        enabled_before = self.window.autosave_enabled
        minutes_before = self.window.autosave_minutes
        self.addCleanup(self.window.set_autosave_enabled, enabled_before)
        self.addCleanup(self.window.set_autosave_interval, minutes_before)

        self.window.set_autosave_enabled(False)
        self.assertFalse(self.window.autosave_timer.isActive())
        self.assertFalse(self.window.action_autosave.isChecked())
        self.assertIn("выкл", self.window.autosave_label.text())

        self.window.set_autosave_enabled(True)
        self.assertTrue(self.window.autosave_timer.isActive())

        self.window.set_autosave_interval(2)
        self.assertEqual(self.window.autosave_timer.interval(), 120_000)
        self.assertIn("2 мин", self.window.autosave_label.text())

        self.window.action_autosave.trigger()
        self.assertFalse(self.window.autosave_enabled)
        self.assertFalse(self.window.autosave_timer.isActive())

    def test_open_recovers_from_autosave(self) -> None:
        from PySide6.QtWidgets import QMessageBox

        path = self._temp_ged()
        self.assertTrue(self.window.open_path(path))
        self.app.processEvents()

        with self.window.document.edit("test"):
            self.window.document.set_note("@I2@", "Восстановленная заметка")
        target = self.window.run_autosave()
        self.assertIsNotNone(target)
        self.window.document.mark_saved()  # чтобы не спрашивали про сохранение

        original_question = QMessageBox.question
        try:
            QMessageBox.question = lambda *args, **kwargs: QMessageBox.StandardButton.Yes
            self.assertTrue(self.window.open_path(path))
        finally:
            QMessageBox.question = original_question
        self.app.processEvents()

        self.assertEqual(self.window.document.path, path)
        self.assertTrue(self.window.document.dirty)
        self.assertIn("Восстановленная заметка", self.window.document.note_text("@I2@"))
        self.assertIn("Восстановлено", self.window.status_label.text())

    def test_problem_panel_offers_no_unsafe_fixes(self) -> None:
        self._open_fixture()
        self.window.run_validation()
        self.app.processEvents()
        # В фикстуре нет безопасных исправлений: F3 «только с детьми», @I7@ без роли.
        self.assertEqual(self.window.repairs, [])
        self.assertFalse(self.window.repair_button.isEnabled())
        self.assertIn("(0)", self.window.repair_button.text())

    def test_problem_panel_repairs_dangling_pointer(self) -> None:
        path = self._temp_ged()
        text = path.read_text(encoding="utf-8").replace("1 FAMS @F1@", "1 FAMS @F99@", 1)
        path.write_text(text, encoding="utf-8")

        self.assertTrue(self.window.open_path(path))
        self.window.run_validation()
        self.app.processEvents()

        self.assertEqual(len(self.window.repairs), 1)
        self.assertTrue(self.window.repair_button.isEnabled())
        self.assertIn("(1)", self.window.repair_button.text())

        self.window.apply_all_repairs()
        self.app.processEvents()

        self.assertNotIn("@F99@", self.window.document.to_text())
        self.assertNotIn("DANGLING_REF", {issue.code for issue in self.window.issues})
        self.assertFalse(self.window.repair_button.isEnabled())
        self.assertIn("Исправлено", self.window.status_label.text())

        self.window.undo()
        self.app.processEvents()
        self.assertIn("@F99@", self.window.document.to_text())

    def test_problem_row_double_click_applies_single_fix(self) -> None:
        path = self._temp_ged()
        text = path.read_text(encoding="utf-8").replace(
            "1 FAMC @F1@\n1 FAMS @F4@", "1 FAMS @F4@"
        )
        path.write_text(text, encoding="utf-8")

        self.assertTrue(self.window.open_path(path))
        self.window.run_validation()
        self.app.processEvents()

        row = None
        for index in range(self.window.problem_list.count()):
            item = self.window.problem_list.item(index)
            if item.data(Qt.ItemDataRole.UserRole + 1):
                row = item
                break
        self.assertIsNotNone(row)
        self.assertIn("→", row.text())

        self.window._on_problem_double_clicked(row)
        self.app.processEvents()
        self.assertTrue(self.window.document.has_pointer(self.window.document.record("@I3@"), "FAMC", "@F1@"))

    def test_toolbar_icons_are_loaded(self) -> None:
        self.assertFalse(self.window.action_open.icon().isNull())
        self.assertFalse(self.window.action_save.icon().isNull())
        self.assertFalse(self.window.action_fit.icon().isNull())
        self.assertFalse(self.window.action_gallery.icon().isNull())


    # -- readability of the raw editor ------------------------------------

    def test_raw_editor_dock_is_tall_and_readable(self) -> None:
        self._open_fixture()
        self.window.action_raw.trigger()
        self.app.processEvents()

        raw = self.window.raw_editor
        self.assertGreaterEqual(self.window.raw_dock.height(), 260)
        font = raw.tree.font()
        self.assertTrue(
            font.pointSizeF() >= 10.0 or font.pixelSize() >= 14,
            f"шрифт {font.family()}: {font.pointSizeF()} pt / {font.pixelSize()} px",
        )
        self.assertIn("Строка", raw.edit_label.text())  # поле правки подписано

        record = raw.record_item("@I1@")
        name_item = raw.sub_item(record, "NAME")
        raw.tree.setCurrentItem(name_item)
        self.app.processEvents()

        self.assertIs(raw.current_line(), name_item.data(0, Qt.ItemDataRole.UserRole))
        self.assertEqual(raw.payload_edit.text(), "Иван /Тестов/")
        self.assertIn("1 NAME", raw.edit_label.text())
        self.assertTrue(raw.apply_button.isEnabled())

    def test_raw_editor_record_line_is_read_only_in_value_field(self) -> None:
        self._open_fixture()
        self.window.action_raw.trigger()
        self.app.processEvents()

        raw = self.window.raw_editor
        raw.tree.setCurrentItem(raw.record_item("@I1@"))
        self.app.processEvents()

        self.assertTrue(raw.payload_edit.isReadOnly())
        self.assertFalse(raw.apply_button.isEnabled())
        self.assertFalse(raw.remove_button.isEnabled())

    def test_raw_editor_value_field_changes_payload(self) -> None:
        self._open_fixture()
        self.window.action_raw.trigger()
        self.app.processEvents()

        raw = self.window.raw_editor
        record = raw.record_item("@I1@")
        place_item = raw.sub_item(raw.sub_item(record, "BIRT"), "PLAC")
        raw.tree.setCurrentItem(place_item)
        self.app.processEvents()

        raw.payload_edit.setText("Казань")
        self.assertTrue(raw.apply_edit())
        self.app.processEvents()

        self.assertEqual(self.window.document.event_place("@I1@", "BIRT"), "Казань")
        # дерево перестроилось, но выбор остался на той же строке
        self.assertEqual(raw.payload_edit.text(), "Казань")

        self.window.undo()
        self.app.processEvents()
        self.assertEqual(self.window.document.event_place("@I1@", "BIRT"), "Москва, Россия")

    def test_raw_editor_adds_and_removes_line(self) -> None:
        self._open_fixture()
        self.window.action_raw.trigger()
        self.app.processEvents()

        raw = self.window.raw_editor
        record_item = raw.record_item("@I1@")
        record_line = record_item.data(0, Qt.ItemDataRole.UserRole)

        self.assertTrue(self.window.add_raw_line(record_line, "nick", "Ваня"))
        self.app.processEvents()
        self.assertIn("1 NICK Ваня", self.window.document.to_text())

        new_line = record_line.sub_lines[-1]
        self.assertEqual(new_line.tag, "NICK")
        self.assertTrue(self.window.remove_raw_line(new_line))
        self.app.processEvents()
        self.assertNotIn("Ваня", self.window.document.to_text())

        self.assertFalse(self.window.remove_raw_line(record_line))  # запись не удаляем


    # -- photo gallery management -----------------------------------------

    def test_gallery_adds_removes_and_promotes_photos(self) -> None:
        path = self._temp_ged()
        images = []
        for name in ("first.jpg", "second.png"):
            image = path.parent / name
            image.write_bytes(b"fake-image")
            images.append(image)

        self.assertTrue(self.window.open_path(path))
        self.app.processEvents()
        self.window.show_gallery("@I1@")
        gallery = self.window.photo_gallery

        self.assertEqual(self.window.add_photos_to("@I1@", images), 2)
        self.app.processEvents()
        self.assertEqual(gallery.count, 2)
        self.assertIn("first.jpg", self.window.document.to_text())
        self.assertIn("second.png", self.window.document.to_text())

        self.assertTrue(self.window.set_primary_photo(1, "@I1@"))
        self.app.processEvents()
        self.assertTrue(
            self.window.document.sub_value(
                self.window.document.photo_lines("@I1@")[0], "FILE"
            ).endswith("second.png")
        )

        self.assertTrue(self.window.remove_photo(0, "@I1@", confirm=False))
        self.app.processEvents()
        self.assertEqual(gallery.count, 1)

        self.window.undo()
        self.app.processEvents()
        self.assertEqual(gallery.count, 2)

    def test_gallery_buttons_follow_selection(self) -> None:
        self._open_fixture()
        self.window.show_gallery("@I7@")  # у персоны одно фото (только URL)
        self.app.processEvents()

        gallery = self.window.photo_gallery
        self.assertEqual(gallery.count, 1)
        self.assertTrue(gallery.add_button.isEnabled())
        self.assertFalse(gallery.remove_button.isEnabled())

        gallery.list.setCurrentRow(0)
        self.app.processEvents()
        self.assertTrue(gallery.remove_button.isEnabled())
        self.assertFalse(gallery.primary_button.isEnabled())  # одно фото — уже главное
        self.assertFalse(gallery.reveal_button.isEnabled())  # локальной копии нет

    def test_gallery_actions_target_the_shown_person(self) -> None:
        path = self._temp_ged()
        image = path.parent / "shown.jpg"
        image.write_bytes(b"fake-image")
        self.assertTrue(self.window.open_path(path))
        self.app.processEvents()

        self.window.show_gallery("@I2@")  # галерея не фокусной персоны
        self.assertNotEqual(self.window.focus_ref, "@I2@")
        self.assertEqual(self.window._gallery_ref(), "@I2@")

        self.assertEqual(self.window.add_photos_to("@I2@", [image]), 1)
        self.app.processEvents()
        self.assertIn("shown.jpg", self.window.document.to_text())

        # без явного ref действие применяется к персоне открытой галереи
        self.assertTrue(self.window.remove_photo(0, confirm=False))
        self.app.processEvents()
        self.assertEqual(self.window.document.photo_lines("@I2@"), [])

    # -- layout -----------------------------------------------------------

    def test_person_form_scrolls_inside_the_tab(self) -> None:
        """Панель персоны — жёсткая форма ~720 px; она больше не диктует
        минимальную высоту окна, а прокручивается внутри вкладки."""
        self._open_fixture()
        area = self.window.person_scroll_area
        self.assertIs(area.widget(), self.window.person_panel)
        self.assertTrue(area.widgetResizable())
        self.assertIs(self.window.right_tabs.widget(0), area)

    def test_window_fits_a_laptop_screen(self) -> None:
        """Регресс: панель персоны без прокрутки делала минимальную высоту окна
        1201 px — на экране 900 px низ окна уезжал за край."""
        self._open_fixture()
        self.assertLess(self.window.minimumSizeHint().height(), 900)

    def test_bottom_dock_separator_can_move(self) -> None:
        """Регресс: при минимальной высоте окна 1201 px у нижнего сепаратора
        был нулевой ход — GEDCOM-док не двигался мышью ни вверх, ни вниз."""
        self._open_fixture()
        self.window.toggle_raw_editor(True)
        self.app.processEvents()

        dock = self.window.raw_dock
        start = dock.height()

        self.window.resizeDocks([dock], [start + 90], Qt.Orientation.Vertical)
        self.app.processEvents()
        grown = dock.height()
        self.assertGreater(grown, start)

        self.window.resizeDocks([dock], [start], Qt.Orientation.Vertical)
        self.app.processEvents()
        self.assertLess(dock.height(), grown)

    # -- language switch --------------------------------------------------

    def test_language_switch_relabels_ui_without_restart(self) -> None:
        self._open_fixture()
        original = self.window.language
        self.addCleanup(self.window._switch_language, original)

        self.window._switch_language("en")
        self.app.processEvents()

        self.assertEqual(self.window.language, "en")
        self.assertEqual(self.window.menu_file.title(), "File")
        self.assertEqual(self.window.menu_view.title(), "View")
        self.assertEqual(self.window.right_tabs.tabText(0), "Person")
        self.assertEqual(self.window.person_panel.apply_button.text(), "Apply")
        self.assertEqual(self.window.raw_editor.expand_button.text(), "Expand all")
        self.assertEqual(self.window.photo_gallery.add_button.text(), "Add photo…")
        self.assertEqual(self.window.action_raw.text(), "Raw GEDCOM editor")
        self.assertIn("Interface language", self.window.status_label.text())

        self.window._switch_language("ru")
        self.app.processEvents()
        self.assertEqual(self.window.menu_file.title(), "Файл")
        self.assertEqual(self.window.person_panel.apply_button.text(), "Применить")


if __name__ == "__main__":
    unittest.main()
