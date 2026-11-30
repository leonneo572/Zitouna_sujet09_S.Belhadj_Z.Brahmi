"""Definition des cartes du tableau de bord : titre, type, requete SQL, position.
Une seule source : cartes.md est genere ici (python tableau_de_bord/cartes.py) et creer_dashboard_metabase.py la lit.

Les requetes fonctionnent telles quelles sur gold.sqlite (Metabase) et gold.duckdb (Superset).
Les blocs [[ ... ]] sont la syntaxe Metabase d'un filtre de champ optionnel ({{variete}} est remplace par
gold_rendement.variete = '...' quand une valeur est choisie) ; dans Superset, retirer ces blocs et utiliser
les filtres natifs du tableau de bord.
"""
from pathlib import Path
import re

# Filtres du tableau de bord : variable Metabase -> (libelle, colonne de gold_rendement).
# Ce sont des "filtres de champ" Metabase : le filtre est relie a une colonne et affiche une LISTE DEROULANTE
# des valeurs reelles (une variable de type texte n'afficherait qu'un champ de saisie vide).
FILTRES = {"variete": "Variété", "delegation": "Délégation"}
COLONNE_FILTRE = {"variete": "variete", "delegation": "delegation"}
TABLE_FILTRES = "gold_rendement"      # les cartes filtrables lisent toutes cette table

F_VD = "WHERE 1 = 1 [[AND {{variete}}]] [[AND {{delegation}}]]"
F_V = "WHERE 1 = 1 [[AND {{variete}}]]"

# (colonne, ligne, largeur, hauteur) sur une grille de 24 colonnes
CARTES = [
    # ---- indicateurs
    dict(id="k_tonnes", titre="Olives collectées (t)", type="scalar", pos=(0, 0, 4, 3), filtres=["variete", "delegation"],
         table="gold_rendement", sql=f"SELECT ROUND(SUM(tonnes_olives), 1) AS tonnes FROM gold_rendement {F_VD}"),
    dict(id="k_litres", titre="Huile produite (L)", type="scalar", pos=(4, 0, 4, 3), filtres=["variete", "delegation"],
         table="gold_rendement", sql=f"SELECT ROUND(SUM(litres_huile), 0) AS litres FROM gold_rendement {F_VD}"),
    dict(id="k_rend", titre="Rendement moyen (L/t)", type="scalar", pos=(8, 0, 4, 3), filtres=["variete", "delegation"],
         table="gold_rendement",
         sql=f"SELECT ROUND(SUM(litres_huile) / SUM(tonnes_olives), 1) AS rendement FROM gold_rendement {F_VD}"),
    dict(id="k_extra", titre="Huile extra vierge (% des litres)", type="scalar", pos=(12, 0, 4, 3), filtres=[],
         table="gold_qualite_huile",
         sql="SELECT part_extra_vierge_pct FROM gold_qualite_huile WHERE mois = 'SAISON'"),
    dict(id="k_heures", titre="Heures d'arrêt", type="scalar", pos=(16, 0, 4, 3), filtres=[], table="gold_arrets_machines",
         sql="SELECT ROUND(SUM(heures_arret), 2) AS heures FROM gold_arrets_machines"),
    dict(id="k_arrets", titre="Nombre d'arrêts", type="scalar", pos=(20, 0, 4, 3), filtres=[], table="gold_arrets_machines",
         sql="SELECT SUM(nb_arrets) AS arrets FROM gold_arrets_machines"),
    # ---- rendement
    dict(id="c_rend_deleg", titre="Rendement par délégation (L/t)", type="bar", pos=(0, 3, 12, 6), filtres=["variete"],
         table="gold_rendement",
         sql=("SELECT delegation, ROUND(SUM(litres_huile) / SUM(tonnes_olives), 1) AS rendement_l_par_t "
              f"FROM gold_rendement {F_V} GROUP BY delegation ORDER BY rendement_l_par_t DESC")),
    dict(id="c_rend_var", titre="Rendement par délégation et par variété (L/t)", type="bar", pos=(12, 3, 12, 6), filtres=[],
         table="gold_rendement",
         sql=("SELECT delegation, variete, rendement_l_par_t FROM gold_rendement "
              "ORDER BY delegation, variete")),
    # ---- qualite
    dict(id="c_extra_mois", titre="Part extra vierge par mois (% des litres)", type="bar", pos=(0, 9, 12, 6), filtres=[],
         table="gold_qualite_huile",
         sql=("SELECT mois, part_extra_vierge_pct FROM gold_qualite_huile "
              "WHERE mois <> 'SAISON' ORDER BY mois")),
    dict(id="c_acidite_classe", titre="Acidité moyenne selon la température de malaxage (%)", type="bar", pos=(12, 9, 12, 6),
         filtres=[], table="gold_temperature_acidite",
         sql=("SELECT classe_temperature, acidite_moyenne FROM gold_temperature_acidite "
              "ORDER BY CASE classe_temperature WHEN '<= 25 C' THEN 1 WHEN '25-28 C' THEN 2 "
              "WHEN '28-31 C' THEN 3 ELSE 4 END")),
    dict(id="c_extra_classe", titre="Part extra vierge selon la température (% des lots)", type="bar", pos=(0, 15, 12, 6),
         filtres=[], table="gold_temperature_acidite",
         sql=("SELECT classe_temperature, part_extra FROM gold_temperature_acidite "
              "ORDER BY CASE classe_temperature WHEN '<= 25 C' THEN 1 WHEN '25-28 C' THEN 2 "
              "WHEN '28-31 C' THEN 3 ELSE 4 END")),
    dict(id="c_livraisons", titre="Tonnes d'olives livrées par semaine", type="line", pos=(12, 15, 12, 6), filtres=[],
         table="gold_livraisons_hebdo",
         sql="SELECT semaine_debut, tonnes FROM gold_livraisons_hebdo ORDER BY semaine_debut"),
    # ---- machines
    dict(id="c_arret_cause", titre="Heures d'arrêt par cause", type="row", pos=(0, 21, 12, 6), filtres=[],
         table="gold_arrets_machines",
         sql=("SELECT cause, ROUND(SUM(heures_arret), 2) AS heures_arret FROM gold_arrets_machines "
              "GROUP BY cause ORDER BY heures_arret DESC")),
    dict(id="c_arret_machine", titre="Heures d'arrêt par machine", type="row", pos=(12, 21, 12, 6), filtres=[],
         table="gold_arrets_machines",
         sql=("SELECT machine, ROUND(SUM(heures_arret), 2) AS heures_arret FROM gold_arrets_machines "
              "GROUP BY machine ORDER BY heures_arret DESC")),
    dict(id="c_arret_detail", titre="Détail des arrêts (machine, ligne, cause)", type="table", pos=(0, 27, 24, 8), filtres=[],
         table="gold_arrets_machines",
         sql=("SELECT machine, ligne, cause, nb_arrets, heures_arret, duree_moyenne_min "
              "FROM gold_arrets_machines ORDER BY heures_arret DESC")),
]

