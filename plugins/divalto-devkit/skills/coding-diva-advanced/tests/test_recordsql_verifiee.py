#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests de coherence de la page RecordSql.

RETEX #162 #163 #232 #271 #298 #317 #325 #600.

Meme principe que les deux suites precedentes : l'orchestrateur LLM interroge le graphe et
consigne, la suite verifie **hors ligne** que la page et le releve concordent.

Ce que les cas gardent :

- La section `Collate` etait **fausse sur trois points** parce qu'elle avait ete ecrite de
  memoire. Le cas 2 exige la signature exacte, le cas 3 le mecanisme reel (un moteur de
  ruptures, pas une boucle ou l'on ecrit son traitement), et le cas 4 la consigne de **ne
  pas l'etendre de memoire**.
- La page **enseignait un anti-pattern** : `AddCondition(nom, 'sql_brut')`. Le cas 6 le
  garde ferme.
- L'inversion des conventions de retour est **masquee par le corpus** : le cas 7 exige que
  la page le dise avec ses chiffres.
- Une regle de lint a ete **mesuree puis ecartee** (81 faux positifs sur le standard) : le
  cas 10 verifie que la mesure et le verdict restent ecrits, pour qu'on ne la reintroduise
  pas sans relire.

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
from _communs import lire, nu, plat  # noqa: E402  (helpers partages, cf. _communs.py)
SKILL = os.path.abspath(os.path.join(HERE, ".."))
SKILLS = os.path.abspath(os.path.join(SKILL, ".."))
PAGE = os.path.join(SKILL, "reference", "recordsql-advanced.md")
RELEVE = os.path.join(SKILL, "reference", "keywords-verifies.json")
PAGE_CI = os.path.join(SKILLS, "linting-diva-code", "reference", "rules-ci.md")
LINTER = os.path.join(SKILLS, "linting-diva-code", "scripts", "lint_diva.py")

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def releve():
    return json.loads(lire(RELEVE))


# --------------------------------------------------------------------------

@cas("1. Les 5 fonctions Collate sont au releve, verifiees en direct")
def cas1():
    e = releve()["existe"]
    fns = ("collateopen", "collateaddrecordsql", "collatenext", "collateclose",
           "collateprogressbar")
    manquantes = [f for f in fns if f not in e]
    assert not manquantes, "absente(s) du releve : %s" % manquantes
    indirectes = [f for f in fns if e[f]["confiance"] != "direct"]
    assert not indirectes, ("l'API Collate est le defaut de #317 : elle doit etre "
                            "verifiee en DIRECT, pas citee -- %s" % indirectes)
    return "5 fonctions, toutes en preuve directe"


@cas("2. La signature de `CollateAddRecordSQL` est complete et ordonnee")
def cas2():
    t = nu(plat(PAGE))
    for p in ("idCollate", "Name", "ProcBegin", "ProcEnd", "ProcDetail", "FuncKey",
              "ModuleName"):
        assert p in t, "parametre %s absent de la page" % p
    assert "ModuleName]" in t or "[, ModuleName" in t, (
        "l'optionalite de ModuleName doit etre visible -- c'est ce que le manuel rend mal")
    assert "sous forme de chaine" in t, (
        "Name est le NOM du RecordSql en chaine : c'est le piege principal de #317")
    return "7 parametres, optionalite et nature de Name dites"


@cas("3. La page dit ce que `Collate` EST : un moteur de ruptures")
def cas3():
    """L'ancienne version decrivait une boucle de fusion. Le code n'aurait rien fait."""
    t = nu(plat(PAGE))
    assert "moteur de ruptures" in t, (
        "sans ca, un lecteur ecrit une boucle et se demande pourquoi rien ne se passe")
    for mot in ("ProcBegin", "ProcDetail", "callbacks"):
        assert mot in t, "%s absent : le travail se fait dans les procedures" % mot
    assert "H_EOF" in t, "la sentinelle nommee de CollateNext"
    assert "heterogenes" in t and "meme" in t, (
        "la seule obligation entre RecordSql : le meme critere de tri")
    assert "AVANT d'ajouter" in t or "AVANT l'appel" in t, (
        "CollateAddRecordSQL execute le ReaderSelect : tri et filtrage AVANT")
    return "mecanisme, callbacks, H_EOF, regle de tri, ordre des operations"


@cas("4. La section Collate porte sa provenance et l'interdiction de l'etendre de memoire")
def cas4():
    """C'est la reponse de fond a #317 : le defaut venait de la paraphrase."""
    t = nu(plat(PAGE))
    assert "ne recopie pas le manuel" in t, (
        "dire que la section ne duplique pas le manuel")
    assert "Ne PAS l'etendre de memoire" in t or "ne PAS l'etendre de memoire" in t, (
        "l'interdiction explicite : c'est la paraphrase de memoire qui a produit le defaut")
    assert "Ycollate.dhop" in t, "le module porteur"
    assert "get_native_keyword_doc" in t, "le moyen de re-verifier"
    return "provenance, module, moyen de re-verification"


@cas("5. `Where.<X>` est presente comme un `Case`, genere ou declare")
def cas5():
    t = nu(plat(PAGE))
    assert "toujours un Case" in t, (
        "unifier les deux formes : il n'y a pas deux API, c'est la meme")
    assert "declarez dans un .dhsq" in t or "vous declarez" in t, (
        "la voie normale pour un critere maison")
    return "les deux formes unifiees"


@cas("6. L'anti-pattern SQL brut est nomme et ferme")
def cas6():
    """La page le presentait comme un usage normal."""
    t = nu(plat(PAGE))
    assert "A NE PAS FAIRE" in t, "le contre-exemple doit etre marque comme tel"
    assert "Ne PAS injecter de SQL brut" in t, "titre explicite"
    assert "OverWrite=" in t, (
        "la voie de remplacement : declarer un Case dans une surcharge .dhsq")
    # Et la table des fonctions ne doit plus vendre AddCondition comme du SQL brut
    for ligne in lire(PAGE).split("\n"):
        if ligne.lstrip().startswith("|") and "AddCondition(nom" in ligne:
            assert "brute" not in ligne.lower() and "sql" not in ligne.lower(), (
                "la ligne de tableau vend encore AddCondition comme du SQL brut : %s" % ligne)
    return "contre-exemple, titre, voie de remplacement, tableau nettoye"


@cas("7. Le contrat de la condition dit les DEUX facons de perdre le filtre")
def cas7():
    t = nu(plat(PAGE))
    assert "n'entre dans le WHERE que par AddCondition" in t, (
        "le contrat en une phrase")
    assert "incomplet" in t and "quasi non filtree" in t, (
        "les deux oublis n'ont pas la meme consequence : un filtre incomplet, ou aucun filtre")
    assert "aucune erreur" in t.lower(), (
        "le point qui rend le piege couteux : rien ne le signale")
    return "contrat + les deux modes de perte + le silence"


@cas("8. Les trois conventions de retour sont dites, avec leurs mesures")
def cas8():
    m = releve()["mesures_graphe"]["conventions_de_retour"]
    t = nu(plat(PAGE))
    assert m["instance_select_teste_egal_zero"] == 0, m
    # Chaque mesure se cherche dans SA ligne du tableau : un chiffre seul (« 7 ») figure dans
    # toute page qui cite des nombres, et l'assertion ne pouvait pas echouer.
    for ligne in ("| ReaderNext_<Name> (wrapper) | 642 | 628 (98 %) |",
                  "| Select_<Name> (wrapper) | 3 181 |",
                  "| <inst>.Select() (methode) | 7 | 0 |"):
        assert ligne in t, "mesure absente de la page : %s" % ligne
    assert "non-zero" in t, "la convention des methodes d'instance"
    assert "<> 0" in t, "la forme correcte du test"
    # Les usages de .Select() ont ete lus : la plupart en commentaire, et un vivant compare a
    # une constante LOCALE. Recommander SQL_RESULTOK par mimetisme donnerait Erreur 99.
    assert "SQL_RESULTOK" in t, "la forme rencontree dans le standard doit etre nommee"
    assert "n'est PAS une constante generale" in t, (
        "l'avertissement est le point utile : la constante n'est declaree que dans un "
        "seul source livre, en portee root")
    assert "test de verite nu" in t, "la forme portable"
    return "3 familles, mesures citees, piege SQL_RESULTOK ferme"


@cas("9. Le socle d'audit de Update() : rien de non confirme ne s'ecrit, la mesure du standard reste")
def cas9():
    """#271 laissait une question ouverte (Update() entretient-il UserMo / UserMoDh ?), ecrite
    « NON VERIFIE » avec une consigne provisoire : une option etiquetee non confirmee, qui ne
    s'ecrit plus. Reste ce qui est mesure : les deux formes de la fonction generee."""
    nv = releve()["non_verifie"]
    assert "socle_audit_de_la_methode_update" not in nv, "la question non verifiee est revenue au releve"
    t = nu(plat(PAGE))
    assert "NON VERIFIE -- socle d'audit" not in t and "preferer la fonction generee" not in t, (
        "l'option etiquetee non verifiee est revenue dans la page")
    assert "128 appels chacune" in t and "Update_<Entite>(inst, majce)" in t, (
        "la mesure du standard -- les deux formes de la fonction generee -- doit rester")
    return "question retiree, mesure gardee"


@cas("10. L'angle mort de CI03 est documente, avec la mesure qui ecarte la regle")
def cas10():
    m = releve()["mesures_graphe"]["angle_mort_ci03"]
    assert m["candidats_restants"] == 81, m
    doc = nu(plat(PAGE_CI))
    assert "ANGLE MORT" in doc, "l'angle mort doit etre nomme dans la fiche de la regle"
    for val in ("3 456", "223", "142", "81"):
        assert val in doc, "mesure %s absente de la fiche CI03" % val
    assert "par adresse" in doc, (
        "la raison des faux positifs : l'accumulateur est souvent un &parametre")
    assert "silence de CI03" in doc, (
        "dire explicitement qu'un CI03 muet ne valide pas le filtre")
    code = lire(LINTER)
    assert "ANGLE MORT ASSUME" in code, (
        "le code doit porter l'avertissement : sinon un futur lecteur 'corrige' la regle "
        "sans relire la mesure")
    return "fiche + code, 4 mesures, cause des faux positifs"


@cas("11. La surcharge du critere de zoom : deux cas, confrontes a du code reel")
def cas11():
    t = nu(plat(PAGE))
    # Confronte a une surcharge de PRODUCTION le 2026-08-28 : la page presentait le
    # masquage comme LA technique, alors que le cas courant est purement ADDITIF.
    assert "Deux cas" in t, (
        "il y a deux cas -- ajouter (courant) et supprimer (rare) : les confondre a produit "
        "une page qui compliquait le cas simple")
    assert "le simple est le plus frequent" in t, "dire lequel est courant"
    assert "aucune ruse" in t, "le cas additif ne demande pas de masquage"
    assert "Standard.Construire_Condition_Selection(nom, premier)" in t, (
        "le standard est appele EN PREMIER dans la forme observee")
    assert "nom de condition distinct" in t or "Nom de condition distinct" in t, (
        "AddCondition est indexe par nom : reutiliser le nom standard l'ecrase")
    assert "Ajouter_Condition(" in t, (
        "la variante d'accumulation employee par la production doit etre citee")
    assert "119" in t and "3 456" in t, (
        "dire laquelle domine : 119 routines pour le helper contre 3456 -- sinon on croit "
        "avoir trouve l'idiome principal")
    # Le filtrage sur `nom` etait une precaution « non observee en production, a votre
    # appreciation » : une option etiquetee non confirmee, qui ne s'ecrit plus.
    assert "non observee en production" not in t and "a votre appreciation" not in t, (
        "la precaution non confirmee sur `nom` est revenue dans la page")
    return "deux cas distingues, ordre observe, helper chiffre, sans option non confirmee"


@cas("15. #162 : la forme du standard est mesuree, la technique est dite DERIVEE")
def cas15():
    """Distinguer ce qui est mesure de ce qui est deduit.

    L'ossature du standard est mesuree sur 1125 occurrences. Le squelette de surcharge, lui,
    n'a PAS ete compile -- et il n'y a aucun module de surcharge dans le standard, donc rien
    a lire. Presenter les deux au meme niveau serait une sur-affirmation.
    """
    m = releve()["mesures_graphe"]["construire_condition_selection"]
    assert m["occurrences"] == 1125 and m["protegees"] == 2, m
    t = nu(plat(PAGE))
    for val in ("1 125", "1 051", "1 064", "1 071"):
        assert val in t, "mesure %s absente de la page" % val
    assert "non extrapole" in t or "n'est donc pas extrapole" in t, (
        "dire que l'ossature n'est pas tiree d'un seul exemple")
    # Le statut a EVOLUE : la forme du cas 1 a ete confrontee a une surcharge de production
    # (donc plus « deduite »), mais elle n'est toujours pas compilee par nous -- et le cas 2
    # reste, lui, une deduction. Les trois niveaux doivent rester distincts.
    assert "observee dans une surcharge de production" in t, (
        "le cas 1 n'est plus une deduction : le dire")
    assert "pas ete compilee par nous" in t, (
        "observee n'est pas compilee : la limite subsiste")
    assert "reste, lui, deduit" in t or "reste, lui, **deduit**" in t, (
        "le cas 2 (suppression) n'a PAS ete observe : ne pas lui preter le meme statut")
    assert "aucun module de surcharge dans le standard" in t, (
        "dire POURQUOI on ne peut pas recouper une seconde fois")
    assert "limite_de_verification" in json.dumps(m, ensure_ascii=False), (
        "la limite doit etre consignee au releve, pas seulement dans la page")
    return "1125 occurrences mesurees, technique marquee derivee"


@cas("12. `Erreur 27` : la cause et l'endroit ou regarder")
def cas12():
    t = nu(plat(PAGE))
    assert "Erreur 27" in t, "le message reellement obtenu"
    assert "jointures" in t or "joint" in t, "la cause : les jointures internes du RecordSql"
    assert "n'en porte qu'une partie" in t and "fait foi" in t, (
        "dire que le graphe ne porte qu'une PARTIE de cette structure (graphe recharge le 2026-10-21 : "
        "SELECTS_FROM, LEFT_JOINS, SELECTS_FIELD) et que le .dhsq fait foi -- sinon on cherche au mauvais endroit")
    assert ".dhsq" in t, "l'endroit ou regarder"
    return "message, cause, limite du graphe, source a lire"


@cas("13. La page ne renvoie plus vers une reference « interne »")
def cas13():
    """Un partenaire n'a pas acces a une reference interne : le renvoi etait mort."""
    t = lire(PAGE)
    assert "(interne)" not in t, (
        "renvoi vers une reference inaccessible a un partenaire")
    assert "syntaxe-de-base.md" in t, "le renvoi utile, vers la page de syntaxe"
    return "renvoi mort remplace"


@cas("14. Tous les liens de la page resolvent")
def cas14():
    base = os.path.dirname(PAGE)
    casses = [c for c in re.findall(r"\]\(([^)#]+\.md)\)", lire(PAGE))
              if not os.path.isfile(os.path.normpath(os.path.join(base, c)))]
    assert not casses, "lien(s) casse(s) : %s" % casses
    return "liens verifies"


@cas("16. #600 : piloter un zoom standard -- le filtre est construit des l'entree, la surcharge le remet")
def cas16():
    brut = lire(PAGE)
    i = brut.find("### Piloter un zoom standard")
    assert i >= 0, "la section qui dit le piege du zoom pilote est absente"
    section = brut[i:brut.find("\n## ", i)]
    t = nu(" ".join(re.sub(r"(?m)^\s*>\s?", "", section).split()))      # citations repliees
    assert "construit le filtre des l'entree" in t and "n'entre pas dans le premier affichage" in t, (
        "le piege : le standard construit le filtre dans ZoomDebut, un critere pose apres "
        "Standard.ZoomDebut() manque le premier affichage")
    assert "remet parfois des criteres a zero" in t, (
        "poser AVANT l'appel standard ne suffit pas toujours : le standard en efface certains")
    code = section[section.find("```diva"):section.find("```", section.find("```diva") + 7)]
    ordre = [code.find("Standard.ZoomDebut()"), code.find("<RecordSel>.<MonChamp> ="),
             code.find("Construire_Condition_Selection(")]
    assert -1 not in ordre and ordre == sorted(ordre), (
        "la solution remet le filtre en specifique : l'appel standard, PUIS le critere, PUIS la "
        "reconstruction du filtre -- %s" % ordre)
    assert "pas ete constate par nous" in t and "pas ete compile" in t, (
        "le piege est lu dans le source, pas vu a l'ecran ; l'exemple n'est pas compile : le dire")
    assert "celle du zoom" in t and "Construire_ConditionSelection" in t, (
        "la procedure qui construit le filtre est propre a chaque zoom : 19 l'ecrivent autrement")
    assert "enregistrement d'echange du domaine" in t and "A5XZ" in t, (
        "le contexte de pilotage arrive aussi par l'enregistrement d'echange du domaine (G3XZ, A5XZ...)")
    assert "ZOOM_SQL_CONDITION_PILOTEE" in t and "egalite stricte la ou la clause normale filtre en Like" in t, (
        "le pilotage ferme a sa clause a part, en egalite stricte -- la clause normale, elle, en Like")
    assert "declarations communes des zooms de son domaine" in t and "GTTCZ00.dhsp" in t and "A5TCZ000.dhsp" in t, (
        "les declarations communes dependent du domaine : un fichier par domaine, pas GTTCZ00 seul")
    assert "surcharge reelle" in t and "pose par le standard lui-meme" in t, (
        "la provenance dit ce que la surcharge observee fait -- et ce qu'elle ne fait pas (poser le critere)")
    return "piege, remise a zero, ordre de la solution, procedure du zoom, clause pilotee, provenance"


@cas("17. #600 : la page XmeSetAttribut signale l'ordre du filtre et renvoie a la solution")
def cas17():
    page = os.path.join(SKILLS, "manipulating-dhsf-screens", "reference", "xmesetattribut-dynamique.md")
    t = nu(plat(page))
    assert "Ordre du filtre" in t and "avant de construire son filtre" in t, (
        "son exemple pose un critere apres Standard.ZoomDebut() : la page doit dire l'ordre")
    lien = re.search(r"\]\(([^)]*recordsql-advanced\.md)\)", lire(page))
    assert lien and os.path.isfile(os.path.normpath(os.path.join(os.path.dirname(page), lien.group(1)))), (
        "le renvoi vers la solution doit se resoudre")
    return "ordre dit, renvoi resolu"


# --------------------------------------------------------------------------

@cas("18. #789 : ListModify remplace l'element courant, sans exiger ListMode ; sans ListMode, pas de retri ; "
     "-1 silencieux")
def cas18():
    """Un partenaire a cru `ListMode` necessaire a `ListModify`, parce que l'ordre d'impression ne changeait
    pas apres la modification (#789). La page Divalto « ListModify » dit l'inverse : la fonction change
    l'element courant, et ne le replace selon l'ordre de tri que si la liste est en tri automatique."""
    t = " ".join(re.sub(r"\*\*|`", "", lire(PAGE)).split())
    for attendu in ("ListModify(id, article) remplace l'element courant -- ListMode n'est pas une precondition",
                    "celui que ListNext, ListCurrent, ListSeek ou ListFind vient de delivrer",
                    "sans ListMode, la liste n'est pas retriee",
                    "Un ordre (d'impression, de traitement) inchange ne prouve donc pas que la modification a echoue",
                    "ListSort(id, adrFct)", "ListModify rend -1 (ticket invalide ou courant errone)",
                    "tester ce retour", "(#789)"):
        assert attendu in t, "absent de la page : %s" % attendu
    return "courant, pas de retri sans ListMode, retour -1"


@cas("19. #575 : deux formes de declaration d'une instance RecordSql ; la macro Declaration_<Nom> est un Define, "
     "pas une forme reservee au zoom")
def cas19():
    """La macro `Declaration_<Nom>` n'est pas reservee au zoom (#575) : c'est un `Define`, il n'existe que la
    ou il est ecrit ou inclus, et le standard l'emploie hors zoom. Le message de compilation obtenu par le
    partenaire n'a pas ete reproduit : il ne s'ecrit pas."""
    t = " ".join(re.sub(r"\*\*|`", "", lire(PAGE)).split())
    i = t.find("## Declarer une instance RecordSql")
    assert i >= 0, "section « Declarer une instance RecordSql » absente"
    s = t[i: t.find("## Acces fluent", i)]
    for attendu in ("Public RecordSql 'zzrsvue.dhoq' ZzVue ZzVue_loc", "Public Declaration_ZzVue ZzVue_loc",
                    "La forme directe se compile dans n'importe quel source",
                    "Define Declaration_Article = RecordSql 'gtrsart.dhoq' Article",
                    "La macro n'est donc pas reservee au zoom", "Le piege (#575)", "qui ne voit pas le Define",
                    "Erreur fatale 9", "(#551)", "ecrire la forme directe"):
        assert attendu in s, "absent de la section : %s" % attendu
    for retire in ("Erreur 82", "y a donne", "Cause probable"):
        assert retire not in s, "message rapporte non reproduit revenu dans la section : %r" % retire
    return "deux formes, origine du Define, sans Erreur 82 rapportee, renvoi Erreur fatale 9"


@cas("20. #578 : mettre a jour par RecordSql -- UpdateWhere dans la table des methodes, les deux formes du standard")
def cas20():
    """`UpdateWhere` manquait a la table des methodes, et la page ne disait pas comment mettre a jour une
    ligne (#578). Regle : on n'ecrit que ce qui vient du standard -- les deux formes
    mesurees, lire puis `Update`, et `UpdateWhere`."""
    t = " ".join(re.sub(r"\*\*|`", "", lire(PAGE)).split())
    for attendu in ("| UpdateWhere() | Met a jour toutes les lignes correspondant a la condition, sans lecture prealable.",
                    "### Mettre a jour -- la ligne lue, ou les lignes d'une condition",
                    "lire la ligne puis Update (236 appels)", "UpdateWhere, qui met a jour les lignes d'une "
                    "condition sans les lire (32 appels)",
                    "if Res_mCodeTrait_Lock(codetrait.Dos, codetrait.Applic, codetrait.CodeTraitCod) = 0",
                    "St = Select_CodeTrait(CodeTrait_loc)", "Update_CodeTrait(CodeTrait_loc, false)",
                    "Res_mCodeTrait_UnLock(codetrait.Dos, codetrait.Applic, codetrait.CodeTraitCod)",
                    "reservation comprise (a5tz800_sql.dhsp"):
        assert attendu in t, "absent de la page : %s" % attendu
    return "methode, deux formes, mesure"


@cas("21. #579 : InitForUpdateWhere avant UpdateWhere, les champs assignes apres ; le Where avant ou apres ; "
     "R15 ; sans l'erreur d'execution rapportee, non reproduite")
def cas21():
    """La sequence de `UpdateWhere` (documentation, et les 32 appels du standard) ; le partenaire croyait aussi
    l'ordre du `Where` impose (#579). L'erreur d'execution qu'il a obtenue n'a pas ete reproduite : elle ne
    s'ecrit pas."""
    t = " ".join(re.sub(r"\*\*|`", "", lire(PAGE)).split())
    for attendu in ("La sequence de UpdateWhere : InitForUpdateWhere() → assigner les champs a mettre a jour → UpdateWhere",
                    "« initialise un RecordSql à $0 »", "une assignation faite avant elle est perdue (#579)",
                    "Le Where se pose avant ou apres l'init", "29 fois, apres 2 fois", "(regle R15)",
                    "le 32e (gttmchkbexent.dhsp) ne pose pas de Where dans la routine",
                    "Devis.InitForUpdateWhere() Devis.Geographie_ID = GeographieId Devis.UpdateWhere()"):
        assert attendu in t, "absent de la page : %s" % attendu
    for retire in ("0x3049", "n'a pas ete appelee"):
        assert retire not in t, "erreur rapportee non reproduite revenue dans la page : %r" % retire
    return "sequence, doc, mesure, renvoi au linter, sans l'erreur rapportee"


@cas("22. Defauts anciens : Update() ne pretend pas detecter les champs modifies ; InitForUpdateWhere prefixee par "
     "domaine ; hors de la table Paging")
def cas22():
    t = " ".join(re.sub(r"\*\*|`", "", lire(PAGE)).split())
    assert "| Update() | Met a jour la ligne lue par Select(). | 1=OK |" in t, "ligne Update() de la table"
    assert "GT_InitForUpdateWhere(RS), PV_InitForUpdateWhere(RS) au standard" in t, "le nom de la fonction d'init"
    paging = re.search(r"## Paging -- lecture paginee(.*?)\n---", lire(PAGE), re.S)
    assert paging, "section Paging absente"
    lignes = [l for l in paging.group(1).splitlines() if l.startswith("| `")]
    assert len(lignes) == 3 and all("Paging" in l or "ReaderHasRows" in l for l in lignes), (
        "la table Paging ne porte que ses trois fonctions : %s" % lignes)
    return "trois lignes corrigees"


@cas("23. #635 : ce que filtre Where.PK se lit dans le Case du RecordSql, pas dans le nom de la fonction ni de "
     "son parametre")
def cas23():
    """Le nom d'une fonction d'acces ne dit pas la colonne testee : suivre la chaine jusqu'au `Case` (#635). Le
    symptome vecu par le partenaire n'a pas ete reproduit : il ne s'ecrit pas."""
    t = " ".join(re.sub(r"\*\*|`", "", lire(PAGE)).split())
    for attendu in ("Ce que filtre Where.PK se lit dans le .dhsq, pas dans un nom.",
                    "Where.<Case>(valeur) applique la condition ecrite sous Case <Case> dans le <Where> du RecordSql",
                    "Exists_<T> -> SeekAndLoad_<T> -> Seek_<vue> -> Where.PK -> Case PK",
                    "et lire la colonne comparee (#635)",
                    "Case PK(Int NumeroSerie) ZZSERIE.Compteur = NumeroSerie"):
        assert attendu in t, "absent de la page : %s" % attendu
    for retire in ("le doublon passait en modification", "ne pouvait jamais repondre", "Vecu (issue #635)"):
        assert retire not in t, "vecu non reproduit revenu dans la page : %r" % retire
    return "chaine jusqu'au Case, exemple, sans le vecu"


@cas("24. #750 (defaut ancien) : GetAdressFunction rend l'adresse dans son 3e parametre ; ListMode recoit "
     "cette adresse")
def cas24():
    """La page ecrivait `ListMode(id, 0, GetAdressFunction("MaFonction"))` : un seul argument, et le retour (un
    code d'erreur) passe comme adresse (#750)."""
    brut = lire(PAGE)
    assert 'GetAdressFunction("MaFonction")' not in brut, "la forme a un argument est encore ecrite"
    assert re.search(r"GetAdressFunction\(' ', \"MaFonction\", adrFct\)\s*\n\s*ListMode\(id, 0, adrFct\)", brut), \
        "la forme du standard (adresse dans le 3e parametre, puis ListMode) est absente"
    t = " ".join(re.sub(r"\*\*|`", "", brut).split())
    for attendu in ("GetAdressFunction(module, fonction, adresse) rend l'adresse dans son 3e parametre",
                    "son retour est un code, 0 = pas d'erreur", "gttm000.dhsp, EuroList_Create"):
        assert attendu in t, "absent de la page : %s" % attendu
    return "trois arguments, l'adresse passee a ListMode"


@cas("25. RecordSqlPtr : la forme du standard, et les allocations que le standard n'appelle pas donnees "
     "par leur signature documentee")
def cas25():
    """La page montrait `PtrRecordSqlNew("gtrsart.dhoq", "article", ptart)` (0 appel dans les sources du
    pack X.13 : arguments confrontes a rien) et `DuplicateInstance(existingRS, newRS)`, qu'aucune source
    n'appelle et que la page « DuplicateInstance » ecrit en methode a un parametre."""
    brut = lire(PAGE)
    m = re.search(r"^## RecordSqlPtr.*?(?=^## )", brut, re.S | re.M)
    assert m, "section RecordSqlPtr absente"
    s = m.group(0)
    assert not re.search(r"PtrRecordSqlNew\s*\(\s*[\"']", s), "un appel de PtrRecordSqlNew a valeurs inventees"
    assert not re.search(r"(?<![.\w])DuplicateInstance\s*\(\s*\w+\s*,", s), (
        "DuplicateInstance est une methode a un parametre (page « DuplicateInstance »)")
    t = " ".join(re.sub(r"\*\*|`", "", s).split())
    for attendu in ("PtrRecordSql(RSNom, InstanceRS)", "186 fois hors commentaire, dans 89 .dhsp",
                    "nom du RecordSql en premier et le pointeur en second",
                    "PtrRecordSqlNew (NomDictionnaire, NomRecordSql, PtrRecord)",
                    "RecordSql.DuplicateInstance (PtrRecord)", "n'appellent pas"):
        assert attendu in t, "absent de la section : %s" % attendu
    return "PtrRecordSql mesure ; PtrRecordSqlNew et DuplicateInstance par leur signature"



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
