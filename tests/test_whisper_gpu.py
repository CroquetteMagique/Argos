"""Teste Whisper sur la carte graphique et compare avec le processeur."""
import os, sys, time
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
OUT = os.path.join(HERE, "tests", "whisper_gpu.txt")
lines = []
def log(s):
    lines.append(str(s)); print(s)
    open(OUT, "w", encoding="utf-8").write("\n".join(lines))
import numpy as np
from argos_local import enable_cuda_libs, WHISPER_MODEL
log("Bibliothèques NVIDIA : " + (", ".join(enable_cuda_libs()) or "aucune"))
import ctranslate2
log(f"ctranslate2 {ctranslate2.__version__}, cartes CUDA vues : {ctranslate2.get_cuda_device_count()}")
from faster_whisper import WhisperModel
rng = np.random.default_rng(0)
audio = (0.02 * rng.standard_normal(16000 * 6)).astype(np.float32)   # 6 s de bruit léger
for device, compute in (("cuda", "float16"), ("cpu", "int8")):
    try:
        t0 = time.time()
        m = WhisperModel(WHISPER_MODEL, device=device, compute_type=compute)
        load = time.time() - t0
        list(m.transcribe(audio[:16000], language="fr")[0])
        t0 = time.time()
        for _ in range(3):
            list(m.transcribe(audio, language="fr", beam_size=1)[0])
        log(f"{device} : OK, chargement {load:.1f}s, {(time.time() - t0) / 3:.2f}s pour 6 s d'audio")
    except Exception as e:
        log(f"{device} : ÉCHEC {str(e)[:300]}")
log("FIN")
