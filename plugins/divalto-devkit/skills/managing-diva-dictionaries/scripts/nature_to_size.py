#!/usr/bin/env python3
"""Convertit un code Nature DIVA en taille en octets.

Usage:
    py managing-diva-dictionaries/scripts/nature_to_size.py --nature "20"
    py managing-diva-dictionaries/scripts/nature_to_size.py --nature "D8"
    py managing-diva-dictionaries/scripts/nature_to_size.py --nature "6,2"
    py managing-diva-dictionaries/scripts/nature_to_size.py --nature "13,D0"

    Batch (JSON sur stdin) :
    echo '["20","D8","6,2","13,D0"]' | py .../nature_to_size.py --stdin

Sortie JSON: {nature, size, type, description} ou [{nature, size, type, description}, ...]
Exit codes: 0 = succes, 1 = erreur utilisateur
"""

import argparse
import json
import re
import sys


# Natures speciales avec taille fixe
SPECIAL_NATURES = {
    "D8": {"size": 8, "type": "date", "description": "Date (AAAAMMJJ)"},
    "H6": {"size": 6, "type": "heure", "description": "Heure (HHMMSS)"},
    "DH": {"size": 14, "type": "dateheure", "description": "Date+Heure"},
}

# Nature numerique : `N,M` ou `N,D<m>`. N est la taille en octets (> 0), M un nombre de
# decimales, m UN chiffre de 0 a 9. Chiffres ASCII seulement : `int()` accepte aussi des
# chiffres Unicode, et `isdigit()` le `²` que `int()` refuse ensuite. Une forme mal ecrite
# ne doit jamais produire une taille nulle ou negative : elle ferait chevaucher les
# positions de la table en aval, sans qu'aucune erreur ne le dise.
#
# AUCUN espace INTERNE n'est tolere (`12 , D2`), et aucun signe : ces formes etaient
# acceptees puis ECRITES telles quelles dans le dictionnaire (`Nature=12 , D2`), ou aucune
# n'existe -- mesure sur les 27 dictionnaires du standard X.13 : 0 Nature portant un espace,
# un `+`, un `_` ou un chiffre non ASCII. Les espaces AUTOUR de la Nature entiere restent
# retires (`nature_str.strip()` ci-dessous) : ils viennent de la ligne de commande.
_NUMERIQUE = re.compile(r"([0-9]+),(?:[Dd]([0-9])|([0-9]+))")
# Forme simple : un entier positif, en chiffres ASCII. `int()` acceptait `٢٠` (chiffres
# arabes), `１２` (pleine chasse), `1_2` (separateur de milliers Python) et `+20` -- toutes
# ecrites ensuite dans le fichier, et les non-ASCII y etaient impossibles a encoder.
_SIMPLE = re.compile(r"[0-9]+")


def nature_to_size(nature_str):
    """Convertit un code Nature en taille en octets.

    Args:
        nature_str: Code Nature (ex: "20", "D8", "6,2", "13,D0")

    Returns:
        dict: {nature, size, type, description} ou None si invalide
    """
    nature_str = nature_str.strip()

    # Natures speciales
    upper = nature_str.upper()
    if upper in SPECIAL_NATURES:
        info = SPECIAL_NATURES[upper]
        return {
            "nature": nature_str,
            "size": info["size"],
            "type": info["type"],
            "description": info["description"],
        }

    # Nature numerique : N,M ou N,D<m>
    if "," in nature_str:
        forme = _NUMERIQUE.fullmatch(nature_str)
        if forme is None:
            return None
        n = int(forme.group(1))
        if n <= 0:
            return None

        # `D<m>` pour tout m de 0 a 9, pas seulement D0 : la taille est `n`. Le `D` dit que les
        # decimales sont VARIABLES et le `m` en designe le type -- pas un nombre de decimales
        # (Manuel de reference, « DDInterface : Champs »). Mesure PAR POSITIONS sur les
        # dictionnaires du standard (ecart entre un champ et le suivant) : un champ `N,D<m>`
        # occupe N octets. Chiffres et limites de la mesure : managing-diva-dictionaries/reference/nature-types.md.
        if forme.group(2) is not None:
            d = int(forme.group(2))
            return {
                "nature": nature_str,
                "size": n,
                "type": "numerique_decimales_variables",
                "description": f"Numerique a decimales variables ({n} octets, type {d})",
            }
        m = int(forme.group(3))
        return {
            "nature": nature_str,
            "size": n,
            "type": "numerique",
            "description": f"Numerique ({n} octets, {m} decimales)",
        }

    # Nature simple : entier = taille
    if _SIMPLE.fullmatch(nature_str) is None:
        return None
    n = int(nature_str)
    if n <= 0:
        return None
    return {
        "nature": nature_str,
        "size": n,
        "type": "simple",
        "description": f"Alphanumerique ({n} octets)",
    }


def main():
    parser = argparse.ArgumentParser(
        description="Convertit un code Nature DIVA en taille en octets"
    )
    parser.add_argument("--nature", default=None,
                        help="Code Nature a convertir (ex: 20, D8, 6,2)")
    parser.add_argument("--stdin", action="store_true",
                        help="Lire une liste JSON de natures sur stdin")

    args = parser.parse_args()

    if args.stdin:
        try:
            natures = json.load(sys.stdin)
        except json.JSONDecodeError as e:
            print(f"Erreur JSON stdin : {e}", file=sys.stderr)
            sys.exit(1)

        results = []
        for nat in natures:
            info = nature_to_size(str(nat))
            if info is None:
                print(f"Nature invalide : '{nat}'", file=sys.stderr)
                sys.exit(1)
            results.append(info)

        json.dump(results, sys.stdout, indent=2, ensure_ascii=False)
        print()

    elif args.nature:
        info = nature_to_size(args.nature)
        if info is None:
            print(f"Nature invalide : '{args.nature}'", file=sys.stderr)
            sys.exit(1)
        json.dump(info, sys.stdout, indent=2, ensure_ascii=False)
        print()

    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
