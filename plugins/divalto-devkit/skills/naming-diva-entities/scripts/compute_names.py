#!/usr/bin/env python3
"""Calcule l'ensemble complet des tokens de nommage pour une entite DIVA.

Usage:
    py naming-diva-entities/scripts/compute_names.py \
        --domaine DAV --entite Livre --nomrecordsql LivreRS \
        --champ-cle CodeLivre --description "Livre"

Parametres:
    --entite    : nom de l'entite = nom de la table dictionnaire = nom de la table SQL
    --nomrecordsql : nom du RecordSQL (ex: LivreRS, Article, RtlFamRglt)

Sortie JSON: les tokens de nommage ; les formules qui les derivent sont dans
reference/naming-formulas.md (la sortie contient quelques cles de plus)
Exit codes: 0 = succes, 1 = erreur utilisateur, 2 = erreur interne
"""

import argparse
import json
import sys

from _naming import compute_names


def main():
    parser = argparse.ArgumentParser(
        description="Calcule les tokens de nommage pour une entite DIVA"
    )
    parser.add_argument("--domaine", required=True,
                        help="Nom du domaine (ex: DAV, Retail, Production)")
    parser.add_argument("--entite", required=True,
                        help="Nom de l'entite/table dictionnaire/table SQL en PascalCase (ex: Livre, FamRglt)")
    parser.add_argument("--nomrecordsql", required=True,
                        help="Nom du RecordSQL (ex: LivreRS, Article, RtlFamRglt)")
    parser.add_argument("--champ-cle", required=True,
                        help="Champ cle primaire (ex: CodeLivre, RgltFam)")
    parser.add_argument("--description", required=True,
                        help="Description metier (ex: Livre, Famille de reglement)")
    parser.add_argument("--no-libelle", action="store_true",
                        help="La table n'a pas de champ Libelle")
    parser.add_argument("--champ-libelle", default="Libelle",
                        help="Nom du champ libelle (defaut: Libelle ; "
                             "utiliser Lib si Nature=40)")

    args = parser.parse_args()

    tokens, error = compute_names(
        domaine=args.domaine,
        entite=args.entite,
        table_sql=args.entite,
        champ_cle=args.champ_cle,
        description=args.description,
        nom_vue_override=args.nomrecordsql,
        has_libelle=not args.no_libelle,
        champ_libelle=args.champ_libelle,
    )

    if error:
        print(error, file=sys.stderr)
        sys.exit(1)

    json.dump(tokens, sys.stdout, indent=2, ensure_ascii=False)
    print()  # newline finale


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
