@echo off
rem FamilyTree Studio: запуск через `python` из PATH или интерпретатор из FTS_PYTHON.
rem   run.cmd                        - GUI, последний файл
rem   run.cmd "family.ged"           - GUI с файлом
rem   run.cmd stats "family.ged"     - CLI
rem Свой интерпретатор:  set FTS_PYTHON=C:\path\to\python.exe
setlocal
set "PY=%FTS_PYTHON%"
if not defined PY set "PY=python"
if not exist "%PY%" (
    where "%PY%" >nul 2>nul
    if errorlevel 1 (
        echo [run.cmd] Не найден интерпретатор: %PY%
        echo [run.cmd] Активируйте окружение с зависимостями или задайте FTS_PYTHON.
        exit /b 2
    )
)
"%PY%" "%~dp0main.py" %*
exit /b %ERRORLEVEL%
