#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ce qui s'ecrit dans un hook de zoom : les sections de reference/zoom-hooks-reference.md.

Quatre retours terrain y ont donne une regle, chacune rejouee sur le bloc qui la porte ; ce que les
partenaires ont vecu sans que nous l'ayons reproduit (ce qu'ils ont vu s'executer, leur contournement,
les messages et symptomes obtenus) ne s'ecrit pas, et les cas gardent ce retrait :

- #573 : `ZoomAvantInput`, `ZoomAvantConsult` et `Maj_Menu_Boutons` s'executent dans plusieurs
  phases ; un code qui touche au tableau sans tester la phase casse ailleurs que dans la liste.
- #639 : le zoom ne controle que l'index principal ; toute autre unicite se controle au point
  d'ecriture (`ZoomAvantWrite` ET `ZoomAvantRewrite`), ligne en cours exclue, et une cle qui
  gagne une composante oblige a revisiter les gardes « si la cle a change ».
- #641 : une recherche lancee depuis un hook se fait sur une instance distincte de celle du
  zoom -- ce n'est pas la fonction recopiee qui casse le tableau, c'est l'instance qu'on lui passe.
- #754 : les hooks `Apres*` s'executent aussi apres un abandon ; pas d'`Init()` ni de recherche
  sur le RecordSql dont les champs sont a l'ecran.

Regles gardees ici : depuis un hook, seule la forme du standard
(instance distincte) -- et la fonction citee par #641, du specifique, n'est citee nulle part ;
pour une table liee a la fiche, pas de regle, l'ideal est de centraliser sa mise a jour dans
l'objet metier, et aucune page ne presente l'ecriture dans les hooks `Apres*` comme une pratique.
Et un defaut ancien, dans une copie de ce savoir : `generating-zoom-sql` rangeait
`Zoom.Ok = 'O'` parmi les valeurs a poser dans les hooks `Apres*`.

Les cas lisent le BLOC qui porte l'affirmation, pas la page entiere. Les mesures citees par la
page sont gardees telles qu'ecrites : le pack standard n'est pas livre avec le skill.

Lancer :
    py coding-diva-advanced/tests/test_hooks_zoom_execution.py
