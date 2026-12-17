#!/usr/bin/env python3
"""Calcule un PLAN d'adaptation ONE deterministe pour un masque de zoom .dhsf.

But : eviter l'improvisation. Le placement des directives ONE suit des regles
fixes (verifiees sur le standard) que ce script applique mecaniquement, puis emet
les commandes `apply_one_directive.py` pretes a lancer. A lire/valider avant d'appliquer.

REGLES (convention standard, verifiee sur gtez000/gtez031/gtez060/gtezdtr001) :
  - PRINCIPALE_DIV_ONE : sur la COLONNE PRINCIPALE de la LISTE = le 1er `champ_tableau`
    de la page liste. JAMAIS sur un champ de fiche.
  - Header : sur le(s) `champ` IDENTIFIANT(S) de la fiche (suggestion, a choisir).
  - SFKPOSITIONLEFT / RIGHT : sur les groupes "Creation" / "Derniere modification"
    (et plus generalement deux groupes cote a cote a forcer en colonnes).
  - SFKALIGN : sur une ligne portant au moins DEUX champs (4 objets au plus), quel que soit le nom
    des champs : le standard aligne ainsi, et seuls 19 % de ses cadres englobent un champ `*_lib*`.
    PAS sur une ligne intitule + un seul champ.

SURCHARGE (`*u.dhsf` avec `_base.dhsf` voisin) : NE PAS adapter manuellement. Le
re-merge ramene les directives de la base ; seuls les champs ajoutes se traitent
ensuite. Le script le detecte et s'arrete avec la liste des ajouts.

Usage : py plan_one.py <masque.dhsf>
"""
import os
import re
import sys

SUBBLOCKS = {"presentation", "description", "param_saisie", "param_case",
    "param_groupbox", "param_tableau", "param_cadre", "param_colonne",
    "param_bitmapv", "param_onglet", "param_onglet_page", "aide_page", "touches",
    "traitements", "info_bulle", "boutons", "texte", "onglet_page", "aide",
    "param_combo", "param_liste"}
CONTAINERS = {"masque", "defaut", "enregistrements", "onglet"}
FIELD_TYPES = {"champ", "case_a_cocher", "combo", "multi_choix", "liste",
               "bouton_radio", "memo"}


def parse(path):
    """Parseur depth-agnostique : tout tag bracket qui n'est ni conteneur ni
    sous-bloc est un OBJET (capture aussi les champ_tableau imbriques)."""
    objs = []
    page = None
    cur = None
    sub = None
    for raw in open(path, encoding="cp1252", errors="replace"):
        s = raw.strip()
        if not s:
            continue
        if s.startswith("[") and s.endswith("]"):
            tag = s[1:-1]
            if tag == "page":
                page = None
                cur = None
                sub = None
            elif tag in CONTAINERS:
                cur = None
                sub = None
            elif tag in SUBBLOCKS:
                sub = tag
            else:  # objet
                cur = {"type": tag, "page": page, "id": None, "don": "",
                       "noms": "", "txt": "", "lig": None, "col": None,
                       "h": None, "w": None}
                objs.append(cur)
                sub = None
            continue
        if "=" not in s:
            continue
        k, _, v = s.partition("=")
        k = k.strip()
        v = v.strip().strip('"')
        if k == "numero":
            page = v
            continue
        if cur is None:
            continue
        if k == "position" and "," in v:
            try:
                cur["lig"], cur["col"] = [int(x) for x in v.split(",")[:2]]
            except ValueError:
                pass
        elif k == "taille" and "," in v:
            try:
                cur["h"], cur["w"] = [int(x) for x in v.split(",")[:2]]
            except ValueError:
                pass
        elif k == "id" and sub == "presentation" and cur["id"] is None:
            try:
                cur["id"] = int(v)
            except ValueError:
                pass
        elif k == "noms" and sub == "presentation":
            cur["noms"] = v
        elif k == "donnee" and not cur["don"]:
            cur["don"] = v
        elif k == "texte" and sub == "texte" and not cur["txt"]:
            cur["txt"] = v
        elif k in ("texte", "titre") and cur["type"] == "groupbox" and not cur["txt"]:
            cur["txt"] = v
    return objs


def find_base(path):
    d, name = os.path.dirname(path), os.path.basename(path)
    m = re.match(r"^(.*)u\.dhsf$", name, re.IGNORECASE)
    if not m:
        return None
    b = os.path.join(d, m.group(1) + "_base.dhsf")
    return b if os.path.isfile(b) else None


def type_masque(path):
    """Valeur de `type_masque=` de l'entete (2 = zoom), ou None si absente."""
    with open(path, encoding="cp1252", errors="replace") as f:
        m = re.search(r"(?m)^\s*type_masque=(\d+)", f.read())
    return m.group(1) if m else None


