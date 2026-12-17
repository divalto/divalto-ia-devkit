# -*- coding: utf-8 -*-
"""Tests des corrections issues d'un passage sur un projet reel (X.2b -> X.13), cas 1 a 4,
et d'une relecture du moteur, cas 5 a 9.

Chaque cas reproduit, en miniature, une forme rencontree dans les sources (projet reel ou
standard livre) ou construite pour la relecture, et echoue sur le moteur d'avant
correction. Catalogue cible minimal construit a la main d'apres les prototypes du
standard X.13 livre (gttmchkt0nn, gttmchkent...).

    py tests/test_corrections.py
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "scripts")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def f(program, name, args, out_type="int"):
    return {"program": program, "name": name, "obj_type": "function", "decla": "public",
            "args": args, "out_type": out_type}


def catalogue():
    fns = [
        f("gttmchkt037", "Find_T037", ["&SalCod", "allcolumns", "context"]),
        f("gttmchkt037", "Give_T037", ["&T037", "SalCod"]),
        f("gttmchkt037", "Get_T037_Record", [], "record"),
        f("gttmchkt037", "Get_T037_Lib", []),
        f("gttmchkt011", "Find_T011", ["&CstCod", "allcolumns", "context"]),
        f("gttmchkt011", "Give_T011", ["&T011", "CstCod"]),
        f("gttmchkt036", "Give_T036", ["&T036", "ProdNat"]),
        f("gttmchkt036", "Find_T036", ["&ProdNat", "allcolumns", "context"]),
        f("gttmchkart", "Give_ART", ["&ART", "Ref"]),
        f("gttmchkcli", "Give_CLI", ["&CLI", "Dos", "Tiers"]),
        f("gttmchkent", "Load_Ent_Record", ["&EntetePiece", "&ENT"]),
        f("gttmchkent", "Seek_EntetePiece", ["&EntetePiece", "TiCod", "PiCod", "PiNo", "PiRef"]),
        f("gtpmficsql", "UpDate_EntetePiece", ["&EntetePiece", "majUser"]),
        f("trtmchktre", "Seek_TRERENT", ["Num"]),
        f("trtmchktre", "Load_TRERENT_Record", ["&TRERentete", "&TRERENT"]),
        f("trtmchktre", "Seek_TRERentete", ["&TRERentete", "Num"]),
        f("gtpmficsql", "UpDate_TRERentete", ["&TRERentete", "majUser"]),
        f("gttmchkt064", "Find_T064", ["&AfrClas", "allcolumns", "context"]),
        f("gttmchkt064", "Give_T064", ["&T064", "AfrClas"]),
        f("gttmchkt064", "Get_T064_Record", [], "record"),
        f("gttmchkt054", "Give_T054", ["&T054", "SalGrp"]),
        f("gtpmfdos", "Load_Gtfdos", ["dos", "etb", "f", "chargeDeviseFl"]),
        # X.13 (diva-mcp) : Seek_Article et Seek_Client passes de gtpmficsql aux objets metier,
        # Seek_Tiers ne subsiste que dans un programme d'ecran
        f("gttmchkart", "Seek_Article", ["&Article", "ref", "ArtInd"]),
        f("gttmchkcli", "Seek_Client", ["&Client", "tiers"]),
        f("rcpp050_sql", "Seek_Tiers", ["tiers", "ce1"]),
        # remplacant d'une ancienne fonction de recherche (cotm000.dhsp X.13) ; Find_RefClient volontairement absent
        f("gttmchkrfo", "Find_ReapproFour", ["ref", "artind", "sref1", "sref2", "tiers", "depo", "allcolumns",
                                             "handleError"]),
    ]
    cat = {"version": "X.13", "origine": "test", "functions": {}, "aliases": {},
           # declaration_entetepiece : definie aussi dans a5pmswedc en X.13 (diva-mcp), l'include est gttcficsql
           "recordsql": {"declaration_entetepiece": ["a5pmswedc", "gttcficsql"], "declaration_trerentete": ["gttcficsql"]},
           "libfield": {"get_t037_lib": "Lib"}, "consts": {}}
    for e in fns:
        cat["functions"].setdefault(e["name"].lower(), []).append(e)
    return cat


def catalogue_source():
    """Signatures de la version d'origine : seek_TRERENT inchange, Rewrite_ encore presents."""
    fns = [f("trpmfic", "Seek_TRERENT", ["Num"]), f("trpmfic", "Rewrite_TRERENT", []),
           f("gtpmfic", "Rewrite_Ent", ["maj", "trt"]), f("gtpmfic", "Seek_Ent", ["TiCod", "PiCod", "PiNo"]),
           f("gtpmficsql", "Seek_Article", ["&Article", "ref", "deactivateJoin"]),
           f("gtpmficsql", "Seek_Client", ["&Client", "tiers"]), f("gtpmfic", "Seek_Tiers", ["tiers", "ce1"])]
    cat = {"version": "X.2", "origine": "test", "functions": {}, "aliases": {}, "recordsql": {},
           "libfield": {}, "consts": {}}
    for e in fns:
        cat["functions"].setdefault(e["name"].lower(), []).append(e)
    return cat


def ecrire(chemin, texte):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with io.open(chemin, "wb") as fh:
        fh.write(texte.lstrip("\n").replace("\n", "\r\n").encode("cp1252"))


