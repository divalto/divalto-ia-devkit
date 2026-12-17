#!/usr/bin/env python3
"""Surcharges de masque : chaque compagnon `_base` est-il le standard sur lequel sa surcharge a
ete construite ? Et de quel standard est-il la copie ?

Un masque de surcharge `<nom>u.dhsf` garde dans `[masque]` l'horodatage d'en-tete du standard
sur lequel il a ete construit (`date_modif_base`) ; son compagnon `<nom>_base.dhsf` est la copie
de ce standard. Dans un couple sain, les deux valeurs sont egales. Un ecart dit que le compagnon
a ete reecrit apres coup :

- remplace par une autre version du standard sans rejouer le merge : la comparaison au nouveau
  standard ne verra AUCUN ecart, puisque le compagnon est deja ce standard ;
- modifie dans l'editeur : ses ajouts seront lus comme des suppressions du standard.

Dans les deux cas, la comparaison au nouveau standard ne donne plus un resultat fiable : le
couple est a traiter AVANT elle.

Quand les standards sont donnes, chaque compagnon est aussi compare, octet pour octet, au masque
du meme nom dans le standard de la version d'origine (`--standard-source`) et dans celui de la
version cible (`--standard-cible`, ou le `cheminbases` d'un `.dhpt` passe a `--projet`). Son
empreinte dit ou en est la mise a niveau de chaque couple (compagnon encore egal au standard
d'origine, ou deja egal a la cible), trouve le compagnon modifie que les dates ne voient pas
(egal a aucun des deux : `desynchronise`) et celui qui n'a de masque du meme nom dans aucun des
deux (`sans_antecedent`) ; elle partage les couples entre standard modifie (vrai merge) et
standard inchange (passage mecanique).

Usage :
    py manipulating-dhsf-screens/scripts/check_compagnons_surcharge.py \\
        --sources "<repertoire des sources du projet>" \\
        [--sources "<autre repertoire de sources>"] \\
        [--standard-source "<sources du standard de la version d'origine>"] \\
        [--standard-cible "<sources du standard de la version cible>"] \\
        [--projet "<projet de surcharge>.dhpt"] \\
        [--addon "<sources d'un AddOn declare dans l'implicite>"]

Un couple est reconnu par `surcharge=oui` dans `[masque]`, ou par un `<nom>_base.dhsf` present
a cote d'un `<nom>u.dhsf`. Le suffixe `u` seul ne suffit pas : des masques du standard finissent
par cette lettre sans etre des surcharges. Un `<nom>_base.dhsf` sans `<nom>u.dhsf` a cote est
un compagnon sans surcharge.

Ce que le controle NE fait PAS, et le dit dans sa sortie (`ne_verifie_pas`) : il ne cherche
aucun standard de lui-meme (seuls les repertoires passes sont lus), il ne parcourt pas les
sous-repertoires (il les liste dans `non_controle`), il n'examine pas les masques imprimante
`.dhsi` (leurs compagnons sont listes dans `non_controle` ; le skill manipulating-dhsi-screens les
compare).

Sortie JSON sur stdout, resume lisible sur stderr.
Exit : 0 = rien a traiter
       1 = au moins un couple en ecart, incontrolable, desynchronise ou sans antecedent (sauf
           copie exacte d'un masque d'AddOn passe a `--addon`), un compagnon sans surcharge, ou
           aucune surcharge trouvee
       2 = erreur d'usage (repertoire absent, `cheminbases` vide, illisible ou non relatif,
           meme repertoire des deux cotes, `--addon` sans standard)
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dhsf_parser import parse_dhsf  # noqa: E402

SUFFIXE_BASE = "_base"
# `SetModuleInfo('$Id: gtez400_sql.dhsf 171195 2024-09-02 15:46:42Z gl $')` : revision et date
# du standard (une ligne par masque livre, mesure sur les 3 249 masques du standard X.13).
RE_ID = re.compile(rb"\$Id:\s+\S+\s+(\d+)\s+(\d{4}-\d{2}-\d{2})")
RE_CHEMINBASES = re.compile(r'^cheminbases\s*=\s*(?:"([^"]*)"|(\S*))', re.IGNORECASE)
# Les empreintes qui laissent un couple a traiter : egal a aucun des deux standards (modifie hors
# process, le merge partirait d'un faux point de reference), ou sans masque du meme nom dans
# aucun des deux.
EMPREINTES_A_TRAITER = ("desynchronise", "sans_antecedent")
ETATS_EMPREINTE = ("identique_source", "identique_cible", "identique_source_et_cible",
                   "desynchronise", "sans_antecedent", "non_concluant", "non_mesure")
ETATS_STANDARD = ("modifie", "inchange", "absent_de_la_source", "absent_de_la_cible",
                  "sans_antecedent", "non_mesure")


def ne_verifie_pas(avec_source, avec_cible):
    """Ce que cette execution n'a pas verifie : la liste depend des standards donnes."""
    limites = []
    if not (avec_source or avec_cible):
        limites.append(
            "le contenu du compagnon n'est pas compare au standard : un compagnon modifie sans "
            "que son horodatage d'en-tete change n'est pas vu -- seule une comparaison au standard "
            "d'origine le montre (--standard-source, --standard-cible)")
    elif not (avec_source and avec_cible):
        limites.append(
            "un seul standard est donne (%s) : un compagnon different de celui-ci n'est pas "
            "classe (non_concluant), et le standard n'est pas classe modifie ou inchange "
            "(non_mesure)" % ("cible" if avec_cible else "source"))
    if avec_source or avec_cible:
        limites.append("la revision $Id: n'est qu'un indice d'anciennete, pas une preuve d'origine")
    limites += [
        "un couple coherent n'est pas un couple a jour : le standard a pu evoluer depuis, c'est le "
        "cas normal d'une montee de version",
        "aucun standard n'est cherche de lui-meme : seuls les repertoires passes sont lus "
        "(--standard-source, --standard-cible, --projet, --addon), pas les packs ni les AddOns "
        "installes",
        "un sous-repertoire _back absent ne prouve pas qu'aucune mise a niveau n'a tourne : il a "
        "pu etre nettoye",
        "les sous-repertoires ne sont pas parcourus (ils sont listes dans non_controle)",
        "seuls les masques ecran .dhsf sont controles : les compagnons des masques imprimante "
        ".dhsi sont listes dans non_controle, sans etre examines : le skill manipulating-dhsi-screens "
        "les compare",
    ]
    return limites


