#!/usr/bin/env python3
"""Ecrit/modifie/supprime des enregistrements dans des fichiers ISAM Divalto via DhxIsam64.dll.

Usage:
    py write_isam.py --params-file data.json                     # op par defaut = insert
    py write_isam.py --params-file data.json --op insert
    py write_isam.py --params-file data.json --op update
    py write_isam.py --params-file data.json --op delete
    py write_isam.py --params-file data.json --dry-run
    py write_isam.py --params-file data.json --structure-dir structures/

Operations :
    insert : ecriture d'un nouvel enregistrement (defaut, ne necessite pas de cle)
    update : modification PARTIELLE d'un enregistrement existant (necessite Key + KeyFields) :
             l'enregistrement est relu, seuls les champs fournis dont la valeur change sont
             reecrits ; un champ absent, ou reinjecte tel que read_isam.py l'a rendu, garde
             ses octets.
    delete : suppression d'un enregistrement existant (idem update) ; avec `Rang` a cote de
             `Donnees`, retire le choix de ce rang d'un multi-choix (la structure declare
             `"Rang"`) -- les choix suivants a valeur vide sont renumerotes, et signales.

Une valeur qui ne peut pas s'ecrire (hexadecimal invalide pour un champ `Type: B`, texte
non encodable en windows-1252, deux champs fournis sur les memes octets qui ne disent pas
la meme chose) est REFUSEE :
rien n'est ecrit pour cette entree, `--dry-run` compris.

Horodatage (structure) : un champ `"Horodatage": true` (le `datemc` des multi-choix) recoit
l'heure de l'ecriture, FILETIME en octets de poids fort d'abord, quand il n'est pas fourni.
Si la structure declare `"Redater": "<index>"`, chaque ecriture redate aussi tous les
enregistrements qui partagent la cle de cet index -- tout le multi-choix, comme l'outil
natif ; sauf si l'entree fournit elle-meme la valeur horodatee (une autre entree du lot,
sans date, sur le meme groupe le redate quand meme en entier).

Sauvegarde : `<fichier>.dhfi.devkit.bak` et `<fichier>.dhfd.devkit.bak` (cachees, une par
fichier et par execution) ; une copie `.bak` faite a la main n'est jamais touchee.

Format JSON pour update/delete :
    {
        "Fichier": "...",
        "Structure": "structure_xmenuf_m2.json",
        "Key": "A2",
        "KeyFields": ["Ce", "Reg", "Ordre"],
        "Donnees": {"Ce": "2", "Reg": "ZZZTEST", "Ordre": "10", ...}
    }

Sortie JSON:
    {success: bool, total: int, written: int, skipped: int, backups: [...], redates: [...],
     avertissements: [{file, message}], errors: [{index, file, error_code, message}]}

Exit codes:
    0 = toutes les operations ok
    1 = erreurs partielles
    2 = erreur fatale (DLL absente, params illisible, xisam_begin echoue)
"""

import argparse
import ctypes
import datetime
import json
import os
import struct
import sys


# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

DLL_NAME = "DhxIsam64.dll"
DEFAULT_SYS_DIR = r"C:\divalto\sys"

# --- Resolution du repertoire sys/ de Divalto (emplacement de DhxIsam64.dll) ---------
# Vendoring (copie autonome identique dans chaque skill ISAM) : ne PAS importer le
# resolveur d'un autre skill. Ordre : --dll-path / --sys-dir (CLI, strict) > env
# DIVALTO_SYS_DIR > registre Divalto (HKLM\SOFTWARE\[WOW6432Node\]Divalto\divalto.ini\System
# -> CheminUl1, puis \sys) > fallback C:\divalto\sys. Le chemin en dur sur C: cassait
# toute operation ISAM sur un poste ou Divalto est installe ailleurs (ex. K:\).
# Discipline registre P-C : on lit UNIQUEMENT la valeur CheminUl1 sous les cles documentees.
_DIVA_REG_SUBKEYS = [
    r"SOFTWARE\WOW6432Node\Divalto\divalto.ini\System",
    r"SOFTWARE\Divalto\divalto.ini\System",
]


def _sys_dir_from_registry():
    """Renvoie <CheminUl1>\\sys via le registre Windows, ou None si indisponible."""
    try:
        import winreg
    except ImportError:
        return None
    for subkey in _DIVA_REG_SUBKEYS:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, subkey) as key:
                root, _ = winreg.QueryValueEx(key, "CheminUl1")
        except (FileNotFoundError, OSError):
            continue
        if root:
            return os.path.join(root, "sys")
    return None


def resolve_sys_dir(explicit_sys_dir=None):
    """Repertoire sys/ de Divalto. Override CLI (--sys-dir) honore STRICTEMENT ; sinon
    auto-resolution best-effort : env DIVALTO_SYS_DIR > registre > fallback, en prenant
    le 1er repertoire ou DhxIsam64.dll existe reellement."""
    if explicit_sys_dir:
        return explicit_sys_dir
    dirs = []
    env_dir = os.environ.get("DIVALTO_SYS_DIR")
    if env_dir:
        dirs.append(env_dir)
    reg_dir = _sys_dir_from_registry()
    if reg_dir:
        dirs.append(reg_dir)
    dirs.append(DEFAULT_SYS_DIR)
    for d in dirs:
        if os.path.isfile(os.path.join(d, DLL_NAME)):
            return d
    return dirs[-1]  # aucun existant : fallback (message d'erreur clair a l'appelant)


def resolve_dll_path(explicit_dll=None, explicit_sys_dir=None):
    """Chemin complet de DhxIsam64.dll. --dll-path est honore strictement."""
    if explicit_dll:
        return explicit_dll
    return os.path.join(resolve_sys_dir(explicit_sys_dir), DLL_NAME)


TASK_ID = 15  # defaut ; acquire_task() essaie 15 puis fallback 2..16
TDF_SIZE = 1024
TDF_NAME_OFFSET = 4
OPEN_MODE_SHARED = 0x50
WRITE_MODE = 0x50
ENCODING = "windows-1252"

ERROR_MESSAGES = {
    0: "Succes",
    2: "Fin de fichier / enregistrement absent (E_EOF)",
    3: "Fichier plein (E_OVF)",
    9: "L'enregistrement existe deja (E_EXIST)",
    12: "Erreur d'acces (tache non initialisee ou TDF invalide)",
    20: "Fichier introuvable (E_ABSENT)",
    47: "Erreur de partage (E_SHARE)",
}


# ---------------------------------------------------------------------------
# Chargement DLL
# ---------------------------------------------------------------------------

def load_dll(dll_path):
    """Charge DhxIsam64.dll et configure les signatures ctypes."""
    if not os.path.isfile(dll_path):
        print(f"DLL introuvable : {dll_path}", file=sys.stderr)
        return None

    dll = ctypes.WinDLL(dll_path)

    # xisam_begin(ushort tache) -> short
    dll.xisam_begin.argtypes = [ctypes.c_ushort]
    dll.xisam_begin.restype = ctypes.c_short

    # xisam_end(ushort tache) -> ushort
    dll.xisam_end.argtypes = [ctypes.c_ushort]
    dll.xisam_end.restype = ctypes.c_ushort

    # xisam_topenlong(ushort tache, byte[] tdf, byte[] mode) -> ushort
    dll.xisam_topenlong.argtypes = [
        ctypes.c_ushort,
        ctypes.POINTER(ctypes.c_ubyte),
        ctypes.POINTER(ctypes.c_ubyte),
    ]
    dll.xisam_topenlong.restype = ctypes.c_ushort

    # xisam_twritelong(ushort tache, byte[] tdf, byte[] enreg, ushort lg, byte[] mode) -> ushort
    dll.xisam_twritelong.argtypes = [
        ctypes.c_ushort,
        ctypes.POINTER(ctypes.c_ubyte),
        ctypes.POINTER(ctypes.c_ubyte),
        ctypes.c_ushort,
        ctypes.POINTER(ctypes.c_ubyte),
    ]
    dll.xisam_twritelong.restype = ctypes.c_ushort

    # xisam_tpreadlong -- protected read (positionnement + lecture + reservation)
    dll.xisam_tpreadlong.argtypes = dll.xisam_twritelong.argtypes
    dll.xisam_tpreadlong.restype = ctypes.c_ushort

    # xisam_trewritelong(ushort tache, byte[] tdf, byte[] enreg, ushort lg) -> ushort  (UPDATE)
    dll.xisam_trewritelong.argtypes = [
        ctypes.c_ushort,
        ctypes.POINTER(ctypes.c_ubyte),
        ctypes.POINTER(ctypes.c_ubyte),
        ctypes.c_ushort,
    ]
    dll.xisam_trewritelong.restype = ctypes.c_ushort

    # xisam_tdeletelong(ushort tache, byte[] tdf, byte[] enreg, ushort lg) -> ushort  (DELETE)
    dll.xisam_tdeletelong.argtypes = dll.xisam_trewritelong.argtypes
    dll.xisam_tdeletelong.restype = ctypes.c_ushort

    # xisam_tcloselong(ushort tache, byte[] tdf) -> ushort
    dll.xisam_tcloselong.argtypes = [
        ctypes.c_ushort,
        ctypes.POINTER(ctypes.c_ubyte),
    ]
    dll.xisam_tcloselong.restype = ctypes.c_ushort

    return dll


# ---------------------------------------------------------------------------
# Chargement JSON
# ---------------------------------------------------------------------------

