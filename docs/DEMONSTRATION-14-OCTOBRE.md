# DressMe BO6 — préparation du suivi du mercredi 14 octobre 2026

> Mise à jour des exemples : ouvrir maintenant les plans nommés **Présentation
> à Paris — style classique**, **Dîner d’anniversaire — Tunis**, **Semaine active
> — campus et bureau** et **Week-end à Lyon — valise Plan B**. Ils utilisent
> le nouveau catalogue de 24 vêtements et 35 combinaisons, avec photos produits.
> La météo froide de ce nouveau voyage est 14 °C, et non 8 °C. Lire sa liste et
> ses nombres de pièces propres ; les chiffres 3/6 ci-dessous concernent la
> démonstration originale conservée. Voir [les nouveaux exemples](EXEMPLES-PHOTOS-CLAIRES.md).

## Objectif de la présentation

Présenter une V1 fonctionnelle du Life & Style Planner, expliquer où intervient
le deep learning et montrer des preuves sans prétendre que tout le projet du
groupe est terminé. Les vêtements et les tenues candidates sont fournis à BO6 ;
la reconnaissance BO1 et la génération de tenues BO2 restent aux autres membres.

Lire d'abord cette fiche, puis ouvrir l'application. Prévoir 10 minutes de
présentation et 5 minutes de questions. La version courte consiste à montrer
l'événement, la Valise Plan B et les preuves techniques en 5 minutes.

## Ce qui est préparé sur ce PC

Le script `scripts/prepare_professor_demo.py` crée quatre nouvelles demandes
datées des 14, 15 et 16 octobre. Il les exécute séquentiellement avec les vrais
services. Le rapport `artifacts/demo-14-octobre/verification.json` donne leur état,
leurs identifiants et les latences mesurées. Seul `status: passed` signifie que
les quatre demandes ont passé ses contrôles. Ne pas confondre avec les tests
unitaires, qui utilisent aussi des fixtures et des services simulés.

Chaque demande réussie possède sa requête, son résultat JSON, son export et une
copie HTML imprimable dans ce même dossier. Les rapports historiques du
11 octobre restent conservés. La lecture API de la sauvegarde est contrôlée ;
ce script ne redémarre pas PostgreSQL et ne mesure pas une persistance après
redémarrage du conteneur. Les redémarrages du backend ont été vérifiés auparavant.

Les titres commencent par « Suivi 14 octobre — Cours ». Dans l'historique,
les nouveaux résultats apparaissent du plus récent au plus ancien : Plan B,
valise classique, semaine, événement, si aucune autre demande n'a été créée.
L'ouverture d'une entrée restaure son mode et sa garde-robe. Les identifiants
exacts figurent dans le rapport, pour éviter toute confusion.

## 30 minutes avant ton passage

Brancher le PC au secteur. Ouvrir Docker Desktop et attendre qu'il soit prêt.
Depuis PowerShell :

```powershell
cd C:\Users\Lenovo\Documents\DressMeAI
docker compose up -d
docker compose ps
.\scripts\start-backend.ps1
```

Laisser ce terminal ouvert. Dans un deuxième PowerShell :

```powershell
cd C:\Users\Lenovo\Documents\DressMeAI
.\scripts\start-frontend.ps1 -Port 8543
```

Dans un troisième PowerShell :

```powershell
cd C:\Users\Lenovo\Documents\DressMeAI
Invoke-RestMethod http://localhost:8000/health
Invoke-RestMethod http://localhost:8000/db-health
```

Attendre `healthy`, `executor: n8n`, `ai_enabled: True` et la base connectée.
Ouvrir http://localhost:8543/planner. Si la page était ouverte pendant l'arrêt
des services, cliquer « Réessayer la connexion » ou recharger la page.
Ne pas démarrer un deuxième backend si le premier fonctionne déjà.

Ouvrir chaque résultat préparé une fois pour charger ses images. Si tu veux
montrer une exécution en direct, la lancer avant le début de ton passage ; sur
ce PC les essais historiques ont pris environ trois à sept minutes par demande.
Montrer les résultats déjà enregistrés pendant le calcul. Ne pas lancer plusieurs
calculs simultanément et ne pas réinstaller les modèles juste avant le suivi.

## Scénario à répéter ce soir

### Résultats vérifiés le 13 octobre avec les vrais services

Les quatre contrôles stricts ont réussi sans secours ni réponse invalide des
agents. TypeScript et le build ont réussi ; les 126 tests Python ont passé en
31,84 secondes. Les huit photos produits ont répondu HTTP 200. La checklist
de la valise classique a été cochée dans React, puis confirmée après rechargement
et lecture côté serveur : le haut jaune est déjà préparé.

