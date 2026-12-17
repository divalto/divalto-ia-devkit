#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests de la grammaire des objets imprimables : fiches <-> releve, tranchages, scripts executes.

Trois familles de cas :

- **doc <-> releve** : les fiches `composant-*.md` et `structure-dhsi.md` citent des chiffres
  mesures sur les masques d'impression d'un pack standard ; `reference/mesures-corpus.json` les
  porte, date et qualifie. Un test hors ligne verifie que les deux concordent.
- **tranchages** : les fiches venaient d'un autre skill, dont dix affirmations contredisaient
  `structure-dhsi.md`. Chaque contradiction a ete tranchee (mesure sur le pack, ou decision) ;
  les cas 11 a 17 empechent l'affirmation ecartee de revenir.
- **fonctionnels** : les deux scripts d'inventaire sont executes, sur un masque d'essai fabrique
  par le test lui-meme -- aucun poste Divalto ni pack requis.

Ce que ces cas gardent, et pourquoi :

- **Une fiche attribuait au champ les comptes de tous les objets** (`esp_si_zero`,
  `saisie=`, `minmaj=` -- ce dernier a 3530 sur le pack, 1 seul sur le champ). Le cas 4
  garde la mesure ET empeche le retour des anciens chiffres.
- **Deux packs, un seul releve** : les comptes visibles sont ceux du pack 223a, les chiffres
  de detail des fiches restent ceux du pack sp223c. Les cas 1 et 2 exigent que chaque fiche
  le dise en tete.
- **Le script d'inventaire signalait des violations d'ordre sur des fichiers conformes** :
  il attendait `cadrage` avant `noms`, l'inverse de la page. Le cas 9 l'execute sur un
  masque conforme et exige zero violation.
- **Les scripts avaient un chemin du poste en dur** comme valeur par defaut : le cas 8
  exige que le dossier soit demande.

Lancer :
    py manipulating-dhsi-screens/tests/run_all.py
"""
import glob
import io
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
REF = os.path.join(SKILL, "reference")
SCRIPTS = os.path.join(SKILL, "scripts")
RELEVE = os.path.join(REF, "mesures-corpus.json")
PAGE_STRUCT = os.path.join(REF, "structure-dhsi.md")
SKILL_MD = os.path.join(SKILL, "SKILL.md")
INVENTAIRE = os.path.join(SCRIPTS, "dhsi_inventory.py")
ANALYSE = os.path.join(SCRIPTS, "dhsi_obj_analysis.py")


FICHES = sorted(glob.glob(os.path.join(REF, "composant-*.md")))

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(p):
    return io.open(p, encoding="utf-8").read()


def nu(texte):
    """Texte depouille du balisage d'emphase Markdown (jamais `_` : il est dans les noms)."""
    return re.sub(r"[*`]", "", texte)


def plat(p):
    """Texte aplati sur une ligne : la prose est enveloppee, chercher une chaine casserait."""
    return " ".join(re.sub(r"\n[ \t]*>", "\n", lire(p)).split())


def fiche(nom):
    return os.path.join(REF, nom)


def objet_de(p):
    return os.path.basename(p)[len("composant-"):-len(".md")].replace("-", "_")


def pages():
    """Les pages qui portent la grammaire : fiches, page de structure, SKILL.md."""
    return [(os.path.basename(p), nu(plat(p))) for p in FICHES + [PAGE_STRUCT, SKILL_MD]]


def mille(n):
    """Un compte tel que structure-dhsi.md l'ecrit : 13 374."""
    return "{:,}".format(n).replace(",", " ")


def releve():
    return json.loads(lire(RELEVE))


def executer(script, *args):
    r = subprocess.run([sys.executable, script] + list(args), capture_output=True)
    return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


