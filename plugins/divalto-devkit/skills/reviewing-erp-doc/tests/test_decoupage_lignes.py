"""_dhsf_parser.py : un 0x85 dans un texte de masque ne decale pas la ligne d'un zoom.

Le lecteur de masque decoupait le fichier par str.splitlines(), qui coupe aussi sur l'octet 0x85
(une ellipse saisie sous Windows) : la ligne rapportee pour chaque zoom qui suit etait decalee
d'une unite. Le cas compare le resultat sur un masque portant l'octet a celui de son temoin, ou
l'octet est remplace par `x` (#746).

Lancer :
    py reviewing-erp-doc/tests/test_decoupage_lignes.py
"""
import importlib.util
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "scripts"))
sys.path.insert(0, SCRIPTS)
_spec = importlib.util.spec_from_file_location("_dhsf_parser", os.path.join(SCRIPTS, "_dhsf_parser.py"))
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)

MASQUE = (b"[page]\r\n[texte]\r\ntexte=\"Recherche{E}\"\r\n[/texte]\r\n[champ]\r\nnom=ZzCod\r\n"
          b"[touches]\r\nf8=9053\r\n[/touches]\r\n[/champ]\r\n")


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="rev_decoupe_")
    try:
        res = {}
        for tag, e in (("nel", b"\x85"), ("temoin", b"x")):
            p = os.path.join(tmp, "zz_%s.dhsf" % tag)
            with open(p, "wb") as fh:
                fh.write(MASQUE.replace(b"{E}", e))
            res[tag] = repr(P.parse_dhsf_zooms(Path(p))).replace("zz_%s" % tag, "zz").replace("\\x85", "x")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ok = res["nel"] == res["temoin"] and "9053" in res["temoin"]
    print(("  OK    " if ok else "  ECHEC ") + "#746 -- la ligne du zoom ne bouge pas avec un 0x85 au-dessus")
    if not ok:
        print("         temoin %s\n         0x85   %s" % (res["temoin"][:300], res["nel"][:300]))
    print("")
    print("BILAN : tous les cas passent" if ok else "BILAN : 1 cas en echec")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
