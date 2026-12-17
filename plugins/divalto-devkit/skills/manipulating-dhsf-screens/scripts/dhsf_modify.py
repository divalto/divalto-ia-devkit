#!/usr/bin/env python3
"""Modifications incrementales sur un fichier .dhsf existant.

Usage:
    py dhsf_modify.py --path <fichier.dhsf> --action <action> --params <json>

Actions :
  add-field     Ajoute un champ (obj_texte + champ) a une page
  add-column    Ajoute une colonne (champ_tableau) a un tableau
  add-page      Ajoute une page avec onglet_page, au numero qui suit la derniere page (dans une
                surcharge sans page propre : apres une reserve de 5 pages vides)
  add-groupbox  Ajoute un groupbox englobant une liste de champs existants
                (mode wrapper-only -- champs non repositionnes)
  add-record    Declare une instance dans [enregistrements] (taille lue dans le dictionnaire)
  set-noms      Pose ou complete le `noms=` d'objets existants (pilotage XmeSetAttribut)
  remap         Adapte les liaisons d'un masque a une autre table : plan, puis application
  validate      Re-valide le masque (regles DHSF01 a DHSF09)

Chaque action creatrice met a jour dernier_id ; toute action qui ecrit met a jour le timestamp.
Le fichier est modifie en place (ISO-8859-1 + CRLF). Un compagnon `<nom>_base.dhsf` (la copie du
standard que garde une surcharge) n'est jamais modifie.

Sortie : JSON sur stdout avec le detail des modifications.
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

# Import the parser from the same directory
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dhsf_parser import parse_dhsf, CONTAINER_CHILDREN, est_masque_impression, refus_masque_impression


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Standard indentation in .dhsf files
INDENT_1 = " "      # element inside page
INDENT_2 = "  "     # sub-section inside element
INDENT_3 = "   "    # attribute inside sub-section


# ---------------------------------------------------------------------------
# ID management
# ---------------------------------------------------------------------------

def compute_max_id(tree: dict) -> int:
    """Find the maximum id used across all elements."""
    max_id = 0

    def _walk(elements):
        nonlocal max_id
        for elem in elements:
            eid = elem.get("id", 0)
            if eid > max_id:
                max_id = eid
            _walk(elem.get("children", []))

    for page in tree.get("pages", []):
        _walk(page.get("elements", []))

    # Also check onglets
    for onglet in tree.get("onglets", []):
        oid = onglet.get("id", 0)
        if oid > max_id:
            max_id = oid

    return max_id


# Plage d'une surcharge : surcharge_mask.py la declare en posant ces deux compteurs, et un
# element ajoute en surcharge prend sa valeur au-dessus.
PLAGE_SURCHARGE = {"dernier_id": 1000000, "dernier_id_page": 100000}


def est_surcharge(tree: dict) -> bool:
    return tree.get("masque", {}).get("surcharge", "").lower() == "oui"


def plancher_compteur(tree: dict, cle: str) -> int:
    """Le compteur declare -- jamais sous la plage de la surcharge si le masque en est une."""
    valeur = tree.get("masque", {}).get(cle, 0)
    return max(valeur, PLAGE_SURCHARGE[cle]) if est_surcharge(tree) else valeur


def compteur_sous_plage(tree: dict, cle: str) -> str | None:
    """Le message a rendre quand une surcharge declare un compteur sous sa plage, sinon None."""
    valeur = tree.get("masque", {}).get(cle, 0)
    plage = PLAGE_SURCHARGE[cle]
    if not est_surcharge(tree) or valeur >= plage:
        return None
    return ("le masque declare surcharge=oui mais %s=%d, sous la plage de la surcharge (%d) : "
            "sa numerotation a ete perdue, par exemple par l'ancien defaut de surcharge_mask.py "
            "(#781). L'element ajoute est numerote au-dessus de %d. Ceux ajoutes avant avec une "
            "valeur du standard sont a renumeroter a la main, au-dessus du compteur, qui suit -- "
            "candidat : une valeur presente dans la surcharge, absente du compagnon _base et "
            "inferieure a %d."
            % (cle, valeur, plage, plage, plage))


def avertir_plage_surcharge(resultat: dict, tree: dict, cle: str) -> dict:
    """Ajoute `avertissements` au resultat d'une action quand le compteur est sous la plage."""
    message = compteur_sous_plage(tree, cle)
    if message:
        resultat["avertissements"] = [message]
    return resultat


def compute_id_floor(tree: dict) -> int:
    """Plancher d'allocation : le plus grand entre les id PRESENTS et `dernier_id` DECLARE.

    Pourquoi les deux (#268). `compute_max_id` ne regarde que les elements du
    fichier. Sur un masque de **surcharge**, l'en-tete declare `dernier_id=1000000` pour
    reserver la plage de surcharge, alors que les id reellement presents restent ceux du
    standard (par exemple 178). Allouer sur le seul max present redonnait donc un id
    STANDARD a un element ajoute en surcharge -- convention cassee, collision possible avec
    un id du masque de base. Sur un masque standard bien tenu, les deux coincident (mesure :
    2623 / 2623 sur un masque du standard).

    Et sur un masque qui declare `surcharge=oui`, le plancher ne descend pas sous la plage
    de la surcharge (#781) : un masque dont l'ancien defaut a ramene `dernier_id` dans la
    plage du standard y aurait continue l'allocation, en silence. L'action le signale
    (`avertir_plage_surcharge`).

    `action_add_page` applique le meme plancher aux `ident_unique` des pages, avec
    `dernier_id_page`. Ce plancher suppose que la section `[masque]` soit lue : ecrite en
    colonne 0, elle etait lue vide et le plancher valait 0 (#781).
    """
    return max(compute_max_id(tree), plancher_compteur(tree, "dernier_id"))


def next_id(tree: dict) -> int:
    """Return the next available id."""
    return compute_id_floor(tree) + 1


# ---------------------------------------------------------------------------
# Line manipulation helpers
# ---------------------------------------------------------------------------

def read_file(path: str) -> list[str]:
    """Read a .dhsf file. Text mode: CRLF comes back as LF (write_file re-normalizes to CRLF)."""
    with open(path, encoding="iso-8859-1") as f:
        return f.readlines()


SUFFIXE_SAUVEGARDE = ".devkit.bak"


def _cacher(path):
    """Attribut « cache » Windows sur la sauvegarde (sans effet ailleurs, jamais bloquant)."""
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetFileAttributesW(str(path), 0x02)  # FILE_ATTRIBUTE_HIDDEN
    except Exception:
        pass


def sauvegarder_avant_ecriture(path, creer_backup: bool = True):
    """Copie `path` en `<path>.devkit.bak` avant de le reecrire. Retourne le chemin de la copie.

    Un nom propre au devkit : une copie `<fichier>.bak` faite a la main par le collaborateur
    n'est jamais touchee (meme regle que writing-diva-files). Cachee sous Windows, glissante :
    elle porte l'etat d'avant la DERNIERE ecriture -- l'ancienne est retiree avant la copie,
    Windows refusant de copier par-dessus un fichier cache.

    REFUS, pas un simple avertissement : si la copie echoue, on n'ecrit pas. Ecraser un
    fichier existant apres avoir PERDU le filet de securite est precisement le scenario
    destructeur que le backup existe pour couvrir.
    """
    import shutil
    p = str(path)
    if not creer_backup or not os.path.exists(p):
        return None
    backup = p + SUFFIXE_SAUVEGARDE
    if not os.access(p, os.W_OK):
        print("Erreur: %s est en lecture seule -- ecriture ANNULEE, le fichier et sa sauvegarde "
              "precedente sont intacts. Lever l'attribut lecture seule, puis relancer."
              % os.path.basename(p), file=sys.stderr)
        sys.exit(1)
    try:
        if os.path.lexists(backup):
            os.remove(backup)
        shutil.copy2(p, backup)
    except Exception as e:
        print("Erreur: sauvegarde impossible (%s) -- ecriture ANNULEE, le fichier existant "
              "est intact. Liberer ou reparer le dossier, ou assumer le risque "
              "explicitement avec --no-backup." % e, file=sys.stderr)
        sys.exit(1)
    _cacher(backup)
    return backup


SUFFIXE_COMPAGNON = "_base.dhsf"


def est_compagnon_base(path) -> bool:
    """Le compagnon `<nom>_base.dhsf` d'une surcharge : la copie du standard sur laquelle elle a
    ete construite. Aucun masque du standard X.13 ne porte ce suffixe (0 sur 2 438)."""
    return os.path.basename(str(path)).lower().endswith(SUFFIXE_COMPAGNON)


def refus_compagnon_base(path) -> str:
    """Le message qui refuse toute ecriture dans un compagnon `_base`."""
    return ("%s est le compagnon _base d'une surcharge : la copie du standard sur laquelle elle "
            "a ete construite. On ne le modifie jamais -- l'horodatage de sa premiere ligne est "
            "celui que la surcharge garde dans date_modif_base, et il sert de reference a la mise "
            "a niveau. Modifier le masque de surcharge ; pour changer un traitement du standard, "
            "le surcharger dans le [diva] du masque de surcharge. Rien ecrit."
            % os.path.basename(str(path)))


def relire_ecriture(path, attendu: bytes, sauvegarde=None) -> dict:
    """Relit le fichier ECRIT et le compare, octet pour octet, a ce que le script voulait
    ecrire. Le verdict d'un ecrivain se deduit de ce dict, jamais de l'appel d'ecriture.

    Rend {"octets", "conforme", "ecarts", "sauvegarde"} -- `octets` pris sur le disque.
    Partagee par les quatre ecrivains du skill (dhsf_modify, dhsf_template, dhsf_add_fk,
    surcharge_mask) : ils posaient `success` ou sortaient en 0 juste apres l'ecriture,
    ce qui decrivait l'intention du script, pas le fichier.
    """
    p = str(path)
    ecarts = []
    octets = None
    if not os.path.isfile(p):
        ecarts.append("le fichier annonce ecrit est absent du disque : %s" % p)
    else:
        relu = Path(p).read_bytes()
        octets = len(relu)
        if relu != attendu:
            ecarts.append(
                "le fichier relu n'est pas celui qui devait etre ecrit (%d octets relus, "
                "%d voulus) : l'ecriture est incomplete ou alteree." % (len(relu), len(attendu)))
    return {"octets": octets, "conforme": not ecarts, "ecarts": ecarts,
            "sauvegarde": str(sauvegarde) if sauvegarde else None}


def avec_relecture(resultat: dict, relecture: dict) -> dict:
    """Pose `success` d'apres la relecture, et dit l'ecart s'il y en a un."""
    resultat["success"] = relecture["conforme"]
    resultat["relecture"] = relecture
    if not relecture["conforme"]:
        resultat["error"] = (
            "relecture : " + " ".join(relecture["ecarts"])
            + (" Version precedente du fichier : %s." % relecture["sauvegarde"]
               if relecture.get("sauvegarde") else ""))
    return resultat


def write_file(path: str, lines: list[str], creer_backup: bool = True) -> dict:
    """Write lines back to the file in ISO-8859-1 + CRLF, apres sauvegarde, puis RELIT.

    Rend le dict de `relire_ecriture` : c'est lui qui fonde le verdict de l'action.
    """
    content = ""
    for line in lines:
        # Normalize line ending
        stripped = line.rstrip("\r\n")
        content += stripped + "\r\n"
    attendu = content.encode("iso-8859-1")
    sauvegarde = sauvegarder_avant_ecriture(path, creer_backup)
    Path(path).write_bytes(attendu)
    return relire_ecriture(path, attendu, sauvegarde)


def insert_lines(lines: list[str], position: int, new_lines: list[str]) -> list[str]:
    """Insert new_lines into lines at the given position (0-based)."""
    return lines[:position] + new_lines + lines[position:]