def load_structure(path):
    """Charge et retourne un fichier de structure JSON."""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_params(path):
    """Charge le fichier data JSON et normalise en liste d'entrees.

    Chaque entree est un dict {Fichier, Structure, Donnees} ou Donnees est un dict unique.

    Formats supportes :
      1. Objet simple  : {Fichier, Structure, Donnees: {...}}
      2. Batch meme fic: {Fichier, Structure, Donnees: [{...}, ...]}
      3. Batch multi   : [{Fichier, Structure, Donnees}, ...]
    """
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    entries = []

    if isinstance(raw, list):
        # Format 3 : tableau top-level
        for item in raw:
            entries.extend(_expand_entry(item))
    elif isinstance(raw, dict):
        entries.extend(_expand_entry(raw))
    else:
        raise ValueError(f"Format JSON inattendu : {type(raw).__name__}")

    return entries


def _expand_entry(item):
    """Expanse une entree qui peut avoir Donnees comme dict ou liste.

    Conserve les cles auxiliaires (Key, KeyFields) pour les ops update/delete.
    """
    donnees = item["Donnees"]
    base = {k: v for k, v in item.items() if k != "Donnees"}

    if isinstance(donnees, list):
        return [{**base, "Donnees": d} for d in donnees]
    else:
        return [{**base, "Donnees": donnees}]


# ---------------------------------------------------------------------------
# Garde-fou structure <-> dictionnaire (anti-corruption taille d'enregistrement)
#
# Un .dhfi peut contenir PLUSIEURS tables, chacune avec sa propre taille
# d'enregistrement (ex. base A5f : M1=50, M4=1000, M7=508). Ecrire un buffer
# dont la taille ne correspond a AUCUNE table reelle du fichier corrompt le
# fichier en silence. Ce garde-fou verifie que la structure declaree
# (Dictionnaire/Base/Table/TailleEnreg/Ce) correspond a une table reelle du
# dictionnaire avant toute ecriture. Source de verite = la structure JSON
# elle-meme (elle declare son dico/base/table) ; pas besoin de l'en-tete .dhfi
# (dont le format n'est pas universel -- ex. gtfdmc.dhfi ne porte pas ce lien).
#
# Parseur .dhsd VENDORE (copie locale, aucune dependance cross-skill).
# ---------------------------------------------------------------------------

def _parse_dhsd_lines(path):
    """Lit un .dhsd (ISO-8859-1 + CRLF) et retourne ses lignes strippees."""
    with open(path, "rb") as f:
        raw = f.read().decode("iso-8859-1", "replace")
    sep = "\r\n" if "\r\n" in raw else "\n"
    return [x.strip() for x in raw.split(sep)]


def _base_tables(lines, base):
    """Retourne la liste des tables du bloc [BASE] Nom=<base> via sa sous-section [TABLES].

    Retourne None si la base est absente du dictionnaire.
    """
    i = 0
    while i < len(lines):
        if lines[i] == "[BASE]":
            j = i + 1
            nom = None
            in_tables = False
            tables = []
            while j < len(lines) and lines[j] != "[BASE]":
                s = lines[j]
                if s.startswith("Nom=") and nom is None and not in_tables:
                    nom = s[4:].split(",")[0]
                elif s == "[TABLES]":
                    in_tables = True
                elif s == "[/TABLES]":
                    in_tables = False
                elif in_tables and s.startswith("Nom="):
                    tables.append(s[4:].split(",")[0])
                j += 1
            if nom and nom.lower() == base.lower():
                return tables
            i = j
            continue
        i += 1
    return None


def _table_size_ce(lines, table):
    """Retourne (ce, taille) en str du bloc [TABLE] Nom=<table>, ou None.

    `ce` peut etre None (tables mono-table sans discriminant, ex. XErr/206, XQ).
    """
    k = 0
    while k < len(lines):
        if lines[k] == "[TABLE]":
            m = k + 1
            nom = ce = taille = None
            while m < len(lines) and lines[m] != "[TABLE]":
                s = lines[m]
                if s.startswith("Nom=") and nom is None:
                    nom = s[4:].split(",")[0]
                elif s.startswith("CE="):
                    rest = s[3:]
                    ce = rest.split(",")[1] if "," in rest else None
                elif s.startswith("Taille="):
                    taille = s[7:].split(",")[0]
                m += 1
            if nom and nom.lower() == table.lower():
                return ce, taille
            k = m
            continue
        k += 1
    return None


def _locate_dico(dico_name, search_dirs):
    """Cherche le fichier dico .dhsd dans les repertoires donnes (ordre prioritaire)."""
    if not dico_name or not dico_name.lower().endswith(".dhsd"):
        return None
    for d in search_dirs:
        if not d:
            continue
        candidate = os.path.join(d, dico_name)
        if os.path.isfile(candidate):
            return candidate
    return None


def verify_structure_vs_dico(structure, fichier, dico_paths):
    """Verifie la coherence (Base, Table, TailleEnreg, Ce) de la structure vs le dictionnaire reel.

    Retourne (verdict, message) avec verdict dans {"ok", "warn", "refuse"} :
      - "refuse" : incoherence prouvee (table absente, taille != taille reelle, Ce != Ce reel)
                   -> l'ecriture DOIT etre bloquee (corruption evitee).
      - "warn"   : verification impossible (metadata manquante, dico introuvable/base absente)
                   -> degradation gracieuse, l'ecriture est autorisee mais signalee.
      - "ok"     : structure coherente avec une table reelle du fichier.

    Le CE n'est verifie que s'il est present des deux cotes (tables mono-table sans CE).
    """
    dico_name = structure.get("Dictionnaire")
    base = structure.get("Base")
    table = structure.get("Table")
    ce = structure.get("Ce")
    size = structure.get("TailleEnreg")

    if not dico_name or not base or not table:
        return "warn", "structure sans Dictionnaire/Base/Table : verification dico impossible"

    search = list(dico_paths or [])
    if fichier:
        search.append(os.path.dirname(os.path.abspath(fichier)))
    dico_file = _locate_dico(dico_name, search)
    if not dico_file:
        dirs = [d for d in search if d]
        return "warn", f"dictionnaire {dico_name!r} introuvable (cherche : {dirs}) : structure non verifiee (--dico-path pour preciser)"

    lines = _parse_dhsd_lines(dico_file)
    tables = _base_tables(lines, base)
    if tables is None:
        return "warn", f"base {base!r} absente de {dico_name} : structure non verifiee"
    if not any(t.lower() == table.lower() for t in tables):
        return "refuse", f"table {table!r} absente de la base {base!r} (tables reelles : {tables}) -- structure incompatible avec le fichier"

    det = _table_size_ce(lines, table)
    if not det or det[1] is None:
        return "warn", f"taille reelle de {base}.{table} introuvable dans {dico_name} : structure non verifiee"
    real_ce, real_ta = det
    if str(size) != str(real_ta):
        return "refuse", f"TailleEnreg={size} != taille reelle {real_ta} de {base}.{table} -- ecriture refusee (corruption evitee)"
    if ce is not None and real_ce is not None and str(ce) != str(real_ce):
        return "refuse", f"Ce={ce} != Ce reel {real_ce} de {base}.{table} -- structure incoherente avec le dictionnaire"
    return "ok", f"{base}.{table} Taille={real_ta} Ce={real_ce} : coherent"


def chemin_unc(fichier: str) -> bool:
    r"""Dit si le chemin est un chemin UNC (\\serveur\partage\...).

    La DLL ISAM ne sait pas les ouvrir : `xisam_topenlong` leve
    `OSError: [WinError -532462766] 0xE0434352` -- une exception .NET brute, sans rapport
    visible avec le chemin, et `xisam_end` leve ensuite la meme. Mesure sur une copie
    designee par `\\localhost\c$\...` ; la meme ouverture par le chemin local passe. On
    refuse donc AVANT D'OUVRIR le fichier -- l'ouverture est ce qui leve -- en disant
    quoi faire.
    """
    p = (fichier or "").strip()
    return p.startswith("\\") or p.startswith("//")


MESSAGE_UNC = (
    "Chemin UNC non supporte par la DLL ISAM : %s. "
    "Elle leve une exception Windows brute (0xE0434352) que rien ne relie au chemin. "
    "Marche a suivre : copier le couple .dhfd/.dhfi en local, operer sur la copie, "
    "verifier le resultat par comparaison d'octets, puis recopier la paire vers la "
    "cible reseau."
)


def _guardrail_or_none(structure, fichier, dico_paths, skip_dict_check):
    """Applique le garde-fou dico. Retourne un dict-resultat d'erreur si REFUS, sinon None.

    Emet un warning stderr en cas de "warn" (degradation gracieuse) ; ne bloque jamais sur warn.
    """
    if chemin_unc(fichier):
        return {"written": False, "skipped": False, "error_code": -1,
                "message": MESSAGE_UNC % fichier}
    if skip_dict_check:
        return None
    verdict, msg = verify_structure_vs_dico(structure, fichier, dico_paths)
    if verdict == "refuse":
        return {"written": False, "skipped": False, "error_code": -2,
                "message": f"Garde-fou dico : {msg}"}
    if verdict == "warn":
        print(f"  Warning garde-fou dico : {msg}", file=sys.stderr)
    return None


# ---------------------------------------------------------------------------
# Construction d'enregistrement
# ---------------------------------------------------------------------------