def lister(repertoire):
    """(fichiers, sous-repertoires) du repertoire, sans descendre."""
    fichiers, sous = [], []
    for nom in sorted(os.listdir(repertoire), key=str.lower):
        (sous if os.path.isdir(os.path.join(repertoire, nom)) else fichiers).append(nom)
    return fichiers, sous


def lire(chemin):
    with open(chemin, "rb") as f:
        return f.read()


def indexer(repertoires):
    """{nom en minuscules: [chemin, ...]}, dans l'ordre des repertoires (correctif d'abord)."""
    index = {}
    for r in repertoires:
        for nom in sorted(os.listdir(r), key=str.lower):
            if os.path.isfile(os.path.join(r, nom)):
                index.setdefault(nom.lower(), []).append(os.path.join(r, nom))
    return index


def normaliser(octets):
    """Le masque sans ce qui peut changer d'une livraison a l'autre sans changer le masque :
    fins de ligne, ligne d'en-tete `;>`, lignes `$Id:`."""
    lignes = octets.replace(b"\r\n", b"\n").split(b"\n")
    if lignes and lignes[0].startswith(b";>"):
        lignes = lignes[1:]
    return b"\n".join(x for x in lignes if b"$Id:" not in x)


def revision(octets):
    m = RE_ID.search(octets)
    return {"revision": int(m.group(1)), "date": m.group(2).decode()} if m else None


