---
name: pyside-desktop
description: Соглашения PySide6 для десктоп-приложения FamilyTree Studio: структура окон, сигналы/слоты, QGraphicsView, undo через QUndoStack, темы QSS, потоки, настройки, высокий DPI. Использовать при написании любого кода в src/familytree_studio/ui и src/familytree_studio/app.py. Use when writing or reviewing PySide6/Qt widgets, windows, scenes or themes.
---

# PySide6: соглашения проекта

Версия: **PySide6 6.12.x** (LGPL-3.0, официальные биндинги Qt 6).
Импорт: `from PySide6.QtWidgets import ...`, `QtCore`, `QtGui`.

## Структура

```
src/familytree_studio/
  app.py              # создание QApplication, тема, запуск MainWindow
  ui/
    main_window.py    # QMainWindow: меню, доки, статус-бар, команды
    graph_view.py     # QGraphicsView для дерева/родословной
    person_panel.py   # правая панель редактирования персоны
    photo_gallery.py  # галерея миниатюр и просмотр фото
    raw_editor.py     # дерево GEDCOM-строк и правка payload
    search_panel.py   # левая панель поиска
    theme.py          # палитра + генератор QSS
    models/           # QAbstractItemModel / QAbstractListModel
    dialogs/
```

Правила:

- Никакой бизнес-логики в виджетах: виджеты читают/пишут через `core`.
- Никаких `import fastgedcom` в `ui/` — только наши типы (`core.document`, `core.viewmodel`).
- Один `MainWindow`, панели — `QDockWidget` (перетаскиваемые, сохраняют состояние).
- Состояние окна/доков/недавние файлы — через `QSettings("familytree_studio", "familytree_studio")`.

## Сигналы и данные

- Общение вверх — сигналы: `personSelected = Signal(str)`, `documentChanged = Signal()`.
- `Signal` объявлять на уровне класса, типы — питоновские (`str`, `object`).
- Долгие операции (открытие большого .ged, загрузка медиа) — `QThreadPool` + `QRunnable`
  или `QThread` с worker-объектом; UI-поток не блокировать.
- Для больших списков (100k персон) — `QAbstractListModel` + `QSortFilterProxyModel`,
  а не `QListWidget`.

## Undo/Redo

Два уровня:

1. **Документ** — `GedcomDocument` хранит снимки текста (`core/document.py`).
2. **UI** — `QUndoStack` с командами (`QUndoCommand`), которые вызывают
   `document.capture()/commit()`; `QUndoStack.createUndoAction()` даёт готовые
   пункты меню с корректным enabled-состоянием.

Никогда не менять документ из виджета напрямую без прохождения через команду.

## Рисование дерева

- `QGraphicsView` + `QGraphicsScene`; карточки — наследники `QGraphicsObject`
  (нужны сигналы и анимации).
- Отключать `QGraphicsItem.ItemIsMovable` для карточек — раскладку задаёт `layouts/`.
- Зум: колесо с якорем под курсором, `setTransformationAnchor(AnchorUnderMouse)`,
  ограничение 0.15…3.0.
- Пан: `ScrollHandDrag` по средней/левой кнопке с пробелом.
- Кэш: `setCacheMode(CacheBackground)`, `setViewportUpdateMode(SmartViewportUpdate)`.
- Тени: `QGraphicsDropShadowEffect` — не более ~1 эффекта на карточку (дорого при 500+).
  На больших деревьях тени отключать (`theme.shadows = False` при > 300 карточек).

## Тема

- Тёмная тема по умолчанию, светлая — переключатель.
- QSS собирается из `theme.PALETTES` (dataclass `Palette`), не хардкодить цвета в виджетах.
- Шрифт: системный (Segoe UI / Inter), моноширинный для GEDCOM-строк.
- Все размеры — в логических пикселях; Qt 6 сам делает HiDPI.

## Файлы и настройки

- Пути — `pathlib.Path`, никогда не конкатенировать строки.
- Пользовательские данные (кэш, бэкапы, логи) — `platformdirs.user_data_dir("familytree_studio")`,
  в репозитории — `var/` (в `.gitignore`).
- Диалоги файлов: фильтр `GEDCOM (*.ged *.gedcom *.gdz);;Все файлы (*)`.

## «Проблемы» и масс-исправления

- `core.validation.validate()` — только чтение: коды `DANGLING_REF`, `LINK_INCONSISTENT`,
  `NO_NAME`, `NO_SEX`, `ISOLATED`, `BAD_DATE`, `DEATH_BEFORE_BIRTH`, `EMPTY_FAMILY` и др.
  Сообщения на русском и намеренно не переводятся.
