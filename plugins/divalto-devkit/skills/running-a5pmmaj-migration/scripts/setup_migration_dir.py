#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Constitue le REPERTOIRE DE MIGRATION et photographie
l'etat de depart :

- `<migration>\\FHSQL_depart\\<BASE>\\` : copie du dossier FHSQL en service (dictionnaires, fhsql.dhfi/.dhfd).
  Le dossier en service est souvent une JONCTION NTFS vers un dossier du depot du projet : la
  migration ecrira donc dans le depot ; cette copie est le seul etat de depart hors git.
- `<migration>\\scripts_std\\` : scripts du pack corriges (prioritaires via les implicites), `logs\\`.
- `<migration>\\impltmp.txt` : implicites de migration (repertoire d'installation, scripts_std, base, sys, pack).
- copie de travail du repertoire d'installation (`robocopy /MIR`), a refaire avant chaque lancement.
- controle "scripts du cheminement presents dans objets du pack" (installationSql.txt vs dossier objets).
- `<migration>\\etat_depart.json` : empreinte du schema SQL (nb tables, nb colonnes, sha1) pour
  verifier plus tard qu'une base restauree est bien a l'etat de depart (`reset_fhsql.py`).

    py setup_migration_dir.py --migration-dir <projet>\\migration --base <BASE> --fhsql-dir C:\\divalto\\<BASE>
        --install-dir <projet>\\migration\\install\\erpdivalto --work-copy C:\\divalto\\migration\\<BASE>\\install
        --impl-install /divalto/migration/<BASE>/install/erpdivalto/ --impl-scripts /specifs/<projet>/migration/scripts_std/
        --pack v2026_erpX13_sp223c --objets-dir "<racine Harmony>\\Objets\\v2026_erpX13_sp223c"
        --versions X6,X7,X8,X9,X10,X11,X12,X13 --server <SERVEUR\\INSTANCE> [--dry-run] [--json]
"""
import argparse
import json
import os
import re
import stat
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

RE_SCRIPT = re.compile(r"<ORDRE>\s*(\d+)\s*<VERSION>\s*([^<\s]+)\s*<SCRIPT>\s*([^<\s]+)", re.I)


def is_junction(path):
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return bool(getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def build_impltmp(impl_install, impl_scripts, base, pack, sys_impl="/Divalto/sys/", impl_sql_corriges=None):
    """Les sept lignes d'implicites de migration, dans l'ordre de la procedure (scripts_std avant le pack).

    A5PMMAJ prend le premier script trouve dans l'ordre des implicites. Avec `impl_sql_corriges`
    (scripts corriges par checking-sql-migration-overloads, laisses dans leur dossier), une huitieme
    ligne s'insere apres scripts_std -- une correction manuelle apres plantage garde la main -- et
    avant le pack.
    """
    def dossier(c):
        return c if c.endswith("/") else c + "/"
    lignes = [dossier(impl_install), dossier(impl_scripts)]
    if impl_sql_corriges:
        lignes.append(dossier(impl_sql_corriges))
    return lignes + ["//localhost/%s" % base, sys_impl,
                     "/sources/%s/" % pack, "/objets/%s/" % pack, "/fichiers/%s/" % pack]


def scripts_of_versions(installation_sql, versions):
    """Scripts declares dans installationSql.txt pour les versions donnees (ordre du fichier)."""
    # accepte les libelles (x.13, X.13) comme les noms de dossier (X13) : on compare sans le point
    wanted = {v.replace(".", "").lower() for v in versions}
    out = []
    with open(installation_sql, "r", encoding="cp1252", errors="replace") as fh:
        for line in fh:
            m = RE_SCRIPT.search(line)
            if m and m.group(2).replace(".", "").lower() in wanted:
                out.append((m.group(2), int(m.group(1)), m.group(3)))
    return out


def check_scripts(installation_sql, versions, objets_dir):
    scripts = scripts_of_versions(installation_sql, versions)
    present = {f.lower() for f in os.listdir(objets_dir)} if os.path.isdir(objets_dir) else set()
    missing = [(v, o, s) for v, o, s in scripts if s.lower() not in present]
    return {"nb_scripts": len(scripts), "manquants": missing}


def robocopy(src, dst, mirror=False, dry_run=False):
    args = ["robocopy", src, dst, "/MIR" if mirror else "/E", "/NFL", "/NDL", "/NJH", "/NP"]
    if dry_run:
        args.append("/L")
    p = subprocess.run(args, capture_output=True, text=True)
    return p.returncode  # < 8 = succes


def main(argv=None):
    ap = argparse.ArgumentParser(description="Repertoire de migration A5PMMAJ")
    ap.add_argument("--migration-dir", required=True); ap.add_argument("--base", required=True)
    ap.add_argument("--fhsql-dir", required=True, help="dossier FHSQL en service (ex. C:\\divalto\\<BASE>)")
    ap.add_argument("--install-dir", required=True, help="repertoire d'installation prepare (...\\install\\erpdivalto)")
    ap.add_argument("--work-copy", default=None, help="copie de travail (parent de erpdivalto), ex. C:\\divalto\\migration\\<BASE>\\install")
    ap.add_argument("--impl-install", required=True, help="chemin Harmony de la copie de travail (/divalto/migration/<BASE>/install/erpdivalto/)")
    ap.add_argument("--impl-scripts", required=True, help="chemin Harmony de scripts_std (/specifs/<projet>/migration/scripts_std/)")
    ap.add_argument("--impl-sql-corriges", default=None,
                    help="chemin Harmony des scripts corriges par checking-sql-migration-overloads "
                         "(/specifs/<projet>/out/migration/sql-corriges/) : ajoute aux implicites, avant le pack")
    ap.add_argument("--pack", required=True, help="dossier du pack final (v2026_erpX13_sp223c)")
    ap.add_argument("--objets-dir", default=None, help="dossier objets du pack (controle des scripts)")
    ap.add_argument("--versions", default=None, help="versions du cheminement (X6,X7,...) pour le controle des scripts")
    ap.add_argument("--server", default=None, help="SERVEUR\\INSTANCE : empreinte du schema dans etat_depart.json")
    ap.add_argument("--refresh-fhsql", action="store_true", help="refaire FHSQL_depart meme s'il existe")
    ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    res = {"migration_dir": a.migration_dir, "actions": [], "avertissements": []}
    mig = a.migration_dir
    for sub in ("scripts_std", "logs"):
        d = os.path.join(mig, sub)
        if not os.path.isdir(d):
            res["actions"].append("mkdir %s" % d)
            if not a.dry_run:
                os.makedirs(d, exist_ok=True)

    # FHSQL de depart
    if is_junction(a.fhsql_dir):
        res["avertissements"].append("%s est une jonction NTFS : la migration ecrira dans le dossier cible (depot du projet ?) ; FHSQL_depart est l'etat de depart de reference" % a.fhsql_dir)
    depart = os.path.join(mig, "FHSQL_depart", a.base)
    if os.path.isdir(depart) and os.listdir(depart) and not a.refresh_fhsql:
        res["avertissements"].append("FHSQL_depart existe deja, conserve (--refresh-fhsql pour le refaire) : %s" % depart)
    else:
        res["actions"].append("robocopy /E %s -> %s" % (a.fhsql_dir, depart))
        if not a.dry_run:
            os.makedirs(depart, exist_ok=True)
            rc = robocopy(a.fhsql_dir, depart)
            if rc >= 8:
                res["avertissements"].append("robocopy FHSQL_depart code %d" % rc)
    res["fhsql_depart"] = depart

    # implicites
    impl = build_impltmp(a.impl_install, a.impl_scripts, a.base, a.pack, impl_sql_corriges=a.impl_sql_corriges)
    impl_path = os.path.join(mig, "impltmp.txt")
    res["actions"].append("ecrire %s (%d lignes)" % (impl_path, len(impl)))
    res["impltmp"] = impl
    if not a.dry_run:
        with open(impl_path, "w", encoding="cp1252", newline="\r\n") as fh:
            fh.write("\n".join(impl) + "\n")

    # copie de travail
    if a.work_copy:
        dst = os.path.join(a.work_copy, os.path.basename(a.install_dir.rstrip("\\/")))
        res["actions"].append("robocopy /MIR %s -> %s" % (a.install_dir, dst))
        if not a.dry_run:
            rc = robocopy(a.install_dir, dst, mirror=True)
            if rc >= 8:
                res["avertissements"].append("robocopy copie de travail code %d" % rc)
        res["work_copy"] = dst

    # scripts du cheminement
    inst = os.path.join(a.install_dir, "installationSql.txt")
    if a.versions and a.objets_dir and os.path.isfile(inst):
        chk = check_scripts(inst, [v.strip() for v in a.versions.split(",") if v.strip()], a.objets_dir)
        res["scripts"] = chk
        if chk["manquants"]:
            res["avertissements"].append("%d scripts du cheminement absents de %s (fix ou SP different du pack local ?)" % (len(chk["manquants"]), a.objets_dir))

    # empreinte de la base
    if a.server and not a.dry_run:
        import sqlhelper
        try:
            fp = sqlhelper.fingerprint(a.server, a.base)
            fp.update({"base": a.base, "serveur": a.server, "fhsql_depart": depart})
            with open(os.path.join(mig, "etat_depart.json"), "w", encoding="utf-8") as fh:
                json.dump(fp, fh, ensure_ascii=False, indent=2)
            res["etat_depart"] = fp
        except RuntimeError as e:
            res["avertissements"].append("empreinte SQL impossible : %s" % e)

    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(("[dry-run] " if a.dry_run else "") + "repertoire de migration : " + mig)
        for x in res["actions"]:
            print("  - " + x)
        if "scripts" in res:
            print("scripts du cheminement : %d, manquants : %d" % (res["scripts"]["nb_scripts"], len(res["scripts"]["manquants"])))
            for v, o, s in res["scripts"]["manquants"]:
                print("    manquant %s ordre %d : %s" % (v, o, s))
        if "etat_depart" in res:
            print("empreinte de depart : %(nb_tables)d tables, %(nb_colonnes)d colonnes, %(empreinte)s" % res["etat_depart"])
        for w in res["avertissements"]:
            print("AVERTISSEMENT : " + w)
    return 1 if res["avertissements"] and any("absents" in w or "code" in w for w in res["avertissements"]) else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # JSON accentue lu en UTF-8 par l'appelant
    sys.exit(main())
