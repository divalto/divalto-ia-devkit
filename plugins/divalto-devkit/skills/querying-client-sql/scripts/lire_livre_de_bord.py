#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""lire_livre_de_bord -- relire le livre de bord (table SQL `M8`) d'une base Divalto, en LECTURE SEULE.

Le livre de bord est la table `M8` de la base, comme les autres tables : le dictionnaire `a5dd.dhsd`
porte la base `A5flog` (le nom que donne le code) avec une seule table, `M8`. Detail :
`reference/livre-de-bord.md`.

Le script lit `dbo.M8` par `sqlcmd`, dans l'ordre du standard (`LOGDH DESC, M8_ID DESC`), avec des
filtres facultatifs :

  --prefixe TEXTE   debut du texte de la trace (`LOGTXT`), compare caractere pour caractere :
                    sensible a la casse et aux accents, `%` et `_` n'y sont pas des jokers
  --depuis  DATE    horodatage minimal (`LOGDH >=`), `AAAA-MM-JJ` ou `AAAA-MM-JJ HH:MM[:SS[.fffffff]]`
                    (`T` ou espace) : la forme que la sortie affiche se recopie telle quelle
  --applic  CODE    application (`APPLIC`), egalite exacte
  --limite  N       nombre de lignes rendues, les plus recentes (defaut 50, de 1 a 10000)

Il ne filtre JAMAIS sur le niveau d'alerte : les lignes de tous les niveaux sont rendues, et le
resume compte les lignes de chaque niveau (sur tout le filtre, sans la limite), du plus critique au
moins critique -- 3 erreur, 2 avertissement, 1 information, toujours affiches -- puis 4 question et
toute autre valeur, si elles apparaissent.

Posture -- celle de `check_table_scope.py` :
  * `--server`, `--database` et `-E` sont obligatoires et n'ont pas de valeur par defaut : la base
    se choisit, elle ne se devine pas ;
  * authentification Windows seule : aucun mot de passe n'entre sur la ligne de commande. Une base en
    authentification SQL se relit avec les requetes de la page, dans la session du collaborateur ;
  * `-l` borne le delai de connexion ;
  * chaque requete passe une garde de lecture seule avant l'envoi (copie de la garde de
    `verify_synchro.py`, skill `syncing-diva-sql`) ; aucune option n'ecrit ni ne purge (la purge se
    decrit : `reference/sql-client-ecriture.md`, gabarit `DELETE`).

Decodage : chaque colonne texte est convertie par SQL Server en hexadecimal de son texte UTF-16, puis
decodee ici. La sortie console de `sqlcmd` change d'encodage d'un lancement a l'autre ; l'hexadecimal
est de l'ASCII, il arrive toujours entier et juste.

