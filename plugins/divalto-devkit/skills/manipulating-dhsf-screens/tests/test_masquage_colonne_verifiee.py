#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests du masquage conditionnel de colonne.

RETEX #180.

La demarche tient en quatre etapes, toutes mesurees sur les **8 022 sources livrees** du pack
(dont une corrigee). Changer l'affichage par `COLUMNINFO.Affichage` ne l'est pas : le standard
ne le fait jamais, et la page ne le propose pas. C'est ce que ces cas gardent.

- **Les deux contextes sont mesures**, pas devines : `ZoomEnteteTableau` vit dans 718
  programmes, tous de la famille zoom ; `XmeListGetId` dans 119, dont 89 % sans aucun
  `Zoom.Idtableau`. Le cas 2 confronte ces chiffres au releve.
- **La forme a un argument est fausse** : `XmeListGetId("NomDuTableau")`, un argument.
  Le standard en passe quatre, le nom en troisieme. Le cas 4 garde la correction -- la forme
  a un argument donne une erreur de nombre de parametres.
- **Le champ existe, les valeurs non.** `COLUMNINFO.Affichage` est verifie dans le
  dictionnaire systeme ; le standard ne l'emploie jamais. Le cas 7 garde la distinction
  champ/valeurs, et qu'aucun nom de valeur rapporte par un tiers ne soit livre.

Lancer :
    py manipulating-dhsf-screens/tests/run_all.py
