#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Lecture des fichiers `.dhfd` par `_resolver.py` : format, R-4, R-8, R-9.

Hors poste : chaque cas fabrique un `.dhfd` au format mesure sur 14 fichiers d'un poste
-- signature, en-tete de 1024 octets, enregistrements [longueur sur 2 octets
gros-boutiens][donnees] jusqu'a la fin exacte du fichier, premier octet = type.

Ce que la suite refuse de laisser revenir :
  * R-4 lisait l'alias derriere les octets `^Y` -- or `^` est l'octet bas de la
    LONGUEUR : un enregistrement d'une autre longueur que 350 etait invisible ;
  * R-8 n'etait pas implemente ;
  * R-9 prenait le premier `BCONNECT` du fichier, meme dans un enregistrement libere.

Lancer : py understanding-integrator-workspace/tests/test_dhfd.py
"""

import os
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import _resolver as R  # noqa: E402

RESULTATS = []


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition), detail))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom,
                           ("  -- " + detail) if detail and not condition else ""))


def champ(texte, largeur):
    return texte.encode("iso-8859-1").ljust(largeur, b" ")[:largeur]


def dhfd(*enregistrements):
    """Un .dhfd au format mesure."""
    corps = b"".join(len(e).to_bytes(2, "big") + e for e in enregistrements)
    return R.SIGNATURE_DHFD + b"\x00" * (R.ENTETE_DHFD - len(R.SIGNATURE_DHFD)) + corps


def enreg_alias(alias, chemin, longueur=350):
    """Enregistrement `Y` : alias de +1 a +32, chemin a partir de +33."""
    return b"Y" + champ(alias, 32) + champ(chemin, longueur - 33)


def enreg_serveur(nom, chemin="", type_=4, numero=60, longueur=508):
    """Enregistrement `C` : forme relevee sur un poste (nom +6, type +70, chemin +172)."""
    e = (b"C" + (" %2d" % numero).encode() + bytes([numero]) + b"\x00"
         + champ(nom, 64) + bytes([type_]) + b"  \x04    \x00\x00"
         + champ("Base de donnees", 60) + champ(nom, 32))
    return (e + champ(chemin, max(0, longueur - len(e))))[:longueur]


def ecrire(dossier, nom, contenu):
    p = Path(dossier) / nom
    p.write_bytes(contenu)
    return p


with tempfile.TemporaryDirectory() as tmp:
    print("=== Le format .dhfd ===")
    donnees = dhfd(enreg_alias("specifs", "D:\\Specifs"), enreg_serveur("BASE_A"))
    recs = R.lire_enregistrements_dhfd(donnees)
    cas("format : les enregistrements sont decoupes, types dans le 1er octet",
        recs is not None and [r[:1] for r in recs] == [b"Y", b"C"], "%r" % recs)
    cas("format : sans la signature, le fichier est REFUSE (None), pas lu au hasard",
        R.lire_enregistrements_dhfd(b"X" + donnees[1:]) is None)
    cas("format : une chaine qui ne tombe pas sur la fin exacte est REFUSEE",
        R.lire_enregistrements_dhfd(donnees + b"\x00") is None)
    cas("format : une longueur qui deborde est REFUSEE",
        R.lire_enregistrements_dhfd(donnees[:-3]) is None)

    print("\n=== R-4 : alias de chemin (enregistrements Y) ===")
    f = ecrire(tmp, "fconfig.dhfd", dhfd(
        enreg_alias("vx13", "C:\\Divalto\\Version X.13"),
        # 300 octets : l'octet bas de sa longueur vaut 0x2C, pas 0x5E -- l'ancienne
        # lecture, qui cherchait `^Y`, ne le voyait pas.
        enreg_alias("specifs", "D:\\Specifs Clients\\Projet", longueur=300),
        b" " + enreg_alias("ancien", "E:\\Perime")[1:],       # type espace : ignore
    ))
    r = R.fconfig_alias_lookup(f, "vx13")
    cas("R-4 : un alias est resolu, espaces du chemin conserves",
        r.get("path") == "C:\\Divalto\\Version X.13", "%r" % r)
    r = R.fconfig_alias_lookup(f, "SPECIFS")
    cas("R-4 : un enregistrement de 300 octets est lu aussi (piege de l'octet ^)",
        r.get("path") == "D:\\Specifs Clients\\Projet", "%r" % r)
    cas("R-4 : un enregistrement de type espace n'est jamais lu",
        "error" in R.fconfig_alias_lookup(f, "ancien"))
    cas("R-4 : un alias absent rend une erreur, pas un chemin",
        "error" in R.fconfig_alias_lookup(f, "absent"))

    print("\n=== R-8 : bases SQL (enregistrements C, cle B) ===")
    f = ecrire(tmp, "fconfig.dhfd", dhfd(
        enreg_serveur("BASE_A", "D:\\Bases\\BASE_A", numero=40),
        enreg_serveur("BASE_VIDE", "", numero=41),
        enreg_serveur("DOUBLE", "D:\\X", numero=42), enreg_serveur("DOUBLE", "D:\\Y", numero=43),
        enreg_serveur("XLANSRV", "", type_=3, numero=63),
        enreg_serveur("DISQUE", "", type_=1, numero=10, longueur=254),
        b" " + enreg_serveur("BASE_SUPPRIMEE", "D:\\Z", numero=44)[1:],
    ))
    r = R.fconfig_sql_lookup(f, "base_a")
    cas("R-8 : le chemin de la base est lu a +172",
        r.get("found") and r.get("sqlpath") == "D:\\Bases\\BASE_A", "%r" % r)
    r = R.fconfig_sql_lookup(f, "BASE_VIDE")
    cas("R-8 : chemin vide -> trouve, sqlpath vide (le repli revient a l'appelant)",
        r.get("found") and r.get("sqlpath") == "", "%r" % r)
    cas("R-8 : une base declaree deux fois est REFUSEE, pas choisie au hasard",
        "error" in R.fconfig_sql_lookup(f, "DOUBLE"))
    cas("R-8 : un serveur qui n'est pas une base SQL (type 3) n'est pas pris pour une base",
        "error" in R.fconfig_sql_lookup(f, "XLANSRV"))
    cas("R-8 : un serveur de 254 octets (type 1) n'est pas pris pour une base",
        "error" in R.fconfig_sql_lookup(f, "DISQUE"))
    cas("R-8 : un enregistrement de type espace n'est jamais lu",
        "error" in R.fconfig_sql_lookup(f, "BASE_SUPPRIMEE"))

    print("\n=== R-7 -> R-8 : resolve_sql_url ===")
    r = R.resolve_sql_url("//localhost/BASE_A", {}, f, "C:\\Divalto")
    cas("resolve : absente de divaltoserver.cfg -> resolue par fconfig",
        r.get("source") == "fconfig" and r.get("resolved") == "D:\\Bases\\BASE_A", "%r" % r)
    r = R.resolve_sql_url("//localhost/BASE_VIDE", {}, f, "C:\\Divalto")
    cas("resolve : chemin vide dans fconfig -> <DIVA_ROOT>/<base>/, comme en R-7",
        r.get("source") == "fallback_diva_root"
        and r.get("resolved") == str(Path("C:\\Divalto") / "BASE_VIDE"), "%r" % r)
    r = R.resolve_sql_url("//localhost/INCONNUE", {}, f, "C:\\Divalto")
    cas("resolve : absente des deux -> erreur qui le dit, sans chemin invente",
        "error" in r and "fconfig" in r["error"] and "resolved" not in r, "%r" % r)
    r = R.resolve_sql_url("//localhost/BASE_A", {"base_a": {"sqlpath": "E:\\Cfg"}}, f, "C:\\Divalto")
    cas("resolve : divaltoserver.cfg reste prioritaire sur fconfig",
        r.get("source") == "cfg" and r.get("resolved") == "E:\\Cfg", "%r" % r)

    print("\n=== R-9 : BCONNECT de fhsql.dhfd ===")
    vieux = b" " + b"CONNECT DSN=Vieux;DATABASE=PERIMEE;".ljust(1019, b" ")
    bon = b"B" + b"CONNECT DSN=BaseDivalto;DATABASE=BONNE;".ljust(1019, b" ")
    f = ecrire(tmp, "fhsql.dhfd", dhfd(b"A" + b" " * 1019, vieux, bon))
    r = R.parse_bconnect_from_fhsql(f)
    cas("R-9 : la chaine d'un enregistrement de type espace n'est pas lue",
        r.get("database") == "BONNE", "%r" % r)
    f = ecrire(tmp, "fhsql.dhfd", b"pas un dhfd CONNECT DSN=X;DATABASE=Y;")
    cas("R-9 : un fichier hors format est refuse, sa chaine n'est pas prise",
        "error" in R.parse_bconnect_from_fhsql(f))

print("\n=== R-10 : DSN ODBC (registre simule) ===")


class _Cle:
    def __init__(self, valeurs):
        self.valeurs = valeurs

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _FauxWinreg:
    """Le registre d'un poste : un DSN declare en 32 bits seulement (vue WOW6432Node)."""
    HKEY_LOCAL_MACHINE, HKEY_CURRENT_USER = "HKLM", "HKCU"

    def OpenKey(self, racine, sous_cle):
        if racine == "HKLM" and "WOW6432Node" in sous_cle and sous_cle.endswith("\\BaseTest"):
            return _Cle([("Server", "localhost\\instance"), ("Database", "BASE_T"),
                         ("PWD", "secret")])
        raise FileNotFoundError(sous_cle)

    def EnumValue(self, cle, i):
        if i >= len(cle.valeurs):
            raise OSError("fin")
        nom, valeur = cle.valeurs[i]
        return nom, valeur, 1


