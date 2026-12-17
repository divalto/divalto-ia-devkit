#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""`cheminbases` et le repertoire des objets standard du profil, confrontes a l'implicite.

Hors poste : chaque cas fabrique un workspace (`.dhpt` de surcharge en ISO-8859-1 + CRLF, un
implicite, des repertoires de pack) dans un dossier temporaire ; l'audit tourne en memoire avec
une racine Divalto fabriquee -- aucun alias du poste reel n'est resolu.

Ce que la suite refuse de laisser revenir :
  * #886 -- `cheminbases` n'etait jamais confronte a l'implicite : une surcharge construite sur un
    autre pack que celui du search path ne sortait rien ;
  * regle -- le repertoire standard du projet (`cheminbases`, `repobjet`) doit
    pointer le correctif le plus recent (hot fix, service pack, places avant le pack dans
    l'implicite) ; le partenaire nomme ses repertoires comme il veut, donc le nom ne fait qu'une
    PRESOMPTION a faire confirmer -- jamais une erreur sur le seul nom ;
  * decision -- la casse d'un chemin ne compte pas (chemins Harmony insensibles a la casse) ;
  * un AddOn n'est pas compare au standard.

Lancer : py understanding-integrator-workspace/tests/test_cheminbases.py
"""
import importlib
import io
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
sys.path.insert(0, SCRIPTS)

RESULTATS = []


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition), detail))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom,
                           ("  -- " + detail) if detail and not condition else ""))


def ecrire(chemin, texte):
    Path(chemin).parent.mkdir(parents=True, exist_ok=True)
    Path(chemin).write_bytes(texte.replace("\r\n", "\n").replace("\n", "\r\n").encode("iso-8859-1"))


def dhpt(cheminbases, repobjet="/objets/zzpk_sp1"):
    return ('xwin-s-projet 2.0\n[general]\nnom="p"\ncheminbases="%s"\n[profildefaut]\n'
            '[profil]\nnom="debug"\nrepobjet="%s"\nrepobjetsurcharge="/specifs/ws/objets"\n'
            '[sousprojets]\n' % (cheminbases, repobjet))


def workspace(tmp, dhpts, lignes, packs_disque=()):
    """zzracine/<ws>/projets/*.dhpt ; packs sous zzracine/sources/ ; cheminbases relatif au .dhpt."""
    racine_zz = tmp / "zzracine"
    for p in packs_disque:
        (racine_zz / "sources" / p).mkdir(parents=True, exist_ok=True)
    ws = racine_zz / "specifs" / "ws"
    for nom, texte in dhpts.items():
        ecrire(ws / "projets" / nom, texte)
    impl = ws / "implicite.txt"
    ecrire(impl, "\n".join(lignes) + "\n")
    root = tmp / "Divalto"
    (root / "sys").mkdir(parents=True, exist_ok=True)
    return ws, impl, {"diva_root": str(root), "fconfig_dhfd": None, "source": "poste fabrique"}


def audit(ws, impl, info):
    sys.modules.pop("check_workspace_coherence", None)
    mod = importlib.import_module("check_workspace_coherence")
    mod.discover_diva_root = lambda: info
    vrai, tampon = sys.stdout, io.StringIO()
    sys.argv = ["check_workspace_coherence.py", "--workspace", str(ws), "--implicit", str(impl),
                "--confirmed-by-user"]
    sys.stdout = tampon
    try:
        mod.main()
    except SystemExit:
        pass
    finally:
        sys.stdout = vrai
    return json.loads(tampon.getvalue())


def regle(js, nom):
    return [f for f in js.get("findings") or [] if f.get("rule") == nom]


CB = "/../../../sources/%s"  # depuis zzracine/specifs/ws/projets -> zzracine/sources/<pack>
tmps = []
try:
    # #886 -- la situation du partenaire : le correctif est declare avant le pack dans
    # l'implicite, cheminbases pointe le pack.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_cb_")); tmps.append(tmp)
    js = audit(*workspace(tmp, {"achatu.dhpt": dhpt(CB % "zzpk_sp1")},
                          ["/sources/zzpk_sp1_f2/", "/sources/zzpk_sp1/"],
                          packs_disque=("zzpk_sp1", "zzpk_sp1_f2")))
    pr = [f for f in regle(js, "correctif-plus-recent-presume") if f.get("champ") == "cheminbases"]
    cas("#886 : un correctif plus recent est presume pour cheminbases",
        len(pr) == 1 and pr[0]["candidats"][0]["nom"] == "zzpk_sp1_f2", "%r" % pr)
    cas("decision : presomption seulement -- un avertissement, jamais une erreur sur le nom",
        pr and pr[0]["severity"] == "warning" and "confirmer" in pr[0]["message"], "%r" % pr)
    cas("decision : le constat donne la date du repertoire vu sur le disque",
        pr and pr[0]["candidats"][0].get("date"), "%r" % pr)
    cas("#886 : pack declare dans l'implicite -> pas d'erreur cheminbases-implicite",
        not regle(js, "cheminbases-implicite"), "%r" % regle(js, "cheminbases-implicite"))

    # #886 -- cheminbases pointe un pack que l'implicite ne declare pas.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_cb_")); tmps.append(tmp)
    js = audit(*workspace(tmp, {"achatu.dhpt": dhpt(CB % "zzpk_sp1")}, ["/sources/zzpk_sp9/"]))
    err = regle(js, "cheminbases-implicite")
    cas("#886 : cheminbases hors de l'implicite -> erreur, qui nomme le pack et l'implicite",
        len(err) == 1 and err[0]["severity"] == "error" and "zzpk_sp1" in err[0]["message"]
        and "zzpk_sp9" in err[0]["message"], "%r" % err)

    # Le meme cheminbases hors implicite dans trois .dhpt : une erreur, qui les liste.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_cb_")); tmps.append(tmp)
    dh = dhpt(CB % "zzpk_sp1")
    js = audit(*workspace(tmp, {"achatu.dhpt": dh, "venteu.dhpt": dh, "stocku.dhpt": dh},
                          ["/sources/zzpk_sp9/"]))
    err = regle(js, "cheminbases-implicite")
    cas("une erreur cheminbases-implicite par valeur, qui liste les .dhpt (pas une par .dhpt)",
        len(err) == 1 and sorted(err[0].get("dhpts") or []) == ["achatu.dhpt", "stocku.dhpt", "venteu.dhpt"],
        "%r" % err)

    # Decision : un correctif present sur le disque, absent de l'implicite, est presente aussi.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_cb_")); tmps.append(tmp)
    js = audit(*workspace(tmp, {"achatu.dhpt": dhpt(CB % "zzpk_sp1")}, ["/sources/zzpk_sp1/"],
                          packs_disque=("zzpk_sp1", "zzpk_sp1_f2")))
    pr = regle(js, "correctif-plus-recent-presume")
    cas("decision : un correctif vu seulement sur le disque est presente (vu_dans = disque)",
        len(pr) == 1 and pr[0]["candidats"][0]["nom"] == "zzpk_sp1_f2"
        and pr[0]["candidats"][0]["vu_dans"] == "disque", "%r" % pr)

    # Borne de la presomption : un numero final EGAL ne fait pas un correctif plus recent.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_cb_")); tmps.append(tmp)
    js = audit(*workspace(tmp, {"achatu.dhpt": dhpt(CB % "zzpk_sp1", "/objets/zzpk_sp1")},
                          ["/sources/zzpk_sp1/"], packs_disque=("zzpk_sp1", "zzpk_hf1")))
    cas("borne : un voisin au meme numero final n'est pas presume plus recent",
        not regle(js, "correctif-plus-recent-presume"), "%r" % regle(js, "correctif-plus-recent-presume"))

    # Garde : le projet pointe deja le correctif le plus recent -> rien.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_cb_")); tmps.append(tmp)
    js = audit(*workspace(tmp, {"achatu.dhpt": dhpt(CB % "zzpk_sp1_f2", "/objets/zzpk_sp1_f2")},
                          ["/sources/zzpk_sp1_f2/", "/sources/zzpk_sp1/", "/objets/zzpk_sp1_f2/",
                           "/objets/zzpk_sp1/"],
                          packs_disque=("zzpk_sp1", "zzpk_sp1_f2")))
    cas("garde : cheminbases et repobjet sur le correctif le plus recent -> aucun constat",
        not regle(js, "correctif-plus-recent-presume") and not regle(js, "cheminbases-implicite"),
        "%r" % (regle(js, "correctif-plus-recent-presume") + regle(js, "cheminbases-implicite")))

    # Garde : un numero plus BAS n'est pas un correctif plus recent.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_cb_")); tmps.append(tmp)
    js = audit(*workspace(tmp, {"achatu.dhpt": dhpt(CB % "zzpk_hf2", "/objets/zzpk_hf2")},
                          ["/sources/zzpk_hf2/", "/sources/zzpk_hf1/"],
                          packs_disque=("zzpk_hf1", "zzpk_hf2")))
    cas("garde : un voisin au numero plus bas n'est pas presume plus recent",
        not regle(js, "correctif-plus-recent-presume"), "%r" % regle(js, "correctif-plus-recent-presume"))

    # Meme regle pour le repertoire des objets standard du profil.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_cb_")); tmps.append(tmp)
    dh = dhpt(CB % "zzpk_sp1", "/objets/zzpk_sp1")
    js = audit(*workspace(tmp, {"achatu.dhpt": dh, "venteu.dhpt": dh, "stocku.dhpt": dh},
                          ["/sources/zzpk_sp1/", "/objets/zzpk_sp1_hf1/", "/objets/zzpk_sp1/"],
                          packs_disque=("zzpk_sp1",)))
    ro = [f for f in regle(js, "correctif-plus-recent-presume") if f.get("champ") == "repobjet"]
    cas("decision : repobjet qui ne pointe pas le correctif le plus recent -> presume",
        len(ro) == 1 and ro[0]["candidats"][0]["nom"] == "zzpk_sp1_hf1", "%r" % ro)
    cas("un constat par valeur, qui liste les .dhpt concernes (pas un par .dhpt)",
        ro and sorted(ro[0]["dhpts"]) == ["achatu.dhpt", "stocku.dhpt", "venteu.dhpt"], "%r" % ro)

    # Regle : la casse ne compte pas.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_cb_")); tmps.append(tmp)
    js = audit(*workspace(tmp, {"achatu.dhpt": dhpt(CB % "v2026_erpX13_p223a"),
                                "venteu.dhpt": dhpt(CB % "v2026_erpx13_p223a")},
                          ["/SOURCES/V2026_ERPX13_P223A/"]))
    cas("decision : meme pack ecrit dans deux casses -> aucun constat",
        not regle(js, "coherence-cheminbases") and not regle(js, "cheminbases-implicite"),
        "%r" % (regle(js, "coherence-cheminbases") + regle(js, "cheminbases-implicite")))

    # Un AddOn a sa famille : il n'est pas compare au standard. Non verifie : la disposition
    # reelle d'un AddOn sur un poste (ici suppose sous `/addons/`, famille distincte de `/sources/`).
    tmp = Path(tempfile.mkdtemp(prefix="uiw_cb_")); tmps.append(tmp)
    js = audit(*workspace(tmp, {"achatu.dhpt": dhpt(CB % "zzpk_sp1"),
                                "aou.dhpt": dhpt("/../../../addons/zzao_v3")},
                          ["/sources/zzpk_sp1/", "/addons/zzao_v3/"]))
    cas("un AddOn n'est pas compare au standard (familles distinctes)",
        not regle(js, "coherence-cheminbases"), "%r" % regle(js, "coherence-cheminbases"))

    # Deux packs distincts du standard entre .dhpt -> avertissement inter-.dhpt.
    tmp = Path(tempfile.mkdtemp(prefix="uiw_cb_")); tmps.append(tmp)
    js = audit(*workspace(tmp, {"achatu.dhpt": dhpt(CB % "zzpk_sp1"),
                                "venteu.dhpt": dhpt(CB % "zzpk_sp9")},
                          ["/sources/zzpk_sp1/", "/sources/zzpk_sp9/"]))
    cas("deux packs distincts dans la meme famille -> constat inter-.dhpt",
        len(regle(js, "coherence-cheminbases")) == 1, "%r" % regle(js, "coherence-cheminbases"))
finally:
    for t in tmps:
        shutil.rmtree(t, ignore_errors=True)

echecs = [n for n, ok, _ in RESULTATS if not ok]
print("\n%d/%d cas OK" % (len(RESULTATS) - len(echecs), len(RESULTATS)))
sys.exit(1 if echecs else 0)