def encoder_champ(valeur, field):
    """Encode une valeur a la representation binaire EXACTE du champ.

    **Source unique du cadrage.** Trois endroits ont besoin de cette representation :
    le contenu de l'enregistrement (`build_record`), la valeur de cle de
    positionnement (`build_tdf_key`) et la verification post-lecture
    (`record_matches_key_fields`). Ils divergeaient : seul `build_record` lisait
    `Justify`, si bien qu'un champ numerique cadre a DROITE (`"     131"`) partait
    dans la cle cadre a GAUCHE (`"131     "`) -- une cle totalement differente en tri
    octet par octet, qui positionnait sur un enregistrement voisin (#334).

    Deux types :
      - `"B"` (binaire) : la valeur fournie est de l'**hexadecimal** (symetrique de
        la lecture, qui rend `raw.hex().upper()` -- cf. reading-isam-files). Seul
        moyen d'exprimer un octet arbitraire : le pipeline texte passe par cp1252,
        qui n'est pas bijectif sur 0x80-0x9F (#290).
      - tout le reste : texte cp1252, cadre selon `Justify` (`right` = padding
        espaces a gauche, defaut `left`).

    Returns:
        bytes de longueur EXACTEMENT field["Taille"].

    Raises:
        ValueError: hexadecimal invalide ou de longueur incompatible -- on refuse
            plutot que de tronquer en silence, une troncature muette produisant une
            valeur binaire plausible mais fausse.
    """
    taille = field["Taille"]
    nom = field.get("Nom", "?")

    if field.get("Type") == "B":
        brut = str(valeur).strip().replace(" ", "")
        try:
            octets = bytes.fromhex(brut)
        except ValueError:
            raise ValueError(
                f"Champ binaire '{nom}' : '{valeur}' n'est pas de l'hexadecimal valide. "
                f"Attendu {taille * 2} caracteres hex (ex: '01D9EF910F1F5C9D').")
        if len(octets) != taille:
            raise ValueError(
                f"Champ binaire '{nom}' : {len(octets)} octet(s) fournis pour un champ "
                f"de {taille}. Attendu exactement {taille * 2} caracteres hex -- refuse "
                f"plutot que tronque.")
        return octets

    val_str = str(valeur)
    justify = field.get("Justify", "left")
    if justify == "right":
        # Idempotent : accepte "131" comme "      131", meme resultat.
        val_str = val_str.strip()
    val_bytes = val_str.encode(ENCODING)
    if justify == "right":
        if len(val_bytes) > taille:
            val_bytes = val_bytes[-taille:]          # troncature cote gauche
        return b" " * (taille - len(val_bytes)) + val_bytes
    return val_bytes[:taille].ljust(taille, b" ")


def valeur_canonique(octets, field):
    """Forme comparable d'une valeur, insensible au cadrage.

    Sert a comparer ce qu'on a LU dans le fichier avec ce qu'on ATTEND, sans que le
    cadrage n'entre en jeu : `b"     131"` et `b"131     "` donnent tous deux `b"131"`.
    La version precedente ne faisait qu'un `rstrip`, ce qui laissait les espaces de
    TETE d'un champ cadre a droite -- la comparaison echouait donc systematiquement
    sur ces champs, avec le meme symptome que #334 mais une cause distincte.
    """
    if field.get("Type") == "B":
        return octets.hex().upper()
    return octets.strip(b" \x00")


def horodatage():
    """L'heure courante en FILETIME Windows (centaines de ns depuis 1601, UTC), octets de
    poids fort d'abord, en hexadecimal majuscule : la forme que l'outil natif des
    multi-choix ecrit dans `datemc` (mesure : son enregistrement date a la seconde pres
    l'heure de modification du fichier)."""
    ecart = datetime.datetime.now(datetime.timezone.utc) - datetime.datetime(
        1601, 1, 1, tzinfo=datetime.timezone.utc)
    ticks = (ecart.days * 86400 + ecart.seconds) * 10_000_000 + ecart.microseconds * 10
    return struct.pack(">Q", ticks).hex().upper()


def build_record(donnees, structure_fields, record_size):
    """Construit un buffer binaire a partir des donnees et de la structure.

    Args:
        donnees: dict {NomChamp: valeur_string}
        structure_fields: liste de {Nom, Offset, Taille}
        record_size: taille totale du buffer

    Returns:
        ctypes array (c_ubyte * record_size), liste de warnings

    Raises:
        ValueError: une valeur ne peut pas s'ecrire -- hexadecimal invalide (#879), texte
            non encodable, ou deux champs fournis sur les memes octets qui ne disent pas
            la meme chose. Elle
            remontait en warning : le champ restait a espaces et l'enregistrement etait
            ecrit, `success: true`. L'appelant refuse l'entree, sans rien ecrire.
    """
    rec = (ctypes.c_ubyte * record_size)()
    # Initialiser avec des espaces (0x20)
    for i in range(record_size):
        rec[i] = 0x20

    # Index par nom de champ
    field_map = {f["Nom"]: f for f in structure_fields}

    warnings = []
    occupes = {}                                   # octet -> champ fourni qui l'ecrit
    # Les vues larges d'abord : deux lectures d'une meme zone (`choix` et `choix_enreg`..
    # `choix_ifin` d'un multi-choix) arrivent ensemble quand on reinjecte ce que rend
    # read_isam.py, qui les lit toutes. La vue etroite est acceptee si elle dit la meme
    # chose que la large, refusee sinon.
    for nom, valeur in sorted(donnees.items(), key=lambda kv: -field_map[kv[0]]["Taille"]
                              if kv[0] in field_map else 0):
        if nom not in field_map:
            warnings.append(f"Champ inconnu dans la structure : {nom}")
            continue

        field = field_map[nom]
        offset = field["Offset"]
        try:
            val_bytes = encoder_champ(valeur, field)
        except UnicodeEncodeError:
            raise ValueError(f"Champ {nom} : valeur non encodable en {ENCODING}") from None
        deja = [occupes[offset + j] for j in range(field["Taille"]) if offset + j in occupes]
        if deja:
            vue_large = valeur_lue(bytes(rec[offset:offset + field["Taille"]]), field)
            if vue_large != valeur_lue(val_bytes, field):
                raise ValueError(
                    f"Champs '{deja[0]}' et '{nom}' fournis ensemble : la structure les "
                    f"place sur les memes octets (deux lectures d'une meme zone) et ils ne "
                    f"disent pas la meme chose -- n'en fournir qu'un.")
            continue                               # meme contenu : la vue large fait foi
        for j in range(field["Taille"]):
            occupes[offset + j] = nom

        for j in range(len(val_bytes)):
            rec[offset + j] = val_bytes[j]

    # Champ horodate non fourni : l'heure de l'ecriture, comme l'outil natif.
    for nom, field in field_map.items():
        if field.get("Horodatage") and nom not in donnees:
            octets = bytes.fromhex(horodatage())
            for j in range(field["Taille"]):
                rec[field["Offset"] + j] = octets[j]

    # Champs binaires NON fournis : le buffer les laisse a 0x20 (espaces), ce qui
    # n'est jamais une valeur binaire legitime. On ne devine PAS de valeur -- la
    # mesure montre que le standard lui-meme livre des champs binaires a espaces
    # (cf. reference/champs-binaires.md) -- mais on ne se tait pas non plus.
    for nom, field in field_map.items():
        if field.get("Type") == "B" and not field.get("Horodatage") and nom not in donnees:
            warnings.append(
                f"Champ binaire '{nom}' non fourni : reste rempli d'espaces (0x20), "
                f"ce qui n'est pas une valeur binaire legitime. Fournir sa valeur en "
                f"hexadecimal ({field['Taille'] * 2} caracteres) si l'outil qui relira "
                f"cet enregistrement en depend.")

    return rec, warnings


def valeur_lue(octets, field):
    """La valeur que `read_isam.py` (reading-isam-files) rend pour ces octets.

    Copie de la semantique de son `decode_record` (vendoring : pas d'import d'un autre
    skill) : `B` -> hexadecimal majuscule, `C` -> rstrip, tout le reste -> strip. Sert a
    reconnaitre une valeur reinjectee telle qu'elle a ete lue, donc INCHANGEE.
    """
    if field.get("Type") == "B":
        return octets.hex().upper()
    texte = octets.decode(ENCODING, errors="replace")
    return texte.rstrip() if field.get("Type") == "C" else texte.strip()


