#!/usr/bin/env python3
"""Genere les 5 blocs INI a inserer dans un dictionnaire .dhsd pour ajouter une table.

Usage:
    py managing-diva-dictionaries/scripts/generate_dhsd_block.py \
        --table MonEntite \
        --description "Description de la table" \
        --ce-value A \
        --base GtfMonEntite \
        --base-prefix Gtf \
        --dict-name gtfdd \
        --fields fields.json \
        --output output_blocks.json

    Ou avec --stdin pour lire les parametres JSON depuis stdin :
    echo '{ ... }' | py .../generate_dhsd_block.py --stdin --output output.json

Format JSON d'entree (fields.json ou stdin) :
{
    "table": "MonEntite",
    "description": "Description de la table",
    "ce_value": "A",
    "base": "GtfMonEntite",
    "base_prefix": "Gtf",
    "dict_name": "gtfdd",
    "creator": "<login_diva>",
    "u_field_size": 0,
    "no_audit": false,
    "filler_size": 0,
    "fields": [
        {"name": "ChampMetier1", "nature": "20", "description": "Description champ 1"},
        {"name": "ChampMetier2", "nature": "8", "description": "Description champ 2"},
        {"name": "Prix", "nature": "10,2", "description": "Prix unitaire"}
    ],
    "indexes": [
        {"name": "Index_A", "description": "Index primaire", "unique": false,
         "fields": ["Dos", "ChampMetier1"]}
    ]
}

Sortie JSON: {table, blocks: {champs[], table_block, base_block, indexes[], indexl_lines[]},
              positions: {field: {position, size}}, taille, summary}

`summary` porte aussi : `creator` (login estampille), `u_field` (null = absence
DELIBEREE de container U) et `audit_fields` (bool).

Options ajoutees par (#207 / #245) :
  --user <login_diva>   OBLIGATOIRE -- estampille dans chaque ligne Version=.
                        Avant, toutes portaient "Claude" : tracabilite rompue.
  --u-field-size 0      Defaut. PAS de container U : c'est la convention pour une
                        table dont l'integrateur est proprietaire. En ajouter un
                        n'est pas faux (--u-field-size 500), c'est un choix.
  --no-audit            Ne pas ajouter UserCr/UserMo/UserCrDh/UserMoDh.

Le discriminateur `Ce1` reste TOUJOURS genere : une table peut exister sans
discriminateur, mais en prevoir un fait partie des bonnes pratiques (cf.
reference/dhsd-5-zones.md, "Table sans discriminateur").

Base deja existante : ne pas inserer le bloc [BASE] genere ; rattacher la table
par `insert_dhsd_blocks.py --attach-to-base <NomBase>`.

Exit codes: 0 = succes, 1 = erreur utilisateur, 2 = erreur interne
"""

import argparse
import json
import os
import re
import string
import sys
import time

# Ajouter le repertoire parent pour importer nature_to_size
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nature_to_size import nature_to_size
from _ecriture_sure import ecrire_texte
from generate_surcharge_field import now_filetime_hex_le  # noqa: E402


# Champs standard toujours presents (dans l'ordre)
STANDARD_FIELDS_BEFORE = [
    {"name": "Ce1", "nature": "1", "description": "Code enregistrement", "standard": True},
    {"name": "Dos", "nature": "8", "description": "Dossier", "standard": True},
]

STANDARD_FIELDS_AFTER = [
    {"name": "UserCr", "nature": "20", "description": "Utilisateur createur", "standard": True},
    {"name": "UserMo", "nature": "20", "description": "Utilisateur modificateur", "standard": True},
    {"name": "UserCrDh", "nature": "DH", "description": "Timestamp creation", "standard": True},
    {"name": "UserMoDh", "nature": "DH", "description": "Timestamp modification", "standard": True},
]


def generate_timestamp():
    """Genere un timestamp au format DIVA (AAAAMMJJHHMMSS)."""
    return time.strftime("%Y%m%d%H%M%S")


def generate_datem():
    """Valeur d'un DateM / DateMIndex : l'heure courante en FILETIME Windows, 16 chiffres
    hexadecimaux MAJUSCULES, comme au standard X.13 (2 988 DateM d'index sur 2 988). Elle
    etait tiree au hasard, en minuscules."""
    return now_filetime_hex_le()


def pad_name(name, width=20):
    """Padde un nom a la largeur donnee (convention Version= dans .dhsd)."""
    return name.ljust(width)[:width]


MAX_CREATOR = 20


