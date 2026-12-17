#!/usr/bin/env python3
"""compare_dhsi.py : chaque constat en delta sur une paire fabriquee, et ce qui n'en est pas un.

- les trois constats en delta (nom perdu encore vise, rattachement a une colonne disparue, objet
  sorti de sa colonne) rendent le code 1 ;
- un rattachement deja orphelin avant, un objet deja hors de sa colonne : information, code 0 ;
- un reordonnancement, un bloc renumerote, un objet recree : pas un ecart ;
- un id ou un ident_unique en double cree, ou porte par un porteur de plus : constat en delta
  (DHSI09 / DHSI13) ; herite : information (DHSI10 / DHSI14) ;
- la sortie texte rend des chemins hors de l'encodage de la console sans planter ;
- la sortie texte rend une valeur portant des octets 0x80 a 0x9F (lus en latin-1) sans planter,
  quel que soit l'encodage de la console, avec le code de retour de --json.

Lancer :
    py manipulating-dhsi-screens/tests/test_comparateur.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fabrique as F  # noqa: E402

cas = F.Cas()
DIVA_SANS_APPEL = ["Public Procedure Bloc_Fond_Av", "BeginP", "EndP"]


def comparer(avant, apres):
    d = tempfile.mkdtemp(prefix="dhsi_")
    try:
        a = F.ecrire(os.path.join(d, "avant.dhsi"), avant)
        b = F.ecrire(os.path.join(d, "apres.dhsi"), apres)
        rc, out = F.lancer("compare_dhsi.py", a, b, "--json")
    finally:
        shutil.rmtree(d)
    try:
        return rc, json.loads(out)
    except ValueError:
        raise AssertionError("sortie illisible (rc=%s) : %s" % (rc, out[:400]))


def codes(r, ou):
    return sorted(c["rule"] for c in r[ou])


def sans_noms():
    o = F.objets_defaut()
    o[0]["noms"] = None
    return o


@cas("1. Nom perdu encore vise par le [diva] : DHSI01, code 1")
def cas1():
    rc, r = comparer(F.fabriquer(), F.fabriquer(objets=sans_noms()))
    assert rc == 1 and codes(r, "constats") == ["DHSI01"], (rc, r["constats"])
    assert r["constats"][0]["nom"] == "mont_total"
    return "nom mont_total, appel ligne %s" % r["constats"][0]["appels_apres"][0]["ligne"]


@cas("2. Nom perdu que le code du masque ne vise pas : information DHSI04, code 0")
def cas2():
    rc, r = comparer(F.fabriquer(), F.fabriquer(objets=sans_noms(), diva=DIVA_SANS_APPEL))
    assert rc == 0 and not r["constats"] and codes(r, "informations") == ["DHSI04"], \
        (rc, r["constats"], r["informations"])
    return "un programme peut le viser : a chercher, pas bloquant"


@cas("3. Nom perdu vise depuis le [diva_base] : DHSI01")
def cas3():
    rc, r = comparer(F.fabriquer(), F.fabriquer(
        objets=sans_noms(), diva=DIVA_SANS_APPEL,
        diva_base=["\txmisetattribut ('mont_total', an_visibilite, av_visible)"]))
    assert rc == 1 and codes(r, "constats") == ["DHSI01"], (rc, r["constats"])
    assert r["constats"][0]["appels_apres"][0]["zone"] == "diva_base"
    return "zone diva_base"


@cas("4. Colonne supprimee : ses objets deviennent orphelins -> DHSI02, code 1")
def cas4():
    rc, r = comparer(F.fabriquer(), F.fabriquer(colonnes=((325, 392),)))
    assert rc == 1 and codes(r, "constats") == ["DHSI02", "DHSI02"], (rc, r["constats"])
    assert sorted(c["id"] for c in r["constats"]) == [331, 332]
    return "2 objets rattaches a la colonne 326 supprimee"


@cas("5. Orphelin herite (non resolu avant et apres) : information DHSI05, code 0")
def cas5():
    def avec_orphelin(x=5):
        o = F.objets_defaut()
        o.append(F.objet("champ", 333, x, y=20, donnee="zz,lib,zz", col=999))
        return o
    rc, r = comparer(F.fabriquer(objets=avec_orphelin()),
                     F.fabriquer(objets=avec_orphelin(x=6)))
    assert rc == 0 and not r["constats"] and codes(r, "informations") == ["DHSI05"], \
        (rc, r["constats"], r["informations"])
    return "orphelin signale, non bloquant"


@cas("6. Objet sorti de sa colonne : DHSI03, code 1")
def cas6():
    rc, r = comparer(F.fabriquer(), F.fabriquer(objets=F.objets_defaut(x_rich=10)))
    assert rc == 1 and codes(r, "constats") == ["DHSI03"], (rc, r["constats"])
    assert r["constats"][0]["id"] == 331 and r["constats"][0]["intervalle"] == [74, 394]
    return "abscisse 10 hors de [74, 394["


@cas("7. Objet deja hors de sa colonne avant et apres : information DHSI06, code 0")
def cas7():
    hors = F.objets_defaut(col_rich=325)
    rc, r = comparer(F.fabriquer(objets=hors), F.fabriquer(objets=F.objets_defaut(col_rich=325)))
    assert rc == 0 and not r["constats"] and codes(r, "informations") == ["DHSI06"], \
        (rc, r["constats"], r["informations"])
    return "signale, jamais bloquant"


@cas("8. Simple reordonnancement : neutre seulement, code 0")
def cas8():
    rc, r = comparer(F.fabriquer(), F.fabriquer(objets=list(reversed(F.objets_defaut()))))
    assert rc == 0 and not r["fonctionnel"] and not r["geometrique"] and not r["bloc"] \
        and not r["constats"] and len(r["neutre"]) >= 1, r
    return "%d objet(s) neutre(s)" % len(r["neutre"])


@cas("9. Bloc renumerote (meme ident_unique) : pas un ecart")
def cas9():
    rc, r = comparer(F.fabriquer(), F.fabriquer(bloc2_numero=5))
    assert rc == 0 and not r["bloc"] and not r["fonctionnel"] and not r["seulement_avant"], r
    assert r["blocs"]["renumerotes"] == [{"ident_unique": 2, "numero_avant": 2,
                                           "numero_apres": 5}], r["blocs"]
    return "renumerotation listee a part, 0 ecart d'objet"


@cas("10. Objet recree sous un autre id, bloc renumerote : apparie par complement")
def cas10():
    o = F.objets_defaut()
    o[2]["id"] = 340
    rc, r = comparer(F.fabriquer(), F.fabriquer(objets=o, bloc2_numero=5))
    assert rc == 0 and not r["seulement_avant"] and not r["seulement_apres"], r
    assert r["apparies_par_complement"] == [{"id_avant": 332, "id_apres": 340,
                                             "type": "obj_texte"}], r["apparies_par_complement"]
    return "332 -> 340, meme texte, meme bloc"


@cas("11. Un masque compare a lui-meme : aucun ecart, code 0 ; un masque ecran : code 2")
def cas11():
    rc, r = comparer(F.fabriquer(), F.fabriquer())
    assert rc == 0 and r["apparies_par_id"] == 6 and not any(
        r[k] for k in ("fonctionnel", "geometrique", "bloc", "neutre", "constats",
                       "informations", "seulement_avant", "seulement_apres")), r
    d = tempfile.mkdtemp(prefix="dhsi_")
    try:
        a = F.ecrire(os.path.join(d, "a.dhsi"), F.fabriquer())
        b = F.ecrire(os.path.join(d, "b.dhsf"), ";>xwin4obj 7.0 1\r\n[page]\r\n")
        rc2, out = F.lancer("compare_dhsi.py", a, b)
    finally:
        shutil.rmtree(d)
    assert rc2 == 2 and "refus" in out, (rc2, out[:300])
    return "identique : 0 ; masque ecran : refus"


def avec_double():
    """Le texte 332 prend l'id 330 du champ : deux objets de types differents, un seul id."""
    o = F.objets_defaut()
    o[2]["id"] = 330
    return F.fabriquer(objets=o)


