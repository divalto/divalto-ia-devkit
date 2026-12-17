#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lance les suites de tests du skill allocating-zoom-numbers.

Aucun acces aux sources ERP requis : les cas portent sur la constante d'allocation, les
garde-fous du script, les enonces des pages, et la lecture des sources du used-set (un faux
lecteur ISAM tient la place de la DLL).

Lancer :
    py allocating-zoom-numbers/tests/run_all.py

Exit 0 = toutes les suites passent ; exit 1 = au moins une suite en echec.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SUITES = [
    "test_plage_allocation.py",
    "test_lecture_sources.py",
]


def main():
    if hasattr(sys.stdout, "reconfigure") and \
            (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")

    echecs = []
    for suite in SUITES:
        print("=" * 70)
        print("### " + suite)
        print("=" * 70)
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
