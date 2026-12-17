"""Le geste d'edition qui manquait, et la regle « jamais de script maison », lecture comprise.

L'aller-retour Python fait main sur un source DIVA a ete observe cinq fois. Deux gestes manquaient
encore a `patch_file.py` : inserer juste apres une ligne qui revient (le `endf` d'une fonction,
qu'aucune ancre ne designe -- #755), et remplacer un bloc borne par deux reperes sans recopier
l'ancien texte, que l'affichage ne rend pas a l'identique (#778). Et deux pieges du script maison
n'etaient pas dits la ou on les lit : la lecture en mode texte (#740), `splitlines()` qui coupe
sur l'octet 0x85 (#746).

Cas 1 a 4 : une issue chacun. Cas D1 : decision (une insertion par numero se verifie par le
contenu actuel de la ligne). Cas D2 : decision (pas de script maison, ni en ecriture ni en
lecture ; geste non couvert -> le collaborateur, dans xwin). Cas E1 : defaut ancien (un CR nu
traite en fin de ligne).

Lancer :
    py writing-diva-files/tests/test_geste_edition.py
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SKILLS = os.path.dirname(SKILL)
PATCH = os.path.join(SKILL, "scripts", "patch_file.py")
# La phrase de la docstring de patch_file.py qui suit la ligne nommant dhsi_modify.py, telle que
# renvois_dhsi() la lit (« masque d'impression » lu « .dhsi », en minuscules).
SUITE_PATCH = "le reste d'un .dhsi se fait dans l'editeur xwin)."
EXTRACT = os.path.join(SKILL, "scripts", "extract_lines.py")
SAFE = os.path.join(SKILL, "reference", "safe-methods.md")
SKILL_MD = os.path.join(SKILL, "SKILL.md")
DHSF_PAGE = os.path.join(SKILLS, "manipulating-dhsf-screens", "reference", "dhsf-structure.md")
E = chr(0xE9)              # e accent aigu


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


def lire(p):
    return open(p, "rb").read()


# Les textes qui disent ou se modifie un fichier structure : ceux du skill, et le bloc de regles
# qu'install.py ecrit dans le CLAUDE.md du partenaire (lu comme du texte, pas importe).
INSTALL = os.path.join(os.path.dirname(SKILLS), "instructions", "install.py")
TEXTES_D3C = sorted([SKILL_MD, PATCH, os.path.join(SKILL, "evals.json"), INSTALL]
                    + [os.path.join(SKILL, "reference", f) for f in os.listdir(os.path.join(SKILL, "reference"))
                       if f.endswith(".md")])


def renvois_dhsi():
    """Les phrases qui envoient encore un .dhsi ailleurs qu'a manipulating-dhsi-screens. Quatre lectures :
    - phrase (ligne coupee aux fins de phrase) qui nomme `.dhsi` et le skill des ecrans, sans celui des
      masques d'impression ;
    - phrase qui nomme `.dhsi` et Xwin, sans manipulating-dhsi-screens ni dhsi_modify ;
    - `.dhsi` suivi de pres par le skill des ecrans (`.dhsf`/`.dhsi` -> ..., `(.dhsi) ... `), ou le skill
      des ecrans suivi de `(.dhsi` / `pour .dhsi` ;
    - proposition (phrase coupee aux `;`, `--`, `—`) qui nomme `.dhsi` et « aucun skill ».
    Renvoyer a Xwin ce que dhsi_modify.py ne sait pas faire est voulu : D3d le verifie."""
    import re
    ecarts = []
    ecran, impr = "manipulating-dhsf-screens", "manipulating-dhsi-screens"
    proche = re.compile(r"\.dhsi[^.;\n]{0,25}?" + ecran + r"|" + ecran + r"\s*(?:\(|pour\s+)\.dhsi", re.I)
    for chemin in TEXTES_D3C:
        if not os.path.isfile(chemin):
            ecarts.append("texte absent : %s" % chemin)
            continue
        texte = open(chemin, encoding="utf-8").read()
        if chemin.endswith(".json"):
            texte = "\n".join(s for s in re.findall(r'"((?:[^"\\]|\\.)*)"', texte))
        lignes = texte.splitlines()
        for n, ligne in enumerate(lignes, 1):
            # « masque(s) d'impression » designe un .dhsi : lu comme tel (sans cela, « Un masque
            # d'impression se modifie toujours dans l'editeur Xwin » passait).
            l = re.sub(r"masques? d['’]impression", ".dhsi", ligne.replace("`", "").replace("*", ""),
                       flags=re.I)
            if ".dhsi" not in l.lower():
                continue
            ou = "%s:%d" % (os.path.basename(chemin), n)
            if proche.search(l):
                ecarts.append("%s : .dhsi associe au skill des ecrans" % ou)
            for phrase in re.split(r"(?<=[.!?])\s+", l):
                bas = phrase.lower()
                if ".dhsi" in bas and ecran in bas and impr not in bas:
                    ecarts.append("%s : phrase qui nomme .dhsi et le skill des ecrans seul" % ou)
                # Une phrase qui envoie un .dhsi a Xwin dit aussi ce que dhsi_modify.py sait faire :
                # sans cela, elle envoie TOUT le masque a Xwin. Lue a la phrase (pas a la
                # proposition) : « Non — fichier structure : ... Xwin » met .dhsi et Xwin de part et
                # d'autre du tiret. Dans patch_file.py seulement (sa docstring), « le reste d'un
                # masque d'impression ... Xwin » est la suite d'une phrase qui vient de nommer
                # dhsi_modify.py : le renvoi voulu de ce que le script ne sait pas faire, que D3d
                # verifie. Ailleurs, la meme phrase isolee renvoie tout le masque a Xwin : seule
                # cette phrase exacte est exemptee, et seulement sous la ligne qui nomme dhsi_modify.py.
                suite_de_dhsi_modify = (chemin == PATCH and bas.strip() == SUITE_PATCH
                                        and n >= 2 and "dhsi_modify" in lignes[n - 2])
                if ".dhsi" in bas and "xwin" in bas and impr not in bas and "dhsi_modify" not in bas \
                        and not suite_de_dhsi_modify:
                    ecarts.append("%s : .dhsi renvoye a Xwin sans manipulating-dhsi-screens ni "
                                  "dhsi_modify" % ou)
                for prop in re.split(r";|--|—", phrase):
                    p = prop.lower()
                    if ".dhsi" in p and "aucun skill" in p:
                        ecarts.append("%s : .dhsi renvoye a aucun skill" % ou)
    return sorted(set(ecarts))


DHSI_MODIFY = os.path.join(SKILLS, "manipulating-dhsi-screens", "scripts", "dhsi_modify.py")


def actions_dhsi_modify():
    """Les actions d'ecriture de dhsi_modify.py, lues dans le script (ACTIONS_ECRITURE)."""
    import ast
    for n in ast.walk(ast.parse(open(DHSI_MODIFY, encoding="utf-8").read())):
        if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "ACTIONS_ECRITURE"
                                             for t in n.targets):
            return [e.value for e in n.value.elts]
    return []


