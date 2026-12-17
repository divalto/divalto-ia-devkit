#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`generate_mchk.py` -- ce que le rapport dit du fichier se lit SUR le fichier.

Trois champs decrivaient le fichier produit sans jamais le regarder : `encoding` et
`line_endings` etaient des chaines ecrites en dur dans le rapport, `bytes` se prenait
sur le buffer memoire au lieu du disque. Un litteral est vrai par construction : il
reste vrai mot pour mot quand l'ecriture a produit autre chose. Le partenaire lisait
donc « iso-8859-1 / CRLF » sur un fichier que son IDE refuse d'ouvrir.

COMMENT CES CAS FONT LEUR PREUVE
--------------------------------
Sur le chemin nominal, un litteral et une mesure disent la MEME chose -- c'est
precisement ce qui rend le defaut invisible. Il faut donc faire mentir l'ecriture.
Les cas 3 a 11 remplacent `write_iso8859` par une version qui ecrit autre chose que ce
qu'elle annonce (UTF-8, LF, fichier tronque, efface, BOM, mojibake...) et exigent que
le rapport le VOIE -- et chacun cherche SON ecart, pas seulement `conforme: false` :
depuis que la relecture compare aussi le disque a l'intention, un seul ecart suffit a
rendre le verdict faux, et un cas qui ne lirait que le verdict ne garderait plus sa
propre regle.

Le cas 2 fait la meme preuve sans rien falsifier : une description sans accent produit
un fichier purement ASCII, et le rapport doit le DIRE (`us-ascii`) au lieu de reciter
son intention. Le cas 12 aussi : une description longue produit, sur le chemin
nominal, des lignes que XWin refuse d'ouvrir -- la relecture certifiait le fichier.

Les cas 13 et 14 gardent les MIROIRS : la meme relecture vit dans les trois
generateurs du pattern (`generate_mchk`, `generate_rsql`, `generate_zoom`), et sa
detection d'encodage est celle du verificateur du plugin
(`writing-diva-files/scripts/verify_encoding.py`). Ils comparent l'arbre syntaxique des
fonctions : une correction faite dans une copie et pas dans l'autre les fait tomber.

Lancer :
    py generating-objet-metier/tests/test_relecture_effet.py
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
GENERATEUR = os.path.join(SCRIPTS, "generate_mchk.py")
PLUGIN_SKILLS = os.path.abspath(os.path.join(SKILL, ".."))
JUMEAUX = [
    os.path.join(PLUGIN_SKILLS, "generating-recordsql", "scripts", "generate_rsql.py"),
    os.path.join(PLUGIN_SKILLS, "generating-zoom-sql", "scripts", "generate_zoom.py"),
]
VERIFICATEUR = os.path.join(PLUGIN_SKILLS, "writing-diva-files", "scripts",
                            "verify_encoding.py")
SKILL_MD = os.path.join(SKILL, "SKILL.md")

