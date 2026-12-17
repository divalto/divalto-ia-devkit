"""Un 0x85 dans un fichier implicite ou de configuration ne cree ni entree, ni ecart, ni perte.

Les scripts decoupaient ces fichiers par str.splitlines(), qui coupe aussi sur l'octet 0x85 (une
ellipse saisie sous Windows). Mesure : la suite d'un commentaire du fichier implicite devenait une
entree fantome (et une erreur de coherence), les numeros de ligne suivants etaient decales, un alias
de divaltopath.cfg et un serveur entier de divaltoserver.cfg disparaissaient. Chaque cas compare le
resultat sur un fichier portant l'octet a celui de son temoin, ou l'octet est remplace par `x` (#746).

Lancer :
    py understanding-integrator-workspace/tests/test_decoupage_lignes.py
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "scripts"))
sys.path.insert(0, SCRIPTS)
_spec = importlib.util.spec_from_file_location("_resolver", os.path.join(SCRIPTS, "_resolver.py"))
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)

IMPLICITE = b"; zz implicite de test\r\n; zz chemins{E} du client\r\n/specifs/zz/sources/\r\n/divalto/sources/\r\n"
CHEMINS = (b"<NAME>zzspec<PATH>C:\\zz\\Specs{E} v2<MULTIBASE>0<SHARENAME>\r\n"
           b"<NAME>zzstd<PATH>C:\\zz\\std<MULTIBASE>0<SHARENAME>\r\n")
SERVEURS = (b"<NAME>ZZSRV<ADDRESS>zzhost<SQLPATH>zzhost\\zzinst<COMMENT>serveur de recette{E} a migrer"
            b"<TYPE>1<OS>W<PORT>1433\r\n")


def cli(script, args, rep):
    r = subprocess.run([sys.executable, "-B", os.path.join(SCRIPTS, script)] + args, capture_output=True,
                       cwd=rep)
    texte = (r.stdout + r.stderr).decode("utf-8", "replace")
    for forme in (rep, rep.replace("\\", "\\\\"), rep.replace("\\", "/")):
        texte = texte.replace(forme, "<REP>")
    return r.returncode, texte.replace("\\u0085", "x").replace("\x85", "x")


def lectures(rep, e):
    os.makedirs(os.path.join(rep, "ws"))
    impl = os.path.join(rep, "zzimpl.txt")
    for nom, gabarit in (("zzimpl.txt", IMPLICITE), ("divaltopath.cfg", CHEMINS), ("divaltoserver.cfg", SERVEURS)):
        with open(os.path.join(rep, nom), "wb") as fh:
            fh.write(gabarit.replace(b"{E}", e))
    ok = "--confirmed-by-user"

    def neutre(objet):
        return repr(objet).replace("\\x85", "x").replace(rep.replace("\\", "\\\\"), "<REP>")

    return {
        "parse_implicit": cli("parse_implicit.py", ["--path", impl, ok], rep),
        "find_canonical_file": cli("find_canonical_file.py", ["--implicit", impl, "--file", "zz.dhsp", ok], rep),
        "check_workspace_coherence": cli("check_workspace_coherence.py",
                                         ["--workspace", os.path.join(rep, "ws"), "--implicit", impl, ok], rep),
        "divaltopath.cfg": neutre(R.parse_divaltopath_cfg(Path(rep, "divaltopath.cfg"))),
        "divaltoserver.cfg": neutre(R.parse_divaltoserver_cfg(Path(rep, "divaltoserver.cfg"))),
    }


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="uiw_decoupe_")
    try:
        nel = lectures(os.path.join(tmp, "a"), b"\x85")
        temoin = lectures(os.path.join(tmp, "b"), b"x")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    echecs = 0
    attendus = {"parse_implicit": "/specifs/zz/sources/", "find_canonical_file": '"line": 3',
                "check_workspace_coherence": '"line": 3',
                "divaltopath.cfg": "zzspec", "divaltoserver.cfg": "ZZSRV"}
    for cle, attendu in attendus.items():
        ok = nel[cle] == temoin[cle] and attendu in str(temoin[cle])
        print(("  OK    " if ok else "  ECHEC ") + "#746 -- %s : meme resultat avec et sans 0x85" % cle)
        if not ok:
            echecs += 1
            print("         temoin %s\n         0x85   %s" % (str(temoin[cle])[:300], str(nel[cle])[:300]))
    print("")
    print("BILAN : tous les cas passent" if not echecs else "BILAN : %d cas en echec" % echecs)
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
