"""cleanup_communs_from_subproject.py : une copie `<fichier>.bak` faite a la main n'est jamais touchee.

Mesure sur l'ancien script : il posait sa sauvegarde sous `<fichier>.dhps.bak`, a place unique, et
ecrasait sans rien dire la copie que le collaborateur avait faite sous ce nom. La sauvegarde du
devkit s'appelle desormais `<fichier>.devkit.bak` (meme regle que writing-diva-files), cachee sous
Windows et glissante. Le cas 2 relance le script sur le meme fichier : Windows refuse de reecrire
un fichier cache, l'ancienne sauvegarde doit etre retiree avant. Le cas 3 : un .dhps en lecture
seule est refuse avant la sauvegarde, sans trace Python.

Lancer :
    py managing-diva-projects/tests/test_sauvegarde_projet.py
"""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.abspath(os.path.join(HERE, "..", "scripts", "cleanup_communs_from_subproject.py"))
PROJET = (b"xwin-sprojet       2.0\r\n[general]\r\nutil=\"XX\"\r\n[communs]\r\n[fichiers]\r\n"
          b"fic=\"zz_un.dhsp\",\" \"\r\nfic=\"zz_deux.dhsd\",\" \"\r\nfic=\"zz_trois.dhsp\",\" \"\r\n"
          b"[includes]\r\n[autres]\r\n")
MANUELLE = b"; COPIE FAITE A LA MAIN PAR LE COLLABORATEUR\r\n"
ANCIENNE = b"; ANCIENNE SAUVEGARDE DU DEVKIT\r\n"


def lire(p):
    try:
        with open(p, "rb") as f:
            return f.read()
    except OSError:
        return None


def lancer(p, retirer):
    r = subprocess.run([sys.executable, "-B", SCRIPT, "--path", p, "--remove", retirer],
                       capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    try:
        js = json.loads(out[out.index("{"):]) if "{" in out else None
    except ValueError:
        js = None
    return r.returncode, js, r.stderr.decode("utf-8", "replace")


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="sprojet_sauvegarde_")
    echecs = []

    def check(titre, cond, detail=""):
        print(("  OK    " if cond else "  ECHEC ") + titre + ("" if cond else "  " + detail))
        if not cond:
            echecs.append(titre)

    try:
        p = os.path.join(tmp, "zzessai.dhps")
        with open(p, "wb") as fh:
            fh.write(PROJET)
        manuelle = p + ".bak"
        with open(manuelle, "wb") as fh:
            fh.write(MANUELLE)
        devkit = p + ".devkit.bak"

        # --- 1. premiere ecriture, une copie .bak manuelle presente -----------------------------
        code, js, err = lancer(p, "zz_deux.dhsd")
        check("1. retrait accepte (exit 0)", code == 0, "exit=%d %s" % (code, err[:200]))
        check("1b. la copie .bak faite a la main est intacte", lire(manuelle) == MANUELLE,
              "bak=%r" % (lire(manuelle) or b"")[:50])
        check("1c. la sauvegarde du devkit porte le projet d'avant", lire(devkit) == PROJET,
              "devkit=%r" % (lire(devkit) or b"")[:50])
        check("1d. le JSON la nomme, et dit qu'elle ne remplace rien",
              js is not None and js.get("backup") == devkit and js.get("backup_replaced") is False,
              str(js)[:200])
        etat_1 = lire(p)

        # --- 2. seconde ecriture sur le meme fichier : la sauvegarde (cachee) est remplacee ------
        code, js, err = lancer(p, "zz_trois.dhsp")
        check("2. seconde ecriture acceptee (exit 0)", code == 0, "exit=%d %s" % (code, err[:200]))
        check("2b. la sauvegarde porte l'etat d'avant cette ecriture, et le JSON le dit",
              lire(devkit) == etat_1 and js is not None and js.get("backup_replaced") is True,
              "devkit=%r js=%s" % ((lire(devkit) or b"")[:50], str(js)[:150]))
        check("2c. la copie manuelle est toujours intacte", lire(manuelle) == MANUELLE)

        # --- 3. .dhps en lecture seule : refus avant la sauvegarde -------------------------------
        q = os.path.join(tmp, "zzlecture.dhps")
        with open(q, "wb") as fh:
            fh.write(PROJET)
        with open(q + ".devkit.bak", "wb") as fh:
            fh.write(ANCIENNE)
        os.chmod(q, stat.S_IREAD)
        code, js, err = lancer(q, "zz_deux.dhsd")
        os.chmod(q, stat.S_IREAD | stat.S_IWRITE)
        check("3. lecture seule : refus, fichier et sauvegarde precedente intacts, pas de trace",
              code != 0 and lire(q) == PROJET and lire(q + ".devkit.bak") == ANCIENNE
              and "Traceback" not in err and "lecture seule" in err,
              "exit=%d devkit=%r %s" % (code, (lire(q + ".devkit.bak") or b"")[:40], err[-200:]))
    finally:
        for r, _, fs in os.walk(tmp):
            for f in fs:
                try:
                    os.chmod(os.path.join(r, f), stat.S_IREAD | stat.S_IWRITE)
                except OSError:
                    pass
        shutil.rmtree(tmp, ignore_errors=True)

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
