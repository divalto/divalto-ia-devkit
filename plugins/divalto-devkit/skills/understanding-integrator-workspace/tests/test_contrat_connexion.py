#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Contrat de session de l'audit : une connexion par porte, avec son serveur\\instance.

Hors poste : chaque cas fabrique un poste (racine Divalto, `fconfig.dhfd`, `connexions.xml`,
`fhsql.dhfd`, registre ODBC simule) dans un dossier temporaire ; l'audit tourne en memoire,
`discover_diva_root` remplace -- rien n'est lu sur le poste reel.

Ce que la suite refuse de laisser revenir :
  * #1007 -- l'audit ne publiait le serveur\\instance SQL nulle part. Le seul « serveur » qu'il
    tirait etait l'hote de `//localhost/<base>`, et `sqlcmd -S localhost` echoue sur un poste en
    instance nommee alors que la base repond ;
  * #1007 -- sans `fhsql.dhfd`, la porte ADO.NET n'etait jamais lue, alors qu'elle est
    independante de la porte Harmony ;
  * defaut ancien -- une ligne `//<serveur>/<a>/<b>` (chemin reseau Xlan) etait lue comme une base
    SQL nommee `a/b` ;
  * defaut ancien -- les cles d'une chaine BCONNECT etaient lues en casse exacte : `dsn=` ou
    `Database=` passaient inapercus.

Lancer : py understanding-integrator-workspace/tests/test_contrat_connexion.py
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
import _resolver as R  # noqa: E402
import parse_implicit as PI  # noqa: E402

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


def enreg_serveur(nom, chemin="", type_=4, numero=60, longueur=508):
    """Enregistrement `C` de fconfig, forme reprise de test_dhfd.py."""
    e = (b"C" + (" %2d" % numero).encode() + bytes([numero]) + b"\x00"
         + champ(nom, 64) + bytes([type_]) + b"  \x04    \x00\x00"
         + champ("Base de donnees", 60) + champ(nom, 32))
    return (e + champ(chemin, max(0, longueur - len(e))))[:longueur]


class _Cle:
    def __init__(self, valeurs):
        self.valeurs = valeurs

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _FauxWinreg:
    HKEY_LOCAL_MACHINE, HKEY_CURRENT_USER = "HKLM", "HKCU"

    def __init__(self, serveur):
        self.serveur = serveur

    def OpenKey(self, racine, sous_cle):
        if racine == "HKLM" and "WOW6432Node" in sous_cle and sous_cle.endswith("\\DsnTest"):
            return _Cle([("Server", self.serveur), ("Database", "BASE_T"),
                         ("Trusted_Connection", "Yes")])
        raise FileNotFoundError(sous_cle)

    def EnumValue(self, cle, i):
        if i >= len(cle.valeurs):
            raise OSError("fin")
        nom, valeur = cle.valeurs[i]
        return nom, valeur, 1


def ecrire(chemin, texte, encodage="iso-8859-1"):
    Path(chemin).write_bytes(texte.replace("\r\n", "\n").replace("\n", "\r\n").encode(encodage))


def poste(tmp, data_source, avec_fhsql=True, lignes_implicite=("/divalto/sys/", "//localhost/BASE_T"),
          nom_connexion="BASE_T"):
    """Un poste fabrique : racine Divalto, connexions.xml, base BASE_T (fhsql optionnel)."""
    root = tmp / "Divalto"
    (root / "sys").mkdir(parents=True)
    (root / "sys" / "fconfig.dhfd").write_bytes(dhfd(enreg_serveur("BASE_T", "")))
    ecrire(root / "sys" / "connexions.xml",
           '<?xml version="1.0" encoding="utf-8" ?>\n<connexions>\n'
           '  <connexion nom="BASE_T">\n    <type>5</type>\n    <nomBase>BASE_T</nomBase>\n'
           '    <chaineDeConnexion>Data Source=%s;Database=BASE_T;Trusted_Connection=Yes'
           '</chaineDeConnexion>\n  </connexion>\n</connexions>\n' % data_source, "utf-8")
    base = root / "BASE_T"
    base.mkdir()
    if avec_fhsql:
        (base / "fhsql.dhfi").write_bytes(b"\x00")
        bon = b"B" + b"CONNECT DSN=DsnTest;Trusted_Connection=Yes;DATABASE=BASE_T;".ljust(1019, b" ")
        (base / "fhsql.dhfd").write_bytes(dhfd(b"A" + b" " * 1019, bon))
    ws = tmp / "ws"
    ws.mkdir()
    impl = ws / "impltest.txt"
    ecrire(impl, "\n".join(lignes_implicite) + "\n")
    ecrire(impl.with_suffix(".xml"),
           '<?xml version="1.0" encoding="utf-8" ?>\n<implicites xmlns="urn:implicites-schema">\n'
           '   <implicite nom="Default" connexion="%s" />\n</implicites>\n' % nom_connexion, "utf-8")
    info = {"diva_root": str(root), "fconfig_dhfd": str(root / "sys" / "fconfig.dhfd"),
            "source": "poste fabrique"}
    return ws, impl, info


