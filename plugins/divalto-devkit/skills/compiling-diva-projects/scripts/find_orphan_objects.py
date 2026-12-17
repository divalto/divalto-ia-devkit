#!/usr/bin/env python3
"""Objets compiles sans source declaree : ce que la reconstruction complete laisse sur le disque.

#618 : la reconstruction d'un sous-projet supprime « tous les fichiers objets du sous-projet »,
puis compile ses sources (documentation Xwin, « Pour reconstruire tout un projet »). Un objet
dont la source a ete retiree du projet n'est plus un objet du sous-projet : rien ne le
supprime, et rien ne le signale. Ce script le signale -- il ne supprime rien (detection
seule : le collaborateur supprime lui-meme).

Ce qu'il lit, sans rien ecrire :
  - les .dhpt du repertoire (pas ses sous-repertoires) ; les projets standard sont ecartes,
    comme par `compile_project.py --all-projects` ;
  - le repertoire objet de chaque projet pour le profil demande : `repobjetsurcharge` d'un
    projet de surcharge, `repobjet` d'un projet specifique (jamais le `repobjet` d'une
    surcharge : ce sont les objets du standard) ; un chemin harmony (`/specifs/...`) se
    resout par divaltopath.cfg, ou par fconfig si les deux `.cfg` sont absents, comme le fait
    `understanding-integrator-workspace` ;
  - les sources declarees : les `fic=` du .dhpt, ceux des .dhps de son [sousprojets], et
    ceux des .dhps de surcharge du repertoire (compiles avec leur sous-projet standard par
    les projets de surcharge, mesure du 2026-09-29) ;
  - les objets du seul niveau du repertoire objet : .dhop .dhof .dhoi .dhoq .dhod.
Plusieurs projets qui ecrivent dans le meme repertoire objet sont lus ENSEMBLE : un objet n'y
est sans source que si AUCUN d'eux ne la declare.

Un objet « sans source declaree dans les projets lus » n'est pas forcement orphelin : il peut
venir d'un projet range ailleurs, ou d'un add-on livre compile. La sortie le dit.

Usage :
    py find_orphan_objects.py --projects-dir "<repertoire des .dhpt>" --profile "<PROFIL>"
Sortie JSON (stdout) : {repertoires: [{repertoire_declare, repertoire, projets, objets,
    sans_source}], ecartes, non_resolus, sans_le_profil, sous_projets_introuvables, constat}.
Codes : 0 rien a signaler ; 1 objets sans source declaree ; 2 aucun verdict complet (un
repertoire objet non resolu ou illisible, profil absent, sous-projet liste mais introuvable,
argument invalide) -- un objet signale l'emporte : 1, et le constat dit le verdict incomplet.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

import compile_project as cp
import _resolver

# Objet -> sources possibles. Table mesuree le 2026-10-12 sur deux workspaces de partenaire
# (sources declarees -> objet de meme nom) : .dhsp -> .dhop, .dhsf -> .dhof, .dhse -> .dhof
# (61 ecrans .dhse sur 71 ont leur .dhof), .dhsi -> .dhoi, .dhsq -> .dhoq, .dhsd -> .dhod.
SOURCES_DE = {".dhop": (".dhsp",), ".dhof": (".dhsf", ".dhse"), ".dhoi": (".dhsi",),
              ".dhoq": (".dhsq",), ".dhod": (".dhsd",)}


def resoudre(chemin: str, contexte: dict) -> dict:
    """{"resolu": <chemin disque>} ou {"erreur": <message>} -- jamais deviner."""
    c = chemin.strip(_resolver.BLANCS)  # strip() nu retirait aussi un 0x85 ou un 0xA0 final
    if c.startswith("//") or c.startswith("\\\\") or re.match(r"^[A-Za-z]:[\\/]", c):
        return {"resolu": c}
    if not c.startswith("/"):
        return {"erreur": "chemin ni harmony (/alias/...) ni absolu : %r" % chemin}
    if "racine" not in contexte:
        racine = _resolver.discover_diva_root()
        contexte["racine"] = racine
        if "error" not in racine:
            # Les deux .cfg, ou fconfig seul s'ils sont absents (doc Harmony)
            tables = _resolver.tables_harmony(racine["diva_root"], racine.get("fconfig_dhfd"))
            contexte["alias"] = tables["cfg_aliases"]
            contexte["fconfig"] = tables["fconfig_dhfd"]
            contexte["table"] = tables["table_chemins"]
    racine = contexte["racine"]
    if "error" in racine:
        return {"erreur": "chemin harmony %s non resolu : %s" % (chemin, racine["error"])}
    r = _resolver.resolve_harmony_path(
        c, contexte.get("alias", {}), contexte.get("fconfig"), racine.get("diva_root"),
        table=contexte.get("table"))
    if "error" in r:
        return {"erreur": "chemin harmony %s non resolu : %s" % (chemin, r["error"])}
    return {"resolu": r["resolved"]}


def a_sa_source(objet: str, noms: set[str], surcharge: bool) -> bool:
    """L'objet a-t-il une source declaree ? Lui-meme declare (un objet en [autres]), sa
    source de meme nom, ou -- dans un projet de surcharge -- le dictionnaire standard dont il
    est la surcharge : `gtfdd.dhsd` declare, compile dans la surcharge, ecrit `gtfddu.dhod`
    (mesure du 2026-10-12 : objet reecrit par la compilation, aucun `gtfddu.dhsd` declare).
    Mesure pour le dictionnaire seulement : les autres sources ne recoivent pas ce repli."""
    base, ext = os.path.splitext(objet.lower())
    if objet.lower() in noms or any(base + s in noms for s in SOURCES_DE[ext]):
        return True
    return surcharge and ext == ".dhod" and base.endswith("u") and base[:-1] + ".dhsd" in noms


def declares(rep: Path, dhpt: Path, info: dict, surcharges_dhps: list[str],
             introuvables: list | None = None) -> set[str]:
    """Noms (minuscules, sans chemin) des fichiers que le projet declare. Un sous-projet liste
    mais absent du repertoire va dans `introuvables` : ses sources sont inconnues, et ses
    objets seraient signales a tort -- le verdict n'est alors pas complet."""
    noms = set()
    for section, valeurs in info["sections"]:
        noms.update(os.path.basename(v).lower() for v in valeurs)
        if section == "sousprojets":
            for v in valeurs:
                sp = rep / os.path.basename(v)
                if sp.is_file():
                    for _s, vals in cp.lire_projet(sp)["sections"]:
                        noms.update(os.path.basename(x).lower() for x in vals)
                elif introuvables is not None:
                    introuvables.append({"dhpt": dhpt.name, "sous_projet": v})
    if cp.type_projet(info) == "surcharge":
        for nom in surcharges_dhps:
            for _s, vals in cp.lire_projet(rep / nom)["sections"]:
                noms.update(os.path.basename(x).lower() for x in vals)
    return noms


