#!/usr/bin/env python3
"""Verifie qu'un fichier Divalto est bien en ISO-8859-1 + CRLF.

Usage:
    py scripts/verify_encoding.py --path "chemin/fichier.dhsp"

Sortie JSON: {path, valid, encoding, line_endings, line_counts, sha256, issues[], warnings[]}
`valid` ne porte que sur `issues` ; une extension inconnue ou un suffixe de travail (`.new`,
`.tmp`, juge sur l'extension qui precede) vont dans `warnings`.
`line_counts` : {CRLF, LF, CR} comptes octet par octet -- LF nus et CR isoles (hors d'un CRLF) ;
les messages nomment les lignes fautives, comme celles d'un mojibake ou d'une sequence UTF-8
d'un caractere hors Latin-1 (apostrophe typographique, « oe »). `encoding` vaut
`iso-8859-1` des que le fichier n'est pas de l'UTF-8 valide : c'est une exclusion, pas une
mesure -- un decodage global qui echoue ne dit pas l'encodage (cp1252 decode 251 octets sur
256) ; ce sont les lignes signalees qui le disent.
`sha256` est l'empreinte des octets du fichier : relevee au moment de LIRE un fichier, elle
se donne a `write_file.py --expect-sha256` pour qu'une reecriture complete refuse d'effacer
un changement fait depuis la lecture.
Exit codes: 0 = valide, 1 = invalide, 2 = erreur interne
"""

import argparse
import hashlib
import json
import os
import sys


# Extensions binaires Divalto — ne pas verifier
BINARY_EXTENSIONS = {'.dhop', '.dhoq'}

# Extensions texte Divalto — doivent etre ISO-8859-1 + CRLF
DIVA_TEXT_EXTENSIONS = {'.dhsp', '.dhsq', '.dhsj', '.dhpt', '.dhps', '.dhsd', '.dhsf', '.dhsi', '.dhse'}

# Types sans limite de longueur de ligne : la limite est celle de l'editeur XWin sur un
# source, pas celle d'un fichier projet -- le standard livre une ligne `filtres=` de 282
# caracteres dans `divalto modules communs.dhpt`, qui fonctionne. Meme portee que la regle
# S12 du linter. Copie dans write_file.py, convert_file.py et patch_file.py (vendoring).
TYPES_SANS_LIMITE_LIGNE = {'.dhpt'}


def detect_encoding(data):
    """Detecte si les donnees sont UTF-8 ou ISO-8859-1.

    Retourne 'utf-8', 'iso-8859-1', ou 'us-ascii'.
    """
    # Verifier si c'est du pur ASCII
    if all(b < 0x80 for b in data):
        return 'us-ascii'

    # Verifier si c'est du UTF-8 valide avec des sequences multi-octets
    try:
        data.decode('utf-8')
        # Verifier s'il y a des sequences multi-octets UTF-8 (octets >= 0x80)
        has_multibyte = False
        i = 0
        while i < len(data):
            b = data[i]
            if b >= 0xC0:  # Debut de sequence multi-octets UTF-8
                has_multibyte = True
                break
            elif b >= 0x80:  # Octet de continuation sans debut — pas UTF-8 valide
                return 'iso-8859-1'
            i += 1
        if has_multibyte:
            return 'utf-8'
    except UnicodeDecodeError:
        pass

    # Par defaut, c'est ISO-8859-1 (tout octet 0x00-0xFF est valide)
    return 'iso-8859-1'


def detect_line_endings(data):
    """Detecte le type de fins de ligne.

    Retourne 'CRLF', 'LF', 'mixed', ou 'none'. Un CR isole (non suivi de LF, dont le CR en
    trop d'un `CR CR LF`) n'est pas un CRLF : il rend 'mixed', comme dans les generateurs.
    """
    crlf_count = data.count(b'\r\n')
    # Compter les LF isoles (pas precedes de CR)
    lf_count = 0
    for i, b in enumerate(data):
        if b == 0x0A and (i == 0 or data[i - 1] != 0x0D):
            lf_count += 1
    cr_count = data.count(b'\r') - crlf_count

    if crlf_count == 0 and lf_count == 0 and cr_count == 0:
        return 'none'
    elif crlf_count > 0 and lf_count == 0 and cr_count == 0:
        return 'CRLF'
    elif crlf_count == 0 and lf_count > 0 and cr_count == 0:
        return 'LF'
    else:
        return 'mixed'


def line_ending_counts(data):
    """Les fins de ligne comptees octet par octet, et les lignes fautives.

    Rend ({"CRLF": n, "LF": n, "CR": n}, [lignes en LF nu], [lignes portant un CR isole]). Une
    ligne finit a son LF ; un CR isole est rapporte sur la ligne qui le porte. Sous Git Bash,
    `awk` et `sed` retirent le CR a la lecture : ils ne peuvent pas faire ce compte (#989).
    """
    crlf = 0
    lf_lines = []
    cr_lines = []
    line = 1
    size = len(data)
    for i, b in enumerate(data):
        if b == 0x0A:
            if i > 0 and data[i - 1] == 0x0D:
                crlf += 1
            else:
                lf_lines.append(line)
            line += 1
        elif b == 0x0D and (i + 1 >= size or data[i + 1] != 0x0A):
            if not cr_lines or cr_lines[-1] != line:
                cr_lines.append(line)
    counts = {"CRLF": crlf, "LF": len(lf_lines), "CR": data.count(b'\r') - crlf}
    return counts, lf_lines, cr_lines


