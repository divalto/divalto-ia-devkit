#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Parse un rapport de synchronisation SQL xwin7 synchroauto.

Deux modes.

**Mode verdict** (par defaut) : extrait le marqueur `[TOTAL_ERRORS]N` et les
erreurs. Attention a ce que ce verdict dit et ne dit pas -- `[TOTAL_ERRORS]0`
atteste que la synchro s'est DEROULEE, pas qu'elle a porte sur la base voulue :
le `.dhpt` ne porte aucune information de base, c'est l'environnement Harmony
actif au moment de l'appel qui la designe.

**Mode `--changes`** : extrait le DELTA de schema et le QUALIFIE. Il lit le journal
`DhOdbcConfigSql.log` ou le script `DhOdbcConfigSqlScript.sql` -- et REFUSE (exit 2)
ce qui n'est ni l'un ni l'autre : le rapport `-output` ne porte aucun delta, et un
fichier vide non plus. Les lire comme « rien n'a change » etait le zero muet.
  * Un `DROP COLUMN`, un `DROP INDEX`, un `DROP TABLE`, une table renommee en `_old`,
    une colonne MODIFIEE ou une table RECONSTRUITE sont DESTRUCTIFS : le mode rend
    `severite: bloquant` et sort en 1. Il n'y a pas de rollback automatique, et ce delta
    se lit APRES application : il exige une revue nommee avant d'enchainer quoi que ce
    soit, pas une validation de ce qui est deja fait. Mesure sur une reduction de longueur : la synchro
    RECONSTRUIT la table (renommee `_old`, recreee, lignes recopiees) et le script ne
    nomme pas la colonne ; c'est la recopie qui a vide la table quand elle a echoue.
  * Une table `<TABLE>_oldcolumns` n'est PAS du bruit : c'est la sauvegarde que la
    synchro cree juste avant un `DROP COLUMN`, donc le signal meme de la perte.
    Dans un fichier qui porte du DDL, elle est rattachee a sa table d'origine. Le
    script d'audit reel ne la mentionne pas : elle se voit en base (`verify_synchro`).
  * Les drapeaux sont la forme reelle du script d'audit xwin7, qui ne porte aucun
    SQL : ils sont LUS (table, colonnes, index). Un drapeau qui declare du travail
    sans que rien de lisible ne le porte DANS SON BLOC rend `severite: incoherent`, et
    l'avertissement nomme la table du bloc : un fait lu sur une autre table ne le tient
    pas.
  * Une ERREUR SQL du journal (`*** _ERREUR`) est BLOQUANTE. Mesure : la synchro la
    saute et valide quand meme la transaction -- une recopie de table echouee laisse
    la table VIDE. Elle n'est ecrite que dans le journal (`DhOdbcConfigSql.log`),
    jamais dans le script : c'est le journal qu'il faut passer a `--changes`.
  * La base reellement visee est lue en clair dans la chaine de connexion du journal
    (`*** Serveur DSN=...;DATABASE=<NOM>;`, ligne 1 sur les journaux mesures) et
    remontee. Si le journal en porte plusieurs, c'est la derniere, et toutes sont dites.

Un fichier qui commence par un BOM UTF-16 (une copie par la redirection `>` de
PowerShell 5.1) est lu en UTF-16, un BOM UTF-8 en UTF-8 ; tout autre fichier, en
ISO-8859-1.

Usage :
    py parse_synchro.py --path rapport.txt
    py parse_synchro.py --path DhOdbcConfigSql.log --changes

Exit codes :
    0 = verdict : 0 erreur  |  --changes : delta sain (rien de destructif, drapeaux tenus)
    1 = verdict : erreurs   |  --changes : delta DESTRUCTIF ou drapeaux contredits
    2 = rapport illisible / introuvable / vide  |  --changes : fichier qui n'est ni un
        journal ni un script d'audit
