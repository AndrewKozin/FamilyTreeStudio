# tools

Вспомогательные скрипты разработки (не входят в пакет `familytree-studio`).

| Скрипт | Назначение |
| --- | --- |
| `roundtrip_check.py` | сравнить исходный `.ged` с тем, что FamilyTree Studio запишет обратно (diff, `--strict` = байт-в-байт) |
| `bench_parse.py` | замер load / индекса родства / карточек / валидации / раскладок |
| `screenshot.py` | offscreen-рендер окна в PNG: обычный режим, светлая тема, презентация, галерея/просмотр фото, raw-редактор с полем «Значение», `--lang en` |
| `build_translations.py` | заполнить `fts_en.ts` переводами из словаря `EN` и собрать `fts_en.qm` |

Запуск (окружение проекта):

```powershell
python tools\roundtrip_check.py "family.ged"
python tools\bench_parse.py "family.ged"
python tools\screenshot.py --file "family.ged" --lang en
python tools\build_translations.py
```

`bench_parse.py` (2026-12-12, реальный экспорт MyHeritage): load 16.7 мс, карточки 6.3 мс,
валидация 9.2 мс, раскладка ≤ 0.2 мс.

`screenshot.py` пишет кадры в `var/logs/` (`graph.png`, `graph-en.png`, `graph-light.png`,
`graph-presentation.png`, `graph-gallery.png`, `photo-viewer.png`, `graph-raw.png`,
`graph-problems.png` и их `-en` версии), печатает число карточек/связей и высоту дока
raw-редактора. Не забывает про `QT_QPA_FONTDIR` для offscreen-шрифтов. Результат
сверяется по чек-листу `docs/05-ui-checklist.md`.

Кадры для README снимаются только с синтетической фикстуры и пишутся в `docs/screenshots/`:

```powershell
python tools\screenshot.py --file tests\fixtures\mini.ged --out docs\screenshots
```

Кадры галереи и просмотра фото (`graph-gallery*.png`, `photo-viewer*.png`) выходят
осмысленными только на файле, у фокусной персоны которого есть `OBJE`: в фикстуре
фото есть лишь у `@I7@`, поэтому эти кадры в `docs/screenshots/` не входят.

`build_translations.py` — единственное место, где живут английские переводы; после
добавления новых `tr()`-строк сначала запускается `pyside6-lupdate -extensions py`,
потом этот скрипт (он же вызывает `lrelease`).