def fusionner_update(lu, donnees, structure_fields, record_size):
    """Update PARTIEL (#976) : part des octets LUS dans le fichier, n'ecrase que les champs
    fournis dont la valeur CHANGE.

    Deux regles, chacune ferme un defaut mesure :
      - un champ ABSENT de `Donnees` garde ses octets (l'ancien update reconstruisait
        l'enregistrement depuis un buffer d'espaces : tout champ absent etait efface) ;
      - un champ fourni avec la valeur que la lecture en rend garde ses octets : relire puis
        reinjecter ne doit rien deplacer. La lecture retire le padding de TETE (`Echange`)
        et le cadrage a droite d'un champ non annote ; le reecrire depuis cette valeur
        deplacait le contenu (15 octets mesures sur une copie du menu pour 1 voulu).
    Vider un champ reste possible : fournir `""` pour un champ non vide. Un champ horodate
    non fourni prend l'heure de l'ecriture, comme a l'insertion.
    Les valeurs ont deja ete validees par `build_record`.
    """
    rec = (ctypes.c_ubyte * record_size)()
    ctypes.memmove(rec, lu, record_size)
    field_map = {f["Nom"]: f for f in structure_fields}
    # Comme build_record : les vues larges d'abord, et une vue etroite d'une zone deja
    # fournie est ignoree (build_record a verifie qu'elle dit la meme chose) -- sinon
    # l'insertion et la mise a jour n'ecriraient pas les memes octets.
    occupes = set()
    for nom, valeur in sorted(donnees.items(), key=lambda kv: -field_map[kv[0]]["Taille"]
                              if kv[0] in field_map else 0):
        field = field_map.get(nom)
        if field is None:
            continue                       # deja signale par build_record
        o, t = field["Offset"], field["Taille"]
        if occupes.intersection(range(o, o + t)):
            continue                       # vue etroite : la vue large fait foi
        occupes.update(range(o, o + t))
        actuel = bytes(lu[o:o + t])
        neuf = encoder_champ(valeur, field)
        if neuf == actuel or valeur_lue(actuel, field) == str(valeur):
            continue                       # inchange : octets lus conserves
        for j in range(t):
            rec[o + j] = neuf[j]
    for nom, field in field_map.items():
        if field.get("Horodatage") and nom not in donnees:
            octets = bytes.fromhex(horodatage())
            for j in range(field["Taille"]):
                rec[field["Offset"] + j] = octets[j]
    return rec


def groupe_a_redater(structure, donnees):
    """Les valeurs de cle du groupe a redater apres l'ecriture de cette entree, ou None.

    La structure le declare par `"Redater": "<index>"` (multi-choix : `Index_A`, cle `Nc` --
    tous les choix d'un multi-choix). Rien a redater si l'entree fournit elle-meme la valeur
    horodatee : l'appelant a pris la main sur la date.
    """
    index = structure.get("Redater")
    if not index:
        return None
    if any(f.get("Horodatage") and f["Nom"] in donnees for f in structure["Structure"]):
        return None
    meta = (structure.get("Keys") or {}).get(index)
    if not meta:
        raise ValueError(f"Structure : 'Redater' vise l'index {index!r}, absent de Keys.")
    return {c: donnees.get(c, "") for c in meta["Fields"]}


# ---------------------------------------------------------------------------
# Ecriture ISAM
# ---------------------------------------------------------------------------

# Fichiers deja sauvegardes dans CETTE execution : un seul .bak par fichier, meme
# pour un batch de 200 enregistrements (sinon le 2e enregistrement ecraserait la
# sauvegarde par un etat deja modifie -- le filet ne servirait plus a rien).
_DEJA_SAUVEGARDES = set()


# Fichiers standard qui possedent un OVERLAY de surcharge `<nom>u.dhfi` (#228).
# Liste volontairement COURTE et explicite : ne pas deduire l'existence d'un overlay
# du seul nom d'un fichier. Les deux mecanismes connus et confirmes :
#   a5f  -> a5fu  (zooms, visibilite F7)   -- confirme par mesure et par #250
#   g3f  -> g3fu  (choix de menu)          -- confirme par le distributeur
# Pour les AUTRES fichiers standard il n'y a PAS d'overlay : le partenaire gere son
# PROPRE fichier (ex. un XXfdmc de multichoix). Ce sont deux regles differentes, et les
# confondre produirait un mauvais conseil.
FICHIERS_AVEC_OVERLAY = {"a5f": "a5fu", "g3f": "g3fu"}


def avertissement_overlay(fichier_dhfi):
    """Message si la cible est un fichier standard qui possede un overlay, sinon None."""
    base = os.path.splitext(os.path.basename(fichier_dhfi))[0].lower()
    overlay = FICHIERS_AVEC_OVERLAY.get(base)
    if not overlay:
        return None
    return (
        "CIBLE STANDARD : '%s.dhfi' est le fichier livre par Divalto. Une ecriture custom "
        "doit viser son overlay '%s.dhfi' dans l'arborescence SPECIFIQUE -- une entree "
        "dans l'overlay est prioritaire sur celle du standard, et le standard n'est jamais "
        "modifie. Ecrire ici expose la modification a etre ECRASEE a la prochaine montee "
        "de version ou au prochain patch ERP. Si l'ecriture dans le standard est "
        "intentionnelle, ignorer cet avertissement." % (base, overlay))


def sauvegarder_isam(fichier_dhfi):
    """Copie de securite avant ecriture. Retourne la liste des `.bak` crees.

    **Les DEUX fichiers de la paire.** Un ISAM Divalto est un couple : `.dhfi`
    (index) et `.dhfd` (donnees). Sauvegarder le seul `.dhfi` ne permet PAS de
    revenir en arriere -- le skill de LECTURE le documente deja (« toute copie ou
    backup doit embarquer les deux fichiers »), l'ecriture l'ignorait (#290).

    Convention alignee sur `writing-diva-files` : `<fichier>.devkit.bak`, cachee, une seule
    par fichier, **glissante** (chaque execution remplace la precedente). Une copie
    `<fichier>.bak` faite a la main n'est jamais touchee -- ce script l'ecrasait.
    Leve OSError si une copie echoue : l'appelant n'ecrit pas.
    """
    import shutil
    cle = os.path.abspath(fichier_dhfi).lower()
    if cle in _DEJA_SAUVEGARDES:
        return []
    crees = []
    base, _ext = os.path.splitext(fichier_dhfi)
    for chemin in (fichier_dhfi, base + ".dhfd"):
        if os.path.isfile(chemin):
            cible = chemin + SUFFIXE_SAUVEGARDE
            if os.path.lexists(cible):
                os.remove(cible)          # Windows refuse de copier sur un fichier cache
            shutil.copy2(chemin, cible)
            _cacher(cible)
            crees.append(cible)
    _DEJA_SAUVEGARDES.add(cle)
    return crees


SUFFIXE_SAUVEGARDE = ".devkit.bak"


def _cacher(path):
    """Attribut « cache » Windows sur la sauvegarde (sans effet ailleurs, jamais bloquant)."""
    if os.name != "nt":
        return
    try:
        ctypes.windll.kernel32.SetFileAttributesW(str(path), 0x02)  # FILE_ATTRIBUTE_HIDDEN
    except Exception:
        pass


def make_tdf(fichier_path):
    """Cree un buffer TDF avec le chemin du fichier."""
    tdf = (ctypes.c_ubyte * TDF_SIZE)()
    name_bytes = fichier_path.encode(ENCODING)
    copy_len = min(len(name_bytes), 256)
    for i in range(copy_len):
        tdf[TDF_NAME_OFFSET + i] = name_bytes[i]
    return tdf


# Message d'echec du positionnement. Il DOIT nommer la cause la plus probable :
# une cle declaree qui n'est pas la cle physique de l'index. Le message precedent
# ("match approximatif refuse") envoyait chercher du cote de l'enregistrement, alors
# que le probleme est dans la declaration -- cas reel : un `Ce` en tete des champs de
# cle rendait le positionnement inefficace (#291).
MSG_CLE_REFUSEE = (
    "Enreg cible introuvable : le positionnement a atterri sur un AUTRE enregistrement, "
    "l'operation est refusee (aucune ecriture). Cause la plus frequente : la cle declaree "
    "dans le bloc Keys de la structure n'est pas la cle PHYSIQUE de l'index -- typiquement "
    "un champ CE inclus a tort (86 % des index du standard n'en ont aucun dans leur cle). "
    "Verifier avec : validate_structure.py --path <structure> --probe-key <index> "
    "--file <copie.dhfi>"
)


MSG_CLE_PARTAGEE = (
    "Cle partagee : au moins deux enregistrements portent cette cle -- par exemple les choix "
    "d'un multi-choix, qui ont tous le meme Nc. L'outil ne peut pas savoir lequel viser : "
    "rien n'est ecrit. Viser un index dont la cle est unique. Pour supprimer UN choix d'un "
    "multi-choix, donner son rang (cle `Rang` de l'entree) ; un choix se modifie dans l'outil "
    "natif."
)


def cle_partagee(dll, tache, tdf, record_size, donnees, key_fields, structure_fields):
    """Dit si la cle posee dans TDF designe PLUSIEURS enregistrements.

    Mesure avec la DLL : `xisam_tpreadlong` atterrit sur le DERNIER enregistrement de cle
    inferieure ou egale, puis remonte. Deux lectures en partage (mode P, sans reservation)
    suffisent : si la seconde porte encore la cle demandee, elle est partagee. Sans ce
    controle, update et delete visaient en silence le dernier choix d'un multi-choix.
    La lecture ecrit dans TDF la cle de l'enregistrement lu : l'appelant repose sa cle.
    """
    rec = (ctypes.c_ubyte * record_size)()
    partage = (ctypes.c_ubyte * 1)(ord("P"))
    for _ in range(2):
        ret = dll.xisam_tpreadlong(ctypes.c_ushort(tache), tdf, rec,
                                   ctypes.c_ushort(record_size), partage)
        if ret != 0 or not record_matches_key_fields(rec, donnees, key_fields, structure_fields):
            return False
    return True


