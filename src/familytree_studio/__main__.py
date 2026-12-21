"""``python -m familytree_studio`` — GUI by default, CLI when the first argument is a command."""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)

    try:
        from . import cli
    except ImportError as exc:
        print("Не установлена зависимость fastgedcom (движок GEDCOM).", file=sys.stderr)
        print(f"Причина: {exc}", file=sys.stderr)
        print("Установка: pip install fastgedcom  (оценка ~10-20 сек)", file=sys.stderr)
        return 2

    if args and args[0] in cli.COMMANDS:
        return cli.main(args)

    from .app import main as gui_main

    return gui_main(args)


if __name__ == "__main__":
    raise SystemExit(main())