def find_utf8_residue(data):
    """Compte les sequences UTF-8 residuelles dans un flux cense etre ISO-8859-1.

    Signature d'un mojibake (Latin-1 encode en UTF-8 puis relu en Latin-1) :
    un octet de tete 0xC2/0xC3 (accents/ponctuation Latin-1 re-encodes) suivi d'un
    octet de continuation 0x80-0xBF ; ou le caractere de remplacement U+FFFD
    (0xEF 0xBF 0xBD, marqueur d'echec de decodage). Dans du DIVA reel en ISO-8859-1,
    ces sequences n'apparaissent quasi jamais legitimement -> presence = corruption.
    """
    n = 0
    i = 0
    L = len(data)
    while i < L:
        b = data[i]
        if b in (0xC2, 0xC3) and i + 1 < L and 0x80 <= data[i + 1] <= 0xBF:
            n += 1
            i += 2
            continue
        if b == 0xEF and i + 2 < L and data[i + 1] == 0xBF and data[i + 2] == 0xBD:
            n += 1
            i += 3
            continue
        i += 1
    return n


def lignes_residu(data):
    """Les numeros des lignes qui portent une sequence de `find_utf8_residue` (meme critere) :
    un compte ne dit pas ou corriger (#852)."""
    lignes = []
    ligne, i, L = 1, 0, len(data)
    while i < L:
        b = data[i]
        if b == 0x0A:
            ligne += 1
        elif (b in (0xC2, 0xC3) and i + 1 < L and 0x80 <= data[i + 1] <= 0xBF) or \
                (b == 0xEF and data[i + 1:i + 3] == b'\xbf\xbd'):
            if not lignes or lignes[-1] != ligne:
                lignes.append(ligne)
            i += 2 if b != 0xEF else 3
            continue
        i += 1
    return lignes


def sequences_hors_latin1(data):
    """Les sequences UTF-8 valides d'un caractere HORS de l'ISO-8859-1 (au-dela de U+00FF :
    apostrophe typographique, « oe », tiret long ; U+FFFD excepte, deja compte par
    `find_utf8_residue`). Un source Latin-1 ne peut pas les porter et aucun octet ne les remplace :
    elles se ressaisissent. Rend (nombre, [lignes])."""
    n, lignes = 0, []
    ligne, i, L = 1, 0, len(data)
    while i < L:
        b = data[i]
        if b == 0x0A:
            ligne += 1
        lon = 2 if 0xC4 <= b <= 0xDF else 3 if 0xE0 <= b <= 0xEF else 4 if 0xF0 <= b <= 0xF4 else 0
        if lon and data[i:i + lon] != b'\xef\xbf\xbd':
            try:
                data[i:i + lon].decode('utf-8')
                n += 1
                if not lignes or lignes[-1] != ligne:
                    lignes.append(ligne)
                i += lon
                continue
            except UnicodeDecodeError:
                pass
        i += 1
    return n, lignes


def apercu_lignes(lignes):
    """Les 5 premiers numeros, puis « ... » s'il y en a d'autres."""
    return ", ".join(str(n) for n in lignes[:5]) + ("..." if len(lignes) > 5 else "")


