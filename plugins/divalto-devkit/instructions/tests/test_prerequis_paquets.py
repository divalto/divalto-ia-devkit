#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""La table des prerequis du README nomme chaque paquet Python de `requirements.txt`.

Defaut ancien : la table ne citait que Jinja2. PyYAML -- sans lequel neuf
scripts livres s'arretent a l'import -- et Markdown n'y figuraient pas, alors que
`requirements.txt` et `install.py` les connaissent.

Lancer :
    py instructions/tests/test_prerequis_paquets.py
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.abspath(os.path.join(HERE, "..", ".."))
README = os.path.join(PLUGIN, "instructions", "README.md")
REQUIREMENTS = os.path.join(PLUGIN, "requirements.txt")


def paquets():
    noms = []
    for ligne in io.open(REQUIREMENTS, encoding="utf-8"):
        ligne = ligne.split("#", 1)[0].strip()
        if ligne:
            noms.append(re.split(r"[<>=!~\[; ]", ligne, maxsplit=1)[0])
    return noms


def table_prerequis():
    t = io.open(README, encoding="utf-8").read()
    i = t.index("## Prerequis")
    fin = t.find("\n## ", i + 1)
    return [l for l in t[i:fin if fin > 0 else len(t)].splitlines() if l.startswith("|")]


def cas_chaque_paquet_est_nomme():
    """Chaque paquet de requirements.txt est nomme dans la table, et la table dit comment les installer."""
    noms = paquets()
    assert len(noms) >= 3, "requirements.txt lu sans paquet : %s" % noms
    lignes = table_prerequis()
    absents = [n for n in noms if not any(re.search(r"\b%s\b" % re.escape(n), l) for l in lignes)]
    assert not absents, "paquet(s) absent(s) de la table des prerequis : %s" % ", ".join(absents)
    assert any("requirements.txt" in l and "pip install -r" in l for l in lignes), \
        "la table ne donne pas la commande d'installation par requirements.txt"
    return "%d paquets nommes : %s" % (len(noms), ", ".join(noms))


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        note = cas_chaque_paquet_est_nomme()
        print("  OK   chaque paquet de requirements.txt est dans les prerequis")
        print("         -> %s" % note)
    except AssertionError as e:
        print("  ECHEC chaque paquet de requirements.txt est dans les prerequis")
        print("         %s" % e)
        print("\nBILAN : 1/1 cas en ECHEC")
        sys.exit(1)
    print("\nBILAN : 1/1 cas OK")


if __name__ == "__main__":
    main()
