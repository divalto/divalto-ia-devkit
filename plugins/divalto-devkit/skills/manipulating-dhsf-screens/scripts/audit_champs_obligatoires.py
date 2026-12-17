#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Audit a la demande : un champ obligatoire dans l'objet metier, saisissable a l'ecran sans halo.

L'objet metier declare ses champs obligatoires (`FieldIsMandatory = true` dans
`Get_<E>_FieldProperties`) ; le masque marque les siens (`obligatoire=oui`, qui dessine le halo).
Si le zoom appelle le controle global de l'objet metier (`Check_<E>`), l'ecran refuse le champ vide
meme sans ce marquage : il ne manque que le halo, mais l'utilisateur ne sait pas qu'il doit saisir le
champ. Sans cet appel, les controles de l'objet metier ne sont pas lances et l'ecran ne refuse pas le
champ vide : le constat le dit (`appel_controle`). Seul un appel direct est vu -- `Check_<E>(` hors
commentaire, dans le zoom ; un appel par une procedure intermediaire ne l'est pas. Un champ
obligatoire **sous condition** (`FieldIsMandatory = true` sous un `if` du `case`) est signale a part,
a verifier (oubli possible) : un halo conditionnel se pose par programme, `obligatoire=oui`
l'imposerait a toutes les fiches. L'inverse (obligatoire a l'ecran seulement) est une liberte
normale de l'ecran : il n'est pas signale.

Appariement (convention du standard) :
  objet metier    <xx>tmchk<...>.dhsp   (Get_<E>_FieldProperties)
  zoom            <xx>tz<nom>.dhsp      qui declare Module '<objet metier>.dhop' ; s'il en declare
                  plusieurs, celui dont le zoom appelle Check_/Authorize_/Initialize_<E>
  masque          <xx>ez<nom>.dhsf      (le nom du zoom, t -> e en 3e lettre)
  enregistrement  les RecordSql du zoom (sauf les instances *_sel)
Seuls les objets `champ` et `champ_tableau` sont compares : une case a cocher, un multi-choix ou un
bouton radio porte toujours une valeur. Un champ absent du masque n'est pas signale (une entite
peut avoir plusieurs masques). Un objet metier a plusieurs entites n'est pas compare.

Usage :
    py audit_champs_obligatoires.py --sources <repertoire> [--sources <autre>] [--format texte]

