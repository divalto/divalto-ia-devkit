#!/usr/bin/env python3
"""
Module utilitaire de resolution des chemins harmony pour le skill
understanding-integrator-workspace. Implemente R-3 (divaltopath.cfg),
R-4 (fconfig cle E) et R-5 (registre Windows pour DIVA_ROOT + chemin fconfig).
Implemente egalement R-7 (divaltoserver.cfg pour les serveurs SQL) et R-8
(fconfig cle B). fconfig ne sert que si les deux fichiers `.cfg` sont absents
(`tables_harmony`). Les fichiers `.dhfd` sont lus ENREGISTREMENT PAR
ENREGISTREMENT (`lire_enregistrements_dhfd`), jamais par recherche d'octets.

Utilise par `find_canonical_file.py` et `check_workspace_coherence.py`. Copie A L'IDENTIQUE
dans compiling-diva-projects, pour `find_orphan_objects.py` : une correction se reporte dans
les deux copies (check_skill_symmetry signale leur divergence).

API publique :
- discover_diva_root() -> dict avec "diva_root", "fconfig_dhfd", "source" ou erreur
- parse_divaltopath_cfg(path) -> dict[alias] = path  (R-3)
- lire_enregistrements_dhfd(data) -> list[bytes] | None (format .dhfd mesure)
- fconfig_alias_lookup(dhfd_path, alias) -> dict (enregistrements `Y` de fconfig, R-4)
- fconfig_sql_lookup(dhfd_path, name) -> dict (enregistrements `C` de fconfig, R-8)
- resolve_harmony_path(harmony_path, cfg_aliases, dhfd_path, diva_root) -> dict
- parse_divaltoserver_cfg(path) -> dict[server_name] = {sqlpath, address, type, ...} (R-7)
- tables_harmony(diva_root, fconfig_dhfd) -> dict (les deux `.cfg`, OU fconfig seul : la table
  que lit Harmony ; `fconfig_dhfd` n'y est rendu qu'en mode fconfig)
- resolve_sql_url(sql_url, server_cfg, dhfd_path, diva_root) -> dict (R-7, ou R-8 sans `.cfg`)
- est_chemin_reseau(ligne) -> bool (`//serveur/a/b` = chemin reseau Xlan, pas une base SQL)
- parse_bconnect_from_fhsql(fhsql_dhfd_path) -> dict (R-9, BCONNECT, lu enregistrement par
  enregistrement ; plusieurs chaines distinctes -> refus)
- read_odbc_dsn(dsn_name) -> dict 32-bit + 64-bit (R-10)
- parse_implicit_xml_companion(implicit_path) -> dict (R-11 partie 1, alias->connexion)
- parse_connexions_xml(connexions_path) -> dict (R-11 partie 2, connexion->chaine)
- compute_effective_databases(...) -> dict avec base_effective_* + findings cross-portes

Notes :
- L'acces registre n'est disponible que sous Windows (winreg). Sur autre OS,
  discover_diva_root() retourne une erreur exploitable par l'appelant (P-A).
- Un `.dhfd` est lu selon le format mesure sur 14 fichiers d'un poste : une
  signature, un en-tete de 1024 octets, puis [longueur sur 2 octets
  gros-boutiens][donnees] jusqu'a la fin EXACTE du fichier ; le premier octet des
  donnees donne le type de l'enregistrement. Un fichier qui ne suit pas ce format
  est refuse avec un message -- rien n'y est lu au hasard.

DISCIPLINE REGISTRE -- principe P-C du skill (liste blanche stricte) :
- discover_diva_root() (R-5) : lit UNIQUEMENT `CheminUl1` et `CheminFpartd`
  sous `HKLM\\SOFTWARE\\[WOW6432Node\\]Divalto\\divalto.ini\\System`.
  Aucune enumeration des sous-cles, aucune lecture des autres valeurs.
- read_odbc_dsn() (R-10) : lit UNIQUEMENT les valeurs sous la cle DSN ciblee
  `\\ODBC\\ODBC.INI\\<DSN>` (4 vues HKLM/HKCU x 32/64). N'enumere PAS les autres
  branches de `\\ODBC\\` (drivers, ODBCINST.INI, autres DSN non cibles).
- Tout futur ajout d'acces registre doit (a) etre documente comme regle R-NN
  dans le skill et (b) etre restreint a une cle / liste de valeurs explicite.
  Pas de `reg query /s`, pas d'exploration "au cas ou", pas de lecture de
  cles voisines. Voir SKILL.md section "Principes transverses -- P-C".
"""
import re
import sys
from pathlib import Path

# winreg n'est dispo que sous Windows
try:
    import winreg  # type: ignore
    _HAS_WINREG = True
except ImportError:
    _HAS_WINREG = False


REGISTRY_PATHS = [
    # (root_key, subkey) -- a essayer dans l'ordre
    ("HKLM", r"SOFTWARE\WOW6432Node\Divalto\divalto.ini\System"),
    ("HKLM", r"SOFTWARE\Divalto\divalto.ini\System"),
]


# Les blancs de bord d'une valeur lue en ISO-8859-1 : l'espace et la tabulation, rien d'autre.
# str.strip() sans argument retire aussi U+0085 (l'ellipse saisie sous Windows, octet 0x85),
# U+00A0 (espace insecable) et 0x1C a 0x1F : un chemin qui finissait par l'un d'eux le perdait.
# Le remplissage d'un champ de fconfig.dhfd est l'espace (mesure sur un poste).
BLANCS = " \t"


def _lignes(texte):
    """Lignes coupees sur LF (CRLF compris) seulement, comme l'outil de lecture et Grep les
    numerotent. str.splitlines() coupe aussi sur 0x85 -- une ellipse saisie sous Windows dans un
    commentaire --, 0x0B, 0x0C, 0x1C a 0x1E et un CR nu : la suite d'un commentaire passait pour
    du code, et les numeros de ligne qui suivent etaient decales (#746)."""
    lignes = texte.replace("\r\n", "\n").split("\n")
    if lignes and lignes[-1] == "":
        lignes.pop()
    return lignes


def discover_diva_root() -> dict:
    """R-5 : decouvre DIVA_ROOT et le chemin fconfig.dhfd via la base de registre Windows.

    Conformite P-C (discipline registre, liste blanche) : lit UNIQUEMENT
    les valeurs `CheminUl1` et `CheminFpartd` sous l'une des deux cles
    Divalto autorisees (cf. REGISTRY_PATHS). N'enumere pas les sous-cles,
    ne lit pas d'autres valeurs, ne fait aucune exploration au-dela.

    Retourne :
      {"diva_root": str, "fconfig_dhfd": str, "source": "registry:<path>"}
      ou {"error": str} si introuvable / inaccessible.
    """
    if not _HAS_WINREG:
        return {
            "error": (
                "Module winreg non disponible (OS non-Windows ou environnement sandboxe). "
                "Demander au collaborateur la racine d'installation Divalto et "
                "le chemin de fconfig.dhfd."
            )
        }

    for root_name, subkey in REGISTRY_PATHS:
        root = winreg.HKEY_LOCAL_MACHINE if root_name == "HKLM" else winreg.HKEY_CURRENT_USER
        try:
            with winreg.OpenKey(root, subkey) as key:
                # CheminUl1 (l minuscule) -> DIVA_ROOT
                # CheminFpartd -> chemin fconfig.dhfd
                try:
                    diva_root, _ = winreg.QueryValueEx(key, "CheminUl1")
                except FileNotFoundError:
                    continue
                try:
                    fconfig_dhfd, _ = winreg.QueryValueEx(key, "CheminFpartd")
                except FileNotFoundError:
                    fconfig_dhfd = None

                return {
                    "diva_root": diva_root,
                    "fconfig_dhfd": fconfig_dhfd,
                    "source": f"{root_name}\\{subkey}",
                }
        except (FileNotFoundError, OSError):
            continue

    return {
        "error": (
            "Cle de registre Divalto introuvable (essaye sous HKLM/WOW6432Node et "
            "HKLM racine). Divalto peut-etre non installe via le standard "
            "installer, ou install portable. Demander au collaborateur."
        )
    }


