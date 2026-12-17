#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compiler tous les projets d'un repertoire, et trouver les objets que la compilation laisse.

#616 : un partenaire devait compiler les 8 projets d'un workspace ; le skill n'en compilait
qu'un, il a reconstruit la boucle a la main, en sequence (cas 1). #618 : apres 8 reconstructions
completes, les objets dont la source avait disparu etaient toujours la, et rien ne le disait
(cas 6).
Regles gardees :
- l'ordre : on ne sait pas quel projet depend d'un autre ; la surcharge des modules communs
  d'abord, puis les autres -- un conseil, pas une regle : le collaborateur peut donner le sien
  (cas 2) ;
- on compile les projets de surcharge et les projets specifiques (un add-on en est un), jamais
  un projet standard (cas 3) ;
- un profil de production exige une confirmation explicite, en mode un projet comme en mode
  tous les projets (cas 5) ;
- les objets orphelins : detection seule, rien n'est supprime (cas 7) ;
- un repertoire objet non resolu faute de table des chemins : la raison ne cite aucun numero de
  regle d'un autre skill, que la sortie ne porte pas (cas 9).
Le cas 4 garde la verification du profil dans tous les projets avant tout lancement.

Aucun poste Divalto requis : projets fabriques (prefixe zz) en ISO-8859-1 + CRLF, et un FAUX
xwin7 (`xwin7.cmd` qui delegue a Python) qui note dans un journal l'heure de son debut et de sa
fin -- c'est ce qui prouve que les projets passent l'un APRES l'autre.

Lancer :
    py compiling-diva-projects/tests/test_tous_les_projets.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "scripts"))
COMPILE = os.path.join(SCRIPTS, "compile_project.py")
ORPHELINS = os.path.join(SCRIPTS, "find_orphan_objects.py")
SUCCES = os.path.join(HERE, "fixtures", "buildall_success.txt")
TMP = tempfile.mkdtemp(prefix="zz_tous_")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def ecrire(chemin, texte):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "wb") as f:
        f.write(texte.replace("\r\n", "\n").replace("\n", "\r\n").encode("iso-8859-1"))


def projet(chemin, entete, nom, profils, fics=(), sousprojets=()):
    """profils : [(nom, {cle: valeur})]."""
    out = [entete + "        2.0", "[general]", 'nom="%s"' % nom, "[profildefaut]"]
    for pn, cles in profils:
        out += ["[profil]", 'nom="%s"' % pn] + ['%s="%s"' % kv for kv in cles.items()]
    out += ["[communs]", 'nom="zz_communs"'] + ['fic="%s"," "' % f for f in fics]
    out += ["[sousprojets]"] + ['fic="%s"' % s for s in sousprojets] + ["[autres]", ""]
    ecrire(chemin, "\n".join(out))


FAUX_XWIN7_PY = (
    "import os, shutil, sys, time\n"
    "args = sys.argv[1:]\n"
    "def val(o):\n"
    "    for i, a in enumerate(args):\n"
    "        if a.lower() == o and i + 1 < len(args):\n"
    "            return args[i + 1]\n"
    "projet, sortie = val('-project'), val('-output')\n"
    "journal = os.environ.get('FAUX_XWIN7_JOURNAL')\n"
    "def noter(m):\n"
    "    with open(journal, 'a', encoding='utf-8') as f:\n"
    "        f.write('%s|%s|%.6f\\n' % (m, os.path.basename(projet or ''), time.time()))\n"
    "if journal: noter('debut')\n"
    "time.sleep(0.4)\n"
    "echec = os.environ.get('FAUX_XWIN7_ECHEC')\n"
    "if sortie and not (echec and echec in (projet or '')):\n"
    "    sortie = os.path.join(os.path.dirname(sortie), os.path.basename(sortie).lower())\n"
    "    shutil.copyfile(os.environ['FAUX_XWIN7_MODELE'], sortie)\n"
    "if journal: noter('fin')\n"
    "sys.exit(0)\n"
)


