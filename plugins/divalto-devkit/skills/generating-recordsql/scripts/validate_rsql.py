#!/usr/bin/env python3
"""Valide un fichier RecordSql (.dhsq) contre les regles RSQ01-RSQ10.

RSQ01 (error)   : filtre multi-dossier '.Dos = MZ.Dos' dans WHERE (warning si un commentaire du
                  RecordSql, ou l'en-tete Divalto Search, annonce la lecture de tous les dossiers)
RSQ02 (warning) : OverWrittenBy present dans DictionarySql
RSQ03           : nom RecordSql coherent (error si vide, warning si divergent des tokens)
RSQ04 (error)   : sections SELECT et FROM presentes, dans chaque RecordSql
RSQ05 (warning) : DefaultDictionary present et coherent
RSQ06 (error)   : encodage ISO-8859-1 + CRLF
RSQ07 (warning) : coherence FROM/WHERE -- chaque table implicite dans FROM doit avoir une ref dans WHERE
RSQ08 (warning) : syntaxe LEFT JOIN bien formee -- 'LEFT JOIN <table> [alias] ON <condition>'
RSQ09 (error)   : un lien USING aiguille (`SwitchSql R.Champ`) sur un record R que le RecordSql ne
                  declare pas en Public Record -- lu dans le dictionnaire de jointures (.dhsj)
RSQ10 (error)   : `Case Nom()` -- un Case sans parametre se declare sans parentheses

Usage:
    py generating-recordsql/scripts/validate_rsql.py --path "chemin/fichier.dhsq"

    Avec tokens (pour verifications croisees) :
    py generating-recordsql/scripts/validate_rsql.py --path "chemin/fichier.dhsq" --tokens tokens.json

Sortie JSON: {path, valid, errors[], warnings[], summary, non_verifie[], ecartes[]}
Sur une surcharge (`OverWrite=`), RSQ02, RSQ04, RSQ05 et les deux controles RSQ01 sont ecartes,
et `ecartes` dit pourquoi. `--search-dir` : ou chercher les dictionnaires.
Exit codes: 0 = valide (avertissements possibles), 1 = invalide (au moins une erreur), 2 = pas de verdict (erreur d'utilisation, fichier introuvable ou illisible)
"""

import argparse
import json
import os
import re
import sys


def _lignes(texte):
    """Lignes coupees sur LF (CRLF compris) seulement, comme l'outil de lecture et Grep les
    numerotent. str.splitlines() coupe aussi sur 0x85 -- une ellipse saisie sous Windows dans un
    commentaire --, 0x0B, 0x0C, 0x1C a 0x1E et un CR nu : la suite d'un commentaire passait pour
    du code, et les numeros de ligne qui suivent etaient decales (#746)."""
    lignes = texte.replace("\r\n", "\n").split("\n")
    if lignes and lignes[-1] == "":
        lignes.pop()
    return lignes


def read_file(path):
    """Lit le fichier en essayant ISO-8859-1 puis UTF-8."""
    for enc in ('iso-8859-1', 'utf-8'):
        try:
            with open(path, 'r', encoding=enc) as f:
                return f.read(), enc
        except (UnicodeDecodeError, UnicodeError):
            continue
        except OSError as e:          # repertoire, droits : pas de verdict
            print(f"Erreur: impossible de lire '{path}' : {e}", file=sys.stderr)
            return None, None
    print(f"Erreur: impossible de lire '{path}' (encodage inconnu)", file=sys.stderr)
    return None, None


# Filtres dossier du standard X.13 : `X.Dos = MZ.Dos` (casse libre ; aussi `MZ.DosCpt`...),
# `#DOSCOMMUN` (les branches d'un aiguillage `SwitchSql` portent l'un ou l'autre), et le dossier
# passe en parametre (`X.Dos = Dos`). `X.Dos = Y.Dos` est une jointure, pas un filtre -- sauf si Y est
# un Public Record du RecordSql, une valeur comme MZ (`T000.Dos = XQ.Dos`, a5rsetlgescom.dhsq).
_FILTRE_DOSSIER = re.compile(r"mz\.dos\w*|#doscommun|\.dos\s*=\s*(?![$#]?\w+\s*\.)[A-Za-z_$#(]", re.IGNORECASE)
_DOS_D_UN_RECORD = re.compile(r"\.dos\s*=\s*([A-Za-z_]\w*)\s*\.\s*dos\w*", re.IGNORECASE)
# Absence voulue, declaree par un commentaire du <WHERE> (le standard : `;!Pas de MZ.Dos car ...`).
_ABSENCE_DOSSIER_DECLAREE = re.compile(r"^\s*;.*\bpas de mz\.dos\b", re.IGNORECASE)
# Lecture de tous les dossiers annoncee, sans la marque ci-dessus : RSQ01 passe en avertissement. Formes
# du standard X.13 : le Comment= du RecordSql (« DetailHistRec sur tous les dossiers », rcrsrec.dhsq ;
# « ... dans tous les dossier », rcrstab.dhsq), le commentaire juste au-dessus (« ;pour recherche selon
# ID en multi-dossier », gtrspce.dhsq), et l'en-tete d'un fichier de Divalto Search. Le nom seul ne
# compte pas : au standard, `T000_All` veut dire « tous les champs ».
_TOUS_LES_DOSSIERS = re.compile(r"\btous\s+les\s+dossiers?\b|\bmulti[\s-]?dossiers?\b", re.IGNORECASE)
_DIVALTO_SEARCH = re.compile(r"RecordSQL\s+pour\s+Divalto\s+Search", re.IGNORECASE)


