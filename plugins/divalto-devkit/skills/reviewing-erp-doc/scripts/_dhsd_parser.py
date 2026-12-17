#!/usr/bin/env python3
"""_dhsd_parser.py -- Mini-parseur de fichier dictionnaire Divalto (.dhsd).

**Vendoring selectif** : extraction de la fonction `parse_dhsd_table` depuis
`managing-diva-dictionaries/scripts/validate_dhsd.py`. Le validateur complet
embarque ses controles de coherence (codes DICT01 a DICT17), qui ne sont pas utiles
au relecteur ; on ne garde que l'extraction structurelle (champs + indexes).

Repris du canonique : la reconnaissance, dans le [CHAMPS] d'une table, des deux
constructions qui ne sont pas des lignes de champ :
- `TableInsere=<table>,<position>,<longueur>,...` : une fenetre, qui insere a
  `position` les champs d'une autre table ;
- `[UNION]` / `TailleUnion=<position>,<longueur>,...` / membres / `[/UNION]` :
  des champs superposes, a positions RELATIVES au debut de l'union.

Ajoute pour le relecteur, qui compare des NOMS de champs (le canonique, lui,
compte une fenetre comme un bloc de `longueur` octets) :
- une fenetre est developpee en champs de la table inseree, cherchee dans le
  meme dictionnaire sans tenir compte de la casse, fenetres de cette table
  comprises. Chaque champ ainsi lu porte `fenetre` : la chaine des tables
  inserees qui y menent (vide pour un champ declare par la table elle-meme) ;
- une fenetre dont la table est absente du dictionnaire, ou qui reboucle, est
  rendue dans `fenetres_non_resolues`, jamais devinee ;
- un membre d'union garde son nom, porte `dans_union` et sa position absolue
  (debut de l'union + position relative - 1) ;
- la table est cherchee sans tenir compte de la casse, et ses index sont lus dans
  [INDEXL], la table qui relie chaque index a sa table ;
- chaque champ porte `colonnes` : les noms que la base lui donne (regroupements
  [CHAMPR] eclates, tableaux developpes, cf. `_colonnes`).

API :
- parse_dhsd_file(path, table_name) -> {"fields": [...], "indexes": [...],
  "fenetres_non_resolues": [...]}

Source canonique : managing-diva-dictionaries/scripts/validate_dhsd.py
"""
from __future__ import annotations

from pathlib import Path


def _entier(valeur: str) -> int | None:
    valeur = valeur.strip()
    return int(valeur) if valeur.isdigit() else None


def _groupes_et_natures(lines: list[str]) -> tuple[dict, dict]:
    """Les regroupements de [CHAMPR] et la Nature de chaque [CHAMP], cles en minuscules.

    [CHAMPR] porte, par regroupement, une ligne `nom=<groupe>` suivie d'un [CHAMPL] qui
    liste ses membres (`Nom=<membre>,<position relative>,...`). Un [CHAMP] porte
    `Nom=<champ>,<libelle>,1` et `Nature=...` ; un tableau s'ecrit `Nature=<nature>*<n>`.
    """
    groupes: dict[str, list[str]] = {}
    natures: dict[str, tuple[str, list[str]]] = {}
    section, groupe, champ = None, None, None
    union, premier = 0, False    # [UNION] d'un regroupement : seul son premier membre compte
    for brute in lines:
        line = brute.strip()
        haut = line.upper()
        if haut == "[UNION]":
            union, premier = union + 1, True
            continue
        if haut == "[/UNION]":
            union = max(union - 1, 0)
            continue
        if haut.startswith("[") and haut not in ("[CHAMPL]", "[/CHAMPL]"):
            section, groupe, champ, union = haut, None, None, 0
            continue
        if section == "[CHAMPR]":
            if line.startswith("nom="):
                groupe = line[4:].strip()
                groupes.setdefault(groupe.lower(), [])
            elif line.startswith("Nom=") and groupe is not None:
                if union and not premier:
                    continue
                premier = False
                groupes[groupe.lower()].append(line[4:].split(",")[0].strip())
        elif section == "[CHAMP]":
            if champ is None and line.startswith("Nom="):
                champ = line[4:].split(",")[0].strip()
                natures.setdefault(champ.lower(), ("", []))
            elif champ is not None and line.startswith("Nature="):
                natures[champ.lower()] = (line[7:].strip(), natures[champ.lower()][1])
            elif champ is not None and line.startswith("Flags="):
                natures[champ.lower()] = (natures[champ.lower()][0], line[6:].strip().split(","))
    return groupes, natures


