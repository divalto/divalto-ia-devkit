#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Colorer une ligne de tableau : `XmeListSetAttribut`, le nom de ligne, et l'image en colonne.

Deux retours de partenaires :
- #776 : la couleur posee sur une ligne de tableau ne se voyait pas -- la page donnait les deux premiers
  arguments de `XmeListSetAttribut` a l'envers, sans le prerequis (nommer la ligne) ni la priorite de
  la couleur de selection sur la ligne courante ;
- #865 : un nom de ligne pose pour colorer a casse « Effacer le marquage » -- une ligne ne porte qu'un
  nom, et des tableaux du standard s'en servent deja ; une colonne image, que la documentation prevoit,
  marque sans toucher au nom.
Et une regle, tranchee par la documentation (page « Objet Image variable ») : la
donnee d'une image variable, en colonne de tableau comprise, contient un nom de fichier, un nom de
bitmap de la feuille de styles ou un nom interne `#` -- la page qui disait « un chemin » etait trop
stricte (defaut ancien).

Lancer :
    py manipulating-dhsf-screens/tests/run_all.py
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
REF = os.path.join(SKILL, "reference")
XMESET = os.path.join(REF, "xmesetattribut-dynamique.md")
BITMAP = os.path.join(REF, "composant-bitmap-variable.md")
SKILL_MD = os.path.join(SKILL, "SKILL.md")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(p):
    return io.open(p, encoding="utf-8").read() if os.path.isfile(p) else ""


def plat(t):
    return " ".join(re.sub(r"[*`]", "", t).split())


def variante():
    """La section « ## Variante tableau » de xmesetattribut-dynamique.md."""
    m = re.search(r"(?ms)^## Variante tableau\n(.*?)(?=^## |\Z)", lire(XMESET))
    return m.group(1) if m else ""


@cas("1. #776 -- XmeListSetAttribut(<nom_de_ligne>, <noms_objets>, ...) : le nom de ligne d'abord, le "
     "prerequis RowInfo / NomLigne / var_controle, la ligne courante garde la couleur de selection")
def cas1():
    v = variante()
    assert v, "section « Variante tableau » absente"
    sig = re.findall(r"XmeListSetAttribut\s*\(\s*(<[^>]*>)\s*,\s*(<[^>]*>)", lire(XMESET))
    assert sig and all("ligne" in a1 and "ligne" not in a2 for a1, a2 in sig), (
        "signature(s) ecrite(s) : %s -- le 1er argument est le nom de ligne" % sig)
    assert "<noms_logique>, <ligne>" not in lire(XMESET), "l'ancienne signature (arguments inverses) est retiree"
    p = plat(v)
    for attendu in ("1er argument : le NOM DE LA LIGNE", "2e argument : le ou les noms d'objets",
                    "var_controle=oui", "donnee=rowinfo,rowinfo,<instance>", ".NomLigne avant l'ajout",
                    "XmeListModifyRowName", "ligne courante -> couleur de la selection",
                    "Une ligne coloree n'apparait pas dans sa couleur tant que le curseur est dessus"):
        assert attendu in p, "absent : %s" % attendu
    return "%d signature(s), prerequis, priorite" % len(sig)


@cas("2. #865 -- une ligne ne porte qu'un seul nom, que des tableaux du standard emploient deja (pointage "
     "'MARQUE' / 'NONMARQUE') ; marquage sans toucher au nom : une colonne [bitmap_variable_tab]")
def cas2():
    v = variante()
    m = re.search(r"(?ms)^### Une ligne ne porte qu'un seul nom -- verifier qu'il est libre\n(.*?)(?=^### |\Z)", v)
    assert m, "sous-section « Une ligne ne porte qu'un seul nom » absente"
    p = plat(m.group(1))
    for attendu in ("une ligne ne porte qu'un seul nom", "'MARQUE' / 'NONMARQUE'", "gttq622_sql.dhsp",
                    "Effacer le marquage", "ne pas conclure sur une absence", "26 objets compiles",
                    "[bitmap_variable_tab]", "Objet Image variable", "(#865)", "RowInfo.Selection"):
        assert attendu in p, "absent : %s" % attendu
    # La colonne image tient par la documentation ; le contournement du partenaire ne s'ecrit pas.
    assert "contournement rapporte" not in p, "le contournement rapporte (#865) est encore ecrit"
    assert v.index("### Prerequis : nommer la ligne") < v.index("### Une ligne ne porte qu'un seul nom") < (
        v.index("### La ligne courante garde la couleur de selection")), "ordre des sous-sections"
    lien = re.search(r"\]\((composant-bitmap-variable\.md)\)", m.group(1))
    assert lien and os.path.isfile(os.path.join(REF, lien.group(1))), "renvoi a la page de l'image variable"
    return "un nom, deja pris, contournement"


@cas("3. decision -- la donnee d'une image variable contient un nom de fichier, un bitmap de la feuille de "
     "styles ou un nom interne #, en tableau compris (page « Objet Image variable ») ; « un chemin » n'est "
     "plus la regle")
def cas3():
    t = lire(BITMAP)
    p = plat(t)
    for attendu in ("Ce que contient la donnee -- un nom de fichier, un nom de bitmap de la feuille de styles, ou "
                    "un nom interne #", "page « Objet Image variable »", "soit le nom d'un fichier image",
                    "soit un nom de bitmap de la feuille de styles (AFF_COMPTA)",
                    "soit un nom de bitmap interne precede de # (#aff_compta)",
                    "Cela vaut aussi pour une image placee dans un tableau ([bitmap_variable_tab])"):
        assert attendu in p, "composant-bitmap-variable.md -- absent : %s" % attendu
    assert "CHEMIN D'ACCES" not in t and "Regle canonique -- le champ DIVA contient le chemin" not in t, (
        "« le champ contient le chemin d'acces » n'est plus la regle")
    ligne = next((l for l in lire(SKILL_MD).split("\n") if l.startswith("- **Image dynamique**")), "")
    assert "un nom de fichier, un bitmap de la feuille de styles ou un nom interne" in ligne, ligne
    assert "contient le chemin du fichier" not in ligne, ligne
    v = plat(variante())
    assert "alimentee par un champ de la ligne qui recoit un nom de bitmap de la feuille de styles" in v, (
        "la variante tableau dit avec quoi alimenter la colonne image")
    return "trois contenus, en tableau compris"


@cas("4. le sommaire de la page annonce ce que dit la variante tableau")
def cas4():
    t = lire(XMESET)
    assert ("- Variante tableau -- `XmeListSetAttribut` (nom de ligne d'abord), prerequis `RowInfo`, une ligne "
            "ne porte qu'un nom") in t
    return "sommaire a jour"


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            print("  OK   %s\n         -> %s" % (titre, fn()))
        except Exception as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s: %s" % (titre, type(e).__name__, str(e)[:400]))
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
