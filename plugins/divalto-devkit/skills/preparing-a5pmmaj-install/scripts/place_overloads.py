#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Place les dictionnaires de surcharge (`<dico>u.dhsd`) et les dictionnaires specifiques
(`<dico>.dhsd`, ex. mifdd) dans chaque dossier de version d'un repertoire d'installation A5PMMAJ
(cas "un jeu de dictionnaires par version", sans dossier dicos_spes).

Pour chaque version du cheminement, copie chaque fichier et son `.dhdt` (cree vide s'il n'existe
pas) depuis le dossier d'origine, sauf si une variante s'applique : `--variant X7=<dossier>`
associe une version de rupture a un dossier de dictionnaires corriges ; une variante reste active
pour toutes les versions suivantes, jusqu'a une nouvelle rupture pour le meme dico. Seuls les
fichiers presents dans le dossier de variante sont remplaces.

Usage :
    py place_overloads.py --install-dir <...>\\erpdivalto --versions X6,X7,X8,X9,X10,X11,X12,X13 \\
        --surcharge-dir <projet>\\fichiers --variant X7=<migration>\\surcharges\\X7 \\
        [--spe-dicos mifdd] [--variant X6=<migration>\\surcharges\\X6] [--dry-run] [--json]
Codes retour : 0 ok, 2 erreur d'entree.
"""
import argparse
import json
import os
import shutil
import sys


def list_dicos(surcharge_dir):
    """Noms de base des surcharges `<dico>u.dhsd` d'un dossier."""
    return [f[:-len("u.dhsd")] for f in sorted(os.listdir(surcharge_dir)) if f.lower().endswith("u.dhsd")]


def plan_placement(install_dir, versions, surcharge_dir, variants, dicos=None, spe_dicos=None):
    """Calcule la liste des copies (sans rien ecrire).

    variants  : {version: dossier} ; un dossier de variante peut contenir des `<dico>u.dhsd`
                (surcharges) et des `<dico>.dhsd` (specifiques).
    spe_dicos : noms de base des dictionnaires specifiques (`mifdd` -> `mifdd.dhsd`).
    """
    if not os.path.isdir(install_dir):
        raise FileNotFoundError("repertoire d'installation introuvable : %s" % install_dir)
    if not os.path.isdir(surcharge_dir):
        raise FileNotFoundError("dossier des surcharges introuvable : %s" % surcharge_dir)
    for v, d in variants.items():
        if v not in versions:
            raise ValueError("version de rupture '%s' absente de la liste des versions" % v)
        if not os.path.isdir(d):
            raise FileNotFoundError("dossier de variante introuvable : %s" % d)
    dicos = dicos or list_dicos(surcharge_dir)
    items = [(d, "u") for d in dicos] + [(d, "") for d in (spe_dicos or [])]
    if not items:
        raise FileNotFoundError("aucune surcharge *u.dhsd dans %s et aucun dictionnaire specifique" % surcharge_dir)
    active = {}                     # (dico, suffixe) -> (dossier, nom de la rupture)
    plan = []
    for v in versions:
        if v in variants:
            for d, suf in items:
                if os.path.isfile(os.path.join(variants[v], d + suf + ".dhsd")):
                    active[(d, suf)] = (variants[v], v)
        dst = os.path.join(install_dir, "Version" + v)
        if not os.path.isdir(dst):
            raise FileNotFoundError("dossier de version introuvable : %s" % dst)
        for d, suf in items:
            src_dir, label = surcharge_dir, "origine"
            if (d, suf) in active:
                src_dir, label = active[(d, suf)][0], "variante " + active[(d, suf)][1]
            src = os.path.join(src_dir, d + suf + ".dhsd")
            if not os.path.isfile(src):
                raise FileNotFoundError("dictionnaire introuvable : %s" % src)
            hdt = os.path.join(src_dir, d + suf + ".dhdt")
            if not os.path.isfile(hdt):
                hdt = os.path.join(surcharge_dir, d + suf + ".dhdt")
            plan.append({
                "version": v, "dico": d + suf, "type": "surcharge" if suf else "specifique", "variante": label,
                "source": src, "cible": os.path.join(dst, d + suf + ".dhsd"),
                "dhdt_source": hdt if os.path.isfile(hdt) else None,
                "dhdt_cible": os.path.join(dst, d + suf + ".dhdt"),
            })
    return plan


def apply_plan(plan):
    for item in plan:
        shutil.copyfile(item["source"], item["cible"])
        if item["dhdt_source"]:
            shutil.copyfile(item["dhdt_source"], item["dhdt_cible"])
        elif not os.path.exists(item["dhdt_cible"]):
            open(item["dhdt_cible"], "wb").close()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Placement des surcharges et dictionnaires specifiques dans les dossiers de version")
    parser.add_argument("--install-dir", required=True)
    parser.add_argument("--versions", required=True, help="suffixes des dossiers Version, dans l'ordre du cheminement")
    parser.add_argument("--surcharge-dir", required=True, help="dictionnaires d'origine du projet (fichiers\\)")
    parser.add_argument("--variant", action="append", default=[], metavar="VERSION=DOSSIER",
                        help="dictionnaires corriges a partir de cette version (repetable)")
    parser.add_argument("--dicos", default=None, help="surcharges, noms de base, ex. gtfdd,a5dd (defaut : tous les *u.dhsd)")
    parser.add_argument("--spe-dicos", default=None, help="dictionnaires specifiques, noms de base, ex. mifdd")
    parser.add_argument("--dry-run", action="store_true", help="afficher le plan sans copier")
    parser.add_argument("--json", action="store_true", help="sortie JSON")
    args = parser.parse_args(argv)

    versions = [v.strip() for v in args.versions.split(",") if v.strip()]
    variants = {}
    for spec in args.variant:
        if "=" not in spec:
            print("ERREUR : --variant attend VERSION=DOSSIER, recu : %s" % spec, file=sys.stderr)
            return 2
        v, d = spec.split("=", 1)
        variants[v.strip()] = os.path.normpath(d.strip())
    args.install_dir = os.path.normpath(args.install_dir)
    args.surcharge_dir = os.path.normpath(args.surcharge_dir)
    dicos = [d.strip() for d in args.dicos.split(",")] if args.dicos else None
    spe = [d.strip() for d in args.spe_dicos.split(",")] if args.spe_dicos else None
    try:
        plan = plan_placement(args.install_dir, versions, args.surcharge_dir, variants, dicos, spe)
    except (FileNotFoundError, ValueError) as exc:
        print("ERREUR : %s" % exc, file=sys.stderr)
        return 2
    if not args.dry_run:
        apply_plan(plan)
    if args.json:
        print(json.dumps({"dry_run": args.dry_run, "copies": plan}, ensure_ascii=False, indent=2))
    else:
        print("%s%d copie(s) :" % ("PLAN (rien n'est ecrit) : " if args.dry_run else "", len(plan)))
        for item in plan:
            print("  Version%-5s %-10s %-11s %-14s <- %s" % (item["version"], item["dico"], item["type"], item["variante"], item["source"]))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # JSON accentue lu en UTF-8 par l'appelant
    sys.exit(main())