def parse_divaltopath_cfg(cfg_path: Path) -> dict:
    """R-3 : parse `<DIVA_ROOT>/sys/divaltopath.cfg`.

    Grammaire d'une ligne :
        <NAME>nom_alias<PATH>chemin_absolu<MULTIBASE>...<SHARENAME>...

    Retourne un dict[alias_lower] = chemin_absolu. La casse de l'alias est conservee
    sous une cle 'aliases_case' pour reference, mais le lookup est case-insensitive.
    """
    if not cfg_path.is_file():
        return {"error": f"divaltopath.cfg introuvable : {cfg_path}"}

    # divaltopath.cfg semble etre en encoding cp1252 / iso-8859-1 (Windows fr-FR)
    text = cfg_path.read_text(encoding="iso-8859-1", errors="replace")

    aliases = {}
    aliases_case = {}
    pattern = re.compile(r"<NAME>([^<]*)<PATH>([^<]*)<MULTIBASE>", re.IGNORECASE)
    for line in _lignes(text):
        m = pattern.search(line)
        if not m:
            continue
        name = m.group(1).strip(BLANCS)
        path = m.group(2).strip(BLANCS)
        if not name:
            continue
        aliases[name.lower()] = path
        aliases_case[name] = path

    return {"aliases": aliases, "aliases_case": aliases_case, "source": str(cfg_path)}


# ----------------------------------------------------------------------------
# Lecture d'un fichier de donnees Divalto (.dhfd), enregistrement par enregistrement
# ----------------------------------------------------------------------------

SIGNATURE_DHFD = bytes.fromhex("44016902560361044c0574064f07ff08")
ENTETE_DHFD = 1024


def lire_enregistrements_dhfd(data: bytes):
    """Decoupe un `.dhfd` en enregistrements ; rend None si le format n'est pas celui mesure.

    Mesure sur 14 fichiers `.dhfd` d'un poste (dont `fconfig.dhfd` et `fhsql.dhfd`) :
    la signature `SIGNATURE_DHFD`, un en-tete de `ENTETE_DHFD` octets, puis des
    enregistrements [longueur sur 2 octets gros-boutiens][donnees] qui tombent
    EXACTEMENT sur la fin du fichier. Le premier octet des donnees est le type.
    Une chaine qui deborde, ou qui ne finit pas pile sur la fin, rend None : mieux
    vaut dire qu'on ne sait pas lire que lire des octets au hasard.
    """
    if len(data) < ENTETE_DHFD or data[:len(SIGNATURE_DHFD)] != SIGNATURE_DHFD:
        return None
    pos, enregistrements = ENTETE_DHFD, []
    while pos < len(data):
        if pos + 2 > len(data):
            return None
        longueur = int.from_bytes(data[pos:pos + 2], "big")
        if longueur == 0 or pos + 2 + longueur > len(data):
            return None
        enregistrements.append(data[pos + 2:pos + 2 + longueur])
        pos += 2 + longueur
    return enregistrements


def _champ(enregistrement: bytes, debut: int, fin=None) -> str:
    """Un champ texte a largeur fixe : coupe au premier NUL, retire le remplissage."""
    brut = enregistrement[debut:fin]
    return brut.split(b"\x00", 1)[0].decode("iso-8859-1").strip(BLANCS)


def _enregistrements_fconfig(dhfd_path: Path, type_: bytes):
    """(enregistrements du type demande, None) ou (None, message d'erreur).

    Toute impossibilite de LIRE le fichier -- absent, verrouille par un autre programme,
    illisible, hors format -- rend un message, jamais une exception : l'appelant le fait
    remonter tel quel, il ne le confond pas avec « alias non trouve ».
    """
    if not dhfd_path.is_file():
        return None, f"fconfig.dhfd introuvable : {dhfd_path}"
    try:
        donnees = dhfd_path.read_bytes()
    except OSError as e:
        return None, (f"{dhfd_path} n'a pas pu etre lu ({e}) -- fichier verrouille par un "
                      f"autre programme ou droits insuffisants. Rien n'y est lu.")
    enregistrements = lire_enregistrements_dhfd(donnees)
    if enregistrements is None:
        return None, (
            f"{dhfd_path} n'a pas le format .dhfd attendu (signature, en-tete de "
            f"{ENTETE_DHFD} octets, enregistrements [longueur][donnees] jusqu'a la fin). "
            f"Rien n'y est lu au hasard : demander le chemin au collaborateur.")
    return [e for e in enregistrements if e[:1] == type_], None


def fconfig_alias_lookup(dhfd_path: Path, alias: str) -> dict:
    """R-4 : cherche un alias de chemin dans `fconfig.dhfd` (enregistrements de type `Y`).

    Mesure sur un poste : 14 enregistrements `Y` de 350 octets, l'alias de +1 a +32,
    le chemin a partir de +33. L'ancienne lecture cherchait les octets `^Y` n'importe
    ou dans le fichier -- or `^` (0x5E) n'est que l'octet bas de la LONGUEUR de
    l'enregistrement (350 = 0x015E) : un alias d'une autre longueur lui echappait.

    Retourne {"path": str, "source": str}, ou {"error": str, "cause": str} ou `cause`
    dit pourquoi, pour que l'appelant ne confonde pas les trois :
      - "fconfig_illisible" : le fichier n'a pas ete lu (absent, verrouille, hors format) ;
      - "alias_ambigu"      : l'alias y figure avec plusieurs chemins -- on ne choisit
                              pas au hasard, comme en R-8 ;
      - "alias_absent"      : le fichier a ete lu, l'alias n'y est pas.
    """
    enregistrements, erreur = _enregistrements_fconfig(dhfd_path, b"Y")
    if erreur:
        return {"error": erreur, "cause": "fconfig_illisible"}
    alias_lc = alias.lower()
    trouves = []
    for numero, e in enumerate(enregistrements):
        if len(e) <= 33 or _champ(e, 1, 33).lower() != alias_lc:
            continue
        chemin = _champ(e, 33)
        if chemin:
            trouves.append((numero, chemin))
    chemins = {c for _n, c in trouves}
    if len(chemins) > 1:
        return {"error": (
            f"Alias '{alias}' declare {len(trouves)} fois dans fconfig.dhfd avec des chemins "
            f"differents ({', '.join(sorted(chemins))}) : on ne choisit pas au hasard. "
            f"Demander au collaborateur le bon chemin."), "cause": "alias_ambigu"}
    if trouves:
        numero, chemin = trouves[0]
        return {"path": chemin, "source": f"{dhfd_path} (alias de chemin n{numero})"}
    return {"error": f"Alias '{alias}' non trouve dans fconfig.dhfd", "cause": "alias_absent"}


# Racines d'installation MSYS/Git observees ou documentees. Le detecteur ne se declenche
# QUE si le prefixe se termine par l'un de ces repertoires : sans cela, un chemin Windows
# legitime qui contiendrait un nom d'alias serait pris pour une reecriture.
RACINES_MSYS = ("git", "msys64", "msys2", "mingw64", "mingw32", "cygwin", "usr")


