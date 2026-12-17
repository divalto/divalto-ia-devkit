#!/usr/bin/env python3
"""Preflight du skill checking-sql-migration-overloads.

Verifie Python et auto-detecte, a partir du dossier projet (defaut = cwd) :
- l'implicite du projet (implicites*.txt) et la version d'origine deduite,
- le dossier des dico de surcharge (sous-dossier `fichiers` contenant des *.dhsd),
- le fichier erpdivalto/installationSql.txt.

Usage:
    py _preflight.py [--project DIR]

Sortie JSON {python, checks:[{name, ok, detail}], detected:{...}}.
Exit codes: 0 = aucun bloquant, 1 = element bloquant manquant.
"""

import argparse
import glob
import json
import os
import re
import sys


def find_implicite(project):
    hits = sorted(glob.glob(os.path.join(project, "implicites*.txt")))
    return hits[0] if hits else None


def derive_origin(implicite):
    try:
        with open(implicite, "r", encoding="cp1252", errors="replace") as f:
            text = f.read()
    except OSError:
        return None, None
    m = re.search(r"erp([Xx])(\d+)([A-Za-z]*)", text)
    if not m:
        return None, None
    minor = int(m.group(2))
    suffix = m.group(3).lower()
    prefix = "x." if minor >= 10 else "X."
    return f"{prefix}{minor}{suffix}", m.group(0)


def find_dico_dir(project):
    candidate = os.path.join(project, "fichiers")
    if os.path.isdir(candidate) and glob.glob(os.path.join(candidate, "*.dhsd")):
        return candidate
    # recherche d'un dossier contenant des *u.dhsd
    for root, _dirs, _files in os.walk(project):
        if glob.glob(os.path.join(root, "*.dhsd")):
            return root
    return None


def find_installation_sql(project):
    hits = glob.glob(os.path.join(project, "**", "installationSql.txt"), recursive=True)
    hits += glob.glob(os.path.join(project, "**", "installationsql.txt"), recursive=True)
    hits = sorted(set(hits))
    return hits[0] if hits else None


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Preflight checking-sql-migration-overloads")
    parser.add_argument("--project", default=os.getcwd(), help="Dossier projet (defaut cwd)")
    args = parser.parse_args()
    project = os.path.abspath(args.project)

    checks = []
    detected = {}
    blocking = False

    # Python
    py_ok = sys.version_info >= (3, 7)
    checks.append({"name": "python>=3.7", "ok": py_ok,
                   "detail": sys.version.split()[0]})
    if not py_ok:
        blocking = True

    # Implicite + version d'origine
    implicite = find_implicite(project)
    detected["implicite"] = implicite
    if implicite:
        origin, token = derive_origin(implicite)
        detected["origin_version"] = origin
        detected["origin_pack_token"] = token
        checks.append({"name": "implicite", "ok": True,
                       "detail": f"{implicite} (origine deduite: {origin} "
                                 f"depuis {token}) -- A CONFIRMER"})
    else:
        checks.append({"name": "implicite", "ok": False,
                       "detail": "implicites*.txt introuvable -- fournir --from a la main"})

    # Dico de surcharge
    dico_dir = find_dico_dir(project)
    detected["dico_dir"] = dico_dir
    if dico_dir:
        n = len(glob.glob(os.path.join(dico_dir, "*.dhsd")))
        checks.append({"name": "dico_surcharge", "ok": True,
                       "detail": f"{dico_dir} ({n} fichier(s) .dhsd)"})
    else:
        checks.append({"name": "dico_surcharge", "ok": False,
                       "detail": "aucun *.dhsd trouve -- requis pour la detection"})
        blocking = True

    # installationSql.txt
    inst = find_installation_sql(project)
    detected["installation_sql"] = inst
    if inst:
        checks.append({"name": "installationSql", "ok": True, "detail": inst})
    else:
        checks.append({"name": "installationSql", "ok": False,
                       "detail": "installationSql.txt introuvable -- fournir le chemin erpdivalto"})

    out = {"python": sys.version.split()[0], "project": project,
           "checks": checks, "detected": detected, "blocking": blocking}
    print(json.dumps(out, indent=2, ensure_ascii=False))
    sys.exit(1 if blocking else 0)


if __name__ == "__main__":
    main()
