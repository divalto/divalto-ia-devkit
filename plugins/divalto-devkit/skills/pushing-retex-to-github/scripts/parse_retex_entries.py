"""
Parse un fichier RETEX-skills.md et extrait la liste des entrees R-NNN.

Format d'entree attendu (markdown) :

    ### R-NNN -- YYYY-MM-DD -- Titre court

    - **Skill(s)** : ...
    - **Categorie** : ...
    - **Severite** : ...
    - **Resultat** : ...
    - **Description** : ...
    - **Reproduction** : ...
    - **Contournement** : ...
    - **Suggestion** : ...

Sortie JSON sur stdout :

    {
      "entries": [
        {
          "id": "R-001",
          "date": "2026-04-27",
          "titre": "...",
          "skills": "...",
          "categorie": "...",
          "severite": "...",
          "resultat": "...",
          "description": "...",
          "reproduction": "...",
          "contournement": "...",
          "suggestion": "...",
          "raw": "...",         # bloc markdown complet de l'entree
          "hash": "<sha1>"       # hash du raw
        }
      ]
    }

Exit codes : 0 succes, 1 erreur applicative, 2 erreur d'usage.
"""

import argparse
import codecs
import hashlib
import json
import re
import sys
from pathlib import Path

# Header d'entree : `## R-NNN -- date -- titre` (1-3 #, on accepte les 2 niveaux usuels)
HEADER_RE = re.compile(
    r"^(#{1,3})\s*(R-\d+)\s*--\s*(\d{4}-\d{2}-\d{2})\s*--\s*(.+?)\s*$",
    re.MULTILINE,
)

# Detection souple d'un en-tete R-NNN, pour reperer ceux MAL FORMES (date manquante,
# separateur incorrect) et les signaler au lieu de les ignorer en silence.
LOOSE_HEADER_RE = re.compile(r"^#{1,3}\s*(R-\d+)\b.*$", re.MULTILINE)

# En-tete COLLEE a la fin de la ligne precedente (saut de ligne oublie a l'ecriture) :
#   - **Suggestion** : texte### R-024 -- 2026-08-27 -- Titre
#   <ligne vide>
#   - **Skill(s)** : ...
# Invisible pour HEADER_RE (ancre en debut de ligne) : l'entree disparaissait sans un mot, et sa
# ligne d'en-tete rejoignait le dernier champ de l'entree precedente (hash change, donc mise a
# jour parasite de l'issue de cette entree). Critere structurel : l'en-tete datee complete est
# suivie, a la ligne non vide suivante, du PREMIER champ du gabarit (`- **Skill(s)**`). Une
# citation d'en-tete au milieu d'une phrase n'a pas cette forme. Le parseur la replace en debut
# de ligne EN MEMOIRE et le signale ; l'envoi corrige le fichier (push_new_entries.py, qui porte
# le meme motif).
ENTETE_COLLEE_RE = re.compile(
    r"^(?P<avant>[^\n]*?[^\s#])[ \t]*"
    r"(?P<entete>#{1,3}[ \t]*(?P<id>R-\d+)[ \t]*--[ \t]*\d{4}-\d{2}-\d{2}[ \t]*--[^\n]*)"
    r"(?=\r?\n(?:[ \t]*\r?\n)*[ \t]*-[ \t]*\*\*[ \t]*Skill\(s\))",
    re.MULTILINE,
)


def decoller_entetes(text: str):
    """(texte, avertissements) : chaque en-tete collee est replacee en debut de ligne, en memoire
    (une ligne vide inseree avant elle), et signalee. Sans en-tete collee, le texte est rendu tel quel."""
    avertissements, morceaux, pos = [], [], 0
    for m in ENTETE_COLLEE_RE.finditer(text):
        avertissements.append(f"En-tete {m.group('id')} collee a la fin de la ligne precedente : "
                              "entree lue ; l'envoi corrige le fichier")
        morceaux += [text[pos:m.start("entete")], "\n\n"]
        pos = m.start("entete")
    if not avertissements:
        return text, []
    morceaux.append(text[pos:])
    return "".join(morceaux), avertissements

# Bloc de commentaire HTML STRUCTUREL (ex : le bloc "Exemple d'entree" livre avec le
# template) -- ignore au parsing pour ne pas pousser une entree-exemple comme un vrai RETEX.
#
# Un commentaire n'est STRUCTUREL que si son ouvrant demarre une ligne. En milieu de ligne
# c'est du texte d'auteur : une entree qui CITE `<!-- ... -->` doit garder sa citation
# intacte (sans l'ancrage, la citation etait videe et la phrase amputee).
#
# Deux formes, retirees dans cet ordre :
#   1. bloc FERME     : de l'ouvrant en debut de ligne jusqu'au premier `-->`
#   2. bloc NON FERME : de l'ouvrant en debut de ligne jusqu'a la fin du fichier
#
# Sans la seconde, un ouvrant orphelin n'etait pas retire du tout : il atterrissait dans le
# dernier champ parse, puis dans le corps de l'issue, ou -- etant un commentaire HTML jamais
# referme -- il masquait au rendu tout ce qui suit (date, ID local, hash invisibles).
HTML_COMMENT_BLOC_RE = re.compile(r"^[ \t]*<!--.*?-->[ \t]*\n?", re.DOTALL | re.MULTILINE)
HTML_COMMENT_OUVERT_RE = re.compile(r"^[ \t]*<!--.*\Z", re.DOTALL | re.MULTILINE)

