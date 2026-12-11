"""Vérifie hors ligne les améliorations du 24/11 (WhatsApp « Léo », document Word « L'Éveil de l'Algorithme ») :
agent-desktop et Word sont simulés."""
import os, sys, tempfile, types
os.environ["ARGOS_DATA"] = tempfile.mkdtemp(prefix="argos-test-")   # jamais les vraies données
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for mod in ("sounddevice",):
    sys.modules.setdefault(mod, types.ModuleType(mod))
import argos_desktop as d
import argos_tools as at
from argos_local import after_yes, spoken_result, LocalEngine

d.time.sleep = lambda s: None
SEARCH = "Rechercher ou démarrer une discussion"
ROW = "Léo jeudi on se voit demain ? Les nouveaux messages disparaîtront de cette discussion 7 jours après avoir été envoyés"
state = {"search": "", "open": None, "box": "\n", "sent": None}


def rows(snap):
    out = [{"ref_id": f"@{snap}:s", "role": "textfield", "name": SEARCH, "value": state["search"]}]
    if state["search"]:
        out.append({"ref_id": f"@{snap}:r", "role": "row", "name": ROW,
                    "bounds": {"x": 97, "y": 300, "width": 554, "height": 115}})
    if state["open"]:
        out.append({"ref_id": f"@{snap}:b", "role": "textfield", "name": f"Écrivez un message à {state['open']}",
                    "value": state["box"], "bounds": {"x": 821, "y": 1455, "width": 1646, "height": 34}})
        out.append({"ref_id": f"@{snap}:e", "role": "button", "name": "Envoyer",
                    "bounds": {"x": 2480, "y": 1455, "width": 40, "height": 34}})
    return out


def tree(snap):
    return {"role": "window", "name": "WhatsApp", "bounds": {"x": -11, "y": -11, "width": 2582, "height": 1550},
            "children": rows(snap) + rows(snap)}       # WhatsApp publie tout en double


AMB = {"ok": False, "error": {"code": "AMBIGUOUS_TARGET", "details": {"kind": "identity_not_unique"},
                              "disposition": {"delivery": "not_delivered"}}}
OK = {"ok": True, "data": {"disposition": {"delivery": "delivered_unverified"}}}
WIN = {"id": "w1", "app_name": "WhatsApp.Root.exe", "title": "WhatsApp", "minimized": False}
clip, focus = ["presse-papiers de l'utilisateur"], [None]


def fake(*args, timeout=25):
    cmd = args[0]
    if cmd == "list-windows":
        return {"ok": True, "data": [WIN]}
    if cmd == "snapshot":
        return {"ok": True, "data": {"tree": tree("s")}}
    if cmd in ("click", "select", "set-value", "get"):
        return AMB
    if cmd == "focus-window":
        return OK
    if cmd == "mouse-click":
        xy = args[args.index("--xy") + 1]
        focus[0] = {"374,357": "row", "1644,1472": "box", "2500,1472": "send"}.get(xy, "search")
        if focus[0] == "row":
            state["open"] = "Léo"
        if focus[0] == "send" and state["box"].strip():
            state["sent"], state["box"] = state["box"], "\n"
        return OK
    if cmd == "press":
        if focus[0] == "box":
            state["box"] = clip[0]
        else:
            state["search"] = clip[0]
        return OK
    if cmd == "clipboard-get":
        return {"ok": True, "data": {"text": clip[0]}}
    if cmd == "clipboard-set":
        clip[0] = args[1]
        return OK
    if cmd == "find":
        m = [x for x in rows("f") if x["role"] == "textfield"]
        if "--name" in args:
            m = [x for x in m if d._norm(args[args.index("--name") + 1]) in d._norm(x["name"])]
        return {"ok": True, "data": {"matches": m}}
    raise AssertionError(args)


d.call = fake
# le champ de recherche n'a pas de position dans le faux arbre : on lui en donne une
_rows = rows
def rows(snap):                                      # noqa: F811
    out = _rows(snap)
    out[0]["bounds"] = {"x": 97, "y": 150, "width": 554, "height": 40}
    return out

