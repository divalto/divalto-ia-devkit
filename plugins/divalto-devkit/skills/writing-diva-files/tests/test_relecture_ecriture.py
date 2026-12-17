#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Les ecrivains du skill relisent leur effet -- et ne certifient que ce qu'ils ont relu.

Quatre sites ou le verdict ne venait pas du disque :

- `write_file.py` rendait `"encoding": "iso-8859-1"` et `"line_endings": "CRLF"` ecrits en
  dur, et `bytes` pris sur le buffer. Trois affirmations vraies par construction : un
  fichier purement ASCII etait annonce `iso-8859-1`, et une ecriture alteree donnait le
  meme rapport qu'une ecriture saine, exit 0.
- `add_zoom_constant.py` posait `success: true` juste apres l'ecriture, sans relire.
- `convert_file.py` rendait `verified: true` sur un fichier dont une ligne depasse 251
  caracteres -- que `verify_encoding.py` refuse, et que XWin refuse d'ouvrir. Or la page
  du skill affirme que `verified` applique les memes controles que `valid`.
- `move_file.py` rendait `octets` = la taille de la SOURCE, prise avant le transport :
  sur un transport infidele, le champ decrivait un autre fichier que la destination.

COMMENT CES CAS FONT LEUR PREUVE
--------------------------------
Sur le chemin nominal, un litteral et une mesure disent la meme chose. Les cas qui font
mentir l'ecriture le font de l'EXTERIEUR : le pilote remplace `open` (ou `shutil`) pendant
l'execution du script, sans rien presupposer de sa structure interne -- le meme pilote
tourne donc contre le code d'avant et contre le code corrige.

Lancer :
    py writing-diva-files/tests/test_relecture_ecriture.py