def chemin_reecrit_par_msys(recu: str, cfg_aliases: dict) -> str | None:
    """Rend le chemin harmony que le collaborateur a tape, si MSYS l'a reecrit.

    Git Bash prefixe tout argument commencant par `/` par sa racine d'installation :
    `/specifs/zz/...` arrive en `C:/Users/<x>/AppData/Local/Programs/Git/specifs/zz/...`
    (mesure sur un poste). Comme TOUS les chemins harmony commencent par `/`, la
    resolution d'alias est inutilisable depuis Bash -- et rien ne le disait.

    Rend None des qu'un doute subsiste : un faux negatif laisse l'ancien message, un faux
    positif enverrait le collaborateur chercher un probleme qui n'existe pas.
    """
    recu = (recu or "").strip(BLANCS).replace("\\", "/")
    if not re.match(r"^[A-Za-z]:/", recu):
        return None
    segments = recu.split("/")
    for i in range(1, len(segments)):
        if segments[i].lower() not in {a.lower() for a in cfg_aliases}:
            continue
        if i == 0 or segments[i - 1].lower() not in RACINES_MSYS:
            continue
        return "/" + "/".join(segments[i:])
    return None


def resolve_harmony_path(
    harmony_path: str,
    cfg_aliases: dict,
    dhfd_path: Path | None = None,
    diva_root: str | None = None,
    table: str | None = None,
) -> dict:
    """Resout un chemin harmony : R-3 (`cfg_aliases`), ou R-4 (`dhfd_path`) quand les `.cfg` sont
    absents -- l'appelant choisit par `tables_harmony` ; R-5 pour /divalto/.

    Args :
        harmony_path  : ex. "/specifs/<X>/fichiers/"
        cfg_aliases   : dict alias_lower -> path absolu (sortie de parse_divaltopath_cfg)
        dhfd_path     : chemin de fconfig.dhfd (R-4) -- None quand les `.cfg` sont presents :
                        Harmony ne lit alors plus fconfig (`tables_harmony`)
        diva_root     : DIVA_ROOT (pour /divalto/ via R-5)
        table         : fichier de la table des chemins effectivement lu (`table_chemins` de
                        `tables_harmony`, "aucune" si rien n'a pu etre lu) -- pour le message

    Retourne :
        {"resolved": str, "source": "cfg|fconfig|registry"}
        ou {"error": str, "alias": str} si non resoluble.
    """
    m = re.match(r"^/([^/]+)/?(.*)$", harmony_path.strip(BLANCS))
    if not m:
        tape = chemin_reecrit_par_msys(harmony_path, cfg_aliases)
        if tape:
            return {"error": (
                f"Git Bash a reecrit le chemin avant qu'il arrive ici : vous avez tape "
                f"'{tape}', le script a recu '{harmony_path.strip(BLANCS)}'. La couche MSYS "
                f"prefixe tout argument commencant par '/' par la racine d'installation "
                f"de Git -- et tous les chemins harmony commencent par '/'. "
                f"Trois sorties : appeler le script depuis PowerShell (le plus simple) ; "
                f"ou prefixer la commande de MSYS2_ARG_CONV_EXCL=\"*\" ; ou de "
                f"MSYS_NO_PATHCONV=1, qui laisse en revanche un chemin de script ecrit "
                f"en POSIX (/c/...) non converti. Cibler l'option "
                f"(MSYS2_ARG_CONV_EXCL=\"--harmony-path\") ne marche PAS : l'exclusion "
                f"ne porte pas sur l'argument suivant."),
                "harmony_path_tape": tape}
        return {"error": f"Pas un chemin harmony valide : {harmony_path}"}

    alias = m.group(1)
    rest = m.group(2)

    # Cas special /divalto/ -> R-5 (registre)
    if alias.lower() == "divalto":
        if diva_root:
            resolved = str(Path(diva_root) / rest) if rest else diva_root
            return {"resolved": resolved, "alias": alias, "source": "registry"}
        return {
            "error": (
                "Alias 'divalto' ne resout pas via divaltopath.cfg ni fconfig (toujours absent). "
                "Necessite la racine d'installation Divalto, lue dans le registre -- non disponible ici. Demander le chemin au collaborateur."
            ),
            "alias": alias,
        }

    # R-3 : divaltopath.cfg
    if alias.lower() in cfg_aliases:
        base = cfg_aliases[alias.lower()]
        resolved = str(Path(base) / rest) if rest else base
        return {"resolved": resolved, "alias": alias, "source": "cfg"}

    # R-4 : fconfig -- l'appelant ne le passe qu'en mode fconfig (`tables_harmony`)
    if dhfd_path is not None:
        lookup = fconfig_alias_lookup(dhfd_path, alias)
        if "path" in lookup:
            base = lookup["path"]
            resolved = str(Path(base) / rest) if rest else base
            return {"resolved": resolved, "alias": alias, "source": "fconfig"}
        # Le constat de R-4 arrive jusqu'ici : un fconfig illisible ou un alias ambigu ne
        # sont pas « alias non trouve ». Le refus de format etait produit puis JETE a ce
        # niveau, et le partenaire lisait un message qui l'envoyait chercher un alias
        # manquant dans un fichier qui n'avait pas ete lu.
        if lookup.get("cause") != "alias_absent":
            return {"error": (
                f"Alias '{alias}' : fconfig ne permet pas de le resoudre : {lookup['error']}"),
                "alias": alias}

    consulte = table or ("fconfig.dhfd" if dhfd_path is not None else "divaltopath.cfg")
    if consulte == "aucune":
        motif = (f"Alias '{alias}' non resolu : aucune table des chemins n'a pu etre lue sur ce "
                 f"poste.")
    else:
        motif = f"Alias '{alias}' non trouve dans la table des chemins ({consulte})."
    return {
        "error": motif + " Demander le chemin au collaborateur plutot que de le deviner.",
        "alias": alias,
    }


# ----------------------------------------------------------------------------
# R-7 / R-8 -- Resolution SQL via divaltoserver.cfg, ou fconfig cle B quand les `.cfg` sont absents
# ----------------------------------------------------------------------------


def parse_divaltoserver_cfg(cfg_path: Path) -> dict:
    """R-7 : parse `<DIVA_ROOT>/sys/divaltoserver.cfg`.

    Grammaire d'une ligne (parallele de divaltopath.cfg) :
        <NAME>nom_serveur<ADDRESS>adresse<SQLPATH>chemin<COMMENT>libelle<TYPE>type<OS>os<PORT>port

    `<TYPE>` observes : `WINDOWS`, `SQL`, `XLAN`. `<SQLPATH>` peut etre vide.

    Retourne :
        {
          "servers": dict[name_lower -> {sqlpath, address, comment, type, os, port}],
          "servers_case": dict[name -> ...],   # casse preservee
          "source": str
        }
        ou {"error": str}
    """
    if not cfg_path.is_file():
        return {"error": f"divaltoserver.cfg introuvable : {cfg_path}"}

    text = cfg_path.read_text(encoding="iso-8859-1", errors="replace")

    pattern = re.compile(
        r"<NAME>([^<]*)<ADDRESS>([^<]*)<SQLPATH>([^<]*)<COMMENT>([^<]*)<TYPE>([^<]*)<OS>([^<]*)<PORT>([^<\r\n]*)",
        re.IGNORECASE,
    )

    servers = {}
    servers_case = {}
    for line in _lignes(text):
        m = pattern.search(line)
        if not m:
            continue
        name = m.group(1).strip(BLANCS)
        if not name:
            continue
        record = {
            "sqlpath": m.group(3).strip(BLANCS),
            "address": m.group(2).strip(BLANCS),
            "comment": m.group(4).strip(BLANCS),
            "type": m.group(5).strip(BLANCS),
            "os": m.group(6).strip(BLANCS),
            "port": m.group(7).strip(BLANCS),
        }
        servers[name.lower()] = record
        servers_case[name] = record

    return {"servers": servers, "servers_case": servers_case, "source": str(cfg_path)}


