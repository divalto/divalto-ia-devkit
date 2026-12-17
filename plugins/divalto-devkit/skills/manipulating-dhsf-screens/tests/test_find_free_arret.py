#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`scripts/find_free_arret.py` : le premier numero de point d'arret libre d'une plage.

Regle (#833) : les numeros d'arret 1000 a 1999 sont reserves au specifique ; le
standard X.13 y place peu de numeros, mais il en place -- un numero se verifie pour le masque vise.
L'outil propose le premier numero libre de la plage, en lisant tous les canaux qui arrivent dans
`Harmony.DataArret` (page `reference/bouton-toolbar-arret.md`, § 3).

Ce que la suite garde (masques et sources fabriques, ISO-8859-1 + CRLF, noms `zz*`, repertoire
temporaire supprime) :
  1. `warret=1000`, `1001` dans le masque, `Case Harmony.DataArret = 1002` dans le source -> 1003, rc 0 ;
  2. un second `--masque` (la surcharge, `warret=1003`) compte -> 1004 ;
  3. les canaux de champ et de page : `microbol_click=1000`, `[touches] f5=1001`, `point_arret=1002`,
     `microbol_avant=1003`, `microbol_apres=1004`, `arret=1005` (sous `[param_onglet]`), `arret_dem_saisie=1006`
     (au niveau de la page) comptent -> 1007, chacun rendu avec son canal ;
  4. une garde `Harmony.DataArret in(1000..1500)` prend toute sa plage -> 1501, rendue dans
     `gardes_de_plage` ;
  5. un `Case 1000` sous un `Switch2 Harmony.DataArret` est pris ;
  6. une comparaison a une constante (`= C_ZZ`) n'est pas decidee : `non_resolus`, et 1000 reste propose ;
  7. une ligne commentee (`; Case Harmony.DataArret = 1000`) est ignoree ;
  8. le code du `[diva]` d'un masque est lu ;
  9. une plage pleine -> rc 1, `libres` vide ;
 10. une plage hors 1..65535 -> rc 2 et une erreur qui le dit ; la plage par defaut du script vaut
     1000-1999, et la page le dit (les deux ne peuvent pas diverger) ;
 11. le gabarit `templates/template_zoom_sql.dhsf` (attributs indentes d'un espace) : ses `warret`
     (5, 6, 8, 9, 10) et son `microbol_click=8002` sont lus -- en 1-20, 5 n'est pas propose ;
 12. un `Switch` simple sur `Harmony.DataArret` : `Case <n>`, `Case Vsw = <n>`, `Vsw in (...)` ;
 13. `<Arret>n` d'un bouton ajoute par `XmeToolbarAddButton` ; un `<Arret>` calcule -> `non_resolus` ;
 14. une comparaison `>=` sur `Harmony.DataArret` -> `non_resolus` ;
 15. `Vsw` sous un `Switch Harmony.Key` n'est pas un numero d'arret ;
 16. `If Harmony.Arret = 1000` (sans Data) prend son numero ;
 17. la garde du standard a deux elements, `in(9000..9999, 11000..65000)` (forme `Harmony.DataArret in` et forme
     `Vsw in` sous un `Switch`) : en `--plage 11000-11010`, rc 1, aucun libre ;
 18. le code du `[diva_base]` d'un masque est lu, comme celui du `[diva]` ;
 19. un masque introuvable : rc 2, et l'erreur nomme le fichier ;
 20. la table de `scripts/README.md` inscrit l'outil, avec les options que le script declare ;
 21. la ligne Scripts de `manipulating-dhsf-screens` dans `instructions/CATALOG.md` nomme les scripts du skill.

Lancer :
    py manipulating-dhsf-screens/tests/run_all.py
"""
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SCRIPT = os.path.join(SKILL, "scripts", "find_free_arret.py")
PAGE = os.path.join(SKILL, "reference", "bouton-toolbar-arret.md")
GABARIT = os.path.join(SKILL, "templates", "template_zoom_sql.dhsf")
CAS = []
TMP = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def ecrire(nom, lignes):
    p = os.path.join(TMP[0], nom)
    with open(p, "wb") as f:
        f.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))
    return p


def bouton(n):
    return ["  [item]", "   [param_bouton]", '    wnom=".TOOLBAR"', '    wid_ressource="ZZ%d"' % n,
            "    wetype_trait=arret", "    warret=%d" % n]


def masque(nom, *boutons, page=(), diva=(), diva_base=()):
    lignes = (["[masque]", ' feuille_style="fstylewpf.dhfi"', " type_masque=2", "[page]", " numero=1"]
              + list(page) + ["[ressources]", " [toolbar]", '  ident="ZOOM"'])
    for n in boutons:
        lignes += bouton(n)
    lignes += ["[diva]"] + list(diva) + ["[/diva]", "[diva_base]"] + list(diva_base) + ["[/diva]"]
    return ecrire(nom, lignes)


def source(nom, *corps):
    return ecrire(nom, ["Public Procedure ZoomArret", "Beginp"] + ["\t" + l for l in corps] + ["Endp"])


def lancer(masques, sources=(), plage=None, count=None):
    assert os.path.isfile(SCRIPT), "scripts/find_free_arret.py absent"
    cmd = [sys.executable, "-B", SCRIPT]
    for m in masques:
        cmd += ["--masque", m]
    for s in sources:
        cmd += ["--source", s]
    if plage:
        cmd += ["--plage", plage]
    if count:
        cmd += ["--count", str(count)]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    r = subprocess.run(cmd, capture_output=True, env=env, timeout=60)
    out = r.stdout.decode("utf-8", "replace").strip()
    return r.returncode, (json.loads(out) if out.startswith("{") else {})


@cas("1. le partenaire ajoute un bouton : warret 1000, 1001 au masque, Case Harmony.DataArret = 1002 au source "
     "-> 1003")
def cas1():
    rc, js = lancer([masque("zzez1.dhsf", 1000, 1001)], [source("zztz1.dhsp", "Switch Harmony.Key",
                                                               "Case Harmony.DataArret = 1002", "Endswitch")])
    assert rc == 0 and js.get("libres") == [1003], (rc, js.get("libres"))
    vus = {(r["numero"], r["canal"]) for r in js["pris_dans_la_plage"]}
    assert {(1000, "warret"), (1001, "warret"), (1002, "Harmony.DataArret =")} <= vus, vus
    return "1003, les trois numeros pris rendus avec leur canal"


@cas("2. la surcharge (second --masque) compte : warret=1003 -> 1004")
def cas2():
    rc, js = lancer([masque("zzez2.dhsf", 1000, 1001), masque("zzez2u.dhsf", 1003)],
                    [source("zztz2.dhsp", "Switch Harmony.Key", "Case Harmony.DataArret = 1002", "Endswitch")])
    assert rc == 0 and js.get("libres") == [1004], (rc, js.get("libres"))
    return "1004"


@cas("3. les canaux de champ et de page prennent un numero comme un bouton : microbol_click, microbol_avant, "
     "microbol_apres, [touches], point_arret, arret (onglet), arret_dem_saisie (page)")
def cas3():
    page = [" arret_dem_saisie=1006", " [param_onglet]", '  nom="ZZ"', "  arret=1005",
            " [champ]", "  [presentation]", "   id=2", "  [touches]", "   f5=1001", "  [traitements]",
            "   microbol_avant=1003", "   microbol_apres=1004", "   microbol_click=1000",
            " [champ]", "  [presentation]", "   id=3", "  [traitements]", "   point_arret=1002"]
    rc, js = lancer([masque("zzez3.dhsf", page=page)])
    assert rc == 0 and js.get("libres") == [1007], (rc, js.get("libres"))
    canaux = {r["canal"]: r["numero"] for r in js["pris_dans_la_plage"]}
    attendu = {"microbol_click": 1000, "[touches] f5": 1001, "point_arret": 1002, "microbol_avant": 1003,
               "microbol_apres": 1004, "arret": 1005, "arret_dem_saisie": 1006}
    assert canaux == attendu, canaux
    return "1007 ; canaux %s" % sorted(canaux)


@cas("4. une garde in(1000..1500) prend toute sa plage : 1501, et la garde est rendue")
def cas4():
    rc, js = lancer([masque("zzez4.dhsf")], [source("zztz4.dhsp", "Switch Harmony.Key",
                                                    "Case Harmony.DataArret in (1000..1500)", "Endswitch")])
    assert rc == 0 and js.get("libres") == [1501], (rc, js.get("libres"))
    assert [(g["de"], g["a"]) for g in js["gardes_de_plage"]] == [(1000, 1500)], js.get("gardes_de_plage")
    return "1501"


@cas("5. un Case sous un Switch2 Harmony.DataArret est pris")
def cas5():
    rc, js = lancer([masque("zzez5.dhsf")], [source("zztz5.dhsp", "Switch2 Harmony.DataArret", "Case 1000",
                                                    "\tZz_Traiter", "Endswitch")])
    assert rc == 0 and js.get("libres") == [1001], (rc, js.get("libres"))
    return "1001"


@cas("6. une comparaison a une constante n'est pas decidee : non_resolus, et 1000 reste propose")
def cas6():
    rc, js = lancer([masque("zzez6.dhsf")], [source("zztz6.dhsp", "Switch Harmony.Key",
                                                    "Case Harmony.DataArret = C_ZZ", "Endswitch")])
    assert rc == 0 and js.get("libres") == [1000], (rc, js.get("libres"))
    assert any("C_ZZ" in r["texte"] for r in js["non_resolus"]), js.get("non_resolus")
    return "1000 ; C_ZZ dans non_resolus"


@cas("7. une ligne commentee n'est pas lue")
def cas7():
    rc, js = lancer([masque("zzez7.dhsf")], [source("zztz7.dhsp", "Switch Harmony.Key",
                                                    "; Case Harmony.DataArret = 1000", "Endswitch")])
    assert rc == 0 and js.get("libres") == [1000], (rc, js.get("libres"))
    return "1000"


@cas("8. le code du [diva] d'un masque est lu")
def cas8():
    diva = ["Procedure Champ_Zz_2_Ap", "BeginP", "    If Harmony.DataArret = 1000", "    Endif", "EndP"]
    rc, js = lancer([masque("zzez8.dhsf", diva=diva)])
    assert rc == 0 and js.get("libres") == [1001], (rc, js.get("libres"))
    return "1001"


@cas("9. une plage pleine : rc 1, aucun libre")
def cas9():
    rc, js = lancer([masque("zzez9.dhsf", 1000, 1001)], plage="1000-1001")
    assert rc == 1 and js.get("libres") == [] and js.get("success") is True, (rc, js)
    return "rc 1"


@cas("10. une plage hors 1..65535 est refusee (rc 2) ; la plage par defaut du script est celle que la page "
     "donne au specifique")
def cas10():
    m = masque("zzez10.dhsf")
    for plage in ("0-10", "70000-70010"):
        rc, js = lancer([m], plage=plage)
        assert rc == 2 and js.get("success") is False and "65535" in js.get("error", ""), (plage, rc, js)
    spec = importlib.util.spec_from_file_location("zz_find_free_arret", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    de, a = mod.PLAGE_DEFAUT
    page = io.open(PAGE, encoding="utf-8").read() if os.path.isfile(PAGE) else ""
    assert (de, a) == (1000, 1999), mod.PLAGE_DEFAUT
    assert "**%d a %d**" % (de, a) in page and "[--plage %d-%d]" % (de, a) in page, (
        "la page doit donner la meme plage que le script")
    return "0-10 et 70000-70010 refusees ; defaut %d-%d, ecrit dans la page" % (de, a)


@cas("11. le gabarit de zoom : ses warret et son microbol_click=8002 sont lus (attributs a un espace)")
def cas11():
    rc, js = lancer([GABARIT], plage="1-20", count=20)
    assert rc == 0, (rc, js)
    warret = {r["numero"] for r in js["pris_dans_la_plage"] if r["canal"] == "warret"}
    assert {5, 6, 8, 9, 10} <= warret, warret
    assert 5 not in js["libres"] and js["libres"][0] == 4, js["libres"]
    rc, js = lancer([GABARIT], plage="8000-8010")
    assert any(r["numero"] == 8002 and r["canal"] == "microbol_click" for r in js["pris_dans_la_plage"]), js
    return "warret %s ; 8002 pris ; premier libre en 1-20 : 4" % sorted(warret)


@cas("12. un Switch simple sur Harmony.DataArret : `Case <n>`, `Case Vsw = <n>`, `Vsw in (...)` prennent leur numero "
     "(grtz017_sql.dhsp, grtz012_sql.dhsp rendaient 5001 et 8002 libres)")
def cas12():
    rc, js = lancer([masque("zzez12.dhsf")], [source("zztz12.dhsp", "Switch Harmony.DataArret", "Case 1000",
                                                     "\tZz_A", "Case Vsw = 1001 And Zoom.FlagComboZoom = FALSE", "\tZz_B",
                                                     "Case Harmony.Key = K_F8 Or Vsw in(1002..1003)", "\tZz_C",
                                                     "Endswitch")])
    assert rc == 0 and js.get("libres") == [1004], (rc, js.get("libres"))
    assert [(g["de"], g["a"]) for g in js["gardes_de_plage"]] == [(1002, 1003)], js.get("gardes_de_plage")
    return "1004 ; Case 1000, Vsw = 1001, Vsw in(1002..1003) pris"


@cas("13. un bouton ajoute par XmeToolbarAddButton : `<Arret>n` prend son numero ; un `<Arret>` calcule est rendu "
     "dans non_resolus")
def cas13():
    rc, js = lancer([masque("zzez13.dhsf")], [source("zztz13.dhsp",
                                                     'Params = "<Ident>ZzA<Type>NORMAL<Libelle>Zz<Arret>1000"',
                                                     'XmeToolbarAddButton(IdZz, [ "<Ident>ZzB<Arret>" ToString(C_ZZ) ], '
                                                     'TOOLBAR_LAST_ITEM)')])
    assert rc == 0 and js.get("libres") == [1001], (rc, js.get("libres"))
    assert any(r["canal"].startswith("<Arret>") for r in js["pris_dans_la_plage"]), js["pris_dans_la_plage"]
    assert any(r["canal"] == "<Arret> calcule" for r in js["non_resolus"]), js["non_resolus"]
    return "1001 ; <Arret>1000 pris, <Arret> calcule a verifier"


@cas("14. une comparaison (`>=`, `<=`, `<>`) sur Harmony.DataArret n'est pas resolue : elle est rendue dans "
     "non_resolus, et les limites le disent")
def cas14():
    rc, js = lancer([masque("zzez14.dhsf")], [source("zztz14.dhsp", "If Harmony.DataArret >= 1000", "\tZz",
                                                     "Endif")])
    assert rc == 0 and any(r["canal"] == "comparaison >=" for r in js["non_resolus"]), js.get("non_resolus")
    assert any("comparaison" in l for l in js["limites"]), js["limites"]
    return "comparaison rendue a verifier"


@cas("15. `Vsw` sous un Switch qui n'est pas sur l'arret (Switch Harmony.Key) n'est pas un numero d'arret")
def cas15():
    rc, js = lancer([masque("zzez15.dhsf")], [source("zztz15.dhsp", "Switch Harmony.Key", "Case Vsw = 1000",
                                                     "\tZz", "Endswitch")])
    assert rc == 0 and js.get("libres") == [1000] and not js["pris_dans_la_plage"], (rc, js)
    return "1000 reste libre"


@cas("16. `If Harmony.Arret = <n>` (sans Data) prend son numero, comme Harmony.DataArret")
def cas16():
    rc, js = lancer([masque("zzez16.dhsf")], [source("zztz16.dhsp", "If Harmony.Arret = 1000", "\tZz", "Endif")])
    assert rc == 0 and js.get("libres") == [1001], (rc, js.get("libres"))
    assert any(r["numero"] == 1000 and r["canal"] == "Harmony.Arret =" for r in js["pris_dans_la_plage"]), (
        js["pris_dans_la_plage"])
    return "1001 ; 1000 pris par Harmony.Arret ="


@cas("17. la garde du standard a deux elements, in(9000..9999, 11000..65000) : chaque element est pris -- en "
     "11000-11010, aucun libre (rc 1), sous ses deux formes (Harmony.DataArret in, Vsw in)")
def cas17():
    formes = {"Harmony.DataArret in": ["If Harmony.DataArret in(9000..9999, 11000..65000)",
                                       "\tZoom_Call(Harmony.DataArret)", "Endif"],
              "Vsw in": ["Switch Harmony.DataArret",
                         "Case Harmony.Key = K_F8 Or Vsw in(9000..9999, 11000..65000)\t|\tZoom_Call(Vsw)",
                         "Endswitch"]}
    for i, (nom, corps) in enumerate(sorted(formes.items())):
        rc, js = lancer([masque("zzez17_%d.dhsf" % i)], [source("zztz17_%d.dhsp" % i, *corps)], plage="11000-11010")
        assert rc == 1 and js.get("libres") == [], (nom, rc, js.get("libres"))
        assert [(g["de"], g["a"]) for g in js["gardes_de_plage"]] == [(11000, 65000)], (nom, js.get("gardes_de_plage"))
    return "rc 1 sous les deux formes ; garde 11000..65000 rendue"


@cas("18. le code du [diva_base] d'un masque est lu, comme celui du [diva]")
def cas18():
    base = ["Procedure Champ_Zz_2_Ap", "BeginP", "    If Harmony.DataArret = 1000", "    Endif", "EndP"]
    rc, js = lancer([masque("zzez18.dhsf", diva_base=base)])
    assert rc == 0 and js.get("libres") == [1001], (rc, js.get("libres"))
    return "1001"


@cas("19. un masque introuvable : rc 2, success false, et l'erreur nomme le fichier")
def cas19():
    absent = os.path.join(TMP[0], "zzez19_absent.dhsf")
    rc, js = lancer([absent])
    assert rc == 2 and js.get("success") is False and "zzez19_absent.dhsf" in js.get("error", ""), (rc, js)
    return "rc 2"


@cas("20. la table de scripts/README.md inscrit l'outil, avec les options que le script declare")
def cas20():
    readme = io.open(os.path.join(SKILL, "scripts", "README.md"), encoding="utf-8").read().replace("\r\n", "\n")
    ligne = next((l for l in readme.split("\n") if l.startswith("| `find_free_arret.py` |")), "")
    assert ligne, "aucune ligne `find_free_arret.py` dans la table de scripts/README.md"
    options = set(re.findall(r'add_argument\("(--[a-z-]+)"', io.open(SCRIPT, encoding="utf-8").read()))
    dites = set(re.findall(r"`(--[a-z-]+)`", ligne))
    assert options and dites == options, "options de la table %s, du script %s" % (sorted(dites), sorted(options))
    return "ligne inscrite, options %s" % sorted(options)


@cas("21. la ligne Scripts de manipulating-dhsf-screens dans instructions/CATALOG.md nomme les scripts du skill, "
     "outil compris")
def cas21():
    catalog = os.path.join(os.path.dirname(os.path.dirname(SKILL)), "instructions", "CATALOG.md")
    assert os.path.isfile(catalog), "CATALOG.md introuvable : %s" % catalog
    t = io.open(catalog, encoding="utf-8").read().replace("\r\n", "\n")
    m = re.search(r"(?ms)^### `manipulating-dhsf-screens`\n.*?^- \*\*Scripts\*\* : (.*?)$", t)
    assert m, "section de manipulating-dhsf-screens ou sa ligne Scripts absente de CATALOG.md"
    dits = sorted(re.findall(r"`([^`]+)`", m.group(1)))
    disque = sorted(f for f in os.listdir(os.path.join(SKILL, "scripts")) if f.endswith(".py") and not f.startswith("_"))
    assert dits == disque, "CATALOG.md %s, disque %s" % (dits, disque)
    return "%d scripts, dont find_free_arret.py" % len(disque)


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    TMP.append(tempfile.mkdtemp(prefix="zz_arret_"))
    echecs = []
    try:
        for titre, fn in CAS:
            try:
                print("  OK   %s\n         -> %s" % (titre, fn()))
            except Exception as e:
                echecs.append(titre)
                print("  ECHEC %s\n         %s: %s" % (titre, type(e).__name__, str(e)[:400]))
    finally:
        shutil.rmtree(TMP[0], ignore_errors=True)
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
