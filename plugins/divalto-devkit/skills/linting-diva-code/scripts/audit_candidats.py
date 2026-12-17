#!/usr/bin/env python3
"""Candidats a verifier pour un audit d'optimisation : modules en double, lectures SQL dans une
boucle. Ce ne sont PAS des defauts. Chaque candidat se qualifie avec le collaborateur avant d'etre
restitue : la boucle tourne-t-elle sur 3 lignes ou sur 100 000 ? la lecture met-elle a jour par cle
naturelle (legitime) ou relit-elle la meme cle a chaque tour (un cache) ? le doublon est-il voulu ?
Les marques `; devkit:` posees dans les sources du partenaire ecartent ce qui est deja qualifie.

Usage :
    py linting-diva-code/scripts/audit_candidats.py --path <repertoire | module.dhsp | masque.dhsf>
        [--recursive] [--seuil 0.8] [--lignes-min 20] [--exclude-pattern MOTIF,MOTIF]
        [--format json|text]

A lancer sur les sources du PARTENAIRE (specifique et surcharges) : une marque ne se pose que la,
le standard ne se modifie pas.

Marques -- un commentaire DIVA, toujours le mot cle `devkit:` (casse et espaces libres), pour
qu'une recherche de `devkit:` dans les sources les retrouve toutes ; un texte libre peut suivre :
    ; devkit: doublon-voulu de <autre fichier>    dans chacun des fichiers du doublon
    ; devkit: jetable                              dans un module destine a disparaitre
    ; devkit: lecture-en-boucle-voulue             avant la lecture (des commentaires peuvent
                                                   s'intercaler ; la marque vaut pour la premiere
                                                   ligne de code qui la suit)
Une marque que l'outil ne reconnait pas est rapportee, jamais ignoree.

Ce que l'outil lit : les doublons entre modules `.dhsp` ; les lectures dans une boucle dans les
`.dhsp` et dans le code `[diva]` des masques `.dhsf` / `.dhsi` (compagnons `_base` exclus : ce sont
des copies du standard). Ce qu'il ne fait pas : suivre une lecture faite dans une procedure appelee
depuis la boucle ; mesurer la cardinalite d'une boucle.

Sortie JSON sur stdout (ou texte), messages sur stderr.
Exit 0 = analyse faite, avec ou sans candidats (des points a verifier, pas des erreurs) ;
exit 2 = pas de verdict (usage, chemin introuvable, aucun source analysable).
"""

import argparse
import fnmatch
import json
import os
import re
import sys
from collections import defaultdict

_ICI = os.path.dirname(os.path.abspath(__file__))
if _ICI not in sys.path:
    sys.path.insert(0, _ICI)
from lint_diva import (_DEBUT_BOUCLE, _ENTETE_ROUTINE, _EST_JONCTION, _FIN_BOUCLE,  # noqa: E402
                       REPERTOIRE_SAUVEGARDES_XWIN, SECTION_MASQUE, est_compagnon_surcharge,
                       is_comment_line, nom_d_origine, strip_comment)

EXT_MODULE = ".dhsp"
EXT_MASQUES = (".dhsf", ".dhsi")

# Methodes RecordSql qui interrogent la base (documentation Divalto, « Liste des methodes et
# fonctions sur les RecordSql ») : appelees dans une boucle, une requete par tour. Appelees sur
# `.Where`, `.OrderBy`... elles construisent la requete sans l'executer (`X.Where.Exists(...)`
# est une condition EXISTS) : ce ne sont pas des lectures.
LECTURES_SQL = ("Select", "DirectSelect", "SqlSelect", "ReaderSelect", "DirectReaderSelect",
                "PagingReaderSelect", "ReaderSelectDistinctValue", "Exists", "GetCount", "ReadAgain")
