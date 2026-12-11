@echo off
rem Relance Argos sans fenetre (utilise par Claude : agent-desktop s'accroche sinon au wscript de Croquette Clipper).
cd /d "%~dp0.."
start "" "%SystemRoot%\System32\wscript.exe" "%CD%\Argos.vbs"
