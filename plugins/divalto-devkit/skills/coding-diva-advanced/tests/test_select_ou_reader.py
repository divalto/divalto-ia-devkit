#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Une ligne ou N lignes : `Select` ou `Reader` -- et ce que la page dit de la grammaire RecordSql.

#1028 : un partenaire parcourait un Reader pour tester l'existence d'une ligne, et filtrait en DIVA
dans la boucle ; aucune page ne disait quand prendre l'un ou l'autre, et la page affirmait deux
faits que la mesure des sources livrees contredit (« 7 usages dont 4 en commentaire », « if
<inst>.Select() ... utilise »). La decision : `Select_<Nom>(inst)` si la fonction existe pour le
RecordSql, sinon la methode generique `inst.Select()`. La page porte aussi l'appel d'un `Case` sans
parametre (#568), le record selecteur d'un lien aiguille (#812) et le renvoi aux dates vides (#590).

Lancer :
    py coding-diva-advanced/tests/test_select_ou_reader.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from _communs import nu, plat  # noqa: E402  (helpers partages, cf. _communs.py)

PAGE = os.path.join(HERE, "..", "reference", "recordsql-advanced.md")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def section(t, titre):
    assert titre in t, "section absente : " + titre
    return t.split(titre, 1)[1].split("## ", 1)[0]


@cas("#1028 -- le critere Select / Reader est ecrit, avec la regle « filtrer dans le WHERE »")
def cas_1028():
    t = nu(plat(PAGE))
    s = section(t, "## Une ligne ou N lignes -- Select ou Reader")
    for attendu in ("Le critere est le nombre de lignes a traiter",
                    "Traiter chaque ligne d'un resultat",
                    "Filtrer dans le WHERE, pas dans la boucle.",
                    "A EVITER : parcourir pour trouver une ligne"):
        assert attendu in s, "absent : " + attendu
    return "table besoin / API, filtre dans le WHERE, exemple a eviter"


@cas("Decision -- pour une ligne : Select_<Nom>(inst) si la fonction existe, sinon inst.Select()")
def cas_d4():
    s = section(nu(plat(PAGE)), "## Une ligne ou N lignes -- Select ou Reader")
    assert ("Select_<Nom>(inst) si cette fonction existe pour le RecordSql, sinon la methode generique "
            "inst.Select()") in s, "la preference n'est pas dans la table"
    assert "Pour une ligne, la fonction Select_<Nom>(inst) d'abord." in s
    assert "la fonction rend 0 quand la ligne est trouvee, la methode rend 1" in s
    return "fonction d'abord, methode sinon, avec ce que vaut « trouve »"


@cas("#1028 -- les formes de .Select() citees sont celles des sources livrees (8 dont 6 en commentaire)")
def cas_1028b():
    t = nu(plat(PAGE))
    assert "Les 8 usages de .Select() des sources livrees du standard X.13 ont ete lus un par un -- 6 sont en commentaire" in t
    assert "correct et utilise" not in t, "la page dit encore la forme nue utilisee"
    assert "declaree localement, dans un seul source livre du standard X.13 (a5tcetl000.dhsp" in t
    return "8 / 6, forme nue en commentaire seulement, SQL_RESULTOK dans un seul source"


@cas("#568 #812 #590 -- l'appel d'un Case sans parametre, le record selecteur d'un lien aiguille, le renvoi "
     "aux dates vides ; sans les messages de compilation rapportes, non reproduits")
def cas_grammaire():
    t = nu(plat(PAGE))
    assert "| .Where.<VotreCase>() | Case declare sans parametre : sans parentheses dans le .dhsq (Case Actif)" in t
    s = section(t, "## Un lien USING aiguille par SwitchSql -- le record selecteur")
    assert "Public Record 'GTFDD.dhsd' T000" in s and "regle RSQ09" in s and "(issue #812)" in s, s[:300]
    assert "| .Where.<Case>_OrNull(...) | Case qui garde les lignes sans date" in t
    # les messages obtenus par les partenaires (#568, #812) n'ont pas ete reproduits
    for retire in ("Erreur 28", "T000 non trouvee", "Erreur 30"):
        assert retire not in t, "message rapporte non reproduit revenu dans la page : %r" % retire
    return "les trois renvois sont dans la page, sans les messages rapportes"


@cas("A -- Update_<Entite> : les deux formes du standard, un argument ou deux")
def cas_update():
    t = nu(plat(PAGE))
    assert ("La fonction generee s'ecrit Update_<Entite>(inst) ou Update_<Entite>(inst, majce) : "
            "le standard X.13 emploie les deux formes, 128 appels chacune") in t
    assert "la valeur prise sans second argument n'est ni documentee ni mesuree" in t
    return "deux formes, 128 appels chacune, valeur par defaut non affirmee"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            print("  OK   %s\n         -> %s" % (titre, fn()))
        except Exception as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s: %s" % (titre, type(e).__name__, str(e)[:300]))
    print("\nBILAN : %d/%d cas OK" % (len(CAS) - len(echecs), len(CAS)) if not echecs
          else "\nBILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
