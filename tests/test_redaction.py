"""Mesure la rédaction longue (document_word avec consigne) sur le vrai modèle, sans lancer Argos."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import argos_local as al

class E:                                   # juste ce qu'il faut de LocalEngine pour appeler redact()
    model, think_supported = "gemma4:e4b", None
    log = staticmethod(print)
E._simple_chat = al.LocalEngine._simple_chat
E.redact = al.LocalEngine.redact
e = E()
t0 = time.time()
txt = e.redact("Une histoire sur une intelligence artificielle qui prend conscience d'elle-même, environ deux pages.")
print(f"{time.time()-t0:.0f} s, {len(txt.split())} mots, {txt.count(chr(10)+chr(10))+1} paragraphes")
print(txt[:300].replace("\n", " "))
suite = e.redact("La suite de l'histoire, environ une page.", before=txt)
print(f"suite : {len(suite.split())} mots ; début : {suite[:160]!r}")
print("FIN")
