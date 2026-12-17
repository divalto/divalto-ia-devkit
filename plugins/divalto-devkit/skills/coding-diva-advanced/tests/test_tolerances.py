#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Les tolerances du langage : la page reference/tolerances-du-langage.md.

Sept retours de partenaires, une meme cause : une analyse faite hors du linter a signale comme une
anomalie une forme que le standard ecrit et que le compilateur accepte (#668 la virgule d'un
`<OrderBy>`, #670 l'indicateur d'arrondi, #677 la casse, #678 un `Record` nomme comme son mnemonique,
#681 la graphie de son dictionnaire, #683 une declaration repetee) -- ou une date d'en-tete lue comme un
age (#682). Un cas par retour : il lit la section qui porte la tolerance, et exige ce qui la prouve et ce
qui reste interdit. Regle : aucune forme recommandee -- « suivre la forme du fichier ».

Lancer :
    py coding-diva-advanced/tests/test_tolerances.py
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
from _communs import lire, lire_si  # noqa: E402

PAGE = os.path.join(SKILL, "reference", "tolerances-du-langage.md")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def sec(titre):
    """La section dont la ligne de titre commence par `titre` (jusqu'au titre suivant de meme niveau ou
    de niveau superieur), aplatie, sans gras ni accents graves ; '' si elle n'existe pas."""
    ls = lire_si(PAGE).splitlines()
    for i, l in enumerate(ls):
        if l.startswith(titre):
            n0 = len(l) - len(l.lstrip("#"))
            out = [l]
            for s in ls[i + 1:]:
                n = len(s) - len(s.lstrip("#"))
                if 0 < n <= n0 and s[n:n + 1] == " ":
                    break
                out.append(s)
            return re.sub(r"\*\*|`", "", " ".join("\n".join(out).split()))
    return ""


def exiger(texte, motifs, ou):
    assert texte, "%s : section absente" % ou
    manque = [m for m in motifs if m not in texte]
    assert not manque, "%s : absent(s) : %s" % (ou, manque)


@cas("Chapeau -- une forme que le standard ecrit et qui compile n'est pas une anomalie ; un constat sans regle "
     "est une analyse improvisee ; la page est citee par le SKILL.md")
def cas_chapeau():
    t = re.sub(r"\*\*|`", "", " ".join(lire_si(PAGE).split()))
    exiger(t, ["Une forme que le standard X.13 ecrit, et que le compilateur accepte, n'est pas une anomalie",
               "un constat qu'aucune regle ne porte est une analyse improvisee",
               "une tolerance ne veut pas dire « tout passe »"], "chapeau")
    assert "reference/tolerances-du-langage.md" in lire(os.path.join(SKILL, "SKILL.md")), "renvoi du SKILL.md"
    return "principe et renvoi"


@cas("#677 -- la casse des instructions et des noms est ignoree ; les valeurs restent sensibles a la casse")
def cas_677():
    exiger(sec("## La casse des instructions et des noms"),
           ["Le compilateur ignore la casse du texte source", "page « Alphabet »",
            "preturn s'ecrit 4 653 fois, Preturn 1 865, PReturn 1 481", "Ne pas signaler une difference de casse",
            "Ce qui reste sensible a la casse : les valeurs", "CH MATCH \"DUPONT\" est faux"], "section casse")
    return "regle, preuve, ce qui reste sensible"


@cas("#668 -- la virgule entre deux colonnes de <Select> / <OrderBy> est facultative ; <GroupBy> la garde")
def cas_668():
    exiger(sec("## RecordSql : la virgule"),
           ["la virgule de fin de ligne est facultative", "7 240 fois une virgule et 5 175 fois aucune",
            "6 362 et 4 213", "Ne pas signaler l'absence de virgule",
            "deux colonnes sur une meme ligne sans virgule (non mesure", "759 paires"], "section virgule")
    return "regle, mesure, limites"


@cas("Regle -- aucune forme recommandee : suivre la forme du fichier (virgule, graphie du "
     "dictionnaire)")
def cas_decision_forme():
    for titre in ("## RecordSql : la virgule", "### Le dictionnaire entre apostrophes"):
        exiger(sec(titre), ["Pas de forme recommandee", "dans un fichier existant, suivre sa forme"], titre)
    return "deux sections"


@cas("#670 -- l'indicateur d'arrondi apres l'expression est valide ; renvoi a la page de syntaxe")
def cas_670():
    exiger(sec("## Affectation : l'indicateur d'arrondi"),
           ["x = expression T", "A arrondi, defaut ; T tronque ; S arrondi superieur",
            "le linter ne le signale pas", "[syntaxe-de-base.md](syntaxe-de-base.md)"], "section indicateur")
    return "renvoi sans recopie"


@cas("#678 -- un Record nomme comme son mnemonique est valide ; sous Extern, le nom relie les donnees")
def cas_678():
    exiger(sec("### Un nom de donnee identique au mnemonique"),
           ["Extern Record ZZDD.dhsd zztab zztab", "54 659 nomment leur donnee comme le mnemonique",
            "Ne pas signaler ce nom, ni le retirer, ni le renommer", "le renommer change la donnee qu'on lit",
            "Ce qui reste une erreur"], "section nom de donnee")
    return "regle, mesure, ce qui reste une erreur"


@cas("#681 -- le dictionnaire d'un Record entre apostrophes, entre guillemets ou nu : trois graphies equivalentes")
def cas_681():
    exiger(sec("### Le dictionnaire entre apostrophes"),
           ["Public Record 'ZZDD.dhsd'", "Public Record \"ZZDD.dhsd\"", "Public Record ZZDD.dhsd",
            "71,7 % nues, 16,5 % entre guillemets, 11,8 % entre apostrophes",
            "le linter (linting-diva-code) lit les trois de la meme facon", "la quote inverse"], "section graphie")
    return "trois graphies, mesure, limite"


@cas("#683 -- une declaration Record repetee a l'identique est acceptee ; deux Record differents pour un nom, jamais")
def cas_683():
    exiger(sec("### La meme declaration repetee"),
           ["deux fois a l'identique", "109 declarations Record sont repetees a l'identique",
            "deux Record differents", "0 sur 4 541", "ne pas l'ecrire", "Double definition"], "section repetition")
    return "tolerance bornee"


@cas("#682 -- la date de la balise $Id: est celle de la derniere modification du fichier, pas un age")
def cas_682():
    exiger(sec("## En-tete : la date de la balise"),
           ["$Id$", "Subversion", "la revision et la date sont celles de sa derniere modification",
            "793 (9,9 %) datent d'avant 2020", "ne signale donc aucune obsolescence",
            "Aucune regle de linting-diva-code ne lit cette date"], "section $Id:")
    return "sens de la date, mesure, consigne"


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
