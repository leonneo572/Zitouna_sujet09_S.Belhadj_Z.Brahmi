"""Cree dans Metabase (API REST, bibliotheque standard uniquement) :
  - la source de donnees "Zitouna gold" (tableau_de_bord/gold.sqlite), si elle n'existe pas ;
  - une collection "Zitouna Coop" avec les 15 cartes de cartes.py ;
  - le tableau de bord "Zitouna Coop - tableau de bord" avec les filtres Variete et Delegation (listes deroulantes).

Le script peut etre relance sans erreur : si le tableau de bord existe deja, il l'indique et s'arrete (code 0) sans rien
dupliquer ; avec --remplacer, l'ancien tableau de bord et ses cartes sont archives (recuperables dans la corbeille de
Metabase) puis recrees. Les cartes restees seules apres une execution interrompue sont archivees automatiquement.

Identifiants : variables d'environnement METABASE_USER et METABASE_PASSWORD (lues dans common.py ; jamais passees en
parametre). METABASE_URL est facultative (par defaut http://localhost:3000).

Usage (Metabase demarre, gold.sqlite genere par 07_gold.py) :
    python tableau_de_bord/creer_dashboard_metabase.py
Metabase dans Docker : --db /chemin/vu/par/le/conteneur/gold.sqlite (voir le README).
Metabase et ses fichiers (metabase.jar, metabase.db.*, plugins/) se trouvent dans ce meme dossier tableau_de_bord/.
Ecrit pour l'API de Metabase 0.47 ou plus recent ; en cas d'erreur le message de Metabase est affiche tel quel.
"""
import argparse, json, sys, time, uuid
import urllib.request, urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import METABASE_URL, METABASE_USER, METABASE_PASSWORD
from cartes import CARTES, FILTRES, COLONNE_FILTRE, TABLE_FILTRES, AFFICHAGE_MB

DOSSIER = Path(__file__).resolve().parent          # tableau_de_bord/
NOM_SOURCE = "Zitouna gold"
NOM_COLLECTION = "Zitouna Coop"
NOM_TABLEAU = "Zitouna Coop - tableau de bord"


class Metabase:
    def __init__(self, url, user, password):
        self.url = url.rstrip("/")
        self.session = self.appel("POST", "/api/session", {"username": user, "password": password}, auth=False)["id"]

    def appel(self, methode, chemin, corps=None, auth=True, tolerant=False):
        """tolerant=True : en cas d'erreur HTTP, affiche un avertissement et renvoie None au lieu d'arreter."""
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
            detail = e.read().decode()[:600]
            if tolerant:
                print(f"  avertissement : Metabase {e.code} sur {methode} {chemin} (ignore) : {detail[:160]}")
                return None
            sys.exit(f"Erreur Metabase {e.code} sur {methode} {chemin} : {detail}")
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
        # liste deroulante : valeurs du champ mises en cache, puis analyse des valeurs.
        # Ces appels sont facultatifs (Metabase peut refuser la reanalyse, par exemple pendant la synchronisation) :
        # on continue en cas d'echec, puis on verifie que la liste contient bien des valeurs.
        mb.appel("PUT", f"/api/field/{fid}", {"has_field_values": "list"}, tolerant=True)
        mb.appel("POST", f"/api/field/{fid}/rescan_values", tolerant=True)
        v = mb.appel("GET", f"/api/field/{fid}/values", tolerant=True)
        n = len(v.get("values", [])) if isinstance(v, dict) else 0
        if n:
            print(f"  liste deroulante '{colonne}' : {n} valeur(s)")
        else:
            print(f"  attention : aucune valeur pour '{colonne}' pour l'instant. Si la liste reste vide : Administration > "
                  f"Modele de donnees > {TABLE_FILTRES} > {colonne} > Afficher les valeurs = Liste de valeurs > Reanalyser les valeurs.")
        resultat[nom] = fid
    return resultat


def elements(mb, coll, modele):
    """Elements (cartes ou tableaux de bord) non archives d'une collection."""
    r = mb.appel("GET", f"/api/collection/{coll}/items?models={modele}")
    liste = r["data"] if isinstance(r, dict) else r
    return [i for i in liste if i.get("model", modele) == modele]


def archiver(mb, modele, ident):
    mb.appel("PUT", f"/api/{modele}/{ident}", {"archived": True})


def collection(mb):
    for c in mb.appel("GET", "/api/collection"):
        if c.get("name") == NOM_COLLECTION and not c.get("archived") and c.get("location") == "/":
            return c["id"]
    return mb.appel("POST", "/api/collection", {"name": NOM_COLLECTION, "color": "#6B8E23"})["id"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default=METABASE_URL, help="adresse de Metabase (defaut : variable METABASE_URL ou http://localhost:3000)")
    ap.add_argument("--remplacer", action="store_true",
                    help="si le tableau de bord existe deja, l'archiver avec ses cartes puis le recreer")
    ap.add_argument("--db", default=str(DOSSIER / "gold.sqlite"), help="chemin de gold.sqlite VU PAR Metabase")
    a = ap.parse_args()

    if not (DOSSIER / "gold.sqlite").exists():
        sys.exit("tableau_de_bord/gold.sqlite introuvable : lancez d'abord python phase3_lakehouse/07_gold.py")

    if not METABASE_USER or not METABASE_PASSWORD:
        sys.exit("Variables d'environnement METABASE_USER et METABASE_PASSWORD absentes : definissez-les (voir le README), "
                 "puis ouvrez un nouveau terminal.")
    mb = Metabase(a.url, METABASE_USER, METABASE_PASSWORD)
    db_id = trouver_ou_creer_source(mb, a.db)
    coll = collection(mb)
    champ = champs_filtres(mb, db_id)

    # tableau de bord deja present : ne rien dupliquer, ne pas echouer
    existants = [d for d in elements(mb, coll, "dashboard") if d["name"] == NOM_TABLEAU]
    if existants and not a.remplacer:
        print(f"Le tableau de bord '{NOM_TABLEAU}' existe deja : {a.url}/dashboard/{existants[0]['id']}")
        print("Rien n'a ete modifie. Relancer avec --remplacer pour le recreer (l'ancien est archive, pas supprime).")
        return
    for d in existants:
        archiver(mb, "dashboard", d["id"])
        print(f"Ancien tableau de bord archive (id {d['id']})")
    titres = {c["titre"] for c in CARTES}
    anciennes = [k for k in elements(mb, coll, "card") if k["name"] in titres]
    for k in anciennes:
        archiver(mb, "card", k["id"])
    if anciennes:
        print(f"{len(anciennes)} ancienne(s) carte(s) archivee(s) avant recreation")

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
