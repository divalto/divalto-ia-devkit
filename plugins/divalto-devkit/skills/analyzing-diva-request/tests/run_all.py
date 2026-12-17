#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lance les suites de tests du skill analyzing-diva-request.

Aucun poste ERP requis : l'orchestrateur est pilote par Claude, les cas portent sur la
consigne ecrite et les commandes documentees.

Lancer :
    py analyzing-diva-request/tests/run_all.py

Exit 0 = toutes les suites passent ; exit 1 = au moins une suite en echec.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SUITES = [
    "test_perimetre_version.py",
    "test_pistes_ecartees.py",
    "test_recenser_avant_modifier.py",
    "test_point_inexistant.py",
    "test_sorties_hors_plugin.py",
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
