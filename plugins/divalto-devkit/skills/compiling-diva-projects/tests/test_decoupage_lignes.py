"""compile_project.py, generate_harness.py : un 0x85 dans un projet ne tronque pas un profil.

Les deux scripts decoupaient le fichier projet par str.splitlines(), qui coupe aussi sur l'octet
0x85 (une ellipse saisie sous Windows) : un nom de profil qui le portait etait tronque, et le
profil perdait son nom. Le cas compare la lecture d'un projet portant l'octet a celle de son
temoin, ou l'octet est remplace par `x` (#746).

Lancer :
    py compiling-diva-projects/tests/test_decoupage_lignes.py
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "scripts"))
sys.path.insert(0, SCRIPTS)


def charger(nom):
    spec = importlib.util.spec_from_file_location(nom, os.path.join(SCRIPTS, nom + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


CP, GH = charger("compile_project"), charger("generate_harness")
PROJET = (b"xwin-projet        2.0\r\n[general]\r\nnom=\"zz projet\"\r\nutil=\"ZZ\"\r\n[profil]\r\n"
          b"nom=\"zz recette{E} client\"\r\nimplicites=\"zzimpl.txt\"\r\n[profil]\r\nnom=\"zz prod\"\r\n"
          b"[communs]\r\nnom=\"zz\"\r\nfic=\"zza.dhsp\",\" \"\r\n")


def lecture(chemin):
    p = Path(chemin)
    with contextlib.redirect_stdout(io.StringIO()):
        harnais = GH.parse_dhpt(p)
    return {"util": CP.parse_util(p), "profils": CP.parse_profiles(p),
            "lire_projet": CP.lire_projet(p)["profils"], "harnais": harnais}


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="cp_decoupe_")
    res = {}
    try:
        for tag, e in (("nel", b"\x85"), ("temoin", b"x")):
            p = os.path.join(tmp, tag, "zz.dhpt")
            os.makedirs(os.path.dirname(p))
            with open(p, "wb") as fh:
                fh.write(PROJET.replace(b"{E}", e))
            texte = json.dumps(lecture(p), ensure_ascii=True, sort_keys=True, default=str)
            res[tag] = texte.replace("\\u0085", "x").replace(tag, "<REP>")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ok = res["nel"] == res["temoin"] and "zz recettex client" in res["temoin"]
    print(("  OK    " if ok else "  ECHEC ") + "#746 -- un nom de profil portant 0x85 est lu entier "
          "(compile_project et generate_harness)")
    if not ok:
        print("         temoin %s\n         0x85   %s" % (res["temoin"][:400], res["nel"][:400]))
    print("")
    print("BILAN : tous les cas passent" if ok else "BILAN : 1 cas en echec")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
