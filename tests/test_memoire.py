"""Vérifie la mémoire de conversation compactée (30/11), hors ligne : le modèle est simulé.
Lancer depuis la racine : .venv\\Scripts\\python.exe tests\\test_memoire.py"""
import os, sys, tempfile, threading, time
os.environ["ARGOS_DATA"] = tempfile.mkdtemp(prefix="argos-test-")   # jamais les vraies données
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import argos_local as al

e = al.LocalEngine.__new__(al.LocalEngine)
e.turns, e.summary, e._hist_lock, e._compacting = [], "", threading.Lock(), False
e.log = lambda s: None
asked = []
e._simple_chat = lambda msgs, **k: (asked.append(msgs[-1]["content"]), "Léa a ouvert WhatsApp avec Marie.")[1]


def turn(i, big=False):
    return [{"role": "user", "content": f"demande {i}"},
            {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "ouvrir", "arguments": {"cible": f"app{i}"}}}]},
            {"role": "tool", "content": "x" * (300 if big else 50)},
            {"role": "assistant", "content": f"réponse {i}"}]


# 1. sous le budget : rien n'est compacté
for i in range(3):
    e._add_turn(turn(i))
assert len(e.turns) == 3 and not e.summary

# 2. au-delà du budget : les vieux échanges sont résumés, les KEEP_RECENT derniers restent intacts
al.HISTORY_BUDGET = 300
def settle():
    for _ in range(100):
        if not e._compacting:
            return
        time.sleep(0.02)


for i in range(3, 8):               # le résumé tourne en tâche de fond : on l'attend à chaque échange
    e._add_turn(turn(i, big=True))
    settle()
assert e.summary == "Léa a ouvert WhatsApp avec Marie.", e.summary
assert [t[0]["content"] for t in e.turns][-al.KEEP_RECENT:] == [f"demande {i}" for i in range(8 - al.KEEP_RECENT, 8)]
assert len(e.turns) <= al.KEEP_RECENT + 1, len(e.turns)
assert ": demande 0" in asked[0] and "ouvrir" in asked[0], asked[0][:200]

# 3. le résumé est donné au modèle comme du passé, avant les échanges récents
h = e._history()
assert h[0]["role"] == "user" and "Rappel" in h[0]["content"] and h[1]["role"] == "assistant"
assert h[2:] == [m for t in e.turns for m in t]

# 4. repli si le modèle ne répond pas : texte brut tronqué, pas de plantage
def down(msgs, **k):
    raise OSError("Ollama absent")
e._simple_chat = down
e.summary, e.turns = "", [turn(i, big=True) for i in range(8)]
e._compact(e.turns[:4])
assert "demande 0" in e.summary and len(e.turns) == 4
print("OK : mémoire compactée vérifiée.")
