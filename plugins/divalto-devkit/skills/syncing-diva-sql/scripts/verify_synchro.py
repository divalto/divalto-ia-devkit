#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""verify_synchro -- la preuve EN BASE qu'une synchro a porte ce qu'on attendait.

Le rapport `synchroauto` rend `[TOTAL_ERRORS]0` des lors que le programme s'est
deroule. Il ne dit ni sur QUELLE base il a porte, ni ce qui existe reellement
apres coup. Ce script va le lire dans le catalogue SQL Server.

Six verifications :
  1. les colonnes attendues sont presentes, avec leur type ;
  2. les index attendus existent : nom, unicite, `type_desc`, ORDRE des colonnes ;
  3. une table `<TABLE>_oldcolumns` existe-t-elle -- c'est la sauvegarde que la
     synchro cree avant un `DROP COLUMN`, donc le signal d'une PERTE de colonnes ;
  4. le NOMBRE DE LIGNES de la table, lu dans le catalogue (`sys.partitions`) et
     confronte a `--lignes-avant` s'il est donne ;
  5. une table `<TABLE>_old` est-elle restee en base -- pour reconstruire une table,
     la synchro la renomme en `<TABLE>_old` et la supprime une fois les lignes
     recopiees. Mesure : quand la recopie echoue, la synchro valide quand meme, la
     table sort VIDE et ses lignes restent dans `<TABLE>_old`. Bloquante quand les
     faits portent cette cause (datee de cette synchro, table videe, lignes perdues) ;
     sinon une information -- une copie faite a la main n'est pas une recopie echouee ;
  6. avec `--dictionnaire`, les colonnes que la base porte et qu'AUCUN des dictionnaires
     fournis ne declare (#1034) ; et en information, ce que le 4e drapeau de `Flags=`
     dit des niveaux qui portent une colonne (champ sans colonne, groupe projete avec ses
     sous-champs). Sans `--table`, chaque table declaree et presente en base est confrontee
     au dictionnaire ; `--copie-deployee` confronte chaque dictionnaire a sa copie du
     repertoire de la base.

Posture d'acces -- reprise de `check_table_scope.py` (skill `querying-client-sql`)
et recopiee ici, car aucun script d'un skill n'appelle celui d'un autre :
  * authentification Windows UNIQUEMENT (`-E`). Aucun mot de passe n'est accepte
    sur la ligne de commande : il finirait dans l'historique du shell.
  * LECTURE SEULE par construction. Le script ne sait fabriquer que des `SELECT`
    sur les vues systeme, et `_refuser_si_ecriture` relit chaque requete avant
    de l'envoyer : une seule instruction, qui commence par `SELECT`, sans mot-cle
    d'ecriture hors des litteraux.

Entrent dans le texte SQL : `--table`, et les noms que le catalogue rend pour les
`<TABLE>_old` -- chacun seulement apres avoir ete valide comme identifiant
(`[A-Za-z_][A-Za-z0-9_]*`), par chaque fonction de lecture elle-meme. Les noms de
colonnes et d'index attendus ne sont JAMAIS envoyes au serveur : le script lit tout le
catalogue de la table et compare cote Python.

Usage :
    py verify_synchro.py --server <instance> --database <base> -E --table ART \\
        --expect "REF,DES:char(30)" --index "INDEX_A=DOS,REF,ARTIND"
    py verify_synchro.py --server <instance> --database <base> -E --table ART \\
        --dictionnaire <standard>.dhsd --dictionnaire <surcharge>u.dhsd
    py verify_synchro.py --server <instance> --database <base> -E \\
        --dictionnaire <standard>.dhsd --dictionnaire <surcharge>u.dhsd \\
        --copie-deployee <repertoire de la base>

Exit codes :
    0 = verification faite, aucune anomalie
    1 = verification faite, anomalies trouvees (erreur applicative)
    2 = la verification n'a pas pu se faire (arguments, sqlcmd, connexion)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

# Un identifiant SQL Server sans crochets ni guillemets. C'est la SEULE forme que
# le script accepte d'interpoler dans une requete. `\Z`, pas `$` : en Python, `$`
# accepte un saut de ligne final (`"ART\n"` passait).
IDENTIFIANT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,126}\Z")

# Tout ce qui n'a rien a faire dans une requete emise par ce script. Le compte
# utilise peut etre sysadmin : la lecture seule ne doit pas dependre des droits.
# La liste d'avant laissait passer `SELECT ... INTO` (qui cree une table), `KILL`,
# `DBCC`, `WAITFOR`... et ses alternatives `sp_` / `xp_` ne pouvaient jamais
# correspondre (`(?![\w])` apres le `_`) : elles sont ecrites `sp_\w+` / `xp_\w+`.
ECRITURE = re.compile(
    r"(?i)(?<![\w@])(insert|update|delete|merge|truncate|create|alter|drop|"
    r"grant|revoke|deny|exec|execute|backup|restore|shutdown|into|kill|dbcc|waitfor|"
    r"disable|enable|reconfigure|checkpoint|openrowset|opendatasource|openquery|"
    r"writetext|updatetext|receive|send|next\s+value\s+for|sp_\w+|xp_\w+)(?![\w])"
)
# Un litteral SQL, `''` compris.
LITTERAL = re.compile(r"'(?:[^']|'')*'")
# Un commentaire SQL. Il est cherche AVANT les litteraux : un `'` ouvert dans un
# commentaire faisait prendre `' */ ; DROP TABLE X /* '` pour un litteral, et effacait
# le `;` et le `DROP` (regression mesuree). Aucune requete de ce script n'a de
# commentaire : en porter un est en soi un refus.
COMMENTAIRE = re.compile(r"/\*|\*/|--")
# `SELECT` hors litteral. Le script n'emet aucune sous-requete : un second `SELECT`
# est une seconde instruction (T-SQL n'exige pas de `;` entre deux instructions, donc
# compter les `;` ne suffit pas).
MOT_SELECT = re.compile(r"(?i)(?<![\w])SELECT(?![\w])")

# Comparaison de noms independante de la collation de la base. Les bases Divalto
# mesurees sont en `Latin1_General_BIN`, donc SENSIBLES A LA CASSE : sans ce
# `COLLATE`, chercher `art` ne trouverait pas `ART`. Le `COLLATE` explicite
# desamorce en meme temps un eventuel conflit de collation (`Msg 451`) entre le
# catalogue et le litteral.
COLLATE = "COLLATE Latin1_General_CI_AS"

SEPARATEUR = "|"

# Delai de connexion de sqlcmd (`-l`, en secondes) : sans lui, un hote injoignable bloque
# jusqu'au timeout du systeme. La regle est celle de la joignabilite SQL du skill
# `understanding-integrator-workspace` (5 s en local, 15 s au plus a distance).
TIMEOUT_CONNEXION = 15


def _fail(msg: str) -> None:
    print("[ERREUR] " + msg, file=sys.stderr)
    sys.exit(2)


def _refuser_si_ecriture(requete: str) -> None:
    """Derniere barriere avant l'envoi : ce qui n'est pas UN SELECT ne part pas.

    Liste BLANCHE, dans cet ordre -- chaque regle dit ce qu'une requete de ce script
    est, pas ce qu'elle ne doit pas etre :

      1. elle commence par `SELECT` (apres l'eventuel `SET NOCOUNT ON;`) ;
      2. elle ne porte AUCUN commentaire (`/*`, `*/`, `--`) -- aucune requete d'ici n'en
         a, et un `'` ouvert dans un commentaire suffisait a cacher une instruction
         derriere un faux litteral ;
      3. un seul `SELECT` : le script n'emet aucune sous-requete, et T-SQL n'exige pas
         de `;` entre deux instructions ;
      4. aucun `;` hors des litteraux ;
      5. aucun mot-cle d'ecriture hors des litteraux (une table nommee `BACKUP` reste
         lisible).
    """
    corps = requete.replace("SET NOCOUNT ON;", "", 1).strip()
    if not corps.upper().startswith("SELECT"):
        _fail("Requete refusee (ne commence pas par SELECT) : %r" % requete[:120])
    trouve = COMMENTAIRE.search(corps)
    if trouve:
        _fail("Requete refusee (commentaire %r : aucune requete de ce script n'en porte) "
              ": %r" % (trouve.group(0), requete[:120]))
    hors_litteraux = LITTERAL.sub("''", corps)
    if len(MOT_SELECT.findall(hors_litteraux)) > 1:
        _fail("Requete refusee (plus d'un SELECT : ce script n'emet ni sous-requete ni "
              "seconde instruction) : %r" % requete[:120])
    if ";" in hors_litteraux:
        _fail("Requete refusee (plus d'une instruction) : %r" % requete[:120])
    trouve = ECRITURE.search(hors_litteraux)
    if trouve:
        _fail("Requete refusee (mot-cle d'ecriture %r) : %r"
              % (trouve.group(1), requete[:120]))


def _exiger_identifiant(nom: str) -> str:
    """Chaque fonction de lecture valide le nom qu'elle interpole -- pas seulement la CLI."""
    if not IDENTIFIANT.match(nom or ""):
        _fail("Nom de table invalide : %r. Attendu un identifiant SQL simple "
              "(lettres, chiffres, `_`)." % nom)
    return nom


def _run(server: str, database: str, requete: str, timeout: int = 60) -> list:
    """Execute une requete en LECTURE SEULE via sqlcmd et rend les lignes decoupees.

    Point d'injection des tests : une suite hors-base remplace cette fonction par
    une capture de sortie sqlcmd.
    """
    _refuser_si_ecriture(requete)
    cmd = ["sqlcmd", "-S", server, "-d", database, "-E", "-l", str(TIMEOUT_CONNEXION),
           "-h", "-1", "-W", "-s", SEPARATEUR, "-b", "-Q", requete]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
    except FileNotFoundError:
        _fail("sqlcmd introuvable dans le PATH. Installer les outils en ligne de "
              "commande SQL Server, ou lancer la verification depuis un poste qui "
              "les porte.")
    except subprocess.TimeoutExpired:
        _fail("Timeout de la requete (%d s) sur %s / %s." % (timeout, server, database))

    if proc.returncode != 0:
        _fail("sqlcmd a echoue (code %d) : %s"
              % (proc.returncode, (proc.stderr or proc.stdout or "").strip()))

    return decouper(proc.stdout or "")


