#!/usr/bin/env python3
"""Valide un fichier Zoom SQL (.dhsp) selon les regles ZSQL01-ZSQL11.

Usage:
    py generating-zoom-sql/scripts/validate_zoom.py --path fichier.dhsp
    py generating-zoom-sql/scripts/validate_zoom.py --path fichier.dhsp --tokens tokens.json

Sortie JSON: {valid, errors, warnings, surcharge, checks, non_verifie}
Exit codes: 0 = valide (avertissements possibles), 1 = invalide (au moins une erreur), 2 = pas de verdict (erreur d'utilisation, fichier introuvable ou illisible)
"""

import argparse
import json
import os
import re
import sys


def _lignes(texte):
    """Lignes coupees sur LF (CRLF compris) seulement, comme l'outil de lecture et Grep les
    numerotent. str.splitlines() coupe aussi sur 0x85 -- une ellipse saisie sous Windows dans un
    commentaire --, 0x0B, 0x0C, 0x1C a 0x1E et un CR nu : la suite d'un commentaire passait pour
    du code, et les numeros de ligne qui suivent etaient decales (#746)."""
    lignes = texte.replace("\r\n", "\n").split("\n")
    if lignes and lignes[-1] == "":
        lignes.pop()
    return lignes


def read_file_content(path):
    """Lit le fichier en ISO-8859-1."""
    if os.path.exists(path) and not os.path.isfile(path):   # NUL, un tube : lu vide, juge invalide
        print(f"Pas un fichier : {path}", file=sys.stderr)
        sys.exit(2)
    try:
        with open(path, 'rb') as f:
            raw = f.read()
        return raw, raw.decode('iso-8859-1')
    except FileNotFoundError:
        print(f"Fichier non trouve : {path}", file=sys.stderr)
        sys.exit(2)
    except Exception as e:
        print(f"Erreur lecture : {e}", file=sys.stderr)
        sys.exit(2)


# Documentation Divalto, page « Module Diva du Zoom » : « Les procedures suivantes sont
# obligatoires. Toutes les autres sont facultatives. ZoomDebut. ZoomApresCle. ZoomApresCleCreation
# (si la creation est autorisee). » Les 24 autres procedures que le gabarit ecrit sont facultatives.
MANDATORY_PROCEDURES = ["ZoomDebut", "ZoomApresCle"]
# Obligatoire seulement si la creation est autorisee -- ce que le fichier du zoom ne dit pas.
PROCEDURE_SI_CREATION = "ZoomApresCleCreation"


# `OverWrite nom` : « le module courant est un module de surcharge » et nom est le module qu'il
# surcharge (Manuel de reference Diva, page OverWrite) ; une procedure que la surcharge ne
# redefinit pas reste celle de ce module (page « Surcharge des fonctions/procedures »).
# Guillemets doubles, simples ou aucun ; casse ignoree ; en commentaire, ne compte pas.
_OVERWRITE = re.compile(r"""^\s*OverWrite\s+["']?\s*([^"'\s;]+)""", re.IGNORECASE)


def module_surcharge(content):
    """Le module que le fichier surcharge (`OverWrite nom`, hors commentaire), sinon None."""
    for ligne in _lignes(content):
        m = _OVERWRITE.match(_code(ligne))
        if m:
            return m.group(1)
    return None


def check_z01(content, tokens=None):
    """ZSQL01 — les procedures que la documentation Divalto declare obligatoires sont definies
    (hors commentaire). ZoomApresCleCreation, obligatoire si la creation est autorisee : son
    absence va dans `non_verifie`."""
    issues = []
    definies = {m.group(1).lower() for ligne in _lignes(content)
                for m in [_DEFINITION.match(_code(ligne))] if m}
    missing = [proc for proc in MANDATORY_PROCEDURES if proc.lower() not in definies]
    if missing:
        issues.append({
            "rule": "ZSQL01",
            "severity": "error",
            "message": f"Procedures obligatoires manquantes ({len(missing)}/{len(MANDATORY_PROCEDURES)}): {', '.join(missing)}",
        })
    if PROCEDURE_SI_CREATION.lower() not in definies:
        NON_VERIFIE.append({
            "rule": "ZSQL01",
            "raison": f"{PROCEDURE_SI_CREATION} absente : obligatoire si la creation est autorisee "
                      "(documentation Divalto), ce que le fichier du zoom ne dit pas",
        })
    return issues


