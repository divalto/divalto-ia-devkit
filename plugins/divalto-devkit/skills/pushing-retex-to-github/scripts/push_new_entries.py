"""
Pousse toutes les entrees RETEX nouvelles ou modifiees vers GitHub.

Pipeline :
  1. Parse RETEX-skills.md (via parse_retex_entries.py vendore inline)
  2. Lit le tracking .retex-pushed.json
  3. Statue sur les creations INCERTAINES d'un passage precedent (cherchees sur GitHub par
     leur hash, jamais recreees a l'aveugle)
  4. Pour chaque entree :
     - Si absente du tracking -> create
     - Si presente + hash inchange -> skip
     - Si presente + hash modifie -> issue ouverte : titre et corps reecrits puis commentaire (fermee : rien)
     Le tracking est ecrit DES QU'une issue est creee, pas en fin de passage
  5. Rattrapage : pour chaque entree suivie `pending-labels`, pose les labels manquants
     si le droit du compte le permet (lu une fois), sinon le dit
  6. Met a jour le tracking
  7. Ecrit le log

Sortie JSON sur stdout :

    {
      "pushed":  [{"id": "R-028", "issue": 42, "action": "created", "url": "...",
                   "labels_requested": [...], "labels_applied": [...] | null,
                   "warning": "<message>" | null,
                   "resync": {"titre": <bool>, "corps": <bool>} | null}, ...],
      "skipped": [{"id": "R-001", "reason": "unchanged"}, ...],
      "errors":  [{"id": "R-029", "error": "...", "labels_requested": [...]},
                  {"id": "R-030", "action": "pending-labels", "issue": 43, "url": "...",
                   "error": "labels non poses ...", "labels_requested": [...],
                   "labels_applied": [...]}, ...],
      "droit_compte": {"niveau": "READ", "labels_applicables": false, "message": "..."},
                                      # present seulement sous READ / NONE : lu AVANT le
                                      # premier push du passage, une seule fois
      "warnings": [ ... ],            # present seulement s'il y a quelque chose a signaler
      "labels_rattrapes":  [ ... ],   # idem : entrees dont les labels viennent d'etre poses
      "labels_en_attente": [ ... ],   # idem : entrees toujours en attente, et pourquoi
      "creations_retrouvees": [ ... ], # idem : issues d'une creation incertaine, retrouvees
      "renumerotations":   [ ... ],    # idem : en-tetes en double renumerotees dans le fichier
      "entetes_decollees": [ ... ],    # idem : en-tetes collees a la ligne precedente, corrigees
      "avertissements_lecture": [ ... ],  # idem : ce que le parseur a signale
      "perimetre_non_applique": "...",  # liste du plugin illisible : rien n'a ete ecarte
      "workspace_non_initialise": "..." # --dry-run sans suivi : un envoi reel refusera
    }

`labels_applied`, `labels_requested` et `warning` viennent de `push_entry.py`, qui relit
l'issue apres coup. Ils etaient jetes ici : le script ne gardait que
`{"id","issue","action","url"}`, donc l'ecart entre labels demandes et labels poses ne
sortait jamais du sous-processus -- alors que c'est le seul endroit ou le partenaire le
lit (issues #851, #940, #1042). `warnings` reprend les entrees concernees dans une clef a
part : un ecart enfoui dans une liste de trente pousses ne signale rien. Ces clefs (`droit_compte`,
`warnings`, `labels_rattrapes`, `labels_en_attente`, `creations_retrouvees`, `renumerotations`,
`entetes_decollees`, `avertissements_lecture`, `perimetre_non_applique`,
`workspace_non_initialise`) viennent APRES `pushed`, `skipped` et `errors`.

Une issue creee SANS tous ses labels est une ERREUR (#974) : elle figure dans `errors`,
avec son numero et son URL -- elle existe -- et non dans `pushed`. Sa fiche de suivi est
marquee `"etat": "pending-labels"` (avec `labels_manquants`, `null` si la relecture n'a
pas abouti) : sans ce marquage, son hash ne changeant pas, tout push ulterieur la
sautait, et plus rien ne reposait ses labels une fois le droit obtenu. Un push ulterieur
fait avec le droit `triage` les pose ; tant que le droit manque, il ne tente rien -- une
seule lecture du droit par passage -- et liste l'attente dans `labels_en_attente`.

AUCUNE ISSUE N'EST RECREEE A L'AVEUGLE. Deux gardes, toutes deux mesurees :
  - le tracking est ecrit des qu'une issue est creee. Il ne l'etait qu'en fin de passage :
    une panne survenue plus tard (delai depasse pendant le rattrapage, poste eteint)
    perdait les creations du passage, et le push suivant les refaisait ;
  - une creation dont le delai est depasse peut avoir abouti : l'entree est suivie
    `"etat": "creation-incertaine"`, et le passage suivant cherche son issue parmi celles
    du compte, par le hash que porte son corps (voir resoudre_creations_incertaines).

Mode --backfill : ignore le tracking, pousse TOUT (avec confirmation explicite via
--yes-i-want-to-push-everything pour eviter les accidents). Il ignore aussi les etats de
suivi : ni rattrapage, ni resolution des creations incertaines.

Exit codes : 0 succes (meme partiel), 1 erreur applicative bloquante, 2 erreur d'usage.
"""

import argparse
import atexit
import contextlib
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent

# Perimetre : le depot recoit le journal du DEVKIT. Une entree dont le champ `Skill(s)` ne cite
# QUE des noms etrangers au plugin (un skill maison, un autre plugin) reste dans le journal
# local. Elle part si elle cite un nom du plugin, meme avec d'autres (entree mixte), ou aucun
# nom (« aucun » : le signal d'un skill qui manque). Les noms du plugin sont lus sur le disque
# a chaque envoi ; si la liste ne peut pas l'etre, le filtre n'est pas applique et la sortie le
# dit (`perimetre_non_applique`) -- tout part, comme avant, plutot que rien en silence.
RAISON_HORS_PERIMETRE = "hors-perimetre-plugin"
NOMS_PLUGIN_HORS_SKILLS = {
    "divalto-devkit", "diva-mcp", "divalto-devkit-init", "install.py", "hooks.json", ".mcp.json",
    "retex-skills.md", "retex-skills", "retex-collaborateur.md", "retex-collaborateur",
}
# Un nom : un mot a tiret, la forme des skills (`naming-diva-entities`).
NOM_RE = re.compile(r"(?<![\w/.-])[a-z0-9]+(?:-[a-z0-9]+)+(?![\w-])")
# Ce qui a la forme d'un nom sans en etre un : identifiant, date, encodage, gabarit du RETEX.
NON_NOM_RE = re.compile(r"^(?:r-\d+|r-nnn|[a-z]+-\d+|\d+(?:-\d+)+|utf-8|iso-8859-1|e-mail|nom-du-skill)$")


def noms_du_plugin(racine: Path | None = None) -> tuple:
    """(noms, None) : les noms du plugin, lus sur le disque ; (set(), raison) s'ils ne peuvent l'etre.

    Racine du plugin = trois niveaux au-dessus de ce script (`<plugin>/skills/<skill>/scripts`) :
    les repertoires de `skills/` qui portent un `SKILL.md`, les hooks livres (`hooks/*.py`, nom
    et radical), et les noms fixes ci-dessus. Une liste sans ce skill-ci n'est pas celle du
    plugin (copie partielle) : elle ne filtre rien.
    """
    racine = racine or SCRIPT_DIR.parent.parent.parent
    try:
        skills = {p.name.lower() for p in (racine / "skills").iterdir() if (p / "SKILL.md").is_file()}
        hooks = set()
        if (racine / "hooks").is_dir():
            for p in (racine / "hooks").glob("*.py"):
                hooks |= {p.name.lower(), p.stem.lower()}
    except OSError as e:
        return set(), ("liste des noms du plugin illisible (%s) : filtre de perimetre non applique, "
                       "toutes les entrees partent" % e.__class__.__name__)
    if "pushing-retex-to-github" not in skills:
        return set(), ("liste des noms du plugin introuvable a cote du script (plugin incomplet) : "
                       "filtre de perimetre non applique, toutes les entrees partent")
    return set(NOMS_PLUGIN_HORS_SKILLS) | skills | hooks, None


