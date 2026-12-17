#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le skill cherche dans le code du client -- son standard, sa version, son specifique.

Ce skill est pilote par Claude, sans script : ces cas verifient la CONSIGNE (le texte que
Claude suit), pas son comportement -- celui-ci est garde par les scenarios `case-6` a `case-8`
de `evals.json`.

Ce que la suite refuse de laisser revenir :
  * #1041, #756 -- le skill promettait des references « dans X.13 » sans condition et cherchait
    dans un `{CHEMIN_ERP_STANDARD}` sans dire d'ou il venait : un client en X.11, un site en
    X.3 etaient traites comme du X.13 ;
  * #790 -- le specifique n'etait jamais regarde, alors que la cause etait dans une surcharge ;
    le repli `[diva_base]` ne prevoyait pas une section vide ; les masques imprimante `.dhsi`
    n'etaient pas cibles ;
  * regle -- standard et specifique se lisent comme un tout, chaque cause
    dit d'ou elle vient ; jamais de racine ni de version par defaut ; dans la reponse, une
    ligne de version seulement quand le code lu n'est pas de la version du client.

Lancer :
    py assisting-functional-question/tests/test_racines_version.py
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
SKILL_MD = os.path.join(SKILL_DIR, "SKILL.md")
REF = os.path.join(SKILL_DIR, "reference")
CATALOG = os.path.join(SKILL_DIR, "..", "discovering-skills", "reference", "catalog.json")

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(chemin):
    return re.sub(r"\s+", " ", io.open(chemin, encoding="utf-8").read())


def etape3():
    t = io.open(SKILL_MD, encoding="utf-8").read()
    m = re.search(r"### Etape 3(.*?)### Etape 4", t, re.S)
    assert m, "etape 3 introuvable -- l'ancre a bouge"
    sans_citation = re.sub(r"(?m)^\s*>\s?", "", m.group(1))
    return re.sub(r"\s+", " ", sans_citation)


@cas("1. #1041/#756 : plus aucune promesse de references « X.13 » sans condition")
def cas1():
    t = lire(SKILL_MD)
    # « traites comme du X.13 » raconte le defaut : ce n'est pas une promesse.
    promesses = re.findall(r"[^.]{0,60}(?:dans X\.13|code X\.13)[^.]{0,40}", t)
    assert not promesses, "le SKILL.md promet encore du X.13 : %s" % promesses
    desc = json.load(io.open(CATALOG, encoding="utf-8"))["skills"]["assisting-functional-question"]["description"]
    assert "X.13" not in desc, "la description du catalogue promet encore du X.13"
    return "description, principes, etape 3"


@cas("2. Decision : racines et version viennent du contrat de session, jamais d'un defaut")
def cas2():
    e = etape3()
    assert "understanding-integrator-workspace" in e and "contrat" in e.lower(), \
        "l'etape 3 ne renvoie pas au contrat de session de la brique"
    assert re.search(r"[Jj]amais de racine ni de version par defaut", e), "le refus du defaut a disparu"
    assert re.search(r"[Aa]ucun workspace.{0,120}version du client.{0,60}chemin", e), \
        "sans workspace, le skill ne dit plus de demander la version et le chemin"
    assert "Fichiers" in e, "le standard ne couvre plus les fichiers (dictionnaire dans Fichiers)"
    return "contrat, refus du defaut, cas sans workspace"


@cas("3. #790 + decision : le specifique ET le standard, chaque cause dit d'ou elle vient")
def cas3():
    e = etape3()
    grep = re.search(r"\*\*Grep\*\*(.{0,200})", e)
    assert grep and "{CHEMIN_SPECIFIQUE}" in grep.group(1) and "{CHEMIN_ERP_STANDARD}" in grep.group(1), \
        "le Grep ne couvre pas les deux racines : %r" % (grep.group(1) if grep else None)
    assert "comme un tout" in e, "standard et specifique ne sont plus lus comme un tout"
    assert re.search(r"[Cc]haque cause dit d'ou elle vient", e), "l'origine de la cause n'est plus exigee"
    return "deux racines, origine"