# Masque d'essai : conforme a la grammaire des fiches. Il contient les trois formes que
# l'inventaire d'origine lisait mal : `noms` avant `cadrage`, une sous-section [touches]
# dans un objet, et une section [assistant_pages] rattachee a [masque].
MASQUE_ESSAI = """;>xwin4obj     imprimante               6.0       20261015120000
[masque]
 utilisateur="ROOT"
 feuille_style="fstyleimp.dhfi"
 dernier_id=4
 dernier_id_page=2
 [assistant_pages]
  [assistant_page]
   numero=1
[defaut]
[enregistrements]
 "gtfdd.dhsd",,xq,xq,13500,0
[bloc]
 numero=1
 type_bloc=fond
 debut=1
 fin=65535
 ident_unique=1
 [obj_texte]
  [presentation]
   position=10,20
   taille=9,32
   noms="titre"
   cadrage=centre
   id=3
   wstyle="STD"
  [texte]
   texte="Etat d'essai"
[bloc]
 numero=2
 type_bloc=mobile
 debut=1
 fin=65535
 ident_unique=2
 [champ]
  [presentation]
   position=0,20
   taille=9,143
   id=4
   colonnes_saisie=32
   wstyle="STD"
  [description]
   donnee=xq,prg,xq
  [param_saisie]
   type_date=jj/mm/aaaa
  [touches]
   f7=8000
[diva]
Public Record "gtfdd.dhsd" xq xq
[/diva]
"""


# Masque d'essai qui porte l'octet 0x85 (« … » en Windows-1252) dans deux libelles : un libelle
# du specifique saisi hors de l'editeur peut le porter. Le fragment qui suit l'octet contient
# un `=` : coupe la, il se lit comme une cle.
MASQUE_0X85 = """;>xwin4obj     imprimante               6.0       20261105120000
[masque]
 dernier_id=3
 dernier_id_page=1
[defaut]
[enregistrements]
[bloc]
 numero=1
 type_bloc=fond
 ident_unique=1
 [obj_texte]
  [presentation]
   position=10,20
   taille=9,32
   id=3
   wstyle="STD"
   assist_noms="Total\x85id=Prix"
  [texte]
   texte="Total\x85HT=Prix"
[diva]
[/diva]
"""


def dossier_essai(contenu=MASQUE_ESSAI):
    d = tempfile.mkdtemp(prefix="dhsi_")
    with io.open(os.path.join(d, "xxiiessai.dhsi"), "w", encoding="iso-8859-1",
                 newline="\r\n") as f:
        f.write(contenu)
    return d


def nettoyer(d):
    for f in os.listdir(d):
        os.remove(os.path.join(d, f))
    os.rmdir(d)


# --------------------------------------------------------------------------

@cas("1. Le releve porte sa source, sa date, son pack, et le pack des chiffres de detail")
def cas1():
    r = releve()
    for cle in ("source", "version_erp", "date_mesure", "corpus", "structure", "objets",
                "champ", "detail_sp223c"):
        assert r.get(cle), "champ '%s' manquant : un releve sans provenance ne vaut rien" % cle
    assert re.match(r"^\d{4}-\d{2}-\d{2}$", r["date_mesure"]), r["date_mesure"]
    assert r["corpus"].get("pack") and r["corpus"].get("fichiers_dhsi"), "pack non identifie"
    assert "chemin" in r["corpus"].get("_note", "").lower(), (
        "le releve doit dire pourquoi le chemin du corpus n'y figure pas")
    d = r["detail_sp223c"]
    assert d.get("pack") and d.get("fichiers_dhsi") and re.match(
        r"^\d{4}-\d{2}-\d{2}$", d.get("date_mesure", "")), "pack des chiffres de detail"
    assert d["pack"] != r["corpus"]["pack"], "deux packs annonces, un seul nomme"
    return "mesure du %s, pack %s, %d masques ; detail : pack %s du %s" % (
        r["date_mesure"], r["corpus"]["pack"], r["corpus"]["fichiers_dhsi"], d["pack"],
        d["date_mesure"])


