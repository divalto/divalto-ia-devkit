#!/usr/bin/env python3
"""Scaffolde une surcharge masque .dhsf depuis le fichier standard.

A partir d'un .dhsf standard livre, ce script :
1. Lit le timestamp de l'en-tete (`;>xwin4obj 7.0 <TIMESTAMP>`)
2. Cree dans le repertoire de sortie deux fichiers :
   - `<base>u.dhsf` : copie du standard avec les 5 proprietes `[masque]` modifiees
     pour declarer la surcharge (cf. reference/dhsf-overwrite-pattern.md),
     PLUS la migration `[diva]` -> `[diva_base]` + derivation `[diva]` user
     depuis `[enregistrements]` (cf. reference/dhsf-overwrite-pattern.md section
     "Sections [diva] / [diva_base]")
   - `<base>_base.dhsf` : copie EXACTE du standard (compagnon, ne pas editer)
3. Preserve l'encodage ISO-8859-1 + CRLF

Modifications appliquees a `<base>u.dhsf` dans la section `[masque]` :
- AJOUTE   `surcharge=oui`
- AJOUTE   `date_modif_base="<TIMESTAMP_STANDARD>"`
- AJOUTE   `niveau_surcharge=1`
- REMPLACE `dernier_id=<N>` par `dernier_id=1000000`
- REMPLACE `dernier_id_page=<N>` par `dernier_id_page=100000`

Si une propriete existe deja avec une valeur differente (cas surcharge
preexistante), elle est mise a jour en gardant l'indentation de sa ligne. Si elle
est absente, elle est ajoutee en tete du bloc `[masque]` (apres la ligne
`[masque]`), avec l'indentation des autres proprietes du bloc.

Migration `[diva]` -> `[diva_base]` (2026-05-27) :
- L'ancien bloc `[diva]...[/diva]` du standard est renomme en `[diva_base]...[/diva]`
- Un nouveau bloc `[diva]...[/diva]` est insere AVANT, contenant la **derivation
  lowercase** des records depuis la section `[enregistrements]` du masque
  (extensions `.dhsd` -> `Public Record`, `.dhoq`/`.dhsq` -> `Public RecordSql`).
- Sans cette migration, la compilation echoue avec erreur 210 sur les
  `Public Procedure` du `[diva]` standard preserve dans le masque user.

Ergonomie sortie AGL -- aspects cosmetiques non traites :
La comparaison bit-a-bit avec la sortie AGL revelait 5 divergences cosmetiques,
fonctionnellement equivalentes mais source de bruit SVN au premier `Save` AGL (la 5e
est traitee) :
1. `;>xwin4obj <ver> <timestamp>` -- la sortie AGL met la date de la modif vs
   la date du standard (le script copie la valeur standard tel quel)
2. `utilisateur` -- la sortie AGL met le user de la session vs le user du standard
3. `date_modification` -- la sortie AGL met la date courante vs la date du standard
4. Ordre des 3 proprietes surcharge dans `[masque]` -- AGL disperse (apres
   `dernier_id` / `dernier_id_page`) ; ce script les groupe en tete
5. Indentation -- AGL met un espace de tete devant `dernier_id` / `dernier_id_page`.
   TRAITEE : ce n'etait pas cosmetique pour le skill lui-meme (#781), voir
   `apply_surcharge_modifications`. L'indentation que l'AGL donne aux trois proprietes
   ajoutees n'est pas mesuree : le pack standard ne contient aucune surcharge.
Les points 1 a 4 ne sont pas traites par ce script : le fichier produit les garde
sous la forme decrite ci-dessus.

Refus -- une surcharge de surcharge n'est pas produite (exit 1, rien n'est ecrit) :
- `--niveau` autre que 1 ;
- un masque donne qui est deja une surcharge : `surcharge=`, `date_modif_base=` ou
  `niveau_surcharge=` dans `[masque]`, ou un `[diva_base]` non vide. Aucun des 2 438 masques du
  standard X.13 n'en porte un (leur unique `[diva_base]` est vide).
La structure d'une surcharge de niveau 2 (son `[diva_base]`, sa plage d'id) n'est pas etablie.
Sur une surcharge, le script sortait en 0 avec deux `[diva_base]` (un seul est attendu, cf.
`_strip_empty_diva_base`) et `dernier_id` ramene a 1000000, sous le compteur qu'elle portait
(1000002 -> 1000000).

Usage :
    py surcharge_mask.py --standard <chemin_standard.dhsf> --output-dir <dest>

Sortie JSON (stdout) :
    {
        "standard": "<chemin>",
        "user_mask": "<dest>/<base>u.dhsf",
        "base_mask": "<dest>/<base>_base.dhsf",
        "date_modif_base": "20211115165338",
        "niveau_surcharge": 1,
        "proprietes_modifiees": [...],
        "diva_migration": {
            "migrated": true,
            "derived_records_count": <N>,
            "derived_records": ["Public Record ...", ...]
        },
        "rappels": [...]
    }

Exit codes :
    0 = succes
    1 = erreur utilisateur (standard introuvable, nom invalide, masque deja surcharge,
        --niveau autre que 1, ...)
    2 = erreur interne
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

# La relecture est partagee par les ecrivains du skill : elle vit dans dhsf_modify.py.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dhsf_modify import PLAGE_SURCHARGE, relire_ecriture  # noqa: E402


# En-tete xwin4obj : ;>xwin4obj   7.0   <TIMESTAMP>
HEADER_REGEX = re.compile(r"^;>xwin4obj\s+\S+\s+(\d{14})", re.IGNORECASE)

# Proprietes [masque] que l'on cherche / remplace (cle = nom propriete)
PROP_REGEX = {
    "dernier_id":      re.compile(r"^(dernier_id\s*=\s*)\d+", re.IGNORECASE),
    "dernier_id_page": re.compile(r"^(dernier_id_page\s*=\s*)\d+", re.IGNORECASE),
    "surcharge":       re.compile(r"^(surcharge\s*=\s*)\S+", re.IGNORECASE),
    "date_modif_base": re.compile(r'^(date_modif_base\s*=\s*)"[^"]*"', re.IGNORECASE),
    "niveau_surcharge":re.compile(r"^(niveau_surcharge\s*=\s*)\d+", re.IGNORECASE),
}

# Valeurs cibles pour la surcharge : la plage que dhsf_modify.py fait respecter ensuite.
TARGET_DERNIER_ID = PLAGE_SURCHARGE["dernier_id"]
TARGET_DERNIER_ID_PAGE = PLAGE_SURCHARGE["dernier_id_page"]


def read_dhsf(path: Path) -> bytes:
    return path.read_bytes()


def write_dhsf(path: Path, raw: bytes) -> dict:
    """Ecrit puis RELIT : rend le dict de relecture, qui fonde le verdict du script."""
    path.write_bytes(raw)
    return relire_ecriture(path, raw)


def extract_standard_timestamp(content: str) -> str | None:
    """Lit le timestamp du standard depuis l'en-tete `;>xwin4obj 7.0 <TS>`."""
    for line in content.splitlines():
        m = HEADER_REGEX.match(line.strip())
        if m:
            return m.group(1)
    return None


