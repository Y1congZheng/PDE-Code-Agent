@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m pde_agent baseline
) else (
  python -m pde_agent baseline
)
pause
