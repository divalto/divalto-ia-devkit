#!/usr/bin/env python3
"""Valide un fichier Module Check (.dhsp) selon les regles MCHK01-MCHK13.

Usage:
    py generating-objet-metier/scripts/validate_mchk.py --path fichier.dhsp
    py generating-objet-metier/scripts/validate_mchk.py --path fichier.dhsp --tokens tokens.json
    py generating-objet-metier/scripts/validate_mchk.py --path fichier.dhsp \
        --dhsd dictionnaire.dhsd --table <Table> --index <NomIndex> \
        [--search-dir <repertoire des fichiers de messages>] [--messages <XXferr.dhfi>]

Sortie JSON: {valid, errors, warnings, checks, non_verifie[, cle_primaire]}
  `non_verifie` dit ce qui n'a pas pu etre confronte (MCHK08 sans --dhsd, sans --index,
  table absente ; MCHK10 sans --dhsd ; MCHK11/MCHK12 sans fichier de messages) :
  `valid: true` ne certifie que ce qui a ete verifie. MCHK08 ne juge que sur l'index
  DESIGNE par --index : la cle primaire ne se devine pas.
Exit codes: 0 = valide (avertissements possibles), 1 = invalide (au moins une erreur), 2 = pas de verdict (erreur d'utilisation, fichier introuvable ou illisible)
"""

import argparse
import json
import os
import re
import sys


def _lignes(texte):
    """Lignes coupees sur LF (CRLF compris) seulement, comme l'outil de lecture et Grep les
    numerotent. str.splitlines() coupe aussi sur 0x85 -- une ellipse saisie sous Windows dans un
    commentaire --, 0x0B, 0x0C, 0x1C a 0x1E et un CR nu : la suite d'un commentaire passait pour
    du code, et les numeros de ligne qui suivent etaient decales (#746)."""
    lignes = texte.replace("\r\n", "\n").split("\n")
    if lignes and lignes[-1] == "":
        lignes.pop()
    return lignes


def read_file_content(path):
    """Lit le fichier en ISO-8859-1."""
    if os.path.exists(path) and not os.path.isfile(path):   # NUL, un tube : lu vide, juge invalide
        print(f"Pas un fichier : {path}", file=sys.stderr)
        sys.exit(2)
    try:
        with open(path, 'rb') as f:
            raw = f.read()
        return raw, raw.decode('iso-8859-1')
    except FileNotFoundError:
        print(f"Fichier non trouve : {path}", file=sys.stderr)
        sys.exit(2)
    except Exception as e:
        print(f"Erreur lecture : {e}", file=sys.stderr)
        sys.exit(2)


def check_m01(content, tokens=None):
    """MCHK01 — Init_Module avec Get_CheckObject_Data."""
    issues = []
    has_init_module = bool(re.search(r'(?i)\bfunction\s+int\s+Init_Module\b', content))
    if not has_init_module:
        issues.append({
            "rule": "MCHK01",
            "severity": "error",
            "message": "Init_Module absent du fichier",
        })
        return issues

    has_get_checkobject = bool(re.search(r'(?i)Get_CheckObject_Data\s*\(', content))
    if not has_get_checkobject:
        issues.append({
            "rule": "MCHK01",
            "severity": "error",
            "message": "Init_Module ne contient pas d'appel a Get_CheckObject_Data",
        })

    return issues


def check_m02(content, tokens=None):
    """MCHK02 — Record INIT initialise dans Init_Module."""
    issues = []
    has_init_call = bool(re.search(r'(?i)Initialize_\w+_New\s*\(\s*\w+_INIT\s*\)', content))
    if not has_init_call:
        issues.append({
            "rule": "MCHK02",
            "severity": "error",
            "message": "Record _INIT non initialise dans Init_Module (Initialize_*_New(*_INIT) absent)",
        })
    return issues


def check_m03(content, tokens=None):
    """MCHK03 — Stack/UnStack OutputMode dans PostFetch."""
    issues = []
    has_postfetch = bool(re.search(r'(?i)\b(function|procedure)\s+\w*\s*Initialize_\w+_PostFetch\b', content))
    if has_postfetch:
        has_stack = bool(re.search(r'(?i)A5_Stack_OutputMode', content))
        has_unstack = bool(re.search(r'(?i)A5_UnStack_OutputMode', content))
        if not has_stack or not has_unstack:
            issues.append({
                "rule": "MCHK03",
                "severity": "warning",
                "message": "PostFetch sans A5_Stack_OutputMode / A5_UnStack_OutputMode",
            })
    return issues


def check_m04(content, tokens=None):
    """MCHK04 — OverWrittenBy present."""
    issues = []
    # La directive sur une ligne de CODE (une directive en commentaire ne surcharge rien), avec ou
    # sans guillemets autour du module.
    has_overwrittenby = any(re.match(r'(?i)^\s*OverWrittenBy\b\s*\S', _sans_commentaire(ligne))
                            for ligne in _lignes(content))
    if not has_overwrittenby:
        issues.append({
            "rule": "MCHK04",
            "severity": "warning",
            "message": "OverWrittenBy absent du fichier mchk",
        })

    # Verification croisee avec tokens
    if tokens and has_overwrittenby:
        expected = tokens.get("overwrittenby_mchk", "")
        if expected:
            pattern = re.escape(expected)
            if not re.search(pattern, content, re.IGNORECASE):
                issues.append({
                    "rule": "MCHK04",
                    "severity": "warning",
                    "message": f"OverWrittenBy ne correspond pas au token attendu: {expected}",
                })

    return issues



