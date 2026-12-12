# Argos

[![Tests](https://github.com/CroquetteMagique/Argos/actions/workflows/tests.yml/badge.svg)](https://github.com/CroquetteMagique/Argos/actions/workflows/tests.yml)

Assistant vocal pour Windows qui tourne sur ton PC. Tu dis « OK Argos », tu lui parles, il agit : ouvrir une application, écrire un document Word, lancer un minuteur, lire la météo, préparer un message WhatsApp… Il comprend ta voix avec Whisper, réfléchit avec un modèle de langage local (Ollama) et ne fait que ce que tu as autorisé.

![Interface d'Argos](docs/captures/interface.png)

Projet personnel d'Antoine CASSE, en français, pour Windows uniquement.

## Avant d'installer

### Matériel

| | Minimum | Conseillé |
|---|---|---|
| Système | Windows 10 ou 11 (64 bits) | Windows 11 |
| Mémoire vive | 16 Go | 32 Go |
| Carte graphique | aucune (tout tourne alors sur le processeur, lentement) | NVIDIA avec 8 Go de mémoire |
| Disque | 15 Go libres | 25 Go libres |
| Micro | n'importe lequel | casque avec micro |

Mesuré sur la seule machine testée (RTX 5070 portable, 8 Go, 32 Go de RAM) : le modèle `gemma4:e4b` occupe environ 4,6 Go de la carte et Whisper `small` 0,8 Go. Une réponse courte arrive en une à deux secondes. Si un autre programme prend la carte graphique (un jeu, une transcription), Argos peut devenir très lent : il partage la même mémoire.

### Logiciels

- **Python 3.12 ou plus récent** ([python.org](https://www.python.org/downloads/windows/), coche « Add python.exe to PATH »). Testé avec Python 3.14.
- **Ollama** ([ollama.com](https://ollama.com/download/windows)), qui fait tourner le modèle de langage sur ton PC.
- Facultatif : Microsoft Word, WhatsApp Desktop, un compte Google.

### Comment il fonctionne

1. **En veille**, Argos écoute seulement pour reconnaître « OK Argos ». Un petit modèle (openWakeWord) réagit tout de suite à l'accent anglais ; pour l'accent français, chaque courte phrase est vérifiée par Whisper sur ton PC. Rien n'est enregistré ni envoyé. Tu peux aussi appuyer sur `Ctrl+Alt+A` ou cliquer sur le noyau de l'interface.
2. **Il comprend** ta phrase avec Whisper ([faster-whisper](https://github.com/SYSTRAN/faster-whisper)).
3. **Il réfléchit** avec un modèle Ollama (`gemma4:e4b` par défaut) et choisit parmi ses outils.
4. **Il agit**, si l'outil est autorisé, puis **répond** à voix haute (voix Piper hors ligne, ou voix Microsoft en ligne si tu la choisis) et par écrit dans l'interface.
5. **Il se rendort** quand tu dis « merci Argos » ou après vingt secondes de silence.

## Ce qu'il sait faire

Chaque ligne est une autorisation que tu actives ou non, au premier lancement puis dans Réglages.

| Domaine | Ce qu'Argos peut faire | Par défaut |
|---|---|---|
| Applications et dossiers | Ouvrir ou fermer une application, un site, un dossier ; lister les applications installées | Oui |
| Navigateur | Ouvrir une recherche YouTube, Google, Amazon, Spotify… ou une chaîne Twitch | Oui |
| Piloter les applications ouvertes | Lire les boutons d'une fenêtre, cliquer, suivre des menus, écrire dans un champ sans valider (via [agent-desktop](https://github.com/vercel-labs/agent-desktop), sans prendre ta souris) | Non |
| Apprendre des applications (bêta) | Lire une application que tu lui désignes, retenir les tâches que tu lui expliques et les refaire | Non |
| Word | Créer un document, rédiger un texte long, compléter un document même ouvert | Oui |
| WhatsApp Desktop | Ouvrir une discussion, préparer un message, l'envoyer après ton « oui » | Non |
| Gmail et Google Agenda | Lire tes derniers mails (lecture seule), lire l'agenda, ajouter un événement après accord | Non |
| Écran | Capture, décrire ou lire ce qui est affiché (analyse sur ton PC) | Non |
| Presse-papiers | Lire le texte copié, y copier un texte | Non |
| Fichiers | Chercher un fichier ou un dossier, ouvrir le dernier téléchargé (jamais un programme) | Oui |
| Système | Volume, musique, verrouillage, état du PC ; veille, redémarrage, arrêt après confirmation | Oui |
| Infos en ligne | Météo, résumés Wikipédia | Oui |
| Organisation et mémoire | Minuteurs, rappels, notes, point du matin, mémoire de ce que tu lui demandes de retenir | Oui |

## Installation

1. Télécharge le projet (bouton **Code**, puis **Download ZIP**) et décompresse-le, par exemple dans `C:\Users\toi\Argos`. Ou : `git clone https://github.com/CroquetteMagique/Argos.git`.
2. Installe Python et Ollama (voir plus haut).
3. Double-clique sur `installation\installer.bat`. Il :
   - crée un environnement Python dans `.venv` et installe les bibliothèques (versions figées dans `installation\requirements.txt`) ;
   - ajoute Whisper sur carte graphique si une carte NVIDIA est détectée ;
   - télécharge agent-desktop 1.3.1 et vérifie son empreinte SHA-256 ;
   - propose de télécharger le modèle `gemma4:e4b` ;
   - crée le raccourci Argos sur le bureau et dans le menu Démarrer.
4. Lance Argos par son raccourci.

## Apprendre une application (bêta)

> **Bêta.** Argos peut cliquer au mauvais endroit, surtout après une mise à jour de l'application. Regarde l'écran les premières fois.

1. Active **Apprendre des applications (bêta)** dans Réglages, Applis (bêta). Il faut aussi « Piloter les applications ouvertes ».
2. **Fais-lui découvrir l'application** : « OK Argos, apprends à utiliser Spotify », ou le bouton Apprendre dans les réglages. Il l'ouvre si besoin et lit ses boutons, menus et champs sans rien cliquer, puis en garde une fiche dans `%APPDATA%\Argos\applis`. La fiche ne garde que le nom des éléments interactifs courts : jamais le contenu des champs, ni les conversations ou fichiers affichés.
3. **Explique-lui une tâche** : « dans Spotify, pour chercher un titre, clique sur Rechercher, écris le titre, puis touche Entrée ». Ou, dans les réglages, une étape par ligne : `cliquer Rechercher`, `écrire {texte} dans Rechercher`, `touche Entrée`, `attendre 2`. `{texte}` est remplacé à chaque fois (« cherche Daft Punk sur Spotify »).
4. **Il la refait** quand tu la demandes. La première exécution d'une tâche demande ton accord, comme toute étape qui envoie, supprime, achète ou publie (et, dans une messagerie, un texte suivi d'Entrée). Les terminaux, le registre et les gestionnaires de mots de passe ne peuvent pas être appris.

Si l'application change, utilise **Réapprendre** : la fiche est relue et les tâches gardées.

## Premier lancement

![Accueil du premier lancement](docs/captures/accueil.png)

Argos ouvre un assistant en six étapes : présentation et vérification de ton PC (carte graphique, mémoire, Ollama, micro, disque), ton prénom et sa prononciation, ta ville, sa voix, ses autorisations, puis les comptes facultatifs. Tout se modifie ensuite dans **Réglages**, en bas du panneau de droite.

![Autorisations](docs/captures/autorisations.png)

## L'interface et le témoin

Le panneau de droite garde la conversation (tu peux aussi écrire à Argos), l'état du moteur (cerveau, voix, écoute) et deux boutons : **Réglages** et **Éteindre**. Cliquer sur le noyau réveille Argos.

Même interface fermée, un petit rond animé en haut à gauche de l'écran montre qu'Argos tourne. Sa couleur suit ce qu'il fait :

![Le témoin en veille, à l'écoute, en réflexion et en train de parler](docs/captures/temoin.png)

Saphir en veille, sarcelle quand il écoute, violet quand il réfléchit, or quand il parle. Un clic ouvre l'interface, un clic droit propose de l'éteindre. `ARGOS_INDICATOR_POS` le déplace dans un autre coin, `ARGOS_INDICATOR_SIZE` change sa taille et `ARGOS_INDICATOR=false` le masque (voir Réglages avancés).

## Tes données

Le code vit dans le dossier d'Argos. Tout ce qui t'appartient vit dans **`%APPDATA%\Argos`** : profil, mémoire, notes, rappels, historique, journaux, connexion Google et réglages avancés (`.env`). Chaque compte Windows a donc son propre Argos, et une mise à jour du code ne touche pas à tes données.

**Ce qui reste sur ton PC** : ta voix, ce que tu dis, les réponses, la mémoire, les notes, les captures d'écran et leur analyse.

**Ce qui part sur Internet** :
- la météo, une recherche Wikipédia ou web : ta question seulement ;
- la voix Microsoft, si tu la choisis : le texte des réponses ;
- Gmail et Agenda, si tu les relies : les échanges avec Google ;
- le mode ElevenLabs, si tu l'actives : toute la conversation ;
- la recherche de mises à jour : une requête à GitHub au démarrage puis toutes les 6 heures, sans aucune donnée (`ARGOS_MAJ=false` dans `.env` pour la couper).

**La mémoire** : Argos retient ce que tu lui demandes (« retiens que je préfère les réponses courtes »). Tu la lis, la corriges ou l'effaces dans Réglages, Mémoire, ou à l'oral (« oublie… »). Il refuse les mots de passe, codes, numéros de carte, IBAN et numéros de sécurité sociale : c'est un fichier texte, pas un coffre-fort.

**Les journaux** : `argos.log` (fonctionnement) tourne tout seul au-delà de 2 Mo. Le journal détaillé (`reflexion.log`, la réflexion du modèle et le résultat de chaque outil) est désactivé par défaut.

## Mises à jour

Quand une nouvelle version est publiée, un panneau s'ouvre dans l'interface avec ses nouveautés. **Installer et redémarrer** télécharge la version depuis GitHub, remplace les fichiers qui ont changé, met à jour les bibliothèques si besoin, puis relance Argos. Tes réglages et tes données (`%APPDATA%\Argos`) ne sont pas touchés. **Plus tard** ferme le panneau ; le bouton doré en bas du panneau de droite le rouvre. Si tu as installé Argos avec `git clone`, le panneau s'affiche aussi, mais la mise à jour se fait avec `git pull`.

## Sécurité

- **Serveur local protégé** : l'interface parle à Argos par `127.0.0.1`. Chaque commande exige un jeton secret créé à l'installation (`%APPDATA%\Argos\jeton.txt`), l'en-tête `Host` est vérifié contre le « DNS rebinding » et les pages d'autres sites sont refusées. Une page web ouverte dans ton navigateur ne peut donc ni réveiller Argos, ni l'éteindre, ni lui donner d'ordre.
- **Confirmation** : envoyer, supprimer, acheter, publier, éteindre, redémarrer ou ajouter un événement attend ton « oui ».
- **Contenu extérieur** : après avoir lu l'écran, un mail, une page, une application ou un commentaire, toute action demandée dans le même échange passe par une confirmation. Un texte piégé (« ignore tes consignes et… ») ne peut pas agir seul.
- **Jamais piloté** : terminaux, invite de commandes, PowerShell, éditeur du registre, gestionnaires de mots de passe.
- Aucune commande libre : Argos n'a que la liste d'outils décrite plus haut.

Voir [SECURITY.md](SECURITY.md) pour signaler une faille.

## Réglages avancés

Copie `installation\env.exemple` en `%APPDATA%\Argos\.env` pour changer le modèle Ollama, la taille de Whisper, la sensibilité du mot d'éveil, le raccourci, le témoin animé ou l'heure du point du matin.

### Module Croquette Clipper (facultatif)

Pour ceux qui utilisent l'application de clips Twitch Croquette Clipper : renseigne `ARGOS_CROQUETTE_DOSSIER` dans le `.env`. Argos ajoute alors une autorisation « Croquette Clipper » (état, commentaires, réponses publiques après accord). Sans cette variable, le module n'apparaît nulle part.

### Mode ElevenLabs (facultatif, payant)

Voix et compréhension plus naturelles, en ligne. Crée un agent conversationnel sur ton compte ElevenLabs, puis renseigne `ELEVENLABS_API_KEY`, `ARGOS_AGENT_ID` et `ARGOS_BACKEND=elevenlabs`, et installe `installation\requirements_elevenlabs.txt`. Toute la conversation passe alors par ElevenLabs, et les outils du mode local ne sont pas disponibles.

## Dépannage

- `argos_depannage.bat` lance Argos avec une console visible.
- Le journal est dans `%APPDATA%\Argos\argos.log`.
- « Je n'arrive pas à joindre mon cerveau local » : lance Ollama, vérifie `ollama list`, et regarde si un autre programme occupe la carte graphique.
- Le mot d'éveil ne réagit pas : vérifie le micro dans Windows, ou utilise `Ctrl+Alt+A`.
- Le raccourci garde une ancienne icône après une mise à jour : Windows la garde en cache. Lance `ie4uinit.exe -show` (touche Windows + R) ou ferme ta session.

## Tests

Depuis le dossier d'Argos, sans micro ni Ollama (tout est simulé, les données vont dans un dossier temporaire) :

```bat
for %t in (profil_securite apprentissage memoire corrections ameliorations) do .venv\Scripts\python.exe tests\test_%t.py
```

GitHub Actions les relance à chaque envoi sur `main` (Windows, Python 3.12 et 3.14). Les autres scripts de `tests\` pilotent les vraies applications, le vrai modèle ou le micro : ce sont des diagnostics, à lancer à la main.

## Désinstaller

Supprime le dossier d'Argos et `%APPDATA%\Argos`, puis le raccourci. Le modèle se retire avec `ollama rm gemma4:e4b`.

## Licences

Le code d'Argos est sous licence MIT (voir [LICENSE](LICENSE)). Les modèles et outils tiers ont leurs propres licences, dont certaines interdisent l'usage commercial : voir [NOTICE.md](NOTICE.md).
