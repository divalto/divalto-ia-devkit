#!/usr/bin/env python3
"""Lit une edition DivaltoViewer (.dhvw), ou en compare deux -- lecture seule.

Usage :
    py compare_dhvw.py <edition.dhvw> [--textes] [--json]
    py compare_dhvw.py <a.dhvw> <b.dhvw> [--positions] [--json]

--textes avec deux editions, --positions avec une seule : usage incorrect (code 2).

Ce que le script lit (format constate sur les editions du standard X.13 et sur une edition
produite par le moteur actuel) :
- de l'en-tete (200 octets), quatre champs seulement : la chaine en clair de l'octet 40, la
  version (octet 20, rendue telle quelle), le programme (octet 98) et la date (octet 116). Rien
  d'autre n'en est extrait ;
- par page, un flux compresse (LZW, octets 1f 9d 90) qui porte un metafichier EMF ; les textes
  sont ses enregistrements EMR_EXTTEXTOUTW (UTF-16), avec le point x, y qu'ils portent ; un
  EMR_EXTTEXTOUTW en index de glyphes (ETO_GLYPH_INDEX) qui porte un caractere n'est pas lu.
Un flux dont les octets decompresses commencent par '$$' n'est pas lu (il est compte). Le script
voit ce que le moteur a ecrit dans l'edition, pas le rendu du viewer.

Deux editions : les champs d'en-tete qui different ; le nombre de pages et, page par page, le
nombre de textes ; les textes compares par contenu (un multiensemble : l'ordre et la page ne
comptent pas), chaque texte d'un seul cote avec les pages ou il est en plus. --positions : la
page et le point x, y comptent aussi dans le multiensemble.

Codes de retour : 0 edition lue, ou deux editions sans difference (en-tete, pages, textes) ; 1 au
moins une difference ; 2 fichier refuse (introuvable, non reconnu, flux qui ne se decompresse
pas ou sans EMF, erreur de decodage, enregistrement de texte que le script ne lit pas : lecture
ou comparaison non concluante) ou usage incorrect.
"""

import argparse
import json
import struct
import sys
from collections import Counter

MAGIC = b"\x1f\x9d\x90"
TAILLE_ENTETE = 200
# Les deux chaines en clair constatees a l'octet 40 (30 octets).
SIGNATURES = (b"DivaltoViewer-Edition Divalto", b"Harmony Imp Ecran en MetaFiles")
# (champ, offset, longueur) : les seuls octets de l'en-tete que le script lit.
CHAMPS = (("signature", 0x28, 30), ("version", 0x14, 8), ("programme", 0x62, 14),
          ("date", 0x74, 18))
EMR_HEADER, EMR_EOF, EMR_EXTTEXTOUTW = 1, 14, 84
SIGNATURE_EMF = 0x464D4520
TAILLE_ENTETE_EMF = 88  # octets de l'EMR_HEADER que le script lit
# Enregistrements qui portent du texte et que le script ne lit pas. Numeros de la specification
# de Microsoft "[MS-EMF]: Enhanced Metafile Format", page "RecordType Enumeration" :
# EMR_EXTTEXTOUTA 0x53, EMR_POLYTEXTOUTA 0x60, EMR_POLYTEXTOUTW 0x61, EMR_SMALLTEXTOUT 0x6C.
TEXTES_NON_LUS = {0x53: "EMR_EXTTEXTOUTA", 0x60: "EMR_POLYTEXTOUTA", 0x61: "EMR_POLYTEXTOUTW",
                  0x6C: "EMR_SMALLTEXTOUT"}
# Meme specification, page "Comment Record Types" : EMR_COMMENT (0x46) dont l'identifiant, a
# l'octet 12 de l'enregistrement, vaut 0x2B464D45 = EMR_COMMENT_EMFPLUS, qui embarque des
# enregistrements EMF+ ; le script ne les lit pas.
EMR_COMMENT, EMR_COMMENT_EMFPLUS = 0x46, 0x2B464D45
# Meme specification, page "ExtTextOutOptions Enumeration" : ETO_GLYPH_INDEX = 0x00000010, les
# codes de la chaine sont alors des index de glyphes d'une police, pas des caracteres. Un
# EMR_EXTTEXTOUTW qui porte cette option (octet 52 de l'enregistrement, Options de son EmrText)
# et au moins un caractere est un texte que le script ne lit pas.
ETO_GLYPH_INDEX = 0x10
TEXTE_GLYPHES = "EMR_EXTTEXTOUTW ETO_GLYPH_INDEX"