def audit(tmp, serveur_odbc, data_source, **kw):
    ws, impl, info = poste(tmp, data_source, **kw)
    sys.modules.pop("check_workspace_coherence", None)
    mod = importlib.import_module("check_workspace_coherence")
    mod.discover_diva_root = lambda: info
    vrai_winreg = (R._HAS_WINREG, getattr(R, "winreg", None))
    R._HAS_WINREG, R.winreg = True, _FauxWinreg(serveur_odbc)
    vrai, tampon = sys.stdout, io.StringIO()
    sys.argv = ["check_workspace_coherence.py", "--workspace", str(ws), "--implicit", str(impl),
                "--confirmed-by-user"]
    sys.stdout = tampon
    try:
        mod.main()
    except SystemExit:
        pass
    finally:
        sys.stdout = vrai
        R._HAS_WINREG, R.winreg = vrai_winreg
    return json.loads(tampon.getvalue())


def connexions(js):
    return (js.get("contrat") or {}).get("connexions") or {}


def regle(js, nom):
    return [f for f in js.get("findings") or [] if f.get("rule") == nom]


def nouveau_tmp():
    return Path(tempfile.mkdtemp(prefix="uiw_cnx_"))


tmps = []
try:
    # #1007 -- la situation du partenaire : instance nommee, la meme des deux cotes.
    tmp = nouveau_tmp(); tmps.append(tmp)
    js = audit(tmp, "POSTE\\INSTX", "POSTE\\INSTX")
    cx = connexions(js)
    ado, harmony = cx.get("ado_net") or {}, cx.get("harmony") or {}
    cas("#1007 : le contrat publie le serveur\\instance de la porte ADO.NET",
        ado.get("serveur_instance") == "POSTE\\INSTX" and ado.get("base") == "BASE_T", "%r" % cx)
    cas("#1007 : le contrat publie aussi celui de la porte Harmony",
        harmony.get("serveur_instance") == "POSTE\\INSTX" and harmony.get("base") == "BASE_T", "%r" % cx)
    cas("#1007 : chaque porte dit son usage (synchro / RecordSql)",
        "synchro" in (harmony.get("usage") or "") and "RecordSql" in (ado.get("usage") or ""), "%r" % cx)
    cas("#1007 : la recette sqlcmd vise l'instance, jamais l'hote de l'implicite",
        '-S "POSTE\\INSTX"' in (ado.get("sqlcmd") or "") and "localhost" not in (ado.get("sqlcmd") or ""),
        "%r" % ado.get("sqlcmd"))
    cas("#1007 : authentification Windows -> -E, et aucun mot de passe",
        " -E " in (ado.get("sqlcmd") or "") and "-P" not in (ado.get("sqlcmd") or ""), "%r" % ado)
    cas("#1007 : meme instance des deux cotes -> pas de constat de divergence",
        not regle(js, "coherence-instance-harmony-adonet"), "%r" % regle(js, "coherence-instance-harmony-adonet"))

    # Decision : deux instances differentes -> les deux connexions publiees, un avertissement.
    tmp = nouveau_tmp(); tmps.append(tmp)
    js = audit(tmp, "POSTE\\INSTA", "POSTE\\INSTB")
    div = regle(js, "coherence-instance-harmony-adonet")
    cas("decision : instances differentes -> un avertissement (pas une erreur)",
        len(div) == 1 and div[0]["severity"] == "warning", "%r" % div)
    cx = connexions(js)
    cas("decision : chaque porte garde SA connexion quand elles divergent",
        (cx.get("harmony") or {}).get("serveur_instance") == "POSTE\\INSTA"
        and (cx.get("ado_net") or {}).get("serveur_instance") == "POSTE\\INSTB", "%r" % cx)

    # #1007 -- sans fhsql.dhfd, la porte ADO.NET est lue quand meme.
    tmp = nouveau_tmp(); tmps.append(tmp)
    js = audit(tmp, "POSTE\\INSTX", "POSTE\\INSTX", avec_fhsql=False)
    cas("#1007 : porte Harmony absente -> la porte ADO.NET est lue quand meme",
        (connexions(js).get("ado_net") or {}).get("serveur_instance") == "POSTE\\INSTX",
        "%r" % js.get("contrat"))

    # Sans porte Harmony, une porte ADO.NET mal configuree se signale comme dans l'autre branche.
    tmp = nouveau_tmp(); tmps.append(tmp)
    js = audit(tmp, "POSTE\\INSTX", "POSTE\\INSTX", avec_fhsql=False, nom_connexion="ZZABSENTE")
    cas("porte Harmony absente : connexion logique introuvable -> constat R-11",
        [f for f in regle(js, "R-11") if "ZZABSENTE" in f.get("message", "")], "%r" % regle(js, "R-11"))

    # Decision (casse sans effet) : la meme instance ecrite dans deux casses ne diverge pas.
    tmp = nouveau_tmp(); tmps.append(tmp)
    js = audit(tmp, "poste\\instx", "POSTE\\INSTX")
    cas("decision : meme instance dans deux casses -> aucun constat de divergence",
        not regle(js, "coherence-instance-harmony-adonet"), "%r" % regle(js, "coherence-instance-harmony-adonet"))

    # Defaut ancien -- un chemin reseau n'est pas une base SQL.
    tmp = nouveau_tmp(); tmps.append(tmp)
    js = audit(tmp, "POSTE\\INSTX", "POSTE\\INSTX",
               lignes_implicite=("//SRVX/Divalto/ERP/Objets", "//localhost/BASE_T"))
    types = {e["raw"]: e["type"] for e in js.get("implicit_lines") or []}
    cas("ancien : `//serveur/a/b/c` est un chemin reseau, pas une base",
        types.get("//SRVX/Divalto/ERP/Objets") == "network_path", "%r" % types)
    cas("ancien : `//hote/base` reste une base SQL",
        types.get("//localhost/BASE_T") == "sql_url", "%r" % types)
    cas("ancien : le chemin reseau ne declenche plus d'avertissement R-7/R-8",
        not [f for f in regle(js, "R-7/R-8") if "SRVX" in (f.get("sql_url") or "")], "%r" % regle(js, "R-7/R-8"))
    lu = PI.parse_line("//SRVX/Divalto/ERP/Objets", 1)
    cas("ancien : parse_implicit classe la ligne de la meme facon",
        lu["type"] == "network_path" and PI.parse_line("//localhost/BASE_T", 2)["type"] == "sql_url", "%r" % lu)
    formes = ("//SRVX/Divalto/ERP/Objets", "//localhost/BASE_T", "//SRV//a/b", "//SRV/a/b/", "//SRV/a//")
    desaccords = [f for f in formes
                  if (PI.parse_line(f, 1)["type"] == "network_path") != R.est_chemin_reseau(f)]
    cas("un seul seuil : parse_implicit et l'audit classent chaque forme pareil", not desaccords,
        "%r" % desaccords)

    # Defaut ancien -- cles BCONNECT lues sans tenir compte de la casse.
    tmp = nouveau_tmp(); tmps.append(tmp)
    f = tmp / "fhsql.dhfd"
    f.write_bytes(dhfd(b"B" + b"CONNECT dsn=DsnTest;Database=BASE_T;".ljust(1019, b" ")))
    bc = R.parse_bconnect_from_fhsql(f)
    cas("ancien : `dsn=` et `Database=` sont lus comme DSN et DATABASE",
        bc.get("dsn") == "DsnTest" and bc.get("database") == "BASE_T", "%r" % bc)
finally:
    for t in tmps:
        shutil.rmtree(t, ignore_errors=True)

echecs = [n for n, ok, _ in RESULTATS if not ok]
print("\n%d/%d cas OK" % (len(RESULTATS) - len(echecs), len(RESULTATS)))
sys.exit(1 if echecs else 0)