def _lecture_annoncee(lines, i):
    """Ce qui annonce que le RecordSql de la ligne `i` (1-based) lit tous les dossiers, ou None :
    son `Comment=`, ou le bloc de commentaires juste au-dessus de sa balise (lignes vides sautees)."""
    entete = re.search(r"""\bcomment\s*=\s*(["'])(.*?)\1""", lines[i - 1], re.IGNORECASE)
    if entete and _TOUS_LES_DOSSIERS.search(entete.group(2)):
        return "Comment du RecordSql : " + entete.group(2).strip()
    j = i - 2
    while j >= 0 and (not lines[j].strip() or lines[j].lstrip().startswith(";")):
        if _TOUS_LES_DOSSIERS.search(lines[j]):
            return "commentaire ligne %d : %s" % (j + 1, lines[j].strip().lstrip(";*").strip())
        j -= 1
    return None


# Repertoires ou chercher un dictionnaire, apres celui du fichier (option --search-dir). Ce qui
# n'est trouve nulle part ne fait pas conclure : c'est rendu dans `non_verifie`.
REPERTOIRES_RECHERCHE = []
NON_VERIFIE = []
_CHAMPS_DES_TABLES = {}


def _est_surcharge(content):
    """Un dictionnaire de surcharge porte `OverWrite=` (non vide) dans son <DictionarySql>."""
    entete = re.search(r"<\s*DictionarySql\b[^>]*>", content, re.IGNORECASE)
    return bool(entete and re.search(r"""\boverwrite\s*=\s*["']?[^"'\s>]""", entete.group(0), re.IGNORECASE))


def _trouver(nom, depuis):
    """Chemin de `nom` (casse ignoree) : repertoire de `depuis`, puis REPERTOIRES_RECHERCHE."""
    cible = os.path.basename(nom).lower()
    for rep in [os.path.dirname(os.path.abspath(depuis))] + REPERTOIRES_RECHERCHE:
        try:
            for n in os.listdir(rep):
                if n.lower() == cible:
                    return os.path.join(rep, n)
        except OSError:
            pass
    return None


def _champs_des_tables(chemin):
    """{TABLE: {CHAMP}} des blocs [TABLE] d'un .dhsd (noms en majuscules)."""
    if chemin not in _CHAMPS_DES_TABLES:
        # Seul le [CHAMPS] d'un bloc [TABLE] compte : un [INDEX] a aussi le sien.
        tables, table, dans_table, dans_champs = {}, None, False, False
        try:
            with open(chemin, encoding="iso-8859-1") as f:
                for ligne in f:
                    s = ligne.strip()
                    u = s.upper()
                    if u == "[TABLE]":
                        table, dans_table, dans_champs = None, True, False
                    elif u == "[CHAMPS]":
                        dans_champs = dans_table and table is not None
                    elif u == "[/CHAMPS]":
                        dans_champs = False
                    elif u.startswith("["):
                        dans_table = dans_champs = False
                    elif dans_table and s[:4].lower() == "nom=":
                        nom = s[4:].split(",")[0].strip().upper()
                        if dans_champs:
                            tables[table].add(nom)
                        elif table is None and nom:
                            table = nom
                            tables.setdefault(table, set())
        except OSError:
            pass
        _CHAMPS_DES_TABLES[chemin] = tables
    return _CHAMPS_DES_TABLES[chemin]


def _tables_sans_dos(tables, defaut, path):
    """(toutes les tables du FROM sont connues et aucune n'a de champ Dos, raison si inconnu).
    `tables` : [(dictionnaire ou None, table)]."""
    if not tables:
        return False, None
    inconnues = []
    for dico, table in tables:
        nom = dico or defaut
        chemin = _trouver(nom, path) if nom and path else None
        champs = _champs_des_tables(chemin).get(table.upper()) if chemin else None
        if champs is None:
            inconnues.append(f"{table} ({nom or 'dictionnaire inconnu'})")
        elif "DOS" in champs:
            return False, None
    if inconnues:
        return False, "table(s) introuvable(s) dans un dictionnaire : " + ", ".join(inconnues) + " (option --search-dir)"
    return True, None


def _sans_commentaire(ligne):
    """La ligne sans son commentaire de fin (`;` hors chaine)."""
    quote = None
    for i, ch in enumerate(ligne):
        if quote:
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
        elif ch == ';':
            return ligne[:i]
    return ligne


