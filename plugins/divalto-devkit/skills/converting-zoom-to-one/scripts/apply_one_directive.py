#!/usr/bin/env python3
"""Applique une directive d'affichage ONE sur un masque de zoom .dhsf, en
PRESERVANT l'encodage cp1252 + CRLF (jamais Edit/Write generique, qui reecrit en
UTF-8 et detruit les accents).

Deux modes :

1) Cadre invisible SFK enveloppant des objets (mise en page ONE) :
     py apply_one_directive.py --mask M --page N --cadre SFKALIGN \
         --ids 333,334,337 [--id 537] [--margin 2] [--dry-run]
   Calcule la boite englobante des objets vises, insere un [cadre] epaisseur=0
   portant le mot-cle, bumpe dernier_id.

2) Marqueur ajoute au `noms` d'un objet existant :
     py apply_one_directive.py --mask M --marker Header --target-id 424 [--dry-run]
   Ajoute le jeton au noms de l'objet (separe par ';', sans ecraser le nom logique
   existant). Cree la ligne noms si absente.

Mots-cles valides :
  cadre   : SFKPOSITIONLEFT, SFKPOSITIONRIGHT, SFKALIGN, SFKMATRICE
  marqueur: PRINCIPALE_DIV_ONE, Header

Garde-fous (mesures sur le pack std X.13) :
  - PRINCIPALE_DIV_ONE ne se pose que sur une colonne de liste (`champ_tableau`,
    `multi_choix_tableau`) : 0 sur 98 sur un champ de fiche. `--force` pour passer outre.
  - `Header` ne se pose que sur un `champ` (ou `champ_tableau`), jamais sur un texte ou un groupe.
  - un `--id` explicite deja pris est refuse ; un id present deux fois dans le masque (masque
    d'origine incoherent) fait refuser le marqueur au lieu de deviner lequel marquer.
  - `tableau_diva` n'est pas pose : une seule occurrence dans tout le standard, et dans
    `[param_onglet_page]`, pas dans `[presentation]`.
  - un cadre deja present (meme mot-cle, qui englobe deja les objets vises) n'est pas repose.
"""
import argparse
import re
import sys

SFK = {"SFKPOSITIONLEFT", "SFKPOSITIONRIGHT", "SFKALIGN", "SFKMATRICE"}
MARKERS = {"PRINCIPALE_DIV_ONE", "HEADER"}
COLONNES_DE_LISTE = {"champ_tableau", "multi_choix_tableau"}
SUBBLOCKS = {
    "presentation", "description", "param_saisie", "param_case", "param_groupbox",
    "param_tableau", "param_cadre", "param_colonne", "param_bitmapv", "param_onglet",
    "param_onglet_page", "aide_page", "touches", "traitements", "info_bulle",
    "boutons", "texte", "onglet_page",
}


def read_cp1252(path):
    with open(path, "r", encoding="cp1252", newline="") as f:
        return f.read()


def write_cp1252(path, txt):
    with open(path, "r", encoding="cp1252", newline="") as f:
        pass
    with open(path, "w", encoding="cp1252", newline="") as f:
        f.write(txt)


def parse_top_objects(lines):
    """Objets de niveau page (indent 1). Retourne (pages, max_id).
    objet = dict(open_idx, type, id, noms, lig, col, h, w).
    Les proprietes d'un objet IMBRIQUE (colonne de tableau...) ne sont pas celles de son parent ;
    `max_id` tient compte de tous les `id=` du masque et de `dernier_id`."""
    pages, page, obj, sub, max_id = [], None, None, None, 0
    for raw in lines:
        mt = re.match(r"^\s*(?:id=|dernier_id=)(\d+)\s*$", raw)
        if mt:
            max_id = max(max_id, int(mt.group(1)))
    ind = lambda s: len(s) - len(s.lstrip(" "))
    for i, raw in enumerate(lines):
        line = raw.rstrip("\r\n")
        if not line.strip():
            continue
        d = ind(line)
        body = line.strip()
        if body.startswith("[") and body.endswith("]"):
            tag = body[1:-1]
            if d == 0:
                page = {"numero": None, "objects": []} if tag == "page" else None
                if page is not None:
                    pages.append(page)
                obj = sub = None
            elif d == 1 and page is not None:
                obj = {"open_idx": i, "type": tag, "id": None, "noms": "",
                       "lig": None, "col": None, "h": None, "w": None}
                page["objects"].append(obj)
                sub = None
            elif d >= 2 and obj is not None:
                sub = tag
            continue
        if "=" not in body:
            continue
        k, _, v = body.partition("=")
        k, v = k.strip(), v.strip().strip('"')
        if page is not None and obj is None and d == 1:
            if k == "numero":
                page["numero"] = v
            continue
        if obj is None or d != 3:  # d == 3 : propriete directe de l'objet de page
            continue
        if k == "position" and "," in v:
            a, b = v.split(",")[:2]
            obj["lig"], obj["col"] = int(a), int(b)
        elif k == "noms" and sub == "presentation":
            obj["noms"] = v
        elif k == "taille" and "," in v:
            a, b = v.split(",")[:2]
            obj["h"], obj["w"] = int(a), int(b)
        elif k == "id" and sub == "presentation":
            try:
                obj["id"] = int(v)
            except ValueError:
                pass
    return pages, max_id


