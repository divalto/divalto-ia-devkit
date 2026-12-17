#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le libelle d'un tunnel ne tient pas compte de la casse : la page reference/tunnels.md le dit.

#640 : cherchant qui alimente une donnee recue par `PingReceiveAndDelete`, une recherche sensible a la
casse sur le libelle (ecrit en minuscules par le recepteur) n'a rien trouve ; l'emetteur l'ecrivait
dans une autre casse. Conclusion annoncee -- « le Ping n'est jamais emis » -- fausse.

Regle : la casse ne joue pas, un `Ping("GT612")` est lu par un
`PingReceive("gt612")` ; une recherche de symbole se fait sans la casse. Le standard X.13 en porte
l'exemple : `gttq612.dhsp` emet `Ping("GT612", GT612)` avant `ProgramGoto "GTTQ613.dhop"`,
`gttq613.dhsp` lit `PingReceive("gt612",gt612)`. La regle de recherche (casse, temoin) vit dans
`searching-erp-sources` ; la page des tunnels y renvoie.

Lancer :
    py coding-diva-advanced/tests/test_tunnels_casse.py
"""
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
from _communs import bloc, lire, section  # noqa: E402

PAGE = os.path.join(SKILL, "reference", "tunnels.md")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def plat(t):
    t = "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[*`]", "", t).lower().split())


def paragraphe(brut=False):
    s = section(lire(PAGE), "## Ping / Pong")
    assert s, "section « Ping / Pong » absente"
    b = bloc(s, "Le libelle")
    if brut:  # sans emphase ni accents, mais la casse gardee
        t = "".join(c for c in unicodedata.normalize("NFD", b) if unicodedata.category(c) != "Mn")
        return " ".join(re.sub(r"[*`]", "", t).split())
    return plat(b)


@cas("Regle (#640) -- le libelle ne tient pas compte de la casse, exemple du standard")
def cas_casse():
    p = paragraphe()
    assert p, "paragraphe sur la casse du libelle absent de la section Ping / Pong"
    for attendu in ("ne tient pas compte de la casse", "gttq612.dhsp", "gttq613.dhsp"):
        assert attendu in p, "absent : %s" % attendu
    # l'exemple prouve la decision par ses DEUX casses : lu sans normaliser la casse
    brut = paragraphe(brut=True)
    for attendu in ('Ping("GT612", GT612)', 'PingReceive("gt612", gt612)'):
        assert attendu in brut, "exemple absent, ou dans une autre casse : %s" % attendu
    return "regle et exemple, dans ses deux casses"


@cas("#640 -- chercher qui emet ou lit un libelle se fait sans la casse ; renvoi a la regle de recherche")
def cas_640():
    p = paragraphe()
    for attendu in ("sans la casse", "temoin", "searching-erp-sources",
                    "ce qu'une recherche dans les sources ne prouve pas", "#640"):
        assert attendu in p, "absent : %s" % attendu
    return "recherche sans la casse, temoin, renvoi"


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
