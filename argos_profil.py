"""
Profil de l'utilisateur, autorisations et emplacement de ses données.

Le code d'Argos vit dans son dossier ; tout ce qui appartient à l'utilisateur (prénom, mémoire, notes,
rappels, historique, journaux, jetons Google, .env) vit dans %APPDATA%\\Argos. Chaque compte Windows a
donc son propre Argos, et le dossier du code peut être publié ou mis à jour sans rien perdre.

Au premier lancement après la mise à jour, les fichiers d'une ancienne installation (rangés à côté du
code) sont COPIÉS dans ce dossier, jamais déplacés.
"""
import json
import os
import re
import secrets
import shutil
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.getenv("ARGOS_DATA") or os.path.join(os.environ.get("APPDATA") or HERE, "Argos")
PROFIL_FILE = os.path.join(DATA, "profil.json")
JETON_FILE = os.path.join(DATA, "jeton.txt")

# Fichiers d'une installation d'avant le 11/12/2026, rangés à côté du code
ANCIENS = ["memoire.md", "notes.md", "rappels.json", "point_matin.json", "historique.jsonl",
           "credentials.json", "token_google.json", "prononciation.txt", "vocabulaire.txt", ".env"]

# Ce que l'utilisateur autorise, catégorie par catégorie. « defaut » est le choix prudent d'une
# nouvelle installation ; une installation migrée garde tout ce qu'elle faisait déjà.
CATEGORIES = [
    {"cle": "applis", "nom": "Applications et dossiers", "defaut": True,
     "detail": "Ouvrir ou fermer une application, un site ou un dossier ; lister les applications installées.",
     "outils": ["ouvrir", "fermer", "lister_applications"]},
    {"cle": "navigateur", "nom": "Navigateur", "defaut": True,
     "detail": "Ouvrir une recherche sur YouTube, Google, Amazon, Spotify… ou une chaîne Twitch.",
     "outils": ["rechercher_sur_site", "twitch_chaine", "rechercher_web"]},
    {"cle": "piloter", "nom": "Piloter les applications ouvertes", "defaut": False,
     "detail": "Lire les boutons d'une fenêtre, cliquer, suivre des menus, écrire dans un champ sans valider. "
               "Jamais dans un terminal, le registre ou un gestionnaire de mots de passe ; « envoyer », "
               "« supprimer », « acheter »… demandent ton accord.",
     "outils": ["appli_voir", "appli_cliquer", "appli_naviguer", "appli_ecrire"]},
    {"cle": "apprentissage", "nom": "Apprendre des applications (bêta)", "defaut": False, "requiert": "piloter", "beta": True,
     "detail": "BÊTA. Argos lit une application que tu lui désignes, en garde une fiche, et retient les tâches que tu "
               "lui expliques pour les refaire. Il peut se tromper de bouton ou être perdu après une mise à jour de "
               "l'application : la première exécution de chaque tâche, et toute étape qui envoie, supprime, achète "
               "ou publie, demandent ton accord. Demande aussi « Piloter les applications ouvertes ».",
     "outils": ["appli_apprendre", "appli_fiche", "appli_enseigner", "appli_recette"]},
    {"cle": "word", "nom": "Word", "defaut": True,
     "detail": "Créer un document, rédiger un texte long, compléter un document même ouvert.",
     "outils": ["document_word"]},
    {"cle": "whatsapp", "nom": "WhatsApp Desktop", "defaut": False,
     "detail": "Ouvrir une discussion et préparer un message. Il n'est envoyé qu'après ton « oui ».",
     "outils": ["whatsapp_envoyer"]},
    {"cle": "google", "nom": "Gmail et Google Agenda", "defaut": False,
     "detail": "Lire tes derniers mails (lecture seule), lire ton agenda, ajouter un événement après accord. "
               "Demande une connexion Google.",
     "outils": ["mails", "agenda", "ajouter_evenement"]},
    {"cle": "ecran", "nom": "Écran", "defaut": False,
     "detail": "Faire une capture et décrire ou lire ce qui est affiché. L'image est analysée sur ton PC.",
     "outils": ["regarder_ecran", "capture_ecran"]},
    {"cle": "presse_papiers", "nom": "Presse-papiers", "defaut": False,
     "detail": "Lire le texte que tu as copié (pour le résumer, le traduire…) ou y copier un texte.",
     "outils": ["presse_papiers"]},
    {"cle": "fichiers", "nom": "Fichiers", "defaut": True,
     "detail": "Chercher un fichier ou un dossier, ouvrir le dernier téléchargé. Les programmes (.exe…) ne sont jamais ouverts.",
     "outils": ["chercher_fichier", "dernier_fichier"]},
    {"cle": "systeme", "nom": "Système", "defaut": True,
     "detail": "Volume, musique, verrouillage, état du PC ; veille, redémarrage et arrêt après confirmation.",
     "outils": ["volume", "media", "verrouiller_ecran", "etat_pc", "alimentation"]},
    {"cle": "web", "nom": "Infos en ligne", "defaut": True,
     "detail": "Météo et résumés Wikipédia. Seule ta question part sur Internet.",
     "outils": ["meteo", "wikipedia"]},
    {"cle": "organisation", "nom": "Organisation et mémoire", "defaut": True,
     "detail": "Minuteurs, rappels, carnet de notes, point du matin, mémoire de ce que tu lui demandes de retenir.",
     "outils": ["minuteur", "rappel", "noter", "lire_notes", "retenir", "oublier", "point_du_matin"]},
    {"cle": "croquette", "nom": "Croquette Clipper", "defaut": False, "module": "croquette",
     "detail": "Module facultatif pour l'application Croquette Clipper : état, commentaires, réponses publiques après accord.",
     "outils": ["croquette_etat", "croquette_commentaires", "croquette_repondre"]},
]
OUTIL_CATEGORIE = {o: c["cle"] for c in CATEGORIES for o in c["outils"]}

