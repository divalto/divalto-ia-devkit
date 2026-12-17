#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests du skill `converting-zoom-to-one` -- adaptation d'un masque de zoom (.dhsf) a ONE.

Les trois scripts LISENT un masque et `apply_one_directive.py` l'ECRIT en place : chaque cas travaille
sur un faux masque construit en repertoire temporaire (CP1252 + CRLF, accents, structure copiee de
masques reels), jamais sur un masque du projet.

Ce que ces cas gardent, et pourquoi :

- **L'encodage et les fins de ligne** (cas 5, 11) : un `.dhsf` est en CP1252 + CRLF. Une edition qui
  repasse en UTF-8 ou en LF abime tous les accents du masque, silencieusement. Le masque ressort
  identique a l'octet, aux insertions pres.
- **La structure d'un cadre** (cas 6) : celle du standard livre (mesure : 1444 des 1453 cadres SFK du
  pack X.13 portent exactement ces cles, `epaisseur=0` partout).
- **Les deux erreurs que le skill dit lui-meme les plus frequentes** (cas 8) : `PRINCIPALE_DIV_ONE` sur
  un champ de fiche (jamais fait dans le standard : 0 sur 98), et un cadre pose deux fois.
- **L'identifiant d'un nouvel objet est libre** (cas 7) : un id deja pris par un objet imbrique
  corromprait le masque.
- **Une surcharge ne se re-adapte pas** (cas 4) : le plan s'arrete et liste les champs ajoutes.

Lancer :
    py converting-zoom-to-one/tests/test_zoom_one.py
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
SCRIPTS = os.path.join(SKILL, "scripts")

CAS = []
CRLF = "\r\n"


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def masque(dernier_id=60, ids_imbriques=(10, 11), page_liste="3", noms_col="", sans_fiche=False):
    """Un zoom minimal, dans la forme des masques reels (indentation, [page]/numero, tableau)."""
    col1, col2 = ids_imbriques
    t = f'''
;>xwin4obj                              7.0       20140319163800
[masque]
 libelle="Niveau d'arborescence \xe9"
 utilisateur="ROOT"
 date_modification="19/03/2014"
 feuille_style="fstylewpf.dhfi"
 id_traitements=68
 type_masque=2
 dernier_id={dernier_id}
 dernier_id_page=21
[defaut]
 [aide_page]
  aide=0
[page]
 numero={page_liste}
 [tableau]
  [presentation]
   position=50,5
   taille=80,300
   id=30
   wstyle="TABLEAU_SAISI"
  [champ_tableau]
   [presentation]
    position=60,89
    taille=8,31
    id={col1}
{noms_col}    wstyle="TABLEAU_SAISI"
   [description]
    donnee=miarboniv,codeniv,miarboniv
    saisie=non
  [champ_tableau]
   [presentation]
    position=60,125
    taille=8,100
    id={col2}
    wstyle="TABLEAU_SAISI"
   [description]
    donnee=miarboniv,libniv,miarboniv
[page]
 numero=11
 [obj_texte]
  [presentation]
   position=80,10
   taille=9,60
   id=14
   wstyle="STD"
  [texte]
   texte="Code"
 [champ]
  [presentation]
   position=80,75
   taille=9,40
   noms="codeniv"
   id=15
   wstyle="STD"
  [description]
   donnee=miarboniv,codeniv,miarboniv
 [champ]
  [presentation]
   position=80,120
   taille=9,100
   id=16
   wstyle="STD"
  [description]
   donnee=miarboniv,codeniv_lib,miarboniv
 [obj_texte]
  [presentation]
   position=95,10
   taille=9,60
   id=17
   wstyle="STD"
  [texte]
   texte="Libell\xe9"
 [champ]
  [presentation]
   position=95,75
   taille=9,100
   id=18
   wstyle="STD"
  [description]
   donnee=miarboniv,libniv,miarboniv
 [obj_texte]
  [presentation]
   position=110,10
   taille=9,60
   id=21
   wstyle="STD"
  [texte]
   texte="Niveaux"
 [champ]
  [presentation]
   position=110,75
   taille=9,40
   id=22
   wstyle="STD"
  [description]
   donnee=miarboniv,niveau1,miarboniv
 [champ]
  [presentation]
   position=110,120
   taille=9,40
   id=23
   wstyle="STD"
  [description]
   donnee=miarboniv,niveau2,miarboniv
[page]
 numero=12
 [groupbox]
  [presentation]
   position=24,5
   taille=40,270
   id=19
   wstyle="GROUPE"
  [param_groupbox]
   texte="Cr\xe9ation"
 [groupbox]
  [presentation]
   position=70,5
   taille=40,270
   id=20
   wstyle="GROUPE"
  [param_groupbox]
   texte="Derni\xe8re modification"
[page]
 numero=13
 [champ]
  [presentation]
   position=130,75
   taille=9,40
   id=41
   wstyle="STD"
  [description]
   donnee=miarboniv,code1,miarboniv
 [bouton_graphique]
  [presentation]
   position=129,150
   taille=10,100
   id=44
   wstyle="STD"
 [champ]
  [presentation]
   position=130,315
   taille=9,100
   id=43
   wstyle="STD"
  [description]
   donnee=miarboniv,code2_lib,miarboniv
[page]
 numero=14
 [obj_texte]
  [presentation]
   position=160,10
   taille=9,40
   id=51
   wstyle="STD"
  [texte]
   texte="Cinq"
 [champ]
  [presentation]
   position=160,60
   taille=9,40
   id=52
   wstyle="STD"
  [description]
   donnee=miarboniv,a,miarboniv
 [champ]
  [presentation]
   position=160,110
   taille=9,40
   id=53
   wstyle="STD"
  [description]
   donnee=miarboniv,b_lib,miarboniv
 [champ]
  [presentation]
   position=160,160
   taille=9,40
   id=54
   wstyle="STD"
  [description]
   donnee=miarboniv,c,miarboniv
 [obj_texte]
  [presentation]
   position=160,210
   taille=9,40
   id=55
   wstyle="STD"
  [texte]
   texte="Fin"
'''
    return t.lstrip("\n").replace("\n", "\r\n")


