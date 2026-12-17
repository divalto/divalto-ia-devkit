#!/usr/bin/env python3
"""Ajoute un index a une table EXISTANTE d'un dictionnaire .dhsd.

Le geste couvre ce qu'il fallait faire a la main : rediger le bloc [INDEX], le placer dans
le groupe de son fichier (bloc [BASE]), ecrire la ligne [INDEXL] -- sans elle l'index est
ignore --, et dater la modification des index du fichier (DateMIndex).

L'index est un index NOMME : sa lettre cle est laissee a blanc et une ligne `Alias=` porte
son nom de cle, comme `AloGrp1_libelle` dans gtfdd.dhsd. Il n'y a donc pas de lettre a
choisir, et le nom est libre.

Usage :
    py add_index.py --dhsd <dict.dhsd> --table <Table> --name <NomIndex>
        --fields Dos,CliCode --user <login_diva>
        [--base <Fichier>] [--key-name <NomCle>] [--label <Libelle>]
        [--condition <Champ>=<Valeur>] [--type 1|4] [--dry-run] [--no-backup]

Type d'index (position 7 de `CLE=`) : il se deduit de la composition de la cle, jamais du
nommage.
  - 1, normal : par defaut. Sur une table qui porte un identifiant (`CE=`), la condition de
    l'index est cet identifiant ; elle ne retient rien de plus, toutes les lignes de la table
    la remplissent. Une condition d'egalite sur un sous-ensemble (`--condition`) reste un
    index normal : le code condition passe en majeur de l'index SQL.
  - 4, conditionnel : sur demande (`--type 4`), avec une condition d'egalite sur un
    sous-ensemble -- utile si ce sous-ensemble est petit. Une condition qui n'est pas une
    egalite impose le type 4 ; ses codes d'operateur ne sont pas documentes, l'outil la
    refuse : la declarer dans l'editeur de dictionnaire.
  - 2, 3, 5 : une meme lettre qui sert plusieurs tables (multi-tables, avec identifiant) ou
    plusieurs descriptions (multi-descriptions). Cet outil declare UN index pour UNE table :
    refuses.

Le drapeau « cle primaire » (position 6) est toujours `n` : une table n'a qu'une cle
primaire, et un index ajoute n'a pas vocation a l'etre.

Le dictionnaire est sauvegarde en `<fichier>.devkit.bak` avant d'etre reecrit (une copie
`<fichier>.bak` faite a la main n'est jamais touchee), puis la table est revalidee
(validate_dhsd, dont DICT17 : index sans ligne [INDEXL] et l'inverse).

Pour un index sur une table du STANDARD (dictionnaire de surcharge) : l'outil refuse, voir
reference/dhsd-surcharge-indexes.md.

Sortie JSON sur stdout. Exit codes : 0 = index ajoute (ou apercu), 1 = refus (rien ecrit),
2 = fichier introuvable, illisible, ou sauvegarde impossible (rien ecrit).
"""

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nature_to_size import nature_to_size  # noqa: E402
from _ecriture_sure import (EncodageImpossible, SauvegardeImpossible,  # noqa: E402
                            ecrire_octets, encoder_ou_refuser, sauvegarder)
from generate_dhsd_block import (generate_datem, generate_version_line,  # noqa: E402
                                 valider_creator)
from validate_dhsd import (bases_de_la_table, index_du_fichier, lignes_indexl,  # noqa: E402
                           validate_dhsd_file)

ENCODING = "iso-8859-1"
NOM_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
CONDITION_RE = re.compile(r"^([A-Za-z][A-Za-z0-9_]*)\s*(=|<>|!=|<=|>=|<|>)\s*(.*)$")


class Refus(Exception):
    """Demande refusee : rien n'est ecrit (code 1)."""


def _entete(s):
    s = s.strip()
    return s.upper() if s.startswith("[") and s.endswith("]") else None


