#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Remet le FHSQL en service a l'etat de depart apres un echec de migration, et verifie que la base
est elle aussi a l'etat de depart (la restauration de la base reste a l'integrateur : .bak ou
fichiers MDF/LDF, voir reference/remise-etat-depart.md).

Regle : apres une erreur de synchronisation, on ne reprend pas depuis le FHSQL
intermediaire ; on restaure la base ET le FHSQL de depart, puis on relance la migration complete.

Etapes : (1) aucun processus Divalto en cours ; (2) copie du FHSQL courant dans
`<migration>\\FHSQL_apres_<horodatage>\\<BASE>` (reference, utile pour l'analyse) ; (3) `robocopy /MIR`
de `FHSQL_depart\\<BASE>` vers le dossier en service ; (4) controle par hachage ; (5) si --server :
empreinte du schema comparee a `etat_depart.json`.

    py reset_fhsql.py --migration-dir <migration> --base <BASE> --fhsql-dir C:\\divalto\\<BASE> [--server <SERVEUR\\INSTANCE>] [--dry-run]
Codes retour : 0 FHSQL remis et base a l'etat de depart, 1 base a restaurer (FHSQL remis), 2 erreur.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def hashes(d):
    out = {}
    for n in sorted(os.listdir(d)):
        p = os.path.join(d, n)
        if os.path.isfile(p):
            h = hashlib.md5()
            with open(p, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            out[n.lower()] = h.hexdigest()
    return out


def divalto_processes():
    out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
    return [l.split('","')[0].strip('"') for l in out.splitlines() if l.lower().startswith(('"xwpf.exe', '"xrtdiva.exe'))]


def plan(migration_dir, base, fhsql_dir, stamp=None):
    stamp = stamp or time.strftime("%Y%m%d%H%M%S")
    depart = os.path.join(migration_dir, "FHSQL_depart", base)
    save = os.path.join(migration_dir, "FHSQL_apres_%s" % stamp, base)
    return {"depart": depart, "sauvegarde_courant": save, "service": fhsql_dir,
            "etapes": ["robocopy /E %s -> %s" % (fhsql_dir, save), "robocopy /MIR %s -> %s" % (depart, fhsql_dir), "controle MD5 service = depart"]}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Remise du FHSQL a l'etat de depart")
    ap.add_argument("--migration-dir", required=True); ap.add_argument("--base", required=True)
    ap.add_argument("--fhsql-dir", required=True); ap.add_argument("--server", default=None)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    p = plan(a.migration_dir, a.base, a.fhsql_dir)
    if not os.path.isdir(p["depart"]) or not os.listdir(p["depart"]):
        print("ERREUR : FHSQL_depart absent ou vide : %s" % p["depart"], file=sys.stderr); return 2
    procs = divalto_processes()
    if procs:
        print("ERREUR : programmes Divalto en cours (%s) : fermer avant de toucher au FHSQL" % ", ".join(procs), file=sys.stderr); return 2
    for e in p["etapes"]:
        print(("[dry-run] " if a.dry_run else "") + e)
    if a.dry_run:
        return 0
    os.makedirs(p["sauvegarde_courant"], exist_ok=True)
    if subprocess.run(["robocopy", a.fhsql_dir, p["sauvegarde_courant"], "/E", "/NFL", "/NDL", "/NJH", "/NP"], capture_output=True).returncode >= 8:
        print("ERREUR : copie du FHSQL courant impossible", file=sys.stderr); return 2
    if subprocess.run(["robocopy", p["depart"], a.fhsql_dir, "/MIR", "/NFL", "/NDL", "/NJH", "/NP"], capture_output=True).returncode >= 8:
        print("ERREUR : remise du FHSQL de depart impossible", file=sys.stderr); return 2
    if hashes(a.fhsql_dir) != hashes(p["depart"]):
        print("ERREUR : FHSQL en service different de FHSQL_depart apres copie", file=sys.stderr); return 2
    print("FHSQL remis a l'etat de depart (%d fichiers identiques) ; copie de l'etat precedent : %s" % (len(hashes(a.fhsql_dir)), p["sauvegarde_courant"]))
    ref_path = os.path.join(a.migration_dir, "etat_depart.json")
    if a.server and os.path.isfile(ref_path):
        import sqlhelper
        ref = json.load(open(ref_path, encoding="utf-8"))
        try:
            fp = sqlhelper.fingerprint(a.server, a.base)
        except RuntimeError as e:
            print("base : empreinte impossible (%s)" % e); return 1
        if fp["empreinte"] == ref["empreinte"]:
            print("base a l'etat de depart : OUI (%d tables, %d colonnes)" % (fp["nb_tables"], fp["nb_colonnes"])); return 0
        print("base a l'etat de depart : NON (%d tables / %d colonnes, depart %d / %d) : restaurer la sauvegarde de la base avant de relancer (reference/remise-etat-depart.md)" % (
            fp["nb_tables"], fp["nb_colonnes"], ref["nb_tables"], ref["nb_colonnes"]))
        return 1
    print("base : non verifiee (passer --server, et etat_depart.json doit exister)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
