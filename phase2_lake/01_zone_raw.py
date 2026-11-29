"""Phase 2 - Etape 1 : zone raw organisee en source/table/date_ingestion=AAAA-MM-JJ/.
Les fichiers sont copies a l'identique (aucune correction). Deux lots : D1 (fichiers initiaux) et D2 (laboratoire)."""
import shutil, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import *

if LAKE.exists():
    shutil.rmtree(LAKE)               # on repart de zero

# (source, table, fichier, date d'ingestion)
RAW = [
    ("erp",       "apports",      "apports.csv",            D1),
    ("erp",       "agriculteurs", "agriculteurs.csv",       D1),
    ("erp",       "parcelles",    "parcelles.csv",          D1),
    ("iot",       "capteurs",     "capteurs.json",          D1),
    ("automates", "logs",         "automates.log",          D1),
    ("labo",      "analyses",     "analyses_labo_lot2.csv", D2),   # lot 2 : arrive plus tard
]
for source, table, fichier, date_ing in RAW:
    dest = LAKE / "raw" / source / table / f"date_ingestion={date_ing}"
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy2(DONNEES / fichier, dest / fichier)

titre("Zone raw creee")
for f in sorted((LAKE / "raw").rglob("*")):
    if f.is_file():
        print(" ", f.relative_to(LAKE).as_posix(), f"({f.stat().st_size} octets)")