def update_dernier_id(lines: list[str], new_id: int) -> list[str]:
    """Update dernier_id= in the [masque] section."""
    pat = re.compile(r"^(\s*dernier_id\s*=\s*)\d+")
    for i, line in enumerate(lines):
        m = pat.match(line)
        if m:
            lines[i] = f"{m.group(1)}{new_id}\n"
            break
    return lines


def update_timestamp(lines: list[str]) -> list[str]:
    """Update the header timestamp and date_modification."""
    now = datetime.now()
    ts14 = now.strftime("%Y%m%d%H%M%S")
    date_fr = now.strftime("%d/%m/%Y")

    # Header line
    for i, line in enumerate(lines):
        if line.strip().startswith(";>xwin4obj"):
            lines[i] = re.sub(r"\d{14}", ts14, line)
            break

    # date_modification
    pat = re.compile(r'(date_modification=")[^"]*(")')
    for i, line in enumerate(lines):
        m = pat.search(line)
        if m:
            lines[i] = pat.sub(rf"\g<1>{date_fr}\2", line)
            break

    return lines


# ---------------------------------------------------------------------------
# Block generators
# ---------------------------------------------------------------------------

def gen_field_block(
    label: str,
    vue: str,
    champ: str,
    alias: str,
    id_texte: int,
    id_champ: int,
    y_pos: int,
    x_label: int = 5,
    x_champ: int = 51,
    label_width: int = 45,
    champ_width: int = 80,
    wstyle: str = "CHAMP_SAISI",
    saisie: bool = True,
) -> list[str]:
    """Generate the lines for an obj_texte + champ pair."""
    block = []
    height = 9  # standard field height

    # obj_texte (label)
    block.append(f"{INDENT_1}[obj_texte]\n")
    block.append(f"{INDENT_2}[presentation]\n")
    block.append(f"{INDENT_3}position={y_pos},{x_label}\n")
    block.append(f"{INDENT_3}taille={height},{label_width}\n")
    block.append(f"{INDENT_3}id={id_texte}\n")
    block.append(f"{INDENT_3}wstyle=\"STD\"\n")
    block.append(f"{INDENT_2}[texte]\n")
    block.append(f"{INDENT_3}texte=\"{label}\"\n")

    # champ
    block.append(f"{INDENT_1}[champ]\n")
    block.append(f"{INDENT_2}[presentation]\n")
    block.append(f"{INDENT_3}position={y_pos},{x_champ}\n")
    block.append(f"{INDENT_3}taille={height},{champ_width}\n")
    block.append(f"{INDENT_3}id={id_champ}\n")
    block.append(f"{INDENT_3}wstyle=\"{wstyle}\"\n")
    block.append(f"{INDENT_2}[description]\n")
    block.append(f"{INDENT_3}donnee={vue},{champ},{alias}\n")
    if not saisie:
        block.append(f"{INDENT_3}saisie=non\n")
    block.append(f"{INDENT_2}[touches]\n")
    block.append(f"{INDENT_3}f7=135\n")
    block.append(f"{INDENT_3}shift_f6=10000\n")
    block.append(f"{INDENT_2}[traitements]\n")
    block.append(f"{INDENT_3}microbol_click=8002\n")

    return block


def gen_column_block(
    titre: str,
    vue: str,
    champ: str,
    alias: str,
    col_id: int,
    y_pos: int = 12,
    x_pos: int = 168,
    largeur_col: int = 60,
    wstyle: str = "TABLEAU_AFF",
    saisie: bool = False,
    fl_aff: str = "toujours",
) -> list[str]:
    """Generate the lines for a champ_tableau (table column).

    fl_aff : "toujours" / "oui" / "non".
      - "toujours" : colonne toujours affichee, non masquable -> AUCUNE ligne
        fl_aff emise (c'est l'absence de l'attribut qui code ce comportement).
      - "oui"      : affichee par defaut mais masquable -> `fl_aff=oui`.
      - "non"      : masquee par defaut -> `fl_aff=non`.
    Defaut du script : "toujours", comme une colonne creee dans Xwin ; une valeur inconnue
    est ramenee a "toujours". Format reel confirme
    sur corpus : seules les valeurs `oui` / `non` apparaissent dans
    [param_colonne] ; l'etat "toujours" correspond a l'absence de la ligne.
    """
    fl_aff = (fl_aff or "toujours").strip().lower()
    if fl_aff not in ("toujours", "oui", "non"):
        fl_aff = "toujours"

    block = []

    block.append(f"{INDENT_2}[champ_tableau]\n")
    block.append(f"{INDENT_3}[presentation]\n")
    block.append(f"    position={y_pos},{x_pos}\n")
    block.append(f"    taille=8,18\n")
    block.append(f"    id={col_id}\n")
    block.append(f"    wstyle=\"{wstyle}\"\n")
    block.append(f"{INDENT_3}[description]\n")
    block.append(f"    donnee={vue},{champ},{alias}\n")
    if not saisie:
        block.append(f"    saisie=non\n")
    block.append(f"{INDENT_3}[traitements]\n")
    block.append(f"    microbol_click=8002\n")
    block.append(f"{INDENT_3}[info_bulle]\n")
    block.append(f"{INDENT_3}texte=\"{titre}\"\n")
    block.append(f"{INDENT_3}[param_colonne]\n")
    block.append(f"    titre=\"{titre}\"\n")
    if fl_aff != "toujours":
        block.append(f"    fl_aff={fl_aff}\n")
    block.append(f"    largeur_col={largeur_col}\n")
    block.append(f"    wstyle=\"ENTETE_COLONNE\"\n")

    return block


def gen_page_block(
    numero: int,
    libelle: str,
    onglet_nom: str,
    onglet_libelle: str,
    ident_unique: int,
    suiv: int | None = None,
    prec: int | None = None,
) -> list[str]:
    """Generate the lines for a new page with onglet_page."""
    block = []

    block.append(f"[page]\n")
    block.append(f"{INDENT_1}numero={numero}\n")
    if libelle:
        block.append(f"{INDENT_1}libelle=\"{libelle}\"\n")
    block.append(f"{INDENT_1}fond=\"STD\"\n")
    block.append(f"{INDENT_1}efface=partiel\n")
    block.append(f"{INDENT_1}nb_lig=25\n")
    block.append(f"{INDENT_1}nb_col=70\n")
    block.append(f"{INDENT_1}offset_lig=1\n")
    block.append(f"{INDENT_1}offset_col=1\n")
    if suiv is not None:
        block.append(f"{INDENT_1}suiv={suiv}\n")
    if prec is not None:
        block.append(f"{INDENT_1}prec={prec}\n")
    block.append(f"{INDENT_1}attache_x=oui\n")
    block.append(f"{INDENT_1}attache_lgy=oui\n")
    block.append(f"{INDENT_1}ident_unique={ident_unique}\n")

    # onglet_page
    block.append(f"{INDENT_1}[onglet_page]\n")
    block.append(f"{INDENT_2}[param_onglet_page]\n")
    block.append(f"{INDENT_3}nom=\"{onglet_nom}\"\n")
    block.append(f"{INDENT_3}libelle=\"{onglet_libelle}\"\n")
    block.append(f"{INDENT_3}couleur_fond=\"STD\"\n")

    return block


# ---------------------------------------------------------------------------
# Actions
# ---------------------------------------------------------------------------

def action_add_field(path: str, tree: dict, params: dict) -> dict:
    """Add an obj_texte + champ pair to a page.

    Required params:
      page_numero (int): target page number
      label (str): label text
      vue (str): view name for donnee=
      champ (str): field name for donnee=
      alias (str): alias for donnee=

    Optional params:
      y_pos (int): vertical position (auto-calculated if omitted)
      wstyle (str): field style (default: CHAMP_SAISI)
      saisie (bool): editable? (default: true)
    """
    page_num = params["page_numero"]
    label = params["label"]
    vue = params["vue"]
    champ = params["champ"]
    alias = params["alias"]
    wstyle = params.get("wstyle", "CHAMP_SAISI")
    saisie = params.get("saisie", True)

    # Find the target page
    page = None
    for p in tree["pages"]:
        if p["numero"] == page_num:
            page = p
            break

    if page is None:
        return {"success": False, "error": f"Page {page_num} introuvable"}

    # Verifier que la page a les attributs obligatoires
    required_attrs = ["numero", "nb_lig", "nb_col", "offset_lig", "offset_col"]
    attrs = page.get("attrs", {}) or {}
    missing = [a for a in required_attrs if not attrs.get(a)]
    if missing:
        return {
            "success": False,
            "error": (
                f"Page [page] numero={page_num} incomplete : attributs "
                f"obligatoires manquants {missing}. Initialiser la page "
                f"(numero, nb_lig, nb_col, offset_lig, offset_col) avant "
                f"d'y ajouter des champs. Dans un masque zoom, utiliser la "
                f"page 11 (fiche zoom) pour les champs metier."
            ),
        }

    # Auto-calculate y_pos: find max Y of existing elements + 14
    y_pos = params.get("y_pos")
    if y_pos is None:
        max_y = 20
        for elem in page.get("elements", []):
            pos = elem.get("position", [0, 0])
            if isinstance(pos, list) and len(pos) >= 1:
                max_y = max(max_y, pos[0])
        y_pos = max_y + 14

    # Allocate IDs
    current_max = compute_id_floor(tree)
    id_texte = current_max + 1
    id_champ = current_max + 2

    # Generate block
    block = gen_field_block(
        label=label, vue=vue, champ=champ, alias=alias,
        id_texte=id_texte, id_champ=id_champ,
        y_pos=y_pos, wstyle=wstyle, saisie=saisie,
    )

    # Determine insertion point: end of last element in page, or after page attrs
    lines = read_file(path)
    if page["elements"]:
        last_elem = page["elements"][-1]
        insert_at = last_elem["line_end"]  # 1-based, insert after
    else:
        # Apres la derniere ligne de la page (1-based : inserer apres elle). Le compte des
        # attributs + 1 tombait une ligne trop loin : le champ partait dans la page SUIVANTE,
        # apres son en-tete [page].
        insert_at = page["line_end"]

    # Insert (convert 1-based to 0-based)
    lines = insert_lines(lines, insert_at, block)

    # Update dernier_id
    lines = update_dernier_id(lines, id_champ)
    lines = update_timestamp(lines)

    relecture = write_file(path, lines, creer_backup=not params.get("_no_backup", False))

    return avec_relecture(avertir_plage_surcharge({
        "success": None,
        "action": "add-field",
        "page": page_num,
        "label": label,
        "donnee": f"{vue},{champ},{alias}",
        "ids_allocated": [id_texte, id_champ],
        "y_pos": y_pos,
        "lines_inserted": len(block),
    }, tree, "dernier_id"), relecture)