def valider_creator(creator):
    """Valide l'identifiant estampille dans les lignes Version=.

    C'est le **login DIVA** du developpeur -- pas son login Windows. Le script ne
    peut donc pas le deviner : il est OBLIGATOIRE, comme dans le script voisin
    generate_surcharge_field.py qui exige deja --user. Avant ce correctif, toutes
    les lignes Version= portaient "Claude", ce qui rompait la tracabilite.

    Deux gardes, pour la raison meme qui a motive la demande :
      - une virgule casserait la ligne Version= (champs separes par des virgules) ;
      - au-dela de 20 caracteres, le padding tronquerait en SILENCE -- donc on
        refuse au lieu de tronquer.
    """
    if creator is None or not str(creator).strip():
        raise ValueError(
            "Identifiant createur manquant : passer --user <login_diva> (ou la cle "
            "'creator' du JSON). C'est le login DIVA du developpeur, estampille dans "
            "chaque ligne Version= ; aucune valeur par defaut n'est inventee.")
    creator = str(creator).strip()
    if "," in creator:
        raise ValueError(
            f"Identifiant createur invalide : '{creator}' contient une virgule, qui "
            f"casserait la ligne Version= (format a champs separes par des virgules).")
    if len(creator) > MAX_CREATOR:
        raise ValueError(
            f"Identifiant createur trop long : '{creator}' ({len(creator)} car.) depasse "
            f"{MAX_CREATOR}. Il serait tronque en silence, ce qui detruirait la "
            f"tracabilite recherchee -- utiliser un login de {MAX_CREATOR} car. maximum.")
    return creator


def generate_version_line(creator):
    """Genere une ligne Version= standard. `creator` = login DIVA, obligatoire."""
    ts = generate_timestamp()
    padded = pad_name(creator)
    return f"Version=1,{ts},{padded},{ts},{padded}"


def compute_positions(all_fields):
    """Calcule les positions de tous les champs (regle : pas de trou).

    Args:
        all_fields: liste de dicts avec 'name' et 'nature'

    Returns:
        list de dicts avec 'name', 'nature', 'position', 'size' ajoutes
    """
    position = 1
    result = []
    for field in all_fields:
        info = nature_to_size(str(field["nature"]))
        if info is None:
            raise ValueError(f"Nature invalide pour le champ '{field['name']}': {field['nature']}")
        size = info["size"]
        result.append({
            **field,
            "position": position,
            "size": size,
        })
        position += size
    return result


def generate_champ_blocks(fields, table_name, u_field_size, creator):
    """Genere les blocs [CHAMP] pour les champs metier + U-field.

    Ne genere PAS de [CHAMP] pour les champs standard (Ce1, Dos, UserCr, etc.)
    ni pour Filler (mot-cle special).

    `u_field_size = 0` signifie **pas de container U** : ni declaration [CHAMP],
    ni ligne de placement (cf. generate_all).
    """
    blocks = []
    version = generate_version_line(creator)

    # Champs metier
    for field in fields:
        block = (
            f"[CHAMP]\n"
            f"{version}\n"
            f"Nom={field['name']},{field.get('description', field['name'])},1\n"
            f"Gel=3\n"
            f"Nature={field['nature']}\n"
            f"NomOdbc={field['name']}\n"
            f"Flags=o,1,n,n,n,n,n,n,n"
        )
        blocks.append({"name": field["name"], "block": block})

    # U-field (uniquement si une taille a ete demandee)
    if u_field_size > 0:
        u_name = f"U{table_name}"
        block = (
            f"[CHAMP]\n"
            f"{version}\n"
            f"Nom={u_name},Reserve distributeur {table_name},1\n"
            f"Gel=3\n"
            f"Nature={u_field_size}\n"
            f"NomOdbc={u_name}\n"
            f"Flags=n,1,o,o,n,n,n,n,o"
        )
        blocks.append({"name": u_name, "block": block})

    return blocks


def generate_table_block(table_name, description, ce_value, positioned_fields, taille,
                         creator):
    """Genere le bloc [TABLE] complet."""
    version = generate_version_line(creator)
    date_m = generate_datem()
    date_m2 = generate_datem()

    lines = [
        "[TABLE]",
        version,
        f"Nom={table_name},{description},1",
        f"DateM={date_m},{date_m2}",
        f"NomOdbc={table_name}",
        f"Taille={taille},{taille}",
        "Pack=0,0",
        f"CE=Ce1,{ce_value}",
        "[CHAMPS]",
    ]

    for pf in positioned_fields:
        is_filler = pf["name"] == "Filler"
        repetition = pf.get("filler_size", 0) if is_filler else 0
        gel = 1 if is_filler else 3
        lines.append(f"Nom={pf['name']},{pf['position']},2,N,0,{repetition},N,{gel}")

    lines.append("[/CHAMPS]")

    return "\n".join(lines)


