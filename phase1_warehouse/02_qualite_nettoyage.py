"""Phase 1 - Etapes 2 et 3 : controle qualite (comptage des defauts) puis nettoyage vers le schema clean."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import *

con = connecter(WAREHOUSE_DB)

# ---------------------------------------------------------------- controle qualite AVANT
CTRL_AVANT = {
    "D1 doublons apports (apport_id repete)":
        "SELECT COUNT(*) - COUNT(DISTINCT apport_id) FROM staging.stg_apports",
    "D2 poids en quintaux (unite = q)":
        "SELECT COUNT(*) FROM staging.stg_apports WHERE lower(trim(unite)) = 'q'",
    "D3 delegations a casse/espaces incoherents":
        "SELECT COUNT(*) FROM staging.stg_agriculteurs WHERE delegation <> norm_deleg(delegation)",
    "D4 temperatures impossibles (hors 0-60 C)":
        f"SELECT COUNT(*) FROM staging.stg_capteurs WHERE mesures.temperature_malaxage NOT BETWEEN {TEMP_MIN} AND {TEMP_MAX}",
    "D5 acidite vide (analyse en attente)":
        "SELECT COUNT(*) FROM staging.stg_capteurs WHERE resultats.acidite IS NULL",
}
titre("Controle qualite AVANT nettoyage")
avant = {k: con.sql(q).fetchone()[0] for k, q in CTRL_AVANT.items()}
for k, v in avant.items():
    print(f"{k:50} {v:>5}")

# ---------------------------------------------------------------- nettoyage
con.execute("DROP SCHEMA IF EXISTS clean CASCADE")
con.execute("CREATE SCHEMA clean")

# D1 + D2 : un seul enregistrement par apport_id ; poids convertis en kg
con.execute("""
CREATE TABLE clean.apports AS
SELECT apport_id,
       trim(agriculteur_id)                                   AS agriculteur_id,
       CAST(date AS DATE)                                     AS date,
       trim(variete)                                          AS variete,
       CASE WHEN lower(trim(unite)) = 'q' THEN CAST(poids AS DOUBLE) * 100
            ELSE CAST(poids AS DOUBLE) END                    AS poids_kg,
       CAST(prix_kg AS DOUBLE)                                AS prix_kg,
       trim(parcelle_id)                                      AS parcelle_id,
       trim(lot_id)                                           AS lot_id
FROM staging.stg_apports
QUALIFY ROW_NUMBER() OVER (PARTITION BY apport_id ORDER BY date) = 1
""")

# D3 : delegations normalisees
con.execute("""
CREATE TABLE clean.agriculteurs AS
SELECT trim(agriculteur_id) AS agriculteur_id, trim(nom) AS nom, norm_deleg(delegation) AS delegation
FROM staging.stg_agriculteurs
""")

con.execute("""
CREATE TABLE clean.parcelles AS
SELECT trim(parcelle_id) AS parcelle_id, trim(agriculteur_id) AS agriculteur_id,
       CAST(surface_ha AS DOUBLE) AS surface_ha, CAST(age_oliviers AS INTEGER) AS age_oliviers,
       lower(trim(irrigation)) AS irrigation
FROM staging.stg_parcelles
""")

# D4 : temperature impossible -> NULL (le lot est conserve : litres et acidite restent valides)
# D5 : acidite vide -> NULL conservee (valeur inconnue, ne pas inventer) ; completee en phase 3 par le MERGE
con.execute(f"""
CREATE TABLE clean.lots AS
SELECT lot_id,
       CAST(date AS DATE)                         AS date_lot,
       CASE WHEN mesures.temperature_malaxage BETWEEN {TEMP_MIN} AND {TEMP_MAX}
            THEN mesures.temperature_malaxage END AS temperature_malaxage,
       mesures.duree_min                          AS duree_min,
       mesures.humidite                           AS humidite,
       resultats.litres_huile                     AS litres_huile,
       resultats.acidite                          AS acidite,
       len(alertes)                               AS nb_alertes
FROM staging.stg_capteurs
""")

# ---------------------------------------------------------------- bilan
titre("Nombre de lignes avant / apres nettoyage")
con.sql("""
SELECT 'apports' AS table_, (SELECT COUNT(*) FROM staging.stg_apports) AS avant, (SELECT COUNT(*) FROM clean.apports) AS apres
UNION ALL SELECT 'agriculteurs', (SELECT COUNT(*) FROM staging.stg_agriculteurs), (SELECT COUNT(*) FROM clean.agriculteurs)
UNION ALL SELECT 'parcelles', (SELECT COUNT(*) FROM staging.stg_parcelles), (SELECT COUNT(*) FROM clean.parcelles)
UNION ALL SELECT 'lots (capteurs)', (SELECT COUNT(*) FROM staging.stg_capteurs), (SELECT COUNT(*) FROM clean.lots)
""").show()

CTRL_APRES = {
    "D1 doublons apports": "SELECT COUNT(*) - COUNT(DISTINCT apport_id) FROM clean.apports",
    "D2 poids anormalement faibles (< 100 kg)": "SELECT COUNT(*) FROM clean.apports WHERE poids_kg < 100",
    "D3 delegations non normalisees": "SELECT COUNT(*) FROM clean.agriculteurs WHERE delegation <> norm_deleg(delegation)",
    "D4 temperatures hors plage": f"SELECT COUNT(*) FROM clean.lots WHERE temperature_malaxage NOT BETWEEN {TEMP_MIN} AND {TEMP_MAX}",
    "D5 acidite vide (attendu : 20, traite en phase 3)": "SELECT COUNT(*) FROM clean.lots WHERE acidite IS NULL",
}
titre("Controle qualite APRES nettoyage")
for k, q in CTRL_APRES.items():
    print(f"{k:55} {con.sql(q).fetchone()[0]:>5}")

print("\nDelegations distinctes apres nettoyage :")
con.sql("SELECT delegation, COUNT(*) AS agriculteurs FROM clean.agriculteurs GROUP BY 1 ORDER BY 1").show()
con.close()
