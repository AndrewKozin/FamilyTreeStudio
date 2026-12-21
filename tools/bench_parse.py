"""Замер ключевых операций на реальном файле (без Qt).

    python tools/bench_parse.py "family.ged"
    python tools/bench_parse.py FILE --repeat 5

Показывает: чтение файла, индекс родства, сборку карточек, раскладку «песочные часы»
и валидацию. Требует только fastgedcom.
"""

from __future__ import annotations

import argparse
import statistics
import sys
import time
from pathlib import Path
from typing import Callable, TypeVar

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from familytree_studio.core.document import GedcomDocument  # noqa: E402
from familytree_studio.core.stats import compute  # noqa: E402
from familytree_studio.core.validation import validate  # noqa: E402
from familytree_studio.core.viewmodel import build_cards  # noqa: E402
from familytree_studio.layouts import layout_ancestors, layout_descendants, layout_hourglass  # noqa: E402

T = TypeVar("T")


def measure(label: str, func: Callable[[], T], repeat: int = 3) -> tuple[T, float]:
    samples: list[float] = []
    result: T | None = None
    for _ in range(repeat):
        started = time.perf_counter()
        result = func()
        samples.append((time.perf_counter() - started) * 1000.0)
    best = min(samples)
    median = statistics.median(samples)
    print(f"{label:<34s} best {best:8.1f} ms   median {median:8.1f} ms")
    return result, best  # type: ignore[return-value]


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    parser = argparse.ArgumentParser(description="Benchmark FamilyTree Studio core")
    parser.add_argument("file", type=Path)
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args(argv)

    document, _ = measure("load (parse + encoding)", lambda: GedcomDocument.load(args.file), args.repeat)
    print(
        f"  записей: {document.record_count}, персон: {document.individual_count}, "
        f"семей: {document.family_count}, замечаний: {len(document.warnings)}"
    )

    first_ref = next(document.individuals(), "")
    measure("FamilyLink index (parents/children)", lambda: (document.parents(first_ref), document.children(first_ref)), args.repeat)
    model, _ = measure("view model (cards)", lambda: build_cards(document), args.repeat)
    measure("validate", lambda: validate(document), args.repeat)
    measure("stats", lambda: compute(document), args.repeat)

    if first_ref:
        measure("layout ancestors (3)", lambda: layout_ancestors(model, first_ref, 3), args.repeat)
        measure("layout descendants (2)", lambda: layout_descendants(model, first_ref, 2), args.repeat)
        layout, _ = measure("layout hourglass (3/2)", lambda: layout_hourglass(model, first_ref, 3, 2), args.repeat)
        print(f"  карточек в кадре: {len(layout.boxes)}, связей: {len(layout.edges)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
