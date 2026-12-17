#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le controle des compagnons `_base` d'une surcharge de masque.

RETEX #888 et #889. Un compagnon reecrit apres la construction de sa surcharge fausse la
comparaison au nouveau standard, dans les deux sens : modifie dans l'editeur, ses ajouts sont
lus comme des suppressions du standard ; remplace par une autre version du standard sans
rejouer le merge, il rend la comparaison aveugle -- elle ne voit aucun ecart. Le signal commun
est l'horodatage : dans un couple sain, l'en-tete du compagnon vaut le `date_modif_base` de la
surcharge.

RETEX #885 (cas 13 et suivants). « La mise a niveau a-t-elle tourne ? » n'avait de reponse ni
dans les journaux ni dans les dates : elle en a une par l'empreinte de chaque compagnon, compare
au standard source et au standard cible. La meme mesure trouve le compagnon modifie a en-tete
intact, que les dates ne voient pas, et celui qui n'a d'antecedent dans aucun des deux.

Les couples sont produits par `surcharge_mask.py` lui-meme, puis alteres comme sur le terrain ;
ceux d'une montee de version (cas 13 et suivants) sont ecrits directement, ISO-8859-1 + CRLF.

Lancer :
    py manipulating-dhsf-screens/tests/run_all.py
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
SCRIPTS = os.path.join(SKILL, "scripts")
TEMPLATE_ZOOM = os.path.join(SKILL, "templates", "template_zoom_sql.dhsf")
PAGE_SURCH = os.path.join(SKILL, "reference", "dhsf-overwrite-pattern.md")
SKILL_MD = os.path.join(SKILL, "SKILL.md")
CONTROLE = "check_compagnons_surcharge.py"
TS_TEMPLATE = b"20260412000000"

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def dans_un_dossier(fn):
    def enveloppe():
        d = tempfile.mkdtemp(prefix="dhsf_cmp_")
        try:
            return fn(d)
        finally:
            shutil.rmtree(d, ignore_errors=True)
    enveloppe.__name__ = fn.__name__
    return enveloppe


def surcharger(d, *noms):
    """Joue surcharge_mask.py pour chaque nom de standard ; rend le repertoire des sources."""
    std = os.path.join(d, "std")
    spe = os.path.join(d, "spe")
    os.makedirs(std, exist_ok=True)
    os.makedirs(spe, exist_ok=True)
    for nom in noms:
        shutil.copy(TEMPLATE_ZOOM, os.path.join(std, nom))
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "surcharge_mask.py"),
                            "--standard", os.path.join(std, nom), "--output-dir", spe],
                           capture_output=True)
        assert r.returncode == 0, "surcharge_mask a echoue sur %s" % nom
    return spe


def lancer(args):
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, CONTROLE)] + args,
                       capture_output=True)
    sortie = r.stdout.decode("utf-8", "replace")
    try:
        js = json.loads(sortie) if sortie.strip() else None
    except ValueError:
        js = None
    return r.returncode, js, r.stderr.decode("utf-8", "replace")


def controler(*repertoires):
    args = []
    for rep in repertoires:
        args += ["--sources", rep]
    return lancer(args)


def remplacer(chemin, avant, apres):
    brut = io.open(chemin, "rb").read()
    assert avant in brut, "alteration impossible : %r absent de %s" % (avant, chemin)
    io.open(chemin, "wb").write(brut.replace(avant, apres, 1))


def couple(js, nom):
    """Le couple dont la surcharge -- ou, a defaut, le compagnon -- porte ce nom."""
    noms = [os.path.basename(c["surcharge"] or c["compagnon"]) for c in js["couples"]]
    for c, n in zip(js["couples"], noms):
        if n == nom:
            return c
    raise AssertionError("couple %s absent de la sortie : %s" % (nom, noms))


HA, HB = "20240101120000", "20250101120000"


def masque(nom, horodatage, rev, objets, surcharge_de=None, niveau=1):
    """Un masque minimal, comme le standard les livre : en-tete, [masque], objets, et la ligne
    $Id: dans [diva]."""
    props = ' libelle="zoom d\'essai \xe9"\n utilisateur="ZZ"\n dernier_id=%d\n' % (10 + len(objets))
    if surcharge_de:
        props += ' surcharge=oui\n date_modif_base="%s"\n niveau_surcharge=%d\n' % (surcharge_de,
                                                                                   niveau)
    return (";>xwin4obj                              7.0       %s      \n" % horodatage
            + "[masque]\n" + props + "[page]\n"
            + "".join(' [champ]\n  id=%d\n  nom="%s"\n' % (i + 1, o) for i, o in enumerate(objets))
            + "[diva]\nSetModuleInfo('$Id: %s %d 2024-01-01 12:00:00Z zz $')\n[/diva]\n"
            % (nom, rev))


def ecrire(chemin, texte):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    io.open(chemin, "wb").write(texte.replace("\n", "\r\n").encode("iso-8859-1"))


