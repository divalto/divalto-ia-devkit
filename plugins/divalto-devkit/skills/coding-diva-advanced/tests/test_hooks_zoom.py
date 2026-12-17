#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Les codes retour des hooks Zoom*, confrontes a la documentation Divalto.

#614 : la page des hooks renvoyait quatre fois a une documentation dite interne, que le
partenaire n'a pas. Le contenu est pourtant dans la documentation que lit diva-mcp : la
page « Zoom.Ok » (chapitre « Zoom SQL : Manuel de reference ») donne, procedure par
procedure, les valeurs de `Zoom.Ok` et leur effet.

En remplacant le renvoi, la page s'est trouvee contredite par la page qu'elle cite --
defauts anciens, corriges avec lui :

- la grille etait dite « vraisemblable » et les codes « pas tous documentes
  officiellement » ;
- `'C'` etait prete par analogie a `ZoomModification` et `ZoomSuppression`, que la page
  « Zoom.Ok » limite a `'N'` et `'I'` ;
- l'exemple « canonique » de `overwrite-pattern.md` annulait un abandon par
  `Zoom.Ok = 'I'`, alors que `ZoomAbandon` s'execute APRES l'abandon (page
  « ZoomAbandon ») et que la page des hooks disait elle-meme que `'I'` ne le bloque pas.

Les cas lisent la LIGNE qui porte chaque affirmation, pas la page entiere : un mot present
ailleurs ne doit pas les satisfaire.

Lancer :
    py coding-diva-advanced/tests/test_hooks_zoom.py
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from _communs import lire, nu  # noqa: E402

HOOKS = os.path.join(SKILL, "reference", "zoom-hooks-reference.md")
SURCHARGE = os.path.join(SKILL, "reference", "overwrite-pattern.md")
# Meme forme que l'alternative de check_partner_references (outil du workspace, non livre).
DOC_INTERNE = re.compile(
    r"\b(?:docs?\.?|documentations?)\s+(?:(?:de\s+)?divalto\s+)?internes?\b", re.I)
# Noms de hooks que ni la documentation Divalto ni le standard X.13 ne connaissent.
INVENTES = ("ZoomImpression", "ZoomEnvoiMail", "ZoomActif", "ZoomChange", "gtuz021")

RESULTATS = []


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition)))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom,
                           ("  -- " + detail) if detail and not condition else ""))


def ligne(texte, debut):
    """La premiere ligne qui commence par `debut` (apres balisage retire), ou ''."""
    for l in texte.splitlines():
        if l.lstrip().startswith(debut):
            return l
    return ""


if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

h = nu(lire(HOOKS))
s = lire(SURCHARGE)

# --- #614 -------------------------------------------------------------------------------
internes = []
for racine, _, fichiers in os.walk(SKILL):
    for f in fichiers:
        if f.endswith(".md"):
            for i, l in enumerate(lire(os.path.join(racine, f)).splitlines(), 1):
                if DOC_INTERNE.search(l):
                    internes.append("%s:%d" % (f, i))
cas("#614 : aucune page du skill ne renvoie a une doc Divalto interne", not internes,
    ", ".join(internes))

source = ligne(h, "> Source")
pour = ligne(h, "Pour les procedures du zoom")
# Les noms sont ceux de la documentation, accents compris : search_documentation ne trouve
# ni « Manuel de reference » ni « Tableau recapitulatif des sequences ».
cas("#614 : la grille cite sa source, la page Zoom.Ok, sous le nom exact de son chapitre",
    "Zoom.Ok" in source and "search_documentation" in source
    and "Zoom SQL : Manuel de référence" in source, source[:160])
cas("#614 : les procedures hors grille renvoient a leur page de la doc Divalto, puis au portail "
    "(que le partenaire lit lui-meme) et au support",
    "search_documentation" in pour and "Zoom SQL : Manuel de référence" in pour
    and "portail d'informations Divalto" in pour and "lit lui-meme" in pour
    and "myService N1" in pour and "« Tableau récapitulatif des séquences »" in h, pour[:200])

# --- defauts anciens : la grille contre la page Zoom.Ok ---------------------------------
c = ligne(h, "| 'C' |")
n = ligne(h, "| 'N' |")
i_ = ligne(h, "| 'I' |")
cas("defaut ancien : 'C' n'est accepte que par ZoomCreation et ZoomDuplication "
    "(ressaisir la cle dans ZoomApresCleCreation), et la cle s'affecte avant l'ecriture",
    "ZoomCreation" in c and "ZoomDuplication" in c and "ressaisir" in c
    and "ZoomAvantWrite" in c
    and "ZoomModification" not in c and "ZoomSuppression" not in c, c)