# Un module de detournement : il charge le generateur, remplace son ecriture par une
# version qui MENT (elle rend ce que le script voulait ecrire et pose autre chose sur
# le disque), puis lance main(). Ecrit dans le repertoire temporaire pour ne rien livrer.
DETOURNEMENT = '''
import importlib.util, os, sys

SCRIPTS, SORTIE, MODE = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, SCRIPTS)
_spec = importlib.util.spec_from_file_location(
    "generate_mchk", os.path.join(SCRIPTS, "generate_mchk.py"))
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)

_vraie_ecriture = _mod.write_iso8859
CRLF = bytes([13, 10])


def _ecriture_qui_ment(path, content):
    contenu, intention = _vraie_ecriture(path, content)
    if contenu is None:
        return contenu, intention
    with open(path, "rb") as fh:
        donnees = fh.read()
    if MODE == "utf8":
        donnees = contenu.encode("utf-8")
    elif MODE == "lf":
        donnees = donnees.replace(CRLF, bytes([10]))
    elif MODE == "tronque":
        donnees = donnees[:100]
    elif MODE == "tronque_ligne":
        # coupe APRES une fin de ligne : le fichier reste bien forme, il est juste court
        donnees = donnees[:donnees.index(CRLF, 100) + 2]
    elif MODE == "sans_crlf_final":
        # le fichier genere finit par plusieurs lignes vides : retirer 2 octets laisserait
        # un CRLF final, et le cas passerait sans rien mesurer
        donnees = donnees.rstrip(CRLF)
    elif MODE == "meme_taille":
        # un octet du MILIEU change, hors fin de ligne : la taille ne bouge pas, les
        # fins de ligne non plus. Seule une comparaison octet pour octet le voit.
        i = len(donnees) // 2
        while donnees[i:i + 1] in (bytes([13]), bytes([10])):
            i += 1
        octet = bytes([88]) if donnees[i:i + 1] != bytes([88]) else bytes([89])
        donnees = donnees[:i] + octet + donnees[i + 1:]
    elif MODE == "cr_seul":
        donnees = donnees.replace(CRLF, bytes([13]), 1)
    elif MODE == "bom":
        donnees = bytes([0xEF, 0xBB, 0xBF]) + donnees
    elif MODE == "mojibake":
        # un vrai Latin-1 (la description accentuee) ET une sequence UTF-8 residuelle
        donnees = donnees + b"; caf" + bytes([0xC3, 0xA9]) + CRLF
    if MODE == "absent":
        os.remove(path)
    else:
        with open(path, "wb") as fh:
            fh.write(donnees)
    # Ce qui est rendu reste l'INTENTION : c'est la source que le rapport lisait.
    return contenu, intention


_mod.write_iso8859 = _ecriture_qui_ment
sys.argv = ["generate_mchk.py", "--params", "--domaine", "Retail",
            "--entite", "FamRglt", "--table", "RtlFamRglt",
            "--champ-cle", "RgltFam", "--description", "Famille de r\\u00e8glement",
            "--ce", "Ce1,5", "--msg-non-trouve", "9001", "--output", SORTIE]
_mod.main()
'''