def montee(d, cas):
    """Standard source (packA), standard cible (packB) et sources de surcharge. `cas` : tige ->
    (masque dans packA ou None, masque dans packB ou None, compagnon). Chaque surcharge porte le
    date_modif_base de son compagnon : le controle par date les dit tous coherents."""
    A, B, S = (os.path.join(d, x) for x in ("packA", "packB", "sources"))
    for r in (A, B, S):
        os.makedirs(r, exist_ok=True)
    for tige, (a, b, base) in cas.items():
        if a is not None:
            ecrire(os.path.join(A, tige + ".dhsf"), a)
        if b is not None:
            ecrire(os.path.join(B, tige + ".dhsf"), b)
        ecrire(os.path.join(S, tige + "_base.dhsf"), base)
        ecrire(os.path.join(S, tige + "u.dhsf"),
               masque(tige + "u.dhsf", "20260101120000", 1, ["a", "zzspe"],
                      base.split("\n", 1)[0].split()[2]))
    return A, B, S


def std(tige, h, rev, objets):
    return masque(tige + ".dhsf", h, rev, objets)


def nom_court(p):
    """Le nom court Windows (8.3) de p ; p lui-meme hors Windows ou sur un volume sans noms
    courts."""
    try:
        import ctypes
        tampon = ctypes.create_unicode_buffer(1024)
        n = ctypes.windll.kernel32.GetShortPathNameW(os.path.realpath(p), tampon, 1024)
        return tampon.value if 0 < n < 1024 else p
    except (AttributeError, OSError):
        return p


def plat(p):
    return " ".join(re.sub(r"[*`]", "", io.open(p, encoding="utf-8").read()).split())


# --------------------------------------------------------------------------

@cas("1. Un couple produit par surcharge_mask est coherent")
@dans_un_dossier
def cas1(d):
    code, js, _ = controler(surcharger(d, "gtezaaa.dhsf"))
    c = couple(js, "gtezaaau.dhsf")
    assert c["statut"] == "coherent", c
    assert c["date_modif_base"] == c["entete_compagnon"] == TS_TEMPLATE.decode(), c
    assert code == 0 and js["ok"] is True, "code=%s ok=%s" % (code, js["ok"])
    assert js["masques_sans_surcharge"] == 0, (
        "le compagnon a ete examine comme un masque : %s" % js["masques_sans_surcharge"])
    return "exit 0, %s = %s" % (c["date_modif_base"], c["entete_compagnon"])


@cas("2. Compagnon remplace par une version plus recente : ecart, et la sortie dit pourquoi")
@dans_un_dossier
def cas2(d):
    spe = surcharger(d, "gtezaaa.dhsf", "gtezbbb.dhsf")
    # Ce qu'un rafraichissement produit : un autre standard, donc un autre en-tete.
    remplacer(os.path.join(spe, "gtezbbb_base.dhsf"), TS_TEMPLATE, b"20270101000000")
    code, js, err = controler(spe)
    c = couple(js, "gtezbbbu.dhsf")
    assert c["statut"] == "ecart_date_modif_base", c
    assert (c["date_modif_base"], c["entete_compagnon"]) == ("20260412000000",
                                                             "20270101000000"), c
    for attendu in ("sans rejouer le merge", "aucun ecart", "suppressions du standard"):
        assert attendu in c["explication"], "l'explication ne dit pas : %s" % attendu
    assert couple(js, "gtezaaau.dhsf")["statut"] == "coherent", "le couple sain doit le rester"
    assert code == 1 and js["ok"] is False, "code=%s" % code
    assert "gtezbbbu.dhsf" in err, "le resume ne nomme pas le couple en ecart"
    return "exit 1, 1 ecart sur 2 couples"


@cas("3. Compagnon modifie sans changer d'en-tete : non vu, et la sortie le dit")
@dans_un_dossier
def cas3(d):
    spe = surcharger(d, "gtezaaa.dhsf")
    remplacer(os.path.join(spe, "gtezaaa_base.dhsf"), b"Zoom sur MonEntite", b"Zoom sur Autre")
    code, js, err = controler(spe)
    assert couple(js, "gtezaaau.dhsf")["statut"] == "coherent", (
        "sans standard donne, le controle ne compare pas les contenus : s'il le fait desormais, "
        "ce cas et ne_verifie_pas sont a mettre a jour ensemble (avec standards : cas 13)")
    assert any("un compagnon modifie sans que son horodatage d'en-tete change n'est pas vu"
               in l for l in js["ne_verifie_pas"]), "la limite n'est plus dite en sortie"
    assert "Non verifie : le contenu des compagnons" in err, "ni dans le resume"
    return "limite dite dans ne_verifie_pas et le resume"


@cas("4. Surcharge sans compagnon : compagnon_absent, exit 1")
@dans_un_dossier
def cas4(d):
    spe = surcharger(d, "gtezaaa.dhsf")
    os.remove(os.path.join(spe, "gtezaaa_base.dhsf"))
    code, js, _ = controler(spe)
    c = couple(js, "gtezaaau.dhsf")
    assert c["statut"] == "compagnon_absent" and c["compagnon"] is None, c
    assert "gtezaaa_base.dhsf" in c["explication"], "le nom attendu n'est pas donne"
    assert code == 1, "code=%s" % code
    return "exit 1, nom attendu donne"


