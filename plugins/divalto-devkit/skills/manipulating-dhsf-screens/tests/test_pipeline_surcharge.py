#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le pipeline de surcharge d'un masque, joue tel qu'un partenaire le joue.

RETEX #781. `surcharge_mask.py` puis une action de `dhsf_modify.py` sur le masque produit :
l'id alloue retombait dans la plage du standard et `dernier_id` y etait ramene. Le plancher
d'allocation existait deja, et son test passait -- il fabriquait son masque par substitution,
ce que le pipeline ne fait jamais. La cause etait en amont : `surcharge_mask.py` ecrivait ses
proprietes `[masque]` en colonne 0, et le parser, qui exigeait une indentation, lisait la
section VIDE (`dernier_id=0`, `type_masque=0`).

Chaque cas ci-dessous part donc de la sortie reelle de `surcharge_mask.py`.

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

# Les proprietes que surcharge_mask.py pose ou remplace dans [masque].
PROPRIETES_SURCHARGE = ("surcharge", "date_modif_base", "niveau_surcharge", "dernier_id",
                        "dernier_id_page")

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def executer(script, *args):
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, script)] + list(args),
                       capture_output=True)
    return r.returncode, json.loads(r.stdout.decode("utf-8", "replace") or "null")


def surcharger(dossier):
    """Joue surcharge_mask.py sur le template zoom livre ; rend le chemin du masque user."""
    std = os.path.join(dossier, "gtezmonzoom.dhsf")
    shutil.copy(TEMPLATE_ZOOM, std)
    sortie = os.path.join(dossier, "spe")
    os.makedirs(sortie)
    code, js = executer("surcharge_mask.py", "--standard", std, "--output-dir", sortie)
    assert code == 0 and js and js.get("success"), "surcharge_mask a echoue : %s" % js
    return js["user_mask"]


def lignes_masque(chemin):
    """Les lignes de propriete de [masque] (commentaires et lignes vides exclus)."""
    out, dedans = [], False
    for l in io.open(chemin, encoding="iso-8859-1", newline="").read().split("\r\n"):
        s = l.strip()
        if s.lower() == "[masque]":
            dedans = True
            continue
        if dedans and s.startswith("["):
            break
        if dedans and s and not s.startswith(";"):
            out.append(l)
    return out


def dans_un_dossier(fn):
    def enveloppe():
        d = tempfile.mkdtemp(prefix="dhsf_pipe_")
        try:
            return fn(d)
        finally:
            shutil.rmtree(d, ignore_errors=True)
    enveloppe.__name__ = fn.__name__
    return enveloppe


def page_avec(user, type_element):
    for p in executer("dhsf_parser.py", "--path", user, "--summary")[1]["pages"]:
        if p.get("element_types", {}).get(type_element):
            return p["numero"]
    raise AssertionError("aucune page a %s dans le template" % type_element)


def metriques(user):
    return executer("dhsf_parser.py", "--path", user, "--summary")[1]["metrics"]


# --------------------------------------------------------------------------

@cas("1. La section [masque] d'une surcharge produite par surcharge_mask est lue entiere")
@dans_un_dossier
def cas1(d):
    user = surcharger(d)
    m = executer("dhsf_parser.py", "--path", user)[1]["masque"]
    attendu = {"dernier_id": 1000000, "dernier_id_page": 100000, "is_zoom": True,
               "surcharge": "oui", "date_modif_base": "20260412000000", "niveau_surcharge": 1,
               "libelle": "Zoom sur MonEntite"}
    ecarts = {k: (m.get(k), v) for k, v in attendu.items() if m.get(k) != v}
    assert not ecarts, "lu / attendu : %s" % ecarts
    return "dernier_id=%s, dernier_id_page=%s, zoom conserve" % (
        m["dernier_id"], m["dernier_id_page"])


