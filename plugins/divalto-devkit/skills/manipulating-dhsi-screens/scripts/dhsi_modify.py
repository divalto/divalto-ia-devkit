#!/usr/bin/env python3
"""Controle et modification d'un masque d'impression Divalto (.dhsi) existant.

Usage :
    py dhsi_modify.py --path <masque.dhsi> --action validate
    py dhsi_modify.py --path <masque.dhsi> --action set-attribut --id <N> --cle <K>
                      --valeur <V> [--section <S>] [--dry-run] [--no-backup]
    py dhsi_modify.py --path <masque.dhsi> --action rattacher-colonne --id <N>
                      --colonne <C> [--dry-run] [--no-backup]
    py dhsi_modify.py --path <masque.dhsi> --action set-cle-bloc --bloc <ident_unique>
                      --cle <diva_avant|diva_apres|diva_avantgestion> --valeur <V>
                      [--dry-run] [--no-backup]
    py dhsi_modify.py --path <masque.dhsi> --action ajouter-enregistrement
                      --fichier <x.dhsd|x.dhoq> --enregistrement <E> [--instance <I>]
                      [--dictionnaire <chemin du .dhsd>] [--dry-run] [--no-backup]

Actions :
  validate           Lecture seule. Controles de structure : DHSI07 (id en double), DHSI08
                     (somme des largeurs de colonnes <> largeur du tableau - 1), DHSI11 (valeur
                     sans delimiteurs d'une cle que le standard ecrit toujours entre `"` ou
                     `'`), DHSI12 (ident_unique porte par plusieurs blocs), et, en information,
                     DHSI05 (rattachement a une colonne non resolu).
  set-attribut       Change la valeur d'une cle EXISTANTE d'un objet (ex. `largeur` du
                     [param_rich_edit] d'un texte riche). Refuse : une cle absente, une cle
                     presente dans plusieurs sections de l'objet sans --section, `id`, et les
                     cles de rattachement (`id_colonne_xmi`, `id_tableau_parent_xmi` : voir
                     rattacher-colonne). Garde les delimiteurs de la valeur d'origine.
  rattacher-colonne  Rattache un objet deja rattache a un tableau a une autre colonne de CE
                     tableau (`id_colonne_xmi`). Refuse une colonne absente du tableau.
  set-cle-bloc       Nomme le traitement d'un bloc, designe par son `ident_unique` : `diva_avant`,
                     `diva_apres` ou `diva_avantgestion` (ecrits entre guillemets ; une valeur
                     entre apostrophes est refusee), et rien
                     d'autre. Changer la valeur d'un traitement present : accepte. Le poser :
                     seulement si chaque cle presente dans le bloc a ete vue, dans un meme bloc
                     du standard X.13, avant ou apres ce traitement (OBSERVEES_AVANT /
                     OBSERVEES_APRES) ; sinon refus, editeur Xwin.
  ajouter-enregistrement  Declare une instance dans [enregistrements], dans la forme des lignes
                     du masque (nombre de champs compris) ; pour un .dhsd, ecrit la Taille= de la
                     table lue dans le dictionnaire passe par --dictionnaire.

Ce que ce script ne fait pas : ajouter, supprimer ou deplacer un objet, un bloc ou un tableau,
regler une autre cle d'un bloc -- dans l'editeur Xwin.

Une action qui ecrit change une valeur ou insere une ligne, et rien d'autre : les autres
octets du fichier sont inchanges (ni l'horodatage de la ligne 1, ni `date_modification`, ni
`dernier_id`). Elle ecrit d'abord un fichier temporaire a cote du masque, le relit, le valide
et le compare au masque d'avant (comparateur de compare_dhsi.py) : une erreur de structure
nouvelle ou un constat en delta ANNULE l'ecriture -- le temporaire est supprime, le masque est
intact. Sinon le masque est remplace (sauvegarde <masque>.devkit.bak d'abord) et relu octet
pour octet. Un compagnon `<nom>_base.dhsi` (la copie du standard d'une surcharge) n'est jamais
modifie. Un masque qui n'est pas en ISO-8859-1 + CRLF n'est ni lu ni ecrit (skill
writing-diva-files pour le reparer). Le code [diva] / [diva_base] ne se modifie pas ici (skill
writing-diva-files).

Sortie : JSON sur stdout. Codes de retour : 0 succes (validate : aucune erreur) ; 1 refus,
ecriture annulee, ou erreur de structure ; 2 pas de verdict (fichier introuvable, illisible,
mal encode, pas un masque d'impression, arguments).
"""

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dhsi_parser as P  # noqa: E402
from compare_dhsi import DELTA, comparer  # noqa: E402
from dhsi_parser import (TOUJOURS_DELIMITEES, PasUnMasqueImpression,  # noqa: E402
                         analyser_texte, delimiteur, index_tableaux, rattachement,
                         verifier_encodage)

