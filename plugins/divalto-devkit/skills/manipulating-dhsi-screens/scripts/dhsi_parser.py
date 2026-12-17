#!/usr/bin/env python3
"""Parseur structurel d'un masque d'impression Divalto (.dhsi) -- lecture seule.

Usage :
    py dhsi_parser.py <masque.dhsi> [--summary]

Sortie : JSON sur stdout -- en-tete [masque], lignes [enregistrements], blocs (numero,
ident_unique, type_bloc, taille / debut / fin, libelle, traitements), objets par bloc (type,
id, position, taille, donnee ou texte, noms=, rattachement a une colonne, parametres),
tableaux d'impression ([tableau_imp] et leurs colonnes, avec l'intervalle de chaque colonne),
procedures du code et appels XmiSetAttribut / XmiResetAttribut avec le nom vise.

Methode (independante de l'indentation, qui varie d'un masque a l'autre) :
- un OBJET est une section dont la ligne non vide suivante est `[presentation]` ;
- les sections suivantes, jusqu'au prochain objet, `[bloc]` ou section de tete, sont ses
  sous-sections ([presentation], [description], [param_*], [texte], [bloc_tab_xmi]...) ;
- une `[colonne]` appartient au dernier `[tableau_imp]` lu dans le meme bloc ;
- les zones de code `[diva]` et `[diva_base]` vont jusqu'au `[/diva]` suivant.

Refus : un fichier dont la premiere ligne n'est pas l'en-tete d'un masque d'impression
(`;>xwin4obj imprimante ...`) ou qui porte une `[page]` (masque ecran) n'est pas analyse. Un
fichier qui n'est pas en ISO-8859-1 + CRLF (UTF-8, double encodage, BOM, LF nu, CR isole, pas
de CRLF final) n'est pas analyse non plus : il se repare avec le skill writing-diva-files.

Codes de retour : 0 analyse rendue ; 2 pas d'analyse (fichier introuvable, illisible, mal
encode, ou qui n'est pas un masque d'impression).
"""

import argparse
import json
import os
import re
import sys

SEC = re.compile(r"^\s*\[(/?[A-Za-z0-9_]+)\]\s*$")
KV = re.compile(r"^(\s*)([A-Za-z0-9_]+)=(.*)$")
TETES = {"masque", "defaut", "enregistrements", "ressources"}
ENTETE = re.compile(r"^;>xwin4obj\s+(\S+)")
PROC = re.compile(r"^\s*(public\s+)?(procedure|function)\s+([A-Za-z0-9_]+)", re.I)
# Nom litteral = chaine suivie d'une virgule ou de la parenthese fermante ; sinon le nom est
# construit a l'execution (`'Ligne' & i`) ou porte par une variable : il n'est pas lisible ici.
APPEL = re.compile(
    r"\b(XmiSetAttribut|XmiResetAttribut)\s*\(\s*"
    r"(\"([^\"]*)\"(?=\s*[,)])|'([^']*)'(?=\s*[,)])|([^,)]*))", re.I)


# Cles que le standard X.13 ecrit TOUJOURS entre delimiteurs (`"` ou `'`, ce dernier quand la
# valeur porte un `"`), hors code et hors [enregistrements] : mesure sur les 811 masques
# d'impression du pack 223a, aucune valeur nue ni vide. `format` et `nom` sont mixtes (17 026 / 3
# et 298 / 5 valeurs nues) : ils n'y sont pas.
TOUJOURS_DELIMITEES = frozenset((
    "_blocs_transparence", "assist_noms", "assistant_famille", "assistant_modele",
    "assistant_ss_famille", "choix", "commentaires", "couleur_entete", "couleur_fond_col",
    "couleur_trait_col", "couleur_trait_ent", "couleur_traits", "date_modification", "defaut",
    "diva_apres", "diva_avant", "diva_avantgestion", "diva_init", "exemple", "feuille_style",
    "fichier", "fond", "libelle", "libelle_assistant", "module_surcharge", "noms",
    "num_blocs_associes", "style", "style_cadre", "sujet1", "texte", "utilisateur", "valeur",
    "wfonte", "wnom", "wnom_couleur", "wnom_couleurcadre", "wnom_couleurfond",
    "wnom_couleurfondcb", "wnom_couleurtraitcb", "wnom_encadr", "wnom_police", "wstyle"))


