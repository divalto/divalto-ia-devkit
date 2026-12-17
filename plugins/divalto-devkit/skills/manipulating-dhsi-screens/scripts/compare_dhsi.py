#!/usr/bin/env python3
"""Compare deux versions d'un masque d'impression .dhsi, objet par objet -- lecture seule.

Usage :
    py compare_dhsi.py <avant.dhsi> <apres.dhsi> [--json]

Comparer une surcharge a son standard : le meme appel, le standard en <avant>.

Appariement :
- un objet s'apparie par son `id` (unique dans le masque) ; un `id` porte par plusieurs objets
  d'un cote ou de l'autre n'apparie rien (DHSI09 / DHSI10) ;
- un objet supprime puis recree (id different) s'apparie en complement par son type, sa
  donnee (ou son texte) et l'`ident_unique` de son bloc, puis par sa position ;
- un bloc s'identifie par son `ident_unique`, jamais par son `numero` (un numero change
  quand les blocs sont renumerotes, sans que le bloc change) ; un `ident_unique` porte par
  plusieurs blocs d'un cote ou de l'autre n'apparie aucun bloc (DHSI13 / DHSI14).

Ecarts listes (code de retour 0 a eux seuls) : `fonctionnel` (tout attribut hors position et
taille), `geometrique` (position, taille), `bloc` (objet passe dans un autre bloc), `neutre`
(objet seulement deplace dans l'ordre du fichier, bloc seulement renumerote), objets et blocs
d'un seul cote, en-tete [masque].

Constats EN DELTA (n'existaient pas avant, existent apres) -- code de retour 1 :
  DHSI01  un nom `noms=` present avant, absent apres, encore vise par un XmiSetAttribut ou
          XmiResetAttribut du code du masque ([diva] ou [diva_base]) apres
  DHSI02  un rattachement a une colonne (`id_colonne_xmi`) qui ne se resout pas apres, et
          qui se resolvait avant (ou n'existait pas, ou visait une autre colonne)
  DHSI03  un objet dont l'abscisse sort de l'intervalle de sa colonne, alors qu'elle y etait
  DHSI09  un `id` porte par plusieurs objets apres, et par plus d'objets qu'avant
  DHSI13  un `ident_unique` porte par plusieurs blocs apres, et par plus de blocs qu'avant
Informations (jamais bloquantes) :
  DHSI04  un nom retire qu'aucun appel du code du masque ne vise (un programme peut le viser)
  DHSI05  un rattachement deja non resolu avant (herite), ou non resolu dans un masque seul
  DHSI06  un objet hors de sa colonne qui ne l'etait pas du fait de la modification
  DHSI10  un `id` deja porte par autant d'objets (ou plus) avant (herite)
  DHSI14  un `ident_unique` deja porte par autant de blocs (ou plus) avant (herite)

Codes de retour : 0 aucun constat en delta ; 1 au moins un ; 2 pas de verdict (fichier
introuvable, illisible, mal encode, ou qui n'est pas un masque d'impression).
"""

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dhsi_parser import (PasUnMasqueImpression, analyser, index_tableaux,  # noqa: E402
                         rattachement)

GEOMETRIQUES = {"presentation.position", "presentation.taille"}
DELTA = {"DHSI01", "DHSI02", "DHSI03", "DHSI09", "DHSI13"}


def _signature(o):
    return (o["type"], o["donnee"] or o["texte"], o["bloc_ident_unique"])


def par_id(objets):
    """{id: [objets]} -- un id absent compte sous la cle None."""
    d = {}
    for o in objets:
        d.setdefault(o["id"], []).append(o)
    return d


def ids_ambigus(objets):
    """Les id portes par plusieurs objets (None exclu), tries."""
    return sorted(i for i, l in par_id(objets).items() if i is not None and len(l) > 1)


def apparier(avant, apres):
    """[(objet avant, objet apres, methode)], objets seulement avant, seulement apres.
    Un id porte par plusieurs objets d'un cote ou de l'autre (ou absent) n'apparie rien : ses
    objets passent au complement, puis d'un seul cote."""
    ga, gb = par_id(avant["objets"]), par_id(apres["objets"])
    sur = {i for i in set(ga) & set(gb)
           if i is not None and len(ga[i]) == 1 and len(gb[i]) == 1}
    paires = [(ga[i][0], gb[i][0], "id") for i in sorted(sur)]
    reste_a = [o for o in avant["objets"] if o["id"] not in sur]
    reste_b = [o for o in apres["objets"] if o["id"] not in sur]
    # Complement : type + donnee/texte + ident_unique du bloc, puis la position.
    for cle in (_signature, lambda o: _signature(o) + (o["position"],)):
        ga, gb = {}, {}
        for o in reste_a:
            if o["donnee"] or o["texte"]:
                ga.setdefault(cle(o), []).append(o)
        for o in reste_b:
            if o["donnee"] or o["texte"]:
                gb.setdefault(cle(o), []).append(o)
        pris_a, pris_b = set(), set()
        for k, la in ga.items():
            lb = gb.get(k, [])
            if len(la) == 1 and len(lb) == 1:
                paires.append((la[0], lb[0], "complement"))
                pris_a.add(id(la[0]))
                pris_b.add(id(lb[0]))
        reste_a = [o for o in reste_a if id(o) not in pris_a]
        reste_b = [o for o in reste_b if id(o) not in pris_b]
    return paires, reste_a, reste_b


