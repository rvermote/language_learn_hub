@echo off
:: Double-click to start the radio (Windows). Needs uv: https://docs.astral.sh/uv/
cd /d "%~dp0"
if not exist "pyproject.toml" (echo This launcher only works inside the radio's project folder. Use a shortcut, not a copy. & pause & exit /b 1)
where uv >nul 2>nul || (echo uv is not installed, see https://docs.astral.sh/uv/ & pause & exit /b 1)

uv run -m radio.import_words --auto || echo Word import skipped (see message above).
uv run -m radio
pause
