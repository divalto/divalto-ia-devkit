#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le contrat de la condition et l'instance d'un Reader : la page reference/recordsql-advanced.md.

Six retours terrain ont donne une regle, chacune rejouee sur le bloc qui la porte. Les symptomes, couts
et logs SQL des partenaires, non reproduits, ne s'ecrivent pas : le cas « Vecus non reproduits » garde
ce retrait.

- #582 : une fonction de traitement chargee par un zoom conditionnait l'instance `Public` du zoom ;
  la recherche suivante du zoom ne rendait plus les lignes du filtre.
- #584 : des conditions posees sous des noms differents, jamais retirees, portees ensemble par la
  mise a jour suivante.
- #612 : deux traitements partageant une instance de module : la condition du premier reste pour le
  second, dont la mise a jour touche 0 ligne -- invisible si on teste chaque fonction seule.
- #610 : un accumulateur reutilise pour une seconde condition, sans etre remis a vide.
- #608 : un `OR` accumule puis un `AND`, que rien ne regroupe : `A OR (B AND C)`.
- #967 : `Init()` et une recherche sur l'instance d'un Reader, dans sa boucle.

Regles gardees ici : une seule sous-section pour #582, #584 et #612 (instance
dediee DECLAREE DANS LA FONCTION) ; la page n'affirme rien de ce que `Init()` fait des conditions
(la documentation dit seulement « initialise un RecordSql à espaces ») -- une garde a **liste fermee
de phrases relues** le tient (voir son en-tete) ; « retirer en entree comme le standard » est nuance (vrai hors
zooms, faux dans les zooms) ; ni l'erreur 3016 ni un « registre commun par nom » ne sont ecrits. Et
trois defauts anciens : le commentaire « repartir propre » de l'exemple, la meme formule dans le cas
« ajouter un critere », et la ligne de table « Init() : Reinitialise l'instance ».

Les mesures citees par la page (22 sur 30, 10 sur 261...) sont gardees telles qu'ecrites, pas
recalculees : le pack standard n'est pas livre avec le skill.

Lancer :
    py coding-diva-advanced/tests/test_contrat_condition.py
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from _communs import bloc, codes_diva, lire, nu, phrases, section  # noqa: E402

PAGE = os.path.join(SKILL, "reference", "recordsql-advanced.md")
SOMMAIRE = os.path.join(SKILL, "SKILL.md")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def plat(texte):
    return " ".join(nu(texte).split())


def sous_section(texte, titre):
    """La sous-section `### titre...` jusqu'au titre suivant de niveau 2 ou 3 ; '' si absente."""
    ls = texte.splitlines()
    for i, l in enumerate(ls):
        if l.startswith("### ") and nu(l[4:]).strip().startswith(titre):
            out = [l]
            for s in ls[i + 1:]:
                if s.startswith(("## ", "### ")):
                    break
                out.append(s)
            return "\n".join(out)
    return ""


def ligne_table(texte, debut):
    """Les cellules de la ligne de table dont la premiere cellule commence par `debut`."""
    for l in texte.splitlines():
        if l.startswith("|"):
            cellules = [plat(c) for c in l.strip().strip("|").split("|")]
            if cellules and cellules[0].startswith(debut):
                return cellules
    return []


def nommee():
    return sous_section(lire(PAGE), "Une condition nommee reste posee")


