#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Diagnostiquer un encodage par la mesure, et ne croire que des controles binaires.

#852 : un partenaire a failli reencoder tout un fichier parce qu'un decodage UTF-8 global
echouait -- alors qu'un seul octet etait faux au milieu de sequences justes. Le verificateur du
skill raisonnait de meme (« pas de l'UTF-8, donc Latin-1 ») et ne disait qu'un compte, jamais une
ligne (cas 1).
#989 : sous Git Bash, `awk`, `sed | cat -A` et `file` ont chacun affirme le contraire de la
realite sur les fins de ligne d'un meme fichier. Le verificateur voyait le fichier mixte sans dire
ni combien ni ou (cas 2), declarait valide un CR en trop (`CR CR LF`, cas 3), et aucune page ne
disait que ces trois commandes mentent (cas 4).

Regles :
- un source DIVA qui mele les deux encodages se REPARE, sequence par sequence, avec un apercu des
  lignes touchees (cas 5, et sa limite : un caractere deja perdu ne se repare pas, cas 6) ;
- le skill reste dedie aux sources DIVA : un markdown se corrige dans l'autre sens, il n'est pas
  repare (cas 7) ;
- un CR en trop devant une fin de ligne est RETIRE, la ligne garde sa place (cas 8) ;
- la conversion simple refuse, elle aussi, un fichier qui n'est pas un source DIVA (cas 11).

Le cas 9 garde le miroir de `patch_file.py` (aligne sur le verificateur, il doit compter le CR
isole), le cas 10 un defaut ancien du verificateur (un fichier vide rendait un JSON d'une autre
forme). Les cas 12 a 15 gardent quatre autres constats : un caractere hors Latin-1
enregistre en UTF-8 etait declare valide (defaut ancien), un double encodage recevait le message
d'un U+FFFD, un fichier UTF-8 portant un U+FFFD faisait sortir la conversion en trace Python
(defaut ancien), et l'apercu taisait la ligne trop longue que la conversion refuse.

Aucun poste Divalto requis : les fichiers sont fabriques octet par octet, dans un repertoire
temporaire supprime a la fin.

Lancer :
    py writing-diva-files/tests/test_diagnostic_encodage.py
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
SCRIPTS = os.path.join(SKILL, "scripts")
VERIFY = os.path.join(SCRIPTS, "verify_encoding.py")
CONVERT = os.path.join(SCRIPTS, "convert_file.py")
WRITE = os.path.join(SCRIPTS, "write_file.py")
PATCH = os.path.join(SCRIPTS, "patch_file.py")
TMP = tempfile.mkdtemp(prefix="zz_diag_")

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def fichier(nom, octets):
    p = os.path.join(TMP, nom)
    with open(p, "wb") as f:
        f.write(octets)
    return p


def octets(p):
    with open(p, "rb") as f:
        return f.read()


def empreinte(p):
    return hashlib.sha256(octets(p)).hexdigest()


def lancer(script, *args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, "-B", script] + list(args), capture_output=True, env=env,
                       timeout=60)
    sortie = r.stdout.decode("utf-8", "replace")
    i = sortie.find("{")
    try:
        js = json.loads(sortie[i:]) if i >= 0 else None
    except ValueError:
        js = None
    return r.returncode, js, sortie + r.stderr.decode("utf-8", "replace")


def issues(js):
    return " | ".join(js.get("issues", [])) if js else ""


# Le melange du standard livre (wmee476.dhsf, l. 391 et 396) : un « o » circonflexe en UTF-8
# (C3 B4) a cote d'un « e » aigu Latin-1 (E9), dans un commentaire.
MELE = (b"; zz masque\r\n"
        b";* Contr\xc3\xb4les des donn\xe9es\r\n"
        b"Procedure Zz_Controle\r\n"
        b";* Contr\xc3\xb4les de page\r\n"
        b"EndP\r\n")


@cas("cas 1 -- #852 : le verificateur nomme les lignes d'un melange d'encodages")
def cas1():
    # 7 sequences UTF-8 justes (lignes 3, 4, 6) et un octet Latin-1 isole (ligne 5)
    p = fichier("zz_f1.dhsp", b"; zz\r\n; ligne 2\r\n; caf\xc3\xa9 \xc3\xa9t\xc3\xa9\r\n"
                b"; d\xc3\xa9j\xc3\xa0\r\n; un seul \xe9 isole\r\n; fin \xc3\xa9\xc3\xa9\r\n")
    rc, js, _ = lancer(VERIFY, "--path", p)
    assert rc == 1 and js and js["valid"] is False, (rc, js)
    assert "ligne(s) 3, 4, 6" in issues(js), "lignes du mojibake absentes : " + issues(js)


