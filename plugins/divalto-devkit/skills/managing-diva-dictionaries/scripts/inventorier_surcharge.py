#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Inventaire d'un dictionnaire `.dhsd` : ses tables propres, et les tables standard qu'il etend.

Question a laquelle il repond, avant d'ajouter un champ specifique a une table standard :
« quelles tables standard ce dictionnaire etend-il deja, et avec quels champs ? » (#906)

Un dictionnaire de surcharge porte DEUX formes de table, et les compter separement trompe :
  - `[TABLE]`  : une table PROPRE au dictionnaire (table de travail, entite specifique) ;
  - `[TABLEU]` : une table STANDARD surchargee. Ses champs ajoutes ne sont pas dans un
    `[CHAMPS]` : ils sont dans le `[CHAMPL]` de la zone `U<Table>`, au sein du bloc `[CHAMPR]`.
Une recherche sur `[TABLE]` seul ne voit aucune table standard surchargee.

Une zone se rattache a sa table par le nom : `U` + nom de la table du `[TABLEU]`. Un compose
`U...` que le fichier declare lui-meme en `[CHAMP]`, sans `[TABLEU]` de ce nom, est rendu comme un
record du dictionnaire (la zone d'une table standard est declaree par le standard, la surcharge
n'a pas a la redeclarer) ; un compose `U...` non declare et sans `[TABLEU]` est rendu a part, a
verifier. Limite : une surcharge qui redeclarerait la zone a l'identique et oublierait son
`[TABLEU]` serait rangee parmi les records.

Lecture seule. Usage :
  py inventorier_surcharge.py --path <dictionnaire.dhsd> [--format text|json]
Codes : 0 inventaire rendu ; 2 fichier introuvable, illisible ou sans bloc [Dictionnaire].
"""
import argparse
import json
import os
import re
import sys

NOM = re.compile(r"(?i)^\s*nom\s*=\s*([A-Za-z_][A-Za-z0-9_]*)")
NATURE = re.compile(r"(?i)^\s*nature\s*=\s*(\S+)")
LIGNE_CHAMPL = re.compile(r"(?i)^\s*nom\s*=\s*([A-Za-z_][A-Za-z0-9_]*)\s*,\s*(\d+)")
SOUS_BLOCS = ("CHAMPS", "CHAMPL", "TABLES", "PROPLOC", "CHAMPSINCLSQL")


def _lignes(texte):
    """Lignes coupees sur LF (CRLF compris) seulement : str.splitlines() coupe aussi sur 0x85,
    qu'un commentaire saisi sous Windows peut porter (#746)."""
    lignes = texte.replace("\r\n", "\n").split("\n")
    if lignes and lignes[-1] == "":
        lignes.pop()
    return lignes


def lire(chemin):
    """Rend le modele du dictionnaire (lecture ISO-8859-1, encodage natif)."""
    with open(chemin, "rb") as f:
        texte = f.read().decode("iso-8859-1")
    m = {"dictionnaire": False, "nom_logique": None, "tables_propres": [], "tables_u": [],
         "natures": {}, "composes": {}, "ordre_composes": [], "champr_ignores": {}, "baseu": 0}
    bloc = sous = None
    courant = None          # nom du [CHAMP] / [TABLE] / [TABLEU] en cours (1er Nom=)
    compose = None          # declarateur nom=<X> actif dans [CHAMPR]
    n_champr = 0
    for brute in _lignes(texte):
        s = brute.strip()
        if not s or s.startswith(";"):
            continue
        if s.startswith("[") and s.endswith("]"):
            tag = s[1:-1].strip().upper()
            if tag in ("UNION", "/UNION"):
                continue    # les membres d'une union restent des champs du [CHAMPL] qui la porte
            if tag in SOUS_BLOCS:
                sous = tag
            elif tag.startswith("/"):
                if tag[1:] in SOUS_BLOCS:
                    sous = None
                else:
                    bloc = sous = None
            else:
                bloc, sous, courant = tag, None, None
                if tag == "DICTIONNAIRE":
                    m["dictionnaire"] = True
                elif tag == "CHAMPR":
                    n_champr += 1
                    compose = None
                elif tag == "BASEU":
                    m["baseu"] += 1
            continue
        if bloc == "DICTIONNAIRE" and m["nom_logique"] is None:
            x = re.match(r"(?i)^\s*nom\s*=\s*([^,]+)", s)
            if x:
                m["nom_logique"] = x.group(1).strip()
        elif bloc == "CHAMP":
            x = NOM.match(s)
            if x and courant is None:
                courant = x.group(1)
                m["natures"].setdefault(courant.lower(), None)
            x = NATURE.match(s)
            if x and courant:
                m["natures"][courant.lower()] = x.group(1)
        elif bloc in ("TABLE", "TABLEU") and sous is None and courant is None:
            x = NOM.match(s)
            if x:
                courant = x.group(1)
                m["tables_propres" if bloc == "TABLE" else "tables_u"].append(courant)
        elif bloc == "CHAMPR" and sous is None:
            x = NOM.match(s)
            if x:
                compose = x.group(1)
        elif bloc == "CHAMPR" and sous == "CHAMPL" and compose:
            x = LIGNE_CHAMPL.match(s)
            if x:
                cible = m["composes"] if n_champr == 1 else m["champr_ignores"]
                if compose.lower() not in cible:
                    cible[compose.lower()] = {"nom": compose, "champs": []}
                    if n_champr == 1:
                        m["ordre_composes"].append(compose.lower())
                cible[compose.lower()]["champs"].append((x.group(1), int(x.group(2))))
    return m


def inventaire(chemin):
    m = lire(chemin)
    zones = {("u" + t).lower(): t for t in m["tables_u"]}
    etendues = {t: [] for t in m["tables_u"]}
    noms_zones = {t: "U" + t for t in m["tables_u"]}     # nom ecrit dans le fichier s'il y est
    zones_sans_tableu, autres = [], []
    for cle in m["ordre_composes"]:
        c = m["composes"][cle]
        lignes = [{"champ": n, "offset": o, "nature": m["natures"].get(n.lower())}
                  for n, o in c["champs"]]
        if cle in zones:
            etendues[zones[cle]].extend(lignes)
            noms_zones[zones[cle]] = c["nom"]
        elif cle.startswith("u") and cle not in m["natures"]:
            # Forme d'une zone U<Table>, sans [TABLEU] pour la table : a verifier.
            zones_sans_tableu.append({"zone": c["nom"], "champs": lignes})
        else:
            autres.append(c["nom"])
    return {
        "dictionnaire": os.path.basename(chemin),
        "nom_logique": m["nom_logique"],
        "est_dictionnaire": m["dictionnaire"],
        "est_surcharge": bool(m["tables_u"] or m["baseu"]),
        "compte": {"TABLE": len(m["tables_propres"]), "TABLEU": len(m["tables_u"])},
        "tables_propres": m["tables_propres"],
        "tables_etendues": etendues,
        "zones": noms_zones,
        "tables_etendues_sans_champ": [t for t, v in etendues.items() if not v],
        "zones_u_sans_tableu": zones_sans_tableu,
        "autres_composes": autres,
        "champr_ignores": [v["nom"] for v in m["champr_ignores"].values()],
    }


def texte(r):
    out = [f"{r['dictionnaire']} (nom logique {r['nom_logique']}) -- "
           f"{'dictionnaire de SURCHARGE' if r['est_surcharge'] else 'pas de bloc [TABLEU]/[BASEU]'}",
           f"  [TABLE]  : {r['compte']['TABLE']} table(s) propre(s) au dictionnaire",
           f"  [TABLEU] : {r['compte']['TABLEU']} table(s) standard surchargee(s)"]
    for t, champs in r["tables_etendues"].items():
        if champs:
            det = ", ".join(f"{c['champ']}@{c['offset']}" for c in champs)
            out.append(f"    {t} : {len(champs)} champ(s) ajoute(s) dans {r['zones'][t]} -- {det}")
        else:
            out.append(f"    {t} : aucun champ ajoute (index seul, ou [TABLEU] a verifier)")
    if r["zones_u_sans_tableu"]:
        out.append("  Zones U<X> remplies sans [TABLEU] correspondant (a verifier) : "
                   + ", ".join(z["zone"] for z in r["zones_u_sans_tableu"]))
    if r["champr_ignores"]:
        out.append("  Second bloc [CHAMPR] (ignore a la compilation, n'arrive pas en base) : "
                   + ", ".join(r["champr_ignores"]))
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(
        description="Inventaire d'un .dhsd : tables propres ([TABLE]) et tables standard "
                    "etendues ([TABLEU] + champs du [CHAMPL] de leur zone U<Table>). Lecture seule.")
    ap.add_argument("--path", required=True, help="Chemin du dictionnaire .dhsd a inventorier")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    a = ap.parse_args()
    if not os.path.isfile(a.path):
        print(f"Fichier introuvable : {a.path}", file=sys.stderr)
        return 2
    try:
        r = inventaire(a.path)
    except OSError as e:
        print(f"Fichier illisible : {a.path} ({e})", file=sys.stderr)
        return 2
    if not r["est_dictionnaire"]:
        print(f"Pas de bloc [Dictionnaire] dans {a.path} : ce n'est pas un dictionnaire .dhsd, "
              f"rien n'est inventorie.", file=sys.stderr)
        return 2
    if a.format == "json":
        json.dump(r, sys.stdout, indent=2, ensure_ascii=False)
        print()
    else:
        print(texte(r))
    return 0


if __name__ == "__main__":
    for _flux in (sys.stdout, sys.stderr):
        if hasattr(_flux, "reconfigure") and (_flux.encoding or "").lower() != "utf-8":
            _flux.reconfigure(encoding="utf-8")
    sys.exit(main())
