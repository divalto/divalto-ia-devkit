#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`dhsp_add_fk.py` -- il s'execute, et son verdict vient d'une relecture.

Le script ne s'executait plus du tout : l'appel a la sauvegarde avant reecriture
(`sauvegarder_avant_ecriture`) avait ete ajoute, dans le meme commit que celui de
`manipulating-dhsf-screens/scripts/dhsf_add_fk.py`, sans la fonction ni l'import qui la
definit. Resultat : une `NameError` a chaque lancement reel, fichier intact -- et aucun
test ne le voyait, ce skill n'en avait pas. Le cas 1 le garde.

Il ecrivait ensuite sans relire et sortait en 0 sans condition. Les cas 3 et 4 font
mentir l'ecriture de l'EXTERIEUR (un pilote remplace `open` et `io.open` pendant
l'execution) et exigent `success: false` : une ecriture tronquee, puis une ecriture de
MEME TAILLE dont un octet change -- la seconde n'est vue que si la relecture compare le
fichier relu a l'intention octet pour octet, pas seulement sa taille.

Le module de controle d'une cible se LIT dans les sources (`--search-dir`) : un dossier de modules
FABRIQUE (petits `.dhsp` ISO-8859-1, dossier `modules/`) sert aux cas 1 a 12 -- le script ne connait
plus aucune table de cibles. Le cas 7 garde un module qui ne suit pas `Gttmchk<cible>` : la
comptabilite (`c3` en minuscules -> `cctmchkc3.dhop`, jamais `Gttmchkc3`) et la caisse
(`pvtmchkpar.dhop`) ; une cible qu'aucun module ne porte (C6, C7, C9 -- un `cctmchkc6` range dans un
sous-dossier n'est pas lu) ne recoit ni Module ni appel (le compilateur refuse Find_C6), et la sortie
le dit une fois, en nommant la cible et le dossier lu.
Le cas 8 garde les deux limites du module cible que la sortie signale aussi : pas de fonction de
libelle (une fonction commentee ou d'un autre nom ne compte pas : la procedure `_Lib` laisse le libelle
a blanc, jamais un appel inexistant), et une recherche dont plusieurs parametres n'ont pas de valeur
par defaut (en-tete sur deux lignes).
Le cas 9 : une cible dont le module n'a aucune recherche publique (T108) -- aucun appel inexistant, la
sortie le dit.
Le cas 10 : `C3REV` -> `cctmchkc3rev.dhop` ; une cible inexistante (T999) -> ni Module ni appel, un
avertissement ; une entite du specifique trouvee dans le second `--search-dir` ; le temoin T013 (sa
`Get_T013_lib` s'ecrit sans parentheses) sans avertissement.
Le cas 11 : `--fk` sans `--search-dir`, ou un `--search-dir` qui n'est pas un dossier : refus, code 2.
Le cas 12 : deux modules definissent la meme `Find_<cible>` -- le premier par ordre alphabetique, et
la sortie le dit.
Le cas 13 : `context=true` n'est ecrit que si la `Find_<cible>` lue porte un parametre `context`.
Le cas 14 : la regle de choix du module -- celui qui definit `Find_<cible>` l'emporte sur le premier par
ordre alphabetique ; un meme nom dans deux dossiers, seule la copie du premier dossier est lue.
Les cas 15 a 18 : les declarations `Module` existantes, lues sous toutes les formes du standard. Le script
ne lisait que `Module "x.dhop"` seul sur sa ligne (18 712 des 23 867 lignes `Module` des .dhsp du pack
X.13 p223a) : dans un fichier sans cette forme, aucun Module n'etait insere et les procedures l'etaient,
exit 0, sans un mot ; une cible deja declaree autrement etait declaree une seconde fois. Le cas 15 : chaque
forme, insertion apres la derniere declaration. Le cas 16 : la cible deja declaree sous une autre forme. Le
cas 17 : un fichier sans aucune declaration Module est refuse, intact. Le cas 18 : deux FK vers la meme cible.

Lancer :
    py binding-zoom-to-field/tests/test_dhsp_add_fk.py
"""
import ast
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
SCRIPT = os.path.join(SKILL, "scripts", "dhsp_add_fk.py")
# la relecture et la sauvegarde sont VENDOREES depuis cette copie (meme skill d'ecriture
# de masques) : le cas 6 exige qu'elles restent identiques
ORIGINAL = os.path.abspath(os.path.join(SKILL, "..", "manipulating-dhsf-screens", "scripts",
                                        "dhsf_modify.py"))

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


# Un Module Check minimal, de la forme de ceux du skill generating-objet-metier : une
# section d'imports Module, un Record sur la table source, une fonction ordinaire.
MCHK = """; Module Check RACECHIEN
Module   "gtpmficsql.dhop"
Module   "a5pmchk.dhop"
;*
Declaration_RaceChienSQL   RS_RaceChienSQL
Record GTFDD.dhsd RACECHIEN RACECHIEN_INIT
;*
Public function int Get_RACECHIEN_Key
beginf
	FReturn(RS_RaceChienSQL.RACECHIEN.RacCod)
endf
"""

PILOTE = '''
import builtins, io, os, runpy, sys

SCRIPT, CIBLE, MODE = sys.argv[1], sys.argv[2], sys.argv[3]
ARGS = sys.argv[4:]
CIBLE = os.path.normcase(os.path.abspath(CIBLE))
CRLF = bytes([13, 10])
_vrai_open = io.open


def _alterer(data):
    if MODE == "tronque_ligne":
        return data[:data.index(CRLF) + 2]
    if MODE == "meme_taille":
        # un octet change au milieu : la taille ne bouge pas
        i = len(data) // 2
        return data[:i] + (b"X" if data[i:i + 1] != b"X" else b"Y") + data[i + 1:]
    return data


class _EcritureQuiMent:
    def __init__(self, f):
        self._f = f

    def write(self, data):
        return self._f.write(_alterer(bytes(data)))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._f.close()
        return False

    def close(self):
        self._f.close()

    def __getattr__(self, nom):
        return getattr(self._f, nom)


def _open(fichier, mode="r", *a, **k):
    f = _vrai_open(fichier, mode, *a, **k)
    if (isinstance(fichier, (str, os.PathLike))
            and os.path.normcase(os.path.abspath(os.fspath(fichier))) == CIBLE
            and "w" in mode and "b" in mode):
        return _EcritureQuiMent(f)
    return f


builtins.open = _open
io.open = _open
sys.argv = [SCRIPT] + ARGS
runpy.run_path(SCRIPT, run_name="__main__")
'''

TMP = tempfile.mkdtemp(prefix="dhsp_add_fk_")
PILOTE_PY = os.path.join(TMP, "pilote.py")
io.open(PILOTE_PY, "w", encoding="utf-8", newline="").write(PILOTE)

# Les modules de controle fabriques : la forme des declarations du standard (parametres sans defaut lus
# sur les lignes qui suivent l'en-tete, `Get_T013_lib` sans parentheses), aux noms de cibles du standard.
MODULES = os.path.join(TMP, "modules")
SPECIFIQUE = os.path.join(TMP, "specifique")
FABRIQUES = {
    (MODULES, "cctmchkc3.dhsp"): [
        "Public function int Find_C3(&cpt, nonvide, context)", "1\tcpt\t\tA", "1\tnonvide\t\t1,0 = false",
        "1\tcontext\t\t1,0 = false\t; contexte", "beginf", "\tfreturn(0)", "endf",
        "Public function char Get_C3_Lib", "beginf", "\tfreturn(' ')", "endf"],
    (MODULES, "cctmchkc3rev.dhsp"): [
        "Public function int Find_c3rev(&cpt,etb ,allcolumns,context)", "1 \t\tCpt \t\t>CCFDD.dhsd Cpt",
        "1 \t\tEtb \t\t>CCFDD.dhsd Etb = ' '", "1\t\tallcolumns\t\t1,0 = false", "1\t\tcontext\t\t1,0 = false",
        "beginf", "\tfreturn(0)", "endf", "Public Function char Get_C3REV_Lib(cpt)", "beginf", "\tfreturn(' ')",
        "endf"],
    (MODULES, "gttmchkt013.dhsp"): [
        "Public function int Find_T013 (&Pay,allcolumns,context)", ";controle instance Pays",
        "1 \t\tPay \t\t\t\t>GTFDD.dhsd Pay", "1\t\tallcolumns\t\t1,0 = false",
        "1     context           1,0 = false    ; context true/false", "beginf", "\tfreturn(0)", "endf",
        "Public function char Get_T013_lib", "beginf", "\tfreturn(' ')", "endf"],
    (MODULES, "gttmchkt027.dhsp"): [
        "Public function int Find_T027(&blmod)", "1\tblmod\t\tA", "beginf", "\tfreturn(0)", "endf",
        ";Public function char Get_T027_Lib", "Public function char Get_T027_Libelle", "beginf", "\tfreturn(' ')",
        "endf"],
    (MODULES, "gttmchkt108.dhsp"): [
        "Function int Find_T108(&cod)", "1\tcod\t\tA", "beginf", "\tfreturn(0)", "endf"],
    (MODULES, "cctmchkc5.dhsp"): [
        "Public function int Find_C5(axeNo, axeL,", "\tnonVide, context)", "1\taxeNo\t\t1,0", "1\taxeL\t\tA",
        "1\tnonVide\t\t1,0", "1\tcontext\t\t1,0 = false", "beginf", "\tfreturn(0)", "endf",
        "Public function char Get_C5_Lib", "beginf", "\tfreturn(' ')", "endf"],
    (MODULES, "pvtmchkpar.dhsp"): [
        "Public function int Find_PAR(&caisse)", "1\tcaisse\t\tA", "beginf", "\tfreturn(0)", "endf",
        "Public function char Get_PAR_Lib", "beginf", "\tfreturn(' ')", "endf"],
    (MODULES, "aatmchkdbl.dhsp"): [
        "Public function int Find_DBL(&cod)", "1\tcod\t\tA", "beginf", "\tfreturn(0)", "endf",
        "Public function char Get_DBL_Lib", "beginf", "\tfreturn(' ')", "endf"],
    (MODULES, "zztmchkdbl.dhsp"): [
        "Public function int Find_DBL(&cod)", "1\tcod\t\tA", "beginf", "\tfreturn(0)", "endf"],
    (os.path.join(MODULES, "sous"), "cctmchkc6.dhsp"): [
        "Public function int Find_C6(&cpt)", "1\tcpt\t\tA", "beginf", "\tfreturn(0)", "endf"],
    (SPECIFIQUE, "gttmchkracmaitre.dhsp"): [
        "Public function int Find_RACMAITRE(&cod)", "1\tcod\t\tA", "beginf", "\tfreturn(0)", "endf",
        "Public function char Get_RACMAITRE_Lib", "beginf", "\tfreturn(' ')", "endf"],
    # une recherche sans parametre `context` (18 Find_ publiques du pack X.13 p223a sont ainsi)
    (MODULES, "gttmchksansctx.dhsp"): [
        "Public function int Find_SANSCTX(&cod, allcolumns)", "1\tcod\t\tA", "1\tallcolumns\t\t1,0 = false",
        "beginf", "\tfreturn(0)", "endf", "Public function char Get_SANSCTX_Lib", "beginf", "\tfreturn(' ')", "endf"],
    # deux noms pour la meme cible : le premier par ordre alphabetique n'a pas de Find_PREF publique
    (MODULES, "aatmchkpref.dhsp"): [
        "Function int Find_PREF(&cod)", "1\tcod\t\tA", "beginf", "\tfreturn(0)", "endf"],
    (MODULES, "bbtmchkpref.dhsp"): [
        "Public function int Find_PREF(&cod)", "1\tcod\t\tA", "beginf", "\tfreturn(0)", "endf",
        "Public function char Get_PREF_Lib", "beginf", "\tfreturn(' ')", "endf"],
    # le meme nom dans deux dossiers : seule la copie de modules/ porte une Find_DUP publique
    (MODULES, "gttmchkdup.dhsp"): [
        "Public function int Find_DUP(&cod)", "1\tcod\t\tA", "beginf", "\tfreturn(0)", "endf"],
    (SPECIFIQUE, "gttmchkdup.dhsp"): [
        "Public function char Get_DUP_Lib", "beginf", "\tfreturn(' ')", "endf"],
}
for (rep, nom), lignes in FABRIQUES.items():
    os.makedirs(rep, exist_ok=True)
    with open(os.path.join(rep, nom), "wb") as fh:
        fh.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))
SD = ["--search-dir", MODULES]
FK = ["--src-table", "RACECHIEN", "--fk", "RacPays:T013:9053"] + SD


def mchk(nom):
    p = os.path.join(TMP, nom)
    with open(p, "wb") as f:
        f.write(MCHK.replace("\n", "\r\n").encode("iso-8859-1"))
    return p


def decoder(r):
    out = r.stdout.decode("utf-8", "replace")
    try:
        return json.loads(out[out.index("{"):]) if "{" in out else None
    except Exception:
        return None


def lancer(p, *extra):
    r = subprocess.run([sys.executable, SCRIPT, "--path", p] + FK + list(extra),
                       capture_output=True)
    return r.returncode, decoder(r), r.stderr.decode("utf-8", "replace")


def detourner(p, mode):
    r = subprocess.run([sys.executable, PILOTE_PY, SCRIPT, p, mode, "--path", p] + FK,
                       capture_output=True, cwd=TMP)
    return r.returncode, decoder(r), r.stderr.decode("utf-8", "replace")


def contient(p, texte):
    return texte.encode("iso-8859-1") in io.open(p, "rb").read()


@cas("1. le script s'execute (il plantait sur une NameError) et rend `success: true`")
def cas1():
    p = mchk("nominal.dhsp")
    code, js, err = lancer(p)
    assert "NameError" not in err, "le script plante encore : %s" % err[-200:]
    assert code == 0 and js and js.get("success") is True, "code=%s %s" % (code, str(js)[:200])
    rel = js.get("relecture") or {}
    assert rel.get("conforme") is True and rel.get("octets") == os.path.getsize(p), rel
    assert contient(p, "Check_RACECHIEN_Field_RacPays") and contient(p, 'Module   "gttmchkt013.dhop"')


@cas("2. la sauvegarde precede la reecriture ; --no-backup la supprime")
def cas2():
    p = mchk("sauvegarde.dhsp")
    avant = io.open(p, "rb").read()
    code, js, err = lancer(p)
    sauvegarde = p + ".devkit.bak"
    assert code == 0 and os.path.isfile(sauvegarde) and io.open(sauvegarde, "rb").read() == avant, \
        "la sauvegarde <fichier>.devkit.bak doit porter la version d'avant"
    assert not os.path.exists(p + ".bak"), "une copie .bak du collaborateur n'est pas le nom du devkit"
    assert (js.get("relecture") or {}).get("sauvegarde"), js.get("relecture")
    q = mchk("sans_sauvegarde.dhsp")
    code, js, err = lancer(q, "--no-backup")
    assert code == 0 and not os.path.exists(q + ".devkit.bak"), "--no-backup ne doit pas creer de sauvegarde"


@cas("3. une ecriture tronquee rend `success: false`, exit 1")
def cas3():
    p = mchk("tronque.dhsp")
    code, js, err = detourner(p, "tronque_ligne")
    assert not contient(p, "Check_RACECHIEN_Field_RacPays"), "temoin : le pilote n'a rien altere"
    assert code == 1 and js and js.get("success") is False, "code=%s %s" % (code, str(js)[:200])


@cas("4. une ecriture de MEME TAILLE, un octet change : vue (fidelite octet pour octet)")
def cas4():
    p = mchk("meme_taille.dhsp")
    code, js, err = detourner(p, "meme_taille")
    assert code == 1 and js and js.get("success") is False, "code=%s %s" % (code, str(js)[:200])
    rel = js.get("relecture") or {}
    assert rel.get("octets") == os.path.getsize(p) and any(
        "pas celui qui devait" in e for e in rel.get("ecarts", [])), rel


@cas("5. relance avec la meme FK : rien n'est duplique (idempotence)")
def cas5():
    p = mchk("idempotent.dhsp")
    lancer(p, "--no-backup")
    code, js, err = lancer(p, "--no-backup")
    assert code == 0 and js.get("added_procs") == [] and \
        js.get("skipped_already_present") == ["Check_RACECHIEN_Field_RacPays"], str(js)[:300]
    assert io.open(p, "rb").read().count(b"Public function int Check_RACECHIEN_Field_RacPays(") == 1


@cas("6. la sauvegarde et la relecture vendorees restent celles de dhsf_modify.py")
def cas6():
    def signature_et_corps(n):
        corps = list(n.body)
        if corps and isinstance(corps[0], ast.Expr) and \
                isinstance(corps[0].value, ast.Constant) and isinstance(corps[0].value.value, str):
            corps = corps[1:]  # la docstring dit ou vit la copie : elle seule peut differer
        return "|".join([ast.dump(n.args), ast.dump(n.returns) if n.returns else ""]
                        + [ast.dump(s) for s in corps])

    def fonctions(chemin, noms):
        arbre = ast.parse(io.open(chemin, encoding="utf-8").read())
        return {n.name: signature_et_corps(n) for n in arbre.body
                if isinstance(n, ast.FunctionDef) and n.name in noms}
    noms = ("_cacher", "sauvegarder_avant_ecriture", "relire_ecriture", "avec_relecture")
    ici, la = fonctions(SCRIPT, noms), fonctions(ORIGINAL, noms)
    assert set(ici) == set(noms), "fonctions absentes du script : %s" % sorted(set(noms) - set(ici))
    divergent = sorted(n for n in noms if ici.get(n) != la.get(n))
    assert not divergent, "copies divergentes de dhsf_modify.py : %s" % divergent
    suffixe = lambda chemin: [l for l in io.open(chemin, encoding="utf-8").read().splitlines()
                              if l.startswith("SUFFIXE_SAUVEGARDE = ")]
    assert suffixe(SCRIPT) and suffixe(SCRIPT) == suffixe(ORIGINAL), "suffixe de sauvegarde divergent"


def ajouter(nom, *fks, sd=None):
    """(code, js, texte ecrit, stderr) : dhsp_add_fk.py sur un Module Check neuf, avec les --fk donnes."""
    p = mchk(nom)
    args = [a for fk in fks for a in ("--fk", fk)]
    r = subprocess.run([sys.executable, SCRIPT, "--path", p, "--src-table", "RACECHIEN", "--no-backup"] + args
                       + (SD if sd is None else sd), capture_output=True)
    return (r.returncode, decoder(r), io.open(p, "rb").read().decode("iso-8859-1"),
            r.stderr.decode("utf-8", "replace"))


def modules_de(texte):
    return [l.split('"')[1] for l in texte.splitlines() if l.strip().lower().startswith("module") and l.count('"') >= 2]


@cas("7. le module de controle lu dans les sources : c3 (minuscules) -> cctmchkc3.dhop, jamais Gttmchkc3 ; PAR -> "
     "pvtmchkpar.dhop ; C6, qu'aucun module ne porte (un cctmchkc6 range dans un sous-dossier n'est pas lu) : ni "
     "Module ni appel (Find_C6 et Get_C6_Lib sont refuses a la compilation), Check_ rend 0, un avertissement qui nomme "
     "C6 et le dossier lu ; C7, C9 de meme ; les pages le disent")
def cas7():
    code, js, texte, err = ajouter("cibles.dhsp", "RacCpt:c3", "RacCaisse:PAR", "RacZz:C6")
    assert code == 0 and js and js.get("success") is True, "code=%s %s %s" % (code, str(js)[:200], err[-200:])
    assert js.get("added_modules") == ["cctmchkc3.dhop", "pvtmchkpar.dhop"], js.get("added_modules")
    assert sorted(modules_de(texte)) == ["a5pmchk.dhop", "cctmchkc3.dhop", "gtpmficsql.dhop", "pvtmchkpar.dhop"], \
        modules_de(texte)
    assert "Find_C3(RACECHIEN.RacCpt" in texte and "Find_c3" not in texte, "la cible n'est pas mise en majuscules"
    av = js.get("avertissements") or []
    c6 = [a for a in av if "C6" in a]
    assert len(c6) == 1 and "aucun module de controle ne porte la cible C6" in c6[0] and MODULES in c6[0] \
        and "verifier la cible" in c6[0], av
    assert not [a for a in av if "C3" in a or "PAR" in a], "temoins C3 et PAR : rien a dire (%s)" % av
    assert "Check_RACECHIEN_Field_RacZz" in texte, "les procedures de la cible C6 manquent"
    assert "Find_C6" not in texte and "Get_C6_Lib" not in texte, "appel d'une fonction inexistante pour la cible C6"
    debut = texte.index("Public function int Check_RACECHIEN_Field_RacZz(")
    assert "freturn(0)" in texte[debut:texte.index("endf", debut)], "Check_ de la cible C6 ne rend pas 0"
    # C7 et C9 n'ont pas plus de module que C6 : meme traitement
    for cible in ("C7", "C9"):
        code2, js2, texte2, _ = ajouter("cible_%s.dhsp" % cible, "RacZz:%s" % cible)
        assert code2 == 0 and js2 and js2.get("added_modules") == [], "%s : %s" % (cible, str(js2)[:200])
        assert "Find_%s" % cible not in texte2 and "Get_%s_Lib" % cible not in texte2, \
            "appel d'une fonction inexistante pour la cible %s" % cible
        assert [a for a in js2.get("avertissements") or []
                if "aucun module de controle ne porte la cible %s" % cible in a], "%s : avertissement manquant" % cible
    sk = " ".join(io.open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read().split())
    fkp = " ".join(io.open(os.path.join(SKILL, "reference", "fk-pattern.md"), encoding="utf-8").read().split())
    assert "Le module de controle est **lu dans les sources**" in sk and "`--search-dir` (obligatoire, repetable)" in sk \
        and "aucun Module ni appel" in sk, "SKILL.md ne dit plus que le module se lit dans les sources"
    assert "Les deux generateurs lisent le module dans les dossiers `--search-dir`" in fkp \
        and "un avertissement nomme la cible et les dossiers lus" in fkp, "fk-pattern.md ne le dit plus"


@cas("8. une cible sans fonction de libelle (T027 : fonction commentee, ou d'un autre nom) : aucun appel Get_T027_Lib, "
     "un avertissement ; une recherche a trois parametres sans defaut, en-tete sur deux lignes (C5) : un avertissement "
     "d'arite, qui dit que l'appel ne compile pas en l'etat ; une cible ordinaire (T013) : Get_T013_Lib, rien a dire")
def cas8():
    code, js, texte, err = ajouter("libelle_arite.dhsp", "RacTr:T027", "RacAxe:C5", "RacPays:T013")
    assert code == 0 and js and js.get("success") is True, "code=%s %s" % (code, str(js)[:200])
    assert "Get_T027_Lib" not in texte and "Get_T027_Libelle" not in texte, \
        "appel a une fonction de libelle que le module de T027 n'a pas"
    assert "Check_RACECHIEN_Field_RacTr_Lib" in texte, "la procedure _Lib, qu'appelle le masque, doit rester"
    assert "Lib = Get_T013_Lib" in texte, "temoin : la cible ordinaire garde son appel de libelle"
    assert "freturn(Find_C5(RACECHIEN.RacAxe, context=true))" in texte, "l'appel a une valeur est ecrit quand meme"
    av = js.get("avertissements") or []
    assert any("cible T027" in a and "libelle" in a and "gttmchkt027.dhsp" in a for a in av), av
    assert any("Find_C5 attend 3 parametres (axeNo, axeL, nonVide)" in a and "ne compile pas" in a for a in av), av
    assert not [a for a in av if "T013" in a], "temoin : aucun avertissement pour T013 (%s)" % av
    assert "Avertissement : aucune fonction de libelle livree pour la cible T027" in err
    assert "aucune fonction de libelle livree" in texte, "la procedure _Lib de T027 ne dit pas son libelle a blanc"
    fkp = " ".join(io.open(os.path.join(SKILL, "reference", "fk-pattern.md"), encoding="utf-8").read().split())
    assert "le signalent : sans fonction de libelle, la procedure `_Lib` laisse le libelle a blanc" in fkp \
        and "est genere avec la seule cle, et signale" in fkp, "fk-pattern.md ne dit plus ce que le generateur signale"


@cas("9. une cible sans recherche publique (T108 : Find_T108 privee) : aucun appel Find_T108, la procedure Check_ rend "
     "0 et le dit, un avertissement ; le temoin T013 garde sa recherche")
def cas9():
    code, js, texte, err = ajouter("sans_find.dhsp", "RacZz:T108", "RacPays:T013")
    assert code == 0 and js and js.get("success") is True, "code=%s %s" % (code, str(js)[:200])
    assert "Find_T108" not in texte, "appel a une recherche que le module de T108 n'a pas"
    assert "gttmchkt108.dhop" in js.get("added_modules", []), "le module trouve est importe : %s" % js
    assert "Check_RACECHIEN_Field_RacZz" in texte and "aucune fonction de recherche livree pour T108" in texte, \
        "la procedure Check_ de T108 manque, ou ne dit pas que l'existence n'est pas controlee"
    assert "freturn(Find_T013(RACECHIEN.RacPays, context=true))" in texte, "temoin : T013 garde sa recherche"
    av = js.get("avertissements") or []
    assert any("cible T108" in a and "recherche" in a for a in av), av
    fkp = " ".join(io.open(os.path.join(SKILL, "reference", "fk-pattern.md"), encoding="utf-8").read().split())
    assert "sans `Find_<CIBLE>`, la procedure `Check_` rend 0 sans controler l'existence" in fkp, \
        "fk-pattern.md ne dit plus ce que le generateur fait d'une cible sans recherche"
    assert not [a for a in av if "T013" in a], "temoin : aucun avertissement pour T013 (%s)" % av


@cas("10. C3REV -> cctmchkc3rev.dhop (Find_c3rev en minuscules dans son source) ; T999, qu'aucun module ne porte -> ni "
     "Module ni appel, un avertissement qui la nomme ; une entite du specifique trouvee dans le second --search-dir ; "
     "le temoin T013 (Get_T013_lib sans parentheses) : son module et ses deux appels, aucun avertissement")
def cas10():
    code, js, texte, err = ajouter("autres.dhsp", "RacRev:C3REV", "RacZz:T999", "RacMai:RacMaitre", "RacPays:T013",
                                   sd=SD + ["--search-dir", SPECIFIQUE])
    assert code == 0 and js and js.get("success") is True, "code=%s %s %s" % (code, str(js)[:200], err[-200:])
    assert js.get("added_modules") == ["cctmchkc3rev.dhop", "gttmchkracmaitre.dhop", "gttmchkt013.dhop"], \
        js.get("added_modules")
    assert "Find_C3REV(RACECHIEN.RacRev" in texte and "Lib = Get_C3REV_Lib" in texte, "C3REV"
    assert "Find_RACMAITRE(RACECHIEN.RacMai" in texte, "cible du specifique"
    assert "Find_T999" not in texte and "Get_T999_Lib" not in texte and "tmchkt999" not in texte.lower(), \
        "T999 : un nom invente est ecrit"
    assert "Find_T013(RACECHIEN.RacPays" in texte and "Lib = Get_T013_Lib" in texte, "temoin T013"
    av = js.get("avertissements") or []
    assert len(av) == 1 and "aucun module de controle ne porte la cible T999" in av[0] and MODULES in av[0] \
        and SPECIFIQUE in av[0], av


@cas("11. --fk sans --search-dir : refus, code 2, le message dit quoi passer, le fichier n'est pas touche ; un "
     "--search-dir qui n'est pas un dossier : code 2")
def cas11():
    p = mchk("sans_search_dir.dhsp")
    avant = io.open(p, "rb").read()
    r = subprocess.run([sys.executable, SCRIPT, "--path", p, "--src-table", "RACECHIEN", "--fk", "RacPays:T013"],
                       capture_output=True)
    err = r.stderr.decode("utf-8", "replace")
    assert r.returncode == 2 and "--search-dir" in err and "sources du standard" in err, (r.returncode, err[-300:])
    assert io.open(p, "rb").read() == avant and not os.path.exists(p + ".devkit.bak"), "le fichier a ete touche"
    r = subprocess.run([sys.executable, SCRIPT, "--path", p, "--src-table", "RACECHIEN", "--fk", "RacPays:T013",
                        "--search-dir", os.path.join(TMP, "absent")], capture_output=True)
    assert r.returncode == 2 and "n'est pas un dossier" in r.stderr.decode("utf-8", "replace"), r.returncode
    assert io.open(p, "rb").read() == avant, "le fichier a ete touche"


@cas("12. deux modules definissent Find_DBL : le premier par ordre alphabetique (aatmchkdbl.dhop) est retenu, et un "
     "avertissement nomme les deux")
def cas12():
    code, js, texte, err = ajouter("double.dhsp", "RacDbl:DBL")
    assert code == 0 and js.get("added_modules") == ["aatmchkdbl.dhop"], (code, js)
    av = js.get("avertissements") or []
    assert len(av) == 1 and "aatmchkdbl.dhsp" in av[0] and "zztmchkdbl.dhsp" in av[0] and "Find_DBL" in av[0], av


@cas("13. context=true seulement si la Find_ lue porte un parametre context : Find_SANSCTX (&cod, allcolumns) est "
     "appelee sans, le temoin T013 (context sur sa ligne d'en-tete) et C5 (context sur la seconde ligne) avec")
def cas13():
    code, js, texte, err = ajouter("contexte.dhsp", "RacSc:SansCtx", "RacPays:T013", "RacAxe:C5")
    assert code == 0 and js and js.get("success") is True, "code=%s %s" % (code, str(js)[:200])
    assert "freturn(Find_SANSCTX(RACECHIEN.RacSc))" in texte, "Find_SANSCTX recoit un context qu'elle n'a pas"
    assert "freturn(Find_T013(RACECHIEN.RacPays, context=true))" in texte, "temoin T013"
    assert "freturn(Find_C5(RACECHIEN.RacAxe, context=true))" in texte, "C5 : context lu sur la seconde ligne"
    assert not [a for a in js.get("avertissements") or [] if "SANSCTX" in a], js.get("avertissements")


@cas("14. regle de choix du module : entre deux noms, celui qui definit Find_<cible> en public l'emporte sur le "
     "premier par ordre alphabetique (aatmchkpref sans, bbtmchkpref avec) ; un meme nom dans deux dossiers, seule la "
     "copie du premier dossier donne est lue -- dans un ordre, puis dans l'autre")
def cas14():
    code, js, texte, err = ajouter("choix_pref.dhsp", "RacPr:PREF")
    assert code == 0 and js.get("added_modules") == ["bbtmchkpref.dhop"], (code, js.get("added_modules"))
    assert "Find_PREF(RACECHIEN.RacPr" in texte and not js.get("avertissements"), js.get("avertissements")
    code, js, texte, err = ajouter("choix_dup1.dhsp", "RacDu:DUP", sd=["--search-dir", MODULES, "--search-dir",
                                                                     SPECIFIQUE])
    av = js.get("avertissements") or []
    assert code == 0 and js.get("added_modules") == ["gttmchkdup.dhop"] and "Find_DUP(RACECHIEN.RacDu" in texte \
        and "Get_DUP_Lib" not in texte and len(av) == 1 and "libelle" in av[0], ("modules/ d'abord", js, texte[-400:])
    code, js, texte, err = ajouter("choix_dup2.dhsp", "RacDu:DUP", sd=["--search-dir", SPECIFIQUE, "--search-dir",
                                                                     MODULES])
    av = js.get("avertissements") or []
    assert code == 0 and js.get("added_modules") == ["gttmchkdup.dhop"] and "Find_DUP" not in texte \
        and "Lib = Get_DUP_Lib" in texte and len(av) == 1 and "recherche" in av[0], ("specifique d'abord", js, av)


def mchk_avec(nom, modules):
    """Un Module Check neuf dont les deux declarations Module sont remplacees par les lignes `modules`."""
    ancien = 'Module   "gtpmficsql.dhop"\nModule   "a5pmchk.dhop"\n'
    assert ancien in MCHK, "fixture : les deux declarations Module de MCHK ont change"
    texte = MCHK.replace(ancien, "".join(l + "\n" for l in modules))
    p = os.path.join(TMP, nom)
    with open(p, "wb") as f:
        f.write(texte.replace("\n", "\r\n").encode("iso-8859-1"))
    return p


def lancer_sur(p, *fks):
    args = [a for fk in fks for a in ("--fk", fk)]
    r = subprocess.run([sys.executable, SCRIPT, "--path", p, "--src-table", "RACECHIEN"] + args + SD,
                       capture_output=True)
    return (r.returncode, decoder(r), io.open(p, "rb").read().decode("iso-8859-1"),
            r.stderr.decode("utf-8", "replace"))


def declarations_module(texte):
    """[(numero de ligne, nom en minuscules)] des declarations Module, lues ligne a ligne -- sans le motif du
    script : `Module` en casse libre, suivi d'un guillemet, d'une apostrophe ou d'un blanc, commentaire `;` ote."""
    res = []
    for i, l in enumerate(texte.splitlines()):
        s = l.strip()
        if not s.lower().startswith("module") or s[6:7] not in ('"', "'", " ", "\t"):
            continue
        res.append((i, s[6:].split(";")[0].strip().strip("\"'").strip().lower()))
    return res


@cas("15. les formes de declaration Module du standard (apostrophes, sans guillemets, commentaire en fin de ligne, "
     "sans blanc avant le guillemet, casse libre, formes melees) : le module de la cible est insere, une seule fois, "
     "juste apres la DERNIERE declaration")
def cas15():
    formes = {
        "apostrophes": ["Module   'gtpmficsql.dhop'", "Module   'a5pmchk.dhop'"],
        "sans guillemets": ["Module   gtpmficsql.dhop", "Module   a5pmchk.dhop"],
        "commentaire": ['Module   "gtpmficsql.dhop"   ; acces SQL', 'Module   "a5pmchk.dhop" ; controle'],
        "sans blanc": ['Module"gtpmficsql.dhop"', 'Module"a5pmchk.dhop"'],
        "casse libre": ["module\t'gtpmficsql.dhop'", "MODULE\t'a5pmchk.dhop'"],
        "melees": ['Module   "gtpmficsql.dhop"', "Module   'a5pmchk.dhop'"],
    }
    for i, (forme, lignes) in enumerate(formes.items()):
        code, js, texte, err = lancer_sur(mchk_avec("forme%d.dhsp" % i, lignes), "RacPays:T013")
        assert code == 0 and js and js.get("added_modules") == ["gttmchkt013.dhop"], \
            "%s : code=%s added_modules=%s %s" % (forme, code, (js or {}).get("added_modules"), err[-200:])
        decl = declarations_module(texte)
        cible = [n for n, nom in decl if nom == "gttmchkt013.dhop"]
        assert len(cible) == 1, "%s : %d declarations de gttmchkt013.dhop" % (forme, len(cible))
        dernier_avant = max(n for n, nom in decl if nom in ("gtpmficsql.dhop", "a5pmchk.dhop"))
        assert cible[0] == dernier_avant + 1, "%s : insere ligne %d, derniere declaration ligne %d" \
            % (forme, cible[0], dernier_avant)


@cas("16. la cible deja declaree sous une autre forme ('x', sans guillemets avec commentaire, \"x\" ; commentaire, "
     "blanc avant le guillemet fermant) : rien n'est ajoute, une seule declaration")
def cas16():
    formes = ["Module   'gttmchkt013.dhop'", "module gttmchkt013.dhop ; pays", 'Module "gttmchkt013.dhop"  ; pays',
              'Module   "gttmchkt013.dhop "']
    for i, ligne in enumerate(formes):
        code, js, texte, err = lancer_sur(mchk_avec("deja%d.dhsp" % i, ['Module   "gtpmficsql.dhop"', ligne]),
                                          "RacPays:T013")
        assert code == 0 and js and js.get("added_modules") == [], \
            "%r : code=%s added_modules=%s" % (ligne, code, (js or {}).get("added_modules"))
        n = [nom for _, nom in declarations_module(texte)].count("gttmchkt013.dhop")
        assert n == 1, "%r : %d declarations de gttmchkt013.dhop" % (ligne, n)
        assert "freturn(Find_T013(RACECHIEN.RacPays, context=true))" in texte, "%r : appel absent" % ligne


@cas("17. un fichier sans aucune declaration Module : refus, code 1, octets intacts, pas de sauvegarde, le message "
     "nomme le module ; temoin : le meme fichier pour une cible qu'aucun module ne porte (C6) -- rien a declarer, "
     "procedures ajoutees")
def cas17():
    p = mchk_avec("sans_module.dhsp", ['Include  "gttcficsql.dhsp"'])
    avant = io.open(p, "rb").read()
    code, js, texte, err = lancer_sur(p, "RacPays:T013")
    assert code == 1 and js is None, "code=%s json=%s" % (code, str(js)[:200])
    assert io.open(p, "rb").read() == avant and not os.path.exists(p + ".devkit.bak"), "le fichier a ete touche"
    assert "gttmchkt013.dhop" in err and "NON modifie" in err, err[-300:]
    code, js, texte, err = lancer_sur(mchk_avec("sans_module_c6.dhsp", ['Include  "gttcficsql.dhsp"']), "RacZz:C6")
    assert code == 0 and js and js.get("success") is True and "Check_RACECHIEN_Field_RacZz" in texte, \
        "temoin C6 : code=%s %s" % (code, str(js)[:200])


@cas("18. deux FK vers la meme cible : son module n'est declare qu'une fois")
def cas18():
    code, js, texte, err = lancer_sur(mchk("meme_cible.dhsp"), "RacPays:T013", "RacPaysLiv:T013")
    assert code == 0 and js and js.get("added_modules") == ["gttmchkt013.dhop"], (code, (js or {}).get("added_modules"))
    n = [nom for _, nom in declarations_module(texte)].count("gttmchkt013.dhop")
    assert n == 1 and "Check_RACECHIEN_Field_RacPaysLiv" in texte, "%d declarations de gttmchkt013.dhop" % n


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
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
                print("         %s" % str(e)[:300])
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