@cas("5. Un masque qui finit par u sans etre une surcharge est ignore")
@dans_un_dossier
def cas5(d):
    spe = os.path.join(d, "spe")
    os.makedirs(spe)
    shutil.copy(TEMPLATE_ZOOM, os.path.join(spe, "a5eepersmenu.dhsf"))
    code, js, err = controler(spe)
    assert js["couples"] == [] and js["masques_sans_surcharge"] == 1, js
    assert code == 1 and js["verdict"] == "rien a controler", (
        "un repertoire sans surcharge ne doit pas sortir en succes : code=%s" % code)
    assert "RIEN N'A ETE CONTROLE" in err, "le resume doit le dire"
    return "ignore, exit 1 'rien a controler'"


@cas("6. Une surcharge sans surcharge=oui est reconnue par son compagnon")
@dans_un_dossier
def cas6(d):
    spe = surcharger(d, "gtezaaa.dhsf")
    brut = io.open(os.path.join(spe, "gtezaaau.dhsf"), "rb").read()
    sans, n = re.subn(rb"(?m)^[ \t]*surcharge=oui\r\n", b"", brut)
    assert n == 1, "surcharge=oui introuvable"
    io.open(os.path.join(spe, "gtezaaau.dhsf"), "wb").write(sans)
    code, js, _ = controler(spe)
    assert couple(js, "gtezaaau.dhsf")["statut"] == "coherent", js["couples"]
    return "couple controle sans le marqueur"


@cas("7. Surcharge sans date_modif_base : date_illisible, exit 1")
@dans_un_dossier
def cas7(d):
    spe = surcharger(d, "gtezaaa.dhsf")
    brut = io.open(os.path.join(spe, "gtezaaau.dhsf"), "rb").read()
    sans, n = re.subn(rb'(?m)^[ \t]*date_modif_base="\d+"\r\n', b"", brut)
    assert n == 1, "date_modif_base introuvable"
    io.open(os.path.join(spe, "gtezaaau.dhsf"), "wb").write(sans)
    code, js, _ = controler(spe)
    c = couple(js, "gtezaaau.dhsf")
    assert c["statut"] == "date_illisible", c
    assert "ne porte pas date_modif_base" in c["explication"], c["explication"]
    assert code == 1, "code=%s" % code
    return "exit 1, cote manquant nomme"


@cas("8. Les sous-repertoires ne sont pas parcourus, et sont listes")
@dans_un_dossier
def cas8(d):
    spe = surcharger(d, "gtezaaa.dhsf")
    sous = os.path.join(spe, "ancien")
    os.makedirs(sous)
    for nom in ("gtezaaau.dhsf", "gtezaaa_base.dhsf"):
        shutil.copy(os.path.join(spe, nom), os.path.join(sous, nom))
    remplacer(os.path.join(sous, "gtezaaa_base.dhsf"), TS_TEMPLATE, b"20270101000000")
    code, js, _ = controler(spe)
    assert len(js["couples"]) == 1 and code == 0, "le sous-repertoire a ete parcouru"
    assert js["non_controle"]["sous_repertoires"] == [sous], js["non_controle"]
    return "1 couple controle, sous-repertoire liste"


@cas("9. Repertoire absent : exit 2")
@dans_un_dossier
def cas9(d):
    code, js, err = controler(os.path.join(d, "absent"))
    assert code == 2 and js is None, "code=%s" % code
    assert "Repertoire introuvable" in err, err
    return "exit 2"


@cas("10. Un ecart d'une seconde est un ecart : la comparaison porte sur l'horodatage entier")
@dans_un_dossier
def cas10(d):
    spe = surcharger(d, "gtezaaa.dhsf")
    remplacer(os.path.join(spe, "gtezaaa_base.dhsf"), TS_TEMPLATE, b"20260412000001")
    code, js, _ = controler(spe)
    assert couple(js, "gtezaaau.dhsf")["statut"] == "ecart_date_modif_base", js["couples"]
    assert code == 1, "code=%s" % code
    return "meme jour, une seconde d'ecart : ecart"


@cas("11. Surcharge de surcharge : le compagnon de <nom>uu.dhsf est <nom>u_base.dhsf")
@dans_un_dossier
def cas11(d):
    # surcharge_mask.py refuse le niveau 2 : le couple est ecrit ici, comme au cas 21.
    spe2 = os.path.join(d, "spe2")
    ecrire(os.path.join(spe2, "gtezaaau_base.dhsf"), std("gtezaaau", HA, 100, ["a"]))
    ecrire(os.path.join(spe2, "gtezaaauu.dhsf"),
           masque("gtezaaauu.dhsf", HB, 1, ["a"], HA, niveau=2))
    code, js, _ = controler(spe2)
    c = couple(js, "gtezaaauu.dhsf")
    assert c["compagnon"] and os.path.basename(c["compagnon"]) == "gtezaaau_base.dhsf", c
    assert c["statut"] == "coherent" and code == 0, c
    return "gtezaaauu.dhsf -> gtezaaau_base.dhsf, coherent"