@cas("12. id en double cree par la modification : DHSI09, code 1, aucun appariement sur cet id")
def cas12():
    rc, r = comparer(F.fabriquer(), avec_double())
    assert rc == 1 and codes(r, "constats") == ["DHSI09"] and not r["informations"], r
    c = r["constats"][0]
    assert c["id"] == 330 and sorted(x["type"] for x in c["objets_apres"]) == \
        ["champ", "obj_texte"], c
    assert not [e for e in r["fonctionnel"] if e["id"] == 330], \
        "appariement aveugle sur l'id en double : %s" % r["fonctionnel"]
    rc2, r2 = comparer(avec_double(), F.fabriquer())
    assert rc2 == 0 and not r2["constats"] and not r2["informations"], r2
    assert not [e for e in r2["fonctionnel"] if e["id"] == 330], r2["fonctionnel"]
    return "DHSI09 sur id 330 (champ + obj_texte) ; dans l'autre sens : rien a constater"


@cas("13. id deja en double avant et apres : information DHSI10, code 0")
def cas13():
    rc, r = comparer(avec_double(), avec_double())
    assert rc == 0 and codes(r, "informations") == ["DHSI10"] and not r["constats"], r
    assert r["apparies_par_id"] == 4, r["apparies_par_id"]
    return "DHSI10 ; 4 objets apparies par id, les 2 du doublon hors appariement par id"


