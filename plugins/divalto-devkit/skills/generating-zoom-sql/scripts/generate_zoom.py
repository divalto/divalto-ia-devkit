#!/usr/bin/env python3
"""Genere un fichier Zoom SQL (.dhsp) a partir des tokens de nommage et d'un template Jinja2.

Usage (autonome, mode --params) :
    py generating-zoom-sql/scripts/generate_zoom.py \
        --params --domaine Retail --entite FamRglt --table RtlFamRglt \
        --champ-cle RgltFam --description "Famille de reglement" \
        --output "output/rttzfamrglt_sql.dhsp"

Usage (tokens JSON) :
    py generating-zoom-sql/scripts/generate_zoom.py \
        --file tokens.json --output "chemin/fichier.dhsp"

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
import sys

try:
    from jinja2 import Environment, FileSystemLoader, TemplateNotFound
except ImportError:
    print("Erreur: Jinja2 non installe. Installer avec: py -m pip install Jinja2",
          file=sys.stderr)
    sys.exit(2)


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(SCRIPT_DIR, "templates")
TEMPLATE_NAME = "zoom_sql.dhsp.j2"


def render_template(tokens):
    """Rend le template Jinja2 avec les tokens fournis."""
    try:
        env = Environment(
            loader=FileSystemLoader(TEMPLATES_DIR),
            keep_trailing_newline=True,
            autoescape=False,
        )
        template = env.get_template(TEMPLATE_NAME)
    except TemplateNotFound:
        print(f"Erreur: template '{TEMPLATE_NAME}' non trouve dans {TEMPLATES_DIR}",
              file=sys.stderr)
        return None

    return template.render(**tokens)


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
        description="Genere un fichier Zoom SQL (.dhsp) a partir de tokens JSON"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--stdin", action="store_true",
                       help="Lire les tokens JSON depuis stdin")
    group.add_argument("--file", help="Chemin vers un fichier JSON de tokens")
    group.add_argument("--params", action="store_true",
                       help="Mode autonome : calculer les tokens a partir des parametres entite")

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

    parser.add_argument("--output", required=True,
                        help="Chemin du fichier .dhsp a generer")
    parser.add_argument("--ecraser", action="store_true",
                        help="Autorise a remplacer un fichier existant. Sans elle, refus et rien "
                             "n'est ecrit.")

    args = parser.parse_args()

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

    # Verifier les tokens obligatoires
    required_tokens = [
        "DICT", "PREFIX_", "NomVue", "TableSQL", "ChampCle",
        "TABLE_MAJUSCULE", "table_minuscule", "Description",
        "date", "fichier_zoom", "overwrittenby_zoom",
        "fichier_rsql_compile", "module_mchk", "module_ficsql",
        "PREFIXRES",
    ]
    missing = [t for t in required_tokens if t not in tokens]
    if missing:
        print(f"Erreur: tokens manquants: {', '.join(missing)}", file=sys.stderr)
        sys.exit(1)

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

    # Ecrire le fichier
    # Un fichier existant n'est jamais remplace en silence : --output sur un source existant le
    # perdait sans un mot (mesure).
    if os.path.exists(args.output) and not args.ecraser:
        print(f"Erreur: le fichier de sortie existe deja : {args.output}. Rien n'est ecrit. "
              f"Pour le remplacer : --ecraser.", file=sys.stderr)
        sys.exit(1)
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
