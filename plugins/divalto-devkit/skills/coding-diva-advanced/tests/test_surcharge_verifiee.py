#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests de coherence de la page de surcharge.

RETEX #36 #226 #272 #294 #297 #300 #320.

Meme principe que `test_syntaxe_verifiee.py` : l'orchestrateur LLM interroge le graphe et
consigne, la suite verifie **hors ligne** que la page et le releve concordent. Les scripts
du plugin n'appellent jamais le MCP.

Ce que les cas gardent :

- Deux lignes du tableau de visibilite etaient **fausses** -- `Private` donne « non
  verifie » alors qu'il est documente, et `Protected` donne « inexistant en pratique »
  alors qu'on le cherchait la ou il ne peut pas apparaitre (ce n'est pas un modificateur
  de fonction). Les cas 2 et 3 empechent ces deux affirmations de revenir.
- La page cite des **mesures** (PP/TT, params vides). Une page qui derive des chiffres qui
  la fondent est pire qu'une page sans chiffres : le cas 6 les confronte au releve.
- La correction touche un **autre skill** (`manipulating-dhsf-screens`). Le cas 9 verifie
  que la nuance y est, et qu'elle renvoie ici.

Lancer :
    py coding-diva-advanced/tests/run_all.py
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from _communs import lire, nu, plat, section  # noqa: E402  (helpers partages, cf. _communs.py)
SKILL = os.path.abspath(os.path.join(HERE, ".."))
SKILLS = os.path.abspath(os.path.join(SKILL, ".."))
PAGE = os.path.join(SKILL, "reference", "overwrite-pattern.md")
RELEVE = os.path.join(SKILL, "reference", "keywords-verifies.json")
PAGE_DHSF = os.path.join(SKILLS, "manipulating-dhsf-screens", "reference",
                         "dhsf-overwrite-pattern.md")
PAGE_MCP = os.path.join(SKILLS, "querying-diva-graph", "reference", "mcp-query-pitfalls.md")

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def releve():
    return json.loads(lire(RELEVE))


# --------------------------------------------------------------------------

@cas("1. Le releve couvre les mots-cles de visibilite cites par la page")
def cas1():
    e = releve()["existe"]
    attendus = ("public", "private", "protected", "extern", "overwrite", "overwrittenby",
                "module")
    manquants = [m for m in attendus if m not in e]
    assert not manquants, "absent(s) du releve : %s" % manquants
    directs = [m for m in attendus if e[m]["confiance"] == "direct"]
    return "%d mots-cles, dont %d verifies en direct" % (len(attendus), len(directs))


def ligne_tableau(chemin, mot):
    """La ligne de tableau dont la PREMIERE cellule porte ce mot-cle.

    On teste la ligne, pas la page entiere : la page contient forcement l'ancienne
    formulation, puisqu'elle la cite dans sa note de correction (« Private y etait donne
    non verifie »). Une assertion sur l'absence d'une chaine dans TOUTE la page
    interdirait donc de documenter la correction -- c'est le piege dans lequel ces deux
    cas sont tombes a leur premiere ecriture.
    """
    for ligne in lire(chemin).split("\n"):
        if not ligne.lstrip().startswith("|"):
            continue
        cellules = [c.strip() for c in ligne.strip().strip("|").split("|")]
        if cellules and cellules[0].strip("`* ").lower() == mot.lower():
            return " ".join(cellules)
    raise AssertionError("aucune ligne de tableau pour `%s` dans %s"
                         % (mot, os.path.basename(chemin)))


@cas("2. `Private` est presente comme un mecanisme documente, pas comme une inconnue")
def cas2():
    """L'ancienne ligne disait « non verifie. Ne pas s'y fier : utiliser la forme canonique »."""
    ligne = ligne_tableau(PAGE, "Private")
    assert "non verifie" not in ligne.lower(), (
        "la ligne Private ne doit plus la donner pour non verifiee : %s" % ligne)
    assert "n'est PAS une surcharge" in nu(ligne), (
        "la ligne doit dire ce que Private SIGNIFIE : cette fonction n'est pas une surcharge")
    t = nu(plat(PAGE))
    assert "ni Public ni Private est une fonction de surcharge" in t, (
        "la regle qui structure la section doit etre ecrite : sans modificateur = surcharge")
    note = releve()["existe"]["private"]["note"]
    assert "module de SURCHARGE" in note, note
    return "ligne corrigee, corollaire et provenance ecrits"