"""
import glob
import io
import shutil
import subprocess
import tempfile
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
REF = os.path.join(SKILL, "reference")
RELEVE = os.path.join(REF, "mesures-corpus.json")
PAGE = os.path.join(REF, "xmesetattribut-dynamique.md")
SKILL_MD = os.path.join(SKILL, "SKILL.md")

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(p):
    return io.open(p, encoding="utf-8").read()


def nu(texte):
    return re.sub(r"[*`]", "", texte)


def plat(p):
    return " ".join(re.sub(r"\n[ \t]*>", "\n", lire(p)).split())


def bloc():
    return json.loads(lire(RELEVE))["masquage_colonne"]


def milliers(n):
    return "{:,}".format(n).replace(",", " ")


# --------------------------------------------------------------------------

@cas("1. Le releve porte le bloc, date, et dit sur quoi la mesure a porte")
def cas1():
    b = bloc()
    assert re.match(r"^\d{4}-\d{2}-\d{2}$", b.get("date", "")), "bloc sans date"
    assert b.get("_page") == "xmesetattribut-dynamique.md", "le bloc doit dire quelle page il fonde"
    note = b.get("_note", "")
    assert "8022" in note.replace(" ", ""), "dire le volume mesure"
    assert "ddsys" in note, (
        "la lecture du dictionnaire systeme est une source distincte du corpus : le dire")
    assert b.get("niveau") == "mesure", "niveau de preuve manquant"
    return "bloc date au %s" % b["date"]


@cas("2. Les deux contextes sont ecrits, avec leurs chiffres concordants")
def cas2():
    t = nu(plat(PAGE))
    c = bloc()["deux_contextes"]
    pct = round(100.0 * c["xmelistgetid_sans_zoom_idtableau"] / c["xmelistgetid_programmes"])
    # Chaque chiffre est ancre a SA LIGNE du tableau. Le chercher seul ne prouve rien : 119
    # apparait deux fois dans la page (« 119 » et « 106 sur 119 ») : cherche seul, en changer
    # un laissait le cas passer. Meme faiblesse que les cas 4 et 9 des
    # autres suites -- ancrer sur la phrase, jamais sur le nombre.
    for phrase, quoi in (
            ("appelant ZoomEnteteTableau | %d" % c["zoomentetetableau_programmes"],
             "programmes Zoom"),
            ("appelant XmeListGetId | %d" % c["xmelistgetid_programmes"], "programmes hors Zoom"),
            ("dont %d sans aucun" % c["xmelistgetid_hors_famille_zoom"], "hors famille zoom"),
            ("%d sur %d, soit %d %%" % (c["xmelistgetid_sans_zoom_idtableau"],
                                        c["xmelistgetid_programmes"], pct),
             "part disjointe"),
            ("se croisent | %d" % c["intersection"], "intersection")):
        assert phrase in t, (
            "%s : la page ne porte pas %r -- un chiffre non rattache a son affirmation ne "
            "prouve rien" % (quoi, phrase))
    assert "Zoom SQL" in t and "hors Zoom SQL" in t, "nommer les deux contextes"
    assert "Zoom.Idtableau" in t and "XmeListGetId" in t, (
        "donner l'identifiant a employer dans chaque contexte")
    assert "surcharge du masque" in t, "dire OU brancher le traitement hors Zoom"
    return "%d vs %d programmes, %d %% disjoints" % (
        c["zoomentetetableau_programmes"], c["xmelistgetid_programmes"], pct)


@cas("3. ZoomEnteteTableau hors Zoom : jamais appelee, et SANS erreur")
def cas3():
    """C'est le silence qui coute.

    Implementer la procedure dans un programme protege ne produit ni effet ni message : on
    cherche ailleurs pendant des heures. Une page qui dirait seulement « ca ne marche pas »
    n'aiderait pas.
    """
    t = nu(plat(PAGE))
    assert "n'est appelee que par le moteur Zoom SQL" in t, "enoncer la regle"
    assert "jamais" in t, "et sa consequence dans un programme protege"
    assert "aucune erreur" in t, (
        "dire que rien ne le signale -- c'est ce qui rend le piege couteux")
    return "regle et silence documentes"


@cas("4. La signature de XmeListGetId est CORRIGEE, avec l'erreur qu'elle evite")
def cas4():
    """L'appel a UN argument, le nom en premiere position, est faux sur les deux
    points : 131 des 132 appels du standard en passent quatre, et le nom est le troisieme.
    """
    t = nu(plat(PAGE))
    x = bloc()["xmelistgetid"]
    assert "QUATRE arguments" in t, "dire le nombre en toutes lettres"
    assert str(x["appels"]) in t and str(x["a_quatre_arguments"]) in t, (
        "les chiffres qui fondent la correction doivent figurer")
    assert "3e argument, pas le 1er" in t or "3e argument" in t, (
        "dire OU se trouve le nom du tableau")
    assert "erreur de nombre de parametres" in t, (
        "dire ce qui arrive si on suit la forme fautive")
    assert x.get("correction_du_retex"), "le releve doit garder la correction"
    return "%d appels, %d a quatre arguments" % (x["appels"], x["a_quatre_arguments"])


@cas("5. Le numero de colonne : ordinal, jamais un nom -- et il s'obtient par le nom de la donnee (#820, #821)")
def cas5():
    t = nu(plat(PAGE))
    n = bloc()["numero_de_colonne"]
    assert n["second_argument_nom"] == 0, "le releve doit porter le zero"
    assert str(n["appels_get_et_set"]) in t, "le nombre d'appels mesures doit figurer"
    assert "toujours un numero" in t and "jamais un nom" in t, "enoncer la regle"
    # #820 / #821 : la doc Ywpf documente XmeListGetColumnNumberByName ; la page affirmait le contraire.
    assert "aucune fonction de correspondance" not in t, (
        "la correspondance nom -> numero existe : XmeListGetColumnNumberByName")
    assert "XmeListGetColumnNumberByName" in t, "donner la fonction qui resout le nom"
    assert ("La fonction rend 0 si la donnee n'est pas une colonne du tableau, ou si sa colonne est cachee"
            in t), "la note de XmeListGetColumnNumberByName : 0 pour une colonne absente ou cachee"
    assert "aucune fonction de correspondance" not in n.get("confirme_le_retex", "") and (
        "XmeListGetColumnNumberByName" in n.get("confirme_le_retex", "")), (
        "le releve porte la meme correction que la page")
    assert "change silencieusement" in t, (
        "l'ordinal bouge si l'ordre des colonnes change : c'est le vrai risque")
    assert "XmeListGetUserColumns" in t and "fl_aff=non" in t, (
        "dire que l'utilisateur choisit ses colonnes, et le piege du tri (#820)")
    return "%d appels, 0 par nom" % n["appels_get_et_set"]


@cas("6. COLUMNINFO : le champ Affichage existe, et Visibilite en est distinct")
def cas6():
    t = nu(plat(PAGE))
    c = bloc()["columninfo"]
    assert "ddsys.dhsd" in t, "nommer la source du dictionnaire"
    assert str(c["nb_champs"]) in t, "le nombre de champs doit figurer"
    assert "Affichage" in t and "Visibilite" in t, "nommer les deux champs"
    # Ancre sur LA LIGNE du tableau, pas sur « ne pas confondre » -- cette formule apparait
    # aussi dans le titre de section et dans le sommaire, sans rapport avec ces deux champs.
    # Ancre sur la formule, confondre les deux champs laissait le cas passer.
    assert "Visibilite | un autre champ, distinct" in t, (
        "les deux champs existent : la ligne doit dire explicitement qu'ils sont distincts")
    assert "EXISTE" in c["champ_affichage"], (
        "le releve doit porter que le champ est VERIFIE, pas suppose")
    for champ in ("Libelle", "Nomdonnee", "Bulle"):
        assert champ in t, "champ reellement employe non cite : %s" % champ
    return "%d champs, Affichage verifie, Visibilite distinct" % c["nb_champs"]


@cas("7. Le CHAMP Affichage est verifie, ses VALEURS ne sont pas etablies -- et aucune valeur rapportee "
     "par un tiers n'est livree")
def cas7():
    """Garde la distinction champ / valeurs, et ce qui ne se livre pas.

    Le champ est verifie (`ddsys.dhsd`) ; les valeurs ne le sont pas : le standard n'emploie
    jamais le champ. Des noms de valeurs rapportes par un partenaire (`AFFCOL_*`), que rien de
    livre ne declare, et l'hypothese de leur origine, ne se livrent plus.
    """
    t = nu(plat(PAGE))
    b = bloc()
    assert "Le champ Affichage existe" in t, "le champ est verifie : le dire"
    assert "Les valeurs a lui affecter ne sont pas etablies" in t, "les valeurs ne le sont pas : le dire"
    assert "8 022" in t and "0 usage" in t, "avec la mesure qui le fonde"
    for interdit in ("AFFCOL", "retour terrain", "vraisemblablement", "module compile", "interroger le graphe"):
        assert interdit not in t, "la page livre encore %r" % interdit
    assert b.get("non_verifie"), "le releve doit porter la meme reserve"
    assert "CHAMP Affichage, lui, est verifie" in b["non_verifie"], "et la meme distinction"
    for interdit in ("AFFCOL", "retour terrain", "Vraisemblablement"):
        assert interdit not in b["non_verifie"], "le releve livre encore %r" % interdit
    return "champ verifie, valeurs non etablies, rien de rapporte"


@cas("8. La demarche en contexte non-Zoom : ses etapes mesurees, et rien de non mesure propose")
def cas8():
    t = nu(plat(PAGE))
    for etape in ("surcharge du masque", "avant affichage", "XmeListGetId",
                  "XmeListGetColumn", "XmeListSetColumn"):
        assert etape in t, "etape absente de la demarche : %s" % etape
    assert "1 a 4 sont mesurees" in t, "dire que les etapes donnees sont mesurees"
    assert "ce skill ne le propose pas" in t, "et que le changement d'affichage par COLUMNINFO.Affichage ne l'est pas"
    assert "5. Modifier COLUMNINFO.Affichage" not in t, "l'etape non mesuree est encore proposee"
    return "4 etapes mesurees, la 5e retiree"


@cas("9. Aucune trace de poste, page atteignable, liens resolus")
def cas9():
    motifs = [
        (r"[A-Za-z]:[\\/]", "chemin absolu Windows"),
        (r"\\\\[A-Za-z0-9]", "chemin UNC"),
        (r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "adresse mail"),
    ]
    trouves = []
    texte = lire(PAGE)
    for motif, libelle in motifs:
        for m in re.finditer(motif, texte):
            trouves.append("%s : %s %r" % (os.path.basename(PAGE), libelle, m.group(0)))
    assert not trouves, "\n         ".join(trouves)
    assert "xmesetattribut-dynamique.md" in lire(SKILL_MD), (
        "une page que le SKILL.md ne cite pas n'existe pas pour le lecteur")
    base = os.path.dirname(PAGE)
    casses = [c for c in re.findall(r"\]\(([^)#]+\.(?:md|json))\)", texte)
              if not os.path.isfile(os.path.normpath(os.path.join(base, c)))]
    assert not casses, "lien(s) casse(s) : %s" % casses
    return "3 formes interdites, page citee, liens resolus"


@cas("10. Dans un zoom, XmeListGetId s'emploie aussi -- avec Zoom.MsqEcran, jamais MZ.MeCle -- et la page "
     "renvoie a coding-diva-advanced (defaut ancien : elle le laissait croire reserve au hors-zoom)")
def cas10():
    """#574 : la phrase « c'est ce qui rend XmeListGetId necessaire » laissait croire la fonction
    reservee au hors-zoom ; le standard l'emploie dans ses zooms, avec `Zoom.MsqEcran`. Le message
    d'execution rapporte par le partenaire, non reproduit, ne s'ecrit plus.
    """
    para = next((p for p in re.split(r"\n\s*\n", nu(lire(PAGE)))
                 if p.lstrip().startswith("Zoom.Idtableau n'est pas disponible hors contexte Zoom SQL")), "")
    para = " ".join(para.split())
    for k in ("necessaire hors zoom", "Dans un zoom, XmeListGetId s'emploie aussi", "Zoom.MsqEcran",
              "jamais MZ.MeCle", "coding-diva-advanced"):
        assert k in para, "absent du paragraphe : %r -- %s" % (k, para[:240])
    assert "0x1E67" not in para, "message rapporte, non reproduit, revenu : %s" % para[:240]
    lien = re.search(r"\]\(([^)]*zoom-vs-programme\.md)\)", para)
    assert lien and os.path.isfile(os.path.normpath(os.path.join(os.path.dirname(PAGE), lien.group(1)))), (
        "le renvoi doit etre un lien qui se resout : %s" % (lien.group(1) if lien else None))
    return "renvoi resolu vers %s" % lien.group(1)


def section_tri():
    """La section « Trier ou viser une colonne que l'utilisateur ne voit pas » de la page, aplatie."""
    m = re.search(r"(?ms)^## Trier ou viser une colonne que l'utilisateur ne voit pas\n(.*?)(?=^## |\Z)", lire(PAGE))
    return nu(" ".join(m.group(1).split())) if m else ""


