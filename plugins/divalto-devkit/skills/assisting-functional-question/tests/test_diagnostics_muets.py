#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cinq diagnostics sans message : ce que le catalogue de patterns et le lexique disent desormais.

  * #689 -- un champ refuse vide a l'import, accepte a l'ecran : l'objet metier ne s'applique a l'ecran que si
    le zoom appelle son controle global (P13) ;
  * #708 -- une case a cocher testee a l'envers de son libelle (P14) ;
  * #738 -- un processus reste « En cours » alors que ses taches sont terminees (P15) ;
  * #752 -- un etat fige apres un lancement en arriere-plan (P16) ;
  * #814 -- « numerotation impossible » a la creation d'un client : un code retour que personne n'affiche (P17).

Decisions gardees : le diagnostic de P13 montre les deux chemins, le demandeur tranche ; sans appel au controle
global, les controles ne sont pas lances ; P15 ne prescrit aucun remede ; P16 s'arrete au constat ; le compteur
depend du parametrage du dossier ; cinq codes retour distincts, 1 et 3 sous le meme message 2010.
Defauts anciens gardes ici : le lexique citait des fonctions inexistantes (`Init_*_Record`) et des chemins
`<module>/source/...` absents du pack ; son sommaire omettait deux sections ; `translate_keywords.py` lisait
toujours la 2e colonne (le fichier, dans quatre tables), ne chargeait pas les concepts `"a" / "b"` et coupait les
symboles sur la virgule d'un texte. Le catalogue reste tenu a la main : `test_catalogue_patterns.py` garde sa
numerotation, son sommaire et la regle 4c.

Deux cas confrontent le lexique et P17 au pack de sources quand `DIVA_PACK_SOURCES` le designe ; sans elle, ils
ne sont pas joues, la sortie le dit, et ils n'entrent pas dans le compte.

Lancer :
    py assisting-functional-question/tests/test_diagnostics_muets.py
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
TRADUCTEUR = os.path.join(SKILL, "scripts", "translate_keywords.py")
CAS = []
PACK = os.environ.get("DIVA_PACK_SOURCES", "")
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


def pattern(n):
    """Le texte de la section `## P<n> -- ...`, jusqu'a la section suivante ; '' si absente."""
    m = re.search(r"(?ms)^## P%d -- .*?(?=^## |\Z)" % n, lire(PATTERNS))
    return m.group(0) if m else ""


def diagnostic(n):
    # S'arrete aussi au filet `---` : un pattern sans bloc Exemple finit sur lui.
    m = re.search(r"(?ms)^\*\*Diagnostic\*\* :\s*\n(.*?)(?=^\*\*Exemple|^---|\Z)", pattern(n))
    return m.group(1) if m else ""


