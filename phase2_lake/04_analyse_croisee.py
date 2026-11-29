"""Phase 2 - Etape 4 : analyses croisant des sources de formats differents.
A. apports (Parquet issu du CSV) x capteurs (JSON) : rendement par variete.
B. logs (texte) : temps d'arret des machines (question metier 4)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import *

con = connecter()
raw = LAKE / "raw"
apports = f"read_parquet('{p(LAKE)}/curated/apports/*/*.parquet')"
capteurs = f"read_json('{p(raw)}/iot/capteurs/*/capteurs.json')"

titre("A1. Rendement par variete EN LISANT LE LAKE TEL QUEL (poids bruts, doublons inclus)")
REND = """
WITH kg_lot AS (SELECT lot_id, SUM(__POIDS__) AS kg FROM __APPORTS__ GROUP BY lot_id)
SELECT a.variete, ROUND(SUM(__POIDS__) / 1000, 1) AS tonnes,
       ROUND(SUM(c.resultats.litres_huile * __POIDS__ / k.kg), 0) AS litres,
       ROUND(SUM(c.resultats.litres_huile * __POIDS__ / k.kg) / (SUM(__POIDS__) / 1000), 1) AS rendement_l_par_t
FROM __APPORTS__ a JOIN kg_lot k USING (lot_id) JOIN __CAPTEURS__ c USING (lot_id)
GROUP BY a.variete ORDER BY a.variete
"""
def rend(apports_sql, poids):
    return (REND.replace("__APPORTS__", apports_sql).replace("__CAPTEURS__", capteurs)
                .replace("__POIDS__", poids))

con.sql(rend(apports, "poids")).show()

titre("A2. Meme analyse apres correction DANS LA REQUETE (dedoublonnage + quintaux -> kg)")
propre = f"""(SELECT * EXCLUDE (rn) FROM (
    SELECT *, CASE WHEN unite = 'q' THEN poids * 100 ELSE poids END AS poids_kg,
           ROW_NUMBER() OVER (PARTITION BY apport_id ORDER BY date) AS rn
    FROM {apports}) WHERE rn = 1)"""
con.sql(rend(propre, "poids_kg")).show()
print("Les deux resultats different : le lake ne corrige rien, chaque analyste doit refaire le nettoyage.")

titre("B. Temps d'arret des machines (logs) - question metier 4")
logs = logs_parses(raw / "automates" / "logs" / f"date_ingestion={D1}" / "automates.log")
con.sql(f"""
SELECT machine, code, COUNT(*) AS nb_arrets, ROUND(SUM(duree_s) / 3600.0, 2) AS heures_arret
FROM ({logs}) WHERE etat = 'ARRET' GROUP BY ROLLUP (machine, code) ORDER BY machine NULLS LAST, code
""").show(max_rows=30)
con.sql(f"""
SELECT ligne, COUNT(*) AS nb_arrets, ROUND(SUM(duree_s) / 3600.0, 2) AS heures_arret
FROM ({logs}) WHERE etat = 'ARRET' GROUP BY ligne ORDER BY ligne
""").show()
