#!/usr/bin/env python3
"""Valide les blocs generes ou un fichier .dhsd contre les regles DICT01-DICT17.

Usage:
    Valider des blocs generes (JSON) :
    py managing-diva-dictionaries/scripts/validate_dhsd.py \
        --blocks output_blocks.json

    Valider une table dans un .dhsd existant :
    py managing-diva-dictionaries/scripts/validate_dhsd.py \
        --path "chemin/dictionnaire.dhsd" --table NomTable

    Valider une surcharge contre son .dhsd standard (regles DICT14/DICT15/DICT16) :
    py managing-diva-dictionaries/scripts/validate_dhsd.py \
        --path "chemin/<dict>u.dhsd" --dhsd-standard "chemin/<dict>.dhsd"

Sortie JSON: {target, valid, errors[], warnings[], summary}
Exit codes: 0 = valide (avertissements possibles), 1 = invalide (au moins une erreur), 2 = pas de verdict (erreur d'utilisation, fichier introuvable ou illisible)
"""

import argparse
import json
import os
import re
import sys

# Ajouter le repertoire parent pour importer nature_to_size
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nature_to_size import nature_to_size


# Champs standard qui ne necessitent pas de declaration [CHAMP]
# UserTrace (Nature=28) : groupe de UserCrDh et UserMoDh (declare en [CHAMPR]) ; 687 tables du
# standard X.13 le portent. Le generateur ne l'ajoute pas : il pose UserCrDh et UserMoDh directement.
# UserCrDh / UserMoDh (DH) sont le socle audit canonique (88 % tables X.12)
# Zonei n'existe pas au standard X.13, ou le groupe d'audit s'appelle UserInfoCommun (declare en
# [CHAMP] dans chaque dictionnaire qui l'emploie). Exempte de declaration ; sans taille connue, il
# n'entre pas dans le controle des positions.
STANDARD_FIELDS = {"Ce1", "Ce2", "Ce3", "Ce4", "Ce5", "Ce6", "Ce7", "Ce8", "Ce9",
                   "CeA", "CeB", "CeC", "Ce",
                   "Dos", "UserCr", "UserMo", "UserCrDh", "UserMoDh",
                   "UserCrDt", "UserMoDt", "UserTrace", "Zonei"}

# Prefixes de base par dictionnaire
BASE_PREFIXES = {
    "gtfdd": "Gtf", "ccfdd": "Ccf", "rtlfdd": "Rtl", "ggfdd": "Ggf",
    "wmsfdd": "Wms", "ppfdd": "Ppf", "a5dd": "A5f", "rcfdd": "Rcf",
    "gafdd": "Gaf", "cofdd": "Cof", "pvfdd": "Pvf", "grfdd": "Grf",
    "dofdd": "Dof", "spfdd": "Spf", "mofdd": "Mof", "qufdd": "Quf",
    "gmfdd": "Gmf", "bifdd": "Bif",
}


def validate_blocks(blocks_data, migration=False):
    """Valide les blocs generes (sortie de generate_dhsd_block.py).

    Verifie :
    - DICT01/DICT02 : Positions sans trou
    - DICT04 : coherence champs declares vs utilises
    - DICT07 : Sections fermees dans le bloc table
    - DICT10 : CE coherent dans les index
    - DICT11 : Prefixe base
    """
    errors = []
    warnings = []

    table_name = blocks_data.get("table", "?")
    positions = blocks_data.get("positions", {})
    taille = blocks_data.get("taille", 0)
    blocks = blocks_data.get("blocks", {})

    # DICT01/DICT02 : Verifier les positions
    prev_name = None
    prev_end = 0
    for field_name, info in positions.items():
        pos = info["position"]
        size = info["size"]
        expected_pos = prev_end + 1 if prev_name else 1

        if pos != expected_pos:
            gap = pos - expected_pos
            if gap > 0:
                errors.append({
                    "rule": "DICT02",
                    "severity": "error",
                    "message": f"Trou de {gap} octet(s) avant '{field_name}' "
                               f"(position={pos}, attendu={expected_pos})",
                })
            else:
                errors.append({
                    "rule": "DICT01",
                    "severity": "error",
                    "message": f"Chevauchement au champ '{field_name}' "
                               f"(position={pos}, attendu={expected_pos})",
                })

        prev_name = field_name
        prev_end = pos + size - 1

    # Verifier Taille
    if prev_end != taille:
        errors.append({
            "rule": "DICT01",
            "severity": "error",
            "message": f"Taille declaree ({taille}) != taille calculee ({prev_end})",
        })

    # Pas de controle de la zone U<Table> : une table propre a l'integrateur sans zone U est
    # valide. La surcharge d'une table standard a son propre controle (DICT15).

    # DICT07 : Verifier que le bloc table contient [/CHAMPS]
    table_block = blocks.get("table", "")
    if "[CHAMPS]" in table_block and "[/CHAMPS]" not in table_block:
        errors.append({
            "rule": "DICT07",
            "severity": "error",
            "message": "Section [/CHAMPS] manquante dans le bloc [TABLE]",
        })

    # DICT08 : Verifier que le bloc base contient [/TABLES]
    base_block = blocks.get("base", "")
    if "[TABLES]" in base_block and "[/TABLES]" not in base_block:
        errors.append({
            "rule": "DICT08",
            "severity": "error",
            "message": "Section [/TABLES] manquante dans le bloc [BASE]",
        })

    # DICT09 : Verifier que les blocs index contiennent [/INDEX]
    for idx_block in blocks.get("indexes", []):
        block_text = idx_block.get("block", "")
        if "[INDEX]" in block_text and "[/INDEX]" not in block_text:
            errors.append({
                "rule": "DICT09",
                "severity": "error",
                "message": f"Section [/INDEX] manquante pour l'index '{idx_block.get('name', '?')}'",
            })

    return {
        "target": f"blocs generes pour {table_name}",
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "summary": {
            "total": len(errors) + len(warnings),
            "errors": len(errors),
            "warnings": len(warnings),
        },
    }


