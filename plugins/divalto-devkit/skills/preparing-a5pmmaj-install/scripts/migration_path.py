#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Calcule le cheminement d'une migration de base Divalto depuis `installationSql.txt`.

Le fichier `installationSql.txt` d'un repertoire d'installation A5PMMAJ decrit :
- la correspondance version UX / pack : lignes `<VERSIONUX>X.5<PACK>215d` ;
- les chemins de migration : lignes `<DE>X.5<VERS>X.6` (une transition) et `<DE>X.5<VERS>X.5`
  (ligne identite, ignoree) ;
- les scripts par version : `<ORDRE>n<VERSION>v<SCRIPT>f.sql` (hors perimetre ici).

Le cheminement suit les transitions depuis la version initiale jusqu'a la version finale.
La version initiale n'a pas de repertoire a preparer (elle est incarnee par le FHSQL de la base
client) : seules les versions intermediaires et la version finale sont renvoyees.

Usage :
    py migration_path.py --installation-sql <...>\\installationSql.txt --from X.5 --to x.13
    py migration_path.py ... --format json

Codes retour : 0 ok, 2 erreur (fichier, version inconnue, version finale non atteignable).
"""
import argparse
import json
import os
import re
import sys

RE_DE_VERS = re.compile(r"^<DE>([^<]+)<VERS>([^<\s]+)")
RE_VERSION_PACK = re.compile(r"^<VERSIONUX>([^<]+)<PACK>([^<\s]+)")


def folder_name(version):
    """`x.10` -> `VersionX10`, `7.5e` -> `Version75E` (convention des dossiers du repertoire)."""
    return "Version" + version.replace(".", "").upper()


def parse_installation_sql(path):
    """Renvoie (transitions, packs, libelles, avertissements).

    transitions : version (minuscules) -> version suivante (ecriture d'origine)
    packs       : version (minuscules) -> pack
    libelles    : version (minuscules) -> ecriture d'origine
    """
    transitions, packs, labels, warnings = {}, {}, {}, []
    with open(path, "r", encoding="cp1252", errors="replace") as fh:
        for raw in fh:
            line = raw.rstrip("\r\n")
            m = RE_DE_VERS.match(line)
            if m:
                a, b = m.group(1).strip(), m.group(2).strip()
                labels.setdefault(a.lower(), a)
                labels.setdefault(b.lower(), b)
                if a.lower() == b.lower():
                    continue                      # ligne identite
                if a.lower() in transitions and transitions[a.lower()].lower() != b.lower():
                    warnings.append("deux transitions depuis %s : %s et %s (premiere conservee)"
                                    % (a, transitions[a.lower()], b))
                    continue
                transitions.setdefault(a.lower(), b)
                continue
            m = RE_VERSION_PACK.match(line)
            if m:
                packs[m.group(1).strip().lower()] = m.group(2).strip()
    return transitions, packs, labels, warnings


def compute_path(transitions, labels, packs, version_from, version_to, install_dir=None, max_steps=100):
    """Suit les transitions de `version_from` (exclue) a `version_to` (incluse)."""
    cur, dst = version_from.strip().lower(), version_to.strip().lower()
    if cur not in labels:
        raise ValueError("version initiale inconnue dans les chemins de migration : %s" % version_from)
    if dst not in labels:
        raise ValueError("version finale inconnue dans les chemins de migration : %s" % version_to)
    steps = []
    while cur != dst:
        if cur not in transitions:
            raise ValueError("pas de transition depuis %s : la version finale %s n'est pas atteignable"
                             % (labels[cur], version_to))
        if len(steps) >= max_steps:
            raise ValueError("boucle dans les chemins de migration")
        cur = transitions[cur].lower()
        version = labels[cur]
        folder = folder_name(version)
        steps.append({
            "ordre": len(steps) + 1,
            "version": version,
            "dossier": folder,
            "pack": packs.get(cur, ""),
            "existe": (os.path.isdir(os.path.join(install_dir, folder)) if install_dir else None),
        })
    return steps


def main(argv=None):
    parser = argparse.ArgumentParser(description="Cheminement d'une migration de base Divalto (installationSql.txt)")
    parser.add_argument("--installation-sql", required=True, help="chemin de installationSql.txt")
    parser.add_argument("--from", dest="version_from", required=True, help="version initiale, ex. X.5")
    parser.add_argument("--to", dest="version_to", required=True, help="version finale, ex. x.13")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    args = parser.parse_args(argv)

    if not os.path.isfile(args.installation_sql):
        print("ERREUR : fichier introuvable : %s" % args.installation_sql, file=sys.stderr)
        return 2
    install_dir = os.path.dirname(os.path.abspath(args.installation_sql))
    transitions, packs, labels, warnings = parse_installation_sql(args.installation_sql)
    try:
        steps = compute_path(transitions, labels, packs, args.version_from, args.version_to, install_dir)
    except ValueError as exc:
        print("ERREUR : %s" % exc, file=sys.stderr)
        return 2

    result = {
        "installation_sql": os.path.abspath(args.installation_sql),
        "from": args.version_from, "to": args.version_to,
        "cheminement": steps,
        "versions": [s["dossier"][len("Version"):] for s in steps],
        "dossiers_absents": [s["dossier"] for s in steps if s["existe"] is False],
        "warnings": warnings,
    }
    if args.format == "json":
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("Cheminement %s -> %s (%d version(s) a preparer)" % (args.version_from, args.version_to, len(steps)))
        print("%-6s %-8s %-12s %-6s %s" % ("Ordre", "Version", "Dossier", "Pack", "Existe"))
        for s in steps:
            print("%-6d %-8s %-12s %-6s %s" % (s["ordre"], s["version"], s["dossier"], s["pack"],
                                              {True: "oui", False: "NON", None: "?"}[s["existe"]]))
        print("versions=%s" % ",".join(result["versions"]))
        for w in warnings:
            print("AVERTISSEMENT : %s" % w)
        if result["dossiers_absents"]:
            print("ATTENTION : dossier(s) absent(s) du repertoire d'installation : %s"
                  % ", ".join(result["dossiers_absents"]))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # JSON accentue lu en UTF-8 par l'appelant
    sys.exit(main())