@cas("2. Chaque fiche cite en tete ses instances, ses masques et ses deux packs, comme le releve")
def cas2():
    """Deux fiches disaient « dans 814 masques » -- le total du pack, pas les porteurs."""
    r = releve()
    o = r["objets"]
    pack = r["corpus"]["pack"].split()[-1]
    detail = r["detail_sp223c"]["pack"].split()[-1]
    vues = 0
    for p in FICHES:
        objet = objet_de(p)
        assert objet in o, "%s : objet absent du releve" % objet
        tete = nu(plat(p))[:900]
        attendu = "%d [%s] dans %d masques" % (o[objet]["instances"], objet,
                                              o[objet]["masques_porteurs"])
        assert attendu in tete, "%s : tete sans %r" % (os.path.basename(p), attendu)
        assert "les %d masques d'impression du pack standard X.13 %s" % (
            r["corpus"]["fichiers_dhsi"], pack) in tete, "%s : pack des comptes" % objet
        assert "restent ceux du pack %s (%d masques" % (
            detail, r["detail_sp223c"]["fichiers_dhsi"]) in tete, (
            "%s : la tete ne dit pas d'ou viennent les chiffres de detail" % objet)
        vues += 1
    assert vues >= 9, "moins de fiches que prevu : %d" % vues
    return "%d fiches, packs %s et %s" % (vues, pack, detail)


@cas("3. structure-dhsi.md concorde avec le releve (blocs, types, objets, ordre)")
def cas3():
    r = releve()
    s = r["structure"]
    t = nu(plat(PAGE_STRUCT))
    ligne = re.search(r"\| type_bloc \|([^|]*)\|", t)
    assert ligne, "ligne type_bloc introuvable"
    tb = s["type_bloc"]
    for v in ("fond", "mobile", "tableau"):
        assert "%s (%s)" % (v, mille(tb[v])) in ligne.group(1), "type_bloc %s (%d)" % (v, tb[v])
    assert "absent (%s)" % mille(tb["absent (fixe)"]) in ligne.group(1), "bloc fixe"
    assert sum(tb.values()) == s["blocs"], "les types ne font pas le total des blocs"
    assert "| %s blocs |" % mille(s["blocs"]) in t, "total des blocs"
    assert "Douze types au standard (%s objets)" % mille(s["objets_total"]) in t, "total objets"
    assert len(r["objets"]) == 12, "%d types au releve, la page en annonce douze" % len(r["objets"])
    assert sum(v["instances"] for v in r["objets"].values()) == s["objets_total"]
    for objet, v in r["objets"].items():
        assert "%s %s" % (objet, mille(v["instances"])) in t, (
            "catalogue des objets : %s (%d)" % (objet, v["instances"]))
    assert "fin=65535 désigne la dernière ligne de la page (%s blocs)" % mille(
        s["bloc_fin_65535"]) in t, "fin=65535"
    assert "toujours 2 quand présent (%s blocs)" % mille(s["masquable_utilisateur_2"]) in t
    assert "(%s objets) à la place de wstyle" % mille(s["presentation_style_ancien"]) in t
    assert s["presentation_inversions"] == 0 and \
        "aucune inversion relevée par scripts/dhsi_inventory.py" in t, "ordre de [presentation]"
    assert s["commentaires_pas_en_dernier"] == 0 and \
        "toujours la dernière sous-section de l'objet (aucun contre-exemple au standard)" in t
    return "%d blocs, 4 types, %d objets en 12 types, 0 inversion" % (s["blocs"],
                                                                       s["objets_total"])


