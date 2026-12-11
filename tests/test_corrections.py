"""Vérifie hors ligne les corrections des 23/11 (échecs WhatsApp « Les copains ») : agent-desktop est simulé.
WhatsApp publie chaque élément en double : agent-desktop refuse tout (AMBIGUOUS_TARGET), Argos passe à la souris."""
import os, sys, tempfile
os.environ["ARGOS_DATA"] = tempfile.mkdtemp(prefix="argos-test-")   # jamais les vraies données
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import argos_desktop as d
from argos_local import SUCCESS, CLAIMS, _plain, parse_raw_call

d.time.sleep = lambda s: None
ROW = "Les copains 😝 14:40 Sam :  Nonnnnnn"
BOX = "Écrivez un message dans le groupe Les copains 😝"
WIN = {"id": "w1", "app_name": "WhatsApp.Root.exe", "title": "WhatsApp", "minimized": False}


def copy(snap):
    """Une copie de l'arbre web, comme WhatsApp en publie deux."""
    return [{"ref_id": f"@{snap}:r", "role": "row", "name": ROW, "bounds": {"x": 97, "y": 755, "width": 554, "height": 115},
             "children": [{"ref_id": f"@{snap}:c", "role": "cell", "name": ROW},
                          {"ref_id": f"@{snap}:c2", "role": "cell", "name": "Les copains 😝 14:40"}]},
            {"ref_id": f"@{snap}:s", "role": "textfield", "name": "Rechercher ou démarrer une discussion"},
            {"ref_id": f"@{snap}:b", "role": "textfield", "name": BOX, "value": "\n",
             "bounds": {"x": 821, "y": 1455, "width": 1646, "height": 34}}]


def tree(snap):
    return {"role": "window", "name": "WhatsApp", "bounds": {"x": -11, "y": -11, "width": 2582, "height": 1550},
            "children": copy(snap) + copy(snap)}


AMB = {"ok": False, "error": {"code": "AMBIGUOUS_TARGET", "details": {"kind": "identity_not_unique"},
                              "disposition": {"delivery": "not_delivered"}}}
OK = {"ok": True, "data": {"disposition": {"delivery": "delivered_unverified"}}}
calls, clip = [], ["texte de l'utilisateur"]


def fake(*args, timeout=25):
    calls.append(args)
    cmd = args[0]
    if cmd == "list-windows":
        return {"ok": True, "data": [WIN]}
    if cmd == "snapshot":
        return {"ok": True, "data": {"tree": tree("s")}}
    if cmd in ("click", "select", "set-value", "get"):
        return AMB
    if cmd in ("focus-window", "mouse-click", "press"):
        return OK
    if cmd == "clipboard-get":
        return {"ok": True, "data": {"text": clip[0]}}
    if cmd == "clipboard-set":
        clip[0] = args[1]
        return OK
    if cmd == "find":
        m = [{"ref_id": "@f:s", "role": "textfield", "name": "Rechercher ou démarrer une discussion"},
             {"ref_id": "@f:b", "role": "textfield", "name": BOX, "value": "\n"}]
        if "--name" in args:
            m = [x for x in m if d._norm(args[args.index("--name") + 1]) in d._norm(x["name"])]
        return {"ok": True, "data": {"matches": m}}
    raise AssertionError(args)


d.call = fake

# 1. clic refusé (jumeaux) : clic souris au centre de la ligne
res = d.click("whatsapp", "Les copains 😝")
assert res.startswith("Clic sur ligne") and "souris" in res, res
assert ("mouse-click", "--headed", "--xy", "374,812") in calls, calls[-3:]

# 2. jumeaux à des endroits différents : refus, pas de clic au hasard
calls.clear()
real_tree = tree
tree = lambda s: dict(real_tree(s), children=copy(s) + [dict(copy(s)[0], bounds={"x": 97, "y": 900, "width": 554, "height": 115})])
assert d.click("whatsapp", "Les copains 😝").startswith("ÉCHEC"), "aurait dû refuser"
assert not any(c[0] == "mouse-click" for c in calls)
tree = real_tree

# 3. écriture sans nom de champ : le champ de message (pas la recherche), par collage, presse-papiers rendu
calls.clear()
res = d.write("whatsapp", "😢")
assert "Texte collé" in res and BOX in res, res
assert ("mouse-click", "--headed", "--xy", "1644,1472") in calls
assert ("clipboard-set", "😢") in calls and clip[0] == "texte de l'utilisateur", clip
# nom inventé : même résultat
assert BOX in d.write("whatsapp", "😢", champ="champ de message")

