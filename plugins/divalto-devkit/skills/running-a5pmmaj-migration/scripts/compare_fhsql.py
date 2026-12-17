#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compare les declarations de fichiers (table Afsql, cle A) de deux FHSQL : celui de depart et celui
de la base migree (controle post-migration), ou celui de depart et celui remis en service (controle
de remise a l'etat de depart, `--expect-identical`).

Lecture par `read_isam.py`, copie embarquee de celui du skill `reading-isam-files` (DhxIsam64.dll), avec la
structure `reference/structures/structure_fhsql_afsql.json`. Toujours lire avec une limite tres
superieure au nombre de fichiers attendu : `read_isam.py` tronque silencieusement a `--max`.

Attendu apres une migration reussie : les nouveaux DHFI standard des versions traversees sont
presents, aucune declaration n'a disparu, les fichiers specifiques (dictionnaires hors standard)
gardent leur version, les fichiers standard portent le pack cible.

    py compare_fhsql.py --before <migration>\\FHSQL_depart\\<BASE> --after C:\\divalto\\<BASE> [--json]
Codes retour : 0 conforme, 1 declarations disparues (ou difference en --expect-identical), 2 lecture impossible.
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STRUCT_AFSQL = os.path.join(os.path.dirname(HERE), "reference", "structures", "structure_fhsql_afsql.json")
STD_DICOS = {"a5dd", "a5clfdd", "gtfdd", "ggfdd", "grfdd", "gafdd", "ppfdd", "ppfdsndd", "ppfnqdsdd", "ccfdd", "rcfdd",
             "rcfebcdd", "rcftredd", "spfdd", "qufdd", "dofdd", "cofdd", "gmfdd", "wmsfdd", "pvfdd", "bifdd", "rtlfdd", "mofdd"}


def find_read_isam():
    """read_isam.py : variable READ_ISAM, sinon la copie embarquee a cote de ce script (regle
    d'autonomie : jamais le script d'un autre skill)."""
    env = os.environ.get("READ_ISAM")
    if env and os.path.isfile(env):
        return env
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "read_isam.py")
    return p if os.path.isfile(p) else None


def read_afsql(fhsql_dir, read_isam=None, structure=STRUCT_AFSQL, maxrec=5000):
    read_isam = read_isam or find_read_isam()
    if not read_isam:
        raise RuntimeError("read_isam.py introuvable a cote du script (copie embarquee manquante) ; passer --read-isam")
    dhfi = os.path.join(os.path.abspath(fhsql_dir), "fhsql.dhfi")
    if not os.path.isfile(dhfi):
        raise RuntimeError("fhsql.dhfi absent : %s" % dhfi)
    p = subprocess.run([sys.executable, "-I", read_isam, "--file", dhfi, "--structure", structure, "--key", "A",
                        "--fields", "Dico,Version,FichierHarmony,Applic", "--max", str(maxrec)], capture_output=True, text=True)
    if p.returncode == 2 or not p.stdout.strip():
        raise RuntimeError("read_isam KO sur %s : %s" % (dhfi, (p.stderr or p.stdout).strip()[:400]))
    d = json.loads(p.stdout)
    recs = d.get("records", [])
    if len(recs) >= maxrec:
        raise RuntimeError("lecture tronquee a %d enregistrements : augmenter --max" % maxrec)
    return recs


def to_map(records):
    """FichierHarmony (minuscule) -> (dico minuscule sans extension, version)."""
    out = {}
    for r in records:
        f = (r.get("FichierHarmony") or "").strip().lower()
        if not f:
            continue
        dico = (r.get("Dico") or "").strip().lower()
        if dico.endswith(".dhsd"):
            dico = dico[:-5]
        out[f] = (dico, (r.get("Version") or "").strip())
    return out