@cas("2. Aucune propriete de [masque] en colonne 0 : l'indentation est celle du bloc")
@dans_un_dossier
def cas2(d):
    user = surcharger(d)
    ind_std = {l[:len(l) - len(l.lstrip())] for l in lignes_masque(TEMPLATE_ZOOM)}
    assert ind_std == {" "}, "le template doit rester indente d'une espace : %r" % ind_std
    lignes = lignes_masque(user)
    cles = {re.match(r"\s*(\w+)", l).group(1) for l in lignes}
    assert set(PROPRIETES_SURCHARGE) <= cles, "proprietes absentes : %s" % (
        set(PROPRIETES_SURCHARGE) - cles)
    hors_bloc = [l for l in lignes if l[:len(l) - len(l.lstrip())] not in ind_std]
    assert not hors_bloc, "lignes hors de l'indentation du bloc : %s" % hors_bloc
    return "%d proprietes, toutes indentees comme le standard" % len(lignes)


@cas("3. add-column apres surcharge_mask : id au-dessus de 1000000, dernier_id suit")
@dans_un_dossier
def cas3(d):
    user = surcharger(d)
    code, res = executer("dhsf_modify.py", "--path", user, "--action", "add-column",
                         "--params", json.dumps({"page_numero": page_avec(user, "tableau"),
                                                 "titre": "T", "vue": "ART", "champ": "Ref",
                                                 "alias": "ART"}), "--no-backup")
    assert code == 0 and res.get("success"), "add-column a echoue : %s" % res
    assert res["id_allocated"] == 1000001, (
        "id alloue %s : la numerotation de surcharge est perdue" % res["id_allocated"])
    assert metriques(user)["dernier_id"] == 1000001, "dernier_id n'a pas suivi l'allocation"
    assert "avertissements" not in res, "une surcharge saine ne doit rien signaler : %s" % res
    return "id 1000001, dernier_id 1000001"


@cas("4. add-field apres surcharge_mask : les deux id au-dessus de 1000000")
@dans_un_dossier
def cas4(d):
    user = surcharger(d)
    code, res = executer("dhsf_modify.py", "--path", user, "--action", "add-field",
                         "--params", json.dumps({"page_numero": page_avec(user, "champ"),
                                                 "label": "L", "vue": "ART", "champ": "Ref",
                                                 "alias": "ART"}), "--no-backup")
    assert code == 0 and res.get("success"), "add-field a echoue : %s" % res
    assert res["ids_allocated"] == [1000001, 1000002], "ids alloues %s" % res["ids_allocated"]
    assert metriques(user)["dernier_id"] == 1000002, "dernier_id n'a pas suivi l'allocation"
    return "ids 1000001-1000002"


@cas("5. add-groupbox apres surcharge_mask : id au-dessus de 1000000")
@dans_un_dossier
def cas5(d):
    user = surcharger(d)
    page = page_avec(user, "champ")
    arbre = executer("dhsf_parser.py", "--path", user)[1]
    champs = [e["id"] for p in arbre["pages"] if p["numero"] == page
              for e in p["elements"] if e.get("type") == "champ"]
    code, res = executer("dhsf_modify.py", "--path", user, "--action", "add-groupbox",
                         "--params", json.dumps({"page_numero": page, "texte": "G",
                                                 "champs": champs[:1]}), "--no-backup")
    assert code == 0 and res.get("success"), "add-groupbox a echoue : %s" % res
    assert res["id_allocated"] == 1000001, "id alloue %s" % res["id_allocated"]
    assert metriques(user)["dernier_id"] == 1000001, "dernier_id n'a pas suivi l'allocation"
    return "id 1000001"


@cas("6. add-page apres surcharge_mask : ident_unique au-dessus de 100000, le compteur suit")
@dans_un_dossier
def cas6(d):
    user = surcharger(d)
    numero = max(p["numero"] for p in executer(
        "dhsf_parser.py", "--path", user, "--summary")[1]["pages"]) + 1
    # Sans la reserve de pages vides (teste a part) : ce cas porte sur l'ident_unique.
    code, res = executer("dhsf_modify.py", "--path", user, "--action", "add-page",
                         "--params", json.dumps({"numero": numero, "libelle": "P",
                                                 "onglet_nom": "X", "onglet_libelle": "X",
                                                 "sans_reserve": True}),
                         "--no-backup")
    assert code == 0 and res.get("success"), "add-page a echoue : %s" % res
    assert res["ident_unique"] == 100001, (
        "ident_unique %s : la page ajoutee en surcharge prend un numero du standard"
        % res["ident_unique"])
    assert metriques(user)["dernier_id_page"] == 100001, "dernier_id_page n'a pas suivi"
    return "ident_unique 100001"


