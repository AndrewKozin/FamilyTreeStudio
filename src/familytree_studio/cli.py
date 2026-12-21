"""Headless commands. Works without PySide6 installed.

    python -m familytree_studio stats FILE
    python -m familytree_studio validate FILE
    python -m familytree_studio dump FILE --head 3
    python -m familytree_studio convert FILE -o OUT --encoding utf-8 --newline crlf
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core.document import GedcomDocument, GedcomError, SaveError
from .core.media import (
    collect_media,
    default_cache_dir,
    download_all,
    index_local_photos,
    local_media_dirs,
    thumb_path,
)
from .core.stats import compute
from .core.validation import validate
from .version import __version__

__all__ = ["COMMANDS", "main", "build_parser"]

COMMANDS = ("stats", "validate", "dump", "convert", "media")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="familytree_studio",
        description="GEDCOM studio: headless tools (GUI запускается без аргументов)",
    )
    parser.add_argument("--version", action="version", version=f"FamilyTree Studio {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    stats = subparsers.add_parser("stats", help="статистика по файлу")
    stats.add_argument("file", type=Path)
    stats.add_argument("--top", type=int, default=10, help="сколько фамилий показывать")

    check = subparsers.add_parser("validate", help="проверить целостность")
    check.add_argument("file", type=Path)
    check.add_argument(
        "--max", type=int, default=50, help="максимум выводимых проблем (0 = все)"
    )

    dump = subparsers.add_parser("dump", help="показать строки GEDCOM")
    dump.add_argument("file", type=Path)
    dump.add_argument("--head", type=int, default=5, help="сколько записей уровня 0 вывести")
    dump.add_argument("--ref", default="", help="вывести только запись с этим xref")

    convert = subparsers.add_parser("convert", help="перекодировать/пересохранить")
    convert.add_argument("file", type=Path)
    convert.add_argument("-o", "--out", type=Path, required=True)
    convert.add_argument("--encoding", default="", help="например utf-8, utf-8-sig, cp1251")
    convert.add_argument("--newline", choices=("crlf", "lf", "keep"), default="keep")
    convert.add_argument("--no-backup", action="store_true")

    media = subparsers.add_parser("media", help="скачать фото по URL из OBJE/FILE")
    media.add_argument("file", type=Path)
    media.add_argument("--cache", type=Path, default=None, help="папка кэша (по умолчанию в LOCALAPPDATA)")
    media.add_argument("--limit", type=int, default=0, help="сколько файлов скачать (0 = все)")
    media.add_argument("--timeout", type=float, default=20.0)
    media.add_argument("--dry-run", action="store_true", help="только показать, что будет скачано")
    media.add_argument(
        "--local-dir",
        action="append",
        type=Path,
        default=[],
        help="папка с локальными фото (можно несколько раз)",
    )

    return parser


def _format_line(line) -> str:  # noqa: ANN001
    """Render one GEDCOM line exactly as it is written to the file."""
    return f"{line.level} {line.tag} {line.payload}".rstrip()


def cmd_stats(args: argparse.Namespace) -> int:
    document = GedcomDocument.load(args.file)
    print(f"Файл: {args.file}")
    print(f"Кодировка: {document.encoding}, перевод строки: {document.newline!r}")
    print()
    print(compute(document, top=args.top).as_text())
    if document.warnings:
        print()
        print(f"Замечаний парсера: {len(document.warnings)} (см. familytree-studio validate)")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    document = GedcomDocument.load(args.file)
    issues = validate(document)
    errors = sum(1 for issue in issues if issue.severity == "error")
    warnings = sum(1 for issue in issues if issue.severity == "warning")
    infos = sum(1 for issue in issues if issue.severity == "info")

    limit = len(issues) if args.max <= 0 else min(args.max, len(issues))
    for issue in issues[:limit]:
        print(issue)
        if issue.detail:
            print(f"        {issue.detail}")

    print()
    print(f"Итого: {errors} ошибок, {warnings} предупреждений, {infos} инфо")
    if limit < len(issues):
        print(f"Показаны первые {limit} из {len(issues)} (--max 0 чтобы увидеть все)")
    return 1 if errors else 0


def cmd_dump(args: argparse.Namespace) -> int:
    document = GedcomDocument.load(args.file)
    if args.ref:
        record = document.record(args.ref)
        if record is None:
            print(f"Запись {args.ref} не найдена", file=sys.stderr)
            return 2
        for line in _flatten(record):
            print(_format_line(line))
        return 0

    shown = 0
    for record in document.records.values():
        if shown >= args.head:
            break
        for line in _flatten(record):
            print(_format_line(line))
        shown += 1
    remaining = document.record_count - shown
    if remaining > 0:
        print(f"... ещё {remaining} записей (--head N чтобы показать больше)")
    return 0


def _flatten(line):  # noqa: ANN001, ANN202
    yield line
    for sub_line in line.sub_lines:
        yield from _flatten(sub_line)


def cmd_convert(args: argparse.Namespace) -> int:
    document = GedcomDocument.load(args.file)
    if args.encoding:
        document.encoding = args.encoding
    if args.newline == "crlf":
        document.newline = "\r\n"
    elif args.newline == "lf":
        document.newline = "\n"

    try:
        target = document.save(args.out, backup=not args.no_backup)
    except SaveError as exc:
        print(f"Не удалось сохранить: {exc}", file=sys.stderr)
        return 2

    size = target.stat().st_size
    print(f"Записано: {target} ({size} байт, {document.encoding}, {document.newline!r})")
    return 0


def cmd_media(args: argparse.Namespace) -> int:
    document = GedcomDocument.load(args.file)
    items = collect_media(document)
    remote = [item for item in items if item.remote]

    cache_dir = args.cache or default_cache_dir()
    print(f"Медиа в файле: {len(items)}, из них по URL: {len(remote)}")
    print(f"Кэш: {cache_dir}")

    dirs = list(args.local_dir) or local_media_dirs()
    if dirs:
        index = index_local_photos(dirs)
        persons_with_media = [ref for ref in document.individuals() if document.media(ref)]
        matched = [
            ref
            for ref in persons_with_media
            if thumb_path(document, ref, cache_dir, index) is not None
        ]
        print(
            f"Локальные фото: {len(matched)} из {len(persons_with_media)} персон; "
            f"файлов в индексе: {len(index)}"
        )
        for directory in dirs:
            print(f"  папка: {directory}")

    if args.dry_run:
        for item in remote[:10]:
            print(f"  {item.owner_ref}  {item.url}")
        if len(remote) > 10:
            print(f"  ... ещё {len(remote) - 10}")
        return 0

    results = download_all(document, cache_dir, limit=args.limit, timeout=args.timeout)
    downloaded = sum(1 for result in results if result.status == "downloaded")
    cached = sum(1 for result in results if result.status == "cached")
    failed = [result for result in results if result.status == "failed"]

    for result in results:
        if result.status == "failed":
            print(f"  ОШИБКА {result.item.owner_ref}: {result.detail}", file=sys.stderr)

    print(f"Скачано: {downloaded}, уже в кэше: {cached}, ошибок: {len(failed)}")
    return 1 if failed else 0


_HANDLERS = {
    "stats": cmd_stats,
    "validate": cmd_validate,
    "dump": cmd_dump,
    "convert": cmd_convert,
    "media": cmd_media,
}


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    parser = build_parser()
    args = parser.parse_args(argv)
    handler = _HANDLERS.get(args.command)
    if handler is None:
        parser.print_help()
        return 2
    try:
        return handler(args)
    except FileNotFoundError:
        print(f"Файл не найден: {args.file}", file=sys.stderr)
        return 2
    except GedcomError as exc:
        print(f"Ошибка GEDCOM: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"Ошибка ввода-вывода: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

