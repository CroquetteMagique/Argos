"""
Les mains d'Argos dans les applications Windows, via agent-desktop (Vercel Labs, Apache-2.0).

agent-desktop lit l'arbre d'accessibilité des fenêtres (UI Automation) et agit dessus sans
prendre la souris ni le clavier : l'utilisateur peut continuer à travailler pendant ce temps.
Limites : une fenêtre réduite doit d'abord être restaurée, une appli lancée en administrateur
est inaccessible, et une appli qui ne publie pas son arbre (beaucoup de jeux) reste invisible.
"""
import difflib
import json
import os
import re
import subprocess
import time
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
EXE = os.path.join(HERE, "agent-desktop", "agent-desktop.exe")
NO_WINDOW = 0x08000000

ALIASES = {"edge": "msedge", "microsoft edge": "msedge", "chrome": "chrome", "google chrome": "chrome",
           "explorateur": "explorer", "explorateur de fichiers": "explorer", "fichiers": "explorer",
           "terminal": "windowsterminal", "bloc-notes": "notepad", "bloc notes": "notepad",
           "parametres": "systemsettings", "reglages": "systemsettings", "word": "winword",
           "powerpoint": "powerpnt", "vs code": "code", "visual studio code": "code", "obs": "obs64",
           "gestionnaire des taches": "taskmgr", "calculatrice": "calculatorapp", "claude": "claude"}
ROLE_FR = {"button": "bouton", "menuitem": "menu", "textfield": "champ", "checkbox": "case", "radiobutton": "option",
           "link": "lien", "tab": "onglet", "listitem": "élément", "treeitem": "dossier", "combobox": "liste",
           "menubutton": "menu", "slider": "curseur", "switch": "interrupteur", "row": "ligne", "cell": "cellule"}
DELIVERY_FR = {"delivered_verified": "fait et vérifié", "delivered_unverified": "envoyé, sans vérification possible",
               "not_delivered": "rien n'a été envoyé"}
# Tout résultat raté commence par ce mot : le petit modèle le lit sans ambiguïté, et argos_local s'en sert
# pour l'empêcher d'annoncer une réussite qui n'a pas eu lieu.
FAIL = "ÉCHEC : "


def _norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn").strip()


def available():
    return os.path.exists(EXE)


def call(*args, timeout=25):
    """Lance une commande agent-desktop et renvoie son enveloppe JSON.
    La sortie passe par un fichier temporaire (et non un tuyau) et le programme est tué au délai :
    un tuyau resté ouvert avait bloqué un test indéfiniment."""
    import tempfile
    with tempfile.TemporaryFile() as out:
        p = subprocess.Popen([EXE, *[str(a) for a in args]], stdin=subprocess.DEVNULL, stdout=out,
                             stderr=subprocess.STDOUT, creationflags=NO_WINDOW)
        try:
            p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, creationflags=NO_WINDOW)
            return {"ok": False, "error": {"code": "TIMEOUT", "message": "agent-desktop n'a pas répondu à temps"}}
        out.seek(0)
        text = out.read().decode("utf-8", "replace").strip()
    for line in reversed(text.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)
            except ValueError:
                break
    return {"ok": False, "error": {"code": "INTERNAL", "message": text[:300]}}


def _err(env):
    e = env.get("error") or {}
    return f"{e.get('code', 'ERREUR')} : {e.get('message', 'échec')}"[:300]


# Fenêtres jamais pilotées, quel que soit le nom demandé : une commande tapée là a un effet sans limite.
# Vérifié sur la fenêtre trouvée, pas sur le mot dit : « pwsh » ou un titre « Administrateur : C:\… »
# passaient le filtre par nom d'argos_tools.
BLOCKED_PROCS = {"cmd", "powershell", "powershell_ise", "pwsh", "windowsterminal", "wt", "openconsole", "conhost",
                 "wsl", "bash", "mintty", "regedit", "mmc", "bitwarden", "1password", "keepass", "keepassxc",
                 "dashlane", "lastpass", "protonpass", "nordpass"}
BLOCKED_TITLES = {"executer", "run"}                # boîte Exécuter (Win+R)


