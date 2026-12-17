#!/usr/bin/env python3
"""Linter principal pour fichiers DIVA (.dhsp, .dhsq, .dhsd, .dhsf, .dhpt, .dhps, .dhsi, .dhse, .sql).

Interface CLI :
    py scripts/lint_diva.py --path "fichier.dhsp" [--rules S01,S02] [--severity error|warning|info|all]
                            [--format json|text|summary] [--search-dir REP ...]
                            [--fail-on error|warning|info]
    py scripts/lint_diva.py --path "repertoire" [--recursive] [--extensions dhsp,dhsf]
                            [--exclude-pattern "*_old.*"] [--include-base] [...]   (audit)

Une sauvegarde ou une copie de travail (`ecran.dhsp.bak`, `ecran.dhsp.devkit.bak`,
`ecran.dhsp.bak_1234`, `ecran.dhsp.new`) est lintee sous son nom d'origine (`ecran.dhsp`) :
type, regles qui lisent le nom, inclus et dictionnaires cherches dans le meme repertoire.

Sortie JSON sur stdout, messages sur stderr.
Exit 0 = aucun constat rapporte au seuil --fail-on (defaut : error -- avertissements et infos
         ne font pas echouer) ;
exit 1 = au moins un constat rapporte au seuil ;
exit 2 = pas de verdict (usage, fichier introuvable ou illisible, extension non supportee,
         aucune regle connue dans --rules, erreur interne d'une regle).
Audit d'un repertoire : la meme regle sur l'ensemble -- 1 si un constat atteint le seuil ;
sinon 2 si un fichier est en echec ou si rien n'est analysable ; sinon 0. Les compagnons de
surcharge `<masque>_base` sont ecartes et comptes (--include-base). Un constat est un point a
verifier : la compilation fait foi.
"""

import argparse
import fnmatch
import json
import os
import re
import sys
import traceback
from collections import Counter

# Le decoupage en procedures et fonctions vit a cote (meme skill) ; le linter est aussi charge
# par son chemin (tests, autres scripts), sans son repertoire dans le chemin d'import.
_ICI = os.path.dirname(os.path.abspath(__file__))
if _ICI not in sys.path:
    sys.path.insert(0, _ICI)
from _structural_parser import parse_blocks  # noqa: E402

# ---------------------------------------------------------------------------
# Catalogue de regles
# ---------------------------------------------------------------------------

RULES = {
    # .dhsp — regles structurelles
    "S01": {"severity": "error",   "types": [".dhsp"], "desc": "Concatenation avec + au lieu de &"},
    "S02": {"severity": "warning", "types": [".dhsp"], "desc": "VRAI/FAUX au lieu de True/False"},
    # S03 retiree (2026-10-21) : la documentation Divalto permet une declaration apres beginp/beginf (page « Declaration des variables locales »)
    "S04": {"severity": "error",   "types": [".dhsp"], "desc": "Function sans FReturn"},
    "S10": {"severity": "error",   "types": [".dhsp"], "desc": "OverWrittenBy en .dhsp (source) au lieu de .dhop (compile)"},
    "S11": {"severity": "error",   "types": [".dhsp"], "desc": "Procedure/Function locale appelee avant sa definition, sans Proto"},
    "S12": {"severity": "error",   "types": [".dhsf", ".dhsp"], "desc": "Ligne physique > 251 caracteres (XWin refuse d'ouvrir le source)"},
    "S13": {"severity": "warning", "types": [".dhsp"], "desc": "Champ de dictionnaire recopie dans un champ plus court (valeur tronquee, ou 0 au-dela de la partie entiere)"},
    "S14": {"severity": "error",   "types": [".dhsp"], "desc": "Le fichier se declare lui-meme comme Module (directement, ou par un fichier qu'il inclut) -- erreur de compilation"},
    "S15": {"severity": "error",   "types": [".dhsp", ".dhsf"], "desc": "Calcul ou litteral passe a un parametre declare par adresse (&) -- la routine attend une variable"},
    "S16": {"severity": "error",   "types": [".dhsp", ".dhsf"], "desc": "Return dans une procedure ou une fonction sans Gosub (sortir par PReturn / FReturn)"},
    "S17": {"severity": "info",    "types": [".dhsp"], "desc": "Declaration de portee module (HFile, Record, variable) jamais citee dans le fichier (HORS jeu par defaut : --rules S17)"},
    "S18": {"severity": "error",   "types": [".dhsp", ".dhsf"], "desc": "Mot-cle de l'autre nature dans une routine : Beginp/Endp ou PReturn dans une Function, Beginf/Endf ou FReturn dans une Procedure"},
    "S19": {"severity": "error",   "types": [".dhsp", ".dhsf"], "desc": "Identifiant declare au nom d'une instruction du langage (Erreur 94 : Mot reserve du langage)"},
    # S05 retiree (2026-06-16) : un commentaire de fermeture EndP/EndF n'est pas une convention DIVA
    "S06": {"severity": "error",   "types": [".dhsf"], "desc": "Code DIVA dans un .dhsf hors [diva]...[/diva]"},
    # S09 (public en surcharge OverWrite -> Err 210) reportee a un linter semantique :
    # en regex on ne distingue pas une surcharge d'une nouvelle proc publique
    # (84 faux positifs mesures sur le code de surcharge reel).
    # .dhsp — regles langage interdit
    "L01": {"severity": "error",   "types": [".dhsp"], "desc": "ForEach keyword interdit"},
    "L02": {"severity": "error",   "types": [".dhsp"], "desc": "Try/Catch/Finally interdit"},
    "L03": {"severity": "error",   "types": [".dhsp"], "desc": "Class keyword interdit"},
    "L04": {"severity": "error",   "types": [".dhsp"], "desc": "Thread keywords interdits"},
    # .dhsp — regles Zoom
    # Z02 retiree (2026-11-03) : la documentation Divalto (page « Zoom.Ok ») dit que la donnee est testee au retour de la procedure -- un preturn n'est pas exige
    "Z03": {"severity": "warning", "types": [".dhsp"], "desc": "Prefixes domaine mixtes (GT_/RT_/GG_)"},
    "Z08": {"severity": "warning", "types": [".dhsp"], "desc": "Fonction GT_/RT_/GG_ appelee sans aucun des modules qui l'exposent"},
    # Z11 retiree (2026-11-03) : ni la documentation Divalto ni le standard X.13 n'exigent un Initialize_*_PostFetch apres un Seek_* -- au standard, aucun Seek_* n'est suivi d'un PostFetch sur l'enregistrement lu
    "Z12": {"severity": "warning", "types": [".dhsp"], "desc": "Procedure/Function GT_/RT_/GG_ sans SetPrefixeModule"},
    "Z14": {"severity": "info",    "types": [".dhsd"], "desc": "Champ [CHAMP] avec suffixe FK standard (rappel Check_*_Field_*)"},
    "Z15": {"severity": "warning", "types": [".dhsp"], "desc": "Check_*_Field_* appelle Find_<X> qu'aucun module declare lu ne definit (un module <ff>tmchk<x> sans source lue est cru sur son nom) -- Mot inconnu a la compilation"},
    # .dhsp — regles Module
    "M01": {"severity": "warning", "types": [".dhsp"], "desc": "Init_Module sans Get_CheckObject_Data"},
    "M02": {"severity": "warning", "types": [".dhsp"], "desc": "Record de reference <X>_INIT cite sans Initialize_<entite>_New(<X>_INIT) (Init_Module present)"},
    "M03": {"severity": "warning", "types": [".dhsp"], "desc": "A5_Stack_OutputMode sans A5_UnStack_OutputMode apparie"},
    "M04": {"severity": "warning", "types": [".dhsp"], "desc": "PreUpdate_recordSql sans majuser"},
    "M05": {"severity": "warning", "types": [".dhsp"], "desc": "Check_*_Field_* sans test <> vide"},
    # .dhsp — regles Framework
    "F02": {"severity": "warning", "types": [".dhsp"], "desc": "Prefixe domaine incorrect dans appels framework"},
    "F03": {"severity": "warning", "types": [".dhsp"], "desc": "WebRequestOpen sans WebRequestClose"},
    "F04": {"severity": "warning", "types": [".dhsp"], "desc": "JsonOpen sans JsonClose"},
    # .dhsq
    "S07": {"severity": "error",   "types": [".dhsq"], "desc": "Code DIVA detecte dans un .dhsq"},
    "R01": {"severity": "warning", "types": [".dhsq"], "desc": "Aucun <WHERE> ne filtre le dossier"},
    "R02": {"severity": "warning", "types": [".dhsq"], "desc": "Pas de OverWrittenBy"},
    "R03": {"severity": "warning", "types": [".dhsq"], "desc": "Fichier vide ou tres court"},
    "R04": {"severity": "warning", "types": [".dhsq"], "desc": "Nom de fichier non conforme"},
    "R05": {"severity": "warning", "types": [".dhsq"], "desc": "Balise <DictionarySql> absente du fichier .dhsq"},
    # R07 : reportee en V2 (analyse de flux requise) -- NON declaree ici, cf. rules-recordsql.md
    "R08": {"severity": "error",   "types": [".dhsq"], "desc": "Type 'Long' dans une condition <Where> -> utiliser int (hors de la grammaire documentee)"},
    "R09": {"severity": "error",   "types": [".dhsp", ".dhsf", ".dhsi"], "desc": "RecordSql consomme, absent de son .dhsq et de ses surcharges (renomme ? nom d'instance pris pour le nom du RecordSql ?) -- Erreur fatale 9 a la compilation"},
    "R10": {"severity": "warning", "types": [".dhsp", ".dhsf", ".dhsi"], "desc": "Macro Define = RecordSql qui nomme un RecordSql absent de son .dhsq"},
    "R11": {"severity": "error",   "types": [".dhsq"], "desc": "Surcharge que sa base ne nomme pas dans son OverWrittenBy (autre nom : Erreur 56 a la compilation)"},
    "R12": {"severity": "warning", "types": [".dhsp"], "desc": "Init() ou recherche sur l'instance dont la boucle lit le Reader : la ligne courante est remplacee"},
    "R13": {"severity": "error",   "types": [".dhsq"], "desc": "Champ masque pour SQL cite dans un <SELECT> (il n'est pas cree dans la table SQL)"},
    "R14": {"severity": "error",   "types": [".dhsq"], "desc": "Colonne typee sans Name= dans un RecordSql ZoomOptimize=Yes (la documentation y exige un Name)"},
    "R15": {"severity": "warning", "types": [".dhsp"], "desc": "UpdateWhere sans InitForUpdateWhere sur la meme instance plus haut dans la routine"},
    # CI — Regles shift-left moulinettes CI
    "CI01": {"severity": "info",    "types": [".dhsp", ".dhsq", ".dhsf", ".dhsi", ".dhse"], "desc": "SetModuleInfo/ModuleInfo absent (tracabilite SVN -- convention, HORS jeu par defaut : --rules CI01)"},
    "CI02": {"severity": "error",   "types": [".dhsp"], "desc": "Procedure/Function non PUBLIC dans TT/TE"},
    "CI03": {"severity": "warning", "types": [".dhsp", ".dhsf"], "desc": "Plusieurs Case directs sur le meme RecordSql sans composition avant la lecture"},
    "CI04": {"severity": "error",   "types": [".dhsp"], "desc": "Include de PC*.dhsp dans TT/TM"},
    "CI05": {"severity": "warning", "types": [".dhsq"], "desc": "#top sans #fetch (fuite)"},
    "CI06": {"severity": "error",   "types": [".dhsq"], "desc": "GROUP BY avec INSERT/UPDATE/DELETE=YES"},
    "CI07": {"severity": "warning", "types": [".sql"],  "desc": "Variable SQL casse incoherente"},
    "CI08": {"severity": "error",   "types": [".dhsq"], "desc": "Code enregistrement compare a une valeur de l'autre type"},
    "CI09": {"severity": "warning", "types": [".dhsq"], "desc": "SELECT TOP 1 au lieu de #TOP1"},
    "CI10": {"severity": "warning", "types": [".dhsp"], "desc": "Enregistrement ScrollBar (DDSYS.dhsd) declare au lieu de ScrollBar32"},
    "CI11": {"severity": "warning", "types": [".dhsp"], "desc": "Code mort apres RETURN"},
    # .dhsd
    # D01 et D02 retirees (2026-11-03) : elles ne lisaient que des lignes <nom>=<position>,<taille>, forme qu'aucun dictionnaire Divalto n'a (0 constat au standard X.13) -- positions d'une table : validate_dhsd.py de managing-diva-dictionaries (DICT01/DICT02)
    # D03 retiree (2026-10-01) : une table propre a l'integrateur sans zone U<Table> est valide
    "D04": {"severity": "warning", "types": [".dhsd"], "desc": "Champ reference dans [CHAMPS] sans [CHAMP] correspondant"},
    "D05": {"severity": "error",   "types": [".dhsd"], "desc": "Encodage UTF-8 detecte"},
    "D06": {"severity": "error",   "types": [".dhsd"], "desc": "Fins de ligne LF detectees"},
    "D07": {"severity": "error",   "types": [".dhsd"], "desc": "[/CHAMPS] manquant"},
    "D08": {"severity": "error",   "types": [".dhsd"], "desc": "[/TABLES] manquant"},
    "D09": {"severity": "error",   "types": [".dhsd"], "desc": "[/INDEX] manquant"},
    "D10": {"severity": "warning", "types": [".dhsd"], "desc": "Mauvais numero de table dans la CLE de l'index"},
    "D11": {"severity": "warning", "types": [".dhsd"], "desc": "Base nommee sans le prefixe du dictionnaire"},
    "D12": {"severity": "warning", "types": [".dhsd"], "desc": "Champ [CHAMP] hors PascalCase (hors canoniques Ce1..CeA)"},
    "D13": {"severity": "warning", "types": [".dhsd"], "desc": "Base [BASE] hors PascalCase"},
    "D14": {"severity": "warning", "types": [".dhsd"], "desc": "Index [INDEX] hors pattern Index_<Lettre>[_<Desc>]"},
    # .dhsf
    "E01": {"severity": "warning", "types": [".dhsf"], "desc": "Element graphique sans [presentation]"},
    "E08": {"severity": "warning", "types": [".dhsf"], "desc": "[diva_base] manquant"},
    "E09": {"severity": "warning", "types": [".dhsf"], "desc": "IDs dupliques"},
    "E10": {"severity": "error",   "types": [".dhsf"], "desc": "Encodage UTF-8 detecte"},
    "E12": {"severity": "warning", "types": [".dhsf"], "desc": "Code DIVA excessif dans [diva] (> 200 lignes)"},
    "E13": {"severity": "info",    "types": [".dhsf"], "desc": "Enregistrement declare mais non reference"},
    "E14": {"severity": "info",    "types": [".dhsf"], "desc": "Melange WPF/classique detecte"},
    "E15": {"severity": "info",    "types": [".dhsf"], "desc": "Page vide hors convention zoom"},
    "E16": {"severity": "error",   "types": [".dhsf"], "desc": "Champ audit (UserCr/UserMo/UserCrDh/UserMoDh) attendu mais absent du masque zoom"},
    "E17": {"severity": "warning", "types": [".dhsf"], "desc": "Ordre des groupboxes de l'onglet Identifiants non canonique"},
    "E18": {"severity": "info",    "types": [".dhsf"], "desc": "Positions X hors valeurs canoniques (5, 8, 10, 12, 14, 16, 18, 26) -- rapport de deviation"},
    "E19": {"severity": "warning", "types": [".dhsf"], "desc": "Taille d'ecran (nb_lig x nb_col) hors normes"},
    "E20": {"severity": "error",   "types": [".dhsf"], "desc": "Groupbox sous-dimensionne (taille_H < NbLignes * 10 + 18)"},
    "E21": {"severity": "warning", "types": [".dhsf"], "desc": "Gap insuffisant (< 8) entre deux groupbox consecutives sur meme colonne X"},
    "E22": {"severity": "error",   "types": [".dhsf", ".dhsi"], "desc": "Routine d'un module declare seulement dans [diva_base], appelee dans [diva] -- les Module ne s'heritent pas"},
    "E23": {"severity": "warning", "types": [".dhsf"], "desc": "Bouton de toolbar ou de menu a traitement sans identifiant (wid_ressource)"},
    "Z16": {"severity": "warning", "types": [".dhsf"], "desc": "Champ [champ] avec suffixe FK fiable dont [touches] n'a pas le f8=<zoom> attendu"},
    # .dhpt
    "P01": {"severity": "error",   "types": [".dhpt", ".dhps"], "desc": "Encodage UTF-8 detecte"},
    "P02": {"severity": "error",   "types": [".dhpt", ".dhps"], "desc": "Fins de ligne LF detectees"},
    "P04": {"severity": "error",   "types": [".dhps"], "desc": "En-tete invalide pour un .dhps (attendu xwin-sprojet / xwin-s-sprojet)"},
    "P05": {"severity": "error",   "types": [".dhpt"], "desc": "En-tete invalide pour un .dhpt (attendu xwin-projet / xwin-s-projet)"},
    "P06": {"severity": "error",   "types": [".dhps"], "desc": "Syntaxe fic avec espace dans [includes]"},
    "P07": {"severity": "error",   "types": [".dhps"], "desc": "Syntaxe fic sans espace dans [fichiers]"},
    "P09": {"severity": "info",    "types": [".dhps"], "desc": "zdiva.dhsp absent de [includes] (convention, HORS jeu par defaut : --rules P09)"},
    "P12": {"severity": "warning", "types": [".dhps"], "desc": "Section [autres] manquante"},
    "P13": {"severity": "warning", "types": [".dhpt"], "desc": "Sections obligatoires manquantes"},
    "P14": {"severity": "warning", "types": [".dhpt"], "desc": "Mot developpement sans accent dans profil"},
    "P15": {"severity": "warning", "types": [".dhpt"], "desc": "Mot developpement_x13.txt sans accent"},
}

# Regles HORS du jeu par defaut : elles auditent une CONVENTION, pas un defaut.
# Leur constat n'est ni une erreur de compilation ni un dysfonctionnement -- c'est
# une politique maison que le partenaire est libre de ne pas suivre. Les activer par
# defaut produirait du bruit de masse sur du code parfaitement legitime (cf. #243).
# Activation explicite : --rules CI01[,...]
REGLES_HORS_DEFAUT = {"CI01", "P09", "S17"}


# Regles de --rules qu'un dispatcher a reellement fait tourner : vide apres l'analyse, aucune ne
# s'appliquait au type du fichier -- rien n'a ete verifie.
REGLES_JOUEES = set()


def regle_active(rule_id, active_rules):
    """--rules absent -> tout SAUF REGLES_HORS_DEFAUT. --rules present -> la liste exacte."""
    if active_rules is None:
        return rule_id not in REGLES_HORS_DEFAUT
    if rule_id in active_rules:
        REGLES_JOUEES.add(rule_id)
        return True
    return False

# ---------------------------------------------------------------------------
# Utilitaires
# ---------------------------------------------------------------------------

def _lignes(texte):
    """Les lignes d'un source comme l'outil de lecture et Grep les numerotent : coupees sur LF
    (CRLF compris) seulement. str.splitlines() coupe aussi sur 0x85 -- une ellipse saisie sous
    Windows dans un commentaire --, 0x0B, 0x0C, 0x1C a 0x1E et un CR nu : un seul de ces octets
    decalait tous les numeros de ligne rapportes, et la suite d'un commentaire passait pour du
    code (#746)."""
    lignes = texte.replace("\r\n", "\n").split("\n")
    if lignes and lignes[-1] == "":
        lignes.pop()
    return lignes


def detect_utf8_bom(raw_bytes):
    """Detecte un BOM UTF-8."""
    return raw_bytes[:3] == b'\xef\xbb\xbf'


def detect_utf8_sequences(raw_bytes):
    """Detecte des sequences multi-octets UTF-8 (accents encodes en UTF-8)."""
    # Cherche des sequences 2-octets UTF-8 typiques (accents francais)
    # 0xC0-0xDF suivi de 0x80-0xBF
    i = 0
    count = 0
    while i < len(raw_bytes) - 1:
        b = raw_bytes[i]
        if 0xC0 <= b <= 0xDF and 0x80 <= raw_bytes[i + 1] <= 0xBF:
            count += 1
            i += 2
        elif 0xE0 <= b <= 0xEF and i + 2 < len(raw_bytes) and 0x80 <= raw_bytes[i + 1] <= 0xBF and 0x80 <= raw_bytes[i + 2] <= 0xBF:
            count += 1
            i += 3
        else:
            i += 1
    return count > 0


def is_utf8_encoded(raw_bytes):
    """Retourne True si le fichier semble encode en UTF-8 (BOM ou sequences)."""
    if detect_utf8_bom(raw_bytes):
        return True
    return detect_utf8_sequences(raw_bytes)


def has_lf_line_endings(raw_bytes):
    """Retourne True si le fichier contient des fins de ligne LF sans CR."""
    # Cherche \n qui n'est pas precede de \r
    for i, b in enumerate(raw_bytes):
        if b == 0x0A:  # LF
            if i == 0 or raw_bytes[i - 1] != 0x0D:  # pas precede de CR
                return True
    return False


def strip_comment(line):
    """Retire le commentaire DIVA : le caractere `;` (hors chaine) et tout ce qui le suit sur la
    ligne -- `;*` compris (Manuel de reference Diva, « Presentation du source »). `//` n'est pas un
    commentaire DIVA. Retourne la partie code de la ligne."""
    stripped = line.lstrip()
    # Cherche le premier ; qui n'est pas dans une chaine
    in_str = False
    quote_char = None
    for i, ch in enumerate(stripped):
        if not in_str and ch in ("'", '"'):
            in_str = True
            quote_char = ch
        elif in_str and ch == quote_char:
            in_str = False
        elif not in_str and ch == ';':
            return stripped[:i]
    return stripped


def is_comment_line(line):
    """True si la ligne est un commentaire DIVA : elle commence par `;` (`;*` compris). `//` n'est
    pas un commentaire DIVA (aucune ligne du standard X.13 ne commence ainsi)."""
    return line.lstrip().startswith(";")


# ---------------------------------------------------------------------------
# Ce que le fichier declare, fichiers inclus compris -- et ce qui n'a pas pu etre lu
# ---------------------------------------------------------------------------

# Repertoires ou chercher un fichier inclus ou un dictionnaire, apres celui du fichier analyse
# (option --search-dir, repetable). Une regle qui ne trouve pas ce qu'il lui faut ne conclut
# pas : elle le dit dans `non_verifie`.
REPERTOIRES_RECHERCHE = []
NON_VERIFIE = []
_CONTENUS_REPERTOIRES = {}


def noter_non_verifie(rule, line, raison):
    """Une regle qui ne peut pas conclure le dit, au lieu de lever ou de se taire."""
    NON_VERIFIE.append({"rule": rule, "line": line, "raison": raison})


def trouver_fichier(nom, depuis):
    """Chemin de `nom` (casse ignoree) : dans le repertoire du fichier `depuis`, puis dans
    REPERTOIRES_RECHERCHE. None s'il n'est nulle part."""
    cible = os.path.basename(nom.strip()).lower()
    for rep in [os.path.dirname(os.path.abspath(depuis))] + list(REPERTOIRES_RECHERCHE):
        if rep not in _CONTENUS_REPERTOIRES:
            try:
                _CONTENUS_REPERTOIRES[rep] = {f.lower(): f for f in os.listdir(rep)}
            except OSError:
                _CONTENUS_REPERTOIRES[rep] = {}
        if cible in _CONTENUS_REPERTOIRES[rep]:
            return os.path.join(rep, _CONTENUS_REPERTOIRES[rep][cible])
    return None


# `Module "x.dhop"`, `Module 'x.dhop'` et `Module x.dhop` compilent tous (standard X.13 : 80 % en
# quotes doubles, 16 % en simples, 3 % sans) ; casse ignoree, du mot-cle comme du nom. Meme
# lecture pour `Include`.
_DECLARATION = re.compile(r"""^\s*(Module|Include)\b\s*["']?\s*([^"'\s;]+)""", re.IGNORECASE)
# Une definition de routine : `[Public] Procedure Nom[(...)]`, `[Public] Function <type> Nom[(...)]`.
_DEFINITION = re.compile(r"^\s*(?:(?:public|private|protected|shared)\s+)*(?:function|procedure)\s+"
                         r"(?:\S+\s+)?(\w+)\s*(?:\(|$)", re.IGNORECASE)


def declarations(path, lines, _vus=None):
    """(modules declares, routines definies, fichiers inclus introuvables). Ce qu'un fichier
    inclus declare ou definit vaut pour le fichier qui l'inclut. Modules en minuscules
    (`gtpmficsql.dhop`), routines en majuscules."""
    vus = _vus if _vus is not None else {os.path.abspath(path).lower()}
    modules, definies, introuvables = set(), set(), []
    for line in lines:
        if is_comment_line(line) or line.lstrip().startswith(";"):
            continue
        m = _DEFINITION.match(strip_comment(line).rstrip())
        if m:
            definies.add(m.group(1).upper())
            continue
        m = _DECLARATION.match(line)
        if not m:
            continue
        nom = m.group(2).strip().lower()
        if m.group(1).lower() == "module":
            modules.add(os.path.basename(nom))
            continue
        chemin = trouver_fichier(nom, path)
        if chemin is None:
            introuvables.append(nom)
            continue
        if chemin.lower() in vus:
            continue
        vus.add(chemin.lower())
        try:
            with open(chemin, encoding="iso-8859-1", newline="") as f:
                inclus = _lignes(f.read())
        except OSError:
            introuvables.append(nom)
            continue
        sous_modules, sous_definies, sous_introuvables = declarations(chemin, inclus, vus)
        modules |= sous_modules
        definies |= sous_definies
        introuvables += sous_introuvables
    return modules, definies, introuvables


# ---------------------------------------------------------------------------
# Regles .dhsp
# ---------------------------------------------------------------------------

def _mask_string_contents(code):
    """Remplace le CONTENU des chaines par du vide, en gardant les delimiteurs.

    Evite qu'un caractere a l'interieur d'un litteral soit pris pour un
    operateur : `Modify('+','%2B',...)` -> `Modify('','',...)` (le '+' litteral
    disparait), tandis que `"a" + "b"` reste `"" + ""` (vraie concatenation).
    """
    code = re.sub(r"'[^']*'", "''", code)
    code = re.sub(r'"[^"]*"', '""', code)
    return code


def check_S01(lines, findings):
    """Concatenation avec + au lieu de &."""
    # Patterns : "string" + ou + "string"
    pat1 = re.compile(r'"[^"]*"\s*\+')
    pat2 = re.compile(r'\+\s*"[^"]*"')
    pat3 = re.compile(r"'[^']*'\s*\+")
    pat4 = re.compile(r"\+\s*'[^']*'")
    for i, line in enumerate(lines, 1):
        if is_comment_line(line):
            continue
        code = strip_comment(line)
        if not code:
            continue
        # Masquer le contenu des chaines : un '+' a l'interieur d'un litteral
        # (ex `'+'`) n'est PAS un operateur de concatenation (faux positif sinon).
        masked = _mask_string_contents(code)
        if pat1.search(masked) or pat2.search(masked) or pat3.search(masked) or pat4.search(masked):
            findings.append({
                "rule": "S01", "severity": "error", "line": i,
                "message": "Concatenation avec + au lieu de &",
                "context": line.rstrip()
            })


def check_S02(lines, findings):
    """VRAI/FAUX au lieu de True/False."""
    # Le compilateur traduit les minuscules en majuscules (doc Divalto, page « Alphabet ») :
    # vrai, Vrai et VRAI sont le meme mot (#677).
    pat = re.compile(r'\b(VRAI|FAUX)\b', re.IGNORECASE)
    for i, line in enumerate(lines, 1):
        if is_comment_line(line):
            continue
        code = strip_comment(line)
        m = pat.search(code)
        if m:
            findings.append({
                "rule": "S02", "severity": "warning", "line": i,
                "message": f"{m.group(1)} au lieu de {'True' if m.group(1).upper() == 'VRAI' else 'False'}",
                "context": line.rstrip()
            })


# check_S03 retiree (2026-10-21) : la documentation Divalto (page « Declaration des variables
# locales ») dit « Les variables locales peuvent etre declarees avant ou apres beginp/beginf. »
# La regle classait cette forme en erreur : 1 284 constats sur le standard X.13, qui compile (7
# une fois la casse ignoree, #677) -> regle supprimee, sans regle inverse.


def check_S04(lines, findings):
    """Function sans FReturn."""
    # Parser les blocs Function...EndF
    func_start = None
    func_name = None
    has_freturn = False
    # `[Public|Private|Protected] Function <type> <nom>` : la visibilite est facultative, et le
    # premier mot apres `Function` est le TYPE de retour, pas le nom (meme correction que
    # _structural_parser.py, #332). L'ancien motif `^\s*Function\s+(\w+)` ne voyait aucune
    # fonction precedee de sa visibilite et nommait les autres `int` ou `char` (#991).
    func_pat = re.compile(r'^\s*(?:(?:Public|Private|Protected)\s+)*Function\s+(\w+)(?:\s+(\w+))?',
                          re.IGNORECASE)
    endf_pat = re.compile(r'^\s*EndF\b', re.IGNORECASE)
    freturn_pat = re.compile(r'\bFReturn\b', re.IGNORECASE)

    for i, line in enumerate(lines, 1):
        if is_comment_line(line):
            continue
        m = func_pat.match(line)
        if m:
            # Si on etait deja dans une fonction (pas de EndF), signaler
            if func_start is not None and not has_freturn:
                findings.append({
                    "rule": "S04", "severity": "error", "line": func_start,
                    "message": f"Function {func_name} sans FReturn",
                    "context": ""
                })
            func_start = i
            func_name = m.group(2) or m.group(1)
            has_freturn = False
            continue
        if func_start is not None and freturn_pat.search(strip_comment(line)):
            has_freturn = True
        if func_start is not None and endf_pat.match(line):
            if not has_freturn:
                findings.append({
                    "rule": "S04", "severity": "error", "line": func_start,
                    "message": f"Function {func_name} sans FReturn",
                    "context": ""
                })
            func_start = None
            func_name = None
            has_freturn = False


# check_S05 retiree (2026-06-16) : un commentaire de fermeture EndP/EndF n'est
# pas exige par les conventions DIVA -> regle supprimee (faux positifs sur le
# code legacy non commente, sans signal utile).


def check_S10(lines, findings):
    """OverWrittenBy pointant un .dhsp (source) au lieu d'un .dhop (compile).

    Dans un programme .dhsp, la directive OverWrittenBy doit referencer l'objet
    COMPILE qui surcharge (`.dhop`), jamais le source `.dhsp` -- sinon la surcharge
    ne se charge pas au runtime.

    Regle scopee aux .dhsp uniquement : la forme compilee depend du type de fichier
    (.dhsp -> .dhop, .dhsq -> .dhoq, .dhsj -> reste .dhsj). Une regle generique
    "doit finir en .dhop" produirait des faux positifs sur les .dhsq (.dhoq).
    """
    pat = re.compile(r"""OverWrittenBy\s*=?\s*["']([^"']+)["']""", re.IGNORECASE)
    for i, line in enumerate(lines, 1):
        # Commentaire DIVA (`;`) : ne pas signaler un OverWrittenBy commente
        if is_comment_line(line):
            continue
        m = pat.search(line)
        if m and m.group(1).lower().endswith(".dhsp"):
            findings.append({
                "rule": "S10", "severity": "error", "line": i,
                "message": f"OverWrittenBy pointe un .dhsp source ({m.group(1)}) -- devrait pointer le .dhop compile",
                "context": line.rstrip()
            })


# Perimetre : `.dhsp` et `.dhsf` -- les deux types qu'atteste #198. Les
# `.dhpt`/`.dhps` en sont EXCLUS sur preuve contraire : le standard livre contient une
# ligne `filtres="??pp*;??pc*;..."` de 282 caracteres dans `divalto modules communs.dhpt`,
# fichier qui fonctionne -- la limite ne s'applique donc pas aux fichiers projet. Les
# autres types (`.dhsq`, `.dhsd`, `.dhsi`, `.dhse`) sont NON TESTES : aucune source
# reelle mesuree n'y depasse la limite, donc ni preuve ni contre-preuve.
# Longueur maximale d'une ligne PHYSIQUE. Au-dela, l'editeur XWin REFUSE D'OUVRIR le
# source ("Edition du fichier impossible : une ligne depasse 251 caracteres") alors que
# la compilation, elle, passe sans erreur (#198). Le `\` de continuation DIVA reste
# legitime : il coupe une ligne LOGIQUE en plusieurs lignes physiques, chacune devant
# rester sous la limite. Meme regle et meme raison que `writing-diva-files`
# (verify_encoding.py), ou elle garde le chemin d'ecriture.
MAX_LINE = 251


def check_S12(lines, findings):
    """S12 -- Ligne physique de plus de 251 caracteres : XWin refuse d'ouvrir le source."""
    for i, line in enumerate(lines, 1):
        n = len(line.rstrip("\r\n"))
        if n > MAX_LINE:
            findings.append({
                "rule": "S12", "severity": "error", "line": i,
                "message": f"Ligne physique de {n} caracteres (> {MAX_LINE}) : la compilation "
                           f"passe mais l'editeur XWin REFUSERA d'ouvrir ce fichier. Couper la "
                           f"ligne logique avec le caractere de continuation DIVA '\\' "
                           f"(il fonctionne aussi dans un If)",
                "context": line.rstrip()[:120] + ("..." if n > 120 else "")
            })


