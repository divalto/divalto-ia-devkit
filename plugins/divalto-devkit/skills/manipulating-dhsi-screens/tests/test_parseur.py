#!/usr/bin/env python3
"""dhsi_parser.py : ce qu'il lit d'un masque d'impression, et ce qu'il refuse.

Le skill ecran rend un masque d'impression vide et valide (0 page, 0 objet) : le parseur doit
lire les blocs, les objets, le tableau et ses colonnes, les noms et les appels Xmi, sans dependre
de l'indentation, et refuser un masque ecran au lieu de rendre un arbre vide.

Lancer :
    py manipulating-dhsi-screens/tests/test_parseur.py
"""
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fabrique as F  # noqa: E402

cas = F.Cas()


def analyser(texte):
    d = tempfile.mkdtemp(prefix="dhsi_")
    try:
        p = F.ecrire(os.path.join(d, "zzii001.dhsi"), texte)
        rc, out = F.lancer("dhsi_parser.py", p)
        return rc, out
    finally:
        shutil.rmtree(d)


@cas("1. Blocs, objets, tableau et colonnes, noms et code d'un masque fabrique")
def cas1():
    rc, out = analyser(F.fabriquer())
    assert rc == 0, "rc=%s : %s" % (rc, out[:300])
    a = json.loads(out)
    assert [(b["numero"], b["ident_unique"], b["type_bloc"]) for b in a["blocs"]] == \
        [(1, 1, "fond"), (2, 2, "tableau")], a["blocs"]
    assert a["blocs"][0]["traitements"] == {"diva_avant": "Bloc_Fond_Av"}
    ids = {o["id"]: o for o in a["objets"]}
    assert set(ids) == {324, 325, 326, 330, 331, 332}, sorted(ids)
    re_ = ids[331]
    assert re_["type"] == "rich_edit" and re_["position"] == [0, 80] \
        and re_["id_colonne_xmi"] == 326 and re_["id_tableau_parent_xmi"] == 324
    assert re_["parametres"] == {"param_rich_edit.largeur": "160"}, re_["parametres"]
    assert ids[330]["noms"] == ["mont_total"] and ids[330]["donnee"] == "zz,code,zz"
    t = a["tableaux"][0]
    assert [(c["id"], c["debut"], c["fin"]) for c in t["colonnes"]] == \
        [(325, 2, 74), (326, 74, 394)], t["colonnes"]
    assert t["somme_largeurs"] == 392 and t["blocs_du_tableau"] == [2]
    assert a["noms"] == {"mont_total": [330]}
    appels = a["code"]["appels_xmi"]
    # Ligne commentee ignoree ; commentaire de fin de ligne coupe, mais pas le `;` d'une chaine.
    assert [(x["nom"], x["procedure"]) for x in appels] == \
        [("Mont_total", "Bloc_Fond_Av"), ("Mont_total", "Bloc_Fond_Av"),
         (None, "Bloc_Fond_Av")], appels
    assert appels[2]["expression"].startswith("'Ligne'"), appels[2]
    assert [p["nom"] for p in a["code"]["procedures"]] == ["Bloc_Fond_Av"]
    return "2 blocs, 6 objets, 2 colonnes, 3 appels (commentaires ignores)"


@cas("2. L'indentation ne change rien a l'analyse")
def cas2():
    a = json.loads(analyser(F.fabriquer(i=" "))[1])
    b = json.loads(analyser(F.fabriquer(i="  "))[1])
    c = json.loads(analyser(F.fabriquer(i=""))[1])
    cles = lambda x: [(o["id"], o["type"], o["bloc_ident_unique"], o["id_colonne_xmi"])  # noqa: E731
                      for o in x["objets"]]
    assert cles(a) == cles(b) == cles(c), (cles(a), cles(c))
    assert a["tableaux"][0]["colonnes"] == c["tableaux"][0]["colonnes"]
    return "%d objets identiques sous 3 indentations" % len(a["objets"])