SUFFIXE_SAUVEGARDE = ".devkit.bak"
SUFFIXE_COMPAGNON = "_base.dhsi"
CLES_REFUSEES = {"id": "l'identifiant d'un objet ne se change pas (il fonde l'appariement)",
                 "id_colonne_xmi": "utiliser --action rattacher-colonne",
                 "id_tableau_parent_xmi": "utiliser --action rattacher-colonne"}
P_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

# set-cle-bloc ne pose ou ne change que le nom d'un traitement de bloc ; toute autre cle d'un bloc
# se regle dans l'editeur Xwin (boite de dialogue Bloc).
TRAITEMENTS = ("diva_avant", "diva_apres", "diva_avantgestion")
# Pour chaque traitement, les cles vues AVANT lui et APRES lui dans un meme bloc, sur les 13 374
# blocs des 811 masques d'impression du standard X.13 (pack 223a) : des paires observees
# directement, jamais deduites d'une autre paire. Une cle absente des deux listes n'a jamais ete
# vue dans un meme bloc que le traitement -- c'est le cas de diva_avant et diva_avantgestion
# (0 bloc sur 13 374) : sa place n'est pas etablie, l'insertion est refusee. La ligne posee prend
# l'indentation de la ligne `numero=` du bloc (103 695 cles de bloc sur 103 695 au standard).
_AVANT_COMMUN = ("bloc_fond", "chainage", "debordement", "debut", "fin", "libelle", "numero",
                 "position_fond", "repeter_rich", "saut_debut", "saut_fin", "taille", "type_bloc")
OBSERVEES_AVANT = {
    "diva_avant": frozenset(_AVANT_COMMUN + ("_blocs_transparence",)),
    "diva_apres": frozenset(_AVANT_COMMUN + ("diva_avant",)),
    "diva_avantgestion": frozenset(_AVANT_COMMUN + ("diva_apres",))}
OBSERVEES_APRES = {
    "diva_avant": frozenset(("bloc_auxiliaire", "diva_apres", "ident_unique",
                             "masquable_utilisateur")),
    "diva_apres": frozenset(("bloc_auxiliaire", "diva_avantgestion", "ident_unique",
                             "masquable_utilisateur")),
    "diva_avantgestion": frozenset(("bloc_auxiliaire", "ident_unique", "masquable_utilisateur"))}
A_XWIN = "le faire dans l'editeur Xwin (boite de dialogue Bloc)"

# ajouter-enregistrement -- forme mesuree sur les 6 299 lignes [enregistrements] des 811 masques
# d'impression du standard X.13 (pack 223a) : `"<fichier>",,<enregistrement>,<instance>,<5e
# champ>[,<6e champ>]`, indentee d'une espace (6 299 / 6 299), en minuscules (6 299 / 6 299) ; le
# script laisse le 2e champ vide (vide dans 5 598 lignes).
# Nombre de champs : celui que portent deja les lignes du masque. Au standard, 761 masques n'ont
# que des lignes a 6 champs, 45 que des lignes a 5, aucun ne melange les deux, 5 ont la section
# vide (section vide : 6 champs ; melange : refus). Les 305 lignes a 5 champs declarent toutes un
# .dhsd : un .dhoq dans un masque a 5 champs est refuse (forme jamais vue).
# 6e champ : 0 pour un .dhsd (5 843 / 5 843 lignes a 6 champs), 1 pour un .dhoq (151 / 151).
# 5e champ : 1024 pour un .dhoq (151 / 151). Pour un .dhsd, le script ecrit la `Taille=` de la
# table lue dans le dictionnaire passe par --dictionnaire, jamais recopiee d'un autre masque, comme
# l'action add-record du skill manipulating-dhsf-screens ; au standard X.13, le 5e champ egale
# cette `Taille=` dans 4 146 lignes sur 6 148 (plus petit 1 968, plus grand 34).
SIXIEME_CHAMP = {".dhsd": 0, ".dhoq": 1}
TAILLE_RECORDSQL = 1024
A_XWIN_ENREG = "le faire dans l'editeur Xwin (boite de dialogue Enregistrements)"


# ---------------------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------------------

