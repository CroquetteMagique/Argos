@echo off
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" tests\test_corrections.py > tests\test_ameliorations.txt 2>&1
".venv\Scripts\python.exe" tests\test_ameliorations.py >> tests\test_ameliorations.txt 2>&1
".venv\Scripts\python.exe" tests\test_word_ouvert.py >> tests\test_ameliorations.txt 2>&1
echo TOUT FINI >> tests\test_ameliorations.txt
