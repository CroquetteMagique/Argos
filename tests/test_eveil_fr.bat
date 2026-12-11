@echo off
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
set ARGOS_WAKE_DEBUG=true
".venv\Scripts\python.exe" tests\test_eveil_fr.py > tests\test_eveil_fr.txt 2>&1
