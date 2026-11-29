"""Phase 3 - Scenario correction : le prix au kilo est revise en fin de saison (UPDATE sur silver_apports).
Chemlali : 1.6 -> 1.7 DT/kg ; Chetoui : 1.9 -> 2.0 DT/kg. L'ancienne valeur reste lisible par time travel."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import *

con = connecter()

def etat(label):
    con.register("a", lire_delta("silver_apports"))
    print(f"\n{label} (version {table_delta('silver_apports').version()})")
    con.sql("""SELECT variete, MIN(prix_kg) AS prix_min, MAX(prix_kg) AS prix_max,
                      ROUND(SUM(poids_kg * prix_kg), 2) AS montant_total_dt
               FROM a GROUP BY variete ORDER BY variete""").show()

titre("UPDATE du prix au kilo")
etat("Avant")
dt = table_delta("silver_apports")
print(dt.update(predicate="variete = 'Chemlali'", new_values={"prix_kg": 1.7}))
dt = table_delta("silver_apports")
print(dt.update(predicate="variete = 'Chetoui'", new_values={"prix_kg": 2.0}))
etat("Apres")
