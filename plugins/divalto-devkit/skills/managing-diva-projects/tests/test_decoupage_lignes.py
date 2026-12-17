"""cleanup_communs_from_subproject.py : un 0x85 dans un libelle survit a la reecriture du projet.

Le script decoupait le sous-projet par str.splitlines(), qui coupe aussi sur l'octet 0x85 (une
ellipse saisie sous Windows) : a la reecriture, l'octet etait remplace par un saut de ligne, et la
ligne coupee en deux. Le cas compare le sous-projet reecrit a partir d'un fichier portant l'octet a
celui de son temoin, ou l'octet est remplace par `x` (#746).

Lancer :
    py managing-diva-projects/tests/test_decoupage_lignes.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.abspath(os.path.join(HERE, "..", "scripts", "cleanup_communs_from_subproject.py"))
PROJET = (b"xwin-sprojet       2.0\r\n[general]\r\nutil=\"XX\"\r\n[communs]\r\n[fichiers]\r\n"
          b"fic=\"zz_un.dhsp\",\"libelle{E} suite\"\r\nfic=\"zz_deux.dhsp\",\" \"\r\n[includes]\r\n[autres]\r\n")


def produire(rep, e):
    os.makedirs(rep)
    p = os.path.join(rep, "zzessai.dhps")
    with open(p, "wb") as fh:
        fh.write(PROJET.replace(b"{E}", e))
    r = subprocess.run([sys.executable, "-B", SCRIPT, "--path", p, "--remove", "zz_deux.dhsp"],
                       capture_output=True, cwd=rep)
    return r.returncode, open(p, "rb").read()


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="sprojet_decoupe_")
    try:
        code_n, nel = produire(os.path.join(tmp, "nel"), b"\x85")
        code_t, temoin = produire(os.path.join(tmp, "temoin"), b"x")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ok = ((code_n, nel.replace(b"\x85", b"x")) == (code_t, temoin) and b"zz_deux" not in temoin
          and b"\x85" in nel)
    print(("  OK    " if ok else "  ECHEC ") + "#746 -- l'octet 0x85 d'un libelle est conserve, la ligne entiere")
    if not ok:
        print("         temoin %r\n         0x85   %r" % (temoin[:300], nel[:300]))
    print("")
    print("BILAN : tous les cas passent" if ok else "BILAN : 1 cas en echec")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