def check_encoding(raw_bytes):
    """MCHK05 -- encodage ISO-8859-1 + CRLF.

    C'est ICI que MCHK05 est verifiee. Une `check_m05` homonyme a longtemps vecu
    juste au-dessus sans etre appelee -- et elle aurait leve une TypeError si on
    l'avait cablee. Retiree : le nom de la regle est desormais sur la fonction
    qui la porte.
    """
    issues = []

    # Verifier fins de ligne CRLF
    text = raw_bytes.decode('iso-8859-1')
    lines_lf_only = 0
    i = 0
    while i < len(raw_bytes):
        if raw_bytes[i:i+1] == b'\n' and (i == 0 or raw_bytes[i-1:i] != b'\r'):
            lines_lf_only += 1
        i += 1

    if lines_lf_only > 0:
        issues.append({
            "rule": "MCHK05",
            "severity": "error",
            "message": f"Fins de ligne LF detectees ({lines_lf_only} occurrences). Attendu: CRLF",
        })

    # Verifier pas de BOM UTF-8
    if raw_bytes[:3] == b'\xef\xbb\xbf':
        issues.append({
            "rule": "MCHK05",
            "severity": "error",
            "message": "BOM UTF-8 detecte. Le fichier doit etre en ISO-8859-1 sans BOM",
        })

    # Verifier encodage ISO-8859-1 (pas de sequences multi-octets UTF-8)
    try:
        raw_bytes.decode('ascii')
    except UnicodeDecodeError:
        # Contient des octets > 127 — verifier que ce n'est pas du UTF-8 valide avec multi-octets
        try:
            raw_bytes.decode('utf-8')
            # Si ca decode en UTF-8 et qu'il y a des octets > 127, c'est probablement du UTF-8
            has_high_bytes = any(b > 127 for b in raw_bytes)
            if has_high_bytes:
                # Verifier si c'est du UTF-8 multi-octets
                has_utf8_multibyte = bool(re.search(b'[\xc0-\xdf][\x80-\xbf]|[\xe0-\xef][\x80-\xbf]{2}', raw_bytes))
                if has_utf8_multibyte:
                    issues.append({
                        "rule": "MCHK05",
                        "severity": "error",
                        "message": "Fichier encode en UTF-8 avec caracteres multi-octets. Attendu: ISO-8859-1",
                    })
        except UnicodeDecodeError:
            pass  # Ni ASCII ni UTF-8 valide — probablement ISO-8859-1, OK

    return issues


def check_mandatory_functions(content, tokens=None):
    """Verifie la presence des fonctions obligatoires du pattern mchk."""
    issues = []

    # Fonctions obligatoires (categories: proprietes, champs, exposition, controle, init, pre/post, autorisations).
    # Get_{TABLE}_Lib n'en est pas : une entite sans libelle n'en a pas (587 des 1 264 objets metier
    # du standard la declarent).
    mandatory_patterns = [
        (r'(?i)\bGet_\w+_ChkData\b', "Get_{TABLE}_ChkData (proprietes)"),
        (r'(?i)\bGet_\w+_FieldProperties\b', "Get_{TABLE}_FieldProperties (proprietes)"),
        (r'(?i)\bGet_\w+_FieldNames_Min\b', "Get_{TABLE}_FieldNames_Min (champs)"),
        (r'(?i)\bGet_\w+_FieldNames_All\b', "Get_{TABLE}_FieldNames_All (champs)"),
        (r'(?i)\bGet_\w+_Record\b', "Get_{TABLE}_Record (exposition)"),
        (r'(?i)\bGet_\w+_Key\b', "Get_{TABLE}_Key (exposition)"),
        (r'(?i)\bGet_\w+_Reservation\b', "Get_{entity}_Reservation (exposition)"),
        (r'(?i)\bCheck_\w+_Key\b', "Check_{TABLE}_Key (controle)"),
        (r'(?i)\bCheck_\w+_FieldCod\b', "Check_{TABLE}_FieldCod (controle)"),
        (r'(?i)\bInitialize_\w+_New\b', "Initialize_{entity}_New (init)"),
        (r'(?i)\bInitialize_\w+_PostFetch\b', "Initialize_{entity}_PostFetch (init)"),
        (r'(?i)\bInitialize_\w+_Duplication\b', "Initialize_{entity}_Duplication (init)"),
        (r'(?i)\bAuthorize_\w+_Insert\b', "Authorize_{entity}_Insert (autorisations)"),
        (r'(?i)\bAuthorize_\w+_Update\b', "Authorize_{entity}_Update (autorisations)"),
        (r'(?i)\bAuthorize_\w+_Delete\b', "Authorize_{entity}_Delete (autorisations)"),
    ]

    # Chaque fonction se lit a sa DECLARATION : un nom cite en commentaire ou appele ne declare
    # rien (un modele abime par un renommage gardait ses noms dans les commentaires).
    declarees = " ".join(sorted(routines_declarees(content)))
    missing = []
    for pattern, name in mandatory_patterns:
        if not re.search(pattern, declarees):
            missing.append(name)

    # Les six procedures pre/post se lisent a leur DECLARATION, entite par entite : une
    # citation (commentaire, appel) ne declare rien, et la procedure d'une autre entite ne
    # vaut pas pour celle du fichier.
    entite, presentes = sextuor_declare(content)
    absentes = [p for p in SEXTUOR if p not in presentes]
    if absentes == ["PreDelete"]:
        issues.append({
            "rule": "MCHK13",
            "severity": NIVEAU_MCHK13,
            "message": ("Bloc pre/post de %s : 5/6 presentes, PreDelete absente. Le standard livre "
                        "cette variante (objet metier sans traitement avant suppression) ; a "
                        "confirmer si l'objet a un traitement a faire avant suppression." % entite),
        })
    elif absentes:
        quoi = ("aucune declaree" if not presentes else "%d/6 presentes pour %s, absente(s) : %s"
                % (len(presentes), entite, ", ".join(absentes)))
        missing.append("Initialize_{entity}_" + "/".join(absentes) + " (pre/post : %s)" % quoi)

    if missing:
        issues.append({
            "rule": "MCHK06",
            "severity": "error",
            "message": f"Fonctions obligatoires manquantes: {', '.join(missing)}",
        })

    return issues


