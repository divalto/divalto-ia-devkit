#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lance les suites de tests du skill understanding-integrator-workspace.

Aucun poste Divalto requis : cf. tests/README.md pour ce que chaque cas rejoue.

Lancer :
    py understanding-integrator-workspace/tests/run_all.py

Exit 0 = toutes les suites passent ; exit 1 = au moins une suite en echec.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SUITES = [
    "test_convention_nommage.py",
    "test_msys_pathconv.py",
    "test_enonces_resolution.py",
    "test_dhfd.py",
    "test_decoupage_lignes.py",
    "test_fin_de_valeur.py",
    "test_recette_sql.py",
    "test_contrat_connexion.py",
    "test_cheminbases.py",
    "test_contrat_session.py",
    "test_tables_harmony.py",
    "test_profil_implicite.py",
    "test_references_serveur.py",
    "test_protocole_session.py",
]


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")

    failed = []
    for suite in SUITES:
        print("=" * 70)
        print("### " + suite)
        print("=" * 70)
        r = subprocess.run([sys.executable, os.path.join(HERE, suite)], capture_output=True)
        sys.stdout.write(r.stdout.decode("utf-8", "replace"))
        err = r.stderr.decode("utf-8", "replace").strip()
        if err:
            sys.stdout.write(err + "\n")
        if r.returncode != 0:
            failed.append(suite)
        print()

    print("=" * 70)
    if failed:
        print("BILAN : %d suite(s) en ECHEC -> %s" % (len(failed), ", ".join(failed)))
    else:
        print("BILAN : %d/%d suites OK" % (len(SUITES), len(SUITES)))
    print("=" * 70)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
