@echo off
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" tests\test_plan.py > tests\test_plan.txt 2>&1
