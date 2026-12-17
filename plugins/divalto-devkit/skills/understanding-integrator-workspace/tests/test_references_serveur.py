#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Avant de retirer une entree de `divaltoserver.cfg` : ou le serveur est-il cite ? (#1020)

Le retour terrain : le partenaire a supprime une entree xlan obsolete, puis decouvert que des
points d'arret du Studio (`*_root.user`) etaient prefixes `//<ancien nom>/` -- devenus orphelins.
Il demandait un garde-fou ecrit, qui cherche AILLEURS que dans les `.dhpt` et ecarte les traces
de compilation des objets. Un `.dhfi` peut contenir n'importe quelle
donnee, comme une base SQL : les fichiers de donnees ne s'ecartent pas.

Mesure qui fonde le script : `grep` ne voit pas un fichier UTF-16, l'outil de recherche de
Claude ecarte les binaires -- aucun des deux ne trouve tout.

Hors poste : fichiers fabriques dans un dossier temporaire.

Lancer : py understanding-integrator-workspace/tests/test_references_serveur.py
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SCRIPT = os.path.join(SKILL, "scripts", "chercher_references_serveur.py")
PAGE = os.path.join(SKILL, "reference", "sql-resolution.md")

if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

RESULTATS = []


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition), detail))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom,
                           ("  -- " + detail) if detail and not condition else ""))


def lancer(*args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-B", SCRIPT] + list(args), capture_output=True, env=env,
                       timeout=120)
    try:
        return r.returncode, json.loads(r.stdout.decode("utf-8")), r.stderr.decode("utf-8", "replace")
    except ValueError:
        return r.returncode, None, r.stderr.decode("utf-8", "replace")


def par_fichier(js):
    res = {}
    for r in js["references"]:
        res.setdefault(os.path.basename(r["fichier"]), set()).add((r["nature"], r["encodage"]))
    return res


