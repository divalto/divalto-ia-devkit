#!/usr/bin/env python3
"""Genere un fichier Module Check (.dhsp) a partir des tokens de nommage et d'un template Jinja2.

Usage (autonome, mode --params) :
    py generating-objet-metier/scripts/generate_mchk.py \
        --params --domaine Retail --entite FamRglt --table RtlFamRglt \
        --champ-cle RgltFam --description "Famille de reglement" \
        --dhsd "dictionnaire.dhsd" --msg-non-trouve <N> \
        --output "output/rttmchkrtlfamrglt.dhsp"

Usage (tokens JSON) :
    py generating-objet-metier/scripts/generate_mchk.py \
        --file tokens.json --ce Ce1,5 --msg-non-trouve <N> --output "chemin/fichier.dhsp"

Le code enregistrement de la table se lit dans la ligne CE= du dictionnaire (--dhsd), sinon
--ce est obligatoire ; le numero du message « non trouve » (--msg-non-trouve) aussi.

Avec des cles etrangeres (--fk CHAMP:CIBLE[:ZOOM], repetable), --search-dir REP (repetable) est
obligatoire : le module de controle de chaque cible -- le fichier `<ff>tmchk<CIBLE>.dhsp` qui
definit une `Find_<CIBLE>` publique -- se lit dans ces dossiers (les sources du standard du client,
plus celles du specifique si la cible est une entite du partenaire). Ce que le module ne porte pas
(fonction de libelle, recherche, module lui-meme) n'est jamais appele, et se dit dans
`avertissements`. L'appel ne passe `context=true` que si la `Find_<CIBLE>` lue porte ce parametre.
Des FK passees dans les jetons JSON, sans --fk, ne sont pas resolues : une FK sans `module_dhop` n'a
ni Module ni appel, et un avertissement le dit.

Sortie JSON: {path, encoding, line_endings, bytes, tokens_used, code_enregistrement,
              msg_non_trouve, avertissements, conforme, ecarts}
Exit codes: 0 = succes, 1 = erreur utilisateur, 2 = erreur interne ou fichier ecrit
            non conforme a la relecture

LES TROIS CHAMPS QUI DECRIVENT LE FICHIER SE LISENT SUR LE FICHIER
------------------------------------------------------------------
`encoding` et `line_endings` ont longtemps ete des litteraux -- "iso-8859-1" et "CRLF"
ecrits en dur dans le rapport -- et `bytes` se prenait sur le buffer memoire, pas sur
le disque. Aucun des trois ne regardait le fichier produit : ils annoncaient l'INTENTION
du script, et le restaient mot pour mot si l'ecriture avait produit autre chose.
Ils sont desormais mesures par relecture, et `conforme` se deduit de cette mesure.

La relecture applique les controles du verificateur du plugin
(`writing-diva-files/scripts/verify_encoding.py`) -- dont la ligne physique de plus
de 251 caracteres, que XWin refuse d'ouvrir -- et compare le fichier relu, octet pour
octet, a ce que le script voulait ecrire. Sans l'un ni
l'autre, une description de plus de 189 caracteres (entite d'exemple) produirait un
fichier impossible a ouvrir, certifie `conforme: true`, exit 0.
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


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(SCRIPT_DIR, "templates")
TEMPLATE_NAME = "mchk.dhsp.j2"


def augment_tokens(tokens):
    """Ajoute les tokens derives necessaires au template mchk."""
    t = dict(tokens)
    # NomVue en majuscules (DIVA case-insensitive, mais le pattern ERP utilise les deux)
    t["NOMVUE_MAJUSCULE"] = t["NomVue"].upper()
    # ChampCle avec premiere lettre en minuscule (pour parametre dans Seek)
    champ = t["ChampCle"]
    t["ChampCle_lower"] = champ[0].lower() + champ[1:] if champ else champ
    # FKs : default []
    t.setdefault("fks", [])
    return t


# Module de controle d'une cible : lu dans les sources du client (--search-dir), jamais deduit du nom de la cible
# ni d'une table recopiee -- une table mesuree sur un pack ne vaut que pour ce pack, et `Gttmchk<cible>` n'est le
# nom que d'une famille de modules parmi d'autres (`cctmchk<cible>`, `pvtmchk<cible>`, `rctmchk<cible>`...).
# Meme code dans dhsp_add_fk.py (binding-zoom-to-field) et generate_mchk.py (generating-objet-metier) : chaque
# skill garde sa copie. `sans_commentaire` et `mesure_lib_find` sont celles de la suite test_taxonomie_fk.py de
# managing-diva-dictionaries, qui confronte les trois copies.

def sans_commentaire(l):
    """La ligne DIVA sans son commentaire `;` (hors chaine entre apostrophes)."""
    dedans = False
    for i, c in enumerate(l):
        if c == "'":
            dedans = not dedans
        elif c == ";" and not dedans:
            return l[:i]
    return l


def mesure_lib_find(chemin, cible):
    """(Get_<cible>_Lib publique ?, parametres de Find_<cible> sans valeur par defaut, ou None si pas de Find public)."""
    with open(chemin, "rb") as f:
        lignes = f.read().decode("iso-8859-1").splitlines()
    lib = any(re.match(r"(?i)^\s*public\s+function\s+(\w+\s+)?Get_%s_Lib\b" % re.escape(cible), l) for l in lignes)
    i = next((k for k, l in enumerate(lignes)
              if re.match(r"(?i)^\s*public\s+function\s+(\w+\s+)?Find_%s\s*\(" % re.escape(cible), l)), None)
    if i is None:
        return lib, None
    entete, k = lignes[i], i
    while ")" not in sans_commentaire(entete) and k + 1 < len(lignes) and k - i < 5:
        k += 1
        entete += " " + lignes[k]
    m = re.search(r"\((.*?)\)", sans_commentaire(entete))
    params = [p.strip().lstrip("&").strip() for p in (m.group(1).split(",") if m else [])]
    defaut = {}
    for l in lignes[k + 1:]:
        code = sans_commentaire(l)
        if re.match(r"(?i)^\s*beginf\b", code):
            break
        d = re.match(r"^\s*\d+\s+(\w+)\b(.*)$", code)
        if d:
            defaut.setdefault(d.group(1).lower(), "=" in d.group(2))
    return lib, tuple(p for p in params if p and not defaut.get(p.lower(), False))


def modules_de_controle(cible, repertoires):
    """Les sources `<ff>tmchk<cible>.dhsp` des dossiers `repertoires` (`<ff>` : deux caracteres alphanumeriques ;
    casse ignoree ; dossiers lus a plat), par ordre alphabetique du nom.

    Un meme nom dans deux dossiers : seule la copie du premier dossier est lue, meme si l'autre definit
    `Find_<CIBLE>` et pas elle. Les dossiers se donnent dans l'ordre de l'implicite (contrat de session de
    understanding-integrator-workspace) : la copie d'un fichier qui compte est la premiere trouvee dans cet ordre,
    une copie plus loin ne la remplace pas."""
    motif = re.compile(r"^[a-z0-9]{2}tmchk%s\.dhsp$" % re.escape(cible.lower()), re.IGNORECASE)
    trouves = {}
    for rep in repertoires:
        try:
            noms = sorted(os.listdir(rep))
        except OSError:
            continue
        for n in noms:
            if motif.match(n) and n.lower() not in trouves:
                trouves[n.lower()] = os.path.join(rep, n)
    return [trouves[k] for k in sorted(trouves)]


def parametres_find(chemin, cible):
    """Tous les parametres de la `Find_<cible>` publique du source `chemin`, lus dans son en-tete comme le fait
    mesure_lib_find (en-tete sur cinq lignes au plus, commentaires `;` retires, `&` ote), ou None sans Find
    public."""
    with open(chemin, "rb") as f:
        lignes = f.read().decode("iso-8859-1").splitlines()
    i = next((k for k, l in enumerate(lignes)
              if re.match(r"(?i)^\s*public\s+function\s+(\w+\s+)?Find_%s\s*\(" % re.escape(cible), l)), None)
    if i is None:
        return None
    entete, k = lignes[i], i
    while ")" not in sans_commentaire(entete) and k + 1 < len(lignes) and k - i < 5:
        k += 1
        entete += " " + lignes[k]
    m = re.search(r"\((.*?)\)", sans_commentaire(entete))
    return tuple(p.strip().lstrip("&").strip() for p in (m.group(1).split(",") if m else []) if p.strip())


def resoudre_cible(champ, cible, zoom_num, repertoires):
    """Le binding d'une FK, lu dans les sources : ({champ, target, module_dhop, find_fn, get_lib_fn, context,
    zoom_num}, avertissements). Sans module, ni Module ni appel.

    Le module retenu : parmi les sources `<ff>tmchk<CIBLE>.dhsp` lues (modules_de_controle), la premiere par ordre
    alphabetique qui definit `Find_<CIBLE>` en public ; si aucune ne la definit, la premiere par ordre alphabetique
    (Module ecrit, `Check_` rend 0). `context` : la Find_ lue porte un parametre `context` -- l'appel ecrit
    `context=true` seulement dans ce cas."""
    cible = cible.upper()
    fk = {"champ": champ, "target": cible, "module_dhop": None, "find_fn": None, "get_lib_fn": None,
          "context": False, "zoom_num": zoom_num}
    sources = modules_de_controle(cible, repertoires)
    if not sources:
        return fk, [
            f"aucun module de controle ne porte la cible {cible} dans les dossiers lus ({', '.join(repertoires)}) : "
            f"ni Module ni appel ecrit (pas de Find_{cible} ni de Get_{cible}_Lib a appeler) ; la procedure Check_ "
            f"rend 0 sans controler l'existence et _Lib laisse le libelle a blanc -- verifier la cible"]
    mesures = [(s, mesure_lib_find(s, cible)) for s in sources]
    avec_find = [(s, m) for s, m in mesures if m[1] is not None]
    source, (lib, requis) = (avec_find or mesures)[0]
    module = os.path.basename(source)
    fk["module_dhop"] = module[:-len(".dhsp")].lower() + ".dhop"
    fk["find_fn"] = f"Find_{cible}" if requis is not None else None
    fk["get_lib_fn"] = f"Get_{cible}_Lib" if lib else None
    fk["context"] = "context" in [p.lower() for p in (parametres_find(source, cible) or ())]
    avertissements = []
    if len(avec_find) > 1:
        avertissements.append(
            f"plusieurs modules definissent Find_{cible} ({', '.join(os.path.basename(s) for s, _ in avec_find)}) : "
            f"{module} est retenu, le premier par ordre alphabetique -- a confirmer")
    if not lib:
        avertissements.append(
            f"aucune fonction de libelle livree pour la cible {cible} (pas de Get_{cible}_Lib publique dans "
            f"{module}) : la procedure _Lib laisse le libelle a blanc")
    if requis is None:
        avertissements.append(
            f"aucune fonction de recherche livree pour la cible {cible} (pas de Find_{cible} publique dans "
            f"{module}) : la procedure Check_ rend 0 sans controler l'existence, a ecrire a la main")
    elif len(requis) > 1:
        avertissements.append(
            f"Find_{cible} attend {len(requis)} parametres ({', '.join(requis)}) : l'appel genere n'en passe "
            f"qu'un, et ne compile pas tant qu'il n'est pas complete")
    return fk, avertissements



def parse_fk_args(fk_args, repertoires):
    """Transforme ['RacPays:T013:9053', 'RacDev:T007'] en (bindings, avertissements).

    Chaque binding contient : champ, target (en majuscules), module_dhop, find_fn, get_lib_fn, zoom_num -- le
    module et les fonctions LUS dans les sources des dossiers `repertoires` (resoudre_cible), pattern decrit par le
    skill binding-zoom-to-field (reference/fk-pattern.md). Ce que le module ne porte pas vaut None et se dit dans
    les avertissements : aucun appel inexistant n'est ecrit.
    """
    fks, avertissements = [], []
    for raw in fk_args:
        parts = raw.split(":")
        if len(parts) < 2:
            print(
                f"Erreur: --fk '{raw}' invalide. Format attendu : 'champ:cible[:zoom]'.",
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
        fk, av = resoudre_cible(champ, target, zoom_num, repertoires)
        fks.append(fk)
        avertissements += av
    return fks, avertissements


def determiner_discriminant(args, tokens):
    """Le code enregistrement de la table : lu dans la ligne CE= du dictionnaire (--dhsd), sinon
    donne par --ce (ou les tokens CE_CHAMP/CE_VALEUR) ; obligatoire. Les deux sources fournies
    doivent concorder. Rend les tokens CE_CHAMP, CE_VALEUR, CE_VALEUR_DIVA, CE_SOURCE."""
    donne = None
    if args.ce:
        parties = [p.strip() for p in args.ce.split(",", 1)]
        if len(parties) != 2 or not all(parties):
            print("Erreur: --ce attend CHAMP,VALEUR (ex: Ce1,5).", file=sys.stderr)
            sys.exit(1)
        donne = tuple(parties)
    elif tokens.get("CE_CHAMP") and str(tokens.get("CE_VALEUR", "")).strip():
        donne = (tokens["CE_CHAMP"], str(tokens["CE_VALEUR"]).strip())
    if donne:
        # Meme garde-fou que DICT12 (managing-diva-dictionaries) : un code est un caractere
        # alphanumerique majuscule ; CeBin, un nombre.
        if donne[0].lower().startswith("cebin"):
            valide = donne[1].isdigit() and int(donne[1]) <= 255
        else:
            valide = re.match(r"^[A-Z0-9]$", donne[1]) is not None
        if not valide:
            print("Erreur: --ce %s,%s : un code enregistrement est un caractere alphanumerique "
                  "majuscule (CeBin : un nombre de 0 a 255)." % donne, file=sys.stderr)
            sys.exit(1)
    if args.dhsd:
        from validate_mchk import lire_ce, _meme_valeur
        champ, valeur, raison = lire_ce(args.dhsd, tokens["TableSQL"])
        if raison:
            print("Erreur: --dhsd : %s." % raison, file=sys.stderr)
            sys.exit(1)
        if donne and (donne[0].lower() != champ.lower() or not _meme_valeur(donne[1], valeur)):
            print("Erreur: --ce %s,%s contredit le dictionnaire (CE=%s,%s)." % (donne + (champ, valeur)),
                  file=sys.stderr)
            sys.exit(1)
        source = "dictionnaire"
    elif donne:
        champ, valeur = donne
        source = "option"
    else:
        print("Erreur: code enregistrement requis : --dhsd <dictionnaire> (lu dans la ligne CE= "
              "de la table) ou --ce <champ>,<valeur>.", file=sys.stderr)
        sys.exit(1)
    # CeBin est un nombre ; les autres discriminants (Ce, Ce1...) sont des caracteres.
    diva = str(int(valeur)) if champ.lower().startswith("cebin") and valeur.isdigit() else "'%s'" % valeur
    return {"CE_CHAMP": champ, "CE_VALEUR": valeur, "CE_VALEUR_DIVA": diva, "CE_SOURCE": source}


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
        description="Genere un fichier Module Check (.dhsp) a partir de tokens JSON"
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

    parser.add_argument(
        "--fk",
        action="append",
        default=[],
        metavar="CHAMP:TARGET",
        help=(
            "Foreign key a generer (repetable) : 'champ:cible' ou 'champ:cible:zoom_num'. "
            "Ex : --fk RacPays:T013:9053 --fk RacDev:T007. "
            "Genere Module import + Check_<SRC>_Field_<Champ>(+_Lib), le module de controle de la cible lu "
            "dans --search-dir. Le pattern complet vit dans le skill binding-zoom-to-field."
        ),
    )
    parser.add_argument("--search-dir", action="append", default=[], metavar="REP",
                        help="Dossier ou chercher le module de controle de chaque cible --fk "
                             "(<ff>tmchk<cible>.dhsp), lu a plat, repetable, obligatoire avec --fk : les sources "
                             "du standard du client, plus celles du specifique si la cible est une entite du "
                             "partenaire")

    parser.add_argument("--dhsd", default=None,
                        help="Dictionnaire qui declare la table : son code enregistrement est lu "
                             "dans la ligne CE= de la table")
    parser.add_argument("--ce", default=None, metavar="CHAMP,VALEUR",
                        help="Code enregistrement de la table (ex: Ce1,5), obligatoire sans --dhsd")
    parser.add_argument("--msg-non-trouve", default=None, metavar="N",
                        help="Numero du message « non trouve » (obligatoire) : celui de votre "
                             "fichier de messages")

    parser.add_argument("--output", required=True,
                        help="Chemin du fichier .dhsp a generer")
    parser.add_argument("--ecraser", action="store_true",
                        help="Autorise a remplacer un fichier existant. Sans elle, refus et rien "
                             "n'est ecrit.")

    args = parser.parse_args()
    if args.fk and not args.search_dir:
        parser.error("--search-dir REP est obligatoire avec --fk : le module de controle de chaque cible se lit "
                     "dans les sources. Passer le dossier des sources du standard du client, et aussi celui du "
                     "specifique si une cible est une entite du partenaire (option repetable)")
    for rep in args.search_dir:
        if not os.path.isdir(rep):
            parser.error(f"--search-dir {rep} : ce n'est pas un dossier (le module d'aucune cible n'y serait "
                         f"trouve)")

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
        "TABLE_MAJUSCULE", "table_minuscule", "CHAMPCLE",
        "Description", "date", "fichier_mchk", "overwrittenby_mchk",
        "domaine_2l", "prefix_db", "base", "PREFIXRES", "entity",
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

    # Get_<TABLE>_FieldProperties aiguille par SwitchString FieldCod : "DOS" (ecrit par le modele), le
    # champ cle, puis le libelle. SwitchString refuse deux fois la meme valeur de Case a la compilation
    # (#876). Un champ cle nomme Dos est legitime -- une entite par dossier, comme les objets
    # metier SOC, SOCAFR ou SOCCEA du standard : le modele n'ecrit alors son Case qu'une fois, et compose la
    # cle et la chaine de reservation avec un seul Dos. Un libelle qui porte le nom du champ cle ou de Dos,
    # lui, ne peut pas s'ecrire : refus, rien n'est ecrit.
    cle_maj = str(tokens["CHAMPCLE"]).upper()
    libelle_maj = str(tokens.get("ChampLibelleMaj") or "").upper()
    if tokens.get("has_libelle") and libelle_maj in ("DOS", cle_maj):
        print(
            f"Erreur: le champ libelle {libelle_maj} porte le nom du "
            f"{'champ cle' if libelle_maj == cle_maj else 'champ Dos'} : SwitchString FieldCod aurait deux "
            f"fois la valeur de Case \"{libelle_maj}\", refusee a la compilation. Rien n'est "
            f"ecrit. Corriger --champ-libelle.",
            file=sys.stderr
        )
        sys.exit(1)

    # Le code enregistrement de la table et le message « non trouve » ne prennent jamais de
    # valeur par defaut : le modele portait celles de l'entite qui lui avait servi d'original
    # (Ce1 = '5', message 30002 « Famille de reglement inexistante »).
    discriminant = determiner_discriminant(args, tokens)
    tokens.update(discriminant)
    msg = args.msg_non_trouve or tokens.get("MSG_NON_TROUVE")
    if not str(msg or "").strip().isdigit():
        print("Erreur: --msg-non-trouve requis (un numero) : le message « non trouve » de votre "
              "fichier de messages.", file=sys.stderr)
        sys.exit(1)
    tokens["MSG_NON_TROUVE"] = int(str(msg).strip())

    # Injecter les FK (--fk) ; prioritaire sur tokens["fks"] si both fournis. Module et fonctions de chaque cible
    # lus dans les sources de --search-dir ; ce qui manque se dit (resoudre_cible).
    avertissements = []
    if args.fk:
        tokens["fks"], avertissements = parse_fk_args(args.fk, args.search_dir)
    else:
        # FK passees dans les jetons, sans --fk : rien n'est resolu. Une FK sans module de controle n'a ni Module ni
        # appel (un appel sans son module ne compile pas), et la sortie le dit.
        for fk in tokens.get("fks") or []:
            if not fk.get("module_dhop"):
                fk["find_fn"] = fk["get_lib_fn"] = None
                avertissements.append(
                    f"FK passee en jetons sans module de controle (champ {fk.get('champ')}, cible {fk.get('target')}) "
                    f": ni Module ni appel ; passer --fk et --search-dir")

    # Augmenter les tokens avec les derives
    tokens = augment_tokens(tokens)

    for a in avertissements:
        print("Avertissement : " + a, file=sys.stderr)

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
        "code_enregistrement": {"champ": tokens["CE_CHAMP"], "valeur": tokens["CE_VALEUR"],
                                "source": tokens["CE_SOURCE"]},
        "msg_non_trouve": tokens["MSG_NON_TROUVE"],
        "avertissements": avertissements,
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