@cas("12. La page porte la regle, la commande et la limite ; le SKILL.md liste le script")
def cas12():
    t = plat(PAGE_SURCH)
    for phrase in (
            "Ne jamais rafraichir un _base sans rejouer le merge.",
            "l'horodatage d'en-tete du compagnon est la valeur de date_modif_base du masque de "
            "surcharge",
            "py manipulating-dhsf-screens/scripts/check_compagnons_surcharge.py --sources",
            "Ce que le controle ne voit pas : un compagnon modifie sans que son horodatage "
            "d'en-tete change."):
        assert phrase in t, "la page ne dit plus : %s" % phrase
    assert "### 7. check_compagnons_surcharge.py" in io.open(SKILL_MD, encoding="utf-8").read(), \
        "le SKILL.md ne documente plus le script"
    return "regle, commande, limite, section du SKILL.md"


@cas("13. #885 : l'empreinte dit ou en est la mise a niveau, trouve ce que les dates ne voient "
     "pas, et partage standard modifie / inchange")
@dans_un_dossier
def cas13(d):
    a1, b1 = std("zzaa100", HA, 100, ["a", "b"]), std("zzaa100", HB, 200, ["a", "b", "c"])
    a2, b2 = std("zzaa200", HA, 100, ["a"]), std("zzaa200", HB, 200, ["a", "d"])
    a3 = std("zzaa300", HA, 100, ["a", "b"])
    a4, b4 = std("zzaa400", HA, 100, ["a", "b"]), std("zzaa400", HB, 200, ["a", "b", "e"])
    A, B, S = montee(d, {
        "zzaa100": (a1, b1, a1),       # encore le standard d'origine
        "zzaa200": (a2, b2, b2),       # deja la cible
        "zzaa300": (a3, a3, a3),       # standard inchange entre les deux versions
        # objet ajoute dans l'editeur, en-tete intact : les dates le disent coherent
        "zzaa400": (a4, b4, std("zzaa400", HA, 100, ["a", "b", "ajout"])),
        "zzaa500": (None, None, std("zzaa500", HA, 100, ["a"])),   # aucun antecedent
        "zzaa600": (None, std("zzaa600", HB, 200, ["a"]), std("zzaa600", HB, 200, ["a"])),
    })
    code, js, err = lancer(["--sources", S, "--standard-source", A, "--standard-cible", B])
    assert js is not None, "pas de sortie JSON (code %s) : %s" % (code, err.strip()[-200:])
    obtenu = {t: (couple(js, t + "u.dhsf")["empreinte"]["etat"],
                  couple(js, t + "u.dhsf")["empreinte"]["standard"])
              for t in ("zzaa100", "zzaa200", "zzaa300", "zzaa400", "zzaa500", "zzaa600")}
    assert obtenu == {"zzaa100": ("identique_source", "modifie"),
                      "zzaa200": ("identique_cible", "modifie"),
                      "zzaa300": ("identique_source_et_cible", "inchange"),
                      "zzaa400": ("desynchronise", "modifie"),
                      "zzaa500": ("sans_antecedent", "sans_antecedent"),
                      "zzaa600": ("identique_cible", "absent_de_la_source")}, obtenu
    assert couple(js, "zzaa400u.dhsf")["statut"] == "coherent", "les dates ne le voient pas"
    s = js["bilan_standard"]
    assert (s["modifie"], s["inchange"], s["sans_antecedent"], s["absent_de_la_source"]) == (
        3, 1, 1, 1), s
    assert js["bilan_empreinte"]["identique_source"] == 1, js["bilan_empreinte"]
    assert code == 1 and js["ok"] is False, "code=%s" % code
    for nom in ("zzaa400_base.dhsf", "zzaa500_base.dhsf"):
        assert nom in err, "le resume ne nomme pas %s" % nom
    assert "faux point de reference" in couple(js, "zzaa400u.dhsf")["empreinte"]["explication"]
    assert "Empreinte : 1 identique(s) au standard source, 2 au standard cible" in err, err
    return "6 couples classes, 3 modifies / 1 inchange / 1 absent de la source, exit 1"