def action_add_column(path: str, tree: dict, params: dict) -> dict:
    """Add a champ_tableau to the tableau on a given page.

    Required params:
      page_numero (int): page containing the tableau
      titre (str): column header
      vue (str): view name
      champ (str): field name
      alias (str): alias

    Optional params:
      largeur_col (int): column width (default: 60)
      wstyle (str): column style (default: TABLEAU_AFF)
      saisie (bool): editable? (default: false)
      fl_aff (str): toujours / oui / non -- affichage de depart de la colonne (default: toujours,
        aucune ligne fl_aff ; une colonne critere de tri reste en toujours)
    """
    page_num = params["page_numero"]
    titre = params["titre"]
    vue = params["vue"]
    champ = params["champ"]
    alias = params["alias"]
    largeur = params.get("largeur_col", 60)
    wstyle = params.get("wstyle", "TABLEAU_AFF")
    saisie = params.get("saisie", False)
    fl_aff = params.get("fl_aff", "toujours")

    # Find the tableau on the target page
    page = None
    for p in tree["pages"]:
        if p["numero"] == page_num:
            page = p
            break

    if page is None:
        return {"success": False, "error": f"Page {page_num} introuvable"}

    tableau = None
    for elem in page.get("elements", []):
        if elem["type"] == "tableau":
            tableau = elem
            break

    if tableau is None:
        return {"success": False, "error": f"Aucun [tableau] sur la page {page_num}"}

    # Allocate ID
    current_max = compute_id_floor(tree)
    col_id = current_max + 1

    # Generate block
    block = gen_column_block(
        titre=titre, vue=vue, champ=champ, alias=alias,
        col_id=col_id, largeur_col=largeur, wstyle=wstyle, saisie=saisie,
        fl_aff=fl_aff,
    )

    # Insert after last child of tableau (or after tableau's own sub-sections)
    lines = read_file(path)
    if tableau["children"]:
        last_child = tableau["children"][-1]
        insert_at = last_child["line_end"]  # 1-based
    else:
        insert_at = tableau["line_end"]

    lines = insert_lines(lines, insert_at, block)

    # Update dernier_id
    lines = update_dernier_id(lines, col_id)
    lines = update_timestamp(lines)

    relecture = write_file(path, lines, creer_backup=not params.get("_no_backup", False))

    return avec_relecture(avertir_plage_surcharge({
        "success": None,
        "action": "add-column",
        "page": page_num,
        "titre": titre,
        "donnee": f"{vue},{champ},{alias}",
        "id_allocated": col_id,
        "lines_inserted": len(block),
    }, tree, "dernier_id"), relecture)


# Reserve d'une surcharge : avant sa premiere page propre,
# une surcharge laisse des pages VIDES, pour qu'une page que le standard ajouterait dans une
# version future ne prenne pas le numero de la page specifique. On ne saute pas de numero : les
# 2 438 masques du standard X.13 sont numerotes sans trou (#571).
RESERVE_SURCHARGE = 5


def gen_page_reserve(numero: int, ident_unique: int) -> list[str]:
    """Une page de reserve : son en-tete seul, comme l'editeur l'ecrit pour une page vide."""
    return [
        "[page]\n",
        f"{INDENT_1}numero={numero}\n",
        f"{INDENT_1}fond=\"STD\"\n",
        f"{INDENT_1}efface=complet\n",
        f"{INDENT_1}nb_lig=25\n",
        f"{INDENT_1}nb_col=90\n",
        f"{INDENT_1}offset_lig=1\n",
        f"{INDENT_1}offset_col=1\n",
        f"{INDENT_1}ident_unique={ident_unique}\n",
    ]


def pages_de_surcharge(tree: dict) -> list[dict]:
    """Les pages propres a une surcharge, reserve comprise : leur `ident_unique` est dans la plage
    de la surcharge (au standard X.13, les 24 187 pages des 2 438 masques sont sous 100)."""
    return [p for p in tree.get("pages", [])
            if p.get("ident_unique", 0) > PLAGE_SURCHARGE["dernier_id_page"]]


def numero_de_page(tree: dict, sans_reserve: bool) -> tuple[int, list[int]]:
    """(numero de la page a ajouter, numeros des pages de reserve a creer avant elle).

    Le premier numero manquant s'il y en a un (le masque a deja un trou), sinon celui qui suit
    la derniere page -- apres une reserve de RESERVE_SURCHARGE pages dans une surcharge qui n'a
    encore aucune page propre."""
    presents = {p.get("numero") for p in tree.get("pages", []) if p.get("numero")}
    plus_grand = max(presents, default=0)
    trou = next((n for n in range(1, plus_grand + 1) if n not in presents), None)
    if trou is not None:
        return trou, []
    if est_surcharge(tree) and not pages_de_surcharge(tree) and not sans_reserve:
        reserve = list(range(plus_grand + 1, plus_grand + 1 + RESERVE_SURCHARGE))
        return plus_grand + 1 + RESERVE_SURCHARGE, reserve
    return plus_grand + 1, []


def action_add_page(path: str, tree: dict, params: dict) -> dict:
    """Add a new page with onglet_page.

    Required params:
      libelle (str): page description
      onglet_nom (str): tab name (e.g., "FICHE")
      onglet_libelle (str): tab label (e.g., "Details")

    Optional params:
      numero (int): page number -- par defaut celui qui suit la derniere page ; un numero qui
                    laisserait un trou est refuse (#571)
      sans_reserve (bool): dans une surcharge sans page propre, ne pas creer les 5 pages vides
                    de reserve avant la page
      suiv (int): next page number
      prec (int): previous page number
    """
    manquants = [k for k in ("libelle", "onglet_nom", "onglet_libelle") if k not in params]
    if manquants:
        return {"success": False, "error": "params manquants : %s" % ", ".join(manquants)}
    libelle = params["libelle"]
    onglet_nom = params["onglet_nom"]
    onglet_libelle = params["onglet_libelle"]
    suiv = params.get("suiv")
    prec = params.get("prec")

    attendu, reserve = numero_de_page(tree, bool(params.get("sans_reserve")))
    numero = params.get("numero", attendu)
    if not isinstance(numero, int) or isinstance(numero, bool):
        return {"success": False, "error": "params.numero doit etre un entier"}
    presents = sorted(p["numero"] for p in tree["pages"])
    if numero in presents:
        return {"success": False, "error": f"Page {numero} existe deja ; numero libre : {attendu}"}
    if numero != attendu:
        plus_grand = max(presents, default=0)
        if reserve and plus_grand < numero < attendu:
            explication = (
                "ce masque est une surcharge sans page propre : sa premiere page vient apres une "
                "reserve de %d pages vides (%d a %d), pour ne pas prendre le numero d'une page que "
                "le standard ajouterait dans une version future. Numero a prendre : %d (ou omettre "
                "numero) ; `sans_reserve: true` pour poser la page en %d."
                % (len(reserve), reserve[0], reserve[-1], attendu, plus_grand + 1))
        else:
            explication = (
                "la page %d laisserait un trou (pages presentes : %s) -- les pages d'un masque se "
                "numerotent sans trou. Numero a "
                "prendre : %d (ou omettre numero). `dernier_id_page` compte les ident_unique des "
                "pages, pas leurs numeros." % (numero, presents, attendu))
            if reserve:
                explication += (" Ce masque est une surcharge sans page propre : la page vient "
                                "apres une reserve de %d pages vides (%d a %d)."
                                % (len(reserve), reserve[0], reserve[-1]))
        return {"success": False, "error": explication}

    # Allocate ident_unique : au-dessus du plus grand present ET du compteur declare, comme
    # compute_id_floor pour les id. `dernier_id_page` compte les ident_unique (standard
    # X.13 : egal au plus grand ou au-dessus, jamais en dessous) ; sur une surcharge il vaut
    # 100000, et le seul max present redonnait un ident_unique du standard (#781).
    max_ident = max(
        (p.get("ident_unique", 0) for p in tree["pages"]),
        default=0
    )
    premier = max(max_ident, plancher_compteur(tree, "dernier_id_page")) + 1
    block = []
    pages_reserve = []
    for k, n in enumerate(reserve):
        block += gen_page_reserve(n, premier + k)
        pages_reserve.append({"numero": n, "ident_unique": premier + k})
    ident_unique = premier + len(reserve)

    # Update dernier_id_page
    new_dernier_id_page = ident_unique

    # Generate block
    block += gen_page_block(
        numero=numero, libelle=libelle,
        onglet_nom=onglet_nom, onglet_libelle=onglet_libelle,
        ident_unique=ident_unique, suiv=suiv, prec=prec,
    )

    # Find insertion point: after the last page, before [ressources] -- ou, quand la page comble
    # un trou, avant la premiere page de numero superieur : les 2 438 masques du standard ont
    # leurs pages dans l'ordre des numeros.
    lines = read_file(path)

    suivantes = [p["line_start"] for p in tree["pages"] if p["numero"] > numero]
    insert_at = len(lines)
    if suivantes:
        insert_at = min(suivantes) - 1
    else:
        for i, line in enumerate(lines):
            stripped = line.strip().lower()
            if stripped in ("[ressources]", "[diva]"):
                insert_at = i
                break

    lines = insert_lines(lines, insert_at, block)

    # Update dernier_id_page
    pat = re.compile(r"^(\s*dernier_id_page\s*=\s*)\d+")
    for i, line in enumerate(lines):
        m = pat.match(line)
        if m:
            lines[i] = f"{m.group(1)}{new_dernier_id_page}\n"
            break

    lines = update_timestamp(lines)

    relecture = write_file(path, lines, creer_backup=not params.get("_no_backup", False))

    return avec_relecture(avertir_plage_surcharge({
        "success": None,
        "action": "add-page",
        "numero": numero,
        "ident_unique": ident_unique,
        "reserve": pages_reserve,
        "libelle": libelle,
        "onglet": f"{onglet_nom}/{onglet_libelle}",
        "lines_inserted": len(block),
    }, tree, "dernier_id_page"), relecture)


# ---------------------------------------------------------------------------
# Validation des formules groupbox / bornes de grille (2026-04-23)
# ---------------------------------------------------------------------------

# Valeurs canoniques reference/normes-graphiques.md section 5
GROUPBOX_MIN_ESPACEMENT = 10   # "tasse" (plus petit espacement standard)
GROUPBOX_OVERHEAD = 18         # +15 titre haut +3 marge bas
GROUPBOX_MIN_GAP = 8           # entre deux groupes
GROUPBOX_TITLE_RESERVE = 15    # premier champ a Y >= groupbox.Y + 15
GRID_COL_UNIT = 4              # X max = nb_col * 4
GRID_LIG_UNIT = 9              # Y max = nb_lig * 9, borne incluse, sans marge
# Mesure sur les masques du standard X.13 (2 438 masques, les objets que la regle juge) : aucun
# ne depasse nb_lig*9 ni nb_col*4, et le maximum les atteint exactement (6 460 objets a 9n) ;
# avec une unite de 8, 17 114 depassements. L'ancienne borne nb_lig*14 - 30 laissait passer
# tout l'intervalle ]9n, 14n-30] : un masque que xwin7 signale ensuite sortait valide.
# Une taille de 32768 ou plus est un entier signe 16 bits negatif (65530 = -6, taille
# automatique WPF) : l'axe concerne n'est pas controle.
TAILLE_SIGNEE_MIN = 32768
# Niveau de DHSF04 / DHSF05 : avertissement, comme xwin7 (une compilation qui porte
# « Objet en dehors de la clip grille » reussit).
NIVEAU_CLIP_GRILLE = "warning"

_GROUPBOX_CHILD_TYPES = {
    "champ", "obj_texte", "case_a_cocher",
    "bouton_radio", "groupe_radio",
}

# Exemption de DHSF04/DHSF05 : ce qui est SOUS un [tableau] est dans le repere interne du
# tableau (qui defile) ; le [tableau] lui-meme, objet de la page, est controle (au standard,
# 86 % des tableaux descendent exactement jusqu'a 9 x nb_lig). L'exemption est par ASCENDANCE
# (_elements_repere_page) : le parseur range sous un element tout widget plus indente (colonnes,
# `arbre` -- 333 sur 333 sous un tableau au standard --, un `obj_texte`...), quel que soit son
# type. En filet, les types de colonne du parseur (une liste unique, la sienne : une copie
# locale avait diverge, 273 faux constats au standard) et `arbre`, pour un bloc que le parseur
# detache de son tableau (un [commentaires] dont le contenu est en colonne 0).
GRID_EXEMPT_TYPES = {"arbre"} | CONTAINER_CHILDREN["tableau"]


