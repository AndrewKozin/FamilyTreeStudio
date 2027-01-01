"""Main window: document actions, graph, search and editor docks."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from PySide6.QtCore import QEvent, QSettings, Qt, QTime, QTimer, QUrl
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QBrush,
    QColor,
    QDesktopServices,
    QIcon,
    QKeySequence,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDockWidget,
    QFileDialog,
    QFrame,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from ..core.document import GedcomDocument, GedcomError, SaveError, pending_autosave
from ..core.repair import Repair, apply_repair, plan_repairs
from ..core.media import (
    PersonPhoto,
    default_cache_dir,
    index_local_photos,
    local_media_dirs,
    person_photos,
)
from ..core.names import normalize_for_search, split_name_payload
from ..core.validation import Issue, validate
from ..core.viewmodel import GraphModel, build_cards
from ..i18n import install_translator, normalize_language
from ..layouts import layout_ancestors, layout_descendants, layout_hourglass
from ..version import __app_name__, __app_title__, __org_name__, __version__
from .graph_view import GraphView
from .person_panel import PersonPanel
from .photo_gallery import PhotoGallery
from .raw_editor import RawEditor
from .theme import Palette, palette_for, stylesheet

ICONS_DIR = Path(__file__).resolve().parents[3] / "assets" / "icons"


def _load_icon(name: str) -> QIcon:
    path = ICONS_DIR / f"{name}.svg"
    return QIcon(str(path)) if path.is_file() else QIcon()


__all__ = ["MainWindow"]


class MainWindow(QMainWindow):
    def __init__(self, palette_name: str = "dark", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings = QSettings(__org_name__, __app_name__)
        self._colors: Palette = palette_for(palette_name)
        self._presentation = False
        self._state_before_presentation = None
        self._retranslating = False

        self.document: GedcomDocument | None = None
        self.model: GraphModel | None = None
        self.issues: list[Issue] = []
        self.repairs: list[Repair] = []
        self.focus_ref: str = ""
        self.mode: str = "hourglass"
        self.depth_up: int = 3
        self.depth_down: int = 2
        self.language: str = normalize_language(str(self.settings.value("ui/language", "ru")))
        self.media_dirs: list[Path] = self._load_media_dirs()
        self._photo_index: dict[str, Path] = {}
        self.autosave_enabled: bool = bool(
            self.settings.value("autosave/enabled", True, type=bool)
        )
        self.autosave_minutes: int = max(
            1, int(self.settings.value("autosave/minutes", 5, type=int) or 5)
        )

        self.setWindowTitle(__app_title__)
        self.resize(1440, 900)

        self._build_ui()
        self._build_actions()
        self._setup_autosave()
        self._apply_theme(self._colors)
        self._update_actions()

    # ------------------------------------------------------------------ ui

    def _build_ui(self) -> None:
        self.graph = GraphView(self._colors)
        self.graph.personClicked.connect(self._on_person_clicked)
        self.graph.personActivated.connect(self._on_person_activated)
        self.graph.avatarClicked.connect(self._on_avatar_clicked)
        self.setCentralWidget(self.graph)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(self.tr("Поиск: фамилия, имя, место…"))
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._filter_person_list)

        self.person_list = QListWidget()
        self.person_list.setAlternatingRowColors(True)
        self.person_list.itemClicked.connect(self._on_list_clicked)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(8, 8, 8, 8)
        left_layout.setSpacing(6)
        left_layout.addWidget(self.search_edit)
        left_layout.addWidget(self.person_list, 1)

        self.left_dock = QDockWidget(self.tr("Персоны"), self)
        self.left_dock.setObjectName("dock_persons")
        self.left_dock.setWidget(left)
        self.left_dock.setMinimumWidth(260)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.left_dock)

        self.person_panel = PersonPanel()
        self.person_panel.applyRequested.connect(self._apply_person)
        self.person_panel.focusRequested.connect(self._set_focus)
        self.person_panel.addRelativeRequested.connect(self._add_relative)
        self.person_panel.deleteRequested.connect(self._delete_person)
        self.person_panel.galleryRequested.connect(self.show_gallery)

        # The person form is a tall single-column widget (≈720 px minimum). As a
        # plain tab it forced the window minimum height to ≈1200 px, which left
        # the bottom dock zero slack — its separator could not be dragged up or
        # down at all. A scroll area gives the tab a small minimum height and
        # the bottom dock room to move.
        self.person_scroll_area = QScrollArea()
        self.person_scroll_area.setObjectName("person_scroll")
        self.person_scroll_area.setWidgetResizable(True)
        self.person_scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.person_scroll_area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self.person_scroll_area.setWidget(self.person_panel)

        self.photo_gallery = PhotoGallery(self._colors)
        self.photo_gallery.addRequested.connect(self.add_photos_dialog)
        self.photo_gallery.removeRequested.connect(self.remove_photo)
        self.photo_gallery.primaryRequested.connect(self.set_primary_photo)
        self.photo_gallery.revealRequested.connect(self.reveal_photo)

        self.problem_list = QListWidget()
        self.problem_list.setWordWrap(True)
        self.problem_list.itemClicked.connect(self._on_problem_clicked)
        self.problem_list.itemDoubleClicked.connect(self._on_problem_double_clicked)

        self.repair_hint = QLabel(
            self.tr("Двойной клик по проблеме применяет одно исправление; всё отменяется Ctrl+Z")
        )
        self.repair_hint.setProperty("role", "dim")
        self.repair_hint.setWordWrap(True)
        self.repair_button = QPushButton(self.tr("Исправить всё безопасное (0)"))
        self.repair_button.setEnabled(False)
        self.repair_button.clicked.connect(self.apply_all_repairs)

        problems = QWidget()
        problems_layout = QVBoxLayout(problems)
        problems_layout.setContentsMargins(8, 8, 8, 8)
        problems_layout.setSpacing(6)
        problems_layout.addWidget(self.repair_hint)
        problems_layout.addWidget(self.repair_button)
        problems_layout.addWidget(self.problem_list, 1)

        self.right_tabs = QTabWidget()
        self.right_tabs.addTab(self.person_scroll_area, self.tr("Персона"))
        self.right_tabs.addTab(self.photo_gallery, self.tr("Фото"))
        self.right_tabs.addTab(problems, self.tr("Проблемы"))

        self.right_dock = QDockWidget(self.tr("Редактор"), self)
        self.right_dock.setObjectName("dock_editor")
        self.right_dock.setWidget(self.right_tabs)
        self.right_dock.setMinimumWidth(300)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.right_dock)

        self.raw_editor = RawEditor()
        self.raw_editor.payloadEdited.connect(self._apply_raw_payload)
        self.raw_editor.lineAddRequested.connect(self._on_raw_add_requested)
        self.raw_editor.lineRemoveRequested.connect(self._on_raw_remove_requested)
        self.raw_dock = QDockWidget(self.tr("GEDCOM-строки"), self)
        self.raw_dock.setObjectName("dock_raw")
        self.raw_dock.setWidget(self.raw_editor)
        # 180 px showed three rows and no value fields at all — too small to work.
        self.raw_dock.setMinimumHeight(260)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.raw_dock)
        self.raw_dock.hide()

        self.status_label = QLabel(self.tr("Файл не открыт"))
        self.statusBar().addWidget(self.status_label, 1)
        self.status_hint = QLabel(
            self.tr("Ctrl+O — открыть · Ctrl+колесо — зум · средняя кнопка — панорама · F11 — презентация")
        )
        self.status_hint.setProperty("role", "dim")
        self.statusBar().addPermanentWidget(self.status_hint)

    def _build_actions(self) -> None:
        self.action_open = QAction(_load_icon("open"), self.tr("Открыть…"), self)
        self.action_open.setShortcut(QKeySequence.StandardKey.Open)
        self.action_open.triggered.connect(self.open_dialog)

        self.action_save = QAction(_load_icon("save"), self.tr("Сохранить"), self)
        self.action_save.setShortcut(QKeySequence.StandardKey.Save)
        self.action_save.triggered.connect(self.save)

        self.action_save_as = QAction(self.tr("Сохранить как…"), self)
        self.action_save_as.setShortcut(QKeySequence.StandardKey.SaveAs)
        self.action_save_as.triggered.connect(self.save_as)

        self.action_quit = QAction(self.tr("Выход"), self)
        self.action_quit.setShortcut(QKeySequence.StandardKey.Quit)
        self.action_quit.triggered.connect(self.close)

        self.action_media_dir = QAction(self.tr("Папка с фотографиями…"), self)
        self.action_media_dir.triggered.connect(self.choose_media_dir)

        self.action_undo = QAction(_load_icon("undo"), self.tr("Отменить"), self)
        self.action_undo.setShortcut(QKeySequence.StandardKey.Undo)
        self.action_undo.triggered.connect(self.undo)

        self.action_redo = QAction(_load_icon("redo"), self.tr("Повторить"), self)
        self.action_redo.setShortcut(QKeySequence.StandardKey.Redo)
        self.action_redo.triggered.connect(self.redo)

        self.action_validate = QAction(_load_icon("validate"), self.tr("Проверить целостность"), self)
        self.action_validate.setShortcut(QKeySequence("F7"))
        self.action_validate.triggered.connect(self.run_validation)

        self.action_raw = QAction(self.tr("Raw-редактор GEDCOM"), self)
        self.action_raw.setCheckable(True)
        self.action_raw.setShortcut(QKeySequence("Ctrl+R"))
        self.action_raw.triggered.connect(self.toggle_raw_editor)
        self.raw_dock.visibilityChanged.connect(self._on_raw_visibility)

        self.action_autosave = QAction(self.tr("Автосохранение"), self)
        self.action_autosave.setCheckable(True)
        self.action_autosave.setChecked(self.autosave_enabled)
        self.action_autosave.toggled.connect(self.set_autosave_enabled)

        self.action_autosave_interval = QAction(self.tr("Интервал автосохранения…"), self)
        self.action_autosave_interval.triggered.connect(self.ask_autosave_interval)

        self.action_fit = QAction(_load_icon("fit"), self.tr("Вписать в окно"), self)
        self.action_fit.setShortcut(QKeySequence("F"))
        self.action_fit.triggered.connect(lambda: self.graph.fit_to_view(GraphView.MIN_READABLE_SCALE))

        self.action_gallery = QAction(_load_icon("photo"), self.tr("Фото персоны"), self)
        self.action_gallery.setShortcut(QKeySequence("F4"))
        self.action_gallery.triggered.connect(
            lambda _checked=False: self.show_gallery(self.focus_ref)
        )

        self.action_add_photo = QAction(self.tr("Добавить фото…"), self)
        self.action_add_photo.setShortcut(QKeySequence("Ctrl+Shift+P"))
        self.action_add_photo.triggered.connect(self.add_photos_dialog)

        self.action_zoom_in = QAction(self.tr("Приблизить"), self)
        self.action_zoom_in.setShortcut(QKeySequence.StandardKey.ZoomIn)
        self.action_zoom_in.triggered.connect(lambda: self.graph.zoom(1.2))

        self.action_zoom_out = QAction(self.tr("Отдалить"), self)
        self.action_zoom_out.setShortcut(QKeySequence.StandardKey.ZoomOut)
        self.action_zoom_out.triggered.connect(lambda: self.graph.zoom(1 / 1.2))

        self.action_theme = QAction(_load_icon("theme"), self.tr("Светлая тема"), self)
        self.action_theme.setCheckable(True)
        self.action_theme.triggered.connect(self.toggle_theme)

        self.action_presentation = QAction(_load_icon("present"), self.tr("Презентация (F11)"), self)
        self.action_presentation.setCheckable(True)
        self.action_presentation.setShortcut(QKeySequence("F11"))
        self.action_presentation.triggered.connect(self.toggle_presentation)

        self.action_about = QAction(self.tr("О программе"), self)
        self.action_about.triggered.connect(self.show_about)

        self.action_lang_ru = QAction("Русский", self)
        self.action_lang_ru.setCheckable(True)
        self.action_lang_en = QAction("English", self)
        self.action_lang_en.setCheckable(True)
        language_group = QActionGroup(self)
        language_group.setExclusive(True)
        for action, code in ((self.action_lang_ru, "ru"), (self.action_lang_en, "en")):
            action.setActionGroup(language_group)
            action.triggered.connect(lambda _checked=False, code=code: self._switch_language(code))
        (self.action_lang_en if self.language == "en" else self.action_lang_ru).setChecked(True)

        self.action_search = QAction(self.tr("Найти персону"), self)
        self.action_search.setShortcut(QKeySequence.StandardKey.Find)
        self.action_search.triggered.connect(self._focus_search)

        menu_file = self.menuBar().addMenu(self.tr("Файл"))
        self.menu_file = menu_file
        menu_file.addActions([self.action_open, self.action_save, self.action_save_as])
        menu_file.addSeparator()
        menu_file.addAction(self.action_media_dir)
        menu_file.addSeparator()
        menu_file.addAction(self.action_quit)

        menu_edit = self.menuBar().addMenu(self.tr("Правка"))
        self.menu_edit = menu_edit
        menu_edit.addActions([self.action_undo, self.action_redo])
        menu_edit.addSeparator()
        menu_edit.addAction(self.action_search)

        menu_view = self.menuBar().addMenu(self.tr("Вид"))
        self.menu_view = menu_view
        menu_view.addActions([self.action_fit, self.action_zoom_in, self.action_zoom_out])
        menu_view.addSeparator()
        menu_view.addAction(self.action_gallery)
        menu_view.addAction(self.action_add_photo)
        menu_view.addAction(self.action_presentation)
        menu_view.addAction(self.action_theme)
        menu_view.addSeparator()
        menu_view.addActions([self.action_lang_ru, self.action_lang_en])

        menu_tools = self.menuBar().addMenu(self.tr("Инструменты"))
        self.menu_tools = menu_tools
        menu_tools.addAction(self.action_validate)
        menu_tools.addAction(self.action_raw)
        menu_tools.addSeparator()
        menu_tools.addAction(self.action_autosave)
        menu_tools.addAction(self.action_autosave_interval)

        menu_help = self.menuBar().addMenu(self.tr("Справка"))
        self.menu_help = menu_help
        menu_help.addAction(self.action_about)

        toolbar = QToolBar(self.tr("Основное"), self)
        toolbar.setObjectName("toolbar_main")
        toolbar.setMovable(False)
        toolbar.addAction(self.action_open)
        toolbar.addAction(self.action_save)
        toolbar.addSeparator()
        toolbar.addAction(self.action_undo)
        toolbar.addAction(self.action_redo)
        toolbar.addSeparator()
        toolbar.addAction(self.action_fit)
        toolbar.addAction(self.action_gallery)
        toolbar.addSeparator()

        self.mode_combo = QComboBox()
        for key, label in (
            ("hourglass", self.tr("Песочные часы")),
            ("ancestors", self.tr("Предки")),
            ("descendants", self.tr("Потомки")),
        ):
            self.mode_combo.addItem(label, key)
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        self.mode_label = QLabel(self.tr("Вид: "))
        toolbar.addWidget(self.mode_label)
        toolbar.addWidget(self.mode_combo)
        self.addToolBar(toolbar)
        self.toolbar = toolbar

        self.mode_actions: list[QAction] = []
        for index, (key, label) in enumerate(
            (
                ("hourglass", self.tr("Песочные часы")),
                ("ancestors", self.tr("Предки")),
                ("descendants", self.tr("Потомки")),
            )
        ):
            action = QAction(label, self)
            action.setShortcut(QKeySequence(f"Alt+{index + 1}"))
            action.triggered.connect(lambda _checked=False, mode=key: self._set_mode(mode))
            self.addAction(action)
            self.mode_actions.append(action)

        self.retranslate()

    def retranslate(self) -> None:
        """Re-apply every visible string (language switch without a restart)."""
        if self._retranslating or not hasattr(self, "menu_file"):
            return
        self._retranslating = True
        try:
            self.menu_file.setTitle(self.tr("Файл"))
            self.menu_edit.setTitle(self.tr("Правка"))
            self.menu_view.setTitle(self.tr("Вид"))
            self.menu_tools.setTitle(self.tr("Инструменты"))
            self.menu_help.setTitle(self.tr("Справка"))

            self.left_dock.setWindowTitle(self.tr("Персоны"))
            self.right_dock.setWindowTitle(self.tr("Редактор"))
            self.raw_dock.setWindowTitle(self.tr("GEDCOM-строки"))
            self.toolbar.setWindowTitle(self.tr("Основное"))
            self.right_tabs.setTabText(0, self.tr("Персона"))
            self.right_tabs.setTabText(1, self.tr("Фото"))
            self.right_tabs.setTabText(2, self.tr("Проблемы"))

            self.search_edit.setPlaceholderText(self.tr("Поиск: фамилия, имя, место…"))
            self.repair_hint.setText(
                self.tr("Двойной клик по проблеме применяет одно исправление; всё отменяется Ctrl+Z")
            )
            self.repair_button.setText(self._repair_button_text(len(self.repairs)))
            self.status_hint.setText(
                self.tr(
                    "Ctrl+O — открыть · Ctrl+колесо — зум · средняя кнопка — панорама · F11 — презентация"
                )
            )

            self.action_open.setText(self.tr("Открыть…"))
            self.action_save.setText(self.tr("Сохранить"))
            self.action_save_as.setText(self.tr("Сохранить как…"))
            self.action_quit.setText(self.tr("Выход"))
            self.action_media_dir.setText(self.tr("Папка с фотографиями…"))
            self.action_undo.setText(self.tr("Отменить"))
            self.action_redo.setText(self.tr("Повторить"))
            self.action_validate.setText(self.tr("Проверить целостность"))
            self.action_raw.setText(self.tr("Raw-редактор GEDCOM"))
            self.action_autosave.setText(self.tr("Автосохранение"))
            self.action_autosave_interval.setText(self.tr("Интервал автосохранения…"))
            self.action_fit.setText(self.tr("Вписать в окно"))
            self.action_gallery.setText(self.tr("Фото персоны"))
            self.action_add_photo.setText(self.tr("Добавить фото…"))
            self.action_zoom_in.setText(self.tr("Приблизить"))
            self.action_zoom_out.setText(self.tr("Отдалить"))
            self.action_theme.setText(
                self.tr("Тёмная тема") if self.action_theme.isChecked() else self.tr("Светлая тема")
            )
            self.action_presentation.setText(self.tr("Презентация (F11)"))
            self.action_about.setText(self.tr("О программе"))
            self.action_search.setText(self.tr("Найти персону"))

            self.mode_label.setText(self.tr("Вид: "))
            modes = (
                ("hourglass", self.tr("Песочные часы")),
                ("ancestors", self.tr("Предки")),
                ("descendants", self.tr("Потомки")),
            )
            for index, (_key, label) in enumerate(modes):
                self.mode_combo.setItemText(index, label)
                if index < len(self.mode_actions):
                    self.mode_actions[index].setText(label)

            self.person_panel.retranslate()
            self.photo_gallery.retranslate()
            self.raw_editor.retranslate()
            if hasattr(self, "autosave_timer"):
                self._apply_autosave_settings()
            self._update_title()
        finally:
            self._retranslating = False

    def _repair_button_text(self, count: int) -> str:
        return self.tr("Исправить всё безопасное ({count})").format(count=count)

    # -- autosave ----------------------------------------------------------

    def _setup_autosave(self) -> None:
        """Timer + status-bar indicator for ``*.autosave.ged`` copies."""
        self.autosave_timer = QTimer(self)
        self.autosave_timer.setTimerType(Qt.TimerType.CoarseTimer)
        self.autosave_timer.timeout.connect(self.run_autosave)

        self.autosave_label = QLabel("")
        self.autosave_label.setProperty("role", "dim")
        self.statusBar().addPermanentWidget(self.autosave_label)
        self._apply_autosave_settings()

    def _apply_autosave_settings(self) -> None:
        """Start or stop the timer and refresh the indicator text."""
        if not self.autosave_enabled:
            self.autosave_timer.stop()
            self.autosave_label.setText(self.tr("Автосохранение: выкл"))
            self.autosave_label.setToolTip("")
            return
        if self.document is None:
            self.autosave_timer.stop()
            self.autosave_label.setText("")
            self.autosave_label.setToolTip("")
            return
        self.autosave_timer.start(self.autosave_minutes * 60_000)
        self.autosave_label.setText(
            self.tr("Автосохранение: {minutes} мин").format(minutes=self.autosave_minutes)
        )
        self.autosave_label.setToolTip(str(self.document.autosave_path or ""))

    def set_autosave_enabled(self, enabled: bool) -> None:
        """Enable/disable periodic recovery copies (stored in settings)."""
        enabled = bool(enabled)
        if self.action_autosave.isChecked() != enabled:
            self.action_autosave.setChecked(enabled)
        self.autosave_enabled = enabled
        self.settings.setValue("autosave/enabled", enabled)
        self._apply_autosave_settings()

    def set_autosave_interval(self, minutes: int) -> None:
        """Change the interval in minutes (stored in settings)."""
        self.autosave_minutes = max(1, int(minutes))
        self.settings.setValue("autosave/minutes", self.autosave_minutes)
        self._apply_autosave_settings()

    def ask_autosave_interval(self) -> None:
        value, ok = QInputDialog.getInt(
            self,
            self.tr("Интервал автосохранения"),
            self.tr("Как часто сохранять резервную копию, минут:"),
            self.autosave_minutes,
            1,
            120,
            1,
        )
        if ok:
            self.set_autosave_interval(value)

    def run_autosave(self) -> Path | None:
        """Write ``*.autosave.ged`` if there are unsaved changes."""
        if self.document is None or not self.document.dirty:
            return None
        try:
            target = self.document.autosave()
        except (SaveError, OSError) as exc:
            self.autosave_label.setText(self.tr("Автосохранение: ошибка"))
            self.autosave_label.setToolTip(str(exc))
            return None
        if target is None:
            return None
        self.autosave_label.setText(
            self.tr("Автосохранено: {time}").format(
                time=QTime.currentTime().toString("HH:mm")
            )
        )
        self.autosave_label.setToolTip(str(target))
        return target

    # -- files ------------------------------------------------------------

    def open_dialog(self) -> None:
        start = self.settings.value("last_dir", str(Path.cwd()))
        path, _ = QFileDialog.getOpenFileName(
            self,
            self.tr("Открыть GEDCOM"),
            str(start),
            self.tr("GEDCOM (*.ged *.gedcom *.gdz);;Все файлы (*)"),
        )
        if path:
            self.open_path(Path(path))

    def open_path(self, path: Path) -> bool:
        if not self._confirm_discard():
            return False

        target = Path(path)
        recovered_from: Path | None = None
        candidate = pending_autosave(target)
        if candidate is not None and self._confirm_recover(candidate):
            recovered_from = candidate
            source = candidate
        else:
            source = target

        try:
            document = GedcomDocument.load(source)
        except (GedcomError, OSError, UnicodeError) as exc:
            QMessageBox.critical(self, self.tr("Не удалось открыть файл"), f"{target}\n\n{exc}")
            return False

        if recovered_from is not None:
            # Keep the real file as the save target and mark changes as pending.
            document.path = target
            document.mark_dirty()

        self.document = document
        self.focus_ref = next(document.individuals(), "")
        self._refresh_all()

        report = document.report
        if report is not None:
            self.status_label.setText(self._report_text(report))
            if report.warnings:
                self.status_hint.setText(
                    self.tr("Замечаний парсера: {count} (F7)").format(count=len(report.warnings))
                )
        if recovered_from is not None:
            self.status_label.setText(
                self.tr("Восстановлено из автосохранения: {name}").format(
                    name=recovered_from.name
                )
            )
        self._apply_autosave_settings()
        self.settings.setValue("last_dir", str(target.parent))
        self.settings.setValue("last_file", str(target))
        if self.focus_ref:
            self._select_in_person_list(self.focus_ref)
        return True

    def _confirm_recover(self, candidate: Path) -> bool:
        answer = QMessageBox.question(
            self,
            self.tr("Найдено автосохранение"),
            self.tr(
                "Найден файл автосохранения с более свежими данными:\n{name}\n\nОткрыть его?"
            ).format(name=candidate.name),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        return answer == QMessageBox.StandardButton.Yes

    def _report_text(self, report) -> str:  # noqa: ANN001
        newline_label = "CRLF" if report.newline == "\r\n" else "LF"
        return self.tr(
            "{name}: {individuals} персон, {families} семей, {records} записей; "
            "{encoding}, {newline}; {ms} мс"
        ).format(
            name=report.path.name,
            individuals=report.individuals,
            families=report.families,
            records=report.records,
            encoding=report.encoding,
            newline=newline_label,
            ms=round(report.seconds * 1000),
        )

    def _load_media_dirs(self) -> list[Path]:
        """Папки с фото: из настроек (`media/dirs`) плюс `FTS_MEDIA_DIRS`."""
        stored = self.settings.value("media/dirs", [])
        if isinstance(stored, str):
            stored = [stored] if stored.strip() else []
        dirs: list[Path] = []
        for raw in list(stored or []) + local_media_dirs():
            path = Path(str(raw)).expanduser()
            if path not in dirs:
                dirs.append(path)
        return dirs

    def choose_media_dir(self) -> None:
        """Добавить локальную папку с фотографиями MyHeritage."""
        start = str(self.media_dirs[-1]) if self.media_dirs else str(Path.home())
        directory = QFileDialog.getExistingDirectory(
            self, self.tr("Папка с фотографиями"), start
        )
        if not directory:
            return
        path = Path(directory)
        if path not in self.media_dirs:
            self.media_dirs.append(path)
            self.settings.setValue("media/dirs", [str(item) for item in self.media_dirs])
        if self.document is not None:
            self._refresh_all()
        self._report_photo_coverage()

    def _report_photo_coverage(self) -> None:
        if self.model is None:
            return
        found = sum(1 for card in self.model.cards.values() if card.photo)
        total = sum(1 for card in self.model.cards.values() if card.has_media)
        self.status_label.setText(
            self.tr("Фото: {found} из {total}").format(found=found, total=total)
        )

    def _refresh_all(self) -> None:
        self._refresh_model()
        self._populate_person_list()
        self._refresh_graph()
        if self.document is not None and self.focus_ref:
            self._bind_person(self.focus_ref)
        else:
            self._bind_person("")
        if self.raw_dock.isVisible():
            self.raw_editor.set_document(self.document, self.focus_ref)
        self._update_title()
        self._update_actions()

    def _photos_for(self, ref: str) -> list[PersonPhoto]:
        if self.document is None or not ref:
            return []
        return person_photos(
            self.document, ref, default_cache_dir(), self._photo_index
        )

    def _bind_person(self, ref: str) -> None:
        """Show ``ref`` in the editor and rebuild their photo gallery."""
        if self.document is None or not ref or self.document.record(ref) is None:
            self.person_panel.set_person(None, "")
            self.photo_gallery.set_photos([], "", "")
            return
        photos = self._photos_for(ref)
        self.person_panel.set_person(self.document, ref, photos)
        self.photo_gallery.set_photos(photos, ref, self.document.display_name(ref))

    def show_gallery(self, ref: str = "", open_viewer: bool = False) -> None:
        """Select ``ref`` and switch the right dock to the photo gallery."""
        if self.document is None:
            return
        target = ref or self.focus_ref
        if not target or self.document.record(target) is None:
            return
        self._bind_person(target)
        self._select_in_person_list(target)
        self.right_dock.show()
        self.right_tabs.setCurrentWidget(self.photo_gallery)
        if open_viewer:
            self.photo_gallery.open_viewer()

    def _on_avatar_clicked(self, ref: str) -> None:
        """Avatar click on a card: show the gallery and open the first photo."""
        self.show_gallery(ref, open_viewer=True)

    # -- photos -----------------------------------------------------------

    def _gallery_ref(self) -> str:
        """Person whose gallery is open (falls back to the graph focus)."""
        return self.photo_gallery.current_ref or self.focus_ref

    def add_photos_dialog(self) -> None:
        """Pick local image files and append them to the focused person."""
        ref = self._gallery_ref()
        if self.document is None or not ref:
            return
        start = str(self.media_dirs[-1]) if self.media_dirs else str(Path.home())
        files, _ = QFileDialog.getOpenFileNames(
            self,
            self.tr("Добавить фото"),
            start,
            self.tr("Изображения (*.jpg *.jpeg *.png *.webp *.bmp *.gif);;Все файлы (*)"),
        )
        if files:
            self.add_photos_to(ref, [Path(file) for file in files])

    def add_photos_to(self, ref: str, files: Sequence[Path | str]) -> int:
        """Append photos to ``ref`` in one undo step; returns how many were added."""
        if self.document is None or not ref or not files:
            return 0
        added = 0
        try:
            with self.document.edit(self.tr("Добавление фото")):
                for file in files:
                    self.document.add_photo(ref, file)
                    added += 1
        except GedcomError as exc:
            QMessageBox.critical(self, self.tr("Не удалось добавить фото"), str(exc))
        if not added:
            return 0
        self._refresh_all()
        self._bind_person(ref)
        self.status_label.setText(
            self.tr("Фото добавлено: {count}").format(count=added)
        )
        return added

    def remove_photo(self, index: int, ref: str = "", confirm: bool = True) -> bool:
        """Remove the ``index``-th photo of ``ref`` (one undo step)."""
        target = ref or self._gallery_ref()
        if self.document is None or not target or index < 0:
            return False
        photos = self.document.photo_lines(target)
        if index >= len(photos):
            return False
        if confirm:
            caption = ""
            resolved = self._photos_for(target)
            if index < len(resolved):
                caption = resolved[index].caption
            answer = QMessageBox.question(
                self,
                self.tr("Удалить фото"),
                self.tr(
                    "Удалить «{caption}» из записи персоны?\nДействие можно отменить (Ctrl+Z)."
                ).format(caption=caption or index + 1),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return False
        with self.document.edit(self.tr("Удаление фото")):
            if not self.document.remove_photo(target, index):
                return False
        self._refresh_all()
        self._bind_person(target)
        self.status_label.setText(self.tr("Фото удалено"))
        return True

    def set_primary_photo(self, index: int, ref: str = "") -> bool:
        """Move the ``index``-th photo first so it becomes the card avatar."""
        target = ref or self._gallery_ref()
        if self.document is None or not target:
            return False
        with self.document.edit(self.tr("Основное фото")):
            if not self.document.make_photo_primary(target, index):
                return False
        self._refresh_all()
        self._bind_person(target)
        self.status_label.setText(self.tr("Основное фото изменено"))
        return True

    def reveal_photo(self, index: int, ref: str = "") -> bool:
        """Open the folder that contains the chosen photo."""
        target = ref or self._gallery_ref()
        photos = self._photos_for(target)
        if not 0 <= index < len(photos):
            return False
        path = photos[index].path
        if path is None or not path.is_file():
            return False
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
        return True

    def toggle_raw_editor(self, checked: bool) -> None:
        """Show or hide the GEDCOM line tree (bottom dock, ``Ctrl+R``)."""
        if checked and self.document is None:
            self.action_raw.setChecked(False)
            return
        if checked:
            self.raw_editor.set_document(self.document, self.focus_ref)
        self.raw_dock.setVisible(checked)
        if checked:
            self.raw_dock.raise_()
            self._resize_raw_dock()
            self.raw_editor.tree.setFocus()

    def _resize_raw_dock(self) -> None:
        """Give the raw editor a readable height the first time it is shown."""
        if self.raw_dock.height() < 300:
            target = max(320, min(520, self.height() // 3))
            self.resizeDocks([self.raw_dock], [target], Qt.Orientation.Vertical)

    def _on_raw_visibility(self, visible: bool) -> None:
        if self._presentation:
            return
        if self.action_raw.isChecked() != visible:
            self.action_raw.setChecked(visible)

    def _apply_raw_payload(self, line, payload: str) -> None:  # noqa: ANN001
        """Apply a raw line edit through the document (undoable, round-trip safe)."""
        if self.document is None:
            return
        try:
            with self.document.edit(self.tr("Raw: правка строки")):
                self.document.set_line(line, payload=payload)
        except GedcomError as exc:
            QMessageBox.critical(self, self.tr("Не удалось изменить строку"), str(exc))
            self.raw_editor.set_document(self.document, self.focus_ref)
            return
        self._refresh_all()
        self.status_label.setText(self.tr("Изменена строка GEDCOM"))

    def _on_raw_add_requested(self, parent) -> None:  # noqa: ANN001
        """Ask for a tag and append a sub-line to the selected line."""
        if self.document is None or parent is None:
            return
        tag, ok = QInputDialog.getText(
            self,
            self.tr("Добавить подстроку"),
            self.tr("Тег новой строки (например, NOTE):"),
            text="NOTE",
        )
        if ok and tag.strip():
            self.add_raw_line(parent, tag)

    def add_raw_line(self, parent, tag: str, payload: str = "") -> bool:  # noqa: ANN001
        """Append a raw GEDCOM line under ``parent`` (one undo step)."""
        if self.document is None or parent is None:
            return False
        clean = tag.strip().upper()
        if not clean or any(character.isspace() for character in clean):
            QMessageBox.critical(
                self,
                self.tr("Не удалось изменить строку"),
                self.tr("Тег не может быть пустым или содержать пробелы"),
            )
            return False
        with self.document.edit(self.tr("Raw: новая строка")):
            new_line = self.document.add_line(parent, clean, payload)
        self._refresh_all()
        parent_item = self.raw_editor.item_for(parent)
        if parent_item is not None:
            parent_item.setExpanded(True)
        new_item = self.raw_editor.item_for(new_line)
        if new_item is not None:
            self.raw_editor.tree.setCurrentItem(new_item)
        self.status_label.setText(self.tr("Строка добавлена"))
        return True

    def _on_raw_remove_requested(self, line) -> None:  # noqa: ANN001
        if self.document is None or line is None:
            return
        if line.level == 0 or line.sub_lines:
            QMessageBox.information(
                self,
                self.tr("Удалить строку"),
                self.tr("Удалить можно только строку без вложенных строк"),
            )
            return
        answer = QMessageBox.question(
            self,
            self.tr("Удалить строку"),
            self.tr("Удалить строку «{tag}»?").format(tag=line.tag),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.remove_raw_line(line)

    def remove_raw_line(self, line) -> bool:  # noqa: ANN001
        """Remove one leaf line; records and lines with children are rejected."""
        if self.document is None or line is None or line.level == 0 or line.sub_lines:
            return False
        parent = self.document.find_parent(line)
        if parent is None:
            return False
        with self.document.edit(self.tr("Raw: удаление строки")):
            self.document.remove_line(parent, line)
        self._refresh_all()
        self.status_label.setText(self.tr("Строка удалена"))
        return True

    def _update_title(self) -> None:
        if self.document is None or self.document.path is None:
            self.setWindowTitle(__app_title__)
            return
        mark = " *" if self.document.dirty else ""
        self.setWindowTitle(f"{self.document.path.name}{mark} — {__app_title__}")

    def _update_actions(self) -> None:
        has_doc = self.document is not None
        self.action_save.setEnabled(has_doc)
        self.action_save_as.setEnabled(has_doc)
        self.action_undo.setEnabled(bool(has_doc and self.document.can_undo))
        self.action_redo.setEnabled(bool(has_doc and self.document.can_redo))
        self.action_validate.setEnabled(has_doc)
        self.action_raw.setEnabled(has_doc)
        self.action_fit.setEnabled(has_doc)
        self.action_gallery.setEnabled(has_doc)
        self.action_zoom_in.setEnabled(has_doc)
        self.action_zoom_out.setEnabled(has_doc)

    def save(self) -> bool:
        if self.document is None:
            return False
        try:
            path = self.document.save()
        except SaveError as exc:
            QMessageBox.critical(self, self.tr("Сохранение отклонено"), str(exc))
            return False
        except OSError as exc:
            QMessageBox.critical(self, self.tr("Ошибка записи"), str(exc))
            return False
        self.status_label.setText(self.tr("Сохранено: {path}").format(path=path))
        self._update_title()
        self._update_actions()
        self._apply_autosave_settings()
        return True

    def save_as(self) -> bool:
        if self.document is None:
            return False
        start = str(self.document.path or Path.cwd())
        path, _ = QFileDialog.getSaveFileName(
            self,
            self.tr("Сохранить как"),
            start,
            self.tr("GEDCOM (*.ged);;Все файлы (*)"),
        )
        if not path:
            return False
        try:
            saved = self.document.save_as(Path(path))
        except (SaveError, OSError) as exc:
            QMessageBox.critical(self, self.tr("Ошибка записи"), str(exc))
            return False
        self.status_label.setText(self.tr("Сохранено: {path}").format(path=saved))
        self._update_title()
        self._update_actions()
        self._apply_autosave_settings()
        return True

    def _confirm_discard(self) -> bool:
        if self.document is None or not self.document.dirty:
            return True
        answer = QMessageBox.question(
            self,
            self.tr("Есть несохранённые изменения"),
            self.tr("Сохранить изменения перед продолжением?"),
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if answer == QMessageBox.StandardButton.Cancel:
            return False
        if answer == QMessageBox.StandardButton.Save:
            return self.save()
        if answer == QMessageBox.StandardButton.Discard and self.document is not None:
            # «Не сохранять» = изменения не нужны: убираем и аварийную копию.
            self.document.clear_autosave()
        return True

    # -- model & graph ----------------------------------------------------

    def _refresh_model(self) -> None:
        if self.document is None:
            self.model = None
            self.issues = []
            self._photo_index = {}
            return
        self.issues = validate(self.document)
        counts: dict[str, int] = {}
        for issue in self.issues:
            if issue.ref:
                counts[issue.ref] = counts.get(issue.ref, 0) + 1
        self._photo_index = index_local_photos(self.media_dirs)
        self.model = build_cards(
            self.document,
            counts,
            cache_dir=default_cache_dir(),
            local_dirs=self.media_dirs,
            local_index=self._photo_index,
        )

    def _populate_person_list(self) -> None:
        self.person_list.clear()
        if self.model is None:
            return
        cards = sorted(self.model.cards.values(), key=lambda card: card.name.casefold())
        for card in cards:
            suffix = f"   {card.lifespan}" if card.lifespan else ""
            item = QListWidgetItem(f"{card.name}{suffix}")
            item.setData(Qt.ItemDataRole.UserRole, card.ref)
            item.setToolTip(f"{card.ref} · {card.place}" if card.place else card.ref)
            self.person_list.addItem(item)

    def _filter_person_list(self, text: str) -> None:
        needle = normalize_for_search(text)
        for row in range(self.person_list.count()):
            item = self.person_list.item(row)
            item.setHidden(bool(needle) and needle not in normalize_for_search(item.text()))

    def _select_in_person_list(self, ref: str) -> None:
        for row in range(self.person_list.count()):
            item = self.person_list.item(row)
            if item.data(Qt.ItemDataRole.UserRole) == ref:
                self.person_list.setCurrentItem(item)
                self.person_list.scrollToItem(item)
                return

    def _refresh_graph(self) -> None:
        if self.document is None or self.model is None or not self.focus_ref:
            return
        if self.mode == "ancestors":
            layout = layout_ancestors(self.model, self.focus_ref, self.depth_up)
        elif self.mode == "descendants":
            layout = layout_descendants(self.model, self.focus_ref, self.depth_down)
        else:
            layout = layout_hourglass(self.model, self.focus_ref, self.depth_up, self.depth_down)

        animate = bool(self.settings.value("ui/animations", True, type=bool))
        self.graph.show_layout(layout, self.model, focus=self.focus_ref, animate=animate)

    def _on_mode_changed(self, _index: int) -> None:
        self.mode = self.mode_combo.currentData() or "hourglass"
        self._refresh_graph()

    def _set_mode(self, mode: str) -> None:
        """Switch the view mode programmatically (Alt+1/2/3)."""
        for index in range(self.mode_combo.count()):
            if self.mode_combo.itemData(index) == mode:
                self.mode_combo.setCurrentIndex(index)
                return

    # -- interactions -----------------------------------------------------

    def _on_list_clicked(self, item: QListWidgetItem) -> None:
        ref = item.data(Qt.ItemDataRole.UserRole)
        if not ref or self.document is None:
            return
        self._bind_person(ref)
        self.graph.focus_on(ref)

    def _on_person_clicked(self, ref: str) -> None:
        if self.document is None:
            return
        self._bind_person(ref)
        self._select_in_person_list(ref)

    def _on_person_activated(self, ref: str) -> None:
        self._set_focus(ref)

    def _set_focus(self, ref: str) -> None:
        if self.document is None or not ref:
            return
        self.focus_ref = ref
        self._bind_person(ref)
        self._refresh_graph()
        self._select_in_person_list(ref)
        self.status_label.setText(
            self.tr("Фокус: {name} ({ref})").format(
                name=self.document.display_name(ref), ref=ref
            )
        )

    def _focus_search(self) -> None:
        self.left_dock.show()
        self.left_dock.raise_()
        self.search_edit.setFocus()
        self.search_edit.selectAll()

    # -- editing ----------------------------------------------------------

    def _apply_person(self, payload: dict) -> None:
        if self.document is None:
            return
        ref = payload.get("ref") or ""
        if not ref:
            return
        try:
            with self.document.edit("Правка персоны"):
                name = self.document.name_of(ref)
                given = payload.get("given", name.given)
                surname = payload.get("surname", name.surname)
                if (given, surname) != (name.given, name.surname):
                    _, _, extra = split_name_payload(name.raw)
                    self.document.set_name(ref, given, surname, extra)
                self.document.set_sex(ref, payload.get("sex", ""))
                self.document.set_event(
                    ref,
                    "BIRT",
                    date=payload.get("birth_date", ""),
                    place=payload.get("birth_place", ""),
                )
                self.document.set_event(
                    ref,
                    "DEAT",
                    date=payload.get("death_date", ""),
                    place=payload.get("death_place", ""),
                )
                self.document.set_note(ref, payload.get("note", ""))
        except GedcomError as exc:
            QMessageBox.critical(self, self.tr("Не удалось применить правку"), str(exc))
            return

        self._refresh_all()
        self.status_label.setText(
            self.tr("Изменено: {name}").format(name=self.document.display_name(ref))
        )

    RELATIVE_TITLES = {
        "father": "Новый отец",
        "mother": "Новая мать",
        "spouse": "Новый супруг(а)",
        "child": "Новый ребёнок",
    }

    def _relative_title(self, kind: str) -> str:
        return {
            "father": self.tr("Новый отец"),
            "mother": self.tr("Новая мать"),
            "spouse": self.tr("Новый супруг(а)"),
            "child": self.tr("Новый ребёнок"),
        }.get(kind, "")

    def _add_relative(self, kind: str, ref: str) -> None:
        """Create a parent / spouse / child from the person panel."""
        if self.document is None or not ref:
            return
        title = self._relative_title(kind)
        if not title:
            return
        text, ok = QInputDialog.getText(
            self,
            title,
            self.tr("Имя и фамилия через пробел (можно оставить пустым):"),
        )
        if not ok:
            return

        given, _, surname = (text or "").strip().partition(" ")
        given, surname = given.strip(), surname.strip()

        try:
            with self.document.edit(self.tr("Добавление: {kind}").format(kind=title.lower())):
                if kind in ("father", "mother"):
                    role = "HUSB" if kind == "father" else "WIFE"
                    sex = "M" if kind == "father" else "F"
                    new_ref = self.document.attach_parent(ref, role, given, surname, sex)
                elif kind == "spouse":
                    current = self.document.sex_of(ref)
                    spouse_sex = "F" if current == "M" else ("M" if current == "F" else "")
                    new_ref = self.document.attach_spouse(ref, given, surname, spouse_sex)
                else:
                    new_ref = self.document.attach_child(ref, given, surname)
        except GedcomError as exc:
            QMessageBox.critical(self, self.tr("Не удалось добавить родственника"), str(exc))
            return

        self.focus_ref = new_ref
        self._refresh_all()
        self._select_in_person_list(new_ref)
        self.status_label.setText(
            self.tr("Добавлено: {name}").format(name=self.document.display_name(new_ref))
        )

    def _delete_person(self, ref: str) -> None:
        """Delete a person with all incoming references (undoable)."""
        if self.document is None or not ref:
            return
        name = self.document.display_name(ref)
        answer = QMessageBox.question(
            self,
            self.tr("Удалить персону"),
            self.tr(
                "Удалить «{name}» ({ref}) и все ссылки на неё?\nДействие можно отменить (Ctrl+Z)."
            ).format(name=name, ref=ref),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        father, mother = self.document.parents(ref)
        candidates = [candidate for candidate in (father, mother) if candidate]
        if not candidates:
            candidates = [other for other in self.document.individuals() if other != ref]
        next_focus = candidates[0] if candidates else ""

        with self.document.edit(self.tr("Удаление: {name}").format(name=name)):
            self.document.delete_record(ref)

        self.focus_ref = next_focus
        self._refresh_all()
        self.status_label.setText(self.tr("Удалено: {name}").format(name=name))

    def undo(self) -> None:
        if self.document is not None and self.document.undo():
            self._refresh_all()
            self.status_label.setText(self.tr("Отменено"))
    def redo(self) -> None:
        if self.document is not None and self.document.redo():
            self._refresh_all()
            self.status_label.setText(self.tr("Повторено"))

    def run_validation(self) -> None:
        if self.document is None:
            return
        self.issues = validate(self.document)
        self.repairs = plan_repairs(self.document)
        fixes_by_issue: dict[tuple[str, str], list[Repair]] = {}
        for repair in self.repairs:
            fixes_by_issue.setdefault((repair.issue_code, repair.ref), []).append(repair)

        self.problem_list.clear()

        colors = {
            "error": self._colors.danger,
            "warning": self._colors.accent,
            "info": self._colors.text_dim,
        }
        for issue in self.issues:
            fixes = fixes_by_issue.get((issue.code, issue.ref), [])
            text = str(issue)
            if fixes:
                text += "   → " + "; ".join(fix.label for fix in fixes)
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, issue.ref)
            item.setData(Qt.ItemDataRole.UserRole + 1, fixes)
            item.setForeground(QBrush(QColor(colors.get(issue.severity, self._colors.text))))
            tooltip = issue.detail or issue.message
            if fixes:
                tooltip = "\n".join([tooltip] + [fix.label for fix in fixes])
            item.setToolTip(tooltip)
            self.problem_list.addItem(item)

        self.repair_button.setText(
            self._repair_button_text(len(self.repairs))
        )
        self.repair_button.setEnabled(bool(self.repairs))

        self.right_dock.show()
        self.right_tabs.setCurrentIndex(self.right_tabs.count() - 1)

        errors = sum(1 for issue in self.issues if issue.severity == "error")
        warnings = sum(1 for issue in self.issues if issue.severity == "warning")
        self.status_label.setText(
            self.tr("Проверка: ошибок — {errors}, предупреждений — {warnings}").format(
                errors=errors, warnings=warnings
            )
        )

        self._refresh_model()
        self._refresh_graph()

    def apply_all_repairs(self) -> None:
        """Apply every planned fix in one undoable step."""
        self._apply_repairs(list(self.repairs))

    def _on_problem_double_clicked(self, item: QListWidgetItem) -> None:
        fixes = item.data(Qt.ItemDataRole.UserRole + 1) or []
        if not fixes:
            self.status_label.setText(
                self.tr("Для этой проблемы нет безопасного автоисправления")
            )
            return
        self._apply_repairs(list(fixes))

    def _apply_repairs(self, repairs: list[Repair]) -> None:
        """Run repairs through one ``document.edit()`` and re-validate afterwards."""
        if self.document is None or not repairs:
            return
        applied = 0
        try:
            with self.document.edit(self.tr("Автоисправления")):
                for repair in repairs:
                    if apply_repair(self.document, repair):
                        applied += 1
        except GedcomError as exc:
            QMessageBox.critical(self, self.tr("Не удалось применить исправление"), str(exc))
        self._refresh_all()
        self.run_validation()
        if applied:
            self.status_label.setText(
                self.tr("Исправлено: {done}; осталось проблем: {left}").format(
                    done=applied, left=len(self.issues)
                )
            )
        else:
            self.status_label.setText(self.tr("Исправлять нечего"))

    def _on_problem_clicked(self, item: QListWidgetItem) -> None:
        ref = item.data(Qt.ItemDataRole.UserRole)
        if ref and self.document is not None and self.document.exists(ref):
            self._set_focus(ref)

    # -- theme & presentation ---------------------------------------------

    def toggle_presentation(self, checked: bool) -> None:
        """Full-screen, chrome-free view: only the graph stays visible."""
        if checked == self._presentation:
            return
        self._presentation = checked

        if checked:
            self._state_before_presentation = self.saveState()
            self.menuBar().setVisible(False)
            self.statusBar().setVisible(False)
            self.toolbar.setVisible(False)
            self.left_dock.setVisible(False)
            self.right_dock.setVisible(False)
            self.raw_dock.setVisible(False)
            self.showFullScreen()
        else:
            self.showNormal()
            self.menuBar().setVisible(True)
            self.statusBar().setVisible(True)
            self.toolbar.setVisible(True)
            self.left_dock.setVisible(True)
            self.right_dock.setVisible(True)
            if self._state_before_presentation is not None:
                self.restoreState(self._state_before_presentation)
                self._state_before_presentation = None
            self.raw_dock.setVisible(self.action_raw.isChecked())

        self.action_presentation.setChecked(checked)
        if self.document is not None:
            self._refresh_graph()
            # в презентации показываем всё дерево, в обычном режиме — читаемо
            self.graph.fit_to_view(0.15 if checked else GraphView.MIN_READABLE_SCALE)

    def changeEvent(self, event) -> None:  # noqa: ANN001
        """Qt sends ``LanguageChange`` after a translator swap; re-label then."""
        super().changeEvent(event)
        if event.type() == QEvent.Type.LanguageChange:
            self.retranslate()

    def keyPressEvent(self, event) -> None:  # noqa: ANN001
        if event.key() == Qt.Key.Key_Escape and self._presentation:
            self.toggle_presentation(False)
            event.accept()
            return
        super().keyPressEvent(event)

    def _switch_language(self, code: str) -> None:
        """Install another translator and re-label the UI in place (no restart)."""
        language = normalize_language(code)
        action = self.action_lang_en if language == "en" else self.action_lang_ru
        if not action.isChecked():
            action.setChecked(True)
        if language == self.language:
            return
        self.language = language
        self.settings.setValue("ui/language", language)

        app = QApplication.instance()
        if app is not None:
            install_translator(app, language)
        self.retranslate()
        self.status_label.setText(
            self.tr("Язык интерфейса: {language}").format(
                language="English" if language == "en" else "Русский"
            )
        )

    def toggle_theme(self, checked: bool) -> None:
        palette = palette_for("light" if checked else "dark")
        self._apply_theme(palette)
        self.settings.setValue("ui/theme", palette.name)
        self.action_theme.setText(self.tr("Тёмная тема") if checked else self.tr("Светлая тема"))
        if self.document is not None:
            self._refresh_all()

    def _apply_theme(self, palette: Palette) -> None:
        self._colors = palette
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(stylesheet(palette))
        self.graph.set_palette(palette)
        self.person_panel.set_palette(palette)
        self.photo_gallery.set_palette(palette)

    def show_about(self) -> None:
        QMessageBox.about(
            self,
            self.tr("О программе"),
            self.tr(
                "<b>{title} {version}</b><br><br>"
                "GEDCOM 5.5.1 viewer and editor.<br>"
                "Engine: fastgedcom (MIT). UI: PySide6 (LGPL).<br><br>"
                "Hotkeys: Ctrl+O open, Ctrl+S save, Ctrl+Z undo, F fit, F11 presentation, "
                "Ctrl+wheel zoom, middle button pan, F7 validation."
            ).format(title=__app_title__, version=__version__),
        )

    def closeEvent(self, event) -> None:  # noqa: ANN001
        if not self._confirm_discard():
            event.ignore()
            return
        self.settings.setValue("window/geometry", self.saveGeometry())
        self.settings.setValue("window/state", self.saveState())
        event.accept()