def box(objs, marge=2):
    """Boite englobante (haut, gauche, bas, droite) des objets, marge comprise -- la meme que celle du
    cadre que `apply_one_directive.py` poserait."""
    return (min(o["lig"] for o in objs) - marge, min(o["col"] for o in objs) - marge,
            max(o["lig"] + o["h"] for o in objs) + marge, max(o["col"] + o["w"] for o in objs) + marge)


def groupe_de(o, groupes):
    """Id du groupe le plus interne qui contient le centre de l'objet (None hors de tout groupe)."""
    cy, cx = o["lig"] + (o["h"] or 0) / 2, o["col"] + (o["w"] or 0) / 2
    dans = [g for g in groupes if g["lig"] <= cy <= g["lig"] + g["h"] and g["col"] <= cx <= g["col"] + g["w"]]
    return min(dans, key=lambda g: g["h"] * g["w"])["id"] if dans else None


def lignes_visuelles(objets):
    """Regroupe des objets en lignes : un objet rejoint la ligne dont le premier objet couvre son centre
    vertical. Le standard tolere un decalage d'un point entre l'intitule et ses champs (24 cadres
    SFKALIGN sur 597 d'une ligne) ; une coordonnee exacte couperait la ligne en deux."""
    lignes = []
    for o in sorted(objets, key=lambda x: (x["lig"] + (x["h"] or 0) / 2, x["col"])):
        cy = o["lig"] + (o["h"] or 0) / 2
        if lignes and lignes[-1][0]["lig"] <= cy <= lignes[-1][0]["lig"] + (lignes[-1][0]["h"] or 0):
            lignes[-1].append(o)
        else:
            lignes.append([o])
    return lignes


def meme_disposition(a, b, tol=3):
    """Deux lignes ont la meme disposition : memes types d'objets, colonne par colonne, a `tol` points pres."""
    a, b = sorted(a, key=lambda o: o["col"]), sorted(b, key=lambda o: o["col"])
    return len(a) == len(b) and all(x["type"] == y["type"] and abs(x["col"] - y["col"]) <= tol
                                    for x, y in zip(a, b))


def indicee(lignes):
    """Un meme champ est present sur CHAQUE ligne, avec un indice qui varie (`t,champ,t,1`, `t,champ,t,2`).
    Un indice sur une partie des lignes seulement est ambigu dans le standard (14 SFKMATRICE, 10 SFKALIGN)."""
    par_ligne = []
    for ligne in lignes:
        vus = {}
        for o in ligne:
            p = [x.strip() for x in o["don"].split(",")]
            if len(p) >= 4 and p[3].isdigit():
                vus[(p[0], p[1])] = p[3]
        par_ligne.append(vus)
    communs = set(par_ligne[0]).intersection(*par_ligne[1:]) if par_ligne else set()
    return any(len({v[c] for v in par_ligne}) >= 2 for c in communs)


def grilles(lignes):
    """Zones en tableau parmi les lignes d'un groupe (dans l'ordre vertical) : au moins 2 lignes
    consecutives de meme disposition, portant chacune au moins 2 champs, avec plus de 4 objets par ligne
    ou des champs indices par ligne. Quand il adapte une telle zone, le standard X.13 la met en
    SFKMATRICE 8 a 9 fois sur 10 ; des lignes empilees sans ces signes, il les aligne aussi souvent
    (98 / 73), et une pile d'intitules + UN champ n'est une matrice que 4 fois sur 61 : elles restent
    des lignes. La ligne de textes juste au-dessus, dans l'emprise de la grille, est sa ligne
    d'en-tetes de colonnes (137 SFKMATRICE sur 272 en ont une) et entre dans le cadre."""
    res, i = [], 0
    while i < len(lignes):
        j = i
        while j + 1 < len(lignes) and meme_disposition(lignes[i], lignes[j + 1]):
            j += 1
        bloc = lignes[i:j + 1]
        if len(bloc) >= 2 and all(sum(1 for o in l if o["type"] in FIELD_TYPES) >= 2 for l in bloc) \
                and (len(bloc[0]) > 4 or indicee(bloc)):
            ent = lignes[i - 1] if i > 0 else []
            if ent and all(o["type"] == "obj_texte" for o in ent):
                gauche = min(o["col"] for l in bloc for o in l) - 3
                droite = max(o["col"] + (o["w"] or 0) for l in bloc for o in l) + 3
                haut = [min(o["lig"] for o in l) for l in bloc[:2]]
                if all(gauche <= o["col"] and o["col"] + (o["w"] or 0) <= droite for o in ent) \
                        and haut[0] - min(o["lig"] for o in ent) <= haut[1] - haut[0] + 3:
                    bloc = [ent] + bloc
            res.append(bloc)
        i = j + 1
    return res


