#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le catalogue de patterns dit-il la verite sur lui-meme ?

`reference/patterns-causes.md` est la matiere que Claude parcourt a l'etape 3 pour
proposer des causes probables. Il est tenu **a la main**, et trois facons de le laisser
mentir sont gardees ici :

- **Reprendre le numero demande par un RETEX sans verifier qu'il est libre.** Exemple :
  `P11` vaut deja « Filtre date dynamique d'un traitement (MPVAR) ». Le numero d'un
  RETEX est celui de son auteur, pas celui du catalogue.
- **Ajouter une section sans ajouter l'entree de sommaire**, ou l'inverse. Les deux sont
  arrives ; le second a produit un doublon.
- **Un compte ecrit en prose qui vieillit.** Le `SKILL.md` annoncait « 10 patterns » pour
  un catalogue qui en portait 11, puis 12.

Ces cas RECALCULENT tout sur le fichier. Aucun chiffre n'y est ecrit en dur : un compte
fige ici serait la quatrieme facon de mentir.

Lancer :
    py assisting-functional-question/tests/test_catalogue_patterns.py
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
CATALOGUE = os.path.join(SKILL_DIR, "reference", "patterns-causes.md")
SKILL_MD = os.path.join(SKILL_DIR, "SKILL.md")

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def texte():
    return io.open(CATALOGUE, encoding="utf-8").read()


def sections():
    """[(numero, libelle)] des sections `## Pn -- ...`, dans l'ordre du fichier."""
    return [(int(n), t.strip())
            for n, t in re.findall(r"^## P(\d+) -- (.+?)\s*$", texte(), re.M)]


def sommaire():
    """[(numero, libelle)] des entrees `- Pn -- ...` du sommaire."""
    return [(int(n), t.strip())
            for n, t in re.findall(r"^- P(\d+) -- (.+?)\s*$", texte(), re.M)]


@cas("1. La numerotation est continue depuis P1, sans trou ni doublon")
def cas1():
    nums = [n for n, _ in sections()]
    assert nums, "aucun pattern dans le catalogue"
    assert nums == sorted(nums), "les sections ne sont pas dans l'ordre : %s" % nums
    assert len(nums) == len(set(nums)), (
        "numero en double : %s" % [n for n in nums if nums.count(n) > 1])
    assert nums == list(range(1, len(nums) + 1)), (
        "numerotation a trous : %s -- un pattern neuf prend le SUIVANT, pas le numero "
        "demande par un RETEX" % nums)
    return "P1 a P%d" % len(nums)


@cas("2. Le sommaire et les sections disent exactement la meme chose")
def cas2():
    """Ajouter l'un sans l'autre est arrive deux fois de suite, dans les deux sens."""
    secs, som = sections(), sommaire()
    manque = [x for x in secs if x not in som]
    surplus = [x for x in som if x not in secs]
    assert not manque, "sections absentes du sommaire : %s" % manque
    assert not surplus, "entrees de sommaire sans section : %s" % surplus
    assert len(som) == len(secs), (
        "le sommaire porte %d entrees pour %d sections -- doublon ?" % (len(som), len(secs)))
    return "%d entrees, %d sections, identiques" % (len(som), len(secs))


@cas("3. Chaque pattern porte ce que le catalogue promet")
def cas3():
    """L'en-tete du fichier annonce une signature, des symboles et un diagnostic. Un
    pattern qui n'en porte pas est une ligne de sommaire deguisee."""
    brut = texte()
    blocs = re.split(r"^## P\d+ -- ", brut, flags=re.M)[1:]
    incomplets = []
    for (n, libelle), corps in zip(sections(), blocs):
        for attendu in ("**Signature**", "**Cause**", "**Diagnostic**"):
            if attendu not in corps:
                incomplets.append("P%d (%s) : pas de %s" % (n, libelle[:32], attendu))
    assert not incomplets, "pattern(s) incomplet(s) : %s" % incomplets
    return "%d patterns complets" % len(blocs)


@cas("4. Le compte annonce par le SKILL.md est celui du catalogue")
def cas4():
    """« catalogue des 10 patterns » pour 11 sur disque : un compte ecrit en prose
    vieillit des qu'on enrichit le catalogue, et personne ne le relit."""
    t = io.open(SKILL_MD, encoding="utf-8").read()
    annonces = [int(n) for n in re.findall(r"catalogue des (\d+) patterns", t)]
    assert annonces, "le SKILL.md n'annonce plus de compte -- l'ancre a bouge"
    reel = len(sections())
    faux = [n for n in annonces if n != reel]
    assert not faux, "le SKILL.md annonce %s patterns, le catalogue en porte %d" % (faux, reel)
    return "%d, conforme" % reel


@cas("5. La regle de classement (4c) place chaque pattern du catalogue")
def cas5():
    """P11 et P12 sont entres au catalogue sans entrer dans la regle de priorisation 4c :
    Claude ne savait pas ou classer une erreur de pool de connexions (#790). Un pattern que la
    regle ignore est classe au hasard."""
    t = io.open(SKILL_MD, encoding="utf-8").read()
    m = re.search(r"\*\*4c\.\*\*(.*?)\*\*4d\.\*\*", t, re.S)
    assert m, "la regle 4c est introuvable dans le SKILL.md -- l'ancre a bouge"
    places = {int(n) for n in re.findall(r"\bP(\d+)\b", m.group(1))}
    absents = [n for n, _ in sections() if n not in places]
    assert not absents, "patterns absents de la regle 4c : %s" % ["P%d" % n for n in absents]
    return "%d patterns places" % len(sections())


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = 0
    for titre, fn in CAS:
        try:
            note = fn()
            print("  OK    %-62s %s" % (titre[:62], note or ""))
        except AssertionError as e:
            echecs += 1
            print("  ECHEC %-62s %s" % (titre[:62], e))
        except Exception as e:  # noqa: BLE001
            echecs += 1
            print("  ERR   %-62s %s: %s" % (titre[:62], type(e).__name__, e))
    print("\n  BILAN : %d/%d cas OK" % (len(CAS) - echecs, len(CAS)))
    return 1 if echecs else 0


if __name__ == "__main__":
    raise SystemExit(main())