@cas("cas 2 -- #989 : un fichier mixte dit combien de LF nus, et a quelles lignes")
def cas2():
    lignes = b"".join(b"; zz ligne %04d\r\n" % i for i in range(1090))
    p = fichier("zz_mixte.dhsq", lignes + b"".join(b"; zz ajout %02d\n" % i for i in range(45)))
    rc, js, _ = lancer(VERIFY, "--path", p)
    assert rc == 1 and js and js["line_endings"] == "mixed", (rc, js and js.get("line_endings"))
    assert js.get("line_counts") == {"CRLF": 1090, "LF": 45, "CR": 0}, js.get("line_counts")
    assert "45 LF nu(s)" in issues(js) and "LF nu ligne(s) 1091, 1092, 1093, 1094, 1095..." \
        in issues(js), issues(js)


@cas("cas 3 -- #989 : un CR en trop (CR CR LF) n'est plus declare valide")
def cas3():
    p = fichier("zz_crcr.dhsp", b"; zz 1\r\n; zz 2\r\n; zz 3\r\r\n; zz 4\r\n; zz 5\r\n")
    rc, js, _ = lancer(VERIFY, "--path", p)
    assert rc == 1 and js and js["valid"] is False and js["line_endings"] == "mixed", (rc, js)
    assert js["line_counts"]["CR"] == 1 and "CR isole ligne(s) 3" in issues(js), issues(js)


@cas("cas 4 -- #989 : la page dit que awk, sed et file mentent, chiffres a l'appui, et ou est le verdict")
def cas4():
    with open(os.path.join(SKILL, "reference", "encoding-rules.md"), encoding="utf-8") as f:
        page = f.read()
    titre = "### Sous Git Bash, les controles shell des fins de ligne mentent"
    assert titre in page, "section absente de encoding-rules.md"
    section = page.split(titre, 1)[1].split("\n## ", 1)[0].split("\n### ", 1)[0]
    for attendu in ("`awk '!/\\r$/'", "`sed -n", "`file f`", "1 090", "65 536", "535",
                    "verify_encoding.py"):
        assert attendu in section, "la section ne porte pas : %s" % attendu
    with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as f:
        assert "`awk`, `sed` et `file` ne" in f.read(), "SKILL.md ne renvoie pas a la section"


@cas("cas 5 -- decision : un source mele se repare sequence par sequence, apercu d'abord")
def cas5():
    p = fichier("zz_mele.dhsf", MELE)
    avant = empreinte(p)
    rc, js, out = lancer(CONVERT, "--path", p, "--apercu")
    assert rc == 0 and js and js.get("apercu") is True, (rc, out[:300])
    assert empreinte(p) == avant and not os.path.exists(p + ".devkit.bak"), \
        "l'apercu a ecrit ou sauvegarde"
    assert js.get("sequences_reparees") == 2 and js.get("lignes_reparees") == 2, js
    assert js.get("reparations") == [
        {"ligne": 2, "avant": ";* ContrÃ´les des données",
         "apres": ";* Contrôles des données"},
        {"ligne": 4, "avant": ";* ContrÃ´les de page", "apres": ";* Contrôles de page"},
    ], js.get("reparations")
    rc, js, out = lancer(CONVERT, "--path", p)
    assert rc == 0 and js and js.get("verified") is True and js.get("converted") is True, out[:300]
    assert octets(p) == MELE.replace(b"\xc3\xb4", b"\xf4"), octets(p)
    assert octets(p + ".devkit.bak") == MELE, "sauvegarde absente ou alteree"
    rc, js, _ = lancer(VERIFY, "--path", p)
    assert rc == 0 and js["valid"] is True, issues(js)


@cas("cas 6 -- decision, sa limite : un caractere deja perdu ne se repare pas, et le reste ne bouge pas")
def cas6():
    # un octet Latin-1 (ligne 1) fait du fichier un melange, pas de l'UTF-8 valide
    source = (b"; zz \xe9\r\n; perdu \xef\xbf\xbd ici\r\n; double \xc3\xa9\r\n"
              b"; guillemet \xe2\x80\x99 hors Latin-1\r\n")
    p = fichier("zz_perdu.dhsp", source)
    rc, js, out = lancer(CONVERT, "--path", p)
    assert rc == 1 and js and js.get("verified") is False and js.get("sequences_reparees") == 1, out
    attendu = source.replace(b"\xc3\xa9", b"\xe9")
    assert octets(p) == attendu, "seule la sequence d'un caractere Latin-1 change : %r" % octets(p)
    assert "U+FFFD" in issues(js) and "ligne(s) 2" in issues(js), issues(js)
    assert "XWin" in js.get("hint", "") and "patch_file.py" in js.get("hint", ""), js.get("hint")


