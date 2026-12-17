#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Champs d'un dictionnaire SPECIFIQUE a aligner sur l'evolution du standard entre la version
initiale et la version finale (etape 4 de "Preparer un repertoire de version").

Un dictionnaire specifique est autonome (ses propres `[CHAMP]`), donc jamais en conflit avec le
standard au sens de xwin7 ; mais quand il reprend un champ standard par son nom (`GrRef`, `Adr`,
`AdrTb`...) et que la Nature de ce champ change dans le standard (indice article en X.7 : GrRef
41 -> 49 ; zone adresse en X.9 : Adr 450 -> 500), ses tables doivent suivre, sinon les donnees
copiees du standard y sont tronquees. Le script liste les `[CHAMP]` du specifique homonymes d'un
champ standard, compare leur Nature avec le standard de la version initiale et de la version
finale, et pour chaque champ a aligner donne les tables du specifique qui l'utilisent et leur
rattachement a une base (donnees SQL ou table de travail).

Un champ du specifique peut aussi etre devenu, dans le standard final, le SOUS-CHAMP d'un champ
compose qui n'existait pas dans le standard initial : depuis W3, `BlNo` n'est plus manipule seul,
il est la seconde partie de `FullBlNo` (= `PrefBlno` en position 1 + `BlNo` en position 11), et
les tables du standard ne declarent plus que `FullBlNo`. Changer sa Nature ne suffit pas : il faut
le remplacer dans les tables par le compose (`align_spe_dictionary.py --convert`). Verdict
"A CONVERTIR" quand le compose a 2 ou 3 sous-champs et que le standard final ne garde plus le
sous-champ seul dans aucune des tables qui le portaient ; "A VERIFIER" quand il le remplace dans
certaines et le garde dans d'autres (`Ref` / `FullRef`). Ce critere ne regarde pas la Nature.

Usage :
    py compare_spe_fields.py --spe <projet>\\fichiers\\mifdd.dhsd \\
        --std-from-dir <...>\\erpdivalto\\VersionX5 --std-to-dir <...>\\erpdivalto\\VersionX13 [--format json]
Codes retour : 0 rien a aligner, 1 champ(s) a aligner, 2 erreur d'entree.
"""
import argparse
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import align_spe_dictionary as al  # noqa: E402  (lecture des [CHAMPL] et des tables, meme skill)

SOUS_CHAMPS_MAX = 3   # au-dela, un [CHAMPL] est une zone de regroupement (communpve...), pas un compose


def parse_dhsd(path):
    """Renvoie (champs{nom_min: {nom, nature, odbc}}, tables{nom: [champs]}, rattachees{noms de table})."""
    champs, tables, attached = {}, {}, set()
    section = None; cur = None
    with open(path, "r", encoding="cp1252", errors="replace") as fh:
        for raw in fh:
            line = raw.rstrip("\r\n")
            if line.startswith("[") and line not in ("[CHAMPS]", "[/CHAMPS]", "[TABLES]", "[/TABLES]", "[PROPLOC]", "[/PROPLOC]"):
                if section == "[CHAMP]" and cur and "nom" in cur:
                    champs[cur["nom"].lower()] = cur
                section = line if line in ("[CHAMP]", "[TABLE]", "[BASE]") else None
                cur = {} if section == "[CHAMP]" else None
                continue
            if section == "[CHAMP]":
                if line.startswith("Nom="):
                    cur["nom"] = line[4:].split(",")[0]
                elif line.startswith("Nature="):
                    cur["nature"] = line[7:].strip()
                elif line.startswith("NomOdbc="):
                    cur["odbc"] = line[8:].strip()
            elif section == "[TABLE]":
                if line.startswith("Nom=") and cur is None:
                    cur = line[4:].split(",")[0]; tables[cur] = []
                elif line.startswith("Nom=") and cur:
                    tables[cur].append(line[4:].split(",")[0])
            elif section == "[BASE]":
                if line.startswith("Nom=") and cur is None:
                    cur = line[4:].split(",")[0]
                elif line.startswith("Nom=") and cur:
                    attached.add(line[4:].split(",")[0])
    if section == "[CHAMP]" and cur and "nom" in cur:
        champs[cur["nom"].lower()] = cur
    return champs, tables, attached


def std_files(std_dir, dicos=None, exclude=None):
    """Dictionnaires standard d'un dossier de version : ni surcharges (`*u.dhsd`), ni le specifique
    lui-meme quand sa variante a ete placee dans le dossier de version (`exclude`)."""
    files = [os.path.join(std_dir, d + ".dhsd") for d in dicos] if dicos else sorted(glob.glob(os.path.join(std_dir, "*.dhsd")))
    return [f for f in files if os.path.isfile(f) and not f.lower().endswith("u.dhsd")
            and os.path.basename(f).lower() != (exclude or "").lower()]


def std_fields(std_dir, dicos=None, exclude=None):
    """Champs standard d'un dossier de version : nom_min -> (dico, {nature, odbc})."""
    out = {}
    for f in std_files(std_dir, dicos, exclude):
        champs, _, _ = parse_dhsd(f)
        for k, v in champs.items():
            out.setdefault(k, (os.path.splitext(os.path.basename(f))[0], v))
    return out


