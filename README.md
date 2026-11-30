# Zitouna Coop : de l'entrepot au lakehouse (sujet 9)

Projet de fin de semestre - Mastere Professionnel 2e annee. Binome : Souleimen Belhadj, Zied Brahmi.

Chaine complete sur les donnees d'une huilerie cooperative de la region de Sfax :
data warehouse (DuckDB) -> data lake (Parquet) -> data lakehouse (Delta Lake).

## Installation

Python 3.10 ou plus. Aucun serveur, aucun service payant.

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Le dossier `donnees/` contient les six fichiers de l'archive, **sans modification** (toute correction est faite dans le code).

## Lancement

Depuis la racine du projet, tout d'un coup (repart de zero, s'arrete a la premiere erreur) :

```bash
python lancer_tout.py
```

ou script par script, dans cet ordre :

| Phase | Commande | Contenu |
| --- | --- | --- |
| 0 | `python 00_explorer_sources.py` | structure et audit des 6 fichiers, comptage des defauts |
| 1 | `python phase1_warehouse/01_staging.py` | extraction brute dans `staging` |
| 1 | `python phase1_warehouse/02_qualite_nettoyage.py` | controle qualite avant/apres, nettoyage |
| 1 | `python phase1_warehouse/03_etoile.py` | schema en etoile (`dw`) |
| 1 | `python phase1_warehouse/04_requetes_bi.py` | 3 requetes BI (questions 1, 2, 3) |
| 2 | `python phase2_lake/01_zone_raw.py` | zone raw `source/table/date_ingestion=...` (2 lots) |
| 2 | `python phase2_lake/02_schema_on_read.py` | lecture CSV, JSON (champ imbrique), logs (regexp_extract) |
| 2 | `python phase2_lake/03_parquet.py` | conversion des apports en Parquet |
| 2 | `python phase2_lake/04_analyse_croisee.py` | croisement CSV x JSON, question 4 (logs) |
| 2 | `python phase2_lake/05_limites.py` | 3 limites : doublons, pas d'UPDATE, pas d'historique |
| 3 | `python phase3_lakehouse/01_bronze.py` ... `08_bonus.py` | bronze, silver, MERGE, UPDATE, time travel, effacement + VACUUM, gold, bonus |
| 3 | `python phase3_lakehouse/07_gold.py` | tables gold, analyses pandas (tables `gold_temperature_acidite` et `gold_livraisons_hebdo`), rapport HTML `rapport_gold.html` et export `tableau_de_bord/gold.duckdb` / `tableau_de_bord/gold.sqlite` pour la BI (voir ci-dessous) |

Les scripts de la phase 3 doivent etre lances dans l'ordre : chacun relit les tables Delta produites par le precedent.

## Analyses pandas et rapport HTML

`phase3_lakehouse/07_gold.py` construit les trois tables gold, puis fait des analyses avec pandas a partir des tables silver (apres MERGE et anonymisation) :

- temperature de malaxage et acidite : correlations de Pearson et de Spearman, pente de la regression, temperature a laquelle le seuil extra vierge est atteint, acidite moyenne et part extra vierge par classe de temperature (resultat ecrit dans une 4e table gold, `gold_temperature_acidite`) ;
- rendement selon l'irrigation et selon la tranche d'age des oliviers ;
- livraisons et tonnes par semaine ;
- lots atypiques (rendement a plus de 2 ecarts-types de la moyenne).

Les resultats sont affiches dans la console et repris dans `rapport_gold.html`, genere a la racine du projet : indicateurs cles, six graphiques, trois tables gold et analyses pandas.

Graphiques du rapport (dessines en SVG directement dans le fichier, sans bibliotheque externe ni connexion internet ; ils suivent le mode clair ou sombre du navigateur) :

- rendement par delegation et par variete (nuage de points, axe non tronque) ;
- part d'huile extra vierge par mois, avec la moyenne de la saison ;
- temperature de malaxage et acidite (un point par lot, droite de regression, seuil de 0,8 %) ;
- heures d'arret par cause et par machine ;
- tonnes d'olives livrees par semaine.