_LECTURE = re.compile(r"(\w+)\s*\.\s*(%s)\s*\(" % "|".join(LECTURES_SQL), re.IGNORECASE)
_CONSTRUCTION = {"where", "orderby", "groupby", "having", "join"}
# Et les fonctions d'acces d'un Module Check, qui lisent la base -- eventuellement servies par son
# cache, ce que la qualification dira (modele du plugin, generating-objet-metier : Seek_ fait un
# Select ; SeekAndLoad_, Load_, Give_, Find_ et Exists_ passent par lui). `Select_` et
# `ReaderSelect_` ne sont pas retenus : dans le standard, ces prefixes nomment aussi des rappels.
ACCES_MODULE_CHECK = ("Seek", "SeekAndLoad", "Load", "Give", "Find", "Exists")
_ACCES = re.compile(r"\b((?:%s)_\w+)\s*\(" % "|".join(ACCES_MODULE_CHECK), re.IGNORECASE)
_CHAINE = re.compile(r'"[^"]*"|\'[^\']*\'')

_DEVKIT = re.compile(r"devkit\s*:", re.IGNORECASE)
_MARQUE = re.compile(r"^\s*;\s*devkit\s*:\s*(.*?)\s*$", re.IGNORECASE)
_FIN_DU_MOT = r"(?=\s|$|[,;:(])"
_JETABLE = re.compile(r"^jetable" + _FIN_DU_MOT, re.IGNORECASE)
_LECTURE_VOULUE = re.compile(r"^lecture-en-boucle-voulue" + _FIN_DU_MOT, re.IGNORECASE)
_DOUBLON_VOULU = re.compile(r"^doublon-voulu\s+de\s+([^\s,;()]+)", re.IGNORECASE)
JETABLE = "jetable"
LECTURE_VOULUE = "lecture-en-boucle-voulue"
DOUBLON_VOULU = "doublon-voulu"

QUALIFIER = [
    "Lecture dans une boucle : combien de tours, en production ? (3 contrats d'un salarie, ou "
    "toutes les lignes d'une table)",
    "La lecture met-elle a jour par cle naturelle (legitime), ou relit-elle la meme cle a chaque "
    "tour (un cache candidat) ? Une fonction de Module Check peut etre servie par son cache.",
    "Doublon : est-il voulu (deux versions qui doivent vivre), ou subi ?",
    "Ne restituer que ce qui est verifie ; le volume brut se donne a part.",
    "Ce qui est qualifie se marque dans le source (`; devkit: ...`) pour ne plus revenir.",
]


def _lignes(texte):
    """Lignes coupees sur LF (CRLF compris) seulement, comme l'outil de lecture et Grep les
    numerotent. str.splitlines() coupe aussi sur 0x85 -- une ellipse saisie sous Windows dans un
    commentaire --, 0x0B, 0x0C, 0x1C a 0x1E et un CR nu : la suite d'un commentaire passait pour
    du code, et les numeros de ligne qui suivent etaient decales (#746)."""
    lignes = texte.replace("\r\n", "\n").split("\n")
    if lignes and lignes[-1] == "":
        lignes.pop()
    return lignes


def lecture_de(code):
    """La lecture que fait une ligne de code, ou None."""
    code = _CHAINE.sub('""', code)
    for m in _LECTURE.finditer(code):
        if m.group(1).lower() not in _CONSTRUCTION:
            return m.group(2)
    m = _ACCES.search(code)
    return m.group(1) if m else None


def normaliser(line):
    """Ligne de code comparable : sans commentaire, espaces reduits, casse ignoree (DIVA)."""
    if is_comment_line(line):
        return ""
    return " ".join(strip_comment(line).split()).lower()


def code_du_source(chemin, lines):
    """Les lignes de code d'un source, numerotation gardee : tout pour un `.dhsp` ; pour un
    masque, le bloc `[diva]` seulement -- le reste est sa description, et `[diva_base]` est, dans
    une surcharge, le code du standard."""
    if not chemin.lower().endswith(EXT_MASQUES):
        return lines
    code, dans = [], False
    for line in lines:
        s = line.strip().lower()
        if SECTION_MASQUE.match(s):           # une ligne de code qui commence par `[` n'en est pas une
            dans = s == "[diva]"
            code.append("")
        else:
            code.append(line if dans else "")
    return code


