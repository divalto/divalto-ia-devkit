#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`generate_rsql.py` -- ce que le rapport dit du fichier se lit SUR le fichier.

Le rapport ecrivait `"encoding": "iso-8859-1"` et `"line_endings": "CRLF"` en dur, et
prenait `bytes` sur le buffer memoire : trois affirmations vraies par construction, qui
le restaient quand l'ecriture produisait autre chose. Mesure avant correction, sur
l'entite des cas (Retail / FamRglt / RtlFamRglt / RgltFam) : un fichier purement ASCII
etait annonce `iso-8859-1`, et une description de 210 caracteres produisait une ligne de
265 caracteres -- que XWin refuse d'ouvrir -- avec un rapport identique a celui d'un
fichier sain, exit 0. (Les longueurs dependent de l'entite : ce generateur passe 251 a
197 caracteres de description, celui du Module Check a 190, celui du zoom a 221.)

La relecture est celle de `generate_mchk.py`, copiee a l'identique : le cas 13 de
`generating-objet-metier/tests/test_relecture_effet.py` compare les deux arbres
syntaxiques. Ici on verifie le COMPORTEMENT de ce script-ci, dans sa propre sortie.

Comme sur le chemin nominal une mesure et un litteral disent la meme chose, les cas 3
et 4 font mentir l'ecriture (UTF-8, troncature sur une fin de ligne) et exigent que
le rapport le voie ; le cas 1 et le cas 5 font la preuve sans rien falsifier.

Lancer :
    py generating-recordsql/tests/test_relecture_effet.py
