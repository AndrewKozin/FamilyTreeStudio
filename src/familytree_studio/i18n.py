"""Localisation scaffolding (RU + EN).

Strings live in Qt ``.ts`` files under ``assets/i18n`` and are compiled to
``.qm`` with ``pyside6-lrelease``; at runtime :func:`install_translator` loads the
matching ``.qm`` next to the application.

Workflow (see ``assets/i18n/README.md`` for details):

    pyside6-lupdate -recursive src -ts assets/i18n/fts_en.ts assets/i18n/fts_ru.ts
    pyside6-lrelease assets/i18n/fts_en.ts assets/i18n/fts_en.qm

Until the strings are wrapped in ``self.tr(...)``/``QCoreApplication.translate``,
the source language is Russian and English shows the same text (fallback).
"""

from __future__ import annotations

from pathlib import Path

__all__ = [
    "LANGUAGES",
    "DEFAULT_LANGUAGE",
    "translations_dir",
    "install_translator",
    "normalize_language",
]

LANGUAGES = ("ru", "en")
DEFAULT_LANGUAGE = "ru"

# The translator currently installed on the QApplication. Qt keeps the object
# alive only while it is installed, so a module-level reference is the simplest
# way to swap languages at runtime without leaking or losing the old one.
_current_translator = None


def normalize_language(code: str | None) -> str:
    """Return ``ru``/``en``; anything unknown falls back to the default."""
    value = (code or "").strip().lower().replace("_", "-")
    if value.startswith("en"):
        return "en"
    if value.startswith("ru"):
        return "ru"
    return DEFAULT_LANGUAGE


def translations_dir() -> Path:
    """``assets/i18n`` in a source checkout, or a bundled folder when frozen."""
    here = Path(__file__).resolve()
    candidates = (
        here.parents[2] / "assets" / "i18n",  # repo layout: src/familytree_studio/../..
        here.parent / "i18n",                  # frozen: <app>/i18n
    )
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return candidates[0]


def install_translator(app, language: str = DEFAULT_LANGUAGE):  # noqa: ANN001, ANN201
    """Load ``fts_<lang>.qm`` into ``app``; returns the translator or ``None``.

    Safe to call again to switch languages at runtime: the previously installed
    translator is removed first, so the old strings cannot leak into the new UI.
    With no ``.qm`` for the language (Russian is the source language) Qt falls
    back to the strings written in the code.
    """
    global _current_translator

    from PySide6.QtCore import QTranslator

    language = normalize_language(language)
    if _current_translator is not None:
        app.removeTranslator(_current_translator)
        _current_translator = None

    qm_file = translations_dir() / f"fts_{language}.qm"
    if not qm_file.is_file():
        return None
    translator = QTranslator(app)
    if not translator.load(str(qm_file)):
        return None
    app.installTranslator(translator)
    _current_translator = translator
    return translator