# Une procedure/fonction locale doit etre DECLAREE avant son premier appel : le
# compilateur DIVA resout les appels au fil du module. Le mot-cle `Proto` existe
# exactement pour lever cette contrainte -- "le prototype d'une fonction permet
# d'appeler la fonction avant qu'elle soit reellement definie" (Manuel de reference,
# "Les prototypes"). Mesure sur le standard X.13 : 37 appels anticipes, TOUS couverts
# par un `Proto` prealable, et aucun sans (#274).
# Une `Procedure` est suivie directement de son nom ; une `Function` est suivie de son
# TYPE DE RETOUR puis de son nom (`Function Int Verifier_Rubrique(...)`) -- verifie sur
# les 70 000 declarations `Function` du standard, dont la forme minimale est bien
# "type + nom". D'ou deux branches explicites plutot qu'un jeton optionnel ambigu : un
# motif `(\w+)` unique capturait `Int` comme nom de fonction.
S11_DEF_RE = re.compile(
    r'^\s*(?:(?:Public|Private|Protected)\s+)?'
    r'(?:(?P<proc>Procedure)\s+(?P<pname>\w+)'
    r'|(?P<func>Function)\s+\w+\s+(?P<fname>\w+))', re.IGNORECASE)
S11_PROTO_RE = re.compile(
    r'^\s*Proto\s+(?:Procedure|Function)\s+(?:\w+\s+)?(\w+)', re.IGNORECASE)
S11_APPEL_RE = re.compile(r'(?<![\w.])(\w+)\s*\(')


def check_S11(lines, findings):
    """S11 -- Appel d'une procedure/fonction locale definie plus bas, sans `Proto`."""
    protos = {}
    definitions = {}
    for i, line in enumerate(lines, 1):
        if is_comment_line(line):
            continue
        m = S11_PROTO_RE.match(line)
        if m:
            protos.setdefault(m.group(1).lower(), i)
            continue
        m = S11_DEF_RE.match(line)
        if m:
            nom = m.group("pname") or m.group("fname")
            genre = "Procedure" if m.group("proc") else "Function"
            definitions.setdefault(nom.lower(), (i, genre))

    for i, line in enumerate(lines, 1):
        if is_comment_line(line) or S11_DEF_RE.match(line) or S11_PROTO_RE.match(line):
            continue
        # Retirer le commentaire de MILIEU de ligne : sans ca, un `;a totaliser (...)`
        # ressemble a un appel de la procedure `Totaliser` (faux positif reel constate
        # dans cctmdeverse.dhsp du standard en mettant cette regle au point).
        code = strip_comment(line)
        for m in S11_APPEL_RE.finditer(code):
            nom = m.group(1).lower()
            if nom not in definitions:
                continue
            ligne_def, genre = definitions[nom]
            if ligne_def <= i:
                continue
            if nom in protos and protos[nom] < i:
                continue                       # prototype declare avant l'appel : legitime
            findings.append({
                "rule": "S11", "severity": "error", "line": i,
                "message": f"{genre} '{m.group(1)}' appelee ligne {i} mais definie ligne "
                           f"{ligne_def}, sans `Proto` prealable. Le compilateur DIVA exige "
                           f"une declaration avant l'appel : deplacer la definition plus haut, "
                           f"ou ajouter `Proto {genre} {m.group(1)}(...) ... EndProto` en tete",
                "context": line.rstrip()
            })
            break                              # un seul constat par ligne


def check_L01(lines, findings):
    """ForEach keyword."""
    pat = re.compile(r'\bForEach\b', re.IGNORECASE)
    for i, line in enumerate(lines, 1):
        if is_comment_line(line):
            continue
        if pat.search(strip_comment(line)):
            findings.append({
                "rule": "L01", "severity": "error", "line": i,
                "message": "ForEach keyword interdit en DIVA",
                "context": line.rstrip()
            })


def check_L02(lines, findings):
    """Try/Catch/Finally."""
    pat = re.compile(r'\b(Try|Catch|Finally)\b', re.IGNORECASE)   # casse ignoree (#677)
    for i, line in enumerate(lines, 1):
        if is_comment_line(line):
            continue
        code = strip_comment(line)
        m = pat.search(code)
        if m:
            findings.append({
                "rule": "L02", "severity": "error", "line": i,
                "message": f"{m.group(1)} keyword interdit en DIVA",
                "context": line.rstrip()
            })


def check_L03(lines, findings):
    """Class keyword."""
    pat = re.compile(r'\bClass\s+\w+', re.IGNORECASE)   # casse ignoree (#677)
    for i, line in enumerate(lines, 1):
        if is_comment_line(line):
            continue
        if pat.search(strip_comment(line)):
            findings.append({
                "rule": "L03", "severity": "error", "line": i,
                "message": "Class keyword interdit en DIVA",
                "context": line.rstrip()
            })


def check_L04(lines, findings):
    """Thread keywords."""
    pat = re.compile(r'\b(Thread|CreateThread|StartThread)\b', re.IGNORECASE)   # casse ignoree (#677)
    for i, line in enumerate(lines, 1):
        if is_comment_line(line):
            continue
        code = strip_comment(line)
        m = pat.search(code)
        if m:
            findings.append({
                "rule": "L04", "severity": "error", "line": i,
                "message": f"{m.group(1)} keyword interdit en DIVA",
                "context": line.rstrip()
            })


# check_Z02 retiree (2026-11-03) : elle exigeait un `preturn` dans les 3 lignes qui suivent
# `Zoom.Ok = 'I'/'S'/'C'`. La documentation Divalto (page « Zoom.Ok ») dit que la donnee « est
# testee par le zoom au retour des procedures de traitement », et la page « Preturn » que
# l'instruction est facultative. 1 208 constats sur les `.dhsp` du standard X.13 ; dans
# ZoomCreation et ZoomDuplication, `'C'` fait sauter la saisie de la cle : ce n'est pas un refus.
# Regle supprimee, sans regle inverse.


def check_Z03(lines, findings):
    """Prefixes domaine mixtes GT_/RT_/GG_."""
    prefixes_found = set()
    for line in lines:
        if is_comment_line(line):
            continue
        code = strip_comment(line)
        if re.search(r'\bGT_', code):
            prefixes_found.add("GT_")
        if re.search(r'\bRT_', code):
            prefixes_found.add("RT_")
        if re.search(r'\bGG_', code):
            prefixes_found.add("GG_")
    if len(prefixes_found) > 1:
        findings.append({
            "rule": "Z03", "severity": "warning", "line": 0,
            "message": f"Prefixes domaine mixtes detectes : {', '.join(sorted(prefixes_found))}",
            "context": ""
        })


# Les fonctions GT_/RT_/GG_ des modules proteges, et les modules qui les exposent : releve du graphe
# Divalto, dans `modules_fonctions.json` a cote de ce script. Le graphe fait foi. Une fonction qu'il
# ne connait pas (autre version de l'ERP) est jugee au mieux, au prefixe : un module qui expose des
# fonctions du meme prefixe suffit.
_MODULES_FONCTIONS = []


def modules_fonctions():
    """(version, {FONCTION: {module.dhop}}, {PREFIXE_: {module.dhop}}) ; None si la table manque."""
    if not _MODULES_FONCTIONS:
        chemin = os.path.join(os.path.dirname(os.path.abspath(__file__)), "modules_fonctions.json")
        try:
            with open(chemin, encoding="utf-8") as f:
                table = json.load(f)
        except (OSError, ValueError):
            return None
        par_fonction, par_prefixe = {}, {}
        for module, fonctions in table["modules"].items():
            for fonction in fonctions:
                par_fonction.setdefault(fonction.upper(), set()).add(module + ".dhop")
                par_prefixe.setdefault(fonction[:3].upper(), set()).add(module + ".dhop")
        _MODULES_FONCTIONS.append((table["version"], par_fonction, par_prefixe))
    return _MODULES_FONCTIONS[0]


_PREFIXE_DOMAINE = re.compile(r"\b((?:GT|RT|GG)_\w+)", re.IGNORECASE)
_PROTO = re.compile(r"^\s*(?:(?:public|private|protected|shared)\s+)*proto\b", re.IGNORECASE)


def check_Z08(path, lines, findings):
    """Fonction GT_/RT_/GG_ appelee sans aucun des modules qui l'exposent. Une procedure sans
    argument s'appelle sans parenthese : tout identifiant prefixe du code compte."""
    table = modules_fonctions()
    if table is None:
        noter_non_verifie("Z08", 0, "table des modules introuvable (modules_fonctions.json)")
        return
    version, par_fonction, par_prefixe = table
    declares, definies, introuvables = declarations(path, lines)
    connus = set().union(*par_prefixe.values())
    inconnus = sorted(m for m in declares if m not in connus)
    manquants = {}   # (modules acceptables, connue du graphe) -> [(fonction, ligne)]
    for i, line in enumerate(lines, 1):
        if is_comment_line(line):
            continue
        code = _mask_string_contents(strip_comment(line))
        if _DEFINITION.match(code.rstrip()) or _PROTO.match(code):
            continue
        for m in _PREFIXE_DOMAINE.finditer(code):
            fonction = m.group(1).upper()
            if fonction in definies:
                continue
            connue = fonction in par_fonction
            acceptables = par_fonction[fonction] if connue else par_prefixe.get(fonction[:3], set())
            if declares & acceptables:
                continue
            appels = manquants.setdefault((tuple(sorted(acceptables)), connue), [])
            if fonction not in (f for f, _ in appels):
                appels.append((fonction, i))
    for (acceptables, connue), appels in manquants.items():
        liste = ", ".join(f"{f} (L{l})" for f, l in appels)
        modules = " ou ".join(f'"{m}"' for m in acceptables)
        raisons = []
        if introuvables:
            raisons.append("fichier(s) inclus introuvable(s) : " + ", ".join(sorted(set(introuvables)))
                           + " (option --search-dir)")
        if inconnus and not connue:
            raisons.append("module(s) declare(s) inconnu(s) du graphe : " + ", ".join(inconnus))
        if raisons:
            noter_non_verifie("Z08", appels[0][1], f"{liste} : Module {modules} non declare, mais "
                                                   + " ; ".join(raisons))
            continue
        findings.append({
            "rule": "Z08", "severity": "warning", "line": appels[0][1],
            "message": (f"{liste} appelee(s) sans Module qui l'expose : declarer {modules} "
                        f"(graphe {version})" if connue else
                        f"{liste} : inconnue(s) du graphe {version}, et aucun Module du prefixe "
                        f"{appels[0][0][:3]} declare ({modules})"),
            "context": lines[appels[0][1] - 1].strip()[:120]
        })


# check_Z11 retiree (2026-11-03) : elle exigeait un `Initialize_*_PostFetch` dans les 5 lignes
# qui suivent un appel `Seek_*`. Dans la documentation Divalto (X.13), la recherche de `PostFetch`
# et de `Initialize_ART_PostFetch` ne rend aucune page ; au standard X.13, aucune des 4 030 lignes
# qui appellent un `Seek_*` n'est suivie d'un PostFetch sur l'enregistrement lu (les 6 qui en ont
# un dans les 5 lignes l'appellent dans la branche `Else`, sur un autre enregistrement), aucune des
# 1 364 fonctions `Seek_*` des Module Check n'en appelle, et 1 200 des 1 324 appels de PostFetch
# sont faits dans `Initialize_<X>_Duplication`. 4 024 constats sur les `.dhsp` du standard, et un
# sur l'objet metier que genere `generate_mchk.py`. Regle supprimee, sans regle inverse.


def check_Z12(lines, findings):
    """Procedure/Function GT_/RT_/GG_ sans SetPrefixeModule dans le corps."""
    proc_pat = re.compile(r'^\s*(Procedure|Function)\s+((GT|RT|GG)_\w+)', re.IGNORECASE)
    end_pat = re.compile(r'^\s*End[PF]\b', re.IGNORECASE)
    set_prefix_pat = re.compile(r'\bSetPrefixeModule\b', re.IGNORECASE)

    in_block = False
    block_start = None
    block_name = None
    has_set_prefix = False

    for i, line in enumerate(lines, 1):
        if is_comment_line(line):
            continue
        m = proc_pat.match(line)
        if m:
            if in_block and not has_set_prefix:
                findings.append({
                    "rule": "Z12", "severity": "warning", "line": block_start,
                    "message": f"{block_name} sans SetPrefixeModule",
                    "context": ""
                })
            in_block = True
            block_start = i
            block_name = m.group(2)
            has_set_prefix = False
            continue
        if in_block:
            if set_prefix_pat.search(strip_comment(line)):
                has_set_prefix = True
            if end_pat.match(line):
                if not has_set_prefix:
                    findings.append({
                        "rule": "Z12", "severity": "warning", "line": block_start,
                        "message": f"{block_name} sans SetPrefixeModule",
                        "context": ""
                    })
                in_block = False
                block_start = None
                block_name = None
                has_set_prefix = False


def check_M01(lines, findings):
    """Init_Module sans Get_CheckObject_Data."""
    data_code = ""
    for line in lines:
        if not is_comment_line(line):
            data_code += strip_comment(line) + "\n"
    if re.search(r'\bInit_Module\b', data_code, re.IGNORECASE):
        if not re.search(r'\b(GT|RT|GG)_Get_CheckObject_Data\b', data_code, re.IGNORECASE):
            findings.append({
                "rule": "M01", "severity": "warning", "line": 0,
                "message": "Init_Module sans appel a Get_CheckObject_Data",
                "context": ""
            })


_RECORD_DECL = re.compile(r"^\s*(?:(?:public|private|protected|shared)\s+)*record\b", re.IGNORECASE)
_NOM_INIT = re.compile(r"\b(\w+_INIT)\b", re.IGNORECASE)


def check_M02(lines, findings):
    """Record de reference <X>_INIT cite sans Initialize_<entite>_New(<X>_INIT), Init_Module present.

    Le record de reference est initialise par `Initialize_<entite>_New(<X>_INIT)` -- forme de
    1 202 des 1 264 Module Check du standard X.13, et du gabarit de `generate_mchk.py`. La regle ne
    cherchait que `= INIT`, qu'aucun Module Check du standard ne porte : elle levait sur 1 263
    d'entre eux. Un module sans record `<X>_INIT` (les modules communs `<domaine>tmchk000`), ou
    dont le record `<X>_INIT` n'est cite nulle part hors de sa declaration, n'a rien a initialiser.
    `= INIT`, la forme cherchee auparavant, reste acceptee."""
    codes = [strip_comment(line) for line in lines if not is_comment_line(line)]
    data_code = "\n".join(codes)
    if not re.search(r'\bInit_Module\b', data_code, re.IGNORECASE):
        return
    if re.search(r'=\s*INIT\b', data_code, re.IGNORECASE):
        return
    declares = {}
    for code in codes:
        if _RECORD_DECL.match(code):
            for m in _NOM_INIT.finditer(code):
                declares.setdefault(m.group(1).upper(), m.group(1))
    if not declares:
        return
    cites = set()
    for code in codes:
        if _RECORD_DECL.match(code):
            continue
        for m in _NOM_INIT.finditer(code):
            cites.add(m.group(1).upper())
    non_inities = []
    for cle, nom in sorted(declares.items()):
        if cle not in cites:
            continue
        if re.search(r"\bInitialize_\w+_New\s*\(\s*" + re.escape(nom) + r"\s*\)", data_code, re.IGNORECASE):
            continue
        non_inities.append(nom)
    if non_inities:
        findings.append({
            "rule": "M02", "severity": "warning", "line": 0,
            "message": "Record de reference %s cite, sans Initialize_<entite>_New(%s) : Init_Module "
                       "ne l'initialise pas" % (", ".join(non_inities), non_inities[0]),
            "context": ""
        })


def check_M03(lines, findings):
    """A5_Stack_OutputMode sans A5_UnStack_OutputMode apparie."""
    stack_count = 0
    unstack_count = 0
    for line in lines:
        if is_comment_line(line):
            continue
        code = strip_comment(line)
        stack_count += len(re.findall(r'\bA5_Stack_OutputMode\b', code, re.IGNORECASE))
        unstack_count += len(re.findall(r'\bA5_UnStack_OutputMode\b', code, re.IGNORECASE))
    if stack_count != unstack_count:
        findings.append({
            "rule": "M03", "severity": "warning", "line": 0,
            "message": f"A5_Stack_OutputMode ({stack_count}) != A5_UnStack_OutputMode ({unstack_count})",
            "context": ""
        })


def check_M04(lines, findings):
    """GT_PreUpdate_recordSql (ou RT_/GG_) sans majuser."""
    pat = re.compile(r'\b(GT|RT|GG)_PreUpdate_recordSql\b', re.IGNORECASE)
    for i, line in enumerate(lines, 1):
        if is_comment_line(line):
            continue
        code = strip_comment(line)
        m = pat.search(code)
        if m:
            if not re.search(r'\bmajuser\b', code, re.IGNORECASE):
                findings.append({
                    "rule": "M04", "severity": "warning", "line": i,
                    "message": f"{m.group(0)} sans majuser dans les parametres",
                    "context": line.rstrip()
                })


def check_M05(lines, findings):
    """Check_*_Field_* sans test <> vide."""
    # Detecter les blocs Procedure Check_*_Field_*
    proc_pat = re.compile(r'^\s*Procedure\s+(Check_\w+_Field_\w+)', re.IGNORECASE)
    end_pat = re.compile(r'^\s*EndP\b', re.IGNORECASE)
    ne_pat = re.compile(r"""<>\s*['"]\s*['"]|<>\s*''""")

    in_check = False
    check_name = None
    check_start = None
    has_ne_test = False

    for i, line in enumerate(lines, 1):
        if is_comment_line(line):
            continue
        m = proc_pat.match(line)
        if m:
            if in_check and not has_ne_test:
                findings.append({
                    "rule": "M05", "severity": "warning", "line": check_start,
                    "message": f"{check_name} sans test <> vide",
                    "context": ""
                })
            in_check = True
            check_name = m.group(1)
            check_start = i
            has_ne_test = False
            continue
        if in_check:
            code = strip_comment(line)
            if ne_pat.search(code):
                has_ne_test = True
            if end_pat.match(line):
                if not has_ne_test:
                    findings.append({
                        "rule": "M05", "severity": "warning", "line": check_start,
                        "message": f"{check_name} sans test <> vide",
                        "context": ""
                    })
                in_check = False
                check_name = None
                check_start = None
                has_ne_test = False


def check_F02(lines, findings, filepath):
    """Prefixe domaine incorrect dans appels framework."""
    basename = os.path.basename(filepath).lower()
    # Determiner le prefixe attendu du fichier
    expected = None
    if basename.startswith("gt"):
        expected = "GT_"
    elif basename.startswith("rt"):
        expected = "RT_"
    elif basename.startswith("gg"):
        expected = "GG_"
    if expected is None:
        return

    # Chercher les appels avec un mauvais prefixe
    wrong_prefixes = {"GT_", "RT_", "GG_"} - {expected}
    for wrong in wrong_prefixes:
        pat = re.compile(rf'\b{wrong}\w+', re.IGNORECASE)
        for i, line in enumerate(lines, 1):
            if is_comment_line(line):
                continue
            code = strip_comment(line)
            if pat.search(code):
                findings.append({
                    "rule": "F02", "severity": "warning", "line": i,
                    "message": f"Prefixe {wrong} dans un fichier {expected[:-1].lower()}*.dhsp",
                    "context": line.rstrip()
                })


def check_F03(lines, findings):
    """WebRequestOpen sans WebRequestClose."""
    open_count = 0
    close_count = 0
    for line in lines:
        if is_comment_line(line):
            continue
        code = strip_comment(line)
        open_count += len(re.findall(r'\b(WebRequestOpen|WebRequest)\b', code, re.IGNORECASE))
        close_count += len(re.findall(r'\bWebRequestClose\b', code, re.IGNORECASE))
    # WebRequest seul compte aussi comme open
    if open_count > 0 and close_count == 0:
        findings.append({
            "rule": "F03", "severity": "warning", "line": 0,
            "message": f"WebRequestOpen/WebRequest ({open_count}) sans WebRequestClose",
            "context": ""
        })
    elif open_count > close_count:
        findings.append({
            "rule": "F03", "severity": "warning", "line": 0,
            "message": f"WebRequestOpen ({open_count}) > WebRequestClose ({close_count})",
            "context": ""
        })


_ENTETE_ROUTINE = re.compile(r"^\s*(?:(?:public|private|protected|shared)\s+)*(?:function|procedure)\b(.*)$",
                             re.IGNORECASE)
_FIN_ROUTINE = re.compile(r"^\s*(?:endf|endp)\b", re.IGNORECASE)
# Boucles DIVA (manuel de reference, Structures de controle) : For..Next, Loop..Endloop,
# Repeat..Until, Do..Wend. Un `While` en debut de ligne n'ouvre rien : c'est le test d'un Do.
_DEBUT_BOUCLE = re.compile(r"^\s*(?:for|loop|repeat|do)\b", re.IGNORECASE)
_FIN_BOUCLE = re.compile(r"^\s*(?:next|endloop|until|wend)\b", re.IGNORECASE)


def check_F04(lines, findings):
    """JsonOpen sans JsonClose, routine par routine : une fermeture ailleurs dans le fichier ne
    compense pas une fuite. Un ticket rendu a l'appelant -- par un parametre `&` ou par `freturn`
    -- est a fermer chez lui : ce JsonOpen-la ne compte pas, sauf dans une boucle, ou seul le
    dernier ticket est rendu."""
    routines = [("(hors routine)", set(), [])]
    profondeur = 0
    for i, line in enumerate(lines, 1):
        code = "" if is_comment_line(line) else strip_comment(line)
        m = _ENTETE_ROUTINE.match(code)
        if m:
            entete = m.group(1)
            debut = entete.find("(")
            params = entete[debut + 1:entete.rfind(")")] if debut >= 0 else ""
            refs = {p.strip()[1:].strip().lower() for p in params.split(",") if p.strip().startswith("&")}
            nom = entete.split("(")[0].split()[-1] if entete.split("(")[0].split() else "?"
            routines.append((nom, refs, []))
            profondeur = 0
            continue
        if _FIN_BOUCLE.match(code):
            profondeur = max(0, profondeur - 1)
        routines[-1][2].append((i, code, profondeur > 0))
        if _DEBUT_BOUCLE.match(code):
            profondeur += 1
        if _FIN_ROUTINE.match(code):
            routines.append(("(hors routine)", set(), []))
            profondeur = 0
    for nom, refs, corps in routines:
        rendues = {m.group(1).lower() for _, code, _ in corps
                   for m in re.finditer(r"\bfreturn\s*\(?\s*(\w+)", code, re.IGNORECASE)}
        ouvertes, fermetures = [], 0
        for i, code, en_boucle in corps:
            fermetures += len(re.findall(r"\bJsonClose\b", code, re.IGNORECASE))
            for _ in re.finditer(r"\bJsonOpen\b", code, re.IGNORECASE):
                cible = re.search(r"(\w+)\s*=\s*JsonOpen\b", code, re.IGNORECASE)
                cible = cible.group(1).lower() if cible else None
                if not en_boucle and ((cible and (cible in refs or cible in rendues)) or
                                      re.search(r"\bfreturn\s*\(?\s*JsonOpen\b", code, re.IGNORECASE)):
                    continue
                ouvertes.append(i)
        if len(ouvertes) > fermetures:
            findings.append({
                "rule": "F04", "severity": "warning", "line": ouvertes[0],
                "message": f"{nom} : JsonOpen ({len(ouvertes)}) > JsonClose ({fermetures}) dans la routine",
                "context": lines[ouvertes[0] - 1].strip()[:120]
            })


# ---------------------------------------------------------------------------
# Regle R12 (.dhsp) -- Init() ou recherche sur l'instance d'un Reader, dans sa boucle (#967)
# ---------------------------------------------------------------------------
# Dans la boucle, l'instance du Reader porte la ligne courante (ReaderNext la charge). Un Init()
# (« initialise un RecordSql a espaces ») ou une requete qui recharge l'instance (Select : « renvoie
# la premiere ligne de resultat ») la remplace sans erreur : la suite du tour lit la ligne de la
# recherche. Ne sont pas signales : les conditions seules (elles ne lisent rien), GetCount (ne charge
# pas de ligne), ReaderOpen et ReaderSelect (Direct, Paging, fonctions `ReaderSelect_<Nom>`) : la
# documentation dit qu'ils rendent l'identifiant d'un Reader (pages « ReaderSelect », « Les
# Readers ») -- ce sont ReaderFirst, ReaderNext... qui lisent les lignes, et plusieurs Readers
# peuvent etre ouverts sur la meme instance. Chaines et commentaires ne sont pas lus.
# La fenetre est la boucle, pas « entre ReaderOpen et ReaderClose » : la sequence documentee pose ses
# conditions APRES le ReaderOpen. Un avertissement, pas une erreur : la regle ne sait pas si la
# recherche rend une autre ligne -- au standard X.13, son seul constat relit la ligne courante par sa
# propre cle avant de la mettre a jour.
# Une boucle lit le Reader de X si un ReaderNext sur X est dans son en-tete (`Loop` /
# `Do While` / `For`), dans le `While` d'un `Do` seul, dans son corps (`err = ReaderNext...` avant
# le `While`, ou sous un `If`) ou dans son `Until`. Est signale ce qui suit ce ReaderNext dans la
# boucle -- tout le corps quand il est dans l'en-tete ou dans le `Until`, ou quand la premiere ligne
# a ete lue juste avant la boucle. Non vu : une recherche faite dans une procedure appelee, une
# instance passee sous un autre nom, le code `[diva]` des masques.
_R12_NEXT_METHODE = re.compile(r"(?<![.\w])([A-Za-z_]\w*)\s*\.\s*(?:Direct|Paging)?ReaderNext\s*\(",
                               re.IGNORECASE)
_R12_NEXT_FONCTION = re.compile(r"\b\w*ReaderNext\w*\s*\(\s*([A-Za-z_]\w*)\s*[,)]", re.IGNORECASE)
_R12_METHODES = r"Init|Select|DirectSelect"
_R12_FONCTIONS = r"(?:\w+_)?(?:Select|DirectSelect|Seek|SeekAndLoad)_\w+"


def _r12_instance_lue(code):
    """L'instance dont la ligne lit le Reader (`X.ReaderNext(` ou `...ReaderNext...(X, ...)`), ou None."""
    if "readernext" not in code.lower():
        return None
    m = _R12_NEXT_METHODE.search(code) or _R12_NEXT_FONCTION.search(code)
    return m.group(1) if m else None


def _r12_operation(code, inst):
    """L'appel de la ligne qui remplace la ligne courante de `inst`, ou None."""
    e = re.escape(inst)
    m = re.search(r"(?<![.\w])%s\s*\.\s*(%s)\s*\(" % (e, _R12_METHODES), code, re.IGNORECASE)
    if m:
        return "%s.%s()" % (inst, m.group(1))
    m = re.search(r"\b(%s)\s*\(\s*%s\s*[,)]" % (_R12_FONCTIONS, e), code, re.IGNORECASE)
    return "%s(%s, ...)" % (m.group(1), inst) if m else None


def check_R12(lines, findings):
    """Init() ou recherche sur l'instance dont la boucle lit le Reader (voir le commentaire ci-dessus)."""
    code = ["" if is_comment_line(l) else _masque_chaines(strip_comment(l)) for l in lines]
    bornes = [k for k, t in enumerate(code) if _ENTETE_ROUTINE.match(t) or _FIN_ROUTINE.match(t)]
    for a, b in zip([0] + bornes, bornes + [len(code)]):
        _r12_segment(code, lines, a, b, findings)


def _r12_segment(code, lines, a, b, findings):
    """Une routine (ou le code hors routine) : ses boucles, puis les zones ou un Reader porte la ligne."""
    boucles, pile, lectures = [], [], []        # lectures : (ligne, instance, boucle qui la contient)
    for k in range(a, b):
        t = code[k]
        if not t.strip() or _ENTETE_ROUTINE.match(t) or _FIN_ROUTINE.match(t):
            continue
        inst = _r12_instance_lue(t)
        debut, fin = _DEBUT_BOUCLE.match(t), _FIN_BOUCLE.match(t)
        if fin and pile:
            bc = pile.pop()
            bc["fin"] = k
            if inst:
                lectures.append((k, inst, bc["no"]))
                bc["lit"].append((bc["debut"], inst))       # `Until ReaderNext...` : tout le corps
            boucles.append(bc)
        elif debut:
            bc = {"no": len(boucles) + len(pile), "debut": k, "fin": b,
                  "lit": [(k, inst)] if inst else [], "parent": pile[-1]["no"] if pile else None}
            pile.append(bc)
            if inst:
                lectures.append((k, inst, bc["no"]))
        elif inst:
            lectures.append((k, inst, pile[-1]["no"] if pile else None))
            if pile:
                pile[-1]["lit"].append((k, inst))           # ReaderNext du corps : la suite du tour
    boucles.extend(pile)                                    # boucle non fermee : jusqu'a la fin
    zones = []
    for bc in boucles:
        for depuis, inst in bc["lit"]:
            zones.append((depuis, bc["fin"], inst, bc["debut"]))
            # premiere ligne lue juste avant la boucle, au meme niveau : tout le corps la porte
            if depuis > bc["debut"] and any(k < bc["debut"] and i.lower() == inst.lower()
                                            and dans == bc["parent"] for k, i, dans in lectures):
                zones.append((bc["debut"], bc["fin"], inst, bc["debut"]))
    vues = set()
    for depuis, jusqu, inst, debut in sorted(zones):
        for k in range(depuis + 1, jusqu):
            if k in vues or not code[k].strip():
                continue
            op = _r12_operation(code[k], inst)
            if op:
                vues.add(k)
                findings.append({
                    "rule": "R12", "severity": "warning", "line": k + 1,
                    "message": f"{op} dans la boucle qui lit le Reader de {inst} (L{debut + 1}) : la ligne "
                               f"courante de {inst} est remplacee, sans erreur, et la suite du tour lit la "
                               f"ligne de la recherche -- faire la recherche sur une instance dediee "
                               f"(une relecture de la meme ligne par sa propre cle n'en change pas)",
                    "context": lines[k].strip()[:120]})


# ---------------------------------------------------------------------------
# Regle R15 (.dhsp) -- UpdateWhere sans InitForUpdateWhere sur la meme instance
# ---------------------------------------------------------------------------
# Documentation Divalto (page « InitForUpdateWhere ») : la methode « initialise un RecordSql a $0 » et
# « n'est a utiliser qu'avec la methode UpdateWhere » (#579). Trois formes d'appel : `<inst>.UpdateWhere()`, la fonction generee `UpdateWhere_<Vue>(<inst>,
# ...)` et l'alias de domaine `<DOM>_UpdateWhere_recordSql(<inst>, ...)` ; deux formes d'init :
# `<inst>.InitForUpdateWhere()` et `<DOM>_InitForUpdateWhere(<inst>)` (GT_, PV_ au standard). Est signale
# un UpdateWhere dont l'instance n'a pas recu d'init plus haut dans la meme routine. Mesure sur le standard
# X.13 : 32 UpdateWhere, tous precedes de leur init -- 0 constat. Signale a tort (faux positif connu) : une
# init faite dans une routine appelee, ou chez l'appelant pour une instance recue en parametre. Non vus :
# une init posee dans une branche (If, Switch), qui compte pour toute la suite de la routine, que la
# branche soit prise ou non ; `Rec.Inst.UpdateWhere()` (chemin pointe) et `UpdateWhere_(inst)` sans nom
# de vue, deux formes absentes du standard. La place de l'assignation des champs (apres l'init)
# n'est pas controlee : une variante qui la controlait levait 1 faux positif sur les 32.
_R15_INIT = (re.compile(r"(?<![.\w])([A-Za-z_]\w*)\s*\.\s*InitForUpdateWhere\s*\(", re.IGNORECASE),
             re.compile(r"\b\w+_InitForUpdateWhere\s*\(\s*([A-Za-z_]\w*)\s*\)", re.IGNORECASE))
_R15_UPDATE = (re.compile(r"(?<![.\w])([A-Za-z_]\w*)\s*\.\s*UpdateWhere\s*\(", re.IGNORECASE),
               re.compile(r"(?<![.\w])UpdateWhere_\w+\s*\(\s*([A-Za-z_]\w*)\s*[,)]", re.IGNORECASE),
               re.compile(r"\b\w+_UpdateWhere_recordSql\s*\(\s*([A-Za-z_]\w*)\s*[,)]", re.IGNORECASE))
_R15_PROTO = re.compile(r"^\s*proto\b", re.IGNORECASE)


def check_R15(lines, findings):
    """UpdateWhere sans InitForUpdateWhere sur la meme instance, plus haut dans la routine."""
    inits = set()
    for i, line in enumerate(lines, 1):
        if is_comment_line(line):
            continue
        code = _masque_chaines(strip_comment(line))
        if _ENTETE_ROUTINE.match(code) or _FIN_ROUTINE.match(code):
            inits = set()
            continue
        if _R15_PROTO.match(code):
            continue
        for morceau in code.split("|"):        # `|` separe deux instructions sur une ligne
            for pat in _R15_INIT:
                inits.update(m.group(1).lower() for m in pat.finditer(morceau))
            for pat in _R15_UPDATE:
                for m in pat.finditer(morceau):
                    inst = m.group(1)
                    if inst.lower() in inits:
                        continue
                    findings.append({
                        "rule": "R15", "severity": "warning", "line": i,
                        "message": f"UpdateWhere sur {inst} sans InitForUpdateWhere sur {inst} plus haut dans la "
                                   f"routine : la documentation reserve InitForUpdateWhere a UpdateWhere, et le "
                                   f"standard X.13 l'appelle avant chacun de ses UpdateWhere. Appeler {inst}.InitForUpdateWhere(), puis assigner les "
                                   f"champs a mettre a jour",
                        "context": line.rstrip()})


# ---------------------------------------------------------------------------
# Regle S06 (.dhsf) — Code DIVA hors [diva]...[/diva]
# ---------------------------------------------------------------------------