@cas("14. id deja en double, porte par un objet de plus apres : DHSI09, code 1")
def cas14():
    o = F.objets_defaut()
    o[1]["id"] = 330
    o[2]["id"] = 330
    rc, r = comparer(avec_double(), F.fabriquer(objets=o))
    assert rc == 1 and codes(r, "constats") == ["DHSI09"] and not r["informations"], r
    assert len(r["constats"][0]["objets_apres"]) == 3, r["constats"]
    rc2, r2 = comparer(F.fabriquer(objets=o), avec_double())
    assert rc2 == 0 and codes(r2, "informations") == ["DHSI10"] and not r2["constats"], r2
    return "2 -> 3 porteurs : DHSI09 ; 3 -> 2 : DHSI10"


def bloc_double():
    """Le bloc 2 prend l'ident_unique 1 du bloc de fond."""
    texte = F.fabriquer()
    assert texte.count(" ident_unique=2\r\n") == 1
    return texte.replace(" ident_unique=2\r\n", " ident_unique=1\r\n")


@cas("15. ident_unique de bloc en double cree : DHSI13, code 1, aucun bloc apparie sur lui ; "
     "herite : DHSI14, code 0")
def cas15():
    rc, r = comparer(F.fabriquer(), bloc_double())
    assert rc == 1 and codes(r, "constats") == ["DHSI13"] and not r["informations"], r
    c = r["constats"][0]
    assert c["ident_unique"] == 1 and len(c["lignes_apres"]) == 2, c
    assert r["blocs"]["non_apparies_ident_unique_ambigu"] == [1], r["blocs"]
    assert not [m for m in r["blocs"]["modifies"] if m["ident_unique"] == 1], \
        "appariement aveugle sur l'ident_unique en double : %s" % r["blocs"]["modifies"]
    rc2, r2 = comparer(bloc_double(), bloc_double())
    assert rc2 == 0 and codes(r2, "informations") == ["DHSI14"] and not r2["constats"], r2
    rc3, r3 = comparer(bloc_double(), F.fabriquer())
    assert rc3 == 0 and not r3["constats"] and not r3["informations"], r3
    return "DHSI13 ; herite DHSI14 ; dans l'autre sens : rien a constater"


def trois_blocs():
    """bloc_double() et un troisieme [bloc] qui porte aussi l'ident_unique 1."""
    texte = bloc_double()
    assert texte.count(" [diva]\r\n") == 1
    return texte.replace(" [diva]\r\n", "[bloc]\r\n numero=3\r\n libelle=\"Trois\"\r\n taille=1\r\n"
                         " type_bloc=tableau\r\n debut=1\r\n fin=0\r\n ident_unique=1\r\n [diva]\r\n")


@cas("16. ident_unique deja en double, porte par un bloc de plus apres : DHSI13, code 1 ; dans "
     "l'autre sens : DHSI14, code 0")