def lire_table(lines, table):
    """Bloc [TABLE] `table` (casse ignoree) : {nom, ce, champs: [{nom, position, repetition}],
    taille}, ou None."""
    i = 0
    while i < len(lines):
        if _entete(lines[i]) != "[TABLE]":
            i += 1
            continue
        info = {"nom": None, "ce": None, "champs": [], "taille": None}
        j, dans_champs = i + 1, False
        while j < len(lines):
            s = lines[j].strip()
            h = _entete(s)
            if h == "[CHAMPS]":
                dans_champs = True
            elif h == "[/CHAMPS]":
                break
            elif h:
                break
            elif info["nom"] is None and s.startswith("Nom="):
                info["nom"] = s[4:].split(",")[0].strip()
            elif dans_champs and s.startswith("Nom="):
                p = s[4:].split(",")
                if len(p) >= 6 and p[1].strip().isdigit():
                    info["champs"].append({
                        "nom": p[0].strip(), "position": int(p[1]),
                        "repetition": int(p[5]) if p[5].strip().isdigit() else 0})
            elif not dans_champs and s.upper().startswith("CE="):
                p = s[3:].split(",", 1)
                info["ce"] = (p[0].strip(), p[1] if len(p) > 1 else "")
            elif not dans_champs and s.upper().startswith("TAILLE="):
                t = s[7:].split(",")[0].strip()
                info["taille"] = int(t) if t.isdigit() else None
            j += 1
        if info["nom"] and info["nom"].lower() == table.lower():
            return info
        i = j
    return None


def natures_declarees(lines):
    """{nom en minuscules : Nature} des blocs [CHAMP] globaux."""
    natures, nom, dans = {}, None, False
    for l in lines:
        s = l.strip()
        h = _entete(s)
        if h == "[CHAMP]":
            dans, nom = True, None
            continue
        if h:
            dans = False
            continue
        if dans and s.startswith("Nom=") and nom is None:
            nom = s[4:].split(",")[0].strip().lower()
        elif dans and s.startswith("Nature=") and nom:
            natures.setdefault(nom, s[7:].strip())
    return natures


def taille_du_champ(champ, table, natures):
    """(taille, source). La Nature declaree fait foi ; a defaut, le champ identifiant (`CE=`)
    vaut 1 octet ; a defaut, l'ecart avec le champ suivant de la table (ou la Taille= pour le
    dernier). Rend (None, raison) si rien ne la donne."""
    nature = natures.get(champ["nom"].lower())
    if nature:
        info = nature_to_size(nature)
        if info:
            return info["size"], "Nature=" + nature
        return None, f"Nature '{nature}' non reconnue"
    if table["ce"] and champ["nom"].lower() == table["ce"][0].lower():
        return 1, "identifiant de la table"
    champs = sorted(table["champs"], key=lambda c: c["position"])
    k = champs.index(champ)
    if k + 1 < len(champs):
        return champs[k + 1]["position"] - champ["position"], "position du champ suivant"
    if table["taille"]:
        return table["taille"] - champ["position"] + 1, "Taille= de la table"
    return None, "ni Nature declaree, ni champ suivant, ni Taille="


def blocs_index(lines):
    """[(debut, fin, base, nom, alias)] des blocs [INDEX] (indices de ligne 0-based)."""
    blocs, i = [], 0
    while i < len(lines):
        if _entete(lines[i]) != "[INDEX]":
            i += 1
            continue
        base = nom = alias = None
        j = i + 1
        while j < len(lines) and _entete(lines[j]) != "[/INDEX]":
            s = lines[j].strip()
            if _entete(s) in ("[INDEX]", "[INDEXL]"):
                j -= 1
                break
            if s.startswith("Nom=") and nom is None:
                nom = s[4:].split(",")[0].strip()
            elif s.upper().startswith("CLE=") and base is None:
                base = s[4:].split(",")[0].strip()
            elif s.upper().startswith("ALIAS=") and alias is None:
                alias = s[6:].strip()
            j += 1
        blocs.append((i, j, base or "", nom or "", alias))
        i = j + 1
    return blocs


def position_bloc(lines, base):
    """Ligne (0-based) ou inserer le bloc : apres le dernier index du fichier `base` ; sinon au
    rang alphabetique de son groupe (le standard groupe les index par fichier, dans l'ordre
    des fichiers) ; sinon juste avant la section [INDEXL]."""
    blocs = blocs_index(lines)
    du_fichier = [b for b in blocs if b[2].lower() == base.lower()]
    if du_fichier:
        return du_fichier[-1][1] + 1
    for b in blocs:
        if b[2].lower() > base.lower():
            return b[0]
    if blocs:
        return blocs[-1][1] + 1
    for i, l in enumerate(lines):
        if _entete(l) == "[INDEXL]":
            return i
    raise Refus("Section [INDEXL] absente du dictionnaire : structure inattendue, rien ecrit.")


