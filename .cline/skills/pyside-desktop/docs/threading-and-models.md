# PySide6: потоки, модели, производительность

## Потоки

```python
class LoadWorker(QObject):
    finished = Signal(object)   # LoadReport
    failed = Signal(str)

    def __init__(self, path: Path):
        super().__init__()
        self._path = path

    @Slot()
    def run(self) -> None:
        try:
            doc = GedcomDocument.load(self._path)
        except Exception as exc:      # noqa: BLE001 - граница потока
            self.failed.emit(str(exc))
            return
        self.finished.emit(doc)
```

- `QThread` + `moveToThread`, подключение `thread.started → worker.run`,
  `worker.finished → thread.quit`, `thread.finished → thread.deleteLater`.
- Объект `GedcomDocument` передавать как `object` (не копировать вручную).
- Никаких `print` из потоков — только сигналы/логирование.

## Модель списка персон

- `PersonListModel(QAbstractListModel)`: `rowCount`, `data` (DisplayRole, DecorationRole,
  UserRole = xref), `sort`/`filter` через `QSortFilterProxyModel`.
- Пересоздавать модель только при смене документа; при правке — `dataChanged.emit(index, index)`.
- Поиск: свой `filterAcceptsRow` с нормализацией регистра (`.casefold()`) и ё/е,
  плюс ранжирование (точное совпадение фамилии выше).

## Производительность сцены

| Персон | Стратегия |
| --- | --- |
| ≤ 300 | тени, анимации, аватары-инициалы |
| 300–2000 | без теней, статичные карточки, кэш отрисовки |
| > 2000 | виртуализация: рисовать только видимые поколения, `QGraphicsScene` без items вне viewport |

- Не создавать `QFont` и `QPen` в `paint()`; хранить в полях.
- Кривые связи — `QPainterPath` с кубическими сегментами, строить один раз на раскладку.
- Анимация появления: `QPropertyAnimation` на `opacity`/`pos`, 150–220 мс, `OutCubic`.

## Снимки экрана и отладка

- `QWidget.grab().save("var/logs/ui.png")` — для проверки вида без ручного клика.
- Полезные переменные окружения: `QT_SCALE_FACTOR=1.5` (проверка HiDPI),
  `QT_QPA_PLATFORM=offscreen` (headless smoke-тест создания окна).
