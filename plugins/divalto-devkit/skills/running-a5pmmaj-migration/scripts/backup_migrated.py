#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sauvegarde de la base migree et de son FHSQL, "fortement recommandee" par la procedure des que la
migration est terminee avec succes, pour ne plus avoir a la refaire si une etape post-migration
tourne mal.

- `BACKUP DATABASE ... WITH INIT, COMPRESSION, CHECKSUM` vers un chemin vu par le SERVEUR SQL
  (ex. `D:\\Backup\\<BASE>_x13_<date>.bak`), puis `RESTORE VERIFYONLY`.
- copie du dossier FHSQL en service dans `<migration>\\FHSQL_<label>\\<BASE>` (robocopy /MIR).

    py backup_migrated.py --server <SERVEUR\\INSTANCE> --base <BASE> --backup-path D:\\Backup\\<BASE>_x13.bak
        --fhsql-dir C:\\divalto\\<BASE> --migration-dir <migration> [--label x13_apres_migration] [--dry-run]
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sqlhelper  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description="Sauvegarde base migree + FHSQL")
    ap.add_argument("--server", required=True); ap.add_argument("--base", required=True)
    ap.add_argument("--backup-path", required=True, help="chemin du .bak tel que le serveur SQL le voit")
    ap.add_argument("--fhsql-dir", required=True); ap.add_argument("--migration-dir", required=True)
    ap.add_argument("--label", default="apres_migration"); ap.add_argument("--no-verify", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    b = a.base.replace("'", "''"); path = a.backup_path.replace("'", "''")
    sql_backup = "BACKUP DATABASE [%s] TO DISK = N'%s' WITH INIT, COMPRESSION, CHECKSUM" % (a.base, path)
    sql_verify = "RESTORE VERIFYONLY FROM DISK = N'%s' WITH CHECKSUM" % path
    sql_info = ("SELECT TOP 1 backup_finish_date, backup_size/1024/1024 AS mo, compressed_backup_size/1024/1024 AS mo_compresse "
                "FROM msdb.dbo.backupset WHERE database_name = '%s' ORDER BY backup_finish_date DESC" % b)
    dst = os.path.join(a.migration_dir, "FHSQL_%s" % a.label, a.base)
    print("1. " + sql_backup); print("2. " + ("(verification sautee)" if a.no_verify else sql_verify)); print("3. robocopy /MIR %s -> %s" % (a.fhsql_dir, dst))
    if a.dry_run:
        return 0
    try:
        sqlhelper.run_sql(a.server, "master", sql_backup, timeout=7200)
        if not a.no_verify:
            sqlhelper.run_sql(a.server, "master", sql_verify, timeout=3600)
        info = sqlhelper.run_one(a.server, "master", sql_info)
        if info:
            i = info[0]
            print("sauvegarde : %s, %s Mo (%s Mo compresses)%s" % (i["backup_finish_date"], round(float(i["mo"])), round(float(i["mo_compresse"])), "" if a.no_verify else ", VERIFYONLY OK"))
    except RuntimeError as e:
        print("ERREUR SQL :", e, file=sys.stderr); return 2
    os.makedirs(dst, exist_ok=True)
    rc = subprocess.run(["robocopy", a.fhsql_dir, dst, "/MIR", "/NFL", "/NDL", "/NJH", "/NP"], capture_output=True).returncode
    if rc >= 8:
        print("ERREUR : robocopy du FHSQL code %d" % rc, file=sys.stderr); return 2
    print("FHSQL copie : %s (%d fichiers)" % (dst, len([f for f in os.listdir(dst) if os.path.isfile(os.path.join(dst, f))])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