def record_matches_key_fields(record_buf, donnees, key_fields, structure_fields):
    """Verifie que l'enreg lu correspond exactement aux valeurs de cle attendues.

    tpreadlong mode F positionne sur l'enreg le plus proche, pas forcement l'exact.
    Sans cette verification, update/delete risquent d'operer sur le mauvais enreg.
    """
    field_map = {f["Nom"]: f for f in structure_fields}
    for field_name in key_fields:
        if field_name not in field_map:
            return False
        field = field_map[field_name]
        offset = field["Offset"]
        size = field["Taille"]
        lu = bytes(record_buf[offset:offset + size])
        try:
            attendu = encoder_champ(donnees.get(field_name, ""), field)
        except ValueError:
            return False
        # Comparaison sur la forme CANONIQUE : insensible au cadrage des deux cotes.
        if valeur_canonique(lu, field) != valeur_canonique(attendu, field):
            return False
    return True


def build_tdf_key(tdf, key, key_fields, donnees, structure_fields):
    """Ecrit dans TDF la lettre d'index + la valeur exacte de la cle pour positionnement.

    Convention pour update/delete :
      - `key`        : nom/lettre de l'index (seul le PREMIER caractere est envoye au DLL)
      - `key_fields` : liste ordonnee des champs composant la valeur de la cle

    TDF.KEY layout (offset 261) :
      - KEY[0]   = lettre d'index (premier char de `key`)
      - KEY[1..] = concatenation des `key_fields` encodes comme dans l'enreg

    Args:
        tdf: buffer TDF (c_ubyte * 1024)
        key: nom de cle (ex: "A", "A2", "B") -- seul key[0] est utilise
        key_fields: liste de noms de champs formant la cle, dans l'ordre
        donnees: dict {NomChamp: valeur}
        structure_fields: definition de la structure
    """
    # Reinitialiser la zone cle a espaces (KEY fait 256 octets, 261..516)
    for i in range(261, 517):
        tdf[i] = 0x20

    # Ecrire UNIQUEMENT la lettre d'index (KEY[0])
    tdf[261] = ord(key[0])

    # Ecrire la valeur de cle en concatenant les key_fields a partir de KEY[1]
    field_map = {f["Nom"]: f for f in structure_fields}
    value_offset = 262
    for field_name in key_fields:
        if field_name not in field_map:
            raise ValueError(f"Champ cle inconnu : {field_name}")
        field = field_map[field_name]
        # Meme cadrage que dans l'enregistrement (#334) : un `ljust`
        # inconditionnel envoyait un champ `Justify=right` cadre a gauche.
        val_bytes = encoder_champ(donnees.get(field_name, ""), field)
        for j in range(len(val_bytes)):
            tdf[value_offset + j] = val_bytes[j]
        value_offset += field["Taille"]


def redater_groupe(dll, tache, fichier, structure, valeurs):
    """Redate tous les enregistrements qui partagent la cle `valeurs` de l'index que la
    structure nomme dans `Redater` : un multi-choix entier, comme l'outil natif quand il
    enregistre un choix. Rend (nombre redate, message d'erreur ou None).

    Parcours mesure avec la DLL sur des copies : TDF.KEY = lettre + cle + 0xFF positionne
    APRES le groupe, et `xisam_tpreadlong` (mode R, pour reecrire) le remonte un a un --
    c'est le motif du parcours inverse de read_isam.py. On s'arrete au premier
    enregistrement d'une autre cle. Seuls les octets horodates changent.
    """
    meta = structure["Keys"][structure["Redater"]]
    fields = structure["Structure"]
    fmap = {f["Nom"]: f for f in fields}
    taille = structure["TailleEnreg"]
    horodates = [f for f in fields if f.get("Horodatage")]
    attendu = [(fmap[c], valeur_canonique(encoder_champ(valeurs.get(c, ""), fmap[c]), fmap[c]))
               for c in meta["Fields"]]

    tdf = make_tdf(fichier)
    ret = dll.xisam_topenlong(ctypes.c_ushort(tache), tdf, (ctypes.c_ubyte * 1)(OPEN_MODE_SHARED))
    if ret != 0:
        return 0, "Redatage : ouverture echouee (%s)" % ERROR_MESSAGES.get(ret, ret)
    build_tdf_key(tdf, meta["Letter"], meta["Fields"], valeurs, fields)
    fin = 262 + sum(fmap[c]["Taille"] for c in meta["Fields"])
    if fin < 517:
        tdf[fin] = 0xFF
    neuf = bytes.fromhex(horodatage())
    rec = (ctypes.c_ubyte * taille)()
    mode_r = (ctypes.c_ubyte * 1)(ord("R"))
    n, erreur = 0, None
    ret = dll.xisam_tpreadlong(ctypes.c_ushort(tache), tdf, rec, ctypes.c_ushort(taille), mode_r)
    while ret == 0 and n < 10000:
        if any(valeur_canonique(bytes(rec[f["Offset"]:f["Offset"] + f["Taille"]]), f) != v
               for f, v in attendu):
            break                                   # rupture : un autre groupe
        for f in horodates:
            for j in range(f["Taille"]):
                rec[f["Offset"] + j] = neuf[j]
        r2 = dll.xisam_trewritelong(ctypes.c_ushort(tache), tdf, rec, ctypes.c_ushort(taille))
        if r2 != 0:
            erreur = "Redatage interrompu apres %d enregistrement(s) : %s" % (
                n, ERROR_MESSAGES.get(r2, r2))
            break
        n += 1
        ret = dll.xisam_tpreadlong(ctypes.c_ushort(tache), tdf, rec, ctypes.c_ushort(taille), mode_r)
    dll.xisam_tcloselong(ctypes.c_ushort(tache), tdf)
    return n, erreur


def resolve_key(structure, key, key_fields):
    """Resout la cle logique contre structure.Keys (si declare).

    Trois cas :
      1. `key` = nom d'index declare dans structure.Keys : retourne (Letter, Fields) de la structure.
         `key_fields` fourni par l'appelant est ignore (priorite a la structure = source de verite).
      2. `key` = lettre (1 caractere) + `key_fields` fourni : retourne (key, key_fields).
      3. Aucun des cas : erreur.

    Retourne (letter, fields) ou leve ValueError.
    """
    keys_meta = structure.get("Keys") or {}
    if key in keys_meta:
        meta = keys_meta[key]
        return meta["Letter"], meta["Fields"]
    if key and key_fields:
        return key[0], list(key_fields)
    raise ValueError(
        f"Cle '{key}' non trouvee dans structure.Keys et 'KeyFields' manquant. "
        f"Options : passer un nom d'index declare ({list(keys_meta.keys())}) ou fournir 'Key' + 'KeyFields'."
    )


def update_single(dll, tache, entry, structure_dir, dry_run, dico_paths=None, skip_dict_check=False):
    """Modifie un enregistrement existant.

    Sequence : open -> tpreadlong R (reserve) -> verification exacte -> trewritelong -> close.
    Revision 2026-04-22 : unifie avec delete_single sur tpreadlong mode R.
    """
    fichier = entry["Fichier"]
    struct_ref = entry["Structure"]
    donnees = entry["Donnees"]
    key = entry.get("Key")

    if not key:
        return {"written": False, "skipped": False, "error_code": -1,
                "message": "update : 'Key' est requis (nom d'index logique ou lettre DLL + KeyFields)"}

    struct_path = os.path.join(structure_dir, struct_ref)
    if not os.path.isfile(struct_path):
        return {"written": False, "skipped": False, "error_code": -1,
                "message": f"Structure introuvable : {struct_path}"}

    structure = load_structure(struct_path)
    try:
        letter, key_fields = resolve_key(structure, key, entry.get("KeyFields"))
    except ValueError as e:
        return {"written": False, "skipped": False, "error_code": -1, "message": str(e)}
    key = letter
    record_size = structure["TailleEnreg"]
    fields = structure["Structure"]

    # Garde-fou anti-corruption : la taille declaree doit correspondre a une table reelle du fichier
    refus = _guardrail_or_none(structure, fichier, dico_paths, skip_dict_check)
    if refus is not None:
        return refus

    # Validation des valeurs (refus avant tout acces au fichier, --dry-run compris).
    # L'enregistrement reecrit part des octets LUS (fusionner_update), pas de ce buffer.
    try:
        _valide, warnings = build_record(donnees, fields, record_size)
        groupe = groupe_a_redater(structure, donnees)
    except ValueError as e:
        return {"written": False, "skipped": False, "error_code": -1,
                "message": f"Refus, aucune ecriture : {e}"}
    for w in warnings:
        print(f"  Warning: {w}", file=sys.stderr)

    if dry_run:
        return {"written": True, "skipped": False, "error_code": 0,
                "message": "Dry run : update valide (non applique)"}

    tdf = make_tdf(fichier)
    mode_open = (ctypes.c_ubyte * 1)(OPEN_MODE_SHARED)
    ret = dll.xisam_topenlong(ctypes.c_ushort(tache), tdf, mode_open)
    if ret != 0:
        msg = ERROR_MESSAGES.get(ret, f"Erreur inconnue ({ret})")
        return {"written": False, "skipped": False, "error_code": ret,
                "message": f"Ouverture echouee : {msg}"}

    # Positionner la cle
    try:
        build_tdf_key(tdf, key, key_fields, donnees, fields)
    except ValueError as e:
        dll.xisam_tcloselong(ctypes.c_ushort(tache), tdf)
        return {"written": False, "skipped": False, "error_code": -1, "message": str(e)}

    # Une cle que portent PLUSIEURS enregistrements ne designe pas la cible : refus.
    if cle_partagee(dll, tache, tdf, record_size, donnees, key_fields, fields):
        dll.xisam_tcloselong(ctypes.c_ushort(tache), tdf)
        return {"written": False, "skipped": False, "error_code": -1,
                "message": MSG_CLE_PARTAGEE}
    build_tdf_key(tdf, key, key_fields, donnees, fields)     # la sonde a deplace TDF.KEY

    # Positionner + reserver via tpreadlong mode R (Reserve) : acquiert un lock
    # record-by-record. Le positionnement est porte par TDF.KEY : tpreadlong rend le DERNIER
    # enregistrement de cle inferieure ou egale (mesure), d'ou la verification de cle.
    # Revision 2026-04-22 : remplace l'usage historique de treadlong mode G
    # (G etait un code invalide interprete comme alias de R par effet de bord).
    current_rec = (ctypes.c_ubyte * record_size)()
    mode_read = (ctypes.c_ubyte * 1)(ord("R"))
    ret = dll.xisam_tpreadlong(
        ctypes.c_ushort(tache), tdf, current_rec,
        ctypes.c_ushort(record_size), mode_read,
    )
    if ret != 0:
        dll.xisam_tcloselong(ctypes.c_ushort(tache), tdf)
        msg = ERROR_MESSAGES.get(ret, f"Erreur inconnue ({ret})")
        return {"written": False, "skipped": False, "error_code": ret,
                "message": f"Enreg cible introuvable : {msg}"}

    # VERIFICATION CRITIQUE : le positionnement peut glisser sur un enreg voisin
    # si la cle cible n'existe pas. Toujours verifier champ par champ que la cle correspond
    # exactement. Sans cette verif, on risque d'ecraser un autre enreg (corruption silencieuse).
    if not record_matches_key_fields(current_rec, donnees, key_fields, fields):
        dll.xisam_tcloselong(ctypes.c_ushort(tache), tdf)
        return {"written": False, "skipped": False, "error_code": 2,
                "message": MSG_CLE_REFUSEE}

    # Update PARTIEL : les octets lus, avec les seuls champs fournis qui changent.
    new_rec = fusionner_update(current_rec, donnees, fields, record_size)
    ret = dll.xisam_trewritelong(
        ctypes.c_ushort(tache), tdf, new_rec,
        ctypes.c_ushort(record_size),
    )
    dll.xisam_tcloselong(ctypes.c_ushort(tache), tdf)

    if ret == 0:
        return {"written": True, "skipped": False, "error_code": 0, "message": "OK update",
                "redater": groupe, "structure": structure}
    msg = ERROR_MESSAGES.get(ret, f"Erreur inconnue ({ret})")
    return {"written": False, "skipped": False, "error_code": ret, "message": msg}