class Refus(Exception):
    """Fichier qui n'est pas une edition lisible : code 2, jamais un resultat vide."""


class Lzw:
    """Decompresseur LZW au format 'compress' Unix, lu a partir des octets 1f 9d."""

    def __init__(self, data, debut):
        self.data = data
        drapeaux = data[debut + 2]
        self.maxbits = drapeaux & 0x1F
        self.bloc = bool(drapeaux & 0x80)
        if not 9 <= self.maxbits <= 16:
            raise Refus("flux a l'octet %d : largeur de code %d non lue" % (debut, self.maxbits))
        self.maxmax = 1 << self.maxbits
        self.n_bits = 9
        self.maxcode = self.bitmask = (1 << 9) - 1
        self.free_ent = 257 if self.bloc else 256
        self.prefix = [0] * self.maxmax
        self.suffix = list(range(256)) + [0] * (self.maxmax - 256)
        self.base = self.pos = (debut + 3) * 8
        self.fin_bits = len(data) * 8
        self.out = bytearray()
        self.old = -1
        self.fin = 0
        self.debut = debut

    def _aligner(self):
        n = self.n_bits << 3
        rel = self.pos - self.base
        self.pos = self.base = self.base + (rel - 1) + (n - (rel - 1 + n) % n)

    def lire_jusqua(self, n):
        """Decode jusqu'a ce que la sortie fasse au moins n octets. False si les donnees
        s'achevent avant ; Refus sur un code impossible (flux corrompu)."""
        data = self.data
        while len(self.out) < n:
            if self.free_ent > self.maxcode:
                self._aligner()
                self.n_bits += 1
                self.maxcode = self.maxmax if self.n_bits == self.maxbits \
                    else (1 << self.n_bits) - 1
                self.bitmask = (1 << self.n_bits) - 1
                continue
            if self.pos + self.n_bits > self.fin_bits:
                return False
            k = self.pos >> 3
            code = (int.from_bytes(data[k:k + 4].ljust(4, b"\0"), "little")
                    >> (self.pos & 7)) & self.bitmask
            self.pos += self.n_bits
            if self.old == -1:
                if code >= 256:
                    raise Refus("flux a l'octet %d : ne se decompresse pas (premier code %d)"
                                % (self.debut, code))
                self.out.append(code)
                self.old = self.fin = code
                continue
            if code == 256 and self.bloc:
                self.prefix = [0] * self.maxmax
                self.free_ent = 256
                self._aligner()
                self.n_bits = 9
                self.maxcode = self.bitmask = (1 << 9) - 1
                continue
            entre, pile = code, bytearray()
            if code >= self.free_ent:
                if code > self.free_ent:
                    raise Refus("flux a l'octet %d : ne se decompresse pas (code %d, %d attendu "
                                "au plus)" % (self.debut, code, self.free_ent))
                pile.append(self.fin)
                code = self.old
            while code >= 256:
                pile.append(self.suffix[code])
                code = self.prefix[code]
            self.fin = self.suffix[code]
            pile.append(self.fin)
            pile.reverse()
            self.out += pile
            if self.free_ent < self.maxmax:
                self.prefix[self.free_ent] = self.old
                self.suffix[self.free_ent] = self.fin
                self.free_ent += 1
            self.old = entre
        return True

    def octet_fin(self):
        """Premier octet apres les codes lus."""
        return (self.pos + 7) >> 3


