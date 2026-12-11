"""Rejoue tests/derniere_requete.json (la vraie requête d'Argos) et mesure, puis variantes pour isoler la cause."""
import copy, json, os, time, urllib.request
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(HERE)
URL = "http://127.0.0.1:11434"
base = json.load(open("tests/derniere_requete.json", encoding="utf-8"))
msgs = base["messages"]
print("messages :", len(msgs), "| rôles :", [m["role"] for m in msgs][:40])
print("caractères :", sum(len(str(m.get("content", ""))) for m in msgs), "| outils :", len(base.get("tools", [])),
      "| options :", base.get("options"), "| think :", base.get("think"))
print("images :", sum(1 for m in msgs if m.get("images")), "| tool_calls :", sum(1 for m in msgs if m.get("tool_calls")))


def run(label, p, timeout=240):
    p = copy.deepcopy(p); p["stream"] = True
    p["messages"][0]["content"] = f"{time.time()}\n" + p["messages"][0]["content"]   # pas de cache
    t0 = time.time(); first = None; last = None
    try:
        with urllib.request.urlopen(urllib.request.Request(URL + "/api/chat", data=json.dumps(p).encode(),
                                    headers={"Content-Type": "application/json"}), timeout=timeout) as r:
            for line in r:
                if line.strip():
                    first = first or time.time() - t0
                    last = json.loads(line)
        n, d = last.get("prompt_eval_count", 0), last.get("prompt_eval_duration", 0) / 1e9
        print(f"{label:34} 1er octet {first:5.1f} s, lecture {n} jetons en {d:5.1f} s ({n / d if d else 0:.0f}/s), total {time.time() - t0:5.1f} s", flush=True)
    except Exception as e:
        print(f"{label:34} ÉCHEC après {time.time() - t0:.0f} s : {e}", flush=True)


run("requête d'Argos telle quelle", base)
sans_hist = copy.deepcopy(base); sans_hist["messages"] = [msgs[0], msgs[-1]]
run("sans l'historique", sans_hist)
sans_outils = copy.deepcopy(base); sans_outils.pop("tools", None)
run("sans les outils", sans_outils)
print("FIN")