def confronter(compagnon, chemins):
    """Le compagnon face aux masques du meme nom d'un cote (source, cible ou AddOn). Egal a l'un
    d'eux suffit : un correctif et le pack qu'il corrige portent chacun une version."""
    if not chemins:
        return {"fichier": None, "identique": False, "identique_normalise": False, "id": None}
    contenus = {p: lire(p) for p in chemins}
    norme = normaliser(compagnon)
    egal = next((p for p in chemins if contenus[p] == compagnon), None)
    egal_n = next((p for p in chemins if normaliser(contenus[p]) == norme), None)
    retenu = egal or egal_n or chemins[0]
    # Egal a une version qu'un correctif passe avant masque : le masque effectif est le premier.
    return {"fichier": retenu, "identique": egal is not None,
            "identique_normalise": egal_n is not None, "id": revision(contenus[retenu]),
            "version_masquee": egal is not None and egal != chemins[0],
            "effectif": os.path.dirname(chemins[0])}


def indice_revision(e):
    """Indice d'origine par la revision `$Id:` : plus ancienne, egale ou plus recente que
    celle de chaque standard. Un indice, pas une preuve."""
    rc = e["id_compagnon"]
    if not rc:
        return None
    morceaux = []
    for cote in ("source", "cible"):
        x = e[cote]
        if x and x["id"]:
            r = x["id"]
            morceaux.append("%s %d (%s) dans la %s" % (
                "plus ancienne que" if rc["revision"] < r["revision"] else
                "egale a" if rc["revision"] == r["revision"] else "plus recente que",
                r["revision"], r["date"], cote))
    if not morceaux:
        return None
    return "revision $Id: du compagnon %d (%s) : %s" % (rc["revision"], rc["date"],
                                                        ", ".join(morceaux))


def empreinte(chemin_compagnon, nom_standard, packs):
    """Le compagnon compare aux standards source et cible, et le standard compare a lui-meme
    entre les deux versions."""
    b = lire(chemin_compagnon)
    nom = nom_standard.lower()
    e = {"id_compagnon": revision(b)}
    for cote in ("source", "cible"):
        e[cote] = None if packs[cote] is None else confronter(b, packs[cote].get(nom, []))
    s, c = e["source"], e["cible"]
    trouve = any(x and x["fichier"] for x in (s, c))
    if s and c:
        e["etat"] = ("identique_source_et_cible" if s["identique"] and c["identique"] else
                     "identique_source" if s["identique"] else
                     "identique_cible" if c["identique"] else
                     "desynchronise" if trouve else "sans_antecedent")
    else:
        x = s or c
        e["etat"] = (("identique_source" if s else "identique_cible") if x["identique"]
                     else "non_concluant")

    if not (s and c):
        e["standard"] = "non_mesure"
    elif not trouve:
        e["standard"] = "sans_antecedent"
    elif not s["fichier"]:
        e["standard"] = "absent_de_la_source"
    elif not c["fichier"]:
        e["standard"] = "absent_de_la_cible"
    else:
        # Le masque effectif de chaque version : le premier qui le porte (correctif d'abord).
        a, z = lire(packs["source"][nom][0]), lire(packs["cible"][nom][0])
        e["standard"] = "inchange" if a == z else "modifie"
        if a != z:
            e["standard_identique_normalise"] = normaliser(a) == normaliser(z)

    if not trouve and packs["addons"]:
        x = confronter(b, packs["addons"].get(nom, []))
        e["addon"] = {"fichier": x["fichier"], "identique": x["identique"]} if x["fichier"] else None

    if e["etat"] in ("desynchronise", "non_concluant"):
        normes = [cote for cote in ("source", "cible") if e[cote] and e[cote]["identique_normalise"]]
        e["identique_apres_normalisation"] = "_et_".join(normes) or None
        e["indice"] = indice_revision(e)
    e["explication"] = expliquer(e, nom_standard)
    return e


def origine_addon(e):
    """Ce que les AddOns passes disent d'un compagnon absent des standards (None : pas cherche)."""
    if "addon" not in e:
        return None
    a = e["addon"]
    if not a:
        return "absent aussi des AddOns passes a --addon"
    return "il existe dans l'AddOn %s, %s" % (
        os.path.dirname(a["fichier"]),
        "identique au compagnon : c'est son origine" if a["identique"] else
        "mais different du compagnon")