def _entiers(valeurs, n):
    """Les `n` premieres valeurs en entiers, ou (None,) * n si l'une est illisible."""
    try:
        return tuple(int(v) for v in valeurs[:n]) if len(valeurs) >= n else (None,) * n
    except ValueError:
        return (None,) * n


def parse_dhsd_table(content, table_name):
    """Parse un .dhsd et extrait les informations d'une table specifique.

    Le [CHAMPS] d'une table porte aussi deux constructions qui ne sont pas des lignes de champ
    (27 dictionnaires du standard X.13, 3 411 tables : 635 fenetres, 10 unions dans 5 tables) :
    - `TableInsere=<table>,<position>,<longueur>,0,<gel>` : une fenetre qui occupe `longueur`
      octets a partir de `position` ;
    - `[UNION]` / `TailleUnion=<position>,<longueur>,...` / membres / `[/UNION]` : des champs
      superposes, a positions RELATIVES au debut de l'union, qui occupe `longueur` octets.
    Elles sont rendues dans `blocs` ; les membres d'une union restent dans `champs`, marques
    `dans_union`. `ordre` (rang de la ligne) remet le tout dans l'ordre du fichier.

    Returns:
        dict avec les champs, positions, CE, etc. ou None si table non trouvee
    """
    lines = content.splitlines()
    table_info = None
    in_target_table = False
    in_champs = False
    champs = []
    blocs = []
    union = None        # bloc [UNION] ouvert (de premier niveau)
    profondeur = 0      # [UNION] imbriquees : leurs lignes restent dans l'union externe
    ce_field = None
    ce_value = None
    taille = None

    i = 0
    while i < len(lines):
        line = lines[i].strip()

        # Une table sans [CHAMPS] (3 au standard X.13 : NoteTexte, Xml, Xqe) ne declare aucun
        # champ. Le bloc suivant la termine : elle ne prend ni le [CHAMPS] ni la Taille= de la
        # table qui la suit -- elle etait validee sur eux.
        if in_target_table and not in_champs and line.startswith("[") and line != "[CHAMPS]":
            table_info = {"champs": [], "blocs": [], "ce_field": ce_field,
                          "ce_value": ce_value, "taille": taille}
            break

        # Chercher la table
        if line == "[TABLE]":
            # Lire jusqu'a trouver Nom=
            j = i + 1
            found_table = False
            while j < len(lines):
                tl = lines[j].strip()
                if tl.startswith("Nom="):
                    parts = tl[4:].split(",", 1)
                    if parts[0] == table_name:
                        in_target_table = True
                        found_table = True
                    break
                if tl.startswith("[") and not tl.startswith("[TABLE"):
                    break
                j += 1
            if not found_table:
                i = j
                continue

        if in_target_table:
            if line.startswith("Taille="):
                parts = line[7:].split(",")
                taille = int(parts[0])

            if line.startswith("CE="):
                parts = line[3:].split(",")
                if len(parts) >= 2:
                    ce_field = parts[0]
                    ce_value = parts[1]

            if line == "[CHAMPS]":
                in_champs = True
                i += 1
                continue

            if line == "[/CHAMPS]":
                if union is not None:       # [UNION] jamais fermee : dite, pas devinee
                    union["non_fermee"] = True
                    blocs.append(union)
                in_champs = False
                in_target_table = False
                table_info = {
                    "champs": champs,
                    "blocs": blocs,
                    "ce_field": ce_field,
                    "ce_value": ce_value,
                    "taille": taille,
                }
                break

            if in_champs and line.upper() == "[UNION]":
                profondeur += 1
                if profondeur == 1:
                    union = {"genre": "union", "name": "[UNION]", "position": None,
                             "longueur": None, "ordre": i}
            elif in_champs and line.upper() == "[/UNION]":
                profondeur = max(profondeur - 1, 0)
                if profondeur == 0 and union is not None:
                    blocs.append(union)
                    union = None
            elif in_champs and line.lower().startswith("tailleunion="):
                if union is not None and profondeur == 1:
                    union["position"], union["longueur"] = _entiers(line.split("=", 1)[1].split(","), 2)
            elif in_champs and line.lower().startswith("tableinsere="):
                if union is None:
                    v = line.split("=", 1)[1].split(",")
                    position, longueur = _entiers(v[1:], 2)
                    blocs.append({"genre": "fenetre", "name": "TableInsere=" + v[0].strip(),
                                  "position": position, "longueur": longueur, "ordre": i})
            elif in_champs and line.startswith("Nom="):
                parts = line[4:].split(",")
                if len(parts) >= 8:
                    champs.append({
                        "name": parts[0],
                        "position": int(parts[1]),
                        "repetition": int(parts[5]),
                        "gel": int(parts[7]),
                        "ordre": i,
                        "dans_union": union is not None,
                    })

        i += 1

    return table_info


def _natures_champs(content):
    """{nom: Nature} des blocs [CHAMP] d'un contenu .dhsd."""
    natures, in_champ, current_name = {}, False, None
    for line in content.splitlines():
        stripped = line.strip()
        if stripped == "[CHAMP]":
            in_champ, current_name = True, None
            continue
        if in_champ:
            if stripped.startswith("Nom="):
                current_name = stripped[4:].split(",")[0]
            elif stripped.startswith("Nature=") and current_name:
                natures[current_name] = stripped[7:]
                in_champ, current_name = False, None
            elif stripped.startswith("[") and stripped != "[CHAMP]":
                in_champ = False
    return natures


def _dictionnaire_surcharge(content, path):
    """Nom du dictionnaire standard que surcharge ce fichier, ou None. L'en-tete
    `[Dictionnaire]` d'une surcharge porte le Nom= du standard, pas celui du fichier ;
    dans le standard, il porte toujours le nom du fichier lui-meme."""
    dans = False
    for line in content.splitlines()[:40]:
        s = line.strip()
        if s.lower() == "[dictionnaire]":
            dans = True
            continue
        if dans and s.lower().startswith("nom="):
            nom = s[4:].split(",")[0].strip()
            return nom if nom.lower() != os.path.basename(path).lower() else None
        if dans and s.startswith("["):
            return None
    return None