def _max_xy(elem: dict) -> tuple[int, int]:
    """Retourne (max_X, max_Y) d'un element : position + taille."""
    pos = elem.get("position", [0, 0])
    taille = elem.get("taille", [0, 0])
    if not (isinstance(pos, list) and isinstance(taille, list)):
        return (0, 0)
    return (pos[1] + taille[1], pos[0] + taille[0])


def _flatten_elements(elements):
    for elem in elements:
        yield elem
        yield from _flatten_elements(elem.get("children", []))


def _elements_repere_page(elements):
    """Les objets dans le repere de la PAGE : on ne descend pas sous un [tableau] (ses enfants
    sont dans le repere du tableau) ; le tableau lui-meme est rendu."""
    for elem in elements:
        yield elem
        if elem.get("type") != "tableau":
            yield from _elements_repere_page(elem.get("children", []))



def validate_groupbox_layout(tree: dict) -> dict:
    """Valide un masque parse contre les formules normes-graphiques.md section 5.

    Regles :
        DHSF01 (error)   : taille_groupbox >= NbLignes * 10 + 18 (borne min, espacement 10)
        DHSF02 (warning) : Y(premier enfant) - Y(groupbox) >= 15 (reserve titre)
        DHSF03 (warning) : gap (entre groupbox N+1 et fin groupbox N) >= 8
        DHSF04 (warning) : max_X(obj) <= nb_col * 4 (saturation largeur, cause 'clip grille')
        DHSF05 (warning) : max_Y(obj) <= nb_lig * 9 (saturation hauteur)

    Convention positions : position=Y,X  et taille=H,L (cf dhsf_parser._parse_pair).

    Args:
        tree: arbre retourne par parse_dhsf().

    Returns:
        {"valid": bool, "violations": [{rule, severity, page, id, type, detail}, ...]}
    """
    from collections import defaultdict

    violations = []

    for page in tree.get("pages", []):
        page_no = page.get("numero", 0)
        attrs = page.get("attrs", {})
        try:
            nb_col = int(attrs.get("nb_col", "0"))
            nb_lig = int(attrs.get("nb_lig", "0"))
        except (TypeError, ValueError):
            nb_col = nb_lig = 0
        max_x_bound = nb_col * GRID_COL_UNIT if nb_col else None
        max_y_bound = nb_lig * GRID_LIG_UNIT if nb_lig else None

        # DHSF04/DHSF05 : bornes de grille de PAGE, pour les objets dans le repere de la page
        # (exemption par ascendance, filet par type : voir GRID_EXEMPT_TYPES).
        for elem in _elements_repere_page(page.get("elements", [])):
            if not isinstance(elem.get("position"), list) or not isinstance(elem.get("taille"), list):
                continue
            if elem.get("type") in GRID_EXEMPT_TYPES:
                continue
            max_x, max_y = _max_xy(elem)
            if elem["taille"][1] >= TAILLE_SIGNEE_MIN:
                max_x = None
            if elem["taille"][0] >= TAILLE_SIGNEE_MIN:
                max_y = None
            if max_x_bound is not None and max_x is not None and max_x > max_x_bound:
                violations.append({
                    "rule": "DHSF04",
                    "severity": NIVEAU_CLIP_GRILLE,
                    "page": page_no,
                    "id": elem.get("id", 0),
                    "type": elem.get("type", "?"),
                    "detail": f"max_X {max_x} > nb_col*4 ({nb_col}*4={max_x_bound}) -- saturation largeur (cause 'Objet en dehors de la clip grille')",
                })
            if max_y_bound is not None and max_y is not None and max_y > max_y_bound:
                violations.append({
                    "rule": "DHSF05",
                    "severity": NIVEAU_CLIP_GRILLE,
                    "page": page_no,
                    "id": elem.get("id", 0),
                    "type": elem.get("type", "?"),
                    "detail": f"max_Y {max_y} > nb_lig*9 ({nb_lig}*9={max_y_bound}) -- saturation hauteur (cause 'Objet en dehors de la clip grille')",
                })

        # DHSF01/DHSF02 : sur groupbox uniquement (children directs)
        groupboxes = [e for e in page.get("elements", []) if e.get("type") == "groupbox"]
        for gb in groupboxes:
            pos = gb.get("position", [0, 0])
            taille = gb.get("taille", [0, 0])
            if not (isinstance(pos, list) and isinstance(taille, list)):
                continue
            gb_y = pos[0]
            gb_h = taille[0]
            gb_id = gb.get("id", 0)
            children = gb.get("children", [])
            # `NbLignes` = positions Y DISTINCTES, pas nombre d'enfants : une grille 2x2
            # porte 4 enfants sur 2 lignes. La variable portait deja le bon nom.
            _ys = [c.get("position", [None])[0]
                   for c in children if c.get("type") in _GROUPBOX_CHILD_TYPES
                   and isinstance(c.get("position"), list) and c.get("position")]
            n_lines = len(set(_ys)) or sum(
                1 for c in children if c.get("type") in _GROUPBOX_CHILD_TYPES)

            if n_lines > 0:
                min_expected = n_lines * GROUPBOX_MIN_ESPACEMENT + GROUPBOX_OVERHEAD
                if gb_h < min_expected:
                    violations.append({
                        "rule": "DHSF01",
                        "severity": "error",
                        "page": page_no,
                        "id": gb_id,
                        "type": "groupbox",
                        "detail": (
                            f"taille H={gb_h} < min attendu {min_expected} "
                            f"({n_lines} lignes * 10 espacement min + 18 overhead) -- "
                            f"formule : NbLignes * espacement (10/12/14) + 18"
                        ),
                    })

                child_ys = [
                    c.get("position", [0, 0])[0]
                    for c in children
                    if isinstance(c.get("position"), list) and c.get("type") in _GROUPBOX_CHILD_TYPES
                ]
                if child_ys:
                    first_y = min(child_ys)
                    margin = first_y - gb_y
                    if margin < GROUPBOX_TITLE_RESERVE:
                        violations.append({
                            "rule": "DHSF02",
                            "severity": "warning",
                            "page": page_no,
                            "id": gb_id,
                            "type": "groupbox",
                            "detail": (
                                f"Y(premier enfant)={first_y} - Y(groupbox)={gb_y} = {margin} "
                                f"< {GROUPBOX_TITLE_RESERVE} (reserve titre) -- risque titre tronque"
                            ),
                        })

        # DHSF03 : gap entre groupbox consecutives, regroupees par colonne X
        by_col = defaultdict(list)
        for gb in groupboxes:
            pos = gb.get("position", [0, 0])
            if not isinstance(pos, list):
                continue
            by_col[pos[1]].append(gb)

        for x_col, gbs in by_col.items():
            sorted_gbs = sorted(gbs, key=lambda g: g["position"][0])
            for i in range(len(sorted_gbs) - 1):
                cur = sorted_gbs[i]
                nxt = sorted_gbs[i + 1]
                cur_end = cur["position"][0] + cur["taille"][0]
                nxt_y = nxt["position"][0]
                gap = nxt_y - cur_end
                if gap < GROUPBOX_MIN_GAP:
                    violations.append({
                        "rule": "DHSF03",
                        "severity": "warning",
                        "page": page_no,
                        "id": nxt.get("id", 0),
                        "type": "groupbox",
                        "detail": (
                            f"gap {gap} < {GROUPBOX_MIN_GAP} entre groupbox id={cur.get('id', 0)} "
                            f"(fin Y={cur_end}) et groupbox id={nxt.get('id', 0)} (debut Y={nxt_y}) "
                            f"-- colonne X={x_col}"
                        ),
                    })

    has_error = any(v["severity"] == "error" for v in violations)
    return {
        "valid": not has_error,
        "violations": violations,
        "stats": {
            "total": len(violations),
            "errors": sum(1 for v in violations if v["severity"] == "error"),
            "warnings": sum(1 for v in violations if v["severity"] == "warning"),
        },
    }


def validate_page_chain(tree: dict) -> dict:
    """Valide la chaine des pages : aucun `suiv=`/`prec=` ne doit designer une page absente.

    Pourquoi cette regle existe (#259). Le template zoom porte une page 12 "Identifiants" et la
    paire `suiv=12` / `prec=11` qui la chaine : la supprimer (table sans socle audit) en
    laissant le `suiv=12` de la page 11 laisse un lien vers une page absente.

    Regles :
        DHSF06 (error) : `suiv=N` alors que la page N n'existe pas dans le masque.
        DHSF07 (error) : `prec=N` alors que la page N n'existe pas dans le masque.

    Args:
        tree: arbre retourne par parse_dhsf().

    Returns:
        {"valid": bool, "violations": [{rule, severity, page, id, type, detail}, ...]}
    """
    presentes = {p.get("numero") for p in tree.get("pages", [])}
    violations = []
    for page in tree.get("pages", []):
        origine = page.get("numero", 0)
        for cle, regle in (("suiv", "DHSF06"), ("prec", "DHSF07")):
            cible = page.get(cle)
            if cible is None or cible in presentes:
                continue
            violations.append({
                "rule": regle,
                "severity": "error",
                "page": origine,
                "id": None,
                "type": "page",
                "detail": (
                    "page %s : %s=%s designe une page absente du masque "
                    "(pages presentes : %s). Retirer la ligne %s= (une page sans "
                    "successeur n'en a pas) ou reintroduire la page %s."
                    % (origine, cle, cible, sorted(n for n in presentes if n is not None),
                       cle, cible)
                ),
            })
    return {"valid": not violations, "violations": violations}


def validate_page_numbers(tree: dict) -> dict:
    """DHSF08 (error) : une page manque entre 1 et la derniere.

    Pourquoi (#571). Les 2 438 masques du standard X.13 sont numerotes de 1 a N sans trou.
    `dernier_id_page` ne donne pas le prochain
    numero : il compte les ident_unique (il depasse le dernier numero dans 1 722 masques du
    standard sur 2 438)."""
    presents = {p.get("numero") for p in tree.get("pages", []) if p.get("numero")}
    plus_grand = max(presents, default=0)
    violations = [{
        "rule": "DHSF08",
        "severity": "error",
        "page": n,
        "id": None,
        "type": "page",
        "detail": ("page %d absente : les pages se numerotent de 1 a %d sans trou, comme dans "
                   "tout le standard. "
                   "Ajouter la page %d ou renumeroter les suivantes." % (n, plus_grand, n)),
    } for n in range(1, plus_grand + 1) if n not in presents]
    return {"valid": not violations, "violations": violations}


def validate_instances_declarees(tree: dict) -> dict:
    """DHSF09 (error) : un objet lie a une donnee dont l'instance (3e terme de `donnee=`) n'est
    pas declaree dans [enregistrements].

    Pourquoi (#571, #592). C'est la liste des enregistrements du masque qui relie l'objet a la
    donnee : les 148 965 liaisons du standard X.13 y ont leur instance, sans exception. La
    declaration dans le code ([diva], `Public Record`) ne la remplace pas, et n'est pas exigee
    pour l'objet : elle sert au code qui lit l'instance (17 % des instances liees du standard ne
    sont pas declarees dans le [diva] du masque). L'instance se compare sans la casse ; le 1er
    terme (la table) peut differer de la ligne declaree (sous-structure d'un RecordSql)."""
    declarees = {r["alias"].lower() for r in tree.get("enregistrements", [])}
    violations = []
    for page in tree.get("pages", []):
        for elem in _flatten_elements(page.get("elements", [])):
            alias = (elem.get("donnee") or {}).get("alias")
            if not alias or alias.lower() in declarees:
                continue
            d = elem["donnee"]
            violations.append({
                "rule": "DHSF09",
                "severity": "error",
                "page": page.get("numero", 0),
                "id": elem.get("id", 0),
                "type": elem.get("type", "?"),
                "detail": ("donnee=%s,%s,%s : l'instance %s n'est pas declaree dans "
                           "[enregistrements], qui relie l'objet a la donnee. La declarer : "
                           "--action add-record. Un "
                           "`Public Record` dans le code ne suffit pas." % (
                               d.get("vue", ""), d.get("champ", ""), alias, alias)),
            })
    return {"valid": not violations, "violations": violations}