def decouper(sortie: str) -> list:
    """Decoupe une sortie `sqlcmd -h -1 -W -s '|'` en liste de listes."""
    lignes = []
    for brute in (sortie or "").split("\n"):
        ligne = brute.rstrip("\r")
        if not ligne.strip():
            continue
        # sqlcmd ajoute parfois un pied de page ; aucune ligne de donnees ne
        # commence par une parenthese.
        if ligne.lstrip().startswith("("):
            continue
        lignes.append([c.strip() for c in ligne.split(SEPARATEUR)])
    return lignes


# ----------------------------------------------------------------------------------
# Types : comparer ce que le partenaire ecrit avec ce que le catalogue rend.
# ----------------------------------------------------------------------------------
TYPES_UNICODE = {"nchar", "nvarchar"}
TYPES_AVEC_LONGUEUR = {"char", "varchar", "nchar", "nvarchar", "binary", "varbinary"}
TYPES_AVEC_PRECISION = {"numeric", "decimal"}
# Les types dont `sys.columns.scale` porte la precision des fractions de seconde.
TYPES_AVEC_ECHELLE = {"datetime2", "time", "datetimeoffset"}


def type_canonique(nom: str, max_length, precision, scale) -> str:
    """Rend `char(30)`, `numeric(9,3)`, `datetime2(7)`, `int`... d'une ligne de sys.columns."""
    nom = (nom or "").lower()
    try:
        max_length = int(max_length)
        precision = int(precision)
        scale = int(scale)
    except (TypeError, ValueError):
        return nom
    if nom in TYPES_AVEC_LONGUEUR:
        if max_length == -1:
            return "%s(max)" % nom
        longueur = max_length // 2 if nom in TYPES_UNICODE else max_length
        return "%s(%d)" % (nom, longueur)
    if nom in TYPES_AVEC_PRECISION:
        return "%s(%d,%d)" % (nom, precision, scale)
    if nom in TYPES_AVEC_ECHELLE:
        return "%s(%d)" % (nom, scale)
    return nom


def _forme_longue(typ: str) -> str:
    """`numeric(5)` -> `numeric(5,0)` : c'est ainsi que SQL Server le tient.

    #630 ecrit `numeric(5)` -- la notation du ticket rendait un faux `type_divergent`.
    """
    m = re.match(r"^(numeric|decimal)\((\d+)\)$", typ)
    return "%s(%s,0)" % (m.group(1), m.group(2)) if m else typ


def type_compatible(attendu: str, observe: str) -> bool:
    """`char` accepte `char(30)` ; `char(30)` exige la longueur exacte."""
    attendu = (attendu or "").strip().lower().replace(" ", "")
    observe = (observe or "").strip().lower().replace(" ", "")
    if not attendu:
        return True
    if "(" not in attendu:
        return observe.split("(")[0] == attendu
    return _forme_longue(observe) == _forme_longue(attendu)


def separer_hors_parentheses(valeur: str) -> list:
    """Decoupe sur les virgules SAUF celles d'un `numeric(9,3)`."""
    morceaux, courant, profondeur = [], [], 0
    for car in valeur:
        if car == "(":
            profondeur += 1
        elif car == ")":
            profondeur = max(0, profondeur - 1)
        if car == "," and profondeur == 0:
            morceaux.append("".join(courant))
            courant = []
            continue
        courant.append(car)
    morceaux.append("".join(courant))
    return [m.strip() for m in morceaux if m.strip()]


def parser_expect(valeur: str) -> list:
    """`REF,DES:char(30)` -> [{colonne, type}] ; type vaut None si non precise."""
    attendus = []
    for element in separer_hors_parentheses(valeur or ""):
        if ":" in element:
            nom, _, typ = element.partition(":")
            attendus.append({"colonne": nom.strip(), "type": typ.strip() or None})
        else:
            attendus.append({"colonne": element, "type": None})
    return attendus


def parser_index(valeur: str) -> dict:
    """`[unique:]NOM=col1,col2` -> {nom, unique, colonnes}."""
    brut = (valeur or "").strip()
    unique = False
    if brut.lower().startswith("unique:"):
        unique = True
        brut = brut[len("unique:"):].strip()
    nom, sep, colonnes = brut.partition("=")
    if not sep or not nom.strip() or not colonnes.strip():
        _fail("Format --index invalide : %r. Attendu `[unique:]NOM=col1,col2`." % valeur)
    return {
        "nom": nom.strip(),
        "unique": unique,
        "colonnes": [c.strip() for c in colonnes.split(",") if c.strip()],
    }


# ----------------------------------------------------------------------------------
# Lecture du catalogue
# ----------------------------------------------------------------------------------
def lire_table(runner, table: str):
    _exiger_identifiant(table)
    lignes = runner(
        "SET NOCOUNT ON; SELECT t.name FROM sys.tables t "
        "WHERE t.name %s = '%s'" % (COLLATE, table)
    )
    return lignes[0][0] if lignes else None


def lire_colonnes(runner, table: str) -> list:
    _exiger_identifiant(table)
    lignes = runner(
        "SET NOCOUNT ON; SELECT c.name, ty.name, c.max_length, c.precision, "
        "c.scale, c.is_nullable FROM sys.columns c "
        "JOIN sys.types ty ON ty.user_type_id = c.user_type_id "
        "JOIN sys.tables t ON t.object_id = c.object_id "
        "WHERE t.name %s = '%s' ORDER BY c.column_id" % (COLLATE, table)
    )
    colonnes = []
    for l in lignes:
        if len(l) < 6:
            continue
        colonnes.append({
            "nom": l[0],
            "type": type_canonique(l[1], l[2], l[3], l[4]),
            "nullable": l[5] == "1",
        })
    return colonnes


def lire_index(runner, table: str) -> list:
    """Les index de la table, avec leur filtre et leur taux de remplissage.

    `has_filter` et `fill_factor` (#1014 ; ce que la synchro en fait, mesure : voir
    `observer_filtre_index`) : lus pour etre DITS. Une ligne sans ces deux colonnes (sortie d'une
    autre forme) les laisse a None -- non lus, donc non signales.
    """
    _exiger_identifiant(table)
    lignes = runner(
        "SET NOCOUNT ON; SELECT i.name, i.is_unique, i.type_desc, ic.key_ordinal, "
        "c.name, i.has_filter, i.fill_factor FROM sys.indexes i "
        "JOIN sys.tables t ON t.object_id = i.object_id "
        "JOIN sys.index_columns ic ON ic.object_id = i.object_id "
        "AND ic.index_id = i.index_id "
        "JOIN sys.columns c ON c.object_id = ic.object_id "
        "AND c.column_id = ic.column_id "
        "WHERE t.name %s = '%s' AND ic.is_included_column = 0 AND i.name IS NOT NULL "
        "ORDER BY i.index_id, ic.key_ordinal" % (COLLATE, table)
    )
    index = {}
    ordre = []
    for l in lignes:
        if len(l) < 5:
            continue
        nom = l[0]
        if nom not in index:
            index[nom] = {"nom": nom, "unique": l[1] == "1", "type_desc": l[2],
                          "colonnes": [],
                          "filtre": (l[5] == "1") if len(l) > 5 else None,
                          "fill_factor": _entier(l[6]) if len(l) > 6 else None}
            ordre.append(nom)
        index[nom]["colonnes"].append(l[4])
    return [index[n] for n in ordre]


def _entier(valeur):
    try:
        return int(valeur)
    except (TypeError, ValueError):
        return None


def lire_oldcolumns(runner, table: str) -> dict:
    _exiger_identifiant(table)
    nom_sauvegarde = "%s_oldcolumns" % table
    lignes = runner(
        "SET NOCOUNT ON; SELECT t.name, CONVERT(varchar(19), t.create_date, 126), "
        "c.name, ty.name FROM sys.tables t "
        "JOIN sys.columns c ON c.object_id = t.object_id "
        "JOIN sys.types ty ON ty.user_type_id = c.user_type_id "
        "WHERE t.name %s = '%s' ORDER BY c.column_id" % (COLLATE, nom_sauvegarde)
    )
    if not lignes:
        return {"table": nom_sauvegarde, "presente": False, "create_date": None,
                "colonnes": []}
    colonne_technique = "%s_id" % table.lower()
    colonnes = [l[2] for l in lignes
                if len(l) >= 3 and l[2].lower() != colonne_technique]
    return {
        "table": lignes[0][0],
        "presente": True,
        "create_date": lignes[0][1] if len(lignes[0]) > 1 else None,
        "colonnes": colonnes,
    }


def lire_lignes(runner, table: str):
    """Nombre de lignes que SQL Server tient pour la table, dans `sys.partitions`.

    Le CATALOGUE, pas la table : ce script ne lit que des vues systeme, et un
    `COUNT(*)` parcourrait en entier une table ERP de plusieurs millions de lignes.
    SQL Server documente ce nombre comme approximatif : la suite sur base reelle le
    confronte a un `COUNT(*)` exact. `table` doit etre un IDENTIFIANT valide.
    """
    if not IDENTIFIANT.match(table or ""):
        return None
    lignes = runner(
        "SET NOCOUNT ON; SELECT SUM(p.rows) FROM sys.partitions p "
        "JOIN sys.tables t ON t.object_id = p.object_id "
        "WHERE t.name %s = '%s' AND p.index_id IN (0, 1)" % (COLLATE, table)
    )
    try:
        return int(lignes[0][0])
    except (IndexError, ValueError, TypeError):
        return None


def lire_tables_old(runner, table: str) -> list:
    """Les `<TABLE>_old` restees en base, avec leur nombre de lignes.

    `modify_date`, pas `create_date` : un renommage garde la date de creation de la
    table d'origine. Mesure : `SOC_old` portait la `create_date` du `SOC` recree le
    matin meme, et la `modify_date` de l'instant du renommage.
    """
    _exiger_identifiant(table)
    motif = table.replace("_", "[_]")
    lignes = runner(
        "SET NOCOUNT ON; SELECT t.name, CONVERT(varchar(19), t.modify_date, 126) "
        "FROM sys.tables t WHERE t.name %s LIKE '%s[_]old%%'" % (COLLATE, motif)
    )
    nom_old = re.compile(r"(?i)^%s_old\d*$" % re.escape(table))
    trouvees = []
    for l in lignes:
        # `<TABLE>_oldcolumns` repond aussi au LIKE : elle a sa propre regle.
        if not l or not nom_old.match(l[0]):
            continue
        trouvees.append({
            "table": l[0],
            "modify_date": l[1] if len(l) > 1 else None,
            "lignes": lire_lignes(runner, l[0]),
        })
    return trouvees


