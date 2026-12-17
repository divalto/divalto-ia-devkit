# -*- coding: utf-8 -*-
"""Donnees de reference des regles de conversion (issues du standard X.3 -> X.10/X.13).

Toute evolution de regle se fait ici et dans reference/regles.md.
"""

# Options des Find_/Give_ : tout ce qui suit le premier de ces parametres
# n'est pas un champ de cle.
FIND_OPTIONS = {"allcolumns", "context", "handleerror", "ctretb", "conf", "ctrldteffet"}

# Lectab : tables dont la cle commence par un prefixe (TiCod, famno, statno) ;
# la cle est consideree blanche si le reste de la cle est blanc (gttm000 X.3).
TABLES_PREFIXE = {1, 2, 12, 14, 29, 34, 35, 72}
# Lectab : table a cle numerique ; cle blanche = 0.
TABLES_CLE_NUM = {24}
# Lectab : seule table ou le 4e argument (date de validite) a un effet.
TABLE_DATEE = 64
MSG_VALIDITE_T064 = 5864

# seek_<entite> dont le wrapper a disparu de la cible : remplacement observe
# dans le standard (X.3 -> X.10, 2164 fichiers compares).
#   cible     : fonction de remplacement
#   args      : "premier" = seulement le 1er argument d'origine ;
#               "identiques" = arguments d'origine recopies ;
#               "instance+identiques" = instance de Give_ puis arguments d'origine
#   todo      : pas de regle mecanique, suggestion pour le developpeur
#   "premier" ignore l'instance recordSQL quand la signature source commence par '&'.
#   "aucun"   = appel sans argument.
SEEK_DISPARUS = {
    "soc":     {"cible": "load_gtfdos", "args": "premier"},
    "dossier": {"cible": "load_gtfdos", "args": "premier"},
    "socgp":   {"cible": "load_gtfdos", "args": "premier"},
    "dossierprod": {"cible": "load_gtfdos", "args": "premier"},
    "psoc":    {"cible": "load_ppfdos", "args": "premier"},
    "cz":      {"cible": "load_ccfdos_common", "args": "aucun"},
    "ets":     {"cible": "load_gtfdos_ets", "args": "identiques"},
    "mdos":    {"todo": "seek_MDOS(dos) -> Load_A5fdos(dos) en contexte A5, Load_Gtfdos(dos) en gestion "
                        "commerciale (choix selon le contexte)"},
    "cets":    {"todo": "seek_CETS(etb) -> Load_ccfdos(MZ.DosCpt, etb) (dossier comptable a fournir)"},
    "ca":      {"todo": "seek_CA -> Load_gtfdos(MZ.Dos) en gestion commerciale, "
                        "Load_ccfdos(MZ.DosCpt) en comptabilite (choix selon le contexte)"},
    "muser":   {"todo": "seek_MUSER -> Seek_utilisateur(<instance recordSQL>, user) "
                        "(declarer l'instance, lire les champs dans l'instance)"},
    "tiers":   {"todo": "seek_TIERS -> Give_CLI / Give_FOU / Give_PRO / Give_VRP / Give_TIA "
                        "selon la nature du tiers"},
    "pcfidx":  {"todo": "seek_PCFIDX : pas d'equivalent direct, choisir selon la nature"},
}

# Repli quand la version source est inconnue (pas de signatures de reference) :
# seek_ survivants dont la signature a change de facon non detectable au seul
# nombre d'arguments (constate X.3 -> X.13).
SEEK_SIGNATURE_CHANGEE = {
    "art": "parametre artind ajoute : Seek_ART(ref) -> Seek_ART(ref, artind), le renseigner depuis le contexte",
    "sart": "parametre artind ajoute : Seek_SART(ref, sref1, sref2) -> (ref, sref1, sref2, artind)",
}

# R8 : anciennes fonctions de recherche que le standard a remplacees (cotm000.dhsp X.13) : ancien nom
# (minuscules) -> (remplacant, objet metier qui le definit). Les parametres different (un indice article
# insere, des options ajoutees) : l'appel n'est jamais reecrit, il est signale. Meme table que
# reference/regles.md (section R8) et que la section « Noms remplaces » du lexique du skill
# assisting-functional-question, dont une suite confronte les trois.
NOMS_REMPLACES = {
    "recherche_rfo": ("Find_ReapproFour", "gttmchkrfo"),
    "recherche_reapprofour": ("Find_ReapproFour", "gttmchkrfo"),
    "recherche_rcl": ("Find_RefClient", "gttmchkrcl"),
}

# Marqueurs de tracabilite (valides utilisateur).
MARQ_OK = ";@OMMIG"
MARQ_TODO = ";@OMTODO"

# Variables generees.
VAR_STATUT = "OMMIG_St"
VAR_STATUT_DECL = "2,0"
PREFIXE_INSTANCE = "wOM_"