def position_indexl(lines, base):
    """Ligne (0-based) ou inserer la ligne [INDEXL] : apres la derniere ligne du fichier
    `base`, sinon avant la premiere d'un fichier qui le suit, sinon avant [/INDEXL]."""
    debut = fin = None
    for i, l in enumerate(lines):
        h = _entete(l)
        if h == "[INDEXL]":
            debut = i
        elif h == "[/INDEXL]" and debut is not None:
            fin = i
            break
    if debut is None or fin is None:
        raise Refus("Section [INDEXL] ... [/INDEXL] introuvable : rien ecrit.")
    apres = None
    for i in range(debut + 1, fin):
        s = lines[i].strip()
        if not s.startswith("Nom="):
            continue
        b = s[4:].split(",")[0].strip().lower()
        if b == base.lower():
            apres = i + 1
        elif b > base.lower() and apres is None:
            return i
    return apres if apres is not None else fin


def bloc_base(lines, base):
    """(debut, ligne [TABLES], ligne DateMIndex ou None) du bloc [BASE] `base`."""
    i = 0
    while i < len(lines):
        if _entete(lines[i]) == "[BASE]":
            nom = date = None
            j = i + 1
            while j < len(lines) and _entete(lines[j]) != "[TABLES]":
                s = lines[j].strip()
                if s.startswith("Nom=") and nom is None:
                    nom = s[4:].split(",")[0].strip()
                elif s.upper().startswith("DATEMINDEX="):
                    date = j
                j += 1
            if nom and nom.lower() == base.lower():
                return i, j, date
            i = j
        i += 1
    return None


def nom_ecrit(lines, base):
    """Le nom du fichier `base` tel que l'ecrit son bloc [BASE]."""
    debut, fin, _d = bloc_base(lines, base)
    return next(l.strip()[4:].split(",")[0].strip()
                for l in lines[debut:fin] if l.strip().startswith("Nom="))