@cas("7. Une surcharge ecrite en colonne 0 par les versions precedentes est lue entiere")
@dans_un_dossier
def cas7(d):
    user = surcharger(d)
    # La forme que surcharge_mask.py produisait : les cinq proprietes qu'il pose ou remplace en
    # colonne 0, les autres a leur indentation d'origine. Des masques de cette forme existent
    # deja chez les partenaires.
    brut = io.open(user, encoding="iso-8859-1", newline="").read()
    motif = re.compile(r"(?m)^[ \t]+((?:%s)\s*=)" % "|".join(PROPRIETES_SURCHARGE))
    ancien, n = motif.subn(r"\1", brut)
    assert n == len(PROPRIETES_SURCHARGE), "forme ancienne mal preparee (%d lignes)" % n
    io.open(user, "w", encoding="iso-8859-1", newline="").write(ancien)

    m = metriques(user)
    assert (m["dernier_id"], m["dernier_id_page"], m["is_zoom"]) == (1000000, 100000, True), (
        "section lue : dernier_id=%s dernier_id_page=%s is_zoom=%s"
        % (m["dernier_id"], m["dernier_id_page"], m["is_zoom"]))
    code, res = executer("dhsf_modify.py", "--path", user, "--action", "add-column",
                         "--params", json.dumps({"page_numero": page_avec(user, "tableau"),
                                                 "titre": "T", "vue": "ART", "champ": "Ref",
                                                 "alias": "ART"}), "--no-backup")
    assert res.get("id_allocated") == 1000001, "id alloue %s" % res.get("id_allocated")
    return "forme ancienne lue, id 1000001"


@cas("8. add-page sur un masque standard : l'ident_unique passe au-dessus du compteur")
@dans_un_dossier
def cas8(d):
    # Standard dont une page a ete supprimee : dernier_id_page depasse le plus grand
    # ident_unique present. Allouer sur le seul max present redonnerait un numero deja servi.
    cible = os.path.join(d, "gtezmonzoom.dhsf")
    brut = io.open(TEMPLATE_ZOOM, encoding="iso-8859-1", newline="").read()
    mute, n = re.subn(r"(?m)^(\s*dernier_id_page\s*=\s*)\d+", r"\g<1>40", brut)
    assert n == 1, "masque de test mal prepare"
    io.open(cible, "w", encoding="iso-8859-1", newline="").write(mute)
    arbre = executer("dhsf_parser.py", "--path", cible)[1]
    max_ident = max(p.get("ident_unique", 0) for p in arbre["pages"])
    assert max_ident < 40, "le cas n'a de sens que si le compteur depasse : %s" % max_ident
    # Sans numero : la page qui suit la derniere (un numero troue serait refuse).
    code, res = executer("dhsf_modify.py", "--path", cible, "--action", "add-page",
                         "--params", json.dumps({"libelle": "P",
                                                 "onglet_nom": "X", "onglet_libelle": "X"}),
                         "--no-backup")
    assert res.get("ident_unique") == 41, "ident_unique %s" % res.get("ident_unique")
    assert metriques(cible)["dernier_id_page"] == 41, "dernier_id_page n'a pas suivi"
    assert "avertissements" not in res, "un masque standard ne doit rien signaler : %s" % res
    return "plus grand present %d, compteur 40 -> 41" % max_ident


