#!/usr/bin/env python3
"""patch_file.py -- Edition chirurgicale d'un fichier texte Divalto (ISO-8859-1 + CRLF).

Modifie un fichier EXISTANT ligne a ligne SANS toucher au reste, en preservant
l'encodage ISO-8859-1 et les fins de ligne CRLF. C'est la voie recommandee pour
MODIFIER un fichier (write_file.py, lui, CREE ou reecrit le fichier en entier).

Operations (--op) :
  insert   : insere du contenu (par --anchor, ou par --line N + --expect-content + --position)
  prepend  : insere en tete de fichier
  append   : insere en fin de fichier
  replace  : remplace la/les ligne(s) ciblee(s) (--anchor, ou --line N / --line-range A:B + --expect-content)
             Une ancre qui trouve des lignes DIFFERENTES est refusee : replace les remplacerait
             toutes par le meme contenu. Pour changer un texte dans chaque ligne : substitute.
  delete   : supprime la/les ligne(s) (--anchor, ou --line N / --line-range A:B + --expect-content)
             replace et delete avec --anchor + --end-anchor : un BLOC, de la ligne de l'ancre a la
             premiere ligne suivante qui commence par le repere de fin (ex. une procedure entiere,
             --end-anchor endp), sans recopier l'ancien texte. Refus si le bloc contient une autre
             declaration de procedure ou de fonction.
  substitute : remplace un TEXTE (une partie de ligne ou un bloc de plusieurs lignes) repere par
             son contenu (--find / --find-file), qui doit apparaitre exactement --expect fois
             (defaut 1) ; sinon refus, rien ecrit. Avec --regex : --find est une expression
             reguliere Python (^ et $ = debut et fin de LIGNE) ; le contenu de remplacement
             n'admet que \\1..\\99, \\g<nom> et \\\\ (antislash litteral). Chaque occurrence est
             rendue dans "occurrences" (ligne, avant, apres) : relire avec --dry-run.

Masque (.dhsf, .dhsi) : toutes les operations sont admises sans --force-structured dans sa zone de
  code propre, entre `[diva]` et le premier `[/diva]` (une insertion, de la ligne qui suit `[diva]`
  a celle du `[/diva]`) ; hors de cette zone, refus sauf --force-structured. Jamais, meme avec
  --force-structured : `[diva_base]` (la copie du code standard que porte une surcharge) ni un
  compagnon `<nom>_base.dhsf` / `.dhsi` (la copie du standard) -- un traitement du standard se
  change en le surchargeant dans `[diva]`.

Lot : --batch <fichier JSON UTF-8> (a la place de --op) -- plusieurs modifications d'UN fichier,
  en une seule ecriture et une seule sauvegarde. Le fichier JSON est une liste d'entrees :
    {"op": "substitute", "find": "...", "content": "...", "expect": 1, "regex": false}
    {"op": "replace"|"delete", "anchor": "...", "expect": 1, "content": "..."}
    {"op": "replace"|"delete", "line_range": "A:B" (ou "line": N), "expect_content": "...", "content": "..."}
    {"op": "insert", "anchor": "..." (ou "line": N + "expect_content"), "position": "after", "content": "..."}
  Toutes les cibles sont resolues sur le fichier TEL QU'IL A ETE LU : l'ordre des entrees ne
  compte pas, un numero ne se decale pas. Un numero de ligne exige le contenu actuel de la
  plage (expect_content). Deux entrees qui visent une meme ligne : refus. Toutes les erreurs
  sont rendues d'un coup ; rien n'est ecrit tant qu'il en reste une.

Ancrage :
  --anchor "texte"          sous-chaine litterale cherchee dans une ligne (regex si --regex)
  --end-anchor "mot"        fin du bloc (replace/delete) : 1re ligne suivante qui COMMENCE par ce
                            mot, apres l'indentation, casse ignoree (endp, Endp, EndP...)
  --line N                  numero de ligne 1-based (insert ; ou ligne unique en replace/delete)
  --line-range A:B          plage 1-based inclusive (replace/delete)
  --position before|after   cote de l'insertion (insert ; defaut after)
  --expect N                nb de lignes que l'ancre DOIT matcher (defaut 1). Sinon -> refus, rien ecrit.

Garde-fou anti-numero perime (#303) -- OBLIGATOIRE pour tout ciblage par NUMERO (--line/--line-range) en insert/replace/delete :
  --expect-content "..."         contenu ACTUEL attendu aux lignes visees (match EXACT du bloc entier)
  --expect-content-file <utf8>   idem depuis un fichier UTF-8 (multi-ligne, sans quoting)
    Contenu reel != attendu (fichier modifie depuis la lecture -- mon edition ou xwin en parallele)
    -> REFUS, rien ecrit. L'ancre (--anchor) se verifie deja par son texte -> non concernee.

Securite :
  - Refuse les fichiers STRUCTURES (.dhsd, et la partie declarative d'un masque .dhsf .dhsi) :
    l'edition ligne-a-ligne y est dangereuse. Utiliser le skill dedie (managing-diva-dictionaries
    pour .dhsd ; manipulating-dhsf-screens pour .dhsf ; manipulating-dhsi-screens (dhsi_modify.py) pour .dhsi,
    masque d'impression, dans la limite de ce que sait dhsi_modify.py, que le refus enumere ;
    le reste d'un masque d'impression se fait dans l'editeur Xwin). Override :
    --force-structured. Le code propre d'un masque
    s'edite sans override (voir Masque, plus haut).
  - Sauvegarde `<fichier>.devkit.bak` (cachee sous Windows, glissante : une seule par fichier)
    avant ecriture, sauf --no-backup. Un nom propre au devkit : une copie `<fichier>.bak` faite
    a la main par le collaborateur n'est jamais touchee. `backup_replaced` dit si une sauvegarde
    precedente du devkit existait et vient d'etre remplacee.
    NB : l'attribut cache Windows masque le fichier dans l'Explorateur ; il NE garantit PAS
    qu'un VCS (SVN/Git...) l'ignore -- ajouter une regle d'ignore cote partenaire si besoin.
  - Une operation qui ne change aucun octet du fichier n'ecrit rien et ne touche a aucune
    sauvegarde (`changed: false`, `backup: null`).
  - Ce que l'ecriture introduirait (caractere hors Latin-1, ligne de plus de 251 caracteres,
    mojibake) est controle AVANT la sauvegarde : un refus ne touche ni au fichier ni a la
    sauvegarde.
  - Un texte fourni qui porte le caractere de remplacement U+FFFD (contenu, contenu attendu,
    texte cherche, ancre) est refuse : il vient d'un affichage qui n'a pas su lire un accent
    ISO-8859-1. Lire le texte exact avec extract_lines.py.
  - --dry-run : montre le resultat sans rien ecrire.
  - Re-verifie l'encodage ISO-8859-1 + CRLF apres ecriture (restaure depuis backup si KO).

Contenu : --content "..."  ou  --content-file <fichier UTF-8>  ou  --stdin  (requis sauf pour delete).
Sous Bash comme sous PowerShell, preferer --content-file : `$Id` et les antislashs passent
intacts, ce que ni des guillemets doubles ni un pipe ne garantissent.

Sortie : JSON sur stdout. Exit 0 = succes, 1 = erreur applicative, 2 = erreur d'usage.
"""

import argparse
import bisect
import collections
import json
import os
import re
import shutil
import sys

STRUCTURED_EXT = {'.dhsd', '.dhsf', '.dhsi'}
# Masques (ecran .dhsf, imprimante .dhsi) : leur zone de code propre `[diva]` admet la
# substitution de texte. Mesure : les 2 438 .dhsf et les 811 .dhsi du standard ont cette zone.
MASQUES = {'.dhsf', '.dhsi'}
# Le skill qui modifie le reste de chaque fichier structure. None : aucun skill ne le modifie, et
# le refus envoie au collaborateur (xwin). Un test refuse un skill nomme qui n'est pas livre.
SKILL_DEDIE = {'.dhsd': 'managing-diva-dictionaries', '.dhsf': 'manipulating-dhsf-screens',
               '.dhsi': 'manipulating-dhsi-screens'}  # .dhsi : portee de dhsi_modify, PORTEE_DEDIEE


# Un skill dedie qui ne modifie qu'une partie du fichier : le refus dit exactement ce qu'il sait
# faire, et renvoie le reste au collaborateur. Les actions sont celles de dhsi_modify.py
# (ACTIONS_ECRITURE) ; un test confronte cette liste au script.
PORTEE_DEDIEE = {
    '.dhsi': ("dhsi_modify.py sait changer la valeur d'un attribut d'un objet (set-attribut), "
              "rattacher un objet a une colonne (rattacher-colonne), nommer le traitement d'un "
              "bloc, diva_avant / diva_apres / diva_avantgestion (set-cle-bloc), et declarer une "
              "instance dans [enregistrements] (ajouter-enregistrement). Ajouter, supprimer ou "
              "deplacer un objet, un bloc ou un tableau, regler une autre cle d'un bloc : donner "
              "au collaborateur la modification exacte a faire dans l'editeur Xwin"),
}


def pour_le_reste(ext):
    """Ou se modifie le reste d'un fichier structure : son skill, ou le collaborateur dans xwin."""
    skill = SKILL_DEDIE.get(ext)
    if skill and ext in PORTEE_DEDIEE:
        return f"utiliser le skill dedie -- {skill} : {PORTEE_DEDIEE[ext]}"
    if skill:
        return f"utiliser le skill dedie -- {skill}"
    return ("aucun skill du devkit ne le modifie encore : donner au collaborateur la modification "
            "exacte a faire dans xwin, puis relire le fichier")