def check_S06(lines, findings):
    """Code DIVA dans un .dhsf hors bloc [diva...]...[/diva...].

    Les sections de code valides incluent [diva] ET [diva_base] (surcharges de
    masque), et toute variante [diva_xxx] -- elles ne doivent pas declencher S06.
    """
    diva_keywords = re.compile(
        r'\b(Procedure|Function|If|Loop|While|EndP|EndF|EndIf|EndLoop|BeginP|BeginF)\b',
        re.IGNORECASE
    )
    open_block = re.compile(r'^\[diva[a-z0-9_]*\]$')
    close_block = re.compile(r'^\[/diva[a-z0-9_]*\]$')
    attr_line = re.compile(r'^\s*[A-Za-z_][\w]*\s*=')
    in_diva_block = False
    for i, line in enumerate(lines, 1):
        stripped = line.strip().lower()
        if open_block.match(stripped):
            in_diva_block = True
            continue
        if close_block.match(stripped):
            in_diva_block = False
            continue
        # Ligne d'attribut .dhsf (cle=valeur, ex `wetype_trait=procedure`) : propriete
        # de masque, pas du code DIVA -> ne pas y chercher de mots-cles (faux positif).
        if attr_line.match(line):
            continue
        if not in_diva_block and diva_keywords.search(line):
            findings.append({
                "rule": "S06", "severity": "error", "line": i,
                "message": "Code DIVA detecte hors bloc [diva]...[/diva]",
                "context": line.rstrip()
            })


# check_S09 (public en surcharge -> Err 210) RETIREE le 2026-06-16 : non realisable
# proprement en regex. Le code de surcharge reel ajoute legitimement des procedures
# PUBLIQUES nouvelles dans un fichier OverWrite (84 faux positifs mesures sur corpus).
# Distinguer "surcharge d'une proc standard" d'une "nouvelle proc" exige la semantique
# (symboles du standard) -> reportee au linter semantique.


# ---------------------------------------------------------------------------
# Regles .dhsq
# ---------------------------------------------------------------------------

def check_S07(lines, findings):
    """Code DIVA detecte dans un .dhsq."""
    diva_keywords = re.compile(
        r'\b(Procedure|Function|If|Loop|While|EndP|EndF|EndIf|EndLoop|BeginP|BeginF)\b',
        re.IGNORECASE
    )
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        # Ignorer les commentaires XML
        if stripped.startswith("<!--") or stripped.startswith("-->"):
            continue
        if diva_keywords.search(stripped):
            findings.append({
                "rule": "S07", "severity": "error", "line": i,
                "message": "Code DIVA detecte dans un fichier .dhsq",
                "context": line.rstrip()
            })


# Type `Long` employe dans une condition <Where> : hors de la grammaire documentee. En DIVA le type
# long s'ecrit `L` (declaration de variable) et, dans un <Where>, le type entier
# est `int`. La casse des types valides (char/int/date/dh et leurs listes) est LIBRE dans
# le standard (`Int`, `CHAR`... corrects) -> on ne flague PAS la casse, uniquement
# le nom `Long` (0 occurrence dans le standard X.13 = 0 faux positif). NB : `String`
# est un type DIVA valide -> non signale.
WHERE_BAD_TYPE_RE = re.compile(r'\(\s*(Long)\b', re.IGNORECASE)


def check_R08(lines, findings):
    """Type `Long` dans une condition <Where> d'un .dhsq : hors de la grammaire documentee.

    Le type long DIVA s'ecrit `L` ; dans un <Where>, le type entier est `int`.
    `(Long X)` -> utiliser `(int X)`. La casse des types
    valides (char/int/date/dh et leurs listes) est libre et n'est PAS signalee.
    """
    in_where = False
    for i, line in enumerate(lines, 1):
        low = line.lower()
        opens = "<where>" in low or "<where " in low
        if in_where or opens:
            m = WHERE_BAD_TYPE_RE.search(line)
            if m:
                findings.append({
                    "rule": "R08", "severity": "error", "line": i,
                    "message": (
                        f"Type '{m.group(1)}' dans une condition <Where> -- le type entier "
                        f"est 'int' ici (le long DIVA s'ecrit 'L') : 'Long' n'est pas un type <Where> documente."
                    ),
                    "context": line.rstrip()
                })
        if opens:
            in_where = True
        if "</where>" in low:
            in_where = False


# Filtres dossier du standard X.13 : `X.Dos = MZ.Dos` (casse libre ; aussi `MZ.DosCpt`...),
# `#DOSCOMMUN` (les branches d'un aiguillage `SwitchSql` portent l'un ou l'autre), et le dossier
# passe en parametre (`X.Dos = Dos`). `X.Dos = Y.Dos` est une jointure, pas un filtre.
_FILTRE_DOSSIER = re.compile(r"mz\.dos\w*|#doscommun|\.dos\s*=\s*(?![$#]?\w+\s*\.)[A-Za-z_$#(]", re.IGNORECASE)
# Absence voulue, declaree par un commentaire du <WHERE> (le standard : `;!Pas de MZ.Dos car ...`).
_ABSENCE_DOSSIER_DECLAREE = re.compile(r"^\s*;.*\bpas de mz\.dos\b", re.IGNORECASE)
_BALISE_DHSQ = re.compile(r"^\s*<\s*([A-Za-z_]\w*)")
_CHAMPS_DES_TABLES = {}


def est_surcharge_dhsq(data):
    """Un dictionnaire de RecordSql de surcharge porte `OverWrite=` (non vide) dans son <DictionarySql>."""
    entete = re.search(r"<\s*DictionarySql\b[^>]*>", data, re.IGNORECASE)
    return bool(entete and re.search(r"""\boverwrite\s*=\s*["']?[^"'\s>]""", entete.group(0), re.IGNORECASE))


def champs_des_tables(chemin):
    """{TABLE: {CHAMP}} des blocs [TABLE] d'un .dhsd (noms en majuscules). Seul le [CHAMPS] d'un
    bloc [TABLE] compte : un [INDEX] a aussi le sien."""
    if chemin not in _CHAMPS_DES_TABLES:
        tables, table, dans_table, dans_champs = {}, None, False, False
        try:
            with open(chemin, encoding="iso-8859-1") as f:
                for ligne in f:
                    s = ligne.strip()
                    u = s.upper()
                    if u == "[TABLE]":
                        table, dans_table, dans_champs = None, True, False
                    elif u == "[CHAMPS]":
                        dans_champs = dans_table and table is not None
                    elif u == "[/CHAMPS]":
                        dans_champs = False
                    elif u.startswith("["):
                        dans_table = dans_champs = False
                    elif dans_table and s[:4].lower() == "nom=":
                        nom = s[4:].split(",")[0].strip().upper()
                        if dans_champs:
                            tables[table].add(nom)
                        elif table is None and nom:
                            table = nom
                            tables.setdefault(table, set())
        except OSError:
            pass
        _CHAMPS_DES_TABLES[chemin] = tables
    return _CHAMPS_DES_TABLES[chemin]


def check_R01(path, data, findings):
    """Aucun <WHERE> du fichier ne filtre le dossier. Muet sur une surcharge (`OverWrite=` du
    <DictionarySql> : d'apres la documentation, ses criteres s'ajoutent a ceux du standard par un
    ET), sur un fichier sans <WHERE>, quand un commentaire du <WHERE> declare l'absence voulue
    (`; Pas de MZ.Dos : <raison>`), et quand aucune table des <FROM> n'a de champ Dos -- lu au
    dictionnaire ; dictionnaire ou table introuvable : `non_verifie`."""
    if est_surcharge_dhsq(data):
        return
    defaut = re.search(r"""defaultDictionary\s*=\s*["']?([\w.\-]+\.dhsd)""", data, re.IGNORECASE)
    defaut = defaut.group(1) if defaut else None
    textes, tables, section, a_where, declaree = [], [], None, False, False
    for line in _lignes(data):
        m = _BALISE_DHSQ.match(line)
        if m:
            section = m.group(1).lower()
            a_where = a_where or section == "where"
            continue
        if line.lstrip().startswith(";"):
            if section == "where":
                declaree = declaree or bool(_ABSENCE_DOSSIER_DECLAREE.match(line))
            continue
        if section == "where":
            textes.append(strip_comment(line))
        elif section == "from":
            code = strip_comment(line).split()
            dico = code[0] if code and code[0].lower().endswith(".dhsd") else None
            table = (code[1] if len(code) > 1 else None) if dico else (code[0] if code else None)
            if table and re.match(r"^[A-Za-z_]\w*$", table):
                tables.append((dico, table))
    if a_where and not declaree and not _FILTRE_DOSSIER.search("\n".join(textes)):
        if tables:
            inconnues, avec_dos = [], False
            for dico, table in tables:
                nom = dico or defaut
                chemin = trouver_fichier(nom, path) if nom else None
                champs = champs_des_tables(chemin).get(table.upper()) if chemin else None
                if champs is None:
                    inconnues.append(f"{table} ({nom or 'dictionnaire inconnu'})")
                elif "DOS" in champs:
                    avec_dos = True
            if not avec_dos and not inconnues:
                return   # aucune table n'a de champ Dos : rien a filtrer
            if not avec_dos:
                noter_non_verifie("R01", 0, "aucun <WHERE> ne filtre le dossier, mais table(s) introuvable(s) "
                                  "dans un dictionnaire : " + ", ".join(inconnues) + " (option --search-dir)")
                return
        findings.append({
            "rule": "R01", "severity": "warning", "line": 0,
            "message": ("Aucun <WHERE> ne filtre le dossier (X.Dos = MZ.Dos, #DOSCOMMUN, X.Dos = <parametre>) ; "
                        "si c'est voulu, le declarer dans le <WHERE> : ; Pas de MZ.Dos : <raison>"),
            "context": ""
        })


def check_R02(data, findings):
    """Pas de OverWrittenBy (recherche insensible a la casse -- ERP X.13 utilise lowercase).
    Muet sur une surcharge : elle porte OverWrite=."""
    if "overwrittenby" not in data.lower() and not est_surcharge_dhsq(data):
        findings.append({
            "rule": "R02", "severity": "warning", "line": 0,
            "message": "Pas de OverWrittenBy dans le fichier",
            "context": ""
        })


def check_R03(lines, findings):
    """Fichier vide ou tres court."""
    non_empty = [l for l in lines if l.strip()]
    if len(non_empty) < 5:
        findings.append({
            "rule": "R03", "severity": "warning", "line": 0,
            "message": f"Fichier tres court ({len(non_empty)} lignes non vides)",
            "context": ""
        })


def check_R04(filepath, findings):
    """Nom de fichier non conforme."""
    basename = os.path.basename(filepath).lower()
    # Les .dhsq doivent suivre un pattern type xxxrecordsql.dhsq
    # Le prefixe peut porter un chiffre : 39 des 267 .dhsq du standard X.13 commencent par `a5`
    # (a5rscal.dhsq...) et etaient signales a tort.
    if not re.match(r'^[a-z][a-z0-9]{1,3}\w+\.dhsq$', basename):
        findings.append({
            "rule": "R04", "severity": "warning", "line": 0,
            "message": f"Nom de fichier potentiellement non conforme : {basename}",
            "context": ""
        })


def check_R05(data, findings):
    """Balise <DictionarySql> absente du fichier .dhsq. La casse est libre : 11 des 267 .dhsq du
    standard X.13 ecrivent `<DICTIONARYSQL` ou une autre graphie (#1006)."""
    if not re.search(r"<\s*DictionarySql\b", data, re.IGNORECASE):
        findings.append({
            "rule": "R05", "severity": "warning", "line": 0,
            "message": "Balise <DictionarySql> absente — le fichier n'est peut-etre pas un .dhsq valide",
            "context": ""
        })


# ---------------------------------------------------------------------------
# R09-R11 -- un RecordSql et ses consommateurs, une surcharge et sa base (d'un fichier a l'autre)
# ---------------------------------------------------------------------------
# Un consommateur nomme un RecordSql : `RecordSql "<x>.dhoq" <nom> [<instance>]` dans le code, ou une
# ligne `"<x>.dhoq",,<nom>,<instance>,...` dans le [enregistrements] d'un masque. Le RecordSql se lit
# dans `<x>.dhsq` (repertoire du fichier, puis --search-dir). Le compilateur ignore la casse (au
# standard X.13, 4 353 des 10 617 consommations n'ont pas celle de la definition, et compilent) : on
# compare sans casse. Un nom absent est l'`Erreur fatale 9 : Erreur dictionnaire : RecordSql absent`
# de la compilation -- mesure : un build qui echoue ecrase l'objet de l'ecran (61 486 -> 1 024 octets).
# Les guillemets autour du fichier sont facultatifs, comme pour `Module` : au standard X.13, 1 310 des
# 10 112 declarations lues s'ecrivent sans, et R09 n'en lisait que 8 802 (#551). Le second mot est le NOM du
# RecordSql, le troisieme l'instance : `RecordSql <x>.dhoq <instance>` a deux mots fait chercher un
# RecordSql de ce nom -- meme Erreur fatale 9 qu'un RecordSql renomme.
_RS_DECLARATION = re.compile(r"""\bRecordSql\s+["']?([\w.\-]+\.dhoq)["']?\s+(\w+)""", re.IGNORECASE)
_RS_DEFINE = re.compile(r"""^\s*Define\s+\w+\s*=\s*RecordSql\s+["']?([\w.\-]+\.dhoq)["']?\s+(\w+)""",
                        re.IGNORECASE)
_RS_ENREGISTREMENT = re.compile(r"""^\s*"([^"]+\.dhoq)"\s*,[^,]*,\s*(\w+)\s*,""", re.IGNORECASE)
_RS_NOM = re.compile(r"""<\s*RecordSql\b[^>]*?\bName\s*=\s*["']?(\w+)""", re.IGNORECASE)
_RS_ATTRIBUT = r"""\b%s\s*=\s*["']?([\w.\-]+)"""
_DICTIONNAIRES_RS = {}
_CONSOMMATIONS_RS = {}


def _entete_dhsq(texte):
    """(overwrite, overwrittenby, ligne) du <DictionarySql> d'un texte de .dhsq ; None si absent."""
    for i, ligne in enumerate(texte.splitlines(), 1):
        if is_comment_line(ligne):
            continue
        m = re.search(r"<\s*DictionarySql\b[^>]*>", ligne, re.IGNORECASE)
        if m:
            ow = re.search(_RS_ATTRIBUT % "overwrite", m.group(0), re.IGNORECASE)
            owb = re.search(_RS_ATTRIBUT % "overwrittenby", m.group(0), re.IGNORECASE)
            return (ow.group(1) if ow else None, owb.group(1) if owb else None, i)
    return None


def _dictionnaire_rs(chemin):
    """{'noms': {nom en minuscules: nom}, 'overwrittenby': ...} d'un .dhsq (lignes `;` ignorees)."""
    if chemin not in _DICTIONNAIRES_RS:
        try:
            with open(chemin, "rb") as f:
                texte = f.read().decode("iso-8859-1")
        except OSError:
            texte = ""
        noms = {}
        for ligne in texte.splitlines():
            if is_comment_line(ligne):
                continue
            for m in _RS_NOM.finditer(ligne):
                noms.setdefault(m.group(1).lower(), m.group(1))
        entete = _entete_dhsq(texte)
        _DICTIONNAIRES_RS[chemin] = {"noms": noms, "overwrittenby": entete[1] if entete else None}
    return _DICTIONNAIRES_RS[chemin]


def _noms_recordsql(chemin):
    """Les noms (minuscules -> nom) definis par un .dhsq et par ses surcharges, suivies par
    OverWrittenBy sur plusieurs niveaux quand elles sont trouvees (un nom peut n'etre defini que
    dans la surcharge)."""
    noms, vus = {}, set()
    while chemin and chemin.lower() not in vus and len(vus) < 10:
        vus.add(chemin.lower())
        d = _dictionnaire_rs(chemin)
        for k, v in d["noms"].items():
            noms.setdefault(k, v)
        suivant = d["overwrittenby"]
        chemin = trouver_fichier(os.path.splitext(suivant)[0] + ".dhsq", chemin) if suivant else None
    return noms


def _consommations_rs(path, lines):
    """[(ligne, dhoq, nom, macro)] des RecordSql nommes par un .dhsp, ou par le [diva] et le
    [enregistrements] d'un masque -- jamais par [diva_base], la copie figee du standard."""
    if path in _CONSOMMATIONS_RS:
        return _CONSOMMATIONS_RS[path]
    masque = os.path.splitext(path)[1].lower() in (".dhsf", ".dhsi")
    res, section = [], None
    for i, line in enumerate(lines, 1):
        if masque:
            m = _SECTION_DIVA.match(line)
            s = line.strip().lower()
            if m:
                nom = m.group(1).lower()
                section = None if nom.startswith("/") else nom
                continue
            if s.startswith("[") and s.endswith("]") and section != "diva":
                section = s[1:-1]
                continue
            if section == "enregistrements":
                e = _RS_ENREGISTREMENT.match(line)
                if e:
                    res.append((i, e.group(1).lower(), e.group(2), False))
                continue
            if section != "diva":
                continue
        if is_comment_line(line):
            continue
        code = strip_comment(line)
        d = _RS_DEFINE.match(code)
        if d:
            res.append((i, d.group(1).lower(), d.group(2), True))
            continue
        for m in _RS_DECLARATION.finditer(code):
            res.append((i, m.group(1).lower(), m.group(2), False))
    _CONSOMMATIONS_RS[path] = res
    return res


def _check_rs_consomme(path, lines, findings, macro):
    """R09 (declaration) ou R10 (macro `Define`) : un RecordSql nomme, absent de son .dhsq et de ses
    surcharges. `.dhsq` introuvable : `non_verifie`, une ligne par fichier, jamais un constat."""
    introuvables = {}
    for i, dhoq, nom, est_macro in _consommations_rs(path, lines):
        if est_macro != macro:
            continue
        source = os.path.splitext(dhoq)[0] + ".dhsq"
        chemin = trouver_fichier(source, path)
        if chemin is None:
            introuvables.setdefault(source, []).append(i)
            continue
        noms = _noms_recordsql(chemin)
        if nom.lower() in noms:
            continue
        definis = ", ".join(sorted(noms.values(), key=str.lower)[:8]) + \
            (", ..." if len(noms) > 8 else "")
        if macro:
            findings.append({
                "rule": "R10", "severity": "warning", "line": i,
                "message": f"La macro nomme le RecordSql {nom}, absent de {os.path.basename(chemin)} "
                           f"et de ses surcharges : elle casse la compilation la ou elle est "
                           f"developpee (definis : {definis or 'aucun'})",
                "context": lines[i - 1].strip()[:120]
            })
        else:
            findings.append({
                "rule": "R09", "severity": "error", "line": i,
                "message": f"RecordSql {nom} absent de {os.path.basename(chemin)} et de ses "
                           f"surcharges -- la compilation refuse (Erreur fatale 9 : RecordSql "
                           f"absent) ; renomme ? ou nom d'instance pris pour le nom du RecordSql : "
                           f"une instance s'ecrit RecordSql <fichier>.dhoq <NomRecordSql> <instance> "
                           f"(definis : {definis or 'aucun'})",
                "context": lines[i - 1].strip()[:120]
            })
    code = "R10" if macro else "R09"
    for source, lignes in sorted(introuvables.items()):
        noter_non_verifie(code, lignes[0],
                          f"{len(lignes)} RecordSql de {source} non verifie(s) : fichier introuvable "
                          f"(option --search-dir vers les sources livrees)")


def check_R09(path, lines, findings):
    _check_rs_consomme(path, lines, findings, macro=False)


def check_R10(path, lines, findings):
    _check_rs_consomme(path, lines, findings, macro=True)


def check_R11(path, data, findings):
    """Une surcharge (`OverWrite=<base>.dhoq`) que sa base ne nomme pas : seul le dictionnaire nomme
    par le `OverWrittenBy` de la base est charge avec elle (documentation : « Nom du dictionnaire
    qui surcharge le dictionnaire courant »). La base en nomme un autre : la compilation refuse
    (`Erreur 56 : Le fichier <base>.dhoq doit avoir <declaree>.dhoq comme surcharge et non pas
    <nom>.dhoq` -- constat d'un essai de compilation, #947). La base n'en declare aucun : non
    observe (ni a la compilation, ni a l'execution). Base introuvable : `non_verifie`."""
    entete = _entete_dhsq(data)
    if not entete or not entete[0]:
        return
    base, _owb, ligne = entete
    nom = os.path.basename(path).lower()
    for suffixe in (".new", ".tmp"):   # un fichier de travail est juge sur l'extension qui precede
        if nom.endswith(suffixe):
            nom = nom[:-len(suffixe)]
    soi = os.path.splitext(nom)[0]
    chemin = trouver_fichier(os.path.splitext(base)[0] + ".dhsq", path)
    if chemin is None:
        noter_non_verifie("R11", ligne, f"base {os.path.splitext(base)[0]}.dhsq introuvable : on ne "
                                        f"sait pas si elle charge cette surcharge (option --search-dir)")
        return
    declare = _dictionnaire_rs(chemin)["overwrittenby"]
    if declare and os.path.splitext(os.path.basename(declare))[0].lower() == soi:
        return
    findings.append({
        "rule": "R11", "severity": "error", "line": ligne,
        "message": (f"Surcharge que sa base ne nomme pas : {os.path.basename(chemin)} declare "
                    f"OverWrittenBy={declare}, pas {soi}.dhoq -- la compilation refuse (Erreur 56). "
                    f"Seul {declare} est accepte : un nom canonique, peut-etre deja pris par un autre "
                    f"developpement -- verifier la cible avant de renommer" if declare else
                    f"Surcharge que sa base ne nomme pas : {os.path.basename(chemin)} ne declare aucun "
                    f"OverWrittenBy -- une surcharge n'est chargee qu'avec le dictionnaire que nomme "
                    f"l'OverWrittenBy de sa base (effet a la compilation non observe)"),
        "context": data.splitlines()[ligne - 1].strip()[:120]
    })


# R13 -- un champ « Masque pour SQL » cite dans un <SELECT>. Le 4e drapeau de `Flags=` d'un [CHAMP] est
# cette case (skill managing-diva-dictionaries) ; documentation Divalto, page « Champs » : « Si "oui", le
# champ n'apparait pas dans le fichier SQL ; il n'est pas cree dans la table SQL. » (#1006). Un [PROPLOC]
# de la table peut redefinir le
# drapeau (ses attributs precedent le `Nom=` qu'ils visent ; `i` = herite). Lu : `<X>.<Champ>` en tete
# de ligne du <SELECT> ; `<X>` est resolu par les lignes de table du <FROM> et des jointures
# (`[<dico>.dhsd] <TABLE> [as <alias>]` : une table d'un autre dictionnaire, #1006), sinon cherche dans
# le dictionnaire par defaut. Dictionnaire introuvable : `non_verifie`. Mesure sur le standard X.13 : 0.
_DRAPEAUX_MASQUE_SQL = {}


def drapeaux_masque_sql(chemin):
    """({CHAMP: 4e drapeau du [CHAMP]}, {TABLE: {CHAMP: 4e drapeau redefini par [PROPLOC]}}) d'un .dhsd,
    noms en majuscules."""
    if chemin not in _DRAPEAUX_MASQUE_SQL:
        globaux, locaux, section, champ, table, attente = {}, {}, None, None, None, None
        try:
            with open(chemin, encoding="iso-8859-1") as f:
                for ligne in f:
                    s = ligne.strip()
                    u = s.upper()
                    if u.startswith("["):
                        section = u
                        if u == "[CHAMP]":
                            champ = None
                        if u == "[TABLE]":
                            table = None
                        attente = None
                        continue
                    if section == "[CHAMP]" and u.startswith("NOM="):
                        champ = s[4:].split(",")[0].strip().upper()
                    elif section == "[CHAMP]" and u.startswith("FLAGS=") and champ:
                        v = s[6:].split(",")
                        if len(v) > 3:
                            globaux[champ] = v[3].strip().lower()
                    elif section == "[TABLE]" and u.startswith("NOM=") and table is None:
                        table = s[4:].split(",")[0].strip().upper()
                        locaux.setdefault(table, {})
                    elif section == "[PROPLOC]" and table and u.startswith("FLAGS="):
                        v = s[6:].split(",")
                        attente = v[3].strip().lower() if len(v) > 3 else None
                    elif section == "[PROPLOC]" and table and u.startswith("NOM="):
                        if attente and attente != "i":
                            locaux[table][s[4:].split(",")[0].strip().upper()] = attente
                        attente = None
        except OSError:
            pass
        _DRAPEAUX_MASQUE_SQL[chemin] = (globaux, locaux)
    return _DRAPEAUX_MASQUE_SQL[chemin]


_R13_SECTIONS_TABLES = {"from", "join", "leftjoin", "rightjoin", "fulljoin", "crossjoin"}


def _tables_nommees_dhsq(lignes):
    """{NOM en majuscules: (dictionnaire ou None, TABLE)} des lignes de table des sections <FROM> et de
    jointure d'UN RecordSql (`<JOIN01>` compris : 118 au standard X.13) : `[<dico>.dhsd] <TABLE> [as <alias>]`
    -- le nom de la table et son alias ; le prefixe peut etre entre apostrophes ou guillemets
    (`'<dico>.dhsd'` : 55 au standard). Une table prefixee par son dictionnaire n'est pas dans le
    dictionnaire par defaut (#1006 : la table d'un autre module). Un alias ne vaut que dans son RecordSql :
    deux RecordSql d'un meme fichier donnent souvent le meme alias a deux tables differentes."""
    noms, section = {}, None
    for line in lignes:
        m = _BALISE_DHSQ.match(line)
        if m:
            section = m.group(1).lower()
            continue
        if not (section in _R13_SECTIONS_TABLES or re.fullmatch(r"join\d+", section or "")) \
                or is_comment_line(line):
            continue
        t = strip_comment(line).split()
        dico = None
        if t and t[0].strip("'\"").lower().endswith(".dhsd"):
            dico, t = t[0].strip("'\""), t[1:]
        if not t or not re.match(r"^[A-Za-z_]\w*$", t[0]) or t[0].lower() in ("on", "using", "and", "or"):
            continue
        table = t[0].upper()
        noms.setdefault(table, (dico, table))
        if len(t) > 2 and t[1].lower() == "as" and re.match(r"^[A-Za-z_]\w*$", t[2]):
            noms.setdefault(t[2].upper(), (dico, table))
    return noms


def check_R13(path, data, findings):
    """Champ « Masque pour SQL » cite dans un <SELECT> (voir le commentaire ci-dessus)."""
    defaut = re.search(r"""defaultDictionary\s*=\s*["']?([\w.\-]+\.dhsd)""", data, re.IGNORECASE)
    defaut = defaut.group(1) if defaut else None
    toutes = _lignes(data)
    # Un RecordSql court de sa balise <RecordSql> a la suivante ; ses alias ne valent que chez lui.
    debuts = [k for k, l in enumerate(toutes) if re.match(r"^\s*<\s*RecordSql\b", l, re.IGNORECASE)] or [0]
    blocs = [(a, toutes[a:b]) for a, b in zip([0] + debuts, debuts + [len(toutes)]) if b > a]
    dictionnaires, introuvables = {}, []

    def dictionnaire(nom):
        """(chemin, tables, globaux, locaux) d'un dictionnaire, ou None s'il est introuvable."""
        cle = nom.lower()
        if cle not in dictionnaires:
            chemin = trouver_fichier(nom, path)
            dictionnaires[cle] = (chemin, champs_des_tables(chemin)) + drapeaux_masque_sql(chemin) \
                if chemin else None
            if not chemin:
                introuvables.append(nom)
        return dictionnaires[cle]

    for debut, bloc in blocs:
        nommees = _tables_nommees_dhsq(bloc)
        section = None
        for k, line in enumerate(bloc, 1):
            m = _BALISE_DHSQ.match(line)
            if m:
                section = m.group(1).lower()
                continue
            if section != "select" or is_comment_line(line):
                continue
            mm = re.match(r"^\s*([A-Za-z_]\w*)\.([A-Za-z_]\w*)\b", strip_comment(line))
            if not mm:
                continue
            dico_nomme, table = nommees.get(mm.group(1).upper(), (None, mm.group(1).upper()))
            nom_dico = dico_nomme or defaut
            if not nom_dico:
                continue
            d = dictionnaire(nom_dico)
            if d is None:
                continue
            chemin, tables, globaux, locaux = d
            if table not in tables:
                continue
            champ = mm.group(2).upper()
            if locaux.get(table, {}).get(champ, globaux.get(champ)) == "o":
                findings.append({
                    "rule": "R13", "severity": "error", "line": debut + k,
                    "message": (f"{mm.group(1)}.{mm.group(2)} est masque pour SQL dans {os.path.basename(chemin)} "
                                f"(4e drapeau de Flags= a o) : la documentation dit qu'il n'est pas cree dans la "
                                f"table SQL -- selectionner le champ qui porte la colonne : "
                                f"d'un champ a sous-champs, la base SQL ne definit que le champ OU ses sous-champs"),
                    "context": line.strip()[:120]
                })
    for nom in introuvables:
        noter_non_verifie("R13", 0, f"dictionnaire {nom} introuvable : champs masques pour SQL non verifies "
                                    f"(option --search-dir vers les dictionnaires livres)")


# R14 -- colonne typee sans `Name=` dans le <SELECT> d'un RecordSql `ZoomOptimize=yes`. Documentation,
# page « Optimisation d'un RecordSql pour le ZoomSql » : « la presence de cet attribut entraine la
# necessite de donner un "Name" aux expressions » (#646). Hors ZoomOptimize, la forme sans Name est
# valide (et frequente au standard) : rien n'est signale. Lu : la ligne logique (une ligne finie par `\`
# continue sur la suivante), commentaire retire ; colonne typee : `as <Alias> (>dico Champ)` ou
# `as <Alias> (n[,m])` ; `CAST(x AS VARCHAR(n))` n'est pas une colonne. Non lu : une expression sans
# type. Mesure sur le standard X.13 : 0 constat.
_R14_COLONNE_TYPEE = re.compile(r"\bas\s+(\w+)\s*\(\s*(?:>|\d)", re.IGNORECASE)
_R14_TYPES_SQL = {"VARCHAR", "NVARCHAR", "CHAR", "NCHAR", "DECIMAL", "NUMERIC", "INT", "BIGINT",
                  "DATETIME", "DATETIME2", "DATE", "FLOAT", "MONEY", "SMALLINT", "TINYINT"}


def check_R14(data, findings):
    """Colonne typee sans Name= sous ZoomOptimize=yes (voir le commentaire ci-dessus)."""
    zoom, dans_select, logique, debut = False, False, "", 0
    for i, line in enumerate(_lignes(data), 1):
        if is_comment_line(line):
            continue
        m = _BALISE_DHSQ.match(line)
        if m:
            balise = m.group(1).lower()
            if balise == "recordsql":
                zoom = bool(re.search(r"""\bZoomOptimize\s*=\s*["']?yes\b""", line, re.IGNORECASE))
            dans_select = balise == "select"
            logique = ""
            continue
        if not (zoom and dans_select):
            continue
        code = strip_comment(line).rstrip()
        if not code.strip():
            continue
        if not logique:
            debut = i
        logique += " " + code.rstrip("\\")
        if code.endswith("\\"):
            continue
        colonnes = [c for c in _R14_COLONNE_TYPEE.finditer(logique) if c.group(1).upper() not in _R14_TYPES_SQL]
        if colonnes and not re.search(r"\bName\s*=", logique, re.IGNORECASE):
            findings.append({
                "rule": "R14", "severity": "error", "line": debut,
                "message": (f"Colonne {colonnes[-1].group(1)} typee sans Name= dans un RecordSql ZoomOptimize=yes : "
                            f"la documentation exige un Name sur les expressions sous ZoomOptimize. "
                            f"Ajouter Name='<nom>' en fin de declaration"),
                "context": logique.strip()[:120]
            })
        logique = ""


# ---------------------------------------------------------------------------
# Regles .dhsd
# ---------------------------------------------------------------------------

# check_D01_D02 retiree (2026-11-03) : chevauchement (D01) et trou (D02) entre lignes
# `<nom>=<position>,<taille>` d'un [CHAMPS]. Un dictionnaire Divalto place ses champs par
# `Nom=<champ>,<position>,...`, la taille venant de la Nature du [CHAMP] : aucune ligne n'a cette
# forme. Sur les 27 dictionnaires du standard X.13, seules 10 lignes `TailleUnion=` y repondaient,
# une par section [CHAMPS] : 0 constat. Les positions d'une table se verifient avec validate_dhsd.py
# du skill managing-diva-dictionaries (DICT01/DICT02), qui calcule les tailles a partir des Natures.


def check_D05(raw_bytes, findings):
    """Encodage UTF-8 detecte dans .dhsd."""
    if is_utf8_encoded(raw_bytes):
        findings.append({
            "rule": "D05", "severity": "error", "line": 0,
            "message": "Fichier encode en UTF-8 au lieu de ISO-8859-1",
            "context": ""
        })


def check_D06(raw_bytes, findings):
    """Fins de ligne LF dans .dhsd."""
    if has_lf_line_endings(raw_bytes):
        findings.append({
            "rule": "D06", "severity": "error", "line": 0,
            "message": "Fins de ligne LF detectees (attendu : CRLF)",
            "context": ""
        })


def check_D07(data, findings):
    """[/CHAMPS] manquant."""
    opens = data.count("[CHAMPS]")
    closes = data.count("[/CHAMPS]")
    if opens > closes:
        findings.append({
            "rule": "D07", "severity": "error", "line": 0,
            "message": f"[/CHAMPS] manquant ({opens} ouvertures, {closes} fermetures)",
            "context": ""
        })


def check_D08(data, findings):
    """[/TABLES] manquant."""
    opens = data.count("[TABLES]")
    closes = data.count("[/TABLES]")
    if opens > closes:
        findings.append({
            "rule": "D08", "severity": "error", "line": 0,
            "message": f"[/TABLES] manquant ({opens} ouvertures, {closes} fermetures)",
            "context": ""
        })


def check_D09(data, findings):
    """[/INDEX] manquant."""
    opens = data.count("[INDEX]")
    closes = data.count("[/INDEX]")
    if opens > closes:
        findings.append({
            "rule": "D09", "severity": "error", "line": 0,
            "message": f"[/INDEX] manquant ({opens} ouvertures, {closes} fermetures)",
            "context": ""
        })


