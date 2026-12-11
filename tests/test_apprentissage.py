"""Apprentissage d'applications (bêta), hors ligne : agent-desktop et le modèle sont simulés.

python tests/test_apprentissage.py (depuis la racine). Données dans un dossier temporaire (ARGOS_DATA).
"""
import os
import sys
import tempfile
import types

os.environ["ARGOS_DATA"] = tempfile.mkdtemp(prefix="argos-test-")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import argos_apprentissage as A  # noqa: E402
import argos_profil as profil  # noqa: E402
import argos_tools as T  # noqa: E402

e, err = A.parse_etapes("cliquer Rechercher > écrire {texte} dans Rechercher > touche Entrée")
assert e == [{"action": "cliquer", "cible": "Rechercher"}, {"action": "ecrire", "texte": "{texte}", "champ": "Rechercher"},
             {"action": "touche", "touche": "entree"}], e
assert A.parse_etapes("Ouvre le menu Fichier puis clique sur Nouveau, ensuite attends 2")[0][2] == {"action": "attendre", "secondes": 2}
assert A.parse_etapes("saute en l'air")[1]

profil.migrer(lambda m: None)
tb = T.ToolBox(lambda t: None, lambda m: None)
assert tb.run("appli_apprendre", {"appli": "Calculatrice"}).startswith("ÉCHEC")          # bêta désactivée
profil.mettre_a_jour({"autorisations": {"apprentissage": True}})
assert tb.run("appli_apprendre", {"appli": "Calculatrice"}).startswith("ÉCHEC")          # piloter manque
profil.mettre_a_jour({"autorisations": {"piloter": True}})

calls = []
tb._desktop = lambda: types.SimpleNamespace(
    find_window=lambda a: ({"title": a}, None),
    elements=lambda a: ({"titre": a, "processus": a, "elements": [{"nom": n, "role": "bouton"} for n in ("Un", "Plus", "Deux", "Égal à")]}, None),
    click=lambda a, x: calls.append(("clic", x)) or f"Clic sur {x}",
    write=lambda a, t, c="": calls.append(("ecrit", t)) or "écrit",
    press=lambda a, k: calls.append(("touche", k)) or "touche")
tb.compose = lambda consigne: "Sert à calculer.\n- Additionner"

assert "4 éléments" in tb.run("appli_apprendre", {"appli": "Calculatrice"})
tb.new_turn()
assert "enregistrée" in tb.run("appli_enseigner", {"appli": "Calculatrice", "nom": "un plus deux",
                                                   "etapes": "cliquer Un > cliquer Plus > cliquer Deux > cliquer Égal à"})
tb.new_turn()
assert tb.run("appli_recette", {"appli": "calculatrice", "recette": "un plus deux"}).startswith("En attente")   # 1re fois
assert "faite" in tb.confirm() and len(calls) == 4
tb.new_turn()
assert "faite" in tb.run("appli_recette", {"appli": "Calculatrice", "recette": "un plus deux"})               # vérifiée
tb.new_turn()
tb.run("appli_enseigner", {"appli": "WhatsApp", "nom": "dire bonjour", "etapes": "écrire Bonjour dans Message > touche Entrée"})
tb.new_turn()
tb.run("appli_recette", {"appli": "WhatsApp", "recette": "dire bonjour"}); tb.confirm()
tb.new_turn()
assert tb.run("appli_recette", {"appli": "WhatsApp", "recette": "dire bonjour"}).startswith("En attente")      # messagerie
assert tb.run("appli_apprendre", {"appli": "Windows PowerShell"}).startswith("ÉCHEC")
assert "Calculatrice : recettes un plus deux" in A.resume_prompt()
print("apprentissage : OK")
