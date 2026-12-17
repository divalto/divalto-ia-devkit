#!/usr/bin/env python3
"""Modifie les tables d'un dictionnaire DIVA (.dhsd).

Actions:
    list-fields   Liste les champs d'une table avec natures et positions
    add-field     Ajoute un champ dans une table
    modify-field  Modifie la nature d'un champ existant
    remove-field  Supprime un champ d'une table

Usage:
    py modify_dhsd_table.py --action list-fields --dhsd PATH --table TABLE
    py modify_dhsd_table.py --action add-field --dhsd PATH --table TABLE --name FIELD --nature NATURE [--after FIELD] [--dry-run] [--no-backup]
    py modify_dhsd_table.py --action modify-field --dhsd PATH --table TABLE --name FIELD --new-nature NATURE [--dry-run] [--no-backup]
    py modify_dhsd_table.py --action remove-field --dhsd PATH --table TABLE --name FIELD [--dry-run] [--no-backup]

La sauvegarde `<fichier>.devkit.bak` est faite PAR DEFAUT avant toute ecriture ;
`--no-backup` s'en passe. Il n'y a pas d'option `--backup`. Une copie `<fichier>.bak`
faite a la main n'est jamais touchee. Le JSON nomme la sauvegarde (`backup`) et dit s'il
en a remplace une precedente (`backup_replaced`).

Sortie JSON sur stdout, erreurs sur stderr.
Exit codes:
    0 = succes
    1 = erreur utilisateur (argument invalide, Nature invalide, champ deja existant, champ
        deja declare avec une autre Nature, champ employe par une autre table pour
        modify-field, champ standard protege, .dhsd non conforme AVANT ecriture, table
        portant TableInsere= / [UNION] ou sans [CHAMPS] pour une ecriture) ;
        pour list-fields : une taille inconnue ou une disposition
        incoherente (le JSON est ecrit quand meme, avec `incoherences`)
    2 = ressource introuvable (fichier .dhsd absent, table ou champ non trouve), ou
        erreur d'usage signalee par argparse (option inconnue, --action manquante)
    3 = erreur interne (exception non previsible), ou effet NON CONFIRME par la relecture

LE VERDICT SE DEDUIT DE LA RELECTURE, IL NE S'ANNONCE PAS
---------------------------------------------------------
Les trois actions ecrivantes rendaient `"success": True` en dur, juste apres l'appel
d'ecriture et sans aucune condition. `write_dhsd` ecrit et ne retourne rien : le champ
etait donc vrai par construction -- il restait vrai si le fichier n'avait pas ete ecrit,
s'il l'avait ete en UTF-8, ou si la modification n'y figurait pas.

Desormais le fichier est RELU apres ecriture, et `success` se deduit de ce qu'on y
trouve : le fichier existe, il ne porte pas de sequence UTF-8 la ou DIVA attend de
l'ISO-8859-1, ses fins de ligne sont toutes CRLF, la modification demandee y est
effectivement presente, et la Taille relue est celle qui a ete calculee.

En `--dry-run` rien n'est ecrit : il n'y a donc rien a relire, et le bloc `verification`
le DIT (`effectuee: false` + `raison`) au lieu de laisser croire a un controle qui n'a
pas eu lieu. `success` y signifie seulement que la simulation est allee au bout.
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _nature_to_size import nature_to_size
from _ecriture_sure import (EncodageImpossible, SauvegardeImpossible,  # noqa: E402
                            ecrire_octets, encoder_ou_refuser, sauvegarder)

ENCODING = "iso-8859-1"

STANDARD_SIZES = {
    "Ce1": 1, "Ce2": 1, "Ce3": 1, "Ce4": 1, "Ce5": 1,
    "Ce6": 1, "Ce7": 1, "Ce8": 1, "Ce9": 1, "CeA": 1,
    "CeB": 1, "CeC": 1, "Ce": 10,
    "Dos": 3, "UserCr": 30, "UserMo": 30, "UserTrace": 50,
}
STANDARD_FIELDS = set(STANDARD_SIZES.keys())


def is_u_field(name, table_name):
    """Detecte si un champ est le U-field (zone libre utilisateur) de la table.

    Le nom du U-field est "U" + nom_table. La casse peut varier selon
    les versions historiques du dictionnaire (UArt / UAdriso / UArtGarantie),
    on compare donc en minuscules.
    """
    if table_name is None:
        return False
    return name.lower() == f"u{table_name}".lower()


def fail(msg, code=1):
    print(msg, file=sys.stderr)
    sys.exit(code)


def meme_nature(a, b):
    """Deux ecritures d'une meme Nature : sans espaces, sans distinction de casse
    (`12,d2` et `12,D2` designent la meme Nature)."""
    return re.sub(r"\s+", "", a or "").upper() == re.sub(r"\s+", "", b or "").upper()


def compter_residus_utf8(raw):
    """Sequences UTF-8 residuelles dans un flux cense etre ISO-8859-1.

    Reprise de writing-diva-files/scripts/verify_encoding.py (`find_utf8_residue`) :
    un octet 0xC2/0xC3 suivi d'une continuation 0x80-0xBF (un accent Latin-1 encode en
    UTF-8), ou U+FFFD (0xEF 0xBF 0xBD). Dans un vrai .dhsd ISO-8859-1, ces sequences
    n'apparaissent quasi jamais : leur presence signe un fichier passe par UTF-8.
    """
    n, i, taille = 0, 0, len(raw)
    while i < taille:
        b = raw[i]
        if b in (0xC2, 0xC3) and i + 1 < taille and 0x80 <= raw[i + 1] <= 0xBF:
            n, i = n + 1, i + 2
            continue
        if b == 0xEF and i + 2 < taille and raw[i + 1] == 0xBF and raw[i + 2] == 0xBD:
            n, i = n + 1, i + 3
            continue
        i += 1
    return n


def mesurer_encodage(raw):
    """(encodage, sequences UTF-8) mesures sur les OCTETS d'un .dhsd.

    ISO-8859-1 decode n'importe quelle suite d'octets : un decodage qui reussit ne prouve
    rien. Ce qui se mesure, c'est la PRESENCE de sequences multi-octets UTF-8. Deux
    formes : un fichier entierement decodable en UTF-8 (`utf-8`), et un fichier MIXTE --
    des sequences UTF-8 a cote d'octets Latin-1 isoles (`mixte`) -- qui ne se decode pas
    en entier en UTF-8 et echappait donc a un detecteur qui ne testait que le decodage.
    """
    if not any(b >= 0x80 for b in raw):
        return "us-ascii", 0
    try:
        raw.decode("utf-8")
        return "utf-8", None
    except UnicodeDecodeError:
        pass
    residus = compter_residus_utf8(raw)
    return ("mixte" if residus else ENCODING), residus


def mesurer_fins_de_ligne(raw):
    """(etat, LF, CRLF, CR seuls) mesures sur les octets."""
    nb_lf = raw.count(b"\n")
    nb_crlf = raw.count(b"\r\n")
    nb_cr_seul = raw.count(b"\r") - nb_crlf
    if nb_lf == 0 and nb_cr_seul == 0:
        etat = "aucune"
    elif nb_lf == nb_crlf and nb_cr_seul == 0:
        etat = "CRLF"
    elif nb_crlf == 0 and nb_cr_seul == 0:
        etat = "LF"
    else:
        etat = "MIXTE"
    return etat, nb_lf, nb_crlf, nb_cr_seul


def refuser_etat_prealable(path):
    """Refuse d'ecrire dans un .dhsd dont l'etat, AVANT tout effet, est deja non conforme
    d'une facon que l'ecriture ne corrige pas -- fichier intact, exit 1.

    Sans ce refus, l'ecriture avait lieu, puis la relecture trouvait l'etat prealable et
    rendait « le fichier ecrit ne porte pas l'effet annonce » (exit 3) alors que la
    modification y figurait : un etat prealable confondu avec un effet manque. Des LF,
    eux, ne sont pas refuses : l'ecriture les normalise en CRLF. Un CR isole et des
    sequences UTF-8 survivent a l'ecriture : ils sont refuses.
    """
    with open(path, "rb") as f:
        raw = f.read()
    encodage, residus = mesurer_encodage(raw)
    motifs = []
    # Le remede se dit PAR ETAT : convert_file.py (skill writing-diva-files) convertit un
    # fichier UTF-8, repare un fichier mixte sequence par sequence, et corrige un CR isole
    # (retire devant une fin de ligne, change en fin de ligne ailleurs).
    if encodage == "utf-8":
        motifs.append("il est encode en UTF-8 (encodage mesure : utf-8) -- le convertir "
                      "d'abord avec le skill writing-diva-files (convert_file.py)")
    elif encodage == "mixte":
        motifs.append("il porte %d sequence(s) UTF-8 a cote d'octets ISO-8859-1 (encodage "
                      "mesure : mixte) -- le reparer d'abord avec le skill writing-diva-files "
                      "(convert_file.py, sequence par sequence ; --apercu montre les lignes "
                      "touchees avant d'ecrire ; un U+FFFD, caractere deja perdu, se ressaisit)"
                      % residus)
    lignes_cr = [raw.count(b"\n", 0, i) + 1 for i in range(len(raw))
                 if raw[i] == 0x0D and raw[i + 1:i + 2] != b"\n"]
    if lignes_cr:
        motifs.append("il porte %d CR isole(s), hors d'une fin de ligne CRLF, ligne(s) %s "
                      "-- le corriger d'abord avec le skill writing-diva-files "
                      "(convert_file.py), puis relire ces lignes"
                      % (len(lignes_cr), ", ".join(map(str, lignes_cr[:5]))))
    if motifs:
        fail("Modification refusee, fichier intact : le .dhsd n'est pas conforme AVANT "
             "toute ecriture, et l'ecriture ne le corrigerait pas (DIVA attend de "
             "l'ISO-8859-1 + CRLF) : %s." % " ; ".join(motifs))


def read_dhsd(path):
    """Lit un .dhsd et renvoie la liste de lignes (sans fin de ligne)."""
    with open(path, "rb") as f:
        raw = f.read()
    text = raw.decode(ENCODING)
    return text.replace("\r\n", "\n").split("\n")


def write_dhsd(path, lines, backup=True):
    """Ecrit un .dhsd en ISO-8859-1 + CRLF, apres sauvegarde. Rend (sauvegarde, remplacee).

    La sauvegarde est l ETAT PAR DEFAUT (--no-backup pour s en passer), comme dans
    writing-diva-files. Et si la copie echoue, on REFUSE d ecrire : ecraser un fichier
    existant apres avoir perdu le filet est le scenario que le filet couvre.
    """
    # L'encodage passe AVANT la sauvegarde et avant toute ouverture : `open(path, "wb")`
    # tronque a 0 octet des l'ouverture, donc un caractere hors ISO-8859-1 (venu de --name
    # ou de --nature) detruisait le dictionnaire avant que l'encodage ne leve -- et le .bak
    # cree juste avant laissait croire qu'une ecriture avait eu lieu.
    try:
        donnees = encoder_ou_refuser("\r\n".join(lines), ENCODING, os.path.basename(path))
    except EncodageImpossible as e:
        fail("Erreur: %s" % e, code=1)
    sauvegarde, remplacee = None, False
    if backup and os.path.exists(path):
        try:
            sauvegarde, remplacee = sauvegarder(path)
        except SauvegardeImpossible as e:
            print("Erreur: %s" % e, file=sys.stderr)
            sys.exit(1)
    try:
        ecrire_octets(path, donnees)
    except OSError as e:
        fail("Erreur: ecriture impossible (%s) -- le fichier est INTACT." % e, code=1)
    return sauvegarde, remplacee


def dry_run_non_relu():
    """Le bloc `verification` quand rien n'a ete ecrit : il n'y a rien a relire.

    Ecrit en clair plutot que laisse vide : un champ absent se lit comme un oubli,
    et un `verification` qui ressemblerait au cas nominal ferait croire a un controle
    qui n'a pas eu lieu.
    """
    return {
        "effectuee": False,
        "raison": "--dry-run : rien n'a ete ecrit, il n'y a donc rien a relire",
        "encodage": None,
        "fins_de_ligne": None,
        "modification_presente": None,
        "taille_relue": None,
        "nature_relue": None,
        "taille_reservee": None,
        "non_mesure": [],
        "ecarts": [],
    }


def relire_effet(path, table, champ, attendu, taille_attendue=None,
                 nature_attendue=None):
    """Relit le .dhsd ECRIT et confronte ce qu'il porte a l'effet annonce.

    `attendu` vaut "present" (le champ doit s'y trouver) ou "absent" (il ne doit
    plus s'y trouver). `taille_attendue` et `nature_attendue` ne sont confrontees
    que lorsque l'action les a effectivement ecrites -- confronter ce qu'on n'a pas
    ecrit produirait un faux ecart.

    Quand le champ doit etre present, la relecture confronte aussi la PLACE que la
    table lui reserve (ecart de position jusqu'au champ suivant) a la taille de sa
    Nature relue : c'est l'incoherence qu'un ajout sur un champ deja declare avec une
    autre Nature produisait, et que la relecture certifiait. Ce qui ne peut pas etre
    confronte (Nature relue absente ou inconnue du convertisseur, taille du dernier
    champ sans `Taille=`) va dans `non_mesure` : jamais compte comme verifie.

    Rend le bloc `verification` : les mesures prises sur le fichier, et la liste des
    ecarts. Liste vide = l'effet annonce est celui qu'on relit.
    """
    releve = {
        "effectuee": True,
        "raison": None,
        "encodage": None,
        "fins_de_ligne": None,
        "modification_presente": False,
        "taille_relue": None,
        "nature_relue": None,
        "taille_reservee": None,
        "non_mesure": [],
        "ecarts": [],
    }
    ecarts = releve["ecarts"]

    if not os.path.isfile(path):
        ecarts.append("le fichier annonce ecrit est absent du disque : %s" % path)
        return releve

    with open(path, "rb") as f:
        raw = f.read()

    # ISO-8859-1 decode N'IMPORTE QUELLE suite d'octets : un decodage qui reussit ne
    # prouve donc rien, il ne peut pas echouer. Ce qui se mesure, c'est la PRESENCE de
    # sequences multi-octets UTF-8 -- le seul encodage qui se confond avec le notre et
    # celui qui produit du mojibake dans l'IDE Divalto (`mesurer_encodage`).
    releve["encodage"], residus = mesurer_encodage(raw)
    if releve["encodage"] not in ("us-ascii", ENCODING):
        ecarts.append("le .dhsd relu porte des sequences multi-octets UTF-8 (encodage "
                      "mesure : %s%s) la ou DIVA attend de l'%s."
                      % (releve["encodage"],
                         ", %d sequence(s)" % residus if residus else "", ENCODING))

    releve["fins_de_ligne"], nb_lf, nb_crlf, nb_cr_seul = mesurer_fins_de_ligne(raw)
    if releve["fins_de_ligne"] != "CRLF":
        ecarts.append("les fins de ligne relues ne sont pas toutes CRLF (mesure : %s -- "
                      "%d LF dont %d en CRLF, %d CR seuls)."
                      % (releve["fins_de_ligne"], nb_lf, nb_crlf, nb_cr_seul))

    relues = raw.decode(ENCODING).replace("\r\n", "\n").split("\n")

    rng = find_table_range(relues, table)
    if rng is None:
        ecarts.append("la table '%s' est introuvable dans le fichier relu." % table)
        return releve
    t_start, c_start, c_end, _ = rng
    if c_start is None:
        ecarts.append("la table '%s' n'a plus de zone [CHAMPS] dans le fichier relu." % table)
        return releve

    champs_relus = parse_table_fields(relues, c_start, c_end)
    noms = [f["name"] for f in champs_relus]
    present = champ in noms
    releve["modification_presente"] = present if attendu == "present" else not present
    if attendu == "present" and not present:
        ecarts.append("le champ '%s' est absent de la table '%s' dans le fichier relu."
                      % (champ, table))
    elif attendu == "absent" and present:
        ecarts.append("le champ '%s' figure TOUJOURS dans la table '%s' du fichier relu."
                      % (champ, table))

    releve["taille_relue"] = get_taille(relues, t_start, c_start)[0]
    if taille_attendue is not None and releve["taille_relue"] != taille_attendue:
        ecarts.append("la Taille relue de la table '%s' vaut %s, l'ecriture annoncait %s."
                      % (table, releve["taille_relue"], taille_attendue))

    if attendu == "present" and present:
        releve["nature_relue"] = parse_champ_declarations(relues).get(champ)
        annotate_sizes(champs_relus, releve["taille_relue"], table)
        releve["taille_reservee"] = next(f["_actual"] for f in champs_relus
                                         if f["name"] == champ)
        info = (nature_to_size(releve["nature_relue"])
                if releve["nature_relue"] is not None else None)
        if champ == "Filler" or is_u_field(champ, table):
            releve["non_mesure"].append(
                "la place du champ '%s' est implicite (Filler ou U-field) : elle n'a pas "
                "ete confrontee a une Nature." % champ)
        elif releve["taille_reservee"] is None:
            releve["non_mesure"].append(
                "la place reservee au champ '%s' ne se mesure pas (dernier champ d'une "
                "table sans Taille=) : elle n'a pas ete confrontee a sa Nature." % champ)
        elif info is None:
            releve["non_mesure"].append(
                "la Nature relue du champ '%s' (%s) ne donne pas de taille : la place "
                "reservee (%s octets) n'a pas ete confrontee."
                % (champ, releve["nature_relue"], releve["taille_reservee"]))
        elif releve["taille_reservee"] != info["size"]:
            ecarts.append("la table '%s' reserve %s octets au champ '%s', sa Nature relue "
                          "(%s) en demande %s : la table et la declaration ne disent plus "
                          "la meme taille."
                          % (table, releve["taille_reservee"], champ,
                             releve["nature_relue"], info["size"]))

    if nature_attendue is not None and not meme_nature(releve["nature_relue"],
                                                        nature_attendue):
        ecarts.append("la Nature relue du champ '%s' vaut %s, l'ecriture annoncait %s."
                      % (champ, releve["nature_relue"], nature_attendue))

    return releve


def rendre_verdict(output):
    """Ecrit le rapport JSON, puis sort en 3 si la relecture a produit des ecarts.

    Le constat doit arriver jusqu'a l'appelant : le JSON porte le detail, stderr
    porte le motif en clair, et le code de sortie porte le verdict.
    """
    json.dump(output, sys.stdout, indent=2, ensure_ascii=False)
    print()
    ecarts = output.get("verification", {}).get("ecarts") or []
    if ecarts:
        print("Erreur: le fichier ecrit ne porte pas l'effet annonce :", file=sys.stderr)
        for e in ecarts:
            print("  - %s" % e, file=sys.stderr)
        print("  La sauvegarde d'avant modification est a cote du .dhsd : %s."
              % (output.get("backup") or "aucune (--no-backup)"),
              file=sys.stderr)
        sys.exit(3)


def get_field_size(name, champ_natures, table_name=None):
    """Renvoie la taille d'un champ a partir de son nom et des natures declarees.

    Pour le U-field (zone libre utilisateur) : renvoie 0. Sa taille reelle est
    implicite (absorbee par la Taille totale de la table) et ne contribue pas au
    cumul des positions car c'est toujours le dernier champ.
    """
    if name in STANDARD_SIZES:
        return STANDARD_SIZES[name]
    if is_u_field(name, table_name):
        return 0
    if name in champ_natures:
        info = nature_to_size(champ_natures[name])
        return info["size"] if info else None
    return None


def parse_champ_declarations(lines):
    """Parse toutes les declarations [CHAMP] et renvoie {nom: nature}.

    Supporte deux formats :
    - Format multiligne (reel ERP) :
        [CHAMP]
        Version=...
        Nom=FieldName,description,1
        Gel=3
        Nature=X
        Flags=...
    - Format inline (historique de ce script) :
        [CHAMP]
        Nom=FieldName,"Nature",Description

    Si les deux conventions coexistent dans un bloc, Nature= (multiligne) prime.
    """
    natures = {}
    i = 0
    while i < len(lines):
        if lines[i].strip() == "[CHAMP]":
            name = None
            nature = None
            j = i + 1
            while j < len(lines):
                s = lines[j].strip()
                if s.startswith("["):
                    break
                if s.startswith("Nom="):
                    rest = s[4:]
                    parts = rest.split(",", 1)
                    name = parts[0]
                    if len(parts) > 1 and parts[1].startswith('"'):
                        try:
                            end_quote = parts[1].index('"', 1)
                            nature = parts[1][1:end_quote]
                        except ValueError:
                            pass
                elif s.startswith("Nature="):
                    nature = s[7:].strip()
                j += 1
            if name and nature is not None:
                natures[name] = nature
            i = j
        else:
            i += 1
    return natures


def find_table_range(lines, table_name):
    """Trouve la plage de lignes d'un bloc [TABLE] pour la table donnee.

    Returns:
        (table_start, champs_start, champs_end, table_end) ou None
        champs_start = ligne apres [CHAMPS], champs_end = ligne de [/CHAMPS]
        Pour une table SANS zone [CHAMPS] : (table_start, None, None, ligne du bloc suivant).
    """
    i = 0
    while i < len(lines):
        if lines[i].strip() == "[TABLE]":
            table_start = i
            j = i + 1
            # Chercher Nom=
            while j < len(lines):
                s = lines[j].strip()
                if s.startswith("Nom="):
                    parts = s[4:].split(",")
                    if parts[0] == table_name:
                        # Table trouvee, chercher [CHAMPS] et [/CHAMPS]
                        champs_start = None
                        champs_end = None
                        k = j + 1
                        while k < len(lines):
                            sk = lines[k].strip()
                            if sk == "[CHAMPS]":
                                champs_start = k + 1
                            elif sk == "[/CHAMPS]":
                                champs_end = k
                                return (table_start, champs_start, champs_end, k)
                            elif champs_start is None and sk.startswith("["):
                                # Le bloc suivant commence avant tout [CHAMPS] : la table n'en
                                # a pas. Mesure sur les 27 dictionnaires du standard : apres
                                # [TABLE], la premiere ligne entre crochets est [CHAMPS] pour
                                # 3 408 tables et la table SUIVANTE pour 3. Sans cet arret, la
                                # table prenait le [CHAMPS] de sa voisine -- et add-field y
                                # ecrivait.
                                return (table_start, None, None, k)
                            k += 1
                    break
                if s.startswith("[") and s != "[TABLE]":
                    break
                j += 1
            i = j
        else:
            i += 1
    return None


def parse_table_fields(lines, champs_start, champs_end):
    """Parse les lignes Nom= de [CHAMPS] et renvoie la liste de champs."""
    fields = []
    for i in range(champs_start, champs_end):
        s = lines[i].strip()
        if s.startswith("Nom="):
            parts = s[4:].split(",")
            if len(parts) >= 8:
                fields.append({
                    "name": parts[0],
                    "position": int(parts[1]),
                    "col2": parts[2],
                    "col3": parts[3],
                    "col4": parts[4],
                    "repetition": int(parts[5]),
                    "col6": parts[6],
                    "gel": int(parts[7]),
                    "line_index": i,
                })
    return fields


def parse_structure_champs(lines, champs_start, champs_end):
    """Les elements de [CHAMPS] qui ne sont PAS des lignes de champ : (blocs, membres).

    Deux constructions, mesurees sur les 27 dictionnaires du standard X.13 :
    - `TableInsere=<table>,<position>,<longueur>,0,<gel>` : une fenetre d'octets qui embarque
      tout l'enregistrement d'une autre table (635 directives, dont 598 tables qui COMMENCENT
      par une fenetre en position 1) ;
    - `[UNION]` / `TailleUnion=<position>,<longueur>,...` / membres / `[/UNION]` : des champs
      superposes, dont les positions sont RELATIVES au debut de l'union (10 blocs).
    Dans les deux cas l'element suivant commence a `position + longueur` (0 exception).

    `blocs` : [{genre, nom, position, longueur, line_index, membres}] ; `membres` : indices des
    lignes Nom= internes a une union, a exclure de la disposition de premier niveau.
    """
    blocs, membres, union = [], set(), None
    for i in range(champs_start, champs_end):
        s = lines[i].strip()
        if s.upper() == "[UNION]":
            if union is not None:
                # Une union DANS une union : l'externe etait simplement remplacee, sa place
                # perdue, et les tailles sortaient fausses en silence. Cette forme n'existe
                # pas dans le standard X.13 -- on la signale au lieu de la deviner.
                union["imbriquee"] = True
                blocs.append(union)
            union = {"genre": "union", "nom": None, "position": None, "longueur": None,
                     "line_index": i, "membres": []}
        elif s.upper() == "[/UNION]":
            if union is not None:
                blocs.append(union)
            union = None
        elif union is not None and s.lower().startswith("tailleunion="):
            v = s.split("=", 1)[1].split(",")
            union["position"], union["longueur"] = int(v[0]), int(v[1])
        elif s.lower().startswith("tableinsere="):
            v = s.split("=", 1)[1].split(",")
            blocs.append({"genre": "table_inseree", "nom": v[0].strip(),
                          "position": int(v[1]), "longueur": int(v[2]),
                          "line_index": i, "membres": []})
        elif union is not None and s.startswith("Nom="):
            membres.add(i)
            union["membres"].append(i)
    if union is not None:           # [UNION] jamais fermee : dite, pas devinee
        union["non_fermee"] = True
        blocs.append(union)
    return blocs, membres


def hotes_qui_embarquent(lines, table):
    """Les tables dont une fenetre `TableInsere=` embarque `table`, avec la longueur figee.

    L'inverse du cas traite par `refuser_structure_non_geree` : ici la table visee n'a rien
    de special, c'est une AUTRE qui l'a figee dans une fenetre de N octets.
    """
    vus = []
    for i, ligne in enumerate(lines):
        s = ligne.strip()
        if not s.lower().startswith("tableinsere="):
            continue
        v = s.split("=", 1)[1].split(",")
        if v[0].strip().lower() != table.lower():
            continue
        # Remonter au [TABLE] qui porte cette fenetre.
        hote = None
        for j in range(i, -1, -1):
            if lines[j].strip() == "[TABLE]":
                for suite in lines[j + 1:i]:
                    if suite.strip().startswith("Nom="):
                        hote = suite.strip()[4:].split(",")[0]
                        break
                break
        vus.append((hote or "table inconnue", v[2].strip() if len(v) > 2 else "?"))
    return vus


def refuser_ecriture_dans_table_embarquee(lines, table):
    """Refuse d'ecrire dans une table qu'une AUTRE embarque -- fichier intact, exit 1.

    Une fenetre `TableInsere=<table>,<position>,<longueur>` fige la longueur de la table
    embarquee chez son hote. Ecrire dans la table embarquee change sa `Taille=` (mesure :
    30 -> 34 quand son Filler ne peut pas absorber l'ajout) sans que la fenetre bouge :
    l'hote devient silencieusement faux, et le rapport rendait `success: true`. Le standard
    X.13 compte 331 tables embarquees, dont 30 sans Filler pour amortir.
    """
    hotes = hotes_qui_embarquent(lines, table)
    if hotes:
        detail = ", ".join("%s (fenetre de %s octets)" % (h, n) for h, n in hotes)
        fail(f"La table '{table}' est EMBARQUEE par {len(hotes)} autre(s) table(s) via une "
             f"directive TableInsere= : {detail}. Toute modification de ses champs peut "
             f"changer sa Taille=, alors que la longueur de la fenetre reste figee chez "
             f"l'hote -- qui devient faux sans qu'aucune erreur ne le dise. Modification "
             f"refusee, fichier intact. A traiter a la main (atelier), en ajustant la table "
             f"ET la fenetre de chaque hote.")


def refuser_structure_non_geree(lines, rng, table):
    """Refuse d'ECRIRE dans une table que ce script ne sait pas reecrire -- fichier intact.

    La reecriture de [CHAMPS] se fait a partir des seules lignes Nom= : mesure sur le code
    d'avant, add-field SUPPRIMAIT la ligne TableInsere= ou les lignes [UNION], et, sur une
    table sans [CHAMPS], ecrivait dans la table voisine -- chaque fois avec success: true.
    """
    if rng[1] is None:
        fail(f"La table '{table}' n'a pas de zone [CHAMPS] : ce script ne sait pas la creer. "
             f"Modification refusee, fichier intact.")
    blocs, _ = parse_structure_champs(lines, rng[1], rng[2])
    if blocs:
        n_ti = sum(1 for b in blocs if b["genre"] == "table_inseree")
        quoi = []
        if n_ti:
            quoi.append(f"{n_ti} fenetre(s) TableInsere=")
        if len(blocs) - n_ti:
            quoi.append(f"{len(blocs) - n_ti} bloc(s) [UNION]")
        fail(f"La table '{table}' porte {' et '.join(quoi)} : modify_dhsd_table.py ne sait pas "
             f"conserver ces lignes en reecrivant [CHAMPS] (il les supprimait) ni les compter "
             f"dans ses positions. Modification refusee, fichier intact. A faire a la main "
             f"(atelier), en gardant chaque bloc a sa position.")


def place_reservee(lines, table, champ, avec_rang=False):
    """La place (en octets) que `table` reserve a `champ`, ou None si elle ne se mesure pas.

    Lue sur la DISPOSITION, blocs compris (fenetres `TableInsere=`, `[UNION]`) : c'est la
    seule mesure qui dise si une autre Nature tiendrait a la place du champ. Avec
    `avec_rang`, rend `(place, dernier)` : la place du DERNIER champ va jusqu'a `Taille=` et
    inclut la place libre de fin d'enregistrement.
    """
    rng = find_table_range(lines, table)
    if rng is None or rng[1] is None:
        return (None, False) if avec_rang else None
    t_start, c_start, c_end, _ = rng
    blocs, membres = parse_structure_champs(lines, c_start, c_end)
    champs = [f for f in parse_table_fields(lines, c_start, c_end)
              if f["line_index"] not in membres]
    annotate_sizes(champs, get_taille(lines, t_start, c_start)[0], table, blocs)
    for rang, f in enumerate(champs):
        if f["name"] == champ:
            return (f["_actual"], rang == len(champs) - 1) if avec_rang else f["_actual"]
    return (None, False) if avec_rang else None


def tables_employant(lines, champ):
    """Les tables [TABLE] du dictionnaire dont la zone [CHAMPS] emploie `champ`."""
    noms = []
    for i, ligne in enumerate(lines):
        if ligne.strip() != "[TABLE]":
            continue
        for suite in lines[i + 1:]:
            s = suite.strip()
            if s.startswith("Nom="):
                noms.append(s[4:].split(",")[0])
                break
            if s.startswith("["):
                break
    employant = []
    for nom in noms:
        rng = find_table_range(lines, nom)
        if rng and rng[1] is not None and any(
                f["name"] == champ for f in parse_table_fields(lines, rng[1], rng[2])):
            employant.append(nom)
    return employant


def get_taille(lines, table_start, champs_start):
    """Extrait la Taille de la table."""
    for i in range(table_start, champs_start):
        s = lines[i].strip()
        if s.startswith("Taille="):
            parts = s[7:].split(",")
            return int(parts[0]), i
    return None, None


def find_indexes_for_table(lines, table_name, champ_natures):
    """Trouve les blocs [INDEX] lies a la table et renvoie leurs infos.

    Returns:
        list of {name, start, champs_start, champs_end, fields: [{name, line_index}]}
    """
    indexes = []
    i = 0
    while i < len(lines):
        if lines[i].strip() == "[INDEX]":
            idx_start = i
            idx_name = None
            linked_table = None
            j = i + 1
            while j < len(lines):
                s = lines[j].strip()
                if s.startswith("Nom="):
                    parts = s[4:].split(",")
                    idx_name = parts[0]
                elif s.startswith("Table="):
                    linked_table = s[6:].strip()
                elif s == "[CHAMPS]":
                    if linked_table == table_name:
                        champs_start = j + 1
                        champs_end = j
                        idx_fields = []
                        k = j + 1
                        while k < len(lines):
                            sk = lines[k].strip()
                            if sk == "[/CHAMPS]":
                                champs_end = k
                                break
                            if sk.startswith("Nom="):
                                pf = sk[4:].split(",")
                                idx_fields.append({
                                    "name": pf[0],
                                    "line_index": k,
                                })
                            k += 1
                        indexes.append({
                            "name": idx_name,
                            "start": idx_start,
                            "champs_start": champs_start,
                            "champs_end": champs_end,
                            "fields": idx_fields,
                        })
                    break
                elif s.startswith("[") and s not in ("[INDEX]", "[CHAMPS]"):
                    break
                j += 1
            i = j + 1
        else:
            i += 1
    return indexes


def _libelle_bloc(b):
    if b["genre"] == "table_inseree":
        return f"la fenetre TableInsere={b['nom']}"
    return "le bloc [UNION]"


def annotate_sizes(fields, taille, table_name=None, blocs=()):
    """Annote chaque champ avec sa taille REELLE (f['_actual']), deduite du
    LAYOUT du fichier -- source de verite, independante de toute hypothese de
    taille standard (correction #321 : ne plus se fier a STANDARD_SIZES).

    - Filler        -> repetition
    - U-field       -> 0 (dernier champ, absorbe l'espace restant ; neutre au cumul)
    - dernier element -> Taille - position + 1
    - sinon         -> position(element suivant) - position(champ courant)

    `blocs` : les fenetres TableInsere= et blocs [UNION] de la zone (parse_structure_champs).
    Ils OCCUPENT leur place : un champ qui les precede s'arrete a leur position, et c'est le
    premier element -- champ ou bloc -- qui doit etre en position 1. Sans eux, 598 tables
    legitimes du standard (fenetre en tete) etaient declarees incoherentes, et le champ qui
    precede une fenetre ou une union recevait une taille fausse.

    Retourne la liste des incoherences de layout detectees AVANT toute
    modification (1er element hors position 1, taille negative, bloc qui n'est pas suivi a
    position + longueur). Ces controles ne dependent PAS de tailles supposees -- ils lisent
    la realite du fichier.
    """
    errs = []
    elements = [("champ", f) for f in fields]
    if blocs:
        elements = sorted(elements + [("bloc", b) for b in blocs],
                          key=lambda e: e[1]["line_index"])
    n = len(elements)
    for i, (genre, e) in enumerate(elements):
        suivant = elements[i + 1][1] if i + 1 < n else None
        if genre == "bloc":
            if e["position"] is None or e["longueur"] is None:
                errs.append(f"Layout incoherent : {_libelle_bloc(e)} n'a pas de TailleUnion "
                            f"(position et longueur inconnues)")
                continue
            if e.get("non_fermee"):
                errs.append(f"Layout incoherent : {_libelle_bloc(e)} n'est jamais ferme "
                            f"([/UNION] absent)")
            if e.get("imbriquee"):
                errs.append(f"Layout incoherent : {_libelle_bloc(e)} en contient un autre "
                            f"(union imbriquee) -- forme non geree, et absente du standard")
            fin = e["position"] + e["longueur"]
            if suivant is not None and suivant.get("position") not in (None, fin):
                errs.append(f"Layout incoherent : {_libelle_bloc(e)} (positions "
                            f"{e['position']} a {fin - 1}) n'est pas suivie en position {fin} "
                            f": l'element suivant commence en {suivant['position']}")
            elif suivant is None and taille is not None and fin - 1 > taille:
                errs.append(f"Layout incoherent : {_libelle_bloc(e)} finit en {fin - 1}, "
                            f"au-dela de Taille={taille}")
            continue
        f = e
        if f["name"] == "Filler":
            f["_actual"] = f["repetition"]
            continue
        if is_u_field(f["name"], table_name):
            f["_actual"] = 0
            continue
        if suivant is not None and suivant.get("position") is not None:
            size = suivant["position"] - f["position"]
        elif suivant is None:
            size = (taille - f["position"] + 1) if taille is not None else None
        else:
            size = None                    # suivi d'une union sans TailleUnion : inconnu
        f["_actual"] = size
        if size is not None and size < 0:
            errs.append(
                f"Layout incoherent : taille negative deduite pour '{f['name']}' "
                f"(position {f['position']} > position du champ suivant)"
            )
    if elements and elements[0][1].get("position") not in (None, 1):
        genre, e = elements[0]
        if genre == "champ":
            errs.append(
                f"Layout incoherent : 1er champ '{e['name']}' en position "
                f"{e['position']} (attendu 1)"
            )
        else:
            errs.append(f"Layout incoherent : 1er element, {_libelle_bloc(e)}, en position "
                        f"{e['position']} (attendu 1)")
    return errs


def recalc_positions(fields, champ_natures=None, table_name=None):
    """Recalcule les positions sequentiellement a partir de la taille REELLE de
    chaque champ (f['_actual']), fixee par annotate_sizes pour les champs existants
    et depuis la Nature pour un champ ajoute/modifie.

    Correction #321 : on ne recalcule plus a partir de tailles standard SUPPOSEES
    (3/30/30...). Un champ 'Dos'/'UserCr' qui fait en realite 8/20 octets est traite
    a sa taille reelle -> plus de decalage silencieux des positions en aval.
    """
    pos = 1
    for f in fields:
        f["position"] = pos
        size = f.get("_actual")
        if size is None:
            fail(f"Taille inconnue pour le champ '{f['name']}' (layout non annote)")
        pos += size


def recalc_filler(fields, champ_natures, original_taille, table_name=None, u_original_pos=None):
    """Recalcule le Filler pour preserver l'invariant de la table.

    - Si un U-field est present : le Filler est ajuste pour preserver la position
      d'origine du U-field (zone libre utilisateur). La Taille totale reste
      inchangee (l'espace absorbe/libere est pris sur le Filler).
    - Sinon : le Filler est ajuste pour preserver la Taille totale.

    `u_original_pos` DOIT etre la position du U-field capturee **avant** tout
    `recalc_positions` : sinon l'ancrage se fait sur une position deja decalee, le
    Filler ne se contracte pas, et le contenu peut depasser `Taille` (table
    incoherente). Si None, on retombe sur la position courante (comportement
    historique, NON fiable des qu'un champ grossit de plus que le slack du U-field).

    Returns:
        (new_taille, filler_adjusted)
    """
    u_idx = None
    if table_name:
        for i, f in enumerate(fields):
            if is_u_field(f["name"], table_name):
                if u_original_pos is None:
                    u_original_pos = f["position"]
                u_idx = i
                break

    # Si U-field present : choisir le DERNIER Filler avant lui (celui qui absorbe).
    # Sinon : choisir le premier Filler (comportement par defaut).
    filler_idx = None
    if u_idx is not None:
        for i in range(u_idx - 1, -1, -1):
            if fields[i]["name"] == "Filler":
                filler_idx = i
                break
    else:
        for i, f in enumerate(fields):
            if f["name"] == "Filler":
                filler_idx = i
                break

    # Taille effective d'un champ : sa taille REELLE annotee (f['_actual']).
    # Le Filler suit sa repetition courante (peut etre ajustee ci-dessous).
    def _field_size(f):
        if f["name"] == "Filler":
            return f["repetition"]
        s = f.get("_actual")
        if s is None:
            fail(f"Taille inconnue pour le champ '{f['name']}' (layout non annote)")
        return s

    total_without_filler = sum(
        _field_size(f) for f in fields if f["name"] != "Filler"
    )

    if u_original_pos is not None and filler_idx is not None:
        # Tailles avant Filler (pour deduire sa repetition requise)
        sum_before_filler = sum(_field_size(f) for f in fields[:filler_idx])
        needed_filler = u_original_pos - sum_before_filler - 1
        if needed_filler < 0:
            fail(
                f"Trop de champs : somme avant Filler = {sum_before_filler}, "
                f"position U-field = {u_original_pos}. Filler serait negatif."
            )
        fields[filler_idx]["repetition"] = needed_filler
        fields[filler_idx]["_actual"] = needed_filler
        recalc_positions(fields, champ_natures, table_name)
        return original_taille, True

    if filler_idx is not None:
        needed_filler = original_taille - total_without_filler
        if needed_filler > 0:
            fields[filler_idx]["repetition"] = needed_filler
            fields[filler_idx]["_actual"] = needed_filler
            recalc_positions(fields, champ_natures, table_name)
            return original_taille, True
        fields.pop(filler_idx)
        recalc_positions(fields, champ_natures, table_name)
        new_taille = sum(_field_size(f) for f in fields)
        return new_taille, True

    # Pas de Filler
    new_taille = total_without_filler
    return new_taille, False


def rebuild_champs_lines(fields):
    """Reconstruit les lignes Nom= a partir de la liste de champs."""
    result = []
    for f in fields:
        result.append(
            f"Nom={f['name']},{f['position']},{f['col2']},"
            f"{f['col3']},{f['col4']},{f['repetition']},{f['col6']},{f['gel']}"
        )
    return result


def update_taille_line(lines, taille_line_idx, new_taille):
    """Met a jour la ligne Taille= avec la nouvelle valeur."""
    old = lines[taille_line_idx].strip()
    parts = old[7:].split(",")
    parts[0] = str(new_taille)
    if len(parts) >= 2:
        parts[1] = str(new_taille)
    lines[taille_line_idx] = "Taille=" + ",".join(parts)


def recalc_index_positions(lines, index_info, champ_natures, table_name=None, size_by_name=None):
    """Recalcule les positions cumulees dans un bloc [INDEX], en utilisant les
    tailles REELLES des champs de la table (size_by_name) quand disponibles
    (correction #321), avec repli sur la Nature."""
    size_by_name = size_by_name or {}
    cum_pos = 1
    for f in index_info["fields"]:
        size = size_by_name.get(f["name"])
        if size is None:
            size = get_field_size(f["name"], champ_natures, table_name)
        if size is None:
            fail(f"Impossible de calculer la taille du champ index '{f['name']}'")
        old_line = lines[f["line_index"]].strip()
        parts = old_line[4:].split(",")
        parts[1] = str(cum_pos)
        lines[f["line_index"]] = "Nom=" + ",".join(parts)
        cum_pos += size


def validate_positions(fields, champ_natures=None, table_name=None):
    """Valide DICT01/DICT02 : positions contigues sans trou ni chevauchement, en se
    basant sur les tailles REELLES annotees (f['_actual']).

    Le U-field (_actual=0) et le Filler (_actual=repetition) sont geres comme les
    autres champs via leur taille annotee.
    """
    errors = []
    expected = 1
    for f in fields:
        if f["position"] != expected:
            errors.append(f"Position du champ '{f['name']}' = {f['position']}, attendu {expected}")
        size = f.get("_actual")
        if size is not None:
            expected = f["position"] + size
    return errors


def insert_champ_declaration(lines, field_name, nature_str, description=None):
    """Insere un bloc [CHAMP] alphabetiquement parmi les existants.

    Genere le format multiligne utilise par les .dhsd ERP reels :
        [CHAMP]
        Version=1,{date},{user},{date},{user}
        Nom={field_name},{description},1
        Gel=3
        Nature={nature_str}
        Flags=n,1,n,n,n,n,n,n,n

    Returns:
        L'index d'insertion utilise.
    """
    now = datetime.now().strftime("%Y%m%d%H%M%S")
    user_padded = "CLAUDE".ljust(20)
    desc = description if description else field_name
    block = [
        "[CHAMP]",
        f"Version=1,{now},{user_padded},{now},{user_padded}",
        f"Nom={field_name},{desc},1",
        "Gel=3",
        f"Nature={nature_str}",
        "Flags=n,1,n,n,n,n,n,n,n",
    ]

    # Scanner tous les blocs [CHAMP] : pour chaque bloc, capturer
    # (name, start_line, end_line_exclusive). end_line_exclusive pointe sur
    # la ligne du bloc suivant (premier [...] rencontre apres [CHAMP]).
    champ_blocks = []
    i = 0
    n = len(lines)
    while i < n:
        if lines[i].strip() == "[CHAMP]":
            start = i
            name = None
            j = i + 1
            while j < n:
                s = lines[j].strip()
                if s.startswith("["):
                    break
                if name is None and s.startswith("Nom="):
                    rest = s[4:]
                    name = rest.split(",", 1)[0]
                j += 1
            if name:
                champ_blocks.append((name, start, j))
            i = j
        else:
            i += 1

    if not champ_blocks:
        for idx, l in enumerate(block):
            lines.insert(idx, l)
        return 0

    # Recherche de la position d'insertion alphabetique (case-insensitive)
    insert_at = None
    for name, start, _end in champ_blocks:
        if name.lower() > field_name.lower():
            insert_at = start
            break

    if insert_at is None:
        # Inserer apres la fin du dernier bloc
        insert_at = champ_blocks[-1][2]

    for idx, l in enumerate(block):
        lines.insert(insert_at + idx, l)
    return insert_at


def find_tableu_names(lines):
    """Retourne l'ensemble des noms de tables declarees en [TABLEU] (surcharge)."""
    names = set()
    i, n = 0, len(lines)
    while i < n:
        if lines[i].strip() == "[TABLEU]":
            j = i + 1
            while j < n:
                s = lines[j].strip()
                if s.startswith("["):
                    break
                if s.startswith("Nom="):
                    names.add(s[4:].split(",")[0])
                    break
                j += 1
            i = j
        else:
            i += 1
    return names


def surcharge_redirect_msg(table_name):
    """Message de redirection (#223) : la surcharge de dictionnaire n'est pas geree
    ici -- c'est le role de managing-diva-dictionaries / generate_surcharge_field.py."""
    return (
        f"'{table_name}' est declaree en [TABLEU] : ce dictionnaire est une SURCHARGE. "
        f"modify_dhsd_table.py ne gere que les tables standard [TABLE]. "
        f"Pour ajouter un champ en surcharge, utiliser le skill managing-diva-dictionaries "
        f"(generate_surcharge_field.py) : il ancre le champ dans le container U<Table> du "
        f"standard, calcule l'offset cumule et recopie les metadonnees [TABLEU]/[BASEU] "
        f"(regles DICT14/DICT15). Cf. managing-diva-dictionaries/reference/dhsd-surcharge-pattern.md."
    )


# -- Actions ----------------------------------------------------------------

def action_list_fields(args):
    lines = read_dhsd(args.dhsd)
    champ_natures = parse_champ_declarations(lines)
    rng = find_table_range(lines, args.table)
    if rng is None:
        if args.table in find_tableu_names(lines):
            fail(surcharge_redirect_msg(args.table), code=1)
        fail(f"Table '{args.table}' non trouvee dans {args.dhsd}", code=2)
    table_start, champs_start, champs_end, table_end = rng
    sans_champs = champs_start is None
    blocs, membres = ([], set()) if sans_champs else \
        parse_structure_champs(lines, champs_start, champs_end)
    # Les membres d'une union ont des positions RELATIVES a l'union : ils ne font pas partie
    # de la disposition de premier niveau (ils sont rendus avec leur union, plus bas).
    fields = [] if sans_champs else [
        f for f in parse_table_fields(lines, champs_start, champs_end)
        if f["line_index"] not in membres]
    taille, _ = get_taille(lines, table_start, table_end if sans_champs else champs_start)
    # Le constat d'incoherence de la disposition est GARDE, pas jete : une taille
    # inconnue ou negative invalide tout calcul de position en aval (#554). Il part dans
    # le rapport, et il fait echouer l'action.
    incoherences = annotate_sizes(fields, taille, args.table, blocs)
    indexes = find_indexes_for_table(lines, args.table, champ_natures)

    result_fields = []
    for f in fields:
        name = f["name"]
        # size = taille REELLE deduite du layout (#321), pas une taille supposee
        entry = {"name": name, "position": f["position"], "size": f["_actual"]}
        if name == "Filler":
            entry["nature"] = None
            entry["is_filler"] = True
        elif name in STANDARD_SIZES:
            entry["nature"] = champ_natures.get(name)
            entry["is_standard"] = True
            entry["assumed_size"] = STANDARD_SIZES[name]
            if f["_actual"] != STANDARD_SIZES[name]:
                entry["size_mismatch"] = True  # taille reelle != taille historique supposee
        elif is_u_field(name, args.table):
            # Taille implicite = Taille totale - position + 1
            entry["size"] = (taille - f["position"] + 1) if taille else None
            entry["nature"] = champ_natures.get(name)
            entry["is_u_field"] = True
            # Une taille NULLE OU NEGATIVE ici veut dire que le U-field commence au-dela de
            # la fin de l'enregistrement : la table est fausse. Elle passait en silence,
            # alors que la meme mesure sur un champ ordinaire est une incoherence.
            if entry["size"] is not None and entry["size"] <= 0:
                incoherences.append(
                    f"Layout incoherent : le U-field '{name}' commence en position "
                    f"{f['position']}, au-dela de la fin de l'enregistrement "
                    f"(Taille={taille}) : il ne reste {entry['size']} octet(s)")
        else:
            entry["nature"] = champ_natures.get(name)
            entry["is_standard"] = False
        if entry["size"] is None:
            incoherences.append(
                f"Taille inconnue pour le champ '{name}' : elle ne se deduit pas de la "
                f"disposition (dernier champ d'une table sans Taille=, ou champ suivi d'une "
                f"union sans TailleUnion)")
        result_fields.append(entry)

    result_indexes = []
    for idx in indexes:
        result_indexes.append({
            "name": idx["name"],
            "fields": [f["name"] for f in idx["fields"]],
        })

    fenetres, unions = [], []
    for b in blocs:
        if b["genre"] == "table_inseree":
            fenetres.append({"table": b["nom"], "position": b["position"],
                             "longueur": b["longueur"]})
            continue
        rendus = []
        for i in b["membres"]:
            m = parse_table_fields(lines, i, i + 1)
            if not m:
                continue
            m = m[0]
            nature = champ_natures.get(m["name"])
            info = nature_to_size(nature) if nature else None
            membre = {"name": m["name"], "position_relative": m["position"],
                      "position": (b["position"] + m["position"] - 1
                                   if b["position"] is not None else None),
                      "nature": nature, "size": info["size"] if info else None}
            if info is None:
                # Des membres se superposent : la place se lit sur TailleUnion, pas sur la
                # position du membre suivant. Une Nature non convertible (tableau `12,D2*4*13`
                # mesure dans le standard) laisse donc la taille du MEMBRE inconnue sans
                # fausser aucune position -- elle est dite, pas devinee.
                membre["size_non_mesuree"] = ("Nature %r non convertible par nature_to_size"
                                              % nature)
            rendus.append(membre)
        unions.append({"position": b["position"], "longueur": b["longueur"],
                       "membres": rendus})

    output = {
        "success": not incoherences,
        "table": args.table,
        "taille": taille,
        "fields": result_fields,
        "tables_inserees": fenetres,
        "unions": unions,
        "indexes": result_indexes,
        "incoherences": incoherences,
    }
    if sans_champs:
        output["sans_champs"] = True
    json.dump(output, sys.stdout, indent=2, ensure_ascii=False)
    print()
    if incoherences:
        print("Erreur: la disposition de la table '%s' ne donne pas toutes les tailles "
              "-- aucun calcul de position n'est fiable en aval :" % args.table,
              file=sys.stderr)
        for i in incoherences:
            print("  - %s" % i, file=sys.stderr)
        sys.exit(1)


def action_add_field(args):
    lines = read_dhsd(args.dhsd)
    champ_natures = parse_champ_declarations(lines)
    rng = find_table_range(lines, args.table)
    if rng is None:
        if args.table in find_tableu_names(lines):
            fail(surcharge_redirect_msg(args.table), code=1)
        fail(f"Table '{args.table}' non trouvee dans {args.dhsd}", code=2)
    refuser_structure_non_geree(lines, rng, args.table)
    refuser_ecriture_dans_table_embarquee(lines, args.table)
    table_start, champs_start, champs_end, table_end = rng
    fields = parse_table_fields(lines, champs_start, champs_end)
    taille_before, taille_line_idx = get_taille(lines, table_start, champs_start)

    # Tailles reelles depuis le layout (#321) + garde-fou : refuser une table deja
    # incoherente plutot que de la corrompre davantage.
    layout_errs = annotate_sizes(fields, taille_before, args.table)
    if layout_errs:
        fail("Table deja incoherente (layout) -- modification refusee :\n" + "\n".join(layout_errs))

    # Validation : champ pas deja present
    existing_names = [f["name"] for f in fields]
    if args.name in existing_names:
        fail(f"Le champ '{args.name}' existe deja dans la table '{args.table}'")

    # Resoudre nature -> taille
    info = nature_to_size(args.nature)
    if info is None:
        fail(f"Nature invalide : '{args.nature}'")
    new_size = info["size"]

    # Une declaration [CHAMP] est GLOBALE au dictionnaire : si le champ y est deja
    # declare, sa Nature vaut pour toutes les tables qui l'emploient, et ce passage ne la
    # reecrit pas. Reserver ici la taille d'une AUTRE Nature rendait la table et la
    # declaration incoherentes, et le rapport certifiait le tout. Refus, fichier intact.
    declaree = champ_natures.get(args.name)
    if declaree is not None and not meme_nature(declaree, args.nature):
        fail(f"Le champ '{args.name}' est deja declare dans ce dictionnaire avec "
             f"Nature={declaree} : --nature {args.nature} la contredit. Une declaration "
             f"[CHAMP] vaut pour toutes les tables qui emploient le champ, et add-field ne "
             f"la reecrit pas. Relancer avec --nature {declaree}, ou choisir un autre nom "
             f"de champ. Fichier intact.")

    # Point d'insertion
    u_field_name = f"U{args.table}"
    if args.after:
        after_idx = None
        for i, f in enumerate(fields):
            if f["name"] == args.after:
                after_idx = i
                break
        if after_idx is None:
            fail(f"Champ --after '{args.after}' non trouve dans la table", code=2)
        if fields[after_idx]["name"] == u_field_name:
            fail(f"Impossible d'inserer apres le U-field '{u_field_name}'")
        insert_idx = after_idx + 1
    else:
        # Avant UserCr par defaut
        insert_idx = None
        for i, f in enumerate(fields):
            if f["name"] == "UserCr":
                insert_idx = i
                break
        if insert_idx is None:
            # Avant Filler si pas de UserCr
            for i, f in enumerate(fields):
                if f["name"] == "Filler":
                    insert_idx = i
                    break
        if insert_idx is None:
            # Avant U-field
            for i, f in enumerate(fields):
                if f["name"] == u_field_name:
                    insert_idx = i
                    break
        if insert_idx is None:
            insert_idx = len(fields)

    # Creer l'entree du nouveau champ (taille reelle = taille Nature)
    new_field = {
        "name": args.name,
        "position": 0,
        "col2": "2",
        "col3": "N",
        "col4": "0",
        "repetition": 0,
        "col6": "N",
        "gel": 3,
        "_actual": new_size,
    }
    fields.insert(insert_idx, new_field)

    # Mettre a jour les natures connues
    champ_natures[args.name] = args.nature

    # Position d'origine du U-field (AVANT tout recalc) -> ancrage correct
    u_orig = next((f["position"] for f in fields if is_u_field(f["name"], args.table)), None)

    # Recalculer positions et Filler (U-field ancre si present)
    recalc_positions(fields, champ_natures, args.table)
    new_taille, filler_adjusted = recalc_filler(fields, champ_natures, taille_before, args.table, u_original_pos=u_orig)
    recalc_positions(fields, champ_natures, args.table)

    # Verifier [CHAMP]
    champ_created = False
    if args.name not in STANDARD_FIELDS and not is_u_field(args.name, args.table):
        existing_natures = parse_champ_declarations(lines)
        if args.name not in existing_natures:
            insert_champ_declaration(lines, args.name, args.nature)
            champ_created = True
            # Re-parser car les indices ont change
            rng = find_table_range(lines, args.table)
            table_start, champs_start, champs_end, table_end = rng
            taille_before_val, taille_line_idx = get_taille(lines, table_start, champs_start)

    # Reconstruire les lignes [CHAMPS]
    new_champs_lines = rebuild_champs_lines(fields)
    lines[champs_start:champs_end] = new_champs_lines
    champs_end = champs_start + len(new_champs_lines)

    # Mettre a jour Taille
    if taille_line_idx is not None:
        update_taille_line(lines, taille_line_idx, new_taille)

    # Validation DICT01/DICT02
    errs = validate_positions(fields, champ_natures, args.table)
    if errs:
        fail("Erreur de validation post-modification :\n" + "\n".join(errs))

    # Calculer champs decales
    fields_shifted = sum(1 for f in fields if f["position"] > fields[insert_idx]["position"])

    verification = dry_run_non_relu()
    sauvegarde = (None, False)
    if not args.dry_run:
        sauvegarde = write_dhsd(args.dhsd, lines, backup=not args.no_backup) or sauvegarde
        # La Nature est confrontee des qu'une declaration existe -- ecrite par ce passage,
        # ou preexistante : une Nature preexistante differente a ete refusee plus haut,
        # elle doit donc valoir celle demandee. Seul un champ standard sans declaration
        # n'a rien a confronter.
        verification = relire_effet(
            args.dhsd, args.table, args.name, "present",
            taille_attendue=new_taille if taille_line_idx is not None else None,
            nature_attendue=(args.nature if champ_created or declaree is not None
                             else None))

    output = {
        "success": args.dry_run or not verification["ecarts"],
        "action": "add-field",
        "field": args.name,
        "nature": args.nature,
        "size": new_size,
        "position": fields[insert_idx]["position"],
        "taille_before": taille_before,
        "taille_after": new_taille,
        "filler_adjusted": filler_adjusted,
        "champ_created": champ_created,
        "fields_shifted": fields_shifted,
        "dry_run": args.dry_run,
        "backup": sauvegarde[0],
        "backup_replaced": sauvegarde[1],
        "verification": verification,
    }
    rendre_verdict(output)


def action_modify_field(args):
    lines = read_dhsd(args.dhsd)
    champ_natures = parse_champ_declarations(lines)
    rng = find_table_range(lines, args.table)
    if rng is None:
        if args.table in find_tableu_names(lines):
            fail(surcharge_redirect_msg(args.table), code=1)
        fail(f"Table '{args.table}' non trouvee dans {args.dhsd}", code=2)
    refuser_structure_non_geree(lines, rng, args.table)
    refuser_ecriture_dans_table_embarquee(lines, args.table)
    table_start, champs_start, champs_end, table_end = rng
    fields = parse_table_fields(lines, champs_start, champs_end)
    taille_before, taille_line_idx = get_taille(lines, table_start, champs_start)

    # Trouver le champ
    target_idx = None
    for i, f in enumerate(fields):
        if f["name"] == args.name:
            target_idx = i
            break
    if target_idx is None:
        fail(f"Champ '{args.name}' non trouve dans la table '{args.table}'", code=2)

    # Validation : pas standard, pas Filler, pas U-field
    if args.name in STANDARD_FIELDS:
        fail(f"Le champ standard '{args.name}' ne peut pas etre modifie")
    if args.name == "Filler":
        fail("Le champ Filler ne peut pas etre modifie directement")
    if is_u_field(args.name, args.table):
        fail(f"Le U-field '{args.name}' ne peut pas etre modifie")

    # Resoudre ancienne et nouvelle nature
    old_nature = champ_natures.get(args.name)
    info_new = nature_to_size(args.new_nature)
    if info_new is None:
        fail(f"Nature invalide : '{args.new_nature}'")
    new_size = info_new["size"]

    # La Nature se change dans la declaration [CHAMP], qui est GLOBALE ; ce script ne
    # recalcule que la table --table. Une autre table qui emploie le champ devenait donc
    # incoherente (mesure : un DICT01 neuf), et le rapport certifiait le tout.
    # Mais le refus porte sur la TAILLE, pas sur le partage : a taille egale (`10` -> `10,0`,
    # `12,D2` -> `12,D3`), aucune position ne bouge nulle part, et le changement est
    # legitime -- le refuser etait une regression (HEAD le faisait correctement).
    # Dans l'autre table, les positions ne sont pas recalculees : une autre taille que la
    # place reservee la rend incoherente, agrandir comme retrecir. Le DERNIER champ fait
    # exception : sa place va jusqu'a `Taille=`, rien ne le suit, et seule une taille qui
    # depasse la fin de l'enregistrement la rend incoherente.
    incompatibles = []
    for t in tables_employant(lines, args.name):
        if t == args.table:
            continue
        place, dernier = place_reservee(lines, t, args.name, avec_rang=True)
        tient = place is not None and (new_size <= place if dernier else new_size == place)
        if not tient:
            incompatibles.append((t, place, dernier))
    if incompatibles:
        detail = ", ".join(
            "%s (%s)" % (t, "place non mesurable" if p is None else
                         "%d octets jusqu'a la fin de l'enregistrement" % p if d else
                         "%d octets reserves" % p)
            for t, p, d in incompatibles)
        fail(f"Le champ '{args.name}' est employe par {len(incompatibles)} autre(s) table(s) "
             f"que la nouvelle Nature '{args.new_nature}' ({new_size} octets) rendrait "
             f"incoherente(s) : {detail}. Sa declaration [CHAMP] vaut pour toutes les tables, et modify-field "
             f"ne recalcule que '{args.table}' : les autres deviendraient incoherentes. "
             f"Utiliser le skill managing-diva-dictionaries (modify_field_nature.py), qui "
             f"recalcule chaque table et chaque index qui emploient le champ. Fichier intact.")

    # Mettre a jour la declaration [CHAMP] (format multiligne ERP ou inline)
    i = 0
    champ_updated = False
    n = len(lines)
    while i < n:
        if lines[i].strip() == "[CHAMP]":
            j = i + 1
            block_name = None
            nom_line_idx = None
            nature_line_idx = None
            while j < n:
                s = lines[j].strip()
                if s.startswith("["):
                    break
                if s.startswith("Nom=") and nom_line_idx is None:
                    nom_line_idx = j
                    block_name = s[4:].split(",", 1)[0]
                elif s.startswith("Nature="):
                    nature_line_idx = j
                j += 1
            if block_name == args.name:
                if nature_line_idx is not None:
                    lines[nature_line_idx] = f"Nature={args.new_nature}"
                    champ_updated = True
                elif nom_line_idx is not None:
                    line = lines[nom_line_idx]
                    rest = line[4:]
                    parts = rest.split(",", 1)
                    if len(parts) > 1 and parts[1].startswith('"'):
                        try:
                            end_quote = parts[1].index('"', 1)
                            new_remainder = f'"{args.new_nature}"' + parts[1][end_quote + 1:]
                            lines[nom_line_idx] = f"Nom={parts[0]},{new_remainder}"
                            champ_updated = True
                        except ValueError:
                            pass
                break
            i = j
        else:
            i += 1

    if not champ_updated:
        fail(f"Declaration [CHAMP] pour '{args.name}' non trouvee", code=2)

    # Mettre a jour les natures
    champ_natures[args.name] = args.new_nature

    # Re-parser (les indices n'ont pas change pour [TABLE])
    rng = find_table_range(lines, args.table)
    table_start, champs_start, champs_end, table_end = rng
    fields = parse_table_fields(lines, champs_start, champs_end)
    taille_before, taille_line_idx = get_taille(lines, table_start, champs_start)

    # Tailles reelles depuis le layout (#321) ; le champ modifie prend la taille de
    # sa NOUVELLE Nature, les autres conservent leur taille reelle d'origine.
    layout_errs = annotate_sizes(fields, taille_before, args.table)
    if layout_errs:
        fail("Table deja incoherente (layout) -- modification refusee :\n" + "\n".join(layout_errs))
    # old_size se MESURE sur la disposition (place reservee avant modification), comme
    # les autres tailles depuis #321 : lue sur l'ancienne Nature, elle valait null des
    # que le convertisseur ne connaissait pas cette Nature. Repli sur la Nature seulement
    # si la disposition ne la donne pas (dernier champ d'une table sans Taille=).
    # Sur le DERNIER champ, l'ecart va jusqu'a `Taille=` et inclut la place libre de fin
    # d'enregistrement : il ne mesure pas le champ (c'est ce que dit nature-types.md, et
    # c'est pourquoi les 23 ecarts de la mesure par positions sont tous des derniers champs).
    # On prend donc la Nature pour le dernier champ, et la disposition pour les autres.
    old_size = None
    for rang, f in enumerate(fields):
        if f["name"] == args.name:
            if rang < len(fields) - 1:
                old_size = f["_actual"]
            f["_actual"] = new_size
            break
    if old_size is None and old_nature:
        old_size = get_field_size(args.name, {args.name: old_nature}, args.table)

    # Position d'origine du U-field (AVANT tout recalc) -> ancrage correct
    u_orig = next((f["position"] for f in fields if is_u_field(f["name"], args.table)), None)

    # Recalculer (U-field ancre si present)
    recalc_positions(fields, champ_natures, args.table)
    new_taille, filler_adjusted = recalc_filler(fields, champ_natures, taille_before, args.table, u_original_pos=u_orig)
    recalc_positions(fields, champ_natures, args.table)

    # Reconstruire [CHAMPS]
    new_champs_lines = rebuild_champs_lines(fields)
    lines[champs_start:champs_end] = new_champs_lines

    # Mettre a jour Taille
    if taille_line_idx is not None:
        update_taille_line(lines, taille_line_idx, new_taille)

    # Recalculer les index concernes (tailles reelles #321)
    size_by_name = {f["name"]: f["_actual"] for f in fields}
    indexes = find_indexes_for_table(lines, args.table, champ_natures)
    indexes_updated = []
    for idx in indexes:
        if any(f["name"] == args.name for f in idx["fields"]):
            recalc_index_positions(lines, idx, champ_natures, args.table, size_by_name)
            indexes_updated.append(idx["name"])

    # Validation
    errs = validate_positions(fields, champ_natures, args.table)
    if errs:
        fail("Erreur de validation post-modification :\n" + "\n".join(errs))

    verification = dry_run_non_relu()
    sauvegarde = (None, False)
    if not args.dry_run:
        sauvegarde = write_dhsd(args.dhsd, lines, backup=not args.no_backup) or sauvegarde
        verification = relire_effet(
            args.dhsd, args.table, args.name, "present",
            taille_attendue=new_taille if taille_line_idx is not None else None,
            nature_attendue=args.new_nature)

    output = {
        "success": args.dry_run or not verification["ecarts"],
        "action": "modify-field",
        "field": args.name,
        "old_nature": old_nature,
        "new_nature": args.new_nature,
        "old_size": old_size,
        "new_size": new_size,
        "taille_before": taille_before,
        "taille_after": new_taille,
        "filler_adjusted": filler_adjusted,
        "indexes_updated": indexes_updated,
        "dry_run": args.dry_run,
        "backup": sauvegarde[0],
        "backup_replaced": sauvegarde[1],
        "verification": verification,
    }
    rendre_verdict(output)


def action_remove_field(args):
    lines = read_dhsd(args.dhsd)
    champ_natures = parse_champ_declarations(lines)
    rng = find_table_range(lines, args.table)
    if rng is None:
        if args.table in find_tableu_names(lines):
            fail(surcharge_redirect_msg(args.table), code=1)
        fail(f"Table '{args.table}' non trouvee dans {args.dhsd}", code=2)
    refuser_structure_non_geree(lines, rng, args.table)
    refuser_ecriture_dans_table_embarquee(lines, args.table)
    table_start, champs_start, champs_end, table_end = rng
    fields = parse_table_fields(lines, champs_start, champs_end)
    taille_before, taille_line_idx = get_taille(lines, table_start, champs_start)

    # Trouver le champ
    target_idx = None
    for i, f in enumerate(fields):
        if f["name"] == args.name:
            target_idx = i
            break
    if target_idx is None:
        fail(f"Champ '{args.name}' non trouve dans la table '{args.table}'", code=2)

    # Validation : pas standard, pas U-field, pas Filler
    if args.name in STANDARD_FIELDS:
        fail(f"Le champ standard '{args.name}' ne peut pas etre supprime")
    if is_u_field(args.name, args.table):
        fail(f"Le U-field '{args.name}' ne peut pas etre supprime")
    if args.name == "Filler":
        fail("Le champ Filler ne peut pas etre supprime directement")

    # Tailles reelles depuis le layout (#321) AVANT suppression
    layout_errs = annotate_sizes(fields, taille_before, args.table)
    if layout_errs:
        fail("Table deja incoherente (layout) -- modification refusee :\n" + "\n".join(layout_errs))

    # Supprimer le champ
    removed = fields.pop(target_idx)

    # Position d'origine du U-field (AVANT tout recalc) -> ancrage correct
    u_orig = next((f["position"] for f in fields if is_u_field(f["name"], args.table)), None)

    # Recalculer (U-field ancre si present)
    recalc_positions(fields, champ_natures, args.table)
    new_taille, filler_adjusted = recalc_filler(fields, champ_natures, taille_before, args.table, u_original_pos=u_orig)
    recalc_positions(fields, champ_natures, args.table)

    # Reconstruire [CHAMPS]
    new_champs_lines = rebuild_champs_lines(fields)
    lines[champs_start:champs_end] = new_champs_lines

    # Mettre a jour Taille
    if taille_line_idx is not None:
        update_taille_line(lines, taille_line_idx, new_taille)

    # Traiter les index : retirer le champ et recalculer
    indexes = find_indexes_for_table(lines, args.table, champ_natures)
    indexes_updated = []
    for idx in indexes:
        removed_from_idx = False
        new_idx_fields = []
        for f in idx["fields"]:
            if f["name"] == args.name:
                lines[f["line_index"]] = ""
                removed_from_idx = True
            else:
                new_idx_fields.append(f)
        if removed_from_idx:
            idx["fields"] = new_idx_fields
            lines = [l for l in lines if l != "" or l.strip() != ""]
            size_by_name = {f["name"]: f["_actual"] for f in fields}
            indexes = find_indexes_for_table(lines, args.table, champ_natures)
            for idx2 in indexes:
                recalc_index_positions(lines, idx2, champ_natures, args.table, size_by_name)
                indexes_updated.append(idx2["name"])
            break

    # Validation
    errs = validate_positions(fields, champ_natures, args.table)
    if errs:
        fail("Erreur de validation post-modification :\n" + "\n".join(errs))

    verification = dry_run_non_relu()
    sauvegarde = (None, False)
    if not args.dry_run:
        sauvegarde = write_dhsd(args.dhsd, lines, backup=not args.no_backup) or sauvegarde
        verification = relire_effet(
            args.dhsd, args.table, args.name, "absent",
            taille_attendue=new_taille if taille_line_idx is not None else None)

    output = {
        "success": args.dry_run or not verification["ecarts"],
        "action": "remove-field",
        "field": args.name,
        "taille_before": taille_before,
        "taille_after": new_taille,
        "filler_adjusted": filler_adjusted,
        "indexes_updated": indexes_updated,
        "dry_run": args.dry_run,
        "backup": sauvegarde[0],
        "backup_replaced": sauvegarde[1],
        "verification": verification,
    }
    rendre_verdict(output)


# -- Main -------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Modifie les tables d'un dictionnaire DIVA (.dhsd)"
    )
    parser.add_argument("--action", required=True,
                        choices=["list-fields", "add-field", "modify-field", "remove-field"],
                        help="Action a effectuer")
    parser.add_argument("--dhsd", required=True,
                        help="Chemin vers le fichier .dhsd")
    parser.add_argument("--table", required=True,
                        help="Nom de la table cible")
    parser.add_argument("--name", default=None,
                        help="Nom du champ (requis pour add/modify/remove)")
    parser.add_argument("--nature", default=None,
                        help="Nature du champ (requis pour add-field)")
    parser.add_argument("--new-nature", default=None,
                        help="Nouvelle nature (requis pour modify-field)")
    parser.add_argument("--after", default=None,
                        help="Inserer apres ce champ (add-field)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Simuler sans ecrire")
    parser.add_argument("--no-backup", action="store_true",
                        help="Ne pas sauvegarder le .dhsd en <fichier>.devkit.bak avant modification")

    args = parser.parse_args()

    # Une Nature entouree d'espaces etait ecrite telle quelle (`Nature=4,0 `), puis
    # declaree en ecart par la relecture, qui lit la ligne sans ses espaces : exit 3 sur
    # un effet realise. On la lit donc sans ses espaces, une fois, a l'entree.
    if args.nature is not None:
        args.nature = args.nature.strip()
    if args.new_nature is not None:
        args.new_nature = args.new_nature.strip()

    if not os.path.exists(args.dhsd):
        fail(f"Fichier non trouve : {args.dhsd}", code=2)

    try:
        # Un etat prealable que l'ecriture ne corrigerait pas est refuse AVANT tout
        # effet, y compris en --dry-run : la simulation ne doit pas promettre une
        # ecriture que le vrai passage refuserait.
        if args.action in ("add-field", "modify-field", "remove-field"):
            refuser_etat_prealable(args.dhsd)
        if args.action == "list-fields":
            action_list_fields(args)
        elif args.action == "add-field":
            if not args.name or not args.nature:
                fail("--name et --nature sont requis pour add-field")
            action_add_field(args)
        elif args.action == "modify-field":
            if not args.name or not args.new_nature:
                fail("--name et --new-nature sont requis pour modify-field")
            action_modify_field(args)
        elif args.action == "remove-field":
            if not args.name:
                fail("--name est requis pour remove-field")
            action_remove_field(args)
    except SystemExit:
        raise
    except Exception as e:
        print(f"Erreur interne : {e}", file=sys.stderr)
        sys.exit(3)


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