@cas("14. Decision : sans antecedent et sans surcharge sont deux statuts distincts")
@dans_un_dossier
def cas14(d):
    A, B, S = montee(d, {"zzaa500": (None, None, std("zzaa500", HA, 100, ["a"]))})
    ecrire(os.path.join(S, "zzbb100_base.dhsf"), std("zzbb100", HA, 100, ["a"]))
    # Sans standard : le compagnon sans surcharge est vu quand meme.
    code, js, err = controler(S)
    c = couple(js, "zzbb100_base.dhsf")
    assert c["statut"] == "compagnon_sans_surcharge" and c["surcharge"] is None, c
    assert "zzbb100u.dhsf" in c["explication"], c["explication"]
    assert js["bilan"]["compagnon_sans_surcharge"] == 1 and code == 1, (js["bilan"], code)
    assert "COMPAGNON_SANS_SURCHARGE" in err, "le resume ne le nomme pas"
    # Avec les standards : l'autre compagnon a sa surcharge, mais aucun antecedent.
    code, js, _ = lancer(["--sources", S, "--standard-source", A, "--standard-cible", B])
    c = couple(js, "zzaa500u.dhsf")
    assert c["statut"] == "coherent" and c["empreinte"]["etat"] == "sans_antecedent", c
    o = couple(js, "zzbb100_base.dhsf")
    assert o["statut"] == "compagnon_sans_surcharge", o
    assert o.get("empreinte", {}).get("etat") == "sans_antecedent", (
        "le compagnon sans surcharge n'est pas compare aux standards : %s" % o)
    # Un compagnon sans surcharge dont le standard existe : compare sous le nom du standard.
    a2, b2 = std("zzbb200", HA, 100, ["a"]), std("zzbb200", HB, 200, ["a", "b"])
    ecrire(os.path.join(A, "zzbb200.dhsf"), a2)
    ecrire(os.path.join(B, "zzbb200.dhsf"), b2)
    ecrire(os.path.join(S, "zzbb200_base.dhsf"), a2)
    code, js, _ = lancer(["--sources", S, "--standard-source", A, "--standard-cible", B])
    o2 = couple(js, "zzbb200_base.dhsf")
    assert o2["statut"] == "compagnon_sans_surcharge" and \
        o2["empreinte"]["etat"] == "identique_source", o2
    return "compagnon_sans_surcharge (statut) / sans_antecedent (empreinte)"


@cas("15. Decision : les compagnons .dhsi sont listes non examines ; le message renvoie au skill livre qui les "
     "compare (manipulating-dhsi-screens)")
@dans_un_dossier
def cas15(d):
    a1 = std("zzaa100", HA, 100, ["a"])
    A, B, S = montee(d, {"zzaa100": (a1, a1, a1)})
    i_base = os.path.join(S, "zzcc100_base.dhsi")
    ecrire(i_base, masque("zzcc100.dhsi", HA, 100, ["a"]))
    ecrire(os.path.join(S, "zzcc100u.dhsi"), masque("zzcc100u.dhsi", HB, 1, ["a"], HA))
    ecrire(os.path.join(A, "zzcc100.dhsi"), masque("zzcc100.dhsi", HB, 200, ["a", "z"]))
    code, js, err = lancer(["--sources", S, "--standard-source", A, "--standard-cible", B])
    assert js["non_controle"]["compagnons_dhsi"] == [i_base], js["non_controle"]
    assert [os.path.basename(c["surcharge"] or c["compagnon"]) for c in js["couples"]] == [
        "zzaa100u.dhsf"], "un .dhsi a ete examine : %s" % js["couples"]
    assert "1 compagnon(s) de masque imprimante (.dhsi) NON examine(s)" in err, err
    assert any(".dhsi" in l and "non_controle" in l for l in js["ne_verifie_pas"])
    assert "le skill manipulating-dhsi-screens les compare" in err, err
    assert any("manipulating-dhsi-screens" in l for l in js["ne_verifie_pas"]), js["ne_verifie_pas"]
    assert os.path.isdir(os.path.join(os.path.dirname(SKILL), "manipulating-dhsi-screens")), \
        "le skill nomme n'est pas livre"
    assert code == 0, "un .dhsi non examine ne bloque pas : code=%s" % code
    # Seulement des .dhsi : rien n'est controle, mais le chemin n'est pas en cause.
    seul = os.path.join(d, "seul")
    ecrire(os.path.join(seul, "zzcc100_base.dhsi"), masque("zzcc100.dhsi", HA, 100, ["a"]))
    ecrire(os.path.join(seul, "zzcc100u.dhsi"), masque("zzcc100u.dhsi", HB, 1, ["a"], HA))
    code, js, err = controler(seul)
    assert code == 1 and "seuls des compagnons de masque imprimante .dhsi" in err \
        and "verifier le chemin" not in err and "le skill manipulating-dhsi-screens les compare" in err, err
    return "liste dans non_controle, resume, exit 0 ; seuls des .dhsi : pas de faux conseil"


@cas("16. Decision : sans standard source, le standard n'est pas mesure, et le resume le dit "
     "d'abord")
@dans_un_dossier
def cas16(d):
    a1, b1 = std("zzaa100", HA, 100, ["a"]), std("zzaa100", HB, 200, ["a", "b"])
    a2, b2 = std("zzaa200", HA, 100, ["a"]), std("zzaa200", HB, 200, ["a", "d"])
    A, B, S = montee(d, {"zzaa100": (a1, b1, a1), "zzaa200": (a2, b2, b2)})
    code, js, err = lancer(["--sources", S, "--standard-cible", B])
    e1, e2 = (couple(js, t)["empreinte"] for t in ("zzaa100u.dhsf", "zzaa200u.dhsf"))
    assert (e1["etat"], e1["standard"]) == ("non_concluant", "non_mesure"), e1
    assert (e2["etat"], e2["standard"]) == ("identique_cible", "non_mesure"), e2
    assert e1["source"] is None and js["bilan_standard"]["absent_de_la_source"] == 0, e1
    assert err.startswith("STANDARD NON MESURE : aucun standard source"), err[:200]
    assert code == 0, "un compagnon non classe faute de source ne bloque pas : code=%s" % code
    return "non_concluant / non_mesure, en tete du resume"


