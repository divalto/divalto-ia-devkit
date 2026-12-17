#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CP3 -- une piste ne s'ecarte jamais sur un sigle non resolu ; un ecran Telnet n'entre que sur demande.

#636 : un ecran a ete qualifie d'« ecran TNT, hors perimetre » sur la foi d'un sigle repris du code
sans etre resolu (`TNT` = Telnet, la saisie sur terminal radio). Regle : un sigle
se resout avant de conclure ; une fois resolu, un ecran Telnet n'entre dans l'analyse que si le
collaborateur le demande explicitement, et il ne se presente pas comme une piste a trancher.

La regle vit dans `searching-erp-sources` (« Ce qu'une recherche dans les sources ne prouve pas »).
Le CP3 de ce skill -- la ou se presentent les « Pistes ecartees » -- y renvoie par sa propre ligne,
modifiee sur place : le SKILL.md est a une ligne de son plafond de 500.

Lancer :
    py analyzing-diva-request/tests/test_pistes_ecartees.py
"""
import io
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_MD = os.path.join(os.path.dirname(HERE), "SKILL.md")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def plat(t):
    t = "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[*`\"]", "", t).lower().split())


def cp3():
    t = io.open(SKILL_MD, encoding="utf-8").read()
    m = re.search(r"> \*\*CHECKPOINT CP3\b.*?(?=\n\n|\n[^>])", t, re.S)
    assert m, "bloc CP3 introuvable"
    return m.group(0)


def puce_pistes():
    """La puce « Pistes ecartees » du CP3 ENTIERE -- ses lignes de suite recollees (une coupure de
    ligne est une forme juste) --, aplatie ; '' si absente."""
    out = []
    for l in cp3().splitlines():
        dedans = l.lstrip().lstrip(">").strip()
        if out:
            if not dedans or dedans.startswith("- ") or dedans.startswith("**"):
                break
            out.append(dedans)
        elif plat(dedans).startswith("- pistes ecartees"):
            out.append(dedans)
    return plat(" ".join(out))


@cas("#636 -- la puce « Pistes ecartees » du CP3 : jamais sur un sigle non resolu, renvoi a la regle")
def cas_636():
    t = puce_pistes()
    assert t, "puce « Pistes ecartees » absente du CP3"
    for attendu in ("jamais sur un sigle non resolu", "searching-erp-sources",
                    "ce qu'une recherche dans les sources ne prouve pas"):
        assert attendu in t, "absent : %s -- %s" % (attendu, t)
    return "CP3 renvoie a la regle"


@cas("Regle --un ecran Telnet n'entre que sur demande du collaborateur")
def cas_telnet():
    t = puce_pistes()
    assert "telnet" in t and "sur demande du collaborateur" in t, t
    return "Telnet sur demande"


@cas("Plafond -- le SKILL.md reste sous 500 lignes (ligne modifiee sur place)")
def cas_plafond():
    n = len(io.open(SKILL_MD, encoding="utf-8").read().splitlines())
    assert n < 500, "%d lignes" % n
    return "%d lignes" % n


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