class Tmp(object):
    def __enter__(self):
        self.d = tempfile.mkdtemp(prefix="zoomone_")
        return self.d

    def __exit__(self, *a):
        shutil.rmtree(self.d, ignore_errors=True)


def ecrire(chemin, texte):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with io.open(chemin, "wb") as f:
        f.write(texte.encode("cp1252"))
    return chemin


def lire(chemin):
    with io.open(chemin, "rb") as f:
        return f.read()


def run(script, *args):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, os.path.join(SCRIPTS, script)] + list(args),
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)


def ids_du_masque(octets):
    return [int(x) for x in re.findall(r"(?m)^\s*id=(\d+)\s*$", octets.decode("cp1252"))]


# --------------------------------------------------------------------------- cas

@cas("1. audit : masque sans directive = aucune directive (agencement automatique) ; JSON coherent")
def t_audit_non_adapte():
    with Tmp() as r:
        m = ecrire(os.path.join(r, "zoom.dhsf"), masque())
        p = run("audit_one.py", m)
        assert p.returncode == 0, p.stderr
        assert "AUCUNE DIRECTIVE ONE" in p.stdout and "agencement automatique" in p.stdout, p.stdout
        j = json.loads(run("audit_one.py", m, "--json").stdout)
        assert j["adapte_one"] is False and j["n_cadres_sfk"] == 0 and j["n_marqueurs"] == 0, j
        assert j["champs_ajoutes"] == [] and j["base_compare"] is None


@cas("2. audit : jetons de `noms` (liste separee par `;`, casse libre), cadres SFK et marqueurs")
def t_audit_directives():
    with Tmp() as r:
        txt = masque(noms_col='    noms="codeniv;principale_div_one"\r\n')
        txt = txt.replace('noms="codeniv"', 'noms="codeniv;Header"')
        txt = txt.replace(' [champ]\r\n  [presentation]\r\n   position=80,120',
                          ' [cadre]\r\n  [presentation]\r\n   position=78,5\r\n   taille=14,230\r\n'
                          '   noms="SfkAlign"\r\n   id=50\r\n  [param_cadre]\r\n   epaisseur=0\r\n'
                          ' [champ]\r\n  [presentation]\r\n   position=80,120')
        m = ecrire(os.path.join(r, "zoom.dhsf"), txt)
        j = json.loads(run("audit_one.py", m, "--json").stdout)
        assert j["adapte_one"] is True and j["n_cadres_sfk"] == 1 and j["n_marqueurs"] == 2, j
        kws = sorted(k for d in j["directives"] for k in d["keywords"])
        assert kws == ["header", "principale_div_one", "sfkalign"], kws
        types = {d["obj_type"] for d in j["directives"]}
        assert types == {"champ_tableau", "champ", "cadre"}, types


@cas("3. audit d'une surcharge : objets ajoutes = ids absents de la base (champs, groupes, textes)")
def t_audit_surcharge():
    with Tmp() as r:
        base = masque()
        sur = base.replace(" [obj_texte]\r\n  [presentation]\r\n   position=95,10\r\n   taille=9,60\r\n   id=17",
                           " [champ]\r\n  [presentation]\r\n   position=130,10\r\n   taille=9,60\r\n   id=77\r\n"
                           "  [description]\r\n   donnee=miarboniv,zonespe,miarboniv\r\n"
                           " [groupbox]\r\n  [presentation]\r\n   position=1,1\r\n   taille=5,5\r\n   id=78\r\n"
                           " [obj_texte]\r\n  [presentation]\r\n   position=95,10\r\n   taille=9,60\r\n   id=17")
        ecrire(os.path.join(r, "zoom_base.dhsf"), base)
        m = ecrire(os.path.join(r, "zoomu.dhsf"), sur)
        j = json.loads(run("audit_one.py", m, "--json").stdout)
        assert j["base_compare"].endswith("zoom_base.dhsf"), j
        assert [(a["id"], a["type"]) for a in j["champs_ajoutes"]] == [(77, "champ"), (78, "groupbox")], \
            j["champs_ajoutes"]
        assert "Champs specifiques ajoutes" in run("audit_one.py", m).stdout
        assert run("audit_one.py", m, "--no-base", "--json").stdout.count('"champs_ajoutes": []') == 1


@cas("4. plan : colonne de liste, Creation/Modification, SFKALIGN sur les lignes a 2 champs ou plus ; surcharge = arret")
def t_plan():
    with Tmp() as r:
        m = ecrire(os.path.join(r, "zoom.dhsf"), masque())
        p = run("plan_one.py", m)
        assert p.returncode == 0, p.stderr
        cmds = [l for l in p.stdout.splitlines() if l.startswith("py ") or "apply_one_directive.py" in l and not l.startswith("#")]
        assert any("--marker PRINCIPALE_DIV_ONE --target-id 10" in c for c in cmds), p.stdout
        assert not any("PRINCIPALE_DIV_ONE --target-id 15" in c for c in cmds), "marqueur sur un champ de fiche"
        # Creation / Derniere modification : seulement 17 pages sur 993 les enveloppent dans le standard X.13.
        # Le plan le SUGGERE (ligne commentee), il ne l'impose pas.
        assert not any("SFKPOSITION" in c for c in cmds), "SFKPOSITION ne doit pas etre une commande du plan"
        sug = [l for l in p.stdout.splitlines() if l.startswith("#") and "SFKPOSITIONLEFT --ids 19" in l]
        assert sug and "SFKPOSITIONRIGHT --ids 20" in p.stdout and "1,7" in p.stdout, p.stdout
        # toute ligne a au moins deux champs (<= 4 objets) : code + libelle (14, 15, 16) mais aussi deux
        # champs sans libelle (21, 22, 23), comme le fait le standard ; pas la ligne intitule + un seul
        # champ (17, 18)
        aligns = [c for c in cmds if "SFKALIGN" in c]
        assert len(aligns) == 2, aligns
        assert any("--ids 14,15,16" in c for c in aligns) and any("--ids 21,22,23" in c for c in aligns), aligns
        assert not any("--ids 17,18" in c or "--ids 18,17" in c for c in aligns), aligns
        # deux champs sur une meme ligne avec, entre eux, un objet qui n'appartient a aucune ligne (le
        # bouton 44) : pas de cadre qui l'engloberait
        assert not any("41" in c for c in aligns), aligns
        assert "chevaucherait" in p.stdout and "44" in p.stdout, p.stdout
        # une ligne de plus de 4 objets n'est pas tronquee : elle est ecartee, a decouper a la main
        assert "5 objets" in p.stdout and not any("52" in c for c in aligns), p.stdout
        assert any("--marker Header --target-id 15" in l for l in p.stdout.splitlines()), p.stdout
        assert all(c.startswith("py ") for c in cmds), "le launcher Python du plugin est `py`"
        # surcharge : on ne re-adapte pas, on renvoie vers l'audit
        ecrire(os.path.join(r, "zoom_base.dhsf"), masque())
        s = ecrire(os.path.join(r, "zoomu.dhsf"), masque())
        p2 = run("plan_one.py", s)
        assert "SURCHARGE" in p2.stdout and "apply_one_directive" not in p2.stdout.replace("NE PAS", ""), p2.stdout


