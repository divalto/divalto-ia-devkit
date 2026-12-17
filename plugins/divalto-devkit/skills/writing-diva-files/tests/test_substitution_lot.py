#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Changer un texte, et plusieurs modifications en une ecriture : `--op substitute`, `--batch`.

`patch_file.py` ne savait modifier que des lignes entieres, une operation par appel. Des qu'il
fallait changer un mot dans une ligne, ou faire plusieurs modifications, le partenaire sortait
du skill -- script maison, `sed` -- et c'est la que les CRLF se perdaient (#743, #985). La
seule operation « multiple », `replace --anchor --expect N`, remplacait N lignes DIFFERENTES
par la meme, avec un succes verifie (#912).

Les cas 1 a 7 rejouent chacun une issue. Les cas D1 a D5 gardent les choix de conception :
l'outil plutot qu'un modele de script, le numero de ligne admis dans un lot, l'extraction du
texte exact, la substitution admise dans le code propre d'un masque, la documentation sur
`sed`. Les cas E1 a E5 gardent d'autres defauts : ce qu'une ecriture
introduirait est controle avant la sauvegarde et des l'apercu, une ancre regex invalide, une
cible en lecture seule ou cachee.

Lancer :
    py writing-diva-files/tests/test_substitution_lot.py
"""
import ctypes
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SCRIPTS = os.path.join(SKILL, "scripts")
PATCH = os.path.join(SCRIPTS, "patch_file.py")
EXTRACT = os.path.join(SCRIPTS, "extract_lines.py")
WRITE = os.path.join(SCRIPTS, "write_file.py")
SUFFIXE = ".devkit.bak"
E = chr(0xE9)              # e accent aigu
FFFD = chr(0xFFFD)         # ce que l'outil de lecture affiche a la place d'un accent ISO-8859-1


def lancer(script, args):
    r = subprocess.run([sys.executable, "-B", script] + args, capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    err = r.stderr.decode("utf-8", "replace")
    js = None
    for blob in (out, err):
        try:
            js = json.loads(blob)
            break
        except Exception:
            continue
    return r.returncode, js, out + err


def iso(*lignes):
    """Octets d'un source DIVA : ISO-8859-1 + CRLF, CRLF final."""
    return ("\r\n".join(lignes) + "\r\n").encode("iso-8859-1")


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    tmp = tempfile.mkdtemp(prefix="substitution_lot_")
    echecs = []

    def check(titre, cond, detail=""):
        print(("  OK    %s" % titre) if cond else ("  ECHEC %s  %s" % (titre, detail)))
        if not cond:
            echecs.append(titre)

    def poser(nom, octets):
        p = os.path.join(tmp, nom)
        with open(p, "wb") as f:
            f.write(octets)
        return p

    def lire(p):
        return open(p, "rb").read() if os.path.isfile(p) else None

    def texte(nom, contenu):
        return poser(nom, contenu.encode("utf-8"))

    def lot(nom, entrees):
        return texte(nom, json.dumps(entrees, ensure_ascii=False))

    def page(*chemin):
        p = os.path.join(SKILL, *chemin)
        return open(p, encoding="utf-8").read() if os.path.isfile(p) else ""

    def erreur(js):
        return str((js or {}).get("error", ""))

    try:
        # --- 1. #560 : remplacer un bloc repere par son texte, sans sortir du skill ----------
        avant = iso("Procedure Valider", "  Begin", "  ; contr" + chr(0xF4) + "le de saisie",
                    "  If nb > 0", "    Ajouter(liste, \"" + E + "l" + E + "ment\")",
                    "    Ajouter(liste, \"" + E + "l" + E + "ment\")", "  EndIf", "  End")
        x = poser("bloc.dhsp", avant)
        ancien = texte("ancien.txt", "    Ajouter(liste, \"" + E + "l" + E + "ment\")\n"
                                     "    Ajouter(liste, \"" + E + "l" + E + "ment\")\n")
        nouveau = texte("nouveau.txt", "    ; un seul ajout\n"
                                       "    Ajouter(liste, \"" + E + "l" + E + "ment\")\n")
        code, js, txt = lancer(PATCH, ["--path", x, "--op", "substitute", "--find-file", ancien,
                                       "--content-file", nouveau])
        attendu = iso("Procedure Valider", "  Begin", "  ; contr" + chr(0xF4) + "le de saisie",
                      "  If nb > 0", "    ; un seul ajout",
                      "    Ajouter(liste, \"" + E + "l" + E + "ment\")", "  EndIf", "  End")
        check("1. [#560] bloc de deux lignes remplace par son texte : accents et CRLF intacts",
              code == 0 and lire(x) == attendu, "code=%s %s" % (code, txt[:200]))
        double = avant + iso("Procedure Autre", "    Ajouter(liste, \"" + E + "l" + E + "ment\")",
                             "    Ajouter(liste, \"" + E + "l" + E + "ment\")")
        y = poser("bloc2.dhsp", double)
        bout = texte("bout.txt", "    Ajouter(liste, \"" + E + "l" + E + "ment\")\n")
        code, js, txt = lancer(PATCH, ["--path", y, "--op", "substitute", "--find-file", bout,
                                       "--content", "    ; x"])
        occ = (js or {}).get("occurrences") or []
        check("1b. texte trouve 4 fois, attendu 1 : refus, rien ecrit, occurrences listees",
              code == 1 and lire(y) == double and [o.get("line") for o in occ] == [5, 6, 10, 11],
              "code=%s occ=%s" % (code, occ))

        # --- 2. #912 : 12 points d'ecriture differents ------------------------------------
        ecritures = iso("  Ecrire(f, 'ISO', a)", "  Ecrire(f, 'ISO', b)", "  enc = 'ISO'",
                        "  Ecrire(f, 'ISO', c)")
        w = poser("ecritures.dhsp", ecritures)
        code, js, txt = lancer(PATCH, ["--path", w, "--op", "replace", "--anchor", "'ISO'",
                                       "--expect", "4", "--content", "  Ecrire(f, 'UTF8', a)"])
        check("2. [#912] replace par ancre sur 4 lignes DIFFERENTES : refus, rien ecrit",
              code == 1 and lire(w) == ecritures and "substitute" in erreur(js),
              "code=%s %s" % (code, txt[:200]))
        wb = poser("ecritures_b.dhsp", ecritures)      # chaque cas a son fichier : pas de cascade
        code, js, txt = lancer(PATCH, ["--path", wb, "--op", "substitute", "--find", "'ISO'",
                                       "--content", "'UTF8'", "--expect", "4"])
        check("2b. substitute change le texte dans chaque ligne, le reste de la ligne intact",
              code == 0 and lire(wb) == iso("  Ecrire(f, 'UTF8', a)", "  Ecrire(f, 'UTF8', b)",
                                            "  enc = 'UTF8'", "  Ecrire(f, 'UTF8', c)")
              and len((js or {}).get("occurrences") or []) == 4, "code=%s %s" % (code, txt[:200]))
        jumelles = iso("  Fin", "  EndIf", "  EndIf")
        j = poser("jumelles.dhsp", jumelles)
        code, js, txt = lancer(PATCH, ["--path", j, "--op", "replace", "--anchor", "EndIf",
                                       "--expect", "2", "--content", "  EndIf ; fin"])
        check("2c. garde : replace par ancre sur des lignes IDENTIQUES reste admis",
              code == 0 and lire(j) == iso("  Fin", "  EndIf ; fin", "  EndIf ; fin"),
              "code=%s %s" % (code, txt[:200]))
        w2 = poser("ecritures2.dhsp", ecritures)
        code, js, txt = lancer(PATCH, ["--path", w2, "--batch", lot("w2.json", [
            {"op": "replace", "anchor": "'ISO'", "expect": 4, "content": "  Ecrire(f, 'UTF8', a)"}])])
        check("2d. dans un lot aussi : replace par ancre sur des lignes differentes refuse",
              code == 1 and lire(w2) == ecritures, "code=%s %s" % (code, txt[:200]))

        # --- 3. #964 : une serie de patchs par numero -> un lot ---------------------------
        dix = ["L%d" % k for k in range(1, 11)]
        s = poser("serie.dhsp", iso(*dix))
        entrees = [{"op": "insert", "line": n, "expect_content": "L%d" % n, "content": "; apres %d" % n}
                   for n in (2, 4, 6, 8)]
        code, js, txt = lancer(PATCH, ["--path", s, "--batch", lot("serie.json", entrees)])
        attendu = []
        for k in range(1, 11):
            attendu.append("L%d" % k)
            if k in (2, 4, 6, 8):
                attendu.append("; apres %d" % k)
        check("3. [#964] quatre insertions par numero, ordre croissant, en un lot : chacune a sa place",
              code == 0 and lire(s) == iso(*attendu), "code=%s %s" % (code, txt[:200]))
        s2 = poser("serie2.dhsp", iso(*dix))
        poser("serie2.dhsp" + SUFFIXE, b"SAUVEGARDE PRECEDENTE\r\n")
        entrees[3]["expect_content"] = "PERIME"
        code, js, txt = lancer(PATCH, ["--path", s2, "--batch", lot("serie2.json", entrees)])
        check("3b. la quatrieme entree est fausse : rien ecrit, sauvegarde intacte, erreur nommee",
              code == 1 and lire(s2) == iso(*dix)
              and lire(s2 + SUFFIXE) == b"SAUVEGARDE PRECEDENTE\r\n"
              and any("entree 4" in e for e in ((js or {}).get("erreurs") or [])),
              "code=%s %s" % (code, txt[:200]))
        skill_md = page("SKILL.md")
        check("3c. la page conseille --content-file sous Bash comme sous PowerShell, plus `echo | --stdin`",
              "Sous Bash comme sous PowerShell" in skill_md and "echo \"contenu\" |" not in skill_md)

        # --- 4. #985 : des substitutions de sous-chaine, sans sed --------------------------
        r = poser("renomme.dhsp", iso("; M6se a jour du tarif", "  Appel(M6seTarif)",
                                      "  ; M6se a jour"))
        code, js, txt = lancer(PATCH, ["--path", r, "--op", "substitute", "--regex",
                                       "--find", r"\bM6se\b", "--content", "Mise", "--expect", "2"])
        check("4. [#985] regex sur un mot entier : deux commentaires corriges, l'identifiant intact",
              code == 0 and lire(r) == iso("; Mise a jour du tarif", "  Appel(M6seTarif)",
                                           "  ; Mise a jour"), "code=%s %s" % (code, txt[:200]))
        rb = poser("renomme_b.dhsp", iso("  Appel(X)"))
        code, js, txt = lancer(PATCH, ["--path", rb, "--op", "substitute", "--regex", "--find",
                                       "Appel", "--content", "C:" + chr(92) + "temp"])
        check("4b. un antislash que la regex interpreterait en silence est refuse, rien ecrit",
              code == 2 and lire(rb) == iso("  Appel(X)") and "antislash" in erreur(js),
              "code=%s %s" % (code, txt[:200]))
        octaux = []
        for esc in ("0", "015", "012", "111"):
            ro = poser("octal_%s.dhsp" % esc, iso("foo bar"))
            code, js, txt = lancer(PATCH, ["--path", ro, "--op", "substitute", "--regex", "--find",
                                           "foo", "--content", "X" + chr(92) + esc + "Y"])
            octaux.append((esc, code, lire(ro) == iso("foo bar"), "antislash" in erreur(js)))
        check("4d. un octal (\\0, \\015, \\012, \\111) n'est pas un groupe : refus qui le dit, rien ecrit (il ecrivait un NUL, un CR isole, une ligne coupee, un I)",
              all(c == 2 and intact and dit for (_e, c, intact, dit) in octaux), str(octaux))
        sures = page("reference", "safe-methods.md")
        check("4c. la table des pieges nomme `sed` et dit qu'il passe le fichier en LF",
              any(l.startswith("| **`sed`**") and "LF" in l for l in sures.splitlines()))

        # --- 5. #1029 : les accents affiches en U+FFFD -------------------------------------
        acc = iso("debut", "  MessageBox(\"Op" + E + "ration termin" + E + "e\")", "fin")
        a = poser("accents.dhsp", acc)
        code, js, txt = lancer(PATCH, ["--path", a, "--op", "replace", "--line", "2",
                                       "--expect-content",
                                       "  MessageBox(\"Op" + FFFD + "ration termin" + FFFD + "e\")",
                                       "--content", "  MessageBox(\"fini\")"])
        check("5. [#1029] contenu attendu recopie de l'affichage : refus qui nomme U+FFFD, pas des numeros perimes",
              code == 1 and lire(a) == acc and "U+FFFD" in erreur(js) and "extract_lines" in erreur(js)
              and "perime" not in erreur(js), "code=%s %s" % (code, txt[:250]))
        code, js, txt = lancer(PATCH, ["--path", a, "--op", "replace", "--anchor", "MessageBox",
                                       "--content", "  MessageBox(\"Op" + FFFD + "ration\")",
                                       "--dry-run"])
        check("5b. l'apercu d'un contenu porteur de U+FFFD refuse, au lieu d'annoncer un succes",
              code == 1 and "U+FFFD" in erreur(js), "code=%s %s" % (code, txt[:200]))
        code, js, txt = lancer(PATCH, ["--path", a, "--op", "substitute", "--find",
                                       "termin" + FFFD + "e", "--content", "annul" + E + "e"])
        check("5c. texte cherche porteur de U+FFFD : refus qui le nomme",
              code == 1 and lire(a) == acc and "U+FFFD" in erreur(js), "code=%s %s" % (code, txt[:200]))
        code, js, txt = lancer(PATCH, ["--path", a, "--op", "insert", "--anchor",
                                       "Op" + FFFD + "ration", "--content", "; x"])
        check("5d. ancre porteuse de U+FFFD : refus qui le nomme (et non « ancre trouvee 0 fois »)",
              code == 1 and lire(a) == acc and "U+FFFD" in erreur(js), "code=%s %s" % (code, txt[:200]))
        code, js, txt = lancer(PATCH, ["--path", a, "--batch", lot("fffd.json", [
            {"op": "substitute", "find": "termin" + FFFD + "e", "content": "x"}])])
        check("5e. dans un lot aussi",
              code == 1 and lire(a) == acc and "U+FFFD" in " ".join((js or {}).get("erreurs") or []),
              "code=%s %s" % (code, txt[:200]))
        n = os.path.join(tmp, "neuf.dhsp")
        code, js, txt = lancer(WRITE, ["--path", n, "--content", "  MessageBox(\"Op" + FFFD + "ration\")"])
        check("5f. write_file : le refus nomme U+FFFD, pas un « caractere non encodable »",
              code != 0 and "U+FFFD" in txt and not os.path.exists(n), "code=%s %s" % (code, txt[:200]))
        typo = iso("  ; l'article", "  x = 1")
        t5 = poser("typo.dhsp", typo)
        refus = []
        for args in (["--op", "insert", "--anchor", "l" + chr(0x2019) + "article", "--content", "; y"],
                     ["--op", "substitute", "--find", "l" + chr(0x2019) + "article", "--content", "z"],
                     ["--op", "replace", "--line", "1", "--expect-content", "  ; l" + chr(0x2019) + "article",
                      "--content", "z"],
                     ["--batch", lot("typo.json", [{"op": "substitute", "find": "x " + chr(0x2014) + " 1",
                                                    "content": "z"}])]):
            code, js, txt = lancer(PATCH, ["--path", t5] + args)
            refus.append((code, "U+20" in txt and "ISO-8859-1" in txt))
        check("5g. ancre, texte cherche, contenu attendu ou entree de lot hors Latin-1 (guillemet, tiret) : refus qui le nomme, pas « trouve 0 fois »",
              all(c == 1 and nomme for (c, nomme) in refus) and lire(t5) == typo, str(refus))
        t5h = poser("typo_h.dhsp", typo)
        code, js, txt = lancer(PATCH, ["--path", t5h, "--op", "substitute", "--regex", "--find",
                                       "l[" + chr(0x2019) + "']article", "--content", "l'objet"])
        t5i = poser("typo_i.dhsp", typo)
        code2, js2, txt2 = lancer(PATCH, ["--path", t5i, "--batch", lot("typo_i.json", [
            {"op": "substitute", "regex": True, "find": "l[" + chr(0x2019) + "']article", "content": "l'objet"}])])
        check("5h. un motif --regex dont une alternative est hors Latin-1 n'est pas refuse, seul ou en lot : la classe trouve l'apostrophe",
              code == 0 and code2 == 0 and lire(t5h) == lire(t5i) == iso("  ; l'objet", "  x = 1"),
              "codes=%s %s %s" % (code, code2, txt2[:200]))

        # --- 6. #1030 : neuf patchs par plages sur un meme source -> un lot ---------------
        src = ["; entete", "Procedure A", "  x = 1", "  y = 2", "  z = 3", "Procedure B",
               "  Appel(A)", "  Appel(C)", "Main", "  Debut", "  Milieu", "  Fin"]
        m = poser("main.dhsp", iso(*src))
        entrees = [
            {"op": "insert", "line": 1, "expect_content": "; entete", "content": "; bloc insere 1"},
            {"op": "insert", "line": 5, "expect_content": "  z = 3", "content": "  w = 4"},
            {"op": "replace", "line_range": "10:12", "expect_content": "  Debut\n  Milieu\n  Fin",
             "content": "  Nouveau main"},
            {"op": "replace", "line": 3, "expect_content": "  x = 1", "content": ";  x = 1"},
            {"op": "replace", "line": 4, "expect_content": "  y = 2", "content": ";  y = 2"},
            {"op": "replace", "line": 8, "expect_content": "  Appel(C)", "content": ";  Appel(C)"},
        ]
        code, js, txt = lancer(PATCH, ["--path", m, "--batch", lot("main.json", entrees)])
        check("6. [#1030] insertions, bloc remplace et mises en commentaire : une ecriture, chaque modification a sa place",
              code == 0 and lire(m) == iso("; entete", "; bloc insere 1", "Procedure A", ";  x = 1",
                                           ";  y = 2", "  z = 3", "  w = 4", "Procedure B",
                                           "  Appel(A)", ";  Appel(C)", "Main", "  Nouveau main")
              and lire(m + SUFFIXE) == iso(*src), "code=%s %s" % (code, txt[:250]))
        check("6b. la page dit la limite de --expect-content (texte identique sous un numero perime)",
              "1 a 3 %" in sures and "1 à 3 %" in skill_md)

        # --- 7. #743 : sed passe en LF ; une autre page renvoyait aux recettes retirees ----
        crlf = iso("Const C_MAX = 10", "Procedure P", "  Begin", "  x = C_MAX", "  End", "", "; fin")
        c = poser("crlf.dhsp", crlf)
        code, js, txt = lancer(PATCH, ["--path", c, "--op", "substitute", "--find", "C_MAX = 10",
                                       "--content", "C_MAX = 20"])
        b = lire(c) or b""
        check("7. [#743] le geste qui remplace sed garde tout le fichier en CRLF",
              code == 0 and b == crlf.replace(b"C_MAX = 10", b"C_MAX = 20")
              and b.replace(b"\r\n", b"").count(b"\n") == 0, "code=%s %s" % (code, txt[:200]))
        anti = page("..", "managing-diva-projects", "reference", "project-anti-patterns.md")
        check("7b. la page des anti-patterns projet ne renvoie plus aux recettes retirees, mais a patch_file",
              anti != "" and "iconv" not in anti and "methodes Bash" not in anti
              and "patch_file.py" in anti)

        # --- D1. L'outil plutot qu'un modele de script : une condition s'exprime par regex --
        d1 = poser("d1.dhsp", ecritures)
        code, js, txt = lancer(PATCH, ["--path", d1, "--op", "substitute", "--regex",
                                       "--find", r"^(\s*Ecrire\(.*)'ISO'",
                                       "--content", chr(92) + "1'UTF8'", "--expect", "3"])
        check("D1. seulement les lignes d'ecriture : l'affectation garde 'ISO'",
              code == 0 and lire(d1) == iso("  Ecrire(f, 'UTF8', a)", "  Ecrire(f, 'UTF8', b)",
                                            "  enc = 'ISO'", "  Ecrire(f, 'UTF8', c)"),
              "code=%s %s" % (code, txt[:200]))

        # --- D2. Dans un lot, un numero est admis, avec le contenu actuel de la plage -----
        d2 = poser("d2.dhsp", iso("A", "B", "C", "D"))
        code, js, txt = lancer(PATCH, ["--path", d2, "--batch", lot("d2a.json", [
            {"op": "replace", "line": 3, "content": "X"}])])
        check("D2. numero sans expect_content : refus, rien ecrit",
              code == 1 and lire(d2) == iso("A", "B", "C", "D")
              and "expect_content" in " ".join((js or {}).get("erreurs") or []),
              "code=%s %s" % (code, txt[:200]))
        code, js, txt = lancer(PATCH, ["--path", d2, "--batch", lot("d2b.json", [
            {"op": "insert", "line": 1, "position": "before", "expect_content": "A", "content": "TETE"},
            {"op": "replace", "line": 3, "expect_content": "C", "content": "X"}])])
        check("D2b. les numeros visent le fichier LU : l'insertion en tete ne decale pas la ligne 3",
              code == 0 and lire(d2) == iso("TETE", "A", "B", "X", "D"), "code=%s %s" % (code, txt[:200]))
        d2c = poser("d2c.dhsp", iso("A", "B", "C"))
        code, js, txt = lancer(PATCH, ["--path", d2c, "--batch", lot("d2c.json", [
            {"op": "replace", "line": 2, "expect_content": "B", "content": "X"},
            {"op": "substitute", "find": "B", "content": "Y"}])])
        check("D2c. deux entrees sur une meme ligne : refus, rien ecrit",
              code == 1 and lire(d2c) == iso("A", "B", "C"), "code=%s %s" % (code, txt[:200]))
        d2d = poser("d2d.dhsp", iso("A", "B", "C"))
        code, js, txt = lancer(PATCH, ["--path", d2d, "--batch", lot("d2d.json", [
            {"op": "insert", "anchor": "A", "position": "after", "content": "X"},
            {"op": "insert", "anchor": "B", "position": "before", "content": "Y"}])])
        check("D2d. deux insertions au meme endroit (l'ordre serait arbitraire) : refus, rien ecrit",
              code == 1 and lire(d2d) == iso("A", "B", "C"), "code=%s %s" % (code, txt[:200]))
        d2e = poser("d2e.dhsp", iso("A", "B", "C"))
        code, js, txt = lancer(PATCH, ["--path", d2e, "--batch", lot("d2e.json", [
            {"op": "replace", "line": 1, "expect_content": "A", "content": "A2"},
            {"op": "substitute", "find": "C", "content": "Z", "expect": 2}])])
        check("D2e. un compte faux dans un lot : refus d'ensemble, l'entree juste n'est pas ecrite non plus",
              code == 1 and lire(d2e) == iso("A", "B", "C")
              and any("entree 2" in e for e in ((js or {}).get("erreurs") or [])),
              "code=%s %s" % (code, txt[:200]))

        # --- D3. Une operation du skill pour lire le texte exact ---------------------------
        d3 = poser("d3_" + E + ".dhsp", acc)       # un nom accentue : la sortie doit rester ASCII
        sortie = os.path.join(tmp, "d3_attendu.txt")
        code, js, txt = lancer(EXTRACT, ["--path", d3, "--line", "2", "--out", sortie])
        extrait = lire(sortie)
        check("D3. extract_lines ecrit la ligne exacte en UTF-8, et sa sortie reste ASCII",
              code == 0 and extrait == ("  MessageBox(\"Op" + E + "ration termin" + E + "e\")\n").encode("utf-8")
              and txt.isascii() and (js or {}).get("accented_lines") == [2],
              "code=%s %s" % (code, txt[:200]))
        neuf = texte("d3_nouveau.txt", (extrait or b"").decode("utf-8").replace("termin" + E + "e", "annul" + E + "e"))
        code, js, txt = lancer(PATCH, ["--path", d3, "--op", "substitute", "--find-file", sortie,
                                       "--content-file", neuf])
        check("D3b. l'extrait sert de texte cherche : l'accent change, a l'octet pres",
              code == 0 and lire(d3) == iso("debut", "  MessageBox(\"Op" + E + "ration annul" + E + "e\")", "fin"),
              "code=%s %s" % (code, txt[:200]))
        d3c = poser("d3c.dhsp", acc)
        deja = poser("d3c_deja.txt", b"DEJA LA\n")
        code1, _, _ = lancer(EXTRACT, ["--path", d3c, "--line", "2", "--out", deja])
        code2, _, _ = lancer(EXTRACT, ["--path", d3c, "--line", "2", "--out", os.path.join(tmp, "d3.dhsq")])
        code3, _, _ = lancer(EXTRACT, ["--path", d3c, "--line", "2", "--out", d3c, "--force"])
        check("D3c. extract_lines refuse un --out existant, un fichier DIVA, et le fichier lu",
              code1 == 1 and code2 == 2 and code3 == 2 and lire(deja) == b"DEJA LA\n"
              and not os.path.exists(os.path.join(tmp, "d3.dhsq")) and lire(d3c) == acc,
              "codes=%s %s %s" % (code1, code2, code3))

        # --- D4. Masque .dhsf : substitution admise dans sa zone de code propre seulement --
        # Chaque cas part du masque d'origine : pas de cascade d'un cas a l'autre.
        masque = iso("[entete]", "; M6se a jour", "[diva]", "  ; M6se a jour", "  Appel(X)", "[/diva]",
                     "[diva_base]", "  ; M6se a jour", "[/diva]")
        f = poser("ecran.dhsf", masque)
        code, js, txt = lancer(PATCH, ["--path", f, "--op", "substitute", "--find", "  ; M6se a jour",
                                       "--content", "  ; mise a jour", "--expect", "2"])
        check("D4. une des occurrences est dans [diva_base] : refus qui nomme la zone, rien ecrit",
              code == 1 and lire(f) == masque and "[diva]" in erreur(js), "code=%s %s" % (code, txt[:200]))
        fb = poser("ecran_b.dhsf", masque)
        code, js, txt = lancer(PATCH, ["--path", fb, "--op", "substitute", "--find",
                                       "  ; M6se a jour" + "\n" + "  Appel(X)",
                                       "--content", "  ; mise a jour" + "\n" + "  Appel(X)"])
        check("D4b. dans la zone [diva] : la substitution passe, le reste du masque intact",
              code == 0 and lire(fb) == masque.replace(b"  ; M6se a jour\r\n  Appel(X)",
                                                        b"  ; mise a jour\r\n  Appel(X)"),
              "code=%s %s" % (code, txt[:200]))
        fc = poser("ecran_c.dhsf", masque)
        code, js, txt = lancer(PATCH, ["--path", fc, "--op", "substitute", "--regex", "--find",
                                       "^; M6se a jour", "--content", "; mise a jour"])
        check("D4c. avant [diva] (en-tete du masque) : refus, rien ecrit",
              code == 1 and lire(fc) == masque and "[diva]" in erreur(js), "code=%s %s" % (code, txt[:200]))
        # Regle : toutes les operations dans la zone de code,
        # aucune hors d'elle sans --force-structured.
        fd = poser("ecran_d.dhsf", masque)
        code, js, txt = lancer(PATCH, ["--path", fd, "--op", "replace", "--anchor", "Appel(X)",
                                       "--content", "  Appel(Y)"])
        fd2 = poser("ecran_d2.dhsf", masque)
        code2, js2, txt2 = lancer(PATCH, ["--path", fd2, "--batch", lot("d4.json", [
            {"op": "replace", "anchor": "Appel(X)", "content": "  Appel(Y)"}])])
        fd3 = poser("ecran_d3.dhsf", masque)
        code3, js3, txt3 = lancer(PATCH, ["--path", fd3, "--op", "replace", "--anchor", "[entete]",
                                          "--content", "[autre]"])
        voulu = masque.replace(b"  Appel(X)", b"  Appel(Y)")
        check("D4d. sur un masque, toute operation passe dans sa zone de code, seule ou en lot ; hors "
              "d'elle, refus",
              code == 0 and code2 == 0 and lire(fd) == voulu and lire(fd2) == voulu
              and code3 == 1 and lire(fd3) == masque and "[diva]" in erreur(js3),
              "codes=%s %s %s" % (code, code2, code3))
        fe = poser("ecran_e.dhsf", masque)
        code, js, txt = lancer(PATCH, ["--path", fe, "--op", "replace", "--anchor", "Appel(X)",
                                       "--content", "  Appel(Y)", "--force-structured"])
        check("D4e. garde : --force-structured reste l'override explicite",
              code == 0 and lire(fe) == masque.replace(b"  Appel(X)", b"  Appel(Y)"),
              "code=%s %s" % (code, txt[:200]))
        g = poser("ecran2.dhsf", masque)
        code, js, txt = lancer(PATCH, ["--path", g, "--batch", lot("d4f.json", [
            {"op": "substitute", "find": "  ; M6se a jour", "content": "  ; mise a jour", "expect": 2}])])
        check("D4f. en lot aussi : une substitution qui toucherait [diva_base] est refusee",
              code == 1 and lire(g) == masque, "code=%s %s" % (code, txt[:200]))

        # --- D5. Documentation seule pour sed ----------------------------------------------
        jamais = sures.split("## Ce qu'il ne faut JAMAIS faire")[-1]
        check("D5. « Ce qu'il ne faut JAMAIS faire » nomme sed et la perte des CRLF",
              "`sed`" in jamais and "LF" in jamais)

        # --- E1. Ce que l'ecriture introduirait est refuse AVANT la sauvegarde -------------
        # Le controle des octets a ecrire, juste avant la sauvegarde : le seul defaut qu'il est
        # seul a voir est un faux BOM UTF-8 -- les trois caracteres Latin-1 qui en ont les octets,
        # en tete de fichier.
        e1 = poser("e1.dhsp", iso("A", "B"))
        poser("e1.dhsp" + SUFFIXE, b"ETAT D'AVANT LE PATCH PRECEDENT\r\n")
        bom = ["--op", "prepend", "--content", chr(0xEF) + chr(0xBB) + chr(0xBF) + "; x"]
        code, js, txt = lancer(PATCH, ["--path", e1] + bom)
        check("E1. octets a ecrire invalides (BOM en tete) : refus, fichier intact, sauvegarde precedente intacte",
              code == 1 and (js or {}).get("written") is False and lire(e1) == iso("A", "B")
              and lire(e1 + SUFFIXE) == b"ETAT D'AVANT LE PATCH PRECEDENT\r\n",
              "code=%s %s" % (code, txt[:200]))
        sale = b"; caf" + bytes([0xC3, 0xA9]) + b"x\r\n" + b"; caf" + bytes([0xC3, 0xA9]) + b"y\r\n"
        e1b = poser("e1b.dhsp", sale)
        mojibake = "(" + chr(0xC3) + chr(0xA9) + ")"
        code, js, txt = lancer(PATCH, ["--path", e1b, "--op", "substitute", "--regex", "--find",
                                       mojibake + "x", "--content", chr(92) + "1" + chr(92) + "1"])
        code2, js2, txt2 = lancer(PATCH, ["--path", e1b, "--op", "substitute", "--regex", "--find",
                                          mojibake + "x$|" + chr(0xC3) + chr(0xA9) + "y$",
                                          "--content", chr(92) + "1" + chr(92) + "1", "--expect", "2"])
        check("E1b. une reference arriere qui duplique un mojibake : refus, meme si une autre occurrence disparait",
              code == 1 and code2 == 1 and lire(e1b) == sale, "codes=%s %s %s" % (code, code2, txt2[:200]))
        moj = chr(0xC3) + chr(0xA9)
        sale2 = iso("x", moj + " un", "b", moj + " trois")
        e1c = poser("e1c.dhsp", sale2)
        code, js, txt = lancer(PATCH, ["--path", e1c, "--batch", lot("e1c.json", [
            {"op": "substitute", "regex": True, "find": "^(" + moj + ") un\nb$",
             "content": chr(92) + "1 deux\n" + chr(92) + "1 un"},
            {"op": "replace", "line": 4, "expect_content": moj + " trois", "content": "propre"}])])
        check("E1c. un mojibake repris tel quel ET duplique dans la meme modification : refus",
              code == 1 and lire(e1c) == sale2, "code=%s %s" % (code, txt[:200]))

        # --- E2. L'apercu ne promet plus ce que l'ecriture refuserait ------------------------
        code, js, txt = lancer(PATCH, ["--path", e1] + bom + ["--dry-run"])
        code2, js2, txt2 = lancer(PATCH, ["--path", e1, "--op", "append", "--content",
                                          "; tiret " + chr(0x2014), "--dry-run"])
        check("E2. --dry-run refuse des octets invalides et un caractere hors Latin-1",
              code == 1 and code2 == 1, "codes=%s %s" % (code, code2))

        # --- E3. Une ancre regex invalide : refus d'usage lisible, pas une trace ------------
        code, js, txt = lancer(PATCH, ["--path", e1, "--op", "insert", "--anchor", "(", "--regex",
                                       "--content", "x"])
        check("E3. ancre regex invalide : code 2 et JSON, pas de trace Python",
              code == 2 and js is not None and "Traceback" not in txt, "code=%s %s" % (code, txt[:200]))
        code, js, txt = lancer(PATCH, ["--path", e1, "--batch", lot("e3.json", [
            {"op": "insert", "anchor": "(", "regex": True, "content": "x"}])])
        check("E3b. dans un lot : l'entree est refusee en JSON, pas de trace Python",
              code == 1 and "Traceback" not in txt and (js or {}).get("erreurs"),
              "code=%s %s" % (code, txt[:200]))

        # --- E4. Cible en lecture seule : refus avant de toucher a la sauvegarde ------------
        e4 = poser("e4.dhsp", iso("A", "B"))
        poser("e4.dhsp" + SUFFIXE, b"SAUVEGARDE PRECEDENTE\r\n")
        os.chmod(e4, stat.S_IREAD)
        code, js, txt = lancer(PATCH, ["--path", e4, "--op", "append", "--content", "; ajout"])
        os.chmod(e4, stat.S_IREAD | stat.S_IWRITE)
        check("E4. cible en lecture seule : refus en JSON, rien ecrit, sauvegarde precedente intacte",
              code == 1 and js is not None and "Traceback" not in txt and lire(e4) == iso("A", "B")
              and lire(e4 + SUFFIXE) == b"SAUVEGARDE PRECEDENTE\r\n", "code=%s %s" % (code, txt[:200]))

        # --- E5. Cible cachee (Windows) : le patch passe -------------------------------------
        if os.name == "nt":
            e5 = poser("e5.dhsp", iso("A", "B"))
            ctypes.windll.kernel32.SetFileAttributesW(e5, 0x02)
            code, js, txt = lancer(PATCH, ["--path", e5, "--op", "append", "--content", "; ajout"])
            ctypes.windll.kernel32.SetFileAttributesW(e5, 0x80)
            check("E5. cible cachee : le patch s'applique (il sortait en trace Python)",
                  code == 0 and lire(e5) == iso("A", "B", "; ajout"), "code=%s %s" % (code, txt[:200]))
        else:
            print("  --    cible cachee : sans objet hors Windows (attribut cache)")

        # --- E6. 251 : ce que le patch introduit, compte sur ce qu'il reecrit ---------------
        # Un compte sur tout le fichier laissait passer un echange : une ligne trop longue
        # raccourcie ici, une nouvelle ecrite la -- annoncee « preexistante ».
        longue = iso("debut", "A" * 300, "end")
        e6 = poser("e6.dhsp", longue)
        poser("e6.dhsp" + SUFFIXE, b"SAUVEGARDE PRECEDENTE\r\n")
        code, js, txt = lancer(PATCH, ["--path", e6, "--op", "replace", "--line-range", "2:3",
                                       "--expect-content", "A" * 300 + "\nend", "--content", "ok\n" + "B" * 300])
        check("E6. une ligne de plus de 251 dans le contenu fourni, meme en echange d'une autre : refus, sauvegarde intacte",
              code == 1 and lire(e6) == longue and lire(e6 + SUFFIXE) == b"SAUVEGARDE PRECEDENTE\r\n",
              "code=%s %s" % (code, txt[:200]))
        # Une ligne deja trop longue d'un source doit rester modifiable en place, et replace doit
        # rendre le meme verdict que substitute. (Un .dhpt n'a pas de limite du tout : voir
        # test_ligne_251.py, cas 9.)
        filtres = iso("[general]", 'filtres="' + "a" * 263 + ';mod23.dhs*"', "[fin]")
        e6b = poser("e6b.dhsp", filtres)
        ligne = 'filtres="' + "a" * 263 + ';mod23.dhs*;addon.dhs*"'
        code, js, txt = lancer(PATCH, ["--path", e6b, "--op", "replace", "--anchor", "filtres=",
                                       "--content", ligne])
        e6b2 = poser("e6b2.dhsp", filtres)
        code2, js2, txt2 = lancer(PATCH, ["--path", e6b2, "--batch", lot("e6b.json", [
            {"op": "substitute", "find": 'mod23.dhs*"', "content": 'mod23.dhs*;addon.dhs*"'}])])
        check("E6b. une ligne deja trop longue modifiee en place (replace ou substitute, seul ou en lot) : admise, signalee preexistante",
              code == 0 and code2 == 0 and lire(e6b) == lire(e6b2) == iso("[general]", ligne, "[fin]")
              and (js or {}).get("preexisting_issues"), "codes=%s %s %s" % (code, code2, txt[:200]))
        xy = iso("z" * 60 + "a" * 200, "y" + "b" * 200)
        e6c = poser("e6c.dhsp", xy)
        code, js, txt = lancer(PATCH, ["--path", e6c, "--batch", lot("e6c.json", [
            {"op": "substitute", "find": "z" * 60, "content": ""},
            {"op": "substitute", "find": "y", "content": "y" * 70}])])
        check("E6c. dans un lot : une entree raccourcit une ligne trop longue, une autre en allonge une -> refus",
              code == 1 and lire(e6c) == xy, "code=%s %s" % (code, txt[:200]))
        e6d = poser("e6d.dhsp", xy)
        code, js, txt = lancer(PATCH, ["--path", e6d, "--op", "substitute", "--regex", "--find",
                                       "(z{60})|(y)", "--content", (chr(92) + "2") * 70, "--expect", "2"])
        check("E6d. une seule substitution qui raccourcit une ligne et en allonge une autre au-dela de 251 : refus",
              code == 1 and lire(e6d) == xy, "code=%s %s" % (code, txt[:200]))
        e6e = poser("e6e.dhsp", longue)
        code, js, txt = lancer(PATCH, ["--path", e6e, "--op", "append", "--content", "; ajout"])
        check("E6e. garde : un patch ailleurs reste possible, la ligne deja trop longue est signalee preexistante",
              code == 0 and lire(e6e) == iso("debut", "A" * 300, "end", "; ajout")
              and "251" in " ".join((js or {}).get("preexisting_issues") or []),
              "code=%s %s" % (code, txt[:200]))
        e6f = poser("e6f.dhsp", longue)
        code, js, txt = lancer(PATCH, ["--path", e6f, "--op", "substitute", "--find", "AAAA",
                                       "--content", "BBBB", "--expect", "75"])
        check("E6f. une substitution dans une ligne deja trop longue, qui le reste : admise, signalee preexistante",
              code == 0 and lire(e6f) == iso("debut", "B" * 300, "end")
              and (js or {}).get("preexisting_issues"), "code=%s %s" % (code, txt[:200]))
        # Une seule occurrence a cheval sur deux lignes : la region garde son compte de lignes
        # longues (1 avant, 1 apres), mais c'est une AUTRE ligne qui depasse.
        cheval = iso("x", "A" * 300, "b" + "Z" * 200, "y")
        trait = ["--op", "substitute", "--find", "A" * 300 + "\n" + "b", "--content", "ok\n" + "Y" * 100]
        e6g = poser("e6g.dhsp", cheval)
        code, js, txt = lancer(PATCH, ["--path", e6g] + trait)
        code2, js2, txt2 = lancer(PATCH, ["--path", e6g] + trait + ["--dry-run"])
        code3, js3, txt3 = lancer(PATCH, ["--path", e6g, "--batch", lot("e6g.json", [
            {"op": "substitute", "find": "A" * 300 + "\n" + "b", "content": "ok\n" + "Y" * 100}])])
        check("E6g. une occurrence sur deux lignes qui raccourcit l'une et pousse l'autre au-dela de 251 : refus, apercu et lot compris",
              code == 1 and code2 == 1 and code3 == 1 and lire(e6g) == cheval
              and "continuation" in erreur(js), "codes=%s %s %s %s" % (code, code2, code3, txt[:200]))
        e6h = poser("e6h.dhsp", iso("x", "A" * 300))
        code, js, txt = lancer(PATCH, ["--path", e6h, "--op", "substitute", "--find", "x\n" + "A" * 300,
                                       "--content", "A" * 300 + "\nx"])
        check("E6h. une ligne trop longue deplacee telle quelle (echange avec sa voisine) : admise, signalee preexistante",
              code == 0 and lire(e6h) == iso("A" * 300, "x") and (js or {}).get("preexisting_issues"),
              "code=%s %s" % (code, txt[:200]))
        # Une ancienne ligne ne justifie qu'une nouvelle ligne : reprise telle quelle ET modifiee
        # au meme rang, une ligne trop longue en devenait deux (le compte global restait egal
        # parce qu'une autre entree raccourcissait une ligne).
        deux = iso("x", "A" * 300, "b", "C" * 300)
        e6i = poser("e6i.dhsp", deux)
        code, js, txt = lancer(PATCH, ["--path", e6i, "--batch", lot("e6i.json", [
            {"op": "replace", "line_range": "2:3", "expect_content": "A" * 300 + "\nb",
             "content": "A" * 299 + "X\n" + "A" * 300},
            {"op": "replace", "line": 4, "expect_content": "C" * 300, "content": "court"}])])
        check("E6i. dans un lot, une ligne trop longue reprise ET modifiee (elle en devient deux) : refus",
              code == 1 and lire(e6i) == deux, "code=%s %s" % (code, txt[:200]))
        e6j = poser("e6j.dhsp", deux)
        code, js, txt = lancer(PATCH, ["--path", e6j, "--op", "substitute", "--regex", "--find",
                                       "(A{300})\nb|C{300}", "--content",
                                       chr(92) + "1X\n" + chr(92) + "1", "--expect", "2"])
        check("E6j. la meme chose en un seul appel (regex a deux occurrences) : refus",
              code == 1 and lire(e6j) == deux, "code=%s %s" % (code, txt[:200]))
        # L'appariement ne depend pas de l'ordre des lignes : chaque ligne trop longue ecrite
        # trouve une ancienne ligne trop longue distincte (identique, ou au meme rang).
        aba = iso("x", "A" * 300, "b", "A" * 300)
        verdicts = []
        for nom, contenu in (("e6l.dhsp", "A" * 299 + "X\n" + "A" * 300 + "\nb"),
                             ("e6l2.dhsp", "A" * 299 + "X\nb\n" + "A" * 300)):
            fl = poser(nom, aba)
            code, js, txt = lancer(PATCH, ["--path", fl, "--op", "replace", "--line-range", "2:4",
                                           "--expect-content", "A" * 300 + "\nb\n" + "A" * 300,
                                           "--content", contenu])
            verdicts.append(code)
        check("E6l. lignes trop longues identiques repetees : le verdict ne depend pas de l'ordre des lignes (admis)",
              verdicts == [0, 0], str(verdicts))
        ab = iso("A" * 300, "B" * 300)
        e6m = poser("e6m.dhsp", ab)
        code, js, txt = lancer(PATCH, ["--path", e6m, "--op", "replace", "--line-range", "1:2",
                                       "--expect-content", "A" * 300 + "\n" + "B" * 300,
                                       "--content", "B" * 300 + "\n" + "A" * 299 + "X"])
        check("E6m. deux lignes trop longues echangees, l'une modifiee : admis (chacune a sa justification)",
              code == 0 and lire(e6m) == iso("B" * 300, "A" * 299 + "X"), "code=%s %s" % (code, txt[:200]))
        # Dans une modification qui ajoute ou retire des lignes, une ligne trop longue n'est
        # admise que reprise telle quelle : la modifier se fait seul, puis on ajoute la ligne.
        trois = iso("x", "A" * 300, "y")
        e6k = poser("e6k.dhsp", trois)
        code, js, txt = lancer(PATCH, ["--path", e6k, "--op", "replace", "--line", "2", "--expect-content",
                                       "A" * 300, "--content", "A" * 299 + "X\nnouvelle"])
        refuse = code == 1 and lire(e6k) == trois
        code2, js2, txt2 = lancer(PATCH, ["--path", e6k, "--op", "substitute", "--find", "A" * 300,
                                          "--content", "A" * 299 + "X"])
        code3, js3, txt3 = lancer(PATCH, ["--path", e6k, "--op", "insert", "--line", "2", "--position",
                                          "after", "--expect-content", "A" * 299 + "X",
                                          "--content", "nouvelle"])
        check("E6k. modifier une ligne trop longue en ajoutant une ligne dans la meme modification : refus ; en deux temps : admis",
              refuse and code2 == 0 and code3 == 0
              and lire(e6k) == iso("x", "A" * 299 + "X", "nouvelle", "y"),
              "refus=%s codes=%s %s %s" % (refuse, code2, code3, txt3[:150]))

        # --- E7. Un fichier d'une seule ligne vide ne perd pas son CRLF ---------------------
        e7 = poser("e7.dhsp", b"\r\n")
        poser("e7.dhsp" + SUFFIXE, b"SAUVEGARDE PRECEDENTE\r\n")
        code, js, txt = lancer(PATCH, ["--path", e7, "--op", "delete", "--anchor", "zzz", "--expect", "0"])
        e7b = poser("e7b.dhsp", iso("foo"))
        code2, js2, txt2 = lancer(PATCH, ["--path", e7b, "--op", "substitute", "--find", "foo", "--content", ""])
        check("E7. une ligne vide seule : l'operation sans effet n'ecrit rien, vider la ligne garde son CRLF",
              code == 0 and lire(e7) == b"\r\n" and lire(e7 + SUFFIXE) == b"SAUVEGARDE PRECEDENTE\r\n"
              and code2 == 0 and lire(e7b) == b"\r\n", "codes=%s %s %r" % (code, code2, lire(e7)))

        # --- E8. Une option sans effet est refusee, pas ignoree ------------------------------
        e8 = poser("e8.dhsp", iso("A", "B"))
        sans_effet = []
        for args in (["--batch", lot("e8.json", [{"op": "replace", "anchor": "A", "content": "A2"}]),
                      "--expect", "3"],
                     ["--batch", lot("e8b.json", [{"op": "replace", "anchor": "A", "content": "A2"}]),
                      "--position", "before"],
                     ["--op", "substitute", "--find", "B", "--content", "B2", "--position", "before"],
                     ["--op", "insert", "--line", "1", "--anchor", "B", "--content", "x"],
                     ["--op", "append", "--anchor", "A", "--content", "x"],
                     ["--op", "delete", "--line", "2", "--expect-content", "B", "--expect", "2"],
                     ["--op", "replace", "--line", "2", "--expect-content", "B", "--regex", "--content", "x"],
                     ["--op", "delete", "--anchor", "B", "--content", "x"]):
            code, js, txt = lancer(PATCH, ["--path", e8] + args)
            sans_effet.append(code)
        flux = os.path.join(tmp, "e8_flux.txt")
        open(flux, "wb").write(b"x\n")
        with open(flux, "rb") as entree:
            r = subprocess.run([sys.executable, "-B", PATCH, "--path", e8, "--op", "delete", "--anchor",
                                "B", "--stdin"], stdin=entree, capture_output=True)
        sans_effet.append(r.returncode)
        check("E8. --expect, --position, --regex, un contenu pour delete ou une seconde cible sans effet : refus d'usage, rien ecrit",
              sans_effet == [2] * 9 and lire(e8) == iso("A", "B"), str(sans_effet))
        e8b = poser("e8b.dhsp", iso("A", "B"))
        code, js, txt = lancer(PATCH, ["--path", e8b, "--op", "insert", "--anchor", "B", "--position",
                                       "before", "--expect", "1", "--content", "x"])
        check("E8b. garde : ces options, la ou elles agissent, restent admises",
              code == 0 and lire(e8b) == iso("A", "x", "B"), "code=%s %s" % (code, txt[:200]))
    finally:
        for racine, _d, fichiers in os.walk(tmp):
            for nom in fichiers:
                try:
                    os.chmod(os.path.join(racine, nom), 0o666)
                except Exception:
                    pass
        shutil.rmtree(tmp, ignore_errors=True)

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
