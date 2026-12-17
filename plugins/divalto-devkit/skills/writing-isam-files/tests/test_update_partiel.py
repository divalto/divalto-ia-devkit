#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`write_isam.py --op update` : un aller-retour fidele (#976).

Le cas du partenaire : sur un choix de menu (table M2), changer un seul champ (`Enchain`)
en relisant l'enregistrement avec `read_isam.py` puis en le reinjectant. L'outil reconstruisait
l'enregistrement depuis un buffer d'espaces : tout champ absent etait efface, et la valeur
relue -- privee de ses espaces de tete par la lecture -- deplacait le contenu. Mesure avec la
vraie DLL sur une copie du menu : 15 octets modifies pour 1 voulu, reponse « succes ».

Aussi garde : une cle que portent plusieurs enregistrements est refusee en update et en
delete (defaut ancien : l'outil visait en silence le dernier d'entre eux) ; `ProductCode`
declare cadre a droite dans les trois copies de la structure M2.

La DLL est simulee (`_fausse_dll.py`), fidele a ce qui a ete mesure sur la vraie.

Lancer :
    py writing-isam-files/tests/run_all.py
"""
import hashlib
import importlib.util
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.abspath(os.path.join(HERE, "..", ".."))
SCRIPT = os.path.join(SKILLS, "writing-isam-files", "scripts", "write_isam.py")
sys.path.insert(0, HERE)
from _fausse_dll import FausseDll  # noqa: E402

_spec = importlib.util.spec_from_file_location("_write_isam", SCRIPT)
W = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(W)

# Une table de menu reduite, calquee sur M2 : Echange porte un padding de TETE,
# ProduitNo et ProductCode sont cadres a droite.
CHAMPS = [
    {"Nom": "Ce", "Offset": 0, "Taille": 1},
    {"Nom": "Reg", "Offset": 1, "Taille": 8},
    {"Nom": "Ordre", "Offset": 9, "Taille": 8, "Justify": "right"},
    {"Nom": "Lib", "Offset": 17, "Taille": 20},
    {"Nom": "Enchain", "Offset": 37, "Taille": 8},
    {"Nom": "Echange", "Offset": 45, "Taille": 30},
    {"Nom": "ProductCode", "Offset": 75, "Taille": 8, "Justify": "right"},
]
TAILLE = 83
STRUCTURE = {"TailleEnreg": TAILLE, "Structure": CHAMPS,
             "Keys": {"Index_A_M2": {"Letter": "A", "Fields": ["Ce", "Reg", "Ordre"]}}}
CLE = [(0, 1), (1, 8), (9, 8)]


def enreg(reg, ordre, lib, enchain, echange, produit):
    b = bytearray(b" " * TAILLE)
    for (o, t), v in zip([(0, 1), (1, 8), (9, 8), (17, 20), (37, 8), (45, 30), (75, 8)],
                         [b"2", reg.ljust(8), ordre.rjust(8), lib.ljust(20), enchain.ljust(8),
                          echange, produit.rjust(8)]):
        b[o:o + t] = v[:t].ljust(t)
    return bytes(b)


def fichier():
    return FausseDll([
        enreg(b"ZZMENU", b"10", b"Premier choix", b"18966", b"   zone avec tete   ", b"10999"),
        enreg(b"ZZMENU", b"20", b"Second choix", b"18967", b"  autre zone", b"10999"),
    ], CLE, TAILLE)


def entree(tmp, donnees):
    p = os.path.join(tmp, "s.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(STRUCTURE, f)
    return {"Fichier": os.path.join(tmp, "x.dhfi"), "Structure": "s.json", "Key": "Index_A_M2",
            "Donnees": donnees}


def lu_comme_read_isam(b):
    """Ce que read_isam.py rend : chaque champ sans ses espaces (strip)."""
    return {c["Nom"]: b[c["Offset"]:c["Offset"] + c["Taille"]].decode("cp1252").strip() for c in CHAMPS}


def differences(a, b):
    return [c["Nom"] for c in CHAMPS
            if a[c["Offset"]:c["Offset"] + c["Taille"]] != b[c["Offset"]:c["Offset"] + c["Taille"]]]


CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


@cas("1. #976 : relire puis reinjecter en changeant Enchain -- seul Enchain change")
def cas1(tmp):
    dll = fichier()
    avant = bytes(dll.enr[0])
    donnees = lu_comme_read_isam(avant)
    donnees["Enchain"] = "29765"
    r = W.update_single(dll, 15, entree(tmp, donnees), tmp, False, None, True)
    assert r["written"], r
    apres = bytes(dll.enr[0])
    assert differences(avant, apres) == ["Enchain"], differences(avant, apres)
    octets = sum(1 for x, y in zip(avant, apres) if x != y)
    assert octets <= 5, "%d octets modifies" % octets
    assert bytes(dll.enr[1]) == enreg(b"ZZMENU", b"20", b"Second choix", b"18967",
                                      b"  autre zone", b"10999")
    return "%d octet(s) modifie(s), tous dans Enchain" % octets


@cas("2. #976 : un champ ABSENT de Donnees garde ses octets (il etait efface)")
def cas2(tmp):
    dll = fichier()
    avant = bytes(dll.enr[0])
    r = W.update_single(dll, 15, entree(tmp, {"Ce": "2", "Reg": "ZZMENU", "Ordre": "10",
                                               "Lib": "Libelle change"}), tmp, False, None, True)
    assert r["written"], r
    assert differences(avant, bytes(dll.enr[0])) == ["Lib"], differences(avant, bytes(dll.enr[0]))


@cas("3. Vider un champ reste possible : \"\" pour un champ non vide")
def cas3(tmp):
    dll = fichier()
    r = W.update_single(dll, 15, entree(tmp, {"Ce": "2", "Reg": "ZZMENU", "Ordre": "10",
                                               "Enchain": ""}), tmp, False, None, True)
    assert r["written"], r
    assert bytes(dll.enr[0][37:45]) == b" " * 8, bytes(dll.enr[0][37:45])


@cas("4. Defaut ancien : une cle portee par plusieurs enregistrements est REFUSEE (update et delete)")
def cas4(tmp):
    dll = FausseDll([enreg(b"ZZMENU", b"10", b"Un", b"1", b"", b"1"),
                     enreg(b"ZZMENU", b"10", b"Deux", b"2", b"", b"2")], CLE, TAILLE)
    avant = [bytes(e) for e in dll.enr]
    donnees = {"Ce": "2", "Reg": "ZZMENU", "Ordre": "10", "Lib": "Vise lequel ?"}
    r = W.update_single(dll, 15, entree(tmp, donnees), tmp, False, None, True)
    assert not r["written"] and "Cle partagee" in r["message"], r
    r = W.delete_single(dll, 15, entree(tmp, donnees), tmp, False, None, True)
    assert not r["written"] and "Cle partagee" in r["message"], r
    assert [bytes(e) for e in dll.enr] == avant
    return "avant : le dernier des deux etait modifie, sans un mot"


@cas("5. Temoin : une cle unique se met a jour et se supprime (la sonde ne bloque pas)")
def cas5(tmp):
    dll = fichier()
    r = W.update_single(dll, 15, entree(tmp, {"Ce": "2", "Reg": "ZZMENU", "Ordre": "20",
                                               "Lib": "Vise"}), tmp, False, None, True)
    assert r["written"] and bytes(dll.enr[1][17:21]) == b"Vise", (r, bytes(dll.enr[1]))
    r = W.delete_single(dll, 15, entree(tmp, {"Ce": "2", "Reg": "ZZMENU", "Ordre": "10"}),
                        tmp, False, None, True)
    assert r["written"] and len(dll.enr) == 1 and bytes(dll.enr[0][9:17]) == b"      20", r


@cas("6. #976 : ProductCode cadre a droite, et identique, dans les quatre copies de la structure M2")
def cas6(tmp):
    copies = [os.path.join(SKILLS, "reading-isam-files", "scripts", "structures", "structure_xmenuf_m2.json"),
              os.path.join(SKILLS, "writing-isam-files", "scripts", "structures", "structure_xmenuf_m2.json"),
              os.path.join(SKILLS, "writing-isam-files", "scripts", "data", "structure_xmenuf_m2.json"),
              os.path.join(SKILLS, "allocating-menu-enrno", "scripts", "structure_xmenuf_m2.json")]
    empreintes = {hashlib.sha256(open(p, "rb").read()).hexdigest() for p in copies}
    assert len(empreintes) == 1, "les copies divergent"
    s = json.load(open(copies[0], encoding="utf-8"))
    pc = [c for c in s["Structure"] if c["Nom"] == "ProductCode"][0]
    assert pc.get("Justify") == "right", pc
    assert W.encoder_champ("10999", pc) == b"   10999"


@cas("7. Defaut ancien : les cinq champs numeriques de M4 cadres a droite, deux copies identiques")
def cas7(tmp):
    copies = [os.path.join(SKILLS, s, "scripts", "structures", "structure_a5f_m4.json")
              for s in ("reading-isam-files", "writing-isam-files")]
    assert len({hashlib.sha256(open(p, "rb").read()).hexdigest() for p in copies}) == 1
    champs = {c["Nom"]: c for c in json.load(open(copies[0], encoding="utf-8"))["Structure"]}
    for nom in ("ZoomNum", "Ordre", "SceNoCle", "ZoomAide", "ProductCode"):
        assert champs[nom].get("Justify") == "right", nom
    assert W.encoder_champ("131", champs["ZoomNum"]) == b"  131"
    return "numeriques au dictionnaire, cadres a droite dans les 2 472 enregistrements M4 du standard"


@cas("7b. Defaut ancien : ZoomNum et Ordre de M1 cadres a droite, deux copies identiques")
def cas7b(tmp):
    copies = [os.path.join(SKILLS, s, "scripts", "structures", "structure_a5f_m1.json")
              for s in ("reading-isam-files", "writing-isam-files")]
    assert len({hashlib.sha256(open(p, "rb").read()).hexdigest() for p in copies}) == 1, "copies divergentes"
    champs = {c["Nom"]: c for c in json.load(open(copies[0], encoding="utf-8"))["Structure"]}
    assert [champs[n].get("Justify") for n in ("ZoomNum", "Ordre")] == ["right", "right"]
    assert W.encoder_champ("131", champs["ZoomNum"]) == b"  131"
    return "numeriques au dictionnaire (5,0 et 8,0) ; aucune valeur cadree a gauche sur 4 546 M1 du standard"


@cas("8. Defaut ancien : les index B et C de M2 sont ceux du dictionnaire -- un choix a cle A partagee se vise par son EnrNo")
def cas8(tmp):
    """Au standard X.13, deux paires de choix du menu partagent (Ce, Reg, Ordre) : la cle A les
    refuse. Au dictionnaire, l'index C porte `EnrNo` seul et l'index B `Mnemo` seul (`Ce` n'y
    est qu'une condition, `CLE=Xmenuf,C,Ce,2,...`) ; la structure mettait `Ce` en tete, la
    sonde les refutait toutes deux, et aucune voie ne restait vers ces choix."""
    s_path = os.path.join(SKILLS, "writing-isam-files", "scripts", "structures", "structure_xmenuf_m2.json")
    s = json.load(open(s_path, encoding="utf-8"))
    assert (s["Keys"]["Index_B"]["Fields"], s["Keys"]["Index_C"]["Fields"]) == (["Mnemo"], ["EnrNo"]), s["Keys"]
    champs = {c["Nom"]: c for c in s["Structure"]}

    def choix_menu(enrno, lib):
        b = bytearray(b" " * s["TailleEnreg"])
        for nom, v in (("Ce", "2"), ("Reg", "ZZMENU"), ("Ordre", "160"), ("EnrNo", enrno), ("Lib", lib)):
            c = champs[nom]
            b[c["Offset"]:c["Offset"] + c["Taille"]] = W.encoder_champ(v, c)
        return bytes(b)

    dll = FausseDll([choix_menu("552", "Un"), choix_menu("1373", "Deux")], [(797, 9)],
                    s["TailleEnreg"], lettre="C")
    shutil.copyfile(s_path, os.path.join(tmp, "s.json"))
    e = {"Fichier": os.path.join(tmp, "g3f.dhfi"), "Structure": "s.json", "Key": "Index_C",
         "Donnees": {"EnrNo": "552", "Lib": "Change"}}
    r = W.update_single(dll, 15, e, tmp, False, None, True)
    assert r["written"], r
    assert [bytes(x[17:23]) for x in dll.enr] == [b"Change", b"Deux  "], [bytes(x[17:23]) for x in dll.enr]


@cas("9. Defaut ancien : ChoixActif / ChoixVisible valent 1 = non, 2 = oui, dans toutes les copies de la structure M2 "
     "et dans les fichiers de donnees d'exemple")
def cas9(tmp):
    """Le standard X.13 dit Non = 1, Oui = 2 : `a5tc900.dhsp` (`const Non = 1`, `const Oui = 2`) et le
    libelle du dictionnaire (`a5dd.dhsd`, `Nom=ChoixActif,Choix actif non/oui`). Sur le menu livre
    `g3f.dhfi`, 1 280 des 1 365 choix valent 2 / 2, et les neuf choix « Impression des ... » qui
    lancent `GTPP420_SQL.dhop` valent 2, ceux qui lancent `GTPP420.dhop` valent 1. La structure
    decrivait « 1=oui » : qui lisait la sortie de `read_isam.py` prenait les choix inactifs pour les
    actifs. Les fichiers d'exemple ecrivaient « 1 » : un choix inactif et invisible."""
    trouvees = sorted(os.path.relpath(os.path.join(r, f), SKILLS).replace(os.sep, "/")
                      for r, _d, fics in os.walk(SKILLS) for f in fics if f == "structure_xmenuf_m2.json")
    attendues = ["allocating-menu-enrno/scripts/structure_xmenuf_m2.json",
                 "reading-isam-files/scripts/structures/structure_xmenuf_m2.json",
                 "writing-isam-files/scripts/data/structure_xmenuf_m2.json",
                 "writing-isam-files/scripts/structures/structure_xmenuf_m2.json"]
    assert trouvees == attendues, "copies de la structure M2 : %r" % trouvees
    for rel in trouvees:
        champs = {c["Nom"]: c for c in json.load(open(os.path.join(SKILLS, rel), encoding="utf-8"))["Structure"]}
        for nom in ("ChoixActif", "ChoixVisible"):
            d = " ".join(champs[nom]["Description"].split())
            assert "1 = non" in d and "2 = oui" in d and "1=oui" not in d, "%s, %s : %r" % (rel, nom, d)
    donnees = os.path.join(SKILLS, "writing-isam-files", "scripts", "data")
    exemples = {}
    for f in sorted(os.listdir(donnees)):
        if f.startswith("test_") and f.endswith(".json"):
            d = json.load(open(os.path.join(donnees, f), encoding="utf-8"))["Donnees"]
            for ligne in (d if isinstance(d, list) else [d]):
                for nom in ("ChoixActif", "ChoixVisible"):
                    if nom in ligne:
                        exemples["%s:%s" % (f, nom)] = ligne[nom]
    assert len(exemples) == 6, "fichiers d'exemple qui posent ChoixActif / ChoixVisible : %r" % exemples
    assert set(exemples.values()) == {"2"}, "un exemple ecrit un choix inactif ou invisible : %r" % exemples
    return "4 copies a 1 = non / 2 = oui, 3 fichiers d'exemple a 2"


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        tmp = tempfile.mkdtemp(prefix="isam_upd_")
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
