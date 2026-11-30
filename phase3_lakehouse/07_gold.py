"""Phase 3 - Gold : tables metier pretes pour la BI (reconstruites a partir de silver).
gold_rendement, gold_qualite_huile, gold_arrets_machines, puis analyses pandas (gold_temperature_acidite)
et generation du rapport HTML rapport_gold.html."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import *

con = connecter()
enregistrer(con, "silver_apports", "silver_lots", "silver_logs")

# 1) Rendement (litres d'huile par tonne) par variete et par delegation.
#    Les litres d'un lot sont repartis entre ses apports au prorata du poids.
ecrire_delta("gold_rendement", arrow(con.sql("""
WITH kg_lot AS (SELECT lot_id, SUM(poids_kg) AS kg FROM silver_apports GROUP BY lot_id)
SELECT a.variete, a.delegation,
       ROUND(SUM(a.poids_kg) / 1000, 2)                                   AS tonnes_olives,
       ROUND(SUM(l.litres_huile * a.poids_kg / k.kg), 1)                   AS litres_huile,
       ROUND(SUM(l.litres_huile * a.poids_kg / k.kg) / (SUM(a.poids_kg) / 1000), 1) AS rendement_l_par_t
FROM silver_apports a JOIN kg_lot k ON k.lot_id = a.lot_id JOIN silver_lots l ON l.lot_id = a.lot_id
GROUP BY a.variete, a.delegation""")))

# 2) Qualite de l'huile : part extra vierge (acidite <= 0.8 %) par mois, plus une ligne pour toute la saison
ecrire_delta("gold_qualite_huile", arrow(con.sql(f"""
WITH l AS (SELECT substr(date_lot, 1, 7) AS mois, litres_huile, acidite FROM silver_lots),
par_mois AS (
  SELECT mois, COUNT(*) AS nb_lots, COUNT(acidite) AS nb_lots_analyses, SUM(litres_huile) AS litres_total,
         COALESCE(SUM(litres_huile) FILTER (WHERE acidite <= {SEUIL_EXTRA_VIERGE}), 0) AS litres_extra_vierge,
         SUM(litres_huile) FILTER (WHERE acidite IS NOT NULL) AS litres_analyses
  FROM l GROUP BY mois),
saison AS (
  SELECT 'SAISON' AS mois, SUM(nb_lots), SUM(nb_lots_analyses), SUM(litres_total), SUM(litres_extra_vierge), SUM(litres_analyses)
  FROM par_mois)
SELECT mois, CAST(nb_lots AS BIGINT) AS nb_lots, CAST(nb_lots_analyses AS BIGINT) AS nb_lots_analyses,
       ROUND(litres_total, 1) AS litres_total, ROUND(litres_extra_vierge, 1) AS litres_extra_vierge,
       ROUND(100.0 * litres_extra_vierge / litres_analyses, 1) AS part_extra_vierge_pct
FROM (SELECT * FROM par_mois UNION ALL SELECT * FROM saison) ORDER BY mois""")))

# 3) Disponibilite des machines : temps d'arret par machine, ligne et cause
ecrire_delta("gold_arrets_machines", arrow(con.sql("""
SELECT machine, ligne, code AS cause, COUNT(*) AS nb_arrets,
       ROUND(SUM(duree_s) / 3600.0, 2) AS heures_arret,
       ROUND(AVG(duree_s) / 60.0, 1)   AS duree_moyenne_min
