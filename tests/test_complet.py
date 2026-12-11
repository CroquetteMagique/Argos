"""Check complet d'Argos : chaque outil, le cerveau, la voix, l'écoute et l'interface.
Les fichiers de notes, mémoire, rappels et captures vont dans un dossier de test."""
import json, os, sys, tempfile, threading, time, traceback, urllib.request
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
OUT = os.path.join(HERE, "tests", "check_complet.txt")
lines, results = [], []
def log(s):
    lines.append(str(s)); print(s)
    open(OUT, "w", encoding="utf-8").write("\n".join(lines))
def check(name, fn, ok=lambda r: True):
    t0 = time.time()
    try:
        r = fn()
        good = ok(r)
        results.append((name, good))
        log(f"[{'OK ' if good else 'KO '}] {name} ({time.time()-t0:.1f}s) : {str(r)[:260]}")
        return r
    except Exception as e:
        results.append((name, False))
        log(f"[KO ] {name} ({time.time()-t0:.1f}s) : EXCEPTION {e!r}")
        log(traceback.format_exc()[-600:])

TMP = tempfile.mkdtemp(prefix="argos_check_")
import argos_tools as at
at.NOTES_FILE, at.MEMORY_FILE = os.path.join(TMP, "notes.md"), os.path.join(TMP, "memoire.md")
at.REMINDERS_FILE, at.CAPTURES_DIR = os.path.join(TMP, "rappels.json"), os.path.join(TMP, "captures")
announces = []
tb = at.ToolBox(lambda t: announces.append(t), log)
opened = []
tb._open_url = lambda url, nav="": opened.append((url, nav))
time.sleep(4)

log("===== 1. OUTILS =====")
check("liste des applis indexées", lambda: len(tb.apps), lambda r: r > 50)
check("ouvrir : retrouver Claude (phrase longue)", lambda: tb._find_app(at._norm("Claude l'application d'entropique")), lambda r: bool(r))
check("ouvrir : retrouver Croquette Clipper (mal entendu)", lambda: tb._find_app(at._norm("croquet clipper")), lambda r: bool(r))
check("ouvrir : site Twitch dans Edge", lambda: (tb.t_ouvrir("Twitch sur Edge"), opened[-1]), lambda r: "twitch" in r[1][0])
check("lister_applications obs", lambda: tb.t_lister_applications("obs"), lambda r: "OBS" in r)
check("rechercher_sur_site youtube", lambda: (tb.t_rechercher_sur_site("youtube", "tuto ROS2"), opened[-1][0]), lambda r: "youtube.com/results" in r[1])
check("twitch_chaine", lambda: (tb.t_twitch_chaine("Anim 027"), opened[-1][0]), lambda r: r[1].endswith("/anim027"))
check("rechercher_web", lambda: (tb.t_rechercher_web("météo Prague"), opened[-1][0]), lambda r: "google" in r[1])
check("wikipedia", lambda: tb.t_wikipedia("Alès"), lambda r: len(r) > 80)
check("meteo demain", lambda: tb.t_meteo(jour="demain"), lambda r: "degr" in r)
check("etat_pc", lambda: tb.t_etat_pc(), lambda r: "%" in r or "pour cent" in r)
check("volume monter", lambda: tb.t_volume("monter", 1))
check("volume baisser", lambda: tb.t_volume("baisser", 1))
check("capture_ecran", lambda: tb.t_capture_ecran(), lambda r: os.listdir(at.CAPTURES_DIR) != [])
check("minuteur (5 s)", lambda: (tb.t_minuteur(0.05, "test"), time.sleep(6.5), announces[-1] if announces else None)[::2],
      lambda r: r[1] and "terminé" in r[1])
check("rappel", lambda: (tb.t_rappel("23:59", "test du check"), len(json.load(open(at.REMINDERS_FILE)))), lambda r: r[1] >= 1)
check("noter", lambda: tb.t_noter("acheter du pain"))
check("lire_notes", lambda: tb.t_lire_notes(), lambda r: "pain" in r)
check("retenir", lambda: tb.t_retenir("mon plat préféré est la raclette"))
check("mémoire relue par le cerveau", lambda: tb.memory_text(), lambda r: "raclette" in r)
check("oublier", lambda: tb.t_oublier("raclette"), lambda r: "raclette" not in tb.memory_text())
check("alimentation (sans confirmer)", lambda: tb.t_alimentation("veille"), lambda r: "confirmation" in r and tb.pending)
tb.pending = None
check("mails", lambda: tb.t_mails(3, True))
check("agenda", lambda: tb.t_agenda("aujourd'hui"))
check("ajouter_evenement (sans confirmer)", lambda: tb.t_ajouter_evenement("Test", "demain", "10:00"))
tb.pending = None
check("chercher_fichier", lambda: tb.t_chercher_fichier("argos"), lambda r: "trouvé" in r)
check("dernier_fichier (sans ouvrir)", lambda: tb.t_dernier_fichier("téléchargements", False), lambda r: "récent" in r or "vide" in r)
clip_before = None
try:
    clip_before = at.clipboard_read()
except Exception:
    pass
