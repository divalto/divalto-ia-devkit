#!/usr/bin/env python3
"""Lit des enregistrements dans un fichier ISAM Divalto (.dhfi) via DhxIsam64.dll.

Usage :
    py read_isam.py --file "chemin/a5f.dhfi" --structure "structure_a5f_m4.json" --key "A4"
    py read_isam.py --file "chemin/g3f.dhfi" --structure "structure_xmenuf_m2.json" --key "A2" --key-value "FIC"
    py read_isam.py --file "chemin/a5f.dhfi" --structure "structure_a5f_m4.json" --key "A4" --max 5
    py read_isam.py --file "chemin/a5f.dhfi" --structure "structure_a5f_m4.json" --key "A4" --filter "ZoomNum=9490"
    py read_isam.py --file "chemin/g3f.dhfi" --structure "structure_xmenuf_m2.json" --key "A2" --reverse --max 3

Sortie JSON :
    {
        "success": true,
        "file": "chemin/a5f.dhfi",
        "records": [ { "Ce": "4", "ZoomNum": "9490", ... }, ... ],
        "count": 1
    }

Typage optionnel : chaque champ de la Structure peut declarer un Type :
    - "C" (caractere)  : rstrip -- preserve les espaces de tete
    - "N" (numerique)  : strip  -- supprime les espaces des 2 cotes
    - "D" (date)       : strip  -- supprime les espaces des 2 cotes (formatage a faire par l'appelant)
    - "B" (binaire)    : retour hex uppercase -- aucun decode texte (utile pour FILETIME, UID, etc.)
    - absent           : strip  -- comportement historique (back-compat)

Si un champ de type texte contient des bytes non decodables en cp1252, un warning
est emis sur stderr et les bytes invalides sont remplaces par "?".

Exit codes : 0 = succes, 1 = aucun enregistrement, 2 = erreur
"""

import argparse
import ctypes
import json
import os
import sys

ENCODING = "windows-1252"

DLL_NAME = "DhxIsam64.dll"
DEFAULT_SYS_DIR = r"C:\divalto\sys"

# --- Resolution du repertoire sys/ de Divalto (emplacement de DhxIsam64.dll) ---------
# Vendoring (copie autonome) : ne PAS importer le resolveur d'un autre skill.
# Ordre de resolution : --dll-path / --sys-dir (CLI) > env DIVALTO_SYS_DIR >
# registre Divalto (HKLM\SOFTWARE\[WOW6432Node\]Divalto\divalto.ini\System -> CheminUl1,
# puis \sys) > fallback C:\divalto\sys. Le chemin en dur sur C: cassait toute lecture
# ISAM sur un poste ou Divalto est installe ailleurs (ex. K:\). Discipline registre P-C :
# on lit UNIQUEMENT la valeur CheminUl1 sous les cles Divalto documentees.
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


def load_dll(dll_path):
    """Charge DhxIsam64.dll depuis le chemin resolu."""
    try:
        return ctypes.WinDLL(dll_path)
    except OSError:
        return None


def load_structure(path):
    """Charge le fichier de structure JSON."""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def decode_record(raw_bytes, structure):
    """Decode un enregistrement binaire en dict selon la structure.

    Si un champ declare un Type, applique la semantique :
        - "B" (binaire)   : raw_bytes.hex().upper() -- aucun decode texte
        - "C" (caractere) : rstrip (preserve leading spaces)
        - "N" (numerique) : strip (both sides)
        - "D" (date)      : strip (both sides)
        - absent / autre  : strip (both sides) -- comportement historique

    Decodage defensif : si le decode cp1252 echoue (bytes invalides), remplace par "?"
    et warning stderr, au lieu de planter tout le parcours.
    """
    result = {}
    for field in structure["Structure"]:
        offset = field["Offset"]
        size = field["Taille"]
        segment = raw_bytes[offset:offset + size]
        field_type = field.get("Type")
        if field_type == "B":
            result[field["Nom"]] = segment.hex().upper()
            continue
        try:
            raw = segment.decode(ENCODING)
        except UnicodeDecodeError as e:
            raw = segment.decode(ENCODING, errors="replace")
            print(
                f"Warning: decode cp1252 echoue sur {field['Nom']} "
                f"(offset {offset}, {size} octets) : {e}. Bytes invalides remplaces par '?'.",
                file=sys.stderr,
            )
        if field_type == "C":
            value = raw.rstrip()
        else:
            value = raw.strip()
        result[field["Nom"]] = value
    return result


def matches_filter(record, filters):
    """Verifie si un enregistrement correspond aux filtres."""
    for f in filters:
        key, val = f.split("=", 1)
        record_val = record.get(key, "").strip()
        filter_val = val.strip()
        if record_val != filter_val:
            return False
    return True


