#!/usr/bin/env python3
"""
translate_keywords.py -- Traduit un texte conversationnel francais en symboles techniques DIVA.

Lit le lexique `reference/lexique-metier-technique.md` du skill et cherche chaque libelle
dans le texte, mot par mot (un mot du texte commence par le mot du libelle ; casse, accents et
pluriel ignores ; un mot outil ne suffit pas) pour extraire les symboles techniques candidats.

Usage :
    echo "quand j'active l'option tiers par etablissement ..." | py translate_keywords.py
    py translate_keywords.py --text "le zoom client ne montre plus rien"

Sortie JSON :
    {
      "concepts_detected": ["option dans le dossier", "tiers par etablissement", "zoom client"],
      "symbols_candidates": [
        {"concept": "...", "symbols": ["SOC.EntCodN(N)", ...], "priority": 1}
      ],
      "files_to_grep_first": ["a5rsrub.dhsq", "grtz002_sql.dhsp"]
    }
"""
import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path


def normalize(text):
    """Minuscules + retrait des accents + trim."""
    text = text.lower().strip()
    text = unicodedata.normalize('NFKD', text)
    return ''.join(c for c in text if not unicodedata.combining(c))


# Un nom de fichier source DIVA (joker compris), suivi ou non de `:ligne` ou `:debut-fin`.
FICHIER_SOURCE = re.compile(r'^([\w*.-]+\.dhs[pqfdie])(?::\d+(?:-\d+)?)?$', re.IGNORECASE)


def _cellules(line):
    """Les cellules d'une ligne de table Markdown, sans les `|` de bord."""
    return [c.strip() for c in line.strip().strip('|').split('|')]


def _concepts(cellule):
    """Les libelles d'une cellule de concept : chaque texte entre guillemets s'il y en a
    (`"a" / "b"`, `"a" (precision)`), sinon la cellule entiere."""
    entre = [c.strip() for c in re.findall(r'"([^"]+)"', cellule) if c.strip()]
    return entre or [cellule.strip('" ')]


def _symboles(cellule):
    """Les spans entre accents graves s'il y en a ; sinon la cellule decoupee sur `,` et `;`."""
    spans = [s.strip() for s in re.findall(r'`([^`]+)`', cellule) if s.strip()]
    if spans:
        return spans
    return [s.strip() for s in re.split(r'[,;]', cellule) if s.strip()]


def _fichiers(cellule):
    """Les fichiers sources DIVA cites entre accents graves dans une cellule « Fichier »."""
    return [m.group(1) for m in (FICHIER_SOURCE.match(s.strip()) for s in re.findall(r'`([^`]+)`', cellule)) if m]


def load_lexique(lexique_path):
    """Parse le lexique markdown et extrait les entrees (concept, symboles, fichiers).

    Les colonnes se lisent par l'EN-TETE de chaque table : la colonne dont l'en-tete contient
    « Symbole » porte les symboles (a defaut, la 2e : tables des symptomes et des situations),
    celle dont l'en-tete contient « Fichier » les fichiers a lire en premier. La ligne d'en-tete
    (celle que suit le separateur `|---|`) n'est pas une entree. Une cellule de concept
    `"a" / "b"` donne une entree par libelle entre guillemets."""
    if not lexique_path.exists():
        return []
    lignes = lexique_path.read_text(encoding='utf-8').splitlines()
    separateur = re.compile(r'^\s*\|[\s:|-]+\|\s*$')
    entries = []
    current_section = None
    col_sym, col_fic, dans_table = 1, None, False
    for i, line in enumerate(lignes):
        section_match = re.match(r'^##\s+(.+?)\s*$', line)
        if section_match:
            current_section = section_match.group(1).strip()
            dans_table = False
            continue
        if not line.lstrip().startswith('|'):
            dans_table = False
            continue
        if separateur.match(line):
            continue
        cellules = _cellules(line)
        suivante = lignes[i + 1] if i + 1 < len(lignes) else ''
        if separateur.match(suivante):          # en-tete d'une table
            entete = [c.lower() for c in cellules]
            col_sym = next((k for k, c in enumerate(entete) if k > 0 and 'symbole' in c), 1)
            col_fic = next((k for k, c in enumerate(entete) if k > 0 and 'fichier' in c), None)
            dans_table = True
            continue
        if not dans_table or len(cellules) < 2:
            continue
        symbols = _symboles(cellules[col_sym]) if col_sym < len(cellules) else []
        files = _fichiers(cellules[col_fic]) if col_fic is not None and col_fic < len(cellules) else []
        for concept in _concepts(cellules[0]):
            entries.append({
                'concept': concept,
                'symbols': symbols,
                'files': files,
                'section': current_section,
                'line': i + 1,
            })
    return entries


