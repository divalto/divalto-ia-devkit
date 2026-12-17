#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Un point d'extension qui n'existe pas se dit, mesure a l'appui.

Un partenaire cherchait ou refuser l'impression d'une piece non conforme : quatre cycles de
compilation et de test, sans point d'accroche qui le permette. L'analyse doit savoir repondre « ce
point n'existe pas », avec la mesure, plutot que proposer le hook voisin. Mesure au standard X.13 :
les 60 points `Piece_Imp_*` sont 50 procedures sans retour et 10 fonctions dont aucun commentaire ne
dit un refus ; la documentation Divalto (« Retour a l'impression apres un point de traitement »)
donne trois valeurs de retour, aucune n'abandonne le document.

Ce skill est pilote par Claude : ces cas verifient la CONSIGNE ecrite (`reference/workflow.md`).

Lancer :
    py analyzing-diva-request/tests/test_point_inexistant.py
"""
import io
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
WORKFLOW = os.path.join(os.path.dirname(HERE), "reference", "workflow.md")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def plat(t):
    t = "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[*`]", "", t).split())


def section():
    t = io.open(WORKFLOW, encoding="utf-8").read().replace("\r\n", "\n")
    m = re.search(r"\n### Un point d'extension qui n'existe pas\n(.*?)(?=\n#{2,3} |\n---)", t, re.S)
    assert m, "section « Un point d'extension qui n'existe pas » absente de workflow.md"
    return plat(m.group(1))


@cas("1. La consigne : repondre « ce point n'existe pas », mesure a l'appui, pas le point voisin")
def cas_consigne():
    s = section()
    for attendu in ("ce point n'existe pas", "mesure a l'appui", "pas le point voisin",
                    "les declarations recensees", "lu chez son appelant", "ce qui existe ailleurs dans la chaine"):
        assert attendu in s, "absent : %s" % attendu
    return "consigne et trois elements de mesure"


@cas("2. L'exemple mesure : l'impression d'une piece, les points recenses et la documentation citee")
def cas_exemple():
    s = section()
    for attendu in ("60 points Piece_Imp_ sont 50 procedures, sans retour", "Piece_Imp_Document_Av", "10 fonctions",
                    "Retour a l'impression apres un point de traitement",
                    "Aucun de ces points n'est declare comme un refus de l'impression",
                    "Piece_Imp_Traiter_Une_Ligne_Devis"):
        assert attendu in s, "absent : %s" % attendu
    # ce que le moteur fait du 'N' n'est pas lu : la page ne lui prete pas « un autre sens » que le refus
    assert "dans un autre sens" not in s, "un sens prete au 'N' d'une fonction dont le moteur protege lit le retour"
    return "Piece_Imp_*, documentation Ymig"


@cas("2b. Le renvoi vers les cartes du skill coding-diva-advanced, et les pages existent")
def cas_renvoi():
    s = section()
    for attendu in ("skill coding-diva-advanced", "reference/points-accroche-impression-piece.md",
                    "reference/points-accroche-piece.md"):
        assert attendu in s, "absent : %s" % attendu
    cda = os.path.join(os.path.dirname(os.path.dirname(HERE)), "coding-diva-advanced", "reference")
    for page in ("points-accroche-impression-piece.md", "points-accroche-piece.md"):
        assert os.path.isfile(os.path.join(cda, page)), "page absente : %s" % page
    return "deux renvois, pages presentes"


@cas("3. Rien de non confirme : ni « a confirmer » ni « non verifie », ni effet suppose d'un retour lu par un module protege")
def cas_confirme():
    s = section().lower()
    for interdit in ("a confirmer", "non verifie", "probablement", "sans doute"):
        assert interdit not in s, "formulation non confirmee : %s" % interdit
    return "aucune reserve"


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