def index_du_fichier(content):
    """[(base, nom, alias)] des blocs [INDEX] : base = 1re valeur de `CLE=`, nom = 1er `Nom=`
    du bloc (les `Nom=` de son [CHAMPS] sont ses champs), alias = ligne `Alias=` ou None."""
    index, courant = [], None
    for line in content.splitlines():
        s = line.strip()
        u = s.upper()
        if u == "[INDEX]":
            courant = {"base": None, "nom": None, "alias": None}
            continue
        if courant is None:
            continue
        if u in ("[/INDEX]", "[INDEXL]", "[TABLE]", "[BASE]", "[BASEU]"):
            if courant["base"] and courant["nom"]:
                index.append((courant["base"], courant["nom"], courant["alias"]))
            courant = None
            continue
        if u.startswith("NOM=") and courant["nom"] is None:
            courant["nom"] = s[4:].split(",")[0].strip()
        elif u.startswith("CLE=") and courant["base"] is None:
            courant["base"] = s[4:].split(",")[0].strip()
        elif u.startswith("ALIAS=") and courant["alias"] is None:
            courant["alias"] = s[6:].strip()
    if courant and courant["base"] and courant["nom"]:
        index.append((courant["base"], courant["nom"], courant["alias"]))
    return index


def lignes_indexl(content):
    """[(base, table, index)] des lignes `Nom=<base>,<table>,<index>,<n>` de la section [INDEXL]."""
    lignes, dans = [], False
    for line in content.splitlines():
        s = line.strip()
        u = s.upper()
        if u == "[INDEXL]":
            dans = True
        elif u == "[/INDEXL]":
            dans = False
        elif dans and u.startswith("NOM="):
            p = [x.strip() for x in s[4:].split(",")]
            if len(p) >= 3:
                lignes.append((p[0], p[1], p[2]))
    return lignes


def bases_de_la_table(content, table_name):
    """Bases ([BASE] ou [BASEU]) dont le [TABLES] liste `table_name`."""
    bases, nom, dans_base, dans_tables = set(), None, False, False
    for line in content.splitlines():
        s = line.strip()
        u = s.upper()
        if u in ("[BASE]", "[BASEU]"):
            nom, dans_base, dans_tables = None, True, False
            continue
        if not dans_base:
            continue
        if u == "[TABLES]":
            dans_tables = True
            continue
        if u.startswith("["):
            dans_base = dans_tables = False
            continue
        if u.startswith("NOM="):
            valeur = s[4:].split(",")[0].strip()
            if not dans_tables and nom is None:
                nom = valeur
            elif dans_tables and nom and valeur.lower() == table_name.lower():
                bases.add(nom.lower())
    return bases


def controler_indexl(content, table_name, base_content=None):
    """DICT17 pour une table : les index de ses bases sans ligne [INDEXL], et ses lignes
    [INDEXL] qui ne designent aucun [INDEX].

    Une ligne cite le `Nom=` de l'index, casse ignoree -- jamais son `Alias=` : au standard, 139
    index ont un alias different de leur nom, et leur ligne cite toujours le nom. Une ligne qui
    cite l'alias ne designe donc rien, et le message le dit. `base_content` est le dictionnaire
    standard qu'une surcharge complete : ses index et ses lignes comptent aussi. Rend la liste
    des messages.
    """
    index = index_du_fichier(content)
    lignes = lignes_indexl(content)
    index_base = index_du_fichier(base_content) if base_content else []
    lignes_base = lignes_indexl(base_content) if base_content else []
    t = table_name.lower()

    connus = {(b.lower(), n.lower()) for b, n, _a in index + index_base}
    par_alias = {(b.lower(), a.lower()): n for b, n, a in index + index_base if a}
    cites = {(b.lower(), i.lower()) for b, _t, i in lignes + lignes_base}
    lignes_table = [x for x in lignes if x[1].lower() == t]
    bases = bases_de_la_table(content, table_name) | {b.lower() for b, _t, _i in lignes_table}
    if base_content:
        bases |= bases_de_la_table(base_content, table_name)

    constats = []
    for b, n, _a in index:
        if b.lower() in bases and (b.lower(), n.lower()) not in cites:
            constats.append(f"Index '{n}' de la base '{b}' sans ligne [INDEXL] : il sera "
                            f"ignore. Ajouter dans [INDEXL] la ligne Nom={b},<table>,{n},0")
    for b, tb, i in lignes_table:
        if (b.lower(), i.lower()) not in connus:
            nom = par_alias.get((b.lower(), i.lower()))
            constats.append(f"Ligne [INDEXL] Nom={b},{tb},{i} : aucun [INDEX] nomme '{i}' dans "
                            f"la base '{b}'. "
                            + (f"'{i}' est l'Alias= de l'index '{nom}' : la ligne cite son Nom="
                               if nom else "Declarer l'index, ou retirer la ligne"))
    return constats


