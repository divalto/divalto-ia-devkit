#!/usr/bin/env python3
"""Compile un projet Divalto reel (`.dhpt`) via xwin7 en contournant le piege
d'encodage des profils avec accent (`developpement` avec `\xe9`).

Probleme adresse :
  Passer un profil accentue (`developpement`) en argument direct depuis
  PowerShell echoue silencieusement : la session PowerShell 5.1 stocke les
  chaines en UTF-16 LE, la conversion vers les arguments natifs ne preserve
  pas l'octet 0xe9 attendu par xwin7 (qui compare en ISO-8859-1). Resultat :
  ExitCode=1, log absent, friction ~20 min par tentative.

Solution :
  Generer un script .ps1 **en ISO-8859-1 + CRLF** qui contient le nom de
  profil litteral (`-profile "d\xe9veloppement"`), puis l'executer via
  l'operateur d'appel `powershell -NoProfile -Command "& '<script.ps1>'"`
  (PAS `-ExecutionPolicy Bypass -File` -- cf. #217 dans le corps, et la
  strategie d'execution qu'il requiert). xwin7 recoit alors le profil en ISO-8859-1 natif
  et matche correctement.

Equivalent fonctionnel de `generate_harness.py` mais pour des projets
**reels** (pas des harnesses standalone) : le `.dhpt` cible existe deja,
on ne genere pas de structure mini-projet, on se contente d'orchestrer
l'appel xwin7 et le parsing du rapport.

Usage :
    py compile_project.py --project "<dhpt>" --profile "<PROFIL>" \\
        --log-path "<log.txt>"
    py compile_project.py --project "<dhpt>" --profile "<PROFIL>" \\
        --log-path "<log.txt>" --action buildall
    py compile_project.py --project "<dhpt>" --profile "<PROFIL>" \\
        --log-path "<log.txt>" --sousproject "<dhps>"
    py compile_project.py --project "<dhpt>" --profile "<PROFIL>" \\
        --log-path "<log.txt>" --sousproject "<dhps>" --source "<file.dhsf>"
    py compile_project.py --project "<dhpt>" --profile "<PROFIL>" \\
        --log-path "<log.txt>" --no-execute   # debug : genere le .ps1 sans le lancer
    py compile_project.py --project "<dhpt>" --list-profiles        # lire les [profil]
    py compile_project.py --project "<dhpt>" --declarations <fichier>  # qui le declare (#622)
    py compile_project.py --all-projects "<repertoire>" --profile "<PROFIL>" \\
        --log-dir "<repertoire des rapports>" [--order "<x.dhpt>"] [--action buildall]
(`<PROFIL>` : un nom lu dans les [profil] du .dhpt, jamais presume -- #355.)
Un profil de production (`environnement="Production"`) est refuse sans --confirm-production,
que seul le collaborateur autorise, apres avoir vu le repertoire objet vise.
--all-projects : surcharges et projets specifiques du repertoire, l'un apres l'autre, projets
standard ecartes ; sortie {ordre, ecartes, projets[], arret_apres, non_lances, success}.

Sortie JSON (stdout) :
    {
        "ps1_script": "<chemin>",
        "ps1_deplace": "<raison>",           # present si le .ps1 n'est PAS pose a cote du log :
                                             # son chemin aurait atteint 260 caracteres, seuil
                                             # au-dela duquel PowerShell refuse de le charger
        "log_file": "<chemin>",              # le log RELU sur le disque apres la compilation
                                             # (xwin7 ecrit son nom en minuscules, #1021) ;
                                             # sans fichier ou avec --no-execute : le chemin demande
        "log_file_demande": "<chemin>",      # le chemin demande, s'il differe de log_file
        "action": "build|buildall",
        "executed": true|false,              # le .ps1 a-t-il ete lance (false : --no-execute)
        "exit_code": <int>|null,             # code de sortie de XWIN7 ; null s'il n'a pas demarre
                                             # ou si le .ps1 n'a rien rapporte
        "powershell_exit_code": <int>,       # code du .ps1 lui-meme (1 : Start-Process sans
                                             # processus ; 0 : .ps1 refuse sans rien executer)
        "powershell_stdout": "...",          # sortie du .ps1 (ExitCode: <n>, ou le marqueur)
        "powershell_stderr": "...",          # erreurs PowerShell (Start-Process, strategie...)
        "xwin7_demarre": true|false|null,    # lu dans la sortie du .ps1 ;
                                             # null = le .ps1 n'a rien rapporte (non mesure)
        "log_present": true|false,           # un fichier est-il au bout de -output ?
        "log_perime": true|false,            # ce fichier date-t-il d'AVANT le lancement, sans
                                             # avoir ete reecrit ?
        "success": true|false,               # si executed
        "summary": {erreurs, warnings, ...}, # si le log est celui de cette compilation
        "errors": [...],
        "compiled_files": [...],             # perimetre reellement compile (#892)
        "compiled_files_count": <int>,
        ...                                  # + TOUTE autre cle de parse_compilation (info_*,
                                             #   other_errors, log_vide...), sauf file/warnings
        "parser_error": "<message>",         # si non parsable : message REEL du parseur (#355)
        "error_hint": "<conduite a tenir>",  # si echec sans rapport exploitable
        "stdout_path": "<chemin>",           # capture stdout xwin7
        "stderr_path": "<chemin>"            # capture stderr xwin7
    }

Verdict : DELEGUE a parse_compilation.parse_report (regle unique --).
Refuse le succes sur « a jour » + « N ERREUR(S) autre(s) » (#310), detecte les builds
interrompus/abandonnes (#236), traite [TOTAL_ERRORS] en 1re classe.
Le verdict ne vient JAMAIS de l'exit code (#1015) : xwin7 peut mourir en fin de processus
(AccessViolation, exit code 3) sans invalider la compilation.

Le rapport doit etre celui de CETTE compilation, ecrit par xwin7. Un fichier laisse a
l'emplacement du log par une passe precedente, et que la compilation n'a pas reecrit, n'est
jamais lu comme son resultat : `log_perime: true`, `success: false`. Et un succes exige que
xwin7 ait demarre (`xwin7_demarre: true`) -- `false` ou `null` (non mesure) : jamais un
succes, meme avec un rapport frais (il peut venir d'un tiers). On compare le fichier a
lui-meme -- empreinte (date, taille) avant et apres le lancement -- et non a l'horloge du
poste, qui peut differer de celle d'un partage.
Limite NON MESUREE : un xwin7 qui n'ecrirait que l'en-tete `[TOTAL_ERRORS]0` de son rapport
puis mourrait donnerait un succes (le code de crash est ignore, #1015). Forme jamais
observee ; la reproduire demanderait de tuer un xwin7, ce que ce skill interdit.

Exit codes :
    0 = compilation reussie (0 erreur, aucune anomalie -- verdict parse_compilation)
    1 = erreurs de compilation / build incomplet OU erreur utilisateur (input invalide)
    2 = erreur interne (parsing rapport echoue, etc.)
    3 = .ps1 genere mais non execute (--no-execute)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

# Module frere (meme skill, meme dossier scripts/) : compile_project DELEGUE le verdict
# (success/errors/build_incomplet) a la regle UNIQUE de parse_compilation.
# Evite la logique inline divergente qui reproduisait le faux positif #310.
import parse_compilation


DEFAULT_XWIN7_PATH = r"C:\divalto\sys\xwin7.exe"
VALID_ACTIONS = ("build", "buildall")

# Ecrit par le .ps1 quand Start-Process n'a rendu aucun processus (xwin7 introuvable, ou
# lancement refuse) : sans lui, `exit $proc.ExitCode` sur un $proc nul sortait en 0.
MARQUEUR_NON_DEMARRE = "XWIN7_NON_DEMARRE"
_EXITCODE_RE = re.compile(r"^ExitCode:\s*(-?\d*)\s*$", re.MULTILINE)

# PowerShell refuse de charger un .ps1 local dont le CHEMIN fait 260 caracteres ou plus, avec
# le message trompeur « n'est pas signe numeriquement » (mesure du 2026-09-30, memes appel et
# meme shell que ce script, un .ps1 d'une ligne : 259 caracteres -> charge, 260 -> refuse).
# Le .ps1 etant pose par defaut a cote du log, un dossier de logs profond suffisait a le faire
# refuser -- et l'echec s'attribuait a la strategie d'execution ou a l'antivirus.
LIMITE_CHEMIN_PS1 = 260

# Cles de parse_compilation que compile_project ne reprend PAS. Toutes les autres
# remontent, y compris celles qu'une version future du parseur ajoutera : une liste
# blanche jetait les constats consultatifs (info_*) et `log_vide`.
#   - file     : le chemin tel que le parseur l'a ouvert (RESOLU) ; `log_file` porte
#                celui que le partenaire a tape (#1021) ;
#   - warnings : volumineux ; leur nombre est dans `summary.warnings`, leur detail dans
#                `parse_compilation.py --path <log_file>`.
CLES_PARSEUR_NON_REMONTEES = ("file", "warnings")


def _lignes(texte):
    """Lignes coupees sur LF (CRLF compris) seulement, comme l'outil de lecture et Grep les
    numerotent. str.splitlines() coupe aussi sur 0x85 -- une ellipse saisie sous Windows dans un
    commentaire --, 0x0B, 0x0C, 0x1C a 0x1E et un CR nu : la suite d'un commentaire passait pour
    du code, et les numeros de ligne qui suivent etaient decales (#746)."""
    lignes = texte.replace("\r\n", "\n").split("\n")
    if lignes and lignes[-1] == "":
        lignes.pop()
    return lignes


def _ps_quote(valeur: str) -> str:
    """Echappe une valeur placee entre apostrophes dans le .ps1 (`'` -> `''`).

    Un chemin de partenaire peut porter une apostrophe (« Projets d'integration ») : non
    echappee, elle coupait la chaine -- le .ps1 ne s'analysait plus, ou Start-Process
    recevait des arguments tronques, et xwin7 ne demarrait pas.
    """
    return valeur.replace("'", "''")


def lire_demarrage(ps_stdout: str) -> bool | None:
    """xwin7 a-t-il demarre ? Lu dans la sortie du .ps1 genere par ce script.

    True  : une ligne `ExitCode: <n>` -- Start-Process a rendu un processus, qui s'est termine ;
    False : le marqueur MARQUEUR_NON_DEMARRE -- Start-Process n'a rendu aucun processus ;
    None  : ni l'un ni l'autre -- le .ps1 n'a rien rapporte (refuse par la strategie
            d'execution, bloque par un antivirus...). NON MESURE : on ne l'invente pas.
    """
    ps_stdout = ps_stdout or ""
    if MARQUEUR_NON_DEMARRE in ps_stdout:
        return False
    if _EXITCODE_RE.search(ps_stdout):
        return True
    return None


def empreinte(path: Path):
    """(date de modification en ns, taille) du fichier, ou None s'il n'existe pas."""
    try:
        st = path.stat()
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size)