def lister(racine, recursif, motifs):
    """(sources a analyser, ignores avec raison, repertoires non parcourus, illisibles)."""
    if os.path.isfile(racine):
        return [racine], [], [], []
    a_analyser, ignores, non_parcourus, illisibles = [], [], [], []

    def illisible(e):
        illisibles.append({"file": e.filename, "raison": "repertoire illisible : %s" % e})

    for rep, sous, fichiers in os.walk(racine, onerror=illisible):
        garder = []
        for s in sorted(sous, key=str.lower):
            chemin_s = os.path.join(rep, s)
            if not recursif:
                raison = "sans --recursive"
            elif os.path.islink(chemin_s) or _EST_JONCTION(chemin_s):
                raison = "lien ou jonction (non suivi)"
            elif s.startswith("."):
                raison = "repertoire d'outil (nom commencant par un point)"
            elif s.lower() == REPERTOIRE_SAUVEGARDES_XWIN:
                raison = "sauvegardes Xwin d'une mise a niveau (_back)"
            else:
                garder.append(s)
                continue
            non_parcourus.append({"dir": chemin_s, "raison": raison})
        sous[:] = garder
        for nom in sorted(fichiers, key=str.lower):
            chemin = os.path.join(rep, nom)
            bas = nom.lower()
            motif = next((m for m in motifs if fnmatch.fnmatchcase(bas, m)), None)
            if nom.startswith("."):
                raison = "nom commencant par un point"
            elif not bas.endswith((EXT_MODULE,) + EXT_MASQUES):
                # nom_d_origine rend le nom lui-meme pour un fichier DIVA : une sauvegarde est
                # un fichier dont le nom d'origine est AUTRE (`x.dhsp.devkit.bak`).
                raison = ("sauvegarde ou copie de travail"
                          if nom_d_origine(chemin) not in (None, chemin)
                          else "pas un module .dhsp ni un masque")
            elif est_compagnon_surcharge(nom):
                raison = "compagnon de surcharge (copie du standard)"
            elif motif:
                raison = "exclu par --exclude-pattern (%s)" % motif
            else:
                a_analyser.append(chemin)
                continue
            ignores.append({"file": chemin, "raison": raison})
    return a_analyser, ignores, non_parcourus, illisibles


def lire_marques(chemin, lines, code):
    """(jetable, doublons declares {nom}, lignes marquees « lecture voulue », non reconnues).
    Les marques se lisent sur tout le fichier : dans un masque, une marque hors du bloc `[diva]`
    -- la ou `code` est vide -- n'a pas d'effet, et elle est rapportee, pas ignoree."""
    jetable, declares, lectures, inconnues = False, set(), set(), []
    for i, line in enumerate(lines, 1):
        if not _DEVKIT.search(line):
            continue
        if code[i - 1] != line:
            inconnues.append({"file": chemin, "line": i, "texte": line.strip(),
                              "attendu": "dans un masque, la marque se pose dans le bloc [diva]"})
            continue
        m = _MARQUE.match(line)
        valeur = m.group(1) if m else ""
        d = _DOUBLON_VOULU.match(valeur)
        if m and _JETABLE.match(valeur):
            jetable = True
        elif m and _LECTURE_VOULUE.match(valeur):
            lectures.add(i)
        elif m and d:
            declares.add(os.path.basename(d.group(1)).lower())
        else:
            inconnues.append({"file": chemin, "line": i, "texte": line.strip(),
                              "attendu": "; devkit: doublon-voulu de <fichier> | jetable | "
                                         "lecture-en-boucle-voulue (commentaire seul sur sa ligne)"})
    return jetable, declares, lectures, inconnues


def declare(declares, chemin):
    """Le fichier `chemin` est-il nomme dans une marque doublon-voulu (avec ou sans extension) ?"""
    nom = os.path.basename(chemin).lower()
    return nom in declares or os.path.splitext(nom)[0] in declares