def generate_base_block(base_name, table_name, base_prefix, creator):
    """Genere le bloc [BASE] pour une base NOUVELLE.

    Si la base existe deja dans le dictionnaire, ce bloc ne doit PAS etre insere :
    la table se rattache a la base existante par une ligne `Nom=<table>,0` dans son
    `[TABLES]`. C'est le role de `insert_dhsd_blocks.py --attach-to-base`.
    """
    version = generate_version_line(creator)
    date_m = generate_datem()
    date_m_idx = generate_datem()
    fichier_name = base_name.upper()

    return (
        f"[BASE]\n"
        f"{version}\n"
        f"Nom={base_name},{table_name},1\n"
        f"DateM={date_m}\n"
        f"Fichier=I,0,{fichier_name}.dhfi\n"
        f"Versionbase=223\n"
        f"DateMIndex={date_m_idx}\n"
        f"[TABLES]\n"
        f"Nom={table_name},0\n"
        f"[/TABLES]"
    )


CE_VALUE_RE = re.compile(r"^[A-Z0-9]$")
# La lettre cle : « de A-Z et de a-z », et A differe de a (doc de l'editeur de dictionnaire,
# page Index). Au standard X.13 : 2 553 majuscules, 253 minuscules, aucun chiffre.
INDEX_LETTER_RE = re.compile(r"^[A-Za-z]$")


def validate_ce_value(ce_value, discriminator="Ce1"):
    """Regle DICT12 -- le generateur n'ecrit que `CE=Ce1,<1 caractere>`.

    Il pose toujours le champ `Ce1` (Nature=1) en tete de table, et le nomme dans la ligne
    `CE=` et dans la ligne `CLE=` de chaque index. Un autre discriminant demande (`CeBin`...)
    n'etait pas ecrit : il sautait le controle et le bloc sortait en `CE=Ce1,200`, exit 0.
    Il est donc refuse ; `discriminator` absent ou null vaut Ce1.

    Avec Ce1, ce_value doit etre 1 caractere alphanumerique majuscule (A-Z, 0-9). Un
    multi-chiffres type "200" fait echouer la compilation DIVA avec
    "La lettre cle doit etre un seul caractere".
    """
    if not isinstance(ce_value, str):
        raise ValueError(
            f"ce_value doit etre une chaine, recu : {type(ce_value).__name__}"
        )
    if discriminator is None:
        discriminator = "Ce1"
    if not isinstance(discriminator, str) or discriminator.strip().lower() != "ce1":
        raise ValueError(
            f"discriminator '{discriminator}' non genere : ce script n'ecrit que le "
            f"discriminant Ce1 (CE=Ce1,<1 caractere>). Un autre discriminant se declare "
            f"dans l'editeur de dictionnaire."
        )
    if not CE_VALUE_RE.match(ce_value):
        raise ValueError(
            f"ce_value invalide : '{ce_value}'. Avec le discriminant Ce1 (1 octet), "
            f"la valeur doit etre 1 caractere alphanumerique majuscule (A-Z, 0-9)."
        )


def derive_index_letter(idx_name, used_letters):
    """Derive une lettre cle (1 caractere A-Z ou a-z, casse gardee) pour un index.

    Strategie :
    1. Si Index_<X> ou X est 1 lettre : reutiliser X, dans sa casse (A differe de a)
    2. Sinon (Index_Pay, Index_Code...) : prendre la 1re lettre du suffixe
    3. Si conflit : allouer la 1re lettre libre A-Z, puis a-z (le standard le fait)

    Levant ValueError si A-Z et a-z sont deja toutes prises.
    """
    suffix = idx_name.replace("Index_", "", 1) if idx_name.startswith("Index_") else idx_name
    # Cas 1 : suffixe deja une lettre unique
    if len(suffix) == 1 and INDEX_LETTER_RE.match(suffix):
        candidate = suffix
        if candidate not in used_letters:
            return candidate
    # Cas 2 : 1re lettre du suffixe
    if suffix and suffix[0].isalpha():
        candidate = suffix[0].upper()
        if candidate not in used_letters:
            return candidate
    # Cas 3 : fallback alloc libre
    for c in string.ascii_uppercase + string.ascii_lowercase:
        if c not in used_letters:
            return c
    raise ValueError(
        f"Impossible de deriver une lettre cle pour '{idx_name}' : "
        f"A-Z et a-z toutes utilisees ({sorted(used_letters)})."
    )