@cas("5. marqueur : ajoute le jeton sans perdre le nom logique, sans doublon, dry-run n'ecrit rien")
def t_marqueur():
    with Tmp() as r:
        m = ecrire(os.path.join(r, "zoom.dhsf"), masque())
        avant = lire(m)
        p = run("apply_one_directive.py", "--mask", m, "--marker", "Header", "--target-id", "15", "--dry-run")
        assert p.returncode == 0 and lire(m) == avant, "le dry-run a ecrit"
        assert 'noms "codeniv" -> "codeniv;Header"' in p.stdout, p.stdout
        p = run("apply_one_directive.py", "--mask", m, "--marker", "Header", "--target-id", "15")
        assert p.returncode == 0, p.stderr
        res = lire(m)
        assert b'noms="codeniv;Header"' in res and res.count(b"\r\n") == avant.count(b"\r\n")
        assert b"\xe9" in res and b"\xc3" not in res and res.count(b"\xe9") == avant.count(b"\xe9"), "accents"
        # deja present, meme avec une autre casse : rien
        p = run("apply_one_directive.py", "--mask", m, "--marker", "HEADER", "--target-id", "15")
        assert "deja present" in p.stdout and lire(m) == res
        # objet sans `noms` : la ligne est creee avant `id=`
        p = run("apply_one_directive.py", "--mask", m, "--marker", "Header", "--target-id", "18")
        assert p.returncode == 0, p.stderr
        assert b'   noms="Header"\r\n   id=18\r\n' in lire(m), lire(m)[-900:]
        # id inconnu : erreur nette
        p = run("apply_one_directive.py", "--mask", m, "--marker", "Header", "--target-id", "999")
        assert p.returncode != 0 and "introuvable" in p.stderr


@cas("6. cadre : structure du standard, boite englobante + marge, insere avant le 1er objet, id et dernier_id")
def t_cadre():
    with Tmp() as r:
        m = ecrire(os.path.join(r, "zoom.dhsf"), masque())
        avant = lire(m)
        p = run("apply_one_directive.py", "--mask", m, "--page", "11", "--cadre", "sfkalign", "--ids", "14,15,16")
        assert p.returncode == 0, p.stderr
        txt = lire(m).decode("cp1252")
        bloc = (" [cadre]\r\n  [presentation]\r\n   position=78,8\r\n   taille=13,214\r\n"
                "   noms=\"SFKALIGN\"\r\n   id=%d\r\n   wstyle=\"STD\"\r\n  [param_cadre]\r\n   epaisseur=0\r\n"
                "   wnom_couleurcadre=\"TRAIT_SIMPLE_NOIR\"\r\n   wnom_couleurfond=\"TRANS\"\r\n")
        gid = max(max(ids_du_masque(avant)), 60) + 1  # 60 = dernier_id : un id deja alloue n'est pas rendu
        assert (bloc % gid) in txt, txt
        # insere juste avant le premier objet englobe (l'obj_texte 14)
        assert (bloc % gid) + " [obj_texte]\r\n  [presentation]\r\n   position=80,10" in txt
        assert "dernier_id=%d" % gid in txt, "dernier_id doit suivre le nouvel id"
        assert lire(m).count(b"\r\n") == avant.count(b"\r\n") + 11 and b"\n" not in lire(m).replace(b"\r\n", b"")
        # erreurs d'usage : exit != 0 et message, pas de trace
        for args, mot in ((["--page", "11", "--cadre", "SFKBOF", "--ids", "14"], "invalide"),
                          (["--cadre", "SFKALIGN", "--ids", "14"], "--page"),
                          (["--page", "11", "--cadre", "SFKALIGN", "--ids", "999"], "absents"),
                          (["--page", "99", "--cadre", "SFKALIGN", "--ids", "14"], "introuvable")):
            q = run("apply_one_directive.py", "--mask", m, *args)
            assert q.returncode != 0 and mot in q.stderr and "Traceback" not in q.stderr, (args, q.stderr)


@cas("7. l'id d'un nouveau cadre est libre, meme si un objet IMBRIQUE porte deja max+1")
def t_id_libre():
    with Tmp() as r:
        # objets de page : max 30 ; objet imbrique (colonne de tableau) : 31 ; dernier_id : 31
        m = ecrire(os.path.join(r, "zoom.dhsf"), masque(dernier_id=31, ids_imbriques=(31, 11)))
        avant = lire(m)
        p = run("apply_one_directive.py", "--mask", m, "--page", "11", "--cadre", "SFKALIGN", "--ids", "14,15,16")
        assert p.returncode == 0, p.stderr
        ids = ids_du_masque(lire(m))
        assert len(ids) == len(set(ids)), "identifiant en double : %s" % sorted(i for i in ids if ids.count(i) > 1)
        assert max(ids) > max(ids_du_masque(avant))


