"""Phase 0 - Decouverte et audit des donnees (lecture seule, aucun fichier modifie)."""
from common import *

con = connecter()
D = DONNEES

SOURCES = {
    "apports.csv":      csv_src(D / "apports.csv", all_varchar="false"),
    "agriculteurs.csv": csv_src(D / "agriculteurs.csv", all_varchar="false"),
    "parcelles.csv":    csv_src(D / "parcelles.csv", all_varchar="false"),
    "capteurs.json":    f"read_json('{p(D / 'capteurs.json')}')",
    "analyses_labo_lot2.csv": csv_src(D / "analyses_labo_lot2.csv", all_varchar="false"),
    "automates.log":    logs_src(D / "automates.log"),
}

titre("1. Structure de chaque fichier : lignes, colonnes, types")
for nom, src in SOURCES.items():
    n = con.sql(f"SELECT COUNT(*) FROM {src}").fetchone()[0]
    print(f"\n--- {nom} : {n} lignes")
    con.sql(f"SELECT column_name, column_type FROM (DESCRIBE SELECT * FROM {src})").show()

# Vues de travail (types detectes) pour les requetes d'audit
con.execute(f"CREATE VIEW ap  AS SELECT * FROM {SOURCES['apports.csv']}")
con.execute(f"CREATE VIEW ag  AS SELECT * FROM {SOURCES['agriculteurs.csv']}")
con.execute(f"CREATE VIEW pa  AS SELECT * FROM {SOURCES['parcelles.csv']}")
con.execute(f"CREATE VIEW cap AS SELECT * FROM {SOURCES['capteurs.json']}")
con.execute(f"CREATE VIEW lab AS SELECT * FROM {SOURCES['analyses_labo_lot2.csv']}")
con.execute(f"CREATE VIEW lg  AS {logs_parses(D / 'automates.log')}")

