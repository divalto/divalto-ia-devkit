#!/usr/bin/env python3
"""Convertit un fichier vers ISO-8859-1 + CRLF.

Detecte l'encodage actuel (UTF-8 ou ISO-8859-1) et les fins de ligne,
puis convertit si necessaire. Cree une sauvegarde `<fichier>.devkit.bak` avant modification
(une copie `<fichier>.bak` faite a la main n'est jamais touchee).

Un source DIVA qui MELE les deux encodages -- des accents enregistres en UTF-8 a cote
d'accents Latin-1 -- est repare sequence par sequence : chaque sequence UTF-8 d'un caractere
Latin-1 redevient son octet, rien d'autre ne bouge, jamais de decodage global. `--apercu`
rend les lignes touchees (avant, apres) sans rien ecrire.
Un CR en trop devant une fin de ligne (`CR CR LF`) est retire : la ligne garde sa place.
Seuls les sources DIVA sont convertis : tout autre fichier est refuse, intact -- un markdown est
en UTF-8 par nature, et s'il porte un octet faux, il se corrige dans l'autre sens.

Usage:
    py scripts/convert_file.py --path "chemin/fichier.dhsp" [--apercu]
    py scripts/convert_file.py --path "chemin/fichier.dhsp" --no-backup

Sortie JSON: {path, backup, backup_replaced, original_encoding, original_line_endings,
             converted, verified}
             + {sequences_reparees, lignes_reparees, reparations[]} quand un mojibake mele est
               repare (reparations : 20 lignes au plus, {ligne, avant, apres}) ;
             + {cr_en_trop} quand des CR en trop sont retires, {cr_seuls_en_fin_de_ligne} quand
               un CR seul devient une fin de ligne (une ligne de plus) ; {apercu: true} ;
             + {issues, hint} quand `verified` est faux pour une raison que la
             conversion ne peut pas reparer (double encodage restant, caractere deja perdu,
             caractere hors Latin-1, ligne > 251 caracteres)
Exit codes: 0 = succes, 1 = erreur utilisateur, 2 = erreur interne
"""

import argparse
import json
import os
import re
import shutil
import sys

# Reutiliser les fonctions de detection de verify_encoding
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
from verify_encoding import (detect_encoding, detect_line_endings, sequences_hors_latin1,
                             apercu_lignes, DIVA_TEXT_EXTENSIONS)

# Nom des sauvegardes que posent les scripts de ce skill (copie de write_file.py, vendoring
# intra-skill). Un nom a eux, pour ne jamais toucher une copie `<fichier>.bak` faite a la
# main par le collaborateur ; il finit par `.bak`, donc une regle d'ignore `*.bak` s'applique.
SUFFIXE_SAUVEGARDE = '.devkit.bak'