def generate_index_blocks(indexes, base_name, ce_value, positioned_fields, creator):
    """Genere les blocs [INDEX]."""
    blocks = []
    version = generate_version_line(creator)

    # Construire un mapping nom -> {position, size} pour calculer les positions dans l'index
    field_map = {pf["name"]: pf for pf in positioned_fields}

    used_letters = set()
    for idx in indexes:
        date_m = generate_datem()
        letter = derive_index_letter(idx["name"], used_letters)
        # Regle DICT13 : la lettre cle doit etre 1 lettre, A-Z ou a-z
        if not INDEX_LETTER_RE.match(letter):
            raise ValueError(
                f"Lettre cle invalide pour index '{idx['name']}' : '{letter}' "
                f"(doit matcher [A-Za-z])"
            )
        used_letters.add(letter)
        unique = "o" if idx.get("unique", False) else "n"

        cle_line = f"CLE={base_name},{letter},Ce1,2,{ce_value},{unique},1,n"

        # Calculer les positions dans l'index (cumulees)
        idx_lines = []
        idx_pos = 1
        for field_name in idx["fields"]:
            if field_name not in field_map:
                raise ValueError(
                    f"Champ '{field_name}' de l'index '{idx['name']}' "
                    f"n'existe pas dans la table"
                )
            idx_lines.append(f"Nom={field_name},{idx_pos},0,")
            idx_pos += field_map[field_name]["size"]

        block = (
            f"[INDEX]\n"
            f"{version}\n"
            f"Nom={idx['name']},{idx.get('description', idx['name'])},1\n"
            f"DateM={date_m}\n"
            f"{cle_line}\n"
            f"[CHAMPS]\n"
            + "\n".join(idx_lines) + "\n"
            f"[/CHAMPS]\n"
            f"[/INDEX]"
        )
        blocks.append({"name": idx["name"], "block": block})

    return blocks


def generate_indexl_lines(indexes, base_name, table_name):
    """Genere les lignes [INDEXL]."""
    return [f"Nom={base_name},{table_name},{idx['name']},0" for idx in indexes]


def generate_all(params):
    """Genere tous les blocs a partir des parametres.

    Args:
        params: dict avec table, description, ce_value, base, base_prefix,
                dict_name, fields, indexes, u_field_size, filler_size

    Returns:
        dict: rapport complet
    """
    table_name = params["table"]
    description = params.get("description", table_name)
    ce_value = params["ce_value"]
    base_name = params["base"]
    base_prefix = params.get("base_prefix", "")
    # Defaut 0 = PAS de container U. La convention pour une table dont
    # l'integrateur est proprietaire est de ne pas en reserver ; en ajouter un
    # n'est pas faux, mais c'est un choix explicite (--u-field-size N).
    u_field_size = params.get("u_field_size", 0)
    no_audit = bool(params.get("no_audit", False))
    filler_size = params.get("filler_size", 0)
    user_fields = params["fields"]
    indexes = params.get("indexes", [])
    creator = valider_creator(params.get("creator"))

    # Garde-fou : Ce1 = 1 char alphanumerique majuscule (A-Z, 0-9)
    validate_ce_value(ce_value, discriminator=params.get("discriminator", "Ce1"))

    # Construire la liste complete des champs dans l'ordre
    all_fields = []
    all_fields.extend(STANDARD_FIELDS_BEFORE)
    all_fields.extend(user_fields)
    if not no_audit:
        all_fields.extend(STANDARD_FIELDS_AFTER)

    # Ajouter Filler si taille > 0
    if filler_size > 0:
        all_fields.append({
            "name": "Filler",
            "nature": str(filler_size),
            "description": "Bourrage",
            "filler_size": filler_size,
        })

    # Ajouter le container U seulement si une taille a ete demandee
    u_name = f"U{table_name}" if u_field_size > 0 else None
    if u_name:
        all_fields.append({
            "name": u_name,
            "nature": str(u_field_size),
            "description": f"Reserve distributeur {table_name}",
        })

    # Calculer les positions
    positioned = compute_positions(all_fields)

    # Calculer la taille totale
    last = positioned[-1]
    taille = last["position"] + last["size"] - 1

    # Generer les blocs
    champ_blocks = generate_champ_blocks(user_fields, table_name, u_field_size, creator)
    table_block = generate_table_block(table_name, description, ce_value, positioned, taille,
                                       creator)
    base_block = generate_base_block(base_name, table_name, base_prefix, creator)
    index_blocks = generate_index_blocks(indexes, base_name, ce_value, positioned, creator)
    indexl_lines = generate_indexl_lines(indexes, base_name, table_name)

    # Construire le mapping positions pour reference
    positions = {}
    for pf in positioned:
        positions[pf["name"]] = {"position": pf["position"], "size": pf["size"]}

    return {
        "table": table_name,
        "blocks": {
            "champs": champ_blocks,
            "table": table_block,
            "base": base_block,
            "indexes": index_blocks,
            "indexl": indexl_lines,
        },
        "positions": positions,
        "taille": taille,
        "summary": {
            "champs_declares": len(champ_blocks),
            "champs_dans_table": len(positioned),
            "indexes": len(index_blocks),
            "indexl_lines": len(indexl_lines),
            "taille_table": taille,
            "creator": creator,
            # `u_field: null` = absence DELIBEREE (aucun container demande) : une table
            # propre a l'integrateur sans zone U est valide.
            "u_field": None if u_name is None else {"name": u_name, "size": u_field_size},
            "audit_fields": not no_audit,
        },
    }


