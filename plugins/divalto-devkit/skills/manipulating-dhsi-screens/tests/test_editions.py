#!/usr/bin/env python3
"""compare_dhvw.py sur des editions .dhvw fabriquees ici : aucun fichier Divalto recopie.

La fabrique (en bas de l'en-tete de ce fichier) ecrit une edition de la forme constatee : un
en-tete de 200 octets (signature a l'octet 40, version a 20, programme a 98, date a 116, et des
octets que le script ne lit pas aux octets 112 a 115), puis par page un flux compresse (1f 9d 90,
LZW 'compress') qui porte un EMF minimal -- en-tete, enregistrements EMR_EXTTEXTOUTW en UTF-16,
EMR_EOF --, un bloc de 200 octets entre deux pages, et un flux final '$$'.

1. lecture : en-tete, pages, textes avec page et point x, y ; code 0
2. accents : le texte UTF-16 est rendu exact (JSON), et la sortie reste en ASCII
3. deux editions identiques : code 0, aucun champ d'en-tete, textes identiques
4. un texte change : code 1, trouve des deux cotes avec sa page (et pas la page ou il ne change pas)
5. en-tete different seul : code 1, le champ nomme, textes identiques
6. fichier non reconnu (signature inconnue, masque .dhsi, en-tete sans flux) : code 2
7. flux corrompu, flux sans EMF, EMF tronque, chaine d'enregistrements fausse, texte qui n'est
   pas de l'UTF-16 : code 2, jamais un resultat vide
8. les octets 112 a 115 (hors des quatre champs) n'apparaissent dans aucune sortie et ne sont
   pas compares
9. --positions : un texte deplace n'est une difference qu'avec l'option
10. un flux '$$' au milieu : compte, non lu, les pages qui le suivent sont lues ; multiensemble
11. largeur de code qui passe a 10 bits, et code CLEAR : les textes sortent exacts
12. ancienne forme d'en-tete (« Harmony Imp Ecran en MetaFiles ») lue ; trois fichiers : code 2
13. un chemin d'edition hors ASCII : codes attendus, sortie en ASCII
14. une page en plus, meme vide, ou un nombre de textes different sur une page : code 1, avec ou
    sans --positions
15. un enregistrement de texte que le script ne lit pas (types 83, 96, 97, 108, commentaire
    EMF+) : lecture et comparaison non concluantes, code 2 ; un autre commentaire est lu
16. un EMF qui s'annonce plus court que son en-tete : code 2, jamais une difference
17. garde general : une exception de decodage sort en code 2 (refus), jamais en 1 -- y compris
    d'un type que le decodage ne leve pas aujourd'hui
18. sortie texte : le nombre reel de flux '$$' non lus
19. gardes de refus, chacun par son message : taille d'enregistrement 0 ou 4, texte trop court,
    texte hors de son enregistrement, EMR_EOF absent ou avant la fin, aucune page EMF, premier
    code >= 256, en-tete EMF sans sa signature
20. la date, le programme, la signature : chacun seul est une difference, nommee
21. un texte du seul cote b : code 1, textes_identiques faux
22. dictionnaire LZW plein (codes de 16 bits) : les textes sortent exacts
23. un champ d'en-tete termine par des octets nuls : rendu sans eux
24. un flux EMF dont les octets compresses portent 1f 9d 90 : la page suivante est lue ; un flux
    '$$' qui les porte : refus ; une edition coupee entre deux pages : lue, plus courte
25. erreur d'usage (trois fichiers, aucun, option inconnue, --textes avec deux editions,
    --positions avec une seule) : JSON valide sur stdout, code 2
26. un EMR_EXTTEXTOUTW en index de glyphes (option ETO_GLYPH_INDEX) qui porte au moins un
    caractere : lecture et comparaison non concluantes, code 2 ; sans caractere : lu comme avant

Lancer :
    py manipulating-dhsi-screens/tests/test_editions.py
"""
import contextlib
import importlib.util
import io
import json
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fabrique as F  # noqa: E402

cas = F.Cas()
MAGIC = b"\x1f\x9d\x90"
SIG = "DivaltoViewer-Edition Divalto"
HORS_CHAMPS = "QZXW"  # octets 112 a 115 : le script ne les lit pas


# --------------------------------------------------------------------------- fabrique