@cas("11. #820 -- l'utilisateur choisit ses colonnes : fl_aff=non (la valeur la plus frequente), l'option Xwin qui "
     "montre tout au developpeur, XmeListGetUserColumns sur la page courante ; le tri silencieux rapporte, non "
     "reproduit, n'est plus livre")
def cas11():
    s = section_tri()
    assert s, "section « Trier ou viser une colonne que l'utilisateur ne voit pas » absente"
    for attendu in ("| fl_aff=non | Non par defaut | non affichee", "21 735 colonnes de tableau sur 52 588",
                    "Afficher toutes les colonnes des tableaux (a l'execution)", "XmeListGetUserColumns(<idTableau>)",
                    "Elle ne s'appelle que si la page qui porte le tableau est la page courante"):
        assert attendu in s, "absent : %s" % attendu
    for interdit in ("retour terrain", "n'est pas applique, sans aucun message", "Non verifie a l'execution"):
        assert interdit not in s, "la section livre encore : %s" % interdit
    sommaire = [l for l in lire(PAGE).split("\n") if l.startswith("- **Trier ou viser une colonne")]
    assert sommaire, "la section n'est pas au sommaire de la page"
    return "choix de l'utilisateur, option Xwin, sans le tri rapporte"


@cas("12. decision -- une colonne qui sert de critere de tri reste toujours affichee (aucune ligne fl_aff) ; aucune "
     "page ne donne pour modele le tri d'un programme du standard qui vise des colonnes masquees")
