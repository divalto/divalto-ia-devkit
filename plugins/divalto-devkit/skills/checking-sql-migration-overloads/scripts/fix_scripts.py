#!/usr/bin/env python3
"""Corrige les scripts SQL de migration a risque (surcharge zone u).

Pour chaque INSERT `insert into T (cols) values (...)` dont la table T possede
des colonnes specifiques (dico de surcharge) absentes de `cols`, ajoute ces
colonnes a la liste ET leur valeur par defaut typee dans le `values(...)`.

Les scripts corriges sont ECRITS DANS UN DOSSIER A PART (jamais en place), en
conservant l'encodage CP1252 et les balises <execute>. Mode dry-run par defaut
(diff affiche) ; --apply pour ecrire reellement.

Les `insert into T (cols) select ... from ...` sont corriges aussi : les colonnes manquantes
sont ajoutees a la liste ET leur defaut a la fin de la liste du SELECT (une valeur par colonne,
dans l'ordre). Sont signales pour revue manuelle : les INSERT sans liste de colonnes, et les
SELECT que l'on ne sait pas completer (`union`, `*`, nombre d'expressions different du nombre
de colonnes).

Usage:
    py fix_scripts.py --report rapport.json --dico-dir DIR --out-dir DIR        # dry-run
    py fix_scripts.py --report rapport.json --dico-dir DIR --out-dir DIR --apply

Sortie JSON sur stdout (recap) ; le diff du dry-run va sur stderr.
Exit codes: 0 = ok, 1 = erreur utilisateur, 2 = destination confondue avec la source.
"""

import argparse
import difflib
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_overloads import (check_insert, find_inserts, mask_sql, merge_dicos,  # noqa: E402
                             norm_table)


def read_cp1252(path):
    # newline="" : on garde les fins de ligne d'origine (CRLF), l'ecriture ne les retraduit pas.
    with open(path, "r", encoding="cp1252", errors="replace", newline="") as f:
        return f.read()


def write_cp1252(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="cp1252", errors="replace", newline="") as f:
        f.write(text)


RE_INSERT_FULL = re.compile(
    r"(?is)(?P<pre>insert\s+(?:into\s+)?)(?P<table>[A-Za-z0-9_\.\[\]\x22]+)"
    r"(?P<mid1>\s*\()(?P<cols>[^)]*)(?P<mid2>\)\s*values\s*\()"
    r"(?P<vals>.*?)(?P<post>\)\s*;)"
)
RE_INSERT_NOCOLS = re.compile(
    r"(?is)insert\s+(?:into\s+)?(?P<table>[A-Za-z0-9_\.\[\]\x22]+)\s+values\b"
)
# INSERT ... (cols) SELECT ... : on ajoute les colonnes a la liste ET leur defaut au SELECT.
RE_INSERT_SELECT = re.compile(
    r"(?is)insert\s+(?:into\s+)?(?P<table>[A-Za-z0-9_\.\[\]\x22]+)\s*\((?P<cols>[^)]*)\)\s*select\b"
)


# Mots qui terminent la liste d'un SELECT au niveau 0 : la clause suivante, ou une autre instruction
# quand le script n'a pas de `;` (`END` n'y est pas : il ferme un CASE de la liste).
TERMINATEURS = {"from", "where", "group", "order", "having", "option", "for", "union", "except",
                "intersect", "insert", "update", "delete", "declare", "set", "exec", "execute",
                "go", "if", "begin", "select"}
RE_ETOILE = re.compile(
    r"(?i)(?:^|,)\s*(?:(?:distinct|all)\s+|top\s*\(?\s*\d+\s*\)?\s+)*(?:[\w\[\]\x22]+\.)?\*")