Survoler un point ou une barre affiche sa valeur exacte. Le fichier est autonome (aucune dependance externe) : il s'ouvre par double-clic dans un navigateur. Il est regenere a chaque execution de `07_gold.py`. Pandas est ajoute a `requirements.txt`.

**Ouvrir le rapport dans le navigateur** (apres avoir lance `07_gold.py`) :

```bash
python -m webbrowser rapport_gold.html
```

## Tableau de bord Metabase ou Superset

Tout ce qui concerne le tableau de bord est regroupe dans le dossier `tableau_de_bord/` : les exports de donnees, les cartes, le script de creation, l'apercu et les fichiers de Metabase (`metabase.jar`, `metabase.db.*`, `plugins/`).

`07_gold.py` exporte les cinq tables gold (`gold_rendement`, `gold_qualite_huile`, `gold_arrets_machines`, `gold_temperature_acidite`, `gold_livraisons_hebdo`) dans deux fichiers de ce dossier :

- `tableau_de_bord/gold.sqlite` : lisible par Metabase sans pilote supplementaire ;
- `tableau_de_bord/gold.duckdb` : lisible par Superset (paquet `duckdb-engine`).

Les outils BI ne lisent que cette couche gold, jamais le bronze ni le silver. Les 15 cartes (6 indicateurs, 9 graphiques ou tableaux ; le detail des arrets occupe toute la largeur en bas de page), avec leur requete SQL, sont dans `tableau_de_bord/cartes.md` (genere par `tableau_de_bord/cartes.py`, qui contient aussi leur position sur la page). Les requetes ont ete verifiees sur SQLite, mais l'installation de Metabase et de Superset n'a pas pu etre testee : verifier les versions et les pilotes.

`tableau_de_bord/apercu_tableau_de_bord.html` est un apercu autonome du tableau de bord (valeurs de la saison integrees, filtres Variete et Delegation) : il s'ouvre dans un navigateur, sans Metabase, pour montrer le resultat attendu. Ce n'est pas un export de Metabase.

### Metabase

1. Lancer `python phase3_lakehouse/07_gold.py` pour produire `tableau_de_bord/gold.sqlite`.
2. Telecharger Metabase Open Source (fichier `metabase.jar`, https://www.metabase.com/start/oss/) **dans le dossier `tableau_de_bord/`**, installer le Java demande par la documentation, puis lancer Metabase depuis ce dossier :

```bash
cd tableau_de_bord
Start-Process java -ArgumentList '-jar "metabase.jar"'
cd ..
```

Metabase cree ses propres fichiers (`metabase.db.mv.db`, `metabase.db.trace.db`, dossier `plugins/`) dans le dossier ou il est lance : en le lancant depuis `tableau_de_bord/`, ils restent rangés avec le reste.

3. Ouvrir http://localhost:3000 et creer le compte administrateur.
4. Creer le tableau de bord, de l'une des deux facons :

**a) Automatiquement** (API de Metabase, Python standard, aucune dependance) :

Les identifiants Metabase ne se passent pas en parametre : le script les lit dans les variables d'environnement `METABASE_USER` et `METABASE_PASSWORD` (declarees dans `common.py`, qui lit aussi `METABASE_URL`, facultative, `http://localhost:3000` par defaut). Les definir avant de lancer, puis **ouvrir un nouveau terminal** si on les a enregistrees durablement :

```bash
# Linux / macOS (session courante)
export METABASE_USER="vous@exemple.com"
export METABASE_PASSWORD="MOT_DE_PASSE"
```

```powershell
# Windows PowerShell (session courante)
$env:METABASE_USER = "vous@exemple.com"
$env:METABASE_PASSWORD = "MOT_DE_PASSE"

# Windows : enregistrement durable pour l'utilisateur (nouveau terminal necessaire)
setx METABASE_USER "vous@exemple.com"
setx METABASE_PASSWORD "MOT_DE_PASSE"
```

Puis, depuis la racine du projet :

```bash
python tableau_de_bord/creer_dashboard_metabase.py
```

