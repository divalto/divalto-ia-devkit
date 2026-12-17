#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le CP1 etablit le perimetre et la version du projet ; les commandes les transmettent.

Cet orchestrateur est pilote par Claude : ces cas verifient la CONSIGNE ecrite et les
commandes documentees, pas le comportement -- celui-ci est garde par les scenarios
`version-cible-avant-hook`, `perimetre-surcharge-homonyme` et `demande-sur-le-specifique` de
`evals.json`.

Ce que la suite refuse de laisser revenir :
  * #961 -- le CP1 faisait lire `versioncible` comme version de l'ERP. C'est la version du
    runtime : `"X.48"` sur un projet X.13 (mesure) ;
  * #732 -- une seule racine : le specifique n'etait pas dans le perimetre, et une recherche
    improvisee a lu l'homonyme d'un autre projet ;
  * #899 -- la phase 4a etait documentee sans `--erp-root`, obligatoire (code 2) ; le
    vocabulaire « [NOUVEAU X.13] » decrivait un statut que le script n'emet plus.

Lancer :
    py analyzing-diva-request/tests/test_perimetre_version.py
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
SKILL_MD = os.path.join(SKILL_DIR, "SKILL.md")
WORKFLOW = os.path.join(SKILL_DIR, "reference", "workflow.md")
EVALS = os.path.join(SKILL_DIR, "evals.json")

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(chemin):
    return io.open(chemin, encoding="utf-8").read()


def plat(texte):
    return re.sub(r"\s+", " ", re.sub(r"(?m)^\s*>\s?", "", texte))


def commandes(texte, script):
    """Les blocs de commande qui lancent `script` (lignes continuees par `\\` reunies)."""
    blocs = re.findall(r"```[a-z]*\n(.*?)```", texte, re.S)
    return [re.sub(r"\\\s*\n\s*", " ", b) for b in blocs if script in b]


@cas("1. #961 : versioncible n'est jamais la source de la version ERP")
def cas1():
    for nom, texte in (("SKILL.md", lire(SKILL_MD)), ("workflow.md", lire(WORKFLOW)), ("evals.json", lire(EVALS))):
        t = plat(texte)
        assert not re.search(r"lire le `\.dhpt` \(profil `versioncible`|\(`\.dhpt` : `versioncible`|\(versioncible / segment", t), \
            "%s fait encore lire versioncible comme version ERP" % nom
    cp1 = plat(lire(SKILL_MD))
    assert re.search(r"\*\*jamais\*\* `versioncible`", cp1), "le CP1 ne dit plus de ne jamais prendre versioncible"
    return "SKILL.md, workflow.md, evals.json"


@cas("2. #732 : le CP1 lit le perimetre dans le contrat et borne toute recherche")
def cas2():
    t = plat(lire(SKILL_MD))
    m = re.search(r"\*\*Perimetre et version du projet\*\*(.{0,900})", t)
    assert m, "la puce du CP1 sur le perimetre a disparu"
    p = m.group(1)
    assert "contrat de session" in p and "understanding-integrator-workspace" in p, "pas de renvoi au contrat"
    assert "--spec-root" in p and "--erp-root" in p, "le CP1 ne transmet pas les deux racines"
    assert re.search(r"borner \*\*toute\*\* recherche", p), "les recherches improvisees ne sont plus bornees"
    return "contrat, deux racines, bornage"


@cas("3. #732 : la page dit le perimetre, sans ancetre commun")
def cas3():
    t = plat(lire(WORKFLOW))
    m = re.search(r"### Perimetre de recherche(.*?)###", t)
    assert m, "section « Perimetre de recherche » absente"
    s = m.group(1)
    assert "ancetre commun" in s and "exactement les lignes de l'implicite" in s and "origine" in s, \
        "la section ne dit plus : lignes de l'implicite, pas d'ancetre commun, origine"
    return "section presente"


@cas("4. #732/#899 : chaque commande de verification passe le specifique et le standard")
def cas4():
    for nom, chemin in (("SKILL.md", SKILL_MD), ("workflow.md", WORKFLOW)):
        cmds = commandes(lire(chemin), "verify_x13.py")
        assert cmds, "%s : plus aucune commande verify_x13.py" % nom
        for c in cmds:
            assert "--spec-root" in c and "--erp-root" in c and "--version" in c, \
                "%s : commande sans --spec-root/--erp-root/--version : %s" % (nom, c.strip()[:160])
    return "SKILL.md, workflow.md"