@cas("3. Un masque ecran (.dhsf) est refuse, pas rendu vide")
def cas3():
    ecran = ";>xwin4obj 7.0 20260101120000\r\n[masque]\r\n dernier_id=3\r\n[page]\r\n numero=1\r\n"
    rc, out = analyser(ecran)
    assert rc == 2 and "refus" in out, "rc=%s : %s" % (rc, out[:300])
    imprimante_avec_page = F.fabriquer().replace("[defaut]", "[page]\r\n numero=1\r\n[defaut]")
    rc, out = analyser(imprimante_avec_page)
    assert rc == 2 and "[page]" in out, "rc=%s : %s" % (rc, out[:300])
    return "en-tete 7.0 et [page] : code 2, message de refus"


@cas("4. --summary rend les compteurs")
def cas4():
    d = tempfile.mkdtemp(prefix="dhsi_")
    try:
        p = F.ecrire(os.path.join(d, "zzii001.dhsi"), F.fabriquer())
        rc, out = F.lancer("dhsi_parser.py", p, "--summary")
    finally:
        shutil.rmtree(d)
    s = json.loads(out)
    assert rc == 0 and s["blocs"] == 2 and s["objets"] == 6 and s["appels_xmi"] == 3 \
        and s["rattachements_colonne"] == 3 and s["rattachements_non_resolus"] == 0, s
    return "blocs=2 objets=6 rattachements=3"


def variantes_mal_encodees():
    """(nom, octets) : le meme masque, accentue, hors ISO-8859-1 + CRLF."""
    texte = F.fabriquer().replace('"Libelle"', '"P' + chr(0xE9) + 'riode"').replace(
        'libelle="Fond"', 'libelle="F' + chr(0xE9) + 'nd"')
    bon = texte.encode("latin-1")
    # Un seul accent re-encode en UTF-8, l'autre reste en ISO-8859-1 : le fichier n'est pas de
    # l'UTF-8 valide, et il porte une sequence residuelle.
    residu = bon.replace(b"P\xe9riode", b"P\xc3\xa9riode")
    return bon, [("utf8", texte.encode("utf-8")),
                 ("residu", residu),
                 ("bom", b"\xef\xbb\xbf" + bon),
                 ("lf", bon.replace(b"\r\n", b"\n")),
                 ("mixte", bon.replace(b"\r\n", b"\n", 3)),
                 ("sans_crlf_final", bon[:-2])]


@cas("5. Un masque hors ISO-8859-1 + CRLF est refuse (code 2, renvoi a writing-diva-files) "
     "par le parseur et le comparateur")
def cas5():
    bon, mauvais = variantes_mal_encodees()
    d = tempfile.mkdtemp(prefix="dhsi_")
    try:
        p_bon = os.path.join(d, "zzii001.dhsi")
        with open(p_bon, "wb") as f:
            f.write(bon)
        rc, out = F.lancer("dhsi_parser.py", p_bon, "--summary")
        assert rc == 0, "le masque ISO-8859-1 + CRLF accentue doit passer : %s" % out[:300]
        vus = []
        for nom, octets in mauvais:
            p = os.path.join(d, "zz%s.dhsi" % nom)
            with open(p, "wb") as f:
                f.write(octets)
            rc, out = F.lancer("dhsi_parser.py", p, "--summary")
            assert rc == 2 and "ISO-8859-1 + CRLF" in out and "writing-diva-files" in out, \
                (nom, rc, out[:300])
            assert all(ord(c) < 128 for c in out), (nom, "message non ASCII")
            rc2, out2 = F.lancer("compare_dhsi.py", p_bon, p)
            assert rc2 == 2 and "writing-diva-files" in out2, (nom, rc2, out2[:300])
            vus.append(nom)
    finally:
        shutil.rmtree(d)
    return "refuses : %s" % ", ".join(vus)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(cas.jouer())