DECL_ROUTINE = re.compile(r'(?i)^\s*(?:(?:public|private|protected|shared)\s+)*(?:procedure|function\s+\w+)\s+(\w+)')


def routines_declarees(content):
    """Noms des procedures et fonctions declarees dans le fichier (commentaires et chaines retires)."""
    return {m.group(1) for m in (DECL_ROUTINE.match(_code(ligne)) for ligne in _lignes(content)) if m}


# Le bloc pre/post : six procedures `Initialize_<entite>_<Pre|Post><Insert|Update|Delete>`.
SEXTUOR = ("PreInsert", "PreUpdate", "PreDelete", "PostInsert", "PostUpdate", "PostDelete")
DECL_SEXTUOR = re.compile(
    r'(?i)^\s*(?:public\s+|private\s+)?(?:procedure|function\s+\w+)\s+Initialize_(\w+?)_'
    r'(PreInsert|PreUpdate|PreDelete|PostInsert|PostUpdate|PostDelete)\b')
# Le niveau de MCHK13 tient dans cette constante (decision : avertissement).
NIVEAU_MCHK13 = "warning"


def sextuor_declare(content):
    """(entite, {procedures declarees}) pour l'entite qui en declare le plus, casse ignoree.
    Rend (None, set()) si le fichier n'en declare aucune."""
    par_entite, noms = {}, {}
    for ligne in _lignes(content):
        m = DECL_SEXTUOR.match(ligne)
        if m:
            cle = m.group(1).lower()
            noms.setdefault(cle, m.group(1))
            par_entite.setdefault(cle, set()).add(
                next(p for p in SEXTUOR if p.lower() == m.group(2).lower()))
    if not par_entite:
        return None, set()
    cle = max(par_entite, key=lambda k: len(par_entite[k]))
    return noms[cle], par_entite[cle]


def check_naming_coherence(content, tokens):
    """Verifie la coherence des noms avec les tokens."""
    issues = []
    if not tokens:
        return issues

    table_maj = tokens.get("TABLE_MAJUSCULE", "")
    nom_vue = tokens.get("NomVue", "")

    # Verifier que le nom de la table apparait dans les fonctions
    if table_maj:
        if not re.search(r'(?i)ChkData_' + re.escape(table_maj), content):
            issues.append({
                "rule": "MCHK07",
                "severity": "warning",
                "message": f"ChkData_{table_maj} non trouve dans le fichier",
            })

    # Verifier que RS_{NomVue} est declare
    if nom_vue:
        if not re.search(r'(?i)RS_' + re.escape(nom_vue), content):
            issues.append({
                "rule": "MCHK07",
                "severity": "warning",
                "message": f"RS_{nom_vue} non trouve dans le fichier",
            })

    return issues


# ---------------------------------------------------------------------------------------
# MCHK08 / MCHK09 -- la signature des fonctions d'acces par cle, confrontee a la cle
# ---------------------------------------------------------------------------------------
# Les quatre familles d'acces par cle. `Give_*` passe par
# `Load_*` et `Find_*_PK` par `SeekAndLoad_*` : un parametre fantome y est vu en amont
# de la chaine.
FAMILLES_CLE = re.compile(r'(?i)^(?:Seek|SeekAndLoad|Load|Res)_')

# Le niveau de MCHK09 tient dans cette constante, et nulle part ailleurs.
NIVEAU_MCHK09 = "warning"

EN_TETE = re.compile(
    r'(?i)^\s*(?:public\s+|private\s+)?(?:function|procedure)\s+(?:\w+\s+)?(\w+)\s*\(([^)]*)\)')
# Toute ligne d'en-tete, avec ou sans parentheses : c'est la que s'arrete la fonction
# courante. `Public function char Get_x_Record` n'a pas de parentheses ; ne pas s'y
# arreter faisait prendre son corps pour celui de la procedure qui la precede.
EN_TETE_LARGE = re.compile(r'(?i)^\s*(?:public\s+|private\s+)?(?:function|procedure)\b')
# `beginf`/`endf` pour une fonction, `beginp`/`endp` pour une procedure
DEBUT_CORPS = re.compile(r'(?i)^\s*begin[fp]\b')
FIN_CORPS = re.compile(r'(?i)^\s*end[fp]\b')
# `1 <nom> ><dictionnaire>.dhsd <Champ>` : variable typee sur un champ du dictionnaire
DECL_DICO = re.compile(r'(?i)^\s*1\s+(\w+)\s+>\s*[\w.]+\s+(\w+)')
# `<niveau> <nom> ...` : une declaration ; un niveau 2 ou plus est une SOUS-ZONE de la
# declaration de niveau inferieur qui la precede (elle en occupe une partie)
DECL_NIVEAU = re.compile(r'^\s*([1-9])\s+([A-Za-z_]\w*)\b')
# `Define <nom> = <texte>` : une macro, developpee textuellement
DEFINE = re.compile(r'(?i)^\s*define\s+([A-Za-z_]\w*)\s*=?\s*(.*)$')
CHAINE = re.compile(r"'[^']*'|\"[^\"]*\"")
# un identifiant qui n'est pas precede d'un point : `rec.x` est un CHAMP du record,
# pas le parametre `x`
IDENTIFIANT = re.compile(r'(?<![\w.])([A-Za-z_]\w*)')


def _code(ligne):
    """La partie CODE d'une ligne : chaines neutralisees, commentaire (`;`) retire."""
    return CHAINE.sub(lambda m: " " * len(m.group(0)), ligne).split(";", 1)[0]


