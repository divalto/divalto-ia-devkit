#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E19 ne juge pas un ecran Telnet, reconnu a ses styles `TNT_` ou a un enregistrement `a5tnt*`.

Releve en traitant #636 (un sigle `TNT` non resolu) : E19 signalait comme « hors normes » les 59
ecrans Telnet du standard X.13 (terminaux radio, douchettes, en 17x40 ou 22x40) et invitait a les
ramener a une taille d'ecran PC (25x60, 33x120...). Regle : E19 ne s'applique pas
aux ecrans Telnet -- le format Telnet est hors perimetre par defaut. Critere mesure : les 58 masques a
style `TNT_` sont tous des ecrans Telnet (56 livres par un sous-projet `*_rf`, 2 nommes `a5em_tnt_*`) ;
le menu general des douchettes (`gteerf001.dhsf`) n'a que des styles ordinaires, mais declare des
enregistrements `a5tnt*`, comme 5 autres masques, tous Telnet.

Ce que la suite garde :
  1. un ecran Telnet fabrique, 17x40 avec un style `TNT_` : pas d'E19 ;
  2. un ecran Telnet sans style `TNT_` mais avec un enregistrement `a5tnt*` : pas d'E19 ;
  3. un ecran ordinaire hors normes : E19 toujours leve ;
  4. le critere n'est pas la taille : un 17x40 sans style `TNT_` ni enregistrement `a5tnt*` reste signale ;
  5. la page de la regle (et celle des normes graphiques) dit le critere complet, avec la raison.

Fichiers DIVA fabriques en ISO-8859-1 + CRLF, noms neutres, dans un repertoire temporaire supprime.

Lancer :
    py linting-diva-code/tests/test_e19_telnet.py
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
LINT = os.path.join(SKILL, "scripts", "lint_diva.py")
PAGE = os.path.join(SKILL, "reference", "rules-dhsf-normes.md")
NORMES = os.path.join(os.path.dirname(SKILL), "manipulating-dhsf-screens", "reference", "normes-graphiques.md")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def masque(lig, col, style, enregistrement=None):
    enreg = ["[enregistrements]", ' "ddsys.dhsd",,rowinfo,rowinfo,120,0']
    if enregistrement:
        enreg.append(' "a5dd.dhsd",,%s,zztntmenutitre,1000,0' % enregistrement)
    return (["[masque]", " feuille_style=\"fstylewpf.dhfi\"", " nb_lig=%d" % lig, " nb_col=%d" % col] + enreg
            + [" [page]", "  numero=1", "  [obj_texte]", "   [presentation]", "    position=5,5",
               "    id=10", "    wstyle=\"%s\"" % style, "   [param_texte]", "    texte=\"Zz\""])


def e19(lignes):
    """Les constats E19 du vrai linter sur un masque fabrique."""
    tmp = tempfile.mkdtemp(prefix="zz_e19_")
    try:
        p = os.path.join(tmp, "zzeerf001.dhsf")
        with open(p, "wb") as f:
            f.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
        r = subprocess.run([sys.executable, "-B", LINT, "--path", p, "--rules", "E19", "--format", "json"],
                           capture_output=True, env=env, timeout=120)
        js = json.loads(r.stdout.decode("utf-8", "replace"))
        return [c for k in ("errors", "warnings", "infos") for c in js[k] if c.get("rule") == "E19"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def plat(t):
    t = "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[*`]", "", t).lower().split())


@cas("1. regle -- un ecran Telnet 17x40 a style TNT_ : pas d'E19")
def cas1():
    c = e19(masque(17, 40, "TNT_STD"))
    assert not c, "E19 leve sur un ecran Telnet : %s" % c
    return "aucun constat"


@cas("2. un ecran Telnet sans style TNT_, avec un enregistrement a5tnt* (le menu des douchettes) : pas d'E19")
def cas2():
    c = e19(masque(22, 40, "STD_T", enregistrement="a5tnttitre"))
    assert not c, "E19 leve sur un ecran Telnet sans style TNT_ : %s" % c
    return "aucun constat"


@cas("3. un ecran ordinaire hors normes : E19 toujours leve")
def cas3():
    c = e19(masque(30, 100, "STD"))
    assert len(c) == 1 and "30x100" in c[0]["message"], c
    return c[0]["message"][:40]


@cas("4. le critere n'est pas la taille : un 17x40 sans style TNT_ ni enregistrement a5tnt* reste signale")
def cas4():
    c = e19(masque(17, 40, "STD", enregistrement="a5ttitre"))
    assert len(c) == 1 and "17x40" in c[0]["message"], c
    return "E19 leve"


@cas("5. la page de la regle et celle des normes disent le critere complet, avec la raison")
def cas5():
    t = io.open(PAGE, encoding="utf-8").read()
    m = re.search(r"## E19.*?(?=\n## )", t, re.S)
    assert m, "section E19 introuvable"
    s = plat(m.group(0))
    # plat() retire l'emphase : `a5tnt*` s'y lit « a5tnt »
    # un seul critere, ecrit pareil dans les deux pages et dans celle de searching-erp-sources
    for attendu in ("hors perimetre : l'ecran telnet", "n'est pas juge par e19",
                    "un style tnt_ ou un enregistrement a5tnt", "declare dans [enregistrements]", "gteerf001.dhsf",
                    "celles d'un ecran pc", "hors perimetre par defaut", "demande explicite"):
        assert attendu in s, "page de la regle -- absent : %s" % attendu
    n = plat(io.open(NORMES, encoding="utf-8").read())
    for attendu in ("l'ecran telnet (un style tnt_ ou un enregistrement a5tnt ;", "n'est pas couvert",
                    "e19) ne le juge pas"):
        assert attendu in n, "normes graphiques -- absent : %s" % attendu
    return "les deux pages"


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
