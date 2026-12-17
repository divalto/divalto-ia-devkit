#!/usr/bin/env python3
"""extract_lines.py -- Extrait des lignes d'un fichier Divalto (ISO-8859-1) dans un fichier UTF-8.

L'outil de lecture de Claude, comme Grep ou `cat`, affiche un accent ISO-8859-1 sous la forme du
caractere de remplacement U+FFFD : un texte recopie depuis cet affichage ne correspond plus au
fichier, et un accent retabli de memoire peut etre faux sans que rien ne le signale. Ce script
ecrit les lignes visees, a l'octet pres, dans un fichier UTF-8 (sans BOM) que l'outil de lecture
affiche correctement et que patch_file.py relit tel quel :
  --expect-content-file   contenu ACTUEL d'une plage visee par numero
  --find-file             texte cherche par --op substitute
  --content-file          nouveau contenu (copier le fichier extrait, le modifier, le passer)

Usage :
    py scripts/extract_lines.py --path <fichier> --line-range A:B --out <fichier.txt>
    py scripts/extract_lines.py --path <fichier> --line N --out <fichier.txt>

Securite : --out deja present -> refus, sauf --force ; --out ne peut etre ni un fichier DIVA (il
serait ecrit en UTF-8), ni le fichier lu. Le fichier lu n'est jamais modifie.

Sortie JSON en ASCII seul (lisible quel que soit l'affichage) : {status, path, lines, count, out,
replaced, accented_lines}. `accented_lines` : les lignes de la plage qui portent un caractere hors
ASCII -- celles que l'affichage montre faux. Exit 0 = succes, 1 = erreur applicative,
2 = erreur d'usage.
"""

import argparse
import json
import os
import re
import sys

# Extensions Divalto (texte et binaires, cf. verify_encoding.py) : jamais une cible de --out.
DIVA_EXTENSIONS = {'.dhsp', '.dhsq', '.dhsj', '.dhpt', '.dhps', '.dhsd', '.dhsf', '.dhsi', '.dhse',
                   '.dhop', '.dhoq'}


def fail(msg, code=1, **extra):
    print(json.dumps({"status": "error", "error": msg, **extra}, ensure_ascii=True, indent=2),
          file=sys.stderr)
    sys.exit(code)


def read_lines(path):
    """Lignes logiques, decoupees exactement comme patch_file.py les lit (copie autonome,
    vendoring intra-skill) : un extrait se compare donc ligne a ligne a ce que patch_file voit."""
    with open(path, 'rb') as f:
        raw = f.read()
    text = raw.decode('iso-8859-1').replace('\r\n', '\n')     # un CR nu reste dans sa ligne
    lines = text.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    return lines


def main():
    # Les messages d'argparse peuvent porter un argument non ASCII : sortie en UTF-8, comme les
    # autres scripts du skill.
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure") and (_stream.encoding or "").lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8")

    p = argparse.ArgumentParser(
        description="Extrait des lignes d'un fichier Divalto (ISO-8859-1) dans un fichier UTF-8.")
    p.add_argument('--path', required=True, help="Fichier Divalto a lire (ISO-8859-1)")
    cible = p.add_mutually_exclusive_group(required=True)
    cible.add_argument('--line', type=int, help="Numero de ligne (1-based)")
    cible.add_argument('--line-range', dest='line_range', help="Plage A:B (1-based, inclusive)")
    p.add_argument('--out', required=True, help="Fichier UTF-8 a ecrire (sans BOM)")
    p.add_argument('--force', action='store_true', help="Remplacer --out s'il existe deja")
    args = p.parse_args()

    if not os.path.isfile(args.path):
        fail(f"Fichier introuvable : {args.path}", 1)
    if os.path.splitext(args.out)[1].lower() in DIVA_EXTENSIONS:
        fail(f"--out {args.out} est un fichier DIVA : il serait ecrit en UTF-8. "
             f"Choisir un fichier .txt.", 2)
    existe = os.path.exists(args.out)
    if existe:
        if os.path.normcase(os.path.realpath(args.out)) == \
                os.path.normcase(os.path.realpath(args.path)):
            fail("--out designe le fichier lu : choisir un autre fichier.", 2)
        if not args.force:
            fail(f"--out existe deja : {args.out}. Choisir un autre nom, ou --force pour le "
                 f"remplacer.", 1)

    lines = read_lines(args.path)
    n = len(lines)
    if args.line_range is not None:
        m = re.match(r'^(\d+):(\d+)$', args.line_range)
        if not m:
            fail("--line-range attend le format A:B (1-based)", 2)
        a, b = int(m.group(1)), int(m.group(2))
    else:
        a = b = args.line
    if a < 1 or b > n or a > b:
        fail(f"lignes {a}:{b} hors limites (1..{n})", 2)
    extrait = lines[a - 1:b]

    try:
        with open(args.out, 'wb') as f:
            f.write(('\n'.join(extrait) + '\n').encode('utf-8'))
    except OSError as e:
        fail(f"--out non inscriptible : {e}", 1)

    print(json.dumps({"status": "ok", "path": os.path.abspath(args.path), "lines": f"{a}:{b}",
                      "count": len(extrait), "out": os.path.abspath(args.out), "replaced": existe,
                      "accented_lines": [a + i for i, ln in enumerate(extrait)
                                         if any(ord(c) > 127 for c in ln)]},
                     ensure_ascii=True, indent=2))


if __name__ == '__main__':
    main()
