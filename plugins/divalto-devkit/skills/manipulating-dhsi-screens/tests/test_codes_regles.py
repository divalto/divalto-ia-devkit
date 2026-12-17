#!/usr/bin/env python3
"""Les codes de constat du skill : emis, documentes, et de la nature annoncee.

1. Tout code emis (cle `rule` d'un dict ou argument `rule=`) porte le prefixe du skill, DHSInn.
   L'enumeration passe par `ast` et ne presuppose aucune forme : un code ecrit en toutes lettres
   serait vu.
2. Tout code emis a sa ligne dans la table de reference/comparer-modifier.md.
3. Aucune ligne de la table ne promet un code que le skill n'emet pas.
4. La nature annoncee est celle du code : les codes « delta » sont exactement ceux qui rendent
   le code de retour 1 du comparateur (`DELTA`), et la severite annoncee d'un code de validation
   est celle qu'il emet.

Lancer :
    py manipulating-dhsi-screens/tests/test_codes_regles.py
"""
import ast
import io
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fabrique as F  # noqa: E402

SKILL = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SCRIPTS = os.path.join(SKILL, "scripts")
PAGE = os.path.join(SKILL, "reference", "comparer-modifier.md")
PREFIXE = re.compile(r"DHSI\d{2}")
LIGNE_TABLE = re.compile(r"^\|\s*`?(DHSI\d{2})`?\s*\|\s*([a-z]+)\s*\|", re.M)

cas = F.Cas()


def lire(p):
    return io.open(p, encoding="utf-8").read()


def emissions():
    """[(code, severite ou None, script)] pour chaque emission sous `rule`."""
    out = []
    for nom in sorted(os.listdir(SCRIPTS)):
        if not nom.endswith(".py"):
            continue
        for n in ast.walk(ast.parse(lire(os.path.join(SCRIPTS, nom)))):
            if isinstance(n, ast.Dict):
                champs = {k.value: v.value for k, v in zip(n.keys, n.values)
                          if isinstance(k, ast.Constant) and isinstance(v, ast.Constant)}
                if "rule" in champs:
                    out.append((champs["rule"], champs.get("severity"), nom))
            elif isinstance(n, ast.keyword) and n.arg == "rule" \
                    and isinstance(n.value, ast.Constant):
                out.append((n.value.value, None, nom))
    return out


def table():
    return dict(LIGNE_TABLE.findall(lire(PAGE)))


@cas("1. Tout code emis porte le prefixe du skill (DHSInn)")
def cas1():
    emis = {c for c, _, _ in emissions()}
    assert emis, "aucun code emis trouve -- le cas ne mesure rien"
    hors = sorted(str(c) for c in emis if not PREFIXE.fullmatch(str(c)))
    assert not hors, "code(s) hors prefixe : %s" % hors
    return "%d codes emis : %s" % (len(emis), ", ".join(sorted(emis)))


@cas("2. Tout code emis a sa ligne dans la table")
def cas2():
    emis = {c for c, _, _ in emissions()}
    t = table()
    assert t, "aucune ligne de table lue -- l'ancre du cas est trop faible"
    manquants = sorted(emis - set(t))
    assert not manquants, "code(s) emis sans ligne de table : %s" % manquants
    return "%d lignes de table" % len(t)


@cas("3. Aucune ligne de table ne promet un code non emis")
def cas3():
    morts = sorted(set(table()) - {c for c, _, _ in emissions()})
    assert not morts, "ligne(s) de table sans emission : %s" % morts
    return "recouvrement exact"


@cas("4. La nature annoncee est celle du code")
def cas4():
    t = table()
    delta = None
    for n in ast.walk(ast.parse(lire(os.path.join(SCRIPTS, "compare_dhsi.py")))):
        if isinstance(n, ast.Assign) and any(getattr(x, "id", "") == "DELTA" for x in n.targets):
            delta = {e.value for e in n.value.elts}
    assert delta, "DELTA introuvable dans compare_dhsi.py"
    annonces = {c for c, nature in t.items() if nature == "delta"}
    assert annonces == delta, "table delta %s, DELTA %s" % (sorted(annonces), sorted(delta))
    ecarts = []
    for code, sev, nom in emissions():
        if sev and t.get(code) != sev:
            ecarts.append("%s annonce %s, emis %s par %s" % (code, t.get(code), sev, nom))
    assert not ecarts, ecarts
    return "delta = %s ; severites de validation conformes" % sorted(delta)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(cas.jouer())