def check_z02(content, tokens=None):
    """ZSQL02 — preturn apres Zoom.OK = 'I' ou 'S' ou 'C'. Convention du gabarit, pas une regle
    Divalto : la documentation ne demande pas de preturn, et le standard X.13 laisse la procedure
    finir (Else, Endif, EndP) dans la plupart des cas. Jugee seulement avec --tokens."""
    issues = []
    if not tokens:
        return issues
    # Chercher les patterns Zoom.OK = 'I' ou Zoom.Ok = 'S' sans preturn dans les 2 lignes suivantes
    lines = content.split('\n')
    for i, line in enumerate(lines):
        stripped = line.strip()
        if re.search(r'(?i)ZOOM\.OK?\s*=\s*[\'"]([ISC])[\'"]', stripped):
            # Verifier que preturn est present dans les 3 lignes suivantes
            found_preturn = False
            for j in range(i + 1, min(i + 4, len(lines))):
                if re.search(r'(?i)\bpreturn\b', lines[j]):
                    found_preturn = True
                    break
            if not found_preturn:
                # Verifier si preturn est sur la meme ligne (pattern compact)
                if not re.search(r'(?i)\bpreturn\b', stripped):
                    issues.append({
                        "rule": "ZSQL02",
                        "severity": "warning",
                        "message": f"Ligne {i+1}: Zoom.OK affecte sans preturn dans les lignes suivantes",
                    })
    return issues


def check_z03(content, tokens=None):
    """ZSQL03 — Pas de melange de prefixes domaine."""
    issues = []
    if not tokens:
        return issues

    prefix = tokens.get("PREFIX_", "")
    if not prefix:
        return issues

    # Prefixes connus
    all_prefixes = ["GT_", "RT_", "GG_", "CC_", "GA_"]
    wrong_prefixes = [p for p in all_prefixes if p != prefix]

    for wp in wrong_prefixes:
        # Chercher des appels framework avec le mauvais prefixe
        pattern = r'(?i)\b' + re.escape(wp) + r'(PreInsert|PostInsert|PreUpdate|PostUpdate|PreDelete|PostDelete)_recordSql\b'
        if re.search(pattern, content):
            issues.append({
                "rule": "ZSQL03",
                "severity": "error",
                "message": f"Prefixe domaine incorrect: {wp} trouve alors que {prefix} est attendu",
            })
    return issues


# Repertoires ou chercher un fichier inclus, apres celui du zoom (option --search-dir). Ce qui
# n'est trouve nulle part ne fait pas conclure : c'est rendu dans `non_verifie`.
REPERTOIRES_RECHERCHE = []
NON_VERIFIE = []

# `Module "x.dhop"`, `Module 'x.dhop'` et `Module x.dhop` compilent tous ; casse ignoree. Meme
# lecture pour `Include`. Ce qu'un fichier inclus declare vaut pour le fichier qui l'inclut.
_DECLARATION = re.compile(r"""^\s*(Module|Include)\b\s*["']?\s*([^"'\s;]+)""", re.IGNORECASE)
# Fonctions de `xxpmficsql` : les `XX_..._RecordSql`, et cinq autres noms (releves au graphe X.13
# dans gtpmficsql, ggpmficsql et rtpmficsql).
_APPEL_FRAMEWORK = re.compile(r"\b(([A-Za-z]{2})_(?:\w*_RecordSql|Seek_RecordSql_Id|ClearAllCondition|"
                              r"InitForUpdateWhere|DeactivateJoin|Insert_Table_Temporaire))\b", re.IGNORECASE)
_DEFINITION = re.compile(r"^\s*(?:(?:public|private|protected|shared)\s+)*(?:function|procedure)\s+"
                         r"(?:\S+\s+)?(\w+)\s*(?:\(|$)", re.IGNORECASE)


def _code(ligne):
    """Partie code d'une ligne DIVA : sans son commentaire, le `;` (hors chaine) et ce qui le suit.
    `//` n'est pas un commentaire DIVA."""
    s = ligne.lstrip()
    dans_chaine, quote = False, None
    for i, ch in enumerate(s):
        if not dans_chaine and ch in ("'", '"'):
            dans_chaine, quote = True, ch
        elif dans_chaine and ch == quote:
            dans_chaine = False
        elif not dans_chaine and ch == ';':
            return s[:i]
    return s