def _blocked(proc, title):
    return proc in BLOCKED_PROCS or _norm(title) in BLOCKED_TITLES


def find_window(appli):
    """Trouve la fenêtre visée : par nom de programme (discord, opera...) ou par titre de fenêtre."""
    env = call("list-windows")
    if not env.get("ok"):
        return None, FAIL + "impossible de lister les fenêtres : " + _err(env)
    def proc(w):
        return _norm(w.get("app_name", "")).removesuffix(".exe")
    wins = [w for w in env.get("data") or [] if w.get("accessible", True) and not _blocked(proc(w), w.get("title"))]
    key = _norm(appli)
    key = ALIASES.get(key, key)
    cands = [w for w in wins if proc(w) == key] or \
            [w for w in wins if key and (key in proc(w) or key in _norm(w.get("title", "")))]
    if not cands:
        names = sorted({proc(w) for w in wins} | {_norm(w.get("title", ""))[:40] for w in wins})
        close = difflib.get_close_matches(key, names, n=3, cutoff=0.5)
        hint = f" Noms proches : {', '.join(close)}." if close else ""
        listed = ", ".join(sorted({w.get('app_name', '').removesuffix('.exe') for w in wins}))
        return None, FAIL + f"aucune fenêtre ouverte ne correspond à « {appli} ». Fenêtres ouvertes : {listed}.{hint}"
    cands.sort(key=lambda w: (w.get("minimized", False), not w.get("is_focused", False)))
    return cands[0], None


def _scope(w):
    return ["--app", w["app_name"], "--window-id", w["id"]]


def _ensure_visible(w):
    """Une fenêtre réduite ne peut pas être pilotée : on la restaure (sans lui donner le clavier)."""
    if not w.get("minimized"):
        return ""
    env = call("restore", "--app", w["app_name"], "--window-id", w["id"])
    return "Fenêtre restaurée (elle était réduite). " if env.get("ok") else ""


