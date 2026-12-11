@echo off
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" tests\test_redaction.py > tests\test_redaction.txt 2>&1