VOIX_EDGE = {"fr-FR-HenriNeural": "Henri", "fr-FR-RemyMultilingualNeural": "Rémy",
             "fr-FR-DeniseNeural": "Denise", "fr-FR-VivienneMultilingualNeural": "Vivienne"}

_lock = threading.RLock()
_profil = None


def chemin(*parts):
    """Chemin d'un fichier de données de l'utilisateur (le dossier est créé au besoin)."""
    os.makedirs(DATA, exist_ok=True)
    return os.path.join(DATA, *parts)


def documents():
    """Dossier Documents réel (il peut être redirigé vers OneDrive)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            return os.path.expandvars(winreg.QueryValueEx(k, "Personal")[0])
    except Exception:
        return os.path.join(os.path.expanduser("~"), "Documents")


def _defaut(migre):
    return {
        "version": 1,
        "configure": False,               # l'assistant de premier lancement a-t-il été terminé ?
        "migre": migre,
        "prenom": "",
        "prononciation": "",              # comment la voix doit dire le prénom, si elle l'écorche
        "ville": os.getenv("ARGOS_VILLE", "Paris"),
        "voix": os.getenv("ARGOS_TTS", "piper").strip().lower(),       # piper (hors ligne) ou edge (en ligne)
        "voix_edge": os.getenv("EDGE_VOICE", "fr-FR-HenriNeural"),
        # une bêta n'est jamais activée d'office, même sur une ancienne installation
        "autorisations": {c["cle"]: (True if migre and not c.get("beta") else c["defaut"]) for c in CATEGORIES},
        "journal_detaille": migre,
        # Modules facultatifs : invisibles (réglages, prompt, outils) tant qu'ils ne sont pas configurés
        "modules": {"croquette": migre},        # reflexion.log : utile pour diagnostiquer, contient les échanges
        "dossier_creations": (os.path.join(HERE, "Création d'Argos")
                              if migre and os.path.isdir(os.path.join(HERE, "Création d'Argos"))
                              else os.path.join(documents(), "Création d'Argos")),
        "cree": time.strftime("%Y-%m-%d %H:%M"),
    }


def migrer(log=print):
    """Copie les données d'une ancienne installation vers %APPDATA%\\Argos (une seule fois)."""
    os.makedirs(DATA, exist_ok=True)
    if os.path.exists(PROFIL_FILE):
        return False
    copies = []
    for nom in ANCIENS:
        src, dst = os.path.join(HERE, nom), os.path.join(DATA, nom)
        if os.path.isfile(src) and not os.path.exists(dst):
            shutil.copy2(src, dst)
            copies.append(nom)
    migre = bool(copies) and any(n in copies for n in ("historique.jsonl", ".env", "memoire.md"))
    _ecrire(_defaut(migre))
    if copies:
        log(f"[profil] ancienne installation : {len(copies)} fichier(s) copié(s) dans {DATA}")
    return migre


def _ecrire(p):
    global _profil
    octets = json.dumps(p, ensure_ascii=False, indent=1).encode("utf-8")
    os.makedirs(DATA, exist_ok=True)
    tmp = PROFIL_FILE + ".tmp"
    with open(tmp, "wb") as f:
        f.write(octets)
    os.replace(tmp, PROFIL_FILE)
    _profil = p


def get():
    """Profil courant (lu une fois, puis gardé en mémoire)."""
    global _profil
    with _lock:
        if _profil is None:
            try:
                with open(PROFIL_FILE, encoding="utf-8") as f:
                    p = json.load(f)
            except (OSError, ValueError):
                p = _defaut(False)
            base = _defaut(p.get("migre", False))
            base.update(p)
            base["autorisations"] = {**_defaut(p.get("migre", False))["autorisations"], **p.get("autorisations", {})}
            _profil = base
        return _profil


def mettre_a_jour(changes):
    """Enregistre les champs modifiés depuis l'interface (les autres restent)."""
    with _lock:
        p = dict(get())
        for k in ("prenom", "prononciation", "ville", "voix", "voix_edge", "journal_detaille", "configure",
                  "dossier_creations"):
            if k in changes:
                v = changes[k]
                if isinstance(v, str):
                    v = v.strip()[:120]
                p[k] = v
        if p.get("voix") not in ("piper", "edge"):
            p["voix"] = "piper"
        if p.get("voix_edge") not in VOIX_EDGE:
            p["voix_edge"] = "fr-FR-HenriNeural"
        if isinstance(changes.get("autorisations"), dict):
            known = {c["cle"] for c in CATEGORIES}
            p["autorisations"] = {**p["autorisations"],
                                  **{k: bool(v) for k, v in changes["autorisations"].items() if k in known}}
        _ecrire(p)
        return p