check("presse_papiers copier", lambda: tb.t_presse_papiers("copier", "Texte de test d'Argos"))
check("presse_papiers lire", lambda: tb.t_presse_papiers("lire"), lambda r: "Texte de test d'Argos" in r)
if clip_before is not None:
    at.clipboard_write(clip_before)                      # remet ce que l'utilisateur avait copié
check("point_du_matin (données)", lambda: tb.t_point_du_matin(), lambda r: "Météo" in r)
import subprocess
subprocess.Popen(["calc.exe"]); time.sleep(4)
check("appli_voir calculatrice", lambda: tb.t_appli_voir("calculatrice"), lambda r: "Sept" in r)
check("appli_cliquer calculatrice", lambda: tb.t_appli_cliquer("calculatrice", "Sept"), lambda r: "Clic" in r and "refusé" not in r)
check("appli_cliquer protégé (supprimer)", lambda: tb.t_appli_cliquer("calculatrice", "Supprimer tout"), lambda r: "confirmation" in r)
tb.pending = None
check("fermer calculatrice", lambda: tb.t_fermer("calculatrice"), lambda r: "fermée" in r)

log("\n===== 2. CERVEAU (gemma4 + outils) =====")
import argos_local as al
E = al.LocalEngine.__new__(al.LocalEngine)
E.model = "gemma4:e4b"; E.tools_supported = None; E.think_supported = None; E.memory = []
E.log = lambda s: log("   " + s); E.ready = threading.Event(); E.interrupt = threading.Event()
E.wake_event = None; E.oww = None; E.vocab = al.load_vocab()
class UI:
    state = "idle"
    def set_state(self, s): pass
    def message(self, who, text): pass
E.ui = UI(); E.tools = tb; tb.vision, tb.compose = E.vision, E.compose
for phrase, expect in [("Merci Argos, c'est super.", None), ("Quel temps fera-t-il demain ?", "meteo"),
                       ("Combien de mémoire j'utilise ?", "etat_pc"), ("Note que je dois appeler le dentiste.", "noter"),
                       ("Qui était Victor Hugo ?", None), ("Est-ce que j'ai Discord ?", "lister_applications"),
                       ("Monte le son.", "volume"), ("Baisse le son.", "volume")]:
    before = len(lines)
    t0 = time.time()
    try:
        reply = " ".join(E._stream_reply(phrase))
    except Exception as e:
        reply = f"EXCEPTION {e!r}"
    called = " ".join(lines[before:])
    good = (expect is None or f"[outil] {expect}" in called) and "EXCEPTION" not in reply
    results.append((f"cerveau : {phrase}", good))
    log(f"[{'OK ' if good else 'KO '}] « {phrase} » ({time.time()-t0:.1f}s) -> {reply[:200]}")

log("\n===== 3. VOIX ET ÉCOUTE =====")
from piper import PiperVoice
E.voice = PiperVoice.load(os.path.join(HERE, "voix", al.PIPER_VOICE + ".onnx"))
phrase = "Ouvre Twitch et mets le stream de Croquette Clipper."
for engine in ("edge", "piper"):
    al.TTS_ENGINE = engine; E.edge_retry_at = 0
    audio = check(f"voix {engine}", lambda: E._synth(E.speech_text(phrase)), lambda r: len(r[0]) > 10000)
al.TTS_ENGINE = "piper"
import numpy as np
a, rate = E._synth(E.speech_text(phrase))
x = np.frombuffer(a, dtype=np.int16).astype(np.float32)
idx = np.arange(0, len(x), rate / 16000.0)
x16 = np.interp(idx, np.arange(len(x)), x).astype(np.int16)
al.enable_cuda_libs()
from faster_whisper import WhisperModel
E.whisper = WhisperModel(al.WHISPER_MODEL, device="cuda", compute_type="float16"); E.whisper_device = "carte graphique"
heard = check("écoute (Whisper relit la voix d'Argos)", lambda: E._transcribe(x16), lambda r: "twitch" in r.lower())
log(f"   phrase dite : {phrase}")

log("\n===== 4. INTERFACE, ÉVEIL, MAINS =====")
check("interface Argos (port 8765)", lambda: urllib.request.urlopen("http://127.0.0.1:8765/", timeout=5).status, lambda r: r == 200)
check("modèle du mot d'éveil", lambda: [f for f in os.listdir(os.path.join(HERE, ".venv", "Lib", "site-packages", "openwakeword", "resources", "models")) if "jarvis" in f], lambda r: bool(r))
check("mot d'éveil « OK Argos » entraîné", lambda: [f for f in os.listdir(HERE) if f.endswith(".onnx") and "argos" in f.lower()], lambda r: bool(r))
check("agent-desktop", lambda: __import__("argos_desktop").call("version").get("data"), lambda r: bool(r))
check("accès Google (credentials.json)", lambda: os.path.exists(os.path.join(HERE, "credentials.json")), lambda r: r)
check("dossier Croquette Clipper configuré", lambda: at.CROQUETTE_DIR or "non", lambda r: r != "non")

ok = sum(1 for _, g in results if g)
log(f"\n===== BILAN : {ok}/{len(results)} OK =====")
for n, g in results:
    if not g:
        log(f"   KO : {n}")
log("FIN")
