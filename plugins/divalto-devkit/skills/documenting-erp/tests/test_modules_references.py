"""_sources_parser.py : les modules qu'un source declare, quelle que soit la forme de la declaration.

« Tous les caracteres en minuscule sont traduits en caracteres majuscules par le compilateur » (Manuel de
reference Diva, « Alphabet ») ; le standard X.13 ecrit `Module` en casse libre (11 % des declarations des
.dhsp autrement que `Module`), entre guillemets doubles, simples ou sans guillemets, parfois avec un
espace avant le guillemet fermant. `modules_referenced` ne lisait que `Module` entre guillemets : un
module declare autrement manquait a la liste, et un nom suivi d'un espace y entrait avec l'espace.

Lancer :
    py documenting-erp/tests/test_modules_references.py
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
          b";Module \"zzcommente.dhop\"\r\n"
          b"Module \"zza.dhop\"\r\n"
          b"module 'zzb.dhop'\r\n"
          b"MODULE zzc.dhop ; commentaire\r\n"
          b"Module\t\"zzd.dhop \"\r\n"
          b"Include \"zz.dhsp\"\r\n"
          b"Public Function Int Check_ZZ(1 Rs RecordSql)\r\nEndFunction\r\n")
ATTENDU = ["zza.dhop", "zzb.dhop", "zzc.dhop", "zzd.dhop"]


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="doc_modules_")
    try:
        p = os.path.join(tmp, "zz.dhsp")
        with open(p, "wb") as fh:
            fh.write(SOURCE)
        vu = SP.parse_dhsp_module(p)["modules_referenced"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ok = vu == ATTENDU
    print(("  OK    " if ok else "  ECHEC ") + "Module en casse libre, entre guillemets doubles, simples ou sans "
          "guillemets, nom rendu sans espace ; une ligne commentee et un Include ne comptent pas")
    if not ok:
        print("         attendu %s\n         lu      %s" % (ATTENDU, vu))
    print("")
    print("BILAN : tous les cas passent" if ok else "BILAN : 1 cas en echec")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