def valider(analyse):
    """{"valid", "violations", "stats"} -- `valid` : aucune erreur (les infos ne comptent pas)."""
    v = []
    vus = {}
    for o in analyse["objets"]:
        if o["id"] is not None:
            vus.setdefault(o["id"], []).append(o["ligne"])
    for i, lignes in sorted(vus.items()):
        if len(lignes) > 1:
            v.append({"rule": "DHSI07", "severity": "error", "id": i, "lignes": lignes,
                      "detail": "id porte par %d objets du masque" % len(lignes)})
    blocs = {}
    for b in analyse["blocs"]:
        if b["ident_unique"] is not None:
            blocs.setdefault(b["ident_unique"], []).append(b["ligne"])
    for u, lignes in sorted(blocs.items()):
        if len(lignes) > 1:
            v.append({"rule": "DHSI12", "severity": "error", "ident_unique": u, "lignes": lignes,
                      "detail": "ident_unique porte par %d blocs du masque" % len(lignes)})
    for t in analyse["tableaux"]:
        if t["somme_largeurs"] is None or not t["taille"]:
            continue
        if t["somme_largeurs"] != t["taille"][1] - 1:
            v.append({"rule": "DHSI08", "severity": "error", "id": t["id"], "ligne": t["ligne"],
                      "detail": "somme des largeurs de colonnes %d, largeur du tableau %d : "
                                "attendu largeur - 1 = %d" % (
                                    t["somme_largeurs"], t["taille"][1], t["taille"][1] - 1)})
    for x in analyse.get("valeurs_non_delimitees", []):
        v.append({"rule": "DHSI11", "severity": "error", "ligne": x["ligne"], "cle": x["cle"],
                  "valeur": x["valeur"],
                  "detail": "valeur sans delimiteurs : le standard ecrit toujours %s entre "
                            "guillemets (ou apostrophes)" % x["cle"]})
    tab = index_tableaux(analyse)
    for o in analyse["objets"]:
        r = rattachement(o, tab)
        if r is not None and not r["resolu"]:
            v.append({"rule": "DHSI05", "severity": "info", "id": o["id"], "ligne": o["ligne"],
                      "detail": "rattachement a la colonne %s du tableau %s : non resolu "
                                "(a signaler, pas bloquant)" % (r["colonne"], r["parent"])})
    err = sum(1 for x in v if x["severity"] == "error")
    return {"valid": err == 0, "violations": v,
            "stats": {"total": len(v), "errors": err,
                      "infos": sum(1 for x in v if x["severity"] == "info")}}


def _cle_violation(x):
    return (x["rule"], x.get("id"), x.get("ident_unique"), x.get("cle"), x.get("valeur"))


def nouvelles_erreurs(avant, apres):
    deja = {_cle_violation(x) for x in avant["violations"]}
    return [x for x in apres["violations"]
            if x["severity"] == "error" and _cle_violation(x) not in deja]


# ---------------------------------------------------------------------------------------
# Edition d'une valeur
# ---------------------------------------------------------------------------------------

def objet_par_id(analyse, oid):
    trouves = [o for o in analyse["objets"] if o["id"] == oid]
    return trouves[0] if len(trouves) == 1 else (None if not trouves else "double")


def occurrences(analyse_brute, oid, cle, section):
    """Les attributs (section, cle, valeur, ligne) de l'objet `oid` qui portent `cle`."""
    for o in analyse_brute:
        if o["id"] == oid:
            return [a for a in o["_attributs"] if a["cle"] == cle
                    and (section is None or (a["section"] or "") == section.lower())]
    return []


def remplacer_valeur(texte, numero_ligne, cle, nouvelle):
    """Le texte avec la valeur de `cle` changee sur la ligne `numero_ligne` (1-based).
    Seuls les caracteres de la valeur changent ; indentation, cle et fin de ligne restent."""
    lignes = texte.split("\n")
    l = lignes[numero_ligne - 1]
    fin = "\r" if l.endswith("\r") else ""
    corps = l[:-1] if fin else l
    pos = corps.find("=")
    if pos < 0 or corps[:pos].strip().lower() != cle:
        raise ValueError("ligne %d : la cle %s n'y est pas" % (numero_ligne, cle))
    valeur = corps[pos + 1:]
    garde_debut = valeur[:len(valeur) - len(valeur.lstrip())]
    garde_fin = valeur[len(valeur.rstrip()):]
    lignes[numero_ligne - 1] = corps[:pos + 1] + garde_debut + nouvelle + garde_fin + fin
    return "\n".join(lignes)


def attributs_bruts(texte):
    """Les objets avec leurs attributs ligne a ligne (le parseur ne garde que les cartes)."""
    import dhsi_parser as P
    lignes = P.decouper(texte)
    sortie = []
    obj = None
    sub = None
    code = False
    n = len(lignes)
    for i, l in enumerate(lignes):
        m = P.SEC.match(l)
        if m:
            s = m.group(1).lower()
            if s in ("diva", "diva_base"):
                code, obj = True, None
                continue
            if s == "/diva":
                code = False
                continue
            if code:
                continue
            j = i + 1
            while j < n and not lignes[j].strip():
                j += 1
            suivant = P.SEC.match(lignes[j]) if j < n else None
            if suivant and suivant.group(1).lower() == "presentation" and s != "presentation":
                obj = {"type": s, "ligne": i + 1, "_attributs": [], "id": None}
                sortie.append(obj)
                sub = None
            elif s == "bloc" or s in P.TETES:
                obj = None
            elif obj is not None:
                sub = s
            continue
        if code or obj is None:
            continue
        kv = P.KV.match(l)
        if kv:
            a = {"section": sub, "cle": kv.group(2).lower(), "valeur": kv.group(3).strip(),
                 "ligne": i + 1}
            obj["_attributs"].append(a)
            if sub == "presentation" and a["cle"] == "id" and obj["id"] is None:
                obj["id"] = P.entier(a["valeur"])
    return sortie


