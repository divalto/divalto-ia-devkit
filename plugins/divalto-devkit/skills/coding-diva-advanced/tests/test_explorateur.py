#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""L'explorateur et la colonne d'une table jointe : la page reference/recordsql-advanced.md.

Deux retours terrain ont donne une regle, chacune rejouee sur le bloc qui la porte. Ce que les
partenaires ont vu (la colonne vide, la liste reduite), non reproduit, ne s'ecrit pas dans la page :
le cas #935 garde ce retrait.

- #188 : une colonne prise sur un alias joint (`Article`) ajoutee au tableau de l'explorateur de
  pieces. « Elle se mappe par nom sur le record de travail » -- faux : une colonne jointe se lit
  `<Instance>.<Alias>_<Champ>`, et le masque lit le record de travail `GTPCEEXP`, pas la RecordSql.
  La colonne est restee vide a l'ecran.
- #935 : un critere ajoute a l'explorateur, lie a l'instance des colonnes. Apres un clic sur un
  en-tete de colonne, le critere a pris la valeur de la derniere ligne chargee, la liste est tombee a
  une seule valeur (cas rapporte). Un critere vit dans un enregistrement de selection dedie. Ce que la
  page dit du tri se limite a ce qui est lu (doc Ywpf, source de l'explorateur) ; le traitement du
  clic et la relance de la requete ne sont pas lus, et la page le dit (defaut ancien :
  elle affirmait que l'explorateur « resout la colonne en critere de tri » et relance la requete).

Regles gardees ici :
- (#188) aucune convention n'est fixee sur le hook de chargement : `GTPCEEXP_Ligne_Chargement_Av`
  est celui de l'exemple du standard ; pour trouver le hook appele, on lit le module de traitement de
  l'explorateur -- son interface (`searching-erp-sources`, `extract_dhop_protos.py`) si le source
  n'est pas livre.
- (#935) `UGtSel`, zone reservee distributeur de l'enregistrement de selection, se cite comme
  l'emplacement prevu par le standard pour un critere ajoute, sans l'imposer (renvoi a
  `managing-diva-dictionaries`).
- Ne s'ecrit pas : « le module ne recopie pas un champ ajoute » -- non etabli, le chargement est dans
  un module livre sans source. Ni aucun controle de masque.

Les deux decisions sont tenues par des **gardes a liste fermee de phrases relues** (meme conception
que `test_contrat_condition.py` : voir l'en-tete des gardes). Les mesures citees par la page (1 687
lectures, 286 sources, 607 paires) sont gardees telles qu'ecrites, pas recalculees : le pack standard
n'est pas livre avec le skill.

Lancer :
    py coding-diva-advanced/tests/test_explorateur.py
"""
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
RACINE_SKILLS = os.path.dirname(SKILL)
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
from _communs import lire, lire_si, phrases, section  # noqa: E402

PAGE = os.path.join(SKILL, "reference", "recordsql-advanced.md")
SOMMAIRE = os.path.join(SKILL, "SKILL.md")
STRUCTURE = os.path.join(RACINE_SKILLS, "generating-recordsql", "reference", "recordsql-structure.md")
DHSF_SKILL = os.path.join(RACINE_SKILLS, "manipulating-dhsf-screens", "SKILL.md")
EDITION = os.path.join(RACINE_SKILLS, "manipulating-dhsf-screens", "reference", "edition-masque-existant.md")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def sans_accents(t):
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def plat(t):
    """Sans accents, sans emphase ni accents graves, en minuscules, espaces replies."""
    return " ".join(re.sub(r"[*`]", "", sans_accents(t)).lower().split())


def blocs(texte):
    """Les blocs du texte : paragraphe, element de liste (puce ou numero), citation, bloc de code
    entier, ligne de table, titre -- chacun avec ses lignes de suite, en texte brut."""
    out, courant, code, citation = [], [], False, False

    def vider():
        if courant:
            out.append("\n".join(courant))
            del courant[:]

    for l in texte.splitlines():
        st = l.strip()
        if st.startswith("```"):
            if code:
                courant.append(l)
                vider()
            else:
                vider()
                courant.append(l)
            code = not code
            continue
        if code:
            courant.append(l)
            continue
        if not st:
            vider()
            citation = False
            continue
        if st.startswith(("|", "#")):
            vider()
            out.append(l)
            continue
        if st.startswith(">"):
            if not citation:
                vider()
            citation = True
            courant.append(l)
            continue
        if citation or st.startswith(("- ", "* ")) or re.match(r"\d+\.\s", st):
            vider()
            citation = False
        courant.append(l)
    vider()
    return out


def porteur(texte, *ancres, brut=False):
    """Le premier bloc qui porte TOUTES les ancres (comparees a plat) ; '' s'il n'y en a pas."""
    for b in blocs(texte):
        if all(plat(a) in plat(b) for a in ancres):
            return b if brut else plat(b)
    return ""


def exiger(bloc_, *attendus):
    assert bloc_, "bloc porteur absent"
    for a in attendus:
        assert plat(a) in bloc_, "absent du bloc : %s\n-> %s" % (a, bloc_[:300])


def sous_section(texte, titre):
    """La sous-section `### titre...` jusqu'au titre suivant de niveau 2 ou 3 ; '' si absente."""
    ls = texte.splitlines()
    for i, l in enumerate(ls):
        if l.startswith("### ") and plat(l[4:]).startswith(plat(titre)):
            out = [l]
            for s in ls[i + 1:]:
                if s.startswith(("## ", "### ")):
                    break
                out.append(s)
            return "\n".join(out)
    return ""


def liens_resolus(page, bloc_brut):
    """Les cibles des liens Markdown du bloc ; chacune doit exister a cote de la page."""
    cibles = re.findall(r"\]\(([^)#\s]+)", bloc_brut)
    assert cibles, "aucun lien dans le bloc : %s" % bloc_brut[:200]
    for c in cibles:
        cible = os.path.normpath(os.path.join(os.path.dirname(page), c))
        assert os.path.isfile(cible), "lien qui ne se resout pas : %s" % c
    return cibles


def titre_existe(page, debut):
    return any(l.startswith("## ") and plat(l[3:]).startswith(plat(debut)) for l in lire_si(page).splitlines())


def explorateur():
    return section(lire(PAGE), "## Explorateur")


# --- gardes : des listes FERMEES de phrases relues ----------------------------------------------
# Les deux decisions disent ce que la page NE fait PAS : faire du hook `_Ligne_` une regle, imposer
# `UGtSel`. Une regex de negation ne ferme pas la formulation (« ne ... pas » laisse passer une
# affirmation niee ailleurs, et refuse une phrase juste) : comme `test_contrat_condition.py`, on ferme
# la liste des PHRASES. Toute phrase des pages du plugin (tous les .md des skills hors tests/, et
# instructions/) qui touche au sujet doit etre l'une des phrases relues (forme normalisee) ; toute
# autre est refusee, fausse ou juste : elle se fait relire, puis s'ajoute a la liste. Une phrase relue
# disparue des pages est refusee aussi : la liste reste exacte.
# Sujets (declencheurs, sur la forme normalisee) :
# - HOOK : un hook de chargement (`..._Chargement_Av`, « hook(s) de chargement », ou la forme courte
#   `_Ligne_` isolee -- pas `Selection_Ligne_Ap`), OU une phrase qui parle de recopie (racine
#   « recopi ») ET de chargement, d'explorateur, de record de travail, d'un champ ou d'une colonne
#   ajoutes, du module (« le module »), d'un hook ou d'une colonne -- c'est elle qui tiendrait « le
#   module ne recopie pas un champ ajoute » --, OU une phrase qui dit qu'une colonne « se mappe » par
#   nom, sur le record de travail ou dans l'explorateur (l'erreur d'origine de #188).
#   « recopi » SEUL n'est pas un declencheur : mesure sur tout le plugin, il voit 95 phrases dans 17
#   skills (synchro SQL, dictionnaires, ISAM...) ; avec « hook » et « colonne(s) » en plus des
#   co-declencheurs d'origine, il en voit 11, dont 8 hors sujet relues ci-dessous ;
# - UGTSEL : une phrase qui nomme `GtSel` ET sa zone reservee (`UGtSel`, « zone U », « reserve ») ;
# - CRITERE : une phrase qui parle d'un critere ET de l'instance des colonnes (« instance des
#   colonnes / du tableau / de la liste », « buffer de ligne », `GTPCEEXP`, « record de travail ») --
#   c'est elle qui tient « un critere se lie a l'instance des colonnes », ecrit a cote de la regle ;
# - TRI : une phrase qui nomme `LIST_CLICK_COLUMN_CONTROL`, ou un en-tete ET un tri, ou une relance
#   ET une requete, ou un tri ET une colonne ET une resolution ou un clic -- c'est elle qui tient
#   « l'explorateur resout la colonne en critere de tri et relance la requete », non lu.
# Decoupe : les phrases de `_communs.phrases()` (lignes de suite recollees), coupees encore sur `;`
# pour HOOK et UGTSEL, ENTIERES pour CRITERE et TRI -- jamais sur `:`, a la difference de
# `test_contrat_condition.py` : l'auto-controle a montre qu'une coupe sur `:` separe le sujet de ce
# qu'on en affirme (« ... sur le record de travail : pas de recopie a ecrire » sortait en deux
# morceaux, aucun des deux vu) ; une ligne de table, cellule par cellule, chaque phrase precedee de la
# premiere cellule.
# Normalisation : emphase et accents graves retires, accents retires, minuscules, marque de puce, de
# numero ou de citation retiree, espaces et retours a la ligne ramenes a une espace, ponctuation
# finale retiree.
# Limite : la garde lit par UNITE (phrase, coupee sur `;` pour HOOK et UGTSEL ; cellule ; ligne de
# code). Une
# affirmation dont le declencheur est dans une unite et l'affirmation dans une autre (un titre puis
# un paragraphe, un pronom : « celui-la est le seul ») n'est pas vue ; ni une phrase qui designe le
# hook ou la zone sans les nommer (« le hook qui charge la ligne », « la place libre de la
# selection »). Pages non lues : tests/, evals.json, gabarits, code des scripts. Et la relecture reste
# humaine : la liste oblige a relire, elle ne prouve pas qu'une phrase relue est juste.

def normaliser(t):
    t = " ".join(re.sub(r"[*`]", "", sans_accents(t)).lower().split())
    t = re.sub(r"^(?:[-+>]\s+|\d+\.\s+)+", "", t)
    return t.rstrip(" .;:")


def morceaux(texte):
    lignes = texte.splitlines()
    out = []
    for l in lignes:
        if l.strip().startswith("|"):
            cellules = [normaliser(c) for c in l.strip().strip("|").split("|")]
            for c in cellules[1:]:
                for m in re.split(r"(?<=[.;!?])\s+", c):
                    if normaliser(m):
                        out.append("%s | %s" % (cellules[0], normaliser(m)))
    reste = "\n".join(l for l in lignes if not l.strip().startswith("|"))
    for p in phrases(reste):
        for m in re.split(r"(?<=;)\s+", " ".join(p.split())):
            if normaliser(m):
                out.append(normaliser(m))
    return out


def phrases_entieres(texte):
    """Comme `morceaux`, sans la coupe sur `;` : la phrase entiere est l'unite."""
    lignes = texte.splitlines()
    out = []
    for l in lignes:
        if l.strip().startswith("|"):
            cellules = [normaliser(c) for c in l.strip().strip("|").split("|")]
            for c in cellules[1:]:
                for m in re.split(r"(?<=[.!?])\s+", c):
                    if normaliser(m):
                        out.append("%s | %s" % (cellules[0], normaliser(m)))
    reste = "\n".join(l for l in lignes if not l.strip().startswith("|"))
    return out + [normaliser(p) for p in phrases(reste) if normaliser(p)]


def sujet_hook(m):
    # `\bcharg` et non `charg` : « surcharge » le contient, et faisait voir sept phrases sans rapport ;
    # `_ligne_` isole (pas precede d'une lettre) : `selection_ligne_ap` n'est pas un hook de chargement
    return bool(re.search(r"chargement_av|hooks? de chargement|(?<![a-z0-9])_ligne_", m)
                or ("recopi" in m and re.search(r"\bcharg|explorateur|record de travail|champ ajoute|"
                                                r"colonne ajoutee|\ble module\b|hook|\bcolonnes?\b", m))
                or ("mapp" in m and re.search(r"par nom|record de travail|explorateur", m)))


def sujet_ugtsel(m):
    return "gtsel" in m and bool(re.search(r"ugtsel|zone u\b|reserv", m))


def sujet_critere(m):
    # « filtre », « condition », « where » en plus de « critere » : « Un filtre peut se lier a GTPCEEXP »
    # passait
    return bool(re.search(r"criter|filtr|condition|\bwhere\b", m)
                and re.search(r"instance des colonnes|instance du tableau|instance de la liste|buffer de ligne|"
                              r"gtpceexp\b|record de travail", m))


# Un nom de procedure qui contient « tri » : `\btri` ne voit pas `gerer_tri_` (`_` est un caractere de
# mot), d'ou `_tri(?:_|\b)` et les procedures de l'explorateur nommees.
PROC_TRI = re.compile(r"gerer_tri_listenumeropiece|initialiser_clauseswhere_listenumeropiece|"
                      r"recuperer_nomchamps_selon_tri|_tri(?:_|\b)")
ACTION_TRI = re.compile(r"requete|select\(|rejou|relanc|repass|re-?execut")


def sujet_tri(m):
    # « colonne » avec une relance, mais PAS avec « requete » : mesure, la paire
    # colonne + requete voit 18 phrases des pages SQL (synchro, ODBC, index) ; « en-tete », « clic » ou
    # « tri » avec « requete » suffisent a voir les formes refutees. `\ben-?tetes?\b` : « entete » ou
    # « en-tetes » isoles, pas `EntetePiece`.
    return bool("list_click_column_control" in m or PROC_TRI.search(m)
                or (re.search(r"\ben-?tetes?\b", m) and re.search(r"\btri", m))
                or (re.search(r"\ben-?tetes?\b|\bclic|\btri", m) and ACTION_TRI.search(m))
                or (re.search(r"\bcolonnes?\b", m) and re.search(r"select\(|rejou|relanc|repass|re-?execut", m))
                or (re.search(r"\btri", m) and re.search(r"\bcolonnes?\b", m) and re.search(r"resou|cliqu|\bclic", m)))


def pages_du_plugin():
    pages = []
    instructions = os.path.join(os.path.dirname(RACINE_SKILLS), "instructions")
    for racine in [RACINE_SKILLS] + ([instructions] if os.path.isdir(instructions) else []):
        for d, sous, fs in os.walk(racine):
            sous[:] = sorted(x for x in sous if x not in ("tests", "__pycache__") and not x.startswith("."))
            pages += [os.path.join(d, f) for f in sorted(fs) if f.endswith(".md")]
    return pages


def garde(sujet, relues, formes, reformate, decoupe=None):
    """Auto-controle (formes connues vues et refusees ; un reformatage d'une phrase relue admis), puis
    les pages du plugin. `decoupe` : `morceaux` (defaut, coupe sur `;`) ou `phrases_entieres`.
    Rend (pages lues, phrases vues)."""
    decoupe = decoupe or morceaux
    relues = {normaliser(r) for r in relues}
    a_relire = lambda t: [m for m in decoupe(t) if sujet(m)]  # noqa: E731
    non_vues = [f for f in formes if not a_relire(f)]
    admises = [f for f in formes if all(m in relues for m in a_relire(f))]
    assert not non_vues and not admises, "auto-controle : non vues %s / admises %s" % (non_vues, admises)
    vus_ref = a_relire(reformate)
    assert vus_ref and all(m in relues for m in vus_ref), "reformatage refuse : %s" % vus_ref
    vues = {}
    pages = pages_du_plugin()
    for p in pages:
        for m in a_relire(lire(p)):
            vues.setdefault(m, os.path.relpath(p, RACINE_SKILLS))
    non_relues = ["%s : %s" % (vues[m], m) for m in sorted(set(vues) - relues)]
    assert not non_relues, "phrase(s) non relue(s) -- la faire relire, puis l'ajouter a la liste : %s" % non_relues
    disparues = sorted(relues - set(vues))
    assert not disparues, "phrase(s) relue(s) absente(s) des pages -- la retirer de la liste : %s" % disparues
    return len(pages), len(vues)


# La premiere phrase du bloc Provenance de la section Explorateur : vue par HOOK, CRITERE et TRI.
PROVENANCE_SOURCE = (
    "provenance. lus dans le source du standard x.13 : le record de travail et ses liaisons (gtttpceexp.dhsp, "
    "gteepceexp.dhsf), les hooks de chargement et leurs en-tetes, le tri (gerer_tri_listenumeropiece, "
    "recuperer_nomchamps_selon_tri_et_activate_col), la lecture des criteres dans gtsel_ (gttcpceexp.dhsp)")

# Relues : aucune ne fait d'un hook de chargement une regle, aucune ne dit ce que le module de
# chargement recopie de lui-meme.
RELUES_HOOK = {
    # hors sujet, vues par « recopi » + « hook » ou « colonne(s) » : la cle MCP que recopie un hook, et
    # les lignes ou les donnees que recopie la synchro SQL -- rien sur un explorateur ni un hook de
    # chargement ; relues justes
    "write_credentials.py | la cle n'est recopiee nulle part ailleurs : c'est le hook sync_mcp_key.py qui la "
    "reprend apres une mise a jour",
    "apres une mise a jour, le hook la recopie dans le .mcp.json de la nouvelle version -- elle figure alors "
    "dans les deux, c'est le principe meme du montage",
    "une ligne neuve se recopie d'une ligne modele. les colonnes des tables divalto n'ont aucune valeur par "
    "defaut, et 9 sur 10 refusent null (mesure sur une base x.13) : un insert",
    "<table>_oldcolumns n'est pas du bruit. la synchro cree cette table juste avant un alter table drop column, "
    "pour y recopier les donnees des colonnes supprimees",
    "une colonne modifiee est bloquante : elle peut vider la table. mesure sur une reduction de longueur : la "
    "synchro reconstruit la table -- renommee <table>_old, creee a nouveau, lignes recopiees par insert",
    "la synchro produit un vrai delta, pas un drop+create en bloc -- sauf table neuve (drop table "
    "conditionnel + create table), et sauf colonne modifiee : mesure sur une reduction de longueur, la table "
    "est reconstruite (creee a nouveau, donnees recopiees, index recrees)",
    "avant un alter table drop column, la synchro cree <table>_oldcolumns et y recopie les donnees des "
    "colonnes qu'elle supprime",
    "pour reconstruire une table (mesure sur une colonne dont la longueur a ete reduite), la synchro la renomme "
    "en <table>_old, recree la table, y recopie les lignes, puis supprime <table>_old",
    # le geste : la recopie est a ecrire, dans « un » hook de chargement, qui n'est pas nomme
    "Une colonne que vous ajoutez doit donc arriver dans le record de travail : recopiez-la vous-meme, de "
    "l'instance RecordSql vers le record de travail, dans un hook de chargement du module de traitement (#188)",
    # le pattern : l'etape 3 dit « le hook de chargement de la ligne », sans le nommer
    "la surcharge du module de traitement (OverWrittenBy 'GTUTPCEEXP.dhop') : la recopie, dans le hook de "
    "chargement de la ligne -- GTPCEEXP.ZZ_MonChamp = LigneVentil.Article_ZZ_MonChamp",
    # la decision : aucune convention, l'exemple du standard, lire le module de traitement
    "**Quel hook de chargement.** Aucune convention n'est fixee",
    "Le module de traitement de l'explorateur de pieces declare plusieurs hooks de chargement "
    "(GTPCEEXP_ENT_, _MOUV_, _MVTL_, _Ligne_, _Ventilation_Chargement_Av, GTPCEEXP_Chargement_Av)",
    "celui de l'exemple du standard est GTPCEEXP_Ligne_Chargement_Av, dont l'en-tete dit « Avant "
    "chargement d'une ligne de mouvement » et « LigneVentil est en ligne »",
    # la provenance : ce qui est lu
    PROVENANCE_SOURCE,
    # le renvoi de manipulating-dhsf-screens
    "Dans un explorateur, une colonne ajoutee se lie au record de travail du tableau "
    "(donnee=gtpceexp,<champ>,gtpceexp dans l'explorateur de pieces), qu'un hook de chargement du module "
    "de traitement alimente -- pas a l'instance RecordSql qui lit les lignes : "
    "[recordsql-advanced.md](../../coding-diva-advanced/reference/recordsql-advanced.md) du skill "
    "coding-diva-advanced, section « Explorateur »",
}
FORMES_HOOK = (
    "Le hook a utiliser est toujours `GTPCEEXP_Ligne_Chargement_Av`.",
    "Recopier le champ dans `<Record>_Ligne_Chargement_Av`, la convention du standard.",
    "Un explorateur charge toujours ses lignes par le hook `_Ligne_Chargement_Av`.",
    "Les hooks `_ENT_`, `_MOUV_` et `_MVTL_Chargement_Av` ne sont plus appelés en X.13.",
    "Recopiez toujours dans le hook de chargement de la ligne, jamais ailleurs.",
    "| `GTPCEEXP_Ligne_Chargement_Av` | Le seul hook où recopier une colonne jointe. |",
    # ce que la decision ne laisse pas ecrire : ce que le module de chargement recopie de lui-meme
    "Le module ne recopie pas un champ ajouté au record de travail.",
    "Le module protégé qui charge une ligne recopie les colonnes du standard, pas les vôtres.",
    "Un champ ajouté n'est jamais recopié par le chargement.",
    "La colonne se mappe par nom sur le record de travail : pas de recopie à écrire.",
    "Le chargement recopie de lui-même les champs de même nom dans le record de travail.",
    "Sans cette recopie, la colonne reste vide : le module ne la recopie jamais.",
    # la forme courte et « recopi » sans les co-declencheurs d'origine (mutations du relevé)
    "En pratique, le hook à utiliser est toujours `_Ligne_`.",
    "Recopiez toujours la colonne dans le hook `_Ligne_`.",
    "la recopie, dans le hook `_Ligne_`, toujours celui-là",
    "La colonne est recopiée par le hook sans rien écrire.",
)
REFORMATE_HOOK = ("Ajouter une colonne :\n\n3. la **surcharge** du module de traitement (`OverWrittenBy "
                  "'GTUTPCEEXP.dhop'`) :   la recopie,\n   dans le *hook de chargement* de la ligne -- "
                  "`GTPCEEXP.ZZ_MonChamp = LigneVentil.Article_ZZ_MonChamp` ;\n")

# Relues : `UGtSel` est cite comme l'emplacement prevu par le standard, jamais impose.
RELUES_UGTSEL = {
    "Pour le champ, le standard prevoit dans GtSel une zone reservee distributeur, UGtSel (200 octets) : "
    "c'est l'emplacement qu'il donne a un ajout, sans l'imposer",
    # la provenance cite la zone parmi ce qui est lu dans le dictionnaire, sans rien prescrire
    "lues dans le dictionnaire gtfdd.dhsd du standard x.13, livre hors du repertoire des sources : les zones "
    "ugtpceexp et ugtsel",
}
FORMES_UGTSEL = (
    "Un critère ajouté va obligatoirement dans `UGtSel`.",
    "Le champ de critère doit être déclaré dans la zone `UGtSel`.",
    "Toujours utiliser `UGtSel` pour un critère de l'explorateur.",
    "Seule la zone réservée distributeur de `GtSel` peut recevoir un critère.",
    "Il faut placer le critère dans `UGtSel`, à l'offset 96.",
    "La zone U de GtSel est la seule place possible pour le critère.",
    "| `UGtSel` | Emplacement obligatoire d'un critère ajouté. |",
)
REFORMATE_UGTSEL = ("Pour le champ, le standard  prevoit dans `GtSel`\nune **zone reservee distributeur**, "
                    "`UGtSel` (200 octets) : c'est l'emplacement\nqu'il donne a un ajout, sans l'imposer.\n")

# Relues (phrases entieres) : un critere vit dans l'enregistrement de selection ; l'instance des
# colonnes n'est citee que pour l'interdire ou pour le cas rapporte.
REGLE_CRITERE = (
    "un critere de selection vit dans un enregistrement de selection dedie, jamais sur l'instance des colonnes "
    "du tableau. l'explorateur de pieces lit ses criteres dans gtsel_debut, gtsel_fin et gtsel_msk "
    "(initialiser_clauseswhere_listenumeropiece, et les define de gttcpceexp.dhsp), sauf le filtre des pieces "
    "inter-agences, lu dans gtpce.choix2(20) (gtttpceexp.dhsp:183), l'enregistrement d'echange de la piece ; "
    "un zoom sql les lit dans <vue>_sel")
RELUES_CRITERE = {
    "6 | reader, collate, paging, mise a jour (update, initforupdatewhere → updatewhere), where fluent (or "
    "accumule, condition nommee qui reste posee : instance dediee), recordsqlptr, colonne d'une table jointe "
    "(<instance>.<alias>_<champ>), explorateur (le masque lit le record de travail ; un critere vit dans "
    "l'enregistrement de selection, jamais sur l'instance des colonnes)",
    # GTPCE (echange de la piece) n'est pas GTPCEEXP (instance des colonnes) : la regle tient
    REGLE_CRITERE,
    PROVENANCE_SOURCE,
    "une regle, elle : un critere vit dans un enregistrement de selection dedie (<vue>_sel d'un zoom, "
    "gtsel_debut de l'explorateur de pieces), jamais sur l'instance des colonnes de la liste (#935, "
    "[recordsql-advanced.md](../coding-diva-advanced/reference/recordsql-advanced.md) du skill "
    "coding-diva-advanced, section « explorateur »)",
}
FORMES_CRITERE = (
    # la mutation du relevé, ajoutee a cote de la regle
    "Pour un critère qui ne change pas d'une ligne à l'autre, le lier à l'instance des colonnes (`GTPCEEXP`) "
    "suffit.",
    "Un critère peut se lier à l'instance des colonnes du tableau.",
    "Lier le critère à `gtpceexp` dans la surcharge du masque.",
    "Les critères de l'explorateur se lisent dans le record de travail.",
    "| `GTPCEEXP` | instance des colonnes : accepte aussi les critères |",
    # le critere dit « filtre » (F5b), et ses voisins
    "Un filtre peut toutefois se lier a `GTPCEEXP`.",
    "La condition de l'utilisateur se pose sur l'instance des colonnes.",
    "Une clause WHERE peut lire le record de travail.",
)
REFORMATE_CRITERE = ("**Un critere de selection vit dans un enregistrement de selection dedie, jamais sur\n"
                     "l'instance des colonnes du tableau.** L'explorateur de pieces lit ses criteres  dans\n"
                     "`GTSEL_Debut`, `GTSEL_Fin` et `GTSEL_Msk` (`Initialiser_ClausesWhere_ListeNumeroPiece`, "
                     "et les `Define` de `gttcpceexp.dhsp`), sauf le filtre des pieces inter-agences, lu dans\n"
                     "*`GTPCE.Choix2(20)`* (`gtttpceexp.dhsp:183`), l'enregistrement d'echange de la piece ; un "
                     "zoom SQL les lit dans `<Vue>_Sel`.\n")

# Relues (phrases entieres) : le tri n'est dit que pour ce qui est lu -- la doc Ywpf pour une liste
# quelconque, le source de l'explorateur -- et le reste est dit « non lu ».
RELUES_TRI = {
    # la table des 60 points `Piece_Imp_*` (points-accroche-impression-piece.md) : trois comparateurs de tri
    # de l'impression, leur genre et leurs appelants (sources livrees, graphe) -- relues justes, rien sur un
    # clic ni sur une relance
    "piece_imp_tri_liste_alo (gttmpce.dhsp) | function long",
    "piece_imp_tri_liste_alo (gttmpce.dhsp) | modules : 1 site(s)",
    "piece_imp_tri_liste_alo (gttmpce.dhsp) | gttmpce.dhsp:piece_imp_allo_imprimer",
    "piece_imp_tri_liste_vtl (gttmpce.dhsp) | function long",
    "piece_imp_tri_liste_vtl (gttmpce.dhsp) | --",
    "piece_imp_tri_liste_vtl (gttmpce.dhsp) | gtpmpce.dhsp:piece_imp_traiter_une_ligne, gtpmpce.dhsp:piece_imprimer",
    "piece_imp_tri_liste_vtl_manutcod (gttmpce.dhsp) | function long",
    "piece_imp_tri_liste_vtl_manutcod (gttmpce.dhsp) | --",
    "piece_imp_tri_liste_vtl_manutcod (gttmpce.dhsp) | gtpmpce.dhsp:piece_imp_traiter_une_ligne",
    # hors sujet, relues justes : un parametre d'A5PMTAB, une procedure de zoom au nom en « tri », la regle
    # R12 du linter, un recit de tests, la synchro SQL qu'on relance, un affichage SQL qu'on relance
    "<tri> | tri par clic sur en-tete",
    "determiner_tri_interrogation | 52",
    "determiner_tri_interrogation | 4,8 %",
    "determiner_tri_interrogation | selection d'un ordre de tri",
    "r12 | dans un .dhsp : une boucle qui lit le reader de x (readernext sur x dans son en-tete, son while, son "
    "corps ou son until) ; ce qui suit ce readernext dans la boucle : x.init(), x.select(), select_<nom>(x), "
    "seek_<nom>(x, ...)",
    "chaque cas rejoue un defaut reel : proj04/proj05 etaient inatteignables (le type etait deduit de l'en-tete "
    "meme qu'elles validaient, donc un melange en-tete/extension repondait valid: true), et proj09 etait une "
    "error « obligatoire » sur une simple convention",
    "symptome : erreur lors d'un alter table drop column cause : la colonne a supprimer est referencee par une "
    "vue, un index, ou une contrainte solution : supprimer la dependance manuellement avant de relancer la "
    "synchro",
    "symptome : [total_errors]0, aucune erreur, mais la colonne n'est pas la premiere cause a ecarter : la "
    "synchro a porte sur un autre environnement (pas de -select_environment) deuxieme cause : on cherche la "
    "colonne sous son nomodbc au lieu du nom de champ troisieme cause : la fiche fhsql du fichier n'est pas "
    "valide ou n'a pas de numero de version -- la synchronisation ne concerne que les fichiers dont la fiche est "
    "valide et le numero de version renseigne (documentation divalto, voir [prerequis synchronisation]"
    "(synchro-prerequisites.md)) : ce fichier n'est alors pas synchronise solution : lire database= en tete de "
    "dhodbcconfigsql.log ; si database= differe de la base visee, la synchro est allee ailleurs -- relancer avec "
    "-select_environment",
    "ne jamais compter les colonnes visuellement sur un tableau a largeur fixe -- relancer avec -s\"|\", qui "
    "donne un decoupage sans ambiguite",
    # coding-a5pmtab-screens, la chaine de tri (#821) : le format que rendent InitTri et les Tableau_Tri_<Nom>
    # (commentaire du standard, gttcdhb600.dhsp) -- relue juste, rien sur un clic ni sur une relance
    "inittri -- et les points d'entree tableau_tri_<nom> des modules de traitement du standard, qui "
    "rendent le tri par defaut d'un tableau -- attendent une liste de numeros de colonnes separes par",
    # une table de cette page (« Une ligne ou N lignes ») : « la premiere d'un tri » et inst.select()
    "savoir si une ligne existe, ou lire la ligne (par cle, ou la premiere d'un tri) | select_<nom>(inst) si "
    "cette fonction existe pour le recordsql, sinon la methode generique inst.select()",
    # la doc Ywpf, ses conditions citees ; le source de l'explorateur ; ce qui n'est pas lu
    "pour un clic sur un en-tete de colonne, harmony.tabclic vaut list_click_column_control ; « xmelistconsultdefault "
    "ne traite pas cet evenement en standard », et le programme « peut par exemple le faire en effectuant un tri "
    "sur la colonne cliquee »",
    "dans l'explorateur de pieces, d'apres son source, gerer_tri_listenumeropiece (gtttpceexp.dhsp:918) pose le "
    "tri sur listenumeropiece -- la liste des pieces, au niveau entete (gtrspce.dhoq, gtttpceexp.dhsp:44 et "
    ":919) -- par orderby.removeorder / orderby.addorder (:973-974), a partir des criteres de l'onglet tri "
    "(gtsel_debut.choix(11) a choix(16), gttcpceexp.dhsp:131-136), que recuperer_nomchamps_selon_tri_et_activate_col "
    "(:881) traduit d'un indice de tri en nom de champ, ou a partir d'un tri dynamique lu par des fonctions d'un "
    "module livre sans source (get_tridynamique_value, get_chainetridynamique_value, :934 et :965)",
    # les phrases qui nomment la procedure des clauses : la regle, l'ajout d'un critere, l'appel au standard
    REGLE_CRITERE,
    "ajouter un critere a l'explorateur : un champ de l'enregistrement de selection, lie dans le masque a "
    "gtsel_debut (et a gtsel_fin pour une fourchette), et sa clause posee dans la surcharge de "
    "initialiser_clauseswhere_listenumeropiece, sous un nom de condition distinct de entetepiece (commentaire "
    "du standard)",
    "garder l'appel au standard. initialiser_clauseswhere_listenumeropiece n'est pas vide au standard "
    "(gtttpceexp.dhsp:143) : elle pose les filtres sur la categorie de client et sur la categorie de "
    "fournisseur, et celui des pieces inter-agences, reunis sous la condition catcod (gtttpceexp.dhsp:188)",
    "une surcharge qui ne rappelle pas standard.initialiser_clauseswhere_listenumeropiece perd ces filtres, sans "
    "message (l'appel au standard dans une surcharge : [overwrite-pattern.md](overwrite-pattern.md), « pattern "
    "canonique de surcharge de procedure »)",
    "aucun source livre de l'explorateur ne traite list_click_column_control, et aucun n'appelle "
    "gerer_tri_listenumeropiece ni initialiser_clauseswhere_listenumeropiece : ou le clic sur un en-tete est "
    "traite, qui appelle ces procedures et si la requete est relancee, non lu",
    PROVENANCE_SOURCE,
    "lus dans l'interface des objets compiles (extract_dhop_protos.py) : celle de gtttpceexp.dhop porte les "
    "en-tetes des hooks ; celle du module livre sans source porte les fonctions du tri dynamique et ne montre "
    "pas les hooks qu'il appelle",
    "lu dans la documentation ywpf : list_click_column_control",
    "non lus : le chargement des lignes, le traitement du clic sur un en-tete, l'appel des procedures de tri et "
    "de clauses, la relance de la requete",
}
FORMES_TRI = (
    # l'affirmation refutee, et ses variantes
    "L'explorateur de pièces résout la colonne en critère de tri et relance la requête.",
    "`Recuperer_Nomchamps_Selon_Tri_Et_Activate_Col` résout la colonne cliquée en critère de tri.",
    "Un clic sur un en-tête de colonne relance la requête de l'explorateur.",
    "Le tri d'une colonne relance la requête avec les WHERE reconstruits.",
    "Le tri par clic sur un en-tête est fait par le poste client.",
    "`LIST_CLICK_COLUMN_CONTROL` est traité par `Gerer_Tri_ListeNumeroPiece`.",
    # l'appelant non lu affirme (F1), la relance reformulee (F2, F4), le tri vers les
    # clauses (F3)
    "`Gerer_Tri_ListeNumeroPiece` est appelee au clic sur un en-tete.",
    "L'explorateur rejoue la requete a chaque tri de colonne.",
    "Le tri d'une colonne repasse par `Initialiser_ClausesWhere_ListeNumeroPiece`.",
    "Trier une colonne relance le `Select()`.",
)
REFORMATE_TRI = ("Lu  dans la **documentation Ywpf** :\n`LIST_CLICK_COLUMN_CONTROL`.\n")


# ------------------------------------------------------------------------------------------------

@cas("#188 -- une colonne jointe se lit <Instance>.<Alias>_<Champ> ; l'exemple du standard, le "
     "prefixe qui separe deux homonymes, la variante as, la mesure")
def cas_188_accesseur():
    s = section(lire(PAGE), "## Lire une colonne d'une table jointe")
    assert s, "section « Lire une colonne d'une table jointe » absente"
    exiger(porteur(s, "<Instance>.<Alias>_<Champ>", "sans as"), "pas <Instance>.<Champ>", "#188")
    code = porteur(s, "rs_ElemGpa.Article_Des")
    exiger(code, "gattgpa100.dhsp:222", "ART AS Article", "Article.Des")
    exiger(porteur(s, "rs_ElemGpa.Affaire_Lib80"), "rs_ElemGpa.TypeArborescence_Lib80", "gattgpa100.dhsp:219-220")
    exiger(porteur(s, "as NomUnique"), "<Instance>.NomUnique", "« Select » du chapitre RecordSql")
    exiger(porteur(s, "1 687"), "286", ".dhsp", "607")
    return "regle, exemple gattgpa100.dhsp:222, homonymes, as, mesure"


@cas("#188 -- l'explorateur affiche le record de travail, pas la RecordSql ; la colonne ajoutee se "
     "recopie dans un hook de chargement ; le pattern quatre fichiers, en noms neutres")
def cas_188_explorateur():
    s = explorateur()
    assert s, "section « Explorateur » absente"
    exiger(porteur(s, "record de travail", "donnee=gtpceexp,des,gtpceexp"),
           "GTPCEEXP", "gteepceexp.dhsf", "pas a l'instance RecordSql", "ExploLigVtl", "LigneVentil",
           "recopi", "hook de chargement", "module de traitement", "#188")
    exiger(porteur(s, "UGtPceExp"), "zone reservee distributeur", "record de travail")
    exiger(porteur(s, "la surcharge du .dhsq"), "<SELECT>", "Article.ZZ_MonChamp")
    trois = porteur(s, "OverWrittenBy 'GTUTPCEEXP.dhop'")
    exiger(trois, "la recopie", "GTPCEEXP.ZZ_MonChamp = LigneVentil.Article_ZZ_MonChamp")
    exiger(porteur(s, "donnee=gtpceexp,zz_monchamp,gtpceexp"), "le masque")
    return "record de travail, recopie, quatre fichiers"


@cas("#935 -- un critere vit dans un enregistrement de selection dedie, jamais sur l'instance des "
     "colonnes ; liste fermee des phrases qui lient un critere a l'instance des colonnes")
def cas_935():
    s = explorateur()
    assert sous_section(s, "Criteres de selection et tri d'une colonne"), "sous-section des criteres absente"
    regle = porteur(s, "enregistrement de selection dedie", "GTSEL_Msk")
    exiger(regle, "jamais sur l'instance des colonnes du tableau", "GTSEL_Debut", "GTSEL_Fin",
           "Initialiser_ClausesWhere_ListeNumeroPiece", "<Vue>_Sel",
           # le filtre inter-agences se lit dans l'enregistrement d'echange, pas dans GTSEL_*
           "sauf le filtre des pieces inter-agences, lu dans GTPCE.Choix2(20)", "gtttpceexp.dhsp:183",
           "lit la valeur de ces variables au moment ou elle s'execute", "n'est pas lu", "#935")
    # le cas rapporte (#188 : colonne vide ; #935 : liste reduite), non reproduit, ne s'ecrit pas
    for retire in ("cas rapporte", "derniere ligne chargee", "restait vide a l'ecran", "liste reduite",
                   "cas rapportes"):
        assert plat(retire) not in plat(s), "vecu de partenaire non reproduit revenu : %r" % retire
    exiger(porteur(s, "Ajouter un critere a l'explorateur"), "gtsel_debut", "gtsel_fin",
           "Initialiser_ClausesWhere_ListeNumeroPiece", "EntetePiece")
    n_pages, n_vues = garde(sujet_critere, RELUES_CRITERE, FORMES_CRITERE, REFORMATE_CRITERE,
                            decoupe=phrases_entieres)
    return "regle et cas rapporte, ajout d'un critere ; %d pages lues, %d phrases sur un critere et l'instance " \
           "des colonnes, toutes relues ; %d formes refusees" % (n_pages, n_vues, len(FORMES_CRITERE))


@cas("#935 -- le tri d'une colonne : la doc Ywpf pour une liste quelconque, le source de l'explorateur "
     "(onglet tri, indice de tri, tri dynamique), le clic et la relance non lus ; liste fermee des phrases "
     "sur le tri ; provenance par origine")
def cas_tri():
    s = explorateur()
    # la doc Ywpf garde ses conditions, citees (saisie : point d'arret ; consultation ;
    # saisie de ligne : ignore par defaut) et sa formule « peut par exemple »
    exiger(porteur(s, "LIST_CLICK_COLUMN_CONTROL", "XmeListConsultDefault"), "liste quelconque",
           "« Evénements souris liés à l'objet tableau »", "XmeInput",
           "« le point d'arrêt paramétré dans Xwin pour ce tableau est exécuté »",
           "« la main est rendue au programme appelant »", "XmeListConsult",
           "« le programme récupère le contrôle »", "XmeListInput", "« sont normalement ignorés »",
           "« Arrêts en saisie de ligne »", "Harmony.TabClic",
           "« XmeListConsultDefault ne traite pas cet événement en standard »",
           "« peut par exemple le faire en effectuant un tri sur la colonne cliquée »")
    # le tri est pose sur ListeNumeroPiece, niveau entete -- pas « la RecordSql de la liste »
    exiger(porteur(s, "Gerer_Tri_ListeNumeroPiece", "OrderBy.AddOrder"), "gtttpceexp.dhsp:918",
           "pose le tri sur ListeNumeroPiece", "au niveau entete", "GTRSPCE.dhoq", "gtttpceexp.dhsp:44",
           "onglet tri", "GTSEL_Debut.Choix(11)", "gttcpceexp.dhsp:131-136",
           "Recuperer_Nomchamps_Selon_Tri_Et_Activate_Col", "traduit d'un indice de tri en nom de champ",
           "tri dynamique", "get_TriDynamique_Value")
    exiger(porteur(s, "Aucun source livre de l'explorateur"), "LIST_CLICK_COLUMN_CONTROL", "n'appelle",
           "si la requete est relancee", "non lu")
    exiger(porteur(s, "Provenance"), "lus dans le source", "dictionnaire gtfdd.dhsd",
           "hors du repertoire des sources", "interface des objets compiles", "documentation Ywpf",
           "Non lus", "relance de la requete", "GTSEL_Debut.Choix(2) = 2", "n'a pas ete verifie", "compile")
    n_pages, n_vues = garde(sujet_tri, RELUES_TRI, FORMES_TRI, REFORMATE_TRI, decoupe=phrases_entieres)
    return "doc Ywpf, source de l'explorateur, non lus, provenance ; %d pages lues, %d phrases sur le tri, " \
           "toutes relues ; %d formes refusees" % (n_pages, n_vues, len(FORMES_TRI))


@cas("Regle (#188) -- aucune convention de hook fixee : le hook de l'exemple du "
     "standard, lire le module de traitement (son interface si le source n'est pas livre)")
def cas_decision_hook():
    s = explorateur()
    exiger(porteur(s, "Quel hook de chargement"), "Aucune convention n'est fixee",
           "exemple du standard", "GTPCEEXP_Ligne_Chargement_Av", "LigneVentil est en ligne",
           "lire le module de traitement", "searching-erp-sources", "extract_dhop_protos.py",
           "Module livre sans source")
    # la section qu'on cite existe chez le skill cite
    assert "## module livre sans source" in plat(lire(os.path.join(RACINE_SKILLS, "searching-erp-sources",
                                                                 "SKILL.md"))), "section citee absente"
    n_pages, n_vues = garde(sujet_hook, RELUES_HOOK, FORMES_HOOK, REFORMATE_HOOK)
    return "bloc de la decision ; %d pages lues, %d phrases sur le hook ou la recopie, toutes relues ; " \
           "%d formes refusees" % (n_pages, n_vues, len(FORMES_HOOK))


@cas("Regle (#935) -- UGtSel cite comme l'emplacement prevu par le standard, sans "
     "l'imposer ; renvoi a managing-diva-dictionaries")
def cas_decision_ugtsel():
    s = explorateur()
    b = porteur(s, "UGtSel", "sans l'imposer")
    exiger(b, "200 octets", "managing-diva-dictionaries", "dhsd-surcharge-pattern.md")
    liens_resolus(PAGE, porteur(s, "UGtSel", "sans l'imposer", brut=True))
    n_pages, n_vues = garde(sujet_ugtsel, RELUES_UGTSEL, FORMES_UGTSEL, REFORMATE_UGTSEL)
    return "bloc, lien resolu ; %d pages lues, %d phrases sur UGtSel, toutes relues ; %d formes refusees" % (
        n_pages, n_vues, len(FORMES_UGTSEL))


@cas("Renvois -- generating-recordsql (nom lu en DIVA et dans un masque), manipulating-dhsf-screens "
     "(critere dans l'enregistrement de selection ; colonne d'explorateur liee au record de travail)")
def cas_renvois():
    # point 3 : la colonne simple d'une table jointe
    st = sous_section(lire(STRUCTURE), "Colonne simple d'une table jointe")
    assert st, "sous-section « Colonne simple d'une table jointe » absente de generating-recordsql"
    exiger(porteur(st, "<Instance>.<Alias>_<Champ>"), "donnee=<recordsql>,<alias>_<champ>,<instance>",
           "coding-diva-advanced", "« Lire une colonne d'une table jointe »")
    liens_resolus(STRUCTURE, porteur(st, "<Instance>.<Alias>_<Champ>", brut=True))
    assert titre_existe(PAGE, "Lire une colonne d'une table jointe"), "section cible absente"
    # point 4 : la puce des criteres de selection
    puce = porteur(lire(DHSF_SKILL), "Criteres de selection d'un zoom")
    exiger(puce, "enregistrement de selection dedie", "jamais sur l'instance des colonnes",
           "explorateur", "coding-diva-advanced", "« Explorateur »")
    liens_resolus(DHSF_SKILL, porteur(lire(DHSF_SKILL), "Criteres de selection d'un zoom", brut=True))
    # point 5 : la colonne ajoutee a un explorateur
    sec2 = section(lire(EDITION), "## 2.")
    exiger(porteur(sec2, "explorateur"), "record de travail", "hook de chargement", "module de traitement",
           "pas a l'instance RecordSql", "coding-diva-advanced", "« Explorateur »")
    liens_resolus(EDITION, porteur(sec2, "explorateur", brut=True))
    assert titre_existe(PAGE, "Explorateur"), "section cible absente"
    return "trois renvois, liens resolus, sections cibles presentes"


@cas("Sommaires -- les deux sections au « Contenu » de la page ; le SKILL.md (description, domaine 6) "
     "mene a la colonne jointe et a l'explorateur")
def cas_sommaires():
    texte = lire(PAGE)
    contenu = section(texte, "## Contenu")
    for entree in ("Lire une colonne d'une table jointe -- <Instance>.<Alias>_<Champ>",
                   "Explorateur -- le masque lit le record de travail, pas la RecordSql"):
        assert any(plat(l) == "- " + plat(entree) for l in contenu.splitlines()), "sommaire : %s" % entree
        assert titre_existe(PAGE, entree), "titre absent : %s" % entree
    md = lire(SOMMAIRE)
    fm = plat(md.split("---")[1])
    assert "colonne d'une table jointe" in fm and "explorateur" in fm, "description du SKILL.md"
    ligne = next((l for l in md.splitlines() if l.startswith("| 6 | RecordSql avance")), "")
    exiger(plat(ligne), "colonne d'une table jointe", "<Instance>.<Alias>_<Champ>", "explorateur",
           "recordsql-advanced.md")
    return "deux entrees de sommaire, description et domaine 6"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            print("  OK   %s\n         -> %s" % (titre, fn()))
        except Exception as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s: %s" % (titre, type(e).__name__, str(e)[:900]))
    print("\nBILAN : %d/%d cas OK" % (len(CAS) - len(echecs), len(CAS)) if not echecs
          else "\nBILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
