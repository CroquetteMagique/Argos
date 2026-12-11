@echo off
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" tests\voir_donnees.py 60 > tests\voir_donnees.txt 2>&1