# Le defaut garde : les emplacements du registre etaient etiquetes "32-bit" quand le
# resultat attend "32bit" -- tout DSN trouve faisait planter R-10 (KeyError).
_vrai = (R._HAS_WINREG, getattr(R, "winreg", None))
R._HAS_WINREG, R.winreg = True, _FauxWinreg()
try:
    try:
        r = R.read_odbc_dsn("BaseTest")
    except Exception as exc:          # le plantage d'avant doit tomber en ECHEC, pas en crash
        r = {"exception": repr(exc)}
finally:
    R._HAS_WINREG, R.winreg = _vrai
cas("R-10 : un DSN trouve en 32 bits est rendu sous `32bit`, sans planter",
    (r.get("32bit") or {}).get("Database") == "BASE_T" and r.get("64bit") is None, "%r" % r)
cas("R-10 : le mot de passe du DSN est masque",
    (r.get("32bit") or {}).get("PWD") == "<REDACTED>", "%r" % r)


class _VerrouExclusif:
    """Un fichier ouvert par un autre programme en mode de partage 0 (Windows) : sa
    lecture leve PermissionError -- le cas d'un fconfig.dhfd tenu par Harmony."""

    def __init__(self, chemin):
        import ctypes
        from ctypes import wintypes
        self._k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._k32.CreateFileW.restype = wintypes.HANDLE
        self._k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                          wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD,
                                          wintypes.HANDLE]
        self._k32.CloseHandle.argtypes = [wintypes.HANDLE]
        # GENERIC_READ, aucun partage, OPEN_EXISTING
        self.h = self._k32.CreateFileW(str(chemin), 0x80000000, 0, None, 3, 0x80, None)

    def liberer(self):
        if self.h:
            self._k32.CloseHandle(self.h)
            self.h = None