def prenom():
    return get().get("prenom", "").strip()


def nom_ou(defaut="l'utilisateur"):
    return prenom() or defaut


def module_actif(nom):
    """Un module facultatif (Croquette Clipper) n'existe pour Argos que s'il est configuré :
    variable ARGOS_CROQUETTE_DOSSIER, ou installation qui l'utilisait déjà."""
    if not nom:
        return True
    if nom == "croquette" and (os.getenv("ARGOS_CROQUETTE_DOSSIER") or os.getenv("ARGOS_CROQUETTE_URL")):
        return True
    return bool(get().get("modules", {}).get(nom))


def categories_visibles():
    return [c for c in CATEGORIES if module_actif(c.get("module", ""))]


def autorise(outil):
    cat = OUTIL_CATEGORIE.get(outil)
    if cat is None:
        return True
    c = next(x for x in CATEGORIES if x["cle"] == cat)
    a = get()["autorisations"]
    return (module_actif(c.get("module", "")) and bool(a.get(cat, False))
            and (not c.get("requiert") or bool(a.get(c["requiert"], False))))


def categories_refusees():
    a = get()["autorisations"]
    return [c for c in categories_visibles() if not a.get(c["cle"], False)]


def jeton():
    """Secret partagé entre Argos et sa page : sans lui, aucune page web ni aucun programme ne peut le
    commander par son serveur local. Créé une fois, lisible par l'utilisateur seulement (son dossier)."""
    try:
        with open(JETON_FILE, encoding="utf-8") as f:
            t = f.read().strip()
            if len(t) >= 32:
                return t
    except OSError:
        pass
    t = secrets.token_urlsafe(32)
    os.makedirs(DATA, exist_ok=True)
    with open(JETON_FILE, "w", encoding="utf-8") as f:
        f.write(t)
    return t


# Ce qu'Argos refuse de retenir : la mémoire est un fichier texte lisible, pas un coffre-fort
SENSIBLE = re.compile(
    r"(mots? de passe|password|passcode|\bmdp\b|\bpin\b|cryptogramme|\bcvv\b|\bcvc\b|identifiants? de connexion|"
    r"\b(digi)?codes?\b(?! postal)(?! en\b)[^.\n]{0,40}?\d{3,}|"   # « le code de ma carte est 4821 », digicode, code wifi
    r"\bcodes? (secret|confidentiel|d'acc[eè]s|de (la |ma |ta )?carte|bancaire|cb)\b|"
    r"carte (bleue|bancaire|de cr[eé]dit|vitale)[^.\n]{0,40}?\d{3,}|"
    r"\b(?:\d[ -]?){13,19}\b|"                        # numéro de carte
    r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){3,7}\b|"     # IBAN
    r"\b[12]\s?\d{2}\s?\d{2}\s?\d{2}\s?\d{3}\s?\d{3}\s?\d{2}\b)",   # numéro de sécurité sociale
    re.I)


def sensible(texte):
    return bool(SENSIBLE.search(texte or ""))


def tourner(path, max_octets=2_000_000, garder=1_000_000):
    """Journal trop gros : on garde la fin, coupée sur une ligne entière."""
    try:
        if os.path.getsize(path) <= max_octets:
            return
        with open(path, "rb") as f:
            f.seek(-garder, os.SEEK_END)
            reste = f.read()
        reste = reste[reste.find(b"\n") + 1:]
        with open(path, "wb") as f:
            f.write(reste)
    except OSError:
        pass


def diagnostic():
    """Le matériel et les logiciels dont Argos a besoin, pour l'écran d'accueil."""
    import subprocess
    import urllib.request
    d = {"donnees": DATA}
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=8, creationflags=0x08000000).stdout.strip()
        if out:
            nom, mo = [x.strip() for x in out.splitlines()[0].split(",")]
            d["gpu"] = {"nom": nom, "vram_go": round(int(mo) / 1024, 1)}
    except Exception:
        d["gpu"] = None
    try:
        import psutil
        d["ram_go"] = round(psutil.virtual_memory().total / 1024 ** 3, 1)
        d["disque_libre_go"] = round(shutil.disk_usage(HERE).free / 1024 ** 3, 1)
    except Exception:
        pass
    try:
        with urllib.request.urlopen(os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/") + "/api/tags",
                                    timeout=3) as r:
            d["ollama"] = sorted(m["name"] for m in json.loads(r.read()).get("models", []))
    except Exception:
        d["ollama"] = None
    try:
        import sounddevice as sd
        dev = sd.query_devices(kind="input")
        d["micro"] = dev.get("name") if dev else None
    except Exception:
        d["micro"] = None
    d["google"] = os.path.exists(os.path.join(DATA, "credentials.json"))
    return d
