#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests executables de l'assemblage (`build_review.py`) et des commandes du pipeline.

Ce que ces cas refusent de laisser revenir :
  * un `.detect_eN.json` absent etait ignore sans un mot : le rapport sortait sans les
    detections de sa categorie, et le verdict « publiable en l'etat » portait sur ce qui
    n'avait pas ete relu ;
  * la commande de l'etape 8 passait `--deliverable` (option inexistante) sans `--ir`
    (obligatoire), et des `.detect_eN.json` relatifs au repertoire courant alors que les
    etapes 2 a 6 les ecrivent sous `{REPERTOIRE_SORTIE}/doc-erp/{MODULE}/` ; l'etape 1
    passait `--out-ir` au lieu de `--out` ;
  * le rapport libellait E4 « contradiction docs/ », un repertoire que le partenaire n'a pas.

Les options d'un script sont lues dans son source (`ast`), pas par `--help` :
`ingest_deliverable.py` s'arrete a l'import sans PyYAML.

Lancer :
    py reviewing-erp-doc/tests/test_build_review.py

Exit 0 = tous les verdicts attendus ; exit 1 = au moins un ecart.
"""
import ast
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.normpath(os.path.join(HERE, ".."))
SKILLS = os.path.dirname(SKILL)
NOM = os.path.basename(SKILL)
SCRIPTS = os.path.join(SKILL, "scripts")
IR = os.path.join(HERE, "fixtures", "ir-fixture-simple.json")
ERP = os.path.join(SKILL, "test_fixtures", "fixture-simple", "erp-root")
TEMPLATE = os.path.join(SKILL, "templates", "review.md.j2")
PAGES = [os.path.join(SKILL, "SKILL.md"),
         os.path.join(SKILL, "reference", "exemple-de-cas.md")]

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lancer(script, *args):
    r = subprocess.run([sys.executable, "-B", os.path.join(SCRIPTS, script)] + list(args),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout or "", r.stderr or ""


def detections(rep, avec_e2=True):
    """Produit les detections du cas d'exemple dans `rep` ; rend leurs quatre chemins."""
    chemins = {n: os.path.join(rep, ".detect_e%d.json" % n) for n in (1, 2, 3, 4)}
    for n, script, extra in ((1, "detect_unsourced.py", []),
                             (3, "detect_omissions.py", ["--erp-root", ERP]),
                             (4, "detect_doc_contradictions.py", [])):
        code, _, err = lancer(script, "--ir", IR, "--out", chemins[n], *extra)
        assert code == 0, "%s sort en %d : %s" % (script, code, err[:200])
    if avec_e2:
        with open(chemins[2], "w", encoding="utf-8") as f:
            json.dump({"category": "E2", "status": "no_citations_in_deliverable",
                       "items": []}, f)
    return [chemins[n] for n in (1, 2, 3, 4)]


def assembler(rep, chemins):
    sorties = {k: os.path.join(rep, "review." + k) for k in ("md", "json", "stats.json")}
    code, out, err = lancer("build_review.py", "--ir", IR, "--detections", ",".join(chemins),
                            "--template", TEMPLATE, "--out-md", sorties["md"],
                            "--out-json", sorties["json"], "--out-stats", sorties["stats.json"])
    return code, err, sorties


def commandes(page):
    """Les commandes `py ...` des blocs de code d'une page, lignes de suite jointes."""
    texte = open(page, encoding="utf-8").read()
    res = []
    for bloc in re.findall(r"```[^\n]*\n(.*?)```", texte, re.S):
        bloc = re.sub(r"\\\s*\n\s*", " ", bloc)
        for ligne in bloc.splitlines():
            if ligne.strip().startswith("py "):
                res.append(shlex.split(ligne.strip()))
    return res


def options_de(cmd):
    """{option: valeur} d'une commande ; la valeur est None pour un drapeau."""
    opts = {}
    i = 2
    while i < len(cmd):
        if cmd[i].startswith("--"):
            val = cmd[i + 1] if i + 1 < len(cmd) and not cmd[i + 1].startswith("--") else None
            opts[cmd[i]] = val
            i += 2 if val is not None else 1
        else:
            i += 1
    return opts


def argparse_de(script):
    """(options declarees, options obligatoires) lues dans le source du script."""
    arbre = ast.parse(open(script, encoding="utf-8").read())
    declarees, obligatoires = set(), set()
    for n in ast.walk(arbre):
        if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "add_argument":
            noms = [a.value for a in n.args
                    if isinstance(a, ast.Constant) and str(a.value).startswith("--")]
            declarees.update(noms)
            if any(k.arg == "required" and getattr(k.value, "value", False) is True
                   for k in n.keywords):
                obligatoires.update(noms)
    return declarees, obligatoires