def bump_dernier_id(txt, gid):
    m = re.search(r"( dernier_id=)(\d+)", txt)
    if m and int(m.group(2)) < gid:
        return txt[:m.start()] + f" dernier_id={gid}" + txt[m.end():]
    return txt


def do_cadre(lines, txt, args):
    kw = args.cadre.upper()
    if kw not in SFK:
        sys.exit(f"ERREUR: mot-cle cadre invalide '{args.cadre}'. Valides: {sorted(SFK)}")
    if not args.page:
        sys.exit("ERREUR: --page requis en mode --cadre.")
    pages, max_id = parse_top_objects(lines)
    page = next((p for p in pages if p["numero"] == str(args.page)), None)
    if page is None:
        sys.exit(f"ERREUR: page {args.page} introuvable.")
    want = {int(x) for x in args.ids.split(",") if x.strip()}
    targets = [o for o in page["objects"] if o["id"] in want
               and None not in (o["lig"], o["col"], o["h"], o["w"])]
    found = {o["id"] for o in targets}
    missing = want - found
    if missing:
        sys.exit(f"ERREUR: ids absents/sans geometrie page {args.page}: {sorted(missing)}")
    m = args.margin
    top = max(min(o["lig"] for o in targets) - m, 0)
    left = max(min(o["col"] for o in targets) - m, 0)
    bottom = max(o["lig"] + o["h"] for o in targets) + m
    right = max(o["col"] + o["w"] for o in targets) + m
    for o in page["objects"]:
        if o["type"] == "cadre" and kw.lower() in (t.strip().lower() for t in o["noms"].split(";")) \
                and None not in (o["lig"], o["col"], o["h"], o["w"]) \
                and o["lig"] <= top and o["col"] <= left \
                and o["lig"] + o["h"] >= bottom and o["col"] + o["w"] >= right:
            print(f"Cadre {kw} deja present (id={o['id']}) autour de {sorted(found)} "
                  f"page {args.page} : rien a faire.")
            return None
    if args.id is not None and any(int(x) == args.id for x in re.findall(r"(?m)^\s*id=(\d+)\s*$", txt)):
        sys.exit(f"ERREUR: id={args.id} deja utilise dans le masque : deux objets ne peuvent pas partager un id.")
    gid = args.id if args.id is not None else max_id + 1
    nl = "\r\n" if "\r\n" in txt else "\n"  # on suit les fins de ligne du fichier
    block = nl.join([
        " [cadre]",
        "  [presentation]",
        f"   position={top},{left}",
        f"   taille={bottom - top},{right - left}",
        f'   noms="{kw}"',
        f"   id={gid}",
        '   wstyle="STD"',
        "  [param_cadre]",
        "   epaisseur=0",
        '   wnom_couleurcadre="TRAIT_SIMPLE_NOIR"',
        '   wnom_couleurfond="TRANS"',
        "",
    ])
    insert_idx = min(o["open_idx"] for o in targets)
    print(f"Cadre {kw} id={gid} position={top},{left} taille={bottom-top},{right-left} "
          f"(englobe {sorted(found)}) page {args.page}, insere avant ligne {insert_idx+1}")
    if args.dry_run:
        return None
    out = "".join(lines[:insert_idx] + [block] + lines[insert_idx:])
    return bump_dernier_id(out, gid)