@cas("4. Champ : les comptes des autres objets ne reviennent pas")
def cas4():
    """La fiche recue donnait au champ 3541 minmaj= ; il en porte UN."""
    c = releve()["champ"]
    t = nu(plat(fiche("composant-champ.md")))
    assert "%d occurrences sur le champ, toutes a oui" % c["esp_si_zero"] in t, "esp_si_zero"
    assert "%d occurrences sur le champ (non" % c["saisie"] in t, "saisie="
    assert c["minmaj"] == 1 and "1 seule occurrence sur le champ" in t, "minmaj="
    for ancien in ("Observe corpus (4383", "Observe corpus (3541", "15864 occ., toutes",
                   "Observe corpus (4375", "Observe corpus (3530"):
        assert ancien not in t, "compte d'autres objets revenu sur le champ : %r" % ancien
    assert "Les %d du pack sont portees par les autres objets" % c["minmaj_tous_objets"] in t, (
        "dire ou sont les autres minmaj=, au compte du releve")
    assert "%d avec celles du multi_choix" % c["esp_si_zero_tous_objets"] in t, "esp_si_zero"
    return "esp_si_zero %d, saisie %d, minmaj %d" % (c["esp_si_zero"], c["saisie"], c["minmaj"])


@cas("5. INVARIANT : chaque type d'objet a sa fiche, citee par SKILL.md et structure-dhsi.md, "
     "ou il est nomme parmi les objets sans fiche -- jamais les deux")
def cas5():
    """L'ancienne page de structure listait encore comme non couverts cinq objets qui avaient
    leur fiche."""
    avec = {objet_de(p): os.path.basename(p) for p in FICHES}
    sans = set(releve()["objets"]) - set(avec)
    assert set(avec) <= set(releve()["objets"]), set(avec) - set(releve()["objets"])
    sk, st = lire(SKILL_MD), lire(PAGE_STRUCT)
    for objet, nom in avec.items():
        assert "](reference/%s)" % nom in sk, "%s : fiche non citee par SKILL.md" % nom
        assert "](%s)" % nom in st, "%s : fiche non citee par structure-dhsi.md" % nom
    for nom, t in (("SKILL.md", sk), ("structure-dhsi.md", st)):
        m = re.search(r"((?:[^.|]|\.(?!\s))*n'a pas de fiche)", " ".join(t.split()))
        assert m, "%s : phrase des objets sans fiche introuvable" % nom
        nommes = set(re.findall(r"`(\w+)`", m.group(1)))
        assert nommes == sans, "%s : sans fiche %s, attendu %s" % (nom, sorted(nommes),
                                                                  sorted(sans))
    return "%d fiches citees deux fois ; sans fiche : %s" % (len(avec), ", ".join(sorted(sans)))


@cas("6. Provenance declaree (editeur non reverifie, releve), notes d'atelier absentes")
def cas6():
    for p in FICHES:
        n = os.path.basename(p)
        assert "pas reverifie ici" in nu(plat(p))[:900], "%s : provenance non declaree" % n
    st = nu(plat(PAGE_STRUCT))
    sources = [m.start() for m in re.finditer(r"éditeur xwin 6\.0", st)]
    assert len(sources) >= 3, "structure-dhsi.md : moins de passages relevés dans l'éditeur"
    for i in sources:
        assert "non revérifié" in st[i:i + 160], (
            "structure-dhsi.md : « %s » sans « non revérifié »" % st[i:i + 100])
    for p in FICHES + [PAGE_STRUCT]:
        n = os.path.basename(p)
        assert "](mesures-corpus.json)" in lire(p), "%s : aucun renvoi au releve" % n
        t = lire(p)
        for motif, quoi in ((r"Masque de test", "masque de test interne"),
                            (r"session \d{4}-\d\d-\d\d", "date de session"),
                            (r"Datapoints", "intitule d'atelier"),
                            (r"confirme(?:e)? (?:par l')?utilisateur", "validation d'atelier")):
            assert not re.search(motif, t, re.I), "%s : %s" % (n, quoi)
    return "%d fiches, %d passages de l'editeur dans structure-dhsi.md" % (len(FICHES),
                                                                           len(sources))


