"""
Apprendre une application (bêta).

1. Argos lit la fenêtre de l'application (boutons, menus, onglets, champs) par l'accessibilité de Windows
   et en garde une « fiche » : à quoi elle sert, les éléments qu'on peut viser, des idées de tâches.
2. L'utilisateur lui apprend des « recettes » : une tâche nommée et ses étapes, par exemple
   « chercher un titre : écrire {texte} dans Rechercher, puis touche Entrée ».
3. Ensuite, Argos s'en sert : il rejoue une recette, ou lit la fiche pour viser le bon élément.

Les fiches vivent dans %APPDATA%\\Argos\\applis (une par application, en JSON). Elles ne gardent que le nom
des éléments interactifs courts : jamais le contenu des champs, ni les lignes de listes (conversations,
fichiers…). Une recette n'est lancée sans confirmation qu'après une première exécution réussie, et une
étape qui envoie, supprime, achète ou publie demande toujours un « oui ».
"""
import json
import os
import re
import time
import unicodedata

import argos_profil as profil

VERSION = 1
TOUCHES = ("entree", "echap", "tab", "espace", "haut", "bas", "gauche", "droite")


def _norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn").strip()


def dossier():
    d = profil.chemin("applis")
    os.makedirs(d, exist_ok=True)
    return d


def slug(nom):
    return re.sub(r"[^a-z0-9]+", "-", _norm(nom)).strip("-")[:60] or "appli"


def _chemin(nom):
    return os.path.join(dossier(), slug(nom) + ".json")


def lister():
    fiches = []
    for f in sorted(os.listdir(dossier())):
        if f.endswith(".json"):
            try:
                with open(os.path.join(dossier(), f), encoding="utf-8") as h:
                    fiches.append(json.load(h))
            except (OSError, ValueError):
                pass
    return fiches


def charger(nom):
    """Fiche d'une application, par son nom exact ou approché (« spotify », « Spotify Premium »)."""
    try:
        with open(_chemin(nom), encoding="utf-8") as h:
            return json.load(h)
    except (OSError, ValueError):
        pass
    n = _norm(nom)
    for f in lister():
        if n and (n in _norm(f.get("nom")) or _norm(f.get("nom")) in n or n == _norm(f.get("processus"))):
            return f
    return None


def enregistrer(fiche):
    fiche["version"] = VERSION
    octets = json.dumps(fiche, ensure_ascii=False, indent=1).encode("utf-8")
    tmp = _chemin(fiche["nom"]) + ".tmp"
    with open(tmp, "wb") as h:
        h.write(octets)
    os.replace(tmp, _chemin(fiche["nom"]))


def supprimer(nom):
    f = charger(nom)
    if not f:
        return False
    os.remove(_chemin(f["nom"]))
    return True


def nouvelle(nom, lecture):
    """Fiche neuve (ou mise à jour) à partir d'une lecture de la fenêtre."""
    ancienne = charger(nom) or {}
    return {
        "nom": ancienne.get("nom") or nom.strip(),
        "processus": lecture.get("processus", ""),
        "fenetre": lecture.get("titre", ""),
        "appris": time.strftime("%Y-%m-%d %H:%M"),
        "description": ancienne.get("description", ""),
        "idees": ancienne.get("idees", []),
        "elements": lecture.get("elements", []),
        "recettes": ancienne.get("recettes", []),     # réapprendre garde les recettes
    }


# ---------- recettes ----------

_SEP = re.compile(r"\s*(?:\n|>|›|→|;|,?\s+puis\s+|,?\s+ensuite\s+|,?\s+et enfin\s+)\s*", re.I)
_GUILL = "«»\"“”'’ "


def _propre(s):
    return (s or "").strip().strip(_GUILL).strip()


def parse_etapes(texte):
    """« cliquer Rechercher > écrire {texte} dans Rechercher > touche Entrée » -> liste d'étapes.
    Renvoie (étapes, erreur)."""
    etapes = []
    for brut in _SEP.split(texte or ""):
        b = unicodedata.normalize("NFC", brut.strip().rstrip("."))
        if not b:
            continue
        n = _norm(b)                    # même longueur que b : les positions trouvées dans n valent pour b
        orig = lambda m, g: b[m.start(g):m.end(g)] if m.group(g) is not None else ""
        m = re.match(r"^(?:appuie[rz]? sur la touche|appuyer sur la touche|touche|presse[rz]?)\s+(\S+)$", n)
        if m:
            t = m.group(1)
            if t not in TOUCHES:
                return None, f"touche « {t} » inconnue : utilise Entrée, Échap, Tab, Espace, Haut, Bas, Gauche ou Droite."
            etapes.append({"action": "touche", "touche": t})
            continue
        m = re.match(r"^(?:attends?|attendre|patiente[rz]?)\s+(\d+)", n)
        if m:
            etapes.append({"action": "attendre", "secondes": min(10, int(m.group(1)))})
            continue
        m = re.match(r"^(?:ecri[rst]e?|ecrire|tape[rz]?|taper|saisi[rst]?|saisir)\s+(.+?)(?:\s+dans\s+(?:le champ\s+|la barre\s+|la case\s+)?(.+))?$", n)
        if m:
            etapes.append({"action": "ecrire", "texte": _propre(orig(m, 1)), "champ": _propre(orig(m, 2))})
            continue
        m = re.match(r"^(?:clique[rz]?|clic|appuie[rz]? sur|appuyer sur|ouvre[rz]?|choisi[rst]?|selectionne[rz]?)\s+(?:sur\s+)?(?:le |la |les |l'|l’)?(?:bouton |menu |onglet |lien |case )?(.+)$", n)
        if m:
            etapes.append({"action": "cliquer", "cible": _propre(orig(m, 1))})
            continue
        return None, (f"étape incomprise : « {b} ». Utilise « cliquer <élément> », « écrire <texte> dans <champ> », "
                      f"« touche Entrée » ou « attendre 2 ».")
    if not etapes:
        return None, "aucune étape."
    if len(etapes) > 15:
        return None, "quinze étapes au plus par recette."
    return etapes, None


def decrire(etapes, valeur=""):
    out = []
    for e in etapes:
        a = e["action"]
        if a == "cliquer":
            out.append(f"cliquer sur « {e['cible']} »")
        elif a == "ecrire":
            t = e["texte"].replace("{texte}", valeur) if valeur else e["texte"]
            out.append(f"écrire « {t} »" + (f" dans « {e['champ']} »" if e.get("champ") else ""))
        elif a == "touche":
            out.append("touche " + {"entree": "Entrée", "echap": "Échap"}.get(e["touche"], e["touche"].capitalize()))
        elif a == "attendre":
            out.append(f"attendre {e['secondes']} s")
    return ", puis ".join(out)


def trouver_recette(fiche, nom):
    n = _norm(nom)
    best = None
    for r in fiche.get("recettes", []):
        noms = [_norm(r["nom"])] + [_norm(p) for p in r.get("phrases", [])]
        if n in noms:
            return r
        if any(n and (n in x or x in n) for x in noms):
            best = best or r
    return best


def resume_prompt():
    """Une ligne par application apprise, pour le prompt système (ne change que quand on apprend)."""
    lignes = []
    for f in lister():
        rec = ", ".join(r["nom"] + (" (avec un texte)" if any("{texte}" in e.get("texte", "") for e in r["etapes"]) else "")
                        for r in f.get("recettes", []))
        lignes.append(f"- {f['nom']}" + (f" : recettes {rec}" if rec else " : pas encore de recette"))
    return "\n".join(lignes)