# Caractere de remplacement : ce que l'outil de lecture affiche a la place d'un accent
# ISO-8859-1 qu'il n'a pas su decoder. Une lecture ISO-8859-1 n'en produit jamais.
REMPLACEMENT = '\ufffd'

# XWin refuse d'OUVRIR un source des qu'une ligne physique depasse cette longueur.
MAX_LINE = 251

# Types sans limite de longueur de ligne : la limite est celle de l'editeur sur un source,
# pas celle d'un fichier projet -- le standard livre une ligne `filtres=` de 282 caracteres
# dans `divalto modules communs.dhpt`, qui fonctionne (copie de verify_encoding.py).
TYPES_SANS_LIMITE_LIGNE = {'.dhpt'}

# Vrai tant que le fichier patche impose la limite ; main() le fixe d'apres son type.
LIGNE_LIMITEE = True


def trop_longue(ln):
    """Ligne de plus de MAX_LINE caracteres, dans un type qui impose la limite."""
    return LIGNE_LIMITEE and len(ln) > MAX_LINE

# Nom des sauvegardes que posent les scripts de ce skill (copie de write_file.py, vendoring
# intra-skill). Un nom a eux, pour ne jamais toucher une copie `<fichier>.bak` faite a la
# main par le collaborateur ; il finit par `.bak`, donc une regle d'ignore `*.bak` s'applique.
SUFFIXE_SAUVEGARDE = '.devkit.bak'


def _utf8_residue_count(data):
    """Compte les sequences UTF-8 residuelles dans des octets censes etre ISO-8859-1
    (signature d'un mojibake : Latin-1 double-encode). Copie autonome de la meme
    heuristique que verify_encoding.find_utf8_residue / write_file._utf8_residue_count
    (vendoring intra-skill : chaque script reste executable seul)."""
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


def fail(msg, code=1, **extra):
    print(json.dumps({"status": "error", "error": msg, **extra}, ensure_ascii=False, indent=2),
          file=sys.stderr)
    sys.exit(code)


def set_hidden_windows(path):
    """Pose l'attribut 'cache' Windows (no-op hors Windows ; jamais bloquant)."""
    if os.name != 'nt':
        return
    try:
        import ctypes
        FILE_ATTRIBUTE_HIDDEN = 0x02
        ctypes.windll.kernel32.SetFileAttributesW(str(path), FILE_ATTRIBUTE_HIDDEN)
    except Exception:
        pass


def read_lines(path):
    """Lit en binaire, decode ISO-8859-1, retourne les lignes logiques (sans fin de ligne).

    Une ligne finit au LF (precede ou non de CR), comme l'outil de lecture de Claude et Grep la
    comptent. Un CR nu reste DANS sa ligne : le traiter en fin de ligne decalait les numeros par
    rapport a l'affichage, et le reecrivait en CRLF -- une ligne non visee modifiee en silence."""
    with open(path, 'rb') as f:
        raw = f.read()
    text = raw.decode('iso-8859-1').replace('\r\n', '\n')
    lines = text.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    return lines


def octets_a_ecrire(lines):
    """Les octets a ecrire : ISO-8859-1 + CRLF, CRLF final garanti.
    Peut lever UnicodeEncodeError (caractere hors Latin-1) : on encode AVANT d'ouvrir la
    cible, qui reste donc intacte (pas de troncature, cf. #262)."""
    content = '\r\n'.join(lines)
    # Sur `lines`, pas sur `content` : un fichier d'une seule ligne vide se joint en '' et
    # perdait son CRLF -- une operation sans effet le vidait.
    if lines:
        content += '\r\n'
    return content.encode('iso-8859-1')


def get_content_lines(args):
    if args.content_file is not None:
        # Fichier UTF-8 (utf-8-sig -> BOM supprime) : evite le quoting PowerShell + le
        # decodage console. Voie privilegiee sous PowerShell.
        try:
            with open(args.content_file, 'r', encoding='utf-8-sig', newline='') as _cf:
                c = _cf.read()
        except OSError as e:
            fail(f"--content-file illisible : {e}", 1)
        except UnicodeDecodeError as e:
            fail(f"--content-file n'est pas de l'UTF-8 valide : {e}", 1)
    elif args.stdin:
        # Octets bruts + decodage UTF-8 explicite : sys.stdin.read() decoderait avec
        # l'encodage console (cp1252 sur poste Windows) -> mojibake silencieux sur un
        # contenu UTF-8 pipe. Non-UTF-8 -> echec BRUYANT, pas de corruption.
        try:
            c = sys.stdin.buffer.read().decode('utf-8-sig')  # -sig : strippe un BOM de tete pipe (cf. #262)
        except UnicodeDecodeError as e:
            fail(f"stdin n'est pas de l'UTF-8 valide (offset {e.start}) : {e}. "
                 f"Piper de l'UTF-8, ou passer le contenu via --content-file.", 1)
    elif args.content is not None:
        c = args.content
    else:
        fail("--content, --content-file ou --stdin requis pour cette operation", 2)
    c = c.replace('\r\n', '\n')         # un CR nu reste dans sa ligne, comme a la lecture du fichier
    if c.endswith('\n'):
        c = c[:-1]
    return c.split('\n')


def get_expect_lines(args):
    """Contenu ACTUEL attendu aux lignes visees (--expect-content / --expect-content-file),
    normalise en liste de lignes logiques. Retourne None si aucun des deux n'est fourni."""
    if args.expect_content_file is not None:
        try:
            with open(args.expect_content_file, 'r', encoding='utf-8-sig', newline='') as _ef:
                c = _ef.read()
        except OSError as e:
            fail(f"--expect-content-file illisible : {e}", 1)
        except UnicodeDecodeError as e:
            fail(f"--expect-content-file n'est pas de l'UTF-8 valide : {e}", 1)
    elif args.expect_content is not None:
        c = args.expect_content
    else:
        return None
    c = c.replace('\r\n', '\n')         # un CR nu reste dans sa ligne, comme a la lecture du fichier
    if c.endswith('\n'):
        c = c[:-1]
    return c.split('\n')


def normaliser(texte):
    """Texte fourni -> lignes logiques : CRLF unifie en LF (un CR nu reste dans sa ligne, comme a
    la lecture du fichier), UN saut final retire (comme --content)."""
    c = texte.replace('\r\n', '\n')
    if c.endswith('\n'):
        c = c[:-1]
    return c.split('\n')


def get_find_text(args):
    """Texte cherche par --op substitute (--find / --find-file UTF-8), normalise comme le
    contenu : fins de ligne unifiees, BOM de tete retire, UN saut de ligne final retire."""
    if args.find_file is not None:
        try:
            with open(args.find_file, 'r', encoding='utf-8-sig', newline='') as _ff:
                c = _ff.read()
        except OSError as e:
            fail(f"--find-file illisible : {e}", 1)
        except UnicodeDecodeError as e:
            fail(f"--find-file n'est pas de l'UTF-8 valide : {e}", 1)
    elif args.find is not None:
        c = args.find
    else:
        fail("substitute requiert --find ou --find-file (le texte ACTUEL a remplacer)", 2)
    c = '\n'.join(normaliser(c))
    if not c:
        fail("--find / --find-file est vide : rien a chercher", 2)
    return c


def message_remplacement(champ):
    """Refus d'un texte qui porte U+FFFD : la vraie cause, et le remede."""
    return (f"{champ} contient le caractere de remplacement U+FFFD : il vient d'un affichage qui "
            f"n'a pas su lire un accent ISO-8859-1 (outil de lecture, Grep, cat), pas du fichier. "
            f"Les numeros de ligne ne sont pas en cause. Relire le texte exact avec "
            f"extract_lines.py (fichier UTF-8), puis le passer par fichier (--content-file, "
            f"--find-file, --expect-content-file). Rien ecrit.")


def hors_latin1(texte):
    """Premier caractere qu'une lecture ISO-8859-1 ne produit jamais (U+FFFD, traite a part,
    excepte), ou None."""
    for c in texte:
        if ord(c) > 0xFF and c != REMPLACEMENT:
            return c
    return None


def message_hors_latin1(champ, c):
    """Refus d'un texte cherche hors ISO-8859-1 : il ne peut rien trouver, et « trouve 0 fois »
    ferait chercher une ligne deplacee."""
    return (f"{champ} contient le caractere U+{ord(c):04X}, hors ISO-8859-1 : un fichier DIVA ne "
            f"peut pas le contenir, la recherche ne trouverait rien. Le remplacer par son "
            f"equivalent Latin-1 (guillemet typographique -> ', tiret long -> -), ou relire le "
            f"texte exact avec extract_lines.py. Rien ecrit.")


