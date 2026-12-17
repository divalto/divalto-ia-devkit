"""
Pousse UNE entree RETEX vers GitHub via `gh` CLI.

Trois modes :
  - (defaut)               cree une issue ;
  - --update --issue N     met a jour l'issue existante, qu'il lit d'abord : fermee, rien ne
                           part ; creee par cette version (--titre-pose / --hash-precedent),
                           son titre et son corps sont remplaces, puis la nouvelle version
                           part en commentaire (une seule fois par version) ; --titre-seul :
                           le titre, sans commentaire. Une edition refusee rend
                           `edition-refusee` (code 1) : la mise a jour sera retentee.
                           Ne pose AUCUN label ;
  - --relabel --issue N    rattrapage : pose sur l'issue les labels que l'entree implique
                           et qu'elle ne porte pas, puis relit (rien sur une issue fermee).
Lit l'entree au format JSON (cf. parse_retex_entries.py) sur stdin ou --entry-json.
Lit la config (.retex-github.json) pour determiner repo + labels.

Sortie JSON sur stdout -- MEME FORME sur tous les chemins :

    {
      "action":           "created" | "pending-labels" | "updated" | "issue-fermee"
                          | "edition-refusee" | "labels-rattrapes" | "labels-complets" | "error",
      "issue":            <int ou null>,
      "url":              "<url ou null>",
      "labels_requested": [...],          # ce que l'entree implique (categorie + severite)
      "labels_applied":   [...] | null,   # ce que l'issue PORTE, relu sur GitHub
      "warning":          "<message>" | null,
      "error":            "<message si action=error ou pending-labels>" | null,
      "resync":           {"titre": <bool>, "corps": <bool>} | null,
                                          # mise a jour : ce qui a ete remplace sur l'issue
      "titre":            "<titre pose a la creation, ou reecrit>" | null
    }

`pending-labels` : l'issue EXISTE (son numero et son URL sont rendus), mais la relecture
montre que des labels demandes n'y sont pas. C'est une ERREUR explicite (#974) -- l'issue
n'est pas triable -- et non un succes : GitHub ignore en silence les labels d'un compte
sans droit `triage`, `gh` sort en 0, et c'etait rapporte `created`. Le mode `--relabel`
les rattrape quand le droit le permet.

Le champ `labels` n'existe plus. Le meme nom y designait deux choses : les labels
REELLEMENT POSES sur le chemin `created`, les labels DEMANDES sur les chemins `--update`
et erreur. Un consommateur ne pouvait pas savoir lequel il tenait (cf. issues #806, #851,
#940, #974). Les deux sens portent chacun le leur.

`labels_applied` a `null` quand l'etat reel n'a PAS ete mesure (aucune issue, ou relecture
impossible) : c'est different de la liste vide, qui dit « mesure, et rien n'est pose ».
Une relecture impossible est DITE (`warning` « labels non verifies »), jamais tue.

Exit codes : 0 succes, 1 erreur applicative (dont `pending-labels`), 2 erreur d'usage.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def load_config(path: Path) -> dict:
    if not path.exists():
        return {
            "labels_default":    ["retex"],
            "labels_categorie":  {},
            "labels_severite":   {},
        }
    return json.loads(path.read_text(encoding="utf-8"))


def derive_labels(entry: dict, config: dict) -> list:
    labels = list(config.get("labels_default", ["retex"]))
    categorie = (entry.get("categorie") or "").strip()
    severite = (entry.get("severite") or "").strip()

    # categorie peut contenir plusieurs valeurs separees par + / ,
    # On retire D'ABORD toute note entre parentheses : elle peut contenir une virgule
    # (ex "BUG-SKILL (au depart, c'etait SUGGESTION)") qui serait sinon prise pour un
    # separateur et produirait un label parasite ("c'etait suggestion)").
    if categorie:
        cat_map = config.get("labels_categorie", {})
        cat_clean = re.sub(r"\([^)]*\)", "", categorie)
        for tok in [t.strip() for t in re.split(r"[+,]", cat_clean)]:
            tok_clean = tok.strip().upper()
            if not tok_clean:
                continue
            label = cat_map.get(tok_clean)
            if label:
                labels.append(label)
            else:
                labels.append(f"categorie:{tok_clean.lower()}")

    if severite:
        sev_map = config.get("labels_severite", {})
        sev_clean = re.sub(r"\([^)]*\)", "", severite).strip().upper()
        label = sev_map.get(sev_clean)
        if label:
            labels.append(label)
        else:
            labels.append(f"severite:{sev_clean.lower()}")

    # dedup en preservant l'ordre
    seen = set()
    out = []
    for lbl in labels:
        if lbl and lbl not in seen:
            seen.add(lbl)
            out.append(lbl)
    return out


def ligne_classification(entry: dict) -> str:
    """Categorie et Severite, en clair dans le corps de l'issue -- toujours.

    Le corps est la SEULE zone qu'un compte en lecture peut ecrire : poser un label exige
    le droit `triage` ou `push`, et GitHub ignore en silence les labels demandes par un
    compte qui ne l'a pas. Faire porter la classification par les seuls labels revenait
    donc a la perdre pour le cas nominal du partenaire externe -- mesure : 22 issues
    arrivees sans categorie ni severite (issues #806, #848, #851, #940, #1042).

    Forme stable, lisible par un humain comme par un script :

        **Categorie** : <valeur> | **Severite** : <valeur>

    Inconditionnelle : une entree sans categorie porte la ligne quand meme, avec la
    mention « non renseignee ». Une ligne qui n'apparait que parfois n'est pas un format.

    N'entre dans aucun hash : le hash d'une entree ne porte que ses 8 champs, calcules par
    `parse_retex_entries.py`. Ajouter cette ligne ne declenche donc aucun faux « modifie ».
    """
    cat = (entry.get("categorie") or "").strip() or "_(non renseignee)_"
    sev = (entry.get("severite") or "").strip() or "_(non renseignee)_"
    return f"**Categorie** : {cat} | **Severite** : {sev}"


# --------------------------------------------------------------------------------------
# Ce qui part sur un depot qui peut etre public. La regle d'ecriture du RETEX fait ecrire
# tout chemin du poste sous une forme generique (`{workspace}/sources/...`) ; ce filet
# rattrape a l'envoi ce qui reste, sur le TITRE et sur le CORPS ENTIER, en dernier : tous les
# champs (`Skill(s)` compris), le bandeau et le pied de page. Il ne touche ni au fichier local
# ni au hash. Les libelles que ce script fabrique (intitules, `_Workspace : `, `_Hash : `...)
# sont gardes tels quels pendant le passage (`masquer_texte_publie`) : le pied de page sert a
# retrouver l'issue et a garder son corps. Le filtre de perimetre lit, lui, le texte d'origine.
#
# Les remplacements s'ecrivent entre accolades : une forme en chevrons (`<client>`) a l'air
# d'une balise HTML, et une issue GitHub peut la retirer a l'affichage.
#
# Ordre fixe :
#   1. un chemin SOUS la racine du workspace devient {workspace} suivi de son chemin relatif :
#      ses sous-dossiers (sources, objets...) sont generiques ;
#   2. TOUT autre chemin absolu, quelle que soit sa forme -- lecteur `X:\` ou `X:/`, Git Bash
#      `/c/...`, `/mnt/c/...`, partage `\\serveur\...` ou `//serveur/...`, `\\?\...`,
#      `file://...`, `/home/<session>/...`, profil Windows compris -- et tout chemin qui part
#      d'une variable (`~/`, `%NOM%\`, `$env:NOM\`, `$NOM/`, `${NOM}/`) devient
#      {chemin du poste}, suivi du seul nom de fichier s'il y en a un : aucun de ses dossiers
#      ne part. Un dossier suivi du separateur du chemin peut porter n'importe quel caractere
#      (`L'Atelier du Bois`, `Dupont, Fils et Cie`) ;
#   3. une adresse e-mail devient {adresse} ;
#   4. le nom du dossier du workspace -- le plus souvent celui du client --, en mot entier (un
#      `_` le separe ; une lettre, un chiffre ou un tiret le prolonge : `naming-diva-entities`
#      reste intact), devient {client} ; jamais s'il est un mot technique (voir
#      `nom_de_client`), jamais dans un remplacement deja pose (`{workspace}`).
# Le filet ne reconnait que ces formes : un nom de serveur ecrit hors d'un chemin, ou un nom
# de client qui n'est pas celui du dossier, part tel quel. C'est la regle d'ecriture qui les
# retire.
# --------------------------------------------------------------------------------------
MARQUEUR_WORKSPACE = "{workspace}"
MARQUEUR_CHEMIN = "{chemin du poste}"
MARQUEUR_ADRESSE = "{adresse}"
MARQUEUR_CLIENT = "{client}"

# Formes longues ramenees a leur forme usuelle avant tout : `\\?\UNC\srv\...` -> `\\srv\...`,
# `\\?\C:\...` -> `C:\...`, `file:///C:/...` -> `C:/...`, `file://srv/...` -> `//srv/...`.
_FORMES_LONGUES = (
    (re.compile(r"(?i)\\\\\?\\UNC\\"), lambda m: "\\\\"),
    (re.compile(r"\\\\\?\\(?=[A-Za-z]:\\)"), lambda m: ""),
    (re.compile(r"(?i)(?<!\w)file:///(?=[A-Za-z]:/)"), lambda m: ""),
    (re.compile(r"(?i)(?<!\w)file://"), lambda m: "//"),
)
# Ce qui peut preceder le debut d'un chemin absolu sans en faire partie (pas une URL, pas la
# suite d'un mot, pas un remplacement deja pose).
_AVANT = r"(?<![\w/.:>}~-])"
# Debut d'un chemin absolu, apres retour des formes longues a leur forme usuelle.
DEBUT_CHEMIN_RE = re.compile(
    r"(?<![\\/\w])\\\\(?=[^\\/\s])"          # \\serveur\...
    r"|" + _AVANT + r"//(?=[^/\s])"          # //serveur/...
    r"|(?<![A-Za-z0-9])[A-Za-z]:[\\/]"       # C:\... ou C:/...
    r"|" + _AVANT + r"/mnt/[A-Za-z]/"        # /mnt/c/...
    r"|" + _AVANT + r"/home/"                # /home/<session>/...
    r"|" + _AVANT + r"/[A-Za-z]/"            # /c/... (Git Bash)
    # un chemin qui part d'une variable : ~/..., %NOM%\..., $env:NOM\..., $NOM/..., ${NOM}/...
    r"|(?<![\w~%$}])(?:~|%[A-Za-z_][\w()]*%|\$env:[A-Za-z_]\w*|\$\{[A-Za-z_]\w*\}|\$[A-Za-z_]\w*)[\\/]")
# Un mot d'un segment de chemin : ni separateur, ni blanc, ni ce qui ferme une citation ou une
# phrase, ni accolade (un remplacement deja pose n'est jamais relu comme un chemin).
_MOT_RE = re.compile(r"[^\\/\s`'\"<>|()\[\],;:*?{}]+")
# Un nom de fichier : une extension apres le nom.
_FICHIER_RE = re.compile(r"^[^.].*\.[A-Za-z0-9]{1,8}$")
ADRESSE_RE = re.compile(r"(?<![\w.+-])[\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
# Le nom du dossier du workspace n'est JAMAIS remplace s'il est un mot technique : il abimerait
# le texte (`naming-diva-entities`, « ERP Divalto X13 ») sans rien cacher. Mots techniques :
# un nom du plugin ou d'un de ses skills (lus sur le disque), `diva`, `divalto`, `erp`, un
# numero de version (`x13`, `x.13`, `v7`, `7.5e`...) et tout mot de moins de 4 lettres.
NOM_DOSSIER_MIN = 4
MOTS_TECHNIQUES = {"diva", "divalto", "erp", "divalto-devkit", "diva-mcp", "divalto-devkit-init"}
VERSION_RE = re.compile(r"(?i)^(?:x|v|version)?[ ._-]?\d+(?:[._]\d+)*[a-z]?$")


def racine_du_workspace(source_file):
    """Le repertoire du RETEX-skills.md, en chemin absolu (un chemin relatif l'est depuis le
    repertoire courant) ; None s'il ne peut pas l'etre. Il n'est pas resolu ici : sa graphie
    donnee est gardee, le filet reconnait en plus sa forme resolue et sa forme courte."""
    try:
        return Path(os.path.abspath(source_file)).parent
    except (TypeError, ValueError, OSError):
        return None


def _forme_courte(chemin: Path):
    """La forme 8.3 du chemin sous Windows (`PROGRA~1`), ou None."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        tampon = ctypes.create_unicode_buffer(1024)
        n = ctypes.windll.kernel32.GetShortPathNameW(str(chemin), tampon, 1024)
        return tampon.value if 0 < n < 1024 else None
    except (AttributeError, OSError, ValueError):
        return None


def _motif_segment(segment: str) -> str:
    return "".join(r"(?: |%20)" if c == " " else re.escape(c) for c in segment)


def _motif_racine(forme: str):
    """Motif d'une graphie de la racine : casse, `\\` ou `/`, `%20`, `/c/...`, `/mnt/c/...`."""
    s = forme.replace("/", "\\").rstrip("\\")
    if len(s) >= 2 and s[1] == ":":
        d = re.escape(s[0])
        tete = r"(?:(?<![A-Za-z0-9])" + d + r":|(?<![\w/])/mnt/" + d + r"|(?<![\w/.:])/" + d + r")"
        segments = [x for x in s[2:].split("\\") if x]
        if not segments:
            return None                 # un lecteur seul n'est pas une racine reconnaissable
        corps = "".join(r"[\\/]{1,2}" + _motif_segment(x) for x in segments)
    elif s.startswith("\\\\"):
        segments = [x for x in s[2:].split("\\") if x]
        if not segments:
            return None
        tete = r"(?<![\w\\/])[\\/]{2}"
        corps = _motif_segment(segments[0]) + "".join(r"[\\/]{1,2}" + _motif_segment(x)
                                                       for x in segments[1:])
    else:
        return None
    return tete + corps + r"(?![\w-]|\.\w)"


def _sessions_du_poste() -> set:
    """Les noms de session de ce poste, en minuscules : un profil cite les porte en entier."""
    noms = set()
    try:
        noms.add(Path.home().name)
    except (RuntimeError, OSError):
        pass
    noms |= {os.environ.get("USERNAME", ""), os.environ.get("USER", "")}
    return {n.lower() for n in noms if len(n) >= 2 and not re.search(r"[\\/]", n)}


def _mots(texte: str, pos: int) -> list:
    """Les mots d'un segment a partir de `pos` : [(debut, fin)], separes par une espace simple ;
    un mot qui finit une phrase (« . », « ! ») est le dernier."""
    mots = []
    m = _MOT_RE.match(texte, pos)
    while m:
        mots.append(m.span())
        if m.group().endswith((".", "!")) or m.end() >= len(texte) or texte[m.end()] != " ":
            break
        m = _MOT_RE.match(texte, m.end() + 1)
    return mots


def _segment_interieur(texte: str, pos: int, sep: str):
    """Fin d'un segment INTERIEUR qui commence a `pos` -- tout caractere jusqu'au separateur du
    chemin, sauf une fin de ligne (`L'Atelier du Bois`, `Dupont, Fils et Cie`, `Zz (Lyon)`) --, ou
    None : aucun separateur sur la ligne, un segment qui finit par un blanc (un nom de dossier
    n'en garde pas), ou un autre debut de chemin dans le segment (« dossier, puis D:\\... » :
    c'est un second chemin, masque a son tour)."""
    j = texte.find(sep, pos)
    if j <= pos:
        return None
    segment = texte[pos:j]
    if "\n" in segment or "\r" in segment or segment[-1].isspace():
        return None
    if DEBUT_CHEMIN_RE.search(segment + sep, 1):
        return None
    return j


def _fin_du_chemin(texte: str, pos: int, sep: str, precedent: str, sessions: set):
    """(fin, nom_de_fichier) d'un chemin absolu dont les segments commencent a `pos`.

    Un segment INTERIEUR -- suivi du separateur du chemin -- prend tout caractere sauf le
    separateur et une fin de ligne (`_segment_interieur` : « OneDrive - Exemple SA », « L'Atelier
    du Bois ») ; suivi de l'autre separateur, un seul mot (« dir/sous-dir » dans un chemin `\\`).
    Le DERNIER segment : un nom de fichier
    (avec son extension) est garde ; un dossier ou une session part, avec les mots qui le
    suivent et commencent par une majuscule ou un chiffre (« Jean Dupont », « Societe
    Exemple ») ; le nom de session de ce poste, apres `Users` ou `home`, part en entier."""
    autre = "/" if sep == "\\" else "\\"
    while True:
        while pos < len(texte) and texte[pos] in "\\/":
            pos += 1                                  # separateurs doubles (chemin echappe)
        if precedent.lower() in ("users", "home"):
            session = next((s for s in sorted(sessions, key=len, reverse=True)
                            if texte[pos:pos + len(s)].lower() == s
                            and not re.match(r"[\w-]", texte[pos + len(s):pos + len(s) + 1])), None)
            if session is not None:
                fin = pos + len(session)
                if fin < len(texte) and texte[fin] in "\\/":
                    precedent, pos = texte[pos:fin], fin
                    continue
                return fin, None
        interieur = _segment_interieur(texte, pos, sep)
        if interieur is not None:
            precedent, pos = texte[pos:interieur], interieur
            continue
        mots = _mots(texte, pos)
        if not mots:
            return pos, None
        if mots[0][1] < len(texte) and texte[mots[0][1]] == autre:
            precedent, pos = texte[mots[0][0]:mots[0][1]], mots[0][1]   # un mot, puis l'autre separateur
            continue
        d, f = mots[0]
        premier = texte[d:f].rstrip(".!")
        if _FICHIER_RE.match(premier):
            return d + len(premier), premier
        fin = d + len(premier)
        if not texte[d:f].endswith((".", "!")):
            for d2, f2 in mots[1:]:
                mot = texte[d2:f2]
                if not (mot[0].isupper() or mot[0].isdigit()):
                    break
                fin = d2 + len(mot.rstrip(".!"))
                if mot.endswith((".", "!")):
                    break
        return fin, None


def _remplacer_chemins_absolus(texte: str) -> str:
    """Regle 2 : tout chemin absolu -> {chemin du poste} et, s'il y en a un, son nom de fichier."""
    sessions = _sessions_du_poste()
    morceaux, pos = [], 0
    while True:
        m = DEBUT_CHEMIN_RE.search(texte, pos)
        if not m:
            break
        debut = m.group()
        sep = "\\" if debut.endswith("\\") else "/"
        fin, fichier = _fin_du_chemin(texte, m.end(), sep, "home" if debut == "/home/" else "",
                                      sessions)
        morceaux += [texte[pos:m.start()], MARQUEUR_CHEMIN + (sep + fichier if fichier else "")]
        pos = fin
    morceaux.append(texte[pos:])
    return "".join(morceaux)


def _noms_des_skills() -> set:
    """Les skills du plugin, lus sur le disque (repertoires voisins qui portent un SKILL.md)."""
    try:
        racine = Path(__file__).resolve().parent.parent.parent
        return {p.name.lower() for p in racine.iterdir() if (p / "SKILL.md").is_file()}
    except OSError:
        return set()


def nom_de_client(racine):
    """Le nom du dossier du workspace a retirer du texte publie, ou None s'il est un mot
    technique (voir MOTS_TECHNIQUES) : le remplacer abimerait le texte sans rien cacher."""
    if racine is None:
        return None
    try:
        nom = Path(racine).resolve().name     # jamais la forme courte (`ZZCLIE~1`)
    except (OSError, RuntimeError):
        nom = Path(racine).name
    bas = nom.lower()
    if (len(nom) < NOM_DOSSIER_MIN or bas in MOTS_TECHNIQUES or VERSION_RE.match(nom)
            or bas in _noms_des_skills()):
        return None
    return nom


def masquer_chemins_du_poste(texte: str, racine) -> str:
    """Le texte tel qu'il peut partir sur un depot public (voir le bloc ci-dessus)."""
    if not texte:
        return texte
    for motif, remplacement in _FORMES_LONGUES:
        texte = motif.sub(remplacement, texte)
    if racine is not None:
        racine = Path(racine)
        formes = {str(racine)}
        try:
            formes.add(str(racine.resolve()))
        except (OSError, RuntimeError):
            pass
        courte = _forme_courte(racine)
        if courte:
            formes.add(courte)
        for forme in sorted(formes, key=len, reverse=True):
            motif = _motif_racine(forme)
            if motif:
                texte = re.sub(motif, lambda m: MARQUEUR_WORKSPACE, texte, flags=re.IGNORECASE)
    texte = _remplacer_chemins_absolus(texte)
    texte = ADRESSE_RE.sub(lambda m: MARQUEUR_ADRESSE, texte)
    nom = nom_de_client(racine)
    if nom:
        texte = re.sub(r"(?<![A-Za-z0-9{-])" + _motif_segment(nom) + r"(?![A-Za-z0-9}-])",
                       lambda m: MARQUEUR_CLIENT, texte, flags=re.IGNORECASE)
    return texte


def format_titre(entry: dict, workspace_id: str = "", racine=None) -> str:
    """`[ws-xxxxxxxx R-NNN] titre` avec un jeton de workspace, `[R-NNN] titre` sans. Le titre
    de l'entree passe au filet ; le prefixe, fabrique par ce script, n'y passe pas."""
    prefixe = f"{workspace_id} {entry.get('id')}" if workspace_id else f"{entry.get('id')}"
    return f"[{prefixe}] {masquer_chemins_du_poste(entry.get('titre'), racine)}"


# Les libelles que `format_body` fabrique. Le corps entier passe au filet, en dernier ; ces
# libelles y sont gardes tels quels : un workspace nomme `Workspace`, `Hash` ou `Description`
# ne doit casser ni le pied de page (`_Hash : ..._` et `_Workspace : ..._` retrouvent l'issue et
# gardent son corps a la mise a jour), ni les intitules que le consommateur relit.
LIBELLES_FABRIQUES = (
    "> RETEX pousse automatiquement via le skill `pushing-retex-to-github`.",
    "> Source : ", "**Categorie** : ", " | **Severite** : ", "_(non renseignee)_", "_(non renseigne)_",
    "## Resultat", "## Skill(s) concerne(s)", "## Description", "## Reproduction", "## Contournement",
    "## Suggestion", "_Date d'origine : ", "_ID local : ", "_Workspace : ", "_Hash : ",
)


def masquer_texte_publie(texte: str, racine) -> str:
    """Le filet sur un texte que ce script a mis en forme, ses libelles fabriques gardes tels
    quels : chacun est remplace, le temps du passage, par une marque entouree de fins de ligne
    -- aucune regle du filet ne la traverse ni ne la lit comme un mot --, puis remis."""
    gardes = []
    for i, libelle in enumerate(sorted(LIBELLES_FABRIQUES, key=len, reverse=True)):
        if libelle in texte:
            marque = "\n\x00%d\x00\n" % i
            texte = texte.replace(libelle, marque)
            gardes.append((marque, libelle))
    texte = masquer_chemins_du_poste(texte, racine)
    for marque, libelle in gardes:
        texte = texte.replace(marque, libelle)
    return texte


def format_body(entry: dict, source_file: str, workspace_id: str = "") -> str:
    """Le corps de l'issue. Aucune identite (GitHub montre deja le compte qui a cree l'issue),
    et du `RETEX-skills.md` seulement son NOM : le depot cible peut etre public. Le corps ENTIER
    passe au filet, en dernier (`masquer_texte_publie`) -- tous les champs, `Skill(s)` compris,
    bandeau et pied de page compris, leurs libelles gardes tels quels --, la racine du
    workspace etant le repertoire de `source_file` (un chemin relatif l'est depuis le
    repertoire courant). Le jeton du workspace entre au pied de page s'il est donne."""
    parts = [
        "> RETEX pousse automatiquement via le skill `pushing-retex-to-github`.",
        f"> Source : `{Path(source_file).name}`.",
        "",
        ligne_classification(entry),
        "",
        "## Resultat",
        "",
        entry.get("resultat") or "_(non renseigne)_",
        "",
        "## Skill(s) concerne(s)",
        "",
        entry.get("skills") or "_(non renseigne)_",
        "",
        "## Description",
        "",
        entry.get("description") or "_(non renseigne)_",
        "",
        "## Reproduction",
        "",
        entry.get("reproduction") or "_(non renseigne)_",
        "",
        "## Contournement",
        "",
        entry.get("contournement") or "_(non renseigne)_",
        "",
        "## Suggestion",
        "",
        entry.get("suggestion") or "_(non renseigne)_",
        "",
        "---",
        "",
        f"_Date d'origine : {entry.get('date')}_  ",
        f"_ID local : {entry.get('id')}_  ",
    ]
    if workspace_id:
        parts.append(f"_Workspace : {workspace_id}_  ")
    parts += [
        # Hash COMPLET (40 car.) et non tronque : ce marqueur est lu par le push pour
        # arbitrer un conflit de numerotation -- quand deux entrees portent le meme
        # R-NNN, celle dont le hash correspond au corps de l'issue deja creee garde son
        # numero. Un hash tronque a 8 restait exploitable, mais la comparaison exacte
        # ne coute rien ici. Le hash ne depend que des 8 champs du RETEX : allonger ce
        # pied de page ne modifie aucun hash et ne declenche donc aucun faux "modifie".
        f"_Hash : {entry.get('hash', '')}_",
    ]
    body = masquer_texte_publie("\n".join(parts), racine_du_workspace(source_file))
    # Tronquer si > 60k chars (limite GitHub ~65k)
    if len(body) > 60000:
        body = body[:59000] + "\n\n_[Tronque -- corps original > 60k chars]_"
    return body


def gh_available() -> bool:
    try:
        r = subprocess.run(
            ["gh", "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        return r.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def gh_authenticated() -> bool:
    try:
        r = subprocess.run(
            ["gh", "auth", "status"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        return r.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _run_gh_with_body(cmd_base: list, body: str):
    """Lance `gh` en passant le corps via un fichier temporaire UTF-8 (`--body-file`).

    Evite tout re-encodage du corps par le codepage de la ligne de commande Windows
    (cause de mojibake constatee, cf. issues #279/#338/#347). Fichier ecrit en UTF-8,
    fins de ligne \\n (rendu markdown identique), supprime dans tous les cas.
    """
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", suffix=".md", delete=False, encoding="utf-8", newline="\n"
        ) as tf:
            tf.write(body)
            tmp = tf.name
        cmd = cmd_base + ["--body-file", tmp]
        return subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30
        )
    finally:
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def read_issue_labels(repo: str, issue_number: int):
    """Relit les labels REELLEMENT poses sur l'issue. Renvoie None si la lecture a echoue.

    GitHub ignore silencieusement les labels passes a la creation si le compte n'a
    pas le droit triage/push (cf. #351) : `gh issue create --label X` sort en code 0
    sans avertissement. On relit donc l'etat reel pour ne pas affirmer un effet non obtenu.

    None (rien n'a pu etre lu) et [] (lu, aucun label pose) sont deux choses differentes.
    Rendre [] sur une lecture ratee ferait annoncer « labels absents » sans l'avoir
    constate -- exactement le defaut qu'on repare ici, retourne.
    """
    try:
        r = subprocess.run(
            ["gh", "issue", "view", str(issue_number), "--repo", repo,
             "--json", "labels", "--jq", ".labels[].name"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15,
        )
        if r.returncode == 0:
            return [x.strip() for x in r.stdout.splitlines() if x.strip()]
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        pass
    return None


def sortie(action: str, issue=None, url=None, labels_requested=None,
           labels_applied=None, warning=None, error=None, resync=None, titre=None) -> dict:
    """Construit LA sortie du script. Un seul constructeur, donc une seule forme.

    Les trois chemins (creation, `--update`, erreur) ecrivaient chacun leur dictionnaire
    litteral, et `labels` y a pris deux sens opposes. Passer par ici interdit a un chemin
    neuf d'inventer sa forme -- et rend la symetrie verifiable par un test.
    """
    return {
        "action":           action,
        "issue":            issue,
        "url":              url,
        "labels_requested": list(labels_requested or []),
        "labels_applied":   None if labels_applied is None else list(labels_applied),
        "warning":          warning,
        "error":            error,
        "resync":           resync,
        "titre":            titre,
    }


def labels_manquants(demandes: list, poses):
    """Les labels demandes que l'issue ne porte pas. None si l'etat reel n'est pas mesure.

    None n'est ni un ecart ni une absence d'ecart : c'est « on ne sait pas ».
    """
    if poses is None:
        return None
    presents = {p.lower() for p in poses}   # casse ignoree : GitHub rend le nom canonique
    return [lbl for lbl in (demandes or []) if lbl.lower() not in presents]


def message_labels(demandes: list, poses, chemin: str):
    """Ce qu'il faut dire des labels de l'issue, ou None s'il n'y a rien a dire.

    Trois cas, et aucun ne se tait :
      - relecture impossible (`poses` a None) : « non verifies ». On ne sait pas ce que
        l'issue porte ; le taire revenait a annoncer un succes non mesure (ce qui
        n'a pas pu etre relu s'ecrit « non mesure », jamais « conforme »). On n'annonce pas non plus
        d'absence : elle n'est pas constatee ;
      - labels manquants a la CREATION (`chemin="create"`) : le script les a demandes, et
        GitHub ignore en silence ceux d'un compte sans droit `triage` -- cause mesuree de
        tous les cas remontes, d'ou la mention du droit, au conditionnel ;
      - labels manquants sur `--update` : ce chemin ne pose AUCUN label, il commente.
        L'ecart n'y dit rien du droit du compte -- l'y imputer donnait un faux
        diagnostic, jusqu'a un compte administrateur apres un changement de categorie.
    """
    detail = (" | demandes : " + (", ".join(demandes or []) or "-")
              + " | poses : " + (", ".join(poses) if poses else "-"))
    manquants = labels_manquants(demandes, poses)
    if manquants is None:
        return ("labels non verifies : la relecture de l'issue n'a pas abouti, on ne sait "
                "pas lesquels sont poses | demandes : " + (", ".join(demandes or []) or "-"))
    if not manquants:
        return None
    if chemin == "update":
        return ("l'issue ne porte pas tous les labels que l'entree implique : "
                + ", ".join(manquants) + " -- `--update` commente l'issue et ne pose aucun "
                "label" + detail)
    return ("labels non poses sur l'issue : " + ", ".join(manquants)
            + " (compte sans droit `triage` ? voir reference/setup-gh-cli.md)" + detail)


def create_issue(repo: str, title: str, body: str, labels: list) -> tuple:
    """Cree une issue GitHub via `gh`. Retourne (issue_number, url) ou leve."""
    cmd = ["gh", "issue", "create", "--repo", repo, "--title", title]
    for lbl in labels:
        cmd.extend(["--label", lbl])
    r = _run_gh_with_body(cmd, body)
    if r.returncode != 0:
        raise RuntimeError(f"gh issue create echec : {r.stderr.strip()}")
    # Sortie attendue : URL de l'issue sur la derniere ligne
    url = r.stdout.strip().splitlines()[-1]
    # Extraire le numero
    try:
        issue_number = int(url.rsplit("/", 1)[-1])
    except ValueError:
        issue_number = None
    return issue_number, url


def comment_issue(repo: str, issue_number: int, body: str) -> str:
    cmd = ["gh", "issue", "comment", str(issue_number), "--repo", repo]
    r = _run_gh_with_body(cmd, body)
    if r.returncode != 0:
        raise RuntimeError(f"gh issue comment echec : {r.stderr.strip()}")
    return r.stdout.strip()


def lire_issue(repo: str, issue_number: int):
    """L'etat de l'issue -- {"state", "title", "body"} -- ou None si la lecture echoue.

    Lecture seule (`gh api repos/<depot>/issues/<n>`). Une mise a jour en depend : rien ne part
    sur une issue fermee, et titre et corps ne sont remplaces que s'ils sont encore ceux que
    l'envoi avait poses. Ne pas savoir n'est pas « ouverte » : None arrete la mise a jour.
    """
    try:
        r = subprocess.run(
            ["gh", "api", f"repos/{repo}/issues/{issue_number}"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None
    if r.returncode != 0:
        return None
    try:
        donnees = json.loads(r.stdout)
    except ValueError:
        return None
    if not isinstance(donnees, dict) or donnees.get("state") not in ("open", "closed"):
        return None
    return {"state": donnees["state"], "title": donnees.get("title") or "",
            "body": donnees.get("body") or ""}


def editer_issue(repo: str, issue_number: int, titre=None, corps=None) -> None:
    """Remplace le titre et/ou le corps d'une issue (`gh issue edit`). Leve si `gh` echoue.

    L'auteur d'une issue peut l'editer sans droit particulier sur le depot : ce n'est pas
    `--add-label`, qui exige `Triage` (hypothese documentee par GitHub, non mesuree ici).
    """
    cmd = ["gh", "issue", "edit", str(issue_number), "--repo", repo]
    if titre is not None:
        cmd.extend(["--title", titre])
    if corps is not None:
        r = _run_gh_with_body(cmd, corps)
    else:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=30)
    if r.returncode != 0:
        raise RuntimeError(f"gh issue edit echec : {r.stderr.strip()}")


def commentaire_publie(repo: str, issue_number: int, hash_entree: str) -> bool:
    """Vrai si un commentaire de l'issue porte deja cette version (`_Hash : <hash>_`).

    Lecture seule. Apres une edition refusee, la mise a jour est retentee au push suivant : la
    version deja commentee ne l'est pas une seconde fois. Une lecture ratee rend False (le
    commentaire part).
    """
    if not hash_entree:
        return False
    try:
        r = subprocess.run(
            ["gh", "api", f"repos/{repo}/issues/{issue_number}/comments", "--paginate",
             "--jq", ".[].body"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return False
    return r.returncode == 0 and f"_Hash : {hash_entree}_" in (r.stdout or "")


def remplacer_titre_et_corps(repo: str, issue_number: int, etat: dict, titre: str, corps: str,
                             titre_pose=None, hash_precedent=None, workspace_id: str = "",
                             titre_seul: bool = False):
    """(resync, titre_reecrit, avertissements, refus) : la mise a jour d'une issue OUVERTE creee par cette version.

    Seule une issue dont la fiche de suivi memorise le titre pose (`titre_pose`) ou le hash
    publie (`hash_precedent`) est concernee : pour une issue d'avant, `resync` vaut None et rien
    n'est reecrit -- le commentaire seul part, comme auparavant. Sinon :
      - le titre est remplace s'il vaut encore celui que l'envoi avait pose (retouche depuis, il
        est garde) ;
      - le corps, s'il porte encore le hash de la version precedente ET le jeton de workspace de
        la fiche : sinon il a ete modifie hors envoi, ou il n'est pas celui de cette entree.
    Une edition refusee par GitHub est rendue dans `refus` : l'appelant ne dit pas `updated`,
    et la mise a jour est retentee au push suivant.
    """
    if titre_pose is None and hash_precedent is None:
        return None, None, [], None
    resync = {"titre": False, "corps": None if titre_seul else False}
    avertissements = []
    nouveau_titre = nouveau_corps = None
    if titre_pose is not None:
        if etat.get("title") == titre_pose:
            if titre != titre_pose:
                nouveau_titre = titre
        else:
            avertissements.append("titre retouche sur GitHub depuis l'envoi : garde tel quel")
    if not titre_seul and hash_precedent is not None:
        actuel = etat.get("body") or ""
        if (f"_Hash : {hash_precedent}_" in actuel and workspace_id
                and f"_Workspace : {workspace_id}_" in actuel):
            nouveau_corps = corps
        else:
            avertissements.append("corps modifie hors envoi (hash ou jeton de la version publiee "
                                  "absent) : non remplace, la nouvelle version part en commentaire")
    if nouveau_titre is not None or nouveau_corps is not None:
        try:
            editer_issue(repo, issue_number, titre=nouveau_titre, corps=nouveau_corps)
        except Exception as e:                                   # noqa: BLE001
            return resync, None, avertissements, f"edition de l'issue refusee : {e}"
        resync["titre"] = nouveau_titre is not None
        if nouveau_corps is not None:
            resync["corps"] = True
    return resync, nouveau_titre, avertissements, None


def ajouter_labels(repo: str, issue_number: int, labels: list) -> None:
    """Pose des labels sur une issue EXISTANTE. N'en retire aucun. Leve si `gh` echoue.

    `gh issue create --label` ignore en silence les labels d'un compte sans droit
    `triage` ; un refus de `gh issue edit --add-label` est rendu tel quel. Le code de
    retour ne suffit pas pour autant : l'appelant relit l'issue.
    """
    cmd = ["gh", "issue", "edit", str(issue_number), "--repo", repo]
    for lbl in labels:
        cmd.extend(["--add-label", lbl])
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=30)
    if r.returncode != 0:
        raise RuntimeError(f"gh issue edit echec : {r.stderr.strip()}")


def rattraper_labels(repo: str, issue_number: int, labels: list):
    """Rattrapage des labels d'une issue existante. Rend (sortie, code de retour).

    Relit d'abord : seuls les MANQUANTS sont poses, rien n'est retire. Relit ensuite :
    le rattrapage n'est declare que sur ce que la relecture montre. Une relecture ratee,
    avant comme apres, n'est jamais un rattrapage.
    """
    # Une issue fermee ne recoit plus rien, labels compris : l'attente est gardee, et dite.
    etat = lire_issue(repo, issue_number)
    if etat is None:
        return sortie("pending-labels", issue=issue_number, labels_requested=labels,
                      error="rattrapage reporte : l'etat de l'issue n'a pas pu etre lu"), 1
    if etat["state"] == "closed":
        return sortie("pending-labels", issue=issue_number, labels_requested=labels,
                      error="issue fermee : labels non poses"), 1
    avant = read_issue_labels(repo, issue_number)
    if avant is None:
        return sortie("pending-labels", issue=issue_number, labels_requested=labels,
                      error="rattrapage reporte : la relecture de l'issue n'a pas abouti, "
                            "les labels manquants ne sont pas connus"), 1
    manquants = labels_manquants(labels, avant)
    if not manquants:
        return sortie("labels-complets", issue=issue_number, labels_requested=labels,
                      labels_applied=avant), 0
    try:
        ajouter_labels(repo, issue_number, manquants)
    except Exception as e:                                   # noqa: BLE001
        return sortie("pending-labels", issue=issue_number, labels_requested=labels,
                      labels_applied=avant, error=str(e)), 1
    apres = read_issue_labels(repo, issue_number)
    reste = labels_manquants(labels, apres)
    if reste is None:
        return sortie("pending-labels", issue=issue_number, labels_requested=labels,
                      error="labels non verifies apres `gh issue edit` : la relecture de "
                            "l'issue n'a pas abouti"), 1
    if reste:
        return sortie("pending-labels", issue=issue_number, labels_requested=labels,
                      labels_applied=apres,
                      error="labels toujours absents apres `gh issue edit` : "
                            + ", ".join(reste)), 1
    return sortie("labels-rattrapes", issue=issue_number, labels_requested=labels,
                  labels_applied=apres), 0


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, help="Chemin vers .retex-github.json")
    parser.add_argument("--source-file", required=True,
                        help="Chemin du RETEX-skills.md : seul son NOM est publie ; son "
                             "repertoire sert de racine du workspace au remplacement des chemins")
    parser.add_argument("--user-email", default="",
                        help="Sans effet : aucune identite n'est publiee (GitHub montre le compte)")
    parser.add_argument("--entry-json", help="JSON inline de l'entree. Sinon stdin ou --entry-file.")
    parser.add_argument("--entry-file", help="Chemin d'un fichier JSON contenant l'entree (alternative a --entry-json et stdin, utile sous PowerShell qui mangle les pipes binaires)")
    parser.add_argument("--workspace-id", default="",
                        help="Jeton opaque du workspace (ws-xxxxxxxx) : prefixe du titre et pied de "
                             "page de l'issue")
    parser.add_argument("--update", action="store_true",
                        help="Mise a jour d'une issue existante (--issue N) : lue d'abord, rien sur "
                             "une issue fermee")
    parser.add_argument("--titre-pose",
                        help="Avec --update : le titre que l'envoi avait pose (fiche de suivi). Le "
                             "titre de l'issue n'est remplace que s'il vaut encore celui-ci")
    parser.add_argument("--hash-precedent",
                        help="Avec --update : le hash de la version publiee. Le corps n'est "
                             "remplace que s'il le porte encore, avec le jeton --workspace-id")
    parser.add_argument("--titre-seul", action="store_true",
                        help="Avec --update : remplace le seul titre (contenu inchange), sans "
                             "commentaire")
    parser.add_argument("--relabel", action="store_true",
                        help="Rattrapage : pose sur l'issue --issue N les labels que l'entree "
                             "implique et qu'elle ne porte pas, puis relit. Ne retire aucun label.")
    parser.add_argument("--issue", type=int,
                        help="Numero de l'issue existante (avec --update ou --relabel)")
    args = parser.parse_args()

    # Config et entree AVANT les controles de `gh` : ainsi `labels_requested` porte ce que
    # l'entree implique sur TOUS les chemins, erreurs precoces comprises. Il y valait []
    # (« non calcule »), c'est-a-dire un second sens pour le meme nom.
    config = load_config(Path(args.config))
    if args.entry_json:
        entry = json.loads(args.entry_json)
    elif args.entry_file:
        entry = json.loads(Path(args.entry_file).read_text(encoding="utf-8"))
    else:
        entry = json.loads(sys.stdin.read())

    labels = derive_labels(entry, config)
    racine = racine_du_workspace(args.source_file)
    title = format_titre(entry, args.workspace_id, racine)
    body = format_body(entry, args.source_file, args.workspace_id)

    if args.update and args.relabel:
        print(json.dumps(sortie("error", labels_requested=labels,
                                error="--update et --relabel s'excluent"), ensure_ascii=False))
        return 2
    if (args.update or args.relabel) and not args.issue:
        mode = "--update" if args.update else "--relabel"
        print(json.dumps(sortie("error", labels_requested=labels,
                                error=f"{mode} requiert --issue N"), ensure_ascii=False))
        return 2

    if not gh_available():
        print(json.dumps(sortie("error", labels_requested=labels, error="gh CLI absent"),
                         ensure_ascii=False))
        return 1
    if not gh_authenticated():
        print(json.dumps(sortie("error", labels_requested=labels, error="gh non authentifie"),
                         ensure_ascii=False))
        return 1
    repo = config.get("repo")
    if not repo:
        print(json.dumps(sortie("error", labels_requested=labels,
                                error="repo absent de la config"), ensure_ascii=False))
        return 1

    try:
        if args.relabel:
            resultat, code = rattraper_labels(repo, args.issue, labels)
            print(json.dumps(resultat, ensure_ascii=False))
            return code
        if args.update:
            # L'issue d'abord (lecture seule) : rien ne part sur une issue fermee, ni sur une issue
            # dont l'etat n'a pas pu etre lu -- la fiche de suivi n'est pas touchee, et la meme
            # mise a jour est retentee au push suivant.
            etat = lire_issue(repo, args.issue)
            if etat is None:
                print(json.dumps(sortie("error", issue=args.issue, labels_requested=labels,
                                        error=f"issue #{args.issue} illisible (supprimee, reseau ?) : "
                                              "rien n'est envoye, la mise a jour est retentee au "
                                              "prochain push"), ensure_ascii=False))
                return 1
            if etat["state"] == "closed":
                print(json.dumps(sortie("issue-fermee", issue=args.issue, labels_requested=labels,
                                        warning="issue fermee : ni edition ni commentaire"),
                                 ensure_ascii=False))
                return 0
            resync, titre_reecrit, avertissements, refus = remplacer_titre_et_corps(
                repo, args.issue, etat, title, body, titre_pose=args.titre_pose,
                hash_precedent=args.hash_precedent, workspace_id=args.workspace_id,
                titre_seul=args.titre_seul)
            if args.titre_seul:
                # Titre corrige seul, contenu inchange : pas de commentaire. Refuse, ce n'est pas
                # une mise a jour : la fiche de suivi n'avance pas, l'essai est refait.
                if refus:
                    print(json.dumps(sortie("edition-refusee", issue=args.issue, labels_requested=labels,
                                            error=refus + " -- retentee au prochain push",
                                            resync=resync), ensure_ascii=False))
                    return 1
                print(json.dumps(sortie("updated", issue=args.issue, labels_requested=labels,
                                        warning=" ; ".join(avertissements) or None,
                                        resync=resync, titre=titre_reecrit), ensure_ascii=False))
                return 0
            # Le commentaire, une seule fois par version : apres une edition refusee, le push
            # suivant retente la mise a jour sans recommenter une version deja commentee.
            comment_body = f"**Mise a jour de l'entree RETEX (nouveau hash : `{entry.get('hash', '')[:8]}`)**\n\n---\n\n{body}"
            if not commentaire_publie(repo, args.issue, entry.get("hash", "")):
                comment_issue(repo, args.issue, comment_body)
            # Meme mesure que sur le chemin `created`, mais PAS la meme lecture : ce chemin
            # ne pose aucun label, un ecart n'y dit donc rien du droit du compte. Il dit
            # seulement que l'issue ne porte pas ce que l'entree implique aujourd'hui
            # (categorie changee, labels jamais poses, retouche d'un mainteneur). Le
            # rattrapage des labels jamais poses est l'affaire du mode --relabel.
            poses = read_issue_labels(repo, args.issue)
            if refus:
                # Titre ou corps non remplaces : ce n'est pas une mise a jour aboutie. La fiche de
                # suivi n'avance pas, et la mise a jour est retentee au push suivant.
                print(json.dumps(sortie("edition-refusee", issue=args.issue, labels_requested=labels,
                                        labels_applied=poses,
                                        error=refus + " -- le commentaire est parti ; titre et corps "
                                              "seront retentes au prochain push",
                                        warning=" ; ".join(avertissements) or None,
                                        resync=resync), ensure_ascii=False))
                return 1
            avertissements.append(message_labels(labels, poses, "update"))
            print(json.dumps(sortie("updated", issue=args.issue,
                                    labels_requested=labels, labels_applied=poses,
                                    warning=" ; ".join(a for a in avertissements if a) or None,
                                    resync=resync, titre=titre_reecrit),
                             ensure_ascii=False))
        else:
            issue_number, url = create_issue(repo, title, body, labels)
            poses = read_issue_labels(repo, issue_number) if issue_number else None
            if labels_manquants(labels, poses):
                # L'issue existe, mais elle n'est pas triable : erreur explicite, pas un
                # succes (#974). Numero et URL sont rendus -- sans eux, on la recreerait.
                print(json.dumps(sortie("pending-labels", issue=issue_number, url=url,
                                        labels_requested=labels, labels_applied=poses,
                                        error=message_labels(labels, poses, "create"),
                                        titre=title),
                                 ensure_ascii=False))
                return 1
            print(json.dumps(sortie("created", issue=issue_number, url=url,
                                    labels_requested=labels, labels_applied=poses,
                                    warning=message_labels(labels, poses, "create"),
                                    titre=title),
                             ensure_ascii=False))
    except Exception as e:
        print(json.dumps(sortie("error", labels_requested=labels, error=str(e)),
                         ensure_ascii=False))
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