def tables_harmony(diva_root, fconfig_dhfd=None) -> dict:
    """La table des chemins et celle des serveurs que lit Harmony sur ce poste.

    Doc Harmony, « Fichiers de configuration des serveurs et des chemins Harmony » : les
    fichiers texte `divaltopath.cfg` et `divaltoserver.cfg` sont la solution preconisee,
    fconfig est « consideree comme obsolete », et « Lorsque ces fichiers sont presents, le
    fichier Fconfig.dhfi n'est plus utilise. Les deux fichiers doivent alors obligatoirement
    exister. » fconfig ne complete donc PAS un `.cfg` alias par alias : il sert seul, quand
    les deux `.cfg` sont absents. Le repli alias par alias resolvait un alias qu'Harmony ne
    resout pas, et masquait une erreur de parametrage.

    Rend {"mode": "cfg" | "fconfig" | "incomplet", "cfg_aliases": {}, "server_cfg": {},
          "fconfig_dhfd": <Path ou None -- non vide seulement en mode fconfig>,
          "table_chemins", "table_serveurs": <le fichier effectivement lu, ou "aucune">,
          "constats": [(severite, regle, message), ...]}
    """
    sys_dir = Path(diva_root) / "sys"
    chemins, serveurs = sys_dir / "divaltopath.cfg", sys_dir / "divaltoserver.cfg"
    res = {"cfg_aliases": {}, "server_cfg": {}, "fconfig_dhfd": None, "constats": [],
           "table_chemins": "aucune", "table_serveurs": "aucune"}
    presents = (chemins.is_file(), serveurs.is_file())
    if not any(presents):
        res["mode"] = "fconfig"
        if not fconfig_dhfd and (sys_dir / "fconfig.dhfd").is_file():
            fconfig_dhfd = sys_dir / "fconfig.dhfd"  # chemin compose, sans le registre (R-4)
        res["fconfig_dhfd"] = Path(fconfig_dhfd) if fconfig_dhfd else None
        res["constats"].append((
            "info", "R-3/R-7",
            "Ni divaltopath.cfg ni divaltoserver.cfg : Harmony lit la table des chemins et celle "
            "des serveurs dans fconfig (solution que la documentation dit obsolete)."))
        if fconfig_dhfd:
            res["table_chemins"] = res["table_serveurs"] = "fconfig.dhfd"
        else:
            res["constats"].append((
                "warning", "R-4/R-8",
                "Pas de fichier .cfg, et fconfig introuvable (ni le registre, R-5, ni "
                "<DIVA_ROOT>/sys/fconfig.dhfd) : aucun alias ni serveur ne peut etre resolu. "
                "Demander au collaborateur."))
        return res
    res["mode"] = "cfg" if all(presents) else "incomplet"
    if res["mode"] == "incomplet":
        present, absent = (chemins, serveurs) if presents[0] else (serveurs, chemins)
        res["constats"].append((
            "error", "R-3/R-7",
            f"{present.name} est present mais {absent.name} est absent : la documentation "
            f"Harmony exige les deux des que les fichiers .cfg sont utilises, et ne dit pas ce "
            f"qu'elle fait avec un seul. L'audit ne consulte pas fconfig. Parametrage a corriger."))
    for present, fichier, lire, cle, table in (
            (presents[0], chemins, parse_divaltopath_cfg, "aliases", "chemins"),
            (presents[1], serveurs, parse_divaltoserver_cfg, "servers", "serveurs")):
        if not present:
            continue
        try:
            contenu = lire(fichier).get(cle, {})
        except OSError as e:  # verrou, droits : dit, plutot qu'une trace Python
            res["constats"].append(("error", "R-3/R-7", f"{fichier.name} illisible : {e}"))
            continue
        res["cfg_aliases" if table == "chemins" else "server_cfg"] = contenu
        res["table_" + table] = fichier.name
    return res


# Enregistrement `C` d'un serveur (cle B de fconfig), positions depuis le `C`.
# Mesure sur un poste : l'octet a +70 est le type de serveur -- 4 sur les 9
# enregistrements libelles « Base de donnees », 3 sur deux autres (avec un port a +78),
# 1 sur trois serveurs de 254 octets. La position du chemin a ete etablie par une saisie
# temoin dans Harmony, relue a +172.
_C_NOM = (6, 70)
_C_TYPE = 70
_TYPE_BASE_SQL = 4
_C_CHEMIN = 172


def fconfig_sql_lookup(dhfd_path: Path, server_name: str) -> dict:
    """R-8 : cherche une base SQL declaree dans `fconfig.dhfd` (enregistrements de type `C`).

    Retourne :
      {"found": True, "sqlpath": str, "source": str}  -- `sqlpath` peut etre vide :
          l'appelant applique alors le repli `<DIVA_ROOT>/<base>/`, comme en R-7 ;
      ou {"error": str} : absente, declaree deux fois, ou enregistrement trop court
          pour porter un chemin (serveur qui n'est pas une base SQL).
    """
    enregistrements, erreur = _enregistrements_fconfig(dhfd_path, b"C")
    if erreur:
        return {"error": erreur}
    nom_lc = server_name.lower()
    trouves = [e for e in enregistrements if _champ(e, *_C_NOM).lower() == nom_lc]
    if not trouves:
        return {"error": f"'{server_name}' n'est pas declaree dans fconfig.dhfd (cle B)."}
    # Le TYPE se filtre avant le controle de doublon, comme la page le decrit : un serveur
    # qui n'est pas une base (type 3, 1) et une base du meme nom ne font pas « une base
    # declaree deux fois ».
    bases = [e for e in trouves if len(e) > _C_CHEMIN and e[_C_TYPE] == _TYPE_BASE_SQL]
    if not bases:
        e = trouves[0]
        return {"error": (
            f"'{server_name}' est declaree dans fconfig.dhfd, mais pas comme base SQL "
            f"(type {e[_C_TYPE] if len(e) > _C_TYPE else '?'}, {len(e)} octets) : "
            f"elle n'a pas de chemin de base.")}
    if len(bases) > 1:
        return {"error": (
            f"'{server_name}' est declaree {len(bases)} fois comme base dans fconfig.dhfd "
            f"(cle B) : on ne choisit pas au hasard. Demander au collaborateur la bonne "
            f"entree.")}
    return {"found": True, "sqlpath": _champ(bases[0], _C_CHEMIN),
            "source": f"{dhfd_path} (cle B)"}


_SQL_URL_RE = re.compile(r"^//([^/]+)/(.+?)/?$")

# Une variable d'environnement dans une ligne d'implicite (`/%NOM%/sources/`) : aucun mecanisme
# standard ne la remplace -- un implicite gabarit, pas un implicite utilisable.
# Un nom de variable commence par une lettre ou `_` : `%20` (espace encode dans
# un chemin) n'en est pas un. Limite connue : un octet encode qui commence par une lettre
# (`%C3%A9`) ou un `%` litteral dans un nom de dossier (`50%Client%`) passent pour une variable
# -- rares dans un implicite, et signales plutot que caches. Partage par l'audit et
# parse_implicit : une seule regle.
VARIABLE_IMPLICITE = re.compile(r"%([A-Za-z_][^%/\\\r\n]*)%")