def _plus_longue_sous_suite(rangs):
    """Indices d'une plus longue sous-suite croissante de `rangs`."""
    n = len(rangs)
    lg, prev = [1] * n, [-1] * n
    for k in range(n):
        for q in range(k):
            if rangs[q] < rangs[k] and lg[q] + 1 > lg[k]:
                lg[k], prev[k] = lg[q] + 1, q
    garde, k = set(), (max(range(n), key=lambda t: lg[t]) if n else -1)
    while k >= 0:
        garde.add(k)
        k = prev[k]
    return garde


def comparer(avant, apres):
    paires, seul_a, seul_b = apparier(avant, apres)
    r = {"avant": avant["fichier"], "apres": apres["fichier"],
         "objets_avant": len(avant["objets"]), "objets_apres": len(apres["objets"]),
         "apparies_par_id": sum(1 for p in paires if p[2] == "id"),
         "apparies_par_complement": [
             {"id_avant": x["id"], "id_apres": y["id"], "type": y["type"]}
             for x, y, m in paires if m == "complement"],
         "fonctionnel": [], "geometrique": [], "bloc": [], "neutre": [],
         "seulement_avant": [{"id": o["id"], "type": o["type"], "ligne": o["ligne"]}
                             for o in seul_a],
         "seulement_apres": [{"id": o["id"], "type": o["type"], "ligne": o["ligne"]}
                             for o in seul_b],
         "blocs": {}, "entete": [], "constats": [], "informations": []}

    rang_a = {id(o): k for k, o in enumerate(avant["objets"])}
    rang_b = {id(o): k for k, o in enumerate(apres["objets"])}
    deplaces = set()
    par_bloc = {}
    for x, y, _ in paires:
        if x["bloc_ident_unique"] == y["bloc_ident_unique"]:
            par_bloc.setdefault(x["bloc_ident_unique"], []).append((x, y))
    for liste in par_bloc.values():
        liste.sort(key=lambda p: rang_a[id(p[0])])
        garde = _plus_longue_sous_suite([rang_b[id(p[1])] for p in liste])
        deplaces |= {id(p[1]) for k, p in enumerate(liste) if k not in garde}

    for x, y, methode in sorted(paires, key=lambda p: p[1]["ligne"]):
        if x["bloc_ident_unique"] != y["bloc_ident_unique"]:
            r["bloc"].append({"id": y["id"], "type": y["type"],
                              "bloc_avant": x["bloc_ident_unique"],
                              "bloc_apres": y["bloc_ident_unique"]})
        ecarts = False
        cles = set(x["attributs"]) | set(y["attributs"])
        for c in sorted(cles):
            if methode == "complement" and c == "presentation.id":
                continue
            va, vb = x["attributs"].get(c), y["attributs"].get(c)
            if va != vb:
                ecarts = True
                r["geometrique" if c in GEOMETRIQUES else "fonctionnel"].append(
                    {"id": y["id"], "type": y["type"], "attribut": c,
                     "avant": va, "apres": vb})
        if not ecarts and id(y) in deplaces:
            r["neutre"].append({"id": y["id"], "type": y["type"],
                                "ecart": "deplace dans l'ordre du fichier"})

    # Un ident_unique porte par plusieurs blocs d'un cote ou de l'autre n'apparie aucun bloc
    # (DHSI13 / DHSI14) : il ne dit pas lequel est le bon.
    ambigus = set(blocs_ambigus(avant["blocs"])) | set(blocs_ambigus(apres["blocs"]))
    ba = {b["ident_unique"]: b for b in avant["blocs"] if b["ident_unique"] not in ambigus}
    bb = {b["ident_unique"]: b for b in apres["blocs"] if b["ident_unique"] not in ambigus}
    renum, modif = [], []
    for u in sorted(set(ba) & set(bb), key=lambda v: (v is None, v)):
        x, y = ba[u], bb[u]
        if x["numero"] != y["numero"]:
            renum.append({"ident_unique": u, "numero_avant": x["numero"],
                          "numero_apres": y["numero"]})
        for c in sorted(set(x["attributs"]) | set(y["attributs"])):
            if c == "numero":
                continue
            if x["attributs"].get(c) != y["attributs"].get(c):
                modif.append({"ident_unique": u, "attribut": c,
                              "avant": x["attributs"].get(c),
                              "apres": y["attributs"].get(c)})
    r["blocs"] = {"renumerotes": renum, "modifies": modif,
                  "seulement_avant": sorted(u for u in ba if u not in bb and u is not None),
                  "seulement_apres": sorted(u for u in bb if u not in ba and u is not None),
                  "non_apparies_ident_unique_ambigu": sorted(ambigus)}
    for c in sorted(set(avant["masque"]) | set(apres["masque"])):
        if avant["masque"].get(c) != apres["masque"].get(c):
            r["entete"].append({"attribut": c, "avant": avant["masque"].get(c),
                                "apres": apres["masque"].get(c)})

    constater_doublons(avant, apres, r)
    constater_noms(avant, apres, r)
    constater_colonnes(avant, apres, paires, seul_b, r)
    r["verdict"] = {"constats_en_delta": len(r["constats"]),
                    "informations": len(r["informations"]),
                    "ecarts_fonctionnels": len(r["fonctionnel"]),
                    "ecarts_geometriques": len(r["geometrique"])}
    return r