def supprimer_par_rang(dll, tache, entry, structure, dry_run):
    """Supprime le choix de rang `Rang` (1, 2, ...) d'une liste d'enregistrements qui partagent
    la cle de l'index `Redater` -- les choix d'un multi-choix -- puis le groupe est redate,
    comme le fait l'outil natif.

    La structure doit le declarer : `"Rang": {"Valeur": <champ>, "Libelle": <champ>,
    "Definition": [<champs>]}`. Une valeur vide vaut le rang du choix : supprimer un choix
    RENUMEROTE ceux qui le suivent, et la sortie le dit (le code qui utilise ces valeurs est a
    adapter). Retirer le premier choix fait du deuxieme le premier, comme l'outil natif (mesure) :
    le premier enregistrement prend le contenu du deuxieme, sauf les champs `Definition`, propres
    au premier (`Ce`, `modbitmap`), qu'il garde ; puis le deuxieme est retire. Le texte du choix,
    s'il est fourni dans `Donnees`, doit etre celui du choix de ce rang, sinon refus.
    """
    meta_rang = structure.get("Rang")
    index = structure.get("Redater")
    if not meta_rang or not index:
        return {"written": False, "skipped": False, "error_code": -1,
                "message": "Rang : la structure ne declare pas de liste ordonnee (cles 'Rang' et "
                           "'Redater') -- suppression par rang impossible."}
    brut = entry["Rang"]
    if not str(brut).strip().isdigit():
        return {"written": False, "skipped": False, "error_code": -1,
                "message": "Rang %r : entier attendu (2 pour le deuxieme choix)." % brut}
    rang = int(str(brut).strip())
    if rang < 1:
        return {"written": False, "skipped": False, "error_code": -1,
                "message": "Rang %d : les choix se comptent a partir de 1." % rang}
    if rang == 1 and not meta_rang.get("Definition"):
        return {"written": False, "skipped": False, "error_code": -1,
                "message": "Rang 1 : la structure ne declare pas les champs propres au premier "
                           "enregistrement ('Definition' de 'Rang') -- rien n'est supprime."}
    meta = structure["Keys"][index]
    fields = structure["Structure"]
    fmap = {f["Nom"]: f for f in fields}
    taille = structure["TailleEnreg"]
    valeurs = {c: entry["Donnees"].get(c, "") for c in meta["Fields"]}
    try:
        attendu = [(fmap[c], valeur_canonique(encoder_champ(valeurs[c], fmap[c]), fmap[c]))
                   for c in meta["Fields"]]
    except UnicodeEncodeError:
        return {"written": False, "skipped": False, "error_code": -1,
                "message": "Rang %d : valeur de cle non encodable en %s -- rien n'est "
                           "supprime." % (rang, ENCODING)}
    except ValueError as e:
        return {"written": False, "skipped": False, "error_code": -1,
                "message": "Rang %d : %s -- rien n'est supprime." % (rang, e)}
    if dry_run:
        return {"written": True, "skipped": False, "error_code": 0,
                "message": "Dry run : suppression du choix de rang %d (non appliquee)" % rang,
                "avertissement": "Apercu du retrait du choix de rang %d : le fichier n'est pas "
                                 "ouvert, l'existence de ce rang n'est pas verifiee." % rang}
    fichier = entry["Fichier"]

    def poser(tdf):
        build_tdf_key(tdf, meta["Letter"], meta["Fields"], valeurs, fields)
        fin = 262 + sum(fmap[c]["Taille"] for c in meta["Fields"])
        if fin < 517:
            tdf[fin] = 0xFF                      # apres le groupe : on le remonte

    def du_groupe(rec):
        return all(valeur_canonique(bytes(rec[f["Offset"]:f["Offset"] + f["Taille"]]), f) == v
                   for f, v in attendu)

    tdf = make_tdf(fichier)
    ret = dll.xisam_topenlong(ctypes.c_ushort(tache), tdf, (ctypes.c_ubyte * 1)(OPEN_MODE_SHARED))
    if ret != 0:
        return {"written": False, "skipped": False, "error_code": ret,
                "message": "Ouverture echouee : %s" % ERROR_MESSAGES.get(ret, ret)}
    rec = (ctypes.c_ubyte * taille)()

    def fermer_et_refuser(code, message):
        dll.xisam_tcloselong(ctypes.c_ushort(tache), tdf)
        return {"written": False, "skipped": False, "error_code": code, "message": message}

    # 1. Relever le groupe en partage (mode P), du dernier au premier.
    poser(tdf)
    a_rebours = []
    partage = (ctypes.c_ubyte * 1)(ord("P"))
    while len(a_rebours) < 10000:
        if dll.xisam_tpreadlong(ctypes.c_ushort(tache), tdf, rec, ctypes.c_ushort(taille), partage) != 0:
            break
        if not du_groupe(rec):
            break
        a_rebours.append(bytes(rec))
    groupe = list(reversed(a_rebours))
    if rang > len(groupe):
        return fermer_et_refuser(2, "Rang %d : le groupe %s n'a que %d choix -- rien n'est supprime."
                                    % (rang, valeurs, len(groupe)))
    if rang == 1 and len(groupe) == 1:
        return fermer_et_refuser(-1, "Rang 1 : le groupe %s n'a qu'un choix, le retirer supprime le "
                                     "multi-choix -- --op delete sans 'Rang' (sa cle n'est alors pas "
                                     "partagee)." % valeurs)
    cible = groupe[rang - 1]
    fv, fl = fmap.get(meta_rang.get("Valeur")), fmap.get(meta_rang.get("Libelle"))
    # Le texte fourni avec le rang doit etre celui du choix vise : les rangs se decalent
    # a chaque suppression, et un lot « rang 2 puis rang 3 » viserait sinon l'ancien 4.
    attendu_libelle = str(entry["Donnees"].get(fl["Nom"], "")).rstrip() if fl else ""
    if attendu_libelle:
        lu = valeur_lue(cible[fl["Offset"]:fl["Offset"] + fl["Taille"]], fl)
        if lu != attendu_libelle:
            return fermer_et_refuser(-1, "Rang %d : ce choix est '%s', pas '%s' -- rien n'est "
                                         "supprime." % (rang, lu, attendu_libelle))

    reserve = (ctypes.c_ubyte * 1)(ord("R"))

    def atteindre(n, attendu_octets):
        """Se repositionner et remonter n fois en reserve (mode R) : True sur l'enregistrement
        attendu, octet pour octet."""
        poser(tdf)
        r = 0
        for _ in range(n):
            r = dll.xisam_tpreadlong(ctypes.c_ushort(tache), tdf, rec, ctypes.c_ushort(taille), reserve)
            if r != 0:
                break
        return r == 0 and bytes(rec) == attendu_octets

    modifie = ("Rang %d : le choix relu n'est pas celui du releve (fichier modifie entre-temps ?) "
               "-- rien n'est supprime." % rang)
    if rang == 1:
        # 2a. Le premier enregistrement prend le contenu du deuxieme et garde sa definition.
        neuf = bytearray(groupe[1])
        for nom in meta_rang["Definition"]:
            f = fmap[nom]
            neuf[f["Offset"]:f["Offset"] + f["Taille"]] = groupe[0][f["Offset"]:f["Offset"] + f["Taille"]]
        if not atteindre(len(groupe), groupe[0]):
            return fermer_et_refuser(2, modifie)
        ret = dll.xisam_trewritelong(ctypes.c_ushort(tache), tdf,
                                     (ctypes.c_ubyte * taille).from_buffer_copy(bytes(neuf)),
                                     ctypes.c_ushort(taille))
        if ret != 0:
            return fermer_et_refuser(ret, ERROR_MESSAGES.get(ret, "Erreur inconnue (%s)" % ret))
        # 2b. Puis le deuxieme est retire. S'il ne peut pas l'etre, son choix figure deux fois.
        if not atteindre(len(groupe) - 1, groupe[1]):
            return fermer_et_refuser(2, "Rang 1 : le premier choix a pris le contenu du deuxieme, "
                                        "mais le deuxieme n'a pas pu etre relu pour etre retire -- "
                                        "il figure deux fois ; restaurer la sauvegarde .devkit.bak.")
    elif not atteindre(len(groupe) - rang + 1, cible):
        return fermer_et_refuser(2, modifie)
    ret = dll.xisam_tdeletelong(ctypes.c_ushort(tache), tdf, rec, ctypes.c_ushort(taille))
    dll.xisam_tcloselong(ctypes.c_ushort(tache), tdf)
    if ret != 0:
        return {"written": False, "skipped": False, "error_code": ret,
                "message": ERROR_MESSAGES.get(ret, "Erreur inconnue (%s)" % ret)}

    # 3. Les choix suivants a valeur vide prennent un rang de moins.
    renumerotes = []
    for k in range(rang, len(groupe)):
        b = groupe[k]
        if fv and not b[fv["Offset"]:fv["Offset"] + fv["Taille"]].strip():
            libelle = valeur_lue(b[fl["Offset"]:fl["Offset"] + fl["Taille"]], fl) if fl else "?"
            renumerotes.append("'%s' : %d -> %d" % (libelle, k + 1, k))
    avertissement = None
    if renumerotes:
        avertissement = ("Choix de rang %d supprime : les choix suivants, a valeur vide, prennent "
                         "un rang de moins ; une donnee NUMERIQUE, qui stocke ce rang, change donc "
                         "de valeur -- %s. Adapter le code qui utilise ces valeurs." %
                         (rang, ", ".join(renumerotes)))
    return {"written": True, "skipped": False, "error_code": 0, "message": "OK delete",
            "redater": valeurs, "structure": structure, "avertissement": avertissement}