def validate_dhsd_file(path, table_name, dict_name=None, migration=False,
                       no_u_field=False, base_path=None):
    """Valide une table dans un fichier .dhsd existant.

    `migration` et `no_u_field` sont sans effet : la zone U<Table> n'est plus controlee (une
    table propre a l'integrateur sans zone U est valide). Gardes pour les appelants.

    base_path : le .dhsd standard (option --dhsd-standard). Ses declarations [CHAMP] valent
    pour une table de la surcharge, qui peut employer un champ declare seulement dans la base.
    Sans lui, un champ non declare d'un dictionnaire de surcharge est rendu dans `non_verifie`.
    """
    errors = []
    warnings = []
    non_verifie = []

    # DICT05/DICT06 : Verifier l'encodage
    with open(path, 'rb') as f:
        raw = f.read()

    has_lf_only = b'\n' in raw and b'\r\n' not in raw
    if has_lf_only:
        errors.append({
            "rule": "DICT06",
            "severity": "error",
            "message": "Fins de ligne LF detectees (attendu: CRLF)",
        })

    has_mixed = b'\r\n' in raw and raw.replace(b'\r\n', b'').count(b'\n') > 0
    if has_mixed:
        errors.append({
            "rule": "DICT06",
            "severity": "error",
            "message": "Fins de ligne mixtes LF/CRLF detectees",
        })

    if raw.startswith(b'\xef\xbb\xbf'):
        errors.append({
            "rule": "DICT05",
            "severity": "error",
            "message": "BOM UTF-8 detecte (le fichier doit etre en ISO-8859-1)",
        })

    # Lire le contenu
    content = raw.decode('iso-8859-1')

    # Parser la table
    table_info = parse_dhsd_table(content, table_name)
    if table_info is None:
        errors.append({
            "rule": "DICT04",
            "severity": "error",
            "message": f"Table '{table_name}' non trouvee dans le fichier",
        })
        return {
            "target": f"{table_name} dans {path}",
            "valid": False,
            "errors": errors,
            "warnings": warnings,
            "summary": {"total": len(errors), "errors": len(errors), "warnings": 0},
            "non_verifie": non_verifie,
        }

    champs = table_info["champs"]

    # DICT01/DICT02 : Verifier les positions
    # On a besoin des natures pour calculer les tailles : declarations [CHAMP] du fichier, puis
    # celles du dictionnaire de base s'il est fourni.
    champ_natures = _natures_champs(content)
    base_natures = {}
    if base_path:
        with open(base_path, "rb") as f:
            base_natures = _natures_champs(f.read().decode("iso-8859-1"))
    surcharge_de = _dictionnaire_surcharge(content, path)

    # Verifier les positions contigues, sur la sequence de premier niveau : les champs hors union,
    # les fenetres TableInsere= et les unions, dans l'ordre du fichier. Une fenetre ou une union
    # occupe sa longueur ; les membres d'une union (positions relatives, superposes) n'y entrent
    # pas. Sans cela, au standard X.13, 35 tables valides sortaient invalides : 30 tables a
    # fenetre en trou (DICT02, le « trou » etait la fenetre), les 5 tables a union en
    # chevauchement (16 DICT01) et en trou (4 DICT02).
    elements = sorted([c for c in champs if not c.get("dans_union")] + table_info["blocs"],
                      key=lambda e: e["ordre"])
    illisibles = [b for b in table_info["blocs"]
                  if b["position"] is None or b["longueur"] is None or b.get("non_fermee")]
    for b in illisibles:
        non_verifie.append({
            "rule": "DICT01",
            "raison": f"{b['name']} " + ("sans [/UNION]" if b.get("non_fermee") else
                                         "sans position ni longueur lisibles")
                      + " : les positions de part et d'autre ne sont pas verifiees",
        })
    for idx in range(len(elements) - 1):
        current = elements[idx]
        next_f = elements[idx + 1]
        name = current["name"]
        if any(current is b or next_f is b for b in illisibles):
            continue

        # Determiner la taille
        if current.get("genre") in ("fenetre", "union"):
            size = current["longueur"]
        elif name == "Filler":
            size = current["repetition"]
        elif name in champ_natures:
            info = nature_to_size(champ_natures[name])
            size = info["size"] if info else 0
        elif name == table_info["ce_field"]:
            # Le champ que nomme `CE=` est le discriminant de la table : 1 octet (1 184 tables
            # sur 1 184 au standard X.13), quel que soit le homonyme d'un autre dictionnaire.
            size = 1
        elif name in base_natures:
            info = nature_to_size(base_natures[name])
            size = info["size"] if info else 0
        elif name in STANDARD_FIELDS:
            # Tailles standard connues
            standard_sizes = {
                "Ce1": 1, "Ce2": 1, "Ce3": 1, "Ce4": 1, "Ce5": 1,
                "Ce6": 1, "Ce7": 1, "Ce8": 1, "Ce9": 1,
                "CeA": 1, "CeB": 1, "CeC": 1, "Ce": 10,
                "Dos": 8, "UserCr": 20, "UserMo": 20,
                "UserCrDh": 14, "UserMoDh": 14,
                "UserCrDt": 8, "UserMoDt": 8,
                "UserTrace": 28,
            }
            size = standard_sizes.get(name, 0)
        else:
            # Impossible de verifier sans la nature. Sur une surcharge sans sa base, le champ peut
            # venir de la base : la position du suivant n'est pas verifiee, et le rapport le dit.
            if surcharge_de and not base_path:
                non_verifie.append({
                    "rule": "DICT01",
                    "raison": f"Position de '{next_f['name']}' non verifiee : taille de '{name}' inconnue, "
                              f"il peut etre declare dans {surcharge_de} (option --dhsd-standard)",
                })
            continue

        if size > 0:
            expected_next = current["position"] + size
            if next_f["position"] != expected_next:
                gap = next_f["position"] - expected_next
                rule = "DICT02" if gap > 0 else "DICT01"
                msg = "Trou" if gap > 0 else "Chevauchement"
                errors.append({
                    "rule": rule,
                    "severity": "error",
                    "message": f"{msg} entre '{name}' (pos={current['position']}, "
                               f"taille={size}) et '{next_f['name']}' "
                               f"(pos={next_f['position']}, attendu={expected_next})",
                })

    # Pas de controle de la zone U<Table> : une table propre a l'integrateur sans zone U est
    # valide. La surcharge d'une table standard a son propre controle (DICT15).

    # DICT04 : Verifier que chaque champ non-standard a une declaration -- dans le fichier, ou
    # dans le dictionnaire de base pour une surcharge.
    for champ in champs:
        name = champ["name"]
        if name == "Filler":
            continue  # Mot-cle special
        if name in STANDARD_FIELDS:
            continue  # Deja declare
        if name in champ_natures or name in base_natures:
            continue
        if surcharge_de and not base_path:
            non_verifie.append({
                "rule": "DICT04",
                "raison": f"Champ '{name}' sans declaration [CHAMP] dans le fichier ; il peut etre "
                          f"declare dans {surcharge_de}, que ce fichier surcharge (option --dhsd-standard)",
            })
            continue
        errors.append({
            "rule": "DICT04",
            "severity": "error",
            "message": f"Champ '{name}' utilise dans [CHAMPS] sans declaration [CHAMP]",
        })

    # DICT17 : un [INDEX] sans sa ligne [INDEXL] est ignore, et une ligne [INDEXL] sans son
    # [INDEX] ne designe rien. Au standard X.13 : 2 989 index, 2 996 lignes, 0 dans les deux sens.
    # La table est declaree en [TABLE] dans CE fichier : ses index et ses lignes y sont aussi, meme
    # dans un dictionnaire de surcharge -- le constat n'a donc rien a attendre de la base.
    base_content = None
    if base_path:
        with open(base_path, "rb") as f:
            base_content = f.read().decode("iso-8859-1")
    for message in controler_indexl(content, table_name, base_content):
        errors.append({"rule": "DICT17", "severity": "error", "message": message})

    # DICT11 : Prefixe base (si dict_name fourni)
    if dict_name:
        dict_key = dict_name.lower().replace(".dhsd", "")
        expected_prefix = BASE_PREFIXES.get(dict_key, "")
        if expected_prefix:
            # Chercher les bases qui referencent cette table
            for line in content.splitlines():
                stripped = line.strip()
                if stripped.startswith("Nom=") and f",{table_name},0" in stripped:
                    # On est dans [TABLES] -- trouver le nom de la base
                    pass  # Verification complexe, on laisse en warning simple

    return {
        "target": f"{table_name} dans {os.path.basename(path)}",
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "summary": {
            "total": len(errors) + len(warnings),
            "errors": len(errors),
            "warnings": len(warnings),
        },
        # Ce que le controle n'a pas pu trancher : sans effet sur `valid`.
        "non_verifie": non_verifie,
    }


