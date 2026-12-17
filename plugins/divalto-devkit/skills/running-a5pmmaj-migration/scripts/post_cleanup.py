#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Nettoyage post-migration (doc "Scripts de nettoyage de la base migree") :

- tables de copie creees par XPSQL a chaque changement de colonne (`<table>_oldcolumns`, `<table>_old`) :
  seul moyen de retrouver les donnees d'une colonne supprimee -> a supprimer APRES la sauvegarde
  de la base migree ;
- journal de transactions (LDF) grossi par les synchros : reductible par DBCC SHRINKFILE quand la
  base est en mode de recuperation SIMPLE (en FULL il faut d'abord sauvegarder le journal) ;
- le fichier de donnees (MDF) n'est pas reduit : gain faible, index fragmentes (doc).

Le script inventorie, ecrit les deux scripts SQL dans `<post-dir>` (relisibles, rejouables), et
ne les execute qu'avec --apply. Refuse d'appliquer si aucune sauvegarde recente de la base n'est
enregistree dans msdb (--ignore-backup pour passer outre).

    py post_cleanup.py --server <SRV\\INST> --base <BASE> --post-dir <migration>\\post [--log-target-mo 512] [--apply]
Codes retour : 0 rien a faire ou applique, 1 nettoyage a faire (sans --apply), 2 erreur.
"""
import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sqlhelper  # noqa: E402

SQL_COPIES = ("SELECT t.name, p.rows FROM sys.tables t JOIN sys.partitions p ON p.object_id = t.object_id AND p.index_id IN (0,1) "
              "WHERE t.name LIKE '%oldcolumns%' OR t.name LIKE '%[_]old' ORDER BY t.name")
SQL_FILES = "SELECT name, type_desc, size*8/1024 AS taille_mo, FILEPROPERTY(name,'SpaceUsed')*8/1024 AS utilise_mo FROM sys.database_files"
SQL_LAST_BACKUP = "SELECT TOP 1 backup_finish_date FROM msdb.dbo.backupset WHERE database_name = '%s' AND type = 'D' ORDER BY backup_finish_date DESC"


def drop_script(base, copies, backup_info):
    lines = ["-- Suppression des tables de copie creees par XPSQL pendant la migration (%s)" % time.strftime("%Y-%m-%d"),
             "-- Base : %s ; derniere sauvegarde complete : %s" % (base, backup_info),
             "-- %d tables, %d lignes" % (len(copies), sum(int(r["rows"] or 0) for r in copies)), "SET NOCOUNT ON;"]
    for r in copies:
        lines.append("IF OBJECT_ID('dbo.[%s]', 'U') IS NOT NULL DROP TABLE dbo.[%s];  -- %s lignes" % (r["name"], r["name"], r["rows"]))
    lines.append("SELECT COUNT(*) AS tables_copie_restantes FROM sys.tables WHERE name LIKE '%oldcolumns%' OR name LIKE '%[_]old';")
    return "\n".join(lines) + "\n"


def shrink_script(base, log_name, target_mo, recovery):
    return "\n".join(["-- Reduction du journal de transactions apres migration (mode de recuperation %s)" % recovery,
                      "-- base %s, fichier %s, cible %d Mo" % (base, log_name, target_mo),
                      "CHECKPOINT;", "DBCC SHRINKFILE (N'%s', %d);" % (log_name, target_mo), SQL_FILES + ";"]) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Nettoyage post-migration : tables de copie XPSQL, journal")
    ap.add_argument("--server", required=True); ap.add_argument("--base", required=True)
    ap.add_argument("--post-dir", required=True, help="dossier des scripts SQL (ex. <migration>\\post)")
    ap.add_argument("--log-target-mo", type=int, default=512)
    ap.add_argument("--apply", action="store_true"); ap.add_argument("--ignore-backup", action="store_true")
    a = ap.parse_args(argv)
    try:
        copies = sqlhelper.run_one(a.server, a.base, SQL_COPIES)
        files = sqlhelper.run_one(a.server, a.base, SQL_FILES)
        st = sqlhelper.database_state(a.server, a.base)
        bk = sqlhelper.run_one(a.server, "master", SQL_LAST_BACKUP % a.base.replace("'", "''"))
    except RuntimeError as e:
        print("ERREUR :", e, file=sys.stderr); return 2
    backup_info = bk[0]["backup_finish_date"] if bk else "AUCUNE dans msdb"
    log = next((f for f in files if f["type_desc"] == "LOG"), None)
    print("tables de copie : %d (%d lignes)" % (len(copies), sum(int(r["rows"] or 0) for r in copies)))
    for f in files:
        print("  %-16s %-5s %6s Mo alloues, %6s Mo utilises" % (f["name"], f["type_desc"], f["taille_mo"], f["utilise_mo"]))
    print("mode de recuperation : %s ; derniere sauvegarde complete : %s" % (st["recovery_model_desc"] if st else "?", backup_info))
    os.makedirs(a.post_dir, exist_ok=True)
    todo = []
    if copies:
        p1 = os.path.join(a.post_dir, "01_drop_tables_copies_xpsql.sql")
        with open(p1, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(drop_script(a.base, copies, backup_info))
        todo.append(p1)
    if log and int(log["taille_mo"] or 0) > a.log_target_mo * 1.5:   # en deca, la reduction ne vaut pas le coup
        if st and st["recovery_model_desc"] != "SIMPLE":
            print("journal : base en %s, la reduction exige d'abord une sauvegarde du journal (ou le passage en SIMPLE) : non planifiee" % st["recovery_model_desc"])
        else:
            p2 = os.path.join(a.post_dir, "02_reduire_journal.sql")
            with open(p2, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(shrink_script(a.base, log["name"], a.log_target_mo, st["recovery_model_desc"] if st else "?"))
            todo.append(p2)
    if not todo:
        print("rien a nettoyer"); return 0
    print("scripts prepares :"); [print("  " + p) for p in todo]
    if not a.apply:
        print("(--apply pour executer)"); return 1
    if not bk and not a.ignore_backup:
        print("REFUS : aucune sauvegarde complete de la base dans msdb ; sauvegarder d'abord (backup_migrated.py) ou --ignore-backup", file=sys.stderr); return 2
    for p in todo:
        sql = open(p, encoding="utf-8").read()
        try:
            tables = sqlhelper.run_sql(a.server, a.base, sql, timeout=1800)
        except RuntimeError as e:
            print("KO %s : %s" % (os.path.basename(p), e), file=sys.stderr); return 2
        print("OK %s" % os.path.basename(p))
        for t in tables:
            for row in t[:6]:
                print("   ", row)
    return 0


if __name__ == "__main__":
    sys.exit(main())