@cas("8. garde-fous : PRINCIPALE_DIV_ONE refuse sur un champ de fiche ; cadre pose deux fois ; tableau_diva")
def t_garde_fous():
    with Tmp() as r:
        m = ecrire(os.path.join(r, "zoom.dhsf"), masque())
        avant = lire(m)
        # champ de fiche (id 15) : refuse, sauf --force ; colonne de liste (id 10) : accepte
        p = run("apply_one_directive.py", "--mask", m, "--marker", "PRINCIPALE_DIV_ONE", "--target-id", "15")
        assert p.returncode != 0 and "champ_tableau" in p.stderr and lire(m) == avant, (p.stdout, p.stderr)
        p = run("apply_one_directive.py", "--mask", m, "--marker", "PRINCIPALE_DIV_ONE", "--target-id", "10")
        assert p.returncode == 0, p.stderr
        assert b'noms="PRINCIPALE_DIV_ONE"' in lire(m)
        p = run("apply_one_directive.py", "--mask", m, "--marker", "PRINCIPALE_DIV_ONE", "--target-id", "15", "--force")
        assert p.returncode == 0, p.stderr
        # le meme cadre deux fois : la seconde est ignoree
        args = ["--mask", m, "--page", "12", "--cadre", "SFKPOSITIONLEFT", "--ids", "19"]
        assert run("apply_one_directive.py", *args).returncode == 0
        une_fois = lire(m)
        p = run("apply_one_directive.py", *args)
        assert p.returncode == 0 and "deja present" in p.stdout and lire(m) == une_fois, p.stdout
        assert une_fois.count(b'noms="SFKPOSITIONLEFT"') == 1
        # un autre mot-cle sur les memes objets reste possible
        assert run("apply_one_directive.py", "--mask", m, "--page", "12", "--cadre", "SFKALIGN", "--ids", "19").returncode == 0
        # tableau_diva : une seule occurrence dans le standard, ailleurs que dans [presentation]
        q = run("apply_one_directive.py", "--mask", m, "--marker", "tableau_diva", "--target-id", "10")
        assert q.returncode != 0 and "une seule occurrence" in q.stderr, q.stderr


@cas("9. usage : exactement un mode, arguments obligatoires, masque illisible")
def t_usage():
    with Tmp() as r:
        m = ecrire(os.path.join(r, "zoom.dhsf"), masque())
        for args in ([], ["--mask", m], ["--mask", m, "--cadre", "SFKALIGN", "--marker", "Header"],
                     ["--mask", m, "--marker", "Header"]):
            p = run("apply_one_directive.py", *args)
            assert p.returncode != 0 and "Traceback" not in p.stderr, (args, p.stderr)
        p = run("audit_one.py", os.path.join(r, "absent.dhsf"))
        assert p.returncode != 0


@cas("10. un masque se relit : ce que le plan applique, l'audit le voit")
def t_boucle():
    with Tmp() as r:
        m = ecrire(os.path.join(r, "zoom.dhsf"), masque())
        plan = run("plan_one.py", m).stdout
        n = 0
        for l in plan.splitlines():
            mt = re.match(r'^py ".*apply_one_directive.py" (.*)$', l.split("   #")[0])
            if mt:
                args = re.findall(r'"[^"]*"|\S+', mt.group(1))
                args = [a.strip('"') for a in args]
                p = run("apply_one_directive.py", *args)
                assert p.returncode == 0, (l, p.stderr)
                n += 1
        assert n == 3, (n, plan)  # 1 marqueur + 2 cadres (14,15,16 et 21,22,23)
        j = json.loads(run("audit_one.py", m, "--json").stdout)
        assert (j["n_cadres_sfk"], j["n_marqueurs"]) == (2, 1), j
        ids = ids_du_masque(lire(m))
        assert len(ids) == len(set(ids)), "identifiant en double apres application du plan"


@cas("11. le masque ressort identique a l'octet, aux insertions pres (CP1252, CRLF, accents)")
def t_octets():
    import difflib
    with Tmp() as r:
        m = ecrire(os.path.join(r, "zoom.dhsf"), masque())
        avant = lire(m)
        for args in (["--marker", "Header", "--target-id", "15"],
                     ["--page", "11", "--cadre", "SFKALIGN", "--ids", "14,15,16"],
                     ["--page", "12", "--cadre", "SFKPOSITIONLEFT", "--ids", "19"]):
            assert run("apply_one_directive.py", "--mask", m, *args).returncode == 0
        apres = lire(m)
        assert apres.count(b"\xe9") == avant.count(b"\xe9") and b"\xc3" not in apres and b"\xef\xbf\xbd" not in apres
        assert b"\n" not in apres.replace(b"\r\n", b"")
        ops = [o for o in difflib.SequenceMatcher(None, avant.decode("cp1252"), apres.decode("cp1252"),
                                                  autojunk=False).get_opcodes() if o[0] != "equal"]
        # tout est insertion, sauf le chiffre de `dernier_id` qui suit les nouveaux ids
        assert sorted(o[0] for o in ops) == ["insert", "insert", "insert", "replace"], [o[0] for o in ops]
        assert "dernier_id=62" in apres.decode("cp1252")


@cas("12. cadre autour d'un objet qui en contient d'autres (tableau) : sa propre geometrie, pas celle de sa derniere colonne")
def t_objet_conteneur():
    # Mesure sur les masques reels (X.13 + projet) : l'ancien analyseur donnait a un conteneur la
    # position et l'id de son DERNIER objet imbrique -- 5779 objets (tableau, groupe_radio,
    # grille_wpf) dans 2244 masques sur 2762. C'est exactement ce qu'on encadre en SFKMATRICE.
    with Tmp() as r:
        m = ecrire(os.path.join(r, "zoom.dhsf"), masque())
        p = run("apply_one_directive.py", "--mask", m, "--page", "3", "--cadre", "SFKMATRICE", "--ids", "30")
        assert p.returncode == 0, p.stderr
        txt = lire(m).decode("cp1252")
        assert "   position=48,3\r\n   taille=84,304\r\n   noms=\"SFKMATRICE\"\r\n" in txt, txt
        # une colonne imbriquee reste adressable comme cible d'un marqueur, pas d'un cadre de page
        q = run("apply_one_directive.py", "--mask", m, "--page", "3", "--cadre", "SFKALIGN", "--ids", "10")
        assert q.returncode != 0 and "absents" in q.stderr, q.stderr


