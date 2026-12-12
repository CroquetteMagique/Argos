"""
Argos, lanceur pour Windows.

Argos veille sur ton PC, sans fenêtre visible. Quand tu l'appelles, son interface
s'ouvre et une conversation vocale démarre : en local (Whisper, Ollama, Piper, voir
argos_local.py) ou, en option, avec un agent ElevenLabs. Quand tu dis « merci Argos »
ou après 20 s de silence, il se rendort.

Pour le réveiller, au choix :
  - la voix : « OK Argos » (okay_argos.onnx, vérifié par Whisper pour l'accent français),
    ou « Hey Jarvis » ;
  - le raccourci Ctrl+Alt+A ;
  - un clic sur le noyau dans l'interface.

Usage :
  Argos.vbs                     # lancement sans fenêtre (recommandé)
  python argos_pc.py            # lancement avec console, pour dépanner
  python argos_pc.py --hotkey   # sans mot d'éveil vocal
"""
import argparse
import glob
import json
import os
import queue
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import hmac
import urllib.parse
import webbrowser
import winsound
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from dotenv import load_dotenv

import argos_maj
import argos_profil as profil

HERE = os.path.dirname(os.path.abspath(__file__))
# Réglages : d'abord ceux de l'utilisateur (%APPDATA%\Argos\.env), puis ceux d'à côté du code.
load_dotenv(os.path.join(profil.DATA, ".env"))
load_dotenv(os.path.join(HERE, ".env"))
MIGRATED = profil.migrer(lambda m: None)

