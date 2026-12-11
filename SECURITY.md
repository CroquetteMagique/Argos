# Sécurité

Argos agit sur le PC de son utilisateur : une faille peut avoir des effets réels. Merci de la signaler en privé.

## Signaler une faille

Ouvre un signalement privé depuis l'onglet **Security** du dépôt GitHub (« Report a vulnerability »). N'ouvre pas d'issue publique. Décris l'étape à reproduire et l'effet obtenu ; une réponse arrive en général sous une semaine.

## Ce qu'Argos protège

- **Le serveur local** (`127.0.0.1:8765`) : jeton secret sur chaque commande, vérification des en-têtes `Host` et `Origin`. Une page web ne doit pas pouvoir commander Argos.
- **Les actions** : seuls les outils listés dans `argos_tools.py` existent, chacun derrière une autorisation du profil. Les actions à effet réel demandent un « oui ».
- **L'injection** : après la lecture d'un contenu écrit par d'autres (écran, mails, web, applications, commentaires), toute action du même échange demande confirmation.
- **Les données** : tout reste dans `%APPDATA%\Argos`, hors du dossier du code. La mémoire refuse les mots de passe, codes et numéros sensibles.

## Ce qui sort du périmètre

Un programme malveillant qui tourne déjà sous ton compte Windows peut lire `%APPDATA%\Argos` (jeton compris) : Argos ne protège pas contre lui. Le modèle de langage peut se tromper d'outil ou d'élément ; les confirmations limitent les dégâts sans les rendre impossibles.
