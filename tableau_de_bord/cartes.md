# Cartes du tableau de bord Zitouna Coop

Fichier genere par `python tableau_de_bord/cartes.py` : ne pas modifier a la main.

Source de donnees : `tableau_de_bord/gold.sqlite` (Metabase) ou `tableau_de_bord/gold.duckdb` (Superset), produits par `phase3_lakehouse/07_gold.py`.
Les blocs `[[ ... ]]` sont des filtres de champ optionnels Metabase : dans l'editeur SQL, declarer les variables `variete` et `delegation` de type **Filtre de champ**, reliees aux colonnes `variete` et `delegation` de la table `gold_rendement` (c'est ce qui affiche une liste deroulante). Dans Superset, retirer ces blocs et ajouter des filtres natifs sur ces deux colonnes.

| N° | Carte | Visualisation | Table | Position (col, ligne, larg., haut.) |
| --- | --- | --- | --- | --- |
| 1 | Olives collectées (t) | Nombre | `gold_rendement` | (0, 0, 4, 3) |
| 2 | Huile produite (L) | Nombre | `gold_rendement` | (4, 0, 4, 3) |
| 3 | Rendement moyen (L/t) | Nombre | `gold_rendement` | (8, 0, 4, 3) |
| 4 | Huile extra vierge (% des litres) | Nombre | `gold_qualite_huile` | (12, 0, 4, 3) |
| 5 | Heures d'arrêt | Nombre | `gold_arrets_machines` | (16, 0, 4, 3) |
| 6 | Nombre d'arrêts | Nombre | `gold_arrets_machines` | (20, 0, 4, 3) |
| 7 | Rendement par délégation (L/t) | Barres | `gold_rendement` | (0, 3, 12, 6) |
| 8 | Rendement par délégation et par variété (L/t) | Barres | `gold_rendement` | (12, 3, 12, 6) |
| 9 | Part extra vierge par mois (% des litres) | Barres | `gold_qualite_huile` | (0, 9, 12, 6) |
| 10 | Acidité moyenne selon la température de malaxage (%) | Barres | `gold_temperature_acidite` | (12, 9, 12, 6) |
| 11 | Part extra vierge selon la température (% des lots) | Barres | `gold_temperature_acidite` | (0, 15, 12, 6) |
| 12 | Tonnes d'olives livrées par semaine | Courbe | `gold_livraisons_hebdo` | (12, 15, 12, 6) |
| 13 | Heures d'arrêt par cause | Barres horizontales | `gold_arrets_machines` | (0, 21, 12, 6) |
| 14 | Heures d'arrêt par machine | Barres horizontales | `gold_arrets_machines` | (12, 21, 12, 6) |
| 15 | Détail des arrêts (machine, ligne, cause) | Tableau | `gold_arrets_machines` | (0, 27, 24, 8) |

## 1. Olives collectées (t)

Visualisation : Nombre. Filtres : Variété, Délégation.

```sql
SELECT ROUND(SUM(tonnes_olives), 1) AS tonnes FROM gold_rendement WHERE 1 = 1 [[AND {{variete}}]] [[AND {{delegation}}]]
```

## 2. Huile produite (L)

Visualisation : Nombre. Filtres : Variété, Délégation.

```sql
SELECT ROUND(SUM(litres_huile), 0) AS litres FROM gold_rendement WHERE 1 = 1 [[AND {{variete}}]] [[AND {{delegation}}]]
```

## 3. Rendement moyen (L/t)

Visualisation : Nombre. Filtres : Variété, Délégation.

```sql
SELECT ROUND(SUM(litres_huile) / SUM(tonnes_olives), 1) AS rendement FROM gold_rendement WHERE 1 = 1 [[AND {{variete}}]] [[AND {{delegation}}]]
```

## 4. Huile extra vierge (% des litres)

Visualisation : Nombre.

```sql
SELECT part_extra_vierge_pct FROM gold_qualite_huile WHERE mois = 'SAISON'
```

## 5. Heures d'arrêt

Visualisation : Nombre.

```sql
SELECT ROUND(SUM(heures_arret), 2) AS heures FROM gold_arrets_machines
```

## 6. Nombre d'arrêts

Visualisation : Nombre.

```sql
SELECT SUM(nb_arrets) AS arrets FROM gold_arrets_machines
```

## 7. Rendement par délégation (L/t)

Visualisation : Barres. Filtres : Variété.

```sql
SELECT delegation, ROUND(SUM(litres_huile) / SUM(tonnes_olives), 1) AS rendement_l_par_t FROM gold_rendement WHERE 1 = 1 [[AND {{variete}}]] GROUP BY delegation ORDER BY rendement_l_par_t DESC
```

## 8. Rendement par délégation et par variété (L/t)

Visualisation : Barres.

```sql
SELECT delegation, variete, rendement_l_par_t FROM gold_rendement ORDER BY delegation, variete
```

## 9. Part extra vierge par mois (% des litres)

Visualisation : Barres.

```sql
SELECT mois, part_extra_vierge_pct FROM gold_qualite_huile WHERE mois <> 'SAISON' ORDER BY mois
```

## 10. Acidité moyenne selon la température de malaxage (%)

Visualisation : Barres.

```sql
SELECT classe_temperature, acidite_moyenne FROM gold_temperature_acidite ORDER BY CASE classe_temperature WHEN '<= 25 C' THEN 1 WHEN '25-28 C' THEN 2 WHEN '28-31 C' THEN 3 ELSE 4 END
```

## 11. Part extra vierge selon la température (% des lots)

Visualisation : Barres.

```sql
SELECT classe_temperature, part_extra FROM gold_temperature_acidite ORDER BY CASE classe_temperature WHEN '<= 25 C' THEN 1 WHEN '25-28 C' THEN 2 WHEN '28-31 C' THEN 3 ELSE 4 END
```

## 12. Tonnes d'olives livrées par semaine

Visualisation : Courbe.

```sql
SELECT semaine_debut, tonnes FROM gold_livraisons_hebdo ORDER BY semaine_debut
```

## 13. Heures d'arrêt par cause

Visualisation : Barres horizontales.

```sql
SELECT cause, ROUND(SUM(heures_arret), 2) AS heures_arret FROM gold_arrets_machines GROUP BY cause ORDER BY heures_arret DESC
```

## 14. Heures d'arrêt par machine

Visualisation : Barres horizontales.

```sql
SELECT machine, ROUND(SUM(heures_arret), 2) AS heures_arret FROM gold_arrets_machines GROUP BY machine ORDER BY heures_arret DESC
```

## 15. Détail des arrêts (machine, ligne, cause)

Visualisation : Tableau.

```sql
SELECT machine, ligne, cause, nb_arrets, heures_arret, duree_moyenne_min FROM gold_arrets_machines ORDER BY heures_arret DESC
```