@cas("5. #899 : la phase 4a passe --erp-root a build_facts.py")
def cas5():
    cmds = commandes(lire(SKILL_MD), "build_facts.py")
    assert cmds, "commande build_facts.py introuvable"
    assert all("--erp-root" in c for c in cmds), "build_facts.py documente sans --erp-root (code 2)"
    return "%d commande(s)" % len(cmds)


@cas("6. #899 : plus de statut « [NOUVEAU X.13] » ni de renvoi a l'ancienne phase 3c")
def cas6():
    for nom, chemin in (("SKILL.md", SKILL_MD), ("workflow.md", WORKFLOW)):
        t = lire(chemin)
        assert not re.search(r"\[(?:NOUVEAU|CONFIRME|DISPARU) X\.\d+\]", t), "%s : statut versionne" % nom
        assert not re.search(r"phase 3c", t, re.I), "%s : renvoi a la phase 3c disparue" % nom
    return "statuts neutres"


@cas("8. #660/#697 : la version de diva-mcp se confirme au CP1, avant tout appel, et chaque appel la porte")
def cas8():
    """Le premier appel diva-mcp tombait en phase 2, hors de tout point de controle : le garde-fou
    le bloquait au milieu de l'analyse et l'aller-retour se faisait la."""
    t = lire(SKILL_MD)
    m = re.search(r"\*\*Perimetre et version du projet\*\*(.*?)\n(?!>)", t, re.S)
    assert m, "la puce du CP1 sur le perimetre et la version a disparu"
    cp1 = plat(m.group(1))
    assert re.search(r"confirmer\*?\*? la version via `AskUserQuestion` avant tout appel `diva-mcp`", cp1), \
        "le CP1 ne fait pas confirmer la version avant le premier appel diva-mcp"
    for nom, chemin in (("SKILL.md", SKILL_MD), ("workflow.md", WORKFLOW)):
        appels = re.findall(r"diva-mcp__query_cypher\(([^)]*)\)", lire(chemin))
        assert appels and all("version" in a for a in appels), "%s : appel sans version : %r" % (nom, appels)
    return "CP1 + appels de phase 2"


@cas("7. #732 : aucune route (mode plan compris) ne cherche hors du contrat ni ne vise X.13")
def cas7():
    """Le mode plan prescrivait « Explore + Read des sources accessibles » et une « verification
    X.13 » : la recherche globale qui a lu l'homonyme d'un autre projet (#732)."""
    for nom, chemin in (("SKILL.md", SKILL_MD), ("workflow.md", WORKFLOW)):
        t = plat(lire(chemin))
        for motif in (r"sources accessibles", r"verification X\.13", r"ne reflete pas X\.13"):
            assert not re.search(motif, t, re.I), "%s : %s" % (nom, motif)
    return "recherche bornee partout"


@cas("9. retrait : la page dit les regles, pas les cas vecus non reproduits (#732, #899, #901, #190)")
def cas9_retrait():
    t = plat(lire(WORKFLOW))
    s = re.search(r"### Perimetre de recherche(.*?)###", t).group(1)
    assert "ancetre commun" in s and "(#732, #899)" in s, "le perimetre a perdu sa regle ou sa provenance"
    for motif in (r"\bvecue?s?\b", r"c'est ainsi qu'une analyse", r"Glob. sur une racine absente rend zero",
                  r"5 transporteurs sur 10", r"pdftoppm|No module named pypdf"):
        assert not re.search(motif, t, re.I), "workflow.md : vecu non reproduit encore ecrit (%s)" % motif
    return "regles gardees, cas vecus retires"


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    json.load(io.open(EVALS, encoding="utf-8"))
    echecs = 0
    for titre, fn in CAS:
        try:
            note = fn()
            print("  OK    %-72s %s" % (titre[:72], note or ""))
        except AssertionError as e:
            echecs += 1
            print("  ECHEC %-72s %s" % (titre[:72], e))
        except Exception as e:  # noqa: BLE001
            echecs += 1
            print("  ERR   %-72s %s: %s" % (titre[:72], type(e).__name__, e))
    print("\n  BILAN : %d/%d cas OK" % (len(CAS) - echecs, len(CAS)))
    return 1 if echecs else 0


if __name__ == "__main__":
    raise SystemExit(main())
