#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""`lire_livre_de_bord.py` CONTRE UNE VRAIE BASE -- en lecture seule.

Elle se **saute toute seule** quand aucune base n'est fournie : le poste du partenaire n'a pas
forcement de SQL Server, et aucun nom de base n'est code en dur ici. Les memes regles sont eprouvees
hors base par `test_livre_de_bord.py`.

Fournir la cible par variables d'environnement :

    DIVA_SQL_SERVER      instance, ex. MONPOSTE\\MONINSTANCE   (obligatoire)
    DIVA_SQL_DATABASE    base d'un dossier ERP, qui porte dbo.M8 (obligatoire)

    py querying-client-sql/tests/test_livre_de_bord_base.py

Toutes les requetes emises par le script sont capturees et re-verifiees en fin de suite : chacune est
un seul SELECT, aucune ne porte un ordre d'ecriture. Les requetes de reference de la suite (octets de
`LOGTXT`, comptes) sont des SELECT lances a part.
"""

import importlib.util
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "scripts", "lire_livre_de_bord.py")

SERVEUR = os.environ.get("DIVA_SQL_SERVER")
BASE = os.environ.get("DIVA_SQL_DATABASE")

if not SERVEUR or not BASE:
    print("SAUTEE : DIVA_SQL_SERVER et DIVA_SQL_DATABASE ne sont pas fournis.")
    print("         (suite hors base : test_livre_de_bord.py)")
    sys.exit(0)

if shutil.which("sqlcmd") is None:
    print("SAUTEE : sqlcmd introuvable dans le PATH.")
    sys.exit(0)

spec = importlib.util.spec_from_file_location("lire_livre_de_bord", SCRIPT)
L = importlib.util.module_from_spec(spec)
spec.loader.exec_module(L)

RESULTATS = []
COMMANDES = []
_vrai = L._sqlcmd


def capture(cmd):
    COMMANDES.append(list(cmd))
    return _vrai(cmd)


L._sqlcmd = capture


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition), detail))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom, ("  -- " + detail) if detail and not condition else ""))


def reference(requete):
    """SELECT de reference de la suite, hors du script et hors capture."""
    cmd = ["sqlcmd", "-S", SERVEUR, "-d", BASE, "-E", "-l", "15", "-b", "-h", "-1", "-W", "-s", "|",
           "-Q", "SET NOCOUNT ON; " + requete]
    p = subprocess.run(cmd, capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        raise SystemExit("requete de reference en echec : %s" % (p.stdout + p.stderr).decode("ascii", "replace")[:300])
    return [l.split("|") for l in p.stdout.decode("ascii").splitlines() if l.strip()]


print("=== Base reelle : %s / %s ===" % (SERVEUR, BASE))

r = L.lire(SERVEUR, BASE, limite=L.LIMITE_MAX)
(total,), = reference("SELECT COUNT(*) FROM dbo.M8")
cas("toutes les lignes sont lues (limite maximale)", r["lignes_rendues"] == int(total) or int(total) > L.LIMITE_MAX,
    "%d rendues, %s en base" % (r["lignes_rendues"], total))
cas("le compte par niveau couvre toutes les lignes", sum(p["lignes"] for p in r["par_niveau"]) == int(total))
cas("3 erreur, 2 avertissement, 1 information ouvrent le compte, du plus critique au moins critique",
    [(p["nivalerte"], p["niveau"]) for p in r["par_niveau"]][:3] == [(3, "erreur"), (2, "avertissement"), (1, "information")],
    "%r" % r["par_niveau"])
cas("chaque ligne lue porte le nom de son niveau",
    all(l["niveau"] == L.NOMS_NIVEAUX.get(l["NIVALERTE"]) for l in r["lignes"]))
cle = [(l["LOGDH"] or "", l["M8_ID"]) for l in r["lignes"]]
cas("ordre LOGDH DESC, M8_ID DESC", cle == sorted(cle, reverse=True))

# Aller-retour : un horodatage tel que la sortie l'affiche (decimales comprises) se recopie dans --depuis.
frac = next((l for l in r["lignes"] if l["LOGDH"] and "." in l["LOGDH"]), None)
if frac:
    rd = L.lire(SERVEUR, BASE, depuis=L.lire_depuis(frac["LOGDH"]), limite=L.LIMITE_MAX)
    (n,), = reference("SELECT COUNT(*) FROM dbo.M8 WHERE LOGDH >= CONVERT(datetime2, '%s', 126)" % frac["LOGDH"])
    cas("--depuis %s (recopie de la sortie) retrouve sa ligne, et le COUNT SQL" % frac["LOGDH"],
        frac["M8_ID"] in {l["M8_ID"] for l in rd["lignes"]} and rd["lignes_du_filtre"] == int(n),
        "%d / %s" % (rd["lignes_du_filtre"], n))
else:
    print("      NON CONCLUANT pour l'aller-retour de --depuis : aucun horodatage a decimales dans cette base.")

# Chaque texte rendu est celui que donnent les octets de la colonne, dans la page de code de sa collation.
(cp,), = reference("SELECT COLLATIONPROPERTY(collation_name, 'CodePage') FROM sys.columns "
                   "WHERE object_id = OBJECT_ID('dbo.M8') AND name = 'LOGTXT'")
octets = {int(i): bytes.fromhex(h).decode("cp%s" % cp).rstrip(" ")
          for i, h in reference("SELECT M8_ID, CONVERT(varchar(400), CONVERT(varbinary(200), LOGTXT), 2) FROM dbo.M8")}
ecarts = [l["M8_ID"] for l in r["lignes"] if octets.get(l["M8_ID"]) != l["LOGTXT"]]
non_ascii = sum(1 for l in r["lignes"] if any(ord(c) > 127 for c in l["LOGTXT"]))
cas("chaque LOGTXT rendu = les octets de la colonne (page de code %s)" % cp, not ecarts, "ecarts : %r" % ecarts[:5])
print("      lignes au texte non ASCII : %d (constat, pas un cas)" % non_ascii)
if not non_ascii:
    print("      NON CONCLUANT pour les accents : aucune ligne non ASCII dans cette base.")

for applic in sorted({l["APPLIC"] for l in r["lignes"]})[:3]:
    if not L.APPLIC.match(applic):
        continue
    ra = L.lire(SERVEUR, BASE, applic=applic, limite=L.LIMITE_MAX)
    (n,), = reference("SELECT COUNT(*) FROM dbo.M8 WHERE APPLIC = '%s'" % applic)
    cas("--applic %s = COUNT SQL" % applic, ra["lignes_du_filtre"] == int(n), "%d / %s" % (ra["lignes_du_filtre"], n))

if r["lignes"]:
    pref = r["lignes"][0]["LOGTXT"][:12]
    rp = L.lire(SERVEUR, BASE, prefixe=pref, limite=L.LIMITE_MAX)
    attendu = sum(1 for l in r["lignes"] if l["LOGTXT"].startswith(pref))
    cas("--prefixe = lignes dont le texte commence par ce prefixe", rp["lignes_du_filtre"] == attendu,
        "%d / %d" % (rp["lignes_du_filtre"], attendu))
    if pref.lower() != pref:
        rm = L.lire(SERVEUR, BASE, prefixe=pref.lower(), limite=L.LIMITE_MAX)
        cas("le prefixe est sensible a la casse",
            rm["lignes_du_filtre"] == sum(1 for l in r["lignes"] if l["LOGTXT"].startswith(pref.lower())))
else:
    print("      NON CONCLUANT pour les filtres : la table est vide.")

requetes = [c[c.index("-Q") + 1] for c in COMMANDES]
fautives = [q for q in requetes
            if not q.replace("SET NOCOUNT ON;", "", 1).strip().upper().startswith("SELECT")
            or re.search(r"(?i)\b(insert|update|delete|merge|truncate|drop|alter|create|exec|into)\b",
                         q.replace("SET NOCOUNT ON;", "", 1))]
cas("%d requetes emises par le script, toutes un SELECT sans ordre d'ecriture" % len(requetes),
    requetes and not fautives, "%r" % fautives[:2])

echecs = [n for n, ok, _ in RESULTATS if not ok]
print("\nBILAN : %d/%d cas OK" % (len(RESULTATS) - len(echecs), len(RESULTATS)))
sys.exit(1 if echecs else 0)
