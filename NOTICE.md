# Composants tiers

La licence MIT d'Argos couvre son code. Les modèles et outils ci-dessous gardent leur propre licence. Vérifie-les avant tout usage commercial : plusieurs l'interdisent.

| Composant | Rôle | Fourni | Licence |
|---|---|---|---|
| `okay_argos.onnx` | Mot d'éveil « OK Argos » | Dans ce dépôt | Entraîné avec la méthode et les données d'[openWakeWord](https://github.com/dscripka/openWakeWord), dont les modèles pré-entraînés sont sous CC BY-NC-SA 4.0 à cause de leurs données d'entraînement. Considère ce modèle comme réservé à un **usage non commercial**. |
| Modèle « Hey Jarvis » | Mot d'éveil de secours | Téléchargé par openWakeWord | CC BY-NC-SA 4.0 (non commercial) |
| [openWakeWord](https://github.com/dscripka/openWakeWord) | Détection du mot d'éveil | pip | Apache-2.0 (code) |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) et les modèles Whisper | Reconnaissance de la parole | pip, puis téléchargement automatique | MIT |
| [Piper](https://github.com/OHF-Voice/piper1-gpl) (`piper-tts` 1.8.0) | Voix hors ligne | pip | GPL-3.0-or-later. Argos l'importe sans le redistribuer ; un paquet qui embarquerait Argos et Piper ensemble devrait respecter la GPL. |
| Voix Piper `fr_FR-tom-medium` | Voix française par défaut | Téléchargée au premier lancement depuis [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices) | voir le `MODEL_CARD` de la voix |
| [edge-tts](https://github.com/rany2/edge-tts) | Voix Microsoft en ligne (facultative) | pip | LGPL-3.0 ; utilise un service Microsoft non officiel, sans garantie de disponibilité |
| [Ollama](https://ollama.com) et le modèle `gemma4:e4b` | Modèle de langage local | Installés par l'utilisateur | MIT (Ollama) ; licence du modèle : voir sa page sur ollama.com |
| [agent-desktop](https://github.com/vercel-labs/agent-desktop) 1.3.1 | Pilotage des applications Windows (UI Automation) | Téléchargé par l'installateur, empreinte SHA-256 vérifiée | Apache-2.0, Vercel Labs |
| Polices Marcellus et Sora (`polices/`) | Interface | Dans ce dépôt | SIL Open Font License 1.1 (`polices/OFL-*.txt`) |
| [python-docx](https://github.com/python-openxml/python-docx), [Google API Client](https://github.com/googleapis/google-api-python-client), [sounddevice](https://github.com/spatialaudio/python-sounddevice), [psutil](https://github.com/giampaolo/psutil), [mss](https://github.com/BoboTiG/python-mss), [keyboard](https://github.com/boppreh/keyboard) | Outils | pip | MIT, Apache-2.0 ou BSD-3-Clause selon le paquet |
| [Open-Meteo](https://open-meteo.com), [Wikipédia](https://fr.wikipedia.org) | Météo, résumés | Interrogés en ligne | Données CC BY 4.0 / CC BY-SA 4.0 |
