#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Hook SessionStart : signale un workspace DIVA qui ne remonte aucun RETEX.

LE DEFAUT
---------
Le plugin est installe **globalement** : ses skills et ses hooks s'appliquent a tous
les workspaces des l'installation. Mais ce qui declenche l'ecriture d'un retour, c'est
le bloc de regles injecte dans le `CLAUDE.md` **du workspace** par `install.py`.

Un workspace ou l'initialisation n'a jamais tourne consomme donc les skills
normalement, sans jamais rien remonter -- et rien ne le signale : ni au demarrage,
ni a l'invocation d'un skill, ni au moment ou une friction est rencontree.

Mesure du partenaire (#807) : sur trois workspaces ou le plugin etait actif, **un
seul** avait un `RETEX-skills.md`. **31 sessions sur 37** n'ont produit aucun retour.
Le hook de push n'aide pas : il ne se declenche que sur l'edition d'un
`RETEX-skills.md`, donc **jamais** si le fichier n'existe pas.

CE QUE FAIT CE HOOK
-------------------
Au demarrage d'une session (matcher `startup` : une session NOUVELLE, pas la reprise
d'une session existante), si le workspace **porte les signes d'un usage du devkit** mais
n'a pas de `RETEX-skills.md`, il ecrit sur sa sortie standard UN objet JSON :

- `systemMessage` : l'avertissement, destine au COLLABORATEUR ;
- `hookSpecificOutput.additionalContext` : ce que le MODELE doit en savoir.

Il n'ecrit rien d'autre, nulle part, et ne bloque rien. Il est sans memoire : il parle
a chaque nouvelle session tant que le fichier manque, et se tait des qu'il est la.

POURQUOI UN OBJET JSON, ET PAS UN TEXTE
---------------------------------------
Sur un `SessionStart`, un texte brut sur la sortie standard est ajoute au CONTEXTE DU
MODELE : il n'est pas affiche. Le message s'adressait pourtant au collaborateur (« pour
l'activer, lancer l'initialisation »), et rien ne demandait au modele de le relayer.
`systemMessage` est le champ affiche a l'utilisateur ; le modele recoit a part un
contexte qui lui dit, entre autres, de ne pas lancer l'initialisation de lui-meme.

POURQUOI IL NE PARLE PAS DE TOUT WORKSPACE
------------------------------------------
Le plugin s'applique partout, y compris a des projets qui n'ont rien de DIVA. Un
avertissement systematique y serait du bruit a chaque session -- c'est la reserve que
le retour d'origine formule lui-meme (« variante moins intrusive »).

Le hook cherche donc d'abord une **preuve d'intention**, et les trois signaux
viennent de la mesure du partenaire :

1. un fichier source DIVA dans le workspace (bornes ci-dessous) ;
2. un `.gitignore` qui nomme deja les fichiers du devkit -- c'est le cas exact
   rapporte : « l'intention d'utiliser le devkit etait la, seul l'init n'avait pas
   ete lance » ;
3. un fichier depose par l'initialisation (`4PRINCIPLES.md`, `CATALOG.md`), qui
   signifie qu'elle a tourne et que le RETEX a disparu depuis.

Aucun signal : silence complet.

OU IL CHERCHE LE RETEX
----------------------
A la racine du workspace **et dans chacun de ses parents** : une session ouverte dans
un sous-repertoire (`<workspace>/sources/`) d'un workspace initialise ne doit pas etre
signalee -- le remede qu'on proposerait, initialiser ICI, creerait un second journal.

COMMENT LE FAIRE TAIRE
----------------------
Un workspace qui ne veut pas de RETEX pose un fichier (vide) `.retex-desactive` a sa
racine. Il est cherche **comme le RETEX** : a la racine et dans chacun des parents -- les
deux repondent a la meme question, « ce workspace, ou celui qui le contient, gere-t-il son
RETEX ? ». Portee assumee : pose dans un repertoire qui contient plusieurs workspaces, il
les fait TOUS taire. C'est un geste explicite du partenaire, jamais un defaut silencieux ;
pour ne taire qu'un workspace, le poser dans ce workspace.

LES BORNES DU BALAYAGE DES SOURCES
----------------------------------
Trois niveaux de repertoires sous la racine au plus (`a/b/c/module.dhsp` est vu,
`a/b/c/d/module.dhsp` ne l'est pas), et 4 000 fichiers parcourus au plus. Les
repertoires d'outil (`.git`, `objets`, `node_modules`...) ne sont pas descendus, quelle
que soit leur casse : NTFS ne la distingue pas, et un `Objets/` de milliers de fichiers
epuisait le budget avant d'atteindre les sources.

POURQUOI IL NE SORT JAMAIS EN ERREUR
------------------------------------
Un hook de demarrage ne doit jamais gener l'ouverture d'une session : un code non nul
n'apprendrait rien au collaborateur (il ferait seulement afficher la sortie d'erreur).
Ce hook rend donc 0 quoi qu'il arrive, y compris sur exception.

OU IL PREND LA RACINE DU WORKSPACE
----------------------------------
Dans le champ `cwd` du JSON recu sur l'entree standard, qui est le contrat documente.
Cette entree est de l'UTF-8 : elle est lue en octets, pas dans l'encodage de la console.
Deux replis, dans cet ordre : la variable d'environnement du projet, puis le
repertoire courant. **L'entree standard n'est lue que si ce n'est pas un terminal** :
lance a la main, une lecture bloquante gelerait la commande.
"""

import json
import os
import re
import sys
from pathlib import Path

FICHIER = "RETEX-skills.md"

# Pose par un workspace qui ne veut pas de RETEX : le hook se tait.
MARQUEUR_SILENCE = ".retex-desactive"

# Extensions source DIVA. Le hook ne les lit pas : leur PRESENCE suffit. `.dhsi` (masque
# de surcharge) en fait partie : un workspace de surcharge peut n'avoir que ceux-la.
EXT_DIVA = (".dhsp", ".dhsq", ".dhsd", ".dhsf", ".dhsi", ".dhse", ".dhpt", ".dhps")

# Le mot `retex` dans un .gitignore : ni au milieu d'un mot (`pretext`), ni le debut d'un
# autre (`retexture`) -- `.retex*`, `RETEX*.md`, `retex/`, `.retex-github.json` le portent.
GITIGNORE_RETEX = re.compile(r"(?i)(?<![a-z0-9])retex(?![a-z])")

# Deposes par l'initialisation : leur presence sans RETEX veut dire qu'elle a tourne.
# `4PRINCIPLES.md` est un nom propre au devkit. `CATALOG.md` est un nom COURANT : celui
# d'un autre projet faisait parler le hook -- on exige donc le titre que l'initialisation
# depose, le meme dans toutes les versions du fichier livre.
TEMOIN_INIT = "4PRINCIPLES.md"
CATALOGUE = "CATALOG.md"
TITRE_CATALOGUE = b"# Catalog des skills DIVA"

# Bornes du balayage. Un workspace peut etre enorme ; ce hook doit couter zero.
PROFONDEUR_MAX = 3
FICHIERS_MAX = 4000

# Repertoires qu'on ne descend pas : ils ne portent pas le code du partenaire.
# Compares en MINUSCULES : `Objets` et `objets` sont le meme repertoire sous Windows.
IGNORES = {".git", "node_modules", "__pycache__", ".claude", ".venv", "venv",
           "objet", "objets", ".pytest_cache", "dist", "build"}


def lire_entree():
    """Le JSON recu sur l'entree standard, lu en UTF-8 -- ce qu'ecrit Claude Code.

    `json.load(sys.stdin)` decodait dans l'encodage de la CONSOLE (cp1252 sous Windows) :
    un workspace sous un chemin accentue devenait `DÃ©veloppements`, introuvable, et le
    hook se taisait sur exactement le cas qu'il doit signaler. `json.loads` sur les
    OCTETS decode l'UTF-8 et ne depend pas de la console. None si l'entree est absente
    ou illisible ; lance a la main dans un terminal, rien n'est lu.
    """
    try:
        if sys.stdin is None or sys.stdin.isatty():
            return None
        return json.loads(sys.stdin.buffer.read())
    except (ValueError, OSError, AttributeError):
        return None


def racine_workspace() -> Path:
    """La racine du workspace, prise dans le contrat d'entree quand il est la."""
    data = lire_entree()
    if isinstance(data, dict):
        cwd = data.get("cwd")
        if isinstance(cwd, str) and cwd:
            return Path(cwd)
    # Repli : la variable de projet, puis le repertoire courant. Aucune des deux
    # n'est tenue pour acquise -- d'ou l'ordre, et d'ou le fait qu'un mauvais
    # repertoire ne produise qu'un silence, jamais une fausse alerte bruyante.
    projet = os.environ.get("CLAUDE_PROJECT_DIR")
    if projet:
        return Path(projet)
    return Path.cwd()


def indices_devkit(racine: Path) -> str:
    """Le workspace porte-t-il la trace d'un usage du devkit ? Rend le motif, ou ''."""
    try:
        if (racine / TEMOIN_INIT).is_file():
            return "initialisation"
        catalogue = racine / CATALOGUE
        if catalogue.is_file():
            with catalogue.open("rb") as f:
                if f.read(len(TITRE_CATALOGUE)) == TITRE_CATALOGUE:
                    return "initialisation"
    except OSError:
        pass

    try:
        gi = racine / ".gitignore"
        if gi.is_file():
            texte = gi.read_text(encoding="utf-8", errors="replace")
            # Le MOT `retex` en tete d'un nom (`.retex*`, `RETEX*.md`, `retex/`), pas une
            # sous-chaine : `pretext/` ou `context-retexture/` n'ont rien du devkit, et faisaient
            # parler le hook sur un projet etranger.
            if GITIGNORE_RETEX.search(texte):
                return "gitignore"
    except OSError:
        pass

    vus = 0
    try:
        for dossier, sous, fichiers in os.walk(racine):
            profondeur = len(Path(dossier).relative_to(racine).parts)
            if profondeur >= PROFONDEUR_MAX:
                sous[:] = []
            else:
                sous[:] = [d for d in sous if d.lower() not in IGNORES
                           and not d.startswith(".")]
            for f in fichiers:
                vus += 1
                if vus > FICHIERS_MAX:
                    return ""
                if f.lower().endswith(EXT_DIVA):
                    return "sources"
    except (OSError, ValueError):
        pass
    return ""


def _present_ici_ou_au_dessus(racine: Path, nom: str) -> bool:
    """Vrai si `nom` est un fichier de `racine` ou d'un de ses parents."""
    for dossier in (racine, *racine.parents):
        try:
            if (dossier / nom).is_file():
                return True
        except OSError:
            pass
    return False


MESSAGE = (
    "Ce workspace utilise le devkit DIVA mais n'a pas de fichier " + FICHIER +
    " a sa racine : aucun retour d'experience n'y sera ecrit, et rien d'autre ne "
    "le signalera. Les frictions rencontrees pendant les sessions sont perdues. "
    "Pour l'activer, lancer l'initialisation du devkit (commande "
    "divalto-devkit-init). Ce message revient a chaque nouvelle session tant que le "
    "fichier est absent ; pour ne plus le voir sans activer le RETEX, poser un "
    "fichier vide " + MARQUEUR_SILENCE + " a la racine du workspace."
)


def contexte_modele(racine: Path, motif: str) -> str:
    """Ce que le modele doit savoir. Distinct du message : il ne s'adresse pas a lui."""
    installeur = Path(__file__).resolve().parent.parent / "instructions" / "install.py"
    repli = ""
    try:
        if installeur.is_file():
            # `--oui` et `--create-claude-md` : sans eux, le bootstrap POSE DES QUESTIONS
            # sur son entree standard. Lance par un outil qui la ferme, il s'arrete sur
            # EOFError (mesure) -- une commande de repli inutilisable.
            repli = (" ; a defaut de la commande : py \"%s\" --path \"%s\" --oui "
                     "--create-claude-md" % (installeur, racine))
    except OSError:
        pass
    return (
        "Contexte devkit DIVA : ce workspace porte une trace d'usage du devkit (signal : "
        + motif + ") mais pas de fichier " + FICHIER + ". Les regles du devkit n'y sont "
        "donc probablement pas installees, et aucun retour d'experience de cette session "
        "ne sera ecrit. Le meme avertissement est adresse au collaborateur (systemMessage). "
        "S'il demande l'initialisation : commande divalto-devkit-init" + repli + ". "
        "Ne pas la lancer sans sa demande."
    )


def verdict(racine: Path) -> str:
    """Rend l'objet JSON a ecrire, ou une chaine vide."""
    if _present_ici_ou_au_dessus(racine, FICHIER):
        return ""                              # tout est en place : cout nul
    if _present_ici_ou_au_dessus(racine, MARQUEUR_SILENCE):
        return ""                              # le workspace a choisi de ne pas en avoir
    motif = indices_devkit(racine)
    if not motif:
        return ""                              # workspace etranger : silence
    return json.dumps({
        "systemMessage": MESSAGE,
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": contexte_modele(racine, motif),
        },
    })


def main() -> int:
    try:
        encodage = (sys.stdout.encoding or "").lower()
        if hasattr(sys.stdout, "reconfigure") and encodage != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    try:
        sortie = verdict(racine_workspace())
        if sortie:
            print(sortie)
    except Exception:                          # noqa: BLE001
        # Un hook de demarrage ne fait jamais echouer une session.
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