def defauts_introduits(anciennes, nouvelles):
    """Ce que la reecriture d'une region (`anciennes` -> `nouvelles`) INTRODUIT : (lignes de plus
    de MAX_LINE caracteres, lignes qui gagnent du mojibake), en indices de `nouvelles`.

    Une nouvelle ligne n'introduit rien si elle reprend mot pour mot une ligne de la region
    (deplacee ou inchangee), ni -- region de meme taille -- si la ligne de meme rang avait deja
    le defaut : une ligne deja trop longue modifiee en place reste « preexistante », comme
    l'imputation l'a toujours voulu. Une ancienne ligne ne justifie qu'UNE nouvelle ligne : sans
    quoi une ligne trop longue, reprise telle quelle ET modifiee au meme rang, en devenait deux.
    Le defaut d'une nouvelle ligne n'est donc introduit que si aucun appariement ne le justifie.
    Compter sur la region, ligne a ligne, et non sur tout le fichier : un compte global
    laissait raccourcir une ligne ici pour en allonger une la."""
    meme_taille = len(anciennes) == len(nouvelles)
    rangs = collections.defaultdict(list)        # contenu -> rangs anciens qui le portent
    for j, ln in enumerate(anciennes):
        rangs[ln].append(j)

    def residus(ln):
        return _utf8_residue_count(ln.encode('iso-8859-1', errors='replace'))

    res_anciens = [residus(ln) for ln in anciennes]
    res_nouveaux = [residus(ln) for ln in nouvelles]

    def non_justifiees(fautives, au_meme_rang):
        """Nouvelles lignes fautives qu'aucune ancienne ligne DISTINCTE ne justifie : appariement
        maximal (chemins augmentants), une ligne identique ou, region de meme taille, celle du
        meme rang si `au_meme_rang(i)`. Un choix glouton refusait selon l'ordre des lignes."""
        sys.setrecursionlimit(max(sys.getrecursionlimit(), 4 * len(fautives) + 100))
        paire = {}                               # rang ancien -> nouvelle ligne justifiee
        candidats = {}
        for i in fautives:
            c = list(rangs.get(nouvelles[i], ()))
            if meme_taille and au_meme_rang(i) and i not in c:
                c.append(i)
            candidats[i] = c
        # Une copie au meme rang s'apparie d'emblee : cela ne reduit jamais l'appariement maximal,
        # et retire les recherches inutiles (1 500 lignes identiques prenaient 15 s).
        restantes = []
        for i in fautives:
            if meme_taille and nouvelles[i] == anciennes[i]:
                paire[i] = i
            else:
                restantes.append(i)

        def augmenter(i, vus):
            for j in candidats[i]:               # un rang libre d'abord : chemin le plus court
                if j not in paire:
                    paire[j] = i
                    return True
            for j in candidats[i]:
                if j not in vus:
                    vus.add(j)
                    if augmenter(paire[j], vus):
                        paire[j] = i
                        return True
            return False
        return [i for i in restantes if not augmenter(i, set())]

    longues = non_justifiees([i for i, ln in enumerate(nouvelles) if trop_longue(ln)],
                             lambda i: len(anciennes[i]) > MAX_LINE)
    sales = non_justifiees([i for i, r in enumerate(res_nouveaux) if r],
                           lambda i: res_anciens[i] >= res_nouveaux[i])
    return longues, sales


def message_regions(regions, lignes):
    """Refus des regions qui introduiraient un defaut, ou None. `regions` : (debut, fin_exclue,
    nouvelles_lignes) sur les lignes LUES."""
    longues, sales = [], []
    for (d, f, nl) in regions:
        lg, sl = defauts_introduits(lignes[d:f], nl)
        longues += [d + 1 + i for i in lg]
        sales += [d + 1 + i for i in sl]
    morceaux = []
    if longues:
        morceaux.append(f"une ligne de plus de {MAX_LINE} caracteres (XWin refuserait d'ouvrir le "
                        f"source), vers la ligne {sorted(set(longues))[:5]} : couper avec le "
                        f"caractere de continuation '\\' en fin de ligne (avec --regex, l'ecrire "
                        f"\\\\)")
    if sales:
        morceaux.append(f"une sequence UTF-8 residuelle (mojibake), vers la ligne "
                        f"{sorted(set(sales))[:5]}")
    return ("l'ecriture ajouterait " + " ; ".join(morceaux)) if morceaux else None


# Echappements admis dans le remplacement d'une regex : \1..\99, \g<nom>, et \\ (antislash).
# Un groupe s'ecrit sans zero de tete et sans troisieme chiffre : \0, \015 ou \111 sont des
# OCTAUX pour re (un NUL, un CR isole, un « I »), pas des groupes.
ECHAPPEMENTS_ADMIS = re.compile(r'\\(?:[1-9]\d?(?!\d)|g<[^>]*>|\\)')


def occurrences_de(texte, cherche, remplacement, regex):
    """Occurrences de `cherche` dans le texte LOGIQUE (lignes jointes par '\\n'), sans
    chevauchement, de gauche a droite : liste de (debut, fin, remplacement) -- exactement ce que
    l'on remplacera. Avec regex : MULTILINE, donc ^ et $ sont des bornes de LIGNE (semantique sed).
    Leve ValueError(message, code) si la regex ou le remplacement sont invalides."""
    if not regex:
        out, depart = [], 0
        while True:
            k = texte.find(cherche, depart)
            if k < 0:
                return out
            out.append((k, k + len(cherche), remplacement))
            depart = k + len(cherche)
    try:
        rx = re.compile(cherche, re.MULTILINE)
    except re.error as e:
        raise ValueError(f"le texte cherche n'est pas une expression reguliere valide : {e}", 2)
    # Les autres echappements, re les interprete EN SILENCE : \t devient une tabulation, \r un CR
    # isole dans la ligne, que ni la verification ni verify_encoding ne voient (mesure).
    if '\\' in ECHAPPEMENTS_ADMIS.sub('', remplacement):
        raise ValueError("contenu de remplacement d'une regex : seuls \\1..\\99, \\g<nom> et \\\\ "
                         "(antislash litteral) y sont admis ; un autre antislash (\\t, \\r, \\n, "
                         "\\0, \\015, C:\\temp...) serait interprete en silence. Doubler "
                         "l'antislash, ou se passer de regex ; un groupe suivi d'un chiffre "
                         "s'ecrit \\g<1>0.", 2)
    out = []
    for m in rx.finditer(texte):
        try:
            out.append((m.start(), m.end(), m.expand(remplacement)))
        except (re.error, IndexError) as e:
            raise ValueError(f"contenu de remplacement invalide pour la regex ({e}) : \\1 et "
                             f"\\g<nom> designent un groupe, un antislash litteral s'ecrit \\\\", 2)
    return out


def debuts_de_lignes(lignes):
    """Position, dans le texte logique, du debut de chaque ligne (plus une sentinelle)."""
    debuts = [0]
    for ln in lignes:
        debuts.append(debuts[-1] + len(ln) + 1)
    return debuts


def ligne_de(debuts, pos):
    """Indice (0-based) de la ligne qui porte la position `pos` du texte logique."""
    return bisect.bisect_right(debuts, pos) - 1


def edits_substitution(lignes, occurrences):
    """Traduit les occurrences d'une substitution en modifications de LIGNES du fichier lu :
    liste de (debut, fin_exclue, nouvelles_lignes). Les occurrences qui partagent une ligne sont
    regroupees ; une occurrence qui emporte un saut de ligne couvre aussi la ligne suivante."""
    debuts = debuts_de_lignes(lignes)
    groupes = []
    for (d, f, rep) in occurrences:
        l1, l2 = ligne_de(debuts, d), ligne_de(debuts, f)
        if groupes and l1 <= groupes[-1][1]:
            groupes[-1][1] = max(groupes[-1][1], l2)
            groupes[-1][2].append((d, f, rep))
        else:
            groupes.append([l1, l2, [(d, f, rep)]])
    texte = '\n'.join(lignes)
    edits = []
    for l1, l2, occ in groupes:
        a, b = debuts[l1], debuts[l2] + len(lignes[l2])
        morceaux, pos = [], a
        for (d, f, rep) in occ:
            morceaux.append(texte[pos:d])
            morceaux.append(rep)
            pos = f
        morceaux.append(texte[pos:b])
        edits.append((l1, l2 + 1, ''.join(morceaux).split('\n')))
    return edits


def zone_de_code(lignes):
    """(debut, fin_exclue) des lignes du code propre a un masque : entre `[diva]` et le premier
    `[/diva]` qui le suit ; `[diva_base]`, la copie du standard, n'en fait pas partie. None si le
    masque n'a pas cette section. Mesure : les 2 438 masques du standard ont ce decoupage."""
    for i, ln in enumerate(lignes):
        if ln.strip().lower() == '[diva]':
            for j in range(i + 1, len(lignes)):
                if lignes[j].strip().lower() == '[/diva]':
                    return (i + 1, j)
            return None
    return None


def bloc_diva_base(lignes):
    """(debut, fin_incluse) du bloc `[diva_base]` : de son en-tete a la balise qui le ferme. C'est
    la copie du code standard que porte une surcharge ; None si le masque n'en a pas."""
    for i, ln in enumerate(lignes):
        if ln.strip().lower() == '[diva_base]':
            for j in range(i + 1, len(lignes)):
                if lignes[j].strip().lower() in ('[/diva]', '[/diva_base]'):
                    return (i, j)
            return (i, len(lignes) - 1)
    return None


def hors_zone(lignes_touchees, zone):
    """Numeros (1-based) des lignes touchees hors de la zone de code."""
    if zone is None:
        return sorted(l + 1 for l in lignes_touchees)
    return sorted(l + 1 for l in lignes_touchees if not (zone[0] <= l < zone[1]))


def ecarts_masque(lignes, regions, zone_seule):
    """Ce qu'une modification d'un masque (.dhsf, .dhsi) toucherait la ou elle ne doit pas, sur
    les lignes LUES. `regions` : (debut, fin_exclue, ...) -- debut == fin : une insertion devant la
    ligne d'index debut. Rend (hors_zone, dans_diva_base), deux listes de libelles :
      - hors de la zone de code propre (entre [diva] et le premier [/diva]), quand `zone_seule` ;
        une insertion y est admise de la ligne qui suit [diva] jusqu'a celle du [/diva] ;
      - dans [diva_base], la copie du code standard -- refusee meme avec --force-structured
        (on ne touche jamais au standard)."""
    zone = zone_de_code(lignes) if zone_seule else None
    base = bloc_diva_base(lignes)
    dehors, standard = [], []
    for r in regions:
        a, b = r[0], r[1]
        if a == b:
            libelle = "insertion avant la ligne %d" % (a + 1)
            if zone_seule and (zone is None or not (zone[0] <= a <= zone[1])):
                dehors.append(libelle)
            if base is not None and base[0] < a <= base[1]:
                standard.append(libelle)
            continue
        if zone_seule:
            dehors += ["ligne %d" % n for n in hors_zone(set(range(a, b)), zone)]
        if base is not None:
            standard += ["ligne %d" % (l + 1) for l in range(a, b) if base[0] <= l <= base[1]]
    return dehors, standard