def chevauches(objs, page, ids, boite):
    """Objets de la page, hors `ids` et hors cadres, entierement dans la boite : un cadre les engloberait."""
    h, g, b, d = boite
    return [o["id"] for o in objs if o["page"] == page and o["id"] and o["id"] not in ids
            and o["type"] != "cadre" and None not in (o["lig"], o["col"], o["h"], o["w"])
            and o["lig"] >= h and o["col"] >= g and o["lig"] + o["h"] <= b and o["col"] + o["w"] <= d]


def num_page(pg):
    return int(pg) if str(pg).isdigit() else 0


# Commande prete a lancer : le script frere, par son chemin reel (aucun `$SKILL` a remplacer).
APPLY = 'py "%s"' % os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply_one_directive.py")


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        sys.exit("usage: plan_one.py <masque.dhsf>")
    path = sys.argv[1]
    nom = os.path.basename(path)
    if not os.path.isfile(path):
        sys.exit(f"ERREUR: masque introuvable : {path}")
    if nom.lower().endswith("_base.dhsf"):
        print(f"# {nom} : snapshot de la base d'une surcharge (`_base.dhsf`) : ne pas l'adapter. "
              "Il sert de reference a audit_one.py pour la surcharge voisine.")
        return
    tm = type_masque(path)
    if tm != "2":
        print(f"# {nom} : type_masque={tm or 'absent'} -> ce n'est pas un masque de zoom (type_masque=2) : "
              "pas de plan d'adaptation ONE.")
        return
    base = find_base(path)
    if re.search(r"u\.dhsf$", nom, re.IGNORECASE) and not base:
        print(f"# ATTENTION : {nom} porte le suffixe u (surcharge probable) mais n'a pas de `_base.dhsf` voisin : "
              "si c'est une surcharge, ne pas l'adapter a la main (voir audit_one.py).")
    if base:
        print(f"# {os.path.basename(path)} : SURCHARGE (base voisine detectee).")
        print("# NE PAS adapter ONE manuellement -> le re-merge X.13 ramene les "
              "directives de la base.")
        print("# Lancer audit_one.py pour la liste des champs AJOUTES a encadrer "
              "APRES re-merge.")
        return

    objs = parse(path)
    cts = [o for o in objs if o["type"] == "champ_tableau" and o["id"]]
    groups = [o for o in objs if o["type"] == "groupbox" and o["id"]]

    print(f"# PLAN ONE -- {nom} (zoom specifique)")
    print("# (ajouter --dry-run a une commande pour controler avant d'ecrire)")
    print()

    # 1. PRINCIPALE_DIV_ONE sur la 1ere colonne de liste
    if cts:
        c = cts[0]
        print(f"# 1. Colonne principale de la liste -> PRINCIPALE_DIV_ONE  ({c['don']})")
        print("#    A valider : le standard X.13 marque la 1re colonne dans 59 % des cas seulement.")
        print(f'{APPLY} --mask "{path}" --marker PRINCIPALE_DIV_ONE --target-id {c["id"]}')
    else:
        print("# 1. Aucune colonne de liste (champ_tableau) trouvee -> pas de PRINCIPALE_DIV_ONE.")
    print()

    # 2. Creation / Derniere modification -> SFKPOSITION
    crea = next((g for g in groups if g["txt"].lower().startswith("cr") and "ation" in g["txt"].lower()), None)
    modif = next((g for g in groups if "modif" in g["txt"].lower()), None)
    if crea and modif:
        print("# 2. (option) Blocs Creation / Derniere modification -> colonnes SFKPOSITION.")
        print("#    Dans le standard X.13, 17 pages sur 993 (1,7 %) enveloppent ces deux groupes : a ne faire que si")
        print("#    le rendu ONE les place mal.")
        print(f'#    {APPLY} --mask "{path}" --page {crea["page"]} --cadre SFKPOSITIONLEFT --ids {crea["id"]}   # Creation')
        print(f'#    {APPLY} --mask "{path}" --page {modif["page"]} --cadre SFKPOSITIONRIGHT --ids {modif["id"]}   # Derniere modification')
    else:
        print("# 2. Pas de couple Creation/Modification cote a cote -> rien (ou autre groupe a arbitrer).")
    print()

    # 3. SFKALIGN sur les lignes a au moins deux champs (comme le standard : le nom du champ ne compte pas)
    # Une ligne = des objets a la meme hauteur DANS UN MEME GROUPE : 779 cadres SFKALIGN du standard
    # X.13 sur 780 n'englobent que des objets d'un seul groupe (deux groupes cote a cote ne partagent
    # jamais un cadre de ligne).
    list_page = cts[0]["page"] if cts else None
    par_groupe = {}
    for o in objs:
        if o["page"] in (None, "1", "2", list_page):
            continue
        if (o["type"] in FIELD_TYPES or o["type"] == "obj_texte") and o["lig"] is not None \
                and o["col"] is not None and o["id"]:
            gps = [g for g in groups if g["page"] == o["page"] and None not in (g["lig"], g["col"], g["h"], g["w"])]
            par_groupe.setdefault((o["page"], groupe_de(o, gps)), []).append(o)
    # Les zones en tableau d'un groupe passent en SFKMATRICE ; leurs lignes ne sont plus des SFKALIGN.
    rows, mats, refus = {}, [], []
    for (pg, _g), membres in par_groupe.items():
        lignes = lignes_visuelles(membres)
        prises = set()
        for bloc in grilles(lignes):
            cellules = [o for l in bloc for o in l]
            ids = sorted(o["id"] for o in cellules)
            lig = min(o["lig"] for o in cellules)
            if any(None in (o["lig"], o["col"], o["h"], o["w"]) for o in cellules):
                refus.append(f"# p{pg} ligne {lig} : cadre SFKMATRICE non propose -- geometrie inconnue.")
                continue
            dedans = chevauches(objs, pg, ids, box(cellules))
            if dedans:
                refus.append(f"# p{pg} ligne {lig} : cadre SFKMATRICE non propose -- il chevaucherait les objets "
                             f"{','.join(map(str, dedans))} ; ses lignes sont traitees une par une.")
                continue
            mats.append((pg, lig, ids, len(bloc), len(bloc[-1])))
            prises.update(id(l) for l in bloc)
        for ligne in lignes:
            if id(ligne) not in prises:
                rows[(pg, min(x["lig"] for x in ligne), min(x["col"] for x in ligne))] = ligne
    aligns = []
    for (pg, lig, _col), os_ in sorted(rows.items(), key=lambda kv: (num_page(kv[0][0]), kv[0][1], kv[0][2])):
        fields = [o for o in os_ if o["type"] in FIELD_TYPES]
        if len(fields) >= 2:
            os_ = sorted(os_, key=lambda x: x["col"])
            ids = [o["id"] for o in os_]
            dons = ";".join(o["don"].split(",")[1] for o in fields if "," in o["don"])
            if len(os_) > 4:
                refus.append(f"# p{pg} ligne {lig} : cadre SFKALIGN non propose -- {len(os_)} objets sur la ligne "
                             "(au-dela de 4, a decouper a la main).")
            elif any(None in (o["lig"], o["col"], o["h"], o["w"]) for o in os_):
                refus.append(f"# p{pg} ligne {lig} : cadre SFKALIGN non propose -- geometrie inconnue.")
            else:
                dedans = chevauches(objs, pg, ids, box(os_))
                if dedans:
                    refus.append(f"# p{pg} ligne {lig} : cadre SFKALIGN non propose -- il chevaucherait les objets "
                                 f"{','.join(map(str, dedans))} (blocs cote a cote sur la meme ligne ?).")
                else:
                    aligns.append((pg, ids, dons))
    if refus:
        print("# 3. Lignes ecartees :")
        for l in refus:
            print(l)
    if mats:
        print("# 3. Zones en tableau (lignes de meme disposition) -> SFKMATRICE")
        for pg, lig, ids, nl, nc in sorted(mats, key=lambda m: (num_page(m[0]), m[1])):
            print(f'{APPLY} --mask "{path}" --page {pg} --cadre SFKMATRICE --ids {",".join(map(str, ids))}'
                  f'   # {nl} lignes x {nc} objets')
    if aligns:
        print("# 3. Lignes a au moins 2 champs -> SFKALIGN (max 4 objets/ligne)")
        for pg, ids, dons in aligns:
            print(f'{APPLY} --mask "{path}" --page {pg} --cadre SFKALIGN --ids {",".join(map(str, ids))}   # {dons}')
    elif not refus:
        print("# 3. Aucune ligne a 2 champs ou plus detectee -> pas de SFKALIGN. "
              "(Ne PAS aligner les simples lignes intitule + un seul champ.)")
    print()

    # 4. Header (suggestion)
    print("# 4. (option) Header sur le(s) champ(s) identifiant(s) de la fiche.")
    if cts:
        key_field = cts[0]["don"].split(",")[1] if "," in cts[0]["don"] else ""
        cand = [o for o in objs if o["type"] == "champ" and o["page"] not in (None, "1", "2", list_page)
                and o["id"] and "," in o["don"] and o["don"].split(",")[1] == key_field]
        if cand:
            print(f"#    Candidat (meme champ que la colonne principale '{key_field}') :")
            for o in cand[:2]:
                print(f'#    {APPLY} --mask "{path}" --marker Header --target-id {o["id"]}   # p{o["page"]} {o["don"]}')
        else:
            print("#    (a choisir manuellement : le champ cle de la fiche)")


if __name__ == "__main__":
    main()