@cas("13. zoom ou pas : plan et audit s'arretent sur un snapshot `_base` et un masque qui n'est pas un zoom")
def t_zoom_ou_pas():
    with Tmp() as r:
        sans_type = masque().replace(" type_masque=2" + CRLF, "")
        m = ecrire(os.path.join(r, "ecran.dhsf"), sans_type)
        p = run("plan_one.py", m)
        assert "type_masque" in p.stdout and "apply_one_directive" not in p.stdout, p.stdout
        base = ecrire(os.path.join(r, "gtez053_sql_base.dhsf"), masque())
        p = run("plan_one.py", base)
        assert "snapshot" in p.stdout and "apply_one_directive" not in p.stdout, p.stdout
        # l'audit, lui, reste un constat : il avertit mais audite
        a = run("audit_one.py", m)
        assert a.returncode == 0 and "type_masque" in a.stdout and "Verdict" in a.stdout, a.stdout
        # surcharge probable (suffixe u) sans _base voisin : le plan avertit, sans s'arreter
        s = ecrire(os.path.join(r, "gtez076_sqlu.dhsf"), masque())
        q = run("plan_one.py", s)
        assert "ATTENTION" in q.stdout and "_base" in q.stdout and "apply_one_directive" in q.stdout, q.stdout


@cas("14. audit d'une surcharge : colonnes de tableau, textes et groupes ajoutes ; seuls les objets de page sont cadrables")
def t_audit_ajouts():
    with Tmp() as r:
        base = masque()
        sur = base.replace(" [obj_texte]\r\n  [presentation]\r\n   position=95,10\r\n   taille=9,60\r\n   id=17",
                           " [obj_texte]\r\n  [presentation]\r\n   position=140,10\r\n   taille=9,60\r\n   id=79\r\n"
                           " [champ]\r\n  [presentation]\r\n   position=150,10\r\n   taille=9,60\r\n   id=77\r\n"
                           "  [description]\r\n   donnee=miarboniv,zonespe,miarboniv\r\n"
                           " [obj_texte]\r\n  [presentation]\r\n   position=95,10\r\n   taille=9,60\r\n   id=17")
        sur = sur.replace("  [champ_tableau]\r\n   [presentation]\r\n    position=60,125",
                          "  [case_a_cocher_tableau]\r\n   [presentation]\r\n    position=60,230\r\n    taille=8,20\r\n    id=85\r\n"
                          "  [champ_tableau]\r\n   [presentation]\r\n    position=60,125")
        ecrire(os.path.join(r, "zoom_base.dhsf"), base)
        m = ecrire(os.path.join(r, "zoomu.dhsf"), sur)
        j = json.loads(run("audit_one.py", m, "--json").stdout)
        ajouts = {a["id"]: a for a in j["champs_ajoutes"]}
        assert sorted(ajouts) == [77, 79, 85], sorted(ajouts)
        assert ajouts[85]["type"] == "case_a_cocher_tableau" and ajouts[85].get("imbrique") is True, ajouts[85]
        assert not ajouts[77].get("imbrique") and not ajouts[79].get("imbrique")
        txt = run("audit_one.py", m).stdout
        assert "--ids 77,79" in txt and "85" not in txt.split("--ids")[-1], txt


@cas("15. --id explicite : refuse s'il est deja pris (jamais deux objets avec le meme id)")
def t_id_explicite():
    with Tmp() as r:
        m = ecrire(os.path.join(r, "zoom.dhsf"), masque())
        avant = lire(m)
        p = run("apply_one_directive.py", "--mask", m, "--page", "11", "--cadre", "SFKMATRICE", "--ids", "14", "--id", "17")
        assert p.returncode != 0 and "deja" in p.stderr and lire(m) == avant, (p.stdout, p.stderr)
        p = run("apply_one_directive.py", "--mask", m, "--page", "11", "--cadre", "SFKMATRICE", "--ids", "14", "--id", "777")
        assert p.returncode == 0 and b"id=777" in lire(m), p.stderr
        assert "dernier_id=777" in lire(m).decode("cp1252")


@cas("16. Header : champ seulement (pas un texte ni un groupe) ; un id present deux fois dans le masque est refuse")
def t_header_et_id_ambigu():
    with Tmp() as r:
        m = ecrire(os.path.join(r, "zoom.dhsf"), masque())
        avant = lire(m)
        for cible in ("14", "19"):  # obj_texte, groupbox
            p = run("apply_one_directive.py", "--mask", m, "--marker", "Header", "--target-id", cible)
            assert p.returncode != 0 and "Header" in p.stderr and lire(m) == avant, (cible, p.stderr)
        assert run("apply_one_directive.py", "--mask", m, "--marker", "Header", "--target-id", "14", "--force").returncode == 0
        # id present deux fois (masque d'origine abime) : on ne devine pas lequel marquer
        dup = ecrire(os.path.join(r, "dup.dhsf"), masque().replace("   id=18" + CRLF, "   id=15" + CRLF))
        avant = lire(dup)
        p = run("apply_one_directive.py", "--mask", dup, "--marker", "Header", "--target-id", "15")
        assert p.returncode != 0 and "plusieurs" in p.stderr and lire(dup) == avant, (p.stdout, p.stderr)


@cas("17. fichier en LF : le cadre est ecrit en LF, pas de fins de ligne melangees")
def t_fichier_lf():
    with Tmp() as r:
        lf = masque().replace(CRLF, "\n")
        m = ecrire(os.path.join(r, "zoom.dhsf"), lf)
        p = run("apply_one_directive.py", "--mask", m, "--page", "11", "--cadre", "SFKALIGN", "--ids", "14,15,16")
        assert p.returncode == 0, p.stderr
        res = lire(m)
        assert b"\r" not in res and b"SFKALIGN" in res, "fins de ligne melangees"


