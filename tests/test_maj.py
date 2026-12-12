"""Vérifie les mises à jour (argos_maj.py), hors ligne : GitHub est simulé, l'installation se fait
dans un dossier temporaire. Lancer depuis la racine : .venv\\Scripts\\python.exe tests\\test_maj.py"""
import io, json, os, sys, tempfile, zipfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import argos_maj as m

# 1. comparaison des versions
assert m._v("v1.10.0") > m._v("1.9.3") and m._v("2.0") > m._v("1.9.9") and m._v("v1.0.0") == m._v("1.0.0")

# 2. une Release plus récente est proposée, pas une égale ou plus ancienne
m.HERE = tempfile.mkdtemp(prefix="argos-maj-")             # jamais le vrai dossier d'Argos
m.VERSION = "1.0.0"
release = {"tag_name": "v1.1.0", "name": "Argos 1.1", "body": "Nouveau : panneau de mise à jour.",
           "published_at": "2026-12-12T10:00:00Z", "zipball_url": "zip", "html_url": "page"}
archive = io.BytesIO()
with zipfile.ZipFile(archive, "w") as z:
    z.writestr("CroquetteMagique-Argos-abc123/argos_pc.py", "nouveau")
    z.writestr("CroquetteMagique-Argos-abc123/polices/neuve.woff2", "police")
    z.writestr("CroquetteMagique-Argos-abc123/LICENSE", "même")
    z.writestr("CroquetteMagique-Argos-abc123/../evasion.txt", "non")      # chemin piégé
m._get = lambda url, timeout=15: archive.getvalue() if url == "zip" else json.dumps(release).encode()

info = m.verifier()
assert info and info["version"] == "1.1.0" and info["notes"].startswith("Nouveau") and not info["git"]
release["tag_name"] = "v1.0.0"
assert m.verifier() is None
release["tag_name"] = "v1.1.0"

# 3. installation : fichiers changés remplacés, identiques laissés, rien hors du dossier
for nom, texte in (("argos_pc.py", "ancien"), ("LICENSE", "même")):
    with open(os.path.join(m.HERE, nom), "w", encoding="utf-8") as f:
        f.write(texte)
etapes = []
changes = m.installer(info, etapes.append)
# « ../evasion.txt » : zipfile retire le « .. », le fichier reste dans le dossier d'Argos
assert sorted(changes) == ["argos_pc.py", "evasion.txt", os.path.join("polices", "neuve.woff2")], changes
assert open(os.path.join(m.HERE, "argos_pc.py"), encoding="utf-8").read() == "nouveau"
assert not os.path.exists(os.path.join(os.path.dirname(m.HERE), "evasion.txt"))
assert etapes and etapes[0] == "Téléchargement…"

# 4. une copie Git n'est jamais écrasée
os.mkdir(os.path.join(m.HERE, ".git"))
info = m.verifier()
assert info["git"]
try:
    m.installer(info, etapes.append)
    raise AssertionError("une copie Git a été modifiée")
except RuntimeError:
    pass

print("test_maj : OK")
