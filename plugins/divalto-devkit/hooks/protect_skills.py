"""
Hook PreToolUse : empeche la modification du plugin installe.

Protege TOUT le repertoire du plugin qui porte ce hook -- skills, hooks, pages, configuration :
la racine du plugin, parent du repertoire `hooks/` qui contient ce fichier. Installe par la
marketplace, le plugin vit dans le cache de Claude Code
(`~/.claude/plugins/cache/<marketplace>/<plugin>/<version>/`) ; charge en place, dans son
repertoire source. Aucune liste a tenir : ce qui est protege, c'est ce que le plugin a installe.

Tout le reste passe -- en particulier `~/.claude/skills/` (skills personnels) et
`<projet>/.claude/skills/` (skills de projet), qui appartiennent au collaborateur, quel que soit
le nom du skill.

Une exception : le plugin du workspace qui le fabrique, quand il y est charge en place -- c'est la
qu'on le modifie. Il se reconnait a l'outil d'export pose a cote de lui
(`../tools/skills/workspace-exporting-plugin/`), qui n'est jamais livre.

Usage (automatique via hooks Claude Code) :
    Recoit le JSON du tool call sur stdin (UTF-8), exit 2 pour bloquer.
"""

import json
import os
import sys

# La racine du plugin : le parent du repertoire hooks/ qui contient ce fichier.
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARQUEUR_WORKSPACE = os.path.join(os.pardir, "tools", "skills", "workspace-exporting-plugin",
                                  "SKILL.md")


def _forme_comparable(chemin):
    """Chemin absolu, liens, jonctions et noms courts resolus. La casse n'a pas a etre repliee :
    sous Windows, `os.path.commonpath` compare sans en tenir compte."""
    return os.path.realpath(chemin)


def dans_le_plugin(cible):
    """Vrai si `cible` designe un fichier sous la racine du plugin.

    D'abord par le chemin. Mais un meme fichier se nomme de plusieurs facons sous Windows
    (`\\\\?\\C:\\...`, `\\\\?\\Volume{...}\\...`, `\\\\localhost\\C$\\...`) : `realpath` ne les ramene
    pas toutes a une forme, et `commonpath` les dit etrangeres -- cinq formes passaient. Quand la
    cible n'est pas un chemin ordinaire du meme lecteur, on compare donc l'IDENTITE : un ancetre
    existant de la cible est-il la racine ?"""
    racine = _forme_comparable(RACINE)
    chemin = _forme_comparable(cible)
    try:
        if os.path.commonpath([racine, chemin]) == racine:
            return True
    except ValueError:  # deux lecteurs, ou deux formes de chemin
        pass
    lecteur = lambda p: os.path.splitdrive(p)[0].lower()
    if not chemin.startswith("\\\\") and lecteur(chemin) == lecteur(racine):
        return False
    try:
        identite = os.stat(RACINE)
    except OSError:
        return False
    courant = chemin
    while True:
        try:
            if os.path.samestat(os.stat(courant), identite):
                return True
        except OSError:
            pass
        parent = os.path.dirname(courant)
        if parent == courant:
            return False
        courant = parent


def lire_entree():
    """Le JSON recu sur l'entree standard, lu en UTF-8 -- ce qu'ecrit Claude Code.

    `json.load(sys.stdin)` decodait dans l'encodage de la CONSOLE (cp1252 sous Windows) : sous un
    profil Windows accentue, le chemin recu ne designait plus le repertoire du plugin, et la
    protection, qui compare des chemins, laissait passer. None si l'entree est absente ou
    illisible."""
    try:
        return json.loads(sys.stdin.buffer.read())
    except (ValueError, OSError, AttributeError):
        return None


def main():
    # Le message reprend le chemin recu : il ressort en UTF-8, comme il est entre.
    try:
        if hasattr(sys.stderr, "reconfigure") and (sys.stderr.encoding or "").lower() != "utf-8":
            sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    data = lire_entree()
    if not isinstance(data, dict):
        sys.exit(0)
    tool_input = data.get("tool_input")
    file_path = tool_input.get("file_path", "") if isinstance(tool_input, dict) else ""
    if not file_path or not isinstance(file_path, str):
        sys.exit(0)

    if os.path.isfile(os.path.join(RACINE, MARQUEUR_WORKSPACE)):
        sys.exit(0)

    # Resoudre un chemin relatif contre le cwd fourni par Claude Code : sinon un Write/Edit a
    # chemin relatif (cwd deja dans le plugin) contourne la protection. `~` d'abord : sans lui,
    # `~/.claude/plugins/...` etait colle au cwd et passait.
    file_path = os.path.expanduser(file_path)
    if not os.path.isabs(file_path):
        cwd = data.get("cwd", "")
        if isinstance(cwd, str) and cwd:
            file_path = os.path.join(cwd, file_path)

    if not dans_le_plugin(file_path):
        sys.exit(0)

    tool = data.get("tool_name", "?")
    print(
        f"BLOQUE : ecriture refusee dans le plugin installe, en lecture seule.\n"
        f"\n"
        f"  Fichier : {file_path}\n"
        f"  Plugin  : {RACINE}\n"
        f"  Outil   : {tool}\n"
        f"\n"
        f"  - Vous voulez faire EVOLUER un skill, un hook ou une page du plugin ? Passez par le\n"
        f"    RETEX : ajoutez une entree dans RETEX-skills.md (elle sera traitee puis republiee).\n"
        f"  - Vous CREEZ un skill a vous ? Placez-le dans ~/.claude/skills/<nom>/ (tous vos\n"
        f"    projets) ou <projet>/.claude/skills/<nom>/ (ce projet seulement), sous le nom de\n"
        f"    votre choix.\n"
        f"  - Vous PRODUISEZ un fichier (source genere, sortie de script) ? Ecrivez-le dans votre\n"
        f"    workspace : le repertoire du plugin est remplace a chaque mise a jour.",
        file=sys.stderr,
    )
    sys.exit(2)


if __name__ == "__main__":
    main()
