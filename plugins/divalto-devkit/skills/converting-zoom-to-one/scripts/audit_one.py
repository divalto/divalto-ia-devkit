#!/usr/bin/env python3
"""Audit de conformite ONE d'un masque de zoom Divalto (.dhsf).

L'adaptation ONE d'un zoom = poser des directives d'affichage dans l'attribut `noms`
des objets (cf. reference/one-rules.md), de deux familles :
  - Marqueurs sur objets    : PRINCIPALE_DIV_ONE, Header, tableau_diva
  - Cadres invisibles SFK    : SFKPOSITIONLEFT/RIGHT, SFKALIGN, SFKMATRICE
    (objets de type `cadre`, epaisseur=0)

Le script NE corrige rien et N'ajoute aucun groupe. Il :
  1. dresse l'inventaire des directives ONE presentes (verdict adapte / NON ADAPTE) ;
  2. si le masque est une SURCHARGE et qu'un `*_base.dhsf` voisin existe, liste les
     objets AJOUTES par la surcharge (absents de la base) : ces champs specifiques
     ne sont couverts par aucun cadre du standard re-merge et doivent en general
     etre places dans un cadre ONE (SFKPOSITIONLEFT/RIGHT/ALIGN/MATRICE).

Le `noms` etant une liste de jetons separes par `;` (ex. "numbfa;PRINCIPALE_DIV_ONE"),
le matching des mots-cles se fait par jeton, insensible a la casse.

Usage:
    py audit_one.py <masque.dhsf> [--json]

Encodage : .dhsf en cp1252. Lecture en cp1252, errors=replace.
"""
import argparse
import json
import os
import re
import sys

SFK_KEYWORDS = {"sfkpositionleft", "sfkpositionright", "sfkalign", "sfkmatrice"}
MARKER_KEYWORDS = {"principale_div_one", "header", "tableau_diva"}

# Tags bracketes qui ne sont PAS des objets (sous-blocs / proprietes).
SUBBLOCKS = {
    "presentation", "description", "param_saisie", "param_case", "param_groupbox",
    "param_tableau", "param_cadre", "param_colonne", "param_bitmapv", "param_onglet",
    "param_onglet_page", "aide_page", "touches", "traitements", "info_bulle",
    "boutons", "texte", "onglet_page", "masque", "defaut", "enregistrements",
    "onglet", "page",
}
# Types d'objets "champ" (candidats a une mise en cadre ONE).
FIELD_TYPES = {"champ", "champ_tableau", "case_a_cocher", "combo", "multi_choix",
               "liste", "bouton_radio", "memo"}
# Autres objets de page qu'une surcharge peut ajouter (un cadre ONE peut les envelopper).
OTHER_ADDED = {"obj_texte", "groupbox"}


def is_added_kind(t):
    """Objets qu'une surcharge peut ajouter : champs, textes, groupes, et colonnes de tableau
    (`champ_tableau`, `case_a_cocher_tableau`, `multi_choix_tableau`...)."""
    return t in FIELD_TYPES or t in OTHER_ADDED or t.endswith("_tableau")


def type_masque(path):
    with open(path, encoding="cp1252", errors="replace") as f:
        m = re.search(r"(?m)^\s*type_masque=(\d+)", f.read())
    return m.group(1) if m else None


def scan(path):
    """Scan ligne-a-ligne. Retourne (pages_order, directives, objects).
    directives = liste dict(page, obj_type, noms, family, keywords).
    objects = dict id -> dict(type, donnee, page)."""
    with open(path, encoding="cp1252", errors="replace") as f:
        lines = f.readlines()

    page = None
    obj_type = None
    cur = None
    pages_order = []
    directives = []
    objects = {}

    for raw in lines:
        s = raw.strip()
        if not s:
            continue
        if s.startswith("[") and s.endswith("]"):
            tag = s[1:-1]
            if tag == "page":
                page = "?"
            elif tag not in SUBBLOCKS:
                obj_type = tag
                cur = {"type": tag, "donnee": "", "page": page, "id": None}
            continue
        if "=" not in s:
            continue
        key, _, val = s.partition("=")
        key = key.strip()
        val = val.strip().strip('"')
        if key == "numero":
            page = val
            if val not in pages_order:
                pages_order.append(val)
            continue
        if cur is not None and key == "donnee" and not cur["donnee"]:
            cur["donnee"] = val
        if cur is not None and key == "id" and cur["id"] is None:
            try:
                cur["id"] = int(val)
                cur["page"] = page
                objects[int(val)] = cur  # ref : donnee mise a jour en place ensuite
            except ValueError:
                pass
        if key == "noms":
            tokens = [t.strip() for t in val.split(";") if t.strip()]
            low = {t.lower() for t in tokens}
            sfk = sorted(low & SFK_KEYWORDS)
            mark = sorted(low & MARKER_KEYWORDS)
            if sfk or mark:
                family = "cadre_sfk" if (obj_type == "cadre" or sfk) else "marqueur"
                directives.append({
                    "page": page, "obj_type": obj_type, "noms": val,
                    "family": family, "keywords": sfk + mark,
                })
    return pages_order, directives, objects


