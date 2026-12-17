#!/usr/bin/env python3
"""qui_charge_masque.py : sous-projet, litteraux, indice de prefixe -- et jamais « inutilise ».

Dossiers fabriques sur le modele mesure au standard : deux familles de masques aux memes
numeros, chacune declaree par son sous-projet, et des objets compiles qui ne gardent qu'un nom
par defaut en litteral (`ZZIIBord258.dhoi`), pas le numero cherche.

Lancer :
    py manipulating-dhsi-screens/tests/test_qui_charge.py
"""
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fabrique as F  # noqa: E402

cas = F.Cas()


class Arbre:
    def __enter__(self):
        self.d = tempfile.mkdtemp(prefix="dhsi_")
        self.src = os.path.join(self.d, "sources")
        self.obj = os.path.join(self.d, "objets")
        os.makedirs(self.src)
        os.makedirs(self.obj)
        self.ecrire(self.src, "zz_bordereau.dhps",
                    b'xwin-sprojet       2.0\r\n[fichiers]\r\nfic="zziibord236.dhsi"," "\r\n'
                    b'fic="zziibord237.dhsi"," "\r\n')
        self.ecrire(self.src, "zz_confection.dhps",
                    b'xwin-sprojet       2.0\r\n[fichiers]\r\nfic="zzii236.dhsi"," "\r\n')
        self.ecrire(self.src, "zzpp100.dhsp",
                    b'Procedure Imprimer\r\n\tXmiLoad("zzii236.dhoi")\r\n')
        self.ecrire(self.obj, "zzpmbordereau.dhop",
                    b"\x00\x01ZZIIBord258.dhoi\x00\x02")
        self.ecrire(self.obj, "zzpp023.dhop", b"\x00ZZII258.dhoi\x00")
        self.ecrire(self.obj, "zzpp999.dhop", b"\x00zzii236.DHOI\x00")
        return self

    def __exit__(self, *a):
        shutil.rmtree(self.d)

    @staticmethod
    def ecrire(rep, nom, octets):
        with open(os.path.join(rep, nom), "wb") as f:
            f.write(octets)


def chercher(arbre, masque, objets=True, sources=None, avec_texte=False):
    args = [masque, "--sources", sources or arbre.src] + (["--objets", arbre.obj] if objets
                                                          else [])
    rc, out = F.lancer("qui_charge_masque.py", *args)
    try:
        r = json.JSONDecoder().raw_decode(out)[0]   # le JSON, puis la sortie d'erreur
    except ValueError:
        raise AssertionError("sortie illisible (rc=%s) : %s" % (rc, out[:400]))
    return (rc, r, out) if avec_texte else (rc, r)


@cas("1. Famille bord : sous-projet, et seulement un indice de prefixe dans les objets")
def cas1():
    with Arbre() as a:
        rc, r = chercher(a, "zziibord236.dhsi")
    assert rc == 0 and [x["sous_projet"] for x in r["declare_par"]] == ["zz_bordereau.dhps"], r
    assert not r["litteraux_objets"] and not r["litteraux_sources"], r
    assert r["meme_prefixe"] == [{"objet": "zzpmbordereau.dhop", "repertoire": a.obj,
                                  "litteraux": ["ZZIIBord258.dhoi"]}], r["meme_prefixe"]
    return "declare par zz_bordereau.dhps ; indice : zzpmbordereau.dhop"


@cas("2. Famille courte : litteral exact (casse ignoree) dans un objet et dans une source")
def cas2():
    with Arbre() as a:
        rc, r = chercher(a, "zzii236")
    assert rc == 0 and [x["sous_projet"] for x in r["declare_par"]] == ["zz_confection.dhps"]
    assert [x["objet"] for x in r["litteraux_objets"]] == ["zzpp999.dhop"], r
    assert [x["fichier"] for x in r["litteraux_sources"]] == ["zzpp100.dhsp"], r
    assert [x["objet"] for x in r["meme_prefixe"]] == ["zzpp023.dhop"], r["meme_prefixe"]
    return "zzpp999.dhop (exact), zzpp100.dhsp:%d, indice zzpp023.dhop" % \
        r["litteraux_sources"][0]["ligne"]


