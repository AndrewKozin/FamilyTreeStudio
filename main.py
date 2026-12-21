#!/usr/bin/env python
"""Лаунчер FamilyTree Studio.

    python main.py                  -> GUI
    python main.py FILE.ged         -> GUI с открытым файлом
    python main.py stats FILE       -> CLI (stats/validate/dump/convert/media)
    python main.py --help           -> справка CLI

Если запустить системным `python` без пакетов проекта, лаунчер сам перезапустится
в «родном» интерпретаторе — один раз, с пометкой в stderr. Откуда он берётся:
переменная окружения `FTS_PYTHON`, иначе соседний venv (`.venv`, `venv`, `env`).
Отключить: переменная окружения `FTS_NO_RELAUNCH=1`.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

# --- окружение проекта -------------------------------------------------------
REQUIRED = ("fastgedcom",)

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"

if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _default_python() -> str:
    """Интерпретатор проекта: `FTS_PYTHON` или соседний venv; пустая строка — нет."""
    configured = os.environ.get("FTS_PYTHON", "").strip()
    if configured and Path(configured).is_file():
        return configured
    for name in (".venv", "venv", "env"):
        for rel in (("Scripts", "python.exe"), ("bin", "python")):
            candidate = ROOT.joinpath(name, *rel)
            if candidate.is_file():
                return str(candidate)
    return ""


def _ensure_utf8_streams() -> None:
    """Make piped output UTF-8 on Windows consoles (cp1251 would break Cyrillic)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def _has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def _relaunch_in_project_env() -> int | None:
    """Switch to the project interpreter when the current one has no packages."""
    if os.environ.get("FTS_RELAUNCHED") == "1" or os.environ.get("FTS_NO_RELAUNCH") == "1":
        return None

    candidate = Path(_default_python() or "")
    if not str(candidate) or not candidate.is_file():
        return None
    try:
        if candidate.resolve() == Path(sys.executable).resolve():
            return None
    except OSError:
        return None

    # Если пользователь осознанно сидит в venv/conda-окружении — не вмешиваемся.
    if sys.prefix != sys.base_prefix:
        return None

    if all(_has_module(name) for name in REQUIRED) and _has_module("PySide6"):
        return None

    print(
        f"Интерпретатор {sys.executable} не содержит зависимостей проекта;\n"
        f"перезапуск в окружении проекта: {candidate}",
        file=sys.stderr,
    )
    env = dict(os.environ, FTS_RELAUNCHED="1")
    try:
        completed = subprocess.run(
            [str(candidate), str(ROOT / "main.py"), *sys.argv[1:]],
            cwd=str(ROOT),
            env=env,
        )
    except OSError as exc:
        print(f"Не удалось перезапустить: {exc}", file=sys.stderr)
        return None
    return completed.returncode


def _report_missing(module: str, exc: ImportError) -> int:
    python = _default_python() or "python"
    print(f"Не установлена зависимость {module}. Причина: {exc}", file=sys.stderr)
    print(f"Текущий интерпретатор: {sys.executable}", file=sys.stderr)
    print("Варианты запуска:", file=sys.stderr)
    print(f"  1) {ROOT / 'run.cmd'} \"family.ged\"", file=sys.stderr)
    print(f"  2) \"{python}\" main.py \"family.ged\"", file=sys.stderr)
    print(f"Установка (оценка ~10-20 сек, ~0.05 МБ):", file=sys.stderr)
    print(f"  \"{python}\" -m pip install {module}", file=sys.stderr)
    return 2


def main(argv: list[str] | None = None) -> int:
    if argv is not None:
        sys.argv = [sys.argv[0], *argv]
    args = list(sys.argv[1:])
    _ensure_utf8_streams()

    relaunched = _relaunch_in_project_env()
    if relaunched is not None:
        return relaunched

    try:
        from familytree_studio import cli
    except ImportError as exc:
        return _report_missing("fastgedcom", exc)

    if args and args[0] in ("-h", "--help"):
        cli.build_parser().print_help()
        return 0

    if args and args[0] in ("-V", "--version"):
        from familytree_studio.version import __app_title__, __version__

        print(f"{__app_title__} {__version__}")
        return 0

    if args and args[0] in cli.COMMANDS:
        return cli.main(args)

    try:
        from familytree_studio.app import main as gui_main
    except ImportError as exc:
        return _report_missing("PySide6", exc)

    return gui_main(args)


if __name__ == "__main__":
    raise SystemExit(main())