| Parcours | Durée de cet essai | Résultat |
|---|---:|---|
| Événement | 247,847 s, environ 4 min 08 | Trois propositions, solution optimale |
| Semaine | 230,081 s, environ 3 min 50 | Trois bases distinctes, aucune répétition, solution optimale |
| Valise classique | 220,813 s, environ 3 min 41 | Trois pièces pour trois activités, solution optimale |
| Valise Plan B | 289,971 s, environ 4 min 50 | Six pièces, neuf couples couverts sur neuf, solution optimale |

Ces durées sont quatre observations, pas des moyennes. Le comparateur Plan B
donne trois pièces et six couples couverts pour le scénario principal seul.
Tous les résultats ont été relus via l'API, et leurs exports et fiches imprimables
ont répondu correctement. Cela ne certifie pas un redémarrage de PostgreSQL.

Identifiants exacts :

- Événement : `b69f048e-acdb-408c-83ba-aa4153d7adb4`.
- Semaine : `9473383b-f528-4213-8f13-15ccbe8645b7`.
- Valise classique : `9ef05cd6-2964-4a1e-9c5e-54851cdfde69`.
- Valise Plan B : `17ffbc36-099c-4177-82a0-38497ce6e218`.

Preuve complète : [rapport de vérification](../artifacts/demo-14-octobre/verification.json).
Les captures et fichiers de secours sont dans ce même dossier. Les copies HTML
peuvent nécessiter le service local ou les sites d'images pour leurs photos :
utiliser aussi les captures PNG en cas d'arrêt des services.

### 1. Événement — 1 minute

Ouvrir le résultat événement préparé avec le catalogue « Photos de produits
annotées ». Demande : cours à Tunis le 14 octobre, à l'intérieur, styles
décontracté et minimaliste, aucune exclusion. Météo manuelle : 22 °C,
pluie 10 %, vent 10 km/h.

Montrer les propositions, les vraies photos et « Pourquoi cette tenue ? ».
Montrer aussi la provenance de la météo et les références des conseils.

À dire : « Pour un événement, je filtre d'abord les tenues incompatibles avec
les contraintes. Je classe ensuite les candidates avec une baseline explicite :
35 % occasion, 30 % météo, 20 % préférences et 15 % similarité visuelle CLIP.
Le score n'est pas une probabilité de satisfaction. La météo est manuelle ici
pour rendre la démonstration reproductible ; Open-Meteo est intégré pour les
prévisions disponibles. »

Facultatif : sélectionner une autre proposition, attendre la confirmation,
puis recharger pour montrer sa conservation. Cela modifie réellement le choix
enregistré. Ne pas insister s'il n'y a pas d'alternative.

### 2. Semaine — 1 minute

Ouvrir la semaine préparée : cours le 14, travail le 15, dîner le 16 octobre,
Tunis, activités intérieures et même météo manuelle. Montrer le calendrier et
les indicateurs de variété. Le résultat dépend des candidats admissibles ; ne
pas promettre un nombre de bases distinctes avant de lire le résultat.

À dire : « Le planning accepte sept jours et deux activités par jour. Le
solveur maximise les scores tout en pénalisant de 15 points la réutilisation
d'une combinaison principale. Changer seulement le sac ne suffit pas à faire
croire qu'une tenue est nouvelle. L'utilisateur peut conserver le dernier mot
avec une sélection manuelle. »

### 3. Valise classique — 1 minute

Ouvrir la valise produits des trois activités, limite de cinq pièces. Montrer
la liste unique à emporter et les tenues qui couvrent toutes les activités.
Lire le nombre réel de pièces affiché, sans le déduire des tests anciens.
Cocher une pièce dans la checklist de la valise, attendre la confirmation,
recharger : la case doit rester cochée. Ne pas confondre cette case avec les
cases d'exclusion du formulaire.

À dire : « La valise minimise d'abord les pièces distinctes, puis maximise
les scores à nombre de pièces fixé. Les chaussures et accessoires comptent.
Les mêmes vêtements peuvent servir plusieurs fois. La checklist est enregistrée
séparément et ne change pas l'optimalité du calcul. »

### 4. Valise Plan B — 2 minutes, le point créatif

Ouvrir le nouveau Plan B avec « Démonstration originale », trois activités
intérieures, limite de six pièces. Les paramètres sont :

