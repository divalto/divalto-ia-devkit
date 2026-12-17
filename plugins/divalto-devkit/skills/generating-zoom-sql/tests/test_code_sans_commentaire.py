#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""validate_zoom lit le code sans son commentaire DIVA : `;` -- et `;*` --, jamais `//`.

« Le caractere ; indique que tout ce qui suit dans la ligne est a considerer comme etant un
commentaire » (Manuel de reference Diva, « Presentation du source ») ; aucune ligne de source du
standard X.13 ne commence par `//`. `_code` prenait pourtant `//` pour un commentaire : defaut
ancien, corrige.

Lancer :
    py generating-zoom-sql/tests/test_code_sans_commentaire.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import validate_zoom  # noqa: E402


def main():
    attendus = {"// a ; b": "// a ", ";* bandeau": "", "   x = 1 ; note": "x = 1 ",
                'Texte = "a;b" ; c': 'Texte = "a;b" '}
    obtenu = {l: validate_zoom._code(l) for l in attendus}
    ok = obtenu == attendus
    print(("  OK    " if ok else "  ECHEC ") + "1. _code retire ; et ;* (hors chaine), pas //" + ("" if ok else "  " + str(obtenu)))
    print("")
    print("BILAN : tous les cas passent" if ok else "BILAN : 1 cas en echec -- 1.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