def emballer(codes):
    """Les octets d'un flux 'compress' (mode bloc, 16 bits) qui porte ces codes : les codes
    s'elargissent d'un bit quand le dictionnaire du lecteur depasse la largeur, la position etant
    alors alignee sur un groupe de 8 codes ; 256 est le code CLEAR."""
    def aligner(pos, base, n_bits):
        n = n_bits * 8
        return base + -(-(pos - base) // n) * n

    out = bytearray()
    pos, base, n_bits, maxcode, fe, premier = 0, 0, 9, 511, 257, True
    for code in codes:
        while fe > maxcode:
            pos = base = aligner(pos, base, n_bits)
            n_bits += 1
            maxcode = 65536 if n_bits == 16 else (1 << n_bits) - 1
        fin = (pos + n_bits + 7) // 8
        out.extend(bytes(fin - len(out)))
        v, i = code << (pos & 7), pos >> 3
        while v:
            out[i] |= v & 0xFF
            v, i = v >> 8, i + 1
        pos += n_bits
        if code == 256:
            fe = 256
            pos = base = aligner(pos, base, n_bits)
            n_bits, maxcode = 9, 511
            continue
        if premier:
            premier = False
            continue
        if fe < 65536:
            fe += 1
    out.extend(bytes((pos + 7) // 8 - len(out)))
    return MAGIC + bytes(out)


def lzw(data, clear_apres=None, infos=None):
    """Compresse `data` (LZW glouton) ; `clear_apres=k` : un code CLEAR (256) apres le k-ieme ;
    `infos` (dict) recoit le nombre de codes emis une fois le dictionnaire plein."""
    dico, nxt, w, codes, apres_plein = {bytes([i]): i for i in range(256)}, 257, b"", [], 0
    for c in data:
        wc = w + bytes([c])
        if wc in dico:
            w = wc
            continue
        codes.append(dico[w])
        if clear_apres is not None and len(codes) == clear_apres:
            codes.append(256)
            dico, nxt = {bytes([i]): i for i in range(256)}, 257
        elif nxt < 65536:
            dico[wc] = nxt
            nxt += 1
        else:
            apres_plein += 1
        w = bytes([c])
    if w:
        codes.append(dico[w])
    if infos is not None:
        infos["codes_apres_dictionnaire_plein"] = apres_plein
    return emballer(codes)


def lzw_litteral(data):
    """Un flux valide dont chaque code est un octet de `data` (codes de 9 bits) : l'octet j est
    aux bits 9j a 9j+8 des donnees qui suivent 1f 9d 90."""
    assert len(data) <= 256, len(data)
    return emballer(list(data))


def emr_texte(x, y, texte, options=0):
    brut = texte if isinstance(texte, bytes) else texte.encode("utf-16-le")
    corps = brut + b"\0" * (-len(brut) % 4)
    entete = struct.pack("<II", 84, 76 + len(corps)) + bytes(16) + struct.pack("<Iff", 1, 1.0, 1.0)
    emrtext = struct.pack("<iiIIIiiiiI", x, y, len(brut) // 2, 76, options, 0, 0, 0, 0, 0)
    return entete + emrtext + corps


def emf(textes, nrecords=None):
    """EMF minimal : EMR_HEADER (88 octets, signature ' EMF'), un EMR_EXTTEXTOUTW par texte
    (x, y, texte), EMR_EOF."""
    corps = b"".join(emr_texte(x, y, t) for x, y, t in textes)
    eof = struct.pack("<IIIII", 14, 20, 0, 0, 20)
    nbytes = 88 + len(corps) + len(eof)
    n = len(textes) + 2 if nrecords is None else nrecords
    tete = struct.pack("<II", 1, 88) + bytes(32) + struct.pack("<IIIIHHIII", 0x464D4520, 0x10000,
                                                                nbytes, n, 1, 0, 0, 0, 0)
    tete += bytes(88 - len(tete))
    return tete + corps + eof


def entete(signature=SIG, version="20261.5", programme="ZZPPAB00.DHOP", hors_champs=HORS_CHAMPS,
           date="02/11/2026 18:18", bourrage=" "):
    h = bytearray(200)
    h[0x14:0x1c] = version.ljust(8, bourrage).encode("ascii")
    h[0x28:0x46] = signature.ljust(30).encode("ascii")
    h[0x62:0x70] = programme[:14].ljust(14, bourrage).encode("ascii")
    h[0x70:0x74] = hors_champs.encode("ascii")
    h[0x74:0x86] = date.ljust(18, bourrage).encode("ascii")
    h[0xb4:0xbc] = b"ZZII000A"
    return bytes(h)


PAGES = [[(100, 200, "Commande"), (300, 200, "Total"), (100, 400, "Delai")],
         [(100, 200, "Total"), (120, 220, "Ligne 1"), (120, 240, "Ligne 2")]]


def edition(pages=PAGES, flux=None, dollar=True, **champs):
    """Les octets d'une edition : en-tete, un flux par page (ou `flux`, deja compresses), un
    bloc de 200 octets entre deux flux, un flux '$$' a la fin."""
    flux = [lzw(emf(p)) for p in pages] if flux is None else flux
    if dollar:
        flux = flux + [lzw(b"$$zz;un flux final de la fabrique;" * 4)]
    bloc = bytearray(200)
    bloc[0xb4:0xbc] = b"ZZII000A"
    return entete(**champs) + bytes(bloc).join(flux)


def executer(args, delai=120):
    """(code, stdout, stderr) du script ; ne pas rendre la main dans le delai est un echec."""
    try:
        r = subprocess.run([sys.executable, "-B", os.path.join(F.SCRIPTS, "compare_dhvw.py")]
                           + list(args), capture_output=True, timeout=delai,
                           env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    except subprocess.TimeoutExpired:
        raise AssertionError("le script ne rend pas la main en %d s" % delai)
    return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


def lancer(*editions, options=(), delai=120):
    """(code, sortie) du script sur des editions donnees en octets (ou un chemin)."""
    d = tempfile.mkdtemp(prefix="dhvw_")
    try:
        chemins = []
        for k, e in enumerate(editions):
            if isinstance(e, bytes):
                p = os.path.join(d, "ed%d.dhvw" % k)
                with open(p, "wb") as f:
                    f.write(e)
                e = p
            chemins.append(e)
        rc, out, err = executer(chemins + list(options), delai)
        return rc, out + err
    finally:
        shutil.rmtree(d)


def lancer_json(*editions, options=()):
    rc, out = lancer(*editions, options=tuple(options) + ("--json",))
    try:
        return rc, json.loads(out)
    except ValueError:
        raise AssertionError("sortie illisible (rc=%s) : %s" % (rc, out[:400]))


# --------------------------------------------------------------------------- cas

@cas("1. Lecture : en-tete, pages, textes avec page et point x, y ; code 0")
def cas1():
    rc, r = lancer_json(edition(), options=("--textes",))
    assert rc == 0, (rc, r)
    assert r["entete"] == {"signature": SIG, "version": "20261.5", "programme": "ZZPPAB00.DHOP",
                           "date": "02/11/2026 18:18"}, r["entete"]
    assert r["pages"] == 2 and r["textes_par_page"] == [3, 3] and r["textes"] == 6, r
    assert r["flux_non_lus"] == 1, r
    assert r["detail"][0] == {"page": 1, "x": 100, "y": 200, "texte": "Commande"}, r["detail"]
    assert r["detail"][4] == {"page": 2, "x": 120, "y": 220, "texte": "Ligne 1"}, r["detail"]
    rc2, out = lancer(edition())
    assert rc2 == 0 and "2 page(s), 6 texte(s)" in out and "Commande" not in out, out
    return "2 pages, 6 textes ; sans --textes : les comptes seulement"


@cas("2. Accents : le texte UTF-16 est rendu exact, la sortie reste en ASCII")
def cas2():
    pages = [[(10, 10, "Délai"), (10, 20, "Qté livrée"), (10, 30, "Total €")]]
    rc, r = lancer_json(edition(pages), options=("--textes",))
    assert rc == 0 and [t["texte"] for t in r["detail"]] == \
        ["Délai", "Qté livrée", "Total €"], r
    for opts in (("--textes",), ("--textes", "--json")):
        rc2, out = lancer(edition(pages), options=opts)
        assert rc2 == 0 and all(ord(c) < 128 for c in out), (opts, out[:300])
    return "Delai / Qte livree / Total EUR exacts ; sorties ASCII"


@cas("3. Deux editions identiques : code 0, en-tete identique, textes identiques")
def cas3():
    rc, r = lancer_json(edition(), edition())
    assert rc == 0 and r["entete"] == [] and r["textes_identiques"] is True, r
    assert r["seulement_a"] == [] and r["seulement_b"] == [] and r["textes"] == [6, 6], r
    return "aucune difference"


@cas("4. Un texte change : code 1, trouve des deux cotes avec sa page seulement")
def cas4():
    b = [PAGES[0], [(100, 200, "Totaux")] + PAGES[1][1:]]
    rc, r = lancer_json(edition(), edition(b))
    assert rc == 1 and r["textes_identiques"] is False and r["entete"] == [], r
    assert r["seulement_a"] == [{"texte": "Total", "en_plus": 1, "pages": [2]}], r["seulement_a"]
    assert r["seulement_b"] == [{"texte": "Totaux", "en_plus": 1, "pages": [2]}], r["seulement_b"]
    rc2, out = lancer(edition(), edition(b))
    assert rc2 == 1 and "seulement a (page(s) 2, x1) : \"Total\"" in out \
        and "textes identiques : non" in out, out
    return "Total (page 2, pas la page 1 ou il reste) -> Totaux"


@cas("5. En-tete different seul : code 1, le champ nomme, textes identiques")
def cas5():
    rc, r = lancer_json(edition(version="20251.5"), edition(version="20261.5"))
    assert rc == 1 and r["entete"] == [{"champ": "version", "a": "20251.5", "b": "20261.5"}], r
    assert r["textes_identiques"] is True, r
    rc2, out = lancer(edition(version="20251.5"), edition(version="20261.5"))
    assert rc2 == 1 and "en-tete version : \"20251.5\" -> \"20261.5\"" in out \
        and "textes identiques : oui" in out, out
    return "version seule ; textes identiques : oui"


@cas("6. Fichier non reconnu : code 2 (signature inconnue, masque .dhsi, en-tete sans flux)")
def cas6():
    notes = []
    d = tempfile.mkdtemp(prefix="dhvw_")
    try:
        masque = F.ecrire(os.path.join(d, "zzii000a.dhsi"), F.fabriquer())
        for quoi, e in (("signature inconnue", edition(signature="Autre chose")),
                        ("masque .dhsi", masque),
                        ("en-tete sans flux", entete()),
                        ("fichier court", b"DivaltoViewer")):
            rc, out = lancer(e)
            assert rc == 2 and "refus" in out and "texte" not in out, (quoi, rc, out[:300])
            notes.append(quoi)
        rc, out = lancer(edition(), os.path.join(d, "absent.dhvw"))
        assert rc == 2 and "refus" in out, (rc, out[:300])
    finally:
        shutil.rmtree(d)
    return "refus : %s, fichier absent" % ", ".join(notes)


def corrompre(e, debut, n=24):
    b = bytearray(e)
    b[debut:debut + n] = b"\xff" * n
    return bytes(b)


@cas("7. Flux corrompu, sans EMF, tronque, chaine fausse, texte non UTF-16 : code 2")
def cas7():
    bon = edition(dollar=False)
    jeux = (("flux corrompu", corrompre(bon, 200 + 3 + 40), "ne se decompresse pas"),
            ("flux sans EMF", edition(flux=[lzw(b"ZZ" * 300)]), "ne contient pas d'EMF"),
            ("EMF tronque", bon[:len(bon) - 30], "EMF tronque"),
            ("chaine fausse", edition([PAGES[0]], flux=[lzw(emf(PAGES[0], nrecords=9))]),
             "EMF incomplet"),
            ("texte non UTF-16", edition(flux=[lzw(emf([(1, 1, b"A\x00\x00\xd8")]))]),
             "pas de l'UTF-16"))
    for quoi, e, motif in jeux:
        rc, out = lancer(e)
        assert rc == 2 and motif in out and "texte(s)" not in out, (quoi, rc, out[:300])
    return "5 refus explicites"


@cas("8. Les octets 112 a 115 (hors des quatre champs) n'apparaissent dans aucune sortie et ne "
     "sont pas compares")
def cas8():
    a, b = edition(), edition(hors_champs="WKJY")
    sorties = [lancer(a, options=o)[1] for o in ((), ("--textes",), ("--json",),
                                                  ("--textes", "--json"))]
    for o in ((), ("--json",), ("--positions",), ("--positions", "--json")):
        rc, out = lancer(a, b, options=o)
        assert rc == 0, (o, rc, out[:300])
        sorties.append(out)
    for s in sorties:
        assert HORS_CHAMPS not in s and "WKJY" not in s, s[:300]
    return "%d sorties sans ces octets ; deux valeurs differentes : code 0" % len(sorties)


@cas("9. --positions : un texte deplace n'est une difference qu'avec l'option")
def cas9():
    b = [[(100, 200, "Commande"), (310, 200, "Total"), (100, 400, "Delai")], PAGES[1]]
    rc, r = lancer_json(edition(), edition(b))
    assert rc == 0 and r["textes_identiques"] is True, r
    rc2, r2 = lancer_json(edition(), edition(b), options=("--positions",))
    assert rc2 == 1 and r2["seulement_a"] == [{"texte": "Total", "en_plus": 1, "page": 1,
                                                "x": 300, "y": 200}], r2["seulement_a"]
    assert r2["seulement_b"] == [{"texte": "Total", "en_plus": 1, "page": 1, "x": 310,
                                  "y": 200}], r2["seulement_b"]
    return "sans option : identiques ; avec : page 1, x 300 -> 310"


@cas("10. Flux '$$' au milieu : compte, non lu, la page qui le suit est lue ; multiensemble")
def cas10():
    dollar = lzw(b"$$zz;flux du milieu;" * 3)
    flux = [lzw(emf(PAGES[0])), dollar, lzw(emf(PAGES[1]))]
    rc, r = lancer_json(edition(flux=flux))
    assert rc == 0 and r["pages"] == 2 and r["textes_par_page"] == [3, 3] \
        and r["flux_non_lus"] == 2, r
    double = [PAGES[0] + [(500, 500, "Commande")], PAGES[1]]
    rc2, r2 = lancer_json(edition(double), edition())
    assert rc2 == 1 and r2["seulement_a"] == [{"texte": "Commande", "en_plus": 1, "pages": [1]}] \
        and r2["seulement_b"] == [], r2
    return "2 pages autour d'un '$$', 2 flux non lus ; un texte en double vu"


@cas("11. Largeur de code qui passe a 10 bits, et code CLEAR : les textes sortent exacts")
def cas11():
    page = [(i, 2 * i, "Ligne %04d : article %s" % (i, chr(65 + i % 26) * (1 + i % 7)))
            for i in range(120)]
    brut = emf(page)
    assert len(brut) > 4000
    notes = []
    for quoi, flux in (("largeur", lzw(brut)), ("CLEAR", lzw(brut, clear_apres=300))):
        rc, r = lancer_json(edition(flux=[flux]), options=("--textes",))
        assert rc == 0 and [(t["x"], t["y"], t["texte"]) for t in r["detail"]] == page, \
            (quoi, rc, str(r)[:300])
        notes.append(quoi)
    return "120 textes exacts : %s" % ", ".join(notes)


@cas("12. Ancienne forme d'en-tete lue ; trois fichiers : code 2")
def cas12():
    rc, r = lancer_json(edition(signature="Harmony Imp Ecran en MetaFiles", version="4.3 1.2",
                                programme="ZZP200"))
    assert rc == 0 and r["entete"]["signature"] == "Harmony Imp Ecran en MetaFiles" \
        and r["entete"]["version"] == "4.3 1.2" and r["entete"]["programme"] == "ZZP200", r
    rc2, out = lancer(edition(), edition(), edition())
    assert rc2 == 2, (rc2, out[:300])
    return "version rendue telle quelle : 4.3 1.2 ; 3 fichiers refuses"


@cas("13. Chemin d'edition hors ASCII (et hors cp1252) : code attendu, sortie en ASCII")
def cas13():
    d = tempfile.mkdtemp(prefix="dhvw_")
    try:
        a = os.path.join(d, "édition ☃ a.dhvw")
        b = os.path.join(d, "édition ☃ b.dhvw")
        for p, v in ((a, "20251.5"), (b, "20261.5")):
            with open(p, "wb") as f:
                f.write(edition(version=v))
        jeux = (((a,), 0), ((a, "--json"), 0), ((a, b), 1), ((a, b, "--json"), 1))
        for args, attendu in jeux:
            rc, out = F.lancer("compare_dhvw.py", *args)
            assert rc == attendu and all(ord(c) < 128 for c in out) \
                and "Traceback" not in out, (args[1:], rc, out[-300:])
    finally:
        shutil.rmtree(d)
    return "lecture et comparaison, texte et JSON : codes 0 / 1, sorties ASCII"


@cas("14. Une page en plus, meme vide, ou un nombre de textes different sur une page : code 1, "
     "avec ou sans --positions")
def cas14():
    plus = edition(PAGES + [[]])
    for opts in ((), ("--positions",)):
        rc, r = lancer_json(edition(), plus, options=opts)
        assert rc == 1 and r["pages"] == [2, 3] and r["textes_identiques"] is True \
            and r["pages_identiques"] is False and r["entete"] == [], (opts, rc, r)
        assert r["pages_differentes"] == [{"page": 3, "textes_a": None, "textes_b": 0}], r
        assert r["textes_par_page"] == [[3, 3], [3, 3, 0]], r["textes_par_page"]
        rc2, out = lancer(edition(), plus, options=opts)
        assert rc2 == 1 and "page 3 : absente dans a, 0 texte(s) dans b" in out \
            and "pages identiques (nombre, textes par page) : non" in out, out
    deplace = [PAGES[0][:2], [PAGES[0][2]] + PAGES[1]]
    rc, r = lancer_json(edition(), edition(deplace))
    assert rc == 1 and r["textes_identiques"] is True and r["pages_differentes"] == [
        {"page": 1, "textes_a": 3, "textes_b": 2}, {"page": 2, "textes_a": 3, "textes_b": 4}], r
    rc, r = lancer_json(edition(), edition())
    assert rc == 0 and r["pages_identiques"] is True and r["pages_differentes"] == [], r
    rc2, out = lancer(edition(), edition())
    assert rc2 == 0 and "pages identiques (nombre, textes par page) : oui" in out, out
    return "page vide en plus : code 1 (avec et sans --positions) ; texte passe de page : code 1"


def emf_avec(enregistrements, textes=PAGES[0]):
    """L'EMF de `textes`, avec `enregistrements` (octets deja formes) avant son EMR_EOF."""
    base = emf(textes)
    corps = base[88:-20] + b"".join(enregistrements)
    tete = bytearray(base[:88])
    struct.pack_into("<II", tete, 48, 88 + len(corps) + 20, len(textes) + 2 + len(enregistrements))
    return bytes(tete) + corps + base[-20:]


def emr_texte_a(x, y, texte):
    """Un EMR_EXTTEXTOUTA (83) : la disposition d'un EMR_EXTTEXTOUTW, chaine en octets."""
    brut = texte.encode("ascii")
    corps = brut + b"\0" * (-len(brut) % 4)
    tete = struct.pack("<II", 83, 76 + len(corps)) + bytes(16) + struct.pack("<Iff", 1, 1.0, 1.0)
    return tete + struct.pack("<iiIIIiiiiI", x, y, len(brut), 76, 0, 0, 0, 0, 0, 0) + corps


NON_LUS = {83: "EMR_EXTTEXTOUTA", 96: "EMR_POLYTEXTOUTA", 97: "EMR_POLYTEXTOUTW",
           108: "EMR_SMALLTEXTOUT"}


@cas("15. Enregistrement de texte que le script ne lit pas (83, 96, 97, 108, commentaire EMF+) : "
     "lecture et comparaison non concluantes, code 2 ; un autre commentaire est lu")
def cas15():
    jeux = [(nom, struct.pack("<II", t, 8)) for t, nom in sorted(NON_LUS.items())]
    jeux.append(("EMR_COMMENT_EMFPLUS", struct.pack("<IIII", 0x46, 16, 4, 0x2B464D45)))
    for nom, enr in jeux:
        e = edition(flux=[lzw(emf(PAGES[0])), lzw(emf_avec([enr], PAGES[1]))])
        rc, out = lancer(e)
        assert rc == 2 and "lecture non concluante" in out and "page 2 : 1 %s" % nom in out \
            and "texte(s)" not in out, (nom, rc, out[-300:])
        for paire in ((e, edition()), (edition(), e)):
            rc, out = lancer(*paire)
            assert rc == 2 and "comparaison non concluante" in out and nom in out, (nom, rc, out)
    a = edition(flux=[lzw(emf_avec([emr_texte_a(5, 5, "MONTANT 100,00")]))])
    b = edition(flux=[lzw(emf_avec([emr_texte_a(5, 5, "MONTANT 999,99")]))])
    rc, out = lancer(a, b, options=("--positions",))
    assert rc == 2 and "comparaison non concluante" in out, (rc, out[-300:])
    gdic = struct.pack("<IIII", 0x46, 16, 4, 0x43494447)
    rc, r = lancer_json(edition(flux=[lzw(emf_avec([gdic]))]))
    assert rc == 0 and r["textes"] == 3, (rc, r)
    return "%d types refuses en lecture et en comparaison ; un commentaire GDIC est lu" % len(jeux)


@cas("16. Un EMF qui s'annonce plus court que son en-tete : code 2, jamais une difference")
def cas16():
    notes = []
    for n in (0, 40, 87):
        e = bytearray(emf(PAGES[0]))
        struct.pack_into("<I", e, 48, n)
        ed = edition(flux=[lzw(bytes(e))])
        for args in ((ed,), (edition(), ed)):
            rc, out = lancer(*args)
            assert rc == 2 and "plus court que son en-tete" in out and "Traceback" not in out, \
                (n, rc, out[-300:])
        notes.append(str(n))
    return "EMF annonce sur %s octets : refus" % ", ".join(notes)


def module():
    """compare_dhvw.py charge en memoire, sans ecrire de .pyc."""
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(
        "compare_dhvw_essai", os.path.join(F.SCRIPTS, "compare_dhvw.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class ErreurImprevue(Exception):
    """Un type d'exception que le decodage ne leve pas aujourd'hui."""


@cas("17. Garde general : une exception de decodage sort en code 2 (refus), jamais en 1 -- y "
     "compris d'un type que le decodage ne leve pas aujourd'hui")
def cas17():
    d = tempfile.mkdtemp(prefix="dhvw_")
    try:
        p = os.path.join(d, "ed.dhvw")
        with open(p, "wb") as f:
            f.write(edition())
        notes = []
        for exc in (struct.error("x"), ValueError("x"), IndexError("x"), KeyError("x"),
                    OverflowError("x"), ErreurImprevue("x")):
            m = module()

            def casse(*_args, _e=exc):
                raise _e
            m.textes_emf = casse
            for args in ([p, "--json"], [p, p]):
                sortie = io.StringIO()
                with contextlib.redirect_stdout(sortie):
                    rc = m.main(args)
                err = json.loads(sortie.getvalue())["error"]
                assert rc == 2 and err.startswith("refus : ") and "erreur de decodage" in err \
                    and type(exc).__name__ in err, (type(exc).__name__, rc, err)
            notes.append(type(exc).__name__)
    finally:
        shutil.rmtree(d)
    return "lecture et comparaison : code 2 sur %s" % ", ".join(notes)


@cas("18. Sortie texte : le nombre reel de flux '$$' non lus")
def cas18():
    dollar = lzw(b"$$zz;flux du milieu;" * 3)
    jeux = ((edition(), "1 flux '$$' non lu(s)"),
            (edition(flux=[lzw(emf(PAGES[0])), dollar, lzw(emf(PAGES[1]))]),
             "2 flux '$$' non lu(s)"))
    for e, attendu in jeux:
        rc, out = lancer(e)
        assert rc == 0 and attendu in out, (attendu, out)
    rc, out = lancer(edition(dollar=False))
    assert rc == 0 and "flux '$$'" not in out, out
    return "1 et 2 flux dits ; aucun quand il n'y en a pas"


def emf_modifie(retouche, textes=PAGES[0]):
    e = bytearray(emf(textes))
    retouche(e)
    return bytes(e)


def emf_enregistrements(*enregistrements):
    """Un EMF fait de l'en-tete, de ces enregistrements (octets deja formes) et d'un EMR_EOF."""
    corps = b"".join(enregistrements) + struct.pack("<IIIII", 14, 20, 0, 0, 20)
    tete = bytearray(emf([])[:88])
    struct.pack_into("<II", tete, 48, 88 + len(corps), len(enregistrements) + 2)
    return bytes(tete) + corps


@cas("19. Gardes de refus, chacun par son message")
def cas19():
    eof = struct.pack("<IIIII", 14, 20, 0, 0, 20)
    sans_eof = emf(PAGES[0])[:-20] + struct.pack("<IIIII", 0x46, 20, 0, 0, 20)
    apres_eof = bytearray(emf(PAGES[0]) + bytes(20))
    struct.pack_into("<I", apres_eof, 48, len(apres_eof))
    assert eof == emf([])[-20:]
    jeux = (
        ("taille 0", lzw(emf_modifie(lambda e: struct.pack_into("<I", e, 92, 0))),
         "enregistrement EMF de taille 0 invalide"),
        ("taille 4", lzw(emf_modifie(lambda e: struct.pack_into("<I", e, 92, 4))),
         "enregistrement EMF de taille 4 invalide"),
        ("texte trop court", lzw(emf_enregistrements(struct.pack("<II", 84, 40) + bytes(32))),
         "texte EMF trop court"),
        ("texte hors de son enregistrement",
         lzw(emf_modifie(lambda e: struct.pack_into("<I", e, 88 + 44, 1000))),
         "texte EMF hors de son enregistrement"),
        ("EMR_EOF absent", lzw(sans_eof), "EMF incomplet"),
        ("EMR_EOF avant la fin", lzw(bytes(apres_eof)), "EMF incomplet"),
        ("premier code >= 256", b"\x1f\x9d\x90\x2c\x01" + bytes(40), "premier code 300"),
        ("en-tete EMF sans sa signature",
         lzw(emf_modifie(lambda e: e.__setitem__(slice(40, 44), b"XXXX"))),
         "ne contient pas d'EMF"))
    for quoi, flux, motif in jeux:
        rc, out = lancer(edition(flux=[flux], dollar=False), delai=30)
        assert rc == 2 and motif in out and "Traceback" not in out, (quoi, rc, out[-300:])
    rc, out = lancer(edition([]), delai=30)
    assert rc == 2 and "aucune page EMF" in out, (rc, out[-300:])
    return "%d refus, chacun par son message, et aucune page EMF" % len(jeux)


@cas("20. La date, le programme, la signature : chacun seul est une difference, nommee")
def cas20():
    jeux = (("date", dict(date="01/01/2026 10:00"), dict(date="01/01/2026 10:01")),
            ("programme", dict(programme="ZZPPAB00.DHOP"), dict(programme="ZZPPAC00.DHOP")),
            ("signature", {}, dict(signature="Harmony Imp Ecran en MetaFiles")))
    for champ, ca, cb in jeux:
        rc, r = lancer_json(edition(**ca), edition(**cb))
        assert rc == 1 and [c["champ"] for c in r["entete"]] == [champ] \
            and r["textes_identiques"] is True and r["pages_identiques"] is True, (champ, rc, r)
    return "date, programme, signature : code 1, champ nomme"


@cas("21. Un texte du seul cote b : code 1, textes_identiques faux")
def cas21():
    b = [PAGES[0], PAGES[1] + [(130, 260, "Ligne 3")]]
    rc, r = lancer_json(edition(), edition(b))
    assert rc == 1 and r["seulement_a"] == [] and r["textes_identiques"] is False \
        and r["seulement_b"] == [{"texte": "Ligne 3", "en_plus": 1, "pages": [2]}], r
    rc, r = lancer_json(edition(), edition(b), options=("--positions",))
    assert rc == 1 and r["seulement_a"] == [] and r["textes_identiques"] is False, r
    rc2, out = lancer(edition(), edition(b))
    assert rc2 == 1 and "seulement b (page(s) 2, x1) : \"Ligne 3\"" in out \
        and "textes identiques : non" in out, out
    return "Ligne 3 seulement dans b : vu, code 1"


@cas("22. Dictionnaire LZW plein (codes de 16 bits) : les textes sortent exacts")
def cas22():
    hasard = random.Random(16)
    page = [(i, 2 * i, "".join(chr(hasard.randrange(0x20, 0xD800)) for _ in range(160)))
            for i in range(400)]
    infos = {}
    flux = lzw(emf(page), infos=infos)
    assert infos["codes_apres_dictionnaire_plein"] >= 1000, infos
    d = tempfile.mkdtemp(prefix="dhvw_")
    try:
        p = os.path.join(d, "ed.dhvw")
        with open(p, "wb") as f:
            f.write(edition(flux=[flux, lzw(emf(PAGES[1]))]))
        ed = module().lire(p)
    finally:
        shutil.rmtree(d)
    assert ed["pages"] == [page, PAGES[1]], "textes differents"
    return "%d textes exacts ; %d codes emis dictionnaire plein ; la page suivante lue" % (
        len(page), infos["codes_apres_dictionnaire_plein"])


@cas("23. Un champ d'en-tete termine par des octets nuls : rendu sans eux")
def cas23():
    rc, r = lancer_json(edition(programme="ZZP200", bourrage="\x00"))
    assert rc == 0 and r["entete"]["programme"] == "ZZP200" and r["entete"]["version"] == "20261.5" \
        and r["entete"]["date"] == "02/11/2026 18:18", (rc, r["entete"])
    return "programme, version, date : octets nuls de fin retires"


CIBLE = [(o >> i) & 1 for o in MAGIC for i in range(8)]


def porter_magic(data, debut, fin, valide):
    """`data` dont des octets de [debut, fin[ sont reecrits pour que lzw_litteral() porte
    1f 9d 90 a un octet de ses donnees compressees ; None si aucune position ne convient."""
    for q in range((9 * debut + 7) // 8, (9 * fin) // 8 - 2):
        bits = range(8 * q, 8 * q + 24)
        if any(not debut <= p // 9 < fin or (p % 9 == 8 and CIBLE[p - 8 * q]) for p in bits):
            continue
        d = bytearray(data)
        for p in bits:
            j, b = divmod(p, 9)
            if b < 8:
                d[j] = (d[j] & ~(1 << b)) | (CIBLE[p - 8 * q] << b)
        if valide(bytes(d)):
            return bytes(d)
    return None


@cas("24. Un flux EMF dont les octets compresses portent 1f 9d 90 : la page suivante est lue ; un "
     "flux '$$' qui les porte : refus ; une edition coupee entre deux pages : lue, plus courte")
def cas24():
    brut = emf([(5, 5, "A" * 12)])

    def utf16(d):
        try:
            d[164:188].decode("utf-16-le")
            return True
        except UnicodeDecodeError:
            return False
    d = porter_magic(brut, 164, 188, utf16)
    assert d is not None and len(d) == len(brut), "aucune position ne convient"
    page1 = lzw_litteral(d)
    assert page1.find(MAGIC, 3) > 0, "le flux fabrique ne porte pas 1f 9d 90"
    attendu = [(5, 5, d[164:188].decode("utf-16-le"))]
    rc, r = lancer_json(edition(flux=[page1, lzw(emf(PAGES[1]))]), options=("--textes",))
    assert rc == 0 and r["pages"] == 2 and r["textes_par_page"] == [1, 3] \
        and [(t["x"], t["y"], t["texte"]) for t in r["detail"]][:1] == attendu, (rc, str(r)[:300])
    dollar = porter_magic(b"$$" + bytes(range(65, 105)), 2, 42, lambda _: True)
    assert dollar is not None and lzw_litteral(dollar).find(MAGIC, 3) > 0
    rc, out = lancer(edition(flux=[lzw(emf(PAGES[0])), lzw_litteral(dollar), lzw(emf(PAGES[1]))]))
    assert rc == 2 and "refus" in out, (rc, out[-300:])
    entiere = edition(dollar=False)
    coupee = entiere[:200 + len(lzw(emf(PAGES[0]))) + 50]
    rc, r = lancer_json(coupee)
    assert rc == 0 and r["pages"] == 1, (rc, r)
    rc, r = lancer_json(entiere, coupee)
    assert rc == 1 and r["pages_differentes"] == [{"page": 2, "textes_a": 3, "textes_b": None}], r
    return "page apres un faux 1f 9d 90 lue ; '$$' piege : refus ; coupee : 1 page, et 1 en comparaison"


@cas("25. Erreur d'usage (trois fichiers, aucun, option inconnue, --textes avec deux editions, "
     "--positions avec une seule) : JSON valide sur stdout, code 2")
def cas25():
    d = tempfile.mkdtemp(prefix="dhvw_")
    try:
        p = os.path.join(d, "ed.dhvw")
        with open(p, "wb") as f:
            f.write(edition())
        jeux = (((p, p, p, "--json"), None), ((p, p, p), None), (("--json",), None),
                ((p, "--inconnue", "--json"), None),
                ((p, p, "--textes"), "--textes"), ((p, p, "--textes", "--json"), "--textes"),
                ((p, "--positions"), "--positions"), ((p, "--positions", "--json"), "--positions"))
        for args, option in jeux:
            rc, so, se = executer(args)
            try:
                err = json.loads(so)["error"]
            except ValueError:
                raise AssertionError("stdout n'est pas du JSON (%s) : %r" % (args[1:], so))
            assert rc == 2 and err.startswith("usage : ") and "usage:" in se, (args[1:], rc, err, se)
            assert option is None or option in err, (args[1:], err)
    finally:
        shutil.rmtree(d)
    return "%d erreurs d'usage, dont --textes a deux et --positions a une : JSON sur stdout, " \
        "usage sur stderr, code 2" % len(jeux)


@cas("26. EMR_EXTTEXTOUTW en index de glyphes (ETO_GLYPH_INDEX) qui porte au moins un caractere : "
     "lecture et comparaison non concluantes, code 2 ; sans caractere : lu comme avant")
def cas26():
    nom = "EMR_EXTTEXTOUTW ETO_GLYPH_INDEX"
    # Des index de glyphes qui ne forment pas de l'UTF-16 (un substitut isole) : refus « non
    # concluant », pas « pas de l'UTF-16 ».
    for brut in ("Total".encode("utf-16-le"), b"\x24\x00\x00\xd8"):
        enr = emr_texte(7, 7, brut, options=0x10)
        e = edition(flux=[lzw(emf(PAGES[0])), lzw(emf_avec([enr], PAGES[1]))])
        rc, out = lancer(e)
        assert rc == 2 and "lecture non concluante" in out and "page 2 : 1 %s" % nom in out \
            and "texte(s)" not in out, (brut, rc, out[-300:])
        for paire in ((e, edition()), (edition(), e)):
            rc, out = lancer(*paire, options=("--positions",))
            assert rc == 2 and "comparaison non concluante" in out and nom in out, (brut, rc, out)
    # Un seul index de glyphe, et l'option combinee a d'autres bits (0x14, 0x16) : refuses aussi.
    for brut, opts in ((b"\x24\x00", 0x10), ("Total".encode("utf-16-le"), 0x14),
                       ("Total".encode("utf-16-le"), 0x16)):
        e = edition(flux=[lzw(emf_avec([emr_texte(7, 7, brut, options=opts)], PAGES[0]))])
        rc, out = lancer(e)
        assert rc == 2 and "lecture non concluante" in out, (brut, hex(opts), rc, out[-300:])
    vide = edition(flux=[lzw(emf_avec([emr_texte(7, 7, b"", options=0x10)], PAGES[0]))])
    rc, r = lancer_json(vide, options=("--textes",))
    assert rc == 0 and r["textes"] == 4 and r["detail"][3] == {"page": 1, "x": 7, "y": 7,
                                                                "texte": ""}, (rc, r)
    rc, r = lancer_json(vide, vide)
    assert rc == 0 and r["textes_identiques"] is True, (rc, r)
    autre = edition(flux=[lzw(emf_avec([emr_texte(7, 7, "Total", options=0x06)], PAGES[0]))])
    rc, r = lancer_json(autre, options=("--textes",))
    assert rc == 0 and r["detail"][3]["texte"] == "Total", (rc, r)
    return "index de glyphes non vide : refus en lecture et en comparaison ; vide : un texte " \
        "vide, comme avant ; autres options : lu"


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(cas.jouer())