Sortie : texte (defaut) ou JSON (`--json`, ASCII). Codes de sortie : 0 = lu (meme sans ligne),
2 = lecture impossible (arguments, sqlcmd, connexion, table `M8` absente de la base).
"""

import argparse
import datetime
import json
import re
import subprocess
import sys

TABLE = "M8"
ORDRE = "LOGDH DESC, M8_ID DESC"
NIVEAUX_TOUJOURS_AFFICHES = (3, 2, 1)
# Les noms des niveaux d'alerte : d'apres un extrait de code DIVA
# (Switch2 nivalerte : 1 MB_ICONINFORMATION, 2 MB_ICONEXCLAMATION, 3 MB_ICONSTOP,
# 4 MB_YESNO+MB_ICONQUESTION ; extrait absent des sources livrees). 3, 2, 1 vont du plus critique au moins
# critique ; 4 (question) n'a pas de rang dans cette echelle et vient apres.
NOMS_NIVEAUX = {3: "erreur", 2: "avertissement", 1: "information", 4: "question"}
LIMITE_DEFAUT = 50
LIMITE_MAX = 10000
SEPARATEUR = "|"

# Delai de connexion de sqlcmd (`-l`, en secondes). La regle est celle de la joignabilite SQL du skill
# `understanding-integrator-workspace` (5 s en local, 15 s au plus a distance).
TIMEOUT_CONNEXION = 15
TIMEOUT_REQUETE = 120

# Colonnes lues, dans l'ordre de la sortie. `texte` : colonne `char`, convertie en hexadecimal.
COLONNES = (
    ("M8_ID", "entier"),
    ("LOGDH", "horodatage"),
    ("APPLIC", "texte"),
    ("NIVALERTE", "entier"),
    ("USERX", "texte"),
    ("TACHE", "texte"),
    ("PRG", "texte"),
    ("DOS", "texte"),
    ("ERRNUM", "entier"),
    ("LOGTXT", "texte"),
)

APPLIC = re.compile(r"^[A-Za-z0-9_]{1,8}\Z")

# --- garde de lecture seule -------------------------------------------------------------------------
# Copie (vendoring) de la garde de `verify_synchro.py`, skill `syncing-diva-sql` : un script livre
# n'importe pas le script d'un autre skill. Liste BLANCHE : ce qui n'est pas UN SELECT ne part pas.
ECRITURE = re.compile(
    r"(?i)(?<![\w@])(insert|update|delete|merge|truncate|create|alter|drop|"
    r"grant|revoke|deny|exec|execute|backup|restore|shutdown|into|kill|dbcc|waitfor|"
    r"disable|enable|reconfigure|checkpoint|openrowset|opendatasource|openquery|"
    r"writetext|updatetext|receive|send|next\s+value\s+for|sp_\w+|xp_\w+)(?![\w])"
)
LITTERAL = re.compile(r"'(?:[^']|'')*'")
COMMENTAIRE = re.compile(r"/\*|\*/|--")
MOT_SELECT = re.compile(r"(?i)(?<![\w])SELECT(?![\w])")


def _fail(msg):
    print("[ERREUR] " + msg, file=sys.stderr)
    sys.exit(2)


def refuser_si_ecriture(requete):
    """Derniere barriere avant l'envoi : un seul SELECT, sans commentaire, sans `;`, sans mot-cle
    d'ecriture hors des litteraux."""
    corps = requete.replace("SET NOCOUNT ON;", "", 1).strip()
    if not corps.upper().startswith("SELECT"):
        _fail("Requete refusee (ne commence pas par SELECT) : %r" % requete[:120])
    trouve = COMMENTAIRE.search(corps)
    if trouve:
        _fail("Requete refusee (commentaire %r) : %r" % (trouve.group(0), requete[:120]))
    hors_litteraux = LITTERAL.sub("''", corps)
    if len(MOT_SELECT.findall(hors_litteraux)) > 1:
        _fail("Requete refusee (plus d'un SELECT) : %r" % requete[:120])
    if ";" in hors_litteraux:
        _fail("Requete refusee (plus d'une instruction) : %r" % requete[:120])
    trouve = ECRITURE.search(hors_litteraux)
    if trouve:
        _fail("Requete refusee (mot-cle d'ecriture %r) : %r" % (trouve.group(1), requete[:120]))


# --- construction des requetes ----------------------------------------------------------------------

def hexa_texte(colonne):
    """Le texte de la colonne, sans ses blancs de fin, en hexadecimal de son UTF-16 (ASCII seul)."""
    return ("ISNULL(CONVERT(varchar(8000), CONVERT(varbinary(4000), RTRIM(CONVERT(nvarchar(2000), %s))), 2), '')"
            % colonne)


def expression(colonne, nature):
    if nature == "texte":
        return hexa_texte(colonne)
    if nature == "horodatage":
        # LOGDH est la seule colonne de M8 qui admet NULL (INFORMATION_SCHEMA.COLUMNS, deux bases X.13).
        return "ISNULL(CONVERT(varchar(27), %s, 126), '')" % colonne
    return "CONVERT(varchar(20), CONVERT(bigint, %s))" % colonne