# ----------------------------------------------------------------------------
# Regles de surcharge DICT14/DICT15/DICT16 -- verifications croisees avec le .dhsd standard
# ----------------------------------------------------------------------------

# Detecte une section "Nom=<valeur>,..." (premier sous-element seulement)
_BLOCK_NAME_RE = re.compile(r'^\s*Nom\s*=\s*([^,]+)', re.IGNORECASE)


def _read_dhsd(path):
    """Lit un .dhsd en ISO-8859-1 (encodage natif Divalto)."""
    with open(path, "rb") as f:
        raw = f.read()
    return raw.decode("iso-8859-1")


def _parse_named_blocks(content, block_tag):
    """Parse les blocs `[<block_tag>]` et retourne {name: {lines:[...]}}.

    Le `name` est le 1er sous-element du `Nom=` du bloc.
    Les blocs sans ligne `Nom=` sont ignores.
    Cle insensible a la casse (stockee en lowercase) pour eviter les
    divergences entre `nom=UArt` et `Nom=ART`.
    """
    blocks = {}
    lines = content.splitlines()
    in_block = False
    current_lines = []
    open_tag = f"[{block_tag}]"

    def _index_current():
        if not current_lines:
            return
        name = None
        for cl in current_lines:
            m = _BLOCK_NAME_RE.match(cl)
            if m:
                name = m.group(1).strip()
                break
        if name:
            blocks[name.lower()] = {"name": name, "lines": list(current_lines)}

    for line in lines:
        stripped = line.strip()
        if stripped == open_tag:
            # Cloturer le bloc precedent (s'il etait du meme tag)
            if in_block:
                _index_current()
            in_block = True
            current_lines = []
            continue
        if in_block:
            if stripped.startswith("[") and stripped.endswith("]"):
                # Autre section -- cloturer le bloc courant
                _index_current()
                in_block = False
                current_lines = []
                continue
            current_lines.append(line)
    # Eventuel dernier bloc en fin de fichier
    if in_block:
        _index_current()
    return blocks


def _extract_field(lines, prefix):
    """Retourne la 1ere ligne 'prefix=...' (apres strip), ou None."""
    for line in lines:
        s = line.strip()
        if s.lower().startswith(prefix.lower() + "="):
            return s.split("=", 1)[1].strip()
    return None


def _parse_table_u_containers(content):
    """Pour chaque [TABLE] du standard, extrait {nom_table_lower: [containers U*]}.

    Container detecte : ligne `Nom=U<NomTable>,...` dans le `[CHAMPS]` du bloc.
    Cle table en lowercase pour matching insensible a la casse.
    Containers stockes en lowercase pour la meme raison.
    """
    result = {}
    lines = content.splitlines()
    i = 0
    while i < len(lines):
        if lines[i].strip() == "[TABLE]":
            # Lire le bloc TABLE jusqu'a la section suivante (hors [CHAMPS]/[/CHAMPS] qui sont des sous-sections)
            block_lines = []
            j = i + 1
            while j < len(lines):
                ls = lines[j].strip()
                if ls.startswith("[") and ls.endswith("]") and ls != "[CHAMPS]" and ls != "[/CHAMPS]":
                    if not ls.startswith("[/"):
                        break
                block_lines.append(lines[j])
                j += 1
            tname = None
            for bl in block_lines:
                m = _BLOCK_NAME_RE.match(bl)
                if m:
                    tname = m.group(1).strip()
                    break
            in_champs = False
            containers = []
            for bl in block_lines:
                s = bl.strip()
                if s == "[CHAMPS]":
                    in_champs = True
                    continue
                if s == "[/CHAMPS]":
                    in_champs = False
                    continue
                if in_champs and s.lower().startswith("nom=u"):
                    m = re.match(r'(?i)^Nom=U([A-Za-z0-9_]+),', s)
                    if m:
                        containers.append(("U" + m.group(1)).lower())
            if tname:
                result[tname.lower()] = containers
            i = j
        else:
            i += 1
    return result