def preparer(lines, args):
    """Calcule l'index et les trois modifications. Leve Refus. Rend (lignes, rapport)."""
    user = valider_creator(args.user)
    if not NOM_RE.match(args.name):
        raise Refus(f"Nom d'index '{args.name}' invalide : une lettre, puis lettres, chiffres "
                    f"ou '_' (forme de tous les noms d'index du standard).")
    cle_nom = args.key_name or args.name
    if not NOM_RE.match(cle_nom):
        raise Refus(f"Nom de cle '{cle_nom}' invalide : une lettre, puis lettres, chiffres ou '_'.")
    libelle = args.label or args.name
    if "," in libelle:
        raise Refus("Le libelle ne peut pas contenir de virgule : elle couperait la ligne Nom=.")

    table = lire_table(lines, args.table)
    if table is None:
        surcharge = any(_entete(l) == "[TABLEU]" for l in lines)
        raise Refus(f"Table '{args.table}' introuvable dans ce dictionnaire."
                    + (" Ce fichier est une surcharge : un index sur une table du standard se "
                       "declare a la main, voir reference/dhsd-surcharge-indexes.md."
                       if surcharge else ""))
    tname = table["nom"]

    texte = "\n".join(lines)
    bases = sorted(nom_ecrit(lines, b) for b in bases_de_la_table(texte, tname)
                   if bloc_base(lines, b) is not None)
    if args.base:
        if args.base.lower() not in [b.lower() for b in bases]:
            raise Refus(f"La table '{tname}' n'est pas rattachee au fichier '{args.base}' "
                        f"(son [TABLES] ne la liste pas). Fichiers qui la portent : "
                        f"{', '.join(bases) or 'aucun'}.")
        base = args.base
    elif len(bases) == 1:
        base = bases[0]
    elif not bases:
        raise Refus(f"La table '{tname}' n'est rattachee a aucun fichier ([BASE]) de ce "
                    f"dictionnaire : un index n'y servirait a rien. La rattacher d'abord.")
    else:
        raise Refus(f"La table '{tname}' est rattachee a plusieurs fichiers ({', '.join(bases)}) : "
                    f"preciser --base.")
    debut_base = bloc_base(lines, base)
    base = nom_ecrit(lines, base)

    # Nom et nom de cle libres dans le fichier
    pris = set()
    for _d, _f, b, n, a in blocs_index(lines):
        if b.lower() == base.lower():
            pris |= {n.lower()} | ({a.lower()} if a else set())
    pris |= {i.lower() for b, _t, i in lignes_indexl(texte) if b.lower() == base.lower()}
    for valeur, quoi in ((args.name, "nom d'index"), (cle_nom, "nom de cle")):
        if valeur.lower() in pris:
            raise Refus(f"Le {quoi} '{valeur}' est deja employe par un index du fichier "
                        f"'{base}' : en choisir un autre.")

    # Champs de la cle
    noms = [c.strip() for c in args.fields.split(",") if c.strip()]
    if not noms:
        raise Refus("--fields vide : donner les champs de la cle, dans l'ordre.")
    doublons = sorted({n for n in noms if [x.lower() for x in noms].count(n.lower()) > 1})
    if doublons:
        raise Refus(f"Champ(s) en double dans la cle : {', '.join(doublons)}.")
    par_nom = {c["nom"].lower(): c for c in table["champs"]}
    natures = natures_declarees(lines)
    cle, pos = [], 1
    for n in noms:
        champ = par_nom.get(n.lower())
        if champ is None:
            # Un sous-champ de structure ou un champ d'une table inseree (TableInsere=) n'a pas
            # sa ligne dans les [CHAMPS] de la table : le message ne tranche pas entre les deux.
            raise Refus(f"Champ '{n}' absent des champs de la table '{tname}'. S'il vient d'une "
                        f"structure ou d'une table inseree (TableInsere=), il n'est pas pris en "
                        f"charge par l'outil : declarer cet index dans l'editeur de dictionnaire.")
        if champ["repetition"]:
            raise Refus(f"Champ '{champ['nom']}' : champ tableau (repetition "
                        f"{champ['repetition']}), non pris en charge dans une cle.")
        taille, source = taille_du_champ(champ, table, natures)
        if not taille or taille < 1:
            raise Refus(f"Taille du champ '{champ['nom']}' inconnue ({source}) : impossible de "
                        f"placer les champs suivants dans la cle.")
        cle.append({"nom": champ["nom"], "position": pos, "taille": taille, "source": source})
        pos += taille

    # Condition et type -- le type se deduit de la composition de la cle
    if args.condition:
        m = CONDITION_RE.match(args.condition.strip())
        if not m:
            raise Refus(f"--condition '{args.condition}' : attendu <Champ>=<Valeur>.")
        champ_c, op, val = m.group(1), m.group(2), m.group(3)
        if op != "=":
            raise Refus(f"Condition '{args.condition}' : l'operateur n'est pas l'egalite. Un tel "
                        f"index est obligatoirement de type 4 (conditionnel), et le code de cet "
                        f"operateur dans le fichier n'est pas documente : le declarer dans "
                        f"l'editeur de dictionnaire.")
        cc = par_nom.get(champ_c.lower())
        if cc is None:
            raise Refus(f"Code condition '{champ_c}' absent de la table '{tname}'.")
        if taille_du_champ(cc, table, natures)[0] != 1:
            raise Refus(f"Code condition '{cc['nom']}' : un code condition est un champ d'UN "
                        f"caractere.")
        if not (len(val) == 1 or re.fullmatch(r"\d{3}", val)):
            raise Refus(f"Valeur de condition '{val}' : un caractere (ou son code sur 3 chiffres).")
        condition = (cc["nom"], "2", val)
    elif table["ce"] and table["ce"][1]:
        condition = (table["ce"][0], "2", table["ce"][1])
    else:
        condition = ("", "1", "032")
    type_index = args.type or "1"
    if type_index in ("2", "3", "5"):
        raise Refus(f"Type {type_index} : il concerne une lettre partagee par plusieurs tables "
                    f"(2 multi-tables, 5 avec identifiant) ou plusieurs descriptions "
                    f"(3 multi-descriptions). Cet outil declare un index pour une seule table : "
                    f"type 1 (normal) ou 4 (conditionnel).")
    if type_index == "4" and not args.condition:
        raise Refus("Type 4 (conditionnel) : il faut une condition qui retient un sous-ensemble "
                    "de la table (--condition <Champ>=<Valeur>). La condition sur l'identifiant "
                    "de la table retient toutes ses lignes.")

    date_m = generate_datem()
    ligne_cle = (f"CLE={base}, ,{condition[0]},{condition[1]},{condition[2]},n,"
                 f"{type_index},n")
    bloc = (["[INDEX]", generate_version_line(user), f"Nom={args.name},{libelle},1",
             f"DateM={date_m}", ligne_cle, f"Alias={cle_nom}", "[CHAMPS]"]
            + [f"Nom={c['nom']},{c['position']},0," for c in cle]
            + ["[/CHAMPS]", "[/INDEX]"])
    ligne_l = f"Nom={base},{tname},{args.name},0"

    # Trois modifications. Le DateMIndex existant se remplace (rien ne bouge) ; les insertions
    # partent de la plus basse dans le fichier, pour que les positions calculees restent justes.
    nouvelles = list(lines)
    _d, p_tables, p_date = debut_base
    insertions = [(position_indexl(lines, base), [ligne_l]), (position_bloc(lines, base), bloc)]
    avant = None
    if p_date is not None:
        avant = nouvelles[p_date].strip()[len("DateMIndex="):]
        nouvelles[p_date] = f"DateMIndex={date_m}"
    else:
        insertions.append((p_tables, [f"DateMIndex={date_m}"]))
    for p, contenu in sorted(insertions, key=lambda x: -x[0]):
        nouvelles[p:p] = contenu

    rapport = {
        "table": tname,
        "base": base,
        "index": {"nom": args.name, "nom_de_cle": cle_nom, "libelle": libelle,
                  "type": type_index, "cle_primaire": "n", "ligne_cle": ligne_cle,
                  "champs": cle},
        "indexl": ligne_l,
        "date_m_index": {"avant": avant, "apres": date_m},
    }
    return nouvelles, rapport