def traduire(texte):
    r = subprocess.run([sys.executable, "-B", TRADUCTEUR, "--text", texte], capture_output=True,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8"))
    return json.loads(r.stdout.decode("utf-8"))


def symboles(sortie, concept):
    return next((c["symbols"] for c in sortie.get("symbols_candidates", []) if c["concept"] == concept), None)


def refs_sans_procedure(texte):
    """Les references `fichier.dhsp:ligne` que ne suit pas, dans la meme phrase, « dans <nom> » (reprise de
    test_procedure_citee.py : regle CA3, #453)."""
    t = " ".join(re.sub(r"^\s*>\s?", "", l) for l in texte.splitlines())
    t = " ".join(t.split())
    manque = []
    for m in re.finditer(r"`(\w+\.dhsp):(\d+(?:-\d+)?)`", t):
        suite = t[m.end():m.end() + 60]
        if not re.match(r"[,)]?\s*,?\s*dans `\w+`", suite):
            manque.append("%s:%s" % (m.group(1), m.group(2)))
    return manque


@cas("#689 -- P13 : l'obligatoire de l'objet metier, l'import qui l'applique, le zoom qui l'applique s'il appelle "
     "Check_<E>")
def cas_689():
    t = plat(pattern(13))
    assert t.startswith("## P13 -- Obligatoire a l'import, facultatif en saisie manuelle"), t[:90]
    for attendu in ("FieldIsMandatory = true", "Get_<E>_FieldProperties", "Un import qui passe par l'objet metier "
                    "applique cette declaration", "ne l'applique que si le zoom appelle Check_<E> dans "
                    "ZoomAvantWrite / ZoomAvantRewrite"):
        assert attendu in t, "absent : %s" % attendu
    return "P13"


@cas("Regle --P13 montre les deux chemins ; le demandeur tranche, le diagnostic ne decide pas")
def cas_689_q1():
    d = plat(diagnostic(13))
    for attendu in ("Trancher avec le demandeur quelle regle est la bonne", "marquer obligatoire=oui ou appeler "
                    "Check_<E>", "alors c'est la declaration de l'objet metier qui est trop stricte",
                    "Le diagnostic ne decide pas a sa place"):
        assert attendu in d, "absent : %s" % attendu
    return "deux chemins"


@cas("Regle --sans appel au controle global, les controles de l'objet metier ne sont pas lances")
def cas_689_q2():
    t = plat(pattern(13))
    assert "Sans cet appel, les controles de l'objet metier ne sont pas lances a l'ecran" in t, t[:900]
    assert "cctz003_sql.dhsp, qui declare cctmchkcn.dhop sans aucun appel Check_" in t, "exemple du standard"
    return "P13, cause"


@cas("#708 -- P14 : lire valeur= dans le masque, comparer au programme voisin, libelle d'inclusion contre exclusion")
def cas_708():
    t = plat(pattern(14))
    assert t.startswith("## P14 -- Case a cocher ou multichoix teste a l'envers de son libelle"), t[:90]
    d = plat(diagnostic(14))
    for attendu in ("Lire dans le masque la ligne valeur= de la case : ne pas presupposer coche = 2",
                    "valeur=\"2\",\"1\" sur 8 226 des 8 564 cases", "40 cases du standard declarent valeur=\"1\",\"2\"",
                    "programme voisin", "libelle d'inclusion + exclusion declenchee sur la valeur cochee"):
        assert attendu in d, "absent du diagnostic : %s" % attendu
    assert "valeur= = valeurs cochee puis non cochee" in t, "ordre de valeur="
    return "P14"


@cas("#738 -- P15 : l'etat ne suit pas les taches sans transition ; Termine et Fini distincts ; le moteur, livre en "
     "objet seul, se nomme sans ligne")
def cas_738():
    t = plat(pattern(15))
    assert t.startswith("## P15 -- Etat d'instance non clos faute de transition declenchee"), t[:90]
    for attendu in ("Tache_Etat_Termine (6) ne clot pas le processus a elle seule", "SuiteTyp_Fin = 7",
                    "ne sont livrees qu'en objet : les nommer, sans ligne", "Cause rapportee (#738)"):
        assert attendu in t, "absent : %s" % attendu
    lex = plat(lire(LEXIQUE))
    assert "Tache_Etat_Termine (6) et Tache_Etat_Fini (7) sont deux etats distincts" in lex, "lexique"
    tout = "\n".join(lire(os.path.join(r, f)) for r, _, fs in os.walk(SKILL) for f in fs
                     if f.endswith(".md"))
    assert not re.search(r"(sppm000|spppwebscru)\.dhs\w:\d", tout), "une ligne du moteur (objet seul) est citee"
    return "P15 et lexique"


@cas("Regle --P15 ne prescrit aucun remede : etat anormal, action manuelle a prevoir")
def cas_738_q3():
    d = plat(diagnostic(15))
    assert "4. Toutes les taches terminees et le processus toujours « En cours » : l'etat est anormal, quelque chose " \
           "ne s'est pas bien passe. Une action manuelle est a prevoir ; le diagnostic ne la prescrit pas." in d, d
    return "constat"


@cas("#752 -- P16 : CALL_NOWAIT, qui ecrit l'etat final ; P15 et P16 se renvoient l'un a l'autre")
def cas_752():
    t = plat(pattern(16))
    assert t.startswith("## P16 -- Etat fige « En cours » apres un lancement detache"), t[:90]
    for attendu in ("ProgramCall en mode CALL_NOWAIT", "ProgramCallMode", "Trouver qui ecrit l'etat final",
                    "Le moteur de processus du standard qui reste « En cours » sans lancement detache : P15."):
        assert attendu in t, "absent : %s" % attendu
    assert "Un etat fige apres un lancement en arriere-plan (CALL_NOWAIT) : P16." in plat(pattern(15)), "renvoi P15 -> P16"
    return "P16"


@cas("Regle --P16 s'arrete au constat : quatre etapes, ferror.log en dernier, puis le renvoi a P15")
def cas_752_q4():
    d = diagnostic(16)
    etapes = re.findall(r"(?m)^(\d+)\. ", d)
    assert etapes == ["1", "2", "3", "4"], etapes
    derniere = d[d.index("\n4. "):]
    assert "ferror.log" in derniere and plat(derniere).rstrip().endswith("sans lancement detache : P15."), derniere
    return "4 etapes"


@cas("#814 -- P17 : Initialize_<E>_Key delegue, l'appelant traduit le code ; plage ETS (client = indice 2), CLNO sur "
     "ETS et SOCNO ; P4 et lexique corriges (1..3 n'etait pas « pour clients »)")
def cas_814():
    t = plat(pattern(17))
    assert t.startswith("## P17 -- Numerotation automatique impossible : un code retour que personne n'affiche"), t[:90]
    for attendu in ("Initialize_<E>_Key n'affiche rien : c'est l'appelant qui traduit le code",
                    "n = 1 prospects, 2 clients, 3 fournisseurs", "TIERS1_000n", "present a la fois sur "
                    "l'etablissement (ETS) et sur la table de numerotation du dossier (SOCNO"):
        assert attendu in t, "absent : %s" % attendu
    p4 = plat(pattern(4))
    assert "ETS.Tiers1(n) / ETS.Tiers2(n), n = 1 prospects, 2 clients, 3 fournisseurs" in p4, "P4"
    assert "Tiers1(1..3)" not in lire(PATTERNS) and "Tiers1(1..3)" not in lire(LEXIQUE), "1..3 encore ecrit"
    return "P17, P4, lexique"


@cas("Regle --le compteur se prend selon le parametrage du dossier (par dossier ou par etablissement)")
def cas_814_q5():
    d = plat(diagnostic(17))
    for attendu in ("selon le parametrage du dossier (compteurs par dossier ou par etablissement)",
                    "il n'y a pas de regle fixe", "Par etablissement : SELECT ETB, TIERS1_0002, TIERS2_0002, CLNO FROM ETS",
                    "par dossier : SELECT CLNO FROM SOCNO"):
        assert attendu in d, "absent : %s" % attendu
    return "parametrage du dossier"


@cas("Regle --cinq codes retour distincts ; 1 et 3 sous le meme message 2010 ; le cas « aucune "
     "ligne ETS » peut rendre 1 ou 3")
def cas_814_q6():
    t = plat(pattern(17))
    for attendu in ("0 = code attribue ; 1 = incrementation impossible ; 2 = dossier reserve ; 3 = dossier ou "
                    "etablissement non retrouve ; 4 = etablissement reserve",
                    "affiche le meme message 2010", "pour 1 et pour 3", "1009 « Dossier $3 reserve » pour 2",
                    "1401 « Etablissement $3 reserve » pour 4",
                    "Dossier sans aucune ligne ETS : precision de l'editeur, ce cas peut rendre 1 ou 3.",
                    "Sans numerotation par etablissement, le compteur est lu sur le dossier ; le dossier peut etre "
                    "introuvable, comme l'etablissement peut l'etre -- c'est le code 3 (dossier ou etablissement non "
                    "retrouve) ; le code 1 dit que l'incrementation est impossible",
                    "L'absence de ligne ETS ne fixe donc pas le code"):
        assert attendu in t, "absent : %s" % attendu
    return "cinq codes"


@cas("Mesure -- le commentaire commun des Initialize_<E>_Key ne prouve pas le contrat (19 des 21)")
def cas_814_mesure():
    t = plat(pattern(17))
    for attendu in ("se lit sur 19 des 21 Initialize_<E>_Key du standard X.13, mais il ne prouve rien pour les autres",
                    "TrspOrder_Next_Numero", "donne 0 a 3 -- 3 = dossier non retrouve -- sans code 4",
                    "ne pas presumer le sens de 1 et de 3"):
        assert attendu in t, "absent : %s" % attendu
    return "mesure"


@cas("Retrait -- un cas vecu par un partenaire et non reproduit ne s'ecrit pas : ni en exemple, ni en « cas "
     "rapporte », ni par le nom qu'il donnait a une fonction")
def cas_retrait_cas_vecus():
    # Les exemples du specifique d'un partenaire (#689, #708, #752, #756, #791, #794, #814) et le nom
    # « FctDate » remonte du terrain : le mecanisme de chaque pattern reste, verifie au standard.
    textes = {os.path.basename(p): plat(lire(p)) for p in (PATTERNS, LEXIQUE, os.path.join(SKILL, "evals.json"))}
    interdits = ("Table d'echange d'un module d'import specifique", "clients douteux",
                 "moteur de lancement asynchrone ecrit en specifique", "rapporte avec le code 1",
                 "creation d'un client par zoom sans code", "integration de factures fournisseur, rejet",
                 "Rapporte sans garde", "la meme facture, imprimee depuis", "FctDate", "remontee terrain",
                 "remontees terrain", "(#689)", "(#708)", "(#752)", "(#756)", "(#791)", "(#794)", "(#814)")
    trouves = ["%s : %s" % (f, i) for f, t in textes.items() for i in interdits if i in t]
    assert not trouves, "cas vecu non reproduit revenu : %s" % trouves
    return "aucun cas vecu dans le catalogue, le lexique ni les evals"


@cas("Regle (#453) --CA3 : chaque ligne citee dans P13 et les patterns suivants nomme sa procedure ; "
     "le principe 3 dit ou ancrer une cause logee dans un module livre en objet seul")
def cas_ca3():
    nums = [int(n) for n in re.findall(r"(?m)^## P(\d+) -- ", lire(PATTERNS))]
    blocs = "\n".join(pattern(n) for n in nums if n >= 13)
    n = len(re.findall(r"`\w+\.dhsp:\d", blocs))
    manque = refs_sans_procedure(blocs)
    assert n >= 10 and not manque, "references : %d ; sans procedure : %s" % (n, manque)
    p3 = next((l for l in lire(SKILL_MD).splitlines() if l.startswith("3. **Verifiabilite**")), "")
    assert "Pour une cause logee dans un module livre en objet seul" in p3 and "l'ancre est le point d'appel livre, " \
           "dans sa procedure" in p3, p3
    return "%d references, toutes avec leur procedure" % n


@cas("Defaut ancien -- le lexique : plus de fonctions Init_*_Record inexistantes ; le sommaire porte toutes les sections")
def cas_lexique():
    tout = "\n".join(lire(os.path.join(r, f)) for r, _, fs in os.walk(SKILL) for f in fs
                     if f.endswith((".md", ".py", ".json")) and f != os.path.basename(__file__))
    assert not re.search(r"\bInit_\w*_Record\b", tout), re.findall(r"\bInit_\w*_Record\b", tout)
    lex = lire(LEXIQUE)
    som = re.search(r"(?ms)^## Sommaire\s*$(.*?)^---", lex).group(1)
    entrees = [re.sub(r"\s*\(.*$", "", e).strip() for e in re.findall(r"(?m)^- (.+)$", som)]
    titres = [re.sub(r"\s*\(.*$", "", t).strip() for t in re.findall(r"(?m)^## (.+)$", lex) if t != "Sommaire"]
    absents = [t for t in titres if t not in entrees]
    assert not absents, "sections absentes du sommaire : %s" % absents
    return "%d sections au sommaire" % len(titres)


@cas("#738 #752 #814 -- le traducteur du skill, sur la phrase du demandeur, propose les symboles du diagnostic")
def cas_traducteur_symptomes():
    s = traduire("Le processus operationnel reste en cours alors que la derniere tache est terminee ; l'etat du "
                 "processus ne passe jamais a fini.")
    assert "OPEENT.ProcEtat" in (symboles(s, "le processus reste en cours") or []), s.get("symbols_candidates")
    s = traduire("Le traitement est lance en arriere-plan, la main est rendue a l'utilisateur, mais l'etat du "
                 "processus reste En cours et ne passe jamais a Fini.")
    assert "ProgramCall" in (symboles(s, "traitement lance en arriere-plan, etat fige") or []), \
        s.get("symbols_candidates")
    s = traduire("a la creation du client sans code : numerotation impossible")
    assert "Initialize_<E>_Key" in (symboles(s, "numerotation impossible") or []), s.get("symbols_candidates")
    return "trois symptomes"


@cas("Defaut ancien -- « creer un client » rend les fonctions de l'objet metier, pas un chemin")
def cas_traducteur_creer():
    s = traduire("je n'arrive pas a creer un client")
    sym = symboles(s, "creer un client") or []
    assert "Initialize_CLI_New" in sym and not any("/" in x for x in sym), sym
    assert "gttmchkcli.dhsp" in s.get("files_to_grep_first", []), s.get("files_to_grep_first")
    return "symboles et fichier"


@cas("Defaut ancien -- toutes les lignes de table du lexique sont chargees ; l'exemple de la docstring rend son "
     "fichier ; MZ.Etb et MZ.Dos sortent en deux symboles propres")
def cas_traducteur_tables():
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("translate_keywords_sous_test", TRADUCTEUR)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    from pathlib import Path
    entrees = mod.load_lexique(Path(LEXIQUE))
    concepts = {e["concept"] for e in entrees}
    lignes = lire(LEXIQUE).splitlines()
    sep = re.compile(r"^\s*\|[\s:|-]+\|\s*$")
    non_chargees, n = [], 0
    for i, l in enumerate(lignes):
        if not l.startswith("|") or sep.match(l) or (i + 1 < len(lignes) and sep.match(lignes[i + 1])):
            continue
        n += 1
        cellule = l.strip().strip("|").split("|")[0].strip()
        libelles = re.findall(r'"([^"]+)"', cellule) or [cellule.strip('" ')]
        if not all(x.strip() in concepts for x in libelles):
            non_chargees.append(cellule)
    assert not non_chargees, "%d ligne(s) de table sur %d non chargee(s) : %s" % (len(non_chargees), n, non_chargees)
    assert "Situation" not in concepts and "Concept" not in concepts, "une ligne d'en-tete chargee comme concept"
    s = traduire("le zoom client ne montre plus rien")
    assert "grtz002_sql.dhsp" in s.get("files_to_grep_first", []), s.get("files_to_grep_first")
    sym = symboles(traduire("je ne vois plus les clients dans le zoom"), "je ne vois plus les X dans le zoom") or []
    assert "MZ.Etb" in sym and "MZ.Dos" in sym, sym
    return "%d lignes de table chargees" % n


@cas("C1 -- les fonctions de numerotation livrees en source ne documentent pas les memes codes : TrspOrder 0 a 3, "
     "ArtHisto / BexEnt / ContratEvt 0, 1, 9, DoInt et Contextplm aucun")
def cas_numerotation_en_source():
    t = plat(pattern(17))
    assert "la seule fonction de numerotation livree en source" not in t, "l'ancienne affirmation est encore ecrite"
    for attendu in ("les fonctions de numerotation livrees en source ne documentent pas les memes codes",
                    "TrspOrder_Next_Numero (gttmchktrsporder.dhsp:761, dans TrspOrder_Next_Numero) donne 0 a 3",
                    "ArtHisto_Next_Numero, BexEnt_Next_Numero et ContratEvt_Next_Numero",
                    "donnent 0 = OK, 1 = incrementation impossible, 9 = reservation impossible",
                    "DoInt_Next_Numero (dotmchkdoint.dhsp:726, dans DoInt_Next_Numero) et Contextplm_Next_Numero "
                    "n'en documentent aucun en en-tete"):
        assert attendu in t, "absent : %s" % attendu
    return "codes par fonction"


@cas("Defaut ancien -- le lexique ne cite que des fichiers du pack : zoom etablissement, lettrage, contremarque "
     "corriges, livraison et reglement sans le fichier inexistant ; plus aucun chemin <module>/source/")
def cas_lexique_fichiers():
    lex = lire(LEXIQUE)
    lignes = {re.match(r'^\| "([^"]+)"', l).group(1): l for l in lex.splitlines() if re.match(r'^\| "[^"]+"', l)}
    attendus = {
        "zoom etablissement": "| \"zoom etablissement\" | `gtez026_sql.dhsf` + `gttz026_sql.dhsp` | |",
        "reglement": "| \"reglement\" / \"encaissement\" | `rctm000.dhsp` | |",
        "lettrage": "| \"lettrage\" | `cctt026_sql.dhsp` (lettrage manuel) | |",
        "livraison": "| \"livraison\" | | |",
        "zoom client": "| \"zoom client\" / \"zoom tiers\" | `grez002_sql.dhsf` + `grtz002_sql.dhsp` | `ZoomDebut` |",
        "famille de reglement": "| \"famille de reglement\" | `rctmrecouvrement.dhsp` | |",
    }
    for cle, ligne in attendus.items():
        assert lignes.get(cle) == ligne, "%s : %r" % (cle, lignes.get(cle))
    assert lignes.get("contremarque", "").startswith("| \"contremarque\" | `gttmctm000.dhsp`, `gttmaction.dhsp` |"), \
        lignes.get("contremarque")
    assert "/source/" not in lex, "un chemin <module>/source/ est encore cite"
    s = traduire("le zoom etablissement ne montre pas l'etablissement")
    fichiers = s.get("files_to_grep_first", [])
    assert "gtez026_sql.dhsf" in fichiers and "gttz026_sql.dhsp" in fichiers, fichiers
    return "lignes corrigees, traducteur coherent"


@cas("Defaut ancien -- la ligne « contremarque » du lexique ne cite que des symboles du standard X.13 "
     "(ActionERP_Contremarque_*), et le traducteur les rend")
def cas_contremarque():
    ligne = next((l for l in lire(LEXIQUE).splitlines() if l.startswith('| "contremarque" |')), "")
    assert ligne == '| "contremarque" | `gttmctm000.dhsp`, `gttmaction.dhsp` | `ActionERP_Contremarque_*` |', ligne
    s = traduire("je supprime une piece en contremarque et le lien reste")
    assert symboles(s, "contremarque") == ["ActionERP_Contremarque_*"], s.get("symbols_candidates")
    return "ActionERP_Contremarque_*"


@cas("Defaut ancien -- un symbole entre accents graves qui porte une virgule sort entier : "
     "« Give_ETS(Etab, code_etb) » est un symbole, pas deux")
def cas_symbole_a_virgule():
    s = traduire("je n'ai pas l'autorisation sur etablissement")
    sym = symboles(s, "autorisation sur etablissement")
    assert sym == ["Give_ETS(Etab, code_etb)", "G3_Protection(Conf)"], s.get("symbols_candidates")
    return "Give_ETS(Etab, code_etb)"


def objet_seul(ligne):
    """Les symboles qu'une ligne du lexique declare livres en objet seul : les spans entre accents graves qui
    suivent « objet seul : » dans la meme cellule, jusqu'au prochain `;`, `--` ou bord de cellule. Les autres
    symboles de la ligne restent confrontes au pack : une ligne qui melange source et objet n'echappe plus au
    controle."""
    out = set()
    for cellule in ligne.strip().strip("|").split("|"):
        for m in re.finditer(r"objet seul :(.*?)(?:;|--|$)", cellule):
            out.update(s.strip() for s in re.findall(r"`([^`]+)`", m.group(1)))
    return out


@cas("Defaut ancien -- l'exemption « objet seul » ne couvre que les symboles qu'elle nomme, pas la ligne entiere")
def cas_objet_seul():
    ligne = ('| "zz concept" (objet seul) | `Zz_Source_Livre`, `Zz_Mal_Ecrit` ; objet seul : `Zz_Objet_A`, '
             '`Zz_Objet_B` -- cf. P1 | `zz.dhsp` |')
    assert objet_seul(ligne) == {"Zz_Objet_A", "Zz_Objet_B"}, objet_seul(ligne)
    assert objet_seul('| "zz" (moteur, objet seul) | `Zz_A`, `Zz_B` | `zz.dhop` |') == set(), \
        "une mention « objet seul » hors du segment « objet seul : » exempte encore"
    marquees = [l for l in lire(LEXIQUE).splitlines() if l.startswith("|") and "objet seul" in l]
    assert marquees and all(objet_seul(l) for l in marquees if "objet seul :" in l), marquees
    return "%d ligne(s) du lexique portent un segment « objet seul : »" % sum("objet seul :" in l for l in marquees)


def cas_pack_lexique():
    """Chaque fichier source de programme cite par le lexique existe dans le pack (un joker doit y trouver au moins
    un fichier). Les dictionnaires (.dhsd) n'y sont pas confrontes : le dossier des sources du pack n'en porte
    aucun."""
    import fnmatch
    assert os.path.isdir(PACK), "DIVA_PACK_SOURCES ne designe pas un dossier : %s" % PACK
    presents = [n.lower() for n in os.listdir(PACK)]
    cites = sorted({m.group(1).lower() for m in re.finditer(r"`([\w*.-]+\.dhs[pqfie])(?::\d+(?:-\d+)?)?`",
                                                           lire(LEXIQUE), re.I)})
    absents = [c for c in cites if not fnmatch.filter(presents, c)]
    assert cites and not absents, "cites absents du pack %s : %s" % (PACK, absents)
    # Les SYMBOLES, tels que le traducteur du skill les lit, cherches sans la casse dans les fichiers de premier
    # niveau du pack (jetons : identifiants, chemins pointes et leurs prefixes). Ne sont pas a chercher, par leur
    # forme : un nom de fichier (controle ci-dessus), une abreviation de suffixe (`_Fini`), une commande (`grep ...`),
    # un fichier journal (`ferror.log`), et les symboles qu'une cellule declare « objet seul : » (livres sans
    # source) -- eux seuls : les autres symboles de la meme ligne restent confrontes au pack.
    import bisect
    from pathlib import Path
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("translate_keywords_pack", TRADUCTEUR)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    jeton = re.compile(r"[a-z_][a-z0-9_]*(?:\.[a-z_][a-z0-9_]*)*")
    jetons = set()
    for n in os.listdir(PACK):
        p = os.path.join(PACK, n)
        if os.path.isfile(p):
            with open(p, "rb") as f:
                for j in jeton.findall(f.read().decode("iso-8859-1").lower()):
                    jetons.add(j)
                    while "." in j:
                        j = j.rsplit(".", 1)[0]
                        jetons.add(j)
    tries = sorted(jetons)

    def present(coeur):
        if not re.search(r"[*<]", coeur):
            return coeur in jetons
        prefixe = re.split(r"[*<]", coeur, maxsplit=1)[0]
        motif = re.compile(re.sub(r"<[^>]*>", r"\\w+", re.escape(coeur).replace(r"\*", r"\w*")
                                  .replace(r"\<", "<").replace(r"\>", ">")) + "$")
        i = bisect.bisect_left(tries, prefixe)
        while i < len(tries) and tries[i].startswith(prefixe):
            if motif.match(tries[i]):
                return True
            i += 1
        return False

    lignes = lire(LEXIQUE).splitlines()
    # Exception justifiee, une seule : `ETS.ClNo` (symptome « numerotation impossible »). La colonne ETS.CLNO existe
    # dans la base X.13 (INFORMATION_SCHEMA.COLUMNS d'une base X.13), et le graphe du code X.13 montre le champ `ClNo`
    # (DictChamp gtfdd:clno) lu et ecrit par `Cli_Next_Numero` (gtpm000, ACCESSES_FIELD) -- programme protege, livre
    # compile seulement : aucune source du pack ne peut l'ecrire.
    exceptions = {"ETS.ClNo"}
    manquants, n_sym = set(), 0
    for e in mod.load_lexique(Path(LEXIQUE)):
        exemptes = objet_seul(lignes[e["line"] - 1])
        for s in e["symbols"]:
            s = s.strip()
            if s in exemptes:
                continue
            coeur = re.split(r"[( =]", s, maxsplit=1)[0]
            if (not s or s.startswith("_") or re.match(r"^\w+ ", s) or re.match(r"^[\w.-]+\.(dh\w{2}|log)\b", s, re.I)
                    or not re.match(r"^[\w<.*>]+$", coeur) or not re.search(r"[A-Za-z]", coeur)):
                continue
            n_sym += 1
            if s not in exceptions and not present(coeur.lower()):
                manquants.add("%s (ligne %d)" % (s, e["line"]))
    assert not manquants, "symboles du lexique absents du pack %s : %s" % (PACK, sorted(manquants))
    return "%d fichiers et %d symboles cites, tous presents" % (len(cites), n_sym)


def cas_pack_numerotation():
    """Les codes que P17 attribue aux fonctions de numerotation livrees en source sont ceux de leur en-tete."""
    assert os.path.isdir(PACK), "DIVA_PACK_SOURCES ne designe pas un dossier : %s" % PACK

    def codes(fichier, fonction):
        ls = open(os.path.join(PACK, fichier), "rb").read().decode("iso-8859-1").replace("\r\n", "\n").split("\n")
        i = next(k for k, l in enumerate(ls) if re.match(r"(?i)^\s*public\s+function[^;(]*\b%s\b" % fonction, l))
        out = []
        for s in ls[i + 1:i + 12]:
            if not s.strip().startswith(";") and s.strip():
                break
            m = re.match(r"^\s*;\s*=\s*(\d+)", s)
            if m:
                out.append(int(m.group(1)))
        return out
    attendu = {("gttmchktrsporder.dhsp", "TrspOrder_Next_Numero"): [0, 1, 2, 3],
               ("gttmchkarthisto.dhsp", "ArtHisto_Next_Numero"): [0, 1, 9],
               ("gttmchkbexent.dhsp", "BexEnt_Next_Numero"): [0, 1, 9],
               ("gttmchkcontratevt.dhsp", "ContratEvt_Next_Numero"): [0, 1, 9],
               ("dotmchkdoint.dhsp", "DoInt_Next_Numero"): [],
               ("a5tmchkmplmctx.dhsp", "Contextplm_Next_Numero"): []}
    ecarts = ["%s : %s" % (f, codes(*k)) for k, v in attendu.items() for f in [k[1]] if codes(*k) != v]
    assert not ecarts, "en-tetes non conformes a la page : %s" % ecarts
    p17 = plat(pattern(17))
    absentes = [k[1] for k in attendu if k[1] not in p17]
    assert not absentes, "fonctions non nommees par P17 : %s" % absentes
    return "%d fonctions, codes conformes" % len(attendu)


if PACK:
    CAS.append(("Pack -- chaque fichier et chaque symbole cite par le lexique existe dans le pack (DIVA_PACK_SOURCES)", cas_pack_lexique))
    CAS.append(("Pack -- les codes que P17 attribue aux fonctions de numerotation sont ceux de leur en-tete",
                cas_pack_numerotation))
else:
    NON_JOUES.append("deux cas confrontes au pack (lexique, en-tetes de numerotation) : DIVA_PACK_SOURCES non defini")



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