def cas12():
    s = section_tri()
    assert ("Une colonne qui sert de critere de tri reste toujours affichee : aucune ligne fl_aff "
            "(Xwin : « Toujours »)") in s, "la decision, avec sa forme dans le masque"
    assert "add-column pose une colonne Toujours par defaut" in s, "le defaut du script, dit la ou il sert"
    skill_md = nu(" ".join(lire(SKILL_MD).split()))
    assert "Defaut du script : toujours" in skill_md and "jamais pour une colonne qui sert de critere de tri" in skill_md
    assert "numero de colonne par nom (XmeListGetColumnNumberByName, 0 a tester)" in skill_md, (
        "la ligne d'index de la page dit ce que rend la fonction pour une colonne absente ou cachee : 0")
    racine = os.path.dirname(SKILL)
    cites = []
    for sk in (SKILL, os.path.join(racine, "coding-a5pmtab-screens")):
        for p in [os.path.join(sk, "SKILL.md")] + sorted(glob.glob(os.path.join(sk, "reference", "**", "*.md"),
                                                                    recursive=True)):
            if os.path.isfile(p) and "gtttoaa001" in lire(p).lower():
                cites.append(os.path.relpath(p, racine))
    assert not cites, "gtttoaa001.dhsp cite dans : %s" % cites
    return "decision ecrite, script aligne"


