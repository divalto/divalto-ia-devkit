#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CI06 se declenche enfin, RecordSql par RecordSql ; la page ne donne plus de types de Case inventes.

CI06 (GROUP BY avec INSERT/UPDATE/DELETE=YES) cherchait `<FROM>(.*?)</FROM>` : les attributs sont
dans la balise ouvrante (`<FROM Insert=Yes ...>`) et aucun `.dhsq` du standard n'ecrit `</FROM>` --
la regle ne pouvait pas se declencher. Elle juge maintenant chaque RecordSql sur son propre
<GroupBy> et son propre FROM : un fichier qui mele un RecordSql modifiable et un RecordSql
d'agregat (Insert=No) ne doit pas lever (56 fichiers du standard sont dans ce cas).
La page des regles RecordSql donnait `bool` et `float` comme types de parametre d'un Case : la
grammaire documentee est char, int, date, dh et leurs listes.

Lancer :
    py linting-diva-code/tests/test_ci06_groupby.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LINT = os.path.abspath(os.path.join(HERE, "..", "scripts", "lint_diva.py"))
PAGE = os.path.abspath(os.path.join(HERE, "..", "reference", "rules-recordsql.md"))
CAS = []

MODIFIABLE = ["<RecordSql Name=ZzTab>", "Public Record A5DD.dhsd MZ", "<SELECT>", "\tZZTAB.*",
              "<FROM Insert=Yes Update=Yes Delete=Yes>", "\tZZTAB", "<WHERE>", "\tZZTAB.Dos = MZ.Dos"]
AGREGAT = ["<RecordSql Name=ZzTab_Max>", "Public Record A5DD.dhsd MZ", "<SELECT>",
           "\tMAX(ZZTAB.Num) as MAX_NUM (>zzfdd.dhsd Num)", "<FROM Insert=No Update=No Delete=No>", "\tZZTAB",
           "<WHERE>", "\tZZTAB.Dos = MZ.Dos", "<GroupBy>", "\tZZTAB.Dos"]


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def ci06(lignes):
    tmp = tempfile.mkdtemp(prefix="zzci06_")
    try:
        p = os.path.join(tmp, "zzrstab.dhsq")
        with open(p, "wb") as fh:
            fh.write(("\r\n".join(["<DictionarySql DefaultDictionary=zzfdd.dhsd DataBase=DAV>"] + lignes) + "\r\n")
                     .encode("iso-8859-1"))
        r = subprocess.run([sys.executable, "-B", LINT, "--path", p, "--rules", "CI06", "--format", "json"],
                           capture_output=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        rap = json.loads(r.stdout.decode("utf-8", "replace"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    out = []

    def walk(x):
        if isinstance(x, dict):
            if x.get("rule") == "CI06" and "line" in x:
                out.append(x["line"])
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(rap)
    return out


@cas("A -- GROUP BY et Insert=Yes dans le MEME RecordSql : CI06 sur la ligne du FROM")
def cas1():
    fautif = AGREGAT[:4] + ["<FROM Insert=Yes Update=No Delete=No>"] + AGREGAT[5:]
    lignes = ci06(MODIFIABLE + fautif)
    assert lignes == [len(MODIFIABLE) + 6], lignes
    return "un constat, ligne %d" % lignes[0]


@cas("A -- TEMOIN : un RecordSql modifiable et un RecordSql d'agregat Insert=No dans le meme fichier")
def cas2():
    lignes = ci06(MODIFIABLE + AGREGAT)
    assert lignes == [], lignes
    return "aucun constat"


@cas("A -- la page donne les types de parametre de la grammaire, ni bool ni float")
def cas3():
    with open(PAGE, encoding="utf-8") as fh:
        t = fh.read()
    assert "`char`, `int`, `date`, `dh`, `charList`, `intList`, `dateList`" in t
    ligne = [l for l in t.replace("\r\n", "\n").split("\n") if "Types des parametres de condition" in l][0]
    assert "(grammaire documentee ; ni `bool` ni `float`)" in ligne and "`bool`, `float` --" not in ligne
    return "types de la grammaire"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            print("  OK   %s\n         -> %s" % (titre, fn()))
        except Exception as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s: %s" % (titre, type(e).__name__, str(e)[:300]))
    print("\nBILAN : %d/%d cas OK" % (len(CAS) - len(echecs), len(CAS)) if not echecs
          else "\nBILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
