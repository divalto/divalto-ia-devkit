#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Un champ a domaine de valeurs (case a cocher, liste) : les quatre maillons, pas le seul dictionnaire.

#1036 : un champ oui/non ajoute au dictionnaire compilait, mais l'objet metier ne lui connaissait aucune liste
de valeurs et la fiche ne le montrait pas : `add-field` n'ecrit qu'un `[champ]` saisi, et rien ne disait les
trois autres maillons. Decisions gardees : une checklist, pas de generateur (cas 2) ; « case a cocher » dans les
consignes (cas 3). Les pages voisines qui y renvoient : l'etape 5 et le CP3 du SKILL.md (cas 4) ; la definition
des champs metier de `creating-diva-entity` (cas 5).

Ce skill est pilote par Claude : ces cas verifient la CONSIGNE ecrite.

Lancer :
    py modifying-diva-entity/tests/test_maillons_domaine_valeurs.py
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SKILLS = os.path.dirname(SKILL)
SKILL_MD = os.path.join(SKILL, "SKILL.md")
CHECKLIST = os.path.join(SKILL, "reference", "modification-checklist.md")
CHAMPS_METIER = os.path.join(SKILLS, "creating-diva-entity", "reference", "champs-metier.md")
TITRE = "### Les quatre maillons d'un champ a domaine de valeurs (case a cocher, liste) (#1036)"
CAS = []


class Saute(Exception):
    """Skill voisin absent : le cas est dit, pas compte comme un succes."""


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(chemin):
    return io.open(chemin, encoding="utf-8").read() if os.path.isfile(chemin) else ""


def plat(t):
    return " ".join(re.sub(r"[*`]", "", t).split())


def maillons():
    t = lire(CHECKLIST)
    i = t.find(TITRE)
    if i < 0:
        return ""
    j = t.find("\n## ", i)
    return t[i:j if j > 0 else len(t)]


@cas("1. #1036 -- les quatre maillons : dictionnaire, proprietes, domaine de valeurs (GetValues_), case a cocher du masque")
def cas1():
    s = maillons()
    assert s, "section des quatre maillons absente"
    etapes = re.findall(r"(?m)^(\d)\. \[ \] \*\*(\w[^*]*)\*\*", s)
    assert [e[0] for e in etapes] == ["1", "2", "3", "4"], etapes
    p = plat(s)
    for attendu in ("case \"<CHAMP>\" dans Get_<TABLE>_FieldProperties", "une fonction GetValues_<TABLE>_Field_<Champ>",
                    "GetOMName_Function_GetValuesField dans a5tcchk000.dhsp",
                    "GetValues_OuiNon() (a5tmchk000.dhsp) declare 1 = Non, 2 = Oui",
                    "un widget [case_a_cocher] (pas un [champ], qui affiche la valeur numerique brute)",
                    "valeur=\"2\",\"1\" (valeur cochee, puis non cochee)",
                    "dhsf_modify.py --action add-field n'ecrit qu'un [champ]"):
        assert attendu in p, "absent : %s" % attendu
    return "quatre maillons"


@cas("2. Regle -- une checklist, pas un generateur : les maillons se cochent, la case se pose a la main")
def cas2():
    s = maillons()
    assert len(re.findall(r"(?m)^\d\. \[ \] ", s)) == 4, "les quatre maillons ne sont pas des cases a cocher de checklist"
    assert "la case se pose a la main, via writing-diva-files" in plat(s), plat(s)[-300:]
    return "checklist"


@cas("3. Regle -- les consignes parlent de « case a cocher » (titre de la checklist, etape 5)")
def cas3():
    assert TITRE in lire(CHECKLIST), "titre"
    assert "Un champ oui/non (case a cocher) ne passe pas par `add-field`" in lire(SKILL_MD), "etape 5"
    return "case a cocher"


@cas("4. L'etape 5 renvoie a la checklist (le lien se resout) ; le CP3 cite les maillons 3 et 4")
def cas4():
    t = lire(SKILL_MD)
    i = t.find("**Ajout de champ :**")
    bloc = t[i:i + 400]
    m = re.search(r"\[reference/modification-checklist\.md\]\((reference/modification-checklist\.md)\), « Les quatre "
                  r"maillons d'un champ a domaine de valeurs »", bloc)
    assert m and os.path.isfile(os.path.join(SKILL, m.group(1))), bloc
    cp3 = next((l for l in t.splitlines() if l.startswith("> Presenter : champ(s) ajoute(s)/supprime(s)")), "")
    assert "pour un champ case a cocher ou a liste de valeurs, les maillons 3 et 4 de la checklist, faits ou listes" \
        in cp3, cp3
    n = len(t.splitlines())
    assert n < 500, "SKILL.md : %d lignes" % n
    return "%d lignes" % n


@cas("5. creating-diva-entity : la definition des champs metier renvoie aux quatre maillons (la section citee existe)")
def cas5():
    t = lire(CHAMPS_METIER)
    if not t:
        raise Saute("creating-diva-entity absent : renvoi non verifiable")
    ligne = next((l for l in t.splitlines() if l.startswith("- Pour un champ case a cocher ou a liste de valeurs")), "")
    assert "skill `modifying-diva-entity`, `reference/modification-checklist.md`, « Les quatre maillons d'un champ a " \
           "domaine de valeurs »" in ligne, ligne
    assert TITRE in lire(CHECKLIST), "section citee absente"
    return "renvoi resolu"


@cas("6. Retrait -- une case a cocher d'ecran ne renvoie pas au contournement d'un partenaire (champ generique "
     "`1,0` d'une table de criteres, #322), que rien n'a verifie au standard")
def cas6():
    textes = {"SKILL.md": lire(SKILL_MD), "evals.json": lire(os.path.join(SKILL, "evals.json")),
              "modification-checklist.md": lire(CHECKLIST)}
    trouves = ["%s : %s" % (f, m.group(0)) for f, t in textes.items()
               for m in [re.search(r"G3XQ|champ generique `?1,0|#322", t)] if m]
    assert not trouves, "contournement non verifie revenu : %s" % trouves
    return "aucune prescription du champ generique"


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
