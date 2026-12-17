#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Passe sur les dictionnaires standard d'un repertoire d'installation : tables dont la taille
memoire est trop petite pour leur description (etape 1 de "Preparer un repertoire de version").

Regle appliquee par xwin7 a l'ouverture d'un dictionnaire ("Table T invalide, la taille de la
table (n) est plus grande que la taille memoire (m)") :
    taille memoire  >=  taille + 2 x LgPack
avec, dans un bloc `[TABLE]`, `Taille=<taille>,<taille memoire>` et `Pack=<position>,<LgPack>`.
Les anciens runtimes toleraient l'ecart ; l'editeur actuel refuse de sauvegarder le dictionnaire,
et A5PMMAJ charge chaque dictionnaire du cheminement. Le controle est fait hors ligne, en
quelques secondes pour toutes les versions. Il sert aussi a verifier un dictionnaire specifique
apres une modification par script (ex. `modify_field_nature.py`, qui n'augmente pas la taille
memoire).

Usage :
    py check_std_memory.py --install-dir <...>\\erpdivalto --versions X6,X7,X8 [--include-overloads]
    py check_std_memory.py --dhsd <chemin>\\mifdd.dhsd
Codes retour : 0 aucune anomalie, 1 anomalie(s), 2 erreur d'entree.
"""
import argparse
import glob
import json
import os
import sys

BLOCK_STARTS = ("[TABLE]", "[CHAMP]", "[BASE]", "[INDEX]", "[TABLEU]", "[BASEU]", "[INDEXL]", "[CHAMPR]", "[Dictionnaire]")


def _ints(value):
    parts = [p.strip() for p in value.split(",")]
    out = []
    for p in parts:
        try:
            out.append(int(p))
        except ValueError:
            out.append(None)
    return out


def check_dhsd(path):
    """Renvoie (nb_tables, anomalies[]) pour un dictionnaire."""
    tables, problems = 0, []
    name = None; taille = None; pack = None; in_table = False

    def close():
        nonlocal tables
        if in_table and name and taille:
            tables += 1
            t, tm = taille[0], (taille[1] if len(taille) > 1 and taille[1] is not None else taille[0])
            lgpack = pack[1] if pack and len(pack) > 1 and pack[1] is not None else 0
            if t is not None and tm < t + 2 * lgpack:
                problems.append({"table": name, "taille": t, "taille_memoire": tm, "lgpack": lgpack,
                                 "minimum": t + 2 * lgpack})

    with open(path, "r", encoding="cp1252", errors="replace") as fh:
        for raw in fh:
            line = raw.rstrip("\r\n")
            if line in BLOCK_STARTS:
                close()
                in_table = (line == "[TABLE]"); name = None; taille = None; pack = None
                continue
            if not in_table:
                continue
            if line.startswith("Nom=") and name is None:
                name = line[4:].split(",")[0]
            elif line.startswith("Taille="):
                taille = _ints(line[7:])
            elif line.startswith("Pack="):
                pack = _ints(line[5:])
    close()
    return tables, problems


def main(argv=None):
    parser = argparse.ArgumentParser(description="Passe 'taille memoire' sur les dictionnaires standard")
    parser.add_argument("--install-dir", help="repertoire d'installation (dossiers VersionXn)")
    parser.add_argument("--versions", help="suffixes des dossiers Version, ex. X6,X7,X8")
    parser.add_argument("--dhsd", action="append", default=[], help="un dictionnaire a controler (repetable)")
    parser.add_argument("--include-overloads", action="store_true", help="controler aussi les *u.dhsd")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    args = parser.parse_args(argv)

    files = []
    for f in args.dhsd:
        if not os.path.isfile(f):
            print("ERREUR : fichier introuvable : %s" % f, file=sys.stderr); return 2
        files.append(("", f))
    if args.install_dir:
        if not args.versions:
            print("ERREUR : --versions est requis avec --install-dir", file=sys.stderr); return 2
        for v in [x.strip() for x in args.versions.split(",") if x.strip()]:
            d = os.path.join(args.install_dir, "Version" + v)
            if not os.path.isdir(d):
                print("ERREUR : dossier de version introuvable : %s" % d, file=sys.stderr); return 2
            for f in sorted(glob.glob(os.path.join(d, "*.dhsd"))):
                if f.lower().endswith("u.dhsd") and not args.include_overloads:
                    continue
                files.append((v, f))
    if not files:
        print("ERREUR : rien a controler (--install-dir/--versions ou --dhsd)", file=sys.stderr); return 2

    total, results = 0, []
    for v, f in files:
        n, problems = check_dhsd(f)
        total += n
        for p in problems:
            results.append(dict(p, version=v, dictionnaire=os.path.basename(f), chemin=f))
    if args.format == "json":
        print(json.dumps({"fichiers": len(files), "tables": total, "anomalies": results}, ensure_ascii=False, indent=2))
    else:
        print("%d dictionnaire(s), %d table(s) analysee(s), %d anomalie(s)" % (len(files), total, len(results)))
        for r in results:
            print("  %s %s : table %s Taille=%d TailleMem=%d LgPack=%d (minimum %d)"
                  % (("Version" + r["version"]) if r["version"] else "", r["dictionnaire"], r["table"],
                     r["taille"], r["taille_memoire"], r["lgpack"], r["minimum"]))
    return 1 if results else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # JSON accentue lu en UTF-8 par l'appelant
    sys.exit(main())
