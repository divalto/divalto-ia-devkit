"""_sources_parser.py : un 0x85 dans un commentaire ne tronque ni ne decale la documentation lue.

Le lecteur de sources decoupait le fichier par str.splitlines(), qui coupe aussi sur l'octet 0x85
(une ellipse saisie sous Windows dans un commentaire) : la description d'une fonction tirait sur
une ligne coupee en deux et sortait vide, sa ligne source etait decalee, et la description d'en-tete
du module etait tronquee. Les cas comparent le resultat sur un source portant l'octet a celui de son
temoin, ou l'octet est remplace par `x` (#746).

Lancer :
    py documenting-erp/tests/test_decoupage_lignes.py
"""
import importlib.util
import json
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

SOURCE = (b";* zz Module de controle{E} de l'entite ZZ\r\n;*\r\nModule \"zz.dhop\"\r\n\r\n"
          b";* Controle de l'entite ZZ\r\n;* verifie le code{E} puis le libelle\r\n"
          b"Public Function Int Check_ZZ(1 Rs RecordSql)\r\nEndFunction\r\n")


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="doc_decoupe_")
    res = {}
    try:
        for tag, e in (("nel", b"\x85"), ("temoin", b"x")):
            p = os.path.join(tmp, "zz_%s.dhsp" % tag)
            with open(p, "wb") as fh:
                fh.write(SOURCE.replace(b"{E}", e))
            doc = json.dumps(SP.extract_procedure_docstrings(p, "ZZ"), ensure_ascii=True, sort_keys=True)
            entete = SP.parse_dhsp_module(p).get("header_description")
            res[tag] = (doc.replace("\\u0085", "x").replace("zz_%s" % tag, "zz"),
                        repr(entete).replace("\\x85", "x"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    echecs = 0
    for k, titre, attendu in ((0, "la description et la ligne d'une fonction", "puis le libelle"),
                              (1, "la description d'en-tete du module", "de l'entite ZZ")):
        ok = res["nel"][k] == res["temoin"][k] and attendu in res["temoin"][k]
        print(("  OK    " if ok else "  ECHEC ") + "#746 -- %s : identiques avec et sans 0x85" % titre)
        if not ok:
            echecs += 1
            print("         temoin %s\n         0x85   %s" % (res["temoin"][k][:300], res["nel"][k][:300]))
    print("")
    print("BILAN : tous les cas passent" if not echecs else "BILAN : %d cas en echec" % echecs)
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
