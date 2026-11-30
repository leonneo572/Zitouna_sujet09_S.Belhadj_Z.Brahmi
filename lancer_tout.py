"""Relance tout le projet depuis zero, dans l'ordre, et s'arrete a la premiere erreur."""
import subprocess, sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent
ORDRE = [
    "00_explorer_sources.py",
    "phase1_warehouse/01_staging.py", "phase1_warehouse/02_qualite_nettoyage.py",
    "phase1_warehouse/03_etoile.py", "phase1_warehouse/04_requetes_bi.py",
    "phase2_lake/01_zone_raw.py", "phase2_lake/02_schema_on_read.py", "phase2_lake/03_parquet.py",
    "phase2_lake/04_analyse_croisee.py", "phase2_lake/05_limites.py",
    "phase3_lakehouse/01_bronze.py", "phase3_lakehouse/02_silver.py", "phase3_lakehouse/03_merge.py",
    "phase3_lakehouse/04_update.py", "phase3_lakehouse/05_time_travel.py", "phase3_lakehouse/06_effacement.py",
    "phase3_lakehouse/07_gold.py", "phase3_lakehouse/08_extra.py",
]
for s in ORDRE:
    print(f"\n>>>>>>>>>> {s}", flush=True)
    r = subprocess.run([sys.executable, str(RACINE / s)], cwd=RACINE)
    if r.returncode != 0:
        sys.exit(f"Echec dans {s}")
print("\nProjet execute en entier sans erreur.")
