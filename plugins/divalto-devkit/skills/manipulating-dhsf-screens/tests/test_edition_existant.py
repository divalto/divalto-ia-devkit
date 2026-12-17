#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Modifier un masque EXISTANT : pages, enregistrements, code, adaptation a une autre table, noms.

Chaque cas rejoue la situation d'un partenaire (#571, #592, #672, #764, #916) ou une regle
d'edition (cas « Decision ») sur un masque fabrique aux noms neutres, ISO-8859-1 + CRLF :
  - #571 : une page posee au-dela de la derniere laissait un trou ; sans numero,
    l'action plantait ; un champ lie a une instance non declaree passait la validation ;
  - #592 : la ligne [enregistrements] est exigee pour l'objet, la declaration du code non ;
  - #672 : corriger du code deja ecrit dans le [diva] d'un masque n'avait aucune voie ;
  - #764 : adapter un masque a une autre table (liaisons, listes de choix, champs sans
    equivalent) ;
  - #916 : poser un `noms=` sur des objets existants.

Lancer :
    py manipulating-dhsf-screens/tests/test_edition_existant.py
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SCRIPTS = os.path.join(SKILL, "scripts")
MODIF = os.path.join(SCRIPTS, "dhsf_modify.py")
ADD_FK = os.path.join(SCRIPTS, "dhsf_add_fk.py")
PATCH = os.path.join(SKILL, "..", "writing-diva-files", "scripts", "patch_file.py")
WRITE = os.path.join(SKILL, "..", "writing-diva-files", "scripts", "write_file.py")
CAS = []
TMP = None


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def ecrire(nom, texte):
    p = os.path.join(TMP, nom)
    with open(p, "wb") as f:
        f.write(texte.replace("\r\n", "\n").replace("\n", "\r\n").encode("iso-8859-1"))
    return p


def lire(p):
    with open(p, "rb") as f:
        return f.read()


def texte(p):
    return lire(p).decode("iso-8859-1").replace("\r\n", "\n")