def masquees(e):
    """Les cotes ou le compagnon egale une version masquee par un correctif passe avant."""
    return ["%s (masque effectif dans %s)" % (cote, e[cote]["effectif"])
            for cote in ("source", "cible") if e[cote] and e[cote].get("version_masquee")]


def expliquer(e, nom_standard):
    etat = e["etat"]
    # « Presume » : la doc xwin dit que la mise a niveau cherche une nouvelle version de chaque
    # masque dans le service pack et sauvegarde d'abord le masque de base ; qu'elle reecrive le
    # compagnon a l'identique du nouveau standard n'est pas verifie.
    if etat.startswith("identique_"):
        tete = {
            "identique_source": "le compagnon est encore le standard d'origine : la mise a niveau "
                                "n'est pas passee sur ce couple (presume)",
            "identique_cible": "le compagnon est deja le standard cible : la mise a niveau est "
                               "passee sur ce couple (presume), ou la surcharge a ete construite "
                               "sur la cible",
            "identique_source_et_cible": "le standard n'a pas change entre les deux versions : "
                                         "l'empreinte ne dit pas si la mise a niveau est passee",
        }[etat]
        m = masquees(e)
        return tete + ("" if not m else " ; mais egal a une version qu'un correctif passe avant "
                       "remplace, cote %s : la mise a niveau vers ce correctif n'est pas passee "
                       "(presume)" % ", ".join(m))
    if etat == "sans_antecedent":
        return " ; ".join(x for x in (
            "aucun masque %s dans les standards source et cible : compagnon d'un AddOn, d'un "
            "masque specifique, d'une surcharge de niveau 2 ou d'une duplication, a examiner"
            % nom_standard,
            origine_addon(e)) if x)
    if etat == "non_mesure":
        return e.get("raison", "")
    suite = []
    if e.get("identique_apres_normalisation"):
        suite.append("identique a la %s apres normalisation de l'en-tete, des lignes $Id: et des "
                     "fins de ligne" % e["identique_apres_normalisation"].replace("_et_", " et a la "))
    if e.get("indice"):
        suite.append(e["indice"] + " (indice)")
    if etat == "desynchronise" and e.get("identique_apres_normalisation"):
        tete = ("le compagnon n'est egal ni au standard source ni au standard cible, mais n'en "
                "differe que par l'en-tete, les lignes $Id: ou les fins de ligne : desynchronise "
                "au sens strict, a regarder avant le merge")
    elif etat == "desynchronise":
        tete = ("le compagnon n'est egal ni au standard source ni au standard cible : modifie "
                "hors process, il ferait partir le merge d'un faux point de reference")
    elif any(x and x["fichier"] for x in (e["source"], e["cible"])):
        tete = "le compagnon differe du seul standard donne : sans l'autre, il n'est pas classe"
    else:
        tete = ("aucun masque %s dans le seul standard donne : sans l'autre, le compagnon n'est "
                "pas classe" % nom_standard)
    return " ; ".join([tete] + suite + [x for x in (origine_addon(e),) if x])


