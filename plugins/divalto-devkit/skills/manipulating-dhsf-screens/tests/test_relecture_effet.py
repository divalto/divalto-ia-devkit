#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Les ecrivains de masque relisent leur effet -- `success` se deduit du fichier relu.

Quatre scripts du skill ecrivent un `.dhsf` et rendaient leur verdict sans le relire :
`dhsf_modify.py` posait `"success": True` juste apres l'ecriture, dans ses quatre
actions ; `dhsf_template.py` faisait de meme ; `dhsf_add_fk.py` et `surcharge_mask.py`
sortaient en 0 apres `write_bytes`. Un verdict pose apres l'appel d'ecriture decrit
l'intention du script, pas le fichier : il reste vrai quand l'ecriture a produit autre
chose.

Et `dhsf_add_fk.py` ne s'executait plus du tout : l'appel a la sauvegarde
(`sauvegarder_avant_ecriture`) avait ete ajoute sans l'import qui la definit -- une
`NameError` a chaque lancement reel, avant l'ecriture, et aucun cas ne le voyait. Le
cas 8 le garde.

Et `dhsf_template.py` levait une `TypeError` des que `vue_lower` ou `vue_camel` gardait sa valeur
par defaut (une entree `None` deballee avant d'etre ecartee). Le cas 16 le garde.

COMMENT CES CAS FONT LEUR PREUVE
--------------------------------
Sur le chemin nominal, un succes pose en dur et un succes relu disent la meme chose. Les
cas qui font mentir l'ecriture le font de l'EXTERIEUR : un pilote remplace `open` (et
`io.open`, que `Path.write_bytes` appelle) pendant l'execution, sans rien presupposer de
la structure du script -- le meme pilote tourne contre le code d'avant.

Lancer :
    py manipulating-dhsf-screens/tests/test_relecture_effet.py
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
SCRIPTS = os.path.join(SKILL, "scripts")
TEMPLATES = os.path.join(SKILL, "templates")
MODIFY = os.path.join(SCRIPTS, "dhsf_modify.py")
TEMPLATE = os.path.join(SCRIPTS, "dhsf_template.py")
ADD_FK = os.path.join(SCRIPTS, "dhsf_add_fk.py")
SURCHARGE = os.path.join(SCRIPTS, "surcharge_mask.py")

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


PILOTE = '''
import builtins, io, os, runpy, sys

SCRIPT, CIBLE, MODE = sys.argv[1], sys.argv[2], sys.argv[3]
ARGS = sys.argv[4:]
CIBLE = os.path.normcase(os.path.abspath(CIBLE))
CRLF = bytes([13, 10])
_vrai_open = io.open


class _EcritureQuiMent:
    def __init__(self, f):
        self._f = f

    def write(self, data):
        data = bytes(data)
        if MODE == "tronque_ligne":
            data = data[:data.index(CRLF) + 2]
        elif MODE == "meme_taille":
            # un octet du milieu change, hors fin de ligne : meme taille, memes fins de
            # ligne -- seule une comparaison octet pour octet le voit
            i = len(data) // 2
            while data[i:i + 1] in (bytes([13]), bytes([10])):
                i += 1
            data = data[:i] + (bytes([88]) if data[i:i + 1] != bytes([88])
                               else bytes([89])) + data[i + 1:]
        return self._f.write(data)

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

TMP = tempfile.mkdtemp(prefix="relecture_dhsf_")
PILOTE_PY = os.path.join(TMP, "pilote.py")
io.open(PILOTE_PY, "w", encoding="utf-8", newline="").write(PILOTE)


def decoder(r):
    out = r.stdout.decode("utf-8", "replace")
    try:
        return json.loads(out[out.index("{"):]) if "{" in out else None
    except Exception:
        return None


def lancer(script, args):
    r = subprocess.run([sys.executable, script] + args, capture_output=True, cwd=SCRIPTS)
    return r.returncode, decoder(r), r.stderr.decode("utf-8", "replace")


def detourner(script, cible, args, mode="tronque_ligne"):
    r = subprocess.run([sys.executable, PILOTE_PY, script, cible, mode] + args,
                       capture_output=True, cwd=TMP)
    return r.returncode, decoder(r), r.stderr.decode("utf-8", "replace")


# Parametres realistes (ceux que passe creating-diva-entity). Les valeurs par defaut de vue_lower /
# vue_camel, qui levaient une TypeError, sont jouees par le cas 16.
PARAMS_ZOOM = json.dumps({"vue_lower": "racechien", "vue_camel": "RaceChien"})


def copie(nom_template, nom):
    p = os.path.join(TMP, nom)
    shutil.copyfile(os.path.join(TEMPLATES, nom_template), p)
    return p


def contient(p, texte):
    return texte.encode("iso-8859-1") in io.open(p, "rb").read()


ACTIONS = {
    "add-field": {"page_numero": 11, "label": "Couleur temoin", "vue": "mavue",
                  "champ": "Couleur", "alias": "mavue"},
    "add-column": {"page_numero": 3, "titre": "Couleur temoin", "vue": "mavue",
                   "champ": "Couleur", "alias": "mavue"},
    # Sans numero : la page qui suit la derniere. Le numero 20 laissait un trou sur ce masque de
    # 12 pages, ce que l'action refuse desormais (#571).
    "add-page": {"libelle": "Page temoin", "onglet_nom": "TEMOIN",
                 "onglet_libelle": "Temoin"},
    "add-groupbox": {"page_numero": 11, "texte": "Groupe temoin", "champs": [13, 14]},
    "add-record": {"fichier": "zzrstemoin.dhoq", "table": "zztemoin", "alias": "zztemoin"},
    "set-noms": {"page_numero": 11, "ids": [13], "noms": "zztemoin"},
}


def action_nominale(action):
    p = copie("template_zoom_sql.dhsf", "nominal_%s.dhsf" % action)
    code, js, err = lancer(MODIFY, ["--path", p, "--action", action,
                                    "--params", json.dumps(ACTIONS[action])])
    return p, code, js, err


def action_alteree(action):
    p = copie("template_zoom_sql.dhsf", "altere_%s.dhsf" % action)
    code, js, err = detourner(MODIFY, p, ["--path", p, "--action", action,
                                          "--params", json.dumps(ACTIONS[action])])
    return p, code, js, err


@cas("1. dhsf_modify add-field nominal : `success` vient de la relecture, conforme")
def cas1():
    p, code, js, err = action_nominale("add-field")
    assert code == 0 and js and js.get("success") is True, "code=%s %s" % (code, str(js)[:200])
    rel = js.get("relecture") or {}
    assert rel.get("conforme") is True and rel.get("ecarts") == [], str(js)[:240]
    assert rel.get("octets") == os.path.getsize(p), "octets=%s disque=%s" % (
        rel.get("octets"), os.path.getsize(p))
    assert contient(p, "Couleur temoin"), "le champ ajoute n'est pas sur le disque"


@cas("2. add-field : une ecriture alteree rend `success: false`, exit 1")
def cas2():
    p, code, js, err = action_alteree("add-field")
    assert not contient(p, "Couleur temoin"), "temoin : le pilote n'a rien altere"
    assert code == 1 and js and js.get("success") is False, "code=%s %s" % (code, str(js)[:220])
    assert any("pas celui qui devait" in e for e in (js.get("relecture") or {}).get("ecarts", [])), \
        str(js)[:240]


@cas("3. add-column : une ecriture alteree rend `success: false`, exit 1")
def cas3():
    p, code, js, err = action_alteree("add-column")
    assert not contient(p, "Couleur temoin"), "temoin : le pilote n'a rien altere"
    assert code == 1 and js and js.get("success") is False, "code=%s %s" % (code, str(js)[:220])


@cas("4. add-page : une ecriture alteree rend `success: false`, exit 1")
def cas4():
    p, code, js, err = action_alteree("add-page")
    assert not contient(p, "Page temoin"), "temoin : le pilote n'a rien altere"
    assert code == 1 and js and js.get("success") is False, "code=%s %s" % (code, str(js)[:220])


@cas("5. add-groupbox : une ecriture alteree rend `success: false`, exit 1")
def cas5():
    p, code, js, err = action_alteree("add-groupbox")
    assert not contient(p, "Groupe temoin"), "temoin : le pilote n'a rien altere"
    assert code == 1 and js and js.get("success") is False, "code=%s %s" % (code, str(js)[:220])


@cas("6. les autres actions, nominales, restent conformes")
def cas6():
    for action in ("add-column", "add-page", "add-groupbox", "add-record", "set-noms"):
        p, code, js, err = action_nominale(action)
        assert code == 0 and js and js.get("success") is True \
            and (js.get("relecture") or {}).get("conforme") is True, \
            "%s : code=%s %s" % (action, code, str(js)[:200])


@cas("15. add-record et set-noms : une ecriture alteree rend `success: false`, exit 1")
def cas15():
    for action in ("add-record", "set-noms"):
        p, code, js, err = action_alteree(action)
        assert not contient(p, "zztemoin"), "%s -- temoin : le pilote n'a rien altere" % action
        assert code == 1 and js and js.get("success") is False, \
            "%s : code=%s %s" % (action, code, str(js)[:220])


@cas("7. dhsf_template : nominal conforme ; ecriture alteree -> `success: false`, exit 1")
def cas7():
    p1 = os.path.join(TMP, "gen_nominal.dhsf")
    code, js, err = lancer(TEMPLATE, ["--template", "zoom", "--output", p1, "--params", PARAMS_ZOOM])
    assert code == 0 and js and js.get("success") is True \
        and (js.get("relecture") or {}).get("conforme") is True, "code=%s %s" % (code, str(js)[:200])
    assert js.get("file_size") == os.path.getsize(p1), str(js)[:200]
    p2 = os.path.join(TMP, "gen_altere.dhsf")
    code2, js2, err2 = detourner(TEMPLATE, p2, ["--template", "zoom", "--output", p2,
                                                "--params", PARAMS_ZOOM])
    assert os.path.getsize(p2) < os.path.getsize(p1), "temoin : le pilote n'a rien altere"
    assert code2 == 1 and js2 and js2.get("success") is False, \
        "code=%s %s" % (code2, str(js2)[:220])


@cas("16. defaut ancien -- dhsf_template sans vue_lower / vue_camel (leurs valeurs par defaut) : masque genere, "
     "relu conforme (il levait une TypeError)")
def cas16():
    p = os.path.join(TMP, "gen_defauts.dhsf")
    code, js, err = lancer(TEMPLATE, ["--template", "zoom", "--output", p, "--params", "{}"])
    assert "TypeError" not in err, err[-300:]
    assert code == 0 and js and js.get("success") is True \
        and (js.get("relecture") or {}).get("conforme") is True, "code=%s %s" % (code, str(js)[:200])
    assert contient(p, "MaVue") and contient(p, "mavue"), "les noms par defaut restent dans le masque genere"


@cas("8. dhsf_add_fk s'execute (il plantait sur une NameError) et rend `success: true`")
def cas8():
    p = copie("template_zoom_sql.dhsf", "fk_nominal.dhsf")
    code, js, err = lancer(ADD_FK, ["--path", p, "--rsql", "RaceChienSQL", "--src-table",
                                    "RaceChien", "--fk", "Pay:T013:9053"])
    assert "NameError" not in err, "le script plante encore : %s" % err[-200:]
    assert code == 0 and js and js.get("success") is True \
        and (js.get("relecture") or {}).get("conforme") is True, "code=%s %s" % (code, str(js)[:200])
    assert contient(p, "Champ_Pay_"), "les procedures FK ne sont pas sur le disque"


@cas("9. dhsf_add_fk : une ecriture alteree rend `success: false`, exit 1")
def cas9():
    p = copie("template_zoom_sql.dhsf", "fk_altere.dhsf")
    code, js, err = detourner(ADD_FK, p, ["--path", p, "--rsql", "RaceChienSQL",
                                          "--src-table", "RaceChien", "--fk", "Pay:T013:9053"])
    assert not contient(p, "Champ_Pay_"), "temoin : le pilote n'a rien altere"
    assert code == 1 and js and js.get("success") is False, "code=%s %s" % (code, str(js)[:220])


def surcharge(nom_dossier, alterer, cible="user"):
    """Lance surcharge_mask ; `cible` dit LEQUEL des deux fichiers ecrits est altere."""
    dossier = os.path.join(TMP, nom_dossier)
    os.makedirs(dossier)
    std = copie("template_zoom_sql.dhsf", "gtezmonzoom.dhsf")
    user = os.path.join(dossier, "gtezmonzoomu.dhsf")
    base = os.path.join(dossier, "gtezmonzoom_base.dhsf")
    args = ["--standard", std, "--output-dir", dossier]
    detourne = base if cible == "base" else user
    return (detourner(SURCHARGE, detourne, args) if alterer
            else lancer(SURCHARGE, args)), user, base


@cas("10. surcharge_mask nominal : exit 0, les deux fichiers relus conformes")
def cas10():
    (code, js, err), user, base = surcharge("sortie_nominale", False)
    rel = (js or {}).get("relecture") or {}
    assert code == 0 and js and js.get("success") is True, "code=%s %s" % (code, str(js)[:200])
    assert (rel.get("base") or {}).get("conforme") is True \
        and (rel.get("user") or {}).get("conforme") is True, str(rel)[:240]


@cas("11. surcharge_mask : masque user altere -> exit 1, sa relecture non conforme")
def cas11():
    (code, js, err), user, base = surcharge("sortie_alteree", True)
    assert os.path.isfile(user) and b"[diva_base]" not in io.open(user, "rb").read(), \
        "temoin : le pilote n'a rien altere"
    rel = (js or {}).get("relecture") or {}
    assert code == 1 and js and js.get("success") is False \
        and (rel.get("user") or {}).get("conforme") is False, "code=%s %s" % (code, str(js)[:240])


@cas("14. surcharge_mask : masque _base altere -> exit 1 aussi (il est LIVRE, lui aussi)")
def cas14():
    # Le compagnon `<base>_base.dhsf` est une copie EXACTE du standard : si son ecriture
    # ment, le partenaire surcharge un standard qui n'est pas celui d'origine. Sa
    # relecture doit donc compter dans le verdict, au meme titre que celle du user.
    (code, js, err), user, base = surcharge("sortie_base_alteree", True, cible="base")
    assert os.path.isfile(base) and os.path.getsize(base) < os.path.getsize(user), \
        "temoin : le pilote n'a pas altere le _base"
    rel = (js or {}).get("relecture") or {}
    assert (rel.get("base") or {}).get("conforme") is False, \
        "la relecture du _base doit voir l'alteration : %s" % str(rel)[:240]
    assert code == 1 and js and js.get("success") is False, \
        "le verdict doit suivre la relecture du _base : code=%s %s" % (code, str(js)[:240])


@cas("13. l'alteration de MEME TAILLE d'un masque est vue (fidelite octet pour octet)")
def cas13():
    p = copie("template_zoom_sql.dhsf", "meme_taille.dhsf")
    taille_avant = os.path.getsize(p)
    code, js, err = detourner(MODIFY, p, ["--path", p, "--action", "add-field",
                                          "--params", json.dumps(ACTIONS["add-field"])],
                              mode="meme_taille")
    rel = (js or {}).get("relecture") or {}
    assert os.path.getsize(p) > taille_avant, "temoin : le fichier a bien ete reecrit"
    assert rel.get("octets") == os.path.getsize(p), \
        "meme taille que l'intention : %s" % str(rel)[:240]
    assert code == 1 and js and js.get("success") is False \
        and any("pas celui qui devait" in e for e in rel.get("ecarts", [])), \
        "code=%s %s" % (code, str(js)[:240])


@cas("12. une seule relecture : definie dans dhsf_modify, APPELEE par les quatre ecrivains")
def cas12():
    definie, appelee = {}, {}
    for script in (MODIFY, TEMPLATE, ADD_FK, SURCHARGE):
        arbre = ast.parse(io.open(script, encoding="utf-8").read())
        nom = os.path.basename(script)
        definie[nom] = any(isinstance(n, ast.FunctionDef) and n.name == "relire_ecriture"
                           for n in ast.walk(arbre))
        appelee[nom] = any(isinstance(n, ast.Call) and getattr(n.func, "id", None)
                           == "relire_ecriture" for n in ast.walk(arbre))
    assert definie == {"dhsf_modify.py": True, "dhsf_template.py": False,
                       "dhsf_add_fk.py": False, "surcharge_mask.py": False}, definie
    assert all(appelee.values()), "non appelee par : %s" % [
        n for n, v in appelee.items() if not v]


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
