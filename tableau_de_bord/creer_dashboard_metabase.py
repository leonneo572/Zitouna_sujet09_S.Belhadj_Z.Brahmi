"""Cree dans Metabase (API REST, bibliotheque standard uniquement) :
  - la source de donnees "Zitouna gold" (gold.sqlite), si elle n'existe pas ;
  - une collection "Zitouna Coop" avec les 15 cartes de cartes.py ;
  - le tableau de bord "Zitouna Coop - tableau de bord" avec les filtres Variete et Delegation (listes deroulantes).

Usage (Metabase demarre sur http://localhost:3000, gold.sqlite genere par 07_gold.py) :
    python tableau_de_bord/creer_dashboard_metabase.py --user vous@exemple.com --password MOT_DE_PASSE
Metabase dans Docker : --db /chemin/vu/par/le/conteneur/gold.sqlite (voir le README).
Ecrit pour l'API de Metabase 0.47 ou plus recent ; en cas d'erreur le message de Metabase est affiche tel quel.
"""
import argparse, json, sys, time, uuid
import urllib.request, urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cartes import CARTES, FILTRES, COLONNE_FILTRE, TABLE_FILTRES, AFFICHAGE_MB

RACINE = Path(__file__).resolve().parents[1]
NOM_SOURCE = "Zitouna gold"
NOM_COLLECTION = "Zitouna Coop"
NOM_TABLEAU = "Zitouna Coop - tableau de bord"


class Metabase:
    def __init__(self, url, user, password):
        self.url = url.rstrip("/")
        self.session = self.appel("POST", "/api/session", {"username": user, "password": password}, auth=False)["id"]

    def appel(self, methode, chemin, corps=None, auth=True):
        req = urllib.request.Request(self.url + chemin, method=methode,
                                     data=json.dumps(corps).encode() if corps is not None else None)
        req.add_header("Content-Type", "application/json")
        if auth:
            req.add_header("X-Metabase-Session", self.session)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                texte = r.read().decode()
                return json.loads(texte) if texte else {}
        except urllib.error.HTTPError as e:
            sys.exit(f"Erreur Metabase {e.code} sur {methode} {chemin} : {e.read().decode()[:600]}")
        except urllib.error.URLError as e:
            sys.exit(f"Metabase injoignable ({self.url}) : {e.reason}")


def trouver_ou_creer_source(mb, chemin_db):
    liste = mb.appel("GET", "/api/database")
    liste = liste["data"] if isinstance(liste, dict) else liste
    for d in liste:
        if d["name"] == NOM_SOURCE:
            print("Source de donnees existante :", NOM_SOURCE, f"(id {d['id']})")
            return d["id"]
    d = mb.appel("POST", "/api/database", {"engine": "sqlite", "name": NOM_SOURCE, "details": {"db": chemin_db},
                                           "is_full_sync": True, "is_on_demand": False})
    print("Source de donnees creee :", NOM_SOURCE, f"(id {d['id']}) -> {chemin_db}")
    return d["id"]


def champs_filtres(mb, db_id):
    """Identifiants Metabase des colonnes filtrables ; attend la fin de la synchronisation de la base."""
    for essai in range(30):
        meta = mb.appel("GET", f"/api/database/{db_id}/metadata")
        tables = {t["name"].lower(): t for t in meta.get("tables", [])}
        t = tables.get(TABLE_FILTRES)
        if t and t.get("fields"):
            ids = {f["name"].lower(): f["id"] for f in t["fields"]}
            break
        if essai == 5:
            mb.appel("POST", f"/api/database/{db_id}/sync_schema")
        print("  attente de la synchronisation de la base ...")
        time.sleep(2)
    else:
        sys.exit(f"Table {TABLE_FILTRES} introuvable dans Metabase apres 60 s : verifier le chemin de gold.sqlite (--db).")
    resultat = {}
    for nom, colonne in COLONNE_FILTRE.items():
        fid = ids[colonne]
        # liste deroulante : valeurs du champ mises en cache, puis analyse des valeurs
        mb.appel("PUT", f"/api/field/{fid}", {"has_field_values": "list"})
        mb.appel("POST", f"/api/field/{fid}/rescan_values")
        resultat[nom] = fid
    return resultat


def collection(mb):
    for c in mb.appel("GET", "/api/collection"):
        if c.get("name") == NOM_COLLECTION and not c.get("archived") and c.get("location") == "/":
            return c["id"]
    return mb.appel("POST", "/api/collection", {"name": NOM_COLLECTION, "color": "#6B8E23"})["id"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default="http://localhost:3000")
    ap.add_argument("--user", required=True)
    ap.add_argument("--password", required=True)
    ap.add_argument("--db", default=str(RACINE / "gold.sqlite"), help="chemin de gold.sqlite VU PAR Metabase")
    a = ap.parse_args()

    if not (RACINE / "gold.sqlite").exists():
        sys.exit("gold.sqlite introuvable : lancez d'abord python phase3_lakehouse/07_gold.py")

    mb = Metabase(a.url, a.user, a.password)
    db_id = trouver_ou_creer_source(mb, a.db)
    coll = collection(mb)
    champ = champs_filtres(mb, db_id)

    # un identifiant par filtre (variable de requete + parametre de tableau de bord)
    param_id = {nom: uuid.uuid4().hex[:8] for nom in FILTRES}
    cartes_creees = {}
    for c in CARTES:
        # filtre de champ : Metabase affiche une liste deroulante des valeurs de la colonne
        tags = {nom: {"id": str(uuid.uuid4()), "name": nom, "display-name": FILTRES[nom], "type": "dimension",
                      "dimension": ["field", champ[nom], None], "widget-type": "string/=", "required": False}
                for nom in c["filtres"]}
        r = mb.appel("POST", "/api/card", {
            "name": c["titre"], "display": AFFICHAGE_MB[c["type"]], "collection_id": coll,
            "visualization_settings": {},
            "dataset_query": {"type": "native", "database": db_id, "native": {"query": c["sql"], "template-tags": tags}}})
        cartes_creees[c["id"]] = r["id"]
        print(f"  carte {r['id']:>4} : {c['titre']}")

    parametres = [{"id": param_id[n], "name": FILTRES[n], "slug": n, "type": "string/="} for n in FILTRES]
    d = mb.appel("POST", "/api/dashboard", {"name": NOM_TABLEAU, "collection_id": coll, "parameters": parametres})
    dash_id = d["id"]

    dashcards = []
    for k, c in enumerate(CARTES):
        col, row, w, h = c["pos"]
        dashcards.append({
            "id": -(k + 1), "card_id": cartes_creees[c["id"]], "col": col, "row": row, "size_x": w, "size_y": h,
            "visualization_settings": {},
            "parameter_mappings": [{"parameter_id": param_id[n], "card_id": cartes_creees[c["id"]],
                                    "target": ["dimension", ["template-tag", n]]} for n in c["filtres"]]})
    mb.appel("PUT", f"/api/dashboard/{dash_id}", {"dashcards": dashcards})
    print(f"\nTableau de bord cree : {a.url}/dashboard/{dash_id}")


if __name__ == "__main__":
    main()