DEPUIS = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2})(?::(\d{2})(?:\.(\d{1,7}))?)?)?\Z")


def lire_depuis(valeur):
    """`AAAA-MM-JJ` ou `AAAA-MM-JJ HH:MM[:SS[.fffffff]]` (`T` ou espace) -> horodatage ISO, verifie.

    `LOGDH` est un `datetime2` : la sortie l'affiche avec jusqu'a 7 decimales. Ces decimales sont gardees
    telles quelles (Python n'en porte que 6) : une date recopiee de la sortie retrouve sa ligne."""
    m = DEPUIS.match(valeur.strip())
    if not m:
        _fail("--depuis illisible : %r. Attendu AAAA-MM-JJ ou AAAA-MM-JJ HH:MM[:SS[.fffffff]]." % valeur)
    a, mo, j, h, mi, s, frac = m.groups()
    try:
        d = datetime.datetime(int(a), int(mo), int(j), int(h or 0), int(mi or 0), int(s or 0))
    except ValueError:
        _fail("--depuis : date ou heure impossible : %r." % valeur)
    return d.strftime("%Y-%m-%dT%H:%M:%S") + ("." + frac if frac else "")


def clauses(prefixe, depuis, applic):
    """Les conditions du WHERE. Aucune valeur saisie n'entre en clair dans la requete : le prefixe
    passe en hexadecimal UTF-16 (ni joker, ni guillemet, ni encodage de ligne de commande), la date est
    celle que `lire_depuis` a reecrite et verifiee, l'application est validee comme un code."""
    c = []
    if prefixe:
        c.append("CONVERT(varbinary(4000), CONVERT(nvarchar(2000), LEFT(LOGTXT, %d))) = 0x%s"
                 % (len(prefixe), prefixe.encode("utf-16-le").hex().upper()))
    if depuis is not None:
        if not DEPUIS.match(depuis):
            _fail("horodatage non verifie : %r" % depuis)
        c.append("LOGDH >= CONVERT(datetime2, '%s', 126)" % depuis)
    if applic:
        c.append("APPLIC = '%s'" % applic)
    return (" WHERE " + " AND ".join(c)) if c else ""


def requete_existence():
    return ("SET NOCOUNT ON; SELECT COUNT(*) FROM INFORMATION_SCHEMA.TABLES "
            "WHERE TABLE_SCHEMA = 'dbo' AND TABLE_NAME = '%s'" % TABLE)


def requete_niveaux(where):
    return ("SET NOCOUNT ON; SELECT CONVERT(varchar(20), CONVERT(bigint, NIVALERTE)), COUNT(*) "
            "FROM dbo.%s%s GROUP BY NIVALERTE ORDER BY NIVALERTE DESC" % (TABLE, where))


def requete_lignes(where, limite):
    cols = ", ".join(expression(c, n) for c, n in COLONNES)
    return ("SET NOCOUNT ON; SELECT TOP (%d) %s FROM dbo.%s%s ORDER BY %s"
            % (limite, cols, TABLE, where, ORDRE))


# --- execution --------------------------------------------------------------------------------------

def _sqlcmd(cmd):
    """Point d'injection des tests : une suite hors base remplace cette fonction."""
    return subprocess.run(cmd, capture_output=True, timeout=TIMEOUT_REQUETE, stdin=subprocess.DEVNULL)


