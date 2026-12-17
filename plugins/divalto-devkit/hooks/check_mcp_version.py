"""
Hook PreToolUse : garde-fou de version pour les outils MCP diva-mcp.

Verifie trois choses pour tout outil dont le nom matche `mcp__*diva-mcp*__*` :

  1. L'argument 'version' (str) ou 'versions' (list[str]) est present dans
     tool_input.
  2. Les versions fournies sont valides (X.7 a X.13).
  3. Les versions ciblees sont effectivement mentionnees par l'utilisateur
     dans le transcript JSONL, sous une forme normalisee (X.12, X12, x12,
     "version 12", "majeure 12"...) (lecture en streaming de la totalite du
     fichier, filtree sur la voix user uniquement — outputs LLM, blocs
     <system-reminder> et bodies de tool_result sont ignores). Les reponses via
     AskUserQuestion sont reconnues (champ structure toolUseResult.answers
     OU body tool_result avec signature "User has answered your
     questions:" / "Your questions have been answered:"). Un nom de workspace
     ou de pack (`client_x12`, `v2026_erpX12_sp222e`) ne vaut pas mention.
     Depuis un sous-agent (`agent_id` dans l'entree), la confirmation donnee par
     l'utilisateur dans la session vaut aussi pour lui ; une version que l'agent
     principal aurait ecrite sans confirmation ne vaut rien -- si le hook recoit le
     transcript principal. Quel transcript il recoit n'est pas documente par Claude
     Code : s'il recevait celui du sous-agent, la consigne y serait le premier
     message utilisateur et vaudrait (non verifie).

Le message de blocage propose la version que designe le workspace (`repobjet` des
.dhpt de `cwd`), ou celle d'un service pack cite par l'utilisateur, avec sa preuve :
une proposition a faire confirmer, jamais une validation.

Exemptions : outils listes dans EXEMPT_TOOLS (ne necessitent pas de version) ;
outils de SANS_VALIDATION (version exigee et bornee, mais pas de confirmation).

Recoit le JSON du tool call sur stdin.
Exit 0 = laisser passer.
Exit 2 = bloquer (message d'erreur sur stderr, visible par le LLM Claude).
"""

import json
import os
import re
import sys


VALID_VERSIONS = {"X.7", "X.8", "X.9", "X.10", "X.11", "X.12", "X.13"}

# Outils diva-mcp qui n'ont PAS besoin de version (probe / introspection
# pure, ne dependant d'aucune base ERP precise). Vide pour l'instant.
EXEMPT_TOOLS = set()

# Outils dont la reponse ne depend pas de la version de l'ERP : la version reste exigee et
# bornee (le serveur la demande sur la route unifiee), mais l'utilisateur n'a pas a la
# confirmer. Mesure du 2026-10-13 : la documentation compte 3 675 pages, 3 511 noms et la
# meme taille totale en X.7, X.9, X.11 et X.13 -- le langage ne depend pas de la version de
# l'ERP. `get_schema` decrit les etiquettes du graphe : c'est le test de connexion de la
# post-installation, pas une question sur l'ERP du client.
SANS_VALIDATION = {"search_documentation", "get_schema"}