# ----------------------------------------------------------------------------------
# Verifications
# ----------------------------------------------------------------------------------
INDICE_NOMODBC = ("La colonne SQL porte le nom du CHAMP du dictionnaire, pas son "
                  "`NomOdbc`. Une colonne absente sous le nom attendu peut exister "
                  "sous son nom de champ -- relire la zone [CHAMP] du .dhsd avant "
                  "de conclure a un echec de synchro.")


def verifier_colonnes(attendues: list, observees: list) -> list:
    """Anomalies de colonnes : absence, puis divergence de type."""
    anomalies = []
    par_nom = {c["nom"].lower(): c for c in observees}
    for attendue in attendues:
        trouvee = par_nom.get(attendue["colonne"].lower())
        if trouvee is None:
            anomalies.append({
                "anomalie": "colonne_absente",
                "objet": attendue["colonne"],
                "message": "Colonne %s absente de la table." % attendue["colonne"],
                "hint": INDICE_NOMODBC,
            })
            continue
        if attendue["type"] and not type_compatible(attendue["type"], trouvee["type"]):
            anomalies.append({
                "anomalie": "type_divergent",
                "objet": attendue["colonne"],
                "attendu": attendue["type"],
                "observe": trouvee["type"],
                "message": "Colonne %s de type %s, attendu %s."
                           % (attendue["colonne"], trouvee["type"], attendue["type"]),
            })
    return anomalies


def colonnes_attendues_index(table: str, colonnes: list) -> list:
    """Applique la regle observee : les colonnes de la cle, puis `<TABLE>_ID` en DERNIER.

    Si l'appelant a deja ecrit `<TABLE>_ID` en fin de liste, on ne le double pas.
    """
    technique = "%s_ID" % table.upper()
    attendues = list(colonnes)
    if not attendues or attendues[-1].upper() != technique:
        attendues.append(technique)
    return attendues


def verifier_index(table: str, attendus: list, observes: list) -> list:
    anomalies = []
    par_nom = {i["nom"].lower(): i for i in observes}
    for attendu in attendus:
        trouve = par_nom.get(attendu["nom"].lower())
        if trouve is None:
            anomalies.append({
                "anomalie": "index_absent",
                "objet": attendu["nom"],
                "message": "Index %s absent de la table %s." % (attendu["nom"], table),
            })
            continue
        if trouve["nom"] != attendu["nom"].upper():
            anomalies.append({
                "anomalie": "index_casse_divergente",
                "objet": attendu["nom"],
                "attendu": attendu["nom"].upper(),
                "observe": trouve["nom"],
                "message": "Index %s : nom SQL %s. Le nom SQL est le nom du "
                           "dictionnaire en MAJUSCULES."
                           % (attendu["nom"], trouve["nom"]),
            })
        if trouve["type_desc"].upper() != "NONCLUSTERED":
            anomalies.append({
                "anomalie": "index_type_divergent",
                "objet": trouve["nom"],
                "attendu": "NONCLUSTERED",
                "observe": trouve["type_desc"],
                "message": "Index %s de type %s : la synchro Divalto cree des index "
                           "NONCLUSTERED." % (trouve["nom"], trouve["type_desc"]),
            })
        if trouve["unique"] != attendu["unique"]:
            anomalies.append({
                "anomalie": "index_unicite_divergente",
                "objet": trouve["nom"],
                "attendu": "unique" if attendu["unique"] else "non unique",
                "observe": "unique" if trouve["unique"] else "non unique",
                "message": "Index %s : unicite %s, attendu %s."
                           % (trouve["nom"],
                              "unique" if trouve["unique"] else "non unique",
                              "unique" if attendu["unique"] else "non unique"),
            })
        cibles = colonnes_attendues_index(table, attendu["colonnes"])
        reelles = trouve["colonnes"]
        if [c.upper() for c in reelles] != [c.upper() for c in cibles]:
            anomalies.append({
                "anomalie": "index_ordre_divergent",
                "objet": trouve["nom"],
                "attendu": cibles,
                "observe": reelles,
                "message": "Index %s : colonnes %s, attendu %s (cle puis %s_ID en "
                           "DERNIERE position)."
                           % (trouve["nom"], ",".join(reelles), ",".join(cibles),
                              table.upper()),
            })
    return anomalies


def verifier_oldcolumns(table: str, sauvegarde: dict, depuis: str | None) -> tuple:
    """(anomalies, informations). Une `_oldcolumns` posterieure a `--since` est bloquante."""
    if not sauvegarde["presente"]:
        return [], []
    detail = ("La synchro cree `%s` juste avant un `ALTER TABLE DROP COLUMN` : "
              "cette table PORTE les colonnes que %s a perdues (%s)."
              % (sauvegarde["table"], table.upper(),
                 ", ".join(sauvegarde["colonnes"]) or "aucune colonne metier"))
    fait = {
        "objet": sauvegarde["table"],
        "colonnes_perdues": sauvegarde["colonnes"],
        "create_date": sauvegarde["create_date"],
        "message": detail,
    }
    if depuis and sauvegarde["create_date"] and sauvegarde["create_date"] >= depuis:
        return [dict(fait, anomalie="perte_colonnes")], []
    info = dict(fait)
    info["anomalie"] = "info_oldcolumns_anterieure"
    if depuis:
        info["message"] += (" Creee le %s, soit AVANT %s : elle ne vient donc pas de "
                            "la synchro qu'on verifie."
                            % (sauvegarde["create_date"], depuis))
    else:
        info["message"] += (" Sans --since, on ne peut pas dire si elle vient de la "
                            "synchro qu'on verifie : donner l'heure de lancement "
                            "pour trancher.")
    return [], [info]


def verifier_lignes(table: str, lignes, tables_old: list, lignes_avant,
                    depuis: str | None = None) -> tuple:
    """(anomalies, informations) sur le nombre de lignes et les `<TABLE>_old` restees.

    Une `<TABLE>_old` n'est BLOQUANTE que quand les faits portent la cause mesuree (une
    recopie echouee puis validee) : modifiee depuis `--since`, table videe, ou lignes
    perdues. Sinon c'est une information -- une copie faite a la main
    (`SELECT * INTO ART_OLD FROM ART`, geste courant) n'est pas une recopie echouee, et
    l'ordre d'y reprendre des lignes serait faux. La regle d'avant venait d'UNE mesure.
    """
    anomalies, infos = [], []
    perte = lignes_avant is not None and lignes is not None and lignes < lignes_avant
    for old in tables_old:
        date = old.get("modify_date")
        recente = bool(depuis and date and date >= depuis)
        raisons = [r for r, vrai in (
            ("modifiee depuis --since (%s)" % depuis, recente),
            ("%s est vide" % table, lignes == 0),
            ("%s a perdu des lignes" % table, perte)) if vrai]
        lignes_txt = "?" if lignes is None else lignes
        old_txt = "?" if old["lignes"] is None else old["lignes"]
        if raisons:
            anomalies.append({
                "anomalie": "reconstruction_inachevee",
                "objet": old["table"],
                "lignes_table": lignes,
                "lignes_old": old["lignes"],
                "modify_date": date,
                "raisons": raisons,
                "message": "`%s` est restee en base, et %s. Pour reconstruire %s, la "
                           "synchro la renomme en `%s`, recree la table, y recopie les "
                           "lignes puis supprime `%s` : si elle reste, la recopie a echoue "
                           "(mesure : erreur 8152, table videe, transaction validee quand "
                           "meme). %s ligne(s) dans %s, %s dans `%s`. Ne relancer AUCUNE "
                           "synchro avant d'avoir remis ces lignes dans %s : c'est leur "
                           "seule copie."
                           % (old["table"], ", ".join(raisons), table, old["table"],
                              old["table"], lignes_txt, table, old_txt, old["table"],
                              table),
            })
            continue
        infos.append({
            "anomalie": "info_old_non_rattachee",
            "objet": old["table"],
            "lignes_table": lignes,
            "lignes_old": old["lignes"],
            "modify_date": date,
            "message": "`%s` est en base (modifiee le %s, %s ligne(s) ; %s en a %s), mais "
                       "rien ne la rattache a la synchro verifiee : %s. Ce peut etre une "
                       "copie faite a la main, ou une reconstruction plus ancienne : "
                       "regarder son contenu avant toute action."
                       % (old["table"], date or "?", old_txt, table, lignes_txt,
                          ("elle est anterieure a --since (%s)" % depuis) if depuis else
                          "sans --since, on ne peut pas la dater par rapport a la synchro "
                          "-- donner l'heure de lancement pour trancher"),
        })
    if lignes_avant is not None and lignes is None:
        # Paragraphe 4.1 des conventions : une comparaison demandee et impossible ne rend
        # jamais un succes. Elle rendait `succes: true`, sans un mot.
        anomalies.append({
            "anomalie": "lignes_non_mesurees",
            "objet": table,
            "attendu": lignes_avant,
            "message": "Le nombre de lignes de %s n'a pas pu etre lu dans le catalogue : "
                       "la comparaison avec --lignes-avant %d n'a PAS eu lieu (non mesure)."
                       % (table, lignes_avant),
        })
    if perte:
        anomalies.append({
            "anomalie": "lignes_perdues",
            "objet": table,
            "attendu": lignes_avant,
            "observe": lignes,
            "message": "%s porte %d ligne(s), %d avant la synchro : %d ligne(s) ont "
                       "disparu." % (table, lignes, lignes_avant, lignes_avant - lignes),
        })
    elif lignes == 0 and not tables_old and lignes_avant is None:
        infos.append({
            "anomalie": "info_table_vide",
            "objet": table,
            "message": "%s est vide. Une table peut l'etre legitimement ; si elle "
                       "portait des lignes avant la synchro, relancer avec "
                       "--lignes-avant <nombre> pour trancher." % table,
        })
    return anomalies, infos