def main():
    parser = argparse.ArgumentParser(
        description="Genere les 5 blocs INI pour ajouter une table dans un .dhsd"
    )
    parser.add_argument("--stdin", action="store_true",
                        help="Lire les parametres JSON depuis stdin")
    parser.add_argument("--fields", default=None,
                        help="Chemin vers le fichier JSON des parametres")
    parser.add_argument("--table", default=None, help="Nom de la table")
    parser.add_argument("--description", default=None, help="Description de la table")
    parser.add_argument("--ce-value", default=None, help="Valeur CE (1-9, A-Z)")
    parser.add_argument("--base", default=None, help="Nom de la base physique")
    parser.add_argument("--base-prefix", default=None, help="Prefixe de la base (Gtf, Ccf...)")
    parser.add_argument("--dict-name", default=None, help="Nom du dictionnaire (gtfdd, ccfdd...)")
    parser.add_argument("--user", default=None,
                        help="OBLIGATOIRE. Login DIVA du developpeur, estampille dans "
                             "chaque ligne Version= (20 car. max, pas de virgule). "
                             "Peut aussi etre fourni par la cle 'creator' du JSON ; "
                             "l'option CLI est prioritaire.")
    parser.add_argument("--u-field-size", type=int, default=None,
                        help="Taille du container U en octets (defaut: 0 = PAS de "
                             "container U -- convention pour une table dont "
                             "l'integrateur est proprietaire)")
    parser.add_argument("--no-audit", action="store_true",
                        help="Ne pas ajouter les champs d'audit "
                             "(UserCr/UserMo/UserCrDh/UserMoDh)")
    parser.add_argument("--filler-size", type=int, default=0,
                        help="Taille du Filler en octets (defaut: 0 = pas de filler)")
    parser.add_argument("--output", default=None,
                        help="Chemin du fichier JSON de sortie (defaut: stdout)")

    args = parser.parse_args()

    # Charger les parametres
    params = None

    if args.stdin:
        try:
            params = json.load(sys.stdin)
        except json.JSONDecodeError as e:
            print(f"Erreur JSON stdin : {e}", file=sys.stderr)
            sys.exit(1)

    elif args.fields:
        try:
            with open(args.fields, "r", encoding="utf-8") as f:
                params = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError) as e:
            print(f"Erreur lecture fichier : {e}", file=sys.stderr)
            sys.exit(1)

    elif args.table:
        # Mode ligne de commande (sans champs metier - juste la structure)
        print("Erreur: en mode CLI, utiliser --fields ou --stdin pour fournir les champs",
              file=sys.stderr)
        sys.exit(1)

    else:
        parser.print_help()
        sys.exit(1)

    # Les options CLI sont prioritaires sur le JSON
    if args.user:
        params["creator"] = args.user
    if args.u_field_size is not None:
        params["u_field_size"] = args.u_field_size
    if args.no_audit:
        params["no_audit"] = True

    # Valider les parametres obligatoires
    required = ["table", "ce_value", "base", "fields"]
    for key in required:
        if key not in params or not params[key]:
            print(f"Parametre obligatoire manquant : '{key}'", file=sys.stderr)
            sys.exit(1)

    # Generer
    try:
        result = generate_all(params)
    except ValueError as e:
        print(f"Erreur de generation : {e}", file=sys.stderr)
        sys.exit(1)

    # Sortie
    if args.output:
        # Meme regle que les ecritures de .dhsd : on serialise et on encode AVANT d'ouvrir,
        # puis on remplace atomiquement. Un `--output` qui pointe sur un fichier existant
        # ne doit pas pouvoir etre tronque par une erreur survenue en cours d'ecriture.
        ecrire_texte(args.output, json.dumps(result, indent=2, ensure_ascii=False), "utf-8")
        print(f"Blocs generes dans {args.output}", file=sys.stderr)
    else:
        json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
        print()


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