def derive_user_mask_name(standard_basename: str) -> str:
    """Calcule le nom du masque user : `<base>u.dhsf`.

    Exemple : `gtez000_sql.dhsf` -> `gtez000_sqlu.dhsf`
    """
    stem, ext = os.path.splitext(standard_basename)
    return f"{stem}u{ext}"


def derive_base_mask_name(standard_basename: str) -> str:
    """Calcule le nom du compagnon : `<base>_base.dhsf`.

    Exemple : `gtez000_sql.dhsf` -> `gtez000_sql_base.dhsf`
    """
    stem, ext = os.path.splitext(standard_basename)
    return f"{stem}_base{ext}"


# Pattern d'une ligne de [enregistrements] :
#   "<file.ext>",,<rec>,<alias>,<size>,<flag>
# (indentation tolere, guillemets autour de file uniquement, ',,' double virgule
#  signifie un champ vide intermediaire)
_ENR_LINE_RE = re.compile(
    r'^\s*"([^"]+)"\s*,\s*,\s*([^,\s]+)\s*,\s*([^,\s]+)\s*,',
    re.IGNORECASE,
)


def derive_diva_from_enregistrements(content: str) -> list[str]:
    """ -- derive le bloc `[diva]` user depuis `[enregistrements]`.

    Pour chaque ligne valide de `[enregistrements]` :
      - Extension `.dhsd` -> `Public Record "<file>" <rec> <alias>`
      - Extension `.dhoq` / `.dhsq` -> `Public RecordSql "<file>" <rec> <alias>`
      - Autres extensions ignorees (typiquement non observees)

    Tous les noms (file, rec, alias) sont mis en lowercase (datapoint canonique
    AGL : `[diva]` user en lowercase, cf. dhsf-overwrite-pattern.md section
    "Pattern [diva] user").

    Lignes commentaires (`;...`) et lignes vides ignorees.

    Retourne la liste ordonnee des lignes derivees (sans `[diva]` / `[/diva]`).
    """
    lines = content.split("\r\n")
    in_enr = False
    derived: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.lower() == "[enregistrements]":
            in_enr = True
            continue
        if in_enr and stripped.startswith("[") and stripped.endswith("]"):
            # Section [enregistrements] terminee
            break
        if not in_enr:
            continue
        if not stripped or stripped.startswith(";"):
            continue
        m = _ENR_LINE_RE.match(line)
        if not m:
            continue
        file_raw, rec, alias = m.group(1), m.group(2), m.group(3)
        ext = os.path.splitext(file_raw)[1].lower()
        if ext == ".dhsd":
            kind = "Record"
        elif ext in (".dhoq", ".dhsq"):
            kind = "RecordSql"
        else:
            # Extension inattendue -- on ignore (le linter du skill alertera)
            continue
        derived.append(
            f'Public {kind} "{file_raw.lower()}" {rec.lower()} {alias.lower()}'
        )
    return derived


