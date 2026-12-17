#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ecrire dans un fichier de multi-choix comme l'outil natif (#879 et decisions).

Le cas du partenaire : deux choix reinseres dans le fichier de multi-choix d'un client, sans
date -- le champ `datemc` restait a espaces.

Mesure sur l'outil natif (un multi-choix cree puis modifie dans l'outil) : chaque
enregistrement porte l'heure de son ecriture, FILETIME UTC en octets de poids fort d'abord, et
modifier UN choix redate TOUS les choix du multi-choix. Decisions : faire comme l'outil natif
(date posee si absente, multi-choix redate en entier) ; un choix Normal porte son texte a
l'octet 18 (`choix`, 104 octets) et sa valeur, facultative, a l'octet 131 -- vide, elle vaut
le rang du choix.

La DLL est simulee (`_fausse_dll.py`), fidele a ce qui a ete mesure sur la vraie.

Lancer :
    py writing-isam-files/tests/run_all.py
"""
import datetime
import hashlib
import importlib.util
import io
import json
import os
import shutil
import struct
import sys
import tempfile
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.abspath(os.path.join(HERE, "..", ".."))
SCRIPT = os.path.join(SKILLS, "writing-isam-files", "scripts", "write_isam.py")
STRUCT_E = os.path.join(SKILLS, "writing-isam-files", "scripts", "structures", "structure_gtfdmc_ch60.json")
STRUCT_L = os.path.join(SKILLS, "reading-isam-files", "scripts", "structures", "structure_gtfdmc_ch60.json")
sys.path.insert(0, HERE)
from _fausse_dll import FausseDll  # noqa: E402

_spec = importlib.util.spec_from_file_location("_write_isam", SCRIPT)
W = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(W)
_spec_l = importlib.util.spec_from_file_location(
    "_read_isam", os.path.join(SKILLS, "reading-isam-files", "scripts", "read_isam.py"))
R = importlib.util.module_from_spec(_spec_l)            # la lecture reelle, pour l'aller-retour
_spec_l.loader.exec_module(R)

TAILLE = 420
VIEILLE = bytes.fromhex("01D0994284789D13")         # une date du standard


def choix(ce, nc, texte, date=VIEILLE, valeur=b""):
    b = bytearray(b" " * TAILLE)
    b[0:1] = ce
    b[1:17] = nc.ljust(16)
    b[17:18] = b"1"
    b[18:18 + len(texte)] = texte
    b[123:131] = date
    b[131:131 + len(valeur)] = valeur
    return bytes(b)


def fichier():
    return FausseDll([choix(b"1", b"ZZAUTRE", b"Garde"),
                      choix(b"1", b"ZZTOTO", b"Un"),
                      choix(b"2", b"ZZTOTO", b"Deux"),
                      choix(b"2", b"ZZTOTO", b"Trois"),
                      choix(b"1", b"ZZVOISIN", b"Garde aussi")], [(1, 16)], TAILLE)


def lancer(tmp, dll, donnees, op="insert", structure=None, par_entree=None, dry=False):
    """write_isam.py main() avec la DLL simulee. Rend le JSON de sortie.

    `par_entree` : cles d'entree en plus de `Donnees` (ex. `Rang`), une par entree."""
    if structure is None:
        shutil.copyfile(STRUCT_E, os.path.join(tmp, "s.json"))
    else:
        with open(os.path.join(tmp, "s.json"), "w", encoding="utf-8") as f:
            json.dump(structure, f)
    p = os.path.join(tmp, "e.json")
    entrees = donnees if isinstance(donnees, list) else [donnees]
    plus = par_entree or [{}] * len(entrees)
    with open(p, "w", encoding="utf-8") as f:
        json.dump([dict({"Fichier": os.path.join(tmp, "zzfdmc.dhfi"), "Structure": "s.json",
                         "Key": "Index_A", "Donnees": d}, **x) for d, x in zip(entrees, plus)], f)
    W.load_dll = lambda _p: dll
    W._DEJA_SAUVEGARDES.clear()
    argv, sys.argv = sys.argv, ["write_isam.py", "--params-file", p, "--op", op,
                                "--no-backup", "--skip-dict-check"] + (["--dry-run"] if dry else [])
    out = io.StringIO()
    try:
        with redirect_stdout(out):
            W.main()
    except SystemExit:
        pass
    finally:
        sys.argv = argv
    return json.loads(out.getvalue())