def find_base(path):
    """Pour une surcharge `<stem>u.dhsf`, retourne le chemin du `<stem-sans-u>_base.dhsf`
    voisin s'il existe, sinon None."""
    d = os.path.dirname(path)
    name = os.path.basename(path)
    m = re.match(r"^(.*)u\.dhsf$", name, re.IGNORECASE)
    if not m:
        return None
    base = os.path.join(d, m.group(1) + "_base.dhsf")
    return base if os.path.isfile(base) else None


def added_fields(path, base_path):
    """Objets de type champ presents dans la surcharge mais absents de la base."""
    _, _, sur_objs = scan(path)
    _, _, base_objs = scan(base_path)
    base_ids = set(base_objs)
    out = []
    for oid in sorted(set(sur_objs) - base_ids):
        o = sur_objs[oid]
        if is_added_kind(o["type"]):
            out.append({"id": oid, "type": o["type"], "donnee": o["donnee"],
                        "page": o["page"],
                        # une colonne de tableau vit dans son tableau : aucun cadre de page ne l'enveloppe
                        "imbrique": o["type"].endswith("_tableau")})
    return out


def report_md(path, pages_order, directives, added):
    out = [f"# Audit conformite ONE - `{path}`", ""]
    tm = type_masque(path)
    if tm != "2":
        out.append(f"> Note : `type_masque={tm or 'absent'}` : ce masque n'est pas un zoom (type_masque=2). "
                   "L'audit est fait quand meme, mais l'adaptation ONE vise les zooms.")
        out.append("")
    n_sfk = sum(1 for d in directives if d["family"] == "cadre_sfk")
    n_mark = sum(1 for d in directives if d["family"] == "marqueur")
    if not directives:
        out.append("## Verdict : **AUCUNE DIRECTIVE ONE**")
        out.append("")
        out.append("Aucune directive ONE trouvee (ni cadre SFK, ni marqueur "
                   "`Header`/`PRINCIPALE_DIV_ONE`). Ce n'est pas une erreur : le masque s'affiche en ONE "
                   "avec l'agencement automatique (2 colonnes), comme 83 % des zooms standard X.13. "
                   "Les directives sont un reglage a poser si le rendu ONE ne convient pas "
                   "(voir reference/one-rules.md).")
    else:
        out.append(f"## Verdict : contient des directives ONE "
                   f"({n_sfk} cadre(s) SFK, {n_mark} marqueur(s))")
        out.append("")
        by_page = {}
        for d in directives:
            by_page.setdefault(d["page"], []).append(d)
        for pg in pages_order:
            for d in by_page.get(pg, []):
                out.append(f"- p{pg} [{d['family']}] `{d['obj_type']}` "
                           f"noms=\"{d['noms']}\" -> {', '.join(d['keywords'])}")
        out.append("")

    if added is not None:
        out.append("## Champs specifiques ajoutes par la surcharge "
                   "(vs `_base.dhsf`)")
        if not added:
            out.append("- Aucun champ ajoute : la surcharge ne fait que modifier des "
                       "objets de la base. Les directives ONE viendront du re-merge.")
        else:
            out.append("Ces objets n'existent pas dans la base : aucun cadre du "
                       "standard re-merge ne les couvre. Si le rendu ONE le demande, les "
                       "**placer dans un cadre ONE** (ou les integrer a une zone SFK existante) :")
            for a in added:
                d = a["donnee"] or "(sans donnee)"
                suite = "  [colonne de tableau : non cadrable]" if a.get("imbrique") else ""
                out.append(f"- p{a['page']} `{a['type']}` id={a['id']}  {d}{suite}")
            out.append("")
            cadrables = [str(a["id"]) for a in added if not a.get("imbrique")]
            if cadrables:
                out.append("Inserer un cadre via : apply_one_directive.py --cadre "
                           f"SFKPOSITIONLEFT --page <N> --ids {','.join(cadrables)}  (ids de MEME page)")
        out.append("")

    out.append("## Rappels (placement = choix de mise en page, voir one-rules.md)")
    out.append("- `PRINCIPALE_DIV_ONE` : ~1 objet principal par page/liste ; "
               "`Header` : champs de l'entete.")
    out.append("- Cadres `SFKPOSITIONLEFT/RIGHT` (colonne), `SFKALIGN` (meme ligne), "
               "`SFKMATRICE` (tableau).")
    out.append("- Edition cp1252-safe via `scripts/apply_one_directive.py`.")
    return "\n".join(out)


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("masque")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-base", action="store_true",
                    help="ignorer la comparaison avec le _base.dhsf")
    args = ap.parse_args()

    if not os.path.isfile(args.masque):
        sys.exit(f"ERREUR: masque introuvable : {args.masque}")
    pages_order, directives, _ = scan(args.masque)
    base = None if args.no_base else find_base(args.masque)
    added = added_fields(args.masque, base) if base else None

    if args.json:
        print(json.dumps({
            "masque": args.masque,
            "adapte_one": bool(directives),
            "type_masque": type_masque(args.masque),
            "n_cadres_sfk": sum(1 for d in directives if d["family"] == "cadre_sfk"),
            "n_marqueurs": sum(1 for d in directives if d["family"] == "marqueur"),
            "base_compare": base,
            "champs_ajoutes": added if added is not None else [],
            "directives": directives,
        }, ensure_ascii=False, indent=2))
    else:
        print(report_md(args.masque, pages_order, directives, added))


if __name__ == "__main__":
    main()