# Les cles qu'une surcharge porte dans [masque] et qu'aucun masque du standard X.13 ne porte
# (0 sur 2 438). `module_surcharge=`, que 181 masques du standard portent, n'en est pas une.
_CLE_DE_SURCHARGE_RE = re.compile(r"^\s*(surcharge|date_modif_base|niveau_surcharge)\s*=",
                                  re.IGNORECASE)


def signes_de_surcharge(content: str) -> list[str]:
    """Ce qui, dans le masque donne, dit qu'il est deja une surcharge (liste vide sinon).

    Une cle de surcharge dans `[masque]`, a toute indentation, ou un `[diva_base]` non vide
    (une ligne qui n'est ni blanche ni un commentaire). Le nom du fichier n'en fait pas partie :
    des masques du standard finissent par `u` sans etre des surcharges.
    """
    lines = content.split("\r\n")
    signes: list[str] = []
    in_masque = False
    for line in lines:
        s = line.strip()
        if s.lower() == "[masque]":
            in_masque = True
            continue
        if in_masque and s.startswith("[") and s.endswith("]"):
            break
        if in_masque:
            m = _CLE_DE_SURCHARGE_RE.match(line)
            if m:
                signes.append("%s= dans [masque]" % m.group(1).lower())
    i, n = 0, len(lines)
    while i < n:
        if lines[i].strip().lower() == "[diva_base]":
            j = i + 1
            while j < n and lines[j].strip().lower() != "[/diva]":
                j += 1
            if any(b.strip() and not b.strip().startswith(";") for b in lines[i + 1:j]):
                signes.append("[diva_base] non vide (ligne %d)" % (i + 1))
                break
            i = j
        i += 1
    return signes


def _strip_empty_diva_base(lines: list[str]) -> tuple[list[str], int]:
    """Retire les blocs `[diva_base]...[/diva]` VIDES (placeholder du standard non
    surcharge : le template/standard se termine par un `[diva_base]\\n[/diva]` vide).

    Sans ca, le renommage `[diva]` -> `[diva_base]` de migrate_diva_to_base cree un
    `[diva_base]` en DOUBLE (placeholder vide + bloc renomme) (#14, #95).

    Un bloc est considere VIDE s'il ne contient que des lignes blanches ou des
    commentaires (`;...`). Les blocs non vides (deja surcharges) sont preserves.
    """
    out: list[str] = []
    removed = 0
    i = 0
    n = len(lines)
    while i < n:
        if lines[i].strip().lower() == "[diva_base]":
            j = i + 1
            while j < n and lines[j].strip().lower() != "[/diva]":
                j += 1
            if j < n:  # [/diva] fermant trouve
                body = lines[i + 1:j]
                if all((not b.strip()) or b.strip().startswith(";") for b in body):
                    removed += 1
                    i = j + 1  # sauter tout le bloc vide, [/diva] inclus
                    continue
        out.append(lines[i])
        i += 1
    return out, removed


