"""Phase 1 - Etape 1 : extraction des sources dans le schema staging, SANS transformation.
Tout est charge en VARCHAR : on garde la donnee telle qu'elle est arrivee (preuve en cas de litige)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import *

if WAREHOUSE_DB.exists():
    WAREHOUSE_DB.unlink()          # on repart de zero
con = connecter(WAREHOUSE_DB)
con.execute("CREATE SCHEMA staging")

for nom in ["apports", "agriculteurs", "parcelles"]:
    con.execute(f"CREATE TABLE staging.stg_{nom} AS SELECT * FROM {csv_src(DONNEES / (nom + '.csv'))}")

# Le JSON est charge tel quel : objets imbriques (mesures, resultats) et liste (alertes) conserves
con.execute(f"CREATE TABLE staging.stg_capteurs AS SELECT * FROM read_json('{p(DONNEES / 'capteurs.json')}')")
# Logs : une ligne de texte = une ligne de table
con.execute(f"CREATE TABLE staging.stg_logs AS SELECT * FROM {logs_src(DONNEES / 'automates.log')}")

titre("Staging : nombre de lignes par table")
for (n,) in con.sql("SELECT table_name FROM duckdb_tables() WHERE schema_name = 'staging' ORDER BY 1").fetchall():
    print(f"  staging.{n:16} {con.sql(f'SELECT COUNT(*) FROM staging.{n}').fetchone()[0]:>6} lignes")
con.close()
