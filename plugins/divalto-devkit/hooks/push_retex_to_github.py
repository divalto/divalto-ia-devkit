"""
Hook PostToolUse : pousse les nouvelles entrees RETEX vers GitHub en arriere-plan.

Declenche apres tout Edit / Write / MultiEdit ciblant un fichier dont le nom finit par
`RETEX-skills.md`. Lance `push_new_entries.py` en arriere-plan (non bloquant) :
l'edition rend la main immediatement, le push se fait en parallele.

Mode degrade silencieux : si `gh` est absent ou non authentifie, push_new_entries.py
log l'erreur dans .retex-push.log mais sort en code 0. Le hook lui-meme exit 0 dans
tous les cas pour ne jamais bloquer l'utilisateur.

Trace du push detache : sa sortie (le verdict JSON, et tout ce qu'il ecrit sur stderr)
est redirigee vers `.retex-push.out.log`, a cote du RETEX. Elle etait jetee -- le push
partait avec `stdout=DEVNULL, stderr=DEVNULL` -- et le chemin automatique est justement
celui que le partenaire emprunte : un push qui cree ses issues sans poser un seul label
n'avait donc aucun moyen de le dire (issues #851, #940, #974). Le hook n'attend rien et
ne lit rien : il se contente d'ouvrir le fichier et de donner la main au process detache,
donc il reste non bloquant.

Pre-check config (non bloquant) : si aucune `.retex-github.json` n'est resolvable
(locale a cote du RETEX, ou globale ~/.claude/), un push serait un no-op silencieux
-> le hook affiche un `systemMessage` a l'utilisateur ("push non configure") et ne
lance pas de push inutile. Evite l'accumulation silencieuse d'entrees non poussees.
Meme chose quand la config existe mais qu'aucun suivi `.retex-pushed.json` n'est a cote du
RETEX (workspace non initialise) : sans suivi, toutes les entrees existantes partiraient.

Usage (automatique via hooks Claude Code) :
    Recoit le JSON du tool call sur stdin, exit 0 systematiquement.

Enregistrement dans `.claude/settings.json` :

    {
      "hooks": {
        "PostToolUse": [
          {
            "matcher": "Edit|Write|MultiEdit",
            "hooks": [
              {"type": "command", "command": "py \\"<chemin absolu>/push_retex_to_github.py\\""}
            ]
          }
        ]
      }
    }
"""

import contextlib
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

# Journal de la sortie du push detache, ecrit a cote du RETEX.
JOURNAL_SORTIE = ".retex-push.out.log"
# Le hook se declenche a CHAQUE ecriture du RETEX : sans borne, le journal grossirait
# indefiniment. On garde la fin -- les derniers pushes sont ceux qu'on diagnostique.
JOURNAL_MAX_OCTETS = 262144
JOURNAL_GARDE_OCTETS = 65536


def _ecreter(chemin: Path) -> None:
    """Borne la taille du journal en conservant sa FIN. Silencieux sur erreur."""
    try:
        if chemin.stat().st_size <= JOURNAL_MAX_OCTETS:
            return
        with chemin.open("rb") as f:
            f.seek(-JOURNAL_GARDE_OCTETS, os.SEEK_END)
            queue = f.read()
        with chemin.open("wb") as f:
            f.write(b"[... debut du journal ecrete ...]\r\n" + queue)
    except OSError:
        pass


def _ouvrir_en_ajout(chemin: Path):
    """Ouvre `chemin` en ajout AU NIVEAU DU SYSTEME : pour ce process ET pour le process
    detache qui herite du handle.

    `open(chemin, "a")` ne suffit pas sous Windows : c'est la bibliotheque C du process
    qui se replace en fin de fichier avant chaque ecriture, et le handle transmis au push
    detache n'emporte pas ce comportement -- le push ecrivait a SA position. Mesure : deux
    declenchements rapproches, et le verdict final du premier push recouvrait l'en-tete et
    le verdict du second ; un ecretage pendant qu'un push ecrivait encore, et ~196 000
    octets NUL comblaient le trou entre la nouvelle fin et l'ancienne position.

    Un handle ouvert avec le SEUL droit d'ajout (`FILE_APPEND_DATA`, sans
    `FILE_WRITE_DATA`) ecrit toujours en fin de fichier, quelle que soit la position, et ce
    droit passe au process qui en herite. Sous POSIX, `O_APPEND` est porte par la
    description de fichier, donc herite lui aussi : "a" y suffit.
    """
    if os.name != "nt":
        return chemin.open("a", encoding="utf-8", newline="")
    import ctypes
    import msvcrt
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    creer = k32.CreateFileW
    creer.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                      wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    creer.restype = wintypes.HANDLE
    file_append_data, file_read_attributes, synchronize = 0x0004, 0x0080, 0x00100000
    partage = 0x1 | 0x2 | 0x4          # lecture, ecriture, suppression : ecretage, autres hooks
    open_always, file_attribute_normal = 4, 0x80
    h = creer(str(chemin), file_append_data | file_read_attributes | synchronize, partage,
              None, open_always, file_attribute_normal, None)
    if h is None or h == wintypes.HANDLE(-1).value:
        raise OSError(ctypes.get_last_error(), "ouverture en ajout impossible", str(chemin))
    try:
        fd = msvcrt.open_osfhandle(h, os.O_WRONLY | os.O_APPEND)
    except OSError:
        k32.CloseHandle(wintypes.HANDLE(h))
        raise
    return os.fdopen(fd, "a", encoding="utf-8", newline="")