def check_D04(lines, findings):
    """Champ reference dans [CHAMPS] sans [CHAMP] correspondant."""
    # Collecter tous les noms de [CHAMP] declares
    declared_fields = set()
    champ_pat = re.compile(r'^\[CHAMP\]')
    nom_pat = re.compile(r'^Nom\s*=\s*(\w+)')

    in_champ = False
    for line in lines:
        stripped = line.strip()
        if champ_pat.match(stripped):
            in_champ = True
            continue
        if in_champ and nom_pat.match(stripped):
            m = nom_pat.match(stripped)
            declared_fields.add(m.group(1))
            in_champ = False
        if stripped.startswith("[") and not stripped.startswith("[CHAMP]"):
            in_champ = False

    # Noms reserves qui n'ont pas de [CHAMP] correspondant
    reserved_names = {"Filler"}

    # Scanner les [CHAMPS] pour trouver les champs references
    in_champs = False
    champs_field_pat = re.compile(r'^Nom\s*=\s*(\w+)\s*,')
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped == "[CHAMPS]":
            in_champs = True
            continue
        if stripped == "[/CHAMPS]":
            in_champs = False
            continue
        if in_champs:
            m = champs_field_pat.match(stripped)
            if m:
                field_name = m.group(1)
                if field_name not in declared_fields and field_name not in reserved_names:
                    findings.append({
                        "rule": "D04", "severity": "warning", "line": i,
                        "message": f"Champ '{field_name}' utilise dans [CHAMPS] sans [CHAMP] correspondant",
                        "context": stripped[:80]
                    })


def check_D10(path, lines, findings):
    """Mauvais numero de table dans la CLE de l'index."""
    # Collecter les bases et leurs tables avec leur numero d'ordre
    # [BASE] -> [TABLES] -> Nom=TableName,NumeroOrdre
    base_tables = {}  # base_name -> {table_name: order_index}
    current_base = ""
    in_tables_section = False

    base_nom_pat = re.compile(r'^Nom\s*=\s*(\w+)')
    table_ref_pat = re.compile(r'^Nom\s*=\s*(\w+)\s*,\s*(\d+)')

    in_base = False
    for line in lines:
        stripped = line.strip()
        if stripped == "[BASE]":
            in_base = True
            current_base = ""
            continue
        if in_base and not in_tables_section and base_nom_pat.match(stripped):
            m = base_nom_pat.match(stripped)
            current_base = m.group(1)
            base_tables[current_base] = {}
        if stripped == "[TABLES]":
            in_tables_section = True
            continue
        if stripped == "[/TABLES]":
            in_tables_section = False
            continue
        if in_tables_section:
            m = table_ref_pat.match(stripped)
            if m:
                base_tables.setdefault(current_base, {})[m.group(1)] = int(m.group(2))
        if stripped in ("[/BASE]", "[INDEX]", "[CHAMP]"):
            in_base = False

    # Scanner les [INDEX] et verifier CLE=base,lettre,champ,taille,...
    # Le numero de table dans CLE doit correspondre a l'ordre dans [TABLES]
    cle_pat = re.compile(r'^CLE\s*=\s*(\w+)\s*,')
    in_index = False
    index_line = 0
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped == "[INDEX]":
            in_index = True
            index_line = i
            continue
        if stripped == "[/INDEX]":
            in_index = False
            continue
        if in_index:
            m = cle_pat.match(stripped)
            if m:
                base_ref = m.group(1)
                if base_ref not in base_tables:
                    findings.append({
                        "rule": "D10", "severity": "warning", "line": i,
                        "message": f"CLE reference la base '{base_ref}' qui n'est pas declaree dans [BASE]",
                        "context": stripped[:80]
                    })


def check_D11(path, lines, findings):
    """Base nommee sans le prefixe du dictionnaire."""
    # Extraire le prefixe du dictionnaire depuis le nom du fichier
    # Convention: a5dd.dhsd -> prefixe "a5", gtfdd.dhsd -> prefixe "gtf"
    basename = os.path.basename(path).lower()
    if not basename.endswith(".dhsd"):
        return

    # Le prefixe est tout ce qui precede "dd.dhsd" ou "fdd.dhsd"
    name_no_ext = basename[:-5]  # retirer .dhsd
    # Chercher le pattern xxxfdd ou xxxdd
    dict_prefix = ""
    if name_no_ext.endswith("fdd"):
        dict_prefix = name_no_ext[:-3]  # retirer "fdd"
    elif name_no_ext.endswith("dd"):
        dict_prefix = name_no_ext[:-2]  # retirer "dd"

    if not dict_prefix:
        return  # impossible de determiner le prefixe

    # Scanner les [BASE] et verifier que leur nom commence par le prefixe
    in_base = False
    base_nom_pat = re.compile(r'^Nom\s*=\s*(\w+)')
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped == "[BASE]":
            in_base = True
            continue
        if in_base and base_nom_pat.match(stripped):
            m = base_nom_pat.match(stripped)
            base_name = m.group(1)
            if not base_name.lower().startswith(dict_prefix):
                findings.append({
                    "rule": "D11", "severity": "warning", "line": i,
                    "message": f"Base '{base_name}' ne commence pas par le prefixe '{dict_prefix}' du dictionnaire {basename}",
                    "context": stripped[:80]
                })
            in_base = False
        if stripped in ("[/BASE]", "[INDEX]", "[CHAMP]", "[TABLE]"):
            in_base = False


# Noms canoniques ALLCAPS tolerés malgre le "hors PascalCase" (Ce1..CeA, Ce, CEBIN, CENOTE, filler)
_D12_CANONICAL_ALLCAPS = {
    "CE", "CE1", "CE2", "CE3", "CE4", "CE5", "CE6", "CE7", "CE8", "CE9", "CEA",
    "CEBIN", "CENOTE", "CEJOINT", "CEFOU", "CECLI", "CEART",
    "ID", "L1", "L2",
}


def _is_pascal_case(name: str) -> bool:
    """True si name = PascalCase (premiere lettre majuscule, pas d'underscore, pas ALLCAPS)."""
    if not name or not name[0].isupper():
        return False
    if "_" in name or "-" in name:
        return False
    has_lower = any(c.islower() for c in name)
    return has_lower  # au moins une minuscule


def check_D12(lines, findings):
    """Champ [CHAMP] hors PascalCase (hors canoniques Ce1..CeA)."""
    in_champ = False
    nom_pat = re.compile(r'^Nom\s*=\s*([^,]+)')
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped == "[CHAMP]":
            in_champ = True
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            in_champ = False
            continue
        if in_champ and line.startswith("Nom="):
            m = nom_pat.match(stripped)
            if m:
                field_name = m.group(1).strip()
                # Ignorer les canoniques ALLCAPS
                if field_name.upper() in _D12_CANONICAL_ALLCAPS:
                    in_champ = False
                    continue
                if not _is_pascal_case(field_name):
                    findings.append({
                        "rule": "D12", "severity": "warning", "line": i,
                        "message": f"Champ '{field_name}' hors PascalCase (convention DIVA a 91 % PascalCase)",
                        "context": stripped[:80]
                    })
            in_champ = False  # Nom= apparait une fois par bloc [CHAMP]


def check_D13(path, lines, findings):
    """Base [BASE] hors PascalCase (complementaire de D11 sur la casse).

    D11 verifie le prefixe, D13 verifie la casse PascalCase. Couverture reelle :
    97 % des bases X.13 sont en PascalCase. Les ALLCAPS (mofdd, rcftredd) et les
    lowercase (pvftmp, qufjq, xqfu) sont des anomalies historiques.
    """
    in_base = False
    base_nom_pat = re.compile(r'^Nom\s*=\s*(\w+)')
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped == "[BASE]":
            in_base = True
            continue
        if in_base and base_nom_pat.match(stripped):
            m = base_nom_pat.match(stripped)
            base_name = m.group(1)
            if not _is_pascal_case(base_name):
                findings.append({
                    "rule": "D13", "severity": "warning", "line": i,
                    "message": f"Base '{base_name}' hors PascalCase (97 % des bases X.13 sont en PascalCase)",
                    "context": stripped[:80]
                })
            in_base = False
        if stripped in ("[/BASE]", "[INDEX]", "[CHAMP]", "[TABLE]"):
            in_base = False


# ---------------------------------------------------------------------------
# Z14 -- FK orphelin cote dictionnaire (advisory)
# ---------------------------------------------------------------------------
_Z14_FK_SUFFIXES = {
    # Suffixes predicteurs fiables (>=90 %) de cible FK -- mesures sur le catalogue des zooms standards Divalto
    "Pay", "Pays", "Dev", "Devise", "Depo",
    "Cpt", "Col", "Axe", "Jnl",
    "Sref1", "Sref2", "Cpostal",
    "Dos", "Caisse", "Affaire", "Contact",
    "Ind",
}


def check_Z14(lines, findings):
    """Champ [CHAMP] avec suffixe FK standard -- rappel documentaire.

    Ne verifie pas l'existence du Check_*_Field_* correspondant (hors scope
    linter fichier-unique). Emet un INFO pour chaque champ dont le suffixe
    est dans la taxonomie FK fiable : rappel au developpeur d'implementer
    les Check_*_Field_* + import Module dans le .dhsp Module Check associe.
    """
    in_champ = False
    nom_pat = re.compile(r'^Nom\s*=\s*([^,]+)')
    tok_pat = re.compile(r"[A-Z]?[a-z0-9]+|[A-Z]+(?=[A-Z]|$)")
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped == "[CHAMP]":
            in_champ = True
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            in_champ = False
            continue
        if in_champ and line.startswith("Nom="):
            m = nom_pat.match(stripped)
            if m:
                field_name = m.group(1).strip()
                toks = tok_pat.findall(field_name)
                if toks and toks[-1] in _Z14_FK_SUFFIXES:
                    findings.append({
                        "rule": "Z14", "severity": "info", "line": i,
                        "message": (
                            f"Champ '{field_name}' a un suffixe FK standard ({toks[-1]}) -- "
                            f"verifier Check_<SRC>_Field_{field_name}(+_Lib) et "
                            f"import Module dans le .dhsp Module Check"
                        ),
                        "context": stripped[:80]
                    })
            in_champ = False


# ---------------------------------------------------------------------------
# Z15 -- Find_<X> qu'aucun module declare ne definit
# ---------------------------------------------------------------------------
# Le module qui porte Find_<X> ne se deduit pas du nom de la cible : `gttmchk<x>` n'est qu'une famille de modules de
# controle parmi d'autres (`cctmchk<x>`, `pvtmchk<x>`, `rctmchk<x>`...), et une fonction peut vivre dans le module
# d'une autre cible (Find_Compte dans cctmchkc3). Il se lit dans la source des modules declares (repertoire du
# fichier, puis --search-dir). Un module declare nomme `<ff>tmchk<x>` dont la source est introuvable (livre en objet
# seul, ou pas de --search-dir) est cru sur son nom ; si sa source est lue, elle doit definir Find_<X> comme les
# autres. Une autre source introuvable laisse la question ouverte (non_verifie), jamais un constat.
_Z15_MODULE_DE = re.compile(r"^[a-z0-9]{2}tmchk(\w+)(?:\.dhop)?$", re.IGNORECASE)
_Z15_FIND_PUBLIQUE = re.compile(r"^public\s+(?:function|procedure)\s+(?:\w+\s+)?(Find_\w+)\s*(?:\(|$)", re.IGNORECASE)
_Z15_PUBLIQUES = {}


def _z15_find_publiques(chemin):
    """Les Find_* definies en public dans la source `chemin` (majuscules), commentaires exclus ; None si illisible."""
    if chemin not in _Z15_PUBLIQUES:
        lignes = _lire(chemin)
        _Z15_PUBLIQUES[chemin] = None if lignes is None else {
            m.group(1).upper() for m in (_Z15_FIND_PUBLIQUE.match(strip_comment(l).rstrip()) for l in lignes) if m}
    return _Z15_PUBLIQUES[chemin]


def _z15_porteurs(cible, depuis):
    """Les modules `<ff>tmchk<cible>.dhop` dont la source, dans le repertoire du fichier ou un --search-dir, definit
    Find_<cible> en public."""
    motif = re.compile(r"^[a-z0-9]{2}tmchk%s\.dhsp$" % re.escape(cible.lower()))
    noms = set()
    for rep in [os.path.dirname(os.path.abspath(depuis))] + list(REPERTOIRES_RECHERCHE):
        if rep not in _CONTENUS_REPERTOIRES:
            try:
                _CONTENUS_REPERTOIRES[rep] = {f.lower(): f for f in os.listdir(rep)}
            except OSError:
                _CONTENUS_REPERTOIRES[rep] = {}
        for bas, nom in _CONTENUS_REPERTOIRES[rep].items():
            if motif.match(bas) and "FIND_" + cible.upper() in (_z15_find_publiques(os.path.join(rep, nom)) or ()):
                noms.add(bas[:-len(".dhsp")] + ".dhop")
    return sorted(noms)


def check_Z15(path, lines, findings):
    """Check_*_Field_* appelle Find_<X> qu'aucun module declare lu ne definit : l'appel ne compile pas (Mot inconnu).

    Muet si Find_<X> est defini dans le fichier ou dans un fichier qu'il inclut, ou si le fichier est lui-meme
    `<ff>tmchk<x>.dhsp` ; si un module declare (non commente, fichiers inclus compris) se nomme `<ff>tmchk<x>` et que
    sa source est introuvable -- il est cru sur son nom ; ou si la source d'un module declare (repertoire du fichier,
    puis --search-dir) definit Find_<X> en public. Sinon : la source d'un module declare ou un fichier inclus
    introuvable -> non_verifie ; tout lu -> constat. Le constat nomme le module declare au nom de la cible dont la
    source ne definit pas Find_<X>, et le module `<ff>tmchk<x>` des dossiers lus qui la definit, s'il en existe un.
    """
    text = "\n".join(lines)
    # Modules importes, sous les trois formes et par les fichiers inclus ; routines des fichiers inclus
    modules, definies, introuvables = declarations(path, lines)
    # Find_<X> definis localement, ou dans un fichier inclus (pas besoin d'import)
    local_defs = {
        m.group(1).lower()
        for m in re.finditer(
            r'(?:^|\n)\s*(?:Public|Private)?\s*(?:function|procedure)\s+\w+\s+Find_([A-Za-z0-9]+)\b',
            text, re.IGNORECASE,
        )
    } | {d[len("FIND_"):].lower() for d in definies if d.startswith("FIND_")}
    # Les modules declares au nom d'une cible (`<ff>tmchk<x>`), et la cible du fichier lui-meme
    nommes = {}
    for module in modules:
        m = _Z15_MODULE_DE.match(module)
        if m:
            nommes.setdefault(m.group(1).upper(), []).append(module)
    moi = re.match(r"^[a-z0-9]{2}tmchk(\w+)\.dhsp$", os.path.basename(path), re.IGNORECASE)
    moi = moi.group(1).upper() if moi else None
    # Check_*_Field_* procedures
    check_pat = re.compile(
        r'Public\s+function\s+int\s+(Check_[A-Za-z0-9_]+?_Field_[A-Za-z0-9]+)\s*\(',
        re.IGNORECASE,
    )
    find_pat = re.compile(r'Find_([A-Za-z0-9]+)\s*\(', re.IGNORECASE)
    end_pat = re.compile(r'\bendf\b', re.IGNORECASE)

    def publiques_de(module):
        """Les Find_* publiques de la source du module (repertoire du fichier, puis --search-dir), None sans source."""
        source = trouver_fichier(os.path.splitext(module)[0] + ".dhsp", path)
        return _z15_find_publiques(source) if source else None

    def definie_par_un_module(fonction):
        """(vrai si la source d'un module declare definit `fonction` en public, modules dont la source manque)."""
        manquantes = []
        for module in sorted(modules):
            publiques = publiques_de(module)
            if publiques is None:
                manquantes.append(module)
            elif fonction.upper() in publiques:
                return True, []
        return False, manquantes

    reported = set()  # eviter doublons (proc, target)
    for cm in check_pat.finditer(text):
        proc_name = cm.group(1)
        if proc_name.lower().endswith("_lib"):
            continue
        start_line = text[:cm.start()].count('\n') + 1
        body_start = cm.end()
        endm = end_pat.search(text, body_start)
        body_end = endm.start() if endm else body_start + 5000
        body = text[body_start:body_end]
        for fm in find_pat.finditer(body):
            target = fm.group(1)
            if target.lower() in local_defs or target.upper() == moi:
                continue
            au_nom = sorted(nommes.get(target.upper(), []))
            if any(publiques_de(module) is None for module in au_nom):
                continue  # module au nom de la cible, source introuvable : cru sur son nom
            key = (proc_name, target)
            if key in reported:
                continue
            reported.add(key)
            definie, manquantes = definie_par_un_module(f"Find_{target}")
            if definie:
                continue
            if manquantes or introuvables:
                raisons = ([f"source introuvable pour {', '.join(manquantes)}"] if manquantes else []) + (
                    [f"fichier(s) inclus introuvable(s) : {', '.join(sorted(set(introuvables)))}"] if introuvables else [])
                noter_non_verifie("Z15", start_line, f"{proc_name} appelle Find_{target}, qu'aucun module declare lu "
                                  f"ne definit, mais {' ; '.join(raisons)} (option --search-dir vers les sources "
                                  f"du standard)")
                continue
            porteurs = _z15_porteurs(target, path)
            findings.append({
                "rule": "Z15", "severity": "warning", "line": start_line,
                "message": (
                    f"{proc_name} appelle Find_{target}, qu'aucun module declare ne definit : l'appel ne compile "
                    f"pas (Mot inconnu)"
                    + (f" -- {', '.join(au_nom)} est declare, mais sa source ne definit pas Find_{target} en public"
                       if au_nom else "")
                    + (f" -- {', '.join(porteurs)} la definit dans les dossiers lus : le declarer en Module"
                       if porteurs else " -- verifier la cible, et le module qui la porte")
                ),
                "context": f"Find_{target}(...)"
            })


# ---------------------------------------------------------------------------
# Z16 -- Champ .dhsf avec suffixe FK fiable sans f8=<zoom> attendu
# ---------------------------------------------------------------------------
# Mapping restreint aux suffixes >=95 % fiables ayant un zoom t-table unique.
# Source : catalogue des zooms standards Divalto (numeros de zoom et suffixes predicteurs).
# Elargir avec precaution : ne pas inclure les suffixes c-compta (Cpt, Col, Axe,
# Jnl) qui ciblent C3/C4/C5 sans zoom simple unique.
_Z16_SUFFIX_TO_ZOOM = {
    "Pay":     9053,  # Pays (T013)
    "Pays":    9053,
    "Dev":     9047,  # Devise (T007)
    "Devise":  9047,
    "Depo":    9057,  # Depot (T017)
    "Cpostal": 9097,  # CodePostal (T057)
    "Lang":    9056,  # Langue (T016)
    "Op":      9060,  # CodeOperation (T020)
}
# Lookup case-insensitive : `pay` aussi bien que `Pay` (les .dhsf utilisent
# souvent `donnee=xq,pay,g3xq` en minuscules).
_Z16_SUFFIX_LOWER_TO_EXPECTED = {
    k.lower(): (k, v) for k, v in _Z16_SUFFIX_TO_ZOOM.items()
}


def _z16_extract_field_segments(donnee_value):
    """Extrait les segments alphanumeriques d'un `donnee=<value>`.

    Format 1 : `Table.Field` (ou sous-cle) -> split par '.'.
    Format 2 : `alias,field,recordsql` (masque ecran) -> split par ','.
    Retourne la liste des segments non-vides.
    """
    parts = []
    # Split combine sur ',' et '.'
    for chunk in donnee_value.replace(".", ",").split(","):
        chunk = chunk.strip()
        if chunk:
            parts.append(chunk)
    return parts


def _z16_detect_suffix_in_segments(segments):
    """Cherche un suffixe FK fiable dans les segments extraits.

    Pour chaque segment, decompose en tokens PascalCase et teste le dernier
    (case-insensitive). Retourne (suffixe_canonique, zoom_attendu) ou None.
    """
    tok_pat = re.compile(r"[A-Z]?[a-z0-9]+|[A-Z]+(?=[A-Z]|$)")
    for seg in segments:
        toks = tok_pat.findall(seg)
        if not toks:
            continue
        last = toks[-1].lower()
        if last in _Z16_SUFFIX_LOWER_TO_EXPECTED:
            return _Z16_SUFFIX_LOWER_TO_EXPECTED[last]
    return None


def check_Z16(lines, findings):
    """Champ [champ] de .dhsf avec suffixe FK fiable sans f8=<zoom> attendu.

    Parse chaque bloc [champ] de top-niveau et verifie la coherence :
    - si `donnee=` contient un segment dont le suffixe FK est catalogue
      (Pay/Pays, Dev/Devise, Depo, Cpostal, Lang, Op),
    - alors la section [touches] du meme bloc doit contenir `f8=<num>` avec
      le numero de zoom standard correspondant.

    Les blocs sans `donnee=` (textes, groupboxes, boutons) sont ignores.
    Les champs dont le suffixe n'est PAS dans le catalogue sont ignores
    (pas de warning a tort sur les champs metiers genuinely non-FK).
    """
    # Parcours lineaire avec etat : bloc [champ] courant -> donnee/f8 collectes
    in_champ = False
    block_start = 0
    donnee_value = None
    f8_value = None

    def emit_if_needed():
        if donnee_value is None:
            return
        segments = _z16_extract_field_segments(donnee_value)
        match = _z16_detect_suffix_in_segments(segments)
        if match is None:
            return
        suffix_canon, expected_zoom = match
        if f8_value is None:
            findings.append({
                "rule": "Z16", "severity": "warning", "line": block_start,
                "message": (
                    f"Champ 'donnee={donnee_value}' a un suffixe FK fiable "
                    f"'{suffix_canon}' mais aucun 'f8=' dans [touches]. "
                    f"Attendu : f8={expected_zoom} (zoom {suffix_canon})."
                ),
                "context": f"donnee={donnee_value}",
            })
        elif f8_value != str(expected_zoom):
            findings.append({
                "rule": "Z16", "severity": "warning", "line": block_start,
                "message": (
                    f"Champ 'donnee={donnee_value}' (suffixe FK '{suffix_canon}') "
                    f"a 'f8={f8_value}' au lieu de 'f8={expected_zoom}' attendu."
                ),
                "context": f"donnee={donnee_value}, f8={f8_value}",
            })

    for i, line in enumerate(lines, 1):
        # Un nouveau bloc top-niveau (sans indentation) reinitialise l'etat.
        if line.startswith("[") and line.rstrip().endswith("]"):
            # Avant de reinitialiser, emettre pour le bloc precedent si pertinent.
            if in_champ:
                emit_if_needed()
            header = line.rstrip()
            if header == "[champ]":
                in_champ = True
                block_start = i
                donnee_value = None
                f8_value = None
            else:
                in_champ = False
            continue

        if not in_champ:
            continue

        stripped = line.strip()
        if stripped.startswith("donnee="):
            donnee_value = stripped.split("=", 1)[1].strip()
        elif stripped.startswith("f8="):
            f8_value = stripped.split("=", 1)[1].strip()

    # Emettre pour le dernier bloc (fin de fichier sans nouveau top-header)
    if in_champ:
        emit_if_needed()


def check_D14(lines, findings):
    """Index [INDEX] hors pattern `Index_<Lettre>[_<Discriminant>]`.

    Pattern canonique (73 % X.13) : Index_A, Index_B, ..., Index_Z
    Pattern descriptif acceptable (27 %) : Index_A_<DescriptifPascalCase>
    """
    in_index = False
    idx_nom_pat = re.compile(r'^Nom\s*=\s*([^,]+)')
    # Accepte Index_A, Index_A_Desc, index_a, Sql_... NON
    canonical_pat = re.compile(r'^[Ii]ndex_[A-Za-z0-9]+(_[A-Za-z0-9]+)?$')
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped == "[INDEX]":
            in_index = True
            continue
        if in_index and stripped.startswith("Nom="):
            m = idx_nom_pat.match(stripped)
            if m:
                idx_name = m.group(1).strip()
                if not canonical_pat.match(idx_name):
                    findings.append({
                        "rule": "D14", "severity": "warning", "line": i,
                        "message": f"Index '{idx_name}' hors pattern canonique Index_<Lettre>[_<Desc>]",
                        "context": stripped[:80]
                    })
            in_index = False  # Nom= n'apparait qu'une fois par bloc [INDEX]
        if stripped in ("[/INDEX]", "[CHAMP]", "[TABLE]", "[BASE]"):
            in_index = False


# ---------------------------------------------------------------------------
# Regles .dhsf
# ---------------------------------------------------------------------------

def check_E01(lines, findings):
    """Element graphique sans [presentation]."""
    elements = {"[champ]", "[obj_texte]", "[champ_tableau]", "[tableau]", "[groupbox]"}
    for i, line in enumerate(lines, 1):
        stripped = line.strip().lower()
        if stripped in elements:
            # Chercher [presentation] dans les 15 lignes suivantes (avant le prochain element)
            found = False
            for j in range(i, min(i + 15, len(lines))):
                next_stripped = lines[j].strip().lower()
                if next_stripped == "[presentation]":
                    found = True
                    break
                if next_stripped in elements and j > i:
                    break
            if not found:
                findings.append({
                    "rule": "E01", "severity": "warning", "line": i,
                    "message": f"{line.strip()} sans [presentation]",
                    "context": line.rstrip()
                })


def check_E08(data, findings):
    """[diva_base] manquant."""
    if "[diva_base]" not in data.lower():
        findings.append({
            "rule": "E08", "severity": "warning", "line": 0,
            "message": "[diva_base] manquant dans le fichier",
            "context": ""
        })


# Un en-tete de section d'un masque : `[page]`, `[diva_base]`, `[/diva]`... seul sur sa ligne.
SECTION_MASQUE = re.compile(r"^\[/?[a-z_][a-z0-9_]*\]$")


def check_E09(lines, findings):
    """IDs dupliques -- ceux des objets du masque, dans sa description. Le code d'un bloc `[diva]`
    (ou `[diva_base]`, `[diva_xxx]`) n'en declare pas : `MonRs.Id = 5` y est une affectation."""
    id_pat = re.compile(r'\bid\s*=\s*(\d+)', re.IGNORECASE)
    ids = {}  # id -> first line
    dans_code = False
    for i, line in enumerate(lines, 1):
        s = line.strip().lower()
        # Toute section qui n'est pas `[diva...]` fait sortir du code -- `[/diva]`, mais aussi
        # une section de la description qui suivrait un bloc non referme. Une ligne de code qui
        # commence par `[` n'est pas une section.
        if SECTION_MASQUE.match(s):
            dans_code = s.startswith("[diva")
            continue
        if dans_code:
            continue
        m = id_pat.search(line)
        if m:
            id_val = m.group(1)
            if id_val in ids:
                findings.append({
                    "rule": "E09", "severity": "warning", "line": i,
                    "message": f"ID {id_val} duplique (deja vu ligne {ids[id_val]})",
                    "context": line.rstrip()
                })
            else:
                ids[id_val] = i


def check_E10(raw_bytes, findings):
    """Encodage UTF-8 dans .dhsf."""
    if is_utf8_encoded(raw_bytes):
        findings.append({
            "rule": "E10", "severity": "error", "line": 0,
            "message": "Fichier encode en UTF-8 au lieu de ISO-8859-1",
            "context": ""
        })


def check_E12(lines, findings):
    """E12 — Code DIVA excessif dans [diva] (> 200 lignes)."""
    in_diva = False
    diva_start = 0
    diva_lines = 0
    for i, line in enumerate(lines):
        stripped = line.strip().lower()
        if stripped == '[diva]':
            in_diva = True
            diva_start = i + 1
            diva_lines = 0
        elif stripped == '[/diva]' and in_diva:
            if diva_lines > 200:
                findings.append({
                    "rule": "E12", "severity": "warning", "line": diva_start,
                    "message": f"Section [diva] contient {diva_lines} lignes (seuil: 200). Externaliser dans un .dhsp",
                    "context": ""
                })
            in_diva = False
        elif in_diva:
            diva_lines += 1


def check_E13(data, lines, findings):
    """E13 — Enregistrements declares mais non references par les champs."""
    # Extraire les alias de [enregistrements]
    in_enreg = False
    aliases = {}
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.lower() == '[enregistrements]':
            in_enreg = True
            continue
        if in_enreg:
            if stripped.startswith('[') and stripped != '[enregistrements]':
                break
            # Format: "fichier.dhsd",,vue,alias,taille,type
            parts = stripped.strip('"').split(',')
            if len(parts) >= 4:
                alias = parts[3].strip().strip('"')
                if alias:
                    aliases[alias] = i + 1

    if not aliases:
        return

    # Chercher l'alias (mot entier) HORS de la section [enregistrements] : dans `donnee=` comme
    # dans le code DIVA. Cherche dans tout le fichier, il se trouvait toujours sur sa propre ligne
    # de declaration -- la regle ne s'est jamais declenchee (0 constat sur les 2 438 masques du
    # standard ; 33 une fois la section exclue).
    hors, dans = [], False
    for line in lines:
        stripped = line.strip()
        if stripped.lower() == '[enregistrements]':
            dans = True
            continue
        if dans and stripped.startswith('['):
            dans = False
        if not dans:
            hors.append(line)
    texte = "\n".join(hors)
    for alias, line_num in aliases.items():
        if not re.search(r"(?<![A-Za-z0-9_])" + re.escape(alias) + r"(?![A-Za-z0-9_])", texte, re.IGNORECASE):
            findings.append({
                "rule": "E13", "severity": "info", "line": line_num,
                "message": f"Enregistrement alias '{alias}' declare mais non reference dans le masque",
                "context": ""
            })


def check_E14(lines, findings):
    """E14 — Melange WPF/classique detecte."""
    has_wpf = False
    has_classic = False
    for line in lines:
        stripped = line.strip().lower()
        if stripped in ('[panel_wpf]', '[grille_wpf]'):
            has_wpf = True
        elif stripped in ('[champ]', '[champ_tableau]', '[tableau]', '[groupbox]'):
            has_classic = True
    if has_wpf and has_classic:
        findings.append({
            "rule": "E14", "severity": "info", "line": 0,
            "message": "Melange d'elements WPF (panel_wpf/grille_wpf) et classiques. Verifier que le melange est par zone logique (page complete)",
            "context": ""
        })


AUDIT_FIELDS = ("UserCr", "UserCrDh", "UserMo", "UserMoDh")

AUTHORIZED_SIZES = {
    (33, 120), (35, 120), (31, 120),
    (25, 90), (25, 60), (25, 120),
    (33, 130), (35, 130),
}
# Un ecran Telnet porte des styles `TNT_` (`wstyle="TNT_STD"`...), ou declare un enregistrement
# `a5tnt*` dans [enregistrements] (`"a5dd.dhsd",,a5tnttitre,...`) : E19 ne le juge pas.
TELNET_STYLE_PAT = re.compile(r'^\s*wstyle\s*=\s*"?TNT_', re.IGNORECASE)
TELNET_RECORD_PAT = re.compile(r'^\s*"[^"]*"\s*,[^,]*,\s*a5tnt\w*', re.IGNORECASE)

CANONICAL_X_VALUES = {0, 5, 8, 10, 12, 14, 16, 18, 26}


def _find_identifiants_page_range(lines):
    """Retourne (start_line, end_line) 0-based de la page Identifiants, ou None.

    Detection : page contenant un [onglet_page] avec libelle="Identifiants".
    """
    page_starts = []
    for i, line in enumerate(lines):
        if line.strip().lower() == "[page]":
            page_starts.append(i)
    page_starts.append(len(lines))

    for k in range(len(page_starts) - 1):
        start, end = page_starts[k], page_starts[k + 1]
        chunk = "\n".join(lines[start:end])
        m = re.search(r'\[onglet_page\][^\[]*?libelle\s*=\s*"([^"]+)"', chunk, re.DOTALL)
        if m and m.group(1).lower().startswith("identifiant"):
            return (start, end)
    return None


def _extract_groupboxes_in_range(lines, start, end):
    """Retourne [(line_idx, Y, X, texte), ...] pour chaque [groupbox] entre start et end."""
    results = []
    i = start
    while i < end:
        if lines[i].strip().lower() == "[groupbox]":
            box_start = i
            y = x = None
            texte = None
            j = i + 1
            while j < end and not (
                lines[j].strip().lower().startswith("[groupbox]")
                or (lines[j].strip().startswith("[") and not lines[j].strip().lower().startswith("[param"))
                and lines[j].strip().lower() not in (
                    "[presentation]", "[param_groupbox]", "[description]",
                )
            ):
                if y is None:
                    m = re.match(r'\s*position\s*=\s*(\d+)\s*,\s*(\d+)', lines[j])
                    if m:
                        y, x = int(m.group(1)), int(m.group(2))
                if texte is None:
                    m = re.match(r'\s*texte\s*=\s*"([^"]*)"', lines[j])
                    if m:
                        texte = m.group(1)
                j += 1
                if y is not None and texte is not None:
                    break
            if y is not None and texte is not None:
                results.append((box_start + 1, y, x if x is not None else 0, texte))
            i = j
        else:
            i += 1
    return results


def check_E16(data, lines, findings):
    """E16 -- Champs audit presents dans le masque zoom mais absents de l'onglet Identifiants.

    Heuristique single-file : si le masque est un zoom (type_masque=2) et contient un onglet
    Identifiants, on s'attend a ce que UserCr/UserCrDh/UserMo/UserMoDh apparaissent dans les
    `donnee=` de la page Identifiants. Rapport champ par champ si absent.
    """
    data_lower = data.lower()
    is_zoom = 'type_masque=2' in data_lower.replace(' ', '') or 'type_masque = 2' in data_lower
    if not is_zoom:
        return
    id_range = _find_identifiants_page_range(lines)
    if id_range is None:
        return
    start, end = id_range
    chunk = "\n".join(lines[start:end])
    donnees = re.findall(r'donnee\s*=\s*[^,]+,\s*([^,\n]+)\s*,', chunk, re.IGNORECASE)
    donnee_fields = {d.strip() for d in donnees}

    for field in AUDIT_FIELDS:
        if not any(field.lower() == d.lower() for d in donnee_fields):
            findings.append({
                "rule": "E16", "severity": "error", "line": start + 1,
                "message": f"Champ audit '{field}' absent de l'onglet Identifiants (zoom detecte). Socle audit canonique incomplet. Voir reference/rules-dhsf-normes.md.",
                "context": ""
            })