def est_chemin_reseau(ligne: str) -> bool:
    """Une ligne `//<serveur>/<a>/<b>...` est un chemin reseau Xlan, pas une base SQL.

    Doc Harmony : « Le nom d'un fichier situe sur le reseau doit commencer par "//" suivi du
    nom du serveur ». La base SQL s'ecrit `//<hote>/<base>`, un seul segment ; des qu'il y en a
    plusieurs, c'est un dossier sur un serveur (mesure : `//<poste>/Divalto/ERP223/Objets` dans
    des implicites reels). Une ligne a un seul segment reste lue comme une base, comme avant.
    """
    s = ligne.strip(BLANCS)
    if not s.startswith("//"):
        return False
    segments = [x for x in s[2:].rstrip("/").split("/") if x]
    return len(segments) >= 3


def resolve_sql_url(
    sql_url: str,
    server_cfg: dict,
    dhfd_path: Path | None = None,
    diva_root: str | None = None,
    table: str | None = None,
) -> dict:
    """R-7 (ou R-8 quand les `.cfg` sont absents) : resout une ligne URL SQL `//host/db` du fichier implicite
    en chemin SQL absolu (dossier qui doit contenir `fhsql.dhfi/.dhfd`).

    Args :
        sql_url     : ex. `//localhost/DIVALTO_CLIENT_VX13`
        server_cfg  : dict server_name_lower -> {sqlpath, ...} (sortie de parse_divaltoserver_cfg)
        dhfd_path   : chemin de fconfig.dhfd (R-8) -- None quand les `.cfg` sont presents
                      (`tables_harmony`)
        diva_root   : DIVA_ROOT (pour le fallback SQLPATH vide -> <DIVA_ROOT>/<db>/)
        table       : fichier de la table des serveurs effectivement lu (`table_serveurs` de
                      `tables_harmony`, "aucune" si rien n'a pu etre lu) -- pour le message

    Retourne :
        {
          "resolved": str,             # chemin SQL absolu
          "source": "cfg|fconfig|fallback_diva_root",
          "host": str,
          "db": str,
          "sqlpath_raw": str           # valeur brute de SQLPATH (peut etre vide)
        }
        ou {"error": str, "host": str|None, "db": str|None}
    """
    m = _SQL_URL_RE.match(sql_url.strip(BLANCS))
    if not m:
        return {
            "error": f"URL SQL malformee : '{sql_url}' (forme attendue : //host/db)",
            "host": None,
            "db": None,
        }
    host = m.group(1).strip(BLANCS)
    db = m.group(2).strip(BLANCS)

    # R-7 : lookup dans server_cfg sur <db>
    record = server_cfg.get(db.lower()) if server_cfg else None
    if record:
        sqlpath_raw = record.get("sqlpath", "")
        if sqlpath_raw:
            return {
                "resolved": sqlpath_raw,
                "source": "cfg",
                "host": host,
                "db": db,
                "sqlpath_raw": sqlpath_raw,
            }
        # Cas particulier : SQLPATH vide -> fallback <DIVA_ROOT>/<db>/
        if diva_root:
            fallback = str(Path(diva_root) / db)
            return {
                "resolved": fallback,
                "source": "fallback_diva_root",
                "host": host,
                "db": db,
                "sqlpath_raw": "",
            }
        return {
            "error": (
                f"'{db}' est declare dans divaltoserver.cfg mais son SQLPATH est vide "
                f"et DIVA_ROOT non disponible pour le fallback <DIVA_ROOT>/{db}/."
            ),
            "host": host,
            "db": db,
        }

    # R-8 : repli sur fconfig, cle B -- meme regle de chemin vide qu'en R-7
    r8 = fconfig_sql_lookup(dhfd_path, db) if dhfd_path is not None else None
    if r8 and r8.get("found"):
        if r8["sqlpath"]:
            return {
                "resolved": r8["sqlpath"],
                "source": "fconfig",
                "host": host,
                "db": db,
                "sqlpath_raw": r8["sqlpath"],
            }
        if diva_root:
            return {
                "resolved": str(Path(diva_root) / db),
                "source": "fallback_diva_root",
                "host": host,
                "db": db,
                "sqlpath_raw": "",
            }
        return {
            "error": (
                f"'{db}' est declaree dans fconfig.dhfd (cle B) avec un chemin vide, et "
                f"DIVA_ROOT n'est pas disponible pour le repli <DIVA_ROOT>/{db}/."
            ),
            "host": host,
            "db": db,
        }

    return {
        "error": (
            (f"Serveur '{db}' non trouve dans la table des serveurs (fconfig.dhfd) : {r8['error']}"
             if r8 else
             f"Serveur '{db}' non resolu : aucune table des serveurs n'a pu etre lue sur ce "
             f"poste." if table == "aucune" else
             f"Serveur '{db}' non trouve dans la table des serveurs ({table or 'divaltoserver.cfg'}).")
            + " Demander au collaborateur le chemin SQL plutot que de le deviner."
        ),
        "host": host,
        "db": db,
    }


# ----------------------------------------------------------------------------
# R-9 -- Extraction BCONNECT depuis fhsql.dhfd (enregistrement par enregistrement)
# ----------------------------------------------------------------------------

# Pattern de la chaine BCONNECT : commence par "CONNECT DSN=" ou "BCONNECT DSN="
# suivie d'une serie de cles=valeur separees par ;
_BCONNECT_RE = re.compile(rb"B?CONNECT\s+([A-Za-z][\x20-\x7E]+)")