def check_r01_filtre_dos(content, lines, path=None):
    """RSQ01: chaque WHERE filtre le dossier (ERREUR). Muet sur une surcharge (`OverWrite=` du
    <DictionarySql> : d'apres la documentation, ses criteres s'ajoutent a ceux du standard par un
    ET), sur un WHERE dont un commentaire declare l'absence voulue (`; Pas de MZ.Dos : <raison>`),
    et quand aucune table du FROM n'a de champ Dos (table d'echange, de log, commune) -- lu au
    dictionnaire ; dictionnaire ou table introuvable : `non_verifie`. Avertissement, et non erreur,
    quand la lecture de tous les dossiers est annoncee sans la marque (`_lecture_annoncee`, fichier
    de Divalto Search)."""
    findings = []
    if _est_surcharge(content):
        return findings
    defaut = re.search(r"""defaultDictionary\s*=\s*["']?([\w.\-]+\.dhsd)""", content, re.IGNORECASE)
    defaut = defaut.group(1) if defaut else None

    # Trouver toutes les sections <WHERE>, et les tables du <FROM> de chaque RecordSql
    in_where = in_from = False
    where_start = 0
    has_dos_filter = False
    tables = []
    # Public Record visibles : ceux d'avant le premier <RecordSql>, puis ceux du RecordSql courant.
    publics_globaux, publics, dans_recordsql = set(), set(), False
    # Intention de lire tous les dossiers, ecrite mais pas declaree par la marque : avertissement.
    divalto_search = any(_DIVALTO_SEARCH.search(l) for l in lines[:15] if l.lstrip().startswith(";"))
    intention = None

    def constat():
        sans_dos, raison = _tables_sans_dos(tables, defaut, path)
        if sans_dos:
            return
        if raison:
            NON_VERIFIE.append({"rule": "RSQ01", "line": where_start,
                                "raison": "WHERE sans filtre dossier, mais " + raison})
            return
        annonce = intention or ("fichier de Divalto Search (en-tete « RecordSQL pour Divalto Search »)"
                                if divalto_search else None)
        if annonce:
            findings.append({
                "rule": "RSQ01",
                "severity": "warning",
                "line": where_start,
                "message": ("Filtre multi-dossier absent de la section WHERE, lecture de tous les dossiers "
                            f"annoncee ({annonce}) ; la declarer dans le WHERE : ; Pas de MZ.Dos : <raison>"),
                "context": f"<WHERE> a la ligne {where_start}",
            })
            return
        findings.append({
            "rule": "RSQ01",
            "severity": "error",
            "line": where_start,
            "message": ("Filtre multi-dossier absent de la section WHERE (X.Dos = MZ.Dos, #DOSCOMMUN, "
                        "X.Dos = <parametre>) ; si c'est voulu, le declarer : ; Pas de MZ.Dos : <raison>"),
            "context": f"<WHERE> a la ligne {where_start}",
        })

    for i, line in enumerate(lines, 1):
        stripped = line.strip()

        # La fin d'un WHERE se juge avant de suivre la balise suivante : un <RecordSql> qui
        # suit vide la liste des tables du FROM.
        if in_where and (stripped.startswith('<ORDERBY>') or stripped.startswith('<') and '>' in stripped and not stripped.upper().startswith('<WHERE')):
            if not has_dos_filter:
                constat()
            in_where = False

        if re.match(r"<\s*recordsql\b", stripped, re.IGNORECASE):
            tables = []
            publics, dans_recordsql = set(publics_globaux), True
            intention = _lecture_annoncee(lines, i)
        public = _PUBLIC_RECORD.match(_sans_commentaire(stripped))
        if public:
            nom_public = (public.group(2) or public.group(1)).upper()
            (publics if dans_recordsql else publics_globaux).add(nom_public)
        if stripped.startswith('<'):
            in_from = bool(re.match(r"<\s*from\b", stripped, re.IGNORECASE))
        elif in_from:
            code = _sans_commentaire(stripped).split()
            if code and not stripped.startswith(';'):
                dico = code[0] if code[0].lower().endswith('.dhsd') else None
                table = code[1] if dico and len(code) > 1 else (None if dico else code[0])
                if table and re.match(r'^[A-Za-z_]\w*$', table):
                    tables.append((dico, table))

        # Casse libre : le standard X.13 ecrit aussi `<Where>` (661) et `<where>` (236).
        if stripped.upper().startswith('<WHERE>'):
            in_where = True
            where_start = i
            has_dos_filter = False
            continue

        if stripped.startswith('<') and '>' in stripped:
            continue

        if in_where:
            if stripped.startswith(';'):
                has_dos_filter = has_dos_filter or bool(_ABSENCE_DOSSIER_DECLAREE.match(stripped))
            elif _FILTRE_DOSSIER.search(_sans_commentaire(stripped)):
                has_dos_filter = True
            elif any(m.group(1).upper() in publics and m.group(1).upper() not in {t.upper() for _, t in tables}
                     for m in _DOS_D_UN_RECORD.finditer(_sans_commentaire(stripped))):
                has_dos_filter = True

    # Fin de fichier avec WHERE encore ouvert
    if in_where and not has_dos_filter:
        constat()

    return findings


def check_r02_overwrittenby(content, lines):
    """RSQ02: OverWrittenBy doit etre present dans le DictionarySql (WARNING)."""
    findings = []

    has_overwrittenby = False
    for i, line in enumerate(lines, 1):
        if 'overwrittenby=' in line.lower() or 'overwrittenby =' in line.lower():
            has_overwrittenby = True
            break

    if not has_overwrittenby:
        findings.append({
            "rule": "RSQ02",
            "severity": "warning",
            "line": 1,
            "message": "OverWrittenBy absent: la surcharge utilisateur est impossible",
            "context": "Ligne <DictionarySql>",
        })

    return findings


