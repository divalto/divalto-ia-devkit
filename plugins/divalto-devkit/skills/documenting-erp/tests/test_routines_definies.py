"""_sources_parser.py : les routines qu'un source definit, sous toutes leurs formes.

`parse_dhsp_module` ne lisait que `[Public] Function <type> Nom(` : une `Procedure` (sans type de retour),
une routine sans parentheses ou suivie d'un commentaire, et le mot-cle hors de la casse `Function` /
`Procedure` lui echappaient -- 49 528 definitions lues sur les 137 991 des .dhsp du standard X.13, et
`procedures_public` (qui nourrit le score de criticite d'extract_narrative) en manquait autant.

Lancer :
    py documenting-erp/tests/test_routines_definies.py
"""
import importlib.util
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "scripts"))
sys.path.insert(0, SCRIPTS)
_spec = importlib.util.spec_from_file_location("_sources_parser", os.path.join(SCRIPTS, "_sources_parser.py"))
SP = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(SP)

SOURCE = (b";* zz Module de controle de l'entite ZZ\r\n"
          b"Module \"zz.dhop\"\r\n"
          b";Public Procedure ZzCommentee\r\n"
          b"Public Procedure ZzUn(1 X Int)\r\n"
          b"EndProcedure\r\n"
          b"public procedure ZzDeux\r\n"
          b"EndP\r\n"
          b"Procedure ZzTrois ; sans Public\r\n"
          b"EndP\r\n"
          b"Public Function Int ZzF1(1 X Int)\r\n"
          b"EndFunction\r\n"
          b"public function Char ZzF2\r\n"
          b"EndF\r\n"
          b"Function Int ZzF3 ; sans Public\r\n"
          b"EndF\r\n")
ATTENDU = (6, ["ZzDeux", "ZzF1", "ZzF2", "ZzUn"])


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="doc_routines_")
    try:
        p = os.path.join(tmp, "zz.dhsp")
        with open(p, "wb") as fh:
            fh.write(SOURCE)
        info = SP.parse_dhsp_module(p)
        vu = (info["procedures_count"], info["procedures_public"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ok = vu == ATTENDU
    print(("  OK    " if ok else "  ECHEC ") + "Procedure et Function, avec ou sans parentheses, suivies ou non d'un "
          "commentaire, en casse libre : toutes comptees, les publiques listees ; une ligne commentee et "
          "EndProcedure ne comptent pas")
    if not ok:
        print("         attendu %s\n         lu      %s" % (ATTENDU, vu))
    print("")
    print("BILAN : tous les cas passent" if ok else "BILAN : 1 cas en echec")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