# --- garde : une liste FERMEE de phrases relues ----------------------------------------------------
# La decision : aucune page n'affirme ce que `Init()` fait des conditions. Deux gardes par mots (un
# verbe d'effet, une reserve « n'est pas documente ») ont laisse passer des affirmations et refuse des
# phrases justes : la formulation est ouverte, aucune liste de mots ne la ferme. La garde ferme donc
# la liste des PHRASES. Toute phrase des pages du plugin (tous les .md des skills hors tests/, et
# instructions/) qui nomme `Init` ET une condition -- quel que soit son verbe -- doit etre l'une des phrases RELUES
# ci-dessous, sous sa forme normalisee ; toute autre est refusee, fausse ou juste : elle se fait
# relire (elle ne doit rien affirmer de ce qu'Init() fait des conditions), puis s'ajoute a RELUES.
# Une phrase relue qui a disparu des pages est refusee aussi : la liste reste exacte.
# Decoupe : les phrases de `_communs.phrases()` (lignes de suite recollees), coupees encore sur `;`
# et `:` ; une ligne de table, cellule par cellule, chaque phrase precedee de la premiere cellule,
# qui en est le sujet (« Init() | ... »). Normalisation : emphase et accents graves retires, marque
# de puce ou de citation retiree, espaces et retours a la ligne ramenes a une espace, ponctuation
# finale retiree.
# Limite : la garde lit par UNITE -- la phrase (coupee sur `;` et `:`), la cellule de table
# (precedee de la premiere cellule de sa ligne, jamais de l'en-tete de colonne) et la ligne de code.
# Une affirmation qui nomme Init et une condition dans deux unites n'est pas vue : en-tete de colonne
# et cellule, titre puis paragraphe, commentaire de code sur deux lignes, deux phrases. Ni une phrase
# qui les designe sans les nommer (un pronom, « la reinitialisation », « les filtres »). Pages lues :
# tous les .md de skills/ (SKILL.md, reference/, versions/, scripts/) et de instructions/ ; pas lus :
# les tests/ (leurs README citent des contre-exemples), les evals.json, les gabarits, le code des
# scripts. Et la relecture reste humaine : la liste oblige a relire, elle ne prouve pas qu'une phrase
# relue est juste.
INIT = re.compile(r"\binit\b", re.I)
CONDITION = re.compile(r"condition", re.I)       # ClearAllCondition, RemoveCondition compris
RACINE_SKILLS = os.path.dirname(SKILL)
RELUES = {
    "inst.Init() | quand le standard veut repartir sans conditions, il les retire a part, a cote de "
    "l'Init(), par <XX>_ClearAllCondition -- faire de meme",
    "Init() | Ce qu'il fait des conditions nommees n'est pas documente",
    "Init() | les retirer a part (« Une condition nommee reste posee »)",
    "une fonction de traitement chargee par un zoom fait Init() et pose ses conditions (un comptage, "
    "une mise a jour) sur l'instance du zoom",
}
# Formes connues qui nomment Init() et une condition : aucune n'est relue, toutes sont refusees --
# les fausses parce qu'elles affirment, les justes parce qu'elles n'ont pas ete relues.
FORMES = (
    "Init() retire les conditions nommees.",
    "L'Init() purge aussi les conditions posees pour le reader.",
    "inst.Init() ne retire pas les conditions nommees.",
    "Init() vide l'instance et son registre de conditions.",
    "Un Init() garde les conditions posees avant.",
    "Init() remet les conditions nommees a zero.",
    "Init() efface aussi les conditions nommees, ce qui n'est pas documente mais constate.",
    "| `Init()` | Reinitialise l'instance et ses conditions nommees. | -- |",
    "| `Init()` | Met l'enregistrement a espaces. Retire aussi les conditions. | -- |",
    # reformulations : 9 fausses, 5 justes
    "Après un Init(), les conditions nommées sont retirées.",
    "Init(), comme le montre le standard, retire les conditions nommées.",
    "Init() retire les conditions nommées : ce n'est pas documenté mais constaté.",
    "Init() retire les conditions nommées (pas documenté, constaté sur le standard).",
    "Les conditions nommées disparaissent avec l'Init().",
    "Init() ne touche pas aux conditions nommées.",
    "Les conditions nommées survivent à un Init().",
    "Init() remet à blanc les conditions nommées.",
    "| `Init()` | Repart de zéro : plus aucune condition. | -- |",
    "Ne pas compter sur Init() pour retirer les conditions nommées.",
    "Retirer les conditions nommées par ClearAllCondition avant de relancer, sans compter sur Init().",
    "La documentation d'Init() ne parle pas des conditions : les retirer à part.",
    "| `ClearAllCondition` | À appeler avec l'Init() : retire toutes les conditions nommées. | -- |",
    "| `RemoveCondition(nom)` | Retire la condition de ce nom, qu'un Init() ait été fait ou non. | -- |",
)