def observer_filtre_index(attendus: list, observes: list) -> list:
    """Constat non bloquant : un index ATTENDU qui porte un filtre ou un taux de remplissage.

    #1014 : la synchro cree ses index sans filtre ni taux de remplissage, sauf un index
    CONDITIONNEL du dictionnaire (type 4 du `CLE=`), materialise en index filtre -- mesure
    sur deux bases X.13 confrontees aux 27 dictionnaires du pack : 0 taux de remplissage,
    243 index filtres, tous de type 4. Un filtre n'est donc pas une anomalie, c'est une
    information a confronter au dictionnaire.
    """
    par_nom = {i["nom"].lower(): i for i in observes}
    faits = []
    for attendu in attendus:
        i = par_nom.get(attendu["nom"].lower())
        if i is None:
            continue
        taux = i.get("fill_factor")
        if i.get("filtre") or taux not in (None, 0, 100):
            faits.append({
                "anomalie": "info_index_filtre_ou_remplissage",
                "objet": i["nom"],
                "filtre": i.get("filtre"),
                "fill_factor": taux,
                "message": "Index %s :%s%s. La synchro cree ses index sans filtre ni taux "
                           "de remplissage (mesure sur deux bases X.13), sauf un "
                           "index conditionnel du dictionnaire (type 4 du CLE=), qui est "
                           "filtre : confronter au bloc [INDEX] du .dhsd."
                           % (i["nom"], " filtre" if i.get("filtre") else "",
                              (" taux de remplissage %s" % taux)
                              if taux not in (None, 0, 100) else ""),
            })
    return faits


def observer_convention_index(table: str, observes: list) -> list:
    """Constat non bloquant : un index NONCLUSTERED dont la derniere colonne n'est pas `<TABLE>_ID`."""
    technique = "%s_ID" % table.upper()
    faits = []
    for i in observes:
        if i["type_desc"].upper() != "NONCLUSTERED":
            continue
        if not i["colonnes"] or i["colonnes"][-1].upper() != technique:
            faits.append({
                "anomalie": "info_index_hors_convention",
                "objet": i["nom"],
                "observe": i["colonnes"],
                "message": "Index %s : derniere colonne %s, la convention Divalto "
                           "place %s en DERNIERE position."
                           % (i["nom"], i["colonnes"][-1] if i["colonnes"] else "-",
                              technique),
            })
    return faits


# ----------------------------------------------------------------------------------
def resume_index(index: list) -> dict:
    """Une ligne par index : `NONCLUSTERED unique | DOS,REF,ART_ID`.

    Une table ERP porte des dizaines d'index et des centaines de colonnes : une
    sortie structuree complete noie le verdict. Le detail complet s'obtient par
    `--full`.
    """
    resume = {}
    for i in index:
        taux = i.get("fill_factor")
        resume[i["nom"]] = "%s%s | %s%s%s" % (
            i["type_desc"],
            " unique" if i["unique"] else "",
            ",".join(i["colonnes"]),
            " | filtre" if i.get("filtre") else "",
            (" | fill_factor=%s" % taux) if taux not in (None, 0, 100) else "",
        )
    return resume


# ----------------------------------------------------------------------------------
# Les dictionnaires : quelles colonnes declarent-ils pour une table ? (#1034)
# ----------------------------------------------------------------------------------
# Le format est celui que documente le skill managing-diva-dictionaries ; ce code le lit
# lui-meme (un skill n'appelle pas le script d'un autre). Ce qu'il en retient :
#   [Dictionnaire] Nom=<logique>,...  le nom LOGIQUE : une surcharge `<dict>u.dhsd` porte
#               celui de son standard, ce qui les reunit -- et separe les autres.
#   [CHAMP]   Nom=<champ>,<libelle>,1 / Nature=<n>[*d1[*d2]] / NomOdbc=<nom> /
#             Flags=<f1>,<f2>,<f3>,<f4>,... -- le 4e drapeau est la case « Masque pour SQL »
#               de l'editeur (`o` : le niveau n'a pas de colonne)
#   [TABLE]   Nom=<table>,... puis [CHAMPS] :
#               Nom=<champ>,<position>,...                    un champ de la table
#               TableInsere=<table>,<position>,<longueur>,..  une table ENTIERE embarquee
#             puis [PROPLOC] : un `Flags=` redefinit, pour CETTE table, le drapeau du `Nom=`
#               qui le SUIT ; `i` = herite de la declaration. (Un `[TABLEU]` de surcharge n'en
#               porte aucun sur les dictionnaires mesures : il n'est pas lu.)
#   [CHAMPR]  nom=<compose> puis [CHAMPL] Nom=<champ>,<offset>,... [/CHAMPL]
#               la COMPOSITION d'un champ compose -- dans le standard pour tous ses
#               composes (un seul bloc), dans une surcharge pour les champs ranges dans
#               un conteneur `U<Table>`. Un [CHAMPL] peut porter un [UNION] (plusieurs
#               lectures des memes octets). Le SECOND bloc `[CHAMPR]` d'un fichier est
#               ignore, comme xwin7 l'ignore (`dhsd-surcharge-pattern.md`) : ce qu'il
#               declare n'arrive jamais en base.
# Mesure sur une base X.13 et ses 29 dictionnaires : les colonnes SQL sont des niveaux de
# ces compositions, qui s'emboitent (`GrRef` -> `FullRef` + `Sref` -> `Sref1` + `Sref2`) ;
# un tableau (`TexCodTb`, `Nature=11*2*4`) se projette sous le nom de son ELEMENT
# (`TexCod`) suivi de ses indices, un groupe de 4 chiffres par dimension :
# `TEXCOD_00010001`.
NOM_ENTETE = re.compile(r"(?i)^\s*nom\s*=\s*([A-Za-z_][A-Za-z0-9_]*)")
NOM_LOGIQUE = re.compile(r"(?i)^\s*nom\s*=\s*([^,]+)")
# Sous-blocs qui ne ferment pas le bloc qui les porte. (`[UNION]` est traite a part : ses
# membres restent des composants du [CHAMPL] qui la porte.)
SOUS_BLOCS = ("CHAMPS", "CHAMPL", "TABLES", "PROPLOC", "CHAMPSINCLSQL")
NOMODBC = re.compile(r"(?i)^\s*nomodbc\s*=\s*([A-Za-z_][A-Za-z0-9_]*)")
TABLE_INSEREE = re.compile(r"(?i)^\s*tableinsere\s*=\s*([A-Za-z_][A-Za-z0-9_]*)")
NATURE = re.compile(r"(?i)^\s*nature\s*=\s*(\S+)")
FLAGS = re.compile(r"(?i)^\s*flags\s*=\s*(.*)$")
DIMENSIONS = re.compile(r"\*(\d+)")
# Un champ tableau se projette en colonnes `<CHAMP>_0001`... (une dimension) ou
# `<CHAMP>_00010001` (deux) : mesure sur la projection SQL d'une base X.13.
SUFFIXE_TABLEAU = re.compile(r"_(?:\d{4})+$")
# `Filler` est un mot-cle de bourrage, sans declaration `[CHAMP]` et sans colonne SQL
# (`dhsd-5-zones.md`). Mesure : les 22 seuls champs de table sans `[CHAMP]` sur 29
# dictionnaires s'appellent tous `Filler`.
SANS_DECLARATION = ("filler",)


def _quatrieme_drapeau(valeur: str):
    """La 4e valeur d'un `Flags=`, en minuscules ; None s'il en porte moins de quatre."""
    v = valeur.split(",")
    return v[3].strip().lower() if len(v) > 3 else None


def lire_dictionnaire(chemin: str, modele: dict) -> None:
    """Ajoute a `modele` ce qu'un `.dhsd` (ISO-8859-1) declare, SOUS SON NOM LOGIQUE.

    Le nom logique est celui du bloc `[Dictionnaire]` : une surcharge `<dict>u.dhsd`
    porte celui de son standard (mesure), ce qui les reunit -- et separe les autres. Sans
    cette separation, tout se melangeait dans un seul espace de noms : le compose `Lib`
    d'un dictionnaire pouvait « declarer » une colonne d'une table d'un autre.

    Retenu aussi, par dictionnaire logique (le `[CHAMP]` d'un membre de `U<Table>` est dans
    la surcharge, le `[TABLE]` dans le standard) : les champs qui ont une declaration
    `[CHAMP]`, leur `Nature=` brute, le 4e drapeau de leur `Flags=` (en minuscules), et pour
    chaque table les drapeaux que son `[PROPLOC]` redefinit. Un champ declare deux fois garde
    sa premiere declaration, comme pour les dimensions.
    """
    with open(chemin, "rb") as f:
        texte = f.read().decode("iso-8859-1")
    fichier = os.path.basename(chemin)
    modele["dictionnaires"].append(fichier)
    logique = fichier
    dico = None
    bloc = sous = None
    champ = table = conteneur = None
    attente = None
    blocs_champr = 0

    def courant():
        """Le dictionnaire logique du fichier, cree au premier besoin."""
        return modele["dicos"].setdefault(logique.lower(), {
            "logique": logique, "fichiers": [], "tables": {}, "composes": {},
            "dimensions": {}, "declares": set(), "champs": {}, "natures": {},
            "drapeaux": {}})

    for brute in texte.splitlines():
        s = brute.strip()
        if not s or s.startswith(";"):
            continue
        if s.startswith("[") and s.endswith("]"):
            tag = s[1:-1].strip().upper()
            attente = None
            if tag == "UNION" or tag == "/UNION":
                # Les membres d'une union restent des champs du [CHAMPL] qui la porte.
                # La traiter en bloc perdait tout le reste du [CHAMPR] (mesure : 5 958
                # colonnes du standard rendues « non declarees »).
                continue
            if tag in SOUS_BLOCS:
                sous = tag
            elif tag.startswith("/"):
                if tag[1:] in SOUS_BLOCS:
                    sous = None
                else:
                    bloc = sous = None
            else:
                bloc, sous = tag, None
                champ = table = None
                if bloc == "CHAMPR":
                    blocs_champr += 1
                else:
                    conteneur = None
            continue
        if bloc == "DICTIONNAIRE":
            m = NOM_LOGIQUE.match(s)
            if m:
                logique = m.group(1).strip() or fichier
                dico = courant()
                if fichier not in dico["fichiers"]:
                    dico["fichiers"].append(fichier)
            continue
        dico = courant()
        if fichier not in dico["fichiers"]:
            dico["fichiers"].append(fichier)
        if bloc == "CHAMP":
            m = NOM_ENTETE.match(s)
            if m and champ is None:
                champ = m.group(1)
                dico["declares"].add(champ.lower())
                dico["champs"].setdefault(champ.lower(), champ)
            m = NATURE.match(s)
            if m and champ:
                dico["dimensions"].setdefault(
                    champ.lower(), [int(x) for x in DIMENSIONS.findall(m.group(1))])
                dico["natures"].setdefault(champ.lower(), m.group(1))
            m = FLAGS.match(s)
            if m and champ:
                drapeau = _quatrieme_drapeau(m.group(1))
                if drapeau is not None:
                    dico["drapeaux"].setdefault(champ.lower(), drapeau)
            m = NOMODBC.match(s)
            if m and champ:
                modele["nomodbc"].setdefault(m.group(1).lower(), set()).add(champ)
        elif bloc == "TABLE" and sous is None:
            m = NOM_ENTETE.match(s)
            if m and table is None:
                table = dico["tables"].setdefault(m.group(1).lower(), {
                    "nom": m.group(1), "champs": [], "inseres": [], "fichier": fichier,
                    "proploc": {}})
        elif bloc == "TABLE" and sous == "PROPLOC" and table is not None:
            # Le `Flags=` PRECEDE le `Nom=` qu'il redefinit ; `i` = herite. Un `Nom=` sans
            # `Flags=` avant lui redefinit une autre propriete, pas ce drapeau.
            m = FLAGS.match(s)
            if m:
                attente = _quatrieme_drapeau(m.group(1))
                continue
            m = NOM_ENTETE.match(s)
            if m:
                if attente and attente != "i":
                    table["proploc"][m.group(1).lower()] = attente
                attente = None
        elif bloc == "TABLE" and sous == "CHAMPS" and table is not None:
            m = TABLE_INSEREE.match(s)
            if m:
                table["inseres"].append(m.group(1))
                continue
            m = NOM_ENTETE.match(s)
            if m:
                table["champs"].append(m.group(1))
        elif bloc == "CHAMPR" and sous is None:
            m = NOM_ENTETE.match(s)
            # Le SECOND bloc `[CHAMPR]` d'un fichier est ignore par xwin7 : ce qu'il
            # declare n'arrive jamais en base (mesure : aucun des 29 dictionnaires reels
            # n'en porte deux). Le lire serait un faux negatif.
            conteneur = m.group(1).lower() if (m and blocs_champr == 1) else None
        elif bloc == "CHAMPR" and sous == "CHAMPL" and conteneur:
            m = NOM_ENTETE.match(s)
            if m:
                dico["composes"].setdefault(conteneur, []).append(m.group(1))
                dico["declares"].add(conteneur)