# Le compagnon `<nom>_base.dhsf` (ou `.dhsi`) d'une surcharge : la copie du standard sur laquelle
# elle a ete construite. Aucun source du standard X.13 ne porte ce suffixe.
SUFFIXES_COMPAGNON = ('_base.dhsf', '_base.dhsi')


def refus_masque(ext, dehors, standard):
    """Le message de refus d'une modification de masque, ou None."""
    if standard:
        return (f"Masque {ext} : {', '.join(standard[:10])} dans [diva_base], la copie du code "
                f"standard que porte la surcharge -- on ne la modifie jamais, meme avec "
                f"--force-structured. Pour changer un traitement du standard, le surcharger dans "
                f"[diva] : une `Procedure` du meme nom, sans `Public`, qui appelle "
                f"`Standard.<nom>` si le traitement standard doit garder son effet. Rien ecrit.")
    if dehors:
        return (f"Masque {ext} : {', '.join(dehors[:10])} hors de sa zone de code propre (entre "
                f"[diva] et le premier [/diva]). Pour le reste du masque, {pour_le_reste(ext)}. "
                f"Rien ecrit.")
    return None


CLES_LOT = {
    'substitute': {'op', 'find', 'regex', 'expect', 'content'},
    'replace': {'op', 'anchor', 'regex', 'expect', 'line', 'line_range', 'expect_content', 'content'},
    'delete': {'op', 'anchor', 'regex', 'expect', 'line', 'line_range', 'expect_content'},
    'insert': {'op', 'anchor', 'regex', 'expect', 'line', 'position', 'expect_content', 'content'},
}


def resoudre_entree(k, e, lignes, texte):
    """Resout l'entree k d'un lot sur le fichier LU. Rend (edits, erreurs, rapport) ; un edit est
    (debut, fin_exclue, nouvelles_lignes, lignes_touchees) -- debut == fin : insertion."""
    erreurs = []
    if not isinstance(e, dict):
        return [], [f"entree {k} : un objet JSON est attendu"], None
    op = e.get('op')
    if op not in CLES_LOT:
        return [], [f"entree {k} : op {op!r} inconnue (substitute, replace, delete, insert)"], None
    inop = sorted(set(e) - CLES_LOT[op])
    if inop:
        erreurs.append(f"entree {k} ({op}) : cle(s) sans effet ici {inop} -- retirees plutot "
                       f"qu'ignorees")
    for champ in ('find', 'content', 'anchor', 'expect_content'):
        v = e.get(champ)
        if v is not None and not isinstance(v, str):
            erreurs.append(f"entree {k} : {champ} doit etre une chaine")
        elif isinstance(v, str) and REMPLACEMENT in v:
            erreurs.append(f"entree {k} : " + message_remplacement(champ))
        elif (isinstance(v, str) and hors_latin1(v)
              and not (champ in ('find', 'anchor') and e.get('regex') is True)):
            # Un motif regex peut porter une classe ou une alternative dont un seul membre est
            # hors Latin-1 (guillemet typographique OU apostrophe) : il n'est pas juge.
            c = hors_latin1(v)
            erreurs.append(f"entree {k} : content contient le caractere U+{ord(c):04X}, non "
                           f"encodable en ISO-8859-1 (guillemet typographique -> ', tiret long "
                           f"-> -)" if champ == 'content'
                           else f"entree {k} : " + message_hors_latin1(champ, c))
    if erreurs:
        return [], erreurs, None
    nouveau = None
    if op in ('substitute', 'replace', 'insert'):
        if 'content' not in e:
            return [], [f"entree {k} ({op}) : content requis"], None
        nouveau = normaliser(e['content'])
        sonde = '\r\n'.join(nouveau).encode('iso-8859-1', errors='replace')
        if _utf8_residue_count(sonde):
            return [], [f"entree {k} : sequence(s) UTF-8 residuelle(s) dans content (mojibake en "
                        f"amont)"], None
    expect = e.get('expect', 1)
    if not isinstance(expect, int) or isinstance(expect, bool) or expect < 0:
        return [], [f"entree {k} : expect doit etre un entier >= 0"], None
    if not isinstance(e.get('regex', False), bool):
        return [], [f"entree {k} : regex doit valoir true ou false"], None
    rapport = {"entree": k, "op": op}
    n = len(lignes)

    if op == 'substitute':
        cherche = '\n'.join(normaliser(e.get('find') or ''))
        if not cherche:
            return [], [f"entree {k} (substitute) : find requis, non vide"], None
        try:
            occ = occurrences_de(texte, cherche, '\n'.join(nouveau), bool(e.get('regex')))
        except ValueError as x:
            return [], [f"entree {k} : {x.args[0]}"], None
        brutes = edits_substitution(lignes, occ)
        debuts = debuts_de_lignes(lignes)
        rapport["lines"] = sorted({l + 1 for (a, b, _) in brutes for l in range(a, b)})
        rapport["occurrences"] = [{"line": ligne_de(debuts, d) + 1, "avant": texte[d:f],
                                   "apres": rep} for (d, f, rep) in occ[:50]]
        if len(occ) != expect:
            return [], [f"entree {k} (substitute) : texte trouve {len(occ)} fois, attendu "
                        f"{expect}"], rapport
        return [(a, b, nl, set(range(a, b))) for (a, b, nl) in brutes], [], rapport

    # Cible : une ancre, OU un numero (avec le contenu actuel de la plage).
    par_numero = 'line' in e or 'line_range' in e
    if par_numero and 'anchor' in e:
        return [], [f"entree {k} : anchor OU line/line_range, pas les deux"], None
    if not par_numero and 'anchor' not in e:
        return [], [f"entree {k} ({op}) : anchor, line ou line_range requis"], None
    # Cles sans effet pour CE ciblage : refusees plutot qu'ignorees.
    inop = ([c for c in ('expect', 'regex') if c in e] if par_numero
            else [c for c in ('expect_content',) if c in e])
    if inop:
        return [], [f"entree {k} : {inop} sans effet avec un ciblage par "
                    f"{'numero' if par_numero else 'ancre'} -- retirer"], None
    position = e.get('position', 'after')
    if position not in ('before', 'after'):
        return [], [f"entree {k} : position doit valoir before ou after"], None

    if par_numero:
        if op == 'insert' and 'line_range' in e:
            return [], [f"entree {k} (insert) : line, pas line_range"], None
        if 'line_range' in e:
            m = re.match(r'^(\d+):(\d+)$', str(e['line_range']))
            if not m:
                return [], [f"entree {k} : line_range attend A:B"], None
            a, b = int(m.group(1)), int(m.group(2))
        else:
            if not isinstance(e['line'], int) or isinstance(e['line'], bool):
                return [], [f"entree {k} : line doit etre un entier"], None
            a = b = e['line']
        if a < 1 or b > n or a > b:
            return [], [f"entree {k} : lignes {a}:{b} hors limites (1..{n})"], None
        if 'expect_content' not in e:
            return [], [f"entree {k} : un numero de ligne exige expect_content, le contenu ACTUEL "
                        f"de la plage visee"], None
        attendu = normaliser(e['expect_content'])
        if lignes[a - 1:b] != attendu:
            return [], [f"entree {k} : expect_content ne correspond pas au contenu actuel des "
                        f"lignes {a}:{b} -- relire le fichier"], None
        idx = list(range(a - 1, b))
    else:
        try:
            idx = find_anchor(lignes, e['anchor'], bool(e.get('regex')))
        except re.error as x:
            return [], [f"entree {k} : anchor n'est pas une expression reguliere valide : {x}"], None
        if len(idx) != expect:
            return [], [f"entree {k} : ancre trouvee {len(idx)} fois, attendu {expect} (lignes "
                        f"{[i + 1 for i in idx]})"], None
        if op == 'replace' and len({lignes[i] for i in idx}) > 1:
            return [], [f"entree {k} (replace) : l'ancre trouve des lignes DIFFERENTES, que replace "
                        f"remplacerait toutes par le meme contenu -- pour changer un texte dans "
                        f"chaque ligne : substitute"], None
    rapport["lines"] = [i + 1 for i in idx]
    if op == 'insert':
        edits = []
        for i in idx:
            point = i if position == 'before' else i + 1
            edits.append((point, point, nouveau, {i}))
        return edits, [], rapport
    if par_numero:
        return [(idx[0], idx[-1] + 1, nouveau if op == 'replace' else [], set(idx))], [], rapport
    return [(i, i + 1, nouveau if op == 'replace' else [], {i}) for i in idx], [], rapport


