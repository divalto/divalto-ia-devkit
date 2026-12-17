#!/usr/bin/env python3
"""Ajoute des bindings FK a un Module Check (.dhsp) existant.

Le module de controle d'une cible se LIT dans les sources, il ne se deduit pas de son nom : dans
les dossiers `--search-dir` (lus a plat, casse ignoree), le fichier `<ff>tmchk<CIBLE>.dhsp`
(`<ff>` : deux caracteres alphanumeriques) qui definit une `Find_<CIBLE>` publique. La cible est
mise en majuscules avant toute recherche. Pour chaque FK :
- Injecte le Module de ce fichier (`<ff>tmchk<cible>.dhop`) dans la section des imports Module
  (apres le dernier Module existant, si pas deja present)
- Ajoute les procedures `Check_<SRC>_Field_<CHAMP>` + `_Lib` a la fin du fichier
  (si pas deja presentes)

Ce que le module ne porte pas se signale dans `avertissements`, jamais par un appel inexistant
(le compilateur le refuse) :
- pas de `Get_<cible>_Lib` publique : la procedure `_Lib` laisse le libelle a blanc ;
- pas de `Find_<cible>` publique : la procedure `Check_` rend 0 sans controler l'existence ;
- des parametres de `Find_<cible>` sans valeur par defaut, plus d'un : l'appel genere n'en passe
  qu'un, et ne compile pas tant qu'il n'est pas complete ;
- aucun module ne porte la cible dans les dossiers lus : ni Module ni appel (un Module absent
  arrete la compilation), la procedure `Check_` rend 0, `_Lib` laisse le libelle a blanc -- verifier
  la cible ;
- deux modules definissent `Find_<cible>` : le premier par ordre alphabetique est retenu.
L'appel ne passe `context=true` que si la `Find_<cible>` lue porte un parametre `context`. Un meme
nom de module dans deux dossiers : seule la copie du premier dossier est lue (donner les dossiers dans
l'ordre de l'implicite).

Usage :
    py dhsp_add_fk.py --path <fichier.dhsp> --src-table RACECHIEN \\
        --fk RacPays:T013:9053 --fk RacDev:T007 --search-dir <sources du standard>

Parametres :
    --path       : chemin du .dhsp a modifier en place (ISO-8859-1 + CRLF)
    --src-table  : table source en MAJUSCULES (ex RACECHIEN)
    --fk         : repetable, format CHAMP:TARGET[:ZOOM]
    --search-dir : repetable, obligatoire : dossier ou chercher les modules de controle -- les
                   sources du standard du client, plus celles du specifique si la cible est une
                   entite du partenaire
    --no-backup  : ne pas sauvegarder le fichier en <fichier>.devkit.bak avant de le reecrire

Sortie JSON : {path, src_table, dict_detected, nomvue_detected, prefix_detected,
added_modules, added_procs, skipped_already_present, avertissements, success, relecture}.
`success` se deduit de la RELECTURE du fichier ecrit, comparee octet pour octet a ce qui
devait l'etre (`relecture` : octets relus, conforme, ecarts, sauvegarde). Code de sortie :
0 si le fichier relu est celui voulu, 1 sinon (et si la sauvegarde echoue : rien n'est
ecrit ; si le fichier ne porte aucune declaration `Module` alors qu'un module de controle
doit y etre declare : refus, rien n'est ecrit, pas de JSON).

Les declarations `Module` existantes sont lues sous toutes leurs formes (guillemets,
apostrophes, sans guillemets, casse libre, commentaire en fin de ligne) : un module deja
declare n'est pas redeclare, et le nouveau s'insere apres la derniere declaration.

Idempotent : re-executer avec les memes FK ne duplique pas les sections.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path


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



# Une declaration `Module`, sous toutes les formes du standard : entre guillemets, entre apostrophes ou sans
# guillemets, en casse libre, suivie ou non d'un commentaire `;`, avec ou sans blanc avant le guillemet
# (`Module"x.dhop"`). Mesure sur les 23 867 lignes `Module` des .dhsp du pack X.13 p223a : 18 712 seulement
# ont la forme `Module "x.dhop"` seule sur sa ligne -- la seule que lisait ce script. `[ \t]` et non `\s` :
# le motif s'applique au texte entier, et `\s` traverserait les fins de ligne.
MODULE_LINE = re.compile(
    r'''^[ \t]*module(?:[ \t]*"(?P<dq>[^"\r\n]+)"|[ \t]*'(?P<sq>[^'\r\n]+)'|[ \t]+(?P<nu>[^"'\s;]+))''',
    re.MULTILINE | re.IGNORECASE,
)


def modules_declares(text):
    """[(correspondance, nom du module en minuscules)] des declarations `Module "<x>.dhop"` du texte, dans
    l'ordre, quelle que soit leur forme (MODULE_LINE)."""
    res = []
    for m in MODULE_LINE.finditer(text):
        nom = (m.group("dq") or m.group("sq") or m.group("nu")).strip().lower()
        if nom.endswith(".dhop"):
            res.append((m, nom))
    return res