# 4. appli_voir : une seule ligne par discussion
seen = d.look("whatsapp")
assert seen.count("copains 😝 14:40") == 1, seen

# 5. appels d'outil écrits en texte par gemma4 (vus le 23/11)
names = {"regarder_ecran", "appli_ecrire", "appli_cliquer"}
c = parse_raw_call('appli_ecrire{appli:<|"|>WhatsApp<|"|>,champ: <|"|>champ de message<|"|>,texte:<|"|>😔<|"|>}', names)
assert c == {"function": {"name": "appli_ecrire", "arguments": {"appli": "WhatsApp", "champ": "champ de message", "texte": "😔"}}}, c
c = parse_raw_call('regarder_ecran{question:<|"|>Quel est le dernier message, dans « Les copains » ?<|"|>}', names)
assert c["function"]["arguments"]["question"].endswith("copains » ?"), c
assert parse_raw_call("Je t'entends parfaitement.", names) is None
assert parse_raw_call('inconnu{a:<|"|>b<|"|>}', names) is None

# 6. fausses annonces du 23/11 détectées, questions honnêtes laissées tranquilles
for lie in ("L'envoi de l'emoji triste a été effectué.", "Le message a été envoyé.",
            "J'ai trouvé le champ de message. J'y inscris l'emoji triste."):
    assert CLAIMS.search(_plain(lie)) or SUCCESS.search(_plain(lie)), lie
assert SUCCESS.search(_plain("Je suis entré dans la discussion « Les copains », mais je rencontre des difficultés."))
for ok in ("Veux-tu que j'envoie l'emoji triste ?", "Le message n'a pas été envoyé."):
    assert not CLAIMS.search(_plain(ok)) and not SUCCESS.search(_plain(ok)), ok

# 7. mémoire au format natif : un tour sans phrase mais avec une action est gardé, sans note recopiable
from types import SimpleNamespace
from argos_local import LocalEngine, CODE_SPEECH, spoken_result
call_msg = {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "appli_ecrire", "arguments": {}}}]}
turn = [{"role": "system", "content": "prompt"}, {"role": "user", "content": "mets un emoji"}, call_msg,
        {"role": "tool", "content": "Texte collé dans le champ " + "x" * 500, "tool_name": "appli_ecrire"},
        {"role": "system", "content": "relance"}]
eng = SimpleNamespace(turns=[], _turn=(turn, 1))
eng._add_turn = eng.turns.append            # compactage testé à part (tests/test_memoire.py)
LocalEngine._remember(eng, "mets un emoji", "")
t = eng.turns[0]
assert [m["role"] for m in t] == ["user", "assistant", "tool"] and len(t[2]["content"]) == 300, t
assert eng._turn is None and not any("Actions faites" in (m.get("content") or "") for m in t)
LocalEngine._remember(eng, "merci", "")                       # ni réponse ni action : rien
assert len(eng.turns) == 1
LocalEngine._remember(eng, "oui confirme", "C'est fait.")    # confirmation vocale, sans tour en cours
assert eng.turns[1] == [{"role": "user", "content": "oui confirme"}, {"role": "assistant", "content": "C'est fait."}]

# 8. jamais de code à voix haute (23/11), et forme « python » des appels écrits en texte
for code in ('appli_cliquer(appli="Croquette Clipper", element="Répondre au commentaire Pseudo42")',
             "(Actions faites pendant ce tour, ne pas lire à voix haute : fermer : WhatsApp fermé.)",
             'regarder_ecran{question:<|"|>Quoi ?<|"|>}'):
    assert CODE_SPEECH.search(code), code
for ok in ("Tu as seize moments à trier.", "Un commentaire de @pseudo_123 dit gg.", "C'est fait."):
    assert not CODE_SPEECH.search(ok), ok
c = parse_raw_call('appli_cliquer(appli="Croquette Clipper", element="Répondre")', {"appli_cliquer"})
assert c["function"]["arguments"] == {"appli": "Croquette Clipper", "element": "Répondre"}, c
assert spoken_result("Clic sur bouton « Envoyer » (avec la souris : l'appli ne permet pas mieux) : envoyé.") == "C'est fait."
assert spoken_result("ÉCHEC : aucune fenêtre ouverte ne correspond à « WhatsApp ». Fenêtres : Code.") == \
       "Ça n'a pas marché : aucune fenêtre ouverte ne correspond à « WhatsApp »."
print("OK : toutes les vérifications passent.")