FROM silver_logs WHERE etat = 'ARRET' GROUP BY machine, ligne, code""")))

titre("Tables gold")
for n, q in [("gold_rendement", "SELECT * FROM gold_rendement ORDER BY variete, delegation"),
             ("gold_qualite_huile", "SELECT * FROM gold_qualite_huile ORDER BY mois"),
             ("gold_arrets_machines", "SELECT * FROM gold_arrets_machines ORDER BY machine, ligne, cause")]:
    con.register(n, lire_delta(n))
    print(f"\n--- {n}")
    con.sql(q).show(max_rows=40)
print("Rendement global (l/t) :", con.sql("SELECT ROUND(SUM(litres_huile) / SUM(tonnes_olives), 1) FROM gold_rendement").fetchone()[0])
print("Heures d'arret totales :", con.sql("SELECT ROUND(SUM(heures_arret), 2) FROM gold_arrets_machines").fetchone()[0])


# ---------------------------------------------------------------------------------------------
# Rapport HTML : synthese des trois tables gold dans un fichier unique (rapport_gold.html)
# ---------------------------------------------------------------------------------------------
import html
from datetime import datetime
import numpy as np
import pandas as pd

RAPPORT = RACINE / "rapport_gold.html"
rend = lire_delta("gold_rendement").to_pylist()
qual = lire_delta("gold_qualite_huile").to_pylist()
arrets = lire_delta("gold_arrets_machines").to_pylist()

def fmt(x, nd=1):
    return f"{x:,.{nd}f}".replace(",", " ").replace(".", ",")

def tableau(entetes, lignes):
    th = "".join(f"<th>{html.escape(e)}</th>" for e in entetes)
    tr = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in l) + "</tr>" for l in lignes)
    return f"<div class='scroll'><table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>"

def barre(valeur, maximum, couleur="var(--accent)"):
    pct = 0 if not maximum else max(0, min(100, 100 * valeur / maximum))
    return f"<div class='barre'><span style='width:{pct:.1f}%;background:{couleur}'></span></div>"

tonnes = sum(r["tonnes_olives"] for r in rend)
litres = sum(r["litres_huile"] for r in rend)
rend_global = litres / tonnes if tonnes else 0
saison = next((q for q in qual if q["mois"] == "SAISON"), None)
heures = sum(a["heures_arret"] for a in arrets)
nb_arrets = sum(a["nb_arrets"] for a in arrets)

kpis = [
    ("Olives collectées", f"{fmt(tonnes)} t"),
    ("Huile produite", f"{fmt(litres, 0)} L"),
    ("Rendement moyen", f"{fmt(rend_global)} L/t"),
    ("Huile extra vierge", f"{fmt(saison['part_extra_vierge_pct'])} %" if saison else "n/d"),
    ("Arrêts machines", f"{fmt(heures, 2)} h ({nb_arrets} arrêts)"),
]
kpi_html = "".join(f"<div class='kpi'><div class='kv'>{v}</div><div class='kl'>{html.escape(k)}</div></div>" for k, v in kpis)

# rendement par variete / delegation (barres = ecart au maximum observe)
rmax = max((r["rendement_l_par_t"] for r in rend), default=0)
rend_tri = sorted(rend, key=lambda r: (r["variete"], -r["rendement_l_par_t"]))
t_rend = tableau(
    ["Variété", "Délégation", "Tonnes", "Litres", "Rendement (L/t)", ""],
    [[html.escape(r["variete"]), html.escape(r["delegation"] or "-"), fmt(r["tonnes_olives"]),
      fmt(r["litres_huile"], 0), fmt(r["rendement_l_par_t"]), barre(r["rendement_l_par_t"], rmax)] for r in rend_tri])

t_qual = tableau(
    ["Période", "Lots", "Lots analysés", "Litres", "Litres extra vierge", "Part extra vierge (%)", ""],
    [[html.escape(q["mois"]), q["nb_lots"], q["nb_lots_analyses"], fmt(q["litres_total"], 0),
      fmt(q["litres_extra_vierge"], 0), fmt(q["part_extra_vierge_pct"]),
      barre(q["part_extra_vierge_pct"], 100, "var(--ok)")] for q in qual])

hmax = max((a["heures_arret"] for a in arrets), default=0)
arrets_tri = sorted(arrets, key=lambda a: -a["heures_arret"])
t_arr = tableau(
    ["Machine", "Ligne", "Cause", "Arrêts", "Heures d'arrêt", "Durée moyenne (min)", ""],
    [[html.escape(a["machine"]), html.escape(a["ligne"]), html.escape(a["cause"]), a["nb_arrets"],
      fmt(a["heures_arret"], 2), fmt(a["duree_moyenne_min"]), barre(a["heures_arret"], hmax, "var(--warn)")]
     for a in arrets_tri])


# ---------------------------------------------------------------------------------------------
# Analyses complementaires avec pandas (a partir des tables silver, apres MERGE et anonymisation)
# ---------------------------------------------------------------------------------------------
titre("Analyses pandas")
ap = lire_delta("silver_apports").to_pandas()
lots = lire_delta("silver_lots").to_pandas()
parc = lire_delta("silver_parcelles").to_pandas()[["parcelle_id", "surface_ha", "age_oliviers", "irrigation"]]

# A. Temperature de malaxage et acidite (question 3), lots complets uniquement
ta = lots.dropna(subset=["temperature_malaxage", "acidite"]).copy()
pearson = ta["temperature_malaxage"].corr(ta["acidite"])
# Spearman = Pearson des rangs (evite la dependance a scipy)
spearman = ta["temperature_malaxage"].rank().corr(ta["acidite"].rank())
pente, ordonnee = np.polyfit(ta["temperature_malaxage"], ta["acidite"], 1)
t_limite = (SEUIL_EXTRA_VIERGE - ordonnee) / pente if pente > 0 else float("nan")
ta["classe"] = pd.cut(ta["temperature_malaxage"], [-1, 25, 28, 31, 100],
                      labels=["<= 25 C", "25-28 C", "28-31 C", "> 31 C"])
classes = (ta.groupby("classe", observed=True)
             .agg(lots=("acidite", "size"), acidite_moyenne=("acidite", "mean"),
                  part_extra=("acidite", lambda a: 100 * (a <= SEUIL_EXTRA_VIERGE).mean()))
             .round(3).reset_index())
classes["classe"] = classes["classe"].astype(str)
print(f"n={len(ta)}  Pearson={pearson:.3f}  Spearman={spearman:.3f}  pente={pente:.4f}  seuil 0.8% vers {t_limite:.1f} C")
print(classes.to_string(index=False))
# 4e table gold : acidite par classe de temperature
ecrire_delta("gold_temperature_acidite", classes.rename(columns={"classe": "classe_temperature"}))

# B. Rendement par irrigation et par tranche d'age des oliviers (litres du lot repartis au prorata du poids)
ap["kg_lot"] = ap.groupby("lot_id")["poids_kg"].transform("sum")
x = ap.merge(lots[["lot_id", "litres_huile"]], on="lot_id").merge(parc, on="parcelle_id", how="left")
x["litres"] = x["litres_huile"] * x["poids_kg"] / x["kg_lot"]
x["tranche_age"] = pd.cut(x["age_oliviers"], [0, 30, 60, 90, 200], labels=["<= 30 ans", "31-60 ans", "61-90 ans", "> 90 ans"])
def rendement(df, col):
    g = df.groupby(col, observed=True).agg(tonnes=("poids_kg", lambda s: s.sum() / 1000), litres=("litres", "sum"))
    g["rendement"] = g["litres"] / g["tonnes"]
    return g.round(1).reset_index()
par_irrig = rendement(x, "irrigation")
par_age = rendement(x, "tranche_age")
par_age["tranche_age"] = par_age["tranche_age"].astype(str)
print(par_irrig.to_string(index=False)); print(par_age.to_string(index=False))

# C. Livraisons par semaine
ap["date"] = pd.to_datetime(ap["date"])
hebdo = (ap.set_index("date").resample("W-SUN")
           .agg(livraisons=("apport_id", "size"), tonnes=("poids_kg", lambda s: s.sum() / 1000))
           .round(1).reset_index())
hebdo["semaine_du"] = (hebdo["date"] - pd.Timedelta(days=6)).dt.strftime("%d/%m/%Y")
hebdo = hebdo[["semaine_du", "livraisons", "tonnes"]]
# 5e table gold : livraisons par semaine (date ISO pour trier correctement dans un outil BI)
ecrire_delta("gold_livraisons_hebdo", hebdo.assign(
    semaine_debut=pd.to_datetime(hebdo["semaine_du"], format="%d/%m/%Y").dt.strftime("%Y-%m-%d"))
    [["semaine_debut", "livraisons", "tonnes"]])
print(hebdo.to_string(index=False))

# D. Lots atypiques : rendement du lot a plus de 2 ecarts-types de la moyenne
rl = ap.groupby("lot_id").agg(kg=("poids_kg", "sum")).reset_index().merge(lots[["lot_id", "litres_huile", "date_lot"]], on="lot_id")
rl["rendement"] = rl["litres_huile"] / (rl["kg"] / 1000)
rl["z"] = (rl["rendement"] - rl["rendement"].mean()) / rl["rendement"].std()
atypiques = rl[rl["z"].abs() > 2].sort_values("z").round(2)
print(f"Lots atypiques (|z| > 2) : {len(atypiques)}")
print(atypiques.to_string(index=False))


def df_tab(df, entetes=None):
    return tableau(entetes or list(df.columns),
                   [[html.escape(str(c)) if isinstance(c, str) else fmt(c, 1 if isinstance(c, float) else 0) for c in r]
                    for r in df.itertuples(index=False)])

pandas_html = f"""
<h2>Analyses complémentaires (pandas)</h2>
<h3>Température de malaxage et acidité</h3>
<p>Sur {len(ta)} lots (température valide et acidité connue) : corrélation de Pearson <b>{fmt(pearson, 3)}</b>,
de Spearman <b>{fmt(spearman, 3)}</b>. Chaque degré supplémentaire ajoute environ <b>{fmt(pente, 3)}</b> point d'acidité ;
la limite extra vierge ({SEUIL_EXTRA_VIERGE} %) est atteinte vers <b>{fmt(t_limite)} °C</b>.</p>
{df_tab(classes, ["Classe de température", "Lots", "Acidité moyenne (%)", "Part extra vierge (%)"])}
<p class="note">Une corrélation n'établit pas une causalité : maturité des olives et délai avant trituration peuvent intervenir.</p>
<h3>Rendement selon l'irrigation et l'âge des oliviers</h3>
{df_tab(par_irrig, ["Irrigation", "Tonnes", "Litres", "Rendement (L/t)"])}
{df_tab(par_age, ["Âge des oliviers", "Tonnes", "Litres", "Rendement (L/t)"])}
<h3>Livraisons par semaine</h3>
{df_tab(hebdo, ["Semaine du", "Livraisons", "Tonnes"])}
<h3>Lots atypiques (rendement à plus de 2 écarts-types)</h3>
{df_tab(atypiques[["lot_id", "date_lot", "kg", "litres_huile", "rendement", "z"]], ["Lot", "Date", "Kg d'olives", "Litres", "Rendement (L/t)", "Écart réduit"]) if len(atypiques) else "<p>Aucun lot atypique.</p>"}
"""


# ---------------------------------------------------------------------------------------------
# Graphiques en SVG integre (aucune bibliotheque externe, le rapport reste un fichier unique)
# ---------------------------------------------------------------------------------------------
import math

def _echelle(vmax, n=4):
    brut = max(vmax, 1e-9) / n
    mag = 10 ** math.floor(math.log10(brut))
    pas = next(m * mag for m in (1, 2, 2.5, 5, 10) if brut <= m * mag)
    return pas * n, pas

def _nd(pas):
    return 0 if pas >= 1 else 1 if pas >= 0.1 else 2

def _svg(w, h, contenu, titre):
    return (f"<svg viewBox='0 0 {w} {h}' role='img' aria-label='{html.escape(titre)}' preserveAspectRatio='xMidYMid meet'>"
            f"{contenu}</svg>")

def graphique_barres(labels, valeurs, unite, cls="b1", ref=None, vmax=None, w=480, h=260, nd_val=1, titre=""):
    ml, mr, mt, mb = 46, 10, 18, 40
    pw, ph = w - ml - mr, h - mt - mb
    ymax, pas = _echelle(vmax or max(valeurs) * 1.12)
    out = [f"<text x='4' y='11'>{html.escape(unite)}</text>"]
    for k in range(int(round(ymax / pas)) + 1):
        y = mt + ph - ph * k * pas / ymax
        out.append(f"<line class='grid' x1='{ml}' x2='{w - mr}' y1='{y:.1f}' y2='{y:.1f}'/>"
                   f"<text x='{ml - 6}' y='{y + 4:.1f}' text-anchor='end'>{fmt(k * pas, _nd(pas))}</text>")
    n = len(valeurs)
    bw = pw / n * 0.62
    for i, (lab, v) in enumerate(zip(labels, valeurs)):
        x = ml + pw / n * (i + 0.5) - bw / 2
        hh = ph * v / ymax
        out.append(f"<rect class='{cls}' x='{x:.1f}' y='{mt + ph - hh:.1f}' width='{bw:.1f}' height='{hh:.1f}' rx='3'>"
                   f"<title>{html.escape(str(lab))} : {fmt(v, nd_val)} {html.escape(unite)}</title></rect>"
                   f"<text class='val' x='{x + bw / 2:.1f}' y='{mt + ph - hh - 5:.1f}' text-anchor='middle'>{fmt(v, nd_val)}</text>"
                   f"<text x='{x + bw / 2:.1f}' y='{h - mb + 16}' text-anchor='middle'>{html.escape(str(lab))}</text>")
    if ref:
        y = mt + ph - ph * ref[0] / ymax
        out.append(f"<line class='seuil' x1='{ml}' x2='{w - mr}' y1='{y:.1f}' y2='{y:.1f}'/>"
                   f"<text x='{ml + 6}' y='{y - 5:.1f}'>{html.escape(ref[1])}</text>")
    return _svg(w, h, "".join(out), titre)

def graphique_points(lignes, series, xmin, xmax, ref=None, w=480, titre=""):
    """Nuage de points horizontal (une ligne par categorie, un point par serie) : evite un axe tronque."""
    ml, mr, mt, mb, pas_l = 96, 14, 14, 30, 34
    h = mt + mb + pas_l * len(lignes)
    pw = w - ml - mr
    X = lambda v: ml + pw * (v - xmin) / (xmax - xmin)
    out = []
    pas = 2 if xmax - xmin <= 12 else 5
    for k in range(int((xmax - xmin) // pas) + 1):
        v = xmin + k * pas
        out.append(f"<line class='grid' x1='{X(v):.1f}' x2='{X(v):.1f}' y1='{mt}' y2='{h - mb}'/>"
                   f"<text x='{X(v):.1f}' y='{h - mb + 16}' text-anchor='middle'>{fmt(v, 0)}</text>")
    if ref:
        out.append(f"<line class='seuil' x1='{X(ref[0]):.1f}' x2='{X(ref[0]):.1f}' y1='{mt}' y2='{h - mb}'/>"
                   f"<text x='{X(ref[0]) + 4:.1f}' y='{mt + 10}'>{html.escape(ref[1])}</text>")
    for i, (lab, vals) in enumerate(lignes):
        y = mt + pas_l * (i + 0.5)
        out.append(f"<text x='{ml - 8}' y='{y + 4:.1f}' text-anchor='end'>{html.escape(lab)}</text>")
        pts = [(X(vals[s]), cls) for s, cls in series if s in vals]
        if len(pts) > 1:
            out.append(f"<line class='lien' x1='{min(p[0] for p in pts):.1f}' x2='{max(p[0] for p in pts):.1f}' y1='{y:.1f}' y2='{y:.1f}'/>")
        for s, cls in series:
            if s in vals:
                out.append(f"<circle class='{cls}' cx='{X(vals[s]):.1f}' cy='{y:.1f}' r='6'>"
                           f"<title>{html.escape(lab)} - {html.escape(s)} : {fmt(vals[s])} L/t</title></circle>")
    return _svg(w, h, "".join(out), titre)

def nuage(xs, ys, droite, t_lim, seuil, w=480, h=300, titre=""):
    ml, mr, mt, mb = 46, 12, 18, 40
    pw, ph = w - ml - mr, h - mt - mb
    x0, x1 = math.floor(min(xs)) - 1, math.ceil(max(xs)) + 1
    ymax, pas = _echelle(max(max(ys), seuil) * 1.1)
    X = lambda v: ml + pw * (v - x0) / (x1 - x0)
    Y = lambda v: mt + ph - ph * v / ymax
    out = ["<text x='4' y='11'>Acidité (%)</text>"]
    for k in range(int(round(ymax / pas)) + 1):
        out.append(f"<line class='grid' x1='{ml}' x2='{w - mr}' y1='{Y(k * pas):.1f}' y2='{Y(k * pas):.1f}'/>"
                   f"<text x='{ml - 6}' y='{Y(k * pas) + 4:.1f}' text-anchor='end'>{fmt(k * pas, _nd(pas))}</text>")
    for v in range(x0 + 1, x1, 2 if x1 - x0 < 24 else 4):
        out.append(f"<text x='{X(v):.1f}' y='{h - mb + 16}' text-anchor='middle'>{v}</text>")
    out.append(f"<text x='{ml + pw / 2:.1f}' y='{h - 6}' text-anchor='middle'>Température de malaxage (°C)</text>")
    out.append(f"<line class='seuil' x1='{ml}' x2='{w - mr}' y1='{Y(seuil):.1f}' y2='{Y(seuil):.1f}'/>"
               f"<text x='{ml + 6}' y='{Y(seuil) - 5:.1f}'>Seuil extra vierge {fmt(seuil)} %</text>")
    for x, y in zip(xs, ys):
        out.append(f"<circle class='pt' cx='{X(x):.1f}' cy='{Y(y):.1f}' r='3.4'><title>{fmt(x)} °C : {fmt(y, 2)} %</title></circle>")
    a, b = droite
    xa, xb = min(xs), max(xs)
    out.append(f"<line class='reg' x1='{X(xa):.1f}' y1='{Y(a * xa + b):.1f}' x2='{X(xb):.1f}' y2='{Y(a * xb + b):.1f}'/>")
    if t_lim == t_lim and x0 < t_lim < x1:
        out.append(f"<line class='seuil' x1='{X(t_lim):.1f}' x2='{X(t_lim):.1f}' y1='{mt}' y2='{mt + ph}'/>"
                   f"<text x='{X(t_lim) + 4:.1f}' y='{mt + ph - 6}'>≈ {fmt(t_lim)} °C</text>")
    return _svg(w, h, "".join(out), titre)

def carte(titre_, svg, note="", leg=""):
    n = f"<p class='note'>{note}</p>" if note else ""
    return f"<div class='carte'><h3>{html.escape(titre_)}</h3>{leg}{svg}{n}</div>"

# --- donnees des graphiques
# 1) rendement par delegation et variete
deleg = {}
for r in rend:
    deleg.setdefault(r["delegation"] or "-", {"_t": 0.0, "_l": 0.0})
    deleg[r["delegation"] or "-"][r["variete"]] = r["rendement_l_par_t"]
    deleg[r["delegation"] or "-"]["_t"] += r["tonnes_olives"]; deleg[r["delegation"] or "-"]["_l"] += r["litres_huile"]
lignes_r = sorted(((d, v) for d, v in deleg.items()), key=lambda dv: -(dv[1]["_l"] / dv[1]["_t"]))
varietes = sorted({r["variete"] for r in rend})
cls_var = {v: c for v, c in zip(varietes, ("b1", "b2", "b3"))}
tous = [x for _, v in lignes_r for k, x in v.items() if not k.startswith("_")]
xmin_r = 2 * math.floor((min(tous) - 1) / 2)
xmax_r = xmin_r + 2 * math.ceil((max(tous) + 1 - xmin_r) / 2)
g1 = graphique_points([(d, v) for d, v in lignes_r], [(v, cls_var[v]) for v in varietes], xmin_r, xmax_r,
                      ref=(rend_global, f"moyenne {fmt(rend_global)}"), titre="Rendement par délégation et variété")
legende = "<p class='legende'>" + "".join(f"<span><i class='sw {cls_var[v]}'></i>{html.escape(v)}</span>" for v in varietes) + "</p>"

# 2) part extra vierge par mois
mois_q = [q for q in qual if q["mois"] != "SAISON"]
g2 = graphique_barres([q["mois"] for q in mois_q], [q["part_extra_vierge_pct"] for q in mois_q], "% des litres",
                      cls="b3", vmax=100, ref=(saison["part_extra_vierge_pct"], f"saison {fmt(saison['part_extra_vierge_pct'])} %") if saison else None,
                      titre="Part d'huile extra vierge par mois")

# 3) temperature et acidite
g3 = nuage(ta["temperature_malaxage"].tolist(), ta["acidite"].tolist(), (pente, ordonnee), t_limite, SEUIL_EXTRA_VIERGE,
           titre="Température de malaxage et acidité")

# 4) arrets par cause et par machine
def somme_par(cle):
    d = {}
    for a in arrets:
        d[a[cle]] = d.get(a[cle], 0) + a["heures_arret"]
    return sorted(d.items(), key=lambda kv: -kv[1])
sc, sm = somme_par("cause"), somme_par("machine")
g4 = graphique_barres([k.capitalize() for k, _ in sc], [v for _, v in sc], "heures", cls="b2", nd_val=2, w=300, titre="Heures d'arrêt par cause")
g5 = graphique_barres([k.capitalize() for k, _ in sm], [v for _, v in sm], "heures", cls="b2", nd_val=2, w=300, titre="Heures d'arrêt par machine")

# 5) tonnes livrees par semaine
g6 = graphique_barres([s[:5] for s in hebdo["semaine_du"]], hebdo["tonnes"].tolist(), "tonnes", cls="b1", w=640, h=240,
                      nd_val=0, titre="Tonnes d'olives livrées par semaine")

graphiques_html = f"""
<h2>Graphiques</h2>
<div class="grille">
{carte("Rendement par délégation (L d'huile par tonne)", g1, "Chaque point est une variété ; la ligne pointillée marque la moyenne de la saison.", legende)}
{carte("Part d'huile extra vierge par mois", g2, "Part des litres analysés dont l'acidité est inférieure ou égale à " + fmt(SEUIL_EXTRA_VIERGE) + " %.")}
</div>
<div class="grille">
{carte("Température de malaxage et acidité", g3, "Un point = un lot. Droite : régression linéaire (pente " + fmt(pente, 3) + " point par °C). Corrélation de Pearson : " + fmt(pearson, 3) + ".")}
{carte("Arrêts des machines", "<div class='deux'>" + g4 + g5 + "</div>", "Heures d'arrêt cumulées, par cause (à gauche) et par machine (à droite).")}
</div>
<div class="grille un">
{carte("Tonnes d'olives livrées par semaine", g6, "Semaines indiquées par leur premier jour (jj/mm).")}
</div>
"""

page = f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Zitouna Coop - Rapport gold</title>
<style>
:root {{ --bg:#fafaf7; --card:#ffffff; --txt:#1f2a1f; --mute:#667064; --line:#dfe3da; --accent:#6b8e23; --ok:#2e7d32; --warn:#c0762b; color-scheme: light; }}
@media (prefers-color-scheme: dark) {{
  :root {{ --bg:#161a14; --card:#1f241c; --txt:#e8ece3; --mute:#9aa596; --line:#323a2d; --accent:#9cc13a; --ok:#6fbf73; --warn:#e0954a; color-scheme: dark; }}
}}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--bg); color:var(--txt); font:15px/1.5 system-ui, -apple-system, "Segoe UI", Arial, sans-serif; }}
main {{ max-width:1040px; margin:0 auto; padding:24px 16px 48px; }}
h1 {{ font-size:1.7rem; margin:0 0 4px; }}
h2 {{ font-size:1.15rem; margin:32px 0 10px; }}
h3 {{ font-size:1rem; margin:22px 0 8px; color:var(--mute); }}
.scroll + .scroll {{ margin-top:12px; }}
.sous {{ color:var(--mute); margin:0 0 20px; }}
.kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:12px; }}
.kpi {{ background:var(--card); border:1px solid var(--line); border-radius:10px; padding:14px; }}
.kv {{ font-size:1.35rem; font-weight:650; }}
.kl {{ color:var(--mute); font-size:.85rem; }}
.scroll {{ overflow-x:auto; background:var(--card); border:1px solid var(--line); border-radius:10px; }}
table {{ border-collapse:collapse; width:100%; min-width:560px; }}
th, td {{ padding:8px 12px; text-align:left; border-bottom:1px solid var(--line); white-space:nowrap; }}
th {{ font-size:.8rem; color:var(--mute); font-weight:600; }}
tr:last-child td {{ border-bottom:0; }}
td:nth-child(n+3) {{ font-variant-numeric:tabular-nums; }}
.barre {{ width:120px; height:8px; background:var(--line); border-radius:4px; overflow:hidden; }}
.barre span {{ display:block; height:100%; }}
svg {{ width:100%; height:auto; display:block; }}
svg text {{ font:11px system-ui, -apple-system, "Segoe UI", Arial, sans-serif; fill:var(--mute); }}
svg text.val {{ fill:var(--txt); font-weight:600; }}
.grid {{ stroke:var(--line); stroke-width:1; }}
.seuil {{ stroke:var(--mute); stroke-width:1.2; stroke-dasharray:5 4; }}
.lien {{ stroke:var(--line); stroke-width:3; }}
.reg {{ stroke:var(--warn); stroke-width:2.2; }}
.b1 {{ fill:var(--accent); }} .b2 {{ fill:var(--warn); }} .b3 {{ fill:var(--ok); }}
.pt {{ fill:var(--accent); fill-opacity:.6; }}
.grille {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(320px,1fr)); gap:14px; margin-top:12px; }}
.grille.un {{ grid-template-columns:1fr; }}
.carte {{ background:var(--card); border:1px solid var(--line); border-radius:10px; padding:12px 14px; }}
.carte h3 {{ margin:0 0 8px; color:var(--txt); }}
.deux {{ display:grid; grid-template-columns:1fr 1fr; gap:8px; }}
.legende {{ margin:0 0 4px; color:var(--mute); font-size:.85rem; }}
.legende span {{ margin-right:16px; }}
.sw {{ display:inline-block; width:10px; height:10px; border-radius:50%; margin-right:6px; }}
.sw.b1 {{ background:var(--accent); }} .sw.b2 {{ background:var(--warn); }} .sw.b3 {{ background:var(--ok); }}
.note {{ color:var(--mute); font-size:.85rem; margin-top:8px; }}
footer {{ color:var(--mute); font-size:.8rem; margin-top:36px; }}
</style>
</head>
<body>
<main>
<h1>Zitouna Coop : rapport gold</h1>
<p class="sous">Saison 2024-2025 · généré le {datetime.now().strftime('%d/%m/%Y à %H:%M')} à partir des tables Delta gold</p>
<div class="kpis">{kpi_html}</div>
{graphiques_html}

<h2>Rendement par variété et par délégation</h2>
{t_rend}
<p class="note">Rendement = litres d'huile par tonne d'olives ; les litres d'un lot sont répartis entre ses apports au prorata du poids. Barres : à l'échelle du meilleur rendement.</p>

<h2>Qualité de l'huile</h2>
{t_qual}
<p class="note">Extra vierge : acidité inférieure ou égale à {SEUIL_EXTRA_VIERGE} %. La part est calculée sur les litres des lots analysés.</p>

<h2>Disponibilité des machines</h2>
{t_arr}
<p class="note">Temps d'arrêt issu du journal des automates. Le journal ne donne pas le temps de fonctionnement total : aucun pourcentage de disponibilité n'est calculé.</p>

{pandas_html}

<footer>Sources : gold_rendement, gold_qualite_huile, gold_arrets_machines, gold_temperature_acidite et analyses pandas sur les tables silver.</footer>
</main>
</body>
</html>
"""
RAPPORT.write_text(page, encoding="utf-8")
titre("Rapport HTML")
print("Rapport genere :", RAPPORT)


