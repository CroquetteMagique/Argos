@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0.."
title Installation d'Argos
echo.
echo  ARGOS, assistant vocal local pour Windows
echo  ==========================================
echo  Ce qu'il faut : Windows 10 ou 11, Python 3.12 ou plus, Ollama, un micro.
echo  Conseillé : carte NVIDIA avec 8 Go de mémoire, 16 Go de RAM, 15 Go libres.
echo.

rem --- 1. Python ---
set "PY="
for %%V in (3.14 3.13 3.12) do if not defined PY (py -%%V -c "print(1)" >nul 2>&1 && set "PY=py -%%V")
if not defined PY (python -c "import sys; raise SystemExit(sys.version_info < (3, 12))" >nul 2>&1 && set "PY=python")
if not defined PY (
  echo [X] Python 3.12 ou plus est introuvable. Installe-le depuis python.org
  echo     en cochant « Add python.exe to PATH », puis relance ce fichier.
  start "" https://www.python.org/downloads/windows/
  pause & exit /b 1
)
echo [1/5] Python trouvé : %PY%
if not exist .venv\Scripts\python.exe %PY% -m venv .venv || (echo [X] Création de l'environnement impossible. & pause & exit /b 1)
set "VPY=.venv\Scripts\python.exe"

rem --- 2. Bibliothèques ---
echo [2/5] Installation des bibliothèques (quelques minutes)...
"%VPY%" -m pip install --upgrade pip >nul
"%VPY%" -m pip install -r installation\requirements.txt || (echo [X] Échec de l'installation des bibliothèques. & pause & exit /b 1)
nvidia-smi >nul 2>&1 && (
  echo       Carte NVIDIA détectée : Whisper sur la carte graphique ^(environ 1,5 Go^)...
  "%VPY%" -m pip install -r installation\requirements_gpu.txt || echo       [!] Échec : Whisper tournera sur le processeur, plus lentement.
) || echo       Pas de carte NVIDIA : Whisper tournera sur le processeur.

rem --- 3. agent-desktop (les « mains » d'Argos dans les applications) ---
echo [3/5] agent-desktop 1.3.1 (Vercel Labs, Apache-2.0)...
if not exist agent-desktop\agent-desktop.exe (
  if not exist agent-desktop mkdir agent-desktop
  powershell -NoProfile -ExecutionPolicy Bypass -Command ^
    "$ErrorActionPreference='Stop'; $t=Join-Path $env:TEMP 'agent-desktop-1.3.1.tgz'; $d=Join-Path $env:TEMP 'agent-desktop-1.3.1';" ^
    "Invoke-WebRequest 'https://registry.npmjs.org/agent-desktop/-/agent-desktop-1.3.1.tgz' -OutFile $t;" ^
    "if (Test-Path $d) { Remove-Item $d -Recurse -Force }; New-Item -ItemType Directory $d | Out-Null; tar -xzf $t -C $d;" ^
    "$exe=Join-Path $d 'package\bin\agent-desktop-win32-x64.exe';" ^
    "if ((Get-FileHash $exe -Algorithm SHA256).Hash -ne 'A7EF5E539FB97287A35EB9ED49D3803B4D6BD705BC4106EB28617229F9BE679E') { throw 'empreinte SHA-256 inattendue' };" ^
    "Copy-Item $exe 'agent-desktop\agent-desktop.exe'" || echo       [!] Téléchargement impossible : Argos ne pourra pas piloter les applications ouvertes.
)
if exist agent-desktop\agent-desktop.exe echo       OK, empreinte vérifiée.

rem --- 4. Ollama et le modèle ---
echo [4/5] Ollama...
where ollama >nul 2>&1 || (
  echo [!] Ollama n'est pas installé. Installe-le depuis ollama.com, puis relance ce fichier.
  start "" https://ollama.com/download/windows
  pause & exit /b 1
)
ollama list 2>nul | findstr /i "gemma4" >nul && (echo       Modèle gemma4 déjà présent.) || (
  choice /c ON /m "      Télécharger le modèle gemma4:e4b maintenant (plusieurs Go)"
  if errorlevel 2 (echo       Plus tard : lance « ollama pull gemma4:e4b ».) else (ollama pull gemma4:e4b)
)

rem --- 5. Raccourci ---
echo [5/5] Raccourci sur le bureau et dans le menu Démarrer...
wscript //nologo installation\creer_raccourci.vbs

echo.
echo  Installation terminée.
echo  Lance Argos par son raccourci (ou Argos.vbs). Au premier lancement, il vérifie ton PC,
echo  te demande ton prénom, sa voix et ce qu'il a le droit de faire.
echo  Tes données resteront dans %%APPDATA%%\Argos.
echo.
pause