def check_E17(data, lines, findings):
    """E17 -- Ordre des groupboxes de l'onglet Identifiants non canonique.

    Canonique : Codes enregistrement* en 1er (Y min), Creation + Derniere modification en
    dernier (Y max parmi les groupboxes audit). Extensions domaine tolerees au-dela.
    """
    id_range = _find_identifiants_page_range(lines)
    if id_range is None:
        return
    start, end = id_range
    boxes = _extract_groupboxes_in_range(lines, start, end)
    if not boxes:
        return
    boxes_sorted = sorted(boxes, key=lambda b: b[1])  # tri par Y

    def match_codes_enr(t):
        return re.search(r'code\s*enregistr', t, re.IGNORECASE) is not None

    def match_creation(t):
        return re.fullmatch(r'\s*cr[ée]ation\s*', t, re.IGNORECASE) is not None

    def match_derniere_modif(t):
        return re.search(r"derni[eè]re\s+modif", t, re.IGNORECASE) is not None

    codes_idx = next((i for i, b in enumerate(boxes_sorted) if match_codes_enr(b[3])), None)
    creation_idx = next((i for i, b in enumerate(boxes_sorted) if match_creation(b[3])), None)
    derniere_idx = next((i for i, b in enumerate(boxes_sorted) if match_derniere_modif(b[3])), None)

    # Codes enregistrement doit etre en premier si present
    if codes_idx is not None and codes_idx != 0:
        findings.append({
            "rule": "E17", "severity": "warning", "line": boxes_sorted[codes_idx][0],
            "message": f"Groupbox 'Codes enregistrement*' attendu en 1er (Y min) de l'onglet Identifiants mais place en position {codes_idx + 1} sur {len(boxes_sorted)}",
            "context": f'texte="{boxes_sorted[codes_idx][3]}"'
        })

    # Creation + Derniere modification forment le "coeur de fin" : le MAX(creation_idx, derniere_idx)
    # doit correspondre au dernier groupbox "audit" (on tolere des extensions domaine apres).
    audit_indices = [i for i in (creation_idx, derniere_idx) if i is not None]
    if len(audit_indices) >= 1:
        audit_group_end = max(audit_indices)
        # Tous les groupboxes entre 0 et audit_group_end doivent etre connus du socle audit,
        # sinon il y a une extension domaine intercalee a tort au milieu.
        for i in range(audit_group_end + 1):
            t = boxes_sorted[i][3]
            if not (
                match_codes_enr(t) or match_creation(t) or match_derniere_modif(t)
                or re.search(r'protection|derni[eè]re\s+op[eé]ration', t, re.IGNORECASE)
            ):
                findings.append({
                    "rule": "E17", "severity": "warning", "line": boxes_sorted[i][0],
                    "message": f"Groupbox '{t}' intercale dans le bloc audit Identifiants (position {i + 1}) alors que le bloc audit canonique (Codes enr / Protection / Derniere op / Creation / Derniere modif) doit etre contigu",
                    "context": ""
                })


def check_E18(data, lines, findings):
    """E18 -- Positions X hors valeurs canoniques : UN constat par position fautive.

    Auparavant un unique constat agrege ("4/19 positions hors normes") avec `line: 0`.
    Sur un masque de ~900 lignes portant deja une vingtaine de positions, ce total ne
    disait pas SI la position qu'on vient d'ajouter en fait partie -- il fallait linter
    la version d'avant pour comparer les compteurs et lire le delta (#348). Chaque
    position fautive est desormais rapportee avec SON numero de ligne, et le total
    reste disponible en fin de message.
    """
    positions = []          # (numero de ligne, x) des positions en 1re colonne
    for i, line in enumerate(lines, 1):
        m = re.match(r'\s*position\s*=\s*(\d+)\s*,\s*(\d+)', line)
        if m:
            x = int(m.group(2))
            # On regarde uniquement les X "faibles" (< 30), les plus pertinents pour
            # la regle "bord gauche X=5" -- les X eleves sont souvent des 2nd/3eme colonnes
            # pour lesquelles la norme n'impose pas de valeur fixe.
            if x < 30:
                positions.append((i, x))
    if not positions:
        return
    fautives = [(i, x) for i, x in positions if x not in CANONICAL_X_VALUES]
    if not fautives:
        return
    ratio = 100.0 * len(fautives) / len(positions)
    # UN seul constat, mais qui NOMME les lignes. Un constat par position ferait
    # 20 lignes de rapport sur un masque qui en compte 20 -- or la question posee est
    # "la position que je viens d'ajouter fait-elle partie des fautives ?", et une
    # liste de numeros y repond. Le constat est ancre sur la 1re ligne fautive pour
    # rester cliquable.
    detail = ", ".join("L%d (X=%d)" % (i, x) for i, x in fautives[:12])
    if len(fautives) > 12:
        detail += ", ... +%d autres" % (len(fautives) - 12)
    findings.append({
        "rule": "E18", "severity": "info", "line": fautives[0][0],
        "message": f"{len(fautives)}/{len(positions)} positions X en 1re colonne hors valeurs "
                   f"canoniques {{5, 8, 10, 12, 14, 16, 18, 26}} ({ratio:.1f}%) : {detail}. "
                   f"Voir reference/rules-dhsf-normes.md.",
        "context": lines[fautives[0][0] - 1].rstrip()
    })


def check_E19(data, lines, findings):
    """E19 -- Taille d'ecran (page 1 nb_lig x nb_col) hors normes.

    Un ecran Telnet (terminal radio, douchette) n'est pas juge : les tailles autorisees sont celles
    d'un ecran PC, un terminal n'a que 40 colonnes. Il se reconnait a ses styles `TNT_`, ou a un
    enregistrement `a5tnt*` declare dans [enregistrements] -- le menu general des douchettes
    (`gteerf001.dhsf`) n'a que des styles ordinaires. Mesure sur le standard X.13 : les 58 masques a
    style `TNT_` (52 en 17x40, 6 en 22x40) et `gteerf001.dhsf` (22x40) etaient tous signales ; les 6
    masques a enregistrement `a5tnt*` sont tous des ecrans Telnet. Regle : le
    format Telnet est hors perimetre par defaut, E19 ne le couvre pas.
    """
    if any(TELNET_STYLE_PAT.match(line) or TELNET_RECORD_PAT.match(line) for line in lines):
        return
    # On cherche la 1re occurrence nb_lig + nb_col (typiquement page 1 = page principale)
    lig = None
    col = None
    line_num = 0
    for i, line in enumerate(lines):
        m1 = re.match(r'\s*nb_lig\s*=\s*(\d+)', line)
        m2 = re.match(r'\s*nb_col\s*=\s*(\d+)', line)
        if m1 and lig is None:
            lig = int(m1.group(1))
            line_num = i + 1
        if m2 and col is None:
            col = int(m2.group(1))
        if lig is not None and col is not None:
            break
    if lig is None or col is None:
        return
    if (lig, col) not in AUTHORIZED_SIZES:
        authorized_str = ", ".join(f"{a}x{b}" for a, b in sorted(AUTHORIZED_SIZES))
        findings.append({
            "rule": "E19", "severity": "warning", "line": line_num,
            "message": f"Taille {lig}x{col} hors normes autorisees ({authorized_str}). Voir reference/rules-dhsf-normes.md.",
            "context": ""
        })


def _extract_all_groupboxes(lines):
    """Scan minimal : retourne [{line, page, y, x, h, w, n_children}] pour tous les groupbox.

    Heuristique : pour chaque [groupbox] au niveau indent 1 d'une page, lit position et taille
    dans la sous-section [presentation], puis compte les [champ]/[obj_texte] au niveau indent 2
    jusqu'au prochain element de meme indent ou fin de page.
    """
    out = []
    cur_page = 0
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        stripped = line.strip()
        if stripped.lower().startswith("[page]"):
            cur_page = 0  # sera capture par numero= suivant
            i += 1
            continue
        m_num = re.match(r'\s*numero\s*=\s*(\d+)\s*$', line)
        if m_num:
            cur_page = int(m_num.group(1))
            i += 1
            continue
        if stripped.lower() == "[groupbox]":
            gb_line = i + 1
            indent = len(line) - len(line.lstrip(" "))
            y, x, h, w = None, None, None, None
            n_children = 0
            # `NbLignes` de la formule canonique = positions Y DISTINCTES des enfants, pas
            # nombre d'enfants : une grille 2x2 porte 4 enfants sur 2 lignes. Compter les
            # enfants rejetait une disposition correcte.
            ys_enfants = []
            attend_pos = False
            j = i + 1
            while j < n:
                s2 = lines[j]
                ind2 = len(s2) - len(s2.lstrip(" "))
                t2 = s2.strip().lower()
                # Fin de ce groupbox : prochaine section de meme indent ou inferieur
                if ind2 <= indent and s2.lstrip().startswith("[") and t2 != "[presentation]" and t2 != "[param_groupbox]" and not t2.startswith("[info_bulle"):
                    # inclut les autres [groupbox], [champ], [obj_texte], [page], etc.
                    break
                m_pos = re.match(r'\s*position\s*=\s*(\d+)\s*,\s*(\d+)', s2)
                if m_pos and y is None:
                    y, x = int(m_pos.group(1)), int(m_pos.group(2))
                elif m_pos and attend_pos:
                    # la premiere `position=` qui suit l'en-tete d'un enfant est la sienne
                    ys_enfants.append(int(m_pos.group(1)))
                    attend_pos = False
                m_tail = re.match(r'\s*taille\s*=\s*(\d+)\s*,\s*(\d+)', s2)
                if m_tail and h is None:
                    h, w = int(m_tail.group(1)), int(m_tail.group(2))
                if t2 in ("[champ]", "[obj_texte]", "[case_a_cocher]", "[bouton_radio]", "[groupe_radio]") and ind2 == indent + 1:
                    n_children += 1
                    attend_pos = True
                j += 1
            if y is not None and h is not None:
                out.append({
                    "line": gb_line, "page": cur_page,
                    "y": y, "x": x or 0, "h": h, "w": w or 0,
                    "n_children": n_children,
                    # un enfant sans `position=` lisible retombe sur son propre rang, ce qui
                    # revient a le compter pour une ligne -- l'ancien comportement.
                    "n_lines": len(set(ys_enfants)) or n_children,
                })
            i = j
            continue
        i += 1
    return out


def check_E20(data, lines, findings):
    """E20 -- Groupbox sous-dimensionne (taille_H < NbLignes * 10 + 18).

    Borne minimale (espacement 10 + overhead 18). Si `H < n_children * 10 + 18` avec
    `n_children > 0`, le titre sera tronque ou chevauchera le premier champ
    (cas observe : titre tronque sur un groupbox sous-dimensionne).
    """
    gbs = _extract_all_groupboxes(lines)
    for gb in gbs:
        if gb["n_children"] <= 0:
            continue
        n_lines = gb.get("n_lines") or gb["n_children"]
        min_h = n_lines * 10 + 18
        if gb["h"] < min_h:
            findings.append({
                "rule": "E20", "severity": "error", "line": gb["line"],
                "message": (
                    f"Groupbox page {gb['page']} taille_H={gb['h']} < min {min_h} "
                    f"({n_lines} ligne(s) * 10 espacement min + 18 overhead ; "
                    f"{gb['n_children']} enfant(s)) -- "
                    f"formule canonique NbLignes * espacement (10/12/14) + 18. "
                    f"Voir reference/rules-dhsf-normes.md."
                ),
                "context": ""
            })


def check_E21(data, lines, findings):
    """E21 -- Gap < 8 entre deux groupbox consecutives sur meme colonne X (norme v7 section 2.5)."""
    gbs = _extract_all_groupboxes(lines)
    # Grouper par (page, x) puis trier par Y
    by_col = {}
    for gb in gbs:
        key = (gb["page"], gb["x"])
        by_col.setdefault(key, []).append(gb)
    for key, group in by_col.items():
        group.sort(key=lambda g: g["y"])
        for prev, cur in zip(group, group[1:]):
            gap = cur["y"] - (prev["y"] + prev["h"])
            if gap < 8:
                findings.append({
                    "rule": "E21", "severity": "warning", "line": cur["line"],
                    "message": (
                        f"Gap {gap} < 8 entre groupbox (Y={prev['y']} H={prev['h']}) "
                        f"et groupbox (Y={cur['y']}) -- page {cur['page']}, colonne X={cur['x']}. "
                        f"Tolere empiriquement en production X.13 (chevauchement de bordures) "
                        f"mais non-conforme norme v7 section 2.5"
                    ),
                    "context": ""
                })


def check_E15(data, lines, findings):
    """E15 — Pages vides hors convention zoom (pages 4-10 des zooms sont OK)."""
    is_zoom = 'type_masque=2' in data.lower() or 'type_masque = 2' in data.lower()

    # Parser les pages et leurs contenus
    pages = []
    current_page = None
    current_page_line = 0
    current_page_num = 0
    has_children = False

    for i, line in enumerate(lines):
        stripped = line.strip().lower()
        if stripped == '[page]':
            if current_page is not None and not has_children:
                pages.append((current_page_num, current_page_line))
            current_page = True
            current_page_line = i + 1
            current_page_num = 0
            has_children = False
        elif current_page is not None:
            # Detecter le numero de page
            m = re.match(r'\s*numero\s*=\s*(\d+)', line, re.IGNORECASE)
            if m:
                current_page_num = int(m.group(1))
            # Detecter un element enfant
            if stripped in ('[obj_texte]', '[champ]', '[champ_tableau]', '[tableau]',
                           '[groupbox]', '[onglet_page]', '[multi_choix]',
                           '[multi_choix_tableau]', '[groupe_radio]', '[bouton_graphique]',
                           '[arbre]', '[panel_wpf]', '[grille_wpf]'):
                has_children = True

    # Derniere page
    if current_page is not None and not has_children:
        pages.append((current_page_num, current_page_line))

    # Filtrer les pages vides
    for page_num, line_num in pages:
        if is_zoom and 4 <= page_num <= 10:
            continue  # Convention zoom : pages 4-10 vides OK
        if page_num == 1 and is_zoom:
            continue  # Page 1 du zoom = conteneur principal, souvent vide
        if page_num > 0:
            findings.append({
                "rule": "E15", "severity": "info", "line": line_num,
                "message": f"Page {page_num} ne contient aucun element graphique",
                "context": ""
            })


# ---------------------------------------------------------------------------
# Regles .dhpt / .dhps
# ---------------------------------------------------------------------------

def check_P01(raw_bytes, findings):
    """Encodage UTF-8."""
    if is_utf8_encoded(raw_bytes):
        findings.append({
            "rule": "P01", "severity": "error", "line": 0,
            "message": "Fichier encode en UTF-8 au lieu de ISO-8859-1",
            "context": ""
        })


def check_P02(raw_bytes, findings):
    """Fins de ligne LF."""
    if has_lf_line_endings(raw_bytes):
        findings.append({
            "rule": "P02", "severity": "error", "line": 0,
            "message": "Fins de ligne LF detectees (attendu : CRLF)",
            "context": ""
        })


# En-tetes valides. La variante `-s-` designe un projet/sous-projet de SURCHARGE : elle est
# LEGITIME (cf. managing-diva-projects, regles P08/P17) et etait rejetee a tort, car le
# controle testait une SOUS-CHAINE -- or "xwin-s-projet" ne contient pas "xwin-projet".
# Motif ancre en debut de ligne pour eviter tout accident de sous-chaine dans les deux sens.
#
# UN code par extension : P04 controle le .dhps, P05 le .dhpt. Auparavant P04 etait
# dispatche sur les DEUX et P05 testait en plus une sous-chaine, si bien qu'un .dhpt
# mal en-tete remontait P04 ET P05 -- deux constats pour un seul defaut -- tandis que
# `xwin-s-sprojet` dans un .dhpt echappait a P05 (la sous-chaine "xwin-sprojet" n'y
# figure pas : le `-s-` s'intercale, exactement la faiblesse corrigee sur P04).
P05_DHPT_RE = re.compile(r'^\s*xwin-(s-)?projet\b', re.IGNORECASE)
P04_DHPS_RE = re.compile(r'^\s*xwin-(s-)?sprojet\b', re.IGNORECASE)


def check_P04(lines, findings):
    """.dhps : l'en-tete doit etre xwin-sprojet ou xwin-s-sprojet (surcharge)."""
    if lines and not P04_DHPS_RE.match(lines[0]):
        findings.append({
            "rule": "P04", "severity": "error", "line": 1,
            "message": "En-tete invalide pour un .dhps : attendu 'xwin-sprojet' "
                       "(ou 'xwin-s-sprojet' pour un sous-projet de surcharge)",
            "context": lines[0].rstrip() if lines else ""
        })


def check_P05(lines, findings):
    """.dhpt : l'en-tete doit etre xwin-projet ou xwin-s-projet (surcharge)."""
    if lines and not P05_DHPT_RE.match(lines[0]):
        findings.append({
            "rule": "P05", "severity": "error", "line": 1,
            "message": "En-tete invalide pour un .dhpt : attendu 'xwin-projet' "
                       "(ou 'xwin-s-projet' pour un projet de surcharge)",
            "context": lines[0].rstrip() if lines else ""
        })


def check_P06(lines, findings):
    """Dans [includes], syntaxe fic="x"," " (ne doit pas etre la)."""
    in_includes = False
    for i, line in enumerate(lines, 1):
        stripped = line.strip().lower()
        if stripped == "[includes]":
            in_includes = True
            continue
        if stripped.startswith("[") and stripped != "[includes]":
            in_includes = False
            continue
        if in_includes:
            if re.search(r'fic\s*=\s*"[^"]*"\s*,\s*"\s*"', line):
                findings.append({
                    "rule": "P06", "severity": "error", "line": i,
                    "message": 'Syntaxe fic="x"," " dans [includes] (le ," " ne doit pas etre la)',
                    "context": line.rstrip()
                })


def check_P07(lines, findings):
    """Dans [fichiers], syntaxe fic="x" sans ," "."""
    in_fichiers = False
    for i, line in enumerate(lines, 1):
        stripped = line.strip().lower()
        if stripped == "[fichiers]":
            in_fichiers = True
            continue
        if stripped.startswith("[") and stripped != "[fichiers]":
            in_fichiers = False
            continue
        if in_fichiers:
            if re.search(r'fic\s*=\s*"[^"]*"', line) and not re.search(r'fic\s*=\s*"[^"]*"\s*,\s*"\s*"', line):
                findings.append({
                    "rule": "P07", "severity": "error", "line": i,
                    "message": 'Syntaxe fic="x" sans ," " dans [fichiers]',
                    "context": line.rstrip()
                })


def check_P09(lines, findings):
    """zdiva.dhsp absent de la section [includes] -- AUDIT DE CONVENTION.

    HORS jeu par defaut (cf. REGLES_HORS_DEFAUT). Le standard X.13 livre ne met
    JAMAIS zdiva.dhsp dans les [includes] de ses sous-projets (mesure : 0 / 2304),
    alors qu'un specifique partenaire mesure le fait a 80-98 %. C'est donc un usage,
    pas une obligation : l'activer par defaut ferait remonter 100 % des .dhps du
    standard -- exactement le cas d'un agent qui linte un fichier standard comme
    modele de reference. A activer (--rules P09) par un partenaire dont la convention
    de projet est d'inclure zdiva.dhsp.
    """
    in_includes = False
    found = False
    for line in lines:
        stripped = line.strip().lower()
        if stripped == "[includes]":
            in_includes = True
            continue
        if stripped.startswith("[") and in_includes:
            break
        if in_includes and "zdiva.dhsp" in stripped:
            found = True
            break
    if not found:
        findings.append({
            "rule": "P09", "severity": "info", "line": 0,
            "message": ("zdiva.dhsp absent de la section [includes]"
                        " -- convention de projet : jamais present dans le standard"
                        " livre, usuel en specifique"),
            "context": ""
        })


def check_P12(data, findings):
    """Section [autres] manquante."""
    if "[autres]" not in data.lower():
        findings.append({
            "rule": "P12", "severity": "warning", "line": 0,
            "message": "Section [autres] manquante",
            "context": ""
        })


def check_P13(lines, findings):
    """Sections obligatoires manquantes (.dhpt)."""
    required = {"[general]", "[profil]", "[sousprojets]", "[projetsfusion]", "[fabricationmere]", "[autres]"}
    found = set()
    for line in lines:
        stripped = line.strip().lower()
        if stripped in required:
            found.add(stripped)
    missing = required - found
    if missing:
        findings.append({
            "rule": "P13", "severity": "warning", "line": 0,
            "message": f"Sections obligatoires manquantes : {', '.join(sorted(missing))}",
            "context": ""
        })


def check_P14(lines, findings):
    """Mot developpement sans accent dans contexte profil."""
    in_profil = False
    for i, line in enumerate(lines, 1):
        stripped = line.strip().lower()
        if stripped == "[profil]":
            in_profil = True
            continue
        if stripped.startswith("[") and in_profil:
            in_profil = False
        if in_profil and "developpement" in stripped and "développement" not in line.lower():
            # Verifier que ce n'est pas deja accentue (en ISO-8859-1, e accent = 0xE9)
            findings.append({
                "rule": "P14", "severity": "warning", "line": i,
                "message": "Mot 'developpement' sans accent dans section [profil]",
                "context": line.rstrip()
            })


def check_P15(lines, findings):
    """Mot developpement_x13.txt sans accent."""
    for i, line in enumerate(lines, 1):
        if "developpement_x13.txt" in line.lower():
            findings.append({
                "rule": "P15", "severity": "warning", "line": i,
                "message": "developpement_x13.txt sans accent",
                "context": line.rstrip()
            })


# ---------------------------------------------------------------------------
# Regles CI — Shift-left des moulinettes CI nightly
# ---------------------------------------------------------------------------

# Types DECLARATIFS : la description (sections [masque]/[bloc]/[enregistrements])
# precede le bloc [diva], donc SetModuleInfo y arrive bien au-dela de la ligne 100.
# Mesure standard X.13 : 2431/2438 .dhsf et 798/811 .dhsi portent la directive APRES
# la ligne 100 -- une fenetre positionnelle y produit ~100 % de faux positifs (#243).
# Cote code, l'inverse est vrai : 0 .dhsp et 0 .dhsq du standard l'ont au-dela de 100.
TYPES_DECLARATIFS = (".dhsf", ".dhsi", ".dhse")


def check_CI01(filepath, lines, findings):
    """SetModuleInfo (ou ModuleInfo pour .dhsq) absent -- AUDIT DE CONVENTION.

    HORS jeu par defaut (cf. REGLES_HORS_DEFAUT). `SetModuleInfo` et `ModuleInfo` sont
    une paire de fonctions natives : la premiere positionne une information dans le module,
    la seconde la relit A L'EXECUTION -- Divalto s'en sert pour afficher les versions des
    modules. Son absence ne provoque AUCUNE erreur de compilation, mais le module n'expose
    alors pas sa version. Le standard la pose systematiquement ; en specifique c'est un
    choix du partenaire. A activer explicitement (--rules CI01) par un partenaire dont la
    politique maison est de tracer les releases.
    Source : moulinette 001. Min 30 chars (.dhsp/.dhsi/.dhse/.dhsf), 120 chars (.dhsq).
    """
    ext = os.path.splitext(filepath)[1].lower()
    is_dhsq = ext == ".dhsq"
    keyword = "MODULEINFO" if is_dhsq else "SETMODULEINFO"
    min_len = 120 if is_dhsq else 30
    if ext in TYPES_DECLARATIFS:
        max_lines = len(lines)
        portee = "le fichier"
    else:
        max_lines = min(100, len(lines))
        portee = "les 100 premieres lignes"

    for i in range(max_lines):
        line = lines[i]
        if is_comment_line(line):
            continue
        code = strip_comment(line).upper()
        if keyword in code and len(line.rstrip()) >= min_len:
            return  # OK
    findings.append({
        "rule": "CI01", "severity": "info", "line": 0,
        "message": (f"{keyword} absent ou trop court dans {portee} (min {min_len} chars)"
                    " -- information lue a l'execution par ModuleInfo (Divalto y lit"
                    " la version du module) : systematique dans le standard, libre en"
                    " specifique"),
        "context": ""
    })


def check_CI02(filepath, lines, findings):
    """Procedure/Function non PUBLIC dans un programme TT*.dhsp ou TE*.dhsp.
    Source : moulinette 004.
    """
    basename = os.path.basename(filepath).upper()
    name_no_ext = os.path.splitext(basename)[0]
    # Cible : TT* et TE* uniquement
    if not (name_no_ext.startswith("TT") or name_no_ext.startswith("TE")):
        return
    # Exclure certains prefixes en positions 3-4
    if len(name_no_ext) >= 4:
        mid = name_no_ext[2:4]
        if mid in ("PP", "PC", "PM", "QC", "TC", "TM", "P9", "PZ"):
            return
    if name_no_ext.startswith("DIVALTO") or name_no_ext.startswith("IA_"):
        return

    proc_pat = re.compile(r'^\s*(Procedure|Function)\s+\w+', re.IGNORECASE)
    exclude_pat = re.compile(r'(GETADRESS|PROCEDURECALL|FUNCTIONCALL)', re.IGNORECASE)
    public_pat = re.compile(r'\bPublic\b', re.IGNORECASE)
    proto_pat = re.compile(r'\bProto\b', re.IGNORECASE)

    for i, line in enumerate(lines, 1):
        if is_comment_line(line):
            continue
        code = strip_comment(line)
        if not proc_pat.match(code):
            continue
        if exclude_pat.search(code):
            continue
        if public_pat.search(code) or proto_pat.search(code):
            continue
        findings.append({
            "rule": "CI02", "severity": "error", "line": i,
            "message": f"Procedure/Function non PUBLIC dans {basename}",
            "context": line.rstrip()
        })


# CI03 -- plusieurs Case directs sur le meme RecordSql, sans composition, jusqu'a la lecture.
_CI03_WHERE = re.compile(
    r'([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\s*\.WHERE\.([A-Za-z_]\w*)\s*(\(|\.\s*([A-Za-z_]\w*))?',
    re.IGNORECASE)
# Membres de Where qui ne sont pas des Case : ils composent ou remettent a zero. `Exists` n'en
# est pas : c'est un Case, declare 1083 fois dans les .dhsq du standard X.13.
_CI03_METHODES_WHERE = {"ADDCONDITION", "ADDANDCONDITION", "ADDORCONDITION", "REMOVECONDITION",
                        "USECLAUSE", "ADDCLAUSE", "EXISTSRESET"}
# Methodes d'instance qui executent la requete.
_CI03_LECTURES = {"SELECT", "READEROPEN", "READERSELECT", "DIRECTSELECT", "DIRECTREADEROPEN",
                  "DIRECTREADERSELECT", "PAGINGREADERSELECT", "GETCOUNT", "DELETEWHERE",
                  "UPDATEWHERE", "UPDATEVALUES", "READERSELECTDISTINCTVALUE", "SQLSELECT",
                  "EXISTS"}
_CI03_METHODE = re.compile(r'([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\.([A-Za-z_]\w*)\s*\(', re.IGNORECASE)
# Lecture par une fonction intermediaire : Select_Xxx(obj, ...), GT_Select_recordSql(obj)...
_CI03_LECTURE_FONCTION = re.compile(
    r'\b(?:[A-Za-z0-9]+_)?(?:Select|ReaderSelect|ReaderOpen|DirectSelect|GetCount|DeleteWhere|'
    r'PagingReaderSelect|Exists)(?:_\w+)?\s*\(\s*([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\s*[,)]',
    re.IGNORECASE)
# Tout autre appel qui recoit l'objet en premier argument : effet inconnu (il peut lire, ou
# poser ses propres conditions). L'attente est videe sans rien signaler.
_CI03_APPEL_OBJET = re.compile(r'\b[A-Za-z_]\w*\s*\(\s*([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\s*[,)]',
                               re.IGNORECASE)
_CI03_RAZ = re.compile(r'\b\w*CLEARALLCONDITION\s*\(\s*([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)',
                       re.IGNORECASE)
_CI03_AJOUTER = re.compile(r'\bAJOUTER_CONDITION\w*\s*\(', re.IGNORECASE)
_CI03_ROUTINE = re.compile(
    r'^\s*(?:(?:Public|Private|Protected|Static)\s+)*(?:Procedure|Function)\b'
    r'|^\s*(?:EndP|EndF|EndProcedure|EndFunction)\b', re.IGNORECASE)
_CI03_IF = re.compile(r'^\s*If\b', re.IGNORECASE)
_CI03_ELSE = re.compile(r'^\s*(?:Else|ElseIf|ElsIf)\b', re.IGNORECASE)
_CI03_ENDIF = re.compile(r'^\s*EndIf\b', re.IGNORECASE)
_CI03_SWITCH = re.compile(r'^\s*(?:Switch|Switch2|SwitchString)\b', re.IGNORECASE)
_CI03_CASE = re.compile(r'^\s*(?:Case|Default)\b', re.IGNORECASE)
_CI03_ENDS = re.compile(r'^\s*(?:EndS|EndSwitch)\b', re.IGNORECASE)


def _ci03_instructions(code):
    """Decoupe une ligne sur `|`, separateur de ligne logique DIVA, hors chaine."""
    out, cur, quote = [], [], None
    for c in code:
        if quote:
            cur.append(c)
            if c == quote:
                quote = None
        elif c in "'\"":
            quote = c
            cur.append(c)
        elif c == '|':
            out.append(''.join(cur))
            cur = []
        else:
            cur.append(c)
    out.append(''.join(cur))
    return out


def check_CI03(lines, findings, dhsf=False):
    """Plusieurs Case directs poses sur le meme RecordSql, sans composition, jusqu'a la lecture.

    Un Case direct (`obj.Where.<Case>(...)`) choisit LA condition de l'instance : le suivant
    la remplace (#982, cf. reference/rules-ci.md, fiche CI03). Deux Case directs ou plus,
    ni composes (AddCondition, <Case>.AddAndCondition, Ajouter_Condition, UseClause) ni
    separes par une lecture, perdent tous les criteres sauf le dernier -- sans aucune
    erreur. Un Case seul n'est jamais signale : il filtre (371 cas dans le standard X.13).
    La regle d'origine (moulinette 009 : `.WHERE` sans AddCondition dans les 10 lignes)
    levait 283 avertissements sur le standard, aucun fonde.

    Portee : la routine englobante ; branches exclusives d'un If ou d'un Switch distinguees.
    Dans un .dhsf, seul le bloc [diva] est lu ([diva_base] est la copie du standard).

    ANGLE MORT ASSUME -- ne pas "corriger" sans relire la mesure (cf. reference/rules-ci.md,
    fiche CI03). Une accumulation (`AddAndCondition`, `Ajouter_Condition`) sans l'injection
    `AddCondition(nom, var)` qui la cloture n'est pas signalee : 223 des 3456 routines du
    standard X.13 utilisant AddAndCondition n'ont aucun AddCondition( dans le meme corps --
    mais 142 d'entre elles accumulent dans un parametre passe par ADRESSE (l'appelant
    injecte, c'est legitime), et une part des 81 restantes sont des hooks dont le contrat est
    que le framework injecte. Le controle reste humain, a la relecture (RETEX #163).
    """
    en_diva = not dhsf
    attente = {}     # OBJET -> [(CASE, case, ligne, branche)]
    noms_obj = {}    # OBJET -> graphie d'origine
    pile, bloc = [], 0

    def signaler(cle, poses, ligne_lecture):
        uniques = {}                      # ordre de la DERNIERE pose : c'est elle qui compte
        for p in poses:
            uniques.pop(p[0], None)
            uniques[p[0]] = p
        u = list(uniques.values())

        def exclusifs(a, b):
            da, db = dict(a[3]), dict(b[3])
            return any(k in db and da[k] != db[k] for k in da)

        if len(u) < 2 or all(exclusifs(u[i], u[j])
                             for i in range(len(u)) for j in range(i + 1, len(u))):
            return
        dernier = u[-1]
        findings.append({
            "rule": "CI03", "severity": "warning", "line": dernier[2],
            "message": "%s : %d Case directs (%s) poses sans composition avant la lecture "
                       "(ligne %d) -- seul le dernier s'applique. Pour les cumuler : "
                       "AddCondition('<Case>') apres chacun, ou les accumuler "
                       "(AddAndCondition / Ajouter_Condition) puis AddCondition(nom, var). "
                       "Si l'instance est reutilisee, retirer d'abord les conditions qu'elle porte, "
                       "comme le standard : <XX>_ClearAllCondition les retire toutes, "
                       "RemoveCondition(nom) celle de ce nom seulement."
                       % (noms_obj.get(cle, cle), len(u), ", ".join(p[1] for p in u),
                          ligne_lecture),
            "context": lines[dernier[2] - 1].rstrip(),
        })

    for i, line in enumerate(lines):
        ln = i + 1
        if dhsf:
            marque = line.strip().lower()
            if marque == "[diva]":
                en_diva, attente, pile = True, {}, []
                continue
            if marque in ("[/diva]", "[diva_base]"):
                en_diva, attente, pile = False, {}, []
                continue
        if not en_diva or is_comment_line(line):
            continue
        code = _mask_string_contents(strip_comment(line))
        if not code.strip():
            continue
        for st in _ci03_instructions(code):
            if _CI03_ROUTINE.match(st):
                attente, pile = {}, []
                continue
            if _CI03_IF.match(st) and not re.search(r'\bThen\b.+\S', st, re.IGNORECASE):
                bloc += 1
                pile.append([bloc, 0])
            elif _CI03_ELSE.match(st) and pile:
                pile[-1][1] += 1
            elif _CI03_ENDIF.match(st) and pile:
                pile.pop()
            elif _CI03_SWITCH.match(st):
                bloc += 1
                pile.append([bloc, 0])
            elif _CI03_CASE.match(st) and pile:
                pile[-1][1] += 1
            elif _CI03_ENDS.match(st) and pile:
                pile.pop()
            branche = tuple(tuple(x) for x in pile)

            for m in _CI03_RAZ.finditer(st):
                attente.pop(m.group(1).upper(), None)
            if _CI03_AJOUTER.search(st):
                attente = {}
            for m in _CI03_WHERE.finditer(st):
                cle, case = m.group(1).upper(), m.group(2)
                if case.upper() in _CI03_METHODES_WHERE:
                    attente.pop(cle, None)
                elif m.group(4):                      # <Case>.AddAndCondition(...) : compose
                    if cle in attente:
                        attente[cle] = [p for p in attente[cle] if p[0] != case.upper()]
                elif m.group(3) == "(":
                    noms_obj.setdefault(cle, m.group(1))
                    attente.setdefault(cle, []).append((case.upper(), case, ln, branche))

            lus = {m.group(1).upper() for m in _CI03_METHODE.finditer(st)
                   if m.group(2).upper() in _CI03_LECTURES
                   and ".WHERE" not in m.group(1).upper()}
            lus |= {m.group(1).upper() for m in _CI03_LECTURE_FONCTION.finditer(st)}
            for cle in lus:
                if cle in attente:
                    signaler(cle, attente.pop(cle), ln)
            for m in _CI03_APPEL_OBJET.finditer(st):
                attente.pop(m.group(1).upper(), None)