| Scénario | Température | Pluie | Vent |
|---|---:|---:|---:|
| Principal | 22 °C | 10 % | 10 km/h |
| Temps plus froid, simulation | 8 °C | 0 % | 20 km/h |
| Temps pluvieux, simulation | 20 °C | 80 % | 25 km/h |

Montrer les deux cartes de comparaison et les neuf couples activité/scénario.
Le test historique a obtenu trois pièces couvrant six couples pour la valise
principale, contre six pièces couvrant les neuf pour la valise commune.
Lire le résultat du nouvel essai avant de reprendre ces chiffres.

À dire : « Mon extension est une planification robuste sur trois scénarios
finis : je prépare une seule valise avant le départ, puis je peux choisir une
tenue adaptée au scénario observé. Chaque choix utilise uniquement les pièces
de cette valise. Les deux alternatives sont des simulations manuelles, sans
probabilité de réalisation et sans promesse de couverture de toutes les météos. »

Montrer une tenue de secours. Si tu changes sa sélection, le choix est
sauvegardé et le résultat devient réalisable avec sélection manuelle : ne plus
annoncer que ce choix manuel est optimal. La comparaison initiale reste conservée.
Les photos du catalogue original sont des illustrations à vérifier ; c'est le
catalogue produits montré auparavant qui sert à démontrer les photos réelles.

### 5. Une impossibilité bien traitée — 1 minute

Option rapide : ouvrir le Plan B historique impossible du 11 octobre, identifiable
avec la limite de cinq pièces. Dire explicitement qu'il s'agit d'un essai enregistré.
Son identifiant est `d8aa439a-e4af-4b32-9561-603adb0e5912` et son rapport est
`artifacts/plan_b_cap_failure_11_octobre.json`. L'export direct est accessible à
http://localhost:8000/api/planner/jobs/d8aa439a-e4af-4b32-9561-603adb0e5912/export.
Il peut sortir des huit entrées visibles de l'historique si de nouveaux plans sont créés.

Option à préparer avant le passage : depuis le nouveau Plan B, « Modifier ce
plan », passer la limite à cinq et lancer la nouvelle version. Attendre plusieurs
minutes. L'original doit rester intact. Le diagnostic doit indiquer que six pièces
sont nécessaires dans cet exemple. Appliquer la suggestion prépare un formulaire
de nouvelle version ; cela ne lance pas automatiquement le calcul.

À dire : « Une demande peut être impossible. Je ne fournis alors pas une
valise partielle comme si tout le voyage était couvert. Le diagnostic vérifie
une modification des contraintes avant de la proposer. »

Autre test, seulement si tu as le temps : activité à l'extérieur avec la
simulation pluvieuse à 80 %. Aucun candidat de la démo n'est annoté imperméable :
le système doit signaler ce blocage. Ne pas utiliser ce test comme démonstration
principale réussie et ne pas présenter les plages thermiques comme des garanties.

### 6. Où intervient le deep learning ? — 2 minutes

Développer « Preuves techniques de ce plan » et une section « Les conseils
utilisés ». Ouvrir éventuellement http://localhost:5678 pour montrer le workflow
et ses exécutions si tu as déjà accès à l'interface n8n. Ne pas réimporter le
workflow à chaque lancement.

À dire : « J'utilise trois modèles préentraînés. multilingual-e5-small encode
les fiches et les questions en 384 dimensions pour la recherche dans Qdrant.
CLIP encode les photos et les descriptions en 512 dimensions pour la contribution
visuelle. qwen2.5:3b, exécuté localement dans Ollama, pilote les outils autorisés
et explique les résultats. Les vecteurs E5 et CLIP restent séparés. Le classement,
les contraintes et l'optimisation sont calculés par Python et CP-SAT. »

« n8n organise deux agents internes à BO6 : Contexte pour météo/RAG,
Planification pour les outils de classement et d'optimisation. Les boucles
d'agents s'exécutent dans FastAPI. Leurs réponses JSON sont validées et leurs
outils limités. Je conserve leurs décisions et leurs erreurs pour vérifier
ce qui s'est réellement passé. »

### 7. Résultats et limites — 1 minute

À dire : « La vérification du 13 octobre a donné 126 tests Python réussis,
plus TypeScript et le build frontend. Ces tests ne remplacent pas les essais
avec les modèles réels : le rapport de démonstration donne ces essais séparément.
Sur vingt requêtes RAG de démonstration, le Recall@5 est de 97,5 % avec fenêtres
et 100 % avec paragraphes. Les annotations demandent encore une relecture. »