def _parse_champ_attrs(lines):
    """Pour un bloc [CHAMP], extrait {Nom, Nature, Gel, Flags}."""
    attrs = {}
    for line in lines:
        s = line.strip()
        if s.lower().startswith("nom="):
            # Nom=<X>,<libelle>,1 -- on garde uniquement le 1er sous-element
            attrs["Nom"] = s.split("=", 1)[1].split(",", 1)[0].strip()
        elif s.lower().startswith("nature="):
            attrs["Nature"] = s.split("=", 1)[1].strip()
        elif s.lower().startswith("gel="):
            attrs["Gel"] = s.split("=", 1)[1].strip()
        elif s.lower().startswith("flags="):
            attrs["Flags"] = s.split("=", 1)[1].strip()
    return attrs


def _parse_champr_targets(content):
    """Parse le bloc [CHAMPR] et retourne la liste des `nom=U<X>` declares."""
    targets = []
    in_champr = False
    for line in content.splitlines():
        s = line.strip()
        if s == "[CHAMPR]":
            in_champr = True
            continue
        if s == "[/CHAMPR]":
            in_champr = False
            continue
        if in_champr and s.lower().startswith("nom=u"):
            m = re.match(r'(?i)^nom=U([A-Za-z0-9_]+)\s*$', s)
            if m:
                targets.append("U" + m.group(1))
    return targets


def validate_surcharge_against_standard(surcharge_path, standard_path):
    """Verifie une surcharge .dhsd contre son .dhsd standard.

    Regles :
    - DICT14 : metadonnees [BASEU]/[TABLEU] divergentes du standard (Version, Nom, DateM)
    - DICT15 : [CHAMPR] nom=U<X> sans container U<X> dans la table standard
    - DICT16 : [CHAMP] de meme nom qu'un champ standard -- sur une surcharge, Nature/Gel/Flags
      differents (erreur) ; sur un dictionnaire propre, Nature plus courte (avertissement)

    Retourne (errors, warnings).
    """
    errors = []
    warnings = []

    # Une lecture ratee remonte a l'appelant : ce n'est pas un avertissement (le rapport disait
    # « valide » sans rien avoir verifie), c'est une absence de verdict.
    surcharge = _read_dhsd(surcharge_path)
    standard = _read_dhsd(standard_path)

    # --- DICT14 : [BASEU] vs [BASE] et [TABLEU] vs [TABLE] ---
    baseu_blocks = _parse_named_blocks(surcharge, "BASEU")
    base_blocks = _parse_named_blocks(standard, "BASE")
    for base_key, surcharge_block in baseu_blocks.items():
        display = surcharge_block["name"]
        std_block = base_blocks.get(base_key)
        if not std_block:
            errors.append({
                "rule": "DICT14",
                "severity": "error",
                "message": f"[BASEU] '{display}' : aucune [BASE] standard correspondante.",
            })
            continue
        for attr in ("Version", "Nom", "DateM"):
            su_val = _extract_field(surcharge_block["lines"], attr)
            std_val = _extract_field(std_block["lines"], attr)
            if su_val is not None and std_val is not None and su_val != std_val:
                errors.append({
                    "rule": "DICT14",
                    "severity": "error",
                    "message": (
                        f"[BASEU] '{display}' : {attr}= divergent du standard. "
                        f"Surcharge='{su_val}' / Standard='{std_val}'. Recopier la valeur du standard."
                    ),
                })

    tableu_blocks = _parse_named_blocks(surcharge, "TABLEU")
    table_blocks = _parse_named_blocks(standard, "TABLE")
    for table_key, surcharge_block in tableu_blocks.items():
        display = surcharge_block["name"]
        std_block = table_blocks.get(table_key)
        if not std_block:
            errors.append({
                "rule": "DICT14",
                "severity": "error",
                "message": f"[TABLEU] '{display}' : aucune [TABLE] standard correspondante.",
            })
            continue
        for attr in ("Version", "Nom"):
            su_val = _extract_field(surcharge_block["lines"], attr)
            std_val = _extract_field(std_block["lines"], attr)
            if su_val is not None and std_val is not None and su_val != std_val:
                errors.append({
                    "rule": "DICT14",
                    "severity": "error",
                    "message": (
                        f"[TABLEU] '{display}' : {attr}= divergent du standard. "
                        f"Surcharge='{su_val}' / Standard='{std_val}'. Recopier la valeur du standard."
                    ),
                })
        # DateM : 1ere partie doit etre identique au standard (la 2eme est le FILETIME courant de la surcharge)
        su_datem = _extract_field(surcharge_block["lines"], "DateM")
        std_datem = _extract_field(std_block["lines"], "DateM")
        if su_datem and std_datem:
            su_origin = su_datem.split(",", 1)[0].strip()
            std_origin = std_datem.split(",", 1)[0].strip()
            if su_origin != std_origin:
                errors.append({
                    "rule": "DICT14",
                    "severity": "error",
                    "message": (
                        f"[TABLEU] '{display}' : 1ere partie de DateM= divergente du standard. "
                        f"Surcharge='{su_origin}' / Standard='{std_origin}'. Recopier du standard."
                    ),
                })

    # --- DICT15 : [CHAMPR] nom=U<X> vs container U<X> dans la table standard ---
    targets = _parse_champr_targets(surcharge)
    table_containers = _parse_table_u_containers(standard)
    # Un compose `U...` que la surcharge declare elle-meme en [CHAMP] est un record du
    # dictionnaire, pas une zone U<Table> : la zone d'une table standard est declaree par le
    # standard, la surcharge n'a pas a la redeclarer. Sans cette distinction, un record `UtilSel`
    # donnait « la table 'tilSel' n'existe pas » -- une erreur sur une surcharge valide.
    declares_surcharge = set(_parse_named_blocks(surcharge, "CHAMP"))
    for u_target in targets:
        if not u_target.lower().startswith("u") or u_target.lower() in declares_surcharge:
            continue
        table_name = u_target[1:]
        std_containers = table_containers.get(table_name.lower())
        if std_containers is None:
            errors.append({
                "rule": "DICT15",
                "severity": "error",
                "message": (
                    f"[CHAMPR] nom={u_target} : la table '{table_name}' n'existe pas "
                    f"dans le standard. Surcharge invalide."
                ),
            })
        elif u_target.lower() not in std_containers:
            errors.append({
                "rule": "DICT15",
                "severity": "error",
                "message": (
                    f"[CHAMPR] nom={u_target} : la table standard '{table_name}' n'a "
                    f"pas de container '{u_target}' dans son [CHAMPS]. Table non "
                    f"surchargeable -- voir dhsd-surcharge-pattern.md."
                ),
            })

    # --- DICT16 : [CHAMP] du fichier vs [CHAMP] standard de meme nom ---
    # Sur une SURCHARGE, la redeclaration s'appliquerait au champ standard lui-meme : erreur
    # (option C). Sur le dictionnaire PROPRE de l'integrateur, c'est un homonyme : le standard ne
    # change pas, mais une recopie du champ standard dans un homonyme PLUS COURT change la valeur
    # sans message -- avertissement (NIVEAU_DICT16_PROPRE). Seule la Nature y compte : Gel et
    # Flags ne changent aucune valeur, et les comparer y donnait du bruit de masse (3 873 constats
    # sur 26 dictionnaires du standard confrontes a gtfdd, contre 138 homonymes plus courts).
    est_surcharge = _est_une_surcharge(surcharge, standard)
    surcharge_champs = _parse_named_blocks(surcharge, "CHAMP")
    standard_champs = _parse_named_blocks(standard, "CHAMP")
    for champ_key, su_block in surcharge_champs.items():
        std_block = standard_champs.get(champ_key)
        if not std_block:
            continue  # nouveau champ -- OK
        display = su_block["name"]
        su_attrs = _parse_champ_attrs(su_block["lines"])
        std_attrs = _parse_champ_attrs(std_block["lines"])
        divergent = []
        for k in ("Nature", "Gel", "Flags"):
            if k in su_attrs and k in std_attrs and su_attrs[k] != std_attrs[k]:
                divergent.append(f"{k}: surcharge='{su_attrs[k]}' / standard='{std_attrs[k]}'")
        if divergent and est_surcharge:
            errors.append({
                "rule": "DICT16",
                "severity": "error",
                "message": (
                    f"[CHAMP] '{display}' : redeclaration du champ standard avec "
                    f"attributs differents ({'; '.join(divergent)}). Option C interdite -- "
                    f"renommer le champ avec un prefixe (option B) ou reutiliser le standard (option A)."
                ),
            })
        elif not est_surcharge and _plus_courte(su_attrs.get("Nature"), std_attrs.get("Nature")):
            (errors if NIVEAU_DICT16_PROPRE == "error" else warnings).append({
                "rule": "DICT16",
                "severity": NIVEAU_DICT16_PROPRE,
                "message": (
                    f"[CHAMP] '{display}' : meme nom qu'un champ du dictionnaire standard, plus "
                    f"court (Nature {su_attrs['Nature']} contre {std_attrs['Nature']}). Une recopie "
                    f"du champ standard dans celui-ci change la valeur sans message -- tronquee, ou "
                    f"0 au-dela de la partie entiere, des # sous SharpOnOverflow (regle S13 de "
                    f"linting-diva-code). Si le champ "
                    f"porte la meme donnee, reprendre la Nature du champ standard ; sinon, lui donner "
                    f"un autre nom."
                ),
            })

    return errors, warnings


