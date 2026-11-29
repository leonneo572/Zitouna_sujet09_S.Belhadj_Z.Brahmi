"""Phase 1 - Etape 4 : schema en etoile (schema dw).
fait_apport (1 ligne = 1 livraison) + dim_agriculteur, dim_parcelle, dim_variete, dim_date.
fait_lot (1 ligne = 1 lot de trituration) porte litres d'huile et acidite : il se relie aux apports par lot_id."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import *

con = connecter(WAREHOUSE_DB)
con.execute("DROP SCHEMA IF EXISTS dw CASCADE")
con.execute("CREATE SCHEMA dw")

con.execute("CREATE TABLE dw.dim_agriculteur AS SELECT * FROM clean.agriculteurs")
con.execute("CREATE TABLE dw.dim_parcelle   AS SELECT * FROM clean.parcelles")
con.execute("""
CREATE TABLE dw.dim_variete AS
SELECT ROW_NUMBER() OVER (ORDER BY variete) AS variete_key, variete
FROM (SELECT DISTINCT variete FROM clean.apports)
""")
# dimension date : un jour par ligne, de la premiere a la derniere date d'apport ou de lot
con.execute("""
CREATE TABLE dw.dim_date AS
WITH bornes AS (
    SELECT LEAST(MIN(a.date), MIN(l.date_lot)) AS d0, GREATEST(MAX(a.date), MAX(l.date_lot)) AS d1
    FROM clean.apports a, clean.lots l)
SELECT CAST(strftime(d, '%Y%m%d') AS INTEGER) AS date_key,
       CAST(d AS DATE)                        AS date,
       year(d)                                AS annee,
       month(d)                               AS mois,
       strftime(d, '%Y-%m')                   AS annee_mois,
       dayname(d)                             AS jour_semaine
FROM (SELECT UNNEST(generate_series(d0, d1, INTERVAL 1 DAY)) AS d FROM bornes)
""")
con.execute("""
CREATE TABLE dw.fait_apport AS
SELECT a.apport_id, a.agriculteur_id, a.parcelle_id, v.variete_key,
       CAST(strftime(a.date, '%Y%m%d') AS INTEGER) AS date_key,
       a.lot_id, a.poids_kg, a.prix_kg,
       ROUND(a.poids_kg * a.prix_kg, 2)            AS montant_dt
FROM clean.apports a JOIN dw.dim_variete v ON v.variete = a.variete
""")
con.execute("""
CREATE TABLE dw.fait_lot AS
SELECT lot_id, CAST(strftime(date_lot, '%Y%m%d') AS INTEGER) AS date_key,
       temperature_malaxage, duree_min, humidite, litres_huile, acidite, nb_alertes
FROM clean.lots
""")

titre("Integrite referentielle du schema en etoile (attendu : 0 partout)")
for nom, q in {
    "fait_apport -> dim_agriculteur": "SELECT COUNT(*) FROM dw.fait_apport WHERE agriculteur_id NOT IN (SELECT agriculteur_id FROM dw.dim_agriculteur)",
    "fait_apport -> dim_parcelle":    "SELECT COUNT(*) FROM dw.fait_apport WHERE parcelle_id NOT IN (SELECT parcelle_id FROM dw.dim_parcelle)",
    "fait_apport -> dim_variete":     "SELECT COUNT(*) FROM dw.fait_apport WHERE variete_key NOT IN (SELECT variete_key FROM dw.dim_variete)",
    "fait_apport -> dim_date":        "SELECT COUNT(*) FROM dw.fait_apport WHERE date_key NOT IN (SELECT date_key FROM dw.dim_date)",
    "fait_apport -> fait_lot":        "SELECT COUNT(*) FROM dw.fait_apport WHERE lot_id NOT IN (SELECT lot_id FROM dw.fait_lot)",
    "fait_lot -> dim_date":           "SELECT COUNT(*) FROM dw.fait_lot WHERE date_key NOT IN (SELECT date_key FROM dw.dim_date)",
}.items():
    print(f"{nom:35} {con.sql(q).fetchone()[0]}")

titre("Contenu du schema dw")
for (n,) in con.sql("SELECT table_name FROM duckdb_tables() WHERE schema_name = 'dw' ORDER BY 1").fetchall():
    print(f"  dw.{n:18} {con.sql(f'SELECT COUNT(*) FROM dw.{n}').fetchone()[0]:>6} lignes")
con.close()