@cas("3. `Protected` n'est PAS presente comme un modificateur de fonction")
def cas3():
    """Ancienne erreur de categorie : compte a 0 la ou il ne peut pas apparaitre."""
    ligne = ligne_tableau(PAGE, "Protected")
    assert "inexistant" not in ligne.lower(), (
        "Protected n'etait pas absent, il etait cherche au mauvais endroit : %s" % ligne)
    assert "DONNEES" in ligne, "la ligne doit dire ce que Protected EST"
    t = plat(PAGE)
    for decl in ("HFile", "HTmpFile", "Record", "RecordDiva"):
        assert decl in t, "%s absent : les declarations que Protected peut preceder" % decl
    note = releve()["existe"]["protected"]["note"]
    assert "JAMAIS" in note, note
    return "categorie corrigee, les 4 declarations citees"


@cas("4. Le partage de DONNEES entre modules est documente (`Extern`), pas nie")
def cas4():
    """La page prescrivait « tout en parametres » -- trop absolu, Extern existe."""
    t = nu(plat(PAGE))
    assert "Extern" in t, "le mecanisme Extern doit etre documente"
    assert "aucune memoire" in t or "rien" in t, (
        "le point cle d'Extern : Diva n'alloue rien, la donnee pointe sur l'appelant")
    assert "module appelant" in t, "Extern pointe sur l'instance du module APPELANT"
    return "Public / Protected / Extern presentes ensemble"


@cas("5. La non-transitivite de `Module` est dite, avec son corollaire non greppable")
def cas5():
    t = plat(PAGE)
    assert "pas transitive" in t, "#300 : la declaration Module n'est pas transitive"
    assert "Erreur 99" in t, "le symptome rapporte"
    assert "greppable" in t, (
        "#226 : le module manquant peut etre un .dhop dont la source n'est pas livree -- "
        "la recherche textuelle ne le trouvera pas")
    return "regle, symptome et cas non greppable"


@cas("6. Les mesures citees par la page concordent avec le releve")
def cas6():
    """Une page qui derive des chiffres qui la fondent est pire qu'une page sans chiffres."""
    m = releve()["mesures_graphe"]
    t = plat(PAGE)
    pp = m["pp_tt"]
    # Graphe recharge le 2026-10-21 (schema mcp-1) : les comptes de routines viennent du releve du jour.
    neuf = pp["releve_2026_10_21"]
    chiffres = [
        ("programmes PP", "%d" % pp["programmes_pp"]),
        ("programmes TT", "%d" % pp["programmes_tt"]),
        ("appariement PP/TT", "%d" % pp["pp_avec_tt_de_meme_numero"]),
        ("routines PP protegees", "{:,}".format(neuf["routines_pp_protegees"]).replace(",", " ")),
        ("routines TT", "{:,}".format(neuf["routines_tt"]).replace(",", " ")),
        ("TT portant des hooks", "%d" % pp["tt_portant_des_hooks"]),
        ("hooks Av/Ap", "3305"),
        ("hooks quasi vides", "2195"),
    ]
    absents = [nom for nom, val in chiffres if val not in t]
    assert not absents, "chiffre(s) du releve absent(s) de la page : %s" % absents
    assert "%d parametres" % m["signature_protegee"]["releve_2026_10_21"]["parametres_piece_imprimer"] in t, (
        "la signature mesuree (parametres de Piece_Imprimer par HAS_PARAM) doit etre citee")
    return "%d mesures confrontees, plus la signature mesuree" % len(chiffres)


