#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Un zoom n'est pas un programme classique : la page reference/zoom-vs-programme.md.

Quatre retours terrain y ont donne une regle, chacune rejouee sur le bloc qui la porte :

- #574 : la cle de masque d'un zoom est `Zoom.MsqEcran` (page « Zoom.MsqEcran »). Le partenaire
  croyait qu'il fallait changer de fonction : la mesure du standard dit qu'on garde `XmeListGetId`,
  seule la cle change.
- #576 : la selection multiple se traite par `ZoomTraiterSelection`, pas par une boucle
  `XmeListNext`.
- #572 : son diagnostic -- `G1T2` « enregistrement generique », RecordSql « resynchronise »
  par `XmeListNext` -- est faux (documentation Divalto). La page s'ecrit en negation, et une
  garde refuse qu'on y recopie l'affirmation.
- #581 : rafraichir la liste ou le standard le fait ; la contrainte de page courante est documentee
  pour `XmeListGetOffset`.

Ce que les partenaires ont vecu sans que nous l'ayons reproduit ne s'ecrit pas : les messages
d'execution obtenus (#574, #573, #581), le symptome compte ligne a ligne (#576), les deux fausses
pistes essayees (#572), le contournement par un indicateur consomme dans `ZoomAvantConsult` (#581) --
chaque cas garde ce retrait. Et un defaut ancien : le sommaire du SKILL.md annoncait 8 domaines
pour 9 lignes.

Les cas lisent le BLOC (ligne de table cellule par cellule, puce, paragraphe, citation, section,
bloc de code) qui porte l'affirmation, pas la page entiere : ni l'emphase ni le retour a la ligne
ne les font tomber. Plusieurs ancrent en revanche sur des mots exacts de la prose (« fausse
piste », « ne traite pas les bonnes lignes »...) : une reformulation peut les faire tomber sans
que la page soit fausse -- c'est alors le cas qu'on relit, pas la page qu'on reecrit.
Les mesures citees par la page (91, 29, 225, 315...) sont gardees telles qu'ecrites, pas
recalculees : le pack standard n'est pas livre avec le skill.

Lancer :
    py coding-diva-advanced/tests/test_zoom_vs_programme.py
"""
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from _communs import bloc, codes_diva, lire, lire_si, nu, phrases, section  # noqa: E402

PAGE = os.path.join(SKILL, "reference", "zoom-vs-programme.md")
HOOKS = os.path.join(SKILL, "reference", "zoom-hooks-reference.md")
SOMMAIRE = os.path.join(SKILL, "SKILL.md")

# Garde de relecture contre le diagnostic de #572. Une PHRASE qui nomme une lecture du tableau
# (XmeListNext / XmeListCurrent) et un verbe de resynchronisation, de synchronisation, de
# repositionnement ou de recalage, ou qui nomme G1T2 avec « generique », « commun », « partage » ou
# « sert a tous », recopie l'affirmation fausse -- sauf si la negation porte sur CE verbe ou CET
# adjectif (« ne » juste avant et « pas / jamais / plus / en aucun cas / nullement » juste apres le
# verbe, ou « n'est pas » juste devant le participe ; « pas / non / ni / en rien » juste devant
# l'adjectif), ou si la phrase la refute en bloc (« Croire que ... est une erreur »). Une negation
# ailleurs dans la phrase (« ..., il ne faut donc pas le relire ») ne compte pas. Limite assumee
# (README des tests) : une paraphrase sans aucun de ces mots lui echappe.
LECTURE = re.compile(r"xmelist(?:next|current)")
VERBE = re.compile(r"(?:resynchronis|synchronis|repositionn|recal(?!cul))\w*")
ADJECTIF = re.compile(r"(?:generique|commun|partage)\w*|\bsert a tous\b|\btous les tableaux\b")
NEGATIONS = r"(?:pas|jamais|plus|nullement|aucunement|en aucun cas|en rien)"
REFUTEE = re.compile(r"^\s*(?:croire|penser|supposer|dire|affirmer)\s+que\b.*\b(?:est|serait|etait)\s+"
                     r"(?:une erreur|faux|inexact)")
FAUSSES = (
    "Une fois G1T2 utilise, le RecordSql se resynchronise automatiquement a chaque XmeListNext.",
    "Le RecordSql se resynchronise sur la ligne courante a chaque XmeListNext / XmeListCurrent.",
    "XmeListCurrent repositionne le RecordSql du zoom sur la ligne lue.",
    "G1T2 est l'enregistrement generique des tableaux natifs de zoom.",
    "G1T2, structure commune a tous les tableaux de zoom, sert de Ligne.",
    # negation dans la proposition suivante : elle ne porte pas sur le verbe ni sur l'adjectif
    "XmeListNext repositionne le RecordSql sur la ligne lue, il ne faut donc pas le relire.",
    "G1T2 est generique, on ne le redeclare pas dans le masque.",
    # formes connues : passif, synonyme, « sert a tous »
    "Apres XmeListNext, le RecordSql est recale sur la ligne lue.",
    "XmeListNext synchronise le RecordSql avec la ligne lue.",
    "G1T2 sert a tous les tableaux de zoom.",
)
JUSTES = (
    "Lire une ligne par XmeListNext ou XmeListCurrent ne repositionne pas le RecordSql.",
    "G1T2 est l'enregistrement Tableau ventilations, pas un enregistrement commun aux tableaux de zoom.",
    "XmeListNext ne resynchronise jamais le RecordSql.",
    "Le RecordSql n'est pas resynchronise par XmeListNext.",
    # formes justes que la garde refusait
    "XmeListNext ne repositionne en aucun cas le RecordSql.",
    "Croire que XmeListNext repositionne le RecordSql est une erreur.",
    "G1T2 n'est en rien un enregistrement generique.",
)

RESULTATS = []


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition)))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom,
                           ("  -- " + detail) if detail and not condition else ""))


def sans_accents(t):
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def verbe_nie(b, m):
    avant, apres = b[max(0, m.start() - 25):m.start()], b[m.end():m.end() + 25]
    return bool((re.search(r"\bne\b|\bn'", avant) and re.match(r"\s*" + NEGATIONS + r"\b", apres))
                or re.search(r"(?:\bne\b|\bn')[^.]{0,15}\b" + NEGATIONS + r"\b\s*$", avant))


def adjectif_nie(b, m):
    return bool(re.search(r"\b(?:pas|non|ni|jamais|en rien|nullement|aucunement)\b",
                          b[max(0, m.start() - 30):m.start()]))


def affirme_faux(texte):
    fautives = []
    for ph in phrases(texte):
        b = sans_accents(nu(ph)).lower()
        if REFUTEE.search(b):
            continue
        resync = LECTURE.search(b) and any(not verbe_nie(b, m) for m in VERBE.finditer(b))
        g1t2 = "g1t2" in b and any(not adjectif_nie(b, m) for m in ADJECTIF.finditer(b))
        if resync or g1t2:
            fautives.append(ph)
    return fautives


def cellules(ligne):
    """Les cellules d'une ligne de table Markdown, sans les bords."""
    return [c.strip() for c in ligne.strip().strip("|").split("|")]


def colonne(ligne, i):
    c = cellules(ligne)
    return c[i] if 0 <= i < len(c) else ""


if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

brut = lire_si(PAGE)        # les blocs de code se lisent sur le texte brut : nu() retire les ```
p = nu(brut)
h = nu(lire_si(HOOKS))
s = nu(lire(SOMMAIRE))

# --- #574 -------------------------------------------------------------------------------
cle = section(p, "## Cle de masque et identifiant de tableau")
ouverture = bloc(cle, "Dans un zoom, la cle du masque est")
entete = cellules(bloc(cle, "| Besoin |"))
col_prog = next((i for i, c in enumerate(entete) if c.startswith("Programme classique")), -1)
col_zoom = next((i for i, c in enumerate(entete) if c.startswith("Zoom SQL")), -1)
ligne_cle = bloc(cle, "| Cle du masque |")
ligne_princ = bloc(cle, "| Identifiant du tableau principal |")
ligne_autre = bloc(cle, "| Identifiant d'un autre tableau |")
piege = bloc(cle, "> Le piege (#574)")
reste = bloc(cle, "XmeListGetId reste utilisable dans un zoom")
# Par phrase, pas par ligne : une equivalence ecrite sur deux lignes reste une equivalence.
equivalence = [ph for ph in phrases(p) + phrases(h)
               if "Zoom.IdTableau" in ph and re.search(r"XmeListGetId\(\s*Zoom\.MsqEcran\s*,\s*3\b", ph)]
p_cle, z_cle = colonne(ligne_cle, col_prog), colonne(ligne_cle, col_zoom)
p_autre, z_autre = colonne(ligne_autre, col_prog), colonne(ligne_autre, col_zoom)
cas("#574 : dans un zoom, la cle de masque est Zoom.MsqEcran, jamais MZ.MeCle (phrase d'ouverture, page "
    "« Zoom.MsqEcran ») ; dans la table, chaque valeur dans sa colonne : MZ.MeCle sous « Programme "
    "classique », Zoom.MsqEcran sous « Zoom SQL », tableau principal = Zoom.IdTableau ; un autre tableau, "
    "XmeListGetId(Zoom.MsqEcran, ...) -- sans equivalence ecrite avec la page 3",
    re.search(r"la cle du masque est Zoom\.MsqEcran, jamais MZ\.MeCle", ouverture) is not None
    and "« Zoom.MsqEcran »" in ouverture and "ddsys" not in ouverture
    and col_prog >= 0 and col_zoom >= 0
    and "MZ.MeCle" in p_cle and "MsqEcran" not in p_cle and "Zoom.MsqEcran" in z_cle and "MZ.MeCle" not in z_cle
    and "Zoom.IdTableau" in colonne(ligne_princ, col_zoom)
    and "XmeListGetId(MZ.MeCle" in p_autre and "MsqEcran" not in p_autre
    and "XmeListGetId(Zoom.MsqEcran" in z_autre and "MZ.MeCle" not in z_autre
    and re.search(r"seule la cle\b[^.]{0,20}?\bchange\b", reste) is not None and not equivalence,
    "%s / %r %r / %r %r / %s" % (ouverture[:80], p_cle, z_cle, p_autre[:40], z_autre[:40], equivalence[:1]))
cas("#574 : le piege -- XmeListGetId(MZ.MeCle, ...) designe un tableau d'un autre masque ; la cause est la cle "
    "de masque, pas la fonction ; retoucher page ou nom de tableau est une fausse piste ; ni le message "
    "d'execution rapporte (0x1E67), ni celui de #573, dans la page ou le SKILL.md",
    "XmeListGetId(MZ.MeCle" in piege and "masque d'un autre ecran" in piege
    and "Ce n'est pas la fonction" in piege and "cle de masque" in piege and "fausse piste" in piege
    and not any(r in p or r in s for r in ("0x1E67", "Identifiant de tableau errone", "message rapporte",
                                           "#573", "Tableau ZOOM inconnu")),
    piege[:200])

# --- #576 -------------------------------------------------------------------------------
sel = section(p, "## Traiter la selection multiple")
code_sel = "\n".join(codes_diva(section(brut, "## Traiter la selection multiple")))
apres_read = bloc(sel, "- pour chaque ligne, le zoom execute la sequence")
compter = bloc(sel, "Pour seulement compter")
boucle = bloc(sel, "Une boucle XmeListBegin")
cas("#576 : la selection multiple se traite par ZoomTraiterSelection (Module xzoom7.dhop), ZoomApresRead "
    "avant chaque ligne ; XmeListSelectionCount sert a compter ; la boucle XmeListNext ne traite pas les "
    "bonnes lignes ; sans le symptome rapporte (14 lignes visitees)",
    'Module "xzoom7.dhop"' in code_sel and "ZoomTraiterSelection(" in code_sel
    and "ZoomApresRead" in apres_read and "XmeListSelectionCount(Zoom.IdTableau)" in compter
    and "XmeListNext(Zoom.IdTableau" in boucle
    and "ne traite pas les bonnes lignes" in boucle and "#576" in boucle
    and not any(r in sel for r in ("retour terrain", "14 lignes", "au meme moment")),
    "%s / %s" % (compter[:80], boucle[:120]))

# --- #572 -------------------------------------------------------------------------------
garnit = bloc(sel, "- les fonctions de lecture d'un tableau ne garnissent pas")
ni_l_un = bloc(sel, "Ni le RecordSql ni G1T2 ne sont cet enregistrement (#572)")
fautives = affirme_faux(p) + affirme_faux(h) + affirme_faux(s)
manques = ([f for f in FAUSSES if not affirme_faux(f)] + ["(juste) " + j for j in JUSTES if affirme_faux(j)])
cas("#572 : la lecture d'une ligne ne repositionne pas le RecordSql (page « Gestion de la liste associée à "
    "un tableau ») ; G1T2 est « Tableau ventilations », pas un enregistrement commun ; aucune phrase ne "
    "recopie la resynchronisation de #572 ; les fausses pistes essayees (et leur Erreur 234) ne s'ecrivent pas",
    "ne repositionne pas le RecordSql" in garnit and "Gestion de la liste associée à un tableau" in garnit
    and "Tableau ventilations" in ni_l_un and "pas un enregistrement commun" in ni_l_un
    and not any(r in sel for r in ("Erreur 234", "fausses pistes, vecues", "fait compiler l'appel"))
    and not fautives and not manques,
    "%s / %s / %s" % (garnit[:80], fautives[:1], manques[:2]))

# --- #581 -------------------------------------------------------------------------------
raf = section(p, "## Rafraichir la liste")
doc = bloc(raf, "La page « XmeListGetOffset » pose une contrainte sur cette fonction")
cas("#581 : contrainte de page courante documentee pour XmeListGetOffset ; elle ne vaut pas pour XmeListGetId ; "
    "ni le message d'execution rapporte (0x1E68), ni le lien deduit de ce message entre ZoomReactualiserPage et "
    "XmeListGetOffset, dans la page ou le SKILL.md",
    "page courante" in doc and "XmeListGetId" in doc and "ne depend pas de la page courante" in doc
    and not any(r in p or r in s for r in ("0x1E68", "Le piege (#581)", "constatee pour", "deduit du message",
                                           "la page du tableau doit etre la page courante"))
    and "## Rafraichir la liste :" not in p,
    doc[:200])

# --- #581 : le rafraichissement, ou le standard le place ; le contournement du partenaire est retire --------
lignes = [l for l in raf.splitlines() if l.startswith("|")]
def rang(debut):
    return next((i for i, l in enumerate(lignes) if l.startswith(debut)), -1)
r_liste, r_popup, r_champ = (rang("| Traitement lance depuis la liste"), rang("| Popup ouverte par votre code"),
                             rang("| Champ de la popup"))
codes_raf = "\n".join(codes_diva(section(brut, "## Rafraichir la liste")))
cas("#581 : le rafraichissement se place ou le standard le place (ZoomConsult ; apres le XmeRet de la popup, "
    "le precedent du standard rafraichissant par ZoomReactualiserListe) ; le contournement du partenaire -- "
    "un indicateur consomme dans ZoomAvantConsult -- ne s'ecrit pas, ni ce qu'il a vu de ZoomAvantInput",
    0 <= r_liste < r_popup and r_champ == -1 and "ZoomConsult" in lignes[r_liste]
    and "XmeRet" in lignes[r_popup] and "par ZoomReactualiserListe" in lignes[r_popup]
    and "en commentaire" in lignes[r_popup]
    and "Liste_A_Reactualiser" not in codes_raf and "Procedure ZoomAvantConsult" not in codes_raf
    and not any(r in raf for r in ("contournement", "indicateur", "retour terrain", "la plupart du temps",
                                   "meme precaution par defaut")),
    "rangs %d/%d/%d" % (r_liste, r_popup, r_champ))

# --- decision : un bouton ou un point d'arret se traite dans ZoomArret (en saisie), repris dans ZoomConsult ---------
liste = lignes[r_liste] if r_liste >= 0 else ""
ou = colonne(liste, 1)
appui = colonne(liste, 2)
cas("decision (2026-10-21) : un traitement lance depuis la liste (bouton, menu, point d'arret) se place dans la "
    "procedure qui recoit le point d'arret -- ZoomArret en saisie, ZoomConsult en consultation, le standard traite "
    "ses boutons dans les deux -- ; la page du bouton (manipulating-dhsf-screens) est nommee ; 170 des 315 garde",
    "ZoomArret en saisie" in ou and "ZoomConsult en consultation" in ou and "dans les deux" in ou
    and "bouton-toolbar-arret.md" in ou and "manipulating-dhsf-screens" in ou
    and "ZoomArret" in appui and "170 des 315" in appui,
    "%s / %s" % (ou[:160], appui[:120]))

# --- defaut ancien : le sommaire du SKILL.md ---------------------------------------------
entree = next((l for l in s.splitlines() if l.startswith("- Domaines couverts")), "")
domaines = section(s, "## Domaines couverts")
rangs = [l for l in domaines.splitlines() if re.match(r"^\|\s*\d+\s*\|", l)]
annonce = re.search(r"\((\d+)\)", entree)
cas("defaut ancien : le sommaire du SKILL.md n'annonce pas un nombre de domaines different du tableau "
    "(il disait 8 pour 9 lignes)",
    entree != "" and rangs and (annonce is None or int(annonce.group(1)) == len(rangs)),
    "%r pour %d lignes" % (entree, len(rangs)))

# --- renvois : la page est atteignable, les deux pages se renvoient, la regle MZ.MeCle est ecrite une fois
dix = next((l for l in rangs if "zoom-vs-programme.md" in l), "")
refs = bloc(s, "- [Zoom ou programme classique](reference/zoom-vs-programme.md)")
regle1 = bloc(section(h, "## Hooks executes dans plusieurs phases"), "1. Cle de masque et tableau")
base = os.path.dirname(PAGE)
casses = [c for c in re.findall(r"\]\(([^)#]+\.md)\)", lire_si(PAGE) + lire_si(HOOKS))
          if not os.path.isfile(os.path.normpath(os.path.join(base, c)))]
cas("renvois : le SKILL.md mene a la page (domaines et references), la page renvoie aux hooks, les hooks "
    "renvoient a la regle MZ.MeCle sans la reecrire (0x1E67 n'est explique qu'une fois), liens resolus",
    dix != "" and refs != "" and "(zoom-hooks-reference.md)" in p
    and "zoom-vs-programme.md" in regle1 and "jamais MZ.MeCle" in regle1
    and "0x1E67" not in h and "| Cle du masque |" not in h and not casses,
    "%s / %s / %s" % (dix[:60], regle1[:100], casses))

# --- la regle MZ.MeCle n'est ecrite qu'une fois : pas de seconde ecriture dans la page des hooks --
# Hors de la regle 1 (le renvoi), aucune phrase de zoom-hooks-reference.md ne nomme MZ.MeCle avec
# XmeListGetId(MZ.MeCle, avec Zoom.MsqEcran, avec le zoom ou avec la cle de masque : chacune de ces formes
# reecrit la regle (« Dans un zoom, n'employez jamais MZ.MeCle comme cle de masque. »). Le constat chiffre
# (« On n'y trouve jamais MZ.MeCle, XmeListGetId ni XmeListSelectionCount ») reste permis : il ne parle ni
# du zoom ni de la cle de masque, il dit ce que fait le standard dans ces hooks.
du_renvoi = set(phrases(regle1))


def reecrit_la_regle(ph):
    b = sans_accents(ph).lower()
    return "mz.mecle" in b and ("xmelistgetid(mz.mecle" in b or "zoom.msqecran" in b
                                or re.search(r"\bzooms?\b|\bcle (?:de|du) masque\b", b) is not None)


reecrites = [ph for ph in phrases(h) if ph not in du_renvoi and reecrit_la_regle(ph)]
REECRITURES = ("Dans un zoom, n'employez jamais MZ.MeCle comme cle de masque.",
               "Dans un zoom, la cle du masque n'est pas MZ.MeCle mais celle du zoom.",
               "Dans un zoom, XmeListGetId(MZ.MeCle, ...) casse a l'execution : utiliser Zoom.MsqEcran.")
CONSTATS = ("On n'y trouve jamais MZ.MeCle, XmeListGetId ni XmeListSelectionCount.",)
reecrites += ["(auto-controle, non vue) " + r for r in REECRITURES if not reecrit_la_regle(r)]
reecrites += ["(auto-controle, constat refuse) " + c for c in CONSTATS if reecrit_la_regle(c)]
cas("regle ecrite une fois : zoom-hooks-reference.md ne reecrit pas la regle MZ.MeCle hors de son renvoi vers "
    "zoom-vs-programme.md",
    regle1 != "" and not reecrites, " / ".join(r[:100] for r in reecrites))

ko = [r for r in RESULTATS if not r[1]]
print()
print("%d/%d cas OK" % (len(RESULTATS) - len(ko), len(RESULTATS)))
sys.exit(1 if ko else 0)