# ---------------------------------------------------------------------------------------
# Ecriture : temporaire, controles, remplacement, relecture
# ---------------------------------------------------------------------------------------

def _cacher(path):
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetFileAttributesW(str(path), 0x02)
    except Exception:  # noqa: BLE001
        pass


def controler(avant_texte, apres_texte, nom):
    a = analyser_texte(avant_texte, nom)
    b = analyser_texte(apres_texte, nom)
    va, vb = valider(a), valider(b)
    cmp_ = comparer(a, b)
    return {"validation": vb, "nouvelles_erreurs": nouvelles_erreurs(va, vb),
            "constats_en_delta": [c for c in cmp_["constats"] if c["rule"] in DELTA],
            "informations": cmp_["informations"],
            "ecarts": {"fonctionnel": cmp_["fonctionnel"], "geometrique": cmp_["geometrique"]}}


def ecrire(path, avant_octets, apres_octets, nom, creer_backup):
    """Ecrit via un temporaire controle. Rend (resultat_ecriture, controles)."""
    dossier = os.path.dirname(os.path.abspath(path))
    tmp = os.path.join(dossier, "." + os.path.basename(path) + ".devkit.tmp")
    with open(tmp, "wb") as f:
        f.write(apres_octets)
    try:
        relu = Path(tmp).read_bytes()
        controles = controler(avant_octets.decode("latin-1"), relu.decode("latin-1"), nom)
        if relu != apres_octets:
            return {"ecrit": False, "raison": "le temporaire relu differe de ce qui devait "
                                              "etre ecrit"}, controles
        if controles["nouvelles_erreurs"] or controles["constats_en_delta"]:
            return {"ecrit": False, "raison": "ecriture annulee : la modification introduit "
                                              "une erreur de structure ou un constat en "
                                              "delta ; le masque est intact"}, controles
        sauvegarde = None
        if creer_backup:
            sauvegarde = path + SUFFIXE_SAUVEGARDE
            if os.path.lexists(sauvegarde):
                os.remove(sauvegarde)
            shutil.copy2(path, sauvegarde)
            _cacher(sauvegarde)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    disque = Path(path).read_bytes()
    return {"ecrit": True, "relecture": {
        "octets": len(disque), "conforme": disque == apres_octets,
        "sauvegarde": sauvegarde}}, controles


class Refus(Exception):
    """Une modification refusee : rien n'est ecrit."""


def verifier_valeur(valeur, quoi="la valeur"):
    if "\r" in valeur or "\n" in valeur:
        raise Refus("%s ne peut pas contenir de fin de ligne" % quoi)
    try:
        valeur.encode("latin-1")
    except UnicodeEncodeError:
        raise Refus("%s contient un caractere hors ISO-8859-1" % quoi)


def forme_valeur(cle, avant, valeur):
    """(valeur a ecrire, note sur les delimiteurs ou None). Leve Refus.

    - une valeur d'origine entre `"` (ou `'`) garde ses delimiteurs : une valeur nue est remise
      entre les memes ;
    - une cle que le standard ecrit toujours entre delimiteurs (TOUJOURS_DELIMITEES) : une valeur
      nue est mise entre `"`, la forme du standard -- plutot qu'un refus, puisque cette forme est
      la seule qu'il emploie ;
    - une valeur deja delimitee s'ecrit telle quelle (le standard passe a `'...'` quand la valeur
      porte un `"`) ;
    - une valeur nue qui porte le delimiteur a poser est refusee."""
    d = delimiteur(valeur)
    if d:
        if d in valeur.strip()[1:-1]:
            raise Refus("la valeur %s porte son delimiteur %s a l'interieur" % (valeur, d))
        return valeur, None
    pose = delimiteur(avant) if avant is not None else None
    note = "gardes" if pose else None
    if pose is None and cle in TOUJOURS_DELIMITEES:
        pose, note = '"', "ajoutes (le standard ecrit toujours %s entre delimiteurs)" % cle
    if pose is None:
        return valeur, None
    if pose in valeur:
        raise Refus("la valeur porte le delimiteur %s : la passer entiere entre l'autre "
                    "delimiteur (le standard ecrit texte='... \"x\" ...' quand la valeur porte un "
                    "guillemet)" % pose)
    return pose + valeur + pose, note


