#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lit le journal d'A5PMMAJ_SQL (`<DivaltoLog>\\a5pmmaj_sql_AAAAMMJJhhmmss.log`) et en tire un etat :
versions synchronisees, scripts executes, scripts en erreur, fin et verdict.

Format du journal : lignes "JJ/MM/AAAA hh:mm:ss <message>". Messages utiles : "Migration d'une version
X vers une version Y", "Synchronisation reussie vers .../versionxNN", "===> Erreur ... lors de la
synchronisation", "Script <chemin> execute avec succes" (ligne doublee), "mise a niveau de la
compatibilite SQL execute avec succes", "Migration terminee avec succes", "*** Fin du programme ***".
Le journal n'est ecrit qu'aux evenements : pendant une synchronisation il peut rester muet 5 a 10
minutes, ce n'est pas un blocage (voir reference/journal-a5pmmaj.md).

Usage :
    py watch_a5pmmaj.py                        # dernier journal, etat courant
    py watch_a5pmmaj.py --follow               # suit jusqu'a la fin du programme
    py watch_a5pmmaj.py --file <log> --json
Codes retour : 0 terminee avec succes, 1 terminee avec erreurs ou non terminee, 2 journal absent.
"""
import argparse
import glob
import json
import os
import re
import sys
import time

LOG_DIR = r"C:\divalto\DivaltoLog"
RE_LINE = re.compile(r"^(\d\d/\d\d/\d{4} \d\d:\d\d:\d\d)\s+(.*)$")


def latest_log(log_dir=LOG_DIR):
    files = sorted(glob.glob(os.path.join(log_dir, "a5pmmaj_sql_*.log")))
    return files[-1] if files else None


def parse(path):
    st = {"fichier": path, "debut": None, "fin": None, "de": None, "vers": None, "chemins": {},
          "synchros_ok": [], "synchros_ko": [], "scripts_ok": 0, "scripts_ko": [], "termine": False,
          "succes": None, "erreurs": [], "derniere_ligne": None, "nb_lignes": 0, "compatibilite_ok": 0}
    last_script_line = None
    with open(path, "r", encoding="cp1252", errors="replace") as fh:
        for raw in fh:
            line = raw.rstrip("\r\n")
            if not line.strip():
                continue
            st["nb_lignes"] += 1
            m = RE_LINE.match(line)
            ts, msg = (m.group(1), m.group(2).strip()) if m else (None, line.strip())
            st["derniere_ligne"] = (ts, msg)
            low = msg.lower()
            if "début du programme" in low or "debut du programme" in low:
                st["debut"] = ts
            elif "fin du programme" in low:
                st["fin"] = ts; st["termine"] = True
            elif low.startswith("migration d'une version"):
                mm = re.search(r"version\s+(\S+)\s+vers une version\s+(\S+)", msg)
                if mm:
                    st["de"], st["vers"] = mm.group(1), mm.group(2)
            elif low.startswith("chemin du dossier"):
                k, _, v = msg.partition(" : ")
                st["chemins"][k.strip()] = v.strip()
            elif "synchronisation réussie" in low or "synchronisation reussie" in low:
                v = re.search(r"/version(\w+)\s*$", low)
                if v and (not st["synchros_ok"] or st["synchros_ok"][-1] != v.group(1).upper()):
                    st["synchros_ok"].append(v.group(1).upper())
            elif "synchronisation" in low and ("erreur" in low or "échec" in low or "echec" in low or "abandon" in low):
                st["synchros_ko"].append(msg)
            elif low.startswith("script ") and ("exécuté avec succès" in low or "execute avec succes" in low):
                if msg != last_script_line:          # la ligne est doublee dans le journal
                    st["scripts_ok"] += 1
                last_script_line = msg
            elif low.startswith("script ") or low.startswith("scripts sql ") or low.startswith("===> erreur lors de l'exécution du programme"):
                if "succès" not in low and "succes" not in low and ("erreur" in low or "échec" in low or "echec" in low):
                    if msg not in st["scripts_ko"]:
                        st["scripts_ko"].append(msg)
            elif "compatibilité sql exécuté avec succès" in low or "compatibilite sql execute avec succes" in low:
                st["compatibilite_ok"] += 1
            elif "migration terminée avec succès" in low or "migration terminee avec succes" in low:
                st["succes"] = True
            elif "erreur" in low or "échec" in low or "echec" in low or "error" in low:
                if msg not in st["erreurs"]:
                    st["erreurs"].append(msg)
    if st["termine"] and st["succes"] is None:
        st["succes"] = False
    return st


def etat(st):
    if st["succes"]:
        return "TERMINEE AVEC SUCCES"
    if st["termine"] and st["de"] is None:
        return "PROGRAMME FERME SANS LANCER DE MIGRATION"
    if st["termine"]:
        return "TERMINEE AVEC ERREURS"
    return "EN COURS"


def summary(st):
    out = ["journal : %s (%d lignes)" % (st["fichier"], st["nb_lignes"]),
           "migration : %s vers %s | debut %s | fin %s" % (st["de"], st["vers"], st["debut"], st["fin"] or "(en cours)")]
    for k, v in st["chemins"].items():
        out.append("  %s : %s" % (k, v))
    out.append("synchros reussies : %s | synchros en echec : %d" % (st["synchros_ok"], len(st["synchros_ko"])))
    out.append("scripts executes avec succes : %d | scripts en erreur : %d" % (st["scripts_ok"], len(st["scripts_ko"])))
    for e in st["synchros_ko"][:10]:
        out.append("  SYNCHRO KO : " + e)
    for e in st["scripts_ko"][:30]:
        out.append("  SCRIPT KO : " + e)
    for e in st["erreurs"][:20]:
        out.append("  ERREUR : " + e)
    if st["derniere_ligne"]:
        out.append("derniere ligne : %s %s" % st["derniere_ligne"])
    out.append("etat : %s" % etat(st))
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Suivi du journal A5PMMAJ_SQL")
    ap.add_argument("--file", default=None, help="journal a lire (defaut : le plus recent de --log-dir)")
    ap.add_argument("--log-dir", default=LOG_DIR)
    ap.add_argument("--follow", action="store_true", help="suivre jusqu'a la fin du programme")
    ap.add_argument("--interval", type=int, default=30, help="secondes entre deux lectures en --follow")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    path = args.file or latest_log(args.log_dir)
    if not path or not os.path.isfile(path):
        print("ERREUR : aucun journal a5pmmaj_sql_*.log dans %s" % args.log_dir, file=sys.stderr)
        return 2
    while True:
        st = parse(path)
        if args.json:
            st["etat"] = etat(st)
            print(json.dumps(st, ensure_ascii=False, indent=2))
        else:
            print(summary(st)); print("-" * 60)
        if not args.follow or st["termine"]:
            break
        time.sleep(args.interval)
    return 0 if st["succes"] else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # JSON accentue lu en UTF-8 par l'appelant
    sys.exit(main())
