"""Phase 1 - Etape 5 : trois requetes BI sur le schema en etoile (questions metier 1, 2 et 3)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import *

con = connecter(WAREHOUSE_DB)

titre("Q1. Rendement (litres d'huile par tonne d'olives) par variete et par delegation")
# Un lot = une seule variete ; les apports d'un lot sont melanges. Les litres du lot sont donc
# repartis entre ses apports au prorata de leur poids, puis agreges par variete / delegation.
con.sql("""
WITH kg_lot AS (SELECT lot_id, SUM(poids_kg) AS kg FROM dw.fait_apport GROUP BY lot_id),
base AS (
  SELECT v.variete AS var, a.delegation AS deleg, f.poids_kg,
         l.litres_huile * f.poids_kg / k.kg AS litres
  FROM dw.fait_apport f
  JOIN kg_lot k          ON k.lot_id = f.lot_id
  JOIN dw.fait_lot l     ON l.lot_id = f.lot_id
  JOIN dw.dim_variete v  ON v.variete_key = f.variete_key
  JOIN dw.dim_agriculteur a ON a.agriculteur_id = f.agriculteur_id)
SELECT COALESCE(var, 'TOUTES') AS variete, COALESCE(deleg, 'TOUTES') AS delegation,
       ROUND(SUM(poids_kg) / 1000, 1) AS tonnes, ROUND(SUM(litres), 0) AS litres,
       ROUND(SUM(litres) / (SUM(poids_kg) / 1000), 1) AS rendement_l_par_t
FROM base
GROUP BY ROLLUP (var, deleg)
ORDER BY var IS NULL, var, deleg IS NULL, deleg
""").show(max_rows=40)

titre("Q2. Part de l'huile extra vierge (acidite <= 0.8 %), lots deja analyses")
con.sql(f"""
SELECT COUNT(*)                                        AS lots_total,
       COUNT(acidite)                                  AS lots_analyses,
       COUNT(*) - COUNT(acidite)                       AS lots_en_attente,
       ROUND(100.0 * COUNT(*) FILTER (WHERE acidite <= {SEUIL_EXTRA_VIERGE}) / COUNT(acidite), 1)  AS part_lots_extra_pct,
       ROUND(100.0 * SUM(litres_huile) FILTER (WHERE acidite <= {SEUIL_EXTRA_VIERGE})
                   / SUM(litres_huile) FILTER (WHERE acidite IS NOT NULL), 1)                     AS part_litres_extra_pct
FROM dw.fait_lot
""").show()
print("Remarque : les 20 lots en attente ne sont pas comptes ; le resultat sera recalcule apres le MERGE (phase 3).")

titre("Q3. La temperature de malaxage influence-t-elle l'acidite ?")
con.sql("""
SELECT COUNT(*) AS n_lots, ROUND(corr(temperature_malaxage, acidite), 3) AS correlation_pearson,
       ROUND(regr_slope(acidite, temperature_malaxage), 4) AS pente_acidite_par_degre,
       ROUND(regr_r2(acidite, temperature_malaxage), 3) AS r2
FROM dw.fait_lot WHERE temperature_malaxage IS NOT NULL AND acidite IS NOT NULL
""").show()
con.sql("""
SELECT CASE WHEN temperature_malaxage <= 25 THEN '1. <= 25 C'
            WHEN temperature_malaxage <= 28 THEN '2. 25-28 C'
            WHEN temperature_malaxage <= 31 THEN '3. 28-31 C'
            ELSE '4. > 31 C' END AS classe_temperature,
       COUNT(*) AS n_lots, ROUND(AVG(acidite), 3) AS acidite_moyenne
FROM dw.fait_lot WHERE temperature_malaxage IS NOT NULL AND acidite IS NOT NULL
GROUP BY 1 ORDER BY 1
""").show()
con.close()
