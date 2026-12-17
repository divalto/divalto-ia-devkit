#!/usr/bin/env python3
"""detect_omissions.py -- Categorie E3 : omissions structurelles.

Re-parse le dictionnaire .dhsd du standard pour reconstruire la liste de reference
des champs et des index de la table. Diffe avec les structures declarees dans l'IR du
livrable. Tout element present en source mais absent du livrable, non justifie par un
item meta.a_verifier, est remonte en erreur. Les zooms et les FK ne sont pas confrontes.
Les champs d'une fenetre `TableInsere=` sont des champs de la table : ils sont lus dans
la table inseree. Une fenetre que le dictionnaire ne resout pas remonte en info.
Table, champs et index sont compares sans tenir compte de la casse : un livrable de
documenting-erp porte les noms SQL, en majuscules (`TMPBF`, `NOTEOLD`, `INDEX_A`), le
dictionnaire les noms Divalto (`TmpBf`, `NoteOld`, `Index_A`).

Un champ est confronte sous les noms de colonne que la base lui donne (regroupements
[CHAMPR] eclates, tableaux developpes : cf. reference/cross-check-strategy.md). La zone
U<table> et le Filler ne sont jamais reportes ; les membres d'une [UNION] de table ne
sont pas confrontes. Le socle audit canonique (Ce, Ce1..CeC, Dos, UserCr, UserMo,
UserCrDh, UserMoDh, UserCrDt, UserMoDt, UserTrace) est exclu si l'entite declare
`technical.audit_fields` non vide -- on considere alors que les champs audit sont
resumes par ce flag plutot qu'enumeres en `technical.fields[]`.

Usage :
  py detect_omissions.py --ir ir.json --erp-root <path> --out detect_e3.json
"""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _dhsd_parser import parse_dhsd_file  # noqa: E402


AUDIT_CANONICAL = {
    "Ce1", "Ce2", "Ce3", "Ce4", "Ce5", "Ce6", "Ce7", "Ce8", "Ce9",
    "CeA", "CeB", "CeC", "Ce",
    "Dos", "UserCr", "UserMo", "UserCrDh", "UserMoDh",
    "UserCrDt", "UserMoDt", "UserTrace", "Filler",
}
AUDIT_CANONICAL_BAS = {n.lower() for n in AUDIT_CANONICAL}


def resolve_source(erp_root: Path, name: str) -> Path | None:
    direct = erp_root / name
    if direct.is_file():
        return direct
    for candidate in erp_root.rglob(name):
        if candidate.is_file():
            return candidate
    return None


def is_justified(element_name: str, a_verifier_items: list) -> bool:
    """Un item meta.a_verifier couvre une omission si son texte mentionne le nom de
    l'element en MOT ENTIER (insensible a la casse) : le mot « processes » ne cite pas
    le champ `Ce`."""
    motif = re.compile(r"(?<![A-Za-z0-9_])" + re.escape(element_name) + r"(?![A-Za-z0-9_])",
                       re.IGNORECASE)
    return any(motif.search(str(item)) for item in a_verifier_items)


