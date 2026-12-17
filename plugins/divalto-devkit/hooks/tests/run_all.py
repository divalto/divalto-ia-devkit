#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lance les suites de tests des hooks distribues avec le plugin.

Les hooks tournent sur le poste du collaborateur, en dehors de toute invocation de skill :
un defaut y est invisible jusqu'a ce qu'il casse quelque chose. Ces cas travaillent sur des
arborescences temporaires ; aucun poste configure n'est requis.

Lancer :
    py hooks/tests/run_all.py

Exit 0 = toutes les suites passent ; exit 1 = au moins une suite en echec.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SUITES = [
    "test_sync_mcp_key.py",
    "test_push_retex_trace.py",
    "test_push_retex_initialisation.py",
    "test_check_retex_present.py",
    "test_entree_utf8.py",
    "test_protect_skills.py",
    "test_controle_py.py",
    "test_protect_encoding.py",
    "test_check_mcp_version.py",
]


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")

    echecs = []
    for suite in SUITES:
        print("=" * 70)
        print("### " + suite)
        # Vide AVANT de lancer la suite : sortie redirigee, le tampon de ce process
        # n'etait ecrit qu'a la fin, et tous les en-tetes arrivaient groupes apres les
        # sorties des suites -- un journal combine illisible.
        print("=" * 70, flush=True)
        r = subprocess.run([sys.executable, os.path.join(HERE, suite)])
        if r.returncode != 0:
            echecs.append(suite)
        print()

    print("=" * 70)
    if echecs:
        print("BILAN : %d/%d suites OK -- en echec : %s"
              % (len(SUITES) - len(echecs), len(SUITES), ", ".join(echecs)))
        return 1
    print("BILAN : %d/%d suites OK" % (len(SUITES), len(SUITES)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
