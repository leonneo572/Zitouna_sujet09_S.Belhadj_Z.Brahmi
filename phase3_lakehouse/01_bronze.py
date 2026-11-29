"""Phase 3 - Bronze : copie fidele des sources en tables Delta (tout en texte, rien n'est corrige).
On ajoute seulement des colonnes techniques : _source_file et _ingestion_date."""
import shutil, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import *

if LAKEHOUSE.exists():
    shutil.rmtree(LAKEHOUSE)          # on repart de zero
LAKEHOUSE.mkdir(parents=True)
con = connecter()

def technique(fichier):
    return f"'{fichier}' AS _source_file, DATE '{D1}' AS _ingestion_date"

for nom in ["apports", "agriculteurs", "parcelles"]:
    t = arrow(con.sql(f"SELECT *, {technique(nom + '.csv')} FROM {csv_src(DONNEES / (nom + '.csv'))}"))
    ecrire_delta(f"bronze_{nom}", t)

# JSON : on garde les objets et la liste sous forme de texte JSON (aucune interpretation a ce stade)
t = arrow(con.sql(f"""
SELECT lot_id, CAST(date AS VARCHAR) AS date, to_json(mesures) AS mesures, to_json(resultats) AS resultats,
       to_json(alertes) AS alertes, {technique('capteurs.json')}
FROM read_json('{p(DONNEES / 'capteurs.json')}')"""))
ecrire_delta("bronze_capteurs", t)

t = arrow(con.sql(f"SELECT line, {technique('automates.log')} FROM {logs_src(DONNEES / 'automates.log')}"))
ecrire_delta("bronze_logs", t)

titre("Tables bronze creees")
for n in ["bronze_apports", "bronze_agriculteurs", "bronze_parcelles", "bronze_capteurs", "bronze_logs"]:
    dt = table_delta(n)
    print(f"  {n:22} version {dt.version()}  {lire_delta(n).num_rows:>5} lignes")
