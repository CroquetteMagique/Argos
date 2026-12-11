"""Teste le réveil en deux étages sur des voix de synthèse françaises (et une anglaise).

Chaque phrase est entourée de bruit de pièce et passe exactement par le même chemin que la veille
d'Argos : openWakeWord, découpage en phrases, vérification Whisper. Aucun fichier n'est écrit ailleurs
que tests/test_eveil_fr.txt (sortie redirigée par le .bat).
"""
import asyncio, io, os, sys, time
import numpy as np
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.chdir(HERE)

import av, edge_tts
from faster_whisper import WhisperModel
from openwakeword.model import Model
from argos_wake import BurstDetector, WhisperCheck, CHUNK, match_wake, rest_from_original

SEUIL = 0.5
CAS = [
    # (voix, phrase, attendu)
    ("fr-FR-RemyMultilingualNeural", "OK Argos.", True),
    ("fr-FR-HenriNeural", "OK Argos.", True),
    ("fr-FR-DeniseNeural", "OK Argos.", True),
    ("fr-FR-VivienneMultilingualNeural", "Okay Argos.", True),
    ("fr-CA-AntoineNeural", "OK Argos.", True),
    ("fr-BE-GerardNeural", "OK Argos.", True),
    ("fr-FR-HenriNeural", "Argos.", True),
    ("fr-FR-RemyMultilingualNeural", "OK Argos, ouvre Word.", True),
    ("fr-FR-HenriNeural", "OK Argos, quelle heure est-il ?", True),
    ("en-US-GuyNeural", "Okay Argos.", True),
    ("en-GB-RyanNeural", "Okay Argos.", True),
    ("fr-FR-RemyMultilingualNeural", "OK, on y va.", False),
    ("fr-FR-HenriNeural", "Tu as vu Arnaud hier soir ?", False),
    ("fr-FR-DeniseNeural", "Je cherche un argument solide.", False),
    ("fr-FR-RemyMultilingualNeural", "Allez, à gauche.", False),
    ("fr-FR-HenriNeural", "Il fait beau aujourd'hui.", False),
]


def tts(voice, text):
    async def fetch():
        data = bytearray()
        async for c in edge_tts.Communicate(text, voice).stream():
            if c.get("type") == "audio":
                data += c["data"]
        return bytes(data)
    mp3 = asyncio.run(fetch())
    pcm = bytearray()
    with av.open(io.BytesIO(mp3)) as cont:
        rs = av.AudioResampler(format="s16", layout="mono", rate=16000)
        for fr in cont.decode(audio=0):
            for f in rs.resample(fr):
                pcm += f.to_ndarray().tobytes()
    return np.frombuffer(bytes(pcm), np.int16)


def main():
    rng = np.random.default_rng(1)
    oww = Model(wakeword_models=[os.path.join(HERE, "okay_argos.onnx"), "hey_jarvis"], inference_framework="onnx")
    t0 = time.time()
    from argos_local import enable_cuda_libs    # mêmes bibliothèques NVIDIA qu'Argos
    enable_cuda_libs()
    try:
        whisper = WhisperModel(os.getenv("WHISPER_MODEL", "small"), device="cuda", compute_type="float16")
        list(whisper.transcribe(np.zeros(16000, np.float32), language="fr")[0])
        dev = "cuda"
    except Exception as e:
        print("cuda indisponible :", str(e)[:120])
        whisper = WhisperModel(os.getenv("WHISPER_MODEL", "small"), device="cpu", compute_type="int8")
        dev = "cpu"
    print(f"Whisper prêt sur {dev} en {time.time() - t0:.1f} s\n")
    logs = []
    ok = 0
    for voice, phrase, attendu in CAS:
        try:
            clip = tts(voice, phrase)
        except Exception as e:
            print(f"?? {voice} « {phrase} » : synthèse impossible ({e})")
            continue
        clip = (clip * 0.6).astype(np.int16)        # un peu moins fort, comme à un mètre du micro
        bruit = lambda s: rng.normal(0, 90, int(16000 * s)).astype(np.int16)
        audio = np.concatenate([bruit(1.2), clip + bruit(len(clip) / 16000), bruit(1.5)])
        oww.reset()
        det, chk = BurstDetector(), WhisperCheck(whisper, logs.append)
        top, hint, mode, rest, texte = 0.0, 0.0, None, "", ""
        for i in range(0, len(audio) - CHUNK + 1, CHUNK):
            c = audio[i:i + CHUNK]
            s = max(oww.predict(c).values())
            top, hint = max(top, s), max(hint, s)
            if s >= SEUIL and mode is None:
                mode = "openWakeWord"
            done = det.feed(c)
            if done:
                chk.submit(done[0], done[1], hint)
                hint = 0.0
                while chk.busy:
                    time.sleep(0.01)
                r = chk.take()
                if r and mode is None:
                    mode, texte = "Whisper", r[1]
                    if r[3] is not None:              # même retranscription que converse()
                        seg, _ = whisper.transcribe(
                            r[3].astype(np.float32) / 32768.0, language="fr", beam_size=1,
                            condition_on_previous_text=False, vad_filter=False,
                            initial_prompt="Conversation en français avec Argos, l'assistant d'Antoine. Noms : Argos, Word.",
                            hotwords="Argos, Word")
                        heard = " ".join(x.text.strip() for x in seg).strip()
                        f, rr = match_wake(heard)
                        rest = rest_from_original(heard, rr) if f and len(rr.split()) >= 2 else f"(rien, entendu « {heard} »)"
        reveil = mode is not None
        ok += reveil == attendu
        etat = "OK " if reveil == attendu else "ÉCHEC"
        print(f"{etat} {voice:34} « {phrase} » score {top:.2f} -> "
              + (f"réveil par {mode}" + (f" (entendu « {texte} »)" if texte else "") if reveil else "pas de réveil")
              + (f", suite : {rest}" if rest else ""))
    for l in logs:
        print("   ", l)
    print(f"\n{ok}/{len(CAS)} conformes")


try:
    main()
except Exception:
    import traceback; traceback.print_exc()
print("FIN")