def validations(tree: dict) -> list[dict]:
    """Toutes les familles de controle, dans l'ordre de leurs codes : layout et bornes de grille
    (DHSF01-05), chaine des pages (DHSF06-07), numerotation (DHSF08), instances (DHSF09). Une
    seule liste pour `validate`, l'etat d'avant et la post-validation : elles ne peuvent plus
    diverger."""
    return (validate_groupbox_layout(tree)["violations"]
            + validate_page_chain(tree)["violations"]
            + validate_page_numbers(tree)["violations"]
            + validate_instances_declarees(tree)["violations"])


def comparer_validations(avant, violations):
    """La post-validation d'une modification : tout est liste, ce qu'elle AJOUTE en tete
    (`nouvelles`) ; `preexistantes` compte ce que le masque portait deja. Deux verdicts, pour
    deux questions : `valid`, celui de la MODIFICATION (elle n'ajoute aucune erreur) ;
    `masque_valide`, celui du MASQUE (il ne porte aucune erreur -- le meme que
    `--action validate`). Une violation se reconnait a (regle, page, id, type). Sans etat
    d'avant lisible (`avant` None), tout compte comme nouveau."""
    cle = lambda v: (v.get("rule"), v.get("page"), v.get("id"), v.get("type"))
    deja = {cle(v) for v in avant} if avant is not None else set()
    nouvelles = [v for v in violations if cle(v) not in deja]
    anciennes = [v for v in violations if cle(v) in deja]
    erreurs = sum(1 for v in violations if v["severity"] == "error")
    return {
        "valid": not any(v["severity"] == "error" for v in nouvelles),
        "masque_valide": erreurs == 0,
        "violations": nouvelles + anciennes,
        "nouvelles": nouvelles,
        "preexistantes": len(anciennes),
        "stats": {"total": len(violations), "errors": erreurs, "warnings": len(violations) - erreurs},
    }


def action_validate(path: str, tree: dict, params: dict) -> dict:
    """Action 'validate' : valide le masque sans modification. Lecture seule.

    Quatre familles de controles, cumulees (`validations`) :
      - layout des groupbox et bornes de grille (normes graphiques) ;
      - chaine des pages `suiv=`/`prec=` (#259) ;
      - numerotation des pages sans trou (#571) ;
      - instances liees declarees dans [enregistrements] (#571, #592).
    """
    violations = validations(tree)
    erreurs = sum(1 for v in violations if v["severity"] == "error")
    report = {"stats": {"total": len(violations), "errors": erreurs,
                        "warnings": len(violations) - erreurs}}
    # Le verdict du masque (le `masque_valide` de la post-validation) : seules les erreurs
    # l'invalident ; un avertissement (clip grille, comme xwin7) est dit sans le refuser.
    valide = not any(v["severity"] == "error" for v in violations)
    return {
        "success": valide,
        "action": "validate",
        "valid": valide,
        "violations": violations,
        **report,
    }


# ---------------------------------------------------------------------------
# Dispatch
# ---------------------------------------------------------------------------

def gen_groupbox_block(
    texte: str,
    gb_id: int,
    y_pos: int,
    x_pos: int,
    height: int,
    width: int,
) -> list[str]:
    """Generate the lines for a [groupbox] declarative block (wrapper-only).

    The groupbox declares the visual frame around the listed fields. Children
    are NOT moved into the block in this MVP -- they remain as siblings inside
    the page, visually inside the groupbox.
    """
    block = []
    block.append(f"{INDENT_1}[groupbox]\n")
    block.append(f"{INDENT_2}[presentation]\n")
    block.append(f"{INDENT_3}position={y_pos},{x_pos}\n")
    block.append(f"{INDENT_3}taille={height},{width}\n")
    block.append(f"{INDENT_3}id={gb_id}\n")
    block.append(f"{INDENT_3}wstyle=\"GROUPBOX\"\n")
    block.append(f"{INDENT_2}[texte]\n")
    block.append(f"{INDENT_3}texte=\"{texte}\"\n")
    return block


def action_add_groupbox(path: str, tree: dict, params: dict) -> dict:
    """Add a visual groupbox enveloping a list of existing fields (MVP).

    Required params:
      page_numero (int): target page number
      texte (str): groupbox title
      champs (list[int]): ids of fields to envelop

    Optional params:
      margin_x (int): horizontal padding around bbox (default: 5)
      margin_top (int): top reserve for title (default: 16, norme graphique)
      margin_bottom (int): bottom padding (default: 6)

    Mode wrapper-only : le groupbox est insere avant le 1er champ cible.
    Les champs ne sont pas repositionnes (restent en freres dans la page).
    Le repositionnement automatique des champs n'est pas gere.
    """
    page_num = params["page_numero"]
    texte = params["texte"]
    champs_ids = params.get("champs", [])
    if not champs_ids:
        return {"success": False, "error": "params.champs vide -- aucun id de champ a englober"}

    margin_x = params.get("margin_x", 5)
    margin_top = params.get("margin_top", 16)
    margin_bottom = params.get("margin_bottom", 6)

    # Find the target page
    page = None
    for p in tree["pages"]:
        if p["numero"] == page_num:
            page = p
            break
    if page is None:
        return {"success": False, "error": f"Page {page_num} introuvable"}

    # Localiser les champs cibles dans page["elements"]
    target_ids = set(champs_ids)
    matched = []
    for elem in page.get("elements", []):
        if elem.get("id") in target_ids:
            matched.append(elem)
    if not matched:
        return {"success": False, "error": f"Aucun des ids {champs_ids} trouve sur la page {page_num}"}
    missing = target_ids - {e.get("id") for e in matched}
    if missing:
        return {
            "success": False,
            "error": f"ids non trouves sur la page {page_num} : {sorted(missing)}",
        }

    # Calculer la bounding box des champs cibles
    min_y = min_x = None
    max_y = max_x = 0
    for elem in matched:
        pos = elem.get("position", [0, 0])
        tai = elem.get("taille", [0, 0])
        if not (isinstance(pos, list) and isinstance(tai, list)):
            continue
        y, x = pos[0], pos[1]
        h, w = tai[0], tai[1]
        if min_y is None or y < min_y:
            min_y = y
        if min_x is None or x < min_x:
            min_x = x
        if y + h > max_y:
            max_y = y + h
        if x + w > max_x:
            max_x = x + w
    if min_y is None or min_x is None:
        return {"success": False, "error": "Champs sans position parsable"}

    # Position et taille du groupbox (marges norme graphique)
    gb_y = max(0, min_y - margin_top)
    gb_x = max(0, min_x - margin_x)
    gb_height = (max_y - gb_y) + margin_bottom
    gb_width = (max_x - gb_x) + margin_x

    # Allouer l'id
    gb_id = compute_id_floor(tree) + 1

    # Bloc groupbox
    block = gen_groupbox_block(
        texte=texte, gb_id=gb_id,
        y_pos=gb_y, x_pos=gb_x,
        height=gb_height, width=gb_width,
    )

    # Insertion : avant le 1er champ cible (par ordre line_start)
    first_target = min(matched, key=lambda e: e.get("line_start", 0))
    insert_at = first_target.get("line_start", 0)
    if insert_at <= 0:
        return {"success": False, "error": "Impossible de determiner la ligne d'insertion"}
    # Convertir 1-based parser -> 0-based python index
    insert_at -= 1

    lines = read_file(path)
    lines = insert_lines(lines, insert_at, block)
    lines = update_dernier_id(lines, gb_id)
    lines = update_timestamp(lines)
    relecture = write_file(path, lines, creer_backup=not params.get("_no_backup", False))

    return avec_relecture(avertir_plage_surcharge({
        "success": None,
        "action": "add-groupbox",
        "page": page_num,
        "texte": texte,
        "champs_englobes": sorted(target_ids),
        "id_allocated": gb_id,
        "position": [gb_y, gb_x],
        "taille": [gb_height, gb_width],
        "lines_inserted": len(block),
        "mode": "wrapper-only (champs non repositionnes)",
    }, tree, "dernier_id"), relecture)


# ---------------------------------------------------------------------------
# add-record : declarer une instance dans [enregistrements] (#571, #592)
# ---------------------------------------------------------------------------

# Une ligne de [enregistrements] : `"<fichier>",,<table>,<instance>,<taille>,<drapeau>`, indentee
# d'une espace (10 201 lignes sur 10 201 au standard X.13), en minuscules (10 185), le 2e terme vide
# (10 084 ; 117 lignes `.dhsd` le renseignent, sens non etabli : il reste vide). Le drapeau suit
# le type du fichier : 0 pour un dictionnaire .dhsd (8 072 / 8 072), 1 pour un RecordSql .dhoq
# (2 129 / 2 129), dont la taille vaut 1024 (2 129 / 2 129). Pour un .dhsd, la taille est la
# `Taille=` de la table dans le dictionnaire : jamais
# recopiee d'un autre masque, qui peut porter une taille perimee (934 masques livres en portent
# une plus petite que l'actuelle).
DRAPEAU_ENREGISTREMENT = {".dhsd": 0, ".dhoq": 1}
TAILLE_RECORDSQL = 1024
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def taille_table(dictionnaire: str, table: str):
    """La `Taille=` de `table` dans un dictionnaire .dhsd : le bloc [TABLE] dont le premier `Nom=`
    est la table, sa premiere valeur. None si la table n'y est pas."""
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


def ligne_enregistrement(path: str, fichier: str, table: str, dictionnaire=None):
    """(ligne a ecrire sans l'instance, ou None ; erreur ou None) pour declarer `table` de
    `fichier`. La taille d'un .dhsd est lue dans le dictionnaire, jamais devinee."""
    ext = os.path.splitext(fichier)[1]
    if ext not in DRAPEAU_ENREGISTREMENT:
        return None, ("fichier=%r : un dictionnaire .dhsd ou un RecordSql .dhoq est attendu"
                      % fichier)
    if ext == ".dhoq":
        if dictionnaire:
            return None, ("dictionnaire n'a aucun effet pour un RecordSql .dhoq (taille %d) -- "
                          "retirer l'option" % TAILLE_RECORDSQL)
        return (fichier, table, TAILLE_RECORDSQL, DRAPEAU_ENREGISTREMENT[ext]), None
    chemin = dictionnaire or os.path.join(os.path.dirname(os.path.abspath(path)), fichier)
    if os.path.basename(chemin).lower() != fichier:
        return None, ("dictionnaire=%s ne porte pas le nom du fichier declare (%s) : la taille "
                      "doit venir du dictionnaire declare" % (chemin, fichier))
    if not os.path.isfile(chemin):
        return None, ("dictionnaire %s introuvable : passer son chemin (params.dictionnaire). La "
                      "taille de la table est lue dans le dictionnaire, jamais devinee ni "
                      "recopiee d'un autre masque." % chemin)
    taille = taille_table(chemin, table)
    if taille is None:
        return None, "table %s absente du dictionnaire %s" % (table, chemin)
    return (fichier, table, taille, DRAPEAU_ENREGISTREMENT[ext]), None