def date(b):
    ticks = struct.unpack(">Q", bytes(b[123:131]))[0]
    return datetime.datetime(1601, 1, 1, tzinfo=datetime.timezone.utc) + \
        datetime.timedelta(microseconds=ticks // 10)


def recent(b):
    return abs((date(b) - datetime.datetime.now(datetime.timezone.utc)).total_seconds()) < 600


CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


@cas("1. #879 : un choix insere sans datemc recoit l'heure de l'ecriture, comme l'outil natif")
def cas1(tmp):
    dll = FausseDll([], [(1, 16)], TAILLE)
    js = lancer(tmp, dll, {"Ce": "1", "Nc": "ZZNEUF", "Type": "1", "choix": "Premier"})
    assert js["success"], js
    e = dll.enr[0]
    assert bytes(e[123:131]) != b" " * 8 and recent(e), (bytes(e[123:131]).hex(), date(e))
    s = json.load(open(STRUCT_E, encoding="utf-8"))
    _rec, avert = W.build_record({"Ce": "1", "Nc": "ZZNEUF"}, s["Structure"], TAILLE)
    assert not [w for w in avert if "datemc" in w], "avertissement trompeur : %s" % avert
    return "datemc = %s (FILETIME, poids fort d'abord)" % bytes(e[123:131]).hex().upper()


@cas("2. Decision : ajouter un choix redate TOUT le multi-choix, et rien d'autre")
def cas2(tmp):
    dll = fichier()
    autres = [bytes(dll.enr[0]), bytes(dll.enr[4])]
    js = lancer(tmp, dll, {"Ce": "2", "Nc": "ZZTOTO", "Type": "1", "choix": "Quatre"})
    assert js["success"], js
    toto = [e for e in dll.enr if bytes(e[1:17]).rstrip() == b"ZZTOTO"]
    assert len(toto) == 4 and all(recent(e) for e in toto), [date(e) for e in toto]
    assert len({bytes(e[123:131]) for e in toto}) == 1, "les choix n'ont pas la meme date"
    assert [bytes(dll.enr[0]), bytes(dll.enr[4])] == autres, "un autre multi-choix a bouge"
    assert js["redates"] == [{"file": js["redates"][0]["file"], "groupe": {"Nc": "ZZTOTO"},
                              "enregistrements": 4}], js["redates"]
    return "4 choix redates, les deux multi-choix voisins intacts"


@cas("3. Decision : une date FOURNIE est ecrite telle quelle, et le multi-choix n'est pas redate")
def cas3(tmp):
    dll = fichier()
    js = lancer(tmp, dll, {"Ce": "2", "Nc": "ZZTOTO", "Type": "1", "choix": "Quatre",
                           "datemc": "01D9EF910F1F5C9D"})
    assert js["success"] and js["redates"] == [], js
    toto = [e for e in dll.enr if bytes(e[1:17]).rstrip() == b"ZZTOTO"]
    assert [bytes(e[123:131]) for e in toto] == [VIEILLE] * 3 + [bytes.fromhex("01D9EF910F1F5C9D")]


@cas("3b. Temoin : une date fournie, et une autre entree du lot SANS date sur le meme multi-choix : tout est redate")
def cas3b(tmp):
    """Le redatage fait comme l'outil natif : il couvre tout le multi-choix, y compris le
    choix dont la date a ete fournie dans le meme lot (documente dans multichoix.md)."""
    dll = fichier()
    js = lancer(tmp, dll, [{"Ce": "2", "Nc": "ZZTOTO", "Type": "1", "choix": "Copie",
                            "datemc": "0102030405060708"},
                           {"Ce": "2", "Nc": "ZZTOTO", "Type": "1", "choix": "Neuf"}])
    assert js["success"] and [r["enregistrements"] for r in js["redates"]] == [5], js
    toto = [e for e in dll.enr if bytes(e[1:17]).rstrip() == b"ZZTOTO"]
    assert all(recent(e) for e in toto) and len({bytes(e[123:131]) for e in toto}) == 1


@cas("4. Decision : le texte d'un choix Normal s'ecrit a l'octet 18 (`choix`, 104 octets), la valeur est facultative")
def cas4(tmp):
    dll = FausseDll([], [(1, 16)], TAILLE)
    long = "Mail envoye 1 fois par jour avec un lien de telechargement direct des messages"
    js = lancer(tmp, dll, {"Ce": "1", "Nc": "ZZLONG", "Type": "1", "choix": long})
    assert js["success"], js
    e = bytes(dll.enr[0])
    assert e[18:18 + len(long)] == long.encode("cp1252") and e[131:211] == b" " * 80, e[:140]
    s = json.load(open(STRUCT_E, encoding="utf-8"))
    champ = {c["Nom"]: c for c in s["Structure"]}
    assert (champ["choix"]["Offset"], champ["choix"]["Taille"]) == (18, 104), champ["choix"]
    assert "rang" in champ["valeur"]["Description"], champ["valeur"]
    return "%d caracteres : au-dela des 32 de choix_enreg" % len(long)


@cas("5. Les deux vues d'une meme zone (choix / choix_enreg) fournies ensemble : REFUS")
def cas5(tmp):
    dll = FausseDll([], [(1, 16)], TAILLE)
    js = lancer(tmp, dll, {"Ce": "1", "Nc": "ZZDEUX", "Type": "1", "choix": "Texte",
                           "choix_enreg": "enreg"})
    assert not js["success"] and dll.enr == [], js
    assert "memes octets" in js["errors"][0]["message"], js["errors"]


@cas("5b. #879 : un choix relu par read_isam.py (les deux vues de sa zone) se reinjecte, octet pour octet")
def cas5b(tmp):
    """read_isam.py rend `choix` ET `choix_enreg`..`choix_ifin`, deux lectures des memes
    octets ; la sous-vue est rendue sans ses espaces de tete. Reinjecter ce qu'on a lu doit
    passer, en insertion comme en mise a jour, sans deplacer un octet."""
    s = json.load(open(STRUCT_L, encoding="utf-8"))
    long = b"Mail envoye 1 fois par jour avec un lien de telechargement direct des messages"
    orig = choix(b"2", b"ZZTOTO", long)
    lu = R.decode_record(orig, s)
    assert lu["choix_enreg"] and lu["choix_donnee"].startswith("un lien"), lu
    dll = FausseDll([], [(1, 16)], TAILLE)
    js = lancer(tmp, dll, dict(lu, Nc="ZZCOPIE"))
    assert js["success"], js
    e = bytes(dll.enr[0])
    assert e[:1] + e[17:] == orig[:1] + orig[17:], [i for i in range(TAILLE) if e[i] != orig[i]]
    dll = FausseDll([], [(1, 16)], TAILLE)                  # vues etroites en tete : meme resultat
    js = lancer(tmp, dll, dict(reversed(list(dict(lu, Nc="ZZCOPIE").items()))))
    assert js["success"] and bytes(dll.enr[0]) == e, js
    seul = choix(b"1", b"ZZSEUL", long)
    dll = FausseDll([seul], [(1, 16)], TAILLE)
    js = lancer(tmp, dll, R.decode_record(seul, s), op="update")
    assert js["success"] and bytes(dll.enr[0]) == seul, js
    neuf = b"A" * 31 + b"B suite du texte, apres la coupure de la vue"   # un espace a l'octet 50
    vues = R.decode_record(choix(b"1", b"ZZSEUL", neuf, date=seul[123:131]), s)
    js = lancer(tmp, dll, vues, op="update")
    assert js["success"] and bytes(dll.enr[0][18:122]) == neuf.ljust(104), bytes(dll.enr[0][18:122])
    return "insertion (deux ordres) et mise a jour : 0 octet deplace"


@cas("5c. Un texte qui commence par des espaces (Type 3 sans enreg, choix « Oui » decale) se relit et se reinjecte intact")
def cas5c(tmp):
    """`choix` sans Type etait rendu sans ses espaces de tete : un choix de Type 3 dont
    `choix_enreg` est vide (21 au standard) etait refuse a la reinjection, un choix Normal
    « Oui » decale (`CPOSTALTYP`) reecrit cadre a gauche, sans un mot. `choix` est de Type C."""
    s = json.load(open(STRUCT_L, encoding="utf-8"))
    type3 = bytearray(choix(b"1", b"ZZBITMAP", b" " * 32 + b"ZZDONNEE"))
    type3[17:18] = b"3"
    for orig in (bytes(type3), choix(b"2", b"ZZPOSTAL", b"  Oui")):
        dll = FausseDll([], [(1, 16)], TAILLE)
        js = lancer(tmp, dll, dict(R.decode_record(orig, s), Nc="ZZCOPIE"))
        assert js["success"], js
        e = bytes(dll.enr[0])
        assert e[:1] + e[17:] == orig[:1] + orig[17:], [i for i in range(TAILLE) if e[i] != orig[i]]


@cas("5d. Deux vues dont l'etroite porte des espaces de tete : insertion et mise a jour ecrivent la meme chose")
def cas5d(tmp):
    for donnees in ({"choix": "ABC", "choix_enreg": "  ABC"}, {"choix_enreg": "  ABC", "choix": "ABC"}):
        dll = FausseDll([], [(1, 16)], TAILLE)
        js = lancer(tmp, dll, dict(donnees, Ce="1", Nc="ZZINS", Type="1"))
        insere = bytes(dll.enr[0][18:122])
        dll = FausseDll([choix(b"1", b"ZZSEUL", b"Ancien")], [(1, 16)], TAILLE)
        js2 = lancer(tmp, dll, dict(donnees, Nc="ZZSEUL"), op="update")
        assert js["success"] and js2["success"], (js, js2)
        assert insere == bytes(dll.enr[0][18:122]) == b"ABC".ljust(104), (insere, bytes(dll.enr[0][18:30]))


@cas("6. Modifier UN choix par son Nc : refus (cle partagee), le multi-choix intact")
def cas6(tmp):
    dll = fichier()
    avant = [bytes(e) for e in dll.enr]
    js = lancer(tmp, dll, {"Nc": "ZZTOTO", "choix": "Lequel ?"}, op="update")
    assert not js["success"] and "Cle partagee" in js["errors"][0]["message"], js
    assert [bytes(e) for e in dll.enr] == avant


@cas("6b. Un multi-choix a UN seul choix se modifie (cle non partagee) : sa date est rafraichie")
def cas6b(tmp):
    dll = fichier()
    avant = bytes(dll.enr[0])
    js = lancer(tmp, dll, {"Nc": "ZZAUTRE", "choix": "Change"}, op="update")
    assert js["success"], js
    e = dll.enr[0]
    assert bytes(e[18:24]) == b"Change" and recent(e), (bytes(e[:30]), date(e))
    assert [x for x in range(TAILLE) if avant[x] != e[x] and not (18 <= x < 24 or 123 <= x < 131)] == []


@cas("6c. Une structure qui horodate SANS redater : date posee a l'insertion, rafraichie a la mise a jour")
def cas6c(tmp):
    """Le redatage du groupe repasse derriere chaque ecriture : il masquerait une date
    manquante a l'insertion ou a la mise a jour. Sans `Redater`, chacune doit tenir seule."""
    dll = FausseDll([choix(b"1", b"ZZSEUL", b"Garde")], [(1, 16)], TAILLE)
    s = json.load(open(STRUCT_E, encoding="utf-8"))
    del s["Redater"]
    s_path = os.path.join(tmp, "s.json")
    json.dump(s, open(s_path, "w", encoding="utf-8"))
    entree = {"Fichier": os.path.join(tmp, "zzfdmc.dhfi"), "Structure": "s.json", "Key": "Index_A"}
    r = W.write_single(dll, 15, dict(entree, Donnees={"Ce": "1", "Nc": "ZZAUTRE", "choix": "X"}),
                       tmp, False, None, True)
    assert r["written"] and r["redater"] is None, r
    nouveau = [e for e in dll.enr if bytes(e[1:17]).rstrip() == b"ZZAUTRE"][0]
    assert recent(nouveau), date(nouveau)
    r = W.update_single(dll, 15, dict(entree, Donnees={"Nc": "ZZSEUL", "choix": "Change"}),
                        tmp, False, None, True)
    seul = [e for e in dll.enr if bytes(e[1:17]).rstrip() == b"ZZSEUL"][0]
    assert r["written"] and recent(seul), (r, date(seul))


@cas("7. La structure du multi-choix est la meme dans le skill de lecture et dans celui d'ecriture")
def cas7(tmp):
    h = {hashlib.sha256(open(p, "rb").read()).hexdigest() for p in (STRUCT_E, STRUCT_L)}
    assert len(h) == 1, "les deux copies divergent"


def textes(dll, nc=b"ZZTOTO"):
    return [bytes(e[18:30]).rstrip() for e in dll.enr if bytes(e[1:17]).rstrip() == nc]


@cas("8. Decision : supprimer le choix de rang 2 le retire, redate le multi-choix et previent de la renumerotation")
def cas8(tmp):
    """Mesure sur l'outil natif : apres la suppression du choix 2, les choix restants sont
    redates et le troisieme garde Ce=2. Une valeur vide valant le rang, '3' vaut desormais 2."""
    dll = fichier()
    autres = [bytes(dll.enr[0]), bytes(dll.enr[4])]
    js = lancer(tmp, dll, {"Nc": "ZZTOTO"}, op="delete", par_entree=[{"Rang": 2}])
    assert js["success"], js
    assert textes(dll) == [b"Un", b"Trois"], textes(dll)
    toto = [e for e in dll.enr if bytes(e[1:17]).rstrip() == b"ZZTOTO"]
    assert [bytes(e[0:1]) for e in toto] == [b"1", b"2"], "Ce a change"
    assert all(recent(e) for e in toto) and len({bytes(e[123:131]) for e in toto}) == 1
    assert [bytes(e) for e in dll.enr if bytes(e[1:17]).rstrip() != b"ZZTOTO"] == autres
    assert [r["enregistrements"] for r in js["redates"]] == [2], js["redates"]
    msg = " ".join(a["message"] for a in js["avertissements"])
    assert "'Trois' : 3 -> 2" in msg, js["avertissements"]
    return msg[:90] + "..."


@cas("9. Rang 0, rang au-dela du multi-choix, rang non entier : refus, fichier intact, rien redate")
def cas9(tmp):
    for rang, attendu in ((0, "a partir de 1"), (4, "n'a que 3 choix"), ("deux", "entier attendu"),
                          (2.5, "entier attendu"), (True, "entier attendu")):
        dll = fichier()
        avant = [bytes(e) for e in dll.enr]
        js = lancer(tmp, dll, {"Nc": "ZZTOTO"}, op="delete", par_entree=[{"Rang": rang}])
        assert not js["success"] and attendu in js["errors"][0]["message"], (rang, js)
        assert [bytes(e) for e in dll.enr] == avant and js["redates"] == [], rang


@cas("10. Des valeurs explicites ne bougent pas : pas d'avertissement de renumerotation")
def cas10(tmp):
    dll = FausseDll([choix(b"1", b"ZZTOTO", b"Un", valeur=b"10"),
                     choix(b"2", b"ZZTOTO", b"Deux", valeur=b"20"),
                     choix(b"2", b"ZZTOTO", b"Trois", valeur=b"30")], [(1, 16)], TAILLE)
    js = lancer(tmp, dll, {"Nc": "ZZTOTO"}, op="delete", par_entree=[{"Rang": 2}])
    assert js["success"] and textes(dll) == [b"Un", b"Trois"], js
    assert js["avertissements"] == [], js["avertissements"]


@cas("11. Le texte fourni avec le rang doit etre celui du choix : un lot « rang 2 puis rang 3 » ne vise pas l'ancien 4")
def cas11(tmp):
    dll = FausseDll([choix(b"1", b"ZZTOTO", b"Un"), choix(b"2", b"ZZTOTO", b"Deux"),
                     choix(b"2", b"ZZTOTO", b"Trois"), choix(b"2", b"ZZTOTO", b"Quatre")],
                    [(1, 16)], TAILLE)
    js = lancer(tmp, dll, [{"Nc": "ZZTOTO", "choix": "Deux"}, {"Nc": "ZZTOTO", "choix": "Trois"}],
                op="delete", par_entree=[{"Rang": 2}, {"Rang": 3}])
    assert not js["success"] and js["written"] == 1, js
    assert "ce choix est 'Quatre', pas 'Trois'" in js["errors"][0]["message"], js["errors"]
    assert textes(dll) == [b"Un", b"Trois", b"Quatre"], textes(dll)


@cas("12. Le choix change entre le releve et la suppression : refus, rien n'est supprime")
def cas12(tmp):
    class Concurrente(FausseDll):
        """Un autre poste modifie le choix vise entre le releve et la suppression."""
        def xisam_tpreadlong(self, t, tdf, rec, lg, mode):
            if mode[0] == ord("R") and not getattr(self, "fait", False):
                self.fait = True
                [e for e in self.enr if bytes(e[18:22]) == b"Deux"][0][18:22] = b"DEUX"
            return FausseDll.xisam_tpreadlong(self, t, tdf, rec, lg, mode)
    dll = Concurrente(fichier().enr, [(1, 16)], TAILLE)
    js = lancer(tmp, dll, {"Nc": "ZZTOTO"}, op="delete", par_entree=[{"Rang": 2}])
    assert not js["success"] and "pas celui du releve" in js["errors"][0]["message"], js
    assert textes(dll) == [b"Un", b"DEUX", b"Trois"], textes(dll)


@cas("12b. --dry-run : le retrait par rang est annonce, rien ne bouge, et la sortie dit que le rang n'est pas verifie")
def cas12b(tmp):
    dll = fichier()
    avant = [bytes(e) for e in dll.enr]
    js = lancer(tmp, dll, {"Nc": "ZZTOTO"}, op="delete", par_entree=[{"Rang": 2}], dry=True)
    assert js["success"] and not js.get("redates"), js
    assert [bytes(e) for e in dll.enr] == avant
    assert "n'est pas verifiee" in " ".join(a["message"] for a in js.get("avertissements", [])), js


@cas("12c. Une cle non encodable dans un lot de retraits : l'entree est refusee, le lot continue et rend son rapport")
def cas12c(tmp):
    """Le lot plantait en cours de route (trace Python, aucun JSON) apres avoir retire le
    choix de l'entree precedente, sans redater ; l'apercu repondait succes."""
    for dry in (True, False):
        dll = fichier()
        js = lancer(tmp, dll, [{"Nc": "ZZTOTO"}, {"Nc": "ZZ✓"}], op="delete",
                    par_entree=[{"Rang": 2}, {"Rang": 2}], dry=dry)
        assert not js["success"] and "non encodable" in js["errors"][0]["message"], (dry, js)
    assert textes(dll) == [b"Un", b"Trois"], textes(dll)
    assert [r["enregistrements"] for r in js["redates"]] == [2], js["redates"]


@cas("13. Une structure qui ne declare pas de liste ordonnee : `Rang` refuse")
def cas13(tmp):
    s = json.load(open(STRUCT_E, encoding="utf-8"))
    s.pop("Rang", None)
    dll = fichier()
    avant = [bytes(e) for e in dll.enr]
    js = lancer(tmp, dll, {"Nc": "ZZTOTO"}, op="delete", structure=s, par_entree=[{"Rang": 2}])
    assert not js["success"] and "liste ordonnee" in js["errors"][0]["message"], js
    assert [bytes(e) for e in dll.enr] == avant


@cas("13b. `Rang` hors --op delete : refus, rien n'est ecrit (il etait ignore en silence)")
def cas13b(tmp):
    for op, donnees in (("insert", {"Ce": "2", "Nc": "ZZTOTO", "Type": "1", "choix": "Quatre"}),
                        ("update", {"Nc": "ZZAUTRE", "choix": "Change"})):
        dll = fichier()
        avant = [bytes(e) for e in dll.enr]
        js = lancer(tmp, dll, donnees, op=op, par_entree=[{"Rang": 1}])
        assert not js["success"] and "reserve a --op delete" in js["errors"][0]["message"], (op, js)
        assert [bytes(e) for e in dll.enr] == avant, op


@cas("14. Decision : retirer le PREMIER choix fait du deuxieme le premier (Ce=1), qui garde la definition")
def cas14(tmp):
    """Mesure sur l'outil natif : le choix 1 de TOTO retire, le choix restant passe en Ce=1,
    a l'emplacement du premier. `modbitmap` n'est rempli, au standard, que sur le premier
    enregistrement : il reste celui de la definition."""
    premier = bytearray(choix(b"1", b"ZZTOTO", b"Un"))
    premier[122] = 0
    dll = FausseDll([choix(b"1", b"ZZAUTRE", b"Garde"), bytes(premier),
                     choix(b"2", b"ZZTOTO", b"Deux"), choix(b"2", b"ZZTOTO", b"Trois")], [(1, 16)], TAILLE)
    autre = bytes(dll.enr[0])
    js = lancer(tmp, dll, {"Nc": "ZZTOTO", "choix": "Un"}, op="delete", par_entree=[{"Rang": 1}])
    assert js["success"], js
    toto = [e for e in dll.enr if bytes(e[1:17]).rstrip() == b"ZZTOTO"]
    assert textes(dll) == [b"Deux", b"Trois"], textes(dll)
    assert [bytes(e[0:1]) for e in toto] == [b"1", b"2"], [bytes(e[0:1]) for e in toto]
    assert toto[0][122] == 0 and toto[1][122] == 0x20, "modbitmap de la definition perdu"
    assert all(recent(e) for e in toto) and bytes(dll.enr[0]) == autre
    msg = " ".join(a["message"] for a in js["avertissements"])
    assert "'Deux' : 2 -> 1, 'Trois' : 3 -> 2" in msg, msg
    return "Deux passe en Ce=1, modbitmap garde, Trois en Ce=2"


@cas("15. Rang 1 d'un multi-choix a UN choix, ou structure sans `Definition` : refus, rien ne bouge")
def cas15(tmp):
    dll = fichier()
    avant = [bytes(e) for e in dll.enr]
    js = lancer(tmp, dll, {"Nc": "ZZAUTRE"}, op="delete", par_entree=[{"Rang": 1}])
    assert not js["success"] and "qu'un choix" in js["errors"][0]["message"], js
    s = json.load(open(STRUCT_E, encoding="utf-8"))
    s.get("Rang", {}).pop("Definition", None)
    js = lancer(tmp, dll, {"Nc": "ZZTOTO"}, op="delete", structure=s, par_entree=[{"Rang": 1}])
    assert not js["success"] and "Definition" in js["errors"][0]["message"], js
    assert [bytes(e) for e in dll.enr] == avant


@cas("16. La lettre de l'index declare part dans la cle : une lettre que le fichier n'a pas ne trouve rien")
def cas16(tmp):
    """La fausse DLL ignorait la lettre : remplacer la lettre de toutes les cles du script
    laissait les suites vertes, alors qu'avec la vraie DLL (code 2) tout echouerait."""
    s = json.load(open(STRUCT_E, encoding="utf-8"))
    s["Keys"]["Index_A"]["Letter"] = "Z"
    dll = fichier()
    avant = [bytes(e) for e in dll.enr]
    js = lancer(tmp, dll, {"Nc": "ZZAUTRE", "choix": "Change"}, op="update", structure=s)
    assert not js["success"] and [bytes(e) for e in dll.enr] == avant, js
    js = lancer(tmp, dll, {"Nc": "ZZAUTRE", "choix": "Change"}, op="update")
    assert js["success"] and bytes(dll.enr[0][18:24]) == b"Change", js


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        tmp = tempfile.mkdtemp(prefix="isam_dmc_")
        try:
            note = fn(tmp)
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
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        for t in echecs:
            print("  - " + t)
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