def examiner(rep, nom, compagnon, date_modif_base):
    """Le constat sur un couple : statut, les deux horodatages, et ce qu'il faut en faire."""
    c = {"surcharge": os.path.join(rep, nom),
         "compagnon": os.path.join(rep, compagnon) if compagnon else None,
         "date_modif_base": date_modif_base or None,
         "entete_compagnon": None}
    tige = nom[:-len(".dhsf")]
    if compagnon is None:
        c["statut"] = "compagnon_absent"
        c["explication"] = (
            "aucun %s a cote de la surcharge : la comparaison au nouveau standard n'a pas de "
            "point de depart" % (tige[:-1] + SUFFIXE_BASE + ".dhsf")
            if tige.lower().endswith("u") else
            "le nom ne finit pas par u : le nom du compagnon ne se deduit pas")
        return c
    c["entete_compagnon"] = parse_dhsf(c["compagnon"]).get("header", {}).get("timestamp") or None
    if not c["date_modif_base"] or not c["entete_compagnon"]:
        c["statut"] = "date_illisible"
        c["explication"] = " ; ".join(x for x in (
            None if c["date_modif_base"] else "la surcharge ne porte pas date_modif_base",
            None if c["entete_compagnon"] else "l'en-tete du compagnon ne porte pas d'horodatage",
        ) if x) + " : le couple n'est pas controlable"
    elif c["entete_compagnon"] == c["date_modif_base"]:
        c["statut"] = "coherent"
        c["explication"] = "le compagnon est le standard sur lequel la surcharge a ete construite"
    else:
        c["statut"] = "ecart_date_modif_base"
        c["explication"] = (
            "le compagnon porte l'horodatage %s, %s que celui du standard sur lequel la surcharge "
            "a ete construite (%s) : il a ete reecrit apres coup. Soit remplace par une autre "
            "version du standard sans rejouer le merge -- la comparaison au nouveau standard ne "
            "verra alors aucun ecart --, soit modifie dans l'editeur -- ses ajouts seraient lus "
            "comme des suppressions du standard. A traiter avant la comparaison au nouveau "
            "standard." % (
                c["entete_compagnon"],
                "plus recent" if c["entete_compagnon"] > c["date_modif_base"] else "plus ancien",
                c["date_modif_base"]))
    return c


def sans_surcharge(rep, compagnon):
    """Un compagnon dont la surcharge `<nom>u.dhsf` n'est pas a cote."""
    tige = compagnon[:-len(SUFFIXE_BASE + ".dhsf")]
    chemin = os.path.join(rep, compagnon)
    return {"surcharge": None, "compagnon": chemin, "date_modif_base": None,
            "entete_compagnon": parse_dhsf(chemin).get("header", {}).get("timestamp") or None,
            "statut": "compagnon_sans_surcharge",
            "explication": "aucune surcharge %s a cote du compagnon : reste apres la suppression "
                           "ou le renommage de sa surcharge, a examiner" % (tige + "u.dhsf")}


def a_traiter(c):
    """Le couple laisse-t-il quelque chose a traiter avant la comparaison au nouveau standard ?"""
    if c["statut"] != "coherent":
        return True
    e = c.get("empreinte")
    if not e or e["etat"] not in EMPREINTES_A_TRAITER:
        return False
    # Sans antecedent dans les standards mais copie exacte d'un masque d'AddOn passe a --addon :
    # son origine est trouvee.
    return not (e["etat"] == "sans_antecedent" and (e.get("addon") or {}).get("identique"))