# Detecte une mention de version dans le transcript user (case-insensitive), en
# NORMALISANT les variantes : forme pointee "X.12", compacte "X12"/"x12", espacee
# "X 12"/"X-12", et forme a mot-cle "version 12" / "majeure 12" / "Infinity 12" /
# "ERP 12". Ancrage prudent : jamais un "12" nu. Le nombre est ramene au canonique
# "X.<N>". La borne (1[0-3]|[789]) limite aux majeures 7-13 (pas de faux "X.14"/"X.1").
# Un X COLLE a un nom n'est pas une version dite : precede d'une lettre ou d'un chiffre
# ("matrix12", "erpX12"), d'un `_` `.` `/` `\` ("client_x12", "/specifs/x12/"), d'un
# tiret apres une lettre ("client-x12"), ou suivi d'un caractere de mot ("X12_sp222e").
# Le partenaire nomme ses workspaces et ses packs comme il veut : un nom ne confirme rien.
# Un `/` ou un `\` precede toujours un segment de chemin ("/objets/v2026/x12/", "C:/x12/") : jamais
# une version dite ("X.12/X.13" ne confirme donc que X.12 -- le nom prime sur la commodite). Un `-`
# apres un chiffre separe deux versions ("X.12-X.13") ; apres une lettre, il est dans un nom
# ("client-x12"). Le mot-cle admet un tiret ("ERP-X13", "Infinity-X13") s'il n'est pas lui-meme
# colle a un nom ou a un chemin ("client-erp-x13","C:\Divalto\erp-x13").
USER_VERSION_RE = re.compile(
    r"(?:(?<![A-Za-z0-9_./\\])(?<![A-Za-z]-)X[.\s\-]?"
    r"|(?<![A-Za-z0-9_\-/\\])(?:version|majeure|infinity|erp)[\s\-]+X?[.\s\-]?)"
    r"(1[0-3]|[789])(?![0-9A-Za-z_])",
    re.IGNORECASE,
)

# Un bloc <system-reminder> est ecrit par le harnais (CLAUDE.md du projet, memoire, liste
# des skills...), pas par l'utilisateur : une version qu'il cite ne vaut pas confirmation.
SYSTEM_REMINDER_RE = re.compile(r"<system-reminder\b[^>]*>.*?</system-reminder>", re.S | re.I)

# Numerotation des service packs, stable et publiee par Divalto (notes de version) :
# 2NN -> X.(NN-10). Verifiee sur six packs : 212 X.2, 215 X.5, 217 X.7, 220 X.10, 222 X.12,
# 223 X.13. Elle sert a PROPOSER une version, jamais a la valider.
# Le libelle nu (« 222e ») exige une lettre minuscule a-h : « 220V » est une tension.
SP_LABEL_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:(?i:service\s*pack|s?p)[\s_\-]?(2\d{2})[a-zA-Z]?|(2\d{2})[a-h])"
    r"(?![A-Za-z0-9])"
)
# Segment versionne d'un chemin de pack : `erpX13`, sinon le numero de service pack.
ERP_SEGMENT_RE = re.compile(r"erp[_\-]?x\.?(\d{1,2})(?!\d)", re.IGNORECASE)
SP_SEGMENT_RE = re.compile(r"(?<![A-Za-z0-9])s?p(2\d{2})[a-z]?(?![0-9])", re.IGNORECASE)
REPOBJET_RE = re.compile(r'^\s*repobjet\s*=\s*"?([^"\r\n]*)"?', re.IGNORECASE | re.MULTILINE)


def version_d_un_service_pack(numero: str) -> str | None:
    """`222` -> `X.12` (2NN -> X.(NN-10)) ; None hors de 211-223 (« 250e » ne fait pas X.40)."""
    n = int(numero) - 210
    return f"X.{n}" if 1 <= n <= 13 else None


def version_d_un_chemin(valeur: str) -> str | None:
    """La majeure que designe un chemin de pack : `erpX13` d'abord, sinon `sp222e` / `p223a`."""
    m = ERP_SEGMENT_RE.search(valeur or "")
    if m:
        return f"X.{int(m.group(1))}"
    m = SP_SEGMENT_RE.search(valeur or "")
    return version_d_un_service_pack(m.group(1)) if m else None


