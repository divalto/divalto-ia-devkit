#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lance les suites de tests de querying-diva-graph.

Lancer :
    py querying-diva-graph/tests/run_all.py

Exit 0 = toutes les suites passent ; exit 1 = au moins une suite en echec.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SUITES = [
    "test_version_du_graphe.py",
    "test_panne_et_casse.py",
    "test_appelant_sans_source.py",
    "test_recette_xmt.py",
    "test_gabarits_courants.py",
]


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for suite in SUITES:
        print("=" * 70)
        print("### " + suite)
        sys.stdout.flush()
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, "-B", os.path.join(HERE, suite)], env=env)
        if r.returncode != 0:
            echecs.append(suite)
    print("=" * 70)
    print("BILAN : %d/%d suites OK" % (len(SUITES) - len(echecs), len(SUITES)))
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