@cas("7. La nuance PP/TT est dite comme quasi-systematique, PAS comme absolue")
def cas7():
    """18 exceptions sur 410 : une regle presentee comme absolue serait fausse."""
    m = releve()["mesures_graphe"]["pp_tt"]
    assert m["programmes_pp"] - m["pp_avec_tt_de_meme_numero"] == m["pp_sans_tt"], m
    t = plat(PAGE)
    assert "pas** absolu" in t or "pas absolu" in t, (
        "la page doit dire que l'appariement n'est PAS absolu")
    assert "18 exceptions" in t, "le nombre d'exceptions doit etre donne"
    assert "Erreur 106" in t, "l'erreur reellement obtenue par le partenaire"
    return "%d/%d apparies, %d exceptions dites" % (
        m["pp_avec_tt_de_meme_numero"], m["programmes_pp"], m["pp_sans_tt"])


@cas("8. La signature d'une routine protegee : HAS_PARAM la donne, un appelant livre la recoupe")
def cas8():
    """#297 proposait `n.args`. Releve du 2026-08-28 : la propriete n'existait pas, et params etait
    vide partout. Graphe recharge (2026-10-21) : la signature est dans la relation HAS_PARAM, corps
    protege compris ; la propriete `params_raw` n'a que les noms."""
    m = releve()["mesures_graphe"]["signature_protegee"]
    assert m["params_renseignes"] == 0 and m["params_vides"] == m["routines_totales"], m
    n = m["releve_2026_10_21"]
    assert n["relation"] == "HAS_PARAM" and n["parametres_piece_imprimer"] > 0, n
    t = plat(PAGE)
    assert "Programme protégé, non livré." in t or "Programme prot" in t, (
        "dire ce que le graphe rend a la place du corps")
    assert "`HAS_PARAM`" in t, "nommer la relation qui porte la signature"
    assert "`params_raw`" in t, "nommer la propriete reellement presente, et ce qu'elle n'a pas"
    assert "`params` vaut `[]`" not in t, "l'ancien releve ne vaut plus pour le graphe courant"
    assert "appelant" in t, "recouper par un appelant livre"
    assert "mcp-query-pitfalls.md" in t, "renvoyer au skill qui porte la requete"
    return "HAS_PARAM (%d parametres) + appelant livre + renvoi" % n["parametres_piece_imprimer"]


@cas("9. La correction est propagee a `manipulating-dhsf-screens`, et elle renvoie ici")
def cas9():
    """Une correction qui laisse un autre skill enseigner l'ancienne regle est incomplete."""
    t = plat(PAGE_DHSF)
    assert "Private" in t, "la nuance masque -> Private doit y etre"
    assert "l'inverse" in t or "INVERSE" in t.upper(), (
        "l'asymetrie dictionnaire/masque est le point : les deux regles sont opposees")
    assert "overwrite-pattern.md" in t, "le renvoi vers la page de reference doit tenir"
    return "nuance presente et renvoi intact"


@cas("10. Le piege de signature est aussi documente cote `querying-diva-graph`")
def cas10():
    t = plat(PAGE_MCP)
    assert "[p:HAS_PARAM]->(v:Variable)" in t, "la requete de signature doit etre citee la ou elle se fait"
    assert "Aucune propriété ne dit « protégé »" in t and "body STARTS WITH 'Programme prot'" in t, (
        "le critere de protection est le contenu du corps, aucune propriete ne le dit")
    assert "[c:CALLS]" in t, "la requete de recoupement par un appelant livre doit y etre"
    assert "overwrite-pattern.md" in t, "renvoi croise vers la page de surcharge"
    return "requete HAS_PARAM, critere du corps, recoupement et renvoi"


@cas("11. Les surcharges multiples d'add-on (`AS alias`) sont documentees")
def cas11():
    t = plat(PAGE)
    assert "as addon" in t.lower(), "la forme Module ... AS alias doit etre montree"
    assert "add-on" in t.lower(), "dire a quoi ca sert"
    assert releve()["existe"]["overwrittenby"], "OverWrittenBy doit etre au releve"
    return "forme, usage et releve"