def faux_xwin7():
    d = os.path.join(TMP, "outil")
    os.makedirs(d, exist_ok=True)
    py = os.path.join(d, "faux_xwin7.py")
    with open(py, "w", encoding="utf-8", newline="\n") as f:
        f.write(FAUX_XWIN7_PY)
    cmd = os.path.join(d, "xwin7.cmd")
    with open(cmd, "wb") as f:
        f.write(('@"%s" "%s" %%*\r\n@exit /b %%ERRORLEVEL%%\r\n'
                 % (sys.executable, py)).encode("oem"))
    return cmd


def lancer(script, *args, env=None):
    e = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    e.update(env or {})
    r = subprocess.run([sys.executable, "-B", script] + list(args), capture_output=True,
                       env=e, timeout=300)
    out, err = r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")
    try:
        js = json.loads(out)
    except ValueError:
        js = None
    return r.returncode, js, out + err


OBJ = os.path.join(TMP, "objets")          # repertoire objet partage, chemin absolu
P = "zz debug"


def workspace(nom):
    """Un repertoire de projets comme celui d'un partenaire : deux surcharges (dont celle des
    modules communs, nommee pour passer APRES par ordre alphabetique), un add-on specifique,
    une copie d'un projet standard."""
    rep = os.path.join(TMP, nom)
    surch = {"repobjet": "/objets/zz_standard", "repobjetsurcharge": OBJ}
    projet(os.path.join(rep, "zz achat-venteu.dhpt"), "xwin-s-projet", "divalto achat-vente",
           [(P, surch)], fics=["zzpm000.dhsp"])
    projet(os.path.join(rep, "zz communsu.dhpt"), "xwin-s-projet", "divalto modules communs",
           [(P, surch)], fics=["zzpmcom.dhsp"])
    projet(os.path.join(rep, "zz addon.dhpt"), "xwin-projet", "zz addon",
           [(P, {"repobjet": OBJ})], fics=["zzaddon.dhsp"])
    projet(os.path.join(rep, "divalto achat-vente.dhpt"), "xwin-projet", "divalto achat-vente",
           [("debug", {})])
    return rep


@cas("cas 1 -- #616 : tous les projets, l'un apres l'autre, chacun son dossier, arret au premier echec")
def cas1():
    rep = workspace("c1")
    logs = os.path.join(TMP, "c1_logs")
    journal = os.path.join(TMP, "c1_journal.txt")
    rc, js, txt = lancer(COMPILE, "--all-projects", rep, "--profile", P, "--log-dir", logs,
                         "--xwin7-path", faux_xwin7(),
                         env={"FAUX_XWIN7_MODELE": SUCCES, "FAUX_XWIN7_JOURNAL": journal})
    assert rc == 0 and js and js["success"] is True, (rc, txt[-1500:])
    assert [os.path.basename(p["dhpt"]) for p in js["projets"]] == js["ordre"], js["ordre"]
    assert len(js["projets"]) == 3 and all(p["code_retour"] == 0 for p in js["projets"]), js["projets"]
    dossiers = {os.path.dirname(p["resultat"]["ps1_script"]) for p in js["projets"]}
    assert len(dossiers) == 3, "projets dans le meme dossier : %s" % dossiers
    lignes = [l.split("|") for l in open(journal, encoding="utf-8").read().split("\n") if l]
    assert [l[0] for l in lignes] == ["debut", "fin"] * 3, lignes
    for (_, p1, _), (_, p2, _) in zip(lignes[0::2], lignes[1::2]):
        assert p1 == p2, "un projet a demarre avant la fin du precedent : %s" % lignes
    # Le deuxieme projet echoue : le troisieme n'est pas lance, et la sortie le dit.
    journal2 = os.path.join(TMP, "c1_journal2.txt")
    rc, js, txt = lancer(COMPILE, "--all-projects", rep, "--profile", P, "--log-dir",
                         os.path.join(TMP, "c1_logs2"), "--xwin7-path", faux_xwin7(),
                         env={"FAUX_XWIN7_MODELE": SUCCES, "FAUX_XWIN7_JOURNAL": journal2,
                              "FAUX_XWIN7_ECHEC": js["ordre"][1]})
    assert rc == 1 and js["success"] is False and js["arret_apres"] == js["ordre"][1], (rc, txt[-800:])
    assert js["non_lances"] == js["ordre"][2:] and len(js["projets"]) == 2, js
    assert open(journal2, encoding="utf-8").read().count("debut") == 2


