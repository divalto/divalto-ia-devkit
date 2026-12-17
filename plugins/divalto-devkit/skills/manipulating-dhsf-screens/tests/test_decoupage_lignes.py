"""dhsf_add_fk.py : un 0x85 dans un commentaire du masque ne fait pas manquer les injections.

Le script decoupait le masque par str.splitlines(keepends=True), qui coupe aussi sur l'octet 0x85
(une ellipse saisie sous Windows dans un commentaire) : ce qui suivait l'octet passait pour une
autre ligne, et un `[touches]` y etait pris pour un en-tete -- le bloc du champ etait coupe et
aucune des injections n'etait faite. Le cas compare le masque produit a partir d'un masque portant
l'octet a celui de son temoin, ou l'octet est remplace par `x` (#746).

Lancer :
    py manipulating-dhsf-screens/tests/test_decoupage_lignes.py
"""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
SCRIPT = os.path.join(SKILL, "scripts", "dhsf_add_fk.py")
GABARIT = os.path.join(SKILL, "templates", "template_simple.dhsf")
REPERE = b";-- ADAPTER : donnee=vue,champ,alias"


def produire(rep, commentaire):
    os.makedirs(rep)
    p = os.path.join(rep, "zzmasque.dhsf")
    source = open(GABARIT, "rb").read()
    assert source.count(REPERE) == 1, "gabarit sans son commentaire repere"
    with open(p, "wb") as fh:
        fh.write(source.replace(REPERE, commentaire, 1))
    r = subprocess.run([sys.executable, "-B", SCRIPT, "--path", p, "--rsql", "ZzSQL", "--src-table", "Zz",
                        "--fk", "champ:T013:9053", "--no-backup"], capture_output=True)
    return r.returncode, open(p, "rb").read()


def cas1():
    """#746 : les injections sont faites malgre un 0x85 en commentaire, et l'octet est conserve."""
    tmp = tempfile.mkdtemp(prefix="dhsf_decoupe_")
    try:
        code_n, nel = produire(os.path.join(tmp, "nel"), b";-- zz voir\x85[touches]")
        code_t, temoin = produire(os.path.join(tmp, "temoin"), b";-- zz voirx[touches]")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ok = (code_n, nel.replace(b"\x85", b"x")) == (code_t, temoin) and b"9053" in temoin and b"\x85" in nel
    return ok, "codes %s / %s, octets 0x85 conserves : %d" % (code_t, code_n, nel.count(b"\x85"))


OBJET = (b"Public Procedure Get_ZZ_FieldProperties(FieldName, FieldIsMandatory, FieldIsKey)\r\nBeginP\r\n"
         b"Switch FieldName\r\nCase 'ZZCOD'\r\n  FieldIsMandatory = true\r\n; ancien{E} Case 'ZZLIB'\r\n"
         b"  FieldIsKey = true\r\nEndSwitch\r\nEndP\r\n")


def cas2():
    """#746 : audit_champs_obligatoires.py -- la suite d'un commentaire portant 0x85 ne change pas
    le `case` courant (elle faisait passer ZZLIB pour la cle)."""
    spec = importlib.util.spec_from_file_location("_audit_oblig",
                                                  os.path.join(SKILL, "scripts", "audit_champs_obligatoires.py"))
    a = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(a)
    tmp = tempfile.mkdtemp(prefix="dhsf_oblig_")
    res = {}
    try:
        for tag, e in (("nel", b"\x85"), ("temoin", b"x")):
            p = os.path.join(tmp, "zztmchkzz_%s.dhsp" % tag)
            with open(p, "wb") as fh:
                fh.write(OBJET.replace(b"{E}", e))
            res[tag] = repr(a.lire_objet_metier(a.lire(p)))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ok = res["nel"] == res["temoin"] and "ZZCOD" in res["temoin"]
    return ok, "temoin %s / 0x85 %s" % (res["temoin"][:150], res["nel"][:150])


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = 0
    for fn, titre in ((cas1, "dhsf_add_fk : les injections sont faites malgre un 0x85 en commentaire, et "
                             "l'octet est conserve"),
                      (cas2, "audit_champs_obligatoires : un 0x85 en commentaire ne change pas le champ lu")):
        ok, detail = fn()
        print(("  OK    " if ok else "  ECHEC ") + "#746 -- " + titre)
        if not ok:
            echecs += 1
            print("         " + detail)
    print("")
    print("BILAN : tous les cas passent" if not echecs else "BILAN : %d cas en echec" % echecs)
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
