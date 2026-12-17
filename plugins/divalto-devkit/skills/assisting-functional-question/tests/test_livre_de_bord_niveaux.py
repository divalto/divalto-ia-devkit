#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le livre de bord se lit sans filtre de niveau -- dans tout le plugin.

Trois endroits du skill conseillaient de filtrer la table `M8` sur `NIVALERTE IN (1,3)` « pour les
vraies erreurs metier » : la cause P10 du catalogue, le lexique, et un eval. Or une trace ecrite par
`G3_Log_Ano(9999, ...)` arrive au niveau 2 (essai), et aucun appel `<XX>_Log_Ano` du standard ne passe
de niveau : ce filtre cachait les traces du developpeur. Regle : les trois niveaux
se lisent.

  1. aucun fichier livre du plugin (pages, evals, scripts ; `tests/` exclus, ce cas porte le motif)
     n'ecrit un filtre de niveau -- `NIVALERTE IN (...)`, `BETWEEN`, une comparaison a un nombre ou a
     une variable, y compris coupe sur deux lignes (chaque fichier est lu blancs replies) ;
  2. les trois endroits qui en parlaient renvoient a la page de lecture du skill
     `querying-client-sql`, et cette page existe ;
  3. la definition du filtre de niveau est la meme que celle du test de `querying-client-sql`.

Lancer :
    py assisting-functional-question/tests/test_livre_de_bord_niveaux.py
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
PLUGIN = os.path.abspath(os.path.join(SKILL, "..", ".."))
PATTERNS = os.path.join(SKILL, "reference", "patterns-causes.md")
LEXIQUE = os.path.join(SKILL, "reference", "lexique-metier-technique.md")
EVALS = os.path.join(SKILL, "evals.json")
PAGE_LECTURE = os.path.join(PLUGIN, "skills", "querying-client-sql", "reference", "livre-de-bord.md")
RENVOI = "reference/livre-de-bord.md"

TEST_LECTURE = os.path.join(PLUGIN, "skills", "querying-client-sql", "tests", "test_livre_de_bord.py")

# Definition du « filtre de niveau » : la MEME expression, copiee (un test n'importe pas un autre skill),
# dans querying-client-sql/tests/test_livre_de_bord.py ; le cas 3 verifie que les deux copies sont
# identiques. Lue sur le texte aux blancs replies (`filtres_de_niveau`) : un filtre coupe sur deux
# lignes est vu. Formes vues : `IN (`, `NOT IN (`, `BETWEEN`, une comparaison a un nombre ou a une variable.
FILTRE_NIVEAU = re.compile(r"(?i)\bnivalerte\b[`'\"\]]?\s*(?:not\s+)?(?:in\s*\(|between\b|(?:=|<>|!=|<=|>=|<|>)\s*(?:'?-?\d|@|:\w|\?))")


def filtres_de_niveau(texte):
    return [m.group(0) for m in FILTRE_NIVEAU.finditer(" ".join(texte.split()))]


EXTENSIONS = (".md", ".json", ".py", ".txt", ".sql", ".j2")

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(chemin):
    with io.open(chemin, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def fichiers_livres():
    for racine, sous, fs in os.walk(PLUGIN):
        sous[:] = sorted(d for d in sous if d not in ("tests", "__pycache__") and not d.startswith("."))
        for f in sorted(fs):
            if f.lower().endswith(EXTENSIONS):
                yield os.path.join(racine, f)


@cas("1. Aucun fichier livre du plugin ne filtre le livre de bord sur un niveau")
def cas1():
    trouves, lus = [], 0
    for f in fichiers_livres():
        lus += 1
        for m in filtres_de_niveau(lire(f)):
            trouves.append("%s : %s" % (os.path.relpath(f, PLUGIN), m[:120]))
    # Auto-controle : la definition voit les formes du defaut, et laisse passer la lecture sans filtre.
    for forme in ("filtrer `NIVALERTE IN (1,3)`", "WHERE NIVALERTE = 3", "nivalerte <> 2", "NIVALERTE NOT IN (2)",
                  "NIVALERTE BETWEEN 2 AND 3", "| WHERE NIVALERTE\n  IN (1,3) ; ", "NIVALERTE > @niv",
                  "HAVING NIVALERTE <> 1"):
        assert filtres_de_niveau(forme), "la definition ne voit pas %r" % forme
    for juste in ("GROUP BY NIVALERTE ORDER BY NIVALERTE DESC", "| `NIVALERTE` | `2` |", '"NIVALERTE": 2',
                  "arrive avec `NIVALERTE` 2", "SELECT NIVALERTE, COUNT(*)"):
        assert not filtres_de_niveau(juste), "la definition refuse une forme juste : %r" % juste
    assert lus > 100, "trop peu de fichiers lus (%d) : le balayage ne voit pas le plugin" % lus
    assert not trouves, "filtre de niveau sur le livre de bord :\n         " + "\n         ".join(trouves)
    return "%d fichiers lus, aucun filtre de niveau" % lus


@cas("2. La cause P10, le lexique et l'eval renvoient a la page de lecture de querying-client-sql")
def cas2():
    p10 = re.search(r"^## P10 .*?(?=^## |\Z)", lire(PATTERNS), re.M | re.S)
    assert p10, "cause P10 introuvable"
    t = " ".join(re.sub(r"[*`]", "", p10.group(0)).split())
    assert "sans filtre de niveau" in t and "querying-client-sql" in t and RENVOI in t, "P10 : %r" % t[-400:]
    ligne = next((l for l in lire(LEXIQUE).splitlines() if "livre de bord" in l and l.startswith("|")), "")
    assert "sans filtre de niveau" in ligne and "querying-client-sql" in ligne and RENVOI in ligne, (
        "lexique : %r" % ligne[:300])
    evals = json.loads(lire(EVALS))
    scenarios = evals["scenarios"] if isinstance(evals, dict) else evals
    cas4 = next((e for e in scenarios if "traitement de nuit" in e.get("query", "")), None)
    assert cas4, "l'eval du traitement de nuit est introuvable"
    attendu = " ".join(cas4["expected_behavior"])
    assert "sans filtre de niveau" in attendu and "querying-client-sql" in attendu, "eval : %r" % attendu[:300]
    assert os.path.isfile(PAGE_LECTURE), "la page citee n'existe pas : %s" % PAGE_LECTURE
    return "P10, lexique et eval renvoient a %s" % RENVOI


def definition(texte):
    """La ligne `FILTRE_NIVEAU = ...` et le corps de `filtres_de_niveau`, tels qu'ecrits."""
    m = re.search(r"^FILTRE_NIVEAU = .*$", texte, re.M)
    f = re.search(r"^def filtres_de_niveau\(texte\):\n(    .*\n)+", texte.replace("\r\n", "\n"), re.M)
    return (m.group(0) if m else None, f.group(0) if f else None)


@cas("3. Une seule definition du filtre de niveau : la copie de querying-client-sql est identique a celle-ci")
def cas3():
    ici = definition(lire(os.path.abspath(__file__)))
    assert all(ici), "definition introuvable dans ce fichier"
    assert os.path.isfile(TEST_LECTURE), "le test de la page de lecture est absent : %s" % TEST_LECTURE
    la_bas = definition(lire(TEST_LECTURE))
    assert la_bas == ici, "les deux definitions du filtre de niveau divergent :\n  ici    %r\n  la-bas %r" % (ici, la_bas)
    return "expression et fonction identiques dans les deux tests"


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
            print("  ECHEC %s\n         %s" % (titre, str(e)[:900]))
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