- `core.repair.plan_repairs()` предлагает исправление только там, где оно однозначно:
  висячая ссылка → удалить строку; нет `FAMC`/`CHIL` → добавить обратную ссылку; нет роли
  супруга → `HUSB`/`WIFE` по полу или свободному слоту; нет `SEX` → пол по роли в семье;
  семья без супругов и детей → удалить. Имя, даты, «слишком много супругов» — не трогаем.
- `apply_repair()` перепроверяет предусловия (план мог устареть) и возвращает `False`,
  если исправление уже не нужно; вызывать только внутри `document.edit()`.
- GUI: кнопка «Исправить всё безопасное (N)», двойной клик по строке проблемы; после
  пакета — повторная валидация; `Ctrl+Z` откатывает пакет целиком.

## Доки и минимальные размеры (грабли)

- `QDockWidget` в нижней зоне не двигается мышью, если у раскладки **нет запаса**: окно
  уже стоит на своей минимальной высоте. Минимальную высоту диктует самый высокий жёсткий
  виджет в боковых доках — форма без прокрутки легко даёт 700+ px (в проекте было 1201 px
  у окна и нулевой ход у сепаратора).
- Правило: длинный контент в доке/вкладке — в `QScrollArea` (`widgetResizable=True`,
  `NoFrame`), а в QSS — прозрачный вьюпорт:
  `QScrollArea#id, QScrollArea#id > QWidget > QWidget { background: transparent; border: none; }`
  (иначе в тёмной теме под формой светлая полоса).
- Проверять числами, а не глазами: `window.minimumSizeHint().height()` должен быть меньше
  типичного экрана (≤ 900 px), а `resizeDocks([dock], [dock.height() + 80], Qt.Orientation.Vertical)`
  должен реально менять `dock.height()`.
- В Qt 6 у сепараторов доков **нет виджетов-хэндлов** (`QMainWindow` ловит их сам по зоне
  сепаратора), поэтому в тестах бесполезно искать `QSplitterHandle` — двигайте сепаратор
  QTest-мышью по координатам окна или используйте `resizeDocks()`.

## Запуск и проверки

```powershell
# GUI (проверка окружения не нужна: run.cmd подставляет env FamilyTree)
.\run.cmd "family.ged"
# headless CLI
.\run.cmd stats "family.ged"
# рендер без показа окна (скриншоты для проверки вида)
python tools\screenshot.py --file "family.ged"
```

PySide6 **6.12.1 / Qt 6.12.1** установлен в env `FamilyTree` (проверено по запросу
пользователя 2026-12-12). Установка — по протоколу `install-protocol`.

## Offscreen-рендер и шрифты (важно)

`QT_QPA_PLATFORM=offscreen` на Windows **не находит системные шрифты** (`QFontDatabase.families()`
возвращает 0), и весь текст рисуется «квадратиками». Лечится до создания `QApplication`:

```python
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QPA_FONTDIR"] = r"C:\Windows\Fonts"   # 0 -> 52 семейства
```

Так сделано в `tools/screenshot.py` и `tests/test_ui_smoke.py`. Без этого скриншоты
бесполезны для визуальной проверки, хотя layout считается корректно.

## Режим презентации и локализация

- `F11` — `MainWindow.toggle_presentation()`: сохраняет `saveState()`, скрывает меню,
  тулбар, статус-бар и доки, включает `showFullScreen()`; `Esc` возвращает всё назад.
  В презентации граф сразу `fit_to_view()`, анимации остаются включёнными.
- Язык: `i18n.install_translator(app, "ru"|"en")` читает `assets/i18n/fts_<lang>.qm`.
  Флаг `--lang en`, значение хранится в `ui/language`. Если `.qm` нет — русский фолбэк.
- Пока строки не обёрнуты в `self.tr(...)`, каталоги пустые; порядок работ —
  `assets/i18n/README.md`.

## Локализация (Qt Linguist)

- Строки интерфейса обёрнуты в `self.tr(...)`; контекст — класс (`MainWindow`,
  `PersonPanel`, `GraphView`).
- **lupdate не видит `.py` без `-extensions py`** — иначе «Found 0 source text(s)»:

```powershell
pyside6-lupdate -extensions py -recursive src -ts assets\i18n\fts_ru.ts assets\i18n\fts_en.ts -no-obsolete
python tools\build_translations.py     # словарь EN -> fts_en.ts -> lrelease -> fts_en.qm
```

- Переводы держим в `tools/build_translations.py`, а не в 100 кликах Linguist; `.ts`
  остаётся стандартным файлом.