def modif_objet(args, texte, analyse):
    """set-attribut / rattacher-colonne : (modification, texte apres)."""
    bruts = attributs_bruts(texte)
    o = objet_par_id(analyse, args.id)
    if o is None:
        raise Refus("aucun objet id=%s dans le masque" % args.id)
    if o == "double":
        raise Refus("plusieurs objets portent id=%s (DHSI07) : corriger d'abord" % args.id)
    note = None
    if args.action == "set-attribut":
        cle = (args.cle or "").lower()
        if not cle or args.valeur is None:
            raise Refus("set-attribut exige --cle et --valeur")
        if cle in CLES_REFUSEES:
            raise Refus("cle %s refusee : %s" % (cle, CLES_REFUSEES[cle]))
        verifier_valeur(args.valeur)
        occ = occurrences(bruts, args.id, cle, args.section)
        if not occ:
            raise Refus("l'objet id=%s (%s) ne porte pas la cle %s%s : seule une cle "
                        "existante d'un objet se modifie ici (ajouter un objet ou une cle d'objet "
                        "se fait dans l'editeur Xwin)" % (
                            args.id, o["type"], cle,
                            " dans [%s]" % args.section if args.section else ""))
        if len(occ) > 1:
            raise Refus("la cle %s apparait %d fois dans l'objet id=%s (sections %s) : "
                        "preciser --section" % (cle, len(occ), args.id,
                                                sorted({a["section"] for a in occ})))
        cible = occ[0]
        nouvelle, note = forme_valeur(cle, cible["valeur"], args.valeur)
    else:
        r = rattachement(o, index_tableaux(analyse))
        if r is None:
            raise Refus("l'objet id=%s n'est rattache a aucun tableau (pas de id_colonne_xmi) "
                        ": le rattacher dans l'editeur Xwin" % args.id)
        tab = index_tableaux(analyse).get(r["parent"])
        if tab is None:
            raise Refus("le tableau %s de l'objet id=%s n'existe pas dans le masque" % (
                r["parent"], args.id))
        if args.colonne not in [c["id"] for c in tab["colonnes"]]:
            ailleurs = [t["id"] for t in analyse["tableaux"]
                        if args.colonne in [c["id"] for c in t["colonnes"]]]
            raise Refus("colonne %s absente du tableau %s de l'objet%s" % (
                args.colonne, r["parent"],
                " (elle appartient au tableau %s : changer de tableau ne se fait pas ici)"
                % ailleurs[0] if ailleurs else ""))
        occ = occurrences(bruts, args.id, "id_colonne_xmi", "presentation")
        if len(occ) != 1:
            raise Refus("id_colonne_xmi lu %d fois dans l'objet id=%s" % (len(occ), args.id))
        cible = occ[0]
        cle = "id_colonne_xmi"
        nouvelle = str(args.colonne)
    modif = {"id": args.id, "type": o["type"], "section": cible["section"], "cle": cle,
             "ligne": cible["ligne"], "avant": cible["valeur"], "apres": nouvelle}
    if note:
        modif["delimiteurs"] = note
    if cible["valeur"] == nouvelle:
        return modif, None
    return modif, remplacer_valeur(texte, cible["ligne"], cle, nouvelle)


def cles_du_bloc(lignes, ligne_bloc):
    """[(index 0-based, indentation, cle, valeur)] des cles du [bloc] de la ligne `ligne_bloc`
    (1-based), jusqu'a la premiere section suivante."""
    out = []
    for j in range(ligne_bloc, len(lignes)):
        l = lignes[j][:-1] if lignes[j].endswith("\r") else lignes[j]
        if P.SEC.match(l):
            break
        kv = P.KV.match(l)
        if kv:
            out.append((j, kv.group(1), kv.group(2).lower(), kv.group(3).strip()))
    return out