@cas("12. La surchargeabilite est presentee comme declaree par la base (opt-in)")
def cas12():
    t = plat(PAGE)
    assert "opt-in" in t.lower(), (
        "c'est le principe qui explique l'erreur 106 : rien n'est surchargeable par defaut")
    assert "recompiler les dictionnaires de surcharge" in t, (
        "avertissement de montee de version, issu de la doc")
    return "opt-in + avertissement de montee de version"


@cas("13. Les erreurs compilateur de la page sont toutes nommees COMME telles")
def cas13():
    """Chercher le numero nu ne vaut rien : trois chiffres se trouvent n'importe ou.

    Ce cas a d'abord teste `"106" in texte` -- et il ne discriminait pas, la page citant
    par ailleurs assez de nombres. On exige donc le numero **precede de son label**, ce
    qui est la seule forme utile a un lecteur qui vient d'obtenir le message.
    """
    texte = lire(PAGE)
    # Deux formes legitimes, et il fallait les distinguer : en PROSE (« Erreur 210 ») et en
    # COLONNE d'un tableau dont l'en-tete est « Erreur » (216, 82, 98, 142). Exiger la
    # forme prose pour toutes accusait la page a tort.
    trouves = {int(n) for n in re.findall(
        r"[Ee]rreur(?:\s+compilateur)?(?:\s+xwin7)?\s+#?(\d{2,3})", nu(plat(PAGE)))}
    col_erreur = None
    for ligne in texte.split("\n"):
        if not ligne.lstrip().startswith("|"):
            col_erreur = None if not ligne.strip() else col_erreur
            continue
        cellules = [c.strip() for c in ligne.strip().strip("|").split("|")]
        entetes = [c.strip("* ").lower() for c in cellules]
        if "erreur" in entetes:
            col_erreur = entetes.index("erreur")
            continue
        if col_erreur is not None and col_erreur < len(cellules):
            for n in re.findall(r"\b(\d{2,3})\b", cellules[col_erreur]):
                trouves.add(int(n))
    attendus = {210, 106, 216, 142, 99, 82, 98}
    manquantes = sorted(attendus - trouves)
    assert not manquantes, (
        "erreur(s) ni nommee(s) en prose ni portee(s) par une colonne « Erreur » : %s "
        "-- trouvees : %s" % (manquantes, sorted(trouves)))
    return "%d erreurs presentes (prose + colonnes)" % len(attendus)


@cas("15. L'asymetrie nomme ses deux supports, et desamorce la confusion `.dhsd`")
def cas15():
    """« Traitement de dictionnaire » est un piege de lecture.

    Un partenaire lit ces mots et pense a son travail quotidien sur un `.dhsd` -- declarer
    une table, un champ, un index. Ce n'est pas ca : la regle ne vise que les rares `.dhsd`
    portant un bloc `[diva]`. Sans l'avertissement, la page envoie le lecteur appliquer une
    regle de visibilite a des zones de declaration.
    """
    t = nu(plat(PAGE))
    assert "absente du code de base" in t or "absente de la base" in t, (
        "la condition est load-bearing : la regle ne vaut QUE pour une fonction absente "
        "de la base -- sans elle, on lit une interdiction generale de Public")
    assert "[diva] d'un .dhsf" in t, "nommer precisement le support masque"
    assert "[diva] dans un .dhsd" in t, "nommer precisement le support dictionnaire"
    assert "en voie d'abandon" in t, (
        "le cas dictionnaire est rare et en voie d'abandon : le taire donnerait aux deux "
        "moities un poids egal qu'elles n'ont pas")
    assert "managing-diva-dictionaries" in t and "rien a voir" in t, (
        "il faut ecarter explicitement le travail habituel sur un .dhsd")
    return "deux supports nommes, rarete dite, confusion ecartee"


@cas("16. Le piege de montee de version porte sa SORTIE, pas seulement le mur")
def cas16():
    """Documenter un mur sans sa sortie laisse le lecteur bloque."""
    t = nu(plat(PAGE))
    assert "Standard.ApresRead()" in t, (
        "la resolution documentee : retirer Private et chainer sur le standard")
    assert "plus de Private" in t, "montrer que le modificateur DISPARAIT"
    assert "pattern canonique" in t, (
        "boucler sur le pattern canonique de la page : la surcharge redevient ordinaire")
    return "resolution montree et rattachee au pattern canonique"