def lire_dictionnaires(chemins: list) -> dict:
    """Le modele de plusieurs dictionnaires, RANGES PAR NOM LOGIQUE."""
    modele = {"dictionnaires": [], "dicos": {}, "nomodbc": {}}
    for chemin in chemins:
        lire_dictionnaire(chemin, modele)
    return modele


def champs_declares(modele: dict, table_sql: str, logique: str | None = None):
    """Ce qu'UN dictionnaire logique declare pour une table.

    Rend `{nom_minuscule: [dimensions possibles]}`, les tables rapprochees, les tables
    embarquees absentes, et les champs dont ce dictionnaire ne porte aucune declaration
    `[CHAMP]` -- ceux-la rendent la comparaison non concluante : leur projection en
    colonnes est inconnue. `None` si ce dictionnaire ne declare pas la table.

    Une table se rapproche par son `Nom=` (le `NomOdbc=` d'une table n'a jamais rapproche
    une table de plus sur les donnees mesurees, et une AUTRE table dont le `NomOdbc` vaut
    le nom cherche lui aurait donne ses champs : la regle est retiree).

    Les champs sont ceux du `[CHAMPS]`, DEPLIES : un champ compose l'est en ses
    composants, recursivement (composes du standard, conteneurs `U<X>` qu'une surcharge
    remplit) ; et ceux des tables embarquees par `TableInsere=`, recursivement aussi. Pour
    la regle des colonnes non declarees, le compose et ses composants sont tous tenus pour
    declares. Les DIMENSIONS rencontrees le long du chemin (`Nature=11*2*4`) sont portees par
    le nom : elles bornent les indices d'un tableau.

    Le 5e element dit, pour chaque niveau atteint, s'il porte une colonne. Essai de synchro :
    chaque niveau dont le 4e drapeau EFFECTIF n'est pas `o` a sa colonne -- un groupe a `n`
    ET ses deux membres a `n` ont donne trois colonnes -- et la composition se deplie sous
    un niveau a `n` comme sous un niveau a `o`. Drapeau effectif : celui du `[PROPLOC]` de
    la table qui porte le champ dans son `[CHAMPS]` (pour une table embarquee, la table
    embarquee), sinon celui du `[CHAMP]`. `Filler` et les niveaux sans `[CHAMP]` n'en portent
    pas (leur projection est inconnue). Chaque niveau rend aussi sa profondeur dans la
    composition et ses ANCETRES qui portent une colonne, avec leur profondeur :
    `[{nom, drapeau, colonne, ancetres, profondeur, profondeurs_ancetres}]`.
    """
    dico = modele["dicos"].get((logique or "").lower())
    if dico is None:
        return None
    cible = table_sql.lower()
    racines = [t for t in dico["tables"].values() if t["nom"].lower() == cible]
    if not racines:
        return None
    noms, vues, absentes, inconnus, niveaux = {}, set(), [], [], []

    def deplier(nom, dims, proploc, chemin=(), ancetres=(), profondeurs=()):
        cle = nom.lower()
        dims = dims + dico["dimensions"].get(cle, [])
        noms.setdefault(cle, [])
        if tuple(dims) not in noms[cle]:
            noms[cle].append(tuple(dims))
        if cle not in dico["declares"] and cle not in SANS_DECLARATION:
            inconnus.append(nom)
        drapeau = proploc.get(cle) or dico["drapeaux"].get(cle)
        colonne = (cle in dico["champs"] and cle not in SANS_DECLARATION and drapeau != "o")
        niveaux.append({"nom": dico["champs"].get(cle, nom), "drapeau": drapeau,
                        "colonne": colonne, "ancetres": list(ancetres),
                        "profondeur": len(chemin), "profondeurs_ancetres": list(profondeurs)})
        if cle in chemin:
            return
        sous_ancetres = ancetres + ((dico["champs"].get(cle, nom),) if colonne else ())
        sous_profondeurs = profondeurs + ((len(chemin),) if colonne else ())
        for x in dico["composes"].get(cle, []):
            deplier(x, dims, proploc, chemin + (cle,), sous_ancetres, sous_profondeurs)

    def ajouter(t):
        if t["nom"].lower() in vues:
            return
        vues.add(t["nom"].lower())
        for c in t["champs"]:
            deplier(c, [], t.get("proploc", {}))
        for inseree in t["inseres"]:
            t2 = dico["tables"].get(inseree.lower())
            if t2 is None:
                absentes.append(inseree)
            else:
                ajouter(t2)

    for t in racines:
        ajouter(t)
    return (noms, ["%s (%s)" % (t["nom"], t["fichier"]) for t in racines],
            sorted(set(absentes)), sorted(set(inconnus)), niveaux)


def _indices(suffixe: str) -> list:
    """`_00010004` -> [1, 4] : un groupe de 4 chiffres par dimension."""
    chiffres = suffixe[1:]
    return [int(chiffres[i:i + 4]) for i in range(0, len(chiffres), 4)]


def est_declaree(nom_colonne: str, noms: dict) -> bool:
    """La colonne correspond-elle a un champ declare -- directement, ou comme occurrence
    d'un tableau dont les indices tiennent dans les dimensions de sa `Nature` ?"""
    c = nom_colonne.lower()
    if c in noms:
        return True
    m = SUFFIXE_TABLEAU.search(c)
    if not m:
        return False
    base = c[:m.start()]
    if base not in noms:
        return False
    indices = _indices(m.group(0))
    for dims in noms[base]:
        if len(dims) == len(indices) and all(1 <= i <= b for i, b in zip(indices, dims)):
            return True
    return False


def _occurrences(colonnes: list) -> tuple:
    """(noms des colonnes, {element de tableau: [indices de chaque occurrence]}), en minuscules."""
    simples, tableaux = set(), {}
    for c in colonnes:
        n = c["nom"].lower()
        simples.add(n)
        m = SUFFIXE_TABLEAU.search(n)
        if m:
            tableaux.setdefault(n[:m.start()], []).append(_indices(m.group(0)))
    return simples, tableaux


def _a_sa_colonne(nom: str, occurrences: tuple, noms: dict) -> bool:
    """Le niveau a-t-il sa colonne : sous son nom, ou en occurrence `_NNNN` dont les indices
    tiennent dans les dimensions de sa `Nature` -- la regle de `est_declaree`."""
    cle = nom.lower()
    simples, tableaux = occurrences
    if cle in simples:
        return True
    for indices in tableaux.get(cle, []):
        for dims in noms.get(cle, []):
            if len(dims) == len(indices) and all(1 <= i <= b for i, b in zip(indices, dims)):
                return True
    return False