@cas("cas 2 -- decision : la surcharge des modules communs d'abord, l'ordre du collaborateur s'il le donne")
def cas2():
    rep = workspace("c2")
    rc, js, txt = lancer(COMPILE, "--all-projects", rep, "--profile", P, "--log-dir",
                         os.path.join(TMP, "c2_logs"), "--no-execute")
    assert rc == 3, (rc, txt[-800:])
    assert js["ordre"] == ["zz communsu.dhpt", "zz achat-venteu.dhpt", "zz addon.dhpt"], js["ordre"]
    rc, js, txt = lancer(COMPILE, "--all-projects", rep, "--profile", P, "--log-dir",
                         os.path.join(TMP, "c2_logs2"), "--no-execute", "--order", "zz addon.dhpt")
    assert js["ordre"] == ["zz addon.dhpt", "zz communsu.dhpt", "zz achat-venteu.dhpt"], js["ordre"]


@cas("cas 3 -- decision : surcharges et projets specifiques compiles, jamais un projet standard")
def cas3():
    rep = workspace("c3")
    rc, js, txt = lancer(COMPILE, "--all-projects", rep, "--profile", P, "--log-dir",
                         os.path.join(TMP, "c3_logs"), "--no-execute")
    types = {os.path.basename(p["dhpt"]): p["type"] for p in js["projets"]}
    assert types == {"zz communsu.dhpt": "surcharge", "zz achat-venteu.dhpt": "surcharge",
                     "zz addon.dhpt": "specifique"}, types
    assert [(e["dhpt"], e["type"]) for e in js["ecartes"]] == [("divalto achat-vente.dhpt", "standard")], js["ecartes"]
    assert "ne se recompile jamais" in js["ecartes"][0]["raison"]
    rc, js, txt = lancer(COMPILE, "--all-projects", rep, "--profile", P, "--log-dir",
                         os.path.join(TMP, "c3_logs2"), "--no-execute",
                         "--order", "divalto achat-vente.dhpt")
    assert rc == 1 and "projet standard" in txt and not os.path.exists(os.path.join(TMP, "c3_logs2")), (rc, txt)
    # Un projet specifique dont le repertoire objet n'est que dans [profildefaut] n'est pas un
    # projet standard (documentation Xwin : un parametre absent du profil vient du profil par defaut).
    spec = os.path.join(TMP, "c3_defaut", "zz specifique.dhpt")
    ecrire(spec, "xwin-projet        2.0\n[general]\nnom=\"zz specifique\"\n[profildefaut]\n"
                 "repobjet=\"%s\"\n[profil]\nnom=\"%s\"\n[sousprojets]\n[autres]\n" % (OBJ, P))
    rc, js, txt = lancer(COMPILE, "--project", spec, "--profile", P, "--log-path",
                         os.path.join(TMP, "c3_defaut_logs", "log.txt"), "--no-execute")
    assert rc == 3 and js is not None, (rc, txt)
    # Compile seul, le projet standard est refuse aussi ; lire ses profils reste permis.
    std = os.path.join(rep, "divalto achat-vente.dhpt")
    rc, js, txt = lancer(COMPILE, "--project", std, "--profile", "debug", "--log-path",
                         os.path.join(TMP, "c3_seul", "log.txt"), "--no-execute")
    assert rc == 1 and "projet standard" in txt and not os.path.exists(os.path.join(TMP, "c3_seul")), (rc, txt)
    rc, js, txt = lancer(COMPILE, "--project", std, "--list-profiles")
    assert rc == 0 and js["profiles"] == ["debug"], (rc, txt)