def lectures_en_boucle(chemin, code, lectures_voulues):
    """Lectures SQL dans une boucle, routine par routine. Rend (candidats, ecartes)."""
    candidats, ecartes = [], []
    boucles = []
    marque = False                      # une marque attend la premiere ligne de code qui la suit
    for i, line in enumerate(code, 1):
        if i in lectures_voulues:
            marque = True
            continue
        texte = "" if is_comment_line(line) else strip_comment(line)
        if not texte.strip():           # ligne vide ou commentaire (`;` ou `//`) : pas de code
            continue
        if _ENTETE_ROUTINE.match(texte):
            boucles = []
        # La condition d'un `Do While` / `Loop` se reevalue a chaque tour, qu'elle soit sur la ligne
        # du `Do` ou sur la suivante : la boucle s'ouvre AVANT de lire la ligne. La borne d'un `For`
        # ne compte que dans une boucle englobante. `Until <condition>` : a chaque tour aussi.
        debut = _DEBUT_BOUCLE.match(texte)
        pour = bool(debut) and texte.strip().lower().startswith("for")
        if debut and not pour:
            boucles.append((i, line.strip()))
        lecture = lecture_de(texte) if boucles else None
        if lecture:
            c = {"file": chemin, "line": i, "lecture": lecture, "context": line.strip(),
                 "boucle": {"line": boucles[-1][0], "context": boucles[-1][1]},
                 "profondeur": len(boucles)}
            (ecartes if marque else candidats).append(dict(c, marque=LECTURE_VOULUE) if marque else c)
        marque = False
        if _FIN_BOUCLE.match(texte) and boucles:
            boucles.pop()
        if pour:
            boucles.append((i, line.strip()))
    return candidats, ecartes


def doublons(modules, seuil, lignes_min):
    """Groupes de modules dont les lignes de code significatives se recouvrent a `seuil` (indice
    de Jaccard sur les ensembles de lignes normalisees). Des copies identiques forment UN groupe,
    quel que soit leur nombre ; les autres paires se trouvent par une ligne rare (portee par 20
    modules au plus)."""
    ensembles = {}
    for chemin, code in modules.items():
        s = frozenset(n for n in (normaliser(x) for x in code) if len(n) >= 10)
        if len(s) >= lignes_min:
            ensembles[chemin] = s
    groupes = defaultdict(list)
    for chemin, s in ensembles.items():
        groupes[s].append(chemin)
    res = []
    representant, membres_de = {}, {}
    for s, membres in groupes.items():
        membres.sort(key=str.lower)
        membres_de[membres[0]] = membres
        for m in membres:
            representant[m] = membres[0]
        if len(membres) > 1:
            res.append({"fichiers": membres, "similarite": 1.0, "lignes_communes": len(s),
                        "copies_identiques": len(membres)})
    index = defaultdict(set)
    for chemin, s in ensembles.items():
        if representant[chemin] == chemin:          # une copie identique est vue par son groupe
            for n in s:
                index[n].add(chemin)
    paires = set()
    for porteurs in index.values():
        if 1 < len(porteurs) <= 20:
            tries = sorted(porteurs, key=str.lower)
            paires.update((a, b) for k, a in enumerate(tries) for b in tries[k + 1:])
    for a, b in sorted(paires, key=lambda p: (p[0].lower(), p[1].lower())):
        communes = len(ensembles[a] & ensembles[b])
        sim = communes / len(ensembles[a] | ensembles[b])
        if sim >= seuil:
            # UNE entree par couple de groupes : chaque copie ressemble autant au voisin, et une
            # marque portee par une seule copie ne doit pas effacer les autres (trier_doublons).
            ga, gb = membres_de[a], membres_de[b]
            res.append({"fichiers": ga + gb, "groupes": [ga, gb], "similarite": round(sim, 3),
                        "lignes_communes": communes,
                        "lignes_significatives": [len(ensembles[a]), len(ensembles[b])]})
    return sorted(res, key=lambda d: (-d["similarite"], d["fichiers"][0].lower()))