@cas("18. fichier absent ou octet indefini en CP1252 : message net, exit != 0, jamais une trace Python, rien d'ecrit")
def t_erreurs_de_lecture():
    with Tmp() as r:
        absent = os.path.join(r, "absent.dhsf")
        for script, args in (("audit_one.py", [absent]), ("plan_one.py", [absent]),
                             ("apply_one_directive.py", ["--mask", absent, "--marker", "Header", "--target-id", "1"])):
            p = run(script, *args)
            assert p.returncode != 0 and "Traceback" not in p.stderr and p.stderr.strip(), (script, p.stderr)
        bizarre = ecrire(os.path.join(r, "z.dhsf"), masque())
        with io.open(bizarre, "ab") as f:
            f.write(b"; octet indefini en CP1252 : \x81\r\n")
        avant = lire(bizarre)
        p = run("apply_one_directive.py", "--mask", bizarre, "--marker", "Header", "--target-id", "15")
        assert p.returncode != 0 and "Traceback" not in p.stderr and "CP1252" in p.stderr and lire(bizarre) == avant, p.stderr


def objet(typ, ident, lig, col, h, w, donnee=None, texte=None, indice=None):
    t = " [%s]\n  [presentation]\n   position=%d,%d\n   taille=%d,%d\n   id=%d\n   wstyle=\"STD\"\n" % (typ, lig, col, h, w, ident)
    if donnee:
        t += "  [description]\n   donnee=t,%s,t%s\n" % (donnee, "" if indice is None else ",%d" % indice)
    if texte is not None:
        t += "  [%s]\n   texte=\"%s\"\n" % ("param_groupbox" if typ == "groupbox" else "texte", texte)
    return t


def masque_lignes():
    """Les deux formes rencontrees sur un zoom reel (miez_artcat_sql, projet X.2b) :
    p11 : intitule decale d'un point sous ses champs (45 / 44), et ligne dont le code est un point
          au-dessus de son intitule et de son libelle (56 / 57) ;
    p12 : deux groupes cote a cote, une meme hauteur de ligne dans chacun."""
    t = (";>xwin4obj                              7.0       20140319163800\n[masque]\n libelle=\"Lignes\"\n"
         " type_masque=2\n dernier_id=200\n[defaut]\n [aide_page]\n  aide=0\n[page]\n numero=11\n")
    t += objet("groupbox", 120, 18, 1, 277, 318, texte="")
    t += objet("champ", 107, 44, 57, 9, 107, donnee="ref")
    t += objet("champ", 105, 44, 167, 9, 144, donnee="article_des")
    t += objet("obj_texte", 101, 45, 8, 9, 47, texte="Reference")
    t += objet("champ", 111, 56, 57, 9, 37, donnee="sref1")
    t += objet("obj_texte", 102, 57, 8, 9, 47, texte="Sous-reference 1")
    t += objet("champ", 108, 57, 99, 9, 154, donnee="sousref1_lib")
    t += objet("champ", 114, 103, 57, 9, 37, donnee="numpage")
    t += objet("obj_texte", 104, 104, 8, 9, 41, texte="Numero de page")
    t += "[page]\n numero=12\n"
    t += objet("groupbox", 14, 30, 1, 80, 280, texte="")  # englobe les deux : c'est le plus interne qui compte
    t += objet("groupbox", 15, 40, 5, 60, 131, texte="Gauche")
    t += objet("groupbox", 16, 40, 144, 60, 131, texte="Droite")
    t += objet("obj_texte", 10, 56, 10, 9, 16, texte="Par")
    t += objet("champ", 19, 56, 27, 9, 74, donnee="usercr")
    t += objet("obj_texte", 13, 56, 149, 9, 16, texte="Par")
    t += objet("champ", 20, 56, 166, 9, 74, donnee="usermo")
    t += objet("champ", 21, 68, 10, 9, 40, donnee="a1")
    t += objet("champ", 22, 68, 60, 9, 60, donnee="a1_lib")
    t += objet("champ", 23, 68, 149, 9, 40, donnee="b1")
    t += objet("champ", 24, 68, 199, 9, 60, donnee="b1_lib")
    return t.replace("\n", "\r\n")


@cas("19. lignes : decalage d'un point tolere (intitule compris), une ligne ne traverse jamais deux groupes")
def t_lignes_et_groupes():
    with Tmp() as r:
        m = ecrire(os.path.join(r, "lignes.dhsf"), masque_lignes())
        p = run("plan_one.py", m)
        assert p.returncode == 0, p.stderr
        cadres = [set(map(int, re.search(r"--ids ([\d,]+)", l).group(1).split(",")))
                  for l in p.stdout.splitlines() if l.startswith("py ") and "SFKALIGN" in l]
        # p11 : l'intitule fait partie de sa ligne, meme decale d'un point ; la ligne n'est pas coupee en deux
        assert {101, 107, 105} in cadres, (cadres, p.stdout)
        assert {102, 111, 108} in cadres, (cadres, p.stdout)
        # intitule + un seul champ : pas de cadre
        assert not any(c & {104, 114} for c in cadres), cadres
        # p12 : un cadre par groupe, jamais un cadre a cheval sur les deux
        assert {21, 22} in cadres and {23, 24} in cadres, (cadres, p.stdout)
        assert not any(c & {21, 22} and c & {23, 24} for c in cadres), cadres
        # "Par" + un champ dans chaque groupe : un seul champ par groupe, donc rien
        assert not any(c & {10, 19, 13, 20} for c in cadres), cadres
        assert len(cadres) == 4, cadres