def controler(sources, standard_source=None, standard_cible=None, addons=None):
    packs = {"source": indexer(standard_source) if standard_source else None,
             "cible": indexer(standard_cible) if standard_cible else None,
             "addons": indexer(addons) if addons else None}
    compare = packs["source"] is not None or packs["cible"] is not None
    couples, ignores, sous_reps, backs, dhsi = [], 0, [], [], []
    for rep in sources:
        fichiers, sous = lister(rep)
        sous_reps += [os.path.join(rep, s) for s in sous]
        backs += [os.path.join(rep, s) for s in sous if s.lower() == "_back"]
        par_nom = {n.lower(): n for n in fichiers}
        for nom in fichiers:
            bas = nom.lower()
            if bas.endswith(SUFFIXE_BASE + ".dhsi"):
                dhsi.append(os.path.join(rep, nom))
                continue
            if not bas.endswith(".dhsf"):
                continue
            if bas.endswith(SUFFIXE_BASE + ".dhsf"):
                tige = nom[:-len(SUFFIXE_BASE + ".dhsf")]
                if (tige + "u.dhsf").lower() not in par_nom:
                    c = sans_surcharge(rep, nom)
                    if compare:
                        c["empreinte"] = empreinte(c["compagnon"], tige + ".dhsf", packs)
                    couples.append(c)
                continue
            tige = nom[:-len(".dhsf")]
            compagnon = (par_nom.get((tige[:-1] + SUFFIXE_BASE + ".dhsf").lower())
                         if tige.lower().endswith("u") else None)
            masque = parse_dhsf(os.path.join(rep, nom)).get("masque", {})
            if masque.get("surcharge", "").lower() != "oui" and compagnon is None:
                ignores += 1
                continue
            c = examiner(rep, nom, compagnon, masque.get("date_modif_base", ""))
            if compare and compagnon:
                niveau = str(masque.get("niveau_surcharge", "1")).strip()
                if niveau.isdigit() and int(niveau) >= 2:
                    c["empreinte"] = {
                        "etat": "non_mesure", "standard": "non_mesure",
                        "raison": "surcharge de niveau %s : son compagnon est une surcharge, pas un "
                                  "masque du standard" % niveau}
                    c["empreinte"]["explication"] = c["empreinte"]["raison"]
                else:
                    c["empreinte"] = empreinte(c["compagnon"], tige[:-1] + ".dhsf", packs)
            couples.append(c)

    bilan = {s: 0 for s in ("coherent", "ecart_date_modif_base", "compagnon_absent",
                            "date_illisible", "compagnon_sans_surcharge")}
    for c in couples:
        bilan[c["statut"]] += 1
    restants = [c for c in couples if a_traiter(c)]
    if not couples:
        verdict = "rien a controler"
    elif not restants:
        verdict = "chaque compagnon est le standard de sa surcharge"
    else:
        verdict = "couples a traiter avant la comparaison au nouveau standard"
    r = {
        "ok": bool(couples) and not restants,
        "verdict": verdict,
        "bilan": bilan,
        "couples": couples,
        "masques_sans_surcharge": ignores,
        "repertoires_sources": list(sources),
        "traces_mise_a_niveau": backs,
        "non_controle": {"sous_repertoires": sous_reps, "compagnons_dhsi": dhsi},
        "ne_verifie_pas": ne_verifie_pas(packs["source"] is not None, packs["cible"] is not None),
    }
    if compare:
        empreintes = [c["empreinte"] for c in couples if c.get("empreinte")]
        r["bilan_empreinte"] = {s: sum(e["etat"] == s for e in empreintes) for s in ETATS_EMPREINTE}
        r["bilan_standard"] = {s: sum(e["standard"] == s for e in empreintes) for s in ETATS_STANDARD}
        r["bilan_standard"]["dont_modifie_par_entete_ou_id_seuls"] = sum(
            bool(e.get("standard_identique_normalise")) for e in empreintes)
    return r


