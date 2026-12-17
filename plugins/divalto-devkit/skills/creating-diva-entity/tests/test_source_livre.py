#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Etape 9 : `gtpmficsql.dhsp` n'est pas livre -- l'etape le dit avant de le faire copier.

Defaut ancien, releve en traitant #830 (des symboles portes par un module livre compile seul) :
l'etape 9 faisait « Copier `gtpmficsql.dhsp` dans {REPERTOIRE_TRAVAIL} » comme si le source etait
la. Mesure sur les packs du poste (sources X.13, X.12, X.12 hf1, X.10, X.7, X.5, 7.5e) : aucun ne
livre `gtpmficsql.dhsp` ; le pack X.13 livre l'objet `gtpmficsql.dhop` (et sa page de navigation
`browse/gtpmficsql_dhop.dhbr`) ; aucun `.dhpt` ni `.dhps` du standard X.13 ne nomme le source. Les
mesures sont citees, pas recalculees : le pack n'est pas livre avec le skill.

Et la ligne 15 de `reference/alias-block.md` (`UpdateWhere_{NomVue}`) : la fonction generee exige
`InitForUpdateWhere` avant l'assignation des champs, regle de la documentation (#579). Le message
d'execution rapporte par l'issue, non reproduit, ne s'ecrit pas : le cas tombe s'il revient.

Lancer :
    py creating-diva-entity/tests/test_source_livre.py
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
    return " ".join(re.sub(r"[*`]", "", t).lower().split())


def etape9():
    t = io.open(SKILL_MD, encoding="utf-8").read()
    m = re.search(r"### Etape 9 :.*?(?=\n### )", t, re.S)
    assert m, "etape 9 introuvable"
    return plat(m.group(0))


@cas("Defaut ancien -- l'etape 9 dit que le pack X.13 ne livre que l'objet, et de le dire au collaborateur")
def cas_livre():
    e = etape9()
    for attendu in ("le pack x.13 ne livre pas ce source", "seulement l'objet gtpmficsql.dhop",
                    "le collaborateur doit l'avoir", "le lui dire avant de copier"):
        assert attendu in e, "etape 9 -- absent : %s" % attendu
    # la phrase vient AVANT la consigne de copie
    assert e.index("ne livre pas ce source") < e.index("copier gtpmficsql.dhsp"), "dit apres la copie"
    return "objet seul, dit avant la copie"


@cas("Etape 16 -- la copie specifique de a5tczoom.dhsp n'est creee que si elle n'existe pas encore")
def cas_copie_a5tczoom():
    """La recopier depuis le standard au deuxieme zoom effacerait les constantes deja ajoutees :
    le controle de doublons d'add_zoom_constant.py ne voit que le fichier qu'il modifie (mesure
    dans writing-diva-files, tests/test_add_zoom_constant.py, cas 7)."""
    t = io.open(SKILL_MD, encoding="utf-8").read()
    m = re.search(r"### Etape 16 :.*?(?=\n### )", t, re.S)
    assert m, "etape 16 introuvable"
    e = plat(m.group(0))
    for attendu in ("si cette copie existe deja", "y ajouter la constante, sans la recopier",
                    "effacerait les constantes deja ajoutees",
                    "seulement si elle n'existe pas encore, copier a5tczoom.dhsp du standard"):
        assert attendu in e, "etape 16 -- absent : %s" % attendu
    assert e.index("si cette copie existe deja") < e.index("copier a5tczoom.dhsp du standard"), (
        "la copie est donnee avant la condition")
    return "copie existante d'abord, copie neuve seulement en son absence"


@cas("Plafond -- le SKILL.md reste sous 500 lignes (lignes modifiees sur place)")
def cas_plafond():
    n = len(io.open(SKILL_MD, encoding="utf-8").read().splitlines())
    assert n < 500, "%d lignes" % n
    return "%d lignes" % n


@cas("#579 -- la ligne 15 du bloc d'alias (UpdateWhere_{NomVue}) dit qu'il exige InitForUpdateWhere")
def cas_alias_579():
    t = io.open(os.path.join(os.path.dirname(HERE), "reference", "alias-block.md"), encoding="utf-8").read()
    ligne = [l for l in t.splitlines() if l.startswith("| 15 |")]
    assert ligne, "ligne 15 absente"
    p = plat(ligne[0])
    for attendu in ("updatewhere_{nomvue}", "exige <inst>.initforupdatewhere() avant d'assigner les champs",
                    "page « initforupdatewhere »"):
        assert attendu in p, "absent : %s" % attendu
    assert "0x3049" not in plat(t), "le message rapporte par l'issue (non reproduit) est revenu"
    return "contrat de la fonction generee, cite depuis la documentation"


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