def analyser_select(masque, debut):
    """Analyse la liste du SELECT qui commence en `debut` (juste apres le mot `select`).

    Travaille sur le texte MASQUE (commentaires et chaines blanchis). Retourne
    (fin, nb_expressions, raison) : `fin` = index du premier terminateur de niveau 0 (`from`,
    `where`, `;`, instruction suivante... ou fin du texte), `raison` = None si on sait completer
    la liste, sinon pourquoi on ne le sait pas.
    """
    n = len(masque)
    profondeur, virgules, i = 0, 0, debut
    niveau0 = []      # la liste, sans le contenu des parentheses
    fin, motif = n, None
    while i < n:
        ch = masque[i]
        if ch == "(":
            profondeur += 1
        elif ch == ")":
            profondeur -= 1
            if profondeur < 0:
                fin, motif = i, "paren"
                break
        elif profondeur == 0 and ch == ";":
            fin, motif = i, ";"
            break
        elif profondeur == 0 and (ch.isalnum() or ch in "_@#$"):
            j = i
            while j < n and (masque[j].isalnum() or masque[j] in "_@#$"):
                j += 1
            mot = masque[i:j]
            if mot.lower() in TERMINATEURS and masque[i - 1] != ".":
                fin, motif = i, mot.lower()
                break
            niveau0.append(mot)
            i = j
            continue
        elif profondeur == 0 and ch == ",":
            virgules += 1
        niveau0.append(ch if profondeur == 0 else " ")
        i += 1
    if motif in ("union", "except", "intersect"):
        return fin, 0, f"insert ... select avec `{motif}` (ajouter les expressions a chaque SELECT)"
    if motif == "paren":
        return fin, 0, "insert ... select dans une construction non reconnue"
    if RE_ETOILE.search("".join(niveau0)):
        return fin, 0, "insert ... select * : les colonnes du SELECT ne sont pas listees"
    return fin, virgules + 1, None


def position_ajout_select(texte, masque, debut, fin):
    """Ou ajouter les valeurs : apres le dernier jeton de la liste, et apres les commentaires
    `/* */` qui le suivent sur la meme ligne (ils etiquettent ce jeton). Jamais apres un
    commentaire `--` : la valeur ajoutee serait commentee."""
    p = fin - 1
    while p >= debut and masque[p].isspace():
        p -= 1
    if p < debut:
        return None
    q = i = p + 1
    while i < fin:
        if texte[i] in " \t":
            i += 1
        elif texte.startswith("/*", i):
            j = texte.find("*/", i + 2)
            if j == -1 or j + 2 > fin:
                break
            i = q = j + 2
        else:
            break
    return q


def is_single_tuple(vals):
    """Vrai si `vals` (contenu entre `values (` et le `);` final) est UN seul tuple.

    Un `)` qui referme plus qu'on n'a ouvert signale plusieurs tuples `(..),(..)` ou une
    instruction non terminee par `;` qui a avale la suivante. Les chaines `'...'` sont ignorees.
    """
    depth, in_str = 0, False
    for ch in vals:
        if ch == "'":
            in_str = not in_str
        elif not in_str:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth < 0:
                    return False
    return True