def parse_bconnect_from_fhsql(fhsql_dhfd_path: Path) -> dict:
    """R-9 : extrait la chaine BCONNECT de `fhsql.dhfd`, lu enregistrement par enregistrement.

    Le pattern observe est :
      BCONNECT DSN=<nom>;Description=<desc>;Trusted_Connection=<Yes|No>;
        APP=<app>;WSID=<host>;DATABASE=<base>;Encrypt=<Yes|No>;TrustServerCertificate=<Yes|No>;

    Le pattern `B?CONNECT DSN=...;...;` est cherche dans les ENREGISTREMENTS du
    `.dhfd` (`lire_enregistrements_dhfd`), en sautant ceux de type espace -- 19 dans un
    `fhsql.dhfd` mesure, probablement liberes (non verifie) : leur contenu peut etre
    perime. Mesure : la chaine vit dans un enregistrement de type `B`. Plusieurs chaines
    DISTINCTES dans les enregistrements lus : refus, on ne choisit pas au hasard.

    Retourne :
      {
        "raw_string": str,            # chaine BCONNECT complete
        "pairs": dict[str, str],      # dict des cles=valeur
        "dsn": str | None,            # raccourci sur DSN
        "database": str | None,       # raccourci sur DATABASE (override Harmony)
        "source": str
      }
      ou {"error": str} si non trouve / inaccessible / ambigu.
    """
    if not fhsql_dhfd_path.is_file():
        return {"error": f"fhsql.dhfd introuvable : {fhsql_dhfd_path}"}

    try:
        data = fhsql_dhfd_path.read_bytes()
    except OSError as e:
        return {"error": f"Lecture fhsql.dhfd echoue : {e}"}

    enregistrements = lire_enregistrements_dhfd(data)
    if enregistrements is None:
        return {
            "error": (
                f"{fhsql_dhfd_path} n'a pas le format .dhfd attendu (signature, en-tete "
                f"de {ENTETE_DHFD} octets, enregistrements [longueur][donnees]). Rien n'y "
                f"est lu au hasard : demander la chaine de connexion au collaborateur."
            )
        }
    trouvees = []
    for enregistrement in enregistrements:
        if enregistrement[:1] == b" ":
            continue
        trouve = _BCONNECT_RE.search(enregistrement)
        if trouve:
            trouvees.append(trouve)
    if not trouvees:
        return {
            "error": (
                f"Pattern 'BCONNECT' ou 'CONNECT DSN=' introuvable dans "
                f"{fhsql_dhfd_path}. Verifier que ce fichier est bien un "
                f"fhsql.dhfd Divalto, ou demander au collaborateur."
            )
        }
    # Le garde-fou de la page : plusieurs chaines DISTINCTES -> on ne choisit pas. Le code
    # prenait la premiere ; deux fois la meme chaine n'est pas une ambiguite.
    distinctes = {t.group(1).strip() for t in trouvees}
    if len(distinctes) > 1:
        return {
            "error": (
                f"{len(distinctes)} chaines BCONNECT distinctes dans {fhsql_dhfd_path} : "
                f"on ne choisit pas au hasard. Demander au collaborateur la connexion "
                f"utilisee."
            )
        }
    m = trouvees[0]

    # Decode le segment trouve, strip les bytes de fin (espaces, control chars)
    raw = m.group(1).decode("iso-8859-1", errors="replace").strip()
    # Tronquer apres le dernier ';' visible (apres c'est typiquement du padding)
    if ";" in raw:
        # Garder jusqu'au dernier ';' inclus
        last_semi = raw.rfind(";")
        # Verifier qu'on n'inclut pas trop -- si apres le dernier ';' il y a moins de 5 chars
        # et pas de '=', tronquer
        tail = raw[last_semi + 1:].strip()
        if tail and "=" not in tail:
            raw = raw[: last_semi + 1]

    # Parser les paires cle=valeur (separateur ';')
    pairs = {}
    for part in raw.split(";"):
        part = part.strip()
        if not part or "=" not in part:
            continue
        key, _, value = part.partition("=")
        pairs[key.strip()] = value.strip()

    # Les cles d'une chaine ODBC ne dependent pas de la casse : `Database=` ou `dsn=` valent
    # `DATABASE=` et `DSN=`. Les lire en casse exacte perdait le DSN (R-10 sautee) ou la base
    # d'override, sans rien signaler.
    par_cle = {k.lower(): v for k, v in pairs.items()}
    return {
        "raw_string": raw,
        "pairs": pairs,
        "dsn": par_cle.get("dsn"),
        "database": par_cle.get("database"),
        "source": str(fhsql_dhfd_path),
    }


# ----------------------------------------------------------------------------
# R-10 -- Lecture DSN ODBC dans le registre Windows
# ----------------------------------------------------------------------------

# Cles registre ODBC, dans l'ordre d'essai
_ODBC_REGISTRY_PATHS = [
    # (root_key, subkey_template, bitness, scope)
    # L'etiquette est la CLE du resultat (`result["32bit"]`) : `"32-bit"` faisait
    # planter tout DSN trouve (KeyError). C'etait atteint des que R-7 -- la source
    # primaire, divaltoserver.cfg -- ou R-8 resolvait une base dont le DSN existe :
    # l'audit complet plantait sur le chemin nominal (mesure par un poste simule).
    ("HKLM", r"SOFTWARE\WOW6432Node\ODBC\ODBC.INI\{}", "32bit", "system"),
    ("HKLM", r"SOFTWARE\ODBC\ODBC.INI\{}", "64bit", "system"),
    ("HKCU", r"SOFTWARE\WOW6432Node\ODBC\ODBC.INI\{}", "32bit", "user"),
    ("HKCU", r"SOFTWARE\ODBC\ODBC.INI\{}", "64bit", "user"),
]


def read_odbc_dsn(dsn_name: str) -> dict:
    """R-10 : lit la configuration d'un DSN ODBC dans le registre Windows.

    Essaye les 4 emplacements possibles (System/User x 32/64 bit) et retourne
    les valeurs trouvees, en separant 32-bit et 64-bit. Tolere les DSN absents
    sur l'un des deux bitness.

    Conformite P-C (discipline registre, liste blanche) : enumere les valeurs
    UNIQUEMENT sous la cle DSN ciblee `\\ODBC\\ODBC.INI\\<DSN>` (4 vues).
    N'explore PAS les autres branches de `\\ODBC\\` (drivers, ODBCINST.INI,
    autres DSN non cibles). L'enumeration locale via `winreg.EnumValue` reste
    dans le perimetre admis -- toutes les valeurs sous la cle DSN font partie
    de la configuration ODBC standard.

    Retourne :
      {
        "dsn": str,
        "32bit": dict | None,    # {Driver, Server, Database, Trusted_Connection, Encrypt, ...} ou None
        "64bit": dict | None,
        "sources": list[str]     # cles registre effectivement trouvees
      }
      ou {"error": str} si winreg non dispo OU DSN introuvable dans les 4 cles.

    Hygiene credentials : si `PWD` est present dans une entree, sa valeur est
    redactee dans le retour (`<REDACTED>`).
    """
    if not _HAS_WINREG:
        return {
            "error": (
                "Module winreg non disponible (OS non-Windows). Demander "
                "au collaborateur les valeurs du DSN ODBC."
            )
        }

    result = {"dsn": dsn_name, "32bit": None, "64bit": None, "sources": []}

    for root_name, subkey_tmpl, bitness, scope in _ODBC_REGISTRY_PATHS:
        root = winreg.HKEY_LOCAL_MACHINE if root_name == "HKLM" else winreg.HKEY_CURRENT_USER
        subkey = subkey_tmpl.format(dsn_name)
        try:
            with winreg.OpenKey(root, subkey) as key:
                values = {}
                i = 0
                while True:
                    try:
                        name, value, _vtype = winreg.EnumValue(key, i)
                    except OSError:
                        break
                    # Redaction credentials
                    if name.upper() in ("PWD", "PASSWORD"):
                        value = "<REDACTED>"
                    values[name] = value
                    i += 1
                # Garder la 1ere occurrence par bitness (System prime sur User)
                if result[bitness] is None:
                    result[bitness] = values
                    result["sources"].append(f"{root_name}\\{subkey} ({scope}, {bitness})")
        except FileNotFoundError:
            continue
        except OSError:
            continue

    if result["32bit"] is None and result["64bit"] is None:
        return {
            "error": (
                f"DSN '{dsn_name}' introuvable dans le registre (4 emplacements "
                f"testes : HKLM/HKCU x 32/64). Verifier que le DSN existe, ou demander ses valeurs au collaborateur."
            )
        }

    return result


# ----------------------------------------------------------------------------
# R-11 -- Parsing implicite.xml + connexions.xml (porte ADO.NET)
# ----------------------------------------------------------------------------


