#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""audit_filtres_sans_colonne.py -- un critere de selection d'un zoom sans colonne dans la liste (#624).

Le partenaire filtrait un zoom sur un champ que la liste ne montrait pas : l'utilisateur ne peut ni
verifier le filtre, ni comprendre pourquoi une ligne remonte. C'est une recommandation, pas une regle
(decision) : un audit a la demande (decision), qui sort en 0 quels que soient ses constats. Les cases
a cocher et les boutons radio ne sont pas signales : qu'une option ait sa colonne est un choix metier
(decision).

Fixtures fabriquees (noms neutres), ISO-8859-1 + CRLF ; le script est lance par son CLI.

Lancer :
    py manipulating-dhsf-screens/tests/test_audit_filtres.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
AUDIT = os.path.join(SKILL, "scripts", "audit_filtres_sans_colonne.py")
GABARIT = os.path.join(SKILL, "templates", "template_zoom_sql.dhsf")


def objet(type_, donnee, ident, saisie_non=False, indent=1):
    i = " " * indent
    lignes = [i + "[%s]" % type_, i + " [presentation]", i + "  position=5,%d" % ident, i + "  taille=8,40",
              i + "  id=%d" % ident, i + " [description]", i + "  donnee=" + donnee]
    return lignes + ([i + "  saisie=non"] if saisie_non else [])


MASQUE = (["xwin-masque 2.0", "[masque]", "[page]",
           " [tableau]", "  [presentation]", "   position=50,0", "   taille=175,200", "   id=6",
           "  [param_tableau]", '   nom="zoom"',
           "  [description]", "   donnee=rowinfo,rowinfo,zoomselection", "   saisie=non"]
          + objet("champ_tableau", "zzvue,code,zzvue", 7, saisie_non=True, indent=2)
          + objet("champ_tableau", "zzvue,lib,zzvue", 8, saisie_non=True, indent=2)
          + objet("multi_choix_tableau", "zzvue,etat,zzvue", 9, saisie_non=True, indent=2)
          + objet("case_a_cocher_tableau", "zzvue,valide,zzvue", 18, saisie_non=True, indent=2)
          + objet("champ", "zzvue,code,zzvue_sel", 10)               # critere qui a sa colonne
          + objet("multi_choix", "zzvue,etat,zzvue_sel", 17)         # sa colonne est un multi-choix
          + objet("champ", "zzvue,valide,zzvue_sel", 19)             # sa colonne est une case a cocher
          + objet("champ", "zzvue,cat,zzvue_sel", 11)                # critere SANS colonne
          + objet("case_a_cocher", "zzvue,actif,zzvue_sel", 12)      # une option
          + objet("groupe_radio", "zzvue,choix,zzvue_sel,3", 13)     # une option
          + objet("champ", "zzvue,dtmaj,zzvue_sel", 14, saisie_non=True)   # affichage seul
          + objet("champ", "zzautre,lib,zzvue_sel", 15)              # meme champ, autre vue
          + objet("champ", "zzvue,note,zzvue", 16)                   # un champ de la fiche
          + ["[diva_base]", "[diva]"])

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


_RAPPORT = {}


