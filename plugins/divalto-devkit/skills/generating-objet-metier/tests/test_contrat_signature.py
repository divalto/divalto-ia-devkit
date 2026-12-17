#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ce que la signature d'une fonction de l'objet metier ne dit pas : la page reference/mchk-structure.md.

Lue section par section, chaque affirmation dans le bloc qui la porte (insensible au gras et aux accents
graves) :
- #575 : `Declaration_{NomVue}` est une macro `Define`, portee par `{domaine_2l}tcficsql.dhsp` ; hors de
  l'objet metier, la forme directe `RecordSql '<fichier>.dhoq' ...`.

Lancer :
    py generating-objet-metier/tests/test_contrat_signature.py
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.dont_write_bytecode = True
PAGE = os.path.join(SKILL, "reference", "mchk-structure.md")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def page():
    return open(PAGE, encoding="utf-8").read() if os.path.isfile(PAGE) else ""


def plat(t):
    return " ".join(re.sub(r"\*\*|`", "", t).split())


def section(titre):
    """La section dont la ligne de titre commence par `titre`, jusqu'au titre suivant de meme niveau ou de
    niveau superieur, aplatie ; '' si elle n'existe pas."""
    ls = page().splitlines()
    for i, l in enumerate(ls):
        if l.startswith(titre):
            n0 = len(l) - len(l.lstrip("#"))
            out = [l]
            for s in ls[i + 1:]:
                n = len(s) - len(s.lstrip("#"))
                if 0 < n <= n0 and s[n:n + 1] == " ":
                    break
                out.append(s)
            return plat("\n".join(out))
    return ""


@cas("#575 -- Declaration_{NomVue} est un Define porte par {domaine_2l}tcficsql.dhsp ; hors de l'objet metier, "
     "la forme directe")
def cas_575():
    s = section("### 5. Declarations")
    assert s, "section « 5. Declarations » absente"
    for attendu in ("Declaration_{NomVue} est une macro Define, portee par {domaine_2l}tcficsql.dhsp",
                    "elle n'existe que dans un source qui inclut ce fichier",
                    "ecrire la forme directe RecordSql '<fichier>.dhoq' {NomVue} <instance>",
                    "« Declarer une instance RecordSql »"):
        assert attendu in s, "absent : %s" % attendu
    return "origine de la macro, forme directe, renvoi"


@cas("#361 -- les fonctions generees qui affichent un message : Find_ (non trouve), Exists_ (trouve, 9500) ; "
     "Give_ est le test silencieux")
def cas_361():
    s = section("## Fonctions qui affichent un message")
    assert s, "section absente"
    for attendu in ("deux messages a l'ecran (#361)",
                    "| Find_{TABLE}_PK, Find_{TABLE}_Lib, Find_{TABLE} | oui | enregistrement non trouve",
                    "| Exists_{TABLE}, Exists_{TABLE}_Record | oui | enregistrement trouve (message 9500",
                    "Give_{TABLE}(&enreg, cle) = 0", "1 195 des 1 209 Exists_<X>", "aucun des 1 232 Give_<X>"):
        assert attendu in s, "absent : %s" % attendu
    return "table, test silencieux, mesure"


@cas("#643 -- les fonctions de reservation attendent par defaut (f = 0) ; les modes 0, NoStatus, NoWait")
def cas_643():
    s = section("## Fonctions de reservation")
    assert s, "section absente"
    for attendu in ("Sa valeur par defaut, 0, attend", "(#643)", "| 0 (defaut genere) | la fonction reessaie",
                    "| NoStatus | la fonction ne rend la main que si la reservation a reussi |",
                    "| NoWait | la fonction rend la main immediatement apres le premier essai",
                    "NoStatus = 1, NoWait = 2, NoWaitMsg = 3", "Le Zoom SQL genere n'est pas concerne"):
        assert attendu in s, "absent : %s" % attendu
    return "defaut, trois modes, zoom hors champ"


@cas("Regle -- NoWait pour la reservation exclusive d'une entite designee par l'utilisateur ; "
     "les autres gardent le defaut (partage du dossier : NoStatus)")
def cas_decision_nowait():
    s = section("## Fonctions de reservation")
    for attendu in ("La reservation exclusive d'une entite que l'utilisateur vient de designer",
                    "un Res_{table}_Lock ou un Reservation_{table}_Lock -- passe f = NoWait",
                    "If Res_{table}_Lock({ChampCle}, f = NoWait) <> 0", "Les autres reservations gardent le defaut genere",
                    "Res_Soc_Share(MZ.Dos, f=NoStatus)"):
        assert attendu in s, "absent : %s" % attendu
    return "regle bornee, contre-exemple"


@cas("Regle -- NoWaitMsg : boite reessayer / abandonner, en traitement interactif seulement")
def cas_decision_nowaitmsg():
    s = section("## Fonctions de reservation")
    for attendu in ("| NoWaitMsg | une boite de dialogue propose de reessayer ou d'abandonner : a n'employer que dans "
                    "un traitement interactif |", "Hors traitement interactif, NoWait et non NoWaitMsg"):
        assert attendu in s, "absent : %s" % attendu
    return "comportement et limite"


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