def check_r03_recordsql_name(content, lines, tokens=None):
    """RSQ03: Verifications sur les noms RecordSql (WARNING/ERREUR selon contexte)."""
    findings = []

    # Extraire tous les Name= du fichier
    # `\S*` et non `\S+` : avec `+`, un `Name=` reellement vide ne matchait pas du
    # tout et la regle restait muette sur le cas qu'elle annonce.
    # Espaces admis autour du `=` : le standard ecrit `Name= ScenarioApiCRM` (a5rsapicrm.dhsq).
    # Le mot qui suit n'est le nom que s'il n'est pas lui-meme un attribut (`Name= Comment=...`
    # est un nom vide).
    names = ["" if "=" in n else n
             for n in re.findall(r'<RecordSql\s+Name\s*=[ \t]*([^\s>]*)', content, re.IGNORECASE)]

    for name in names:
        # Verifier que le nom n'est pas vide
        if not name or name == '""':
            findings.append({
                "rule": "RSQ03",
                "severity": "error",
                "line": 1,
                "message": "Nom du RecordSql vide",
                "context": "<RecordSql Name=...>",
            })

    # Si tokens fournis, verifier coherence
    if tokens:
        expected_name = tokens.get("NomVue")
        if expected_name and names and names[0] != expected_name:
            findings.append({
                "rule": "RSQ03",
                "severity": "warning",
                "line": 1,
                "message": f"Nom RecordSql '{names[0]}' ne correspond pas au NomVue attendu '{expected_name}'",
                "context": f"<RecordSql Name={names[0]}>",
            })

    return findings


def _blocs_recordsql(lines):
    """[(ligne de debut, nom, lignes du bloc)] : un bloc par <RecordSql>. Sans <RecordSql>, le fichier
    entier fait un seul bloc."""
    blocs = []
    for i, line in enumerate(lines, 1):
        m = re.match(r"""\s*<\s*recordsql\b[^>]*?\bname\s*=\s*["']?([\w\-]*)""", line, re.IGNORECASE)
        if m or re.match(r"\s*<\s*recordsql\b", line, re.IGNORECASE):
            blocs.append((i, m.group(1) if m else "", []))
        if blocs:
            blocs[-1][2].append((i, line))
    return blocs or [(1, "", list(enumerate(lines, 1)))]


def check_r04_select_from(content, lines):
    """RSQ04: Les sections SELECT et FROM doivent etre presentes dans CHAQUE RecordSql (ERREUR).
    Balises en casse libre : le standard ecrit `<Select>` et `<From ReadOnly>`."""
    findings = []

    for debut, nom, bloc in _blocs_recordsql(lines):
        code = [_sans_commentaire(l) for _, l in bloc]
        has_select = any(re.match(r"\s*<\s*select\b", l, re.IGNORECASE) for l in code)
        has_from = any(re.match(r"\s*<\s*from\b", l, re.IGNORECASE) for l in code)
        for present, section in ((has_select, "<SELECT>"), (has_from, "<FROM>")):
            if not present:
                findings.append({
                    "rule": "RSQ04",
                    "severity": "error",
                    "line": debut,
                    "message": f"Section {section} manquante" + (f" dans le RecordSql {nom}" if nom else ""),
                    "context": "Structure RecordSql",
                })

    return findings


def check_r05_dictionary(content, lines, tokens=None):
    """RSQ05: DefaultDictionary doit etre present et correct (WARNING)."""
    findings = []

    # Casse libre : 161 des 267 .dhsq du standard ecrivent `defaultDictionary=`.
    match = re.search(r"""DefaultDictionary\s*=\s*["']?([\w.\-]+)""", content, re.IGNORECASE)
    if not match:
        findings.append({
            "rule": "RSQ05",
            "severity": "warning",
            "line": 1,
            "message": "DefaultDictionary absent dans <DictionarySql>",
            "context": "Ligne <DictionarySql>",
        })
    elif tokens:
        expected_dict = tokens.get("DICT", "") + ".dhsd"
        actual_dict = match.group(1)
        if actual_dict.lower() != expected_dict.lower():
            findings.append({
                "rule": "RSQ05",
                "severity": "warning",
                "line": 1,
                "message": f"DefaultDictionary '{actual_dict}' ne correspond pas au dictionnaire attendu '{expected_dict}'",
                "context": f"DefaultDictionary={actual_dict}",
            })

    return findings