class PasUnMasqueImpression(Exception):
    """Le fichier n'est pas un masque d'impression : aucune analyse n'est rendue."""


class EncodageInvalide(PasUnMasqueImpression):
    """Le fichier n'est pas en ISO-8859-1 + CRLF : aucune analyse n'est rendue."""


# ---------------------------------------------------------------------------------------
# Encodage : copie de writing-diva-files/scripts/verify_encoding.py (detect_encoding,
# find_utf8_residue, sequences_hors_latin1, controles BOM / fins de ligne / CRLF final). Mesure :
# aucun de ces criteres ne sonne sur les 811 masques d'impression du standard X.13, les 802 du
# X.12, ni sur un workspace d'essai (14 masques).
# ---------------------------------------------------------------------------------------

def _encodage(data):
    if all(b < 0x80 for b in data):
        return "us-ascii"
    try:
        data.decode("utf-8")
        for b in data:
            if b >= 0xC0:
                return "utf-8"
            if b >= 0x80:
                return "iso-8859-1"
    except UnicodeDecodeError:
        pass
    return "iso-8859-1"


def _residu_utf8(data):
    n, i, L = 0, 0, len(data)
    while i < L:
        b = data[i]
        if b in (0xC2, 0xC3) and i + 1 < L and 0x80 <= data[i + 1] <= 0xBF:
            n += 1
            i += 2
            continue
        if b == 0xEF and data[i + 1:i + 3] == b"\xbf\xbd":
            n += 1
            i += 3
            continue
        i += 1
    return n


def _hors_latin1(data):
    n, i, L = 0, 0, len(data)
    while i < L:
        b = data[i]
        lon = 2 if 0xC4 <= b <= 0xDF else 3 if 0xE0 <= b <= 0xEF else 4 if 0xF0 <= b <= 0xF4 else 0
        if lon and data[i:i + lon] != b"\xef\xbf\xbd":
            try:
                data[i:i + lon].decode("utf-8")
                n += 1
                i += lon
                continue
            except UnicodeDecodeError:
                pass
        i += 1
    return n


def defauts_encodage(data):
    """Les defauts d'encodage d'un masque (liste de messages ASCII), vide si ISO-8859-1 + CRLF."""
    d = []
    if data[:3] == b"\xef\xbb\xbf":
        d.append("BOM UTF-8 en tete")
    enc = _encodage(data)
    if enc == "utf-8":
        d.append("encodage UTF-8 (un masque est en ISO-8859-1)")
    elif enc == "iso-8859-1":
        if _residu_utf8(data):
            d.append("sequences UTF-8 residuelles (double encodage)")
        if _hors_latin1(data):
            d.append("caracteres UTF-8 hors ISO-8859-1")
    crlf = data.count(b"\r\n")
    lf = data.count(b"\n") - crlf
    cr = data.count(b"\r") - crlf
    if lf:
        d.append("%d fin(s) de ligne LF sans CR" % lf)
    if cr:
        d.append("%d CR isole(s)" % cr)
    if data and not data.endswith(b"\r\n"):
        d.append("pas de CRLF final")
    return d


def verifier_encodage(data, nom):
    """Leve EncodageInvalide si les octets ne sont pas ceux d'un masque ISO-8859-1 + CRLF."""
    d = defauts_encodage(data)
    if d:
        raise EncodageInvalide(
            "%s n'est pas en ISO-8859-1 + CRLF (%s) : le reparer avec le skill writing-diva-files "
            "(verify_encoding.py pour le diagnostic, convert_file.py pour la conversion) ; rien "
            "lu ni ecrit ici" % (nom, "; ".join(d)))