def blocs_ambigus(blocs):
    """Les ident_unique portes par plusieurs blocs (None exclu), tries."""
    n = {}
    for b in blocs:
        if b["ident_unique"] is not None:
            n[b["ident_unique"]] = n.get(b["ident_unique"], 0) + 1
    return sorted(u for u, k in n.items() if k > 1)


def constater_doublons(avant, apres, r):
    """Un id porte par plusieurs objets apres : DHSI09 si la modification l'a fait porter par
    plus d'objets qu'avant (doublon cree, ou un porteur de plus), DHSI10 sinon (herite). Ces
    objets ne sont pas apparies par id. Meme regle pour l'ident_unique d'un bloc : DHSI13 /
    DHSI14, et ces blocs ne sont pas apparies."""
    porteurs_avant = par_id(avant["objets"])
    porteurs = par_id(apres["objets"])
    for i in ids_ambigus(apres["objets"]):
        objets = [{"type": o["type"], "ligne": o["ligne"]} for o in porteurs[i]]
        n_avant = len(porteurs_avant.get(i, []))
        if len(porteurs[i]) <= n_avant:
            r["informations"].append({
                "rule": "DHSI10", "id": i, "objets_apres": objets,
                "detail": "id deja porte par %d objets avant (herite) : ses objets ne sont pas "
                          "apparies par id" % n_avant})
        else:
            r["constats"].append({
                "rule": "DHSI09", "id": i, "objets_apres": objets,
                "detail": "id porte par %d objets apres, par %d avant : ses objets ne sont pas "
                          "apparies par id" % (len(porteurs[i]), n_avant)})
    lignes_avant, lignes_apres = {}, {}
    for blocs, d in ((avant["blocs"], lignes_avant), (apres["blocs"], lignes_apres)):
        for b in blocs:
            d.setdefault(b["ident_unique"], []).append(b["ligne"])
    for u in blocs_ambigus(apres["blocs"]):
        n_avant = len(lignes_avant.get(u, []))
        if len(lignes_apres[u]) <= n_avant:
            r["informations"].append({
                "rule": "DHSI14", "ident_unique": u, "lignes_apres": lignes_apres[u],
                "detail": "ident_unique deja porte par %d blocs avant (herite) : ces blocs ne "
                          "sont pas apparies" % n_avant})
        else:
            r["constats"].append({
                "rule": "DHSI13", "ident_unique": u, "lignes_apres": lignes_apres[u],
                "detail": "ident_unique porte par %d blocs apres, par %d avant : ces blocs ne "
                          "sont pas apparies" % (len(lignes_apres[u]), n_avant)})


def constater_noms(avant, apres, r):
    cibles = {}
    for ap in apres["code"]["appels_xmi"]:
        if ap["nom"]:
            cibles.setdefault(ap["nom"].lower(), []).append(
                {"api": ap["api"], "zone": ap["zone"], "ligne": ap["ligne"],
                 "procedure": ap["procedure"]})
    for nom in sorted(set(avant["noms"]) - set(apres["noms"])):
        porteurs = avant["noms"][nom]
        if nom in cibles:
            r["constats"].append({
                "rule": "DHSI01", "nom": nom, "objets_avant": porteurs,
                "appels_apres": cibles[nom],
                "detail": "le nom n'est plus porte par aucun objet du masque, et le code du "
                          "masque le vise encore : l'appel ne touchera plus rien (Ymig ignore "
                          "un nom inexistant, sans erreur)"})
        else:
            r["informations"].append({
                "rule": "DHSI04", "nom": nom, "objets_avant": porteurs,
                "detail": "nom retire ; aucun appel du code du masque ne le vise. Un programme "
                          "peut le viser : le chercher dans les sources (.dhsp) avant de "
                          "conclure"})


