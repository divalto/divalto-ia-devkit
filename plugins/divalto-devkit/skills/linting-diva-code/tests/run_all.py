#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lance les suites de tests du skill linting-diva-code.

Aucun poste Divalto requis : les cas fabriquent des fichiers DIVA minimaux en
ISO-8859-1 + CRLF dans un repertoire temporaire (cf. tests/README.md).

Lancer :
    py linting-diva-code/tests/run_all.py

Exit 0 = toutes les suites passent ; exit 1 = au moins une suite en echec.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SUITES = [
    "test_faux_positifs.py",
    "test_casse.py",
    "test_coherence_catalogue.py",
    "test_s11_s12_e18.py",
    "test_formule_groupbox.py",
    "test_message_s12.py",
    "test_ci03_conditions.py",
    "test_jetons_en_contexte.py",
    "test_recopie_plus_courte.py",
    "test_modules_et_sections.py",
    "test_parametre_adresse.py",
    "test_declarations_orphelines.py",
    "test_code_sortie.py",
    "test_audit_repertoire.py",
    "test_compagnons_herites.py",
    "test_audit_candidats.py",
    "test_commentaires.py",
    "test_decoupage_lignes.py",
    "test_ci06_groupby.py",
    "test_recordsql_consomme.py",
    "test_patron_du_standard.py",
    "test_r12_boucle_reader.py",
    "test_r15_updatewhere.py",
    "test_erreurs_compilation.py",
    "test_snippet_borne.py",
    "test_e19_telnet.py",
    "test_e23_bouton_identifiant.py",
    "test_dhsf_info_declarations.py",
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