def versions_du_workspace(cwd) -> list[tuple[str, str]]:
    """[(version, preuve)] que designe le `repobjet` des .dhpt de `cwd` et de `cwd/projets`.

    Lecture bornee (deux dossiers, sans recursion, 20 fichiers de 64 Ko au plus) et sans
    exception. Ce n'est jamais une validation : le message la PROPOSE, l'utilisateur confirme.
    """
    if not isinstance(cwd, str) or not cwd:
        return []
    trouve: list[tuple[str, str]] = []
    for dossier in (cwd, os.path.join(cwd, "projets")):
        try:
            noms = sorted(n for n in os.listdir(dossier) if n.lower().endswith(".dhpt"))
        except OSError:
            continue
        for nom in noms[:20]:
            try:
                with open(os.path.join(dossier, nom), "rb") as f:
                    texte = f.read(65536).decode("iso-8859-1")
            except OSError:
                continue
            for valeur in REPOBJET_RE.findall(texte):
                v = version_d_un_chemin(valeur)
                if v and v not in {x for x, _ in trouve}:
                    trouve.append((v, f'repobjet="{valeur}" ({nom})'))
    return trouve


def _piste(cwd, haystack: str) -> str:
    """Ce que le message de blocage peut proposer, avec sa preuve."""
    morceaux = []
    vus = versions_du_workspace(cwd)
    if vus:
        morceaux.append(" Le workspace courant designe : "
                        + " ; ".join(f"{v} d'apres {p}" for v, p in vus)
                        + ". Propose-la comme option recommandee, la preuve dans l'intitule.")
    labels = []
    for a, b in SP_LABEL_RE.findall(haystack):
        num = a or b
        v = version_d_un_service_pack(num)
        if v and (num, v) not in labels:
            labels.append((num, v))
    if labels:
        morceaux.append(" L'utilisateur a cite un service pack ("
                        + ", ".join(f"{n} -> {v}" for n, v in labels[:3])
                        + ", numerotation 2NN -> X.(NN-10)) : propose cette version, et "
                          "fais-la confirmer sous la forme X.NN.")
    return "".join(morceaux)

# Detecte les tools du serveur diva-mcp (suffixe __<basename> apres le
# prefix mcp__<...>diva-mcp<...>__). Suffisamment large pour couvrir les
# variantes plugin (mcp__plugin_<plugin>_diva-mcp__) et direct
# (mcp__diva-mcp__).
TOOL_NAME_RE = re.compile(r"mcp__.*diva-mcp(?:[^_]|_(?!_))*__(.+)$")


def deny(msg: str) -> None:
    print(f"BLOQUE : {msg}", file=sys.stderr)
    sys.exit(2)


def _extract_user_messages_from_path(path: str) -> list[str]:
    """Stream a JSONL transcript file, returning texts typed by the human user.

    Filters to entries where type=='user', isMeta is falsy, and message.role
    is 'user' — so we ignore assistant outputs, system reminders, skill
    descriptions, tool results, and meta inputs (like local-command
    caveats). This is the *real* user voice.

    Reads the whole file line-by-line instead of a fixed byte tail: user
    text is small compared to tool outputs, so reading everything is cheap
    and large MCP responses no longer push earlier user authorizations out
    of a sliding window. The hook stays purely user-driven — only text
    the user explicitly typed is considered.
    """
    texts: list[str] = []
    try:
        with open(path, "rb") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except (json.JSONDecodeError, ValueError):
                    continue
                if obj.get("type") != "user":
                    continue
                # isMeta : texte injecte par le harnais. isSidechain : message d'un sous-agent ecrit
                # dans le transcript principal (sa consigne y a le role user) -- pas la voix de
                # l'utilisateur.
                if obj.get("isMeta") or obj.get("isSidechain"):
                    continue

                # AskUserQuestion answers are stored in a structured field
                # on the user entry: toolUseResult.answers is a dict
                # {question: answer}. Read this first — it survives wording
                # changes in the tool_result text body.
                tur = obj.get("toolUseResult")
                reponses_structurees = False
                if isinstance(tur, dict):
                    answers = tur.get("answers")
                    if isinstance(answers, dict):
                        for v in answers.values():
                            if isinstance(v, str):
                                texts.append(v)
                        reponses_structurees = True

                msg = obj.get("message") or {}
                if msg.get("role") != "user":
                    continue
                content = msg.get("content")
                if isinstance(content, str):
                    texts.append(content)
                elif isinstance(content, list):
                    for item in content:
                        if not isinstance(item, dict):
                            continue
                        itype = item.get("type")
                        if itype == "text":
                            texts.append(item.get("text") or "")
                        elif itype == "tool_result":
                            # tool_result entries are typically generic tool
                            # outputs (Bash stdout, etc.) — we skip those.
                            # EXCEPT replies to AskUserQuestion: the body
                            # starts with a signature line and contains the
                            # user's pick(s). The wording has changed across
                            # harness versions, so accept both known forms.
                            # Le corps repete la QUESTION : « Confirmez-vous X.13 ? » repondu
                            # « Non » validait X.13. Quand les reponses structurees ont ete
                            # lues, le corps n'apporte rien d'autre : on l'ignore.
                            body = item.get("content")
                            if not reponses_structurees and isinstance(body, str) and (
                                body.startswith("User has answered your questions:")
                                or body.startswith("Your questions have been answered:")
                            ):
                                texts.append(body)
    except OSError:
        return []
    return texts