def hors_perimetre(entry: dict, noms: set) -> bool:
    """Vrai si le champ `Skill(s)` cite au moins un nom et qu'aucun n'est un nom du plugin.

    Un nom du plugin compte OU qu'il soit, note entre parentheses comprise ; un nom etranger
    cite entre parentheses (une note) ne compte pas. Correspondance exacte, en minuscules.
    """
    texte = (entry.get("skills") or "").lower()
    if any(re.search(r"(?<![\w.-])" + re.escape(n) + r"(?![\w-])", texte) for n in noms):
        return False
    hors_notes = re.sub(r"\([^)]*\)", " ", texte)
    return any(not NON_NOM_RE.match(n) for n in NOM_RE.findall(hors_notes))


# Verrou : un seul push a la fois par workspace. Le hook PostToolUse lance un process
# DETACHE a chaque Edit/Write sur RETEX-skills.md ; ecrire une entree en deux editions
# successives lancait donc deux pushes concurrents, qui lisaient le meme tracking vide
# et creaient chacun leur issue. Mesure sur le depot partenaire : 19 paires de doublons
# sur 19 avaient ce profil -- meme ID, meme hash, quelques secondes d'ecart.
VERROU_NOM = ".retex-push.lock"
VERROU_PERIME_S = 300  # au-dela, on considere le verrou abandonne (process tue)

# Etat de suivi d'une entree dont l'issue existe mais dont les labels demandes ne sont
# pas confirmes (manquants, ou non verifies). Absent = rien en attente.
ETAT_ATTENTE = "pending-labels"
# Niveaux de droit avec lesquels poser un label est refuse : inutile de le tenter.
NIVEAUX_SANS_LABEL = {"NONE", "READ"}
# « Pas encore lu » : distinct de None, qui veut dire « lu, et illisible ».
_NON_LU = object()

# Ce que le partenaire lit AVANT que la premiere issue de son passage ne parte (#848, #851,
# #940) : `init_config.py` ne le lui dit qu'a la configuration, et ne repasse jamais sur un
# workspace deja configure -- c'est le cas de tous ceux qui ont rapporte ces issues.
MESSAGE_DROIT = (
    "droit `%s` sur le depot : les issues partent, mais GitHub ignore les labels d'un compte "
    "sans droit `Triage` -- elles arriveront sans label de categorie ni de severite (la ligne "
    "Categorie / Severite de leur corps les porte quand meme). Demander le droit `Triage` "
    "(voir reference/setup-gh-cli.md).")

# Config trouvee, mais aucun suivi a cote du RETEX : chaque entree existante y serait « absente
# du suivi » et partirait -- un backfill sans la confirmation qu'il exige. Rien ne part.
MESSAGE_NON_INITIALISE = (
    "RETEX push : workspace NON INITIALISE -- config trouvee (%s) mais aucun suivi (%s). "
    "Rien n'est envoye : sans suivi, toutes les entrees existantes partiraient d'un coup. "
    "Lancer ici : py .../init_config.py --retex-file <RETEX-skills.md> --repo <owner/name> "
    "(avec --global si la config est globale) ; il marque les entrees existantes sans rien "
    "envoyer. Puis, pour une entree : --ids R-NNN ; pour toutes : --backfill "
    "--yes-i-want-to-push-everything.")

# Delai d'un appel a push_entry.py. Il doit couvrir le PIRE chemin du fils, c'est-a-dire la
# somme des delais de ses appels a gh : creation 5+10+30+15 = 60 s, rattrapage
# 5+10+20+15+30+15 = 95 s, mise a jour 5+10+20+30+30+15 = 110 s (lecture de l'issue, edition,
# commentaire, relecture des labels). Il valait 60 s : un rattrapage lent le depassait,
# TimeoutExpired remontait, et le passage plantait AVANT l'ecriture du suivi -- les issues
# creees dans ce passage etaient recreees au suivant (mesure avec un delai compresse). Il
# reste sous VERROU_PERIME_S : un verrou repris pendant un push legitime ferait des doublons.
DELAI_PUSH_ONE_S = 200

# Etat de suivi d'une entree dont la CREATION a depasse son delai : l'issue a peut-etre ete
# creee sur GitHub. Elle n'est jamais recreee a l'aveugle : voir resoudre_creations_incertaines.
ETAT_INCERTAIN = "creation-incertaine"
# En dessous de cet age, une creation incertaine n'est pas refaite meme si GitHub ne montre
# pas son issue : le `gh` lance par push_entry.py peut survivre a son arret et l'achever.
DELAI_AVANT_RECREATION_S = 600

# En-tete d'entree dans le fichier RETEX, pour la renumerotation des doublons.
# Doit rester aligne sur HEADER_RE de parse_retex_entries.py.
HEADER_FICHIER_RE = re.compile(
    r"^(?P<diese>#{1,3})(?P<sep1>\s*)(?P<id>R-\d+)(?P<reste>\s*--\s*\d{4}-\d{2}-\d{2}\s*--\s*.+?)[ \t]*$",
    re.MULTILINE,
)

# Memes regles que parse_retex_entries.py : un commentaire n'est structurel que si son
# ouvrant demarre une ligne. Sert ici a ignorer les en-tetes R-NNN qui vivent DANS un
# bloc commente (le gabarit livre en contient un) : ils ne sont pas des entrees, donc
# ils ne doivent ni compter ni etre renumerotes.
HTML_COMMENT_BLOC_RE = re.compile(r"^[ \t]*<!--.*?-->[ \t]*\n?", re.DOTALL | re.MULTILINE)
HTML_COMMENT_OUVERT_RE = re.compile(r"^[ \t]*<!--.*\Z", re.DOTALL | re.MULTILINE)

# En-tete collee a la fin de la ligne precedente (`texte### R-024 -- ...`) : le parseur la lit en
# memoire et le signale, l'envoi corrige le fichier (decoller_entetes_fichier). Doit rester
# aligne sur ENTETE_COLLEE_RE de parse_retex_entries.py : les deux doivent voir les memes entrees.
ENTETE_COLLEE_RE = re.compile(
    r"^(?P<avant>[^\n]*?[^\s#])[ \t]*"
    r"(?P<entete>#{1,3}[ \t]*(?P<id>R-\d+)[ \t]*--[ \t]*\d{4}-\d{2}-\d{2}[ \t]*--[^\n]*)"
    r"(?=\r?\n(?:[ \t]*\r?\n)*[ \t]*-[ \t]*\*\*[ \t]*Skill\(s\))",
    re.MULTILINE,
)


# Jeton opaque du workspace : `ws-` et 8 caracteres hexadecimaux tires au hasard, ecrits une
# fois a cote du RETEX. Il prefixe le titre des issues creees : deux workspaces qui ont chacun
# un R-011 publient deux titres distincts, sans qu'aucun nom de dossier ne parte. Il n'est
# derive de rien (ni nom, ni chemin) et ne vit pas dans la config, qui peut etre globale.
FICHIER_ID_WS = ".retex-workspace-id"
JETON_WS_RE = re.compile(r"ws-[0-9a-f]{8}")


def identifiant_workspace(retex_dir: Path, creer: bool, log_path: Path | None = None) -> str:
    """Le jeton du workspace, lu dans `.retex-workspace-id` ou tire au hasard.

    `creer` : l'ecrire s'il manque (jamais en --dry-run). Une ecriture ratee rend "" (les
    issues partent alors sans prefixe de jeton, comme avant) et le dit au log.
    """
    chemin = retex_dir / FICHIER_ID_WS
    try:
        jeton = chemin.read_text(encoding="utf-8").strip()
        if JETON_WS_RE.fullmatch(jeton):
            return jeton
    except OSError:
        pass
    jeton = "ws-" + secrets.token_hex(4)
    if creer:
        try:
            chemin.write_text(jeton + "\n", encoding="utf-8")
        except OSError as e:
            if log_path is not None:
                log(log_path, f"WARN jeton de workspace non ecrit ({e}) : {chemin} -- "
                              "issues creees sans prefixe de jeton")
            return ""
    return jeton


def log(log_path: Path, msg: str) -> None:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}\n"
    try:
        with log_path.open("a", encoding="utf-8") as f:
            f.write(line)
    except OSError:
        pass


def _parse_ids(raw: str) -> set:
    """Parse la valeur de --ids en un set d'entiers.

    Accepte plusieurs formes : 'R-021,R-022', 'R-21 R-22', '21,22'. On ne compare
    que la partie numerique -> insensible aux zeros de tete et au prefixe R-.
    """
    out = set()
    for tok in re.split(r"[,\s]+", (raw or "").strip()):
        if not tok:
            continue
        m = re.search(r"(\d+)", tok)
        if m:
            out.add(int(m.group(1)))
    return out