def cas16():
    rc, r = comparer(bloc_double(), trois_blocs())
    assert rc == 1 and codes(r, "constats") == ["DHSI13"] and not r["informations"], r
    assert r["constats"][0]["ident_unique"] == 1 and len(r["constats"][0]["lignes_apres"]) == 3, \
        r["constats"]
    rc2, r2 = comparer(trois_blocs(), bloc_double())
    assert rc2 == 0 and codes(r2, "informations") == ["DHSI14"] and not r2["constats"], r2
    return "2 -> 3 blocs : DHSI13 ; 3 -> 2 : DHSI14"


@cas("17. Sortie texte, chemins hors de l'encodage de la console (cp1252) : codes 0 / 1, sortie "
     "ASCII, jamais de plantage")
def cas17():
    d = tempfile.mkdtemp(prefix="dhsi_")
    try:
        a = F.ecrire(os.path.join(d, "avant é ☃.dhsi"), F.fabriquer())
        b = F.ecrire(os.path.join(d, "apres é ☃.dhsi"), F.fabriquer(objets=sans_noms()))
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="cp1252")
        env.pop("PYTHONUTF8", None)
        for args, attendu in (((a, a), 0), ((a, b), 1)):
            r = subprocess.run([sys.executable, "-B", os.path.join(F.SCRIPTS, "compare_dhsi.py")]
                               + list(args), capture_output=True, env=env)
            out = r.stdout.decode("cp1252", "replace") + r.stderr.decode("cp1252", "replace")
            assert r.returncode == attendu and all(ord(c) < 128 for c in out) \
                and "Traceback" not in out and "\\u2603" in out, (attendu, r.returncode, out[-300:])
    finally:
        shutil.rmtree(d)
    return "identique : 0 ; nom perdu : 1 ; chemins rendus en ASCII"


def avec_texte(valeur, noms=True):
    """Le masque par defaut dont le texte de l'objet 332 vaut `valeur` (sans nom si `noms` faux)."""
    o = F.objets_defaut() if noms else sans_noms()
    o[2]["texte"] = '"%s"' % valeur
    return F.fabriquer(objets=o)


@cas("18. Sortie texte, valeur portant les octets 0x80 a 0x9F (lus en latin-1) : le code de "
     "--json, sortie ASCII, jamais de plantage, quel que soit l'encodage de la console")
def cas18():
    hors = "".join(chr(c) for c in range(0x80, 0xA0))
    d = tempfile.mkdtemp(prefix="dhsi_")
    try:
        a = F.ecrire(os.path.join(d, "avant.dhsi"), avec_texte("Libelle " + hors))
        b = F.ecrire(os.path.join(d, "apres.dhsi"), avec_texte("Libelle 40" + hors[::-1]))
        c = F.ecrire(os.path.join(d, "apres_nom.dhsi"), avec_texte("Libelle 40" + hors, False))
        notes = []
        for args, attendu in (((a, b), 0), ((a, c), 1)):
            rc_json, sortie = F.lancer("compare_dhsi.py", *(args + ("--json",)))
            assert rc_json == attendu and json.loads(sortie)["fonctionnel"], (rc_json, sortie[-300:])
            for enc in ("cp1252", "ascii", None):
                env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
                env.pop("PYTHONUTF8", None)
                env.pop("PYTHONIOENCODING", None)
                if enc:
                    env["PYTHONIOENCODING"] = enc
                r = subprocess.run([sys.executable, "-B",
                                    os.path.join(F.SCRIPTS, "compare_dhsi.py")] + list(args),
                                   capture_output=True, env=env)
                out = r.stdout.decode("latin-1") + r.stderr.decode("latin-1")
                assert r.returncode == rc_json and "Traceback" not in out \
                    and all(ord(ch) < 128 for ch in out) and "[fonctionnel]" in out \
                    and "\\u0080" in out and "\\u009f" in out, (enc, r.returncode, out[-300:])
            notes.append(str(attendu))
    finally:
        shutil.rmtree(d)
    return "codes %s comme en --json ; cp1252, ascii, encodage herite : sortie ASCII" \
        % " / ".join(notes)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(cas.jouer())
