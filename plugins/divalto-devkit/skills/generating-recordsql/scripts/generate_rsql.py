#!/usr/bin/env python3
"""Genere un fichier RecordSql (.dhsq) a partir des tokens de nommage et d'un template Jinja2.

Usage (autonome, mode --params, toujours mono-table) :
    py generating-recordsql/scripts/generate_rsql.py \
        --params --domaine Retail --entite FamRglt --table RtlFamRglt \
        --champ-cle RgltFam --description "Famille de reglement" \
        --output "output/rtlrsfamrglt.dhsq"

Usage (tokens JSON, peut etre mono ou multi-table) :
    py generating-recordsql/scripts/generate_rsql.py \
        --file tokens.json --output "chemin/fichier.dhsq"

Multi-table : les tokens JSON peuvent inclure deux cles optionnelles :
    "joined_tables": [
        {
            "table_sql": "TIA", "alias": "TIA",
            "join_type": "implicit",   # ou "left_join"
            "join_condition": "TIA.Dos = MZ.Dos AND CLI.Ticod = TIA.Ticod",
            "columns_selected": ["TIA.TiaLib"]
        }
    ]
    "additional_cases": [
        {"name": "Equal_Ref", "field": "Ref", "type": "equal", "param": "char"},
        {"name": "Between_DateMaj", "field": "DateMaj", "type": "between", "param": "date"}
    ]
Absentes -> mode mono-table (backcompat). En --params, `--case NOM:CHAMP:TYPE:PARAM` (repetable)
ajoute une Case decrite, comme une entree de additional_cases.

Types de Case : equal, like, between, inf_equal (<=), sup_equal (>=), et pour une date les variantes
qui gardent les lignes sans date (date vide = NULL en base) : between_or_null, inf_equal_or_null,
sup_equal_or_null -- l'OR est ecrit DANS la Case, entre parentheses.

DataBase= se deduit du dictionnaire (gtfdd -> DAV, a5dd -> COMMUN, ppfdd -> DPAIE...) ; --database
le force (dictionnaire propre au partenaire).

Table lue sans filtre dossier (interface, journal, commune) : --style interface (alias --no-mz)
avec --raison-sans-dossier "<raison>" -- ni Public Record MZ, ni Dos = MZ.Dos, ni tri par Dos,
l'absence declaree dans le <WHERE> ; seules les Case decrites sont generees, et aucun tri.

--output n'ecrase pas un fichier existant (refus, rien ecrit) sauf --ecraser.

Ajouter une requete d'agregat a un .dhsq existant (le fichier n'est pas ecrit ici) :
    py generating-recordsql/scripts/generate_rsql.py --agregat max --dans "chemin/existant.dhsq" \
        --table ZZTABLE --champ NumPiece --nom ZzTable_MaxNum --borne int --sortie bloc.txt
  produit le bloc seul (UTF-8) ; l'inserer avec writing-diva-files/scripts/patch_file.py
  (--op append --content-file bloc.txt), puis valider avec validate_rsql.py.

Sortie JSON: {path, encoding, line_endings, bytes, tokens_used, conforme, ecarts}
Exit codes: 0 = succes, 1 = erreur utilisateur, 2 = erreur interne ou fichier ecrit
            non conforme a la relecture

`encoding`, `line_endings` et `bytes` se lisent SUR le fichier ecrit : ils etaient des
litteraux ("iso-8859-1", "CRLF") et la taille du buffer, vrais par construction meme
quand l'ecriture produisait autre chose. La relecture est celle de generate_mchk.py,
copiee a l'identique (controles du verificateur du plugin, dont la ligne de plus de
251 caracteres, et comparaison du fichier relu a ce que le script voulait ecrire).
"""

import argparse
import json
import os
import re
import sys

try:
    from jinja2 import Environment, FileSystemLoader, TemplateNotFound
except ImportError:
    print("Erreur: Jinja2 non installe. Installer avec: py -m pip install Jinja2",
          file=sys.stderr)
    sys.exit(2)


# Chemin vers le repertoire templates (relatif au script)
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(SCRIPT_DIR, "templates")
TEMPLATE_NAME = "recordsql.dhsq.j2"
TEMPLATE_AGREGAT = "recordsql-agregat.dhsq.j2"

