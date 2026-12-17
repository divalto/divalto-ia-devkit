#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Inventaire des dictionnaires d'un projet pour la preparation des repertoires de version :
cannibalisations du standard, dictionnaires specifiques, dictionnaires hors pack.

Un dictionnaire STANDARD est cannibalise quand le projet (dossier `fichiers\\`, place avant le pack
dans les implicites) ou le FHSQL de la base client en porte une copie differente de celle du pack
standard de la version initiale. Le script :
- compare chaque dictionnaire standard du pack avec sa copie eventuelle dans `fichiers\\` et dans le
  FHSQL client (identique = copie sans objet, differente = cannibalisation ; les lignes `Version=`
  et `DateM=` sont ignorees dans le diff) ;
- pour une cannibalisation, cherche dans chaque dossier de version du repertoire d'installation si
  le standard a RATTRAPE la modification (toutes les lignes ajoutees presentes dans le standard de
  la version) : on ne reporte alors la cannibalisation que sur les versions precedentes ;
- liste les dictionnaires specifiques (`.dhsd` du projet, hors `*u.dhsd`, absents du pack) et les
  dictionnaires du FHSQL client absents du pack (autre produit, ex. Paie : hors perimetre A5PMMAJ).

Usage :
    py find_cannibalisations.py --pack-dir <dossier fichiers du pack initial> --project-files <projet>\\fichiers \\
        [--fhsql-dir <FHSQL de depart>] [--install-dir <...>\\erpdivalto --versions X6,X7,...] [--format json]