def compare_records(before, after):
    fa, fb = to_map(before), to_map(after)
    new = sorted(set(fb) - set(fa))
    gone = sorted(set(fa) - set(fb))
    spe = sorted(k for k in fb if fb[k][0] and fb[k][0] not in STD_DICOS)
    spe_changed = sorted(k for k in spe if k in fa and fa[k][1] != fb[k][1])
    changes = {}
    for k in fa:
        if k in fb and fa[k][1] != fb[k][1]:
            key = "%s -> %s" % (fa[k][1], fb[k][1]); changes[key] = changes.get(key, 0) + 1
    versions_after = {}
    for k, (d, v) in fb.items():
        versions_after.setdefault(d, {}); versions_after[d][v] = versions_after[d].get(v, 0) + 1
    return {"avant": len(fa), "apres": len(fb), "nouveaux": new, "disparus": gone, "specifiques": spe,
            "specifiques_version_changee": spe_changed, "changements_version": changes,
            "versions_par_dico": versions_after, "identiques": fa == fb}


def report(res):
    out = ["fichiers declares : %d avant, %d apres" % (res["avant"], res["apres"]),
           "nouveaux (%d) : %s" % (len(res["nouveaux"]), " ".join(res["nouveaux"]) or "-"),
           "disparus (%d) : %s" % (len(res["disparus"]), " ".join(res["disparus"]) or "-"),
           "fichiers de dictionnaires specifiques (%d) : %s" % (len(res["specifiques"]), " ".join(res["specifiques"]) or "-"),
           "specifiques dont la version a change : %s" % (" ".join(res["specifiques_version_changee"]) or "aucun"),
           "changements de version : %s" % (res["changements_version"] or "aucun")]
    for d in sorted(res["versions_par_dico"]):
        out.append("  %-14s %s" % (d, res["versions_par_dico"][d]))
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Comparaison des declarations Afsql de deux FHSQL")
    ap.add_argument("--before", required=True); ap.add_argument("--after", required=True)
    ap.add_argument("--read-isam", default=None); ap.add_argument("--structure", default=STRUCT_AFSQL)
    ap.add_argument("--max", type=int, default=5000)
    ap.add_argument("--expect-identical", action="store_true", help="controle de remise a l'etat de depart")
    ap.add_argument("--pack", default=None, help="pack cible (223) : signale les fichiers, standard ou specifiques, qui n'y sont pas")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        before = read_afsql(a.before, a.read_isam, a.structure, a.max)
        after = read_afsql(a.after, a.read_isam, a.structure, a.max)
    except RuntimeError as e:
        print("ERREUR :", e, file=sys.stderr); return 2
    res = compare_records(before, after)
    if a.pack:
        res["hors_pack"] = files_not_at_pack(after, a.pack)
    print(json.dumps(res, ensure_ascii=False, indent=2) if a.json else report(res))
    if a.pack and not a.json:
        hp = res["hors_pack"]
        print("fichiers qui ne sont pas au pack %s : standard %d, specifiques %d (%s)" % (
            a.pack, len(hp["standard"]), len(hp["specifiques"]), " ".join("%s(%s)" % x for x in hp["specifiques"][:12]) or "-"))
        if hp["specifiques"]:
            print("  -> un fichier specifique non migre : variante incomplete ([CHAMPL], Versionbase) ou dictionnaire sans changement reel ; voir reference/post-migration.md")
    if a.expect_identical:
        print("identiques :", res["identiques"]); return 0 if res["identiques"] else 1
    return 1 if res["disparus"] else 0


def files_not_at_pack(after, pack):
    """Fichiers dont la version FHSQL n'est pas le pack cible, standard et specifiques a part
    (les dictionnaires Paie, TPV et DSN ont leur propre numerotation : a lire avec discernement)."""
    fb = to_map(after)
    std = sorted((k, v) for k, (d, v) in fb.items() if d in STD_DICOS and v != str(pack))
    spe = sorted((k, v) for k, (d, v) in fb.items() if d and d not in STD_DICOS and v != str(pack))
    return {"standard": std, "specifiques": spe}


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # JSON accentue lu en UTF-8 par l'appelant
    sys.exit(main())
