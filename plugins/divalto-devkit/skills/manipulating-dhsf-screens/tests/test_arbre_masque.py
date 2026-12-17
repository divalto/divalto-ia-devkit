#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""L'arbre que rend dhsf_parser.py : la presentation d'une grille_wpf, les boutons des ressources, les
declarations du [diva].

Trois lectures rendaient un arbre faux sans le dire :
- le [presentation] d'une [cellule] ecrasait celui de sa grille_wpf : les 397 grilles du standard X.13
  sortaient avec l'id, la position et la taille de leur derniere cellule, si bien qu'aucun
  `grille_parent` de panel ne designait plus sa grille et que deux grilles d'une page partageaient
  l'id 1 ;
- les attributs d'un [param_bouton] de toolbar ou de menu, un espace sous lui comme dans tout le
  standard, etaient ranges sur l'[item] et `param_bouton` sortait vide (#566) ;
- `Module` / `Include` n'etaient lus que dans cette casse (le compilateur n'en tient pas compte), un
  `Include` qu'entre guillemets doubles, un nom de module gardait ses guillemets ; `Public Record` et
  `Public RecordSql` n'etaient lus que dans cette casse.
Masques fabriques aux noms neutres, ISO-8859-1 + CRLF.

Lancer :
    py manipulating-dhsf-screens/tests/test_arbre_masque.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "scripts"))
PARSER = os.path.join(SCRIPTS, "dhsf_parser.py")
MODIF = os.path.join(SCRIPTS, "dhsf_modify.py")
CAS = []
TMP = None

ENTETE = """;>xwin4obj 1.0 20260101000000
[masque]
 libelle="ZZ exemple"
 dernier_id=40
 dernier_id_page=2
[enregistrements]
"""

PAGE_2 = """[page]
 numero=2
 libelle="Panel"
 nb_lig=30
 nb_col=90
 ident_unique=2
"""


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def grille(gid, pos, taille, cellules):
    """Une grille_wpf a une ligne ; `cellules` = [(id, position, taille), ...]."""
    texte = (" [grille_wpf]\n  [presentation]\n   position=%s\n   taille=%s\n   id=%d\n   wstyle=\"STD\"\n"
             "  [param_grille]\n   nblig=1\n   nbcol=%d\n  [lignes_grille]\n   [ligne]\n    [param_ligne]\n"
             "     taillemode=rien\n    [cellules_ligne]\n" % (pos, taille, gid, len(cellules)))
    for cid, cpos, ctaille in cellules:
        texte += ("     [cellule]\n      [presentation]\n       position=%s\n       taille=%s\n       id=%d\n"
                  "      [param_cellule]\n       taillemode=rien\n" % (cpos, ctaille, cid))
    return texte


def ecrire(nom, corps):
    p = os.path.join(TMP, nom)
    with open(p, "wb") as f:
        f.write((ENTETE + corps).replace("\r\n", "\n").replace("\n", "\r\n").encode("iso-8859-1"))
    return p


def arbre(p):
    r = subprocess.run([sys.executable, PARSER, "--path", p], capture_output=True)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[:400]
    return json.loads(r.stdout.decode("utf-8"))


def page_grilles(*grilles):
    return ("[page]\n numero=1\n libelle=\"Grilles\"\n nb_lig=30\n nb_col=90\n ident_unique=1\n"
            + "".join(grilles))


@cas("une grille_wpf porte l'id, la position, la taille et le style de SON [presentation], pas ceux de "
     "ses cellules : le `grille_parent` du panel la designe, deux grilles d'une page ne partagent plus "
     "d'id")
def cas_grille():
    panel = (" [panel_wpf]\n  [presentation]\n   position=6,6\n   taille=222,160\n   id=32\n"
             "   grille_parent=31,0,0\n   wstyle=\"STD\"\n  [param_panel]\n   page=2\n")
    p = ecrire("zzgrille.dhsf", page_grilles(
        grille(31, "3,3", "228,354", [(1, "0,0", "228,170"), (2, "0,170", "228,184")]),
        grille(33, "240,3", "20,100", [(1, "0,0", "20,50"), (2, "0,50", "20,50")]), panel) + PAGE_2)
    t = arbre(p)
    objets = t["pages"][0]["elements"]
    g = [o for o in objets if o["type"] == "grille_wpf"]
    assert len(g) == 2, "deux grilles attendues : %s" % [o["type"] for o in objets]
    assert g[0]["id"] != g[1]["id"], "deux grilles de la page sous un meme id : %s" % [o["id"] for o in g]
    vu =[(o["id"], o["position"], o["taille"], o["wstyle"]) for o in g]
    assert vu == [(31, [3, 3], [228, 354], "STD"), (33, [240, 3], [20, 100], "STD")], (
        "chaque grille doit porter son propre [presentation] : %s" % vu)
    assert g[0]["sub_sections"]["presentation"].get("id") == "31", g[0]["sub_sections"]["presentation"]
    panel = [o for o in objets if o["type"] == "panel_wpf"][0]
    cible = int(panel["sub_sections"]["presentation"]["grille_parent"].split(",")[0])
    assert cible in [o["id"] for o in g], "grille_parent=%d ne designe aucune grille lue (%s)" % (
        cible, [o["id"] for o in g])
    assert t["metrics"]["max_id_found"] == 33, t["metrics"]["max_id_found"]
    return "grilles 31 et 33, panel rattache a 31, plus grand id lu 33"