def textes_emf(buf, debut):
    """([(x, y, texte)] des EMR_EXTTEXTOUTW, Counter des enregistrements de texte non lus) d'un
    EMF complet. Refus si la chaine des enregistrements ne tombe pas juste (EMR_EOF a la fin,
    nombre annonce par l'en-tete)."""
    nbytes, nrecs = struct.unpack_from("<II", buf, 48)
    pos, vus, res, non_lus = 0, 0, [], Counter()
    while pos < nbytes:
        if pos + 8 > nbytes:
            raise Refus("flux a l'octet %d : EMF tronque" % debut)
        t, s = struct.unpack_from("<II", buf, pos)
        if s < 8 or pos + s > nbytes:
            raise Refus("flux a l'octet %d : enregistrement EMF de taille %d invalide"
                        % (debut, s))
        vus += 1
        if t == EMR_EXTTEXTOUTW:
            if s < 76:
                raise Refus("flux a l'octet %d : texte EMF trop court" % debut)
            x, y, nch, off, options = struct.unpack_from("<iiIII", buf, pos + 36)
            if off + 2 * nch > s:
                raise Refus("flux a l'octet %d : texte EMF hors de son enregistrement" % debut)
            if options & ETO_GLYPH_INDEX and nch > 0:
                non_lus[TEXTE_GLYPHES] += 1
            else:
                try:
                    txt = buf[pos + off:pos + off + 2 * nch].decode("utf-16-le")
                except UnicodeDecodeError:
                    raise Refus("flux a l'octet %d : texte EMF qui n'est pas de l'UTF-16"
                                % debut)
                res.append((x, y, txt))
        elif t in TEXTES_NON_LUS:
            non_lus[TEXTES_NON_LUS[t]] += 1
        elif t == EMR_COMMENT and s >= 16 and \
                struct.unpack_from("<I", buf, pos + 12)[0] == EMR_COMMENT_EMFPLUS:
            non_lus["EMR_COMMENT_EMFPLUS"] += 1
        pos += s
        if t == EMR_EOF:
            break
    if t != EMR_EOF or pos != nbytes or vus != nrecs:
        raise Refus("flux a l'octet %d : EMF incomplet (%d enregistrement(s) lus, %d annonces)"
                    % (debut, vus, nrecs))
    return res, non_lus


def entete(data):
    return {nom: data[o:o + n].rstrip(b" \x00").decode("latin-1") for nom, o, n in CHAMPS}


def lire_page(data, k):
    """(textes, enregistrements non lus, octet de fin) du flux EMF a l'octet k, None pour un
    flux '$$' ; Refus sinon."""
    flux = Lzw(data, k)
    if not flux.lire_jusqua(2):
        raise Refus("flux a l'octet %d : ne se decompresse pas (vide)" % k)
    if bytes(flux.out[:2]) == b"$$":
        return None
    if not flux.lire_jusqua(TAILLE_ENTETE_EMF):
        raise Refus("flux a l'octet %d : ni EMF ni '$$' (trop court)" % k)
    t, _ = struct.unpack_from("<II", flux.out, 0)
    if t != EMR_HEADER or struct.unpack_from("<I", flux.out, 40)[0] != SIGNATURE_EMF:
        raise Refus("flux a l'octet %d : ne contient pas d'EMF" % k)
    nbytes = struct.unpack_from("<I", flux.out, 48)[0]
    if nbytes < TAILLE_ENTETE_EMF:
        raise Refus("flux a l'octet %d : EMF de %d octets annonce, plus court que son en-tete "
                    "(%d)" % (k, nbytes, TAILLE_ENTETE_EMF))
    if not flux.lire_jusqua(nbytes):
        raise Refus("flux a l'octet %d : EMF tronque (%d octets sur %d)"
                    % (k, len(flux.out), nbytes))
    textes, non_lus = textes_emf(bytes(flux.out[:nbytes]), k)
    return textes, non_lus, flux.octet_fin()


def lire(chemin):
    """{'fichier', 'entete', 'pages': [[(x, y, texte)]], 'non_lus': [Counter par page],
    'flux_non_lus'} ; Refus sinon -- y compris sur toute erreur de decodage."""
    try:
        with open(chemin, "rb") as f:
            data = f.read()
    except OSError as e:
        raise Refus("fichier illisible : %s (%s)" % (chemin, e.strerror or e))
    if len(data) < TAILLE_ENTETE or data[0x28:0x46].rstrip(b" ") not in SIGNATURES:
        raise Refus("%s : pas une edition DivaltoViewer reconnue (en-tete inconnu)" % chemin)
    pages, non_lus, dollars = [], [], 0
    k = data.find(MAGIC, TAILLE_ENTETE)
    if k < 0:
        raise Refus("%s : aucun flux compresse (1f 9d 90) apres l'en-tete" % chemin)
    while k >= 0:
        try:
            page = lire_page(data, k)
        except Refus:
            raise
        except Exception as e:  # noqa: BLE001 -- une erreur de decodage n'est jamais un code 1
            raise Refus("flux a l'octet %d : erreur de decodage (%s)" % (k, type(e).__name__))
        if page is None:
            dollars += 1
            k = data.find(MAGIC, k + len(MAGIC))
            continue
        pages.append(page[0])
        non_lus.append(page[1])
        k = data.find(MAGIC, page[2])
    if not pages:
        raise Refus("%s : aucune page EMF" % chemin)
    return {"fichier": chemin, "entete": entete(data), "pages": pages, "non_lus": non_lus,
            "flux_non_lus": dollars}