def chemin_unc(fichier: str) -> bool:
    r"""Dit si le chemin est un chemin UNC (\\serveur\partage\...).

    La DLL ISAM ne sait pas les ouvrir : `xisam_topenlong` leve
    `OSError: [WinError -532462766] 0xE0434352` -- une exception .NET brute, sans rapport
    visible avec le chemin, et `xisam_end` leve ensuite la meme. Mesure sur une copie
    designee par `\\localhost\c$\...` ; la meme lecture par le chemin local passe. On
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


INDEX = "champ de l'index"


def champ_de_rupture(structure, key):
    """(champ, origine, debut) : le champ que --key-value designe, d'ou on le tient, et la partie de
    ce champ que `key` donne deja ('' le plus souvent).

    La valeur de cle suit ce que `key` donne deja apres la lettre d'index. Avec un seul index de cette
    lettre declare dans `Keys`, c'est le champ de l'index qui commence a cette position : pour M2
    (index A = Ce, Reg, Ordre), `--key A2` couvre `Ce` et la valeur vise `Reg` ; `--key A` ne couvre
    rien et la valeur vise `Ce` ; `--key A2FI` commence `Reg`, et `--key-value C` le termine (`debut`
    = 'FI'). Sans un index unique et exploitable, le 2e champ de la structure (comportement
    historique, juste pour `--key A2` sur M2). Avant, c'etait toujours le 2e champ : `--key A
    --key-value 2` comparait `Reg` (vide sur le premier choix) a `2` et s'arretait au premier
    enregistrement, sans rien rendre ni rien dire.
    """
    champs = structure.get("Structure", [])
    tailles = {c["Nom"]: c["Taille"] for c in champs}
    lettre, reste = key[:1].upper(), key[1:]
    index = [k for k in (structure.get("Keys") or {}).values()
             if str(k.get("Letter", "")).upper() == lettre]
    if len(index) == 1:
        for nom in index[0].get("Fields", []):
            if nom not in tailles:
                break
            if not reste:
                return nom, "%s %s qui suit ce que --key donne" % (INDEX, lettre), ""
            if len(reste) < tailles[nom]:
                return nom, "%s %s que --key commence et que --key-value termine" % (INDEX, lettre), reste
            reste = reste[tailles[nom]:]
    if len(champs) > 1:
        return (champs[1]["Nom"], "2e champ de la structure, faute d'un index %s unique et exploitable dans Keys"
                % lettre, "")
    return None, None, ""


def valeur_de_cle(structure, key, key_value):
    """La valeur telle qu'elle se pose dans la cle TDF. Un champ d'index cadre a droite (`Justify:
    right` : `EnrNo`, `Ordre`...) se complete a gauche, comme dans l'enregistrement : `1325` sur
    `EnrNo` (9) devient `     1325` -- complete a droite, il positionnait apres tous les numeros
    courts, et la rupture rendait zero enregistrement. Sinon : la valeur ENTIERE, completee a 8 --
    la tronquer a 8 caracteres positionnait un Nc de multi-choix plus long (16) sur un voisin de meme
    debut (`AFFETAT_12` sur `AFFETAT_1`)."""
    champ, origine, debut = champ_de_rupture(structure, key)
    defn = next((c for c in structure.get("Structure", []) if c["Nom"] == champ), None)
    if (defn and defn.get("Justify") == "right" and (origine or "").startswith(INDEX) and not debut
            and len(key_value) <= defn["Taille"]):
        return key_value.rjust(defn["Taille"])
    return key_value.ljust(8)


def read_records(dll, file_path, structure, key, key_value=None, max_records=100, filters=None, reverse=False, reservation=b"P", compte=None):
    """Lit les enregistrements d'un fichier ISAM.

    Args:
        dll: DLL chargee
        file_path: chemin du fichier .dhfi
        structure: dict de structure (depuis JSON)
        key: cle d'index (ex: "A4", "A2")
        key_value: valeur de cle optionnelle pour positionner (ex: "FIC") ; la lecture s'arrete au
                   premier enregistrement dont le champ vise (champ_de_rupture) ne la porte plus
        compte: dict optionnel ; recoit `avant_filtres`, le nombre d'enregistrements lus dans la cle
                avant les filtres -- de quoi dire si c'est la cle ou un filtre qui a tout ecarte
        max_records: nombre max d'enregistrements a lire
        filters: liste de filtres "Champ=Valeur"
        reverse: parcours en sens inverse (positionne en fin via 0xFF en fin de cle)
        reservation: code de reservation passe a la DLL (defaut b"P" = Partage, pas de lock).
                     Autres valeurs officielles : b"F" (Forcee), b"R" (Reserve -- consomme la
                     table a ~1003 slots, a n'utiliser qu'en read-then-update).

    Revision 2026-04-22 : suppression des concepts `initial_mode` / `next_mode`.
    Le parametre `mode` de la DLL est un code de reservation uniquement (pas de direction).
    Le positionnement est entierement porte par la cle dans TDF (Greater-or-Equal implicite).
    La direction inverse est encodee par 0xFF en fin de cle, pas par le mode.

    Returns:
        (list of dict, error_message)
    """
    # Acquerir un slot (15 par defaut, fallback 2..16)
    acquired = None
    for candidate in [15, 14, 13, 12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 16]:
        r = dll.xisam_begin(ctypes.c_ushort(candidate))
        if r == candidate:
            acquired = candidate
            break
    if acquired is None:
        return None, "xisam_begin : aucun slot libre (2..16)"
    TACHE = ctypes.c_ushort(acquired)

    if chemin_unc(file_path):
        dll.xisam_end(TACHE)
        return None, MESSAGE_UNC % file_path

    # Creer TDF et ouvrir le fichier
    tdf = (ctypes.c_byte * 1024)(*([0x20] * 1024))
    path_bytes = file_path.encode(ENCODING)
    for i, b in enumerate(path_bytes[:256]):
        tdf[4 + i] = b

    ret = dll.xisam_topenlong(TACHE, tdf, b"P")
    if ret != 0:
        # Sur un chemin UNC, `xisam_end` leve a son tour et masque l'erreur d'origine.
        try:
            dll.xisam_end(TACHE)
        except OSError:
            pass
        return None, f"Erreur ouverture fichier: code {ret}"

    # Positionner la cle (KEY[0] = lettre index, KEY[1..] = valeur)
    for i, c in enumerate(key[:32]):
        tdf[261 + i] = ord(c)

    key_end = 261 + len(key)
    if key_value:
        # cadrage du champ vise (valeur_de_cle) : a droite pour un champ d'index cadre a droite,
        # sinon la valeur entiere completee a 8
        padded = valeur_de_cle(structure, key, key_value)
        for i, c in enumerate(padded[:256 - len(key)]):
            tdf[key_end + i] = ord(c)
        key_end += len(padded)

    # Pour reverse sans key_value : positionner en fin de cle (un seul octet 0xFF apres la cle logique suffit)
    if reverse and not key_value:
        if key_end < 517:
            tdf[key_end] = 0xFF

    record_size = structure["TailleEnreg"]
    record = (ctypes.c_byte * record_size)(*([0x20] * record_size))

    # Choix de la fonction de lecture :
    #   - treadlong pour parcours forward standard (positionnement + lecture)
    #   - tpreadlong pour parcours reverse (supporte positionnement par cle artificielle haute 0xFF)
    # Le `mode` passe n'est PAS un code de direction : c'est un code de reservation (voir docstring).
    read_fn = dll.xisam_tpreadlong if reverse else dll.xisam_treadlong

    # Premier read et iterations suivantes : meme code de reservation.
    # Positionnement et direction sont portes par TDF.KEY (lettre + valeur + eventuel 0xFF pour reverse).
    ret = read_fn(TACHE, tdf, record, record_size, reservation)

    check_field, _origine, debut = champ_de_rupture(structure, key) if key_value else (None, None, "")
    attendu = (debut + key_value).strip() if key_value else ""

    records = []
    count = 0
    saturation_warned = False
    while ret == 0 and count < max_records:
        raw = bytes(record)
        decoded = decode_record(raw, structure)

        # Si key_value, verifier que le champ qu'elle vise la porte encore (champ_de_rupture).
        # C'est la detection applicative de rupture de cle (Ce change, Reg change, etc.).
        if check_field:
            if decoded.get(check_field, "").strip() != attendu:
                break

        # Appliquer les filtres
        if filters:
            if matches_filter(decoded, filters):
                records.append(decoded)
        else:
            records.append(decoded)

        count += 1
        ret = read_fn(TACHE, tdf, record, record_size, reservation)

    # Avertissement si saturation de la table de reservations (mode R ou alias invalide)
    if ret == 46 and not saturation_warned:
        print(
            f"Warning: ret=46 detecte (table de reservations ISAM saturee). "
            f"Utilisez reservation='P' (par defaut) pour un parcours lecture seule, "
            f"ou liberez les reservations via close entre deux lectures 'R'.",
            file=sys.stderr,
        )

    dll.xisam_tcloselong(TACHE, tdf)
    dll.xisam_end(TACHE)

    if compte is not None:
        compte["avant_filtres"] = count
    return records, None


def main():
    # (2026-04-23) : force stdout en utf-8 pour que la sortie JSON soit lisible
    # par json.load(encoding="utf-8"). Sans ca, stdout est cp1252 sur Windows et les
    # accents du standard ERP (ex : "Creation", "Modele") deviennent des bytes 0xE9
    # non decodables en utf-8.
    if hasattr(sys.stdout, "reconfigure") and sys.stdout.encoding != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Lit des enregistrements dans un fichier ISAM Divalto"
    )
    parser.add_argument("--file", required=True, help="Chemin du fichier .dhfi")
    parser.add_argument("--structure", required=True, help="Chemin du fichier structure JSON")
    parser.add_argument("--structure-dir", default=None, help="Repertoire des structures")
    parser.add_argument("--key", required=True, help="Cle d'index (ex: A4, A2)")
    parser.add_argument("--key-value", default=None,
                        help="Valeur du champ d'index qui suit ce que --key donne deja : --key A2 --key-value FIC "
                             "(menu : Ce=2, Reg=FIC) ; --key A --key-value 2 (Ce=2)")
    parser.add_argument("--max", type=int, default=100, help="Nombre max d'enregistrements (defaut: 100)")
    parser.add_argument("--filter", action="append", default=[], help="Filtre Champ=Valeur (cumulable)")
    parser.add_argument("--fields", default=None, help="Champs a afficher (separes par virgule)")
    parser.add_argument("--reverse", action="store_true", help="Parcours en sens inverse (positionne via 0xFF en fin de cle TDF)")
    parser.add_argument("--reservation", default="P", choices=["F", "P", "R"],
                        help="Code de reservation DLL (defaut P=Partage, pas de lock). F=Forcee, R=Reserve (consomme la table a ~1003 slots)")
    parser.add_argument("--dll-path", default=None,
                        help="Chemin explicite de DhxIsam64.dll (sinon : --sys-dir, env DIVALTO_SYS_DIR, registre Divalto, puis C:\\divalto\\sys)")
    parser.add_argument("--sys-dir", default=None,
                        help="Repertoire sys/ de Divalto contenant DhxIsam64.dll (override du registre)")
    args = parser.parse_args()

    # Charger DLL (chemin resolu : CLI > env > registre Divalto > fallback)
    dll_path = resolve_dll_path(args.dll_path, args.sys_dir)
    dll = load_dll(dll_path)
    if dll is None:
        print(f"Erreur : DLL introuvable : {dll_path}", file=sys.stderr)
        sys.exit(2)

    # Resoudre chemin structure
    struct_path = args.structure
    if args.structure_dir:
        struct_path = os.path.join(args.structure_dir, args.structure)
    if not os.path.isfile(struct_path):
        print(f"Erreur : structure introuvable : {struct_path}", file=sys.stderr)
        sys.exit(2)

    # Charger structure
    try:
        structure = load_structure(struct_path)
    except Exception as e:
        print(f"Erreur chargement structure : {e}", file=sys.stderr)
        sys.exit(2)

    # Verifier fichier
    if not os.path.isfile(args.file):
        print(f"Erreur : fichier introuvable : {args.file}", file=sys.stderr)
        sys.exit(2)

    # Lire
    compte = {}
    records, error = read_records(
        dll, args.file, structure,
        key=args.key,
        key_value=args.key_value,
        max_records=args.max,
        filters=args.filter,
        reverse=args.reverse,
        reservation=args.reservation.encode("ascii"),
        compte=compte,
    )

    if error:
        print(f"Erreur : {error}", file=sys.stderr)
        sys.exit(2)

    if args.key_value and not records:
        # Un zero n'est pas muet : dire a quel champ la valeur a ete comparee -- ou, si la cle a rendu
        # des enregistrements, que ce sont les filtres qui les ont tous ecartes.
        champ, origine, debut = champ_de_rupture(structure, args.key)
        lus = compte.get("avant_filtres", 0)
        if lus:
            # `lus` est plafonne par --max : la lecture s'arrete la, il peut y en avoir d'autres
            borne = " (lecture arretee a --max %d, il peut y en avoir d'autres)" % args.max if lus >= args.max else ""
            print("%d enregistrement(s) lu(s) dont %s vaut %s%s, aucun ne passe le(s) filtre(s) %s."
                  % (lus, champ, ascii(debut + args.key_value), borne, ascii(args.filter)), file=sys.stderr)
        else:
            print("Aucun enregistrement dont %s vaut %s (%s) a partir de la cle %s."
                  % (champ, ascii(debut + args.key_value), origine, ascii(args.key)), file=sys.stderr)

    # Filtrer les champs si --fields
    if args.fields and records:
        field_list = [f.strip() for f in args.fields.split(",")]
        records = [{k: r[k] for k in field_list if k in r} for r in records]

    result = {
        "success": len(records) > 0,
        "file": args.file,
        "records": records,
        "count": len(records),
    }

    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    print()
    sys.exit(0 if records else 1)


if __name__ == "__main__":
    main()