def resumer(r, standards):
    """Le resume lisible, sur stderr : ce qui n'est pas mesure d'abord, puis ce qui est a
    traiter."""
    lignes = []
    compare = "bilan_empreinte" in r
    if compare and not (standards["source"] and standards["cible"]):
        manque = "source" if not standards["source"] else "cible"
        lignes.append("STANDARD NON MESURE : aucun standard %s (--standard-%s) -- le partage "
                      "standard modifie / inchange n'est pas fait, et un compagnon different du "
                      "standard donne n'est pas classe (non_concluant)." % (manque, manque))
    for c in r["couples"]:
        nom = c["surcharge"] or c["compagnon"]
        if c["statut"] != "coherent":
            lignes.append("%s -- %s : %s" % (c["statut"].upper(), nom, c["explication"]))
        e = c.get("empreinte")
        if e and (e["etat"] in EMPREINTES_A_TRAITER or e["etat"] == "non_concluant"):
            lignes.append("%s -- %s : %s" % (e["etat"].upper(), c["compagnon"], e["explication"]))
    b = r["bilan"]
    lignes.append("%d couple(s) controle(s) : %d coherent(s), %d en ecart, %d sans compagnon, "
                  "%d incontrolable(s), %d compagnon(s) sans surcharge. %d masque(s) sans "
                  "surcharge ignore(s)."
                  % (len(r["couples"]), b["coherent"], b["ecart_date_modif_base"],
                     b["compagnon_absent"], b["date_illisible"], b["compagnon_sans_surcharge"],
                     r["masques_sans_surcharge"]))
    if compare:
        e, s = r["bilan_empreinte"], r["bilan_standard"]
        lignes.append("Empreinte : %d identique(s) au standard source, %d au standard cible, %d "
                      "aux deux, %d desynchronise(s), %d sans antecedent, %d non concluant(s), %d "
                      "non mesure(s)." % (e["identique_source"], e["identique_cible"],
                                          e["identique_source_et_cible"], e["desynchronise"],
                                          e["sans_antecedent"], e["non_concluant"],
                                          e["non_mesure"]))
        masques = [c["compagnon"] for c in r["couples"]
                   if c.get("empreinte") and c["empreinte"].get("etat", "").startswith("identique_")
                   and masquees(c["empreinte"])]
        if masques:
            lignes.append("%d compagnon(s) egal(aux) a une version qu'un correctif passe avant "
                          "remplace -- mise a niveau vers ce correctif non passee (presume) : %s"
                          % (len(masques), ", ".join(masques[:5])))
        if standards["source"] and standards["cible"]:
            lignes.append("Standard entre les deux versions : %d modifie(s) (dont %d par l'en-tete "
                          "ou $Id: seuls), %d inchange(s), %d absent(s) de la source, %d absent(s) "
                          "de la cible." % (s["modifie"], s["dont_modifie_par_entete_ou_id_seuls"],
                                            s["inchange"], s["absent_de_la_source"],
                                            s["absent_de_la_cible"]))
    if r["verdict"] == "rien a controler" and r["non_controle"]["compagnons_dhsi"]:
        lignes.append("RIEN N'A ETE CONTROLE : aucune surcharge de masque ecran .dhsf dans %s ; "
                      "seuls des compagnons de masque imprimante .dhsi, que ce controle "
                      "n'examine pas -- le skill manipulating-dhsi-screens les compare."
                      % ", ".join(r["repertoires_sources"]))
    elif r["verdict"] == "rien a controler":
        lignes.append("RIEN N'A ETE CONTROLE : aucune surcharge de masque dans %s -- verifier "
                      "le chemin passe a --sources." % ", ".join(r["repertoires_sources"]))
    if r["traces_mise_a_niveau"]:
        lignes.append("Sous-repertoire _back present (%s) : xwin y sauvegarde la surcharge et son "
                      "masque de base avant de les mettre a niveau -- trace d'au moins une mise a "
                      "niveau (indice)." % ", ".join(r["traces_mise_a_niveau"]))
    if r["non_controle"]["sous_repertoires"]:
        lignes.append("Sous-repertoires NON parcourus : %s"
                      % ", ".join(r["non_controle"]["sous_repertoires"][:5]))
    if r["non_controle"]["compagnons_dhsi"]:
        lignes.append("%d compagnon(s) de masque imprimante (.dhsi) NON examine(s) : ce controle "
                      "ne porte que sur les masques ecran .dhsf ; le skill manipulating-dhsi-screens "
                      "les compare."
                      % len(r["non_controle"]["compagnons_dhsi"]))
    if not compare:
        lignes.append("Non verifie : le contenu des compagnons, compare au standard "
                      "(--standard-source, --standard-cible).")
    return "\n".join(lignes)