@cas("cas 4 -- le profil verifie dans tous les projets avant le premier lancement")
def cas4():
    rep = workspace("c4")
    projet(os.path.join(rep, "zz autreu.dhpt"), "xwin-s-projet", "divalto paie",
           [("zz autre profil", {"repobjetsurcharge": OBJ})])
    logs = os.path.join(TMP, "c4_logs")
    rc, js, txt = lancer(COMPILE, "--all-projects", rep, "--profile", P, "--log-dir", logs,
                         "--no-execute")
    assert rc == 1 and "zz autreu.dhpt" in txt and "rien n'a ete genere ni lance" in txt, (rc, txt)
    assert not os.path.exists(logs), "un projet a ete prepare malgre le profil manquant"


@cas("cas 5 -- decision : un profil de production exige la confirmation, un projet comme tous")
def cas5():
    rep = os.path.join(TMP, "c5")
    prod = {"repobjet": "//zzserveur/erp/env/production/specifs/objets", "environnement": "Production"}
    projet(os.path.join(rep, "zz web.dhpt"), "xwin-projet", "zz web",
           [(P, {"repobjet": OBJ}), ("zz production", prod)])
    dhpt = os.path.join(rep, "zz web.dhpt")
    logs = os.path.join(TMP, "c5_logs")
    rc, js, txt = lancer(COMPILE, "--project", dhpt, "--profile", "zz production", "--log-path",
                         os.path.join(logs, "log.txt"), "--xwin7-path", faux_xwin7(),
                         env={"FAUX_XWIN7_MODELE": SUCCES})
    assert rc == 1 and "PRODUCTION" in txt and "zzserveur" in txt and "--confirm-production" in txt, (rc, txt)
    assert not os.path.exists(logs), "un fichier a ete ecrit avant la confirmation"
    rc, js, txt = lancer(COMPILE, "--project", dhpt, "--profile", "zz production", "--log-path",
                         os.path.join(logs, "log.txt"), "--no-execute")
    assert rc == 3 and js["production"]["serveurs"] == ["zzserveur"] and js["production"]["confirmee"] is False, js
    rc, js, txt = lancer(COMPILE, "--project", dhpt, "--profile", "zz production", "--log-path",
                         os.path.join(TMP, "c5_ok", "log.txt"), "--xwin7-path", faux_xwin7(),
                         "--confirm-production", env={"FAUX_XWIN7_MODELE": SUCCES})
    assert rc == 0 and js["success"] is True and js["production"]["confirmee"] is True, (rc, txt[-800:])
    rc, js, txt = lancer(COMPILE, "--all-projects", rep, "--profile", "zz production", "--log-dir",
                         os.path.join(TMP, "c5_tous"), "--xwin7-path", faux_xwin7(),
                         env={"FAUX_XWIN7_MODELE": SUCCES})
    assert rc == 1 and "zzserveur" in txt and not os.path.exists(os.path.join(TMP, "c5_tous")), (rc, txt)
    # La garde de la serie part AVANT le premier projet : un projet en production rang 2 ne
    # laisse pas compiler le rang 1 (la garde de chaque projet, seule, l'aurait laisse passer).
    rep2 = os.path.join(TMP, "c5_serie")
    projet(os.path.join(rep2, "zz a.dhpt"), "xwin-projet", "zz a",
           [("zz production", {"repobjet": OBJ})])
    projet(os.path.join(rep2, "zz web.dhpt"), "xwin-projet", "zz web", [("zz production", prod)])
    journal = os.path.join(TMP, "c5_journal.txt")
    rc, js, txt = lancer(COMPILE, "--all-projects", rep2, "--profile", "zz production", "--log-dir",
                         os.path.join(TMP, "c5_serie_logs"), "--xwin7-path", faux_xwin7(),
                         env={"FAUX_XWIN7_MODELE": SUCCES, "FAUX_XWIN7_JOURNAL": journal})
    assert rc == 1 and "zzserveur" in txt and not os.path.exists(journal), (rc, txt[-600:])
    # Confirmee, la serie passe : chaque projet recoit la confirmation.
    rc, js, txt = lancer(COMPILE, "--all-projects", rep2, "--profile", "zz production", "--log-dir",
                         os.path.join(TMP, "c5_serie_ok"), "--xwin7-path", faux_xwin7(),
                         "--confirm-production", env={"FAUX_XWIN7_MODELE": SUCCES})
    assert rc == 0 and js["success"] is True and len(js["projets"]) == 2, (rc, txt[-800:])
    # L'environnement pose dans [profildefaut] vaut pour le profil qui ne le redit pas.
    defaut = os.path.join(TMP, "c5_defaut", "zz defaut.dhpt")
    ecrire(defaut, "xwin-projet        2.0\n[general]\nnom=\"zz defaut\"\n[profildefaut]\n"
                   "environnement=\"Production\"\nrepobjet=\"//zzserveur/erp/objets\"\n[profil]\n"
                   "nom=\"zz p\"\n[sousprojets]\n[autres]\n")
    rc, js, txt = lancer(COMPILE, "--project", defaut, "--profile", "zz p", "--log-path",
                         os.path.join(TMP, "c5_defaut_logs", "log.txt"), "--xwin7-path", faux_xwin7(),
                         env={"FAUX_XWIN7_MODELE": SUCCES})
    assert rc == 1 and "PRODUCTION" in txt and "zzserveur" in txt, (rc, txt)
    # Un nom de profil sans guillemets (`nom=zzprod`) : la validation le lisait, la lecture des
    # parametres du profil non -- et la garde ne voyait pas la production.
    brut = os.path.join(TMP, "c5_brut", "zz brut.dhpt")
    ecrire(brut, "xwin-projet        2.0\n[general]\nnom=\"zz brut\"\n[profildefaut]\n[profil]\n"
                 "nom=zzprod\nrepobjet=\"//zzserveur/erp/env/production/specifs/objets\"\n"
                 "environnement=Production\n[sousprojets]\n[autres]\n")
    rc, js, txt = lancer(COMPILE, "--project", brut, "--profile", "zzprod", "--log-path",
                         os.path.join(TMP, "c5_brut_logs", "log.txt"), "--xwin7-path", faux_xwin7(),
                         env={"FAUX_XWIN7_MODELE": SUCCES})
    assert rc == 1 and "PRODUCTION" in txt and not os.path.exists(os.path.join(TMP, "c5_brut_logs")), (rc, txt)
    # Les deux lectures en desaccord (une virgule dans le nom : la validation lit `zz`, la lecture
    # des parametres `zz,prod`) : refus, plutot qu'une garde aveugle.
    virg = os.path.join(TMP, "c5_virgule", "zz virgule.dhpt")
    ecrire(virg, "xwin-projet        2.0\n[general]\nnom=\"zz virgule\"\n[profildefaut]\n[profil]\n"
                 "nom=\"zz,prod\"\nrepobjet=\"//zzserveur/erp/objets\"\nenvironnement=\"Production\"\n"
                 "[sousprojets]\n[autres]\n")
    rc, js, txt = lancer(COMPILE, "--project", virg, "--profile", "zz", "--log-path",
                         os.path.join(TMP, "c5_virgule_logs", "log.txt"), "--xwin7-path", faux_xwin7(),
                         env={"FAUX_XWIN7_MODELE": SUCCES})
    assert rc == 1 and "lu par la validation" in txt and not os.path.exists(os.path.join(TMP, "c5_virgule_logs")), (rc, txt)
    # Un profil ordinaire du meme projet n'est pas concerne.
    rc, js, txt = lancer(COMPILE, "--project", dhpt, "--profile", P, "--log-path",
                         os.path.join(TMP, "c5_dev", "log.txt"), "--no-execute")
    assert rc == 3 and "production" not in js, js


