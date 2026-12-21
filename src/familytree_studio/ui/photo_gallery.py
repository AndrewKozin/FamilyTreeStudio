"""Photo gallery and full-size viewer for one person (offline-first).

The gallery never touches the network: it shows whatever
:func:`familytree_studio.core.media.person_photos` resolved (download cache,
a local path from ``FILE`` or the MyHeritage photo folder). Photos that are
not available offline stay visible as placeholders with a hint where to
connect the folder, so the UI never silently loses a ``OBJE`` entry.
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..core.media import PersonPhoto
from .theme import DARK, Palette

__all__ = [
    "ClickableLabel",
    "PhotoGallery",
    "PhotoViewer",
    "thumbnail_pixmap",
    "THUMB_SIZE",
]

THUMB_SIZE = 132
_CORNER = 10.0


class ClickableLabel(QLabel):
    """``QLabel`` that emits :attr:`clicked` on a left mouse press."""

    clicked = Signal()

    def mousePressEvent(self, event) -> None:  # noqa: ANN001
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


def _paint_photo_glyph(
    painter: QPainter, size: int, palette: Palette, initials: str
) -> None:
    """Draw a camera glyph, or the person's initials when they are known."""
    color = QColor(palette.text_dim)
    if initials:
        font = QFont()
        font.setPointSizeF(max(9.0, size * 0.24))
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(color)
        painter.drawText(
            QRectF(0.0, 0.0, size, size),
            int(Qt.AlignmentFlag.AlignCenter),
            initials[:2],
        )
        return

    pen = QPen(color, max(1.2, size / 54.0))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(
        QRectF(size * 0.20, size * 0.33, size * 0.60, size * 0.37),
        size * 0.08,
        size * 0.08,
    )
    radius = size * 0.105
    painter.drawEllipse(QPointF(size * 0.50, size * 0.515), radius, radius)
    painter.drawLine(QPointF(size * 0.35, size * 0.31), QPointF(size * 0.41, size * 0.25))
    painter.drawLine(QPointF(size * 0.41, size * 0.25), QPointF(size * 0.59, size * 0.25))
    painter.drawLine(QPointF(size * 0.59, size * 0.25), QPointF(size * 0.65, size * 0.31))


def thumbnail_pixmap(
    path: Path | str | None,
    size: int = THUMB_SIZE,
    palette: Palette = DARK,
    initials: str = "",
) -> QPixmap:
    """Square rounded thumbnail of ``path``, or a generated placeholder."""
    canvas = QPixmap(size, size)
    canvas.fill(Qt.GlobalColor.transparent)

    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    clip = QPainterPath()
    clip.addRoundedRect(
        QRectF(1.0, 1.0, float(size - 2), float(size - 2)), _CORNER, _CORNER
    )
    painter.setClipPath(clip)

    source = QPixmap(str(path)) if path else QPixmap()
    if source.isNull():
        painter.fillPath(clip, QColor(palette.card))
        _paint_photo_glyph(painter, size, palette, initials)
    else:
        scaled = source.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        painter.drawPixmap(
            int((size - scaled.width()) / 2),
            int((size - scaled.height()) / 2),
            scaled,
        )

    painter.setClipping(False)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(palette.stroke), 1.0))
    painter.drawPath(clip)
    painter.end()
    return canvas