# Champ : `- **Nom** : valeur` (multiligne possible jusqu'au prochain `- **` ou header)
FIELD_NAMES = [
    "Skill(s)",
    "Categorie",
    "Severite",
    "Resultat",
    "Description",
    "Reproduction",
    "Contournement",
    "Suggestion",
]

FIELD_KEYS = {
    "Skill(s)":      "skills",
    "Categorie":     "categorie",
    "Severite":      "severite",
    "Resultat":      "resultat",
    "Description":   "description",
    "Reproduction":  "reproduction",
    "Contournement": "contournement",
    "Suggestion":    "suggestion",
}


def normalize_field_name(name: str) -> str:
    return name.strip().lower().replace("e", "e").replace("é", "e")


def parse_entry_body(body: str) -> dict:
    """Parse le corps d'une entree (texte entre l'header et le prochain header)."""
    fields = {}
    # On va chercher chaque champ par regex tolerante (accents optionnels)
    # Le champ se termine au prochain `- **` en debut de ligne, ou EOF.
    for fname in FIELD_NAMES:
        # Tolerance accents sur le NOM du champ : Categorie/Catégorie, Severite/Sévérité,
        # Resultat/Résultat. Sinon un en-tete accentue n'est pas reconnu -> valeur vide ->
        # hash instable -> faux "update" et commentaires indesirables (cf. #338).
        pattern = re.compile(
            r"^-\s*\*\*\s*"
            + (
                re.escape(fname)
                .replace("Categorie", r"Cat[eé]gorie")
                .replace("Severite", r"S[eé]v[eé]rit[eé]")
                .replace("Resultat", r"R[eé]sultat")
            )
            + r"\s*\*\*\s*:\s*(.*?)(?=^\s*-\s*\*\*|\Z)",
            re.MULTILINE | re.DOTALL,
        )
        m = pattern.search(body)
        if m:
            value = m.group(1).strip()
            # nettoie les retours a la ligne multiples
            value = re.sub(r"\n{3,}", "\n\n", value)
            fields[FIELD_KEYS[fname]] = value
        else:
            fields[FIELD_KEYS[fname]] = ""
    return fields


def _lire_utf8(path: Path):
    """Lit le fichier, et rend (texte, avertissement) -- il ne LEVE jamais.

    Le message natif -- `'utf-8' codec can't decode byte 0xe9 in position 7993` -- est
    exact et inexploitable : il ne dit ni ou l'octet se trouve dans le texte, ni si le
    fichier est globalement en UTF-8. Mesure sur un cas reel : **un seul** octet corrompu
    sur 66 535, dans un fichier par ailleurs en UTF-8 valide portant deja 7 sequences
    multi-octets correctes. Conclure « fichier latin-1 » et tout reencoder aurait double
    l'encodage de ces 7 sequences.

    On rend donc : les positions non decodables (toutes), l'octet et le contexte lisible
    autour de la premiere, le nombre de sequences UTF-8 valides deja presentes, et le
    conseil que ces deux comptes fondent. Des sequences valides : le reencodage global les
    doublerait, on corrige chaque position. Aucune : le fichier n'est pas en UTF-8, un
    reencodage global ne double rien -- mais le compte ne dit pas l'encodage d'origine.

    Et surtout : **un octet corrompu n'arrete plus le parsing**. Le fichier est relu en
    remplacant l'octet fautif, toutes les entrees sont parsees, et le diagnostic remonte
    en avertissement. Un seul octet sur 66 535 bloquait l'initialisation d'un workspace
    entier ; le collaborateur a maintenant ses entrees ET ce qu'il doit corriger.
    """
    octets = path.read_bytes()
    try:
        return octets.decode("utf-8"), None
    except UnicodeDecodeError:
        pass
    # Un seul decodage : chaque morceau non decodable est note puis remplace, comme le
    # ferait errors="replace". Les caracteres >= U+0080 qui restent sont les sequences
    # multi-octets valides.
    positions = []

    def _noter(err):
        positions.append(err.start)
        return chr(0xFFFD), err.end

    codecs.register_error("parse_retex_entries.noter", _noter)
    texte = octets.decode("utf-8", "parse_retex_entries.noter")
    valides = sum(1 for c in texte if ord(c) >= 0x80) - len(positions)
    deb = positions[0]
    # Le contexte est rendu en ASCII pur : ce message part sur stderr, qui est
    # en cp1252 sur un poste Windows. Un message qui parle d un octet
    # indecodable ne doit pas echouer a s afficher pour la meme raison.
    autour = (octets[max(0, deb - 40):deb + 40]
              .decode("latin-1", "replace")
              .encode("ascii", "backslashreplace").decode("ascii"))
    seul = len(positions) == 1
    if valides:
        # La correction vise chaque position : toutes sont donnees.
        liste = ", ".join(str(p) for p in positions)
        conseil = (
            "  le fichier porte deja %d sequence(s) UTF-8 valide(s) : ne PAS le "
            "reencoder en masse, cela les doublerait.\n"
            "  correction chirurgicale : remplacer %s par sa forme UTF-8 "
            "(ex. 0xE9 -> 0xC3 0xA9 : un octet de plus) ; le reste du fichier doit "
            "rester identique au bit pres."
            % (valides, "ce seul octet" if seul else "chacun de ces %d octets" % len(positions)))
    else:
        liste = ", ".join(str(p) for p in positions[:10]) + (
            " (+%d)" % (len(positions) - 10) if len(positions) > 10 else "")
        conseil = (
            "  le fichier ne porte aucune sequence UTF-8 valide : il n'est pas en UTF-8, et "
            "un reencodage global vers UTF-8 n'en doublerait aucune.\n"
            "  ce compte ne dit pas l'encodage d'origine (cp1252 decode 251 valeurs d'octet "
            "sur 256, latin-1 les 256) : le choisir d'apres le contexte avant de reencoder.")
    return texte, (
        "octet %s non decodable en UTF-8, position %d sur %d (%d position(s) non "
        "decodable(s) : %s).\n"
        "  contexte (lu en latin-1) : ...%s...\n%s"
        % (hex(octets[deb]), deb, len(octets), len(positions), liste,
           autour.replace("\n", " "), conseil)
    )