« J'ai aussi testé CLIP sans fine-tuning sur 58 photos de produits et
64 recadrages Fashionpedia : 93,10 % et 56,25 % de bonne catégorie en premier.
Les catégories et échantillons diffèrent ; ce n'est pas un benchmark général
de recommandation ni un détecteur de vêtements. »

Terminer avec tes prochaines priorités : validation humaine des données,
intégration des fournisseurs BO1/BO2, évaluation indépendante plus large et
réduction de la latence. Le fine-tuning n'a pas encore été réalisé.

## Questions probables du professeur

**Qu'as-tu entraîné ?** Aucun modèle pour cette V1. J'ai intégré et évalué des
modèles préentraînés. Le classement pondéré est une baseline définie explicitement.

**Pourquoi pas seulement un LLM ?** Il peut produire des réponses qui semblent
plausibles sans respecter toutes les contraintes. Les fonctions et le solveur
vérifient les identifiants, exclusions, activités couvertes et limites de pièces.

**Pourquoi RAG et pas fine-tuning ?** Les fiches métier sont petites et modifiables.
Le RAG permet de retrouver et afficher les sources utilisées. Le fine-tuning
nécessiterait un objectif précis et des données d'entraînement et d'évaluation.

**CLIP prouve-t-il la compatibilité d'une tenue ?** Non. Il compare une photo à
une description. Sa contribution visuelle est limitée ; la compatibilité des
combinaisons candidates est pour l'instant définie manuellement.

**Pourquoi ces poids ?** C'est une première baseline documentée, pas des poids
appris. Une évaluation humaine plus large permettra de les ajuster sans réutiliser
les mêmes exemples comme test indépendant.

**Le 100 % RAG est-il fiable ?** Il décrit vingt requêtes synthétiques sur vingt
fiches courtes. Les annotations sont en attente de relecture humaine. Il ne
mesure pas toutes les questions possibles ni la qualité entière des réponses.

**Quel est l'intérêt de CP-SAT ?** Il modélise les choix discrets de tenues et
de pièces. Il peut prouver une solution optimale ou une impossibilité dans
les contraintes et candidats définis, et distingue les résultats indéterminés.

**Plan B donne-t-il une probabilité de réussite ?** Non. Il couvre les scénarios
saisis. Les scénarios ont le même poids pour départager les scores, sans
probabilité météo. Une future intégration de prévisions d'ensemble demanderait
une validation supplémentaire.

**Où sont les autres BO ?** La démo utilise deux catalogues de remplacement.
Un contrat de réception garde-robe/tenues existe, mais les services réels des
autres membres ne sont pas encore branchés. Mon périmètre reste BO6.

**Pourquoi est-ce lent ?** Les modèles s'exécutent sur ce PC et l'agent fait
plusieurs appels. Les latences affichées sont mesurées, sans annoncer une
moyenne sur un seul essai. Les résultats enregistrés permettent une démo courte.

## Commandes supplémentaires, seulement si nécessaire

Rejouer tous les contrôles métier :

```powershell
cd C:\Users\Lenovo\Documents\DressMeAI
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run build
```

Préparer une nouvelle série de quatre demandes réelles, dans un autre dossier
pour préserver les preuves de cette préparation :

```powershell
.\.venv\Scripts\python.exe -m scripts.prepare_professor_demo --date 2026-10-14 --output-dir artifacts/demo-14-octobre-repetition
```

Cette commande nécessite tous les services, peut durer plus de quinze minutes
et crée quatre plans. Elle ne doit pas être lancée juste avant ton passage.

## Consignes finales

1. Relire les chiffres dans le rapport final avant de les annoncer. `failed`
   signifie qu'un contrôle a échoué : ne pas appeler cela une validation réussie.
2. Garder les terminaux frontend/backend ouverts et Docker en fonctionnement.
3. Ne pas utiliser `-DevelopmentOnly` pour prétendre montrer n8n ou les modèles.
4. Identifier météo manuelle, simulations et données de démonstration.
5. Ne pas annoncer de fine-tuning, de détecteur, de compatibilité apprise, de
   connexion effective aux autres BO ou de résultats généraux non mesurés.
6. Si un service s'arrête, montrer les copies HTML/JSON enregistrées et dire
   clairement qu'il s'agit de résultats antérieurs, pas d'un calcul en direct.
7. Ne pas supprimer les caches sur F:, `.env` ou les volumes Docker. Ne jamais
   lancer `docker compose down -v` pour résoudre un problème de présentation.
8. Ne pas partager les secrets. Les exports et les licences des photos doivent
   être relus avant redistribution. Les changements du projet restent locaux.
