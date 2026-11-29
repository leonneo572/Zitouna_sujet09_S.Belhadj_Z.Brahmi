"""Phase 3 - Time travel : relire une table a une version passee grace au journal Delta."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import *

con = connecter()
dt = table_delta("silver_apports")

titre("Historique de silver_apports")
for h in dt.history():
    print(f"  version {h.get('version')}  operation={h.get('operation')}  parametres={h.get('operationParameters')}")

titre("silver_apports a la version 0 (avant la revision des prix) et a la version courante")
con.register("v0", lire_delta("silver_apports", version=0))
con.register("vN", lire_delta("silver_apports"))
con.sql("""
SELECT 'version 0' AS version, variete, MIN(prix_kg) AS prix, ROUND(SUM(poids_kg * prix_kg), 2) AS montant_dt FROM v0 GROUP BY variete
UNION ALL
SELECT 'courante', variete, MIN(prix_kg), ROUND(SUM(poids_kg * prix_kg), 2) FROM vN GROUP BY variete
ORDER BY 2, 1
""").show()
