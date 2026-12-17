#!/usr/bin/env python3
"""Verifie qu'un nom de fichier respecte la convention masque Divalto.

Regle universelle observee dans le standard : un masque `.dhsf` a
**toujours `e` en position 3**.

Decomposition du nom :
- pos 1-2 = code domaine (gt, cc, a5, gg, co, rt, wm, pp, cv, ga, gr, ...)
- pos 3 = 'e' (invariant) -- "ecran"
- pos 4+ = type + identifiant (z<num>, m<X>, q<num>, e<X>, ...)

Usage :
    py is_dhsf_filename.py --filename gtez000_sql.dhsf
    py is_dhsf_filename.py --filename cceq701.dhsf

Sortie JSON :
    {
        "filename": "gtez000_sql.dhsf",
        "is_mask": true,
        "domain": "gt",
        "type": "z",
        "id": "000_sql",
        "is_surcharge": false
    }

Si le suffixe `u` est present avant `.dhsf` (ex: `gtez000_sqlu.dhsf`),
`is_surcharge` est `true`.

Exit codes :
    0 = nom valide
    1 = nom invalide (mais pas une erreur d'usage)
    2 = erreur d'usage
"""

from __future__ import annotations

import argparse
import json
import os
import sys


def parse_mask_filename(filename: str) -> dict:
    """Decompose un nom de fichier masque selon la convention DIVA.

    Retourne un dict :
    - is_mask : True si pos 3 = 'e' et extension .dhsf
    - domain : code domaine (pos 1-2)
    - type : 1er caractere apres 'e' (z, m, q, e, ...)
    - id : reste du nom apres le type
    - is_surcharge : True si le stem se termine par 'u' (avant .dhsf)
    """
    base = os.path.basename(filename)
    stem, ext = os.path.splitext(base)

    result = {
        "filename": base,
        "is_mask": False,
        "domain": None,
        "type": None,
        "id": None,
        "is_surcharge": False,
        "reason": None,
    }

    if ext.lower() != ".dhsf":
        result["reason"] = f"extension '{ext}' attendue '.dhsf'"
        if ext.lower() == ".dhsi":
            result["reason"] += " -- masque d'impression : skill manipulating-dhsi-screens"
        return result

    if len(stem) < 4:
        result["reason"] = f"nom trop court (< 4 chars hors extension) : '{stem}'"
        return result

    if stem[2].lower() != "e":
        result["reason"] = (
            f"position 3 = '{stem[2]}' (attendu 'e' invariant -- regle universelle masque)"
        )
        return result

    result["is_mask"] = True
    result["domain"] = stem[:2].lower()
    result["type"] = stem[3].lower()
    result["id"] = stem[4:]
    # PRESOMPTION, pas un fait. Ce script ne voit qu'un nom (il n'ouvre aucun
    # fichier) : le suffixe est le seul signal dont il dispose. Le signe d'une
    # surcharge est dans le fichier -- `surcharge=oui` dans `[masque]`, qu'ecrit
    # surcharge_mask.py et qu'aucun des 2438 masques du standard X.13 ne porte -- ou
    # dans le compagnon `<nom>_base.dhsf` a cote. Consequence ici : tout nom finissant
    # par la lettre `u` est flague, y compris pour des raisons purement lexicales.
    result["is_surcharge"] = stem.endswith("u")
    result["is_surcharge_base"] = "suffixe du nom de fichier -- PRESOMPTION"
    if result["is_surcharge"]:
        result["is_surcharge_avertissement"] = (
            "Deduit du SEUL suffixe 'u' : ce script ne lit que le nom, pas le "
            "fichier. Tout nom finissant par la lettre u est donc flague, a tort "
            "parfois -- les 5 masques du standard X.13 dans ce cas sont "
            "a5eepersmenu, rceebordereau, rcembordereau, rceztreressimu, "
            "speewebscru, et AUCUN n'est une surcharge. Confirmer dans le fichier : "
            "surcharge=oui dans [masque] (aucun des 2438 masques du standard X.13 "
            "ne porte cette cle), ou compagnon <nom>_base.dhsf a cote ; a defaut, "
            "emplacement du fichier (zone specifique) ou en-tete du .dhps qui le "
            "reference."
        )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Verifie qu'un nom de fichier est un masque Divalto valide (regle: pos 3 = 'e' invariant)"
    )
    parser.add_argument("--filename", required=True, help="Nom de fichier a verifier (ex: gtez000_sql.dhsf)")
    args = parser.parse_args()

    result = parse_mask_filename(args.filename)
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    sys.exit(0 if result["is_mask"] else 1)


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