titre("2. Recherche des erreurs : une requete par type de defaut")
controles = [
    # (fichier, colonne, defaut, requete -> nombre de lignes touchees)
    ("apports.csv", "apport_id", "doublons (lignes en trop)",
     "SELECT COUNT(*) - COUNT(DISTINCT apport_id) FROM ap"),
    ("apports.csv", "unite/poids", "poids en quintaux (unite = 'q') au lieu de kg",
     "SELECT COUNT(*) FROM ap WHERE lower(trim(unite)) = 'q'"),
    ("apports.csv", "toutes", "valeurs vides",
     "SELECT COUNT(*) FROM ap WHERE apport_id IS NULL OR trim(CAST(poids AS VARCHAR)) = '' OR variete IS NULL "
     "OR lot_id IS NULL OR parcelle_id IS NULL OR agriculteur_id IS NULL"),
    ("apports.csv", "poids", "valeurs impossibles (poids <= 0)",
     "SELECT COUNT(*) FROM ap WHERE poids <= 0"),
    ("apports.csv", "date", "dates qui ne sont pas AAAA-MM-JJ",
     "SELECT COUNT(*) FROM ap WHERE TRY_CAST(date AS DATE) IS NULL"),
    ("apports.csv", "agriculteur_id", "identifiants sans correspondance (agriculteurs)",
     "SELECT COUNT(*) FROM ap WHERE agriculteur_id NOT IN (SELECT agriculteur_id FROM ag)"),
    ("apports.csv", "parcelle_id", "identifiants sans correspondance (parcelles)",
     "SELECT COUNT(*) FROM ap WHERE parcelle_id NOT IN (SELECT parcelle_id FROM pa)"),
    ("apports.csv", "lot_id", "identifiants sans correspondance (capteurs.json)",
     "SELECT COUNT(*) FROM ap WHERE lot_id NOT IN (SELECT lot_id FROM cap)"),
    ("agriculteurs.csv", "agriculteur_id", "doublons",
     "SELECT COUNT(*) - COUNT(DISTINCT agriculteur_id) FROM ag"),
    ("agriculteurs.csv", "delegation", "casse ou espaces incoherents",
     "SELECT COUNT(*) FROM ag WHERE delegation <> norm_deleg(delegation)"),
    ("agriculteurs.csv", "delegation", "  dont espaces en debut/fin",
     "SELECT COUNT(*) FROM ag WHERE delegation <> trim(delegation)"),
    ("parcelles.csv", "parcelle_id", "doublons",
     "SELECT COUNT(*) - COUNT(DISTINCT parcelle_id) FROM pa"),
    ("parcelles.csv", "surface/age", "valeurs impossibles (<= 0)",
     "SELECT COUNT(*) FROM pa WHERE surface_ha <= 0 OR age_oliviers <= 0"),
    ("parcelles.csv", "irrigation", "modalites hors {oui, non}",
     "SELECT COUNT(*) FROM pa WHERE irrigation NOT IN ('oui', 'non')"),
    ("parcelles.csv", "agriculteur_id", "identifiants sans correspondance",
     "SELECT COUNT(*) FROM pa WHERE agriculteur_id NOT IN (SELECT agriculteur_id FROM ag)"),
    ("capteurs.json", "lot_id", "doublons",
     "SELECT COUNT(*) - COUNT(DISTINCT lot_id) FROM cap"),
    ("capteurs.json", "mesures.temperature_malaxage", "temperatures impossibles (hors 0-60 C : -999, 300)",
     f"SELECT COUNT(*) FROM cap WHERE mesures.temperature_malaxage NOT BETWEEN {TEMP_MIN} AND {TEMP_MAX}"),
    ("capteurs.json", "resultats.acidite", "valeurs vides (analyse en attente)",
     "SELECT COUNT(*) FROM cap WHERE resultats.acidite IS NULL"),
    ("capteurs.json", "resultats.litres_huile", "valeurs vides ou <= 0",
     "SELECT COUNT(*) FROM cap WHERE resultats.litres_huile IS NULL OR resultats.litres_huile <= 0"),
    ("analyses_labo_lot2.csv", "lot_id", "lots sans correspondance (capteurs.json)",
     "SELECT COUNT(*) FROM lab WHERE lot_id NOT IN (SELECT lot_id FROM cap)"),
    ("analyses_labo_lot2.csv", "lot_id", "lots deja analyses dans capteurs.json",
     "SELECT COUNT(*) FROM lab WHERE lot_id IN (SELECT lot_id FROM cap WHERE resultats.acidite IS NOT NULL)"),
    ("automates.log", "ligne entiere", "lignes qui ne respectent pas le format attendu",
     "SELECT COUNT(*) FROM lg WHERE ts IS NULL OR ligne = '' OR machine = '' OR etat NOT IN ('ARRET','MARCHE')"),
    ("automates.log", "duree_s", "durees negatives",
     "SELECT COUNT(*) FROM lg WHERE duree_s < 0"),
]
print(f"{'fichier':24} {'colonne':30} {'defaut':58} lignes")
for f, c, d, q in controles:
    print(f"{f:24} {c:30} {d:58} {con.sql(q).fetchone()[0]:>5}")

titre("3. Detail utile : repartition des unites et des delegations")
con.sql("SELECT unite, COUNT(*) AS n, MIN(poids) AS min_poids, MAX(poids) AS max_poids FROM ap GROUP BY unite").show()
con.sql("SELECT delegation, COUNT(*) AS n FROM ag GROUP BY delegation ORDER BY lower(trim(delegation)), delegation").show()
con.sql("SELECT COUNT(DISTINCT norm_deleg(delegation)) AS delegations_apres_normalisation FROM ag").show()
con.sql("""SELECT mesures.temperature_malaxage AS temperature, COUNT(*) AS n FROM cap
           WHERE mesures.temperature_malaxage NOT BETWEEN 0 AND 60 GROUP BY 1 ORDER BY 1""").show()