def check_CI04(filepath, lines, findings):
    """Include d'un programme PC*.dhsp dans un TT*.dhsp ou TM*.dhsp.
    Source : moulinette 020.
    """
    basename = os.path.basename(filepath).upper()
    name_no_ext = os.path.splitext(basename)[0]
    if not (name_no_ext.startswith("TT") or name_no_ext.startswith("TM")):
        return

    include_pat = re.compile(r'\bInclude\s+["\']?(PC\w+\.dhsp)', re.IGNORECASE)
    for i, line in enumerate(lines, 1):
        if is_comment_line(line):
            continue
        code = strip_comment(line)
        m = include_pat.search(code)
        if m:
            findings.append({
                "rule": "CI04", "severity": "error", "line": i,
                "message": f"Include de {m.group(1)} dans {basename} (PC* interdit dans TT/TM)",
                "context": line.rstrip()
            })


def check_CI05(data, findings):
    """#top sans #fetch correspondant (fuite de ressources).
    Source : moulinette 040.
    """
    # Dans un .dhsq, #top est dans les tags XML
    top_pat = re.compile(r'#top\b', re.IGNORECASE)
    fetch_pat = re.compile(r'#fetch\b', re.IGNORECASE)
    top_count = len(top_pat.findall(data))
    fetch_count = len(fetch_pat.findall(data))
    if top_count > 0 and fetch_count == 0:
        findings.append({
            "rule": "CI05", "severity": "warning", "line": 0,
            "message": f"#top ({top_count} occurrence(s)) sans #fetch correspondant (fuite de ressources)",
            "context": ""
        })


def check_CI06(data, findings):
    """GROUP BY present avec INSERT=YES, UPDATE=YES ou DELETE=YES dans le <FROM>.
    Source : moulinette 052.
    """
    # Les attributs sont dans la balise ouvrante (`<FROM Insert=Yes ...>`) et aucun .dhsq n'ecrit
    # `</FROM>` : l'ancienne recherche `<FROM>(.*?)</FROM>` ne trouvait jamais rien, la regle ne
    # pouvait pas se declencher. Chaque RecordSql se juge sur son propre <GroupBy> et son propre FROM.
    debuts = [m.start() for m in re.finditer(r'<\s*RecordSql\b', data, re.IGNORECASE)] or [0]
    for k, debut in enumerate(debuts):
        bloc = data[debut:debuts[k + 1] if k + 1 < len(debuts) else len(data)]
        if not re.search(r'<\s*GroupBy\b', bloc, re.IGNORECASE):
            continue
        balise = re.search(r'<\s*FROM\b([^>]*)>', bloc, re.IGNORECASE)
        if not balise:
            continue
        for attr in ("INSERT", "UPDATE", "DELETE"):
            if re.search(rf'\b{attr}\s*=\s*["\']?YES\b', balise.group(1), re.IGNORECASE):
                ligne = data.count("\n", 0, debut + balise.start()) + 1
                findings.append({
                    "rule": "CI06", "severity": "error", "line": ligne,
                    "message": f"GROUP BY avec {attr}=YES dans <FROM> (incompatible)",
                    "context": balise.group(0).strip()[:100]
                })
                break


def check_CI07(lines, findings):
    """Variable SQL declaree avec une casse et utilisee avec une autre.
    Source : moulinette 056. Cible : fichiers .sql.
    """
    declare_pat = re.compile(r'DECLARE\s+(@\w+)', re.IGNORECASE)
    var_pat = re.compile(r'(@\w+)')

    # Collecter les declarations
    declarations = {}  # nom_lower -> (nom_declare, ligne)
    for i, line in enumerate(lines, 1):
        for m in declare_pat.finditer(line):
            var_name = m.group(1)
            declarations[var_name.lower()] = (var_name, i)

    if not declarations:
        return

    # Chercher les utilisations avec casse differente
    reported = set()
    for i, line in enumerate(lines, 1):
        for m in var_pat.finditer(line):
            var_name = m.group(1)
            key = var_name.lower()
            if key in declarations:
                declared_name, decl_line = declarations[key]
                if var_name != declared_name and key not in reported:
                    reported.add(key)
                    findings.append({
                        "rule": "CI07", "severity": "warning", "line": i,
                        "message": f"Variable {var_name} utilisee avec casse differente de la declaration {declared_name} (ligne {decl_line})",
                        "context": line.rstrip()
                    })


# Nature d'un champ au dictionnaire (cf. managing-diva-dictionaries, nature-types.md) : un entier
# seul (`1`, `10`), ou un tableau d'entiers (`1*50`), est alphanumerique ; `N,M` / `N,D<m>` est
# numerique, comme `B` (binaire : le CeBin des dictionnaires du standard). Autre forme : inconnue.
_NATURE_ALPHA = re.compile(r"^\d+(?:\*\d+)*$")
_NATURE_NUMERIQUE = re.compile(r"^(?:\d+,D?\d|B\d*)$", re.IGNORECASE)
_NATURES_DICTIONNAIRE = {}


def natures_dictionnaire(chemin):
    """{NOM DU CHAMP: Nature} des blocs [CHAMP] d'un .dhsd (une Nature par nom et par dictionnaire)."""
    if chemin not in _NATURES_DICTIONNAIRE:
        natures, dans_champ, nom = {}, False, None
        try:
            with open(chemin, encoding="iso-8859-1") as f:
                for ligne in f:
                    s = ligne.strip()
                    if s.startswith("["):
                        dans_champ, nom = s.upper() == "[CHAMP]", None
                    elif dans_champ and s[:4].lower() == "nom=":
                        nom = s[4:].split(",")[0].strip().upper()
                    elif dans_champ and nom and s[:7].lower() == "nature=":
                        natures[nom] = s[7:].strip()
        except OSError:
            pass
        _NATURES_DICTIONNAIRE[chemin] = natures
    return _NATURES_DICTIONNAIRE[chemin]


def check_CI08(path, lines, findings):
    """Code enregistrement compare a une valeur de l'autre type.
    CeBin est un nombre (tinyint) : le comparer a une chaine est faux. Ce, Ce1..Ce9 portent des
    chiffres ou des lettres : leur Nature, lue au dictionnaire, dit s'ils se comparent a une
    chaine (alphanumerique) ou a un nombre (numerique). Source : moulinette 801.
    """
    comparaison = re.compile(r"""\b(CEBIN\d?|CE\d?)\s*(<>|<=|>=|=|<|>)\s*('[^']*'|"[^"]*"|\d+\b)""",
                             re.IGNORECASE)
    dictionnaires = None   # [(nom, {champ: nature})], fichiers introuvables
    non_tranches = {}      # champ -> (raison, [lignes])
    for i, line in enumerate(lines, 1):
        if is_comment_line(line):
            continue
        for m in comparaison.finditer(strip_comment(line)):
            champ, op, valeur = m.group(1), m.group(2), m.group(3)
            chaine = valeur[0] in "'\""
            texte = f"{champ} {op} {valeur}"
            if champ.upper().startswith("CEBIN"):
                if chaine:
                    findings.append({
                        "rule": "CI08", "severity": "error", "line": i,
                        "message": f"{texte} : CeBin est un nombre (tinyint), le comparer a un nombre, pas a une chaine",
                        "context": line.rstrip()
                    })
                continue
            if dictionnaires is None:
                noms = re.findall(r"\b([\w\-]+\.dhsd)\b", "\n".join(lines), re.IGNORECASE)
                noms = sorted({n.lower() for n in noms})
                trouves = [(n, trouver_fichier(n, path)) for n in noms]
                dictionnaires = ([(n, natures_dictionnaire(c)) for n, c in trouves if c],
                                 [n for n, c in trouves if not c])
            lus, introuvables = dictionnaires
            natures = {(nat, n) for n, d in lus for nat in [d.get(champ.upper())] if nat}
            classes = {"alpha" if _NATURE_ALPHA.match(nat) else
                       "numerique" if _NATURE_NUMERIQUE.match(nat) else None for nat, _ in natures}
            if introuvables or len(classes) != 1 or None in classes:
                raison = ("dictionnaire(s) introuvable(s) : " + ", ".join(introuvables)
                          + " (option --search-dir)" if introuvables else
                          "aucun dictionnaire du fichier ne le declare" if not natures else
                          "Nature non tranchee : " + ", ".join(f"{nat} ({n})" for nat, n in sorted(natures)))
                non_tranches.setdefault(champ.upper(), (raison, []))[1].append(i)
                continue
            nature, dico = sorted(natures)[0]
            if classes == {"alpha"} and not chaine:
                message = (f"{texte} : {champ} est alphanumerique (Nature {nature}, {dico}) -- comparer "
                           f"a une chaine ('{valeur}'), pas a un nombre")
            elif classes == {"numerique"} and chaine:
                message = (f"{texte} : {champ} est numerique (Nature {nature}, {dico}) -- comparer "
                           f"a un nombre, pas a une chaine")
            else:
                continue
            findings.append({
                "rule": "CI08", "severity": "error", "line": i,
                "message": message,
                "context": line.rstrip()
            })
    for champ, (raison, lignes) in non_tranches.items():
        noter_non_verifie("CI08", lignes[0], f"{champ} compare a une valeur (L"
                          + ", L".join(map(str, lignes)) + f") : Nature inconnue -- {raison}")


def check_CI09(data, findings):
    """SELECT TOP 1 au lieu de SELECT #TOP1 (incompatible DB2).
    Source : moulinette 801.
    """
    # Dans un .dhsq, SELECT TOP 1 devrait etre SELECT #TOP1
    top1_pat = re.compile(r'SELECT\s+TOP\s+1\b', re.IGNORECASE)
    for i, line in enumerate(_lignes(data), 1):
        if top1_pat.search(line):
            findings.append({
                "rule": "CI09", "severity": "warning", "line": i,
                "message": "SELECT TOP 1 au lieu de SELECT #TOP1 (incompatible DB2)",
                "context": line.rstrip()
            })


# Declaration d'enregistrement (Manuel de reference Diva, page Record) :
# `[Public|Protected|Extern|Shared] Record [KeepDataNames] dico mnemo [instance]`. Le dictionnaire
# peut etre entre quotes, et le mnemonique colle a la quote fermante (`"Gtfdd.dhsd"DTRMOUV`).
_DECLARATION_RECORD = re.compile(
    r"""^\s*(?:(?:public|protected|extern|shared)\s+)?record\s+(?:keepdatanames\s+)?"""
    r"""(?:(?P<dq>'[^']*'|"[^"]*")\s*|(?P<d>[^\s;'"]+)\s+)(?P<mnemo>[A-Za-z_]\w*)""", re.IGNORECASE)


def check_CI10(lines, findings):
    """Enregistrement ScrollBar du dictionnaire systeme declare au lieu de ScrollBar32.
    Seule la position TYPE d'une declaration Record compte : une instance, un parametre ou un
    usage nommes `ScrollBar` ne disent rien du type. Source : moulinette 802.
    """
    for i, line in enumerate(lines, 1):
        if is_comment_line(line):
            continue
        m = _DECLARATION_RECORD.match(strip_comment(line))
        if not m or m.group("mnemo").lower() != "scrollbar":
            continue
        dico = (m.group("dq") or m.group("d")).strip("'\"").strip()
        if os.path.basename(dico).lower() != "ddsys.dhsd":
            continue
        findings.append({
            "rule": "CI10", "severity": "warning", "line": i,
            "message": "Enregistrement ScrollBar de DDSYS.dhsd (15 bits, 32 767 lignes au plus) : declarer ScrollBar32",
            "context": line.rstrip()
        })


def check_CI11(lines, findings):
    """Code apres instruction RETURN (code mort).
    Source : moulinette 802.
    """
    return_pat = re.compile(r'^\s*RETURN\b', re.IGNORECASE)
    end_pat = re.compile(r'^\s*(EndP|EndF|Procedure|Function)\b', re.IGNORECASE)

    for i, line in enumerate(lines):
        if is_comment_line(line):
            continue
        if return_pat.match(line):
            # Verifier les lignes suivantes jusqu'a EndP/EndF/Procedure/Function
            for j in range(i + 1, len(lines)):
                next_line = lines[j]
                next_stripped = next_line.strip()
                if not next_stripped or is_comment_line(next_line):
                    continue
                if end_pat.match(next_line):
                    break  # EndP/EndF suit le RETURN, c'est normal
                # Il y a du code actif apres le RETURN
                findings.append({
                    "rule": "CI11", "severity": "warning", "line": j + 1,
                    "message": "Code mort apres RETURN",
                    "context": next_line.rstrip()
                })
                break  # Un seul signalement par RETURN


# S13 -- un champ de dictionnaire recopie dans un champ plus court. L'affectation ne dit rien
# (Manuel de reference, page « = Affectation ») : en alphanumerique, la valeur est tronquee a
# droite ; en numerique, au-dela de la partie entiere de la destination, la valeur recue est 0
# -- mesure : 9999999999 affecte a un 4,0 donne 0000 --, pas une valeur tronquee. Les decimales
# ne sont pas signalees : l'arrondi aux decimales de la destination est le comportement
# documente, et le standard s'en sert. Une Nature `N,D<m>` (decimales variables) n'est pas
# comparee : sa partie entiere n'est pas connue. Une etiquette de depassement apres l'expression
# (`= expression A|T|S etiquette`) traite le depassement : la partie entiere n'est pas signalee.
_AFFECTATION_CHAMPS = re.compile(
    r"^\s*([A-Za-z_]\w*)\.([A-Za-z_]\w*)\s*=\s*([A-Za-z_]\w*)\.([A-Za-z_]\w*)"
    r"(?:\s+([ATS])(?:\s+([A-Za-z_]\w*))?)?\s*$", re.IGNORECASE)
# La meme recopie sur un champ indice (`inst.champ(i)`) : comptee, pas comparee.
_INDICE = r"(?:\((?:[^()]|\([^()]*\))*\))?"
_AFFECTATION_INDICEE = re.compile(
    r"^\s*[A-Za-z_]\w*\.[A-Za-z_]\w*" + _INDICE + r"\s*=\s*[A-Za-z_]\w*\.[A-Za-z_]\w*" + _INDICE
    + r"(?:\s+[ATS](?:\s+[A-Za-z_]\w*)?)?\s*$", re.IGNORECASE)
_NATURE_FIXE = re.compile(r"^(\d+),(\d)$")
_NATURE_VARIABLE = re.compile(r"^\d+,D\d$", re.IGNORECASE)


def _capacite(nature):
    """('alpha', caracteres) | ('entiers', chiffres entiers) | ('variable', None) | None.
    La virgule decimale occupe une position (page « Natures » : un 10,2 va jusqu'a 9999999,99,
    sept chiffres entiers)."""
    if re.match(r"^\d+$", nature):
        return ("alpha", int(nature))
    m = _NATURE_FIXE.match(nature)
    if m:
        n, d = int(m.group(1)), int(m.group(2))
        return ("entiers", n - d - (1 if d else 0))
    if _NATURE_VARIABLE.match(nature):
        return ("variable", None)
    return None


def check_S13(path, lines, findings):
    """Champ de dictionnaire recopie dans un champ plus court (voir le commentaire ci-dessus).
    Les deux enregistrements doivent etre declares dans le fichier (`Record <dico>.dhsd <table>
    [<instance>]`) et leurs dictionnaires trouves (repertoire du fichier, puis --search-dir) ;
    sinon la recopie est rendue dans `non_verifie`."""
    instances = {}   # INSTANCE -> {(dictionnaire, TABLE)} ; plus d'une table : non tranche
    for line in lines:
        if is_comment_line(line):
            continue
        s = strip_comment(line)
        m = _DECLARATION_RECORD.match(s)
        if not m:
            continue
        dico = (m.group("dq") or m.group("d")).strip("'\"").strip()
        if not dico.lower().endswith(".dhsd"):
            continue
        suite = re.match(r"\s+([A-Za-z_]\w*)", s[m.end():])
        instance = (suite.group(1) if suite else m.group("mnemo")).upper()
        instances.setdefault(instance, set()).add((os.path.basename(dico).lower(),
                                                   m.group("mnemo").upper()))

    def nature(instance, champ):
        cibles = instances.get(instance.upper())
        if not cibles or len(cibles) != 1:
            return None
        dico, table = next(iter(cibles))
        chemin = trouver_fichier(dico, path)
        if not chemin or champ.upper() not in champs_des_tables(chemin).get(table, ()):
            return None
        nat = natures_dictionnaire(chemin).get(champ.upper())
        return (nat, dico) if nat else None

    non_resolues, variables, indicees, premiere = 0, 0, 0, 0
    for i, line in enumerate(lines, 1):
        if is_comment_line(line):
            continue
        m = _AFFECTATION_CHAMPS.match(strip_comment(line))
        if not m:
            if _AFFECTATION_INDICEE.match(strip_comment(line)):
                indicees += 1
                premiere = premiere or i
            continue
        dst, src = nature(m.group(1), m.group(2)), nature(m.group(3), m.group(4))
        if not dst or not src:
            non_resolues += 1
            premiere = premiere or i
            continue
        cd, cs = _capacite(dst[0]), _capacite(src[0])
        if not cd or not cs:
            continue
        if "variable" in (cd[0], cs[0]):
            if {cd[0], cs[0]} <= {"variable", "entiers"}:   # deux numeriques : non tranche
                variables += 1
                premiere = premiere or i
            continue
        if cd[0] != cs[0]:
            continue
        if cd[1] >= cs[1] or (cd[0] == "entiers" and m.group(6)):
            continue
        effet = (f"une valeur de plus de {cd[1]} caractere(s) est tronquee a droite"
                 if cd[0] == "alpha" else
                 f"au-dela de {cd[1]} chiffre(s) entier(s), la valeur recue est 0 (des # sous "
                 f"SharpOnOverflow) -- pas une valeur tronquee")
        findings.append({
            "rule": "S13", "severity": "warning", "line": i,
            "message": (f"{m.group(1)}.{m.group(2)} (Nature {dst[0]}, {dst[1]}) recoit "
                        f"{m.group(3)}.{m.group(4)} (Nature {src[0]}, {src[1]}) : {effet}, "
                        f"sans erreur ni message"),
            "context": line.rstrip()
        })
    if non_resolues or variables or indicees:
        raisons = []
        if non_resolues:
            raisons.append(f"{non_resolues} dont un enregistrement ou un champ n'est pas resolu "
                           f"(enregistrement declare hors du fichier ou sur plusieurs tables, "
                           f"dictionnaire introuvable : option --search-dir, champ absent de sa table)")
        if variables:
            raisons.append(f"{variables} sur une Nature a decimales variables (N,D<m>), dont la "
                           f"partie entiere n'est pas connue")
        if indicees:
            raisons.append(f"{indicees} sur un champ indice (inst.champ(i)), non compare")
        noter_non_verifie("S13", premiere, "recopie(s) de champ a champ non comparee(s) : "
                          + " ; ".join(raisons))


# Sections de code d'un masque : `[diva]` (le code du masque, ou de la surcharge) et `[diva_base]`
# (la copie du code du masque de base, dans une surcharge).
_SECTION_DIVA = re.compile(r"^\s*\[(/?diva(?:_base)?)\]\s*$", re.IGNORECASE)


def _sections_diva(lines):
    """{'diva': [(numero, ligne)], 'diva_base': [(numero, ligne)]}."""
    courante, sections = None, {"diva": [], "diva_base": []}
    for i, line in enumerate(lines, 1):
        m = _SECTION_DIVA.match(line)
        if m:
            nom = m.group(1).lower()
            courante = None if nom.startswith("/") else nom
            continue
        if courante in sections:
            sections[courante].append((i, line))
    return sections


def _inclus(path, lines, vus=None):
    """(chemins des fichiers inclus par `lines`, a toute profondeur ; noms des introuvables)."""
    vus = vus if vus is not None else {os.path.abspath(path).lower()}
    trouves, introuvables = [], []
    for line in lines:
        if is_comment_line(line) or line.lstrip().startswith(";"):
            continue
        m = _DECLARATION.match(line)
        if not m or m.group(1).lower() != "include":
            continue
        chemin = trouver_fichier(m.group(2), path)
        if chemin is None:
            introuvables.append(m.group(2).strip().lower())
            continue
        if chemin.lower() in vus:
            continue
        vus.add(chemin.lower())
        trouves.append(chemin)
        try:
            with open(chemin, encoding="iso-8859-1", newline="") as f:
                sous = _lignes(f.read())
        except OSError:
            continue
        sous_trouves, sous_introuvables = _inclus(chemin, sous, vus)
        trouves += sous_trouves
        introuvables += sous_introuvables
    return trouves, introuvables


def _lire(chemin):
    try:
        with open(chemin, encoding="iso-8859-1", newline="") as f:
            return _lignes(f.read())
    except OSError:
        return None


# S14 -- le fichier se declare lui-meme comme Module : directement, ou parce qu'un fichier qu'il
# inclut (un communs qui liste les modules d'une application, a toute profondeur) declare
# `Module <lui>.dhop`. Erreur de compilation. Le conseil est de retirer l'Include du module : retirer
# le module de la liste du communs risque de casser les autres sources qui l'incluent. Les modules
# qui se declarent l'un l'autre ne sont PAS vises : le standard en a 157 paires, et il compile.

def _porteur_module(chemin, moi, vus, introuvables):
    """Le fichier (`chemin` ou l'un de ses inclus) qui declare `Module <moi>`, ou None."""
    lignes = _lire(chemin)
    if lignes is None:
        introuvables.append(os.path.basename(chemin))
        return None
    for line in lignes:
        if is_comment_line(line) or line.lstrip().startswith(";"):
            continue
        m = _DECLARATION.match(line)
        if not m:
            continue
        nom = m.group(2).strip().lower()
        if m.group(1).lower() == "module":
            if os.path.basename(nom) == moi:
                return chemin
            continue
        sous = trouver_fichier(nom, chemin)
        if sous is None:
            introuvables.append(nom)
        elif sous.lower() not in vus:
            vus.add(sous.lower())
            porteur = _porteur_module(sous, moi, vus, introuvables)
            if porteur:
                return porteur
    return None


def check_S14(path, lines, findings):
    """Le fichier se declare lui-meme comme Module (voir le commentaire ci-dessus)."""
    moi = os.path.splitext(os.path.basename(path))[0].lower() + ".dhop"
    soi = os.path.abspath(path).lower()
    for i, line in enumerate(lines, 1):
        if is_comment_line(line) or line.lstrip().startswith(";"):
            continue
        m = _DECLARATION.match(line)
        if not m:
            continue
        nom = m.group(2).strip().lower()
        if m.group(1).lower() == "module":
            if os.path.basename(nom) == moi:
                findings.append({
                    "rule": "S14", "severity": "error", "line": i,
                    "message": f"Le fichier se declare lui-meme : Module {moi} -- erreur de compilation ; "
                               f"retirer cette declaration",
                    "context": line.rstrip()})
            continue
        chemin = trouver_fichier(nom, path)
        introuvables = []
        if chemin is None:
            introuvables.append(nom)
            porteur = None
        else:
            porteur = _porteur_module(chemin, moi, {soi, chemin.lower()}, introuvables)
        if porteur:
            par = "" if porteur == chemin else f" (par {os.path.basename(chemin)})"
            findings.append({
                "rule": "S14", "severity": "error", "line": i,
                "message": f"{os.path.basename(porteur)}, inclus ici{par}, declare Module {moi} : le fichier "
                           f"se declare lui-meme -- erreur de compilation. Retirer cet Include du module, "
                           f"plutot que le module de la liste (qui peut servir a d'autres sources)",
                "context": line.rstrip()})
        elif introuvables:
            noter_non_verifie("S14", i, f"Include introuvable ({', '.join(sorted(set(introuvables)))}) : on ne "
                                        f"sait pas s'il declare Module {moi} (option --search-dir)")


# S15 -- un calcul ou un litteral passe a un parametre declare par adresse. La documentation
# l'interdit pour une constante (page « Quel passage de parametres utiliser ? » : « Il est
# impossible de passer une constante par adresse ») ; un calcul n'est pas non plus une variable que la
# routine puisse modifier (#629, #819). Le source d'un module declare
# introuvable : ses routines ne sont pas connues, et la regle le dit dans `non_verifie` (#559).
# Le resultat d'une fonction, lui, compile (`Find_GMTINTFAM(Get_GMTINT_IntFam(),...)`,
# 5 fichiers du standard) : il n'est pas signale. Le parametre par adresse se lit au `&` de la
# signature : routines du fichier, de ses inclus, et routines PUBLIQUES des modules qu'il declare
# (source trouve) -- une routine privee d'un module ne s'appelle pas d'ailleurs. Un argument nomme
# (`b = valeur`) se rattache a son parametre par le nom : la page « Appel d'une fonction/procedure »
# les permet « dans un ordre quelconque ». Les instructions natives : celles dont le prototype
# documente marque le parametre par `&` (manuel de reference X.13 : 49 instructions ; au standard,
# aucun de leurs 507 appels ne passe un calcul ni un litteral a ces positions), et XmeListSetOffset
# (2e parametre), bien que sa page ne le marque pas par `&` (#629). Non lus : l'appel
# d'une procedure sans parentheses (`P 1, y`, que le langage permet) et l'appel prefixe par son
# module (`Module.Routine(...)`).
_NATIVES_DOCUMENTEES = {
    "ASSEMBLYGETERROR": {1}, "ASSEMBLYMETHODINVOKE": {4}, "ASSEMBLYMETHODINVOKECP": {4},
    "DICTIONARYNEXT": {2, 3}, "DIRECTCOM_READ": {2}, "DIRECTCOM_READTPE": {2}, "DIRECTCOM_WRITE": {2},
    "DIRECTCOM_WRITETPE": {2}, "FROMUTF8TOANSI": {2}, "FROMUTF8TOOEM": {2}, "FROMUTF8TOUNICODE": {2},
    "FTPREQUESTEXECREQUEST": {2, 3}, "FTPREQUESTGETERROR": {2, 3}, "GZIPCOMPRESS": {2}, "GZIPDECOMPRESS": {2},
    "JSONGETERROR": {2, 3}, "JSONGETKEY": {4}, "JSONGETLENGTH": {3}, "JSONGETVALUE": {3}, "JSONPARSE": {2},
    "RECEIVEPROGRAMMESSAGE": {1}, "SEARCHCOMMONFIELDSVALUES": {5}, "SEARCHGETERROR": {1},
    "SEARCHGETONERESULT": {2}, "SEARCHTOOLS": {4}, "SORTCOMPARE": {1, 2}, "WEBREQUESTGETERROR": {2, 3},
    "WEBREQUESTGETHEADERS": {2}, "WEBREQUESTSEND": {3, 4}, "WINDIRGETFILE": {2}, "WINREGREADBINARY": {3},
    "XLOGCHECKUSER": {3}, "XMECALENDARCONSULT": {1}, "XMECALENDARDISPLAY": {1}, "XMECALENDARFIND": {3},
    "XMECALENDARGETCATEGORYBYNAME": {3}, "XMECALENDARGETRESOURCEBYNAME": {3},
    "XMECALENDARGETRESOURCETYPE": {3}, "XMECHARTDISPLAY": {1}, "XMECHARTREMOVEOPTION": {1},
    "XMECHARTSETOPTION": {1}, "XMEGANTTCONSULT": {1}, "XMEGANTTDISPLAY": {1}, "XMESURFACECLEAR": {1},
    "XMESURFACEDISPLAY": {1}, "XMLGETFILEERROR": {1}, "XMLREAD": {2, 3}, "ZIPCOMPRMEMORY": {1, 3},
    "ZOOMCOMBO": {1},
}
NATIVES_PAR_ADRESSE = {nom: (frozenset(positions), None)
                       for nom, positions in dict(_NATIVES_DOCUMENTEES, XMELISTSETOFFSET={2}).items()}
_SIGNATURE = re.compile(r"^\s*((?:(?:public|private|protected|shared)\s+)*)(procedure|function)\s+"
                        r"(?:(\S+)\s+)?(\w+)\s*\(", re.IGNORECASE)
# `Proto` en tete de ligne, sans mot de portee : forme que lit S15. A ne pas confondre avec `_PROTO`
# (Z08), qui accepte un mot de portee devant -- les deux portaient le meme nom, et la seconde
# assignation ecrasait la premiere pour tout le module.
_PROTO_NU = re.compile(r"^\s*Proto\b", re.IGNORECASE)
_APPEL = re.compile(r"(?<![\w.])(\w+)\s*\(")
_NOMBRE = re.compile(r"^[+-]?\d+(?:[.,]\d+)?$")
_SIGNATURES = {}


def _masque_chaines(code):
    """Le contenu des chaines remplace par des `_`, a longueur egale (les positions restent)."""
    return re.sub(r"'[^']*'|\"[^\"]*\"", lambda m: m.group()[0] + "_" * (len(m.group()) - 2) + m.group()[0],
                  code)


_MOTS_OPERATEURS = {"and", "or", "not", "xor", "mod", "div"}


def _separes_par_espace(code, a, b):
    """Les arguments que separe une espace dans code[a:b] : le standard ecrit aussi
    `F(x y, 1)` pour `F(x, y, 1)` (`Controle_DonneeFin(c3xq.tvacoddeb c3xq.tvacodfin, 1, 7953)`,
    13 appels dans 9 masques, qui compilent). Une espace separe deux arguments quand elle tient
    entre la fin d'un terme et le debut d'un autre, sans operateur entre eux. Les crochets d'une
    concatenation (`[a ' ' b]`) groupent comme des parentheses."""
    spans, depart, prof, k = [], a, 0, a
    while k < b:
        c = code[k]
        if c in "([":
            prof += 1
        elif c in ")]":
            prof -= 1
        elif c.isspace() and prof == 0:
            fin = k
            while k < b and code[k].isspace():
                k += 1
            avant = re.search(r"([\w.)\]'\"]+)$", code[depart:fin])
            apres = re.match(r"[\w(\['\"]+", code[k:b])
            if (avant and apres and code[fin - 1] not in "+-*/&=<>" and code[k] not in "+-*/&=<>"
                    and re.sub(r"\W", "", avant.group(1)).lower() not in _MOTS_OPERATEURS
                    and re.sub(r"\W", "", apres.group()).lower() not in _MOTS_OPERATEURS):
                spans.append((depart, fin))
                depart = k
            continue
        k += 1
    spans.append((depart, b))
    return spans


def _arguments(code, debut):
    """code[debut] == '(' : ([(debut, fin) de chaque argument de niveau 0], fin), ou (None, None)
    si la parenthese ne se ferme pas sur la ligne. Virgule ou espace separent les arguments."""
    prof, spans, depart = 0, [], debut + 1
    for k in range(debut, len(code)):
        c = code[k]
        if c in "([":
            prof += 1
        elif c in ")]":
            prof -= 1
            if prof == 0:
                spans += _separes_par_espace(code, depart, k)
                return spans, k
        elif c == "," and prof == 1:
            spans += _separes_par_espace(code, depart, k)
            depart = k + 1
    return None, None


def _signatures(lines, publiques=False):
    """{NOM: (positions des parametres par adresse, noms des parametres)} des routines definies
    dans `lines` -- les seules routines `Public` si `publiques`."""
    table = {}
    for line in lines:
        code = _masque_chaines(strip_comment(line))
        m = _SIGNATURE.match(code)
        if not m or (publiques and "public" not in m.group(1).lower()):
            continue
        spans, _ = _arguments(code, code.index("(", m.end() - 1))
        if spans is None:
            continue
        formels = [code[a:b].strip() for a, b in spans]
        pos = frozenset(n + 1 for n, f in enumerate(formels) if f.startswith("&"))
        if pos:
            table[m.group(4).upper()] = (pos, tuple(f.lstrip("&").strip().upper() for f in formels))
    return table


def _signatures_fichier(chemin, publiques=False):
    if (chemin, publiques) not in _SIGNATURES:
        _SIGNATURES[(chemin, publiques)] = _signatures(_lire(chemin) or [], publiques)
    return _SIGNATURES[(chemin, publiques)]


def _rattacher(code, spans, formels):
    """{position du parametre: (debut, fin) de la valeur recue}. Un argument nomme se rattache par
    son nom ; apres le premier argument nomme, un argument positionnel n'est plus rattache."""
    recus, position, nomme = {}, 0, False
    for a, b in spans:
        m = re.match(r"\s*([A-Za-z_]\w*)\s*=(?![=<>])", code[a:b])
        if m and formels and m.group(1).upper() in formels:
            recus[formels.index(m.group(1).upper()) + 1] = (a + m.end(), b)
            nomme = True
        elif not nomme:
            position += 1
            recus[position] = (a, b)
    return recus