AFFICHAGE_MB = {"scalar": "scalar", "bar": "bar", "line": "line", "row": "row", "table": "table"}
NOM_AFFICHAGE = {"scalar": "Nombre", "bar": "Barres", "line": "Courbe", "row": "Barres horizontales", "table": "Tableau"}


def sql_simple(sql):
    """Meme requete sans les filtres optionnels Metabase."""
    return re.sub(r"\s*\[\[.*?\]\]", "", sql)


def ecrire_markdown(chemin):
    L = ["# Cartes du tableau de bord Zitouna Coop", "",
         "Fichier genere par `python tableau_de_bord/cartes.py` : ne pas modifier a la main.", "",
         "Source de donnees : `tableau_de_bord/gold.sqlite` (Metabase) ou `tableau_de_bord/gold.duckdb` (Superset), produits par `phase3_lakehouse/07_gold.py`.",
         "Les blocs `[[ ... ]]` sont des filtres de champ optionnels Metabase : dans l'editeur SQL, declarer les variables "
         "`variete` et `delegation` de type **Filtre de champ**, reliees aux colonnes `variete` et `delegation` de la table "
         "`gold_rendement` (c'est ce qui affiche une liste deroulante). "
         "Dans Superset, retirer ces blocs et ajouter des filtres natifs sur ces deux colonnes.", "",
         "| N° | Carte | Visualisation | Table | Position (col, ligne, larg., haut.) |", "| --- | --- | --- | --- | --- |"]
    for i, c in enumerate(CARTES, 1):
        L.append(f"| {i} | {c['titre']} | {NOM_AFFICHAGE[c['type']]} | `{c['table']}` | {c['pos']} |")
    L.append("")
    for i, c in enumerate(CARTES, 1):
        L += [f"## {i}. {c['titre']}", "", f"Visualisation : {NOM_AFFICHAGE[c['type']]}."
              + (f" Filtres : {', '.join(FILTRES[f] for f in c['filtres'])}." if c["filtres"] else ""), "",
              "```sql", c["sql"], "```", ""]
    Path(chemin).write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    sortie = Path(__file__).resolve().parent / "cartes.md"
    ecrire_markdown(sortie)
    print("Ecrit :", sortie)