def succes_final(succes_du_rapport: bool, demarre: bool | None) -> bool:
    """Un succes exige les DEUX preuves : le rapport de CETTE compilation dit succes, ET
    xwin7 a demarre (lu dans la sortie du .ps1). `demarre` a None -- le .ps1 n'a rien
    rapporte -- n'est pas une preuve : un rapport frais sans xwin7 connu peut venir d'un
    tiers. Non mesure, donc jamais un succes."""
    return bool(succes_du_rapport) and demarre is True


def nom_sur_disque(path: Path) -> str | None:
    """Le chemin du fichier tel qu'il est ECRIT sur le disque (casse comprise), relu ; None
    s'il n'existe pas. #1021 : xwin7 ecrit le nom du log en minuscules (mesure du
    2026-09-29 : `Casse_Test.txt` demande -> `casse_test.txt` sur le disque) -- le nom a
    rendre est celui-la, pas la saisie : sur un partage sensible a la casse, la saisie ne
    designe aucun fichier."""
    try:
        if not path.is_file():
            return None
        return os.path.realpath(path)
    except OSError:
        return None


def reserver_nom(dossier: Path, ts: str) -> str:
    """Reserve, par une creation exclusive, le nom du `.ps1` dans `dossier` ; rend son nom sans
    extension. Deux lancements dans la meme seconde vers le meme dossier obtenaient le meme
    `compile_project_<horodatage>.ps1` et les memes captures : le second ecrasait les traces du
    premier. Le nom ordinaire ne change pas (sa longueur compte, cf. LIMITE_CHEMIN_PS1) ; en cas
    de collision seulement, un suffixe `_2`, `_3`..."""
    for n in range(1, 100):
        nom = "compile_project_%s%s" % (ts, "" if n == 1 else "_%d" % n)
        try:
            os.close(os.open(str(dossier / (nom + ".ps1")), os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return nom
        except FileExistsError:
            continue
    raise RuntimeError("99 scripts compile_project_%s*.ps1 deja presents dans %s" % (ts, dossier))


def write_iso(path: Path, content: str) -> None:
    """Ecrit un fichier en ISO-8859-1 + CRLF.

    Critique pour le `.ps1` : sans cette discipline, le nom de profil accentue
    passe en argument echoue.
    """
    content = content.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n")
    if content and not content.endswith("\r\n"):
        content += "\r\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode("iso-8859-1"))


def resolve_user(cli_user: str | None, dhpt_util: str | None = None) -> str | None:
    """Ordre de fallback (#235) : --user > util= du .dhpt > X_USER > USERNAME.

    #235 : l'ancien ordre ignorait le champ `util="..."` declare dans le .dhpt et
    tombait directement sur USERNAME Windows -> 1re compilation sous le mauvais
    utilisateur Harmony. Le `util=` du projet passe donc AVANT les fallbacks poste.
    Avertit si le user retenu differe du util= declare. Si tout est vide, retourne
    None et alerte (xwin7 risque le crash ExitCode -805306369, corruption des objets).
    """
    if cli_user:
        if dhpt_util and cli_user.strip().lower() != dhpt_util.strip().lower():
            print(f"  WARN: --user={cli_user} differe de util=\"{dhpt_util}\" declare dans le .dhpt (#235).",
                  file=sys.stderr)
        return cli_user
    if dhpt_util:
        return dhpt_util  # voie declarative du projet, avant les fallbacks poste
    env_user = os.environ.get("X_USER", "").strip()
    if env_user:
        return None  # xwin7 lira X_USER directement, ne pas passer -user
    fallback = os.environ.get("USERNAME", "").strip() or None
    if fallback:
        print(
            f"  INFO: ni --user, ni util= du .dhpt, ni X_USER -- fallback sur USERNAME={fallback}. "
            f"Verifier que c'est bien l'utilisateur Harmony attendu (#235).",
            file=sys.stderr,
        )
        return fallback
    print(
        "  WARN: ni --user, ni util=, ni X_USER, ni USERNAME -- xwin7 risque de crasher (ExitCode -805306369).",
        file=sys.stderr,
    )
    return None


def parse_util(dhpt_path: Path) -> str | None:
    """Lit le champ `util="..."` du .dhpt (utilisateur Harmony declare du projet). #235."""
    try:
        text = dhpt_path.read_text(encoding="iso-8859-1", errors="replace")
    except OSError:
        return None
    for raw in _lignes(text):
        s = raw.strip()
        if s.lower().startswith("util="):
            val = s[5:].split(",", 1)[0].strip().strip('"')
            if val:
                return val
    return None


def generate_ps1(
    xwin7_path: str,
    action: str,
    project: str,
    profile: str,
    log_path: str,
    stdout_path: str,
    stderr_path: str,
    user: str | None = None,
    sousproject: str | None = None,
    source_basename: str | None = None,
) -> str:
    """Construit le contenu PowerShell qui lance xwin7 avec le profil accentue.

    Pieces critiques :
    - Le `.ps1` doit etre ecrit en ISO-8859-1 (cf. write_iso) -- xwin7 compare
      le nom du profil sur les octets bruts en ISO-8859-1.
    - Working directory = dossier de xwin7.exe, DERIVE de `xwin7_path` (#301) ; regle
      partagee avec `syncing-diva-sql`, cf. SKILL.md "Working directory obligatoire".
    - Capture stdout/stderr via `Start-Process -RedirectStandardOutput/Error`
      pour traces post-mortem.
    - Toute valeur placee entre apostrophes est echappee (`_ps_quote`).
    - Si Start-Process ne rend aucun processus, le .ps1 l'ECRIT (MARQUEUR_NON_DEMARRE)
      et sort en 1 : un echec de lancement ne ressort plus en code 0.
    """
    # Valeur entre guillemets : xwin7 coupe au premier tiret une valeur passee sans
    # guillemets (mesure : `-user root-x` lu `root`, `-user "root-x"` lu en entier).
    user_arg = f'-user "{user}" ' if user else ""

    # Construction de l'ArgumentList xwin7 (les arguments incluent les chemins
    # avec espaces, donc passage en chaine unique a Start-Process via ' '.join).
    args_parts = [
        f"-action {action}",
        user_arg.strip() if user_arg else "",
        f'-project "{project}"',
    ]
    if sousproject:
        args_parts.append(f'-sousproject "{sousproject}"')
    if source_basename:
        args_parts.append(f'-source "{source_basename}"')
    args_parts.append(f'-profile "{profile}"')
    args_parts.append(f'-output "{log_path}"')
    args_parts.append("-outputall")
    args_str = " ".join(a for a in args_parts if a)

    # cwd = dossier de xwin7.exe, DERIVE de --xwin7-path. #301 : ne PAS coder
    # "C:\divalto\sys" en dur -- sur un poste ou Divalto est ailleurs (ex. K:\Divalto\Sys),
    # un Set-Location vers un chemin inexistant fait avorter tout le .ps1 (Start-Process
    # jamais atteint) ou masque un faux "a jour".
    cwd = os.path.dirname(xwin7_path) or "C:\\divalto\\sys"
    q = _ps_quote
    ps1_lines = [
        "$ErrorActionPreference = 'Continue'",
        f"Set-Location '{q(cwd)}'   # cwd = dossier de xwin7 (derive de --xwin7-path, #301)",
        f"$proc = Start-Process -FilePath '{q(xwin7_path)}' "
        f"-ArgumentList '{q(args_str)}' "
        "-Wait -PassThru -NoNewWindow "
        f"-RedirectStandardOutput '{q(stdout_path)}' "
        f"-RedirectStandardError '{q(stderr_path)}'",
        f"if ($null -eq $proc) {{ Write-Host '{MARQUEUR_NON_DEMARRE}'; exit 1 }}",
        "Write-Host \"ExitCode: $($proc.ExitCode)\"",
        "exit $proc.ExitCode",
    ]
    return "\n".join(ps1_lines)


def parse_profiles(dhpt_path: Path) -> list[str]:
    """Extrait les noms de profils des sections [profil] du .dhpt (lignes 'nom=').

    Sert a valider --profile AVANT de lancer xwin7 (evite l'echec tardif
    'Profil X inexistant') et a repondre a --list-profiles -- cf. #26, #71.
    """
    try:
        text = dhpt_path.read_text(encoding="iso-8859-1", errors="replace")
    except OSError:
        return []
    profiles: list[str] = []
    in_profil = False
    for raw in _lignes(text):
        s = raw.strip()
        if s.startswith("["):
            in_profil = (s.lower() == "[profil]")
            continue
        if in_profil and s.lower().startswith("nom="):
            val = s[4:].split(",", 1)[0].strip().strip('"')
            if val:
                profiles.append(val)
    return profiles


# En-tetes des fichiers projet (cf. managing-diva-projects, dhpt-structure / dhps-structure).
TYPES_PROJET = {
    "xwin-projet": "projet",
    "xwin-s-projet": "projet de surcharge",
    "xwin-sprojet": "sous-projet",
    "xwin-s-sprojet": "sous-projet de surcharge",
}
# Valeur entre guillemets ou nue (`nom=debug`) : `parse_profiles` accepte les deux, et un
# profil qu'une lecture trouve et l'autre non echappait a la garde de production.
_CLE_PROJET_RE = re.compile(
    r'^(fic|incl|nom|implicites|repobjet|repobjetsurcharge|environnement)\s*=\s*'
    r'(?:"([^"]*)"|([^",]*))', re.IGNORECASE)
# Cles d'un profil que ce script lit. Un parametre absent d'un profil est pris dans
# [profildefaut] (documentation Xwin, « Parametres des profils »).
CLES_PROFIL = ("nom", "implicites", "repobjet", "repobjetsurcharge", "environnement")


def lire_projet(path: Path) -> dict:
    """En-tete, sections et profils d'un .dhpt / .dhps (lecture ISO-8859-1, sans jugement).

    Rend {"entete": "xwin-...", "nom": <nom= de [general]>,
          "sections": [(section, [valeurs fic=]), ...],
          "profils": [{"nom", "implicites", "repobjet", ...}, ...], "profil_defaut": {...}}.
    """
    try:
        lignes = _lignes(path.read_bytes().decode("iso-8859-1", errors="replace"))
    except OSError:
        return {"entete": "", "nom": None, "sections": [], "profils": [], "profil_defaut": {}}
    mots = lignes[0].split() if lignes else []
    entete = mots[0].lower() if mots else ""
    sections, profils, profil, defaut, nom = [], [], None, {}, None
    for raw in lignes[1:]:
        s = raw.strip()
        if s.startswith("["):
            nom_section = s.strip("[]").strip().lower()
            sections.append((nom_section, []))
            profil = {} if nom_section == "profil" else (defaut if nom_section == "profildefaut"
                                                         else None)
            if nom_section == "profil":
                profils.append(profil)
            continue
        m = _CLE_PROJET_RE.match(s)
        if not m or not sections:
            continue
        cle = m.group(1).lower()
        valeur = m.group(2) if m.group(2) is not None else m.group(3).strip()
        if cle == "fic":
            sections[-1][1].append(valeur)
        elif profil is not None and cle in CLES_PROFIL:
            profil[cle] = valeur
        elif sections[-1][0] == "general" and cle == "nom" and nom is None:
            nom = valeur
    return {"entete": entete, "nom": nom, "sections": sections, "profils": profils,
            "profil_defaut": defaut}


def profil_de(info: dict, nom_profil: str) -> dict | None:
    """Le profil `nom_profil` du projet, complete par [profildefaut] ; None s'il n'y est pas."""
    for p in info["profils"]:
        if p.get("nom") == nom_profil:
            return {**{k: v for k, v in info["profil_defaut"].items() if v}, **p}
    return None


def type_projet(info: dict) -> str:
    """« surcharge », « specifique », « standard » ou « non reconnu ».

    Mesure du 2026-10-12 sur les 14 projets du standard X.13 et sur les 7 projets de deux
    workspaces de partenaire : une surcharge porte l'en-tete `xwin-s-projet` (et un
    `repobjetsurcharge`) ; un projet specifique -- un add-on compris -- l'en-tete
    `xwin-projet` et un `repobjet` dans ses profils ; les projets standard livres,
    `xwin-projet` sans aucun `repobjet`. Un projet standard ne se recompile jamais.
    """
    if info["entete"] == "xwin-s-projet":
        return "surcharge"
    if info["entete"] == "xwin-projet":
        profils = info["profils"] + [info["profil_defaut"]]
        return "specifique" if any(p.get("repobjet") for p in profils) else "standard"
    return "non reconnu"


def cible_production(profil: dict | None) -> dict | None:
    """Le profil ecrit-il en production ? (`environnement="Production"`, forme relevee dans un
    projet de partenaire ; la documentation Xwin ne la decrit pas.) Rend ce qu'il faut nommer
    au collaborateur avant de lui demander confirmation : repertoires objet et serveur."""
    if not profil or (profil.get("environnement") or "").strip().lower() != "production":
        return None
    reps = [profil[k] for k in ("repobjetsurcharge", "repobjet") if profil.get(k)]
    serveurs = sorted({r.replace("\\", "/").lstrip("/").split("/")[0]
                       for r in reps if r.replace("\\", "/").startswith("//")})
    return {"profil": profil.get("nom"), "environnement": profil.get("environnement"),
            "repertoires_objet": reps, "serveurs": serveurs}


def refus_production(projets: list) -> str:
    """Le message qui refuse de compiler en production sans --confirm-production."""
    lignes = []
    for nom, prod in projets:
        cible = ", ".join(prod["repertoires_objet"]) or "repertoire objet non declare"
        serveur = (" (serveur %s)" % ", ".join(prod["serveurs"])) if prod["serveurs"] else ""
        lignes.append("  - %s, profil '%s' : %s%s" % (nom, prod["profil"], cible, serveur))
    return ("ERREUR: le profil ecrit les objets en PRODUCTION (environnement=\"%s\") :\n%s\n"
            "Rien n'est lance. Compiler remplace les objets que la production execute : le "
            "collaborateur confirme explicitement, puis relancer avec --confirm-production."
            % (projets[0][1]["environnement"], "\n".join(lignes)))


def lister_declarations(dhpt_path: Path, fichier: str) -> dict:
    """#622 : tous les .dhpt / .dhps du repertoire de `dhpt_path` qui declarent `fichier`.

    Un source peut appartenir a PLUSIEURS projets, compiles avec des implicites differents :
    une compilation verte ne couvre que celui qu'elle vise. Lecture seule ; aucun jugement
    au-dela des cas mesures le 2026-09-29 sur un projet de surcharge X.13 :
      - .dhps listee dans [sousprojets] d'un .dhpt : compilee par ce .dhpt ;
      - .dhps ordinaire listee nulle part : compilee par aucun ;
      - .dhps de surcharge (en-tete xwin-s-sprojet) : jamais listee, compilee avec son
        sous-projet standard, par le projet de surcharge ;
      - fichier declare nulle part : pas compile.
    Seul le repertoire du .dhpt est examine -- c'est ecrit dans la sortie.
    """
    rep = dhpt_path.parent
    cible = os.path.basename(fichier).lower()
    projets = {p.name: lire_projet(p) for p in sorted(rep.iterdir())
               if p.is_file() and p.suffix.lower() in (".dhpt", ".dhps")}
    listee_par: dict[str, list[str]] = {}
    for nom, info in projets.items():
        if nom.lower().endswith(".dhpt"):
            for section, valeurs in info["sections"]:
                if section == "sousprojets":
                    for v in valeurs:
                        listee_par.setdefault(v.lower(), []).append(nom)

    declarations = []
    for nom, info in projets.items():
        sections = sorted({s for s, valeurs in info["sections"]
                           if any(v.lower() == cible for v in valeurs)})
        if not sections:
            continue
        d = {"fichier_projet": nom,
             "type": TYPES_PROJET.get(info["entete"], "en-tete non reconnu : %r" % info["entete"]),
             "sections": sections}
        if nom.lower().endswith(".dhps"):
            d["surcharge"] = info["entete"] == "xwin-s-sprojet"
            d["listee_dans_sousprojets_de"] = listee_par.get(nom.lower(), [])
        declarations.append(d)

    projets_surcharge = [n for n, i in projets.items() if i["entete"] == "xwin-s-projet"]
    raisons: dict[str, list[str]] = {}
    non_compile, non_classe, avertissements = [], [], []
    for d in declarations:
        nom = d["fichier_projet"]
        if nom.lower().endswith(".dhpt"):
            raisons.setdefault(nom, []).append(
                "declare le fichier (section %s)" % ", ".join(d["sections"]))
        elif d["listee_dans_sousprojets_de"]:
            for p in d["listee_dans_sousprojets_de"]:
                raisons.setdefault(p, []).append("liste %s, qui declare le fichier" % nom)
        elif d["surcharge"]:
            if projets_surcharge:
                for p in projets_surcharge:
                    raisons.setdefault(p, []).append(
                        "projet de surcharge du repertoire : %s est une surcharge (en-tete "
                        "xwin-s-sprojet), compilee avec son sous-projet standard -- en "
                        "-sousproject, viser le nom standard" % nom)
            else:
                avertissements.append(
                    "%s est une surcharge (en-tete xwin-s-sprojet), mais aucun projet de "
                    "surcharge (xwin-s-projet) n'est dans ce repertoire : le .dhpt qui la "
                    "compile n'a pas ete trouve ici" % nom)
        elif projets[nom]["entete"] not in TYPES_PROJET:
            # Ni ordinaire ni surcharge : la mesure du 2026-09-29 ne dit rien de ce cas.
            non_classe.append({
                "fichier_projet": nom,
                "raison": "en-tete non reconnu (%r) : ni sous-projet ordinaire ni surcharge "
                          "-- non classe, a verifier a la main" % projets[nom]["entete"]})
        else:
            non_compile.append({
                "fichier_projet": nom,
                "raison": "sous-projet ordinaire absent de [sousprojets] de tous les .dhpt du "
                          "repertoire : un tel sous-projet n'est compile ni par build ni par "
                          "buildall, et -sousproject le refuse (mesure du 2026-09-29)"})

    a_compiler = []
    for p in sorted(raisons):
        info = projets[p]
        a_compiler.append({"dhpt": p,
                           "type": TYPES_PROJET.get(info["entete"], info["entete"]),
                           "profils": [{"nom": pr.get("nom"), "implicites": pr.get("implicites")}
                                       for pr in info["profils"]],
                           "raisons": raisons[p]})
    jeux = {frozenset(pr["implicites"] for pr in p["profils"]) for p in a_compiler}
    implicites_differents = len(a_compiler) > 1 and len(jeux) > 1

    if not declarations:
        constat = ("Fichier declare nulle part dans ce repertoire. Une source declaree dans "
                   "aucun .dhpt ni .dhps n'est pas compilee (mesure du 2026-09-29).")
    elif len(a_compiler) > 1:
        constat = ("%d projets compilent ce fichier : une compilation verte n'en couvre qu'un "
                   "-- compiler chacun avant de conclure (#622)." % len(a_compiler))
        if implicites_differents:
            constat += (" Leurs implicites different : chacun peut resoudre modules et "
                        "includes autrement.")
    elif a_compiler:
        constat = "1 projet compile ce fichier : %s." % a_compiler[0]["dhpt"]
    else:
        constat = "Fichier declare, mais par aucun projet que ce repertoire compile."
    return {
        "fichier": os.path.basename(fichier),
        "repertoire_examine": str(rep),
        "perimetre": ("seul ce repertoire est examine : un .dhpt ou un .dhps range ailleurs "
                      "n'est pas vu"),
        "declarations": declarations,
        "a_compiler": a_compiler,
        "non_compile": non_compile,
        "non_classe": non_classe,
        "implicites_differents": implicites_differents,
        "avertissements": avertissements,
        "constat": constat,
    }


def _dossier_projet(rang: int, nom: str) -> str:
    """Nom du dossier d'un projet dans --log-dir : rang + nom ASCII en minuscules (xwin7
    ecrit le nom du log en minuscules, #1021 ; un nom sans accent n'a pas d'encodage)."""
    import unicodedata
    s = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode("ascii").lower()
    return "%02d_%s" % (rang, re.sub(r"[^a-z0-9]+", "_", s).strip("_") or "projet")


# Le projet standard des modules communs. Sa surcharge passe en tete d'une serie : les autres
# projets d'un partenaire la surchargent souvent. Un conseil, pas une regle -- on ne sait
# pas, chez un partenaire, quel projet depend d'un autre.
NOM_MODULES_COMMUNS = "divalto modules communs"


def plan_tous_les_projets(rep: Path, profil: str, ordre: list[str] | None = None) -> dict:
    """#616 : quels projets de `rep` compiler, dans quel ordre -- lecture seule.

    Compiles : les projets de surcharge et les projets specifiques (un add-on en est un).
    Ecartes : les projets standard (jamais recompiles) et les en-tetes non reconnus.
    Ordre : `ordre` (noms de .dhpt) d'abord, puis la surcharge des modules communs, puis
    les autres par nom. Rend {"compiles": [(Path, info, type)], "ecartes": [...],
    "sans_le_profil": [...], "erreur": <message> | None}.
    """
    dhpts = sorted((p for p in rep.iterdir() if p.is_file() and p.suffix.lower() == ".dhpt"),
                   key=lambda p: p.name.lower())
    compiles, ecartes = [], []
    for p in dhpts:
        info = lire_projet(p)
        t = type_projet(info)
        if t == "standard":
            ecartes.append({"dhpt": p.name, "type": t, "raison": (
                "projet standard (en-tete xwin-projet, aucun repobjet) : un projet standard "
                "ne se recompile jamais -- compiler son projet de surcharge")})
        elif t == "non reconnu":
            ecartes.append({"dhpt": p.name, "type": t, "raison": (
                "en-tete non reconnu (%r) : ni projet de surcharge ni projet specifique, "
                "non compile -- a verifier a la main" % info["entete"])})
        else:
            compiles.append((p, info, t))

    noms = {p.name.lower(): (p, info, t) for p, info, t in compiles}
    tete = []
    for n in ordre or []:
        cle = os.path.basename(n).lower()
        if cle not in noms:
            raison = next((e["raison"] for e in ecartes if e["dhpt"].lower() == cle), None)
            return {"compiles": [], "ecartes": ecartes, "sans_le_profil": [], "erreur": (
                "--order %s : %s" % (n, raison or "aucun projet a compiler de ce nom dans %s"
                                     % rep))}
        if noms[cle] not in tete:
            tete.append(noms[cle])
    reste = [c for c in compiles if c not in tete]
    communs = [c for c in reste if c[2] == "surcharge"
               and (c[1]["nom"] or "").strip().lower() == NOM_MODULES_COMMUNS]
    compiles = tete + communs + [c for c in reste if c not in communs]

    # Meme regle que le mode projet unique : un .dhpt dont aucun profil n'est lu ne bloque pas.
    sans = [{"dhpt": p.name, "profils": [pr.get("nom") for pr in info["profils"]]}
            for p, info, _t in compiles
            if info["profils"] and profil_de(info, profil) is None]
    return {"compiles": compiles, "ecartes": ecartes, "sans_le_profil": sans, "erreur": None}


def compiler_tous(args) -> None:
    """#616 : compile les projets du repertoire --all-projects, l'un APRES l'autre.

    Chaque projet passe par CE script en mode projet unique (memes garde-fous, meme
    verdict) ; le suivant ne demarre qu'a la fin du precedent -- jamais en parallele.
    Avant le premier lancement : le profil est verifie dans TOUS les projets a compiler, et
    un profil de production exige --confirm-production. Arret au premier projet en echec ;
    les suivants sont listes, non lances. Chaque projet a son dossier dans --log-dir : deux
    lancements dans la meme seconde y donnaient le meme nom de .ps1.
    """
    rep = Path(args.all_projects).resolve()
    if not rep.is_dir():
        print(f"ERREUR: --all-projects n'est pas un repertoire : {rep}", file=sys.stderr)
        sys.exit(1)
    if not args.profile or not args.log_dir:
        print("ERREUR: --all-projects requiert --profile et --log-dir.", file=sys.stderr)
        sys.exit(1)
    incompatibles = [o for o, v in (("--log-path", args.log_path), ("--sousproject", args.sousproject),
                                    ("--source", args.source), ("--ps1-dir", args.ps1_dir),
                                    ("--list-profiles", args.list_profiles),
                                    ("--declarations", args.declarations)) if v]
    if incompatibles:
        print("ERREUR: %s vise(nt) UN projet : incompatible(s) avec --all-projects."
              % ", ".join(incompatibles), file=sys.stderr)
        sys.exit(1)
    plan = plan_tous_les_projets(rep, args.profile, args.order)
    if plan["erreur"]:
        print("ERREUR: " + plan["erreur"], file=sys.stderr)
        sys.exit(1)
    if not plan["compiles"]:
        print(json.dumps({"status": "error", "error": "aucun projet de surcharge ni projet "
                          "specifique a compiler dans %s (sous-repertoires non examines)." % rep,
                          "ecartes": plan["ecartes"]}, ensure_ascii=False, indent=2),
              file=sys.stderr)
        sys.exit(1)
    if plan["sans_le_profil"]:
        print(json.dumps({
            "status": "error",
            "error": "Profil '%s' absent de %d projet(s) sur %d a compiler : rien n'a ete genere "
                     "ni lance." % (args.profile, len(plan["sans_le_profil"]), len(plan["compiles"])),
            "projets_sans_le_profil": plan["sans_le_profil"],
        }, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(1)
    production = [(p.name, prod) for p, info, _t in plan["compiles"]
                  for prod in [cible_production(profil_de(info, args.profile))] if prod]
    if production and not args.confirm_production and not args.no_execute:
        print(refus_production(production), file=sys.stderr)
        sys.exit(1)

    log_dir = Path(args.log_dir).resolve()
    projets, arret = [], None
    for rang, (p, info, t) in enumerate(plan["compiles"], 1):
        log = log_dir / _dossier_projet(rang, p.stem) / "compilation.txt"
        cmd = [sys.executable, os.path.abspath(__file__), "--project", str(p),
               "--profile", args.profile, "--log-path", str(log), "--action", args.action,
               "--xwin7-path", args.xwin7_path]
        if args.user:
            cmd += ["--user", args.user]
        if args.no_execute:
            cmd.append("--no-execute")
        if args.confirm_production:
            cmd.append("--confirm-production")
        # subprocess.run attend la fin du projet : c'est ce qui rend la boucle sequentielle.
        proc = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace",
                              check=False)
        try:
            resultat = json.loads(proc.stdout)
        except ValueError:
            resultat = {"success": False, "error_hint": "sortie non JSON du mode projet unique"}
        entree = {"dhpt": str(p), "type": t, "code_retour": proc.returncode,
                  "resultat": resultat}
        if (proc.stderr or "").strip():
            entree["stderr"] = proc.stderr.strip()
        projets.append(entree)
        if proc.returncode != (3 if args.no_execute else 0):
            arret = p.name
            break
    sortie = {
        "mode": "all_projects",
        "repertoire": str(rep),
        "perimetre": "seul ce repertoire est examine, pas ses sous-repertoires",
        "profile": args.profile,
        "action": args.action,
        "executed": not args.no_execute,
        "ordre": [p.name for p, _i, _t in plan["compiles"]],
        "ecartes": plan["ecartes"],
        "projets": projets,
        "arret_apres": arret,
        "non_lances": [p.name for p, _i, _t in plan["compiles"][len(projets):]],
    }
    if production:
        sortie["production"] = [dict(prod, dhpt=nom) for nom, prod in production]
    if not args.no_execute:
        sortie["success"] = arret is None
        sortie["up_to_date"] = arret is None and all(e["resultat"].get("up_to_date")
                                                     for e in projets)
    json.dump(sortie, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    if args.no_execute:
        sys.exit(3 if arret is None else 1)
    sys.exit(0 if arret is None else 1)


def main() -> None:
    # Sortie UTF-8 (stdout + stderr) : le verdict inclut desormais des messages
    # [ERROR]/[WARNING] accentues (via parse_compilation) ; sans ca, cp1252 casserait
    # un json.loads(utf-8) cote appelant. Meme garde-fou que parse_compilation.
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure") and (_stream.encoding or "").lower() != "utf-8":
            _stream.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description=(
            "Compile un projet Divalto reel (.dhpt) via xwin7 en contournant le "
            "piege d'encodage des profils accentues."
        )
    )
    parser.add_argument("--project", help="Chemin absolu du .dhpt cible (ou --all-projects)")
    parser.add_argument(
        "--all-projects", metavar="REPERTOIRE",
        help=("Compile, l'un APRES l'autre (jamais en parallele), les projets de surcharge et "
              "les projets specifiques de REPERTOIRE (pas ses sous-repertoires) ; les projets "
              "standard sont ecartes. Le profil est verifie dans tous avant de lancer quoi que "
              "ce soit. Requiert --profile et --log-dir (#616)."),
    )
    parser.add_argument(
        "--log-dir",
        help=("Avec --all-projects : repertoire des rapports. Chaque projet y recoit son "
              "dossier (NN_<nom>/) : rapport, .ps1 et captures."),
    )
    parser.add_argument(
        "--order", action="append", metavar="DHPT",
        help=("Avec --all-projects : compiler ce .dhpt avant les autres (repetable, dans l'ordre "
              "donne). Sans lui : la surcharge des modules communs d'abord, puis les autres par "
              "nom."),
    )
    parser.add_argument(
        "--confirm-production", action="store_true",
        help=("Le collaborateur a confirme qu'on compile avec un profil de production "
              "(environnement=\"Production\") : sans elle, un tel profil est refuse."),
    )
    parser.add_argument(
        "--profile",
        help='Nom du profil (peut contenir accent, ex: "developpement" avec e accent aigu). Requis sauf avec --list-profiles.',
    )
    parser.add_argument(
        "--log-path",
        help="Chemin absolu du fichier de log que xwin7 doit produire (-output). Requis sauf avec --list-profiles.",
    )
    parser.add_argument(
        "--list-profiles", action="store_true",
        help="Liste les profils declares dans le .dhpt (lecture seule) puis sort, sans compiler.",
    )
    parser.add_argument(
        "--declarations", metavar="FICHIER",
        help=("Liste les .dhpt/.dhps du repertoire de --project qui declarent FICHIER, et les "
              "projets a compiler pour le couvrir (lecture seule, #622) puis sort, sans compiler."),
    )
    parser.add_argument(
        "--action", default="build", choices=VALID_ACTIONS,
        help='Type de compilation. Defaut: "build" (incremental). Utiliser "buildall" pour complet.',
    )
    parser.add_argument(
        "--user",
        help="Utilisateur xwin7. Fallback: X_USER env non-vide, sinon USERNAME Windows.",
    )
    parser.add_argument(
        "--sousproject",
        help='Limite la compilation aux fichiers d\'un sous-projet. Nom de fichier SANS chemin mais AVEC l\'extension .dhps -- pas le libelle affiche dans l\'arbre Xwin.',
    )
    parser.add_argument(
        "--source",
        help=(
            'Basename d\'un fichier source unique a compiler (ex: "gtez183_sql.dhsf"). '
            "Couplage obligatoire avec --sousproject (cf. SKILL.md piege couplage source/sousproject)."
        ),
    )
    parser.add_argument(
        "--xwin7-path", default=DEFAULT_XWIN7_PATH,
        help=f"Chemin de xwin7.exe. Defaut: {DEFAULT_XWIN7_PATH}",
    )
    parser.add_argument(
        "--ps1-dir",
        help=(
            "Repertoire ou ecrire le .ps1 genere. Defaut: meme dossier que --log-path -- sauf "
            "si le chemin du .ps1 y atteindrait 260 caracteres (PowerShell refuse alors de le "
            "charger) : il est pose dans le dossier temporaire, et la sortie le dit "
            "(`ps1_deplace`). Un --ps1-dir dont le .ps1 atteindrait 260 caracteres est refuse. "
            "Utile pour separer logs/scripts."
        ),
    )
    parser.add_argument(
        "--no-execute", action="store_true",
        help="Genere uniquement le .ps1 (debug), ne lance pas xwin7. Exit code 3.",
    )

    args = parser.parse_args()

    if bool(args.project) == bool(args.all_projects):
        print("ERREUR: passer --project OU --all-projects (l'un des deux, pas les deux).",
              file=sys.stderr)
        sys.exit(1)
    if args.all_projects:
        compiler_tous(args)          # sort lui-meme (0 / 1 / 3)
    if args.log_dir or args.order:
        print("ERREUR: --log-dir et --order ne valent qu'avec --all-projects.", file=sys.stderr)
        sys.exit(1)

    project_path = Path(args.project).resolve()

    if not project_path.is_file():
        print(f"ERREUR: --project introuvable : {project_path}", file=sys.stderr)
        sys.exit(1)
    if not project_path.suffix.lower() == ".dhpt":
        print(
            f"ERREUR: --project doit avoir l'extension .dhpt (recu: {project_path.suffix})",
            file=sys.stderr,
        )
        sys.exit(1)

    profiles = parse_profiles(project_path)

    # --list-profiles : lecture seule, pas de compilation
    if args.list_profiles:
        json.dump({"project": str(project_path), "profiles": profiles},
                  sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
        sys.exit(0)

    # --declarations : lecture seule, pas de compilation (#622)
    if args.declarations:
        json.dump(lister_declarations(project_path, args.declarations),
                  sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
        sys.exit(0)

    # Un projet standard ne se recompile jamais : on compile son
    # projet de surcharge. --list-profiles et --declarations, qui ne compilent rien, restent permis.
    info_projet = lire_projet(project_path)
    if type_projet(info_projet) == "standard":
        print("ERREUR: %s est un projet standard (en-tete xwin-projet, aucun repobjet dans ses "
              "profils) : un projet standard ne se recompile jamais. Compiler le projet de "
              "surcharge qui le surcharge (en-tete xwin-s-projet). Rien n'est lance."
              % project_path.name, file=sys.stderr)
        sys.exit(1)

    if not args.profile or not args.log_path:
        print("ERREUR: --profile et --log-path sont requis (sauf avec --list-profiles).", file=sys.stderr)
        sys.exit(1)

    # Validation du profil contre les [profil] du .dhpt : evite l'echec tardif
    # "Profil X inexistant" apres demarrage de xwin7 (#26, #71). Si aucun profil
    # n'a pu etre lu (liste vide), on ne bloque pas.
    if profiles and args.profile not in profiles:
        print(json.dumps({
            "status": "error",
            "error": f"Profil '{args.profile}' absent du projet {project_path.name}.",
            "available_profiles": profiles,
            "hint": "Choisir un profil de la liste ci-dessus (ou inspecter via --list-profiles).",
        }, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(1)

    # Un profil de production : rien n'est lance sans la confirmation du collaborateur.
    # --no-execute ne compile rien : il dit seulement la cible.
    profil = profil_de(info_projet, args.profile)
    if profiles and profil is None:
        # Deux lectures du .dhpt en desaccord : la garde de production ne verrait pas ce profil.
        print("ERREUR: le profil '%s' est lu par la validation mais pas par la lecture des "
              "parametres du profil (repertoire objet, environnement) : rien n'est lance."
              % args.profile, file=sys.stderr)
        sys.exit(1)
    production = cible_production(profil)
    if production and not args.confirm_production and not args.no_execute:
        print(refus_production([(project_path.name, production)]), file=sys.stderr)
        sys.exit(1)

    # TROIS formes du chemin du log, chacune son role :
    #   - `log_path`     : le chemin DEMANDE, absolutise sans interroger le disque ;
    #   - `log_path_fs`  : ce avec quoi on ACCEDE au fichier ET ce qu'on passe a xwin7 en
    #                      `-output` -- resolu, comme `-project` et comme depuis la premiere
    #                      version (un alias 8.3 est developpe) ;
    #   - `log_file`     : ce qu'on RESTITUE -- le nom RELU sur le disque apres la
    #                      compilation (#1021, cf. nom_sur_disque) : xwin7 ecrit le nom du log
    #                      en minuscules (mesure du 2026-09-29). Le chemin demande est rendu a
    #                      cote (`log_file_demande`) s'il differe.
    # Sous Windows ils designent le meme fichier ; sur un partage sensible a la casse, seul
    # le nom relu designe le fichier ecrit.
    log_path = Path(os.path.abspath(args.log_path))
    log_path_fs = Path(args.log_path).resolve()

    if args.source and not args.sousproject:
        print(
            "ERREUR: --source requiert --sousproject (couplage xwin7 obligatoire). "
            "Cf. SKILL.md section 'Cas avec un seul source'.",
            file=sys.stderr,
        )
        sys.exit(1)

    # Repertoire d'accueil du .ps1 + des fichiers de capture stdout/stderr
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    nom_ps1 = f"compile_project_{ts}.ps1"
    ps1_deplace = None
    if args.ps1_dir:
        ps1_dir = Path(args.ps1_dir).resolve()
    else:
        # `.resolve()` : PowerShell charge le .ps1 par son chemin DEVELOPPE -- un alias 8.3
        # (`JDUPON~1`) y reprend son nom long, plus long de quelques caracteres. Mesurer la
        # forme non developpee sous-estimait la longueur (mesure : 259 annonces, 262 reels).
        ps1_dir = log_path.parent.resolve()
        long_ = len(str(ps1_dir / nom_ps1))
        if long_ >= LIMITE_CHEMIN_PS1:
            # Un dossier de logs profond : poser le .ps1 a cote ferait refuser son chargement.
            court = Path(tempfile.gettempdir()).resolve()
            if len(str(court / nom_ps1)) < LIMITE_CHEMIN_PS1:
                ps1_deplace = ("le .ps1 pose a cote du log aurait un chemin de %d caracteres ; "
                               "PowerShell refuse de charger un .ps1 dont le chemin fait %d "
                               "caracteres ou plus : il est pose dans %s"
                               % (long_, LIMITE_CHEMIN_PS1, court))
                ps1_dir = court
    if not args.no_execute and len(str(ps1_dir / nom_ps1)) >= LIMITE_CHEMIN_PS1:
        print(
            "ERREUR: le chemin du .ps1 (%d caracteres) atteint %d caracteres : PowerShell refuse "
            "de charger un script dont le chemin fait %d caracteres ou plus (message trompeur : "
            "« n'est pas signe numeriquement »). Rien n'est ecrit ni lance. Passer --ps1-dir avec "
            "un dossier COURT." % (len(str(ps1_dir / nom_ps1)), LIMITE_CHEMIN_PS1, LIMITE_CHEMIN_PS1),
            file=sys.stderr,
        )
        sys.exit(1)
    ps1_dir.mkdir(parents=True, exist_ok=True)
    nom = reserver_nom(ps1_dir, ts)
    ps1_path = ps1_dir / f"{nom}.ps1"
    if not args.no_execute and len(str(ps1_path)) >= LIMITE_CHEMIN_PS1:
        # Un suffixe de collision a fait franchir le seuil : ne rien lancer.
        ps1_path.unlink()
        print("ERREUR: le chemin du .ps1 (%d caracteres) atteint %d caracteres apres le suffixe "
              "qui evite d'ecraser un lancement de la meme seconde. Rien n'est lance. Passer "
              "--ps1-dir avec un dossier COURT." % (len(str(ps1_path)), LIMITE_CHEMIN_PS1),
              file=sys.stderr)
        sys.exit(1)
    stdout_path = ps1_dir / f"{nom}_stdout.txt"
    stderr_path = ps1_dir / f"{nom}_stderr.txt"

    user = resolve_user(args.user, parse_util(project_path))

    ps1_content = generate_ps1(
        xwin7_path=args.xwin7_path,
        action=args.action,
        project=str(project_path),
        profile=args.profile,
        log_path=str(log_path_fs),
        stdout_path=str(stdout_path),
        stderr_path=str(stderr_path),
        user=user,
        sousproject=args.sousproject,
        source_basename=args.source,
    )
    write_iso(ps1_path, ps1_content)

    result: dict = {
        "ps1_script": str(ps1_path),
        "log_file": str(log_path),
        "action": args.action,
        "executed": False,
        "stdout_path": str(stdout_path),
        "stderr_path": str(stderr_path),
    }
    if ps1_deplace:
        result["ps1_deplace"] = ps1_deplace
    if production:
        result["production"] = dict(production, confirmee=bool(args.confirm_production))

    if args.no_execute:
        json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
        sys.exit(3)

    # Execution reelle.
    # #217 : NE PAS lancer via `powershell -ExecutionPolicy Bypass -File`. On invoque le
    # script LOCAL fraichement genere via l'operateur d'appel `& '<ps1>'`, sans drapeau de
    # bypass. Il s'execute si la strategie effective autorise un script local -- RemoteSigned
    # (un script sans marque Zone.Identifier "telecharge" n'a pas a etre signe), Unrestricted,
    # Bypass ; pas Restricted, defaut d'un poste client Windows, ni AllSigned. Une strategie
    # fixee par Group Policy l'emporte sur toutes, `-ExecutionPolicy` compris (documentation
    # Microsoft, about_Execution_Policies). La lecture du .ps1 (donc le profil accentue
    # ISO-8859-1) est identique a `-File`.
    ps1_quoted = _ps_quote(str(ps1_path))  # echappe une eventuelle apostrophe
    # Empreinte du fichier present a l'emplacement du log AVANT le lancement : c'est elle
    # qui dira si le rapport lu ensuite a ete ecrit par CETTE compilation.
    avant = empreinte(log_path_fs)
    try:
        # `; exit $LASTEXITCODE` : SANS lui, `-Command "& '<ps1>'"` renvoie toujours
        # returncode 1 sur tout `exit N` non nul du .ps1 (PowerShell 5.1) -> le champ
        # `exit_code` du JSON perdrait le vrai code xwin7 (dont le crash -805306369).
        # Avec, le code est propage fidelement (verifie), sans revenir a `-File` (#217).
        proc = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command", f"& '{ps1_quoted}'; exit $LASTEXITCODE",
            ],
            # `encoding="oem"` : PowerShell ecrit sur un tube dans la page de code OEM de la
            # console (cp850), pas en ANSI. Decoder en cp1252 rendait `powershell_stderr`
            # -- le canal de diagnostic -- illisible (`d‚activ‚e`).
            capture_output=True, encoding="oem", errors="replace", check=False,
        )
    except FileNotFoundError as e:
        print(f"ERREUR: powershell introuvable : {e}", file=sys.stderr)
        sys.exit(2)

    result["executed"] = True
    demarre = lire_demarrage(proc.stdout)
    # `exit_code` est le code de XWIN7 : il n'existe que si xwin7 a demarre. Sinon il vaut
    # null -- le code du .ps1 (1 quand Start-Process n'a rendu aucun processus, 0 quand
    # PowerShell a refuse le .ps1 sans rien executer) n'en dit rien et reste a cote.
    result["exit_code"] = proc.returncode if demarre is True else None
    result["powershell_exit_code"] = proc.returncode
    result["powershell_stdout"] = (proc.stdout or "").strip()
    result["powershell_stderr"] = (proc.stderr or "").strip()
    result["xwin7_demarre"] = demarre

    # On attend que le rapport de CETTE compilation soit lisible (race de flush / antivirus
    # #16) : un fichier qui a change depuis `avant`, et non vide. xwin7 a deja quitte
    # (Start-Process -Wait), donc le fichier est complet une fois apparu. Un fichier present
    # mais inchange ne met PAS fin a l'attente : c'etait l'ancien rapport.
    for _ in range(12):
        apres = empreinte(log_path_fs)
        if apres is not None and apres != avant and apres[1] > 0:
            break
        time.sleep(0.5)
    apres = empreinte(log_path_fs)
    log_present = apres is not None
    log_perime = log_present and apres == avant
    result["log_present"] = log_present
    result["log_perime"] = log_perime
    # #1021 : le nom du log est RELU sur le disque (xwin7 l'ecrit en minuscules) ; le chemin
    # demande est rendu a cote s'il differe. Sans fichier, rien a relire : le chemin demande.
    disque = nom_sur_disque(log_path_fs) if log_present else None
    if disque is not None:
        result["log_file"] = disque
        if disque != str(log_path):
            result["log_file_demande"] = str(log_path)

    # Pourquoi xwin7 n'a rien ecrit -- ce que la sortie du .ps1 permet d'en dire.
    if demarre is False:
        cause = ("xwin7 n'a pas demarre : Start-Process n'a rendu aucun processus ("
                 + ("xwin7 introuvable a --xwin7-path" if not os.path.isfile(args.xwin7_path)
                    else "lancement refuse") + ") -- voir `powershell_stderr`.")
    elif demarre is None:
        cause = ("le script PowerShell n'a rien rapporte : il n'a pas ete execute jusqu'au "
                 "lancement de xwin7 (causes non mesurees : strategie d'execution, antivirus, "
                 "erreur de syntaxe ; la seule cause MESUREE -- un chemin de .ps1 de %d "
                 "caracteres ou plus -- est evitee par ce script) -- voir `powershell_stderr`."
                 % LIMITE_CHEMIN_PS1)
    else:
        cause = ("xwin7 a demarre (code de sortie %s) mais n'a pas ecrit ce fichier (profil "
                 "introuvable, .dhpt invalide, repertoire de sortie inaccessible, fichier "
                 "ouvert ailleurs). Lire le stdout/stderr capture et verifier le profil "
                 "(--list-profiles)." % proc.returncode)

    if log_perime:
        # Le fichier date d'avant le lancement et n'a pas ete reecrit : ce n'est PAS le
        # rapport de cette compilation. On ne le lit pas -- son resume, ses fichiers
        # compiles, decriraient une autre passe.
        result["summary"] = None
        result["success"] = False
        result["error_hint"] = (
            "Log PERIME : le fichier a l'emplacement demande n'a pas ete modifie par cette "
            "compilation (meme date, meme taille qu'avant le lancement). Ce n'est pas son "
            "rapport, il n'a pas ete lu. " + cause)
    elif not log_present:
        result["summary"] = None
        result["success"] = False
        result["parser_error"] = f"Aucun fichier de log a l'emplacement demande : {log_path}"
        result["error_hint"] = ("Log ABSENT : aucun rapport a l'emplacement demande. " + cause)
    else:
        # Verdict DELEGUE a parse_compilation.parse_report (source unique --).
        verdict = parse_compilation.parse_report(str(log_path_fs))
        if "error" not in verdict:
            # TOUTES les cles du parseur remontent, sauf celles declarees ci-dessus : un
            # constat produit puis jete coute autant qu'un constat absent.
            for _k, _v in verdict.items():
                if _k not in CLES_PARSEUR_NON_REMONTEES:
                    result[_k] = _v
            result["success"] = succes_final(verdict.get("success"), demarre)
            if verdict.get("success") and demarre is not True:
                result["error_hint"] = (
                    "Le rapport dit succes, mais rien n'etablit que xwin7 l'a ecrit : " + cause
                    + " Verdict : echec.")
        else:
            # #355 : le log produit mais non reconnu (ce n'est pas un rapport xwin7, il est
            # tronque...) ne recoit plus la meme chaine que le log jamais produit, et le
            # message du parseur -- le seul qui dise ce qu'il a vu -- est PROPAGE.
            result["summary"] = None
            result["success"] = False
            result["parser_error"] = verdict["error"]      # message REEL, plus une constante
            result["error_hint"] = (
                "Log PRESENT, ecrit pendant cette compilation, mais aucun resume n'y est "
                "reconnu (ni [TOTAL_ERRORS] ni 'Erreur(s)='). Verifier qu'il s'agit du "
                "rapport attendu et qu'il n'est pas tronque. Le message du parseur est dans "
                "`parser_error`.")

    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    sys.exit(0 if result["success"] else 1)


if __name__ == "__main__":
    main()
