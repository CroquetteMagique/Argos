"""Mot d'éveil en deux étages : openWakeWord pour l'accent anglais, Whisper pour l'accent français.

okay_argos.onnx a été entraîné sur des voix anglaises : à la française il plafonne entre 0.001 et 0.13
(mesuré le 23/11). On garde donc son déclenchement immédiat quand il est sûr de lui, et on ajoute un
second chemin : chaque courte phrase entendue pendant la veille est transcrite localement par le Whisper
déjà chargé pour la conversation, et Argos se réveille si elle contient « Argos ». Rien ne sort du PC.
"""
import os
import re
import threading
import time
import unicodedata

import numpy as np

CHUNK = 1280                         # 80 ms à 16 kHz, le pas d'openWakeWord
WAKE_WHISPER = os.getenv("ARGOS_WAKE_WHISPER", "true").lower() == "true"
WAKE_DEBUG = os.getenv("ARGOS_WAKE_DEBUG", "false").lower() == "true"
MIN_MS, END_SILENCE_MS, MAX_MS, PRE_MS = 400, 560, 4000, 320

_ARGOS = re.compile(r"^h?ar+[gk]+h?[oôau]+[sz]*e?$")          # argos, argo, argus, hargos, arkos, argosse
_OK = r"(?:ok|okay|oke|okey|oki|o k|ho k|hok|au k|eau k)"
_SPLIT = re.compile(rf"\b{_OK} (?:a|ar|art|are|har|à) ?g[oa]+s*e?\b")  # « ok ar gosse », « ok à gos »


def _norm(text):
    text = unicodedata.normalize("NFD", text.lower())
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9' ]+", " ", text).split())


def match_wake(text):
    """Renvoie (trouvé, suite) : la suite est ce qui a été dit après « Argos » (une commande enchaînée)."""
    norm = _norm(text)
    words = norm.split()
    for i, w in enumerate(words):
        if _ARGOS.match(w):
            return True, " ".join(words[i + 1:])
    m = _SPLIT.search(norm)
    if m:
        return True, norm[m.end():].strip()
    return False, ""


def rest_from_original(text, rest_norm):
    """Retrouve la suite avec sa ponctuation et ses accents d'origine, pour l'afficher proprement."""
    if not rest_norm:
        return ""
    n = len(rest_norm.split())
    words = re.findall(r"\S+", text)
    return " ".join(words[-n:]).strip(" ,.") if len(words) >= n else rest_norm


class BurstDetector:
    """Découpe le flux micro en courtes phrases bornées par du silence (même logique que _record)."""

    def __init__(self):
        self.floor, self.voiced, self.silent = 120.0, 0, 0
        self.pre, self.frames, self.speaking = [], [], False

    def feed(self, chunk):
        """Ajoute 80 ms. Renvoie (audio, terminée_par_silence) quand une phrase est complète, sinon None."""
        x = chunk.astype(np.float32)
        rms = float(np.sqrt(np.mean(x * x)))
        threshold = max(self.floor * 3.0, 350.0)
        ms = len(chunk) * 1000 // 16000
        if not self.speaking:
            self.pre = (self.pre + [chunk.copy()])[-(PRE_MS // ms):]
            if rms > threshold:
                self.voiced += 1
                if self.voiced >= 2:
                    self.speaking, self.frames, self.silent = True, self.pre[:], 0
            else:
                self.voiced = 0
                self.floor = 0.95 * self.floor + 0.05 * rms
            return None
        self.frames.append(chunk.copy())
        self.silent = 0 if rms > threshold * 0.7 else self.silent + ms
        total = len(self.frames) * ms
        if self.silent >= END_SILENCE_MS or total >= MAX_MS:
            ended = self.silent >= END_SILENCE_MS
            audio = np.concatenate(self.frames)
            self.speaking, self.frames, self.pre, self.voiced = False, [], [], 0
            if total - (self.silent if ended else 0) >= MIN_MS:
                return audio, ended
        return None


class WhisperCheck:
    """Transcrit une phrase dans un fil à part, pour ne jamais bloquer la lecture du micro."""

    def __init__(self, whisper, log):
        self.whisper, self.log = whisper, log
        self.busy = False
        self.result = None                   # (trouvé, texte, suite, audio, durée)

    def submit(self, audio, ended, hint):
        if self.busy:
            return
        self.busy = True
        threading.Thread(target=self._run, args=(audio, ended, hint), daemon=True).start()

    def _run(self, audio, ended, hint):
        t0 = time.time()
        try:
            segments, _ = self.whisper.transcribe(
                audio.astype(np.float32) / 32768.0, language="fr", beam_size=1,
                condition_on_previous_text=False, vad_filter=False, without_timestamps=True,
                hotwords="OK Argos")
            parts = [s.text.strip() for s in segments
                     if s.no_speech_prob < 0.6 and s.avg_logprob > -1.2]
            text = " ".join(parts).strip()
            found, rest = match_wake(text) if text else (False, "")
            dt = time.time() - t0
            if found:
                # La suite n'est qu'un indice : Whisper bascule parfois en anglais après « OK Argos »
                # (« ouvre Word » devenu « move forward »). L'audio est donc retranscrit par la conversation.
                self.result = (True, text, rest if ended else "", audio if ended and rest else None, dt)
            elif text and (WAKE_DEBUG or hint >= 0.05):
                self.log(f"[éveil] Whisper a entendu « {text[:60]} » : pas de « Argos » (indice {hint:.2f})")
        except Exception as e:
            self.log(f"[éveil] vérification Whisper impossible : {e}")
        finally:
            self.busy = False

    def take(self):
        r, self.result = self.result, None
        return r