def parse_fk_args(fk_args, repertoires):
    """(bindings, avertissements) : chaque --fk CHAMP:CIBLE[:ZOOM], la cible resolue dans les sources des dossiers
    `repertoires` (resoudre_cible)."""
    fks, avertissements = [], []
    for raw in fk_args:
        parts = raw.split(":")
        if len(parts) < 2:
            print(f"Erreur: --fk '{raw}' invalide.", file=sys.stderr)
            sys.exit(1)
        champ = parts[0].strip()
        target = parts[1].strip()
        zoom_num = None
        if len(parts) >= 3 and parts[2].strip():
            try:
                zoom_num = int(parts[2].strip())
            except ValueError:
                print(f"Erreur: --fk '{raw}' zoom doit etre entier.", file=sys.stderr)
                sys.exit(1)
        fk, av = resoudre_cible(champ, target, zoom_num, repertoires)
        fks.append(fk)
        avertissements += av
    return fks, avertissements


def has_module(text, module_dhop):
    """True si le Module est deja importe (case-insensitive)."""
    if not module_dhop:
        return True  # aucun module ne porte la cible -> rien a importer
    want = module_dhop.lower()
    return any(nom == want for _, nom in modules_declares(text))


def has_proc(text, proc_name):
    """True si la procedure Public function int <proc_name> est deja definie."""
    pat = re.compile(
        rf"Public\s+function\s+int\s+{re.escape(proc_name)}\s*\(",
        re.IGNORECASE,
    )
    return bool(pat.search(text))


def insert_module_imports(text, new_modules):
    """Insere les Modules apres le dernier Module existant (toutes formes de declaration).

    Retourne (new_text, liste_inseres). Sans aucune declaration Module dans le texte, rien n'est
    insere : main() refuse alors d'ecrire (sa place parmi les Include change la compilation).
    """
    inserted = []
    matches = [m for m, _ in modules_declares(text)]
    if not matches:
        return text, inserted
    last_match = matches[-1]
    end_line_pos = text.find("\n", last_match.end())
    if end_line_pos < 0:
        end_line_pos = len(text)
    insert_pos = end_line_pos + 1  # juste apres le \n du dernier Module
    # Formatter les nouvelles lignes (indent "   " comme les entrees T-tables)
    new_lines = []
    for mod in new_modules:
        if not mod:
            continue
        if has_module(text, mod) or mod in inserted:
            continue
        new_lines.append(f'Module   "{mod}"\r\n')
        inserted.append(mod)
    if not new_lines:
        return text, inserted
    injection = "".join(new_lines)
    new_text = text[:insert_pos] + injection + text[insert_pos:]
    return new_text, inserted


