#!/usr/bin/env python3
"""Convertit un code Nature DIVA en taille/type, et propose une valeur SQL par defaut.

VENDORE depuis le skill `managing-diva-dictionaries` (fonction nature_to_size),
etendu avec `default_value_for_nature` pour les corrections d'INSERT.

Usage:
    py nature_to_size.py --nature "20"
    py nature_to_size.py --nature "13,D0"
    py nature_to_size.py --nature "50" --default     # valeur SQL par defaut

    echo '["20","D8","6,2","13,D0"]' | py nature_to_size.py --stdin

Sortie JSON: {nature, size, type, description, default, default_confident}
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


def split_occurrences(nature_str):
    """Separe une Nature 'base*K' en (base, K occurrences). K=1 si pas de '*'.

    Un champ tableau DIVA (ex `1,0*4`) est synchronise en K colonnes SQL.
    """
    nature_str = nature_str.strip()
    if "*" in nature_str:
        base, _, occ = nature_str.rpartition("*")
        try:
            k = int(occ)
        except ValueError:
            return nature_str, 1
        if k >= 1:
            return base.strip(), k
    return nature_str, 1


def nature_to_size(nature_str):
    """Convertit un code Nature en {nature, size, type, description, occurrences}.

    Gere les champs tableau `base*K` : type/taille renvoyes = ceux d'UNE
    occurrence (base), et `occurrences`=K. En SQL, un tel champ devient K
    colonnes suffixees _0001.._000K (expansion faite par check_overloads).
    """
    raw = nature_str.strip()
    base, occ = split_occurrences(raw)
    info = _base_nature_to_size(base)
    if info is None:
        return None
    info["nature"] = raw
    info["occurrences"] = occ
    if occ > 1:
        info["description"] += f", tableau de {occ} occurrences"
    return info


def _base_nature_to_size(nature_str):
    """Convertit un code Nature simple (sans occurrences) en dict ou None."""
    nature_str = nature_str.strip()

    upper = nature_str.upper()
    if upper in SPECIAL_NATURES:
        info = SPECIAL_NATURES[upper]
        return {
            "nature": nature_str,
            "size": info["size"],
            "type": info["type"],
            "description": info["description"],
        }

    # Nature numerique : N,M ou N,D0
    if "," in nature_str:
        parts = nature_str.split(",", 1)
        try:
            n = int(parts[0])
        except ValueError:
            return None

        suffix = parts[1].strip()
        # `N,D0` ... `N,Dm` : numerique signe a m decimales (`12,D2` : 163 usages dans le standard)
        if re.fullmatch(r"D\d+", suffix.upper()):
            return {
                "nature": nature_str,
                "size": n,
                "type": "numerique_signe",
                "description": f"Numerique signe ({n} octets)",
            }
        else:
            try:
                m = int(suffix)
            except ValueError:
                return None
            return {
                "nature": nature_str,
                "size": n,
                "type": "numerique",
                "description": f"Numerique ({n} octets, {m} decimales)",
            }

    # Nature simple : entier = taille
    try:
        n = int(nature_str)
        if n <= 0:
            return None
        return {
            "nature": nature_str,
            "size": n,
            "type": "simple",
            "description": f"Alphanumerique ({n} octets)",
        }
    except ValueError:
        return None


# type Nature -> (valeur SQL par defaut, confiance)
#   '' pour les alphanumeriques, 0 pour les numeriques et dates/heures
#   stockees en numerique. Le type "dateheure" (DH) est incertain : selon la
#   colonne SQL reelle, ce peut etre un char(14) ('') ou un datetime (GETDATE()).
_DEFAULT_BY_TYPE = {
    "simple": ("''", True),
    "numerique": ("0", True),
    "numerique_signe": ("0", True),
    "date": ("0", True),
    "heure": ("0", True),
    "dateheure": ("''", False),
}


def default_value_for_nature(nature_str):
    """Propose une valeur SQL par defaut pour une colonne specifique NOT NULL.

    Returns:
        dict: {default, confident, type} ; default=None si Nature indecodable.
    """
    info = nature_to_size(nature_str) if nature_str else None
    if info is None:
        return {"default": None, "confident": False, "type": None, "occurrences": 1}
    default, confident = _DEFAULT_BY_TYPE.get(info["type"], (None, False))
    return {"default": default, "confident": confident, "type": info["type"],
            "occurrences": info.get("occurrences", 1)}


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="Convertit un code Nature DIVA en taille/type + defaut SQL"
    )
    parser.add_argument("--nature", default=None,
                        help="Code Nature a convertir (ex: 20, D8, 6,2)")
    parser.add_argument("--default", action="store_true",
                        help="Afficher aussi la valeur SQL par defaut")
    parser.add_argument("--stdin", action="store_true",
                        help="Lire une liste JSON de natures sur stdin")

    args = parser.parse_args()

    def enrich(info, nature):
        if args.default and info is not None:
            info = dict(info)
            info.update(default_value_for_nature(nature))
        return info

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
            results.append(enrich(info, str(nat)))

        json.dump(results, sys.stdout, indent=2, ensure_ascii=False)
        print()

    elif args.nature:
        info = nature_to_size(args.nature)
        if info is None:
            print(f"Nature invalide : '{args.nature}'", file=sys.stderr)
            sys.exit(1)
        json.dump(enrich(info, args.nature), sys.stdout, indent=2, ensure_ascii=False)
        print()

    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
