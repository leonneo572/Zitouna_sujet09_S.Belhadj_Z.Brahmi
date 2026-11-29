"""Phase 3 - Scenario effacement (droit a l'effacement) :
un agriculteur quitte la cooperative. Ses donnees personnelles (nom) sont supprimees (DELETE) ; ses apports et
parcelles sont conserves pour la comptabilite mais anonymises (identifiant remplace par 'ANONYME').
Puis VACUUM pour supprimer PHYSIQUEMENT les anciens fichiers qui contiennent encore son nom."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import *

con = connecter()
enregistrer(con, "silver_apports", "silver_agriculteurs")
# L'agriculteur qui part : celui qui a le plus d'apports (choix deterministe, visible dans la demonstration)
AG, = con.sql("SELECT agriculteur_id FROM silver_apports GROUP BY 1 ORDER BY COUNT(*) DESC, 1 LIMIT 1").fetchone()
NOM, = con.sql(f"SELECT nom FROM silver_agriculteurs WHERE agriculteur_id = '{AG}'").fetchone()
TABLES = ["bronze_agriculteurs", "bronze_apports", "bronze_parcelles", "silver_agriculteurs", "silver_apports", "silver_parcelles"]

def compter(label):
    print(f"\n{label}")
    for t in TABLES:
        con.register("t", lire_delta(t))
        cols = [r[0] for r in con.sql("DESCRIBE t").fetchall()]
        n_id = con.sql(f"SELECT COUNT(*) FROM t WHERE agriculteur_id = '{AG}'").fetchone()[0]
        n_nom = con.sql(f"SELECT COUNT(*) FROM t WHERE nom = '{NOM}'").fetchone()[0] if "nom" in cols else "-"
        n_anon = con.sql("SELECT COUNT(*) FROM t WHERE agriculteur_id = 'ANONYME'").fetchone()[0]
        print(f"  {t:22} lignes={lire_delta(t).num_rows:>5}  avec {AG}: {n_id:>3}  avec nom: {n_nom:>3}  ANONYME: {n_anon:>3}")

titre(f"Effacement de {AG} ({NOM})")
compter("AVANT")

# 1) DELETE : donnees personnelles (nom) dans bronze ET silver
for t in ["bronze_agriculteurs", "silver_agriculteurs"]:
    print(t, table_delta(t).delete(predicate=f"agriculteur_id = '{AG}'"))
# 2) UPDATE : anonymisation des apports et parcelles (conserves pour la comptabilite)
for t in ["bronze_apports", "silver_apports", "bronze_parcelles", "silver_parcelles"]:
    print(t, table_delta(t).update(predicate=f"agriculteur_id = '{AG}'", new_values={"agriculteur_id": "ANONYME"}))
compter("APRES DELETE / UPDATE (les anciennes versions contiennent encore le nom !)")

titre("Time travel AVANT vacuum : l'ancienne version est encore lisible")
con.register("old", lire_delta("silver_agriculteurs", version=0))
print("  silver_agriculteurs v0 contient", AG, ":", con.sql(f"SELECT COUNT(*) FROM old WHERE agriculteur_id = '{AG}'").fetchone()[0] == 1)

titre("VACUUM : suppression physique des fichiers obsoletes")
for t in TABLES:
    dt = table_delta(t)
    supprimes = dt.vacuum(retention_hours=0, enforce_retention_duration=False, dry_run=False)
    print(f"  {t:22} {len(supprimes)} fichier(s) supprime(s)")

titre("Time travel APRES vacuum : les anciennes donnees ne sont plus accessibles")
try:
    old = lire_delta("silver_agriculteurs", version=0)
    con.register("old2", old)
    reste = con.sql(f"SELECT COUNT(*) FROM old2 WHERE agriculteur_id = '{AG}'").fetchone()[0]
    print("  lecture possible, lignes de l'agriculteur retrouvees :", reste)
except Exception as e:
    print("  lecture de la version 0 impossible :", type(e).__name__, "-", str(e).splitlines()[0][:150])
compter("ETAT FINAL")
