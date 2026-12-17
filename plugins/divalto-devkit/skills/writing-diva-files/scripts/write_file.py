#!/usr/bin/env python3
"""Ecrit du contenu dans un fichier Divalto en ISO-8859-1 + CRLF.

Usage:
    py scripts/write_file.py --path "chemin/fichier.dhsp" --content "contenu"
    echo "contenu" | py scripts/write_file.py --path "chemin/fichier.dhsp" --stdin
    py scripts/write_file.py --path "existant.dhsp" --content-file c.txt --expect-sha256 <empreinte>

Sortie JSON: {path, encoding, line_endings, bytes, sha256, backup, backup_replaced, warning,
              verified, issues}
Exit codes: 0 = succes, 1 = erreur utilisateur, ou fichier ecrit qui ne passe pas la
            relecture (`verified: false`), 2 = erreur d'usage (options) ou erreur interne

Le contenu est valide AVANT l'ecriture (refus, cible intacte) ; le fichier est RELU apres.
`encoding`, `line_endings`, `bytes` et `sha256` sont mesures sur le fichier relu, et
`verified` applique les controles du `valid` de verify_encoding.py, plus la fidelite a
l'intention.

Reecrire un fichier EXISTANT exige l'empreinte relevee a sa lecture (`--expect-sha256`, le
champ `sha256` de verify_encoding.py) : s'il a change depuis -- un ajout du collaborateur dans
xwin, une autre ecriture --, refus, rien ecrit, rien sauvegarde. `--no-freshness-check`
renonce explicitement au controle. Chaque ecriture rend le `sha256` du fichier ecrit.

La sauvegarde de l'ancien contenu s'appelle `<fichier>.devkit.bak` : une copie `<fichier>.bak`
faite a la main n'est jamais touchee. `backup_replaced` dit si une sauvegarde precedente du
devkit existait, et vient d'etre remplacee (elle est glissante : une seule par fichier).
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import sys


# XWin refuse d'OUVRIR un source des que ligne physique depasse cette
# longueur -- le COMPILATEUR, lui, l'accepte (mesure : 347 caracteres
# compilent sans erreur). Un source non ouvrable coute plus cher qu'une
# erreur de compilation : elle, au moins, se voit tout de suite.
MAX_LINE = 251

# Types sans limite de longueur de ligne : la limite est celle de l'editeur sur un source,
# pas celle d'un fichier projet -- le standard livre une ligne `filtres=` de 282 caracteres
# dans `divalto modules communs.dhpt`, qui fonctionne (copie de verify_encoding.py).
TYPES_SANS_LIMITE_LIGNE = {'.dhpt'}


def ligne_limitee(path):
    """Vrai si le type du fichier impose la limite de MAX_LINE caracteres par ligne. Un
    suffixe de travail (`.new`, `.tmp`) est juge sur l'extension qui precede, comme dans
    verify_encoding.py."""
    racine, ext = os.path.splitext(path)
    ext = ext.lower()
    if ext in ('.new', '.tmp'):
        ext = os.path.splitext(racine)[1].lower()
    return ext not in TYPES_SANS_LIMITE_LIGNE

# Nom des sauvegardes que posent les scripts de ce skill. Un nom a eux, pour ne jamais
# toucher une copie `<fichier>.bak` faite a la main par le collaborateur ; il finit par
# `.bak`, donc une regle d'ignore `*.bak` (SVN, Git) s'y applique toujours.
SUFFIXE_SAUVEGARDE = '.devkit.bak'


def empreinte_fichier(path):
    """Empreinte SHA-256 des octets du fichier -- la meme que le `sha256` de verify_encoding.py."""
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def empreinte_sha256(valeur):
    """Type argparse de --expect-sha256 : 64 chiffres hexadecimaux, casse indifferente
    (Get-FileHash rend la meme empreinte en majuscules)."""
    v = valeur.strip().lower()
    if len(v) != 64 or any(c not in '0123456789abcdef' for c in v):
        raise argparse.ArgumentTypeError(
            "empreinte SHA-256 attendue : 64 caracteres hexadecimaux (recu %r)" % valeur)
    return v


def _utf8_residue_count(data):
    """Compte les sequences UTF-8 residuelles dans des octets censes etre ISO-8859-1
    (signature d'un mojibake : Latin-1 double-encode). Copie autonome de la meme
    heuristique que verify_encoding.find_utf8_residue (vendoring intra-skill : le
    script doit rester executable seul, sans import de son voisin)."""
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


def sequences_hors_latin1(data):
    """Les sequences UTF-8 valides d'un caractere hors de l'ISO-8859-1 (au-dela de U+00FF, U+FFFD
    excepte) : COPIE EXACTE de verify_encoding.py (un cas de test compare les arbres). Rend
    (nombre, [lignes])."""
    n, lignes = 0, []
    ligne, i, L = 1, 0, len(data)
    while i < L:
        b = data[i]
        if b == 0x0A:
            ligne += 1
        lon = 2 if 0xC4 <= b <= 0xDF else 3 if 0xE0 <= b <= 0xEF else 4 if 0xF0 <= b <= 0xF4 else 0
        if lon and data[i:i + lon] != b'\xef\xbf\xbd':
            try:
                data[i:i + lon].decode('utf-8')
                n += 1
                if not lignes or lignes[-1] != ligne:
                    lignes.append(ligne)
                i += lon
                continue
            except UnicodeDecodeError:
                pass
        i += 1
    return n, lignes


# `detect_encoding` et `detect_line_endings` sont des COPIES EXACTES de celles de
# verify_encoding.py (vendoring intra-skill, comme `_utf8_residue_count` : le script reste
# executable seul). Un cas de test compare les arbres syntaxiques : `verified` doit
# repondre a la meme question que le `valid` du verificateur.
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


def detect_line_endings(data):
    """Detecte le type de fins de ligne.

    Retourne 'CRLF', 'LF', 'mixed', ou 'none'. Un CR isole (non suivi de LF, dont le CR en
    trop d'un `CR CR LF`) n'est pas un CRLF : il rend 'mixed', comme dans les generateurs.
    """
    crlf_count = data.count(b'\r\n')
    # Compter les LF isoles (pas precedes de CR)
    lf_count = 0
    for i, b in enumerate(data):
        if b == 0x0A and (i == 0 or data[i - 1] != 0x0D):
            lf_count += 1
    cr_count = data.count(b'\r') - crlf_count

    if crlf_count == 0 and lf_count == 0 and cr_count == 0:
        return 'none'
    elif crlf_count > 0 and lf_count == 0 and cr_count == 0:
        return 'CRLF'
    elif crlf_count == 0 and lf_count > 0 and cr_count == 0:
        return 'LF'
    else:
        return 'mixed'


def relire_ecriture(path, attendu):
    """Relit le fichier ECRIT. Rend (mesures, issues).

    `mesures` = {encoding, line_endings, bytes}, pris sur le disque. `issues` = ce qui ne
    va pas, avec les controles du `valid` de verify_encoding.py (encodage, sequence UTF-8
    residuelle, BOM, fins de ligne, CRLF final, ligne physique > 251) -- plus la fidelite :
    le fichier relu doit etre, octet pour octet, celui que le script voulait ecrire. Le
    contenu a deja ete valide AVANT l'ecriture ; ce qui peut encore echouer ici, c'est
    l'ecriture elle-meme.
    """
    if not os.path.isfile(path):
        return ({"encoding": None, "line_endings": None, "bytes": None, "sha256": None},
                ["le fichier annonce ecrit est absent du disque : %s" % path])
    with open(path, 'rb') as f:
        raw = f.read()
    issues = []
    if raw != attendu:
        issues.append("le fichier relu n'est pas celui qui devait etre ecrit (%d octets "
                      "relus, %d voulus) : l'ecriture est incomplete ou alteree"
                      % (len(raw), len(attendu)))
    encoding = detect_encoding(raw)
    line_endings = detect_line_endings(raw)
    if encoding == 'utf-8':
        issues.append("Encodage UTF-8 detecte a la relecture -- doit etre ISO-8859-1")
    elif encoding == 'iso-8859-1':
        residue = _utf8_residue_count(raw)
        if residue:
            issues.append("%d sequence(s) UTF-8 residuelle(s) a la relecture (mojibake)"
                          % residue)
        hors = sequences_hors_latin1(raw)[0]
        if hors:
            issues.append("%d sequence(s) UTF-8 d'un caractere hors ISO-8859-1 a la relecture"
                          % hors)
    if line_endings == 'LF':
        issues.append("Fins de ligne LF a la relecture -- doit etre CRLF")
    elif line_endings == 'mixed':
        issues.append("Fins de ligne mixtes (LF nu ou CR isole) a la relecture -- doit etre "
                      "100% CRLF")
    if raw[:3] == b'\xef\xbb\xbf':
        issues.append("BOM UTF-8 en debut de fichier a la relecture")
    if raw and not raw.endswith(b'\r\n'):
        issues.append("Pas de CRLF final a la relecture -- Erreur 135 a la compilation")
    physical = raw.replace(b'\r\n', b'\n').split(b'\n')
    longs = ([i + 1 for i, ln in enumerate(physical) if len(ln) > MAX_LINE]
             if ligne_limitee(path) else [])
    if longs:
        issues.append("%d ligne(s) physique(s) > %d caracteres a la relecture (XWin refuse "
                      "d'ouvrir le source)" % (len(longs), MAX_LINE))
    return ({"encoding": encoding, "line_endings": line_endings, "bytes": len(raw),
             "sha256": hashlib.sha256(raw).hexdigest()}, issues)


def set_hidden_windows(path):
    """Pose l'attribut 'cache' Windows sur le backup (no-op hors Windows ; jamais bloquant)."""
    if os.name != 'nt':
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetFileAttributesW(str(path), 0x02)  # FILE_ATTRIBUTE_HIDDEN
    except Exception:
        pass


def obstacle_ecriture(path):
    """Ce qui empeche de reecrire `path` en place, ou None (copie dans convert_file.py). Un
    fichier en lecture seule refuse l'ecriture ; sous Windows, un fichier cache refuse d'etre
    recree (`wb`). Sans ce controle, la sauvegarde etait remplacee, puis l'ecriture sortait en
    trace Python."""
    if not os.access(path, os.W_OK):
        return "en lecture seule"
    if os.name == 'nt':
        try:
            import ctypes
            attrs = ctypes.windll.kernel32.GetFileAttributesW(str(path))
            if attrs != -1 and attrs & 0x02:
                return "cache (attribut Windows)"
        except Exception:
            pass
    return None


def normalize_line_endings(text):
    """Normalise les fins de ligne en CRLF. Un CR en trop devant une fin de ligne (`CR CR LF`)
    est retire : la ligne garde sa place (meme regle que convert_file.py). Un CR seul ailleurs
    reste une fin de ligne."""
    # D'abord uniformiser en LF, puis convertir en CRLF
    text = re.sub('\r+\n', '\n', text).replace('\r', '\n')
    text = text.replace('\n', '\r\n')
    return text


def write_diva_file(path, content, create_backup=True, attendu_sha256=None,
                    controle_fraicheur=True):
    """Ecrit le contenu en ISO-8859-1 + CRLF.

    write_file CREE ou REECRIT le fichier en entier. Pour reecrire un fichier existant, il
    exige l'empreinte relevee a sa lecture (`attendu_sha256`), sauf `controle_fraicheur`
    faux ; puis il fait une sauvegarde `<fichier>.devkit.bak` (cachee sous Windows, glissante)
    et signale un avertissement : pour une modification CIBLEE, utiliser patch_file.py.
    """
    # Normaliser les fins de ligne
    content = normalize_line_endings(content)

    # S'assurer que le fichier termine par CRLF
    if content and not content.endswith('\r\n'):
        content += '\r\n'

    # Le caractere de remplacement U+FFFD vient d'un affichage qui n'a pas su lire un accent
    # ISO-8859-1, jamais du fichier (il n'est pas encodable) : dire la vraie cause plutot que
    # « caractere non encodable ».
    if chr(0xFFFD) in content:
        print("Erreur: le contenu porte le caractere de remplacement U+FFFD -- ecriture ANNULEE, "
              "rien ecrit. Il vient d'un affichage qui n'a pas su lire un accent ISO-8859-1 "
              "(outil de lecture, Grep, cat), pas du fichier : relire le texte exact avec "
              "extract_lines.py (fichier UTF-8), et ne pas retablir un accent de memoire.",
              file=sys.stderr)
        return None

    # Garde-fou longueur de ligne. write_file ECRIT LE FICHIER ENTIER : chaque ligne
    # est de notre fait, donc le critere est ABSOLU (refus), la ou patch_file.py le
    # traite en cumulatif -- il n'impute que ce que le patch introduit dans un fichier
    # preexistant. Comptage BRUT : tabulation = 1, fin de ligne exclue.
    longs = [i + 1 for i, ln in enumerate(content.split('\r\n'))
             if len(ln) > MAX_LINE and ligne_limitee(path)]
    if longs:
        print(f"Erreur: {len(longs)} ligne(s) depassent {MAX_LINE} caracteres "
              f"(ligne(s) {', '.join(str(x) for x in longs[:5])}) -- ecriture ANNULEE. "
              f"XWin refuserait d'OUVRIR le fichier, alors que le compilateur l'accepte. "
              f"Couper avec le caractere de continuation '\\' en fin de ligne : chaque "
              f"fragment redevient une ligne physique legale.", file=sys.stderr)
        return None

    # Encoder en ISO-8859-1
    try:
        encoded = content.encode('iso-8859-1')
    except UnicodeEncodeError as e:
        print(f"Erreur: caractere non encodable en ISO-8859-1: {e}", file=sys.stderr)
        return None

    # Garde-fou anti-mojibake : des sequences UTF-8 residuelles dans les octets ISO-8859-1
    # signifient que le contenu etait deja corrompu en amont (double-encodage) -> refuser
    # d'ecrire la corruption plutot que de la propager silencieusement.
    residue = _utf8_residue_count(encoded)
    if residue:
        print(f"Erreur: {residue} sequence(s) UTF-8 residuelle(s) detectee(s) dans le contenu "
              f"(mojibake / double-encodage) -- ecriture annulee. Verifier la source du contenu "
              f"(le pipe transporte-t-il bien de l'UTF-8 propre ?).", file=sys.stderr)
        return None
    hors, lignes_hors = sequences_hors_latin1(encoded)
    if hors:
        print(f"Erreur: {hors} sequence(s) UTF-8 d'un caractere hors ISO-8859-1 dans le contenu "
              f"(ligne(s) {', '.join(str(x) for x in lignes_hors[:5])}) : un texte deja passe par "
              f"un mauvais decodage -- ecriture annulee. Ressaisir ces caracteres.", file=sys.stderr)
        return None

    # Le compagnon `<nom>_base.dhsf` (ou `.dhsi`) d'une surcharge est la copie du standard : on
    # ne le reecrit jamais, quelle que soit l'option (on ne touche pas au standard). Le creer, quand il manque, reste permis.
    if os.path.exists(path) and os.path.basename(path).lower().endswith(('_base.dhsf', '_base.dhsi')):
        print(f"Erreur: {os.path.basename(path)} est le compagnon _base d'une surcharge : la copie du "
              f"standard sur laquelle elle a ete construite. On ne le reecrit jamais -- l'horodatage "
              f"de sa premiere ligne est celui que la surcharge garde dans date_modif_base. "
              f"Modifier le masque de surcharge. Rien ecrit.", file=sys.stderr)
        return None

    # Controle de fraicheur, AVANT toute sauvegarde ou ecriture : un refus ne touche a rien.
    # Reecrire en entier un fichier existant efface tout ce qui y a ete fait depuis sa
    # lecture (un ajout du collaborateur dans xwin, une autre ecriture) : l'empreinte relevee
    # a la lecture est exigee, sauf renoncement explicite. La lecture et l'ecriture restent
    # deux moments distincts : quelques millisecondes separent ce controle de l'ecriture.
    if os.path.exists(path):
        if controle_fraicheur:
            if attendu_sha256 is None:
                print(f"Erreur: {path} existe deja -- ecriture ANNULEE, rien ecrit, rien "
                      f"sauvegarde. Pour le REECRIRE en entier, donner l'empreinte relevee au "
                      f"moment de sa lecture : --expect-sha256 <empreinte> (champ `sha256` de "
                      f"verify_encoding.py, lance quand on lit le fichier, pas au moment "
                      f"d'ecrire). S'il a change depuis, l'ecriture sera refusee au lieu "
                      f"d'effacer ce changement. Pour modifier une partie du fichier : "
                      f"patch_file.py. Pour l'ecraser sciemment sans ce controle : "
                      f"--no-freshness-check.", file=sys.stderr)
                return None
            try:
                actuelle = empreinte_fichier(path)
            except OSError as e:
                print(f"Erreur: lecture de {path} impossible pour le controle de fraicheur "
                      f"({e}) -- ecriture ANNULEE, rien ecrit.", file=sys.stderr)
                return None
            if actuelle != attendu_sha256:
                print(f"Erreur: {path} a change depuis sa lecture (empreinte relevee "
                      f"{attendu_sha256[:12]}..., actuelle {actuelle[:12]}...) -- ecriture "
                      f"ANNULEE, rien ecrit, rien sauvegarde. Relire le fichier et refaire la "
                      f"modification sur sa version actuelle, ou le modifier en place avec "
                      f"patch_file.py.", file=sys.stderr)
                return None
    elif attendu_sha256 is not None:
        print(f"Erreur: {path} n'existe pas, alors qu'une empreinte de lecture est donnee "
              f"(--expect-sha256) : il a ete supprime ou deplace depuis sa lecture -- rien "
              f"ecrit. Verifier le chemin ; pour creer le fichier, relancer sans "
              f"--expect-sha256.", file=sys.stderr)
        return None

    # Creer le repertoire parent si necessaire
    parent = os.path.dirname(path)
    if parent and not os.path.exists(parent):
        os.makedirs(parent, exist_ok=True)

    # Si on ecrase un fichier existant : sauvegarde + avertissement
    backup = None
    backup_replaced = False
    warning = None
    if os.path.exists(path):
        # AVANT la sauvegarde : un fichier qu'on ne pourra pas reecrire ne doit pas lui faire
        # perdre la sienne.
        obstacle = obstacle_ecriture(path)
        if obstacle:
            print(f"Erreur: {path} est {obstacle} : il ne peut pas etre reecrit -- ecriture "
                  f"ANNULEE, rien ecrit, sauvegarde precedente intacte. Lever cet attribut "
                  f"(proprietes du fichier), puis relancer.", file=sys.stderr)
            return None
        warning = ("Fichier existant reecrit en entier. Pour une modification ciblee "
                   "(preserver le reste du fichier), utiliser patch_file.py.")
        if create_backup:
            backup = path + SUFFIXE_SAUVEGARDE
            try:
                backup_replaced = os.path.exists(backup)
                if backup_replaced:
                    os.remove(backup)
                shutil.copy2(path, backup)
                set_hidden_windows(backup)
            except Exception as e:
                # REFUS, pas un simple avertissement : ecraser un fichier existant apres
                # avoir PERDU le filet de securite est precisement le scenario destructeur
                # que le backup existe pour couvrir. patch_file.py refuse dans la meme
                # situation -- write_file ecrasait quand meme et rapportait exit 0.
                print(f"Erreur: backup impossible ({e}) -- ecriture ANNULEE, le fichier "
                      f"existant est intact. Liberer/reparer le dossier, ou assumer le "
                      f"risque explicitement avec --no-backup.", file=sys.stderr)
                sys.exit(1)

    # Ecrire en mode binaire pour controler exactement les octets
    with open(path, 'wb') as f:
        f.write(encoded)

    # Relire : les champs qui decrivent le fichier se lisent SUR le fichier. Ils etaient
    # des litteraux ("iso-8859-1", "CRLF") et la taille du buffer -- vrais par
    # construction, y compris quand l'ecriture avait produit autre chose.
    mesures, issues = relire_ecriture(path, encoded)
    return {
        "path": os.path.abspath(path),
        "encoding": mesures["encoding"],
        "line_endings": mesures["line_endings"],
        "bytes": mesures["bytes"],
        "sha256": mesures["sha256"],
        "backup": (os.path.abspath(backup) if backup else None),
        "backup_replaced": backup_replaced,
        "warning": warning,
        "verified": not issues,
        "issues": issues,
    }


def main():
    # Sortie en UTF-8 (stdout + stderr) : sinon print() encode avec la console (cp1252 sur
    # Windows) et les caracteres non-ASCII (chemin accentue, warning...) cassent un
    # json.loads(utf-8) cote appelant. Meme garde-fou que read_isam.py.
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure") and (_stream.encoding or "").lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Ecrit du contenu dans un fichier Divalto en ISO-8859-1 + CRLF"
    )
    parser.add_argument("--path", required=True, help="Chemin du fichier a ecrire")
    parser.add_argument("--content", help="Contenu a ecrire (texte)")
    parser.add_argument("--content-file", help="Lire le contenu depuis un fichier UTF-8 (evite le quoting PowerShell et le BOM ; voie privilegiee sous PowerShell)")
    parser.add_argument("--stdin", action="store_true", help="Lire le contenu depuis stdin (UTF-8)")
    parser.add_argument("--no-backup", action="store_true",
                        help="Ne pas creer de sauvegarde <fichier>.devkit.bak si le fichier existe")
    fraicheur = parser.add_mutually_exclusive_group()
    fraicheur.add_argument("--expect-sha256", type=empreinte_sha256, metavar="EMPREINTE",
                           help="Empreinte SHA-256 du fichier relevee a sa lecture (champ `sha256` "
                                "de verify_encoding.py). OBLIGATOIRE pour reecrire un fichier "
                                "existant : s'il a change depuis, refus, rien ecrit.")
    fraicheur.add_argument("--no-freshness-check", action="store_true",
                           help="Reecrire un fichier existant SANS controler qu'il n'a pas change "
                                "depuis sa lecture. A vos risques : un ajout fait entre-temps est perdu.")

    args = parser.parse_args()

    if args.content_file is not None:
        # Lire depuis un fichier UTF-8 (utf-8-sig -> BOM eventuel supprime). Evite le
        # quoting PowerShell (guillemets absorbes) et le decodage console -- voie privilegiee.
        # newline='' : les fins de ligne arrivent telles quelles a normalize_line_endings (le
        # mode texte changeait le CR en trop d'un `CR CR LF` en ligne vide).
        try:
            with open(args.content_file, 'r', encoding='utf-8-sig', newline='') as _cf:
                content = _cf.read()
        except OSError as e:
            print(f"Erreur: --content-file illisible : {e}", file=sys.stderr)
            sys.exit(1)
        except UnicodeDecodeError as e:
            print(f"Erreur: --content-file n'est pas de l'UTF-8 valide : {e}", file=sys.stderr)
            sys.exit(1)
    elif args.stdin:
        # Lire les octets bruts et decoder explicitement en UTF-8. sys.stdin.read()
        # decoderait avec l'encodage console (cp1252 sur poste Windows) -> mojibake
        # silencieux sur un contenu UTF-8 pipe (heredoc bash, contenu genere, Get-Content).
        # Un contenu non-UTF-8 leve UnicodeDecodeError -> echec BRUYANT, pas de corruption.
        try:
            content = sys.stdin.buffer.read().decode('utf-8-sig')  # -sig : strippe un BOM de tete pipe (cf. #262)
        except UnicodeDecodeError as e:
            print(f"Erreur: stdin n'est pas de l'UTF-8 valide (offset {e.start}) : {e}. "
                  f"Piper de l'UTF-8, ou passer le contenu via --content-file.", file=sys.stderr)
            sys.exit(1)
    elif args.content is not None:
        content = args.content
    else:
        print("Erreur: --content, --content-file ou --stdin requis", file=sys.stderr)
        sys.exit(1)

    result = write_diva_file(args.path, content, create_backup=not args.no_backup,
                             attendu_sha256=args.expect_sha256,
                             controle_fraicheur=not args.no_freshness_check)
    if result is None:
        sys.exit(1)

    print(json.dumps(result, ensure_ascii=False, indent=2))

    # Le code de sortie suit le verdict de la relecture, comme convert_file.py.
    if not result["verified"]:
        print("Erreur: le fichier ecrit ne passe pas la relecture :", file=sys.stderr)
        for issue in result["issues"]:
            print("  - %s" % issue, file=sys.stderr)
        if result["backup"]:
            print("  La version precedente du fichier est dans : %s" % result["backup"],
                  file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
