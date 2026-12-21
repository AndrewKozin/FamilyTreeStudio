# FamilyTree Studio — десктопная студия GEDCOM

[![tests](https://github.com/AndrewKozin/FamilyTreeStudio/actions/workflows/tests.yml/badge.svg)](https://github.com/AndrewKozin/FamilyTreeStudio/actions/workflows/tests.yml)

Настольное приложение для работы с файлами `*.ged`: удобное редактирование, безопасное
сохранение и интерактивный просмотр родословного дерева.

- **Формат**: GEDCOM 5.5.1 (чтение/запись, round-trip без потерь), GEDCOM 7.0 — чтение как текста.
- **Движок**: [`fastgedcom`](https://github.com/GatienBouyer/fastgedcom) 1.2 (MIT) + своя обёртка.
- **UI**: PySide6 6.x (Qt 6, LGPL) + `QGraphicsView`.
- **Платформы**: Windows (проверено на Python 3.11); CLI работает и на Linux/macOS.

> Статус: **0.4.0 alpha** — ядро документа, раскладки графа, CLI
> (`stats`, `validate`, `dump`, `convert`, `media`), GUI с презентационным режимом,
> редактированием родства, иконками, локальными фото, галереей с управлением,
> raw-редактором GEDCOM и RU + EN интерфейсом.
> Round-trip проверен на экспорте MyHeritage: **0 потерь данных**.
> Цифры и журнал прогонов — в [`docs/03-status.md`](docs/03-status.md).

## Продуктовые решения (зафиксированы)

| Вопрос | Решение |
| --- | --- |
| Название | **FamilyTree Studio** (пакет `familytree_studio`, консоль `familytree-studio`) |
| Главный «эффект» | **полноэкранный презентационный режим** — `F11`, `Esc` для выхода |
| Глубина графа | 3 поколения вверх / 2 вниз (настраивается в коде, позже — в настройках) |
| Фотографии | локальная папка с фото (меню «Файл → Папка с фотографиями…», `FTS_MEDIA_DIRS`) и кэш загрузок `OBJE/FILE` |
| Языки | RU + EN, инфраструктура Qt Linguist (`assets/i18n`, `i18n.py`) |

## Возможности GUI

- Три раскладки: песочные часы (3 вверх / 2 вниз), предки, потомки; `Alt+1/2/3`.
- **F11 — презентация**: полноэкранный граф без меню, панелей и статус-бара, `Esc` — выход.
- **Редактирование родства** из панели: `+ Отец`, `+ Мать`, `+ Супруг(а)`, `+ Ребёнок`,
  `Удалить персону…` — ссылки `FAMC`/`FAMS`/`CHIL` обновляются синхронно, всё отменяется `Ctrl+Z`.
- **Аватары**: если фото есть в кэше (`%LOCALAPPDATA%\FamilyTreeStudio\media`,
  переопределяется `FTS_MEDIA_CACHE`) или в локальной папке с фотографиями
  («Файл → Папка с фотографиями…», настройка `media/dirs`, `FTS_MEDIA_DIRS`),
  рисуется круглая фотография, иначе инициалы.
- **Галерея фото**: вкладка «Фото» (или `F4`) показывает все `OBJE` персоны
  миниатюрами, двойной клик открывает просмотр с навигацией и зумом; клик по аватару
  на карточке сразу открывает фото. Работает офлайн, без сети; отсутствующие локально
  снимки остаются плейсхолдерами с подсказкой, где подключить папку.
- **Управление фото** (кнопки под сеткой и контекстное меню): «Добавить фото…»
  (`Ctrl+Shift+P`) — локальный файл становится `OBJE` персоны; «Удалить» — убирает
  выбранный снимок; «Сделать основным» — переставляет `OBJE` первым, и аватар на
  карточке меняется; «Показать в папке» открывает каталог с файлом. Всё — один `Ctrl+Z`.
- **Raw-редактор GEDCOM** (`Ctrl+R`): нижний док с деревом всех записей и подстрок;
  правка значения в явном поле «Значение» («Применить/Отмена») или двойным кликом;
  «+ Подстрока» и «Удалить строку». Док не ниже 260 px, моноширинный шрифт 14 px.
  Уровни и xref записи защищены, многострочные значения — через `CONT`.
- **Автосохранение**: каждые N минут (по умолчанию 5) рядом с файлом пишется
  `*.autosave.ged`, в статус-баре видно «Автосохранение: 5 мин» / «Автосохранено: 10:53».
  При открытии файла с более свежей аварийной копией приложение предложит её восстановить.
  Настройки — «Инструменты → Автосохранение / Интервал автосохранения…».
- **Масс-исправления** (`F7` → вкладка «Проблемы»): кнопка «Исправить всё безопасное (N)»
  снимает висячие ссылки, достраивает `CHIL`/`FAMC`/роли супругов и выводит пол из роли
  в семье. Рискованные случаи (нет имени, странные даты) не трогаются; один `Ctrl+Z`
  откатывает весь пакет.
- Иконки тулбара (`assets/icons/*.svg`), тёмная и светлая темы, поиск, панель «Проблемы».
- **RU + EN**: `--lang en`, меню «Вид → Русский/English» — язык меняется **без перезапуска**
  (`retranslate()` во всех панелях), каталоги в `assets/i18n` (`fts_en.ts` / `fts_en.qm`).

## Скриншоты

Кадры сняты в offscreen-режиме с синтетической фикстуры
[`tests/fixtures/mini.ged`](tests/fixtures/mini.ged) — реальных родословных данных
на них нет.

![Граф, тёмная тема](docs/screenshots/graph.png)

| Raw-редактор GEDCOM | Панель «Проблемы» |
| --- | --- |
| ![Raw-редактор GEDCOM](docs/screenshots/graph-raw.png) | ![Панель «Проблемы»](docs/screenshots/graph-problems.png) |
| **Светлая тема** | **Презентация (`F11`)** |
| ![Светлая тема](docs/screenshots/graph-light.png) | ![Презентация F11](docs/screenshots/graph-presentation.png) |

![English UI](docs/screenshots/graph-en.png)

Пересобрать кадры:

```powershell
python tools\screenshot.py --file tests\fixtures\mini.ged --out docs\screenshots
```

## Почему не `gedcompy`

Старый прототип использовал `gedcompy` — проект 2014 года под Python 2, без поддержки
кодировок, падающий на нестандартных строках MyHeritage и не умеющий безопасно сохранять.
Подробный разбор и сравнение пяти библиотек: [`docs/00-research-gedcom-libraries.md`](docs/00-research-gedcom-libraries.md).
Архивный пример лежит в [`legacy/gedcompy_demo.py`](legacy/gedcompy_demo.py) и не
используется приложением.

## Структура

```
FamilyTree/
├─ .cline/                        # правила и скиллы агента (Cline)
│  ├─ rules/00-install-protocol.md
│  └─ skills/
│     ├─ install-protocol/         # правило №1: не проверять завершение установки
│     ├─ gedcom-domain/            # 5.5.1/7.0, имена, даты, MyHeritage
│     ├─ gedcom-roundtrip/         # безопасное сохранение, undo, бэкапы
│     ├─ pyside-desktop/           # соглашения PySide6
│     └─ graph-visuals/            # визуальный язык графа
├─ docs/
│  ├─ 00-research-gedcom-libraries.md
│  ├─ 01-architecture.md
│  ├─ 02-roadmap.md
│  ├─ 03-status.md
│  ├─ 04-handoff.md
│  ├─ 05-ui-checklist.md
│  ├─ screenshots/                 # PNG-кадры для README (из tests/fixtures/mini.ged)
│  ├─ adr/0001-ui-toolkit.md
│  ├─ adr/0002-gedcom-library.md
│  └─ ui/design-language.md
├─ src/familytree_studio/
│  ├─ app.py                       # точка входа GUI
│  ├─ cli.py                       # headless: stats / validate / dump / convert / media
│  ├─ core/                        # документ, имена, даты, валидация, статистика, медиа
│  ├─ layouts/                     # чистая геометрия графа (без Qt)
│  └─ ui/                          # окно, граф-вид, панели, тема
├─ tests/                          # unittest/pytest, фикстура tests/fixtures/mini.ged
├─ assets/                         # иконки, каталоги переводов
├─ tools/                          # вспомогательные скрипты (bench, roundtrip, скриншоты)
├─ var/                            # кэш, логи, бэкапы (не в git)
├─ legacy/                         # архивный пример на gedcompy
├─ main.py                         # лаунчер: сам находит интерпретатор проекта
├─ run.cmd / run.ps1               # обёртки запуска для Windows
├─ pyproject.toml
├─ requirements.txt / requirements-dev.txt
├─ LICENSE
└─ README.md
```

## Быстрый старт

```powershell
# 1. окружение и зависимости (оценка: 3–6 мин, ~250 МБ; PySide6 тянет Qt-рантайм)
python -m venv .venv
.\.venv\Scripts\activate
python -m pip install -r requirements.txt

# 2. GUI с файлом (F11 — презентация, Esc — выход)
python main.py tests\fixtures\mini.ged

# 3. headless-команды
python main.py stats tests\fixtures\mini.ged
python main.py validate tests\fixtures\mini.ged
python main.py media tests\fixtures\mini.ged --dry-run

# 4. скриншоты без показа окна (проверка визуала, RU/EN)
python tools\screenshot.py --file tests\fixtures\mini.ged
python tools\screenshot.py --file tests\fixtures\mini.ged --lang en

# 5. тесты (ядро, раскладки, медиа, ремонт, headless GUI)
python -m unittest discover -s tests -v
```

Обёртки `run.cmd` / `run.ps1` делают то же самое: берут `python` из PATH или
интерпретатор из переменной `FTS_PYTHON`:

```powershell
.\run.cmd "tests\fixtures\mini.ged"
.\run.cmd stats "tests\fixtures\mini.ged"
$env:FTS_PYTHON = "C:\path\to\envs\FamilyTree\python.exe"
```

### Если `python main.py` пишет «No module named 'fastgedcom'»

Значит, запущен интерпретатор без зависимостей проекта (системный Python, msys2 и т. п.).
Порядок поиска интерпретатора в `main.py`:

1. переменная окружения `FTS_PYTHON` (если файл существует);
2. соседний venv в корне репозитория: `.venv`, `venv`, `env`;
3. если ничего не найдено — используется текущий Python.

Если текущий интерпретатор системный (не venv/conda) и в нём нет зависимостей, лаунчер
один раз перезапускается в найденном и печатает об этом в stderr. Отключить перезапуск:
`$env:FTS_NO_RELAUNCH=1`.

> Свои абсолютные пути к интерпретатору в репозиторий не коммитьте — держите их
> в `FTS_PYTHON` (или в личных настройках IDE).

## Скрипты CLI

| Команда | Что делает |
| --- | --- |
| `stats FILE` | записи, персоны, семьи, распределение по полу, топ фамилий, полнота |
| `validate FILE` | висячие ссылки, рассинхрон FAMC/FAMS, пустые имена, странные даты |
| `dump FILE --head N` | первые N записей в текстовом виде (для отладки) |
| `convert FILE -o OUT --encoding utf-8` | перекодировать/перенести, сохранив структуру |
| `media FILE --dry-run` | какие фото по URL есть в файле |
| `media FILE --limit 20` | скачать фото в кэш (`%LOCALAPPDATA%\FamilyTreeStudio\media`) |
| `media FILE --local-dir DIR` | посмотреть покрытие по локальной папке с фотографиями |

## Данные и приватность

Репозиторий не содержит реальных родословных данных. Что именно исключено
(см. [`.gitignore`](.gitignore)):

- `*.ged` — любые GEDCOM-файлы (кроме синтетической фикстуры `tests/fixtures/mini.ged`);
- `*.ged.bak-*`, `*.ged.bak`, `*.autosave.ged`, `backups/` — резервные копии;
- `var/` — кэш, логи, скриншоты, черновики;
- `Secret.txt`, `*.secret`, `secrets/` — секреты;
- `myheritage/` — локальные архивы фотографий.

Правила для контрибьюторов:

1. Не коммитьте настоящие `.ged`, фото родственников и личные заметки — ни в коммиты,
   ни в Issues/PR, ни в Wiki/Releases.
2. Для примеров и тестов используйте `tests/fixtures/mini.ged` (вымышленная семья).
3. Машинные пути и e-mail в код не вшиваются: интерпретатор — через `FTS_PYTHON`,
   папка с фото — через `media/dirs` или `FTS_MEDIA_DIRS`.
4. `.gitignore` не спасает файл, уже попавший в историю: если реальный файл случайно
   закоммичен, историю надо переписать (`git filter-repo`) и сменить секреты.

### Фото MyHeritage: что важно знать

- В экспорте MyHeritage `OBJE/FILE` — это подписанные URL `sites-cf.mhcache.com`
  с истекающим сроком; со временем ссылки перестают работать.
- Идентификатор фото лежит в `_PHOTO_RIN MH:P<id>`, а файлы локального архива
  называются `P<id>_<w>_<h>.jpg` — сопоставление идёт по id, а не по имени URL.
- Кэш и скачивание реализованы и покрыты тестами (stub-opener). Если сеть до MyHeritage
  недоступна, работает офлайн-вариант: «Файл → Папка с фотографиями…».

```powershell
# разово посмотреть покрытие по локальной папке
python main.py media "family.ged" --local-dir "D:\FamilyPhotos"

# в GUI: Файл → Папка с фотографиями…  (запоминается в настройках media/dirs)
python main.py "family.ged"
```

## Документация

- **Старт нового чата — [`docs/04-handoff.md`](docs/04-handoff.md)** (всё, что нужно знать сразу)
- **Текущий статус и цифры** — [`docs/03-status.md`](docs/03-status.md)
- История изменений — [`CHANGELOG.md`](CHANGELOG.md)
- Архитектура и потоки данных — [`docs/01-architecture.md`](docs/01-architecture.md)
- План работ — [`docs/02-roadmap.md`](docs/02-roadmap.md)
- **Чек-лист проверки интерфейса** — [`docs/05-ui-checklist.md`](docs/05-ui-checklist.md)
- Визуальный язык — [`docs/ui/design-language.md`](docs/ui/design-language.md)
- Решения (ADR) — [`docs/adr/`](docs/adr)
- Правила и скиллы агента — [`.cline/README.md`](.cline/README.md),
  протокол установки — [`.cline/rules/00-install-protocol.md`](.cline/rules/00-install-protocol.md)

## Лицензия

Код проекта — MIT, см. [`LICENSE`](LICENSE). Зависимости: `fastgedcom` — MIT,
`PySide6` — LGPL-3.0 (динамическая линковка), спецификация GEDCOM 7.0 — Apache-2.0.