def _executer_cli(module, argv, info):
    """Lance main() d'un CLI du skill, poste simule : rend (code, json | None)."""
    import importlib
    import io as _io
    mod = importlib.import_module(module)
    mod.discover_diva_root = lambda: info
    vrai, tampon, code = sys.stdout, _io.StringIO(), None
    sys.argv, sys.stdout = argv, tampon
    try:
        mod.main()
    except SystemExit as e:
        code = e.code
    finally:
        sys.stdout = vrai
    try:
        return code, json.loads(tampon.getvalue())
    except ValueError:
        return code, None


import json  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    print("\n=== R-4 : le refus arrive au DERNIER niveau (pas « alias non trouve ») ===")
    hors = ecrire(tmp, "fconfig_hors.dhfd", b"ceci n'est pas un dhfd" + b" " * 2000)
    r = R.resolve_harmony_path("/specifs/ws/", {}, hors, "C:\\Divalto")
    cas("R-4 : fconfig hors format -> le refus de format est DIT par resolve_harmony_path",
        "error" in r and "format .dhfd attendu" in r["error"] and "resolved" not in r,
        "%r" % r)
    cas("R-4 : ... et le message trompeur « non trouve ... ni fconfig » n'est plus rendu",
        "ni fconfig" not in r.get("error", ""), "%r" % r)
    absent = Path(tmp) / "fconfig_absent.dhfd"
    r = R.resolve_harmony_path("/specifs/ws/", {}, absent, "C:\\Divalto")
    cas("R-4 : fconfig absent -> dit introuvable, pas « alias non trouve »",
        "error" in r and "introuvable" in r["error"], "%r" % r)
    lisible = ecrire(tmp, "fconfig_lisible.dhfd", dhfd(enreg_alias("vx13", "C:\\X13")))
    r = R.resolve_harmony_path("/specifs/ws/", {}, lisible, "C:\\Divalto")
    cas("R-4 : garde -- alias absent d'un fconfig LISIBLE : « non trouve », sans parler de format",
        "error" in r and "non trouve" in r["error"] and "format" not in r["error"], "%r" % r)

    if os.name == "nt":
        verrou = _VerrouExclusif(lisible)
        try:
            try:
                r4 = R.resolve_harmony_path("/vx13/", {}, lisible, "C:\\Divalto")
            except Exception as exc:
                r4 = {"exception": repr(exc)}
            try:
                r8 = R.fconfig_sql_lookup(lisible, "BASE_A")
            except Exception as exc:
                r8 = {"exception": repr(exc)}
        finally:
            verrou.liberer()
        # « une erreur » ne suffit pas : la page promet que le message DIT que le
        # fichier n'a pas ete lu, et « jamais « alias non trouve » » pour ce cas. Un
        # refus qui retombe sur « alias non trouve » enverrait le partenaire corriger
        # un alias correct.
        cas("R-4 : fconfig verrouille -> le message dit que le fichier n'a pas ete lu",
            "exception" not in r4 and "resolved" not in r4
            and "n'a pas pu etre lu" in r4.get("error", "")
            and "non trouve" not in r4.get("error", ""), "%r" % r4)
        cas("R-8 : fconfig verrouille -> le message dit que le fichier n'a pas ete lu",
            "exception" not in r8 and "n'a pas pu etre lu" in r8.get("error", "")
            and "non trouve" not in r8.get("error", ""), "%r" % r8)
    else:
        print("  SAUTE : verrou de partage (Windows)")

    # le dernier niveau, c'est la sortie des CLI que le partenaire lance
    ws = Path(tmp) / "ws"
    ws.mkdir()
    impl = ws / "implicite.txt"
    impl.write_bytes(b"/specifs/ws/\r\n")
    info = {"diva_root": str(Path(tmp) / "Divalto"), "fconfig_dhfd": str(hors),
            "source": "simule"}
    code, sortie = _executer_cli("find_canonical_file",
                                 ["x", "--implicit", str(impl), "--file", "a.dhsp",
                                  "--confirmed-by-user"], info)
    erreurs = [sp.get("error", "") for sp in (sortie or {}).get("search_path", [])]
    cas("CLI find_canonical_file : la sortie porte le refus de format de fconfig",
        any("format .dhfd attendu" in e for e in erreurs), "%r" % erreurs)
    code, sortie = _executer_cli("check_workspace_coherence",
                                 ["x", "--workspace", str(ws), "--implicit", str(impl),
                                  "--confirmed-by-user"], info)
    msgs = [f.get("message", "") for f in (sortie or {}).get("findings", [])]
    cas("CLI check_workspace_coherence : un constat porte le refus de format de fconfig",
        any("format .dhfd attendu" in m for m in msgs), "%r" % msgs[:3])

    print("\n=== R-4 : un alias declare deux fois ===")
    f = ecrire(tmp, "fconfig_double.dhfd", dhfd(
        enreg_alias("specifs", "D:\\Premier"), enreg_alias("SPECIFS", "E:\\Second"),
        enreg_alias("vx13", "C:\\X13"), enreg_alias("VX13", "C:\\X13")))
    r = R.fconfig_alias_lookup(f, "specifs")
    cas("R-4 : deux chemins DIFFERENTS pour un alias -> refus, pas le premier au hasard",
        "error" in r and "path" not in r and "2 fois" in r["error"], "%r" % r)
    r = R.resolve_harmony_path("/specifs/ws/", {}, f, "C:\\Divalto")
    cas("R-4 : ... et ce refus arrive aussi au dernier niveau",
        "error" in r and "2 fois" in r["error"] and "resolved" not in r, "%r" % r)
    r = R.fconfig_alias_lookup(f, "vx13")
    cas("R-4 : garde -- deux fois le MEME chemin n'est pas une ambiguite",
        r.get("path") == "C:\\X13", "%r" % r)

    print("\n=== R-8 : le type de serveur se filtre AVANT le controle de doublon ===")
    f = ecrire(tmp, "fconfig_types.dhfd", dhfd(
        # un serveur xlan (type 3) et une base (type 4) du meme nom. Mesure sur un poste :
        # les vrais enregistrements de type 3 ont un nom VIDE a +6 -- ce cas est defensif.
        enreg_serveur("SRV1", "", type_=3, numero=63),
        enreg_serveur("SRV1", "D:\\Bases\\SRV1", numero=40)))
    r = R.fconfig_sql_lookup(f, "SRV1")
    cas("R-8 : un serveur non-base homonyme n'en fait pas une base « declaree 2 fois »",
        r.get("found") and r.get("sqlpath") == "D:\\Bases\\SRV1", "%r" % r)

    print("\n=== R-9 : plusieurs BCONNECT distincts ===")
    a = b"B" + b"CONNECT DSN=Base1;DATABASE=UNE;".ljust(1019, b" ")
    b = b"B" + b"CONNECT DSN=Base2;DATABASE=AUTRE;".ljust(1019, b" ")
    f = ecrire(tmp, "fhsql_deux.dhfd", dhfd(a, b))
    r = R.parse_bconnect_from_fhsql(f)
    cas("R-9 : deux chaines BCONNECT distinctes -> refus (on ne prend pas la premiere)",
        "error" in r and "distinct" in r["error"], "%r" % r)
    f = ecrire(tmp, "fhsql_meme.dhfd", dhfd(a, a))
    cas("R-9 : garde -- deux fois la meme chaine n'est pas une ambiguite",
        R.parse_bconnect_from_fhsql(f).get("database") == "UNE")

    print("\n=== Les bornes des champs (les mutants qui survivaient) ===")
    alias32 = "a" * 31 + "Z"
    f = ecrire(tmp, "fconfig_bornes.dhfd", dhfd(
        enreg_alias(alias32, "D:\\Chemin32"),
        b"Y" + champ("nulle", 32) + b"D:\\Propre\x00reste parasite".ljust(317, b" "),
        enreg_alias("r\u00e9pertoire", "D:\\Donn\u00e9es\\Soci\u00e9t\u00e9")))
    r = R.fconfig_alias_lookup(f, alias32)
    cas("R-4 : un alias de 32 caracteres -- l'alias finit a +32, le chemin commence a +33",
        r.get("path") == "D:\\Chemin32", "%r" % r)
    cas("R-4 : un champ termine par NUL est coupe au NUL",
        R.fconfig_alias_lookup(f, "nulle").get("path") == "D:\\Propre",
        "%r" % R.fconfig_alias_lookup(f, "nulle"))
    cas("R-4 : alias et chemin accentues, decodes en ISO-8859-1",
        R.fconfig_alias_lookup(f, "r\u00e9pertoire").get("path")
        == "D:\\Donn\u00e9es\\Soci\u00e9t\u00e9", "%r" % R.fconfig_alias_lookup(f, "r\u00e9pertoire"))
    nom64 = "B" * 63 + "Z"
    s = bytearray(enreg_serveur(nom64, "D:\\Bases\\Longue", numero=40))
    s[171] = ord("X")                      # l'octet qui precede le chemin n'en fait pas partie
    f = ecrire(tmp, "fconfig_bornes_c.dhfd", dhfd(bytes(s)))
    r = R.fconfig_sql_lookup(f, nom64)
    cas("R-8 : un nom de 64 caracteres est lu en entier (+6 a +70)",
        r.get("found") is True, "%r" % r)
    cas("R-8 : le chemin commence a +172 -- l'octet de +171 n'en fait pas partie",
        r.get("sqlpath") == "D:\\Bases\\Longue", "%r" % r)
    entete = R.SIGNATURE_DHFD + b"\x00" * (R.ENTETE_DHFD - len(R.SIGNATURE_DHFD))
    cas("format : un fichier reduit a l'en-tete est lu (0 enregistrement), pas refuse",
        R.lire_enregistrements_dhfd(entete) == [])
    cas("format : un enregistrement de longueur nulle est REFUSE",
        R.lire_enregistrements_dhfd(entete + b"\x00\x00" + dhfd(enreg_alias("x", "y"))[1024:])
        is None)


