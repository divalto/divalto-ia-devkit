#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`--output` sur un fichier existant : refus, rien n'est ecrit -- sauf `--ecraser`.

Le generateur remplacait un source existant sans un mot (mesure : code 0, contenu perdu). Le meme
defaut, sur le generateur de RecordSql, faisait perdre ses requetes a un .dhsq (#1033).

Lancer :
    py generating-objet-metier/tests/test_pas_d_ecrasement.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
GEN = os.path.abspath(os.path.join(HERE, "..", "scripts", "generate_mchk.py"))
ARGS = ["--params", "--domaine", "Retail", "--entite", "FamZz", "--table", "RtlZzFam", "--champ-cle", "ZzCod",
        "--description", "Essai", "--ce", "Ce1,5", "--msg-non-trouve", "1"]


def lancer(rep, *args):
    r = subprocess.run([sys.executable, "-B", GEN] + ARGS + list(args), capture_output=True, cwd=rep,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    return r.returncode, r.stderr.decode("utf-8", "replace")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    rep = tempfile.mkdtemp(prefix="zzmchk_")
    echecs = []
    try:
        p = os.path.join(rep, "zz.dhsp")
        with open(p, "wb") as fh:
            fh.write(b"ZZ A GARDER\r\n")
        code, err = lancer(rep, "--output", "zz.dhsp")
        intact = open(p, "rb").read() == b"ZZ A GARDER\r\n"
        if code == 1 and "--ecraser" in err and intact:
            print("  OK   1. fichier existant : refus, fichier intact")
        else:
            echecs.append(1)
            print("  ECHEC 1. fichier existant : code %s, intact %s, %s" % (code, intact, err[-200:]))
        code, err = lancer(rep, "--output", "zz.dhsp", "--ecraser")
        if code == 0 and open(p, "rb").read() != b"ZZ A GARDER\r\n":
            print("  OK   2. --ecraser : le fichier est remplace")
        else:
            echecs.append(2)
            print("  ECHEC 2. --ecraser : code %s, %s" % (code, err[-200:]))
    finally:
        shutil.rmtree(rep, ignore_errors=True)
    print("\nBILAN : %d/2 cas OK" % (2 - len(echecs)) if not echecs else "\nBILAN : %d/2 cas en ECHEC" % len(echecs))
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
