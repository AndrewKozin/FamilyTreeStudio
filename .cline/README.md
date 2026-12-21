# Правила и скиллы агента Cline

Проектные инструкции под конкретный стек. См. [skills/README.md](skills/README.md).

- `rules/00-install-protocol.md` — правило №1 (установка без проверки завершения), всегда активно.
  **Продублировано глобально:** `%USERPROFILE%\.cline\rules\00-install-protocol.md`
  (действует во всех проектах; при расхождении — более строгая формулировка).
- `skills/*` — загружаются по требованию: install-protocol, gedcom-domain,
  gedcom-roundtrip, pyside-desktop, graph-visuals.
