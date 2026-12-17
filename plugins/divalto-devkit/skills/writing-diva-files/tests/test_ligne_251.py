#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""La regle des 251 caracteres : comptage brut, tabulation = 1.

Le partenaire de #633 mesurait ses lignes avec `expandtabs(4)` : sur une ligne riche en
tabulations, cela surestime largement, et fait corriger des lignes qui n'ont rien. Les
implementations du devkit comptaient deja en brut -- mais **aucune page ne le disait**,
donc rien ne permettait au partenaire de s'en apercevoir.

Le cas 2 est le coeur : un fixture dont la longueur BRUTE est sous la limite et dont le
rendu `expandtabs(4)` la depasse. Il echouerait si l'outil comptait le rendu. Le cas 3
est son **temoin** : il verifie que le fixture a bien cette propriete -- sans quoi le
cas 2 passerait pour de mauvaises raisons.

Lancer :
    py writing-diva-files/tests/test_ligne_251.py
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
VERIF = os.path.join(SKILL, "scripts", "verify_encoding.py")
ECRIS = os.path.join(SKILL, "scripts", "write_file.py")
PAGE = os.path.join(SKILL, "reference", "encoding-rules.md")


def verifier(path):
    r = subprocess.run([sys.executable, VERIF, "--path", path], capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    try:
        return json.loads(out[out.index("{"):]), r.returncode
    except Exception:
        return None, r.returncode


def ecrire(path, contenu, *options):
    """Appelle write_file.py et rend (exit, stderr)."""
    r = subprocess.run([sys.executable, ECRIS, "--path", path,
                        "--content", contenu] + list(options), capture_output=True)
    return r.returncode, r.stderr.decode("utf-8", "replace")


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    tmp = tempfile.mkdtemp(prefix="ligne251_")
    echecs = []

    def check(titre, cond, detail=""):
        if cond:
            print("  OK    %s" % titre)
        else:
            print("  ECHEC %s  %s" % (titre, detail))
            echecs.append(titre)

    try:
        # --- 1. une ligne franchement trop longue est signalee -------------------------
        p1 = os.path.join(tmp, "long.dhsp")
        io.open(p1, "w", encoding="iso-8859-1", newline="").write("a" * 260 + "\r\n")
        js, code = verifier(p1)
        pb = json.dumps(js or {}, ensure_ascii=False)
        check("1. une ligne de 260 caracteres est signalee",
              js is not None and js.get("valid") is False and "251" in pb, pb[:150])

        # --- 2. tabulations : le comptage est BRUT -------------------------------------
        # 60 tabulations + 190 lettres = 250 caracteres bruts (sous la limite),
        # mais 60*4 + 190 = 430 en rendu `expandtabs(4)`.
        ligne = "\t" * 60 + "a" * 190
        p2 = os.path.join(tmp, "tabs.dhsp")
        io.open(p2, "w", encoding="iso-8859-1", newline="").write(ligne + "\r\n")
        js, code = verifier(p2)
        # On regarde les CONSTATS, pas la sortie brute : le chemin temporaire contient
        # lui-meme le nombre 251, et un filtre sur la chaine se declencherait dessus.
        issues = json.dumps((js or {}).get("issues") or [], ensure_ascii=False)
        check("2. 250 caracteres bruts avec tabulations : PAS signalee",
              js is not None and js.get("valid") is True and "251" not in issues,
              issues[:200])

        # --- 3. TEMOIN : le fixture a bien la propriete qui fait sa raison d'etre -------
        check("3. temoin : le fixture est sous la limite en brut et au-dessus en rendu",
              len(ligne) == 250 and len(ligne.expandtabs(4)) > 251,
              "brut=%d rendu=%d" % (len(ligne), len(ligne.expandtabs(4))))

        # --- 3c. la TROISIEME implementation compte aussi en brut ----------------------
        # La page nomme trois implementations ; deux seulement etaient confrontees.
        import importlib.util as _ilu
        _sp = _ilu.spec_from_file_location(
            "patch_file", os.path.join(SKILL, "scripts", "patch_file.py"))
        _pf = _ilu.module_from_spec(_sp)
        _sp.loader.exec_module(_pf)
        check("3c. patch_file.py compte en brut lui aussi",
              _pf.MAX_LINE == 251 and len(ligne) <= _pf.MAX_LINE,
              "MAX_LINE=%s, fixture=%d brut" % (_pf.MAX_LINE, len(ligne)))

        # --- 4. la page enonce le comptage ----------------------------------------------
        page = io.open(PAGE, encoding="utf-8").read()
        check("4. la page porte la section unique", "## La ligne source DIVA" in page)
        check("4b. elle dit tabulation = 1", "tabulation = 1" in page.lower()
              or "Une tabulation = 1 caractere" in page)
        check("4c. elle interdit expandtabs", "expandtabs" in page)

        # --- 5. la page dit que la limite est celle de l'EDITEUR ------------------------
        check("5. elle attribue la limite a l'editeur, pas au compilateur",
              "limite est celle de l'EDITEUR" in page)
        check("5b. et elle donne la mesure qui le prouve", "347 caracteres" in page)

        # --- 6. le caractere de continuation est nomme, et le `_` ecarte ----------------
        check("6. la page nomme `\\` comme caractere de continuation",
              "Le caractere de continuation : `\\`" in page)
        # La 3e alternative de la version precedente (`"dans un \`If\`"`) matchait
        # l'enonce ET son contraire : nier la phrase de la page laissait le cas vert.
        # On exige la forme affirmative, et on refuse explicitement la negation.
        # Les deux moities etaient cherchees SEPAREMENT dans toute la page : on pouvait
        # nier l'enonce a un endroit et le reaffirmer ailleurs. On exige la phrase
        # CONTIGUE (espaces normalises), et on refuse la FAMILLE des negations plutot que
        # deux orthographes.
        import re as _re
        plat = _re.sub(r"\s+", " ", page)
        nie = _re.search(r"ne fonctionne (donc )?\*{0,2}(pas|PAS)", plat)
        check("6b. et dit qu'il fonctionne dans un If",
              "fonctionne donc **aussi dans un `If`**" in plat and not nie,
              "negation trouvee : %r" % (nie.group(0) if nie else None))
        check("6c. elle ecarte `_` explicitement",
              "`_` n'est pas un caractere de continuation" in page
              or "`_` n'est pas un caractere" in page)

        # --- 6d. Erreur 37 n'est pas propre au `_` (#650) -------------------------------
        # Un partenaire coupait son `If` par un vrai `\` et obtenait Erreur 37 ; la page disait que
        # « les remontees » d'Erreur 37 employaient `_` : il ne pouvait pas etre dans ce cas, et rien
        # ne lui disait ou chercher. Une seule remontee employait `_` ; une autre (#829) l'a eue par `(*)`.
        plat2 = _re.sub(r"\s+", " ", _re.sub(r"\n[ \t]*>", "\n", page))
        check("6d. la page cite la documentation et les contextes attestes au standard",
              "Presentation du source" in plat2 and "Contextes attestes au standard : condition" in plat2)
        # Les messages d'Erreur 37 rapportes par des partenaires (`_`, `(*)`) n'ont pas ete
        # reproduits : ils ne s'ecrivent plus (rien de non confirme). La consigne reste.
        check("6e. sur un If coupe par un vrai `\\`, chercher dans la condition ; rien de non reproduit",
              "chercher la cause dans le contenu de la condition" in plat2
              and not _re.search(r"Erreur 37|#829|#650|remontee", plat2))

        # --- 7. la doctrine d'imputation est ecrite --------------------------------------
        check("7. la page enonce qu'on ne signale que ce qu'on a introduit",
              "On ne signale que ce qu'on a introduit" in page)
        check("7b. et elle distingue le cas de verify_encoding",
              "verify_encoding.py" in page and "diagnostic" in page)

        # --- 8 a 8d. le script qui CREE le fichier -------------------------------------
        # Les cas 1 a 7 regardent verify_encoding, qui DIAGNOSTIQUE un fichier
        # existant, et la page. Aucun ne regardait write_file, qui l'ECRIT : il
        # acceptait 308 caracteres, exit 0, sans un mot -- donc il produisait un
        # source que XWin refuse d'ouvrir. C'est la moitie ecrivain de la regle.
        long8 = os.path.join(tmp, "w_long.dhsp")
        code, err = ecrire(long8, "x = [ " + "A" * 300 + " ]\n")
        check("8. write_file REFUSE une ligne de 306 caracteres",
              code == 1 and not os.path.exists(long8), "exit=%d" % code)
        check("8b. et il nomme la ligne fautive et le caractere qui repare",
              "251" in err and "ligne(s) 1" in err and chr(92) in err, err[:90])

        # La borne EXACTE : 251 passe, 252 non. Un refus a >= 251 casserait des
        # fichiers legitimes, et c'est le genre d'erreur qu'un cas a 300 ne voit pas.
        for n, attendu in ((251, 0), (252, 1)):
            p = os.path.join(tmp, "b%d.dhsp" % n)
            code, _ = ecrire(p, "A" * n + "\n")
            check("8c. une ligne de %d caracteres -> exit %d" % (n, attendu),
                  code == attendu, "exit=%d" % code)

        # Le refus doit tomber AVANT le backup : sinon on detruit le filet de
        # securite pour un fichier qu'on n'ecrira pas. La reecriture donne l'empreinte
        # de sa lecture : c'est la ligne trop longue qui doit faire refuser, rien d'autre.
        deja = os.path.join(tmp, "deja.dhsp")
        io.open(deja, "w", encoding="iso-8859-1", newline="").write(
            "ORIGINAL" + chr(13) + chr(10))
        import hashlib as _hl
        code, err = ecrire(deja, "y = [ " + "A" * 300 + " ]\n", "--expect-sha256",
                           _hl.sha256(("ORIGINAL" + chr(13) + chr(10)).encode()).hexdigest())
        intact = io.open(deja, encoding="iso-8859-1", newline="").read()
        check("8d. le refus precede le backup : fichier intact, pas de sauvegarde",
              code == 1 and "depassent 251 caracteres" in err
              and intact == "ORIGINAL" + chr(13) + chr(10)
              and not os.path.exists(deja + ".devkit.bak"), "exit=%d %s" % (code, err[:120]))

        # Meme comptage brut que le cas 2, mais cote ECRIVAIN : une ligne sous la
        # limite en brut et au-dessus en rendu doit passer. Si write_file comptait
        # le rendu, il refuserait d'ecrire du code parfaitement legal.
        tabs = os.path.join(tmp, "w_tabs.dhsp")
        ligne = "x = [ " + chr(9) * 60 + "A" * 180 + " ]"
        code, _ = ecrire(tabs, ligne + "\n")
        check("8e. tabulation = 1 a l'ecriture aussi (brut %d, rendu %d)"
              % (len(ligne), len(ligne.expandtabs(4))),
              len(ligne) <= 251 < len(ligne.expandtabs(4)) and code == 0
              and os.path.exists(tabs), "exit=%d" % code)

        # --- 9. La limite ne vaut pas pour un .dhpt -------------------------------------
        # Le standard livre une ligne filtres= de 282 caracteres dans un .dhpt qui
        # fonctionne : les quatre scripts du skill la declaraient invalide ou la refusaient.
        filtres = 'filtres="' + "??pp*;" * 44 + 'fin.dhs*"'
        projet = ("[general]\r\n" + filtres + "\r\n[fin]\r\n").encode("iso-8859-1")
        p9 = os.path.join(tmp, "p9_projet.dhpt")
        with open(p9, "wb") as f:
            f.write(projet)
        js, code = verifier(p9)
        check("9. verify_encoding : un .dhpt avec une ligne de %d caracteres est valide" % len(filtres),
              len(filtres) > 251 and code == 0 and js is not None and js.get("valid") is True,
              "exit=%d %s" % (code, js))
        neuf = os.path.join(tmp, "p9_neuf.dhpt")
        code, err = ecrire(neuf, "[general]\n" + filtres + "\n[fin]\n")
        check("9b. write_file ecrit ce .dhpt (exit 0), le fichier relu est celui voulu",
              code == 0 and open(neuf, "rb").read() == projet, "exit=%d %s" % (code, err[:200]))
        r = subprocess.run([sys.executable, os.path.join(SKILL, "scripts", "patch_file.py"),
                            "--path", p9, "--op", "append", "--content", filtres.replace("fin", "autre")],
                           capture_output=True)
        sortie = r.stdout.decode("utf-8", "replace")
        check("9c. patch_file ajoute une seconde ligne longue au .dhpt, verified sans reserve",
              r.returncode == 0 and '"verified": true' in sortie, "exit=%d %s" % (r.returncode, sortie[:200]))
        brouillon = os.path.join(tmp, "p9_lf.dhpt")
        with open(brouillon, "wb") as f:
            f.write(projet.replace(b"\r\n", b"\n"))
        r = subprocess.run([sys.executable, os.path.join(SKILL, "scripts", "convert_file.py"),
                            "--path", brouillon, "--no-backup"], capture_output=True)
        sortie = r.stdout.decode("utf-8", "replace")
        check("9d. convert_file remet les CRLF d'un .dhpt a ligne longue, verified sans reserve",
              r.returncode == 0 and '"verified": true' in sortie and open(brouillon, "rb").read() == projet,
              "exit=%d %s" % (r.returncode, sortie[:200]))
        source = os.path.join(tmp, "p9_source.dhsp")
        with open(source, "wb") as f:
            f.write(projet)
        js, code = verifier(source)
        code2, err2 = ecrire(os.path.join(tmp, "p9_source_neuf.dhsp"), "[general]\n" + filtres + "\n[fin]\n")
        check("9e. garde : la meme ligne dans un source (.dhsp) reste refusee",
              code == 1 and js is not None and js.get("valid") is False and code2 != 0,
              "verify=%d write=%d" % (code, code2))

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
