#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`write_file` et `convert_file` sur un fichier en lecture seule ou cache : refus AVANT la sauvegarde.

Mesure sur l'ancien code : les deux scripts remplacaient la sauvegarde du devkit par l'etat
actuel, puis sortaient sur une trace Python (PermissionError, exit 1) -- la version d'avant la
derniere ecriture etait perdue pour une ecriture qui n'avait pas eu lieu. `move_file` et
`patch_file` refusaient deja avant. Ce que la suite exige, pour chaque script et chaque
attribut : exit 1, pas de trace, un message qui nomme l'attribut, le fichier et l'ancienne
sauvegarde intacts. Temoin : l'apercu de `convert_file` (rien ecrit) reste permis.

Lancer :
    py writing-diva-files/tests/test_ecriture_cible_protegee.py
"""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "scripts"))
WRITE = os.path.join(SCRIPTS, "write_file.py")
CONVERT = os.path.join(SCRIPTS, "convert_file.py")

ACTUEL = b"; contenu actuel\n"            # en LF : convert_file a quelque chose a convertir
ANCIENNE = b"; ANCIENNE SAUVEGARDE DU DEVKIT\r\n"


def lire(p):
    try:
        with open(p, "rb") as f:
            return f.read()
    except OSError:
        return None


def cacher(p, oui=True):
    if os.name != "nt":
        return
    import ctypes
    attrs = ctypes.windll.kernel32.GetFileAttributesW(p)
    ctypes.windll.kernel32.SetFileAttributesW(p, (attrs | 0x02) if oui else (attrs & ~0x02))


def preparer(d, nom, attribut):
    p = os.path.join(d, nom)
    with open(p, "wb") as f:
        f.write(ACTUEL)
    with open(p + ".devkit.bak", "wb") as f:
        f.write(ANCIENNE)
    cacher(p + ".devkit.bak")
    if attribut == "lecture seule":
        os.chmod(p, stat.S_IREAD)
    else:
        cacher(p)
    return p


def liberer(racine):
    for r, _, fs in os.walk(racine):
        for f in fs:
            p = os.path.join(r, f)
            try:
                os.chmod(p, stat.S_IREAD | stat.S_IWRITE)
                cacher(p, False)
            except OSError:
                pass


def lancer(cmd):
    r = subprocess.run([sys.executable, "-B"] + cmd, capture_output=True)
    return (r.returncode, r.stdout.decode("utf-8", "replace"),
            r.stderr.decode("utf-8", "replace"))


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="cible_protegee_")
    echecs = []

    def check(titre, cond, detail=""):
        print(("  OK    " if cond else "  ECHEC ") + titre + ("" if cond else "  " + detail))
        if not cond:
            echecs.append(titre)

    contenu = os.path.join(tmp, "contenu.txt")
    with open(contenu, "w", encoding="utf-8") as f:
        f.write("; nouveau contenu\n")

    attributs = ["lecture seule"] + (["cache"] if os.name == "nt" else [])
    if os.name != "nt":
        print("  SAUTE attribut cache (Windows)")
    try:
        n = 0
        for nom_script, script in (("write_file", WRITE), ("convert_file", CONVERT)):
            for attribut in attributs:
                n += 1
                d = os.path.join(tmp, "c%d" % n)
                os.makedirs(d)
                p = preparer(d, "cible.dhsp", attribut)
                if script == WRITE:
                    cmd = [WRITE, "--path", p, "--content-file", contenu, "--no-freshness-check"]
                else:
                    cmd = [CONVERT, "--path", p]
                code, out, err = lancer(cmd)
                sortie = out + err
                check("%s, fichier %s : refus (exit 1), message clair, pas de trace"
                      % (nom_script, attribut),
                      code == 1 and "Traceback" not in sortie and attribut in sortie,
                      "exit=%d %s" % (code, sortie[-300:]))
                check("%s, fichier %s : fichier et ancienne sauvegarde intacts"
                      % (nom_script, attribut),
                      lire(p) == ACTUEL and lire(p + ".devkit.bak") == ANCIENNE,
                      "fichier=%r bak=%r" % (lire(p), (lire(p + ".devkit.bak") or b"")[:40]))
                if script == CONVERT:
                    try:
                        js = json.loads(out)
                    except ValueError:
                        js = None
                    check("convert_file, fichier %s : le refus sort en JSON" % attribut,
                          js is not None and js.get("converted") is False
                          and js.get("verified") is False, out[:200])

        # Sauvegarde precedente en lecture seule : convert_file ne peut pas la remplacer ; refus
        # en JSON, plus de trace Python.
        d = os.path.join(tmp, "bak_ro")
        os.makedirs(d)
        p = os.path.join(d, "cible.dhsp")
        with open(p, "wb") as f:
            f.write(ACTUEL)
        with open(p + ".devkit.bak", "wb") as f:
            f.write(ANCIENNE)
        os.chmod(p + ".devkit.bak", stat.S_IREAD)
        code, out, err = lancer([CONVERT, "--path", p])
        try:
            js = json.loads(out)
        except ValueError:
            js = None
        check("convert_file, sauvegarde precedente en lecture seule : refus en JSON, fichier intact",
              code == 1 and "Traceback" not in err and js is not None
              and js.get("converted") is False and lire(p) == ACTUEL,
              "exit=%d %s" % (code, (out + err)[-300:]))

        # Temoin : l'apercu n'ecrit rien, il n'a pas a etre refuse.
        d = os.path.join(tmp, "apercu")
        os.makedirs(d)
        p = preparer(d, "cible.dhsp", "lecture seule")
        code, out, err = lancer([CONVERT, "--path", p, "--apercu"])
        check("temoin : convert_file --apercu sur un fichier en lecture seule reste permis",
              code == 0 and lire(p) == ACTUEL, "exit=%d %s" % (code, (out + err)[-200:]))
    finally:
        liberer(tmp)
        shutil.rmtree(tmp, ignore_errors=True)

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