def verify_file(path):
    """Verifie l'encodage et les fins de ligne d'un fichier Divalto."""
    issues = []

    if not os.path.exists(path):
        return {
            "path": os.path.abspath(path),
            "valid": False,
            "encoding": "unknown",
            "line_endings": "unknown",
            "line_counts": None,
            "sha256": None,
            "issues": [f"Fichier non trouve: {path}"],
            "warnings": []
        }

    # Un fichier de travail (`x.dhsp.new`, `x.dhsp.tmp`) est juge sur l'extension qui precede.
    warnings = []
    racine, ext = os.path.splitext(path)
    ext = ext.lower()
    if ext in ('.new', '.tmp'):
        suffixe, ext = ext, os.path.splitext(racine)[1].lower()
        warnings.append(f"Suffixe de travail {suffixe} : extension jugee {ext or '(aucune)'}")

    with open(path, 'rb') as f:
        data = f.read()
    sha256 = hashlib.sha256(data).hexdigest()

    if ext in BINARY_EXTENSIONS:
        return {
            "path": os.path.abspath(path),
            "valid": True,
            "encoding": "binary",
            "line_endings": "N/A",
            "line_counts": None,
            "sha256": sha256,
            "issues": [],
            "warnings": warnings
        }

    if len(data) == 0:
        return {
            "path": os.path.abspath(path),
            "valid": True,
            "encoding": "empty",
            "line_endings": "none",
            "line_counts": {"CRLF": 0, "LF": 0, "CR": 0},
            "sha256": sha256,
            "issues": [],
            "warnings": warnings
        }

    encoding = detect_encoding(data)
    line_endings = detect_line_endings(data)

    # Verifier l'encodage
    if encoding == 'utf-8':
        issues.append("Encodage UTF-8 detecte — doit etre ISO-8859-1")
    elif encoding == 'iso-8859-1':
        residue = find_utf8_residue(data)
        if residue:
            issues.append(
                f"{residue} sequence(s) UTF-8 residuelle(s) detectee(s) (mojibake probable : "
                f"contenu Latin-1 double-encode) -- le fichier semble corrompu : ligne(s) "
                f"{apercu_lignes(lignes_residu(data))} (convert_file.py --apercu montre ce qu'il "
                f"peut reparer)"
            )
        hors, lignes_hors = sequences_hors_latin1(data)
        if hors:
            issues.append(
                f"{hors} sequence(s) UTF-8 d'un caractere hors ISO-8859-1 (apostrophe "
                f"typographique, oe, tiret long...) : ligne(s) {apercu_lignes(lignes_hors)} -- "
                f"aucun octet Latin-1 ne les remplace : les ressaisir"
            )
    elif encoding == 'us-ascii':
        pass  # ASCII est un sous-ensemble valide de ISO-8859-1

    # Verifier les fins de ligne -- avec les comptes et les lignes fautives : sous Git Bash,
    # awk et sed retirent le CR a la lecture et ne peuvent pas les retrouver (#989).
    counts, lf_lines, cr_lines = line_ending_counts(data)
    if line_endings == 'LF':
        issues.append(f"Fins de ligne LF detectees ({counts['LF']} ligne(s)) — doit etre CRLF")
    elif line_endings == 'mixed':
        detail = f"{counts['CRLF']} CRLF, {counts['LF']} LF nu(s), {counts['CR']} CR isole(s)"
        if lf_lines:
            detail += f" ; LF nu ligne(s) {apercu_lignes(lf_lines)}"
        if cr_lines:
            detail += f" ; CR isole ligne(s) {apercu_lignes(cr_lines)}"
        issues.append(f"Fins de ligne mixtes ({detail}) — doit etre 100% CRLF")

    # Verifier BOM UTF-8
    if data[:3] == b'\xef\xbb\xbf':
        issues.append("BOM UTF-8 detecte en debut de fichier — a supprimer")

    # Verifier le CRLF final (son absence provoque l'Erreur 135 a la compilation)
    if not data.endswith(b'\r\n'):
        issues.append("Pas de CRLF final — risque d'Erreur 135 a la compilation (convert_file.py corrige)")

    # Longueur des lignes PHYSIQUES : XWin refuse d'OUVRIR un source ayant une ligne
    # physique > 251 caracteres (le '\' de continuation DIVA reste legitime -- il coupe
    # une ligne logique en plusieurs lignes physiques, chacune devant rester <= 251).
    MAX_LINE = 251
    physical = data.replace(b'\r\n', b'\n').split(b'\n')
    long_lines = ([i + 1 for i, ln in enumerate(physical) if len(ln) > MAX_LINE]
                  if ext not in TYPES_SANS_LIMITE_LIGNE else [])
    if long_lines:
        preview = apercu_lignes(long_lines)
        issues.append(
            f"{len(long_lines)} ligne(s) physique(s) > {MAX_LINE} caracteres (XWin refuse "
            f"d'ouvrir le source) : ligne(s) {preview}"
        )

    # Extension non-Divalto : un avertissement, pas un defaut -- le verdict ne porte que sur
    # l'encodage, les fins de ligne et la longueur des lignes.
    if ext and ext not in DIVA_TEXT_EXTENSIONS and ext not in BINARY_EXTENSIONS:
        warnings.append(f"Extension {ext} non reconnue comme fichier Divalto")

    valid = len(issues) == 0

    return {
        "path": os.path.abspath(path),
        "valid": valid,
        "encoding": encoding,
        "line_endings": line_endings,
        "line_counts": counts,
        "sha256": sha256,
        "issues": issues,
        "warnings": warnings
    }


def main():
    # Sortie en UTF-8 (stdout + stderr) : sinon print() encode avec la console (cp1252 sur
    # Windows) et les caracteres non-ASCII (em-dash...) cassent un json.loads(utf-8) cote
    # appelant. Meme garde-fou que read_isam.py.
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure") and (_stream.encoding or "").lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Verifie l'encodage et les fins de ligne d'un fichier Divalto"
    )
    parser.add_argument("--path", required=True, help="Chemin du fichier a verifier")

    args = parser.parse_args()
    from pathlib import Path
    if not Path(args.path).exists():
        print(f"Erreur : path '{args.path}' introuvable.", file=sys.stderr)
        sys.exit(2)
    result = verify_file(args.path)

    print(json.dumps(result, ensure_ascii=False, indent=2))

    sys.exit(0 if result["valid"] else 1)


if __name__ == "__main__":
    main()
