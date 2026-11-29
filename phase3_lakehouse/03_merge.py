"""Phase 3 - Scenario MERGE : les resultats du laboratoire completent l'acidite de lots deja recus.
Le lot 2 est d'abord archive tel quel en bronze (append), puis fusionne dans silver_lots.
Relancer ce script ne cree aucun doublon (le MERGE est idempotent)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import *

con = connecter()
fichier = DONNEES / "analyses_labo_lot2.csv"

# 1) bronze : archivage brut du lot 2
ecrire_delta("bronze_analyses_labo", arrow(con.sql(
    f"SELECT *, 'analyses_labo_lot2.csv' AS _source_file, DATE '{D2}' AS _ingestion_date FROM {csv_src(fichier)}")),
    mode="overwrite")

# 2) silver : MERGE
source = arrow(con.sql(f"SELECT trim(lot_id) AS lot_id, CAST(acidite AS DOUBLE) AS acidite FROM {csv_src(fichier)}"))

def nb_vides():
    con.register("l", lire_delta("silver_lots"))
    return con.sql("SELECT COUNT(*) FROM l WHERE acidite IS NULL").fetchone()[0], con.sql("SELECT COUNT(*) FROM l").fetchone()[0]

titre("Avant le MERGE")
print("acidites vides / lots :", nb_vides())
print("version silver_lots   :", table_delta("silver_lots").version())

def fusionner():
    dt = table_delta("silver_lots")
    return (dt.merge(source=source, predicate="t.lot_id = s.lot_id", source_alias="s", target_alias="t")
              .when_matched_update(updates={"acidite": "s.acidite"},
                                   predicate="t.acidite IS NULL OR t.acidite <> s.acidite")
              .when_not_matched_insert(updates={"lot_id": "s.lot_id", "acidite": "s.acidite"})
              .execute())

titre("MERGE n°1")
print(fusionner())
print("acidites vides / lots :", nb_vides())

titre("MERGE n°2 (meme fichier rejoue) : rien ne doit changer, aucun doublon")
print(fusionner())
vides, total = nb_vides()
print("acidites vides / lots :", (vides, total))
con.register("l", lire_delta("silver_lots"))
print("doublons lot_id       :", con.sql("SELECT COUNT(*) - COUNT(DISTINCT lot_id) FROM l").fetchone()[0])
print("version silver_lots   :", table_delta("silver_lots").version())
