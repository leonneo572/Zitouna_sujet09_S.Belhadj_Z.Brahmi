"""Phase 3 - Silver : donnees nettoyees et typees (memes regles qu'en phase 1), en tables Delta.
Choix : silver_apports reprend la delegation de l'agriculteur (denormalisation) afin que le rendement par
delegation reste calculable apres l'anonymisation d'un agriculteur (scenario d'effacement)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import *

con = connecter()
enregistrer(con, "bronze_apports", "bronze_agriculteurs", "bronze_parcelles", "bronze_capteurs", "bronze_logs")

ecrire_delta("silver_agriculteurs", arrow(con.sql("""
SELECT trim(agriculteur_id) AS agriculteur_id, trim(nom) AS nom, norm_deleg(delegation) AS delegation
FROM bronze_agriculteurs""")))
con.register("silver_agriculteurs", lire_delta("silver_agriculteurs"))

ecrire_delta("silver_parcelles", arrow(con.sql("""
SELECT trim(parcelle_id) AS parcelle_id, trim(agriculteur_id) AS agriculteur_id,
       CAST(surface_ha AS DOUBLE) AS surface_ha, CAST(age_oliviers AS BIGINT) AS age_oliviers,
       lower(trim(irrigation)) AS irrigation
FROM bronze_parcelles""")))

ecrire_delta("silver_apports", arrow(con.sql("""
SELECT a.apport_id, trim(a.agriculteur_id) AS agriculteur_id, g.delegation,
       CAST(strftime(CAST(a.date AS DATE), '%Y-%m-%d') AS VARCHAR) AS date,
       trim(a.variete) AS variete,
       CASE WHEN lower(trim(a.unite)) = 'q' THEN CAST(a.poids AS DOUBLE) * 100
            ELSE CAST(a.poids AS DOUBLE) END AS poids_kg,
       CAST(a.prix_kg AS DOUBLE) AS prix_kg, trim(a.parcelle_id) AS parcelle_id, trim(a.lot_id) AS lot_id
FROM bronze_apports a LEFT JOIN silver_agriculteurs g ON g.agriculteur_id = trim(a.agriculteur_id)
QUALIFY ROW_NUMBER() OVER (PARTITION BY a.apport_id ORDER BY a.date) = 1""")))

ecrire_delta("silver_lots", arrow(con.sql(f"""
SELECT lot_id, date AS date_lot,
       CASE WHEN CAST(json_extract_string(mesures, '$.temperature_malaxage') AS DOUBLE) BETWEEN {TEMP_MIN} AND {TEMP_MAX}
            THEN CAST(json_extract_string(mesures, '$.temperature_malaxage') AS DOUBLE) END AS temperature_malaxage,
       CAST(json_extract_string(mesures, '$.duree_min') AS DOUBLE)  AS duree_min,
       CAST(json_extract_string(mesures, '$.humidite') AS DOUBLE)   AS humidite,
       CAST(json_extract_string(resultats, '$.litres_huile') AS DOUBLE) AS litres_huile,
       CAST(json_extract_string(resultats, '$.acidite') AS DOUBLE)  AS acidite,
       CAST(json_array_length(alertes) AS BIGINT)                   AS nb_alertes
FROM bronze_capteurs""")))

ecrire_delta("silver_logs", arrow(con.sql(f"""
SELECT strftime(ts, '%Y-%m-%d %H:%M:%S') AS ts, ligne, machine, etat, code, CAST(duree_s AS BIGINT) AS duree_s
FROM ({LOG_PARSE.replace('__SRC__', 'bronze_logs')})""")))

titre("Tables silver (lignes bronze -> silver)")
for b, s in [("bronze_apports", "silver_apports"), ("bronze_agriculteurs", "silver_agriculteurs"),
             ("bronze_parcelles", "silver_parcelles"), ("bronze_capteurs", "silver_lots"), ("bronze_logs", "silver_logs")]:
    print(f"  {b:22} {lire_delta(b).num_rows:>5}  ->  {s:22} {lire_delta(s).num_rows:>5}")
con.register("silver_lots", lire_delta("silver_lots"))
con.register("silver_apports", lire_delta("silver_apports"))
print("\nControles silver (attendu : 0, 0, 0, 20) :")
print("  doublons apports       :", con.sql("SELECT COUNT(*) - COUNT(DISTINCT apport_id) FROM silver_apports").fetchone()[0])
print("  poids < 100 kg         :", con.sql("SELECT COUNT(*) FROM silver_apports WHERE poids_kg < 100").fetchone()[0])
print("  temperatures hors plage:", con.sql(f"SELECT COUNT(*) FROM silver_lots WHERE temperature_malaxage NOT BETWEEN {TEMP_MIN} AND {TEMP_MAX}").fetchone()[0])
print("  acidite vide           :", con.sql("SELECT COUNT(*) FROM silver_lots WHERE acidite IS NULL").fetchone()[0])