def normaliser(t):
    t = " ".join(re.sub(r"[*`]", "", t).split())
    t = re.sub(r"^(?:[-+>]\s+|\d+\.\s+)+", "", t)
    return t.rstrip(" .;:")


def morceaux(texte):
    """Les phrases normalisees du texte, decoupees comme le dit l'en-tete de la garde."""
    lignes = texte.splitlines()
    out = []
    for l in lignes:
        if l.strip().startswith("|"):
            cellules = [normaliser(c) for c in l.strip().strip("|").split("|")]
            for c in cellules[1:]:
                for m in re.split(r"(?<=[.;:!?])\s+", c):
                    if normaliser(m):
                        out.append("%s | %s" % (cellules[0], normaliser(m)))
    reste = "\n".join(l for l in lignes if not l.strip().startswith("|"))
    for p in phrases(reste):
        for m in re.split(r"(?<=[;:])\s+", " ".join(p.split())):
            if normaliser(m):
                out.append(normaliser(m))
    return out


def a_relire(texte):
    """Les phrases du texte qui nomment Init() et une condition."""
    return [m for m in morceaux(texte) if INIT.search(m) and CONDITION.search(m)]


def pages_du_plugin():
    """Tous les .md des skills hors tests/ (SKILL.md, reference/, versions/, scripts/...), et ceux de
    instructions/ quand il est installe a cote des skills."""
    pages = []
    instructions = os.path.join(os.path.dirname(RACINE_SKILLS), "instructions")
    for racine in [RACINE_SKILLS] + ([instructions] if os.path.isdir(instructions) else []):
        for d, sous, fs in os.walk(racine):
            sous[:] = sorted(x for x in sous if x not in ("tests", "__pycache__") and not x.startswith("."))
            pages += [os.path.join(d, f) for f in sorted(fs) if f.endswith(".md")]
    return pages


# ------------------------------------------------------------------------------------------------

@cas("#582 -- l'instance Public est commune (pages « Public », « RecordSql associé au Zoom ») ; "
     "un traitement ne conditionne jamais l'instance du zoom")
def cas_582():
    s = nommee()
    assert s, "sous-section « Une condition nommee reste posee » absente"
    qui = plat(bloc(s, "**Qui partage l'instance.**"))
    for attendu in ("page « Public » : « A l'exécution, les données publiques sont communes à tous les modules "
                    "et masques qui ont déclaré ces données avec Public. »",
                    "doit etre Public dans son module de traitements (page « RecordSql associé au Zoom »)",
                    "Public ou non, sert aussi a toutes les fonctions de ce module"):
        assert attendu in qui, "absent du paragraphe « Qui partage » : %s" % attendu
    puce = plat(bloc(s, "- une fonction de traitement chargee par un zoom"))
    assert "sur l'instance du zoom" in puce and "pesent sur la recherche suivante du zoom" in puce \
        and "#582" in puce, puce
    regle = plat(bloc(s, "**La regle**"))
    assert "instance dediee, declaree dans la fonction" in regle and "jamais sur l'instance du zoom" in regle, regle
    assert "Lire la fiche courante dans l'instance du zoom reste permis" in regle, regle
    return "communes, zoom Public, symptome, instance dediee"


@cas("Decision -- l'instance dediee est DECLAREE DANS LA FONCTION, jamais une instance de module, "
     "Public ou non ; l'exemple du standard le montre")
def cas_dediee():
    s = nommee()
    regle = plat(bloc(s, "**La regle**"))
    assert "ni sur une instance de module que d'autres fonctions conditionnent, Public ou non" in regle, regle
    code = next((c for c in codes_diva(s) if "Affaire_loc" in c), "")
    assert code, "l'exemple du standard (instance dediee) est absent"
    lignes = [l.strip() for l in code.splitlines() if l.strip()]
    decl = next((i for i, l in enumerate(lignes) if l.startswith("RecordSQL") and "Affaire_loc" in l), -1)
    debut = next((i for i, l in enumerate(lignes) if l.lower().startswith("beginp")), -1)
    assert 0 <= decl < debut, "l'instance dediee n'est pas declaree dans la procedure, avant beginp"
    assert any("Seek_Affaire(Affaire_loc, Affaire.Affaire)" in l for l in lignes), "lecture de la cle dans le zoom"
    return "declaree avant beginp, la cle lue dans l'instance du zoom"