tmps = []
try:
    tmp = Path(tempfile.mkdtemp(prefix="uiw_srv_")); tmps.append(tmp)
    ws, sysd = tmp / "ws", tmp / "Divalto" / "sys"
    (ws / "projets").mkdir(parents=True)
    sysd.mkdir(parents=True)
    point = "point d'arret //zzposte-01/specifs/ws/sources/zz.dhsp,12\r\n"
    (ws / "projets" / "zz_root.user").write_bytes(point.encode("ascii"))
    (ws / "projets" / "zz16_root.user").write_bytes(b"\xff\xfe" + point.encode("utf-16-le"))
    (ws / "projets" / "zz.dhpt").write_bytes(b"xwin-s-projet 2.0\r\n[general]\r\n")
    (ws / "fichiers").mkdir()
    (ws / "fichiers" / "zzparam.dhfi").write_bytes(b"\x00\x01" + b"//ZZPOSTE-01/export/" + b"\x00" * 16)
    (ws / "objets").mkdir()
    (ws / "objets" / "zz.dhop").write_bytes(b"\x00\x05//buildsrv/d:/x//ZZPOSTE-01/y" + b"\x00" * 8)
    (sysd / "implzz.txt").write_bytes(b"/specifs/ws/sources/\r\n//Zzposte-01/Divalto/ERP/Objets\r\n")

    # #1020 -- la situation du partenaire.
    code, js, err = lancer("--nom", "ZZPOSTE-01", "--dossier", str(ws), "--dossier", str(sysd))
    pf = par_fichier(js) if js else {}
    cas("#1020 : le point d'arret du Studio est trouve, en minuscules (casse ignoree)",
        ("texte", "8 bits") in pf.get("zz_root.user", set()), "%r" % pf)
    cas("#1020 : un fichier UTF-16 est trouve aussi", ("texte", "utf-16") in pf.get("zz16_root.user", set()),
        "%r" % pf)
    cas("#1020 : la recherche couvre <DIVA_ROOT>/sys (un implicite du poste cite le serveur)",
        "implzz.txt" in pf, "%r" % pf)
    cas("#1020 : les objets compiles sont ecartes et comptes", "zz.dhop" not in pf
        and js and js["objets_compiles_ignores"] == 1, "%r" % (js or err))
    cas("#1020 : references trouvees -> exit 1, a presenter", code == 1, "exit %s" % code)

    # Decision : un fichier de donnees peut contenir n'importe quelle donnee -- garde et marque.
    cas("decision : le .dhfi qui cite le serveur est garde, marque `donnees`",
        ("donnees", "8 bits") in pf.get("zzparam.dhfi", set()), "%r" % pf)

    # Garde : aucune reference -> exit 0 ; erreur d'usage -> exit 2.
    code, js, err = lancer("--nom", "SERVEUR-ABSENT-ZZ", "--dossier", str(ws))
    cas("garde : aucune reference -> exit 0, liste vide", code == 0 and js and not js["references"],
        "exit %s %r" % (code, js))
    code, js, err = lancer("--nom", "X", "--dossier", str(tmp / "absent"))
    cas("garde : dossier introuvable -> exit 2 (usage)", code == 2 and "introuvable" in err, "exit %s" % code)

    # Un fichier lu par blocs : le nom a cheval sur deux blocs est trouve (blocs reduits a 7 octets).
    import importlib.util
    spec = importlib.util.spec_from_file_location("chercher_references_serveur", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.BLOC = 7
    cheval = tmp / "cheval.txt"
    cheval.write_bytes(b"xx//ZZPOSTE-01/yy")
    cas("garde : un nom a cheval sur deux blocs de lecture est trouve",
        mod.chercher_fichier(str(cheval), mod.aiguilles("zzposte-01")) == ["8 bits"],
        "%r" % mod.chercher_fichier(str(cheval), mod.aiguilles("zzposte-01")))

    def en_memoire(argv):
        vrai, tampon = sys.stdout, io.StringIO()
        sys.stdout = tampon
        try:
            rc = mod.main(argv)
        finally:
            sys.stdout = vrai
        return rc, json.loads(tampon.getvalue())

    # Un fichier que la recherche ne peut pas lire (un .dhfi tenu ouvert par Harmony) : la
    # recherche n'a pas tout vu, elle ne sort pas « aucune reference ».
    propre = tmp / "propre"
    propre.mkdir()
    (propre / "zzbase.dhfi").write_bytes(b"\x00//ZZPOSTE-01/x")
    vrai_chercher = mod.chercher_fichier

    def verrouille(chemin, cherchees):
        raise PermissionError(13, "fichier verrouille", chemin)
    mod.chercher_fichier = verrouille
    try:
        rc, js = en_memoire(["--nom", "ZZPOSTE-01", "--dossier", str(propre)])
    finally:
        mod.chercher_fichier = vrai_chercher
    cas("garde : un fichier illisible -> liste illisibles, exit 1 (pas « aucune reference »)",
        rc == 1 and not js["references"] and len(js["illisibles"]) == 1, "exit %s %r" % (rc, js))

    # Un dossier que le parcours ne peut pas ouvrir n'est pas saute en silence.
    vrai_walk = mod.os.walk

    def walk_refuse(racine, onerror=None):
        if onerror:
            onerror(PermissionError(13, "acces refuse", str(propre / "prive")))
        return iter(())
    mod.os.walk = walk_refuse
    try:
        rc, js = en_memoire(["--nom", "ZZPOSTE-01", "--dossier", str(propre)])
    finally:
        mod.os.walk = vrai_walk
    cas("garde : un dossier inaccessible -> illisibles, exit 1",
        rc == 1 and js["illisibles"] and "prive" in js["illisibles"][0]["fichier"], "exit %s %r" % (rc, js))

    # La table des serveurs elle-meme, dans <DIVA_ROOT>/sys, porte l'entree a retirer : marquee
    # `table`, elle ne compte pas. Une copie rangee ailleurs, elle, compte.
    entree = b"<NAME>ZZPOSTE-01<ADDRESS>127.0.0.1<SQLPATH><COMMENT><TYPE>XLAN<OS>WINDOWS<PORT>\r\n"
    sys2 = tmp / "Divalto2" / "sys"
    sys2.mkdir(parents=True)
    (sys2 / "divaltoserver.cfg").write_bytes(entree)
    (sys2 / "divaltopath.cfg").write_bytes(b"")
    (sys2 / "fconfig.dhfd").write_bytes(b"\x00//ZZPOSTE-01/vieux\x00")
    rc, js = en_memoire(["--nom", "ZZPOSTE-01", "--dossier", str(sys2)])
    cas("dans <DIVA_ROOT>/sys avec les .cfg : la table et le fconfig non lu sont `table`, exit 0",
        rc == 0 and sorted(r["nature"] for r in js["references"]) == ["table", "table"], "exit %s %r" % (rc, js))
    copie = tmp / "ws_copie"
    copie.mkdir()
    (copie / "divaltoserver.cfg").write_bytes(entree)
    rc, js = en_memoire(["--nom", "ZZPOSTE-01", "--dossier", str(copie)])
    cas("une copie de la table rangee hors de sys compte (exit 1)",
        rc == 1 and [r["nature"] for r in js["references"]] == ["texte"], "exit %s %r" % (rc, js))
    # divaltopath.cfg n'est pas la table des serveurs : s'il cite le serveur, il compte.
    (sys2 / "divaltopath.cfg").write_bytes(b"<NAME>exports<PATH>//ZZPOSTE-01/exports<MULTIBASE><SHARENAME>\r\n")
    rc, js = en_memoire(["--nom", "ZZPOSTE-01", "--dossier", str(sys2)])
    nat = {os.path.basename(r["fichier"]): r["nature"] for r in js["references"]}
    cas("divaltopath.cfg qui cite le serveur compte (texte, exit 1)",
        rc == 1 and nat.get("divaltopath.cfg") == "texte", "exit %s %r" % (rc, nat))
    # Une sauvegarde `sys` rangee DANS le workspace n'est pas <DIVA_ROOT>/sys : elle compte.
    sauvegarde = tmp / "ws_sauvegarde" / "archive_2024" / "sys"
    sauvegarde.mkdir(parents=True)
    (sauvegarde / "divaltoserver.cfg").write_bytes(entree)
    rc, js = en_memoire(["--nom", "ZZPOSTE-01", "--dossier", str(tmp / "ws_sauvegarde")])
    cas("une sauvegarde de sys dans le workspace compte (exit 1)",
        rc == 1 and [r["nature"] for r in js["references"]] == ["texte"], "exit %s %r" % (rc, js))
    sys3 = tmp / "Divalto3" / "sys"
    sys3.mkdir(parents=True)
    (sys3 / "fconfig.dhfd").write_bytes(b"\x00//ZZPOSTE-01/export\x00")
    rc, js = en_memoire(["--nom", "ZZPOSTE-01", "--dossier", str(sys3)])
    cas("sans .cfg, fconfig porte aussi la table des chemins : il compte (donnees, exit 1)",
        rc == 1 and [r["nature"] for r in js["references"]] == ["donnees"], "exit %s %r" % (rc, js))

    # La page dit la procedure : le script, <DIVA_ROOT>/sys, les donnees gardees, la base SQL.
    t = io.open(PAGE, encoding="utf-8").read()
    i = t.find("### Avant de retirer une entree de `divaltoserver.cfg`")
    bloc = t[i:t.find("\n### ", i + 1)] if i >= 0 else ""
    cas("#1020 : la page porte le garde-fou, qui lance le script sur le workspace et <DIVA_ROOT>/sys",
        "chercher_references_serveur.py" in bloc and "--dossier <DIVA_ROOT>/sys" in bloc, bloc[:120])
    cas("decision : la page dit que les fichiers de donnees sont gardes, et que la base SQL ne l'est pas",
        "**gardes**" in bloc and "base SQL" in bloc and "ne les lit pas" in bloc, bloc[:120])
finally:
    for t_ in tmps:
        shutil.rmtree(t_, ignore_errors=True)

ko = [r for r in RESULTATS if not r[1]]
print()
print("%d/%d cas OK" % (len(RESULTATS) - len(ko), len(RESULTATS)))
sys.exit(1 if ko else 0)
