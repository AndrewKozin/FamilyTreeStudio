"""GUI entry point: ``python -m familytree_studio [file.ged]``."""

from __future__ import annotations

import sys
from pathlib import Path

from .i18n import install_translator, normalize_language
from .version import __app_name__, __app_title__, __org_name__, __version__

__all__ = ["main"]


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)

    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    from .ui.main_window import MainWindow
    from .ui.theme import palette_for

    app = QApplication([sys.argv[0] if sys.argv else "familytree-studio"])
    app.setApplicationName(__app_name__)
    app.setApplicationDisplayName(__app_title__)
    app.setApplicationVersion(__version__)
    app.setOrganizationName(__org_name__)
    app.setStyle("Fusion")

    icon_path = Path(__file__).resolve().parents[2] / "assets" / "icons" / "app.svg"
    if icon_path.is_file():
        from PySide6.QtGui import QIcon

        app.setWindowIcon(QIcon(str(icon_path)))

    settings = QSettings(__org_name__, __app_name__)
    theme = str(settings.value("ui/theme", "dark"))
    if "--light" in args:
        theme = "light"
        args = [arg for arg in args if arg != "--light"]

    language = normalize_language(str(settings.value("ui/language", "ru")))
    if "--lang" in args:
        index = args.index("--lang")
        if index + 1 < len(args):
            language = normalize_language(args[index + 1])
            del args[index : index + 2]
    install_translator(app, language)

    window = MainWindow(palette_name=palette_for(theme).name)
    window.action_theme.setChecked(theme == "light")
    window.retranslate()  # label the theme action for the actual palette

    geometry = settings.value("window/geometry")
    if geometry is not None:
        window.restoreGeometry(geometry)
    state = settings.value("window/state")
    if state is not None:
        window.restoreState(state)

    window.show()

    candidate = args[0] if args else str(settings.value("last_file", "") or "")
    if candidate:
        path = Path(candidate)
        if path.is_file():
            window.open_path(path)
        else:
            window.status_label.setText(f"Файл не найден: {path}")

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