@cas("#584 -- ce que retire chaque geste : RemoveCondition (ce nom seul), ClearAllCondition (toutes), "
     "AddCondition (rien) ; des noms differents s'empilent")
def cas_584():
    s = nommee()
    assert "elle seule" in " ".join(ligne_table(s, ".Where.RemoveCondition(nom)")), ligne_table(s, ".Where.RemoveCondition")
    assert "toutes les conditions" in " ".join(ligne_table(s, "<XX>_ClearAllCondition")), "ClearAllCondition"
    add = " ".join(ligne_table(s, ".Where.AddCondition(nom, ...)"))
    assert add.startswith(".Where.AddCondition(nom, ...) rien") and "celles des autres noms restent" in add, add
    puce = plat(bloc(s, "- plusieurs blocs de code posent chacun une condition sous un nom different"))
    assert "les porte ensemble" in puce and "#584" in puce, puce
    return "trois gestes, et l'empilement vecu"


@cas("#612 -- une condition passe d'une action a l'autre ; un test de chaque fonction seule ne le "
     "montre pas ; « retirer en entree » nuance (hors zooms / zooms)")
def cas_612():
    s = nommee()
    ouverture = plat(bloc(s, "Une condition posee par"))
    assert "reste dans l'instance tant qu'on ne la retire pas" in ouverture and "d'un appel a l'autre" in ouverture, ouverture
    puce = plat(bloc(s, "- deux traitements partagent une instance de module"))
    for attendu in ("porte encore sa condition (#612)", "Tester chaque fonction seule", "enchainer les deux actions"):
        assert attendu in puce, "absent : %s" % attendu
    mesure = plat(bloc(s, "**Retirer en entree : ce que fait le standard.**"))
    for attendu in ("hors des zooms, 22 routines sur 30 commencent par <XX>_ClearAllCondition",
                    "Dans les zooms (_sql.dhsp), 10 sur 261 seulement",
                    "ne retire en entree que son propre nom (139 routines) ou rien (112)",
                    "dans un zoom c'est voulu ; dans un traitement qui partage une instance, c'est le piege"):
        assert attendu in mesure, "absent de la mesure : %s" % attendu
    return "portee, symptome, mesure 22/30 et 10/261"


@cas("#610 -- un accumulateur reutilise se remet a vide ; Init() ne le vide pas ; le trio du standard")
def cas_610():
    s = sous_section(lire(PAGE), "Deux conditions dans une routine")
    assert s, "sous-section « Deux conditions dans une routine » absente"
    t = plat(s)
    assert "chaque AddAndCondition ajoute son Case a ce qu'elle contient deja" in t, "l'accumulation ajoute"
    assert "#610" in t and "Init() n'y change rien" in t and "pas du RecordSql" in t, "Init et l'accumulateur"
    code = next((c for c in codes_diva(s) if "ClearAllCondition" in c), "")
    gestes = [l.split(";")[0].strip() for l in code.splitlines() if l.strip()]
    assert gestes == ['wEntetePiece.Init()', 'GT_ClearAllCondition(wEntetePiece, TRUE)', 'vCondition = " "'], gestes
    reflexe = plat(bloc(s, "> **Reflexe de relecture**"))
    assert "AddCondition(<autre nom>, var)" in reflexe and "var = ' '" in reflexe, reflexe
    return "accumulation, Init sans effet sur la variable, trio, reflexe"


@cas("#608 -- AddOrCondition dans la table ; rien ne regroupe le bloc OR ; les trois formes du "
     "standard, et le cout de la troisieme")