def _genre_argument(arg):
    """'un litteral', 'un calcul', ou None (variable, champ, element de tableau, appel de fonction)."""
    a = arg.strip()
    if not a:
        return None
    if re.fullmatch(r"'_*'|\"_*\"", a) or _NOMBRE.match(a):
        return "un litteral"
    if a.startswith("["):
        return "un calcul"          # une concatenation entre crochets
    niveau0, avant = a, None
    while niveau0 != avant:
        avant, niveau0 = niveau0, re.sub(r"\([^()]*\)", "", niveau0)
    return "un calcul" if re.search(r"[+\-*/&]", niveau0) else None


def check_S15(path, lines, findings, dhsf=False):
    """Calcul ou litteral passe a un parametre declare par adresse (voir le commentaire ci-dessus)."""
    portee = _sections_diva(lines)["diva"] if dhsf else list(enumerate(lines, 1))
    texte = [line for _, line in portee]
    table, ambigus = dict(NATIVES_PAR_ADRESSE), set()

    def ajouter(signatures):
        for nom, pos in signatures.items():
            if nom in table and table[nom] != pos:
                ambigus.add(nom)
            table[nom] = pos

    ajouter(_signatures(texte))
    for chemin in _inclus(path, texte)[0]:
        ajouter(_signatures_fichier(chemin))
    sans_source = []
    for module in declarations(path, texte)[0]:
        source = trouver_fichier(os.path.splitext(module)[0] + ".dhsp", path)
        if source:
            ajouter(_signatures_fichier(source, publiques=True))
        else:
            sans_source.append(module)
    if sans_source:
        noter_non_verifie("S15", 0, "source introuvable pour " + ", ".join(sorted(set(sans_source)))
                          + " : les parametres par adresse de leurs routines ne sont pas connus, leurs "
                            "appels ne sont pas juges (option --search-dir vers les sources livrees)")
    for nom in ambigus:
        table.pop(nom, None)
    multilignes, premiere = 0, 0
    for i, line in portee:
        if is_comment_line(line):
            continue
        brut = strip_comment(line)
        code = _masque_chaines(brut)
        if _SIGNATURE.match(code) or _PROTO_NU.match(code):
            continue
        for m in _APPEL.finditer(code):
            nom = m.group(1).upper()
            if nom not in table:
                continue
            spans, _ = _arguments(code, m.end() - 1)
            if spans is None:
                multilignes += 1
                premiere = premiere or i
                continue
            positions, formels = table[nom]
            recus = _rattacher(code, spans, formels)
            for p in sorted(positions):
                if p not in recus:
                    continue
                a, b = recus[p]
                genre = _genre_argument(code[a:b])
                if genre:
                    findings.append({
                        "rule": "S15", "severity": "error", "line": i,
                        "message": f"{m.group(1)} : le parametre {p} est passe par adresse et recoit {genre} "
                                   f"({brut[a:b].strip()}) -- la routine attend une variable de l'appelant. "
                                   f"Porter la valeur par une variable, puis passer la variable",
                        "context": line.rstrip()})
    if multilignes:
        noter_non_verifie("S15", premiere, f"{multilignes} appel(s) sur plusieurs lignes non lu(s)")


# S16 -- `Return` dans une procedure ou une fonction qui ne contient aucun `Gosub`. Le manuel ne
# decrit `Return` que comme la fin d'un sous-programme appele par `Gosub` (page « Gosub - Return ») ;
# on sort d'une procedure par PReturn, d'une fonction par FReturn. 2 cas au standard.
_RETURN = re.compile(r"^\s*Return\b", re.IGNORECASE)
_GOSUB = re.compile(r"\bGosub\b", re.IGNORECASE)


def check_S16(lines, findings, dhsf=False):
    """Return sans Gosub dans une routine (voir le commentaire ci-dessus)."""
    portee = _sections_diva(lines)["diva"] if dhsf else list(enumerate(lines, 1))
    texte = [line for _, line in portee]
    for bloc in parse_blocks(texte):
        fin = bloc.end_line if bloc.end_line is not None else len(texte) + 1
        corps = [(portee[k - 1][0], texte[k - 1], strip_comment(texte[k - 1]))
                 for k in range(bloc.decl_line + 1, fin)]
        if any(_GOSUB.search(_masque_chaines(code)) for _, _, code in corps):
            continue
        genre, sortie = (("procedure", "PReturn") if bloc.kind == "procedure" else ("fonction", "FReturn"))
        for i, line, code in corps:
            if _RETURN.match(code):
                findings.append({
                    "rule": "S16", "severity": "error", "line": i,
                    "message": f"Return dans la {genre} {bloc.name}, qui ne contient aucun Gosub : Return ne "
                               f"termine qu'un sous-programme appele par Gosub -- sortir par {sortie}",
                    "context": line.rstrip()})


# S18 -- un mot-cle de l'AUTRE nature dans une routine. Une Procedure s'encadre par Beginp / Endp et
# en sort par PReturn ; une Function s'encadre par Beginf / Endf et en sort par FReturn (manuel :
# pages « Beginf/Endf Beginp/Endp », « Preturn », « Freturn »). La regle repose sur ces pages et sur
# la mesure du standard (0 constat) ; aucun numero d'erreur de compilation n'est reproduit pour un
# croisement, le message n'en cite donc aucun. Une seule regle pour tous : meme cause, meme correction. `parse_blocks` attend la paire de la
# nature et ne verrait jamais la paire croisee : on suit la routine depuis sa declaration jusqu'a son
# premier End. Mesure sur le standard X.13 : 0 constat.
_S18_ROUTINE = re.compile(r"^\s*(?:(?:public|private|protected)\s+)*(procedure|function)\s+(\w+)(?:\s+(\w+))?",
                          re.IGNORECASE)
_S18_BEGIN_END = re.compile(r"^\s*(begin|end)([pf])\b", re.IGNORECASE)
_S18_SORTIE = re.compile(r"\b(freturn|preturn)\b", re.IGNORECASE)


def check_S18(lines, findings, dhsf=False):
    """Mot-cle de l'autre nature dans une routine (voir le commentaire ci-dessus)."""
    portee = _sections_diva(lines)["diva"] if dhsf else list(enumerate(lines, 1))
    nature, nom, dans_corps = None, None, False
    for i, line in portee:
        if is_comment_line(line):
            continue
        code = strip_comment(line)
        m = _S18_ROUTINE.match(code)
        if m:
            nature = m.group(1).lower()
            nom = m.group(2) if nature == "procedure" else (m.group(3) or m.group(2))
            dans_corps = False
            continue
        if nature is None:
            continue
        lettre_attendue = "p" if nature == "procedure" else "f"
        genre = "Procedure" if nature == "procedure" else "Function"
        m = _S18_BEGIN_END.match(code)
        if m:
            mot, lettre = m.group(1).lower(), m.group(2).lower()
            if lettre != lettre_attendue:
                bon = ("Begin" if mot == "begin" else "End") + lettre_attendue
                findings.append({
                    "rule": "S18", "severity": "error", "line": i,
                    "message": f"{m.group(1)}{m.group(2)} dans la {genre} {nom} : le corps d'une {genre} "
                               f"s'encadre par {'Beginp/Endp' if nature == 'procedure' else 'Beginf/Endf'} "
                               f"-- ecrire {bon}",
                    "context": line.rstrip()})
            if mot == "end":
                nature, nom, dans_corps = None, None, False
            else:
                dans_corps = True
            continue
        if not dans_corps:
            continue
        for s in _S18_SORTIE.finditer(_masque_chaines(code)):
            mot = s.group(1).lower()
            if mot == "freturn" and nature == "procedure":
                message = (f"{s.group(1)} dans la Procedure {nom} : FReturn termine une fonction -- sortir "
                           f"d'une procedure par PReturn")
            elif mot == "preturn" and nature == "function":
                message = (f"{s.group(1)} dans la Function {nom} : PReturn termine une procedure -- sortir "
                           f"d'une fonction par FReturn(<valeur>)")
            else:
                continue
            findings.append({"rule": "S18", "severity": "error", "line": i, "message": message,
                             "context": line.rstrip()})


# S19 -- identifiant (variable, parametre, membre de structure) declare au nom d'une INSTRUCTION du
# langage (`Smsg`, `Message`...) : « Erreur 94 : <NOM> : Mot reserve du langage ». La liste : les mots natifs de categorie
# « TableDesInstructions » du graphe de connaissance X.13 (releve du 2026-10-20 : 145), dont le refus
# est MESURE par compilation (2026-10-20) : les 145 declares `1 <nom> 1` au niveau module, 144 refuses
# (Erreur 94, une erreur par ligne, sans cascade), 1 accepte -- `affectation`, retire de la liste. Portee
# de la mesure : une variable de niveau module ; un parametre ou un membre de structure n'a pas ete
# compile, et S19 les signale aussi (meme forme de declaration). Les FONCTIONS natives n'y sont pas, par
# decision. Mesure sur le standard X.13 : 0 declaration de ces noms.
_INSTRUCTIONS_DU_LANGAGE = frozenset("""
break case clearobjectscache consolewrite const continue default define depack display do
else elsif endf endif endloop endp endswitch errorfatal errorwarning exitdo exitfor exitloop exitrepeat
extern ferror fileimplicitesset for freturn function get getbegin getend gosub goto hfile hfileversion
htmpfile if include init input label liball libr loop main message messagebeep module moduleload
moduleversion mread mwrite next overwrite overwrittenby pack ping pinglocal pingpermanent playsound pong
preturn print private procedure procedurecall programexit programgoto programsetcomment protected proto
public record recorddiva recordsql recordsqlptrfromvoid recordsqlptrtovoid redodo redofor redoloop
redorepeat redoswitch repeat resetcountersfiles return rmsg round setlanguagecode setmoduleinfo
sharponoverflow sleep smsg sort stringnew structure swap switch switch2 switchstring systemlogwrite
truncate until webservicereturn wend while xmeclearv xmedisp xmedispv xmeexecutetreatmentafter xmeflush
xmeflushasync xmegeticon xmeglobalinputbegin xmeglobalinputend xmehelp xmeinfopage xmeinput
xmeinputendtreatment xmeload xmeloadcurrentdata xmenext xmeresetattribut xmeret xmesetattribut
xmesetcolortheme xmeseticon xmesetoptions xmesetpageoptions xmesetwindowid xmesetwindowsize xmetitle
xmetrapctrld xmiinfobloc xmiinfomask xmiload xmimodifybloc xminewdocument xmiprint xmiprint1
xmiresetattribut xmiret xmisetattribut
""".split())
_S19_DECLARATION = re.compile(r"^\s*\d+\s+([A-Za-z_]\w*)\s+\S")


def check_S19(lines, findings, dhsf=False):
    """Identifiant declare au nom d'une instruction du langage (voir le commentaire ci-dessus)."""
    portee = _sections_diva(lines)["diva"] if dhsf else list(enumerate(lines, 1))
    for i, line in portee:
        if is_comment_line(line):
            continue
        m = _S19_DECLARATION.match(strip_comment(line))
        if m and m.group(1).lower() in _INSTRUCTIONS_DU_LANGAGE:
            findings.append({
                "rule": "S19", "severity": "error", "line": i,
                "message": f"{m.group(1)} porte le nom de l'instruction {m.group(1).upper()} : le compilateur "
                           f"refuse ce nom (Erreur 94 : Mot reserve du langage -- refus mesure par compilation "
                           f"pour une variable de module) -- renommer l'identifiant",
                "context": line.rstrip()})


# S17 -- declaration de portee module (hors procedures et fonctions) jamais citee dans le fichier
# ni dans ses inclus. Information, HORS jeu par defaut (--rules S17). Ne sont jugees que les
# declarations SANS Public, Protected, Extern ni Shared : une donnee publique sert aussi aux masques
# (page Public), une donnee Extern jamais allouee est allouee par le module appele (page Extern). Un
# fichier inclus fournit ses declarations a celui qui l'inclut : il n'est pas juge -- inclus par un
# autre source du repertoire (ou de --search-dir), ou sans procedure ni fonction (257 des 296 fichiers
# inclus du standard n'en ont aucune ; 34 des 4 245 autres). Les membres d'une `Structure` decrivent
# un type, pas une donnee. Une variable dont l'initialiseur appelle une fonction existe pour cet
# appel. Un HFile non cite ouvre quand meme son fichier au chargement et en controle la version : on
# ne conseille pas de le retirer sans verifier.
_VISIBILITE = re.compile(r"^\s*(public|protected|extern|shared)\b", re.IGNORECASE)
_DECL_HFILE = re.compile(r"^\s*(?:(?:public|protected|extern|shared)\s+)?hfile\s+(\S+)\s+(\w+)\s+(\w+)",
                         re.IGNORECASE)
_DECL_VAR1 = re.compile(r"^\s*(?:(?:public|protected|extern|shared)\s+)?1\s+(\w+)", re.IGNORECASE)
_DECL_VARN = re.compile(r"^\s*([2-9]|[1-9]\d)\s+(\w+)")
_INITIALISEUR_APPEL = re.compile(r"=\s*[A-Za-z_]\w*\s*\(")
_ROUTINE_OU_MAIN = re.compile(r"^\s*(?:(?:public|private|protected|shared)\s+)*(?:function|procedure)\s+"
                              r"|^\s*(?:main|beginp|beginf)\b", re.IGNORECASE)
_DEBUT_STRUCTURE = re.compile(r"^\s*(?:(?:public|private|protected|shared)\s+)*Structure\b", re.IGNORECASE)
_FIN_STRUCTURE = re.compile(r"^\s*EndStructure\b", re.IGNORECASE)
_INCLUS_PAR_REPERTOIRE = {}


def _inclus_ailleurs(path):
    """Vrai si un autre source du repertoire du fichier (ou de --search-dir) l'inclut."""
    nom = os.path.basename(path).lower()
    for rep in [os.path.dirname(os.path.abspath(path))] + list(REPERTOIRES_RECHERCHE):
        if rep not in _INCLUS_PAR_REPERTOIRE:
            inclus = {}
            try:
                fichiers = os.listdir(rep)
            except OSError:
                fichiers = []
            for f in fichiers:
                if os.path.splitext(f)[1].lower() not in (".dhsp", ".dhsf", ".dhsi"):
                    continue
                for line in _lire(os.path.join(rep, f)) or []:
                    if is_comment_line(line) or line.lstrip().startswith(";"):
                        continue
                    m = _DECLARATION.match(line)
                    if m and m.group(1).lower() == "include":
                        inclus.setdefault(os.path.basename(m.group(2).strip()).lower(), set()).add(f.lower())
            _INCLUS_PAR_REPERTOIRE[rep] = inclus
        if _INCLUS_PAR_REPERTOIRE[rep].get(nom, set()) - {nom}:
            return True
    return False


def _declarations_module(lines):
    """[(genre, nom, autres noms, lignes, visibilite, ligne de declaration)] hors routines."""
    dans_routine = set()
    for bloc in parse_blocks(lines):
        fin = bloc.end_line if bloc.end_line is not None else len(lines)
        dans_routine.update(range(bloc.decl_line, fin + 1))
    decls, courante, dans_structure = [], None, False
    for i, brut in enumerate(lines, 1):
        if i in dans_routine:
            courante = None
            continue
        code = strip_comment(brut)
        if not code.strip():
            continue
        # Les membres d'une `Structure ... EndStructure` decrivent un type, pas une donnee du module.
        if _DEBUT_STRUCTURE.match(code):
            dans_structure, courante = True, None
            continue
        if dans_structure:
            dans_structure = not _FIN_STRUCTURE.match(code)
            continue
        visible = bool(_VISIBILITE.match(code))
        m = _DECL_HFILE.match(code)
        if m:
            decls.append(["HFile", m.group(3), [], [i], visible, brut])
            courante = None
            continue
        m = _DECLARATION_RECORD.match(code)
        if m:
            suite = re.match(r"\s+([A-Za-z_]\w*)", code[m.end():])
            decls.append(["Record", suite.group(1) if suite else m.group("mnemo"), [], [i], visible, brut])
            courante = None
            continue
        m = _DECL_VAR1.match(code)
        if m:
            courante = ["Variable", m.group(1), [], [i], visible, brut]
            decls.append(courante)
            continue
        m = _DECL_VARN.match(code)
        if m and courante is not None:
            courante[2].append(m.group(2))
            courante[3].append(i)
            continue
        courante = None
    return decls


def check_S17(path, lines, findings):
    """Declaration de portee module jamais citee (voir le commentaire ci-dessus)."""
    if not any(_ROUTINE_OU_MAIN.match(line) for line in lines) or _inclus_ailleurs(path):
        return
    candidates = [d for d in _declarations_module(lines)
                  if not d[4] and not (d[0] == "Variable" and _INITIALISEUR_APPEL.search(strip_comment(d[5])))]
    if not candidates:
        return
    inclus, introuvables = _inclus(path, lines)
    texte_inclus = []
    for chemin in inclus:
        texte_inclus += [strip_comment(line) for line in (_lire(chemin) or [])]
    propres = [strip_comment(line) for line in lines]
    orphelines = []
    for genre, nom, autres, numeros, _, _ in candidates:
        corpus = "\n".join(t for n, t in enumerate(propres, 1) if n not in numeros) + "\n" + "\n".join(texte_inclus)
        if not any(re.search(r"(?<![A-Za-z0-9_])" + re.escape(n) + r"(?![A-Za-z0-9_])", corpus, re.IGNORECASE)
                   for n in [nom] + autres):
            orphelines.append((genre, nom, numeros[0]))
    if orphelines and introuvables:
        noter_non_verifie("S17", orphelines[0][2], f"{len(orphelines)} declaration(s) jamais citee(s), mais un "
                          f"inclus est introuvable ({', '.join(sorted(set(introuvables)))}) : il peut s'en servir "
                          f"(option --search-dir)")
        return
    for genre, nom, i in orphelines:
        conseil = ("il ouvre quand meme son fichier au chargement et en controle la version : verifier avant de "
                   "le retirer" if genre == "HFile" else "a retirer s'il ne sert pas")
        findings.append({
            "rule": "S17", "severity": "info", "line": i,
            "message": f"{genre} {nom} : declare(e) sans Public, et jamais cite(e) dans le fichier ni dans ses "
                       f"inclus -- {conseil}",
            "context": lines[i - 1].rstrip()})


# E22 -- dans un masque de surcharge, `[diva]` appelle une routine publique d'un module declare
# seulement dans `[diva_base]` : les Module ne s'heritent pas du `[diva_base]`, il faut les redeclarer
# dans `[diva]` -- erreur de compilation. La routine se lit dans le source du module (<module>.dhsp,
# cherche comme un inclus) ; un nom precede d'un point (`Rec.Nom`) est un champ, pas une routine.
_PUBLIQUE = re.compile(r"^\s*(?:(?:shared|protected)\s+)*public\s+(?:(?:shared|protected)\s+)*"
                       r"(?:function|procedure)\s+(?:\S+\s+)?(\w+)\s*(?:\(|$)", re.IGNORECASE)
_PUBLIQUES = {}


def _publiques(module, depuis):
    """Noms (majuscules) des routines publiques du module, ou None si son source est introuvable."""
    cle = (module.lower(), os.path.dirname(os.path.abspath(depuis)).lower())
    if cle not in _PUBLIQUES:
        source = trouver_fichier(os.path.splitext(module)[0] + ".dhsp", depuis)
        lignes = _lire(source) if source else None
        _PUBLIQUES[cle] = None if lignes is None else {
            m.group(1).upper() for m in (_PUBLIQUE.match(strip_comment(line).rstrip()) for line in lignes) if m}
    return _PUBLIQUES[cle]


def check_E22(path, lines, findings):
    """Routine d'un module declare seulement dans [diva_base], appelee dans [diva]."""
    sections = _sections_diva(lines)
    diva = [line for _, line in sections["diva"]]
    base = [line for _, line in sections["diva_base"]]
    if not diva or not base:
        return
    mods_diva, definies, introuvables = declarations(path, diva)
    seuls = sorted(declarations(path, base)[0] - mods_diva)
    if not seuls:
        return
    resolus, inconnus = set(), []
    for module in mods_diva:
        publiques = _publiques(module, path)
        if publiques is None:
            inconnus.append(module)       # un Module de [diva] sans source : il peut fournir la routine
        resolus |= publiques or set()
    # Une variable ou une instance declaree dans [diva] (`[Public] 1 Nom ...`, `Record dico mnemo Nom`)
    # n'est pas une routine.
    variables = set()
    for l in diva:
        decl = strip_comment(l)
        m = re.match(r"^\s*(?:(?:public|protected|extern|shared)\s+)?\d+\s+([A-Za-z_]\w*)", decl, re.IGNORECASE)
        if m:
            variables.add(m.group(1).upper())
            continue
        m = _DECLARATION_RECORD.match(decl)
        if m:
            suite = re.match(r"\s+([A-Za-z_]\w*)", decl[m.end():])
            variables.add((suite.group(1) if suite else m.group("mnemo")).upper())
    appels, sans_source = {}, []
    for module in seuls:
        publiques = _publiques(module, path)
        if publiques is None:
            sans_source.append(module)
            continue
        for i, line in sections["diva"]:
            if is_comment_line(line) or line.lstrip().startswith(";"):
                continue
            code = _masque_chaines(strip_comment(line))
            if _DEFINITION.match(code.rstrip()) or _DECLARATION.match(line):
                continue
            for mot in re.finditer(r"\b([A-Za-z_]\w*)\b", code):
                nom = mot.group(1).upper()
                if code[:mot.start()].rstrip().endswith("."):
                    continue
                if re.match(r"\s*=(?![=<>])", code[mot.end():]) or nom in variables:
                    continue                  # une variable, ou un parametre nomme (`Nom = valeur`)
                if nom in publiques and nom not in definies and nom not in resolus and nom not in appels:
                    appels[nom] = (i, module, line)
    if appels and (introuvables or inconnus):
        manque = ", ".join(sorted(set(introuvables)) + ["source de " + m for m in inconnus])
        noter_non_verifie("E22", min(i for i, _, _ in appels.values()),
                          f"dans [diva], introuvable : {manque} -- il peut fournir les routines appelees "
                          f"(option --search-dir)")
        return
    for nom, (i, module, line) in sorted(appels.items(), key=lambda x: x[1][0]):
        findings.append({
            "rule": "E22", "severity": "error", "line": i,
            "message": f"{nom} est une routine du module {module}, declare seulement dans [diva_base] : les "
                       f"Module ne s'heritent pas -- le declarer aussi dans [diva] (erreur de compilation sinon)",
            "context": line.rstrip()})
    if sans_source and any(strip_comment(line).strip() and not _DECLARATION.match(line)
                           for _, line in sections["diva"]):
        noter_non_verifie("E22", sections["diva"][0][0],
                          f"module(s) declare(s) seulement dans [diva_base], source introuvable "
                          f"({', '.join(sans_source)}) : leurs routines ne sont pas connues (option --search-dir)")


# E23 -- un bouton de [toolbar] ou un choix de [menu] qui porte un traitement sans `wid_ressource` non vide.
# Le traitement se lit sur `wetype_trait` (`arret` ou `procedure` -- page « Boutons » : generation de
# caracteres, point d'arret ou point de traitement), sur `warret` ou sur `wtrait_chaine` ; la seule presence
# de `wtrait_diva` ne compte pas (c'est `wetype_trait` qui choisit). La documentation impose que le bouton soit
# identifie : page « Boutons » (l'Identifiant, unique dans la barre d'outils ou le menu), page
# « XmeToolbarAddButton » (« En final, le bouton doit etre obligatoirement identifie : si ce parametre est
# absent, il faut que le parametre <Bouton> soit present et que la zone Identifiant du cadre Ressources soit
# renseignee dans la feuille de styles ») -- l'identifiant peut donc venir de la feuille de styles, que le
# linter ne lit pas. Warning, pas error : un bouton sans `wid_ressource` ni `wnom` compile et le masque s'ouvre
# (essai) (#832). Un `[param_bouton]` hors toolbar et menu (`[bouton_graphique]` d'une page) n'est pas vise. Lecture par
# INDENTATION -- les sections d'un masque s'emboitent par l'indentation. Les
# blocs [diva] / [diva_base] sont sautes (du code). Mesure : 0 constat sur les 2 438 .dhsf du standard X.13.
_SECTION_MASQUE = re.compile(r"^(\s*)\[([^\]/]+)\]\s*$")
_ATTRIBUT_MASQUE = re.compile(r"^(\s*)([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")


def _boutons_masque(lines):
    """Les [param_bouton] d'un masque, hors code : dicts (ligne, ctx 'toolbar' / 'menu' / 'autre', attrs)."""
    pile, res, courant, dans_code = [], [], None, False
    for no, brut in enumerate(lines, 1):
        s = _SECTION_DIVA.match(brut)
        if s:
            dans_code = not s.group(1).startswith("/")
            courant = None
            continue
        if dans_code:
            continue
        m = _SECTION_MASQUE.match(brut)
        if m:
            ind = len(m.group(1).expandtabs(1))
            nom = m.group(2).strip().lower()
            while pile and pile[-1][0] >= ind:
                pile.pop()
            pile.append((ind, nom))
            if nom == "param_bouton":
                noms = [n for _, n in pile]
                ctx = "toolbar" if "toolbar" in noms else ("menu" if "menu" in noms else "autre")
                courant = {"ligne": no, "ctx": ctx, "attrs": {}, "ind": ind}
                res.append(courant)
            else:
                courant = None
            continue
        a = _ATTRIBUT_MASQUE.match(brut)
        if a and courant is not None:
            if len(a.group(1).expandtabs(1)) > courant["ind"]:
                courant["attrs"].setdefault(a.group(2).lower(), a.group(3))
            else:
                courant = None
    return res


def check_E23(lines, findings):
    """Bouton de toolbar ou choix de menu a traitement sans wid_ressource (voir le commentaire ci-dessus)."""
    for b in _boutons_masque(lines):
        attrs = b["attrs"]
        type_trait = attrs.get("wetype_trait", "").strip().strip('"').strip().lower()
        a_traitement = type_trait in ("arret", "procedure") or "warret" in attrs or "wtrait_chaine" in attrs
        if b["ctx"] not in ("toolbar", "menu") or not a_traitement:
            continue
        if attrs.get("wid_ressource", "").strip().strip('"').strip():
            continue
        findings.append({
            "rule": "E23", "severity": "warning", "line": b["ligne"],
            "message": "Bouton de toolbar/menu a traitement sans wid_ressource : la documentation impose un "
                       "identifiant (pages « Boutons », « XmeToolbarAddButton ») -- renseigner wid_ressource",
            "context": lines[b["ligne"] - 1].rstrip()})


# ---------------------------------------------------------------------------
# Dispatch par type de fichier
# ---------------------------------------------------------------------------

def lint_dhsp(path, data, lines, raw_bytes, findings, active_rules):
    """Lint d'un fichier .dhsp."""
    rule_map = {
        "S01": lambda: check_S01(lines, findings),
        "S02": lambda: check_S02(lines, findings),
        "S04": lambda: check_S04(lines, findings),
        "S10": lambda: check_S10(lines, findings),
        "S11": lambda: check_S11(lines, findings),
        "S12": lambda: check_S12(lines, findings),
        "L01": lambda: check_L01(lines, findings),
        "L02": lambda: check_L02(lines, findings),
        "L03": lambda: check_L03(lines, findings),
        "L04": lambda: check_L04(lines, findings),
        "Z03": lambda: check_Z03(lines, findings),
        "Z08": lambda: check_Z08(path, lines, findings),
        "Z12": lambda: check_Z12(lines, findings),
        "Z15": lambda: check_Z15(path, lines, findings),
        "M01": lambda: check_M01(lines, findings),
        "M02": lambda: check_M02(lines, findings),
        "M03": lambda: check_M03(lines, findings),
        "M04": lambda: check_M04(lines, findings),
        "M05": lambda: check_M05(lines, findings),
        "F02": lambda: check_F02(lines, findings, path),
        "F03": lambda: check_F03(lines, findings),
        "F04": lambda: check_F04(lines, findings),
        "CI01": lambda: check_CI01(path, lines, findings),
        "CI02": lambda: check_CI02(path, lines, findings),
        "CI03": lambda: check_CI03(lines, findings),
        "CI04": lambda: check_CI04(path, lines, findings),
        "CI10": lambda: check_CI10(lines, findings),
        "CI11": lambda: check_CI11(lines, findings),
        "S13": lambda: check_S13(path, lines, findings),
        "S14": lambda: check_S14(path, lines, findings),
        "S15": lambda: check_S15(path, lines, findings),
        "S16": lambda: check_S16(lines, findings),
        "S17": lambda: check_S17(path, lines, findings),   # hors defaut (--rules S17)
        "S18": lambda: check_S18(lines, findings),
        "S19": lambda: check_S19(lines, findings),
        "R09": lambda: check_R09(path, lines, findings),
        "R10": lambda: check_R10(path, lines, findings),
        "R12": lambda: check_R12(lines, findings),
        "R15": lambda: check_R15(lines, findings),
    }
    for rule_id, fn in rule_map.items():
        if regle_active(rule_id, active_rules):
            fn()


def lint_dhsq(path, data, lines, raw_bytes, findings, active_rules):
    """Lint d'un fichier .dhsq."""
    rule_map = {
        "S07": lambda: check_S07(lines, findings),
        "R08": lambda: check_R08(lines, findings),
        "R01": lambda: check_R01(path, data, findings),
        "R02": lambda: check_R02(data, findings),
        "R03": lambda: check_R03(lines, findings),
        "R04": lambda: check_R04(path, findings),
        "R05": lambda: check_R05(data, findings),
        "R11": lambda: check_R11(path, data, findings),
        "R13": lambda: check_R13(path, data, findings),
        "R14": lambda: check_R14(data, findings),
        "CI01": lambda: check_CI01(path, lines, findings),
        "CI05": lambda: check_CI05(data, findings),
        "CI06": lambda: check_CI06(data, findings),
        "CI08": lambda: check_CI08(path, lines, findings),
        "CI09": lambda: check_CI09(data, findings),
    }
    for rule_id, fn in rule_map.items():
        if regle_active(rule_id, active_rules):
            fn()


def lint_dhsd(path, data, lines, raw_bytes, findings, active_rules):
    """Lint d'un fichier .dhsd."""
    rule_map = {
        "D05": lambda: check_D05(raw_bytes, findings),
        "D06": lambda: check_D06(raw_bytes, findings),
        "D07": lambda: check_D07(data, findings),
        "D08": lambda: check_D08(data, findings),
        "D09": lambda: check_D09(data, findings),
        "D04": lambda: check_D04(lines, findings),
        "D10": lambda: check_D10(path, lines, findings),
        "D11": lambda: check_D11(path, lines, findings),
        "D12": lambda: check_D12(lines, findings),
        "D13": lambda: check_D13(path, lines, findings),
        "D14": lambda: check_D14(lines, findings),
        "Z14": lambda: check_Z14(lines, findings),
    }
    for rule_id, fn in rule_map.items():
        if regle_active(rule_id, active_rules):
            fn()


def lint_dhsf(path, data, lines, raw_bytes, findings, active_rules):
    """Lint d'un fichier .dhsf."""
    rule_map = {
        "S06": lambda: check_S06(lines, findings),
        "S12": lambda: check_S12(lines, findings),
        "E01": lambda: check_E01(lines, findings),
        "E08": lambda: check_E08(data, findings),
        "E09": lambda: check_E09(lines, findings),
        "E10": lambda: check_E10(raw_bytes, findings),
        "E12": lambda: check_E12(lines, findings),
        "E13": lambda: check_E13(data, lines, findings),
        "E14": lambda: check_E14(lines, findings),
        "E15": lambda: check_E15(data, lines, findings),
        "E16": lambda: check_E16(data, lines, findings),
        "E17": lambda: check_E17(data, lines, findings),
        "E18": lambda: check_E18(data, lines, findings),
        "E19": lambda: check_E19(data, lines, findings),
        "E20": lambda: check_E20(data, lines, findings),
        "E21": lambda: check_E21(data, lines, findings),
        "E23": lambda: check_E23(lines, findings),
        "Z16": lambda: check_Z16(lines, findings),
        "CI01": lambda: check_CI01(path, lines, findings),   # hors defaut (--rules CI01)
        "CI03": lambda: check_CI03(lines, findings, dhsf=True),   # bloc [diva] seulement
        "S15": lambda: check_S15(path, lines, findings, dhsf=True),   # bloc [diva] seulement
        "S16": lambda: check_S16(lines, findings, dhsf=True),   # bloc [diva] seulement
        "S18": lambda: check_S18(lines, findings, dhsf=True),   # bloc [diva] seulement
        "S19": lambda: check_S19(lines, findings, dhsf=True),   # bloc [diva] seulement
        "E22": lambda: check_E22(path, lines, findings),
        "R09": lambda: check_R09(path, lines, findings),   # [diva] et [enregistrements]
        "R10": lambda: check_R10(path, lines, findings),
    }
    for rule_id, fn in rule_map.items():
        if regle_active(rule_id, active_rules):
            fn()


def lint_dhpt(path, data, lines, raw_bytes, findings, active_rules):
    """Lint d'un fichier .dhpt."""
    rule_map = {
        "P01": lambda: check_P01(raw_bytes, findings),
        "P02": lambda: check_P02(raw_bytes, findings),
        "P05": lambda: check_P05(lines, findings),
        "P13": lambda: check_P13(lines, findings),
        "P14": lambda: check_P14(lines, findings),
        "P15": lambda: check_P15(lines, findings),
    }
    for rule_id, fn in rule_map.items():
        if regle_active(rule_id, active_rules):
            fn()