def _recoller(lignes):
    """Recolle les lignes continuees par `\\` en fin de CODE.

    Un `\\` qui termine un COMMENTAIRE (un chemin, le plus souvent) ne continue rien :
    le comportement de XWin dans ce cas n'est pas mesure, et avaler la ligne suivante la
    faisait disparaitre de l'analyse -- un faux « jamais utilise ».
    """
    sortie, tampon = [], ""
    for l in lignes:
        coupe = l.rstrip()
        if coupe.endswith("\\") and _code(l).rstrip().endswith("\\"):
            tampon += coupe[:-1] + " "
            continue
        sortie.append(tampon + l)
        tampon = ""
    if tampon:
        sortie.append(tampon)
    return sortie


def lire_macros(lignes):
    """{nom_minuscule: identifiants de son texte} pour chaque macro `Define`."""
    macros = {}
    i = 0
    while i < len(lignes):
        m = DEFINE.match(lignes[i])
        if m:
            texte = m.group(2)
            if "[" in texte and "]" not in texte:     # macro entre crochets, sur plusieurs lignes
                j = i + 1
                while j < len(lignes) and "]" not in lignes[j]:
                    texte += " " + lignes[j]
                    j += 1
                if j < len(lignes):
                    texte += " " + lignes[j]
                i = j
            macros[m.group(1).lower()] = {t.lower() for t in IDENTIFIANT.findall(_code(texte))}
        i += 1
    return macros


def lire_fonctions_cle(content):
    """Les fonctions et procedures des quatre familles, et les macros du fichier.

    Rend ([{nom, params, dico, sous_zones, corps}], macros). `params` : noms de la
    signature (sans `&`) ; `dico` : {param_minuscule: champ} pour les parametres types
    sur un champ du dictionnaire ; `sous_zones` : {declaration: ses sous-zones (niveau 2
    et plus)} ; `corps` : lignes entre `beginf`/`beginp` et `endf`/`endp`. Une fonction
    sans corps n'est pas retenue (rien a confronter).
    """
    lignes = _recoller(_lignes(content))
    macros = lire_macros(lignes)
    fonctions = []
    i = 0
    while i < len(lignes):
        m = EN_TETE.match(lignes[i])
        if not m or not FAMILLES_CLE.match(m.group(1)):
            i += 1
            continue
        nom = m.group(1)
        params = [p.strip().lstrip("&").strip() for p in m.group(2).split(",")]
        params = [p for p in params if p]
        j = i + 1
        dico, sous_zones, pile = {}, {}, []
        while j < len(lignes) and not DEBUT_CORPS.match(lignes[j]) \
                and not EN_TETE_LARGE.match(lignes[j]):
            d = DECL_DICO.match(lignes[j])
            if d:
                dico[d.group(1).lower()] = d.group(2)
            n = DECL_NIVEAU.match(lignes[j])
            if n:
                niveau, decl = int(n.group(1)), n.group(2).lower()
                while pile and pile[-1][0] >= niveau:
                    pile.pop()
                for _niveau, parent in pile:
                    sous_zones.setdefault(parent, set()).add(decl)
                pile.append((niveau, decl))
            j += 1
        if j >= len(lignes) or not DEBUT_CORPS.match(lignes[j]):
            i = j
            continue
        k = j + 1
        while k < len(lignes) and not FIN_CORPS.match(lignes[k]) \
                and not EN_TETE_LARGE.match(lignes[k]):
            k += 1
        fonctions.append({"nom": nom, "params": params, "dico": dico,
                          "sous_zones": sous_zones, "corps": lignes[j + 1:k]})
        i = k + 1 if k < len(lignes) and FIN_CORPS.match(lignes[k]) else k
    return fonctions, macros


def identifiants_utilises(corps, macros=None):
    """Identifiants employes dans le corps : chaines et commentaires retires, champs de
    record (precedes d'un point) exclus, macros `Define` developpees. En minuscules :
    DIVA ignore la casse."""
    vus = set()
    for ligne in corps:
        vus.update(t.lower() for t in IDENTIFIANT.findall(_code(ligne)))
    macros = macros or {}
    a_developper, developpees = [t for t in vus if t in macros], set()
    while a_developper:
        nom = a_developper.pop()
        if nom in developpees:
            continue
        developpees.add(nom)
        for t in macros[nom]:
            if t not in vus:
                vus.add(t)
                if t in macros:
                    a_developper.append(t)
    return vus