def auditer(*options, source=None, masque=MASQUE):
    """(code de retour, sortie) de l'audit sur le masque fabrique, ou sur `source`."""
    cle = (options, source, tuple(masque))
    if cle not in _RAPPORT:
        d = tempfile.mkdtemp(prefix="audit624_")
        try:
            chemin = os.path.join(d, "zzezzztab_sql.dhsf")
            with open(chemin, "wb") as f:
                f.write(("\r\n".join(masque) + "\r\n").encode("iso-8859-1"))
            r = subprocess.run([sys.executable, AUDIT, "--sources", source or d, *options], capture_output=True,
                               env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
            _RAPPORT[cle] = (r.returncode, r.stdout.decode("utf-8", "replace"))
        finally:
            shutil.rmtree(d, ignore_errors=True)
    return _RAPPORT[cle]


def champs():
    rc, sortie = auditer()
    return rc, [c["donnee"].split(",")[1] for c in json.loads(sortie)["constats"]]


@cas("1. #624 -- un critere de selection sans colonne dans la liste (cat) : signale")
def cas1():
    _, cs = champs()
    assert "cat" in cs, cs


@cas("2. un critere qui a sa colonne (code) : muet")
def cas2():
    _, cs = champs()
    assert "code" not in cs, cs


@cas("3. decision -- une case a cocher et un groupe radio (des options) : muets, c'est un choix metier")
def cas3():
    _, cs = champs()
    assert "actif" not in cs and "choix" not in cs, cs


@cas("4. un critere en saisie=non (affichage seul) : muet")
def cas4():
    _, cs = champs()
    assert "dtmaj" not in cs, cs


@cas("5. le meme champ en colonne sous une autre vue : muet (rapprochement sur le nom du champ)")
def cas5():
    _, cs = champs()
    assert "lib" not in cs, cs


@cas("6. decision -- une recommandation : constats exacts (cat seul), et l'audit sort en 0")
def cas6():
    rc, cs = champs()
    assert cs == ["cat"] and rc == 0, (rc, cs)


@cas("7. --format texte rend le tableau masque / ligne / donnee")
def cas7():
    _, texte = auditer("--format", "texte")
    assert "| zzezzztab_sql.dhsf |" in texte and "zzvue,cat,zzvue_sel" in texte, texte[:300]


@cas("8. le gabarit de zoom du skill suit la recommandation : 0 constat")
def cas8():
    rc, sortie = auditer(source=GABARIT)
    r = json.loads(sortie)
    assert rc == 0 and r["resume"]["masques"] == 1 and r["constats"] == [], r


@cas("10. un champ de la fiche (alias principal) n'est pas un critere : muet")
def cas10():
    _, cs = champs()
    assert "note" not in cs, cs


@cas("11. un critere dont la colonne est un multi-choix ou une case a cocher de tableau : muet -- toute colonne compte")
def cas11():
    _, cs = champs()
    assert "etat" not in cs and "valide" not in cs, cs


@cas("12. un masque que le parseur ne lit pas est dit (illisibles), pas ignore")
def cas12():
    import importlib.util
    spec = importlib.util.spec_from_file_location("audit624", AUDIT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    def illisible(chemin):
        raise ValueError("structure inattendue")
    mod.parse_dhsf = illisible
    d = tempfile.mkdtemp(prefix="audit624_")
    try:
        with open(os.path.join(d, "zzezzztab_sql.dhsf"), "wb") as f:
            f.write(("\r\n".join(MASQUE) + "\r\n").encode("iso-8859-1"))
        r = mod.auditer([d])
        import contextlib
        import io
        texte = io.StringIO()
        argv = sys.argv
        try:
            sys.argv = ["audit", "--sources", d, "--format", "texte"]
            with contextlib.redirect_stdout(texte):
                mod.main()
        finally:
            sys.argv = argv
    finally:
        shutil.rmtree(d, ignore_errors=True)
    assert r["resume"]["illisibles"] == 1 and r["illisibles"][0]["masque"] == "zzezzztab_sql.dhsf", r
    assert "Illisible : zzezzztab_sql.dhsf" in texte.getvalue(), texte.getvalue()[-300:]


@cas("13. un masque sans tableau : la recommandation n'a pas de liste ou s'appliquer -- muet")
def cas13():
    sans_liste = ["xwin-masque 2.0", "[masque]", "[page]"] + objet("champ", "zzvue,cat,zzvue_sel", 11) + ["[diva_base]", "[diva]"]
    rc, sortie = auditer(masque=sans_liste)
    r = json.loads(sortie)
    assert rc == 0 and r["constats"] == [] and r["resume"]["masques"] == 1, r


@cas("15. un tableau dont aucune colonne n'est lue : le constat est marque aucune_colonne_lue, « a verifier » en texte")
def cas15():
    vide = (["xwin-masque 2.0", "[masque]", "[page]",
             " [tableau]", "  [presentation]", "   position=50,0", "   taille=175,200", "   id=6",
             "  [description]", "   donnee=rowinfo,rowinfo,zoomselection", "   saisie=non"]
            + objet("champ", "zzvue,cat,zzvue_sel", 11) + ["[diva_base]", "[diva]"])
    _, sortie = auditer(masque=vide)
    cs = json.loads(sortie)["constats"]
    _, texte = auditer("--format", "texte", masque=vide)
    assert [c["donnee"].split(",")[1] for c in cs] == ["cat"] and cs[0]["aucune_colonne_lue"] is True, cs
    assert "a verifier" in texte, texte[:300]


@cas("14. un fichier qui n'est pas un masque .dhsf est refuse : code 1")
def cas14():
    rc, _ = auditer(source=os.path.join(HERE, "README.md"))
    assert rc == 1, rc


@cas("16. un repertoire : les compagnons <masque>_base.dhsf (casse ignoree) et _back ne sont pas lus, et "
     "sont comptes ; un compagnon nomme dans --sources est lu")
def cas15():
    d = tempfile.mkdtemp(prefix="audit624_")
    try:
        contenu = ("\r\n".join(MASQUE) + "\r\n").encode("iso-8859-1")
        for rel in ("zzezzztab_sql.dhsf", "zzezzztab_sql_base.dhsf", "zzautre_BASE.dhsf",
                    os.path.join("_back", "zzezzztab_sqlu1.dhsf")):
            os.makedirs(os.path.dirname(os.path.join(d, rel)), exist_ok=True)
            with open(os.path.join(d, rel), "wb") as f:
                f.write(contenu)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, AUDIT, "--sources", d], capture_output=True, env=env)
        nomme = subprocess.run([sys.executable, AUDIT, "--sources", os.path.join(d, "zzautre_BASE.dhsf")],
                               capture_output=True, env=env)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    rapport, seul = json.loads(r.stdout.decode("utf-8")), json.loads(nomme.stdout.decode("utf-8"))
    res = rapport["resume"]
    assert (res["masques"], res["compagnons_ecartes"], res["repertoires_back_non_lus"]) == (1, 2, 1), res
    assert {c["masque"] for c in rapport["constats"]} == {"zzezzztab_sql.dhsf"}, rapport["constats"]
    assert seul["resume"]["masques"] == 1 and seul["constats"], seul["resume"]
    return "1 masque lu, 2 compagnons et 1 _back comptes ; le compagnon nomme est lu"