def executer_lot(chemin, lignes, zone_seule, ext=None):
    """Resout tout le lot sur le fichier LU, puis compose le resultat en une passe. Rend
    (nouvelles_lignes, rapports). Toute erreur -> refus d'ensemble, rien ecrit.
    `ext` : l'extension du fichier patche ; sur un masque (.dhsf, .dhsi), [diva_base] n'est jamais
    touche. `zone_seule` : masque sans --force-structured -- toute entree reste dans la zone de
    code propre au masque."""
    masque = ext in MASQUES
    try:
        with open(chemin, 'r', encoding='utf-8-sig') as f:
            entrees = json.load(f)
    except OSError as e:
        fail(f"--batch illisible : {e}", 2)
    except (UnicodeDecodeError, ValueError) as e:
        fail(f"--batch n'est pas un JSON UTF-8 valide : {e}", 2)
    if not isinstance(entrees, list) or not entrees:
        fail("--batch : une liste JSON d'entrees, non vide, est attendue", 2)
    texte = '\n'.join(lignes)
    erreurs, rapports, tous = [], [], []
    for k, e in enumerate(entrees, 1):
        edits, err, rapport = resoudre_entree(k, e, lignes, texte)
        erreurs += err
        if rapport is not None:
            rapports.append(rapport)
        if masque and edits:
            dehors, standard = ecarts_masque(lignes, edits, zone_seule)
            refus = refus_masque(ext, dehors, standard)
            if refus:
                erreurs.append(f"entree {k} : {refus}")
        tous += [(k,) + ed for ed in edits]
    # Aucune entree n'introduit de ligne de plus de 251 ni de mojibake : jugee sur la region
    # qu'elle reecrit, ligne a ligne (cf. defauts_introduits).
    for (k, d, f, nl, _t) in tous:
        refus = message_regions([(d, f, nl)], lignes)
        if refus:
            erreurs.append(f"entree {k} : {refus}")
    # Deux entrees ne visent jamais la meme ligne, ni le meme point d'insertion.
    proprio, points = {}, {}
    for (k, d, f, nl, touchees) in tous:
        for l in touchees:
            if proprio.setdefault(l, k) != k:
                erreurs.append(f"entrees {proprio[l]} et {k} : toutes deux visent la ligne {l + 1}")
        if d == f and points.setdefault(d, k) != k:
            erreurs.append(f"entrees {points[d]} et {k} : toutes deux inserent au meme endroit")
    if erreurs:
        fail(f"Lot refuse : {len(erreurs)} erreur(s). Rien ecrit, sauvegarde intacte.", 1,
             erreurs=erreurs, entries=rapports)
    inserts, plages = {}, {}
    for (k, d, f, nl, _t) in tous:
        if d == f:
            inserts.setdefault(d, []).extend(nl)
        else:
            plages[d] = (f, nl)
    out, i, n = [], 0, len(lignes)
    while True:
        out.extend(inserts.get(i, []))
        if i >= n:
            break
        if i in plages:
            fin, nl = plages[i]
            out.extend(nl)
            i = fin
        else:
            out.append(lignes[i])
            i += 1
    return out, rapports


def introduits_par(avant, apres):
    """Ce qu'une ecriture introduit : criteres absolus toujours, cumulatifs s'ils augmentent."""
    out = list(apres['absolus'])
    if apres['residue'] > avant['residue']:
        out.append('%d sequence(s) UTF-8 residuelle(s) AJOUTEE(S) par ce patch'
                   % (apres['residue'] - avant['residue']))
    if len(apres['longs']) > len(avant['longs']):
        out.append("%d ligne(s) > %d caracteres AJOUTEE(S) par ce patch (XWin refuse d'ouvrir le "
                   "source) : couper avec le caractere de continuation '\\' en fin de ligne"
                   % (len(apres['longs']) - len(avant['longs']), MAX_LINE))
    if apres['cr'] > avant['cr']:
        out.append("%d CR isole(s) AJOUTE(S) par ce patch (hors d'une fin de ligne CRLF) : le "
                   "retirer du contenu fourni" % (apres['cr'] - avant['cr']))
    if apres['hors'] > avant['hors']:
        out.append("%d sequence(s) UTF-8 d'un caractere hors ISO-8859-1 AJOUTEE(S) par ce patch : "
                   "ressaisir ces caracteres" % (apres['hors'] - avant['hors']))
    return out


# Une declaration de procedure ou de fonction, en debut de ligne (formes du standard X.13 :
# `Public Procedure`, `Public Function`, `Function`, `Procedure` ; un `Proto` n'ouvre pas de bloc).
DECLARATION = re.compile(r'\s*(?:public\s+)?(?:procedure|function)\b', re.IGNORECASE)


def commence_par(ligne, repere):
    """La ligne commence-t-elle, apres son indentation, par le mot `repere` (casse ignoree) ?
    Le mot doit finir la : `endp` ne reconnait ni `endpoint` ni une ligne `; ... endp`. 52 % des
    fins de procedure du standard ne s'ecrivent pas `endp` en minuscules (`Endp`, `EndP`...)."""
    return re.match(r'\s*' + re.escape(repere.strip()) + r'(?!\w)', ligne, re.IGNORECASE) is not None


def find_anchor(lines, anchor, is_regex):
    if is_regex:
        rx = re.compile(anchor)
        return [i for i, ln in enumerate(lines) if rx.search(ln)]
    return [i for i, ln in enumerate(lines) if anchor in ln]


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


def measure_file(raw):
    """Mesure les criteres de validite d'un contenu DIVA, ALIGNES sur verify_encoding.py
    (vendoring intra-skill).

    Retourne un dict de MESURES (pas de messages) pour pouvoir comparer l'etat AVANT et
    APRES l'ecriture : patch_file doit repondre de ce qu'il ECRIT, pas de la salete
    preexistante -- sinon reparer un fichier deja corrompu devient impossible, alors que
    c'est precisement l'usage recommande (cf. le hint de convert_file.py).
    """
    absolus = []
    try:
        raw.decode('iso-8859-1')
    except Exception:
        absolus.append('octets non decodables en ISO-8859-1')
    if raw.startswith(b'\xef\xbb\xbf'):          # BOM UTF-8
        absolus.append('BOM UTF-8 en tete')
    if raw.replace(b'\r\n', b'').count(b'\n'):   # LF nu (non precede de CR)
        absolus.append('LF nu (fins de ligne non CRLF)')
    if raw and not raw.endswith(b'\r\n'):        # CRLF final manquant
        absolus.append('CRLF final manquant (Erreur 135 a la compilation)')
    physical = raw.decode('iso-8859-1', errors='replace').replace('\r\n', '\n').split('\n')
    return {
        # Criteres ABSOLUS : entierement sous le controle de l'ecrivain -> jamais tolerés.
        'absolus': absolus,
        # Criteres CUMULATIFS : compares avant/apres pour n'imputer que ce que l'on introduit.
        'residue': _utf8_residue_count(raw),
        'longs': [k + 1 for k, ln in enumerate(physical) if trop_longue(ln)],
        # Un CR isole (hors CRLF), que verify_encoding.py compte comme une fin de ligne mixte ;
        # cumulatif : un CR deja present reste dans sa ligne, et ne bloque pas le patch.
        'cr': raw.count(b'\r') - raw.count(b'\r\n'),
        # Une sequence UTF-8 d'un caractere hors Latin-1 (apostrophe typographique...).
        'hors': sequences_hors_latin1(raw)[0],
    }


def issues_from(m):
    """Messages lisibles a partir d'une mesure."""
    out = list(m['absolus'])
    if m['residue']:
        out.append('%d sequence(s) UTF-8 residuelle(s) (mojibake probable)' % m['residue'])
    if m['longs']:
        out.append("%d ligne(s) > %d caracteres (XWin refuse d'ouvrir) : ligne(s) %s"
                   % (len(m['longs']), MAX_LINE, ', '.join(str(x) for x in m['longs'][:5])))
    if m['cr']:
        out.append("%d CR isole(s) hors d'une fin de ligne CRLF (convert_file.py les corrige)"
                   % m['cr'])
    if m['hors']:
        out.append("%d sequence(s) UTF-8 d'un caractere hors ISO-8859-1 (a ressaisir)" % m['hors'])
    return out


