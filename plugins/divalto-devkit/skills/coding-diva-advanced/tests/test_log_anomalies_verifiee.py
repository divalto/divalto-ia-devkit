#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests de coherence de la page du journal des anomalies.

RETEX #197.

Meme principe que les autres suites du skill : la verification est faite en amont par
l'orchestrateur et consignee dans `reference/keywords-verifies.json` ; la suite verifie
**hors ligne** que les pages et le releve concordent.

Particularite : la mesure n'a **pas** ete faite au graphe -- `diva-mcp` etait
indisponible. Elle a ete faite en lisant les fichiers de messages d'un pack standard avec le
skill `managing-diva-error-messages`. Le releve le dit, et le cas 1 verifie qu'il le dit.

Ce que les cas gardent :

- **Le mecanisme, pas seulement la convention.** « 9999 = texte libre » (#197).
  C'est vrai, et la mesure dit *pourquoi* : le libelle stocke pour 9999 vaut `$1`, un pur
  passe-plat. Une page qui garderait la convention en perdant le mecanisme redeviendrait une
  regle juste par correlation -- le cas 3 l'interdit.
- **9000 n'est pas une seconde valeur reservee.** La mesure montre que 9000 est un message
  catalogue ordinaire. Le cas 6 garde cette distinction, et le retrait de l'appel releve chez
  un partenaire qui avait souleve la question (non reproduit, il ne s'ecrit pas).
- **Deux exceptions mesurees** qui rendent la regle utilisable : le prefixe de `a5ferr`, et
  les deux fichiers sans 9999. Les taire donnerait une regle plus simple et fausse.
- **Rien de non confirme dans le tableau de preuve** (cas 1 et 8) : les parametres nommes sont
  mesures sur les appels du standard, le niveau et l'application d'une trace viennent d'un
  essai ; plus aucune ligne « NON verifie » ni « chez un partenaire ».
- **Le placement de la sonde, pas ses mots** (cas 12) : la consigne pose la sonde juste avant
  l'instruction d'ecriture, apres le `PreInsert`, et la double d'une sonde apres avec le code
  retour. Une consigne qui garderait ses mots mais placerait la sonde avant le bloc de
  preparation tombe.
- **Ce qu'une trace ecrit** (cas 13), **une trace exploitable** (cas 14) et le renvoi depuis
  `recordsql-advanced.md` (cas 15), chacun lu dans sa section.
- **`Log_Ano` sans prefixe** (cas 16) : l'alias du domaine, prouve par les `define` de l'include et
  compte a part (154 appels prefixes, 214 sans prefixe) ; l'exemple du rechargement est pris sans
  `Table_SaveData` / `Table_RestoreData`, et sa recherche, non livree, est prouvee par la recherche livree
  sur la meme table (cas 12, d'apres le releve ; cas 17 confronte ce releve au pack si DIVA_PACK_SOURCES).

Lancer :
    py coding-diva-advanced/tests/run_all.py
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from _communs import bloc as bloc_de, lire, lire_si, nu, plat, section  # noqa: E402  (helpers partages, cf. _communs.py)

SKILL = os.path.abspath(os.path.join(HERE, ".."))
SKILLS = os.path.abspath(os.path.join(SKILL, ".."))
PAGE = os.path.join(SKILL, "reference", "log-anomalies.md")
RELEVE = os.path.join(SKILL, "reference", "keywords-verifies.json")
SKILL_MD = os.path.join(SKILL, "SKILL.md")
PAGE_ERRS = os.path.join(SKILLS, "managing-diva-error-messages", "SKILL.md")
PAGE_RSQL = os.path.join(SKILL, "reference", "recordsql-advanced.md")
PAGE_LECTURE = os.path.join(SKILLS, "querying-client-sql", "reference", "livre-de-bord.md")
TITRE_SONDE = "## Tracer une ecriture : ou poser la sonde"

# Pages gardees par le controle structurel (cas 10).
PAGES_DU_LOT = (PAGE, PAGE_ERRS)

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def bloc():
    return json.loads(lire(RELEVE))["mesures_graphe"]["log_ano"]


# --------------------------------------------------------------------------

@cas("1. Le releve porte le bloc log_ano, date, et DIT qu'il ne vient pas du graphe")
def cas1():
    """Une mesure faite autrement que d'habitude doit le declarer.

    Toutes les autres mesures du releve viennent du graphe. Celle-ci vient de la lecture
    des fichiers de messages. Laisser croire a une interrogation du graphe rendrait la
    provenance fausse, et la reserve invisible.
    """
    b = bloc()
    assert re.match(r"^\d{4}-\d{2}-\d{2}$", b.get("date", "")), "bloc sans date"
    assert b.get("_page") == "log-anomalies.md", "le bloc doit dire quelle page il fonde"
    assert "pas au graphe" in b.get("_note", ""), (
        "la provenance doit etre explicite : ce n'est pas une mesure au graphe")
    assert b.get("niveau") == "mesure", "niveau de preuve manquant"
    # Rien de non confirme dans un fichier livre : ce qui venait du seul retour partenaire (le
    # nom `applic`, la liste des parametres) est desormais MESURE sur les appels du standard, et
    # la reserve sort du releve au lieu d'y rester a cote de sa mesure.
    assert "non_verifie" not in b, (
        "le bloc log_ano porte encore une reserve non verifiee : mesurer ou retirer")
    a = b.get("appels_du_standard") or {}
    assert a.get("niveau") == "mesure" and re.match(r"^\d{4}-\d{2}-\d{2}$", a.get("date", "")), (
        "les parametres des appels du standard doivent etre une mesure datee")
    assert a.get("parametres_nommes") and a.get("nivalerte_passe") == 0, (
        "le releve doit dire quels parametres nommes le standard passe, et qu'aucun n'est nivalerte")
    assert "136 nivalerte" in a.get("_note", ""), (
        "le zero doit dire que le parseur sait voir le parametre (temoin Mes_Alert / Log_Icp)")
    e = b.get("essai_ecriture") or {}
    assert e.get("niveau") == "essai" and e.get("NIVALERTE") == 2, (
        "le niveau d'une trace sans parametre nomme vient d'un essai : le releve doit le dire")
    return "bloc date au %s, provenance declaree, aucune reserve non verifiee" % b["date"]


@cas("2. L'interdit MZ.Dos porte son contre-exemple, sa forme correcte, et le fait que ca COMPILE")
def cas2():
    """Le defaut signale par #197 a ete commis en generant du code.

    Une page qui dirait seulement « le 1er parametre est un numero » n'empecherait rien :
    c'est le contre-exemple nomme, et le fait que l'erreur passe la compilation, qui
    rendent la regle memorable.
    """
    t = nu(plat(PAGE))
    assert "JAMAIS MZ.Dos" in t, "l'interdit doit etre enonce, pas seulement suggere"
    assert "G3_Log_Ano(MZ.Dos" in t, "montrer la forme FAUSSE"
    assert "G3_Log_Ano(9999" in t, "montrer la forme JUSTE a cote"
    assert "compile" in t, "dire que l'erreur passe la compilation"
    assert "variable de contexte metier" in t, (
        "generaliser : ce n'est pas seulement MZ.Dos qui est interdit")
    return "interdit, contre-exemple, forme juste, silence du compilateur"


@cas("3. 9999 est explique par son MECANISME, pas donne comme une convention")
def cas3():
    """Le coeur de la page.

    « 9999 = texte libre » est une regle juste par usage. Le libelle `$1` en est la CAUSE :
    le message affiche est le parametre. Perdre cette phrase, c'est reperdre la difference
    entre une correlation et un mecanisme.
    """
    t = nu(plat(PAGE))
    assert "$1" in t, "le libelle qui explique tout doit figurer"
    assert "passe-plat" in t, "nommer ce que fait ce libelle"
    assert "concue pour ca" in t or "concue pour cela" in t, (
        "dire que ce n'est PAS une convention arbitraire")
    b = bloc()
    assert "passe-plat" in b.get("mecanisme", ""), (
        "le releve doit porter le meme mecanisme que la page")
    return "mecanisme ecrit des deux cotes"


@cas("4. Les chiffres de la page concordent avec le releve")
def cas4():
    """Chaque chiffre est ancre a SA phrase, pas cherche dans toute la page.

    Tester `str(n) in texte` ne suffit pas. C'est un test de **sous-chaine** : il
    reste vrai quand le chiffre subsiste ailleurs -- dans une autre phrase, ou meme cache
    a l'interieur d'un nombre plus long. Le harnais de mutation l'a montre : changer
    « 11 portent 9999 » en « 12 portent » laissait le cas passer. Un chiffre doit donc
    etre confronte a l'affirmation qu'il fonde.
    """
    b = bloc()
    t = nu(plat(PAGE))
    total = b["fichiers_xxferr_du_pack"]
    avec = b["portant_le_code_9999"]
    exact = b["libelle_9999_exactement_dollar1"]
    sans = total - avec

    phrases = [
        ("sur les %d fichiers de messages" % total, "le total du pack"),
        ("sur les %d fichiers de messages qui portent" % avec, "le nombre portant 9999"),
        ("%d valent exactement" % exact, "le nombre au libelle exact"),
        ("%d ne portent pas" % sans, "le nombre sans 9999"),
    ]
    for phrase, libelle in phrases:
        assert phrase.lower() in t.lower(), (
            "%s : la page ne porte pas la phrase %r -- un chiffre qui n'est pas rattache "
            "a son affirmation ne prouve rien" % (libelle, phrase))

    assert sans == len(b["sans_le_code_9999"]), (
        "le releve se contredit : %d manquants annonces, %d nommes"
        % (sans, len(b["sans_le_code_9999"])))
    return "%d fichiers, %d avec 9999, %d au libelle exact, %d sans -- chacun dans sa phrase" % (
        total, avec, exact, sans)


@cas("5. L'exception du socle est ecrite avec son EFFET, pas seulement signalee")
def cas5():
    """Signaler « a5ferr differe » n'aide personne.

    Ce qui compte est le resultat concret : le texte sort prefixe. C'est la seule forme qui
    permet au lecteur de decider s'il s'en moque ou pas.
    """
    t = nu(plat(PAGE))
    b = bloc()
    assert "a5ferr" in t, "nommer le fichier concerne"
    assert "Erreur $1" in t, "donner le libelle qui differe"
    assert "Erreur Traitement termine" in t or "ecrit Erreur" in t, (
        "montrer l'EFFET sur un appel reel")
    assert "a5ferr" in b.get("exception", ""), "le releve doit porter la meme exception"
    return "exception nommee, effet montre"


@cas("6. 9000 est traite comme un code catalogue, pas comme une 2e valeur reservee")
def cas6():
    """9000 est un message catalogue ordinaire (mesure), pas une seconde valeur reservee. Le cas garde
    la distinction : sans elle, un lecteur pourrait reintroduire 9000 comme « autre facon d'ecrire
    libre ». L'appel releve chez un partenaire qui avait souleve la question ne s'ecrit pas.
    """
    t = nu(plat(PAGE))
    b = bloc()
    assert "9000" in t, "le code temoin doit figurer"
    assert "Fichier $2 absent" in t, "donner son libelle reel"
    assert "n'ecrit donc pas ce texte" in t or "n'ecrit donc" in t, (
        "dire la consequence : passer 9000 avec un texte n'ecrit pas ce texte")
    temoin = b.get("code_catalogue_temoin", "")
    assert "seconde valeur reservee" in temoin, "le releve doit dire que 9000 n'est pas une valeur reservee"
    for retire in ("chez un partenaire", "R3_Log_Ano(9000", "contre-observation"):
        assert retire not in temoin, "observation de partenaire revenue au releve : %r" % retire
    return "9000 documente comme code ordinaire, sans l'observation du partenaire"


@cas("7. La page donne le moyen de VERIFIER, et nomme le skill qui le porte")
def cas7():
    t = nu(plat(PAGE))
    assert "managing-diva-error-messages" in t, "nommer le skill proprietaire des codes"
    assert "--check" in t, "donner la commande, pas seulement l'intention"
    assert "found" in t and "message" in t, (
        "dire ce que la reponse contient -- c'est le libelle qui tranche")
    cible = os.path.join(SKILLS, "managing-diva-error-messages", "SKILL.md")
    assert os.path.isfile(cible), "le skill cite n'existe pas : %s" % cible
    return "commande donnee, skill existant"


@cas("8. Le tableau de preuve ne porte que du mesure ou de l'essaye, et ses chiffres sont ceux du releve")
def cas8():
    """Rien de non confirme dans un fichier livre.

    Defaut ancien : le tableau gardait deux lignes venues d'ailleurs que d'une mesure : une
    « corroboree par un appel releve chez un partenaire », une « NON verifiee ». Les parametres se
    mesurent sur les appels du standard : chaque ligne dit maintenant comment elle est etablie,
    et les chiffres sont confrontes au releve, chacun dans SA ligne.
    """
    sec = section(lire(PAGE), "## Niveaux de preuve")
    assert sec, "section « Niveaux de preuve » absente"
    lignes = [nu(l) for l in sec.splitlines() if l.startswith("|") and not l.startswith("|---")][1:]
    assert lignes, "tableau de preuve vide"
    for l in lignes:
        bas = l.lower()
        assert not re.search(r"non\s+verifi|chez un partenaire|corrobor|retour partenaire", bas), (
            "ligne non confirmee dans le tableau de preuve : %s" % l)
        assert re.search(r"\b(mesure|essai)\b", bas), "ligne sans provenance mesuree ou essayee : %s" % l
    a = bloc()["appels_du_standard"]
    p = a["parametres_nommes"]
    params = next((l for l in lignes if "Parametres nommes" in l), "")
    for nom, n in p.items():
        assert re.search(r"%s (\(%d appels\)|\(%d\))" % (nom, n, n), params), (
            "le compte de %s (%d) n'est pas dans la ligne des parametres nommes : %r" % (nom, n, params))
    assert "%d appels" % a["appels"] in params and "aucun nivalerte" in params, (
        "la ligne des parametres doit dire sur combien d'appels, et qu'aucun ne passe nivalerte")
    premier = next((l for l in lignes if "1er parametre" in l), "")
    assert "%d des %d appels" % (a["premier_parametre_litteral_numerique"], a["avec_parametre_positionnel"]) in premier, (
        "la ligne du 1er parametre ne porte pas la mesure du releve : %r" % premier)
    s = bloc()["sonde"]
    assert "%s PreInsert sur %s" % (milliers(s["preinsert_qui_reecrivent_un_champ"]),
                                    milliers(s["preinsert_lus"])) in " ".join(lignes), (
        "la ligne de la sonde ne porte pas le compte des PreInsert du releve")
    return "%d lignes, toutes mesurees ou essayees ; parametres %s" % (len(lignes), p)


@cas("9. managing-diva-error-messages porte la reciproque, et ses chiffres concordent")
def cas9():
    """La correction touche deux skills ; celui qui possede les codes doit le savoir.

    Sans cette section, un lecteur du skill des messages ne saurait pas que 9999 a un
    consommateur, ni pourquoi son libelle est un simple `$1`.
    """
    t = nu(plat(PAGE_ERRS))
    b = bloc()
    assert "Log_Ano" in t, "la reciproque doit nommer les fonctions consommatrices"
    assert "9999" in t and "$1" in t, "et porter le mecanisme"
    assert "coding-diva-advanced" in t, "renvoyer vers la page qui detaille"
    assert "log-anomalies.md" in t, "et la nommer"
    # Meme discipline qu'au cas 4 : le chiffre est confronte a SA phrase. Un `str(n) in t`
    # reste vrai quand le nombre subsiste ailleurs -- c'est ce qui laissait ce cas passer
    # sur une page mutee.
    for phrase, libelle in (
            ("sur les %d" % b["fichiers_xxferr_du_pack"], "total du pack"),
            ("%d portent" % b["portant_le_code_9999"], "nombre portant 9999"),
            ("dont %d avec exactement" % b["libelle_9999_exactement_dollar1"],
             "nombre au libelle exact")):
        assert phrase.lower() in t.lower(), (
            "%s : la page reciproque ne porte pas %r -- deux pages qui citent la meme "
            "mesure doivent citer les memes chiffres" % (libelle, phrase))
    return "reciproque presente, 3 chiffres ancres a leur phrase"


@cas("10. Aucune trace de poste ni d'identite dans les pages du journal des anomalies")
def cas10():
    """Controle STRUCTUREL, volontairement pas une liste noire.

    Ces tests sont distribues avec le skill : y ecrire les noms qu'on veut proteger
    reviendrait a les publier. On interdit donc les FORMES par lesquelles ils arrivent.
    La mesure a ete faite sur un pack reel d'un poste -- c'est exactement la
    situation ou un chemin absolu se glisse.
    """
    motifs = [
        (r"[A-Za-z]:[\\/]", "chemin absolu Windows"),
        (r"\\\\[A-Za-z0-9]", "chemin UNC"),
        (r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "adresse mail"),
    ]
    trouves = []
    for page in PAGES_DU_LOT:
        texte = lire(page)
        for motif, libelle in motifs:
            for m in re.finditer(motif, texte):
                trouves.append("%s : %s %r" % (os.path.basename(page), libelle, m.group(0)))
    assert not trouves, "\n         ".join(trouves)
    return "%d pages, %d formes interdites, 0 occurrence" % (len(PAGES_DU_LOT), len(motifs))


@cas("11. La page est atteignable depuis le SKILL.md")
def cas11():
    t = lire(SKILL_MD)
    assert "log-anomalies.md" in t, (
        "une page que le sommaire ne cite pas n'existe pas pour le lecteur")
    base = os.path.dirname(PAGE)
    casses = [c for c in re.findall(r"\]\(([^)#]+\.md)\)", lire(PAGE))
              if not os.path.isfile(os.path.normpath(os.path.join(base, c)))]
    assert not casses, "lien(s) casse(s) dans la page : %s" % casses
    return "citee par le sommaire, liens resolus"


def milliers(n):
    return "{:,}".format(n).replace(",", " ")


def item(sec, numero):
    """L'element numerote `numero.` de la section, aplati et sans emphase ; '' s'il n'existe pas."""
    return nu(bloc_de(sec, "%d." % numero))


@cas("12. La sonde se pose juste avant l'instruction d'ecriture, apres le PreInsert, doublee d'une sonde apres")
def cas12():
    """Le PLACEMENT, pas les mots.

    Une consigne qui garderait « sonde », « ecriture » et « code retour » mais poserait la sonde
    avant le bloc de preparation -- la ou le retour vecu l'avait mise, 69 lignes avant l'ecriture --
    redirait le defaut. Le cas lit donc chaque etape dans SON element de liste : l'element 1 place
    la sonde, l'element 2 la double, l'element 3 recuse la sonde du bloc de preparation.
    """
    sec = section(lire_si(PAGE), TITRE_SONDE)
    assert sec, "section %r absente" % TITRE_SONDE
    un, deux, trois = item(sec, 1), item(sec, 2), item(sec, 3)
    assert re.search(r"juste avant l'instruction d'ecriture", un), (
        "l'element 1 ne place pas la sonde juste avant l'instruction d'ecriture : %r" % un[:200])
    assert re.search(r"apres le PreInsert", un), "l'element 1 ne place pas la sonde apres le PreInsert : %r" % un[:200]
    assert not re.search(r"avant (le|la|les) (bloc|preparation|PreInsert)", un), (
        "l'element 1 place la sonde avant la preparation ou avant le PreInsert : %r" % un[:200])
    assert re.search(r"\bapres\b[^.;]*\becriture\b", deux) and "code retour" in deux, (
        "l'element 2 ne double pas la sonde d'une sonde apres l'ecriture avec le code retour : %r" % deux[:200])
    assert "bloc de preparation" in trois and "ne prouve rien" in trois, (
        "l'element 3 ne dit pas qu'une sonde du bloc de preparation ne prouve rien : %r" % trois[:200])
    t = nu(plat(PAGE))
    s = bloc()["sonde"]
    phrase = "%s des %s Initialize_<T>_PreInsert" % (milliers(s["preinsert_qui_reecrivent_un_champ"]),
                                                    milliers(s["preinsert_lus"]))
    assert phrase in t, "le compte des PreInsert n'est pas dans sa phrase : %r" % phrase
    assert "Initialize_modelart_PreInsert" in t and "Initialize_art_CE" in t, (
        "dire le PreInsert qui appelle le _CE d'une autre table (la methode du compte)")
    # L'exemple est pris sans Table_SaveData / Table_RestoreData autour de la recherche : ces deux
    # instructions, d'effet non documente, pourraient defaire ce que l'exemple montre.
    # Le FAIT, tel que le releve le consigne (et que le cas 17 confronte au pack quand il est fourni) : la
    # recherche de l'exemple n'est pas livree ; le rechargement se prouve par la recherche livree sur la meme
    # table et la meme instance. La page doit dire l'un et citer l'autre.
    f = bloc()["sonde"]["forme_du_rechargement"]
    tem = f["temoin_livre"]
    for forme in (f["source"], f["routine"], f["preparation"], f["recherche"], f["ecriture"],
                  tem["fichier"], tem["definition"], tem["fin"]):
        assert forme in t, "la forme lue au standard n'est pas citee : %s" % forme
    instance = f["recordsql"].split()[-1]
    assert "(%s," % instance in f["recherche"] and tem["definition"].split("(&", 1)[1].startswith(instance) and (
        "(%s)" % instance) in tem["fin"], "le temoin ne porte pas l'instance de l'exemple (%s)" % instance
    if f["recherche_definie_dans_les_sources"] is False:
        nom = f["recherche"].split()[0]
        assert "%s n'est defini dans aucune source du pack" % nom in t, (
            "la recherche de l'exemple n'est pas livree : la page doit le dire")
    for absent in ("Table_saveData", "Table_SaveData", "Table_RestoreData", "Update_Donnees_ARBOTIERS",
                   "Seek_PrevisionPDP", "Une recherche Seek_ du standard"):
        assert absent not in t, "exemple ou generalisation non portee par la mesure : %s" % absent
    return "placement lu element par element ; %s ; exemple et temoin livre cites" % phrase


@cas("13. Ce qu'une trace ecrit : niveau, application et numero de l'essai, aucun nivalerte au standard")
def cas13():
    """Le niveau d'une trace est celui de l'essai, pas une supposition.

    C'est ce fait qui montre qu'un filtre de lecture sur les niveaux 1 et 3 cachait les traces du
    developpeur. Chaque valeur est lue sur sa ligne de table et confrontee au releve.
    """
    sec = section(lire_si(PAGE), "## Ce qu'une trace ecrit dans le livre de bord")
    assert sec, "section « Ce qu'une trace ecrit dans le livre de bord » absente"
    e = bloc()["essai_ecriture"]
    for col in ("NIVALERTE", "APPLIC", "ERRNUM"):
        ligne = nu(bloc_de(sec, "| `%s`" % col))
        assert ligne and ("| %s |" % e[col]) in ligne, (
            "la ligne %s ne porte pas la valeur de l'essai (%s) : %r" % (col, e[col], ligne))
    p = nu(" ".join(sec.split()))
    assert "essai" in p, "dire que les valeurs viennent d'un essai"
    a = bloc()["appels_du_standard"]
    assert "sur ses %d appels" % a["appels"] in p and "aucun n'est nivalerte" in p, (
        "dire qu'aucun des appels du standard ne passe de niveau, avec leur nombre")
    assert a["appels_avec_prefixe"] + a["appels_sans_prefixe"] == a["appels"], "le releve se contredit"
    assert "%d de <XX>_Log_Ano, %d de l'alias Log_Ano" % (a["appels_avec_prefixe"], a["appels_sans_prefixe"]) in p, (
        "separer les appels avec prefixe et l'alias sans prefixe, comptes du releve")
    assert "sans filtre de niveau" in p and "querying-client-sql" in p and "reference/livre-de-bord.md" in p, (
        "renvoyer a la lecture sans filtre de niveau (querying-client-sql, livre-de-bord.md)")
    assert os.path.isfile(PAGE_LECTURE), "la page de lecture citee n'existe pas : %s" % PAGE_LECTURE
    return "NIVALERTE %s, APPLIC %s, ERRNUM %s ; %d appels sans nivalerte" % (
        e["NIVALERTE"], e["APPLIC"], e["ERRNUM"], a["appels"])


@cas("16. Log_Ano sans prefixe est dit : l'alias du domaine, sa preuve (le define de l'include) et ses comptes")
def cas16():
    """214 des 368 appels du standard s'ecrivent `Log_Ano`, sans prefixe. La page qui ne connaissait que
    les fonctions prefixees ne disait pas ce que c'est ; le releve l'appelait « alias » sans preuve. La
    preuve est mesuree : 40 `define Log_Ano = <XX>_Log_Ano`, et aucune source appelante sans l'un d'eux
    dans ses includes."""
    t = nu(plat(PAGE))
    al = bloc()["appels_du_standard"]["alias_sans_prefixe"]
    assert al["sources_appelantes_sans_define_inclus"] == 0, "le releve ne prouve pas l'alias"
    assert "define Log_Ano = G3_Log_Ano" in t and "gttc000.dhsp" in t, "citer le define de l'include du domaine"
    phrase = "%d sources portent un tel define, et les %d sources qui appellent Log_Ano sans prefixe en incluent toutes un" % (
        al["define_sources"], al["sources_appelantes"])
    assert phrase in t, "la phrase de la preuve ne porte pas les comptes du releve : %r" % phrase
    return "alias prouve : %d define, %d sources appelantes" % (al["define_sources"], al["sources_appelantes"])


@cas("14. Une trace exploitable : prefixe, une trace par sortie avec le code retour, renvoi a la lecture")
def cas14():
    sec = section(lire_si(PAGE), "## Ecrire une trace exploitable")
    assert sec, "section « Ecrire une trace exploitable » absente"
    p = nu(" ".join(sec.split()))
    assert re.search(r"prefixe propre au developpement", p), "le prefixe propre au developpement manque"
    assert "sensible a la casse" in p, "dire que le filtre par prefixe est sensible a la casse"
    assert "Une trace par sortie" in p and "echecs compris" in p and "code retour" in p, (
        "une trace par sortie, echecs compris, avec le code retour")
    assert "querying-client-sql" in p and "reference/livre-de-bord.md" in p, "renvoi a la page de lecture"
    assert os.path.isfile(PAGE_LECTURE), "la page de lecture citee n'existe pas : %s" % PAGE_LECTURE
    return "prefixe, sorties tracees, renvoi resolu"


@cas("15. recordsql-advanced.md renvoie, depuis « Qui partage l'instance », a la section de la sonde")
def cas15():
    sec = lire(PAGE_RSQL)
    i = sec.find("**Qui partage l'instance.**")
    j = sec.find("**La regle** : un traitement qui pose ses propres conditions", i)
    assert i >= 0 and j > i, "le passage « Qui partage l'instance » ... « La regle » est introuvable"
    passage = nu(" ".join(sec[i:j].split()))
    titre = TITRE_SONDE[3:]
    assert "[log-anomalies.md](log-anomalies.md)" in passage and titre in passage, (
        "le passage ne renvoie pas a log-anomalies.md, section %r" % titre)
    assert TITRE_SONDE in lire_si(PAGE), "la section citee n'existe pas dans log-anomalies.md"
    return "renvoi present, section citee existante"


# Le cas 17 confronte le releve de l'exemple au pack de sources reel, s'il est fourni : variable
# `DIVA_PACK_SOURCES` (le repertoire `Sources` d'un pack X.13). Sans elle il n'est pas joue, la sortie le
# dit, et il n'entre pas dans le compte.
PACK = os.environ.get("DIVA_PACK_SOURCES", "")
TITRE_PACK = "17. L'exemple du rechargement, confronte au pack fourni (DIVA_PACK_SOURCES)"


def cas17():
    assert os.path.isdir(PACK), "DIVA_PACK_SOURCES ne designe pas un dossier : %s" % PACK
    f = bloc()["sonde"]["forme_du_rechargement"]
    tem = f["temoin_livre"]
    sources = sorted(n for n in os.listdir(PACK) if n.lower().endswith((".dhsp", ".dhsf", ".dhsi", ".dhsq")))
    par_nom = {n.lower(): n for n in sources}

    def texte(nom):
        return open(os.path.join(PACK, par_nom[nom.lower()]), "rb").read().decode("latin-1").replace("\r\n", "\n")

    def replie(s):
        return " ".join(s.split())

    a, b = (int(x) for x in f["lignes"].split("-"))
    lignes = texte(f["source"]).split("\n")
    assert re.match(r"(?i)\s*public\s+procedure\s+%s\b" % f["routine"], lignes[a - 1]), "routine absente l.%d" % a
    corps = replie("\n".join(lignes[a - 1:b]))
    rangs = [corps.find(replie(x)) for x in (f["preparation"], f["recherche"], f["ecriture"])]
    assert -1 not in rangs and rangs == sorted(rangs), "preparation, recherche, ecriture : %r" % rangs
    assert not re.search(r"(?i)table_(save|restore)data", corps), "Table_SaveData / RestoreData dans la procedure"
    nom = f["recherche"].split()[0]
    definitions, occurrences = 0, 0
    for n in sources:
        t = texte(n)
        occurrences += len(re.findall(r"(?i)\b%s\b" % nom, t))
        definitions += len(re.findall(r"(?im)^\s*(?:public\s+)?(?:function|procedure)\b[^;\n]*\b%s\s*\(" % nom, t))
    assert (definitions > 0) == f["recherche_definie_dans_les_sources"], "%s : %d definition(s)" % (nom, definitions)
    t = texte(tem["fichier"]).split("\n")
    a2, b2 = (int(x) for x in tem["lignes"].split("-"))
    bloc_t = replie("\n".join(t[a2 - 1:b2]))
    assert replie(tem["definition"]).lower() in bloc_t.lower(), "definition du temoin absente l.%d-%d" % (a2, b2)
    assert bloc_t.rstrip().endswith("FReturn (%s)" % tem["fin"]), "le temoin ne finit pas par %s" % tem["fin"]
    rsql, inst = f["recordsql"].split()
    assert re.search(r"(?i)recordsql\s+[\"']%s[\"']\s+%s\b" % (re.escape(rsql), inst), texte(f["source"])), (
        "l'exemple ne declare pas %s %s" % (rsql, inst))
    return "%s l.%d-%d lu ; %s : %d occurrence(s), %d definition ; temoin %s l.%d-%d" % (
        f["source"], a, b, nom, occurrences, definitions, tem["fichier"], a2, b2)


if PACK:
    CAS.append((TITRE_PACK, cas17))


# --------------------------------------------------------------------------

def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    if not PACK:
        print("  (non joue) %s : DIVA_PACK_SOURCES non defini" % TITRE_PACK)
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