@cas("17. un repertoire illisible est dit (illisibles), pas saute en silence ; une jonction n'est pas suivie, "
     "elle est comptee")
def cas17():
    d = tempfile.mkdtemp(prefix="audit624_")
    try:
        contenu = ("\r\n".join(MASQUE) + "\r\n").encode("iso-8859-1")
        for rel in ("zzecran.dhsf", os.path.join("zzillisible", "zzcache.dhsf"),
                    os.path.join("..", os.path.basename(d) + "_ailleurs", "zzailleurs.dhsf")):
            p = os.path.normpath(os.path.join(d, rel))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(contenu)
        ailleurs = os.path.normpath(d + "_ailleurs")
        try:
            import _winapi
            _winapi.CreateJunction(ailleurs, os.path.join(d, "zzjonction"))
        except (ImportError, OSError, AttributeError):
            os.symlink(ailleurs, os.path.join(d, "zzjonction"), target_is_directory=True)
        pilote = os.path.join(d + "_ailleurs", "pilote.py")
        with open(pilote, "w", encoding="utf-8") as f:
            f.write("import os, sys\nsys.path.insert(0, sys.argv[1])\nimport audit_filtres_sans_colonne as a\n"
                    "vrai = os.scandir\n"
                    "def faux(p='.'):\n"
                    "    if os.path.basename(str(p)).startswith('zzillisible'):\n"
                    "        raise PermissionError(13, 'acces refuse', str(p))\n"
                    "    return vrai(p)\n"
                    "os.scandir = faux\n"
                    "sys.argv = ['audit.py'] + sys.argv[2:]\na.main()\n")
        r = subprocess.run([sys.executable, pilote, os.path.dirname(AUDIT), "--sources", d], capture_output=True,
                           env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    finally:
        shutil.rmtree(d, ignore_errors=True)
        shutil.rmtree(d + "_ailleurs", ignore_errors=True)
    rapport = json.loads(r.stdout.decode("utf-8"))
    res = rapport["resume"]
    assert res["masques"] == 1 and res["liens_non_suivis"] == 1, res
    assert [os.path.basename(i["masque"]) for i in rapport["illisibles"]] == ["zzillisible"], rapport["illisibles"]
    return "1 masque lu, la jonction comptee, le repertoire illisible dit"


@cas("9. une source introuvable sort en 1")
def cas9():
    rc, _ = auditer(source=os.path.join(HERE, "zz_absent_dhsf"))
    assert rc == 1, rc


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
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