# Mots outils de quatre lettres ou plus : ils comptent dans un libelle, mais ne suffisent jamais a eux
# seuls -- « plus » et « dans » routaient une question sur « je ne vois plus les X dans le zoom ».
MOTS_OUTILS = (
    "alors apres aussi avant avec cela cette comme dans depuis donc elle elles encore entre etre "
    "fait faut leur leurs mais meme nous pendant peut plus pour quand quoi rien sans sont sous "
    "tous tout toute toutes tres vers vous"
).split()


def singulier(mot):
    """Un `s` final tombe sur un mot de plus de quatre lettres : « taxes » rencontre « taxe »."""
    return mot[:-1] if len(mot) > 4 and mot.endswith('s') else mot


def mots(texte):
    """Les mots d'un texte normalise (lettres, chiffres, souligne), au singulier ; une lettre seule
    (l', d', s') n'est pas un mot."""
    return [singulier(m) for m in re.findall(r'[a-z0-9_]+', normalize(texte)) if len(m) > 1]


VIDES = {singulier(m) for m in MOTS_OUTILS}


def jetons(concept):
    """Les jetons d'un libelle : chaque groupe separe par un blanc, en suite de mots. Un groupe compte
    s'il porte un mot de quatre lettres ou plus ; un groupe a trait d'union (« eco-contribution »)
    reste une suite, cherchee d'un seul tenant."""
    return [suite for suite in (mots(g) for g in normalize(concept).split())
            if suite and max(len(m) for m in suite) >= 4]


def present(suite, texte):
    """La suite apparait-elle d'un seul tenant dans le texte, chaque mot du texte COMMENCANT par le mot
    du libelle ? « taxe » trouve « taxes », « grise » trouve « grisee », « etab » trouve
    « etablissement » ; « syntaxe » ne contient plus « taxe », ni « opportunite » « unite »."""
    n = len(suite)
    return any(all(texte[i + k].startswith(suite[k]) for k in range(n)) for i in range(len(texte) - n + 1))


def match_concepts(text, lexique):
    """Detecte les concepts du lexique presents dans le texte : deux jetons du libelle trouves (un seul
    pour un libelle d'un jeton), dont au moins un qui n'est pas un mot outil."""
    texte = mots(text)
    matches = []
    for entry in lexique:
        toks = jetons(entry['concept'])
        if not toks:
            continue
        trouves = [t for t in toks if present(t, texte)]
        if len(trouves) >= min(2, len(toks)) and any(len(t) > 1 or t[0] not in VIDES for t in trouves):
            matches.append({
                'concept': entry['concept'],
                'symbols': entry['symbols'],
                'files': entry.get('files', []),
                'section': entry['section'],
                'line': entry.get('line'),
                'match_score': len(trouves) / len(toks),
            })
    matches.sort(key=lambda m: (-m['match_score'], m['concept'], m['line'] or 0))
    # Deux lignes de meme libelle sont deux entrees : aucune ne masque l'autre.
    seen = set()
    dedup = []
    for m in matches:
        key = (m['concept'], m['line'])
        if key not in seen:
            seen.add(key)
            dedup.append(m)
    return dedup


def pick_priority_files(matches):
    """Fichiers a grep en priorite : ceux de la colonne « Fichier » des concepts detectes, puis les
    symboles qui sont des fichiers sources DIVA."""
    priority = []
    for m in matches:
        priority.extend(m.get('files', []))
        for sym in m['symbols']:
            fm = FICHIER_SOURCE.match(sym)
            if fm:
                priority.append(fm.group(1))
    seen = set()
    out = []
    for f in priority:
        if f not in seen:
            seen.add(f)
            out.append(f)
    return out[:5]


def main():
    parser = argparse.ArgumentParser(description="Traduit un texte conversationnel en symboles DIVA candidats")
    parser.add_argument('--text', help="Texte a analyser (sinon stdin)")
    parser.add_argument('--lexique', help="Chemin du lexique (defaut: reference/lexique-metier-technique.md)")
    args = parser.parse_args()

    text = args.text or sys.stdin.read()
    if not text.strip():
        print(json.dumps({'error': 'empty input'}, ensure_ascii=False), file=sys.stderr)
        sys.exit(2)

    default_lexique = Path(__file__).resolve().parent.parent / 'reference' / 'lexique-metier-technique.md'
    lexique_path = Path(args.lexique) if args.lexique else default_lexique

    lexique = load_lexique(lexique_path)
    if not lexique:
        print(json.dumps({'error': 'lexique not loaded', 'path': str(lexique_path)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(3)

    matches = match_concepts(text, lexique)
    priority_files = pick_priority_files(matches)

    output = {
        'input_length': len(text),
        'lexique_entries_loaded': len(lexique),
        'concepts_detected': [m['concept'] for m in matches],
        'symbols_candidates': [
            {'concept': m['concept'], 'symbols': m['symbols'], 'section': m['section'], 'match_score': round(m['match_score'], 2)}
            for m in matches
        ],
        'files_to_grep_first': priority_files,
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
