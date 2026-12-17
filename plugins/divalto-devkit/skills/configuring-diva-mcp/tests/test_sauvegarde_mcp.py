#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`write_credentials.py` : la sortie dit quel fichier permet le retour arriere.

Le `.mcp.json.bak` n'est cree que s'il n'existe pas encore, et un `.bak` present n'est jamais
touche. Mesure sur l'ancien script : quand un `.bak` existait deja (celui de la premiere
configuration, ou une copie faite a la main), la sortie le rendait quand meme dans `backup`, et la
page le presentait comme le retour arriere -- or il ne porte pas l'etat d'avant cet appel, qui
n'est sauvegarde nulle part. Le champ `backup` ne nomme plus que la copie faite par l'appel ; un
`.bak` qui existait deja sort dans `backup_preexistant`.

Lancer :
    py configuring-diva-mcp/tests/test_sauvegarde_mcp.py
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SCRIPT = os.path.join(SKILL, "scripts", "write_credentials.py")

MODELE = json.dumps({"diva-mcp": {"type": "http", "url": "https://exemple.invalid/mcp"}},
                    indent=2) + "\n"
MANUELLE = "COPIE FAITE A LA MAIN PAR LE COLLABORATEUR\n"
CLE_1, CLE_2 = "PREMIERECLEDETEST1234", "SECONDECLEDETEST56789"


def configurer(mcp, cle):
    r = subprocess.run([sys.executable, "-B", SCRIPT, "--mcp-path", mcp, "--site", "SITE",
                        "--env", "TEST", "--apikey-stdin"], input=cle.encode("utf-8"),
                       capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    try:
        js = json.loads(out)
    except ValueError:
        js = None
    return r.returncode, js


def lire(p):
    try:
        return io.open(p, encoding="utf-8").read()
    except OSError:
        return None


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="mcp_sauvegarde_")
    echecs = []

    def check(titre, cond, detail=""):
        print(("  OK    " if cond else "  ECHEC ") + titre + ("" if cond else "  " + detail))
        if not cond:
            echecs.append(titre)

    try:
        # --- 1. premiere configuration : la sauvegarde est creee, et nommee ------------------
        d = os.path.join(tmp, "premiere")
        os.makedirs(d)
        mcp = os.path.join(d, ".mcp.json")
        io.open(mcp, "w", encoding="utf-8").write(MODELE)
        bak = mcp + ".bak"
        code, js = configurer(mcp, CLE_1)
        check("1. premiere configuration : `backup` nomme la copie creee, qui porte le modele",
              code == 0 and js is not None and js.get("backup") == bak
              and json.loads(lire(bak) or "{}") == json.loads(MODELE)
              and js.get("backup_preexistant") is None, str(js)[:200])

        # --- 2. rotation : le .bak n'est pas touche, et n'est plus annonce comme `backup` -----
        code, js = configurer(mcp, CLE_2)
        check("2. rotation : le .bak garde le modele, l'ancienne cle n'est recopiee nulle part",
              code == 0 and json.loads(lire(bak) or "{}") == json.loads(MODELE)
              and CLE_1 not in (lire(bak) or ""), "bak=%r" % (lire(bak) or "")[:80])
        check("2b. rotation : `backup` vaut null, le .bak sort en `backup_preexistant`",
              js is not None and js.get("backup") is None
              and js.get("backup_preexistant") == bak, str(js)[:200])

        # --- 3. copie faite a la main : intacte, et pas prise pour une sauvegarde de l'appel --
        d = os.path.join(tmp, "manuelle")
        os.makedirs(d)
        mcp = os.path.join(d, ".mcp.json")
        io.open(mcp, "w", encoding="utf-8").write(MODELE)
        bak = mcp + ".bak"
        io.open(bak, "w", encoding="utf-8").write(MANUELLE)
        code, js = configurer(mcp, CLE_1)
        check("3. copie manuelle intacte, rendue en `backup_preexistant`, `backup` null",
              code == 0 and lire(bak) == MANUELLE and js is not None
              and js.get("backup") is None and js.get("backup_preexistant") == bak,
              str(js)[:200])

        # --- 4. la page dit la meme chose que la sortie --------------------------------------
        page = lire(os.path.join(SKILL, "SKILL.md")) or ""
        check("4. SKILL.md (CHECKPOINT 3) distingue `backup` et `backup_preexistant`",
              "backup_preexistant" in page and "Mentionner le chemin du `.bak`" not in page,
              "%d caracteres lus" % len(page))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