def _snapshot(w, timeout_ms=8000):
    """Lit la fenêtre. Une appli web (WebView2, Electron) cachée derrière d'autres fenêtres ne construit
    pas son arbre : dans ce cas seulement, on la passe au premier plan puis on relit (conseil agent-desktop)."""
    env = call("snapshot", *_scope(w), "-i", "--compact", "--max-depth", "30", "--timeout-ms", str(timeout_ms),
               timeout=timeout_ms // 1000 + 15)
    if not env.get("ok"):
        return env, ""
    nodes = []
    _flatten(env["data"].get("tree"), nodes)
    useful = [n for n in nodes if n.get("name") and n.get("name") not in WINDOW_CHROME]
    if len(useful) > 3 or "WebView" not in json.dumps(env["data"].get("tree"), ensure_ascii=False):
        return env, ""
    call("focus-window", "--app", w["app_name"], "--window-id", w["id"])
    time.sleep(4)
    env2 = call("snapshot", *_scope(w), "-i", "--compact", "--max-depth", "30", "--timeout-ms", "15000", timeout=30)
    return (env2 if env2.get("ok") else env), "Je l'ai mise au premier plan pour pouvoir la lire. "


WINDOW_CHROME = {"Minimize", "Maximize", "Restore", "Close", "Réduire", "Agrandir", "Restaurer", "Fermer", "Système"}


def _flatten(node, out, depth=0):
    if not isinstance(node, dict) or len(out) > 400:
        return
    if node.get("ref_id"):
        out.append(node)
    for c in node.get("children") or []:
        _flatten(c, out, depth + 1)


TEXT_ROLES = {"textfield", "document", "edit", "combobox"}


def _label(n):
    role = ROLE_FR.get(n.get("role", ""), n.get("role", ""))
    if n.get("role") in TEXT_ROLES:
        # jamais le contenu d'un champ (il peut contenir un mot de passe ou une clé) : seulement sa taille
        size = len(n.get("value") or "")
        return f"{role} « {n.get('name') or 'sans nom'} »" + (f" (contient {size} caractères)" if size else " (vide)")
    name = n.get("name") or n.get("value") or ""
    states = [s for s in n.get("states") or [] if s in ("checked", "selected", "disabled", "expanded")]
    st = {"checked": "coché", "selected": "sélectionné", "disabled": "grisé", "expanded": "ouvert"}
    extra = f" ({', '.join(st[s] for s in states)})" if states else ""
    return f"{role} « {name} »{extra}" if name else ""


def look(appli):
    w, err = find_window(appli)
    if err:
        return err
    note = _ensure_visible(w)
    env, extra = _snapshot(w)
    note += extra
    if not env.get("ok"):
        return FAIL + note + "lecture impossible : " + _err(env)
    nodes = []
    _flatten(env["data"].get("tree"), nodes)
    seen, labels, rows = set(), [], []
    for n in nodes:
        name = _norm(n.get("name") or "")
        if n.get("role") == "row":
            rows.append(name)
        elif n.get("role") == "cell" and name and any(name in r for r in rows[-3:]):
            continue                    # cellule qui répète sa ligne (WhatsApp) : triplait la liste pour rien
        lab = _label(n)
        if lab and lab not in seen:
            seen.add(lab)
            labels.append(lab)
    title = w.get("title", "")
    if not labels:
        return FAIL + note + f"la fenêtre « {title} » ne publie aucun élément utilisable (appli fermée à l'accessibilité)."
    more = f" (et {len(labels) - 70} autres)" if len(labels) > 70 else ""
    return note + f"Fenêtre « {title} », éléments utilisables : " + " | ".join(labels[:70]) + more + "."


def _walk(node, parents, out):
    """Parcourt l'arbre en gardant, pour chaque élément utilisable, la liste de ses ancêtres utilisables."""
    if not isinstance(node, dict) or len(out) > 600:
        return
    if node.get("ref_id"):
        out.append((node, list(parents)))
        parents = parents + [node]
    for c in node.get("children") or []:
        _walk(c, parents, out)


def _score(item, w):
    n = item[0]
    # 30/11 : « Marie » visait la barre de recherche qui contenait « Marie » : on ne clique pas un champ
    # pour son contenu
    name = _norm(n.get("name") or ("" if n.get("role") in TEXT_ROLES else n.get("value")) or "")
    if not name:
        return 0
    return 2.0 if name == w else max(difflib.SequenceMatcher(None, w, name).ratio(), 1.5 if w and w in name else 0)


def _ranked(nodes, wanted):
    """Candidats plausibles (score >= 0.6), du meilleur au moins bon."""
    w = _norm(wanted)
    scored = sorted(((_score(i, w), i) for i in nodes), key=lambda x: x[0], reverse=True)
    return [i for s, i in scored if s >= 0.6]


def _ambiguous(res):
    return (res.get("error") or {}).get("code") == "AMBIGUOUS_TARGET"


def _result(res, what):
    if res.get("ok"):
        disp = ((res.get("data") or {}).get("disposition") or {}).get("delivery", "")
        return True, f"{what} : {DELIVERY_FR.get(disp, 'envoyé')}."
    e = res.get("error") or {}
    if e.get("code") == "TIMEOUT" and (e.get("disposition") or {}).get("delivery") != "not_delivered":
        # appli web lente à rendre la main : le clic est le plus souvent passé, la relecture qui suit le dira
        return True, f"{what} : envoyé, l'appli a tardé à confirmer (vérifie l'écran relu)."
    if e.get("code") == "AMBIGUOUS_TARGET":
        kind = (e.get("details") or {}).get("kind", "")
        return False, f"{what} : il y a plusieurs éléments identiques, je ne peux pas choisir sans risque ({kind})."
    checks = ((e.get("details") or {}).get("last_report") or {}).get("report", {}).get("checks") or \
             (e.get("details") or {}).get("checks") or []
    failed = [c.get("check") for c in checks if c.get("status") != "pass"]
    why = f" (contrôle en échec : {', '.join(failed)})" if failed else ""
    return False, f"{what} refusé : {e.get('code')}{why}."


def click(appli, element):
    w, err = find_window(appli)
    if err:
        return err
    note = _ensure_visible(w)
    env, extra = _snapshot(w)
    note += extra
    if not env.get("ok"):
        return FAIL + note + "lecture impossible : " + _err(env)
    items = []
    _walk(env["data"].get("tree"), [], items)
    cands = _ranked(items, element)
    if not cands:
        return FAIL + note + f"aucun élément nommé « {element} » dans « {w.get('title', '')} ». Utilise appli_voir pour lister ce qui existe."
    ok, msg, amb = _act(*cands[0], element)
    if amb:
        # Refus avant d'agir (rien n'est parti) : l'appli publie chaque élément en double (WhatsApp, vu le 23/11),
        # et agent-desktop ne vise jamais un jumeau. On clique alors avec la souris, au centre de l'élément.
        node, err = _twin_target(w, cands[0][0])
        if err:
            return FAIL + note + msg + " " + err
        ok, msg = _result(call("mouse-click", "--headed", "--xy", _center(node)),
                          f"Clic sur {_label(node) or element} (avec la souris : l'appli ne permet pas mieux)")
    return (note if ok else FAIL + note) + msg


def _not_delivered(res):
    return ((res.get("error") or {}).get("disposition") or {}).get("delivery") == "not_delivered"


def _center(node):
    b = node["bounds"]
    return f"{int(b['x'] + b['width'] / 2)},{int(b['y'] + b['height'] / 2)}"


def _twin_target(w, wanted):
    """Relit la fenêtre avec les positions et renvoie l'élément voulu, à condition que tous ses jumeaux
    (même rôle, même nom) soient au même endroit, donc le même élément publié deux fois, et qu'il soit visible."""
    call("focus-window", *_scope(w))                 # le clic physique vise l'écran : l'appli doit être devant
    key = (wanted.get("role"), wanted.get("name") or wanted.get("value"))
    for attempt in range(2):
        time.sleep(1.5)
        env = call("snapshot", *_scope(w), "-i", "--compact", "--include-bounds", "--max-depth", "30",
                   "--timeout-ms", "20000", timeout=40)
        if not env.get("ok"):
            return None, "Relecture impossible : " + _err(env)
        items = []
        _walk(env["data"].get("tree"), [], items)
        twins = [n for n, _ in items if (n.get("role"), n.get("name") or n.get("value")) == key and n.get("bounds")]
        if not twins:
            return None, "L'élément a disparu de la fenêtre."
        if len({_center(n) for n in twins}) == 1:
            break
        # écart possible si la fenêtre bougeait pendant la lecture (vu le 23/11) : on relit une fois
    else:
        return None, "Plusieurs éléments différents portent ce nom : précise lequel."
    b, win = twins[0]["bounds"], (env["data"]["tree"].get("bounds") or {})
    if b["width"] <= 0 or b["y"] < max(0, win.get("y", 0)) or b["y"] + b["height"] > win.get("y", 0) + win.get("height", 1e9):
        return None, "L'élément est hors de l'écran (il faut d'abord faire défiler)."
    return twins[0], None


def _act(node, parents, element):
    """Agit sur un élément. Renvoie (réussi, message, refus pour ambiguïté sans rien avoir envoyé)."""
    ref, role, name = node["ref_id"], node.get("role", ""), node.get("name") or node.get("value") or element
    label = _label(node) or name
    if role == "radiobutton":
        res, what = call("check", ref, "--timeout-ms", "15000"), f"Choix de {label}"
    elif role in ("checkbox", "switch"):
        res, what = call("toggle", ref, "--timeout-ms", "15000"), f"Bascule de {label}"
    else:
        res, what = call("click", ref, "--timeout-ms", "15000"), f"Clic sur {label}"
    ok, msg = _result(res, what)
    amb = _ambiguous(res)
    if amb:
        return False, msg, True                      # la liste parente serait refusée de la même façon
    if not ok and role in ("treeitem", "listitem", "tab", "row", "cell", "option") and parents:
        # pas de clic possible : on sélectionne l'élément dans sa liste parente
        res2 = call("select", parents[-1]["ref_id"], name, "--timeout-ms", "15000")
        ok2, msg2 = _result(res2, f"Sélection de {label}")
        if ok2:
            return True, msg2, False
        msg += " " + msg2
    return ok, msg, False


def _pick(matches, wanted):
    acts = [m for m in matches if m.get("ref_id")]
    if not acts:
        return None, []
    w = _norm(wanted)
    exact = [m for m in acts if _norm(m.get("name") or "") == w]
    pool = exact or acts
    pool.sort(key=lambda m: -difflib.SequenceMatcher(None, w, _norm(m.get("name") or "")).ratio())
    return pool[0], acts


def _guess_field(matches):
    """Champ de saisie probable quand le nom demandé n'existe pas : jamais une barre de recherche."""
    acts = [m for m in matches if m.get("ref_id") and not re.search(r"recherch|search|filtr", _norm(m.get("name") or ""))]
    typing = [m for m in acts if re.search(r"message|ecri|tape|saisi|redig", _norm(m.get("name") or ""))]
    return (typing or acts or [None])[0]


def write(appli, texte, champ="", force=False):
    w, err = find_window(appli)
    if err:
        return err
    note = _ensure_visible(w)
    args = ["find", *_scope(w), "--role", "textfield", "--limit", "8", "--timeout-ms", "8000"]
    if champ:
        args += ["--name", champ]
    env = call(*args)
    if not env.get("ok"):
        return FAIL + note + "recherche impossible : " + _err(env)
    best = _choose_field(env, champ, args)
    if not best:
        # appli web pas encore construite (cachée derrière d'autres fenêtres) : on la réveille et on recherche
        _, extra = _snapshot(w)
        if extra:
            note += extra
            best = _choose_field(call(*args), champ, args)
    if not best:
        return FAIL + note + f"aucun champ de texte{' nommé « ' + champ + ' »' if champ else ''} dans « {w.get('title', '')} »."
    label = best.get("name") or "sans nom"
    current = best.get("value") or ""
    if current.strip() and not force:
        # set-value remplace tout le contenu : sur un document ouvert, ce serait l'effacer
        return ("confirm", f"Le champ « {label} » contient déjà {len(current)} caractères : écrire dedans "
                           f"remplacerait tout son contenu.")
    res = call("set-value", best["ref_id"], texte, timeout=20)
    if _ambiguous(res):
        return note + _paste(w, best, texte, label)
    if not res.get("ok"):
        return FAIL + note + f"écriture dans le champ « {label} » refusée : " + _err(res)
    disp = ((res.get("data") or {}).get("disposition") or {}).get("delivery", "")
    return note + f"Texte écrit dans le champ « {label} » : {DELIVERY_FR.get(disp, 'envoyé')}. Rien n'a été validé ni envoyé."


def _choose_field(env, champ, args):
    """Le champ visé : celui nommé, sinon le champ de saisie le plus probable (jamais la barre de recherche
    quand un autre champ existe : sans nom, Argos écrivait dans « Rechercher » de WhatsApp)."""
    if not env.get("ok"):
        return None
    matches = env["data"].get("matches") or []
    if champ:
        best = _pick(matches, champ)[0]
        if best:
            return best
        env = call(*args[:-2])                       # nom inventé (« champ de message ») : on cherche sans nom
        matches = (env.get("data") or {}).get("matches") or [] if env.get("ok") else []
    return _guess_field(matches) or _pick(matches, "")[0]


def _paste(w, field, texte, label):
    """Écriture quand l'appli publie ses champs en double (WhatsApp) : clic souris dans le champ, puis collage.
    Le presse-papiers de l'utilisateur est remis en place juste après."""
    node, err = _twin_target(w, field)
    if err:
        return FAIL + f"écriture dans le champ « {label} » impossible : {err}"
    saved = (call("clipboard-get").get("data") or {}).get("text")
    try:
        call("mouse-click", "--headed", "--xy", _center(node))
        if not call("clipboard-set", texte).get("ok"):
            return FAIL + "impossible de préparer le texte à coller."
        res = call("press", "ctrl+v", *_scope(w), "--headed")
        if not res.get("ok") and _not_delivered(res):
            # Windows a refusé de passer l'appli devant (une autre fenêtre a repris la main) : un essai de plus
            call("focus-window", *_scope(w))
            time.sleep(1.0)
            call("mouse-click", "--headed", "--xy", _center(node))
            res = call("press", "ctrl+v", *_scope(w), "--headed")
        time.sleep(0.5)                              # laisse l'appli lire le presse-papiers avant de le rendre
    finally:
        # ponytail: seul un texte est restauré ; une image copiée par l'utilisateur serait perdue
        if saved is not None:
            call("clipboard-set", saved)
    if not res.get("ok"):
        return FAIL + f"collage dans le champ « {label} » refusé : " + _err(res)
    return (f"Texte collé dans le champ « {label} » (avec la souris et le clavier : l'appli ne permet pas mieux). "
            f"Rien n'a été validé ni envoyé.")


# ---------- Apprentissage d'une application (bêta) ----------
# Rôles gardés dans une fiche : ce qu'on peut viser. Pas les lignes de listes ni les cellules, qui
# contiennent des conversations, des fichiers ou des messages (données personnelles, texte d'inconnus).
LEARN_ROLES = {"button", "menuitem", "menubutton", "tab", "checkbox", "radiobutton", "link", "combobox",
               "textfield", "switch", "slider"}
KEYS = {"entree": "enter", "echap": "escape", "tab": "tab", "espace": "space", "haut": "up", "bas": "down",
        "gauche": "left", "droite": "right"}


def elements(appli):
    """Lit la fenêtre et renvoie ({titre, processus, elements: [{nom, role}]}, erreur)."""
    w, err = find_window(appli)
    if err:
        return None, err
    note = _ensure_visible(w)
    env, extra = _snapshot(w)
    if not env.get("ok"):
        return None, FAIL + note + extra + "lecture impossible : " + _err(env)
    nodes = []
    _flatten(env["data"].get("tree"), nodes)
    out, seen = [], set()
    for n in nodes:
        role, name = n.get("role", ""), (n.get("name") or "").strip()
        if role not in LEARN_ROLES or not name or name in WINDOW_CHROME or len(name) > 40:
            continue
        if name.split()[0] in WINDOW_CHROME and len(name.split()) <= 4:
            continue                    # « Fermer Calculatrice » : bouton de la barre de titre, pas de l'appli
        key = (role, _norm(name))
        if key in seen:
            continue
        seen.add(key)
        out.append({"nom": name, "role": ROLE_FR.get(role, role)})
    if not out:
        return None, FAIL + f"la fenêtre « {w.get('title', '')} » ne publie aucun bouton ni menu lisible."
    return {"titre": w.get("title", ""), "processus": w.get("app_name", "").removesuffix(".exe"),
            "elements": out[:150]}, None


def press(appli, touche):
    """Envoie une touche (Entrée, Échap...) à la fenêtre : elle passe devant un court instant."""
    key = KEYS.get(_norm(touche))
    if not key:
        return FAIL + f"touche « {touche} » inconnue (Entrée, Échap, Tab, Espace, flèches)."
    w, err = find_window(appli)
    if err:
        return err
    note = _ensure_visible(w)
    res = call("press", key, *_scope(w), "--headed")
    if not res.get("ok") and _not_delivered(res):
        call("focus-window", *_scope(w))
        time.sleep(0.8)
        res = call("press", key, *_scope(w), "--headed")
    if not res.get("ok"):
        return FAIL + note + f"touche {touche} refusée : " + _err(res)
    return note + f"Touche {touche} envoyée à « {w.get('title', '')} »."


# ---------- WhatsApp : ouvrir une discussion et préparer un message, en une fois ----------
WA = "WhatsApp"
WA_SEARCH = "Rechercher ou démarrer une discussion"


def _wa_box(w):
    """Le champ de saisie d'une discussion ouverte et le destinataire lu dans son nom
    (« Écrivez un message à Marie », « Écrivez un message dans le groupe Famille »)."""
    env = call("find", *_scope(w), "--role", "textfield", "--limit", "8", "--timeout-ms", "8000")
    for m in (env.get("data") or {}).get("matches") or [] if env.get("ok") else []:
        name = m.get("name") or ""
        hit = re.search(r"message (?:à|a|dans le groupe|au groupe)\s+(.+)$", name, re.I)
        if hit:
            return m, hit[1].strip()
    return None, ""


def whatsapp_open_chat(contact):
    """Cherche le contact dans WhatsApp et ouvre la première discussion dont le nom commence par lui.
    Renvoie (destinataire lu dans le champ de saisie, message) ; destinataire vide en cas d'échec."""
    w, err = find_window(WA)
    if err:
        return "", err
    res = write(WA, contact, champ=WA_SEARCH, force=True)
    if isinstance(res, tuple) or str(res).startswith(FAIL):
        return "", FAIL + f"recherche de « {contact} » impossible : " + (res[1] if isinstance(res, tuple) else res)
    want = _norm(contact)
    for attempt in range(3):                        # la liste des résultats met un instant à se remplir
        time.sleep(1.2)
        env, _ = _snapshot(w, timeout_ms=10000)
        if not env.get("ok"):
            continue
        items = []
        _walk(env["data"].get("tree"), [], items)
        rows = [n for n, _ in items if n.get("role") in ("row", "listitem", "cell", "button")
                and _norm(n.get("name") or "").startswith(want) and _norm(n.get("name") or "") != _norm(WA_SEARCH)]
        if rows:
            break
    else:
        return "", FAIL + f"aucune discussion WhatsApp ne commence par « {contact} »."
    rows.sort(key=lambda n: {"row": 0, "listitem": 1, "button": 2, "cell": 3}.get(n.get("role"), 4))
    res = click(WA, rows[0].get("name"))
    if res.startswith(FAIL):
        return "", res
    time.sleep(1.0)
    box, who = _wa_box(w)
    if not box:
        return "", FAIL + f"la discussion avec « {contact} » ne s'est pas ouverte (pas de champ de message)."
    if not _norm(who).startswith(want.split()[0]):
        return "", FAIL + f"la discussion ouverte est celle de « {who} », pas celle de « {contact} » : rien n'a été écrit."
    return who, "ok"


def whatsapp_prepare(contact, message):
    """Ouvre la discussion et colle le message, sans l'envoyer. Renvoie (destinataire, résultat)."""
    who, res = whatsapp_open_chat(contact)
    if not who:
        return "", res
    w, err = find_window(WA)
    if err:
        return "", err
    box, _ = _wa_box(w)
    if (box.get("value") or "").strip():
        return "", FAIL + f"un brouillon est déjà écrit dans la discussion avec {who} : je n'y touche pas."
    res = write(WA, message, champ=box.get("name") or "")
    if isinstance(res, tuple) or str(res).startswith(FAIL):
        return "", res[1] if isinstance(res, tuple) else res
    return who, res


def whatsapp_send(who):
    """Clique sur Envoyer, puis vérifie que le champ s'est vidé."""
    res = click(WA, "Envoyer")
    if res.startswith(FAIL):
        return res
    time.sleep(1.0)
    w, err = find_window(WA)
    box, _ = _wa_box(w) if not err else (None, "")
    if box and (box.get("value") or "").strip():
        return FAIL + f"le message est toujours dans le champ : il n'est pas parti chez {who}."
    return f"Message envoyé à {who} sur WhatsApp."


def navigate(appli, chemin):
    """Clique sur une suite d'éléments (« YouTube », puis « Commentaires »…), en relisant l'appli à chaque étape."""
    import time
    steps = [s.strip() for s in chemin if s and s.strip()]
    if not steps:
        return "Chemin vide."
    done = []
    for i, step in enumerate(steps):
        res = click(appli, step)
        if res.startswith(FAIL):
            seen = look(appli)
            return (FAIL + f"étapes faites : {', '.join(done) or 'aucune'}. Arrêt à « {step} » : {res.removeprefix(FAIL)} "
                    f"Ce que je vois maintenant : {seen[:900]}")
        done.append(step)
        time.sleep(0.8 if i < len(steps) - 1 else 1.0)       # laisse l'appli afficher la section suivante
    return f"Étapes faites : {' > '.join(done)}. Écran actuel : {look(appli)[:900]}"