"""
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
NOM = "generate_rsql"
GENERATEUR = os.path.join(SCRIPTS, NOM + ".py")
EXT = ".dhsq"
SKILL_MD = os.path.join(SKILL, "SKILL.md")
# Mesure : au-dela de SEUIL caracteres de description (entite d'exemple FamRglt), une
# ligne du fichier depasse 251 caracteres.
SEUIL = 196
PARAMS = ["--params", "--domaine", "Retail", "--entite", "FamRglt", "--table",
          "RtlFamRglt", "--champ-cle", "RgltFam"]

DETOURNEMENT = '''
import importlib.util, os, sys

SCRIPTS, NOM, SORTIE, MODE = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
PARAMS = sys.argv[5:]
sys.path.insert(0, SCRIPTS)
_spec = importlib.util.spec_from_file_location(NOM, os.path.join(SCRIPTS, NOM + ".py"))
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
_vraie = _mod.write_iso8859
CRLF = bytes([13, 10])


def _ecriture_qui_ment(path, content):
    contenu, intention = _vraie(path, content)
    if contenu is None:
        return contenu, intention
    donnees = open(path, "rb").read()
    if MODE == "utf8":
        donnees = contenu.encode("utf-8")
    elif MODE == "tronque_ligne":
        donnees = donnees[:donnees.index(CRLF, 100) + 2]
    elif MODE == "meme_taille":
        # un octet du MILIEU change, hors fin de ligne : la taille ne bouge pas, les
        # fins de ligne non plus. Seule une comparaison octet pour octet le voit.
        i = len(donnees) // 2
        while donnees[i:i + 1] in (bytes([13]), bytes([10])):
            i += 1
        octet = bytes([88]) if donnees[i:i + 1] != bytes([88]) else bytes([89])
        donnees = donnees[:i] + octet + donnees[i + 1:]
    with open(path, "wb") as fh:
        fh.write(donnees)
    return contenu, intention


_mod.write_iso8859 = _ecriture_qui_ment
sys.argv = [NOM + ".py"] + PARAMS + ["--output", SORTIE]
_mod.main()
'''


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    tmp = tempfile.mkdtemp(prefix=NOM + "_")
    echecs = []

    def check(titre, cond, detail=""):
        print(("  OK    %s" % titre) if cond else ("  ECHEC %s  %s" % (titre, detail)))
        if not cond:
            echecs.append(titre)

    def decoder(r):
        out = r.stdout.decode("utf-8", "replace")
        try:
            return json.loads(out[out.index("{"):]) if "{" in out else None
        except Exception:
            return None

    def lancer(sortie, description):
        r = subprocess.run([sys.executable, GENERATEUR] + PARAMS
                           + ["--description", description, "--output", sortie],
                           capture_output=True, cwd=SCRIPTS)
        return r.returncode, decoder(r), r.stderr.decode("utf-8", "replace")

    def detourner(mode, sortie):
        pilote = os.path.join(tmp, "detournement_%s.py" % mode)
        io.open(pilote, "w", encoding="utf-8", newline="").write(DETOURNEMENT)
        r = subprocess.run([sys.executable, pilote, SCRIPTS, NOM, sortie, mode] + PARAMS
                           + ["--description", "Famille de règlement"],
                           capture_output=True, cwd=tmp)
        return r.returncode, decoder(r), r.stderr.decode("utf-8", "replace")

    def ecart(js, motif):
        return js is not None and any(re.search(motif, e, re.I)
                                      for e in (js.get("ecarts") or []))

    try:
        # 1. chemin nominal, description sans accent : le fichier est purement ASCII
        f1 = os.path.join(tmp, "a" + EXT)
        code1, js1, err1 = lancer(f1, "Famille de reglement")
        check("1. nominal : exit 0, `conforme: true`, aucun ecart",
              code1 == 0 and js1 is not None and js1.get("conforme") is True
              and js1.get("ecarts") == [], "code=%s %s" % (code1, str(js1)[:200]))
        check("1b. `encoding` est MESURE : `us-ascii`, pas le litteral `iso-8859-1`",
              js1 is not None and js1.get("encoding") == "us-ascii", str(js1)[:200])
        check("1c. `bytes` est la taille du fichier sur le disque",
              js1 is not None and os.path.isfile(f1)
              and js1.get("bytes") == os.path.getsize(f1), str(js1)[:200])

        # 2. description accentuee : iso-8859-1 mesure, et conforme
        f2 = os.path.join(tmp, "b" + EXT)
        code2, js2, _ = lancer(f2, "Famille de règlement")
        check("2. description accentuee : `iso-8859-1` mesure, conforme",
              js2 is not None and js2.get("encoding") == "iso-8859-1"
              and js2.get("conforme") is True, str(js2)[:200])

        # 3. une ecriture en UTF-8 est vue
        f3 = os.path.join(tmp, "c" + EXT)
        code3, js3, err3 = detourner("utf8", f3)
        check("3. ecriture detournee en UTF-8 : detectee, non conforme, exit 2",
              code3 == 2 and js3 is not None and js3.get("encoding") == "utf-8"
              and js3.get("conforme") is False and ecart(js3, r"UTF-8"),
              "code=%s %s" % (code3, str(js3)[:220]))

        # 4. une troncature qui tombe sur une fin de ligne est vue
        f4 = os.path.join(tmp, "d" + EXT)
        code4, js4, err4 = detourner("tronque_ligne", f4)
        check("4. troncature sur une fin de ligne : non conforme, exit 2",
              code4 == 2 and ecart(js4, r"pas celui qui devait"),
              "code=%s %s" % (code4, str(js4)[:220]))

        # 4b. une alteration de MEME TAILLE : la fidelite est octet pour octet
        f4b = os.path.join(tmp, "d2" + EXT)
        code4b, js4b, err4b = detourner("meme_taille", f4b)
        check("4b. un octet change sans changer la taille : non conforme, exit 2",
              code4b == 2 and js4b is not None and js4b.get("conforme") is False
              and ecart(js4b, r"pas celui qui devait"),
              "code=%s %s" % (code4b, str(js4b)[:220]))
        check("4c. temoin : meme taille que l'intention, fins de ligne intactes",
              os.path.isfile(f4b) and os.path.isfile(f2)
              and os.path.getsize(f4b) == os.path.getsize(f2)
              and js4b is not None and js4b.get("bytes") == os.path.getsize(f4b)
              and js4b.get("line_endings") == "CRLF",
              "%s vs %s -- %s" % (os.path.isfile(f4b) and os.path.getsize(f4b),
                                  os.path.isfile(f2) and os.path.getsize(f2),
                                  str(js4b)[:200]))
        check("4d. et les ecarts sont DITS sur stderr, pas seulement dans le JSON",
              "n'est pas conforme a la relecture" in err4b
              and "pas celui qui devait" in err4b, err4b[:240])

        # 5. une description longue produit une ligne que XWin refuse d'ouvrir
        f5 = os.path.join(tmp, "e" + EXT)
        code5, js5, _ = lancer(f5, ("abcdefghij" * 40)[:SEUIL + 1])
        check("5. description de %d caracteres : ligne > 251, non conforme, exit 2"
              % (SEUIL + 1), code5 == 2 and js5 is not None
              and js5.get("conforme") is False and ecart(js5, r"> ?251"),
              "code=%s %s" % (code5, str(js5)[:220]))
        f5b = os.path.join(tmp, "f" + EXT)
        code5b, js5b, _ = lancer(f5b, ("abcdefghij" * 40)[:SEUIL])
        check("5b. la borne mesuree tient : %d caracteres, conforme" % SEUIL,
              code5b == 0 and js5b is not None and js5b.get("conforme") is True,
              "code=%s %s" % (code5b, str(js5b)[:200]))

        # 6. le contrat de sortie est ecrit dans SKILL.md
        ligne = [l for l in io.open(SKILL_MD, encoding="utf-8").read().splitlines()
                 if l.startswith("| `scripts/%s.py`" % NOM)]
        # Propositions entieres : les mots-cles seuls survivent a une phrase qui les nie.
        check("6. SKILL.md : la ligne du generateur PROMET la relecture et son exit 2",
              len(ligne) == 1
              and "`conforme: false`, la liste `ecarts` et exit 2 des que la relecture "
                  "trouve un ecart" in ligne[0]
              and "et `bytes` sont **mesures sur le fichier**" in ligne[0],
              str(ligne)[:300])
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