def index_enregistrements(lines: list[str]):
    """(index 0-based de l'en-tete [enregistrements], index ou inserer une ligne en fin de
    section), ou None si le masque n'a pas la section."""
    debut = next((i for i, l in enumerate(lines) if l.strip().lower() == "[enregistrements]"), None)
    if debut is None:
        return None
    fin = debut + 1
    for j in range(debut + 1, len(lines)):
        s = lines[j].strip()
        if SEC_TETE.match(lines[j]) and _indent0(lines[j]):
            break
        if s:
            fin = j + 1
    return debut, fin


SEC_TETE = re.compile(r"^\s*\[[^\]]+\]\s*$")


def _indent0(ligne: str) -> bool:
    return not ligne[:1].isspace()


def action_add_record(path: str, tree: dict, params: dict) -> dict:
    """Declare une instance dans [enregistrements] (#571, #592).

    Required params:
      fichier (str): "<dictionnaire>.dhsd" ou "<recordsql>.dhoq"
      table (str): la table (ou la vue du RecordSql)
      alias (str): l'instance, 3e terme du `donnee=` des objets qui s'en servent

    Optional params:
      dictionnaire (str): chemin du .dhsd ou lire la taille (defaut : le fichier de ce nom a
                          cote du masque) ; sans effet pour un .dhoq
    """
    manquants = [k for k in ("fichier", "table", "alias") if not params.get(k)]
    if manquants:
        return {"success": False, "error": "params manquants : %s" % ", ".join(manquants)}
    fichier = str(params["fichier"]).strip().lower()
    table, alias = str(params["table"]).strip().lower(), str(params["alias"]).strip().lower()
    for cle, val in (("table", table), ("alias", alias)):
        if not _IDENT.match(val):
            return {"success": False, "error": "params.%s=%r : un identifiant est attendu" % (cle, val)}
    deja = [r for r in tree.get("enregistrements", []) if r["alias"].lower() == alias]
    if deja:
        r = deja[0]
        res = {"success": True, "action": "add-record", "fichier_modifie": False,
               "deja_declaree": {"ligne": r["line"], "fichier": r["fichier"], "table": r["vue"],
                                 "alias": r["alias"], "taille": r["taille"]}}
        if (r["fichier"].lower(), r["vue"].lower()) != (fichier, table):
            res["avertissements"] = [
                "l'instance %s est deja declaree ligne %d sur %s/%s, pas sur %s/%s : rien change"
                % (alias, r["line"], r["fichier"], r["vue"], fichier, table)]
        return res
    decl, erreur = ligne_enregistrement(path, fichier, table, params.get("dictionnaire"))
    if erreur:
        return {"success": False, "action": "add-record", "error": erreur}
    lines = read_file(path)
    pos = index_enregistrements(lines)
    if pos is None:
        return {"success": False, "action": "add-record",
                "error": "le masque n'a pas de section [enregistrements]"}
    texte = ' "%s",,%s,%s,%d,%d' % (decl[0], decl[1], alias, decl[2], decl[3])
    lines = insert_lines(lines, pos[1], [texte + "\n"])
    lines = update_timestamp(lines)
    relecture = write_file(path, lines, creer_backup=not params.get("_no_backup", False))
    return avec_relecture({"success": None, "action": "add-record", "fichier_modifie": True,
                           "ligne": pos[1] + 1, "declaration": texte.strip(),
                           "taille_lue": decl[2]}, relecture)


# ---------------------------------------------------------------------------
# set-noms : nommer des objets existants (#916)
# ---------------------------------------------------------------------------

# Placement de `noms=`, mesure sur les 2 438 masques du standard X.13 (51 308 lignes `noms=`
# en [presentation]) : la ligne suit TOUJOURS le dernier de position/taille/angle (taille
# 51 306 fois, angle 2) et precede toute autre cle (id, cadrage, attache_*, colonnes_saisie,
# wstyle...) ; meme indentation que `taille=` (51 308 / 51 308) ; valeur entre guillemets
# (51 308 / 51 308). Multi-noms : 9 962 valeurs, separateur `;` exclusivement (12 002 `;`,
# aucune virgule), sans espace ni separateur final.
CLES_AVANT_NOMS = ("position", "taille", "angle")
SEPARATEUR_NOMS = ";"
_ATTR_PRES = re.compile(r"^(\s*)([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")
_ENTETE = re.compile(r"^\s*\[[^\]]+\]\s*$")


def _presentation_de(lines: list[str], elem: dict):
    """La [presentation] PROPRE a l'objet (pas celle d'un enfant) : (index 0-based de
    l'en-tete, [(index, indentation, cle, valeur)]), ou None si l'objet n'en a pas."""
    debut = elem["line_start"]                       # 1-based : la ligne [type] elle-meme
    fin = (elem["children"][0]["line_start"] - 1     # on s'arrete avant le premier enfant
           if elem.get("children") else elem["line_end"])
    for i in range(debut, min(fin, len(lines))):     # index 0-based i = ligne i+1
        if lines[i].strip().lower() != "[presentation]":
            continue
        attrs = []
        for j in range(i + 1, min(fin, len(lines))):
            s = lines[j].strip()
            if not s or s.startswith(";"):
                continue
            if _ENTETE.match(lines[j]):
                break
            m = _ATTR_PRES.match(lines[j].rstrip("\r\n"))
            if m:
                attrs.append((j, m.group(1), m.group(2), m.group(3)))
        return i, attrs
    return None


def _noms_de(valeur: str) -> list[str]:
    v = valeur.strip()
    if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
        v = v[1:-1]
    # `,` aussi a la lecture, par prudence : le standard ne l'emploie jamais.
    return [n.strip() for n in re.split(r"[;,]", v) if n.strip()]


def action_set_noms(path: str, tree: dict, params: dict) -> dict:
    """Pose ou complete le `noms=` d'objets EXISTANTS (#916).

    Required params:
      page_numero (int): page qui porte les objets
      ids (list[int]): id des objets (ceux de leur [presentation])
      noms (str): UN nom logique (sans `;`, `,` ni guillemet)

    Pour chaque objet : sans `noms=`, la ligne est inseree a la place mesuree au standard ;
    avec un `noms=` qui ne contient pas ce nom, il est ajoute apres un `;` ; s'il le contient
    deja (casse ignoree), rien ne change. Tout ou rien : un id introuvable, ambigu ou sans
    [presentation] refuse l'action avant toute ecriture. dernier_id n'est pas touche (aucun
    objet cree). Un onglet ne se nomme pas par cette action : elle nomme les
    objets.
    """
    page_num = params.get("page_numero")
    ids = params.get("ids") or []
    nom = params.get("noms")
    if not isinstance(nom, str) or not nom.strip():
        return {"success": False, "error": "params.noms vide -- un nom logique est attendu"}
    nom = nom.strip()
    interdits = [c for c in ('"', ";", ",", "\r", "\n") if c in nom]
    if interdits:
        return {"success": False, "error": (
            "params.noms=%r contient %s : un seul nom par appel (le separateur `;` est pose "
            "par l'action), sans guillemet." % (nom, interdits))}
    try:
        nom.encode("iso-8859-1")
    except UnicodeEncodeError:
        return {"success": False, "error": "params.noms=%r hors ISO-8859-1" % nom}
    if not isinstance(ids, list) or not ids or not all(
            isinstance(i, int) and not isinstance(i, bool) for i in ids):
        return {"success": False, "error": "params.ids : liste d'entiers non vide attendue"}

    page = next((p for p in tree["pages"] if p["numero"] == page_num), None)
    if page is None:
        return {"success": False, "error": f"Page {page_num} introuvable"}

    lines = read_file(path)
    objets_page = list(_flatten_elements(page.get("elements", [])))
    erreurs, plan = [], []
    for oid in dict.fromkeys(ids):
        cibles = [e for e in objets_page if e.get("id") == oid]
        if not cibles:
            erreurs.append("id %d introuvable sur la page %s" % (oid, page_num))
            continue
        if len(cibles) > 1:
            erreurs.append("id %d ambigu sur la page %s (%d objets, lignes %s)"
                           % (oid, page_num, len(cibles), [e["line_start"] for e in cibles]))
            continue
        elem = cibles[0]
        pres = _presentation_de(lines, elem)
        if pres is None:
            erreurs.append("id %d (%s, ligne %d) : aucune [presentation] ou poser noms="
                           % (oid, elem["type"], elem["line_start"]))
            continue
        _, attrs = pres
        noms_attr = [a for a in attrs if a[2].lower() == "noms"]
        if noms_attr:
            j, indent, cle, valeur = noms_attr[0]
            existants = _noms_de(valeur)
            if nom.lower() in (n.lower() for n in existants):
                plan.append({"id": oid, "type": elem["type"], "ligne": j + 1,
                             "effet": "deja_present", "avant": valeur.strip(),
                             "apres": valeur.strip()})
                continue
            nouveau = '"%s"' % SEPARATEUR_NOMS.join(existants + [nom])
            plan.append({"id": oid, "type": elem["type"], "ligne": j + 1, "effet": "complete",
                         "avant": valeur.strip(), "apres": nouveau,
                         "_op": ("remplace", j, "%s%s=%s\n" % (indent, cle, nouveau))})
            continue
        # Insertion : apres la suite initiale position/taille/angle, avant la premiere autre cle.
        ancre = None
        for (j, indent, cle, _v) in attrs:
            if cle.lower() in CLES_AVANT_NOMS:
                ancre = (j, indent)
            else:
                break
        if ancre is None:
            erreurs.append("id %d (%s, ligne %d) : [presentation] sans position/taille en tete, "
                           "placement de noms= non etabli" % (oid, elem["type"], elem["line_start"]))
            continue
        taille = next((a for a in attrs if a[2].lower() == "taille"), None)
        indent = taille[1] if taille else ancre[1]
        nouveau = '"%s"' % nom
        plan.append({"id": oid, "type": elem["type"], "ligne": ancre[0] + 2, "effet": "ajoute",
                     "avant": None, "apres": nouveau,
                     "_op": ("insere", ancre[0] + 1, "%snoms=%s\n" % (indent, nouveau))})
    if erreurs:
        return {"success": False, "action": "set-noms", "error": " ; ".join(erreurs),
                "erreurs": erreurs, "fichier_modifie": False}

    ops = [o.pop("_op") for o in plan if "_op" in o]
    resultat = {"success": None, "action": "set-noms", "page": page_num, "noms": nom,
                "objets": plan,
                "lines_inserted": sum(1 for o in ops if o[0] == "insere"),
                "lines_modified": sum(1 for o in ops if o[0] == "remplace")}
    if not ops:
        # Rien a ecrire : pas de sauvegarde, pas de timestamp, fichier intact.
        resultat.update(success=True, fichier_modifie=False)
        return resultat
    for (op, j, texte) in sorted(ops, key=lambda o: o[1], reverse=True):
        if op == "remplace":
            lines[j] = texte
        else:
            lines = insert_lines(lines, j, [texte])
    lines = update_timestamp(lines)
    relecture = write_file(path, lines, creer_backup=not params.get("_no_backup", False))
    resultat["fichier_modifie"] = True
    return avec_relecture(resultat, relecture)


# ---------------------------------------------------------------------------
# remap : adapter les liaisons d'un masque a une autre table (#764)
# ---------------------------------------------------------------------------

TYPES_LISTE_DE_CHOIX = {"multi_choix_tableau": "champ_tableau", "multi_choix": "champ"}
TYPES_COLONNE = CONTAINER_CHILDREN["tableau"]
# Ce qui porte une donnee (et garde un cadre « habite »).
_DONNEE = re.compile(r"^(\s*donnee\s*=\s*)([^,\s]*),([^,\s]*),([^,\s]*)(.*)$", re.IGNORECASE)


def _objets(tree: dict):
    """(page, objet, parent) pour chaque objet du masque."""
    def walk(elems, page, parent):
        for e in elems:
            yield page, e, parent
            yield from walk(e.get("children", []), page, e)
    for page in tree.get("pages", []):
        yield from walk(page.get("elements", []), page, None)