def parse_file(path: Path):
    """Parse le fichier. Retourne (entries, warnings).

    - Les blocs de commentaire HTML **structurels** (ouvrant en debut de ligne) sont
      retires avant parsing, qu'ils soient fermes ou non : evite de pousser un exemple
      de gabarit comme un vrai RETEX, et evite qu'un ouvrant orphelin ne contamine le
      dernier champ. Une citation `<!-- ... -->` en milieu de ligne est preservee.
    - Les en-tetes `R-NNN` mal formes (date manquante / separateur incorrect) sont
      remontes en warning au lieu d'etre ignores silencieusement.
    """
    raw_text, avertissement_encodage = _lire_utf8(path)
    text = HTML_COMMENT_BLOC_RE.sub("", raw_text)
    text = HTML_COMMENT_OUVERT_RE.sub("", text)
    text, avert_collees = decoller_entetes(text)

    headers = list(HEADER_RE.finditer(text))
    warnings = []
    if avertissement_encodage:
        # En tete de liste : c'est le seul avertissement qui met en doute le CONTENU des
        # entrees rendues (l'octet fautif y est remplace par un caractere de
        # substitution). Le parsing continue -- cf. issue 849.
        warnings.append(avertissement_encodage)
    warnings.extend(avert_collees)
    strict_starts = {m.start() for m in headers}
    for lm in LOOSE_HEADER_RE.finditer(text):
        if lm.start() not in strict_starts:
            warnings.append(
                "En-tete R-NNN ignore (mal forme : date manquante ou separateur "
                f"incorrect) : '{lm.group(0).strip()}'"
            )

    entries = []
    for i, m in enumerate(headers):
        start = m.start()
        end = headers[i + 1].start() if i + 1 < len(headers) else len(text)
        raw = text[start:end].rstrip()
        body = text[m.end():end]
        entry = {
            "id":    m.group(2),
            "date":  m.group(3),
            "titre": m.group(4),
        }
        entry.update(parse_entry_body(body))
        entry["raw"] = raw
        # hash sur le corps normalise (sans le titre/date qui peuvent bouger)
        normalized_for_hash = "\n".join(
            f"{k}={entry.get(k, '')}" for k in sorted(FIELD_KEYS.values())
        )
        entry["hash"] = hashlib.sha1(normalized_for_hash.encode("utf-8")).hexdigest()
        entries.append(entry)
    return entries, warnings


def main() -> int:
    # stdout UTF-8 force : sinon UnicodeEncodeError sur un caractere hors cp1252
    # (ex U+2248) quand la console Windows est en cp1252.
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retex-file", required=True, help="Chemin vers RETEX-skills.md")
    parser.add_argument(
        "--id",
        help="Si fourni, ne renvoie que l'entree de cet ID (ex R-027)",
    )
    args = parser.parse_args()

    path = Path(args.retex_file)
    if not path.exists():
        print(f"ERROR: fichier introuvable : {path}", file=sys.stderr)
        return 1

    try:
        entries, warnings = parse_file(path)
    except Exception as e:
        print(f"ERROR: parsing : {e}", file=sys.stderr)
        return 1

    if args.id:
        entries = [e for e in entries if e["id"] == args.id]

    for w in warnings:
        print(f"WARN: {w}", file=sys.stderr)

    print(json.dumps({"entries": entries, "warnings": warnings}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