Codes retour : 0 aucune cannibalisation, 1 au moins une, 2 erreur d'entree.
"""
import argparse
import json
import os
import sys

IGNORED_PREFIXES = ("Version=", "DateM=", "DateMIndex=")


def std_names(pack_dir):
    return sorted(f for f in os.listdir(pack_dir) if f.lower().endswith(".dhsd") and not f.lower().endswith("u.dhsd"))


def read_lines(path):
    with open(path, "r", encoding="cp1252", errors="replace") as fh:
        return [l.rstrip("\r\n") for l in fh]


def functional(lines):
    return [l for l in lines if not l.startswith(IGNORED_PREFIXES)]


def diff_added_removed(pack_lines, other_lines):
    """Lignes fonctionnelles ajoutees / retirees par rapport au pack (multi-ensembles)."""
    from collections import Counter
    a, b = Counter(functional(pack_lines)), Counter(functional(other_lines))
    added = sorted((b - a).elements())
    removed = sorted((a - b).elements())
    return added, removed


def catch_up_version(added, install_dir, versions, name):
    """Premiere version dont le standard contient toutes les lignes ajoutees (None sinon)."""
    if not added or not install_dir:
        return None
    for v in versions:
        path = os.path.join(install_dir, "Version" + v, name)
        if not os.path.isfile(path):
            continue
        present = set(functional(read_lines(path)))
        if all(l in present for l in added):
            return v
    return None


def inventory(pack_dir, project_files, fhsql_dir=None, install_dir=None, versions=None):
    for d, label in ((pack_dir, "pack"), (project_files, "fichiers du projet"), (fhsql_dir, "FHSQL client")):
        if d and not os.path.isdir(d):
            raise FileNotFoundError("dossier %s introuvable : %s" % (label, d))
    versions = versions or []
    result = {"cannibalisations": [], "copies_sans_objet": [], "specifiques": [], "hors_pack": [], "en_service_differents": []}
    names = std_names(pack_dir)
    if not names:
        # Sans ce refus, un dossier sources\ ou objets\ du pack (qui n'ont pas de .dhsd) faisait
        # classer tous les dictionnaires du projet en "specifiques", sans un mot.
        raise FileNotFoundError("aucun dictionnaire standard (.dhsd) dans le dossier pack : %s -- passer "
                                "le dossier fichiers du pack de la version initiale (chemin du standard "
                                "dans les implicites, ex. /fichiers/<pack>/), pas sources ni objets" % pack_dir)
    for name in names:
        pack_path = os.path.join(pack_dir, name)
        for src_dir, where in ((project_files, "fichiers"), (fhsql_dir, "fhsql")):
            if not src_dir:
                continue
            other = os.path.join(src_dir, name)
            if not os.path.isfile(other):
                continue
            pack_lines, other_lines = read_lines(pack_path), read_lines(other)
            added, removed = diff_added_removed(pack_lines, other_lines)
            if not added and not removed:
                if where == "fichiers":
                    result["copies_sans_objet"].append({"dictionnaire": name, "chemin": other})
                continue
            entry = {"dictionnaire": name, "ou": where, "chemin": other, "lignes_ajoutees": added,
                     "lignes_retirees": removed, "rattrapee_des": catch_up_version(added, install_dir, versions, name)}
            if where == "fichiers":
                result["cannibalisations"].append(entry)
                # en service si le FHSQL client porte la meme version
                if fhsql_dir and os.path.isfile(os.path.join(fhsql_dir, name)):
                    entry["en_service"] = functional(read_lines(os.path.join(fhsql_dir, name))) == functional(other_lines)
            else:
                # FHSQL different du pack sans cannibalisation dans fichiers : a signaler
                if not any(c["dictionnaire"] == name for c in result["cannibalisations"]):
                    result["en_service_differents"].append(entry)
    pack_set = set(n.lower() for n in names)
    for f in sorted(os.listdir(project_files)):
        fl = f.lower()
        if fl.endswith(".dhsd") and not fl.endswith("u.dhsd") and fl not in pack_set:
            result["specifiques"].append({"dictionnaire": f, "chemin": os.path.join(project_files, f)})
    if fhsql_dir:
        spe_set = set(s["dictionnaire"].lower() for s in result["specifiques"])
        for f in sorted(os.listdir(fhsql_dir)):
            fl = f.lower()
            if fl.endswith(".dhsd") and not fl.endswith("u.dhsd") and fl not in pack_set and fl not in spe_set:
                result["hors_pack"].append({"dictionnaire": f, "chemin": os.path.join(fhsql_dir, f)})
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="Cannibalisations, dictionnaires specifiques et hors pack")
    parser.add_argument("--pack-dir", required=True, help="dossier FICHIERS du pack de la version initiale (dictionnaires standard .dhsd ; pas sources ni objets)")
    parser.add_argument("--project-files", required=True, help="dossier fichiers\\ du projet")
    parser.add_argument("--fhsql-dir", default=None, help="FHSQL de la base client AVANT migration (dictionnaires en service)")
    parser.add_argument("--install-dir", default=None, help="repertoire d'installation, pour chercher le rattrapage par le standard")
    parser.add_argument("--versions", default=None, help="suffixes des dossiers Version, dans l'ordre du cheminement")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    args = parser.parse_args(argv)
    versions = [v.strip() for v in args.versions.split(",") if v.strip()] if args.versions else []
    try:
        r = inventory(args.pack_dir, args.project_files, args.fhsql_dir, args.install_dir, versions)
    except FileNotFoundError as exc:
        print("ERREUR : %s" % exc, file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print("Cannibalisations (dictionnaire standard modifie dans le projet) : %d" % len(r["cannibalisations"]))
        for c in r["cannibalisations"]:
            print("  %s : +%d ligne(s) / -%d ligne(s)%s%s" % (
                c["dictionnaire"], len(c["lignes_ajoutees"]), len(c["lignes_retirees"]),
                " ; en service chez le client" if c.get("en_service") else (" ; PAS en service (FHSQL client = pack)" if "en_service" in c else ""),
                (" ; rattrapee par le standard des %s" % c["rattrapee_des"]) if c["rattrapee_des"] else (" ; jamais rattrapee par le standard" if versions else "")))
            for l in c["lignes_ajoutees"][:8]:
                print("      + " + l)
            for l in c["lignes_retirees"][:8]:
                print("      - " + l)
        print("Copies de dictionnaires standard sans modification (cannibalisation sans objet) : %d" % len(r["copies_sans_objet"]))
        for c in r["copies_sans_objet"]:
            print("  " + c["dictionnaire"])
        print("FHSQL client different du pack sans cannibalisation dans le projet : %d" % len(r["en_service_differents"]))
        for c in r["en_service_differents"]:
            print("  %s : +%d / -%d" % (c["dictionnaire"], len(c["lignes_ajoutees"]), len(c["lignes_retirees"])))
        print("Dictionnaires specifiques du projet : %d" % len(r["specifiques"]))
        for s in r["specifiques"]:
            print("  " + s["dictionnaire"])
        print("Dictionnaires du FHSQL client hors pack (autre produit ?) : %d" % len(r["hors_pack"]))
        for s in r["hors_pack"]:
            print("  " + s["dictionnaire"])
    return 1 if r["cannibalisations"] else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # JSON accentue lu en UTF-8 par l'appelant
    sys.exit(main())
