#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reecrire un fichier existant exige l'empreinte relevee a sa lecture.

`write_file.py` reecrit un fichier en entier. Entre la lecture et l'ecriture, le
collaborateur peut l'avoir modifie dans xwin : la reecriture effacait son ajout sans un
mot, exit 0 (#816). Desormais, reecrire un fichier existant demande `--expect-sha256`,
l'empreinte du fichier tel qu'il a ete lu (`verify_encoding.py` la rend dans `sha256`) :
s'il a change depuis, refus, rien ecrit, rien sauvegarde. Le controle est obligatoire ;
`--no-freshness-check` y renonce explicitement.

Le cas 1 rejoue la reproduction de l'issue, commande inchangee. Le cas 2 garde la decision
« obligatoire » : sans empreinte, meme un fichier inchange n'est pas reecrit.

Lancer :
    py writing-diva-files/tests/test_controle_fraicheur.py
"""
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SCRIPTS = os.path.join(SKILL, "scripts")
SUFFIXE = ".devkit.bak"

LU = b"Procedure Calculer()\r\n  Valeur = 0\r\nEndP\r\n"
# Ce que le collaborateur ajoute dans xwin pendant que Claude prepare sa reecriture.
AJOUT = b"Procedure Avant_Saisie()\r\n  ; ajoute dans l'editeur\r\nEndP\r\n"
REECRIT = "Procedure Calculer()\r\n  Valeur = 1\r\nEndP\r\n"


def lancer(script, args):
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, script)] + args,
                       capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    err = r.stderr.decode("utf-8", "replace")
    js = None
    for blob in (out, err):
        try:
            js = json.loads(blob)
            break
        except Exception:
            continue
    return r.returncode, js, out + err


def empreinte(octets):
    return hashlib.sha256(octets).hexdigest()


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    tmp = tempfile.mkdtemp(prefix="controle_fraicheur_")
    echecs = []

    def check(titre, cond, detail=""):
        print(("  OK    %s" % titre) if cond else ("  ECHEC %s  %s" % (titre, detail)))
        if not cond:
            echecs.append(titre)

    def poser(nom, octets):
        p = os.path.join(tmp, nom)
        with open(p, "wb") as f:
            f.write(octets)
        return p

    def lire(p):
        return open(p, "rb").read() if os.path.isfile(p) else None

    contenu = poser("reecrit.txt", REECRIT.encode("utf-8"))

    def lire_empreinte(p):
        """Ce que fait Claude au moment de LIRE : relever l'empreinte avec verify_encoding."""
        code, js, _ = lancer("verify_encoding.py", ["--path", p])
        return (js or {}).get("sha256")

    try:
        # --- 1. La situation de #816 : lecture, ajout dans l'editeur, reecriture -----------
        f = poser("ecran.dhsp", LU)
        lue = lire_empreinte(f)
        poser("ecran.dhsp", LU + AJOUT)                       # le collaborateur, dans xwin
        code, js, txt = lancer("write_file.py", ["--path", f, "--content-file", contenu])
        check("1. [#816] la commande de l'issue ne reecrit plus par-dessus l'ajout de l'editeur",
              code == 1 and lire(f) == LU + AJOUT and not os.path.exists(f + SUFFIXE),
              "code=%s %s" % (code, txt[:200]))

        # 1b. Avec l'empreinte relevee a la lecture : le changement est vu, et dit.
        code, js, txt = lancer("write_file.py", ["--path", f, "--content-file", contenu,
                                                 "--expect-sha256", lue or "0" * 64])
        check("1b. avec l'empreinte de la lecture : refus, l'ajout de l'editeur est intact",
              code == 1 and lire(f) == LU + AJOUT and not os.path.exists(f + SUFFIXE)
              and "change depuis sa lecture" in txt, "code=%s %s" % (code, txt[:200]))

        # --- 2. Decision : le controle est obligatoire -----------------------------------
        f = poser("inchange.dhsp", LU)
        code, js, txt = lancer("write_file.py", ["--path", f, "--content-file", contenu])
        check("2. sans empreinte, meme un fichier inchange n'est pas reecrit : exit 1, rien ecrit",
              code == 1 and lire(f) == LU and not os.path.exists(f + SUFFIXE),
              "code=%s %s" % (code, txt[:200]))
        check("2b. le refus dit comment faire : empreinte, outil qui la rend, patch_file, renoncement",
              all(m in txt for m in ("--expect-sha256", "verify_encoding.py", "patch_file.py",
                                     "--no-freshness-check")), txt[:300])
        code, js, txt = lancer("write_file.py", ["--path", f, "--content-file", contenu,
                                                 "--no-backup"])
        check("2c. --no-backup ne dispense pas de l'empreinte : exit 1, rien ecrit",
              code == 1 and lire(f) == LU, "code=%s %s" % (code, txt[:200]))

        # --- 3. L'empreinte juste : la reecriture passe, et rend la suivante ---------------
        f = poser("juste.dhsp", LU)
        lue = lire_empreinte(f)
        code, js, txt = lancer("write_file.py", ["--path", f, "--content-file", contenu,
                                                 "--expect-sha256", lue or "0" * 64])
        ecrit = REECRIT.encode("iso-8859-1")
        check("3. empreinte de la lecture, fichier inchange : reecriture faite, exit 0",
              code == 0 and lire(f) == ecrit, "code=%s %s" % (code, txt[:200]))
        check("3b. la sortie rend l'empreinte du fichier ecrit",
              js is not None and js.get("sha256") == empreinte(ecrit), str(js)[:200])
        code2, js2, txt2 = lancer("write_file.py", ["--path", f, "--content", "; seconde",
                                                    "--expect-sha256",
                                                    (js or {}).get("sha256") or "0" * 64])
        check("3c. cette empreinte enchaine l'ecriture suivante",
              code2 == 0 and lire(f) == b"; seconde\r\n", "code=%s %s" % (code2, txt2[:200]))

        f = poser("majuscules.dhsp", LU)
        code, js, txt = lancer("write_file.py", ["--path", f, "--content-file", contenu,
                                                 "--expect-sha256", empreinte(LU).upper()])
        check("3d. l'empreinte en majuscules (forme de Get-FileHash) est acceptee",
              code == 0 and lire(f) == ecrit, "code=%s %s" % (code, txt[:200]))

        f = poser("espaces.dhsp", LU)
        code, js, txt = lancer("write_file.py", ["--path", f, "--content-file", contenu,
                                                 "--expect-sha256", " %s " % empreinte(LU)])
        check("3e. une empreinte copiee avec des espaces autour est acceptee",
              code == 0 and lire(f) == ecrit, "code=%s %s" % (code, txt[:200]))

        # --- 4. Le renoncement explicite ---------------------------------------------------
        f = poser("sciemment.dhsp", LU)
        code, js, txt = lancer("write_file.py", ["--path", f, "--content-file", contenu,
                                                 "--no-freshness-check"])
        check("4. --no-freshness-check : reecriture faite, ancien contenu sauvegarde",
              code == 0 and lire(f) == ecrit and lire(f + SUFFIXE) == LU,
              "code=%s %s" % (code, txt[:200]))
        code, js, txt = lancer("write_file.py", ["--path", f, "--content-file", contenu,
                                                 "--no-freshness-check",
                                                 "--expect-sha256", empreinte(ecrit)])
        check("4b. garde : les deux options ensemble sont refusees (usage, exit 2)",
              code == 2, "code=%s %s" % (code, txt[:200]))

        # --- 5. Les refus ne touchent a rien ------------------------------------------------
        f = poser("filet.dhsp", LU)
        filet = poser("filet.dhsp" + SUFFIXE, b"SAUVEGARDE PRECEDENTE\r\n")
        code, js, txt = lancer("write_file.py", ["--path", f, "--content-file", contenu,
                                                 "--expect-sha256", empreinte(b"autre chose")])
        check("5. empreinte perimee : refus, la sauvegarde precedente du devkit est intacte",
              code == 1 and lire(f) == LU and lire(filet) == b"SAUVEGARDE PRECEDENTE\r\n",
              "code=%s %s" % (code, txt[:200]))

        f = poser("mal_formee.dhsp", LU)
        code, js, txt = lancer("write_file.py", ["--path", f, "--content-file", contenu,
                                                 "--expect-sha256", "1234"])
        check("5b. garde : empreinte mal formee -> usage (exit 2), rien ecrit",
              code == 2 and lire(f) == LU, "code=%s %s" % (code, txt[:200]))

        disparu = os.path.join(tmp, "supprime.dhsp")
        code, js, txt = lancer("write_file.py", ["--path", disparu, "--content-file", contenu,
                                                 "--expect-sha256", empreinte(LU)])
        check("5c. fichier supprime depuis sa lecture : refus (exit 1), rien cree",
              code == 1 and not os.path.exists(disparu), "code=%s %s" % (code, txt[:200]))

        neuf = os.path.join(tmp, "neuf.dhsp")
        code, js, txt = lancer("write_file.py", ["--path", neuf, "--content-file", contenu])
        check("5d. garde : creer un fichier ne demande aucune empreinte",
              code == 0 and lire(neuf) == ecrit, "code=%s %s" % (code, txt[:200]))

        # --- 6. verify_encoding rend l'empreinte ------------------------------------------
        for nom, octets in (("source.dhsp", LU), ("objet.dhop", b"\x00\x01\x02"),
                            ("vide.dhsp", b"")):
            p = poser(nom, octets)
            code, js, _ = lancer("verify_encoding.py", ["--path", p])
            check("6. verify_encoding rend le `sha256` des octets (%s)" % nom,
                  js is not None and js.get("sha256") == empreinte(octets), str(js)[:200])

        # --- 7. patch_file n'est pas concerne : il relit le fichier au moment d'ecrire -----
        f = poser("patch.dhsp", LU)
        poser("patch.dhsp", LU + AJOUT)                       # l'editeur, apres la lecture
        code, js, txt = lancer("patch_file.py", ["--path", f, "--op", "replace",
                                                 "--anchor", "Valeur = 0",
                                                 "--content", "  Valeur = 1"])
        check("7. garde : un patch par ancre garde l'ajout fait dans l'editeur",
              code == 0 and AJOUT in lire(f) and b"Valeur = 1" in lire(f),
              "code=%s %s" % (code, txt[:200]))

        # --- 8. La page dit le geste, et quand relever l'empreinte -------------------------
        skill = io.open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read()
        ligne = [l for l in skill.splitlines() if l.startswith("| `scripts/write_file.py`")]
        check("8. SKILL.md : la ligne de write_file nomme `--expect-sha256` et `sha256`",
              len(ligne) == 1 and "--expect-sha256" in ligne[0] and "sha256" in ligne[0],
              str(ligne)[:200])
        check("8b. SKILL.md dit de relever l'empreinte au moment de la lecture",
              "au moment de la lecture" in skill)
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