Sortie JSON : {constats[], non_compares{raison: nombre}, resume{}}. Code de retour 0 : un audit
informe, il ne bloque pas ; 1 si un repertoire est introuvable.
"""
import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict

SOUS_SECTIONS = {"presentation", "description", "touches", "traitements", "info_bulle",
                 "aide_page", "boutons", "item", "obj_texte"}
TYPES_COMPARES = {"champ", "champ_tableau"}

RE_PROC = re.compile(r"^\s*(?:public\s+)?procedure\s+Get_(\w+?)_FieldProperties\b", re.I)
RE_FIN = re.compile(r"^\s*endp\b", re.I)
RE_CASE = re.compile(r"^\s*case\s+(.*)$", re.I)
RE_LIBELLE = re.compile(r"""["']([^"']*)["']""")
RE_OBLIG = re.compile(r"\bFieldIsMandatory\s*=\s*([^|;\s]+)", re.I)
RE_CLE = re.compile(r"\bFieldIsKey\s*=\s*([^|;\s]+)", re.I)
# Guillemets facultatifs, et nom d'instance facultatif : le manuel des zooms SQL ecrit
# `Public RecordSql gtrsart.dhoq Article`, le standard aussi `module	gttmchkt000.dhop`.
RE_MODULE = re.compile(r"""^\s*Module\s+['"]?([^'"\s]*tmchk[^'"\s]*)\.dhop['"]?""", re.I)
RE_RSQL = re.compile(r"""^\s*(?:public\s+|shared\s+)?RecordSql\s+['"]?[^'"\s]+['"]?\s+(\w+)(?:\s+(\w+))?""", re.I)
RE_SECTION = re.compile(r"^\s*\[([a-z_]+)\]\s*$", re.I)
VRAI = ("true", "vrai", "oui")


def _lignes(texte):
    """Lignes coupees sur LF (CRLF compris) seulement, comme l'outil de lecture et Grep les
    numerotent. str.splitlines() coupe aussi sur 0x85 -- une ellipse saisie sous Windows dans un
    commentaire --, 0x0B, 0x0C, 0x1C a 0x1E et un CR nu : la suite d'un commentaire passait pour
    du code, et les numeros de ligne qui suivent etaient decales (#746)."""
    lignes = texte.replace("\r\n", "\n").split("\n")
    if lignes and lignes[-1] == "":
        lignes.pop()
    return lignes


def lire(chemin):
    with open(chemin, "rb") as f:
        return _lignes(f.read().decode("iso-8859-1"))


def code(ligne):
    return "" if ligne.lstrip().startswith(";") else ligne.split(";", 1)[0]


def lire_objet_metier(lignes):
    """{ENTITE: {"obligatoires": set, "conditionnels": set, "cles": set}} d'apres
    Get_<E>_FieldProperties. Un `FieldIsMandatory = true` pose sous un `if` ouvert dans le `case`
    du champ (le standard l'ecrit ainsi : obligatoire pour une population seulement) est range
    dans `conditionnels` : `obligatoire=oui`, inconditionnel et que le programme ne peut pas
    lever, l'imposerait a toutes les lignes. Un `If ... | FieldIsMandatory = true | EndIf` ecrit sur une
    seule ligne est conditionnel lui aussi."""
    entites, courante, libelles, prof, prof_case = {}, None, [], 0, 0
    for ligne in lignes:
        c = code(ligne)
        m = RE_PROC.match(c)
        if m:
            courante = m.group(1).upper()
            entites[courante] = {"obligatoires": set(), "conditionnels": set(), "cles": set()}
            libelles, prof, prof_case = [], 0, 0
            continue
        if courante is None:
            continue
        if RE_FIN.match(c):
            courante = None
            continue
        mc = RE_CASE.match(c)
        if mc:
            libelles = [x.upper() for x in RE_LIBELLE.findall(mc.group(1).split("|", 1)[0])]
            prof_case = prof
        if re.match(r"^\s*(endswitch|default|otherwise)\b", c, re.I):
            libelles = []
        # Les instructions de la ligne, dans l'ordre (separees par `|`) : un `If` ouvre un niveau, un `EndIf` le
        # ferme. Un `If ... | ExtProp.FieldIsMandatory = true | EndIf` ecrit sur UNE ligne est donc conditionnel lui
        # aussi ; un obligatoire pose apres l'`EndIf`, dans le meme `case`, ne l'est pas.
        for instr in c.split("|"):
            if re.match(r"^\s*endif\b", instr, re.I):
                prof -= 1
            elif re.match(r"^\s*if\b", instr, re.I):
                prof += 1
            for mm in RE_OBLIG.finditer(instr):
                if mm.group(1).lower() in VRAI and libelles:
                    cle = "conditionnels" if prof > prof_case else "obligatoires"
                    entites[courante][cle].update(libelles)
            for mm in RE_CLE.finditer(instr):
                if mm.group(1).lower() in VRAI and libelles:
                    entites[courante]["cles"].update(libelles)
    return entites


def appelle_controle(lignes, entite):
    """Vrai si le zoom appelle directement le controle global de l'objet metier : un `Check_<E>(`
    hors commentaire. Un appel par une procedure intermediaire n'est pas vu."""
    pat = re.compile(r"\bCheck_" + re.escape(entite) + r"\s*\(", re.I)
    return any(pat.search(code(l)) for l in lignes)


def verdict(entite, appel, condition):
    """Le libelle du constat : obligatoire sous condition, ou halo manquant avec ou sans appel au
    controle global de l'objet metier."""
    if condition:
        return ("obligatoire sous condition dans l'objet metier, saisissable a l'ecran sans halo : a "
                "verifier (oubli possible) -- un halo conditionnel se pose par programme "
                "(AN_HALO_CHAMP_OBLIGATOIRE sous la meme condition), jamais par obligatoire=oui, qui "
                "l'imposerait a toutes les fiches")
    if appel:
        return "halo manquant : obligatoire dans l'objet metier, saisissable a l'ecran sans obligatoire=oui"
    return ("halo manquant, et aucun appel direct a Check_%s dans le zoom : sans cet appel, les controles "
            "de l'objet metier ne sont pas lances et l'ecran ne refuse pas le champ vide -- a verifier (un "
            "appel indirect n'est pas vu)" % entite)


def lire_masque(lignes):
    """Objets portant un `donnee=` : [{type, enreg, champ, instance, saisie_non, obligatoire, page}]."""
    objets, courant, page = [], None, 0
    for ligne in lignes:
        mh = RE_SECTION.match(ligne)
        if mh:
            nom = mh.group(1).lower()
            if nom in ("diva", "diva_base"):
                break
            if nom == "page":
                page += 1
            if nom in SOUS_SECTIONS or nom.startswith("param_"):
                continue
            courant = {"type": nom, "enreg": None, "champ": None, "instance": None,
                       "saisie_non": False, "obligatoire": False, "page": page}
            objets.append(courant)
            continue
        if courant is None:
            continue
        s = ligne.strip().lower()
        if s.startswith("donnee=") and courant["enreg"] is None:
            parties = [p.strip() for p in ligne.strip().split("=", 1)[1].split(",")]
            if len(parties) >= 3:
                courant["enreg"], courant["champ"], courant["instance"] = (
                    parties[0].lower(), parties[1].upper(), parties[2].lower())
        elif s.replace(" ", "") == "saisie=non":
            courant["saisie_non"] = True
        elif s.replace(" ", "") == "obligatoire=oui":
            courant["obligatoire"] = True
    return [o for o in objets if o["enreg"]]


def auditer(repertoires):
    fichiers = {}
    for rep in repertoires:
        for nom in os.listdir(rep):
            fichiers.setdefault(nom.lower(), os.path.join(rep, nom))
    objets_metier = {}
    for nom, chemin in fichiers.items():
        if "tmchk" in nom and nom.endswith(".dhsp"):
            entites = lire_objet_metier(lire(chemin))
            if entites:
                objets_metier[nom[:-5]] = entites
    non_compares = Counter()
    zooms = defaultdict(list)          # objet metier -> [(zoom, masque, enregistrements)]
    for nom, chemin in fichiers.items():
        m = re.match(r"^(\w\w)t(z\w*)\.dhsp$", nom)
        if not m:
            continue
        lignes = lire(chemin)
        modules, enregs = set(), set()
        for ligne in lignes:
            c = code(ligne)
            mm = RE_MODULE.match(c)
            if mm and mm.group(1).lower() in objets_metier:
                modules.add(mm.group(1).lower())
            mr = RE_RSQL.match(c)
            if mr and not (mr.group(2) or mr.group(1)).lower().endswith("_sel"):
                enregs.add(mr.group(1).lower())
        if len(modules) > 1:
            texte = "\n".join(code(l) for l in lignes)
            principal = {x for x in modules for e in objets_metier[x]
                         if re.search(r"\b(Check|Authorize|Initialize)_" + re.escape(e)
                                      + r"(_Insert|_Update|_New)?\s*\(", texte, re.I)}
            if len(principal) != 1:
                non_compares["zoom a plusieurs objets metier, principal non trouve"] += 1
                continue
            modules = principal
        masque = fichiers.get(m.group(1) + "e" + m.group(2) + ".dhsf")
        for x in modules:
            if masque is None:
                non_compares["zoom sans masque du meme nom"] += 1
            else:
                zooms[x].append((os.path.basename(chemin), masque, enregs))
    constats, comparees = [], 0
    for x, entites in sorted(objets_metier.items()):
        for entite, d in entites.items():
            if not d["obligatoires"] and not d["conditionnels"]:
                continue
            if not zooms.get(x):
                non_compares["objet metier sans zoom ni masque apparie"] += 1
                continue
            if len(entites) > 1:
                non_compares["objet metier a plusieurs entites"] += 1
                continue
            for zoom, masque, enregs in zooms[x]:
                objets = [o for o in lire_masque(lire(masque)) if o["enreg"] in enregs
                          and not o["instance"].endswith("_sel") and o["instance"] != "zoomselection"]
                if not objets:
                    non_compares["masque sans champ de l'enregistrement"] += 1
                    continue
                comparees += 1
                appel = appelle_controle(lire(fichiers[zoom.lower()]), entite)
                par_champ = defaultdict(list)
                for o in objets:
                    par_champ[o["champ"]].append(o)
                for champ in sorted(d["obligatoires"] | d["conditionnels"]):
                    saisis = [o for o in par_champ.get(champ, []) if o["type"] in TYPES_COMPARES
                              and not o["saisie_non"]]
                    if saisis and not any(o["obligatoire"] for o in par_champ[champ]):
                        condition = champ not in d["obligatoires"]
                        constats.append({
                            "objet_metier": x + ".dhsp", "entite": entite, "zoom": zoom,
                            "masque": os.path.basename(masque), "champ": champ,
                            "cle": champ in d["cles"], "pages": sorted({o["page"] for o in saisis}),
                            "appel_controle": appel, "condition": condition,
                            "verdict": verdict(entite, appel, condition)})
    return {"constats": constats, "non_compares": dict(non_compares),
            "resume": {"objets_metier": len(objets_metier), "couples_compares": comparees,
                       "constats": len(constats),
                       "sans_appel_controle": sum(1 for c in constats
                                                  if not c["condition"] and not c["appel_controle"]),
                       "sous_condition": sum(1 for c in constats if c["condition"])}}


def main():
    parser = argparse.ArgumentParser(
        description="Audit : champ obligatoire dans l'objet metier, saisissable a l'ecran sans "
                    "obligatoire=oui (halo manquant). Lecture seule.")
    parser.add_argument("--sources", action="append", required=True,
                        help="Repertoire des sources (objets metier, zooms, masques) ; repetable")
    parser.add_argument("--format", choices=("json", "texte"), default="json")
    args = parser.parse_args()
    for rep in args.sources:
        if not os.path.isdir(rep):
            print(f"Repertoire introuvable : {rep}", file=sys.stderr)
            sys.exit(1)
    rapport = auditer(args.sources)
    if args.format == "json":
        json.dump(rapport, sys.stdout, indent=2, ensure_ascii=False)
        print()
        return
    print("| Entite | Champ | Cle | Masque | Page(s) | Constat |")
    print("|---|---|---|---|---|---|")
    for c in rapport["constats"]:
        constat = ("sous condition, a verifier" if c["condition"] else
                   "halo manquant" if c["appel_controle"] else "halo manquant, sans appel a Check_")
        print(f"| {c['entite']} | {c['champ']} | {'oui' if c['cle'] else 'non'} | {c['masque']} | "
              f"{', '.join(str(p) for p in c['pages'])} | {constat} |")
    r = rapport["resume"]
    print(f"\n{r['constats'] - r['sous_condition']} halo(s) manquant(s) ; "
          f"{r['couples_compares']} couple(s) objet metier / masque compare(s).")
    print(f"Dont sans appel direct a Check_<E> dans le zoom (le champ vide passe) : {r['sans_appel_controle']}")
    print(f"Obligatoire(s) sous condition, a verifier (oubli possible) : {r['sous_condition']}")
    for raison, n in sorted(rapport["non_compares"].items()):
        print(f"Non compare : {raison} ({n})")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