def delete_single(dll, tache, entry, structure_dir, dry_run, dico_paths=None, skip_dict_check=False):
    """Supprime un enregistrement existant.

    Sequence : open -> tpreadlong R (reserve) -> verification exacte -> tdeletelong -> close.
    Revision 2026-04-22 : unifie avec update_single sur tpreadlong mode R.
    Remplace l'usage historique de tpreadlong mode F (tolerant = risque corruption).
    Avec `Rang` (multi-choix) : supprime le choix de ce rang (supprimer_par_rang).
    """
    fichier = entry["Fichier"]
    struct_ref = entry["Structure"]
    donnees = entry["Donnees"]
    key = entry.get("Key")

    if not key:
        return {"written": False, "skipped": False, "error_code": -1,
                "message": "delete : 'Key' est requis (nom d'index logique ou lettre DLL + KeyFields)"}

    struct_path = os.path.join(structure_dir, struct_ref)
    if not os.path.isfile(struct_path):
        return {"written": False, "skipped": False, "error_code": -1,
                "message": f"Structure introuvable : {struct_path}"}

    structure = load_structure(struct_path)
    try:
        letter, key_fields = resolve_key(structure, key, entry.get("KeyFields"))
    except ValueError as e:
        return {"written": False, "skipped": False, "error_code": -1, "message": str(e)}
    key = letter
    record_size = structure["TailleEnreg"]
    fields = structure["Structure"]

    # Garde-fou anti-corruption : la taille declaree doit correspondre a une table reelle du fichier
    refus = _guardrail_or_none(structure, fichier, dico_paths, skip_dict_check)
    if refus is not None:
        return refus

    if entry.get("Rang") is not None:
        return supprimer_par_rang(dll, tache, entry, structure, dry_run)

    if dry_run:
        return {"written": True, "skipped": False, "error_code": 0,
                "message": "Dry run : delete valide (non applique)"}

    tdf = make_tdf(fichier)
    mode_open = (ctypes.c_ubyte * 1)(OPEN_MODE_SHARED)
    ret = dll.xisam_topenlong(ctypes.c_ushort(tache), tdf, mode_open)
    if ret != 0:
        msg = ERROR_MESSAGES.get(ret, f"Erreur inconnue ({ret})")
        return {"written": False, "skipped": False, "error_code": ret,
                "message": f"Ouverture echouee : {msg}"}

    try:
        build_tdf_key(tdf, key, key_fields, donnees, fields)
    except ValueError as e:
        dll.xisam_tcloselong(ctypes.c_ushort(tache), tdf)
        return {"written": False, "skipped": False, "error_code": -1, "message": str(e)}

    # Une cle que portent PLUSIEURS enregistrements ne designe pas la cible : refus.
    if cle_partagee(dll, tache, tdf, record_size, donnees, key_fields, fields):
        dll.xisam_tcloselong(ctypes.c_ushort(tache), tdf)
        return {"written": False, "skipped": False, "error_code": -1,
                "message": MSG_CLE_PARTAGEE}
    build_tdf_key(tdf, key, key_fields, donnees, fields)     # la sonde a deplace TDF.KEY

    # Positionner + reserver via tpreadlong mode R (Reserve) : acquiert un lock
    # record-by-record. Le positionnement est porte par TDF.KEY : tpreadlong rend le DERNIER
    # enregistrement de cle inferieure ou egale (mesure), d'ou la verification de cle.
    # Revision 2026-04-22 : remplace l'usage historique de tpreadlong mode F
    # (F = "Forcee" = tolerant, positionne sur l'enreg le plus proche = risque corruption).
    current_rec = (ctypes.c_ubyte * record_size)()
    mode_read = (ctypes.c_ubyte * 1)(ord("R"))
    ret = dll.xisam_tpreadlong(
        ctypes.c_ushort(tache), tdf, current_rec,
        ctypes.c_ushort(record_size), mode_read,
    )
    if ret != 0:
        dll.xisam_tcloselong(ctypes.c_ushort(tache), tdf)
        msg = ERROR_MESSAGES.get(ret, f"Erreur inconnue ({ret})")
        return {"written": False, "skipped": False, "error_code": ret,
                "message": f"Enreg cible introuvable : {msg}"}

    # VERIFICATION CRITIQUE : le positionnement peut glisser sur un enreg voisin
    # si la cle cible n'existe pas. Toujours verifier champ par champ que la cle correspond
    # exactement. Sans cette verif, on risque de supprimer un autre enreg (corruption silencieuse).
    if not record_matches_key_fields(current_rec, donnees, key_fields, fields):
        dll.xisam_tcloselong(ctypes.c_ushort(tache), tdf)
        return {"written": False, "skipped": False, "error_code": 2,
                "message": MSG_CLE_REFUSEE}

    # Supprimer
    ret = dll.xisam_tdeletelong(
        ctypes.c_ushort(tache), tdf, current_rec,
        ctypes.c_ushort(record_size),
    )
    dll.xisam_tcloselong(ctypes.c_ushort(tache), tdf)

    if ret == 0:
        return {"written": True, "skipped": False, "error_code": 0, "message": "OK delete"}
    msg = ERROR_MESSAGES.get(ret, f"Erreur inconnue ({ret})")
    return {"written": False, "skipped": False, "error_code": ret, "message": msg}