@cas("le clip grille juge la grille sur ses coordonnees : une grille qui deborde la page (X 373 > 360) "
     "est signalee meme si sa cellule tient ; une grille qui tient ne l'est pas, meme si sa derniere "
     "cellule, lue a sa place, debordait")
def cas_clip():
    def clip(p):
        r = subprocess.run([sys.executable, MODIF, "--path", p, "--action", "validate", "--params", "{}",
                            "--no-backup"], capture_output=True)
        js = json.loads(r.stdout.decode("utf-8", "replace"))
        return [(v["rule"], v["type"], v["id"]) for v in js["violations"]]
    deborde = clip(ecrire("zzdeborde.dhsf", page_grilles(
        grille(31, "3,3", "228,370", [(1, "0,0", "228,354")])) + PAGE_2))
    assert deborde == [("DHSF04", "grille_wpf", 31)], "la grille 31 deborde (3 + 370 > 90 x 4) : %s" % deborde
    tient = clip(ecrire("zztient.dhsf", page_grilles(
        grille(31, "3,3", "228,354", [(1, "0,0", "228,180"), (2, "0,200", "228,170")])) + PAGE_2))
    assert tient == [], "la grille 31 tient (3 + 354 <= 360) : %s" % tient
    return "DHSF04 sur la grille qui deborde, rien sur celle qui tient"


@cas("#566 -- les attributs d'un [param_bouton] de toolbar, un espace sous lui (forme du standard), lui "
     "appartiennent ; ceux de l'[item] restent a l'item ; deux espaces sous lui, ils sont lus aussi")
def cas_boutons():
    ressources = """[ressources]
 [toolbar]
  ident="ZZBARRE"
  [item]
   niveau=2
   [param_bouton]
    wnom=".TOOLBAR"
    wid_ressource="ZZPREMIER"
    warret=5000
   [info_bulle]
   texte="Premier"
  [item]
   type=sep
   dessin=sep
   [param_bouton]
    wnom=""
    wid_ressource="ZZSEP"
  [item]
   [param_bouton]
     wnom="ZZTROIS"
     wid_ressource="ZZTROIS"
"""
    p = ecrire("zzboutons.dhsf", "[page]\n numero=1\n libelle=\"P\"\n nb_lig=30\n nb_col=90\n ident_unique=1\n"
               + ressources)
    items = arbre(p)["ressources"]["toolbars"][0]["items"]
    assert len(items) == 3, "trois items attendus : %s" % items
    pb = [it.get("param_bouton") for it in items]
    assert pb == [{"wnom": ".TOOLBAR", "wid_ressource": "ZZPREMIER", "warret": "5000"},
                  {"wnom": "", "wid_ressource": "ZZSEP"},
                  {"wnom": "ZZTROIS", "wid_ressource": "ZZTROIS"}], "param_bouton mal lus : %s" % pb
    propres = [{k: v for k, v in it.items() if k not in ("line_start", "param_bouton")} for it in items]
    assert propres == [{"niveau": "2", "info_bulle": "Premier"}, {"type": "sep", "dessin": "sep"}, {}], (
        "l'item ne doit garder que ses propres attributs : %s" % propres)
    return "3 boutons, identifiants dans param_bouton, niveau / type / dessin sur l'item"


@cas("Module / Include en casse libre, entre guillemets doubles, simples ou sans guillemets, suivis ou non "
     "d'un commentaire ; noms rendus sans guillemets ; une ligne commentee ne compte pas ; Public Record et "
     "Public RecordSql en casse libre")
def cas_declarations():
    diva = """[diva]
;Module "zzcommente.dhop"
Module "zza.dhop"
module 'zzb.dhop'
MODULE zzc.dhop ; commentaire
Module\t"zzd.dhop "
Include "zza.dhsp"
include 'zzb.dhsp'
INCLUDE\tzzc.dhsp
Public Record "zz.dhsd" ZZ zz
public record "zz.dhsd" ZZ zz2
Public RecordSql "zz.dhoq" ZZRS zzrs
PUBLIC RECORDSQL "zz.dhoq" ZZRS zzrs2
[/diva]
"""
    p = ecrire("zzdiva.dhsf", "[page]\n numero=1\n libelle=\"P\"\n nb_lig=30\n nb_col=90\n ident_unique=1\n"
               + diva)
    t = arbre(p)
    d = t["diva"]
    assert d["modules"] == ["zza.dhop", "zzb.dhop", "zzc.dhop", "zzd.dhop"], "modules : %s" % d["modules"]
    assert d["includes"] == ["zza.dhsp", "zzb.dhsp", "zzc.dhsp"], "includes : %s" % d["includes"]
    assert len(d["records"]) == 2 and len(d["recordsql"]) == 2, "records %s / recordsql %s" % (
        d["records"], d["recordsql"])
    m = t["metrics"]
    assert (m["modules_count"], m["includes_count"]) == (4, 3), (m["modules_count"], m["includes_count"])
    return "4 modules, 3 includes, 2 Record, 2 RecordSql"


def main():
    global TMP
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        TMP = tempfile.mkdtemp(prefix="arbre_")
        try:
            note = fn()
            print("  OK   %s" % titre)
            if note:
                print("         -> %s" % note)
        except AssertionError as e:
            echecs.append(titre)
            print("  ECHEC %s" % titre)
            print("         %s" % str(e)[:600])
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
