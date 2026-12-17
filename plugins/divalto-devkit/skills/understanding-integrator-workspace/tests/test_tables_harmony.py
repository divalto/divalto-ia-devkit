#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""La table des chemins et celle des serveurs : les deux `.cfg`, OU fconfig seul.

Defaut ancien corrige : la brique repliait ALIAS PAR ALIAS de `divaltopath.cfg` vers fconfig
(R-3 -> R-4), et de `divaltoserver.cfg` vers fconfig (R-7 -> R-8). La doc Harmony (« Fichiers
de configuration des serveurs et des chemins Harmony ») dit : « Lorsque ces fichiers sont
presents, le fichier Fconfig.dhfi n'est plus utilise. Les deux fichiers doivent alors
obligatoirement exister. » La brique resolvait donc un alias qu'Harmony ne resout pas, et
masquait une erreur de parametrage ; sur un poste sans `.cfg` (le cas normal de fconfig), elle
levait deux avertissements a tort.

Hors poste : une racine Divalto fabriquee (`sys/` avec ou sans `.cfg`, un `fconfig.dhfd` au
format mesure qui declare l'alias `sources` et la base `BASEFC`), registre neutralise.

Lancer : py understanding-integrator-workspace/tests/test_tables_harmony.py
"""
import importlib
import io
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
sys.path.insert(0, SCRIPTS)
R = importlib.import_module("_resolver")

if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

RESULTATS = []


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition), detail))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom,
                           ("  -- " + detail) if detail and not condition else ""))


def champ(texte, largeur):
    return texte.encode("iso-8859-1").ljust(largeur, b" ")[:largeur]


def dhfd(*enregistrements):
    corps = b"".join(len(e).to_bytes(2, "big") + e for e in enregistrements)
    return R.SIGNATURE_DHFD + b"\x00" * (R.ENTETE_DHFD - len(R.SIGNATURE_DHFD)) + corps


def enreg_alias(alias, chemin, longueur=350):
    return b"Y" + champ(alias, 32) + champ(chemin, longueur - 33)


def enreg_serveur(nom, chemin="", type_=4, numero=60, longueur=508):
    e = (b"C" + (" %2d" % numero).encode() + bytes([numero]) + b"\x00"
         + champ(nom, 64) + bytes([type_]) + b"  \x04    \x00\x00"
         + champ("Base de donnees", 60) + champ(nom, 32))
    return (e + champ(chemin, max(0, longueur - len(e))))[:longueur]


def ecrire(chemin, texte):
    Path(chemin).parent.mkdir(parents=True, exist_ok=True)
    Path(chemin).write_bytes(texte.replace("\r\n", "\n").replace("\n", "\r\n").encode("iso-8859-1"))


def poste(tmp, chemins_cfg=None, serveurs_cfg=None):
    """Racine Divalto fabriquee ; `None` = fichier absent, chaine = contenu (vide permis)."""
    root = tmp / "Divalto"
    sysd = root / "sys"
    sysd.mkdir(parents=True, exist_ok=True)
    (tmp / "fc_sources" / "pk").mkdir(parents=True, exist_ok=True)
    (tmp / "fc_sources" / "pk" / "zzfic.dhsp").write_bytes(b"; zz\r\n")
    (tmp / "fc_base").mkdir(parents=True, exist_ok=True)
    fconfig = sysd / "fconfig.dhfd"
    fconfig.write_bytes(dhfd(enreg_alias("sources", str(tmp / "fc_sources")),
                             enreg_serveur("BASEFC", str(tmp / "fc_base"))))
    if chemins_cfg is not None:
        ecrire(sysd / "divaltopath.cfg", chemins_cfg)
    if serveurs_cfg is not None:
        ecrire(sysd / "divaltoserver.cfg", serveurs_cfg)
    return root, fconfig


def info(root, fconfig):
    return {"diva_root": str(root), "fconfig_dhfd": str(fconfig), "source": "poste fabrique"}


def lancer(module, argv, inf):
    sys.modules.pop(module, None)
    mod = importlib.import_module(module)
    mod.discover_diva_root = lambda: inf
    vrai, tampon = sys.stdout, io.StringIO()
    sys.argv = [module + ".py"] + argv
    sys.stdout = tampon
    code = 0
    try:
        mod.main()
    except SystemExit as e:
        code = e.code
    finally:
        sys.stdout = vrai
    return code, json.loads(tampon.getvalue())


def audit(tmp, root, fconfig, lignes):
    ws = tmp / "ws"
    ws.mkdir(exist_ok=True)
    impl = ws / "implicite.txt"
    ecrire(impl, "\n".join(lignes) + "\n")
    return lancer("check_workspace_coherence",
                  ["--workspace", str(ws), "--implicit", str(impl), "--confirmed-by-user"],
                  info(root, fconfig))[1]


def _ecrire_impl(tmp, lignes):
    impl = tmp / "implicite.txt"
    ecrire(impl, "\n".join(lignes) + "\n")
    return impl


def ligne(js, debut):
    return [e for e in js["implicit_lines"] if e["raw"].startswith(debut)][0]


def regles(js, *noms):
    return [f for f in js["findings"] if f["rule"] in noms]


CHEMINS = "<NAME>specifs<PATH>%s<MULTIBASE><SHARENAME>\n"
tmps = []
try:
    # Les deux .cfg presents, l'alias `sources` absent du .cfg mais present dans fconfig : Harmony
    # ne lit plus fconfig, l'alias n'est pas resolu.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_tab_")); tmps.append(tmp)
    root, fconfig = poste(tmp, CHEMINS % (tmp / "spe"), "")
    js = audit(tmp, root, fconfig, ["/sources/pk/", "//localhost/BASEFC"])
    src, sql = ligne(js, "/sources/"), ligne(js, "//localhost/")
    cas("defaut ancien : les .cfg presents, un alias absent n'est pas cherche dans fconfig",
        src["resolved"] is None and src.get("source") != "fconfig", "%r" % src)
    cas("defaut ancien : les .cfg presents, une base absente n'est pas cherchee dans fconfig",
        sql["resolved"] is None and sql.get("source") != "fconfig", "%r" % sql)
    msg = [f["message"] for f in regles(js, "R-3/R-4") if "sources" in f["message"]]
    cas("le constat dit dans quelle table l'alias manque (divaltopath.cfg), sans citer fconfig",
        msg and "divaltopath.cfg" in msg[0] and "fconfig" not in msg[0], "%r" % msg)
    cas("mode publie dans la sortie : cfg", js.get("tables_harmony") == "cfg", js.get("tables_harmony"))

    # Aucun .cfg : fconfig est LA table, ce n'est pas une anomalie.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_tab_")); tmps.append(tmp)
    root, fconfig = poste(tmp)
    js = audit(tmp, root, fconfig, ["/sources/pk/", "//localhost/BASEFC"])
    src, sql = ligne(js, "/sources/"), ligne(js, "//localhost/")
    cas("sans .cfg : l'alias et la base se resolvent par fconfig",
        src.get("source") == "fconfig" and sql.get("source") == "fconfig", "%r / %r" % (src, sql))
    avert = [f for f in js["findings"] if f["severity"] != "info"
             and any(r in f["rule"] for r in ("R-3", "R-7"))]
    info_tab = [f for f in js["findings"] if f["severity"] == "info" and f["rule"] == "R-3/R-7"]
    cas("sans .cfg : aucun avertissement R-3/R-7, une information qui dit la table utilisee",
        not avert and len(info_tab) == 1 and "fconfig" in info_tab[0]["message"],
        "avertissements %r / infos %r" % (avert, info_tab))

    # Un seul des deux .cfg : parametrage a corriger, et fconfig n'est pas consulte.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_tab_")); tmps.append(tmp)
    root, fconfig = poste(tmp, CHEMINS % (tmp / "spe"), None)
    js = audit(tmp, root, fconfig, ["/sources/pk/"])
    err = [f for f in js["findings"] if f["severity"] == "error" and f["rule"] == "R-3/R-7"]
    cas("un seul .cfg : une erreur qui nomme le present et l'absent",
        len(err) == 1 and "divaltopath.cfg" in err[0]["message"]
        and "divaltoserver.cfg" in err[0]["message"], "%r" % err)
    cas("un seul .cfg : fconfig n'est pas consulte", ligne(js, "/sources/")["resolved"] is None,
        "%r" % ligne(js, "/sources/"))
    cas("un seul .cfg : le message ne pretend pas savoir ce que fait Harmony",
        err and "plus utilise" not in err[0]["message"] and "ne dit pas" in err[0]["message"], "%r" % err)

    # Sans .cfg et sans chemin de fconfig dans le registre : le chemin compose
    # <DIVA_ROOT>/sys/fconfig.dhfd sert (harmony-paths.md, R-4).
    tmp = Path(tempfile.mkdtemp(prefix="uiw_tab_")); tmps.append(tmp)
    root, fconfig = poste(tmp)
    js = lancer("check_workspace_coherence", ["--workspace", str(tmp), "--implicit",
                str(_ecrire_impl(tmp, ["/sources/pk/"])), "--confirmed-by-user"],
                {"diva_root": str(root), "fconfig_dhfd": None, "source": "poste fabrique"})[1]
    cas("sans chemin de fconfig dans le registre : <DIVA_ROOT>/sys/fconfig.dhfd est lu",
        ligne(js, "/sources/").get("source") == "fconfig", "%r" % ligne(js, "/sources/"))

    # Aucune table lisible (pas de .cfg, pas de fconfig) : le message ne nomme pas un fichier
    # qui n'a pas ete lu.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_tab_")); tmps.append(tmp)
    root, fconfig = poste(tmp)
    fconfig.unlink()
    js = lancer("check_workspace_coherence", ["--workspace", str(tmp), "--implicit",
                str(_ecrire_impl(tmp, ["/sources/pk/", "//localhost/BASEFC"])), "--confirmed-by-user"],
                {"diva_root": str(root), "fconfig_dhfd": None, "source": "poste fabrique"})[1]
    msgs = [f["message"] for f in js["findings"] if f["rule"] in ("R-3/R-4", "R-7/R-8")]
    cas("aucune table lue : les messages disent qu'aucune table n'a ete lue, sans nommer un .cfg",
        len(msgs) == 2 and all("aucune table" in m and ".cfg)" not in m for m in msgs), "%r" % msgs)

    # Un .cfg present mais illisible (verrou, droits) : une erreur dite, pas une trace Python.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_tab_")); tmps.append(tmp)
    root, fconfig = poste(tmp, CHEMINS % (tmp / "spe"), "")
    vrai = R.parse_divaltopath_cfg

    def refuse(chemin):
        raise PermissionError(13, "acces refuse", str(chemin))
    R.parse_divaltopath_cfg = refuse
    try:
        t = R.tables_harmony(str(root), str(fconfig))
    finally:
        R.parse_divaltopath_cfg = vrai
    cas(".cfg illisible : erreur dite, et la table n'est pas annoncee comme lue",
        any(c[0] == "error" and "illisible" in c[2] for c in t["constats"]) and t["table_chemins"] == "aucune",
        "%r" % t)

    # Un autre skill decrivait la table des serveurs comme vivant dans fconfig, sans condition.
    page = Path(HERE).parents[1] / "syncing-diva-sql" / "reference" / "synchro-prerequisites.md"
    texte = page.read_text(encoding="utf-8")
    i = texte.find("La table des serveurs vit dans")
    cas("syncing-diva-sql : la table des serveurs est divaltoserver.cfg, fconfig seulement sans .cfg",
        i >= 0 and "divaltoserver.cfg" in texte[i:i + 300] and "n'est plus utilise" in texte[i:i + 300],
        texte[i:i + 200])

    # find_canonical_file suit la meme regle : un fichier que seul fconfig rendrait visible
    # n'est pas trouve quand les .cfg sont presents.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_tab_")); tmps.append(tmp)
    root, fconfig = poste(tmp, CHEMINS % (tmp / "spe"), "")
    impl = tmp / "implicite.txt"
    ecrire(impl, "/sources/pk/\n")
    code, js = lancer("find_canonical_file", ["--implicit", str(impl), "--file", "zzfic.dhsp",
                                              "--confirmed-by-user"], info(root, fconfig))
    cas("find_canonical_file : les .cfg presents, fconfig ne rend pas le fichier visible",
        not js.get("found"), "%r" % js)
    tmp = Path(tempfile.mkdtemp(prefix="uiw_tab_")); tmps.append(tmp)
    root, fconfig = poste(tmp)
    impl = tmp / "implicite.txt"
    ecrire(impl, "/sources/pk/\n")
    code, js = lancer("find_canonical_file", ["--implicit", str(impl), "--file", "zzfic.dhsp",
                                              "--confirmed-by-user"], info(root, fconfig))
    cas("find_canonical_file : sans .cfg, fconfig resout l'alias et le fichier est trouve",
        js.get("found") is True, "%r" % js)
finally:
    for t in tmps:
        shutil.rmtree(t, ignore_errors=True)

ko = [r for r in RESULTATS if not r[1]]
print()
print("%d/%d cas OK" % (len(RESULTATS) - len(ko), len(RESULTATS)))
sys.exit(1 if ko else 0)