def portee_dhsi(textes):
    """Ce qui manque a chaque texte pour dire ce que dhsi_modify.py sait faire et ce qui reste a
    Xwin : {nom: [manques]}."""
    import re
    actions = actions_dhsi_modify()
    manques = {}
    for nom, texte in textes.items():
        t = texte.replace("`", "").replace("*", "").lower()
        m = [a for a in actions if a not in t]
        if "dhsi_modify.py" not in t:
            m.append("dhsi_modify.py")
        if not re.search(r"ajouter, supprimer ou d[eé]placer un objet[^.]*xwin", t):
            m.append("le renvoi a Xwin pour ajouter, supprimer ou deplacer un objet")
        if m:
            manques[nom] = m
    return actions, manques


def renvois_sans_limite():
    """Les lignes de TEXTES_D3C qui renvoient un .dhsi a manipulating-dhsi-screens sans dire jusqu'ou :
    ni dhsi_modify (ce qu'il sait faire) ni Xwin (ce qui reste) sur la meme ligne."""
    import re
    ecarts = []
    for chemin in TEXTES_D3C:
        if not os.path.isfile(chemin):
            continue
        texte = open(chemin, encoding="utf-8").read()
        if chemin.endswith(".json"):
            texte = "\n".join(s for s in re.findall(r'"((?:[^"\\]|\\.)*)"', texte))
        for n, ligne in enumerate(texte.splitlines(), 1):
            l = ligne.replace("`", "").replace("*", "").lower()
            if ".dhsi" in l and "manipulating-dhsi-screens" in l \
                    and "dhsi_modify" not in l and "xwin" not in l:
                ecarts.append("%s:%d" % (os.path.basename(chemin), n))
    return ecarts


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="geste_edition_")
    echecs = []

    def check(nom, ok, detail=""):
        print(("  OK    " if ok else "  ECHEC ") + nom + ("" if ok else "  -- " + str(detail)[:300]))
        if not ok:
            echecs.append(nom)

    def poser(nom, octets):
        p = os.path.join(tmp, nom)
        with open(p, "wb") as f:
            f.write(octets)
        return p

    def utf8(nom, texte):
        p = os.path.join(tmp, nom)
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(texte)
        return p

    try:
        # --- 1. #755 : ajouter une fonction juste apres le endf de la precedente ----------------
        fonctions = iso("Function int Lire_Valeur(x)", "  Freturn(1)", "endf",
                        ";*----------------", "; Ecrire_Valeur : cartouche", ";*----------------",
                        "Function int Ecrire_Valeur(x)", "  Freturn(2)", "endf")
        nouvelle = utf8("nouvelle.txt", "Function int Zz_Nouvelle(x)\n  Freturn(3)\nendf\n")
        p = poser("zzfonctions.dhsp", fonctions)
        code, js, txt = lancer(PATCH, ["--path", p, "--op", "insert", "--line", "3", "--position",
                                       "after", "--expect-content", "endf", "--content-file", nouvelle,
                                       "--no-backup"])
        attendu = iso("Function int Lire_Valeur(x)", "  Freturn(1)", "endf",
                      "Function int Zz_Nouvelle(x)", "  Freturn(3)", "endf",
                      ";*----------------", "; Ecrire_Valeur : cartouche", ";*----------------",
                      "Function int Ecrire_Valeur(x)", "  Freturn(2)", "endf")
        check("1. #755 : insert --line 3 --expect-content endf : la fonction tombe juste apres le endf, "
              "avant le cartouche de la suivante", code == 0 and lire(p) == attendu, txt)
        p = poser("zzfonctions2.dhsp", fonctions)
        code, js, txt = lancer(PATCH, ["--path", p, "--op", "insert", "--anchor", "endf",
                                       "--content-file", nouvelle, "--no-backup"])
        check("1b. #755 : l'ancre endf, non unique, est refusee et le refus donne la voie --line N "
              "--expect-content", code == 1 and lire(p) == fonctions and "--expect-content" in txt, txt)

        # --- D1. Decision : une insertion par numero se verifie par le contenu de la ligne ---------
        p = poser("zzfonctions3.dhsp", fonctions)
        code, js, txt = lancer(PATCH, ["--path", p, "--op", "insert", "--line", "3",
                                       "--content-file", nouvelle, "--no-backup"])
        code2, js2, txt2 = lancer(PATCH, ["--path", p, "--op", "insert", "--line", "2", "--expect-content",
                                          "endf", "--content-file", nouvelle, "--no-backup"])
        code3, js3, txt3 = lancer(PATCH, ["--path", p, "--op", "insert", "--line", "10",
                                          "--expect-content", "endf", "--content-file", nouvelle,
                                          "--no-backup"])
        code4, js4, txt4 = lancer(PATCH, ["--path", p, "--op", "insert", "--line", "3", "--expect-content",
                                          "endf\n;*----------------", "--content-file", nouvelle, "--no-backup"])
        lot = utf8("lot.json", json.dumps([{"op": "insert", "line": 3, "content": "x"}]))
        code5, js5, txt5 = lancer(PATCH, ["--path", p, "--batch", lot, "--no-backup"])
        check("D1. Decision : insert --line sans --expect-content refuse (2) ; numero perime refuse (1) ; "
              "au-dela de la derniere ligne refuse ; contenu attendu sur deux lignes refuse ; lot sans "
              "expect_content refuse ; rien ecrit",
              code == 2 and code2 == 1 and code3 == 2 and code4 == 2 and code5 != 0
              and (js5 or {}).get("status") == "error" and "expect_content" in json.dumps(js5)
              and lire(p) == fonctions, "%s %s %s %s %s | %s" % (code, code2, code3, code4, code5, txt5[:150]))

        # --- 2. #778 : remplacer une procedure entiere, sans recopier l'ancien texte ---------------
        bloc = iso("; ZZ module", "Public Procedure Zz_Avant", "  a = 1", "  endp",
                   ";* cartouche", "Public Procedure Valider_Selection(x)", "\tSi x = 1   ",
                   "\t  appel_endpoint(x)", "\tEndPointZz = 1", "  ; " + E + "t" + E + "\t", "EndP",
                   "Public Procedure Valider_Selection_Detail", "  b = 2", "endp")
        neuf = utf8("neuf.txt", "Public Procedure Valider_Selection(x)\n  Zz_Faire(x)\nendp\n")
        p = poser("zzbloc.dhsp", bloc)
        code, js, txt = lancer(PATCH, ["--path", p, "--op", "replace", "--anchor",
                                       "Public Procedure Valider_Selection(", "--end-anchor", "endp",
                                       "--content-file", neuf, "--dry-run"])
        apercu = (js or {}).get("bloc") or {}
        check("2. #778 : --dry-run annonce le bloc 6..11 (fin EndP, casse ignoree ; ni appel_endpoint ni "
              "EndPointZz ne sont une fin), rien ecrit",
              code == 0 and lire(p) == bloc and (apercu.get("debut"), apercu.get("fin")) == (6, 11)
              and apercu.get("derniere") == "EndP", txt)
        code, js, txt = lancer(PATCH, ["--path", p, "--op", "replace", "--anchor",
                                       "Public Procedure Valider_Selection(", "--end-anchor", "endp",
                                       "--content-file", neuf, "--no-backup"])
        attendu = iso("; ZZ module", "Public Procedure Zz_Avant", "  a = 1", "  endp", ";* cartouche",
                      "Public Procedure Valider_Selection(x)", "  Zz_Faire(x)", "endp",
                      "Public Procedure Valider_Selection_Detail", "  b = 2", "endp")
        check("2b. #778 : le bloc est remplace (tabulations, blancs de fin et accent jamais recopies), "
              "le reste du fichier intact a l'octet", code == 0 and lire(p) == attendu, txt)
        p = poser("zzbloc2.dhsp", bloc)
        code, js, txt = lancer(PATCH, ["--path", p, "--op", "delete", "--anchor", "Public Procedure Zz_Avant",
                                       "--end-anchor", "endp", "--no-backup"])
        check("2c. #778 : delete --end-anchor retire le bloc entier, jusqu'a sa fin indentee",
              code == 0 and lire(p) == bloc.replace(iso("Public Procedure Zz_Avant", "  a = 1", "  endp"), b""),
              txt)
        sans_fin = iso("Public Procedure Zz_Un", "  a = 1", "Public Procedure Zz_Deux", "  b = 2", "endp")
        p = poser("zzsansfin.dhsp", sans_fin)
        code, js, txt = lancer(PATCH, ["--path", p, "--op", "replace", "--anchor", "Public Procedure Zz_Un",
                                       "--end-anchor", "endp", "--content", "x", "--no-backup"])
        code2, js2, txt2 = lancer(PATCH, ["--path", p, "--op", "replace", "--anchor", "Public Procedure Zz_Deux",
                                          "--end-anchor", "endf", "--content", "x", "--no-backup"])
        avale = iso("Public Procedure Zz_Un", "  a = 1", "Function int Zz_F()", "  Freturn(1)", "endf", "endp")
        p2 = poser("zzavale.dhsp", avale)
        code3, js3, txt3 = lancer(PATCH, ["--path", p2, "--op", "delete", "--anchor", "Public Procedure Zz_Un",
                                          "--end-anchor", "endp", "--no-backup"])
        colle = iso("Public Procedure Zz_Un", "Public Procedure Zz_Deux", "  b = 2", "endp")
        p3 = poser("zzcolle.dhsp", colle)
        code4, js4, txt4 = lancer(PATCH, ["--path", p3, "--op", "delete", "--anchor", "Public Procedure Zz_Un",
                                          "--end-anchor", "endp", "--no-backup"])
        check("2d. #778 : fin manquee (le bloc contiendrait une autre procedure, une fonction, ou une "
              "declaration des la ligne suivante) ou introuvable : refus, rien ecrit",
              code == 1 and "autre declaration" in txt and code2 == 1 and "introuvable" in txt2
              and code3 == 1 and code4 == 1 and lire(p) == sans_fin and lire(p2) == avale and lire(p3) == colle,
              "%s %s %s %s | %s" % (code, code2, code3, code4, (txt3 + txt4)[:200]))
        code, js, txt = lancer(PATCH, ["--path", p, "--op", "insert", "--anchor", "Zz_Un", "--end-anchor",
                                       "endp", "--content", "x", "--no-backup"])
        code2, js2, txt2 = lancer(PATCH, ["--path", p, "--op", "replace", "--anchor", "Public Procedure Zz_",
                                          "--expect", "2", "--end-anchor", "endp", "--content", "x", "--no-backup"])
        check("2e. --end-anchor hors replace/delete avec --anchor, ou avec --expect 2 : refuse plutot qu'ignore",
              code == 2 and code2 == 2 and lire(p) == sans_fin, txt + txt2)

        # --- 3. #746 et E1 : numerotation de l'affichage, octets 0x85 et CR nu conserves -----------
        brut = (b"; L1\r\n; commentaire avec un \x85 au milieu\r\n  a = 1\r  ; apres un CR nu\r\n"
                b"  b = 2\r\nendp\r\n")
        p = poser("zzoctets.dhsp", brut)
        code, js, txt = lancer(PATCH, ["--path", p, "--op", "replace", "--line", "4", "--expect-content",
                                       "  b = 2", "--content", "  b = 3", "--no-backup"])
        check("3. #746 + E1 : --line 4 vise la ligne 4 de l'affichage (0x85 et CR nu ne coupent pas), "
              "seule elle change", code == 0 and lire(p) == brut.replace(b"  b = 2", b"  b = 3"), txt)
        sortie = os.path.join(tmp, "extrait.txt")
        code, js, txt = lancer(EXTRACT, ["--path", p, "--line-range", "1:5", "--out", sortie])
        check("3b. E1 : extract_lines decoupe comme patch_file (5 lignes, le CR nu reste dans la 3e)",
              code == 0 and (js or {}).get("count") == 5
              and open(sortie, encoding="utf-8", newline="").read().split("\n")[2]
              == "  a = 1\r  ; apres un CR nu", txt)

        ligne3 = os.path.join(tmp, "ligne3.txt")
        lancer(EXTRACT, ["--path", p, "--line", "3", "--out", ligne3])
        avant = lire(p)
        code, js, txt = lancer(PATCH, ["--path", p, "--op", "substitute", "--find-file", ligne3, "--content",
                                       "  a = 9", "--dry-run"])
        code2, js2, txt2 = lancer(PATCH, ["--path", p, "--op", "replace", "--line", "3",
                                          "--expect-content-file", ligne3, "--content", "  a = 9", "--no-backup"])
        check("3c. E1 : la ligne extraite (CR nu compris) sert telle quelle de texte cherche et de contenu attendu",
              code == 0 and code2 == 0 and lire(p) == avant.replace(b"  a = 1\r  ; apres un CR nu", b"  a = 9"),
              "%s %s | %s" % (code, code2, (txt + txt2)[:200]))

        # --- D3. Decision : le masque imprimante (.dhsi) comme le masque ecran (.dhsf) -----------
        masque = iso(";>xwin4obj     imprimante               6.0       20260101120000", "[masque]",
                     "[champ]", "nom=ZzCod", "[/champ]", "[diva]", "  a = 1", "[/diva]", "[diva_base]",
                     "  b = 1", "[/diva]")     # au standard, [diva_base] se ferme par [/diva]
        p = poser("zzmasque.dhsi", masque)
        code, js, txt = lancer(PATCH, ["--path", p, "--op", "substitute", "--find", "a = 1", "--content",
                                       "a = 2", "--no-backup"])
        code2, js2, txt2 = lancer(PATCH, ["--path", p, "--op", "substitute", "--find", "b = 1", "--content",
                                          "b = 2", "--no-backup"])
        code3, js3, txt3 = lancer(PATCH, ["--path", p, "--op", "replace", "--anchor", "nom=ZzCod", "--content",
                                          "nom=ZzAutre", "--no-backup"])
        # [diva_base] est la copie du code standard : son refus dit comment surcharger, pas « xwin »
        # (on ne touche jamais au standard).
        check("D3. Decision : .dhsi -- substitute admis dans [diva], refuse dans [diva_base] ; le reste renvoie "
              "au skill des masques d'impression (manipulating-dhsi-screens), jamais au skill des ecrans",
              code == 0 and lire(p) == masque.replace(b"  a = 1", b"  a = 2") and code2 == 1
              and code3 == 1 and "diva_base" in txt2 and "Standard." in txt2
              and "manipulating-dhsi-screens" in txt3 and "manipulating-dhsf-screens" not in txt3,
              "%s %s %s | %s" % (code, code2, code3, txt3[:200]))
        spec = importlib.util.spec_from_file_location("_patch_file", PATCH)
        pf = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pf)
        table = getattr(pf, "SKILL_DEDIE", None)
        nommes = {s for s in (table or {}).values() if s}
        absents = sorted(s for s in nommes if not os.path.isdir(os.path.join(SKILLS, s)))
        dhsi = os.path.isdir(os.path.join(SKILLS, "manipulating-dhsi-screens"))
        check("D3b. Le refus ne nomme que des skills livres ; un skill manipulating-dhsi-screens livre doit y "
              "etre nomme pour les .dhsi (prevu, a brancher a son arrivee)",
              table is not None and not absents
              and (table.get(".dhsi") == "manipulating-dhsi-screens") == dhsi
              and set(table) == pf.STRUCTURED_EXT,
              "absents %s ; dhsi livre %s ; tableau %s" % (absents, dhsi, table))
        # D3c. Ce que D3b ne lisait pas : le tableau du script avait change, et quatre renvois d'un .dhsi
        # vers le skill des ecrans restaient dans les pages, l'eval et le bloc de regles qu'install.py ecrit
        # chez le partenaire (#664). Toute phrase de ces textes qui nomme le .dhsi et le skill des ecrans
        # nomme aussi celui des masques d'impression ; aucune n'associe le .dhsi au skill des ecrans de pres ;
        # aucune ne dit plus qu'aucun skill ne modifie un .dhsi, ni de le modifier dans xwin.
        ecarts = renvois_dhsi()
        check("D3c. #664 : SKILL.md, pages, eval, script et bloc de regles d'install.py renvoient un .dhsi a "
              "manipulating-dhsi-screens, jamais au skill des ecrans ni a « aucun skill »",
              not ecarts and len(TEXTES_D3C) >= 5, ecarts)
        # D3d. Le skill des masques d'impression ne modifie pas tout le masque : le refus de patch_file et
        # les pages qui le repetent disent exactement ce que dhsi_modify.py sait faire (ses actions
        # d'ecriture, lues dans le script) et renvoient le reste -- ajouter, supprimer ou deplacer un objet
        # -- a l'editeur Xwin.
        actions, manques = portee_dhsi({"refus de patch_file": txt3, "SKILL.md": open(SKILL_MD, encoding="utf-8").read(),
                                        "safe-methods.md": open(SAFE, encoding="utf-8").read()})
        check("D3d. Le refus d'un .dhsi et les pages qui le repetent nomment les actions de dhsi_modify.py et "
              "renvoient l'ajout d'un objet a Xwin",
              actions == ["set-attribut", "rattacher-colonne", "set-cle-bloc", "ajouter-enregistrement"]
              and not manques,
              "actions %s ; manques %s" % (actions, manques))
        sans_limite = renvois_sans_limite()
        check("D3e. Aucun texte (SKILL.md, pages, eval, script, install.py) ne renvoie un .dhsi a "
              "manipulating-dhsi-screens sans dire, sur la meme ligne, dhsi_modify ou Xwin",
              not sans_limite, sans_limite)

        # --- 4. #740 / #746 et D2 : la regle et ses raisons, la ou on la lit --------------------
        safe = open(SAFE, encoding="utf-8").read()
        check("4. #740/#746 : la page des methodes sures donne les deux pieges du script maison "
              "(mode texte, splitlines/0x85)",
              "mode texte" in safe and "splitlines()" in safe and "0x85" in safe)
        check("D2. Decision : pas de script maison pour LIRE non plus (Grep, extract_lines) ; geste non "
              "couvert -> le collaborateur dans xwin, relu ensuite, RETEX ; aucune recette",
              "ni pour lire" in safe.lower() and "Grep" in safe
              and "texte avant et apres -- a faire dans xwin" in " ".join(safe.split())
              and "signale le geste manquant (RETEX)" in " ".join(safe.split())
              and "newline=" not in safe and "split(" not in safe)
        skill = open(SKILL_MD, encoding="utf-8").read()
        dhsf = open(DHSF_PAGE, encoding="utf-8").read()
        check("4b. #740 : plus aucune page ne conseille un script Python ; SKILL.md dit l'insertion gardee "
              "et le repere de fin", "script Python explicite" not in dhsf
              and "volontairement pas gard" not in skill and "--end-anchor" in skill)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
