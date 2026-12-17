#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pas de verdict = code 2 : validate_mchk.py ne confond plus « rien verifie » avec « invalide ».

Une sortie sans rapport -- fichier introuvable ou illisible, erreur d'utilisation -- repondait
1, le code d'un fichier INVALIDE : une CI lisait « au moins une erreur » la ou rien n'avait ete
verifie. Contrat des validateurs du plugin : 0 = valide (avertissements possibles), 1 = invalide
(au moins une erreur), 2 = pas de verdict.

Lancer :
    py generating-objet-metier/tests/test_pas_de_verdict.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "scripts", "validate_mchk.py")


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
        existant = poser("existant.dhsp", bytes([13, 10]).join([b"Procedure P", b"EndP", b""]))
        dossier = os.path.join(rep, "dossier.dhsp")
        os.mkdir(dossier)
        liste = poser("liste.json", b"[1, 2]")
        cas = [
            ("1. fichier a valider introuvable -> 2", ["--path", absent + ".dhsp"], 2),
            ("2. --tokens illisible (JSON invalide) -> 2", ["--path", existant, "--tokens", illisible], 2),
            ("3. --messages introuvable -> 2", ["--path", existant, "--messages", absent + ".dhfi"], 2),
            ("4. --messages qui n'est pas l'index (.dhfd) -> 2", ["--path", existant, "--messages", absent + ".dhfd"], 2),
            ("5. --tokens sur un repertoire -> 2", ["--path", existant, "--tokens", dossier], 2),
            ("6. --tokens qui n'est pas un objet JSON -> 2", ["--path", existant, "--tokens", liste], 2),
            ("7. garde : sans --tokens, le fichier est juge (0 ou 1)", ["--path", existant], 'verdict'),
            ("8. --tokens aux valeurs mal typees (un nombre pour un nom) -> 2",
             ["--path", existant, "--tokens", poser("nombres.json", b'{"TABLE_MAJUSCULE": 3, "NomVue": 4}')], 2),
            ("9. garde : des tokens textuels sont acceptes, le fichier est juge (0 ou 1)",
             ["--path", existant, "--tokens", poser("textes.json", b'{"TABLE_MAJUSCULE": "T", "NomVue": "V"}')],
             'verdict'),
            ("10. --path sur un fichier special (NUL, /dev/null), qui existe sans etre un fichier -> 2 (lu vide, il etait juge invalide)", ["--path", os.devnull], 2),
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