def lire_entree():
    """Le JSON recu sur l'entree standard, lu en UTF-8 -- ce qu'ecrit Claude Code.

    `json.load(sys.stdin)` decodait dans l'encodage de la CONSOLE (cp1252 sous Windows) :
    sous un profil Windows dont le nom est accentue, `transcript_path` devenait un
    chemin inexistant, et ce garde-fou LAISSAIT PASSER tout appel -- une version que
    l'utilisateur n'avait jamais validee comprise. `json.loads` sur les OCTETS decode
    l'UTF-8 et ne depend pas de la console. None si l'entree est absente ou illisible.
    """
    try:
        return json.loads(sys.stdin.buffer.read())
    except (ValueError, OSError, AttributeError):
        return None


def main() -> None:
    # Le pendant, en sortie, de la lecture en UTF-8 : un message de blocage qui reprend
    # l'entree (une version inconnue, par exemple) doit ressortir en UTF-8. Avant, la
    # lecture ET l'ecriture en cp1252 se compensaient par chance ; corriger l'une sans
    # l'autre rendrait le message illisible.
    try:
        if hasattr(sys.stderr, "reconfigure") and (sys.stderr.encoding or "").lower() != "utf-8":
            sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    data = lire_entree()
    if not isinstance(data, dict):
        sys.exit(0)

    tool_name = data.get("tool_name")
    if not isinstance(tool_name, str):
        sys.exit(0)
    m = TOOL_NAME_RE.match(tool_name)
    if not m:
        sys.exit(0)

    basename = m.group(1)
    if basename in EXEMPT_TOOLS:
        sys.exit(0)

    # Un `tool_input` qui n'est pas un objet levait AttributeError : exit 1 avec une trace,
    # et pour un PreToolUse un code autre que 2 LAISSE PASSER l'appel. Un garde-fou ne doit
    # pas s'ouvrir sur une entree qu'il ne comprend pas : ici il manque la version, donc il
    # bloque, comme pour tout appel qui n'en porte pas.
    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        tool_input = {}
    raw_version = tool_input.get("version")
    raw_versions = tool_input.get("versions")

    valides = sorted(VALID_VERSIONS, key=lambda v: int(v.split(".")[1]))
    if not raw_version and not raw_versions:
        if basename in SANS_VALIDATION:
            deny(
                f"L'appel a {basename} ne specifie pas de 'version' ERP. Cet outil ne depend pas "
                f"de la version de l'ERP : passe l'une des versions couvertes ({valides}), sans "
                f"la faire confirmer."
            )
        deny(
            f"L'appel a {basename} ne specifie pas de 'version' ERP. "
            f"Detecte-la depuis le workspace (repobjet / lignes standard de l'implicite, regle "
            f"R-17 du skill understanding-integrator-workspace), puis fais-la confirmer, une fois "
            f"pour la session (valides : {valides})."
            + _piste(data.get("cwd"), "") +
            f" Relance avec la version retenue."
        )

    if raw_version is not None and raw_versions:
        deny(
            f"L'appel a {basename} specifie a la fois 'version' et 'versions'. "
            f"Choisis l'un OU l'autre : 'version' (str) pour une seule version, "
            f"'versions' (list) pour comparer plusieurs versions."
        )

    if raw_version is not None:
        if not isinstance(raw_version, str):
            deny(f"'version' doit etre une string, recu {type(raw_version).__name__}.")
        wanted = {raw_version}
    else:
        if not isinstance(raw_versions, list) or not raw_versions:
            deny("'versions' doit etre une liste non vide.")
        wanted = {str(v) for v in raw_versions}

    bad = wanted - VALID_VERSIONS
    if bad:
        # Avant X.7 (#739), diva-mcp n'a rien : le message disait de pre-remplir la version du
        # projet... qu'il refuse. Il dit maintenant ou chercher.
        deny(
            f"Versions invalides : {sorted(bad)}. Valides : {valides} -- diva-mcp ne couvre que "
            f"celles-la. Pour un projet dans une autre version : le code et la structure se "
            f"lisent dans les sources du standard de SA version, sur le poste "
            f"(searching-erp-sources) ; la documentation du langage ne depend pas de la version "
            f"de l'ERP : search_documentation avec une version couverte, en disant a "
            f"l'utilisateur que ce n'est pas celle de son projet."
        )

    # La documentation du langage et le schema du graphe ne dependent pas de la version de
    # l'ERP : version exigee et couverte (ci-dessus), pas de confirmation.
    if basename in SANS_VALIDATION:
        sys.exit(0)

    transcript_path = (
        data.get("transcript_path")
        or os.environ.get("CLAUDE_TRANSCRIPT_PATH")
    )
    if not isinstance(transcript_path, str) or not transcript_path \
            or not os.path.exists(transcript_path):
        sys.exit(0)

    user_texts = _extract_user_messages_from_path(transcript_path)
    # Filtre message par message : sur le texte concatene, un `<system-reminder>` ouvert dans un
    # message et ferme dans un autre effacait la phrase de l'utilisateur qui les separait.
    haystack = "\n".join(SYSTEM_REMINDER_RE.sub("", t) for t in user_texts)
    # Depuis un sous-agent, la confirmation de l'utilisateur dans la session vaut pour lui ; la
    # version que l'agent principal ecrit dans la consigne ne vaut rien a elle seule -- sinon un
    # sous-agent interrogerait une version que personne n'a confirmee (#955, decision : la
    # version se confirme, l'agent principal la transmet une fois confirmee).
    sous_agent = bool(data.get("agent_id"))
    mentioned = {f"X.{n}" for n in USER_VERSION_RE.findall(haystack)}

    unaligned = wanted - mentioned
    if not unaligned:
        sys.exit(0)

    deja = (f"Versions confirmees dans la session : {sorted(mentioned)}. " if mentioned
            else "Aucune version n'a ete confirmee dans la session. ")
    if sous_agent:
        deny(
            f"L'appel cible {sorted(wanted)}. {deja}Tu es un sous-agent : tu ne peux pas poser "
            f"la question a l'utilisateur. Arrete les appels diva-mcp et rends la main a l'agent "
            f"principal en lui demandant de faire confirmer {sorted(unaligned)} par "
            f"l'utilisateur, puis de te relancer avec cette version ; ou poursuis sans "
            f"diva-mcp si ta consigne le prevoit."
            + _piste(data.get("cwd"), haystack)
        )
    deny(
        f"L'appel cible {sorted(wanted)}. {deja}Fais confirmer {sorted(unaligned)} par "
        f"l'utilisateur (AskUserQuestion), une fois pour la session : la reponse doit contenir "
        f"la version sous la forme X.NN -- un nom de workspace ou de pack ne la confirme pas. "
        f"En migration, chaque version interrogee (source et cible) se confirme."
        + _piste(data.get("cwd"), haystack)
    )


if __name__ == "__main__":
    main()