def parse_implicit_xml_companion(implicit_path: Path) -> dict:
    """R-11 partie 1 : parse le compagnon XML du fichier implicite.

    Le compagnon est `<implicite>.xml` (meme repertoire, meme basename, ext .xml).
    Contient le mapping alias_applicatif -> nom_connexion_logique.

    Forme attendue (xml namespace `urn:implicites-schema`) :
      <implicites xmlns="urn:implicites-schema">
        <implicite nom="<alias>" connexion="<nom_connexion>" />
      </implicites>

    Retourne :
      {
        "xml_path": str,
        "mappings": dict[alias -> connexion_logique],
        "source": str
      }
      ou {"error": str} si absent ou malforme.
    """
    xml_path = implicit_path.with_suffix(".xml")
    if not xml_path.is_file():
        return {
            "error": (
                f"Compagnon XML '{xml_path.name}' introuvable a cote du fichier "
                f"implicite. Porte ADO.NET non resolue. Verifier le nom du compagnon avec le collaborateur."
            )
        }

    try:
        text = xml_path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        try:
            text = xml_path.read_text(encoding="iso-8859-1")
        except OSError as e:
            return {"error": f"Lecture {xml_path} echoue : {e}"}

    # Parse XML naive (regex) -- evite import xml.etree pour rester leger
    mappings = {}
    pattern = re.compile(
        r'<implicite\s+nom="([^"]+)"\s+connexion="([^"]+)"\s*/?>',
        re.IGNORECASE,
    )
    for m in pattern.finditer(text):
        mappings[m.group(1)] = m.group(2)

    if not mappings:
        return {
            "error": (
                f"Aucun mapping <implicite nom=... connexion=... /> trouve dans "
                f"{xml_path}. Format inattendu ou fichier vide. "
                f"Demander confirmation au collaborateur."
            ),
            "xml_path": str(xml_path),
        }

    return {"xml_path": str(xml_path), "mappings": mappings, "source": str(xml_path)}


def parse_connexions_xml(connexions_path: Path, target_connexion: str = None) -> dict:
    """R-11 partie 2 : parse `<DIVA_ROOT>/sys/connexions.xml` et extrait les
    connexions logiques avec leur chaine ADO.NET.

    Args :
        connexions_path  : chemin de `connexions.xml`
        target_connexion : (optionnel) nom de connexion specifique a extraire ;
                           si fourni, retourne uniquement cette connexion

    Retourne :
      {
        "connexions": dict[nom_connexion -> {type, nomBase, chaineDeConnexion, ...}],
        "source": str
      }
      ou (avec target_connexion) :
      {
        "connexion": {type, nomBase, chaineDeConnexion, ...} | None,
        "source": str
      }
      ou {"error": str} si fichier absent ou aucune connexion trouvee.

    Hygiene credentials : `Password=`, `pwd=` redactes en `<REDACTED>` dans
    le champ `chaineDeConnexion`.
    """
    if not connexions_path.is_file():
        return {"error": f"connexions.xml introuvable : {connexions_path}"}

    try:
        text = connexions_path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        try:
            text = connexions_path.read_text(encoding="iso-8859-1")
        except OSError as e:
            return {"error": f"Lecture {connexions_path} echoue : {e}"}

    connexions = {}
    # Pattern d'un bloc <connexion nom="X">...</connexion>
    block_re = re.compile(
        r'<connexion\s+nom="([^"]+)"\s*>(.*?)</connexion>',
        re.DOTALL | re.IGNORECASE,
    )

    def _extract_tag(body: str, tag: str) -> str | None:
        m = re.search(rf"<{tag}>(.*?)</{tag}>", body, re.DOTALL | re.IGNORECASE)
        return m.group(1).strip() if m else None

    def _redact(s: str | None) -> str | None:
        if not s:
            return s
        # Redaction simple : Password=...; / pwd=...; (case insensitive)
        s = re.sub(r"(?i)(Password|pwd)\s*=\s*[^;]+", r"\1=<REDACTED>", s)
        return s

    for m in block_re.finditer(text):
        nom = m.group(1)
        body = m.group(2)
        chaine = _extract_tag(body, "chaineDeConnexion")
        # Tente d'extraire la "Database" de la chaine ADO.NET
        database = None
        if chaine:
            db_m = re.search(
                r"(?i)(?:Initial\s+Catalog|Database)\s*=\s*([^;]+)", chaine
            )
            if db_m:
                database = db_m.group(1).strip()
        # Serveur\instance de la chaine ADO.NET. La ligne `//<hote>/<base>` de l'implicite ne
        # porte pas l'instance : sur un poste en instance nommee, `sqlcmd -S <hote>` echoue
        # alors que la base repond (#1007).
        data_source = None
        if chaine:
            ds_m = re.search(
                r"(?i)(?:^|;)\s*(?:Data\s+Source|Server|Address|Addr|Network\s+Address)\s*=\s*([^;]+)",
                chaine,
            )
            if ds_m:
                data_source = ds_m.group(1).strip()
        connexions[nom] = {
            "type": _extract_tag(body, "type"),
            "nomBase": _extract_tag(body, "nomBase"),
            "chaineDeConnexion": _redact(chaine),
            "database": database,
            "data_source": data_source,
            "harmonyShareServer": _extract_tag(body, "harmonyShareServer"),
            "logSql": _extract_tag(body, "logSql"),
        }

    if not connexions:
        return {
            "error": (
                f"Aucune <connexion nom=... > trouvee dans {connexions_path}. "
                f"Format inattendu ou fichier vide. "
                f"Demander confirmation au collaborateur."
            ),
            "source": str(connexions_path),
        }

    if target_connexion:
        # Lookup case-insensitive
        match = next(
            (v for k, v in connexions.items() if k.lower() == target_connexion.lower()),
            None,
        )
        return {"connexion": match, "source": str(connexions_path)}

    return {"connexions": connexions, "source": str(connexions_path)}


# ----------------------------------------------------------------------------
# Cross-check : base_effective Harmony vs ADO.NET (synthese R-9, R-10, R-11)
# ----------------------------------------------------------------------------