def migrate_diva_to_base(content: str, derived_block: list[str]) -> tuple[str, dict]:
    """ -- migre `[diva]` -> `[diva_base]` et insere un nouveau `[diva]`.

    Mecanique :
    1. Repere le bloc `[diva]...[/diva]` existant (= standard preserve par la copie)
    2. Renomme la balise d'ouverture `[diva]` en `[diva_base]`
    3. Insere AVANT cet ancien bloc un nouveau bloc `[diva]\\n<derived>\\n[/diva]`

    Resultat attendu (cf. dhsf-overwrite-pattern.md) :
        [diva]
        Public Record "..." ...      ; derives lowercase depuis [enregistrements]
        ...
        [/diva]
        [diva_base]
        ;; Copie EXACTE du [diva] standard
        Public Record ...
        Public Procedure ...
        ...
        [/diva]

    Args :
        content        : contenu du fichier user a transformer
        derived_block  : sortie de derive_diva_from_enregistrements()

    Retourne (content_modifie, stats_dict). Si `[diva]` introuvable, retourne
    content inchange + stats avec `migrated=false`.
    """
    lines = content.split("\r\n")
    # #14/#95 : retirer le(s) [diva_base]...[/diva] VIDE(s) preexistant(s) avant de
    # renommer [diva] -> [diva_base], sinon on obtient un [diva_base] en double.
    lines, removed_empty = _strip_empty_diva_base(lines)
    diva_open = None
    diva_close = None
    for i, line in enumerate(lines):
        s = line.strip()
        if s.lower() == "[diva]" and diva_open is None:
            diva_open = i
            continue
        if diva_open is not None and s.lower() == "[/diva]":
            diva_close = i
            break

    if diva_open is None or diva_close is None:
        return content, {
            "migrated": False,
            "reason": "Section [diva]...[/diva] introuvable dans le masque",
            "derived_records_count": 0,
            "derived_records": [],
        }

    # Renommer la balise d'ouverture du bloc existant en [diva_base]
    lines[diva_open] = "[diva_base]"

    # Construire le nouveau bloc [diva] (avec ligne vide finale avant [/diva]
    # pour preserver la convention de mise en forme observee dans la doc)
    new_diva_block = ["[diva]"] + derived_block + [""] + ["[/diva]"]

    # Inserer juste avant l'ancien bloc (devenu [diva_base])
    lines = lines[:diva_open] + new_diva_block + lines[diva_open:]

    return "\r\n".join(lines), {
        "migrated": True,
        "derived_records_count": len(derived_block),
        "derived_records": derived_block,
        "removed_empty_diva_base": removed_empty,
    }