def _rect(e):
    pos, tai = e.get("position"), e.get("taille")
    if not (isinstance(pos, list) and isinstance(tai, list)):
        return None
    return (pos[0], pos[1], pos[0] + tai[0], pos[1] + tai[1])     # y0, x0, y1, x1


def _dans(r, cadre):
    return r is not None and cadre is not None and (
        cadre[0] <= r[0] and cadre[1] <= r[1] and r[2] <= cadre[2] and r[3] <= cadre[3])


def _libelle_de(page: dict, parent, champ: dict):
    """Le libelle PROPRE d'un champ de fiche : l'objet le plus proche a sa gauche, sur la meme
    ligne (meme Y) et sous le meme parent, quand c'est un obj_texte. Si un autre objet
    s'intercale (`"Quantite" [qte] [unite]`), le texte est le libelle d'un autre champ : None.
    Une colonne n'a pas de libelle separe (son titre est dans [param_colonne])."""
    rc = _rect(champ)
    if rc is None or champ["type"] in TYPES_COLONNE:
        return None
    freres = parent["children"] if parent is not None else page.get("elements", [])
    a_gauche = [e for e in freres if e is not champ and _rect(e) is not None
                and _rect(e)[0] == rc[0] and _rect(e)[3] <= rc[1]]
    if not a_gauche:
        return None
    voisin = max(a_gauche, key=lambda e: _rect(e)[3])
    return voisin if voisin["type"] == "obj_texte" else None


def _code_lignes(lines: list[str]):
    """Index 0-based des lignes du code propre au masque : entre [diva] et le premier [/diva]."""
    for i, l in enumerate(lines):
        if l.strip().lower() == "[diva]":
            for j in range(i + 1, len(lines)):
                if lines[j].strip().lower() == "[/diva]":
                    return range(i + 1, j)
            return range(i + 1, len(lines))
    return range(0)


def _cles_minuscules(d, nom):
    """{ancien: nouveau} en minuscules, comme l'editeur ecrit les termes de `donnee=`."""
    if d is None:
        return {}, None
    if not isinstance(d, dict) or not all(isinstance(k, str) and isinstance(v, str)
                                          for k, v in d.items()):
        return {}, "params.%s : un objet {ancien: nouveau} de chaines est attendu" % nom
    mauvais = [v for v in d.values() if not _IDENT.match(v.strip())]
    if mauvais:
        return {}, "params.%s : %s ne sont pas des identifiants" % (nom, mauvais)
    return {k.strip().lower(): v.strip().lower() for k, v in d.items()}, None


def _liste_minuscules(l, nom):
    if l is None:
        return set(), None
    if not isinstance(l, list) or not all(isinstance(x, str) for x in l):
        return set(), "params.%s : une liste de noms de champ est attendue" % nom
    return {x.strip().lower() for x in l}, None


def plan_remap(path: str, tree: dict, lines: list[str], params: dict) -> dict:
    """Le plan d'un remap, en lecture seule : ce qui serait reecrit, et ce qui manque pour
    pouvoir appliquer (`manque`). Voir action_remap."""
    erreurs = []
    instances = params.get("instances")
    if not isinstance(instances, list) or not instances or not all(isinstance(i, dict) for i in instances):
        return {"erreurs": ["params.instances : liste non vide de {source, cible, fichier, table} "
                            "attendue"]}
    champs, e1 = _cles_minuscules(params.get("champs"), "champs")
    vues, e2 = _cles_minuscules(params.get("vues"), "vues")
    supprimer, e3 = _liste_minuscules(params.get("supprimer"), "supprimer")
    convertir, e4 = _liste_minuscules(params.get("convertir"), "convertir")
    garder, e5 = _liste_minuscules(params.get("garder_liste"), "garder_liste")
    erreurs += [e for e in (e1, e2, e3, e4, e5) if e]
    for nom, a, b in (("supprimer et champs", supprimer, set(champs)),
                      ("convertir et garder_liste", convertir, garder),
                      ("supprimer et convertir", supprimer, convertir),
                      ("supprimer et garder_liste", supprimer, garder)):
        if a & b:
            erreurs.append("%s citent tous deux %s" % (nom, sorted(a & b)))

    decl = {r["alias"].lower(): r for r in tree.get("enregistrements", [])}
    remap = {}
    sources, cibles = {}, {}
    for k, inst in enumerate(instances, 1):
        src, cib = str(inst.get("source", "")).strip().lower(), str(inst.get("cible", "")).strip().lower()
        if not (_IDENT.match(src) and _IDENT.match(cib)):
            erreurs.append("instances[%d] : source et cible sont des identifiants" % k)
            continue
        # Deux entrees sur la meme source s'ecraseraient ; deux sur la meme cible declareraient
        # deux fois l'instance (le standard n'en a aucun doublon).
        if src in sources:
            erreurs.append("instances[%d] : la source %s est deja celle de instances[%d]"
                           % (k, src, sources[src]))
            continue
        sources[src] = k
        if cib in cibles:
            erreurs.append("instances[%d] : la cible %s est deja celle de instances[%d]"
                           % (k, cib, cibles[cib]))
            continue
        cibles[cib] = k
        if src not in decl:
            erreurs.append("instances[%d] : l'instance %s n'est pas declaree dans [enregistrements]"
                           % (k, src))
            continue
        if cib != src and cib in decl:
            erreurs.append("instances[%d] : l'instance cible %s est deja declaree (ligne %d)"
                           % (k, cib, decl[cib]["line"]))
            continue
        fichier = str(inst.get("fichier", "")).strip().lower()
        table = str(inst.get("table", "")).strip().lower()
        if not fichier or not _IDENT.match(table):
            erreurs.append("instances[%d] : fichier et table de la cible sont requis" % k)
            continue
        ligne, err = ligne_enregistrement(path, fichier, table, inst.get("dictionnaire"))
        if err:
            erreurs.append("instances[%d] : %s" % (k, err))
            continue
        remap[src] = {"cible": cib, "table_source": decl[src]["vue"].lower(), "ligne": ligne,
                      "decl": decl[src]}
    if erreurs:
        return {"erreurs": erreurs}

    liaisons, sans_correspondance, listes, vues_inconnues = [], {}, [], set()
    champs_vus = set()
    a_supprimer = []
    autres = {}
    for page, e, parent in _objets(tree):
        d = e.get("donnee") or {}
        alias = (d.get("alias") or "").lower()
        if not alias:
            continue
        if alias not in remap:
            autres[alias] = autres.get(alias, 0) + 1
            continue
        champ = (d.get("champ") or "").lower()
        vue = (d.get("vue") or "").lower()
        champs_vus.add(champ)
        info = {"page": page["numero"], "id": e.get("id"), "type": e["type"], "ligne": e["line_start"],
                "donnee": "%s,%s,%s" % (d.get("vue"), d.get("champ"), d.get("alias"))}
        if champ in supprimer:
            a_supprimer.append((page, e, parent))
            continue
        if champ not in champs:
            sans_correspondance.setdefault(champ, []).append(info)
            continue
        r = remap[alias]
        if vue == r["table_source"]:
            nouvelle_vue = r["ligne"][1]
        elif vue in vues:
            nouvelle_vue = vues[vue]
        else:
            vues_inconnues.add(vue)
            nouvelle_vue = None
        liaisons.append(dict(info, apres="%s,%s,%s" % (nouvelle_vue, champs[champ], r["cible"])))
        if e["type"] in TYPES_LISTE_DE_CHOIX:
            listes.append(dict(info, champ=champ,
                               decision=("convertir" if champ in convertir else
                                         "garder" if champ in garder else None)))
    inconnus = sorted((set(champs) | supprimer | convertir | garder) - champs_vus)
    if inconnus:
        erreurs.append("champs cites sans aucune liaison sur les instances remappees : %s"
                       % inconnus)

    # Ce que la suppression d'un champ emporte : l'objet, son libelle, et le cadre qui n'abrite
    # plus aucun objet lie a une donnee (avec les textes qu'il contient).
    supprimes = {}
    for page, e, parent in a_supprimer:
        supprimes[(page["numero"], e["line_start"])] = (page, e, "champ")
        lib = _libelle_de(page, parent, e)
        if lib is not None:
            supprimes[(page["numero"], lib["line_start"])] = (page, lib, "libelle")
    for page in tree.get("pages", []):
        pris = {k[1] for k in supprimes if k[0] == page["numero"]}
        if not pris:
            continue
        objets_page = [(e, par) for (pg, e, par) in _objets({"pages": [page]})]
        for cadre, _par in objets_page:
            if cadre["type"] != "groupbox":
                continue
            rcadre = _rect(cadre)
            dedans = [e for (e, _p) in objets_page if e is not cadre and _dans(_rect(e), rcadre)]
            donnees = [e for e in dedans if e.get("donnee")]
            if not donnees or any(e["line_start"] not in pris for e in donnees):
                continue
            supprimes[(page["numero"], cadre["line_start"])] = (page, cadre, "cadre")
            for e in dedans:
                if e["type"] == "obj_texte":
                    supprimes.setdefault((page["numero"], e["line_start"]), (page, e, "texte du cadre"))

    # Un objet supprime emporte tout son bloc : un objet lie GARDE qui s'y trouverait partirait
    # avec lui sans etre cite.
    retires = set()
    for (_pg, e, _role) in supprimes.values():
        retires.update(range(e["line_start"], e["line_end"] + 1))
    emportes = [l for l in liaisons if l["ligne"] in retires]

    code = [i + 1 for i in _code_lignes(lines)
            if any(re.search(r"\b%s\b" % re.escape(s), lines[i], re.IGNORECASE)
                   for s in list(remap) + [r["table_source"] for r in remap.values()])]

    manque = []
    if sans_correspondance:
        manque.append("champs sans correspondance (a mettre dans champs, ou dans supprimer) : %s"
                      % sorted(sans_correspondance))
    if vues_inconnues:
        manque.append("vues sans correspondance (a mettre dans vues) : %s" % sorted(vues_inconnues))
    if emportes:
        manque.append("objets lies gardes, a l'interieur d'un objet supprime : %s -- les citer aussi "
                      "dans supprimer, ou garder l'objet qui les contient"
                      % ["page %s id %s (%s)" % (l["page"], l["id"], l["donnee"]) for l in emportes][:10])
    indecises = sorted({l["champ"] for l in listes if l["decision"] is None})
    if indecises:
        manque.append("listes de choix a convertir en champ simple ou a garder (convertir, "
                      "garder_liste) : %s" % indecises)
    return {
        "erreurs": erreurs,
        "instances": [{"source": s, "cible": r["cible"],
                       "avant": "\"%s\",,%s,%s,%d,%d" % (r["decl"]["fichier"], r["decl"]["vue"], s,
                                                         r["decl"]["taille"], r["decl"]["type"]),
                       "apres": "\"%s\",,%s,%s,%d,%d" % (r["ligne"][0], r["ligne"][1], r["cible"],
                                                         r["ligne"][2], r["ligne"][3]),
                       "ligne": r["decl"]["line"]} for s, r in remap.items()],
        "liaisons": liaisons,
        "listes_de_choix": listes,
        "suppressions": [{"page": pg["numero"], "id": e.get("id"), "type": e["type"],
                          "ligne": e["line_start"], "role": role,
                          "texte": e.get("texte"), "donnee": e.get("donnee")}
                         for (pg, e, role) in sorted(supprimes.values(), key=lambda x: x[1]["line_start"])],
        "sans_correspondance": sans_correspondance,
        "squelette_champs": {c: None for c in sorted(sans_correspondance)},
        "code_a_revoir": code[:200],
        "instances_non_remappees": autres,
        "avertissements": ([
            "instances liees qui ne seront pas remappees : %s -- le frere des filtres ne porte pas "
            "toujours le nom `<instance>_sel` ; le citer dans instances s'il doit suivre la nouvelle "
            "table" % ", ".join("%s (%d liaison(s))" % kv for kv in sorted(autres.items())
                               if kv[0] != "zoomselection")]
            if any(a != "zoomselection" for a in autres) else []),
        "manque": manque,
        "_supprimes": supprimes,
        "_remap": remap,
        "_champs": champs,
        "_vues": vues,
        "_convertir": convertir,
    }


