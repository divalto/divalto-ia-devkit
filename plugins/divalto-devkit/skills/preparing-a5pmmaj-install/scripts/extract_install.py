#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Extrait une archive de repertoire d'installation A5PMMAJ (`install_p223c_f4.7z` ou `.zip`) dans
le dossier de migration, puis localise `installationSql.txt` et les dossiers de version.

L'archive livree par Divalto contient un unique dossier racine `install\\erpdivalto\\` avec
`installationSql.txt`, `installation.txt` et un dossier `Version<V>` par version (standard
`.dhsd`, `.dhfd`, `.dhfi`). Le nom de l'archive porte le numero de PACK (p223c_f4), pas la version
UX : la correspondance est dans l'en-tete de `installationSql.txt` (`<VERSIONUX>x.13<PACK>223`).

`.7z` : necessite 7-Zip (`--sevenzip`, defaut `C:\\Program Files\\7-Zip\\7z.exe`). `.zip` : zipfile.

Usage :
    py extract_install.py --archive "\\\\serveur\\...\\install_p223c_f4.7z" --dest <projet>\\migration
    py extract_install.py --dest <projet>\\migration            (deja extrait : localise seulement)
Sortie JSON : install_dir, installation_sql, versions, nb_fichiers, duree_sec.
Codes retour : 0 ok, 2 erreur (archive, 7-Zip, installationSql.txt introuvable).
"""
import argparse
import json
import os
import subprocess
import sys
import time
import zipfile

DEFAULT_7Z = r"C:\Program Files\7-Zip\7z.exe"


def locate_install(dest):
    """Premier `installationSql.txt` sous dest (largeur d'abord) -> (install_dir, chemin)."""
    queue = [dest]
    while queue:
        cur = queue.pop(0)
        try:
            entries = sorted(os.listdir(cur))
        except OSError:
            continue
        if "installationSql.txt" in entries:
            return cur, os.path.join(cur, "installationSql.txt")
        for e in entries:
            p = os.path.join(cur, e)
            if os.path.isdir(p):
                queue.append(p)
    return None, None


def extract(archive, dest, sevenzip=DEFAULT_7Z):
    os.makedirs(dest, exist_ok=True)
    ext = os.path.splitext(archive)[1].lower()
    if ext == ".zip":
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(dest)
        return
    if not os.path.isfile(sevenzip):
        raise FileNotFoundError("7-Zip introuvable (%s) : necessaire pour %s" % (sevenzip, ext))
    proc = subprocess.run([sevenzip, "x", "-y", "-o" + dest, archive], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError("7-Zip a echoue (code %d) : %s" % (proc.returncode, (proc.stderr or proc.stdout).strip()[-500:]))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Extraction et reperage d'un repertoire d'installation A5PMMAJ")
    parser.add_argument("--archive", default=None, help="archive .7z ou .zip (chemin local ou UNC)")
    parser.add_argument("--dest", required=True, help="dossier de migration (extraction dedans)")
    parser.add_argument("--sevenzip", default=DEFAULT_7Z)
    args = parser.parse_args(argv)

    start = time.time()
    if args.archive:
        if not os.path.isfile(args.archive):
            print("ERREUR : archive introuvable : %s" % args.archive, file=sys.stderr)
            return 2
        try:
            extract(args.archive, args.dest, args.sevenzip)
        except (FileNotFoundError, RuntimeError, zipfile.BadZipFile) as exc:
            print("ERREUR : %s" % exc, file=sys.stderr)
            return 2
    install_dir, sql = locate_install(args.dest)
    if not install_dir:
        print("ERREUR : aucun installationSql.txt sous %s" % args.dest, file=sys.stderr)
        return 2
    versions = sorted(e[len("Version"):] for e in os.listdir(install_dir)
                      if e.startswith("Version") and os.path.isdir(os.path.join(install_dir, e)))
    nb_files = sum(len(f) for _, _, f in os.walk(install_dir))
    inst_txt = os.path.join(install_dir, "installation.txt")
    print(json.dumps({
        "archive": args.archive, "install_dir": install_dir, "installation_sql": sql,
        "installation_txt": inst_txt if os.path.isfile(inst_txt) else None,
        "versions": versions, "nb_fichiers": nb_files, "duree_sec": round(time.time() - start, 1),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # JSON accentue lu en UTF-8 par l'appelant
    sys.exit(main())
