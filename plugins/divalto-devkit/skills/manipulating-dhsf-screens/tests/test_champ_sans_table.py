#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Un champ sans table naturelle (parametre de popup, critere de selection) : un enregistrement generique du
standard, sur une instance dediee ; a defaut, une structure de travail propre.

#603 : un partenaire a detourne un champ d'une table metier (`<entite>.OFNO`) pour porter le « nombre a generer »
d'une popup ; la page du composant `champ` ne disait pas comment lier une valeur qui n'appartient a aucune table.
Decision gardee (cas 2) : le record generique d'abord (instance dediee), puis une structure propre en repli.

Lancer :
    py manipulating-dhsf-screens/tests/test_champ_sans_table.py
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SKILLS = os.path.dirname(SKILL)
CHAMP = os.path.join(SKILL, "reference", "composant-champ.md")
ZONES = os.path.join(SKILLS, "managing-diva-dictionaries", "reference", "dhsd-5-zones.md")
TITRE = "### Un champ sans table naturelle (parametre de popup, critere de selection)"
CAS = []


class Saute(Exception):
    """Skill voisin absent : dit, pas compte comme un succes."""


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(chemin):
    return io.open(chemin, encoding="utf-8").read() if os.path.isfile(chemin) else ""


def plat(t):
    return " ".join(re.sub(r"[*`]", "", t).split())


def sous_section():
    t = lire(CHAMP)
    i = t.find(TITRE)
    if i < 0:
        return ""
    j = t.find("\n---", i)
    return t[i:j if j > 0 else len(t)]


@cas("1. #603 -- ne pas detourner un champ metier ; xq et xz de gtfdd.dhsd ; une instance dediee ; le renvoi au skill "
     "des dictionnaires nomme une section qui existe")
def cas1():
    s = plat(sous_section())
    assert s, "sous-section absente"
    for attendu in ("ne pas detourner un champ d'une table metier", "(issue #603)", "Le dictionnaire commun gtfdd.dhsd "
                    "porte deux enregistrements generiques", "| xq | Jobqueue", "| xz | Communication zoom - programme",
                    "17 928 liaisons, 999 masques sur 2 438", "28 liaisons, 16 masques",
                    "Prendre une instance dediee, pas l'instance partagee du programme",
                    "gteepce500.dhsf lie donnee=xz,datd,g3xz_sel", "Public Record \"gtfdd.dhsd\" xz <instance>",
                    "managing-diva-dictionaries, page reference/dhsd-5-zones.md, « Retrouver une structure dans un "
                    "dictionnaire »"):
        assert attendu in s, "absent : %s" % attendu
    assert lire(CHAMP).splitlines()[4] == "- Quand utiliser (dont : un champ sans table naturelle)", "sommaire"
    zones = lire(ZONES)
    if not zones:
        raise Saute("managing-diva-dictionaries absent : la section citee n'est pas verifiable")
    assert re.search(r"(?m)^### Retrouver une structure dans un dictionnaire\s*$", zones), "section citee absente"
    return "regle, generiques, renvoi resolu"


@cas("2. Decision -- le record generique (instance dediee) d'abord, une structure de travail propre "
     "en repli")
def cas2():
    s = plat(sous_section())
    i_gen = s.find("Le dictionnaire commun gtfdd.dhsd porte deux enregistrements generiques, a regarder en premier")
    i_repli = s.find("Si aucun champ generique n'a la nature voulue, declarer sa propre structure de travail")
    assert 0 <= i_gen < i_repli, (i_gen, i_repli)
    return "generique, puis repli"


# Le constat retire de coding-diva-advanced (« Module n'apporte aucun enregistrement », Erreur 99
# relevee par un partenaire, non reproduite), sous les formes qu'il a prises dans le plugin.
CONSTAT_RETIRE = re.compile(
    r"aucun enregistrement|apparaitre un enregistrement|sans effet sur les enregistrements"
    r"|n.apporte (?:pas|aucun|jamais)[^.]{0,40}enregistrement", re.I)


def sans_accents(t):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))


@cas("3. Rien de non reproduit : la declaration de l'instance renvoie a la convention mesuree, "
     "dans une section qui existe")
def cas3():
    page = sans_accents(plat(lire(CHAMP)))
    revenu = CONSTAT_RETIRE.search(page)
    assert not revenu, "constat non reproduit revenu dans la page : %r" % revenu.group(0)
    s = plat(sous_section())
    attendu = ("chaque programme declare lui-meme l'enregistrement qu'il utilise (skill coding-diva-advanced, "
               "reference/overwrite-pattern.md, « Un enregistrement se declare dans le programme qui l'utilise »)")
    assert attendu in s, "renvoi a la convention absent"
    sur = lire(os.path.join(SKILLS, "coding-diva-advanced", "reference", "overwrite-pattern.md"))
    if not sur:
        raise Saute("coding-diva-advanced absent : la section citee n'est pas verifiable")
    assert re.search(r"(?m)^### Un enregistrement se declare dans le programme qui l'utilise\s*$", sur), (
        "section citee absente")
    return "convention citee, section resolue"


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs, sautes = [], []
    for titre, fn in CAS:
        try:
            note = fn()
            print("  OK   %s" % titre)
            if note:
                print("         -> %s" % note)
        except Saute as e:
            sautes.append(titre)
            print("  SAUTE %s\n         %s" % (titre, e))
        except AssertionError as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s" % (titre, str(e)[:400]))
        except Exception as e:
            echecs.append(titre)
            print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:300]))
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        return 1
    print("BILAN : %d/%d cas OK%s" % (len(CAS) - len(sautes), len(CAS),
                                       " (%d saute(s), dit ci-dessus)" % len(sautes) if sautes else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
