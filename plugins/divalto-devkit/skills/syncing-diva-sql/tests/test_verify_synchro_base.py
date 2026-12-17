#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Suite de `verify_synchro.py` CONTRE UNE VRAIE BASE -- en lecture seule.

Elle se **saute toute seule** quand aucune base n'est fournie : le poste du
partenaire n'a pas forcement de SQL Server, et aucun nom de base n'est code en dur
ici. Les memes regles sont eprouvees hors base par `test_verify_synchro.py`.

Fournir la cible par variables d'environnement :

    DIVA_SQL_SERVER      instance, ex. MONPOSTE\\MONINSTANCE   (obligatoire)
    DIVA_SQL_DATABASE    base a interroger                     (obligatoire)
    DIVA_SQL_TABLE       table existante, ex. ART              (defaut : ART)
    DIVA_SQL_TABLE_PERTE table portant une <TABLE>_oldcolumns  (facultatif)
    DIVA_SQL_DICTIONNAIRES  dictionnaires .dhsd de DIVA_SQL_TABLE, separes par `;`
                         (facultatif : standard ET surcharge)

    py syncing-diva-sql/tests/test_verify_synchro_base.py

Toutes les requetes emises sont capturees et re-verifiees en fin de suite : aucune
ne doit porter un ordre d'ecriture.
"""

import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SKILL, "scripts"))
import verify_synchro as V  # noqa: E402

SERVEUR = os.environ.get("DIVA_SQL_SERVER")
BASE = os.environ.get("DIVA_SQL_DATABASE")
TABLE = os.environ.get("DIVA_SQL_TABLE", "ART")
TABLE_PERTE = os.environ.get("DIVA_SQL_TABLE_PERTE")
DICTIONNAIRES = [p for p in os.environ.get("DIVA_SQL_DICTIONNAIRES", "").split(";") if p]

if not SERVEUR or not BASE:
    print("SAUTEE : DIVA_SQL_SERVER et DIVA_SQL_DATABASE ne sont pas fournis.")
    print("         (suite hors base : test_verify_synchro.py)")
    sys.exit(0)

if shutil.which("sqlcmd") is None:
    print("SAUTEE : sqlcmd introuvable dans le PATH.")
    sys.exit(0)

RESULTATS = []
REQUETES = []


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition), detail))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom,
                           ("  -- " + detail) if detail and not condition else ""))


def runner(requete):
    """Capture la requete avant de la passer au vrai sqlcmd."""
    REQUETES.append(requete)
    return V._run(SERVEUR, BASE, requete)


print("=== Base reelle : %s / %s, table %s ===" % (SERVEUR, BASE, TABLE))

r = V.verifier(runner, TABLE, [], [], None)
cas("la table demandee existe", r["table_presente"] is True, "%r" % r["anomalies"])
cas("elle porte au moins une colonne", r["colonnes"]["observees"] > 0)
cas("elle porte au moins un index", r["index"]["observes"] > 0)
cas("chaque index rendu porte au moins une colonne de cle",
    all(" | " in v and v.split(" | ")[1] for v in r["index"]["detail"].values()),
    "%r" % r["index"]["detail"])

# La convention observee : nom en MAJUSCULES, NONCLUSTERED, <TABLE>_ID en dernier.
# Elle est CONSTATEE ici, pas exigee : un index ajoute a la main par un DBA est
# legitime. C'est pour ca que le script la rend en information -- et que cette suite
# l'IMPRIME au lieu d'en faire un cas : une base saine qui porte un index manuel ne doit
# pas rougir.
technique = "%s_ID" % r["table"].upper()
nonclustered = {n: v for n, v in r["index"]["detail"].items()
                if v.startswith("NONCLUSTERED")}
conformes = [n for n, v in nonclustered.items()
             if v.split(" | ")[1].split(",")[-1].upper() == technique]
print("      convention <TABLE>_ID en dernier : %d/%d index NONCLUSTERED (constat, pas un cas)"
      % (len(conformes), len(nonclustered)))
for n in sorted(set(nonclustered) - set(conformes)):
    print("      hors convention : %s -> %s" % (n, nonclustered[n]))

# Le script lit le nombre de lignes dans le catalogue (sys.partitions), que SQL
# Server documente comme approximatif. Il est confronte ici a un COUNT exact, emis par
# la SUITE elle-meme et hors capture : ce n'est pas une requete du script, et elle
# n'a pas a passer la regle « vues systeme uniquement » qui garde le script.
exact = V._run(SERVEUR, BASE, "SET NOCOUNT ON; SELECT COUNT_BIG(*) FROM [dbo].[%s]"
               % r["table"]) if V.IDENTIFIANT.match(r["table"]) else None
cas("le nombre de lignes du catalogue est celui d'un COUNT exact",
    r["lignes"] is not None and exact and str(r["lignes"]) == exact[0][0],
    "lignes=%r COUNT=%r" % (r["lignes"], exact))
for old in r["tables_old"]:
    print("      <TABLE>_old restee en base : %r" % old)
# Sur une base sans `<TABLE>_old`, un « toutes sont signalees » est vrai par vacuite --
# et vrai aussi si la requete ne trouve plus rien. On le dit, au lieu de compter un cas.
if not r["tables_old"]:
    print("      NON CONCLUANT : aucune <TABLE>_old pour %s dans cette base -- le controle "
          "n'a rien eu a confronter." % r["table"])
else:
    cas("chaque <TABLE>_old restee en base est signalee (anomalie ou information)",
        all(any(a["anomalie"] in ("reconstruction_inachevee", "info_old_non_rattachee")
                and a["objet"] == o["table"]
                for a in r["anomalies"] + r["informations"]) for o in r["tables_old"]),
        "%r" % r["tables_old"])

# La collation de la BASE peut etre sensible a la casse (`Latin1_General_BIN` sur les bases
# Divalto mesurees) : une table saisie en minuscules doit y etre trouvee quand meme. Sur une
# base insensible a la casse ce cas est vrai sans le `COLLATE` du script -- il ne mesure que
# sur une base sensible ; la suite le dit au lieu de le compter.
minuscules = V.verifier(runner, TABLE.lower(), [], [], None)
cas("une table saisie en MINUSCULES est trouvee (collation forcee par le script)",
    minuscules["table_presente"] is True, "%r" % minuscules["anomalies"])
_coll = V._run(SERVEUR, BASE, "SET NOCOUNT ON; SELECT CONVERT(varchar(128), DATABASEPROPERTYEX(DB_NAME(), 'Collation'))")
print("      collation de la base : %s -- %s" % (
    _coll[0][0] if _coll else "?",
    "sensible a la casse : le cas ci-dessus MESURE" if _coll and ("_BIN" in _coll[0][0] or "_CS_" in _coll[0][0])
    else "insensible a la casse : le cas ci-dessus est vrai sans le COLLATE (NON CONCLUANT sur la regle)"))

# Ces deux cas prouvent que la verification MESURE : une attente fausse doit tomber.
faux = V.verifier(runner, TABLE,
                  V.parser_expect("COLONNE_QUI_NE_PEUT_PAS_EXISTER"), [], None)
cas("une colonne inventee est bien rendue absente",
    [a["anomalie"] for a in faux["anomalies"]] == ["colonne_absente"],
    "%r" % faux["anomalies"])
cas("l'anomalie porte le rappel du piege NomOdbc",
    "NomOdbc" in faux["anomalies"][0].get("hint", ""))

faux = V.verifier(runner, "TABLE_QUI_NE_PEUT_PAS_EXISTER", [], [], None)
cas("une table inventee est bien rendue absente",
    [a["anomalie"] for a in faux["anomalies"]] == ["table_absente"],
    "%r" % faux["anomalies"])

if TABLE_PERTE:
    print("\n=== Corpus de perte de colonnes : %s ===" % TABLE_PERTE)
    p = V.verifier(runner, TABLE_PERTE, [], [], None)
    cas("la table <TABLE>_oldcolumns est detectee",
        p["sauvegarde_oldcolumns"]["presente"] is True,
        "%r" % p["sauvegarde_oldcolumns"])
    cas("elle rend au moins une colonne perdue",
        len(p["sauvegarde_oldcolumns"]["colonnes"]) > 0,
        "%r" % p["sauvegarde_oldcolumns"])
    cas("la colonne technique <TABLE>_ID n'est pas comptee comme perdue",
        ("%s_ID" % TABLE_PERTE.upper())
        not in [c.upper() for c in p["sauvegarde_oldcolumns"]["colonnes"]])
    cas("sans --since, c'est une information, jamais une anomalie",
        "perte_colonnes" not in [a["anomalie"] for a in p["anomalies"]]
        and "info_oldcolumns_anterieure" in [i["anomalie"] for i in p["informations"]])
    date = p["sauvegarde_oldcolumns"]["create_date"]
    if date:
        apres = V.verifier(runner, TABLE_PERTE, [], [], date)
        cas("avec --since a sa date de creation, la perte devient bloquante",
            [a["anomalie"] for a in apres["anomalies"]] == ["perte_colonnes"],
            "%r" % apres["anomalies"])
        # Les colonnes rendues doivent etre REELLEMENT absentes de la table.
        absentes = V.verifier(runner, TABLE_PERTE,
                              V.parser_expect(",".join(
                                  p["sauvegarde_oldcolumns"]["colonnes"])), [], None)
        cas("les colonnes de la sauvegarde sont bien ABSENTES de la table",
            all(a["anomalie"] == "colonne_absente" for a in absentes["anomalies"])
            and len(absentes["anomalies"])
            == len(p["sauvegarde_oldcolumns"]["colonnes"]),
            "%r" % absentes["anomalies"])

if DICTIONNAIRES:
    print("\n=== Colonnes non declarees : %s contre %s ===" % (TABLE, DICTIONNAIRES))
    d = V.verifier(runner, TABLE, [], [], None, dictionnaires=V.lire_dictionnaires(DICTIONNAIRES))
    nd = d.get("colonnes_non_declarees") or {}
    cas("la table est trouvee dans les dictionnaires fournis (comparaison concluante)",
        nd.get("concluant") is True, "%r" % {k: nd.get(k) for k in
                                             ("tables_du_dictionnaire", "tables_inserees_absentes")})
    # La liste n'est PAS assertee : elle depend du specifique de cette base. Elle est
    # imprimee pour etre relue -- toute colonne qui n'est pas un specifique connu est un
    # faux positif du rapprochement dictionnaire / catalogue, a signaler.
    print("      tables du dictionnaire : %r" % nd.get("tables_du_dictionnaire"))
    print("      %d colonne(s) non declaree(s) sur %d :" % (
        len(nd.get("colonnes") or []), d["colonnes"]["observees"]))
    for c in nd.get("colonnes") or []:
        print("        %-30s %-15s %s" % (c["nom"], c["type"], c.get("note", "")))

print("\n=== Ce qui a reellement ete emis ===")
print("      %d requetes" % len(REQUETES))
ecritures = [q for q in REQUETES
             if not q.replace("SET NOCOUNT ON;", "", 1).strip().upper().startswith("SELECT")
             or V.ECRITURE.search(q.replace("SET NOCOUNT ON;", "", 1))]
cas("aucune requete emise ne porte un ordre d'ecriture", not ecritures,
    "%r" % ecritures[:3])
cas("toutes les requetes emises visent les vues systeme",
    all("sys." in q for q in REQUETES))

echecs = [n for n, ok, _ in RESULTATS if not ok]
print("\n%d/%d cas OK" % (len(RESULTATS) - len(echecs), len(RESULTATS)))
if echecs:
    print("ECHECS : " + ", ".join(echecs))
sys.exit(1 if echecs else 0)
