#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Suite hors-base de `verify_synchro.py`.

Aucune connexion : le catalogue est une SORTIE SQLCMD SIMULEE, pour que la suite
tourne partout (poste sans SQL Server, integration continue). Une PARTIE seulement de
ces regles est eprouvee sur une vraie base par `test_verify_synchro_base.py` (qui se
saute tout seul quand la base n'est pas fournie) : existence, colonnes, index, nombre
de lignes, `_oldcolumns`, lecture seule. Les autres -- ordre et unicite d'index, bornes
de `--since`, `<TABLE>_old`, colonnes non declarees -- ne le sont qu'ici.

Les lignes simulees reproduisent le format reel : `sqlcmd -h -1 -W -s "|"`, une
ligne par enregistrement, colonnes separees par `|`, sans en-tete.

Lancer : py syncing-diva-sql/tests/test_verify_synchro.py
"""

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SKILL, "scripts"))
import verify_synchro as V  # noqa: E402

RESULTATS = []


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition), detail))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom,
                           ("  -- " + detail) if detail and not condition else ""))


# ----------------------------------------------------------------------------------
# Un faux catalogue : capture de ce que sqlcmd rendrait, decoupee comme le vrai.
# ----------------------------------------------------------------------------------
CATALOGUE_ART = {
    "sys.tables t\nWHERE": "ART",
    "colonnes": [
        "ART_ID|int|4|10|0|0",
        "DOS|char|8|0|0|0",
        "REF|char|25|0|0|0",
        "ARTIND|char|8|0|0|0",
        "DES|char|80|0|0|0",
        "QTE|numeric|5|9|3|0",
        "LIBELLE|nvarchar|60|0|0|1",
    ],
    "index": [
        "PK__ART__FCD631|1|CLUSTERED|1|ART_ID",
        "INDEX_A|0|NONCLUSTERED|1|DOS",
        "INDEX_A|0|NONCLUSTERED|2|REF",
        "INDEX_A|0|NONCLUSTERED|3|ARTIND",
        "INDEX_A|0|NONCLUSTERED|4|ART_ID",
        "index_b|0|NONCLUSTERED|1|DOS",
        "index_b|0|NONCLUSTERED|2|DES",
        "index_b|0|NONCLUSTERED|3|ART_ID",
        "INDEX_C|1|CLUSTERED|1|DOS",
        "INDEX_C|1|CLUSTERED|2|ART_ID",
        "INDEX_HORS|0|NONCLUSTERED|1|DOS",
        "INDEX_HORS|0|NONCLUSTERED|2|REF",
    ],
    "oldcolumns": [],
    "lignes": {"ART": 1520},
    "tables_old": [],
}


def faire_runner(catalogue, table_presente=True):
    """Rend un runner qui repond comme sqlcmd, sans reseau ni serveur."""
    def runner(requete):
        V._refuser_si_ecriture(requete)          # la barriere est eprouvee ici aussi
        if "sys.partitions" in requete:
            nom = re.search(r"= '(\w+)' AND p\.index_id", requete).group(1)
            return [[str(catalogue.get("lignes", {}).get(nom, 0))]]
        if "[_]old" in requete:
            # Le vrai LIKE rend aussi `<TABLE>_oldcolumns` : le catalogue simule le dit.
            return [l.split("|") for l in catalogue.get("tables_old", [])]
        if "_oldcolumns" in requete:
            return [l.split("|") for l in catalogue["oldcolumns"]]
        if "sys.index_columns" in requete:
            return [l.split("|") for l in catalogue["index"]]
        if "sys.columns c" in requete and "sys.types" in requete:
            return [l.split("|") for l in catalogue["colonnes"]]
        # requete d'existence
        return [[catalogue["sys.tables t\nWHERE"]]] if table_presente else []
    return runner


def anomalies(res):
    return [a["anomalie"] for a in res["anomalies"]]


def infos(res):
    return [a["anomalie"] for a in res["informations"]]


# ----------------------------------------------------------------------------------
print("=== Colonnes ===")

r = V.verifier(faire_runner(CATALOGUE_ART), "ART",
               V.parser_expect("REF,DES:char(80),QTE:numeric(9,3)"), [], None)
cas("colonnes : attentes tenues -> succes, aucune anomalie",
    r["succes"] is True and r["anomalies"] == [], "%r" % anomalies(r))
cas("colonnes : le type observe est rendu sous forme canonique",
    {c["nom"]: c["type"] for c in r["colonnes"]["verifiees"]}
    == {"REF": "char(25)", "DES": "char(80)", "QTE": "numeric(9,3)"},
    "%r" % r["colonnes"]["verifiees"])

r = V.verifier(faire_runner(CATALOGUE_ART), "ART", V.parser_expect("ARTCODE"), [], None)
cas("colonnes : une colonne absente est une anomalie",
    anomalies(r) == ["colonne_absente"], "%r" % anomalies(r))
# Le piege mesure : ARTCODE est le NomOdbc, la colonne s'appelle REF. Mutation :
# vider INDICE_NOMODBC ou retirer la cle "hint" -> ce cas tombe.
cas("colonnes : l'anomalie PORTE le rappel NomOdbc (piege mesure)",
    r["anomalies"][0].get("hint")
    and "NomOdbc" in r["anomalies"][0]["hint"]
    and "CHAMP" in r["anomalies"][0]["hint"],
    "%r" % r["anomalies"][0].get("hint"))

r = V.verifier(faire_runner(CATALOGUE_ART), "ART",
               V.parser_expect("DES:char(30)"), [], None)
cas("colonnes : une longueur differente est un type_divergent",
    anomalies(r) == ["type_divergent"]
    and r["anomalies"][0]["observe"] == "char(80)", "%r" % r["anomalies"])

r = V.verifier(faire_runner(CATALOGUE_ART), "ART",
               V.parser_expect("DES:char"), [], None)
cas("colonnes : un type sans longueur accepte n'importe quelle longueur",
    r["succes"] is True, "%r" % anomalies(r))

cas("colonnes : la comparaison de nom est insensible a la casse",
    V.verifier(faire_runner(CATALOGUE_ART), "ART",
               V.parser_expect("ref"), [], None)["succes"] is True)

cas("types : nvarchar rend une longueur en CARACTERES, pas en octets",
    V.type_canonique("nvarchar", 60, 0, 0) == "nvarchar(30)",
    V.type_canonique("nvarchar", 60, 0, 0))
cas("types : varchar(max) est rendu tel quel",
    V.type_canonique("varchar", -1, 0, 0) == "varchar(max)")

cas("parser_expect : la virgule de numeric(9,3) ne coupe pas la liste",
    V.parser_expect("REF,QTE:numeric(9,3),DES")
    == [{"colonne": "REF", "type": None},
        {"colonne": "QTE", "type": "numeric(9,3)"},
        {"colonne": "DES", "type": None}],
    "%r" % V.parser_expect("REF,QTE:numeric(9,3),DES"))

# #630 ecrit `numeric(5)` : SQL Server le tient pour `numeric(5,0)`. La notation meme du
# ticket rendait un faux ecart.
CAT_TYPES = dict(CATALOGUE_ART, colonnes=CATALOGUE_ART["colonnes"] + [
    "NEWA|numeric|5|5|0|0", "DT|datetime2|8|27|7|1", "HR|time|5|16|7|1"])
cas("types : numeric(5) attendu = numeric(5,0) observe",
    V.type_compatible("numeric(5)", "numeric(5,0)"))
cas("types : decimal(9) attendu = decimal(9,0) observe",
    V.type_compatible("decimal(9)", "decimal(9,0)"))
cas("types : numeric(5) attendu n'accepte PAS numeric(5,2) (la forme courte vaut echelle 0)",
    not V.type_compatible("numeric(5)", "numeric(5,2)"))
r = V.verifier(faire_runner(CAT_TYPES), "ART", V.parser_expect("NEWA:numeric(5)"), [], None)
cas("colonnes : --expect NEWA:numeric(5), la notation de #630, est tenue",
    r["succes"] is True, "%r" % r["anomalies"])
r = V.verifier(faire_runner(CAT_TYPES), "ART",
               V.parser_expect("DT:datetime2(7),HR:time(7)"), [], None)
cas("colonnes : datetime2 et time sont rendus AVEC leur precision",
    r["succes"] is True and {c["nom"]: c["type"] for c in r["colonnes"]["verifiees"]}
    == {"DT": "datetime2(7)", "HR": "time(7)"}, "%r" % r["colonnes"]["verifiees"])
r = V.verifier(faire_runner(CAT_TYPES), "ART", V.parser_expect("DT:datetime2(3)"), [], None)
cas("colonnes : datetime2(3) attendu sur un datetime2(7) est un type_divergent",
    anomalies(r) == ["type_divergent"], "%r" % anomalies(r))
r = V.verifier(faire_runner(CAT_TYPES), "ART", V.parser_expect("DT:datetime2"), [], None)
cas("colonnes : datetime2 sans precision accepte datetime2(7)", r["succes"] is True,
    "%r" % anomalies(r))
# Une famille de type attendue doit etre la BONNE famille : `char` n'accepte pas un `int`.
cas("types : une famille attendue refuse une autre famille (char contre int)",
    not V.type_compatible("char", "int"))
r = V.verifier(faire_runner(CATALOGUE_ART), "ART", V.parser_expect("ART_ID:char"), [], None)
cas("colonnes : --expect ART_ID:char sur une colonne int est un type_divergent",
    anomalies(r) == ["type_divergent"], "%r" % anomalies(r))


# ----------------------------------------------------------------------------------
print("\n=== Index : nom, unicite, type_desc, ORDRE ===")

r = V.verifier(faire_runner(CATALOGUE_ART), "ART", [],
               [V.parser_index("INDEX_A=DOS,REF,ARTIND")], None)
cas("index : la cle attendue + <TABLE>_ID en dernier -> conforme",
    r["succes"] is True, "%r" % r["anomalies"])

r = V.verifier(faire_runner(CATALOGUE_ART), "ART", [],
               [V.parser_index("INDEX_A=DOS,REF,ARTIND,ART_ID")], None)
cas("index : ecrire ART_ID soi-meme ne le double pas",
    r["succes"] is True, "%r" % r["anomalies"])

# Mutation : comparer des ENSEMBLES au lieu de listes dans verifier_index ->
# ce cas tombe. C'est lui qui garde la verification de l'ORDRE.
r = V.verifier(faire_runner(CATALOGUE_ART), "ART", [],
               [V.parser_index("INDEX_A=REF,DOS,ARTIND")], None)
cas("index : les MEMES colonnes dans un AUTRE ordre sont une anomalie",
    anomalies(r) == ["index_ordre_divergent"], "%r" % anomalies(r))

r = V.verifier(faire_runner(CATALOGUE_ART), "ART", [],
               [V.parser_index("unique:INDEX_A=DOS,REF,ARTIND")], None)
cas("index : une unicite attendue et non tenue est une anomalie",
    "index_unicite_divergente" in anomalies(r), "%r" % anomalies(r))

r = V.verifier(faire_runner(CATALOGUE_ART), "ART", [],
               [V.parser_index("unique:INDEX_C=DOS")], None)
cas("index : un index CLUSTERED est une anomalie de type",
    "index_type_divergent" in anomalies(r), "%r" % anomalies(r))

# Mutation : comparer les noms en .lower() dans la branche casse -> ce cas tombe.
r = V.verifier(faire_runner(CATALOGUE_ART), "ART", [],
               [V.parser_index("INDEX_B=DOS,DES")], None)
cas("index : un nom SQL qui n'est pas en MAJUSCULES est une anomalie",
    "index_casse_divergente" in anomalies(r), "%r" % anomalies(r))

r = V.verifier(faire_runner(CATALOGUE_ART), "ART", [],
               [V.parser_index("INDEX_ABSENT=DOS")], None)
cas("index : un index attendu et absent est une anomalie",
    anomalies(r) == ["index_absent"], "%r" % anomalies(r))

r = V.verifier(faire_runner(CATALOGUE_ART), "ART", [], [], None)
cas("index : un NONCLUSTERED sans <TABLE>_ID en dernier est une INFORMATION, "
    "jamais une anomalie",
    "info_index_hors_convention" in infos(r) and r["anomalies"] == [],
    "infos=%r anomalies=%r" % (infos(r), anomalies(r)))
cas("index : le PK CLUSTERED du serveur n'est PAS signale hors convention",
    not any(i["objet"].startswith("PK__") for i in r["informations"]),
    "%r" % r["informations"])
cas("index : le resume rend une ligne lisible par index",
    r["index"]["detail"]["INDEX_A"] == "NONCLUSTERED | DOS,REF,ARTIND,ART_ID",
    "%r" % r["index"]["detail"])
cas("index : sans --full, le detail des 7 colonnes n'est pas deverse",
    "detail" not in r["colonnes"], "%r" % list(r["colonnes"]))

r = V.verifier(faire_runner(CATALOGUE_ART), "ART", [], [], None, full=True)
cas("index : avec --full, le detail complet des colonnes est rendu",
    len(r["colonnes"]["detail"]) == 7)

cas("parser_index : le prefixe unique: est reconnu",
    V.parser_index("unique:IDX=A,B")
    == {"nom": "IDX", "unique": True, "colonnes": ["A", "B"]})


# ----------------------------------------------------------------------------------
print("\n=== Perte de colonnes : <TABLE>_oldcolumns ===")

CAT_PERTE = dict(CATALOGUE_ART, oldcolumns=[
    "ART_oldcolumns|2026-05-20T17:55:00|ART_ID|int",
    "ART_oldcolumns|2026-05-20T17:55:00|ZZNIV1|char",
    "ART_oldcolumns|2026-05-20T17:55:00|ZZRAJOUT|numeric",
])

r = V.verifier(faire_runner(CAT_PERTE), "ART", [], [], None)
# Mutation : supprimer l'appel a lire_oldcolumns -> ce cas tombe.
cas("oldcolumns : la table de sauvegarde est DETECTEE",
    r["sauvegarde_oldcolumns"]["presente"] is True,
    "%r" % r["sauvegarde_oldcolumns"])
cas("oldcolumns : les colonnes perdues sont RENDUES",
    r["sauvegarde_oldcolumns"]["colonnes"] == ["ZZNIV1", "ZZRAJOUT"],
    "%r" % r["sauvegarde_oldcolumns"]["colonnes"])
cas("oldcolumns : la colonne technique ART_ID n'est pas comptee comme perdue",
    "ART_ID" not in r["sauvegarde_oldcolumns"]["colonnes"])
cas("oldcolumns : sans --since, c'est une information, pas une anomalie",
    infos(r) and "info_oldcolumns_anterieure" in infos(r)
    and "perte_colonnes" not in anomalies(r),
    "infos=%r anomalies=%r" % (infos(r), anomalies(r)))
cas("oldcolumns : sans --since, le message DIT pourquoi on ne tranche pas",
    any("--since" in i["message"] for i in r["informations"]),
    "%r" % r["informations"])

r = V.verifier(faire_runner(CAT_PERTE), "ART", [], [], "2026-05-01T00:00:00")
cas("oldcolumns : creee APRES --since -> perte_colonnes, bloquant",
    anomalies(r) == ["perte_colonnes"] and r["succes"] is False,
    "%r" % anomalies(r))
cas("oldcolumns : l'anomalie porte la liste des colonnes perdues",
    r["anomalies"][0]["colonnes_perdues"] == ["ZZNIV1", "ZZRAJOUT"])

r = V.verifier(faire_runner(CAT_PERTE), "ART", [], [], "2026-09-01T00:00:00")
cas("oldcolumns : creee AVANT --since -> information, pas bloquant",
    "perte_colonnes" not in anomalies(r)
    and "info_oldcolumns_anterieure" in infos(r), "%r" % anomalies(r))


# ----------------------------------------------------------------------------------
print("\n=== Lignes, et reconstruction inachevee : <TABLE>_old ===")

# Mesure du 2026-09-29 : pour reconstruire une table, la synchro la renomme en
# `<TABLE>_old`, la recree, y recopie les lignes et supprime `_old`. Une recopie en
# erreur (8152) a ete VALIDEE : la table est sortie vide, ses lignes dans `SOC_old`.
# Avant ces controles, verify_synchro aurait rendu `succes: true` sur la table vide.
CAT_VIDEE = dict(CATALOGUE_ART, lignes={"ART": 0, "ART_old": 3},
                 tables_old=["ART_old|2026-09-29T09:36:55"])
r = V.verifier(faire_runner(CAT_VIDEE), "ART", [], [], None)
old = ([a for a in r["anomalies"] if a["anomalie"] == "reconstruction_inachevee"]
       or [{}])[0]
cas("reconstruction : une ART_old restee est BLOQUANTE",
    old and r["succes"] is False, "%r" % anomalies(r))
cas("reconstruction : elle rend les lignes des deux tables -- 0 dans ART, 3 dans ART_old",
    old.get("lignes_table") == 0 and old.get("lignes_old") == 3, "%r" % old)
cas("reconstruction : le message dit de ne relancer AUCUNE synchro",
    "Ne relancer AUCUNE synchro" in old.get("message", ""), "%r" % old.get("message"))
cas("reconstruction : la table videe n'est pas en plus rangee en simple info",
    "info_table_vide" not in infos(r), "%r" % infos(r))

CAT_OLDCOL = dict(CATALOGUE_ART, tables_old=["ART_oldcolumns|2026-05-20T17:55:00"])
r = V.verifier(faire_runner(CAT_OLDCOL), "ART", [], [], None)
cas("reconstruction : ART_oldcolumns (que le LIKE rend aussi) n'est PAS une ART_old",
    "reconstruction_inachevee" not in anomalies(r), "%r" % anomalies(r))

CAT_OLD2 = dict(CATALOGUE_ART, lignes={"ART": 1520, "ART_old2": 1520},
                tables_old=["ART_old2|2026-09-29T09:36:55"])
r = V.verifier(faire_runner(CAT_OLD2), "ART", [], [], "2026-09-29T09:00:00")
cas("choix prudent, jamais mesure : ART_old2 (suffixe chiffre) est reconnue aussi",
    [o["table"] for o in r["tables_old"]] == ["ART_old2"]
    and "reconstruction_inachevee" in anomalies(r), "%r" % anomalies(r))

# Toute `<TABLE>_old` etait bloquante, avec l'ordre de reinjecter ses lignes -- y compris
# une copie faite a la main il y a un an, a cote d'une table saine. La regle venait d'UNE
# mesure (table vide + `_old` pleine) : elle ne vaut que quand les faits portent la cause.
CAT_COPIE = dict(CATALOGUE_ART, lignes={"ART": 1520, "ART_old": 1400},
                 tables_old=["ART_old|2025-11-03T08:00:00"])
r = V.verifier(faire_runner(CAT_COPIE), "ART", [], [], "2026-09-29T09:00:00", lignes_avant=1520)
cas("_old : une copie ANTERIEURE a --since, table pleine -> information, pas bloquant",
    r["succes"] is True and "info_old_non_rattachee" in infos(r)
    and "reconstruction_inachevee" not in anomalies(r),
    "anomalies=%r infos=%r" % (anomalies(r), infos(r)))
cas("_old : l'information ne donne PAS l'ordre de reinjecter les lignes",
    not any("Ne relancer" in i["message"] for i in r["informations"]), "")
r = V.verifier(faire_runner(dict(CAT_COPIE, tables_old=["ART_old|2026-09-29T09:36:55"])),
               "ART", [], [], "2026-09-29T09:00:00", lignes_avant=1520)
cas("_old : modifiee DEPUIS --since -> reconstruction_inachevee, bloquant",
    "reconstruction_inachevee" in anomalies(r), "%r" % anomalies(r))
r = V.verifier(faire_runner(dict(CAT_COPIE, tables_old=["ART_old|2026-09-29T09:00:00"])),
               "ART", [], [], "2026-09-29T09:00:00")
cas("_old : modifiee a l'instant EXACT de --since -> bloquant (borne incluse)",
    "reconstruction_inachevee" in anomalies(r), "%r" % anomalies(r))
# La borne est un INSTANT, pas un jour : une `_old` du matin n'appartient pas a la synchro
# de l'apres-midi.
r = V.verifier(faire_runner(dict(CAT_COPIE, tables_old=["ART_old|2026-09-29T09:00:00"])),
               "ART", [], [], "2026-09-29T14:00:00", lignes_avant=1520)
cas("_old : le MEME JOUR mais AVANT l'heure de --since -> information, pas bloquant",
    "reconstruction_inachevee" not in anomalies(r)
    and "info_old_non_rattachee" in infos(r), "%r %r" % (anomalies(r), infos(r)))
r = V.verifier(faire_runner(CAT_COPIE), "ART", [], [], None)
cas("_old : sans --since, table pleine -> information : on ne peut pas la rattacher",
    r["succes"] is True and "info_old_non_rattachee" in infos(r), "%r" % anomalies(r))
cas("_old : ... et l'information dit de donner --since",
    any("--since" in i["message"] for i in r["informations"]
        if i["anomalie"] == "info_old_non_rattachee"), "")
r = V.verifier(faire_runner(CAT_COPIE), "ART", [], [], None, lignes_avant=1600)
cas("_old : sans --since, mais des lignes perdues -> reconstruction_inachevee, bloquant",
    "reconstruction_inachevee" in anomalies(r) and "lignes_perdues" in anomalies(r),
    "%r" % anomalies(r))

# Table absente MAIS `<TABLE>_old` presente : une reconstruction arretee entre le
# renommage et la recreation (non mesure ; chemin de code verifie). On la cherchait apres
# le retour anticipe, donc jamais.
CAT_ABS = dict(CATALOGUE_ART, lignes={"ART_old": 3},
               tables_old=["ART_old|2026-09-29T09:36:55"])
r = V.verifier(faire_runner(CAT_ABS, table_presente=False), "ART", [], [], None)
cas("table absente mais ART_old presente : reconstruction_inachevee, en tete",
    anomalies(r)[:1] == ["reconstruction_inachevee"] and "table_absente" in anomalies(r),
    "%r" % anomalies(r))

_ra = [a for a in r["anomalies"] if a["anomalie"] == "reconstruction_inachevee"]
cas("table absente mais ART_old presente : la raison dit que la table est absente, et les lignes de ART_old sont rendues",
    len(_ra) == 1 and _ra[0]["raisons"] == ["ART est absente"] and _ra[0]["lignes_old"] == 3
    and _ra[0]["lignes_table"] is None, "%r" % _ra)

r = V.verifier(faire_runner(CATALOGUE_ART), "ART", [], [], None)
cas("lignes : le nombre de lignes est rendu", r["lignes"] == 1520, "%r" % r["lignes"])
r = V.verifier(faire_runner(CATALOGUE_ART), "ART", [], [], None, lignes_avant=1600)
cas("lignes : moins de lignes qu'avant la synchro -> lignes_perdues, bloquant",
    anomalies(r) == ["lignes_perdues"] and r["anomalies"][0]["attendu"] == 1600
    and r["anomalies"][0]["observe"] == 1520, "%r" % r["anomalies"])
r = V.verifier(faire_runner(CATALOGUE_ART), "ART", [], [], None, lignes_avant=1520)
cas("lignes : autant qu'avant -> aucune anomalie", r["succes"] is True,
    "%r" % anomalies(r))
r = V.verifier(faire_runner(dict(CATALOGUE_ART, lignes={"ART": 0})), "ART", [], [], None)
cas("lignes : une table vide sans ART_old est SIGNALEE, pas bloquante",
    r["succes"] is True and "info_table_vide" in infos(r), "%r" % infos(r))
cas("lignes : un nom qui n'est pas un identifiant n'est jamais compte",
    V.lire_lignes(lambda q: [["99"]], "ART]; SELECT 1--") is None)
r = V.verifier(faire_runner(CATALOGUE_ART), "ART", [], [], None, lignes_avant=1521)
cas("lignes : la perte d'UNE seule ligne est vue (borne)",
    anomalies(r) == ["lignes_perdues"], "%r" % anomalies(r))
# Une comparaison demandee et impossible ne rend jamais un succes.
r = V.verifier(faire_runner(dict(CATALOGUE_ART, lignes={"ART": "NULL"})), "ART", [], [],
               None, lignes_avant=1520)
cas("lignes : --lignes-avant donne mais comptage illisible -> anomalie, jamais un succes",
    "lignes_non_mesurees" in anomalies(r) and r["succes"] is False, "%r" % anomalies(r))
r = V.verifier(faire_runner(CAT_PERTE), "ART", [], [], "2026-05-20T17:55:00")
cas("oldcolumns : --since EGAL a la create_date -> perte_colonnes (borne incluse)",
    anomalies(r) == ["perte_colonnes"], "%r" % anomalies(r))
r = V.verifier(faire_runner(CATALOGUE_ART), "ART", [], [], None)
cas("aucune attente donnee : le succes dit ce qu'il n'a pas verifie (info_aucune_attente)",
    r["succes"] is True and "info_aucune_attente" in infos(r), "%r" % infos(r))
r = V.verifier(faire_runner(CATALOGUE_ART), "ART", V.parser_expect("REF"), [], None)
cas("une attente donnee : pas d'info_aucune_attente",
    "info_aucune_attente" not in infos(r), "%r" % infos(r))


print("\n=== Table absente ===")

r = V.verifier(faire_runner(CATALOGUE_ART, table_presente=False), "ART",
               V.parser_expect("REF"), [], None)
cas("table absente : anomalie table_absente, et rien d'autre",
    anomalies(r) == ["table_absente"], "%r" % anomalies(r))
cas("table absente : le message oriente vers la BASE, pas vers le dictionnaire",
    "base voulue" in r["anomalies"][0]["message"], "%r" % r["anomalies"][0])


# ----------------------------------------------------------------------------------
print("\n=== Lecture seule : la barriere ===")


def refuse(requete):
    try:
        V._refuser_si_ecriture(requete)
    except SystemExit as e:
        return e.code == 2
    return False


cas("lecture seule : un SELECT sur le catalogue passe",
    not refuse("SET NOCOUNT ON; SELECT t.name FROM sys.tables t"))
for ordre in ("DROP TABLE [dbo].[ART]", "DELETE FROM sys.tables",
              "UPDATE x SET y=1", "INSERT INTO t VALUES(1)",
              "ALTER TABLE t ADD c int", "TRUNCATE TABLE t",
              "EXEC sp_rename 'a','b'", "CREATE TABLE t(a int)"):
    cas("lecture seule : refuse %r" % ordre.split()[0], refuse(ordre))
cas("lecture seule : refuse un SELECT qui cache un ordre d'ecriture",
    refuse("SET NOCOUNT ON; SELECT 1; DROP TABLE [dbo].[ART]"))
cas("lecture seule : ne confond pas un NOM de colonne avec un ordre",
    not refuse("SET NOCOUNT ON; SELECT c.name FROM sys.columns c "
               "WHERE c.name = 'CREATEUR'"))
# La « derniere barriere » laissait passer tout ce que sa liste ne nommait pas, et ses
# alternatives `sp_` / `xp_` ne pouvaient jamais correspondre (code mort, mesure).
cas("lecture seule : refuse SELECT ... INTO (qui CREE une table)",
    refuse("SET NOCOUNT ON; SELECT * INTO dbo.COPIE FROM sys.tables"))
cas("lecture seule : refuse une SECONDE instruction, meme de lecture",
    refuse("SET NOCOUNT ON; SELECT 1; SELECT 2"))
cas("lecture seule : refuse un point-virgule de plus, meme sans seconde instruction ni mot d'ecriture",
    refuse("SET NOCOUNT ON; SELECT 1;"))
cas("lecture seule : refuse xp_... meme sans EXEC", refuse("SET NOCOUNT ON; SELECT xp_cmdshell"))
cas("lecture seule : refuse sp_... meme sans EXEC", refuse("SET NOCOUNT ON; SELECT sp_who"))
for _mot in ("KILL 55", "DBCC CHECKDB", "WAITFOR DELAY '01:00:00'", "DISABLE TRIGGER ALL ON t",
             "NEXT VALUE FOR dbo.SEQ", "RECONFIGURE", "CHECKPOINT"):
    cas("lecture seule : refuse %s" % _mot.split()[0], refuse("SET NOCOUNT ON; SELECT 1 " + _mot))
cas("lecture seule : une table NOMMEE comme un mot-cle (BACKUP) n'est pas refusee",
    not refuse("SET NOCOUNT ON; SELECT t.name FROM sys.tables t WHERE t.name %s = 'BACKUP'"
               % V.COLLATE))
cas("lecture seule : sortir du litteral pour ecrire reste refuse",
    refuse("SET NOCOUNT ON; SELECT t.name FROM sys.tables t WHERE t.name = 'X' "
           "DROP TABLE t --'"))
cas("identifiant : refuse 'ART\\n' (le `$` de Python accepte un saut de ligne final)",
    not V.IDENTIFIANT.match("ART\n"))

# Formes essayees contre la barriere : deux etaient refusees AVANT la phase 2 et
# passaient apres (les litteraux etaient retires sans tenir compte des commentaires), et
# quatre passaient des l'origine.
for _titre, _q in (
        ("deux SELECT sans point-virgule (T-SQL n'en exige pas)", "SELECT 1 SELECT 2"),
        ("ecriture cachee par un `'` ouvert dans un commentaire",
         "SELECT 1 /* ' */ ; DROP TABLE X /* ' */"),
        ("la meme, avec un commentaire --", "SELECT 1 -- '\n; DROP TABLE X --'"),
        ("WRITETEXT (ecriture d'une colonne text)", "SELECT 1 WRITETEXT t.c @p 'x'"),
        ("UPDATETEXT", "SELECT 1 UPDATETEXT t.c @p 0 NULL 'x'"),
        ("RECEIVE (lecture DESTRUCTIVE d'une file Service Broker)",
         "SELECT 1 RECEIVE TOP(1) * FROM q"),
        ("SEND ON CONVERSATION", "SELECT 1 SEND ON CONVERSATION @h ('x')"),
        ("EXEC d'une chaine", "SELECT 1 EXEC('x')"),
        ("ce qui ne commence pas par SELECT", "DECLARE @x int")):
    cas("lecture seule : refuse %s" % _titre, refuse(_q))


def refuse_appel(fonction):
    try:
        fonction()
    except SystemExit as e:
        return e.code == 2
    return False


# Les fonctions de lecture valident le nom elles-memes : « --table est valide avant
# d'etre interpole » ne valait que pour la ligne de commande.
for _nom, _f in (("lire_table", V.lire_table), ("lire_colonnes", V.lire_colonnes),
                 ("lire_index", V.lire_index), ("lire_oldcolumns", V.lire_oldcolumns),
                 ("lire_tables_old", V.lire_tables_old)):
    _vues = []
    cas("%s : un nom injecte est refuse AVANT toute requete" % _nom,
        refuse_appel(lambda: _f(lambda q: (_vues.append(q) or []), "ART' OR '1'='1"))
        and _vues == [], "requetes emises : %r" % _vues)


# ----------------------------------------------------------------------------------
print("\n=== main() : les controles d'usage, lances comme le partenaire les lance ===")

SCRIPT_V = os.path.join(SKILL, "scripts", "verify_synchro.py")
# Un PATH reduit au seul Python : aucun lancement ci-dessous ne peut atteindre sqlcmd,
# donc aucune base -- meme si un controle d'usage venait a manquer.
PATH_SANS_SQLCMD = os.path.dirname(sys.executable)


def lancer_verify(*args):
    env = dict(os.environ, PATH=PATH_SANS_SQLCMD, PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run([sys.executable, SCRIPT_V] + list(args), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", env=env)
    return p.returncode, p.stdout, p.stderr


_joignable = shutil.which("sqlcmd", path=PATH_SANS_SQLCMD) is not None
cas("precondition : sqlcmd est hors d'atteinte des lancements ci-dessous", not _joignable)
if not _joignable:
    _BASE = ["--server", "SERVEUR_FICTIF", "--database", "BASE_FICTIVE"]
    for _titre, _args, _attendu in (
            ("sans -E", _BASE + ["--table", "ART"], "-E"),
            ("--table injecte", _BASE + ["-E", "--table", "ART;DROP"], "Nom de table invalide"),
            ("--since mal forme", _BASE + ["-E", "--table", "ART", "--since", "hier"],
             "Format --since invalide"),
            ("--lignes-avant negatif", _BASE + ["-E", "--table", "ART", "--lignes-avant", "-1"],
             "--lignes-avant"),
            ("--expect au nom invalide", _BASE + ["-E", "--table", "ART", "--expect", "A B"],
             "Nom de colonne invalide"),
            ("--index sans =", _BASE + ["-E", "--table", "ART", "--index", "IDX"],
             "Format --index invalide"),
            ("--dictionnaire introuvable",
             _BASE + ["-E", "--table", "ART", "--dictionnaire",
                      os.path.join(HERE, "dictionnaire-qui-nexiste-pas.dhsd")],
             "Dictionnaire introuvable")):
        _code, _out, _err = lancer_verify(*_args)
        cas("main, %s : exit 2 AVANT toute requete, et le message le dit" % _titre,
            _code == 2 and _attendu in _err and "sqlcmd introuvable" not in _err,
            "code=%s stderr=%r" % (_code, _err[:200]))
    _code, _out, _err = lancer_verify("--help")
    _aide = re.sub(r"\s+", " ", _out)
    # #1039 : l'aide faisait verifier la base ou la synchro ETAIT ALLEE -- dans le cas du
    # ticket, la verification confirmait l'erreur au lieu de la trouver.
    cas("aide : --database est la base VISEE, pas celle que le journal designe",
        re.search(r"(?i)--database DATABASE [^-]{0,120}vis(?:e|é)e", _aide)
        and "C'est la base lisible en clair ligne 1" not in _aide, _aide[:400])


# Le delai de connexion (`-l`) : la regle de joignabilite SQL du skill voisin l'exige, et rien
# ne le mesurait -- le script n'avait qu'un timeout de PROCESSUS (60 s).
import types
_cmds = []
_run_reel = V.subprocess.run
V.subprocess.run = lambda cmd, **kw: (_cmds.append(list(cmd))
                                      or types.SimpleNamespace(returncode=0, stdout="", stderr=""))
try:
    V._run("SERVEUR_FICTIF", "BASE_FICTIVE", "SET NOCOUNT ON; SELECT 1")
finally:
    V.subprocess.run = _run_reel
_l = (_cmds[0][_cmds[0].index("-l") + 1] if _cmds and "-l" in _cmds[0] else None)
cas("sqlcmd est lance avec un delai de connexion (-l) d'au plus 15 s",
    _l is not None and _l.isdigit() and 0 < int(_l) <= 15 and V.TIMEOUT_CONNEXION == int(_l),
    "commande=%r" % (_cmds[0] if _cmds else None))
cas("... et toujours en authentification Windows, sans mot de passe en ligne de commande",
    _cmds and "-E" in _cmds[0] and "-U" not in _cmds[0] and "-P" not in _cmds[0], "%r" % _cmds)
# Le VRAI `_run` relit la requete avant de l'envoyer : une ecriture est refusee (exit 2) avant
# que sqlcmd soit lance. Les autres cas eprouvent la barriere elle-meme, ou un faux `_run` qui
# l'appelle : aucun ne prouvait que le chemin reel la traverse (mutation survivante, mesuree).
_cmds_ecriture = []
V.subprocess.run = lambda cmd, **kw: (_cmds_ecriture.append(list(cmd))
                                      or types.SimpleNamespace(returncode=0, stdout="", stderr=""))
_err_sauve, sys.stderr = sys.stderr, io.StringIO()
try:
    V._run("SERVEUR_FICTIF", "BASE_FICTIVE", "SET NOCOUNT ON; DELETE FROM X")
    _code_ecriture = None
except SystemExit as e:
    _code_ecriture = e.code
finally:
    V.subprocess.run = _run_reel
    sys.stderr = _err_sauve
cas("lecture seule : le vrai _run refuse une ecriture (exit 2) AVANT de lancer sqlcmd",
    _code_ecriture == 2 and _cmds_ecriture == [], "code=%r commandes=%r" % (_code_ecriture, _cmds_ecriture))


# ----------------------------------------------------------------------------------
print("\n=== Decoupage de la sortie sqlcmd ===")

cas("decouper : une ligne devient une liste de colonnes",
    V.decouper("A|B|C\n") == [["A", "B", "C"]])
cas("decouper : les lignes vides sont ignorees",
    V.decouper("A|B\n\n\nC|D\n") == [["A", "B"], ["C", "D"]])
cas("decouper : un pied de page entre parentheses est ignore",
    V.decouper("A|B\n(1 rows affected)\n") == [["A", "B"]])
cas("decouper : les CR de fin de ligne Windows sont retires",
    V.decouper("A|B\r\n") == [["A", "B"]])
cas("decouper : une sortie vide rend une liste vide", V.decouper("") == [])


# ----------------------------------------------------------------------------------
print("\n=== Garde-fous d'usage ===")

cas("identifiant : un nom de table simple est accepte",
    bool(V.IDENTIFIANT.match("ART")))
for mauvais in ("ART;DROP", "dbo.ART", "ART'--", "1ART", "ART ", "[ART]"):
    cas("identifiant : refuse %r" % mauvais, not V.IDENTIFIANT.match(mauvais))

cas("colonnes_attendues_index : ajoute <TABLE>_ID en dernier",
    V.colonnes_attendues_index("ART", ["DOS", "REF"]) == ["DOS", "REF", "ART_ID"])
cas("colonnes_attendues_index : ne le double pas s'il est deja la",
    V.colonnes_attendues_index("ART", ["DOS", "ART_ID"]) == ["DOS", "ART_ID"])


# ----------------------------------------------------------------------------------
print("\n=== Le texte SQL des controles, confronte hors base ===")

# La suite contre une vraie base n'est pas toujours lancee, et son cas `<TABLE>_old` est
# vrai sur une base qui n'en porte aucune : le texte de ces requetes n'etait eprouve par
# rien (mutations du LIKE et du filtre d'index survivantes, mesure).
_vues = []


def espion(requete):
    _vues.append(requete)
    return faire_runner(CAT_VIDEE)(requete)


V.verifier(espion, "ART", [], [], None)
_q_old = [q for q in _vues if "[_]old" in q]
_q_lignes = [q for q in _vues if "sys.partitions" in q]
cas("SQL : la recherche des <TABLE>_old porte son joker (ART_old2) et son COLLATE",
    _q_old and "LIKE 'ART[_]old%'" in _q_old[0]
    and "t.name COLLATE Latin1_General_CI_AS LIKE" in _q_old[0], "%r" % _q_old)
# `V.COLLATE in requete` est VRAI pour une collation vide : le cas ci-dessus ne gardait rien.
# La valeur est ecrite ICI en toutes lettres, et CHAQUE recherche par nom de table la porte
# (sur une base `Latin1_General_BIN`, sans elle `art` ne trouve pas `ART`).
cas("SQL : la collation est explicite (insensible a la casse) et nommee en toutes lettres",
    V.COLLATE == "COLLATE Latin1_General_CI_AS", "COLLATE=%r" % V.COLLATE)
_par_nom = [q for q in _vues if re.search(r"t\.name\s+(COLLATE\s+\S+\s+)?(=|LIKE)", q)]
cas("SQL : TOUTE recherche par nom de table force la collation insensible a la casse",
    len(_par_nom) >= 4 and all("t.name COLLATE Latin1_General_CI_AS" in q for q in _par_nom),
    "%d requetes ; sans collation : %r" % (len(_par_nom), [q[:90] for q in _par_nom
                                                            if "COLLATE Latin1_General_CI_AS" not in q]))
cas("SQL : le comptage ne lit que le tas ou l'index cluster (index_id 0 ou 1)",
    _q_lignes and all("p.index_id IN (0, 1)" in q for q in _q_lignes), "%r" % _q_lignes)
_vues2 = []
V.lire_tables_old(lambda q: (_vues2.append(q) or []), "ART_X")
cas("SQL : le `_` du nom de table est echappe dans le LIKE",
    _vues2 and "LIKE 'ART[_]X[_]old%'" in _vues2[0], "%r" % _vues2)
# La raison MESUREE : un renommage garde la create_date de la table d'origine, donc seule
# la modify_date date le renommage. Lire l'autre colonne rendrait le cas mesure invisible.
cas("SQL : la date lue pour une <TABLE>_old est la modify_date, pas la create_date",
    _q_old and "t.modify_date" in _q_old[0] and "create_date" not in _q_old[0], "%r" % _q_old)
# Le temoin de la barriere : toutes les requetes que le script fabrique la passent.
cas("lecture seule : les requetes reelles du script passent toutes la barriere",
    len(_vues) >= 5 and all(not refuse(q) for q in _vues), "%d requetes" % len(_vues))


# ----------------------------------------------------------------------------------
print("\n=== Index : filtre et taux de remplissage (#1014) ===")

# La synchro cree ses index sans filtre ni taux de remplissage -- SAUF les index conditionnels
# du dictionnaire, materialises en index filtre (mesure sur deux bases X.13 : 0 taux de
# remplissage, 243 index filtres, tous de type 4). D'ou une INFORMATION, jamais une anomalie.
CAT_FILTRE = dict(CATALOGUE_ART, index=CATALOGUE_ART["index"] + [
    "INDEX_F|0|NONCLUSTERED|1|DOS|1|0", "INDEX_F|0|NONCLUSTERED|2|ART_ID|1|0",
    "INDEX_R|0|NONCLUSTERED|1|DOS|0|80", "INDEX_R|0|NONCLUSTERED|2|ART_ID|0|80",
    "INDEX_N|0|NONCLUSTERED|1|DOS|0|0", "INDEX_N|0|NONCLUSTERED|2|ART_ID|0|0"])
r = V.verifier(faire_runner(CAT_FILTRE), "ART", [],
               [V.parser_index("INDEX_F=DOS"), V.parser_index("INDEX_R=DOS"),
                V.parser_index("INDEX_N=DOS")], None)
_fr = {i["objet"] for i in r["informations"]
       if i["anomalie"] == "info_index_filtre_ou_remplissage"}
cas("index : un index attendu FILTRE est signale", "INDEX_F" in _fr, "%r" % _fr)
cas("index : un index attendu avec un taux de remplissage est signale", "INDEX_R" in _fr,
    "%r" % _fr)
cas("index : un index sans filtre ni taux n'est pas signale", "INDEX_N" not in _fr, "%r" % _fr)
cas("index : ni l'un ni l'autre n'est une anomalie", r["succes"] is True, "%r" % anomalies(r))
cas("index : le resume dit le filtre", "filtre" in r["index"]["detail"]["INDEX_F"],
    "%r" % r["index"]["detail"])


# ----------------------------------------------------------------------------------
print("\n=== #1034 : les colonnes que la base porte et qu'aucun dictionnaire ne declare ===")

# Le cas vecu : une colonne specifique ajoutee en base, declaree dans AUCUN dictionnaire
# du poste, supprimee au synchroauto suivant. Dictionnaires synthetiques, ecrits comme les
# vrais (ISO-8859-1, CRLF, zones documentees par managing-diva-dictionaries).
DICO_STANDARD = [
    ";>xwinobj      dictionnaire", "[Dictionnaire]", "Version=1,,,20260101120000,CREATEUR",
    "Nom=gtfdd.dhsd,gtfdd.dhsd,1",
    "[CHAMP]", "Nom=Ce1,Code enregistrement,1", "Gel=3", "Nature=1",
    "[CHAMP]", "Nom=Dos,Dossier,1", "Gel=3", "Nature=8",
    "[CHAMP]", "Nom=UserCr,Createur,1", "Gel=3", "Nature=20",
    "[CHAMP]", "Nom=UserMo,Modificateur,1", "Gel=3", "Nature=20",
    "[CHAMP]", "Nom=Niveau,Niveau,1", "Gel=3", "Nature=2",
    "[CHAMP]", "Nom=Ref,Référence de l'article,1", "Gel=3", "Nature=25", "NomOdbc=ArtCode",
    "Flags=o,1,n,n,n,n,n,n,n",
    "[CHAMP]", "Nom=Des,Désignation,1", "Gel=3", "Nature=80", "Flags=o,1,n,n,n,n,n,n,n",
    "[CHAMP]", "Nom=TabX,Tableau de flags,1", "Gel=3", "Nature=1,0*3",
    "[CHAMP]", "Nom=FamDc,Familles,1", "Gel=3", "Nature=8*3*4",
    "[CHAMP]", "Nom=UArt,Reserve distributeur ART,1", "Gel=3", "Nature=1500",
    "Flags=n,1,o,o,n,n,n,n,o",
    "[TABLE]", "Version=1,20260101120000,Createur,20260101120000,Createur",
    "Nom=ART,Article,1", "Taille=2100,2100", "Pack=0,0", "CE=Ce1,1", "[CHAMPS]",
    "Nom=Ce1,1,2,N,0,0,N,3", "Nom=Dos,2,2,N,0,0,N,3", "Nom=Ref,10,2,N,0,0,N,3",
    "Nom=Des,35,2,N,0,0,N,3", "Nom=TabX,115,2,N,0,0,N,3", "Nom=FamDc,118,2,N,0,0,N,3",
    "Nom=UserCr,214,2,N,0,0,N,3", "Nom=UserMo,234,2,N,0,0,N,3",
    "Nom=Filler,254,2,N,0,346,N,1", "Nom=UArt,600,2,N,0,0,N,3", "[/CHAMPS]",
    "[TABLE]", "Nom=ARTARB,Arbre des articles,1", "Taille=2110,2110", "[CHAMPS]",
    "TableInsere=ART,1,2100,0,1", "Nom=Niveau,2101,2,N,0,0,N,3", "[/CHAMPS]",
    "[BASE]", "Nom=GtfAt,Article tarif,1", "Fichier=I,0,GTFAT.DHFI", "[TABLES]",
    "Nom=ART,0", "[/TABLES]"]
DICO_SURCHARGE = [
    ";>xwinobj      dictionnaire", "[Dictionnaire]", "Nom=gtfdd.dhsd,gtfdd.dhsd,1",
    "[CHAMP]", "Nom=ZzRajoutFl,Flag de rajout,1", "Gel=1", "Nature=1,0",
    "Flags=n,1,n,n,n,n,n,n,n",
    "[CHAMPR]", "nom=UArt", "[CHAMPL]", "Nom=ZzRajoutFl,1,0,0,N,1", "[/CHAMPL]", "[/CHAMPR]",
    "[TABLEU]", "Nom=ART,Article,1"]
_DOSSIER_DICOS = tempfile.mkdtemp()


def dico(nom, lignes):
    chemin = os.path.join(_DOSSIER_DICOS, nom)
    with io.open(chemin, "w", encoding="iso-8859-1", newline="") as f:
        f.write("\r\n".join(lignes + [""]))
    return chemin


STD = dico("gtfdd.dhsd", DICO_STANDARD)
SUR = dico("gtfddu.dhsd", DICO_SURCHARGE)
CAT_SPE = dict(CATALOGUE_ART, colonnes=[
    "ART_ID|int|4|10|0|0", "CE1|char|1|0|0|0", "DOS|char|8|0|0|0", "REF|char|25|0|0|0",
    "DES|char|80|0|0|0", "TABX_0001|numeric|5|1|0|0", "TABX_0002|numeric|5|1|0|0",
    "TABX_0003|numeric|5|1|0|0", "FAMDC_00010001|char|8|0|0|0", "FAMDC_00030004|char|8|0|0|0",
    "USERCR|char|20|0|0|0", "USERMO|char|20|0|0|0", "ZZRAJOUTFL|numeric|5|1|0|0",
    "SPECIFX|char|30|0|0|1", "ARTCODE|char|25|0|0|1"])


def non_declarees(res):
    return [c["nom"] for c in (res.get("colonnes_non_declarees") or {}).get("colonnes", [])]


_modele = V.lire_dictionnaires([STD, SUR])
r = V.verifier(faire_runner(CAT_SPE), "ART", [], [], None, dictionnaires=_modele)
cas("non declarees : seules les colonnes qu'AUCUN dictionnaire ne declare sont rendues",
    non_declarees(r) == ["SPECIFX", "ARTCODE"], "%r" % non_declarees(r))
cas("non declarees : c'est une anomalie bloquante, qui les nomme",
    "colonnes_non_declarees" in anomalies(r) and r["succes"] is False
    and "SPECIFX" in [a for a in r["anomalies"]
                      if a["anomalie"] == "colonnes_non_declarees"][0]["message"],
    "%r" % anomalies(r))
cas("non declarees : les tableaux (_0001, _00010001) sont rapproches de leur champ",
    not [c for c in non_declarees(r) if c.startswith(("TABX", "FAMDC"))], "%r" % non_declarees(r))
cas("non declarees : le champ range dans le conteneur U de la surcharge est declare",
    "ZZRAJOUTFL" not in non_declarees(r), "%r" % non_declarees(r))
cas("non declarees : <TABLE>_ID, colonne technique, n'est jamais rendue",
    "ART_ID" not in non_declarees(r))
_artcode = [c for c in r["colonnes_non_declarees"]["colonnes"] if c["nom"] == "ARTCODE"]
cas("non declarees : une colonne qui porte un NomOdbc est RENDUE, avec la raison du doute",
    _artcode and "NomOdbc" in _artcode[0].get("note", ""), "%r" % _artcode)
cas("non declarees : la comparaison est concluante, et dit sur quels dictionnaires",
    r["colonnes_non_declarees"]["concluant"] is True
    and len(r["colonnes_non_declarees"]["dictionnaires"]) == 2
    and r["colonnes_non_declarees"]["tables_du_dictionnaire"] == ["ART (gtfdd.dhsd)"],
    "%r" % r["colonnes_non_declarees"])
r = V.verifier(faire_runner(CAT_SPE), "ART", [], [], None,
               dictionnaires=V.lire_dictionnaires([STD]))
cas("non declarees : sans la surcharge, son champ devient non declare (elle est bien lue)",
    "ZZRAJOUTFL" in non_declarees(r), "%r" % non_declarees(r))
r = V.verifier(faire_runner(dict(CAT_SPE, **{"sys.tables t\nWHERE": "ARTARB"})), "ARTARB",
               [], [], None, dictionnaires=_modele)
cas("non declarees : une table qui en EMBARQUE une autre (TableInsere) herite ses champs",
    "REF" not in non_declarees(r) and "ZZRAJOUTFL" not in non_declarees(r)
    and "SPECIFX" in non_declarees(r), "%r" % non_declarees(r))
r = V.verifier(faire_runner(CAT_SPE), "ART", [], [], None,
               dictionnaires=V.lire_dictionnaires([SUR]))
cas("non declarees : une table absente des dictionnaires rend NON CONCLUANT, pas la liste",
    anomalies(r) == ["table_absente_des_dictionnaires"] and non_declarees(r) == []
    and r["colonnes_non_declarees"]["concluant"] is False, "%r" % anomalies(r))
r = V.verifier(faire_runner(CAT_SPE), "ART", [], [], None)
cas("non declarees : sans --dictionnaire, rien n'est compare ni affirme",
    r.get("colonnes_non_declarees") is None
    and "colonnes_non_declarees" not in anomalies(r), "%r" % anomalies(r))
# Le dictionnaire est en ISO-8859-1 : ses accents (« Référence ») ne se lisent pas en UTF-8.
try:
    _lu = any("art" in d["tables"] for d in V.lire_dictionnaires([STD])["dicos"].values())
except UnicodeDecodeError:
    _lu = False
cas("non declarees : un dictionnaire ISO-8859-1 (libelles accentues) se lit", _lu, "")


# ----------------------------------------------------------------------------------
print("\n=== #1034 : ce qu'un dictionnaire declare, et ce qu'il ne declare pas ===")

# Quatre formes ou une colonne non declaree passait inapercue, et
# une ou une colonne du standard etait signalee a tort. Chacune est ici une forme du
# format, pas une invention : bornes des tableaux, second [CHAMPR] (que xwin7 ignore),
# NomOdbc d'une AUTRE table, espace de noms commun a deux dictionnaires, champ sans
# declaration.
ENTETE_GT = [";>xwinobj      dictionnaire", "[Dictionnaire]", "Nom=gtfdd.dhsd,gtfdd.dhsd,1"]


def modele_de(*paires):
    return V.lire_dictionnaires([dico(n, l) for n, l in paires])


def cat(table, noms):
    return dict(CATALOGUE_ART, **{"sys.tables t\nWHERE": table},
                colonnes=["%s|char|10|0|0|0" % n for n in noms])


def sortie_nd(table, noms, modele):
    r = V.verifier(faire_runner(cat(table, noms)), table, [], [], None, dictionnaires=modele)
    bloc = r.get("colonnes_non_declarees") or {}
    return ([c["nom"] for c in bloc.get("colonnes", [])], bloc.get("concluant"),
            [a["anomalie"] for a in r["anomalies"]])


# -- bornes d'un tableau : la Nature dit combien d'occurrences existent.
_m = modele_de(("bornes.dhsd", ENTETE_GT + [
    "[CHAMP]", "Nom=Ref,Reference,1", "Nature=25",
    "[CHAMP]", "Nom=Stat,Statistique,1", "Nature=8*3",
    "[CHAMP]", "Nom=Fam,Familles,1", "Nature=8*3*4",
    "[TABLE]", "Nom=CLI,Client,1", "[CHAMPS]", "Nom=Ref,1,2,N,0,0,N,3",
    "Nom=Stat,26,2,N,0,0,N,3", "Nom=Fam,50,2,N,0,0,N,3", "[/CHAMPS]"]))
_nd, _conc, _an = sortie_nd("CLI", [
    "CLI_ID", "REF", "STAT_0001", "STAT_0003", "FAM_00010001", "FAM_00030004",
    "REF_0001", "STAT_0004", "STAT_2025", "FAM_0001", "FAM_00040001"], _m)
cas("bornes : les occurrences DANS les dimensions de la Nature sont declarees",
    not {"STAT_0001", "STAT_0003", "FAM_00010001", "FAM_00030004"} & set(_nd), "%r" % _nd)
cas("bornes : une occurrence sur un champ SCALAIRE est signalee (REF_0001)",
    "REF_0001" in _nd, "%r" % _nd)
cas("bornes : une occurrence HORS borne est signalee (STAT_0004 sur *3)",
    "STAT_0004" in _nd, "%r" % _nd)
cas("bornes : un suffixe qui n'est pas un indice est signale (STAT_2025)",
    "STAT_2025" in _nd, "%r" % _nd)
cas("bornes : le mauvais NOMBRE de dimensions est signale (FAM_0001 sur *3*4)",
    "FAM_0001" in _nd and "FAM_00040001" in _nd, "%r" % _nd)
# Un indice s'ecrit sur QUATRE chiffres (mesure sur la projection SQL) : `_001` n'est pas
# un indice, c'est un nom de colonne -- et il doit etre signale.
_nd2, _c2, _a2 = sortie_nd("CLI", ["CLI_ID", "REF", "STAT_001", "STAT_00001"], _m)
cas("bornes : un suffixe qui n'a pas 4 chiffres par dimension n'est pas un indice",
    "STAT_001" in _nd2 and "STAT_00001" in _nd2, "%r" % _nd2)

# -- second [CHAMPR] : xwin7 l'ignore, donc ses champs ne sont PAS en base.
_m = modele_de(("std2.dhsd", ENTETE_GT + [
    "[CHAMP]", "Nom=UArt,Reserve,1", "Nature=1500",
    "[TABLE]", "Nom=ART,Article,1", "[CHAMPS]", "Nom=Ref,1,2,N,0,0,N,3",
    "Nom=UArt,26,2,N,0,0,N,3", "[/CHAMPS]"]),
    ("sur2.dhsd", ENTETE_GT + [
        "[CHAMP]", "Nom=ZzPremier,P,1", "Nature=10",
        "[CHAMP]", "Nom=ZzSecond,S,1", "Nature=10",
        "[CHAMPR]", "nom=UArt", "[CHAMPL]", "Nom=ZzPremier,1,0,0,N,1", "[/CHAMPL]", "[/CHAMPR]",
        "[CHAMPR]", "nom=UArt", "[CHAMPL]", "Nom=ZzSecond,11,0,0,N,1", "[/CHAMPL]", "[/CHAMPR]",
        "[TABLEU]", "Nom=ART,Article,1"]))
_nd, _conc, _an = sortie_nd("ART", ["ART_ID", "REF", "ZZPREMIER", "ZZSECOND"], _m)
cas("second [CHAMPR] : le champ du PREMIER bloc est declare",
    "ZZPREMIER" not in _nd, "%r" % _nd)
cas("second [CHAMPR] : celui du SECOND est signale (xwin7 ignore ce bloc)",
    "ZZSECOND" in _nd, "%r" % _nd)

# -- NomOdbc d'une AUTRE table : il ne doit pas apporter ses champs.
_m = modele_de(("odbc.dhsd", ENTETE_GT + [
    "[CHAMP]", "Nom=Ref,R,1", "Nature=25", "[CHAMP]", "Nom=UrlWeb,U,1", "Nature=80",
    "[TABLE]", "Nom=ART,Article,1", "[CHAMPS]", "Nom=Ref,1,2,N,0,0,N,3", "[/CHAMPS]",
    "[TABLE]", "Nom=ARTWEB,Article web,1", "NomOdbc=ART", "[CHAMPS]",
    "Nom=UrlWeb,1,2,N,0,0,N,3", "[/CHAMPS]"]))
_nd, _conc, _an = sortie_nd("ART", ["ART_ID", "REF", "URLWEB"], _m)
cas("NomOdbc : une AUTRE table dont le NomOdbc vaut le nom cherche n'apporte pas ses champs",
    "URLWEB" in _nd, "%r" % _nd)

# -- un compose qui se contient lui-meme (A -> B -> A) : sans garde de cycle, le depliage ne finit pas.
_m = modele_de(("cycle.dhsd", ENTETE_GT + [
    "[CHAMP]", "Nom=CA,A,1", "Nature=10", "[CHAMP]", "Nom=CB,B,1", "Nature=10",
    "[CHAMPR]", "nom=CA", "[CHAMPL]", "Nom=CB,1,0,0,N,3", "[/CHAMPL]",
    "nom=CB", "[CHAMPL]", "Nom=CA,1,0,0,N,3", "[/CHAMPL]", "[/CHAMPR]",
    "[TABLE]", "Nom=CYC,Cycle,1", "[CHAMPS]", "Nom=CA,1,2,N,0,0,N,3", "[/CHAMPS]"]))
try:
    _nd, _conc, _an = sortie_nd("CYC", ["CYC_ID", "CA", "CB", "AUTRE"], _m)
    _cycle = None
except RecursionError as e:
    _nd, _cycle = [], "RecursionError"
cas("cycle : le modele porte bien le cycle (CA -> CB -> CA) -- sinon le cas suivant ne garde rien",
    _m["dicos"]["gtfdd.dhsd"]["composes"] == {"ca": ["CB"], "cb": ["CA"]},
    "%r" % _m["dicos"]["gtfdd.dhsd"]["composes"])
cas("cycle : un compose qui se contient lui-meme ne boucle pas, ses deux niveaux sont declares",
    _cycle is None and _nd == ["AUTRE"], "%r %r" % (_cycle, _nd))

# -- deux dictionnaires distincts : les composes de l'un ne declarent rien chez l'autre.
_m = modele_de(("gt.dhsd", ENTETE_GT + [
    "[CHAMP]", "Nom=Lib,Libelle,1", "Nature=40",
    "[TABLE]", "Nom=ART,Article,1", "[CHAMPS]", "Nom=Ref,1,2,N,0,0,N,3",
    "Nom=Lib,26,2,N,0,0,N,3", "[/CHAMPS]"]),
    ("pp.dhsd", [";>xwinobj      dictionnaire", "[Dictionnaire]", "Nom=ppfdd.dhsd,ppfdd.dhsd,1",
                 "[CHAMP]", "Nom=Lib,Libelle,1", "Nature=40",
                 "[CHAMPR]", "nom=Lib", "[CHAMPL]", "Nom=Categorie,1,0,0,N,3",
                 "Nom=ContratTyp,11,0,0,N,3", "[/CHAMPL]", "[/CHAMPR]"]))
_nd, _conc, _an = sortie_nd("ART", ["ART_ID", "REF", "LIB", "CATEGORIE"], _m)
cas("deux dictionnaires : le compose `Lib` de l'autre ne declare pas CATEGORIE sur ART",
    "CATEGORIE" in _nd and "LIB" not in _nd, "%r" % _nd)

# -- champ sans declaration [CHAMP] : sa projection est inconnue -> non concluant.
_m = modele_de(("inconnu.dhsd", ENTETE_GT + [
    "[CHAMP]", "Nom=Code,C,1", "Nature=10",
    "[TABLE]", "Nom=ZSPE,Specifique,1", "[CHAMPS]", "Nom=Code,1,2,N,0,0,N,3",
    "Nom=UserTrace,11,2,N,0,0,N,3", "Nom=Filler,60,2,N,0,40,N,1", "[/CHAMPS]"]))
_r = V.verifier(faire_runner(cat("ZSPE", ["ZSPE_ID", "CODE"])), "ZSPE", [], [], None,
                dictionnaires=_m)
_bloc = _r["colonnes_non_declarees"]
cas("champ sans [CHAMP] : la comparaison n'est PAS concluante, et le champ est nomme",
    _bloc["concluant"] is False and "champs_sans_declaration" in anomalies(_r)
    and _bloc["champs_inconnus"] == ["UserTrace"], "%r %r" % (_bloc, anomalies(_r)))
cas("champ sans [CHAMP] : `Filler`, mot-cle de bourrage, n'en fait pas partie",
    "Filler" not in _bloc["champs_inconnus"], "%r" % _bloc["champs_inconnus"])
_nd, _conc, _an = sortie_nd("ZSPE", ["ZSPE_ID", "CODE", "USERCRDH"], _m)
cas("champ sans [CHAMP] : avec une colonne inexpliquee, la liste est rendue AVEC la reserve",
    _nd == ["USERCRDH"] and _conc is False, "%r %r" % (_nd, _an))

# -- table embarquee absente : la liste est rendue, mais non concluante.
_m = modele_de(("insere.dhsd", ENTETE_GT + [
    "[CHAMP]", "Nom=Niveau,N,1", "Nature=2",
    "[TABLE]", "Nom=ARTARB,Arbre,1", "[CHAMPS]", "TableInsere=ARTABSENTE,1,100,0,1",
    "Nom=Niveau,101,2,N,0,0,N,3", "[/CHAMPS]"]))
_nd, _conc, _an = sortie_nd("ARTARB", ["ARTARB_ID", "NIVEAU", "REF"], _m)
cas("table embarquee absente : non concluant, et la colonne inexpliquee est rendue",
    _conc is False and "REF" in _nd, "%r %r" % (_conc, _nd))

# -- l'homonyme : la borne est « AUCUNE colonne declaree », pas « presque aucune ».
_m = modele_de(("homo.dhsd", ENTETE_GT + [
    "[CHAMP]", "Nom=Code,C,1", "Nature=10",
    "[TABLE]", "Nom=ZH,Homonyme,1", "[CHAMPS]", "Nom=Code,1,2,N,0,0,N,3", "[/CHAMPS]"]))
_nd, _conc, _an = sortie_nd("ZH", ["ZH_ID", "CODE", "AUTRE1", "AUTRE2"], _m)
cas("homonyme : une seule colonne declaree suffit a rendre la liste (pas un homonyme)",
    _nd == ["AUTRE1", "AUTRE2"] and "aucune_colonne_declaree" not in _an, "%r %r" % (_nd, _an))

# -- [UNION] dans le [CHAMPS] d'une table : forme mesuree par `modifying-diva-entity`.
_m = modele_de(("union.dhsd", ENTETE_GT + [
    "[CHAMP]", "Nom=Code,C,1", "Nature=10", "[CHAMP]", "Nom=VueA,A,1", "Nature=20",
    "[CHAMP]", "Nom=VueB,B,1", "Nature=20", "[CHAMP]", "Nom=Libelle,L,1", "Nature=30",
    "[TABLE]", "Nom=HOTE,Hote,1", "[CHAMPS]", "Nom=Code,1,2,N,0,0,N,3",
    "[UNION]", "TailleUnion=12,20,N,1", "Nom=VueA,11,2,N,0,0,N,1",
    "Nom=VueB,11,2,N,0,0,N,1", "[/UNION]",
    "Nom=Libelle,31,2,N,0,0,N,1", "[/CHAMPS]",
    "[PROPLOC]", "ZoomRes=1", "Nom=Lib80", "[/PROPLOC]",
    "[TABLE]", "Nom=APRES,Table suivante,1", "[CHAMPS]", "Nom=Code,1,2,N,0,0,N,3", "[/CHAMPS]"]))
_nd, _conc, _an = sortie_nd("HOTE", ["HOTE_ID", "CODE", "VUEA", "VUEB", "LIBELLE"], _m)
cas("[UNION] dans un [CHAMPS] : les champs qui la SUIVENT restent declares",
    _nd == [], "%r" % _nd)
_nd, _conc, _an = sortie_nd("APRES", ["APRES_ID", "CODE"], _m)
cas("[PROPLOC] ne ferme pas le dictionnaire : la table suivante est encore lue",
    _nd == [] and "table_absente_des_dictionnaires" not in _an, "%r %r" % (_nd, _an))


# ----------------------------------------------------------------------------------
print("\n=== #1034 : les formes REELLES du standard (mesure sur une base X.13 entiere) ===")

# Premiere livraison, confrontee a une vraie base et a ses 27 dictionnaires : 388 tables et
# 5 958 colonnes du STANDARD rendues « non declarees ». Deux causes, mesurees : un
# [UNION] dans le bloc [CHAMPR] faisait perdre tous les composes definis apres lui, et
# les composes s'EMBOITENT (`GrRef` -> `FullRef` + `Sref` -> `Sref1` + `Sref2`). Et le
# niveau qui porte la colonne varie : le compose (`USERCRDH`, `IBAN3`), ou ses feuilles
# (`REF`, `ARTIND`...). Les blocs ci-dessous reprennent ces formes, dans l'ordre reel :
# des composes AVANT et APRES l'union.
DICO_REEL = [
    "[Dictionnaire]", "Nom=gtfdd.dhsd,gtfdd.dhsd,1",
    "[CHAMP]", "Nom=TexCodTb,Table texte,1", "Gel=3", "Nature=11*2*4",
    "[CHAMP]", "Nom=GrRef,Reference sous-reference1 sous-reference2,1", "Gel=3", "Nature=49",
    "[CHAMPR]",
    "nom=FullRef", "[CHAMPL]", "Nom=Ref,1,0,0,N,3", "Nom=ArtInd,26,0,0,N,3", "[/CHAMPL]",
    "nom=GrRef", "[CHAMPL]", "Nom=FullRef,1,0,0,N,3", "Nom=Sref,34,0,0,N,3", "[/CHAMPL]",
    "nom=Iban3", "[CHAMPL]", "[UNION]", "TailleUnion=1,30,N,3", "Nom=Rib,1,0,0,N,3",
    "Nom=BBAN,1,0,0,N,3", "[/UNION]", "[/CHAMPL]",
    "nom=Sref", "[CHAMPL]", "Nom=Sref1,1,0,0,N,3", "Nom=Sref2,9,0,0,N,3", "[/CHAMPL]",
    "nom=TexCodTb", "[CHAMPL]", "Nom=TexCod,1,0,0,N,3", "[/CHAMPL]",
    "nom=UserCrDh", "[CHAMPL]", "Nom=UserCrDt,1,0,0,N,3", "Nom=UserCrHms,9,0,0,N,3",
    "[/CHAMPL]",
    "nom=UserCrDt", "[CHAMPL]", "Nom=UserCrDtA,1,0,0,N,3", "Nom=UserCrDtM,5,0,0,N,3",
    "[/CHAMPL]",
    "[/CHAMPR]",
    "[TABLE]", "Nom=Mouv,Mouvement,1", "Taille=3700,3700", "[CHAMPS]",
    "Nom=Ce1,1,2,N,0,0,N,3", "Nom=Dos,2,2,N,0,0,N,3", "Nom=GrRef,24,2,N,0,0,N,3",
    "Nom=TexCodTb,73,2,N,0,0,N,3", "Nom=Iban3,161,2,N,0,0,N,3",
    "Nom=UserCrDh,191,2,N,0,0,N,3", "Nom=UMouv,2301,2,N,0,0,N,3", "[/CHAMPS]",
    "[PROPLOC]", "Nom=Lib80", "[/PROPLOC]",
    "[TABLE]", "Nom=Calendrier,Calendrier,1", "[CHAMPS]", "Nom=Key,1,2,N,0,0,N,3",
    "Nom=DureeCalculee,9,2,N,0,0,N,3", "[/CHAMPS]"]
_DOSSIER_REEL = tempfile.mkdtemp()
REEL = os.path.join(_DOSSIER_REEL, "gtfdd.dhsd")
with io.open(REEL, "w", encoding="iso-8859-1", newline="") as f:
    f.write("\r\n".join(DICO_REEL + [""]))
_mod_reel = V.lire_dictionnaires([REEL])
CAT_MOUV = dict(CATALOGUE_ART, **{"sys.tables t\nWHERE": "MOUV"}, colonnes=[
    "MOUV_ID|int|4|10|0|0", "CE1|char|1|0|0|0", "DOS|char|8|0|0|0",
    "REF|char|25|0|0|0", "ARTIND|char|8|0|0|0", "SREF1|char|8|0|0|0", "SREF2|char|8|0|0|0",
    "TEXCOD_00010001|char|11|0|0|0", "TEXCOD_00020004|char|11|0|0|0",
    "IBAN3|char|30|0|0|0", "USERCRDH|datetime2|8|27|7|1", "SPECIFX|char|30|0|0|1"])
r = V.verifier(faire_runner(CAT_MOUV), "MOUV", [], [], None, dictionnaires=_mod_reel)
cas("formes reelles : un [UNION] ne fait plus perdre les composes definis APRES lui",
    not [c for c in non_declarees(r) if c.startswith(("SREF", "TEXCOD"))],
    "%r" % non_declarees(r))
cas("formes reelles : les composes emboites sont deplies jusqu'aux feuilles (REF, ARTIND)",
    "REF" not in non_declarees(r) and "ARTIND" not in non_declarees(r), "%r" % non_declarees(r))
cas("formes reelles : un tableau se projette sous le nom de son ELEMENT (TEXCOD_00010001)",
    not [c for c in non_declarees(r) if c.startswith("TEXCOD")], "%r" % non_declarees(r))
cas("formes reelles : un compose peut etre lui-meme la colonne (USERCRDH, IBAN3)",
    "USERCRDH" not in non_declarees(r) and "IBAN3" not in non_declarees(r),
    "%r" % non_declarees(r))
cas("formes reelles : le specifique non declare reste le SEUL signale",
    non_declarees(r) == ["SPECIFX"] and "colonnes_non_declarees" in anomalies(r),
    "%r" % non_declarees(r))
CAT_CAL = dict(CATALOGUE_ART, **{"sys.tables t\nWHERE": "CALENDRIER"}, colonnes=[
    "DATEID|int|4|10|0|0", "MOIS_NOM|varchar|20|0|0|1", "SEMAINE_ANNEE|int|4|10|0|1"])
r = V.verifier(faire_runner(CAT_CAL), "CALENDRIER", [], [], None, dictionnaires=_mod_reel)
cas("homonyme : une table dont AUCUNE colonne n'est declaree rend NON CONCLUANT, sans liste",
    anomalies(r)[:1] == ["aucune_colonne_declaree"] and non_declarees(r) == []
    and r["colonnes_non_declarees"]["concluant"] is False, "%r" % anomalies(r))
shutil.rmtree(_DOSSIER_REEL, ignore_errors=True)
shutil.rmtree(_DOSSIER_DICOS, ignore_errors=True)


# ----------------------------------------------------------------------------------
print("\n=== Le 4e drapeau : les niveaux qui portent une colonne ===")

# Essai de synchro (base d'un projet X.13) : dans le conteneur U<Table> d'une surcharge, un
# groupe a `n` dont les deux membres sont a `n` a donne TROIS colonnes ; un groupe a `o` aux
# membres a `n`, deux. Regle : chaque niveau dont le 4e drapeau EFFECTIF n'est pas `o` a sa
# colonne, et la composition se deplie sous un niveau a `n` comme sous un niveau a `o`.
# Drapeau effectif : le [PROPLOC] de la table s'il le redefinit (et ne vaut pas `i`), sinon le
# [CHAMP]. Tous les `Flags=` sont ecrits : un drapeau absent n'est pas ce qu'on eprouve ici.
_DOSSIER_DRAPEAU = tempfile.mkdtemp()


def ecrire_dico(dossier, nom, lignes):
    chemin = os.path.join(dossier, nom)
    with io.open(chemin, "w", encoding="iso-8859-1", newline="") as f:
        f.write("\r\n".join(lignes + [""]))
    return chemin


def champ(nom, nature, quatrieme, libelle="Champ d'essai"):
    return ["[CHAMP]", "Nom=%s,%s,1" % (nom, libelle), "Gel=3", "Nature=%s" % nature,
            "Flags=n,1,n,%s,n,n,n,n,n" % quatrieme]


ZZ_STD = (["[Dictionnaire]", "Nom=zzfdd.dhsd,zzfdd.dhsd,1"]
          + champ("Dos", "8", "n") + champ("Ref", "25", "n", "Référence")
          + champ("GrOk", "20", "o") + champ("OkPref", "10", "n") + champ("OkNo", "10", "n")
          + champ("GrDbl", "20", "n") + champ("DblPref", "10", "n") + champ("DblNo", "10", "n")
          + champ("LocO", "5", "n") + champ("LocN", "5", "o") + champ("LocI", "5", "o")
          + champ("Tab", "3*4", "n")
          + ["[CHAMP]", "Nom=UZzTab,Reserve distributeur ZzTab,1", "Gel=3", "Nature=100",
             "Flags=n,1,o,o,n,n,n,n,o",
             "[TABLE]", "Nom=ZZTAB,Table d'essai,1", "[CHAMPS]",
             "Nom=Dos,1,2,N,0,0,N,3", "Nom=Ref,9,2,N,0,0,N,3", "Nom=GrOk,34,2,N,0,0,N,3",
             "Nom=GrDbl,54,2,N,0,0,N,3", "Nom=LocO,74,2,N,0,0,N,3", "Nom=LocN,79,2,N,0,0,N,3",
             "Nom=LocI,84,2,N,0,0,N,3", "Nom=Tab,89,2,N,0,0,N,3", "Nom=UZzTab,101,2,N,0,0,N,3",
             "[/CHAMPS]",
             "[PROPLOC]", "Flags=i,i,i,o,i,i,i,i,i", "Nom=LocO",
             "Flags=i,i,i,n,i,i,i,i,i", "Nom=LocN",
             "Flags=i,i,i,i,i,i,i,i,i", "Nom=LocI", "[/PROPLOC]",
             "[CHAMPR]",
             "nom=GrOk", "[CHAMPL]", "Nom=OkPref,1,0,0,N,1", "Nom=OkNo,11,0,0,N,1", "[/CHAMPL]",
             "nom=GrDbl", "[CHAMPL]", "Nom=DblPref,1,0,0,N,1", "Nom=DblNo,11,0,0,N,1",
             "[/CHAMPL]", "[/CHAMPR]"])
ZZ_SUR = (["[Dictionnaire]", "Nom=zzfdd.dhsd,zzfdd.dhsd,1"] + champ("ZzSpec", "10", "n")
          + ["[CHAMPR]", "nom=UZzTab", "[CHAMPL]", "Nom=ZzSpec,1,0,0,N,1", "[/CHAMPL]",
             "[/CHAMPR]", "[TABLEU]", "Nom=ZZTAB,Table d'essai,1"])
ZZ_STD_F = ecrire_dico(_DOSSIER_DRAPEAU, "zzfdd.dhsd", ZZ_STD)
ZZ_SUR_F = ecrire_dico(_DOSSIER_DRAPEAU, "zzfddu.dhsd", ZZ_SUR)
_MOD_ZZ = V.lire_dictionnaires([ZZ_STD_F, ZZ_SUR_F])
# La table complete, telle qu'une synchro de ces deux dictionnaires la laisse : le groupe a
# `n` ET ses membres, les membres du groupe a `o`, LocN (redefini `n`), une occurrence du
# tableau, le champ de la surcharge, et les deux colonnes techniques.
ZZ_COMPLETE = ["ZZTAB_ID|int|4|10|0|0", "ZZTAB_ROWVERSION|timestamp|8|0|0|0",
               "DOS|char|8|0|0|0", "REF|char|25|0|0|0", "OKPREF|char|10|0|0|0",
               "OKNO|char|10|0|0|0", "GRDBL|char|20|0|0|0", "DBLPREF|char|10|0|0|0",
               "DBLNO|char|10|0|0|0", "LOCN|char|5|0|0|0", "TAB_0001|char|3|0|0|0",
               "ZZSPEC|char|10|0|0|0"]


def zz(colonnes, full=False, modele=None):
    cat_zz = dict(CATALOGUE_ART, **{"sys.tables t\nWHERE": "ZZTAB"}, colonnes=colonnes,
                  index=[], lignes={"ZZTAB": 3})
    return V.verifier(faire_runner(cat_zz), "ZZTAB", [], [], None, full=full,
                      dictionnaires=modele or _MOD_ZZ)


def sans(*noms):
    return [l for l in ZZ_COMPLETE if l.split("|")[0] not in noms]


def info(res, cle):
    return [i for i in res["informations"] if i["anomalie"] == cle]


def sans_colonne(res):
    return [c for i in info(res, "info_champs_sans_colonne") for c in i["champs"]]


r = zz(ZZ_COMPLETE)
# Mutation : retirer `_rowversion` de la colonne technique -> ce cas tombe.
cas("_ROWVERSION : la colonne technique <TABLE>_ROWVERSION n'est pas une colonne non declaree",
    "colonnes_non_declarees" not in anomalies(r) and r["succes"] is True
    and r["colonnes_non_declarees"]["concluant"] is True, "%r" % r["anomalies"])
cas("table complete : aucun niveau sans colonne (le groupe a `n` et ses membres sont en base)",
    not info(r, "info_champs_sans_colonne"), "%r" % info(r, "info_champs_sans_colonne"))

r = zz(sans("ZZSPEC"))
cas("membre a `n` d'un U<Table> sans colonne -> info_champs_sans_colonne, et succes reste vrai",
    sans_colonne(r) == ["ZzSpec"] and r["succes"] is True
    and "info_champs_sans_colonne" not in anomalies(r), "C=%r anomalies=%r" % (sans_colonne(r), anomalies(r)))
_msg = (info(r, "info_champs_sans_colonne") or [{}])[0].get("message", "")
cas("info_champs_sans_colonne : le message dit le 4e drapeau et ce que l'essai a mesure (ALTER TABLE ... ADD)",
    "4e drapeau" in _msg and "ALTER TABLE ... ADD" in _msg and "essai" in _msg, _msg)

r = zz(sans("ZZSPEC", "OKPREF"))
cas("groupe a `o`, membres a `n` : le membre absent est un C, le groupe (absent aussi) n'en est pas un",
    "OkPref" in sans_colonne(r) and "GrOk" not in sans_colonne(r), "%r" % sans_colonne(r))

r = zz(sans("LOCN"))
# Mutation : lire le 3e drapeau du [PROPLOC] au lieu du 4e, ou ignorer le [PROPLOC] -> tombe.
cas("[PROPLOC] a `n` sur un champ global `o` -> C ; [PROPLOC] a `o` sur un champ global `n` -> pas de C",
    sans_colonne(r) == ["LocN"], "%r" % sans_colonne(r))
r = zz(sans("LOCN", "ZZSPEC"))
cas("[PROPLOC] a `i` : herite du [CHAMP] (`o`) -> pas de C pour LocI ; les autres C sont la",
    sorted(sans_colonne(r)) == ["LocN", "ZzSpec"] and "LocI" not in sans_colonne(r), "%r" % sans_colonne(r))

r = zz(ZZ_COMPLETE)
_dbl = info(r, "info_projection_double")
cas("groupe `n` / membres `n` -> info_projection_double, une entree, qui nomme le groupe et ses sous-champs",
    len(_dbl) == 1 and _dbl[0]["groupe"] == "GrDbl" and _dbl[0]["sous_champs"] == ["DblPref", "DblNo"]
    and _dbl[0]["colonnes_en_base"] == ["GrDbl", "DblPref", "DblNo"], "%r" % _dbl)
_msg = (_dbl or [{}])[0].get("message", "")
cas("info_projection_double : les deux correctifs, et le choix laisse au developpeur",
    "masquer le groupe" in _msg and "masquer les sous-champs" in _msg
    and "choix reste au developpeur" in _msg and "CreDh" in _msg, _msg)
cas("info_projection_double : non bloquante, et le groupe a `o` n'en rend pas",
    r["succes"] is True and not [d for d in _dbl if d["groupe"] == "GrOk"], "%r" % _dbl)
r = zz(sans("GRDBL", "DBLPREF", "DBLNO"))
cas("info_projection_double : emise meme quand aucune des colonnes n'est encore en base (pre-vol)",
    [d["groupe"] for d in info(r, "info_projection_double")] == ["GrDbl"]
    and set(sans_colonne(r)) == {"GrDbl", "DblPref", "DblNo"}, "%r" % r["informations"])

r = zz(sans("TAB_0001"))
cas("tableau : sans aucune occurrence, le niveau est un C",
    "Tab" in sans_colonne(r), "%r" % sans_colonne(r))
r = zz(ZZ_COMPLETE)
cas("tableau : une seule occurrence (TAB_0001 sur 4) suffit -- pas de C",
    "Tab" not in sans_colonne(r) and not info(r, "info_champs_sans_colonne"), "%r" % r["informations"])

# `Filler` (bourrage) et un niveau sans declaration [CHAMP] n'ont pas de projection connue : ils
# ne sont jamais « sans colonne ». Le champ declare, lui, l'est.
_FIL = ecrire_dico(_DOSSIER_DRAPEAU, "zzfil.dhsd", ["[Dictionnaire]", "Nom=zzfil.dhsd,zzfil.dhsd,1"]
                   + champ("Dos", "8", "n") + champ("GrX", "20", "o")
                   + ["[TABLE]", "Nom=ZZFIL,Bourrage,1", "[CHAMPS]", "Nom=Dos,1,2,N,0,0,N,3",
                      "Nom=GrX,9,2,N,0,0,N,3", "Nom=Filler,29,2,N,0,20,N,1", "[/CHAMPS]",
                      "[CHAMPR]", "nom=GrX", "[CHAMPL]", "Nom=SansDecl,1,0,0,N,1", "[/CHAMPL]",
                      "[/CHAMPR]"])
_cat_fil = dict(CATALOGUE_ART, **{"sys.tables t\nWHERE": "ZZFIL"}, index=[], lignes={"ZZFIL": 1},
                colonnes=["ZZFIL_ID|int|4|10|0|0"])
r = V.verifier(faire_runner(_cat_fil), "ZZFIL", [], [], None, dictionnaires=V.lire_dictionnaires([_FIL]))
cas("Filler et un niveau sans [CHAMP] ne sont jamais sans colonne ; le champ declare absent l'est",
    sans_colonne(r) == ["Dos"], "%r" % r["informations"])

def table_seule(table, lignes_dico, colonnes):
    """Un dictionnaire d'une table, confronte a un catalogue simule : le resultat de verifier."""
    f = ecrire_dico(_DOSSIER_DRAPEAU, "%s.dhsd" % table.lower(),
                    ["[Dictionnaire]", "Nom=%s.dhsd,%s.dhsd,1" % (table.lower(), table.lower())]
                    + lignes_dico)
    c = dict(CATALOGUE_ART, **{"sys.tables t\nWHERE": table}, index=[], lignes={table: 1},
             colonnes=colonnes)
    return V.verifier(faire_runner(c), table, [], [], None, dictionnaires=V.lire_dictionnaires([f]))


# Un `Nom=` de [PROPLOC] sans `Flags=` juste avant lui ne redefinit pas le drapeau : le `Flags=`
# ne vaut que pour le `Nom=` qui le suit. Forme reelle : un [PROPLOC] `Nom=<champ>` seul, dans
# le dictionnaire d'un projet.
r = table_seule("ZZPLOC", champ("PlA", "5", "n") + champ("PlB", "5", "n") + champ("PlC", "5", "n")
                + ["[TABLE]", "Nom=ZZPLOC,Proploc,1", "[CHAMPS]", "Nom=PlA,1,2,N,0,0,N,3",
                   "Nom=PlB,6,2,N,0,0,N,3", "Nom=PlC,11,2,N,0,0,N,3", "[/CHAMPS]",
                   "[PROPLOC]", "Flags=i,i,i,o,i,i,i,i,i", "Nom=PlA", "Nom=PlB", "[/PROPLOC]",
                   "[PROPLOC]", "Nom=PlC", "[/PROPLOC]"],
                ["ZZPLOC_ID|int|4|10|0|0"])
# Mutation : ne plus remettre l'attente a vide apres un `Nom=` du [PROPLOC] -> tombe.
cas("[PROPLOC] : un Nom= sans Flags= juste avant lui ne redefinit pas le drapeau (seul PlA est masque)",
    sans_colonne(r) == ["PlB", "PlC"], "%r" % sans_colonne(r))

# Un [CHAMP] sans `Flags=` est lu non masque ; le 4e drapeau se lit sans la casse ; une occurrence
# `_NNNN` ne compte que si ses indices tiennent dans les dimensions du niveau.
r = table_seule("ZZCASSE",
                champ("Ancre", "5", "n")
                + ["[CHAMP]", "Nom=SansFlags,Sans Flags,1", "Gel=3", "Nature=5"]
                + ["[CHAMP]", "Nom=MajO,Masque en majuscules,1", "Gel=3", "Nature=5",
                   "Flags=N,1,N,O,N,N,N,N,N"]
                + ["[CHAMP]", "Nom=MajN,Non masque en majuscules,1", "Gel=3", "Nature=5",
                   "Flags=N,1,N,N,N,N,N,N,N"]
                + champ("Code", "10", "n") + champ("Tab2", "3*4", "n")
                + ["[TABLE]", "Nom=ZZCASSE,Casse,1", "[CHAMPS]", "Nom=Ancre,1,2,N,0,0,N,3",
                   "Nom=SansFlags,6,2,N,0,0,N,3", "Nom=MajO,11,2,N,0,0,N,3",
                   "Nom=MajN,16,2,N,0,0,N,3", "Nom=Code,21,2,N,0,0,N,3", "Nom=Tab2,31,2,N,0,0,N,3",
                   "[/CHAMPS]"],
                ["ZZCASSE_ID|int|4|10|0|0", "ANCRE|char|5|0|0|0", "CODE_2024|char|10|0|0|0",
                 "TAB2_0005|char|3|0|0|0"])
_c = sans_colonne(r)
# Mutation : `drapeau == "n"` au lieu de `drapeau != "o"` -> tombe.
cas("[CHAMP] sans Flags= : lu NON masque -- sans colonne, il est un C",
    "SansFlags" in _c, "%r" % _c)
# Mutation : ne plus mettre le drapeau en minuscules -> tombe.
cas("4e drapeau lu sans la casse : `O` masque (pas de C), `N` ne masque pas (C)",
    "MajO" not in _c and "MajN" in _c, "%r" % _c)
# Mutation : accepter toute occurrence `_NNNN`, sans regarder les dimensions -> tombe.
cas("occurrence `_NNNN` hors des dimensions (CODE_2024 sur un scalaire, TAB2_0005 sur *4) : ne compte pas",
    "Code" in _c and "Tab2" in _c and sorted(non_declarees(r)) == ["CODE_2024", "TAB2_0005"],
    "C=%r D=%r" % (_c, non_declarees(r)))

# `TableInsere=` : le script applique le [PROPLOC] de la table EMBARQUEE (celle qui porte le
# champ dans son [CHAMPS]), pas celui de la table hote. La mesure ne departage pas les deux
# lectures (aucune table de la base) : ce cas FIXE le choix du script.
r = table_seule("ZZHOTE", champ("H1", "5", "n") + champ("E1", "5", "n") + champ("E2", "5", "n")
                + ["[TABLE]", "Nom=ZZEMB,Embarquee,1", "[CHAMPS]", "Nom=E1,1,2,N,0,0,N,3",
                   "Nom=E2,6,2,N,0,0,N,3", "[/CHAMPS]",
                   "[PROPLOC]", "Flags=i,i,i,o,i,i,i,i,i", "Nom=E1", "[/PROPLOC]",
                   "[TABLE]", "Nom=ZZHOTE,Hote,1", "[CHAMPS]", "TableInsere=ZZEMB,1,10,0,1",
                   "Nom=H1,11,2,N,0,0,N,3", "[/CHAMPS]",
                   "[PROPLOC]", "Flags=i,i,i,o,i,i,i,i,i", "Nom=E2", "[/PROPLOC]"],
                ["ZZHOTE_ID|int|4|10|0|0", "H1|char|5|0|0|0"])
# Mutation : appliquer le [PROPLOC] de la table hote -> tombe.
cas("TableInsere= : le [PROPLOC] de la table embarquee s'applique (E1 masque), celui de l'hote non (E2 est un C)",
    sans_colonne(r) == ["E2"], "%r" % sans_colonne(r))

# Au-dela d'un niveau de composition : le script applique la meme regle ; l'essai de synchro n'en
# a mesure qu'un. La documentation est citee a la lettre (« Si "oui" ... », « il faut choisir ... »),
# sans lui preter « non masque -> colonne », qui est l'essai.
r = table_seule("ZZCHAINE", champ("G2", "30", "n") + champ("S2", "20", "n") + champ("M2", "10", "n")
                + ["[TABLE]", "Nom=ZZCHAINE,Chaine,1", "[CHAMPS]", "Nom=G2,1,2,N,0,0,N,3", "[/CHAMPS]",
                   "[CHAMPR]", "nom=G2", "[CHAMPL]", "Nom=S2,1,0,0,N,1", "[/CHAMPL]",
                   "nom=S2", "[CHAMPL]", "Nom=M2,1,0,0,N,1", "[/CHAMPL]", "[/CHAMPR]"],
                ["ZZCHAINE_ID|int|4|10|0|0", "G2|char|30|0|0|0", "S2|char|20|0|0|0", "M2|char|10|0|0|0"])
_ch = {d["groupe"]: d for d in info(r, "info_projection_double")}
# Mutation : ne transmettre que le parent direct comme ancetre -> tombe.
cas("composition a deux niveaux : le groupe G2 nomme S2 ET M2, a 2 niveaux ; S2 nomme M2, a 1 niveau",
    _ch.get("G2", {}).get("sous_champs") == ["S2", "M2"] and _ch["G2"].get("niveaux_de_composition") == 2
    and _ch.get("S2", {}).get("sous_champs") == ["M2"] and _ch["S2"].get("niveaux_de_composition") == 1,
    "%r" % {g: (d["sous_champs"], d.get("niveaux_de_composition")) for g, d in _ch.items()})
_m2, _m1 = _ch.get("G2", {}).get("message", ""), _ch.get("S2", {}).get("message", "")
cas("au-dela d'un niveau, le message cite la documentation et dit que l'essai n'en a mesure qu'un ; "
    "sur un niveau, il cite les deux",
    "page 'Champs'" in _m2 and "n'en a mesure qu'un" in _m2 and "trois colonnes" not in _m2
    and "page 'Champs'" in _m1 and "un niveau de composition" in _m1 and "trois colonnes" in _m1,
    "%s || %s" % (_m2[:300], _m1[:300]))
# Mutation : remettre « dit la regle champ par champ : un champ dont la case n'est pas cochee est
# cree dans la table SQL » -> tombe.
cas("info_projection_double : la documentation est citee a la lettre (les deux phrases), sans la reciproque pretee",
    all("Si \"oui\", le champ n'apparait pas dans le fichier SQL ; il n'est pas cree dans la table SQL" in m
        and "il faut choisir si c'est le champ ou les sous-champs qui doivent etre definis dans la base SQL" in m
        and "n'est pas cochee est cree" not in m and "champ par champ" not in m for m in (_m1, _m2)),
    "%s" % _m1[:400])

r = zz(sans("ZZSPEC"), modele=V.lire_dictionnaires([ZZ_SUR_F]))
cas("table absente des dictionnaires : ni C ni projection double (la comparaison n'a pas de sens)",
    anomalies(r) == ["table_absente_des_dictionnaires"] and not r["informations"], "%r" % r["informations"])
r = zz(["ZZTAB_ID|int|4|10|0|0", "AUTRE1|char|1|0|0|0", "AUTRE2|char|1|0|0|0"])
cas("homonyme (aucune colonne declaree) : ni C ni projection double",
    "aucune_colonne_declaree" in anomalies(r) and not r["informations"], "%r" % r["informations"])

r = zz(ZZ_COMPLETE, full=True)
_nat = {n["colonne"]: n for n in r["colonnes"].get("natures", [])}
# Mutation : ne pas rendre les natures avec --full -> tombe.
cas("--full avec --dictionnaire : chaque colonne d'un niveau declare porte sa Nature a cote de son type",
    _nat.get("REF") == {"colonne": "REF", "nature": "25", "type": "char(25)"}
    and _nat.get("TAB_0001", {}).get("nature") == "3*4" and "ZZTAB_ID" not in _nat, "%r" % _nat)
cas("--full : la Nature est montree, jamais jugee (aucune anomalie de type)",
    r["succes"] is True and not [a for a in r["anomalies"] if "type" in a["anomalie"]], "%r" % anomalies(r))
cas("sans --full : les natures ne sont pas deversees",
    "natures" not in zz(ZZ_COMPLETE)["colonnes"], "")


# ----------------------------------------------------------------------------------
print("\n=== Les deux pages d'accord : l'exemple de managing-diva-dictionaries, lu par ce lecteur ===")

# La page `dhsd-5-zones.md` (skill managing-diva-dictionaries) annonce, pour chacun de ses
# dictionnaires fictifs, les colonnes de la table. Ce lecteur doit donner exactement celles-la :
# toutes presentes -> ni colonne non declaree ni niveau sans colonne ; chacune retiree -> c'est
# elle, et elle seule, que le lecteur dit sans colonne.
_PAGE_MDD = os.path.join(os.path.dirname(SKILL), "managing-diva-dictionaries", "reference",
                         "dhsd-5-zones.md")
with io.open(_PAGE_MDD, encoding="utf-8") as _f:
    _txt = _f.read()
_i = _txt.index("### Champ reel ou groupe")
_fin = re.search(r"(?m)^#{2,3} ", _txt[_i + 5:])
_sec = _txt[_i:_i + 5 + _fin.start()] if _fin else _txt[_i:]
_paires = []
for _m in re.finditer(r"```ini\n(.*?)```", _sec, re.S):
    _a = re.search(r"Colonnes de la table `(\w+)` : ((?:`\w+`(?:, )?)+)",
                   re.sub(r"\s+", " ", _sec[_m.end():]))
    if _a:
        _paires.append((_m.group(1), _a.group(1), re.findall(r"`(\w+)`", _a.group(2))))
cas("pages : la section « Champ reel ou groupe » porte au moins deux exemples, dont celui de l'essai",
    len(_paires) >= 2 and any(len(a) >= 5 for _, _, a in _paires), "%r" % [(t, a) for _, t, a in _paires])
for _bloc, _table, _annoncees in _paires:
    _f_ini = ecrire_dico(_DOSSIER_DRAPEAU, "page_%s.dhsd" % _table.lower(), _bloc.rstrip("\n").split("\n"))
    _mod = V.lire_dictionnaires([_f_ini])
    _complet = ["%s_ID|int|4|10|0|0" % _table.upper()] + ["%s|char|10|0|0|0" % c for c in _annoncees]

    def _verif(cols):
        c = dict(CATALOGUE_ART, **{"sys.tables t\nWHERE": _table}, colonnes=cols, index=[], lignes={})
        return V.verifier(faire_runner(c), _table, [], [], None, dictionnaires=_mod)

    _r = _verif(_complet)
    cas("pages, %s : les colonnes annoncees, toutes presentes -> aucune non declaree, aucun niveau sans colonne"
        % _table, "colonnes_non_declarees" not in anomalies(_r) and not info(_r, "info_champs_sans_colonne"),
        "%r %r" % (anomalies(_r), _r["informations"]))
    _rates = []
    for _c in _annoncees:
        _r = _verif([l for l in _complet if l.split("|")[0] != _c])
        if [x.upper() for x in sans_colonne(_r)] != [_c]:
            _rates.append((_c, sans_colonne(_r)))
    cas("pages, %s : chaque colonne annoncee retiree, le lecteur dit ce niveau, et lui seul, sans colonne"
        % _table, not _rates, "%r" % _rates)
_essai = [p for p in _paires if len(p[2]) >= 5]
if _essai:
    _bloc, _table, _annoncees = _essai[0]
    _mod = V.lire_dictionnaires([os.path.join(_DOSSIER_DRAPEAU, "page_%s.dhsd" % _table.lower())])
    _c = dict(CATALOGUE_ART, **{"sys.tables t\nWHERE": _table}, index=[], lignes={},
              colonnes=["%s_ID|int|4|10|0|0" % _table.upper()] + ["%s|char|10|0|0|0" % c for c in _annoncees])
    _r = V.verifier(faire_runner(_c), _table, [], [], None, dictionnaires=_mod)
    _d = info(_r, "info_projection_double")
    cas("pages, %s : l'exemple de l'essai rend la projection double de son groupe a `n`" % _table,
        len(_d) == 1 and [x.upper() for x in [_d[0]["groupe"]] + _d[0]["sous_champs"]] == _annoncees[:3],
        "%r" % _d)


# ----------------------------------------------------------------------------------
print("\n=== Sans --table : toutes les tables, une lecture du catalogue ===")


def lancer_main(args, catalogue_global=(), runner_table=None):
    """main() dans le processus, `_run` remplace par un faux catalogue (aucune base) :
    rend (code de sortie, JSON rendu ou None, stderr, requetes emises)."""
    vues = []

    def faux_run(server, database, requete, timeout=60):
        vues.append(requete)
        V._refuser_si_ecriture(requete)
        if "sys.schemas" in requete:
            return [l.split("|") for l in catalogue_global]
        return runner_table(requete) if runner_table else []
    sauve = (V._run, sys.argv, sys.stdout, sys.stderr)
    sortie, erreur = io.StringIO(), io.StringIO()
    V._run, sys.argv, sys.stdout, sys.stderr = (faux_run, ["verify_synchro.py"] + list(args),
                                                sortie, erreur)
    try:
        V.main()
        code = 0
    except SystemExit as e:
        code = e.code
    except Exception as e:                  # un plantage n'est ni un 0, ni un 1, ni un 2
        code = "exception %s" % type(e).__name__
    finally:
        V._run, sys.argv, sys.stdout, sys.stderr = sauve
    try:
        rendu = json.loads(sortie.getvalue())
    except ValueError:
        rendu = None
    return code, rendu, erreur.getvalue(), vues


def lignes_globales(table, colonnes):
    return ["%s|%s" % (table, l) for l in colonnes]


# Trois tables : ZZUN porte une colonne que rien ne declare (D) ; ZZDEUX n'a pas la colonne
# d'un champ (C seul) ; ZZTROIS est conforme. Plus une table de la base hors dictionnaires, et
# une table des dictionnaires absente de la base.
ZZ_GLOBAL = (["[Dictionnaire]", "Nom=zzgfdd.dhsd,zzgfdd.dhsd,1"]
             + champ("Dos", "8", "n") + champ("Ref", "25", "n")
             + ["[TABLE]", "Nom=ZZUN,Un,1", "[CHAMPS]", "Nom=Dos,1,2,N,0,0,N,3",
                "Nom=Ref,9,2,N,0,0,N,3", "[/CHAMPS]",
                "[TABLE]", "Nom=ZZDEUX,Deux,1", "[CHAMPS]", "Nom=Dos,1,2,N,0,0,N,3",
                "Nom=Ref,9,2,N,0,0,N,3", "[/CHAMPS]",
                "[TABLE]", "Nom=ZZTROIS,Trois,1", "[CHAMPS]", "Nom=Dos,1,2,N,0,0,N,3",
                "[/CHAMPS]", "[TABLE]", "Nom=ZZQUATRE,Absente de la base,1", "[CHAMPS]",
                "Nom=Dos,1,2,N,0,0,N,3", "[/CHAMPS]"])
_G_STD = ecrire_dico(_DOSSIER_DRAPEAU, "zzgfdd.dhsd", ZZ_GLOBAL)
_G_ARGS = ["--server", "SERVEUR_FICTIF", "--database", "BASE_FICTIVE", "-E", "--dictionnaire", _G_STD]
_CAT_G = (lignes_globales("ZZUN", ["ZZUN_ID|int|4|10|0|0", "ZZUN_ROWVERSION|timestamp|8|0|0|0",
                                   "DOS|char|8|0|0|0", "REF|char|25|0|0|0",
                                   "NONDECLAREE|char|5|0|0|1"])
          + lignes_globales("ZZDEUX", ["ZZDEUX_ID|int|4|10|0|0", "DOS|char|8|0|0|0"])
          + lignes_globales("ZZTROIS", ["ZZTROIS_ID|int|4|10|0|0", "DOS|char|8|0|0|0"])
          + lignes_globales("HORSDICO", ["HORSDICO_ID|int|4|10|0|0", "X|char|1|0|0|0"]))
_code, _g, _err, _vues = lancer_main(_G_ARGS + ["--full"], _CAT_G)
_tables = [t["table"] for t in (_g or {}).get("tables", [])]
# Mutation : rendre toutes les tables confrontees dans `tables` -> tombe.
cas("global : --dictionnaire sans --table n'est PAS une erreur d'usage (exit 1 ou 0, jamais 2)",
    _code in (0, 1) and _g is not None, "code=%r stderr=%r" % (_code, _err[:200]))
cas("global : `tables` ne liste que les tables a constat (C seul, D), pas la table conforme",
    _tables == ["ZZDEUX", "ZZUN"], "%r" % _tables)
_un = [t for t in (_g or {}).get("tables", []) if t["table"] == "ZZUN"]
cas("global : la table a D porte colonnes_non_declarees pour NONDECLAREE seule (ni _ID ni _ROWVERSION)",
    _un and [a["anomalie"] for a in _un[0]["anomalies"]] == ["colonnes_non_declarees"]
    and _un[0]["anomalies"][0]["colonnes"] == ["NONDECLAREE"], "%r" % _un)
cas("global : serveur et base EN TETE de la sortie, puis les dictionnaires",
    _g is not None and list(_g)[:3] == ["serveur", "base", "dictionnaires"]
    and _g["base"] == "BASE_FICTIVE", "%r" % (list(_g)[:4] if _g else None))
_res = (_g or {}).get("resume", {})
cas("global : le resume chiffre (base, confrontees, avec constat, hors dictionnaires, absentes de la base)",
    _res.get("tables_de_la_base") == 4 and _res.get("tables_confrontees") == 3
    and _res.get("tables_avec_constat") == 2 and _res.get("tables_hors_dictionnaires") == 1
    and _res.get("tables_absentes_de_la_base") == 1, "%r" % _res)
cas("global : avec --full, les deux listes sont rendues",
    _g and _g.get("tables_hors_dictionnaires") == ["HORSDICO"]
    and _g.get("tables_absentes_de_la_base") == ["ZZQUATRE"], "%r" % {k: (_g or {}).get(k) for k in
                                                                   ("tables_hors_dictionnaires", "tables_absentes_de_la_base")})
_deux = [t for t in (_g or {}).get("tables", []) if t["table"] == "ZZDEUX"]
cas("global : la table a C seul porte l'information, sans anomalie",
    _deux and _deux[0]["anomalies"] == [] and [i["anomalie"] for i in _deux[0]["informations"]]
    == ["info_champs_sans_colonne"] and _deux[0]["informations"][0]["champs"] == ["Ref"], "%r" % _deux)
cas("global : exit 1 -- a cause de la colonne non declaree (D)",
    _code == 1 and _g and _g["succes"] is False, "code=%r" % _code)
_cat_sans_d = [l for l in _CAT_G if "NONDECLAREE" not in l]
_code2, _g2, _err2, _ = lancer_main(_G_ARGS, _cat_sans_d)
cas("global : sans la colonne D, exit 0 -- le C seul n'est jamais bloquant -- et `tables` ne liste que ZZDEUX",
    _code2 == 0 and _g2 and [t["table"] for t in _g2["tables"]] == ["ZZDEUX"] and _g2["succes"] is True,
    "code=%r tables=%r" % (_code2, [t["table"] for t in (_g2 or {}).get("tables", [])]))
cas("global : sans --full, les listes ne sont pas deversees (seulement leurs comptes)",
    _g2 and "tables_hors_dictionnaires" not in _g2 and _g2["resume"]["tables_hors_dictionnaires"] == 1, "")
_q = [q for q in _vues if "sys.schemas" in q]
cas("global : UNE seule requete, sur tout le catalogue, et elle passe la barriere de lecture seule",
    len(_vues) == 1 and len(_q) == 1 and not refuse(_q[0]) and "s.name = 'dbo'" in _q[0], "%r" % _vues)
# L'homonyme reste bloquant en passe globale (memes regles qu'en mode table) : une base qui porte
# une table de meme nom qu'une table du dictionnaire, sans aucune colonne commune, sort en 1 ; la
# table est listee, non concluante, et comptee dans le resume.
_cat_homo = (lignes_globales("ZZTROIS", ["ZZTROIS_ID|int|4|10|0|0", "DOS|char|8|0|0|0"])
             + lignes_globales("ZZDEUX", ["ZZDEUX_ID|int|4|10|0|0", "AUTRE1|char|1|0|0|0",
                                          "AUTRE2|char|1|0|0|0"]))
_codeh, _gh, _errh, _ = lancer_main(_G_ARGS, _cat_homo)
_th = (_gh or {}).get("tables", [])
# Mutation : ne compter que les anomalies des tables concluantes dans le verdict -> tombe.
cas("global : un homonyme seul -> exit 1, la table listee non concluante (aucune_colonne_declaree), comptee",
    _codeh == 1 and [t["table"] for t in _th] == ["ZZDEUX"] and _th[0]["concluant"] is False
    and [a["anomalie"] for a in _th[0]["anomalies"]] == ["aucune_colonne_declaree"]
    and _gh["resume"]["tables_non_concluantes"] == 1, "code=%r %r" % (_codeh, _th))
_code3, _g3, _err3, _ = lancer_main(_G_ARGS, lignes_globales("HORSDICO", ["X|char|1|0|0|0"]))
cas("global : aucune table de la base declaree par les dictionnaires -> aucune_table_confrontee, exit 1",
    _code3 == 1 and _g3 and [a["anomalie"] for a in _g3["anomalies"]] == ["aucune_table_confrontee"], "%r" % _g3)
_code4, _g4, _err4, _vues4 = lancer_main(["--server", "S", "--database", "B", "-E"])
cas("usage : ni --table ni --dictionnaire -> exit 2, avant toute requete",
    _code4 == 2 and not _vues4 and "--table" in _err4, "code=%r err=%r" % (_code4, _err4[:200]))
_code5, _g5, _err5, _vues5 = lancer_main(_G_ARGS + ["--expect", "DOS"])
cas("usage : --expect sans --table -> exit 2 (il porte sur UNE table)",
    _code5 == 2 and not _vues5 and "--table" in _err5, "code=%r err=%r" % (_code5, _err5[:200]))


# ----------------------------------------------------------------------------------
print("\n=== --copie-deployee : la copie que la synchro depose dans le repertoire de la base ===")

# Essai de synchro : apres chaque synchro qui MODIFIAIT un dictionnaire, sa copie du repertoire de
# la base a ete recopiee a l'identique. La copie est donc le dernier etat que la synchro a recopie
# pour ce dictionnaire ; une source qui en differe n'est pas celle de la derniere synchro qui l'a
# modifie. Rien n'est mesure d'une synchro qui ne le modifie pas.
_SRC = os.path.join(_DOSSIER_DRAPEAU, "source")
_DEP = os.path.join(_DOSSIER_DRAPEAU, "deploye")
os.makedirs(_SRC)
os.makedirs(_DEP)
_s_ident = ecrire_dico(_SRC, "zzident.dhsd", ZZ_SUR)
ecrire_dico(_DEP, "ZZIDENT.DHSD", ZZ_SUR)                         # casse differente, meme octets
_s_absent = ecrire_dico(_SRC, "zzabsent.dhsd", ZZ_SUR)
_s_ajout = ecrire_dico(_SRC, "zzajout.dhsd", ZZ_SUR + champ("ZzNeuf", "4", "n"))
ecrire_dico(_DEP, "zzajout.dhsd", ZZ_SUR)
_s_forme = ecrire_dico(_SRC, "zzforme.dhsd", ZZ_STD + ["[PROPLOC]", "Nom=Ref", "[/PROPLOC]"])
ecrire_dico(_DEP, "zzforme.dhsd", ZZ_STD)                          # un [PROPLOC] sans Flags= : forme seule
_s_local = ecrire_dico(_SRC, "zzlocal.dhsd", [l.replace("Flags=i,i,i,o,i,i,i,i,i", "Flags=i,i,i,n,i,i,i,i,i")
                                              for l in ZZ_STD])
ecrire_dico(_DEP, "zzlocal.dhsd", ZZ_STD)
_code, _cp, _err, _ = lancer_main(["--server", "S", "--database", "B", "-E", "--copie-deployee", _DEP]
                                  + sum([["--dictionnaire", p] for p in (_s_ident, _s_absent, _s_ajout,
                                                                         _s_forme, _s_local)], []),
                                  lignes_globales("ZZTAB", ZZ_COMPLETE))
_infos = {i["objet"]: i for i in (_cp or {}).get("informations", [])}
cas("copie deployee : l'option est acceptee, et la verification se fait (exit 0, rien de bloquant)",
    _code == 0 and _cp is not None, "code=%r err=%r" % (_code, _err[:200]))
cas("copie deployee : identique (casse du nom ignoree) -> rien",
    "zzident.dhsd" not in _infos, "%r" % sorted(_infos))
cas("copie deployee : absente -> info_copie_deployee_absente",
    _infos.get("zzabsent.dhsd", {}).get("anomalie") == "info_copie_deployee_absente", "%r" % sorted(_infos))
_ab = _infos.get("zzabsent.dhsd", {}).get("message", "")
# Mutation : remettre « le repertoire attendu est celui de la base... » -> tombe. L'absence d'un
# dictionnaire du standard est un cas reel (5 sur 27 dans le repertoire d'une base mesuree) : le
# message ne doit pas orienter vers un autre repertoire.
cas("copie deployee : l'absence dit seulement que le fichier manque dans le repertoire donne",
    _ab.startswith("Aucun fichier zzabsent.dhsd dans le repertoire donne") and "attendu" not in _ab
    and "fhsql" not in _ab, _ab)
_aj = _infos.get("zzajout.dhsd", {})
cas("copie deployee : differente, avec un champ ajoute dans la source -> le champ est nomme",
    _aj.get("anomalie") == "info_copie_deployee_differente" and _aj.get("champs_ajoutes") == ["ZzNeuf"]
    and _aj.get("champs_retires") == [] and "ZzNeuf" in _aj.get("message", ""), "%r" % _aj)
_fo = _infos.get("zzforme.dhsd", {})
cas("copie deployee : differente sans ecart de champ ni de drapeau -> elle le dit",
    _fo.get("anomalie") == "info_copie_deployee_differente" and not _fo.get("drapeaux_differents")
    and "sans ecart de champ ni de drapeau" in _fo.get("message", ""), "%r" % _fo)
_lo = _infos.get("zzlocal.dhsd", {})
# Mutation : ne comparer que les drapeaux du [CHAMP] -> tombe (un [PROPLOC] qui change change une colonne).
cas("copie deployee : un drapeau de [PROPLOC] qui differe est rendu, avec sa table",
    _lo.get("drapeaux_differents") == [{"table": "ZZTAB", "champ": "LocO", "source": "n", "copie": "o"}],
    "%r" % _lo.get("drapeaux_differents"))
# Mutation : remettre « n'a donc pas ete synchronisee dans cet etat » -> tombe (au-dela de l'essai).
_msg_cp = _aj.get("message", "")
_PAGES_CP = [io.open(os.path.join(SKILL, *p), encoding="utf-8").read()
             for p in (("SKILL.md",), ("reference", "verify-in-base.md"), ("evals.json",))]
cas("copie deployee : le message dit ce que l'essai a mesure (dernier etat recopie, synchro qui MODIFIAIT), "
    "rien sur ce que l'ERP lit ni sur une synchro qui ne modifie pas le dictionnaire",
    "dernier etat que la synchro a recopie pour ce dictionnaire" in _msg_cp
    and "apres chaque synchro qui le modifiait" in _msg_cp
    and "n'est donc pas celle de la derniere synchro qui a modifie ce dictionnaire" in _msg_cp
    and "synchronisee dans cet etat" not in _msg_cp and "ERP" not in _msg_cp
    and not [t for t in _PAGES_CP if "synchronisee dans cet etat" in re.sub(r"\s+", " ", t)], _msg_cp)
_code6, _, _err6, _vues6 = lancer_main(["--server", "S", "--database", "B", "-E", "--table", "ZZTAB",
                                        "--copie-deployee", _DEP])
cas("copie deployee : sans --dictionnaire -> exit 2, avant toute requete",
    _code6 == 2 and not _vues6 and "--copie-deployee" in _err6, "code=%r err=%r" % (_code6, _err6[:200]))
shutil.rmtree(_DOSSIER_DRAPEAU, ignore_errors=True)


# ----------------------------------------------------------------------------------
echecs = [n for n, ok, _ in RESULTATS if not ok]
print("\n%d/%d cas OK" % (len(RESULTATS) - len(echecs), len(RESULTATS)))
if echecs:
    print("ECHECS : " + ", ".join(echecs))
sys.exit(1 if echecs else 0)