def objets(rep, noms):
    os.makedirs(rep, exist_ok=True)
    for n in noms:
        with open(os.path.join(rep, n), "wb") as f:
            f.write(b"zz")


@cas("cas 6 -- #618 : les objets dont la source n'est plus declaree, dans un repertoire partage")
def cas6():
    rep = os.path.join(TMP, "c6")
    obj = os.path.join(TMP, "c6_objets")
    surch = {"repobjet": "/objets/zz_standard", "repobjetsurcharge": obj}
    projet(os.path.join(rep, "zz achat-venteu.dhpt"), "xwin-s-projet", "divalto achat-vente",
           [(P, surch)], fics=["zzpm000.dhsp", "zzfdd.dhsd"], sousprojets=["zz_zoom.dhps"])
    ecrire(os.path.join(rep, "zz_zoom.dhps"),
           'xwin-sprojet       2.0\n[fichiers]\nfic="zzez_zoom.dhsf"," "\nfic="zzee_ecran.dhse"," "\n')
    ecrire(os.path.join(rep, "zz_pieceu.dhps"), 'xwin-s-sprojet     2.0\n[fichiers]\nfic="zzee000u.dhsf"," "\n')
    projet(os.path.join(rep, "zz addon.dhpt"), "xwin-projet", "zz addon",
           [(P, {"repobjet": obj})], fics=["zzaddon.dhsp"])
    # Une copie d'un projet standard dans le repertoire : ecartee, jamais lue comme un projet
    # dont on chercherait le repertoire objet.
    projet(os.path.join(rep, "divalto achat-vente.dhpt"), "xwin-projet", "divalto achat-vente", [(P, {})])
    # Chaque objet a sa source declaree, par un chemin different -- sauf zzpmretire.dhop :
    # source du .dhpt, du sous-projet liste, d'un ecran .dhse, d'une .dhps de surcharge, de
    # l'autre projet du repertoire, et le dictionnaire standard compile dans la surcharge.
    objets(obj, ["zzpm000.dhop", "ZZEZ_ZOOM.dhof", "zzee_ecran.dhof", "zzee000u.dhof",
                 "zzaddon.dhop", "zzfddu.dhod", "zzpmretire.dhop", "zzlisezmoi.txt"])
    objets(os.path.join(obj, "sous"), ["zzautre.dhop"])
    rc, js, txt = lancer(ORPHELINS, "--projects-dir", rep, "--profile", P)
    assert rc == 1 and js, (rc, txt)
    r = js["repertoires"]
    assert len(r) == 1 and sorted(p["dhpt"] for p in r[0]["projets"]) == ["zz achat-venteu.dhpt", "zz addon.dhpt"], r
    assert r[0]["sans_source"] == ["zzpmretire.dhop"], r[0]["sans_source"]
    assert r[0]["objets"] == 7, r[0]["objets"]
    assert js["ecartes"] == [{"dhpt": "divalto achat-vente.dhpt", "type": "standard"}] \
        and js["non_resolus"] == [], (js["ecartes"], js["non_resolus"])
    assert "Pas forcement orphelins" in js["constat"]


