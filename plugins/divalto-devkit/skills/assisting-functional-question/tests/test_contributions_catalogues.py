#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Les catalogues de connaissance : ce qu'ils disent desormais, et comment on y contribue.

  * #737, #756, #790, #791, #794, #895, #1022, #1041 -- le lexique, le catalogue de patterns et les
    exemples de reference demandaient au collaborateur de les enrichir sur place, alors que le
    plugin installe est en lecture seule ; personne n'attribuait les numeros (trois propositions
    « P11 ») ; les propositions etaient datees de leur version (5 affirmations fausses sur un diff,
    3 sur 3 sur une autre) ;
  * le savoir que ces issues apportaient : referencement (P18), option dossier ajoutee par une
    version (P19), mode de lecture introduit par une version (P20), menu grise ou sans effet (P7),
    repli `[diva_base]` de P12, ecotaxe, unites, menu, pool de connexions, noms remplaces.

Regles gardees ici : une proposition passe par une entree RETEX (categorie
SUGGESTION), sans numero -- Divalto numerote a l'integration ; un correctif redige est une
proposition, relue et reverifiee ; un ancien nom se cherche dans une table de correspondance, sans
phrase relative a une version ; une option ajoutee par une version renvoie aux notes de version,
sans prescrire de l'activer ; pas de surcharge du mode de lecture ; l'ecotaxe a un seul sens ; un
choix present sur un ecran du standard n'est jamais « non implemente » ; rien de ce qui n'est pas
livre aux partenaires.

Et trois choix de mise en oeuvre : les pages qui renvoyaient a une categorie RETEX inexistante
(« SUGGESTION-DOC ») nomment SUGGESTION ; P12 est aligne sur la ligne de lexique du pool de
connexions (ReaderSelect, fermeture en fin de lecture) ; trois scenarios d'evaluation portent les
comportements que les tests de texte ne voient pas.

Defauts anciens du traducteur, gardes ici : deux lignes de meme libelle se masquaient ; un
libelle se trouvait en sous-chaine (« taxe » dans « syntaxe », « unite » dans « opportunite ») ;
singulier et pluriel ne se rencontraient que dans un sens ; deux mots outils (« plus », « dans »)
suffisaient a router.

Un cas confronte la table des noms remplaces au pack quand `DIVA_PACK_SOURCES` le designe : l'ancien nom
n'y a plus de ligne active, le remplacant y est defini ; sans elle, il n'est pas joue et la sortie le dit.

Lancer :
    py assisting-functional-question/tests/test_contributions_catalogues.py