def check_r06_encoding(path):
    """RSQ06: Le fichier doit etre en ISO-8859-1 + CRLF (ERREUR)."""
    findings = []

    with open(path, 'rb') as f:
        raw = f.read()

    # Verifier CRLF
    has_lf_only = b'\n' in raw and b'\r\n' not in raw
    has_mixed = b'\r\n' in raw and raw.replace(b'\r\n', b'').count(b'\n') > 0

    if has_lf_only:
        findings.append({
            "rule": "RSQ06",
            "severity": "error",
            "line": 0,
            "message": "Fins de ligne LF detectees (attendu: CRLF)",
            "context": "Encodage fichier",
        })
    elif has_mixed:
        findings.append({
            "rule": "RSQ06",
            "severity": "error",
            "line": 0,
            "message": "Fins de ligne mixtes LF/CRLF detectees (attendu: CRLF uniquement)",
            "context": "Encodage fichier",
        })

    # Verifier pas de BOM UTF-8
    if raw.startswith(b'\xef\xbb\xbf'):
        findings.append({
            "rule": "RSQ06",
            "severity": "error",
            "line": 0,
            "message": "BOM UTF-8 detecte (le fichier doit etre en ISO-8859-1)",
            "context": "Encodage fichier",
        })

    # Verifier les sequences UTF-8 multi-octets (signe de non-ISO-8859-1)
    # Les octets 0xC0-0xFF suivis de 0x80-0xBF sont des sequences UTF-8
    i = 0
    while i < len(raw):
        b = raw[i]
        if 0xC0 <= b <= 0xDF and i + 1 < len(raw) and 0x80 <= raw[i + 1] <= 0xBF:
            findings.append({
                "rule": "RSQ06",
                "severity": "error",
                "line": 0,
                "message": f"Sequence UTF-8 multi-octets detectee a l'offset {i} (attendu: ISO-8859-1)",
                "context": "Encodage fichier",
            })
            break  # Un seul rapport suffit
        i += 1

    return findings


def check_r07_from_where_coherence(content, lines):
    """RSQ07: Chaque table implicite dans <FROM> doit apparaitre dans <WHERE> (warning).

    Heuristique : on extrait les noms de tables declarees dans FROM (hors LEFT JOIN),
    on saute la table principale (premiere), puis on verifie que chaque autre apparait
    dans WHERE sous la forme '<table>.' (condition de jointure). Chaque RecordSql du fichier est
    juge sur son propre FROM et son propre WHERE ; une section s'arrete a la balise suivante (une
    section `<LeftJoin>` n'est pas le FROM).
    """
    findings = []

    for debut, nom, bloc in _blocs_recordsql(lines):
        section, tables, where_body = None, [], []
        for _, line in bloc:
            stripped = line.strip()
            if stripped.startswith('<'):
                m = re.match(r"<\s*(\w+)", stripped)
                section = m.group(1).upper() if m else None
                continue
            if not stripped or stripped.startswith(';'):
                continue
            if section == "WHERE":
                where_body.append(_sans_commentaire(line))
            elif section == "FROM":
                upper = stripped.upper()
                if upper.startswith('LEFT JOIN') or upper.startswith('INNER JOIN') \
                        or upper.startswith('RIGHT JOIN') or upper.startswith('CROSS JOIN'):
                    continue
                # La suite d'une condition de jointure ecrite a la ligne (ON / AND / OR) n'est pas une table.
                if re.match(r"(ON|AND|OR)\b", upper):
                    continue
                parts = _sans_commentaire(stripped).split()
                if parts and re.match(r'^[A-Za-z_]\w*$', parts[0]):
                    tables.append(parts[0])
        if not where_body:
            continue
        texte_where = "\n".join(where_body)
        for table in tables[1:]:
            if not re.search(r'\b' + re.escape(table) + r'\.', texte_where, re.IGNORECASE):
                findings.append({
                    "rule": "RSQ07",
                    "severity": "warning",
                    "line": debut,
                    "message": f"Table '{table}' declaree dans <FROM> sans condition de jointure dans <WHERE>",
                    "context": f"Jointure implicite : {table}",
                })

    return findings


def check_r08_left_join_syntax(content, lines):
    """RSQ08: LEFT JOIN bien forme -- 'LEFT JOIN <table> [alias] ON <condition>' (warning)."""
    findings = []

    for i, line in enumerate(lines, 1):
        stripped = _sans_commentaire(line).strip()
        if not re.search(r'\bLEFT\s+JOIN\b', stripped, re.IGNORECASE):
            continue
        # Le ON peut suivre a la ligne (le standard l'ecrit ainsi dans ses sous-requetes SQL) : la
        # ligne suivante ne compte que si elle COMMENCE par ON -- un autre LEFT JOIN ... ON qui suit ne
        # couvre pas celui-ci.
        motif = r'LEFT\s+JOIN\s+[\w$.]+(?:\s+(?:AS\s+)?(?!ON\b)[A-Za-z_]\w*)?\s+ON\s+\S'
        suite = next((_sans_commentaire(l).strip() for l in lines[i:]
                      if _sans_commentaire(l).strip()), "")
        bien_forme = re.search(motif, stripped, re.IGNORECASE) or (
            re.search(r'LEFT\s+JOIN\s+[\w$.]+(?:\s+(?:AS\s+)?(?!ON\b)[A-Za-z_]\w*)?\s*$', stripped, re.IGNORECASE)
            and re.match(r'ON\s+\S', suite, re.IGNORECASE))
        if not bien_forme:
            findings.append({
                "rule": "RSQ08",
                "severity": "warning",
                "line": i,
                "message": "LEFT JOIN mal forme : attendu 'LEFT JOIN <table> [alias] ON <condition>'",
                "context": stripped[:100],
            })

    return findings