@cas("7. Aucune trace de poste ni d'identite ; liens resolus")
def cas7():
    motifs = [
        (r"[A-Za-z]:[\\/]", "chemin absolu Windows"),
        (r"\\\\[A-Za-z0-9]", "chemin UNC"),
        (r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "adresse mail"),
    ]
    fichiers = FICHES + [PAGE_STRUCT, SKILL_MD, RELEVE, INVENTAIRE, ANALYSE]
    trouves = []
    for p in fichiers:
        texte = lire(p)
        for motif, libelle in motifs:
            for m in re.finditer(motif, texte):
                trouves.append("%s : %s %r" % (os.path.relpath(p, SKILL), libelle, m.group(0)))
    assert not trouves, "\n         ".join(trouves)
    casses = []
    for p in glob.glob(os.path.join(REF, "*.md")) + [SKILL_MD]:
        for cible in re.findall(r"\]\(([^)#]+\.(?:md|json))\)", lire(p)):
            if not os.path.isfile(os.path.normpath(os.path.join(os.path.dirname(p), cible))):
                casses.append("%s -> %s" % (os.path.relpath(p, SKILL), cible))
    assert not casses, "lien(s) casse(s) : %s" % casses
    return "%d fichiers, 3 formes interdites, liens resolus" % len(fichiers)


@cas("8. FONCTIONNEL : le dossier est demande, jamais pris sur le poste")
def cas8():
    """Les deux scripts portaient un chemin absolu du poste en valeur par defaut."""
    for script, extra in ((INVENTAIRE, ()), (ANALYSE, ("--objet", "champ"))):
        code, out, err = executer(script, *extra)
        assert code == 2 and "--corpus" in err, (
            "%s sans --corpus : exit %d (attendu 2, usage)" % (os.path.basename(script), code))
        code, out, err = executer(script, "--corpus", os.path.join(HERE, "absent"), *extra)
        assert code == 2 and "introuvable" in err, (
            "%s sur un dossier absent : exit %d" % (os.path.basename(script), code))
    return "2 scripts : --corpus obligatoire, dossier absent refuse"


@cas("9. FONCTIONNEL : l'inventaire lit juste un masque conforme")
def cas9():
    """Le script d'origine signalait `noms` avant `cadrage` comme une violation, et comptait
    [touches] et [assistant_pages] comme des objets."""
    d = dossier_essai()
    try:
        code, out, err = executer(INVENTAIRE, "--corpus", d)
    finally:
        nettoyer(d)
    assert code == 0, "exit %d : %s" % (code, err[-300:])
    r = json.loads(out)
    assert r["files"] == 1 and r["blocs"]["total"] == 2, (r["files"], r["blocs"]["total"])
    assert r["blocs"]["type_bloc"] == {"fond": 1, "mobile": 1}, r["blocs"]["type_bloc"]
    assert r["object_types"] == {"obj_texte": 1, "champ": 1}, (
        "objets mal identifies : %s" % r["object_types"])
    assert r["presentation"]["order_violations"] == [], (
        "violation signalee sur un ordre conforme : %s" % r["presentation"]["order_violations"])
    assert "assistant_pages" in r.get("sections_masque", {}), "section de [masque] non reconnue"
    return "2 blocs, 2 objets, 0 violation"


@cas("10. FONCTIONNEL : l'analyse d'un type d'objet lit le masque d'essai")
def cas10():
    d = dossier_essai()
    try:
        code, out, err = executer(ANALYSE, "--corpus", d, "--objet", "champ")
    finally:
        nettoyer(d)
    assert code == 0, "exit %d : %s" % (code, err[-300:])
    assert "=== champ : 1 instances dans 1 fichiers ===" in out, out[:200]
    assert "colonnes_saisie" in out and "type_date" in out, "cles de champ absentes"
    return "1 instance, cles lues"


# -- Tranchages : l'affirmation ecartee ne revient pas ----------------------

@cas("11. Tranchage C1-C2 : un masque ecran s'annonce `;>xwin4obj 7.0` ; l'indentation "
     "n'imbrique rien")