# 1. WhatsApp : discussion trouvée par la recherche, message collé dans le bon champ, rien d'envoyé
tb = at.ToolBox(lambda t: None, lambda s: None)
tb._desktop = lambda: d
res = tb.t_whatsapp_envoyer("léo", "coucou")
assert "écrit dans la discussion avec Léo" in res and "confirmation" in res, res
assert state["search"] == "léo" and state["box"] == "coucou" and state["sent"] is None, state
assert clip[0] == "presse-papiers de l'utilisateur", clip
assert tb.pending and "Léo" in tb.pending[0]
out = tb.confirm()
assert out == "Message envoyé à Léo sur WhatsApp." and state["sent"] == "coucou", (out, state)
assert spoken_result(out) == out

# 2. contact introuvable : échec honnête, rien d'écrit
state.update(search="", open=None, box="\n", sent=None)
_rows2 = rows
def rows(snap):                                      # noqa: F811
    return [x for x in _rows2(snap) if x["role"] != "row"]
assert tb.t_whatsapp_envoyer("Zorglub", "coucou").startswith("ÉCHEC"), "aurait dû échouer"
assert state["box"] == "\n"
rows = _rows2

# 3. confirmation inutile supprimée sur une ligne de discussion, gardée sur « Envoyer »
assert not at._risky(ROW) and at._risky("Envoyer") and at._risky("Supprimer le message")

# 4. « oui clique dessus puis envoie lui coucou » : la suite n'est plus perdue
assert after_yes("oui clique desssus puis envoie lui coucou") == "envoie lui coucou"
assert after_yes("oui") == "" and after_yes("oui et merci") == ""
assert after_yes("vas-y, et ensuite ouvre Word") == "ensuite ouvre Word" or after_yes("vas-y, et ensuite ouvre Word")

# 5. Word : création, ajout normal, ajout quand Word verrouille le fichier
folder = tempfile.mkdtemp()
at.shell_folder = lambda k: folder
at.CREATIONS = folder                      # jamais dans le vrai dossier « Création d'Argos »
at.os.startfile = lambda p: None
tb.redact = lambda consigne, before: "Premier paragraphe de la suite.\n\nDeuxième paragraphe." if before else "Début."
r = tb.t_document_word("L'Éveil de l'Algorithme", texte="Il était une fois une IA.")
assert "créé" in r, r
r = tb.t_document_word("L'Éveil de l'Algorithme", consigne="la suite, deux pages", ajouter=True)
assert "complété" in r and "2 paragraphe" in r, r
import docx
real = docx.Document
def locked(path=None):
    if path:
        raise ValueError("Package not found")
    return real()
docx.Document = locked
tb._word_append_open = lambda path, paras: True
r = tb.t_document_word("L'Éveil de l'Algorithme", texte="Encore une ligne.", ajouter=True)
assert "directement dans Word" in r, r
tb._word_append_open = lambda path, paras: False
r = tb.t_document_word("L'Éveil de l'Algorithme", texte="Encore une ligne.", ajouter=True)
assert "(suite)" in r and "verrouillé" in r, r
docx.Document = real
assert len([f for f in os.listdir(folder) if f.endswith(".docx")]) == 2

# 6. même action deux fois dans un tour : la seconde n'est pas refaite ; un 2e document_word complète le 1er
class FakeTools:
    def __init__(self):
        self.calls = []
    def run(self, name, args):
        self.calls.append((name, dict(args)))
        return "Document « X.docx » créé dans Documents."
eng = types.SimpleNamespace(tools=FakeTools(), _done_calls={}, ui=types.SimpleNamespace(set_state=lambda s: None,
                            message=lambda *a: None), log=lambda s: None)
msgs = []
call = {"function": {"name": "document_word", "arguments": {"titre": "X", "texte": "abc"}}}
LocalEngine._run_calls(eng, msgs, [call])
LocalEngine._run_calls(eng, msgs, [call])
assert len(eng.tools.calls) == 1 and "Déjà fait" in msgs[-1]["content"], (eng.tools.calls, msgs[-1])
call2 = {"function": {"name": "document_word", "arguments": {"titre": "X", "texte": "abc et la suite"}}}
LocalEngine._run_calls(eng, msgs, [call2])
assert eng.tools.calls[-1][1].get("ajouter") is True and eng.tools.calls[-1][1].get("ouvrir") is False, eng.tools.calls
print("OK : toutes les vérifications passent.")
