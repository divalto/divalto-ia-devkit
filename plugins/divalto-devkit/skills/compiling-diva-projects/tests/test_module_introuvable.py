#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Erreur 99, cause 3 : le module qui manque, quand le grep des sources ne le trouve pas.

#830 : trois `Erreur 99 : Mot inconnu` sur des symboles « utilises partout » ; un grep des sources
ne trouvait aucune declaration, d'ou la conclusion qu'ils n'existaient pas ou etaient specifiques.
L'un vivait dans un module livre compile seul (`Next_Mouv`, declaree par `gtpmfic.dhop`), un autre
etait un alias porte par un include (`define Mes_Alert = G3_Mes_Alert`). Le « piege de la cause 3 »
du catalogue disait que le module n'est « pas toujours greppable », sans dire comment le trouver.
Il nomme desormais l'outil de `searching-erp-sources` qui passe du nom a l'objet qui le declare, et
ce qu'il reste a chercher dans les sources quand aucun objet ne le declare.

Lancer :
    py compiling-diva-projects/tests/test_module_introuvable.py
"""
import io
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(os.path.dirname(HERE), "reference", "compilation-errors.md")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def plat(t):
    t = "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[*`\"]", "", t).lower().split())


def piege():
    t = io.open(PAGE, encoding="utf-8").read()
    m = re.search(r"\*\*Piege de la cause 3\*\*.*?(?=\n\s*\n)", t, re.S)
    assert m, "paragraphe « Piege de la cause 3 » introuvable"
    return plat(m.group(0))


@cas("#830 -- le piege de la cause 3 nomme l'outil qui passe du nom a l'objet qui le declare")
def cas_outil():
    p = piege()
    for attendu in ("searching-erp-sources/scripts/extract_dhop_protos.py <dossier des objets> --function <nom>",
                    "l'objet dont l'interface declare", "searching-erp-sources", "#830"):
        assert attendu in p, "absent : %s" % attendu
    return "outil et skill nommes"


@cas("#830 -- aucun objet ne le declare : un alias d'include ou une constante, a chercher dans les sources")
def cas_alias():
    p = piege()
    for attendu in ("aucun objet ne le declare", "alias", "define <nom> = <autre>", "include",
                    "constante (cause 5)", "dans les sources"):
        assert attendu in p, "absent : %s" % attendu
    return "alias et constante"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            print("  OK   %s\n         -> %s" % (titre, fn()))
        except Exception as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s: %s" % (titre, type(e).__name__, str(e)[:400]))
    print("\nBILAN : %d/%d cas OK" % (len(CAS) - len(echecs), len(CAS)) if not echecs
          else "\nBILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
