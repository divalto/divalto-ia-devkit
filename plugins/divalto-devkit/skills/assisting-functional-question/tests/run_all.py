#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lance les suites de tests du skill assisting-functional-question.

Aucun poste ERP requis : les cas portent sur la coherence interne du catalogue de
patterns, qui est tenu a la main.

Lancer :
    py assisting-functional-question/tests/run_all.py

Exit 0 = toutes les suites passent ; exit 1 = au moins une suite en echec.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SUITES = [
    "test_catalogue_patterns.py",
    "test_racines_version.py",
    "test_procedure_citee.py",
    "test_diagnostics_muets.py",
    "test_contributions_catalogues.py",
    "test_livre_de_bord_niveaux.py",
]


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")

    # Une suite posee dans tests/ et absente de SUITES ne tournerait jamais : le passage tombe et la nomme.
    oubliees = sorted(f for f in os.listdir(HERE) if f.startswith("test_") and f.endswith(".py") and f not in SUITES)
    if oubliees:
        print("ECHEC : %d suite(s) de tests/ absente(s) de SUITES, jamais lancee(s) : %s"
              % (len(oubliees), ", ".join(oubliees)))
        sys.exit(1)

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
