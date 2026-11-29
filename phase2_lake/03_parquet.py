"""Phase 2 - Etape 3 : conversion de la table de faits (apports) en Parquet.
Conversion fidele : on ne nettoie pas ici (le lake garde la donnee brute)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import *

con = connecter()
src = LAKE / "raw" / "erp" / "apports" / f"date_ingestion={D1}" / "apports.csv"
dest = LAKE / "curated" / "apports" / f"date_ingestion={D1}"
dest.mkdir(parents=True, exist_ok=True)
con.execute(f"""
COPY (SELECT * FROM read_csv('{p(src)}', header=true))
TO '{p(dest / 'apports.parquet')}' (FORMAT parquet, COMPRESSION zstd)
""")
print(f"CSV     : {src.stat().st_size:>8} octets")
print(f"Parquet : {(dest / 'apports.parquet').stat().st_size:>8} octets")
con.sql(f"DESCRIBE SELECT * FROM read_parquet('{p(dest / 'apports.parquet')}')").show()
con.sql(f"SELECT COUNT(*) AS lignes FROM read_parquet('{p(dest / 'apports.parquet')}')").show()