def executer(serveur, base, requete, colonnes):
    """Lance UNE requete en lecture seule et rend ses lignes, chacune decoupee en `colonnes` champs."""
    refuser_si_ecriture(requete)
    cmd = ["sqlcmd", "-S", serveur, "-d", base, "-E", "-l", str(TIMEOUT_CONNEXION), "-b",
           "-h", "-1", "-W", "-s", SEPARATEUR, "-Q", requete]
    try:
        proc = _sqlcmd(cmd)
    except FileNotFoundError:
        _fail("sqlcmd introuvable dans le PATH (outils en ligne de commande SQL Server).")
    except subprocess.TimeoutExpired:
        _fail("delai depasse (%d s) sur %s / %s." % (TIMEOUT_REQUETE, serveur, base))
    if proc.returncode != 0:
        brut = (proc.stderr or b"") + (proc.stdout or b"")
        _fail("sqlcmd a echoue (code %d) : %s" % (proc.returncode,
                                                   brut.decode("ascii", "replace").strip()[:400]))
    try:
        sortie = (proc.stdout or b"").decode("ascii")
    except UnicodeDecodeError:
        _fail("sortie sqlcmd inattendue : un octet non ASCII dans une sortie censee n'en porter aucun.")
    lignes = []
    for brute in sortie.splitlines():
        if not brute.strip():
            continue
        champs = brute.split(SEPARATEUR)
        if len(champs) != colonnes:
            _fail("sortie sqlcmd illisible : %d champ(s) au lieu de %d : %r" % (len(champs), colonnes, brute[:120]))
        lignes.append([x.strip() for x in champs])
    return lignes


def decoder_texte(hexa):
    try:
        return bytes.fromhex(hexa).decode("utf-16-le")
    except ValueError:
        _fail("texte illisible dans la sortie sqlcmd : %r" % hexa[:60])


def entier(valeur):
    try:
        return int(valeur)
    except ValueError:
        _fail("valeur numerique illisible : %r" % valeur)


def lire(serveur, base, prefixe=None, depuis=None, applic=None, limite=LIMITE_DEFAUT):
    existe = executer(serveur, base, requete_existence(), 1)
    if len(existe) != 1:
        _fail("reponse inattendue a la recherche de la table dbo.%s : %r" % (TABLE, existe[:3]))
    if entier(existe[0][0]) == 0:
        _fail("la table dbo.%s est absente de %s / %s : ce n'est pas la base d'un dossier ERP Divalto "
              "(verifier --database)." % (TABLE, serveur, base))
    where = clauses(prefixe, depuis, applic)
    comptes = {entier(niv): entier(nb) for niv, nb in executer(serveur, base, requete_niveaux(where), 2)}
    # 3, 2, 1 toujours, du plus critique au moins critique ; puis 4 (question) et toute autre valeur rencontree.
    autres = sorted(set(comptes) - set(NIVEAUX_TOUJOURS_AFFICHES), key=lambda k: (k not in NOMS_NIVEAUX, -k))
    ordre = list(NIVEAUX_TOUJOURS_AFFICHES) + autres
    par_niveau = [{"nivalerte": k, "niveau": NOMS_NIVEAUX.get(k), "lignes": comptes.get(k, 0)} for k in ordre]
    lignes = []
    for champs in executer(serveur, base, requete_lignes(where, limite), len(COLONNES)):
        ligne = {}
        for (col, nature), valeur in zip(COLONNES, champs):
            if nature == "texte":
                ligne[col] = decoder_texte(valeur)
            elif nature == "entier":
                ligne[col] = entier(valeur)
            else:
                ligne[col] = valeur or None
        ligne["niveau"] = NOMS_NIVEAUX.get(ligne["NIVALERTE"])
        lignes.append(ligne)
    total = sum(comptes.values())
    return {
        "serveur": serveur,
        "base": base,
        "table": "dbo." + TABLE,
        "ordre": ORDRE,
        "filtres": {
            "prefixe": prefixe,
            "depuis": depuis,
            "applic": applic,
            "niveau": None,
        },
        "limite": limite,
        "lignes_du_filtre": total,
        "lignes_rendues": len(lignes),
        "tronque": total > len(lignes),
        "par_niveau": par_niveau,
        "lignes": lignes,
    }


