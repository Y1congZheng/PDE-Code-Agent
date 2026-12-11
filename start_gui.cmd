@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m pde_agent gui
) else (
  python -m pde_agent gui
)
if errorlevel 1 pause
