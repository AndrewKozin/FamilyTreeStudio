"""Проверка round-trip: что FamilyTree Studio прочитал и что он запишет обратно.

    python tools/roundtrip_check.py "family.ged"
    python tools/roundtrip_check.py FILE --strict      # требовать байт-в-байт
    python tools/roundtrip_check.py FILE --save-to var/rebuilt.ged

Логика: GEDCOM 5.5.1 не считает хвостовые пробелы значимыми, а ``fastgedcom``
делает ``rstrip()`` при разборе. Поэтому по умолчанию «эквивалентно» = совпадает
после удаления хвостовых пробелов и нормализации перевода строки. Реальные потери
(другой порядок, пропавшие теги, изменённые значения) показываются как diff.
"""

from __future__ import annotations

import argparse
import difflib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from familytree_studio.core.document import GedcomDocument  # noqa: E402


def _lines(text: str) -> list[str]:
    return text.replace("\r\n", "\n").replace("\r", "\n").splitlines()


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    parser = argparse.ArgumentParser(description="GEDCOM round-trip check")
    parser.add_argument("file", type=Path)
    parser.add_argument("--save-to", type=Path, default=None)
    parser.add_argument("--max-diff", type=int, default=40)
    parser.add_argument("--strict", action="store_true", help="требовать точного совпадения")
    args = parser.parse_args(argv)

    document = GedcomDocument.load(args.file)
    rebuilt_lines = _lines(document.to_text())

    raw = args.file.read_bytes()
    original_text = raw.decode(document.encoding, errors="replace")
    original_lines = _lines(original_text)

    print(f"Файл:       {args.file}")
    print(f"Кодировка:  {document.encoding}  newline={document.newline!r}")
    print(f"Записей:    {document.record_count}  персон: {document.individual_count}")
    print(f"Замечаний:  {len(document.warnings)}")

    same_length = len(original_lines) == len(rebuilt_lines)
    whitespace_only = 0
    if same_length:
        for before, after in zip(original_lines, rebuilt_lines):
            if before != after and before.rstrip() == after.rstrip():
                whitespace_only += 1

    diff = list(
        difflib.unified_diff(
            [line.rstrip() for line in original_lines],
            [line.rstrip() for line in rebuilt_lines],
            fromfile="original",
            tofile="rebuilt",
            lineterm="",
        )
    )

    status = 0
    if not same_length:
        print(f"Строк: было {len(original_lines)}, стало {len(rebuilt_lines)} — расхождение!")
        status = 1
    elif diff:
        print(f"Потеря данных: {len(diff)} строк diff (показаны первые {args.max_diff})")
        for line in diff[: args.max_diff]:
            print(line)
        status = 1
    elif args.strict and whitespace_only:
        print(f"Строгий режим: {whitespace_only} строк отличаются хвостовыми пробелами")
        status = 1
    else:
        print(
            "Round-trip: эквивалентно"
            + (f" (нормализовано хвостовых пробелов: {whitespace_only})" if whitespace_only else "")
        )

    if args.save_to:
        saved = document.save(args.save_to, backup=False)
        print(f"Сохранено для сравнения: {saved}")

    return status


if __name__ == "__main__":
    raise SystemExit(main())



if __name__ == "__main__":
    raise SystemExit(main())