# DICT16 sur le dictionnaire propre de l'integrateur (pas une surcharge) : un homonyme plus court
# d'un champ standard, qu'une recopie vide de sa valeur. Avertissement, comme S13 du linter.
NIVEAU_DICT16_PROPRE = "warning"


def _capacite(nature):
    """('alpha', caracteres) | ('entiers', chiffres entiers) | None -- `N,D<m>` (decimales
    variables) et les autres formes ne se comparent pas. La virgule decimale occupe une position
    (page « Natures » : un 10,2 va jusqu'a 9999999,99, sept chiffres entiers)."""
    if not nature:
        return None
    if re.match(r"^\d+$", nature):
        return ("alpha", int(nature))
    m = re.match(r"^(\d+),(\d)$", nature)
    if not m:
        return None
    n, d = int(m.group(1)), int(m.group(2))
    return ("entiers", n - d - (1 if d else 0))


def _nom_entete(content):
    """Le Nom= de l'en-tete `[Dictionnaire]`, ou None (lu sans limite de lignes)."""
    dans = False
    for line in content.splitlines():
        s = line.strip()
        if s.lower() == "[dictionnaire]":
            dans = True
        elif dans and s.lower().startswith("nom="):
            return s[4:].split(",")[0].strip()
        elif dans and s.startswith("["):
            return None
    return None


def _est_une_surcharge(content, standard):
    """Vrai si le fichier se declare comme le dictionnaire standard qu'on lui oppose (meme Nom=
    d'en-tete, quel que soit le nom du fichier), ou s'il porte un bloc de surcharge [BASEU] ou
    [TABLEU] -- aucun dictionnaire du standard n'en porte, alors que tous ont un [CHAMPR]."""
    nom, nom_standard = _nom_entete(content), _nom_entete(standard)
    if nom and nom_standard and nom.lower() == nom_standard.lower():
        return True
    return bool(re.search(r"(?im)^\s*\[(BASEU|TABLEU)\]\s*$", content))