def build_check_procedures(fk, src_table, dict_name, nomvue, prefix_):
    """Genere le code DIVA des 2 procedures Check_*_Field_*(+_Lib) pour une FK."""
    champ = fk["champ"]
    target = fk["target"]
    find_fn = fk["find_fn"]
    get_lib_fn = fk["get_lib_fn"]
    # sans fonction de libelle dans le module : libelle a blanc, jamais un appel inexistant
    lib_expr = get_lib_fn or "' '"
    lib_note = get_lib_fn or "aucune fonction de libelle livree : libelle a blanc"

    code = []
    code.append("\r\n;*\r\n")
    code.append(
        f";*\t\tProcedure Check_{src_table}_Field_{champ} (auto-generee)\r\n"
    )
    code.append(";*\r\n")
    code.append(f"Public function int Check_{src_table}_Field_{champ}(&{src_table})\r\n")
    code.append(f";controle du champ {champ} (FK vers {target})\r\n")
    code.append(f"Record {dict_name}.dhsd {src_table}\t{src_table}\r\n")
    code.append("1\tret\t\t3,0\r\n")
    code.append("beginf\r\n")
    code.append(
        f'\tif (ret := {prefix_}CheckField(RS_{nomvue}, {src_table}, "{champ}")) <> 0\r\n'
    )
    code.append("\t\tfreturn(ret)\r\n")
    code.append("\tendif\r\n")
    if find_fn:
        # `context=true` seulement si la Find_ lue porte ce parametre (resoudre_cible)
        contexte = ", context=true" if fk.get("context", True) else ""
        code.append(f"\tfreturn({find_fn}({src_table}.{champ}{contexte}))\r\n")
    else:
        # aucune recherche dans le module, ou aucun module : rien a appeler, l'existence n'est pas controlee
        code.append(f"\t;aucune fonction de recherche livree pour {target} : existence non controlee, "
                    f"a ecrire a la main\r\n")
        code.append("\tfreturn(0)\r\n")
    code.append("endf\r\n")
    code.append("\r\n;*\r\n")
    code.append(
        f"Public function int Check_{src_table}_Field_{champ}_Lib(&{src_table}, &Lib)\r\n"
    )
    code.append(f";controle du champ {champ} + libelle ({lib_note})\r\n")
    code.append(f"Record {dict_name}.dhsd {src_table}\t{src_table}\r\n")
    code.append("1\tLib\t\tA\r\n")
    code.append("1\tret\t\t3,0\r\n")
    code.append("beginf\r\n")
    code.append(f"\tret = Check_{src_table}_Field_{champ}({src_table})\r\n")
    code.append("\tif ret = 0\r\n")
    code.append(f"\t\tLib = {lib_expr}\r\n")
    code.append("\telse\r\n")
    code.append("\t\tLib = ' '\r\n")
    code.append("\tendif\r\n")
    code.append("\tfreturn(ret)\r\n")
    code.append("endf\r\n")
    return "".join(code)


def guess_dict_and_vue(text, src_table):
    """Extrait le nom du dictionnaire et du NomVue depuis le .dhsp existant.

    - dict : depuis un `Record '<DICT>.dhsd' <TABLE>` ou `Shared Record '<DICT>.dhsd'`
    - nomvue : depuis `Declaration_<NomVue>` ou `RS_<NomVue>`
    """
    # Dict
    m = re.search(
        rf"Record\s+['\"]?(\w+)\.dhsd['\"]?\s+{re.escape(src_table)}\b",
        text, re.IGNORECASE,
    )
    if m:
        dict_name = m.group(1).upper()
    else:
        # fallback generic
        dict_name = "GTFDD"
    # NomVue : chercher Declaration_<NomVue> ou RS_<NomVue>
    m = re.search(r"Declaration_(\w+)\b", text)
    if m:
        nomvue = m.group(1)
    else:
        m = re.search(r"RS_(\w+)\b", text)
        nomvue = m.group(1) if m else src_table.capitalize()
    return dict_name, nomvue


def guess_prefix(text):
    """Extrait le PREFIX_ (GT_/RT_/CC_...) depuis les appels framework du fichier."""
    m = re.search(
        r"\b(GT_|RT_|GG_|CC_|RC_|PV_|A5_)CheckField\b",
        text,
    )
    return m.group(1) if m else "GT_"


