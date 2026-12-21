"""Palette and stylesheet for the dark/light UI.

Pure strings and dataclasses: importable without Qt, so it can be unit tested.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["Palette", "DARK", "LIGHT", "stylesheet", "palette_for"]


@dataclass(frozen=True, slots=True)
class Palette:
    name: str
    bg: str
    bg_alt: str
    grid: str
    card: str
    card_selected: str
    stroke: str
    text: str
    text_dim: str
    male: str
    female: str
    unknown: str
    accent: str
    danger: str
    ok: str

    def sex_color(self, sex: str) -> str:
        if sex == "M":
            return self.male
        if sex == "F":
            return self.female
        return self.unknown


DARK = Palette(
    name="dark",
    bg="#0E1116",
    bg_alt="#161B23",
    grid="#1B2230",
    card="#18202B",
    card_selected="#22303F",
    stroke="#31405A",
    text="#E8EDF6",
    text_dim="#93A0B5",
    male="#4C7FD6",
    female="#C9638E",
    unknown="#6B7688",
    accent="#E0A458",
    danger="#D0574F",
    ok="#5FA98A",
)

LIGHT = Palette(
    name="light",
    bg="#F4F6FA",
    bg_alt="#E9EDF4",
    grid="#DDE3EC",
    card="#FFFFFF",
    card_selected="#FFF6E8",
    stroke="#CBD4E1",
    text="#1B2431",
    text_dim="#5C6A7D",
    male="#2F5FA8",
    female="#A8406A",
    unknown="#7A8798",
    accent="#B5772C",
    danger="#B6413A",
    ok="#2F7D5F",
)


def palette_for(name: str) -> Palette:
    return LIGHT if (name or "").lower() == "light" else DARK


def stylesheet(palette: Palette) -> str:
    """Qt stylesheet for the whole application."""
    return f"""
    QMainWindow, QDialog {{
        background: {palette.bg};
        color: {palette.text};
    }}
    QWidget {{
        color: {palette.text};
        font-size: 13px;
    }}
    QMenuBar {{
        background: {palette.bg_alt};
        border-bottom: 1px solid {palette.stroke};
    }}
    QMenuBar::item {{ padding: 5px 10px; background: transparent; }}
    QMenuBar::item:selected {{ background: {palette.card_selected}; border-radius: 4px; }}
    QMenu {{
        background: {palette.bg_alt};
        border: 1px solid {palette.stroke};
        padding: 4px;
    }}
    QMenu::item {{ padding: 6px 24px 6px 18px; border-radius: 4px; }}
    QMenu::item:selected {{ background: {palette.card_selected}; }}
    QMenu::separator {{ height: 1px; background: {palette.stroke}; margin: 4px 8px; }}

    QDockWidget {{
        titlebar-close-icon: none;
        titlebar-normal-icon: none;
        font-weight: 600;
        color: {palette.text_dim};
    }}
    QDockWidget::title {{
        background: {palette.bg_alt};
        padding: 6px 10px;
        border: 1px solid {palette.stroke};
    }}
    QToolBar {{
        background: {palette.bg_alt};
        border: none;
        border-bottom: 1px solid {palette.stroke};
        padding: 4px 8px;
        spacing: 6px;
    }}
    QToolBar::separator {{
        background: {palette.stroke};
        width: 1px;
        margin: 4px 8px;
    }}
    QToolBar QLabel {{ color: {palette.text_dim}; padding: 0 2px; }}
    QToolButton {{
        color: {palette.text};
        background: transparent;
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 5px 10px;
    }}
    QToolButton:hover {{ background: {palette.card_selected}; border-color: {palette.stroke}; }}
    QToolButton:pressed {{ background: {palette.card}; }}
    QToolButton:checked {{ background: {palette.card_selected}; border-color: {palette.accent}; }}
    QToolButton:disabled {{ color: {palette.text_dim}; }}
    QStatusBar {{
        background: {palette.bg_alt};
        border-top: 1px solid {palette.stroke};
        color: {palette.text_dim};
    }}

    QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox {{
        background: {palette.card};
        border: 1px solid {palette.stroke};
        border-radius: 6px;
        padding: 5px 8px;
        selection-background-color: {palette.accent};
        selection-color: #101418;
    }}
    QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus {{
        border-color: {palette.accent};
    }}
    QComboBox::drop-down {{ border: none; width: 18px; }}
    QComboBox QAbstractItemView {{
        background: {palette.bg_alt};
        border: 1px solid {palette.stroke};
        selection-background-color: {palette.card_selected};
    }}

    QPushButton {{
        background: {palette.card};
        border: 1px solid {palette.stroke};
        border-radius: 6px;
        padding: 6px 14px;
    }}
    QPushButton:hover {{ border-color: {palette.accent}; }}
    QPushButton:pressed {{ background: {palette.card_selected}; }}
    QPushButton:default {{ border-color: {palette.accent}; }}
    QPushButton:disabled {{
        color: {palette.text_dim};
        background: {palette.bg_alt};
        border-color: {palette.stroke};
    }}

    QListWidget, QListView, QTreeWidget, QTreeView, QTableWidget {{
        background: {palette.card};
        border: 1px solid {palette.stroke};
        border-radius: 6px;
        alternate-background-color: {palette.bg_alt};
        outline: none;
    }}
    QListWidget::item {{ padding: 4px 6px; border-radius: 4px; }}
    QListWidget::item:selected, QTreeWidget::item:selected, QTableView::item:selected {{
        background: {palette.card_selected};
        color: {palette.text};
    }}
    QHeaderView::section {{
        background: {palette.bg_alt};
        color: {palette.text_dim};
        border: none;
        border-bottom: 1px solid {palette.stroke};
        padding: 4px 6px;
    }}

    QTabWidget::pane {{ border: 1px solid {palette.stroke}; border-radius: 6px; }}
    QTabBar::tab {{
        background: transparent;
        color: {palette.text_dim};
        padding: 6px 14px;
        border-bottom: 2px solid transparent;
    }}
    QTabBar::tab:selected {{ color: {palette.text}; border-bottom-color: {palette.accent}; }}

    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
    QScrollBar::handle:vertical {{
        background: {palette.stroke}; border-radius: 5px; min-height: 24px;
    }}
    QScrollBar::handle:vertical:hover {{ background: {palette.text_dim}; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; }}
    QScrollBar::handle:horizontal {{
        background: {palette.stroke}; border-radius: 5px; min-width: 24px;
    }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}

    QLabel[role="dim"] {{ color: {palette.text_dim}; }}
    QLabel[role="title"] {{ font-size: 15px; font-weight: 600; }}
    QLabel[role="error"] {{ color: {palette.danger}; }}
    QLabel[role="ok"] {{ color: {palette.ok}; }}
    QLabel[role="photo"] {{
        background: {palette.card};
        border: 1px solid {palette.stroke};
        border-radius: 10px;
    }}
    QTreeWidget#raw_tree {{
        font-family: "Consolas", "Courier New", monospace;
        font-size: 14px;
    }}
    QTreeWidget#raw_tree::item {{ padding: 3px 4px; }}
    QScrollArea#person_scroll, QScrollArea#person_scroll > QWidget > QWidget {{
        background: transparent;
        border: none;
    }}
    QLineEdit#raw_payload {{
        font-family: "Consolas", "Courier New", monospace;
        font-size: 14px;
        padding: 4px 6px;
    }}
    QListWidget#photo_gallery_list {{
        background: transparent;
        border: none;
        alternate-background-color: transparent;
    }}
    QToolTip {{
        background: {palette.bg_alt};
        color: {palette.text};
        border: 1px solid {palette.stroke};
        padding: 4px;
    }}
    """