def lint_dhps(path, data, lines, raw_bytes, findings, active_rules):
    """Lint d'un fichier .dhps."""
    rule_map = {
        "P01": lambda: check_P01(raw_bytes, findings),
        "P02": lambda: check_P02(raw_bytes, findings),
        "P04": lambda: check_P04(lines, findings),
        "P06": lambda: check_P06(lines, findings),
        "P07": lambda: check_P07(lines, findings),
        "P09": lambda: check_P09(lines, findings),
        "P12": lambda: check_P12(data, findings),
    }
    for rule_id, fn in rule_map.items():
        if regle_active(rule_id, active_rules):
            fn()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def lint_dhsi(path, data, lines, raw_bytes, findings, active_rules):
    """Lint d'un fichier .dhsi (masque d'impression)."""
    rule_map = {
        "CI01": lambda: check_CI01(path, lines, findings),   # hors defaut (--rules CI01)
        "E22": lambda: check_E22(path, lines, findings),
        "R09": lambda: check_R09(path, lines, findings),   # [diva] et [enregistrements]
        "R10": lambda: check_R10(path, lines, findings),
    }
    for rule_id, fn in rule_map.items():
        if regle_active(rule_id, active_rules):
            fn()


def lint_dhse(path, data, lines, raw_bytes, findings, active_rules):
    """Lint d'un fichier .dhse (ecran)."""
    rule_map = {
        "CI01": lambda: check_CI01(path, lines, findings),
    }
    for rule_id, fn in rule_map.items():
        if regle_active(rule_id, active_rules):
            fn()


def lint_sql(path, data, lines, raw_bytes, findings, active_rules):
    """Lint d'un fichier .sql."""
    rule_map = {
        "CI07": lambda: check_CI07(lines, findings),
    }
    for rule_id, fn in rule_map.items():
        if regle_active(rule_id, active_rules):
            fn()


DISPATCHERS = {
    ".dhsp": lint_dhsp,
    ".dhsq": lint_dhsq,
    ".dhsd": lint_dhsd,
    ".dhsf": lint_dhsf,
    ".dhpt": lint_dhpt,
    ".dhps": lint_dhps,
    ".dhsi": lint_dhsi,
    ".dhse": lint_dhse,
    ".sql": lint_sql,
}


def nom_d_origine(filepath):
    """Nom sous lequel linter `filepath` : le sien si son extension est traitee ; pour une
    sauvegarde ou une copie de travail, le nom d'origine -- jusqu'a la derniere extension
    traitee du nom, suivie d'au moins un suffixe (`ecran.dhsp.devkit.bak` -> `ecran.dhsp`).
    None si le nom n'en porte aucune.

    Le NOM compte, pas seulement le type : des regles le lisent (S14, R04, D11, Z15, CI01,
    CI02, CI04, S17). Sous le nom de la sauvegarde, S14 disparaissait du rapport « avant »,
    et R04 apparaissait sur chaque .dhsq du standard (mesure : 267 sur 267)."""
    dossier, nom = os.path.split(filepath)
    morceaux = nom.split(".")
    # k > 0 et un radical qui n'est pas fait que de points : `.dhsp` ou `..dhsp` seul n'est pas
    # un fichier .dhsp, il reste refuse comme extension non supportee.
    for k in range(len(morceaux) - 1, 0, -1):
        if "." + morceaux[k].lower() in DISPATCHERS and any(morceaux[:k]):
            return os.path.join(dossier, ".".join(morceaux[:k + 1]))
    return None


# Seuil --fail-on : les severites qui font sortir en 1.
SEUILS = {"error": {"error"}, "warning": {"error", "warning"}, "info": {"error", "warning", "info"}}
RANG_SEVERITE = {"error": 0, "warning": 1, "info": 2}


# ---------------------------------------------------------------------------
# Compagnons de surcharge, et constats herites du standard
# ---------------------------------------------------------------------------

# Le compagnon d'un masque surcharge `<standard>u.dhsf` est `<standard>_base.dhsf` (ou `.dhsi`) :
# la copie du masque standard sur lequel la surcharge a ete construite, gardee pour la migration
# de version. Reconnu au NOM seul, en suffixe exact : son contenu ne le distingue pas d'un masque
# du standard (2 438 masques livres, tous avec un `[diva_base]` vide), et une sous-chaine `_base`
# attraperait 13 sous-projets ordinaires du standard (`gt_base ... .dhps`).
SUFFIXE_COMPAGNON = "_base"
EXTENSIONS_COMPAGNON = (".dhsf", ".dhsi")
# L'existence et la coherence des couples (surcharge, compagnon) se controlent ailleurs.
CONTROLE_DES_COUPLES = "manipulating-dhsf-screens/scripts/check_compagnons_surcharge.py"
_SURCHARGE_OUI = re.compile(r"^\s*surcharge\s*=\s*oui\s*$", re.IGNORECASE)
# Seules les regles de MISE EN PAGE s'heritent (decision : un defaut de mise en page herite du
# standard n'est pas signale). Une regle qui lit le code -- `[diva]`, qui dans une surcharge est le
# code du PARTENAIRE, celui du standard etant passe en `[diva_base]` -- ou le fichier entier
# (encodage, longueur de ligne, taille du `[diva]`) n'herite jamais : son constat est le sien.
REGLES_HERITABLES = {"E01", "E09", "E14", "E15", "E16", "E17", "E18", "E19", "E20", "E21", "Z16"}
# Un message qui cite un numero de ligne (« deja vu ligne 12 » pour E09, « L430 (X=11) » pour E18) :
# la surcharge decale les lignes du standard, le numero ne compte pas.
_NUMERO_DE_LIGNE = re.compile(r"(?i:\blignes?\s+\d+)|\bL\d+\b")


def est_compagnon_surcharge(chemin):
    """`<nom>_base.dhsf` ou `<nom>_base.dhsi`, casse ignoree."""
    tige, ext = os.path.splitext(os.path.basename(chemin))
    return (ext.lower() in EXTENSIONS_COMPAGNON and tige.lower().endswith(SUFFIXE_COMPAGNON)
            and len(tige) > len(SUFFIXE_COMPAGNON))


def _se_declare_surcharge(lines):
    """`surcharge=oui` dans la section [masque]."""
    dans_masque = False
    for line in lines:
        s = line.strip()
        if s.startswith("["):
            dans_masque = s.lower() == "[masque]"
        elif dans_masque and _SURCHARGE_OUI.match(s):
            return True
    return False


def compagnon_de(chemin, lines):
    """(compagnon, est_surcharge) d'un masque. Le compagnon de `<x>u.dhsf` est `<x>_base.dhsf`,
    dans le meme repertoire ; une surcharge se reconnait a lui ou a `surcharge=oui`."""
    rep, nom = os.path.split(os.path.abspath(chemin))
    tige, ext = os.path.splitext(nom)
    if ext.lower() not in EXTENSIONS_COMPAGNON or est_compagnon_surcharge(nom):
        return None, False
    compagnon = None
    if len(tige) > 1 and tige.lower().endswith("u"):
        if rep not in _CONTENUS_REPERTOIRES:
            try:
                _CONTENUS_REPERTOIRES[rep] = {f.lower(): f for f in os.listdir(rep)}
            except OSError:
                _CONTENUS_REPERTOIRES[rep] = {}
        trouve = _CONTENUS_REPERTOIRES[rep].get((tige[:-1] + SUFFIXE_COMPAGNON + ext).lower())
        if trouve:
            compagnon = os.path.join(rep, trouve)
    return compagnon, compagnon is not None or _se_declare_surcharge(lines)


def _cle_heritage(f):
    """Un constat de la surcharge est herite s'il existe A L'IDENTIQUE dans le compagnon : meme
    regle, meme severite, meme message, meme ligne de source -- pas le meme numero de ligne."""
    return (f["rule"], f["severity"], _NUMERO_DE_LIGNE.sub("#", f["message"]),
            (f.get("context") or "").strip())


# ---------------------------------------------------------------------------
# Un fichier : le meme traitement en mode fichier et en audit de repertoire
# ---------------------------------------------------------------------------

def _analyser(chemin_lu, ext, raw_bytes, active_rules):
    """Constats bruts d'un fichier, ce qu'il n'a pas pu trancher, et ses lignes."""
    del NON_VERIFIE[:]
    data = raw_bytes.decode("iso-8859-1")
    lines = _lignes(data)
    findings = []
    DISPATCHERS[ext](chemin_lu, data, lines, raw_bytes, findings, active_rules)
    return findings, list(NON_VERIFIE), lines


def lint_fichier(chemin, chemin_lu, ext, raw_bytes, active_rules, severity):
    """Analyse un fichier deja lu, sous le nom `chemin_lu`. Rend (resultat, constats rapportes).

    `NON_VERIFIE` est remis a zero par fichier : en audit, ce qu'un fichier n'a pas pu trancher
    n'est pas attribue au suivant. Les caches de module (contenus de repertoire, dictionnaires,
    signatures) sont indexes par chemin et restent valables d'un fichier a l'autre.
    Sur un masque de surcharge, les constats herites du standard -- presents a l'identique dans
    son compagnon -- sont retires du rapport et comptes a part."""
    findings, non_verifie, lines = _analyser(chemin_lu, ext, raw_bytes, active_rules)
    if severity != "all":
        findings = [f for f in findings if f["severity"] == severity]
    findings.sort(key=lambda f: (f["line"], f["rule"]))

    heritage = None
    compagnon, surcharge = compagnon_de(chemin_lu, lines)
    if compagnon:
        try:
            with open(compagnon, "rb") as f:
                raw_compagnon = f.read()
            du_standard, _, _ = _analyser(compagnon, ext, raw_compagnon, active_rules)
        except Exception as e:      # illisible, ou une regle qui plante sur le compagnon
            heritage = {"compagnon": compagnon, "nombre": 0, "constats": [],
                        "raison": "compagnon non analysable (%s : %s) : constats herites non "
                                  "qualifies, tous rapportes" % (type(e).__name__, e)}
        else:
            disponibles = Counter(_cle_heritage(f) for f in du_standard)
            rapportes, herites = [], []
            for f in findings:
                cle = _cle_heritage(f)
                if f["rule"] in REGLES_HERITABLES and disponibles[cle] > 0:
                    disponibles[cle] -= 1
                    herites.append(f)
                else:
                    rapportes.append(f)
            findings = rapportes
            heritage = {"compagnon": compagnon, "nombre": len(herites), "constats": herites}
    elif surcharge:
        heritage = {"compagnon": None, "nombre": 0, "constats": [],
                    "raison": "compagnon absent : constats herites du standard non qualifies, tous "
                              "rapportes (couple a controler avec %s)" % CONTROLE_DES_COUPLES}

    errors = [f for f in findings if f["severity"] == "error"]
    warnings = [f for f in findings if f["severity"] == "warning"]
    infos = [f for f in findings if f["severity"] == "info"]
    result = {
        "file": chemin,
        "type": ext,
        "errors": errors,
        "warnings": warnings,
        "infos": infos,
        "summary": {
            "total": len(findings),
            "errors": len(errors),
            "warnings": len(warnings),
            "infos": len(infos),
        },
        # Ce qu'une regle n'a pas pu trancher (fichier inclus ou dictionnaire introuvable...) :
        # ni constat, ni silence. Sans effet sur le code de sortie.
        "non_verifie": sorted(non_verifie, key=lambda n: (n["line"], n["rule"])),
    }
    if heritage is not None:
        result["herites_du_standard"] = heritage
    return result, findings


def _code_sortie(findings, fail_on):
    """1 si un constat RAPPORTE atteint le seuil --fail-on, 0 sinon."""
    return 1 if any(f["severity"] in SEUILS[fail_on] for f in findings) else 0


def _afficher_fichier_texte(result, findings):
    """Format texte d'un fichier."""
    print(f"{'=' * 60}")
    print(f"Fichier : {result['file']}")
    print(f"Type    : {result['type']}")
    print(f"{'=' * 60}")
    if not findings:
        print("Aucun constat.")
    else:
        for f in findings:
            sev = f["severity"].upper()
            line_info = f"L{f['line']}" if f["line"] > 0 else "---"
            print(f"[{sev:7s}] {f['rule']} {line_info}: {f['message']}")
            if f["context"]:
                print(f"          | {f['context']}")
    for n in result["non_verifie"]:
        line_info = f"L{n['line']}" if n["line"] > 0 else "---"
        print(f"[NON VERIFIE] {n['rule']} {line_info}: {n['raison']}")
    h = result.get("herites_du_standard")
    if h:
        if h["compagnon"] and "raison" not in h:
            print(f"Herites du standard (compagnon {os.path.basename(h['compagnon'])}) : "
                  f"{h['nombre']} constat(s), non rapporte(s)")
        else:
            print(f"Herites du standard : {h['raison']}")
    print(f"{'-' * 60}")
    print(f"Total: {len(findings)} ({len(result['errors'])} erreurs, {len(result['warnings'])} "
          f"warnings, {len(result['infos'])} infos) -- a verifier, la compilation fait foi")


# ---------------------------------------------------------------------------
# Audit d'un repertoire
# ---------------------------------------------------------------------------

# Sous-repertoire ou Xwin sauvegarde la surcharge et son masque de base avant une mise a niveau,
# suffixes d'un indice (documentation Xwin, « Mise a niveau des projets de surcharge ») : des
# copies, que l'audit compterait deux fois.
REPERTOIRE_SAUVEGARDES_XWIN = "_back"
TOP_FICHIERS = 10
_EST_JONCTION = getattr(os.path, "isjunction", lambda p: False)


def _lister_repertoire(racine, recursif, extensions, motifs, include_base):
    """Repartit ce qui est sous `racine`. Tout fichier vu est analyse, ou range avec sa raison --
    jamais ecarte en silence ; un sous-repertoire non parcouru est compte avec la sienne, un
    repertoire illisible est en echec. Un lien ou une jonction n'est pas suivi : il menerait hors
    de l'arborescence auditee, ou bouclerait sur elle.
    Rend (a analyser, ignores, compagnons non analyses, repertoires non parcourus, illisibles)."""
    a_analyser, ignores, compagnons, non_parcourus, illisibles = [], [], [], [], []

    def illisible(e):
        illisibles.append({"file": e.filename, "raison": "repertoire illisible : %s" % e})

    for rep, sous, fichiers in os.walk(racine, onerror=illisible):
        garder = []
        for s in sorted(sous, key=str.lower):
            chemin_s = os.path.join(rep, s)
            if not recursif:
                raison = "sans --recursive"
            elif os.path.islink(chemin_s) or _EST_JONCTION(chemin_s):
                raison = "lien ou jonction (non suivi)"
            elif s.startswith("."):
                raison = "repertoire d'outil (nom commencant par un point)"
            elif s.lower() == REPERTOIRE_SAUVEGARDES_XWIN:
                raison = "sauvegardes Xwin d'une mise a niveau (_back)"
            else:
                garder.append(s)
                continue
            non_parcourus.append({"dir": os.path.join(rep, s), "raison": raison})
        sous[:] = garder
        for nom in sorted(fichiers, key=str.lower):
            chemin = os.path.join(rep, nom)
            ext = os.path.splitext(nom)[1].lower()
            motif = next((m for m in motifs if fnmatch.fnmatchcase(nom.lower(), m)), None)
            if nom.startswith("."):
                raison = "nom commencant par un point"
            elif ext not in DISPATCHERS:
                # Une sauvegarde (`x.dhsp.devkit.bak`) se linte en la nommant, pas en audit :
                # ramassee, chaque source serait compte deux fois.
                raison = ("sauvegarde ou copie de travail" if nom_d_origine(chemin)
                          else "extension non supportee")
            elif ext not in extensions:
                raison = "hors --extensions"
            elif est_compagnon_surcharge(nom) and not include_base:
                compagnons.append(chemin)
                continue
            elif motif:
                raison = "exclu par --exclude-pattern (%s)" % motif
            else:
                a_analyser.append((chemin, ext))
                continue
            ignores.append({"file": chemin, "raison": raison})
    return a_analyser, ignores, compagnons, non_parcourus, illisibles


def _synthese(resultats, ignores, compagnons, non_parcourus, echecs):
    """Ce que dit un audit, sans score ni taux de « conformite »."""
    par_regle = {}
    for r in resultats:
        for f in r["errors"] + r["warnings"] + r["infos"]:
            cle = (f["rule"], f["severity"])
            if cle not in par_regle:
                par_regle[cle] = {"rule": f["rule"], "severity": f["severity"],
                                  "desc": RULES.get(f["rule"], {}).get("desc", ""),
                                  "count": 0, "files": set(),
                                  "example": {"file": r["file"], "line": f["line"],
                                              "message": f["message"]}}
            par_regle[cle]["count"] += 1
            par_regle[cle]["files"].add(r["file"])
    by_rule = [dict(e, files=len(e["files"])) for e in sorted(
        par_regle.values(), key=lambda e: (RANG_SEVERITE[e["severity"]], -e["count"], e["rule"]))]
    charges = sorted((r for r in resultats if r["summary"]["total"]),
                     key=lambda r: (-r["summary"]["errors"], -r["summary"]["warnings"],
                                    -r["summary"]["infos"], r["file"].lower()))
    top_files = [dict({"file": r["file"]}, **r["summary"], non_verifie=len(r["non_verifie"]))
                 for r in charges[:TOP_FICHIERS]]
    reste = charges[TOP_FICHIERS:]
    sans_constat = [r for r in resultats if not r["summary"]["total"]]
    surcharges = [r["herites_du_standard"] for r in resultats if "herites_du_standard" in r]
    summary = {
        "files_analysed": len(resultats),
        "files_with_findings": len(charges),
        "files_without_findings": len(sans_constat),
        "files_without_findings_but_not_verified": sum(1 for r in sans_constat if r["non_verifie"]),
        "files_ignored": len(ignores),
        "ignored_by_reason": dict(sorted(Counter(i["raison"] for i in ignores).items())),
        "companions_not_analysed": len(compagnons),
        "directories_not_walked": len(non_parcourus),
        "files_failed": len(echecs),
        "top_files_rest": {"files": len(reste),
                           "findings": sum(r["summary"]["total"] for r in reste)},
        "inherited_from_standard": {
            "overrides": len(surcharges),
            "overrides_without_companion": sum(1 for h in surcharges if not h["compagnon"]),
            "findings_not_reported": sum(h["nombre"] for h in surcharges),
        },
    }
    for k in ("total", "errors", "warnings", "infos"):
        summary[k] = sum(r["summary"][k] for r in resultats)
    summary["non_verifie"] = sum(len(r["non_verifie"]) for r in resultats)
    summary["non_verifie_by_rule"] = dict(sorted(Counter(
        n["rule"] for r in resultats for n in r["non_verifie"]).items()))
    return summary, by_rule, top_files


def _perimetre(racine, args, active_rules, extensions, motifs):
    """Ce dont depend le resultat : un audit qui ne le dit pas ne se compare pas au suivant."""
    return {
        "path": racine,
        "recursive": bool(args.recursive),
        "rules": sorted(active_rules) if active_rules is not None else "defaut",
        "rules_not_run": (sorted(REGLES_HORS_DEFAUT) if active_rules is None
                          else sorted(set(RULES) - active_rules)),
        "severity": args.severity,
        "fail_on": args.fail_on,
        "search_dir": list(REPERTOIRES_RECHERCHE),
        "extensions": sorted(extensions),
        "exclude_pattern": motifs,
        "include_base": bool(args.include_base),
    }


def _afficher_synthese(perimetre, summary, by_rule, top_files, ignores, compagnons,
                       non_parcourus, echecs):
    """Format summary : la synthese d'un audit. Un constat est un point a verifier."""
    racine = perimetre["path"]

    def rel(p):
        return os.path.relpath(p, racine) if os.path.isdir(racine) else os.path.basename(p)

    print(f"{'=' * 60}")
    print(f"Audit   : {racine}{'  (recursif)' if perimetre['recursive'] else ''}")
    if perimetre["rules"] == "defaut":
        print(f"Regles  : jeu par defaut ; hors defaut, non executees : "
              f"{', '.join(perimetre['rules_not_run'])} (--rules pour les jouer)")
    else:
        print(f"Regles  : --rules {', '.join(perimetre['rules'])} seulement")
    print(f"Rapport : severite {perimetre['severity']} ; echec a partir de --fail-on "
          f"{perimetre['fail_on']}")
    print(f"Inclus et dictionnaires cherches : repertoire de chaque fichier"
          + (f", puis {', '.join(perimetre['search_dir'])}" if perimetre["search_dir"] else
             " seulement (sans --search-dir : le resultat en depend)"))
    print(f"{'=' * 60}")
    print(f"Fichiers : {summary['files_analysed']} analyse(s), {summary['files_ignored']} "
          f"ignore(s), {summary['companions_not_analysed']} compagnon(s) de surcharge non "
          f"analyse(s), {summary['files_failed']} en echec")
    for raison, n in summary["ignored_by_reason"].items():
        print(f"  ignores -- {raison} : {n}")
    if compagnons:
        print(f"  compagnons <masque>_base : copies du standard, rien a y corriger "
              f"(--include-base pour les analyser) ; pour une migration, la presence et la "
              f"coherence des compagnons .dhsf se controlent avec {CONTROLE_DES_COUPLES} "
              f"(les .dhsi y sont listes, sans etre examines)")
    for raison, n in sorted(Counter(d["raison"] for d in non_parcourus).items()):
        print(f"  repertoires non parcourus -- {raison} : {n}")
    for e in echecs:
        print(f"  EN ECHEC : {rel(e['file'])} -- {e['raison']}")
    print(f"Constats a verifier (la compilation fait foi) : {summary['total']} -- "
          f"{summary['errors']} erreur(s), {summary['warnings']} avertissement(s), "
          f"{summary['infos']} info(s)")
    h = summary["inherited_from_standard"]
    if h["overrides"]:
        print(f"  herites du standard, non rapportes : {h['findings_not_reported']} dans "
              f"{h['overrides']} surcharge(s)"
              + (f" ; {h['overrides_without_companion']} surcharge(s) sans compagnon, non "
                 f"qualifiee(s)" if h["overrides_without_companion"] else ""))
    print(f"Fichiers sans constat : {summary['files_without_findings']}, dont "
          f"{summary['files_without_findings_but_not_verified']} avec des points non verifies")
    if summary["non_verifie"]:
        print(f"Points non verifies : {summary['non_verifie']} -- "
              + ", ".join(f"{r} {n}" for r, n in summary["non_verifie_by_rule"].items()))
    if by_rule:
        print("Regles, par severite :")
        for e in by_rule:
            ex = e["example"]
            print(f"  [{e['severity']:7s}] {e['rule']:5s} {e['count']:6d} constat(s) dans "
                  f"{e['files']} fichier(s) -- {e['desc']}")
            print(f"            ex. {rel(ex['file'])}:L{ex['line']} {ex['message']}")
    if top_files:
        print("Fichiers les plus charges (erreurs, puis avertissements, puis infos) :")
        for t in top_files:
            print(f"  {t['errors']:4d} E {t['warnings']:4d} W {t['infos']:4d} I"
                  f"{'  ' + str(t['non_verifie']) + ' non verifie(s)' if t['non_verifie'] else ''}"
                  f"  {rel(t['file'])}")
        reste = summary["top_files_rest"]
        if reste["files"]:
            print(f"  ... et {reste['files']} autre(s) fichier(s) avec {reste['findings']} "
                  f"constat(s)")


def _auditer_repertoire(racine, args, active_rules):
    """Audit d'un repertoire. Rend le code de sortie."""
    if args.extensions:
        extensions = {"." + e.strip().lstrip(".").lower() for e in args.extensions.split(",")
                      if e.strip()}
        inconnues = extensions - set(DISPATCHERS)
        if inconnues or not extensions:
            print(f"Erreur : extension non supportee dans --extensions : "
                  f"{', '.join(sorted(inconnues)) or args.extensions}", file=sys.stderr)
            print(f"Extensions supportees : {', '.join(sorted(DISPATCHERS.keys()))}",
                  file=sys.stderr)
            return 2
    else:
        extensions = set(DISPATCHERS)
    motifs = [m.strip().lower() for m in (args.exclude_pattern or "").split(",") if m.strip()]
    a_analyser, ignores, compagnons, non_parcourus, illisibles = _lister_repertoire(
        racine, args.recursive, extensions, motifs, args.include_base)
    print(f"Analyse de {len(a_analyser)} fichier(s) sous {racine}"
          f"{' (recursif)' if args.recursive else ''}...", file=sys.stderr)

    REGLES_JOUEES.clear()
    resultats, constats, echecs = [], [], list(illisibles)
    for chemin, ext in a_analyser:
        try:
            with open(chemin, "rb") as f:
                raw_bytes = f.read()
        except OSError as e:
            echecs.append({"file": chemin, "raison": "illisible : %s" % e})
            continue
        # Un fichier qui fait planter une regle est liste, et l'audit continue.
        try:
            result, findings = lint_fichier(chemin, chemin, ext, raw_bytes, active_rules,
                                            args.severity)
        except Exception as e:
            lieu = traceback.extract_tb(e.__traceback__)[-1]
            echecs.append({"file": chemin, "raison": "erreur interne du linter : %s : %s (%s:%d, %s)"
                           % (type(e).__name__, e, os.path.basename(lieu.filename),
                              lieu.lineno, lieu.name)})
            continue
        resultats.append(result)
        constats.append(findings)

    if not resultats and not echecs:
        print(f"Erreur : aucun fichier analysable sous {racine} ({len(ignores)} ignore(s), "
              f"{len(compagnons)} compagnon(s) de surcharge non analyse(s)) : rien n'a ete "
              f"verifie.", file=sys.stderr)
        return 2

    perimetre = _perimetre(racine, args, active_rules, extensions, motifs)
    summary, by_rule, top_files = _synthese(resultats, ignores, compagnons, non_parcourus, echecs)
    if args.format == "json":
        json.dump({"perimetre": perimetre, "summary": summary, "by_rule": by_rule,
                   "top_files": top_files, "ignored": ignores,
                   "companions_not_analysed": compagnons, "directories_not_walked": non_parcourus,
                   "failed": echecs, "files": resultats},
                  sys.stdout, indent=2, ensure_ascii=False)
        print()
    else:
        if args.format == "text":
            for result, findings in zip(resultats, constats):
                if findings or result["non_verifie"] or result.get("herites_du_standard"):
                    _afficher_fichier_texte(result, findings)
        _afficher_synthese(perimetre, summary, by_rule, top_files, ignores, compagnons,
                           non_parcourus, echecs)

    # Code de sortie : la regle du mode fichier, appliquee a l'ensemble. Un constat au seuil
    # tranche (1) ; sinon, un fichier en echec ou des --rules qui n'ont rien joue empechent de
    # dire « rien au seuil » (2).
    if any(_code_sortie(findings, args.fail_on) for findings in constats):
        if echecs:
            print(f"Attention : {len(echecs)} fichier(s) en echec, que le verdict ne couvre pas.",
                  file=sys.stderr)
        return 1
    if echecs:
        print(f"Erreur : {len(echecs)} fichier(s) en echec : pas de verdict sur l'ensemble.",
              file=sys.stderr)
        return 2
    if active_rules is not None and not REGLES_JOUEES:
        print(f"Erreur : aucune des regles de --rules {args.rules} ne s'applique aux fichiers "
              f"analyses : rien n'a ete verifie.", file=sys.stderr)
        return 2
    return 0


def _regles_actives(rules):
    """Jeu demande par --rules (None = jeu par defaut). Les codes inconnus sont signales ; aucun
    code connu : rien ne serait verifie et le code vaudrait 0 -- une faute de frappe donnait un
    vert. Pas de verdict."""
    if not rules:
        return None
    active_rules = set(r.strip().upper() for r in rules.split(","))
    unknown = active_rules - set(RULES.keys())
    if unknown:
        print(f"Attention : regles inconnues ignorees : {', '.join(sorted(unknown))}", file=sys.stderr)
        active_rules -= unknown
    if not active_rules:
        print(f"Erreur : aucune regle connue dans --rules {rules} : rien ne serait verifie.",
              file=sys.stderr)
        sys.exit(2)
    return active_rules


def main():
    parser = argparse.ArgumentParser(
        description="Linter pour fichiers DIVA (%s)" % ", ".join(sorted(DISPATCHERS))
    )
    parser.add_argument("--path", required=True,
                        help="Fichier a analyser -- une sauvegarde (ecran.dhsp.bak, "
                             "ecran.dhsp.devkit.bak...) est lintee sous son nom d'origine -- ou "
                             "repertoire (audit : synthese par regle et par fichier).")
    parser.add_argument("--rules", default=None,
                        help="Liste de regles a verifier (virgule, ex: S01,S02). Defaut: toutes.")
    parser.add_argument("--severity", choices=["error", "warning", "info", "all"], default="all",
                        help="Filtrer par severite (defaut: all)")
    parser.add_argument("--format", choices=["json", "text", "summary"], default="json",
                        help="Format de sortie (defaut: json) ; summary : la synthese seule")
    parser.add_argument("--search-dir", action="append", default=[], metavar="REP",
                        help="Repertoire ou chercher les fichiers inclus et les dictionnaires, apres "
                             "celui du fichier (repetable ; ex. les sources du standard livre). Ce qui "
                             "n'est trouve nulle part est rendu dans `non_verifie`.")
    parser.add_argument("--fail-on", dest="fail_on", choices=["error", "warning", "info"],
                        default="error",
                        help="Severite a partir de laquelle un constat rapporte fait sortir en 1 "
                             "(defaut: error ; info = tout constat)")
    parser.add_argument("--recursive", action="store_true",
                        help="Repertoire : parcourir aussi les sous-repertoires (sinon ils sont "
                             "comptes, pas parcourus ; _back et les repertoires en . ne le sont jamais)")
    parser.add_argument("--extensions", default=None, metavar="EXT,EXT",
                        help="Repertoire : extensions a analyser (ex. dhsp,dhsf). Defaut : toutes "
                             "celles du linter")
    parser.add_argument("--exclude-pattern", default=None, metavar="MOTIF,MOTIF",
                        help="Repertoire : motifs de nom de fichier a ecarter (ex. *_old.*), casse "
                             "ignoree. Les fichiers ecartes sont comptes.")
    parser.add_argument("--include-base", action="store_true",
                        help="Repertoire : analyser aussi les compagnons de surcharge "
                             "<masque>_base.dhsf / .dhsi (copies du standard, ecartes et comptes "
                             "par defaut)")
    args = parser.parse_args()
    REPERTOIRES_RECHERCHE[:] = [os.path.abspath(r) for r in args.search_dir]
    del NON_VERIFIE[:]

    chemin = os.path.abspath(args.path)
    active_rules = _regles_actives(args.rules)

    # --severity est un filtre : combine a un seuil qu'il exclut, aucun constat rapporte ne peut
    # faire echouer. Le dire, plutot que laisser croire a un controle.
    if args.severity != "all" and args.severity not in SEUILS[args.fail_on]:
        print(f"Attention : --severity {args.severity} avec --fail-on {args.fail_on} : aucun "
              f"constat rapporte ne peut faire sortir en 1.", file=sys.stderr)

    if os.path.isdir(chemin):
        sys.exit(_auditer_repertoire(chemin, args, active_rules))
    if args.recursive or args.extensions is not None or args.exclude_pattern is not None \
            or args.include_base:
        print("Attention : --recursive, --extensions, --exclude-pattern et --include-base ne "
              "s'appliquent qu'a un repertoire.", file=sys.stderr)

    filepath = chemin
    if not os.path.isfile(filepath):
        print(f"Erreur : fichier introuvable : {filepath}", file=sys.stderr)
        sys.exit(2)

    nom_lu = nom_d_origine(filepath)
    if nom_lu is None:
        ext = os.path.splitext(filepath)[1].lower()
        print(f"Erreur : extension non supportee : {ext or os.path.basename(filepath)}",
              file=sys.stderr)
        print(f"Extensions supportees : {', '.join(sorted(DISPATCHERS.keys()))}", file=sys.stderr)
        sys.exit(2)
    ext = "." + nom_lu.rsplit(".", 1)[1].lower()     # la derniere extension, traitee par construction
    if nom_lu != filepath:
        print(f"{os.path.basename(filepath)} lu comme {os.path.basename(nom_lu)}", file=sys.stderr)
    if est_compagnon_surcharge(nom_lu):
        print(f"{os.path.basename(nom_lu)} est un compagnon de surcharge : une copie du standard, "
              f"rien a y corriger.", file=sys.stderr)

    # Lire le fichier en binaire
    try:
        with open(filepath, "rb") as f:
            raw_bytes = f.read()
    except OSError as e:
        print(f"Erreur lecture fichier : {e}", file=sys.stderr)
        sys.exit(2)

    print(f"Analyse de {filepath} ({ext})...", file=sys.stderr)
    REGLES_JOUEES.clear()
    # Une regle qui plante ne rend pas de verdict : code 2 et un message qui nomme l'endroit,
    # pas une trace Python en code 1, indiscernable de « au moins une erreur ».
    try:
        result, findings = lint_fichier(filepath, nom_lu, ext, raw_bytes, active_rules,
                                        args.severity)
    except Exception as e:
        lieu = traceback.extract_tb(e.__traceback__)[-1]
        print(f"Erreur interne du linter sur {filepath} : {type(e).__name__} : {e} "
              f"({os.path.basename(lieu.filename)}:{lieu.lineno}, {lieu.name}). Pas de verdict.",
              file=sys.stderr)
        sys.exit(2)
    # --rules connues, mais aucune ne s'applique a ce type de fichier : rien n'a ete verifie.
    if active_rules is not None and not REGLES_JOUEES:
        print(f"Erreur : aucune des regles de --rules {args.rules} ne s'applique a un fichier "
              f"{ext} : rien n'a ete verifie.", file=sys.stderr)
        sys.exit(2)

    if args.format == "json":
        json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
        print()  # newline final
    elif args.format == "summary":
        perimetre = _perimetre(filepath, args, active_rules, {ext}, [])
        summary, by_rule, top_files = _synthese([result], [], [], [], [])
        _afficher_synthese(perimetre, summary, by_rule, top_files, [], [], [], [])
    else:
        _afficher_fichier_texte(result, findings)

    # Code de sortie : sur les constats RAPPORTES (apres --rules, --severity et les herites du
    # standard), au seuil --fail-on. Par defaut seules les erreurs font echouer : la page dit les
    # avertissements « pas bloquants », comme le contrat des validateurs du plugin.
    sys.exit(_code_sortie(findings, args.fail_on))


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