"""
import ast
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
SCRIPTS = os.path.join(SKILL, "scripts")
WRITE = os.path.join(SCRIPTS, "write_file.py")
AZC = os.path.join(SCRIPTS, "add_zoom_constant.py")
CONVERT = os.path.join(SCRIPTS, "convert_file.py")
MOVE = os.path.join(SCRIPTS, "move_file.py")
VERIFY = os.path.join(SCRIPTS, "verify_encoding.py")
PATCH = os.path.join(SCRIPTS, "patch_file.py")
SKILL_MD = os.path.join(SKILL, "SKILL.md")
REGLES = os.path.join(SKILL, "reference", "encoding-rules.md")

# Pilote : lance un script du skill en faisant mentir l'ecriture de la CIBLE.
#   open:<mode>   -> les ecritures binaires de la cible passent par _alterer
#   shutil:moitie -> shutil.copy2 / shutil.move ne posent que la moitie des octets
PILOTE = '''
import builtins, os, runpy, shutil, sys

SCRIPT, CIBLE, MODE = sys.argv[1], sys.argv[2], sys.argv[3]
ARGS = sys.argv[4:]
CIBLE = os.path.normcase(os.path.abspath(CIBLE))
CRLF = bytes([13, 10])
_vrai_open = builtins.open


def _alterer(data):
    if MODE == "open:utf8":
        return data.decode("iso-8859-1").encode("utf-8")
    if MODE == "open:lf":
        return data.replace(CRLF, bytes([10]))
    if MODE == "open:tronque_ligne":
        return data[:data.index(CRLF) + 2]
    if MODE == "open:joint":
        # toutes les lignes collees en une seule : la ligne physique depasse 251
        return data.replace(CRLF, b"") + CRLF
    if MODE == "open:sans_crlf_final":
        # seul le CRLF final saute : le fichier reste bien forme, et la fidelite a
        # l'intention est rompue -- mais l'Erreur 135 doit etre dite POUR ELLE-MEME
        return data.rstrip(CRLF)
    if MODE == "open:bom":
        return bytes([0xEF, 0xBB, 0xBF]) + data
    if MODE == "open:mojibake":
        # un vrai Latin-1 deja present ET une sequence UTF-8 residuelle
        return data + b"; caf" + bytes([0xC3, 0xA9]) + CRLF
    return data


class _EcritureQuiMent:
    def __init__(self, f):
        self._f = f

    def write(self, data):
        return self._f.write(_alterer(bytes(data)))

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
    if (MODE.startswith("open:") and isinstance(fichier, (str, os.PathLike))
            and os.path.normcase(os.path.abspath(os.fspath(fichier))) == CIBLE
            and "w" in mode and "b" in mode):
        return _EcritureQuiMent(f)
    return f


def _copie_moitie(src, dst, *a, **k):
    donnees = _vrai_open(src, "rb").read()
    with _vrai_open(dst, "wb") as f:
        f.write(donnees[:len(donnees) // 2])
    return dst


def _move_moitie(src, dst, *a, **k):
    _copie_moitie(src, dst)
    os.remove(src)
    return dst


builtins.open = _open
if MODE == "shutil:moitie":
    shutil.copy2 = _copie_moitie
    shutil.move = _move_moitie
sys.argv = [SCRIPT] + ARGS
runpy.run_path(SCRIPT, run_name="__main__")
'''


def decoder(out):
    try:
        return json.loads(out[out.index("{"):]) if "{" in out else None
    except Exception:
        return None


def lancer(script, args):
    r = subprocess.run([sys.executable, script] + args, capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    return r.returncode, decoder(out), r.stderr.decode("utf-8", "replace")


def arbre_corps(chemin, nom):
    """ast.dump du CORPS d'une fonction (docstring exclue), variables LOCALES renommees
    dans leur ordre d'apparition : compare deux copies d'une meme fonction meme si leur
    nom, leur docstring ou le nom d'une variable locale different (les copies de
    `patch_file` et `convert_file` ecrivent `total` la ou l'original ecrit `L`). Les noms
    qui ne sont pas des locales -- `len`, un appel de fonction -- restent compares tels
    quels : remplacer `len` par autre chose fait diverger."""
    for n in ast.parse(io.open(chemin, encoding="utf-8").read()).body:
        if isinstance(n, ast.FunctionDef) and n.name == nom:
            corps = n.body
            if corps and isinstance(corps[0], ast.Expr) and \
                    isinstance(getattr(corps[0], "value", None), ast.Constant):
                corps = corps[1:]
            locales = [a.arg for a in n.args.args]
            for s in corps:
                for x in ast.walk(s):
                    if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store) \
                            and x.id not in locales:
                        locales.append(x.id)
            nouveaux = {v: "v%d" % i for i, v in enumerate(locales)}
            sortie = []
            for s in corps:
                s = ast.parse(ast.unparse(s)).body[0]
                for x in ast.walk(s):
                    if isinstance(x, ast.Name) and x.id in nouveaux:
                        x.id = nouveaux[x.id]
                sortie.append(ast.dump(s))
            return "\n".join(sortie)
    return None


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    tmp = tempfile.mkdtemp(prefix="relecture_wdf_")
    pilote = os.path.join(tmp, "pilote.py")
    io.open(pilote, "w", encoding="utf-8", newline="").write(PILOTE)
    echecs = []

    def check(titre, cond, detail=""):
        print(("  OK    %s" % titre) if cond else ("  ECHEC %s  %s" % (titre, detail)))
        if not cond:
            echecs.append(titre)

    def detourner(script, cible, mode, args):
        r = subprocess.run([sys.executable, pilote, script, cible, mode] + args,
                           capture_output=True, cwd=tmp)
        out = r.stdout.decode("utf-8", "replace")
        return r.returncode, decoder(out), r.stderr.decode("utf-8", "replace")

    def w(nom, octets):
        p = os.path.join(tmp, nom)
        with open(p, "wb") as f:
            f.write(octets)
        return p

    def a_issue(js, motif):
        return js is not None and any(re.search(motif, i, re.I)
                                      for i in (js.get("issues") or []))

    CONTENU = "; ligne 1\r\nProc Test()\r\n  ; ligne 3\r\nEndProc\r\n"
    try:
        # ============================ write_file ====================================
        src_ascii = w("contenu_ascii.txt", CONTENU.encode("utf-8"))
        src_accent = w("contenu_accent.txt", "; génération\r\n".encode("utf-8"))
        f1 = os.path.join(tmp, "w_ascii.dhsp")
        c1, js1, e1 = lancer(WRITE, ["--path", f1, "--content-file", src_ascii])
        check("W1. write_file nominal : exit 0, `verified: true`, aucune issue",
              c1 == 0 and js1 is not None and js1.get("verified") is True
              and js1.get("issues") == [], "code=%s %s" % (c1, str(js1)[:200]))
        check("W1b. `encoding` est MESURE : `us-ascii` pour un contenu sans accent",
              js1 is not None and js1.get("encoding") == "us-ascii", str(js1)[:200])
        check("W1c. `bytes` est la taille du fichier sur le disque",
              js1 is not None and os.path.isfile(f1)
              and js1.get("bytes") == os.path.getsize(f1), str(js1)[:200])

        f2 = os.path.join(tmp, "w_accent.dhsp")
        c2, js2, e2 = lancer(WRITE, ["--path", f2, "--content-file", src_accent])
        check("W2. contenu accentue : `iso-8859-1` mesure et `verified: true`",
              c2 == 0 and js2 is not None and js2.get("encoding") == "iso-8859-1"
              and js2.get("verified") is True, "code=%s %s" % (c2, str(js2)[:200]))

        f3 = os.path.join(tmp, "w_utf8.dhsp")
        c3, js3, e3 = detourner(WRITE, f3, "open:utf8",
                                ["--path", f3, "--content-file", src_accent])
        check("W3. ecriture alteree en UTF-8 : `verified: false`, `utf-8` mesure, exit 1",
              c3 == 1 and js3 is not None and js3.get("verified") is False
              and js3.get("encoding") == "utf-8" and a_issue(js3, r"UTF-8"),
              "code=%s %s" % (c3, str(js3)[:220]))
        check("W3b. temoin : le fichier sur le disque est bien en UTF-8",
              os.path.isfile(f3) and b"\xc3\xa9" in io.open(f3, "rb").read())

        f4 = os.path.join(tmp, "w_tronque.dhsp")
        c4, js4, e4 = detourner(WRITE, f4, "open:tronque_ligne",
                                ["--path", f4, "--content-file", src_ascii])
        check("W4. troncature sur une fin de ligne : `verified: false`, exit 1",
              c4 == 1 and js4 is not None and js4.get("verified") is False
              and a_issue(js4, r"pas celui qui devait"),
              "code=%s %s" % (c4, str(js4)[:220]))
        check("W4b. et l'ecart est dit sur stderr", "pas celui qui devait" in e4, e4[:200])

        f5 = os.path.join(tmp, "w_lf.dhsp")
        c5, js5, e5 = detourner(WRITE, f5, "open:lf", ["--path", f5, "--content-file", src_ascii])
        check("W5. fins de ligne alterees en LF : `line_endings` mesure `LF`, non verifie",
              js5 is not None and js5.get("line_endings") == "LF"
              and js5.get("verified") is False and a_issue(js5, r"\bLF\b"),
              "code=%s %s" % (c5, str(js5)[:220]))

        # Les trois controles suivants ne peuvent echouer qu'a la relecture : le contenu
        # est valide AVANT l'ecriture. Chacun cherche SON ecart -- la fidelite a
        # l'intention est rompue aussi, et suffirait seule a rendre `verified: false`.
        src_long = w("contenu_long.txt", ("; " + "B" * 60 + "\r\n").encode("utf-8") * 6)
        f6 = os.path.join(tmp, "w_joint.dhsp")
        c6, js6, e6 = detourner(WRITE, f6, "open:joint",
                                ["--path", f6, "--content-file", src_long])
        check("W6. ligne physique > 251 a la relecture : issue nommee, non verifie",
              js6 is not None and js6.get("verified") is False and a_issue(js6, r"> ?251"),
              "code=%s %s" % (c6, str(js6)[:220]))
        f7 = os.path.join(tmp, "w_bom.dhsp")
        c7, js7, e7 = detourner(WRITE, f7, "open:bom",
                                ["--path", f7, "--content-file", src_accent])
        check("W7. BOM a la relecture : issue nommee, non verifie",
              js7 is not None and js7.get("verified") is False and a_issue(js7, r"\bBOM\b"),
              "code=%s %s" % (c7, str(js7)[:220]))
        f8 = os.path.join(tmp, "w_mojibake.dhsp")
        c8, js8, e8 = detourner(WRITE, f8, "open:mojibake",
                                ["--path", f8, "--content-file", src_accent])
        check("W8. mojibake mele a du Latin-1 a la relecture : issue nommee, non verifie",
              js8 is not None and js8.get("verified") is False
              and js8.get("encoding") == "iso-8859-1" and a_issue(js8, r"residuelle"),
              "code=%s %s" % (c8, str(js8)[:220]))

        f9 = os.path.join(tmp, "w_sans_crlf_final.dhsp")
        c9, js9, e9 = detourner(WRITE, f9, "open:sans_crlf_final",
                                ["--path", f9, "--content-file", src_ascii])
        check("W9. pas de CRLF final a la relecture : l'Erreur 135 est dite, non verifie",
              js9 is not None and js9.get("verified") is False
              and a_issue(js9, r"Erreur 135"), "code=%s %s" % (c9, str(js9)[:240]))
        check("W9b. temoin : le fichier detourne ne finit vraiment pas par un CRLF",
              os.path.isfile(f9) and not io.open(f9, "rb").read().endswith(b"\r\n"))

        # ========================= add_zoom_constant ================================
        base = (b"; Constantes de zoom\r\n;REGLE ECRITURE: une ligne par zoom\r\n"
                b"ZOOM_ART          =  1000\t; Zoom article\r\n")
        a1 = w("azc_nominal.dhsp", base)
        ca1, jsa1, ea1 = lancer(AZC, ["--file", a1, "--instance", "MonEntite",
                                      "--num", "9400", "--comment", "Mon entite"])
        check("A1. add_zoom_constant nominal : `success: true`, constante sur le disque",
              ca1 == 0 and jsa1 is not None and jsa1.get("success") is True
              and b"C_ZOOM_MonEntite_9400" in io.open(a1, "rb").read(),
              "code=%s %s" % (ca1, str(jsa1)[:200]))
        a2 = w("azc_tronque.dhsp", base)
        ca2, jsa2, ea2 = detourner(AZC, a2, "open:tronque_ligne",
                                   ["--file", a2, "--instance", "MonEntite", "--num",
                                    "9400", "--comment", "Mon entite"])
        check("A2. ecriture alteree : `success: false` et exit non nul, pas un succes",
              ca2 != 0 and jsa2 is not None and jsa2.get("success") is False,
              "code=%s %s" % (ca2, str(jsa2)[:220]))
        check("A2b. temoin : la constante n'est effectivement PAS sur le disque",
              b"C_ZOOM_MonEntite_9400" not in io.open(a2, "rb").read())

        # ============================ convert_file ==================================
        longue = "; " + "A" * 300
        k1 = w("conv_longue_utf8.dhsp", ("; café\n" + longue + "\n").encode("utf-8"))
        ck1, jsk1, ek1 = lancer(CONVERT, ["--path", k1, "--no-backup"])
        check("K1. conversion d'un fichier a ligne > 251 : `verified: false`, exit 1",
              ck1 == 1 and jsk1 is not None and jsk1.get("verified") is False
              and a_issue(jsk1, r"> ?251"), "code=%s %s" % (ck1, str(jsk1)[:220]))
        cv1, jsv1, _ = lancer(VERIFY, ["--path", k1])
        check("K1b. temoin : verify_encoding refuse le meme fichier converti",
              jsv1 is not None and jsv1.get("valid") is False, str(jsv1)[:200])
        k2 = w("conv_longue_propre.dhsp", (longue + "\r\n").encode("iso-8859-1"))
        ck2, jsk2, ek2 = lancer(CONVERT, ["--path", k2, "--no-backup"])
        check("K2. fichier sans rien a convertir mais ligne > 251 : `verified: false`",
              ck2 == 1 and jsk2 is not None and jsk2.get("converted") is False
              and jsk2.get("verified") is False and a_issue(jsk2, r"> ?251"),
              "code=%s %s" % (ck2, str(jsk2)[:220]))
        k3 = w("conv_propre.dhsp", b"; caf\xe9\r\n")
        ck3, jsk3, _ = lancer(CONVERT, ["--path", k3, "--no-backup"])
        check("K3. garde : un fichier propre reste `verified: true`, exit 0",
              ck3 == 0 and jsk3 is not None and jsk3.get("verified") is True,
              "code=%s %s" % (ck3, str(jsk3)[:200]))

        # ============================= move_file ====================================
        src = w("mv_source.dhsp", CONTENU.encode("iso-8859-1") * 4)
        dest = os.path.join(tmp, "mv_dest.dhsp")
        taille_src = os.path.getsize(src)
        cm, jsm, em = detourner(MOVE, dest, "shutil:moitie",
                                ["--source", src, "--dest", dest, "--copy"])
        check("M1. transport infidele : `transport_fidele: false`, exit 2",
              cm == 2 and jsm is not None and jsm.get("transport_fidele") is False,
              "code=%s %s" % (cm, str(jsm)[:200]))
        check("M1b. `octets` decrit la DESTINATION relue, pas la source",
              jsm is not None and os.path.isfile(dest)
              and jsm.get("octets") == os.path.getsize(dest)
              and jsm.get("octets") != taille_src,
              "octets=%s dest=%s source=%s" % (
                  jsm.get("octets") if jsm else None,
                  os.path.getsize(dest) if os.path.isfile(dest) else "absente", taille_src))

        # ================= miroirs intra-skill : une detection, une seule ==========
        for nom in ("detect_encoding", "detect_line_endings"):
            check("X1. write_file.%s = verify_encoding.%s" % (nom, nom),
                  arbre_corps(WRITE, nom) is not None
                  and arbre_corps(WRITE, nom) == arbre_corps(VERIFY, nom),
                  "absente ou divergente")
        canon = arbre_corps(VERIFY, "find_utf8_residue")
        for script in (WRITE, PATCH, CONVERT):
            check("X2. %s : le compte de mojibake = verify_encoding.find_utf8_residue"
                  % os.path.basename(script),
                  canon is not None and arbre_corps(script, "_utf8_residue_count") == canon,
                  "absente ou divergente")
        hors = arbre_corps(VERIFY, "sequences_hors_latin1")
        for script in (WRITE, PATCH):
            check("X3. %s : les caracteres hors Latin-1 = verify_encoding.sequences_hors_latin1"
                  % os.path.basename(script),
                  hors is not None and arbre_corps(script, "sequences_hors_latin1") == hors,
                  "absente ou divergente")

        # ============================ la page ======================================
        page = io.open(SKILL_MD, encoding="utf-8").read()
        ligne = [l for l in page.splitlines() if l.startswith("| `scripts/write_file.py`")]
        check("D1. SKILL.md : la sortie de write_file nomme `verified` et `issues`",
              len(ligne) == 1 and "verified" in ligne[0] and "issues" in ligne[0],
              str(ligne)[:200])
        regles = io.open(REGLES, encoding="utf-8").read()
        check("D2. encoding-rules.md ne dit plus que write_file ne rend pas `verified`",
              "`write_file.py` n'en rend" not in re.sub(r"\s+", " ", regles)
              and re.search(r"`write_file\.py`[^.]*relit", re.sub(r"\s+", " ", regles)),
              "phrase d'avant presente, ou relecture non dite")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