cas("defaut ancien : 'N' et 'I' valent pour les quatre hooks d'action, pas pour ZoomAbandon",
    all(x in n for x in ("ZoomCreation", "ZoomDuplication", "ZoomModification",
                         "ZoomSuppression")) and "ZoomAbandon" not in n
    and "les memes" in i_ and "ZoomAbandon" not in i_, n + " / " + i_)
hyp = ligne(h, "La page « Zoom.Ok » tranche")
cas("defaut ancien : la grille n'est plus dite vraisemblable ni non documentee ; l'hypothese "
    "sur ZoomModification / ZoomSuppression est tranchee",
    "vraisemblablement" not in h and "pas tous documentes officiellement" not in h
    and "ZoomModification" in hyp and "pas 'C'" in hyp, hyp[:200])

# --- defaut ancien : ZoomAbandon ne se refuse pas ---------------------------------------
abandon = ligne(h, "- ZoomAbandon")
# Le corps d'une procedure ZoomAbandon (Procedure ... BeginP ... EndP), pas la prose qui la
# nomme : « Procedure ZoomAbandon` dans le module original » n'est pas du code.
ANNULE = re.compile(r"Procedure\s+ZoomAbandon\b[^\n]*\n\s*BeginP(?:(?!EndP).)*?"
                    r"Zoom\.Ok\s*=\s*'[A-Z]'", re.S | re.I)
annule = ANNULE.search(s) or ANNULE.search(h)
cas("defaut ancien : ZoomAbandon s'execute apres l'abandon, et aucun exemple ne lui donne "
    "une valeur de Zoom.Ok",
    "apres un abandon" in abandon and "ne le bloque pas" in abandon and annule is None
    # le mecanisme vient de la doc ; le constat du partenaire, non reproduit, ne s'ecrit pas
    and "terrain" not in abandon,
    abandon[:200] if annule is None else "exemple : " + annule.group(0)[:120])
cas("defaut ancien : la variante « tester l'echec » sort sur tout refus du standard ('N' ou 'I')",
    re.search(r"if\s+Zoom\.Ok\s*<>\s*'O'\s*;\s*standard a refuse", s) is not None
    and not re.search(r"if\s+Zoom\.Ok\s*=\s*'I'\s*;\s*standard a refuse", s), "")

# --- defauts anciens : ce que la page affirmait sans la doc -----------------------------
inventes = [x for x in INVENTES if x in h]
# find, pas index : sur une page qui n'a pas la section, ce cas echoue seul au lieu
# d'arreter la suite avant les suivants.
debut = h.find("## Hooks que la page Zoom.Ok ne couvre pas")
hors = h[debut:h.find("## Pattern d'utilisation", debut)] if debut >= 0 else ""
puces = [l for l in hors.splitlines() if l.startswith("- ")]
fin = ligne(h, "- ZoomFin")
cas("defaut ancien : la page ne nomme plus de hook inexistant, ni ZoomDebut parmi les "
    "procedures hors grille ; ZoomArret est un point d'arret en saisie",
    hors != "" and not inventes
    and not any(l.startswith("- ZoomDebut") or "ZoomDebut, lui" in l for l in puces)
    and "ZoomDebut" not in fin and "point d'arret dans la saisie" in fin
    and "procedures documentees du zoom" in hors and "toutes les procedures" not in hors,
    "%s / %s" % (inventes, fin[:120]))
creation = re.search(r"Procedure\s+ZoomCreation\b(?:(?!EndP).)*?EndP", h, re.S)
cas("defaut ancien : la fiche saisie se controle avant l'ecriture (ZoomAvantWrite), pas dans "
    "ZoomCreation, appelee avant la saisie",
    re.search(r"Procedure\s+ZoomAvantWrite\b(?:(?!EndP).)*?T013\.Pay\b", h, re.S) is not None
    # Les exemples n'emploient que des champs reels de T013 (table des pays) : Pay, pas
    # PaysCode ni Bloque, inconnus du standard X.13.
    and not re.search(r"T013\.(?:PaysCode|Bloque)\b", h + s)
    and (creation is None or "T013" not in creation.group(0)),
    creation.group(0)[:120] if creation else "")

# --- la couverture dit ce qui a ete essaye, sans nom de projet du poste -------------------
couv = ligne(h, "Hooks essayes")
# Les noms de projet, de base ou de workspace du poste sont gardes a l'export (check_machine_traces) :
# ce fichier livre ne les ecrit pas pour les chercher.
cas("la couverture terrain dit ou elle a ete essayee (pack X.13), sans recit",
    "v2026_erpX13_p223a" in couv and "RETEX" not in couv,
    couv[:120])

ko = [r for r in RESULTATS if not r[1]]
print()
print("%d/%d cas OK" % (len(RESULTATS) - len(ko), len(RESULTATS)))
sys.exit(1 if ko else 0)
