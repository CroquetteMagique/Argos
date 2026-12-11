@echo off
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" tests\test_vitesse_outils.py > tests\test_vitesse_outils.txt 2>&1