def _dimensions(nature: str) -> list[int]:
    """`8,3*3` -> [3] ; `10*4*4` -> [4, 4] ; `20` -> []."""
    return [n for n in (_entier(v) for v in nature.split("*")[1:]) if n]


def _indices(dimensions: list[int]) -> list[str]:
    combinaisons = [""]
    for n in dimensions:
        combinaisons = [c + f"{i:04d}" for c in combinaisons for i in range(1, n + 1)]
    return combinaisons


def _colonnes(nom: str, groupes: dict, natures: dict, pile: tuple = ()) -> list[str]:
    """Les noms de colonne que la base donne a un champ.

    Regle mesuree sur le standard X.13 contre sa base :
    - un regroupement [CHAMPR] dont le 4e indicateur de `Flags=` vaut `o` devient les
      colonnes de ses membres (`FullPino` -> `PrefPiNo`, `PiNo`) ; avec `n`, il reste une
      colonne (`ExoDDt`, `UserCrDh`, `Iban3`) ;
    - un tableau devient une colonne par element, suffixee `_0001`... et `_00010001` pour
      deux dimensions (`Dim`, `Nature=8,3*3` -> `Dim_0001` a `Dim_0003`) ; un regroupement
      eclate le porte sur ses membres (`CoeMtTb`, tableau de 6 -> `CoeMt_0001`...).
    """
    cle = nom.lower()
    nature, flags = natures.get(cle, ("", []))
    externes = _dimensions(nature)
    eclate = bool(groupes.get(cle)) and len(flags) > 3 and flags[3].strip().lower() == "o"
    if not eclate or cle in pile:
        return [nom + ("_" + s if s else "") for s in _indices(externes)]
    colonnes = []
    for membre in groupes[cle]:
        for col in _colonnes(membre, groupes, natures, pile + (cle,)):
            base, _, interne = col.rpartition("_") if _est_suffixe(col) else (col, "", "")
            for s in _indices(externes):
                suffixe = s + interne
                colonnes.append(base + ("_" + suffixe if suffixe else ""))
    return colonnes


def _est_suffixe(col: str) -> bool:
    """Vrai si `col` finit par un suffixe d'element de tableau (`_0001`, `_00010002`...)."""
    base, sep, fin = col.rpartition("_")
    return bool(sep) and bool(base) and fin.isdigit() and len(fin) % 4 == 0


def _bloc_champs(lines: list[str], table_name: str, ignorer_casse: bool) -> list[str] | None:
    """Lignes du [CHAMPS] de la premiere [TABLE] dont le `Nom=` vaut `table_name`, ou None."""
    cible = table_name.lower() if ignorer_casse else table_name
    i = 0
    while i < len(lines):
        if lines[i].strip() != "[TABLE]":
            i += 1
            continue
        j = i + 1
        nom = None
        while j < len(lines):
            tl = lines[j].strip()
            if tl.startswith("Nom="):
                nom = tl[4:].split(",", 1)[0]
                break
            if tl.startswith("[") and not tl.startswith("[TABLE"):
                break
            j += 1
        if nom is not None and (nom.lower() if ignorer_casse else nom) == cible:
            # Le [CHAMPS] suit l'en-tete de la table. Une table sans [CHAMPS] (3 au standard
            # X.13) ne declare aucun champ : elle ne prend pas ceux de la table suivante.
            k = j + 1
            while k < len(lines) and lines[k].strip() != "[CHAMPS]":
                if lines[k].strip().startswith("["):
                    return []
                k += 1
            fin = k + 1
            while fin < len(lines) and lines[fin].strip() != "[/CHAMPS]":
                fin += 1
            return lines[k + 1:fin]
        i = j
    return None


