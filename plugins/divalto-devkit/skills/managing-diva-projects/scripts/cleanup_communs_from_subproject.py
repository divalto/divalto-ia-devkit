#!/usr/bin/env python3
"""Retire des entrees temporaires de [fichiers] d'un .dhps.

Cas d'usage : apres compilation reussie d'un sous-projet, nettoyer les fichiers
de [communs] qui avaient ete pousses temporairement dans [fichiers] pour
contourner le piege "xwin7 -sousproject ne recompile pas les .dhsd en
[communs] du .dhpt parent".

Usage :
    py cleanup_communs_from_subproject.py --path "gt_zoom race chien.dhps" \\
        --remove gtfdd.dhsd --remove gtpmficsql.dhsp

Comportement :
- Lit le .dhps en ISO-8859-1
- Localise la section [fichiers]
- Supprime les lignes `fic="<X>"," "` dont X match une valeur de --remove
  (match case-insensitive, sur le basename)
- Sauvegarde le .dhps en `<fichier>.devkit.bak` avant ecriture (cachee sous Windows, glissante :
  une seule par fichier, `backup_replaced` dit si elle en remplace une). Un nom propre au devkit :
  une copie `<fichier>.bak` faite a la main n'est jamais touchee. Si la sauvegarde echoue, ou si
  le .dhps est en lecture seule : refus, rien n'est ecrit
- Reecrit en ISO-8859-1 + CRLF

Sortie JSON : {path, removed[], kept[], lines_before, lines_after, backup, backup_replaced}
Exit codes : 0 = succes (au moins 1 ligne retiree ou rien a retirer),
             1 = erreur utilisateur, 2 = erreur interne
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path


FIC_LINE_RE = re.compile(r'^\s*fic\s*=\s*"([^"]+)"', re.IGNORECASE)
SECTION_RE = re.compile(r'^\s*\[([a-zA-Z_]+)\]\s*$')

# Nom des sauvegardes du devkit (meme regle que writing-diva-files) : un nom a lui, pour ne
# jamais toucher une copie `<fichier>.bak` faite a la main par le collaborateur.
SUFFIXE_SAUVEGARDE = ".devkit.bak"


def _cacher(path):
    """Attribut « cache » Windows sur la sauvegarde (sans effet ailleurs, jamais bloquant)."""
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetFileAttributesW(str(path), 0x02)  # FILE_ATTRIBUTE_HIDDEN
    except Exception:
        pass


def sauvegarder(path: Path, raw: bytes):
    """Pose `<fichier>.devkit.bak` (les octets lus) avant la reecriture. Glissante : l'ancienne
    sauvegarde du devkit est retiree avant, Windows refusant de reecrire un fichier cache. Rend
    (chemin, remplacee). Refus (RuntimeError) si le fichier est en lecture seule ou si la copie
    echoue : reecrire sans filet est le scenario que la sauvegarde couvre."""
    if not os.access(path, os.W_OK):
        raise RuntimeError(f"{path} est en lecture seule -- rien n'est ecrit, le fichier et sa "
                           f"sauvegarde precedente sont intacts. Lever la lecture seule, puis "
                           f"relancer.")
    backup = Path(str(path) + SUFFIXE_SAUVEGARDE)
    remplacee = os.path.lexists(backup)
    try:
        if remplacee:
            os.remove(backup)
        backup.write_bytes(raw)
    except OSError as exc:
        raise RuntimeError(f"sauvegarde impossible ({exc}) -- rien n'est ecrit, le fichier est "
                           f"intact.")
    _cacher(backup)
    return backup, remplacee


def cleanup_subproject(path: Path, to_remove: list[str]) -> dict:
    raw = path.read_bytes()
    try:
        text = raw.decode("iso-8859-1")
    except UnicodeDecodeError as exc:
        raise RuntimeError(f"Decodage ISO-8859-1 echoue : {exc}")

    # Decoupe sur LF (CRLF compris) seulement : splitlines() coupait aussi sur 0x85, et la
    # reecriture remplacait l'octet par un saut de ligne (#746).
    lines = text.replace("\r\n", "\n").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    to_remove_lower = {x.lower() for x in to_remove}

    in_fichiers = False
    new_lines: list[str] = []
    removed: list[str] = []
    kept: list[str] = []

    for line in lines:
        section_match = SECTION_RE.match(line)
        if section_match:
            in_fichiers = section_match.group(1).lower() == "fichiers"
            new_lines.append(line)
            continue

        if in_fichiers:
            fic_match = FIC_LINE_RE.match(line)
            if fic_match:
                fic_value = fic_match.group(1)
                basename = fic_value.split("\\")[-1].split("/")[-1].lower()
                if basename in to_remove_lower:
                    removed.append(fic_value)
                    continue
                kept.append(fic_value)

        new_lines.append(line)

    backup, remplacee = None, False
    if removed:
        # Sauvegarde avant ecriture : refus si elle ne peut pas etre posee
        backup, remplacee = sauvegarder(path, raw)
        # Reecrire en ISO-8859-1 + CRLF
        new_text = "\r\n".join(new_lines) + "\r\n"
        path.write_bytes(new_text.encode("iso-8859-1"))

    return {
        "path": str(path),
        "removed": removed,
        "kept": kept,
        "lines_before": len(lines),
        "lines_after": len(new_lines),
        "backup": str(backup) if backup else None,
        "backup_replaced": remplacee,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--path", required=True, help="Chemin du .dhps a nettoyer")
    ap.add_argument(
        "--remove",
        action="append",
        default=[],
        required=True,
        metavar="FICHIER",
        help="Fichier (basename) a retirer de [fichiers], repetable. "
             "Ex : --remove gtfdd.dhsd --remove gtpmficsql.dhsp",
    )
    args = ap.parse_args()

    path = Path(args.path)
    if not path.exists():
        print(f"Fichier introuvable : {path}", file=sys.stderr)
        sys.exit(1)
    if not path.suffix.lower() == ".dhps":
        print(f"Avertissement : le fichier n'a pas l'extension .dhps : {path}",
              file=sys.stderr)

    try:
        report = cleanup_subproject(path, args.remove)
    except RuntimeError as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        sys.exit(2)

    json.dump(report, sys.stdout, indent=2, ensure_ascii=False)
    print()
    return 0


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