@cas("17. Les deux blocs d'un masque surcharge : vos `Module` dans [diva], rien dans [diva_base] (#225)")
def cas17():
    """Les deux blocs d'un masque surcharge sont nommes, avec ce qu'on fait dans chacun.

    `#225` rapportait en plus que les `Module` d'un bloc ne valent pas dans l'autre (une
    Erreur 99 dans `[diva]`) : constat de partenaire, non reproduit -- rien de non confirme
    ne s'ecrit. Restent la conduite et sa raison, qui ne dependent pas de ce constat.
    """
    t = nu(plat(PAGE))
    assert "se declarent dans [diva]" in t, "dire ou se declarent les Module de la surcharge"
    assert "jamais ajouter une" in t and "casse le diff de surcharge" in t, (
        "le contournement fautif -- depanner en declarant dans [diva_base] -- doit etre "
        "interdit AVEC sa raison")
    for retire in ("Leurs declarations Module sont independantes", "declare seulement dans [diva_base]",
                   "retour terrain", "non reproduit"):
        assert retire not in t, "constat de partenaire non reproduit revenu dans la page : %r" % retire
    return "les deux blocs nommes, la conduite et sa raison, sans constat rapporte"


@cas("18. La regle citee de converting-diva-lectures existe vraiment (#225)")
def cas18():
    """Une page qui cite une regle d'un autre skill doit tomber si la regle disparait."""
    t = nu(plat(PAGE))
    assert "converting-diva-lectures" in t and "reference/regles.md" in t, (
        "la page doit nommer le skill et la page de la regle")
    source = os.path.join(SKILLS, "converting-diva-lectures", "reference", "regles.md")
    assert os.path.isfile(source), "la source citee n'existe pas : %s" % source
    r = nu(plat(source))
    assert "ne modifie que le bloc [diva] et y restreint l'insertion des directives Module" in r, (
        "la corroboration citee a disparu de converting-diva-lectures : la page de "
        "surcharge ne peut plus s'en reclamer")
    assert "Il le verifie sur chaque masque produit" in r, (
        "la page affirme une verification que converting-diva-lectures ne declare plus")
    return "affirmation reliee a sa source, dans l'autre skill"


# Cas 19 a 22 : quatre phrases de la page que rien ne confrontait au standard livre. Chaque
# nouvelle phrase porte la mesure qui la fonde (pack X.13 ou documentation Divalto) ; le cas
# exige la mesure ET l'absence de l'ancienne affirmation.

@cas("19. L'exemple de redeclaration cite un fichier du standard qui existe")
def cas19():
    t = section(lire(PAGE), "## Visibilite des declarations dans une surcharge")
    assert t, "section absente"
    assert "gtuz021" not in lire(PAGE), (
        "gtuz021 n'existe pas au pack X.13 (0 fichier gtuz*) : il ne peut pas etre le "
        "« fichier standard » de l'exemple")
    assert "Fichier standard : gttz040_sql.dhsp" in t and 'OverWrittenBy "GTUZ040_sql.dhop"' in t, (
        "l'exemple doit citer un fichier reel et son OverWrittenBy tel qu'il est ecrit")
    assert "OverWrite 'GTTZ040_sql.dhop'" in t, "la surcharge doit viser le fichier standard cite"
    return "gttz040_sql.dhsp, OverWrittenBy lu tel quel"


@cas("20. Constantes : la redeclaration locale ne porte plus de raison non mesuree")
def cas20():
    t = section(lire(PAGE), "### Constantes")
    assert t, "section absente"
    assert not re.search(r"double\s+d[eé]finition", t, re.I), (
        "aucune mesure ne montre qu'un double Include d'une Const provoque une double "
        "definition, et la page dit elle-meme qu'une surcharge ne recoit pas les Include du "
        "module qu'elle surcharge")
    assert "gttcdav000.dhsp, inclus par GTTC000.dhsp" in t, (
        "C_PICOD_BL est declaree dans gttcdav000.dhsp, que GTTC000.dhsp inclut")
    return "plus de double definition affirmee ; source de la constante exacte"