# DataBase= d'un RecordSql : celle du dictionnaire de sa table. Mesure sur les en-tetes des 267 .dhsq
# du standard X.13 : chaque dictionnaire y a une seule base (le fichier qui s'en ecarte lit les
# tables d'un autre dictionnaire). Un dictionnaire absent d'ici : --database.
DATABASE_PAR_DICTIONNAIRE = {
    "GTFDD": "DAV", "RTLFDD": "DAV", "GGFDD": "DAV", "PVFDD": "DAV", "WMSFDD": "DAV",
    "A5DD": "COMMUN", "MOFDD": "COMMUN", "PPFDD": "DPAIE", "CCFDD": "DCPT", "GAFDD": "DAFF",
    "RCFDD": "DREG", "RCFEBCDD": "DREG", "RCFTREDD": "DREG", "QUFDD": "DQUAL", "GMFDD": "DGRM",
    "COFDD": "DCONT", "GRFDD": "DRT", "DOFDD": "DDOC", "BIFDD": "BI", "SPFDD": "DSP",
}
TYPES_DIVA = {"char": "char", "int": "Int", "date": "Date", "num": "Num"}

# Repertoire des squelettes (reference/skeletons/ au niveau du skill)
SKELETONS_DIR = os.path.join(
    os.path.dirname(SCRIPT_DIR), "reference", "skeletons"
)


def parse_fk_args(fk_args):
    """Transforme ['Pay:T013:9053'] en liste de dicts FK structures.

    Chaque dict contient : champ, target, zoom_num. Vendored depuis
    generating-objet-metier (sans la resolution du module de controle, qui
    ne sert pas cote SQL).
    """
    fks = []
    for raw in fk_args:
        parts = raw.split(":")
        if len(parts) < 2:
            print(
                f"Erreur: --fk '{raw}' invalide. Format attendu : "
                f"'champ:cible[:zoom]'.",
                file=sys.stderr,
            )
            sys.exit(1)
        champ = parts[0].strip()
        target = parts[1].strip()
        zoom_num = None
        if len(parts) >= 3 and parts[2].strip():
            try:
                zoom_num = int(parts[2].strip())
            except ValueError:
                print(
                    f"Erreur: --fk '{raw}' -- zoom_num doit etre un entier.",
                    file=sys.stderr,
                )
                sys.exit(1)
        fks.append({"champ": champ, "target": target, "zoom_num": zoom_num})
    return fks


def fks_to_joined_tables(fks, main_table):
    """Convertit une liste de FK en entrees joined_tables.

    Pour chaque FK : LEFT JOIN syntaxique avec condition explicite ON
    `<MAIN>.<champ> = <TARGET>.<champ> AND <MAIN>.Dos = <TARGET>.Dos`.
    Colonne joint nommee `<champ>_Lib` (coherente avec le pattern callback
    genere par `manipulating-dhsf-screens/dhsf_add_fk.py`).
    """
    joined = []
    for fk in fks:
        champ = fk["champ"]
        target = fk["target"]
        joined.append({
            "table_sql": target,
            "alias": target,
            "join_type": "left_join",
            "join_condition": (
                f"{main_table}.{champ} = {target}.{champ} "
                f"AND {main_table}.Dos = {target}.Dos"
            ),
            "columns_selected": [f"{target}.Lib AS {champ}_Lib"],
        })
    return joined


def load_skeleton(name, main_table):
    """Charge un squelette et substitue le placeholder {MAIN} par main_table.

    Retourne un dict {joined_tables, additional_cases} pret a merger dans les tokens.
    """
    path = os.path.join(SKELETONS_DIR, f"{name}.skel.json")
    if not os.path.exists(path):
        print(f"Erreur: skeleton '{name}' non trouve dans {SKELETONS_DIR}",
              file=sys.stderr)
        return None
    with open(path, "r", encoding="utf-8") as f:
        skel = json.load(f)

    # Substituer {MAIN} dans les conditions de jointure
    joined = []
    for jt in skel.get("joined_tables", []):
        jt = dict(jt)
        jt["join_condition"] = jt["join_condition"].replace("{MAIN}", main_table)
        joined.append(jt)

    return {
        "joined_tables": joined,
        "additional_cases": skel.get("additional_cases", []),
    }


def render_template(tokens, nom=TEMPLATE_NAME):
    """Rend le template Jinja2 avec les tokens fournis."""
    try:
        env = Environment(
            loader=FileSystemLoader(TEMPLATES_DIR),
            keep_trailing_newline=True,
            # Pas d'autoescape : c'est du XML DIVA, pas du HTML
            autoescape=False,
        )
        template = env.get_template(nom)
    except TemplateNotFound:
        print(f"Erreur: template '{nom}' non trouve dans {TEMPLATES_DIR}",
              file=sys.stderr)
        return None

    return template.render(**tokens)


