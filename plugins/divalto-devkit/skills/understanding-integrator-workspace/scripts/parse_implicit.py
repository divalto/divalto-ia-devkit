#!/usr/bin/env python3
"""
Parse un fichier implicite Divalto (R-2 + R-6 du skill understanding-integrator-workspace).

Lit un fichier implicite (typiquement `<DIVA_ROOT>/sys/<nom>.txt`), parse ligne par ligne
selon la grammaire R-6 (commentaires `;`, lignes vides, espaces strippes, casse
insensible), et produit en JSON la table des entrees typees.

Usage:
    py parse_implicit.py --path <chemin_du_fichier_implicite> --confirmed-by-user
    py parse_implicit.py --path <chemin> --encoding utf-8 --confirmed-by-user

Le flag `--confirmed-by-user` est OBLIGATOIRE : il materialise la confirmation
R-1/P-B (le collaborateur a explicitement valide le fichier implicite avant son
parsing). Sans le flag : warning sur stderr et exit code 3.

Types produits :
- "harmony_path"  : /<alias>/<segments...>
- "windows_path"  : <lettre>:\\<segments...>
- "sql_url"       : //<host>/<database>
- "network_path"  : //<serveur>/<a>/<b>... (chemin reseau Xlan, plusieurs segments)
- "comment"       : ligne commencant par ;
- "empty"         : ligne vide ou whitespace-only
- "variable"      : porte une variable `%NOM%` -- aucun mecanisme standard ne la remplace : un
                    implicite gabarit, pas un implicite utilisable (erreur)
- "unknown"       : ne matche aucun des patterns ci-dessus -> declenche un warning (P-A)

Exit codes :
    0 = succes, aucun "unknown" ni "variable"
    1 = au moins une ligne "unknown" (P-A : demander au collaborateur) ou "variable"
    2 = erreur (fichier introuvable, probleme d'encodage)
    3 = --confirmed-by-user absent (R-1/P-B viole)
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _resolver import BLANCS, VARIABLE_IMPLICITE  # noqa: E402


def _lignes(texte):
    """Lignes coupees sur LF (CRLF compris) seulement, comme l'outil de lecture et Grep les
    numerotent. str.splitlines() coupe aussi sur 0x85 -- une ellipse saisie sous Windows dans un
    commentaire --, 0x0B, 0x0C, 0x1C a 0x1E et un CR nu : la suite d'un commentaire passait pour
    du code, et les numeros de ligne qui suivent etaient decales (#746)."""
    lignes = texte.replace("\r\n", "\n").split("\n")
    if lignes and lignes[-1] == "":
        lignes.pop()
    return lignes


def parse_line(raw_line: str, line_num: int) -> dict:
    """Classifie une ligne du fichier implicite selon R-6."""
    # BLANCS (espace, tabulation) : strip() sans argument retirait aussi un 0x85 ou un 0xA0 final.
    stripped = raw_line.strip(BLANCS)

    # Ligne vide
    if not stripped:
        return {"line": line_num, "raw": raw_line.rstrip(BLANCS), "type": "empty"}

    # Commentaire
    if stripped.startswith(";"):
        return {"line": line_num, "raw": stripped, "type": "comment"}

    # Variable d'environnement : erreur, jamais resolue ni remplacee (une ligne `/%NOM%/...`
    # passait pour un chemin harmony d'alias `%NOM%`).
    variables = VARIABLE_IMPLICITE.findall(stripped)
    if variables:
        return {"line": line_num, "raw": stripped, "type": "variable", "variables": variables}

    # Chemin reseau Xlan : //serveur/a/b... (doc Harmony : un fichier sur le reseau commence par
    # "//" suivi du nom du serveur). Plusieurs segments apres le serveur : un dossier, pas une
    # base SQL -- lu comme `//host/db`, il donnait une base `a/b/...`. Meme regle que
    # `_resolver.est_chemin_reseau` (segments non vides, serveur compris) : un seul seuil.
    segments = [x for x in stripped[2:].rstrip("/").split("/") if x] if stripped.startswith("//") else []
    if len(segments) >= 3:
        return {
            "line": line_num,
            "raw": stripped,
            "type": "network_path",
            "host": segments[0],
            "path": "/".join(segments[1:]),
        }

    # URL SQL : //host/db (forme stricte, pas de port, pas de credentials)
    sql_match = re.match(r"^//([^/]+)/(.+?)/?$", stripped)
    if sql_match:
        return {
            "line": line_num,
            "raw": stripped,
            "type": "sql_url",
            "host": sql_match.group(1),
            "database": sql_match.group(2),
        }

    # Chemin Windows absolu : <lettre>:\segments (ou /segments)
    windows_match = re.match(r"^([A-Za-z]):[\\/](.*)$", stripped)
    if windows_match:
        return {
            "line": line_num,
            "raw": stripped,
            "type": "windows_path",
            "drive": windows_match.group(1).upper() + ":",
            "path": stripped,
        }

    # Chemin harmony : /<alias>/<segments>
    harmony_match = re.match(r"^/([^/]+)/?(.*)$", stripped)
    if harmony_match:
        alias = harmony_match.group(1)
        rest = harmony_match.group(2).rstrip("/")
        segments = rest.split("/") if rest else []
        return {
            "line": line_num,
            "raw": stripped,
            "type": "harmony_path",
            "alias": alias,
            "segments": segments,
        }

    # Aucun pattern reconnu -> P-A : demander au collaborateur
    return {"line": line_num, "raw": stripped, "type": "unknown"}


def main():
    parser = argparse.ArgumentParser(
        description="Parse un fichier implicite Divalto.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--path", required=True, help="Chemin du fichier implicite")
    parser.add_argument(
        "--encoding",
        default="iso-8859-1",
        help="Encodage du fichier (defaut: iso-8859-1 ; UTF-8 aussi rencontre). "
        "Fallback automatique sur UTF-8 si l'encodage specifie echoue.",
    )
    parser.add_argument(
        "--confirmed-by-user",
        action="store_true",
        help=(
            "OBLIGATOIRE : confirme que le collaborateur a explicitement valide le "
            "fichier implicite passe en --path. Sans ce flag, le script "
            "refuse de demarrer (exit 3)."
        ),
    )
    args = parser.parse_args()

    # Garde-fou R-1/P-B : refuser le parsing sans confirmation explicite du fichier implicite
    if not args.confirmed_by_user:
        print(
            f"WARNING: Selection du fichier implicite '{args.path}' non confirmee "
            f"par le collaborateur. Le skill understanding-integrator-workspace "
            f"exige que le fichier implicite soit confirme par le collaborateur avant "
            f"tout parsing. Relancer avec --confirmed-by-user apres validation explicite.",
            file=sys.stderr,
        )
        sys.exit(3)

    path = Path(args.path)
    if not path.is_file():
        print(f"ERROR: fichier introuvable : {path}", file=sys.stderr)
        sys.exit(2)

    # Lecture avec fallback d'encodage
    try:
        text = path.read_text(encoding=args.encoding)
    except UnicodeDecodeError:
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as e:
            print(
                f"ERROR: encodage non gere ({args.encoding} et utf-8 echouent) : {e}",
                file=sys.stderr,
            )
            sys.exit(2)

    # Split en lignes (preserve les fins de ligne strippees)
    raw_lines = _lignes(text)
    entries = [parse_line(line, i) for i, line in enumerate(raw_lines, start=1)]

    useful = [e for e in entries if e["type"] not in ("empty", "comment")]
    unknowns = [e for e in entries if e["type"] == "unknown"]
    a_variable = [e for e in entries if e["type"] == "variable"]

    output = {
        "implicit_file": str(path),
        "total_lines": len(entries),
        "useful_lines": len(useful),
        "entries": entries,
        "summary_by_type": {
            t: sum(1 for e in entries if e["type"] == t)
            for t in ("harmony_path", "windows_path", "sql_url", "network_path", "comment", "empty",
                      "variable", "unknown")
        },
    }

    if a_variable:
        output["erreur_variable"] = (
            f"{len(a_variable)} ligne(s) portent une variable %NOM% "
            f"({sorted({v for e in a_variable for v in e['variables']})}, lignes "
            f"{[e['line'] for e in a_variable]}) : aucun mecanisme standard ne remplace une "
            f"variable dans un implicite -- implicite gabarit, pas utilisable.")

    if unknowns:
        output["warning_pa"] = (
            f"{len(unknowns)} ligne(s) de type 'unknown' detectee(s) -- "
            f"P-A : demander au collaborateur ce que sont ces lignes "
            f"(types non reconnus). Lignes concernees : "
            f"{[u['line'] for u in unknowns]}"
        )

    json.dump(output, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")

    sys.exit(1 if unknowns or a_variable else 0)


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