def lire_cle_primaire(dhsd_path, table, index_designe=None):
    """Champs de la cle primaire de `table` dans un .dhsd : (index, champs, None) ou
    (None, None, raison). Rien n'est devine : l'index doit etre DESIGNE (`--index`).

    Les index de la table se lisent dans `[INDEXL]` (`Nom=<base>,<table>,<index>,0`) ;
    leur definition dans les blocs `[INDEX]` de meme nom (ou `Alias=`) et de meme base
    (`CLE=<base>,<lettre>,...`). Aucune convention ne designe la cle a la place de
    l'appelant : mesure sur les Module Check du standard, « la cle est l'index de lettre
    A » est fausse, et l'index seul d'une table n'est pas forcement celui de ses
    fonctions d'acces.
    """
    try:
        texte = open(dhsd_path, "rb").read().decode("iso-8859-1")
    except OSError as e:
        return None, None, "dictionnaire illisible (%s)" % e
    liens, blocs, bloc, dans_indexl, dans_champs = [], [], None, False, False
    for brute in texte.splitlines():
        s = brute.strip()
        su = s.upper()
        if su == "[INDEXL]":
            dans_indexl = True
            continue
        if su == "[/INDEXL]":
            dans_indexl = False
            continue
        if dans_indexl:
            m = re.match(r'(?i)^Nom\s*=\s*([^,]*),([^,]*),([^,]*)', s)
            if m:
                liens.append(tuple(x.strip() for x in m.groups()))
            continue
        if su == "[INDEX]":
            bloc, dans_champs = {"nom": None, "alias": None, "base": None,
                                 "lettre": None, "champs": []}, False
            continue
        if su == "[/INDEX]":
            if bloc is not None:
                blocs.append(bloc)
            bloc = None
            continue
        if bloc is None:
            continue
        if su == "[CHAMPS]":
            dans_champs = True
            continue
        if su == "[/CHAMPS]":
            dans_champs = False
            continue
        m = re.match(r'(?i)^Nom\s*=\s*([^,]*)', s)
        if m:
            if dans_champs:
                bloc["champs"].append(m.group(1).strip())
            elif bloc["nom"] is None:
                bloc["nom"] = m.group(1).strip()
            continue
        if dans_champs:
            continue
        m = re.match(r'(?i)^CLE\s*=\s*([^,]*),([^,]*)', s)
        if m:
            bloc["base"], bloc["lettre"] = m.group(1).strip(), m.group(2).strip()
            continue
        m = re.match(r'(?i)^Alias\s*=\s*(.*)$', s)
        if m:
            bloc["alias"] = m.group(1).strip()

    lies = [(b, i) for (b, t, i) in liens if t.lower() == table.lower()]
    if not lies:
        return None, None, ("la table %s n'a aucun index dans le [INDEXL] du dictionnaire "
                            "fourni" % table)
    candidats = []
    for base, index in lies:
        for b in blocs:
            noms = {(b["nom"] or "").lower(), (b["alias"] or "").lower()}
            if index.lower() in noms and (b["base"] or "").lower() == base.lower():
                candidats.append(dict(b, designation=index))
    if not candidats:
        return None, None, ("les index de %s cites dans [INDEXL] n'ont pas de bloc "
                            "[INDEX] correspondant" % table)
    liste = ", ".join(c["designation"] for c in candidats)
    if not index_designe:
        return None, None, (
            "l'index qui porte la cle primaire de %s n'est pas designe -- le donner avec "
            "--index (index de la table : %s). Il ne se devine pas : ni par la lettre A, "
            "ni parce qu'il est seul" % (table, liste))
    voulu = index_designe.lower()
    choisis = [c for c in candidats if voulu in (c["designation"].lower(),
                                                  (c["nom"] or "").lower(),
                                                  (c["alias"] or "").lower())]
    if len(choisis) != 1:
        return None, None, ("--index %s ne designe aucun index de %s (index : %s)"
                            % (index_designe, table, liste))
    return choisis[0]["designation"], choisis[0]["champs"], None


def check_signature_cle(content, cle=None):
    """MCHK09 (toujours) et MCHK08 (si la cle primaire est designee).

    `cle` = (index, champs) ou None.
    """
    issues = []
    fonctions, macros = lire_fonctions_cle(content)
    for f in fonctions:
        utilises = identifiants_utilises(f["corps"], macros)
        for p in f["params"]:
            employe = p.lower() in utilises or any(
                z in utilises for z in f["sous_zones"].get(p.lower(), ()))
            if not employe:
                issues.append({
                    "rule": "MCHK09",
                    "severity": NIVEAU_MCHK09,
                    "fonction": f["nom"],
                    "parametre": p,
                    "message": (
                        "%s declare le parametre '%s' et ne s'en sert jamais dans son corps "
                        "(une mention en commentaire, dans une chaine ou comme champ d'un "
                        "record n'est pas un usage ; un emploi par ses sous-zones ou a "
                        "travers une macro Define en est un) : la lecture l'ignore, alors "
                        "que les appelants le passent." % (f["nom"], p)),
                })
    if cle is None:
        return issues
    index, champs = cle
    dans_cle = {c.lower() for c in champs}
    hors = {}
    for f in fonctions:
        for p in f["params"]:
            champ = f["dico"].get(p.lower())
            if champ and champ.lower() not in dans_cle:
                hors.setdefault(champ, []).append(f["nom"])
    for champ, noms in hors.items():
        issues.append({
            "rule": "MCHK08",
            "severity": "warning",
            "champ": champ,
            "fonctions": noms,
            "message": (
                "Le champ '%s' est passe en parametre de %d fonction(s) d'acces par cle (%s), "
                "mais n'appartient pas a la cle primaire (%s : %s). Il est trimballe comme "
                "s'il en faisait partie -- et s'il entre dans une cle de cache, le cache est "
                "indexe sur un champ que la lecture ignore." % (
                    champ, len(noms), ", ".join(noms), index, " + ".join(champs))),
        })
    return issues


# ---------------------------------------------------------------------------------------
# MCHK10 -- le code enregistrement ecrit par le Module Check, confronte au CE= du dictionnaire
# ---------------------------------------------------------------------------------------
# Le code est stocke tel que le programme l'a pose : un code faux range l'enregistrement dans
# une autre table du meme fichier physique. Seul le champ que NOMME `CE=` est compare : une
# constante qui alimente `TabNo`, `CeNote`, `Ce2`... n'est pas le discriminant.
NIVEAU_MCHK10 = "warning"

# `[Public|Shared|Extern] Record [']dico.dhsd['] <Table> [<Instance>]` : sans instance, elle porte
# le nom de la table (1 753 declarations de cette forme dans les Module Check du standard).
_RE_RECORD = re.compile(
    r"""(?i)^\s*(?:shared\s+|public\s+|private\s+|extern\s+)*record\s+['"]?[\w.{} ]*?\.dhsd['"]?\s+(\w+)(?:\s+(\w+))?""")
_RE_CONST = re.compile(r"(?i)^\s*const\s+(\w+)\s*=\s*('[^']*'|\"[^\"]*\"|[^\s;]+)")
_RE_AFFECT = re.compile(r"(?i)^\s*(\w+)\.(\w+)\s*=\s*(.+?)\s*$")