def write_single(dll, tache, entry, structure_dir, dry_run, dico_paths=None, skip_dict_check=False):
    """Ecrit un enregistrement unique. Retourne un dict resultat."""
    fichier = entry["Fichier"]
    struct_ref = entry["Structure"]
    donnees = entry["Donnees"]

    # Resoudre le chemin de la structure
    struct_path = os.path.join(structure_dir, struct_ref)
    if not os.path.isfile(struct_path):
        return {"written": False, "skipped": False, "error_code": -1,
                "message": f"Structure introuvable : {struct_path}"}

    # Charger la structure
    structure = load_structure(struct_path)
    record_size = structure["TailleEnreg"]
    fields = structure["Structure"]

    # Garde-fou anti-corruption : la taille declaree doit correspondre a une table reelle du fichier
    refus = _guardrail_or_none(structure, fichier, dico_paths, skip_dict_check)
    if refus is not None:
        return refus

    # Construire l'enregistrement (une valeur qui ne peut pas s'ecrire refuse l'entree,
    # --dry-run compris)
    try:
        rec, warnings = build_record(donnees, fields, record_size)
        groupe = groupe_a_redater(structure, donnees)
    except ValueError as e:
        return {"written": False, "skipped": False, "error_code": -1,
                "message": f"Refus, aucune ecriture : {e}"}
    for w in warnings:
        print(f"  Warning: {w}", file=sys.stderr)

    if dry_run:
        return {"written": True, "skipped": False, "error_code": 0,
                "message": "Dry run : enregistrement valide (non ecrit)"}

    # Ouvrir le fichier ISAM
    tdf = make_tdf(fichier)
    mode_open = (ctypes.c_ubyte * 1)(OPEN_MODE_SHARED)
    ret = dll.xisam_topenlong(ctypes.c_ushort(tache), tdf, mode_open)
    if ret != 0:
        msg = ERROR_MESSAGES.get(ret, f"Erreur inconnue ({ret})")
        return {"written": False, "skipped": False, "error_code": ret,
                "message": f"Ouverture echouee : {msg}"}

    # Ecrire
    mode_write = (ctypes.c_ubyte * 1)(WRITE_MODE)
    ret = dll.xisam_twritelong(
        ctypes.c_ushort(tache), tdf, rec,
        ctypes.c_ushort(record_size), mode_write,
    )

    # Fermer
    dll.xisam_tcloselong(ctypes.c_ushort(tache), tdf)

    if ret == 0:
        return {"written": True, "skipped": False, "error_code": 0, "message": "OK",
                "redater": groupe, "structure": structure}
    elif ret == 9:
        return {"written": False, "skipped": True, "error_code": 9,
                "message": ERROR_MESSAGES[9]}
    else:
        msg = ERROR_MESSAGES.get(ret, f"Erreur inconnue ({ret})")
        return {"written": False, "skipped": False, "error_code": ret,
                "message": msg}


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Ecrit des enregistrements dans des fichiers ISAM Divalto"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--params-file",
        help="Fichier JSON data (unitaire ou batch)"
    )
    group.add_argument(
        "--stdin", action="store_true",
        help="Lire le JSON data depuis stdin"
    )
    parser.add_argument(
        "--structure-dir", default=None,
        help="Repertoire des structures JSON (defaut : repertoire du params-file)"
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Valide sans ecrire (fonctionne sans la DLL)"
    )
    parser.add_argument(
        "--op", choices=["insert", "update", "delete"], default="insert",
        help="Operation a effectuer (defaut : insert)"
    )
    parser.add_argument(
        "--dico-path", action="append", default=None, metavar="DIR",
        help="Repertoire ou chercher le dictionnaire .dhsd declare par la structure "
             "(cumulable). Defaut : repertoire du fichier .dhfi cible. Utile quand le dico "
             "est deporte (ex. fichiers d'erreur dans objets/, dico dans fichiers/)."
    )
    parser.add_argument(
        "--no-backup", action="store_true",
        help="Ne PAS sauvegarder avant ecriture. Par defaut le script sauvegarde les DEUX "
             "fichiers de la paire ISAM (.dhfi ET .dhfd) en <fichier>.devkit.bak avant la "
             "premiere ecriture -- un .dhfi seul ne permet pas de revenir en arriere. Une "
             "sauvegarde par fichier et par execution, glissante ; une copie .bak faite a la "
             "main n'est jamais touchee."
    )
    parser.add_argument(
        "--skip-dict-check", action="store_true",
        help="Desactive le garde-fou structure<->dictionnaire (verification de la taille "
             "d'enregistrement). A n'utiliser qu'en connaissance de cause."
    )
    parser.add_argument("--dll-path", default=None,
                        help="Chemin explicite de DhxIsam64.dll (sinon : --sys-dir, env DIVALTO_SYS_DIR, registre Divalto, puis C:\\divalto\\sys)")
    parser.add_argument("--sys-dir", default=None,
                        help="Repertoire sys/ de Divalto contenant DhxIsam64.dll (override du registre)")
    args = parser.parse_args()

    # Resoudre structure-dir
    if args.structure_dir:
        structure_dir = args.structure_dir
    elif args.params_file:
        structure_dir = os.path.dirname(os.path.abspath(args.params_file))
    else:
        structure_dir = os.getcwd()

    # Charger les parametres
    try:
        if args.stdin:
            raw = json.loads(sys.stdin.read())
            entries = []
            if isinstance(raw, list):
                for item in raw:
                    entries.extend(_expand_entry(item))
            else:
                entries.extend(_expand_entry(raw))
        else:
            entries = load_params(args.params_file)
    except (FileNotFoundError, json.JSONDecodeError, KeyError, ValueError) as e:
        print(f"Erreur chargement params : {e}", file=sys.stderr)
        sys.exit(2)

    total = len(entries)
    avertissements = []
    written = 0
    skipped = 0
    errors = []

    # Charger la DLL (sauf dry-run)
    dll = None
    task_id = TASK_ID
    if not args.dry_run:
        dll = load_dll(resolve_dll_path(args.dll_path, args.sys_dir))
        if dll is None:
            sys.exit(2)

        # Acquerir un slot de tache (15 par defaut, sinon fallback 2..16)
        acquired = None
        for candidate in [TASK_ID] + [t for t in range(2, 17) if t != TASK_ID]:
            ret = dll.xisam_begin(ctypes.c_ushort(candidate))
            if ret == candidate:
                acquired = candidate
                break
        if acquired is None:
            print("xisam_begin : aucun slot libre (2..16)", file=sys.stderr)
            sys.exit(2)
        task_id = acquired

    # Dispatcher par operation
    op_funcs = {
        "insert": write_single,
        "update": update_single,
        "delete": delete_single,
    }
    op_fn = op_funcs[args.op]

    backups = []
    groupes = {}                   # groupes (multi-choix) a redater apres les ecritures
    redates = []
    overlay_avertis = set()
    try:
        for i, entry in enumerate(entries):
            # Cible standard alors qu'un overlay existe : le dire AVANT d'ecrire, et
            # une seule fois par fichier (un lot de 200 entrees ne doit pas produire
            # 200 fois le meme avertissement). Emis aussi en --dry-run : c'est
            # precisement le moment ou l'on veut l'entendre.
            msg_overlay = avertissement_overlay(entry["Fichier"])
            if msg_overlay and entry["Fichier"] not in overlay_avertis:
                overlay_avertis.add(entry["Fichier"])
                avertissements.append({"file": entry["Fichier"], "message": msg_overlay})
                print("  AVERTISSEMENT: %s" % msg_overlay, file=sys.stderr)

            # `Rang` designe un choix a RETIRER : ailleurs il serait ignore en silence.
            if entry.get("Rang") is not None and args.op != "delete":
                errors.append({"index": i, "file": entry["Fichier"], "error_code": -1,
                               "message": "Rang : reserve a --op delete (retrait d'un choix "
                                          "de multi-choix) -- rien n'est ecrit pour cette "
                                          "entree."})
                continue

            # Filet de securite AVANT toute ecriture reelle : une fois l'ecriture
            # faite dans un .dhfi il n'existe aucun retour arriere integre.
            if not args.dry_run and not args.no_backup:
                try:
                    backups.extend(sauvegarder_isam(entry["Fichier"]))
                except OSError as e:
                    errors.append({"index": i, "file": entry["Fichier"],
                                   "error_code": -1,
                                   "message": f"Sauvegarde impossible, ecriture annulee : {e}"})
                    continue

            result = op_fn(dll, task_id, entry, structure_dir, args.dry_run,
                           args.dico_path, args.skip_dict_check)

            if result.get("avertissement"):
                avertissements.append({"file": entry["Fichier"], "message": result["avertissement"]})
                print("  AVERTISSEMENT: %s" % result["avertissement"], file=sys.stderr)
            if result["written"]:
                written += 1
                if result.get("redater") is not None:
                    cle_groupe = (entry["Fichier"], json.dumps(result["redater"], sort_keys=True))
                    groupes.setdefault(cle_groupe, (entry["Fichier"], result["structure"],
                                                    result["redater"]))
            elif result["skipped"]:
                skipped += 1

            if result["error_code"] != 0:
                errors.append({
                    "index": i,
                    "file": entry["Fichier"],
                    "error_code": result["error_code"],
                    "message": result["message"],
                })

        # Un multi-choix ecrit est redate EN ENTIER, une fois par groupe, apres les
        # ecritures du lot -- comme l'outil natif quand il enregistre un choix.
        for fichier, structure, valeurs in groupes.values():
            n, erreur = redater_groupe(dll, task_id, fichier, structure, valeurs)
            redates.append({"file": fichier, "groupe": valeurs, "enregistrements": n})
            if erreur:
                errors.append({"index": None, "file": fichier, "error_code": -1,
                               "message": erreur})
    finally:
        if dll is not None:
            # Sur un chemin UNC, `xisam_end` leve a son tour : sans ce try, la trace
            # finale montre l'echec de la FERMETURE et l'erreur d'origine disparait.
            try:
                dll.xisam_end(ctypes.c_ushort(task_id))
            except OSError as e:
                print(f"  Warning: xisam_end a echoue ({e}) -- l'erreur ci-dessus est "
                      f"celle d'origine.", file=sys.stderr)

    # Succes si tout ecrit ou seulement des doublons (code 9)
    all_only_exist = all(e["error_code"] == 9 for e in errors) if errors else True
    success = (written + skipped == total) and all_only_exist

    output = {
        "success": success,
        "total": total,
        "written": written,
        "skipped": skipped,
        "backups": backups,
        "redates": redates,
        "avertissements": avertissements,
        "errors": errors,
    }

    json.dump(output, sys.stdout, indent=2, ensure_ascii=False)
    print()

    if not success and errors:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