@cas("cas 7 -- decision : detection seule -- rien n'est supprime, et un repertoire propre sort en 0")
def cas7():
    rep = os.path.join(TMP, "c6")
    obj = os.path.join(TMP, "c6_objets")
    avant = sorted(os.listdir(obj))
    lancer(ORPHELINS, "--projects-dir", rep, "--profile", P)
    assert sorted(os.listdir(obj)) == avant, "un fichier a disparu"
    os.remove(os.path.join(obj, "zzpmretire.dhop"))
    rc, js, txt = lancer(ORPHELINS, "--projects-dir", rep, "--profile", P)
    assert rc == 0 and js["repertoires"][0]["sans_source"] == [], (rc, txt)
    # Un repertoire objet qu'on ne sait pas resoudre : pas de verdict, jamais un « rien a signaler ».
    rep2 = os.path.join(TMP, "c7")
    projet(os.path.join(rep2, "zz addon.dhpt"), "xwin-projet", "zz addon",
           [(P, {"repobjet": "/zzalias_inexistant/objets"})], fics=["zzaddon.dhsp"])
    rc, js, txt = lancer(ORPHELINS, "--projects-dir", rep2, "--profile", P)
    assert rc == 2 and js["non_resolus"] and "zzalias_inexistant" in js["non_resolus"][0]["raison"], (rc, txt)
    # Un sous-projet liste mais absent : ses sources sont inconnues -- pas de verdict complet.
    rep3 = os.path.join(TMP, "c7b")
    obj3 = os.path.join(TMP, "c7b_objets")
    projet(os.path.join(rep3, "zz addon.dhpt"), "xwin-projet", "zz addon",
           [(P, {"repobjet": obj3})], fics=["zzaddon.dhsp"], sousprojets=["zz_absent.dhps"])
    objets(obj3, ["zzaddon.dhop"])
    rc, js, txt = lancer(ORPHELINS, "--projects-dir", rep3, "--profile", P)
    assert rc == 2 and js["sous_projets_introuvables"] == [{"dhpt": "zz addon.dhpt", "sous_projet": "zz_absent.dhps"}], (rc, txt)


