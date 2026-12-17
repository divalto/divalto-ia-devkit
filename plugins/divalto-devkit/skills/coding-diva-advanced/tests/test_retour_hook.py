#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le retour d'un hook `Function Char` : son sens est fixe par l'appelant.

#836 : un partenaire a ecrit `FReturn('N')` comme un refus dans un hook d'ecran de piece ;
l'appelant a reaffiche l'ecran, qui rappelait le hook -- une boucle. Rien dans le skill ne
disait ce que vaut `'N'` hors de la grille `Zoom.Ok`, et c'est cette grille qu'il a
transposee.

Regle : le sens de `'O'` / `'N'` n'est pas une regle, il
depend de l'appelant (exemple : `Selection_Ligne_Ap` de `gtttpceexp.dhsp`, ou `'N'` rejette
la ligne) ; en surcharge, un `FReturn('N')` seul est souvent la bonne forme ; aucun controle
ne doit le signaler. Aucune page ne doit donc donner a `'N'` un sens general, ni prescrire
`Harmony.Retour` devant tout `FReturn('N')`.

Les cas lisent le BLOC (puce, paragraphe ou citation, lignes de suite comprises) qui porte
chaque affirmation, pas la page entiere : un mot present ailleurs ne doit pas les satisfaire,
et un reformatage de la page ne doit pas les faire tomber.

Les mesures citees par la page (657, 640, numeros de ligne) sont gardees telles qu'ecrites,
pas recalculees : le pack standard n'est pas livre avec le skill.

Lancer :
    py coding-diva-advanced/tests/test_retour_hook.py
