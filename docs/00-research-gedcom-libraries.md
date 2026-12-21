# Исследование: чем читать/писать GEDCOM в Python (декабрь 2026)

Проверялись актуальные версии на PyPI/GitHub. Цель — библиотека, которая умеет не только
читать, но и **безопасно сохранять** файл, не теряя незнакомые теги (MyHeritage, Ancestry).

## Сводная таблица

| Библиотека | Версия / дата | Лицензия | Python | Чтение | Запись | GEDCOM | Комментарий |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **fastgedcom** | 1.2.0 / 09.11.2026 | MIT | ≥3.10 | да, толерантный `parse()` + warnings | **да**, `document.get_source()` | 5.5/5.5.1 (7.0 — как текст) | линейная модель, `FamilyLink`, быстрейшая по бенчмаркам, ANSEL через extra |
| ged4py | 0.5.5 / 08.09.2026 | MIT | ≥3.11 | да, быстрый, ANSEL/UTF-8 | **нет** (read-only) | 5.5.1 | отличный ридер, но не редактор |
| python-gedcom | 1.1.0 / 13.02.2026 | **GPL-2.0** | 3.x | да, есть нестрогий режим | нет стабильного writer | 5.5 (заявлено) | GPL заражает проект; API на элементах |
| gedcompy (в репозитории) | ~0.2 / 2014–2015 | GPL-3.0 | Python 2 (через `six`) | да | да, но ломается | 5.5 | мёртвый проект, `open()` без кодировки, падает на реальных файлах |
| Gramps (как референс) | 6.x | GPL-2.0 | ≥3.10, GTK | да | да | 5.5.1 + частично 7.0 | полноценное приложение, не библиотека; полезен как эталон edge-cases |

## Почему `from gedcompy import gedcom` — плохой выбор

1. **Возраст**: последняя активность — 2014–2015, Python 2, зависимость `six`.
2. **Кодировки**: `parse_filename()` делает `open(filename, 'r')` без `encoding` — на
   Windows это cp1251, а файл в UTF-8 → «кракозябры» или `UnicodeDecodeError`.
3. **Строгость**: любая нестандартная строка → `NotImplementedError(line)`; файл
   MyHeritage с `1 RESI / 2 EMAIL user@example.com` или `0 @A1@ ALBUM` не откроется.
4. **Сохранение**: `save()` отказывается перезаписывать существующий файл, всегда пишет
   UTF-8 без BOM и `\n`, теряя исходную кодировку/перевод строки.
5. **API**: `person.name` бросает `Exception` при числе слэшей ≠ 2, `sex` падает при
   отсутствии `SEX`. Для GUI-редактора это ежедневные падения.

Вывод: годится только как учебный пример.

## Почему fastgedcom

- **Round-trip**: модель — это сами строки (`TrueLine(level, tag, payload, sub_lines)`),
  `Document.get_source()` собирает файл обратно. Неизвестные теги (`_UID`, `RIN`,
  `ALBUM`, `_RTLSAVE`) остаются на месте.
- **Толерантность**: `parse(lines)` не падает, а собирает `ParsingWarning`
  (`DuplicateXRefWarning`, `LevelInconsistencyWarning`, ...) — это готовый источник
  для панели «Проблемы».
- **Родство**: `FamilyLink` строит индексы `parents`/`unions` один раз — идеально для
  графа и навигации.
- **Кодировки**: `guess_encoding()` учитывает BOM, `CHAR`, ANSEL.
- **Лицензия MIT** — можно распространять приложение как угодно.
- **Производительность**: заявлена и подтверждается линейным парсингом; наш файл
  (4 279 строк) — доли секунды.

Ограничения, которые берём на себя:
- нет типизированной доменной модели → пишем тонкую обёртку `core/document.py`;
- `CONC/CONT` нужно разворачивать самим (`payload_with_cont` есть в `Line`);
- нет валидатора → `core/validation.py`;
- 7.0 поддерживается лишь как текст → в roadmap отдельная фаза.

**Итог:** `fastgedcom` + собственная обёртка. `ged4py` держим в уме как внешний
верификатор (сравнить, что мы прочитали, с независимым парсером) — опциональная dev-зависимость.

## UI-стек

| Вариант | Вердикт |
| --- | --- |
| **PySide6 6.12.1** (01.12.2026, LGPL-3.0) | выбрано: Qt Widgets + QGraphicsView, офлайн, официальные биндинги, LGPL позволяет закрытый код при динамической линковке |
| PyQt6 | GPL-3.0 или коммерческая лицензия — хуже для распространения |
| Tkinter | нет нормального зума/анимаций, вид «из 2005» |
| pywebview/QWebEngine + D3 | +150 МБ, два рантайма, сложнее упаковка |
| Qt Quick/QML | задел на «презентационный режим», но два языка |

Детали: `docs/adr/0001-ui-toolkit.md`, `docs/adr/0002-gedcom-library.md`,
`.cline/skills/graph-visuals/docs/viewer-options.md`.

## Источники

- fastgedcom: https://pypi.org/project/fastgedcom/ , https://github.com/GatienBouyer/fastgedcom
- ged4py: https://pypi.org/project/ged4py/ , https://ged4py.readthedocs.io/
- python-gedcom: https://pypi.org/project/python-gedcom/ , https://nickreynke.github.io/python-gedcom/
- gedcompy: https://pypi.org/project/gedcompy/ (в репозитории — git-клон `gedcompy/`)
- GEDCOM 7.0.18 (17.02.2026): https://gedcom.io/specifications/FamilySearchGEDCOMv7.html
- Gramps: https://github.com/gramps-project/gramps
- PySide6: https://pypi.org/project/PySide6/