def main():
    # Sortie en UTF-8 (stdout + stderr) : sinon print() encode avec la console (cp1252 sur
    # Windows) et les caracteres non-ASCII cassent un json.loads(utf-8) cote appelant
    # (fail() emet meme son JSON d'erreur sur stderr). Meme garde-fou que read_isam.py.
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure") and (_stream.encoding or "").lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8")

    p = argparse.ArgumentParser(description="Edition chirurgicale d'un fichier Divalto (ISO-8859-1 + CRLF).")
    p.add_argument('--path', required=True)
    p.add_argument('--op', choices=['insert', 'prepend', 'append', 'replace', 'delete', 'substitute'],
                   help="Operation unique (ou --batch pour plusieurs modifications du fichier)")
    p.add_argument('--batch',
                   help="Fichier JSON UTF-8 : liste d'entrees, appliquees en UNE ecriture (voir l'aide du script)")
    p.add_argument('--find',
                   help="substitute : texte ACTUEL a remplacer (partie de ligne ou bloc multi-lignes)")
    p.add_argument('--find-file', dest='find_file',
                   help="Comme --find mais depuis un fichier UTF-8 (bloc multi-lignes, sans quoting)")
    p.add_argument('--content')
    p.add_argument('--content-file', dest='content_file',
                   help="Lire le contenu depuis un fichier UTF-8 (evite le quoting PowerShell et le BOM)")
    p.add_argument('--stdin', action='store_true')
    p.add_argument('--anchor')
    p.add_argument('--end-anchor', dest='end_anchor',
                   help="replace/delete avec --anchor : le bloc va de la ligne de l'ancre a la premiere "
                        "ligne suivante qui COMMENCE par ce mot (apres l'indentation, casse ignoree), "
                        "ex. endp -- sans recopier l'ancien texte")
    p.add_argument('--regex', action='store_true')
    p.add_argument('--line', type=int)
    p.add_argument('--line-range', dest='line_range')
    p.add_argument('--position', choices=['before', 'after'],
                   help="insert : cote de l'insertion (defaut after)")
    p.add_argument('--expect', type=int,
                   help="Nombre de lignes que l'ancre doit trouver, ou d'occurrences du texte cherche "
                        "(substitute) -- defaut 1")
    p.add_argument('--expect-content',
                   help="Contenu ACTUEL attendu aux lignes visees -- OBLIGATOIRE pour le ciblage par "
                        "numero (--line/--line-range) en insert/replace/delete (garde-fou anti-numero "
                        "perime #303)")
    p.add_argument('--expect-content-file', dest='expect_content_file',
                   help="Comme --expect-content mais depuis un fichier UTF-8 (multi-ligne, sans quoting)")
    p.add_argument('--no-backup', action='store_true')
    p.add_argument('--dry-run', action='store_true')
    p.add_argument('--force-structured', action='store_true')
    args = p.parse_args()

    # --expect et --position n'ont pas de defaut argparse : leur presence se voit, et une option
    # donnee la ou elle n'agit pas est refusee plutot qu'ignoree.
    expect_donne, position_donnee = args.expect is not None, args.position is not None
    if args.expect is None:
        args.expect = 1
    if args.position is None:
        args.position = 'after'

    # Le lot porte toutes ses modifications : une option de ciblage ou de contenu a cote serait
    # sans effet -- refusee plutot qu'ignoree, comme --expect-content hors de sa portee.
    if args.batch is not None:
        _avec = [o for o, v in (('--op', args.op), ('--anchor', args.anchor),
                                ('--end-anchor', args.end_anchor), ('--line', args.line),
                                ('--line-range', args.line_range), ('--content', args.content),
                                ('--content-file', args.content_file), ('--find', args.find),
                                ('--find-file', args.find_file),
                                ('--expect-content', args.expect_content),
                                ('--expect-content-file', args.expect_content_file))
                 if v is not None]
        _avec += [o for o, v in (('--expect', expect_donne), ('--position', position_donnee)) if v]
        _avec += [o for o, v in (('--stdin', args.stdin), ('--regex', args.regex)) if v]
        if _avec:
            fail(f"--batch porte toutes les modifications : {', '.join(_avec)} n'a aucun effet avec "
                 f"lui. Les mettre dans les entrees du lot.", 2)
    elif args.op is None:
        fail("--op ou --batch requis", 2)

    path = args.path
    if not os.path.isfile(path):
        fail(f"Fichier introuvable : {path}. Pour CREER un fichier, utiliser write_file.py.", 1)

    ext = os.path.splitext(path)[1].lower()
    # La limite de longueur de ligne suit le type du fichier (suffixe de travail `.new` /
    # `.tmp` juge sur l'extension qui precede, comme dans verify_encoding.py).
    global LIGNE_LIMITEE
    _racine, _type = os.path.splitext(path)
    _type = _type.lower()
    if _type in ('.new', '.tmp'):
        _type = os.path.splitext(_racine)[1].lower()
    LIGNE_LIMITEE = _type not in TYPES_SANS_LIMITE_LIGNE
    # Le compagnon `_base` d'une surcharge est la copie du standard : jamais modifie, meme avec
    # --force-structured.
    if os.path.basename(path).lower().endswith(SUFFIXES_COMPAGNON):
        fail(f"{os.path.basename(path)} est le compagnon _base d'une surcharge : la copie du standard "
             f"sur laquelle elle a ete construite. On ne le modifie jamais, meme avec "
             f"--force-structured -- l'horodatage de sa premiere ligne est celui que la surcharge "
             f"garde dans date_modif_base. Modifier le masque de surcharge ; pour changer un "
             f"traitement du standard, le surcharger dans son [diva]. Rien ecrit.", 1, extension=ext)
    # Un masque (.dhsf, .dhsi) admet toutes les operations dans sa zone de code propre (entre
    # [diva] et le premier [/diva]), verifiee une fois les lignes visees connues ; le reste du
    # masque demande --force-structured, et [diva_base] n'est jamais touche.
    zone_seule = ext in MASQUES and not args.force_structured
    if ext in STRUCTURED_EXT and not args.force_structured and not zone_seule:
        fail(f"Fichier structure ({ext}) : edition ligne-a-ligne risquee (positions/offsets). Pour "
             f"ce fichier, {pour_le_reste(ext)}. Override explicite : --force-structured.",
             1, extension=ext)

    original = read_lines(path)
    if args.batch is not None:
        lines, rapports = executer_lot(args.batch, original, zone_seule, ext)
        touchees = sorted({l for r in rapports for l in r.get('lines', [])})
        terminer(args, path, original, lines, 'batch', touchees, {"entries": rapports})
        return
    lines = list(original)
    n0 = len(lines)
    matched = []
    extra = None
    regions = []     # (debut, fin_exclue, nouvelles_lignes) sur les lignes LUES : ce que l'op reecrit

    op = args.op

    # Options sans effet pour CETTE operation : refusees plutot qu'ignorees (meme doctrine que
    # --expect-content) -- une option acceptee mais inoperante fait croire a un controle absent.
    # --expect et --regex n'agissent que sur un texte cherche (ancre, ou substitute), --position
    # que sur insert ; une ancre ET un numero, ou deux numeros : l'un des deux serait ignore.
    _num = [o for o, v in (('--line', args.line), ('--line-range', args.line_range)) if v is not None]
    _inop = []
    if op in ('prepend', 'append', 'substitute'):
        _inop = _num + (['--anchor'] if args.anchor is not None else [])
    elif op == 'insert' and args.line_range is not None:
        _inop = ['--line-range (insert prend --line)']
    elif args.anchor is not None and _num:
        _inop = ['--anchor avec %s (une seule cible)' % '/'.join(_num)]
    elif len(_num) == 2:
        _inop = ['--line avec --line-range (une seule cible)']
    _sur_texte = op == 'substitute' or (op in ('insert', 'replace', 'delete')
                                        and args.anchor is not None and not _num)
    if expect_donne and not _sur_texte:
        _inop.append('--expect')
    if args.regex and not _sur_texte:
        _inop.append('--regex')
    if position_donnee and op != 'insert':
        _inop.append('--position')
    if op != 'substitute' and (args.find is not None or args.find_file is not None):
        _inop.append('--find / --find-file (reserve a substitute)')
    if args.end_anchor is not None and not (op in ('replace', 'delete') and args.anchor is not None
                                            and not _num):
        _inop.append('--end-anchor (reserve a replace/delete avec --anchor)')
    elif args.end_anchor is not None and expect_donne and args.expect != 1:
        _inop.append('--expect %d avec --end-anchor (un seul bloc : ancre unique)' % args.expect)
    if op == 'delete':
        _inop += [o for o, v in (('--content', args.content is not None),
                                 ('--content-file', args.content_file is not None),
                                 ('--stdin', args.stdin)) if v]
    if _inop:
        fail(f"Sans effet avec --op {op} : {', '.join(_inop)}. Retirer l'option -- acceptee mais "
             f"ignoree, elle ferait croire a un controle.", 2, op=op)

    new = (get_content_lines(args)
           if op in ('insert', 'prepend', 'append', 'replace', 'substitute') else [])

    # Un texte fourni qui porte U+FFFD vient d'un affichage, pas du fichier : refus immediat,
    # avec la vraie cause, avant l'apercu et avant toute sauvegarde. Le controle est exact : une
    # lecture ISO-8859-1 ne produit jamais ce caractere.
    if any(REMPLACEMENT in ln for ln in new):
        fail(message_remplacement("Le contenu a ecrire"), 1)
    if args.anchor is not None and REMPLACEMENT in args.anchor:
        fail(message_remplacement("L'ancre"), 1)
    if args.end_anchor is not None and (not args.end_anchor.strip() or REMPLACEMENT in args.end_anchor
                                        or hors_latin1(args.end_anchor)):
        fail("--end-anchor : un mot non vide, en ISO-8859-1, tel qu'il commence la ligne de fin "
             "(ex. endp).", 2, op=op)
    cherche = get_find_text(args) if op == 'substitute' else None
    if cherche is not None and REMPLACEMENT in cherche:
        fail(message_remplacement("Le texte cherche (--find)"), 1)
    # Une ancre regex invalide sortait en trace Python, sans JSON : refus d'usage lisible.
    if args.regex and args.anchor is not None:
        try:
            re.compile(args.anchor)
        except re.error as e:
            fail(f"--anchor n'est pas une expression reguliere valide : {e}", 2, op=op)
    _attendu = get_expect_lines(args)
    if _attendu is not None and any(REMPLACEMENT in ln for ln in _attendu):
        fail(message_remplacement("Le contenu attendu (--expect-content)"), 1)
    # Un texte cherche hors ISO-8859-1 ne peut rien trouver : le dire, au lieu de « trouve 0
    # fois », qui fait chercher une ligne deplacee. Un motif --regex n'est pas juge : une classe
    # ou une alternative peut porter un membre hors Latin-1 a cote d'un membre qui trouve.
    for _champ, _texte in (("L'ancre", None if args.regex else args.anchor),
                           ("Le texte cherche (--find)", None if args.regex else cherche),
                           ("Le contenu attendu (--expect-content)",
                            None if _attendu is None else '\n'.join(_attendu))):
        if _texte is not None and hors_latin1(_texte):
            fail(message_hors_latin1(_champ, hors_latin1(_texte)), 1)

    # `--expect-content` ne garde QUE le ciblage par numero (insert, replace, delete). L'accepter
    # ailleurs en l'IGNORANT donnait une fausse garantie : l'appelant qui l'ajoutait par prudence
    # croyait etre protege et ne l'etait pas (exit 0, ecriture faite, aucun avertissement). On
    # refuse explicitement.
    _par_numero = args.line is not None or args.line_range is not None
    if (args.expect_content is not None or args.expect_content_file is not None) \
            and not (op in ('insert', 'replace', 'delete') and _par_numero):
        _pourquoi = ("le texte cherche (--find) se verifie deja par lui-meme" if op == 'substitute'
                     else "l'operation %s n'est pas gardee" % op
                     if op not in ('insert', 'replace', 'delete')
                     else "le ciblage se fait par --anchor, qui se verifie par son propre texte")
        fail(f"--expect-content / --expect-content-file n'a AUCUN effet ici ({_pourquoi}) : "
             f"il ne garde que le ciblage par NUMERO (--line / --line-range) en insert, replace "
             f"et delete. Retirer l'option pour ne pas se croire protege, ou cibler par numero.",
             2, op=op, cible=("numero" if _par_numero else "ancre"))

    # Garde-fou anti-mojibake sur le CONTENU A INJECTER uniquement (symetrie avec le refus
    # de write_file.py). Porte volontairement sur `new` et PAS sur tout le fichier : patcher
    # une cible deja sale AILLEURS (mojibake preexistant sur une ligne non touchee) est une
    # operation legitime -- souvent la reparation elle-meme -- qu'un controle tout-fichier
    # refuserait. Actif aussi en --dry-run, comme --expect-content.
    if new:
        probe = '\r\n'.join(new).encode('iso-8859-1', errors='replace')
        residue = _utf8_residue_count(probe)
        if residue:
            fail("%d sequence(s) UTF-8 residuelle(s) dans le CONTENU A INJECTER "
                 "(mojibake / double-encodage en amont) -- rien ecrit, cible intacte. "
                 "Verifier la source du contenu (le pipe transporte-t-il bien de l'UTF-8 propre ?)."
                 % residue, 1, residues=residue)

    if op == 'prepend':
        if lines[:len(new)] == new:
            print(json.dumps({"status": "ok", "path": os.path.abspath(path), "op": op, "changed": False,
                              "reason": "contenu deja present en tete", "lines_before": n0,
                              "lines_after": n0, "backup": None, "backup_replaced": False,
                              "dry_run": args.dry_run}, ensure_ascii=False, indent=2))
            return
        regions = [(0, 0, new)]
        lines = new + lines

    elif op == 'append':
        if new and lines[len(lines) - len(new):] == new:
            print(json.dumps({"status": "ok", "path": os.path.abspath(path), "op": op, "changed": False,
                              "reason": "contenu deja present en fin", "lines_before": n0,
                              "lines_after": n0, "backup": None, "backup_replaced": False,
                              "dry_run": args.dry_run}, ensure_ascii=False, indent=2))
            return
        regions = [(n0, n0, new)]
        lines = lines + new

    elif op == 'insert':
        if args.line is not None:
            if args.line < 1 or args.line > n0:
                fail(f"--line {args.line} hors limites (1..{n0}) ; en fin de fichier : --op append", 2)
            # Le numero se verifie par le contenu ACTUEL de la ligne N, comme en replace/delete :
            # c'est la voie pour inserer juste apres une ligne qui n'est pas unique (le `endf`
            # d'une fonction), qu'aucune ancre ne designe. Sans ce controle, un numero perime
            # inserait au mauvais endroit et l'outil repondait succes.
            attendu = get_expect_lines(args)
            if attendu is None:
                fail(f"insert --line {args.line} exige --expect-content : le contenu ACTUEL de la "
                     f"ligne {args.line}, pour verifier que le numero n'est pas perime.", 2)
            if len(attendu) != 1:
                fail(f"insert --line {args.line} : --expect-content porte le contenu de la seule "
                     f"ligne {args.line} ({len(attendu)} lignes fournies).", 2)
            if lines[args.line - 1] != attendu[0]:
                fail(f"--expect-content ne correspond pas au contenu actuel de la ligne {args.line} : "
                     f"attendu {attendu[0]!r}, trouve {lines[args.line - 1]!r}. Rien ecrit ; relire "
                     f"le fichier et recalculer le numero.", 1)
            at = (args.line - 1) if args.position == 'before' else args.line
            regions = [(at, at, new)]
            lines = lines[:at] + new + lines[at:]
            matched = [args.line]
        elif args.anchor is not None:
            idx = find_anchor(lines, args.anchor, args.regex)
            if len(idx) != args.expect:
                fail(f"Ancre matchee {len(idx)} fois, attendu {args.expect}. Rien ecrit. Pour inserer "
                     f"juste apres une ligne qui revient (le `endf` d'une fonction) : --line N "
                     f"--expect-content \"<texte de la ligne N>\".", 1, matched=[i + 1 for i in idx])
            for i in sorted(idx, reverse=True):
                at = i if args.position == 'before' else i + 1
                regions.append((at, at, new))
                lines = lines[:at] + new + lines[at:]
            matched = [i + 1 for i in idx]
        else:
            fail("insert requiert --line N ou --anchor", 2)

    elif op in ('replace', 'delete'):
        # Ciblage numerique : --line N (ligne unique) ou --line-range A:B.
        rng = None
        if args.line_range:
            m = re.match(r'^(\d+):(\d+)$', args.line_range)
            if not m:
                fail("--line-range attend le format A:B (1-based)", 2)
            rng = (int(m.group(1)), int(m.group(2)))
        elif args.line is not None:
            rng = (args.line, args.line)

        if rng is not None:
            a, b = rng
            label = f"--line {a}" if (args.line is not None and not args.line_range) else f"--line-range {a}:{b}"
            if a < 1 or b > n0 or a > b:
                fail(f"{label} hors limites (1..{n0})", 2)
            # Garde-fou OBLIGATOIRE pour le ciblage par NUMERO : sans contenu de reference, un
            # numero perime (fichier modifie depuis la lecture -- ma propre edition anterieure ou
            # le collaborateur dans xwin en parallele) ecrase/supprime la MAUVAISE ligne sans
            # aucune erreur (#303/#263). L'ancre (--anchor), elle, se verifie deja par son texte.
            expected = get_expect_lines(args)
            if expected is None:
                fail(f"{label} (ciblage par numero) exige --expect-content ou --expect-content-file : "
                     f"fournir le contenu ACTUEL attendu aux lignes visees pour verifier que les "
                     f"numeros ne sont pas perimes. Voie sure alternative : --anchor.", 2)
            actual = lines[a - 1:b]
            if actual != expected:
                ln = exp_v = act_v = None
                for k in range(max(len(expected), len(actual))):
                    ev = expected[k] if k < len(expected) else '<absente>'
                    av = actual[k] if k < len(actual) else '<absente>'
                    if ev != av:
                        ln, exp_v, act_v = a + k, ev, av
                        break
                fail(f"--expect-content ne correspond pas au contenu actuel de {label} : la plage a "
                     f"probablement derive (numeros perimes). 1re divergence ligne {ln} -- "
                     f"attendu {exp_v!r}, trouve {act_v!r}. Rien ecrit ; relire le fichier et "
                     f"recalculer les numeros, ou utiliser --anchor.", 1,
                     expected_lines=len(expected), actual_lines=len(actual))
            matched = list(range(a, b + 1))
            regions = [(a - 1, b, new if op == 'replace' else [])]
            lines = lines[:a - 1] + (new if op == 'replace' else []) + lines[b:]
        elif args.anchor is not None:
            idx = find_anchor(lines, args.anchor, args.regex)
            if len(idx) != args.expect:
                fail(f"Ancre matchee {len(idx)} fois, attendu {args.expect}. Rien ecrit.", 1, matched=[i + 1 for i in idx])
            if args.end_anchor is not None:
                # Un bloc borne par deux reperes : rien de l'ancien texte a recopier, donc rien qui
                # depende de ce que l'affichage rend (accents en U+FFFD, blancs de fin perdus).
                i0 = idx[0]
                fin = next((j for j in range(i0 + 1, len(lines))
                            if commence_par(lines[j], args.end_anchor)), None)
                if fin is None:
                    fail(f"Repere de fin {args.end_anchor!r} introuvable apres la ligne {i0 + 1} "
                         f"(cherche en debut de ligne, apres l'indentation, casse ignoree). Rien ecrit.",
                         1, matched=[i0 + 1])
                autres = [j + 1 for j in range(i0 + 1, fin + 1) if DECLARATION.match(lines[j])]
                if autres:
                    fail(f"Le bloc {i0 + 1}..{fin + 1} contient une autre declaration de procedure ou "
                         f"de fonction (ligne(s) {autres[:5]}) : le repere de fin de la premiere a ete "
                         f"manque. Rien ecrit.", 1, matched=list(range(i0 + 1, fin + 2)))
                matched = list(range(i0 + 1, fin + 2))
                extra = {"bloc": {"debut": i0 + 1, "fin": fin + 1, "lignes": fin - i0 + 1,
                                  "premiere": lines[i0], "derniere": lines[fin]}}
                regions = [(i0, fin + 1, new if op == 'replace' else [])]
                garder_masque(ext, original, regions, zone_seule, op, matched, extra)
                lines = lines[:i0] + (new if op == 'replace' else []) + lines[fin + 1:]
                refus = message_regions(regions, original)
                if refus:
                    fail(f"Ecriture refusee : {refus}. Rien ecrit, sauvegarde intacte.", 1, op=op,
                         written=False, dry_run=args.dry_run, **extra)
                terminer(args, path, original, lines, op, matched, extra)
                return
            # Une ancre qui trouve des lignes DIFFERENTES : replace les remplacerait toutes par
            # le meme contenu (12 lignes d'ecriture devenaient 12 copies d'une seule, verifie).
            if op == 'replace' and len({lines[i] for i in idx}) > 1:
                fail(f"L'ancre trouve {len(idx)} lignes DIFFERENTES : replace les remplacerait toutes "
                     f"par le meme contenu. Pour changer un texte dans chacune : --op substitute "
                     f"--find <texte> --expect N. Rien ecrit.", 1, matched=[i + 1 for i in idx])
            matched = [i + 1 for i in idx]
            regions = [(i, i + 1, new if op == 'replace' else []) for i in idx]
            idxset = set(idx)
            rebuilt = []
            for i, ln in enumerate(lines):
                if i in idxset:
                    if op == 'replace':
                        rebuilt.extend(new)
                else:
                    rebuilt.append(ln)
            lines = rebuilt
        else:
            fail(f"{op} requiert --anchor, --line ou --line-range", 2)

    elif op == 'substitute':
        texte = '\n'.join(lines)
        try:
            occ = occurrences_de(texte, cherche, '\n'.join(new), args.regex)
        except ValueError as x:
            fail(x.args[0], x.args[1], op=op)
        if not lines:
            occ = []                     # un fichier vide n'a aucune ligne, donc aucune occurrence
        debuts = debuts_de_lignes(lines)
        edits = edits_substitution(lines, occ)
        touchees = sorted({l for (a, b, _) in edits for l in range(a, b)})
        occurrences = [{"line": ligne_de(debuts, d) + 1, "avant": texte[d:f], "apres": rep}
                       for (d, f, rep) in occ[:50]]
        if len(occ) != args.expect:
            fail(f"Texte trouve {len(occ)} fois, attendu {args.expect} (--expect). Rien ecrit.", 1,
                 op=op, matched=[l + 1 for l in touchees], occurrences=occurrences)
        regions = edits
        for (a, b, nl) in reversed(edits):
            lines = lines[:a] + nl + lines[b:]
        matched = [l + 1 for l in touchees]
        extra = {"occurrences": occurrences}

    # Sur un masque : la zone de code propre (sans --force-structured), et jamais [diva_base].
    garder_masque(ext, original, regions, zone_seule, op, matched, extra)

    # Ce que l'operation introduirait (ligne de plus de 251, mojibake), juge sur chaque region
    # qu'elle reecrit -- avant l'apercu et avant toute sauvegarde.
    refus = message_regions(regions, original)
    if refus:
        fail(f"Ecriture refusee : {refus}. Rien ecrit, sauvegarde intacte.", 1, op=op,
             written=False, dry_run=args.dry_run, **(extra or {}))

    terminer(args, path, original, lines, op, matched, extra)