# ---------------------------------------------------------------------------------------------
# Export des tables gold vers gold.duckdb et gold.sqlite (sources de donnees pour Metabase / Superset)
# ---------------------------------------------------------------------------------------------
import sqlite3
import duckdb
import pyarrow as pa

TABLES_GOLD = ["gold_rendement", "gold_qualite_huile", "gold_arrets_machines",
               "gold_temperature_acidite", "gold_livraisons_hebdo"]
TABLEAU_DE_BORD.mkdir(exist_ok=True)

def type_sqlite(t):
    return "INTEGER" if pa.types.is_integer(t) else "REAL" if pa.types.is_floating(t) else "TEXT"

# Les fichiers ne sont JAMAIS supprimes : sous Windows, un fichier ouvert par Metabase ou Superset ne peut pas etre
# efface. On remplace le contenu des tables dans le fichier existant (DROP / CREATE / INSERT dans une transaction).
titre("Export des tables gold pour la BI")
donnees = {nom: lire_delta(nom) for nom in TABLES_GOLD}

# --- SQLite (Metabase)
try:
    lite = sqlite3.connect(GOLD_SQLITE, timeout=30)       # attend jusqu'a 30 s si Metabase lit au meme moment
    with lite:                                             # une seule transaction : valide tout ou rien
        for nom, t in donnees.items():
            colonnes = ", ".join(f"{c.name} {type_sqlite(c.type)}" for c in t.schema)
            lite.execute(f"DROP TABLE IF EXISTS {nom}")
            lite.execute(f"CREATE TABLE {nom} ({colonnes})")
            lite.executemany(f"INSERT INTO {nom} VALUES ({', '.join('?' * len(t.schema))})",
                             [tuple(r.values()) for r in t.to_pylist()])
    lite.close()
    print(f"  {GOLD_SQLITE.name:12} mis a jour : {', '.join(f'{n} ({t.num_rows})' for n, t in donnees.items())}")
except sqlite3.OperationalError as e:
    print(f"  ATTENTION : {GOLD_SQLITE.name} n'a pas pu etre mis a jour ({e}). Fermez l'outil qui l'utilise et relancez.")

# --- DuckDB (Superset) : un fichier DuckDB ouvert par un autre processus n'est pas modifiable
try:
    dcon = connecter(GOLD_DUCKDB)
    for nom, t in donnees.items():
        dcon.register("src", t)
        dcon.execute(f"CREATE OR REPLACE TABLE {nom} AS SELECT * FROM src")
        dcon.unregister("src")
    dcon.close()
    print(f"  {GOLD_DUCKDB.name:12} mis a jour : {', '.join(f'{n} ({t.num_rows})' for n, t in donnees.items())}")
except (duckdb.Error, OSError) as e:
    print(f"  ATTENTION : {GOLD_DUCKDB.name} n'a pas pu etre mis a jour (fichier utilise par un autre processus ?) : "
          f"{str(e).splitlines()[0][:150]}")
print("Dossier :", TABLEAU_DE_BORD)