# Sauvegarde et relecture : copies de manipulating-dhsf-screens/scripts/dhsf_modify.py
# (un skill n'importe rien d'un autre). Le CODE doit rester identique a l'original --
# tests/test_dhsp_add_fk.py le verifie ; seules les docstrings different.

SUFFIXE_SAUVEGARDE = ".devkit.bak"


def _cacher(path):
    """Attribut « cache » Windows sur la sauvegarde (sans effet ailleurs, jamais bloquant)."""
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetFileAttributesW(str(path), 0x02)  # FILE_ATTRIBUTE_HIDDEN
    except Exception:
        pass


def sauvegarder_avant_ecriture(path, creer_backup: bool = True):
    """Copie `path` en `<path>.devkit.bak` avant de le reecrire. Retourne le chemin de la copie.

    Un nom propre au devkit : une copie `<fichier>.bak` faite a la main par le collaborateur
    n'est jamais touchee. Cachee sous Windows, glissante. REFUS, pas un simple avertissement :
    si la copie echoue, on n'ecrit pas.
    """
    import shutil
    p = str(path)
    if not creer_backup or not os.path.exists(p):
        return None
    backup = p + SUFFIXE_SAUVEGARDE
    if not os.access(p, os.W_OK):
        print("Erreur: %s est en lecture seule -- ecriture ANNULEE, le fichier et sa sauvegarde "
              "precedente sont intacts. Lever l'attribut lecture seule, puis relancer."
              % os.path.basename(p), file=sys.stderr)
        sys.exit(1)
    try:
        if os.path.lexists(backup):
            os.remove(backup)
        shutil.copy2(p, backup)
    except Exception as e:
        print("Erreur: sauvegarde impossible (%s) -- ecriture ANNULEE, le fichier existant "
              "est intact. Liberer ou reparer le dossier, ou assumer le risque "
              "explicitement avec --no-backup." % e, file=sys.stderr)
        sys.exit(1)
    _cacher(backup)
    return backup


def relire_ecriture(path, attendu: bytes, sauvegarde=None) -> dict:
    """Relit le fichier ECRIT et le compare, octet pour octet, a ce que le script voulait
    ecrire. Le verdict se deduit de ce dict, jamais de l'appel d'ecriture.

    Rend {"octets", "conforme", "ecarts", "sauvegarde"} -- `octets` pris sur le disque.
    """
    p = str(path)
    ecarts = []
    octets = None
    if not os.path.isfile(p):
        ecarts.append("le fichier annonce ecrit est absent du disque : %s" % p)
    else:
        relu = Path(p).read_bytes()
        octets = len(relu)
        if relu != attendu:
            ecarts.append(
                "le fichier relu n'est pas celui qui devait etre ecrit (%d octets relus, "
                "%d voulus) : l'ecriture est incomplete ou alteree." % (len(relu), len(attendu)))
    return {"octets": octets, "conforme": not ecarts, "ecarts": ecarts,
            "sauvegarde": str(sauvegarde) if sauvegarde else None}