# ======================================================================================
@cas("1. les quatre detections du cas : le rapport porte leurs items")
def cas1():
    rep = tempfile.mkdtemp(prefix="rev_asm_")
    code, err, sorties = assembler(rep, detections(rep))
    assert code == 0, "build_review sort en %d : %s" % (code, err[:200])
    with open(sorties["json"], encoding="utf-8") as f:
        stats = json.load(f)["stats"]
    assert stats["items_count"] == 10, "attendu 10 items, obtenu %d" % stats["items_count"]
    assert (stats["E1"]["erreur"], stats["E3"]["erreur"], stats["E3"]["info"],
            stats["E4"]["warning"], stats["E2"]["total"]) == (6, 2, 1, 1, 0), stats
    return "10 items : E1 6, E3 2+1, E4 1, E2 0"


@cas("2. une detection absente arrete l'assemblage, sans rapport")
def cas2():
    rep = tempfile.mkdtemp(prefix="rev_asm_")
    chemins = detections(rep, avec_e2=False)
    code, err, sorties = assembler(rep, chemins)
    assert code != 0, "assemblage termine (exit 0) sans .detect_e2.json"
    assert chemins[1] in err, "le message ne nomme pas le fichier absent : %r" % err[:200]
    produits = [k for k, p in sorties.items() if os.path.exists(p)]
    assert produits == [], "rapport ecrit malgre la detection absente : %s" % produits
    return "exit %d, fichier nomme, aucun review.*" % code


@cas("3. le rapport libelle E4 par le referentiel DIVA, sans renvoi a docs/")
def cas3():
    rep = tempfile.mkdtemp(prefix="rev_asm_")
    code, err, sorties = assembler(rep, detections(rep))
    assert code == 0, err[:200]
    md = open(sorties["md"], encoding="utf-8").read()
    ligne = [l for l in md.splitlines() if l.startswith("| E4")]
    assert ligne and "referentiel DIVA" in ligne[0], ligne
    assert "docs/" not in md, "le rapport renvoie a docs/"
    return ligne[0].split("|")[1].strip()


@cas("4. chaque commande des pages n'emploie que les options de son script")
def cas4():
    vus = 0
    for page in PAGES:
        for cmd in commandes(page):
            script = os.path.join(SKILLS, cmd[1])
            assert os.path.isfile(script), "%s : script introuvable depuis le repertoire " \
                "des skills : %s" % (os.path.basename(page), cmd[1])
            declarees, obligatoires = argparse_de(script)
            opts = options_de(cmd)
            inconnues = sorted(set(opts) - declarees)
            manquantes = sorted(obligatoires - set(opts))
            assert not inconnues and not manquantes, "%s, %s : inconnues %s, obligatoires " \
                "absentes %s" % (os.path.basename(page), cmd[1], inconnues, manquantes)
            # Un chemin qui n'est pas une valeur du contrat ({...}) est relatif au
            # repertoire des skills, comme le script : il doit s'y resoudre.
            for val in opts.values():
                if val and "/" in val and not val.startswith("{"):
                    assert os.path.exists(os.path.join(SKILLS, val)), "%s : chemin introuvable " \
                        "depuis le repertoire des skills : %s" % (os.path.basename(page), val)
            vus += 1
    assert vus >= 8, "seulement %d commandes lues" % vus
    return "%d commandes, options et chemins resolus" % vus


@cas("5. l'assemblage lit exactement les fichiers que les etapes ecrivent")
def cas5():
    page = PAGES[0]
    cmds = {os.path.basename(c[1]): options_de(c) for c in commandes(page)}
    ir = cmds["ingest_deliverable.py"]["--out"]
    for nom, opts in cmds.items():
        if "--ir" in opts:
            assert opts["--ir"] == ir, "%s lit %s, l'etape 1 ecrit %s" % (nom, opts["--ir"], ir)
    ecrits = {o["--out"] for n, o in cmds.items() if "--out" in o}
    texte = open(page, encoding="utf-8").read()
    e2 = re.search(r"Ecrire le resultat dans `([^`]+\.detect_e2\.json)`", texte)
    assert e2, "l'etape 6 ne dit pas ou ecrire .detect_e2.json"
    ecrits.add(e2.group(1))
    lus = cmds["build_review.py"]["--detections"].split(",")
    orphelins = [p for p in lus if p not in ecrits]
    assert len(lus) == 4 and not orphelins, "detections lues sans etape qui les ecrit : %s" \
        % orphelins
    return "--ir et les 4 detections = sorties des etapes 1 a 6"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print("=" * 92)
    print("reviewing-erp-doc -- assemblage et commandes, %d cas" % len(CAS))
    print("=" * 92)
    ok = 0
    for titre, fn in CAS:
        try:
            detail = fn()
            print("  OK    %-62s %s" % (titre[:62], detail))
            ok += 1
        except AssertionError as e:
            print("  ECHEC %-62s %s" % (titre[:62], str(e)[:200]))
        except Exception as e:
            print("  ERREUR %-61s %s: %s" % (titre[:61], type(e).__name__, str(e)[:150]))
    print("\n  %d/%d" % (ok, len(CAS)))
    sys.exit(0 if ok == len(CAS) else 1)


if __name__ == "__main__":
    main()
