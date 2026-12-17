#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pas de verdict = code 2 : validate_dhsd.py ne confond plus « rien verifie » avec « invalide ».

Une sortie sans rapport -- fichier introuvable ou illisible, erreur d'utilisation -- repondait
1, le code d'un fichier INVALIDE : une CI lisait « au moins une erreur » la ou rien n'avait ete
verifie. Contrat des validateurs du plugin : 0 = valide (avertissements possibles), 1 = invalide
(au moins une erreur), 2 = pas de verdict.

Lancer :
    py managing-diva-dictionaries/tests/test_pas_de_verdict.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "scripts", "validate_dhsd.py")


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
        existant = poser("existant.dhsd", bytes([13, 10]).join([b"[BASE]", b"[/BASE]", b""]))
        dossier = os.path.join(rep, "dossier.dhsd")
        os.mkdir(dossier)
        liste = poser("liste.json", b"[1, 2]")
        # Les cinq blocs qu'ecrit toujours generate_dhsd_block.py.
        blocs = b'{"champs": [], "table": "", "base": "", "indexes": [], "indexl": []}'
        cas = [
            ("1. dictionnaire a valider introuvable -> 2", ["--path", absent + ".dhsd", "--table", "T"], 2),
            ("2. --blocks illisible (JSON invalide) -> 2", ["--blocks", illisible], 2),
            ("3. --dhsd-standard introuvable -> 2", ["--path", existant, "--dhsd-standard", absent + ".dhsd"], 2),
            ("4. --path sans --table ni --dhsd-standard -> 2", ["--path", existant], 2),
            ("5. sans aucun argument -> 2", [], 2),
            ("6. --path sur un repertoire (avec --dhsd-standard) -> 2", ["--path", dossier, "--dhsd-standard", existant], 2),
            ("7. --blocks qui n'est pas un objet JSON -> 2", ["--blocks", liste], 2),
            ("8. --blocks qui n'est pas une sortie du generateur ({}) -> 2 (il rendait « valide »)",
             ["--blocks", poser("vide.json", b"{}")], 2),
            ("9. --blocks sans aucun champ positionne -> 2 (il rendait « valide »)",
             ["--blocks", poser("sans_champ.json", b'{"positions": {}, "blocks": ' + blocs + b', "taille": 0}')], 2),
            ("10. --blocks a la structure inattendue (position non objet) -> 2",
             ["--blocks", poser("malforme.json", b'{"positions": {"A": 5}, "blocks": ' + blocs + b', "taille": 5}')], 2),
            ("11. garde : des blocs bien formes sont juges (0 ou 1)",
             ["--blocks", poser("bons.json", b'{"positions": {"A": {"position": 1, "size": 5}}, "blocks": '
                                + blocs + b', "taille": 5}')],
             "verdict"),
            ("14. --blocks sans ses blocs (DICT07 a DICT09 passaient sans rien juger) -> 2",
             ["--blocks", poser("sans_blocs.json",
                                b'{"positions": {"A": {"position": 1, "size": 5}}, "blocks": {}, "taille": 5}')],
             2),
            ("15. --path sur un fichier special (NUL, /dev/null), qui existe sans etre un fichier -> 2",
             ["--path", os.devnull, "--dhsd-standard", existant], 2),
        ]
        for titre, args, attendu in cas:
            r = subprocess.run([sys.executable, "-B", SCRIPT] + args, capture_output=True)
            bon = r.returncode in (0, 1) if attendu == "verdict" else r.returncode == attendu
            check(titre, bon and b"Traceback" not in r.stderr,
                  "code=%d %s" % (r.returncode, r.stderr[-160:]))

        # Un dictionnaire present mais illisible (droits, verrou) : un pilote rend toute lecture
        # impossible. La surcharge rendait « valide » (avertissement DICT14), la table une trace.
        pilote = poser("pilote.py", bytes([10]).join([
            b"import sys", b"sys.path.insert(0, sys.argv[1])", b"import validate_dhsd",
            b"def refuse(*a, **k):", b"    raise PermissionError(13, 'acces refuse')",
            b"validate_dhsd._read_dhsd = refuse", b"validate_dhsd.open = refuse",
            b"sys.argv = ['validate_dhsd.py'] + sys.argv[2:]", b"validate_dhsd.main()", b""]))
        for titre, args in [
            ("12. surcharge illisible (--dhsd-standard) -> 2 (elle rendait « valide »)",
             ["--path", existant, "--dhsd-standard", existant]),
            ("13. table illisible (--table) -> 2", ["--path", existant, "--table", "T"]),
        ]:
            r = subprocess.run([sys.executable, "-B", pilote, os.path.dirname(SCRIPT)] + args,
                               capture_output=True)
            check(titre, r.returncode == 2 and b"Traceback" not in r.stderr,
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