# ------------------------------------------------------------------ poste reel
print("\n=== Poste reel (saute sans installation Divalto) ===")
racine = R.discover_diva_root()
chemin = racine.get("fconfig_dhfd")
if not chemin or not Path(chemin).is_file():
    print("  SAUTE : fconfig.dhfd introuvable par le registre")
else:
    recs = R.lire_enregistrements_dhfd(Path(chemin).read_bytes())
    cas("poste : fconfig.dhfd se lit au format mesure, jusqu'a la fin exacte",
        recs is not None, chemin)
    alias = [R._champ(e, 1, 33) for e in (recs or []) if e[:1] == b"Y"]
    cas("poste : chaque alias de chemin se resout",
        all(R.fconfig_alias_lookup(Path(chemin), a).get("path") for a in alias if a),
        "%d alias" % len(alias))
    # Comparer au champ BORNE, pas seulement a « un chemin non vide » : une lecture qui
    # decalerait le debut du chemin passerait sinon avec le vrai fichier.
    ecarts_poste = sum(1 for e in (recs or []) if e[:1] == b"Y" and R._champ(e, 1, 33)
                       and R.fconfig_alias_lookup(Path(chemin), R._champ(e, 1, 33)).get("path")
                       != R._champ(e, 33))
    cas("poste : le chemin rendu est exactement le champ lu a +33",
        ecarts_poste == 0, "%d alias en ecart" % ecarts_poste)

echecs = [n for n, ok, _ in RESULTATS if not ok]
print("\n%d/%d cas OK" % (len(RESULTATS) - len(echecs), len(RESULTATS)))
sys.exit(1 if echecs else 0)
