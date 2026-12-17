#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pas de verdict = code 2 : validate_project.py ne confond plus « rien verifie » avec « invalide ».

Une sortie sans rapport -- fichier introuvable ou illisible, erreur d'utilisation -- repondait
1, le code d'un fichier INVALIDE : une CI lisait « au moins une erreur » la ou rien n'avait ete
verifie. Contrat des validateurs du plugin : 0 = valide (avertissements possibles), 1 = invalide
(au moins une erreur), 2 = pas de verdict.

Lancer :
    py managing-diva-projects/tests/test_pas_de_verdict.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "scripts", "validate_project.py")


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    rep = tempfile.mkdtemp(prefix="pas_de_verdict_")
    echecs = []

    def check(titre, cond, detail=""):
        print(("  OK    %s" % titre) if cond else ("  ECHEC %s  %s" % (titre, detail)))
        if not cond:
            echecs.append(titre)

    def poser(nom, octets):
        p = os.path.join(rep, nom)
        with open(p, "wb") as f:
            f.write(octets)
        return p

    try:
        illisible = poser("illisible.json", b"{pas du json")
        absent = os.path.join(rep, "absent")
        existant = poser("existant.dhps", bytes([13, 10]).join([b"[general]", b""]))
        dossier = os.path.join(rep, "dossier.dhps")
        os.mkdir(dossier)
        liste = poser("liste.json", b"[1, 2]")
        cas = [
            ("1. projet a valider introuvable -> 2", ["--path", absent + ".dhpt"], 2),
            ("2. --dhpt parent introuvable -> 2 (il repondait PROJ08 « invalide »)", ["--path", existant, "--dhpt", absent + ".dhpt"], 2),
            ("3. --path sur un repertoire -> 2", ["--path", dossier], 2),
        ]
        for titre, args, attendu in cas:
            r = subprocess.run([sys.executable, "-B", SCRIPT] + args, capture_output=True)
            bon = r.returncode in (0, 1) if attendu == "verdict" else r.returncode == attendu
            check(titre, bon and b"Traceback" not in r.stderr,
                  "code=%d %s" % (r.returncode, r.stderr[-160:]))
    finally:
        shutil.rmtree(rep, ignore_errors=True)

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
