#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Active ou restaure les implicites de migration dans `<sys>\\impltmp.txt`.

A5PMMAJ et xpsqlsynchro lisent les implicites du poste (`C:\\divalto\\sys\\impltmp.txt`) : le
repertoire d'installation, le dossier `scripts_std` (prioritaire sur `objets` du pack), la base et
les trois chemins du pack final doivent y figurer pendant la migration, puis les implicites du
projet doivent etre remis en place.

    py activate_implicites.py --migration-dir <migration> --activate     # sauvegarde l'actuel puis copie migration\\impltmp.txt
    py activate_implicites.py --migration-dir <migration> --restore      # remet la sauvegarde
    py activate_implicites.py --migration-dir <migration> --status

Garde-fous : si `<sys>\\impltmp.txt` est deja egal aux implicites de migration, l'activation ne
refait pas la sauvegarde (elle ecraserait la sauvegarde du projet par les implicites de migration).
"""
import argparse
import os
import shutil
import sys

BACKUP_NAME = "impltmp_sys_avant_migration.txt"


def read_lines(p):
    with open(p, "r", encoding="cp1252", errors="replace") as fh:
        return [l.rstrip("\r\n") for l in fh if l.strip()]


def same(a, b):
    return os.path.isfile(a) and os.path.isfile(b) and read_lines(a) == read_lines(b)


def activate(sys_dir, migration_dir, dry_run=False):
    sys_impl = os.path.join(sys_dir, "impltmp.txt")
    mig_impl = os.path.join(migration_dir, "impltmp.txt")
    backup = os.path.join(migration_dir, BACKUP_NAME)
    if not os.path.isfile(mig_impl):
        return 2, "implicites de migration absents : %s" % mig_impl
    if same(sys_impl, mig_impl):
        return 0, "deja actifs (sys = migration), sauvegarde inchangee : %s" % backup
    if os.path.isfile(sys_impl):
        if os.path.isfile(backup) and not same(backup, sys_impl):
            msg = "sauvegarde existante differente de sys : conservee telle quelle (%s)" % backup
        else:
            msg = "sauvegarde de sys -> %s" % backup
            if not dry_run:
                shutil.copy2(sys_impl, backup)
    else:
        msg = "pas d'impltmp.txt dans sys (rien a sauvegarder)"
    if not dry_run:
        shutil.copy2(mig_impl, sys_impl)
    return 0, msg + " ; migration -> sys (%d lignes)" % len(read_lines(mig_impl))


def restore(sys_dir, migration_dir, dry_run=False):
    sys_impl = os.path.join(sys_dir, "impltmp.txt")
    backup = os.path.join(migration_dir, BACKUP_NAME)
    if not os.path.isfile(backup):
        return 2, "sauvegarde absente : %s" % backup
    if same(sys_impl, backup):
        return 0, "deja restaures (sys = sauvegarde)"
    if not dry_run:
        shutil.copy2(backup, sys_impl)
    return 0, "sauvegarde -> sys (%d lignes)" % len(read_lines(backup))


def status(sys_dir, migration_dir):
    sys_impl = os.path.join(sys_dir, "impltmp.txt")
    mig_impl = os.path.join(migration_dir, "impltmp.txt")
    backup = os.path.join(migration_dir, BACKUP_NAME)
    if same(sys_impl, mig_impl):
        return "ACTIFS (sys = implicites de migration)"
    if same(sys_impl, backup):
        return "PROJET (sys = sauvegarde d'avant migration)"
    return "AUTRES (sys differe de la migration et de la sauvegarde)"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Implicites de migration : activer / restaurer")
    ap.add_argument("--sys-dir", default=r"C:\divalto\sys")
    ap.add_argument("--migration-dir", required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--activate", action="store_true"); g.add_argument("--restore", action="store_true"); g.add_argument("--status", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if a.status:
        print(status(a.sys_dir, a.migration_dir)); return 0
    rc, msg = (activate if a.activate else restore)(a.sys_dir, a.migration_dir, a.dry_run)
    print(("[dry-run] " if a.dry_run else "") + msg)
    print("etat :", status(a.sys_dir, a.migration_dir))
    return rc


if __name__ == "__main__":
    sys.exit(main())