def parse_case_args(case_args):
    """['Exists:DhbNo:equal:int'] -> [{name, field, type, param}] (meme forme que additional_cases)."""
    cases = []
    for raw in case_args:
        parts = [p.strip() for p in raw.split(":")]
        if len(parts) != 4 or not all(parts):
            print(f"Erreur: --case '{raw}' invalide. Format attendu : 'NOM:CHAMP:TYPE:PARAM' "
                  f"(ex. Exists:DhbNo:equal:int).", file=sys.stderr)
            sys.exit(1)
        cases.append({"name": parts[0], "field": parts[1], "type": parts[2], "param": parts[3]})
    return cases


def refuser_si_existe(chemin, ecraser, quoi):
    """Un fichier existant n'est jamais ecrase en silence : `--output` sur un .dhsq existant perdait
    ses RecordSql sans rien dire (mesure, #1033)."""
    if os.path.exists(chemin) and not ecraser:
        print(f"Erreur: {quoi} existe deja : {chemin}. Rien n'est ecrit. Pour le remplacer : --ecraser ; "
              f"pour ajouter une requete a un .dhsq existant : --agregat (le bloc seul, a inserer "
              f"avec writing-diva-files/scripts/patch_file.py).", file=sys.stderr)
        sys.exit(1)


def generer_agregat(args):
    """--agregat max|count : produit le BLOC d'un RecordSql d'agregat, a inserer dans le .dhsq
    existant `--dans` par patch_file.py. Le .dhsq n'est que lu : nom deja pris, surcharge, source
    malade et dictionnaire par defaut se lisent sur lui. Forme du standard : un MAX seul est
    regroupe par dossier (`Max_IdDoc`, `Max_IdPoint`, `Max_BAgNo`), un COUNT seul ne l'est pas."""
    manque = [o for o, v in (("--dans", args.dans), ("--table", args.table), ("--nom", args.nom),
                             ("--sortie", args.sortie)) if not v]
    if args.agregat == "max" and not args.champ:
        manque.append("--champ")
    if args.borne and not args.champ:
        manque.append("--champ (la borne porte sur lui)")
    if manque:
        print(f"Erreur: --agregat {args.agregat} requiert : {', '.join(manque)}", file=sys.stderr)
        sys.exit(1)
    if not args.avec_dossier and not args.raison_sans_dossier:
        print("Erreur: --sans-dossier exige --raison-sans-dossier \"<raison>\" : elle est ecrite dans "
              "le <WHERE> (; Pas de MZ.Dos : <raison>).", file=sys.stderr)
        sys.exit(1)
    if not os.path.isfile(args.dans):
        print(f"Erreur: --dans introuvable : {args.dans}. Rien n'est ecrit.", file=sys.stderr)
        sys.exit(1)
    _, ecarts = relire_fichier_ecrit(args.dans)
    if ecarts:
        print(f"Erreur: {args.dans} n'est pas un source sain -- rien n'est ecrit :", file=sys.stderr)
        for e in ecarts:
            print("  - %s" % e, file=sys.stderr)
        sys.exit(1)
    with open(args.dans, encoding="iso-8859-1") as f:
        texte = f.read()
    entete = re.search(r"<\s*DictionarySql\b[^>]*>", texte, re.IGNORECASE)
    if entete and re.search(r"""\boverwrite\s*=\s*["']?[^"'\s>]""", entete.group(0), re.IGNORECASE):
        print(f"Erreur: {args.dans} est une surcharge (OverWrite=) : une section FROM y est interdite "
              f"(erreur 61). Ajouter la requete au dictionnaire qu'elle surcharge, ou dans un "
              f"dictionnaire propre. Rien n'est ecrit.", file=sys.stderr)
        sys.exit(1)
    if re.search(r"<\s*RecordSql\b[^>]*\bName\s*=[ \t]*[\"']?" + re.escape(args.nom) + r"\b", texte, re.IGNORECASE):
        print(f"Erreur: un RecordSql {args.nom} existe deja dans {args.dans}. Rien n'est ecrit.",
              file=sys.stderr)
        sys.exit(1)
    T, C = args.table, args.champ
    if args.agregat == "max":
        expression, alias = f"MAX({T}.{C})", f"MAX_{C.upper()}"
        if args.format:
            type_decl = args.format
        else:
            defaut = re.search(r"""DefaultDictionary\s*=\s*["']?([\w.\-]+\.dhsd)""", texte, re.IGNORECASE)
            if not defaut:
                print(f"Erreur: {args.dans} n'a pas de DefaultDictionary : typer la colonne avec "
                      f"--format \"(n,m)\". Rien n'est ecrit.", file=sys.stderr)
                sys.exit(1)
            type_decl = f" (>{defaut.group(1)} {C})"
        groupby = None if args.sans_groupby else ("Dos" if args.avec_dossier else "CE1")
    else:
        expression = f"COUNT({T}.{C})" if C else "COUNT(*)"
        alias, type_decl = "NBRE", args.format or "(9,0)"
        groupby = None
    tokens = {"Nom": args.nom, "TableSQL": T, "Champ": C, "expression": expression, "Alias": alias,
              "type_decl": type_decl, "groupby": groupby, "dossier": args.avec_dossier,
              "raison": args.raison_sans_dossier, "borne": TYPES_DIVA.get(args.borne) if args.borne else None,
              "Description": args.description or f"{args.agregat.upper()} sur {T}"}
    bloc = render_template(tokens, TEMPLATE_AGREGAT)
    if bloc is None:
        sys.exit(2)
    bloc = "\n" + bloc.replace("\r\n", "\n").rstrip("\n") + "\n"
    try:
        bloc.encode("iso-8859-1")
    except UnicodeEncodeError as e:
        print(f"Erreur: caractere non encodable en ISO-8859-1: {e}", file=sys.stderr)
        sys.exit(1)
    refuser_si_existe(args.sortie, args.ecraser, "le fichier de sortie du bloc")
    with open(args.sortie, "w", encoding="utf-8", newline="\n") as f:
        f.write(bloc)
    rapport = {
        "mode": "agregat", "bloc": args.sortie, "nom": args.nom, "dans": args.dans,
        "insertion": (f'py writing-diva-files/scripts/patch_file.py --path "{args.dans}" --op append '
                      f'--content-file "{args.sortie}" --dry-run'),
        "validation": f'py generating-recordsql/scripts/validate_rsql.py --path "{args.dans}"',
    }
    json.dump(rapport, sys.stdout, indent=2, ensure_ascii=False)
    print()