"""
import importlib.util
import io
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SKILL_MD = os.path.join(SKILL, "SKILL.md")
PATTERNS = os.path.join(SKILL, "reference", "patterns-causes.md")
LEXIQUE = os.path.join(SKILL, "reference", "lexique-metier-technique.md")
FAISABILITE = os.path.join(SKILL, "reference", "golden-example-faisabilite.md")
TRADUCTEUR = os.path.join(SKILL, "scripts", "translate_keywords.py")
NOTES_DE_VERSION = "https://divalto.atlassian.net/wiki/spaces/VP/pages/10534912055/"
PACK = os.environ.get("DIVA_PACK_SOURCES", "")
CAS = []
NON_JOUES = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(chemin):
    return io.open(chemin, encoding="utf-8").read()


def plat(t):
    return " ".join(re.sub(r"[*`]", "", re.sub(r"\n[ \t]*>", "\n", t)).split())


def section(texte, titre):
    m = re.search(r"(?ms)^## " + re.escape(titre) + r"[^\n]*\n(.*?)(?=^## |\Z)", texte)
    return m.group(1) if m else ""


def pattern(titre):
    """Le texte de la section `## Pn -- <titre>` (le numero n'est pas lu : il est attribue a l'integration)."""
    m = re.search(r"(?ms)^## P\d+ -- " + re.escape(titre) + r".*?(?=^## |\Z)", lire(PATTERNS))
    return m.group(0) if m else ""


def diagnostic(bloc):
    m = re.search(r"(?ms)^\*\*Diagnostic\*\* :\s*\n(.*?)(?=^\*\*Exemple|^Frontiere|^Le point|\Z)", bloc)
    return m.group(1) if m else ""


def traduire(texte):
    r = subprocess.run([sys.executable, "-B", TRADUCTEUR, "--text", texte], capture_output=True,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8"))
    return json.loads(r.stdout.decode("utf-8"))


def symboles(sortie):
    return {s for c in sortie.get("symbols_candidates", []) for s in c["symbols"]}


def module_traducteur():
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("translate_keywords_contrib", TRADUCTEUR)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@cas("#737 + decisions (canal, numero) -- les trois pages proposent par une entree RETEX (SUGGESTION), sans numero, "
     "et ne demandent plus d'ecrire dans les catalogues ; la page des abreviations (parsing-diva-request) "
     "non plus")
def cas_protocole():
    sk = plat(section(lire(SKILL_MD), "Enrichissement continu"))
    pa = plat(section(lire(PATTERNS), "Comment enrichir ce catalogue"))
    lx = plat(section(lire(LEXIQUE), "Comment enrichir ce lexique"))
    for nom, t in (("SKILL.md", sk), ("patterns", pa), ("lexique", lx)):
        assert "RETEX-skills.md" in t and "SUGGESTION" in t, "%s : canal absent" % nom
        assert "ne se modifie pas chez le collaborateur" in t or "On ne les modifie pas sur place" in t, nom
    for ancien in ("Ajouter une entree dans la table appropriee", "Identifier le pattern (Pn) ou en creer un nouveau",
                   "Enrichir lexique-metier-technique.md si un nouveau concept"):
        assert ancien not in sk + pa + lx, "consigne d'edition sur place : %s" % ancien
    assert "le numero est attribue a l'integration par Divalto" in sk, sk[:300]
    assert "sans numero" in pa and "jamais le numero final" in pa, pa[:300]
    abr = plat(lire(os.path.join(os.path.dirname(SKILL), "parsing-diva-request", "reference",
                                 "abreviations-divalto.md")))
    assert "ne se modifie pas chez le collaborateur" in abr and "RETEX-skills.md" in abr and "SUGGESTION" in abr, \
        "abreviations-divalto.md (parsing-diva-request) : canal de proposition absent"
    return "SKILL.md, patterns, lexique, abreviations"


@cas("Decision -- un correctif redige (bloc, lignes, diff) est une proposition : relu, reverifie sur le standard, reecrit")
def cas_diff():
    sk = plat(section(lire(SKILL_MD), "Enrichissement continu"))
    assert "est recu comme une proposition : il est toujours relu, reverifie sur le standard et reecrit a l'integration" \
        in sk, sk
    return "SKILL.md"


@cas("Decision -- le standard livre, pas le specifique ; des noms de fichiers, pas des chemins ; « - ** » coupe le champ")
def cas_regles():
    sk = plat(section(lire(SKILL_MD), "Enrichissement continu"))
    for attendu in ("Le standard livre, pas le specifique", "Un symbole du specifique n'entre ni dans les symboles d'un "
                    "pattern ni dans le lexique", "jamais un chemin du poste ni le nom du client",
                    "Aucune ligne de la proposition ne commence par - :", "l'ecran ou le programme ou il a ete vu"):
        assert attendu in sk, "absent : %s" % attendu
    return "regles communes"


@cas("Decision (noms remplaces) -- l'ancien nom se cherche dans une table de correspondance, avec la version ou le "
     "remplacant est verifie ; aucune page ne dit « avant X.nn »")
def cas_noms_remplaces():
    lex = lire(LEXIQUE)
    s = section(lex, "Noms remplaces")
    assert "| Ancien nom | Remplacant | Verifie en |" in s, s[:400]
    for ancien, remplacant in (("Recherche_RFO", "Find_ReapproFour"), ("Recherche_ReapproFour", "Find_ReapproFour"),
                               ("Recherche_RCL", "Find_RefClient")):
        assert re.search(r'^\| "%s" \| `%s` \| X\.\d+ \|' % (ancien, remplacant), s, re.M), ancien
    sortie = traduire("le code du client appelle encore Recherche_RFO dans une surcharge")
    assert "Find_ReapproFour" in symboles(sortie), sortie.get("symbols_candidates")
    pages = [os.path.join(r, f) for r, _, fs in os.walk(SKILL) for f in fs if f.endswith((".md", ".json"))]
    datees = [os.path.basename(p) for p in pages if re.search(r"(?i)avant (la )?X\.\d", lire(p))]
    assert not datees, "phrase datee d'une version : %s" % datees
    assert "section « Noms remplaces » du lexique" in lire(SKILL_MD), \
        "le SKILL.md ne route plus un ancien nom vers la table des noms remplaces"
    return "3 correspondances, traducteur, aucune phrase datee"


CONVERTISSEUR = os.path.join(os.path.dirname(SKILL), "converting-diva-lectures", "scripts", "regles.py")
REGLES = os.path.join(os.path.dirname(SKILL), "converting-diva-lectures", "reference", "regles.md")


@cas("Decision (une seule table des noms remplaces) -- le convertisseur de converting-diva-lectures en garde une "
     "copie (NOMS_REMPLACES de ses donnees de regles, lue par ast) et sa page de regles une autre : ancien nom, "
     "remplacant et objet metier sont ceux du lexique")
def cas_noms_remplaces_copies():
    import ast
    lexique = {a.lower(): (r, f[:-len(".dhsp")].lower()) for a, r, f in re.findall(
        r'^\| "(\w+)" \| `(\w+)` \| X\.\d+ \| `(\w+\.dhsp)` \|', section(lire(LEXIQUE), "Noms remplaces"), re.M)}
    assert len(lexique) == 3, "table du lexique illisible : %s" % lexique
    copie = None
    for n in ast.walk(ast.parse(lire(CONVERTISSEUR))):
        if isinstance(n, ast.Assign) and any(isinstance(c, ast.Name) and c.id == "NOMS_REMPLACES" for c in n.targets):
            copie = ast.literal_eval(n.value)
    assert isinstance(copie, dict), "NOMS_REMPLACES absente de convert_lectures.py"
    copie = {k.lower(): (v[0], v[1].lower()) for k, v in copie.items()}
    regles = {a.lower(): (r, m.lower()) for a, r, m in
              re.findall(r"^\| `(\w+)` \| `(\w+)` \| `(\w+)` \|", lire(REGLES), re.M)}
    assert copie == lexique, "convert_lectures.py %s, lexique %s" % (copie, lexique)
    assert regles == lexique, "regles.md %s, lexique %s" % (regles, lexique)
    return "3 noms remplaces, trois copies egales"


@cas("#756 -- P18 : le referencement (option dossier ET flag du tiers) ; les formulations du partenaire rendent les "
     "symboles du controle")
def cas_756():
    t = plat(pattern("Article non reference"))
    for attendu in ("RfcCtrCod", "Find_ReapproFour", "Find_RefClient", "Initialize_FOU_New"):
        assert attendu in t, "absent de P18 : %s" % attendu
    assert "Recherche_RFO" not in t, "l'ancien nom est dans P18 : sa place est la table des noms remplaces"
    for texte in ("erreur article non reference pendant integration facture fournisseur via gtpp150",
                  "Article non référencé à l'intégration d'une facture fournisseur",
                  "message article non référencé pour ce client à l'intégration des pièces",
                  "message article non reference en saisie de commande fournisseur"):
        s = traduire(texte)
        assert {"Find_ReapproFour", "Find_RefClient"} <= symboles(s), (texte, s.get("concepts_detected"))
        assert "gtpp150.dhsp" not in s.get("files_to_grep_first", []), "fichier absent du pack propose"
    return "P18 et 4 formulations"


@cas("#790 -- P12 : le repli [diva_base] porte les restrictions de l'etape 3 ; le lexique route l'erreur de pool vers P12")
def cas_790():
    p12 = re.search(r"(?ms)^## P12 -- .*?(?=^## |\Z)", lire(PATTERNS)).group(0)
    bloc = plat(p12[p12.index("Ou lire le code standard"):])
    for attendu in ("demander le chemin de son standard", "si elle n'est pas vide", "masque"):
        assert attendu in bloc, "absent du repli de P12 : %s" % attendu
    assert "suffit a comparer surcharge et standard sans acceder au depot" not in bloc, "ancien repli sans condition"
    s = traduire('Question sur erreur "Timeout expired... max pool size was reached" dans un etat imprime')
    assert "ReaderOpen_<RecordSql>" in symboles(s), s.get("symbols_candidates")
    return "P12 et lexique"


@cas("#791 + decision (notes de version) -- P19 : le diagnostic renvoie aux notes de version et ne prescrit pas "
     "d'activer l'option")
def cas_791():
    p19 = pattern("Champ standard conditionne par une option dossier ajoutee par une version")
    assert p19, "P19 absent"
    d = diagnostic(p19)
    assert NOTES_DE_VERSION in d, "le diagnostic ne renvoie pas aux notes de version"
    assert not re.search(r"(?mi)^\d+\. Activer", d), "le diagnostic prescrit d'activer l'option"
    assert "le choix de l'option appartient au client" in plat(d), d
    s = traduire("apres la migration, le prix net origine n'est plus alimente")
    assert s.get("concepts_detected"), "question de migration non routee"
    assert "SOC.<nom>Fl" in lire(SKILL_MD), \
        "le SKILL.md ne traduit plus « option dans le dossier » par une case Oui/Non de SOC"
    return "P19, notes de version, traducteur"


@cas("#794 + decision (pas de surcharge du mode) -- P20 : le diagnostic s'arrete au constat ; la question du partenaire "
     "rend le mode de lecture")
def cas_794():
    p20 = pattern("Mode de lecture introduit par une version")
    assert p20, "P20 absent"
    assert "GTUMPCE" not in p20 and "OverWrittenBy" not in p20, "une surcharge du mode est proposee"
    assert "La correction adapte le specifique au nouveau mode" in plat(p20), "la correction n'est pas dite"
    s = traduire("Imprimer la meme facture depuis la saisie de piece puis depuis gtpp420 : sous-totaux/ruptures "
                 "famille differents.")
    assert "ModeReadImpr" in symboles(s), s.get("symbols_candidates")
    return "P20, traducteur"


@cas("#895 + decision (l'ecotaxe a un seul sens) -- une seule ligne porte l'ecotaxe, piece et ticket compris")
def cas_895():
    lignes = [l for l in lire(LEXIQUE).splitlines() if l.startswith("|") and '"ecotaxe"' in l]
    assert len(lignes) == 1, "%d ligne(s) portent « ecotaxe »" % len(lignes)
    assert "Calculer_MontantTaxeComplementaire" in lignes[0] and "EcoTaxeArticle" in lignes[0], lignes[0][:200]
    assert "ne sert pas" not in lire(LEXIQUE), "un double sens facture / ticket est ecrit"
    for texte in ("ajout automatique des taxes complementaires en saisie de ligne de commande",
                  "l'ecotaxe ne s'ajoute pas"):
        manque = {"T100", "ArtTax", "EcoTaxeArticle"} - symboles(traduire(texte))
        assert not manque, "%s : manquent %s" % (texte, manque)
    return "une ligne, deux formulations"


@cas("#1022 + decision (jamais « non implemente ») -- P7 separe grise et cache, lit le [menu] du masque, renvoie aux "
     "notes de version")
def cas_1022():
    p7 = re.search(r"(?ms)^## P7 -- .*?(?=^## |\Z)", lire(PATTERNS)).group(0)
    t = plat(p7)
    for attendu in ("choix grise", "choix invisible", "XmeMenuEnableItem", "XmeMenuValidateItem", "[menu]",
                    "Ne jamais conclure « non implemente »", NOTES_DE_VERSION):
        assert attendu in t, "absent de P7 : %s" % attendu
    assert ".dhse" not in p7, "P7 renvoie encore a des .dhse (absents du pack)"
    s = traduire("pourquoi le menu Telecharger les traces d'envoi a la PA est grise en saisie de piece ?")
    assert "XmeMenuEnableItem" in symboles(s), s.get("symbols_candidates")
    return "P7, traducteur"


@cas("#1041 -- le bloc unites, reecrit et verifie : les questions rendent un symbole d'unite ; aucune des cinq "
     "affirmations fausses du diff n'est reprise")
def cas_1041():
    unite = re.compile(r"T005|UnCoe|UntFl|VenUn|RefUn|Convertir_Qte_Refqte|gtPceUnt", re.I)
    for q in ("peut-on commander en barre et receptionner en Kg ?",
              "dans une commande fournisseur, peut-on s'exprimer en barre et recevoir des Kg ? je connais la conversion d'unite",
              "message : le coefficient de conversion entre les unites est inexistant ou nul",
              "je cherche ou activer la fenetre de conversion d'unites en saisie de piece"):
        assert any(unite.search(s) for s in symboles(traduire(q))), q
    lex = lire(LEXIQUE)
    for faux in (r"\bMVT\.", r"T115\.UnTypFl", r"Achat-Vente/", r"CdQteUnMouv|BlQteUnMouv|FaQteUnMouv",
                 r"PiCodDst = 4.{0,40}r[eé]ception"):
        assert not re.search(faux, lex), "affirmation fausse reprise : %s" % faux
    return "4 questions, 5 affirmations ecartees"


@cas("#1041 + decision -- le second exemple de reference (question de faisabilite) existe, et le SKILL.md le cite")
def cas_faisabilite():
    assert os.path.isfile(FAISABILITE), "golden-example-faisabilite.md absent"
    t = lire(FAISABILITE)
    for interdit in (r"UC-\d", r"R-\d{3}", r"PiCodDst = 4.{0,40}r[eé]ception", r"UPDATE T114"):
        assert not re.search(interdit, t), "interdit dans l'exemple : %s" % interdit
    assert "golden-example-faisabilite.md" in lire(SKILL_MD), "le SKILL.md ne cite pas le second exemple"
    sk = lire(SKILL_MD)
    assert "- `reference/golden-example-faisabilite.md` --" in sk, "le second exemple manque a la liste des references"
    morts = sorted({r for r in re.findall(r"reference/(golden-example[\w.-]*\.md)", sk)
                    if not os.path.isfile(os.path.join(SKILL, "reference", r))})
    assert not morts, "exemples cites par le SKILL.md et absents : %s" % morts
    return "page et renvoi"


@cas("#804 -- P21 : les traitements Avant et Apres d'un bloc d'impression rejoues a chaque impression du bloc ; la "
     "cause d'apres la documentation, les gardes du standard en exemple, ni type de bloc ni regle de lint, rien qui "
     "etende le rejeu au traitement Avant gestion ; le lexique y route")
def cas_804():
    p21 = pattern("Edition juste sur une page, fausse au-dela")
    assert p21, "P21 absent"
    t = plat(p21)
    for attendu in ("les traitements Avant et Apres d'un bloc d'un masque d'impression s'executent a chaque "
                    "impression du bloc, pas une fois par document",
                    "page « Algorithme de l'impression des blocs »",
                    "« du fait du chaînage entre le bloc pied de page et le bloc en-tête »",
                    "page « Principes généraux de l'impression d'un masque »", "page « Bloc »",
                    "chainage=", "debordement=", "diva_avant=", "diva_apres=",
                    "les blocs 4 a 7, 9 et 10 debordent sur le bloc 8",
                    "If Premier puis Premier = false (ggiq074.dhsi:1880-1881, dans Bloc_Fond_Ap, X.13)",
                    "if SYSTEM.ZPAGE = 1 | CPT = ' ' | endif (cciq030a.dhsi:1515, dans Bloc_DebutListe_1_AvGestion, X.13)",
                    "le standard teste aussi SYSTEM.ZPAGE dans un traitement Avant gestion",
                    "skill manipulating-dhsi-screens"):
        assert attendu in t, "absent de P21 : %s" % attendu
    # L'attribution au type de bloc est refutee (la documentation ne la porte pas) ; aucune regle de lint n'est
    # proposee ; un comportement d'execution rapporte et non verifie ne s'ecrit pas. La documentation n'etablit le
    # rejeu que pour les traitements Avant et Apres : rien ne l'etend au traitement Avant gestion ni a « tout
    # traitement » du bloc (ni le schema de l'algorithme recite avec l'Avant gestion, ni la cle qui le nomme dans
    # les symboles ou le diagnostic, ni un traitement « avec lui » sans dire lequel).
    for refuse in ("type_bloc", "lint", "Rapporte", "#804", "diva_avantgestion=", "traitement avant gestion, test",
                   "son traitement avec lui", "son traitement s'execute", "le traitement d'un bloc d'un masque",
                   "chaine au bloc 1 « début liste »", "garde aussi un traitement Avant gestion"):
        assert refuse not in t, "P21 ne doit pas porter : %s" % refuse
    for q in ("Le total de la facture est juste sur la premiere page et faux au-dela.",
              "Le cumul est remis a zero a chaque saut de page."):
        s = traduire(q)
        assert "SYSTEM.ZPAGE" in symboles(s) and "chainage" in symboles(s), (q, s.get("symbols_candidates"))
    # Les libelles ne routent pas une question d'ecran qui parle de page ou de ligne (« page » + un mot courant).
    for q in ("je ne vois pas les lignes dans la page de saisie", "la premiere page de l'ecran client est vide",
              "chaque page du zoom est lente", "les lignes de la derniere page du tableau ne s'affichent pas"):
        assert "SYSTEM.ZPAGE" not in symboles(traduire(q)), "route a tort vers P21 : %s" % q
    return "P21, documentation, exemples du standard, traducteur"


@cas("Decision -- rien de ce qui n'est pas livre aux partenaires : aucune page ne cite le perimetre non livre")
def cas_non_livre():
    pages = [os.path.join(r, f) for r, _, fs in os.walk(SKILL) for f in fs
             if f.endswith((".md", ".json")) and "tests" not in r]
    trouves = [os.path.basename(p) for p in pages if re.search(r"(?i)\bDLMT\b|SLOGINASSO|MANAGEACCOUNTS|li_manage_cloud",
                                                             lire(p))]
    assert not trouves, trouves
    return "%d pages lues" % len(pages)


@cas("Defaut ancien (traducteur) -- un libelle ne se trouve plus en sous-chaine : « syntaxe » ne route pas vers la taxe, "
     "« opportunite » pas vers l'unite")
def cas_sous_chaine():
    mod = module_traducteur()
    lexique = [{"concept": "chargement de la taxe complementaire", "symbols": ["Zz_T"], "files": [], "section": "S",
                "line": 1},
               {"concept": "unite de stock", "symbols": ["Zz_U"], "files": [], "section": "S", "line": 2}]
    assert not mod.match_concepts("erreur de syntaxe au chargement du programme", lexique), "« taxe » dans « syntaxe »"
    assert not mod.match_concepts("une opportunite de stock a relancer", lexique), "« unite » dans « opportunite »"
    s = traduire("erreur de syntaxe au chargement du programme")
    assert not [c for c in s.get("concepts_detected", []) if "taxe" in c], s.get("concepts_detected")
    s = traduire("une opportunite de stock a relancer")
    assert "unite de stock" not in s.get("concepts_detected", []), s.get("concepts_detected")
    return "syntaxe, opportunite"


@cas("Defaut ancien (traducteur) -- deux lignes de meme libelle ne se masquent plus")
def cas_meme_libelle():
    mod = module_traducteur()
    lexique = [{"concept": "zz concept commun", "symbols": ["Zz_A"], "files": [], "section": "S", "line": 10},
               {"concept": "zz concept commun", "symbols": ["Zz_B"], "files": [], "section": "S", "line": 20}]
    trouves = {s for m in mod.match_concepts("un zz concept commun ici", lexique) for s in m["symbols"]}
    assert trouves == {"Zz_A", "Zz_B"}, trouves
    return "les deux lignes rendent leurs symboles"


@cas("Defaut ancien (traducteur) -- singulier et pluriel se rencontrent dans les deux sens")
def cas_pluriel():
    mod = module_traducteur()
    lexique = [{"concept": "taxes complementaires", "symbols": ["Zz_P"], "files": [], "section": "S", "line": 1}]
    assert mod.match_concepts("la taxe complementaire manque", lexique), "libelle au pluriel, texte au singulier"
    lexique[0]["concept"] = "taxe complementaire"
    assert mod.match_concepts("les taxes complementaires manquent", lexique), "libelle au singulier, texte au pluriel"
    return "deux sens"


@cas("Defaut ancien (traducteur) -- deux mots outils ne suffisent plus a router (« plus », « dans »)")
def cas_mots_outils():
    s = traduire("je ne trouve plus rien dans la liste des pieces")
    assert "je ne vois plus les X dans le zoom" not in s.get("concepts_detected", []), s.get("concepts_detected")
    s = traduire("je ne vois plus les clients dans le zoom")
    assert "je ne vois plus les X dans le zoom" in s.get("concepts_detected", []), "le symptome ne route plus du tout"
    return "faux positif ecarte, vrai positif garde"


@cas("Decision (categorie RETEX) -- les pages qui renvoyaient a une categorie « SUGGESTION-DOC », qui n'existe pas, "
     "renvoient a la categorie SUGGESTION du gabarit RETEX livre")
def cas_categorie():
    plugin = os.path.dirname(os.path.dirname(SKILL))
    gabarit = lire(os.path.join(plugin, "instructions", "RETEX-collaborateur.md"))
    assert re.search(r"(?m)^\| SUGGESTION \|", gabarit), "categorie SUGGESTION absente du gabarit RETEX"
    pages = [os.path.join(r, f) for r, _, fs in os.walk(os.path.join(plugin, "skills")) for f in fs if f.endswith(".md")]
    restes = sorted(os.path.relpath(p, plugin) for p in pages if "SUGGESTION-DOC" in lire(p))
    assert not restes, "categorie inexistante encore citee : %s" % restes
    return "%d pages lues" % len(pages)


@cas("Decision (P12 aligne sur le lexique) -- P12 nomme ReaderSelect, vise un Reader abandonne avant la fin de sa lecture, "
     "et dit qu'un Reader lu jusqu'au bout se referme seul")
def cas_p12_reader():
    p12 = plat(re.search(r"(?ms)^## P12 -- .*?(?=^## |\Z)", lire(PATTERNS)).group(0))
    for attendu in ("ReaderSelect", "abandonne avant la fin de sa lecture",
                    "Un Reader lu jusqu'au bout se referme seul"):
        assert attendu in p12, "absent de P12 : %s" % attendu
    return "P12"


@cas("Decision (comportements) -- trois scenarios d'evaluation : la question de faisabilite (reponse directe d'abord), "
     "le menu grise (jamais « non implemente »), la proposition de connaissance (sans numero)")
def cas_evals():
    sc = {s["id"]: s for s in json.loads(lire(os.path.join(SKILL, "evals.json")))["scenarios"]}
    attendus = {"case-9": ("Kg", "Ouvre par la reponse directe"),
                "case-10": ("grise", "Ne conclut jamais « non implemente »"),
                "case-11": ("P21", "SANS numero")}
    for ident, (requete, comportement) in attendus.items():
        s = sc.get(ident)
        assert s, "scenario %s absent" % ident
        assert requete in s["query"], "%s : la question ne porte pas %r" % (ident, requete)
        assert any(comportement in c for c in s["expected_behavior"]), "%s : %r absent" % (ident, comportement)
    return "%d scenarios, dont case-9 a case-11" % len(sc)


def cas_pack_noms_remplaces():
    """Dans le pack fourni, chaque ancien nom de la table n'a plus aucune ligne active (le texte avant le `;` de
    commentaire), et son remplacant y est defini (`public function`)."""
    assert os.path.isdir(PACK), "DIVA_PACK_SOURCES ne designe pas un dossier : %s" % PACK
    lignes = re.findall(r'(?m)^\| "(\w+)" \| `(\w+)` \| X\.\d+ \|', section(lire(LEXIQUE), "Noms remplaces"))
    assert lignes, "table des noms remplaces vide"
    anciens = {a: re.compile(r"(?i)\b%s\b" % re.escape(a)) for a, _ in lignes}
    definis = {r: re.compile(r"(?im)^\s*public\s+function\s+\w*\s*%s\b" % re.escape(r)) for _, r in lignes}
    actifs, trouves = {}, set()
    for n in os.listdir(PACK):
        p = os.path.join(PACK, n)
        if not (os.path.isfile(p) and n.lower().endswith((".dhsp", ".dhsf", ".dhsq", ".dhsi"))):
            continue
        texte = open(p, "rb").read().decode("iso-8859-1")
        trouves.update(r for r, m in definis.items() if m.search(texte))
        for l in texte.splitlines():
            code = l.split(";", 1)[0]
            for a, m in anciens.items():
                if m.search(code):
                    actifs.setdefault(a, []).append(n)
    assert not actifs, "ancien nom encore actif dans le pack : %s" % {a: v[:3] for a, v in actifs.items()}
    manquants = sorted(set(definis) - trouves)
    assert not manquants, "remplacant non defini dans le pack : %s" % manquants
    return "%d ancien(s) nom(s) sans ligne active, remplacants definis" % len(lignes)


if PACK:
    CAS.append(("Pack -- les anciens noms n'ont plus de ligne active, les remplacants sont definis (DIVA_PACK_SOURCES)",
                cas_pack_noms_remplaces))
else:
    NON_JOUES.append("table des noms remplaces confrontee au pack : DIVA_PACK_SOURCES non defini")


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            print("  OK   %s\n         -> %s" % (titre, fn()))
        except AssertionError as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s" % (titre, str(e)[:400]))
        except Exception as e:
            echecs.append(titre)
            print("  ERREUR %s\n         %s: %s" % (titre, type(e).__name__, str(e)[:400]))
    for n in NON_JOUES:
        print("  (non joue) %s" % n)
    print("\nBILAN : %d/%d cas OK" % (len(CAS) - len(echecs), len(CAS)) if not echecs
          else "\nBILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
    return 1 if echecs else 0


if __name__ == "__main__":
    raise SystemExit(main())