def main():
    parser = argparse.ArgumentParser(
        description="Ajoute un index nomme a une table existante d'un dictionnaire .dhsd "
                    "(bloc [INDEX], ligne [INDEXL], DateMIndex du fichier).")
    parser.add_argument("--dhsd", required=True, help="Dictionnaire .dhsd a modifier")
    parser.add_argument("--table", required=True, help="Table existante a indexer")
    parser.add_argument("--name", required=True,
                        help="Nom de l'index (Nom= du bloc, cite par [INDEXL] ; nom de l'index SQL)")
    parser.add_argument("--fields", required=True,
                        help="Champs de la cle, dans l'ordre, separes par des virgules")
    parser.add_argument("--user", required=True,
                        help="Login DIVA estampille dans la ligne Version= (20 car. max)")
    parser.add_argument("--base", default=None,
                        help="Fichier ([BASE]) de l'index, si la table est rattachee a plusieurs")
    parser.add_argument("--key-name", default=None,
                        help="Nom de cle (ligne Alias=) ; defaut : le nom de l'index")
    parser.add_argument("--label", default=None, help="Libelle de l'index ; defaut : son nom")
    parser.add_argument("--condition", default=None,
                        help="Condition d'egalite sur un sous-ensemble : <Champ>=<Valeur>")
    parser.add_argument("--type", default=None, choices=["1", "2", "3", "4", "5"],
                        help="Type d'index SQL : 1 normal (defaut) ou 4 conditionnel")
    parser.add_argument("--dry-run", action="store_true",
                        help="N'ecrit rien : rend ce qui serait ecrit")
    parser.add_argument("--no-backup", action="store_true",
                        help="Ne pas sauvegarder le dictionnaire en <fichier>.devkit.bak")
    args = parser.parse_args()

    result = {"status": "error", "file": args.dhsd, "dry_run": args.dry_run, "backup": None,
              "backup_replaced": False}

    def sortir(code, message=None):
        if message:
            result["error"] = message
            print(f"Erreur : {message}", file=sys.stderr)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        sys.exit(code)

    if not os.path.isfile(args.dhsd):
        sortir(2, f"dictionnaire introuvable (ou pas un fichier) : {args.dhsd}")
    try:
        with open(args.dhsd, "rb") as f:
            brut = f.read()
    except OSError as e:
        sortir(2, f"lecture impossible : {e}")
    if b"\r\n" not in brut or brut.replace(b"\r\n", b"").count(b"\n"):
        sortir(1, "le dictionnaire n'est pas en fins de ligne CRLF : le remettre en ISO-8859-1 + "
                  "CRLF avant (writing-diva-files/convert_file.py), rien ecrit.")
    lines = brut.decode(ENCODING).split("\r\n")

    try:
        nouvelles, rapport = preparer(lines, args)
    except (Refus, ValueError) as e:
        sortir(1, str(e))
    result.update(rapport)

    if args.dry_run:
        result["status"] = "ok"
        sortir(0)

    try:
        donnees = encoder_ou_refuser("\r\n".join(nouvelles), ENCODING, os.path.basename(args.dhsd))
    except EncodageImpossible as e:
        sortir(1, str(e))
    if not args.no_backup:
        try:
            result["backup"], result["backup_replaced"] = sauvegarder(args.dhsd)
        except SauvegardeImpossible as e:
            sortir(2, str(e))
    try:
        ecrire_octets(args.dhsd, donnees)
    except OSError as e:
        sortir(2, f"ecriture impossible ({e}) : le dictionnaire est intact.")

    validation = validate_dhsd_file(args.dhsd, rapport["table"])
    result["validation"] = {k: validation.get(k) for k in ("valid", "errors", "warnings",
                                                           "non_verifie")}
    result["status"] = "ok"
    sortir(0)


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
