"""Phase 3 - Bonus : nouvelle colonne, refus d'un mauvais type, RESTORE, controle silver/gold."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import *

con = connecter()

# ------------------------------------------------------------ 1) nouvelle colonne certification_bio
titre("Bonus 1 - Evolution de schema : ajout de certification_bio a silver_parcelles")
nouvelle = arrow(con.sql("""
SELECT 'PC9999' AS parcelle_id, 'AG001' AS agriculteur_id, CAST(1.5 AS DOUBLE) AS surface_ha,
       CAST(12 AS BIGINT) AS age_oliviers, 'oui' AS irrigation, TRUE AS certification_bio"""))
ecrire_delta("silver_parcelles", nouvelle, mode="append", schema_mode="merge")
con.register("pp", lire_delta("silver_parcelles"))
con.sql("""SELECT certification_bio, COUNT(*) AS parcelles FROM pp GROUP BY 1 ORDER BY 1""").show()
print("Les anciennes parcelles ont certification_bio = NULL ; la nouvelle vaut true.")

# ------------------------------------------------------------ 2) refus d'une ecriture au mauvais type
titre("Bonus 1 bis - Refus d'une ecriture au mauvais type (surface_ha en texte)")
mauvaise = arrow(con.sql("""
SELECT 'PC9998' AS parcelle_id, 'AG001' AS agriculteur_id, 'beaucoup' AS surface_ha,
       CAST(12 AS BIGINT) AS age_oliviers, 'oui' AS irrigation, TRUE AS certification_bio"""))
avant = lire_delta("silver_parcelles").num_rows
try:
    ecrire_delta("silver_parcelles", mauvaise, mode="append")
    print("ATTENTION : ecriture acceptee (inattendu)")
except Exception as e:
    print("Ecriture REFUSEE :", type(e).__name__, "-", str(e).splitlines()[0][:160])
print("Lignes avant / apres la tentative :", avant, "/", lire_delta("silver_parcelles").num_rows)

# ------------------------------------------------------------ 3) RESTORE apres une erreur de manipulation
titre("Bonus 2 - RESTORE : annuler une suppression accidentelle")
v_ok = table_delta("silver_parcelles").version()
n_ok = lire_delta("silver_parcelles").num_rows
table_delta("silver_parcelles").delete()                  # erreur : DELETE sans condition
print(f"Apres l'erreur : {lire_delta('silver_parcelles').num_rows} lignes (version {table_delta('silver_parcelles').version()})")
table_delta("silver_parcelles").restore(v_ok)
print(f"Apres RESTORE a la version {v_ok} : {lire_delta('silver_parcelles').num_rows} lignes (attendu {n_ok})")

# ------------------------------------------------------------ 4) controle de coherence silver / gold
titre("Bonus 3 - Controle de coherence automatique silver / gold")
enregistrer(con, "silver_apports", "silver_lots", "silver_logs", "gold_rendement", "gold_qualite_huile", "gold_arrets_machines")
controles = {
    "tonnes d'olives : silver = gold":
        "SELECT ROUND((SELECT SUM(poids_kg) / 1000 FROM silver_apports) - (SELECT SUM(tonnes_olives) FROM gold_rendement), 1)",
    "litres d'huile : silver (lots recus) = gold":
        "SELECT ROUND((SELECT SUM(litres_huile) FROM silver_lots WHERE lot_id IN (SELECT lot_id FROM silver_apports)) "
        "- (SELECT SUM(litres_huile) FROM gold_rendement), 0)",
    "litres d'huile : silver = gold qualite (saison)":
        "SELECT ROUND((SELECT SUM(litres_huile) FROM silver_lots) - (SELECT litres_total FROM gold_qualite_huile WHERE mois = 'SAISON'), 0)",
    "heures d'arret : silver = gold":
        "SELECT ROUND((SELECT SUM(duree_s) / 3600.0 FROM silver_logs WHERE etat = 'ARRET') - (SELECT SUM(heures_arret) FROM gold_arrets_machines), 1)",
}
echec = False
for nom, q in controles.items():
    ecart = con.sql(q).fetchone()[0]
    ok = abs(ecart) <= 0.1
    echec |= not ok
    print(f"  {'OK ' if ok else 'KO '} {nom:50} ecart = {ecart}")
if echec:
    sys.exit("Incoherence detectee entre silver et gold")
print("Coherence silver / gold verifiee.")