def trier_doublons(candidats, marques, ecartes):
    """Applique les marques, au niveau du groupe. Un fichier jetable sort de son groupe. Des copies
    identiques sont ecartees quand chacune nomme une autre copie (doublon-voulu) ; un couple de
    groupes, quand chaque fichier nomme au moins un fichier de l'AUTRE groupe. Rend les doublons
    rapportes."""
    rapportes = []
    for d in candidats:
        jetables = [f for f in d["fichiers"] if marques[f][0]]
        groupes = [[f for f in g if not marques[f][0]] for g in d.get("groupes", [d["fichiers"]])]
        restants = [f for g in groupes for f in g]
        if len(restants) < 2 or not all(groupes):
            ecartes.append(dict(d, marque=JETABLE))
            continue
        if jetables:
            d = dict(d, fichiers=restants, note_jetables=[os.path.basename(f) for f in jetables])
            if "groupes" in d:
                d["groupes"] = groupes
        if len(groupes) == 1:
            cibles = {f: [g for g in restants if g != f] for f in restants}
        else:
            cibles = {f: groupes[1 - k] for k, g in enumerate(groupes) for f in g}
        sans_marque = [f for f in restants if not any(declare(marques[f][1], g) for g in cibles[f])]
        if not sans_marque:
            ecartes.append(dict(d, marque=DOUBLON_VOULU))
            continue
        if len(sans_marque) < len(restants):
            d = dict(d, note="doublon-voulu ne nomme pas l'autre fichier du doublon dans : %s"
                     % ", ".join(os.path.basename(f) for f in sans_marque))
        rapportes.append(d)
    return rapportes


def main():
    p = argparse.ArgumentParser(description="Candidats a verifier : modules en double, lectures "
                                            "SQL dans une boucle (marques ; devkit: respectees)")
    p.add_argument("--path", required=True,
                   help="Repertoire des sources du partenaire, ou un .dhsp / .dhsf / .dhsi")
    p.add_argument("--recursive", action="store_true",
                   help="Parcourir les sous-repertoires (jamais _back, ni les repertoires en ., ni "
                        "les liens et jonctions)")
    p.add_argument("--seuil", type=float, default=0.8,
                   help="Recouvrement a partir duquel deux modules sont un doublon candidat "
                        "(0 a 1, defaut 0.8)")
    p.add_argument("--lignes-min", type=int, default=20,
                   help="Lignes de code significatives en dessous desquelles un module n'est pas "
                        "compare (defaut 20)")
    p.add_argument("--exclude-pattern", default=None, metavar="MOTIF,MOTIF",
                   help="Motifs de nom de fichier a ecarter, casse ignoree (comptes)")
    p.add_argument("--format", choices=["json", "text"], default="json")
    args = p.parse_args()

    racine = os.path.abspath(args.path)
    if not os.path.exists(racine):
        print(f"Erreur : chemin introuvable : {racine}", file=sys.stderr)
        return 2
    if os.path.isfile(racine) and not racine.lower().endswith((EXT_MODULE,) + EXT_MASQUES):
        print(f"Erreur : un module .dhsp, un masque ou un repertoire est attendu : {racine}",
              file=sys.stderr)
        return 2
    if not 0 < args.seuil <= 1 or args.lignes_min < 1:
        print("Erreur : --seuil entre 0 (exclu) et 1, --lignes-min au moins 1", file=sys.stderr)
        return 2
    motifs = [m.strip().lower() for m in (args.exclude_pattern or "").split(",") if m.strip()]
    a_analyser, ignores, non_parcourus, echecs = lister(racine, args.recursive, motifs)

    modules, marques = {}, {}
    analyses, lectures, ecartes, inconnues = 0, [], [], []
    for chemin in a_analyser:
        try:
            with open(chemin, "rb") as f:
                lines = _lignes(f.read().decode("iso-8859-1"))
        except OSError as e:
            echecs.append({"file": chemin, "raison": "illisible : %s" % e})
            continue
        analyses += 1
        code = code_du_source(chemin, lines)
        jetable, declares, voulues, non_reconnues = lire_marques(chemin, lines, code)
        marques[chemin] = (jetable, declares)
        inconnues += non_reconnues
        if chemin.lower().endswith(EXT_MODULE):
            modules[chemin] = code
        cand, ec = lectures_en_boucle(chemin, code, voulues)
        if jetable:
            ecartes += [dict(c, marque=JETABLE) for c in cand]
        else:
            lectures += cand
        ecartes += ec
    if not analyses:
        print(f"Erreur : aucun source analysable sous {racine} ({len(ignores)} ignore(s), "
              f"{len(echecs)} en echec).", file=sys.stderr)
        return 2

    paires = trier_doublons(doublons(modules, args.seuil, args.lignes_min), marques, ecartes)
    resume = {
        "sources_analyses": analyses,
        "modules_compares": len(modules),
        "fichiers_ignores": len(ignores),
        "repertoires_non_parcourus": len(non_parcourus),
        "en_echec": len(echecs),
        "doublons_candidats": len(paires),
        "lectures_en_boucle_candidates": len(lectures),
        "ecartes_par_marque": {k: sum(1 for e in ecartes if e["marque"] == k)
                               for k in (DOUBLON_VOULU, JETABLE, LECTURE_VOULUE)},
        "marques_non_reconnues": len(inconnues),
    }
    sortie = {
        "perimetre": {"path": racine, "recursive": bool(args.recursive), "seuil": args.seuil,
                      "lignes_min": args.lignes_min, "exclude_pattern": motifs,
                      "lectures_sql": list(LECTURES_SQL),
                      "acces_module_check": [a + "_<vue>" for a in ACCES_MODULE_CHECK]},
        "a_verifier": "candidats, pas des defauts : a qualifier avant de les restituer",
        "resume": resume,
        "doublons": paires,
        "lectures_en_boucle": lectures,
        "marques_non_reconnues": inconnues,
        "ecartes_par_marque": ecartes,
        "ignores": ignores,
        "repertoires_non_parcourus": non_parcourus,
        "en_echec": echecs,
        "qualifier": QUALIFIER,
    }
    if args.format == "json":
        json.dump(sortie, sys.stdout, indent=2, ensure_ascii=False)
        print()
    else:
        afficher(sortie, racine)
    return 0