def check_public_record_mz(content, lines):
    """Verifier que Public Record A5DD.dhsd MZ est present (WARNING) -- seulement si le fichier
    emploie `MZ.` : sans `MZ.`, la declaration ne sert a rien."""
    findings = []

    emploie_mz = any(re.search(r'\bMZ\.', _sans_commentaire(line), re.IGNORECASE)
                     for line in lines if not line.lstrip().startswith(';'))
    has_mz = any(
        re.search(r'Public\s+Record\s+[\'"]?A5DD\.dhsd[\'"]?\s+MZ', line, re.IGNORECASE)
        for line in lines if not line.lstrip().startswith(';')
    )

    if emploie_mz and not has_mz:
        findings.append({
            "rule": "RSQ01",
            "severity": "warning",
            "line": 1,
            "message": "Public Record A5DD.dhsd MZ absent (necessaire pour MZ.Dos dans le filtre WHERE)",
            "context": "Declaration MZ",
        })

    return findings


# RSQ09 -- un lien `USING` dont le cas, dans le dictionnaire de jointures (.dhsj), aiguille par
# `SwitchSql Record.Champ(n)` sur un record que le RecordSql appelant ne declare pas en
# `Public Record` (la documentation : « Record etant obligatoirement un record public »).
# Dictionnaire qui declare chaque selecteur dans le standard X.13 (mesure sur ses 267 .dhsq) :
_DICO_SELECTEUR = {"T000": "'GTFDD.dhsd' T000", "CZ": "'CCFDD.dhsd' CZ", "COSOCXP": "'COFDD.dhsd' COSOCXP",
                   "DOSOCXP": "'DOFDD.dhsd' DOSOCXP", "GMSOCXP": "'GMFDD.dhsd' GMSOCXP",
                   "QUSOCXP": "'QUFDD.dhsd' QUSOCXP", "PSOC_COMMUN": "'PPFDD.dhsd' PSOC PSOC_COMMUN",
                   "SOCCRM_COMMUN": "'GTFDD.dhsd' SOCCRM SOCCRM_COMMUN"}
_BALISE_JOINTURE = re.compile(r"^\s*<\s*(?:join01|join|leftjoin|rightjoin|fulljoin|crossjoin)\b", re.IGNORECASE)
# `Public Record <dict> <record> [<instance>]` : le nom visible est l'instance si elle est donnee.
_PUBLIC_RECORD = re.compile(r"""^\s*public\s+record\s+["']?[\w.\-]+?\.dhsd["']?\s+([A-Za-z_]\w*)(?:\s+([A-Za-z_]\w*))?""",
                            re.IGNORECASE)
_AIGUILLAGES = {}


def _aiguillages(chemin):
    """{(TABLE, CAS): [(RECORD, ligne)]} des cas d'un .dhsj, et de sa surcharge (OverWrittenBy=)
    quand on la trouve : un lien ajoute par le partenaire y vit."""
    if chemin in _AIGUILLAGES:
        return _AIGUILLAGES[chemin]
    cas, table, courant, surcharge = {}, None, None, None
    _AIGUILLAGES[chemin] = cas
    try:
        with open(chemin, encoding="iso-8859-1", newline="") as f:
            texte = f.read()
    except OSError:
        texte = ""
    for n, brut in enumerate(_lignes(texte), 1):
        code = _sans_commentaire(brut)
        m = re.search(r"""<\s*DictionaryJoinSql\b[^>]*\boverwrittenby\s*=\s*["']?([\w.\-]+)""", code, re.IGNORECASE)
        if m:
            surcharge = m.group(1)
        m = re.match(r"""^\s*<\s*join\s+table\s*=\s*["']?([A-Za-z_]\w*)""", code, re.IGNORECASE)
        if m:
            table, courant = m.group(1).upper(), None
            continue
        if code.lstrip().startswith("<"):
            courant = None
            continue
        m = re.match(r"^\s*case\s+([A-Za-z_]\w*)\s*(?:\([^)]*\))?\s*$", code, re.IGNORECASE)
        if m and table:
            courant = cas.setdefault((table, m.group(1).upper()), [])
            continue
        m = re.match(r"^\s*switchsql\s+([A-Za-z_]\w*)\s*\.", code, re.IGNORECASE)
        if m and courant is not None:
            courant.append((m.group(1).upper(), n))
    if surcharge:
        autre = _trouver(surcharge, chemin)
        if autre and autre != chemin:
            for cle, val in _aiguillages(autre).items():
                cas.setdefault(cle, val)
    return cas


