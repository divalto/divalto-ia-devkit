"""validate_mchk.py : un 0x85 dans un commentaire ne change ni les constats ni leurs lignes.

Le validateur decoupait le source par str.splitlines(), qui coupe aussi sur l'octet 0x85 -- une
ellipse saisie sous Windows dans un commentaire. La suite du commentaire passait alors pour du
code : un `OverWrittenBy` commente faisait taire MCHK04, un appel commente devenait un appel non
juge, et les numeros de ligne qui suivent etaient decales (MCHK10). Chaque cas compare le rapport
d'un source portant l'octet a celui de son temoin, ou l'octet est remplace par `x` (#746).

Lancer :
    py generating-objet-metier/tests/test_decoupage_lignes.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
VAL = os.path.abspath(os.path.join(HERE, "..", "scripts", "validate_mchk.py"))
DICO = ["; Dictionnaire fictif de l'entite OKK", "[TABLE]", "Nom=OKK,Entite OKK", "Taille=120,0",
        "CE=Bloque,0", "[CHAMPS]", "Nom=OKK_ID,1,20,1,1,1,0,0", "Nom=Bloque,61,1,1,1,1,0,0",
        "Nom=Ce1,90,4,1,1,1,0,0", "Nom=Dos,74,4,1,1,1,0,0", "[/CHAMPS]", "[INDEX]",
        "Nom=IdxOKK_ID,Ce1,Dos,OKK_ID", "[/INDEX]", "[/TABLE]"]
CAS = {
    "MCHK04 (OverWrittenBy commente)": (
        ['Record "zz.dhsd" OKK OKK', ';* zz voir{E} OverWrittenBy "zzu.dhop"', "Procedure ZzInit",
         "\tOKK.Bloque = '9'", "EndProcedure"], False),
    "appel commente (non juge)": (
        ['OverWrittenBy "zzu.dhop"', 'Record "zz.dhsd" OKK OKK', "Procedure ZzInit",
         ";* zz ancien appel{E} A5_GererErreurCheck(NumErr)", "\tOKK.Bloque = '9'", "EndProcedure"], False),
    "MCHK10 (ligne du constat)": (
        ['OverWrittenBy "zzu.dhop"', 'Record "zz.dhsd" OKK OKK', ";* zz revoir{E} avec le client",
         "Procedure ZzInit", "\tOKK.Bloque = '9'", "EndProcedure"], True),
}


def rapport(lignes, avec_dico):
    tmp = tempfile.mkdtemp(prefix="mchk_decoupe_")
    try:
        p = os.path.join(tmp, "zzmchk.dhsp")
        with open(p, "wb") as fh:
            fh.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))
        args = [sys.executable, "-B", VAL, "--path", p]
        if avec_dico:
            d = os.path.join(tmp, "zz.dhsd")
            with open(d, "wb") as fh:
                fh.write(("\r\n".join(DICO) + "\r\n").encode("iso-8859-1"))
            args += ["--dhsd", d, "--table", "OKK"]
        r = subprocess.run(args, capture_output=True)
        return r.returncode, json.loads(r.stdout.decode("utf-8", "replace").replace("\x85", "x"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for nom, (gabarit, avec_dico) in CAS.items():
        nel = rapport([l.replace("{E}", "\x85") for l in gabarit], avec_dico)
        temoin = rapport([l.replace("{E}", "x") for l in gabarit], avec_dico)
        ok = nel == temoin
        print(("  OK    " if ok else "  ECHEC ") + "#746 -- " + nom + " : meme rapport avec et sans 0x85")
        if not ok:
            echecs.append(nom)
            print("         temoin %s" % json.dumps(temoin, ensure_ascii=True)[:300])
            print("         0x85   %s" % json.dumps(nel, ensure_ascii=True)[:300])
    temoin04 = rapport([l.replace("{E}", "x") for l in CAS["MCHK04 (OverWrittenBy commente)"][0]], False)
    ok = any(c.get("rule") == "MCHK04" for c in temoin04[1].get("checks") or [])
    print(("  OK    " if ok else "  ECHEC ") + "temoin : le source sans OverWrittenBy leve bien MCHK04")
    if not ok:
        echecs.append("temoin MCHK04")
    print("")
    if echecs:
        print("BILAN : %d cas en echec" % len(echecs))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
