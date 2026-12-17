# -*- coding: utf-8 -*-
"""Analyse d'un type d'objet dans les masques d'impression (.dhsi) d'un dossier.

  py dhsi_obj_analysis.py --corpus <dossier des sources du pack livre> --objet <type>
                          [--max-valeurs 12]

Pour l'objet donne (champ, cadre, code_barre...) : nombre d'instances et de fichiers,
sous-sections, cles de chaque sous-section et leurs valeurs. Sortie texte sur stdout.
Lecture seule. Exit 0 succes, 2 usage (dossier absent).
"""
import argparse
import os, re, sys
from collections import Counter, defaultdict


def decouper(texte):
    """Lignes sans leur fin (CR/LF retires). Decoupage sur LF seulement, comme dhsi_parser.py :
    `splitlines` couperait aussi sur des octets 0x85 ou 0x0c que l'ISO-8859-1 peut porter."""
    return [l[:-1] if l.endswith("\r") else l for l in texte.split("\n")]


_ap = argparse.ArgumentParser(description=__doc__,
                              formatter_class=argparse.RawDescriptionHelpFormatter)
_ap.add_argument("--corpus", required=True, help="dossier des sources du pack livre (fichiers .dhsi)")
_ap.add_argument("--objet", required=True, help="type d'objet a analyser (ex. champ, cadre)")
_ap.add_argument("--max-valeurs", type=int, default=12,
                 help="au-dela, seules les valeurs les plus frequentes sont listees (defaut 12)")
_a = _ap.parse_args()
if not os.path.isdir(_a.corpus):
    _ap.error("dossier introuvable : %s" % _a.corpus)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

CORPUS = _a.corpus
OBJ = _a.objet.lower()
MAXV = _a.max_valeurs
SEC = re.compile(r'^\s*\[([^\]]+)\]\s*$')
ATTR = re.compile(r'^\s*([A-Za-z0-9_]+)=(.*)$')

subs = Counter(); total = 0
keys = defaultdict(Counter)          # sous-section -> cle -> count
vals = defaultdict(Counter)          # (sous-section, cle) -> valeur -> count
files = Counter()

for fn in os.listdir(CORPUS):
    if not fn.lower().endswith('.dhsi'):
        continue
    with open(os.path.join(CORPUS, fn), encoding='iso-8859-1', newline='') as f:
        lines = decouper(f.read())
    in_o = False; cur = None; ind_o = 0
    for line in lines:
        m = SEC.match(line)
        if m:
            name = m.group(1).lower(); ind = len(line) - len(line.lstrip())
            if name == OBJ:
                in_o = True; ind_o = ind; total += 1; cur = None
                files[fn] += 1
                continue
            if in_o:
                if ind <= ind_o:
                    in_o = False; cur = None
                else:
                    cur = name; subs[name] += 1
            continue
        if in_o and cur:
            a = ATTR.match(line)
            if not a:
                continue
            k, v = a.group(1).lower(), a.group(2).strip()
            keys[cur][k] += 1
            if len(vals[(cur, k)]) < 200:
                vals[(cur, k)][v] += 1

print('=== %s : %d instances dans %d fichiers ===' % (OBJ, total, len(files)))
print('sous-sections:', dict(subs.most_common()))
for s in keys:
    print('\n[%s]' % s)
    for k, n in keys[s].most_common(25):
        vv = vals[(s, k)]
        if len(vv) <= MAXV:
            detail = ', '.join('%s x%d' % (v, c) for v, c in vv.most_common(MAXV))
        else:
            detail = '%d valeurs distinctes, top: %s' % (
                len(vv), ', '.join('%s x%d' % (v, c) for v, c in vv.most_common(4)))
        print('  %s (%d) : %s' % (k, n, detail))
print('\nfichiers exemples:', [f for f, _ in files.most_common(5)])
