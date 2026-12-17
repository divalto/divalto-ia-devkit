#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Audit a la demande : un critere de selection d'un zoom sans colonne dans la liste.

Recommandation d'ergonomie, pas une regle : un champ sur lequel l'utilisateur filtre devrait aussi
se voir en colonne du tableau ; sinon il ne peut ni verifier que le filtre a fait ce qu'il croit, ni
comprendre pourquoi une ligne est remontee. Le standard ne la suit pas partout : l'audit informe.

Est signale : un objet de la zone de selection -- lie a un alias `*_sel`
(`donnee=<vue>,<champ>,<alias>_sel`), saisissable (pas de `saisie=non`) -- dont le champ n'apparait
dans aucune colonne d'un tableau du masque. Le rapprochement se fait sur le NOM du champ : la vue
ecrite dans la zone de selection differe parfois de celle de la liste pour la meme donnee.
Ne sont pas signales : les cases a cocher et les boutons radio (qu'une option ait sa colonne est un
choix metier, sans regle universelle), ni un masque sans tableau (la recommandation n'y a pas de
liste ou s'appliquer). Une donnee visible sous un autre nom de colonne suffit : le constat est alors
a ignorer -- l'audit ne sait pas le reconnaitre. `aucune_colonne_lue` : le masque a un tableau, mais
aucune de ses colonnes n'a ete lue -- un constat a verifier au texte du masque.

Usage :
    py audit_filtres_sans_colonne.py --sources <repertoire ou masque.dhsf> [--sources <autre>] [--format texte]

Sortie JSON : {constats[], illisibles[], resume{}}. Code de retour 0 quels que soient les constats :
un audit informe, il ne bloque pas ; 1 si une source est introuvable ou n'est pas un masque `.dhsf` ;
2 si la commande est mal formee.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dhsf_parser import parse_dhsf  # noqa: E402

COLONNES = {"champ_tableau", "multi_choix_tableau", "case_a_cocher_tableau", "bitmap_variable_tab"}
OPTIONS = {"case_a_cocher", "groupe_radio", "radio_bouton"}     # un choix metier : non signales


def _objets(elements, parent=None):
    for e in elements:
        yield e, parent
        yield from _objets(e.get("children", []), e.get("type"))


def constats_masque(chemin):
    """Les criteres de selection du masque sans colonne dans la liste."""
    arbre = parse_dhsf(chemin)
    tous = [(p.get("numero"), e, par) for p in arbre.get("pages", []) for e, par in _objets(p.get("elements", []))]
    if not any(e.get("type") == "tableau" for _, e, _ in tous):
        return []                        # pas de liste : la recommandation ne s'y applique pas
    colonnes = {e["donnee"].get("champ", "").lower() for _, e, par in tous
                if par == "tableau" and e.get("type") in COLONNES and e.get("donnee")}
    constats = []
    for page, e, par in tous:
        d = e.get("donnee")
        if not d or par == "tableau" or e.get("type") in OPTIONS:
            continue
        if not d.get("alias", "").lower().endswith("_sel"):
            continue
        if (e.get("sub_sections", {}).get("description", {}).get("saisie", "") or "").strip().lower() == "non":
            continue
        if d.get("champ", "").lower() not in colonnes:
            constats.append({"masque": os.path.basename(chemin), "page": page, "ligne": e.get("line_start"),
                             "type": e.get("type"),
                             "donnee": ",".join(x for x in (d.get("vue"), d.get("champ"), d.get("alias"),
                                                            d.get("subindex")) if x),
                             "aucune_colonne_lue": not colonnes})
    return constats


def auditer(sources):
    """Un repertoire est parcouru sans ses compagnons de surcharge `<masque>_base.dhsf` (copies du
    standard : rien a y corriger) ni `_back` (sauvegardes Xwin d'une mise a niveau, chaque masque y
    serait lu plusieurs fois) -- ecartes et comptes. Un masque nomme dans --sources est lu."""
    fichiers, compagnons, sauvegardes, liens, illisibles = [], [], [], [], []
    est_jonction = getattr(os.path, "isjunction", lambda p: False)

    def illisible(e):              # un repertoire illisible est dit, pas saute en silence
        illisibles.append({"masque": e.filename, "erreur": "repertoire illisible : %s" % e})

    for s in sources:
        if os.path.isfile(s):
            fichiers.append(s)
        else:
            for racine, sous, noms in os.walk(s, onerror=illisible):
                for d in list(sous):
                    chemin_d = os.path.join(racine, d)
                    if os.path.islink(chemin_d) or est_jonction(chemin_d):     # non suivi
                        sous.remove(d)
                        liens.append(chemin_d)
                    elif d.lower() == "_back":
                        sous.remove(d)
                        sauvegardes.append(chemin_d)
                for n in sorted(noms):
                    if not n.lower().endswith(".dhsf"):
                        continue
                    (compagnons if n[:-len(".dhsf")].lower().endswith("_base")
                     else fichiers).append(os.path.join(racine, n))
    constats = []
    for f in fichiers:
        try:
            constats += constats_masque(f)
        except Exception as ex:          # un masque illisible est dit, pas ignore
            illisibles.append({"masque": os.path.basename(f), "erreur": "%s: %s" % (type(ex).__name__, ex)})
    return {"constats": constats, "illisibles": illisibles,
            "compagnons_ecartes": [os.path.basename(c) for c in compagnons],
            "repertoires_back_non_lus": sauvegardes,
            "liens_non_suivis": liens,
            "resume": {"masques": len(fichiers), "illisibles": len(illisibles), "constats": len(constats),
                       "masques_concernes": len({c["masque"] for c in constats}),
                       "compagnons_ecartes": len(compagnons),
                       "repertoires_back_non_lus": len(sauvegardes),
                       "liens_non_suivis": len(liens)}}


def main():
    parser = argparse.ArgumentParser(
        description="Audit : critere de selection d'un zoom sans colonne dans la liste (recommandation). "
                    "Lecture seule.")
    parser.add_argument("--sources", action="append", required=True,
                        help="Repertoire des masques, ou un masque .dhsf ; repetable")
    parser.add_argument("--format", choices=("json", "texte"), default="json")
    args = parser.parse_args()
    for s in args.sources:
        if not os.path.exists(s):
            print(f"Source introuvable : {s}", file=sys.stderr)
            sys.exit(1)
        if os.path.isfile(s) and not s.lower().endswith(".dhsf"):
            print(f"Pas un masque .dhsf : {s}", file=sys.stderr)
            if s.lower().endswith(".dhsi"):
                print("Masque d'impression (.dhsi) : utiliser le skill manipulating-dhsi-screens.", file=sys.stderr)
            sys.exit(1)
    rapport = auditer(args.sources)
    if args.format == "json":
        json.dump(rapport, sys.stdout, indent=2, ensure_ascii=False)
        print()
        return
    print("| Masque | Ligne | Page | Objet | Donnee | Remarque |")
    print("|---|---|---|---|---|---|")
    for c in rapport["constats"]:
        remarque = "aucune colonne lue : a verifier" if c["aucune_colonne_lue"] else ""
        print(f"| {c['masque']} | {c['ligne']} | {c['page']} | {c['type']} | {c['donnee']} | {remarque} |")
    r = rapport["resume"]
    print(f"\n{r['constats']} critere(s) de selection sans colonne, dans {r['masques_concernes']} "
          f"masque(s) sur {r['masques']} lu(s).")
    if r["compagnons_ecartes"] or r["repertoires_back_non_lus"] or r["liens_non_suivis"]:
        print(f"Non lus : {r['compagnons_ecartes']} compagnon(s) de surcharge <masque>_base.dhsf "
              f"(copies du standard), {r['repertoires_back_non_lus']} repertoire(s) _back "
              f"(sauvegardes Xwin), {r['liens_non_suivis']} lien(s) ou jonction(s) non suivi(s).")
    for i in rapport["illisibles"]:
        print(f"Illisible : {i['masque']} ({i['erreur']})")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