"""
import hashlib
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SKILLS = os.path.dirname(SKILL)
sys.path.insert(0, HERE)
from _communs import bloc, codes_diva, lire, lire_si, nu, phrases, section  # noqa: E402

HOOKS = os.path.join(SKILL, "reference", "zoom-hooks-reference.md")
PROCEDURES = os.path.join(SKILLS, "generating-zoom-sql", "reference", "zoom-procedures.md")
# La fonction citee par #641 est du specifique (absente du standard) : aucun fichier livre ne la
# nomme, ni elle ni le RecordSql qu'elle recherche. Ce test ne les ecrit pas non plus : il compare
# l'empreinte SHA-256 de chaque mot (en minuscules) des fichiers livres a celle de ces deux noms.
EMPREINTES_641 = {
    "7ef944e601155937877552b55a154ade9f415fe7d7b1832b0f14d5d1b73c28be",
    "e70becfcb2df049b1616731b38b1c2eda54cdbca9b0faaa9977332ad41ea6a88",
}


def cite_le_specifique(texte):
    return any(hashlib.sha256(m.lower().encode("utf-8")).hexdigest() in EMPREINTES_641
               for m in set(re.findall(r"\w+", texte)))

# Garde de relecture (decision sur la table liee) : une PHRASE qui nomme une table (quelle qu'elle soit :
# « liee », « complementaire », « des lignes »...), un hook Apres* du zoom et un verbe d'ecriture, presente
# l'ecriture dans ce hook comme une pratique -- sauf si la negation porte sur CE verbe (« ne pas ecrire »,
# « n'ecrit pas », « plutot que d'ecrire », « rien n'impose d'ecrire », « evitez d'ecrire »). Une negation
# ailleurs dans la phrase (« ..., qui ne s'execute pas seulement apres un succes ») ne compte pas. Limite
# assumee (README des tests) : une phrase qui designe la table par son seul nom, sans le mot « table »
# (« les lignes liees »), lui echappe.
TABLE = re.compile(r"\btables?\b")
APRES = re.compile(r"zoomapres(?:creation|modification|suppression)|hooks? apres|apres\*")
ECRIRE = re.compile(r"\b(?:ecri|reecri|repercut|enregistr(?!ement)|mettre a jour|mise a jour|insert|update)\w*")
FAUSSES = (
    "Ecrire la table liee dans ZoomApresCreation et ZoomApresModification, apres le succes de la fiche.",
    "Pour une table complementaire, repercuter l'ecriture dans les hooks Apres* du zoom.",
    "La mise a jour d'une table liee se fait dans ZoomApresModification.",
    # negation dans la proposition suivante, puis synonyme de « table liee »
    "Ecrire la table liee dans ZoomApresCreation, qui ne s'execute pas seulement apres un succes.",
    "Mettre a jour la table des lignes dans ZoomApresModification.",
    # forme connue : verbe « enregistrer »
    "Dans ZoomApresCreation, on enregistre la table liee.",
)
JUSTES = (
    "Ne pas ecrire la table liee dans ZoomApresCreation.",
    "Il n'y a pas de regle pour la table liee ; l'ideal est l'objet metier plutot que ZoomApresCreation.",
    "Tout code qui, dans ces hooks, depend de la reussite de l'ecriture teste d'abord Zoom.Ok.",
    "Plutot que d'ecrire la table liee dans ZoomApresCreation, la centraliser dans l'objet metier.",
    "Le zoom n'ecrit pas la table liee dans ZoomApresModification.",
    # formes justes que la garde refusait
    "Rien n'impose d'ecrire la table liee dans ZoomApresCreation.",
    "Evitez d'ecrire la table liee dans ZoomApresCreation.",
    "Il ne faut jamais ecrire la table liee dans ZoomApresCreation.",
)


def ecriture_niee(b, m):
    avant, apres = b[max(0, m.start() - 25):m.start()], b[m.end():m.end() + 25]
    return bool(re.search(r"(?:(?:\bne\b|\bn')[^.]{0,15}\b(?:pas|jamais|plus)|\bplutot que"
                          r"|\brien n'(?:impose|oblige|exige)|\bevit\w*)\s*(?:d'|de\s+)?$", avant)
                or (re.search(r"\bne\b|\bn'", avant) and re.match(r"\s*(?:pas|jamais|plus)\b", apres)))

RESULTATS = []


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition)))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom,
                           ("  -- " + detail) if detail and not condition else ""))


def sans_accents(t):
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def pratique_apres(texte):
    fautives = []
    for ph in phrases(texte):
        b = sans_accents(nu(ph)).lower()
        if (TABLE.search(b) and APRES.search(b)
                and any(not ecriture_niee(b, m) for m in ECRIRE.finditer(b))):
            fautives.append(ph)
    return fautives


if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

brut = lire_si(HOOKS)       # les blocs de code se lisent sur le texte brut : nu() retire les ```
h = nu(brut)

# --- #573 -------------------------------------------------------------------------------
ph = section(h, "## Hooks executes dans plusieurs phases")
ai = bloc(ph, "- ZoomAvantInput --")
ac = bloc(ph, "- ZoomAvantConsult --")
mmb = bloc(ph, "- Maj_Menu_Boutons")
code = next((c for c in codes_diva(section(brut, "## Hooks executes dans plusieurs phases"))
             if "Procedure ZoomAvantInput" in c), "")
garde = re.search(r"If\s+Zoom\.TypeInput\s*=\s*ZOOM_S_CONSULT[^\n]*\n(?:(?!EndIf).)*?Zoom\.IdTableau",
                  code, re.S | re.I)
action = bloc(ph, "3. Un controle qui depend de la selection se fait au moment de l'action")
essai = bloc(ph, "4. Ni le compilateur ni le linter ne le voient")
# Ce que le partenaire a vu (ZoomAvantInput pendant une liste de choix d'un autre ecran) et son
# contournement « qui a tenu en recette » n'ont pas ete reproduits : ils ne s'ecrivent pas.
retires_573 = [r for r in ("Observe sur le terrain", "s'est execute pendant", "tenu en recette",
                           "contournement")
               if r in ph]
cas("#573 : ZoomAvantInput (avant toute saisie ou consultation, phase dans Zoom.TypeInput), ZoomAvantConsult "
    "(tous modes d'affichage) et Maj_Menu_Boutons (appelee par les deux) s'executent dans plusieurs phases ; "
    "ce que le partenaire a vu, non reproduit, ne s'ecrit pas",
    "avant toute saisie ou consultation" in ai and all(k in ai for k in ("ZOOM_S_CONSULT", "ZOOM_S_DEPART",
                                                                          "ZOOM_S_SAISIE"))
    and "valide que dans ZoomAvantInput" in ai and "tous modes d'affichage" in ac
    and "toutes leurs phases" in mmb and not retires_573,
    "%s / %s / revenus : %s" % (ai[:80], mmb[:80], retires_573))
cas("#573 : tester la phase avant de toucher au tableau (Zoom.IdTableau sous If Zoom.TypeInput = "
    "ZOOM_S_CONSULT) ; le controle lie a la selection se fait au moment de l'action ; essai dans le client",
    garde is not None and "pas dans ces hooks (#573)" in action
    and "essai dans le client" in essai and "listes de choix" in essai,
    "garde : %s / %s" % (garde is not None, action[:100]))

# --- #639 -------------------------------------------------------------------------------
un = section(h, "## Controler une unicite qui n'est pas l'index principal")
principal = bloc(un, "Le zoom ne controle qu'une unicite")
ecriture = bloc(un, "Toute autre unicite")
gardes = bloc(un, "Quand une cle d'unicite gagne une composante")
precedent = bloc(un, "Precedent du standard X.13, gatz032_sql.dhsp")
# La REGLE elle-meme (« au point d'ecriture : ZoomAvantWrite (...) et ZoomAvantRewrite (...) »), pas le bloc :
# le bloc cite aussi les pages « ZoomAvantWrite » et « ZoomAvantRewrite », qui fourniraient les deux noms meme
# si la regle n'en nommait plus qu'un.
regle_ecriture = re.search(r"au point d'ecriture\s*:\s*ZoomAvantWrite\s*\([^)]*\)\s*et\s*ZoomAvantRewrite\s*\(",
                           ecriture)
cas("#639 : le zoom ne controle que l'index principal (ZoomApresCleCreation + Where.Exists, en creation) ; "
    "toute autre unicite au point d'ecriture, ZoomAvantWrite ET ZoomAvantRewrite, ligne en cours exclue ; "
    "inventorier les gardes « si la cle a change » ; precedent gatz032_sql.dhsp",
    "index principal" in principal and "ZoomApresCleCreation" in principal and "Where.Exists" in principal
    and "creation et duplication" in principal
    and regle_ecriture is not None
    and "exclut la ligne en cours" in ecriture and "#639" in ecriture
    and "si la cle a change" in gardes and "inventorier d'abord" in gardes
    and "ZoomAvantWrite et ZoomAvantRewrite" in precedent and "a exclure de la recherche" in precedent,
    "%s / %s" % (ecriture[:100], gardes[:80]))

# --- #641 -------------------------------------------------------------------------------
re_ = section(h, "## Rechercher depuis un hook : sur une instance distincte de celle du zoom")
regle = bloc(re_, "Regle :")
seek = bloc(re_, "Une fonction Seek_<Vue> d'objet metier")
exists = bloc(re_, "- Controle d'existence")
lecture = bloc(re_, "- Lecture dont on veut les champs")
cas("#641 : depuis un hook, la recherche se fait sur une instance distincte, jamais sur l'instance du zoom ; "
    "Seek_ coupe les jointures sans activer de colonne, a la difference de SeekAndLoad_ ; Exists_ et une "
    "instance locale (exemple du standard) sont les deux formes",
    "instance distincte" in regle and "jamais sur l'instance du zoom" in regle
    and "coupe les jointures" in seek and "n'active aucune colonne" in seek and "SeekAndLoad_" in seek
    and "#641" in seek and "Exists_<T>" in exists and "sa propre instance" in exists
    and "gttz500_sql.dhsp" in lecture and "Affaire_Seek" in lecture
    # le message d'execution et le symptome rapportes (#641, #754), non reproduits, ne s'ecrivent pas
    and "n'est pas accessible dans le tableau" not in re_ and "perd ce que l'operateur a saisi" not in re_,
    "%s / %s" % (regle[:100], seek[:100]))

# --- decision : depuis un hook, seule la forme du standard -------------------------------
pas_forme = bloc(re_, "Reactiver toutes les colonnes")
cites = []
for racine, _, fichiers in os.walk(SKILLS):
    for nom in fichiers:
        if nom.endswith((".md", ".py", ".json", ".j2")):
            if cite_le_specifique(lire(os.path.join(racine, nom))):
                cites.append(os.path.relpath(os.path.join(racine, nom), SKILLS))
cas("decision (2026-10-19) : seule la forme du standard -- reactiver les colonnes sur l'instance du zoom "
    "n'est pas la forme a suivre -- et la fonction specifique de #641 n'est citee par aucun fichier livre",
    "n'est pas la forme a suivre" in pas_forme and "instance du zoom" in pas_forme and not cites,
    "%s / %s" % (pas_forme[:100], cites))

# --- #754 -------------------------------------------------------------------------------
ap = section(h, "## Hooks Apres")
abandon = bloc(ap, "Les pages « ZoomApresCreation »")
init = bloc(ap, "- Pas d'Init()")
sonde = bloc(ap, "- Pas de recherche sur cette instance")
cas("#754 : les hooks Apres* s'executent aussi apres un abandon -- tester Zoom.Ok = 'O' ; pas d'Init() ni de "
    "recherche sur le RecordSql dont les champs sont a l'ecran (sonder sur une instance distincte)",
    "ou apres l'abandon" in abandon and "if Zoom.Ok = 'O'" in abandon
    and "initialise un RecordSql à espaces" in init and "perdu" in init
    and "instance distincte" in sonde and "Rechercher depuis un hook" in sonde
    and "Deux pieges (#754)" in ap and "pieges vecus" not in ap,
    "%s / %s" % (abandon[:100], init[:80]))

# --- decision : la table liee a la fiche -----------------------------------------------------
liee = bloc(ap, "Ou mettre a jour une table liee a la fiche")
fautives = []
for racine, _, fichiers in os.walk(SKILLS):
    for nom in fichiers:
        if nom.endswith(".md") and os.sep + "tests" + os.sep not in os.path.join(racine, nom) + os.sep:
            for x in pratique_apres(lire(os.path.join(racine, nom))):
                fautives.append("%s : %s" % (nom, x[:80]))
manques = ([f for f in FAUSSES if not pratique_apres(f)] + ["(juste) " + j for j in JUSTES if pratique_apres(j)])
cas("decision (2026-10-19) : table liee a la fiche -- pas de regle, cela depend du contexte, l'ideal est de "
    "centraliser sa mise a jour dans l'objet metier ; aucune page ne presente l'ecriture dans les hooks "
    "Apres* comme une pratique (garde de relecture)",
    "pas de regle" in liee and "depend du contexte" in liee and "centraliser" in liee
    and "objet metier" in liee and not fautives and not manques,
    "%s / %s / %s" % (liee[:120], fautives[:2], manques[:2]))

# --- defaut ancien : la copie de generating-zoom-sql -------------------------------------
pr = nu(lire(PROCEDURES))
poser = [l for l in pr.splitlines() if re.match(r"^\|\s*Zoom\.Ok\s*=\s*'O'\s*\|", l)]
lu = next((l for l in pr.splitlines() if l.startswith("| If Zoom.Ok = 'O'")), "")
cas("defaut ancien : generating-zoom-sql ne range plus Zoom.Ok = 'O' parmi les valeurs a poser dans les "
    "hooks Apres* -- il est lu, pose par le zoom, et ces hooks s'executent aussi apres un abandon",
    not poser and "(lu :" in lu and "le zoom qui le pose" in lu and "abandon" in lu
    and "zoom-hooks-reference.md" in lu,
    "%s / %s" % (poser[:1], lu[:120]))

ko = [r for r in RESULTATS if not r[1]]
print()
print("%d/%d cas OK" % (len(RESULTATS) - len(ko), len(RESULTATS)))
sys.exit(1 if ko else 0)
