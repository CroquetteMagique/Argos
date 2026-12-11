@echo off
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" tests\rejouer_requete.py > tests\rejouer_requete.txt 2>&1
