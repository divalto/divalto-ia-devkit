#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ce qu'est un commentaire DIVA : `;` -- et `;*` --, jamais `//`.

« Le caractere ; indique que tout ce qui suit dans la ligne est a considerer comme etant un
commentaire » (Manuel de reference Diva, « Presentation du source ») ; le standard X.13 compte
562 968 lignes de `.dhsp` qui commencent par `;` (dont 243 456 par `;*`) et aucune ligne de source
qui commence par `//`. Le linter disait l'inverse : `is_comment_line` ne reconnaissait que `//`,
`strip_comment` et l'analyseur de structure prenaient `//` pour un commentaire ; l'outil de
candidats acceptait une marque `// devkit:`. Defaut ancien, corrige ici.

Sur le standard, la correction ne change aucun constat (mesure) : les regles retiraient deja le `;`
par `strip_comment`. Ces cas gardent donc le CONTRAT des fonctions, que chaque regle suppose.

Lancer :
    py linting-diva-code/tests/test_commentaires.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(SKILL, "scripts"))
import lint_diva  # noqa: E402
import _structural_parser  # noqa: E402


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass
    echecs = []

    def check(titre, cond, detail=""):
        print(("  OK    %s" % titre) if cond else ("  ECHEC %s  %s" % (titre, detail)))
        if not cond:
            echecs.append(titre)

    lignes = {"; note": True, "   ;* bandeau": True, ";": True, "// note": False,
              "   x = 1 ; note": False, "x = 1": False}
    obtenu = {l: lint_diva.is_comment_line(l) for l in lignes}
    check("1. is_comment_line : une ligne qui commence par ; ou ;* est un commentaire ; // n'en est pas un",
          obtenu == lignes, str(obtenu))

    attendus = {"   x = 1 ; note": "x = 1 ", ";* bandeau": "", "// x ; y": "// x ",
                'Texte = "a;b" ; c': 'Texte = "a;b" '}
    obtenu = {l: lint_diva.strip_comment(l) for l in attendus}
    check("2. strip_comment : retire ; (hors chaine) et la suite ; // n'est pas retire",
          obtenu == attendus, str(obtenu))

    pat = _structural_parser.COMMENT_LINE_PAT
    check("3. l'analyseur de structure saute ; et ;*, pas //",
          bool(pat.match("  ; x")) and bool(pat.match(";* x")) and not pat.match("// x"))

    page = open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read()
    check("4. la page ne presente plus // comme un commentaire DIVA",
          "`;` ou `//`" not in page and "(`;`, `;*` compris)" in page)

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