def cas11():
    for nom, t in pages():
        bas = t.lower()
        for motif, quoi in ((r"\.dhsf declare .?ecran", "en-tete .dhsf « ecran »"),
                            (r"au lieu de .?ecran", "en-tete .dhsf « ecran »"),
                            (r"imbriqu[eé]", "objets ou blocs imbriques"),
                            (r"premier niveau", "blocs de premier niveau")):
            assert not re.search(motif, bas), "%s : %s" % (nom, quoi)
    st = nu(plat(PAGE_STRUCT))
    assert "un masque écran porte ;>xwin4obj 7.0" in st, "en-tete d'un masque ecran"
    assert "aucune imbrication" in st and "153 masques en mélangent plusieurs" in st, "indentation"
    return "%d pages" % len(pages())


@cas("12. Tranchage C3 : `[bloc_tab_xmi]` est une sous-section de `[tableau_imp]`, pas un objet")
def cas12():
    assert "bloc_tab_xmi" not in releve()["objets"], "bloc_tab_xmi compte parmi les objets"
    for nom, t in pages():
        for motif, quoi in ((r"tableau \[?bloc_tab_xmi", "« tableau bloc_tab_xmi »"),
                            (r"\| \[?bloc_tab_xmi\]? \| \d", "bloc_tab_xmi au catalogue"),
                            (r"bloc_tab_xmi\]? \(tableau moderne", "« tableau moderne »")):
            assert not re.search(motif, t), "%s : %s" % (nom, quoi)
    st = nu(plat(PAGE_STRUCT))
    assert "Un [bloc_tab_xmi] n'en est pas un : c'est une sous-section d'un [tableau_imp]" in st
    mc = nu(plat(fiche("composant-multi-choix.md")))
    assert "la premiere cle designe le tableau, la seconde sa colonne" in mc, "multi_choix"
    return "12 types d'objets ; bloc_tab_xmi sous [tableau_imp]"


@cas("13. Tranchage C4 : « eviter les lignes orphelines » s'ecrit `bloc_tmaxi=oui`")
def cas13():
    vus = 0
    for nom, t in pages():
        for m in re.finditer(r"orphelines", t, re.I):
            fenetre = t[max(0, m.start() - 160):m.end() + 160]
            assert "bloc_tmaxi" in fenetre, "%s : « %s » sans bloc_tmaxi" % (
                nom, t[max(0, m.start() - 60):m.end() + 40])
            vus += 1
    assert "bloc_tmaxi=oui" in nu(plat(fiche("composant-rich-edit.md"))), "fiche rich_edit"
    assert vus >= 2, "moins de mentions que prevu : %d" % vus
    return "%d mentions, toutes avec bloc_tmaxi" % vus


@cas("14. Tranchage C5 : `ident_unique` manque sur 4 blocs du pack")
def cas14():
    s = releve()["structure"]
    assert s.get("blocs_sans_ident_unique") == 4, (
        "releve : blocs_sans_ident_unique = %r, attendu 4" % s.get("blocs_sans_ident_unique"))
    for nom, t in pages():
        assert not re.search(r"chaque bloc a un ident_unique", t), nom
    st = nu(plat(PAGE_STRUCT))
    assert "ident_unique manque sur %d blocs sur %s, tous dans pvii001b.dhsi" % (
        s["blocs_sans_ident_unique"], mille(s["blocs"])) in st, "structure-dhsi.md"
    return "4 blocs sur %d, dits dans la page et le releve" % s["blocs"]


@cas("15. Tranchage C6-C7 : la ligne `[enregistrements]` porte l'instance en 4e champ, "
     "le 6e champ vaut 0 ou 1")
def cas15():
    t = nu(plat(fiche("composant-champ.md")))
    for refuse in ("taille_enreg_dhfi", "<instance>,<vue>", "taille des enregs du fichier"):
        assert refuse not in t, "composant-champ.md : %s" % refuse
    assert '"<fichier>",<2e champ>,<enregistrement>,<instance>,<taille>,<6e champ>' in t
    assert "le 6e vaut 0 pour un .dhsd, 1 pour un .dhoq" in t, "6e champ"
    return "forme de structure-dhsi.md et de comparer-modifier.md"


