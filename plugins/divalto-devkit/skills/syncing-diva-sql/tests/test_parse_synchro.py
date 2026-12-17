#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Suite de `parse_synchro.py` : verdict, delta qualifie, drapeaux, base cible.

Un cas doit TOMBER quand la regle qu'il garde est retiree : un cas qui survit a la
mutation ne mesure rien. Les declencheurs du verdict sont donc eprouves chacun SEUL
dans son fichier (cas « isole ») -- sur un fichier qui porte deja un autre fait
destructif, le cas reste vert quelle que soit la regle.

Lancer : py syncing-diva-sql/tests/test_parse_synchro.py
"""

import atexit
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
SCRIPT = os.path.join(SKILL, "scripts", "parse_synchro.py")
FIXTURES = os.path.join(HERE, "fixtures")

sys.path.insert(0, os.path.join(SKILL, "scripts"))
import parse_synchro  # noqa: E402

RESULTATS = []
_TMP = tempfile.TemporaryDirectory()
atexit.register(_TMP.cleanup)


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition), detail))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom,
                           ("  -- " + detail) if detail and not condition else ""))


def lancer(*args):
    """Lance le script en sous-processus et rend (code, json ou None, stderr)."""
    proc = subprocess.run([sys.executable, SCRIPT] + list(args),
                          capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    try:
        donnees = json.loads(proc.stdout)
    except (ValueError, TypeError):
        donnees = None
    return proc.returncode, donnees, proc.stderr


def fixture(nom):
    return os.path.join(FIXTURES, nom)


def journal(nom):
    """Le journal d'audit d'une capture, sous le NOM que xwin7 lui donne.

    Les journaux sont conserves en `<nom>.journal.txt` : `*.log` est ignore par git et
    exclu de l'export, une fixture `.log` ne quitterait jamais le poste qui l'a ecrite.
    On les recopie a l'execution sous `DhOdbcConfigSql.log` -- nom et extension reels --
    pour que le parseur les lise exactement comme il lira ceux du partenaire.
    """
    dossier = os.path.join(_TMP.name, nom)
    os.makedirs(dossier, exist_ok=True)
    cible = os.path.join(dossier, "DhOdbcConfigSql.log")
    shutil.copyfile(os.path.join(FIXTURES, nom + ".journal.txt"), cible)
    return cible


def ecrire(nom, lignes, encodage="iso-8859-1"):
    """Un fichier de travail (CRLF) dans le repertoire temporaire de la suite."""
    chemin = os.path.join(_TMP.name, nom)
    with io.open(chemin, "w", encoding=encodage, newline="") as f:
        f.write("\r\n".join(lignes + [""]))
    return chemin


# ----------------------------------------------------------------------------------
print("=== Mode verdict ===")

code, d, _ = lancer("--path", fixture("synchro-ok.txt"))
cas("verdict : [TOTAL_ERRORS]0 -> success true, exit 0",
    code == 0 and d and d["success"] is True and d["total_errors"] == 0,
    "code=%s" % code)

# Ce cas garde l'avertissement #1039 : le verdict de deroulement ne dit rien de la
# BASE. Mutation : retirer la cle "note" de parse_report -> ce cas tombe.
cas("verdict : la sortie AVERTIT que [TOTAL_ERRORS]0 ne dit rien de la base",
    d and "note" in d
    and "DEROULEE" in d["note"]
    and "base voulue" in d["note"],
    "note=%r" % (d or {}).get("note"))

code, d, _ = lancer("--path", fixture("synchro-lancement-0x1626.txt"))
cas("verdict : echec de lancement 0x1626 -> success false, exit 1",
    code == 1 and d and d["success"] is False and d["total_errors"] == 1,
    "code=%s" % code)
cas("verdict : la ligne [ERROR] du lancement est remontee en erreur",
    d and any("0x1626" in e["message"] for e in d["errors"]),
    "errors=%r" % (d or {}).get("errors"))

code, d, err = lancer("--path", os.path.join(FIXTURES, "fichier-qui-nexiste-pas.txt"))
cas("verdict : fichier introuvable -> exit 2", code == 2, "code=%s" % code)

# Deux marqueurs : le DERNIER fait foi, dans les deux sens (sinon un premier marqueur a 0
# masquerait des erreurs, ou un premier marqueur a 3 condamnerait une synchro reussie).
_c1, _d1, _ = lancer("--path", ecrire("deux_marqueurs_0_puis_3.txt", [
    "[TOTAL_ERRORS]0", "etape", "[TOTAL_ERRORS]3", "[ERROR]Erreur x"]))
cas("verdict : deux marqueurs (0 puis 3) -> le DERNIER fait foi : 3 erreurs, exit 1",
    _c1 == 1 and _d1 and _d1["total_errors"] == 3 and _d1["success"] is False, "code=%s d=%r" % (_c1, _d1))
_c2, _d2, _ = lancer("--path", ecrire("deux_marqueurs_3_puis_0.txt", [
    "[TOTAL_ERRORS]3", "[ERROR]Erreur x", "[TOTAL_ERRORS]0"]))
cas("verdict : deux marqueurs (3 puis 0) -> le DERNIER fait foi : 0 erreur, exit 0",
    _c2 == 0 and _d2 and _d2["total_errors"] == 0 and _d2["success"] is True, "code=%s d=%r" % (_c2, _d2))
# La ligne [TOTAL_ERRORS] contient « ERROR » : sans son exclusion elle serait rendue comme une
# erreur de plus, et `errors` ne serait plus le detail de `total_errors`.
_c3, _d3, _ = lancer("--path", ecrire("un_marqueur_une_erreur.txt", [
    "[TOTAL_ERRORS]1", "[ERROR]Erreur de lancement lors du ProgramCall. Code=0x1626"]))
cas("verdict : la ligne [TOTAL_ERRORS] n'est pas rendue comme une erreur (errors = le detail)",
    _d3 and len(_d3["errors"]) == _d3["total_errors"] == 1
    and "TOTAL_ERRORS" not in _d3["errors"][0]["message"] and "0x1626" in _d3["errors"][0]["message"],
    "errors=%r" % (_d3 or {}).get("errors"))


# ----------------------------------------------------------------------------------
print("\n=== --changes : le delta destructif est BLOQUANT ===")

code, d, _ = lancer("--path", fixture("audit-delta-destructif.sql"), "--changes")

# Mutation : rendre `qualifier_destructif` toujours bloquant=False, ou remettre
# `sys.exit(0)` en dur -> ce cas tombe. C'etait le comportement d'avant : le mode
# sortait TOUJOURS 0.
cas("--changes : un delta destructif sort en 1 (avant : toujours 0)",
    code == 1, "code=%s" % code)
cas("--changes : severite = bloquant",
    d and d["severite"] == "bloquant", "severite=%r" % (d or {}).get("severite"))
cas("--changes : le DROP COLUMN est nomme, avec ses colonnes",
    d and any(x["table"] == "ART"
              and set(x["colonnes"]) == {"MIMARQUE", "MIMISESERVICEDT", "MIMODELE"}
              for x in d["destructif"]["drop_columns"]),
    "drop_columns=%r" % (d or {}).get("destructif", {}).get("drop_columns"))
cas("--changes : le DROP INDEX est nomme",
    d and any(x["table"] == "ART" and "MI_ARTMODELE" in x["index"]
              for x in d["destructif"]["drop_index"]),
    "drop_index=%r" % (d or {}).get("destructif", {}).get("drop_index"))

# Mutation : remettre le filtre `if not tn.lower().endswith("_oldcolumns")` ->
# la sauvegarde redevient du bruit et ce cas tombe.
cas("--changes : la table _oldcolumns N'EST PLUS filtree comme du bruit",
    d and any(s["sauvegarde"] == "ART_oldcolumns"
              for s in d["destructif"]["sauvegardes_oldcolumns"]),
    "sauvegardes=%r" % (d or {}).get("destructif", {}).get("sauvegardes_oldcolumns"))
cas("--changes : la _oldcolumns porte la LISTE des colonnes perdues",
    d and any(set(s["colonnes"]) == {"MIMARQUE", "MIMISESERVICEDT", "MIMODELE"}
              for s in d["destructif"]["sauvegardes_oldcolumns"]),
    "sauvegardes=%r" % (d or {}).get("destructif", {}).get("sauvegardes_oldcolumns"))
cas("--changes : la _oldcolumns est rattachee a sa table d'origine (ART), "
    "pas listee comme une table a part",
    d and [t for t in d["changes"]["tables"] if t["table"] == "ART"
           and t["oldcolumns"] and t["oldcolumns"]["table"] == "ART_oldcolumns"]
    and not [t for t in d["changes"]["tables"]
             if t["table"].lower().endswith("_oldcolumns")],
    "tables=%r" % [t["table"] for t in (d or {}).get("changes", {}).get("tables", [])])
cas("--changes : la colonne technique ART_ID n'est pas comptee comme perdue",
    d and all("ART_ID" not in s["colonnes"]
              for s in d["destructif"]["sauvegardes_oldcolumns"]))
cas("--changes : l'ADD COLUMN reste extrait a cote du destructif",
    d and any(t["table"] == "ART" and "TESTRAJOUT" in t["add_columns"]
              for t in d["changes"]["tables"]))


# ----------------------------------------------------------------------------------
print("\n=== --changes : un delta purement additif reste sain ===")

code, d, _ = lancer("--path", fixture("audit-delta-sain.sql"), "--changes")
cas("--changes : delta additif -> severite ok, exit 0",
    code == 0 and d and d["severite"] == "ok",
    "code=%s severite=%r" % (code, (d or {}).get("severite")))
cas("--changes : delta additif -> rien de destructif",
    d and d["destructif"]["bloquant"] is False)
# Ce cas garde l'absence de FAUX POSITIF sur la coherence : les drapeaux
# ifAlterTable/ifCreateIndex sont tenus par le DDL du fichier.
cas("--changes : delta additif -> drapeaux tenus, aucun avertissement",
    d and d["coherence"]["ok"] is True
    and d["coherence"]["avertissements"] == [],
    "avertissements=%r" % (d or {}).get("coherence", {}).get("avertissements"))
cas("--changes : la procedure ERASE_* est listee a part, hors tables",
    d and "ERASE_CLI" in d["changes"]["procedures"]["created"])


# ----------------------------------------------------------------------------------
print("\n=== --changes : un script de drapeaux PORTE le delta (forme reelle xwin7) ===")

code, d, _ = lancer("--path", fixture("audit-reel-creation-table.sql"), "--changes")

# Mesure du 2026-09-28 : le script d'audit reel ne contient AUCUNE instruction SQL,
# seulement des drapeaux -- et le detail y est complet. Ce fichier a la forme de
# l'artefact reel qui a cree une table et ses index. Avant la correction, le parseur y
# rendait `tables_modified: 0` + `incoherent` : il ne savait pas lire le format reel,
# et ces cas exigeaient precisement cet aveuglement.
t0 = (d or {}).get("changes", {}).get("tables") or [{}]
cas("--changes : la creation de table est lue dans les drapeaux",
    d and d["changes"]["tables_modified"] == 1
    and t0[0].get("table") == "TYPEFORET" and t0[0].get("created") is True,
    "tables=%r" % (d or {}).get("changes", {}).get("tables"))
cas("--changes : et la creation d'index aussi (<ifIndexName>*)",
    t0[0].get("create_index") == ["*"])
cas("--changes : un script de drapeaux COMPLET n'est pas incoherent -> ok, exit 0",
    code == 0 and d and d["severite"] == "ok",
    "code=%s severite=%r" % (code, (d or {}).get("severite")))
cas("--changes : les drapeaux actifs sont remontes",
    d and "ifCreateTable" in d["coherence"]["drapeaux_actifs"]
    and "ifCreateIndex" in d["coherence"]["drapeaux_actifs"])

# Le garde-fou qui garde la coherence utile : un drapeau NU -- ni table ni colonne --
# n'apporte AUCUNE preuve. Sans ce cas, « le bloc de drapeaux est sa propre preuve »
# deviendrait circulaire, et tout fichier de drapeaux passerait.
with tempfile.TemporaryDirectory() as tmp:
    nu = os.path.join(tmp, "drapeau_nu.sql")
    io.open(nu, "w", encoding="iso-8859-1", newline="").write(
        "/* <ifBeginTransaction>1 */\r\n\r\n/* <ifAlterTable>1 */\r\n\r\n"
        "/* <ifCommitTransaction>1 */\r\n")
    code_nu, d_nu, _ = lancer("--path", nu, "--changes")
cas("--changes : un drapeau NU (sans table ni colonne) reste incoherent, exit 1",
    code_nu == 1 and d_nu and d_nu["severite"] == "incoherent",
    "code=%s severite=%r" % (code_nu, (d_nu or {}).get("severite")))
cas("--changes : et l'avertissement nomme ce drapeau",
    d_nu and any(a["drapeau"] == "ifAlterTable"
                 for a in d_nu["coherence"]["avertissements"]))


# ----------------------------------------------------------------------------------
print("\n=== --changes : le retrait REEL d'une colonne, et l'ajout RECONSTRUIT depuis lui ===")

# Capture du 2026-09-28 sur un poste Divalto (le retrait) : xwin7 n'ecrit AUCUN SQL dans
# ce fichier. L'ajout est RECONSTRUIT depuis cette capture -- seul le drapeau d'action
# differe. Le point d'arret de #1034 etait ecrit et teste sur du SQL -- il ne voyait donc
# pas la suppression reelle, et le partenaire en citait pourtant le drapeau mot pour mot.
code_a, d_a, _ = lancer("--path", fixture("audit-reconstruit-ajout-colonne.sql"), "--changes")
ta = ((d_a or {}).get("changes", {}).get("tables") or [{}])[0]
cas("reconstruit : l'ajout nomme la table et la colonne",
    ta.get("table") == "TYPEFORET" and ta.get("add_columns") == ["TESTSYNCHRO"],
    "tables=%r" % (d_a or {}).get("changes", {}).get("tables"))
cas("reconstruit : un ajout n'est ni bloquant ni incoherent -> ok, exit 0",
    code_a == 0 and d_a and d_a["severite"] == "ok"
    and not d_a["destructif"]["bloquant"],
    "code=%s severite=%r" % (code_a, (d_a or {}).get("severite")))

code_r, d_r, _ = lancer("--path", fixture("audit-reel-retrait-colonne.sql"), "--changes")
cas("reel : le RETRAIT est bloquant -- le point d'arret de #1034, sur l'artefact reel",
    code_r == 1 and d_r and d_r["severite"] == "bloquant"
    and d_r["destructif"]["bloquant"] is True,
    "code=%s severite=%r" % (code_r, (d_r or {}).get("severite")))
cas("reel : et il nomme la table ET la colonne perdue",
    d_r and d_r["destructif"]["drop_columns"]
    == [{"table": "TYPEFORET", "colonnes": ["TESTSYNCHRO"]}],
    "drop_columns=%r" % (d_r or {}).get("destructif", {}).get("drop_columns"))
# Mesure : le script reel ne dit RIEN de la table `_oldcolumns` que la synchro cree
# pourtant en base. La sauvegarde ne se voit qu'en base (verify_synchro). Ce cas
# refuse qu'on la pretende lue ici.
cas("reel : la sauvegarde _oldcolumns n'est PAS dans le script -- elle ne se voit qu'en base",
    d_r and d_r["destructif"]["sauvegardes_oldcolumns"] == [])


print("\n=== --changes : quatre scripts REELS -- deux colonnes, une longueur, un index ===")

# Captures du 2026-09-29 sur un poste Divalto, table standard SOC, champs poses dans son
# conteneur USoc. Chaque essai a ete confronte a la base : colonnes, index, et donnees de
# SOC (checksum) avant et apres.


def tables_de(d):
    return {t["table"]: t for t in (d or {}).get("changes", {}).get("tables", [])}


# -- 1. Deux colonnes ajoutees : UN seul <champ>, les colonnes separees par `;`.
code, d, _ = lancer("--path", fixture("audit-reel-ajout-deux-colonnes.sql"), "--changes")
soc = tables_de(d).get("SOC", {})
cas("reel : un seul <champ> porte les DEUX colonnes ajoutees, separees par ;",
    soc.get("add_columns") == ["TESTSYNCHROA", "TESTSYNCHROB"],
    "add_columns=%r" % soc.get("add_columns"))
cas("reel : l'ajout de deux colonnes reste sain -> ok, exit 0",
    code == 0 and d and d["severite"] == "ok",
    "code=%s severite=%r" % (code, (d or {}).get("severite")))

# -- 1 bis. Le RETRAIT de deux colonnes, meme forme : c'est le cas destructif, il doit
# nommer les deux. Capture de la synchro de retour a l'origine.
code, d, _ = lancer("--path", fixture("audit-reel-retrait-deux-colonnes.sql"), "--changes")
cas("reel : un retrait de DEUX colonnes nomme les deux, et il est bloquant",
    code == 1 and d and d["destructif"]["drop_columns"]
    == [{"table": "SOC", "colonnes": ["TESTSYNCHROA", "TESTSYNCHROB"]}],
    "code=%s drop_columns=%r" % (code, (d or {}).get("destructif", {}).get("drop_columns")))

# -- 2. Reduction de longueur (char(10) -> char(5)). Mesure en base : la table a ete
# RECONSTRUITE (date de creation = heure de la synchro, index et cle recrees), et aucun
# bloc du script ne nomme la colonne.
code, d, _ = lancer("--path", fixture("audit-reel-reduction-longueur.sql"), "--changes")
soc = tables_de(d).get("SOC", {})
cas("reel : une reduction de longueur se lit -- colonne modifiee, table reconstruite",
    soc.get("alter_column") is True and soc.get("rebuilt") is True,
    "SOC=%r" % soc)
cas("reel : ses index sont recrees sans nom (<ifInsertIndexTable>) -> lus `*`",
    soc.get("create_index") == ["*"], "create_index=%r" % soc.get("create_index"))
cas("reel : une colonne modifiee est BLOQUANTE -- le script ne dit ni laquelle ni dans "
    "quel sens",
    code == 1 and d and d["severite"] == "bloquant"
    and d["destructif"].get("colonnes_modifiees")
    == [{"table": "SOC", "table_reconstruite": True}],
    "code=%s severite=%r destructif=%r" % (code, (d or {}).get("severite"),
                                           (d or {}).get("destructif")))
cas("reel : et le fichier n'est PAS incoherent -- tous ses drapeaux sont lus",
    d and d["coherence"]["ok"] is True,
    "avertissements=%r" % (d or {}).get("coherence", {}).get("avertissements"))

# -- 3. Index NOMME ajoute : le nom est en clair, et `<ifCreateFile>1` l'accompagne alors
# que la table n'a pas ete recreee (sa cle a garde son nom en base).
code, d, _ = lancer("--path", fixture("audit-reel-ajout-index.sql"), "--changes")
soc = tables_de(d).get("SOC", {})
cas("reel : l'index NOMME ajoute est lu",
    soc.get("create_index") == ["IA_TESTSYNCHRO"],
    "create_index=%r" % soc.get("create_index"))
cas("reel : un ajout d'index est sain -- ifCreateFile n'y veut pas dire CREATE TABLE",
    code == 0 and d and d["severite"] == "ok" and d["coherence"]["ok"] is True,
    "code=%s severite=%r avertissements=%r" % (
        code, (d or {}).get("severite"),
        (d or {}).get("coherence", {}).get("avertissements")))

# -- 4. Le meme index retire : xwin7 le supprime bien en base.
code, d, _ = lancer("--path", fixture("audit-reel-retrait-index.sql"), "--changes")
cas("reel : le retrait d'un index NOMME est bloquant et le nomme",
    code == 1 and d and d["severite"] == "bloquant"
    and d["destructif"]["drop_index"] == [{"table": "SOC", "index": ["IA_TESTSYNCHRO"]}],
    "code=%s drop_index=%r" % (code, (d or {}).get("destructif", {}).get("drop_index")))
cas("reel : ifDropFile n'y veut pas dire DROP TABLE -- ni avertissement, ni table supprimee",
    d and d["coherence"]["ok"] is True and d["destructif"]["tables_supprimees"] == [],
    "avertissements=%r" % (d or {}).get("coherence", {}).get("avertissements"))

# -- Les garde-fous de ce qui n'a PAS ete mesure.
with tempfile.TemporaryDirectory() as tmp:
    # Une suppression de table n'a jamais ete capturee. Si elle ne laissait qu'un
    # `<ifDropFile>1`, ce drapeau serait sa seule trace : il ne doit pas passer en ok.
    seul = os.path.join(tmp, "dropfile_seul.sql")
    io.open(seul, "w", encoding="iso-8859-1", newline="").write(
        "/* <ifCreateFile>0<ifDropFile>1<ifDropIndex>0<ifTableName>ART */\r\n")
    code_s, d_s, _ = lancer("--path", seul, "--changes")
    # Choix prudent, pas une mesure : un bloc qui cree ET retire un index garde le
    # retrait visible, plutot que de laisser le dernier drapeau lu l'emporter.
    deux = os.path.join(tmp, "cree_et_retire.sql")
    io.open(deux, "w", encoding="iso-8859-1", newline="").write(
        "/* <ifCreateIndex>1<ifDropIndex>1<ifTableName>ART<ifIndexName>IA_X */\r\n")
    code_d, d_d, _ = lancer("--path", deux, "--changes")
cas("un <ifDropFile>1 que RIEN ne porte reste incoherent -- seule trace d'un DROP TABLE",
    code_s == 1 and d_s and d_s["severite"] == "incoherent"
    and any(a["drapeau"] == "ifDropFile" for a in d_s["coherence"]["avertissements"]),
    "code=%s severite=%r" % (code_s, (d_s or {}).get("severite")))
art = tables_de(d_d).get("ART", {})
cas("choix prudent : un bloc qui cree ET retire un index est lu des deux cotes, bloquant",
    code_d == 1 and art.get("drop_index") == ["IA_X"]
    and art.get("create_index") == ["IA_X"],
    "ART=%r" % art)


print("\n=== --changes : la synchro REELLE qui a vide une table ===")

# Capture du 2026-09-29 : reduction char(20) -> char(10) sur une colonne qui portait des
# valeurs de 20 caracteres. Mesure en base : la table a ete renommee en `SOC_old`,
# recreee, la recopie (`INSERT ... SELECT`) a echoue en 8152 -- et la transaction a ete
# VALIDEE : SOC est sortie vide, ses 3 lignes restees dans SOC_old.
code_j, d_j, _ = lancer("--path", journal("audit-reel-troncature"), "--changes")
err = (d_j or {}).get("changes", {}).get("erreurs_sql") or [{}]
cas("journal reel : l'erreur SQL de la recopie est lue -- 8152 sur SOC",
    len(err) == 1 and err[0].get("table") == "SOC" and err[0].get("code") == "8152"
    and err[0].get("sqlstate") == "22001" and "tronqu" in (err[0].get("message") or ""),
    "erreurs_sql=%r" % (d_j or {}).get("changes", {}).get("erreurs_sql"))
cas("journal reel : l'erreur a ete VALIDEE -- la transaction est dite passee",
    err[0].get("transaction_validee") is True, "erreurs_sql=%r" % err)
cas("journal reel : une erreur SQL validee est BLOQUANTE, et le fait la porte",
    code_j == 1 and d_j and d_j["severite"] == "bloquant"
    and bool(d_j["destructif"].get("erreurs_sql")),
    "code=%s destructif=%r" % (code_j, (d_j or {}).get("destructif")))

code_s, d_s, _ = lancer("--path", fixture("audit-reel-troncature.sql"), "--changes")
soc = {t["table"]: t for t in (d_s or {}).get("changes", {}).get("tables", [])}.get("SOC", {})
cas("script reel du meme run : l'erreur n'y est PAS -- seul le journal la porte",
    d_s and d_s["changes"].get("erreurs_sql") == [] and soc.get("alter_column") is True,
    "erreurs_sql=%r SOC=%r" % ((d_s or {}).get("changes", {}).get("erreurs_sql"), soc))

# L'erreur SEULE : sur le journal reel, la colonne modifiee rend deja bloquant, et ce
# cas-la ne peut pas dire si l'erreur compte. Ici elle est le seul fait destructif -- sans
# la regle, ce delta additif sortirait ok. Forme des lignes d'erreur : celle mesuree.
with tempfile.TemporaryDirectory() as tmp:
    seule = os.path.join(tmp, "erreur_seule.log")
    io.open(seule, "w", encoding="iso-8859-1", newline="").write("\r\n".join([
        "maj variables",
        "<ifCreateFile>0<ifCreateTable>0<ifCreateIndex>0<ifDropIndex>0<ifAlterTable>1"
        "<ifTableName>ART<ifAlterTableAddColumn>1<champ>TESTX,3,10,0",
        "*** SQLCreationTables _ACTION ",
        "*** ExecuteOdbc _ERREUR SQLExecDirect",
        "*** _ERREUR 22001",
        "*** _ERREUR [Microsoft][ODBC Driver 17 for SQL Server][SQL Server]Les donnees "
        "de chaine ou binaires seront tronquees.",
        "*** _ERREUR 8152",
        "*** Texte de la requete",
        "Validation transaction", ""]))
    code_e, d_e, _ = lancer("--path", seule, "--changes")
cas("une erreur SQL SEULE suffit a rendre bloquant -- meme sur un delta additif",
    code_e == 1 and d_e and d_e["severite"] == "bloquant"
    and d_e["destructif"].get("erreurs_sql")
    and not d_e["destructif"]["drop_columns"],
    "code=%s severite=%r destructif=%r" % (code_e, (d_e or {}).get("severite"),
                                           (d_e or {}).get("destructif")))

code_n, d_n, _ = lancer("--path", journal("audit-reel-creation-table"), "--changes")
cas("un journal sans erreur SQL n'en invente pas",
    d_n and d_n["changes"].get("erreurs_sql") == [],
    "erreurs_sql=%r" % (d_n or {}).get("changes", {}).get("erreurs_sql"))


print("\n=== --changes : la base cible, lisible en clair ===")

code, d, _ = lancer("--path", journal("audit-reel-creation-table"), "--changes")
# Mutation : supprimer `extract_database` de la sortie -> ce cas tombe.
cas("--changes : la base cible est lue dans DATABASE= du log d'audit",
    d and d["database"]["nom"] == "BASE_CLIENT_X13",
    "database=%r" % (d or {}).get("database"))
cas("--changes : la source de l'information est dite",
    d and d["database"]["source"] and "DATABASE=" in d["database"]["source"])

code, d, _ = lancer("--path", fixture("audit-reel-creation-table.sql"), "--changes")
cas("--changes : sur un fichier .sql, la base vaut null ET on dit ou la trouver",
    d and d["database"]["nom"] is None
    and "DhOdbcConfigSql.log" in d["database"]["note"],
    "database=%r" % (d or {}).get("database"))


# ----------------------------------------------------------------------------------
print("\n=== --changes refuse ce qui n'est ni un journal ni un script d'audit ===")

# #630 et le « zero muet » : le rapport -output, un fichier vide, ou un journal recopie en
# UTF-16 (redirection `>` de PowerShell 5.1) rendaient tous `ok`, exit 0 -- et le
# CHECKPOINT, fonde sur l'exit 1, ne se declenchait pas.
code, d, err = lancer("--path", fixture("synchro-ok.txt"), "--changes")
cas("--changes : le rapport -output est REFUSE (exit 2), pas lu comme un delta sain",
    code == 2 and d is None, "code=%s" % code)
cas("--changes : le refus dit quoi passer a la place (le journal)",
    "DhOdbcConfigSql.log" in err, "stderr=%r" % err[:200])
code_v, d_v, _ = lancer("--path", ecrire("vide.log", []), "--changes")
cas("--changes : un fichier VIDE est refuse (exit 2)", code_v == 2, "code=%s" % code_v)
_brut = io.open(fixture("audit-reel-retrait-colonne.sql"), encoding="iso-8859-1",
                newline="").read()
_u16 = os.path.join(_TMP.name, "retrait_utf16.sql")
with io.open(_u16, "w", encoding="utf-16", newline="") as f:     # BOM + UTF-16LE
    f.write(_brut)
code_u, d_u, _ = lancer("--path", _u16, "--changes")
cas("--changes : un script recopie en UTF-16 est LU -- son retrait reste bloquant",
    code_u == 1 and d_u and d_u["destructif"]["drop_columns"]
    == [{"table": "TYPEFORET", "colonnes": ["TESTSYNCHRO"]}], "code=%s" % code_u)
# Le garde-fou inverse : le journal d'une synchro qui n'a RIEN change reste lisible, sain.
code_r, d_r, _ = lancer("--path", ecrire("rien.log", [
    "*** Serveur DSN=X;Trusted_Connection=Yes;DATABASE=B1;", "maj variables",
    "<ifBeginTransaction>1<ifCreateFunction>0<ifCreateFile>0<ifAlterTable>0",
    "Debut transaction", "maj variables",
    "<ifCommitTransaction>1<ifCreateFunction>0<ifCreateFile>0<ifAlterTable>0",
    "Validation transaction"]), "--changes")
cas("--changes : le journal d'une synchro sans changement reste sain (ok, exit 0)",
    code_r == 0 and d_r and d_r["severite"] == "ok" and d_r["database"]["nom"] == "B1",
    "code=%s severite=%r" % (code_r, (d_r or {}).get("severite")))
# Un journal reduit a sa chaine de connexion : c'est un journal, il se lit. Sans cette
# branche, il serait refuse comme « ni journal ni script ».
code_e, d_e, _ = lancer("--path", ecrire("entete_seul.log", [
    "*** Serveur DSN=X;Trusted_Connection=Yes;DATABASE=B1;", "*** UID", "*** PWD  ****"]),
    "--changes")
cas("--changes : un journal reduit a sa chaine de connexion est LU (ok, exit 0)",
    code_e == 0 and d_e and d_e["severite"] == "ok" and d_e["database"]["nom"] == "B1",
    "code=%s" % code_e)
# Un journal recopie en UTF-8 avec BOM (redirection d'un editeur) : le BOM est retire, et
# les accents ne sont pas lus comme de l'ISO-8859-1.
_bom = os.path.join(_TMP.name, "bom_utf8.log")
with io.open(_bom, "wb") as f:
    f.write(b"\xef\xbb\xbf" + "\r\n".join([
        "*** Serveur DSN=X;DATABASE=B1;",
        "<ifGarnissage>1<ifTableName>SOC",
        "*** ExecuteOdbc _ERREUR SQLExecDirect", "*** _ERREUR 22001",
        "*** _ERREUR [Microsoft][SQL Server]Les donnees seront tronquées.",
        "*** _ERREUR 8152", "Validation transaction", ""]).encode("utf-8"))
code_b, d_b, _ = lancer("--path", _bom, "--changes")
_eb = ((d_b or {}).get("changes", {}).get("erreurs_sql") or [{}])[0]
cas("--changes : un journal UTF-8 avec BOM est lu, accents compris",
    code_b == 1 and d_b and d_b["database"]["nom"] == "B1"
    and "tronquées" in (_eb.get("message") or ""), "erreur=%r" % _eb)

print("\n=== Verdict : un rapport absent ou vide ne dit RIEN de la synchro ===")

code, d, err = lancer("--path", os.path.join(FIXTURES, "fichier-qui-nexiste-pas.txt"))
cas("verdict : rapport absent -> exit 2, et l'erreur oriente vers le journal et la base",
    code == 2 and "--changes" in err and "verify_synchro" in err, "stderr=%r" % err[:300])
code, d, err = lancer("--path", ecrire("Synchro_vide.txt", []))
cas("verdict : rapport vide -> exit 2, et la meme orientation",
    code == 2 and "--changes" in err and "verify_synchro" in err, "stderr=%r" % err[:300])
# Un rapport -output qui CITE du DDL dans un message d'erreur n'est pas un journal : la
# page dit qu'il est refuse (exit 2), et le DDL cite n'a jamais ete applique.
_c_r, _d_r, _e_r = lancer("--path", ecrire("rapport_cite_ddl.txt", [
    "[TOTAL_ERRORS]1", "[ERROR]Erreur SQL : CREATE TABLE [dbo].[ART] impossible (echec)"]), "--changes")
cas("--changes : un rapport -output qui cite du DDL dans une erreur est refuse (exit 2), pas lu comme un delta",
    _c_r == 2 and _d_r is None and "[TOTAL_ERRORS]" in _e_r, "code=%s stderr=%r" % (_c_r, _e_r[:200]))
# ... mais un journal qui porte le marqueur ET ses drapeaux reste un journal, et un script de
# DDL nu (forme d'un ModeAudit) reste lu.
_c_j, _d_j, _ = lancer("--path", ecrire("journal_avec_marqueur.log", [
    "*** Serveur DSN=X;DATABASE=B1;", "<ifAlterTable>1<ifTableName>ART<ifAlterTableAddColumn>1<champ>A,3,10,0",
    "[TOTAL_ERRORS]0", "Validation transaction"]), "--changes")
cas("--changes : un journal qui porte le marqueur [TOTAL_ERRORS] ET ses drapeaux reste lu",
    _c_j == 0 and _d_j and tables_de(_d_j).get("ART", {}).get("add_columns") == ["A"], "code=%s" % _c_j)
_c_d, _d_d, _ = lancer("--path", ecrire("ddl_nu.sql", ["ALTER TABLE [dbo].[ART] ADD [Z] char(10) NOT NULL", "GO"]),
                       "--changes")
cas("--changes : un script de DDL nu (sans marqueur, sans drapeau) reste lu",
    _c_d == 0 and _d_d and tables_de(_d_d).get("ART", {}).get("add_columns") == ["Z"], "code=%s" % _c_d)
# La CLI teste l'existence du fichier AVANT d'appeler `parse_report` : ce cas-ci garde la
# fonction elle-meme, qu'un appelant peut utiliser directement.
_err_absent = parse_synchro.parse_report(os.path.join(_TMP.name, "absent", "Synchro.txt"))
cas("parse_report : un rapport absent rend l'erreur ET l'orientation (journal, base)",
    "--changes" in _err_absent.get("error", "")
    and "verify_synchro" in _err_absent.get("error", ""), "%r" % _err_absent)
_aide = re.sub(r"\s+", " ", subprocess.run(
    [sys.executable, SCRIPT, "--help"], capture_output=True, text=True, encoding="utf-8",
    errors="replace").stdout)
cas("aide : --changes n'annonce plus le rapport -output en entree",
    "rapport synchroauto ET" not in _aide and "DhOdbcConfigSql.log" in _aide, _aide[-300:])


# ----------------------------------------------------------------------------------
print("\n=== --changes : la coherence se juge BLOC PAR BLOC ===")

# Un retrait NU (ni colonne ni index) sur CLI etait « tenu » par le retrait lisible d'ART :
# le fichier sortait bloquant sur ART seul, et le CHECKPOINT faisait valider autre chose
# que ce qui arrivait.
code4, d4, _ = lancer("--path", ecrire("bloc_retrait_nu.sql", [
    "/* <ifAlterTable>1<ifTableName>ART<ifAlterTableDropColumn>1<champ>MIX,3,10,0 */",
    "/* <ifAlterTable>1<ifTableName>CLI<ifAlterTableDropColumn>1 */"]), "--changes")
code5, d5, _ = lancer("--path", ecrire("bloc_dropfile_nu.sql", [
    "/* <ifCreateFile>0<ifDropFile>1<ifDropIndex>1<ifTableName>ART<ifIndexName>IA_X */",
    "/* <ifCreateFile>0<ifDropFile>1<ifDropIndex>0<ifTableName>CLI */"]), "--changes")


def averti(d, drapeau, table):
    return bool(d) and any(a.get("drapeau") == drapeau and a.get("table") == table
                           for a in d["coherence"]["avertissements"])


cas("bloc par bloc : un retrait NU sur CLI n'est plus masque par le retrait lisible d'ART",
    averti(d4, "ifAlterTableDropColumn", "CLI") and d4["coherence"]["ok"] is False,
    "avertissements=%r" % (d4 or {}).get("coherence", {}).get("avertissements"))
cas("bloc par bloc : le retrait lisible d'ART reste bloquant, et nomme",
    code4 == 1 and d4 and d4["destructif"]["drop_columns"]
    == [{"table": "ART", "colonnes": ["MIX"]}], "code=%s" % code4)
cas("bloc par bloc : un <ifDropFile>1 seul sur CLI n'est plus tenu par l'index d'ART",
    averti(d5, "ifDropFile", "CLI"),
    "avertissements=%r" % (d5 or {}).get("coherence", {}).get("avertissements"))
# L'ordre INVERSE : le bloc nu d'abord. Un bloc qui s'etendrait jusqu'a la fin du fichier
# avalerait le fait du bloc suivant et redeviendrait « tenu ».
code6, d6, _ = lancer("--path", ecrire("bloc_nu_en_premier.sql", [
    "/* <ifAlterTable>1<ifTableName>CLI<ifAlterTableDropColumn>1 */",
    "/* <ifAlterTable>1<ifTableName>ART<ifAlterTableDropColumn>1<champ>MIX,3,10,0 */"]),
    "--changes")
cas("bloc par bloc : l'ordre inverse (bloc nu en PREMIER) est vu de la meme facon",
    averti(d6, "ifAlterTableDropColumn", "CLI") and d6["coherence"]["ok"] is False
    and d6["destructif"]["drop_columns"] == [{"table": "ART", "colonnes": ["MIX"]}],
    "avertissements=%r destructif=%r" % (
        (d6 or {}).get("coherence", {}).get("avertissements"),
        (d6 or {}).get("destructif")))
# Le temoin : aucune capture reelle ne doit en sortir incoherente (faux positif).
for _nom in ("audit-reel-creation-table.sql", "audit-reel-retrait-colonne.sql",
             "audit-reel-ajout-deux-colonnes.sql", "audit-reel-retrait-deux-colonnes.sql",
             "audit-reel-reduction-longueur.sql", "audit-reel-ajout-index.sql",
             "audit-reel-retrait-index.sql", "audit-reel-troncature.sql"):
    _, _d, _ = lancer("--path", fixture(_nom), "--changes")
    cas("temoin reel %s : chaque drapeau est porte par son propre bloc" % _nom,
        _d and _d["coherence"]["ok"] is True,
        "avertissements=%r" % (_d or {}).get("coherence", {}).get("avertissements"))
for _nom in ("audit-reel-creation-table", "audit-reel-troncature"):
    _, _d, _ = lancer("--path", journal(_nom), "--changes")
    cas("temoin reel, journal %s : chaque drapeau est porte par son propre bloc" % _nom,
        _d and _d["coherence"]["ok"] is True,
        "avertissements=%r" % (_d or {}).get("coherence", {}).get("avertissements"))


# ----------------------------------------------------------------------------------
print("\n=== --changes : ce que chaque bloc porte, et chaque declencheur ISOLE ===")

# Reconstruction SEULE (recopie + index recrees), sans colonne modifiee : c'est la
# recopie qui a vide la table dans le cas mesure -- elle rendait `ok`.
code_rb, d_rb, _ = lancer("--path", ecrire("reconstruction_seule.sql", [
    "/* <ifCreateFile>0<ifGarnissage>1<ifTableName>SOC */",
    "/* <ifCreateFile>1<ifCreateIndex>1<ifTableName>SOC<ifInsertIndexTable>1 */"]),
    "--changes")
cas("reconstruction SEULE : bloquante, et nommee (tables_reconstruites)",
    code_rb == 1 and d_rb and d_rb["destructif"].get("tables_reconstruites") == ["SOC"],
    "code=%s destructif=%r" % (code_rb, (d_rb or {}).get("destructif")))
# `<champ>` AVANT `<ifTableName>` : l'ordre des balises n'est pas fixe (mesure sur
# `<ifGarnissage>1<ifTableName>T`).
code_ch, d_ch, _ = lancer("--path", ecrire("champ_avant_table.sql", [
    "/* <ifAlterTable>1<ifAlterTableDropColumn>1<champ>MIX,3,10,0<ifTableName>ART */"]),
    "--changes")
cas("<champ> avant <ifTableName> : la colonne retiree est nommee, et bloquante",
    code_ch == 1 and d_ch and d_ch["destructif"]["drop_columns"]
    == [{"table": "ART", "colonnes": ["MIX"]}],
    "code=%s destructif=%r" % (code_ch, (d_ch or {}).get("destructif")))
# L'etat d'une ligne (table, action) ne deborde pas sur la suivante.
_, d_eb, _ = lancer("--path", ecrire("etat_par_ligne.sql", [
    "/* <ifAlterTable>1<ifTableName>ART<ifAlterTableDropColumn>1<champ>A,3,10,0 */",
    "/* <ifCreateIndex>0<champ>B,3,10,0 */"]), "--changes")
cas("l'etat d'une ligne ne deborde pas sur la suivante (B n'est pas retiree d'ART)",
    d_eb and d_eb["destructif"]["drop_columns"] == [{"table": "ART", "colonnes": ["A"]}],
    "destructif=%r" % (d_eb or {}).get("destructif"))
# Chaque declencheur annonce, SEUL fait destructif de son fichier : sans ca, un cas
# ecrit sur un fichier qui porte deja un DROP COLUMN ne dit rien de la regle testee.
code_dt, d_dt, _ = lancer("--path", ecrire("drop_table_seul.sql", [
    "DROP TABLE [dbo].[ART]", "GO"]), "--changes")
cas("isole : un DROP TABLE seul est bloquant",
    code_dt == 1 and d_dt and d_dt["destructif"]["tables_supprimees"] == ["ART"],
    "code=%s" % code_dt)
code_oc, d_oc, _ = lancer("--path", ecrire("oldcolumns_seule.sql", [
    "CREATE TABLE [dbo].[ART_oldcolumns] ([ART_ID] int NOT NULL, [MIX] char(10) NOT NULL)",
    "GO"]), "--changes")
cas("isole : une sauvegarde _oldcolumns seule est bloquante",
    code_oc == 1 and d_oc and [s["sauvegarde"] for s in
                               d_oc["destructif"]["sauvegardes_oldcolumns"]]
    == ["ART_oldcolumns"], "code=%s" % code_oc)
code_o2, d_o2, _ = lancer("--path", ecrire("old2_seule.sql", [
    "CREATE TABLE [dbo].[ART_old2] ([ART_ID] int)", "GO"]), "--changes")
cas("isole : ART_old2 (suffixe chiffre) est un renommage _old, bloquant",
    code_o2 == 1 and d_o2 and d_o2["destructif"]["tables_renommees"]
    == [{"table": "ART_old2", "origine": "ART"}],
    "destructif=%r" % (d_o2 or {}).get("destructif"))
code_ci, d_ci, _ = lancer("--path", ecrire("index_sans_nom.sql", [
    "/* <ifCreateIndex>1<ifTableName>ART */"]), "--changes")
cas("isole : un <ifCreateIndex>1 sans nom ni <ifInsertIndexTable> reste incoherent",
    code_ci == 1 and d_ci and d_ci["severite"] == "incoherent"
    and averti(d_ci, "ifCreateIndex", "ART"), "severite=%r" % (d_ci or {}).get("severite"))
# Et le fichier ne porte RIEN de lisible : l'avertissement global le dit une fois, avec la
# phrase qui empeche de lire `tables_modified: 0` comme « rien n'a change ».
cas("isole : un fichier dont les drapeaux ne portent rien de lisible le dit en toutes lettres "
    "(`tables_modified: 0` ne veut pas dire « rien n'a change »)",
    d_ci and any(a.get("drapeau") is None and "rien de lisible" in a.get("message", "")
                 and "tables_modified: 0" in a.get("message", "")
                 for a in d_ci["coherence"]["avertissements"]),
    "avertissements=%r" % (d_ci or {}).get("coherence", {}).get("avertissements"))
for _i, _stmt in enumerate(("EXEC sp_rename 'SOC', 'SOC_old'",
                            "EXEC sp_rename 'dbo.SOC', 'SOC_old'",
                            "EXEC sp_rename N'SOC', N'SOC_old'",
                            "EXEC sp_rename '[dbo].[SOC]', 'SOC_old'")):
    _c, _d, _ = lancer("--path", ecrire("renommage_%d.sql" % _i, [_stmt, "GO"]), "--changes")
    cas("isole : %s -- bloquant, `origine` = la table d'avant" % _stmt,
        _c == 1 and _d and _d["destructif"]["tables_renommees"]
        == [{"table": "SOC_old", "origine": "SOC"}],
        "code=%s destructif=%r" % (_c, (_d or {}).get("destructif")))
# `ifCreateFile` sur la ligne d'une RECONSTRUCTION (recopie, `ifGarnissage`) : la reconstruction
# recree la table, elle tient donc le drapeau -- sans autre fait (ni table creee, ni index).
code_cf, d_cf, _ = lancer("--path", ecrire("createfile_reconstruction.sql", [
    "/* <ifCreateFile>1<ifGarnissage>1<ifTableName>SOC */"]), "--changes")
cas("isole : `ifCreateFile` + `ifGarnissage` sur une table : la reconstruction tient le drapeau (coherent, bloquant)",
    code_cf == 1 and d_cf and d_cf["severite"] == "bloquant" and d_cf["coherence"]["ok"] is True
    and not averti(d_cf, "ifCreateFile", "SOC") and d_cf["destructif"].get("tables_reconstruites") == ["SOC"],
    "code=%s severite=%r coherence=%r" % (code_cf, (d_cf or {}).get("severite"), (d_cf or {}).get("coherence")))
# Une colonne modifiee SEULE (sans garnissage ni index recrees) : c'est le declencheur
# `colonnes_modifiees`, et personne d'autre ne peut le tenir dans ce fichier. Les captures
# reelles portent toujours aussi `ifGarnissage` -- sur elles, retirer la regle ne changeait rien.
code_cm, d_cm, _ = lancer("--path", ecrire("colonne_modifiee_seule.sql", [
    "/* <ifAlterTable>1<ifTableName>SOC<ifAlterColumn>1 */"]), "--changes")
cas("isole : une colonne modifiee seule est bloquante, nommee (colonnes_modifiees)",
    code_cm == 1 and d_cm and d_cm["severite"] == "bloquant"
    and [x["table"] for x in d_cm["destructif"]["colonnes_modifiees"]] == ["SOC"],
    "code=%s destructif=%r" % (code_cm, (d_cm or {}).get("destructif")))
# `ifDropFile` n'est tenu que par ce qui est RETIRE : un bloc qui cree un index nomme et
# porte `ifDropFile` n'a rien retire -- le drapeau reste signale.
code_df, d_df, _ = lancer("--path", ecrire("dropfile_avec_creation_index.sql", [
    "/* <ifCreateIndex>1<ifIndexName>IDX_A<ifDropFile>1<ifTableName>ART */"]), "--changes")
cas("isole : `ifDropFile` sur un bloc qui CREE un index reste incoherent (rien n'a ete retire)",
    code_df == 1 and d_df and d_df["severite"] == "incoherent"
    and averti(d_df, "ifDropFile", "ART") and not averti(d_df, "ifCreateIndex", "ART"),
    "severite=%r coherence=%r" % ((d_df or {}).get("severite"), (d_df or {}).get("coherence")))
# Journal SANS separateur (forme du SQL d'un ModeAudit, non mesuree) : plusieurs
# instructions dans un bloc. La premiere avalait tout jusqu'a la fin du fichier.
code_ad, d_ad, _ = lancer("--path", ecrire("sans_separateur.log", [
    "*** Serveur DSN=X;DATABASE=B1;",
    "ALTER TABLE [dbo].[ART] ADD [NOUVELLE] char(10) NOT NULL",
    "ALTER TABLE [dbo].[ART] DROP COLUMN [SPECIFIQUE]",
    "ALTER TABLE [dbo].[CLI] DROP COLUMN [SPECIFX],[SPECIFY]",
    "DROP INDEX [MI_X] ON [dbo].[ART]",
    "Validation transaction"]), "--changes")
cas("sans separateur : chaque instruction est lue, et bornee a elle-meme",
    d_ad and tables_de(d_ad).get("ART", {}).get("add_columns") == ["NOUVELLE"]
    and d_ad["destructif"]["drop_columns"]
    == [{"table": "ART", "colonnes": ["SPECIFIQUE"]},
        {"table": "CLI", "colonnes": ["SPECIFX", "SPECIFY"]}]
    and d_ad["destructif"]["drop_index"] == [{"table": "ART", "index": ["MI_X"]}],
    "tables=%r destructif=%r" % ((d_ad or {}).get("changes", {}).get("tables"),
                                 (d_ad or {}).get("destructif")))
# La fin d'une instruction : une ligne `***` du journal la ferme. Sans cette borne, les
# crochets du message d'erreur qui suit (`[Microsoft]`...) devenaient des colonnes.
_, d_bo, _ = lancer("--path", ecrire("borne_journal.log", [
    "*** Serveur DSN=X;DATABASE=B1;",
    "ALTER TABLE [dbo].[ART] DROP COLUMN [SPECIFIQUE]",
    "*** ExecuteOdbc _ERREUR SQLExecDirect", "*** _ERREUR 42000",
    "*** _ERREUR [Microsoft][SQL Server]Refus.", "*** _ERREUR 262",
    "Validation transaction"]), "--changes")
cas("sans separateur : une ligne *** du journal ferme l'instruction (ses crochets n'y "
    "entrent pas)",
    d_bo and d_bo["destructif"]["drop_columns"] == [{"table": "ART", "colonnes": ["SPECIFIQUE"]}],
    "destructif=%r" % (d_bo or {}).get("destructif"))


# ----------------------------------------------------------------------------------
print("\n=== Journal : chaque erreur a sa transaction et tous ses diagnostics ===")

_, d_tr, _ = lancer("--path", ecrire("transaction_annulee.log", [
    "*** Serveur DSN=X;DATABASE=B1;", "Debut transaction",
    "<ifAlterTable>1<ifTableName>ART<ifAlterTableAddColumn>1<champ>A1,3,10,0",
    "*** ExecuteOdbc _ERREUR SQLExecDirect", "*** _ERREUR 42S21",
    "*** _ERREUR [Microsoft][SQL Server]Nom de colonne en double.", "*** _ERREUR 2705",
    "Annulation transaction", "Debut transaction",
    "<ifAlterTable>1<ifTableName>CLI<ifAlterTableAddColumn>1<champ>B1,3,10,0",
    "Validation transaction"]), "--changes")
_e = ((d_tr or {}).get("changes", {}).get("erreurs_sql") or [{}])
cas("journal : une erreur d'une transaction NON validee n'est pas dite validee",
    len(_e) == 1 and _e[0].get("table") == "ART" and _e[0].get("transaction_validee") is False,
    "erreurs_sql=%r" % _e)
_, d_dg, _ = lancer("--path", ecrire("deux_diagnostics.log", [
    "*** Serveur DSN=X;DATABASE=B1;", "<ifGarnissage>1<ifTableName>SOC",
    "*** ExecuteOdbc _ERREUR SQLExecDirect", "*** _ERREUR 22001",
    "*** _ERREUR [Microsoft][SQL Server]Les donnees de chaine ou binaires seront tronquees.",
    "*** _ERREUR 8152", "*** _ERREUR 01000",
    "*** _ERREUR [Microsoft][SQL Server]L'instruction a ete arretee.", "*** _ERREUR 3621",
    "Validation transaction"]), "--changes")
_e = ((d_dg or {}).get("changes", {}).get("erreurs_sql") or [{}])
cas("journal : deux diagnostics -- le premier (8152) fait l'erreur, les deux sont rendus",
    len(_e) == 1 and _e[0].get("code") == "8152" and _e[0].get("sqlstate") == "22001"
    and "tronquees" in (_e[0].get("message") or "")
    and [x.get("code") for x in _e[0].get("diagnostics", [])] == ["8152", "3621"],
    "erreurs_sql=%r" % _e)
_, d_lv, _ = lancer("--path", ecrire("ligne_vide.log", [
    "*** Serveur DSN=X;DATABASE=B1;", "<ifGarnissage>1<ifTableName>SOC",
    "*** ExecuteOdbc _ERREUR SQLExecDirect", "", "*** _ERREUR 22001",
    "*** _ERREUR [Microsoft][SQL Server]tronquees.", "*** _ERREUR 8152",
    "Validation transaction"]), "--changes")
_e = ((d_lv or {}).get("changes", {}).get("erreurs_sql") or [])
cas("journal : une ligne vide entre l'en-tete et le diagnostic ne cree pas d'erreur fantome",
    len(_e) == 1 and _e[0].get("code") == "8152", "erreurs_sql=%r" % _e)
_, d_er, _ = lancer("--path", ecrire("erreur_erase.log", [
    "*** Serveur DSN=X;DATABASE=B1;",
    "<ifAlterTable>1<ifTableName>SOC<ifAlterTableAddColumn>1<champ>X1,3,10,0",
    "<ifCreateFile>0<ifCreateEraseProc>1<ifDropFile>0",
    "*** ExecuteOdbc _ERREUR SQLExecDirect", "*** _ERREUR 42000",
    "*** _ERREUR [Microsoft][SQL Server]Droit refuse sur CREATE PROCEDURE.",
    "*** _ERREUR 262", "Validation transaction"]), "--changes")
_e = ((d_er or {}).get("changes", {}).get("erreurs_sql") or [{}])
cas("journal : l'erreur d'un bloc SANS table n'est pas attribuee a la table d'avant",
    len(_e) == 1 and _e[0].get("code") == "262" and _e[0].get("table") is None,
    "erreurs_sql=%r" % _e)
# L'en-tete SEUL (journal tronque : aucun diagnostic ne le suit) est quand meme une erreur SQL --
# et bloquante : le journal dit qu'une instruction a echoue, meme s'il ne dit plus laquelle.
code_he, d_he, _ = lancer("--path", ecrire("entete_seul.log", [
    "*** Serveur DSN=X;DATABASE=B1;",
    "<ifAlterTable>1<ifTableName>ART<ifAlterTableAddColumn>1<champ>A,3,10,0",
    "*** ExecuteOdbc _ERREUR SQLExecDirect", "Validation transaction"]), "--changes")
cas("isole : un en-tete d'erreur SANS diagnostic est une erreur SQL, bloquante (journal tronque)",
    code_he == 1 and d_he and d_he["severite"] == "bloquant"
    and len(d_he["changes"]["erreurs_sql"]) == 1
    and d_he["changes"]["erreurs_sql"][0].get("table") == "ART"
    and d_he["changes"]["erreurs_sql"][0].get("code") is None, "code=%s d=%r" % (code_he, (d_he or {}).get("changes")))
code_sh, d_sh, _ = lancer("--path", ecrire("erreur_sans_entete.log", [
    "*** Serveur DSN=X;DATABASE=B1;",
    "<ifAlterTable>1<ifTableName>ART<ifAlterTableAddColumn>1<champ>A,3,10,0",
    "*** _ERREUR 22001", "*** _ERREUR [Microsoft][SQL Server]tronquees.",
    "*** _ERREUR 8152", "Validation transaction"]), "--changes")
cas("isole : une erreur SANS en-tete ExecuteOdbc est lue, et bloquante",
    code_sh == 1 and d_sh and len(d_sh["changes"]["erreurs_sql"]) == 1
    and d_sh["changes"]["erreurs_sql"][0].get("code") == "8152", "code=%s" % code_sh)


# ----------------------------------------------------------------------------------
print("\n=== La base cible : la derniere connexion du journal, et ce qu'on n'en sait pas ===")

_, d_2r, _ = lancer("--path", ecrire("deux_runs.log", [
    "*** Serveur DSN=X;DATABASE=ANCIENNE;", "Validation transaction"] + ["x"] * 45 + [
    "*** Serveur DSN=X;DATABASE=VISEE;",
    "<ifAlterTable>1<ifTableName>ART<ifAlterTableAddColumn>1<champ>C1,3,10,0",
    "Validation transaction"]), "--changes")
cas("base : un journal qui porte deux connexions rend la DERNIERE, et les dit toutes",
    d_2r and d_2r["database"]["nom"] == "VISEE"
    and d_2r["database"].get("bases_lues") == ["ANCIENNE", "VISEE"],
    "database=%r" % (d_2r or {}).get("database"))
# Et le delta, lui, couvre TOUT le fichier : ce qui vient de la synchro precedente serait
# presente comme detruit par celle qu'on analyse. Le mode le dit.
code_2r, d_2r2, _ = lancer("--path", ecrire("deux_synchros.log", [
    "*** Serveur DSN=X;DATABASE=BASE_A;",
    "<ifAlterTable>1<ifTableName>ART<ifAlterTableDropColumn>1<champ>SPECIFX,3,30,0",
    "Validation transaction",
    "*** Serveur DSN=X;DATABASE=BASE_B;",
    "<ifAlterTable>1<ifTableName>CLI<ifAlterTableAddColumn>1<champ>NOUVEAU,3,10,0",
    "Validation transaction"]), "--changes")
cas("base : un journal qui CUMULE deux synchros est signale -- le delta couvre tout le fichier",
    d_2r2 and any("cumule plusieurs synchros" in a["message"]
                  for a in d_2r2["coherence"]["avertissements"]),
    "avertissements=%r" % (d_2r2 or {}).get("coherence", {}).get("avertissements"))
cas("base : un journal d'UNE synchro n'est pas signale ainsi",
    d_r and not any("cumule" in a["message"] for a in d_r["coherence"]["avertissements"]),
    "%r" % (d_r or {}).get("coherence", {}).get("avertissements"))
_, d_sd, _ = lancer("--path", ecrire("dsn_sans_database.log", [
    "*** Serveur DSN=BaseDivalto;Trusted_Connection=Yes;APP=Divalto Infinity;WSID=P;",
    "<ifAlterTable>1<ifTableName>ART<ifAlterTableAddColumn>1<champ>C1,3,10,0",
    "Validation transaction"]), "--changes")
_db = (d_sd or {}).get("database", {})
cas("base : une connexion SANS DATABASE= n'est pas dite 'aucune chaine de connexion'",
    _db.get("nom") is None and "Aucune chaine de connexion" not in (_db.get("note") or "")
    and "DATABASE=" in (_db.get("note") or ""), "database=%r" % _db)


# ----------------------------------------------------------------------------------
print("\n=== Unitaires ===")

cas("_bracket_idents : `[dbo]` est un schema, jamais une colonne",
    parse_synchro._bracket_idents("[dbo].[ART] ([A],[B])") == ["ART", "A", "B"],
    "%r" % parse_synchro._bracket_idents("[dbo].[ART] ([A],[B])"))

cas("extract_database : lit DATABASE= quelle que soit la casse",
    parse_synchro.extract_database(
        "*** Serveur DSN=X;database=MaBase;")["nom"] == "MaBase")
cas("extract_database : ne confond pas DATABASE= avec un mot d'une autre ligne",
    parse_synchro.extract_database("rien du tout")["nom"] is None)

flags = parse_synchro.extract_flags(
    "<ifCreateTable>1<ifTableName>FOO<ifDropIndex>0")
cas("extract_flags : ne retient que les drapeaux a 1",
    flags["drapeaux_actifs"] == ["ifCreateTable"], "%r" % flags)
cas("extract_flags : ifTableName alimente tables_declarees, pas les drapeaux",
    flags["tables_declarees"] == ["FOO"], "%r" % flags)

# La table renommee en _old : troisieme forme destructive demandee.
delta = parse_synchro.extract_changes(
    "CREATE TABLE [dbo].[ART_old] ([ART_ID] int)\nGO\n")
cas("extract_changes : une table creee en _old est vue comme un renommage",
    delta["tables"] and delta["tables"][0]["renamed_old"] == "ART",
    "%r" % delta["tables"])
cas("qualifier_destructif : un renommage _old est bloquant",
    parse_synchro.qualifier_destructif(delta)["bloquant"] is True)
cas("extract_changes : _oldcolumns n'est PAS pris pour un renommage _old",
    parse_synchro.extract_changes(
        "CREATE TABLE [dbo].[ART_oldcolumns] ([ART_ID] int,[X] char(1))\nGO\n"
    )["tables"][0]["renamed_old"] is None)

# Le fichier d'audit est en ISO-8859-1. Genere a l'execution : les fixtures du
# depot restent en ASCII pur, donc valides en UTF-8 comme en ISO-8859-1.
tmp = os.path.join(_TMP.name, "accents.txt")      # nettoye a la sortie (atexit) : plus de fuite
with io.open(tmp, "wb") as f:
    f.write("[TOTAL_ERRORS]1\r\n".encode("iso-8859-1"))
    f.write("Erreur : synchronisation non réussie\r\n".encode("iso-8859-1"))
code, d, _ = lancer("--path", tmp)
cas("lecture ISO-8859-1 : un accent du rapport ne casse pas le parsing",
    code == 1 and d and any("réussie" in e["message"] for e in d["errors"]),
    "errors=%r" % (d or {}).get("errors"))


print("\n=== --base-attendue : la synchro a-t-elle porte sur la base VISEE ? (#1039) ===")

# Un journal SAIN (rien de destructif) : le seul fait qui puisse changer son verdict est la
# base. C'est ce qui isole la regle : sur un journal qui porte deja un retrait de colonne, le
# cas resterait « bloquant » quelle que soit la regle.
def _journal_sain(nom, *connexions):
    return ecrire(nom, list(connexions) + [
        "maj variables",
        "<ifBeginTransaction>1<ifCreateFunction>0<ifCreateFile>0<ifAlterTable>0",
        "Debut transaction", "maj variables",
        "<ifCommitTransaction>1<ifCreateFunction>0<ifCreateFile>0<ifAlterTable>0",
        "Validation transaction"])


_B1 = _journal_sain("base_b1.log", "*** Serveur DSN=X;Trusted_Connection=Yes;DATABASE=B1;")
code_s, d_s, _ = lancer("--path", _B1, "--changes")
cas("--base-attendue : SANS l'option, le journal sain reste ok (le cas isole la regle)",
    code_s == 0 and d_s and d_s["severite"] == "ok" and "base_attendue" not in d_s,
    "code=%s" % code_s)
code_c, d_c, _ = lancer("--path", _B1, "--changes", "--base-attendue", "B1")
cas("--base-attendue : la base visee est celle du journal -> conforme, ok, exit 0",
    code_c == 0 and d_c and d_c["severite"] == "ok"
    and d_c["base_attendue"]["verdict"] == "conforme"
    and d_c["base_attendue"]["lue"] == "B1", "code=%s d=%r" % (code_c, (d_c or {}).get("base_attendue")))
code_m, d_m, _ = lancer("--path", _B1, "--changes", "--base-attendue", "b1")
cas("--base-attendue : la casse ne compte pas (b1 = B1)",
    code_m == 0 and d_m and d_m["base_attendue"]["verdict"] == "conforme", "code=%s" % code_m)
code_e, d_e, _ = lancer("--path", _B1, "--changes", "--base-attendue", "B2")
_ba = (d_e or {}).get("base_attendue") or {}
cas("--base-attendue : un ECART est bloquant (exit 1) alors que le journal seul est sain",
    code_e == 1 and d_e and d_e["severite"] == "bloquant" and _ba.get("verdict") == "ecart",
    "code=%s severite=%r" % (code_e, (d_e or {}).get("severite")))
cas("--base-attendue : le message d'ecart nomme la base lue ET la base visee",
    "B1" in _ba.get("message", "") and "B2" in _ba.get("message", "")
    and _ba.get("lue") == "B1" and _ba.get("attendue") == "B2", "base_attendue=%r" % _ba)
# Une base ILLISIBLE n'est pas une base conforme : jamais un vert muet.
_SANS_BASE = _journal_sain("sans_base.log", "*** Serveur DSN=X;Trusted_Connection=Yes;")
code_n, d_n, _ = lancer("--path", _SANS_BASE, "--changes", "--base-attendue", "B1")
cas("--base-attendue : un journal sans DATABASE= est NON VERIFIABLE, et sort en 1 (jamais ok)",
    code_n == 1 and d_n and d_n["severite"] == "incoherent"
    and d_n["base_attendue"]["verdict"] == "non verifiable" and d_n["base_attendue"]["lue"] is None,
    "code=%s d=%r" % (code_n, (d_n or {}).get("base_attendue")))
# Plusieurs connexions : la base retenue est la DERNIERE (cf. extract_database).
_DEUX = _journal_sain("deux_bases.log", "*** Serveur DSN=X;Trusted_Connection=Yes;DATABASE=B0;",
                      "*** Serveur DSN=X;Trusted_Connection=Yes;DATABASE=B1;")
code_d1, d_d1, _ = lancer("--path", _DEUX, "--changes", "--base-attendue", "B1")
# Le journal qui CUMULE deux synchros est `incoherent` par sa propre regle (un journal, une
# synchro) : la base conforme ne l'adoucit pas, et ce cas ne le pretend pas. Il garde que la
# base est jugee sur la DERNIERE connexion, et que l'autre est DITE.
cas("--base-attendue : journal a deux connexions, la derniere est la visee -> conforme, et l'autre est DITE",
    d_d1 and d_d1["base_attendue"]["verdict"] == "conforme"
    and "B0" in d_d1["base_attendue"].get("note", "") and d_d1["severite"] == "incoherent",
    "d=%r" % (d_d1 or {}).get("base_attendue"))
code_d0, d_d0, _ = lancer("--path", _DEUX, "--changes", "--base-attendue", "B0")
cas("--base-attendue : journal a deux connexions, la visee n'est PAS la derniere -> ecart",
    code_d0 == 1 and d_d0 and d_d0["base_attendue"]["verdict"] == "ecart", "code=%s" % code_d0)
# L'option n'a de sens que sur le journal : le rapport -output ne nomme pas la base. La
# laisser passer sans rien controler serait donner l'assurance qu'on a verifie.
code_v, _, err_v = lancer("--path", fixture("synchro-ok.txt"), "--base-attendue", "B1")
cas("--base-attendue : refusee (exit 2) hors --changes, avec la raison (et non par argparse)",
    code_v == 2 and "n'a de sens qu'avec --changes" in err_v and "unrecognized" not in err_v,
    "code=%s stderr=%r" % (code_v, err_v[:200]))
# Un ecart ne masque pas un delta destructif : les deux sont dits.
_DETRUIT = ecrire("base_b1_destructif.log", [
    "*** Serveur DSN=X;Trusted_Connection=Yes;DATABASE=B1;",
    "<ifAlterTable>1<ifAlterTableDropColumn>1<ifTableName>SOC",
    "ALTER TABLE [dbo].[SOC] DROP COLUMN [TESTSYNCHRO]", "Validation transaction"])
code_x, d_x, _ = lancer("--path", _DETRUIT, "--changes", "--base-attendue", "B1")
cas("--base-attendue : conforme n'ADOUCIT pas un delta destructif (reste bloquant)",
    code_x == 1 and d_x and d_x["severite"] == "bloquant" and d_x["destructif"]["drop_columns"]
    and d_x["base_attendue"]["verdict"] == "conforme", "code=%s severite=%r" % (code_x, (d_x or {}).get("severite")))


# ----------------------------------------------------------------------------------
echecs = [n for n, ok, _ in RESULTATS if not ok]
print("\n%d/%d cas OK" % (len(RESULTATS) - len(echecs), len(RESULTATS)))
if echecs:
    print("ECHECS : " + ", ".join(echecs))
sys.exit(1 if echecs else 0)