def afficher(s, racine):
    def rel(p):
        return os.path.relpath(p, racine) if os.path.isdir(racine) else os.path.basename(p)

    r = s["resume"]
    print("=" * 60)
    print(f"Candidats a verifier -- pas des defauts : {racine}")
    print("=" * 60)
    print(f"Sources : {r['sources_analyses']} analyse(s) dont {r['modules_compares']} module(s) "
          f"compare(s), {r['fichiers_ignores']} fichier(s) ignore(s), "
          f"{r['repertoires_non_parcourus']} repertoire(s) non parcouru(s), {r['en_echec']} en echec")
    for e in s["en_echec"]:
        print(f"  EN ECHEC : {e['file']} -- {e['raison']}")
    e = r["ecartes_par_marque"]
    print(f"Ecartes par une marque devkit: : doublon-voulu {e[DOUBLON_VOULU]}, jetable "
          f"{e[JETABLE]}, lecture-en-boucle-voulue {e[LECTURE_VOULUE]}")
    for m in s["marques_non_reconnues"]:
        print(f"  MARQUE NON RECONNUE : {rel(m['file'])}:L{m['line']} {m['texte']}")
    print(f"Doublons candidats : {r['doublons_candidats']}")
    for d in s["doublons"]:
        # Un couple de groupes de copies se montre groupe contre groupe.
        noms = ("  ~  ".join("[" + ", ".join(rel(f) for f in g) + "]" for g in d["groupes"])
                if "groupes" in d else "  /  ".join(rel(f) for f in d["fichiers"]))
        print(f"  {d['similarite']:.0%}  " + noms
              + f"  ({d['lignes_communes']} lignes communes)"
              + (f"  -- {d['note']}" if "note" in d else ""))
    print(f"Lectures SQL dans une boucle, candidates : {r['lectures_en_boucle_candidates']}")
    for c in s["lectures_en_boucle"]:
        print(f"  {rel(c['file'])}:L{c['line']}  {c['context']}")
        print(f"      dans la boucle L{c['boucle']['line']} : {c['boucle']['context']}")
    print("Pour qualifier avant de restituer :")
    for q in s["qualifier"]:
        print(f"  - {q}")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