@cas("16. Tranchage C9 : les fiches servent a lire et verifier ; creer ou deplacer un objet "
     "se fait dans Xwin")
def cas16():
    for nom, t in pages():
        bas = t.lower()
        for motif, quoi in ((r"(?:modifi\w*|se modifie) [aà] la main", "modifier a la main"),
                            (r"ne genere ni ne modifie", "« ne modifie aucun fichier »")):
            assert not re.search(motif, bas), "%s : %s" % (nom, quoi)
    sk = nu(plat(SKILL_MD))
    assert "Les fiches servent à lire et à vérifier un masque, pas à l'écrire à la main" in sk
    assert "créer, ajouter, supprimer ou déplacer un objet se fait dans l'éditeur Xwin" in sk
    return "regle d'ecriture dans SKILL.md"


@cas("17. Tranchage C10 : le `Public Record` est une etape separee, pas une ecriture "
     "automatique de l'editeur")
def cas17():
    for nom, t in pages():
        bas = t.lower()
        for motif in (r"public record[^.|]{0,60}(?:auto-?gen|automatiquement)",
                      r"(?:auto-?gen\w*|generee? automatiquement)[^.|]{0,40}\[diva\]"):
            assert not re.search(motif, bas), "%s : %s" % (nom, motif)
    t = nu(plat(fiche("composant-champ.md")))
    assert "composer-champ.md, etape 2" in t, "composant-champ.md : renvoi a composer-champ.md"
    return "composant-champ.md renvoie a composer-champ.md"


@cas("18. Multi_choix : les fichiers multichoix cites sont ceux du releve")
def cas18():
    """Une premiere fiche donnait rc 221 ; apres elle, les comptes sont restes ceux d'un autre
    pack que celui de la tete de fiche."""
    f = releve()["multi_choix"]["fichiers_multichoix"]
    t = nu(plat(fiche("composant-multi-choix.md")))
    attendu = "(corpus : cc %d, gt %d, rc %d, qu %d, pp %d...)" % (f["cc"], f["gt"], f["rc"],
                                                                f["qu"], f["pp"])
    assert attendu in t, "composant-multi-choix.md : %s absent" % attendu
    return attendu


@cas("19. FONCTIONNEL : l'analyse d'un objet ne coupe pas une ligne sur l'octet 0x85")
def cas19():
    """Le script decoupait avec `splitlines`, qui coupe aussi sur 0x85 : le libelle sortait
    tronque et son fragment comptait comme une cle `ht`."""
    d = dossier_essai(MASQUE_0X85)
    try:
        code, out, err = executer(ANALYSE, "--corpus", d, "--objet", "obj_texte")
    finally:
        nettoyer(d)
    assert code == 0, "exit %d : %s" % (code, err[-300:])
    assert 'texte (1) : "Total\x85HT=Prix" x1' in out, "libelle tronque : %s" % out[-200:]
    assert "\n  ht (" not in out, "fragment de libelle lu comme une cle"
    return "libelle entier, aucune fausse cle"


@cas("20. FONCTIONNEL : l'inventaire ne coupe pas une ligne sur l'octet 0x85")
def cas20():
    """Le fragment `id=Prix"` comptait comme une seconde cle `id` de [presentation], et
    l'inventaire signalait une violation de l'ordre canonique qui n'existait pas."""
    d = dossier_essai(MASQUE_0X85)
    try:
        code, out, err = executer(INVENTAIRE, "--corpus", d)
    finally:
        nettoyer(d)
    assert code == 0, "exit %d : %s" % (code, err[-300:])
    p = json.loads(out)["presentation"]
    assert p["keys"] == {"position": 1, "taille": 1, "id": 1, "wstyle": 1, "assist_noms": 1}, \
        p["keys"]
    assert p["order_violations"] == [], p["order_violations"]
    return "5 cles comptees une fois, 0 violation"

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
