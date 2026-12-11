"""Reproduit une requête d'Argos (prompt système + outils, comme _chat) et mesure la lecture du prompt."""
import json, os, subprocess, sys, time, types, urllib.request
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.chdir(HERE)
URL = "http://127.0.0.1:11434"


def gpu():
    return subprocess.run(["nvidia-smi", "--query-gpu=memory.used,utilization.gpu", "--format=csv,noheader"],
                          capture_output=True, text=True).stdout.strip()


def appel(nom, payload):
    t0 = time.time()
    req = urllib.request.Request(URL + "/api/chat", data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=400) as r:
        last = None
        for line in r:
            if line.strip():
                last = json.loads(line)
    n, d = last.get("prompt_eval_count", 0), last.get("prompt_eval_duration", 0) / 1e9
    print(f"{nom:30} lecture {n:5} jetons en {d:5.1f} s ({n / d if d else 0:6.0f}/s), total {time.time() - t0:5.1f} s, GPU {gpu()}", flush=True)


try:
    from argos_local import NUM_CTX
    from argos_tools import ToolBox
    try:
        tools = ToolBox.schemas(types.SimpleNamespace())
    except Exception as e:
        print("schemas sans ToolBox impossible :", e); tools = None
    print("outils :", len(tools or []), "| num_ctx", NUM_CTX, "| GPU au repos", gpu())
    texte = open("argos_system_prompt.txt", encoding="utf-8").read()
    for i in range(3):
        msgs = [{"role": "system", "content": f"{time.time()}\n" + texte},
                {"role": "user", "content": "[il est 00:55] Quelle heure est-il ?"}]
        p = {"model": "gemma4:e4b", "messages": msgs, "stream": True, "keep_alive": "30m",
             "options": {"temperature": 0.4, "num_predict": 60, "num_ctx": NUM_CTX}}
        if tools:
            p["tools"] = tools
        appel(f"essai {i + 1} avec outils, à froid", p)
        appel(f"essai {i + 1} avec outils, en cache", p)
except Exception:
    import traceback; traceback.print_exc()
print("FIN")