def detect_for_entity(entity: dict, erp_root: Path) -> list[dict]:
    items: list[dict] = []
    code = entity.get("code", "?")
    structures = entity.get("structures") or {}
    a_verifier = entity.get("a_verifier") or []

    # Noms compares en minuscules (cf. en-tete) ; le rapport garde le nom du dictionnaire.
    declared_fields = {
        (f["name"] if isinstance(f, dict) else f).lower()
        for f in (structures.get("fields") or []) if f
    }
    declared_indexes = {i.lower() for i in (structures.get("indexes") or []) if i}
    primary_table = structures.get("primary_table") or code

    # 1. Dictionnaire .dhsd -- priorite au `technical.dictionary_source` declare
    # dans le livrable (convention documenting-erp), sinon heuristique sur le nom
    # de la table (`Gtt<code>.dhsd` ou `<code>dd.dhsd`).
    declared_dict = (structures.get("dictionary_source") or "").strip()
    candidate_names: list[str] = []
    if declared_dict:
        candidate_names.append(declared_dict)
    candidate_names.extend([f"Gtt{code.lower()}.dhsd", f"{code.lower()}dd.dhsd"])
    dhsd_path = None
    for candidate in candidate_names:
        dhsd_path = resolve_source(erp_root, candidate)
        if dhsd_path:
            break

    if dhsd_path is None:
        items.append({
            "entity": code,
            "severity": "info",
            "title": "Source .dhsd introuvable",
            "yaml_path": "technical.dictionary_source",
            "excerpt_deliverable": "",
            "excerpt_source": "",
            "source_ref": f"<aucun fichier .dhsd trouve sous erp-root pour table {primary_table}>",
            "challenge": (
                "Le relecteur n'a pas pu localiser le dictionnaire source pour cette entite "
                f"(essaye : {', '.join(candidate_names)}). Detection E3 partielle."
            ),
        })
    else:
        parsed = parse_dhsd_file(dhsd_path, primary_table)
        # Un champ lu dans une fenetre TableInsere= porte la chaine des tables inserees ;
        # a nom egal (casse ignoree), la premiere occurrence dans l'ordre du [CHAMPS] fait foi.
        source_fields: dict = {}
        for f in parsed.get("fields", []):
            if f.get("name"):
                source_fields.setdefault(f["name"].lower(), f)
        source_indexes = {i["name"].lower(): i for i in parsed.get("indexes", []) if i.get("name")}

        for nr in parsed.get("fenetres_non_resolues", []):
            items.append({
                "entity": code,
                "severity": "info",
                "title": f"Fenetre TableInsere={nr['cible']} non resolue",
                "yaml_path": "technical.fields",
                "excerpt_deliverable": "",
                "excerpt_source": f"[CHAMPS] de {nr['table']} : TableInsere={nr['cible']}...",
                "source_ref": f"{dhsd_path.name}",
                "challenge": (
                    f"{nr['raison'].capitalize()} ({' -> '.join(nr['chaine'])}) : les champs de "
                    "cette fenetre ne sont pas confrontes au livrable. Detection E3 partielle."
                ),
            })

        audit_flag = entity.get("audit_flag", False)
        audit_list = structures.get("audit_fields") or []
        has_audit_summary = bool(audit_list) or audit_flag

        # La zone U<table> (celle de n'importe quelle table du dictionnaire : une fenetre ou un
        # regroupement en apportent d'autres) et le bourrage Filler ne sont pas des colonnes de
        # la base (aucune des 49 734 colonnes de la base X.13 de reference) : un livrable tire
        # du schema SQL ne les porte jamais.
        zones_u = {"u" + t for t in parsed.get("tables", [])} | {"u" + primary_table.lower()}

        def hors_base(nom: str) -> bool:
            bas = nom.lower()
            return bas in zones_u or bas == "filler" or bas.startswith("filler_")

        signales: set[str] = set()
        for cle in sorted(source_fields, key=lambda k: source_fields[k]["name"]):
            champ = source_fields[cle]
            name = champ["name"]
            if cle in declared_fields or hors_base(name):
                continue
            # Un membre d'union n'est pas confronte : la base n'en garde pas toujours une
            # colonne (`PPtCatDet` : `Categorie` oui, `ContratTyp` non ; `rcfebcdd` : `Rib`
            # eclate en colonnes, `BBAN` non), et la regle n'est pas etablie.
            if champ.get("dans_union"):
                continue
            if is_justified(name, a_verifier):
                continue
            fenetre = "".join(f"TableInsere={t} -> " for t in champ.get("fenetre") or [])
            # Un regroupement ou un tableau est confronte colonne par colonne, sous les noms
            # que la base lui donne (cf. _dhsd_parser._colonnes).
            for col in champ.get("colonnes") or [name]:
                if col.lower() in declared_fields or col.lower() in signales or hors_base(col) \
                        or col.lower() == "u" + cle:
                    continue
                if has_audit_summary and col.lower() in AUDIT_CANONICAL_BAS:
                    continue
                if col != name and is_justified(col, a_verifier):
                    continue
                signales.add(col.lower())
                detail = "" if col == name else f" (colonne {col})"
                items.append({
                    "entity": code,
                    "severity": "erreur",
                    "title": f"Champ {col} absent du livrable",
                    "yaml_path": "technical.fields",
                    "excerpt_deliverable": f"technical.fields ne contient pas '{col}'",
                    "excerpt_source": f"{fenetre}[CHAMPS] Nom={name}...{detail}",
                    "source_ref": f"{dhsd_path.name}",
                    "challenge": (
                        f"Champ '{col}' declare dans le dictionnaire source mais absent de "
                        "technical.fields du livrable, sans justification dans meta.a_verifier."
                    ),
                })

        for cle in sorted(source_indexes, key=lambda k: source_indexes[k]["name"]):
            idx = source_indexes[cle]
            name = idx["name"]
            if cle in declared_indexes:
                continue
            if is_justified(name, a_verifier):
                continue
            items.append({
                "entity": code,
                "severity": "erreur",
                "title": f"Index {name} absent du livrable",
                "yaml_path": "technical.indexes",
                "excerpt_deliverable": f"technical.indexes ne contient pas '{name}'",
                "excerpt_source": f"[INDEXL] Nom={idx.get('fichier', '')},{idx.get('table', '')},{name}...",
                "source_ref": f"{dhsd_path.name}",
                "challenge": (
                    f"Index '{name}' declare dans le dictionnaire source mais absent de "
                    "technical.indexes du livrable, sans justification dans meta.a_verifier."
                ),
            })

    return items


def detect(ir: dict, erp_root: Path) -> dict:
    all_items: list[dict] = []
    for entity in ir.get("entities", []):
        all_items.extend(detect_for_entity(entity, erp_root))
    all_items.sort(key=lambda x: (x["entity"], x["yaml_path"], x["title"]))
    return {
        "category": "E3",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "items": all_items,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ir", required=True)
    ap.add_argument("--erp-root", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    ir_path = Path(args.ir)
    if not ir_path.is_file():
        print(f"ERREUR : IR introuvable : {ir_path}", file=sys.stderr)
        sys.exit(2)
    erp_root = Path(args.erp_root)
    if not erp_root.is_dir():
        print(f"ERREUR : erp-root introuvable : {erp_root}", file=sys.stderr)
        sys.exit(2)

    ir = json.loads(ir_path.read_text(encoding="utf-8"))
    result = detect(ir, erp_root)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    erreurs = sum(1 for x in result["items"] if x["severity"] == "erreur")
    infos = sum(1 for x in result["items"] if x["severity"] == "info")
    summary = {
        "category": "E3",
        "erreurs": erreurs,
        "infos": infos,
        "total_items": len(result["items"]),
        "out": str(out),
    }
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