def lire_texte(chemin):
    """Le fichier en texte ISO-8859-1 (bijectif avec les octets), apres controle d'encodage."""
    with open(chemin, "rb") as f:
        data = f.read()
    verifier_encodage(data, os.path.basename(str(chemin)))
    return data.decode("latin-1")


def delimiteur(valeur):
    """`"` ou `'` si la valeur est entre ces delimiteurs, sinon None."""
    v = (valeur or "").strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[0]
    return None


def decouper(texte):
    """Lignes sans leur fin (CR/LF retires). Decoupage sur LF seulement : `splitlines`
    couperait aussi sur des octets 0x85 ou 0x0c que l'ISO-8859-1 peut porter."""
    return [l[:-1] if l.endswith("\r") else l for l in texte.split("\n")]


def paire(valeur):
    """`y,x` ou `h,L` -> (int, int), sinon None."""
    p = [x.strip() for x in (valeur or "").split(",")]
    if len(p) == 2 and all(x.lstrip("-").isdigit() for x in p):
        return int(p[0]), int(p[1])
    return None


def entier(valeur):
    v = (valeur or "").strip()
    return int(v) if v.lstrip("-").isdigit() else None


def sans_guillemets(valeur):
    """`"Bloc_Fond_Av"` -> `Bloc_Fond_Av` ; une valeur sans guillemets est rendue telle quelle."""
    v = (valeur or "").strip()
    if len(v) >= 2 and v[0] == v[-1] == '"':
        return v[1:-1]
    return valeur


def noms_de(valeur):
    """`noms="a;b"` -> ["a", "b"] (la documentation Ymig : noms separes par `;`)."""
    v = (valeur or "").strip()
    if len(v) >= 2 and v[0] == v[-1] == '"':
        v = v[1:-1]
    return [n.strip() for n in v.split(";") if n.strip()]


def sans_commentaire(ligne):
    """Coupe le commentaire `;` d'une ligne de code, hors des chaines."""
    quote = None
    for i, c in enumerate(ligne):
        if quote:
            if c == quote:
                quote = None
        elif c in ("'", '"'):
            quote = c
        elif c == ";":
            return ligne[:i]
    return ligne


def verifier_masque_impression(lignes):
    """Leve PasUnMasqueImpression si ce n'est pas un masque d'impression."""
    m = ENTETE.match(lignes[0]) if lignes else None
    if not m:
        raise PasUnMasqueImpression(
            "la premiere ligne n'est pas l'en-tete d'un masque Xwin (;>xwin4obj ...)")
    if m.group(1).lower() != "imprimante":
        raise PasUnMasqueImpression(
            "en-tete '%s' : ce n'est pas un masque d'impression (un masque ecran .dhsf se "
            "traite avec le skill manipulating-dhsf-screens)" % m.group(1))


