#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pas de verdict = code 2 : validate_rsql.py ne confond plus « rien verifie » avec « invalide ».

Une sortie sans rapport -- fichier introuvable ou illisible, erreur d'utilisation -- repondait
1, le code d'un fichier INVALIDE : une CI lisait « au moins une erreur » la ou rien n'avait ete
verifie. Contrat des validateurs du plugin : 0 = valide (avertissements possibles), 1 = invalide
(au moins une erreur), 2 = pas de verdict.

Lancer :
    py generating-recordsql/tests/test_pas_de_verdict.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "scripts", "validate_rsql.py")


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
        existant = poser("existant.dhsq", bytes([13, 10]).join([b"<RecordSql>", b"</RecordSql>", b""]))
        dossier = os.path.join(rep, "dossier.dhsq")
        os.mkdir(dossier)
        liste = poser("liste.json", b"[1, 2]")
        cas = [
            ("1. fichier a valider introuvable -> 2", ["--path", absent + ".dhsq"], 2),
            ("2. --tokens illisible (JSON invalide) -> 2", ["--path", existant, "--tokens", illisible], 2),
            ("3. --path sur un repertoire -> 2", ["--path", dossier], 2),
            ("4. --tokens qui n'est pas un objet JSON -> 2", ["--path", existant, "--tokens", liste], 2),
            ("5. garde : sans --tokens, le fichier est juge (0 ou 1)", ["--path", existant], 'verdict'),
            ("6. --path sur un fichier special (NUL, /dev/null), qui existe sans etre un fichier -> 2 (lu vide, il etait juge invalide)", ["--path", os.devnull], 2),
        ]
        for titre, args, attendu in cas:
            r = subprocess.run([sys.executable, "-B", SCRIPT] + args, capture_output=True)
            bon = r.returncode in (0, 1) if attendu == "verdict" else r.returncode == attendu
            check(titre, bon and b"Traceback" not in r.stderr,
                  "code=%d %s" % (r.returncode, r.stderr[-160:]))

        # Un fichier present mais illisible (droits, verrou) : un pilote rend la lecture impossible.
        pilote = poser("pilote.py", bytes([10]).join([
            b"import sys", b"sys.path.insert(0, sys.argv[1])", b"import validate_rsql",
            b"def refuse(*a, **k):", b"    raise PermissionError(13, 'acces refuse')",
            b"validate_rsql.open = refuse",
            b"sys.argv = ['validate_rsql.py'] + sys.argv[2:]", b"validate_rsql.main()", b""]))
        r = subprocess.run([sys.executable, "-B", pilote, os.path.dirname(SCRIPT), "--path", existant],
                           capture_output=True)
        check("7. fichier illisible (droits, verrou) -> 2", r.returncode == 2 and b"Traceback" not in r.stderr,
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
