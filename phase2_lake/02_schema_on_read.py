"""Phase 2 - Etape 2 : schema-on-read. Le schema est decide au moment de la lecture, pas au stockage."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import *

con = connecter()
raw = LAKE / "raw"

titre("CSV : lecture avec la partition date_ingestion (hive_partitioning)")
con.sql(f"""
SELECT apport_id, variete, poids, unite, date_ingestion
FROM read_csv('{p(raw)}/erp/apports/*/*.csv', header=true, hive_partitioning=true)
LIMIT 5
""").show()
con.sql(f"""
SELECT unite, COUNT(*) AS n
FROM read_csv('{p(raw)}/erp/apports/*/*.csv', header=true) GROUP BY unite
""").show()

titre("JSON : acces a un champ imbrique (mesures.temperature_malaxage) et a la liste alertes")
con.sql(f"""
SELECT lot_id, mesures.temperature_malaxage AS temperature, mesures.duree_min AS duree_min,
       resultats.litres_huile AS litres, resultats.acidite AS acidite, alertes
FROM read_json('{p(raw)}/iot/capteurs/*/capteurs.json') LIMIT 5
""").show()
con.sql(f"""
SELECT a AS alerte, COUNT(*) AS n
FROM (SELECT UNNEST(alertes) AS a FROM read_json('{p(raw)}/iot/capteurs/*/capteurs.json')) GROUP BY a
""").show()

titre("LOGS : texte libre decoupe avec regexp_extract")
fichier_log = raw / "automates" / "logs" / f"date_ingestion={D1}" / "automates.log"
con.sql(f"SELECT * FROM ({logs_parses(fichier_log)}) LIMIT 8").show()