def rewrite(text, overload_map):
    """Retourne (new_text, stats) ; stats = changes, manual, low_conf."""
    stats = {"changes": 0, "manual": [], "low_conf": []}
    traites = set()  # lignes (texte d'origine) des INSERT deja corriges ou mis en revue manuelle
    # Les motifs travaillent sur le texte MASQUE (commentaires et chaines blanchis, meme
    # longueur) ; les remplacements se font sur le texte d'origine, aux memes positions.
    masque = mask_sql(text)

    def orig(m, nom):
        return text[m.start(nom):m.end(nom)]

    def ajouts(table, missing):
        """Colonnes a ajouter et leur defaut ; les defauts incertains sont releves."""
        add_cols, add_vals = [], []
        for c in missing:
            add_cols.append(c["sql_col"])
            val = c["default"] if c["default"] is not None else "''"
            add_vals.append(val)
            if not c["default_confident"] or c["default"] is None:
                stats["low_conf"].append(f"{table}.{c['sql_col']} "
                                         f"(nature={c['nature']}) -> {val}")
        return add_cols, add_vals

    def repl(m):
        """Texte de remplacement de l'INSERT, ou None s'il reste tel quel.

        `m` vient du texte MASQUE : on ne renvoie jamais `m.group(0)` (litteraux et commentaires
        blanchis). None laisse l'appelant reprendre le texte d'ORIGINE.
        """
        table = norm_table(m.group("table"))
        entry = overload_map.get(table)
        if not entry:
            return None
        cols_set = {c.strip().strip('[]"').upper()
                    for c in m.group("cols").split(",") if c.strip()}
        missing = [c for c in entry["columns"]
                   if c["sql_col"].upper() not in cols_set]
        if not missing:
            return None
        ligne = text.count("\n", 0, m.start()) + 1
        traites.add(ligne)
        if not is_single_tuple(m.group("vals")):
            stats["manual"].append({
                "table": table, "line": ligne,
                "reason": "insert a plusieurs tuples values ou instruction sans `;` final "
                          "(ajouter les colonnes a chaque tuple)",
                "colonnes": [f"{c['sql_col']}={c['default'] if c['default'] is not None else '?'}"
                             for c in missing],
            })
            return None
        add_cols, add_vals = ajouts(table, missing)
        stats["changes"] += 1
        new_cols = orig(m, "cols").rstrip() + ", " + ", ".join(add_cols)
        new_vals = orig(m, "vals").rstrip() + ", " + ", ".join(add_vals)
        return (orig(m, "pre") + orig(m, "table") + orig(m, "mid1") + new_cols
                + orig(m, "mid2") + new_vals + orig(m, "post"))

    edits = []  # (debut, fin, texte) sur le texte d'origine ; appliques de la fin vers le debut
    for m in RE_INSERT_FULL.finditer(masque):
        nouveau = repl(m)
        if nouveau is not None:
            edits.append((m.start(), m.end(), nouveau))

    def missing_for(table, cols_text):
        entry = overload_map.get(table)
        if not entry:
            return None
        cols_set = {c.strip().strip('[]"').upper()
                    for c in cols_text.split(",") if c.strip()}
        miss = [c for c in entry["columns"] if c["sql_col"].upper() not in cols_set]
        return miss or None

    # INSERT sans liste de colonnes sur table surchargee -> revue manuelle
    for m in RE_INSERT_NOCOLS.finditer(masque):
        table = norm_table(m.group("table"))
        if table in overload_map:
            stats["manual"].append({
                "table": table, "line": text.count("\n", 0, m.start()) + 1,
                "reason": "insert sans liste de colonnes",
                "colonnes": [c["sql_col"] for c in overload_map[table]["columns"]],
            })

    # INSERT (cols) SELECT ... : colonnes ajoutees a la liste ET leur defaut au SELECT
    for m in RE_INSERT_SELECT.finditer(masque):
        table = norm_table(m.group("table"))
        miss = missing_for(table, m.group("cols"))
        if not miss:
            continue
        ligne = text.count("\n", 0, m.start()) + 1
        traites.add(ligne)
        fin, nb_expr, raison = analyser_select(masque, m.end())
        nb_cols = len([c for c in m.group("cols").split(",") if c.strip()])
        if raison is None and nb_expr != nb_cols:
            raison = (f"insert ... select : le nombre d'expressions du select ({nb_expr}) "
                      f"differe du nombre de colonnes ({nb_cols})")
        q = position_ajout_select(text, masque, m.end(), fin) if raison is None else None
        if raison is None and q is None:
            raison = "insert ... select : liste du select vide"
        if raison is not None:
            stats["manual"].append({
                "table": table, "line": ligne, "reason": raison,
                "colonnes": [f"{c['sql_col']}={c['default'] if c['default'] is not None else '?'}"
                             for c in miss],
            })
            continue
        add_cols, add_vals = ajouts(table, miss)
        fin_cols = m.start("cols") + len(orig(m, "cols").rstrip())
        edits.append((fin_cols, fin_cols, ", " + ", ".join(add_cols)))
        edits.append((q, q, ", " + ", ".join(add_vals)))
        stats["changes"] += 1

    # Un INSERT detecte comme a risque et ni corrige ni deja liste ne doit pas disparaitre :
    # la correction automatique ne reconnait que `insert ... (cols) values (...);`.
    deja = traites | {x["line"] for x in stats["manual"]}
    for ins in find_inserts(text):
        if ins["has_cols"] and ins["line"] not in deja:
            verdict = check_insert(ins, overload_map)
            if verdict["verdict"] != "ok":
                stats["manual"].append({
                    "table": ins["table"], "line": ins["line"],
                    "reason": "forme non reconnue par la correction automatique "
                              "(instruction sans `;` final ?)",
                    "colonnes": [f"{c['sql_col']}={c['default'] if c['default'] is not None else '?'}"
                                 for c in verdict["missing"]],
                })

    new_text = text
    for debut, fin, nouveau in sorted(edits, key=lambda e: (e[0], e[1]), reverse=True):
        new_text = new_text[:debut] + nouveau + new_text[fin:]
    return new_text, stats


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Correction des scripts SQL surcharges")
    parser.add_argument("--report", required=True,
                        help="rapport.json produit par check_overloads.py")
    parser.add_argument("--dico-dir", default=None, help="Dossier dico surcharge (*.dhsd)")
    parser.add_argument("--dico", action="append", default=[], help="Fichier dico (repetable)")
    parser.add_argument("--out-dir", default="out/migration/sql-corriges",
                        help="Dossier de destination des scripts corriges")
    parser.add_argument("--apply", action="store_true",
                        help="Ecrire reellement (sinon dry-run avec diff)")
    args = parser.parse_args()

    dico_paths = list(args.dico)
    if args.dico_dir:
        dico_paths += sorted(glob.glob(os.path.join(args.dico_dir, "*.dhsd")))
    if not dico_paths:
        print("Erreur : fournir --dico-dir ou --dico", file=sys.stderr)
        sys.exit(1)
    overload_map, _skipped = merge_dicos(dico_paths)

    with open(args.report, "r", encoding="utf-8") as f:
        report = json.load(f)

    recap = {"applied": args.apply, "out_dir": args.out_dir, "files": []}

    # Invariant : le standard ne s'ecrase jamais. La destination ne doit jamais etre la source.
    for sc in report.get("scripts", []):
        if sc.get("found") and sc.get("path") and sc.get("risk_count", 0):
            dest = os.path.join(args.out_dir, sc["script"])
            if os.path.normcase(os.path.realpath(dest)) == \
                    os.path.normcase(os.path.realpath(sc["path"])):
                print(f"Erreur : --out-dir ({args.out_dir}) designe le dossier du script "
                      f"standard {sc['path']} : la correction l'ecraserait. Choisir un dossier "
                      "distinct.", file=sys.stderr)
                sys.exit(2)

    for sc in report.get("scripts", []):
        if not sc.get("found") or not sc.get("path") or sc.get("risk_count", 0) == 0:
            continue
        text = read_cp1252(sc["path"])
        new_text, stats = rewrite(text, overload_map)
        dest = os.path.join(args.out_dir, sc["script"])
        entry = {
            "script": sc["script"],
            "source": sc["path"],
            "dest": dest,
            "inserts_corriges": stats["changes"],
            "revue_manuelle": stats["manual"],
            "defauts_incertains": stats["low_conf"],
            "written": False,
        }
        if stats["changes"] and new_text != text:
            if args.apply:
                write_cp1252(dest, new_text)
                entry["written"] = True
            else:
                diff = difflib.unified_diff(
                    text.splitlines(), new_text.splitlines(),
                    fromfile=f"a/{sc['script']}", tofile=f"b/{sc['script']}",
                    lineterm="", n=1,
                )
                preview = list(diff)[:40]
                print(f"--- DIFF {sc['script']} "
                      f"({stats['changes']} insert(s)) ---", file=sys.stderr)
                print("\n".join(preview), file=sys.stderr)
                print(file=sys.stderr)
        recap["files"].append(entry)

    print(json.dumps(recap, indent=2, ensure_ascii=False))
    sys.exit(0)


if __name__ == "__main__":
    main()