def afficher(r):
    f = r["filtres"]
    print("Livre de bord %s -- %s / %s" % (r["table"], r["serveur"], r["base"]))
    print("Filtres : prefixe=%r depuis=%s applic=%s ; aucun filtre de niveau"
          % (f["prefixe"], f["depuis"] or "-", f["applic"] or "-"))
    print("Lignes par niveau (3, 2, 1 du plus critique au moins critique, puis les autres ; tout le filtre) : " +
          " | ".join("NIVALERTE %d %s : %d" % (p["nivalerte"], p["niveau"] or "?", p["lignes"]) for p in r["par_niveau"]))
    print("%d ligne(s) rendue(s) sur %d, ordre %s%s" % (
        r["lignes_rendues"], r["lignes_du_filtre"], r["ordre"],
        (" -- limite %d atteinte" % r["limite"]) if r["tronque"] else ""))
    for l in r["lignes"]:
        print("%s | %s | %s | %s | niv %s | %s | %s | dos %s | err %s | %s" % (
            l["M8_ID"], l["LOGDH"], l["APPLIC"], l["niveau"] or "?", l["NIVALERTE"], l["USERX"], l["PRG"], l["DOS"],
            l["ERRNUM"], l["LOGTXT"]))


def construire_parser():
    """Les options du script, en un seul endroit (les tests en lisent la liste fermee)."""
    ap = argparse.ArgumentParser(
        description="Relit le livre de bord (table SQL M8) d'une base Divalto, en lecture seule.")
    ap.add_argument("--server", required=True, help="Instance SQL Server (obligatoire, aucune valeur par defaut).")
    ap.add_argument("--database", required=True, help="Base a relire (obligatoire, aucune valeur par defaut).")
    ap.add_argument("-E", "--trusted", action="store_true",
                    help="Authentification Windows -- obligatoire, seule acceptee (aucun mot de passe en clair).")
    ap.add_argument("--prefixe", default=None,
                    help="Debut du texte de la trace (LOGTXT), sensible a la casse et aux accents.")
    ap.add_argument("--depuis", default=None,
                    help="Horodatage minimal : AAAA-MM-JJ ou AAAA-MM-JJ HH:MM[:SS[.fffffff]], comme la sortie l'affiche.")
    ap.add_argument("--applic", default=None, help="Application (APPLIC), egalite exacte.")
    ap.add_argument("--limite", type=int, default=LIMITE_DEFAUT,
                    help="Nombre de lignes rendues, les plus recentes (defaut %d, de 1 a %d)."
                    % (LIMITE_DEFAUT, LIMITE_MAX))
    ap.add_argument("--json", action="store_true", help="Sortie JSON (ASCII).")
    return ap


def main(argv=None):
    args = construire_parser().parse_args(argv)

    if not args.trusted:
        _fail("-E (authentification Windows) est obligatoire. Pour une base en authentification SQL, "
              "relire le livre de bord avec les requetes de reference/livre-de-bord.md, dans la session "
              "sqlcmd du collaborateur : aucun mot de passe sur la ligne de commande de ce script.")
    if not 1 <= args.limite <= LIMITE_MAX:
        _fail("--limite hors plage : %d (de 1 a %d)." % (args.limite, LIMITE_MAX))
    if args.prefixe is not None and not args.prefixe:
        _fail("--prefixe vide : l'omettre pour ne pas filtrer.")
    if args.prefixe and len(args.prefixe) > 200:
        _fail("--prefixe plus long que LOGTXT (200 caracteres).")
    if args.applic is not None and not APPLIC.match(args.applic):
        _fail("--applic invalide : %r (lettres, chiffres, _ ; 8 caracteres au plus)." % args.applic)
    depuis = lire_depuis(args.depuis) if args.depuis else None

    r = lire(args.server, args.database, args.prefixe, depuis, args.applic, args.limite)
    if args.json:
        print(json.dumps(r, ensure_ascii=True, indent=2))
    else:
        if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
        afficher(r)
    return 0


if __name__ == "__main__":
    sys.exit(main())