def cas_608():
    texte = lire(PAGE)
    ligne = ligne_table(texte, ".Where.<Case>.AddOrCondition(var)")
    assert ligne and "rien ne regroupe" in ligne[1], "ligne de table AddOrCondition : %s" % ligne
    # la ligne _OrNull interdisait toute combinaison par AddOrCondition,
    # ce que contredit la forme du standard (parentheses posees a la main) ; l'interdit des dates
    # vides reste, borne au bloc non regroupe, avec un renvoi a la section
    ornull = ligne_table(texte, ".Where.<Case>_OrNull(...)")
    assert ornull and "Case qui garde les lignes sans date" in ornull[1], "ligne _OrNull : %s" % ornull
    assert ("combines par AddOrCondition sans regrouper le bloc" in ornull[1]
            and "Un OR dans une accumulation" in ornull[1]), "ligne _OrNull : %s" % ornull[1]
    s = sous_section(texte, "Un OR dans une accumulation")
    assert s, "sous-section « Un OR dans une accumulation » absente"
    t = plat(s)
    assert "A OR (B AND C)" in t and "C ne filtre plus rien" in t and "#608" in t, "le mecanisme"
    assert "le OR dans le corps d'une seule Case" in t and "Dates vides" in t, "forme 1"
    code = next((c for c in codes_diva(s) if "AddOrCondition" in c), "")
    lignes = [l for l in code.splitlines() if l.strip()]
    i_or = max(i for i, l in enumerate(lignes) if "AddOrCondition" in l)
    i_par = next(i for i, l in enumerate(lignes) if "'('" in l and "')'" in l)
    i_and = next(i for i, l in enumerate(lignes) if "AddAndCondition" in l)
    assert i_or < i_par < i_and, "les parentheses ne ferment pas le bloc OR avant le AND : %s" % lignes
    troisieme = plat(bloc(s, "- **le bloc `OR` dans sa propre variable"))
    assert "un nom de plus a retirer" in troisieme, "troisieme forme : %r" % troisieme
    reflexe = plat(bloc(s, "> **Reflexe de relecture**"))
    assert "Le linter ne le signale pas" in reflexe, reflexe
    return "table, mecanisme, trois formes, parentheses entre le OR et le AND"


@cas("#967 -- dans la boucle, l'instance du Reader porte la ligne courante ; la recherche passe par "
     "une instance dediee ; le linter le signale (R12)")
def cas_967():
    s = section(lire(PAGE), "## Reader -- lecture sequentielle")
    puce = plat(bloc(s, "- **Dans la boucle, l'instance du Reader porte la ligne courante.**"))
    for attendu in ("Un Init() sur la meme instance", "remplace cette ligne", "#967",
                    "instance dediee", "Seek_Ventilation(BlasVentilation, ...)",
                    "linting-diva-code le signale (regle R12"):
        assert attendu in puce, "absent : %s" % attendu
    return "ligne courante, instance dediee, exemple du standard, renvoi au linter"


@cas("Defauts anciens -- « repartir propre » (exemple et cas 1) et « Init() : Reinitialise l'instance »")
def cas_anciens():
    texte = lire(PAGE)
    contrat = section(texte, "## Le contrat de la condition")
    code = codes_diva(contrat)[0] if codes_diva(contrat) else ""
    rem = next((l for l in code.splitlines() if "RemoveCondition" in l), "")
    assert "repartir propre" not in rem and "elle seule" in rem, rem
    point = plat(bloc(texte, "- **Nom de condition distinct.**"))
    assert "repartir propre" not in point and "elle seule" in point, point
    init = ligne_table(texte, "Init()")
    assert init and "a espaces" in init[1] and "n'est pas documente" in init[1] and "Reinitialise" not in init[1], init
    return "les trois formules corrigees"


@cas("Decision -- liste fermee : toute phrase des pages qui nomme Init() et une condition est une "
     "phrase relue ; ni « registre », ni erreur 3016")