def _charge(std_dir, dicos, exclude):
    """(champs, [CHAMPL], tables{dico:table: champs}) des dictionnaires standard d'un dossier."""
    champs, champl, tables = set(), {}, {}
    for f in std_files(std_dir, dicos, exclude):
        x = al.parse(al.read_lines(f))
        champs |= set(x["champ"])
        for k, v in x["champl"].items():
            champl.setdefault(k, v)
        d = os.path.splitext(os.path.basename(f))[0].lower()
        for k, v in x["tables"].items():
            tables.setdefault(d + ":" + k, {c.lower() for c in v["fields"]})
    return champs, champl, tables


def composes_nouveaux(std_from_dir, std_to_dir, dicos=None, exclude=None):
    """Sous-champ -> compose du standard final qui l'a remplace dans les tables du standard.

    Compose retenu : 2 a SOUS_CHAMPS_MAX sous-champs, absent du standard initial. Pour chaque
    sous-champ deja present dans le standard initial : `remplace` = tables qui le portaient et
    portent le compose a sa place dans le standard final, `garde` = tables qui le portent encore.
    mode `convertir` si remplace >= 1 et garde == 0, `verifier` si remplace >= 1 et garde >= 1.
    """
    fc, _, ft = _charge(std_from_dir, dicos, exclude)
    _, tl, tt = _charge(std_to_dir, dicos, exclude)
    out = {}
    for c, v in tl.items():
        if c in fc or not 2 <= len(v["subs"]) <= SOUS_CHAMPS_MAX:
            continue
        for s, _pos, _gel in v["subs"]:
            sl = s.lower()
            if sl not in fc:
                continue
            avant = [t for t, f in ft.items() if sl in f and t in tt]
            remplace = sum(1 for t in avant if c in tt[t] and sl not in tt[t])
            garde = sum(1 for t in avant if sl in tt[t])
            if not remplace:
                continue
            info = {"compose": v["nom"], "sous_champs": [x for x, _, _ in v["subs"]], "remplace": remplace,
                    "garde": garde, "mode": "convertir" if not garde else "verifier"}
            if sl in out:                     # deux composes candidats : on ne choisit pas a l'aveugle
                info = dict(info, mode="verifier", ambigu=sorted({out[sl]["compose"], v["nom"]}))
            out[sl] = info
    return out