Le script cree la source de donnees `Zitouna gold`, la collection `Zitouna Coop`, les 15 cartes et le tableau de bord avec les filtres Variete et Delegation (listes deroulantes alimentees par les valeurs reelles de `gold_rendement`), puis affiche son adresse. Il attend la fin de la synchronisation de la base avant de relier les filtres aux colonnes. La reanalyse des valeurs des champs est facultative : si Metabase la refuse (erreur 500), le script affiche un avertissement et continue ; si une liste reste vide, appliquer l'etape 5 de la procedure manuelle ci-dessous (Liste de valeurs, puis Reanalyser les valeurs). Le script peut etre relance sans erreur : si le tableau de bord existe deja, il affiche son adresse et ne modifie rien ; avec `--remplacer`, l'ancien tableau de bord et ses cartes sont archives (recuperables dans la corbeille de Metabase) puis recrees :

```bash
python tableau_de_bord/creer_dashboard_metabase.py --remplacer
``` 
Si Metabase tourne dans Docker, ajouter `--db /chemin/de/gold.sqlite/dans/le/conteneur` (le fichier doit etre monte dans le conteneur).

**b) A la main** :

1. Parametres d'administration > Bases de donnees > Ajouter une base > SQLite, nom de fichier = chemin complet de `tableau_de_bord/gold.sqlite`.
2. Nouveau > Requete SQL, choisir cette base, coller la requete d'une carte de `tableau_de_bord/cartes.md`, choisir la visualisation indiquee, Enregistrer.
3. Nouveau > Tableau de bord, ajouter les cartes (grille de 24 colonnes ; positions dans `cartes.md`).
4. Pour les filtres (listes deroulantes) : dans l'editeur SQL des cartes qui contiennent `{{variete}}` ou `{{delegation}}` (cartes 1 a 3 et 7), ouvrir le panneau des variables et regler chacune sur le type **Filtre de champ**, champ `gold_rendement > variete` (ou `delegation`), type de widget « Texte ou Egal a ». Un type « Texte » donnerait une simple zone de saisie, sans liste.
5. Administration > Modele de donnees (ou Table Metadata) > `gold_rendement` > `variete`, puis `delegation` : regler « Afficher les valeurs » sur **Liste de valeurs** (au besoin, « Reanalyser les valeurs »). Sinon la liste reste vide.
6. Modifier le tableau de bord > Ajouter un filtre > Texte ou Egal a, nommer `Variete` puis `Delegation`, et relier chaque filtre a la variable correspondante des cartes concernees.

Apres une nouvelle execution de `07_gold.py`, les cartes lisent les nouvelles valeurs au rafraichissement ; si une table change de colonnes, lancer Administration > Bases de donnees > Synchroniser.

### Mise a jour

Fermer l'outil BI (ou au moins la connexion au fichier) avant de relancer `07_gold.py` : le script recree `tableau_de_bord/gold.duckdb` et `tableau_de_bord/gold.sqlite`, et un fichier ouvert peut etre verrouille, surtout sous Windows.

## Fichiers generes (non inclus dans le rendu)

`warehouse.duckdb`, `lake/`, `lakehouse/`, `rapport_gold.html`, `tableau_de_bord/gold.duckdb` et `tableau_de_bord/gold.sqlite`. Ils sont recrees a chaque lancement.

Fichiers de Metabase (non inclus dans le rendu, crees dans `tableau_de_bord/` quand on le lance depuis ce dossier) : `metabase.jar` (telecharge), `metabase.db.mv.db`, `metabase.db.trace.db`, `plugins/`. Ils ne sont pas effaces par les scripts ; ne pas les supprimer si vous voulez garder vos tableaux de bord Metabase.

## Choix principaux

- **Doublons** : un seul enregistrement par `apport_id` (les 12 doublons sont des copies exactes).
- **Quintaux** : poids converti en kg (x 100) ; `poids_kg` est la seule unite apres nettoyage.
- **Temperatures impossibles** (-999, 300) : mises a NULL, le lot est conserve (litres et acidite restent valides).
- **Acidite vide** : laissee NULL (jamais inventee), completee par MERGE avec le lot du laboratoire.
- **Delegations** : casse et espaces normalises (`norm_deleg`).
- **Rendement** : litres du lot repartis entre ses apports au prorata du poids ; un lot ne contient qu'une variete.
- **Effacement** : nom supprime (DELETE), apports/parcelles anonymises (`ANONYME`), puis VACUUM.
