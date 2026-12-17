#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Un appelant livre compile seul echappe au grep : la recette des appels transactionnels le dit.

`reference/cypher-recipes.md` completait les appels transactionnels du graphe « par un grep du nom
de procedure dans les sources locales (cote programme appelant, le grep reste le moyen sur de
retrouver les cibles `TNT_Xmt_Call`) ». Mesure au graphe X.13 : 57 fichiers appellent par
`TNT_Xmt_Call` (528 aretes) ; 56 n'ont pas de source dans le pack -- dont 53 programmes Telnet
`*pprf*` --, un seul est livre (`wmttrf028.dhsp`, 2 aretes). Le grep y rend zero, et ce zero ne
prouve rien : meme famille que #830 (un symbole porte par un objet compile, invisible a une
recherche sur les sources). Defaut ancien, corrige par une nuance et un renvoi a la regle de
`searching-erp-sources`.

Lancer :
    py querying-diva-graph/tests/test_appelant_sans_source.py
"""
import io
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(os.path.dirname(HERE), "reference", "cypher-recipes.md")
PIEGES = os.path.join(os.path.dirname(HERE), "reference", "mcp-query-pitfalls.md")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def plat(t):
    t = re.sub(r"\n[ \t]*>", "\n", t)
    t = "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[*`\"]", "", t).lower().split())


def encadre():
    t = io.open(PAGE, encoding="utf-8").read()
    m = re.search(r"> \*\*`get_call_graph` ne suffit PAS.*?(?=\n\s*\n)", t, re.S)
    assert m, "encadre « get_call_graph ne suffit PAS » introuvable"
    return plat(m.group(0))


@cas("Defaut ancien -- get_call_graph rend les appels transactionnels : l'encadre ne dit plus le contraire")
def cas_get_call_graph():
    e = encadre()
    assert "ne remonte que les relations calls statiques" not in e, "l'encadre dit encore : statiques seulement"
    for attendu in ("il rend bien les appels transactionnels", "incoming_xmt_calls", "outgoing_xmt_calls",
                    "get_call_graph(wmttrf028.dhsp, outgoing)", "il part d'un programme"):
        assert attendu in e, "absent : %s" % attendu
    t = io.open(PAGE, encoding="utf-8").read()
    assert "CALLS statiques uniquement" not in t, "la table « Limitations connues » dit encore : statiques seulement"
    return "trois modes, borne par programme"


@cas("Recette inverse -- un module protege qui appelle une ouverture : la recette « appelant livre » rend 0, "
     "la page donne le filtre inverse")
def cas_sens_inverse():
    t = io.open(PIEGES, encoding="utf-8").read().replace("\r\n", "\n")
    section = t.split("## 4.", 1)[1].split("\n## ", 1)[0]
    blocs = re.findall(r"```cypher\n(.*?)```", section, re.S)
    inverse = [b for b in blocs if "s.body STARTS WITH 'Programme prot'" in b and "NOT s.body" not in b]
    assert inverse, "section 4 : aucune recette qui garde les appelants proteges"
    assert "c.mode" in inverse[0] and "LIMIT" in inverse[0], inverse[0]
    p = plat(section)
    for attendu in ("le sens inverse", "elle rend 0 ligne", "bb_chargement_ap", "ce zero ne prouve pas",
                    "searching-erp-sources"):
        assert attendu in p, "section 4 -- absent : %s" % attendu
    return "filtre inverse, mesure sur Bb_chargement_ap"


@cas("Defaut ancien -- le grep ne retrouve les cibles TNT_Xmt_Call que d'un source livre ; mesure "
     "et renvoi a la regle de recherche")
def cas_nuance():
    e = encadre()
    for attendu in ("le grep retrouve les cibles tnt_xmt_call d'un source livre",
                    "un appelant livre compile seul echappe au grep", "56 des 57 fichiers",
                    "une recherche vide n'y prouve rien", "searching-erp-sources",
                    "ce qu'une recherche dans les sources ne prouve pas"):
        assert attendu in e, "absent : %s" % attendu
    return "nuance, mesure, renvoi"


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
