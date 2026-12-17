#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Lance les 5 suites de tests du skill syncing-diva-sql.

Ni xwin7, ni poste Divalto, ni SQL Server ne sont requis : la suite contre une
vraie base se saute toute seule quand aucune base n'est fournie (cf. tests/README.md).

Lancer :
    py syncing-diva-sql/tests/run_all.py

Exit 0 = toutes les suites passent ; exit 1 = au moins une suite en echec.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SUITES = [
    "test_parse_synchro.py",
    "test_verify_synchro.py",
    "test_verify_synchro_base.py",
    "test_enonces_skill.py",
    "test_description_declencheurs.py",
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

    failed, sautees = [], []
    for suite in SUITES:
        print("=" * 70)
        print("### " + suite)
        print("=" * 70)
        r = subprocess.run([sys.executable, os.path.join(HERE, suite)],
                           capture_output=True)
        sortie = r.stdout.decode("utf-8", "replace")
        sys.stdout.write(sortie)
        err = r.stderr.decode("utf-8", "replace").strip()
        if err:
            sys.stdout.write(err + "\n")
        if r.returncode != 0:
            failed.append(suite)
        elif sortie.lstrip().startswith("SAUTEE"):
            # Une suite sautee n'a rien mesure : la compter « OK » affichait une
            # verification qui n'avait pas eu lieu.
            sautees.append(suite)
        print()

    print("=" * 70)
    if failed:
        print("BILAN : %d suite(s) en ECHEC -> %s" % (len(failed), ", ".join(failed)))
    else:
        print("BILAN : %d/%d suites OK%s" % (
            len(SUITES) - len(sautees), len(SUITES),
            (", %d SAUTEE(S), rien n'y a ete mesure -> %s" % (len(sautees), ", ".join(sautees)))
            if sautees else ""))
    print("=" * 70)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