def masque_matrices():
    """p11 : la grille d'un zoom reel (miezetb_sql, projet X.2b) -- 3 lignes de 6 objets, memes colonnes,
          champs indices par ligne -- puis 3 lignes empilees code + libelle NON indicees ;
    p12 : une grille de 2 lignes indicees avec sa ligne d'en-tetes de colonnes au-dessus, puis une
          grille dont le cadre engloberait un bouton etranger."""
    t = (";>xwin4obj                              7.0       20140319163800\n[masque]\n libelle=\"Grilles\"\n"
         " type_masque=2\n dernier_id=700\n[defaut]\n [aide_page]\n  aide=0\n[page]\n numero=11\n")
    t += objet("groupbox", 300, 190, 5, 100, 470, texte="Calcul")
    for k, lig in ((1, 210), (2, 222), (3, 234)):
        b = 300 + 10 * k
        t += objet("obj_texte", b + 1, lig, 13, 9, 20, texte="Cout %d" % k)
        t += objet("champ", b + 2, lig, 38, 9, 74, donnee="nomcout", indice=k)
        t += objet("case_a_cocher", b + 3, lig, 128, 9, 111, donnee="calcul", indice=k)
        t += objet("obj_texte", b + 4, lig, 253, 9, 128, texte="Sous-gamme")
        t += objet("champ", b + 5, lig, 383, 9, 32, donnee="sgam1", indice=k)
        t += objet("champ", b + 6, lig, 418, 9, 32, donnee="sgam2", indice=k)
    t += objet("groupbox", 400, 300, 5, 60, 470, texte="Blocages")
    for k, lig in ((1, 315), (2, 327), (3, 339)):
        b = 400 + 10 * k
        t += objet("obj_texte", b + 1, lig, 10, 9, 60, texte="Blocage %d" % k)
        t += objet("champ", b + 2, lig, 75, 9, 40, donnee="blcode%d" % k)
        t += objet("champ", b + 3, lig, 120, 9, 100, donnee="blcode%d_lib" % k)
    t += "[page]\n numero=12\n"
    t += objet("groupbox", 500, 20, 5, 80, 300, texte="Tarifs")
    t += objet("obj_texte", 501, 35, 60, 9, 40, texte="Qte")
    t += objet("obj_texte", 502, 35, 110, 9, 40, texte="Prix")
    for k, lig in ((1, 47), (2, 59)):
        b = 500 + 10 * k
        t += objet("obj_texte", b + 1, lig, 10, 9, 40, texte="Palier %d" % k)
        # colonne decalee de 2 points sur la 2e ligne : la moulinette tolere une petite marge
        t += objet("champ", b + 2, lig, 60 + 2 * (k - 1), 9, 40, donnee="qte", indice=k)
        t += objet("champ", b + 3, lig, 110, 9, 40, donnee="prix", indice=k)
    t += objet("groupbox", 600, 110, 5, 60, 300, texte="Grille et bouton")
    for k, lig in ((1, 125), (2, 140)):
        b = 600 + 10 * k
        t += objet("obj_texte", b + 1, lig, 10, 9, 40, texte="Ligne %d" % k)
        t += objet("champ", b + 2, lig, 60, 9, 40, donnee="val", indice=k)
        t += objet("champ", b + 3, lig, 110, 9, 40, donnee="val2", indice=k)
    t += objet("bouton_graphique", 650, 135, 102, 4, 6)  # entre les deux lignes, dans l'emprise de la grille
    t += "[page]\n numero=13\n"
    # 5 colonnes NON indicees, sous un titre plus large que la grille (ce n'est pas une ligne d'en-tetes)
    t += objet("groupbox", 700, 20, 5, 60, 470, texte="Sans indice")
    t += objet("obj_texte", 701, 28, 5, 9, 460, texte="Titre de section")
    for k, lig in ((1, 40), (2, 52)):
        b = 700 + 10 * k
        t += objet("obj_texte", b + 1, lig, 20, 9, 40, texte="L%d" % k)
        for c, col in enumerate((80, 140, 200, 260)):
            t += objet("champ", b + 2 + c, lig, col, 9, 40, donnee="c%dl%d" % (c, k))
    # grille indicee, avec un texte dans son emprise mais trop haut pour etre sa ligne d'en-tetes
    t += objet("groupbox", 800, 100, 5, 70, 300, texte="Ecart")
    t += objet("obj_texte", 801, 105, 60, 9, 40, texte="Loin")
    for k, lig in ((1, 135), (2, 147)):
        b = 800 + 10 * k
        t += objet("obj_texte", b + 1, lig, 10, 9, 40, texte="E%d" % k)
        t += objet("champ", b + 2, lig, 60, 9, 40, donnee="e", indice=k)
        t += objet("champ", b + 3, lig, 110, 9, 40, donnee="f", indice=k)
    # deux lignes indicees aux memes colonnes mais pas aux memes types d'objets : pas une grille
    t += objet("groupbox", 900, 190, 5, 50, 300, texte="Types")
    t += objet("obj_texte", 911, 200, 10, 9, 40, texte="T1")
    t += objet("champ", 912, 200, 60, 9, 40, donnee="g", indice=1)
    t += objet("champ", 913, 200, 110, 9, 40, donnee="h", indice=1)
    t += objet("obj_texte", 921, 212, 10, 9, 40, texte="T2")
    t += objet("case_a_cocher", 922, 212, 60, 9, 40, donnee="g", indice=2)
    t += objet("champ", 923, 212, 110, 9, 40, donnee="h", indice=2)
    # des lignes de textes seuls, meme nombreuses : pas une grille (aucun champ)
    t += objet("groupbox", 950, 250, 5, 40, 470, texte="Textes")
    for k, lig in ((1, 260), (2, 272)):
        for c, col in enumerate((20, 80, 140, 200, 260)):
            t += objet("obj_texte", 950 + 10 * k + c, lig, col, 9, 40, texte="X")
    # la ligne juste au-dessus porte un champ : ce n'est pas une ligne d'en-tetes
    t += objet("groupbox", 1000, 300, 5, 60, 300, texte="Champ au-dessus")
    t += objet("obj_texte", 1001, 310, 10, 9, 40, texte="Code")
    t += objet("champ", 1002, 310, 60, 9, 40, donnee="z")
    for k, lig in ((1, 322), (2, 334)):
        b = 1000 + 10 * k
        t += objet("obj_texte", b + 1, lig, 10, 9, 40, texte="M%d" % k)
        t += objet("champ", b + 2, lig, 60, 9, 40, donnee="m", indice=k)
        t += objet("champ", b + 3, lig, 110, 9, 40, donnee="n", indice=k)
    # le meme champ sur chaque ligne, mais toujours avec l'indice 1 : rien ne varie d'une ligne a l'autre
    t += objet("groupbox", 1100, 370, 5, 50, 300, texte="Meme indice")
    for k, lig in ((1, 380), (2, 392)):
        b = 1100 + 10 * k
        t += objet("obj_texte", b + 1, lig, 10, 9, 40, texte="P%d" % k)
        t += objet("champ", b + 2, lig, 60, 9, 40, donnee="p", indice=1)
        t += objet("champ", b + 3, lig, 110, 9, 40, donnee="q%d" % k, indice=1)
    # intitule + UN champ indice par ligne (miezetb_sql p12, tolerances) : un formulaire, pas une grille
    t += objet("groupbox", 1200, 430, 5, 50, 300, texte="Un champ")
    for k, lig in ((1, 440), (2, 452), (3, 464)):
        t += objet("obj_texte", 1200 + 10 * k + 1, lig, 10, 9, 60, texte="Mode %d" % k)
        t += objet("champ", 1200 + 10 * k + 2, lig, 84, 9, 43, donnee="tolquot", indice=k + 1)
    # l'indice n'est que sur une partie des lignes (miezetb_sql p15) : des lignes, pas une grille
    t += objet("groupbox", 1300, 490, 5, 50, 300, texte="Indice partiel")
    for k, lig in ((1, 500), (2, 512), (3, 524)):
        b = 1300 + 10 * k
        t += objet("obj_texte", b + 1, lig, 10, 9, 40, texte="R%d" % k)
        if k < 3:
            t += objet("champ", b + 2, lig, 60, 9, 40, donnee="modele", indice=k)
        else:
            t += objet("champ", b + 2, lig, 60, 9, 40, donnee="nature")
        t += objet("champ", b + 3, lig, 110, 9, 40, donnee="lib%d" % k)
    return t.replace("\n", "\r\n")