@cas("13. defaut ancien -- le gabarit de zoom : les colonnes des criteres de tri du RecordSql genere (code, libelle) "
     "n'ont aucune ligne fl_aff (toujours affichees) ; une colonne ajoutee par dhsf_template garde fl_aff=oui")
def cas13():
    """Le zoom genere trie par les deux Case de l'<ORDERBY> que pose generating-recordsql (Par_Code sur le champ cle,
    Par_<Libelle> sur le libelle). La colonne du libelle portait fl_aff=oui : l'utilisateur pouvait la retirer.
    """
    rsql = lire(os.path.join(os.path.dirname(SKILL), "generating-recordsql", "scripts", "templates",
                             "recordsql.dhsq.j2"))
    assert "Case Par_Code" in rsql and "Case Par_{{ ChampLibelle }}" in rsql, "les criteres de tri du RecordSql genere"

    def colonnes(texte):
        out = {}
        for bloc in texte.replace("\r\n", "\n").split("[champ_tableau]")[1:]:
            bloc = re.split(r"\n\s*\[(?:obj_texte|champ|tableau|page|onglet)\]", bloc)[0]
            d = re.search(r"donnee=\w+,(\w+),", bloc)
            if d:
                out[d.group(1).lower()] = [l.strip() for l in bloc.split("\n") if l.strip().startswith("fl_aff")]
        return out

    gab = colonnes(io.open(os.path.join(SKILL, "templates", "template_zoom_sql.dhsf"), encoding="iso-8859-1").read())
    assert gab.get("codecle") == [] and gab.get("lib") == [], "gabarit : %s" % gab
    tmp = tempfile.mkdtemp(prefix="zz_fl_aff_")
    try:
        sortie = os.path.join(tmp, "zzez913_sql.dhsf")
        params = {"vue_lower": "zzvue", "vue_camel": "ZzVue", "champ_cle": "Code",
                  "fields": [{"name": "Montant", "label": "Montant"}]}
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
        r = subprocess.run([sys.executable, "-B", os.path.join(SKILL, "scripts", "dhsf_template.py"), "--template",
                            "zoom", "--output", sortie, "--params", json.dumps(params)], capture_output=True, env=env)
        assert r.returncode == 0 and os.path.isfile(sortie), r.stderr.decode("utf-8", "replace")[-300:]
        gen = colonnes(io.open(sortie, encoding="iso-8859-1").read())
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    assert gen.get("code") == [] and gen.get("lib") == [], "zoom genere, criteres de tri : %s" % gen
    assert gen.get("montant") == ["fl_aff=oui"], "colonne ajoutee, hors tri, inchangee : %s" % gen
    return "code et libelle toujours affiches ; colonne ajoutee en fl_aff=oui"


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
