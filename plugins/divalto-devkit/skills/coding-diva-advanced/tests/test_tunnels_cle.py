#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""La cle d'un echange Ping / Pong composee d'un nom et d'un numero : la page reference/tunnels.md le dit.

#552 : une liste echangee par `Pong('NOM_' & ...)` d'un cote et relue par `PongReceiveAndDelete` de
l'autre perdait des lignes, sans erreur ni message : les deux cotes ne construisaient pas la meme cle.
La documentation Divalto fonde la regle : `&` concatene « sans tenir compte du contenu », `ToString`
cadre un numerique « au plus pres », `Str` n'effectue « aucun traitement » sur un numerique declare.
Le standard X.13 compose ses cles par une conversion (280 noms sur 352).

Aucune regle de linter -- 72 endroits du standard ecrivent la cle sans
conversion et fonctionnent (les paires lues declarent la meme largeur des deux cotes). La page le dit.

Lancer :
    py coding-diva-advanced/tests/test_tunnels_cle.py
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
from _communs import lire, section  # noqa: E402

PAGE = os.path.join(SKILL, "reference", "tunnels.md")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def sous_section():
    """La sous-section « Cle composee » de la section « Ping / Pong », aplatie, sans gras ni accents graves."""
    s = section(lire(PAGE), "## Ping / Pong")
    i = s.find("### Cle composee d'un nom et d'un numero")
    if i < 0:
        return ""
    fin = s.find("\n### ", i + 5)
    corps = s[i: fin if fin > 0 else len(s)]
    return re.sub(r"\*\*|`", "", " ".join(corps.split()))


@cas("#552 -- la cle composee se construit par ToString des deux cotes ; les quatre ecritures et leur "
     "consequence ; le piege silencieux")
def cas_552():
    s = sous_section()
    assert s, "sous-section « Cle composee d'un nom et d'un numero » absente de la section Ping / Pong"
    for attendu in ("Pong('LIGNE_' & ToString(i), wLigne)",
                    "PongReceiveAndDelete('LIGNE_' & ToString(j), wLigne)",
                    "| 'LIGNE_' & ToString(i) |", "la cle ne depend pas de la declaration de i",
                    "| 'LIGNE_' & i |", "la cle depend de la largeur declaree de i",
                    "| 'LIGNE_' & NoSpaces(i) |", "les decimales declarees restent",
                    "| 'LIGNE_' & Str(i) |", "Str n'effectue « aucun traitement »",
                    "Le piege ne fait aucun bruit", "(#552)", "[syntaxe-de-base.md](syntaxe-de-base.md)"):
        assert attendu in s, "absent : %s" % attendu
    table = lire(PAGE)
    assert "| `PongReceiveAndDelete('nom', &var)` |" in table, (
        "la table des fonctions doit citer PongReceiveAndDelete, que le standard emploie")
    return "ToString des deux cotes, quatre ecritures, piege silencieux, renvoi"


@cas("Pas de regle de linter : le standard ecrit 72 cles sans conversion, qui "
     "fonctionnent ; 280 sur 352 passent par une conversion")
def cas_decision_72():
    s = sous_section()
    for attendu in ("sur les 352 noms de Ping / Pong composes par &, 280 passent par une conversion",
                    "Les 72 autres l'ecrivent sans conversion (69 en brut, 3 par NoSpaces) et fonctionnent",
                    "dans les paires lues, l'emetteur et le recepteur declarent la meme largeur"):
        assert attendu in s, "absent : %s" % attendu
    return "mesure du standard et sa nuance"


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
