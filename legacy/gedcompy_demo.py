"""Старый пример работы с gedcompy (архив).

Оставлен только как история решения: `gedcompy` не поддерживает кодировки,
падает на нестандартных строках MyHeritage и не умеет безопасно сохранять файл.
Актуальный код: `src/familytree_studio/` (fastgedcom + PySide6).

    python legacy/gedcompy_demo.py family.ged
"""

import sys

from gedcompy import gedcom

GED_PATH = sys.argv[1] if len(sys.argv) > 1 else "family.ged"


def main() -> None:
    gedcomfile = gedcom.parse(GED_PATH)
    for person in gedcomfile.individuals:
        try:
            firstname, lastname = person.name
        except Exception as exc:  # gedcompy бросает Exception на нестандартных именах
            print(f"Skipped malformed name: {exc}")
            continue
        print(f"{firstname} {lastname}".strip())


if __name__ == "__main__":
    main()