def cas_garde():
    # auto-controle : chaque forme connue est vue, et aucune n'est admise (aucune n'est relue)
    non_vues = [f for f in FORMES if not a_relire(f)]
    admises = [f for f in FORMES if all(m in RELUES for m in a_relire(f))]
    assert not non_vues and not admises, "auto-controle : non vues %s / admises %s" % (non_vues, admises)
    # auto-controle : un reformatage (cellules re-espacees, emphase, puce coupee) ne change rien
    reformate = ("|   **`Init()`**   |  Met l'enregistrement a espaces.   Ce qu'il fait des **conditions "
                 "nommees** n'est pas documente : les retirer a part (« Une condition nommee reste posee »). | -- |\n\n"
                 "- une fonction de traitement chargee par un zoom fait `Init()`\n"
                 "  et pose ses **conditions** (un comptage, une mise a jour)\n"
                 "  sur l'instance du zoom : la recherche suivante ne rend plus les bonnes lignes.\n")
    hors = [m for m in a_relire(reformate) if m not in RELUES]
    assert not hors and len(a_relire(reformate)) == 3, "reformatage : %s" % a_relire(reformate)
    # les pages du plugin
    vues = {}
    for p in pages_du_plugin():
        for m in a_relire(lire(p)):
            vues.setdefault(m, os.path.relpath(p, RACINE_SKILLS))
    non_relues = ["%s : %s" % (vues[m], m) for m in sorted(set(vues) - RELUES)]
    assert not non_relues, ("phrase(s) non relue(s) -- la faire relire (elle ne doit rien affirmer de ce "
                            "qu'Init() fait des conditions), puis l'ajouter a RELUES : %s" % non_relues)
    disparues = sorted(RELUES - set(vues))
    assert not disparues, "phrase(s) relue(s) absente(s) des pages -- la retirer de RELUES : %s" % disparues
    t = plat(lire(PAGE))
    assert not re.search(r"\bregistre\b", t, re.I), "un « registre » des conditions est ecrit"
    assert "3016" not in t, "l'erreur 3016 est ecrite"
    return "%d pages lues, %d phrases nomment Init() et une condition, toutes relues ; %d formes refusees" % (
        len(pages_du_plugin()), len(vues), len(FORMES))


@cas("Vecus non reproduits -- les symptomes, couts et logs SQL des partenaires (#582, #584, #612, #610, #608, "
     "l'accumulation sans AddCondition final) ne s'ecrivent pas ; les regles gardent leur numero d'issue")
def cas_vecus_retires():
    t = plat(lire(PAGE))
    for retire in ("defaut vecu", "defauts vecus", "c'est un defaut **vecu**", "log SQL",
                   "ne rend plus les lignes du filtre",            # symptome (#582)
                   "une ligne sur trois",                          # symptome (#584)
                   "touche **0 ligne**", "touche 0 ligne",         # symptome (#612)
                   "rendait toujours 0",                           # symptome (#610)
                   "Date IS NULL) AND (NumPF",                     # requete du partenaire (#608)
                   "ramenait presque toute la table",              # cout (accumulation sans AddCondition)
                   "requetes envoyees"):
        assert retire.replace("**", "") not in t, "vecu de partenaire non reproduit revenu : %r" % retire
    for regle in ("aucune erreur (#610)", "C ne filtre plus rien. Aucune erreur (#608)",
                  "combinee en AND aux autres (#584, #612)"):
        assert regle in t, "regle absente : %s" % regle
    return "symptomes, couts et logs retires ; regles et provenances gardees"


@cas("Renvois -- le SKILL.md mene a la page pour la condition qui reste posee")
def cas_sommaire():
    md = lire(SOMMAIRE)
    ligne = next((l for l in md.splitlines() if l.startswith("| 6 | RecordSql avance")), "")
    assert "condition nommee qui reste posee" in plat(ligne) and "recordsql-advanced.md" in ligne, ligne
    return "domaine 6 du SKILL.md"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            print("  OK   %s\n         -> %s" % (titre, fn()))
        except Exception as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s: %s" % (titre, type(e).__name__, str(e)[:400]))
    print("\nBILAN : %d/%d cas OK" % (len(CAS) - len(echecs), len(CAS)) if not echecs
          else "\nBILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