def _trouver(nom, depuis):
    """Chemin de `nom` (casse ignoree) : repertoire de `depuis`, puis REPERTOIRES_RECHERCHE."""
    cible = os.path.basename(nom).lower()
    for rep in [os.path.dirname(os.path.abspath(depuis))] + REPERTOIRES_RECHERCHE:
        try:
            for n in os.listdir(rep):
                if n.lower() == cible:
                    return os.path.join(rep, n)
        except OSError:
            pass
    return None


def modules_declares(content, path, _vus=None):
    """(modules declares en minuscules, fichiers inclus introuvables), fichiers inclus compris."""
    vus = _vus if _vus is not None else {os.path.abspath(path).lower()}
    modules, introuvables = set(), []
    for ligne in _lignes(content):
        m = _DECLARATION.match(_code(ligne))
        if not m:
            continue
        nom = m.group(2).lower()
        if m.group(1).lower() == "module":
            modules.add(os.path.basename(nom))
            continue
        chemin = _trouver(nom, path)
        if chemin is None:
            introuvables.append(nom)
            continue
        if chemin.lower() in vus:
            continue
        vus.add(chemin.lower())
        try:
            with open(chemin, 'rb') as f:
                inclus = f.read().decode('iso-8859-1')
        except OSError:
            introuvables.append(nom)
            continue
        sous_modules, sous_introuvables = modules_declares(inclus, chemin, vus)
        modules |= sous_modules
        introuvables += sous_introuvables
    return modules, introuvables


def check_z08(content, tokens=None, path=""):
    """ZSQL04 — pour chaque prefixe de framework appele (`XX_..._RecordSql`...), le Module
    `xxpmficsql.dhop` est declare, dans le zoom ou dans un fichier qu'il inclut. Un zoom qui
    n'appelle pas le framework n'a pas a le declarer ; une routine definie dans le zoom n'est pas
    le framework."""
    issues = []
    lignes = [_code(ligne) for ligne in _lignes(content)]
    definies = {m.group(1).upper() for ligne in lignes for m in [_DEFINITION.match(ligne)] if m}
    prefixes = sorted({m.group(2).lower() for ligne in lignes if not _DEFINITION.match(ligne)
                       for m in _APPEL_FRAMEWORK.finditer(ligne) if m.group(1).upper() not in definies})
    if not prefixes:
        return issues
    modules, introuvables = modules_declares(content, path)
    for prefixe in prefixes:
        module = prefixe + "pmficsql.dhop"
        if module in modules:
            continue
        if introuvables:
            NON_VERIFIE.append({
                "rule": "ZSQL04",
                "raison": f"Module {module} non declare, mais fichier(s) inclus introuvable(s) : "
                          + ", ".join(sorted(set(introuvables))) + " (option --search-dir)",
            })
            continue
        issues.append({
            "rule": "ZSQL04",
            "severity": "error",
            "message": f"Module {module} absent (ni dans le zoom ni dans ses fichiers inclus) — "
                       f"les fonctions {prefixe.upper()}_* du framework ne seront pas trouvees",
        })
    return issues


# Une comparaison de Scevaleur au tiret, sur le code hors commentaire : `Mid(ZOOM.Scevaleur,1,1)
# = '-'`, `Left(Zoom.SceValeur, 1) = "-"`... -- les formes des 187 zooms du standard X.13 qui
# gerent ce prefixe. `Mid(ZOOM.Scevaleur` seul n'en est pas une : c'est aussi une troncature.
_TIRET_SCEVALEUR = re.compile(r"""(?i)\bScevaleur\b.{0,40}["']-["']""")


def check_z10(content, tokens=None):
    """ZSQL05 — le zoom genere avec un libelle gere le prefixe '-' de ZOOM.Scevaleur.

    Convention du generateur, pas du standard : pour la documentation Divalto, Zoom.SceValeur
    permet « de passer une valeur en parametre au zoom » (page Zoom.SceValeur) et aucune page ne
    decrit le prefixe '-' ; 187 des 1 212 `*_sql.dhsp`
    du standard X.13 gerent ce prefixe. Le gabarit n'emet la branche '-' que si `has_libelle`
    est vrai (cle absente : faux, comme pour le gabarit) : la regle ne juge que ce cas, avec
    --tokens."""
    issues = []
    if not tokens or not tokens.get("has_libelle"):
        return issues
    if not any(_TIRET_SCEVALEUR.search(_code(ligne)) for ligne in _lignes(content)):
        issues.append({
            "rule": "ZSQL05",
            "severity": "warning",
            "message": "Zoom genere avec libelle (has_libelle) sans test du prefixe '-' de "
                       "ZOOM.Scevaleur : la recherche par libelle du gabarit est absente",
        })
    return issues