@cas("9. L'exemple de la page a la forme que produit surcharge_mask")
@dans_un_dossier
def cas9(d):
    texte = io.open(PAGE_SURCH, encoding="utf-8").read()
    m = re.search(r"\*\*Exemple final\*\* de bloc `\[masque\]` apres surcharge :\s*```ini\n"
                  r"(.*?)```", texte, re.S)
    assert m, "l'exemple de bloc [masque] apres surcharge a disparu de la page"
    exemple = [l for l in m.group(1).splitlines()[1:] if l.strip() and l.strip() != "..."]
    produites = {re.match(r"\s*(\w+)", l).group(1)
                 for l in lignes_masque(surcharger(d))}
    cles = [re.match(r"\s*(\w+)", l).group(1) for l in exemple]
    inventees = [c for c in cles if c not in produites]
    assert not inventees, "cles que surcharge_mask ne produit pas : %s" % inventees
    en_col0 = [l for l in exemple if not l.startswith(" ")]
    assert not en_col0, "l'exemple montre des proprietes en colonne 0 : %s" % en_col0
    return "%d proprietes, indentees, toutes produites" % len(exemple)


def abimer(user, cle, valeur):
    """Ramene un compteur de la surcharge sous sa plage -- l'etat qu'a laisse l'ancien defaut."""
    brut = io.open(user, encoding="iso-8859-1", newline="").read()
    mute, n = re.subn(r"(?m)^(\s*%s\s*=\s*)\d+" % cle, r"\g<1>%d" % valeur, brut)
    assert n == 1, "compteur %s introuvable" % cle
    io.open(user, "w", encoding="iso-8859-1", newline="").write(mute)


@cas("10. Surcharge abimee (dernier_id sous la plage) : l'id repart au-dessus, et c'est dit")
@dans_un_dossier
def cas10(d):
    user = surcharger(d)
    abimer(user, "dernier_id", 27)
    code, res = executer("dhsf_modify.py", "--path", user, "--action", "add-column",
                         "--params", json.dumps({"page_numero": page_avec(user, "tableau"),
                                                 "titre": "T", "vue": "ART", "champ": "Ref",
                                                 "alias": "ART"}), "--no-backup")
    assert code == 0 and res.get("success"), "add-column a echoue : %s" % res
    assert res["id_allocated"] == 1000001, (
        "id alloue %s : le compteur abime a ete suivi dans la plage du standard"
        % res["id_allocated"])
    avert = " ".join(res.get("avertissements", []))
    assert "dernier_id=27" in avert and "renumeroter a la main" in avert, (
        "la perte de numerotation n'est pas signalee : %s" % res)
    return "id 1000001, avertissement rendu"


@cas("11. Surcharge abimee (dernier_id_page sous la plage) : la page repart au-dessus, et c'est dit")
@dans_un_dossier
def cas11(d):
    user = surcharger(d)
    abimer(user, "dernier_id_page", 13)
    numero = max(p["numero"] for p in executer(
        "dhsf_parser.py", "--path", user, "--summary")[1]["pages"]) + 1
    code, res = executer("dhsf_modify.py", "--path", user, "--action", "add-page",
                         "--params", json.dumps({"numero": numero, "libelle": "P",
                                                 "onglet_nom": "X", "onglet_libelle": "X",
                                                 "sans_reserve": True}),
                         "--no-backup")
    assert code == 0 and res.get("success"), "add-page a echoue : %s" % res
    assert res["ident_unique"] == 100001, "ident_unique %s" % res["ident_unique"]
    avert = " ".join(res.get("avertissements", []))
    assert "dernier_id_page=13" in avert, "la perte de numerotation n'est pas signalee : %s" % res
    return "ident_unique 100001, avertissement rendu"


@cas("12. Masque standard : pas de plage de surcharge, l'id suit le compteur du fichier")
@dans_un_dossier
def cas12(d):
    cible = os.path.join(d, "gtezmonzoom.dhsf")
    shutil.copy(TEMPLATE_ZOOM, cible)
    assert metriques(cible)["dernier_id"] == 30, "le template a change : revoir ce cas"
    code, res = executer("dhsf_modify.py", "--path", cible, "--action", "add-column",
                         "--params", json.dumps({"page_numero": page_avec(cible, "tableau"),
                                                 "titre": "T", "vue": "ART", "champ": "Ref",
                                                 "alias": "ART"}), "--no-backup")
    assert res.get("id_allocated") == 31, (
        "id alloue %s : la plage de surcharge ne vaut que si le masque declare surcharge=oui"
        % res.get("id_allocated"))
    assert "avertissements" not in res, "un masque standard ne doit rien signaler : %s" % res
    return "id 31"