def analyser_texte(texte, nom="<texte>"):
    """Analyse un masque d'impression donne en texte. Rend un dict (voir `analyser`)."""
    lignes = decouper(texte)
    verifier_masque_impression(lignes)
    n = len(lignes)
    masque = []
    enregistrements = []
    blocs = []
    objets = []
    procedures = []
    appels = []
    zones_code = []
    zone = None
    sub = None
    code = None          # "diva" / "diva_base" quand on est dans une zone de code
    bloc = None
    tableau = None
    obj = None
    proc = None
    pages = 0
    non_delimitees = []
    for i, l in enumerate(lignes):
        num = i + 1
        m = SEC.match(l)
        if code:
            if m and m.group(1).lower() == "/diva":
                zones_code[-1]["fin"] = num
                code = None
                proc = None
                continue
            brut = l.strip()
            if not brut or brut.startswith(";"):
                continue
            utile = sans_commentaire(l)
            mp = PROC.match(utile)
            if mp:
                proc = mp.group(3)
                procedures.append({"nom": proc, "public": bool(mp.group(1)),
                                   "zone": code, "ligne": num})
            for ma in APPEL.finditer(utile):
                litteral = ma.group(3) if ma.group(3) is not None else ma.group(4)
                appels.append({
                    "api": "XmiSetAttribut" if ma.group(1).lower() == "xmisetattribut"
                    else "XmiResetAttribut",
                    "nom": litteral,
                    "expression": None if litteral is not None else (ma.group(5) or "").strip(),
                    "zone": code, "ligne": num, "procedure": proc})
            continue
        if m:
            s = m.group(1).lower()
            if s in ("diva", "diva_base"):
                code = s
                zones_code.append({"zone": s, "debut": num, "fin": None})
                zone, sub, obj = None, None, None
                continue
            if s.startswith("/"):
                continue
            if s == "page":
                pages += 1
            j = i + 1
            while j < n and not lignes[j].strip():
                j += 1
            suivant = SEC.match(lignes[j]) if j < n else None
            if suivant and suivant.group(1).lower() == "presentation" and s != "presentation":
                obj = {"type": s, "ligne": num, "bloc": bloc, "attributs": [],
                       "tableau": tableau if s == "colonne" else None}
                objets.append(obj)
                if s == "tableau_imp":
                    tableau = obj
                zone, sub = "objet", None
            elif s == "bloc":
                bloc = {"rang": len(blocs) + 1, "ligne": num, "attributs": []}
                blocs.append(bloc)
                tableau, obj = None, None
                zone, sub = "bloc", None
            elif s == "masque":
                zone, sub = "masque", None
            elif s == "enregistrements":
                zone, sub = "enregistrements", None
            elif s in TETES:
                zone, sub = "autre", None
            elif zone in ("objet", "bloc", "masque"):
                sub = s
            else:
                zone, sub = "autre", None
            continue
        if zone == "enregistrements":
            if l.strip():
                enregistrements.append({"ligne": num, "texte": l.strip()})
            continue
        kv = KV.match(l)
        if not kv:
            continue
        att = {"section": sub, "cle": kv.group(2).lower(), "valeur": kv.group(3).strip(),
               "ligne": num}
        if att["cle"] in TOUJOURS_DELIMITEES and delimiteur(att["valeur"]) is None:
            non_delimitees.append({"ligne": num, "cle": att["cle"], "valeur": att["valeur"]})
        if zone == "masque":
            masque.append(att)
        elif zone == "bloc" and bloc is not None:
            bloc["attributs"].append(att)
        elif zone == "objet" and obj is not None:
            obj["attributs"].append(att)
    if pages:
        raise PasUnMasqueImpression(
            "%d section(s) [page] : c'est la structure d'un masque ecran, pas d'un masque "
            "d'impression" % pages)
    r = construire(nom, lignes, masque, enregistrements, blocs, objets, procedures,
                   appels, zones_code)
    r["valeurs_non_delimitees"] = non_delimitees
    return r


def val(attributs, cle, section="*"):
    """Premiere valeur de `cle` (dans `section` si donnee, `None` = niveau objet/bloc)."""
    for a in attributs:
        if a["cle"] == cle and (section == "*" or a["section"] == section):
            return a["valeur"]
    return None


def carte(attributs):
    """{"section.cle": valeur} -- valeurs repetees jointes par " | " (ordre du fichier)."""
    d = {}
    for a in attributs:
        k = "%s.%s" % (a["section"], a["cle"]) if a["section"] else a["cle"]
        d[k] = d[k] + " | " + a["valeur"] if k in d else a["valeur"]
    return d