@cas("17. Decision : verdict sur la comparaison exacte, normalisation affichee a cote")
@dans_un_dossier
def cas17(d):
    a1, b1 = std("zzaa100", HA, 100, ["a"]), std("zzaa100", HB, 200, ["a", "b"])
    # Meme contenu que le standard d'origine, autre en-tete et autre $Id: seulement.
    retouche = std("zzaa100", "20240505000000", 150, ["a"])
    # Le standard ne change, entre les deux versions, que par l'en-tete et la ligne $Id:.
    a2, b2 = std("zzaa200", HA, 100, ["a"]), std("zzaa200", HB, 200, ["a"])
    A, B, S = montee(d, {"zzaa100": (a1, b1, retouche), "zzaa200": (a2, b2, a2)})
    code, js, err = lancer(["--sources", S, "--standard-source", A, "--standard-cible", B])
    e = couple(js, "zzaa100u.dhsf")["empreinte"]
    assert e["etat"] == "desynchronise" and e["identique_apres_normalisation"] == "source", e
    assert "identique a la source apres normalisation" in e["explication"], e["explication"]
    assert "n'en differe que par l'en-tete" in e["explication"] \
        and "faux point de reference" not in e["explication"], e["explication"]
    e2 = couple(js, "zzaa200u.dhsf")["empreinte"]
    assert e2["standard"] == "modifie" and e2["standard_identique_normalise"] is True, e2
    assert js["bilan_standard"]["dont_modifie_par_entete_ou_id_seuls"] == 1, js["bilan_standard"]
    assert code == 1, "desynchronise au sens strict : code=%s" % code
    # La cible aussi se juge sur la comparaison exacte ; et les fins de ligne se normalisent.
    b3 = std("zzaa300", HB, 200, ["a", "b"])
    ecrire(os.path.join(A, "zzaa300.dhsf"), std("zzaa300", HA, 100, ["a"]))
    ecrire(os.path.join(B, "zzaa300.dhsf"), b3)
    lf = os.path.join(S, "zzaa300_base.dhsf")
    io.open(lf, "wb").write(b3.encode("iso-8859-1"))      # le standard cible, en LF
    ecrire(os.path.join(S, "zzaa300u.dhsf"), masque("zzaa300u.dhsf", HB, 1, ["a"], HB))
    code, js, _ = lancer(["--sources", S, "--standard-source", A, "--standard-cible", B])
    e3 = couple(js, "zzaa300u.dhsf")["empreinte"]
    assert e3["etat"] == "desynchronise" and e3["identique_apres_normalisation"] == "cible", e3
    return "desynchronise + identique apres normalisation (source ; cible en LF)"


@cas("18. Decision : le standard cible se lit dans le cheminbases du projet")
@dans_un_dossier
def cas18(d):
    a1, b1 = std("zzaa100", HA, 100, ["a"]), std("zzaa100", HB, 200, ["a", "b"])
    A, B, S = montee(d, {"zzaa100": (a1, b1, b1)})
    dhpt = os.path.join(d, "projets", "zz achat-venteu.dhpt")
    ecrire(dhpt, 'xwin-s-projet 2.0\n[general]\ncheminbases="/../packB"\n')
    code, js, err = lancer(["--sources", S, "--standard-source", A, "--projet", dhpt])
    assert js is not None, "code=%s %s" % (code, err[-200:])
    assert couple(js, "zzaa100u.dhsf")["empreinte"]["etat"] == "identique_cible", js["couples"]
    c = js["standards"]["cible"]
    assert len(c) == 1 and os.path.normcase(c[0]["repertoire"]) == os.path.normcase(B) \
        and c[0]["origine"].startswith("cheminbases de "), c
    harmony = os.path.join(d, "projets", "zz harmony.dhpt")
    ecrire(harmony, 'xwin-s-projet 2.0\n[general]\ncheminbases="/sources/v2026_erpX13_p223a"\n')
    code, js, err = lancer(["--sources", S, "--projet", harmony])
    assert code == 2 and js is None and "chemin Harmony" in err and "--standard-cible" in err, (
        code, err)
    sans = os.path.join(d, "projets", "zz sans.dhpt")
    ecrire(sans, "xwin-s-projet 2.0\n[general]\n")
    code, _, err = lancer(["--sources", S, "--projet", sans])
    assert code == 2 and "ne declare pas cheminbases" in err, (code, err)
    vide = os.path.join(d, "projets", "zz vide.dhpt")
    ecrire(vide, 'xwin-s-projet 2.0\n[general]\ncheminbases=""\n')
    code, _, err = lancer(["--sources", S, "--projet", vide])
    assert code == 2 and "cheminbases est vide" in err and "Traceback" not in err, (code, err)
    casse = os.path.join(d, "projets", "zz casse.dhpt")
    ecrire(casse, 'xwin-s-projet 2.0\n[general]\nCheminBases = "/../packB"\n')
    code, js, err = lancer(["--sources", S, "--standard-source", A, "--projet", casse])
    assert js is not None and couple(js, "zzaa100u.dhsf")["empreinte"]["etat"] == "identique_cible", (
        code, err)
    # Le projet pointe encore le standard d'origine : meme repertoire des deux cotes, refuse.
    code, js, err = lancer(["--sources", S, "--standard-source", B, "--projet", dhpt])
    assert code == 2 and js is None and "Meme repertoire" in err, (code, err)
    # Le meme repertoire sous une autre graphie (nom court et nom long Windows) : refuse aussi.
    longue, courte = os.path.realpath(A), nom_court(A)
    code, js, err = lancer(["--sources", S, "--standard-source", courte,
                            "--standard-cible", longue])
    assert code == 2 and "Meme repertoire" in err, (code, err)
    return ("cible = cheminbases relatif ; Harmony, absent, vide, meme repertoire : exit 2"
            + ("" if courte.lower() != longue.lower() else
               " -- ATTENTION : pas de nom court sur ce poste, la graphie 8.3 n'est pas eprouvee"))