@cas("cas 7 -- decision : un fichier qui n'est pas un source DIVA n'est pas repare")
def cas7():
    # le cas du partenaire : un markdown en UTF-8, un seul octet Latin-1 faux
    md = b"# RETEX\r\n\r\n- caf\xc3\xa9 et d\xc3\xa9j\xc3\xa0\r\n- un octet \xe9 faux\r\n"
    p = fichier("RETEX-skills.md", md)
    rc, js, out = lancer(CONVERT, "--path", p)
    assert rc == 1 and js and js.get("verified") is False and js.get("converted") is False, out
    assert octets(p) == md and not os.path.exists(p + ".devkit.bak"), "le markdown a ete touche"
    hint = js.get("hint", "")
    assert "sources DIVA" in hint and "pushing-retex-to-github" in hint, hint
    rc, js, _ = lancer(CONVERT, "--path", p, "--apercu")
    assert octets(p) == md and not js.get("reparations"), "l'apercu propose une reparation"


@cas("cas 8 -- decision : un CR en trop est retire, la ligne garde sa place")
def cas8():
    p = fichier("zz_crcr2.dhsp", b"; zz 1\r\n; zz 2\r\n; zz 3\r\r\n; zz 4\r\n; zz 5\r\n")
    rc, js, out = lancer(CONVERT, "--path", p)
    assert rc == 0 and js and js.get("verified") is True and js.get("cr_en_trop") == 1, out
    assert octets(p) == b"; zz 1\r\n; zz 2\r\n; zz 3\r\n; zz 4\r\n; zz 5\r\n", octets(p)
    # un CR seul ailleurs devient une fin de ligne (une ligne de plus) : c'est DIT
    m = fichier("zz_crseul.dhsp", b"; zz a\r; zz b\r\n")
    rc, js, out = lancer(CONVERT, "--path", m, "--no-backup")
    assert rc == 0 and js.get("cr_seuls_en_fin_de_ligne") == 1 \
        and octets(m) == b"; zz a\r\n; zz b\r\n", (rc, out[:300])
    # meme regle a l'ecriture d'un contenu qui porte le CR en trop
    contenu = fichier("zz_contenu.txt", b"; zz a\r\r\n; zz b\r\n")
    cible = os.path.join(TMP, "zz_ecrit.dhsp")
    rc, js, out = lancer(WRITE, "--path", cible, "--content-file", contenu)
    assert rc == 0 and octets(cible) == b"; zz a\r\n; zz b\r\n", (rc, octets(cible) if
                                                                  os.path.exists(cible) else out)


@cas("cas 9 -- miroir : patch_file refuse d'AJOUTER un CR isole, et dit celui qui etait la")
def cas9():
    p = fichier("zz_patch.dhsp", b"; zz 1\r\nProcedure Zz\r\nEndP\r\n")
    contenu = fichier("zz_cr.txt", b"  x = 1\r  y = 2\n")
    avant = empreinte(p)
    rc, js, out = lancer(PATCH, "--path", p, "--op", "insert", "--anchor", "Procedure Zz",
                         "--position", "after", "--content-file", contenu)
    assert rc == 1 and empreinte(p) == avant and "CR isole" in out, (rc, out[:300])
    sale = fichier("zz_patch_sale.dhsp", b"; zz 1\r\n; zz \r2\r\nProcedure Zz\r\nEndP\r\n")
    rc, js, out = lancer(PATCH, "--path", sale, "--op", "insert", "--anchor", "Procedure Zz",
                         "--position", "after", "--content", "  x = 1", "--no-backup")
    assert rc == 0 and js and js.get("verified") is False, (rc, out[:300])
    assert any("CR isole" in i for i in js.get("preexisting_issues", [])), js
    # meme doctrine pour une sequence d'un caractere hors Latin-1 (texte deja mal decode)
    avant = empreinte(p)
    rc, js, out = lancer(PATCH, "--path", p, "--op", "insert", "--anchor", "Procedure Zz",
                         "--position", "after", "--content", "  ; lâ\u0080\u0099a")
    assert rc == 1 and empreinte(p) == avant and "hors ISO-8859-1" in out, (rc, out[:300])


@cas("cas 11 -- decision : la conversion refuse aussi un fichier qui n'est pas un source DIVA")
def cas11():
    # un RETEX en UTF-8 VALIDE : la conversion le passait en Latin-1, illisible pour qui le lit
    md = "# RETEX\r\n\r\n- café, déjà vu\r\n".encode("utf-8")
    p = fichier("RETEX-skills.md", md)
    rc, js, out = lancer(CONVERT, "--path", p)
    assert rc == 1 and js and js.get("converted") is False and js.get("verified") is False, out
    assert octets(p) == md and not os.path.exists(p + ".devkit.bak"), "le markdown a ete converti"
    assert "n'est pas un source DIVA" in issues(js), issues(js)
    # un suffixe de travail est juge sur l'extension qui precede : un source DIVA se convertit
    t = fichier("zz_travail.dhsp.tmp", "; café\n".encode("utf-8"))
    rc, js, out = lancer(CONVERT, "--path", t, "--no-backup")
    assert rc == 0 and octets(t) == b"; caf\xe9\r\n", (rc, out[:200])