"""

import argparse
import json
import os
import re
import sys


def lire_fichier(chemin):
    """Le texte d'un rapport, d'un journal ou d'un script d'audit.

    Les fichiers de xwin7 sont en ISO-8859-1. Une copie faite par la redirection `>` de
    PowerShell 5.1 est en UTF-16 avec BOM : lue en ISO-8859-1, elle ne montrait aucun
    drapeau, et un vrai retrait de colonne sortait « ok » (mesure).
    """
    with open(chemin, "rb") as f:
        brut = f.read()
    if brut[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return brut.decode("utf-16")
    if brut[:3] == b"\xef\xbb\xbf":
        return brut[3:].decode("utf-8", errors="replace")
    return brut.decode("iso-8859-1")


def parse_total_errors(lines):
    """Cherche le marqueur [TOTAL_ERRORS]N dans le rapport.

    Format attendu :
        [TOTAL_ERRORS]0
        [TOTAL_ERRORS]3

    Returns:
        int ou None si marqueur non trouve
    """
    pattern = re.compile(r'\[TOTAL_ERRORS\](\d+)')

    for line in reversed(lines):
        match = pattern.search(line)
        if match:
            return int(match.group(1))

    return None


def extract_errors(lines):
    """Extrait les lignes d'erreur du rapport avec contexte.

    Les erreurs de synchronisation contiennent typiquement :
    - Des messages d'erreur SQL (CREATE TABLE, ALTER TABLE echoue)
    - Des erreurs de connexion
    - Des erreurs de droits

    Returns:
        list of dict: [{line: N, message: "...", context: "..."}]
    """
    errors = []
    error_pattern = re.compile(r'(erreur|error|echec|failed|impossible)', re.IGNORECASE)

    # Exclure la ligne [TOTAL_ERRORS] elle-meme
    total_errors_pattern = re.compile(r'\[TOTAL_ERRORS\]')

    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        if total_errors_pattern.search(stripped):
            continue
        if error_pattern.search(stripped):
            context = lines[i - 1].strip() if i > 0 else ""
            errors.append({
                "line": i + 1,
                "message": stripped,
                "context": context
            })

    return errors


# ----------------------------------------------------------------------------------
# La base reellement visee -- elle n'est nulle part ailleurs.
# ----------------------------------------------------------------------------------
BASE_CIBLE = re.compile(r'(?i)\bDATABASE\s*=\s*([^;\s]+)')
CONNEXION = re.compile(r'(?i)^\s*\*\*\*\s*Serveur\b(.*)$')


def extract_database(content):
    """Lit le nom de la base dans la chaine de connexion du log d'audit.

    Ligne 1 de `DhOdbcConfigSql.log`, sur les journaux mesures :
        *** Serveur DSN=...;Trusted_Connection=Yes;...;DATABASE=<NOM>;

    C'est la SEULE trace ecrite de la base sur laquelle la synchro a porte : ni le
    `.dhpt` ni le rapport `-output` ne la nomment. Le script `.sql` d'audit ne la
    porte pas non plus -- pour cette information, viser le `.log`.

    Toutes les connexions du fichier sont lues, pas seulement l'en-tete : un journal
    qui en porterait plusieurs (plusieurs synchros a la suite -- non mesure) rendait la
    base de la PREMIERE. On rend la DERNIERE, et la liste quand il y en a plusieurs.
    Une connexion SANS `DATABASE=` n'est pas « aucune connexion » : on le dit.
    """
    lignes = (content or "").split("\n")
    connexions = [m.group(1) for m in (CONNEXION.match(l) for l in lignes) if m]
    bases = [m.group(1).strip() for m in (BASE_CIBLE.search(c) for c in connexions) if m]
    if not connexions:
        # Une chaine sans l'en-tete `*** Serveur` (forme non mesuree) : lue quand meme.
        bases = [m.group(1).strip() for m in (BASE_CIBLE.search(l) for l in lignes[:40]) if m]
    if bases:
        resultat = {
            "nom": bases[-1],
            "source": "chaine de connexion du log d'audit (`DATABASE=`)",
        }
        distinctes = list(dict.fromkeys(bases))
        if len(bases) > 1:
            resultat["bases_lues"] = distinctes
            resultat["note"] = ("Ce fichier porte %d connexions : la base retenue est la "
                                "DERNIERE (%s). S'il cumule plusieurs synchros, verifier "
                                "que c'est bien celle qu'on analyse." % (len(bases), bases[-1]))
        return resultat
    if connexions:
        return {
            "nom": None,
            "source": None,
            "note": "La chaine de connexion de ce journal ne porte pas `DATABASE=` : la "
                    "base est celle que designe son DSN, que ce fichier ne dit pas. "
                    "Confronter a la base visee avec `verify_synchro.py`.",
        }
    return {
        "nom": None,
        "source": None,
        "note": "Aucune chaine de connexion dans ce fichier. La base visee est lisible "
                "en clair en tete de `DhOdbcConfigSql.log` (`DATABASE=<NOM>`) ; le "
                "script `.sql` d'audit et le rapport `-output` ne la portent pas.",
    }


# ----------------------------------------------------------------------------------
# Les drapeaux d'en-tete -- ce que la synchro DECLARE avoir fait.
# ----------------------------------------------------------------------------------
DRAPEAU = re.compile(r'<(if[A-Za-z]+)>([^<\r\n]*)')

# (drapeau, preuves qui le tiennent -- une suffit, libelle lisible)
# `ifCreateFile` / `ifDropFile` ne veulent PAS dire CREATE / DROP TABLE. Mesure sur des
# artefacts reels : `ifCreateFile` vaut 1 sur une creation de table, sur une
# reconstruction (des la ligne de la colonne modifiee : la table y est recreee), et sur
# une simple creation d'index ; `ifDropFile` vaut 1 sur un retrait d'index, table
# intacte. Ils sont tenus par ce qui est cree -- ou retire -- sur la table. Un
# `ifDropFile` que rien ne porte reste signale : c'est la seule trace qu'aurait une
# suppression de table, jamais mesuree.
#
# La preuve se cherche DANS LE BLOC du drapeau (sa ligne, et le SQL qui la suit jusqu'au
# bloc suivant). Jugee sur tout le fichier, elle laissait un retrait nu sur une table
# « tenu » par le retrait lisible d'une autre (mesure).
FAMILLES_STRUCTURE = [
    ("ifCreateTable", ("create_table",), "creation de table"),
    ("ifCreateFile", ("create_table", "create_index", "rebuild", "alter_column"),
     "creation d'objets de la table (table ou index)"),
    ("ifAlterTable", ("alter_table",), "modification de table"),
    ("ifAlterTableDropColumn", ("drop_column",), "retrait de colonne"),
    ("ifCreateIndex", ("create_index",), "creation d'index"),
    ("ifDropIndex", ("drop_index",), "retrait d'index"),
    ("ifDropFile", ("drop_table", "drop_index"),
     "suppression d'objets de la table (table ou index)"),
    ("ifMoveTable", ("move_table",), "renommage / deplacement de table"),
]


def extract_flags(content):
    """Rend {drapeaux_actifs: {nom: True}, tables_declarees: [...]}.

    Les drapeaux precedent chaque bloc, en commentaire dans le `.sql` et en clair
    dans le `.log`. `<ifTableName>X` nomme la table du bloc.
    """
    actifs = {}
    tables = []
    for nom, valeur in DRAPEAU.findall(content or ""):
        # Le DERNIER drapeau d'une ligne porte la fin de commentaire : `<ifX>1 */`.
        # Sans ce nettoyage il se lit `1 */` et n'est jamais vu actif -- un
        # `<ifAlterTableDropColumn>1` place en fin de ligne passerait inapercu.
        valeur = valeur.replace("*/", "").strip()
        if nom == "ifTableName":
            if valeur and valeur not in tables:
                tables.append(valeur)
            continue
        if valeur == "1":
            actifs[nom] = True
    return {"drapeaux_actifs": sorted(actifs), "tables_declarees": tables}


# Toute balise, pas seulement `<if...>` : le NOM de la colonne vit dans `<champ>`,
# que le motif DRAPEAU ne voit pas.
BALISE = re.compile(r'<([A-Za-z]+)>([^<\r\n]*)')


def extract_changes_from_flags(content, T, vu):
    """Le delta porte par les DRAPEAUX -- la forme reelle du script d'audit xwin7.

    Mesure sur les 8 scripts reels que garde la suite de tests : 7 ne contiennent
    aucune instruction SQL (le 8e, une recopie echouee, porte le SQL de la recopie).
    Chaque bloc tient sur UNE ligne et porte tout le detail :

        <ifAlterTable>1<ifTableName>T<ifAlterTableAddColumn>1<champ>COL,type,long,dec

    Un seul `<champ>` porte TOUTES les colonnes de l'action, separees par `;` -- mesure
    sur un ajout de deux colonnes : `<champ>COLA,3,20,0;COLB,3,10,0`.

    Une modification de colonne (mesure sur une reduction de longueur) tient en trois
    blocs, et aucun ne nomme la colonne :

        <ifAlterTable>1<ifTableName>T<ifAlterColumn>1      colonne(s) modifiee(s)
        <ifGarnissage>1<ifTableName>T                        table reconstruite
        <ifCreateIndex>1<ifTableName>T<ifInsertIndexTable>1  ses index recrees

    Un drapeau peut preceder `<ifTableName>` sur sa ligne : les faits d'une ligne se
    rattachent a sa table une fois TOUTE la ligne lue -- `<champ>` compris : un
    `<champ>` lu avant la table ou l'action attend la fin de la ligne (il etait perdu,
    et un retrait sortait `incoherent` sans nommer sa colonne).

    On lit les balises dans l'ordre, ligne par ligne (un bloc = une ligne, l'etat ne
    deborde jamais sur le bloc suivant) : `<ifTableName>` fixe la table,
    `<ifAlterTableAddColumn>1` / `<ifAlterTableDropColumn>1` fixent l'action, et
    chaque `<champ>` qui suit est une colonne de cette action.

    **Un bloc ne vaut preuve que s'il nomme une table ET une colonne.** Un drapeau nu
    (`<ifAlterTable>1` sans `<champ>`) n'apporte rien : le controle de coherence doit
    alors continuer de le signaler.
    """
    def ranger_colonnes(table, action, valeur):
        cle = "add_columns" if action == "add" else "drop_columns"
        for entree in valeur.split(";"):
            colonne = entree.split(",")[0].strip()
            if not colonne:
                continue
            if colonne not in T(table)[cle]:
                T(table)[cle].append(colonne)
            vu("alter_table")
            if action == "drop":
                vu("drop_column")

    for ligne in (content or "").splitlines():
        if "<if" not in ligne:
            continue
        table = None
        action = None
        cree = False
        cree_index = supprime_index = insere_index = False
        modifie_colonne = garnissage = False
        noms_index = []
        en_attente = []          # `<champ>` lus avant la table ou l'action de la ligne
        for nom, valeur in BALISE.findall(ligne):
            valeur = valeur.replace("*/", "").strip()
            if nom == "ifTableName":
                table = valeur or None
            elif nom == "ifAlterTableAddColumn":
                action = "add" if valeur == "1" else (None if action == "add" else action)
            elif nom == "ifAlterTableDropColumn":
                action = "drop" if valeur == "1" else (None if action == "drop" else action)
            elif nom == "ifCreateTable" and valeur == "1":
                cree = True
            elif nom == "ifCreateIndex" and valeur == "1":
                cree_index = True
            elif nom == "ifDropIndex" and valeur == "1":
                supprime_index = True
            elif nom == "ifInsertIndexTable" and valeur == "1":
                insere_index = True
            elif nom == "ifAlterColumn" and valeur == "1":
                modifie_colonne = True
            elif nom == "ifGarnissage" and valeur == "1":
                garnissage = True
            elif nom == "ifIndexName" and valeur:
                # `*` = tous les index de la table : mesure sur l'artefact reel.
                noms_index.append(valeur)
            elif nom == "champ":
                if table and action:
                    ranger_colonnes(table, action, valeur)
                else:
                    en_attente.append(valeur)
        if not table:
            continue
        if action:
            for valeur in en_attente:
                ranger_colonnes(table, action, valeur)
        # Une creation de table se prouve par son nom : le bloc la nomme.
        if cree and not SUFFIXE_OLDCOLUMNS.match(table):
            T(table)["created"] = True
            vu("create_table")
        # Index : nommes (`<ifIndexName>`), ou tous ceux de la table quand elle est
        # reconstruite (`<ifInsertIndexTable>1`, aucun nom) -- lus alors comme `*`.
        # Un bloc qui cree ET retire est lu des deux cotes : le retrait reste visible.
        if insere_index and cree_index and not noms_index:
            noms_index = ["*"]
        for cle, actif in (("create_index", cree_index), ("drop_index", supprime_index)):
            if not actif:
                continue
            for n in noms_index:
                if n not in T(table)[cle]:
                    T(table)[cle].append(n)
                vu(cle)
        if modifie_colonne:
            T(table)["alter_column"] = True
            vu("alter_table")
            vu("alter_column")
        if garnissage:
            T(table)["rebuilt"] = True
            vu("rebuild")


def extract_sql_errors(content):
    """Les erreurs SQL que le journal ODBC a ecrites -- et que la synchro a sautees.

    Forme mesuree (journal `DhOdbcConfigSql.log`) :

        *** ExecuteOdbc _ERREUR SQLExecDirect
        *** _ERREUR 22001                      <- SQLSTATE
        *** _ERREUR [Microsoft]...tronquees.   <- message
        *** _ERREUR 8152                       <- code natif SQL Server

    La table est celle du BLOC ou l'erreur survient : la ligne de drapeaux qui le
    precede, avec son `<ifTableName>` -- ou aucune table quand ce bloc n'en nomme pas
    (bloc ERASE). Une erreur suivie de `Validation transaction` a ete VALIDEE malgre
    tout : mesure, c'est ce qui a vide la table dont la recopie avait echoue.

    Au-dela de la forme mesuree (une transaction, un diagnostic), trois regles ecrites
    par prudence : une erreur n'est dite validee que par la validation de SA transaction
    (celle qu'un `Debut transaction` a ouverte) ; un diagnostic tient en trois lignes
    (SQLSTATE, message, code natif) et une erreur peut en porter plusieurs -- la
    premiere fait l'erreur, toutes sont rendues dans `diagnostics` ; une ligne vide ne
    ferme pas une erreur.
    """
    erreurs = []
    ouvertes = []            # les erreurs de la transaction en cours
    table = None
    courante = None

    def nouvelle():
        e = {"table": table, "sqlstate": None, "code": None, "message": None,
             "transaction_validee": False, "diagnostics": []}
        erreurs.append(e)
        ouvertes.append(e)
        return e

    def ranger(erreur, valeur):
        diags = erreur["diagnostics"]
        if not diags or diags[-1]["code"] is not None:
            diags.append({"sqlstate": None, "message": None, "code": None})
        d = diags[-1]
        if d["sqlstate"] is None and d["message"] is None and SQLSTATE.match(valeur):
            d["sqlstate"] = valeur
        elif valeur.isdigit() and (d["sqlstate"] or d["message"]):
            d["code"] = valeur
        else:
            d["message"] = valeur if d["message"] is None else d["message"] + " " + valeur
        premier = diags[0]
        for cle in ("sqlstate", "message", "code"):
            erreur[cle] = premier[cle]

    for ligne in (content or "").splitlines():
        if "<if" in ligne:
            m = re.search(r"<ifTableName>([^<\r\n]*)", ligne)
            table = (m.group(1).replace("*/", "").strip() if m else "") or None
        s = ligne.strip()
        if not s:
            continue
        if s.startswith("*** ExecuteOdbc _ERREUR"):
            courante = nouvelle()
            continue
        if s.startswith("*** _ERREUR "):
            if courante is None:
                courante = nouvelle()
            ranger(courante, s[len("*** _ERREUR "):].strip())
            continue
        courante = None
        if s == "Debut transaction":
            ouvertes = []
        elif s == "Validation transaction":
            for e in ouvertes:
                e["transaction_validee"] = True
            ouvertes = []
    return erreurs


SQLSTATE = re.compile(r"^[0-9A-Z]{5}$")


def _bracket_idents(text):
    """Extrait les identifiants entre crochets [Nom] (colonnes, tables SQL Server).

    `[dbo]` est un schema, jamais une colonne : il est ecarte.
    """
    return [x for x in re.findall(r'\[(\w+)\]', text) if x.lower() != "dbo"]


SUFFIXE_OLDCOLUMNS = re.compile(r'(?i)^(.+)_oldcolumns$')
SUFFIXE_OLD = re.compile(r'(?i)^(.+?)_old\d*$')

# Une instruction commence par l'un de ces mots, et finit au debut de la suivante, a un
# `GO`, a une ligne `***` du journal, a un commentaire ou a un `;`. Decoupe par BLOC, un
# journal sans separateur n'etait qu'un bloc : la premiere instruction avalait tous les
# identifiants jusqu'a la fin du fichier (un DROP COLUMN lu comme un AJOUT, mesure).
DEBUT_INSTRUCTION = re.compile(
    r"(?i)\b(?:ALTER\s+TABLE|CREATE\s+(?:UNIQUE\s+)?(?:(?:NON)?CLUSTERED\s+)?INDEX"
    r"|CREATE\s+TABLE|CREATE\s+PROCEDURE|CREATE\s+FUNCTION|DROP\s+TABLE|DROP\s+INDEX"
    r"|DROP\s+PROCEDURE|(?:EXEC(?:UTE)?\s+)?sp_rename|INSERT\s+INTO)\b")
FIN_INSTRUCTION = re.compile(r"(?im)^\s*GO\s*$|^\s*\*\*\*|/\*|;")


def instructions(content):
    """Les instructions SQL du fichier, chacune bornee a elle-meme."""
    debuts = [m.start() for m in DEBUT_INSTRUCTION.finditer(content or "")]
    for i, debut in enumerate(debuts):
        suivante = debuts[i + 1] if i + 1 < len(debuts) else len(content)
        # Chercher la fin APRES le mot d'ouverture : `/*` ou `;` qui le precederaient
        # ne comptent pas.
        fin = FIN_INSTRUCTION.search(content, debut + 1, suivante)
        yield content[debut:fin.start() if fin else suivante]


def _nom_sql(brut):
    """`N'SOC'`, `'dbo.SOC'`, `'[dbo].[SOC]'`, `[SOC]` -> `SOC`."""
    nom = brut.strip()
    if nom[:1] in "Nn" and nom[1:2] == "'":
        nom = nom[1:]
    nom = nom.strip("'").strip()
    return nom.split(".")[-1].strip("[]").strip()


RENOMMAGE = re.compile(
    r"(?i)\bsp_rename\s+(N?'[^']*'|\[[^\]]*\])\s*,\s*(N?'[^']*'|\[[^\]]*\])")


def extract_changes(content, lire_erreurs=True):
    """Extrait le DELTA de schema d'un rapport/script de synchro SQL.

    Deux sources, lues toutes les deux : les instructions DDL quand il y en a, et les
    DRAPEAUX -- la forme reelle du script d'audit xwin7, qui ne porte d'ordinaire aucun
    SQL (cf. `extract_changes_from_flags`). Le rapport decrit
    un vrai delta (ALTER TABLE ADD/DROP COLUMN, CREATE/DROP INDEX), pas un
    DROP+CREATE en bloc (sauf table neuve).

    Ce qui est ECARTE : `INSERT INTO`, `sp_addextendedproperty`, drop-constraint
    dynamique. Les procedures `ERASE_*` sont listees a part (regenerees a chaque
    synchro). Une table `<TABLE>_oldcolumns` n'est PAS ecartee : elle est rattachee
    a sa table d'origine avec les colonnes qu'elle sauvegarde -- c'est le signal
    d'une perte de colonnes.

    Returns:
        dict {tables_modified, tables[], procedures{created,dropped}, functions[],
              preuves{}}
    """
    blocks = list(instructions(content))

    tables = {}
    procedures = {"created": [], "dropped": []}
    functions = []
    preuves = {}

    def vu(preuve):
        preuves[preuve] = preuves.get(preuve, 0) + 1

    def T(name):
        return tables.setdefault(name, {
            "table": name, "created": False, "dropped": False, "renamed_old": None,
            "add_columns": [], "drop_columns": [],
            "create_index": [], "drop_index": [],
            "alter_column": False, "rebuilt": False,
            "oldcolumns": None,
        })

    for blk in blocks:
        m = re.search(r'(?i)ALTER\s+TABLE\s+\[dbo\]\.\[(\w+)\]\s+ADD\b', blk)
        if m:
            tname = m.group(1)
            cols = [c for c in _bracket_idents(blk[m.end():]) if c.lower() != tname.lower()]
            for c in cols:
                if c not in T(tname)["add_columns"]:
                    T(tname)["add_columns"].append(c)
            vu("alter_table")
            continue
        m = re.search(r'(?i)ALTER\s+TABLE\s+\[dbo\]\.\[(\w+)\]\s+DROP\s+COLUMN\b', blk)
        if m:
            tname = m.group(1)
            cols = [c for c in _bracket_idents(blk[m.end():]) if c.lower() != tname.lower()]
            for c in cols:
                if c not in T(tname)["drop_columns"]:
                    T(tname)["drop_columns"].append(c)
            vu("alter_table")
            vu("drop_column")
            continue
        m = re.search(r'(?i)DROP\s+INDEX\s+\[(\w+)\]\s+ON\s+\[dbo\]\.\[(\w+)\]', blk)
        if m:
            T(m.group(2))["drop_index"].append(m.group(1))
            vu("drop_index")
            continue
        m = re.search(
            r'(?i)CREATE\s+(?:UNIQUE\s+)?(?:NON)?CLUSTERED?\s+INDEX\s+\[(\w+)\]\s+ON\s+\[dbo\]\.\[(\w+)\]',
            blk,
        )
        if m:
            T(m.group(2))["create_index"].append(m.group(1))
            vu("create_index")
            continue
        mc = re.search(r'(?i)CREATE\s+TABLE\s+\[dbo\]\.\[(\w+)\]', blk)
        if mc:
            tn = mc.group(1)
            sauvegarde = SUFFIXE_OLDCOLUMNS.match(tn)
            if sauvegarde:
                # PAS du bruit : cette table porte les colonnes que la table
                # d'origine est en train de perdre.
                origine = sauvegarde.group(1)
                cols = [c for c in _bracket_idents(blk[mc.end():])
                        if c.lower() != tn.lower()
                        and c.lower() != "%s_id" % origine.lower()]
                T(origine)["oldcolumns"] = {"table": tn, "colonnes": cols}
                vu("oldcolumns")
                # Reste une preuve de `CREATE TABLE` : le controle de coherence
                # demande si le FICHIER porte du DDL, pas quelle table il vise.
                # Sans ca, un bloc `<ifCreateTable>1` sur la sauvegarde declencherait
                # une incoherence qui n'en est pas une.
                vu("create_table")
            else:
                T(tn)["created"] = True
                vu("create_table")
                renomme = SUFFIXE_OLD.match(tn)
                if renomme:
                    T(tn)["renamed_old"] = renomme.group(1)
                    vu("move_table")
            continue
        md = re.search(r'(?i)DROP\s+TABLE\s+\[dbo\]\.\[(\w+)\]', blk)
        if md:
            tn = md.group(1)
            if not SUFFIXE_OLDCOLUMNS.match(tn):
                T(tn)["dropped"] = True
                vu("drop_table")
            continue
        m = RENOMMAGE.search(blk)
        if m:
            # Un seul sens pour `origine`, celui d'un `CREATE TABLE <T>_old` : la table
            # porte le NOUVEAU nom, `origine` l'ancien. Le schema, les crochets et le `N`
            # d'un litteral Unicode ne cachent plus le renommage (formes generees usuelles).
            ancien, nouveau = _nom_sql(m.group(1)), _nom_sql(m.group(2))
            if ancien and nouveau:
                T(nouveau)["renamed_old"] = ancien
                vu("move_table")
            continue
        m = re.search(r'(?i)\bCREATE\s+PROCEDURE\s+\[dbo\]\.\[(\w+)\]', blk)
        if m:
            procedures["created"].append(m.group(1))
            continue
        m = re.search(r'(?i)\bDROP\s+PROCEDURE\s+\[dbo\]\.\[(\w+)\]', blk)
        if m:
            procedures["dropped"].append(m.group(1))
            continue
        m = re.search(r'(?i)\bCREATE\s+FUNCTION\s+\[dbo\]\.\[(\w+)\]', blk)
        if m:
            functions.append(m.group(1))
            continue

    # Les drapeaux : la seule source dans le script d'audit reel, qui ne porte aucun SQL.
    extract_changes_from_flags(content, T, vu)

    # Une table sans aucun delta reel (created/dropped False + listes vides) est ecartee
    def has_change(t):
        return (t["created"] or t["dropped"] or t["renamed_old"] or t["oldcolumns"]
                or t["add_columns"] or t["drop_columns"]
                or t["create_index"] or t["drop_index"]
                or t["alter_column"] or t["rebuilt"])

    table_list = sorted((t for t in tables.values() if has_change(t)), key=lambda t: t["table"])
    return {
        "tables_modified": len(table_list),
        "tables": table_list,
        "erreurs_sql": extract_sql_errors(content) if lire_erreurs else [],
        "procedures": {
            "created": sorted(set(procedures["created"])),
            "dropped": sorted(set(procedures["dropped"])),
        },
        "functions": sorted(set(functions)),
        "preuves": preuves,
    }


# ----------------------------------------------------------------------------------
# Qualification du delta : destructif ? drapeaux tenus ?
# ----------------------------------------------------------------------------------
def qualifier_destructif(changes):
    """Ce qui detruit de la donnee ou de la structure et exige une revue nommee."""
    faits = {
        "drop_columns": [],
        "drop_index": [],
        "tables_supprimees": [],
        "tables_renommees": [],
        "sauvegardes_oldcolumns": [],
        "colonnes_modifiees": [],
        "tables_reconstruites": [],
        "erreurs_sql": list(changes.get("erreurs_sql", [])),
    }
    for t in changes["tables"]:
        if t["drop_columns"]:
            faits["drop_columns"].append({"table": t["table"],
                                          "colonnes": t["drop_columns"]})
        if t["drop_index"]:
            faits["drop_index"].append({"table": t["table"], "index": t["drop_index"]})
        if t["dropped"]:
            faits["tables_supprimees"].append(t["table"])
        if t["alter_column"]:
            # Le script ne dit ni quelle colonne ni dans quel sens : une reduction peut
            # tronquer, un elargissement non -- il faut la base pour trancher.
            faits["colonnes_modifiees"].append({"table": t["table"],
                                                "table_reconstruite": t["rebuilt"]})
        if t["rebuilt"]:
            # La reconstruction elle-meme : renommage en `_old`, recreation, recopie des
            # lignes. Mesure : c'est la RECOPIE qui a vide la table quand une valeur ne
            # tenait plus. Seule (sans colonne modifiee), elle rendait `ok`.
            faits["tables_reconstruites"].append(t["table"])
        if t["renamed_old"]:
            faits["tables_renommees"].append({"table": t["table"],
                                              "origine": t["renamed_old"]})
        if t["oldcolumns"]:
            faits["sauvegardes_oldcolumns"].append({
                "table": t["table"],
                "sauvegarde": t["oldcolumns"]["table"],
                "colonnes": t["oldcolumns"]["colonnes"],
            })
    faits["bloquant"] = any(faits[k] for k in (
        "drop_columns", "drop_index", "tables_supprimees", "tables_renommees",
        "sauvegardes_oldcolumns", "colonnes_modifiees", "tables_reconstruites",
        "erreurs_sql"))
    return faits


def blocs_de_drapeaux(content):
    """Les blocs du fichier : chacun commence a une ligne de drapeaux `<if...>` et va
    jusqu'a la suivante -- la ligne elle-meme, et le SQL qui la suit dans le script.

    Rend [(table_du_bloc_ou_None, drapeaux_actifs, texte_du_bloc)].
    """
    lignes = (content or "").splitlines(True)
    debuts = [i for i, l in enumerate(lignes) if DRAPEAU.search(l)]
    blocs = []
    for n, i in enumerate(debuts):
        j = debuts[n + 1] if n + 1 < len(debuts) else len(lignes)
        tete = lignes[i]
        actifs, table = set(), None
        for nom, valeur in DRAPEAU.findall(tete):
            valeur = valeur.replace("*/", "").strip()
            if nom == "ifTableName":
                table = valeur or table
            elif valeur == "1":
                actifs.add(nom)
        blocs.append((table, actifs, "".join(lignes[i:j])))
    return blocs


def qualifier_coherence(changes, flags, content=None):
    """Confronte les drapeaux d'en-tete a ce que le fichier porte, BLOC PAR BLOC.

    Le defaut qu'on ferme ici : sur un artefact ou les drapeaux declarent une table
    creee, `tables_modified` valait 0 et le mode sortait 0 en silence. Le DDL n'etait
    pas dans le fichier -- mais le silence, lui, faisait conclure « rien n'a change ».

    Et le second : la preuve d'un drapeau se cherchait dans TOUT le fichier. Un retrait
    nu sur CLI etait « tenu » par le retrait lisible d'ART, et un `<ifDropFile>1` seul
    -- la seule trace qu'aurait une suppression de table -- par l'index retire d'une
    autre table. La preuve se cherche desormais dans le bloc du drapeau, et
    l'avertissement nomme la table de ce bloc.
    """
    avertissements = []
    preuves = changes.get("preuves", {})
    actifs = set(flags["drapeaux_actifs"])
    attendues = set()
    for drapeau, preuves_attendues, libelle in FAMILLES_STRUCTURE:
        if drapeau in actifs:
            attendues.update(preuves_attendues)

    # Le delta couvre TOUT le fichier. Sur les journaux mesures, un journal = une synchro
    # (un seul bloc `*** Serveur`, date de la derniere synchro : mesure indirecte, un
    # cumul n'a jamais ete observe -- deux synchros de suite n'ont pas ete jouees). S'il
    # en portait plusieurs, ce que le delta dit ne serait pas « cette synchro ».
    connexions = [m for m in (CONNEXION.match(l) for l in (content or "").splitlines()) if m]
    if len(connexions) > 1:
        avertissements.append({
            "drapeau": None,
            "table": None,
            "attendu": "un journal, une synchro",
            "message": "Ce fichier porte %d chaines de connexion `*** Serveur` : il cumule "
                       "plusieurs synchros. Le delta ci-dessous couvre TOUT le fichier, pas "
                       "seulement la derniere -- ne pas le presenter comme celui d'une seule "
                       "synchro. (Un journal = une synchro sur les journaux mesures ; un "
                       "cumul n'a pas ete observe.)" % len(connexions),
        })

    for table, actifs_bloc, texte in blocs_de_drapeaux(content or ""):
        preuves_bloc = None
        for drapeau, preuves_attendues, libelle in FAMILLES_STRUCTURE:
            if drapeau not in actifs_bloc:
                continue
            if preuves_bloc is None:
                preuves_bloc = extract_changes(texte, lire_erreurs=False)["preuves"]
            if any(preuves_bloc.get(p) for p in preuves_attendues):
                continue
            avertissements.append({
                "drapeau": drapeau,
                "table": table,
                "attendu": libelle,
                "message": "Le drapeau `%s` (%s) est actif sur %s, mais rien dans son "
                           "bloc ne le porte : ni table ni objet nomme, ni instruction "
                           "SQL."
                           % (drapeau, libelle,
                              ("la table %s" % table) if table else "un bloc sans table"),
            })

    rien_de_lisible = attendues and not preuves
    if rien_de_lisible:
        avertissements.append({
            "drapeau": None,
            "attendu": "au moins un fait lisible",
            "message": "Ce fichier ne porte rien de lisible -- ni table ou objet nomme "
                       "par ses drapeaux, ni instruction SQL -- alors que ses drapeaux "
                       "declarent du travail de schema%s. `tables_modified: 0` ne veut "
                       "donc pas dire « rien n'a change ». Confronter a la base avec "
                       "`verify_synchro.py`."
                       % (" sur " + ", ".join(flags["tables_declarees"])
                          if flags["tables_declarees"] else ""),
        })

    return {
        "ok": not avertissements,
        "drapeaux_actifs": flags["drapeaux_actifs"],
        "tables_declarees": flags["tables_declarees"],
        "preuves_ddl": preuves,
        "avertissements": avertissements,
    }


# Un rapport absent ou vide ne dit RIEN de la synchro -- ni qu'elle a echoue, ni qu'elle
# a reussi. Mesure : un essai avec le chemin de `-output` nu n'a ecrit aucun fichier,
# et le rapport est reste vide quand le processus n'a pas
# rendu la main apres une erreur SQL.
SANS_RAPPORT = ("Un rapport absent ou vide ne dit RIEN de la synchro : -output peut ne "
                "rien ecrire. Ne rien conclure. Lire le journal : parse_synchro.py --path "
                "<DivaltoLog>/DhOdbcConfigSql.log --changes, puis verifier en base : "
                "verify_synchro.py.")

# Ce qui fait reconnaitre un journal ou un script d'audit de synchro.
DDL_RECONNU = re.compile(
    r"(?i)\b(?:ALTER\s+TABLE|CREATE\s+(?:UNIQUE\s+)?(?:(?:NON)?CLUSTERED\s+)?INDEX"
    r"|CREATE\s+TABLE|DROP\s+TABLE|DROP\s+INDEX|sp_rename)\b")


MARQUEUR_RAPPORT = re.compile(r'\[TOTAL_ERRORS\]\d+')


def est_audit(content):
    """Le fichier est-il un journal ou un script d'audit de synchro ?

    Oui s'il porte un drapeau `<if...>` (tous les scripts et journaux mesures en ont :
    `<ifBeginTransaction>` en tete) ou une chaine de connexion `*** Serveur` (tete de
    journal). Oui aussi s'il porte une instruction DDL -- SAUF s'il porte le marqueur
    `[TOTAL_ERRORS]N` sans aucun de ces deux signes : c'est un rapport `-output`, qui cite
    du DDL dans un message d'erreur sans en avoir appliqué. Un fichier vide, ou dont
    l'encodage cache ses balises, n'en porte aucun.
    """
    texte = content or ""
    if DRAPEAU.search(texte) or any(CONNEXION.match(l) for l in texte.splitlines()):
        return True
    if MARQUEUR_RAPPORT.search(texte):
        return False
    return bool(DDL_RECONNU.search(texte))


def parse_report(file_path):
    """Parse un rapport de synchronisation complet.

    Args:
        file_path: chemin du fichier rapport

    Returns:
        dict: resultat structure
    """
    try:
        content = lire_fichier(file_path)
    except FileNotFoundError:
        return {"error": "Fichier introuvable : %s. %s" % (file_path, SANS_RAPPORT)}
    except Exception as e:
        return {"error": f"Erreur lecture : {e}"}

    lines = content.split("\n")

    # Chercher le marqueur [TOTAL_ERRORS]
    total_errors = parse_total_errors(lines)

    if total_errors is None:
        return {
            "error": "Marqueur [TOTAL_ERRORS] introuvable dans le rapport. "
                     "Verifier que le rapport est un fichier synchroauto xwin7. "
                     + SANS_RAPPORT
        }

    # Extraire les erreurs
    errors = extract_errors(lines) if total_errors > 0 else []

    return {
        "file": file_path,
        "success": total_errors == 0,
        "total_errors": total_errors,
        "errors": errors,
        "note": "`[TOTAL_ERRORS]0` atteste que la synchro s'est DEROULEE, PAS qu'elle "
                "a porte sur la base voulue : le `.dhpt` ne porte aucune information "
                "de base, c'est l'environnement Harmony actif au moment de l'appel "
                "qui la designe. Confirmer la base avec `verify_synchro.py`.",
    }


def verifier_base_attendue(database, attendue):
    """Confronte la base que le journal designe a celle que l'on VISAIT.

    `[TOTAL_ERRORS]0` atteste que la synchro s'est deroulee, pas qu'elle a porte sur la bonne
    base : sans `-select_environment`, elle porte sur l'environnement Harmony actif, et rien
    ne le dit. Une base que le journal ne nomme pas n'est PAS une base conforme : elle rend
    `non verifiable`, jamais un accord.
    """
    attendue = attendue.strip()
    lue = (database or {}).get("nom")
    res = {"attendue": attendue, "lue": lue}
    if not lue:
        res["verdict"] = "non verifiable"
        res["message"] = ("Le journal ne dit pas quelle base il a visee : rien ne prouve que la "
                          "synchro a porte sur %s. Verifier en base avec `verify_synchro.py`."
                          % attendue)
    elif lue.lower() == attendue.lower():
        res["verdict"] = "conforme"
        res["message"] = "La base que designe le journal est celle qu'on visait (%s)." % lue
        autres = [b for b in (database or {}).get("bases_lues", []) if b.lower() != attendue.lower()]
        if autres:
            res["note"] = ("Ce journal porte aussi d'autres connexions (%s) : s'il cumule "
                           "plusieurs synchros, celle qu'on lit est la derniere."
                           % ", ".join(autres))
    else:
        res["verdict"] = "ecart"
        res["message"] = ("La synchro a porte sur la base %s, pas sur %s : l'environnement "
                          "Harmony actif n'etait pas celui du dossier vise, et ce journal ne "
                          "montre aucune modification de %s. Ne pas conclure a un echec du "
                          "dictionnaire ; relancer apres `-select_environment` sur le bon "
                          "environnement." % (lue, attendue, attendue))
    return res


def main():
    parser = argparse.ArgumentParser(
        description="Parse un rapport de synchronisation SQL xwin7 synchroauto"
    )
    parser.add_argument(
        "--path", required=True,
        help="Chemin du fichier rapport de synchronisation"
    )
    parser.add_argument(
        "--changes", action="store_true",
        help="Extrait le DELTA de schema (ALTER ADD/DROP COLUMN, index, tables/procs/fonctions) "
             "groupe par table, et le QUALIFIE : un delta destructif (DROP COLUMN, DROP INDEX, "
             "table supprimee, renommee ou reconstruite, sauvegarde `_oldcolumns`, colonne "
             "modifiee, erreur SQL du journal) sort en 1 et exige une revue nommee avant "
             "d'enchainer quoi que ce soit. "
             "Lit le journal DhOdbcConfigSql.log (seul a porter la base visee et les erreurs "
             "SQL) ou le script DhOdbcConfigSqlScript.sql. Un fichier qui n'est ni l'un ni "
             "l'autre (le rapport -output, un fichier vide) est refuse : exit 2."
    )
    parser.add_argument(
        "--base-attendue", metavar="NOM",
        help="Avec --changes : la base que la synchro DEVAIT viser (celle du dossier sur lequel "
             "on travaille). Un journal qui en designe une autre sort `bloquant` ; un journal "
             "qui ne nomme aucune base sort `incoherent` (rien ne prouve la cible). "
             "`[TOTAL_ERRORS]0` n'atteste pas la cible : sans `-select_environment`, la synchro "
             "porte sur l'environnement Harmony actif."
    )
    args = parser.parse_args()

    if args.base_attendue and not args.changes:
        print("Erreur : --base-attendue n'a de sens qu'avec --changes : le rapport -output ne "
              "nomme pas la base visee, il n'y aurait rien a confronter -- et laisser passer "
              "l'option donnerait l'assurance d'une verification qui n'a pas eu lieu. Passer le "
              "journal DhOdbcConfigSql.log avec --changes.", file=sys.stderr)
        sys.exit(2)

    if not os.path.exists(args.path):
        if args.changes:
            print("Erreur : fichier introuvable : %s. Rien n'est lu, rien n'est conclu : "
                  "verifier en base avec verify_synchro.py." % args.path, file=sys.stderr)
        else:
            print("Erreur : fichier introuvable : %s. %s" % (args.path, SANS_RAPPORT),
                  file=sys.stderr)
        sys.exit(2)

    # Mode --changes : delta de schema, autonome (ne requiert pas le marqueur [TOTAL_ERRORS])
    if args.changes:
        try:
            content = lire_fichier(args.path)
        except Exception as e:
            print(f"Erreur lecture : {e}", file=sys.stderr)
            sys.exit(2)
        if not est_audit(content):
            if MARQUEUR_RAPPORT.search(content):
                print("Ce fichier porte le marqueur [TOTAL_ERRORS] : c'est un rapport -output, "
                      "pas un journal ; le DDL qu'il cite dans un message n'a pas ete lu.",
                      file=sys.stderr)
            print("Erreur : %s n'est ni un journal ni un script d'audit de synchro : aucun "
                  "drapeau <if...>, aucune chaine de connexion *** Serveur, aucune "
                  "instruction DDL (un rapport -output ? un fichier vide ?). --changes n'en "
                  "peut rien dire -- ne pas conclure que rien n'a change. Passer le journal "
                  "DhOdbcConfigSql.log (repertoire DivaltoLog de l'installation), ou "
                  "verifier en base avec verify_synchro.py." % args.path, file=sys.stderr)
            sys.exit(2)
        changes = extract_changes(content)
        flags = extract_flags(content)
        destructif = qualifier_destructif(changes)
        coherence = qualifier_coherence(changes, flags, content)
        total_errors = parse_total_errors(content.split("\n"))  # inclus si present

        database = extract_database(content)
        base_attendue = (verifier_base_attendue(database, args.base_attendue)
                         if args.base_attendue else None)

        if destructif["bloquant"]:
            severite = "bloquant"
        elif base_attendue and base_attendue["verdict"] == "ecart":
            severite = "bloquant"
        elif not coherence["ok"]:
            severite = "incoherent"
        elif base_attendue and base_attendue["verdict"] == "non verifiable":
            severite = "incoherent"
        else:
            severite = "ok"

        out = {
            "file": args.path,
            "mode": "changes",
            "database": database,
            "changes": changes,
            "destructif": destructif,
            "coherence": coherence,
            "severite": severite,
        }
        if base_attendue:
            out["base_attendue"] = base_attendue
        if total_errors is not None:
            out["total_errors"] = total_errors
        json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
        print()
        sys.exit(0 if severite == "ok" else 1)

    result = parse_report(args.path)

    if "error" in result:
        print(f"Erreur : {result['error']}", file=sys.stderr)
        sys.exit(2)

    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    print()

    sys.exit(0 if result["success"] else 1)


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