def cheminbases(dhpt):
    """Le repertoire `cheminbases` d'un `.dhpt`, quand il est relatif au `.dhpt`
    (`/../../../sources/<pack>`). Rend (repertoire, None) ou (None, raison)."""
    try:
        texte = lire(dhpt).decode("latin-1")
    except OSError as exc:
        return None, "%s illisible : %s" % (dhpt, exc)
    for ligne in texte.splitlines():
        m = RE_CHEMINBASES.match(ligne.strip())
        if m:
            valeur = (m.group(1) if m.group(1) is not None else m.group(2)).strip()
            if not valeur:
                return None, "%s : cheminbases est vide" % dhpt
            if ".." not in re.split(r"[\\/]+", valeur):
                return None, ("%s : cheminbases='%s' n'est pas relatif au .dhpt (chemin Harmony "
                              "ou absolu), et ce script ne le resout pas -- le resoudre "
                              "(understanding-integrator-workspace) et le passer a "
                              "--standard-cible" % (dhpt, valeur))
            rep = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(dhpt)),
                                                valeur.lstrip("/\\")))
            if not os.path.isdir(rep):
                return None, "%s : cheminbases='%s' -> %s introuvable" % (dhpt, valeur, rep)
            return rep, None
    return None, "%s ne declare pas cheminbases" % dhpt


def main():
    p = argparse.ArgumentParser(
        description="Surcharges de masque : chaque compagnon _base est-il le standard sur lequel "
                    "sa surcharge a ete construite ? (date_modif_base contre l'en-tete du "
                    "compagnon ; et, quand les standards sont donnes, empreinte du compagnon "
                    "contre le standard source et le standard cible)")
    p.add_argument("--sources", action="append", required=True,
                   help="Repertoire des sources du projet (repetable)")
    p.add_argument("--standard-source", action="append", default=[],
                   help="Sources du standard de la version d'origine (repetable, correctif "
                        "d'abord)")
    p.add_argument("--standard-cible", action="append", default=[],
                   help="Sources du standard de la version cible (repetable, correctif d'abord)")
    p.add_argument("--projet", action="append", default=[],
                   help="Projet de surcharge .dhpt : son cheminbases s'ajoute au standard cible "
                        "(repetable)")
    p.add_argument("--addon", action="append", default=[],
                   help="Sources d'un AddOn declare dans l'implicite : cherche pour un compagnon "
                        "sans antecedent (repetable)")
    args = p.parse_args()

    absents = [d for d in args.sources + args.standard_source + args.standard_cible + args.addon
               if not os.path.isdir(d)]
    if absents:
        print("Repertoire introuvable : %s" % ", ".join(absents), file=sys.stderr)
        sys.exit(2)
    cible = list(args.standard_cible)
    for dhpt in args.projet:
        rep, erreur = cheminbases(dhpt)
        if erreur:
            print(erreur, file=sys.stderr)
            sys.exit(2)
        cible.append(rep)
    if args.addon and not (args.standard_source or cible):
        print("--addon ne sert qu'a chercher l'origine d'un compagnon absent des standards : "
              "donner aussi --standard-source, --standard-cible ou --projet", file=sys.stderr)
        sys.exit(2)
    # Un meme repertoire des deux cotes n'est pas une mesure : tout compagnon y serait egal a la
    # source et a la cible, et tout standard inchange. C'est une erreur d'options -- ou un projet
    # dont le cheminbases pointe encore le standard d'origine.
    # samefile, pas une comparaison de noms : un nom court Windows (JDUPON~1) designe le meme
    # repertoire que son nom long.
    communs = sorted({os.path.abspath(s) for s in args.standard_source for c in cible
                      if os.path.samefile(s, c)})
    if communs:
        print("Meme repertoire donne comme standard source et comme standard cible : %s -- "
              "verifier les options, et le cheminbases du projet s'il vient de --projet"
              % ", ".join(communs), file=sys.stderr)
        sys.exit(2)

    r = controler(args.sources, args.standard_source, cible, args.addon)
    r["standards"] = {
        "source": [{"repertoire": d, "origine": "--standard-source"} for d in args.standard_source],
        "cible": [{"repertoire": d, "origine": "--standard-cible"} for d in args.standard_cible]
                 + [{"repertoire": rep, "origine": "cheminbases de %s" % dhpt}
                    for dhpt, rep in zip(args.projet, cible[len(args.standard_cible):])],
        "addons": list(args.addon),
    }
    json.dump(r, sys.stdout, indent=2, ensure_ascii=False)
    print()
    print(resumer(r, r["standards"]), file=sys.stderr)
    sys.exit(0 if r["ok"] else 1)


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