def check_overwrittenby(content, tokens=None):
    """Verifie OverWrittenBy present et coherent."""
    issues = []
    # Avec guillemets ou sans (`OverWrittenBy xxuz001_sql.dhop` : 84 `*_sql.dhsp` du standard X.13) ;
    # en commentaire, la directive ne compte pas.
    has_owb = any(re.match(r"""(?i)OverWrittenBy\s+["']?\s*[^"'\s;]""", _code(ligne))
                  for ligne in _lignes(content))
    if not has_owb:
        issues.append({
            "rule": "ZSQL06",
            "severity": "warning",
            "message": "OverWrittenBy absent du fichier zoom",
        })
    elif tokens:
        expected = tokens.get("overwrittenby_zoom", "")
        if expected and not re.search(re.escape(expected), content, re.IGNORECASE):
            issues.append({
                "rule": "ZSQL06",
                "severity": "warning",
                "message": f"OverWrittenBy ne correspond pas au token attendu: {expected}",
            })
    return issues


def check_majuser(content, tokens=None):
    """ZSQL07 — majuser=true dans PreUpdate."""
    issues = []
    if re.search(r'(?i)PreUpdate_recordSql\s*\(', content):
        if not re.search(r'(?i)PreUpdate_recordSql\s*\([^)]*majuser\s*=\s*true', content):
            issues.append({
                "rule": "ZSQL07",
                "severity": "error",
                "message": "PreUpdate_recordSql sans majuser=true — UserMo/UserMoDh ne seront pas mis a jour",
            })
    return issues


def check_valretour(content, tokens=None):
    """ZSQL08 — Zoom.Valretour initialise dans ZoomValidation. Convention du gabarit, qui renvoie
    la cle : pour la documentation Divalto, ZoomValidation est facultative ; elle « permet de
    renvoyer une valeur a l'appelant », par Zoom.ValRetour ou par Pong. Jugee seulement avec
    --tokens."""
    issues = []
    if not tokens:
        return issues
    # Trouver la section ZoomValidation
    match = re.search(r'(?i)Procedure\s+ZoomValidation.*?Endp', content, re.DOTALL)
    if match:
        section = match.group()
        if not re.search(r'(?i)Zoom\.Valretour\s*=', section):
            issues.append({
                "rule": "ZSQL08",
                "severity": "warning",
                "message": "Zoom.Valretour non initialise dans ZoomValidation",
            })
    return issues


def check_encoding(raw_bytes):
    """Verifie l'encodage ISO-8859-1 + CRLF."""
    issues = []

    # Verifier fins de ligne CRLF
    i = 0
    lines_lf_only = 0
    while i < len(raw_bytes):
        if raw_bytes[i:i+1] == b'\n' and (i == 0 or raw_bytes[i-1:i] != b'\r'):
            lines_lf_only += 1
        i += 1

    if lines_lf_only > 0:
        issues.append({
            "rule": "ZSQL09",
            "severity": "error",
            "message": f"Fins de ligne LF detectees ({lines_lf_only} occurrences). Attendu: CRLF",
        })

    # Verifier pas de BOM UTF-8
    if raw_bytes[:3] == b'\xef\xbb\xbf':
        issues.append({
            "rule": "ZSQL09",
            "severity": "error",
            "message": "BOM UTF-8 detecte. Le fichier doit etre en ISO-8859-1 sans BOM",
        })

    # Verifier pas de sequences multi-octets UTF-8
    try:
        raw_bytes.decode('ascii')
    except UnicodeDecodeError:
        has_utf8_multibyte = bool(re.search(b'[\xc0-\xdf][\x80-\xbf]|[\xe0-\xef][\x80-\xbf]{2}', raw_bytes))
        if has_utf8_multibyte:
            issues.append({
                "rule": "ZSQL09",
                "severity": "error",
                "message": "Fichier encode en UTF-8 avec caracteres multi-octets. Attendu: ISO-8859-1",
            })

    return issues


def check_naming_convention(path):
    """Verifie que le nom du fichier suit la convention de nommage .dhsf/.dhsp.

    Convention: [prefixe 2 lettres][e][z][identifiant][_sql].dhsp
    La 4e lettre doit etre 'z' pour un zoom.
    """
    issues = []
    basename = os.path.basename(path).lower()
    # Retirer l'extension
    name = os.path.splitext(basename)[0]
    if len(name) >= 4 and name[2] == 'e':
        if name[3] != 'z':
            issues.append({
                "rule": "ZSQL10",
                "severity": "warning",
                "message": f"La 4e lettre du fichier est '{name[3]}', attendu 'z' pour un zoom (convention: [prefixe]z[id]_sql.dhsp)",
            })
    return issues


