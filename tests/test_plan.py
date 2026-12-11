"""Vérifie les nouveautés du planning : Croquette, navigation, Word, ouverture discrète, WhatsApp (lecture seule)."""
import os, re, sys, time, traceback
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import argos_tools as at

def log(s): print(s, flush=True)
def check(nom, fn, limite=700):
    t0 = time.time()
    try:
        r = fn()
        log(f"[OK] {nom} ({time.time()-t0:.1f}s) : {str(r)[:limite]}")
        return r
    except Exception:
        log(f"[ERREUR] {nom} : " + traceback.format_exc()[-600:])

tb = at.ToolBox(lambda t: None, lambda s: None)
time.sleep(8)
check("état des branchements", tb.status_text)
check("croquette_etat", tb.t_croquette_etat)
r = check("croquette_commentaires youtube", lambda: tb.t_croquette_commentaires("youtube", 3), 300)
check("croquette_commentaires tiktok", lambda: tb.t_croquette_commentaires("tiktok", 3), 300)
check("appli_voir Croquette", lambda: tb.t_appli_voir("Croquette Clipper"), 900)
check("appli_naviguer YouTube", lambda: tb.t_appli_naviguer("Croquette Clipper", "YouTube"), 500)
time.sleep(1)
check("appli_naviguer retour Général", lambda: tb.t_appli_naviguer("Croquette Clipper", "Général"), 200)
check("garde-fou naviguer Publier", lambda: tb.t_appli_naviguer("Croquette Clipper", "Publier"))
tb.pending = None
import tempfile
at.CREATIONS = tempfile.mkdtemp()          # jamais dans le vrai dossier « Création d'Argos »
r = check("document_word", lambda: tb.t_document_word("Test Argos planning", "Première ligne.\nDeuxième ligne.", ouvrir=False))
try:
    p = os.path.join(at.CREATIONS, "Test Argos planning.docx")
    import docx
    log(f"[OK] relecture Word : {[x.text for x in docx.Document(p).paragraphs]}")
    os.remove(p)
except Exception as e:
    log(f"[ERREUR] relecture Word : {e}")
check("ouverture discrète calculatrice", lambda: tb.t_ouvrir("calculatrice", discret=True))
time.sleep(1.5)
check("fermer calculatrice", lambda: tb.t_fermer("calculatrice"))
check("ouverture discrète WhatsApp", lambda: tb.t_ouvrir("whatsapp", discret=True))
time.sleep(6)
try:
    import argos_desktop as d
    w = d.find_window("WhatsApp")
    log(f"[info] fenêtre WhatsApp : {bool(w)}")
    snap = d.call("snapshot", "--app", "WhatsApp", "-i", "--compact", "--max-depth", "30", timeout=40)
    txt = str(snap)
    for mot in ("Rechercher", "Search", "Nouvelle discussion", "Écrire un message", "Taper un message",
                "Type a message", "Envoyer", "Send", "Discussions", "Chats"):
        log(f"   repère « {mot} » : {'oui' if mot in txt else 'non'}")
    roles = re.findall(r"'role': '(\w+)'", txt) or re.findall(r'"role": "(\w+)"', txt)
    from collections import Counter
    log(f"   rôles : {dict(Counter(roles).most_common(10))}")
except Exception:
    log("[ERREUR] WhatsApp : " + traceback.format_exc()[-500:])
log("FIN")