def convertir(sources):
    """Convertit {nom: texte} ; renvoie ({nom: lignes produites}, sortie JSON, rapport)."""
    d = tempfile.mkdtemp(prefix="lectures_")
    try:
        src, out = os.path.join(d, "src"), os.path.join(d, "out")
        for nom, txt in sources.items():
            ecrire(os.path.join(src, nom), txt)
        json.dump(catalogue(), open(os.path.join(d, "cat.json"), "w", encoding="utf-8"))
        json.dump(catalogue_source(), open(os.path.join(d, "src.json"), "w", encoding="utf-8"))
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        p = subprocess.run([sys.executable, os.path.join(SCRIPTS, "convert.py"), "--src", src, "--out", out,
                            "--catalogue", os.path.join(d, "cat.json"),
                            "--catalogue-source", os.path.join(d, "src.json"), "--version-source", "X.2"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
        assert p.returncode == 0, p.stderr
        res = {}
        for nom in sources:
            chemin = os.path.join(out, nom)
            if os.path.exists(chemin):
                res[nom] = open(chemin, "rb").read().decode("cp1252").split("\r\n")
            else:
                res[nom] = None
        rapport = open(os.path.join(out, "rapport_conversion.md"), encoding="utf-8").read()
        return res, p.stdout, rapport
    finally:
        shutil.rmtree(d, ignore_errors=True)


def code(l):
    return "" if l.lstrip().startswith(";") else l.split(";")[0]


def procedures(lignes):
    """{nom: [lignes de code (sans commentaire) de la procedure]}."""
    res, cur = {}, None
    for l in lignes:
        m = re.match(r"^\s*(?:public\s+|private\s+)?(?:procedure|function)\s+(?:\w+\s+)?(\w+)", code(l), re.I)
        if m:
            cur = m.group(1).lower()
            res[cur] = []
        elif cur:
            res[cur].append(code(l))
    return res


# --------------------------------------------------------------------------- cas

R3 = """
Public Procedure Imprimer(ticod, picod, pino)
beginp
	if seek_ent(ticod, picod, pino) = 0
		ent.Regl = 1
		Rewrite_Ent(false, false)
	endif
endp

Public Procedure Mettre_A_Jour(ticod, picod, pino, piref)
beginp
	if seek_ent(ticod, picod, pino, piref) = 0
		ent.Regl = 1
		Rewrite_Ent(false, false)
	endif
endp

Public Procedure Maj_Tre(num)
beginp
	if seek_TRERENT(num) = 0
		TRERENT.Etat = 2
		Rewrite_TRERENT
	endif
endp
"""


@cas("1. UpDate_ jamais sur une instance que rien n'a remplie : R3 seulement si la lecture est passee en Seek_<RecordSql>, sinon R5")
def t_r3():
    res, _, _ = convertir({"r3.dhsp": R3})
    procs = procedures(res["r3.dhsp"])
    for nom, (rs, ent) in (("imprimer", ("EntetePiece", "Ent")), ("mettre_a_jour", ("EntetePiece", "Ent")),
                           ("maj_tre", ("TRERentete", "TRERENT"))):
        lignes = procs[nom]
        upd = [k for k, l in enumerate(lignes) if re.search(r"UpDate_%s\s*\(\s*wOM_%s" % (rs, rs), l, re.I)]
        assert upd, (nom, lignes)
        for k in upd:
            avant = "\n".join(lignes[:k + 1])
            assert re.search(r"(Seek_%s|Load_%s_Record)\s*\(\s*wOM_%s" % (rs, ent, rs), avant, re.I), \
                "%s : UpDate_%s sur une instance jamais remplie\n%s" % (nom, rs, "\n".join(lignes))
    # la lecture convertible reste un R3 complet : Seek_ + copie, puis UpDate_ sur l'instance lue
    maj = "\n".join(procs["mettre_a_jour"])
    assert re.search(r"Seek_EntetePiece\(wOM_EntetePiece, ticod, picod, pino, piref\)", maj), maj
    assert "Load_Ent_Record" not in maj, maj
    # lecture non convertie (TODO) ou conservee (seek_ survivant) : relecture par la cle avant UpDate_
    assert re.search(r"Load_Ent_Record\(wOM_EntetePiece, ENT\)", "\n".join(procs["imprimer"]), re.I), procs["imprimer"]
    assert re.search(r"Load_TRERENT_Record\(wOM_TRERentete, TRERENT\)", "\n".join(procs["maj_tre"]), re.I), procs["maj_tre"]
    # la declaration vient du fichier d'include *tcficsql, pas d'un programme qui en definit une copie
    incl = [l for l in res["r3.dhsp"] if l.startswith("Include")]
    assert incl == ['Include\t"gttcficsql.dhsp"\t\t;@OMMIG'], incl


PRIVEE = """
Private Function int seek_cli(dos, tiers)
beginf
	freturn(0)
endf

Private Procedure Lire_Salarie(a)
1	x	10
beginp
	Lectab(37, a, 1137)
	x = T037.Typ
endp

Public Procedure Appel(d, t)
beginp
	if seek_cli(d, t) = 0
	endif
endp
"""


@cas("2. Private Procedure / Private Function : une procedure comme une autre (analyse R2, helper local intact)")
def t_privee():
    res, _, rapport = convertir({"privee.dhsp": PRIVEE})
    lignes = res["privee.dhsp"]
    assert lignes is not None, rapport
    txt = "\r\n".join(lignes)
    # le helper local n'est ni renomme ni appele autrement
    assert "Private Function int seek_cli(dos, tiers)" in lignes, txt
    assert "Give_CLI" not in txt, txt
    # la lecture dans une procedure privee est analysee : T037.Typ est lu ensuite -> enreg complet
    assert re.search(r"Find_T037\(a, allcolumns = true\) \| T037 = Get_T037_Record\(\)", txt), txt
    assert "hors procedure" not in rapport, rapport


SUITE = """
Public Procedure Suite(r, err)
beginp
	if seek_art(r) = 0 \\
	and lectab(36, art.ProdNat) = 0
		x = 1
	endif
	if seek_art(r) = 0 \\
	and lectab(36, art.ProdNat, err) = 0
		x = 2
	endif
endp
"""


@cas("3. instruction continuee par \\ : aucun marqueur ni commentaire insere entre une ligne et sa suite")
def t_suite():
    res, _, _ = convertir({"suite.dhsp": SUITE})
    lignes = res["suite.dhsp"]
    for k, l in enumerate(lignes[:-1]):
        if not l.lstrip().startswith(";") and re.search(r"\\\s*$", code(l)):
            assert not lignes[k + 1].lstrip().startswith(";"), \
                "ligne %d continuee, suivie d'un commentaire :\n%s" % (k + 1, "\n".join(lignes))
        # une copie commentee ne s'arrete jamais sur un '\' : elle ne doit pas pouvoir prolonger le code suivant
        if l.lstrip().startswith(";") and re.search(r"\\\s*$", l):
            assert lignes[k + 1].lstrip().startswith(";"), \
                "commentaire termine par \\ suivi de code, ligne %d :\n%s" % (k + 1, "\n".join(lignes))
    txt = "\n".join(lignes)
    # les conversions sont faites et l'instruction reste entiere, dans l'ordre
    assert re.search(r"if Give_ART\(ART, r\) = 0 \\\n\tand \(Give_T036\(T036, art\.ProdNat\) = 0 or art\.ProdNat = ' '\)", txt), txt
    # la ligne en TODO reste intacte dans son instruction, le marqueur est place avant l'instruction
    assert re.search(r";@OMTODO.*\n(\s*;.*\n)*\tif Give_ART\(ART, r\) = 0 \\\n\tand lectab\(36, art\.ProdNat, err\) = 0", txt), txt
    # chaque ligne d'origine modifiee reste lisible en commentaire
    assert txt.count(";\tif seek_art(r) = 0 \\") == 2, txt


ERREUR = """
Public Procedure Controler(x)
beginp
	if lectab(11, x, 1110) = 0
	endif
	if lectab(11, x, 1111) = 0
	endif
endp
"""


@cas("4. numero d'erreur different de celui que Find_Tnnn emet (1100 + table) : pas de Find_, a reprendre a la main")
def t_erreur():
    res, _, _ = convertir({"erreur.dhsp": ERREUR})
    lignes = res["erreur.dhsp"]
    txt = "\n".join(lignes)
    # 1110 n'est pas le message de Find_T011 (1111) : ligne intacte et TODO qui le dit
    k = lignes.index("\tif lectab(11, x, 1110) = 0")
    assert lignes[k - 1].lstrip().startswith(";@OMTODO") and "1110" in lignes[k - 1] and "1111" in lignes[k - 1], txt
    # 1111 est bien celui de Find_T011 : converti
    assert "\tif Find_T011(x) = 0" in lignes, txt


COMMENTAIRE = """
Public Procedure Commentaire(a)
beginp
	; voir aussi… Lectab(37, a, 1137) dans l'ancien code
	Lectab(11, a, 1111)
endp
"""


@cas("5. caractere … (octet 0x85 en CP1252) : pas une fin de ligne, la suite du commentaire reste un commentaire")
def t_x85():
    res, _, _ = convertir({"x85.dhsp": COMMENTAIRE})
    lignes = res["x85.dhsp"]
    txt = "\n".join(lignes)
    assert "\t; voir aussi… Lectab(37, a, 1137) dans l'ancien code" in lignes, txt
    assert "Find_T037" not in txt, txt
    assert "\tFind_T011(a)" in lignes, txt


DATEE = """
Public Procedure Datee(a, b, dt)
beginp
	if Lectab(64, a, 1164, dt)
		x = 1
	endif
	if b = 1 | y = Lectab(64, a, 1164, dt) | endif
endp
"""


@cas("6. Lectab date (table 64) : `if Lectab(...)` sans comparaison garde son sens, rien n'est sorti d'un if sur une ligne")
def t_datee():
    res, _, _ = convertir({"datee.dhsp": DATEE})
    lignes = res["datee.dhsp"]
    txt = "\n".join(lignes)
    # if Lectab(...) est vrai quand la lecture echoue : la condition convertie doit l'etre aussi
    conds = [l.strip() for l in lignes if re.match(r"^\s*if OMMIG_St\b", code(l)) and "HsDt" not in l]
    assert conds and all(c in ("if OMMIG_St", "if OMMIG_St <> 0") for c in conds), txt
    # la lecture et le message de la 2e ligne ne doivent pas s'executer hors du `if b = 1`
    assert txt.count("Mes_Alert(5864") == 1, txt
    k = lignes.index("\tif b = 1 | y = Lectab(64, a, 1164, dt) | endif")
    assert lignes[k - 1].lstrip().startswith(";@OMTODO"), txt


RETOUR = """
Public Procedure Retour(a)
beginp
	ret = Lectab(11, a, 1111)
	if ret = 2
		x = 1
	endif
	if (st := Lectab(11, a, 1111)) = 2
	endif
endp
"""


@cas("7. code retour 2 de Lectab garde dans une variable : la comparaison a 2 n'est pas laissee telle quelle")
def t_retour():
    res, _, _ = convertir({"retour.dhsp": RETOUR})
    lignes = res["retour.dhsp"]
    txt = "\n".join(lignes)
    assert "\tret = Find_T011(a)" in lignes, txt
    # ret vaut desormais 1 si non trouve : `ret = 2` serait toujours faux
    k = lignes.index("\tif ret = 2") if "\tif ret = 2" in lignes else None
    assert k is None or (lignes[k - 1].lstrip().startswith(";@OMTODO") and "ret" in lignes[k - 1]), txt
    # forme (st := Lectab(...)) = 2 : jamais un Find_ compare a 2
    assert not any("Find_T011" in code(l) and re.search(r"\)\s*=\s*2\b", code(l)) for l in lignes), txt


GARDE = """
Public Procedure Garde(cod, libcod)
beginp
	if Lectab(37, cod) = 0 and libcod = ' '
		x = 1
	endif
	if cod <> ' ' and Lectab(37, cod) = 0
		x = 2
	endif
	if Lectab(37, cod) = 0 and cod = ' '
		x = 3
	endif
	if Lectab(54, T054.SalGrp) = 0
		x = 4
	endif
endp
"""


@cas("8. garde de cle blanche : reconnue seulement si elle protege vraiment l'appel, jamais evaluee sur l'enreg que Give_ vient de vider")
def t_garde():
    res, _, _ = convertir({"garde.dhsp": GARDE})
    lignes = res["garde.dhsp"]
    txt = "\n".join(lignes)
    # `libcod = ' '` n'est pas une garde de `cod`
    assert "\tif (Give_T037(T037, cod) = 0 or cod = ' ') and libcod = ' '" in lignes, txt
    # garde deja ecrite et qui protege l'appel : rien d'ajoute
    assert "\tif cod <> ' ' and Give_T037(T037, cod) = 0" in lignes, txt
    # `and cod = ' '` ne remplace pas la garde (vrai seulement si cle blanche, ou Lectab rendait 0)
    assert "\tif (Give_T037(T037, cod) = 0 or cod = ' ') and cod = ' '" in lignes, txt
    # cle lue dans T054, que Give_T054 vide en cas d'echec : garde apres l'appel toujours vraie
    assert not re.search(r"Give_T054\(T054, T054\.SalGrp\) = 0 or T054\.SalGrp = ' '", txt), txt
    k = lignes.index("\tif Lectab(54, T054.SalGrp) = 0")
    assert lignes[k - 1].lstrip().startswith(";@OMTODO"), txt


BRANCHES = """
Public Procedure Branches(a, b, c)
beginp
	Lectab(37, a, 1137)
	if c = 1
		Lectab(37, b, 1137)
	endif
	x = T037.Typ
endp
"""

SINON = """
Public Procedure Sinon(a, c)
beginp
	if c = 1
		Lectab(37, a, 1137)
	else
		y = T037.Typ
	endif
endp
"""

BOUCLE = """
Public Procedure Boucle(a, n)
beginp
	Lectab(37, a, 1137)
	x = T037.Typ
	for i = 1 to n
		y = T037.Lib
		Lectab(37, tab(i), 1137)
	next
endp
"""

PRECIS = """
Public Procedure Precis(a, b, c)
beginp
	if c = 1
		Lectab(37, a, 1137)
	else
		Lectab(37, b, 1137)
		x = T037.Typ
	endif
	Lectab(37, a, 1137)
	Lectab(37, b, 1137)
	z = T037.Typ
endp

Public Procedure Soeur(c, d, f, g)
beginp
	if c = 1
		Lectab(37, f, 1137)
	else
		if d = 1
			Lectab(37, g, 1137)
			x = T037.Typ
		endif
	endif
endp
"""


GLOBAL = """
Public Procedure Lire(a)
beginp
	Lectab(37, a, 1137)
endp

Public Procedure Utiliser(a, c)
beginp
	if c = 1
		Lectab(37, a, 1137)
		y = T037.Lib
	endif
	x = T037.Typ
endp
"""

SAUT = """
Public Procedure Saut(a, b, c, z)
beginp
	Lectab(37, z, 1137)
	Label debut
	y = T037.Typ
	Lectab(37, a, 1137)
	if c = 1 | goto debut | endif
	Lectab(37, b, 1137)
endp
"""

RELAIS = """
Public Procedure Relais(b, c, d, e, h)
beginp
	Lectab(37, d, 1137)
	if c = 1 and Lectab(37, b, 1137) = 0
	endif
	x = T037.Typ
	Lectab(37, e, 1137)
	if Lectab(37, b, 1137) = 0
	endif
	w = T037.Typ
	Lectab(37, h, 1137)
	Lectab(37, T037.Suiv, 1137)
endp
"""


@cas("9. R2 suit les branches et les boucles : une relecture conditionnelle n'efface pas la lecture precedente")
def t_branches():
    res, _, _ = convertir({"branches.dhsp": BRANCHES, "sinon.dhsp": SINON, "boucle.dhsp": BOUCLE,
                           "precis.dhsp": PRECIS, "global.dhsp": GLOBAL, "saut.dhsp": SAUT,
                           "relais.dhsp": RELAIS})
    complet = "Find_T037(%s, allcolumns = true) | T037 = Get_T037_Record()"
    br = res["branches.dhsp"]
    # x = T037.Typ lit l'enreg de `a` quand c <> 1 : la 1re lecture doit le remplir
    assert "\t" + complet % "a" in br, "\n".join(br)
    assert "\t\t" + complet % "b" in br, "\n".join(br)
    # le else lit T037 sans lecture sur son chemin : enreg global, rempli partout
    si = res["sinon.dhsp"]
    assert "\t\t" + complet % "a" in si, "\n".join(si)
    # dans la boucle, T037.Lib (debut du corps) lit l'enreg du tour precedent
    bo = res["boucle.dhsp"]
    assert "\t\t" + complet % "tab(i)" in bo, "\n".join(bo)
    # sans lecture apres elle sur son chemin, une lecture reste simple (pas de sur-approximation)
    pr = res["precis.dhsp"]
    assert pr.count("\t\tFind_T037(a)") == 1 and "\t\t" + complet % "b" in pr, "\n".join(pr)
    assert "\tFind_T037(a)" in pr and "\t" + complet % "b" in pr, "\n".join(pr)
    # le else (et ce qu'il lit, meme sans relecture en tete) n'est pas atteint depuis le then
    assert "\t\tFind_T037(f)" in pr, "\n".join(pr)
    # T037 lu apres un endif sans lecture sur tous les chemins : enreg global, Lire doit le remplir
    gl = res["global.dhsp"]
    assert "\t" + complet % "a" in gl, "\n".join(gl)
    # goto vers un Label place avant : la lecture de T037.Typ suit aussi l'appel
    sa = res["saut.dhsp"]
    assert "\t" + complet % "a" in sa, "\n".join(sa)
    re_ = res["relais.dhsp"]
    # relecture dans une condition apres un autre operande : pas evaluee a coup sur
    assert "\t" + complet % "d" in re_, "\n".join(re_)
    # relecture en premier operande d'une condition : evaluee a coup sur, elle prend le relais
    assert "\tFind_T037(e)" in re_, "\n".join(re_)
    # la cle de la relecture est lue dans l'enreg rempli par la lecture precedente
    assert "\t" + complet % "h" in re_, "\n".join(re_)


SOURCE = """
Public Procedure Lire(r, a)
beginp
	if seek_art(r) = 0
		Lectab(37, a, 1137)
	endif
endp
"""


def lancer(script, *args):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    p = subprocess.run([sys.executable, os.path.join(SCRIPTS, script)] + list(args),
                       capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout.strip().splitlines()[-1])


@cas("10. signatures de la version source : figees avant X.7 (X.2b -> X.2), interrogees dans diva-mcp ensuite")
def t_version_source():
    d = tempfile.mkdtemp(prefix="lectures_")
    try:
        src = os.path.join(d, "src")
        ecrire(os.path.join(src, "lire.dhsp"), SOURCE)
        res = {}
        for v in ("X.3", "X.2b", "X.9", "inconnue"):
            w = os.path.join(d, "w_" + v)
            res[v] = (lancer("scan.py", "--src", src, "--out", w, "--version-source", v),
                      os.path.join(w, "requetes_mcp_source.json"))
        # versions figees : aucune requete source, le fichier de la version (ou de X.n pour X.nL)
        assert res["X.3"][0]["version_source"].endswith("X.3.json") and not os.path.exists(res["X.3"][1]), res["X.3"]
        assert res["X.2b"][0]["version_source"].endswith("X.2.json") and not os.path.exists(res["X.2b"][1]), res["X.2b"]
        assert res["inconnue"][0]["requetes_source"] == 0 and not os.path.exists(res["inconnue"][1]), res["inconnue"]
        # X.9 : plus de fichier, les signatures des seek_ du lot sont demandees a diva-mcp
        assert res["X.9"][0]["version_source"] == "diva-mcp", res["X.9"]
        qs = json.load(open(res["X.9"][1], encoding="utf-8"))
        cypher = " ".join(q["cypher"] for q in qs)
        assert "'seek_art'" in cypher and "give_t037" not in cypher, qs
        assert all(q["fichier"].startswith("src_") for q in qs), qs
        assert not os.path.exists(os.path.join(SCRIPTS, "..", "reference", "signatures", "X.9.json"))
        # la conversion d'une source X.2b s'appuie sur les signatures X.2 sans qu'on les lui passe
        json.dump(catalogue(), open(os.path.join(d, "cat.json"), "w", encoding="utf-8"))
        out = os.path.join(d, "out")
        lancer("convert.py", "--src", src, "--out", out, "--catalogue", os.path.join(d, "cat.json"),
               "--version-source", "X.2b", "--dry-run")
        rapport = open(os.path.join(out, "rapport_conversion.md"), encoding="utf-8").read()
        assert "Signatures de la version source X.2b : signatures du standard X.2" in rapport, rapport
    finally:
        shutil.rmtree(d, ignore_errors=True)


POINTS_ENTREE = """
Public Procedure SOC_Seek_Ap
beginp
endp

Public Procedure Cli_Seek_Ap
beginp
endp

Public Procedure TRERENT_Seek_Ap
beginp
endp

Public Procedure Lire(dos, d, t, num)
beginp
	seek_soc(dos)
	if seek_cli(d, t) = 0
	endif
	if seek_TRERENT(num) = 0
	endif
endp
"""


@cas("11. seek_ remplace : les surcharges <E>_Seek_Av / _Ap du specifique qu'il declenchait sont signalees")
def t_points_entree():
    res, sortie, rapport = convertir({"pe.dhsp": POINTS_ENTREE})
    txt = "\n".join(res["pe.dhsp"])
    assert "\tLoad_Gtfdos(dos)" in res["pe.dhsp"] and "Give_CLI(CLI, d, t)" in txt, txt
    # seek_TRERENT existe toujours dans la cible : le wrapper declenche encore TRERENT_Seek_Ap
    assert json.loads(sortie.strip().splitlines()[-1])["hooks_seek"] == ["cli_seek_ap", "soc_seek_ap"], sortie
    assert "`soc_seek_ap` : l'ancien `seek_soc` la declenchait" in rapport, rapport
    assert "trerent_seek_ap" not in rapport, rapport


MASQUE = """
; description du masque
[diva]
Public Procedure Lire(a)
beginp
	Lectab(37, a)
endp
[/diva]
[diva_base]
Public Procedure Lire_Std(a)
beginp
	Lectab(37, a)
endp
[/diva]
"""


@cas("12. masque de surcharge : seul le bloc [diva] change, Module compris ; [diva_base] ressort a l'identique")
def t_masque():
    res, _, rapport = convertir({"zz_u.dhsf": MASQUE})
    lignes = res["zz_u.dhsf"]
    assert lignes is not None, rapport
    src = MASQUE.lstrip("\n").split("\n")
    k_src, k_out = src.index("[diva_base]"), lignes.index("[diva_base]")
    assert lignes[k_out:] == src[k_src:], "\n".join(lignes)
    assert lignes[:2] == src[:2], "\n".join(lignes)
    diva = lignes[2:lignes.index("[/diva]")]
    assert any(l.startswith('Module\t"gttmchkt037.dhop"') for l in diva), "\n".join(lignes)
    assert "\tGive_T037(T037, a)" in diva, "\n".join(lignes)


DEPLACES = """
Public Procedure Lire(t, c)
beginp
	Seek_Article(Article, GT721.Ref, true)
	if Seek_Client(Client, t) = 0
	endif
	if Seek_Tiers(t, c) = 0
	endif
endp
"""


@cas("13. seek_ conserve mais deplace : Module du nouveau programme ; fonction d'un programme d'ecran = disparue")
def t_deplaces():
    res, _, rapport = convertir({"dep.dhsp": DEPLACES})
    lignes = res["dep.dhsp"]
    txt = "\n".join(lignes)
    # Seek_Article : arguments remis en ordre (deactivateJoin -> ArtInd) et objet metier gttmchkart declare
    assert "\tSeek_Article(Article, GT721.Ref, GT721.ArtInd)" in lignes, txt
    mods = [l for l in lignes if l.startswith("Module")]
    assert any('"gttmchkart.dhop"' in l for l in mods), mods
    # Seek_Client : meme signature, mais passe de gtpmficsql a gttmchkcli
    assert "\tif Seek_Client(Client, t) = 0" in lignes and any('"gttmchkcli.dhop"' in l for l in mods), txt
    # Seek_Tiers : seulement dans rcpp050_sql (programme), pas une bibliotheque -> a reprendre a la main
    k = lignes.index("\tif Seek_Tiers(t, c) = 0")
    assert lignes[k - 1].lstrip().startswith(";@OMTODO"), txt
    assert not any("rcpp050_sql" in l for l in mods), mods


def phase2(d, reponses):
    """Lance catalogue.py --besoins sur un dossier de reponses diva-mcp ; renvoie la sortie JSON."""
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    p = subprocess.run([sys.executable, os.path.join(SCRIPTS, "catalogue.py"), "--mcp-dir", reponses, "--version", "X.13",
                        "--out", os.path.join(d, "cat.json"), "--besoins", os.path.join(d, "besoins.json")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout.strip().splitlines()[-1])


@cas("14. phase 2 : un nom deja demande et absent de la cible n'est pas redemande indefiniment")
def t_phase2():
    d = tempfile.mkdtemp(prefix="lectures_")
    try:
        mcp = os.path.join(d, "mcp")
        os.makedirs(mcp)
        json.dump({"constantes_table": [], "entites_maj": ["cx"]}, open(os.path.join(d, "besoins.json"), "w"))
        json.dump([{"program": "cctmchkcx", "name": "load_cx_record", "obj_type": "function", "decla": "public",
                    "args": "['&VTLAXE', 'CX']", "out_type": "int"}], open(os.path.join(mcp, "functions_01.json"), "w"))
        r1 = phase2(d, mcp)
        assert "update_vtlaxe" in r1["phase2_a_resoudre"] and r1.get("requetes_phase2"), r1
        # la phase 2 a ete jouee : declaration et seek trouves, update_vtlaxe n'existe pas en X.13
        json.dump([{"program": "cctmchkcx", "name": "seek_vtlaxe", "obj_type": "function", "decla": "public",
                    "args": "['&VtlAxe', 'EcrNo']", "out_type": "int"}], open(os.path.join(mcp, "p2_functions_01.json"), "w"))
        json.dump([], open(os.path.join(mcp, "p2_aliases_01.json"), "w"))
        json.dump([{"program": "cctcficsql", "name": "declaration_vtlaxe"}], open(os.path.join(mcp, "p2_recordsql_01.json"), "w"))
        r2 = phase2(d, mcp)
        assert not r2.get("requetes_phase2") and r2.get("phase2_introuvables") == ["update_vtlaxe"], r2
    finally:
        shutil.rmtree(d, ignore_errors=True)


class FauxDivaMcp:
    """Serveur MCP local : cle attendue, session, reponses JSON ou SSE (comme diva-mcp)."""

    def __init__(self, cle, sse):
        import http.server
        import threading
        self.recus = []
        faux = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                corps = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                faux.recus.append((corps.get("method"), self.headers.get("Mcp-Session-Id"), corps.get("params")))
                if self.headers.get("X-Api-Key") != cle:
                    self.send_response(401)
                    self.end_headers()
                    return
                if "id" not in corps:
                    self.send_response(202)
                    self.end_headers()
                    return
                if corps["method"] == "initialize":
                    res = {"protocolVersion": "2025-03-26", "capabilities": {}, "serverInfo": {"name": "faux"}}
                else:
                    lignes = [{"program": "gttmchkt037", "name": "find_t037", "obj_type": "function",
                               "decla": "public", "args": "['&SalCod', 'allcolumns', 'context']", "out_type": "int"}]
                    res = {"content": [{"type": "text", "text": json.dumps(lignes)}], "isError": False}
                rep = json.dumps({"jsonrpc": "2.0", "id": corps["id"], "result": res})
                self.send_response(200)
                self.send_header("Mcp-Session-Id", "sess-1")
                if sse:
                    self.send_header("Content-Type", "text/event-stream")
                    rep = "event: message\ndata: %s\n\n" % rep
                else:
                    self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(rep.encode("utf-8"))

        self.srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d/mcp" % self.srv.server_port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def fermer(self):
        self.srv.shutdown()


@cas("15. interroger_mcp.py : requetes envoyees a diva-mcp avec la cle du plugin, reponses ecrites, cle jamais affichee")
def t_interroger():
    d = tempfile.mkdtemp(prefix="lectures_")
    cle = "699999-TEST@secretcle123"
    try:
        json.dump([{"fichier": "functions_01.json", "cypher": "MATCH (f:DObj) RETURN f"}],
                  open(os.path.join(d, "req.json"), "w", encoding="utf-8"))
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        for sse in (True, False):
            srv = FauxDivaMcp(cle, sse)
            try:
                for bonne in (True, False):
                    conf = os.path.join(d, ".mcp.json")
                    json.dump({"diva-mcp": {"type": "http", "url": srv.url,
                                            "headers": {"X-Api-Key": cle if bonne else cle + "x"}}}, open(conf, "w"))
                    out = os.path.join(d, "mcp_%s_%s" % (sse, bonne))
                    p = subprocess.run([sys.executable, os.path.join(SCRIPTS, "interroger_mcp.py"), "--requetes",
                                        os.path.join(d, "req.json"), "--version", "X.13", "--out", out, "--mcp-json", conf],
                                       capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
                    assert "secretcle" not in p.stdout + p.stderr, (p.stdout, p.stderr)
                    if bonne:
                        assert p.returncode == 0, (p.stdout, p.stderr)
                        rep = json.load(open(os.path.join(out, "functions_01.json"), encoding="utf-8"))
                        assert rep[0]["name"] == "find_t037", rep
                        # la session ouverte par initialize est reprise, la version est transmise a query_cypher
                        appels = [r for r in srv.recus if r[0] == "tools/call"]
                        assert appels[-1][1] == "sess-1" and appels[-1][2]["arguments"]["version"] == "X.13", srv.recus
                    else:
                        assert p.returncode == 1 and "configuring-diva-mcp" in p.stdout, (p.stdout, p.stderr)
            finally:
                srv.fermer()
        # sans version : refus (elle doit avoir ete validee par l'utilisateur)
        p = subprocess.run([sys.executable, os.path.join(SCRIPTS, "interroger_mcp.py"), "--requetes",
                            os.path.join(d, "req.json"), "--out", d], capture_output=True, text=True)
        assert p.returncode == 2, p.stderr
    finally:
        shutil.rmtree(d, ignore_errors=True)


# Cas 16 a 19 : correctifs d'octobre 2026 de l'ancien skill converting-diva-lectab, reportes ici au merge.
# Chacun reprend la forme que ce correctif gardait, ecrite pour ce moteur.

def directives(lignes):
    return [l for l in lignes if not l.lstrip().startswith(";") and l.strip().lower().startswith(("module", "include"))]


APPEL_T011 = "\n\nPublic Procedure P(k)\nbeginp\n\tLectab(11, k, 1111)\nendp\n"


@cas("16. Module / Include deja presents reconnus sous toutes leurs formes (apostrophes, sans guillemets, "
     "guillemet colle au mot-cle) : pas de Module en double, le Module ajoute vient apres le dernier Include")
def t_directives_formes():
    # le standard X.13 ecrit `Module "x.dhop"` (19 190 lignes des .dhsp), `Module 'x.dhop'` (3 880),
    # `Module x.dhop` (794), `Module"x.dhop"` (3) : un moteur qui ne lit que les guillemets redeclare le module
    for forme in ("Module gttmchkt011.dhop", "Module 'gttmchkt011.dhop'", "Module\t'GTTMCHKT011.Dhop'",
                  'Module "gttmchkt011.dhop "', 'Module"gttmchkt011.dhop"', "module'gttmchkt011.dhop'",
                  'Module "gttmchkt011.dhop"'):
        res, _, rapport = convertir({"m.dhsp": 'Include "zztc000.dhsp"\n' + forme + APPEL_T011})
        lignes = res["m.dhsp"]
        assert lignes, rapport
        assert directives(lignes) == ['Include "zztc000.dhsp"', forme], "%s -> %s" % (forme, directives(lignes))
        assert "\tFind_T011(k)" in lignes, lignes
    for inc in (["Include zztc000.dhsp", "Include zztc001.dhsp"], ["Include 'zztc000.dhsp'", "Include\t'zztc001.dhsp'"],
                ['Include"zztc000.dhsp\t"', "Include'zztc001.dhsp'"]):
        res, _, _ = convertir({"m.dhsp": "; programme\n" + "\n".join(inc) + APPEL_T011})
        d = directives(res["m.dhsp"])
        assert d[:2] == inc and d[2].startswith("Module\t\"gttmchkt011.dhop\""), "%s -> %s" % (inc, d)


@cas("17. commentaire de fin de ligne : un ';' dans une chaine entre apostrophes inversees n'ouvre pas de "
     "commentaire (documentation Divalto de l'editeur de textes : ' \" et ` delimitent une chaine)")
def t_chaine_apostrophes_inversees():
    res, _, _ = convertir({"c.dhsp": "Public Procedure P(k5, k6, k7)\nbeginp\n"
                                     "\twa = 'a;b' | Lectab(11, k5, 1111)\n"
                                     "\twb = \"a;b\" | Lectab(11, k6, 1111)\n"
                                     "\twc = `a;b` | Lectab(11, k7, 1111)\n"
                                     "\twd = `a;b` ; Lectab(11, k8, 1111) garde en commentaire\nendp\n"})
    txt = "\n".join(res["c.dhsp"])
    for k in ("k5", "k6", "k7"):
        assert ("Find_T011(%s)" % k) in txt, "%s non converti apres une chaine portant ';' :\n%s" % (k, txt)
    assert "\twd = `a;b` ; Lectab(11, k8, 1111) garde en commentaire" in res["c.dhsp"], txt
    assert "Find_T011(k8)" not in txt, txt


@cas("18. anciennes fonctions de recherche (Recherche_RFO, Recherche_ReapproFour, Recherche_RCL) : appel intact, "
     ";@OMTODO qui nomme le remplacant et son objet metier, et dit s'il manque a la cible ; ni ligne commentee, "
     "ni commentaire de fin de ligne, ni fonction du specifique au meme nom")
def t_noms_remplaces():
    res, _, rapport = convertir({
        "r.dhsp": "Public Procedure P(ref, sref1, sref2, tiers)\nbeginp\n"
                  "\tif Recherche_RFO(ref, sref1, sref2, tiers) = 0\n\tendif\n"
                  "\tRecherche_ReapproFour(ref, sref1, sref2, tiers)\n"
                  "\tRecherche_RCL(ref, tiers)\n"
                  "\t; Recherche_RFO(ref) ligne commentee\n"
                  "\twx = 1 ; Recherche_RFO(ref)\n"
                  "endp\n",
        "l.dhsp": "Public Function int Recherche_RCL(ref, tiers)\nbeginf\n\tfreturn(0)\nendf\n"})
    lignes = res["r.dhsp"]
    assert lignes, rapport
    txt = "\n".join(lignes)
    k = lignes.index("\tif Recherche_RFO(ref, sref1, sref2, tiers) = 0")
    assert lignes[k - 1].lstrip().startswith(";@OMTODO") and "Find_ReapproFour" in lignes[k - 1] \
        and "gttmchkrfo" in lignes[k - 1], txt
    assert "absent" not in lignes[k - 1], "Find_ReapproFour est dans la cible : %s" % lignes[k - 1]
    k = lignes.index("\tRecherche_ReapproFour(ref, sref1, sref2, tiers)")
    assert "Find_ReapproFour" in lignes[k - 1], txt
    # Recherche_RCL est definie dans le specifique : une fonction du lot, pas l'ancienne fonction du standard
    k = lignes.index("\tRecherche_RCL(ref, tiers)")
    assert not lignes[k - 1].lstrip().startswith(";@OMTODO"), txt
    assert txt.count(";@OMTODO") == 2, "ni ligne commentee ni commentaire de fin de ligne :\n" + txt
    assert re.search(r"\| Recherche_ \| R8 \| OMTODO \| 2 \|", rapport), rapport
    # remplacant absent de la cible : dit au marqueur
    res, _, _ = convertir({"r.dhsp": "Public Procedure P(ref, tiers)\nbeginp\n\tRecherche_RCL(ref, tiers)\nendp\n"})
    marque = [l for l in res["r.dhsp"] if l.lstrip().startswith(";@OMTODO")]
    assert marque and "Find_RefClient" in marque[0] and "gttmchkrcl" in marque[0] and "absent" in marque[0], marque


@cas("19. rapport : les appels laisses dans [diva_base] (copie figee du standard) et dans une variante [diva_xxx] "
     "sont comptes, au total et par fichier ; ligne commentee et commentaire de fin de ligne exclus ; 0 dit, pas tu")
def t_rapport_ecartes():
    masque = ("[diva]\nPublic Procedure P(k)\nbeginp\n\tLectab(11, k, 1111)\nendp\n[/diva]\n"
              "[diva_base]\n\tLectab(11, k1, 1111)\n\twx = 1 ; Lectab(11, k2, 1111)\n\t; seek_art(r)\n"
              "\tif seek_art(r) = 0\n\tendif\n[/diva]\n"
              "[diva_bureau]\n\tLectab(11, k9, 1111)\n[/diva]\n")
    _, _, rapport = convertir({"zm.dhsf": masque, "zm_base.dhsf": masque})
    assert "Appels laisses dans [diva_base] (copie figee du standard, jamais convertie) : 2" in rapport, rapport
    # le compagnon zm_base.dhsf est exclu (--exclude) : compte, pas tu
    assert "Fichiers exclus (`--exclude _base.`) : 1" in rapport, rapport
    assert "Appels laisses dans [diva_bureau] (bloc non modifiable) : 1" in rapport, rapport
    assert re.search(r"`zm\.dhsf` : 2 en \[diva_base\], 1 en \[diva_bureau\]", rapport), rapport
    _, _, rapport = convertir({"p.dhsp": "Public Procedure P(k)\nbeginp\n\tLectab(11, k, 1111)\nendp\n",
                               "zn.dhsf": "[diva]\n\twx = 1\n[/diva]\n[diva_base]\n\twx = 1\n[/diva]\n"})
    assert "Appels laisses dans [diva_base] (copie figee du standard, jamais convertie) : 0" in rapport, rapport


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = 0
    for titre, fn in CAS:
        try:
            fn()
            print("OK   %s" % titre)
        except Exception:
            echecs += 1
            print("FAIL %s" % titre)
            traceback.print_exc()
    print("\n%d cas, %d en echec" % (len(CAS), echecs))
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