def avec_relecture(resultat: dict, relecture: dict) -> dict:
    """Pose `success` d'apres la relecture, et dit l'ecart s'il y en a un."""
    resultat["success"] = relecture["conforme"]
    resultat["relecture"] = relecture
    if not relecture["conforme"]:
        resultat["error"] = (
            "relecture : " + " ".join(relecture["ecarts"])
            + (" Version precedente du fichier : %s." % relecture["sauvegarde"]
               if relecture.get("sauvegarde") else ""))
    return resultat


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--path", required=True, help="Fichier .dhsp (Module Check) a modifier")
    ap.add_argument(
        "--src-table",
        required=True,
        help="Table source en MAJUSCULES (ex RACECHIEN)",
    )
    ap.add_argument(
        "--fk",
        action="append",
        required=True,
        default=[],
        metavar="CHAMP:TARGET[:ZOOM]",
        help="FK a ajouter, repetable",
    )
    ap.add_argument("--search-dir", action="append", default=[], metavar="REP",
                    help="Dossier ou chercher le module de controle de chaque cible (<ff>tmchk<cible>.dhsp), lu a "
                         "plat, repetable, obligatoire : les sources du standard du client, plus celles du "
                         "specifique si la cible est une entite du partenaire")
    ap.add_argument("--no-backup", action="store_true",
                    help="Ne pas creer la sauvegarde <fichier>.devkit.bak avant de le reecrire.")

    args = ap.parse_args()
    if args.fk and not args.search_dir:
        ap.error("--search-dir REP est obligatoire avec --fk : le module de controle de chaque cible se lit dans "
                 "les sources. Passer le dossier des sources du standard du client, et aussi celui du specifique "
                 "si une cible est une entite du partenaire (option repetable)")
    for rep in args.search_dir:
        if not os.path.isdir(rep):
            ap.error(f"--search-dir {rep} : ce n'est pas un dossier (le module d'aucune cible n'y serait trouve)")

    path = Path(args.path)
    if not path.exists():
        print(f"Fichier introuvable : {path}", file=sys.stderr)
        sys.exit(1)

    raw = path.read_bytes()
    try:
        text = raw.decode("iso-8859-1")
    except Exception as exc:
        print(f"Erreur decodage : {exc}", file=sys.stderr)
        sys.exit(2)

    # Module et fonctions de chaque cible lus dans les sources ; ce qui manque se dit (resoudre_cible).
    fks, avertissements = parse_fk_args(args.fk, args.search_dir)
    for a in avertissements:
        print("Avertissement : " + a, file=sys.stderr)
    src_table = args.src_table.upper()

    dict_name, nomvue = guess_dict_and_vue(text, src_table)
    prefix_ = guess_prefix(text)

    # 1. Insert Module imports (skip duplicates, and targets without a module)
    modules_to_add = [fk["module_dhop"] for fk in fks]
    text, added_modules = insert_module_imports(text, modules_to_add)

    # 2. Append Check_*_Field_* procedures (skip duplicates)
    added_procs = []
    skipped = []
    code_blocks = []
    for fk in fks:
        proc_name = f"Check_{src_table}_Field_{fk['champ']}"
        if has_proc(text, proc_name):
            skipped.append(proc_name)
            continue
        code_blocks.append(
            build_check_procedures(fk, src_table, dict_name, nomvue, prefix_)
        )
        added_procs.append(proc_name)

    if code_blocks:
        # Append at the end
        if not text.endswith("\r\n"):
            text += "\r\n"
        text += "".join(code_blocks)

    # Chaque module de controle requis doit etre declare dans le texte final, sinon les procedures appelleraient
    # des fonctions d'un module absent (Find_<cible> : Mot inconnu). Un fichier sans aucune declaration Module
    # n'offre pas de place sure ou l'inserer (l'ordre Module / Include change la compilation) : refus, rien ecrit.
    manquants = sorted({fk["module_dhop"] for fk in fks if fk["module_dhop"] and not has_module(text, fk["module_dhop"])})
    if manquants:
        print(f"Erreur: {path} ne porte aucune declaration Module apres laquelle inserer "
              f"{', '.join(manquants)} -- fichier NON modifie, aucune sauvegarde. Declarer a la main "
              f"Module \"{manquants[0]}\" dans le fichier, puis relancer.",
              file=sys.stderr)
        return 1

    # Normaliser CRLF
    text = text.replace("\r\n", "\n").replace("\n", "\r\n")
    attendu = text.encode("iso-8859-1")
    sauvegarde = sauvegarder_avant_ecriture(path, not getattr(args, "no_backup", False))
    path.write_bytes(attendu)
    relecture = relire_ecriture(path, attendu, sauvegarde)

    report = {
        "path": str(path),
        "src_table": src_table,
        "dict_detected": dict_name,
        "nomvue_detected": nomvue,
        "prefix_detected": prefix_,
        "added_modules": added_modules,
        "added_procs": added_procs,
        "skipped_already_present": skipped,
        "avertissements": avertissements,
    }
    avec_relecture(report, relecture)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if relecture["conforme"] else 1


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
