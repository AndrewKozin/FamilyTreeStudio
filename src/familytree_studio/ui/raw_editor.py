"""Raw GEDCOM tree: every record and sub-line, with payload editing.

The widget only reads the document and emits :attr:`payloadEdited`; the actual
mutation (and undo step) is performed by :class:`MainWindow` through
``GedcomDocument.set_line()`` — same rule as the person panel.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core.document import GedcomDocument

__all__ = ["RawEditor"]

_LINE_ROLE = int(Qt.ItemDataRole.UserRole)
_ORIGINAL_ROLE = int(Qt.ItemDataRole.UserRole) + 1

#: 9 pt was unreadable on a 1600x900 screenshot; 10.5 pt keeps the dock usable.
LINE_FONT_POINT_SIZE = 10.5


class RawEditor(QWidget):
    """Tree of GEDCOM lines plus an explicit value editor.

    Two ways to change a value, both routed through :attr:`payloadEdited`:

    * double-click the «Значение» cell (inline edit);
    * select a line and type into the field below the tree (works when the
      column is too narrow to read comfortably).
    """

    payloadEdited = Signal(object, str)
    lineAddRequested = Signal(object)
    lineRemoveRequested = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._document: GedcomDocument | None = None
        self._updating = False
        self._pending: tuple[object, str] | None = None
        self._lines = 0
        self._current = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(6)
        self.hint = QLabel(
            self.tr("Выберите строку и правьте значение ниже; двойной клик — правка на месте")
        )
        self.hint.setProperty("role", "dim")
        self.hint.setWordWrap(True)
        toolbar.addWidget(self.hint, 1)

        self.expand_button = QPushButton(self.tr("Развернуть всё"))
        self.expand_button.clicked.connect(self.expand_all)
        self.collapse_button = QPushButton(self.tr("Свернуть всё"))
        self.collapse_button.clicked.connect(self.collapse_all)
        toolbar.addWidget(self.expand_button)
        toolbar.addWidget(self.collapse_button)
        layout.addLayout(toolbar)

        self.tree = QTreeWidget()
        self.tree.setObjectName("raw_tree")
        self.tree.setColumnCount(2)
        self.tree.setHeaderLabels([self.tr("Строка"), self.tr("Значение")])
        self.tree.setUniformRowHeights(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setIndentation(16)
        self.tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tree.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        header = self.tree.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        font = QFont("Consolas")
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setPointSizeF(LINE_FONT_POINT_SIZE)
        self.tree.setFont(font)
        self.tree.setMinimumHeight(140)
        self.tree.itemChanged.connect(self._on_item_changed)
        self.tree.currentItemChanged.connect(self._on_current_changed)
        layout.addWidget(self.tree, 1)

        self.edit_label = QLabel(self.tr("Строка не выбрана"))
        self.edit_label.setProperty("role", "dim")
        self.edit_label.setWordWrap(True)
        layout.addWidget(self.edit_label)

        editor_row = QHBoxLayout()
        editor_row.setSpacing(6)
        self.payload_edit = QLineEdit()
        self.payload_edit.setObjectName("raw_payload")
        self.payload_edit.setFont(font)
        self.payload_edit.setMinimumHeight(30)
        self.payload_edit.setPlaceholderText(self.tr("Значение строки"))
        self.payload_edit.setClearButtonEnabled(True)
        self.payload_edit.returnPressed.connect(self.apply_edit)
        editor_row.addWidget(self.payload_edit, 1)

        self.apply_button = QPushButton(self.tr("Применить"))
        self.apply_button.setDefault(True)
        self.apply_button.clicked.connect(self.apply_edit)
        editor_row.addWidget(self.apply_button)

        self.cancel_button = QPushButton(self.tr("Отмена"))
        self.cancel_button.clicked.connect(self.revert_edit)
        editor_row.addWidget(self.cancel_button)
        layout.addLayout(editor_row)

        actions_row = QHBoxLayout()
        actions_row.setSpacing(6)
        self.add_button = QPushButton(self.tr("+ Подстрока"))
        self.add_button.setToolTip(self.tr("Добавить вложенную строку к выбранной"))
        self.add_button.clicked.connect(self._on_add_clicked)
        self.remove_button = QPushButton(self.tr("Удалить строку"))
        self.remove_button.setToolTip(self.tr("Удалить выбранную строку целиком"))
        self.remove_button.clicked.connect(self._on_remove_clicked)
        actions_row.addWidget(self.add_button)
        actions_row.addWidget(self.remove_button)
        actions_row.addStretch(1)

        self.count_label = QLabel("")
        self.count_label.setProperty("role", "dim")
        actions_row.addWidget(self.count_label)
        layout.addLayout(actions_row)

        self._clear_editor()

    # ------------------------------------------------------------------ api

    @property
    def line_count(self) -> int:
        """How many GEDCOM lines the tree currently shows."""
        return self._lines

    def current_line(self):  # noqa: ANN201 - fastgedcom TrueLine
        """The selected line (``None`` when nothing is selected)."""
        return self._current

    def apply_edit(self) -> bool:
        """Send the text of the value field to the document (undoable)."""
        line = self._current
        if line is None or self._updating or self.payload_edit.isReadOnly():
            return False
        value = self.payload_edit.text()
        if value == line.payload:
            return False
        self.payloadEdited.emit(line, value)
        return True

    def revert_edit(self) -> None:
        """Put the value of the selected line back into the field."""
        line = self._current
        self.payload_edit.setText("" if line is None else line.payload)

    def retranslate(self) -> None:
        """Re-apply every UI string (language switch without a restart)."""
        self.hint.setText(
            self.tr("Выберите строку и правьте значение ниже; двойной клик — правка на месте")
        )
        self.expand_button.setText(self.tr("Развернуть всё"))
        self.collapse_button.setText(self.tr("Свернуть всё"))
        self.tree.setHeaderLabels([self.tr("Строка"), self.tr("Значение")])
        self.payload_edit.setPlaceholderText(self.tr("Значение строки"))
        self.apply_button.setText(self.tr("Применить"))
        self.cancel_button.setText(self.tr("Отмена"))
        self.add_button.setText(self.tr("+ Подстрока"))
        self.add_button.setToolTip(self.tr("Добавить вложенную строку к выбранной"))
        self.remove_button.setText(self.tr("Удалить строку"))
        self.remove_button.setToolTip(self.tr("Удалить выбранную строку целиком"))
        self._sync_editor()
        if self._document is not None:
            self.count_label.setText(
                self.tr("Записей: {records}, строк: {lines}").format(
                    records=self._document.record_count, lines=self._lines
                )
            )

    def set_document(
        self,
        document: GedcomDocument | None,
        expand_ref: str = "",
    ) -> None:
        """Rebuild the tree, keeping which records were expanded."""
        expanded = self._expanded_refs()
        selected = self._current
        self._pending = None
        self._updating = True
        try:
            self.tree.clear()
            self._document = document
            self._lines = 0
            self._current = None
            if document is None:
                self.count_label.setText("")
                self._clear_editor()
                return
            for record in document.records.values():
                self._add_item(None, record)
            for index in range(self.tree.topLevelItemCount()):
                item = self.tree.topLevelItem(index)
                line = item.data(0, _LINE_ROLE)
                if line is not None and (line.tag == expand_ref or line.tag in expanded):
                    item.setExpanded(True)
            self.count_label.setText(
                self.tr("Записей: {records}, строк: {lines}").format(
                    records=document.record_count, lines=self._lines
                )
            )
        finally:
            self._updating = False

        if selected is not None:
            item = self.item_for(selected)
            if item is not None:
                self.tree.setCurrentItem(item)
                self._sync_editor()
        else:
            # Qt may auto-select the first record while filling the tree; make
            # "nothing chosen" explicit so the value field starts empty.
            self.tree.setCurrentItem(None)
            self._clear_editor()

    def record_item(self, ref: str) -> QTreeWidgetItem | None:
        """Top-level item of the record with xref ``ref``."""
        for index in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(index)
            line = item.data(0, _LINE_ROLE)
            if line is not None and line.tag == ref:
                return item
        return None

    @staticmethod
    def sub_item(
        parent: QTreeWidgetItem | None,
        tag: str,
        index: int = 0,
    ) -> QTreeWidgetItem | None:
        """``index``-th direct child of ``parent`` with ``tag``."""
        if parent is None:
            return None
        found = 0
        for position in range(parent.childCount()):
            item = parent.child(position)
            line = item.data(0, _LINE_ROLE)
            if line is not None and line.tag == tag:
                if found == index:
                    return item
                found += 1
        return None

    def expand_all(self) -> None:
        self.tree.expandAll()

    def collapse_all(self) -> None:
        self.tree.collapseAll()

    # --------------------------------------------------------------- internal

    def _add_item(
        self,
        parent: QTreeWidgetItem | None,
        line,  # noqa: ANN001 - fastgedcom TrueLine, not imported in ui/
    ) -> QTreeWidgetItem:
        item = QTreeWidgetItem(self.tree) if parent is None else QTreeWidgetItem(parent)
        # Records: level 0 + xref in column 0, payload ("INDI"/"FAM") in column 1.
        item.setText(0, f"{line.level} {line.tag}")
        item.setText(1, line.payload)
        item.setData(0, _LINE_ROLE, line)
        item.setData(1, _ORIGINAL_ROLE, line.payload)

        flags = item.flags() & ~Qt.ItemFlag.ItemIsEditable
        if line.level > 0:
            flags |= Qt.ItemFlag.ItemIsEditable
        item.setFlags(flags)

        self._lines += 1
        for sub_line in line.sub_lines:
            self._add_item(item, sub_line)
        return item

    def _expanded_refs(self) -> set[str]:
        refs: set[str] = set()
        for index in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(index)
            line = item.data(0, _LINE_ROLE)
            if line is not None and item.isExpanded():
                refs.add(line.tag)
        return refs

    def _on_item_changed(self, item: QTreeWidgetItem, column: int) -> None:
        if self._updating or column != 1:
            return
        line = item.data(0, _LINE_ROLE)
        if line is None or line.level == 0:
            return
        value = item.text(1)
        if value == item.data(1, _ORIGINAL_ROLE):
            return
        self._pending = (line, value)
        QTimer.singleShot(0, self._emit_pending)

    def _emit_pending(self) -> None:
        pending, self._pending = self._pending, None
        if pending is not None:
            self.payloadEdited.emit(*pending)

    def item_for(self, line) -> QTreeWidgetItem | None:  # noqa: ANN001
        """Tree item holding exactly this line object (identity, not equality)."""
        stack = [self.tree.topLevelItem(index) for index in range(self.tree.topLevelItemCount())]
        while stack:
            item = stack.pop()
            if item.data(0, _LINE_ROLE) is line:
                return item
            stack.extend(item.child(index) for index in range(item.childCount()))
        return None

    def _on_current_changed(
        self,
        current: QTreeWidgetItem | None,
        _previous: QTreeWidgetItem | None = None,
    ) -> None:
        if self._updating:
            return
        line = current.data(0, _LINE_ROLE) if current is not None else None
        self._current = line
        self._sync_editor()

    def _clear_editor(self) -> None:
        self._current = None
        self.edit_label.setText(self.tr("Строка не выбрана"))
        self.payload_edit.clear()
        self.payload_edit.setReadOnly(True)
        self.payload_edit.setEnabled(False)
        self.apply_button.setEnabled(False)
        self.cancel_button.setEnabled(False)
        self.add_button.setEnabled(False)
        self.remove_button.setEnabled(False)

    def _sync_editor(self) -> None:
        """Load the selected line into the value field and enable what applies."""
        line = self._current
        if line is None:
            self._clear_editor()
            return
        self.edit_label.setText(
            self.tr("Строка: {level} {tag}").format(level=line.level, tag=line.tag)
        )
        self.payload_edit.setEnabled(True)
        self.payload_edit.setReadOnly(line.level == 0)
        self.payload_edit.setText(line.payload)
        editable = line.level > 0
        self.apply_button.setEnabled(editable)
        self.cancel_button.setEnabled(editable)
        self.add_button.setEnabled(True)
        self.remove_button.setEnabled(editable and not line.sub_lines)

    def _on_add_clicked(self) -> None:
        if self._current is not None:
            self.lineAddRequested.emit(self._current)

    def _on_remove_clicked(self) -> None:
        if self._current is not None:
            self.lineRemoveRequested.emit(self._current)