def normalize_to_crlf(text):
    """Normalise les fins de ligne en CRLF."""
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    text = text.replace('\n', '\r\n')
    return text


def write_iso8859(path, content):
    """Ecrit le contenu en ISO-8859-1 + CRLF.

    Rend (contenu, octets_voulus) : les octets que le script a voulu poser sur le
    disque, pour que la relecture compare le fichier a l'INTENTION -- ou (None, None).
    """
    content = normalize_to_crlf(content)

    if content and not content.endswith('\r\n'):
        content += '\r\n'

    try:
        encoded = content.encode('iso-8859-1')
    except UnicodeEncodeError as e:
        print(f"Erreur: caractere non encodable en ISO-8859-1: {e}", file=sys.stderr)
        return None, None

    parent = os.path.dirname(path)
    if parent and not os.path.exists(parent):
        os.makedirs(parent, exist_ok=True)

    with open(path, 'wb') as f:
        f.write(encoded)

    return content, encoded


# XWin refuse d'OUVRIR un source des qu'une ligne physique depasse cette longueur (le
# compilateur, lui, l'accepte). Meme borne que le verificateur du plugin.
MAX_LIGNE = 251


# `detect_encoding` et `find_utf8_residue` sont des COPIES EXACTES de celles de
# `writing-diva-files/scripts/verify_encoding.py`, le verificateur du plugin (vendoring :
# un script n'appelle pas un script d'un autre skill). Un cas de test compare leur arbre
# syntaxique a l'original : une relecture plus pauvre que le verificateur certifiait des
# fichiers qu'il refuse -- c'est le defaut que cette copie corrige.
def detect_encoding(data):
    """Detecte si les donnees sont UTF-8 ou ISO-8859-1.

    Retourne 'utf-8', 'iso-8859-1', ou 'us-ascii'.
    """
    # Verifier si c'est du pur ASCII
    if all(b < 0x80 for b in data):
        return 'us-ascii'

    # Verifier si c'est du UTF-8 valide avec des sequences multi-octets
    try:
        data.decode('utf-8')
        # Verifier s'il y a des sequences multi-octets UTF-8 (octets >= 0x80)
        has_multibyte = False
        i = 0
        while i < len(data):
            b = data[i]
            if b >= 0xC0:  # Debut de sequence multi-octets UTF-8
                has_multibyte = True
                break
            elif b >= 0x80:  # Octet de continuation sans debut -- pas UTF-8 valide
                return 'iso-8859-1'
            i += 1
        if has_multibyte:
            return 'utf-8'
    except UnicodeDecodeError:
        pass

    # Par defaut, c'est ISO-8859-1 (tout octet 0x00-0xFF est valide)
    return 'iso-8859-1'