def construire(nom, lignes, masque, enregistrements, blocs, objets, procedures, appels,
               zones_code):
    sortie_blocs = []
    for b in blocs:
        b["numero"] = entier(val(b["attributs"], "numero", None))
        b["ident_unique"] = entier(val(b["attributs"], "ident_unique", None))
        sortie_blocs.append({
            "rang": b["rang"], "ligne": b["ligne"], "numero": b["numero"],
            "ident_unique": b["ident_unique"],
            "libelle": sans_guillemets(val(b["attributs"], "libelle", None)),
            "type_bloc": val(b["attributs"], "type_bloc", None),
            "taille": entier(val(b["attributs"], "taille", None)),
            "debut": entier(val(b["attributs"], "debut", None)),
            "fin": entier(val(b["attributs"], "fin", None)),
            "traitements": {k: sans_guillemets(val(b["attributs"], k, None))
                            for k in ("diva_avantgestion", "diva_avant", "diva_apres")
                            if val(b["attributs"], k, None) is not None},
            "attributs": carte(b["attributs"]),
            "objets": [],
        })
    par_rang = {b["rang"]: sb for b, sb in zip(blocs, sortie_blocs)}

    sortie_objets = []
    tableaux = {}
    for o in objets:
        a = o["attributs"]
        pos = val(a, "position", "presentation")
        tai = val(a, "taille", "presentation")
        so = {
            "type": o["type"], "ligne": o["ligne"],
            "id": entier(val(a, "id", "presentation")),
            "bloc_numero": o["bloc"]["numero"] if o["bloc"] else None,
            "bloc_ident_unique": o["bloc"]["ident_unique"] if o["bloc"] else None,
            "position": paire(pos), "taille": paire(tai),
            "donnee": val(a, "donnee", "description"),
            "texte": val(a, "texte", "texte"),
            "noms": noms_de(val(a, "noms", "presentation")),
            "id_tableau_parent_xmi": entier(val(a, "id_tableau_parent_xmi", "presentation")),
            "id_colonne_xmi": entier(val(a, "id_colonne_xmi", "presentation")),
            "parametres": {k: v for k, v in carte(a).items()
                           if (k.split(".")[0] or "").startswith("param_")},
            "attributs": carte(a),
        }
        o["sortie"] = so
        sortie_objets.append(so)
        if o["bloc"]:
            par_rang[o["bloc"]["rang"]]["objets"].append(so["id"])
        if o["type"] == "tableau_imp" and so["id"] is not None:
            tableaux[so["id"]] = {"id": so["id"], "ligne": o["ligne"],
                                  "bloc_numero": so["bloc_numero"],
                                  "bloc_ident_unique": so["bloc_ident_unique"],
                                  "position": so["position"], "taille": so["taille"],
                                  "blocs_du_tableau": [
                                      entier(x["valeur"]) for x in a
                                      if x["cle"] == "ident_unique_bloc"],
                                  "colonnes": []}
    for o in objets:
        if o["type"] != "colonne" or o["tableau"] is None:
            continue
        tid = o["tableau"]["sortie"]["id"]
        if tid in tableaux:
            tableaux[tid]["colonnes"].append({
                "id": o["sortie"]["id"], "ligne": o["ligne"],
                "largeur": entier(val(o["attributs"], "largeur_colonne", "param_colonne")),
                "libelle": sans_guillemets(val(o["attributs"], "libelle", "param_colonne"))})
    for t in tableaux.values():
        x = t["position"][1] if t["position"] else None
        largeurs = [c["largeur"] for c in t["colonnes"]]
        t["somme_largeurs"] = sum(largeurs) if largeurs and None not in largeurs else None
        for c in t["colonnes"]:
            if x is None or c["largeur"] is None:
                c["debut"] = c["fin"] = None
                x = None
                continue
            c["debut"], c["fin"] = x, x + c["largeur"]
            x = c["fin"]

    noms = {}
    for so in sortie_objets:
        for nm in so["noms"]:
            noms.setdefault(nm.lower(), []).append(so["id"])

    return {
        "fichier": nom,
        "entete": lignes[0] if lignes else "",
        "masque": carte(masque),
        "enregistrements": enregistrements,
        "blocs": sortie_blocs,
        "objets": sortie_objets,
        "tableaux": sorted(tableaux.values(), key=lambda t: t["ligne"]),
        "noms": noms,
        "code": {"zones": zones_code, "procedures": procedures, "appels_xmi": appels},
    }