def non_concluant(ed):
    """Le message de refus si une page porte un enregistrement de texte non lu, sinon None."""
    vus = ["page %d : %s" % (i, ", ".join("%d %s" % (n, nom) for nom, n in sorted(c.items())))
           for i, c in enumerate(ed["non_lus"], 1) if c]
    if not vus:
        return None
    return "%s porte des enregistrements de texte que le script ne lit pas (%s)" % (
        ed["fichier"], " ; ".join(vus))


def resume(ed, avec_textes=False):
    r = {"fichier": ed["fichier"], "entete": ed["entete"], "pages": len(ed["pages"]),
         "textes_par_page": [len(p) for p in ed["pages"]],
         "textes": sum(len(p) for p in ed["pages"]), "flux_non_lus": ed["flux_non_lus"]}
    if avec_textes:
        r["detail"] = [{"page": i, "x": x, "y": y, "texte": t}
                       for i, p in enumerate(ed["pages"], 1) for x, y, t in p]
    return r


def _cles(ed, positions):
    for i, p in enumerate(ed["pages"], 1):
        for x, y, t in p:
            yield (t, i, x, y) if positions else (t,), i


def comparer(a, b, positions=False):
    """En-tete : les champs qui different. Pages : le nombre de pages et, page par page, le
    nombre de textes. Textes : multiensemble par contenu (et par page et point si `positions`) ;
    chaque cle d'un seul cote, avec son surplus et les pages ou il est."""
    tpa, tpb = [len(p) for p in a["pages"]], [len(p) for p in b["pages"]]
    # Une page absente d'un cote vaut None : une page en plus, meme sans texte, differe.
    na = tpa + [None] * (len(tpb) - len(tpa))
    nb = tpb + [None] * (len(tpa) - len(tpb))
    r = {"a": a["fichier"], "b": b["fichier"], "positions": positions,
         "entete": [{"champ": c, "a": a["entete"][c], "b": b["entete"][c]}
                    for c, _, _ in CHAMPS if a["entete"][c] != b["entete"][c]],
         "pages": [len(tpa), len(tpb)],
         "textes": [sum(tpa), sum(tpb)],
         "textes_par_page": [tpa, tpb],
         "pages_differentes": [{"page": i, "textes_a": x, "textes_b": y}
                               for i, (x, y) in enumerate(zip(na, nb), 1) if x != y]}
    ca, cb = Counter(), Counter()
    pa, pb = Counter(), Counter()
    for cle, page in _cles(a, positions):
        ca[cle] += 1
        pa[cle, page] += 1
    for cle, page in _cles(b, positions):
        cb[cle] += 1
        pb[cle, page] += 1
    for nom, x, y, px, py in (("seulement_a", ca, cb, pa, pb), ("seulement_b", cb, ca, pb, pa)):
        liste = []
        for cle in sorted(x, key=lambda c: (c[1:], c[0])):
            surplus = x[cle] - y.get(cle, 0)
            if surplus <= 0:
                continue
            pages = sorted(pg for (c, pg), n in px.items() if c == cle and n > py.get((c, pg), 0))
            e = {"texte": cle[0], "en_plus": surplus, "pages": pages}
            if positions:
                e.update({"page": cle[1], "x": cle[2], "y": cle[3]})
                del e["pages"]
            liste.append(e)
        r[nom] = liste
    r["textes_identiques"] = not r["seulement_a"] and not r["seulement_b"]
    r["pages_identiques"] = not r["pages_differentes"]
    return r


def code_comparaison(r):
    """1 si un champ d'en-tete, le decompte des pages ou les textes different, sinon 0."""
    return 1 if (r["entete"] or not r["pages_identiques"] or not r["textes_identiques"]) else 0