def lire_ce(dhsd_path, table):
    """(champ, valeur, None) ou (None, None, raison) : la ligne `CE=` du bloc [TABLE] de `table`.
    Un bloc [TABLEU] (table standard surchargee) ne porte pas de `CE=` : il est alors dans le
    dictionnaire standard, qu'il faut donner a --dhsd."""
    try:
        texte = open(dhsd_path, "rb").read().decode("iso-8859-1")
    except OSError as e:
        return None, None, "dictionnaire illisible (%s)" % e
    bloc, nom, tableu = None, None, False
    for brute in texte.splitlines():
        s = brute.strip()
        su = s.upper()
        if su in ("[TABLE]", "[TABLEU]"):
            bloc, nom = su, None
            continue
        if bloc is None:
            continue
        if su.startswith("["):
            if nom and nom.lower() == table.lower():
                if bloc == "[TABLEU]":
                    tableu = True
                else:
                    return None, None, ("la table %s n'a pas de ligne CE= dans son bloc [TABLE] "
                                        "(table sans discriminant)" % table)
            bloc = None
            continue
        m = re.match(r"(?i)^Nom\s*=\s*([^,]*)", s)
        if m and nom is None:
            nom = m.group(1).strip()
            continue
        m = re.match(r"(?i)^CE\s*=\s*([^,]*),(.*)$", s)
        if m and nom and nom.lower() == table.lower() and bloc == "[TABLE]":
            champ, valeur = m.group(1).strip(), m.group(2).strip()
            if not valeur:
                return None, None, "la ligne CE= de %s ne porte pas de valeur" % table
            return champ, valeur, None
    if tableu:
        return None, None, ("%s n'est que surchargee ([TABLEU]) dans ce dictionnaire : son CE= "
                            "est dans le dictionnaire standard, a donner a --dhsd" % table)
    return None, None, "la table %s n'est pas declaree ([TABLE]) dans le dictionnaire fourni" % table


def _sans_commentaire(ligne):
    """La ligne sans son commentaire (`;` hors chaine), chaines CONSERVEES : la valeur
    affectee au discriminant est le plus souvent une chaine (`'5'`)."""
    m = re.match(r"^((?:[^;'\"]|'[^']*'|\"[^\"]*\")*)", ligne)
    return m.group(1) if m else ligne


def _sans_guillemets(v):
    v = v.strip()
    return v[1:-1] if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"" else v


def _meme_valeur(a, b):
    if a.isdigit() and b.isdigit():
        return int(a) == int(b)        # CeBin : 1 et 001 sont la meme valeur
    return a.upper() == b.upper()


def check_discriminant(content, table, ce_champ, ce_valeur):
    """MCHK10 : chaque affectation `<record de la table>.<champ CE=> = <valeur>` est confrontee
    a la valeur du dictionnaire ; un litteral ou une `Const` du module. Rend (issues, non_juges)."""
    lignes = _lignes(content)
    consts = {}
    for brute in lignes:
        m = _RE_CONST.match(brute)
        if m:
            consts[m.group(1).lower()] = (m.group(1), m.group(2))
    # Une instance designe la table de SA declaration : celle de la routine courante, sinon celle
    # du module. Un meme nom d'instance peut designer deux tables dans deux routines.
    issues, non_juges, globales, locales, dans_routine = [], [], {}, {}, False
    for no, brute in enumerate(lignes, 1):
        code = _sans_commentaire(brute)
        if EN_TETE_LARGE.match(code):
            dans_routine, locales = True, {}
        elif FIN_CORPS.match(code):
            dans_routine, locales = False, {}
            continue
        m = _RE_RECORD.match(code)
        if m:
            (locales if dans_routine else globales)[(m.group(2) or m.group(1)).lower()] = m.group(1).lower()
            continue
        for seg in code.split("|"):
            m = _RE_AFFECT.match(seg)
            if not m or m.group(2).lower() != ce_champ.lower():
                continue
            instance = m.group(1).lower()
            if locales.get(instance, globales.get(instance)) != table.lower():
                continue
            expr = m.group(3)
            const = consts.get(expr.lower())
            if const:
                valeur = _sans_guillemets(const[1])
            elif re.match(r"^('[^']*'|\"[^\"]*\"|\d+)$", expr):
                valeur = _sans_guillemets(expr)
            else:
                non_juges.append("ligne %d : %s.%s = %s" % (no, m.group(1), m.group(2), expr))
                continue
            if _meme_valeur(valeur, ce_valeur):
                continue
            origine = (" (constante %s)" % const[0]) if const else ""
            issues.append({
                "rule": "MCHK10",
                "severity": NIVEAU_MCHK10,
                "line": no,
                "champ": m.group(2),
                "valeur_ecrite": valeur,
                "valeur_dictionnaire": ce_valeur,
                "message": (
                    "Ligne %d : %s.%s recoit '%s'%s, mais le dictionnaire declare CE=%s,%s pour "
                    "la table %s. Le code est stocke tel que le programme l'a pose : "
                    "l'enregistrement irait dans une autre table du meme fichier -- valeur "
                    "heritee d'un modele ou d'une entite soeur ?" % (
                        no, m.group(1), m.group(2), valeur, origine, ce_champ, ce_valeur, table)),
            })
    return issues, non_juges


# ---------------------------------------------------------------------------------------
# MCHK11 / MCHK12 -- les numeros d'erreur, confrontes au fichier de messages
# ---------------------------------------------------------------------------------------
# Un fichier de messages est une paire ISAM : `XXferr.dhfd` porte les DONNEES (les libelles),
# `XXferr.dhfi` les CLES (`A` + numero cadre a droite sur 5). Un numero absent des cles ne se
# resout pas a l'execution, meme present en donnees : c'est le symptome d'un index non
# regenere. Lecture binaire seule, sans la DLL : sur les 13 fichiers de messages du standard
# X.13, elle rend exactement les numeros que rend la DLL.
# Niveau : avertissement (decision) -- le standard n'en a aucun.
NIVEAU_MCHK11 = "warning"
NIVEAU_MCHK12 = "warning"
APPEL_ERREUR = re.compile(r"(?i)\b([A-Za-z]\w*?)_GererErreurCheck\s*\(\s*([^,)]+?)\s*[,)]")
_DONNEE = re.compile(rb"\x00([\x06-\xce])(.)([ 0-9]{5})", re.S)
_CLE = re.compile(rb"A[ 0-9]{5}")