def _lire_champs(lines: list[str], bloc: list[str], decalage: int, chaine: list[str],
                 non_resolues: list[dict]) -> list[dict]:
    """Champs d'un [CHAMPS] ; `decalage` + position relative = position dans la table cible."""
    champs: list[dict] = []
    bases: list[int | None] = [decalage]   # une entree par [UNION] ouverte
    for brute in bloc:
        line = brute.strip()
        haut = line.upper()
        if haut == "[UNION]":
            bases.append(None)              # connue a la ligne TailleUnion=
        elif haut == "[/UNION]":
            if len(bases) > 1:
                bases.pop()
        elif haut.startswith("TAILLEUNION="):
            if len(bases) > 1 and bases[-2] is not None:
                debut = _entier(line.split("=", 1)[1].split(",")[0])
                bases[-1] = None if debut is None else bases[-2] + debut - 1
        elif haut.startswith("TABLEINSERE="):
            valeurs = line.split("=", 1)[1].split(",")
            cible = valeurs[0].strip()
            position = _entier(valeurs[1]) if len(valeurs) > 1 else None
            if cible.lower() in [t.lower() for t in chaine]:
                non_resolues.append({"table": chaine[-1], "cible": cible, "chaine": chaine + [cible],
                                     "raison": "la table inseree reboucle sur une table de la chaine"})
                continue
            sous_bloc = _bloc_champs(lines, cible, ignorer_casse=True)
            if sous_bloc is None:
                non_resolues.append({"table": chaine[-1], "cible": cible, "chaine": chaine + [cible],
                                     "raison": "table inseree absente du dictionnaire"})
                continue
            base = bases[-1]
            sous_decalage = None if base is None or position is None else base + position - 1
            for champ in _lire_champs(lines, sous_bloc, sous_decalage if sous_decalage is not None else 0,
                                      chaine + [cible], non_resolues):
                if sous_decalage is None:
                    champ["position"] = None
                if len(bases) > 1:
                    champ["dans_union"] = True
                champs.append(champ)
        elif line.startswith("Nom="):
            parts = line[4:].split(",")
            relative = _entier(parts[1]) if len(parts) > 1 else None
            base = bases[-1]
            champs.append({
                "name": parts[0],
                "position": None if relative is None or base is None else base + relative,
                "dans_union": len(bases) > 1,
                "fenetre": chaine[1:],
            })
    return champs


def _lire_table(content: str, table_name: str) -> tuple[list[dict], list[dict]]:
    lines = content.splitlines()
    # Casse ignoree : un livrable de documenting-erp porte le nom SQL de la table, en
    # majuscules (`TMPBF` pour `TmpBf`) ; au standard X.13, 248 fenetres citent deja leur
    # table dans une autre casse.
    bloc = _bloc_champs(lines, table_name, ignorer_casse=True)
    if bloc is None:
        return [], []
    non_resolues: list[dict] = []
    champs = _lire_champs(lines, bloc, 0, [table_name], non_resolues)
    groupes, natures = _groupes_et_natures(lines)
    for champ in champs:
        champ["colonnes"] = _colonnes(champ["name"], groupes, natures)
    return champs, non_resolues


def _noms_de_tables(lines: list[str]) -> list[str]:
    """Les noms (en minuscules) de toutes les [TABLE] du dictionnaire."""
    noms, attendu = set(), False
    for brute in lines:
        line = brute.strip()
        if line == "[TABLE]":
            attendu = True
        elif attendu and line.startswith("Nom="):
            noms.add(line[4:].split(",")[0].strip().lower())
            attendu = False
        elif line.startswith("["):
            attendu = False
    return sorted(noms)


def parse_dhsd_fields(content: str, table_name: str) -> list[dict]:
    """Extrait la liste des champs declares dans [CHAMPS] de la table cible.

    Reprend la logique de parse_dhsd_table de validate_dhsd.py, fenetres developpees
    (cf. en-tete du module).
    """
    return _lire_table(content, table_name)[0]


def parse_dhsd_indexes(content: str, table_name: str) -> list[dict]:
    """Extrait la liste des index de la table cible, lus dans [INDEXL]...[/INDEXL].

    Un [INDEX] ne nomme pas sa table : c'est un bloc de la zone des fichiers. Le lien
    table -> index est la table [INDEXL], une ligne par index :
        [INDEXL]
        Nom=<fichier>,<table>,<index>,0
        [/INDEXL]
    La table est comparee sans tenir compte de la casse ; un index cite par plusieurs
    fichiers n'est rendu qu'une fois.
    """
    cible = table_name.lower()
    indexes: list[dict] = []
    vus: set[str] = set()
    dans_indexl = False
    for brute in content.splitlines():
        line = brute.strip()
        if line.upper() == "[INDEXL]":
            dans_indexl = True
        elif line.upper() == "[/INDEXL]":
            dans_indexl = False
        elif dans_indexl and line.startswith("Nom="):
            parts = [p.strip() for p in line[4:].split(",")]
            if len(parts) >= 3 and parts[1].lower() == cible and parts[2].lower() not in vus:
                vus.add(parts[2].lower())
                indexes.append({"name": parts[2], "fichier": parts[0], "table": parts[1]})
    return indexes


def parse_dhsd_file(path: Path, table_name: str) -> dict:
    content = path.read_text(encoding="iso-8859-1")
    fields, non_resolues = _lire_table(content, table_name)
    return {
        "fields": fields,
        "tables": _noms_de_tables(content.splitlines()),
        "indexes": parse_dhsd_indexes(content, table_name),
        "fenetres_non_resolues": non_resolues,
    }
