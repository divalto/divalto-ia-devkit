#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lance les suites de tests du skill manipulating-dhsf-screens.

Aucun poste Divalto requis : cf. tests/README.md pour ce que chaque cas rejoue.

Lancer :
    py manipulating-dhsf-screens/tests/run_all.py

Exit 0 = toutes les suites passent ; exit 1 = au moins une suite en echec, ou qui laisse quelque chose
dans le temporaire.
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SUITES = [
    "test_surcharge_presomption.py",
    "test_grammaire_verifiee.py",
    "test_edition_verifiee.py",
    "test_masquage_colonne_verifiee.py",
    "test_enonces_masque.py",
    "test_relecture_effet.py",
    "test_pipeline_surcharge.py",
    "test_compagnons_surcharge.py",
    "test_clip_grille.py",
    "test_audit_obligatoires.py",
    "test_audit_filtres.py",
    "test_decoupage_lignes.py",
    "test_edition_existant.py",
    "test_bouton_toolbar.py",
    "test_find_free_arret.py",
    "test_traitements_masque.py",
    "test_variante_tableau.py",
    "test_verrou_conditionnel.py",
    "test_champ_sans_table.py",
    "test_masque_impression.py",
    "test_arbre_masque.py",
    "test_vecu_non_reproduit.py",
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

    # Un test ne laisse rien derriere lui : chaque suite tourne avec un temporaire propre au passage (TEMP, TMP,
    # TMPDIR) ; ce qu'elle y laisse -- un dossier dhsf_* dont le nettoyage aurait saute, par exemple -- fait
    # tomber le passage et nomme la suite.
    temp = tempfile.mkdtemp(prefix="mds_run_all_")
    env = dict(os.environ, TEMP=temp, TMP=temp, TMPDIR=temp)
    failed = []
    try:
        for suite in SUITES:
            print("=" * 70)
            print("### " + suite)
            print("=" * 70)
            r = subprocess.run([sys.executable, os.path.join(HERE, suite)], capture_output=True, env=env)
            sys.stdout.write(r.stdout.decode("utf-8", "replace"))
            err = r.stderr.decode("utf-8", "replace").strip()
            if err:
                sys.stdout.write(err + "\n")
            if r.returncode != 0:
                failed.append(suite)
            restes = sorted(os.listdir(temp))
            if restes:
                print("ECHEC : %s laisse %d element(s) dans le temporaire : %s" % (suite, len(restes), restes[:6]))
                failed.append("%s (temporaire)" % suite)
                for nom in restes:
                    p = os.path.join(temp, nom)
                    shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)
            print()
    finally:
        shutil.rmtree(temp, ignore_errors=True)

    print("=" * 70)
    if failed:
        print("BILAN : %d suite(s) en ECHEC -> %s" % (len(failed), ", ".join(failed)))
    else:
        print("BILAN : %d/%d suites OK" % (len(SUITES), len(SUITES)))
    print("=" * 70)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