def lire_messages(dhfi):
    """(numeros en donnees, numeros en index) d'une paire XXferr, ou (None, None) si un membre
    manque. Le `.dhfd` se cherche a cote du `.dhfi`, casse ignoree."""
    rep, nom = os.path.split(dhfi)
    base = os.path.splitext(nom)[0].lower()
    dhfd = next((os.path.join(rep or ".", n) for n in os.listdir(rep or ".")
                 if n.lower() == base + ".dhfd"), None)
    if not dhfd or not os.path.isfile(dhfi):
        return None, None
    dd, ii = open(dhfd, "rb").read(), open(dhfi, "rb").read()
    donnees = {int(m.group(3)) for m in _DONNEE.finditer(dd) if m.group(3).strip().isdigit()} - {0}
    index = {int(c[1:]) for c in _CLE.findall(ii) if c[1:].strip().isdigit()} - {0}
    return donnees, index


def trouver_messages(prefixe, path, repertoires):
    """Le `.dhfi` du fichier de messages deduit du prefixe (`GT_` -> `gtferr.dhfi`) : a cote du
    fichier, puis dans `repertoires`. None si introuvable."""
    cible = prefixe.lower() + "ferr.dhfi"
    for rep in [os.path.dirname(os.path.abspath(path))] + list(repertoires):
        try:
            for n in os.listdir(rep):
                if n.lower() == cible:
                    return os.path.join(rep, n)
        except OSError:
            pass
    return None


def check_messages(content, path, repertoires=(), messages=None):
    """MCHK11 (numero appele absent du fichier de messages) et MCHK12 (numero en donnees absent
    de l'index, appele ou non). Le fichier se deduit du prefixe ; introuvable, `--messages` le
    donne ; sinon le constat va dans `non_verifie`. Rend (issues, non_verifie)."""
    appels, non_litteraux = {}, {}
    for no, brute in enumerate(_lignes(content), 1):
        for m in APPEL_ERREUR.finditer(_code(brute)):      # commentaire et chaines retires
            if m.group(2).isdigit():
                appels.setdefault(m.group(1).upper(), []).append((no, int(m.group(2))))
            else:
                non_litteraux[m.group(1).upper()] = non_litteraux.get(m.group(1).upper(), 0) + 1
    issues, non_verifie, lus = [], [], {}
    for prefixe, n in sorted(non_litteraux.items()):
        non_verifie.append("MCHK11 : %d appel(s) de %s_GererErreurCheck dont le numero n'est pas un "
                           "litteral (variable, expression) : non juge(s)." % (n, prefixe))
    cle = lambda chemin: os.path.normcase(os.path.abspath(chemin))   # un fichier, un seul controle
    if messages:                       # donne explicitement : sa paire est controlee (MCHK12)
        lus[cle(messages)] = lire_messages(messages)
    for prefixe, liste in sorted(appels.items()):
        dhfi = trouver_messages(prefixe, path, repertoires) or messages
        if not dhfi:
            non_verifie.append(
                "MCHK11 : non verifie -- fichier de messages de %s_GererErreurCheck introuvable "
                "(%sferr.dhfi, a cote du fichier ou dans --search-dir) : le donner avec --messages."
                % (prefixe, prefixe.lower()))
            continue
        if cle(dhfi) not in lus:
            lus[cle(dhfi)] = lire_messages(dhfi)
        donnees, index = lus[cle(dhfi)]
        if index is None:
            non_verifie.append("MCHK11 : non verifie -- %s : il faut les deux fichiers de la "
                               "paire (.dhfd et .dhfi)." % dhfi)
            continue
        for no, n in liste:
            if n in index:
                continue
            etat = ("present dans les donnees (.dhfd) mais absent de l'index (.dhfi) : index a "
                    "regenerer (xtools)" if n in donnees else "absent des deux fichiers : message jamais cree")
            issues.append({
                "rule": "MCHK11", "severity": NIVEAU_MCHK11, "line": no, "numero": n,
                "fichier": os.path.basename(dhfi),
                "message": "Ligne %d : %s_GererErreurCheck(%d) -- %s de %s ; le message ne "
                           "s'affichera pas a l'execution." % (no, prefixe, n, etat,
                                                                os.path.splitext(os.path.basename(dhfi))[0]),
            })
    for dhfi, (donnees, index) in sorted(lus.items()):
        if index is None:
            continue
        orphelins = sorted(donnees - index)
        if orphelins:
            issues.append({
                "rule": "MCHK12", "severity": NIVEAU_MCHK12, "fichier": os.path.basename(dhfi),
                "numeros": orphelins,
                "message": "%s : %d numero(s) present(s) dans les donnees et absent(s) de l'index "
                           "(%s) -- l'index n'a pas ete regenere apres l'ajout ; le regenerer "
                           "(xtools), et livrer les deux fichiers." % (
                               os.path.splitext(os.path.basename(dhfi))[0], len(orphelins),
                               ", ".join(str(n) for n in orphelins[:20])),
            })
    return issues, non_verifie