@cas("3. Rien trouve : la conclusion ne dit jamais que le masque est inutilise")
def cas3():
    with Arbre() as a:
        rc, r = chercher(a, "zziiinconnu", objets=False)
    assert rc == 0 and not (r["declare_par"] or r["litteraux_sources"]
                            or r["litteraux_objets"] or r["meme_prefixe"]), r
    c = r["conclusion"].lower()
    assert "ne prouve pas" in c and "menu du client" in c, r["conclusion"]
    return r["conclusion"][:90]


@cas("4. Repertoire introuvable : code 2")
def cas4():
    rc, out = F.lancer("qui_charge_masque.py", "zzii236", "--sources",
                       os.path.join(tempfile.gettempdir(), "zz_absent_dhsi_9"))
    assert rc == 2 and "introuvable" in out, (rc, out[:200])
    return "code 2"


@cas("5. Repertoires vides : rien lu -> code 3, jamais une conclusion d'absence")
def cas5():
    with Arbre() as a:
        vide = os.path.join(a.d, "vide")
        os.makedirs(vide)
        rc, out = F.lancer("qui_charge_masque.py", "zzii236", "--sources", vide,
                           "--objets", vide)
    r = json.JSONDecoder().raw_decode(out)[0]
    assert rc == 3 and r["lus"] == {"dhps": 0, "sources": 0, "dhop": 0}, (rc, r)
    assert "rien lu" in r["error"] and "lus : 0 .dhps, 0 sources, 0 .dhop" in out, out[-300:]
    return "code 3 ; %s" % r["error"][:60]


@cas("6. Aucun .dhps lu : la recherche se fait, mais elle le dit (champ attention, stderr)")
def cas6():
    with Arbre() as a:
        sans_dhps = os.path.join(a.d, "sans_dhps")
        os.makedirs(sans_dhps)
        shutil.copy(os.path.join(a.src, "zzpp100.dhsp"), sans_dhps)
        rc, r, out = chercher(a, "zzii236", sources=sans_dhps, avec_texte=True)
        rc1, r1, out1 = chercher(a, "zzii236", avec_texte=True)
    assert rc == 0 and r["lus"]["dhps"] == 0 and r["lus"]["sources"] == 1, (rc, r["lus"])
    assert "aucun .dhps" in r.get("attention", "") and "attention : aucun .dhps" in out, out[-300:]
    assert rc1 == 0 and "attention" not in r1 and "lus : 2 .dhps, 1 sources, 3 .dhop" in out1, \
        out1[-200:]
    return r["attention"][:70]


@cas("6b. --objets donne mais aucun .dhop lu : attention, redit sur stderr")
def cas6b():
    with Arbre() as a:
        mauvais = os.path.join(a.d, "objets_sans_dhop")
        os.makedirs(mauvais)
        a.ecrire(mauvais, "zzii236.dhoi", b"\x00\x01")
        rc, out = F.lancer("qui_charge_masque.py", "zzii236", "--sources", a.src,
                           "--objets", mauvais)
    r = json.JSONDecoder().raw_decode(out)[0]
    assert rc == 0 and r["lus"]["dhop"] == 0 and r["lus"]["dhps"] == 2, (rc, r["lus"])
    assert "aucun .dhop lu" in r.get("attention", ""), r.get("attention")
    assert "attention : aucun .dhop lu" in out, out[-300:]
    return r["attention"][:70]


@cas("7. Un masque .dhsi lu hors ISO-8859-1 + CRLF : code 4, nomme, recherche rendue")
def cas7():
    with Arbre() as a:
        Arbre.ecrire(a.src, "zziiutf8.dhsi", F.fabriquer().encode("latin-1").replace(
            b"\r\n", b"\n"))
        Arbre.ecrire(a.src, "zziibon.dhsi", F.fabriquer().encode("latin-1"))
        rc, r, out = chercher(a, "zzii236", avec_texte=True)
    assert rc == 4 and [m["fichier"] for m in r["masques_mal_encodes"]] == ["zziiutf8.dhsi"], \
        (rc, r["masques_mal_encodes"])
    assert "writing-diva-files" in out and r["litteraux_objets"], out[-300:]
    return "code 4 : %s" % r["masques_mal_encodes"][0]["defauts"]


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(cas.jouer())