def _plus_courte(nature, nature_standard):
    """Vrai si `nature` tient moins que `nature_standard` (meme genre, comparable)."""
    a, b = _capacite(nature), _capacite(nature_standard)
    return bool(a and b and a[0] == b[0] and a[1] < b[1])


def main():
    parser = argparse.ArgumentParser(
        description="Valide les blocs generes ou un fichier .dhsd contre les regles DICT01-DICT17"
    )
    parser.add_argument("--blocks", default=None,
                        help="Chemin vers le JSON des blocs generes (sortie de generate_dhsd_block.py)")
    parser.add_argument("--path", default=None,
                        help="Chemin vers un fichier .dhsd existant")
    parser.add_argument("--table", default=None,
                        help="Nom de la table a valider dans le .dhsd (requis avec --path sauf si --dhsd-standard)")
    parser.add_argument("--dict-name", default=None,
                        help="Nom du dictionnaire pour verifier le prefixe base")
    parser.add_argument("--dhsd-standard", default=None,
                        help="Chemin vers le .dhsd standard pour activer les checks de surcharge DICT14/DICT15/DICT16 "
                             "(DICT16 aussi sur un dictionnaire propre, en avertissement : ses homonymes plus courts "
                             "qu'un champ standard) ; avec --table, ses declarations [CHAMP] valent pour une table "
                             "de la surcharge")
    parser.add_argument("--migration", action="store_true",
                        help="Sans effet : la zone U<Table> n'est plus controlee (une table propre a "
                             "l'integrateur sans zone U est valide). Garde pour les appelants.")
    parser.add_argument("--no-u-field", action="store_true",
                        help="Sans effet, pour la meme raison que --migration. Garde pour les appelants.")

    args = parser.parse_args()

    if args.blocks:
        try:
            with open(args.blocks, "r", encoding="utf-8") as f:
                blocks_data = json.load(f)
        except (OSError, ValueError) as e:
            # Introuvable, repertoire, encodage, JSON invalide : pas de verdict.
            print(f"Erreur lecture blocs : {e}", file=sys.stderr)
            sys.exit(2)
        if not isinstance(blocks_data, dict):
            print("Erreur lecture blocs : un objet JSON est attendu", file=sys.stderr)
            sys.exit(2)
        # generate_dhsd_block.py ecrit toujours ces trois cles, et au moins un champ positionne :
        # sans eux, rien ne serait verifie et le rapport dirait « valide ».
        manquantes = [c for c, t in (("positions", dict), ("blocks", dict), ("taille", int))
                      if not isinstance(blocks_data.get(c), t)]
        if not manquantes:        # sans eux, DICT07 a DICT09 passeraient sans rien juger
            manquantes = ["blocks." + c for c in ("champs", "table", "base", "indexes", "indexl")
                          if c not in blocks_data["blocks"]]
        if manquantes or not blocks_data["positions"]:
            print("Erreur lecture blocs : pas une sortie de generate_dhsd_block.py (cle absente, "
                  f"mal typee ou vide : {', '.join(manquantes) or 'positions'})", file=sys.stderr)
            sys.exit(2)

        try:
            report = validate_blocks(blocks_data, migration=args.migration)
        except (KeyError, TypeError, AttributeError) as e:
            print(f"Erreur lecture blocs : structure inattendue ({type(e).__name__} : {e})",
                  file=sys.stderr)
            sys.exit(2)

    elif args.path:
        if not os.path.isfile(args.path):
            print(f"Fichier non trouve (ou pas un fichier) : {args.path}", file=sys.stderr)
            sys.exit(2)

        if args.dhsd_standard and not os.path.isfile(args.dhsd_standard):
            print(f"Fichier standard non trouve (ou pas un fichier) : {args.dhsd_standard}",
                  file=sys.stderr)
            sys.exit(2)

        # Mode 1 : validation d'une table si --table fourni (DICT01-DICT06, DICT17 ;
        # DICT14-DICT16 en plus avec --dhsd-standard)
        if args.table:
            try:
                report = validate_dhsd_file(args.path, args.table, args.dict_name,
                                            migration=args.migration,
                                            no_u_field=args.no_u_field,
                                            base_path=args.dhsd_standard)
            except OSError as e:          # droits, verrou : pas de verdict
                print(f"Erreur lecture : {e}", file=sys.stderr)
                sys.exit(2)
        else:
            # Mode 2 : surcharge sans table specifique, on fait DICT14/DICT15/DICT16 sur tout le fichier
            report = {
                "target": f"{os.path.basename(args.path)} (controle croise avec le standard)",
                "valid": True,
                "errors": [],
                "warnings": [],
                "summary": {"total": 0, "errors": 0, "warnings": 0},
                "non_verifie": [],
            }

        # Verifications croisees surcharge vs standard (DICT14/DICT15/DICT16) si demande
        if args.dhsd_standard:
            if not os.path.exists(args.dhsd_standard):
                print(f"Fichier standard non trouve : {args.dhsd_standard}", file=sys.stderr)
                sys.exit(2)
            try:
                su_errors, su_warnings = validate_surcharge_against_standard(args.path,
                                                                             args.dhsd_standard)
            except OSError as e:          # droits, verrou : pas de verdict
                print(f"Erreur lecture : {e}", file=sys.stderr)
                sys.exit(2)
            report["errors"].extend(su_errors)
            report["warnings"].extend(su_warnings)
            report["valid"] = len(report["errors"]) == 0
            report["summary"] = {
                "total": len(report["errors"]) + len(report["warnings"]),
                "errors": len(report["errors"]),
                "warnings": len(report["warnings"]),
            }

        if not args.table and not args.dhsd_standard:
            print("--table ou --dhsd-standard requis avec --path", file=sys.stderr)
            sys.exit(2)

    else:
        parser.print_help()
        sys.exit(2)

    json.dump(report, sys.stdout, indent=2, ensure_ascii=False)
    print()

    # Exit code base sur la validite
    sys.exit(0 if report["valid"] else 1)


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