def do_marker(lines, txt, args):
    kw = args.marker
    if kw.lower() == "tableau_diva":
        sys.exit("ERREUR: `tableau_diva` n'est pas pose par cet outil : une seule occurrence dans le "
                 "standard, dans [param_onglet_page] et non dans [presentation]. Copier l'exemple "
                 "du standard a la main.")
    if kw.upper() not in MARKERS:
        sys.exit(f"ERREUR: marqueur invalide '{kw}'. Valides: {sorted(MARKERS)}")
    # localiser la ligne id=<target> (dans une [presentation])
    id_idx = None
    indent = ""
    pat = re.compile(r"^(\s*)id=" + str(args.target_id) + r"\s*$")
    trouves = 0
    for i, raw in enumerate(lines):
        mt = pat.match(raw.rstrip("\r\n"))
        if mt:
            trouves += 1
            if id_idx is None:
                id_idx, indent = i, mt.group(1)
    if id_idx is None:
        sys.exit(f"ERREUR: objet id={args.target_id} introuvable.")
    if trouves > 1:
        sys.exit(f"ERREUR: id={args.target_id} present plusieurs fois dans le masque ({trouves} occurrences) : "
                 "masque d'origine incoherent, on ne devine pas lequel marquer.")
    # bornes du bloc [presentation] : remonter au tag [presentation], descendre au prochain [tag]
    start = id_idx
    while start > 0 and lines[start].strip() != "[presentation]":
        start -= 1
    end = id_idx
    while end + 1 < len(lines) and not lines[end + 1].strip().startswith("["):
        end += 1
    type_objet = lines[start - 1].strip().strip("[]") if start > 0 else "?"
    if kw.upper() == "HEADER" and type_objet not in ("champ", "champ_tableau") and not args.force:
        sys.exit(f"ERREUR: Header se pose sur un `champ` identifiant de la fiche, pas sur un `{type_objet}` "
                 f"(id={args.target_id}). --force pour passer outre.")
    if kw.upper() == "PRINCIPALE_DIV_ONE" and type_objet not in COLONNES_DE_LISTE and not args.force:
        sys.exit(f"ERREUR: PRINCIPALE_DIV_ONE se pose sur une colonne de liste (champ_tableau), pas sur "
                 f"un `{type_objet}` (id={args.target_id}) : jamais fait dans le standard (0 sur 98 sur un "
                 "champ de fiche). --force pour passer outre.")
    # chercher une ligne noms= dans [start, end]
    noms_idx = None
    for j in range(start, end + 1):
        if lines[j].strip().startswith("noms="):
            noms_idx = j
            break
    nl_end = "\r\n" if lines[id_idx].endswith("\r\n") else "\n"
    if noms_idx is not None:
        cur = lines[noms_idx].rstrip("\r\n")
        val = cur.split("=", 1)[1].strip().strip('"')
        tokens = [t for t in val.split(";") if t]
        if kw.lower() in (t.lower() for t in tokens):
            print(f"Marqueur '{kw}' deja present sur id={args.target_id} (noms=\"{val}\").")
            return None
        tokens.append(kw)
        newval = ";".join(tokens)
        print(f"id={args.target_id} : noms \"{val}\" -> \"{newval}\"")
        if args.dry_run:
            return None
        new_lines = list(lines)
        new_lines[noms_idx] = f'{indent}noms="{newval}"{nl_end}'
        return "".join(new_lines)
    # pas de noms : inserer une ligne juste avant id=
    print(f"id={args.target_id} : ajout noms=\"{kw}\" (absent jusque-la)")
    if args.dry_run:
        return None
    new_lines = list(lines)
    new_lines.insert(id_idx, f'{indent}noms="{kw}"{nl_end}')
    return "".join(new_lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mask", required=True)
    ap.add_argument("--cadre", help="mot-cle SFK (SFKALIGN, SFKMATRICE, SFKPOSITIONLEFT/RIGHT)")
    ap.add_argument("--marker", help="marqueur objet (Header, PRINCIPALE_DIV_ONE)")
    ap.add_argument("--page")
    ap.add_argument("--ids", help="ids des objets a englober (mode --cadre)")
    ap.add_argument("--target-id", type=int, help="id de l'objet a marquer (mode --marker)")
    ap.add_argument("--id", type=int, help="id du nouveau cadre (defaut max+1)")
    ap.add_argument("--margin", type=int, default=2)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true",
                    help="passer outre le garde-fou de type : PRINCIPALE_DIV_ONE hors colonne de liste, "
                         "Header hors champ")
    args = ap.parse_args()

    if bool(args.cadre) == bool(args.marker):
        sys.exit("ERREUR: specifier exactement un mode : --cadre OU --marker.")

    try:
        txt = read_cp1252(args.mask)
    except FileNotFoundError:
        sys.exit(f"ERREUR: masque introuvable : {args.mask}")
    except UnicodeDecodeError as e:
        sys.exit(f"ERREUR: {args.mask} contient un octet indefini en CP1252 (position {e.start}) : "
                 "fichier abime ou d'un autre encodage, rien n'a ete ecrit.")
    lines = txt.splitlines(keepends=True)

    if args.cadre:
        if not args.ids:
            sys.exit("ERREUR: --ids requis en mode --cadre.")
        out = do_cadre(lines, txt, args)
    else:
        if args.target_id is None:
            sys.exit("ERREUR: --target-id requis en mode --marker.")
        out = do_marker(lines, txt, args)

    if out is None:
        return
    write_cp1252(args.mask, out)
    print("Ecrit en cp1252. Verifier l'audit puis recompiler.")


if __name__ == "__main__":
    main()
