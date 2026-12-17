"""Un 0x85 (ou un 0xA0) en FIN de valeur reste dans le chemin lu ; les espaces de bord, eux, partent.

`_resolver.py` lit `divaltopath.cfg`, `divaltoserver.cfg` et les champs de `fconfig.dhfd` en
ISO-8859-1, puis retirait les blancs de bord par `str.strip()` sans argument. Or Python tient
U+0085 (l'ellipse saisie sous Windows, octet 0x85), U+00A0 (espace insecable) et 0x1C a 0x1F
pour des blancs : un chemin, un nom de serveur ou un commentaire qui finissait par l'un d'eux le
perdait a la lecture -- un autre chemin que celui du fichier, sans un mot. Le remplissage reel est
l'espace (mesure : 14 enregistrements `Y` et 14 `C` d'un fconfig.dhfd, rien d'autre apres la
valeur) ; seuls l'espace et la tabulation se retirent desormais.

Chaque cas compare la lecture d'une valeur qui finit par l'octet a celle de son temoin, ou l'octet
est remplace par `x` ; et un cas garde que les espaces de bord sont toujours retires.

Lancer :
    py <skill>/tests/test_fin_de_valeur.py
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
_spec = importlib.util.spec_from_file_location("_resolver", os.path.join(SCRIPTS, "_resolver.py"))
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)

RESULTATS = []


def cas(nom, condition, detail=""):
    RESULTATS.append(bool(condition))
    print(("  OK    " if condition else "  ECHEC ") + nom)
    if not condition and detail:
        print("         " + detail)


def champ(octets, largeur):
    return octets.ljust(largeur, b" ")[:largeur]


def dhfd(*enregistrements):
    corps = b"".join(len(e).to_bytes(2, "big") + e for e in enregistrements)
    return R.SIGNATURE_DHFD + b"\x00" * (R.ENTETE_DHFD - len(R.SIGNATURE_DHFD)) + corps


def enreg_alias(alias, chemin, longueur=350):
    """`Y` : alias de +1 a +32, chemin a partir de +33, remplissage par des espaces."""
    return b"Y" + champ(alias, 32) + champ(chemin, longueur - 33)


def enreg_serveur(nom, chemin, longueur=508):
    """`C` : nom +6, type +70 (4 = base SQL), chemin +172, remplissage par des espaces."""
    e = (b"C 60" + bytes([60]) + b"\x00" + champ(nom, 64) + bytes([4]) + b"  \x04    \x00\x00"
         + champ(b"Base de donnees", 60) + champ(nom, 32))
    return (e + champ(chemin, longueur - len(e)))[:longueur]


def lectures(rep, e):
    os.makedirs(rep)
    with open(os.path.join(rep, "divaltopath.cfg"), "wb") as fh:
        fh.write(b"<NAME>zzspec<PATH>C:\\zz\\Specs" + e + b"<MULTIBASE>0<SHARENAME>\r\n"
                 b"<NAME>zzalias" + e + b"<PATH>C:\\zz\\std<MULTIBASE>0<SHARENAME>\r\n")
    with open(os.path.join(rep, "divaltoserver.cfg"), "wb") as fh:
        fh.write(b"<NAME>ZZSRV<ADDRESS>zzhost<SQLPATH>C:\\zz\\base" + e + b"<COMMENT>a migrer" + e
                 + b"<TYPE>SQL<OS>W<PORT>1433\r\n")
    with open(os.path.join(rep, "fconfig.dhfd"), "wb") as fh:
        fh.write(dhfd(enreg_alias(b"zzfc", b"D:\\zz\\fc" + e), enreg_serveur(b"ZZBASE", b"D:\\zz\\sql" + e)))
    chemins = R.parse_divaltopath_cfg(Path(rep, "divaltopath.cfg"))
    serveurs = R.parse_divaltoserver_cfg(Path(rep, "divaltoserver.cfg"))
    fc = Path(rep, "fconfig.dhfd")
    car = e.decode("iso-8859-1")
    res = {
        "divaltopath.cfg, chemin": chemins["aliases"].get("zzspec"),
        "divaltopath.cfg, alias": sorted(chemins["aliases"]),
        "divaltoserver.cfg, SQLPATH": serveurs["servers"].get("zzsrv", {}).get("sqlpath"),
        "divaltoserver.cfg, COMMENT": serveurs["servers"].get("zzsrv", {}).get("comment"),
        "fconfig, chemin d'un alias (R-4)": R.fconfig_alias_lookup(fc, "zzfc").get("path"),
        "fconfig, chemin d'une base (R-8)": R.fconfig_sql_lookup(fc, "ZZBASE").get("sqlpath"),
        # Une ligne d'implicite arrive telle quelle a ces deux fonctions.
        "resolve_harmony_path, chemin rendu": R.resolve_harmony_path(
            "/zzspec/sources" + car, {"zzspec": "C:\\zz\\Specs"}).get("resolved"),
        "resolve_sql_url, base": R.resolve_sql_url("//zzhost/ZZBASE" + car, {}).get("db"),
    }
    # Les lecteurs du fichier implicite (ce skill seulement) : chaque ligne utile finit par l'octet.
    if os.path.isfile(os.path.join(SCRIPTS, "parse_implicit.py")):
        impl = os.path.join(rep, "zzimpl.txt")
        with open(impl, "wb") as fh:
            fh.write(b"; zz\r\nC:\\zz\\Specs" + e + b"\r\n/zzspec/sources" + e + b"\r\n//zzhost/ZZBASE" + e + b"\r\n")
        os.makedirs(os.path.join(rep, "ws"))
        ok = "--confirmed-by-user"
        js = cli("parse_implicit.py", ["--path", impl, ok], rep)
        res["parse_implicit, lignes"] = [x.get("raw") for x in js.get("entries", [])][1:]
        js = cli("find_canonical_file.py", ["--implicit", impl, "--file", "zz.dhsp", ok], rep)
        res["find_canonical_file, search_path"] = [x.get("harmony") for x in js.get("search_path", [])]
        js = cli("check_workspace_coherence.py", ["--workspace", os.path.join(rep, "ws"), "--implicit", impl, ok], rep)
        res["check_workspace_coherence, lignes lues"] = [
            v for f in js.get("findings", []) for k, v in f.items() if k in ("raw", "harmony", "sql_url")]
    # Le repertoire objet d'un profil, resolu par find_orphan_objects (compiling-diva-projects seulement).
    if os.path.isfile(os.path.join(SCRIPTS, "find_orphan_objects.py")):
        if SCRIPTS not in sys.path:
            sys.path.insert(0, SCRIPTS)
        spec = importlib.util.spec_from_file_location("find_orphan_objects",
                                                      os.path.join(SCRIPTS, "find_orphan_objects.py"))
        fo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fo)
        contexte = {"racine": {"diva_root": "C:\\zz"}, "alias": {"zzspec": "C:\\zz\\Specs"},
                    "fconfig": None, "table": "divaltopath.cfg"}
        res["find_orphan_objects, repertoire absolu"] = fo.resoudre("C:\\zz\\Objets" + car, dict(contexte)).get("resolu")
        res["find_orphan_objects, chemin harmony"] = fo.resoudre("/zzspec/objets" + car, dict(contexte)).get("resolu")
    return res


def cli(script, args, rep):
    r = subprocess.run([sys.executable, "-B", os.path.join(SCRIPTS, script)] + args, capture_output=True, cwd=rep)
    try:
        return json.loads(r.stdout.decode("utf-8"))
    except ValueError:
        return {"sortie_illisible": r.stdout.decode("utf-8", "replace")[:300]}


def neutre(valeur, car):
    """La valeur lue, le caractere remplace par `x` : elle doit valoir celle du temoin."""
    if isinstance(valeur, list):
        return repr([v.replace(car, "x") if isinstance(v, str) else v for v in valeur])
    return repr(valeur.replace(car, "x") if isinstance(valeur, str) else valeur)


def contient(valeur, car):
    """L'octet est present ; pour une liste, l'egalite au temoin juge chaque element."""
    if isinstance(valeur, list):
        return any(isinstance(v, str) and car in v for v in valeur)
    return isinstance(valeur, str) and car in valeur


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="fin_de_valeur_")
    try:
        temoin = lectures(os.path.join(tmp, "temoin"), b"x")
        for octet, nom in ((b"\x85", "0x85"), (b"\xa0", "0xA0")):
            lu = lectures(os.path.join(tmp, nom), octet)
            car = octet.decode("iso-8859-1")
            for cle, valeur in lu.items():
                cas("%s : %s finit par %s, comme dans le fichier" % (nom, cle, nom),
                    neutre(valeur, car) == repr(temoin[cle]) and contient(valeur, car),
                    "temoin %r / lu %r" % (temoin[cle], valeur))
        # Le remplissage, lui, se retire toujours : sans ce cas, un `strip` supprime passerait.
        rep = os.path.join(tmp, "bords")
        os.makedirs(rep)
        with open(os.path.join(rep, "divaltopath.cfg"), "wb") as fh:
            fh.write(b"<NAME> zzbord \t<PATH>  C:\\zz\\bord \t<MULTIBASE>0<SHARENAME>\r\n")
        with open(os.path.join(rep, "divaltoserver.cfg"), "wb") as fh:
            fh.write(b"<NAME> ZZBORD <ADDRESS>h<SQLPATH> C:\\zz\\b  <COMMENT> c <TYPE>SQL<OS>W<PORT>1\r\n")
        with open(os.path.join(rep, "fconfig.dhfd"), "wb") as fh:
            fh.write(dhfd(enreg_alias(b"zzfc", b"D:\\zz\\fc"), enreg_serveur(b"ZZBASE", b"D:\\zz\\sql")))
        chemins = R.parse_divaltopath_cfg(Path(rep, "divaltopath.cfg"))["aliases"]
        serveurs = R.parse_divaltoserver_cfg(Path(rep, "divaltoserver.cfg"))["servers"]
        fc = Path(rep, "fconfig.dhfd")
        cas("les espaces et tabulations de bord sont retires (cfg et remplissage de fconfig)",
            chemins == {"zzbord": "C:\\zz\\bord"}
            and serveurs.get("zzbord", {}).get("sqlpath") == "C:\\zz\\b"
            and serveurs.get("zzbord", {}).get("comment") == "c"
            and R.fconfig_alias_lookup(fc, "zzfc").get("path") == "D:\\zz\\fc"
            and R.fconfig_sql_lookup(fc, "ZZBASE").get("sqlpath") == "D:\\zz\\sql",
            "cfg %r / serveurs %r" % (chemins, serveurs))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("")
    echecs = RESULTATS.count(False)
    print("BILAN : tous les cas passent" if not echecs else "BILAN : %d cas en echec" % echecs)
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