@cas("cas 12 -- un caractere hors Latin-1 enregistre en UTF-8 n'est plus declare valide, et se ressaisit")
def cas12():
    # une apostrophe typographique (E2 80 99) et un « oe » (C5 93) a cote d'un e aigu Latin-1
    source = b"; l\xe9\r\n; l\xe2\x80\x99a\r\n; c\xc5\x93ur\r\n"
    p = fichier("zz_hors.dhsp", source)
    rc, js, _ = lancer(VERIFY, "--path", p)
    assert rc == 1 and js["valid"] is False and "hors ISO-8859-1" in issues(js) \
        and "ligne(s) 2, 3" in issues(js), issues(js)
    rc, js, out = lancer(CONVERT, "--path", p)
    assert rc == 1 and js and js.get("verified") is False and octets(p) == source, out[:300]
    assert "hors ISO-8859-1" in issues(js) and "equivalent" in js.get("hint", ""), \
        (issues(js), js.get("hint"))
    cible = os.path.join(TMP, "zz_hors_ecrit.dhsp")
    rc, js, out = lancer(WRITE, "--path", cible, "--content", "; lâ\u0080\u0099a")
    assert rc != 0 and not os.path.exists(cible), "write_file a ecrit la sequence : " + out[:200]


@cas("cas 13 -- un double encodage est dit tel, et une seconde passe le defait")
def cas13():
    p = fichier("zz_double.dhsp", b"; a\xe9\r\n; b\xc3\x83\xc2\xa9\r\n")
    rc, js, out = lancer(CONVERT, "--path", p, "--no-backup")
    assert rc == 1 and js and js.get("verified") is False, out[:300]
    assert "double encodage" in issues(js) and "U+FFFD" not in issues(js), issues(js)
    assert "Relancer convert_file.py" in js.get("hint", ""), js.get("hint")
    rc, js, out = lancer(CONVERT, "--path", p, "--no-backup")
    assert rc == 0 and js.get("verified") is True and octets(p) == b"; a\xe9\r\n; b\xe9\r\n", out


@cas("cas 14 -- un fichier UTF-8 portant un caractere hors Latin-1 : un refus en JSON, avec la ligne")
def cas14():
    source = "; zz\r\n; perdu � ici\r\n".encode("utf-8")
    p = fichier("zz_utf8_perdu.dhsp", source)
    for args in ((), ("--apercu",)):
        rc, js, out = lancer(CONVERT, "--path", p, *args)
        assert rc == 1 and js and js.get("verified") is False and octets(p) == source, \
            "%r : %s" % (args, out[:300])
        assert "U+FFFD" in issues(js) and "ligne(s) 2" in issues(js) and "Traceback" not in out, \
            issues(js)
    q = fichier("zz_utf8_apos.dhsp", "; l’a\r\n".encode("utf-8"))
    rc, js, out = lancer(CONVERT, "--path", q)
    assert rc == 1 and js and "hors ISO-8859-1" in issues(js) and "U+FFFD" not in issues(js), out


@cas("cas 15 -- l'apercu dit ce que la conversion refuserait (ligne > 251)")
def cas15():
    longue = b"; " + b"x" * 260
    p = fichier("zz_apercu_long.dhsp", b"; caf\xe9 \xc3\xa9\r\n" + longue + b"\r\n")
    rc, js, out = lancer(CONVERT, "--path", p, "--apercu")
    assert rc == 1 and js and "> 251" in issues(js), (rc, out[:300])


@cas("cas 10 -- defaut ancien : le JSON d'un fichier vide a la forme des autres")
def cas10():
    rc, js, _ = lancer(VERIFY, "--path", fichier("zz_vide.dhsp", b""))
    rc2, js2, _ = lancer(VERIFY, "--path", fichier("zz_plein.dhsp", b"; zz\r\n"))
    assert js and js2 and sorted(js) == sorted(js2), (sorted(js or {}), sorted(js2 or {}))
    assert js["line_counts"] == {"CRLF": 0, "LF": 0, "CR": 0}, js["line_counts"]


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass
    echecs = []
    try:
        for titre, fn in CAS:
            try:
                fn()
                print("  OK   %s" % titre)
            except AssertionError as e:
                echecs.append(titre)
                print("  ECHEC %s" % titre)
                print("         %s" % str(e)[:300])
            except Exception as e:
                echecs.append(titre)
                print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:300]))
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
