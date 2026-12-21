"""Right-hand editor for the selected person."""

from __future__ import annotations

from typing import Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..core.document import GedcomDocument
from ..core.media import PersonPhoto
from .photo_gallery import ClickableLabel, thumbnail_pixmap
from .theme import DARK, Palette

__all__ = ["PersonPanel"]

class PersonPanel(QWidget):
    """Form bound to a single ``INDI`` record."""

    applyRequested = Signal(dict)
    focusRequested = Signal(str)
    addRelativeRequested = Signal(str, str)
    deleteRequested = Signal(str)
    galleryRequested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._document: GedcomDocument | None = None
        self._ref: str = ""
        self._photos: list[PersonPhoto] = []
        self._palette: Palette = DARK
        self._current_initials: str = ""
        self._labels: dict[str, QLabel] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        self.title = QLabel(self.tr("Персона не выбрана"))
        self.title.setProperty("role", "title")
        self.title.setWordWrap(True)

        self.relations = QLabel("")
        self.relations.setProperty("role", "dim")
        self.relations.setWordWrap(True)

        self.photo = ClickableLabel()
        self.photo.setFixedSize(96, 96)
        self.photo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.photo.setProperty("role", "photo")
        self.photo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.photo.setToolTip(self.tr("Открыть галерею фото"))
        self.photo.clicked.connect(self._on_gallery)

        header = QHBoxLayout()
        header.setSpacing(10)
        header.addWidget(self.photo, 0, Qt.AlignmentFlag.AlignTop)
        info = QVBoxLayout()
        info.setSpacing(4)
        info.addWidget(self.title)
        info.addWidget(self.relations)
        info.addStretch(1)
        header.addLayout(info, 1)
        layout.addLayout(header)

        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Plain)
        layout.addWidget(line)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(6)

        self.given = QLineEdit()
        self.surname = QLineEdit()
        self.sex = QComboBox()
        self.sex.addItem(self.tr("не указан"), "")
        self.sex.addItem(self.tr("мужской"), "M")
        self.sex.addItem(self.tr("женский"), "F")
        self.sex.addItem(self.tr("неизвестно"), "U")

        self.birth_date = QLineEdit()
        self.birth_date.setToolTip(self.tr("Формат GEDCOM: 8 JUL 1967, JUL 1967, ABT 1850, BET 1850 AND 1860"))
        self.birth_place = QLineEdit()
        self.death_date = QLineEdit()
        self.death_date.setToolTip(self.tr("Формат GEDCOM: 8 JUL 1967, 1967, BEF 1900"))
        self.death_place = QLineEdit()
        self.notes = QPlainTextEdit()
        self.notes.setFixedHeight(96)

        form.addRow(self._label("given", self.tr("Имя")), self.given)
        form.addRow(self._label("surname", self.tr("Фамилия")), self.surname)
        form.addRow(self._label("sex", self.tr("Пол")), self.sex)
        form.addRow(self._label("birth", self.tr("Рождение")), self.birth_date)
        form.addRow(self._label("birth_place", self.tr("Место")), self.birth_place)
        form.addRow(self._label("death", self.tr("Смерть")), self.death_date)
        form.addRow(self._label("death_place", self.tr("Место")), self.death_place)
        form.addRow(self._label("note", self.tr("Заметка")), self.notes)
        layout.addLayout(form)

        self.apply_button = QPushButton(self.tr("Применить"))
        self.apply_button.setDefault(True)
        self.apply_button.clicked.connect(self._on_apply)
        layout.addWidget(self.apply_button)

        self.focus_button = QPushButton(self.tr("Сделать фокусом графа"))
        self.focus_button.clicked.connect(self._on_focus)
        layout.addWidget(self.focus_button)

        self.gallery_button = QPushButton(self.tr("Галерея фото"))
        self.gallery_button.clicked.connect(self._on_gallery)
        layout.addWidget(self.gallery_button)

        relatives_label = QLabel(self.tr("Родство"))
        relatives_label.setProperty("role", "dim")
        self.relatives_label = relatives_label
        layout.addWidget(relatives_label)

        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(6)
        self.add_father_button = self._relation_button(self.tr("+ Отец"), "father")
        self.add_mother_button = self._relation_button(self.tr("+ Мать"), "mother")
        self.add_spouse_button = self._relation_button(self.tr("+ Супруг(а)"), "spouse")
        self.add_child_button = self._relation_button(self.tr("+ Ребёнок"), "child")
        grid.addWidget(self.add_father_button, 0, 0)
        grid.addWidget(self.add_mother_button, 0, 1)
        grid.addWidget(self.add_spouse_button, 1, 0)
        grid.addWidget(self.add_child_button, 1, 1)
        layout.addLayout(grid)

        self.delete_button = QPushButton(self.tr("Удалить персону…"))
        self.delete_button.clicked.connect(self._on_delete)
        layout.addWidget(self.delete_button)

        layout.addStretch(1)
        self.set_enabled(False)
        self._sync_photo()

    def _relation_button(self, text: str, kind: str) -> QPushButton:
        button = QPushButton(text)
        button.clicked.connect(lambda _checked=False, k=kind: self._on_add_relative(k))
        return button

    def _label(self, key: str, text: str) -> QLabel:
        """Form label kept for :meth:`retranslate`."""
        label = QLabel(text)
        self._labels[key] = label
        return label

    def retranslate(self) -> None:
        """Re-apply every UI string (language switch without a restart)."""
        labels = {
            "given": self.tr("Имя"),
            "surname": self.tr("Фамилия"),
            "sex": self.tr("Пол"),
            "birth": self.tr("Рождение"),
            "birth_place": self.tr("Место"),
            "death": self.tr("Смерть"),
            "death_place": self.tr("Место"),
            "note": self.tr("Заметка"),
        }
        for key, label in self._labels.items():
            label.setText(labels.get(key, ""))

        self.sex.setItemText(0, self.tr("не указан"))
        self.sex.setItemText(1, self.tr("мужской"))
        self.sex.setItemText(2, self.tr("женский"))
        self.sex.setItemText(3, self.tr("неизвестно"))

        self.birth_date.setToolTip(
            self.tr("Формат GEDCOM: 8 JUL 1967, JUL 1967, ABT 1850, BET 1850 AND 1860")
        )
        self.death_date.setToolTip(self.tr("Формат GEDCOM: 8 JUL 1967, 1967, BEF 1900"))
        self.photo.setToolTip(self.tr("Открыть галерею фото"))
        self.apply_button.setText(self.tr("Применить"))
        self.focus_button.setText(self.tr("Сделать фокусом графа"))
        self.relatives_label.setText(self.tr("Родство"))
        self.add_father_button.setText(self.tr("+ Отец"))
        self.add_mother_button.setText(self.tr("+ Мать"))
        self.add_spouse_button.setText(self.tr("+ Супруг(а)"))
        self.add_child_button.setText(self.tr("+ Ребёнок"))
        self.delete_button.setText(self.tr("Удалить персону…"))
        self.refresh()

    # ------------------------------------------------------------------ api

    def set_enabled(self, enabled: bool) -> None:
        for widget in (
            self.given,
            self.surname,
            self.sex,
            self.birth_date,
            self.birth_place,
            self.death_date,
            self.death_place,
            self.notes,
            self.apply_button,
            self.focus_button,
            self.gallery_button,
            self.photo,
            self.add_father_button,
            self.add_mother_button,
            self.add_spouse_button,
            self.add_child_button,
            self.delete_button,
        ):
            widget.setEnabled(enabled)

    def current_ref(self) -> str:
        return self._ref

    def set_person(
        self,
        document: GedcomDocument | None,
        ref: str,
        photos: Sequence[PersonPhoto] | None = None,
    ) -> None:
        self._document = document
        self._ref = ref or ""
        self._photos = list(photos or [])
        self.refresh()

    def set_palette(self, palette: Palette) -> None:
        """Re-render the thumbnail with the colours of the active theme."""
        self._palette = palette
        self._sync_photo()

    def _sync_photo(self) -> None:
        """Thumbnail of the first available photo plus the gallery button state."""
        count = len(self._photos)
        self.gallery_button.setText(
            self.tr("Галерея фото ({count})").format(count=count)
        )
        self.gallery_button.setEnabled(bool(self._ref) and count > 0)

        first = next((photo for photo in self._photos if photo.available), None)
        path = first.path if first is not None else None
        self.photo.setPixmap(
            thumbnail_pixmap(path, 96, self._palette, self._current_initials)
        )
        if first is not None and first.path is not None:
            self.photo.setToolTip(str(first.path))
        elif self._photos:
            self.photo.setToolTip(
                self.tr(
                    "Фото не найдено локально — подключите папку: "
                    "«Файл → Папка с фотографиями…»"
                )
            )
        else:
            self.photo.setToolTip(self.tr("Открыть галерею фото"))

    def refresh(self) -> None:
        document = self._document
        ref = self._ref
        if document is None or not ref or document.record(ref) is None:
            self.title.setText(self.tr("Персона не выбрана"))
            self.relations.setText("")
            self._current_initials = ""
            self.set_enabled(False)
            self._sync_photo()
            return

        self.set_enabled(True)
        name = document.name_of(ref)
        self._current_initials = name.initials
        self.title.setText(name.display or ref)
        self.given.setText(name.given)
        self.surname.setText(name.surname)

        sex = document.sex_of(ref)
        index = self.sex.findData(sex)
        self.sex.setCurrentIndex(max(0, index))

        self.birth_date.setText(document.event_date(ref, "BIRT"))
        self.birth_place.setText(document.event_place(ref, "BIRT"))
        self.death_date.setText(document.event_date(ref, "DEAT"))
        self.death_place.setText(document.event_place(ref, "DEAT"))
        self.notes.setPlainText(document.note_text(ref))

        father, mother = document.parents(ref)
        self.add_father_button.setEnabled(not father)
        self.add_mother_button.setEnabled(not mother)
        parts = []
        if father:
            parts.append(self.tr("отец: {name}").format(name=document.display_name(father)))
        if mother:
            parts.append(self.tr("мать: {name}").format(name=document.display_name(mother)))
        spouses = document.spouses(ref)
        if spouses:
            parts.append(
                self.tr("супруг(и): {names}").format(
                    names=", ".join(document.display_name(spouse) for spouse in spouses)
                )
            )
        children = document.children(ref)
        if children:
            parts.append(self.tr("детей: {count}").format(count=len(children)))
        parts.append(f"GEDCOM: {ref}")
        self.relations.setText(" · ".join(parts))
        self._sync_photo()

    # --------------------------------------------------------------- events

    def _on_apply(self) -> None:
        if not self._ref:
            return
        self.applyRequested.emit(
            {
                "ref": self._ref,
                "given": self.given.text().strip(),
                "surname": self.surname.text().strip(),
                "sex": self.sex.currentData() or "",
                "birth_date": self.birth_date.text().strip(),
                "birth_place": self.birth_place.text().strip(),
                "death_date": self.death_date.text().strip(),
                "death_place": self.death_place.text().strip(),
                "note": self.notes.toPlainText(),
            }
        )

    def _on_focus(self) -> None:
        if self._ref:
            self.focusRequested.emit(self._ref)

    def _on_gallery(self) -> None:
        if self._ref:
            self.galleryRequested.emit(self._ref)

    def _on_add_relative(self, kind: str) -> None:
        if self._ref:
            self.addRelativeRequested.emit(kind, self._ref)

    def _on_delete(self) -> None:
        if self._ref:
            self.deleteRequested.emit(self._ref)