def find_utf8_residue(data):
    """Compte les sequences UTF-8 residuelles dans un flux cense etre ISO-8859-1.

    Signature d'un mojibake (Latin-1 encode en UTF-8 puis relu en Latin-1) :
    un octet de tete 0xC2/0xC3 (accents/ponctuation Latin-1 re-encodes) suivi d'un
    octet de continuation 0x80-0xBF ; ou le caractere de remplacement U+FFFD
    (0xEF 0xBF 0xBD, marqueur d'echec de decodage). Dans du DIVA reel en ISO-8859-1,
    ces sequences n'apparaissent quasi jamais legitimement -> presence = corruption.
    """
    n = 0
    i = 0
    L = len(data)
    while i < L:
        b = data[i]
        if b in (0xC2, 0xC3) and i + 1 < L and 0x80 <= data[i + 1] <= 0xBF:
            n += 1
            i += 2
            continue
        if b == 0xEF and i + 2 < L and data[i + 1] == 0xBF and data[i + 2] == 0xBD:
            n += 1
            i += 3
            continue
        i += 1
    return n


def relire_fichier_ecrit(path, attendu=None):
    """Relit le fichier ECRIT et mesure ce que le rapport annonce.

    Rend (mesures, ecarts) : mesures = {encoding, line_endings, bytes} pris sur le
    disque, ecarts = la liste des phrases qui disent ce qui ne va pas.

    Deux questions, toutes deux posees au fichier relu :
      - est-il celui que le script voulait ecrire (`attendu`, octet pour octet) ? Une
        troncature qui tombe sur une fin de ligne laisse un fichier bien forme : seule
        cette comparaison la voit ;
      - est-il un source DIVA valide ? Memes controles que `verify_encoding.py` --
        encodage, sequence UTF-8 residuelle (mojibake), BOM, CRLF, CRLF final, ligne
        physique de plus de 251 caracteres -- plus un : un CR isole compte comme une
        fin de ligne non CRLF (le verificateur ne le voit pas ; ici il ne peut venir que
        d'une ecriture alteree, le contenu etant normalise avant l'ecriture).
    Cette fonction vit a l'identique dans generate_mchk, generate_rsql et generate_zoom.
    """
    ecarts = []
    if not os.path.isfile(path):
        return ({"encoding": None, "line_endings": None, "bytes": None},
                ["le fichier annonce ecrit est absent du disque : %s" % path])

    with open(path, "rb") as f:
        raw = f.read()

    if attendu is not None and raw != attendu:
        ecarts.append(
            "le fichier relu n'est pas celui qui devait etre ecrit (%d octets relus, %d "
            "voulus) : l'ecriture est incomplete ou alteree." % (len(raw), len(attendu)))

    encoding = detect_encoding(raw)
    if encoding == "utf-8":
        ecarts.append(
            "le fichier relu porte des sequences multi-octets UTF-8 (encodage mesure : "
            "utf-8) la ou DIVA attend de l'ISO-8859-1.")
    elif encoding == "iso-8859-1":
        residus = find_utf8_residue(raw)
        if residus:
            ecarts.append(
                "le fichier relu porte %d sequence(s) UTF-8 residuelle(s) melee(s) a du "
                "Latin-1 (mojibake) : l'IDE Divalto affichera des caracteres corrompus."
                % residus)
    if raw[:3] == b"\xef\xbb\xbf":
        ecarts.append("le fichier relu commence par un BOM UTF-8 (3 octets parasites).")

    nb_lf = raw.count(b"\n")
    nb_crlf = raw.count(b"\r\n")
    nb_cr_seul = raw.count(b"\r") - nb_crlf
    if nb_lf == 0 and nb_cr_seul == 0:
        line_endings = "aucune"
    elif nb_lf == nb_crlf and nb_cr_seul == 0:
        line_endings = "CRLF"
    elif nb_crlf == 0 and nb_cr_seul == 0:
        line_endings = "LF"
    else:
        line_endings = "MIXTE"
    if line_endings != "CRLF":
        ecarts.append(
            "les fins de ligne relues ne sont pas toutes CRLF (mesure : %s -- %d LF "
            "dont %d en CRLF, %d CR seuls)." % (line_endings, nb_lf, nb_crlf, nb_cr_seul))

    if not raw.endswith(b"\r\n"):
        ecarts.append("le fichier relu ne se termine pas par un CRLF -- c'est l'Erreur 135 "
                      "a la compilation.")

    physiques = raw.replace(b"\r\n", b"\n").split(b"\n")
    longues = [i + 1 for i, ligne in enumerate(physiques) if len(ligne) > MAX_LIGNE]
    if longues:
        ecarts.append(
            "%d ligne(s) physique(s) > %d caracteres (XWin refuse d'OUVRIR le source, le "
            "compilateur l'accepte) : ligne(s) %s. Un token recopie sur ces lignes est trop "
            "long : la description, par exemple, y est recopiee telle quelle." % (
                len(longues), MAX_LIGNE, ", ".join(str(n) for n in longues[:5])))

    return ({"encoding": encoding, "line_endings": line_endings, "bytes": len(raw)},
            ecarts)