- **Смена языка — без перезапуска.** `i18n.install_translator(app, lang)` снимает прежний
  переводчик и грузит новый; `MainWindow.changeEvent(QEvent.LanguageChange)` вызывает
  `retranslate()`. Любой новый виджет с текстом обязан иметь `retranslate()` и вызывать
  его из `MainWindow.retranslate()` (меню, доки, вкладки, действия, статус-строка,
  `PersonPanel`, `PhotoGallery`/`PhotoViewer`, `RawEditor`).
- `retranslate()` должен быть идемпотентным и защищённым от рекурсии
  (`self._retranslating`): установка переводчика сама рассылает `LanguageChange`.
- В `self.tr()` нельзя передавать переменную — lupdate не извлечёт строку; пишите литерал
  (`self.tr("Открыть…")`), а не `self.tr(label)`.
- Подписи форм нельзя создавать «безымянно» (`form.addRow(self.tr("Имя"), widget)`):
  QLabel внутри `QFormLayout` потом не перевести. Держите ссылки (`self._label(key, text)`)
  и обновляйте их в `retranslate()`.

## Иконки

`assets/icons/*.svg` (24×24, stroke `#93A0B5`) грузятся через `QIcon`:

```python
def _load_icon(name: str) -> QIcon:
    path = ICONS_DIR / f"{name}.svg"
    return QIcon(str(path)) if path.is_file() else QIcon()
```

Иконки нейтрального цвета читаются и на тёмной, и на светлой теме — не привязывайте их
к палитре, иначе придётся перерисовывать при смене темы.

## Фоновые задачи по таймеру (автосохранение)

- Периодические задачи — `QTimer(self)` с `Qt.TimerType.CoarseTimer`; интервал из
  `QSettings` (`autosave/minutes`), состояние — `autosave/enabled`.
- Работа таймера не должна менять модель «пользователь сохранил файл»:
  `GedcomDocument.autosave()` пишет копию атомарно, но **не** сбрасывает `dirty`
  и **не** меняет `path`; после настоящего `save()` копия удаляется.
- Индикатор — `QLabel` через `statusBar().addPermanentWidget(...)`; текст короткий
  («Автосохранение: 5 мин», «Автосохранено: 10:53»), путь к копии — в `setToolTip`.
- Тест таймера не ждёт срабатывания: вызывайте слот напрямую (`run_autosave()`),
  а `isActive()`/`interval()` проверяйте после `set_autosave_enabled/interval`.

## Читаемость: размеры, шрифты, чек-лист

- Глобальное правило QSS `QWidget {{ font-size: 13px; }}` **перебивает** `setFont()` /
  `setPointSizeF()`. Если нужен крупнее/моноширинный шрифт — задавайте его в QSS по
  `objectName`, иначе Qt отдаст `pixelSize()=13`, `pointSizeF()=-1`:

```css
QTreeWidget#raw_tree  { font-family: "Consolas", monospace; font-size: 14px; }
QLineEdit#raw_payload { font-family: "Consolas", monospace; font-size: 14px; }
QTreeWidget#raw_tree::item { padding: 3px 4px; }
```

- Доки: `QDockWidget.setMinimumHeight(260)` + при первом показе
  `resizeDocks([dock], [max(320, min(520, height()//3))], Qt.Orientation.Vertical)`.
  180 px хватало на три строки и ни одного значения — так делать нельзя.
- Табличные виджеты: `setUniformRowHeights(False)` + padding в QSS, `setIndentation(16)`.
- Правка «по двойному клику в ячейке» неочевидна: дублируйте её явным полем ввода с
  подписью («Строка: 1 NAME»), кнопками «Применить/Отмена» и `returnPressed`.
- После перерисовки дерева сохраняйте выбор: `TrueLine` живёт в документе, поэтому
  найдите элемент по **идентичности** (`item.data(...) is line`), а не по тексту.
- Каждая итерация с GUI заканчивается проверкой по `docs/05-ui-checklist.md`:
  `tools/screenshot.py` печатает размер окна, число карточек и высоту дока — эти числа
  идут в отчёт. В тестах держите пороги (`dock >= 260`, `font.pixelSize() >= 14`).

## Частые ошибки

- Забыть `QApplication` до создания виджетов → падение.
- Держать ссылку на локальный объект-диалог → сборка мусора, окно исчезает.
- Обновлять сцену из worker-потока → креш; только через сигнал в UI-поток.
- `QGraphicsScene.clear()` каждый кадр → мерцание; двигать существующие items.