@cas("20. grille (lignes identiques empilees, > 4 objets ou champs indices) -> un SFKMATRICE, en-tetes compris")
def t_matrices():
    with Tmp() as r:
        m = ecrire(os.path.join(r, "grilles.dhsf"), masque_matrices())
        p = run("plan_one.py", m)
        assert p.returncode == 0, p.stderr

        def cadres(mot):
            return [set(map(int, re.search(r"--ids ([\d,]+)", l).group(1).split(",")))
                    for l in p.stdout.splitlines() if l.startswith("py ") and "--cadre " + mot in l]
        mats, aligns = cadres("SFKMATRICE"), cadres("SFKALIGN")
        grille = {b + i for b in (310, 320, 330) for i in range(1, 7)}
        # la grille de 6 colonnes : un seul cadre, toutes ses cellules, et plus de ligne ecartee "6 objets"
        assert grille in mats, (mats, p.stdout)
        assert not any(c & grille for c in aligns) and "6 objets sur la ligne" not in p.stdout, p.stdout
        # des lignes code + libelle empilees mais NON indicees restent des lignes : le standard les aligne
        # aussi souvent qu'il les met en matrice (98 / 73), le plan ne tranche pas pour une matrice
        for k in (1, 2, 3):
            assert {400 + 10 * k + 1, 400 + 10 * k + 2, 400 + 10 * k + 3} in aligns, (aligns, p.stdout)
        assert not any(c & set(range(411, 434)) for c in mats), mats
        # grille indicee de 4 objets ou moins, avec sa ligne d'en-tetes juste au-dessus : en-tetes compris
        assert {501, 502, 511, 512, 513, 521, 522, 523} in mats, (mats, p.stdout)
        assert not any(c & {511, 512, 513, 521, 522, 523} for c in aligns), aligns
        # un cadre de grille qui engloberait un objet etranger (le bouton 650) n'est pas propose
        assert not any(c & {611, 612, 613, 621, 622, 623} for c in mats), mats
        assert "SFKMATRICE non propose" in p.stdout and "650" in p.stdout, p.stdout
        # plus de 4 objets par ligne suffit, sans indice ; le titre plus large n'est pas un en-tete
        sans_indice = {700 + 10 * k + i for k in (1, 2) for i in range(1, 6)}
        assert sans_indice in mats, (mats, p.stdout)
        # le texte trop haut n'est pas une ligne d'en-tetes
        assert {811, 812, 813, 821, 822, 823} in mats, (mats, p.stdout)
        # types differents d'une ligne a l'autre, ou textes seuls : pas de grille
        assert not any(c & {911, 912, 913, 921, 922, 923} for c in mats), mats
        assert not any(c & set(range(960, 976)) for c in mats), mats
        # une ligne au-dessus qui porte un champ n'entre pas dans le cadre de la grille
        assert {1011, 1012, 1013, 1021, 1022, 1023} in mats, (mats, p.stdout)
        # le meme indice partout ne fait pas une grille : ce sont des lignes
        assert not any(c & {1111, 1112, 1113, 1121, 1122, 1123} for c in mats), mats
        assert {1111, 1112, 1113} in aligns and {1121, 1122, 1123} in aligns, aligns
        # un seul champ par ligne : le standard n'en fait une matrice que 4 fois sur 61
        assert not any(c & set(range(1211, 1233)) for c in mats), mats
        # indice sur une partie des lignes seulement : ambigu dans le standard (14 / 10), on garde les lignes
        assert not any(c & set(range(1311, 1334)) for c in mats), mats
        assert {1311, 1312, 1313} in aligns and {1331, 1332, 1333} in aligns, aligns
        assert len(mats) == 5, mats


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = 0
    for titre, fn in CAS:
        try:
            fn()
            print("OK   %s" % titre)
        except Exception:
            echecs += 1
            print("FAIL %s" % titre)
            traceback.print_exc()
    print("\n%d cas, %d en echec" % (len(CAS), echecs))
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