def main():
    parser = argparse.ArgumentParser(
        description="Genere un fichier RecordSql (.dhsq) a partir de tokens JSON"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--stdin", action="store_true",
                       help="Lire les tokens JSON depuis stdin")
    group.add_argument("--file", help="Chemin vers un fichier JSON de tokens")
    group.add_argument("--params", action="store_true",
                       help="Mode autonome : calculer les tokens a partir des parametres entite")
    group.add_argument("--agregat", choices=["max", "count"],
                       help="Produire le BLOC d'un RecordSql d'agregat a ajouter a un .dhsq existant "
                            "(--dans), sans ecrire ce fichier : le bloc s'insere avec "
                            "writing-diva-files/scripts/patch_file.py --op append.")

    # Parametres entite (requis avec --params)
    parser.add_argument("--domaine", help="Domaine metier (ex: Retail)")
    parser.add_argument("--entite", help="Nom entite PascalCase (ex: FamRglt)")
    parser.add_argument("--table", help="Table SQL (ex: RtlFamRglt)")
    parser.add_argument("--champ-cle", help="Champ cle (ex: RgltFam)")
    parser.add_argument("--description", help="Description metier")
    parser.add_argument("--nom-vue", default=None,
                        help="Override du NomVue (si collision)")
    parser.add_argument("--champ-libelle", default="Libelle",
                        help="Nom du champ libelle dans le RecordSQL "
                             "(defaut: Libelle ; utiliser Lib si Nature=40)")

    parser.add_argument("--skeleton", default=None,
                        help="Nom d'un squelette (ex: zoom-reglement-19). "
                             "Le squelette ajoute des jointures pre-configurees.")

    parser.add_argument(
        "--fk",
        action="append",
        default=[],
        metavar="CHAMP:TARGET[:ZOOM]",
        help="FK a joindre, repetable. Genere un LEFT JOIN explicite + une "
             "colonne <CHAMP>_Lib dans le SELECT, coherent avec le pattern "
             "callback de dhsf_add_fk.py. Ex : --fk Pay:T013:9053",
    )

    parser.add_argument(
        "--case", action="append", default=[], metavar="NOM:CHAMP:TYPE:PARAM",
        help="Case WHERE decrite, repetable (--params). TYPE : equal, like, between, inf_equal, "
             "sup_equal, between_or_null, inf_equal_or_null, sup_equal_or_null (les trois derniers "
             "gardent les lignes sans date) ; PARAM : char, int, date, num. Ex : "
             "--case Inf_DateStock_OrNull:DateStock:inf_equal_or_null:date")
    parser.add_argument(
        "--style", choices=["entite", "interface"], default="entite",
        help="entite (defaut) : Public Record A5DD.dhsd MZ, filtre Dos = MZ.Dos, tri par Dos et "
             "recherches standard (cle, libelle, Exists, PK, ID). interface : table d'interface, de "
             "journal ou commune, lue sans filtre dossier -- ni MZ, ni Dos = MZ.Dos, ni tri par Dos, "
             "l'absence declaree dans le <WHERE> ; seules les Case decrites (--case, additional_cases) "
             "sont generees, et aucun tri. Exige --raison-sans-dossier ; incompatible avec --fk et --skeleton.")
    parser.add_argument("--no-mz", dest="style", action="store_const", const="interface",
                        help="Alias de --style interface.")
    parser.add_argument("--raison-sans-dossier", default=None,
                        help="Raison ecrite apres '; Pas de MZ.Dos :' (--style interface, --sans-dossier).")
    parser.add_argument("--database", default=None,
                        help="DataBase= de l'en-tete. Par defaut, celle du dictionnaire (gtfdd -> DAV, "
                             "a5dd -> COMMUN...) ; obligatoire pour un dictionnaire inconnu.")
    parser.add_argument("--ecraser", action="store_true",
                        help="Autorise a remplacer un fichier existant (--output, --sortie). Sans elle, "
                             "refus et rien n'est ecrit.")

    # Mode --agregat
    parser.add_argument("--dans", help="(--agregat) .dhsq existant ou ajouter la requete -- lu, jamais ecrit")
    parser.add_argument("--champ", help="(--agregat) colonne agregee (MAX) ou comptee (COUNT, facultatif)")
    parser.add_argument("--nom", help="(--agregat) nom du RecordSql ajoute")
    parser.add_argument("--borne", choices=["int", "char", "date", "num"],
                        help="(--agregat) ajoute Case Inf_<champ>(<type> borne) : <champ> <= borne")
    parser.add_argument("--format", help="(--agregat) type explicite de la colonne, ex. \"(14,0)\" ; "
                                         "defaut MAX : (>dictionnaire champ), COUNT : (9,0)")
    parser.add_argument("--sans-dossier", dest="avec_dossier", action="store_false",
                        help="(--agregat) ni Public Record MZ ni filtre Dos ; exige --raison-sans-dossier")
    parser.add_argument("--sans-groupby", action="store_true",
                        help="(--agregat max) pas de <GroupBy> (defaut : regroupe par Dos, ou CE1 sans dossier)")
    parser.add_argument("--sortie", help="(--agregat) fichier UTF-8 ou ecrire le bloc")

    parser.add_argument("--output",
                        help="Chemin du fichier .dhsq a generer (--stdin, --file, --params)")

    args = parser.parse_args()

    if args.agregat:
        generer_agregat(args)
        return
    if not args.output:
        print("Erreur: --output requis (--stdin, --file, --params).", file=sys.stderr)
        sys.exit(1)

    # Lire les tokens
    if args.params:
        # Mode autonome : calculer les tokens localement
        missing = [p for p in ["domaine", "entite", "table", "champ_cle", "description"]
                   if not getattr(args, p)]
        if missing:
            print(f"Erreur: --params requiert: {', '.join('--' + m.replace('_', '-') for m in missing)}",
                  file=sys.stderr)
            sys.exit(1)

        from _naming import compute_names
        tokens, error = compute_names(
            domaine=args.domaine, entite=args.entite,
            table_sql=args.table, champ_cle=args.champ_cle,
            description=args.description, nom_vue_override=args.nom_vue,
            champ_libelle=args.champ_libelle,
            additional_cases=parse_case_args(args.case),
        )
        if error:
            print(f"Erreur naming: {error}", file=sys.stderr)
            sys.exit(1)
    else:
        try:
            if args.stdin:
                tokens = json.load(sys.stdin)
            else:
                with open(args.file, "r", encoding="utf-8") as f:
                    tokens = json.load(f)
        except json.JSONDecodeError as e:
            print(f"Erreur JSON : {e}", file=sys.stderr)
            sys.exit(1)
        except FileNotFoundError:
            print(f"Fichier non trouve : {args.file}", file=sys.stderr)
            sys.exit(1)
        if args.case:
            tokens["additional_cases"] = list(tokens.get("additional_cases", [])) + parse_case_args(args.case)
        # Meme validation qu'en --params : un type de Case inconnu disparaissait du fichier sans un
        # mot (le gabarit n'a pas de branche pour lui) et le script sortait en 0.
        from _naming import _validate_additional_cases, _validate_joined_tables
        errs = _validate_joined_tables(tokens.get("joined_tables", [])) + \
            _validate_additional_cases(tokens.get("additional_cases", []))
        if errs:
            print("Erreur: " + " ; ".join(errs), file=sys.stderr)
            sys.exit(1)

    # Verifier les tokens obligatoires
    required_tokens = [
        "DICT", "overwrittenby_rsql", "fichier_rsql", "date",
        "Description", "NomVue", "TableSQL", "ChampCle",
    ]
    missing = [t for t in required_tokens if t not in tokens]
    if missing:
        print(f"Erreur: tokens manquants: {', '.join(missing)}", file=sys.stderr)
        sys.exit(1)

    # DataBase= : celle du dictionnaire, sauf --database ou un token DataBase.
    database = args.database or tokens.get("DataBase") or \
        DATABASE_PAR_DICTIONNAIRE.get(os.path.splitext(str(tokens["DICT"]))[0].upper())
    if not database:
        print(f"Erreur: dictionnaire {tokens['DICT']} inconnu : sa base n'est pas connue. Preciser "
              f"--database <base> (celle de ses tables). Rien n'est ecrit.", file=sys.stderr)
        sys.exit(1)
    tokens["DataBase"] = database

    # Style : entite (filtre dossier) ou interface (table lue sans filtre dossier). Un JSON de
    # tokens peut aussi porter "filtre_dossier": false et "raison_sans_dossier".
    tokens.setdefault("filtre_dossier", True)
    if args.raison_sans_dossier:
        tokens["raison_sans_dossier"] = args.raison_sans_dossier
    if args.style == "interface":
        tokens["filtre_dossier"] = False
    if not tokens["filtre_dossier"]:
        if args.fk or args.skeleton:
            print("Erreur: --fk et --skeleton joignent sur Dos (<MAIN>.Dos = <TARGET>.Dos, "
                  "X.Dos = MZ.Dos) ; une table lue sans filtre dossier decrit ses jointures en JSON "
                  "(joined_tables).", file=sys.stderr)
            sys.exit(1)
        if not tokens.get("raison_sans_dossier"):
            print("Erreur: une table lue sans filtre dossier exige sa raison : --raison-sans-dossier "
                  "\"<raison>\" (ecrite dans le <WHERE> : ; Pas de MZ.Dos : <raison>).", file=sys.stderr)
            sys.exit(1)

    # Squelette : fusionne dans les tokens (ecrase joined_tables + additional_cases)
    if args.skeleton:
        skel_data = load_skeleton(args.skeleton, tokens["TableSQL"])
        if skel_data is None:
            sys.exit(1)
        tokens["joined_tables"] = skel_data["joined_tables"]
        tokens["additional_cases"] = skel_data["additional_cases"]
        tokens["has_joins"] = len(skel_data["joined_tables"]) > 0

    # FK --fk : append aux joined_tables (compatible avec --skeleton)
    if args.fk:
        fks = parse_fk_args(args.fk)
        fk_joined = fks_to_joined_tables(fks, tokens["TableSQL"])
        existing = tokens.get("joined_tables", [])
        tokens["joined_tables"] = existing + fk_joined
        tokens["has_joins"] = True
        tokens.setdefault("fks", []).extend(fks)

    # Verifier collision
    if tokens.get("collision_detected"):
        print(
            f"Erreur: collision detectee entre NomVue '{tokens['NomVue']}' et "
            f"TableSQL '{tokens['TableSQL']}'. Relancer avec "
            f"--nom-vue pour fournir un nom alternatif.",
            file=sys.stderr
        )
        sys.exit(1)

    # Rendre le template
    content = render_template(tokens)
    if content is None:
        sys.exit(2)

    # Ecrire le fichier -- jamais par-dessus un fichier existant sans --ecraser
    refuser_si_existe(args.output, args.ecraser, "le fichier de sortie")
    written_content, attendu = write_iso8859(args.output, content)
    if written_content is None:
        sys.exit(2)

    # Relire ce qui vient d'etre ecrit : les trois champs qui decrivent le fichier
    # se lisent SUR le fichier, jamais sur l'intention du script -- et le fichier relu
    # est compare, octet pour octet, a ce que le script voulait ecrire.
    mesures, ecarts = relire_fichier_ecrit(args.output, attendu)

    # Rapport
    result = {
        "path": args.output,
        "encoding": mesures["encoding"],
        "line_endings": mesures["line_endings"],
        "bytes": mesures["bytes"],
        "tokens_used": list(required_tokens),
        "conforme": not ecarts,
        "ecarts": ecarts,
    }
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    print()

    if ecarts:
        print("Erreur: le fichier ecrit n'est pas conforme a la relecture :",
              file=sys.stderr)
        for e in ecarts:
            print("  - %s" % e, file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