def lancer(script, *args):
    r = subprocess.run([sys.executable, script] + list(args), capture_output=True,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    out = r.stdout.decode("utf-8", "replace")
    try:
        js = json.loads(out[out.index("{"):]) if "{" in out else None
    except ValueError:
        js = None
    return r.returncode, js, out + r.stderr.decode("utf-8", "replace")


def modif(p, action, params, *autres):
    return lancer(MODIF, "--path", p, "--action", action, "--params", json.dumps(params), *autres)


def page(numero, ident, corps=""):
    return ("[page]\n numero=%d\n fond=\"STD\"\n nb_lig=25\n nb_col=90\n offset_lig=1\n"
            " offset_col=1\n ident_unique=%d\n%s" % (numero, ident, corps))


CHAMP_CODE = """ [obj_texte]
  [presentation]
   position=20,5
   taille=9,45
   id=1
   wstyle="STD"
  [texte]
   texte="Code"
 [champ]
  [presentation]
   position=20,51
   taille=9,80
   id=2
   wstyle="CHAMP_SAISI"
  [description]
   donnee=zzart,codart,zzart
"""


def masque(pages=3, dernier_id_page=7, surcharge=False, enregistrements=None, diva=None,
           diva_base="", corps_page1=CHAMP_CODE):
    """Un masque de `pages` pages (1..N), une instance zzart declaree."""
    enr = enregistrements if enregistrements is not None else [' "zzrsart.dhoq",,zzart,zzart,1024,1']
    tete = [";>xwin4obj                              7.0       20260101000000      ",
            "[masque]", ' utilisateur="ZZ"', ' date_modification="01/01/2026"']
    if surcharge:
        tete += [" dernier_id=1000000", " surcharge=oui", ' date_modif_base="20110627153907"',
                 " dernier_id_page=100000", " niveau_surcharge=1"]
    else:
        tete += [" dernier_id=20", " dernier_id_page=%d" % dernier_id_page]
    corps = "\n".join(tete) + "\n[defaut]\n[enregistrements]\n" + "\n".join(enr) + "\n"
    for n in range(1, pages + 1):
        corps += page(n, n, corps_page1 if n == 1 else "")
    code = diva if diva is not None else ('Public Record "zzfdd.dhsd" zzmem zzmem\n'
                                          "Procedure Champ_Code_Ap\nbeginp\n  a = 1\nendp\n")
    corps += "[ressources]\n[diva]\n" + code + "[/diva]\n[diva_base]\n" + diva_base + "[/diva]\n"
    return corps


def numeros(p):
    return [int(n) for n in re.findall(r"(?m)^ numero=(\d+)$", texte(p))]


def violations(js, champ="violations"):
    return [(v["rule"], v["page"]) for v in (js or {}).get(champ, [])]


# ---------------------------------------------------------------------------
# #571 et #592 : pages, enregistrements
# ---------------------------------------------------------------------------

@cas("#571 -- une page au numero `dernier_id_page + 1` (un trou) est refusee et dit le numero libre ; "
     "sans numero, la page qui suit la derniere ; un masque troue est signale (DHSF08)")
def cas1():
    p = ecrire("zz571.dhsf", masque(pages=3, dernier_id_page=7))
    avant = lire(p)
    params = {"libelle": "Popup", "onglet_nom": "ZZ", "onglet_libelle": "Zz"}
    code, js, out = modif(p, "add-page", dict(params, numero=8), "--no-backup")
    assert code == 1 and lire(p) == avant, (code, out[:300])
    assert "sans trou" in js["error"] and "Numero a prendre : 4" in js["error"] \
        and "ident_unique" in js["error"], js["error"]
    # L'erreur de compilation qu'un partenaire a obtenue (#571) n'a pas ete reproduite : le refus
    # ne la cite plus.
    assert "Erreur 30" not in js["error"] and "Page/Bloc" not in js["error"], js["error"]
    code, js, out = modif(p, "add-page", params, "--no-backup")
    assert code == 0 and js["numero"] == 4 and numeros(p) == [1, 2, 3, 4] and js["reserve"] == [], out[:300]
    troue = ecrire("zz571t.dhsf", masque(pages=3).replace(" numero=3\n", " numero=4\n"))
    code, js, out = modif(troue, "validate", {})
    assert code == 1 and violations(js) == [("DHSF08", 3)], violations(js)
    code, js, out = modif(troue, "add-page", params, "--no-backup")
    # La page comble le trou, a sa place : les pages du standard sont toujours dans l'ordre.
    assert code == 0 and js["numero"] == 3 and numeros(troue) == [1, 2, 3, 4], (numeros(troue), out[:300])
    return "8 refuse (numero libre 4), sans numero : 4 ; masque 1,2,4 : DHSF08 sur 3, puis la page 3 posee avant la 4"


@cas("#571 / #592 -- un champ lie a une instance declaree seulement par `Public Record` dans le code : "
     "la post-validation et validate le signalent (DHSF09) et nomment add-record")
def cas2():
    p = ecrire("zz592.dhsf", masque())
    code, js, out = modif(p, "add-field", {"page_numero": 2, "label": "Num", "vue": "zzmem",
                                           "champ": "num", "alias": "zzmem"}, "--no-backup")
    pv = js["post_validation"]
    assert code == 0 and pv["valid"] is False and [v["rule"] for v in pv["nouvelles"]] == ["DHSF09"], pv
    detail = pv["nouvelles"][0]["detail"]
    assert "add-record" in detail and "[enregistrements]" in detail, pv
    # L'Erreur 18 rapportee (#571, #592) n'a pas ete reproduite : le message ne la cite plus.
    assert "Erreur 18" not in detail and "Enregistrement inconnu" not in detail, detail
    code, js, out = modif(p, "validate", {})
    assert code == 1 and violations(js) == [("DHSF09", 2)], violations(js)
    return "DHSF09 apres add-field et dans validate"


@cas("Defaut ancien -- add-field sur une page sans objet pose le champ dans CETTE page (il tombait une "
     "ligne trop loin, dans la page suivante)")
def cas3():
    p = ecrire("zzvide.dhsf", masque(pages=3))
    code, js, out = modif(p, "add-field", {"page_numero": 2, "label": "Ref", "vue": "zzart",
                                           "champ": "ref", "alias": "zzart"}, "--no-backup")
    sys.path.insert(0, SCRIPTS)
    from dhsf_parser import parse_dhsf
    pages = {pg["numero"]: [e["type"] for e in pg["elements"]] for pg in parse_dhsf(p)["pages"]}
    assert code == 0 and pages[2] == ["obj_texte", "champ"] and pages[3] == [], pages
    assert numeros(p) == [1, 2, 3], numeros(p)
    return "obj_texte + champ en page 2, page 3 vide"


@cas("#592 -- TEMOIN : une instance declaree dans [enregistrements] et absente du code ne leve rien "
     "(17 % des instances liees du standard)")
def cas4():
    p = ecrire("zz592t.dhsf", masque(diva="Procedure Champ_Code_Ap\nbeginp\n  a = 1\nendp\n"))
    code, js, out = modif(p, "validate", {})
    assert code == 0 and violations(js) == [], (code, violations(js))
    # L'instance se compare sans la casse (DIVA l'ignore) : 13 lignes [enregistrements] du
    # standard l'ecrivent avec des majuscules ; ici, c'est l'objet qui en porte.
    casse = ecrire("zz592c.dhsf", masque(corps_page1=CHAMP_CODE.replace("donnee=zzart,codart,zzart",
                                                                         "donnee=zzart,codart,ZzArt")))
    code, js, out = modif(casse, "validate", {})
    assert code == 0 and violations(js) == [], ("casse", code, violations(js))
    return "aucun constat, casse ignoree"


@cas("Decision -- add-record : la taille d'une table vient de son dictionnaire, jamais devinee ; "
     "1024 pour un RecordSql ; deja declaree : rien ecrit")
def cas5():
    p = ecrire("zzrec.dhsf", masque())
    ecrire("zzfdd.dhsd", "[TABLE]\nVersion=1\nNom=zzautre,Autre,1\nTaille=10,10\n[CHAMPS]\n"
                         "[TABLE]\nVersion=1\nNom=zzmem,Memoire,1\nTaille=4321,4321\nPack=0,0\n"
                         "[CHAMPS]\nNom=Num,1,2,N,0,0,N,3\n")
    code, js, out = modif(p, "add-record", {"fichier": "zzfdd.dhsd", "table": "zzmem",
                                            "alias": "zzmem"}, "--no-backup")
    assert code == 0 and js["taille_lue"] == 4321, out[:300]
    assert ' "zzrsart.dhoq",,zzart,zzart,1024,1\n "zzfdd.dhsd",,zzmem,zzmem,4321,0\n[page]' in texte(p), texte(p)[:400]
    code, js, out = modif(p, "add-record", {"fichier": "ZzRsDeux.dhoq", "table": "ZzDeux",
                                            "alias": "ZzDeux"}, "--no-backup")
    assert code == 0 and ' "zzrsdeux.dhoq",,zzdeux,zzdeux,1024,1\n' in texte(p), out[:300]
    avant = lire(p)
    code, js, out = modif(p, "add-record", {"fichier": "zzfdd.dhsd", "table": "zzmem",
                                            "alias": "ZZMEM"}, "--no-backup")
    assert code == 0 and js["fichier_modifie"] is False and lire(p) == avant, out[:300]
    os.remove(os.path.join(TMP, "zzfdd.dhsd"))
    code, js, out = modif(p, "add-record", {"fichier": "zzfdd.dhsd", "table": "zzmem",
                                            "alias": "zztrois"}, "--no-backup")
    assert code == 1 and lire(p) == avant and "jamais devinee" in js["error"], out[:300]
    code, js, out = modif(p, "validate", {})
    assert code == 0, violations(js)
    return "4321 lu, 1024 pour un .dhoq, doublon sans ecriture, dictionnaire absent refuse"


# ---------------------------------------------------------------------------
# Regles : reserve de pages d'une surcharge
# ---------------------------------------------------------------------------

RESERVE = ("[page]\n numero=%d\n fond=\"STD\"\n efface=complet\n nb_lig=25\n nb_col=90\n"
           " offset_lig=1\n offset_col=1\n ident_unique=%d\n")


@cas("Decision -- surcharge sans page propre : 5 pages vides de reserve, puis la page ; ensuite, la "
     "suivante sans nouvelle reserve ; `sans_reserve` ; jamais de saut de numero")
def cas6():
    params = {"libelle": "Spe", "onglet_nom": "ZZ", "onglet_libelle": "Zz"}
    p = ecrire("zzres.dhsf", masque(pages=3, surcharge=True))
    avant = lire(p)
    code, js, out = modif(p, "add-page", dict(params, numero=4), "--no-backup")
    assert code == 1 and lire(p) == avant and "reserve de 5 pages vides (4 a 8)" in js["error"] \
        and "laisserait un trou" not in js["error"] and "sans_reserve" in js["error"], out[:400]
    code, js, out = modif(p, "add-page", params, "--no-backup")
    assert code == 0 and js["numero"] == 9 and js["ident_unique"] == 100006, out[:300]
    assert [r["numero"] for r in js["reserve"]] == [4, 5, 6, 7, 8], js["reserve"]
    t = texte(p)
    for k, n in enumerate(range(4, 9)):
        assert RESERVE % (n, 100001 + k) in t, "page de reserve %d mal formee" % n
    assert numeros(p) == list(range(1, 10)) and "dernier_id_page=100006" in t, numeros(p)
    code, js, out = modif(p, "add-page", params, "--no-backup")
    assert code == 0 and js["numero"] == 10 and js["reserve"] == [], out[:300]
    p2 = ecrire("zzres2.dhsf", masque(pages=3, surcharge=True))
    code, js, out = modif(p2, "add-page", dict(params, sans_reserve=True), "--no-backup")
    assert code == 0 and js["numero"] == 4 and js["reserve"] == [] and js["ident_unique"] == 100001, out[:300]
    p3 = ecrire("zzres3.dhsf", masque(pages=3))
    code, js, out = modif(p3, "add-page", params, "--no-backup")
    assert code == 0 and js["numero"] == 4 and js["reserve"] == [], "hors surcharge : %s" % out[:300]
    code, js, out = modif(p, "validate", {})
    assert code == 0 and not [v for v in js["violations"] if v["rule"] == "DHSF08"], violations(js)
    return "4 refuse ; reserve 4-8 (100001-100005), page 9 ; puis 10 ; sans_reserve : 4 ; hors surcharge : 4"


# ---------------------------------------------------------------------------
# #672 et decisions : le code d'un masque, la copie du standard, les dates
# ---------------------------------------------------------------------------

DIVA_SPE = "Procedure Page_Zz_Av\nBeginp\n  Standard.Page_Zz_Av\n  a = 1\nEndp\n"
DIVA_STD = "Public Procedure Page_Zz_Av\nBeginP\n  a = 1\nEndP\n"


@cas("#672 -- corriger du code deja ecrit dans le [diva] d'une surcharge : replace et insert passent "
     "sans --force-structured, le reste du masque intact ; un [diva] vide accepte une insertion")
def cas7():
    p = ecrire("zz672u.dhsf", masque(surcharge=True, diva=DIVA_SPE, diva_base=DIVA_STD))
    avant = texte(p)
    code, js, out = lancer(PATCH, "--path", p, "--op", "replace", "--anchor", "  a = 1",
                           "--expect", "1", "--content", "  a = 2", "--no-backup")
    assert code == 1 and "trouvee 2 fois" in out.replace("matchee", "trouvee"), out[:300]
    code, js, out = lancer(PATCH, "--path", p, "--op", "substitute", "--find",
                           "  Standard.Page_Zz_Av\n  a = 1", "--content", "  Standard.Page_Zz_Av\n  a = 2",
                           "--no-backup")
    assert code == 0, out[:300]
    code, js, out = lancer(PATCH, "--path", p, "--op", "insert", "--anchor", "  a = 2",
                           "--content", "  b = 3", "--no-backup")
    assert code == 0, out[:300]
    apres = texte(p)
    assert apres == avant.replace("  Standard.Page_Zz_Av\n  a = 1\n",
                                  "  Standard.Page_Zz_Av\n  a = 2\n  b = 3\n"), apres[-300:]
    vide = ecrire("zz672v.dhsf", masque(surcharge=True, diva="", diva_base=DIVA_STD))
    n = texte(vide).split("\n").index("[diva]") + 1
    code, js, out = lancer(PATCH, "--path", vide, "--op", "insert", "--line", str(n),
                           "--expect-content", "[diva]", "--content", "Procedure Zz\nBeginp\nEndp",
                           "--no-backup")
    assert code == 0 and "[diva]\nProcedure Zz\nBeginp\nEndp\n[/diva]\n[diva_base]" in texte(vide), out[:300]
    # La commande de la page (procedure entiere, ancre en debut de ligne) : elle ne voit pas la
    # `Public Procedure` homonyme de [diva_base].
    page = open(os.path.join(SKILL, "reference", "edition-masque-existant.md"), encoding="utf-8").read()
    assert '--op replace --regex --anchor "^Procedure Page_Zz_Av' in page, "commande de la page"
    q = ecrire("zz672r.dhsf", masque(surcharge=True, diva=DIVA_SPE, diva_base=DIVA_STD))
    nouvelle = os.path.join(TMP, "zzproc.txt")
    with open(nouvelle, "w", encoding="utf-8") as f:
        f.write("Procedure Page_Zz_Av\nBeginp\n  Standard.Page_Zz_Av\n  a = 9\nEndp\n")
    code, js, out = lancer(PATCH, "--path", q, "--op", "replace", "--regex", "--anchor",
                           "^Procedure Page_Zz_Av" + chr(92) + "b", "--end-anchor", "endp",
                           "--content-file", nouvelle, "--no-backup")
    assert code == 0 and "  a = 9\nEndp\n[/diva]\n[diva_base]\n" + DIVA_STD in texte(q), out[:300]
    return "replace ambigu refuse, substitute et insert dans [diva] passent, [diva] vide rempli, commande de la page jouee"


@cas("Decision standard -- [diva_base], copie du code standard d'une surcharge : refuse meme avec "
     "--force-structured, et le refus dit comment surcharger (`Standard.<nom>`)")
def cas8():
    p = ecrire("zzq1u.dhsf", masque(surcharge=True, diva=DIVA_SPE, diva_base=DIVA_STD))
    avant = lire(p)
    code, js, out = lancer(PATCH, "--path", p, "--op", "replace", "--anchor", "  a = 1", "--expect", "2",
                           "--content", "  a = 2", "--no-backup")
    assert code == 1 and lire(p) == avant, out[:300]
    code, js, out = lancer(PATCH, "--path", p, "--op", "replace", "--anchor", "  a = 1", "--expect", "2",
                           "--content", "  a = 2", "--force-structured", "--no-backup")
    assert code == 1 and lire(p) == avant and "diva_base" in out and "Standard.<nom>" in out, out[:400]
    code, js, out = lancer(PATCH, "--path", p, "--op", "replace", "--anchor", ' utilisateur="ZZ"',
                           "--content", ' utilisateur="YY"', "--no-backup")
    assert code == 1 and lire(p) == avant and "zone de code" in out, out[:300]
    # Une insertion juste avant la balise qui ferme [diva_base] est dans [diva_base].
    fin_base = len(texte(p).rstrip("\n").split("\n"))
    code, js, out = lancer(PATCH, "--path", p, "--op", "insert", "--line", str(fin_base), "--position",
                           "before", "--expect-content", "[/diva]", "--content", "  b = 3",
                           "--force-structured", "--no-backup")
    assert code == 1 and lire(p) == avant and "diva_base" in out, out[:300]
    return "[diva_base] refuse, force comprise, insertion a sa borne comprise ; la partie declarative demande --force-structured"


@cas("Decision standard -- le compagnon `_base` d'une surcharge (la copie du standard) ne s'ecrit jamais : "
     "dhsf_modify, dhsf_add_fk et patch_file (meme force) refusent, validate reste permis")
def cas9():
    p = ecrire("zzq1_base.dhsf", masque())
    avant = lire(p)
    code, js, out = modif(p, "add-page", {"libelle": "P", "onglet_nom": "Z", "onglet_libelle": "Z"})
    assert code == 1 and lire(p) == avant and "compagnon _base" in js["error"], out[:300]
    code, js, out = modif(p, "set-noms", {"page_numero": 1, "ids": [2], "noms": "zz"})
    assert code == 1 and lire(p) == avant, out[:300]
    code, js, out = lancer(ADD_FK, "--path", p, "--rsql", "ZzSQL", "--src-table", "ZzArt",
                           "--fk", "Codart:T013:9053")
    assert code == 1 and lire(p) == avant and "compagnon _base" in out, out[:300]
    for force in ([], ["--force-structured"]):
        code, js, out = lancer(PATCH, "--path", p, "--op", "replace", "--anchor", "  a = 1",
                               "--content", "  a = 2", "--no-backup", *force)
        assert code == 1 and lire(p) == avant and "compagnon _base" in out, out[:300]
    imprimante = ecrire("zzq1_base.dhsi", masque())
    avant_i = lire(imprimante)
    code, js, out = lancer(PATCH, "--path", imprimante, "--op", "replace", "--anchor", "  a = 1",
                           "--content", "  a = 2", "--force-structured", "--no-backup")
    assert code == 1 and lire(imprimante) == avant_i and "compagnon _base" in out, out[:300]
    contenu = os.path.join(TMP, "zzcontenu.txt")
    with open(contenu, "w", encoding="utf-8") as f:
        f.write("zz")
    code, js, out = lancer(WRITE, "--path", p, "--content-file", contenu, "--expect-sha256",
                           hashlib.sha256(avant).hexdigest(), "--no-backup")
    assert code == 1 and lire(p) == avant and "compagnon _base" in out, out[:300]
    code, js, out = modif(p, "validate", {})
    assert code == 0 and js["success"] is True, out[:300]
    assert not os.path.exists(p + ".devkit.bak"), "une sauvegarde a ete posee sur la copie du standard"
    return "refus de dhsf_modify, dhsf_add_fk, patch_file (.dhsf et .dhsi, force comprise), write_file ; validate passe"


@cas("Decision dates -- `date_modif_base` (la date du standard, immuable dans la version) n'est jamais "
     "reecrite : dhsf_modify ne change que l'horodatage de la ligne 1 et date_modification")
def cas10():
    p = ecrire("zzq7u.dhsf", masque(surcharge=True))
    code, js, out = modif(p, "add-record", {"fichier": "zzrsdeux.dhoq", "table": "zzdeux",
                                            "alias": "zzdeux"}, "--no-backup")
    t = texte(p)
    assert code == 0 and ' date_modif_base="20110627153907"' in t, out[:300]
    assert "20260101000000" not in t.split("\n")[0] and 'date_modification="01/01/2026"' not in t, t[:200]
    return "date_modif_base intacte ; ligne 1 et date_modification a jour"


# ---------------------------------------------------------------------------
# #764 : adapter un masque a une autre table
# ---------------------------------------------------------------------------

def masque_zoom():
    enr = [' "zzrssrc.dhoq",,zzsrc,zzsrc,1024,1', ' "zzfdd.dhsd",,zzsrc,zzsrc_sel,300,0',
           ' "ddsys.dhsd",,rowinfo,zoomselection,120,0']
    tableau = """ [tableau]
  [presentation]
   position=10,5
   taille=100,400
   id=10
   wstyle="TABLEAU_SAISI"
  [description]
   donnee=rowinfo,rowinfo,zoomselection
  [champ_tableau]
   [presentation]
    position=10,5
    taille=8,40
    id=11
    wstyle="TABLEAU_AFF"
\t options="<do_labelorigin>ID"
   [description]
    donnee=zzsrc,code,zzsrc
   [param_colonne]
    titre="Code"
  [multi_choix_tableau]
   [presentation]
    position=10,50
    taille=8,40
    id=12
    wstyle="TABLEAU_AFF_ETAT"
   [description]
    donnee=zzsrc,etat,zzsrc
   [param_multi]
    choix="zzetat.dmc","ZZETAT"
   [param_colonne]
    titre="Etat"
  [champ_tableau]
   [presentation]
    position=10,95
    taille=8,40
    id=13
    wstyle="TABLEAU_AFF"
   [description]
    donnee=zzsrc,usermo,zzsrc
   [param_colonne]
    titre="Modifie par"
"""
    fiche = """ [obj_texte]
  [presentation]
   position=20,5
   taille=9,45
   id=20
   wstyle="STD"
  [texte]
   texte="Code"
 [champ]
  [presentation]
   position=20,51
   taille=9,80
   id=21
   wstyle="CHAMP_AFF"
  [description]
   donnee=zzsrc,code,zzsrc
 [groupbox]
  [presentation]
   position=40,5
   taille=30,200
   id=22
   wstyle="GROUPBOX"
  [texte]
   texte="Modification"
 [obj_texte]
  [presentation]
   position=55,10
   taille=9,45
   id=23
   wstyle="STD"
  [texte]
   texte="Modifie par"
 [champ]
  [presentation]
   position=55,60
   taille=9,80
   id=24
   wstyle="CHAMP_AFF"
  [description]
   donnee=zzsrc,usermo,zzsrc
 [champ]
  [presentation]
   position=90,51
   taille=9,80
   id=25
   wstyle="CHAMP_SAISI"
  [description]
   donnee=zzsrc,code,zzsrc_sel
"""
    t = masque(pages=3, enregistrements=enr, corps_page1=tableau,
               diva='Public RecordSql "zzrssrc.dhoq" zzsrc zzsrc\nProcedure ZoomDebut\nbeginp\n  zzsrc.code = 1\nendp\n')
    return t.replace(page(2, 2), page(2, 2, fiche))


REMAP = {"instances": [{"source": "zzsrc", "cible": "zzcib", "fichier": "zzrscib.dhoq", "table": "zzcib"},
                       {"source": "zzsrc_sel", "cible": "zzcib_sel", "fichier": "zzfdd.dhsd",
                        "table": "zzcib"}],
         "champs": {"code": "Ref"}}


@cas("#764 -- adapter un masque de zoom : le plan (lecture seule) dit ce qui manque ; l'application "
     "est refusee tant qu'un champ ou une liste de choix n'a pas de decision ; puis tout est reecrit")
def cas11():
    p = ecrire("zz764.dhsf", masque_zoom())
    ecrire("zzfdd.dhsd", "[TABLE]\nVersion=1\nNom=zzcib,Cible,1\nTaille=777,777\n[CHAMPS]\n")
    avant = lire(p)
    code, js, out = modif(p, "remap", REMAP, "--no-backup")
    assert code == 0 and js["mode"] == "plan" and js["pret"] is False and lire(p) == avant, out[:400]
    assert sorted(js["sans_correspondance"]) == ["etat", "usermo"], js["sans_correspondance"]
    assert js["squelette_champs"] == {"etat": None, "usermo": None}, js["squelette_champs"]
    decide = dict(REMAP, champs={"code": "Ref", "etat": "Statut"}, supprimer=["usermo"])
    code, js, out = modif(p, "remap", decide, "--no-backup")
    assert code == 0 and js["pret"] is False and [l["id"] for l in js["listes_de_choix"]] == [12] \
        and "listes de choix" in " ".join(js["manque"]), js.get("manque")
    roles = sorted((s["id"], s["role"]) for s in js["suppressions"])
    assert roles == [(13, "champ"), (22, "cadre"), (23, "libelle"), (24, "champ")], roles
    code, js, out = modif(p, "remap", dict(decide, appliquer=True), "--no-backup")
    assert code == 1 and lire(p) == avant and "plan incomplet" in js["error"], out[:300]
    code, js, out = modif(p, "remap", dict(REMAP, champs={"code": "Ref", "zzinconnu": "Zz"}), "--no-backup")
    assert code == 1 and "sans aucune liaison" in js["error"] and lire(p) == avant, out[:300]
    complet = dict(REMAP, champs={"code": "Ref", "etat": "Statut"}, supprimer=["usermo"],
                   convertir=["etat"], appliquer=True)
    code, js, out = modif(p, "remap", complet, "--no-backup")
    assert code == 0 and js["success"] is True and js["post_validation"]["masque_valide"] is True, out[:600]
    t = texte(p)
    assert "donnee=zzsrc" not in t and t.count("donnee=zzcib,ref,zzcib\n") == 2, t
    assert "donnee=zzcib,ref,zzcib_sel" in t and "donnee=rowinfo,rowinfo,zoomselection" in t, t
    assert ' "zzrscib.dhoq",,zzcib,zzcib,1024,1\n "zzfdd.dhsd",,zzcib,zzcib_sel,777,0\n' in t, t
    assert "[multi_choix_tableau]" not in t and "[param_multi]" not in t \
        and "donnee=zzcib,statut,zzcib" in t and 'wstyle="TABLEAU_AFF_ETAT"' in t, t
    assert "usermo" not in t and "Modifie par" not in t and "Modification" not in t, t
    assert 'texte="Code"' in t and js["code_a_revoir"], js["code_a_revoir"]
    assert "zzsrc.code = 1" in t, "le code est signale, jamais reecrit"
    return "plan, refus incomplet, puis liaisons, declarations, liste convertie, champ, libelle et cadre retires"


@cas("#764 -- une colonne dont une ligne commence par une tabulation garde sa liaison : une liaison "
     "oubliee sur l'ancienne instance est vue (DHSF09) ; le parseur rend les 148 965 du standard")
def cas12():
    t = masque_zoom().replace(' "zzrssrc.dhoq",,zzsrc,zzsrc,1024,1', ' "zzrscib.dhoq",,zzcib,zzcib,1024,1')
    t = t.replace("donnee=zzsrc,etat,zzsrc", "donnee=zzcib,etat,zzcib")
    p = ecrire("zz764t.dhsf", t)
    code, js, out = modif(p, "validate", {})
    oublis = sorted((v["rule"], v["id"]) for v in js["violations"] if v["rule"] == "DHSF09")
    assert (("DHSF09", 11) in oublis), "la colonne a tabulation n'est pas vue : %s" % oublis
    sys.path.insert(0, SCRIPTS)
    from dhsf_parser import parse_dhsf
    tab = parse_dhsf(p)["pages"][0]["elements"][0]
    assert [c["id"] for c in tab["children"]] == [11, 12, 13], [c["id"] for c in tab["children"]]
    assert tab["children"][0]["donnee"]["alias"] == "zzsrc" and tab["donnee"]["alias"] == "zoomselection", tab
    return "colonne 11 rattachee au tableau, liaison oubliee signalee"


def objet(type_, y, x, h, l, ident, corps=""):
    return (" [%s]\n  [presentation]\n   position=%d,%d\n   taille=%d,%d\n   id=%d\n   wstyle=\"STD\"\n%s"
            % (type_, y, x, h, l, ident, corps))


@cas("#764 -- remap : le libelle d'un autre champ reste, un texte d'une autre ligne aussi ; un objet "
     "lie garde dans un objet supprime est signale ; deux entrees sur une meme source ou une meme "
     "cible, ou une cible deja declaree, sont refusees ; les instances non remappees sont dites")
def cas21():
    lie = lambda champ, inst="zzsrc": "  [description]\n   donnee=zzsrc,%s,%s\n" % (champ, inst)
    corps = (objet("obj_texte", 20, 5, 9, 45, 1, '  [texte]\n   texte="Quantite"\n')
             + objet("champ", 20, 51, 9, 80, 2, lie("qte"))
             + objet("champ", 20, 140, 9, 80, 3, lie("unite"))
             + objet("obj_texte", 30, 5, 9, 45, 4, '  [texte]\n   texte="Ancien"\n')
             + objet("champ", 40, 60, 9, 80, 5, lie("ref"))
             + objet("champ", 60, 60, 9, 80, 6, "  [description]\n   donnee=zzautre,code,zzautre_sel\n")
             + (" [tableau]\n  [presentation]\n   position=80,5\n   taille=60,300\n   id=7\n"
                "  [description]\n   donnee=zzsrc,tab,zzsrc\n  [champ_tableau]\n   [presentation]\n"
                "    position=10,5\n    taille=8,40\n    id=8\n   [description]\n    donnee=zzsrc,qte,zzsrc\n"))
    enr = [' "zzrssrc.dhoq",,zzsrc,zzsrc,1024,1', ' "zzfdd.dhsd",,zzautre,zzautre_sel,300,0']
    p = ecrire("zz764b.dhsf", masque(enregistrements=enr, corps_page1=corps))
    avant = lire(p)
    base = {"instances": [{"source": "zzsrc", "cible": "zzcib", "fichier": "zzrscib.dhoq", "table": "zzcib"}],
            "champs": {"qte": "qte", "ref": "ref"}, "supprimer": ["unite", "tab"]}
    code, js, out = modif(p, "remap", base, "--no-backup")
    assert code == 0 and lire(p) == avant, out[:300]
    roles = sorted((s["id"], s["role"]) for s in js["suppressions"])
    assert roles == [(3, "champ"), (7, "champ")], "le libelle Quantite est celui de qte : %s" % roles
    assert any("a l'interieur d'un objet supprime" in m for m in js["manque"]), js["manque"]
    assert js["instances_non_remappees"] == {"zzautre_sel": 1} and js["avertissements"], js
    code, js, out = modif(p, "remap", dict(base, champs={"qte": "qte", "unite": "unite", "tab": "tab"},
                                           supprimer=["ref"]), "--no-backup")
    assert [(s["id"], s["role"]) for s in js["suppressions"]] == [(5, "champ")], js["suppressions"]
    cible = {"source": "zzautre_sel", "cible": "zzcib", "fichier": "zzrscib.dhoq", "table": "zzcib"}
    for instances, motif in (([base["instances"][0], dict(base["instances"][0], cible="zzdeux")], "source zzsrc"),
                             ([base["instances"][0], cible], "cible zzcib"),
                             ([dict(base["instances"][0], cible="zzautre_sel")], "deja declaree")):
        code, js, out = modif(p, "remap", dict(base, instances=instances, appliquer=True), "--no-backup")
        assert code == 1 and lire(p) == avant and motif in js["error"], (motif, out[:300])
    return "libelle d'autrui et texte d'une autre ligne gardes, objet emporte signale, trois refus, zzautre_sel dit"


# ---------------------------------------------------------------------------
# #916 : nommer des objets existants
# ---------------------------------------------------------------------------

@cas("#916 -- set-noms pose `noms=` a la place du standard (apres taille, ou angle), complete par `;`, "
     "ne reecrit rien si le nom y est, refuse un id inconnu ou un separateur")
def cas13():
    angle = objet("obj_texte", 40, 5, 9, 45, 3, '  [texte]\n   texte="Vertical"\n').replace(
        "   taille=9,45\n", "   taille=9,45\n   angle=90\n   cadrage=gauche\n")
    p = ecrire("zz916.dhsf", masque(corps_page1=CHAMP_CODE + angle))
    code, js, out = modif(p, "set-noms", {"page_numero": 1, "ids": [1, 2, 3], "noms": "zzgrp"}, "--no-backup")
    t = texte(p)
    assert code == 0 and t.count('   taille=9,45\n   noms="zzgrp"\n   id=1\n') == 1 \
        and t.count('   taille=9,80\n   noms="zzgrp"\n   id=2\n') == 1 \
        and t.count('   angle=90\n   noms="zzgrp"\n   cadrage=gauche\n') == 1, t[:1100]
    code, js, out = modif(p, "set-noms", {"page_numero": 1, "ids": [2], "noms": "zzautre"}, "--no-backup")
    assert code == 0 and 'noms="zzgrp;zzautre"' in texte(p), out[:300]
    avant = lire(p)
    code, js, out = modif(p, "set-noms", {"page_numero": 1, "ids": [2], "noms": "ZZGRP"}, "--no-backup")
    assert code == 0 and js["fichier_modifie"] is False and lire(p) == avant, out[:300]
    code, js, out = modif(p, "set-noms", {"page_numero": 1, "ids": [2, 99], "noms": "zz"}, "--no-backup")
    assert code == 1 and lire(p) == avant and "99" in js["error"], out[:300]
    code, js, out = modif(p, "set-noms", {"page_numero": 1, "ids": [2], "noms": "a;b"}, "--no-backup")
    assert code == 1 and lire(p) == avant, out[:300]
    return "pose, complete, sans effet en double, deux refus sans ecriture"


@cas("Decision onglets -- set-noms nomme des objets, pas un onglet : la page le dit, l'onglet reste a la main")
def cas14():
    skill = open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read()
    ligne = [l for l in skill.splitlines() if l.startswith("| `set-noms`")]
    assert ligne and "onglet se nomme a la main" in ligne[0], ligne
    return "ligne set-noms : objets ; onglet a la main"


@cas("Decision Public Record -- la page des surcharges n'exige plus de ligne [enregistrements] pour un `Public "
     "Record` du code : seulement pour une instance qu'un objet lie")
def cas15():
    page = open(os.path.join(SKILL, "reference", "dhsf-overwrite-pattern.md"), encoding="utf-8").read()
    assert "obligatoire pour tout `Public Record`" not in page, "l'ancienne regle est encore ecrite"
    assert "`Public Record` utilise sans declaration" not in page, "l'ancien anti-pattern est encore ecrit"
    section = page.split("### `[enregistrements]` : exigee pour un objet lie, pas pour un `Public Record`")
    assert len(section) == 2, "la section reecrite manque"
    corps = section[1].split("\n### ")[0]
    assert "ne pose pas de probleme" in corps and "add-record" in corps and "148 965" in corps, corps[:300]
    assert "Erreur 18" not in corps, "l'Erreur 18 rapportee, non reproduite, est encore ecrite"
    return "regle mesuree ecrite, ancienne retiree"


@cas("Defaut ancien -- la colonne « Regle linter » nomme les doubles du linter : E20 pour DHSF01, E21 "
     "pour DHSF03 (la page disait la colonne vide « et c'est une mesure »)")
def cas16():
    skill = open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read()
    lignes = {l.split("|")[1].strip(): l.split("|")[4].strip() for l in skill.splitlines()
              if re.match(r"^\| DHSF0\d \|", l)}
    assert lignes.get("DHSF01", "").startswith("E20") and lignes.get("DHSF03") == "E21", lignes
    assert sorted(lignes) == ["DHSF0%d" % n for n in range(1, 10)], sorted(lignes)
    lint = open(os.path.join(SKILL, "..", "linting-diva-code", "scripts", "lint_diva.py"),
                encoding="utf-8").read()
    for code, mot in (("E20", "Groupbox sous-dimensionne"), ("E21", "Gap insuffisant")):
        assert re.search(r'"%s":\s*\{[^}]*%s' % (code, mot), lint), "%s n'est plus %s" % (code, mot)
    assert "vide partout" not in skill, "la phrase fausse est encore la"
    return "E20 / DHSF01, E21 / DHSF03, neuf lignes"


# ---------------------------------------------------------------------------
# Defauts anciens corriges
# ---------------------------------------------------------------------------

@cas("Defaut ancien -- la sauvegarde est `<fichier>.devkit.bak` : une copie `.bak` du collaborateur "
     "n'est plus ecrasee")
def cas17():
    p = ecrire("zzbak.dhsf", masque())
    perso = p + ".bak"
    with open(perso, "wb") as f:
        f.write(b"COPIE DU COLLABORATEUR")
    avant = lire(p)
    code, js, out = modif(p, "add-record", {"fichier": "zzrsdeux.dhoq", "table": "zzdeux", "alias": "zzdeux"})
    assert code == 0 and lire(perso) == b"COPIE DU COLLABORATEUR", out[:300]
    assert lire(p + ".devkit.bak") == avant and js["relecture"]["sauvegarde"].endswith(".devkit.bak"), js
    return ".bak intact, .devkit.bak = etat d'avant"


@cas("Defaut ancien -- le texte d'un [commentaires], ecrit en colonne 0, ne ferme plus l'objet qui le "
     "porte (les colonnes qui suivent restent sous leur tableau)")
def cas18():
    t = masque_zoom().replace("   donnee=rowinfo,rowinfo,zoomselection\n",
                              "   donnee=rowinfo,rowinfo,zoomselection\n  [commentaires]\n1\n")
    p = ecrire("zzcom.dhsf", t)
    sys.path.insert(0, SCRIPTS)
    from dhsf_parser import parse_dhsf
    tab = parse_dhsf(p)["pages"][0]["elements"][0]
    assert tab["type"] == "tableau" and [c["id"] for c in tab["children"]] == [11, 12, 13] \
        and tab.get("commentaires") == "1", tab.get("children")
    return "trois colonnes sous le tableau, commentaire lu"


@cas("Defaut ancien -- la part des composants nommes (`noms=`) suit la mesure du standard : groupbox "
     "601 / 10 787, cadre 1 687 / 2 579, image fixe 8 %, image variable 5 / 107")
def cas19():
    ref = os.path.join(SKILL, "reference")
    lire_page = lambda nom: open(os.path.join(ref, nom), encoding="utf-8").read()
    gb, cadre, bv = (lire_page("composant-groupbox.md"), lire_page("composant-cadre.md"),
                     lire_page("composant-bitmap-variable.md"))
    assert "~16%" not in gb and "601 sur 10 787" in gb, "groupbox"
    assert "~58%" not in cadre and "1 687 sur 2 579" in cadre, "cadre"
    assert "(14% avec" not in bv and "5 sur 107" in bv and "(8 % avec" in bv, "bitmap"
    return "trois pages alignees sur la mesure"


@cas("Defaut ancien -- le parseur voit les procedures d'une surcharge, declarees sans `Public` (le "
     "resume en annoncait 0), et rend le NOM d'une fonction, pas son type")
def cas20():
    p = ecrire("zzprocu.dhsf", masque(surcharge=True, diva=DIVA_SPE + "Private Procedure Zz_Neuve\nBeginp\nEndp\n"
                                      "Public Function Int Zz_Calcul\nBeginf\nEndf\n", diva_base=DIVA_STD))
    sys.path.insert(0, SCRIPTS)
    from dhsf_parser import parse_dhsf
    arbre = parse_dhsf(p)
    assert arbre["diva"]["procedures"] == ["Page_Zz_Av", "Zz_Neuve"], arbre["diva"]["procedures"]
    assert arbre["diva"]["functions"] == ["Zz_Calcul"], arbre["diva"]["functions"]
    assert arbre["diva_base"]["procedures"] == ["Page_Zz_Av"], arbre["diva_base"]["procedures"]
    return "[diva] : Page_Zz_Av, Zz_Neuve, fonction Zz_Calcul ; [diva_base] : Page_Zz_Av"


def main():
    global TMP
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    sys.dont_write_bytecode = True
    echecs = []
    for titre, fn in CAS:
        TMP = tempfile.mkdtemp(prefix="edition_")
        try:
            note = fn()
            print("  OK   %s" % titre)
            if note:
                print("         -> %s" % note)
        except AssertionError as e:
            echecs.append(titre)
            print("  ECHEC %s" % titre)
            print("         %s" % str(e)[:600])
        except Exception as e:
            echecs.append(titre)
            print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:300]))
        finally:
            shutil.rmtree(TMP, ignore_errors=True)
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