def resurcharger(standard, sortie, *options):
    """Joue surcharge_mask.py vers un repertoire de sortie neuf ; rend (code, stderr, fichiers)."""
    os.makedirs(sortie)
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "surcharge_mask.py"), "--standard",
                        standard, "--output-dir", sortie] + list(options), capture_output=True)
    return r.returncode, r.stderr.decode("utf-8", "replace"), sorted(os.listdir(sortie))


@cas("13. Une surcharge redonnee a surcharge_mask (niveau 2 comme niveau 1) : refusee, rien d'ecrit")
@dans_un_dossier
def cas13(d):
    # Le rejeu du constat : une surcharge deja etendue (dernier_id 1000002) en entree. Le script
    # sortait en 0 avec deux [diva_base] et dernier_id ramene a 1000000.
    user = surcharger(d)
    abimer(user, "dernier_id", 1000002)
    for i, options in enumerate((["--niveau", "2"], [])):
        code, err, fichiers = resurcharger(user, os.path.join(d, "spe%d" % (i + 2)), *options)
        assert code == 1, "options %s : code %s, la surcharge n'est pas refusee" % (options, code)
        assert fichiers == [], "options %s : refus apres ecriture : %s" % (options, fichiers)
        attendu = "--niveau 2 refuse" if options else "deja une surcharge"
        assert attendu in err and "rien n'est ecrit" in err, (
            "options %s : refus muet : %r" % (options, err[:300]))
    return "exit 1, sortie vide, le refus dit pourquoi"


@cas("14. --niveau 2 sur un masque standard : refuse, rien d'ecrit")
@dans_un_dossier
def cas14(d):
    std = os.path.join(d, "gtezmonzoom.dhsf")
    shutil.copy(TEMPLATE_ZOOM, std)
    code, err, fichiers = resurcharger(std, os.path.join(d, "spe"), "--niveau", "2")
    assert code == 1 and fichiers == [], "code %s, fichiers %s" % (code, fichiers)
    assert "--niveau 2 refuse" in err, "refus muet : %r" % err[:300]
    return "exit 1, sortie vide"


@cas("15. Une surcharge sans ses cles de [masque] reste reconnue a son [diva_base] non vide")
@dans_un_dossier
def cas15(d):
    user = surcharger(d)
    brut = io.open(user, encoding="iso-8859-1", newline="").read()
    sans, n = re.subn(r"(?m)^[ \t]*(?:surcharge|date_modif_base|niveau_surcharge)\s*=.*\r\n", "",
                      brut)
    assert n == 3, "surcharge mal preparee (%d cles retirees)" % n
    io.open(user, "w", encoding="iso-8859-1", newline="").write(sans)
    code, err, fichiers = resurcharger(user, os.path.join(d, "spe2"))
    assert code == 1 and fichiers == [], "code %s, fichiers %s" % (code, fichiers)
    assert "[diva_base] non vide" in err, "le signe n'est pas nomme : %r" % err[:300]
    return "refusee par son [diva_base]"


@cas("16. Un masque sans section [masque] : refuse, et rien n'est ecrit -- pas meme le compagnon")
@dans_un_dossier
def cas16(d):
    std = os.path.join(d, "gtezmonzoom.dhsf")
    brut = io.open(TEMPLATE_ZOOM, encoding="iso-8859-1", newline="").read()
    sans, n = re.subn(r"(?m)^\[masque\]\r\n", "", brut)
    assert n == 1, "masque de test mal prepare (%d en-tetes [masque])" % n
    io.open(std, "w", encoding="iso-8859-1", newline="").write(sans)
    code, err, fichiers = resurcharger(std, os.path.join(d, "spe"))
    assert code == 1 and "Section [masque] introuvable" in err, "code %s : %r" % (code, err[:300])
    assert fichiers == [], "refus apres ecriture : %s" % fichiers
    return "exit 1, sortie vide"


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
