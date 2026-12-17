#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""La table des conventions de nommage nomme la fonction de domaine de valeurs d'un champ, que le gabarit ne genere pas.

#1036 : un champ oui/non ajoute a une entite generee n'avait pas de liste de valeurs ; la table des conventions
de `reference/mchk-structure.md` ne disait ni le nom de la fonction (`GetValues_<TABLE>_Field_<Champ>`), ni que le
gabarit ne la produit pas. Le cas confronte aussi la page au gabarit : la ligne dit « non generee », le gabarit
ne doit en effet en generer aucune.

Lancer :
    py generating-objet-metier/tests/test_domaine_valeurs.py
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
PAGE = os.path.join(SKILL, "reference", "mchk-structure.md")
GABARIT = os.path.join(SKILL, "scripts", "templates", "mchk.dhsp.j2")


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    page = io.open(PAGE, encoding="utf-8").read()
    ligne = next((l for l in page.splitlines() if l.startswith("| Domaine de valeurs d'un champ |")), "")
    fails = []

    def check(label, cond, detail=""):
        print(("  OK   " if cond else "  ECHEC ") + label + ("" if cond else "\n         " + str(detail)[:400]))
        if not cond:
            fails.append(label)

    check("#1036 : la table nomme GetValues_{TABLE_MAJUSCULE}_Field_{Champ}, non generee par le template",
          "`GetValues_{TABLE_MAJUSCULE}_Field_{Champ}` (non generee par le template" in ligne
          and "`GetValues_OuiNon()` rend 1 = Non, 2 = Oui" in ligne, ligne or "ligne absente de la table")
    gabarit = io.open(GABARIT, encoding="utf-8").read() if os.path.isfile(GABARIT) else None
    check("le gabarit ne genere en effet aucune fonction GetValues_ (ce que la ligne affirme)",
          gabarit is not None and not re.search(r"\bGetValues_", gabarit), "gabarit : %s" % GABARIT)
    print("")
    print("BILAN : %s" % ("%d cas en ECHEC" % len(fails) if fails else "2/2 cas OK"))
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