@cas("4. #790 : repli [diva_base] seulement si la section n'est pas vide, masques seulement")
def cas4():
    e = etape3()
    assert re.search(r"\[diva_base\]`? du fichier de \*\*surcharge\*\* concerne -- \*\*si elle n'est pas vide", e), \
        "le repli [diva_base] ne prevoit plus une section vide"
    assert re.search(r"ne vaut que pour un masque", e), "le repli n'est plus limite aux masques"
    # Decision : standard introuvable -> le dire et demander le chemin ; [diva_base] n'est qu'un
    # indice en attendant, pas un repli qui dispense de demander.
    assert re.search(r"demander le chemin\*?\*? de son standard", e), \
        "standard absent : le skill ne demande pas le chemin"
    return "section vide, masques, chemin demande"


@cas("5. #790 : les masques imprimante .dhsi sont cibles")
def cas5():
    e = etape3()
    m = re.search(r"Cibler en priorite(.{0,300})", e)
    assert m and "*.dhsi" in m.group(1), "les .dhsi ne sont pas dans les types cibles"
    return ".dhsi"


@cas("6. Decision : une ligne de version, seulement quand le code lu n'est pas celui du client")
def cas6():
    t = lire(os.path.join(REF, "chat-ready-format.md"))
    assert "Disclaimers du graphe, statuts internes" in t, "l'interdit general des mentions de version a disparu"
    assert re.search(r"exception.{0,80}n'est pas de la version du client.{0,80}une ligne", t, re.I), \
        "l'exception (une ligne quand la version differe) est absente"
    return "interdit + exception"


@cas("7. Les pages de reference ne font plus grep « en X.13 »")
def cas7():
    for nom in ("patterns-causes.md", "lexique-metier-technique.md"):
        t = lire(os.path.join(REF, nom))
        consignes = re.findall(r"(?:grep[^.]{0,30}|usages[^.]{0,40})(?:en|dans) X\.13", t)
        assert not consignes, "%s : consigne de recherche en X.13 : %s" % (nom, consignes)
    return "patterns, lexique"


@cas("8. #753 : diva-mcp recoit la version du client, confirmee ; la doc du langage sans confirmation")
def cas8():
    """Le premier appel diva-mcp partait en X.13 pour un client en X.12 : le garde-fou l'a bloque,
    et l'aller-retour s'est fait au milieu de l'investigation."""
    e = etape3()
    assert re.search(r"Neo4j Cypher\*\* \(MCP `diva-mcp`\)[^-]*?avec `version=` : celle du client, "
                     r"\*\*confirmee\*\* une fois pour la session", e), \
        "l'etape 3 n'impose pas la version confirmee du client aux appels diva-mcp"
    assert re.search(r"`search_documentation`\) ne depend pas de la version : une version couverte "
                     r"suffit, sans confirmation", e), "la doc du langage exige encore une confirmation"
    n = len(re.findall(r"celle du client, \*\*confirmee\*\* une fois pour la session", e))
    assert n == 1, "la consigne de version figure %d fois (paragraphe duplique)" % n
    return "version confirmee, doc sans confirmation"


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = 0
    for titre, fn in CAS:
        try:
            note = fn()
            print("  OK    %-70s %s" % (titre[:70], note or ""))
        except AssertionError as e:
            echecs += 1
            print("  ECHEC %-70s %s" % (titre[:70], e))
        except Exception as e:  # noqa: BLE001
            echecs += 1
            print("  ERR   %-70s %s: %s" % (titre[:70], type(e).__name__, e))
    print("\n  BILAN : %d/%d cas OK" % (len(CAS) - echecs, len(CAS)))
    return 1 if echecs else 0


if __name__ == "__main__":
    raise SystemExit(main())