def compare(spe_path, std_from_dir, std_to_dir, dicos=None):
    champs, tables, attached = parse_dhsd(spe_path)
    moi = os.path.basename(spe_path)
    frm, to = std_fields(std_from_dir, dicos, moi), std_fields(std_to_dir, dicos, moi)
    conv = composes_nouveaux(std_from_dir, std_to_dir, dicos, moi)
    rows = []
    for k in sorted(champs):
        if k not in frm:
            continue
        n_spe = champs[k].get("nature"); n_from = frm[k][1].get("nature"); n_to = to.get(k, (None, {}))[1].get("nature")
        using = [t for t, fl in tables.items() if champs[k]["nom"] in fl]
        if k in conv and using:
            c = conv[k]
            rows.append({
                "champ": champs[k]["nom"], "dico_standard": frm[k][0],
                "nature_spe": n_spe, "nature_std_initiale": n_from, "nature_std_finale": n_to,
                "a_aligner": False, "change_sans_table": False, "semantique_propre": False,
                "a_convertir": c["mode"] == "convertir", "a_verifier": c["mode"] == "verifier", "conversion": c,
                "tables": [{"table": t, "rattachee_sql": t in attached} for t in using],
            })
            continue
        if n_from == n_to and n_spe == n_from:
            continue
        if n_spe == n_to:
            continue                          # deja a la Nature du standard final (variante alignee)
        changed = (n_from != n_to and n_spe == n_from)
        rows.append({
            "champ": champs[k]["nom"], "dico_standard": frm[k][0],
            "nature_spe": n_spe, "nature_std_initiale": n_from, "nature_std_finale": n_to,
            "a_aligner": changed and bool(using),          # un champ declare mais inutilise n'a pas d'effet
            "change_sans_table": changed and not using,
            "semantique_propre": (n_spe != n_from),
            "tables": [{"table": t, "rattachee_sql": t in attached} for t in using],
        })
    return {"specifique": spe_path, "champs": len(champs), "homonymes": sum(1 for k in champs if k in frm), "lignes": rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Champs d'un dictionnaire specifique a aligner sur le standard")
    parser.add_argument("--spe", required=True, help="dictionnaire specifique .dhsd")
    parser.add_argument("--std-from-dir", required=True, help="dossier des dictionnaires standard de la version initiale")
    parser.add_argument("--std-to-dir", required=True, help="dossier des dictionnaires standard de la version finale")
    parser.add_argument("--std-dicos", default=None, help="restreindre aux dictionnaires standard, ex. gtfdd,a5dd")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    args = parser.parse_args(argv)
    for p, lab in ((args.spe, "dictionnaire specifique"), (args.std_from_dir, "dossier standard initial"), (args.std_to_dir, "dossier standard final")):
        if not os.path.exists(p):
            print("ERREUR : %s introuvable : %s" % (lab, p), file=sys.stderr); return 2
    dicos = [d.strip() for d in args.std_dicos.split(",")] if args.std_dicos else None
    r = compare(args.spe, args.std_from_dir, args.std_to_dir, dicos)
    to_align = [l for l in r["lignes"] if l["a_aligner"] or l.get("a_convertir") or l.get("a_verifier")]
    if args.format == "json":
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print("%s : %d champs, %d homonymes d'un champ standard, %d a aligner, convertir ou verifier" % (os.path.basename(args.spe), r["champs"], r["homonymes"], len(to_align)))
        print("%-24s %-8s %-10s %-10s %-10s %s" % ("champ", "std", "specifique", "std init.", "std finale", "verdict"))
        for l in r["lignes"]:
            c = l.get("conversion")
            if l.get("a_convertir"):
                verdict = "A CONVERTIR en %s (= %s) : --convert %s" % (c["compose"], " + ".join(c["sous_champs"]), l["champ"])
            elif l.get("a_verifier"):
                verdict = ("A VERIFIER : le standard l'a remplace par %s dans %d table(s) et le garde seul dans %d"
                           % (c["compose"], c["remplace"], c["garde"]) if not c.get("ambigu")
                           else "A VERIFIER : sous-champ de plusieurs composes (%s)" % ", ".join(c["ambigu"]))
            elif l["a_aligner"]:
                verdict = "A ALIGNER"
            elif l["change_sans_table"]:
                verdict = "change dans le standard, aucune table : aligner la Nature par coherence, sans effet"
            else:
                verdict = "semantique propre, rien a faire"
            tbl = ", ".join("%s%s" % (t["table"], " (SQL)" if t["rattachee_sql"] else " (travail)") for t in l["tables"]) or "aucune table"
            print("%-24s %-8s %-10s %-10s %-10s %s ; tables : %s" % (l["champ"], l["dico_standard"], l["nature_spe"], l["nature_std_initiale"], l["nature_std_finale"], verdict, tbl))
    return 1 if to_align else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # JSON accentue lu en UTF-8 par l'appelant
    sys.exit(main())