def _ref(o, r):
    return {"id": o["id"], "type": o["type"], "ligne": o["ligne"], "parent": r["parent"],
            "colonne": r["colonne"], "abscisse": o["position"][1] if o["position"] else None,
            "intervalle": [r["debut"], r["fin"]] if r["resolu"] else None}


def constater_colonnes(avant, apres, paires, seul_b, r):
    ta, tb = index_tableaux(avant), index_tableaux(apres)
    cas = [(x, y) for x, y, _ in paires] + [(None, y) for y in seul_b]
    for x, y in sorted(cas, key=lambda p: p[1]["ligne"]):
        rb = rattachement(y, tb)
        if rb is None:
            continue
        ra = rattachement(x, ta) if x is not None else None
        if not rb["resolu"]:
            herite = (ra is not None and not ra["resolu"]
                      and (ra["parent"], ra["colonne"]) == (rb["parent"], rb["colonne"]))
            if herite:
                r["informations"].append(dict(_ref(y, rb), rule="DHSI05",
                                              detail="rattachement deja non resolu avant "
                                                     "(herite) : a signaler, pas bloquant"))
            else:
                r["constats"].append(dict(_ref(y, rb), rule="DHSI02",
                                          detail="la colonne visee n'existe pas dans le "
                                                 "tableau apres, alors que le rattachement "
                                                 "se resolvait avant (ou n'existait pas)"))
            continue
        if rb["dans_sa_colonne"] is False:
            etait = (ra is not None and ra["resolu"] and ra["dans_sa_colonne"] is True)
            if etait:
                r["constats"].append(dict(_ref(y, rb), rule="DHSI03",
                                          detail="l'abscisse de l'objet sort de l'intervalle "
                                                 "de sa colonne, alors qu'elle y etait avant"))
            else:
                r["informations"].append(dict(_ref(y, rb), rule="DHSI06",
                                              detail="objet hors de sa colonne, deja avant "
                                                     "ou nouvellement rattache : usage permis, "
                                                     "a verifier"))


def charger(chemin):
    if not os.path.isfile(chemin):
        raise OSError("fichier introuvable : %s" % chemin)
    return analyser(chemin)


def texte(r):
    out = ["avant : %s (%d objets) ; apres : %s (%d objets)" % (
        json.dumps(r["avant"]), r["objets_avant"], json.dumps(r["apres"]), r["objets_apres"]),
        "apparies par id : %d ; par complement : %d ; seulement avant : %d ; seulement "
        "apres : %d" % (r["apparies_par_id"], len(r["apparies_par_complement"]),
                        len(r["seulement_avant"]), len(r["seulement_apres"]))]
    for k in ("fonctionnel", "geometrique", "bloc", "neutre"):
        out.append("  %-12s %d" % (k, len(r[k])))
    out.append("  blocs renumerotes %d ; blocs modifies %d" % (
        len(r["blocs"]["renumerotes"]), len(r["blocs"]["modifies"])))
    # Valeurs lues en latin-1 (un octet 0x80-0x9F n'existe pas dans la console) : rendues en
    # ASCII par json.dumps, comme les chemins.
    for e in r["fonctionnel"][:20]:
        out.append("  [fonctionnel] id=%s %s %s : %s -> %s" % tuple(
            json.dumps(e[k]) for k in ("id", "type", "attribut", "avant", "apres")))
    for c in r["constats"]:
        out.append("  CONSTAT %s : %s" % (c["rule"], json.dumps(
            {k: v for k, v in c.items() if k not in ("rule",)})))
    for c in r["informations"]:
        out.append("  info %s : %s" % (c["rule"], json.dumps(
            {k: v for k, v in c.items() if k not in ("rule",)})))
    out.append("verdict : %d constat(s) en delta, %d information(s)" % (
        r["verdict"]["constats_en_delta"], r["verdict"]["informations"]))
    return "\n".join(out)


def main():
    p = argparse.ArgumentParser(
        description="Compare deux versions d'un masque d'impression .dhsi (lecture seule).")
    p.add_argument("avant", help="Masque de reference (le standard pour une surcharge)")
    p.add_argument("apres", help="Masque compare")
    p.add_argument("--json", action="store_true", help="Sortie JSON")
    a = p.parse_args()
    try:
        r = comparer(charger(a.avant), charger(a.apres))
    except PasUnMasqueImpression as e:
        print(json.dumps({"error": "refus : %s" % e}))
        return 2
    except OSError as e:
        print(json.dumps({"error": str(e)}))
        return 2
    print(json.dumps(r, indent=1) if a.json else texte(r))
    return 1 if r["constats"] else 0


if __name__ == "__main__":
    sys.exit(main())
