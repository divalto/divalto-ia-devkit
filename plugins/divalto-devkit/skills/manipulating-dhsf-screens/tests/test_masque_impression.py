#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Un masque d'impression (.dhsi) n'est pas un masque ecran : chaque script du skill le refuse, et dit ou aller.

#665, #339 : sur un `.dhsi`, `dhsf_parser.py` rendait 0 page et 0 composant, et `dhsf_modify.py --action
validate` rendait `valid: true` sans violation -- un vert silencieux sur un masque que le skill ne lit pas
(ses objets vivent dans des `[bloc]`, pas sous une `[page]`). Chaque script du skill qui recoit un chemin
de masque refuse desormais un `.dhsi` -- code de retour non nul, message ASCII qui renvoie au skill
manipulating-dhsi-screens -- sans rien lire ni ecrire. Le controle de nommage, qui refusait deja un
`.dhsi` sur son extension, y renvoie aussi ; aucune regle de position n'y est ajoutee.

Un masque fabrique aux noms neutres, ISO-8859-1 + CRLF, dans un dossier temporaire supprime a la fin.

Lancer :
    py manipulating-dhsf-screens/tests/test_masque_impression.py
"""
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SCRIPTS = os.path.join(SKILL, "scripts")
RICH = os.path.join(SKILL, "reference", "composant-rich-edit.md")
RENVOI = "manipulating-dhsi-screens"
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
CAS = []
TMP = None

IMPRIME = """;>xwin4obj     imprimante               6.0       20260101120000
[masque]
[enregistrements]
 "gtfdd.dhsd",,zzt,zzt,1000,0
[bloc]
 numero=1
 libelle="Fond"
 type_bloc=fond
 [rich_edit]
  [presentation]
   id=10
   position=1,80
   taille=4,212
   id_colonne_xmi=326
  [param_rich_edit]
   largeur=160
  [description]
   donnee=zzt,lib,zzt,1
[diva]
Procedure Bloc_1_Av
BeginP
  zzt.Lib(1) = 'a'
EndP
[/diva]
"""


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


def lancer(script, args):
    r = subprocess.run([sys.executable, "-B", os.path.join(SCRIPTS, script)] + args, capture_output=True, env=ENV)
    return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


def refus(code, out, err):
    """Le refus attendu : code non nul, renvoi au skill des masques d'impression, message ASCII, et aucune
    sortie de lecture (ni arbre, ni validation)."""
    txt = out + err
    return (code != 0 and RENVOI in txt and all(ord(c) < 128 for c in txt)
            and '"valid": true' not in txt and "widgets_total" not in txt), "code=%s | %s" % (code, txt[-300:])


def fichiers_du_dossier():
    return sorted(os.listdir(TMP))


@cas("#665 : dhsf_parser.py refuse un .dhsi (mode complet et --summary, extension en majuscules comprise) au "
     "lieu de rendre 0 composant")
def cas_parser():
    p = ecrire("zzii001.dhsi", IMPRIME)
    q = ecrire("ZZII009.DHSI", IMPRIME)
    for args in (["--path", p], ["--path", p, "--summary"], ["--path", q, "--summary"]):
        ok, detail = refus(*lancer("dhsf_parser.py", args))
        assert ok, detail


@cas("#665, #339 : dhsf_modify.py refuse un .dhsi pour CHAQUE action, validate comprise ; rien ecrit, pas de "
     "sauvegarde ; un compagnon _base.dhsi est refuse comme masque d'impression")
def cas_modify():
    spec = importlib.util.spec_from_file_location("_dhsf_modify_imp", os.path.join(SCRIPTS, "dhsf_modify.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(mod)
    actions = sorted(mod.ACTIONS)
    assert "validate" in actions and len(actions) >= 2, actions
    for nom in ("zzii002.dhsi", "zzii002_base.dhsi"):
        p = ecrire(nom, IMPRIME)
        avant, contenu = fichiers_du_dossier(), lire(p)
        for action in actions:
            code, out, err = lancer("dhsf_modify.py", ["--path", p, "--action", action, "--params", "{}"])
            ok, detail = refus(code, out, err)
            assert ok, "%s %s : %s" % (nom, action, detail)
            assert "masque d'impression" in out, "%s %s : le refus n'est pas celui du masque d'impression" % (
                nom, action)
        assert lire(p) == contenu and fichiers_du_dossier() == avant, "%s : fichier ou dossier modifie" % nom
    return "%d actions refusees" % len(actions)


@cas("dhsf_add_fk.py refuse un .dhsi, rien ecrit")
def cas_add_fk():
    p = ecrire("zzii003.dhsi", IMPRIME)
    avant, contenu = fichiers_du_dossier(), lire(p)
    ok, detail = refus(*lancer("dhsf_add_fk.py", ["--path", p, "--rsql", "ZzSQL", "--src-table", "Zz",
                                                  "--fk", "Pay:T013"]))
    assert ok, detail
    assert lire(p) == contenu and fichiers_du_dossier() == avant, "fichier ou dossier modifie"


@cas("find_free_arret.py refuse un .dhsi passe en --masque")
def cas_arret():
    p = ecrire("zzii004.dhsi", IMPRIME)
    ok, detail = refus(*lancer("find_free_arret.py", ["--masque", p]))
    assert ok, detail


@cas("surcharge_mask.py : son refus d'extension renvoie, pour un .dhsi, au skill des masques d'impression")
def cas_surcharge():
    p = ecrire("zzii005.dhsi", IMPRIME)
    sortie = os.path.join(TMP, "sortie")
    os.makedirs(sortie)
    ok, detail = refus(*lancer("surcharge_mask.py", ["--standard", p, "--output-dir", sortie]))
    assert ok, detail
    assert os.listdir(sortie) == [], "un fichier a ete ecrit : %s" % os.listdir(sortie)


@cas("audit_filtres_sans_colonne.py : un .dhsi passe comme fichier est refuse, avec le renvoi")
def cas_audit():
    p = ecrire("zzii006.dhsi", IMPRIME)
    ok, detail = refus(*lancer("audit_filtres_sans_colonne.py", ["--sources", p]))
    assert ok, detail


@cas("dhsf_template.py n'ecrit pas un gabarit de masque ecran sous un nom .dhsi")
def cas_template():
    sortie = os.path.join(TMP, "zzii007.dhsi")
    ok, detail = refus(*lancer("dhsf_template.py", ["--template", "simple", "--output", sortie, "--params", "{}"]))
    assert ok, detail
    assert not os.path.exists(sortie), "le fichier .dhsi a ete ecrit"


@cas("is_dhsf_filename.py : le refus d'un .dhsi renvoie au skill des masques d'impression ; pas de regle de "
     "position ajoutee (un nom de masque ecran valide le reste)")
def cas_nommage():
    code, out, err = lancer("is_dhsf_filename.py", ["--filename", "gtii230la.dhsi"])
    js = json.loads(out)
    assert code == 1 and RENVOI in (js.get("reason") or ""), (code, js)
    code, out, err = lancer("is_dhsf_filename.py", ["--filename", "gtez000_sql.dhsf"])
    assert code == 0 and json.loads(out).get("is_mask") is True, (code, out)


@cas("Non-regression : un masque ecran .dhsf se lit toujours (gabarit livre)")
def cas_dhsf():
    gabarit = os.path.join(SKILL, "templates", "template_simple.dhsf")
    p = os.path.join(TMP, "zzee008.dhsf")
    shutil.copyfile(gabarit, p)
    code, out, err = lancer("dhsf_parser.py", ["--path", p, "--summary"])
    assert code == 0 and RENVOI not in out + err and json.loads(out), (code, err[-200:])


@cas("La page du rich_edit dit qu'elle vaut pour l'ecran, et renvoie au skill livre des masques d'impression")
def cas_page():
    t = " ".join(io.open(RICH, encoding="utf-8").read().split())
    assert ("Cette page vaut pour un masque **ecran** (`.dhsf`). Un `[rich_edit]` de masque d'impression "
            "(`.dhsi`) se lit et se modifie avec le skill `manipulating-dhsi-screens`.") in t, "phrase absente"
    assert os.path.isdir(os.path.join(os.path.dirname(SKILL), RENVOI)), "le skill nomme n'est pas livre"


def main():
    global TMP
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        TMP = tempfile.mkdtemp(prefix="dhsf_imp_")
        try:
            note = fn()
            print("  OK    %s%s" % (titre, (" -- " + note) if note else ""))
        except AssertionError as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s" % (titre, str(e)[:400]))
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