# Lignes rendues par l'apercu d'une reparation (le compte total est toujours rendu).
MAX_REPARATIONS = 20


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
    """Ce qui empeche de reecrire `path` en place, ou None (copie de write_file.py). Un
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


def _utf8_residue_count(data):
    """Compte les sequences UTF-8 residuelles dans des octets censes etre ISO-8859-1
    (signature d'un mojibake : Latin-1 double-encode). Copie autonome de la meme
    heuristique que verify_encoding.find_utf8_residue (vendoring intra-skill)."""
    n = 0
    i = 0
    total = len(data)
    while i < total:
        b = data[i]
        if b in (0xC2, 0xC3) and i + 1 < total and 0x80 <= data[i + 1] <= 0xBF:
            n += 1
            i += 2
            continue
        if b == 0xEF and i + 2 < total and data[i + 1] == 0xBF and data[i + 2] == 0xBD:
            n += 1
            i += 3
            continue
        i += 1
    return n


def reparer_mojibake(data):
    """Ramene chaque sequence UTF-8 d'un caractere Latin-1 (0xC2/0xC3 + continuation, le critere
    de `_utf8_residue_count`) a son octet ; tout le reste est recopie tel quel. Rend (octets,
    reparations, sequences, lignes) : `reparations` = les MAX_REPARATIONS premieres lignes
    touchees, {ligne, avant, apres}. Un U+FFFD (0xEF 0xBF 0xBD) n'est pas repare : le caractere
    d'origine est perdu. Aucun octet 0x0A n'est touche : les numeros de ligne ne bougent pas."""
    out = bytearray()
    touchees = []
    n, ligne, i, total = 0, 1, 0, len(data)
    while i < total:
        b = data[i]
        if b in (0xC2, 0xC3) and i + 1 < total and 0x80 <= data[i + 1] <= 0xBF:
            out.append(((b & 0x1F) << 6) | (data[i + 1] & 0x3F))
            n += 1
            if not touchees or touchees[-1] != ligne:
                touchees.append(ligne)
            i += 2
            continue
        if b == 0x0A:
            ligne += 1
        out.append(b)
        i += 1
    avant, apres = data.split(b'\n'), bytes(out).split(b'\n')
    reparations = [{"ligne": k,
                    "avant": avant[k - 1].rstrip(b'\r').decode('iso-8859-1'),
                    "apres": apres[k - 1].rstrip(b'\r').decode('iso-8859-1')}
                   for k in touchees[:MAX_REPARATIONS]]
    return bytes(out), reparations, n, len(touchees)


def normaliser_fins_de_ligne(text):
    """Fins de ligne en CRLF. Un CR en trop devant une fin de ligne (`CR CR LF`) est RETIRE : la
    ligne garde sa place et sa numerotation. Un CR seul ailleurs reste une fin de ligne (fichier
    en fins de ligne CR) -- compte, car il ajoute une ligne. Rend (texte, CR en trop retires, CR
    seuls changes en fin de ligne)."""
    cr_en_trop = sum(len(m.group(0)) - 2 for m in re.finditer('\r\r+\n', text))
    text = re.sub('\r+\n', '\n', text)
    cr_seuls = text.count('\r')
    text = text.replace('\r', '\n')
    return text.replace('\n', '\r\n'), cr_en_trop, cr_seuls


# XWin refuse d'OUVRIR un source des qu'une ligne physique depasse cette longueur. Meme
# borne que verify_encoding.py : `verified` doit repondre a la meme question que `valid`.
MAX_LINE = 251

HINT_LIGNE_LONGUE = (
    "Une conversion d'encodage ne raccourcit pas une ligne : couper chaque ligne trop "
    "longue avec le caractere de continuation '\\' en fin de ligne (patch_file.py), puis "
    "re-verifier avec verify_encoding.py.")

HINT_CARACTERE_PERDU = (
    "Un U+FFFD (EF BF BD) marque un caractere deja perdu par un decodage anterieur : rien ne "
    "dit lequel. Le ressaisir a la ligne indiquee : patch_file.py (ancre unique) dans un "
    "source, ou dans le code [diva] d'un masque ; dans la description d'un masque ou dans un "
    "dictionnaire, que patch_file refuse, dans XWin.")

HINT_PAS_DIVA = (
    "Conversion et reparation reservees aux sources DIVA (ISO-8859-1). Un markdown (RETEX, "
    "catalogue) est en UTF-8 et doit le rester ; s'il porte un octet faux, il se corrige dans "
    "l'autre sens : c'est l'octet Latin-1 isole qui est faux, pas les sequences UTF-8. Ce skill "
    "ne le traite pas ; pour un RETEX, le skill pushing-retex-to-github donne la position du "
    "premier octet a corriger.")


# Types sans limite de longueur de ligne : la limite est celle de l'editeur sur un source,
# pas celle d'un fichier projet -- le standard livre une ligne `filtres=` de 282 caracteres
# dans `divalto modules communs.dhpt`, qui fonctionne (copie de verify_encoding.py).
TYPES_SANS_LIMITE_LIGNE = {'.dhpt'}


def _extension(path):
    """L'extension jugee : un suffixe de travail (`.new`, `.tmp`) l'est sur celle qui precede."""
    racine, ext = os.path.splitext(path)
    ext = ext.lower()
    if ext in ('.new', '.tmp'):
        ext = os.path.splitext(racine)[1].lower()
    return ext


def _lignes_longues(data, path):
    """Numeros des lignes physiques de plus de MAX_LINE caracteres (comptage brut) ; aucune
    pour un type sans limite (suffixe de travail juge sur l'extension qui precede)."""
    if _extension(path) in TYPES_SANS_LIMITE_LIGNE:
        return []
    physical = data.replace(b'\r\n', b'\n').split(b'\n')
    return [i + 1 for i, ln in enumerate(physical) if len(ln) > MAX_LINE]


def _issue_lignes_longues(longues):
    return ("%d ligne(s) physique(s) > %d caracteres (XWin refuse d'ouvrir le source) : "
            "ligne(s) %s" % (len(longues), MAX_LINE, ", ".join(str(n) for n in longues[:5])))


HINT_DOUBLE_ENCODAGE = (
    "Une sequence d'un caractere Latin-1 reste apres la reparation : le texte avait ete encode "
    "deux fois. Relancer convert_file.py (--apercu d'abord) : chaque passe defait un encodage.")

HINT_HORS_LATIN1 = (
    "Un caractere hors ISO-8859-1 (apostrophe typographique, oe, tiret long...) n'a pas d'octet "
    "Latin-1 : le remplacer par un equivalent (', oe, -) a la ligne indiquee : patch_file.py dans "
    "un source ou dans le code [diva] d'un masque ; ailleurs, dans XWin.")


def _residu_par_sorte(data):
    """Les sequences de `_utf8_residue_count`, par sorte : ([lignes d'une sequence d'un caractere
    Latin-1 0xC2/0xC3], [lignes d'un U+FFFD]) -- l'une se repare encore, l'autre jamais."""
    latin1, perdus = [], []
    ligne, i, total = 1, 0, len(data)
    while i < total:
        b = data[i]
        if b == 0x0A:
            ligne += 1
        elif b in (0xC2, 0xC3) and i + 1 < total and 0x80 <= data[i + 1] <= 0xBF:
            latin1.append(ligne)
            i += 2
            continue
        elif b == 0xEF and data[i + 1:i + 3] == b'\xbf\xbd':
            perdus.append(ligne)
            i += 3
            continue
        i += 1
    return latin1, perdus


def _restes(data, path):
    """Ce qui laisse le fichier invalide apres conversion, et quoi faire : (issues, hints)."""
    issues, hints = [], []
    latin1, perdus = _residu_par_sorte(data)
    if latin1:
        issues.append("%d sequence(s) d'un caractere Latin-1 encore presente(s) (double encodage "
                      "probable) : ligne(s) %s" % (len(latin1), apercu_lignes(sorted(set(latin1)))))
        hints.append(HINT_DOUBLE_ENCODAGE)
    if perdus:
        issues.append("%d U+FFFD (caractere deja perdu, non reparable) : ligne(s) %s"
                      % (len(perdus), apercu_lignes(sorted(set(perdus)))))
        hints.append(HINT_CARACTERE_PERDU)
    hors, lignes_hors = sequences_hors_latin1(data)
    if hors:
        issues.append("%d sequence(s) UTF-8 d'un caractere hors ISO-8859-1 : ligne(s) %s"
                      % (hors, apercu_lignes(lignes_hors)))
        hints.append(HINT_HORS_LATIN1)
    longues = _lignes_longues(data, path)
    if longues:
        issues.append(_issue_lignes_longues(longues))
        hints.append(HINT_LIGNE_LONGUE)
    return issues, hints


def convert_file(path, create_backup=True, apercu=False):
    """Convertit un fichier vers ISO-8859-1 + CRLF ; avec `apercu`, rend ce qui serait fait sans
    rien ecrire."""
    if not os.path.exists(path):
        print(f"Erreur: fichier non trouve: {path}", file=sys.stderr)
        return None

    # Lire les donnees brutes
    with open(path, 'rb') as f:
        data = f.read()

    original_encoding = detect_encoding(data)
    original_line_endings = detect_line_endings(data)
    base = {
        "path": os.path.abspath(path),
        "backup": None,
        "backup_replaced": False,
        "original_encoding": original_encoding,
        "original_line_endings": original_line_endings,
    }
    if apercu:
        base["apercu"] = True

    # Ce skill ne convertit que les sources DIVA : un markdown est en
    # UTF-8 par nature, et le passer en Latin-1 le rend illisible a qui le lit (le RETEX).
    ext = _extension(path)
    if ext not in DIVA_TEXT_EXTENSIONS:
        return dict(base, converted=False, verified=False,
                    issues=["%s n'est pas un source DIVA (extension %s) : rien converti, fichier "
                            "intact" % (os.path.basename(path), ext or "(aucune)")],
                    hint=HINT_PAS_DIVA)

    # Un mojibake MELE -- des sequences UTF-8 a cote d'octets Latin-1, donc pas de l'UTF-8
    # valide : on le repare sequence par sequence. Un decodage global serait faux dans les deux
    # sens (cp1252 ou Latin-1 decodent tout ; un re-encodage global abime les accents justes pour
    # reparer les autres).
    reparation = {}
    if original_encoding == 'iso-8859-1' and _utf8_residue_count(data):
        data, reparations, nb, nb_lignes = reparer_mojibake(data)
        if nb:
            reparation = {"sequences_reparees": nb, "lignes_reparees": nb_lignes,
                          "reparations": reparations}

    # Verifier si conversion necessaire
    needs_encoding_fix = original_encoding == 'utf-8'
    needs_line_ending_fix = original_line_endings in ('LF', 'mixed')
    has_bom = data[:3] == b'\xef\xbb\xbf'
    needs_final_crlf = len(data) > 0 and not data.endswith(b'\r\n')

    if not (needs_encoding_fix or needs_line_ending_fix or has_bom or needs_final_crlf
            or reparation):
        # Rien a convertir... mais le fichier peut tout de meme rester invalide : un U+FFFD
        # (caractere perdu, que rien ne repare), un caractere hors Latin-1, une ligne > 251. On
        # le DIT, au lieu de certifier a tort -- sinon "verify detecte -> convert corrige" boucle.
        issues, hints = _restes(data, path)
        if issues:
            return dict(base, converted=False, verified=False, issues=issues, hint=" ".join(hints))
        return dict(base, converted=False, verified=True)

    # Decoder le contenu
    try:
        if has_bom:
            text = data[3:].decode('utf-8' if needs_encoding_fix else 'iso-8859-1')
        elif needs_encoding_fix:
            text = data.decode('utf-8')
        else:
            text = data.decode('iso-8859-1')
    except (UnicodeDecodeError, UnicodeEncodeError) as e:
        print(f"Erreur de decodage: {e}", file=sys.stderr)
        return None

    # Normaliser les fins de ligne en CRLF (CR en trop retire)
    text, cr_en_trop, cr_seuls = normaliser_fins_de_ligne(text)
    if cr_en_trop:
        reparation["cr_en_trop"] = cr_en_trop
    if cr_seuls:
        reparation["cr_seuls_en_fin_de_ligne"] = cr_seuls

    # Garantir un CRLF final (son absence provoque l'Erreur 135)
    if text and not text.endswith('\r\n'):
        text += '\r\n'

    # Encoder en ISO-8859-1. Un fichier en UTF-8 qui porte un caractere hors Latin-1 (un U+FFFD
    # laisse par une lecture ratee, une apostrophe typographique) ne se convertit pas : on dit
    # lesquels et ou, en JSON, rien ecrit.
    hors = [(n, c) for n, ligne in enumerate(text.split('\r\n'), 1) for c in ligne if ord(c) > 0xFF]
    if hors:
        perdu = any(c == '�' for _n, c in hors)
        return dict(base, converted=False, verified=False, **reparation,
                    issues=["%d caractere(s) hors ISO-8859-1%s : ligne(s) %s -- rien converti"
                            % (len(hors), " (dont U+FFFD, caractere deja perdu)" if perdu else "",
                               apercu_lignes(sorted({n for n, _c in hors})))],
                    hint=" ".join([HINT_HORS_LATIN1] + ([HINT_CARACTERE_PERDU] if perdu else [])))
    encoded = text.encode('iso-8859-1')

    if apercu:
        # Rien n'est ecrit, rien n'est sauvegarde : ce qui serait fait, et ce qui resterait.
        resultat = dict(base, converted=False, verified=None, **reparation)
        issues, hints = _restes(encoded, path)
        if issues:
            resultat["issues"] = issues
            resultat["hint"] = " ".join(hints)
        return resultat

    # AVANT la sauvegarde : un fichier qu'on ne pourra pas reecrire ne doit pas lui faire perdre
    # la sienne. Refus en JSON, comme les autres refus de ce script.
    obstacle = obstacle_ecriture(path)
    if obstacle:
        return dict(base, converted=False, verified=False, **reparation,
                    issues=["%s est %s : il ne peut pas etre reecrit -- rien converti, fichier et "
                            "sauvegarde precedente intacts" % (os.path.basename(path), obstacle)],
                    hint="Lever cet attribut (proprietes du fichier), puis relancer.")

    # Creer la sauvegarde (glissante : une seule par fichier, `backup_replaced` le dit)
    backup_path = None
    backup_replaced = False
    if create_backup:
        backup_path = path + SUFFIXE_SAUVEGARDE
        try:
            backup_replaced = os.path.exists(backup_path)
            if backup_replaced:
                os.remove(backup_path)
            shutil.copy2(path, backup_path)
        except OSError as e:
            return dict(base, converted=False, verified=False, **reparation,
                        issues=["sauvegarde impossible (%s) -- rien converti, fichier intact" % e],
                        hint="Liberer ou reparer la sauvegarde, ou assumer le risque "
                             "explicitement avec --no-backup.")
        set_hidden_windows(backup_path)

    # Ecrire le fichier converti
    with open(path, 'wb') as f:
        f.write(encoded)

    # Verifier le resultat
    with open(path, 'rb') as f:
        result_data = f.read()

    result_encoding = detect_encoding(result_data)
    result_line_endings = detect_line_endings(result_data)
    final_crlf_ok = (len(result_data) == 0) or result_data.endswith(b'\r\n')
    # Le residu mojibake, les caracteres hors Latin-1 et la regle des 251 entrent dans le
    # verdict : sinon `verified` ne signifie pas la meme chose que le `valid` de verify_encoding,
    # et le skill se contredit lui-meme.
    issues, hints = _restes(result_data, path)
    verified = (result_encoding in ('iso-8859-1', 'us-ascii')
                and result_line_endings in ('CRLF', 'none')
                and final_crlf_ok
                and not issues)

    resultat = dict(base, backup=os.path.abspath(backup_path) if backup_path else None,
                    backup_replaced=backup_replaced, converted=True, verified=verified,
                    **reparation)
    if issues:
        resultat["issues"] = issues
        resultat["hint"] = " ".join(hints)
    return resultat


def main():
    # Sortie en UTF-8 (stdout + stderr) : sinon print() encode avec la console (cp1252 sur
    # Windows) et les caracteres non-ASCII cassent un json.loads(utf-8) cote appelant.
    # Meme garde-fou que read_isam.py.
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure") and (_stream.encoding or "").lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Convertit un fichier vers ISO-8859-1 + CRLF"
    )
    parser.add_argument("--path", required=True, help="Chemin du fichier a convertir")
    parser.add_argument("--no-backup", action="store_true",
                        help="Ne pas creer de sauvegarde <fichier>.devkit.bak")
    parser.add_argument("--apercu", action="store_true",
                        help="Rendre ce qui serait fait (lignes reparees, avant/apres) sans "
                             "rien ecrire")

    args = parser.parse_args()
    result = convert_file(args.path, create_backup=not args.no_backup, apercu=args.apercu)

    if result is None:
        sys.exit(1)

    print(json.dumps(result, ensure_ascii=False, indent=2))

    # Le code de sortie doit refleter le verdict : sortir 0 sur un fichier encore invalide
    # laissait l'appelant croire la reparation faite (workflow "verify -> convert" en boucle).
    # Un apercu sort en 0 s'il ne reste rien d'irreparable.
    if result.get("verified") is False or (args.apercu and result.get("issues")):
        sys.exit(1)


if __name__ == "__main__":
    main()
