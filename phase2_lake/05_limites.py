"""Phase 2 - Etape 5 : trois limites du data lake, demontrees sur nos donnees.
Les demonstrations travaillent sur une COPIE (lake/demo_limites) pour ne pas abimer la zone curated."""
import shutil, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import *
import duckdb

con = connecter()
orig = LAKE / "curated" / "apports" / f"date_ingestion={D1}" / "apports.parquet"
demo = LAKE / "demo_limites"
if demo.exists():
    shutil.rmtree(demo)
demo.mkdir(parents=True)
fichier = demo / "apports.parquet"
shutil.copy2(orig, fichier)

titre("Limite 1 - Doublons non corriges : le Parquet reprend le CSV a l'identique")
con.sql(f"""
SELECT COUNT(*) AS lignes, COUNT(DISTINCT apport_id) AS apports_distincts,
       COUNT(*) - COUNT(DISTINCT apport_id) AS doublons
FROM read_parquet('{p(fichier)}')
""").show()
print("Rien n'empeche l'ecriture de ces doublons, et ils faussent tonnes et rendements (cf. 04_analyse_croisee.py).")

titre("Limite 2 - Pas d'UPDATE : un fichier Parquet est immuable")
con.execute(f"CREATE VIEW apports_lake AS SELECT * FROM read_parquet('{p(fichier)}')")
try:
    con.execute("UPDATE apports_lake SET prix_kg = 1.7 WHERE variete = 'Chemlali'")
    print("UPDATE accepte (inattendu)")
except duckdb.Error as e:
    print("UPDATE refuse :", str(e).splitlines()[0])
print("Seule solution : relire tout le fichier et le reecrire en entier avec la valeur modifiee.")
avant = con.sql(f"SELECT variete, MIN(prix_kg) AS prix_min, MAX(prix_kg) AS prix_max FROM read_parquet('{p(fichier)}') GROUP BY variete ORDER BY variete").fetchall()
print("Prix avant reecriture :", avant)

titre("Limite 3 - Pas d'historique : apres reecriture, l'ancien prix a disparu")
tmp = demo / "apports_v2.parquet"
con.execute(f"""
COPY (SELECT * REPLACE (CASE WHEN variete = 'Chemlali' THEN 1.7 ELSE prix_kg END AS prix_kg)
      FROM read_parquet('{p(fichier)}')) TO '{p(tmp)}' (FORMAT parquet)
""")
tmp.replace(fichier)               # on remplace le fichier d'origine
apres = con.sql(f"SELECT variete, MIN(prix_kg) AS prix_min, MAX(prix_kg) AS prix_max FROM read_parquet('{p(fichier)}') GROUP BY variete ORDER BY variete").fetchall()
print("Prix apres reecriture :", apres)
print("Aucune commande ne permet de relire 'les apports tels qu'ils etaient hier' : pas de versions, pas de journal.")
print("Fichiers presents :", sorted(f.name for f in demo.iterdir()))