"""
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SKILLS = os.path.dirname(SKILL)
sys.path.insert(0, HERE)
from _communs import lire, nu  # noqa: E402

HARMONY = os.path.join(SKILL, "reference", "harmony-events.md")
HOOKS = os.path.join(SKILL, "reference", "zoom-hooks-reference.md")
SOMMAIRE = os.path.join(SKILL, "SKILL.md")
README = os.path.join(HERE, "README.md")
TITRE = "## Retour d'un hook Function Char : son sens est fixe par l'appelant"

# --- la garde « aucun sens general » ------------------------------------------------------
# Une PHRASE prete a 'N' un sens general quand elle rapproche 'N' d'une ressaisie, d'un
# abandon, d'un refus, d'un rejet, d'une boucle ou d'un reaffichage SANS dire de quel hook ou
# de quel appelant elle parle -- ou quand elle prescrit Harmony.Retour devant tout
# FReturn('N') (contraire a la decision : un 'N' seul n'est pas un defaut).
# Une phrase qui nomme le hook (`Xxx_Av`, `ZoomCreation`, la grille `Zoom.Ok`), un fichier du
# standard, qui relativise (« selon l'appelant », « cet appelant ») ou qui est NIEE (« ne ...
# pas / jamais / plus / aucun / rien », « n'est pas ») n'est pas un sens general : la decision
# demande justement de citer des contrats particuliers, et de dire ce que 'N' n'est pas.
# « jamais » ou « aucun » seuls ne nient rien (« sans aucune exception ») : ils n'exemptent pas.
# Les pages sont lues par phrases : paragraphes et puces recolles sur leurs lignes de suite,
# lignes de tableau et de code prises une par une ; l'apostrophe typographique y vaut '.
# Limite assumee, dans les deux sens : c'est une garde de relecture. Une paraphrase qu'elle ne
# connait pas lui echappe ; une phrase fausse mais niee (« 'N' ne fait pas ressaisir : il
# abandonne ») aussi.
SENS = re.compile(r"[\"']n[\"']\)?[^\n]{0,40}?(?:ressais|abandon|refus|rejet|boucl|reaffich)")
PRESCRIT = re.compile(
    r"(?:toujours|systematiquement|obligatoire|il faut|doit)[^\n]{0,80}harmony\.retour[^\n]{0,80}"
    r"freturn\([\"']n[\"']\)"
    r"|(?:avant|devant) (?:chaque|tout|un) [^\n]{0,20}freturn\([\"']n[\"']\)[^\n]{0,60}harmony\.retour"
    r"|freturn\([\"']n[\"']\)[^\n]{0,60}(?:doit|toujours|obligatoire|systematiquement)[^\n]{0,60}"
    r"harmony\.retour"
    r"|freturn\([\"']n[\"']\)[^\n]{0,60}(?:sans|seul)[^\n]{0,60}(?:defaut|erreur|a signaler|interdit)")
NOMME = re.compile(r"(?i:\b\w+_(?:av|ap)\b|\b\w+\.dhs[pqfi]\b"
                   r"|selon (?:l'|son )appelant|cet appelant|(?:un |d'un )autre appelant)"
                   r"|\bZoom[A-Z]\w*|\bZoom\.Ok\b")
NIE = re.compile(r"\bne\b[^\n]{0,40}?\b(?:pas|jamais|plus|aucune?|rien)\b"
                 r"|\bn'[a-z]+\s+(?:pas|jamais|plus|aucune?|rien)\b")
# Auto-controle de la garde : les phrases fausses doivent la faire tomber, les justes non.
FAUSSES = (
    "Un `FReturn('N')` declenche une ressaisie.",
    "Un `FReturn('N')` déclenche une ressaisie.",
    "Regle : `'N'` : ressaisie de l'ecran, toujours.",
    "Dans un hook d'ecran, `'N'` ressaisit toujours l'ecran.",
    "Partout ailleurs, `'N'` = refus de l'action.",
    "Toujours poser `Harmony.Retour` avant un `FReturn('N')` : un `'N'` seul est un defaut a signaler.",
    # Accentuee : sans la normalisation des accents, « défaut » echapperait a la garde.
    "Un `FReturn('N')` seul, sans `Harmony.Retour`, est un défaut.",
    "Un `FReturn(\"N\")` declenche une ressaisie.",
    "Un `FReturn('N')` fait reafficher l'ecran.",
    "Avant chaque `FReturn('N')`, positionner `Harmony.Retour`.",
    # Coupee sur deux lignes : la garde lit la phrase, pas la ligne.
    "Un `FReturn('N')`\ndéclenche une ressaisie.",
    # L'ordre le plus naturel de la prescription interdite.
    "Tout FReturn('N') doit etre precede de Harmony.Retour.",
    # « aucune » n'y nie rien : la phrase affirme, elle n'est pas niee.
    "Un FReturn('N') declenche une ressaisie, sans aucune exception.",
    # Apostrophe typographique (texte colle depuis un traitement de texte) : le meme litteral.
    "Un FReturn(’N’) declenche une ressaisie.",
    "Un `FReturn(‘N’)` declenche une ressaisie.",
    # « jamais » seul n'y nie rien non plus.
    "Un `FReturn('N')` declenche une ressaisie, jamais une validation.",
)
JUSTES = (
    "Contre-exemple d'un autre appelant : dans les hooks de `gtttgim010.dhsp`, l'en-tete dit que `'N'` fait "
    "revenir en ressaisie.",
    "Dans `ChargementAbandon_Av`, renvoyer `'N'` pour revenir en saisie.",
    "| `'N'` | Refus avec message : l'action est interdite | `ZoomCreation`, `ZoomDuplication` |",
    "Dans la grille `Zoom.Ok`, `'N'` est un refus avec message.",
    "Selon l'appelant, un meme `'N'` rejette une ligne, interdit une action ou fait reafficher un ecran.",
    "En surcharge, un `FReturn('N')` seul est souvent la bonne forme : l'appelant traite le refus.",
    "Un `FReturn('N')` seul n'est pas un defaut.",
    "Ne pas supposer que `'N'` signifie un refus.",
    # Niees par « aucun » et par « rien » : la vraie negation exempte.
    "Ne deduire du seul `'N'` aucun refus.",
    "Un `'N'` ne dit rien a lui seul du refus.",
)

RESULTATS = []


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition)))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom,
                           ("  -- " + detail) if detail and not condition else ""))


def sans_accents(t):
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def phrases(texte):
    """Les phrases d'une page : paragraphes, puces et citations recolles sur leurs lignes de
    suite puis coupes en phrases ; titres, lignes de tableau et lignes de code pris seuls."""
    out, courant, code = [], [], False

    def vider():
        if courant:
            out.extend(p for p in re.split(r"(?<=[.!?])\s+", " ".join(courant)) if p)
            del courant[:]

    for l in texte.splitlines():
        st = l.strip()
        if st.startswith("```"):
            vider()
            code = not code
        elif code or st.startswith(("|", "#")):
            vider()
            out.append(st)
        elif not st:
            vider()
        elif st.startswith(("- ", "* ")) or re.match(r"\d+\.\s", st):
            vider()
            courant.append(st)
        else:
            courant.append(st.lstrip(">").strip() if st.startswith(">") else st)
    vider()
    return out


def sens_general(phrase):
    l = nu(phrase.replace("\u2019", "'").replace("\u2018", "'"))
    b = sans_accents(l).lower()
    return bool((PRESCRIT.search(b) or SENS.search(b)) and not NOMME.search(l) and not NIE.search(b))


def page_fautive(texte):
    return [p for p in phrases(texte) if sens_general(p)]


def bloc(texte, debut):
    """Le bloc qui commence par `debut` (puce, paragraphe ou citation), lignes de suite
    comprises, aplati sur une ligne ; '' s'il n'existe pas."""
    ls = texte.splitlines()
    for i, l in enumerate(ls):
        if l.lstrip().startswith(debut):
            citation = l.lstrip().startswith(">")
            out = [l.strip()]
            for s in ls[i + 1:]:
                st = s.strip()
                if citation:
                    if not st.startswith(">") or st == ">":
                        break
                    out.append(st.lstrip("> ").strip())
                elif not st or st.startswith(("- ", "#", "|", ">", "```")):
                    break
                else:
                    out.append(st)
            return " ".join(out)
    return ""


if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

h = nu(lire(HARMONY))
z = nu(lire(HOOKS))
# find, pas index : sur une page qui n'a pas la section, chaque cas echoue seul.
debut = h.find(TITRE)
fin = h.find("\n## ", debut + 1) if debut >= 0 else -1
section = h[debut:fin if fin >= 0 else len(h)] if debut >= 0 else ""

# --- #836 -------------------------------------------------------------------------------
dom = bloc(nu(lire(SOMMAIRE)), "| 8 | Harmony |")
cas("#836 : harmony-events.md porte la section, et le sommaire du skill y mene",
    section != "" and "retour 'O' / 'N' d'un hook Function Char" in dom
    and "fixe par l'appelant" in dom, dom[:160])
intro = bloc(section, "Un hook ecrit en Function Char")
cas("#836 : le hook rend un caractere, le plus souvent 'O' ou 'N' ; le langage ne leur donne aucun sens, "
    "l'appelant le fixe et traite le refus",
    "le plus souvent 'O' ou 'N'" in intro and "Le langage ne donne aucun sens a ces valeurs" in intro
    and "c'est le programme appelant qui le fixe, et c'est lui qui traite le refus" in intro, intro[:200])
garde = bloc(z, "> Ne pas transposer cette grille")
puce = bloc(section, "- Ne pas transposer la grille Zoom.Ok")
cas("#836 : la grille Zoom.Ok dit qu'elle ne se transpose pas et renvoie a harmony-events.md ; la "
    "section le redit",
    "Function Char" in garde and "harmony-events.md" in garde and "son appelant" in garde
    and "zoom-hooks-reference.md" in puce, garde[:160] + " / " + puce[:120])
nul = bloc(section, "- Si ni l'en-tete ni le standard ne disent rien")
cas("#836 : le hook est nomme et ce qui est mesure est dit (aucun source livre ne le definit) ; le recit du "
    "partenaire (une boucle, non reproduite) ne s'ecrit plus",
    "Piece_Demander_Impression_ecran_av" in nul and "qu'aucun source livre ne definit" in nul
    and "Cas rapporte par un partenaire" not in section and "a fait reafficher l'ecran" not in section,
    nul[:200])

# --- regles du retour d'un hook ---------------------------------------------
entete = bloc(section, "- Lire le contrat dans l'en-tete du hook")
cas("decision : le contrat se lit dans l'en-tete du hook ; exemple Selection_Ligne_Ap, ou 'N' rejette "
    "la ligne, avec son fichier et sa ligne",
    "Selection_Ligne_Ap" in entete and "gtttpceexp.dhsp:207" in entete
    and "'N' pour le rejeter" in entete, entete[:200])
impl = bloc(section, "- Si l'en-tete ne dit rien")
cas("decision : a defaut, lire les implementations du meme hook dans le standard ; exemple "
    "Controler_reemission_av, sans en faire une regle ni recopier sa forme rare (Harmony.Sequence)",
    "Controler_reemission_av" in impl and "gtttpce000.dhsp:9750" in impl
    and "quatre de ses cinq refus" in impl and "pas une regle" in impl
    and "Harmony.Sequence" not in impl, impl[:200])
essai = bloc(section, "- Si ni l'en-tete ni le standard ne disent rien")
cas("decision (2026-10-19) : quand le contrat n'est lisible nulle part (cas #836), l'essayer dans l'ERP "
    "en prevoyant de quoi sortir si l'ecran revient en boucle",
    "l'essayer dans l'ERP" in essai and "revient en boucle" in essai and "#836" in essai, essai[:200])
seul = bloc(section, "- En surcharge, un FReturn('N') seul est souvent la bonne forme")
cas("decision : en surcharge, un FReturn('N') seul est souvent la bonne forme, l'appelant traite le refus ; "
    "la mesure du standard est citee",
    "l'appelant traite le refus" in seul and "sans Harmony.Retour" in seul
    and "plus de 640 des 657" in seul, seul[:200])
generaux = []
for racine, _, fichiers in os.walk(SKILLS):
    for nom in fichiers:
        if nom.endswith(".md"):
            for p in page_fautive(lire(os.path.join(racine, nom))):
                generaux.append("%s : %s" % (os.path.relpath(os.path.join(racine, nom), SKILLS), p[:80]))
cas("decision : aucune page du plugin ne donne a 'N' un sens general, ni ne prescrit Harmony.Retour "
    "devant tout FReturn('N')", not generaux, " / ".join(generaux))
manques = ([p for p in FAUSSES if not page_fautive(p)]
           + ["(juste) " + p for p in JUSTES if page_fautive(p)])
cas("decision : la garde refuse les sens generaux connus, y compris coupes sur deux lignes, et laisse "
    "passer un contrat cite avec son hook ou une phrase niee",
    not manques, " / ".join(m[:70] for m in manques))

# --- defauts anciens rencontres en route -------------------------------------------------
retour = bloc(h, "| Harmony.Retour |")
cpl = bloc(h, "| Harmony.Cplretour |")
cas("defaut ancien : Harmony.Retour est un point de reprise parmi les 16 valeurs XMENEXT_* de la saisie "
    "(XMINEXT_* a l'impression), pas la seule XMENEXT_SIMULATION_TOUCHE ; Harmony.Cplretour dit ses usages",
    "16 valeurs" in retour and "« Points de reprise dans la saisie du masque »" in retour
    and "XMENEXT_POINT_SEQUENCE" in retour and "XMINEXT_" in retour
    and "« Retour à l'impression après un point de traitement »" in retour
    and "XMENEXT_SIMULATION_TOUCHE" in cpl and "point de sequence" in cpl
    and "XMINEXT_AUTRE_BLOC" in cpl, retour[:200] + " / " + cpl[:120])
communs = bloc(lire(README), "`_communs.py` porte")
cas("defaut ancien : le README des tests ne porte plus la phrase tronquee sur _communs.py",
    "le motif de en miniature" not in communs and "en miniature, le motif" in communs, communs[-120:])
dataarret = bloc(h, "| Harmony.DataArret |")
lien = re.search(r"\]\(([^)]*bouton-toolbar-arret\.md)\)", bloc(lire(HARMONY), "| `Harmony.DataArret` |"))
cas("defaut ancien (#566, #577) : Harmony.DataArret est le numero du point d'arret courant, pas un « type de "
    "breakpoint », et la ligne renvoie au choix d'un numero (page qui se resout)",
    dataarret != "" and "Type de breakpoint" not in dataarret
    and "Numero du point d'arret courant" in dataarret and "warret" in dataarret
    and "microbol_click" in dataarret and "[touches]" in dataarret
    and lien is not None
    and os.path.isfile(os.path.normpath(os.path.join(os.path.dirname(HARMONY), lien.group(1)))),
    dataarret[:200])

ko = [r for r in RESULTATS if not r[1]]
print()
print("%d/%d cas OK" % (len(RESULTATS) - len(ko), len(RESULTATS)))
sys.exit(1 if ko else 0)