def apply_surcharge_modifications(
    content: str, timestamp_standard: str, niveau: int
) -> tuple[str, list[dict]]:
    """Modifie la section `[masque]` pour declarer la surcharge.

    Retourne (content_modifie, liste_des_modifications_pour_rapport).
    """
    lines = content.split("\r\n")
    modifications: list[dict] = []

    # Localiser la section [masque] : entre la ligne `[masque]` et la prochaine `[...]` au top-level
    start = None
    end = None
    for i, line in enumerate(lines):
        s = line.strip()
        if s.lower() == "[masque]":
            start = i
            continue
        if start is not None and s.startswith("[") and s.endswith("]"):
            end = i
            break
    if start is None:
        raise ValueError("Section [masque] introuvable dans le fichier standard")
    if end is None:
        end = len(lines)

    # Indentation des proprietes : celle du bloc lui-meme (une espace sur tous les masques
    # du standard X.13). En colonne 0, la section devenait illisible au parser du skill, et
    # add-field / add-column / add-page / add-groupbox allouaient dans la plage du standard (#781).
    indent = ""
    for i in range(start + 1, end):
        if lines[i].strip() and not lines[i].strip().startswith(";"):
            indent = lines[i][:len(lines[i]) - len(lines[i].lstrip())]
            break

    # Trouver les proprietes existantes et leurs index
    existing: dict[str, int] = {}
    for i in range(start + 1, end):
        for key, pattern in PROP_REGEX.items():
            if pattern.match(lines[i].strip()):
                existing[key] = i
                break

    # Remplacements / ajouts cibles
    targets = {
        "surcharge":        ("surcharge=oui",                        "ajoute"),
        "date_modif_base":  (f'date_modif_base="{timestamp_standard}"', "ajoute"),
        "niveau_surcharge": (f"niveau_surcharge={niveau}",            "ajoute"),
        "dernier_id":       (f"dernier_id={TARGET_DERNIER_ID}",      "remplace"),
        "dernier_id_page":  (f"dernier_id_page={TARGET_DERNIER_ID_PAGE}", "remplace"),
    }

    # Phase 1 : remplacements (proprietes existantes)
    for key, (new_line, _action) in targets.items():
        if key in existing:
            idx = existing[key]
            old = lines[idx]
            lines[idx] = old[:len(old) - len(old.lstrip())] + new_line
            modifications.append({
                "propriete": key, "action": "remplace",
                "avant": old.strip(), "apres": new_line,
            })

    # Phase 2 : ajouts (proprietes absentes) -- inseres juste apres [masque]
    insert_offset = start + 1
    for key, (new_line, _action) in targets.items():
        if key not in existing:
            lines.insert(insert_offset, indent + new_line)
            modifications.append({
                "propriete": key, "action": "ajoute",
                "avant": None, "apres": new_line,
            })
            insert_offset += 1

    return "\r\n".join(lines), modifications


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scaffolde une surcharge masque .dhsf (cf. reference/dhsf-overwrite-pattern.md)"
    )
    parser.add_argument("--standard", required=True, help="Chemin du .dhsf standard a surcharger")
    parser.add_argument("--output-dir", required=True, help="Repertoire de sortie (typiquement <projet>/sources)")
    parser.add_argument("--niveau", type=int, default=1, help="Niveau de surcharge : seul 1 est produit (une surcharge de surcharge est refusee, exit 1)")
    parser.add_argument("--force", action="store_true", help="Ecraser les fichiers cibles s'ils existent")
    args = parser.parse_args()

    if args.niveau != 1:
        print(
            f"ERREUR : --niveau {args.niveau} refuse, rien n'est ecrit : seul le niveau 1 (surcharge "
            "d'un masque standard) est produit. La structure d'une surcharge de surcharge -- son "
            "[diva_base], sa plage d'id -- n'est pas etablie.",
            file=sys.stderr,
        )
        sys.exit(1)

    standard_path = Path(args.standard)
    output_dir = Path(args.output_dir)

    if not standard_path.is_file():
        print(f"ERREUR : fichier standard introuvable : {standard_path}", file=sys.stderr)
        sys.exit(1)

    if not output_dir.is_dir():
        print(f"ERREUR : repertoire de sortie introuvable : {output_dir}", file=sys.stderr)
        sys.exit(1)

    # Lecture du standard en mode binaire pour preserver l'encodage
    raw_standard = read_dhsf(standard_path)
    try:
        content_standard = raw_standard.decode("iso-8859-1")
    except UnicodeDecodeError as e:
        print(f"ERREUR : impossible de decoder en ISO-8859-1 : {e}", file=sys.stderr)
        sys.exit(2)

    # Verifier l'extension et la regle pos 3 = 'e'
    if not standard_path.name.lower().endswith(".dhsf"):
        print(f"ERREUR : extension '.dhsf' attendue, recue : '{standard_path.suffix}'", file=sys.stderr)
        if standard_path.suffix.lower() == ".dhsi":
            print("Masque d'impression (.dhsi) : utiliser le skill manipulating-dhsi-screens.", file=sys.stderr)
        sys.exit(1)
    stem = standard_path.stem
    if len(stem) < 4 or stem[2].lower() != "e":
        print(
            f"ERREUR : nom '{standard_path.name}' ne respecte pas la convention masque "
            f"(position 3 = '{stem[2] if len(stem) > 2 else '?'}', attendu 'e' invariant)",
            file=sys.stderr,
        )
        sys.exit(1)

    # Une surcharge redonnee en entree : refusee AVANT toute ecriture (le compagnon s'ecrit en
    # premier). Elle donnait deux [diva_base] et un dernier_id ramene a 1000000, en exit 0.
    signes = signes_de_surcharge(content_standard)
    if signes:
        print(
            f"ERREUR : '{standard_path.name}' est deja une surcharge ({', '.join(signes)}), rien "
            "n'est ecrit : ce script part du masque STANDARD. Une surcharge de surcharge n'est pas "
            "produite -- sa structure n'est pas etablie, et elle sortait ici avec deux [diva_base] "
            "et un dernier_id abaisse.",
            file=sys.stderr,
        )
        sys.exit(1)

    # Extraire le timestamp standard
    timestamp = extract_standard_timestamp(content_standard)
    if not timestamp:
        print(
            "ERREUR : timestamp de l'en-tete ';>xwin4obj 7.0 <TIMESTAMP>' introuvable. "
            "Le fichier standard est-il valide ?",
            file=sys.stderr,
        )
        sys.exit(1)

    # Calculer les noms de sortie
    user_mask_name = derive_user_mask_name(standard_path.name)
    base_mask_name = derive_base_mask_name(standard_path.name)
    user_mask_path = output_dir / user_mask_name
    base_mask_path = output_dir / base_mask_name

    for target in (user_mask_path, base_mask_path):
        if target.exists() and not args.force:
            print(f"ERREUR : fichier cible existe deja (utiliser --force) : {target}", file=sys.stderr)
            sys.exit(1)

    # Masque user : copie + modifications [masque]. Calcule AVANT toute ecriture : un refus ici
    # (section [masque] introuvable) laissait le compagnon deja ecrit.
    try:
        content_user, modifications = apply_surcharge_modifications(
            content_standard, timestamp, args.niveau
        )
    except ValueError as e:
        print(f"ERREUR : {e} -- rien n'est ecrit", file=sys.stderr)
        sys.exit(1)

    # Migration [diva] -> [diva_base] + derivation [diva] user
    derived_block = derive_diva_from_enregistrements(content_user)
    content_user, diva_migration = migrate_diva_to_base(content_user, derived_block)

    # Compagnon _base.dhsf : copie exacte du standard
    relecture_base = write_dhsf(base_mask_path, raw_standard)
    relecture_user = write_dhsf(user_mask_path, content_user.encode("iso-8859-1"))

    rappels = [
        "Le compagnon _base.dhsf est gere par l'outillage : ne pas l'editer manuellement.",
        "Le masque user doit etre reference dans [fichiers] d'un .dhps de surcharge (xwin-s-sprojet).",
        "NE PAS lister le masque dans [sousprojets] du .dhpt parent (PROJ17 de managing-diva-projects).",
    ]
    # Rappel diva selon resultat de la migration
    if diva_migration.get("migrated"):
        rappels.append(
            f"[INFO] Migration [diva] -> [diva_base] effectuee et [diva] user derive "
            f"depuis [enregistrements] ({diva_migration['derived_records_count']} record(s) "
            f"declare(s) en lowercase). Conforme au pattern documente dans "
            f"reference/dhsf-overwrite-pattern.md (sections [diva]/[diva_base])."
        )
    else:
        rappels.append(
            "[WARNING] Section [diva] standard non trouvee dans le masque -- migration NON effectuee. "
            "Verifier manuellement la structure [diva]/[diva_base] avant compilation. "
            "Erreur 210 systematique sur Public Procedure si la migration n'est pas faite."
        )

    # Le verdict se deduit des DEUX relectures : le script sortait en 0 apres l'ecriture,
    # sans regarder ce qui etait arrive sur le disque.
    succes = relecture_base["conforme"] and relecture_user["conforme"]
    result = {
        "success": succes,
        "standard": str(standard_path),
        "user_mask": str(user_mask_path),
        "base_mask": str(base_mask_path),
        "date_modif_base": timestamp,
        "niveau_surcharge": args.niveau,
        "proprietes_modifiees": modifications,
        "diva_migration": diva_migration,
        "rappels": rappels,
        "relecture": {"base": relecture_base, "user": relecture_user},
    }
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    if not succes:
        print("ERREUR : relecture en ecart -- %s" % " ".join(
            relecture_base["ecarts"] + relecture_user["ecarts"]), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
