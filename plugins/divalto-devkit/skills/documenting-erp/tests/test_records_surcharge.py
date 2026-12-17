"""_sources_parser.py : les records declares et la surcharge (`OverWrittenBy`) d'un source, sous toutes leurs formes.

`records_declared` attendait deux mots sans point apres `Record` : 2 records lus pour les 76 199 declarations
des .dhsp du standard X.13, ou le fichier (`gtfdd.dhsd`, `gtrsart.dhoq`) vient en premier, entre guillemets
ou non. `overwrittenby` ne lisait que la casse `OverWrittenBy` suivie d'un espace : 3 613 des 4 195 surcharges
declarees des .dhsp, et aucune des 267 d'un `<DictionarySql ... OverWrittenBy="...">` de .dhsq.

Lancer :
    py documenting-erp/tests/test_records_surcharge.py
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

DHSP = (b";* zz Module de controle de l'entite ZZ\r\n"
        b"overwrittenby 'zzu.dhop'\r\n"
        b";OverWrittenBy \"zzcommente.dhop\"\r\n"
        b";Record zzcommente.dhsd ZZC zzc\r\n"
        b"Record zz.dhsd ZZA zza\r\n"
        b"public record \"zz.dhsd \"\tZZB\r\n"
        b"Public Record KeepDataNames 'zz.dhsd' ZZC zzc\r\n"
        b"Shared RECORDSQL \"zzrs.dhoq\" ZzVue zzvue ; commentaire\r\n")
DHSQ = (b"<DictionarySql DefaultDictionary=ZZ.dhsd DataBase=COMMUN OverWrittenBy=\"zzrsu.dhoq\">\r\n"
        b"</DictionarySql>\r\n")
ATTENDU = {
    "dhsp": (["zz.dhsd:ZZA", "zz.dhsd:ZZB", "zz.dhsd:ZZC", "zzrs.dhoq:ZzVue"], ["zzu.dhop"]),
    "dhsq": ([], ["zzrsu.dhoq"]),
}


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="doc_records_")
    vu = {}
    try:
        for ext, contenu in (("dhsp", DHSP), ("dhsq", DHSQ)):
            p = os.path.join(tmp, "zz." + ext)
            with open(p, "wb") as fh:
                fh.write(contenu)
            info = SP.parse_dhsp_module(p)
            vu[ext] = (info["records_declared"], info["overwrittenby"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ok = vu == ATTENDU
    print(("  OK    " if ok else "  ECHEC ") + "Record / RecordSql (fichier en tete, guillemets ou non, KeepDataNames) et "
          "OverWrittenBy (casse libre, forme `=` d'un .dhsq) lus ; une ligne commentee ne compte pas")
    if not ok:
        print("         attendu %s\n         lu      %s" % (ATTENDU, vu))
    print("")
    print("BILAN : tous les cas passent" if ok else "BILAN : 1 cas en echec")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
