# Tremplin

Ton poste de pilotage pour trouver un poste de Data Analyst / BI. Il récupère les offres, adapte ton CV LaTeX à chacune, t'aide à postuler, puis surveille les réponses. Tout tourne sur ton ordinateur, Mac ou Windows.

## Installer

Tremplin fonctionne sur **Mac** et sur **Windows 10 ou 11**. Linux n'est pas pris en charge.

### Sur Mac

1. Installe [Homebrew](https://brew.sh) si tu ne l'as pas, puis les deux outils nécessaires :

   ```bash
   brew install uv node
   ```

2. Récupère le projet :

   ```bash
   git clone https://github.com/Slimaaane/tremplin.git
   ```

3. Lance-le :

   ```bash
   cd tremplin && ./Tremplin.command
   ```

### Sur Windows

1. Ouvre **PowerShell** depuis le menu Démarrer, puis installe les trois outils nécessaires :

   ```powershell
   winget install -e --id astral-sh.uv; winget install -e --id OpenJS.NodeJS.LTS; winget install -e --id Git.Git
   ```

   Windows peut te demander d'accepter des conditions, puis d'autoriser chaque installation : réponds oui.

2. Ferme PowerShell, rouvre-le, puis récupère le projet :

   ```powershell
   git clone https://github.com/Slimaaane/tremplin.git
   ```

3. Lance-le :

   ```powershell
   cd tremplin; .\Tremplin.bat
   ```

### Au premier lancement

La première fois, l'installation prend quelques minutes. L'application et tes données restent dans ce dossier.

**Commence par ton profil.** Tremplin s'ouvre avec celui d'une personne fictive, Camille Exemple. Dans **Mon profil**, clique sur « Partir d'un profil vide », puis remplis le tien : tes CV et tes lettres n'utilisent que ce qui s'y trouve. Choisis ensuite tes métiers, tes régions et ton expérience dans **Réglages** : au départ, Tremplin cherche des postes de Data Analyst et de BI en Île-de-France.

Tremplin connaît les métiers de la data : analyse, BI, data engineering, data science. Pour un autre domaine, le score et l'adaptation du CV ne serviront pas à grand-chose.

## Lancer

Double-clique sur **`Tremplin.command`** (Mac) ou **`Tremplin.bat`** (Windows, où il peut s'afficher « Tremplin » avec un engrenage), dans le dossier du projet. L'application s'ouvre dans ton navigateur, sur <http://localhost:8420>. Pour l'arrêter, ferme la fenêtre de commande qui s'est ouverte avec elle.

Depuis un terminal :

```bash
uv run python -m app
```

Pour qu'il tourne en permanence et te prévienne sans rien lancer :

```bash
./demarrage-auto.sh activer    # Mac
.\Tremplin.bat activer         # Windows
```

La même commande avec `desactiver` annule tout.

Pour récupérer une nouvelle version, lance ceci dans le dossier du projet, puis rouvre Tremplin. Tes données ne bougent pas.

```bash
git pull
```

Si tu as activé le démarrage automatique, relance ensuite la commande `activer` : elle charge la nouvelle version.

## Les vingt premières minutes

1. **Questionnaire guidé** (bouton en haut de Mon profil) : six étapes courtes sur ta recherche, tes chiffres, ton quotidien, tes outils, tes certifications et tes liens. Tu peux t'arrêter et reprendre. Tes réponses vont directement dans ton profil, donc dans tes CV et tes lettres. À la fin, « Refaire mon CV de base » crée le nouveau CV.
2. **Mon plan** : les étapes de ta recherche, datées à rebours de ta disponibilité. Commence par « Poser les bases ».
3. **Réglages > Boîte mail** : crée un mot de passe d'application Google et colle-le toi-même. Crée ensuite deux alertes sur LinkedIn, Indeed et HelloWork : les liens sont sur la même page.
4. **Réglages > Sources d'offres** : ajoute une clé Adzuna (gratuite) et glisse les deux favoris dans la barre de ton navigateur.
5. **Offres** : trie au clavier, puis prépare les dossiers de tes favorites en un clic.

## Les écrans

| Écran | Ce que tu y fais |
| --- | --- |
| **Tableau de bord** | Voir quoi faire maintenant, ton objectif de la semaine, ton taux de réponse. |
| **Mon plan** | Suivre quatre phases, de « Poser les bases » à « Choisir et signer ». Cocher, écarter ou ajouter une étape. |
| **Offres** | Parcourir les offres triées par score, avec le détail des points et ce qui te manque. Ajouter une offre par lien ou par texte. |
| **Entreprises** | Suivre celles qui t'intéressent, noter tes contacts, écrire une candidature spontanée. |
| **Candidatures** | Suivre chaque dossier, de « À préparer » à la décision. Glisse une carte pour changer son statut. |
| **Réponses** | Lire ce que les entreprises ont répondu : entretien, test, refus, proposition. Tu valides le changement de statut. |
| **Agenda** | Voir entretiens et relances, exporter vers Calendrier. |
| **CV et lettres** | Créer, modifier et télécharger tes documents. Trois modèles, édition par champs ou directement en LaTeX. |
| **Entraînement** | Réviser 89 cartes, passer une simulation d'entretien chronométrée, écrire tes histoires, résoudre des exercices SQL et DAX corrigés. |
| **Marché** | Voir ce que demandent les offres trouvées, et quelles compétences t'en ouvriraient le plus. |
| **Mon profil** | La seule source de tes CV et lettres, en français et en anglais. On y trouve aussi tes textes LinkedIn et ton portfolio. |

## Trier vite, préparer d'un coup

Dans **Offres**, une lettre suffit :

| Touche | Effet |
| --- | --- |
| `J` / `K` | offre suivante / précédente |
| `F` | mettre en favorite |
| `M` | masquer |
| `A` | ouvrir l'annonce |

Choisis ensuite « Favorites », puis « Préparer les dossiers » : CV, lettre et message sont faits pour chacune, en deux secondes environ par offre. Ils t'attendent dans Candidatures > À préparer. Rien n'est envoyé.

## Comment ton CV s'adapte

1. L'annonce est lue et comparée à un référentiel de compétences data (Power BI, DAX, dbt, qualité des données…).
2. Le titre reprend l'intitulé du poste. Tes compétences, réalisations et projets sont réordonnés pour mettre en avant ce que l'annonce demande, avec ses mots quand ils désignent la même chose.
3. Le contenu est ajusté pour tenir sur une page, compilé en PDF par LaTeX, puis relu comme le ferait un logiciel de recrutement (ATS) : texte extractible, coordonnées, mots-clés couverts.

**En français par défaut.** CV, lettre et messages sont en français, même quand l'annonce est en anglais. Un bouton Français / Anglais, dans la candidature, change tout le dossier. Pour suivre la langue de chaque annonce, va dans Réglages, « Présentation de tes CV ».

**Rien n'est inventé.** Une compétence absente de ton profil n'entre jamais dans le CV. Elle s'affiche à côté, avec un bouton « Je maîtrise » si tu l'as vraiment.

## Le score

| Critère | Points |
| --- | --- |
| Compétences demandées que tu as | 45 |
| Métier visé | 20 |
| Expérience demandée | 15 |
| Lieu et télétravail | 10 |
| Contrat | 10 |

Une offre senior est plafonnée, même si les compétences correspondent. Une offre reçue par mail l'est aussi tant que son texte complet n'est pas collé.

La date de début ne change pas le score. Elle s'affiche quand l'annonce la donne, tu peux filtrer dessus, et une offre qui commence trop tôt passe après les autres dans le tableau de bord.

## Les offres

| Source | État | Remarque |
| --- | --- | --- |
| Pages carrières de 133 entreprises | active | Lues chez l'employeur. Tu peux en ajouter dans Réglages > Sources d'offres. |
| Arbeitnow, Jobicy | actives | Télétravail et Europe. |
| Tes alertes mail | dès que ta boîte est connectée | LinkedIn, Indeed, HelloWork, Apec, Welcome to the Jungle, France Travail. |
| Adzuna | clé à ajouter | Gratuite sur [developer.adzuna.com](https://developer.adzuna.com/signup). |
| France Travail | accès à demander | L'API est soumise à autorisation, rarement donnée à un particulier. |
| Choisir le service public | désactivée | Fichier de 150 Mo à chaque collecte. |
| LinkedIn, Indeed, Welcome to the Jungle | par le favori | Ces sites interdisent la lecture automatique. Le favori envoie à Tremplin l'annonce que tu regardes. |

**Les alertes mail** : ces sites t'écrivent quand une offre correspond à ta recherche. Tremplin lit ces messages et en tire le poste, l'entreprise, la ville et le lien. L'offre porte alors la mention « Résumé seul ». Ouvre l'annonce, copie son texte, puis clique sur « Coller l'annonce » : le score devient fiable et le CV peut être adapté.

## Postuler sur le site d'une entreprise

1. « Préparer ma candidature » crée le CV et la lettre pour cette offre.
2. « Ouvrir le formulaire » ouvre la page de l'employeur.
3. Le favori **Remplir avec Tremplin** écrit tes coordonnées dans les champs vides. Ajoute ton CV, relis, envoie toi-même.
4. « J'ai postulé » note la date et programme la relance.

Tremplin n'envoie jamais un formulaire à ta place. Si un site bloque le favori, tes réponses se copient une par une depuis le dossier.

Le dossier contient aussi des **messages prêts à relire** pour chaque moment : contacter un recruteur ou une personne de l'équipe, relancer, remercier, proposer des créneaux, demander un délai, négocier, accepter ou décliner.

## Les entreprises sans annonce

Dans **Entreprises**, suis celles où tu aimerais travailler. Pour chacune : sa fiche au registre public, ses offres en cours, tes contacts, un message pour LinkedIn et une candidature spontanée. Tremplin te rappelle quand un échange reste sans suite.

## Préparer les entretiens

- **Cartes** : 89 questions avec des repères de réponse, par thème.
- **Simulation** : une série chronométrée, au choix pour une candidature précise. Tu réponds à voix haute ou par écrit, puis tu notes ta réponse.
- **Histoires** : trois ou quatre situations vécues, écrites en quatre temps (situation, objectif, actions, résultat).
- **SQL** : des exercices corrigés sur une vraie base, sans risque de la casser.
- **DAX** : 13 mesures à écrire sur un petit modèle en étoile, avec la solution et le piège à connaître. Tu compares toi-même, Tremplin n'exécute pas le DAX.

## Te rendre visible

- **Mon profil > Textes LinkedIn** : titre, résumé, expériences et compétences, en français ou en anglais, à la bonne longueur. Tu les copies toi-même.
- **Mon profil > Portfolio** : une page web faite avec ton profil. Ajoute une question, un résultat et une image par projet, puis télécharge la page et suis les étapes pour la publier sur GitHub Pages. Elle ne montre jamais ton téléphone ni ta ville. N'y mets pas la capture d'un rapport client.

## Les réponses par e-mail

Gmail demande un **mot de passe d'application** : active la validation en deux étapes, puis crée-le sur [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords). Colle-le dans Réglages > Boîte mail.

- La boîte est ouverte **en lecture seule** : rien n'est marqué comme lu, déplacé ou supprimé.
- Seuls les messages liés à une candidature sont gardés, sur ton ordinateur.
- Chaque message est rapproché d'une candidature, puis classé : accusé de réception, refus, entretien, test, proposition, demande d'infos.
- Le statut change après ton accord, sauf si tu actives « Mettre à jour les statuts sans me demander ».
- Aucun e-mail ne part avant « Envoyer maintenant ».

Pas de boîte connectée ? Colle la réponse dans l'écran Réponses, elle est classée de la même façon.

## Les notifications

Réponse reçue, offre au-dessus de ton seuil, relance à faire, entretien demain. Au choix : dans l'application, sur l'ordinateur, sur Discord (donc sur ton téléphone), ou en résumé chaque matin par e-mail. Tremplin doit tourner pour te prévenir ; la page peut être fermée.

## L'IA, si tu veux

Tout fonctionne sans IA. Pour des reformulations plus fines, deux choix dans Réglages > IA :

- **Claude Code**, avec l'abonnement déjà connecté dans ton terminal.
- **L'API Claude**, facturée à l'usage. Colle une clé dans les réglages, ou connecte-toi :

```bash
ant auth login   # ou définis ANTHROPIC_API_KEY ; outil ant : https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

Ton profil et l'annonce sont alors envoyés à Claude, qui conserve les échanges 30 jours avec ce modèle. Chaque phrase proposée est vérifiée : si elle cite un outil ou un chiffre absent de ton profil, elle est écartée.

## Tes données

- Tout est dans `donnees/` : la base `tremplin.db`, les PDF et leurs sources `.tex`, une copie de la base par jour dans `sauvegardes/`.
- Les mots de passe et les clés sont dans le Trousseau de macOS ou le Gestionnaire d'identification de Windows, jamais dans un fichier.
- L'application n'écoute que sur ton ordinateur et refuse les requêtes venues d'autres sites.

**Restaurer une sauvegarde** : arrête Tremplin, supprime `donnees/tremplin.db`, `donnees/tremplin.db-wal` et `donnees/tremplin.db-shm`, puis décompresse l'archive dans `donnees/`. Elle contient la base, tes documents et les images de ton portfolio.

**Partager ta version du code** : `donnees/` et `seed/profil.json` sont exclus par `.gitignore`. Tes candidatures, tes documents et tes coordonnées restent donc chez toi.

## Le modèle Power BI

Réglages > Données > « Modèle Power BI » télécharge tes candidatures et les offres en étoile (faits, dimensions, table de dates), avec les mesures DAX prêtes à coller. De quoi construire un tableau de bord de ta propre recherche et le montrer en entretien.

## Sous le capot

- **Serveur** : Python, FastAPI, SQLAlchemy, SQLite, APScheduler.
- **Interface** : React, TypeScript, Vite.
- **LaTeX** : [Tectonic](https://tectonic-typesetting.github.io), installé dans `outils/`.

```text
app/          serveur : collecte, score, suivi, plan, questionnaire, entretiens, notifications
  api/        routes appelées par l'interface
  cv/         adaptation, modèles LaTeX, analyse ATS, lettres, messages
  sources/    lecture des offres
  courriel/   lecture, classement et envoi des e-mails, alertes emploi
  vitrine/    textes LinkedIn et portfolio
frontend/     interface
seed/         ton profil de départ, entreprises suivies, questions d'entretien, communes
tests/        tests automatiques
windows/      installation et lancement sous Windows
donnees/      tes données
```

Lancer les tests :

```bash
uv run pytest
```

À chaque envoi sur GitHub, Tremplin est aussi installé et essayé sur un Windows et un Mac neufs (`.github/workflows/essais.yml`).

Essayer une modification sans toucher à tes données : `TREMPLIN_DONNEES` choisit un autre dossier, `TREMPLIN_PORT` un autre port, `TREMPLIN_INTERFACE` une autre version compilée de l'interface.

Après une modification de l'interface, le lanceur la reconstruit. À la main :

```bash
cd frontend && npm ci && npm run build
```

## Si quelque chose coince

| Problème | Solution |
| --- | --- |
| Le système bloque le lanceur | Ça arrive avec le ZIP téléchargé depuis GitHub. Récupère plutôt le projet avec `git clone`. |
| `winget` est introuvable (Windows) | Installe « Programme d'installation d'application » depuis le Microsoft Store. |
| La page ne s'ouvre pas | Relance Tremplin. Les erreurs sont dans `donnees/journaux/tremplin.log`. |
| « Le moteur LaTeX est absent » | Ferme Tremplin, puis rouvre-le : il l'installe tout seul. Il faut Internet cette fois-là, plus ensuite. |
| Gmail refuse la connexion | Il faut le mot de passe d'application de 16 lettres, pas ton mot de passe habituel. |
| Pas de notification sur l'ordinateur | Sur Mac, autorise « Éditeur de script » dans Réglages Système > Notifications. Sur Windows, autorise « Windows PowerShell » dans Paramètres > Système > Notifications. |
| Aucune offre n'arrive de tes alertes | Vérifie que l'alerte part bien vers l'adresse connectée à Tremplin, puis Réponses > Relever maintenant. |
| Une source est en erreur | Réglages > Sources d'offres > Dernière collecte donne la raison. Les autres continuent. |
| Le port 8420 est pris | Sur Mac : `TREMPLIN_PORT=8500 ./Tremplin.command`. Sur Windows : `$env:TREMPLIN_PORT=8500; .\Tremplin.bat` |

## Licence

Code sous licence [MIT](LICENSE) : tu peux l'utiliser, le modifier et le partager.

- **Polices du portfolio** : elles gardent leur propre licence, jointe dans [`app/vitrine/`](app/vitrine).
- **Liste des communes** : [API Découpage administratif](https://geo.api.gouv.fr), relevé de décembre 2026.
- **Offres d'emploi** : elles appartiennent à leurs auteurs et ne sont pas dans ce dépôt. Chaque copie de Tremplin va chercher les siennes.
