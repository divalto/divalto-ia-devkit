#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lance les suites de tests du skill managing-diva-dictionaries.

Aucun poste Divalto requis : les cas fabriquent des dictionnaires `.dhsd` minimaux
en ISO-8859-1 + CRLF dans un repertoire temporaire (cf. tests/README.md).

Lancer :
    py managing-diva-dictionaries/tests/run_all.py

Exit 0 = toutes les suites passent ; exit 1 = au moins une suite en echec.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SUITES = [
    "test_compare_dhsd_versions.py",
    "test_options_table_specifique.py",
    "test_coherence_doc.py",
    "test_codes_regles.py",
    "test_nature_decimales.py",
    "test_ecriture_sure.py",
    "test_page_dhsd_surcharge_synchro.py",
    "test_table_de_surcharge.py",
    "test_dict16_dictionnaire_propre.py",
    "test_pas_de_verdict.py",
    "test_filet_ecritures.py",
    "test_ajout_index.py",
    "test_identifiant_fichier.py",
    "test_generateur_datem_lettre.py",
    "test_inventorier_surcharge.py",
    "test_colonne_sql.py",
    "test_groupes_audit.py",
    "test_retrouver_structure.py",
    "test_taxonomie_fk.py",
    "test_champ_ancre_taille_inconnue.py",
    "test_fenetres_unions.py",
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