def fonctions(chemin, noms):
    """{nom: ast.dump(def)} pour les fonctions de premier niveau nommees."""
    arbre = ast.parse(io.open(chemin, encoding="utf-8").read())
    trouve = {}
    for n in arbre.body:
        if isinstance(n, ast.FunctionDef) and n.name in noms:
            trouve[n.name] = ast.dump(n)
        if isinstance(n, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id in noms for t in n.targets):
            trouve[n.targets[0].id] = ast.dump(n.value)
    return trouve


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    tmp = tempfile.mkdtemp(prefix="mchk_")
    echecs = []

    def check(titre, cond, detail=""):
        if cond:
            print("  OK    %s" % titre)
        else:
            print("  ECHEC %s  %s" % (titre, detail))
            echecs.append(titre)

    def lancer(sortie, description="Famille de reglement"):
        """Lance le generateur normalement. Rend (code, json, stderr)."""
        cmd = [sys.executable, GENERATEUR, "--params", "--domaine", "Retail",
               "--entite", "FamRglt", "--table", "RtlFamRglt",
               "--champ-cle", "RgltFam", "--description", description,
               "--ce", "Ce1,5", "--msg-non-trouve", "9001", "--output", sortie]
        r = subprocess.run(cmd, capture_output=True, cwd=SCRIPTS)
        out = r.stdout.decode("utf-8", "replace")
        try:
            js = json.loads(out[out.index("{"):]) if "{" in out else None
        except Exception:
            js = None
        return r.returncode, js, r.stderr.decode("utf-8", "replace")

    def detourner(mode, sortie):
        """Lance le generateur avec une ecriture qui ment. Rend (code, json, stderr)."""
        pilote = os.path.join(tmp, "detournement_%s.py" % mode)
        io.open(pilote, "w", encoding="utf-8", newline="").write(DETOURNEMENT)
        r = subprocess.run([sys.executable, pilote, SCRIPTS, sortie, mode],
                           capture_output=True, cwd=tmp)
        out = r.stdout.decode("utf-8", "replace")
        try:
            js = json.loads(out[out.index("{"):]) if "{" in out else None
        except Exception:
            js = None
        return r.returncode, js, r.stderr.decode("utf-8", "replace")

    def ecart(js, motif):
        """Vrai si UN des ecarts du rapport porte le motif (regex, sans casse)."""
        return js is not None and any(re.search(motif, e, re.I)
                                      for e in (js.get("ecarts") or []))

    try:
        # --- 1. le chemin nominal : le rapport porte le VERDICT d'une relecture ------
        f1 = os.path.join(tmp, "g_rttmchkrtlfamrglt.dhsp")
        code, js, err = lancer(f1)
        check("1. generation nominale : exit 0", code == 0, err[:200])
        check("1b. le rapport porte le verdict deduit de la relecture",
              js is not None and js.get("conforme") is True and js.get("ecarts") == [],
              str(js)[:200])
        check("1c. `bytes` est la taille du FICHIER sur disque",
              js is not None and os.path.isfile(f1)
              and js.get("bytes") == os.path.getsize(f1),
              "rapport=%s disque=%s" % (
                  js.get("bytes") if js else None,
                  os.path.getsize(f1) if os.path.isfile(f1) else "absent"))

        # --- 2. le champ `encoding` DIT ce qu'il a lu, il ne recite pas l'intention --
        # Sans accent, le fichier produit est purement ASCII. Un litteral "iso-8859-1"
        # repond la meme chose dans les deux cas ; une mesure, non.
        f2 = os.path.join(tmp, "g_ascii.dhsp")
        code2, js2, err2 = lancer(f2, description="Famille de reglement")
        f2b = os.path.join(tmp, "g_accentue.dhsp")
        code2b, js2b, err2b = lancer(f2b, description="Famille de règlement")
        check("2. description sans accent -> encodage mesure `us-ascii`",
              js2 is not None and js2.get("encoding") == "us-ascii", str(js2)[:200])
        check("2b. description accentuee -> encodage mesure `iso-8859-1`, et conforme",
              js2b is not None and js2b.get("encoding") == "iso-8859-1"
              and js2b.get("conforme") is True, str(js2b)[:200])
        octets2 = io.open(f2, "rb").read() if os.path.isfile(f2) else b""
        octets2b = io.open(f2b, "rb").read() if os.path.isfile(f2b) else b""
        check("2c. temoin : les deux fichiers different bien sur le disque",
              bool(octets2) and octets2 != octets2b
              and max(octets2) < 0x80 and max(octets2b) >= 0x80,
              "sans accent : %d octets / accentue : %d octets" % (len(octets2),
                                                                  len(octets2b)))

        # --- 3. une ecriture en UTF-8 est VUE --------------------------------------
        f3 = os.path.join(tmp, "g_utf8.dhsp")
        code3, js3, err3 = detourner("utf8", f3)
        check("3. un fichier ecrit en UTF-8 est detecte",
              js3 is not None and js3.get("encoding") == "utf-8"
              and js3.get("conforme") is False and ecart(js3, r"UTF-8"),
              str(js3)[:220])
        check("3b. et le code de sortie suit le verdict (exit 2)", code3 == 2,
              "code=%s" % code3)
        check("3c. l'ecart est dit sur stderr, pas seulement dans le JSON",
              "UTF-8" in err3 or "utf-8" in err3, err3[:200])

        # --- 4. une ecriture en LF est VUE ------------------------------------------
        f4 = os.path.join(tmp, "g_lf.dhsp")
        code4, js4, err4 = detourner("lf", f4)
        check("4. des fins de ligne LF sont detectees",
              js4 is not None and js4.get("line_endings") == "LF"
              and js4.get("conforme") is False and ecart(js4, r"pas toutes CRLF"),
              str(js4)[:220])
        check("4b. et le code de sortie suit le verdict (exit 2)", code4 == 2,
              "code=%s" % code4)

        # --- 5. `bytes` ne vient plus du buffer memoire ------------------------------
        # L'ecriture detournee rend l'intention ENTIERE et pose 100 octets.
        f5 = os.path.join(tmp, "g_tronque.dhsp")
        code5, js5, err5 = detourner("tronque", f5)
        check("5. `bytes` vaut la taille du fichier TRONQUE, pas celle du buffer",
              js5 is not None and js5.get("bytes") == 100, str(js5)[:220])
        check("5b. temoin : le buffer entier faisait bien plus de 100 octets",
              os.path.isfile(f5) and os.path.getsize(f5) == 100
              and os.path.isfile(f1) and os.path.getsize(f1) > 1000,
              "f1=%s" % (os.path.getsize(f1) if os.path.isfile(f1) else "absent"))
        check("5c. et la relecture DIT que le fichier n'est pas celui qui devait etre ecrit",
              js5 is not None and js5.get("conforme") is False
              and ecart(js5, r"pas celui qui devait"), str(js5)[:260])

        # --- 6. un fichier annonce ecrit mais ABSENT est vu --------------------------
        f6 = os.path.join(tmp, "g_absent.dhsp")
        code6, js6, err6 = detourner("absent", f6)
        check("6. un fichier absent apres l'ecriture est detecte",
              js6 is not None and js6.get("conforme") is False
              and js6.get("bytes") is None,
              str(js6)[:220])
        check("6b. et l'ecart nomme l'absence", code6 == 2 and "absent" in err6.lower(),
              "code=%s err=%s" % (code6, err6[:160]))

        # --- 7. une troncature qui tombe sur une FIN DE LIGNE est vue ----------------
        # Le fichier reste bien forme (CRLF partout, CRLF final) : seule la comparaison
        # du disque a l'intention le voit. Sans elle : `conforme: true` sur 1 % du fichier.
        f7 = os.path.join(tmp, "g_tronque_ligne.dhsp")
        code7, js7, err7 = detourner("tronque_ligne", f7)
        check("7. troncature sur une fin de ligne : non conforme, exit 2",
              js7 is not None and js7.get("conforme") is False and code7 == 2
              and ecart(js7, r"pas celui qui devait"),
              "code=%s %s" % (code7, str(js7)[:240]))
        check("7b. temoin : le fichier tronque finit bien par un CRLF",
              os.path.isfile(f7) and io.open(f7, "rb").read().endswith(b"\r\n"))

        # --- 8. l'absence de CRLF final (Erreur 135) a son propre ecart -------------
        f8 = os.path.join(tmp, "g_sans_crlf_final.dhsp")
        code8, js8, err8 = detourner("sans_crlf_final", f8)
        check("8. un fichier sans CRLF final porte l'ecart de l'Erreur 135",
              ecart(js8, r"Erreur 135") and code8 == 2, str(js8)[:240])
        check("8b. temoin : le fichier detourne ne finit vraiment pas par un CRLF",
              os.path.isfile(f8) and not io.open(f8, "rb").read().endswith(b"\r\n"))

        # --- 9. un CR isole compte comme une fin de ligne non CRLF -------------------
        f9 = os.path.join(tmp, "g_cr_seul.dhsp")
        code9, js9, err9 = detourner("cr_seul", f9)
        check("9. un CR isole est mesure (MIXTE, 1 CR seul) et porte son ecart",
              js9 is not None and js9.get("line_endings") == "MIXTE"
              and ecart(js9, r"\b1 CR seuls?\b"), str(js9)[:240])

        # --- 10. un BOM UTF-8 en tete est vu -----------------------------------------
        f10 = os.path.join(tmp, "g_bom.dhsp")
        code10, js10, err10 = detourner("bom", f10)
        check("10. un BOM en tete du fichier relu porte son ecart",
              ecart(js10, r"\bBOM\b") and code10 == 2, str(js10)[:240])

        # --- 11. un mojibake MELE a du vrai Latin-1 est vu ---------------------------
        # Le fichier entier ne se decode pas en UTF-8 (le `e` accentue de la description
        # est un octet Latin-1 seul) : une relecture qui ne teste que « tout le fichier
        # est-il de l'UTF-8 ? » le declare iso-8859-1 et conforme.
        f11 = os.path.join(tmp, "g_mojibake.dhsp")
        code11, js11, err11 = detourner("mojibake", f11)
        check("11. une sequence UTF-8 residuelle melee a du Latin-1 porte son ecart",
              js11 is not None and js11.get("encoding") == "iso-8859-1"
              and ecart(js11, r"residuelle"), str(js11)[:240])

        # --- 12. une description longue : des lignes que XWin refuse d'OUVRIR -------
        # Chemin nominal, rien de falsifie. Mesure : au-dela de 189 caracteres de
        # description (entite d'exemple), une ligne du fichier depasse 251 caracteres.
        f12 = os.path.join(tmp, "g_longue.dhsp")
        code12, js12, err12 = lancer(f12, description=("abcdefghij" * 40)[:210])
        check("12. description de 210 caracteres : non conforme (ligne > 251), exit 2",
              js12 is not None and js12.get("conforme") is False and code12 == 2
              and ecart(js12, r"> ?251"), "code=%s %s" % (code12, str(js12)[:240]))
        r12 = subprocess.run([sys.executable, VERIFICATEUR, "--path", f12],
                             capture_output=True)
        try:
            v12 = json.loads(r12.stdout.decode("utf-8", "replace"))
        except Exception:
            v12 = None
        check("12b. temoin : le verificateur du plugin refuse le meme fichier",
              v12 is not None and v12.get("valid") is False, str(v12)[:200])
        f12c = os.path.join(tmp, "g_borne189.dhsp")
        code12c, js12c, _ = lancer(f12c, description=("abcdefghij" * 40)[:189])
        f12d = os.path.join(tmp, "g_borne190.dhsp")
        code12d, js12d, _ = lancer(f12d, description=("abcdefghij" * 40)[:190])
        check("12c. la borne mesuree tient : 189 caracteres conforme, 190 non",
              js12c is not None and js12c.get("conforme") is True and code12c == 0
              and js12d is not None and js12d.get("conforme") is False,
              "189 -> %s / 190 -> %s" % (js12c and js12c.get("conforme"),
                                         js12d and js12d.get("conforme")))

        # --- 12e. une alteration de MEME TAILLE : la fidelite est octet pour octet --
        # Une relecture qui ne compare que des tailles declare ce fichier conforme.
        f12e = os.path.join(tmp, "g_meme_taille.dhsp")
        code12e, js12e, err12e = detourner("meme_taille", f12e)
        check("12e. un octet change sans changer la taille : non conforme, exit 2",
              js12e is not None and js12e.get("conforme") is False and code12e == 2
              and ecart(js12e, r"pas celui qui devait"),
              "code=%s %s" % (code12e, str(js12e)[:240]))
        check("12f. temoin : le fichier altere a bien la MEME taille que l'intention",
              os.path.isfile(f12e) and os.path.isfile(f1)
              and os.path.getsize(f12e) == os.path.getsize(f1)
              and js12e is not None and js12e.get("bytes") == os.path.getsize(f12e)
              and js12e.get("line_endings") == "CRLF",
              "%s vs %s -- %s" % (os.path.isfile(f12e) and os.path.getsize(f12e),
                                  os.path.isfile(f1) and os.path.getsize(f1),
                                  str(js12e)[:200]))
        check("12g. et les ecarts sont DITS sur stderr, pas seulement dans le JSON",
              "n'est pas conforme a la relecture" in err12e
              and "pas celui qui devait" in err12e, err12e[:240])

        # --- 13. la meme relecture dans les trois generateurs ------------------------
        partagees = ("relire_fichier_ecrit", "detect_encoding", "find_utf8_residue",
                     "normalize_to_crlf", "write_iso8859", "MAX_LIGNE")
        ref = fonctions(GENERATEUR, partagees)
        check("13. generate_mchk porte les fonctions partagees",
              set(ref) == set(partagees), "trouvees : %s" % sorted(ref))
        for jumeau in JUMEAUX:
            autre = fonctions(jumeau, partagees)
            divergent = sorted(n for n in partagees if autre.get(n) != ref.get(n))
            check("13b. %s porte la MEME relecture que generate_mchk"
                  % os.path.basename(jumeau), not divergent,
                  "absentes ou divergentes : %s" % divergent)

        # --- 14. et sa detection d'encodage est celle du verificateur du plugin ------
        canon = fonctions(VERIFICATEUR, ("detect_encoding", "find_utf8_residue"))
        divergent = sorted(n for n in ("detect_encoding", "find_utf8_residue")
                           if canon.get(n) is None or canon.get(n) != ref.get(n))
        check("14. detect_encoding / find_utf8_residue = ceux de verify_encoding.py",
              not divergent, "divergentes : %s" % divergent)

        # --- 15. le contrat de sortie est ecrit la ou le partenaire le lit ----------
        page = io.open(SKILL_MD, encoding="utf-8").read()
        ligne = [l for l in page.splitlines()
                 if l.startswith("| `scripts/generate_mchk.py`")]
        # Ancrage sur les PROPOSITIONS entieres : « `conforme: false` ... exit 2 » et
        # « mesures sur le fichier » pris isolement restent vrais dans une phrase qui les
        # NIE (« ne sont jamais rendus », « ne sont pas mesures sur le fichier »).
        check("15. SKILL.md : la ligne de generate_mchk PROMET la relecture et son exit 2",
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