def action_remap(path: str, tree: dict, params: dict) -> dict:
    """Adapte un masque a une autre table : ses liaisons, ses declarations, ses listes de choix
    (#764). En deux temps : sans `appliquer`, un PLAN en lecture seule ; avec `appliquer: true`,
    l'application de ce plan, refusee tant qu'il manque une decision.

    Required params:
      instances (list): [{source, cible, fichier, table[, dictionnaire]}] -- l'instance a
          remplacer, la nouvelle, et sa declaration (fichier .dhoq ou .dhsd et table ; la taille
          d'un .dhsd est lue dans le dictionnaire). Le frere des filtres (souvent
          `<instance>_sel`, pas toujours) se remappe en le citant aussi ; le plan liste les
          instances liees qui ne le seront pas (`instances_non_remappees`).
      champs (dict): {champ source: champ cible}, un par champ lie sur ces instances (le meme nom
          s'il ne change pas)

    Optional params:
      vues (dict): {vue source: vue cible} pour une liaison dont le 1er terme n'est pas la table
          declaree de l'instance (sous-structure)
      supprimer (list): champs source sans equivalent dans la cible -- l'objet est supprime,
          avec son libelle et le cadre qui n'abrite plus aucun objet lie
      convertir (list): champs dont la liste de choix devient une colonne (ou un champ) simple
      garder_liste (list): champs dont la liste de choix est gardee
      appliquer (bool): false (defaut) = plan seul

    Rien n'est converti ni supprime sans que le champ soit cite ;
    les liaisons d'autres instances (`rowinfo,rowinfo,zoomselection`...) et les pages ne sont
    jamais touchees ; le code est signale (`code_a_revoir`), pas reecrit.
    """
    lines = read_file(path)
    plan = plan_remap(path, tree, lines, params)
    if plan["erreurs"]:
        return {"success": False, "action": "remap", "fichier_modifie": False,
                "error": " ; ".join(plan["erreurs"]), "erreurs": plan["erreurs"]}
    prives = {k: plan.pop(k) for k in [k for k in plan if k.startswith("_")]}
    plan.pop("erreurs")
    appliquer = params.get("appliquer", False)
    if not isinstance(appliquer, bool):
        return {"success": False, "action": "remap", "error": "params.appliquer : true ou false"}
    if not appliquer:
        return {"success": True, "action": "remap", "mode": "plan", "fichier_modifie": False,
                "pret": not plan["manque"], **plan}
    if plan["manque"]:
        return {"success": False, "action": "remap", "mode": "application", "fichier_modifie": False,
                "error": "plan incomplet, rien ecrit : " + " ; ".join(plan["manque"]), **plan}

    supprimes = prives["_supprimes"]
    remap, champs, vues = prives["_remap"], prives["_champs"], prives["_vues"]
    convertir = prives["_convertir"]
    a_retirer = set()
    for (_n, _l), (_pg, e, _r) in supprimes.items():
        a_retirer.update(range(e["line_start"] - 1, e["line_end"]))
    # Liaisons : chaque ligne `donnee=` d'un objet garde, sur une instance remappee.
    reecrites, converties = 0, 0
    for page, e, _par in _objets(tree):
        d = e.get("donnee") or {}
        alias = (d.get("alias") or "").lower()
        if alias not in remap or e["line_start"] - 1 in a_retirer:
            continue
        r = remap[alias]
        fin_propre = (e["children"][0]["line_start"] - 1 if e.get("children") else e["line_end"])
        for i in range(e["line_start"], fin_propre):
            m = _DONNEE.match(lines[i].rstrip("\r\n"))
            if not m or m.group(4).lower() != alias:
                continue
            vue = m.group(2).lower()
            nvue = r["ligne"][1] if vue == r["table_source"] else vues[vue]
            lines[i] = "%s%s,%s,%s%s\n" % (m.group(1), nvue, champs[m.group(3).lower()],
                                           r["cible"], m.group(5))
            reecrites += 1
            break
        # Liste de choix convertie : l'en-tete change de type, [param_multi] s'en va ; le style
        # reste (le standard en porte de pareils sur des colonnes simples).
        if e["type"] in TYPES_LISTE_DE_CHOIX and (d.get("champ") or "").lower() in convertir:
            tete = lines[e["line_start"] - 1]
            lines[e["line_start"] - 1] = tete.replace("[%s]" % e["type"],
                                                      "[%s]" % TYPES_LISTE_DE_CHOIX[e["type"]], 1)
            for i in range(e["line_start"], fin_propre):
                if lines[i].strip().lower() == "[param_multi]":
                    ind = len(lines[i]) - len(lines[i].lstrip(" \t"))
                    j = i + 1
                    while j < fin_propre and not (_ENTETE.match(lines[j]) and
                                                  len(lines[j]) - len(lines[j].lstrip(" \t")) <= ind):
                        j += 1
                    a_retirer.update(range(i, j))
                    converties += 1
                    break
    attendues = len(plan["liaisons"])
    a_convertir = sum(1 for l in plan["listes_de_choix"] if l["decision"] == "convertir")
    if (reecrites, converties) != (attendues, a_convertir):
        return {"success": False, "action": "remap", "mode": "application", "fichier_modifie": False,
                "error": ("rien ecrit : %d liaisons reecrites sur %d prevues, %d listes de choix "
                          "converties sur %d -- une ligne `donnee=` ou `[param_multi]` n'a pas la "
                          "forme attendue" % (reecrites, attendues, converties, a_convertir)),
                **plan}
    # Declarations : la ligne de chaque instance remappee.
    for src, r in remap.items():
        i = r["decl"]["line"] - 1
        ind = lines[i][:len(lines[i]) - len(lines[i].lstrip(" "))]
        lines[i] = '%s"%s",,%s,%s,%d,%d\n' % (ind, r["ligne"][0], r["ligne"][1], r["cible"],
                                             r["ligne"][2], r["ligne"][3])
    lines = [l for i, l in enumerate(lines) if i not in a_retirer]
    lines = update_timestamp(lines)
    relecture = write_file(path, lines, creer_backup=not params.get("_no_backup", False))
    restantes = [o for o in (plan_restant(path, remap))]
    res = avec_relecture({"success": None, "action": "remap", "mode": "application",
                          "fichier_modifie": True, "lignes_retirees": len(a_retirer),
                          "liaisons_restantes_sur_les_anciennes_instances": restantes, **plan},
                         relecture)
    if restantes and res.get("success"):
        res["success"] = False
        res["error"] = "des liaisons restent sur les anciennes instances : %s" % restantes[:10]
    return res


def plan_restant(path: str, remap: dict) -> list:
    """Relit le masque ecrit : les objets encore lies a une instance remappee."""
    return ["page %s id %s (%s)" % (pg["numero"], e.get("id"), e["type"])
            for pg, e, _p in _objets(parse_dhsf(path))
            if ((e.get("donnee") or {}).get("alias") or "").lower() in remap]


ACTIONS = {
    "add-field": action_add_field,
    "add-column": action_add_column,
    "add-page": action_add_page,
    "add-groupbox": action_add_groupbox,
    "add-record": action_add_record,
    "set-noms": action_set_noms,
    "remap": action_remap,
    "validate": action_validate,
}

# Les actions qui n'ecrivent jamais : seules permises sur un compagnon `_base`.
ACTIONS_LECTURE = {"validate"}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Modifications incrementales sur un fichier .dhsf."
    )
    parser.add_argument(
        "--path", required=True, help="Fichier .dhsf a modifier"
    )
    parser.add_argument(
        "--action", required=True, choices=list(ACTIONS.keys()),
        help="Action a effectuer"
    )
    parser.add_argument(
        "--params", required=True,
        help="JSON avec les parametres de l'action"
    )
    parser.add_argument("--no-backup", action="store_true",
                    help="Ne pas creer la sauvegarde <fichier>.devkit.bak avant de le reecrire.")

    args = parser.parse_args()

    if not os.path.isfile(args.path):
        print(f"Error: file not found: {args.path}", file=sys.stderr)
        sys.exit(1)

    try:
        params = json.loads(args.params)
    except json.JSONDecodeError as e:
        print(f"Error: invalid JSON in --params: {e}", file=sys.stderr)
        sys.exit(1)

    if not isinstance(params, dict):
        print("Error: --params doit etre un objet JSON", file=sys.stderr)
        sys.exit(1)

    # Un masque d'impression n'est pas lu par ce skill : aucune action, `validate` comprise (elle
    # rendait `valid: true` sur un masque dont elle n'avait vu aucun objet).
    if est_masque_impression(args.path):
        print(json.dumps({"success": False, "action": args.action, "fichier_modifie": False,
                          "error": refus_masque_impression(args.path)}, ensure_ascii=False, indent=2))
        sys.exit(1)

    # La copie du standard que garde une surcharge ne s'ecrit pas (on ne touche jamais au
    # standard). Lire et valider restent permis.
    if args.action not in ACTIONS_LECTURE and est_compagnon_base(args.path):
        print(json.dumps({"success": False, "action": args.action, "fichier_modifie": False,
                          "error": refus_compagnon_base(args.path)}, ensure_ascii=False, indent=2))
        sys.exit(1)

    # Le choix de sauvegarde voyage par params : les fonctions action_* recoivent
    # (path, tree, params) et n'ont pas acces a args.
    params["_no_backup"] = bool(args.no_backup)

    # Parse the file to get the tree
    tree = parse_dhsf(args.path)

    # Ce que le masque portait AVANT la modification : la post-validation separe ce que la
    # modification introduit de ce qui preexistait (calcule avant l'action, qui peut modifier
    # l'arbre en place).
    avant = None
    if args.action != "validate":
        try:
            avant = validations(tree)
        except Exception:  # noqa: BLE001
            avant = None

    # Dispatch
    action_fn = ACTIONS[args.action]
    result = action_fn(args.path, tree, params)

    # Post-modification : toutes les familles de controle, comme `--action validate` (une seule
    # liste, `validations`) : la post-validation n'en executait qu'une partie, si bien qu'un
    # masque a la chaine cassee passait en silence apres une modification alors que `validate`
    # l'aurait dit. Chirurgical : juste emettre l'info dans le JSON de retour, ne pas bloquer
    # l'action. L'appelant (orchestrateur creating-diva-entity ou humain) decide quoi faire.
    # Un plan (remap sans `appliquer`) n'ecrit rien : rien a revalider.
    if args.action not in ACTIONS_LECTURE and result.get("success") and result.get("fichier_modifie", True):
        try:
            retree = parse_dhsf(args.path)
            violations = validations(retree)
            # Meme forme qu'avant -- {valid, violations, stats} -- pour ne pas casser les
            # appelants, plus `nouvelles` et `preexistantes` (voir comparer_validations).
            result["post_validation"] = comparer_validations(avant, violations)
        except Exception as e:  # noqa: BLE001
            result["post_validation"] = {
                "valid": None,
                "error": f"post-validation skipped: {e}",
            }

    print(json.dumps(result, ensure_ascii=False, indent=2))

    if not result.get("success"):
        sys.exit(1)


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