def modif_bloc(args, texte, analyse):
    """set-cle-bloc : pose ou change le nom d'un traitement d'un bloc. (modification, texte
    apres)."""
    cle = (args.cle or "").lower()
    if args.bloc is None or not cle or args.valeur is None:
        raise Refus("set-cle-bloc exige --bloc (ident_unique), --cle et --valeur")
    if cle not in TRAITEMENTS:
        raise Refus("cle %s : set-cle-bloc ne nomme que le traitement d'un bloc (%s) ; %s" % (
            cle, ", ".join(TRAITEMENTS), A_XWIN))
    verifier_valeur(args.valeur)
    if not args.valeur.strip():
        raise Refus("valeur vide")
    blocs = [b for b in analyse["blocs"] if b["ident_unique"] == args.bloc]
    if not blocs:
        raise Refus("aucun bloc ident_unique=%s dans le masque" % args.bloc)
    if len(blocs) > 1:
        raise Refus("plusieurs blocs portent ident_unique=%s : corriger d'abord" % args.bloc)
    bloc = blocs[0]
    lignes = texte.split("\n")
    cles = cles_du_bloc(lignes, bloc["ligne"])
    presentes = [c for c in cles if c[2] == cle]
    if len(presentes) > 1:
        raise Refus("la cle %s apparait %d fois dans le bloc ident_unique=%s" % (
            cle, len(presentes), args.bloc))
    avant = presentes[0][3] if presentes else None
    nouvelle, note = forme_valeur(cle, avant, args.valeur)
    # Au standard X.13, les 2 359 valeurs des trois traitements sont entre `"` (aucune entre `'`).
    if delimiteur(nouvelle) == "'":
        raise Refus("%s s'ecrit entre guillemets \" (2 359 valeurs sur 2 359 au standard X.13) : "
                    "%s refusee" % (cle, nouvelle))
    modif = {"bloc_ident_unique": args.bloc, "bloc_numero": bloc["numero"], "cle": cle,
             "avant": avant, "apres": nouvelle}
    if note:
        modif["delimiteurs"] = note
    nom = nouvelle[1:-1]
    if not P_IDENT.match(nom):
        raise Refus("%s nomme une procedure du code du masque : %r n'est pas un nom de "
                    "procedure" % (cle, nom))
    procs = {p["nom"].lower() for p in analyse["code"]["procedures"]}
    modif["procedure_presente"] = nom.lower() in procs
    if not modif["procedure_presente"]:
        modif["attention"] = ("la procedure %s n'est pas dans le code du masque : l'ecrire "
                              "dans [diva] (patch_file.py du skill writing-diva-files)" % nom)
    if presentes:
        modif["ligne"] = presentes[0][0] + 1
        modif["operation"] = "valeur changee"
        if avant == nouvelle:
            return modif, None
        return modif, remplacer_valeur(texte, presentes[0][0] + 1, cle, nouvelle)
    # Poser le traitement : sa place doit etre fixee par une paire observee au standard entre lui
    # et CHACUNE des cles presentes dans le bloc.
    vues = OBSERVEES_AVANT[cle] | OBSERVEES_APRES[cle]
    jamais = sorted({c[2] for c in cles if c[2] not in vues})
    if jamais:
        raise Refus("le bloc ident_unique=%s porte %s, jamais vu(e)(s) dans un meme bloc que %s "
                    "au standard X.13 : la place de %s n'est pas etablie ; %s" % (
                        args.bloc, ", ".join(jamais), cle, cle, A_XWIN))
    avant_lui = [c[0] for c in cles if c[2] in OBSERVEES_AVANT[cle]]
    apres_lui = [c[0] for c in cles if c[2] in OBSERVEES_APRES[cle]]
    indent = next((c[1] for c in cles if c[2] == "numero"), None)
    if indent is None or not avant_lui:
        raise Refus("le bloc ident_unique=%s n'a pas de ligne numero= : %s" % (args.bloc, A_XWIN))
    ou = max(avant_lui) + 1
    if apres_lui and min(apres_lui) < ou:
        raise Refus("dans le bloc ident_unique=%s, les cles presentes ne sont pas dans l'ordre du "
                    "standard autour de %s : sa place n'est pas etablie ; %s" % (
                        args.bloc, cle, A_XWIN))
    lignes.insert(ou, "%s%s=%s\r" % (indent, cle, nouvelle))
    modif["ligne"] = ou + 1
    modif["operation"] = "ligne inseree"
    return modif, "\n".join(lignes)


def taille_table(dictionnaire, table):
    """La `Taille=` de `table` dans un dictionnaire .dhsd : le bloc [TABLE] dont le premier `Nom=`
    est la table. None si la table n'y est pas. Copie de taille_table de
    manipulating-dhsf-screens/scripts/dhsf_modify.py, et son choix : de `Taille=a,b`, la premiere
    valeur. Au standard X.13, une seule table porte deux valeurs differentes (ddsys.dhsd, Triage,
    Taille=50,500) et aucun masque d'impression ne la declare."""
    texte = Path(dictionnaire).read_bytes().decode("iso-8859-1")
    section, nom = None, None
    for brut in texte.replace("\r\n", "\n").split("\n"):
        m = re.match(r"^\[([A-Za-z_]+)\]\s*$", brut)
        if m:
            section, nom = m.group(1).upper(), None
            continue
        if section != "TABLE":
            continue
        mn = re.match(r"^Nom=([^,]+),", brut)
        if mn and nom is None:
            nom = mn.group(1).strip().lower()
            continue
        mt = re.match(r"^Taille=(\d+)", brut)
        if mt and nom == table.lower():
            return int(mt.group(1))
    return None