def niveaux_a_colonne(table: str, colonnes: list, niveaux: list, logique: str,
                      noms: dict) -> list:
    """Informations (jamais bloquantes) tirees du 4e drapeau, pour une table presente.

    `info_champs_sans_colonne` : un niveau qui porte une colonne et que la table n'a pas, ni
    sous son nom ni en occurrence `_NNNN` dans les dimensions de sa `Nature`.
    `info_projection_double` : un niveau qui porte une colonne sous un ANCETRE qui en porte
    une aussi -- une entree par groupe, avec l'ecart maximal (en niveaux de composition)
    entre le groupe et ses sous-champs concernes.
    """
    occurrences = _occurrences(colonnes)
    infos, manquants, groupes = [], [], {}
    for n in niveaux:
        if not n["colonne"]:
            continue
        if not _a_sa_colonne(n["nom"], occurrences, noms) and n["nom"] not in manquants:
            manquants.append(n["nom"])
        for g, profondeur in zip(n["ancetres"], n["profondeurs_ancetres"]):
            membres, ecart = groupes.setdefault(g, ([], [0]))
            if n["nom"] not in membres:
                membres.append(n["nom"])
            ecart[0] = max(ecart[0], n["profondeur"] - profondeur)
    if manquants:
        infos.append({
            "anomalie": "info_champs_sans_colonne",
            "objet": table,
            "champs": manquants,
            "message": "%s : %s, declare(s) dans %s et projete(s) en colonne par le 4e "
                       "drapeau de `Flags=` (case 'Masque pour SQL' non cochee), n'a pas de "
                       "colonne dans cette base (ni sous son nom, ni en occurrence _NNNN). "
                       "Mesure (essai de synchro) : synchroniser ce dictionnaire cree la "
                       "colonne (`ALTER TABLE ... ADD`). Information, non bloquante."
                       % (table, ", ".join(manquants), logique),
        })
    # Les sources. La documentation Divalto (page 'Champs' de l'editeur de dictionnaire,
    # propriete 'Masque pour SQL') dit le sens « coche -> pas de colonne » et qu'il faut choisir
    # entre le champ et ses sous-champs ; elle est citee a la lettre (transcrite en ASCII). Qu'un
    # niveau NON masque ait sa colonne, c'est l'essai de synchro, sur UN niveau de composition ;
    # au-dela, le script applique la meme regle, et le message dit que l'essai n'en a mesure qu'un.
    documentation = ("la documentation Divalto (page 'Champs' de l'editeur de dictionnaire, "
                     "propriete 'Masque pour SQL') dit : << Si \"oui\", le champ n'apparait pas "
                     "dans le fichier SQL ; il n'est pas cree dans la table SQL >> et << Lorsqu'un "
                     "champ a des sous-champs il faut choisir si c'est le champ ou les "
                     "sous-champs qui doivent etre definis dans la base SQL >>")
    for g, (membres, ecart) in groupes.items():
        en_base = [x for x in [g] + membres if _a_sa_colonne(x, occurrences, noms)]
        source = ("%s ; qu'un niveau non masque ait sa colonne, un essai de synchro l'a mesure "
                  "sur un niveau de composition (un groupe et ses deux sous-champs non masques : "
                  "trois colonnes)" % documentation
                  if ecart[0] <= 1 else
                  "%s ; qu'un niveau non masque ait sa colonne, un essai de synchro l'a mesure sur "
                  "un niveau de composition ; ici le groupe et ses sous-champs sont a %d niveaux, "
                  "le script applique la meme regle, et l'essai de synchro n'en a mesure qu'un"
                  % (documentation, ecart[0]))
        infos.append({
            "anomalie": "info_projection_double",
            "objet": table,
            "groupe": g,
            "sous_champs": membres,
            "niveaux_de_composition": ecart[0],
            "colonnes_en_base": en_base,
            "message": "%s : le groupe %s et son ou ses sous-champs %s ont chacun le 4e "
                       "drapeau de `Flags=` different de `o` (non masques pour SQL) : chacun "
                       "a sa colonne (%s), alors que le groupe recouvre, dans l'enregistrement, "
                       "les octets de ses sous-champs. En base aujourd'hui : %s. Deux "
                       "correctifs, le choix reste au developpeur : masquer le groupe (ses "
                       "sous-champs restent les colonnes), ou masquer les sous-champs (le groupe "
                       "reste la colonne : la forme du standard pour `CreDh`). Garder la colonne "
                       "que les requetes du client lisent deja ; a defaut, la forme du standard."
                       % (table, g, ", ".join(membres), source, ", ".join(en_base) or "aucune"),
        })
    return infos


def natures_des_colonnes(colonnes: list, noms: dict, natures: dict) -> list:
    """`[{colonne, nature, type}]` : la `Nature=` du niveau declare a cote du type SQL de sa
    colonne. Montree, jamais jugee : aucune correspondance Nature -> type n'est mesuree."""
    rendu = []
    for c in colonnes:
        n = c["nom"].lower()
        cle = n if n in noms else None
        m = SUFFIXE_TABLEAU.search(n)
        if cle is None and m and est_declaree(n, noms):
            cle = n[:m.start()]
        if cle is not None:
            rendu.append({"colonne": c["nom"], "nature": natures.get(cle), "type": c["type"]})
    return rendu


def verifier_non_declarees(table: str, colonnes: list, modele: dict,
                           full: bool = False) -> tuple:
    """(bloc de sortie, anomalies, informations) : les colonnes que la base porte et
    qu'aucun des dictionnaires fournis ne declare ; et, en information, ce que le 4e drapeau
    dit des niveaux qui portent une colonne (`niveaux_a_colonne`).

    Le nom se compare au nom du CHAMP (mesure : la colonne SQL porte le nom du champ, pas
    son `NomOdbc`), sans la casse ; un suffixe de tableau (`_0001`, `_00010001`) est
    retire ; `<TABLE>_ID` et `<TABLE>_ROWVERSION` sont des colonnes techniques. Une colonne
    qui ne porte que le `NomOdbc` d'un champ est RENDUE, avec la raison du doute : la taire
    risquerait de cacher un specifique non declare. Tous les niveaux atteints restent
    « declares » pour cette regle, masques compris.

    Une table dont AUCUNE colonne n'est declaree n'est pas celle du dictionnaire : c'est un
    homonyme (mesure : la table SQL `CALENDRIER` d'une base X.13, 20 colonnes de type
    decisionnel, rapprochee par son nom d'une table `Calendrier` qui n'a aucun champ en
    commun). La comparaison est alors NON CONCLUANTE, et rien n'est liste.

    Chaque dictionnaire LOGIQUE est confronte a part (un standard et sa surcharge n'en
    font qu'un). Si plusieurs declarent une table de ce nom -- 2 sur 1 291 dans la base
    mesuree, aucun dans la configuration que prescrit la page --, celui qui explique le
    plus de colonnes est retenu, et les autres sont dits.
    """
    sortie = {"dictionnaires": list(modele["dictionnaires"]), "tables_du_dictionnaire": [],
              "tables_inserees_absentes": [], "champs_inconnus": [], "colonnes": [],
              "concluant": False}
    # Deux colonnes techniques : `<TABLE>_ID` (identite) et `<TABLE>_ROWVERSION`
    # (`timestamp`), qu'une base peut porter sur toutes ses tables ou sur aucune.
    technique = {"%s_id" % table.lower(), "%s_rowversion" % table.lower()}

    def reste(declares):
        """Les colonnes que ce dictionnaire n'explique pas."""
        noms = declares[0]
        return [c for c in colonnes
                if c["nom"].lower() not in technique and not est_declaree(c["nom"], noms)]

    candidats = []
    for logique in sorted(modele["dicos"]):
        d = champs_declares(modele, table, logique)
        if d is not None:
            candidats.append((logique, d, reste(d)))
    if not candidats:
        return sortie, [{
            "anomalie": "table_absente_des_dictionnaires",
            "objet": table,
            "message": "Aucun des dictionnaires fournis (%s) ne declare la table %s : la "
                       "comparaison n'a PAS eu lieu (non concluant). Fournir le "
                       "dictionnaire standard qui la declare, et sa surcharge."
                       % (", ".join(modele["dictionnaires"]) or "aucun", table),
        }], []
    candidats.sort(key=lambda x: len(x[2]))
    logique, (noms, rapprochees, absentes, inconnus, niveaux), non_expliquees = candidats[0]
    metier = [c for c in colonnes if c["nom"].lower() not in technique]
    homonyme = bool(non_expliquees) and len(non_expliquees) == len(metier)
    infos = [] if homonyme else niveaux_a_colonne(table, colonnes, niveaux, logique, noms)
    if full and not homonyme:
        sortie["natures"] = natures_des_colonnes(colonnes, noms,
                                                 modele["dicos"][logique]["natures"])
    sortie["tables_du_dictionnaire"] = rapprochees
    sortie["tables_inserees_absentes"] = absentes
    sortie["champs_inconnus"] = inconnus
    sortie["concluant"] = not absentes and not inconnus
    if len(candidats) > 1:
        sortie["autres_dictionnaires"] = [c[0] for c in candidats[1:]]
    for c in non_expliquees:
        colonne = {"nom": c["nom"], "type": c["type"]}
        porteurs = sorted(ch for ch in modele["nomodbc"].get(c["nom"].lower(), ())
                          if ch.lower() in noms)
        if porteurs:
            colonne["note"] = ("Porte le NomOdbc du champ %s. Mesure : la colonne SQL porte "
                               "le nom du CHAMP, pas son NomOdbc -- a verifier."
                               % ", ".join(porteurs))
        sortie["colonnes"].append(colonne)
    if not sortie["colonnes"]:
        if inconnus:
            return sortie, [{
                "anomalie": "champs_sans_declaration",
                "objet": table,
                "champs": inconnus,
                "message": "%s : %s n'a aucune declaration `[CHAMP]` dans %s -- sa "
                           "projection en colonnes est inconnue, la comparaison n'est PAS "
                           "concluante. Fournir le dictionnaire qui declare ce(s) champ(s)."
                           % (table, ", ".join(inconnus), logique),
            }], infos
        return sortie, [], infos
    if homonyme:
        rejetees = len(sortie["colonnes"])
        sortie["colonnes"], sortie["concluant"] = [], False
        return sortie, [{
            "anomalie": "aucune_colonne_declaree",
            "objet": table,
            "message": "Aucune des %d colonnes de %s n'est declaree par %s : ce n'est "
                       "vraisemblablement pas cette table (homonyme, creee hors de la "
                       "synchro). La comparaison n'a PAS de sens (non concluant) : rien "
                       "n'est liste." % (rejetees, table, ", ".join(rapprochees)),
        }], []
    liste = ", ".join(c["nom"] for c in sortie["colonnes"])
    reserves = []
    if absentes:
        reserves.append("les colonnes que pourraient apporter les tables embarquees "
                        "absentes des dictionnaires fournis (%s)" % ", ".join(absentes))
    if inconnus:
        reserves.append("la projection des champs sans declaration `[CHAMP]` (%s)"
                        % ", ".join(inconnus))
    return sortie, [{
        "anomalie": "colonnes_non_declarees",
        "objet": table,
        "colonnes": [c["nom"] for c in sortie["colonnes"]],
        "message": "%s porte %d colonne(s) que %s ne declare pas : %s. Avant de "
                   "synchroniser : si elle doit rester, la declarer dans le conteneur U de la "
                   "surcharge. Mesure (essai de synchro) : un champ qu'un dictionnaire "
                   "declarait et ne declare plus est retire par la synchro suivante "
                   "(`ALTER TABLE ... DROP COLUMN`, donnees archivees dans `%s_oldcolumns`).%s"
                   % (table, len(sortie["colonnes"]), logique, liste, table,
                      "" if not reserves else
                      " Non concluant pour %s." % ", et ".join(reserves)),
    }], infos


