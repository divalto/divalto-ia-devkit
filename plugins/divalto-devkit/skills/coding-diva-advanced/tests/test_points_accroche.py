#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""La carte des points d'accroche de la piece, et celle de l'impression.

Plusieurs partenaires ont pose du code dans un hook de la saisie de piece qui ne partait pas quand ils
le croyaient : une ecriture greffee sur `ENT_Write_Av` partait a la creation et jamais en
modification ; un calcul pose sur `ENT_Chargement_Ap` ne produisait rien en validation ; un controle
qui relisait la piece en base ne se declenchait pas en creation ; un autre cherchait, a l'impression,
un point de refus qui n'existe pas. Rien dans le skill ne disait quand part chaque hook.

Ce que la carte affirme vient d'un essai dans l'ERP (une trace dans chaque hook ; creation et
modification d'une commande client, validation en BL d'une commande client et d'une commande
fournisseur, programme `gtpppce000`, standard X.13), du code livre du standard ou de la structure du
graphe -- jamais d'une hypothese : rien de non confirme n'est livre.
Les sequences de l'essai sont gardees ici telles qu'elles ont ete relevees ; elles ne se recalculent
pas (le test n'a ni ERP ni pack standard).

Lancer :
    py coding-diva-advanced/tests/test_points_accroche.py
"""
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
from _communs import bloc, lire_si, nu, section  # noqa: E402

CARTE = os.path.join(SKILL, "reference", "points-accroche-piece.md")
IMPRESSION = os.path.join(SKILL, "reference", "points-accroche-impression-piece.md")
SOMMAIRE = os.path.join(SKILL, "SKILL.md")
CAS = []

# L'essai : ordre releve dans le livre de bord, par action.
ESSAI = {
    "Creation d'une piece": ["ENT_Creation_Init", "ENT_Controle_Fin", "ENT_Write_Av", "ENT_Chargement_Ap"],
    "Modification d'une piece existante": ["ENT_Modification_Av", "ENT_Chargement_Ap", "ENT_Controle_Fin",
                                           "ENT_Principale_Rewrite_Av", "ENT_Chargement_Ap"],
    "Validation (commande en BL)": ["ENT_Validation_Av", "ENT_Creation_Init", "ENT_Controle_Fin", "ENT_Write_Av"],
}
RESERVES = ("a confirmer", "non verifie", "probablement", "sans doute", "il semble", "a priori", "hypothese")
# Les deux tableaux de la page d'impression, cellule par cellule, tels que les scripts de mesure les ont
# rendus : un compte juste ne suffit pas -- deux genres permutes, une routine renommee, un nombre de
# sites ou un appelant change gardaient 50 + 10 et 28 / 34.
# Genere par gen_table_impression.py / gen_table_lanceurs.py (sources du pack X.13 et graphe X.13,
# 2026-11-03), en meme temps que la page : a regenerer ensemble, jamais a la main.
ATTENDU_POINTS = [
    ('`Piece_Imp_Allo_Imprimer` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imprimer`'),
    ('`Piece_Imp_AlloGrp_Imprimer` (`gttmpce.dhsp`)', '`Procedure`', 'modules : 3 site(s)', '`gttmpce.dhsp:Piece_Imp_Allo_Imprimer`'),
    ('`Piece_Imp_Ap` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imprimer`'),
    ('`Piece_Imp_Bl_Debut` (`gttmpce.dhsp`)', '`Procedure`', 'aucun appel trouve, ni ici ni au graphe', '--'),
    ('`Piece_Imp_Bl_Fin` (`gttmpce.dhsp`)', '`Procedure`', "masques d'impression : 92 site(s)", '--'),
    ('`Piece_Imp_Bloc_Ctm_Av` (`gttmpce.dhsp`)', '`Procedure`', "masques d'impression : 4 site(s)", '--'),
    ('`Piece_Imp_Bloc_Entete_Ap` (`gttmpce.dhsp`)', '`Procedure`', "masques d'impression : 56 site(s)", '--'),
    ('`Piece_Imp_Bloc_Entete_Av` (`gttmpce.dhsp`)', '`Procedure`', "masques d'impression : 56 site(s)", '--'),
    ('`Piece_Imp_Calcul_Report` (`gttmpce.dhsp`)', '`Procedure`', 'modules : 2 site(s)', '`gttmpce.dhsp:Piece_Imp_Ligne_Ap`, `gttmpce.dhsp:Piece_Imp_Ligne_Cpl`'),
    ('`Piece_Imp_Calculer_QuantiteCde` (`gttmpce.dhsp`)', '`Procedure`', 'aucun appel trouve, ni ici ni au graphe', '--'),
    ('`Piece_Imp_Cde_Debut` (`gttmpce.dhsp`)', '`Procedure`', 'aucun appel trouve, ni ici ni au graphe', '--'),
    ('`Piece_Imp_Cde_Fin` (`gttmpce.dhsp`)', '`Procedure`', "masques d'impression : 92 site(s)", '--'),
    ('`Piece_Imp_Cgv` (`gttmpce.dhsp`)', '`Procedure`', "masques d'impression : 42 site(s)", '--'),
    ('`Piece_Imp_Cgv_Ap` (`gttmpce.dhsp`)', '`Procedure`', "masques d'impression : 42 site(s)", '--'),
    ('`Piece_Imp_Composant_Av` (`gttmpce.dhsp`)', '`Procedure`', "masques d'impression : 92 site(s)", '--'),
    ('`Piece_Imp_Controle_Vtl_Perso` (`gttmpce.dhsp`)', '`Function Char`', 'aucun appel trouve, ni ici ni au graphe', '--'),
    ('`Piece_Imp_Cumul_Taxe` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imp_Traiter_Ligne`, `gtpmpce.dhsp:Piece_Imp_Traiter_Une_Ligne`'),
    ('`Piece_Imp_Cumul_Taxe_Total` (`gttmpce.dhsp`)', '`Procedure`', 'aucun appel trouve, ni ici ni au graphe', 'absent du graphe'),
    ('`Piece_Imp_Date_factureAssociee` (`gttmpce.dhsp`)', '`Procedure`', 'modules : 1 site(s)', '`gttmpce.dhsp:Piece_Imp_Entete_Av`'),
    ('`Piece_Imp_Document_Ap` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imprimer`'),
    ('`Piece_Imp_Document_Av` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imprimer`'),
    ('`Piece_Imp_Echeance` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imp_Traiter_Pied`'),
    ('`Piece_Imp_EcoTaxes` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imp_Imprimer_Ligne`'),
    ('`Piece_Imp_Ecotaxes_Av` (`gttmpce.dhsp`)', '`Function Int`', 'modules : 3 site(s)', '--'),
    ('`Piece_Imp_Ecotaxes_Ligne_Av` (`gttmpce.dhsp`)', '`Procedure`', 'modules : 1 site(s)', '`gttmpce.dhsp:Traiter_EcoTaxes`'),
    ('`Piece_Imp_Entete_Av` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imprimer`'),
    ('`Piece_Imp_EST_STI` (`gttmpce.dhsp`)', '`Function Char`', 'aucun appel trouve, ni ici ni au graphe', '--'),
    ('`Piece_Imp_Fct_Info_Cli` (`gttmpce.dhsp`)', '`Function Int`', 'modules : 1 site(s)', '`gttmpce.dhsp:Piece_Imp_Entete_Av`'),
    ('`Piece_Imp_G4MVTL_Insertion` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imp_Charger_Vtl`'),
    ('`Piece_Imp_G4T1_Write_Av` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imp_Imprimer_Ligne`'),
    ('`Piece_Imp_Imprimer_Ligne_Attributs_Cfg` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imp_Imprimer_Ligne`'),
    ('`Piece_Imp_Ligne_Achat_Av` (`gttmpce.dhsp`)', '`Procedure`', "masques d'impression : 21 site(s)", '--'),
    ('`Piece_Imp_Ligne_Ap` (`gttmpce.dhsp`)', '`Procedure`', "masques d'impression : 3 site(s)", '--'),
    ('`Piece_Imp_Ligne_Cpl` (`gttmpce.dhsp`)', '`Procedure`', "masques d'impression : 181 site(s)", '--'),
    ('`Piece_Imp_Ligne_CplSousRef` (`gttmpce.dhsp`)', '`Procedure`', "masques d'impression : 89 site(s)", '--'),
    ('`Piece_Imp_Ligne_Cumul` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imp_Traiter_Une_Ligne`'),
    ('`Piece_Imp_Ligne_Read_Ap` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imp_Imprimer_Ligne`'),
    ('`Piece_Imp_Ligne_Rupture` (`gttmpce.dhsp`)', '`Function Char`', '--', '`gtpmpce.dhsp:Piece_Imp_Traiter_Une_Ligne`'),
    ('`Piece_Imp_Ligne_Secable` (`gttmpce.dhsp`)', '`Function Int`', 'modules : 2 site(s)', '--'),
    ('`Piece_Imp_Ligne_Vente_Av` (`gttmpce.dhsp`)', '`Procedure`', "masques d'impression : 71 site(s)", '--'),
    ('`Piece_Imp_Mention_Garantie` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imprimer`'),
    ('`Piece_Imp_Mentions_CERFA` (`gttmpce.dhsp`)', '`Procedure`', 'modules : 1 site(s)', '`gttmpce.dhsp:Piece_Imp_Entete_Av`'),
    ('`Piece_Imp_Mentions_Obligatoires` (`gttmpce.dhsp`)', '`Procedure`', 'modules : 1 site(s)', '`gttmpce.dhsp:Piece_Imp_Entete_Av`'),
    ('`Piece_Imp_Offre_Decomposition` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imp_Imprimer_Ligne`'),
    ('`Piece_Imp_Offre_Qte_Affectation` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imp_Imprimer_Ligne`'),
    ('`Piece_Imp_Reglement_Imprimer` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imprimer`'),
    ('`Piece_Imp_Reliquat_Av` (`gttmpce.dhsp`)', '`Procedure`', "masques d'impression : 29 site(s)", '--'),
    ('`Piece_Imp_RemisesAttribuees` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imp_Imprimer_Ligne`'),
    ('`Piece_Imp_Rewrite_ENT` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imp_Traiter_Pied`'),
    ('`Piece_Imp_Stn_Nomenclature` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imp_Imprimer_Ligne`'),
    ('`Piece_Imp_Traite` (`gttmpce.dhsp`)', '`Procedure`', "masques d'impression : 2 site(s)", '--'),
    ('`Piece_Imp_Traiter_Ligne_Ap` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imp_Traiter_Ligne`'),
    ('`Piece_Imp_Traiter_Pied_av` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imp_Traiter_Pied`'),
    ('`Piece_Imp_Traiter_Une_Ligne_Av` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imp_Traiter_Une_Ligne`'),
    ('`Piece_Imp_Traiter_Une_Ligne_Devis` (`ggttdto001.dhsp`)', '`Function Char`', '--', '`gtpmpce.dhsp:Piece_Imp_Traiter_Une_Ligne`'),
    ('`Piece_Imp_Tri_Liste_alo` (`gttmpce.dhsp`)', '`Function Long`', 'modules : 1 site(s)', '`gttmpce.dhsp:Piece_Imp_Allo_Imprimer`'),
    ('`Piece_Imp_Tri_Liste_Vtl` (`gttmpce.dhsp`)', '`Function Long`', '--', '`gtpmpce.dhsp:Piece_Imp_Traiter_Une_Ligne`, `gtpmpce.dhsp:Piece_Imprimer`'),
    ('`Piece_Imp_Tri_Liste_Vtl_Manutcod` (`gttmpce.dhsp`)', '`Function Long`', '--', '`gtpmpce.dhsp:Piece_Imp_Traiter_Une_Ligne`'),
    ('`Piece_Imp_TTC_Pied` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imp_Traiter_Pied`'),
    ('`Piece_Imp_Vtl_LotFabrique` (`gttmpce.dhsp`)', '`Procedure`', '--', '`gtpmpce.dhsp:Piece_Imp_Imprimer_Ligne`'),
]
ATTENDU_LANCEURS = [
    ('`gappgpa100.dhsp`', '`Facturation_Imprimer`'),
    ('`ggppdto001.dhsp`', '`Devis_Imprimer`'),
    ('`ggppsti100.dhsp`', '`STR_Imprimer_Cde`'),
    ('`ggppsti110.dhsp`', '`BL_TransfertDepot_Fournisseur_Enregistrer`, `Cmd_Interne_WMS_Enregistrer`'),
    ('`ggppsti120.dhsp`', '`BL_Interne_Envoi_Enregistrer`, `BL_Interne_Retour_Enregistrer`, `Cmd_Interne_WMS_Enregistrer`'),
    ('`ggppsti300.dhsp`', '`Imprimer_Piece`'),
    ('`ggppstr100_sql.dhsp`', '`STR_Imprimer_Cde`'),
    ('`ggppstr110.dhsp`', '`BL_Fournisseur_Enregistrer`, `Cmd_Interne_WMS_Enregistrer`'),
    ('`ggppstr120.dhsp`', '`BL_Fournisseur_Envoi_Enregistrer`, `BL_Fournisseur_Retour_Enregistrer`, `Cmd_Interne_WMS_Enregistrer`'),
    ('`ggppstr300_sql.dhsp`', '`Imprimer_Piece`'),
    ('`ggppstr500.dhsp`', '`STR_Imprimer_Cde`'),
    ('`gtpp240_sql.dhsp`', '`Traiter_Facture_Pied`'),
    ('`gtpp300_sql.dhsp`', '`Imprimer_Piece`'),
    ('`gtpp420.dhsp`', '`Traiter_Impression`'),
    ('`gtpp420_sql.dhsp`', '`Traiter_Impression`'),
    ('`gtppbex100.dhsp`', '`CaseCommun`'),
    ('`gtppbex300.dhsp`', '`Imprimer_BL`'),
    ('`gtppctm200.dhsp`', '`BL_Client_Valider`'),
    ('`gtppdtrfa200.dhsp`', '`Impression_Facture`'),
    ('`gtppgim010.dhsp`', '`PieceImprimer`'),
    ('`gtppgim300.dhsp`', '`BL_Imprimer`'),
    ('`gtpppceexp_sql.dhsp`', '`Imprimer_Piece_Select`'),
    ('`gtpppmom001.dhsp`', '`Saisie_Page_15_Imprimer_Piece`'),
    ('`gtppslr002.dhsp`', '`BL_Imprimer`'),
    ('`gtppstn100.dhsp`', '`STN_Imprimer_Cde`'),
    ('`gttt545.dhsp`', '`Integration_BL_Ap`'),
    ('`wmpm000.dhsp`', '`Piece_Imprimer_WMS`'),
    ('`wmpprf004.dhsp`', '`ImprimerPiece`'),
]


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def plat(t):
    t = "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")
    return " ".join(nu(t).split())


def ligne(texte, debut):
    """La ligne de table qui commence par `debut` (apres `| `), aplatie ; '' si absente."""
    for l in texte.splitlines():
        if nu(l).strip().startswith("| " + debut + " |") or nu(l).strip().startswith("| " + debut):
            return plat(l)
    return ""


def cellules(texte, hook):
    """Les cellules de la ligne de la carte qui decrit `hook`."""
    l = ligne(section(texte, "## Carte des hooks de l'en-tete"), hook)
    return [c.strip() for c in l.strip().strip("|").split("|")] if l else []


def dans_l_ordre(texte, noms):
    pos, i = [], 0
    for n in noms:
        j = texte.find(n, i)
        if j < 0:
            return False
        pos.append(j)
        i = j + len(n)
    return True


@cas("1. Les deux pages existent et le sommaire du skill y mene (domaine et references)")
def cas_sommaire():
    s = lire_si(SOMMAIRE)
    dom = bloc(nu(s), "| 11 | Points d'accroche de la piece |")
    assert lire_si(CARTE) and lire_si(IMPRESSION), "page absente"
    assert "points-accroche-piece.md" in dom and "points-accroche-impression-piece.md" in dom, dom[:200]
    refs = section(s, "## References")
    assert "(reference/points-accroche-piece.md)" in refs and "(reference/points-accroche-impression-piece.md)" in refs
    # la description declenche le skill : un declencheur court, dans la limite de 1 024 caracteres,
    # sans `: ` (scalaire plie)
    lignes = s.replace("\r\n", "\n").split("\n---", 1)[0].split("\n")
    i = next(k for k, l in enumerate(lignes) if l.startswith("description:"))
    bloc_desc = []
    for l in lignes[i + 1:]:
        if l and not l.startswith(" "):
            break
        bloc_desc.append(l.strip())
    desc = " ".join(x for x in bloc_desc if x)
    declencheur = "Hooks de la saisie et de l'impression d'une piece (ENT_Write_Av...)."
    assert lignes[i].strip() == "description: >" and declencheur in desc and len(desc) <= 1024, (len(desc), desc[-200:])
    assert ": " not in declencheur
    return "domaine 11, deux references, declencheur dans la description (%d caracteres)" % len(desc)


@cas("2. L'ordre des hooks de l'essai, par action : creation, modification, validation (sans Chargement_Ap)")
def cas_ordre():
    t = lire_si(CARTE)
    sec = section(t, "## La saisie d'une piece : l'ordre des hooks")
    for action, noms in ESSAI.items():
        l = ligne(sec, action)
        assert l and dans_l_ordre(l, noms), "%s : %r" % (action, l[:200])
    v = ligne(sec, "Validation (commande en BL)")
    assert "(deux fois)" in v and "aucun ENT_Chargement_Ap" in v, v
    assert "a chaque piece affichee" in ligne(sec, "Interrogation")
    return "3 sequences de l'essai, dans l'ordre"


@cas("3. La portee des deux hooks d'ecriture : ENT_Write_Av en creation et validation, pas en modification ; "
     "ENT_Principale_Rewrite_Av en modification, pas en creation")
def cas_portee_ecriture():
    t = lire_si(CARTE)
    w, r = cellules(t, "ENT_Write_Av"), cellules(t, "ENT_Principale_Rewrite_Av")
    assert len(w) >= 6 and len(r) >= 6, (w, r)
    assert w[2].startswith("creation, validation") and "pas en modification" in w[2], w[2]
    assert r[2].startswith("modification") and "pas en creation" in r[2], r[2]
    fait = plat(section(t, "## La saisie d'une piece : l'ordre des hooks"))
    assert "ENT_Write_Av ne part pas en modification ; ENT_Principale_Rewrite_Av ne part pas en creation" in fait
    conduite = plat(bloc(t, "**1. Une logique a chaque enregistrement"))
    for attendu in ("une procedure, appelee des deux hooks d'ecriture", "G1_ENT_Maj_EnCours",
                    "dans l'un et dans l'autre", "l'essai le confirme"):
        assert attendu in conduite, "conduite 1 -- absent : %s" % attendu
    # l'essai suffit : le vecu du partenaire qu'il reproduit n'apporte rien a la regle
    assert "un partenaire l'a vecu" not in conduite, "conduite 1 -- l'anecdote du partenaire est revenue"
    return "Write_Av : creation, validation ; Principale_Rewrite_Av : modification"


@cas("4. Validation : la piece d'origine dans ENTOri, la nouvelle sans numero ; Chargement_Ap ne part pas ; "
     "le mode ne suffit pas, la fonction distingue")
def cas_validation():
    t = lire_si(CARTE)
    ch = cellules(t, "ENT_Chargement_Ap")
    assert ch and "pas pendant la validation d'une commande en BL" in ch[2] and "jamais" not in ch[2], ch
    ci = cellules(t, "ENT_Creation_Init")
    assert ci and "deux fois" in ci[2] and "sans numero" in ci[3] and "ENTOri : la piece d'origine" in ci[3], ci
    va = cellules(t, "ENT_Validation_Av")
    assert va and "entree en validation" in va[2] and "jamais a la creation ni a la modification" in va[2], va
    c2 = plat(section(t, "## Conduites a tenir"))
    for attendu in ("lire la piece d'origine dans ENTOri",
                    "Un calcul pose dans ENT_Chargement_Ap ne part pas pendant la validation d'une commande en BL",
                    "(la seule validation jouee)", "Public RecordDiva gtpmpce.IndicateursPiece Flg",
                    "LireProgrammeFonction = C_Fonction_Validation", "s'executer deux fois",
                    "Le mode ne suffit pas a reconnaitre une validation", "le mode vaut encore l'interrogation (1)",
                    "ENT_Validation_Av n'est pas le controle de fin"):
        assert attendu in c2, "conduites -- absent : %s" % attendu
    return "ENTOri, Chargement_Ap absent, fonction et non mode"


@cas("5. Le controle : en creation pas encore d'en-tete en base ; en modification l'en-tete n'est pas encore "
     "reecrit ; le contrat de ENT_Controle_Fin, ses deux clauses")
def cas_controle():
    t = lire_si(CARTE)
    cf = cellules(t, "ENT_Controle_Fin")
    assert cf and "avant l'ecriture" in cf[2] and "pas encore d'en-tete en base" in cf[3] \
        and "l'en-tete n'est pas encore reecrit" in cf[3], cf
    assert "erreurs bloquantes" in cf[4] and "gtttpce000.dhsp" in cf[4] and "apres chaque erreur" not in cf[4], cf[4:5]
    assert "une partie de ses Mes_Alert ne posent pas de 'N'" in cf[4] \
        and "certains 'N' sont poses sans Mes_Alert dans la fonction" in cf[4] and "sans message" not in cf[4], cf[4]
    s3 = plat(section(t, "## Conduites a tenir"))
    for attendu in ("pas encore d'en-tete en base", "Controler sur les records que le hook recoit",
                    "l'en-tete n'est pas encore reecrit quand le controle part",
                    "Seek_EntetePiece sous Flg.ProgrammeMode = C_Mode_Modification"):
        assert attendu in s3, "conduite 3 -- absent : %s" % attendu
    for retire in ("ne ramene rien", "laisse tout passer", "Lire d'autres pieces"):
        assert retire not in s3, "conduite 3 -- deduction non mesuree : %s" % retire
    return "creation : pas d'en-tete en base ; modification : en-tete pas encore reecrit, relu sous le mode"


@cas("6. Chaque ligne de la carte dit son appelant au graphe, et la page nomme ses trois sources")
def cas_sources():
    t = lire_si(CARTE)
    hooks = ("ENT_Creation_Init", "ENT_Modification_Av", "ENT_Chargement_Ap", "ENT_Controle_Fin",
             "ENT_Write_Av", "ENT_Principale_Rewrite_Av", "ENT_Validation_Av")
    vides = [h for h in hooks if len(cellules(t, h)) < 6 or not cellules(t, h)[5].strip("- ")]
    assert not vides, "appelant absent : %s" % vides
    intro = plat(t.split("## Contenu", 1)[0])
    for attendu in ("essai dans l'ERP", "code livre du standard", "structure du graphe"):
        assert attendu in intro, "source non nommee : %s" % attendu
    return "%d lignes, trois sources" % len(hooks)


@cas("7. Selection d'un traitement par lot : la fonction du traitement ET le hook du lecteur, la regle du "
     "choix, un filtre se reecrit dans le traitement que lance le menu")
def cas_selection():
    t = plat(section(lire_si(CARTE), "## Selection des pieces d'un traitement par lot"))
    assert "EntetePiece_ReaderSelect_Av" not in t, "nom deduit : aucun hook Reader du standard ne le porte"
    for attendu in ("Selection_Entete", "gttt420_sql.dhsp", "OverWrittenBy \"GTUT420_SQL.dhop\"",
                    "<Nom>_ReaderSelect_Av", "nom du RecordSql que lit le programme, pas par celui de l'instance",
                    "Facture_ReaderSelect_Av(&Facture)",
                    "ses declarations ne sont dans aucun source livre",
                    "le plus optimise, puisque la requete SQL filtre",
                    "tous les criteres ne s'y expriment pas", "fonction de selection du traitement",
                    "Un filtre ne se recopie pas d'un traitement a l'autre", "Le filtre se reecrit dans le traitement que lance le menu"):
        assert attendu in t, "selection -- absent : %s" % attendu
    assert "appelant se lit" not in t, "generalisation non mesuree sur l'appelant des hooks Reader"
    return "deux points, regle, reecriture"


@cas("8. Impression : ce qui n'existe pas (aucun refus, Document_Av sans retour, aucune valeur XMINEXT ne "
     "l'arrete, page de la documentation citee) ; ce qui existe en amont")
def cas_impression():
    t = lire_si(IMPRESSION)
    n = plat(section(t, "## Ce qui n'existe pas"))
    for attendu in ("Aucun des 60 points Piece_Imp_ n'est declare comme un refus de l'impression", "50 procedures",
                    "10 fonctions", "Piece_Imp_Traiter_Une_Ligne_Devis", "C_RESULT_REFUSEE",
                    "Piece_Imp_Document_Av", "procedure sans parametre ni retour", "XMINEXT_DEFAUT",
                    "XMINEXT_SAUT_BLOC", "XMINEXT_AUTRE_BLOC", "Retour a l'impression apres un point de traitement",
                    "Aucune n'arrete le document", "ne les presente pas comme tels", "ce point n'existe pas"):
        assert attendu in n, "ce qui n'existe pas -- absent : %s" % attendu
    # le commentaire de Piece_Imp_Traiter_Une_Ligne_Devis ne dit pas ce que vaut 'N' : la page ne le lui prete pas
    assert "dans le sens que dit son commentaire" not in n, "un sens de 'N' prete a un commentaire qui ne le dit pas"
    a = plat(section(t, "## Ce qui existe en amont"))
    for attendu in ("Traitement_impression_av", "Selection_Entete", "aucun des 27 autres fichiers",
                    "ENT_Critere", "celle que lance le choix de menu"):
        assert attendu in a, "amont -- absent : %s" % attendu
    return "trois absences, deux points en amont"


@cas("9. Impression : les tableaux sont complets -- 28 fichiers / 34 routines qui lancent l'impression, 60 "
     "points dont 50 procedures et 10 fonctions ; aucune colonne d'effet")
def cas_tableaux():
    t = lire_si(IMPRESSION)
    lanceurs = [l for l in section(t, "## Qui lance l'impression").splitlines() if l.startswith("| `")]
    routines = sum(len(re.findall(r"`[^`]+`", l.split("|")[2])) for l in lanceurs)
    assert len(lanceurs) == 28 and routines == 34, (len(lanceurs), routines)
    assert "34 routines appelantes dans 28 fichiers" in plat(t)
    livres = [l for l in lanceurs if not re.match(r"\| `..p[pm]", l)]
    assert len(livres) == 1 and "gttt545.dhsp" in livres[0], livres
    points = [l for l in section(t, "## Les 60 points").splitlines() if l.startswith("| `Piece_Imp_")]
    genres = [l.split("|")[2].strip() for l in points]
    assert len(points) == 60, len(points)
    assert genres.count("`Procedure`") == 50 and sum(g.startswith("`Function") for g in genres) == 10, genres
    entete = [l for l in t.splitlines() if l.startswith("| Point d'accroche")]
    assert entete and "effet" not in entete[0].lower(), entete
    return "28 / 34, 60 = 50 + 10"


@cas("10. Rien de non confirme dans les deux pages : ni reserve, ni contournement d'impression")
def cas_confirme():
    trouves = []
    for chemin in (CARTE, IMPRESSION):
        p = plat(lire_si(chemin)).lower()
        trouves += ["%s : %s" % (os.path.basename(chemin), r) for r in RESERVES if r in p]
    p = plat(lire_si(IMPRESSION)).lower()
    trouves += ["contournement : %s" % r for r in ("bloc d'avis", "contournement", "a la place des lignes") if r in p]
    assert lire_si(CARTE) and not trouves, trouves
    return "aucune reserve, aucun contournement"


@cas("11. Defaut ancien : le prefixe d'un hook du lecteur est le nom du RecordSql, pas celui du module "
     "(recordsql-advanced.md), avec la definition de generating-recordsql mot pour mot")
def cas_prefixe_instance():
    def definition(chemin):
        t = lire_si(chemin).replace("\r\n", "\n")
        d = t.split("## Callbacks modules", 1)[1].split("\n### ", 1)[0] if "## Callbacks modules" in t else ""
        return " ".join(d.split())
    ici = definition(os.path.join(SKILL, "reference", "recordsql-advanced.md"))
    la = definition(os.path.join(os.path.dirname(SKILL), "generating-recordsql", "reference",
                                 "recordsql-api-reference.md"))
    assert "prefixe du module." not in ici and "`XXXX` = le **nom du RecordSql**" in ici \
        and "que declare la macro" not in ici, ici[:200]
    # aucune generalisation non mesuree sur l'appelant (les appelants des hooks Reader ne sont pas comptes)
    for page in (ici, la):
        assert "appelant se lit" not in page and "l'appelant n'est pas livre" not in page, \
            "generalisation non mesuree sur l'appelant"
        assert "ne dit pas lequel compte" not in page \
            and "le hook reste `Facture_ReaderSelect_Av`" in page, "regle absente : %s" % page[-500:]
    assert "Facture_ReaderSelect_Av(&Facture)" in ici and "18 des 20 declarations de hooks Reader" in ici, ici[:300]
    assert ici == la, "les deux pages divergent :\n%s\n%s" % (ici[:200], la[:200])
    return "nom du RecordSql, meme texte dans les deux skills"


@cas("12. Les modes releves par l'essai, cellule par cellule, et la portee de « validation » dite")
def cas_modes():
    t = lire_si(CARTE)
    ci, mo, va = cellules(t, "ENT_Creation_Init"), cellules(t, "ENT_Modification_Av"), cellules(t, "ENT_Validation_Av")
    assert ci and "creation (mode 3)" in ci[2] and "validation (mode 3, fonction 2)" in ci[2], ci
    assert mo and "mode encore a 1 (interrogation)" in mo[2], mo
    assert va and "(mode 1, fonction 2)" in va[2], va
    intro = plat(section(t, "## Carte des hooks de l'en-tete"))
    assert "Validation est ici la validation d'une commande en BL, client et fournisseur" in intro.replace("« ", "").replace(" »", ""), intro[:400]
    return "modes 3 / 3+2 / 1 / 1+2, validation commande en BL"


@cas("13. Les deux tableaux de l'impression portent, cellule par cellule, ce que les scripts ont rendu")
def cas_contenu_tableaux():
    t = lire_si(IMPRESSION)

    def rangees(sec, debut):
        return [tuple(c.strip() for c in l.strip().strip("|").split("|"))
                for l in section(t, sec).splitlines() if l.startswith(debut)]
    points = rangees("## Les 60 points", "| `Piece_Imp_")
    lanceurs = rangees("## Qui lance l'impression", "| `")
    ecarts = [("page", p, "script", a) for p, a in zip(points, ATTENDU_POINTS) if p != a]
    assert len(points) == len(ATTENDU_POINTS) and not ecarts, (len(points), ecarts[:3])
    ecarts = [("page", p, "script", a) for p, a in zip(lanceurs, ATTENDU_LANCEURS) if p != a]
    assert len(lanceurs) == len(ATTENDU_LANCEURS) and not ecarts, (len(lanceurs), ecarts[:3])
    return "%d points, %d lanceurs identiques a la sortie des scripts" % (len(points), len(lanceurs))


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