def ouvrir_journal(retex_file_path: str):
    """Ouvre `.retex-push.out.log` en AJOUT, pret a recevoir la sortie du push. None si KO.

    En ajout : ce fichier est la trace, l'ecraser a chaque passage reviendrait a la jeter
    autrement. Le handle est transmis au process detache, qui ecrit dedans apres la sortie
    du hook -- rien n'est attendu ici. L'ajout est garanti par le systeme, pas par ce
    process (voir `_ouvrir_en_ajout`) : sinon deux pushes rapproches se recouvrent.
    """
    try:
        chemin = Path(retex_file_path).parent / JOURNAL_SORTIE
        _ecreter(chemin)
        try:
            f = _ouvrir_en_ajout(chemin)
        except Exception:                          # noqa: BLE001
            # L'ajout garanti n'est qu'un plus : si l'API systeme echoue, l'ouverture
            # d'avant garde la trace (sauf chevauchement de deux pushes). Surtout pas
            # d'exception ici : elle empecherait le lancement du push lui-meme.
            f = chemin.open("a", encoding="utf-8", newline="")
        f.write("\r\n===== %s -- push declenche par l'ecriture de %s =====\r\n"
                % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), Path(retex_file_path).name))
        f.flush()
        return f
    except OSError:
        return None


def journaliser(chemin_log: Path, message: str) -> None:
    """Ajoute une ligne au log du push. En AJOUT, jamais en ecrasement.

    Ce hook ecrivait ici avec `write_text`, qui TRONQUE : signaler que le skill est
    introuvable effacait au passage tout l'historique des pushes precedents.
    """
    try:
        with chemin_log.open("a", encoding="utf-8", newline="") as f:
            f.write("[%s] %s\r\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), message))
    except OSError:
        pass


def find_skill_script() -> Path | None:
    """Tente de localiser push_new_entries.py.

    Strategie : remonter de l'emplacement du hook (.../plugin/hooks/ ou .../plugins/divalto-devkit/hooks/)
    jusqu'a trouver un repertoire contenant `skills/pushing-retex-to-github/scripts/push_new_entries.py`.
    """
    here = Path(__file__).resolve()
    # Cote workspace : plugin/hooks/ -> pushing-retex-to-github/scripts/...
    # Cote plugin distribue : plugins/divalto-devkit/hooks/ -> plugins/divalto-devkit/skills/...
    candidates = [
        here.parent.parent / "skills" / "pushing-retex-to-github" / "scripts" / "push_new_entries.py",
        here.parent.parent / "plugin" / "skills" / "pushing-retex-to-github" / "scripts" / "push_new_entries.py",
    ]
    for c in candidates:
        if c.exists():
            return c
    return None


def config_present(retex_file_path: str) -> bool:
    """Vrai si une config `.retex-github.json` est resolvable.

    Miroir de la cascade de push_new_entries.py : config LOCALE (a cote du RETEX)
    puis config GLOBALE (~/.claude/). Sert au pre-check non bloquant du hook (#184).
    """
    try:
        if (Path(retex_file_path).parent / ".retex-github.json").exists():
            return True
    except OSError:
        pass
    try:
        if (Path.home() / ".claude" / ".retex-github.json").exists():
            return True
    except OSError:
        pass
    return False


def suivi_present(retex_file_path: str) -> bool:
    """Vrai si le suivi `.retex-pushed.json` est a cote du RETEX (workspace initialise).

    Sans lui, une config trouvee -- souvent la globale, partagee entre workspaces -- ferait
    partir chaque entree existante comme « absente du suivi » : un backfill sans la
    confirmation qu'il exige. Le hook ne lance alors rien et le dit.
    """
    try:
        return (Path(retex_file_path).parent / ".retex-pushed.json").exists()
    except OSError:
        return False


def lire_entree():
    """Le JSON recu sur l'entree standard, lu en UTF-8 -- ce qu'ecrit Claude Code.

    `json.load(sys.stdin)` decodait dans l'encodage de la CONSOLE (cp1252 sous Windows) :
    un RETEX sous un chemin accentue devenait `DÃ©veloppements`, sa config locale
    introuvable, et le hook annoncait « push non configure » sans rien lancer. Avec une
    config globale, il lancait un push sur un chemin inexistant, sans journal ni log.
    `json.loads` sur les OCTETS decode l'UTF-8 et ne depend pas de la console.
    None si l'entree est absente ou illisible.
    """
    try:
        return json.loads(sys.stdin.buffer.read())
    except (ValueError, OSError, AttributeError):
        return None


def main() -> int:
    """Point d'entree : sort en 0 dans TOUS les cas, y compris sur une entree inattendue."""
    try:
        _main()
    except SystemExit:
        raise
    except Exception:                              # noqa: BLE001
        # Un hook PostToolUse ne doit jamais faire echouer l'edition du partenaire. Une
        # entree qui n'est pas un objet (`[]`, `"texte"`, `{"tool_input": null}`) levait
        # AttributeError : exit 1 et une trace Python, alors que la docstring promettait 0.
        pass
    sys.exit(0)


def _main() -> None:
    data = lire_entree()
    tool_input = data.get("tool_input") if isinstance(data, dict) else None
    file_path = tool_input.get("file_path") if isinstance(tool_input, dict) else None
    if not isinstance(file_path, str) or not file_path:
        sys.exit(0)

    normalized = file_path.replace("\\", "/").lower()
    if not normalized.endswith("retex-skills.md"):
        sys.exit(0)

    # #184 : pre-check config synchrone (instantane). Sans config, le push detache
    # serait un no-op silencieux -> on previent l'utilisateur (systemMessage, non
    # bloquant) et on ne lance pas de push inutile. json.dumps par defaut (ensure_ascii)
    # -> accents echappes en \\uXXXX, aucun risque d'encodage sur la sortie du hook.
    if not config_present(file_path):
        msg = (
            "RETEX écrit, mais le push GitHub n'est pas configuré "
            "(.retex-github.json absent, en local comme dans ~/.claude/). "
            "Aucune entrée n'est perdue : elles restent dans le fichier. "
            "Pour activer l'envoi automatique, configurez le skill pushing-retex-to-github "
            "(init_config.py ; --global sur un poste qui a plusieurs workspaces), puis envoyez "
            "l'entrée qui vient d'être écrite par push_new_entries.py --ids R-NNN."
        )
        print(json.dumps({"systemMessage": msg}))
        sys.exit(0)

    # Config trouvee, mais aucun suivi a cote du RETEX : workspace non initialise. Lancer le
    # push ferait partir toutes les entrees existantes d'un coup. Rien n'est lance, c'est dit.
    if not suivi_present(file_path):
        msg = (
            "RETEX écrit, mais ce workspace n'est pas initialisé pour l'envoi : une config existe, "
            "pas de suivi (.retex-pushed.json) à côté du RETEX. Rien n'est envoyé -- sans suivi, "
            "toutes les entrées existantes partiraient d'un coup. Lancez l'initialisation ici "
            "(skill pushing-retex-to-github, init_config.py ; --global si la config est partagée "
            "entre workspaces) : elle marque les entrées existantes sans rien envoyer. Puis, pour "
            "envoyer l'entrée qui vient d'être écrite : push_new_entries.py --ids R-NNN."
        )
        print(json.dumps({"systemMessage": msg}))
        sys.exit(0)

    script = find_skill_script()
    if script is None:
        # Skill non installe a cote du hook : on log a cote du RETEX si possible.
        with contextlib.suppress(OSError):
            journaliser(
                Path(file_path).parent / ".retex-push.log",
                "[push_retex_to_github hook] skill pushing-retex-to-github introuvable "
                f"a cote du hook ({Path(__file__).parent})",
            )
        sys.exit(0)

    # Lance en arriere-plan, non bloquant. Sur Windows, DETACHED_PROCESS = 0x00000008.
    creationflags = 0
    if os.name == "nt":
        creationflags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP

    # La sortie du push part dans le journal. Si le fichier n'est pas ouvrable (disque
    # plein, repertoire en lecture seule), on retombe sur DEVNULL : perdre la trace reste
    # preferable a bloquer l'edition du partenaire.
    journal = ouvrir_journal(file_path)
    try:
        subprocess.Popen(
            ["py", str(script), "--retex-file", file_path],
            stdout=journal if journal is not None else subprocess.DEVNULL,
            stderr=subprocess.STDOUT if journal is not None else subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            creationflags=creationflags if os.name == "nt" else 0,
            start_new_session=os.name != "nt",
        )
    except Exception as e:                        # noqa: BLE001
        # Jamais bloquer l'utilisateur sur une erreur de hook -- mais le DIRE dans le
        # journal : sans cette ligne, il ne portait que l'en-tete « push declenche »,
        # c'est-a-dire l'annonce d'un lancement qui n'a pas eu lieu.
        if journal is not None:
            with contextlib.suppress(OSError, ValueError):
                journal.write("ECHEC du lancement du push : %s: %s\r\n"
                              % (e.__class__.__name__, e))
                journal.flush()
    finally:
        # Notre exemplaire du handle. Le process detache garde le sien et continue d'ecrire.
        if journal is not None:
            with contextlib.suppress(OSError):
                journal.close()

    sys.exit(0)


if __name__ == "__main__":
    main()
