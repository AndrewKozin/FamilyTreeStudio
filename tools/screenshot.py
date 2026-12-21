"""Рендер окна в PNG без показа на экране (offscreen) — проверка GUI и визуала.

    python tools/screenshot.py --file "family.ged"
    python tools/screenshot.py --file FILE --size 1600x900 --theme dark

Сохраняет:
    var/logs/graph.png             — обычный режим, тёмная тема
    var/logs/graph-gallery.png     — вкладка «Фото»: миниатюры и кнопки управления
    var/logs/photo-viewer.png      — окно просмотра фото
    var/logs/graph-raw.png         — нижний док «GEDCOM-строки» с выбранной строкой
    var/logs/graph-problems.png    — вкладка «Проблемы» с кнопкой автоисправлений
    var/logs/graph-light.png       — светлая тема
    var/logs/graph-presentation.png— презентационный режим (F11)

Ничего не открывает на экране: QT_QPA_PLATFORM=offscreen выставляется до импорта Qt.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
    # Windows offscreen QPA не находит системные шрифты -> «квадратики» в тексте.
    _fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    if _fonts.is_dir():
        os.environ.setdefault("QT_QPA_FONTDIR", str(_fonts))

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from familytree_studio.i18n import install_translator, normalize_language
from familytree_studio.ui.main_window import MainWindow  # noqa: E402
from familytree_studio.ui.theme import palette_for  # noqa: E402
from familytree_studio.version import __app_name__, __org_name__  # noqa: E402

OUTPUT_DIR = ROOT / "var" / "logs"


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    parser = argparse.ArgumentParser(description="Offscreen screenshot check")
    parser.add_argument("--file", type=Path, default=None)
    parser.add_argument("--size", default="1600x900")
    parser.add_argument("--theme", choices=("dark", "light"), default="dark")
    parser.add_argument("--lang", choices=("ru", "en"), default=None, help="язык интерфейса")
    parser.add_argument("--out", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args(argv)

    width, height = (int(part) for part in args.size.lower().split("x"))
    args.out.mkdir(parents=True, exist_ok=True)

    app = QApplication([sys.argv[0] if sys.argv else "familytree-studio"])
    app.setApplicationName(__app_name__)
    app.setOrganizationName(__org_name__)
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 9))

    settings = QSettings(__org_name__, __app_name__)
    animations_backup = settings.value("ui/animations", True)
    settings.setValue("ui/animations", False)  # статичный кадр для скриншота

    language = normalize_language(args.lang or str(settings.value("ui/language", "ru")))
    translator = install_translator(app, language)

    window = MainWindow(palette_name=args.theme)
    window.resize(width, height)
    window.show()
    app.processEvents()

    if args.file is not None:
        if not window.open_path(args.file):
            print(f"FAIL: не удалось открыть {args.file}", file=sys.stderr)
            return 2
        app.processEvents()

    cards = window.graph.card_count
    edges = window.graph.edge_count
    print(f"окно: {window.width()}x{window.height()}, карточек: {cards}, связей: {edges}")

    shot = args.out / f"graph{'-light' if args.theme == 'light' else ''}{'' if language == 'ru' else '-' + language}.png"
    window.grab().save(str(shot))
    print(f"сохранено: {shot}")

    if args.file is not None:
        window.show_gallery(window.focus_ref)
        app.processEvents()
        gallery_shot = args.out / f"graph-gallery{'' if language == 'ru' else '-' + language}.png"
        window.grab().save(str(gallery_shot))
        print(f"сохранено: {gallery_shot}")

        window.photo_gallery.open_viewer()
        app.processEvents()
        viewer = window.photo_gallery.viewer
        if viewer is not None:
            viewer_shot = args.out / f"photo-viewer{'' if language == 'ru' else '-' + language}.png"
            viewer.grab().save(str(viewer_shot))
            print(f"сохранено: {viewer_shot}")
            viewer.close()
        window.right_tabs.setCurrentWidget(window.person_panel)
        app.processEvents()

        window.action_raw.trigger()
        app.processEvents()
        raw = window.raw_editor
        name_item = raw.sub_item(raw.record_item(window.focus_ref), "NAME")
        if name_item is not None:
            raw.tree.setCurrentItem(name_item)
            app.processEvents()
        print(f"raw-редактор: док {window.raw_dock.height()} px, поле «{raw.payload_edit.text()}»")
        raw_shot = args.out / f"graph-raw{'' if language == 'ru' else '-' + language}.png"
        window.grab().save(str(raw_shot))
        print(f"сохранено: {raw_shot}")
        window.action_raw.trigger()
        app.processEvents()

        window.run_validation()
        app.processEvents()
        problems_shot = (
            args.out / f"graph-problems{'' if language == 'ru' else '-' + language}.png"
        )
        window.grab().save(str(problems_shot))
        print(f"сохранено: {problems_shot}")
        window.right_tabs.setCurrentIndex(0)
        app.processEvents()

    if args.theme == "dark":
        alt = MainWindow(palette_name="light")
        alt.resize(width, height)
        alt.show()
        if args.file is not None:
            alt.open_path(args.file)
        alt.toggle_theme(True) if not alt.action_theme.isChecked() else None
        app.processEvents()
        light_shot = args.out / "graph-light.png"
        alt.grab().save(str(light_shot))
        print(f"сохранено: {light_shot}")
        alt.close()

        window.toggle_presentation(True)
        app.processEvents()
        # offscreen-экран 800x600: возвращаем нужный размер, оставаясь без хрома
        window.showNormal()
        window.resize(width, height)
        window.graph.fit_to_view(0.15)
        app.processEvents()
        hidden = [
            name
            for name, widget in (
                ("menuBar", window.menuBar()),
                ("statusBar", window.statusBar()),
                ("toolbar", window.toolbar),
                ("left_dock", window.left_dock),
                ("right_dock", window.right_dock),
            )
            if widget.isVisible()
        ]
        print("презентация: " + ("хром скрыт" if not hidden else f"ВИДЕНЫ: {hidden}"))
        presentation = args.out / "graph-presentation.png"
        window.graph.grab().save(str(presentation))
        print(f"сохранено: {presentation}")

    settings.setValue("ui/animations", animations_backup)
    window.close()
    app.processEvents()

    if args.file is not None and cards == 0:
        print("FAIL: граф пуст", file=sys.stderr)
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
