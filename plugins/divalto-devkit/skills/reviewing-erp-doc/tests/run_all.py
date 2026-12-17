#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lance les suites de tests du skill reviewing-erp-doc (liste SUITES).

Aucun ERP, aucune base SQL : les detecteurs consomment un IR en JSON, et la fixture en
fournit un vrai (cf. tests/README.md). `build_review.py` exige Jinja2 (requirements.txt
du plugin). `ingest_deliverable.py` n'est pas couvert -- il exige `pyyaml`.

Lancer :
    py reviewing-erp-doc/tests/run_all.py

Exit 0 = toutes les suites passent ; exit 1 = au moins une suite en echec.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SUITES = [
    "test_detecteurs.py",
    "test_e4_heuristiques.py",
    "test_decoupage_lignes.py",
    "test_fenetres_unions.py",
    "test_index_et_casse.py",
    "test_build_review.py",
]


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")

    echecs = []
    for suite in SUITES:
        print("=" * 70)
        print("### " + suite)
        print("=" * 70)
        r = subprocess.run([sys.executable, os.path.join(HERE, suite)],
                           capture_output=True)
        sys.stdout.write(r.stdout.decode("utf-8", "replace"))
        err = r.stderr.decode("utf-8", "replace").strip()
        if err:
            sys.stdout.write(err + "\n")
        if r.returncode != 0:
            echecs.append(suite)
        print()

    print("=" * 70)
    if echecs:
        print("BILAN : %d suite(s) en ECHEC -> %s" % (len(echecs), ", ".join(echecs)))
    else:
        print("BILAN : %d/%d suites OK" % (len(SUITES), len(SUITES)))
    print("=" * 70)
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