@cas("19. Decision : l'AddOn d'origine d'un compagnon sans antecedent est signale")
@dans_un_dossier
def cas19(d):
    base = std("zzaa500", HA, 100, ["a"])
    A, B, S = montee(d, {"zzaa500": (None, None, base)})
    addon = os.path.join(d, "addon")
    ecrire(os.path.join(addon, "zzaa500.dhsf"), base)
    code, js, err = lancer(["--sources", S, "--standard-source", A, "--standard-cible", B,
                            "--addon", addon])
    e = couple(js, "zzaa500u.dhsf")["empreinte"]
    assert e["etat"] == "sans_antecedent" and e["addon"]["identique"] is True, e
    assert addon in e["explication"] and "c'est son origine" in e["explication"], e["explication"]
    assert code == 0, "copie exacte de son AddOn : rien a traiter, code=%s" % code
    ecrire(os.path.join(addon, "zzaa500.dhsf"), std("zzaa500", HB, 200, ["a", "x"]))
    code, js, _ = lancer(["--sources", S, "--standard-source", A, "--standard-cible", B,
                          "--addon", addon])
    e = couple(js, "zzaa500u.dhsf")["empreinte"]
    assert e["addon"]["identique"] is False and code == 1, e
    assert "c'est son origine" not in e["explication"] and "different du compagnon" in e["explication"]
    code, js, _ = lancer(["--sources", S, "--standard-source", A, "--standard-cible", B])
    assert "addon" not in couple(js, "zzaa500u.dhsf")["empreinte"] and code == 1
    # Un compagnon qui a son standard n'est pas cherche dans les AddOns.
    a6 = std("zzaa600", HA, 100, ["a"])
    ecrire(os.path.join(A, "zzaa600.dhsf"), a6)
    ecrire(os.path.join(addon, "zzaa600.dhsf"), a6)
    ecrire(os.path.join(S, "zzaa600_base.dhsf"), a6)
    ecrire(os.path.join(S, "zzaa600u.dhsf"), masque("zzaa600u.dhsf", HB, 1, ["a"], HA))
    code, js, _ = lancer(["--sources", S, "--standard-source", A, "--standard-cible", B,
                          "--addon", addon])
    assert "addon" not in couple(js, "zzaa600u.dhsf")["empreinte"], js["couples"]
    # Sans standard, --addon ne servirait a rien : refuse.
    code, js, err = lancer(["--sources", S, "--addon", addon])
    assert code == 2 and js is None and "--addon" in err, (code, err)
    return "AddOn nomme ; copie exacte -> exit 0, sinon exit 1 ; --addon seul : exit 2"


@cas("20. Indices : revision $Id: du compagnon contre le standard, et sous-repertoire _back")
@dans_un_dossier
def cas20(d):
    a1, b1 = std("zzaa100", HA, 76007, ["a"]), std("zzaa100", HB, 171195, ["a", "b"])
    A, B, S = montee(d, {"zzaa100": (a1, b1, a1)})
    code, js, err = lancer(["--sources", S, "--standard-cible", B])
    assert js["traces_mise_a_niveau"] == [], js["traces_mise_a_niveau"]
    e = couple(js, "zzaa100u.dhsf")["empreinte"]
    assert e["id_compagnon"] == {"revision": 76007, "date": "2024-01-01"}, e["id_compagnon"]
    assert "plus ancienne que 171195" in (e["indice"] or ""), e
    os.makedirs(os.path.join(S, "_BACK"))
    code, js, err = lancer(["--sources", S, "--standard-cible", B])
    assert js["traces_mise_a_niveau"] == [os.path.join(S, "_BACK")], js
    assert "Sous-repertoire _back present" in err and "(indice)" in err, err
    return "revision plus ancienne que la cible ; _back signale"


