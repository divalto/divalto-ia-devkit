#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Quel traitement surcharger : celui que nomme le choix de menu lance ; et l'appelant protege d'un point
d'accroche (reference/overwrite-pattern.md, reference/keywords-verifies.json).

Un partenaire avait pose, pour « Impression des pieces », un hook dans la surcharge de `gttt420`. Le
menu livre lance `GTPP420_SQL.dhop`, dont la zone `Echange` nomme `GTTT420_SQL.dhop` ; le choix
`GTPP420.dhop` (qui nomme `GTTT420.dhop`) est inactif. La page disait « le TT de meme numero », sans parler du choix de
menu ni de la variante `_sql`. Mesure sur les menus livres du standard X.13 (lecture par la DLL ISAM de
copies des fichiers menu, et des sources du pack) : 9 des 16 programmes doubles cites par un menu
gardent un choix historique actif ; 37 des 135 hooks `_Av` / `_Ap` des 12 traitements historiques
doubles n'existent pas dans leur variante `_sql`. Regle : la page le signale --
le menu du client peut differer du menu livre.

Defaut ancien de la meme famille : la recette « recouper par un appelant livre » rend 0 ligne quand
seul un module protege appelle le point d'accroche d'une ouverture (verifie au graphe sur
`Bb_chargement_ap`, six appelants dans `ggpp003` et `ggpp004`) ; la page et le releve le disent.

Les mesures sont gardees telles qu'ecrites, pas recalculees : ni menu ni pack ne sont livres avec le
skill.

Lancer :
    py coding-diva-advanced/tests/test_surcharge_menu.py
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
from _communs import lire, section  # noqa: E402

SURCHARGE = os.path.join(SKILL, "reference", "overwrite-pattern.md")
RELEVE = os.path.join(SKILL, "reference", "keywords-verifies.json")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def plat(t):
    return " ".join(re.sub(r"[*`]", "", re.sub(r"\n[ \t]*>", "\n", t)).split())


def ou_aller():
    t = lire(SURCHARGE)
    s = section(t, "## `PP` / `TT`")
    return s.split("### Ou aller quand la cible est un `PP`", 1)[1] if "### Ou aller" in s else ""


@cas("1. Le traitement a surcharger est celui que nomme le choix de menu lance -- lu dans le menu du client")
def cas_choix_lance():
    s = plat(ou_aller())
    for attendu in ("Quel TT ? Celui que nomme le choix de menu lance, pas celui qu'on deduit du nom",
                    "dans le menu du client", "ChoixActif et ChoixVisible (1 = non, 2 = oui",
                    "zone Echange", "Module de traitement", "Puis surcharger ce traitement-la"):
        assert attendu in s, "absent : %s" % attendu
    return "choix lance, zone Echange, menu du client"


@cas("2. La mesure du standard : 9 des 16, le cas 420, et le contre-exemple « toujours _sql »")
def cas_mesure():
    s = plat(ou_aller())
    for attendu in ("sur 16 programmes doubles cites par un menu, 9 gardent un choix historique actif",
                    "gtppres700", "le seul choix actif lance GTPP420_SQL.dhop, dont la zone Echange nomme GTTT420_SQL.dhop",
                    "le choix GTPP420.dhop, qui nomme GTTT420.dhop, est inactif",
                    "Une surcharge de gttt420 ne porte que sur le traitement que nomment les choix inactifs",
                    "celui que nomme le choix actif est gttt420_sql",
                    "ne pas en tirer « toujours _sql »", "GTPP043_SQL.dhop", "GTPP470_SQL.dhop"):
        assert attendu in s, "absent : %s" % attendu
    return "9 / 16, 420, 043 et 470"


@cas("3. L'avertissement : le menu du client n'est pas celui du standard, le signaler")
def cas_avertissement():
    s = plat(ou_aller())
    assert "Le menu du client n'est pas celui du standard" in s and "le signaler dans l'analyse" in s, s[:300]
    return "signale"


@cas("4. Deux variantes, deux jeux de hooks : 37 des 135, l'exemple 420 ; et le renvoi aux deux cartes")
def cas_variantes():
    brut = ou_aller()
    s = plat(brut)
    for attendu in ("Deux variantes, deux jeux de hooks", "37 des 135 hooks _Av / _Ap",
                    "ENT_AJOUT_TABLEAU_AV est dans gttt420, pas dans gttt420_sql",
                    "Reporter une surcharge d'une variante a l'autre n'est pas un renommage",
                    "ENT_Write_Av ne part pas en modification"):
        assert attendu in s, "absent : %s" % attendu
    for lien in re.findall(r"\]\(([^)#]+\.md)\)", brut):
        assert os.path.isfile(os.path.normpath(os.path.join(os.path.dirname(SURCHARGE), lien))), "lien mort : %s" % lien
    assert "points-accroche-piece.md" in brut and "points-accroche-impression-piece.md" in brut
    return "37 / 135, liens resolus"


@cas("5. Defaut ancien : « recouper par un appelant livre » rend 0 ligne dans l'autre sens -- la page et le "
     "releve le disent, avec la meme mesure")
def cas_sens_inverse():
    s = plat(section(lire(SURCHARGE), "## Retrouver la signature d'une fonction protegee"))
    for attendu in ("Dans l'autre sens, cette recette rend 0 ligne", "Bb_chargement_ap", "six appelants",
                    "ggpp003", "ggpp004", "Le sens inverse", "searching-erp-sources"):
        assert attendu in s, "page -- absent : %s" % attendu
    with open(RELEVE, encoding="utf-8") as f:
        sp = json.load(f)["mesures_graphe"]["signature_protegee"]
    r = sp["releve_2026_11_03"]
    assert r["lignes_recette_appelant_livre"] == 0 and r["appelants_proteges"] == 6, r
    assert sorted(r["fichiers_appelants"]) == ["ggpp003.dhsp", "ggpp004.dhsp"], r
    assert "cette recette rend 0 ligne" in sp["contournement"], sp["contournement"]
    return "page et releve concordent (0 ; 6)"


@cas("6. La regle de la liste « Regles » nomme aussi le choix de menu lance")
def cas_regle():
    r = plat(section(lire(SURCHARGE), "## Regles"))
    assert "traitement que nomme le choix de menu lance chez le client" in r, r[-300:]
    return "regle completee"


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