def garder_masque(ext, original, regions, zone_seule, op, matched, extra):
    """Refuse (rien ecrit, sauvegarde intacte) une modification de masque qui sortirait de sa
    zone de code propre sans --force-structured, ou toucherait [diva_base]."""
    if ext not in MASQUES:
        return
    dehors, standard = ecarts_masque(original, regions, zone_seule)
    refus = refus_masque(ext, dehors, standard)
    if refus:
        fail(refus, 1, op=op, matched=matched, written=False, **(extra or {}))


def terminer(args, path, original, lines, op, matched, extra=None):
    """Fin commune au mode unitaire et au lot : apercu, garde « sans effet », controle AVANT la
    sauvegarde, sauvegarde, ecriture, controle apres ecriture (restauration si KO), resultat."""
    n0, n1 = len(original), len(lines)
    changed = (lines != original)
    extra = extra or {}

    # Ce que l'ecriture INTRODUIRAIT se controle AVANT l'apercu et AVANT la sauvegarde : un
    # --dry-run n'annonce plus un succes que l'ecriture refuserait, et un refus ne touche ni au
    # fichier ni a la sauvegarde glissante (elle gardait l'etat d'avant le patch precedent).
    # On n'impute que ce que CE patch introduit : les criteres absolus (encodage, CRLF, BOM)
    # toujours, les cumulatifs (mojibake, lignes > 251) seulement s'ils AUGMENTENT -- sinon
    # reparer un fichier deja sale serait impossible.
    try:
        data = octets_a_ecrire(lines)
    except UnicodeEncodeError as e:
        fail(f"caractere non encodable en ISO-8859-1 (position {e.start}) : {e.reason}. "
             f"Rien ecrit, sauvegarde intacte (verifier BOM/guillemet typographique/caractere "
             f"hors Latin-1).", 1, written=False, dry_run=args.dry_run)
    # Etat AVANT ecriture : sert a n'imputer a ce patch que les defauts qu'il INTRODUIT.
    brut = open(path, 'rb').read()
    avant = measure_file(brut)
    prevus = introduits_par(avant, measure_file(data))
    if prevus:
        fail("Ecriture refusee, rien ecrit, sauvegarde intacte. Cause(s) : " + ' ; '.join(prevus),
             1, issues=prevus, written=False, backup=None, dry_run=args.dry_run)

    if args.dry_run:
        print(json.dumps({"status": "ok", "path": os.path.abspath(path), "op": op, "dry_run": True,
                          "matched": matched, "lines_before": n0, "lines_after": n1, "changed": changed,
                          **extra},
                         ensure_ascii=False, indent=2))
        return

    # Rien a ecrire : le fichier porte deja exactement ces octets (un replace qui remet le
    # meme texte). On n'ecrit pas, et surtout on ne touche a aucune sauvegarde : en remplacer
    # une pour une operation sans effet perdait l'etat qu'elle gardait.
    if not changed and data == brut:
        print(json.dumps({"status": "ok", "path": os.path.abspath(path), "op": op,
                          "matched": matched, "lines_before": n0, "lines_after": n1,
                          "changed": False, "backup": None, "backup_replaced": False,
                          "reason": "rien a ecrire : le fichier porte deja ce contenu",
                          **extra},
                         ensure_ascii=False, indent=2))
        return

    # La cible doit pouvoir etre reecrite AVANT qu'on touche a la sauvegarde : en lecture seule
    # (ou verrouillee), la sauvegarde etait remplacee puis l'ecriture sortait en trace Python.
    # Ouverture en 'r+b', comme l'ecriture : 'wb' echoue sur un fichier cache sous Windows.
    try:
        with open(path, 'r+b'):
            pass
    except OSError as e:
        fail(f"Cible non inscriptible ({e.strerror}) : rien ecrit, sauvegarde intacte. Retirer "
             f"la lecture seule du fichier (ou le fermer s'il est ouvert ailleurs), puis relancer.",
             1, written=False, backup=None)

    backup = None
    backup_replaced = False
    if not args.no_backup:
        backup = path + SUFFIXE_SAUVEGARDE
        try:
            backup_replaced = os.path.exists(backup)
            if backup_replaced:
                os.remove(backup)          # backup glissant : on remplace l'ancien (evite le verrou 'hidden' a la reecriture)
            shutil.copy2(path, backup)
            set_hidden_windows(backup)
        except Exception as e:
            fail(f"Echec creation backup : {e}", 1)

    # Octets deja encodes et controles : l'ecriture ne peut plus echouer sur l'encodage, donc
    # la cible n'est jamais tronquee pour cette raison (#262). 'r+b' + truncate garde les
    # attributs du fichier et fonctionne sur un fichier cache.
    with open(path, 'r+b') as f:
        f.write(data)
        f.truncate()

    # Relecture du disque : ce qui y est reellement ecrit, meme doctrine d'imputation.
    apres = measure_file(open(path, 'rb').read())
    introduits = introduits_par(avant, apres)
    if introduits:
        detail = ' ; '.join(introduits)
        if backup and os.path.exists(backup):
            # Les octets de la sauvegarde, ecrits comme le patch ('r+b') : le source garde ses
            # propres attributs (copier le `.bak`, cache, le rendait invisible et non
            # reinscriptible).
            with open(backup, 'rb') as fb:
                ancien = fb.read()
            with open(path, 'r+b') as f:
                f.write(ancien)
                f.truncate()
            fail("Verification echouee apres ecriture -- fichier RESTAURE depuis le backup. "
                 "Cause(s) : " + detail,
                 1, backup=os.path.abspath(backup), issues=introduits, restored=True)
        # Sans backup (--no-backup), RIEN n'a ete restaure : ne pas le laisser croire.
        fail("Verification echouee apres ecriture et AUCUN backup disponible (--no-backup) : "
             "l'ecriture est CONSERVEE sur le disque, a corriger manuellement. Cause(s) : " + detail,
             1, backup=None, issues=introduits, restored=False)

    # Le patch est propre. Le fichier peut malgre tout rester invalide a cause de defauts
    # PREEXISTANTS : on le signale au lieu de certifier `verified: true` a tort.
    preexistants = issues_from(apres)

    resultat = {"status": "ok", "path": os.path.abspath(path), "op": op, "matched": matched,
                "lines_before": n0, "lines_after": n1, "changed": changed,
                "backup": (os.path.abspath(backup) if backup else None),
                "backup_replaced": backup_replaced,
                "verified": not preexistants, **extra}
    if preexistants:
        resultat["preexisting_issues"] = preexistants
        resultat["hint"] = ("Le patch lui-meme est propre, mais le fichier reste invalide a "
                            "cause de defauts PREEXISTANTS (non introduits par cette "
                            "operation) : les corriger avant compilation -- cf. "
                            "verify_encoding.py puis convert_file.py.")
    print(json.dumps(resultat, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