# Sans console (pythonw), tout ce qui serait affiché part dans argos.log (dans le dossier de l'utilisateur)
if sys.stdout is None or sys.stderr is None:
    profil.tourner(profil.chemin("argos.log"))
    _log = open(profil.chemin("argos.log"), "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = _log

AGENT_ID = os.getenv("ARGOS_AGENT_ID", "")                     # mode ElevenLabs : l'agent créé sur TON compte
API_KEY = os.getenv("ELEVENLABS_API_KEY", "")
WAKE_MODEL = os.getenv("WAKE_MODEL", "auto")
WAKE_THRESHOLD = float(os.getenv("WAKE_THRESHOLD", "0.5"))
HOTKEY = os.getenv("ARGOS_HOTKEY", "ctrl+alt+a")
MUTE_WHILE_SPEAKING = os.getenv("MUTE_WHILE_SPEAKING", "true").lower() == "true"
UI_ENABLED = os.getenv("ARGOS_UI", "true").lower() == "true"
UI_FULLSCREEN = os.getenv("ARGOS_UI_FULLSCREEN", "false").lower() == "true"
UI_PORT = int(os.getenv("ARGOS_UI_PORT", "8765"))
UI_TITLE = "Argos Panoptès"
BACKEND = os.getenv("ARGOS_BACKEND", "local").lower()          # local (gratuit) ou elevenlabs
INDICATOR = os.getenv("ARGOS_INDICATOR", "true").lower() == "true"
HISTORY_FILE = profil.chemin("historique.jsonl")
TOKEN = profil.jeton()
HOSTS = (f"127.0.0.1:{UI_PORT}", f"localhost:{UI_PORT}")
ORIGINS = tuple("http://" + h for h in HOSTS)


_instance_lock = None


def acquire_single_instance():
    """Verrou Windows nommé : un seul Argos à la fois, même lancé deux fois très vite."""
    global _instance_lock
    import ctypes
    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    handle = kernel32.CreateMutexW(None, False, "Local\\ArgosPanoptes")
    if kernel32.GetLastError() == 183:          # ERROR_ALREADY_EXISTS
        return False
    _instance_lock = handle                      # gardé ouvert tant qu'Argos tourne
    return True


def log(msg):
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


# ---------- Journal des échanges ----------

AUDIO_TAG = re.compile(r"\[[^\[\]]{1,30}\]\s*")


def clean(text):
    """Retire les indications de ton destinées à la voix ([calm], [warm]...)."""
    return AUDIO_TAG.sub("", text).strip()


class History:
    """Messages affichés pendant cette session. Chaque lancement d'Argos repart d'une page vide ;
    historique.jsonl reste un journal sur disque pour le diagnostic, jamais réaffiché."""
    def __init__(self, keep=150):
        self.keep = keep
        self.items = []

    def add(self, who, text):
        item = {"who": who, "text": clean(text), "ts": round(time.time(), 1)}
        self.items = (self.items + [item])[-self.keep:]
        if len(self.items) == 1:
            profil.tourner(HISTORY_FILE, 5_000_000, 2_000_000)
        with open(HISTORY_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
        return item

    def correct_last_agent(self, text):
        for item in reversed(self.items):
            if item["who"] == "agent":
                item["text"] = text
                return


# ---------- Interface (le globe aux cent yeux) ----------

class Interface:
    """Petit serveur local qui pousse l'état d'Argos vers la page argos_ui.html."""

    def __init__(self, history, wake_event):
        self.history = history
        self.wake_event = wake_event
        self.on_chat = None               # mode texte : fonction (texte, voix) fournie par le moteur
        self.on_say = None                # lit une phrase à voix haute (essai de voix dans les réglages)
        self.on_profile = None            # le profil a changé (prénom, voix, autorisations)
        self.on_applis = None             # applications apprises (bêta) : fonction (action, données) -> dict
        self.diag = None                  # (date, diagnostic du matériel) gardé 30 s
        self.clients = []
        self.lock = threading.Lock()
        self.last_level = 0.0
        self.state = "idle"
        self.session_active = False
        self.usage = None
        self.maj = None                   # mise à jour disponible (argos_maj.verifier)
        self.server = self._start_server()      # lève OSError si Argos tourne déjà

    # --- diffusion des événements ---
    def publish(self, **event):
        data = json.dumps(event, ensure_ascii=False)
        with self.lock:
            for q in list(self.clients):
                q.put(data)

    def set_session(self, active):
        self.session_active = active
        self.publish(type="session", active=active)

    def set_state(self, state):
        if state != self.state:
            self.state = state
            self.publish(type="state", value=state)

    def message(self, who, text):
        item = self.history.add(who, text)
        self.publish(type="message", **item)

    def correct(self, text):
        text = clean(text)
        self.history.correct_last_agent(text)
        self.publish(type="message_correction", text=text)

    def set_usage(self, usage):
        self.usage = usage
        self.publish(type="usage", **usage)

    def level(self, mic=None, out=None):
        now = time.time()
        if now - self.last_level < 0.05:        # 20 mises à jour par seconde au plus
            return
        self.last_level = now
        ev = {"type": "level"}
        if mic is not None:
            ev["mic"] = round(mic, 3)
        if out is not None:
            ev["out"] = round(out, 3)
        self.publish(**ev)

    def _snapshot(self):
        """Ce qu'une fenêtre qui vient de s'ouvrir doit savoir."""
        yield {"type": "config", "hotkey": HOTKEY.replace("ctrl", "Ctrl").replace("alt", "Alt").replace("shift", "Maj").replace("+", "+").upper().replace("CTRL", "Ctrl").replace("ALT", "Alt")}
        yield {"type": "history", "items": self.history.items}
        p = profil.get()
        yield {"type": "profil", "configure": bool(p.get("configure")), "prenom": p.get("prenom", "")}
        if self.usage:
            yield {"type": "usage", **self.usage}
        if self.maj:
            yield {"type": "maj", **self.maj}
        if self.session_active:
            yield {"type": "session", "active": True}
        yield {"type": "state", "value": self.state}

    # --- serveur ---
    def _start_server(self):
        ui = self
        page = os.path.join(HERE, "argos_ui.html")

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _ok(self, body=b"ok", ctype="text/plain"):
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(body)

            def _json(self, obj):
                self._ok(json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

            # --- sécurité (11/12) ---
            # 1. Host : bloque le « DNS rebinding » (un site qui se fait passer pour 127.0.0.1).
            # 2. Origin : une page d'un autre site ne peut rien envoyer.
            # 3. Jeton : sans lui, ni une page web ni un programme ne peut commander Argos (réveil, arrêt,
            #    messages, « oui » à une action sensible). La page le reçoit en même temps qu'elle-même.
            def _host_ok(self):
                return self.headers.get("Host", "") in HOSTS

            def _allowed(self):
                if not self._host_ok():
                    return False
                origin = self.headers.get("Origin")
                if origin is not None and origin not in ORIGINS:
                    return False
                given = self.headers.get("X-Argos-Jeton", "")
                if not given:
                    q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                    given = (q.get("t") or [""])[0]
                return hmac.compare_digest(given, TOKEN)

            def _body(self):
                n = max(0, min(int(self.headers.get("Content-Length", 0) or 0), 200000))   # -1 lirait sans fin
                return json.loads(self.rfile.read(n).decode("utf-8") or "{}")

            def do_POST(self):
                if not self._allowed():
                    self.send_error(403)
                    return
                path = urllib.parse.urlsplit(self.path).path
                try:
                    body = self._body()
                except (ValueError, UnicodeDecodeError):
                    self.send_error(400)
                    return
                if path == "/wake":
                    ui.wake_event.set()
                    self._ok()
                elif path == "/shutdown":
                    self._ok()
                    log("Arrêt demandé depuis l'interface.")
                    threading.Thread(target=shutdown, args=(ui,), daemon=True).start()
                elif path == "/show":
                    ui.show()
                    self._ok()
                elif path == "/chat":
                    # mode texte : la page envoie {"text": ..., "voice": bool}
                    if ui.on_chat is None:
                        self.send_error(503)
                        return
                    threading.Thread(target=ui.on_chat, args=(str(body.get("text", ""))[:2000], bool(body.get("voice"))),
                                     daemon=True).start()
                    self._ok()
                elif path == "/api/profil":
                    p = profil.mettre_a_jour(body)
                    if ui.on_profile:
                        ui.on_profile()
                    ui.publish(type="profil", configure=bool(p.get("configure")), prenom=p.get("prenom", ""))
                    log("[profil] réglages enregistrés.")
                    self._json(p)
                elif path.startswith("/api/applis/"):
                    if ui.on_applis is None:
                        self.send_error(503)
                        return
                    self._json(ui.on_applis(path.rsplit("/", 1)[1], body))
                elif path == "/api/maj":
                    if not ui.maj or ui.maj.get("git"):
                        self.send_error(409)
                        return
                    threading.Thread(target=installer_maj, args=(ui,), daemon=True).start()
                    self._ok()
                elif path == "/api/dire":
                    if ui.on_say is None:
                        self.send_error(503)
                        return
                    threading.Thread(target=ui.on_say, args=(str(body.get("texte", ""))[:300],), daemon=True).start()
                    self._ok()
                elif path == "/api/memoire":
                    texte = str(body.get("texte", ""))[:20000]
                    lignes = [l for l in texte.splitlines() if l.strip()]
                    refus = [l for l in lignes if profil.sensible(l)]
                    lignes = [l for l in lignes if not profil.sensible(l)]
                    with open(profil.chemin("memoire.md"), "w", encoding="utf-8") as f:
                        f.write("\n".join(lignes) + ("\n" if lignes else ""))
                    self._json({"ok": True, "refusees": len(refus)})
                elif path == "/api/effacer":
                    quoi = body.get("quoi")
                    fichiers = {"memoire": ["memoire.md"], "notes": ["notes.md"],
                                "historique": ["historique.jsonl"], "journaux": ["argos.log", "reflexion.log"]}
                    if quoi not in fichiers:
                        self.send_error(400)
                        return
                    for nom in fichiers[quoi]:
                        try:
                            with open(profil.chemin(nom), "w", encoding="utf-8"):
                                pass                     # vidé (argos.log est ouvert par Argos lui-même)
                        except OSError:
                            pass
                    if quoi == "historique":
                        ui.history.items = []
                        ui.publish(type="history", items=[])
                    log(f"[profil] effacé : {quoi}.")
                    self._json({"ok": True})
                else:
                    self.send_error(404)

            def do_GET(self):
                if not self._host_ok():
                    self.send_error(403)
                    return
                path = urllib.parse.urlsplit(self.path).path
                if path.startswith("/events") or path.startswith("/api/"):
                    if not self._allowed():
                        self.send_error(403)
                        return
                if path == "/api/profil":
                    self._json({"profil": profil.get(), "categories": profil.categories_visibles(),
                                "voix_edge": profil.VOIX_EDGE, "donnees": profil.DATA})
                    return
                if path == "/api/diagnostic":
                    if not ui.diag or time.time() - ui.diag[0] > 30:
                        ui.diag = (time.time(), profil.diagnostic())
                    self._json(ui.diag[1])
                    return
                if path == "/api/applis":
                    self._json(ui.on_applis("liste", {}) if ui.on_applis else {"fiches": [], "installees": [], "actif": False})
                    return
                if path == "/api/memoire":
                    try:
                        with open(profil.chemin("memoire.md"), encoding="utf-8") as f:
                            texte = f.read()
                    except OSError:
                        texte = ""
                    self._json({"texte": texte})
                    return
                if path.startswith("/events"):
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Cache-Control", "no-cache")
                    self.end_headers()
                    q = queue.Queue()
                    for ev in ui._snapshot():
                        q.put(json.dumps(ev, ensure_ascii=False))
                    with ui.lock:
                        ui.clients.append(q)
                    try:
                        while True:
                            try:
                                data = q.get(timeout=15)
                                self.wfile.write(f"data: {data}\n\n".encode("utf-8"))
                            except queue.Empty:
                                self.wfile.write(b": ping\n\n")
                            self.wfile.flush()
                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                        pass
                    finally:
                        with ui.lock:
                            ui.clients.remove(q)
                    return
                if path in ("/argos.png", "/favicon.ico"):
                    name, ctype = ("argos_icon.png", "image/png") if path.endswith(".png") else ("argos.ico", "image/x-icon")
                    try:
                        with open(os.path.join(HERE, name), "rb") as f:
                            self._ok(f.read(), ctype)
                    except OSError:
                        self.send_error(404)
                    return
                if path.startswith("/polices/") and re.fullmatch(r"/polices/[a-z0-9-]+\.woff2", path):
                    try:
                        with open(os.path.join(HERE, "polices", path.rsplit("/", 1)[1]), "rb") as f:
                            self._ok(f.read(), "font/woff2")
                    except OSError:
                        self.send_error(404)
                    return
                if path != "/":
                    self.send_error(404)
                    return
                with open(page, "rb") as f:
                    html = f.read().replace(b"__ARGOS_JETON__", TOKEN.encode("ascii"))
                self._ok(html, "text/html; charset=utf-8")

        class ExclusiveServer(ThreadingHTTPServer):
            # Sous Windows, sans ça, deux programmes peuvent écouter le même port.
            allow_reuse_address = False

            def server_bind(self):
                if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                    self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                super().server_bind()

        server = ExclusiveServer(("127.0.0.1", UI_PORT), Handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server

    # --- fenêtre ---
    def show(self):
        """Ouvre la fenêtre d'Argos, ou la ramène au premier plan si elle existe déjà."""
        if UI_ENABLED:
            threading.Thread(target=open_ui_window, daemon=True).start()

    def close(self):
        hwnd = find_ui_window()
        if hwnd:
            import ctypes
            ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)   # WM_CLOSE


def tag_ui_window(hwnd):
    """Range la fenêtre de l'interface sous le bouton Argos de la barre des tâches."""
    try:
        from argos_taskbar import tag_window
        if tag_window(hwnd):
            log("[barre des tâches] fenêtre de l'interface rattachée à l'icône d'Argos.")
    except Exception as e:
        log(f"[barre des tâches] rattachement impossible : {e}")


def open_ui_window():
    hwnd = find_ui_window()
    if hwnd:
        tag_ui_window(hwnd)
        bring_to_front(hwnd)
        return
    url = f"http://127.0.0.1:{UI_PORT}/"
    edge = find_edge()
    if not edge:
        log("[interface] Edge introuvable, ouverture dans le navigateur par défaut.")
        webbrowser.open(url)
        return
    profile = os.path.join(os.environ.get("LOCALAPPDATA", HERE), "ArgosUI")
    args = [edge, f"--app={url}", f"--user-data-dir={profile}",
            "--no-first-run", "--no-default-browser-check", "--window-size=1280,800"]
    if UI_FULLSCREEN:
        args.append("--start-fullscreen")
    # Fenêtre indépendante d'Argos : elle survit s'il redémarre.
    flags = 0x00000008 | 0x00000200              # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    try:
        subprocess.Popen(args, creationflags=flags | 0x01000000)   # + CREATE_BREAKAWAY_FROM_JOB
    except OSError:
        subprocess.Popen(args, creationflags=flags)
    for _ in range(40):                           # jusqu'à 10 s pour que la fenêtre apparaisse
        time.sleep(0.25)
        hwnd = find_ui_window()
        if hwnd:
            tag_ui_window(hwnd)
            bring_to_front(hwnd)
            return
    log("[interface] La fenêtre ne s'est pas ouverte, ouverture dans le navigateur par défaut.")
    webbrowser.open(url)


def find_ui_window():
    """Cherche la fenêtre de l'interface par son titre."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if buf.value.startswith(UI_TITLE):
                found.append(hwnd)
                return False
        return True

    user32.EnumWindows(callback, 0)
    return found[0] if found else None


def bring_to_front(hwnd):
    """Restaure la fenêtre et la passe devant les autres, même sans le focus clavier."""
    import ctypes
    user32 = ctypes.windll.user32
    SWP = 0x0001 | 0x0002 | 0x0040               # NOSIZE | NOMOVE | SHOWWINDOW
    user32.ShowWindow(hwnd, 9)                   # SW_RESTORE
    user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, SWP)   # HWND_TOPMOST
    user32.SetWindowPos(hwnd, -2, 0, 0, 0, 0, SWP)   # HWND_NOTOPMOST
    user32.SetForegroundWindow(hwnd)


def find_edge():
    candidates = [shutil.which("msedge")]
    for base in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        root = os.environ.get(base)
        if root:
            candidates.append(os.path.join(root, "Microsoft", "Edge", "Application", "msedge.exe"))
    return next((c for c in candidates if c and os.path.exists(c)), None)


def shutdown(ui):
    time.sleep(0.3)
    ui.close()
    winsound.Beep(330, 180)
    log("Argos hors ligne.")
    os._exit(0)


# ---------- Mises à jour (Releases GitHub, voir argos_maj.py) ----------

def maj_loop(ui):
    if os.getenv("ARGOS_MAJ", "true").lower() != "true":
        return
    while True:
        try:
            info = argos_maj.verifier()
            if info and info != ui.maj:
                ui.maj = info
                ui.publish(type="maj", **info)
                log(f"[mise à jour] version {info['version']} disponible (installée : {argos_maj.VERSION}).")
        except Exception as e:
            log(f"[mise à jour] vérification impossible : {e}")
        time.sleep(6 * 3600)


def installer_maj(ui):
    etape = lambda texte: ui.publish(type="maj_etat", texte=texte)
    try:
        changes = argos_maj.installer(ui.maj, etape)
    except Exception as e:
        log(f"[mise à jour] échec : {e}")
        ui.publish(type="maj_etat", texte=f"Échec de la mise à jour : {e}", erreur=True)
        return
    log(f"[mise à jour] version {ui.maj['version']} installée ({len(changes)} fichiers). Redémarrage.")
    etape("Installée. Argos redémarre…")
    argos_maj.relancer()
    shutdown(ui)


# ---------- Consommation ElevenLabs ----------

def fetch_usage(client, ui):
    try:
        sub = client.user.subscription.get()
        ui.set_usage({
            "used": int(sub.character_count or 0),
            "limit": int(sub.character_limit or 0),
            "reset": int(sub.next_character_count_reset_unix or 0),
            "tier": str(sub.tier or ""),
        })
    except Exception as e:
        text = str(e)
        if "missing_permissions" in text or "401" in text:
            msg = "Consommation indisponible : active le droit Utilisateur (lecture) sur ta clé ElevenLabs."
        else:
            msg = "Consommation indisponible pour le moment (connexion à ElevenLabs impossible)."
        ui.set_usage({"error": msg})
        log(f"[consommation] {text[-400:]}")


def usage_loop(client, ui, refresh):
    while True:
        fetch_usage(client, ui)
        refresh.wait(600)                         # toutes les 10 min, ou après chaque échange
        refresh.clear()


# ---------- Réveil ----------

def resolve_wake_model():
    """Renvoie (modèle à charger, phrase à dire)."""
    if WAKE_MODEL != "auto":
        path = WAKE_MODEL if os.path.isabs(WAKE_MODEL) else os.path.join(HERE, WAKE_MODEL)
        if WAKE_MODEL.endswith(".onnx"):
            return path, os.path.splitext(os.path.basename(path))[0].replace("_", " ")
        return WAKE_MODEL, WAKE_MODEL.replace("_", " ")
    custom = sorted(glob.glob(os.path.join(HERE, "*argos*.onnx")))
    if custom:
        # okay_argos.onnx a appris sur des voix anglaises : prononcé à la française il répond mal (0.001 à 0.13
        # contre 0.88 à l'anglaise, mesuré le 23/11). Hey Jarvis reste donc actif en secours.
        return [custom[0], "hey_jarvis"], "OK Argos (ou Hey Jarvis)"
    return "hey_jarvis", "Hey Jarvis"


def load_wake_model(model):
    import openwakeword.utils
    from openwakeword.model import Model
    openwakeword.utils.download_models(["hey_jarvis"])   # modèles de base + Hey Jarvis
    return Model(wakeword_models=model if isinstance(model, list) else [model], inference_framework="onnx")


def wait_for_wake(oww, wake_event, engine=None):
    """Attend le mot d'éveil, le raccourci clavier ou un clic sur le globe.

    Deux chemins pour « OK Argos » : openWakeWord déclenche tout de suite quand il est sûr de lui (accent
    anglais), et Whisper vérifie chaque courte phrase entendue (accent français). Renvoie la commande dite
    dans la foulée (l'audio de « OK Argos, ouvre Word », à retranscrire par la conversation), sinon None.
    """
    if oww is None:
        wake_event.wait()
        return None
    import sounddevice as sd
    from argos_wake import BurstDetector, WhisperCheck, WAKE_WHISPER, CHUNK
    oww.reset()
    checker, bursts = None, BurstDetector()
    hint = 0.0                                    # meilleur score openWakeWord pendant la phrase en cours
    # Le micro n'est ouvert que pendant la veille, puis rendu à la conversation.
    near, near_t = 0.0, 0.0
    with sd.InputStream(samplerate=16000, channels=1, dtype="int16", blocksize=CHUNK) as stream:
        while not wake_event.is_set():
            data, _ = stream.read(CHUNK)          # 80 ms
            chunk = data.flatten()
            scores = oww.predict(chunk)
            top = max(scores.values())
            if top >= WAKE_THRESHOLD:
                log(f"[éveil] {max(scores, key=scores.get)} : {top:.2f}")
                oww.reset()
                return None
            if top >= 0.1:                        # presque déclenché : sert à régler WAKE_THRESHOLD sur ta voix
                near, near_t = max(near, top), time.time()
            elif near and time.time() - near_t > 1.0:
                log(f"[éveil] presque : {near:.2f} (seuil {WAKE_THRESHOLD})")
                near = 0.0
            if not WAKE_WHISPER:
                continue
            if checker is None and engine is not None and engine.ready.is_set() \
                    and getattr(engine, "whisper", None) is not None:
                checker = WhisperCheck(engine.whisper, log)
            hint = max(hint, top)
            done = bursts.feed(chunk)
            if done and checker is not None:
                checker.submit(done[0], done[1], hint)
            if done:
                hint = 0.0
            res = checker.take() if checker is not None else None
            if res:
                _, text, rest, audio, dt = res
                log(f"[éveil] vérifié par Whisper : « {text[:80]} » ({dt:.1f} s)"
                    + (", une commande suit" if audio is not None else ""))
                oww.reset()
                return audio
    return None


# ---------- Audio de la conversation ----------

def make_audio_interface(ui):
    """Micro et haut-parleurs via sounddevice, avec les niveaux envoyés à l'interface."""
    import numpy as np
    import sounddevice as sd
    from elevenlabs.conversational_ai.conversation import AudioInterface

    def rms(buf):
        x = np.frombuffer(buf, dtype=np.int16).astype(np.float32)
        if x.size == 0:
            return 0.0
        return float(min(1.0, np.sqrt(np.mean(x * x)) / 6000.0))

    class SoundDeviceAudioInterface(AudioInterface):
        RATE = 16000
        IN_FRAMES = 4000      # 250 ms, taille conseillée par ElevenLabs
        OUT_FRAMES = 1000     # 62,5 ms

        def start(self, input_callback):
            self.input_callback = input_callback
            self.output_queue = queue.Queue()
            self.should_stop = threading.Event()
            self.speaking_until = 0.0
            self.in_stream = sd.RawInputStream(
                samplerate=self.RATE, channels=1, dtype="int16",
                blocksize=self.IN_FRAMES, callback=self._in_callback,
            )
            self.out_stream = sd.RawOutputStream(
                samplerate=self.RATE, channels=1, dtype="int16", blocksize=self.OUT_FRAMES,
            )
            self.in_stream.start()
            self.out_stream.start()
            self.output_thread = threading.Thread(target=self._output_loop, daemon=True)
            self.output_thread.start()

        def stop(self):
            self.should_stop.set()
            self.output_thread.join(timeout=1)
            for s in (self.in_stream, self.out_stream):
                s.stop()
                s.close()

        def output(self, audio: bytes):
            self.output_queue.put(audio)

        def interrupt(self):
            try:
                while True:
                    self.output_queue.get_nowait()
            except queue.Empty:
                pass
            ui.level(out=0.0)
            ui.set_state("listening")

        def _output_loop(self):
            CHUNK = self.OUT_FRAMES * 2            # octets par bloc de 62,5 ms
            while not self.should_stop.is_set():
                try:
                    audio = self.output_queue.get(timeout=0.1)
                except queue.Empty:
                    if ui.state == "speaking" and time.time() > self.speaking_until:
                        ui.level(out=0.0)
                        ui.set_state("listening")
                    continue
                ui.set_state("speaking")
                # écrit par petits blocs pour que le globe suive la voix de près
                for i in range(0, len(audio), CHUNK):
                    piece = audio[i:i + CHUNK]
                    self.speaking_until = time.time() + len(piece) / (2 * self.RATE) + 0.35
                    ui.level(out=rms(piece))
                    self.out_stream.write(piece)

        def _in_callback(self, indata, frames, time_info, status):
            data = bytes(indata)
            speaking = time.time() < self.speaking_until
            # Sans casque : on coupe le micro pendant qu'Argos parle pour qu'il ne s'entende pas.
            if MUTE_WHILE_SPEAKING and speaking:
                data = np.zeros(frames, dtype=np.int16).tobytes()
            elif not speaking:
                ui.level(mic=rms(data))
            if self.input_callback:
                self.input_callback(data)

    return SoundDeviceAudioInterface()


# ---------- Conversation ----------

def run_conversation(client, ui):
    from elevenlabs.conversational_ai.conversation import Conversation

    def on_user(text):
        log(f"Toi   : {text}")
        ui.message("user", text)
        ui.set_state("thinking")

    def on_agent(text):
        log(f"Argos : {text}")
        ui.message("agent", text)

    def on_correction(original, corrected):
        ui.correct(corrected)

    conversation = Conversation(
        client,
        AGENT_ID,
        user_id=os.getenv("ARGOS_USER_ID", "argos-utilisateur"),
        requires_auth=True,
        audio_interface=make_audio_interface(ui),
        callback_agent_response=on_agent,
        callback_agent_response_correction=on_correction,
        callback_user_transcript=on_user,
        callback_latency_measurement=lambda ms: ui.publish(type="latency", ms=int(ms)),
    )

    # Ctrl+C pendant une conversation (mode console) : on raccroche proprement.
    previous = None
    if threading.current_thread() is threading.main_thread():
        previous = signal.signal(signal.SIGINT, lambda *_: conversation.end_session())
    try:
        conversation.start_session()
        conversation.wait_for_session_end()
    finally:
        if previous is not None:
            signal.signal(signal.SIGINT, previous)


def argos_loop(ui, wake_event, args, phrase_box):
    """Boucle principale d'Argos : attendre le réveil, converser, se rendormir."""
    engine, client, refresh = None, None, threading.Event()
    if BACKEND == "local":
        from argos_local import LocalEngine
        engine = LocalEngine(ui, log)
        ui.on_chat = engine.chat                     # mode texte depuis l'interface
        ui.on_say = engine.say                       # essai de voix depuis les réglages
        ui.on_profile = engine.profile_changed
        ui.on_applis = engine.tools.applis_api        # applications apprises (bêta), depuis les réglages
    else:
        if not API_KEY or API_KEY == "colle_ta_cle_ici" or not AGENT_ID:
            log("ELEVENLABS_API_KEY ou ARGOS_AGENT_ID manque dans le fichier .env")
            ui.set_usage({"error": "Clé ou agent ElevenLabs absent du fichier .env. Passe ARGOS_BACKEND=local pour le mode gratuit."})
            return
        from elevenlabs.client import ElevenLabs
        client = ElevenLabs(api_key=API_KEY)
        threading.Thread(target=usage_loop, args=(client, ui, refresh), daemon=True).start()

    oww = None
    if not args.hotkey:
        try:
            model, phrase_box[0] = resolve_wake_model()
            oww = load_wake_model(model)
        except Exception as e:
            phrase_box[0] = None
            log(f"[mot d'éveil] indisponible : {e}")
    if engine:
        engine.wake_event = wake_event               # Ctrl+Alt+A coupe la parole
        engine.oww = oww                             # le mot d'éveil aussi
    log("Argos veille (" + ("mode local" if engine else "ElevenLabs") + ") : "
        + (f"dis « {phrase_box[0]} », " if oww else "") + f"appuie sur {HOTKEY} ou clique sur le noyau.")

    while True:
        said = wait_for_wake(oww, wake_event, engine)
        wake_event.clear()
        if engine:
            engine.wake_audio = said                 # « OK Argos, ouvre Word » : la commande suit directement
        winsound.Beep(880, 120)
        log("--- Argos écoute ---")
        ui.show()
        ui.set_session(True)
        ui.set_state("listening")
        try:
            if engine:
                engine.converse()
            else:
                run_conversation(client, ui)
        except Exception as e:                        # réseau coupé, clé refusée, Ollama éteint...
            text = str(e)
            log(f"[erreur] {text[:400]}")
            if "missing_permissions" in text:
                ui.message("agent", "Ma clé ElevenLabs n'a pas les droits nécessaires. Vérifie que les agents sont en écriture.")
            elif engine:
                ui.message("agent", text)
            time.sleep(1)
        ui.set_session(False)
        ui.set_state("idle")
        wake_event.clear()                            # ignore un raccourci pressé pendant l'échange
        refresh.set()
        winsound.Beep(440, 120)
        log("--- Argos se rendort ---")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--hotkey", action="store_true", help="désactive le mot d'éveil vocal")
    args = p.parse_args()

    if not acquire_single_instance():
        # Argos tourne déjà : on affiche juste son interface.
        log("Argos est déjà lancé : affichage de son interface.")
        open_ui_window()
        return

    if MIGRATED:
        log(f"[profil] ancienne installation : données copiées dans {profil.DATA} (les originaux restent en place).")
    wake_event = threading.Event()
    history = History()
    try:
        ui = Interface(history, wake_event)
    except OSError:
        log(f"Le port {UI_PORT} est occupé par un autre programme. Change ARGOS_UI_PORT dans .env.")
        return

    try:
        import keyboard
        keyboard.add_hotkey(HOTKEY, wake_event.set)
    except Exception as e:
        log(f"[raccourci] indisponible : {e}")

    def tag_links():
        try:
            from argos_taskbar import tag_shortcuts
            tag_shortcuts(log)
        except Exception as e:
            log(f"[barre des tâches] raccourcis non modifiés : {e}")
    threading.Thread(target=tag_links, daemon=True).start()

    threading.Thread(target=maj_loop, args=(ui,), daemon=True).start()

    phrase_box = ["…"]
    worker = threading.Thread(target=argos_loop, args=(ui, wake_event, args, phrase_box), daemon=True)
    worker.start()

    if INDICATOR:
        try:
            from argos_indicator import Indicator
            hk = HOTKEY.replace("ctrl", "Ctrl").replace("alt", "Alt").replace("shift", "Maj")

            def hint():
                return "Argos veille. " + (f"Dis « {phrase_box[0]} » ou " if phrase_box[0] else "") + f"{hk}."

            ind = Indicator(lambda: ui.state, "Argos veille.", ui.show, lambda: shutdown(ui))
            ind._hint_idle_fn = hint
            ind.hint_idle = hint()
            def refresh_hint():
                ind.hint_idle = hint()
                ind.root.after(2000, refresh_hint)
            refresh_hint()
            ind.run()                                 # bloque jusqu'à l'arrêt d'Argos
            return
        except Exception as e:
            log(f"[témoin] indisponible : {e}")
    worker.join()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("Argos hors ligne.")