def verifier(runner, table: str, attendues: list, index_attendus: list,
             depuis: str | None, full: bool = False, lignes_avant=None,
             dictionnaires: dict | None = None) -> dict:
    resultat = {
        "table": table,
        "table_presente": False,
        "lignes": None,
        "colonnes": {"attendues": len(attendues), "observees": 0, "verifiees": []},
        "index": {"attendus": len(index_attendus), "observes": 0, "detail": {}},
        "sauvegarde_oldcolumns": None,
        "tables_old": [],
        "anomalies": [],
        "informations": [],
        "succes": False,
    }
    if dictionnaires is not None:
        resultat["colonnes_non_declarees"] = None

    nom_reel = lire_table(runner, table)
    if nom_reel is None:
        # Une reconstruction arretee entre le renommage et la recreation laisserait
        # exactement « table absente + `<TABLE>_old` » (non mesure ; chemin de code
        # verifie). La chercher AVANT de conclure a une mauvaise base.
        for old in lire_tables_old(runner, table):
            resultat["tables_old"].append(old)
            resultat["anomalies"].append({
                "anomalie": "reconstruction_inachevee",
                "objet": old["table"],
                "lignes_table": None,
                "lignes_old": old["lignes"],
                "modify_date": old["modify_date"],
                "raisons": ["%s est absente" % table],
                "message": "%s est absente, mais `%s` est en base (%s ligne(s)) : une "
                           "reconstruction s'est arretee entre le renommage de la table et "
                           "sa recreation. Ne relancer AUCUNE synchro avant d'avoir remis "
                           "ces lignes : c'est leur seule copie."
                           % (table, old["table"],
                              "?" if old["lignes"] is None else old["lignes"]),
            })
        resultat["anomalies"].append({
            "anomalie": "table_absente",
            "objet": table,
            "message": "Table %s absente de la base. Verifier que la synchro a porte "
                       "sur la BONNE base : `[TOTAL_ERRORS]0` atteste qu'elle s'est "
                       "deroulee, pas qu'elle a porte sur la base voulue." % table,
        })
        return resultat

    resultat["table_presente"] = True
    resultat["table"] = nom_reel

    colonnes = lire_colonnes(runner, table)
    resultat["colonnes"]["observees"] = len(colonnes)
    par_nom = {c["nom"].lower(): c for c in colonnes}
    resultat["colonnes"]["verifiees"] = [
        {"nom": a["colonne"], "type": par_nom[a["colonne"].lower()]["type"]}
        for a in attendues if a["colonne"].lower() in par_nom
    ]
    if full:
        resultat["colonnes"]["detail"] = colonnes
    resultat["anomalies"].extend(verifier_colonnes(attendues, colonnes))
    if dictionnaires is not None:
        sortie, anomalies, infos = verifier_non_declarees(nom_reel, colonnes, dictionnaires,
                                                          full)
        if "natures" in sortie:
            resultat["colonnes"]["natures"] = sortie.pop("natures")
        resultat["colonnes_non_declarees"] = sortie
        resultat["anomalies"].extend(anomalies)
        resultat["informations"].extend(infos)

    index = lire_index(runner, table)
    resultat["index"]["observes"] = len(index)
    resultat["index"]["detail"] = index if full else resume_index(index)
    resultat["anomalies"].extend(verifier_index(nom_reel, index_attendus, index))
    resultat["informations"].extend(observer_filtre_index(index_attendus, index))
    resultat["informations"].extend(observer_convention_index(nom_reel, index))

    sauvegarde = lire_oldcolumns(runner, table)
    resultat["sauvegarde_oldcolumns"] = sauvegarde
    bloquantes, infos = verifier_oldcolumns(nom_reel, sauvegarde, depuis)
    resultat["anomalies"].extend(bloquantes)
    resultat["informations"].extend(infos)

    resultat["lignes"] = lire_lignes(runner, nom_reel)
    resultat["tables_old"] = lire_tables_old(runner, table)
    bloquantes, infos = verifier_lignes(nom_reel, resultat["lignes"],
                                        resultat["tables_old"], lignes_avant, depuis)
    resultat["anomalies"].extend(bloquantes)
    resultat["informations"].extend(infos)

    if not (attendues or index_attendus or depuis or lignes_avant is not None
            or dictionnaires is not None):
        # `succes: true` sans aucune attente ne dit presque rien : on le dit.
        resultat["informations"].append({
            "anomalie": "info_aucune_attente",
            "objet": nom_reel,
            "message": "Aucune attente donnee (--expect, --index, --since, --lignes-avant, "
                       "--dictionnaire) : seules l'existence de la table, et la "
                       "presence d'une <TABLE>_oldcolumns ou d'une <TABLE>_old, ont ete "
                       "verifiees. Pour une modification collaterale, comparer deux "
                       "sorties --full, avant et apres la synchro.",
        })

    resultat["succes"] = not resultat["anomalies"]
    return resultat


# ----------------------------------------------------------------------------------
# Passe sur toutes les tables : une lecture du catalogue, puis le dictionnaire seulement
# ----------------------------------------------------------------------------------
def lire_catalogue(runner) -> dict:
    """Les colonnes de TOUTES les tables du schema `dbo`, en une seule requete :
    `{table: [{nom, type, nullable}]}`. Aucun nom n'entre dans le texte SQL."""
    lignes = runner(
        "SET NOCOUNT ON; SELECT t.name, c.name, ty.name, c.max_length, c.precision, "
        "c.scale, c.is_nullable FROM sys.columns c "
        "JOIN sys.types ty ON ty.user_type_id = c.user_type_id "
        "JOIN sys.tables t ON t.object_id = c.object_id "
        "JOIN sys.schemas s ON s.schema_id = t.schema_id "
        "WHERE s.name = 'dbo' ORDER BY t.name, c.column_id"
    )
    tables = {}
    for l in lignes:
        if len(l) < 7:
            continue
        tables.setdefault(l[0], []).append({
            "nom": l[1],
            "type": type_canonique(l[2], l[3], l[4], l[5]),
            "nullable": l[6] == "1",
        })
    return tables


def verifier_global(runner, modele: dict, full: bool = False, serveur=None,
                    base=None) -> dict:
    """Chaque table que les dictionnaires declarent ET que la base porte, confrontee au
    dictionnaire seulement : colonnes non declarees, et les informations du 4e drapeau. Ni
    index, ni lignes, ni `<TABLE>_oldcolumns`, ni `<TABLE>_old` : c'est le mode table."""
    resultat = {"serveur": serveur, "base": base,
                "dictionnaires": list(modele["dictionnaires"])}
    catalogue = lire_catalogue(runner)
    declarees = {}
    for d in modele["dicos"].values():
        for cle, t in d["tables"].items():
            declarees.setdefault(cle, t["nom"])
    tables, hors_dictionnaires, par_cle = [], [], {}
    confrontees = non_concluantes = 0
    for nom in sorted(catalogue, key=str.lower):
        if nom.lower() not in declarees:
            hors_dictionnaires.append(nom)
            continue
        confrontees += 1
        sortie, anomalies, infos = verifier_non_declarees(nom, catalogue[nom], modele)
        non_concluantes += not sortie["concluant"]
        for a in anomalies + infos:
            par_cle[a["anomalie"]] = par_cle.get(a["anomalie"], 0) + 1
        if anomalies or infos:
            tables.append({"table": nom,
                           "tables_du_dictionnaire": sortie["tables_du_dictionnaire"],
                           "concluant": sortie["concluant"],
                           "anomalies": anomalies, "informations": infos})
    en_base = {n.lower() for n in catalogue}
    absentes = sorted((n for c, n in declarees.items() if c not in en_base), key=str.lower)
    anomalies = []
    if not confrontees:
        anomalies.append({
            "anomalie": "aucune_table_confrontee",
            "objet": base,
            "message": "Aucune des %d tables de cette base n'est declaree par les "
                       "dictionnaires fournis : la comparaison n'a PAS eu lieu (non "
                       "concluant). Verifier la base visee et les dictionnaires."
                       % len(catalogue),
        })
    resultat["resume"] = {
        "tables_de_la_base": len(catalogue),
        "tables_confrontees": confrontees,
        "tables_non_concluantes": non_concluantes,
        "tables_avec_constat": len(tables),
        "tables_avec_anomalie": len([t for t in tables if t["anomalies"]]),
        "constats_par_cle": dict(sorted(par_cle.items())),
        "tables_hors_dictionnaires": len(hors_dictionnaires),
        "tables_absentes_de_la_base": len(absentes),
    }
    if full:
        resultat["tables_hors_dictionnaires"] = hors_dictionnaires
        resultat["tables_absentes_de_la_base"] = absentes
    resultat["anomalies"] = anomalies
    resultat["informations"] = []
    resultat["tables"] = tables
    resultat["succes"] = not anomalies and not any(t["anomalies"] for t in tables)
    return resultat


# ----------------------------------------------------------------------------------
# La copie deployee d'un dictionnaire : celle du repertoire de la base
# ----------------------------------------------------------------------------------
def _resume_dictionnaire(chemin: str) -> dict:
    """Champs `[CHAMP]`, 4e drapeaux et drapeaux de `[PROPLOC]` d'UN fichier, par le lecteur."""
    modele = lire_dictionnaires([chemin])
    champs, drapeaux, locaux = {}, {}, {}
    for d in modele["dicos"].values():
        for k, v in d["champs"].items():
            champs.setdefault(k, v)
        for k, v in d["drapeaux"].items():
            drapeaux.setdefault(k, v)
        for k, t in d["tables"].items():
            locaux.setdefault(k, (t["nom"], {}))[1].update(t["proploc"])
    return {"champs": champs, "drapeaux": drapeaux, "locaux": locaux}


