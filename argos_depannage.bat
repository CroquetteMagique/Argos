@echo off
chcp 65001 >nul
title Argos (dépannage)
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python argos_pc.py %*
pause