@cas("21. Une surcharge de niveau 2 n'est pas comparee aux standards")
@dans_un_dossier
def cas21(d):
    A, B, S = montee(d, {})
    ecrire(os.path.join(S, "zzaa100u_base.dhsf"), std("zzaa100u", HA, 100, ["a"]))
    ecrire(os.path.join(S, "zzaa100uu.dhsf"),
           masque("zzaa100uu.dhsf", HB, 1, ["a"], HA, niveau=2))
    code, js, _ = lancer(["--sources", S, "--standard-source", A, "--standard-cible", B])
    e = couple(js, "zzaa100uu.dhsf")["empreinte"]
    assert e["etat"] == "non_mesure" and "niveau 2" in e["raison"], e
    assert code == 0, "code=%s" % code
    # Sa surcharge disparue, le compagnon de niveau 2 est sans antecedent : l'explication
    # n'exclut pas cette origine.
    os.remove(os.path.join(S, "zzaa100uu.dhsf"))
    code, js, _ = lancer(["--sources", S, "--standard-source", A, "--standard-cible", B])
    e = couple(js, "zzaa100u_base.dhsf")["empreinte"]
    assert e["etat"] == "sans_antecedent" and "surcharge de niveau 2" in e["explication"], e
    return "non_mesure, exit 0 ; orphelin de niveau 2 explique"


@cas("22. Un correctif avant son pack : le compagnon egal a l'une des versions est identique, "
     "le masque effectif est celui du correctif")
@dans_un_dossier
def cas22(d):
    a1 = std("zzaa100", HA, 100, ["a"])
    b1, hf1 = std("zzaa100", HB, 200, ["a", "b"]), std("zzaa100", "20250601000000", 210,
                                                        ["a", "b", "c"])
    A, B, S = montee(d, {"zzaa100": (a1, b1, b1)})
    hf = os.path.join(d, "packB_hf1")
    ecrire(os.path.join(hf, "zzaa100.dhsf"), hf1)
    # Le standard ne change pas entre la source et le pack cible ; seul le correctif le change.
    a2 = std("zzaa200", HA, 100, ["a"])
    ecrire(os.path.join(A, "zzaa200.dhsf"), a2)
    ecrire(os.path.join(B, "zzaa200.dhsf"), a2)
    ecrire(os.path.join(hf, "zzaa200.dhsf"), std("zzaa200", HB, 300, ["a", "z"]))
    ecrire(os.path.join(S, "zzaa200_base.dhsf"), a2)
    ecrire(os.path.join(S, "zzaa200u.dhsf"), masque("zzaa200u.dhsf", HB, 1, ["a"], HA))
    code, js, err = lancer(["--sources", S, "--standard-source", A, "--standard-cible", hf,
                            "--standard-cible", B])
    e = couple(js, "zzaa100u.dhsf")["empreinte"]
    assert e["etat"] == "identique_cible" and os.path.dirname(e["cible"]["fichier"]) == B, e
    assert e["cible"]["version_masquee"] is True and "correctif passe avant" in e["explication"], e
    # zzaa100 et zzaa200 egalent tous deux le pack cible, que le correctif remplace.
    assert "2 compagnon(s) egal(aux) a une version qu'un correctif passe avant remplace" in err, err
    e2 = couple(js, "zzaa200u.dhsf")["empreinte"]
    assert e2["standard"] == "modifie", "le masque effectif de la cible est celui du correctif : %s" % e2
    return "egal au pack derriere le correctif ; standard compare au correctif"


@cas("23. Les pages portent l'empreinte ; migrating-erp-downgrade renvoie au controle")
def cas23():
    t = plat(PAGE_SURCH)
    for phrase in ("--standard-source", "--standard-cible", "--projet", "--addon",
                   "identique_source", "desynchronise", "sans_antecedent",
                   "compagnon_sans_surcharge", "non_mesure", "_back",
                   "compagnons des masques imprimante .dhsi"):
        assert phrase in t, "la page ne dit pas : %s" % phrase
    s = plat(SKILL_MD)
    i = s.index("### 7. check_compagnons_surcharge.py")
    sec = s[i:s.index("### 8.", i)]
    for phrase in ("--projet lit la cible dans le cheminbases du .dhpt", "sans_antecedent",
                   "compagnon_sans_surcharge", "bilan_standard",
                   "sauf copie exacte d'un masque d'AddOn passe a --addon"):
        assert phrase in sec, "le SKILL.md section 7 ne dit pas : %s" % phrase
    # La mesure dit que les masques PORTENT un en-tete et une ligne $Id:, pas qu'ils en
    # changent a chaque livraison (#885 : des standards identiques entre deux versions).
    assert "peuvent changer d'une livraison a l'autre" in t and "a chaque livraison" not in t, \
        "la page affirme plus que la mesure"
    assert "14 compagnons .dhsf sur 15" in t, "la mesure ne dit pas son perimetre .dhsf"
    assert "--addon <sources de l'AddOn> (repetable) : les AddOns declares dans l'implicite" in t
    mig = plat(os.path.join(SKILL, "..", "migrating-erp-downgrade", "SKILL.md"))
    assert "manipulating-dhsf-screens/scripts/check_compagnons_surcharge.py" in mig, \
        "migrating-erp-downgrade ne renvoie pas au controle"
    return "page, SKILL.md, renvoi de migrating-erp-downgrade"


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