def _recordsqls(lines):
    """[{nom, ligne, publics{NOM}, usings[(ligne, dico, table, cas)]}] d'un dictionnaire de RecordSql."""
    out = []
    rs = None
    join = None

    def clore(rs, join):
        # Une section de jointure peut porter plusieurs `case X` / `USING ...` sur la meme table
        # (le standard l'ecrit ainsi) : chaque USING est lu, la table est celle de tete de section.
        if join is not None and rs is not None:
            texte = " ".join(c for _, c in join[1])
            tete = re.search(r"\b(?:using|case)\b", texte, re.IGNORECASE)
            if tete:
                toks = texte[:tete.start()].replace("'", " ").replace('"', " ").split()
                dico = toks.pop(0) if toks and toks[0].lower().endswith(".dhsd") else None
                if toks:
                    # La ligne rendue est celle du USING : une section peut en porter plusieurs.
                    debuts, pos = [], 0
                    for n, c in join[1]:
                        debuts.append((pos, n))
                        pos += len(c) + 1
                    for m in re.finditer(r"\busing\s+([A-Za-z_]\w*)", texte, re.IGNORECASE):
                        ligne = [n for p, n in debuts if p <= m.start()][-1]
                        rs["usings"].append((ligne, dico, toks[0].upper(), m.group(1)))

    for i, brut in enumerate(lines, 1):
        code = _sans_commentaire(brut)
        if code.lstrip().startswith("<"):
            clore(rs, join)
            join = None
            m = re.match(r"^\s*<\s*recordsql\b([^>]*)", code, re.IGNORECASE)
            if m:
                nom = re.search(r"""\bname\s*=\s*["']?([\w\-]+)""", m.group(1), re.IGNORECASE)
                rs = {"nom": nom.group(1) if nom else "?", "ligne": i, "publics": set(), "usings": []}
                out.append(rs)
            elif _BALISE_JOINTURE.match(code):
                join = (i, [])
            continue
        m = _PUBLIC_RECORD.match(code)
        if m and rs is not None:
            rs["publics"].add((m.group(2) or m.group(1)).upper())
        elif join is not None and code.strip():
            join[1].append((i, code.strip()))
    clore(rs, join)
    return out


def check_r09_using_switchsql(content, lines, path=None):
    """RSQ09 (ERREUR) : un lien USING aiguille (`SwitchSql R.Champ`) sur un record R que le
    RecordSql ne declare pas en Public Record. Sur une surcharge, un RecordSql qui surcharge un
    RecordSql du standard herite de ses Public Record : on les lit dans le dictionnaire surcharge.
    Dictionnaire de jointures, ou dictionnaire surcharge, introuvable : `non_verifie`."""
    findings = []
    defaut = re.search(r"""defaultDictionary\s*=\s*["']?([\w.\-]+\.dhsd)""", content, re.IGNORECASE)
    defaut = defaut.group(1) if defaut else None
    herites, raison_herite = None, None
    if _est_surcharge(content):
        cible = re.search(r"""<\s*DictionarySql\b[^>]*\boverwrite\s*=\s*["']?([\w.\-]+)""", content, re.IGNORECASE)
        chemin_std = _trouver(cible.group(1), path) if cible and path else None
        if chemin_std:
            texte_std, _ = read_file(chemin_std)
            herites = {r["nom"].upper(): r["publics"] for r in _recordsqls(_lignes(texte_std or ""))}
            if not defaut:
                d = re.search(r"""defaultDictionary\s*=\s*["']?([\w.\-]+\.dhsd)""", texte_std or "", re.IGNORECASE)
                defaut = d.group(1) if d else None
        else:
            raison_herite = f"dictionnaire surcharge {cible.group(1) if cible else '?'} introuvable (option --search-dir)"
    introuvables = {}
    for rs in _recordsqls(lines):
        for ligne, dico, table, cas in rs["usings"]:
            nom = dico or defaut
            if not nom:
                # Ni prefixe ni dictionnaire par defaut lisible (surcharge dont le standard est
                # introuvable) : le lien n'est pas juge -- et le rapport le dit.
                NON_VERIFIE.append({"rule": "RSQ09", "line": ligne,
                                    "raison": f"lien USING {cas} : dictionnaire de jointures inconnu (ni prefixe, "
                                              "ni DefaultDictionary lisible) ; " + (raison_herite or "")})
                continue
            dhsj = os.path.splitext(os.path.basename(nom))[0] + ".dhsj"
            chemin = _trouver(dhsj, path) if path else None
            if not chemin:
                introuvables.setdefault(dhsj, []).append(ligne)
                continue
            for record, l_sw in _aiguillages(chemin).get((table, cas.upper()), []):
                if record in rs["publics"]:
                    continue
                if herites is not None and record in herites.get(rs["nom"].upper(), set()):
                    continue
                decl = _DICO_SELECTEUR.get(record, f"'<dictionnaire qui definit {record}>' {record}")
                message = (f"Lien USING {cas} ({os.path.basename(chemin)}:{l_sw}) : il aiguille sur "
                           f"`SwitchSql {record}.` -- declarer `Public Record {decl}` dans le RecordSql "
                           f"{rs['nom']} ; sans elle, l'erreur de compilation designe le .dhsj, pas ce fichier")
                if raison_herite:
                    NON_VERIFIE.append({"rule": "RSQ09", "line": ligne,
                                        "raison": message + " (s'il surcharge un RecordSql du standard qui la "
                                                  "porte, rien a faire : " + raison_herite + ")"})
                    continue
                findings.append({"rule": "RSQ09", "severity": "error", "line": ligne,
                                 "message": message, "context": f"{table} USING {cas}"})
    for dhsj, ls in introuvables.items():
        NON_VERIFIE.append({"rule": "RSQ09", "line": ls[0],
                            "raison": f"{len(ls)} lien(s) USING : dictionnaire de jointures {dhsj} introuvable, "
                                      "Public Record exiges par leurs SwitchSql non verifies (option --search-dir)"})
    return findings


