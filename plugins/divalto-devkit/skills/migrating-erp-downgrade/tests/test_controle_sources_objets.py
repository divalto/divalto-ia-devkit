#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests du controle de fin de migration -- chaque source a-t-elle son objet ?

L'ancienne verification (chercher les procedures de la surcharge dans l'objet standard,
comparer les dates des objets) a ete retiree avec son script (#966) : le processus de
migration finissait alors sans aucune etape de verification. Le controle qui la remplace
repond a une question plus simple, et mesurable sur le disque : chaque source du
repertoire des sources a-t-elle un objet ? Une source sans objet n'a pas ete compilee --
c'est ainsi que passent a cote les sources qui ne sont declarees nulle part.

Ce que ces cas gardent :

- la **correspondance** mesuree (`.dhsp`->`.dhop`, `.dhsf`->`.dhof`, `.dhsi`->`.dhoi`,
  `.dhsq`->`.dhoq`, `.dhsd`->`.dhod`), objet de meme nom, casse ignoree (cas 1, 7, 8) ;
- l'**exclusion** des copies `_base` des masques, annoncee EN TETE (cas 1, 2), et qui ne
  doit pas taire une copie `_base` qui aurait un objet (cas 2b) ;
- **aucun faux vert** : un repertoire sans source ne rend pas « OK » (cas 4) ;
- **aucune date** : un objet plus ancien, ou plus recent, que sa source ne change rien
  (cas 6) -- c'est une decision, et elle se garde par le comportement ;
- la **page** : l'etape ferme la carte du processus (cas 10), la table de correspondance
  de la page est celle du script (cas 11), et la page dit pourquoi l'ancienne verification
  a ete retiree (cas 12).

Aucun poste Divalto requis : le faux projet est ecrit dans un repertoire temporaire.

Lancer :
    py migrating-erp-downgrade/tests/test_controle_sources_objets.py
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
SKILL = os.path.dirname(HERE)
SCRIPT = os.path.join(SKILL, "scripts", "check_sources_objets.py")
SKILL_MD = os.path.join(SKILL, "SKILL.md")
PAGE = os.path.join(SKILL, "reference", "controle-sources-objets.md")

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(p):
    return io.open(p, encoding="utf-8").read()


def projet(sources, objets, sous_reps=()):
    """Un faux projet : `sources/` et `objets/`, fichiers vides (le contenu n'est pas lu)."""
    base = tempfile.mkdtemp(prefix="srcobj_")
    for rep, noms in (("sources", sources), ("objets", objets)):
        os.makedirs(os.path.join(base, rep))
        for n in noms:
            io.open(os.path.join(base, rep, n), "wb").close()
    for s in sous_reps:
        os.makedirs(os.path.join(base, "sources", s))
    return base


def lancer(base, *extra):
    args = [sys.executable, SCRIPT]
    if not extra:
        args += ["--sources", os.path.join(base, "sources"),
                 "--objets", os.path.join(base, "objets")]
    r = subprocess.run(args + list(extra), capture_output=True)
    sortie = r.stdout.decode("utf-8", "replace")
    try:
        js = json.loads(sortie) if sortie.strip() else None
    except ValueError:
        js = None
    return r.returncode, js, r.stderr.decode("utf-8", "replace"), sortie


# Un projet complet : une source par extension, deux copies _base, une source sans objet.
SOURCES = ["a.dhsp", "b.dhsf", "b_base.dhsf", "c.dhsi", "c_base.dhsi", "d.dhsq",
           "e.dhsd", "f.dhsp", "projet.dhpt", "sous.dhps"]
OBJETS = ["a.dhop", "b.dhof", "c.dhoi", "d.dhoq", "e.dhod"]


@cas("1. La source sans objet est listee, et elle seule")
def cas1():
    base = projet(SOURCES, OBJETS)
    try:
        code, js, err, _ = lancer(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    assert js is not None, "sortie JSON illisible : %s" % err[:200]
    manque = [os.path.basename(s["source"]) for s in js["sans_objet"]]
    assert manque == ["f.dhsp"], "sources sans objet : %s (attendu : f.dhsp seule)" % manque
    assert js["sans_objet"][0]["objet_attendu"] == "f.dhop", js["sans_objet"]
    assert code == 1 and js["ok"] is False and js["verdict"] == "sources sans objet", \
        "exit=%s ok=%s verdict=%s" % (code, js["ok"], js["verdict"])
    assert js["sources_trouvees"] == 8 and js["sources_controlees"] == 6, \
        "trouvees=%s controlees=%s" % (js["sources_trouvees"], js["sources_controlees"])
    return "f.dhsp listee ; 8 sources trouvees, 2 _base ecartees, 6 controlees"


@cas("2. Les copies _base sont ecartees et annoncees EN TETE du rapport")
def cas2():
    base = projet(SOURCES, OBJETS)
    try:
        code, js, err, brut = lancer(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    e = js["ecartees_base"]
    assert sorted(os.path.basename(f) for f in e["fichiers"]) == ["b_base.dhsf", "c_base.dhsi"], e
    assert e["nombre"] == 2 and "jamais compile" in e["raison"], e
    # En tete : avant tout decompte dans le JSON, et en premiere ligne du resume.
    assert brut.index('"ecartees_base"') < brut.index('"sources_trouvees"') \
        < brut.index('"sans_objet"'), "les ecartees ne sont plus annoncees en tete du JSON"
    premiere = err.strip().splitlines()[0]
    assert "_base" in premiere and "2" in premiere, "resume : %s" % premiere
    return "2 copies ecartees, dites en premier (JSON et resume)"


@cas("2b. Une copie _base qui AURAIT un objet n'est pas tue")
def cas2b():
    base = projet(["b.dhsf", "b_base.dhsf"], ["b.dhof", "b_base.dhof"])
    try:
        code, js, err, _ = lancer(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    avec = [os.path.basename(f) for f in js["ecartees_base"]["dont_avec_objet"]]
    assert avec == ["b_base.dhsf"], "la copie _base compilee est tue : %s" % avec
    assert "ATTENTION" in err, "le resume ne le signale pas : %s" % err[:200]
    return "signalee (l'exclusion est une regle mesuree, pas un angle mort)"


@cas("2c. CHAQUE `--sources` est lu, pas seulement le dernier")
def cas2c():
    """L'essai reel passe DEUX `--sources` (les sources du projet, puis les dictionnaires).
    Un controle qui n'en lirait qu'un rendrait `ok: true` en ayant ignore un repertoire
    entier : un faux vert, et le pire des verdicts pour un controle de fin de migration."""
    base = tempfile.mkdtemp(prefix="srcobj2_")
    for rep, noms in (("sources", ["a.dhsp", "manquante.dhsp"]),
                      ("fichiers", ["d.dhsd"]), ("objets", ["a.dhop", "d.dhod"])):
        os.makedirs(os.path.join(base, rep))
        for n in noms:
            io.open(os.path.join(base, rep, n), "wb").close()
    try:
        code, js, err, _ = lancer(base, "--sources", os.path.join(base, "sources"),
                                  "--sources", os.path.join(base, "fichiers"),
                                  "--objets", os.path.join(base, "objets"))
        manque = [os.path.basename(s["source"]) for s in js["sans_objet"]]
        assert manque == ["manquante.dhsp"], "sources sans objet : %s" % manque
        assert code == 1 and js["ok"] is False, "exit=%s ok=%s" % (code, js["ok"])
        assert js["sources_trouvees"] == 3, js["sources_trouvees"]
        # Et dans l'autre ordre : c'est le PREMIER repertoire qui porte le defaut.
        code2, js2, _, _ = lancer(base, "--sources", os.path.join(base, "fichiers"),
                                  "--sources", os.path.join(base, "sources"),
                                  "--objets", os.path.join(base, "objets"))
        assert code2 == 1 and len(js2["sans_objet"]) == 1, \
            "l'ordre des --sources change le verdict : %s" % js2["sans_objet"]
    finally:
        shutil.rmtree(base, ignore_errors=True)
    return "les 2 repertoires comptes (3 sources), defaut vu dans les deux ordres"


@cas("2d. Le suffixe `_base` est reconnu quelle que soit la casse")
def cas2d():
    """Sur un disque Windows, `X_BASE.DHSF` et `x_base.dhsf` sont le meme fichier. Un
    controle sensible a la casse compterait la copie comme une source non compilee."""
    base = projet(["b.dhsf", "B_BASE.DHSF", "c_Base.dhsi"], ["b.dhof"])
    try:
        code, js, err, _ = lancer(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    ecartees = sorted(os.path.basename(f).lower() for f in js["ecartees_base"]["fichiers"])
    assert ecartees == ["b_base.dhsf", "c_base.dhsi"], "ecartees : %s" % ecartees
    assert code == 0 and js["sans_objet"] == [], js["sans_objet"]
    return "2 copies ecartees malgre la casse"


@cas("2e. `--objets` absent : erreur d'usage, pas une trace de pile")
def cas2e():
    base = projet(["a.dhsp"], ["a.dhop"])
    try:
        code, js, err, brut = lancer(base, "--sources", os.path.join(base, "sources"),
                                     "--objets", os.path.join(base, "nulle-part"))
    finally:
        shutil.rmtree(base, ignore_errors=True)
    assert code == 2, "exit=%s" % code
    assert "introuvable" in err and "Traceback" not in err, err[:200]
    return "exit 2, message clair"


@cas("2f. Un include (nom `<xx>tc` / `<xx>pc`, ou en-tete `;>include`) est ecarte, pas declare sans objet")
def cas2f():
    base = projet(["a.dhsp", "gttc000.dhsp", "zzpcoutils.dhsp", "zzinc.dhsp", "f.dhsp"],
                  ["a.dhop"])
    try:
        with io.open(os.path.join(base, "sources", "zzinc.dhsp"), "w", encoding="latin-1",
                     newline="") as fh:
            fh.write(";>include xdiva\r\nPublic Record 'zz.dhsd' ZZ ZZ\r\n")
        code, js, err, _ = lancer(base)
        os.remove(os.path.join(base, "sources", "f.dhsp"))
        code2, js2, err2, _ = lancer(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    inc = js["ecartes_includes"]
    vus = {os.path.basename(i["source"]): i["reconnu_par"] for i in inc["fichiers"]}
    assert vus == {"gttc000.dhsp": "nom", "zzpcoutils.dhsp": "nom", "zzinc.dhsp": "en-tete"}, vus
    manque = [os.path.basename(s["source"]) for s in js["sans_objet"]]
    assert manque == ["f.dhsp"], "une source ordinaire sans objet reste signalee : %s" % manque
    assert js["sources_controlees"] == 2 and code == 1, (js["sources_controlees"], code)
    assert "include" in err.lower(), "le resume ne dit pas les includes ecartes : %s" % err[:200]
    assert code2 == 0 and js2["ok"] is True, "sans f.dhsp, les includes ne font pas echouer"
    page = lire(PAGE)
    assert "`<xx>pc...` ou `<xx>tc...`" in page and "`;>include`" in page, \
        "la page ne dit pas comment un include est reconnu"
    return "2 par le nom, 1 par l'en-tete ; f.dhsp seule signalee"


@cas("3. Chaque source a son objet : exit 0")
def cas3():
    base = projet([s for s in SOURCES if s != "f.dhsp"], OBJETS)
    try:
        code, js, err, _ = lancer(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    assert code == 0 and js["ok"] is True and js["sans_objet"] == [], \
        "exit=%s ok=%s sans_objet=%s" % (code, js["ok"], js["sans_objet"])
    return "ok, 0 sans objet"


@cas("4. Aucun faux vert : un repertoire sans source ne rend pas OK")
def cas4():
    base = projet(["projet.dhpt", "notes.txt"], OBJETS)
    try:
        code, js, err, _ = lancer(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    assert code == 1 and js["ok"] is False and js["verdict"] == "rien a controler", \
        "exit=%s ok=%s verdict=%s" % (code, js["ok"], js["verdict"])
    assert "RIEN N'A ETE CONTROLE" in err, err[:200]
    return "rien a controler, exit 1"


@cas("5. Un repertoire absent est une erreur d'usage (exit 2)")
def cas5():
    base = projet(["a.dhsp"], ["a.dhop"])
    try:
        code, js, err, _ = lancer(base, "--sources", os.path.join(base, "nulle-part"),
                                  "--objets", os.path.join(base, "objets"))
    finally:
        shutil.rmtree(base, ignore_errors=True)
    assert code == 2 and "introuvable" in err, "exit=%s err=%s" % (code, err[:160])
    return "exit 2"


@cas("6. Aucune date n'est comparee : objet plus ancien ou plus recent, meme verdict")
def cas6():
    base = projet(["a.dhsp", "b.dhsf"], ["a.dhop", "b.dhof"])
    try:
        src, obj = os.path.join(base, "sources"), os.path.join(base, "objets")
        os.utime(os.path.join(obj, "a.dhop"), (1_000_000_000, 1_000_000_000))  # 2001
        os.utime(os.path.join(src, "a.dhsp"), (1_900_000_000, 1_900_000_000))  # 2030
        os.utime(os.path.join(src, "b.dhsf"), (1_000_000_000, 1_000_000_000))
        os.utime(os.path.join(obj, "b.dhof"), (1_900_000_000, 1_900_000_000))
        code, js, err, _ = lancer(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    assert code == 0 and js["ok"] is True, \
        "le verdict depend des dates (exit=%s sans_objet=%s)" % (code, js["sans_objet"])
    assert any("date" in n for n in js["ne_verifie_pas"]), \
        "la sortie ne dit plus qu'aucune date n'est comparee"
    return "verdict identique, et la sortie le dit"


@cas("7. L'objet doit porter l'extension de SA correspondance")
def cas7():
    # Un .dhsp dont le seul objet homonyme est un .dhof n'a pas son objet.
    base = projet(["a.dhsp", "b.dhsq"], ["a.dhof", "b.dhop"])
    try:
        code, js, err, _ = lancer(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    manque = sorted(s["objet_attendu"] for s in js["sans_objet"])
    assert manque == ["a.dhop", "b.dhoq"], "correspondance non respectee : %s" % manque
    return "a.dhsp sans a.dhop, b.dhsq sans b.dhoq"


@cas("8. La casse est ignoree (disque Windows)")
def cas8():
    base = projet(["GtEz000.DHSP", "gtez001.dhsf"], ["gtez000.dhop", "GTEZ001.DHOF"])
    try:
        code, js, err, _ = lancer(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    assert code == 0 and js["sans_objet"] == [], js["sans_objet"]
    return "noms et extensions compares sans casse"


@cas("9. Ce qui n'est pas controle est dit : sous-repertoires, autres extensions")
def cas9():
    base = projet(["a.dhsp", "projet.dhpt"], ["a.dhop"], sous_reps=("archives",))
    try:
        code, js, err, _ = lancer(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    nc = js["non_controle"]
    assert [os.path.basename(s) for s in nc["sous_repertoires"]] == ["archives"], nc
    assert nc["autres_fichiers"] == {".dhpt": 1}, nc
    assert "archives" in err, "le resume tait le sous-repertoire non parcouru"
    return "1 sous-repertoire et 1 .dhpt, dits"


@cas("10. Le controle est la DERNIERE etape de la carte du processus")
def cas10():
    t = lire(SKILL_MD)
    m = re.search(r"(?ms)^## Carte du processus de migration\s*$.*?```(.*?)```", t)
    assert m, "carte du processus introuvable dans SKILL.md"
    etapes = re.findall(r"(?m)^\s*(\d+)\.\s+(.*)$", m.group(1))
    assert etapes, "aucune etape numerotee dans la carte"
    derniere = etapes[-1][1]
    # Le NOM du script, pas le mot « objet » : l'etape 1 l'emploie deja (« diff / objet /
    # couplage »), une ancre sur le mot serait satisfaite ailleurs.
    assert "check_sources_objets.py" in derniere, \
        "la derniere etape n'est pas le controle sources / objets : %s" % derniere
    fin = m.group(1).strip().splitlines()[-1]
    assert "Pack migre" in fin, "la carte ne se termine plus par le pack migre : %s" % fin
    return "etape %s : %s" % (etapes[-1][0], derniere.strip()[:70])


@cas("11. La table de correspondance de la page est celle du script")
def cas11():
    import importlib.util
    spec = importlib.util.spec_from_file_location("cso", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    page = lire(PAGE)
    lignes = re.findall(r"(?m)^\|\s*`(\.dhs[a-z])`\s*\|\s*`(\.dho[a-z])`\s*\|", page)
    assert dict(lignes) == mod.CORRESPONDANCE, \
        "la page et le script ne disent pas la meme correspondance : page=%s script=%s" % (
            dict(lignes), mod.CORRESPONDANCE)
    return "%d lignes, identiques au script" % len(lignes)


@cas("12. La page dit pourquoi l'ancienne verification a ete retiree")
def cas12():
    page = lire(PAGE).replace(chr(96), "")
    m = re.search(r"(?ms)^## Pourquoi l'ancienne verification a ete retiree\s*$(.*?)(?=^## |\Z)",
                  page)
    assert m, "la section qui explique le retrait a disparu"
    corps = " ".join(m.group(1).lower().split())   # une phrase peut etre coupee en fin de ligne
    for requis in ("symbole", "procedures", "date", "#966", "en memoire", "n'est pas repris",
                   "--base-dir"):
        assert requis in corps, "la section ne dit plus « %s »" % requis
    return "les deux signaux retires, et pourquoi"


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
    print()
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        for t in echecs:
            print("  - %s" % t)
        sys.exit(1)
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))


if __name__ == "__main__":
    main()