def analyser(chemin):
    """Analyse un fichier .dhsi. Leve OSError (illisible) ou PasUnMasqueImpression."""
    return analyser_texte(lire_texte(chemin), os.path.basename(str(chemin)))


# ---------------------------------------------------------------------------------------
# Rattachement a une colonne (partage par le comparateur et la validation)
# ---------------------------------------------------------------------------------------

def index_tableaux(analyse):
    return {t["id"]: t for t in analyse["tableaux"]}


def rattachement(obj, tableaux):
    """None si l'objet ne porte pas `id_colonne_xmi` ; sinon un dict :
    {"parent", "colonne", "resolu", "debut", "fin", "dans_sa_colonne"} -- `resolu` : le
    tableau `id_tableau_parent_xmi` existe dans le masque et porte une `[colonne] id=` egale
    a `id_colonne_xmi` ; `dans_sa_colonne` : l'abscisse de l'objet (2e nombre de `position`)
    tombe dans [debut, fin[ de cette colonne (None si non calculable)."""
    col = obj.get("id_colonne_xmi")
    if col is None:
        return None
    parent = obj.get("id_tableau_parent_xmi")
    r = {"parent": parent, "colonne": col, "resolu": False, "debut": None, "fin": None,
         "dans_sa_colonne": None}
    t = tableaux.get(parent)
    if t is None:
        return r
    for c in t["colonnes"]:
        if c["id"] == col:
            r["resolu"] = True
            r["debut"], r["fin"] = c["debut"], c["fin"]
            x = obj["position"][1] if obj.get("position") else None
            if x is not None and c["debut"] is not None:
                r["dans_sa_colonne"] = c["debut"] <= x < c["fin"]
            return r
    return r


def resume(analyse):
    types = {}
    for o in analyse["objets"]:
        types[o["type"]] = types.get(o["type"], 0) + 1
    tableaux = index_tableaux(analyse)
    refs = [rattachement(o, tableaux) for o in analyse["objets"]]
    refs = [r for r in refs if r is not None]
    return {
        "fichier": analyse["fichier"],
        "blocs": len(analyse["blocs"]),
        "types_bloc": _compte(b["type_bloc"] or "(absent)" for b in analyse["blocs"]),
        "objets": len(analyse["objets"]),
        "objets_par_type": dict(sorted(types.items())),
        "tableaux": [{"id": t["id"], "bloc_numero": t["bloc_numero"],
                      "colonnes": len(t["colonnes"]), "somme_largeurs": t["somme_largeurs"],
                      "largeur": t["taille"][1] if t["taille"] else None}
                     for t in analyse["tableaux"]],
        "rattachements_colonne": len(refs),
        "rattachements_non_resolus": sum(1 for r in refs if not r["resolu"]),
        "noms": sorted(analyse["noms"]),
        "procedures": len(analyse["code"]["procedures"]),
        "appels_xmi": len(analyse["code"]["appels_xmi"]),
    }


def _compte(it):
    d = {}
    for x in it:
        d[x] = d.get(x, 0) + 1
    return d


def main():
    p = argparse.ArgumentParser(
        description="Parse un masque d'impression .dhsi en arbre JSON (lecture seule).")
    p.add_argument("masque", help="Fichier .dhsi")
    p.add_argument("--summary", action="store_true",
                   help="Rend les compteurs seulement (blocs, objets, tableaux, noms, code).")
    a = p.parse_args()
    if not os.path.isfile(a.masque):
        print(json.dumps({"error": "fichier introuvable : %s" % a.masque}))
        return 2
    try:
        analyse = analyser(a.masque)
    except PasUnMasqueImpression as e:
        print(json.dumps({"error": "refus : %s : %s" % (os.path.basename(a.masque), e)}))
        return 2
    except OSError as e:
        print(json.dumps({"error": "fichier illisible : %s" % e}))
        return 2
    print(json.dumps(resume(analyse) if a.summary else analyse, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