def main():
    parser = argparse.ArgumentParser(
        description="Valide un fichier Module Check (.dhsp) selon les regles MCHK01-MCHK13"
    )
    parser.add_argument("--path", required=True,
                        help="Chemin du fichier .dhsp a valider")
    parser.add_argument("--tokens", default=None,
                        help="Chemin vers un fichier JSON de tokens (optionnel, pour verifications croisees)")
    parser.add_argument("--dhsd", default=None,
                        help="Dictionnaire (.dhsd) qui declare la table : confronte les "
                             "parametres des fonctions d'acces par cle a sa cle primaire (MCHK08)")
    parser.add_argument("--table", default=None,
                        help="Nom de la table dans le dictionnaire (defaut : token "
                             "TABLE_MAJUSCULE de --tokens)")
    parser.add_argument("--index", default=None,
                        help="Nom de l'index qui porte la cle primaire (nom de [INDEXL], "
                             "nom du bloc [INDEX] ou son Alias=). Requis pour MCHK08 : "
                             "la cle ne se devine pas")
    parser.add_argument("--search-dir", action="append", default=[], metavar="REP",
                        help="Repertoire ou chercher les fichiers de messages <xx>ferr.dhfi/.dhfd "
                             "(MCHK11, MCHK12), apres celui du fichier -- repetable")
    parser.add_argument("--messages", default=None, metavar="XXferr.dhfi",
                        help="Fichier de messages a utiliser quand il ne se deduit pas du "
                             "prefixe de <X>_GererErreurCheck ; sa paire est aussi controlee (MCHK12)")

    args = parser.parse_args()

    # Lire le fichier
    raw_bytes, content = read_file_content(args.path)

    # Lire les tokens si fournis
    tokens = None
    if args.tokens:
        try:
            with open(args.tokens, "r", encoding="utf-8") as f:
                tokens = json.load(f)
        except (OSError, ValueError) as e:
            # Introuvable, repertoire, encodage, JSON invalide : pas de verdict.
            print(f"Erreur lecture tokens : {e}", file=sys.stderr)
            sys.exit(2)
        if not isinstance(tokens, dict):
            print("Erreur lecture tokens : un objet JSON est attendu", file=sys.stderr)
            sys.exit(2)
        # Les trois tokens lus ici sont du texte : un nombre levait une trace, en code 1.
        mal_types = [c for c in ("overwrittenby_mchk", "TABLE_MAJUSCULE", "NomVue")
                     if c in tokens and not isinstance(tokens[c], str)]
        if mal_types:
            print(f"Erreur lecture tokens : texte attendu pour {', '.join(mal_types)}",
                  file=sys.stderr)
            sys.exit(2)

    # Executer toutes les verifications
    all_issues = []
    all_issues.extend(check_m01(content, tokens))
    all_issues.extend(check_m02(content, tokens))
    all_issues.extend(check_m03(content, tokens))
    all_issues.extend(check_m04(content, tokens))
    all_issues.extend(check_encoding(raw_bytes))
    all_issues.extend(check_mandatory_functions(content, tokens))
    if tokens:
        all_issues.extend(check_naming_coherence(content, tokens))

    # MCHK08 / MCHK09 : la signature des fonctions d'acces par cle. Ce que le script n'a
    # pas pu confronter, il le DIT -- `valid: true` sans dictionnaire ne certifie pas la cle.
    non_verifie = []
    cle, cle_primaire = None, None
    table = args.table or (tokens or {}).get("TABLE_MAJUSCULE")
    if not args.dhsd:
        non_verifie.append(
            "MCHK08 (parametre type sur un champ hors cle primaire) : non verifie -- "
            "--dhsd absent, la signature n'a pas ete confrontee au dictionnaire.")
    elif not table:
        non_verifie.append(
            "MCHK08 : non verifie -- table inconnue (--table, ou --tokens avec "
            "TABLE_MAJUSCULE).")
    else:
        index, champs, raison = lire_cle_primaire(args.dhsd, table, args.index)
        if raison:
            non_verifie.append("MCHK08 : non verifie -- %s." % raison)
        else:
            cle = (index, champs)
            cle_primaire = {"table": table, "index": index, "champs": champs}
    all_issues.extend(check_signature_cle(content, cle))

    # MCHK10 : le code enregistrement ecrit, confronte au CE= du dictionnaire.
    if not args.dhsd:
        non_verifie.append("MCHK10 (code enregistrement confronte au CE= du dictionnaire) : non "
                           "verifie -- --dhsd absent.")
    elif not table:
        non_verifie.append("MCHK10 : non verifie -- table inconnue (--table).")
    else:
        ce_champ, ce_valeur, raison = lire_ce(args.dhsd, table)
        if raison:
            non_verifie.append("MCHK10 : non verifie -- %s." % raison)
        else:
            issues10, non_juges = check_discriminant(content, table, ce_champ, ce_valeur)
            all_issues.extend(issues10)
            if non_juges:
                non_verifie.append("MCHK10 : %d affectation(s) du code enregistrement non jugee(s), "
                                   "valeur calculee : %s." % (len(non_juges), " ; ".join(non_juges)))

    # MCHK11 / MCHK12 : les numeros d'erreur, confrontes au fichier de messages.
    if args.messages and not args.messages.lower().endswith(".dhfi"):
        print(f"--messages attend le fichier d'index (.dhfi) de la paire, pas {args.messages}",
              file=sys.stderr)
        sys.exit(2)
    if args.messages and not os.path.isfile(args.messages):
        print(f"Fichier de messages non trouve : {args.messages}", file=sys.stderr)
        sys.exit(2)
    issues_msg, non_verifie_msg = check_messages(
        content, args.path, [os.path.abspath(r) for r in args.search_dir], args.messages)
    all_issues.extend(issues_msg)
    non_verifie.extend(non_verifie_msg)

    errors = [i for i in all_issues if i["severity"] == "error"]
    warnings = [i for i in all_issues if i["severity"] == "warning"]

    result = {
        "valid": len(errors) == 0,
        "errors": len(errors),
        "warnings": len(warnings),
        "checks": all_issues,
        "non_verifie": non_verifie,
    }
    if cle_primaire:
        result["cle_primaire"] = cle_primaire

    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    print()
    sys.exit(0 if result["valid"] else 1)


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