def parse_entries(retex_file: Path) -> list:
    r = subprocess.run(
        ["py", str(SCRIPT_DIR / "parse_retex_entries.py"), "--retex-file", str(retex_file)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    if r.returncode != 0:
        raise RuntimeError(f"parse_retex_entries.py echec : {r.stderr}")
    data = json.loads(r.stdout)
    return {"entries": data.get("entries", []), "warnings": data.get("warnings", [])}


def _creer_verrou(chemin: Path) -> bool:
    """Cree le fichier verrou de facon atomique. False s'il existe deja."""
    try:
        fd = os.open(str(chemin), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    except OSError:
        return False
    try:
        os.write(fd, f"{os.getpid()} {datetime.now().isoformat(timespec='seconds')}\n".encode())
    finally:
        os.close(fd)
    return True


def prendre_verrou(chemin: Path, log_path: Path) -> bool:
    """Verrou exclusif inter-process. False si un autre push tourne deja.

    Le hook lance un push DETACHE a chaque ecriture du RETEX ; deux editions rapprochees
    produisent deux pushes simultanes qui lisent le meme tracking et creent chacun leur
    issue. Le second n'a rien a faire : ses entrees seront poussees par le premier, ou au
    prochain appel. Il abandonne donc silencieusement.

    Un verrou plus vieux que VERROU_PERIME_S est considere abandonne (process tue avant
    son nettoyage) et repris : sans ca, un seul crash bloquerait tous les pushes suivants.
    """
    if _creer_verrou(chemin):
        return True
    age = None
    try:
        age = time.time() - chemin.stat().st_mtime
    except OSError:
        pass
    if age is not None and age > VERROU_PERIME_S:
        log(log_path, f"WARN verrou perime ({int(age)}s), repris : {chemin}")
        with contextlib.suppress(OSError):
            chemin.unlink()
        return _creer_verrou(chemin)
    return False


def relacher_verrou(chemin: Path) -> None:
    with contextlib.suppress(OSError):
        chemin.unlink()


def _hash_marque(texte: str) -> str | None:
    m = re.search(r"_Hash\s*:\s*([0-9a-f]{6,})_", texte or "")
    return m.group(1) if m else None


def _gh_lire(chemin: str, jq: str) -> str | None:
    """Appelle `gh api` en lecture. None si l'appel echoue, quelle qu'en soit la cause."""
    try:
        r = subprocess.run(
            ["gh", "api", chemin, "--jq", jq],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None
    return r.stdout if r.returncode == 0 else None


def hashes_connus_de_l_issue(repo: str, numero: int) -> list:
    """Tous les hash que GitHub connait pour cette issue, du plus faisant foi au moins.

    Sert a arbitrer un conflit de numerotation : l'issue dit ce que GitHub contient
    REELLEMENT, la ou le tracking ne dit que ce que le dernier passage a cru.

    Le corps d'une issue creee avant le jeton de workspace est fige a sa creation : une
    mise a jour n'y ajoute qu'un commentaire. Ne regarder que le corps faisait donc
    echouer l'arbitrage des qu'une entree avait ete modifiee une fois -- mesure en
    conditions reelles : le hash courant etait dans un commentaire, pas dans le corps.

    L'ordre porte la decision quand plusieurs candidats correspondent :
      1. le corps  -- c'est ce que l'issue EST, et c'est ce qui departage une issue
         abimee par le ping-pong, dont les commentaires portent les DEUX contenus ;
      2. les commentaires, du plus recent au plus ancien -- l'etat le plus frais connu.

    Liste vide si la lecture echoue (gh absent, non authentifie, reseau, issue
    supprimee) : l'appelant se rabat alors sur le tracking puis sur l'ordre du fichier.
    """
    corps = _gh_lire(f"repos/{repo}/issues/{numero}", ".body")
    if corps is None:
        return []
    out = []
    h = _hash_marque(corps)
    if h:
        out.append(h)
    # Les commentaires sont un PLUS : leur lecture peut echouer sans invalider le corps.
    bruts = _gh_lire(f"repos/{repo}/issues/{numero}/comments", ".[].body")
    if bruts:
        # `--jq .[].body` rend un corps par ligne ; un corps multiligne est donc eclate.
        # On ne cherche qu'un marqueur par bloc, l'eclatement est sans consequence.
        vus = set(out)
        trouves = [x for x in (_hash_marque(l) for l in bruts.splitlines()) if x]
        for h in reversed(trouves):            # du plus recent au plus ancien
            if h not in vus:
                vus.add(h)
                out.append(h)
    return out


def _zones_commentees(texte: str) -> list:
    """Spans (debut, fin) des blocs de commentaire HTML structurels."""
    spans = [m.span() for m in HTML_COMMENT_BLOC_RE.finditer(texte)]
    reste = HTML_COMMENT_OUVERT_RE.search(texte)
    if reste and not any(d <= reste.start() < f for d, f in spans):
        spans.append(reste.span())
    return spans


def _entetes_vivants(texte: str) -> list:
    """En-tetes R-NNN du fichier, hors blocs commentes, dans l'ordre du fichier.

    Le gabarit livre contient un `### R-001` d'exemple dans un bloc commente : il n'est
    pas une entree, donc il ne doit ni compter ni etre renumerote. On l'ecarte avec les
    memes regles que le parseur, pour que les deux voient exactement les memes entrees.
    """
    zones = _zones_commentees(texte)
    return [
        m for m in HEADER_FICHIER_RE.finditer(texte)
        if not any(d <= m.start() < f for d, f in zones)
    ]


def decoller_texte(texte: str) -> tuple:
    """(texte, decollees) : DEUX fins de ligne du fichier (`\\r\\n` s'il en porte, sinon `\\n`) sont
    inserees avant chaque en-tete collee, hors blocs commentes (memes regles que le parseur).
    `decollees` : [{"id", "entete"}]. Sans en-tete collee, le texte est rendu tel quel."""
    zones = _zones_commentees(texte)
    fin = "\r\n" if "\r\n" in texte else "\n"
    morceaux, decollees, pos = [], [], 0
    for m in ENTETE_COLLEE_RE.finditer(texte):
        if any(d <= m.start() < f for d, f in zones):
            continue
        morceaux += [texte[pos:m.start("entete")], fin + fin]
        pos = m.start("entete")
        decollees.append({"id": m.group("id"), "entete": m.group("entete").rstrip("\r")})
    morceaux.append(texte[pos:])
    return "".join(morceaux), decollees


def decoller_entetes_fichier(retex_file: Path, dry_run: bool, log_path: Path) -> list:
    """Replace en debut de ligne, DANS LE FICHIER, une en-tete collee a la fin de la ligne
    precedente. Rend les identifiants corriges.

    Memes garanties que la renumerotation : seule l'insertion change (deux fins de ligne, celles
    du fichier), ecriture atomique, encodage et fins de ligne preserves, jamais en --dry-run (le
    parseur lit alors l'entree en memoire, et le signale). Sans cela, l'entree disparaissait sans
    un mot, son en-tete absorbee par le dernier champ de l'entree precedente.
    """
    if dry_run:
        return []
    try:
        with retex_file.open(encoding="utf-8", newline="") as f:
            texte = f.read()
    except (OSError, UnicodeDecodeError) as e:
        log(log_path, f"WARN en-tetes collees non verifiees (lecture du RETEX : {e.__class__.__name__})")
        return []
    neuf, decollees = decoller_texte(texte)
    if not decollees:
        return []
    tmp = None
    try:
        with tempfile.NamedTemporaryFile("w", delete=False, dir=str(retex_file.parent),
                                         encoding="utf-8", newline="") as tf:
            tf.write(neuf)
            tmp = tf.name
        # Relu juste avant d'etre remplace : le RETEX a pu etre ecrit pendant l'envoi (une entree
        # s'ecrit parfois en plusieurs editions). S'il a change depuis la lecture, rien n'est ecrit
        # -- rien du partenaire ne se perd, la correction attend le prochain envoi.
        with retex_file.open(encoding="utf-8", newline="") as f:
            if f.read() != texte:
                log(log_path, "WARN en-tete collee non corrigee : le RETEX a change pendant l'envoi ; "
                              "elle le sera au prochain envoi")
                return []
        os.replace(tmp, str(retex_file))
        tmp = None
    except (OSError, UnicodeDecodeError) as e:
        log(log_path, f"ERROR en-tete collee non corrigee dans le fichier ({e}) : {retex_file}")
        return []
    finally:
        if tmp:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
    for d in decollees:
        log(log_path, f"OK en-tete decollee {d['id']} : saut de ligne et ligne vide inseres avant '{d['entete'][:50]}'")
    return [d["id"] for d in decollees]


def choisir_qui_garde(groupe: list, eid: str, tracking: dict, repo: str, log_path: Path) -> int:
    """Parmi des entrees partageant un meme R-NNN, renvoie l'index de celle qui le garde.

    Cascade, du plus sur au plus degrade :
      1. une fiche de tracking porte un numero d'issue -> on lit les hash que GitHub
         connait pour elle (corps d'abord, puis commentaires du plus recent au plus
         ancien) et on designe l'entree qui correspond au premier d'entre eux  [exact]
      2. sinon / echec -> l'entree dont le hash est celui du tracking [le tracking peut
         etre incoherent si le ping-pong a eu lieu]
      3. sinon -> la premiere du fichier [aucune n'est poussee : le choix est indifferent,
         mesure -- les deux regles donnent le meme resultat]
    """
    fiche = tracking.get(eid) or {}
    numero = fiche.get("issue")
    if numero and repo:
        connus = hashes_connus_de_l_issue(repo, numero)
        if connus:
            # On parcourt les hash dans l'ordre de confiance, PAS les entrees : sur une
            # issue abimee par le ping-pong, les deux entrees figurent dans l'historique
            # et c'est le corps qui doit trancher.
            for rang, h_issue in enumerate(connus):
                for i, e in enumerate(groupe):
                    h = e.get("hash") or ""
                    if h == h_issue or h.startswith(h_issue) or h_issue.startswith(h):
                        origine = "corps" if rang == 0 else f"commentaire ({rang}e hash connu)"
                        log(log_path, f"INFO conflit {eid} : arbitre par l'issue #{numero}, {origine} (hash {h_issue[:8]})")
                        return i
            log(log_path, f"WARN conflit {eid} : aucun des {len(connus)} hash connus de l'issue "
                          f"#{numero} ne correspond a une entree, repli sur le tracking")
        else:
            log(log_path, f"WARN conflit {eid} : issue #{numero} illisible, repli sur le tracking")
    h_suivi = fiche.get("hash")
    if h_suivi:
        for i, e in enumerate(groupe):
            if e.get("hash") == h_suivi:
                log(log_path, f"INFO conflit {eid} : arbitre par le tracking (hash {h_suivi[:8]})")
                return i
    log(log_path, f"INFO conflit {eid} : aucune entree deja poussee, ordre du fichier")
    return 0


def renumeroter_doublons(retex_file: Path, entries: list, tracking: dict, repo: str,
                         log_path: Path, dry_run: bool) -> tuple:
    """Donne un numero libre aux entrees qui partagent un R-NNN. Renvoie (entries, changements).

    La regle d'unicite existe deja cote partenaire ("Chaque entree porte un identifiant
    unique (R-NNN)") mais rien ne la faisait respecter : le parseur acceptait deux R-024
    sans un mot. Consequence mesuree -- les deux entrees se partagent une seule case de
    tracking, chacune trouve le hash de l'autre, conclut "modifiee" et commente l'issue de
    l'autre. A chaque passage. #557 a accumule 111 commentaires alternes de cette facon.

    On renumerote AVANT tout appel GitHub : les numeros qui partent sont donc uniques, et
    la cle `R-NNN` du tracking redevient fiable.
    """
    par_id = {}
    for e in entries:
        par_id.setdefault(e["id"], []).append(e)
    conflits = {i: g for i, g in par_id.items() if len(g) > 1}
    if not conflits:
        return entries, []

    # `newline=""` DES LA LECTURE : sans lui, `read_text` traduit les CRLF en LF en
    # memoire et la reecriture -- qui, elle, ne traduit pas -- rend un fichier LF.
    # Le journal du partenaire ne doit pas changer de fins de ligne parce qu'on a
    # renumerote une entree.
    with retex_file.open(encoding="utf-8", newline="") as f:
        texte = f.read()
    # Le texte tel que le parseur le lit : en --dry-run, une en-tete collee n'est pas corrigee
    # dans le fichier, mais elle compte comme une en-tete (sinon les deux comptes divergent et la
    # renumerotation est abandonnee). Sans effet sur un fichier deja corrige.
    texte = decoller_texte(texte)[0]
    entetes = _entetes_vivants(texte)
    if len(entetes) != len(entries):
        # Desaccord entre ce que le parseur voit et ce que je vois dans le fichier :
        # je ne sais pas quelle ligne renumeroter, donc je ne touche a rien.
        log(log_path, f"ERROR renumerotation abandonnee : {len(entetes)} en-tetes dans le fichier "
                      f"pour {len(entries)} entrees parsees")
        return entries, []

    utilises = {int(m.group("id").split("-")[1]) for m in entetes}
    libre = max(utilises) + 1
    changements = []
    for eid, groupe in conflits.items():
        garde = choisir_qui_garde(groupe, eid, tracking, repo, log_path)
        for i, e in enumerate(groupe):
            if i == garde:
                continue
            nouveau = f"R-{libre:03d}"
            utilises.add(libre)
            libre += 1
            changements.append({"ancien": eid, "nouveau": nouveau, "titre": e.get("titre", ""),
                                "index": entries.index(e)})
            e["id"] = nouveau

    if dry_run:
        for c in changements:
            log(log_path, f"DRY-RUN renumerotation {c['ancien']} -> {c['nouveau']} ({c['titre'][:50]})")
        return entries, changements

    # Reecriture : on remplace le seul champ `id` de la ligne d'en-tete concernee, de la
    # fin vers le debut pour que les offsets restent valides.
    for c in sorted(changements, key=lambda x: -x["index"]):
        m = entetes[c["index"]]
        ligne = f"{m.group('diese')}{m.group('sep1')}{c['nouveau']}{m.group('reste')}"
        texte = texte[:m.start()] + ligne + texte[m.end():]

    # Ecriture atomique : le fichier du partenaire est son journal, on ne le laisse jamais
    # a moitie ecrit. Encodage et fins de ligne preserves de bout en bout : `newline=""`
    # a la LECTURE comme a l'ECRITURE -- l'un sans l'autre ne suffit pas.
    tmp = None
    try:
        with tempfile.NamedTemporaryFile("w", delete=False, dir=str(retex_file.parent),
                                         encoding="utf-8", newline="") as tf:
            tf.write(texte)
            tmp = tf.name
        os.replace(tmp, str(retex_file))
        tmp = None
    finally:
        if tmp:
            with contextlib.suppress(OSError):
                os.unlink(tmp)

    for c in changements:
        log(log_path, f"OK renumerotation {c['ancien']} -> {c['nouveau']} ({c['titre'][:50]})")
    return entries, changements


def push_one(entry: dict, config_path: Path, source_file: Path, update_issue: int | None,
             relabel_issue: int | None = None, workspace_id: str = "",
             titre_pose: str | None = None, hash_precedent: str | None = None,
             titre_seul: bool = False) -> dict:
    """Invoque push_entry.py et renvoie son JSON de sortie.

    `relabel_issue` : mode rattrapage (`--relabel`), exclusif de `update_issue`.
    `workspace_id` : jeton du workspace, prefixe du titre et pied de page de l'issue.
    """
    cmd = [
        "py",
        str(SCRIPT_DIR / "push_entry.py"),
        "--config",
        str(config_path),
        "--source-file",
        str(source_file),
        "--entry-json",
        json.dumps(entry, ensure_ascii=False),
    ]
    if relabel_issue is not None:
        cmd.extend(["--relabel", "--issue", str(relabel_issue)])
    elif update_issue is not None:
        cmd.extend(["--update", "--issue", str(update_issue)])
    if workspace_id:
        cmd.extend(["--workspace-id", workspace_id])
    if titre_pose is not None:
        cmd.extend(["--titre-pose", titre_pose])
    if hash_precedent is not None:
        cmd.extend(["--hash-precedent", hash_precedent])
    if titre_seul:
        cmd.append("--titre-seul")
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=DELAI_PUSH_ONE_S)
    except subprocess.TimeoutExpired:
        # Ne jamais laisser remonter : le passage planterait avant d'avoir ecrit son suivi.
        # L'appelant decide (une creation interrompue est peut-etre faite : voir main).
        return {"action": "timeout",
                "error": f"delai depasse : push_entry.py n'a pas repondu en {DELAI_PUSH_ONE_S} s"}
    except OSError as e:
        return {"action": "error", "error": f"push_entry.py n'a pas pu etre lance : {e}"}
    # Le JSON est lu QUEL QUE SOIT le code de retour : `pending-labels` sort en 1 et porte
    # l'issue creee. Le lire comme une erreur ferait recreer l'issue a chaque push.
    try:
        return json.loads(r.stdout) if r.stdout else {"action": "error", "error": r.stderr.strip()}
    except json.JSONDecodeError:
        return {"action": "error", "error": f"sortie non-JSON : {r.stdout[:200]}"}


def lire_permission(repo: str) -> str | None:
    """Niveau de droit du compte sur `repo`, en majuscules, ou None s'il n'a pas ete lu.

    Lecture seule (`gh repo view --json viewerPermission`). Sert a ne pas tenter un
    rattrapage de labels voue a l'echec : une seule lecture par passage, au lieu d'un
    refus de GitHub par entree en attente.
    """
    try:
        r = subprocess.run(
            ["gh", "repo", "view", repo, "--json", "viewerPermission",
             "--jq", ".viewerPermission"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None
    if r.returncode != 0:
        return None
    return (r.stdout or "").strip().upper() or None


def _manquants(demandes, poses):
    """Labels demandes absents de l'issue, ou None si l'etat reel n'est pas mesure."""
    if poses is None:
        return None
    # Sans tenir compte de la casse : GitHub rend le nom canonique du label, qui peut differer
    # de celui qu'ecrit le mapping du partenaire. Un label manquant le reste, quelle que soit
    # sa casse ; en revanche `Bug-Skill` pose et `bug-skill` demande n'est pas un ecart.
    presents = {p.lower() for p in poses}
    return [lbl for lbl in (demandes or []) if lbl.lower() not in presents]


def _dans_filtre(eid: str, ids_filter) -> bool:
    if ids_filter is None:
        return True
    m = re.search(r"\d+", eid)
    return bool(m) and int(m.group()) in ids_filter


def ecrire_suivi(tracking_path: Path, tracking: dict, log_path: Path) -> None:
    """Ecrit le suivi (atomique : temporaire puis remplacement). Appele DES qu'une fiche change.

    Le suivi n'etait ecrit qu'en fin de passage : une panne ulterieure du meme passage (un
    delai depasse pendant le rattrapage, mesure) perdait les issues creees plus tot, et le
    push suivant les recreait. Un echec d'ecriture est journalise ; la suivante reessaiera.
    """
    texte = json.dumps(tracking, ensure_ascii=False, indent=2, sort_keys=True)
    tmp = tracking_path.with_name(tracking_path.name + ".%d.tmp" % os.getpid())
    try:
        tmp.write_text(texte, encoding="utf-8")
        os.replace(tmp, tracking_path)
    except OSError:
        with contextlib.suppress(OSError):
            tmp.unlink()
        try:
            tracking_path.write_text(texte, encoding="utf-8")
        except OSError as e:
            log(log_path, f"ERROR suivi non ecrit ({e}) : {tracking_path}")


def toucher_verrou(verrou_path) -> None:
    """Rafraichit la date du verrou avant un appel qui peut durer jusqu'a DELAI_PUSH_ONE_S.

    Un verrou plus vieux que VERROU_PERIME_S est repris comme abandonne, d'apres sa date :
    sans ce rafraichissement, un passage long se le ferait prendre par un second push.
    """
    if verrou_path is not None:
        with contextlib.suppress(OSError):
            os.utime(verrou_path, None)


def _gh_json(chemin: str):
    """`gh api <chemin>` en lecture, decode en JSON. None si l'appel ou le decodage echoue."""
    try:
        r = subprocess.run(["gh", "api", chemin], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=30)
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout)
    except ValueError:
        return None


def lister_issues_du_compte(repo: str):
    """Les 100 dernieres issues creees par le compte sur `repo` (tous etats), ou None.

    Liste REST, et non recherche : la recherche de GitHub indexe avec retard, et l'issue
    qu'on cherche vient peut-etre d'etre creee.
    """
    login = (_gh_lire("user", ".login") or "").strip()
    if not login:
        return None
    donnees = _gh_json(f"repos/{repo}/issues?creator={login}&state=all"
                       "&sort=created&direction=desc&per_page=100")
    return donnees if isinstance(donnees, list) else None


def _age_s(horodatage, maintenant: datetime):
    """Age en secondes d'un horodatage ISO du suivi, ou None s'il est illisible."""
    try:
        return (maintenant - datetime.fromisoformat(str(horodatage))).total_seconds()
    except (TypeError, ValueError):
        return None


def resoudre_creations_incertaines(entries: list, tracking: dict, ids_filter, dry_run: bool,
                                   repo: str, log_path: Path) -> tuple:
    """Statue sur les entrees suivies `creation-incertaine`. Rend (retrouvees, restees).

    Une creation qui a depasse son delai a peut-etre abouti sur GitHub. Aucune des trois
    issues ne recree a l'aveugle :
      - une issue du compte porte le hash de l'entree -> elle est suivie ; ses labels,
        jamais relus, passent par le rattrapage ;
      - aucune ne le porte ET la creation date de plus de DELAI_AVANT_RECREATION_S -> la
        fiche est retiree, et ce passage cree l'issue, une fois ;
      - sinon (liste illisible, creation trop recente, --dry-run) -> elle reste incertaine,
        et c'est dit dans `errors`.
    """
    candidats = [eid for eid, fiche in sorted(tracking.items())
                 if isinstance(fiche, dict) and fiche.get("etat") == ETAT_INCERTAIN
                 and _dans_filtre(eid, ids_filter)]
    retrouvees, restees = [], []
    if not candidats:
        return retrouvees, restees
    if dry_run:
        for eid in candidats:
            restees.append({"id": eid, "raison": "dry-run : verification non tentee"})
        return retrouvees, restees

    issues = lister_issues_du_compte(repo)
    maintenant = datetime.now()
    for eid in candidats:
        fiche = tracking[eid]
        if issues is None:
            restees.append({"id": eid, "raison": "verification impossible : la liste des issues "
                                                 "du compte n'a pas pu etre lue"})
            continue
        empreinte = fiche.get("hash") or ""
        marque = "_Hash : %s_" % empreinte
        trouvees = sorted((i for i in issues if isinstance(i, dict) and empreinte
                           and marque in (i.get("body") or "")),
                          key=lambda i: i.get("number") or 0)
        if trouvees:
            premiere = trouvees[0]
            tracking[eid] = {"issue": premiere.get("number"), "hash": empreinte,
                             "url": premiere.get("html_url"),
                             "last_push": maintenant.isoformat(timespec="seconds"),
                             "etat": ETAT_ATTENTE, "labels_manquants": None}
            retrouvees.append({"id": eid, "issue": premiere.get("number"),
                               "autres_issues_au_meme_hash": [i.get("number")
                                                              for i in trouvees[1:]]})
            log(log_path, f"OK creation-incertaine {eid} : issue#{premiere.get('number')} "
                          f"retrouvee sur GitHub par son hash, suivie (labels a verifier)")
            continue
        age = _age_s(fiche.get("last_push"), maintenant)
        if age is not None and age >= DELAI_AVANT_RECREATION_S:
            del tracking[eid]
            log(log_path, f"INFO creation-incertaine {eid} : aucune issue du compte ne porte son "
                          f"hash apres {int(age)} s -- elle est creee par ce passage")
        else:
            restees.append({"id": eid, "raison": (
                "aucune issue du compte ne porte son hash, mais la creation date de moins de "
                "%d min : le gh interrompu peut encore l'achever ; revue au prochain push"
                % (DELAI_AVANT_RECREATION_S // 60))})
    return retrouvees, restees


def rattraper_en_attente(entries: list, tracking: dict, touches: set, ids_filter,
                         dry_run: bool, repo: str, config_path: Path, retex_file: Path,
                         log_path: Path, verrou_path=None,
                         niveau_lu=_NON_LU) -> tuple:
    """Pose les labels des entrees suivies `pending-labels`. Rend (rattrapes, en_attente).

    C'est la moitie de #974 qui manquait : l'etat `pending-labels` ne sert a rien si
    aucun passage ne le relit. Les regles :
      - on ne rattrape pas une entree touchee par ce passage (elle vient d'etre mesuree) ;
      - `--ids` borne aussi le rattrapage ; `--dry-run` n'appelle pas `gh` du tout ;
      - le droit est lu UNE fois : avec `READ`, rien n'est tente, et c'est dit ;
      - une entree sortie du fichier, ou sans numero d'issue, reste listee sans essai ;
      - seul ce que `push_entry.py --relabel` a RELU leve l'attente.
    """
    candidats = [eid for eid, fiche in sorted(tracking.items())
                 if isinstance(fiche, dict) and fiche.get("etat") == ETAT_ATTENTE
                 and eid not in touches and _dans_filtre(eid, ids_filter)]
    rattrapes, en_attente = [], []
    if not candidats:
        return rattrapes, en_attente

    def attendre(eid, raison):
        fiche = tracking[eid]
        en_attente.append({"id": eid, "issue": fiche.get("issue"),
                           "labels_manquants": fiche.get("labels_manquants"),
                           "raison": raison})

    par_id = {e["id"]: e for e in entries}
    faisables = []
    for eid in candidats:
        if eid not in par_id:
            attendre(eid, "entree absente du RETEX : labels non deductibles, rattrapage non tente")
        elif not tracking[eid].get("issue"):
            attendre(eid, "numero d'issue inconnu : rattrapage non tente")
        else:
            faisables.append(eid)
    if not faisables:
        return rattrapes, en_attente
    if dry_run:
        for eid in faisables:
            attendre(eid, "dry-run : rattrapage non tente")
        return rattrapes, en_attente

    niveau = lire_permission(repo) if niveau_lu is _NON_LU else niveau_lu
    if niveau in NIVEAUX_SANS_LABEL:
        for eid in faisables:
            attendre(eid, f"droit `{niveau}` sur le depot : poser un label exige `Triage` "
                          "(voir reference/setup-gh-cli.md), rattrapage non tente")
        log(log_path, f"WARN {len(faisables)} entree(s) en attente de labels (pending-labels) "
                      f"-- rattrapage non tente : droit `{niveau}` sur le depot")
        return rattrapes, en_attente

    for eid in faisables:
        fiche = tracking[eid]
        toucher_verrou(verrou_path)
        result = push_one(par_id[eid], config_path, retex_file, None,
                          relabel_issue=fiche["issue"])
        action = result.get("action")
        if action == "timeout":
            result = dict(result, error=result.get("error", "") +
                          " -- rattrapage retente au prochain push")
        if action in ("labels-rattrapes", "labels-complets"):
            fiche.pop("etat", None)
            fiche.pop("labels_manquants", None)
            rattrapes.append({"id": eid, "issue": fiche["issue"], "action": action,
                              "labels_applied": result.get("labels_applied")})
            log(log_path, f"OK rattrapage {eid} -> issue#{fiche['issue']} : {action}")
        else:
            manquants = _manquants(result.get("labels_requested"), result.get("labels_applied"))
            if manquants is not None:
                fiche["labels_manquants"] = manquants
            attendre(eid, result.get("error") or "rattrapage non abouti")
            log(log_path, f"WARN rattrapage {eid} issue#{fiche['issue']} : "
                          f"{result.get('error') or 'non abouti'}")
    return rattrapes, en_attente


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retex-file", required=True, help="Chemin vers RETEX-skills.md")
    parser.add_argument("--config", help="Chemin vers .retex-github.json (defaut : a cote du retex-file)")
    parser.add_argument("--tracking", help="Chemin vers .retex-pushed.json (defaut : a cote du retex-file)")
    parser.add_argument("--log", help="Chemin du fichier log (defaut : a cote du retex-file)")
    parser.add_argument(
        "--user-email",
        default=None,
        help="Sans effet : aucune identite n'est publiee (GitHub montre le compte).",
    )
    parser.add_argument("--backfill", action="store_true", help="Ignore le tracking, repousse tout")
    parser.add_argument("--yes-i-want-to-push-everything", action="store_true", help="Confirmation pour --backfill")
    parser.add_argument("--dry-run", action="store_true", help="Affiche ce qui serait pousse sans appeler gh")
    parser.add_argument(
        "--ids",
        help="Restreint le push aux seuls IDs listes (ex: R-021,R-022). Les entrees non "
        "listees ne sont ni poussees ni trackees (elles partiront a un prochain appel sans filtre).",
    )
    args = parser.parse_args()

    retex_file = Path(args.retex_file).resolve()
    if not retex_file.exists():
        print(json.dumps({"errors": [{"error": f"RETEX file introuvable : {retex_file}"}]}, ensure_ascii=False))
        return 1

    retex_dir = retex_file.parent
    # Resolution de config en cascade : --config explicite, sinon config LOCALE
    # (a cote du RETEX), sinon config GLOBALE utilisateur (~/.claude/).
    # Le tracking, lui, reste TOUJOURS local : la numerotation R-NNN est propre a
    # chaque workspace, un tracking partage provoquerait des collisions d'ID.
    local_config = retex_dir / ".retex-github.json"
    global_config = Path.home() / ".claude" / ".retex-github.json"
    if args.config:
        config_path = Path(args.config)
    elif local_config.exists():
        config_path = local_config
    else:
        config_path = global_config
    tracking_path = Path(args.tracking) if args.tracking else retex_dir / ".retex-pushed.json"
    log_path = Path(args.log) if args.log else retex_dir / ".retex-push.log"

    if not config_path.exists():
        msg = (
            "RETEX push NON CONFIGURE -- aucune config trouvee "
            f"(ni locale '{local_config}', ni globale '{global_config}'). "
            "Lancer : py .../init_config.py --retex-file <RETEX-skills.md> --repo <owner/name> "
            "(ajouter --global pour une config partagee entre workspaces). "
            f"Aucun RETEX n'est perdu : les entrees restent dans '{retex_file}' et restent "
            "poussables ensuite (--ids R-NNN pour une entree ecrite avant la configuration, "
            "--backfill --yes-i-want-to-push-everything pour toutes)."
        )
        print(json.dumps({"errors": [{"error": msg}]}, ensure_ascii=False))
        log(log_path, "Abort: RETEX push non configure (config locale+globale absentes)")
        return 1

    if args.backfill and not args.yes_i_want_to_push_everything:
        print(
            json.dumps(
                {
                    "errors": [
                        {
                            "error": "--backfill requiert aussi --yes-i-want-to-push-everything (garde-fou)"
                        }
                    ]
                }
            )
        )
        return 2

    # Workspace non initialise : config trouvee, aucun suivi a cote du RETEX. Rien ne part (code 1).
    # --dry-run reste permis : il n'envoie rien, montre ce qui partirait et porte le meme
    # message ; --backfill --yes-i-want-to-push-everything est le parcours explicite.
    non_initialise = None
    if not tracking_path.exists() and not args.backfill:
        non_initialise = MESSAGE_NON_INITIALISE % (config_path, tracking_path)
        if not args.dry_run:
            print(json.dumps({"errors": [{"error": non_initialise}]}, ensure_ascii=False))
            log(log_path, "Abort: workspace non initialise (config trouvee, aucun suivi a cote du RETEX)")
            return 1
        log(log_path, "WARN dry-run sur un workspace non initialise : un envoi reel refusera")

    # Verrou : un seul push a la fois par workspace. Pris AVANT la lecture du tracking,
    # sinon deux pushes concurrents liraient le meme etat et creeraient chacun leur issue.
    # Relache par atexit : couvre la sortie normale et l'exception ; le delai de peremption
    # couvre le process tue.
    verrou_path = retex_dir / VERROU_NOM
    if not prendre_verrou(verrou_path, log_path):
        log(log_path, "INFO push ignore : un autre push tourne deja (verrou pris)")
        print(json.dumps(
            {"pushed": [], "skipped": [{"reason": "push-concurrent-ignore"}], "errors": []},
            ensure_ascii=False))
        return 0
    atexit.register(relacher_verrou, verrou_path)

    # En-tete collee a la fin de la ligne precedente : corrigee dans le fichier AVANT le parsing
    # (jamais en --dry-run : le parseur la lit alors en memoire, et le signale).
    entetes_decollees = decoller_entetes_fichier(retex_file, args.dry_run, log_path)

    # Charger tracking. Lu aussi sous --backfill : ignore pour DECIDER (tout repart), garde
    # pour ECRIRE. Il partait vide puis etait reecrit : chaque fiche hors du passage (hors
    # --ids, OK, echec) etait effacee, et le push suivant renvoyait ces entrees sans confirmation.
    tracking = {}
    if tracking_path.exists():
        try:
            tracking = json.loads(tracking_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            if not args.backfill:
                # Repartir de zero enverrait toutes les entrees, sans la confirmation que le
                # backfill exige : on s'arrete, et on le dit.
                illisible = (f"suivi illisible ({tracking_path}) : rien n'est envoye -- le reparer ; "
                             "repartir de zero enverrait toutes les entrees")
                print(json.dumps({"errors": [{"error": illisible}]}, ensure_ascii=False))
                log(log_path, "ERROR " + illisible)
                relacher_verrou(verrou_path)
                return 1
            log(log_path, f"WARN: tracking illisible, repart de zero ({tracking_path})")

    try:
        parsed = parse_entries(retex_file)
    except Exception as e:
        log(log_path, f"ERROR: parse_entries : {e}")
        print(json.dumps({"errors": [{"error": str(e)}]}, ensure_ascii=False))
        relacher_verrou(verrou_path)
        return 1
    entries = parsed["entries"]
    for w in parsed.get("warnings", []):
        log(log_path, f"WARN parsing: {w}")
    # Ce que le parseur a signale part aussi dans la sortie : le journal seul ne se lit pas.
    avertissements_lecture = list(parsed.get("warnings", []))

    # Unicite des R-NNN, AVANT tout appel GitHub : deux entrees sous un meme numero se
    # partagent une seule case de tracking et finissent par commenter l'issue l'une de
    # l'autre, indefiniment. On leur donne un numero libre ici, donc ce qui part vers
    # GitHub est unique et la cle `R-NNN` du tracking redevient fiable.
    try:
        repo_cible = json.loads(config_path.read_text(encoding="utf-8")).get("repo", "")
    except (OSError, json.JSONDecodeError):
        repo_cible = ""
    try:
        entries, renumerotations = renumeroter_doublons(
            retex_file, entries, {} if args.backfill else tracking, repo_cible, log_path,
            args.dry_run)
    except Exception as e:
        # La renumerotation ne doit jamais empecher un push : au pire on pousse avec les
        # numeros d'origine, ce qui est le comportement d'avant.
        log(log_path, f"ERROR renumerotation ignoree : {e}")
        renumerotations = []

    ids_filter = _parse_ids(args.ids) if args.ids else None
    # Jeton du workspace : lu, ou tire et ecrit au premier envoi (jamais en --dry-run).
    workspace_id = identifiant_workspace(retex_dir, creer=not args.dry_run, log_path=log_path)

    pushed = []
    skipped = []
    errors = []
    avertissements = []
    en_attente_creees = 0
    touches = set()        # entrees pour lesquelles ce passage a appele push_entry.py
    droit = {"niveau": _NON_LU}   # lu au premier push REEL du passage, jamais deux fois
    droit_compte = None

    # Creations incertaines d'un passage precedent (delai depasse pendant une creation) :
    # on statue AVANT la boucle, pour qu'une entree retrouvee ne soit pas recreee, et
    # qu'une entree absente depuis longtemps soit creee par ce passage, une fois.
    retrouvees, restees = ([], []) if args.backfill else resoudre_creations_incertaines(
        entries, tracking, ids_filter, args.dry_run, repo_cible, log_path)
    for r in restees:
        errors.append({"id": r["id"], "action": ETAT_INCERTAIN, "issue": None,
                       "error": r["raison"] + " -- elle n'est jamais recreee a l'aveugle"})
        log(log_path, f"WARN {ETAT_INCERTAIN} {r['id']} : {r['raison']}")
    if retrouvees and not args.dry_run:
        ecrire_suivi(tracking_path, tracking, log_path)

    # Perimetre du devkit : noms du plugin lus sur le disque, une fois par passage.
    noms_plugin, perimetre_ko = noms_du_plugin()
    if perimetre_ko:
        log(log_path, "WARN " + perimetre_ko)

    for entry in entries:
        eid = entry["id"]

        # Filtre --ids : ne traiter que les IDs demandes ; les autres restent non pousses
        # ET non trackes (ils partiront a un prochain appel sans filtre).
        if ids_filter is not None:
            m = re.search(r"\d+", eid)
            if not m or int(m.group()) not in ids_filter:
                skipped.append({"id": eid, "reason": "hors-filtre-ids"})
                continue

        # Categorie=OK : par convention non poussable vers GitHub (cf. reference/issue-format.md).
        # Skip AVANT tout appel gh : le label 'categorie:ok' n'existe pas dans le depot, et ce
        # que fait gh sur un label absent (echec franc, ou issue creee sans lui) n'est pas mesure.
        cat = re.sub(r"\([^)]*\)", "", (entry.get("categorie") or "")).strip().upper()
        if cat == "OK":
            skipped.append({"id": eid, "reason": "categorie-ok-non-poussable"})
            continue

        # Hors perimetre du devkit : jamais suivie, donc revue a chaque envoi -- y compris une
        # entree deja publiee (sa mise a jour reste locale) et en --dry-run.
        if not perimetre_ko and hors_perimetre(entry, noms_plugin):
            skipped.append({"id": eid, "reason": RAISON_HORS_PERIMETRE})
            continue

        existing = tracking.get(eid) if not args.backfill else None
        # Fiche posee par init_config.py et jamais envoyee (aucune issue) : demandee nommement
        # par --ids, l'entree part comme une neuve. Sans cela, l'entree qui a motive la
        # configuration ne pouvait plus partir seule.
        if (existing and ids_filter is not None and existing.get("issue") is None
                and "skipped_at_init" in existing and not existing.get("etat")):
            existing = None

        # Creation incertaine non tranchee : ni creation ni mise a jour. Une mise a jour d'une
        # fiche sans numero d'issue serait une CREATION -- le doublon qu'on evite.
        if existing and existing.get("etat") == ETAT_INCERTAIN:
            skipped.append({"id": eid, "reason": ETAT_INCERTAIN})
            continue

        # Titre corrige seul (contenu inchange, hash egal) : repris sur l'issue creee par cette
        # version (sa fiche memorise le titre pose), sans commentaire. Sinon : inchangee.
        titre_seul = False
        if existing and existing.get("hash") == entry["hash"]:
            if not (existing.get("titre") and existing.get("issue") and not existing.get("etat")
                    and existing.get("titre_local") is not None
                    and entry.get("titre") != existing.get("titre_local")):
                skipped.append({"id": eid, "reason": "unchanged"})
                continue
            titre_seul = True

        if args.dry_run:
            action = "would_update" if existing else "would_create"
            pushed.append({"id": eid, "action": action, "issue": existing.get("issue") if existing else None})
            continue

        update_issue = existing.get("issue") if existing else None
        # Une issue creee par cette version : sa fiche memorise le titre pose, le jeton employe et
        # le hash publie -- sa mise a jour remplace titre et corps. Sans memoire (issue d'avant) :
        # le commentaire seul, sans jeton ; rien n'est rattrape.
        memoire = existing if existing and existing.get("titre") else None
        if droit["niveau"] is _NON_LU:
            # Une seule lecture (`gh repo view`, lecture seule), AVANT le premier appel qui
            # cree ou commente : le partenaire sait, avant que l'issue parte, que ses labels
            # ne seront pas poses. Le rattrapage du passage reprend ce niveau au lieu de le relire.
            droit["niveau"] = lire_permission(repo_cible) if repo_cible else None
            if droit["niveau"] in NIVEAUX_SANS_LABEL:
                droit_compte = {"niveau": droit["niveau"], "labels_applicables": False,
                                "message": MESSAGE_DROIT % droit["niveau"]}
                log(log_path, "WARN " + droit_compte["message"])
        touches.add(eid)
        toucher_verrou(verrou_path)
        result = push_one(entry, config_path, retex_file, update_issue,
                          workspace_id=(memoire.get("workspace", "") if memoire
                                        else ("" if update_issue else workspace_id)),
                          titre_pose=memoire.get("titre") if memoire else None,
                          hash_precedent=memoire.get("hash") if memoire else None,
                          titre_seul=titre_seul)
        action = result.get("action")

        if action == "timeout":
            if existing:
                # Mise a jour : l'issue existe et reste suivie ; le commentaire est retente au
                # prochain push (il a pu partir : un commentaire en double est possible).
                errors.append({"id": eid, "action": "timeout", "issue": update_issue,
                               "error": result.get("error", "delai depasse")
                                        + " -- mise a jour retentee au prochain push"})
                log(log_path, f"ERROR {eid} issue#{update_issue} : {result.get('error')}")
            else:
                # Creation : l'issue a peut-etre ete creee. La suivre comme incertaine, ecrire
                # le suivi TOUT DE SUITE, et ne jamais la recreer a l'aveugle.
                tracking[eid] = {"issue": None, "hash": entry["hash"], "url": None,
                                 "last_push": datetime.now().isoformat(timespec="seconds"),
                                 "etat": ETAT_INCERTAIN}
                ecrire_suivi(tracking_path, tracking, log_path)
                errors.append({"id": eid, "action": ETAT_INCERTAIN, "issue": None,
                               "error": result.get("error", "delai depasse")
                                        + " -- l'issue a peut-etre ete creee : elle sera "
                                          "cherchee sur GitHub par son hash au prochain push, "
                                          "et jamais recreee a l'aveugle"})
                log(log_path, f"ERROR {eid} : {result.get('error')} -- suivie en "
                              f"{ETAT_INCERTAIN}")
            continue

        # Ce que push_entry.py a MESURE sur l'issue apres coup. Ces trois champs etaient
        # jetes ici, et le hook ne lit rien d'autre : le controle des labels arrivait au
        # verdict sans jamais arriver chez ses consommateurs.
        labels_demandes = result.get("labels_requested") or []
        labels_poses = result.get("labels_applied")
        avertissement = result.get("warning")

        if action == "edition-refusee":
            # GitHub a refuse de remplacer le titre ou le corps : la mise a jour n'a pas abouti.
            # La fiche n'avance pas (ni hash, ni titre de l'entree) : elle est retentee au push
            # suivant, sans recommenter une version deja commentee.
            errors.append({"id": eid, "action": action, "issue": update_issue,
                           "error": result.get("error") or "edition de l'issue refusee",
                           "labels_requested": labels_demandes})
            log(log_path, f"ERROR {eid} issue#{update_issue} : {result.get('error')} -- fiche inchangee, "
                          "retentee au prochain push")
            continue

        if action == "issue-fermee":
            # Issue fermee : rien n'est envoye, la fiche reste telle quelle ; l'issue est relue
            # au passage suivant (rouverte, elle recoit la mise a jour).
            skipped.append({"id": eid, "reason": "issue-fermee", "issue": update_issue})
            log(log_path, f"INFO {eid} issue#{update_issue} fermee : ni edition ni commentaire")
            continue

        if action in ("created", "updated", "pending-labels"):
            issue_num = result.get("issue") or (existing.get("issue") if existing else None)
            fiche = {
                "issue":     issue_num,
                "hash":      entry["hash"],
                "url":       result.get("url") or (existing.get("url") if existing else None),
                "last_push": datetime.now().isoformat(timespec="seconds"),
            }
            # Memoire de l'issue -- titre pose, titre de l'entree, jeton employe : posee a la
            # creation, reportee ensuite. C'est elle qui fait d'une issue une issue de cette
            # version, dont titre et corps se reecrivent a la mise a jour.
            for cle in ("titre", "titre_local", "workspace"):
                if existing and cle in existing:
                    fiche[cle] = existing[cle]
            if update_issue is None and result.get("titre"):
                fiche["titre"] = result["titre"]
                fiche["titre_local"] = entry.get("titre")
                if workspace_id:
                    fiche["workspace"] = workspace_id
            elif memoire and action == "updated":
                fiche["titre_local"] = entry.get("titre")
                if (result.get("resync") or {}).get("titre") and result.get("titre"):
                    fiche["titre"] = result["titre"]
            manquants = _manquants(labels_demandes, labels_poses)
            # En attente : creee sans tous ses labels, ou creee sans que la relecture ait
            # abouti (il faudra la relire). Sur une mise a jour, l'attente d'avant est
            # GARDEE tant que la relecture ne montre pas l'issue complete : reecrire la
            # fiche sans elle faisait sortir l'entree du rattrapage.
            attente = (action == "pending-labels"
                       or (action == "created" and manquants is None)
                       or (action == "updated" and bool(existing)
                           and existing.get("etat") == ETAT_ATTENTE and manquants != []))
            if attente:
                fiche["etat"] = ETAT_ATTENTE
                fiche["labels_manquants"] = manquants
            tracking[eid] = fiche
            # Tout de suite : ce qui suit dans le passage (autres entrees, rattrapage) peut
            # echouer, et une issue creee sans suivi ecrit serait recreee au push suivant.
            if not args.dry_run:
                ecrire_suivi(tracking_path, tracking, log_path)
            if action == "pending-labels":
                # L'issue existe mais n'est pas triable : c'est une ERREUR, qui porte son
                # numero et son URL -- sans eux, on la recreerait (#974).
                en_attente_creees += 1
                errors.append({
                    "id":               eid,
                    "action":           action,
                    "issue":            issue_num,
                    "url":              result.get("url"),
                    "error":            result.get("error") or "labels non poses sur l'issue",
                    "labels_requested": labels_demandes,
                    "labels_applied":   labels_poses,
                })
                log(log_path, f"ERROR {eid} issue#{issue_num} : "
                              f"{result.get('error') or 'labels non poses sur l issue'} "
                              f"-- suivie en {ETAT_ATTENTE}, rattrapee par un push ulterieur "
                              "fait avec le droit `triage`")
            else:
                pushed.append({
                    "id":               eid,
                    "issue":            issue_num,
                    "action":           action,
                    "url":              result.get("url"),
                    "labels_requested": labels_demandes,
                    "labels_applied":   labels_poses,
                    "warning":          avertissement,
                    "resync":           result.get("resync"),
                })
                log(log_path, f"OK {action} {eid} -> issue#{issue_num}")
        else:
            errors.append({
                "id":               eid,
                "error":            result.get("error", "unknown"),
                "labels_requested": labels_demandes,
            })
            log(log_path, f"ERROR {eid} : {result.get('error', 'unknown')}")

        if avertissement:
            avertissements.append({
                "id":               eid,
                "issue":            result.get("issue") or update_issue,
                "warning":          avertissement,
                "labels_requested": labels_demandes,
                "labels_applied":   labels_poses,
            })
            log(log_path, f"WARN {eid} issue#{result.get('issue') or update_issue} : {avertissement}")

    # Rattrapage des entrees en attente de labels : l'etat ne sert a rien si aucun passage
    # ne le relit. Hors --backfill (le suivi y est ignore, il n'y a rien a relire).
    rattrapes, en_attente = ([], []) if args.backfill else rattraper_en_attente(
        entries, tracking, touches, ids_filter, args.dry_run, repo_cible, config_path,
        retex_file, log_path, verrou_path, niveau_lu=droit["niveau"])

    # Sauver tracking (deja ecrit au fil du passage ; cette ecriture porte le rattrapage).
    if not args.dry_run:
        ecrire_suivi(tracking_path, tracking, log_path)

    sortie = {"pushed": pushed, "skipped": skipped, "errors": errors}
    if droit_compte:
        sortie["droit_compte"] = droit_compte
    if retrouvees:
        sortie["creations_retrouvees"] = retrouvees
    # Une issue creee sans tous ses labels n'est pas triable : c'etait le cas nominal du
    # partenaire externe, rapporte en succes complet (`errors: []`). C'est desormais une
    # erreur, listee avec son issue, et la cause la plus frequente est dite -- au
    # conditionnel : le script ne l'a pas mesuree, il en a mesure l'effet.
    if en_attente_creees:
        log(log_path, f"ERROR {en_attente_creees} issue(s) creee(s) sans tous leurs labels, "
                      f"suivies en {ETAT_ATTENTE} -- cause la plus frequente : compte sans "
                      "droit `triage` (voir reference/setup-gh-cli.md)")
    # Les avertissements ne portent plus que ce qui n'est pas une erreur : une relecture
    # impossible (« non verifies »), ou un ecart constate sur une mise a jour -- qui ne
    # pose aucun label, donc n'impute rien au droit du compte.
    if avertissements:
        sortie["warnings"] = avertissements
        log(log_path, f"WARN {len(avertissements)} avertissement(s) : labels, titre ou corps de l'issue "
                      "(voir la clef `warnings` de la sortie)")
    if rattrapes:
        sortie["labels_rattrapes"] = rattrapes
    if en_attente:
        sortie["labels_en_attente"] = en_attente
    # Les renumerotations modifient le FICHIER du partenaire : elles doivent etre visibles
    # dans la sortie, pas seulement dans le log. Il a pu citer l'ancien numero ailleurs.
    if renumerotations:
        sortie["renumerotations"] = [
            {"ancien": c["ancien"], "nouveau": c["nouveau"], "titre": c["titre"]}
            for c in renumerotations
        ]
    if entetes_decollees:
        sortie["entetes_decollees"] = entetes_decollees
    if avertissements_lecture:
        sortie["avertissements_lecture"] = avertissements_lecture
    if perimetre_ko:
        sortie["perimetre_non_applique"] = perimetre_ko
    if non_initialise:
        sortie["workspace_non_initialise"] = non_initialise
    print(json.dumps(sortie, ensure_ascii=False, indent=2))
    # Relache des la fin du push, sans attendre la sortie du process : le verrou ne doit
    # couvrir que la section critique. atexit reste enregistre comme filet pour le chemin
    # d'exception.
    relacher_verrou(verrou_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