def check_r10_case_parentheses_vides(content, lines):
    """RSQ10 (ERREUR) : `Case Nom()` -- un Case sans parametre se declare SANS parentheses
    (`Case Actif`) et s'appelle AVEC (`.Where.Actif()`). La grammaire documentee n'admet de
    parentheses que si elles contiennent au moins un `type nom` ; au standard X.13, 2 279 Case sans
    parentheses, aucun a parentheses vides."""
    findings = []
    for i, line in enumerate(lines, 1):
        code = _sans_commentaire(line)
        m = re.match(r"\s*case\s+([A-Za-z_]\w*)\s*\(\s*\)", code, re.IGNORECASE)
        if m:
            findings.append({
                "rule": "RSQ10",
                "severity": "error",
                "line": i,
                "message": (f"Case {m.group(1)}() : un Case sans parametre se declare sans parentheses "
                            f"(`Case {m.group(1)}`) et s'appelle avec (`.Where.{m.group(1)}()`) ; avec des "
                            "parentheses vides, il ne compile pas : la grammaire n'admet de parentheses qu'autour "
                            "d'au moins un parametre type"),
                "context": line.strip()[:100],
            })
    return findings


def validate_rsql(path, tokens=None):
    """Execute toutes les regles de validation."""
    content, encoding = read_file(path)
    if content is None:
        return None

    lines = _lignes(content)

    errors = []
    warnings = []

    # Toutes les regles. Sur une surcharge, celles qui exigent ce que la surcharge interdit ou
    # herite du standard sont ecartees, et le rapport le dit.
    surcharge = _est_surcharge(content)
    del NON_VERIFIE[:]
    all_findings = []
    ecartes = []
    all_findings.extend(check_r01_filtre_dos(content, lines, path))
    if surcharge:
        ecartes = [
            "RSQ01 (filtre dossier) : surcharge -- ses criteres s'ajoutent a ceux du standard par un ET",
            "RSQ01 (Public Record A5DD.dhsd MZ) : surcharge -- un Public Record la ferait echouer (erreur 15)",
            "RSQ02 (OverWrittenBy) : surcharge -- elle porte OverWrite=",
            "RSQ04 (SELECT / FROM) : surcharge -- la section FROM y est interdite (erreur 61)",
            "RSQ05 (DefaultDictionary) : surcharge -- herite du standard",
        ]
    else:
        all_findings.extend(check_public_record_mz(content, lines))
        all_findings.extend(check_r02_overwrittenby(content, lines))
    all_findings.extend(check_r03_recordsql_name(content, lines, tokens))
    if not surcharge:
        all_findings.extend(check_r04_select_from(content, lines))
        all_findings.extend(check_r05_dictionary(content, lines, tokens))
    all_findings.extend(check_r06_encoding(path))
    all_findings.extend(check_r07_from_where_coherence(content, lines))
    all_findings.extend(check_r08_left_join_syntax(content, lines))
    all_findings.extend(check_r09_using_switchsql(content, lines, path))
    all_findings.extend(check_r10_case_parentheses_vides(content, lines))

    for f in all_findings:
        if f["severity"] == "error":
            errors.append(f)
        else:
            warnings.append(f)

    return {
        "path": path,
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "summary": {
            "total": len(errors) + len(warnings),
            "errors": len(errors),
            "warnings": len(warnings),
        },
        # Ce que le validateur n'a pas pu trancher (dictionnaire introuvable) et ce qu'il a
        # ecarte (surcharge) : sans effet sur `valid`.
        "non_verifie": list(NON_VERIFIE),
        "ecartes": ecartes,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Valide un fichier RecordSql (.dhsq) contre les regles RSQ01-RSQ10"
    )
    parser.add_argument("--path", required=True,
                        help="Chemin du fichier .dhsq a valider")
    parser.add_argument("--tokens", default=None,
                        help="Chemin vers le fichier JSON de tokens (pour verifications croisees)")
    parser.add_argument("--search-dir", action="append", default=[], metavar="REP",
                        help="Repertoire ou chercher les dictionnaires (.dhsd, .dhsj), apres celui du "
                             "fichier (repetable). Sert a savoir si une table a un champ Dos, et quel "
                             "record public un lien USING exige ; ce qui n'est trouve nulle part est "
                             "rendu dans `non_verifie`.")

    args = parser.parse_args()
    REPERTOIRES_RECHERCHE[:] = [os.path.abspath(r) for r in args.search_dir]

    if not os.path.isfile(args.path):     # introuvable, ou NUL, un tube : lu vide, juge invalide
        print(f"Fichier non trouve (ou pas un fichier) : {args.path}", file=sys.stderr)
        sys.exit(2)

    tokens = None
    if args.tokens:
        try:
            with open(args.tokens, "r", encoding="utf-8") as f:
                tokens = json.load(f)
        except (OSError, ValueError) as e:
            # Introuvable, repertoire, encodage, JSON invalide : pas de verdict.
            print(f"Erreur lecture tokens : {e}", file=sys.stderr)
            sys.exit(2)
        if not isinstance(tokens, dict):
            print("Erreur lecture tokens : un objet JSON est attendu", file=sys.stderr)
            sys.exit(2)

    report = validate_rsql(args.path, tokens)
    if report is None:
        sys.exit(2)

    json.dump(report, sys.stdout, indent=2, ensure_ascii=False)
    print()
    sys.exit(0 if report["valid"] else 1)


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
