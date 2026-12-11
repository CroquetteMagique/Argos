"""Vérifie l'ajout de texte dans un document ouvert dans Word (le cas qui échouait le 24/11)."""
import os, sys, subprocess, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import docx
import argos_tools as at

folder = tempfile.mkdtemp()
path = os.path.join(folder, "Test Argos Word ouvert.docx")
d = docx.Document(); d.add_paragraph("Ligne de départ."); d.save(path)
# Word visible le temps du test (il doit être enregistré comme instance active), fermé à la fin
start = subprocess.run(["powershell", "-NoProfile", "-Command",
    f"$w=New-Object -ComObject Word.Application; $w.Visible=$true; $null=$w.Documents.Open('{path}'); "
    "Start-Sleep 3; 'ok'"], capture_output=True, text=True, timeout=90)
print("ouverture Word :", start.stdout.strip(), start.stderr.strip()[:200])
try:
    docx.Document(path)
    print("lecture directe pendant que Word l'a ouvert : possible")
except Exception as e:
    print("lecture directe pendant que Word l'a ouvert : impossible (", type(e).__name__, ")")
ok = at.ToolBox._word_append_open(path, ["Ligne ajoutée par Argos.", "Deuxième ligne ajoutée."])
print("ajout dans Word :", ok)
subprocess.run(["powershell", "-NoProfile", "-Command",
    "$w=[Runtime.InteropServices.Marshal]::GetActiveObject('Word.Application'); "
    "foreach($x in @($w.Documents)){ if($x.Name -eq 'Test Argos Word ouvert.docx'){ $x.Close(0) } }; "
    "if($w.Documents.Count -eq 0){ $w.Quit() }"], capture_output=True, timeout=60)
time.sleep(2)
print("contenu final :", [p.text for p in docx.Document(path).paragraphs if p.text.strip()])
print("FIN")