def nombre_de_champs(analyse, ext):
    """Le nombre de champs de la ligne a ecrire : celui des lignes du masque (6 si la section est
    vide). Leve Refus sur un melange, ou sur un .dhoq dans un masque a 5 champs."""
    vus = sorted({len(e["texte"].split(",")) for e in analyse["enregistrements"]})
    if not vus:
        return 6
    if vus not in ([5], [6]):
        raise Refus("les lignes de [enregistrements] du masque n'ont pas toutes 5 ou toutes 6 "
                    "champs (%s) : aucun masque du standard X.13 ne melange ; %s" % (
                        ", ".join(str(n) for n in vus), A_XWIN_ENREG))
    if vus == [5] and ext == ".dhoq":
        raise Refus("les lignes de [enregistrements] du masque ont 5 champs, et aucune ligne .dhoq "
                    "n'a 5 champs au standard X.13 (151 / 151 en ont 6) ; %s" % A_XWIN_ENREG)
    return vus[0]


def modif_enregistrement(args, texte, analyse):
    """ajouter-enregistrement : declare une instance dans [enregistrements]. (modification, texte
    apres)."""
    fichier = (args.fichier or "").strip().lower()
    enreg = (args.enregistrement or "").strip().lower()
    instance = (args.instance or enreg).strip().lower()
    ext = os.path.splitext(fichier)[1]
    if ext not in SIXIEME_CHAMP or os.path.basename(fichier) != fichier:
        raise Refus("--fichier %r : le nom (sans chemin) d'un dictionnaire .dhsd ou d'un RecordSql "
                    ".dhoq est attendu" % args.fichier)
    for quoi, v in (("--enregistrement", enreg), ("--instance", instance)):
        if not P_IDENT.match(v):
            raise Refus("%s %r : un identifiant est attendu" % (quoi, v))
    for e in analyse["enregistrements"]:
        champs = e["texte"].split(",")
        if len(champs) >= 4 and champs[3].strip().lower() == instance:
            raise Refus("l'instance %s est deja declaree ligne %d : %s" % (
                instance, e["ligne"], e["texte"]))
    if ext == ".dhoq":
        if args.dictionnaire:
            raise Refus("--dictionnaire n'a aucun effet pour un RecordSql .dhoq (5e champ %d) : "
                        "retirer l'option" % TAILLE_RECORDSQL)
        taille = TAILLE_RECORDSQL
    else:
        if not args.dictionnaire:
            raise Refus("--dictionnaire <chemin de %s> est obligatoire : le script ecrit la Taille= "
                        "de la table lue dans ce dictionnaire, jamais recopiee d'un autre "
                        "masque" % fichier)
        if os.path.basename(args.dictionnaire).lower() != fichier:
            raise Refus("--dictionnaire %s ne porte pas le nom du fichier declare (%s)" % (
                args.dictionnaire, fichier))
        if not os.path.isfile(args.dictionnaire):
            raise Refus("dictionnaire introuvable : %s" % args.dictionnaire)
        taille = taille_table(args.dictionnaire, enreg)
        if taille is None:
            raise Refus("table %s absente du dictionnaire %s" % (enreg, args.dictionnaire))
    lignes = texte.split("\n")
    debut = next((i for i, l in enumerate(lignes)
                  if l.strip().lower() == "[enregistrements]"), None)
    if debut is None:
        raise Refus("le masque n'a pas de section [enregistrements] (811 masques du standard X.13 "
                    "sur 811 en ont une) ; %s" % A_XWIN_ENREG)
    n = nombre_de_champs(analyse, ext)
    ou = debut + 1
    for j in range(debut + 1, len(lignes)):
        if P.SEC.match(lignes[j][:-1] if lignes[j].endswith("\r") else lignes[j]):
            break
        if lignes[j].strip():
            ou = j + 1
    champs = ['"%s"' % fichier, "", enreg, instance, str(taille), str(SIXIEME_CHAMP[ext])][:n]
    ligne = " " + ",".join(champs)
    lignes.insert(ou, ligne + "\r")
    return {"operation": "ligne inseree", "ligne": ou + 1, "inseree": ligne.strip(),
            "nombre_de_champs": n, "taille_lue": taille}, "\n".join(lignes)


def modifier(args, avant_octets, nom):
    texte = avant_octets.decode("latin-1")
    analyse = analyser_texte(texte, nom)
    try:
        if args.action in ("set-attribut", "rattacher-colonne"):
            modif, apres_texte = modif_objet(args, texte, analyse)
        elif args.action == "set-cle-bloc":
            modif, apres_texte = modif_bloc(args, texte, analyse)
        else:
            modif, apres_texte = modif_enregistrement(args, texte, analyse)
    except Refus as e:
        return refus(str(e))
    if apres_texte is None:
        return {"success": True, "action": args.action, "fichier_modifie": False,
                "modification": modif, "message": "valeur deja en place : rien ecrit"}, 0
    apres_octets = apres_texte.encode("latin-1")
    if args.dry_run:
        controles = controler(texte, apres_texte, nom)
        ok = not controles["nouvelles_erreurs"] and not controles["constats_en_delta"]
        return {"success": ok, "action": args.action, "dry_run": True, "fichier_modifie": False,
                "modification": modif, "controles": controles,
                **({} if ok else {"error": "la modification serait annulee (erreur de "
                                           "structure nouvelle ou constat en delta)"})}, \
            (0 if ok else 1)
    res, controles = ecrire(args.path, avant_octets, apres_octets, nom, not args.no_backup)
    sortie = {"action": args.action, "fichier_modifie": res["ecrit"], "modification": modif,
              "controles": controles}
    if not res["ecrit"]:
        sortie.update(success=False, error=res["raison"])
        return sortie, 1
    sortie["relecture"] = res["relecture"]
    sortie["success"] = res["relecture"]["conforme"]
    if not sortie["success"]:
        sortie["error"] = ("relecture : le fichier sur le disque n'est pas celui qui devait "
                           "etre ecrit. Version precedente : %s" % res["relecture"]["sauvegarde"])
    return sortie, (0 if sortie["success"] else 1)