def chercher(rep: Path, profil: str) -> dict:
    dhpts = sorted((p for p in rep.iterdir() if p.is_file() and p.suffix.lower() == ".dhpt"),
                   key=lambda p: p.name.lower())
    surcharges_dhps = sorted(p.name for p in rep.iterdir()
                             if p.is_file() and p.suffix.lower() == ".dhps"
                             and cp.lire_projet(p)["entete"] == "xwin-s-sprojet")
    ecartes, non_resolus, sans_profil, groupes, contexte, introuvables = [], [], [], {}, {}, []
    for p in dhpts:
        info = cp.lire_projet(p)
        t = cp.type_projet(info)
        if t not in ("surcharge", "specifique"):
            ecartes.append({"dhpt": p.name, "type": t})
            continue
        pr = cp.profil_de(info, profil)
        if pr is None:
            sans_profil.append(p.name)
            continue
        cle = "repobjetsurcharge" if t == "surcharge" else "repobjet"
        declare = pr.get(cle)
        if not declare:
            non_resolus.append({"dhpt": p.name, "raison": "%s absent du profil '%s'" % (cle, profil)})
            continue
        r = resoudre(declare, contexte)
        if "erreur" in r:
            non_resolus.append({"dhpt": p.name, "raison": r["erreur"]})
            continue
        g = groupes.setdefault(os.path.normcase(os.path.normpath(r["resolu"])),
                               {"repertoire_declare": declare, "repertoire": r["resolu"],
                                "projets": [], "noms": set()})
        g["projets"].append({"dhpt": p.name, "type": t})
        g["noms"] |= declares(rep, p, info, surcharges_dhps, introuvables)

    repertoires = []
    for g in groupes.values():
        d = Path(g["repertoire"])
        try:
            fichiers = [f for f in d.iterdir() if f.is_file()]
        except OSError as e:
            non_resolus.append({"dhpt": ", ".join(x["dhpt"] for x in g["projets"]),
                                "raison": "repertoire objet illisible : %s (%s)" % (d, e)})
            continue
        objets = [f.name for f in fichiers if f.suffix.lower() in SOURCES_DE]
        surcharge = any(x["type"] == "surcharge" for x in g["projets"])
        sans = sorted(n for n in objets if not a_sa_source(n, g["noms"], surcharge))
        repertoires.append({"repertoire_declare": g["repertoire_declare"],
                            "repertoire": g["repertoire"], "projets": g["projets"],
                            "objets": len(objets), "sans_source": sans})
    n = sum(len(r["sans_source"]) for r in repertoires)
    constat = ("%d objet(s) sans source declaree dans les projets lus. Pas forcement orphelins : "
               "un objet peut venir d'un projet range ailleurs ou d'un add-on livre compile. "
               "Rien n'a ete supprime : verifier, puis supprimer a la main." % n if n else
               "Aucun objet sans source declaree dans les repertoires lus.")
    if non_resolus or sans_profil or introuvables:
        constat += (" Verdict incomplet : voir non_resolus / sans_le_profil / "
                    "sous_projets_introuvables.")
    return {"repertoire_projets": str(rep), "profile": profil,
            "perimetre": ("les .dhpt de ce repertoire seulement ; les objets du seul niveau de "
                          "chaque repertoire objet (.dhop .dhof .dhoi .dhoq .dhod)"),
            "repertoires": repertoires, "ecartes": ecartes, "non_resolus": non_resolus,
            "sans_le_profil": sans_profil, "sous_projets_introuvables": introuvables,
            "constat": constat}


def main() -> None:
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure") and (_stream.encoding or "").lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=(
        "Liste les objets compiles qui n'ont plus de source declaree dans les projets du "
        "repertoire (lecture seule, ne supprime rien)."))
    ap.add_argument("--projects-dir", required=True, help="repertoire des .dhpt")
    ap.add_argument("--profile", required=True, help="profil dont on lit les repertoires objet")
    a = ap.parse_args()
    rep = Path(a.projects_dir)
    if not rep.is_dir():
        print("ERREUR: --projects-dir n'est pas un repertoire : %s" % rep, file=sys.stderr)
        sys.exit(2)
    res = chercher(rep.resolve(), a.profile)
    json.dump(res, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    if any(r["sans_source"] for r in res["repertoires"]):
        sys.exit(1)
    sys.exit(2 if res["non_resolus"] or res["sans_le_profil"] or res["sous_projets_introuvables"]
             or not res["repertoires"] else 0)


if __name__ == "__main__":
    main()