def comparer_copies_deployees(chemins: list, repertoire: str) -> list:
    """Informations (non bloquantes) : chaque dictionnaire confronte a son homonyme du
    repertoire de la base. La copie est le dernier etat que la synchro a recopie pour ce
    dictionnaire (essai : recopiee a l'identique apres chaque synchro qui le modifiait)."""
    mesure = ("La copie est le dernier etat que la synchro a recopie pour ce dictionnaire "
              "(essai de synchro : recopiee a l'identique apres chaque synchro qui le modifiait)")
    presents = {f.lower(): f for f in os.listdir(repertoire)}
    infos = []
    for chemin in chemins:
        nom = os.path.basename(chemin)
        trouve = presents.get(nom.lower())
        if trouve is None:
            infos.append({
                "anomalie": "info_copie_deployee_absente",
                "objet": nom,
                "repertoire": repertoire,
                "message": "Aucun fichier %s dans le repertoire donne (%s)." % (nom, repertoire),
            })
            continue
        copie = os.path.join(repertoire, trouve)
        with open(chemin, "rb") as f1, open(copie, "rb") as f2:
            if f1.read() == f2.read():
                continue
        s, c = _resume_dictionnaire(chemin), _resume_dictionnaire(copie)
        ajoutes = sorted((v for k, v in s["champs"].items() if k not in c["champs"]),
                         key=str.lower)
        retires = sorted((v for k, v in c["champs"].items() if k not in s["champs"]),
                         key=str.lower)
        drapeaux = [{"champ": s["champs"][k], "source": s["drapeaux"].get(k),
                     "copie": c["drapeaux"].get(k)}
                    for k in sorted(set(s["champs"]) & set(c["champs"]))
                    if s["drapeaux"].get(k) != c["drapeaux"].get(k)]
        for k in sorted(set(s["locaux"]) | set(c["locaux"])):
            ls = s["locaux"].get(k, ("", {}))[1]
            lc = c["locaux"].get(k, ("", {}))[1]
            table = (s["locaux"].get(k) or c["locaux"].get(k))[0]
            for ch in sorted(set(ls) | set(lc)):
                if ls.get(ch) != lc.get(ch):
                    drapeaux.append({"table": table,
                                     "champ": s["champs"].get(ch) or c["champs"].get(ch) or ch,
                                     "source": ls.get(ch), "copie": lc.get(ch)})
        ecarts = []
        if ajoutes:
            ecarts.append("champs declares dans la source et pas dans la copie : %s"
                          % ", ".join(ajoutes))
        if retires:
            ecarts.append("champs declares dans la copie et plus dans la source : %s"
                          % ", ".join(retires))
        if drapeaux:
            ecarts.append("%d 4e drapeau(x) different(s)" % len(drapeaux))
        infos.append({
            "anomalie": "info_copie_deployee_differente",
            "objet": nom,
            "copie": copie,
            "champs_ajoutes": ajoutes,
            "champs_retires": retires,
            "drapeaux_differents": drapeaux,
            "message": "%s differe de sa copie %s : %s. %s ; cette source n'est donc pas celle "
                       "de la derniere synchro qui a modifie ce dictionnaire."
                       % (nom, copie, "; ".join(ecarts) if ecarts else
                          "le fichier differe sans ecart de champ ni de drapeau", mesure),
        })
    return infos


def main() -> None:
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")

    ap = argparse.ArgumentParser(
        description="Verifie EN BASE ce qu'une synchro SQL Divalto a reellement "
                    "produit : colonnes, index, perte de colonnes, nombre de lignes, "
                    "reconstruction de table restee inachevee -- et, avec --dictionnaire, "
                    "les colonnes que la base porte et qu'aucun dictionnaire ne declare.")
    ap.add_argument("--server", required=True,
                    help="Instance SQL Server, ex. `MONPOSTE\\MONINSTANCE`. "
                         "Aucune valeur par defaut : la donner explicitement.")
    ap.add_argument("--database", required=True,
                    help="La base VISEE : celle que la synchro devait atteindre, celle du "
                         "dossier sur lequel on travaille. Aucune valeur par defaut. PAS "
                         "celle que designe le journal : si `DATABASE=` de "
                         "`DhOdbcConfigSql.log` en differe, la synchro est allee ailleurs "
                         "-- verifier la base du journal ne ferait que le confirmer.")
    ap.add_argument("-E", "--trusted", action="store_true",
                    help="Authentification Windows -- SEULE auth acceptee. Aucun mot "
                         "de passe n'est lu sur la ligne de commande.")
    ap.add_argument("--table", default=None,
                    help="Table SQL a verifier, ex. ART. Facultative avec --dictionnaire : "
                         "sans elle, chaque table que les dictionnaires declarent et que la "
                         "base porte est confrontee au dictionnaire (une lecture du "
                         "catalogue ; ni index, ni lignes, ni sauvegardes).")
    ap.add_argument("--expect", default="",
                    help="Colonnes attendues : `REF,DES` ou avec le type "
                         "`REF:char(20),QTE:numeric(9,3)`.")
    ap.add_argument("--index", action="append", default=[],
                    help="Index attendu, repetable : `[unique:]NOM=col1,col2`. "
                         "`<TABLE>_ID` est ajoute d'office en DERNIERE position.")
    ap.add_argument("--since", default=None,
                    help="Instant de lancement de la synchro (ISO `AAAA-MM-JJTHH:MM:SS`). "
                         "Une table `<TABLE>_oldcolumns` creee a partir de cet instant "
                         "vient de CETTE synchro : la perte devient bloquante.")
    ap.add_argument("--lignes-avant", type=int, default=None,
                    help="Nombre de lignes de la table AVANT la synchro. Moins de lignes "
                         "apres est une anomalie bloquante (`lignes_perdues`). Sans cette "
                         "option, une table vide est seulement signalee.")
    ap.add_argument("--dictionnaire", action="append", default=[],
                    help="Dictionnaire `.dhsd` qui declare la table, repetable : le "
                         "standard ET sa surcharge `<dict>u.dhsd`. Rend les colonnes que la "
                         "base porte et qu'AUCUN de ces dictionnaires ne declare.")
    ap.add_argument("--copie-deployee", default=None, metavar="REPERTOIRE",
                    help="Repertoire de la base qui porte fhsql.dhfi (le chemin SQL de la "
                         "base dans Harmony). Chaque --dictionnaire y est confronte au fichier "
                         "de meme nom : absent, ou different (champs, 4e drapeaux), c'est dit "
                         "en information.")
    ap.add_argument("--full", action="store_true",
                    help="Sort le detail complet : toutes les colonnes de la table et "
                         "les index sous forme structuree, et avec --dictionnaire la Nature "
                         "de chaque colonne declaree a cote de son type ; sans --table, les "
                         "listes des tables hors dictionnaires et absentes de la base.")
    args = ap.parse_args()

    if not args.trusted:
        _fail("-E (authentification Windows) est obligatoire. Ce script n'accepte "
              "aucun mot de passe en ligne de commande : il finirait dans "
              "l'historique du shell. Pour une base en authentification SQL, faire "
              "la verification depuis une session sqlcmd deja authentifiee.")

    if args.table is None and not args.dictionnaire:
        _fail("--table est obligatoire sans --dictionnaire. Avec --dictionnaire, sans "
              "--table, chaque table declaree et presente en base est confrontee.")
    if args.table is None and (args.expect or args.index or args.since
                               or args.lignes_avant is not None):
        _fail("--expect, --index, --since et --lignes-avant portent sur UNE table : "
              "donner --table.")
    if args.copie_deployee is not None and not args.dictionnaire:
        _fail("--copie-deployee confronte les --dictionnaire a leur copie : en donner au "
              "moins un.")
    if args.copie_deployee is not None and not os.path.isdir(args.copie_deployee):
        _fail("Repertoire --copie-deployee introuvable : %r." % args.copie_deployee)

    table = args.table.strip() if args.table is not None else None
    if table is not None and not IDENTIFIANT.match(table):
        _fail("Nom de table invalide : %r. Attendu un identifiant SQL simple "
              "(lettres, chiffres, `_`)." % args.table)

    if args.since and not re.match(r"^\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}(:\d{2})?)?$",
                                   args.since.strip()):
        _fail("Format --since invalide : %r. Attendu `AAAA-MM-JJ` ou "
              "`AAAA-MM-JJTHH:MM:SS`." % args.since)
    depuis = args.since.strip().replace(" ", "T") if args.since else None

    attendues = parser_expect(args.expect)
    for a in attendues:
        if not IDENTIFIANT.match(a["colonne"]):
            _fail("Nom de colonne invalide dans --expect : %r." % a["colonne"])
    index_attendus = [parser_index(v) for v in args.index]

    def runner(requete):
        return _run(args.server, args.database, requete)

    if args.lignes_avant is not None and args.lignes_avant < 0:
        _fail("--lignes-avant doit etre un nombre positif ou nul : %r." % args.lignes_avant)

    # Les dictionnaires se lisent AVANT toute requete : un chemin faux est une erreur
    # d'usage (exit 2), pas une verification a moitie faite.
    dictionnaires = None
    if args.dictionnaire:
        for chemin in args.dictionnaire:
            if not os.path.isfile(chemin):
                _fail("Dictionnaire introuvable : %r." % chemin)
        try:
            dictionnaires = lire_dictionnaires(args.dictionnaire)
            copies = (comparer_copies_deployees(args.dictionnaire, args.copie_deployee)
                      if args.copie_deployee is not None else [])
        except OSError as e:
            _fail("Dictionnaire illisible : %s" % e)

    if table is None:
        # Une seule requete, sur tout le catalogue : un delai plus large que celui d'une table.
        resultat = verifier_global(lambda q: _run(args.server, args.database, q, timeout=600),
                                   dictionnaires, args.full, args.server, args.database)
    else:
        resultat = verifier(runner, table, attendues, index_attendus, depuis, args.full,
                            args.lignes_avant, dictionnaires)
        resultat["serveur"] = args.server
        resultat["base"] = args.database
    if dictionnaires is not None:
        resultat["informations"].extend(copies)

    json.dump(resultat, sys.stdout, indent=2, ensure_ascii=False)
    print()
    sys.exit(0 if resultat["succes"] else 1)


if __name__ == "__main__":
    main()