@cas("21. Fonctions partagees dhsp + dhsf : ce que livre le standard, pas une incertitude")
def cas21():
    t = nu(" ".join(section(lire(PAGE), "### Fonctions partagees").split()))
    assert t, "section absente"
    assert "incertain" not in t and "reference circulaire" not in t, (
        "le standard X.13 livre cette forme : la page ne peut plus la dire incertaine")
    assert ("77 masques declarent" in t and "dont 71 masques de zoom" in t
            and "55 y appellent" in t and "dont 53 masques de zoom" in t
            and 'ccez203_sql.dhsf declare Module "cctz203_sql.dhop"' in t), (
        "la forme « le masque declare le module » doit porter sa mesure et son exemple")
    assert "gttmzprjap" in t and "Module \"gttmzprjap.dhop\"" in t, (
        "la forme « module tiers » doit porter son exemple du standard")
    assert "Norme :" not in t, "le standard emploie les deux formes : aucune n'est la norme"
    return "deux formes, chacune avec sa mesure"


@cas("22. Surcharge RecordSql : l'attribut est sur <DictionarySql>, jamais sur <RecordSql>")
def cas22():
    page = lire(PAGE)
    assert not re.search(r"<RecordSql\b[^>\n]*overwrittenby", page, re.I), (
        "0 balise <RecordSql ...> du pack porte overwrittenby ; les 267 .dhsq le portent "
        "sur <DictionarySql>")
    t = section(page, "## Surcharge RecordSql")
    assert '<DictionarySql DefaultDictionary=\'GTFDD.DHSD\' DataBase=DAV overwrittenby="gtrsartu.dhoq"' in t, (
        "l'exemple doit etre la premiere ligne reelle de gtrsart.dhsq")
    assert "« OverWrite - OverWrittenBy »" in t, "la page de la documentation doit etre citee"
    return "premiere ligne de gtrsart.dhsq, page de la documentation citee"


@cas("23. Surcharge RecordSql : ajouter, mais aussi modifier ce que la documentation autorise")
def cas23():
    """La page disait « toute redeclaration du standard est interdite ». La page « Surcharge d'un
    RecordSql » de la documentation Divalto autorise aussi a remplacer un critere public, a changer un
    libelle, a reprendre une jointure."""
    t = nu(" ".join(section(lire(PAGE), "## Surcharge RecordSql").split()))
    assert t, "section absente"
    assert not re.search(r"toute\s+redeclaration\s+du\s+standard\s+est\s+interdite", t, re.I), (
        "la documentation autorise des reprises du standard : l'interdiction totale est fausse")
    for attendu in ("« Surcharge d'un RecordSql »", "« Tout ce qui n'est pas expressément autorisé est interdit »",
                    "remplacer integralement un critere de selection declare public",
                    "le mot cle Standard y reprend la condition d'origine",
                    "changer le libelle d'un critere de selection ou de tri",
                    "reprendre une jointure existante", "sans changer sa condition"):
        assert attendu in t, "absent de la section : %s" % attendu
    return "ajouts et modifications autorises, page citee"


@cas("14. Tous les liens de la page resolvent")
def cas14():
    base = os.path.dirname(PAGE)
    casses = []
    for cible in re.findall(r"\]\(([^)#]+\.md)\)", lire(PAGE)):
        if not os.path.isfile(os.path.normpath(os.path.join(base, cible))):
            casses.append(cible)
    assert not casses, "lien(s) casse(s) : %s" % casses
    return "liens verifies"


# --------------------------------------------------------------------------

def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            note = fn()
            print("  OK   %s" % titre)
            if note:
                print("         -> %s" % note)
        except AssertionError as e:
            echecs.append(titre)
            print("  ECHEC %s" % titre)
            print("         %s" % str(e)[:400])
        except Exception as e:
            echecs.append(titre)
            print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:300]))
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        for t in echecs:
            print("  - " + t)
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