def check_naming_coherence(content, tokens):
    """Verifie la coherence des noms avec les tokens."""
    issues = []
    if not tokens:
        return issues

    nom_vue = tokens.get("NomVue", "")
    if nom_vue:
        # RecordSql doit etre declare
        if not re.search(r'(?i)RecordSql\s+.*' + re.escape(nom_vue), content):
            issues.append({
                "rule": "ZSQL11",
                "severity": "warning",
                "message": f"RecordSql {nom_vue} non declare dans le fichier",
            })
        # Instance _Sel doit exister
        if not re.search(re.escape(nom_vue) + r'_Sel', content):
            issues.append({
                "rule": "ZSQL11",
                "severity": "warning",
                "message": f"{nom_vue}_Sel non declare dans le fichier",
            })

    return issues


def main():
    parser = argparse.ArgumentParser(
        description="Valide un fichier Zoom SQL (.dhsp) selon les regles ZSQL01-ZSQL11"
    )
    parser.add_argument("--path", required=True,
                        help="Chemin du fichier .dhsp a valider")
    parser.add_argument("--tokens", default=None,
                        help="Chemin vers un fichier JSON de tokens (optionnel)")
    parser.add_argument("--search-dir", action="append", default=[], metavar="REP",
                        help="Repertoire ou chercher les fichiers inclus, apres celui du zoom "
                             "(repetable ; ex. les sources du standard livre). Ce qui n'est trouve "
                             "nulle part est rendu dans `non_verifie`.")

    args = parser.parse_args()
    REPERTOIRES_RECHERCHE[:] = [os.path.abspath(r) for r in args.search_dir]

    # Lire le fichier
    raw_bytes, content = read_file_content(args.path)

    # Lire les tokens si fournis
    tokens = None
    if args.tokens:
        try:
            with open(args.tokens, "r", encoding="utf-8") as f:
                tokens = json.load(f)
        except (OSError, ValueError) as e:
            # Introuvable, repertoire, encodage, JSON invalide : pas de verdict.
            print(f"Erreur lecture tokens : {e}", file=sys.stderr)
            sys.exit(2)
        if not isinstance(tokens, dict):
            print("Erreur lecture tokens : un objet JSON est attendu", file=sys.stderr)
            sys.exit(2)

    # Une surcharge ne porte que ce qu'elle redefinit : les procedures obligatoires (ZSQL01) et
    # OverWrittenBy (ZSQL06) sont l'affaire du module qu'elle surcharge, et les conventions du
    # gabarit (ZSQL02, ZSQL05, ZSQL08) ne visent que le zoom complet qu'il genere.
    surcharge = module_surcharge(content)

    # Executer toutes les verifications
    all_issues = []
    if not surcharge:
        all_issues.extend(check_z01(content, tokens))
        all_issues.extend(check_z02(content, tokens))
    all_issues.extend(check_z03(content, tokens))
    all_issues.extend(check_z08(content, tokens, args.path))
    if not surcharge:
        all_issues.extend(check_z10(content, tokens))
        all_issues.extend(check_overwrittenby(content, tokens))
    all_issues.extend(check_majuser(content, tokens))
    if not surcharge:
        all_issues.extend(check_valretour(content, tokens))
    all_issues.extend(check_encoding(raw_bytes))
    all_issues.extend(check_naming_convention(args.path))
    if tokens:
        all_issues.extend(check_naming_coherence(content, tokens))

    errors = [i for i in all_issues if i["severity"] == "error"]
    warnings = [i for i in all_issues if i["severity"] == "warning"]

    result = {
        "valid": len(errors) == 0,
        "errors": len(errors),
        "warnings": len(warnings),
        # Le module que le fichier surcharge (`OverWrite`), sinon null.
        "surcharge": surcharge,
        "checks": all_issues,
        # Ce qu'un controle n'a pas pu trancher (fichier inclus introuvable, ZoomApresCleCreation
        # absente) : sans effet sur `valid`.
        "non_verifie": NON_VERIFIE,
    }

    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    print()
    sys.exit(0 if result["valid"] else 1)


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