def compute_effective_databases(
    bconnect: dict | None,
    odbc: dict | None,
    ado_net: dict | None,
) -> dict:
    """Synthese cross-portes pour produire les findings de coherence transverse.

    Applique la regle d'override BCONNECT : `base_effective_Harmony` =
    `BCONNECT[DATABASE]` si present, sinon `ODBC_registry[Database]`. Compare
    avec `base_effective_ADO_NET` (chaine ADO.NET de connexions.xml) et produit
    les findings Cas A (warning) vs Cas B (error).

    Args :
        bconnect : sortie de parse_bconnect_from_fhsql() ou None / {"error":...}
        odbc     : sortie de read_odbc_dsn() ou None / {"error":...}
        ado_net  : dict de la connexion ADO.NET (sortie de
                   parse_connexions_xml(..., target_connexion=...)) ou None

    Retourne :
      {
        "base_effective_Harmony_32": str | None,
        "base_effective_Harmony_64": str | None,
        "base_effective_ADO_NET":     str | None,
        "connexions": {"harmony": {...} | None, "ado_net": {...} | None},
                      # chacune {serveur_instance, base, usage, sqlcmd} : contrat de session
        "harmony_uses_override":      bool,    # True si BCONNECT DATABASE override le registre
        "findings": list[dict]                  # [{severity, rule, message, ...}, ...]
      }
    """
    findings = []
    bconnect_db = None
    odbc_32_db = None
    odbc_64_db = None
    ado_db = None

    if bconnect and "pairs" in bconnect:
        bconnect_db = bconnect.get("database")
    if odbc and not odbc.get("error"):
        if odbc.get("32bit"):
            odbc_32_db = odbc["32bit"].get("Database")
        if odbc.get("64bit"):
            odbc_64_db = odbc["64bit"].get("Database")
    if ado_net and "connexion" in ado_net and ado_net["connexion"]:
        ado_db = ado_net["connexion"].get("database")

    harmony_uses_override = bconnect_db is not None

    # base_effective_Harmony : override BCONNECT prime, sinon registre par bitness
    effective_32 = bconnect_db if bconnect_db else odbc_32_db
    effective_64 = bconnect_db if bconnect_db else odbc_64_db

    # Cas A -- registre 32/64 divergent mais override identique
    if (
        odbc_32_db is not None
        and odbc_64_db is not None
        and odbc_32_db != odbc_64_db
    ):
        if bconnect_db is not None:
            # Override identique -> warning (cas A)
            findings.append({
                "severity": "warning",
                "rule": "coherence-bitness-bconnect-override",
                "message": (
                    f"Registre ODBC divergent 32-bit/64-bit sur Database "
                    f"(32-bit='{odbc_32_db}', 64-bit='{odbc_64_db}') mais BCONNECT "
                    f"override les deux a '{bconnect_db}'. Configuration fonctionnelle "
                    f"mais inhabituelle -- le registre 64-bit est ignore au runtime."
                ),
                "odbc_32bit_database": odbc_32_db,
                "odbc_64bit_database": odbc_64_db,
                "bconnect_database": bconnect_db,
            })
        else:
            # Pas d'override -> les 2 bitness vraiment divergent (Harmony 32 vs 64)
            findings.append({
                "severity": "error",
                "rule": "coherence-bitness-no-override",
                "message": (
                    f"Registre ODBC divergent 32-bit/64-bit sur Database "
                    f"(32-bit='{odbc_32_db}', 64-bit='{odbc_64_db}') et BCONNECT ne "
                    f"contient pas de DATABASE override. Harmony 32 vs 64 pointent "
                    f"sur des bases differentes -- bug latent selon le bitness de l'outil."
                ),
                "odbc_32bit_database": odbc_32_db,
                "odbc_64bit_database": odbc_64_db,
            })

    # Cas B -- Harmony vs ADO.NET divergent
    if effective_32 is not None and ado_db is not None and effective_32 != ado_db:
        findings.append({
            "severity": "error",
            "rule": "coherence-harmony-adonet",
            "message": (
                f"Vraie incoherence cross-portes : base_effective_Harmony (32-bit)="
                f"'{effective_32}' != base_effective_ADO_NET='{ado_db}'. Les deux "
                f"portes pointent sur des bases differentes -- toute operation qui "
                f"utilise les deux portes en sequence cassera (typique : creation via "
                f"Harmony puis lecture via RecordSql)."
            ),
            "base_effective_Harmony_32": effective_32,
            "base_effective_ADO_NET": ado_db,
        })
    if (
        effective_64 is not None
        and ado_db is not None
        and effective_64 != ado_db
        and effective_64 != effective_32  # eviter doublon avec ligne precedente
    ):
        findings.append({
            "severity": "error",
            "rule": "coherence-harmony-adonet",
            "message": (
                f"Vraie incoherence cross-portes : base_effective_Harmony (64-bit)="
                f"'{effective_64}' != base_effective_ADO_NET='{ado_db}'."
            ),
            "base_effective_Harmony_64": effective_64,
            "base_effective_ADO_NET": ado_db,
        })

    # Serveur\instance de chaque porte (#1007). Seuls la chaine BCONNECT, le DSN ODBC et la
    # chaine ADO.NET le portent ; l'hote de la ligne `//<hote>/<base>` de l'implicite, non.
    bconnect_pairs = {}
    if bconnect and "pairs" in bconnect:
        bconnect_pairs = {k.lower(): v for k, v in bconnect["pairs"].items()}
    bconnect_srv = bconnect_pairs.get("server") or bconnect_pairs.get("data source")
    odbc_32 = odbc_64 = {}
    if odbc and not odbc.get("error"):
        odbc_32 = odbc.get("32bit") or {}
        odbc_64 = odbc.get("64bit") or {}
    srv_32 = bconnect_srv or odbc_32.get("Server")
    srv_64 = bconnect_srv or odbc_64.get("Server")
    ado_cnx = (ado_net or {}).get("connexion") or {}
    ado_srv = ado_cnx.get("data_source")

    # Meme instance ecrite autrement (`localhost\X` / `POSTE\X`) ou deux instances : la comparaison
    # de chaines ne tranche pas, d'ou un avertissement et non une erreur.
    for etiquette, srv in (("32 bits", srv_32), ("64 bits", srv_64)):
        if srv and ado_srv and srv.strip().lower() != ado_srv.strip().lower():
            findings.append({
                "severity": "warning",
                "rule": "coherence-instance-harmony-adonet",
                "message": (
                    f"Serveur\\instance different entre les portes : Harmony ({etiquette})="
                    f"'{srv}', ADO.NET='{ado_srv}'. Meme instance ecrite autrement "
                    f"(`localhost` ou nom du poste) ou deux instances : a confirmer avec le "
                    f"collaborateur avant toute requete."
                ),
                "serveur_Harmony": srv,
                "serveur_ADO_NET": ado_srv,
            })
            break

    def _windows(texte):
        return bool(re.search(r"(?i)(Trusted_Connection|Integrated\s+Security)\s*=\s*(yes|true|sspi)",
                              texte or ""))

    def _porte(serveur, base, windows, usage):
        if not serveur and not base:
            return None
        auth = "-E" if windows else '-U "<User Id>"'
        return {
            "serveur_instance": serveur,
            "base": base,
            "usage": usage,
            # Recette de joignabilite R-12, a transmettre au collaborateur ; jamais de mot de passe.
            "sqlcmd": (f'sqlcmd -S "{serveur}" -d "{base}" {auth} -l 5 -Q "SELECT 1"'
                       if serveur and base else None),
        }

    harmony_windows = _windows(";".join(f"{k}={v}" for k, v in bconnect_pairs.items())) or \
        str(odbc_32.get("Trusted_Connection") or odbc_64.get("Trusted_Connection") or "").lower() in ("yes", "true")
    # Contrat de session : une connexion PAR PORTE, chacune avec son usage. La synchro passe par
    # la porte Harmony, les RecordSql par la porte ADO.NET : quand elles divergent, chaque
    # consommateur prend la sienne (constat ci-dessus).
    connexions = {
        "harmony": _porte(srv_32 or srv_64, effective_32 or effective_64, harmony_windows,
                          "synchronisation du schema et programmes Harmony (DSN du fhsql)"),
        "ado_net": _porte(ado_srv, ado_db, _windows(ado_cnx.get("chaineDeConnexion")),
                          "RecordSql et requetes de lecture"),
    }

    return {
        "base_effective_Harmony_32": effective_32,
        "base_effective_Harmony_64": effective_64,
        "base_effective_ADO_NET": ado_db,
        "connexions": connexions,
        "harmony_uses_override": harmony_uses_override,
        "findings": findings,
    }


# Mini-CLI de test/debug
if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    import argparse
    import json

    p = argparse.ArgumentParser(description="Test du module de resolution harmony (debug)")
    p.add_argument("--harmony-path", help="Chemin harmony a resoudre (ex: /specifs/X/fichiers/)")
    p.add_argument("--discover", action="store_true", help="Decouvrir la racine d'installation Divalto dans le registre Windows")
    args = p.parse_args()

    if args.discover:
        json.dump(discover_diva_root(), sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
    elif args.harmony_path:
        info = discover_diva_root()
        if "error" in info:
            print(json.dumps(info, indent=2, ensure_ascii=False))
            sys.exit(2)
        diva_root = info["diva_root"]
        tables = tables_harmony(diva_root, info.get("fconfig_dhfd"))
        for sev, regle, msg in tables["constats"]:
            print(f"{sev} {regle} : {msg}", file=sys.stderr)
        result = resolve_harmony_path(args.harmony_path, tables["cfg_aliases"],
                                      tables["fconfig_dhfd"], diva_root,
                                      table=tables["table_chemins"])
        json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
    else:
        p.print_help()