class PhotoViewer(QDialog):
    """Large photo with navigation and zoom; never downloads anything."""

    def __init__(
        self,
        photos: Sequence[PersonPhoto],
        index: int = 0,
        palette: Palette = DARK,
        owner_name: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._photos: list[PersonPhoto] = []
        self._index = 0
        self._palette = palette
        self._owner_name = owner_name
        self._zoom = 1.0

        self.setModal(False)
        self.setSizeGripEnabled(True)
        self.resize(920, 720)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        self.caption = QLabel("")
        self.caption.setProperty("role", "dim")
        self.caption.setWordWrap(True)
        layout.addWidget(self.caption)

        self.image = QLabel("")
        self.image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image.setWordWrap(True)
        self.image.setMinimumSize(QSize(320, 240))
        self.image.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        layout.addWidget(self.image, 1)

        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        self.prev_button = QPushButton(self.tr("Назад"))
        self.next_button = QPushButton(self.tr("Далее"))
        self.zoom_in_button = QPushButton(self.tr("Приблизить"))
        self.zoom_out_button = QPushButton(self.tr("Отдалить"))
        self.fit_button = QPushButton(self.tr("Вписать"))
        self.open_button = QPushButton(self.tr("Открыть файл"))
        self.close_button = QPushButton(self.tr("Закрыть"))
        for button in (
            self.prev_button,
            self.next_button,
            self.zoom_in_button,
            self.zoom_out_button,
            self.fit_button,
            self.open_button,
        ):
            buttons.addWidget(button)
        buttons.addStretch(1)
        buttons.addWidget(self.close_button)
        layout.addLayout(buttons)

        self.prev_button.clicked.connect(lambda: self.step(-1))
        self.next_button.clicked.connect(lambda: self.step(1))
        self.zoom_in_button.clicked.connect(lambda: self.zoom_by(1.25))
        self.zoom_out_button.clicked.connect(lambda: self.zoom_by(1 / 1.25))
        self.fit_button.clicked.connect(self.fit)
        self.open_button.clicked.connect(self.open_external)
        self.close_button.clicked.connect(self.close)

        self.set_photos(photos, index, owner_name)

    # ------------------------------------------------------------------ api

    @property
    def index(self) -> int:
        return self._index

    @property
    def photo_count(self) -> int:
        return len(self._photos)

    def current_photo(self) -> PersonPhoto | None:
        if 0 <= self._index < len(self._photos):
            return self._photos[self._index]
        return None

    def set_photos(
        self,
        photos: Sequence[PersonPhoto],
        index: int = 0,
        owner_name: str = "",
    ) -> None:
        self._photos = list(photos)
        self._owner_name = owner_name
        self._zoom = 1.0
        self._index = max(0, min(index, len(self._photos) - 1))
        self._render()

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self._render()

    def step(self, delta: int) -> None:
        target = max(0, min(self._index + delta, len(self._photos) - 1))
        if target == self._index:
            return
        self._index = target
        self._zoom = 1.0
        self._render()

    def zoom_by(self, factor: float) -> None:
        self._zoom = min(4.0, max(1.0, self._zoom * factor))
        self._render()

    def fit(self) -> None:
        self._zoom = 1.0
        self._render()

    def open_external(self) -> None:
        photo = self.current_photo()
        if photo is not None and photo.available and photo.path is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(photo.path)))

    def retranslate(self) -> None:
        """Re-apply button texts and the caption after a language switch."""
        self.prev_button.setText(self.tr("Назад"))
        self.next_button.setText(self.tr("Далее"))
        self.zoom_in_button.setText(self.tr("Приблизить"))
        self.zoom_out_button.setText(self.tr("Отдалить"))
        self.fit_button.setText(self.tr("Вписать"))
        self.open_button.setText(self.tr("Открыть файл"))
        self.close_button.setText(self.tr("Закрыть"))
        self._render()

    # --------------------------------------------------------------- render

    def _render(self) -> None:
        title = self.tr("Просмотр фото")
        self.setWindowTitle(f"{self._owner_name} — {title}" if self._owner_name else title)

        photo = self.current_photo()
        total = len(self._photos)
        self.prev_button.setEnabled(self._index > 0)
        self.next_button.setEnabled(self._index + 1 < total)

        if photo is None:
            self.caption.setText("")
            self.image.setPixmap(QPixmap())
            self.image.setText(self.tr("Нет фотографий"))
            self.zoom_in_button.setEnabled(False)
            self.zoom_out_button.setEnabled(False)
            self.fit_button.setEnabled(False)
            self.open_button.setEnabled(False)
            return

        counter = self.tr("{index} из {total}").format(index=self._index + 1, total=total)
        self.caption.setText(f"{counter} · {photo.caption}" if photo.caption else counter)

        available = photo.available and photo.path is not None
        self.zoom_in_button.setEnabled(available)
        self.zoom_out_button.setEnabled(available)
        self.fit_button.setEnabled(available)
        self.open_button.setEnabled(available)

        source = QPixmap(str(photo.path)) if available else QPixmap()
        if source.isNull():
            self.image.setPixmap(QPixmap())
            self.image.setText(
                self.tr(
                    "Нет локальной копии фото.\n"
                    "Подключите папку: «Файл → Папка с фотографиями…»"
                )
            )
            return

        self.image.setText("")
        area = self.image.size()
        target = QSize(
            max(160, int(area.width() * self._zoom)),
            max(120, int(area.height() * self._zoom)),
        )
        self.image.setPixmap(
            source.scaled(
                target,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def resizeEvent(self, event) -> None:  # noqa: ANN001
        super().resizeEvent(event)
        self._render()

    def keyPressEvent(self, event) -> None:  # noqa: ANN001
        key = event.key()
        if key == Qt.Key.Key_Left:
            self.step(-1)
            event.accept()
            return
        if key == Qt.Key.Key_Right:
            self.step(1)
            event.accept()
            return
        super().keyPressEvent(event)


class PhotoGallery(QWidget):
    """Thumbnail grid for one person; double click opens the full-size viewer.

    Add / remove / make-primary only emit signals: the document is edited by
    :class:`MainWindow` inside ``document.edit()``, so a photo change is one
    undo step and unknown GEDCOM lines stay untouched.
    """

    photoActivated = Signal(int)
    addRequested = Signal()
    removeRequested = Signal(int)
    primaryRequested = Signal(int)
    revealRequested = Signal(int)

    def __init__(self, palette: Palette = DARK, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self._photos: list[PersonPhoto] = []
        self._ref = ""
        self._name = ""
        self._viewer: PhotoViewer | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        self.hint = QLabel(
            self.tr(
                "Двойной клик по миниатюре — открыть фото; кнопки ниже — добавить, "
                "удалить и выбрать главное"
            )
        )
        self.hint.setProperty("role", "dim")
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)

        self.list = QListWidget()
        self.list.setObjectName("photo_gallery_list")
        self.list.setViewMode(QListWidget.ViewMode.IconMode)
        self.list.setIconSize(QSize(THUMB_SIZE, THUMB_SIZE))
        self.list.setGridSize(QSize(THUMB_SIZE + 26, THUMB_SIZE + 42))
        self.list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.list.setMovement(QListWidget.Movement.Static)
        self.list.setUniformItemSizes(True)
        self.list.setSpacing(4)
        self.list.setWordWrap(True)
        self.list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._show_context_menu)
        self.list.itemDoubleClicked.connect(self._on_item_activated)
        self.list.itemActivated.connect(self._on_item_activated)
        self.list.itemSelectionChanged.connect(self._update_buttons)
        layout.addWidget(self.list, 1)

        self.empty = QLabel(self.tr("У персоны нет фотографий"))
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        self.empty.setProperty("role", "dim")
        layout.addWidget(self.empty, 1)

        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.add_button = QPushButton(self.tr("Добавить фото…"))
        self.add_button.setToolTip(
            self.tr("Добавить локальный файл изображения в запись персоны")
        )
        self.add_button.clicked.connect(self._request_add)
        self.remove_button = QPushButton(self.tr("Удалить"))
        self.remove_button.setToolTip(
            self.tr("Удалить выбранное фото из записи (Ctrl+Z вернёт)")
        )
        self.remove_button.clicked.connect(self._request_remove)
        self.primary_button = QPushButton(self.tr("Сделать основным"))
        self.primary_button.setToolTip(
            self.tr("Первое фото становится аватаром на карточке")
        )
        self.primary_button.clicked.connect(self._request_primary)
        self.reveal_button = QPushButton(self.tr("Показать в папке"))
        self.reveal_button.clicked.connect(self._request_reveal)
        for button in (
            self.add_button,
            self.remove_button,
            self.primary_button,
            self.reveal_button,
        ):
            actions.addWidget(button)
        actions.addStretch(1)
        layout.addLayout(actions)

        self.set_photos([])

    # ------------------------------------------------------------------ api

    @property
    def count(self) -> int:
        return len(self._photos)

    @property
    def current_ref(self) -> str:
        return self._ref

    @property
    def viewer(self) -> PhotoViewer | None:
        return self._viewer

    def set_photos(
        self,
        photos: Sequence[PersonPhoto],
        ref: str = "",
        name: str = "",
    ) -> None:
        """Rebuild the grid; ``photos`` comes from ``core.media.person_photos``."""
        self._photos = list(photos)
        self._ref = ref or ""
        self._name = name or ""
        self.list.clear()

        for index, photo in enumerate(self._photos):
            path = photo.path if photo.available else None
            item = QListWidgetItem(
                QIcon(thumbnail_pixmap(path, THUMB_SIZE, self._palette)),
                photo.caption or self.tr("Без названия"),
            )
            item.setData(Qt.ItemDataRole.UserRole, index)
            item.setTextAlignment(
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop
            )
            item.setToolTip(
                str(photo.path)
                if photo.available and photo.path is not None
                else self.tr(
                    "Фото не найдено локально — подключите папку: "
                    "«Файл → Папка с фотографиями…»"
                )
            )
            self.list.addItem(item)

        has_photos = bool(self._photos)
        self.list.setVisible(has_photos)
        self.empty.setVisible(not has_photos)
        self.empty.setText(
            self.tr("У персоны нет фотографий")
            if self._ref
            else self.tr("Персона не выбрана")
        )
        self.hint.setVisible(has_photos)
        self.add_button.setEnabled(bool(self._ref))
        self._update_buttons()

        if self._viewer is not None:
            self._viewer.set_photos(self._photos, 0, self._name)

    def current_index(self) -> int:
        """Index of the selected thumbnail (``-1`` when nothing is selected)."""
        item = self.list.currentItem()
        if item is None:
            return -1
        value = item.data(Qt.ItemDataRole.UserRole)
        return int(value) if value is not None else -1

    def retranslate(self) -> None:
        """Re-apply every UI string (language switch without a restart)."""
        self.hint.setText(
            self.tr(
                "Двойной клик по миниатюре — открыть фото; кнопки ниже — добавить, "
                "удалить и выбрать главное"
            )
        )
        self.add_button.setText(self.tr("Добавить фото…"))
        self.add_button.setToolTip(
            self.tr("Добавить локальный файл изображения в запись персоны")
        )
        self.remove_button.setText(self.tr("Удалить"))
        self.remove_button.setToolTip(
            self.tr("Удалить выбранное фото из записи (Ctrl+Z вернёт)")
        )
        self.primary_button.setText(self.tr("Сделать основным"))
        self.primary_button.setToolTip(self.tr("Первое фото становится аватаром на карточке"))
        self.reveal_button.setText(self.tr("Показать в папке"))
        self.reveal_button.setToolTip(self.tr("Открыть папку с файлом фото"))
        self.set_photos(self._photos, self._ref, self._name)
        if self._viewer is not None:
            self._viewer.retranslate()

    def _update_buttons(self) -> None:
        index = self.current_index()
        photo = self._photos[index] if 0 <= index < len(self._photos) else None
        self.remove_button.setEnabled(photo is not None)
        self.primary_button.setEnabled(photo is not None and index > 0)
        self.reveal_button.setEnabled(bool(photo is not None and photo.available))

    def _request_add(self) -> None:
        self.addRequested.emit()

    def _request_remove(self) -> None:
        index = self.current_index()
        if index >= 0:
            self.removeRequested.emit(index)

    def _request_primary(self) -> None:
        index = self.current_index()
        if index >= 0:
            self.primaryRequested.emit(index)

    def _request_reveal(self) -> None:
        index = self.current_index()
        if index >= 0:
            self.revealRequested.emit(index)

    def _show_context_menu(self, position) -> None:  # noqa: ANN001 - QPoint
        item = self.list.itemAt(position)
        if item is None:
            return
        self.list.setCurrentItem(item)
        index = self.current_index()

        menu = QMenu(self)
        open_action = menu.addAction(self.tr("Открыть"))
        add_action = menu.addAction(self.tr("Добавить фото…"))
        primary_action = menu.addAction(self.tr("Сделать основным"))
        primary_action.setEnabled(index > 0)
        reveal_action = menu.addAction(self.tr("Показать в папке"))
        reveal_action.setEnabled(
            0 <= index < len(self._photos) and self._photos[index].available
        )
        menu.addSeparator()
        remove_action = menu.addAction(self.tr("Удалить фото"))

        chosen = menu.exec(self.list.mapToGlobal(position))
        if chosen is open_action:
            self.open_viewer(index)
        elif chosen is add_action:
            self._request_add()
        elif chosen is primary_action:
            self._request_primary()
        elif chosen is reveal_action:
            self._request_reveal()
        elif chosen is remove_action:
            self._request_remove()

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self.set_photos(self._photos, self._ref, self._name)
        if self._viewer is not None:
            self._viewer.set_palette(palette)

    def open_viewer(self, index: int | None = None) -> None:
        """Show the viewer; defaults to the first photo available offline."""
        if not self._photos:
            return
        if index is None:
            index = next(
                (
                    position
                    for position, photo in enumerate(self._photos)
                    if photo.available
                ),
                0,
            )
        index = max(0, min(int(index), len(self._photos) - 1))

        if self._viewer is None:
            self._viewer = PhotoViewer(
                self._photos,
                index,
                self._palette,
                self._name,
                parent=self.window(),
            )
        else:
            self._viewer.set_palette(self._palette)
            self._viewer.set_photos(self._photos, index, self._name)

        self._viewer.show()
        self._viewer.raise_()
        self._viewer.activateWindow()

    def close_viewer(self) -> None:
        if self._viewer is not None:
            self._viewer.close()

    # --------------------------------------------------------------- events

    def _on_item_activated(self, item: QListWidgetItem) -> None:
        index = item.data(Qt.ItemDataRole.UserRole)
        if index is None:
            return
        self.open_viewer(int(index))
        self.photoActivated.emit(int(index))