def texte_lecture(r):
    e = r["entete"]
    out = ["%s : signature %s ; version %s ; programme %s ; date %s" % (
        json.dumps(r["fichier"]), json.dumps(e["signature"]), json.dumps(e["version"]),
        json.dumps(e["programme"]), json.dumps(e["date"])),
        "%d page(s), %d texte(s) (%s par page)%s" % (
            r["pages"], r["textes"], ", ".join(str(n) for n in r["textes_par_page"]),
            " ; %d flux '$$' non lu(s)" % r["flux_non_lus"] if r["flux_non_lus"] else "")]
    for t in r.get("detail", []):
        out.append("  page %d  x=%d y=%d  %s" % (t["page"], t["x"], t["y"], json.dumps(t["texte"])))
    return "\n".join(out)


def texte_comparaison(r):
    out = ["a : %s ; b : %s" % (json.dumps(r["a"]), json.dumps(r["b"])),
           "pages %d / %d ; textes %d / %d" % (r["pages"][0], r["pages"][1], r["textes"][0],
                                              r["textes"][1])]
    if r["entete"]:
        for c in r["entete"]:
            out.append("  en-tete %s : %s -> %s" % (c["champ"], json.dumps(c["a"]),
                                                     json.dumps(c["b"])))
    else:
        out.append("  en-tete : aucun champ different")
    for p in r["pages_differentes"]:
        out.append("  page %d : %s dans a, %s dans b" % tuple(
            [p["page"]] + ["absente" if n is None else "%d texte(s)" % n
                           for n in (p["textes_a"], p["textes_b"])]))
    out.append("pages identiques (nombre, textes par page) : %s"
               % ("oui" if r["pages_identiques"] else "non"))
    for nom, cote in (("seulement_a", "a"), ("seulement_b", "b")):
        for t in r[nom]:
            ou = ("page %d x=%d y=%d" % (t["page"], t["x"], t["y"]) if r["positions"]
                  else "page(s) %s" % ",".join(str(p) for p in t["pages"]))
            out.append("  seulement %s (%s, x%d) : %s" % (cote, ou, t["en_plus"],
                                                        json.dumps(t["texte"])))
    out.append("textes identiques : %s%s" % ("oui" if r["textes_identiques"] else "non",
                                            " (positions comprises)" if r["positions"] else ""))
    return "\n".join(out)


class Parseur(argparse.ArgumentParser):
    """Une erreur d'usage : la ligne d'usage sur stderr, l'erreur en JSON sur stdout, code 2."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print(json.dumps({"error": "usage : %s" % message}))
        sys.exit(2)


def main(argv=None):
    p = Parseur(
        description="Lit une edition DivaltoViewer (.dhvw) ou en compare deux (lecture seule).")
    p.add_argument("editions", nargs="+", metavar="edition.dhvw", help="Une ou deux editions")
    p.add_argument("--textes", action="store_true",
                   help="Une edition : chaque texte avec sa page et son point x, y")
    p.add_argument("--positions", action="store_true",
                   help="Deux editions : la page et le point x, y comptent dans la comparaison")
    p.add_argument("--json", action="store_true", help="Sortie JSON")
    a = p.parse_args(argv)
    if len(a.editions) > 2:
        p.error("une ou deux editions, pas %d" % len(a.editions))
    if a.textes and len(a.editions) == 2:
        p.error("--textes ne vaut que pour une edition, pas pour deux")
    if a.positions and len(a.editions) == 1:
        p.error("--positions ne vaut que pour deux editions, pas pour une")
    try:
        lues = [lire(f) for f in a.editions]
    except Refus as e:
        print(json.dumps({"error": "refus : %s" % e}))
        return 2
    quoi = "lecture" if len(lues) == 1 else "comparaison"
    for ed in lues:
        motif = non_concluant(ed)
        if motif:
            print(json.dumps({"error": "refus : %s non concluante : %s" % (quoi, motif)}))
            return 2
    if len(lues) == 1:
        r = resume(lues[0], a.textes)
        print(json.dumps(r, indent=1) if a.json else texte_lecture(r))
        return 0
    r = comparer(lues[0], lues[1], a.positions)
    print(json.dumps(r, indent=1) if a.json else texte_comparaison(r))
    return code_comparaison(r)


if __name__ == "__main__":
    sys.exit(main())