def refus(message):
    return {"success": False, "fichier_modifie": False, "error": message}, 1


ACTIONS_ECRITURE = ["set-attribut", "rattacher-colonne", "set-cle-bloc", "ajouter-enregistrement"]
ARGUMENTS_REQUIS = {"set-attribut": ("id",), "rattacher-colonne": ("id", "colonne"),
                    "set-cle-bloc": ("bloc",),
                    "ajouter-enregistrement": ("fichier", "enregistrement")}


def main():
    p = argparse.ArgumentParser(
        description="Controle et modification d'un masque d'impression .dhsi existant.")
    p.add_argument("--path", required=True, help="Masque .dhsi")
    p.add_argument("--action", required=True, choices=["validate"] + ACTIONS_ECRITURE)
    p.add_argument("--id", type=int, help="id de l'objet ([presentation] id=)")
    p.add_argument("--cle", help="cle a modifier : d'un objet (set-attribut, ex. largeur) ou "
                                 "traitement d'un bloc (set-cle-bloc, ex. diva_avant)")
    p.add_argument("--section", help="section de la cle dans l'objet, ex. param_rich_edit")
    p.add_argument("--valeur", help="nouvelle valeur (set-attribut, set-cle-bloc)")
    p.add_argument("--colonne", type=int, help="id de la colonne cible (rattacher-colonne)")
    p.add_argument("--bloc", type=int, help="ident_unique du bloc (set-cle-bloc)")
    p.add_argument("--fichier", help="dictionnaire .dhsd ou RecordSql .dhoq declare "
                                     "(ajouter-enregistrement), ex. ppfdd.dhsd")
    p.add_argument("--enregistrement", help="enregistrement (table) du dictionnaire "
                                            "(ajouter-enregistrement)")
    p.add_argument("--instance", help="nom de l'instance (ajouter-enregistrement ; defaut : "
                                      "celui de l'enregistrement)")
    p.add_argument("--dictionnaire", help="chemin du .dhsd ou lire la Taille= de la table "
                                          "(ajouter-enregistrement d'un .dhsd)")
    p.add_argument("--dry-run", action="store_true", help="controler sans ecrire")
    p.add_argument("--no-backup", action="store_true",
                   help="ne pas creer la sauvegarde <masque>.devkit.bak")
    args = p.parse_args()
    if not os.path.isfile(args.path):
        print(json.dumps({"success": False, "error": "fichier introuvable : %s" % args.path}))
        return 2
    try:
        avant_octets = Path(args.path).read_bytes()
        nom = os.path.basename(args.path)
        verifier_encodage(avant_octets, nom)
        analyse = analyser_texte(avant_octets.decode("latin-1"), nom)
    except PasUnMasqueImpression as e:
        print(json.dumps({"success": False, "fichier_modifie": False, "error": "refus : %s" % e}))
        return 2
    except OSError as e:
        print(json.dumps({"success": False, "error": "fichier illisible : %s" % e}))
        return 2
    if args.action == "validate":
        v = valider(analyse)
        print(json.dumps(dict(v, action="validate", fichier=nom), indent=1))
        return 0 if v["valid"] else 1
    if nom.lower().endswith(SUFFIXE_COMPAGNON):
        print(json.dumps({"success": False, "fichier_modifie": False,
                          "error": "%s est le compagnon _base d'une surcharge (copie du "
                                   "standard) : on ne le modifie jamais. Modifier le masque de "
                                   "surcharge. Rien ecrit." % nom}))
        return 1
    manquants = ["--%s" % a for a in ARGUMENTS_REQUIS[args.action] if getattr(args, a) is None]
    if manquants:
        print(json.dumps({"success": False, "error": "%s obligatoire(s) pour %s" % (
            ", ".join(manquants), args.action)}))
        return 2
    sortie, rc = modifier(args, avant_octets, nom)
    print(json.dumps(sortie, indent=1))
    return rc


if __name__ == "__main__":
    sys.exit(main())
