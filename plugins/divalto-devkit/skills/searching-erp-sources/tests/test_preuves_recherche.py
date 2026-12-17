#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ce qu'une recherche dans les sources ne prouve pas -- la section du SKILL.md et ses outils.

Cinq retours terrain, une seule racine : une recherche de surface prise pour une preuve.

- #453 : une ligne (un commentaire `; = K_RETURN`) lue dans une AUTRE procedure du meme fichier,
  appliquee au comportement etudie ; et le snippet de l'outil debordait lui-meme sur la procedure
  voisine (11,3 % des lignes du standard X.13 avant correction).
- #640 : un `grep` sensible a la casse sur un libelle de Ping : zero resultat, puis « jamais emis ».
- #636 : un sigle (`TNT`) repris sans etre resolu a fonde une decision de perimetre.
- #830 : des symboles declares dans un objet compile ou un include, introuvables par un grep des
  sources, pris pour inexistants (le cas de l'outil est dans `test_extract_dhop_protos.py`, cas 12).
- #834 : un champ lu d'apres son nom et le commentaire de son `Define`, pas d'apres sa declaration.

Regles gardees ici :
- toute citation de code -- reponse courte a un collegue comprise -- nomme sa procedure (#453) ;
- la casse ne joue pas : `Ping("GT612")` est lu par `PingReceive("gt612")` (#640) ;
- un ecran Telnet n'entre dans une analyse que sur demande explicite du collaborateur, et ne se
  presente pas comme une piste a trancher ; le sigle se resout d'abord (#636) ;
- pas d'includes « de socle » recommandes : l'outil se donne, a employer sur besoin (#830) ;
- une regle ecrite suffit pour lire un champ -- et la regle du partenaire « Nature 1,0, donc pas un
  compteur » n'est pas ecrite : elle est fausse (`NbEx`, `1,0`, est le compteur) (#834).
Les trois regles negatives sont tenues par des gardes a LISTE FERMEE de phrases relues (meme
conception que `coding-diva-advanced/tests/test_contrat_condition.py`), jamais par une regex de
negation. Et un defaut ancien : la description du skill ne portait pas le declencheur « avant de
conclure qu'un symbole n'existe pas, n'est jamais emis ou jamais appele ».

Fichiers DIVA fabriques en ISO-8859-1 + CRLF, noms neutres, dans un repertoire temporaire supprime.

Lancer :
    py searching-erp-sources/tests/test_preuves_recherche.py
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
RACINE_SKILLS = os.path.dirname(SKILL)
SKILL_MD = os.path.join(SKILL, "SKILL.md")
SCRIPTS = os.path.join(SKILL, "scripts")
TITRE = "## Ce qu'une recherche dans les sources ne prouve pas"
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(chemin):
    return io.open(chemin, encoding="utf-8").read()


def sans_accents(t):
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def plat(t):
    """Texte aplati, sans emphase, sans accents graves, sans accents, en minuscules."""
    t = re.sub(r"\n[ \t]*>", "\n", t)
    return " ".join(sans_accents(re.sub(r"[*`]", "", t)).lower().split())


def section(texte, titre):
    ls = texte.splitlines()
    for i, l in enumerate(ls):
        if l.strip().startswith(titre):
            out = [l]
            for s in ls[i + 1:]:
                if s.startswith("## "):
                    break
                out.append(s)
            return "\n".join(out)
    return ""


def bloc(texte, debut):
    """Le paragraphe (ou la puce) qui commence par `debut`, avec ses lignes de suite ; '' sinon.
    Le debut se compare sans les accents : un titre accentue (« écran », « défaut ») reste trouve."""
    ls = texte.splitlines()
    for i, l in enumerate(ls):
        if sans_accents(l.lstrip()).startswith(sans_accents(debut)):
            out = [l.strip()]
            puce = l.lstrip().startswith("- ")
            for s in ls[i + 1:]:
                st = s.strip()
                if not st or st.startswith(("#", "|", "```", ">", "- ")):
                    break
                out.append(st)
            return " ".join(out)
    return ""


def page():
    return section(lire(SKILL_MD), TITRE)


def contient(texte, *attendus):
    t = plat(texte)
    manque = [a for a in attendus if plat(a) not in t]
    assert not manque, "absent : %s" % manque


def ecrire_diva(chemin, lignes):
    with open(chemin, "wb") as f:
        f.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))


def lancer(script, *args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, "-B", os.path.join(SCRIPTS, script)] + list(args),
                       capture_output=True, env=env, timeout=120)
    return r.returncode, r.stdout.decode("utf-8", "replace")


# --- gardes : des listes FERMEES de phrases relues ------------------------------------------------
# Une phrase des pages du plugin (tous les .md des skills hors tests/, et instructions/) que son
# declencheur ramasse doit etre l'une des phrases RELUES de ce declencheur, sous sa forme normalisee ;
# toute autre est refusee, fausse ou juste : elle se fait relire, puis s'ajoute a la liste. Une phrase
# relue disparue des pages est refusee aussi. Unite : la phrase (lignes de suite recollees, coupure
# aux points) ; une ligne de table, cellule par cellule, precedee de sa premiere cellule.
# Normalisation : emphase, accents graves et accents retires, minuscules, marque de puce, de numero
# ou de citation retiree, blancs ramenes a une espace, ponctuation finale retiree.
# Limite : la garde lit par phrase. Une affirmation repartie sur deux phrases, ou qui designe la chose
# sans la nommer (un pronom), n'est pas vue. Pages non lues : tests/, evals.json, gabarits, code des
# scripts. Et la relecture reste humaine : la liste oblige a relire, elle ne prouve pas qu'une phrase
# relue est juste.
def telnet(m):
    """Un ecran Telnet et un perimetre : il n'entre que sur demande, jamais comme piste a trancher."""
    return bool(re.search(r"\btelnet\b|\btnt\b|\btnt_|douchette", m)
                and re.search(r"perimetre|\bpiste|analyse|ecart|hors[- ]?scope|hors sujet|inclu|trancher", m))


def socle(m):
    """Des includes a poser d'office : la decision est de n'en recommander aucun. La directive
    `Include`, ou le verbe francais quand la phrase nomme un fichier `.dhsp` (« inclure toujours
    le filtre », « inclut le socle audit » ne parlent pas d'un include)."""
    return bool((re.search(r"\bincludes?\b", m) or (re.search(r"\binclu\w*", m) and ".dhsp" in m))
                and re.search(r"\bsocle\b|systemati|d'office|toujours", m))


def nature_1_0(m):
    """La Nature `1,0` et ce que le champ compte : la Nature seule ne le dit pas."""
    return bool(re.search(r"(?<![\d,])1,0(?![\d,])", m)
                and re.search(r"compteur|\bnombre\b|oui/non|oui ou non|boolee?n|indicateur|quantite|flag", m))


DECLENCHEURS = {"telnet": telnet, "socle": socle, "nature_1_0": nature_1_0}

# Chaque phrase relue, et pourquoi elle tient.
RELUES = {
    "telnet": {
        # la regle de la section : hors analyse sauf demande, jamais une piste a trancher
        "un ecran telnet n'entre pas dans une analyse par defaut",
        "une fonction s'utilise sans douchette : un ecran telnet (un style tnt_ ou un enregistrement a5tnt ; "
        "terminal 17x40 ou 22x40) n'entre dans une analyse que si le collaborateur le demande explicitement, "
        "et il ne se presente pas comme une piste a trancher",
        "ce qui l'ecarte est telnet, le sigle une fois resolu -- jamais le sigle seul",
        # le CP3 d'analyzing-diva-request renvoie a la section, meme regle
        "pistes ecartees et pourquoi (hors-scope) -- jamais sur un sigle non resolu ; un ecran telnet "
        "n'entre que sur demande du collaborateur : searching-erp-sources, \"ce qu'une recherche dans les "
        "sources ne prouve pas\"",
        # E19 ne juge pas l'ecran Telnet : meme perimetre, sur demande seulement
        "hors perimetre : l'ecran telnet",
        "ces tailles sont celles d'un ecran pc, et le format telnet est hors perimetre par defaut : on ne "
        "s'y attaque que sur demande explicite",
        "l'ecran telnet (un style tnt_ ou un enregistrement a5tnt ; un terminal radio : 17x40 ou 22x40 au "
        "standard x.13) n'est pas couvert : format hors perimetre par defaut, traite seulement sur demande "
        "explicite ; le linter (regle e19) ne le juge pas",
    },
    "socle": {
        # zdiva : le compilateur l'integre d'office en tete de chaque source, aucun include a ecrire -- l'inverse
        # d'un include de socle (documentation, page « Zdiva », « ZDIVA est
        # automatiquement integre en tete de vos programmes par le compilateur Diva » ; 0 masque du standard
        # X.13 sur 2 438 n'ecrit d'Include de zdiva)
        "constantes an_ et av_ definies dans zdiva, integre d'office par le compilateur (aucun include a "
        "ecrire)",
        "constantes definies dans zdiva, que le compilateur integre d'office en tete de chaque source -- "
        "aucun include a ecrire (documentation divalto, page « zdiva »)",
        "seule exception : zdiva.dhsp (k_, xmenext_, an_...), que le compilateur integre d'office en tete de "
        "chaque source -- aucun masque du standard ne l'inclut",
    },
    "nature_1_0": {
        # sens « un flag se declare 1,0 », jamais « un 1,0 est un flag » : la taxonomie des suffixes
        "\"flag / booleen x\" | 1,0",
        "un annulfl est un flag booleen 1,0 a 95 %",
    },
}

# Formes connues que le declencheur doit voir et qu'aucune relecture n'admet.
FORMES = {
    "telnet": (
        "Un ecran TNT est hors perimetre.",
        "Les ecrans douchette font partie du perimetre par defaut.",
        "Presenter l'ecran Telnet comme une piste ouverte, que le collaborateur tranche.",
        "| `gteerf006.dhsf` | ecran TNT, hors scope |",
        "Les écrans Telnet sont à inclure dans toute analyse de la fonction.",
    ),
    "socle": (
        "Poser systematiquement les includes de socle gttc000.dhsp et gttcpce000.dhsp.",
        "Un .dhsp neuf inclut toujours gttc000.dhsp.",
        "Les includes de socle par domaine evitent les Mot inconnu.",
    ),
    "nature_1_0": (
        "Un champ de Nature 1,0 ne peut pas etre un compteur.",
        "Nature 1,0 : c'est un indicateur Oui/Non.",
        "Un `1,0` est un booleen.",
        "| `EditEx` | Nature `1,0` : un flag |",
    ),
}


def normaliser(t):
    t = " ".join(sans_accents(re.sub(r"[*`]", "", t)).lower().split())
    t = re.sub(r"^(?:[-+>]\s+|\d+\.\s+)+", "", t)
    return t.rstrip(" .;:")


def phrases(texte):
    """Les unites de la prose : une ligne de table, un titre, une ligne de code, un element de liste
    et une citation commencent chacun une unite ; les lignes de suite y sont recollees ; l'unite est
    coupee aux points suivis d'un blanc."""
    unites, courant, etat = [], [], {"code": False, "citation": False}

    def vider():
        if courant:
            unites.append(" ".join(" ".join(courant).split()))
            del courant[:]

    for l in texte.splitlines():
        st = l.strip()
        if st.startswith("```"):
            vider()
            etat["code"] = not etat["code"]
            continue
        if etat["code"] or st.startswith(("|", "#")):
            vider()
            if st:
                unites.append(st)
            continue
        if not st:
            vider()
            etat["citation"] = False
            continue
        if st.startswith(">"):
            dedans = st.lstrip(">").strip()
            if not dedans:  # ligne de citation vide : fin de paragraphe dans la citation
                vider()
                etat["citation"] = True
                continue
            # une puce ou un element numerote d'une citation (un checkpoint) commence une unite
            if not etat["citation"] or dedans.startswith(("- ", "* ")) or re.match(r"\d+\.\s", dedans):
                vider()
            etat["citation"] = True
            courant.append(dedans)
            continue
        if etat["citation"] or st.startswith(("- ", "* ")) or re.match(r"\d+\.\s", st):
            vider()
            etat["citation"] = False
        courant.append(st)
    vider()
    out = []
    for u in unites:
        if u.startswith("|"):
            cellules = [normaliser(c) for c in u.strip().strip("|").split("|")]
            for c in cellules[1:]:
                if c:
                    out.append("%s | %s" % (cellules[0], c))
            continue
        # coupure aux points suivis d'un blanc, emphase fermante comprise (« **Titre.** Suite »)
        out.extend(normaliser(x) for x in re.split(r"(?<=[.!?])\**\s+", u) if normaliser(x))
    return out


def a_relire(texte, declencheur):
    return [m for m in phrases(texte) if declencheur(m)]


def pages_du_plugin():
    instructions = os.path.join(os.path.dirname(RACINE_SKILLS), "instructions")
    pages = []
    for racine in [RACINE_SKILLS] + ([instructions] if os.path.isdir(instructions) else []):
        for d, sous, fs in os.walk(racine):
            sous[:] = sorted(x for x in sous if x not in ("tests", "__pycache__") and not x.startswith("."))
            pages += [os.path.join(d, f) for f in sorted(fs) if f.endswith(".md")]
    return pages


def garde(nom):
    decl, relues = DECLENCHEURS[nom], RELUES[nom]
    non_vues = [f for f in FORMES[nom] if not a_relire(f, decl)]
    admises = [f for f in FORMES[nom] if all(m in relues for m in a_relire(f, decl))]
    assert not non_vues and not admises, "auto-controle %s : non vues %s / admises %s" % (nom, non_vues, admises)
    vues = {}
    for p in pages_du_plugin():
        for m in a_relire(lire(p), decl):
            vues.setdefault(m, os.path.relpath(p, RACINE_SKILLS))
    non_relues = ["%s : %s" % (vues[m], m) for m in sorted(set(vues) - relues)]
    assert not non_relues, "phrase(s) non relue(s) -- la faire relire, puis l'ajouter a RELUES[%r] : %s" % (
        nom, non_relues)
    disparues = sorted(relues - set(vues))
    assert not disparues, "phrase(s) relue(s) absente(s) des pages -- la retirer de RELUES[%r] : %s" % (
        nom, disparues)
    # une phrase relue, reformatee (puce, emphase, retour a la ligne, point final), reste admise
    une = next((r for r in sorted(relues) if " | " not in r), None)
    if une:
        mots = une.split(" ")
        k = max(2, len(mots) // 2)
        reformatee = "- **%s** %s\n  %s." % (mots[0], " ".join(mots[1:k]), " ".join(mots[k:]))
        vu = a_relire(reformatee, decl)
        assert vu and all(m in relues for m in vu), "reformatage refuse : %r -> %s" % (reformatee, vu)
    return len(vues)


# ------------------------------------------------------------------------------------------------

@cas("#453 -- le snippet de la ligne etudiee ne montre pas la procedure voisine, ni son commentaire")
def cas_453_outil():
    tmp = tempfile.mkdtemp(prefix="zz_preuve_")
    try:
        remplissage = ["\tZzCompteur = ZzCompteur + %d" % i for i in range(1, 31)]
        lignes = ([";* Fichier d'essai : deux procedures voisines", "Procedure Zz_Saisie"]
                  + remplissage + ["\tSwitch2 Harmony.Key", "\t\tcase K_F10", "\t\t\tZz_Controle",
                                   "\tendswitch", "endp", ";*", "Procedure Zz_Boucle",
                                   "\tSwitch2 Harmony.Key", "\t\tcase K_F10\t\t; = K_RETURN",
                                   "\t\t\tZzFini = 1", "\tendswitch"] + remplissage + ["endp"])
        f = os.path.join(tmp, "zzdeux.dhsp")
        ecrire_diva(f, lignes)
        ligne = lignes.index("\t\tcase K_F10") + 1
        rc, out = lancer("extract_context.py", "--file", f, "--line", str(ligne))
        assert rc == 0, "code %d" % rc
        d = json.loads(out)
        b = d["enclosing_block"]
        assert b and b["name"] == "Zz_Saisie", "procedure englobante : %s" % b
        assert b["decl_line"] <= d["snippet_start"] and d["snippet_end"] <= b["end_line"], (
            "le snippet l.%d-%d deborde de Zz_Saisie (l.%d-%d)"
            % (d["snippet_start"], d["snippet_end"], b["decl_line"], b["end_line"]))
        assert "K_RETURN" not in d["snippet"], "le commentaire de la procedure voisine est montre"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return "snippet l.%d-%d dans Zz_Saisie, sans le commentaire voisin" % (d["snippet_start"], d["snippet_end"])


@cas("#453 -- la regle : une ligne, un commentaire surtout, ne prouve rien hors de sa procedure")
def cas_453_regle():
    b = bloc(page(), "**Une ligne ne prouve rien hors de sa procedure.**")
    assert b, "paragraphe absent de la section"
    contient(b, "nomme sa procedure ou fonction englobante", "commentaire", "que le compilateur ne verifie pas",
             "meme procedure", "case K_F10 ; = K_RETURN", "#453")
    contient(lire(SKILL_MD), "Le snippet ne deborde jamais de la procedure qu'il annonce")
    # la meme promesse dans la page des strategies, etape 4 de l'extraction
    strategie = section(lire(os.path.join(SKILL, "reference", "search-strategies.md")),
                        "## Strategie 4 -- Extract contextuel")
    assert strategie, "Strategie 4 introuvable dans reference/search-strategies.md"
    contient(bloc(strategie, "4. Extrait un snippet"), "borne a la procedure englobante",
             "jamais les lignes d'une procedure voisine")
    return "regle, exemple, et l'outil qui ne deborde plus (SKILL.md, search-strategies.md)"


@cas("Regle --toute citation nomme sa procedure, la reponse courte a un collegue comprise")
def cas_citation():
    b = bloc(page(), "**Une ligne ne prouve rien hors de sa procedure.**")
    contient(b, "toute citation de code", "reponse courte a un collegue", "pas seulement fichier:ligne")
    return "rapport et reponse courte"


@cas("#640 -- un libelle de Ping ecrit dans deux casses : l'outil trouve l'emetteur ; la page dit "
     "de chercher sans la casse et de valider un resultat vide sur un temoin")
def cas_640():
    tmp = tempfile.mkdtemp(prefix="zz_casse_")
    try:
        std = os.path.join(tmp, "standard")
        os.makedirs(std)
        ecrire_diva(os.path.join(std, "zzemet.dhsp"),
                    [";* emetteur", "Procedure Zz_Envoi", "\tPing('zzDONNEE', ZzDonnee)",
                     "\tProgramCall 'zzrecv.dhop'", "endp"])
        ecrire_diva(os.path.join(std, "zzrecv.dhsp"),
                    [";* recepteur", "Procedure Zz_Lecture", "\tPingReceiveAndDelete('zzdonnee', ZzDonnee)", "endp"])
        req = os.path.join(tmp, "request.json")
        cand = os.path.join(tmp, "candidates.json")
        with open(req, "w", encoding="utf-8") as fh:
            json.dump({"keywords_techniques": ["zzdonnee"], "keywords_metier": [], "domaine_pressenti": None}, fh)
        with open(cand, "w", encoding="utf-8") as fh:
            json.dump({"neo4j_status": "unavailable", "programs": [], "functions": []}, fh)
        rc, out = lancer("verify_x13.py", "--candidates", cand, "--request", req, "--erp-root", std,
                         "--domain-scope", "all")
        assert rc == 0, "code %d : %s" % (rc, out[-300:])
        trouves = sorted({os.path.basename(f["file_path"]) for f in json.loads(out)["new_findings"]})
        assert trouves == ["zzemet.dhsp", "zzrecv.dhsp"], "emission introuvable sans la casse : %s" % trouves
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    b = bloc(page(), "**La casse, et le temoin d'une recherche vide.**")
    assert b, "paragraphe absent de la section"
    # la consigne elle-meme, pas le mot « temoin », que le titre du paragraphe porte deja
    contient(b, "sans la casse", "grep -i", "zero resultat ne prouve pas une absence",
             "tant que la meme recherche n'a pas trouve un temoin", "c'est la recherche qui est fausse",
             "non verifie", "#640")
    return "emetteur et recepteur trouves ; regle et temoin ecrits"


@cas("Regle --la casse ne joue pas : Ping(\"GT612\") est lu par PingReceive(\"gt612\")")
def cas_casse():
    b = bloc(page(), "**La casse, et le temoin d'une recherche vide.**")
    contient(b, "ni dans le libelle d'un tunnel")
    # l'exemple prouve la decision par ses DEUX casses : lu sans normaliser la casse
    brut = " ".join(sans_accents(re.sub(r"[*`]", "", b)).split())
    for attendu in ('Ping("GT612", ...)', 'PingReceive("gt612", ...)'):
        assert attendu in brut, "exemple absent, ou dans une autre casse : %s" % attendu
    return "identifiants et libelles de tunnel, exemple dans ses deux casses"


@cas("#636 -- un sigle se resout avant de conclure : trois lectures, et TNT = Telnet mesure au standard")
def cas_636():
    b = bloc(page(), "**Un sigle se resout avant de conclure.**")
    assert b, "paragraphe absent de la section"
    contient(b, "ne fonde aucune conclusion tant qu'il n'est pas resolu", "en-tete du module",
             "sous-projet .dhps", "nb_lig / nb_col", "TNT vaut Telnet", "gttmtnt.dhsp", "non resolu", "#636")
    return "regle, trois lectures, exemple mesure"


@cas("Regle --un ecran Telnet n'entre dans une analyse que sur demande explicite, "
     "jamais comme piste a trancher (liste fermee)")
def cas_telnet():
    b = bloc(page(), "**Un ecran Telnet n'entre pas dans une analyse par defaut.**")
    assert b, "paragraphe absent de la section"
    contient(b, "que si le collaborateur le demande explicitement", "jamais le sigle seul")
    # un seul critere, ecrit pareil que la regle E19 du linter (`rules-dhsf-normes.md`)
    contient(b, "un style TNT_ ou un enregistrement a5tnt*")
    n = garde("telnet")
    return "%d phrase(s) du plugin nomment Telnet et un perimetre, toutes relues" % n


@cas("#830 -- un symbole d'un objet compile ou d'un include : un grep d'appels ne prouve rien, et "
     "l'outil passe du nom au module")
def cas_830():
    b = bloc(page(), "**Un symbole peut vivre dans un objet compile ou dans un include.**")
    assert b, "paragraphe absent de la section"
    contient(b, "gtpmfic.dhop", "define Mes_Alert = G3_Mes_Alert", "gtpm000.dhop",
             "ne prouve donc ni l'absence d'un nom, ni qu'il est specifique",
             "extract_dhop_protos.py <dossier des objets> --function <nom>", "#830")
    module = section(lire(SKILL_MD), "## Module livre sans source")
    puce = bloc(module, "- **Du nom au module")
    contient(puce, "l'interface fait foi, pas le binaire", "specifique compris", "0 un objet",
             "1 aucun des objets lus", "2 aucun objet .dhop lu",
             "3 un objet qui porte le nom a une interface abimee ou illisible")
    contient(module, "extract_dhop_protos.py <objets> --function <nom>")
    return "regle, alias, et l'outil documente avec ses codes"


@cas("Regle --pas d'includes de socle ; l'outil se donne, a employer sur besoin "
     "(liste fermee)")
def cas_socle():
    puce = bloc(section(lire(SKILL_MD), "## Module livre sans source"), "- **Du nom au module")
    contient(puce, "a employer sur besoin")
    n = garde("socle")
    return "%d phrase(s) du plugin nomment des includes a poser d'office, toutes relues" % n


@cas("#834 -- un champ se lit dans sa declaration du dictionnaire : libelle, Nature, Choix=")
def cas_834():
    b = bloc(page(), "**Un champ se lit dans sa declaration.**")
    assert b, "paragraphe absent de la section"
    contient(b, "Define", "declaration du dictionnaire", "jamais d'apres son nom ni d'apres le commentaire",
             "Nature", "Choix=", "La Nature seule ne tranche pas", "EditEx", "NbEx", "#834")
    return "declaration, Nature insuffisante, Choix="


@cas("Regle --une regle ecrite ; « Nature 1,0, donc pas un compteur » n'est pas "
     "ecrite (liste fermee)")
def cas_nature():
    n = garde("nature_1_0")
    return "%d phrase(s) du plugin nomment 1,0 et ce que compte le champ, toutes relues" % n


@cas("Defaut ancien -- la description porte le declencheur : avant de conclure qu'un symbole n'existe "
     "pas, n'est jamais emis ou jamais appele")
def cas_description():
    entete = lire(SKILL_MD).split("\n---", 1)[0]
    contient(entete, "avant de conclure qu'un symbole n'existe pas, n'est jamais emis ou jamais appele",
             "nomme l'objet .dhop qui declare une fonction")
    desc = " ".join(entete.split("description:", 1)[1].replace(">", " ", 1).split())
    assert len(desc) <= 1024, "description de %d caracteres" % len(desc)
    contient(lire(SKILL_MD), "- Ce qu'une recherche dans les sources ne prouve pas")
    return "declencheur present, %d caracteres" % len(desc)


NOMBRES = {"deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10}


@cas("Coherence -- l'introduction de la section n'annonce pas un nombre que ses paragraphes dementent")
def cas_compte():
    s = page()
    paragraphes = [l for l in s.splitlines() if re.match(r"^\*\*[^*]+\*\*", l.strip())]
    intro = plat(s.split("\n**", 1)[0])
    annonces = [int(n) if n.isdigit() else NOMBRES[n] for n in re.findall(
        r"\b(\d+|%s)\s+(?:conclusions?|paragraphes?|regles?|pieges?|lectures fausses)\b" % "|".join(NOMBRES), intro)]
    assert all(a == len(paragraphes) for a in annonces), (
        "l'introduction annonce %s pour %d paragraphes" % (annonces, len(paragraphes)))
    assert len(paragraphes) >= 6, "paragraphes a titre gras : %d -- l'ancre a bouge ?" % len(paragraphes)
    return "%d paragraphes, aucun compte faux annonce" % len(paragraphes)


@cas("Retrait -- l'introduction de la section dit la regle, pas les conclusions fausses vecues par des "
     "partenaires")
def cas_retrait():
    intro = plat(page().split("\n**", 1)[0])
    assert "une recherche de surface n'est pas une preuve" in intro, "la regle de l'introduction a disparu"
    assert not re.search(r"\bvecue?s?\b|retours? terrain", intro), "un vecu est encore ecrit : %s" % intro
    return "regle gardee, vecu retire"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            print("  OK   %s\n         -> %s" % (titre, fn()))
        except Exception as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s: %s" % (titre, type(e).__name__, str(e)[:600]))
    print("\nBILAN : %d/%d cas OK" % (len(CAS) - len(echecs), len(CAS)) if not echecs
          else "\nBILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
