#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Matrice de compatibilite : chaque surcharge de dictionnaire contre le standard de chaque version
du cheminement (repertoire d'installation A5PMMAJ), via xwin7 fusiondico.

Pour chaque version (dossier Version<V>) et chaque surcharge `<dico>u.dhsd`, copie le standard
`<dico>.dhsd` et la surcharge (+ `.dhdt`, cree vide s'il manque) dans `<work>\\Version<V>\\`, lance
le controle (xwin_fusiondico.run_control) et collecte le verdict. Produit un rapport markdown, un
JSON, et la liste des RUPTURES : pour chaque dico, la premiere version ou le verdict passe de OK a
KO (c'est la version a partir de laquelle une variante corrigee de la surcharge est necessaire).
Un controle INDETERMINE (xwin7 n'a rien prouve) n'est jamais une rupture ; une rupture qui suit
une version INDETERMINE la signale (`indeterminees_avant`) : la vraie rupture peut y etre.

Le dossier des surcharges peut etre le dossier de version lui-meme (`--surcharge-dir <install>\\VersionX7`
avec `--versions X7`) : c'est le controle final, la surcharge etant lue a cote du standard
exactement comme le fera A5PMMAJ.

Usage :
    py check_overloads_matrix.py --install-dir <...>\\erpdivalto --versions X6,X7,X8 \\
        --surcharge-dir <projet>\\fichiers --work-dir <migration>\\controle_dicos \\
        --project "<...>.dhpt" --profile <profil> [--dicos gtfdd,a5dd] [--report rapport_controle_dicos.md] [--json <fichier json>]
Codes retour : 0 tout OK, 1 au moins un controle non OK (KO, INDETERMINE, TIMEOUT, STD ABSENT...),
2 erreur d'entree.
"""
import argparse
import json
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xwin_fusiondico import run_control, DEFAULT_XWIN7  # noqa: E402


def list_dicos(surcharge_dir):
    names = []
    for f in sorted(os.listdir(surcharge_dir)):
        if f.lower().endswith("u.dhsd"):
            names.append(f[:-len("u.dhsd")])
    return names


def compute_ruptures(results, versions, dicos):
    """Pour chaque dico : premiere version KO precedee d'un OK (ou KO des la premiere version).

    Les versions INDETERMINE entre la derniere OK et la rupture sont rendues dans
    `indeterminees_avant` (cle absente s'il n'y en a pas).
    """
    ruptures = {}
    for d in dicos:
        prev_ok, indet = None, []
        for v in versions:
            r = next((x for x in results if x["version"] == v and x["dico"] == d), None)
            if r is None:
                continue
            if r["statut"] == "OK":
                prev_ok, indet = v, []
            elif r["statut"] == "INDETERMINE":
                indet.append(v)
            elif r["statut"] == "KO":
                ruptures[d] = {"version": v, "derniere_ok": prev_ok}
                if indet:
                    ruptures[d]["indeterminees_avant"] = indet
                break
    return ruptures


def _indet(rup):
    v = rup.get("indeterminees_avant")
    return " ; %s INDETERMINE : la rupture peut y etre" % ", ".join(v) if v else ""


def write_report(path, results, versions, dicos, install_dir, surcharge_dir, duration, ruptures):
    lines = ["# Controle des surcharges de dictionnaire contre le standard de chaque version", ""]
    lines.append("Genere le %s. Repertoire d'installation : `%s`. Surcharges : `%s`. Duree totale : %d s."
                 % (time.strftime("%Y-%m-%d %H:%M"), install_dir, surcharge_dir, duration))
    lines.append("")
    lines.append("| Dictionnaire | " + " | ".join(versions) + " |")
    lines.append("| --- | " + " | ".join("---" for _ in versions) + " |")
    for d in dicos:
        cells = []
        for v in versions:
            r = next((x for x in results if x["version"] == v and x["dico"] == d), None)
            if r is None:
                cells.append("")
            elif r["statut"] == "KO":
                cells.append("KO (%d)" % r["nb_erreurs"])
            elif r["statut"] == "OK" and r["nb_erreurs"]:
                cells.append("OK, %d info" % r["nb_erreurs"])
            else:
                cells.append(r["statut"])
        lines.append("| %su | %s |" % (d, " | ".join(cells)))
    lines.append("")
    if ruptures:
        lines.append("## Ruptures (version a partir de laquelle une variante corrigee est necessaire)")
        lines.append("")
        for d, rup in ruptures.items():
            lines.append("- `%su` : KO a partir de %s (derniere version OK : %s%s)"
                         % (d, rup["version"], rup["derniere_ok"] or "aucune", _indet(rup)))
        lines.append("")
    ko = [r for r in results if r["statut"] != "OK"]
    if not ko:
        lines.append("Aucune erreur : toutes les surcharges sont compatibles avec toutes les versions controlees.")
    else:
        lines.append("## Detail des anomalies")
        for r in ko:
            lines.append("")
            lines.append("### Version %s, %su : %s" % (r["version"], r["dico"], r["statut"]))
            for e in r["erreurs"]:
                lines.append("- " + e)
            if r.get("motif"):
                lines.append("- " + r["motif"])
            if r.get("journal"):
                lines.append("- Journal : `%s`" % r["journal"])
    infos = [r for r in results if r["statut"] == "OK" and (r["nb_erreurs"] or r["nb_boites"])]
    if infos:
        lines.append("")
        lines.append("## Messages informatifs et boites de dialogue fermees (controle passe)")
        for r in infos:
            lines.append("")
            lines.append("### Version %s, %su : %d message(s), %d boite(s)" % (r["version"], r["dico"], r["nb_erreurs"], r["nb_boites"]))
            for e in r["erreurs"]:
                lines.append("- Journal : " + e)
            for m in r["textes_boites"][:5]:
                lines.append("- Boite : " + m)
            if len(r["textes_boites"]) > 5:
                lines.append("- ... %d autre(s) texte(s) distinct(s)" % (len(r["textes_boites"]) - 5))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")


def run_matrix(install_dir, versions, surcharge_dir, work_dir, project, profile, dicos=None,
               xwin7=DEFAULT_XWIN7, timeout_sec=300, log=print):
    if not os.path.isdir(install_dir):
        raise FileNotFoundError("repertoire d'installation introuvable : %s" % install_dir)
    if not os.path.isdir(surcharge_dir):
        raise FileNotFoundError("dossier des surcharges introuvable : %s" % surcharge_dir)
    dicos = dicos or list_dicos(surcharge_dir)
    if not dicos:
        raise FileNotFoundError("aucune surcharge *u.dhsd dans %s" % surcharge_dir)
    results = []
    for v in versions:
        src_dir = os.path.join(install_dir, "Version" + v)
        if not os.path.isdir(src_dir):
            raise FileNotFoundError("dossier de version introuvable : %s" % src_dir)
        dst_dir = os.path.join(work_dir, "Version" + v)
        os.makedirs(dst_dir, exist_ok=True)
        for d in dicos:
            row = {"version": v, "dico": d, "statut": "", "nb_erreurs": 0, "erreurs": [],
                   "nb_boites": 0, "textes_boites": [], "duree_sec": None, "journal": ""}
            std = os.path.join(src_dir, d + ".dhsd")
            sur = os.path.join(surcharge_dir, d + "u.dhsd")
            if not os.path.isfile(std):
                row["statut"] = "STD ABSENT"; results.append(row); continue
            if not os.path.isfile(sur):
                row["statut"] = "SURCHARGE ABSENTE"; results.append(row); continue
            shutil.copyfile(std, os.path.join(dst_dir, d + ".dhsd"))
            shutil.copyfile(sur, os.path.join(dst_dir, d + "u.dhsd"))
            hdt_src = os.path.join(surcharge_dir, d + "u.dhdt")
            hdt_dst = os.path.join(dst_dir, d + "u.dhdt")
            if os.path.isfile(hdt_src):
                shutil.copyfile(hdt_src, hdt_dst)
            elif not os.path.exists(hdt_dst):
                open(hdt_dst, "wb").close()          # evite une boite modale par ouverture
            log("[%s] %s / %s ..." % (time.strftime("%H:%M:%S"), v, d), end="", flush=True)
            r = run_control(os.path.join(dst_dir, d + ".dhsd"), project, profile, xwin7=xwin7, timeout_sec=timeout_sec)
            row["statut"] = r["verdict"] if r["verdict"] in ("OK", "KO", "INDETERMINE", "TIMEOUT") else "ERREUR XWIN7 (code %s)" % r["exit_code"]
            row["motif"] = r.get("motif", "")
            row["nb_erreurs"] = len(r["errors"])
            row["erreurs"] = r["errors"]
            row["nb_boites"] = len(r["modals_closed"])
            seen = []
            for m in r["modals_closed"]:
                t = m[9:] if len(m) > 9 else m          # retire l'horodatage HH:MM:SS
                if t not in seen:
                    seen.append(t)
            row["textes_boites"] = seen
            row["duree_sec"] = r["duration_sec"]
            row["journal"] = r["output"]
            log(" %s (%s s)" % (row["statut"], r["duration_sec"]))
            results.append(row)
    return results, dicos


def main(argv=None):
    parser = argparse.ArgumentParser(description="Matrice surcharges x versions via xwin7 fusiondico")
    parser.add_argument("--install-dir", required=True, help="repertoire d'installation (contient VersionXn et installationSql.txt)")
    parser.add_argument("--versions", required=True, help="suffixes des dossiers Version, dans l'ordre, ex. X6,X7,X8")
    parser.add_argument("--surcharge-dir", required=True, help="dossier des surcharges *u.dhsd (ou un dossier VersionXn pour le controle final)")
    parser.add_argument("--work-dir", required=True, help="dossier de travail (copies, fusions, journaux)")
    parser.add_argument("--project", required=True, help="projet .dhpt pour xwin7")
    parser.add_argument("--profile", required=True, help="profil du projet")
    parser.add_argument("--dicos", default=None, help="noms de base, ex. gtfdd,a5dd (defaut : tous les *u.dhsd)")
    parser.add_argument("--report", default=None, help="rapport markdown (defaut : <work>\\rapport_controle_dicos.md)")
    parser.add_argument("--json", dest="json_out", default=None, help="resultats JSON (defaut : <work>\\rapport_controle_dicos.json)")
    parser.add_argument("--xwin7", default=DEFAULT_XWIN7)
    parser.add_argument("--timeout", type=int, default=300)
    args = parser.parse_args(argv)

    versions = [v.strip() for v in args.versions.split(",") if v.strip()]
    dicos = [d.strip() for d in args.dicos.split(",")] if args.dicos else None
    report = args.report or os.path.join(args.work_dir, "rapport_controle_dicos.md")
    json_out = args.json_out or os.path.join(args.work_dir, "rapport_controle_dicos.json")
    start = time.time()
    try:
        results, dicos = run_matrix(args.install_dir, versions, args.surcharge_dir, args.work_dir,
                                    args.project, args.profile, dicos, args.xwin7, args.timeout)
    except FileNotFoundError as exc:
        print("ERREUR : %s" % exc, file=sys.stderr)
        return 2
    duration = int(time.time() - start)
    ruptures = compute_ruptures(results, versions, dicos)
    write_report(report, results, versions, dicos, args.install_dir, args.surcharge_dir, duration, ruptures)
    os.makedirs(os.path.dirname(os.path.abspath(json_out)), exist_ok=True)
    with open(json_out, "w", encoding="utf-8") as fh:
        json.dump({"versions": versions, "dicos": dicos, "resultats": results, "ruptures": ruptures,
                   "duree_sec": duration, "rapport": report}, fh, ensure_ascii=False, indent=2)
    print("Rapport : %s" % report)
    print("JSON    : %s" % json_out)
    if ruptures:
        for d, rup in ruptures.items():
            print("RUPTURE : %su KO a partir de %s (derniere OK : %s%s)" % (d, rup["version"], rup["derniere_ok"], _indet(rup)))
    non_ok = [r["statut"] for r in results if r["statut"] != "OK"]
    if not ruptures and not non_ok:
        print("Aucune rupture : toutes les surcharges passent sur toutes les versions.")
    elif not ruptures:
        print("Aucune rupture constatee ; %d controle(s) non OK (%s) : voir le rapport."
              % (len(non_ok), ", ".join(sorted(set(non_ok)))))
    return 0 if all(r["statut"] == "OK" for r in results) else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # JSON accentue lu en UTF-8 par l'appelant
    sys.exit(main())
