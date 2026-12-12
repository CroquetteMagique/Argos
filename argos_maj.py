"""
Mises à jour d'Argos par les « Releases » GitHub.

Pour publier une mise à jour : changer VERSION ci-dessous, pousser, puis créer une Release
dont l'étiquette est cette version (v1.1.0). Son texte s'affiche dans le panneau de mise à jour
de chaque utilisateur. Argos vérifie au démarrage puis toutes les 6 heures (ARGOS_MAJ=false
pour couper : la seule requête envoyée est celle à api.github.com).
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile

VERSION = "1.0.0"
DEPOT = "CroquetteMagique/Argos"
HERE = os.path.dirname(os.path.abspath(__file__))
REQUIREMENTS = os.path.join("installation", "requirements.txt")


def _v(tag):
    return tuple(int(x) for x in re.findall(r"\d+", tag)[:3])


def _get(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "Argos", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def verifier():
    """La dernière Release si elle est plus récente que cette copie d'Argos, sinon None."""
    try:
        r = json.loads(_get(f"https://api.github.com/repos/{DEPOT}/releases/latest"))
    except urllib.error.HTTPError as e:
        if e.code == 404:                            # aucune Release publiée
            return None
        raise
    if _v(r["tag_name"]) <= _v(VERSION):
        return None
    return {"version": r["tag_name"].lstrip("v"), "titre": r.get("name") or r["tag_name"],
            "notes": (r.get("body") or "").strip()[:6000], "date": (r.get("published_at") or "")[:10],
            "zip": r["zipball_url"], "page": r["html_url"], "actuelle": VERSION,
            "git": os.path.isdir(os.path.join(HERE, ".git"))}


def installer(info, etape):
    """Télécharge la Release et remplace les fichiers d'Argos qui ont changé.

    Les données (%APPDATA%\\Argos), .venv, agent-desktop et voix ne sont pas dans l'archive : intacts.
    """
    if info["git"]:
        raise RuntimeError("copie Git : fais « git pull » à la place.")
    etape("Téléchargement…")
    archive = zipfile.ZipFile(io.BytesIO(_get(info["zip"], timeout=120)))
    with tempfile.TemporaryDirectory() as tmp:
        archive.extractall(tmp)                      # extractall écarte les chemins absolus et « .. »
        (racine,) = [os.path.join(tmp, d) for d in os.listdir(tmp)]   # CroquetteMagique-Argos-xxxx/
        etape("Installation des fichiers…")
        # ponytail: pas d'annulation si une copie échoue en route ; un fichier retiré du dépôt reste en place.
        changes = []
        for dossier, _, fichiers in os.walk(racine):
            for nom in fichiers:
                src = os.path.join(dossier, nom)
                rel = os.path.relpath(src, racine)
                dst = os.path.join(HERE, rel)
                if os.path.exists(dst):
                    with open(src, "rb") as a, open(dst, "rb") as b:
                        if a.read() == b.read():
                            continue
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(src, dst)
                changes.append(rel)
    if REQUIREMENTS in changes:
        etape("Mise à jour des bibliothèques (quelques minutes)…")
        py = os.path.join(os.path.dirname(sys.executable), "python.exe")
        subprocess.run([py, "-m", "pip", "install", "-r", os.path.join(HERE, REQUIREMENTS)],
                       cwd=HERE, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    return changes


def relancer():
    """Relance Argos.vbs 4 s plus tard, une fois ce processus fermé (verrou et port libérés)."""
    subprocess.Popen([sys.executable, "-c", "import os, sys, time; time.sleep(4); os.startfile(sys.argv[1])",
                      os.path.join(HERE, "Argos.vbs")],
                     creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP, close_fds=True)


if __name__ == "__main__":
    assert _v("v1.10.0") > _v("1.9.3") and _v("v1.0.0") == _v(VERSION) and _v("2.0") > _v("1.9.9")
    print("Version locale :", VERSION, "| en ligne :", verifier() or "à jour")