@cas("cas 8 -- defaut ancien : un repertoire objet se resout dans les .cfg OU dans fconfig, jamais l'un pour completer l'autre")
def cas8():
    # Doc Harmony : « Lorsque ces fichiers sont presents, le fichier Fconfig.dhfi n'est plus
    # utilise. » La resolution repliait alias par alias vers fconfig.
    sys.path.insert(0, SCRIPTS)
    import _resolver as R
    import find_orphan_objects as fo

    def poste(nom, avec_cfg):
        root = os.path.join(TMP, nom, "Divalto")
        os.makedirs(os.path.join(root, "sys"), exist_ok=True)
        enreg = b"Y" + b"sources".ljust(32, b" ") + os.path.join(TMP, nom, "fc").encode("latin-1").ljust(317, b" ")
        corps = len(enreg).to_bytes(2, "big") + enreg
        fconfig = os.path.join(root, "sys", "fconfig.dhfd")
        with open(fconfig, "wb") as f:
            f.write(R.SIGNATURE_DHFD + b"\x00" * (R.ENTETE_DHFD - len(R.SIGNATURE_DHFD)) + corps)
        if avec_cfg:
            ecrire(os.path.join(root, "sys", "divaltopath.cfg"),
                   "<NAME>specifs<PATH>%s<MULTIBASE><SHARENAME>\n" % TMP)
            ecrire(os.path.join(root, "sys", "divaltoserver.cfg"), "")
        return {"diva_root": root, "fconfig_dhfd": fconfig, "source": "poste fabrique"}

    origine = R.discover_diva_root
    try:
        R.discover_diva_root = lambda: poste("c8a", True)
        r = fo.resoudre("/sources/pk/objets", {})
        assert "erreur" in r, "les .cfg presents, fconfig a complete la table : %r" % r
        R.discover_diva_root = lambda: poste("c8b", False)
        r = fo.resoudre("/sources/pk/objets", {})
        assert "resolu" in r and "c8b" in r["resolu"], "sans .cfg, fconfig doit resoudre : %r" % r
    finally:
        R.discover_diva_root = origine


@cas("cas 9 -- un repertoire objet non resolu faute de table des chemins : la raison ne renvoie a aucun numero de regle")
def cas9():
    # Ni .cfg ni fconfig : la raison renvoyait a des « constats R-3/R-7, R-4/R-8 ou R-5 », des
    # regles d'understanding-integrator-workspace, que la sortie de ce script ne porte pas.
    sys.path.insert(0, SCRIPTS)
    import _resolver as R
    import find_orphan_objects as fo
    root = os.path.join(TMP, "c9", "Divalto")
    os.makedirs(os.path.join(root, "sys"), exist_ok=True)
    origine = R.discover_diva_root
    try:
        R.discover_diva_root = lambda: {"diva_root": root, "fconfig_dhfd": None, "source": "poste fabrique"}
        r = fo.resoudre("/sources/pk/objets", {})
    finally:
        R.discover_diva_root = origine
    assert "erreur" in r and "aucune table des chemins" in r["erreur"], r
    assert not re.search(r"R-\d", r["erreur"]), "numero de regle dans la raison : %r" % r["erreur"]


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass
    echecs = []
    try:
        for titre, fn in CAS:
            try:
                fn()
                print("  OK   %s" % titre)
            except AssertionError as e:
                echecs.append(titre)
                print("  ECHEC %s" % titre)
                print("         %s" % str(e)[:400])
            except Exception as e:
                echecs.append(titre)
                print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:400]))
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
