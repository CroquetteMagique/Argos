"""Copie dans tests/voir_donnees.txt la fin du journal et l'état des données d'Argos (%APPDATA%\\Argos),
sans jamais recopier .env, jeton.txt, credentials.json ni token_google.json."""
import json, os, sys
D = os.path.join(os.environ["APPDATA"], "Argos")
n = int(sys.argv[1]) if len(sys.argv) > 1 else 40
print("Dossier :", D)
for f in sorted(os.listdir(D)):
    p = os.path.join(D, f)
    print(f"  {f:22} {os.path.getsize(p) if os.path.isfile(p) else '<dossier>'}")
try:
    p = json.load(open(os.path.join(D, "profil.json"), encoding="utf-8"))
    print("profil :", json.dumps({k: v for k, v in p.items() if k != "autorisations"}, ensure_ascii=False))
    print("autorisations :", json.dumps(p.get("autorisations"), ensure_ascii=False))
except Exception as e:
    print("profil illisible :", e)
print("--- argos.log ---")
try:
    print("".join(open(os.path.join(D, "argos.log"), encoding="utf-8", errors="replace").readlines()[-n:]))
except Exception as e:
    print(e)
