"""Outils communs : chemins, connexion DuckDB, macros SQL, helpers Delta."""
from pathlib import Path
import os
import duckdb

RACINE = Path(__file__).resolve().parent
DONNEES = RACINE / "donnees"
LAKE = RACINE / "lake"
LAKEHOUSE = RACINE / "lakehouse"
WAREHOUSE_DB = RACINE / "warehouse.duckdb"
TABLEAU_DE_BORD = RACINE / "tableau_de_bord"          # tout ce qui concerne la BI (Metabase, Superset)
GOLD_DUCKDB = TABLEAU_DE_BORD / "gold.duckdb"        # export des tables gold pour Superset
GOLD_SQLITE = TABLEAU_DE_BORD / "gold.sqlite"        # meme export en SQLite (Metabase, sans pilote supplementaire)

# Dates d'ingestion simulees (zone raw) : lot 1 = fichiers initiaux, lot 2 = resultats du laboratoire
# Metabase : identifiants lus dans les variables d'environnement du systeme (jamais ecrits dans le code ni passes
# en parametre de ligne de commande). Voir le README pour les definir.
METABASE_URL = os.environ.get("METABASE_URL", "http://localhost:3000")
METABASE_USER = os.environ.get("METABASE_USER")
METABASE_PASSWORD = os.environ.get("METABASE_PASSWORD")

D1 = "2025-02-01"
D2 = "2025-02-08"

SEUIL_EXTRA_VIERGE = 0.8      # acidite (%) <= 0.8 -> extra vierge
TEMP_MIN, TEMP_MAX = 0, 60    # plage plausible de temperature de malaxage (deg C)


def p(chemin):
    """Chemin au format POSIX (utilisable dans une requete SQL, meme sous Windows)."""
    return str(chemin).replace("\\", "/")


# Normalise la casse et les espaces d'une delegation : '  sfax sud ' -> 'Sfax Sud'
MACROS = r"""
CREATE OR REPLACE MACRO norm_deleg(x) AS
  array_to_string(
    list_transform(
      string_split(lower(regexp_replace(trim(x), '\s+', ' ', 'g')), ' '),
      w -> upper(substr(w, 1, 1)) || substr(w, 2)),
    ' ');
"""


def connecter(fichier=None):
    con = duckdb.connect(str(fichier) if fichier else ":memory:")
    con.execute(MACROS)
    return con


def csv_src(chemin, **opts):
    """Source SQL pour un CSV. Par defaut tout en VARCHAR (aucune interpretation)."""
    o = {"header": "true", "all_varchar": "true"}
    o.update(opts)
    args = ", ".join(f"{k}={v}" for k, v in o.items())
    return f"read_csv('{p(chemin)}', {args})"


def logs_src(chemin):
    """Source SQL pour un fichier texte libre : une ligne = une colonne `line`."""
    return f"read_csv('{p(chemin)}', columns={{'line': 'VARCHAR'}}, delim='\\x01', header=false)"


# Decoupage d'une ligne de log avec regexp_extract (schema-on-read)
LOG_PARSE = r"""
SELECT
  CAST(regexp_extract(line, '^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})', 1) AS TIMESTAMP) AS ts,
  regexp_extract(line, 'ligne=(\w+)', 1)      AS ligne,
  regexp_extract(line, 'machine=(\w+)', 1)    AS machine,
  regexp_extract(line, 'etat=(\w+)', 1)       AS etat,
  regexp_extract(line, 'code=([\w-]+)', 1)    AS code,
  CAST(regexp_extract(line, 'duree_s=(-?\d+)', 1) AS INTEGER) AS duree_s
FROM __SRC__
"""


def logs_parses(chemin):
    return LOG_PARSE.replace("__SRC__", logs_src(chemin))


# ---------- Helpers Delta Lake (phase 3) ----------
def arrow(rel):
    """Relation DuckDB -> table Arrow (compatible avec plusieurs versions de DuckDB)."""
    return rel.to_arrow_table() if hasattr(rel, "to_arrow_table") else rel.fetch_arrow_table()


def chemin_delta(nom):
    return str(LAKEHOUSE / nom)


def table_delta(nom, version=None):
    from deltalake import DeltaTable
    if version is None:
        return DeltaTable(chemin_delta(nom))
    return DeltaTable(chemin_delta(nom), version=version)


def lire_delta(nom, version=None):
    return table_delta(nom, version).to_pyarrow_table()


def ecrire_delta(nom, table, mode="overwrite", **kw):
    from deltalake import write_deltalake
    write_deltalake(chemin_delta(nom), table, mode=mode, **kw)


def enregistrer(con, *noms):
    """Rend les tables Delta interrogeables en SQL sous leur nom."""
    for n in noms:
        con.register(n, lire_delta(n))


def titre(texte):
    print("\n" + "=" * 78 + f"\n{texte}\n" + "=" * 78)
