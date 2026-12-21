"""Сборка английского каталога переводов: fts_en.ts -> fts_en.qm.

Источник истины — `assets/i18n/fts_en.ts` (его же можно править в Qt Linguist).
Скрипт заполняет стандартные переводы, чтобы не делать это вручную 100 раз.

    python tools/build_translations.py
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TS_EN = ROOT / "assets" / "i18n" / "fts_en.ts"


def _find_lrelease() -> Path | None:
    """lrelease из того же окружения, что и текущий Python, либо из PATH."""
    candidates = [
        Path(sys.executable).with_name(name)
        for name in ("pyside6-lrelease.exe", "pyside6-lrelease")
    ]
    found = shutil.which("pyside6-lrelease")
    if found:
        candidates.append(Path(found))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


LRELEASE = _find_lrelease()

EN: dict[str, str] = {
    # GraphView
    "Фокус": "Focus",
    "Родители": "Parents",
    "Деды": "Grandparents",
    "Прадеды": "Great-grandparents",
    "Прапрадеды": "Great-great-grandparents",
    "5-е поколение": "5th generation",
    "6-е поколение": "6th generation",
    "Дети": "Children",
    "Внуки": "Grandchildren",
    "Правнуки": "Great-grandchildren",
    "Праправнуки": "Great-great-grandchildren",
    "5-е поколение вниз": "5th generation down",
    # MainWindow
    "Поиск: фамилия, имя, место…": "Search: surname, given name, place…",
    "Персоны": "People",
    "Персона": "Person",
    "Проблемы": "Issues",
    "Редактор": "Editor",
    "Файл не открыт": "No file open",
    "Ctrl+O — открыть · Ctrl+колесо — зум · средняя кнопка — панорама · F11 — презентация":
        "Ctrl+O open · Ctrl+wheel zoom · middle button pan · F11 presentation",
    "Открыть…": "Open…",
    "Сохранить": "Save",
    "Сохранить как…": "Save as…",
    "Выход": "Quit",
    "Отменить": "Undo",
    "Повторить": "Redo",
    "Проверить целостность": "Validate",
    "Вписать в окно": "Fit to window",
    "Приблизить": "Zoom in",
    "Отдалить": "Zoom out",
    "Светлая тема": "Light theme",
    "Тёмная тема": "Dark theme",
    "Презентация (F11)": "Presentation (F11)",
    "О программе": "About",
    "Найти персону": "Find person",
    "Файл": "File",
    "Правка": "Edit",
    "Вид": "View",
    "Инструменты": "Tools",
    "Справка": "Help",
    "Песочные часы": "Hourglass",
    "Предки": "Ancestors",
    "Потомки": "Descendants",
    "Вид: ": "View: ",
    "Открыть GEDCOM": "Open GEDCOM",
    "GEDCOM (*.ged *.gedcom *.gdz);;Все файлы (*)": "GEDCOM (*.ged *.gedcom *.gdz);;All files (*)",
    "Не удалось открыть файл": "Cannot open file",
    "Замечаний парсера: {count} (F7)": "Parser warnings: {count} (F7)",
    "Сохранение отклонено": "Save rejected",
    "Ошибка записи": "Write error",
    "Сохранено: {path}": "Saved: {path}",
    "Сохранить как": "Save as",
    "GEDCOM (*.ged);;Все файлы (*)": "GEDCOM (*.ged);;All files (*)",
    "Есть несохранённые изменения": "Unsaved changes",
    "Сохранить изменения перед продолжением?": "Save changes before continuing?",
    "Фокус: {name} ({ref})": "Focus: {name} ({ref})",
    "Не удалось применить правку": "Cannot apply the change",
    "Изменено: {name}": "Changed: {name}",
    "Новый отец": "New father",
    "Новая мать": "New mother",
    "Новый супруг(а)": "New spouse",
    "Новый ребёнок": "New child",
    "Имя и фамилия через пробел (можно оставить пустым):":
        "Given name and surname separated by a space (may be empty):",
    "Добавление: {kind}": "Adding: {kind}",
    "Не удалось добавить родственника": "Cannot add relative",
    "Добавлено: {name}": "Added: {name}",
    "Удалить персону": "Delete person",
    "Удаление: {name}": "Deleting: {name}",
    "Удалить «{name}» ({ref}) и все ссылки на неё?\nДействие можно отменить (Ctrl+Z).":
        "Delete “{name}” ({ref}) and all references to it?\nThis can be undone (Ctrl+Z).",
    "Удалено: {name}": "Deleted: {name}",
    "Отменено": "Undone",
    "Повторено": "Redone",
    "Проверка: {errors} ошибок, {warnings} предупреждений":
        "Check: {errors} errors, {warnings} warnings",
    "Язык интерфейса": "Interface language",
    # PersonPanel
    "Персона не выбрана": "No person selected",
    "не указан": "not specified",
    "мужской": "male",
    "женский": "female",
    "неизвестно": "unknown",
    "Формат GEDCOM: 8 JUL 1967, JUL 1967, ABT 1850, BET 1850 AND 1860":
        "GEDCOM format: 8 JUL 1967, JUL 1967, ABT 1850, BET 1850 AND 1860",
    "Формат GEDCOM: 8 JUL 1967, 1967, BEF 1900": "GEDCOM format: 8 JUL 1967, 1967, BEF 1900",
    "Имя": "Given name",
    "Фамилия": "Surname",
    "Пол": "Sex",
    "Рождение": "Birth",
    "Место": "Place",
    "Смерть": "Death",
    "Заметка": "Note",
    "Применить": "Apply",
    "Сделать фокусом графа": "Make graph focus",
    "Родство": "Relations",
    "+ Отец": "+ Father",
    "+ Мать": "+ Mother",
    "+ Супруг(а)": "+ Spouse",
    "+ Ребёнок": "+ Child",
    "Удалить персону…": "Delete person…",
    "Папка с фотографиями…": "Photo folder…",
    "Папка с фотографиями": "Photo folder",
    "Фото: {found} из {total}": "Photos: {found} of {total}",
    # Photo gallery / viewer
    "Фото": "Photos",
    "Фото персоны": "Person photos",
    "Открыть галерею фото": "Open photo gallery",
    "Галерея фото": "Photo gallery",
    "Галерея фото ({count})": "Photo gallery ({count})",
    "Двойной клик по миниатюре — открыть фото": "Double-click a thumbnail to open the photo",
    "У персоны нет фотографий": "This person has no photos",
    "Без названия": "Untitled",
    "Фото не найдено локально — подключите папку: «Файл → Папка с фотографиями…»":
        "Photo is not available locally — connect a folder: “File → Photo folder…”",
    "Назад": "Previous",
    "Далее": "Next",
    "Вписать": "Fit",
    "Открыть файл": "Open file",
    "Закрыть": "Close",
    "Просмотр фото": "Photo viewer",
    "Нет фотографий": "No photos",
    "Нет локальной копии фото.\nПодключите папку: «Файл → Папка с фотографиями…»":
        "No local copy of this photo.\nConnect a folder: “File → Photo folder…”",
    "{index} из {total}": "{index} of {total}",
    # Raw editor
    "GEDCOM-строки": "GEDCOM lines",
    "Raw-редактор GEDCOM": "Raw GEDCOM editor",
    "Двойной клик по значению — правка; Ctrl+Z — отмена":
        "Double-click a value to edit it; Ctrl+Z undoes the change",
    "Развернуть всё": "Expand all",
    "Свернуть всё": "Collapse all",
    "Строка": "Line",
    "Значение": "Value",
    "Записей: {records}, строк: {lines}": "Records: {records}, lines: {lines}",
    "Raw: правка строки": "Raw: line edit",
    "Не удалось изменить строку": "Cannot change the line",
    "Изменена строка GEDCOM": "GEDCOM line changed",
    # Autosave
    "Автосохранение": "Autosave",
    "Интервал автосохранения…": "Autosave interval…",
    "Интервал автосохранения": "Autosave interval",
    "Как часто сохранять резервную копию, минут:":
        "How often to write a recovery copy, minutes:",
    "Автосохранение: выкл": "Autosave: off",
    "Автосохранение: {minutes} мин": "Autosave: {minutes} min",
    "Автосохранено: {time}": "Autosaved: {time}",
    "Автосохранение: ошибка": "Autosave: failed",
    "Найдено автосохранение": "Autosave found",
    "Найден файл автосохранения с более свежими данными:\n{name}\n\nОткрыть его?":
        "A recovery copy with newer data was found:\n{name}\n\nOpen it?",
    "Восстановлено из автосохранения: {name}": "Recovered from autosave: {name}",
    # Repairs
    "Двойной клик по проблеме применяет одно исправление; всё отменяется Ctrl+Z":
        "Double-click an issue to apply one fix; Ctrl+Z undoes it",
    "Исправить всё безопасное (0)": "Fix everything safe (0)",
    "Исправить всё безопасное ({count})": "Fix everything safe ({count})",
    "Для этой проблемы нет безопасного автоисправления":
        "There is no safe automatic fix for this issue",
    "Автоисправления": "Automatic fixes",
    "Не удалось применить исправление": "Cannot apply the fix",
    "Исправлено: {done}; осталось проблем: {left}": "Fixed: {done}; issues left: {left}",
    "Исправлять нечего": "Nothing to fix",
    "Проверка: ошибок — {errors}, предупреждений — {warnings}":
        "Check: errors — {errors}, warnings — {warnings}",
    "отец: {name}": "father: {name}",
    "мать: {name}": "mother: {name}",
    "супруг(и): {names}": "spouse(s): {names}",
    "детей: {count}": "children: {count}",
    "Вид:": "View:",
    # Photo management
    "Добавить фото…": "Add photo…",
    "Добавить фото": "Add photo",
    "Изображения (*.jpg *.jpeg *.png *.webp *.bmp *.gif);;Все файлы (*)":
        "Images (*.jpg *.jpeg *.png *.webp *.bmp *.gif);;All files (*)",
    "Добавление фото": "Add photo",
    "Не удалось добавить фото": "Cannot add photo",
    "Фото добавлено: {count}": "Photos added: {count}",
    "Удалить фото": "Delete photo",
    "Удалить «{caption}» из записи персоны?\nДействие можно отменить (Ctrl+Z).":
        "Delete “{caption}” from the person record?\nThis can be undone (Ctrl+Z).",
    "Удаление фото": "Delete photo",
    "Фото удалено": "Photo deleted",
    "Основное фото": "Primary photo",
    "Основное фото изменено": "Primary photo changed",
    "Двойной клик по миниатюре — открыть фото; кнопки ниже — добавить, удалить и выбрать главное":
        "Double-click a thumbnail to open the photo; the buttons below add, delete and "
        "choose the main one",
    "Добавить локальный файл изображения в запись персоны":
        "Add a local image file to the person record",
    "Удалить": "Delete",
    "Удалить выбранное фото из записи (Ctrl+Z вернёт)":
        "Delete the selected photo from the record (Ctrl+Z brings it back)",
    "Сделать основным": "Make primary",
    "Первое фото становится аватаром на карточке": "The first photo becomes the card avatar",
    "Показать в папке": "Show in folder",
    "Открыть папку с файлом фото": "Open the folder that contains the photo",
    "Открыть": "Open",
    # Raw editor value field
    "Выберите строку и правьте значение ниже; двойной клик — правка на месте":
        "Select a line and edit its value below; double-click edits in place",
    "Строка не выбрана": "No line selected",
    "Значение строки": "Line value",
    "Отмена": "Cancel",
    "+ Подстрока": "+ Sub-line",
    "Добавить вложенную строку к выбранной": "Add a sub-line to the selected line",
    "Удалить строку": "Delete line",
    "Удалить выбранную строку целиком": "Delete the selected line entirely",
    "Строка: {level} {tag}": "Line: {level} {tag}",
    "Добавить подстроку": "Add sub-line",
    "Тег новой строки (например, NOTE):": "Tag of the new line (for example NOTE):",
    "Тег не может быть пустым или содержать пробелы":
        "The tag cannot be empty or contain spaces",
    "Raw: новая строка": "Raw: new line",
    "Строка добавлена": "Line added",
    "Удалить можно только строку без вложенных строк":
        "Only a line without sub-lines can be deleted",
    "Удалить строку «{tag}»?": "Delete the “{tag}” line?",
    "Raw: удаление строки": "Raw: line removed",
    "Строка удалена": "Line deleted",
    # Runtime language switch
    "Язык интерфейса: {language}": "Interface language: {language}",
    "Основное": "Main",
    "{name}: {individuals} персон, {families} семей, {records} записей; {encoding}, {newline}; {ms} мс":
        "{name}: {individuals} people, {families} families, {records} records; "
        "{encoding}, {newline}; {ms} ms",
    "<b>{title} {version}</b><br><br>GEDCOM 5.5.1 viewer and editor.<br>Engine: fastgedcom (MIT). "
    "UI: PySide6 (LGPL).<br><br>Hotkeys: Ctrl+O open, Ctrl+S save, Ctrl+Z undo, F fit, "
    "F11 presentation, Ctrl+wheel zoom, middle button pan, F7 validation.":
        "<b>{title} {version}</b><br><br>GEDCOM 5.5.1 viewer and editor.<br>Engine: fastgedcom (MIT). "
        "UI: PySide6 (LGPL).<br><br>Hotkeys: Ctrl+O open, Ctrl+S save, Ctrl+Z undo, F fit, "
        "F11 presentation, Ctrl+wheel zoom, middle button pan, F7 validation.",
}


def normalize(text: str | None) -> str:
    return (text or "").strip()


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    if not TS_EN.is_file():
        print(f"Нет файла {TS_EN}.")
        return 2

    tree = ET.parse(TS_EN)
    root = tree.getroot()
    matched = 0
    missing: list[str] = []

    for context in root.findall("context"):
        for message in context.findall("message"):
            source = normalize(message.findtext("source"))
            translation = message.find("translation")
            if translation is None:
                translation = ET.SubElement(message, "translation")
            english = EN.get(source)
            if english is None:
                missing.append(source)
                continue
            translation.text = english
            translation.attrib.pop("type", None)
            matched += 1

    tree.write(TS_EN, encoding="utf-8", xml_declaration=True)
    print(f"Переведено: {matched}, без перевода: {len(missing)}")
    for source in missing:
        print(f"  - {source[:90]!r}")

    if LRELEASE is None:
        print("lrelease не найден: установите PySide6 (pyside6-lrelease) в окружение")
        return 2

    result = subprocess.run(
        [str(LRELEASE), str(TS_EN), "-qm", str(TS_EN.with_suffix(".qm"))],
        capture_output=True,
        text=True,
    )
    print((result.stdout or "").strip() or (result.stderr or "").strip())
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())

