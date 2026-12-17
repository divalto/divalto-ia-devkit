#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lance les suites de tests du skill compiling-diva-projects (liste SUITES).

Aucun xwin7 ni poste Divalto requis (cf. tests/README.md).

Lancer :
    py compiling-diva-projects/tests/run_all.py

Exit 0 = toutes les suites passent ; exit 1 = au moins une suite en echec.
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SUITES = [
    "test_parse_compilation.py",
    "test_generate_harness.py",
    "test_compile_project.py",
    "test_enonces_compilation.py",
    "test_diagnostic_clip_grille.py",
    "test_decoupage_lignes.py",
    "test_fin_de_valeur.py",
    "test_tous_les_projets.py",
    "test_catalogue_erreurs.py",
    "test_module_introuvable.py",
    "test_description_declencheurs.py",
    "test_guillemets_powershell.py",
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

    # Un test ne laisse rien derriere lui : les scripts de compile_project.py qu'une suite poserait dans le
    # dossier temporaire du systeme (son repli voulu quand le chemin du .ps1 serait trop long) font tomber
    # le passage (defaut ancien : trois .ps1 et six captures laisses a chaque passage).
    temp = tempfile.gettempdir()
    deja = {f for f in os.listdir(temp) if f.startswith("compile_project_")}
    failed = []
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
            failed.append(suite)
        print()

    neufs = sorted({f for f in os.listdir(temp) if f.startswith("compile_project_")} - deja)
    if neufs:
        print("ECHEC : %d fichier(s) compile_project_* laisse(s) dans %s pendant le passage : %s (un usage reel "
              "du skill pendant les tests en ajouterait aussi)" % (len(neufs), temp, neufs[:6]))
        failed.append("temp du systeme")

    print("=" * 70)
    if failed:
        print("BILAN : %d suite(s) en ECHEC -> %s" % (len(failed), ", ".join(failed)))
    else:
        print("BILAN : %d/%d suites OK" % (len(SUITES), len(SUITES)))
    print("=" * 70)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
