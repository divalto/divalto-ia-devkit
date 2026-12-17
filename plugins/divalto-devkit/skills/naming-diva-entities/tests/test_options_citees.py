#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Les options que ce skill cite existent -- on les lit dans l'aide REELLE des scripts.

Le skill renvoyait a `--nom-vue` pour sortir d'une collision V01 : dans sa table des codes,
sa table des parametres, sa resolution de collision, sa page de reference, une evaluation, et
dans le message que `validate_names.py` AFFICHE au partenaire. `compute_names.py` n'a pas
cette option (argparse : « unrecognized arguments », exit 2) ; le nom de vue se donne par
`--nomrecordsql`.

Ce que ces cas gardent :

1. **Toute option citee existe** : dans `SKILL.md`, `reference/*.md`, `evals.json` et les
   chaines de `validate_names.py`, chaque `--option` est acceptee par `compute_names.py` ou
   `validate_names.py` -- lue dans leur `--help`, pas dans une liste recopiee ici.
2. **Le remede affiche par V01 se joue** : sur une collision reelle (nom de vue = table), le
   message de V01 nomme une option ; relancer `compute_names.py` avec cette option et un autre
   nom doit reussir et lever la collision. C'est l'USAGE qui est verifie, pas la mention.

Lancer :
    py naming-diva-entities/tests/test_options_citees.py
"""
import ast
import glob
import io
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
CALCUL = os.path.join(SKILL, "scripts", "compute_names.py")
VALIDATEUR = os.path.join(SKILL, "scripts", "validate_names.py")

OPTION = re.compile(r"(?<![\w-])--[a-z][a-z0-9-]*")
ENTREE = ["--domaine", "DAV", "--entite", "RaceChien", "--champ-cle", "RacCod",
          "--description", "Race de chien"]

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(p):
    return io.open(p, encoding="utf-8").read()


def lancer(script, args, entree=None):
    return subprocess.run([sys.executable, "-B", script] + args, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", input=entree)


def options_acceptees():
    acceptees = set()
    for script in (CALCUL, VALIDATEUR):
        aide = lancer(script, ["--help"])
        assert aide.returncode == 0, "aide illisible : %s" % script
        acceptees |= set(OPTION.findall(aide.stdout))
    return acceptees


def chaines(script):
    return [n.value for n in ast.walk(ast.parse(lire(script)))
            if isinstance(n, ast.Constant) and isinstance(n.value, str)]


@cas("1. Toute option citee par le skill est acceptee par l'un de ses scripts")
def cas1():
    acceptees = options_acceptees()
    assert "--nomrecordsql" in acceptees, "aide de compute_names.py mal lue -- le cas ne mesure rien"
    sources = [os.path.join(SKILL, "SKILL.md"), os.path.join(SKILL, "evals.json")]
    sources += sorted(glob.glob(os.path.join(SKILL, "reference", "*.md")))
    cites = {}
    for p in sources:
        for i, ligne in enumerate(lire(p).splitlines(), 1):
            for o in OPTION.findall(ligne):
                cites.setdefault(o, []).append("%s:%d" % (os.path.relpath(p, SKILL), i))
    for texte in chaines(VALIDATEUR):
        for o in OPTION.findall(texte):
            cites.setdefault(o, []).append("scripts/validate_names.py (chaine)")
    assert cites, "aucune option citee trouvee -- le cas ne mesure rien"
    inconnues = {o: lieux for o, lieux in cites.items() if o not in acceptees}
    assert not inconnues, "option(s) citee(s) qu'aucun script n'accepte : %s" % inconnues
    return "%d options citees, toutes acceptees" % len(cites)


@cas("2. Le remede que V01 affiche se joue : l'option nommee leve la collision")
def cas2():
    with tempfile.TemporaryDirectory() as d:
        r = lancer(CALCUL, ENTREE + ["--nomrecordsql", "RaceChien"])
        assert r.returncode == 0, r.stderr
        tokens = json.loads(r.stdout)
        assert tokens["collision_detected"] is True, "pas de collision a reproduire"
        chemin = os.path.join(d, "tokens.json")
        io.open(chemin, "w", encoding="utf-8").write(r.stdout)
        v = lancer(VALIDATEUR, ["--file", chemin])
        v01 = [e for e in json.loads(v.stdout)["errors"] if e["rule"] == "V01"]
        assert v01, "V01 non emis sur une collision"
        options = OPTION.findall(v01[0]["message"])
        assert options, "le message de V01 ne nomme aucune option : %r" % v01[0]["message"]
        remede = options[0]
        args = [a for a in ENTREE]
        if remede == "--nomrecordsql":
            args += ["--nomrecordsql", "RacChien"]
        else:
            args += ["--nomrecordsql", "RaceChien", remede, "RacChien"]
        rr = lancer(CALCUL, args)
        assert rr.returncode == 0, (
            "le remede affiche par V01 (%s) est refuse par compute_names.py : %s"
            % (remede, rr.stderr.strip()[-200:]))
        apres = json.loads(rr.stdout)
        assert apres["collision_detected"] is False and apres["NomVue"] == "RacChien", apres["NomVue"]
    return "V01 nomme %s ; relance : NomVue RacChien, plus de collision" % remede


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            note = fn()
            print("  OK   %s" % titre)
            if note:
                print("         -> %s" % note)
        except AssertionError as e:
            echecs.append(titre)
            print("  ECHEC %s" % titre)
            print("         %s" % str(e)[:400])
        except Exception as e:
            echecs.append(titre)
            print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:300]))
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        for t in echecs:
            print("  - " + t)
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
