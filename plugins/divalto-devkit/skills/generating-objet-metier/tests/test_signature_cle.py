#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`validate_mchk.py` -- la signature des fonctions d'acces par cle, confrontee a la cle.

L'anti-pattern garde ici : dans un Module Check, un champ libelle passe en parametre des
fonctions d'acces par cle comme s'il faisait partie de la cle, alors que l'index de la cle
primaire ne le contient pas ; `Seek_*` declare le parametre et ne s'en sert jamais (la
lecture SQL ne porte que sur la cle), et la cle de cache de `SeekAndLoad_*` l'inclut.

La fixture ci-dessous est un Module Check FICTIF qui porte cet anti-pattern, sur un index
`Dos + CeBin + CodeFiche`. Elle ajoute deux formes que le controle doit traiter comme des
NON-usages : le parametre cite dans un commentaire, et le parametre ecrit seulement comme
CHAMP d'un record (`rec.libfiche`) ou dans une chaine. Et un index SECONDAIRE sur
`LibFiche` : un controle qui prendrait « tous les champs indexes de la table » pour la cle
ne verrait rien.

Deux regles, au prefixe du producteur :
  MCHK09 (warning) parametre de signature jamais utilise dans le corps -- sans dictionnaire ;
  MCHK08 (warning) parametre type sur un champ du dictionnaire qui n'appartient pas a la
                   cle primaire -- avec `--dhsd`, la table et l'index DESIGNE (`--index`).

La cle primaire ne se devine pas. Mesure sur les Module Check du standard X.13 : la
convention « cle = index de lettre A » y est fausse -- des fonctions d'acces par cle y
portent des champs hors de l'index A. Sans `--index`, MCHK08 n'est donc pas verifie, et
la sortie le dit (`non_verifie`, avec les index de la table) ; les cas 4b et 6b gardent
cette regle, dont un dictionnaire comme en produit le generateur de blocs du plugin.

Les cas 13 a 18 gardent les formes de DIVA legitimes que MCHK09 prenait pour des
non-usages : casse, ligne continuee, procedure (`Beginp`/`Endp`) suivie d'une fonction
sans parentheses, macro `Define`, commentaire finissant par une barre oblique inverse, et parametre employe
par ses sous-zones de niveau 2 -- cette derniere forme vient des
occurrences mesurees sur le standard.

Lancer :
    py generating-objet-metier/tests/test_signature_cle.py
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
SCRIPTS = os.path.join(SKILL, "scripts")
VALIDATEUR = os.path.join(SCRIPTS, "validate_mchk.py")
GENERATEUR = os.path.join(SCRIPTS, "generate_mchk.py")

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


# --- la fixture : un Module Check fictif et son parametre fantome -----------------
MCHK_FANTOME = r"""
;*
Public Function Int Seek_Ex_Fiches(&Ex_Fiches, codeFiche, libfiche)	; Recherche
Declaration_Ex_Fiches
1		codeFiche				>EXFDD.dhsd CodeFiche
1		libfiche				>EXFDD.dhsd LibFiche
Beginf
	A5_DeactivateJoin(Ex_Fiches)
	A5_Clearallcondition(EX_FICHES)
	; la lecture ne porte que sur la cle : libfiche n'est jamais lu ici
	Ex_Fiches.Where.PK(codeFiche)
	EX_FICHES.where.addcondition('PK')
	FReturn( A5_Select_recordSql(Ex_Fiches) )
Endf
;*
function int SeekAndLoad_EX_FICHE(&EX_FICHES,CodeFiche,libfiche,allcolumns)
Declaration_EX_FICHES
Record EXFDD.dhsd EX_FICHE  EX_FICHE_Seek
1     CodeFiche             >EXFDD.dhsd CodeFiche
1     libfiche             >EXFDD.dhsd LibFiche
1     allcolumns     1,0 = false
1     ret            1,0
beginf
	if A5Chk_CacheMode_Active(ChkData_EX_FICHE, allcolumns)
		EX_FICHE_Seek.Dos     = MZ.dos
		EX_FICHE_Seek.CodeFiche = CodeFiche
		EX_FICHE_Seek.libfiche = libfiche
		if A5Chk_CacheMode_Seek(ChkData_EX_FICHE, allcolumns, EX_FICHE_Seek, EX_FICHES.EX_FICHE)
			freturn(0)
		endif
	endif
	ret = Seek_Ex_Fiches(EX_FICHES,CodeFiche,libfiche)
	FReturn(ret)
endf
;*
Public function int Load_EX_FICHE(CodeFiche,libfiche,allcolumns)
1     CodeFiche             >EXFDD.dhsd CodeFiche
1     libfiche             >EXFDD.dhsd LibFiche
1 ret 1,0
1     allcolumns     1,0 = false
beginf
	ret = SeekAndLoad_EX_FICHE(RS_EX_FICHES,CodeFiche,libfiche,allcolumns)
	FReturn(ret)
endf
;*
public function int Give_EX_FICHE(&EX_FICHE,CodeFiche,libfiche)
Record EXFDD.dhsd  EX_FICHE
1 CodeFiche >EXFDD.dhsd CodeFiche
1 libfiche >EXFDD.dhsd LibFiche
1 ret 1,0
beginf
	ret  = Load_EX_FICHE(CodeFiche,libfiche,allcolumns = true)
	FReturn(ret)
endf
;*
Public Function Int Res_ex_fiche_Lock(CodeFiche,libfiche,err, f)
1		CodeFiche		>EXFDD.dhsd	 CodeFiche
1		libfiche		>EXFDD.dhsd	 LibFiche
1		err			5,0	= C_MsgErr_Res_Generique
1		f				N		= 0
Record EXFDD.dhsd ex_fiche ex_fiche
Beginf
	ex_fiche.CodeFiche	=	CodeFiche
	ex_fiche.libfiche	=	libfiche
	FReturn(Reservation_ex_fiche_Lock(ex_fiche,err, f))
Endf
;*
Public Function Int Res_ex_fiche_Share(CodeFiche,libfiche,err, f)
1		CodeFiche		>EXFDD.dhsd	 CodeFiche
1		libfiche		>EXFDD.dhsd	 LibFiche
1		err			5,0	= C_MsgErr_Res_Generique
1		f				N		= 0
Record EXFDD.dhsd ex_fiche ex_fiche
Beginf
	ex_fiche.CodeFiche	=	CodeFiche
	ex_fiche.libfiche	=	' '
	A5_Trace('libfiche ignore')
	FReturn(Reservation_ex_fiche_Share(ex_fiche,err, f))
Endf
;*
Public Function Int Res_ex_fiche_UnLock(CodeFiche,libfiche)
1		CodeFiche		>EXFDD.dhsd	 CodeFiche
1		libfiche		>EXFDD.dhsd	 LibFiche
Record EXFDD.dhsd ex_fiche ex_fiche
Beginf
	ex_fiche.CodeFiche	=	CodeFiche
	ex_fiche.libfiche	=	libfiche
	FReturn(Reservation_ex_fiche_UnLock(ex_fiche))
Endf
"""

# --- l'entite soeur du meme lot : aucun parametre hors cle ---------------------------
MCHK_SOEUR = r"""
;*
Public Function Int Seek_Ex_Voisine(&Ex_Voisine, codeVoisine)	; Recherche
Declaration_Ex_Voisine
1		codeVoisine				>EXFDD.dhsd CodeVoisine
Beginf
	Ex_Voisine.Where.PK(codeVoisine)
	FReturn( A5_Select_recordSql(Ex_Voisine) )
Endf
;*
Public function int Load_EX_VOISINE(CodeVoisine,allcolumns)
1     CodeVoisine             >EXFDD.dhsd CodeVoisine
1 ret 1,0
1     allcolumns     1,0 = false
beginf
	ret = SeekAndLoad_EX_VOISINE(RS_EX_VOISINE,CodeVoisine,allcolumns)
	FReturn(ret)
endf
"""

# --- le dictionnaire : index principal (lettre A) et un index secondaire sur LibFiche ---
DICO = r"""
[INDEX]
Version=1,20260101120000,Temoin              ,20260101120000,Temoin
Nom=Index_A,Fiches par code,1
DateM=0
CLE=ExBaseFiche,A,CeBin,2,1,o,5,n
[CHAMPS]
Nom=Dos,1,0,
Nom=CeBin,9,0,
Nom=CodeFiche,10,0,
[/CHAMPS]
[/INDEX]
[INDEX]
Version=1,20260101120000,Temoin              ,20260101120000,Temoin
Nom=Index_B,Fiches par libelle,1
DateM=0
CLE=ExBaseFiche,B,CeBin,2,1,n,1,n
[CHAMPS]
Nom=Dos,1,0,
Nom=LibFiche,9,0,
[/CHAMPS]
[/INDEX]
[INDEX]
Version=1,20260101120000,Temoin              ,20260101120000,Temoin
Nom=Index_A,Voisines par code,1
DateM=0
CLE=ExBaseVoisine,A,Ce1,2,1,o,1,n
[CHAMPS]
Nom=Dos,1,0,
Nom=CodeVoisine,9,0,
[/CHAMPS]
[/INDEX]
[INDEXL]
Nom=ExBaseFiche,Ex_Fiche,Index_A,0
Nom=ExBaseFiche,Ex_Fiche,Index_B,0
Nom=ExBaseVoisine,Ex_Voisine,Index_A,0
[/INDEXL]
"""

# --- deux index sans lettre A : la cle primaire ne se devine pas ---------------------
DICO_AMBIGU = r"""
[INDEX]
Nom=Idx_Code,Par code,1
CLE=ExBaseFiche,C,CeBin,2,1,o,1,n
[CHAMPS]
Nom=Dos,1,0,
Nom=CodeFiche,9,0,
[/CHAMPS]
[/INDEX]
[INDEX]
Nom=Idx_Lib,Par libelle,1
CLE=ExBaseFiche,D,CeBin,2,1,n,1,n
[CHAMPS]
Nom=Dos,1,0,
Nom=LibFiche,9,0,
[/CHAMPS]
[/INDEX]
[INDEXL]
Nom=ExBaseFiche,Ex_Fiche,Idx_Code,0
Nom=ExBaseFiche,Ex_Fiche,Idx_Lib,0
[/INDEXL]
"""

TMP = tempfile.mkdtemp(prefix="signature_cle_")


def ecrire_diva(nom, texte):
    """Un fichier DIVA de test : ISO-8859-1 + CRLF, comme un vrai."""
    p = os.path.join(TMP, nom)
    with open(p, "wb") as f:
        f.write(texte.replace("\r\n", "\n").replace("\n", "\r\n").encode("iso-8859-1"))
    return p


def valider(mchk, *options):
    r = subprocess.run([sys.executable, VALIDATEUR, "--path", mchk] + list(options),
                       capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    try:
        js = json.loads(out[out.index("{"):]) if "{" in out else None
    except Exception:
        js = None
    return r.returncode, js, r.stderr.decode("utf-8", "replace")


def regle(js, code):
    return [c for c in (js or {}).get("checks", []) if c.get("rule") == code]


def niveau_mchk09():
    """La valeur de `NIVEAU_MCHK09`, lue dans le validateur.

    Le niveau de MCHK09 est une decision, pas un fait : il se change en un point. Les cas
    le LISENT donc au lieu de le recopier -- sinon le basculer en `warning` casserait des
    tests qui ne parlent pas de niveau, et la constante ne serait plus seule a le porter.
    """
    import ast as _ast
    arbre = _ast.parse(io.open(VALIDATEUR, encoding="utf-8").read())
    for n in arbre.body:
        if isinstance(n, _ast.Assign) and any(
                isinstance(t, _ast.Name) and t.id == "NIVEAU_MCHK09" for t in n.targets):
            return n.value.value
    raise AssertionError("NIVEAU_MCHK09 introuvable dans %s" % VALIDATEUR)


FANTOME = ecrire_diva("extmchkex_fiche.dhsp", MCHK_FANTOME)
SOEUR = ecrire_diva("extmchkex_voisine.dhsp", MCHK_SOEUR)
DHSD = ecrire_diva("exfdd.dhsd", DICO)
DHSD_AMBIGU = ecrire_diva("exfdd_ambigu.dhsd", DICO_AMBIGU)


@cas("1. l'anti-pattern : sans dictionnaire, le parametre jamais utilise de Seek_* est signale")
def cas1():
    code, js, err = valider(FANTOME)
    assert js is not None, "sortie illisible : code=%s %s" % (code, err[:200])
    seek = [c for c in regle(js, "MCHK09")
            if (c.get("fonction"), c.get("parametre")) == ("Seek_Ex_Fiches", "libfiche")]
    niveau = niveau_mchk09()
    assert len(seek) == 1 and seek[0]["severity"] == niveau and "libfiche" in seek[0]["message"], \
        "MCHK09 attendu sur Seek_Ex_Fiches / libfiche : %s" % regle(js, "MCHK09")
    if niveau == "error":
        assert js.get("valid") is False, \
            "une erreur doit invalider le fichier : %s" % str(js)[:200]


@cas("2. une mention n'est pas un usage : commentaire, chaine, champ d'un record")
def cas2():
    code, js, err = valider(FANTOME)
    fautes = {(c.get("fonction"), c.get("parametre")) for c in regle(js, "MCHK09")}
    # Seek_* ne cite libfiche que dans un commentaire ; Res_*_Share ne l'ecrit que comme
    # champ du record (`ex_fiche.libfiche`) et dans une chaine : aucun n'est un usage.
    # SeekAndLoad_* l'utilise (cle de cache), Load_* le transmet, Res_*_Lock et
    # Res_*_UnLock l'affectent : ce sont des usages, pas de MCHK09 pour eux.
    assert fautes == {("Seek_Ex_Fiches", "libfiche"),
                      ("Res_ex_fiche_Share", "libfiche")}, fautes


# --- un dictionnaire comme le produit le generateur de blocs du plugin : la lettre de
# l'index derive de son NOM (`Index_Code` -> C, `Index_Activite` -> A). La vraie cle est
# `Index_Code` ; une regle « lettre A » prend `Index_Activite`.
DICO_OUTIL = r"""
[INDEX]
Nom=Index_Code,Par code,1
CLE=RtlFamRglt,C,Ce1,2,A,o,1,n
[CHAMPS]
Nom=Dos,1,0,
Nom=RgltFam,9,0,
[/CHAMPS]
[/INDEX]
[INDEX]
Nom=Index_Activite,Par activite,1
CLE=RtlFamRglt,A,Ce1,2,A,n,1,n
[CHAMPS]
Nom=Dos,1,0,
Nom=Activite,9,0,
[/CHAMPS]
[/INDEX]
[INDEXL]
Nom=RtlFamRglt,RtlFamRglt,Index_Code,0
Nom=RtlFamRglt,RtlFamRglt,Index_Activite,0
[/INDEXL]
"""

# --- un index de surcharge : lettre a espace, nom logique porte par `Alias=` ---------
DICO_ALIAS = r"""
[INDEX]
Nom=IdxSurcharge,Fiches par code,1
CLE=ExBaseFiche, ,CeBin,2,1,o,4,n
Alias=Idx_Fiche_Code
[CHAMPS]
Nom=Dos,1,0,
Nom=CeBin,9,0,
Nom=CodeFiche,10,0,
[/CHAMPS]
[/INDEX]
[INDEXL]
Nom=ExBaseFiche,Ex_Fiche,Idx_Fiche_Code,0
[/INDEXL]
"""

# --- les formes de DIVA legitimes que MCHK09 ne doit pas prendre pour des non-usages --
MCHK_FORMES = r"""
Define CleSeek = [ ucodeMacro ]
;*
Public Function Int Seek_Spe_Macro(&Spe_Macro, ucodeMacro)
Declaration_Spe_Macro
1 ucodeMacro >EXFDD.dhsd CodeFiche
Beginf
	Spe_Macro.Where.PK(CleSeek)
	FReturn( A5_Select_recordSql(Spe_Macro) )
Endf
;*
Public Function Int Seek_Spe_MacroNonEmployee(&Spe_Macro, ucodeSansMacro)
Declaration_Spe_Macro
1 ucodeSansMacro >EXFDD.dhsd CodeFiche
Beginf
	Spe_Macro.Where.PK(CleAutre)
	FReturn( A5_Select_recordSql(Spe_Macro) )
Endf
;*
Public Procedure Load_Spe_Defauts(UcodeProc)
1 UcodeProc >EXFDD.dhsd CodeFiche
Beginp
	SpeDefaut.CodeFiche = UcodeProc
Endp
;*
Public function char Get_spe_defaut_Record
;retourne le record entier
beginf
	FReturn(RS_Spe_Defaut.spe_defaut)
endf
;*
Public Procedure Load_Spe_Oublie(UcodeOublie)
1 UcodeOublie >EXFDD.dhsd CodeFiche
Beginp
	SpeDefaut.Init()
Endp
;*
Public Function Int Seek_Spe_Chemin(&Spe_Chemin, ucodeChemin)
Declaration_Spe_Chemin
1 ucodeChemin >EXFDD.dhsd CodeFiche
Beginf
	; export vers un dossier partage \
	Spe_Chemin.Where.PK(ucodeChemin)
	FReturn( A5_Select_recordSql(Spe_Chemin) )
Endf
;*
public function int Res_SPE_PIECE_Lock_FullPiNo(ticod, FullPiNo, err, f)
1		ticod			>EXFDD.dhsd	TICOD
1		FullPiNo		>EXFDD.dhsd	FullPINO
2		PrefPiNo		>EXFDD.dhsd	PrefPiNo
2		PiNo			>EXFDD.dhsd	PiNo
1		err						5,0 = C_MsgErr_Res_Generique
1		f							N	= 0
beginf
	freturn(Res_SPE_PIECE_Lock(ticod, PrefPino, PiNo, err, f))
endf
;*
public function int Res_SPE_PIECE_Share_FullPiNo(ticod, FullPiNo)
1		ticod			>EXFDD.dhsd	TICOD
1		FullPiNo		>EXFDD.dhsd	FullPINO
2		PrefPiNo		>EXFDD.dhsd	PrefPiNo
2		PiNo			>EXFDD.dhsd	PiNo
beginf
	freturn(Res_SPE_PIECE_Share(ticod))
endf
;*
Public Function Int Seek_Spe_Casse(&Spe_Casse, UCODECASSE)
Declaration_Spe_Casse
1 UCODECASSE >EXFDD.dhsd CodeFiche
Beginf
	Spe_Casse.Where.PK(ucodecasse)
	FReturn( A5_Select_recordSql(Spe_Casse) )
Endf
;*
Public Function Int Seek_Spe_Coupee(&Spe_Coupee, ucodeCoupe, \
                                     suffixeInutile)
Declaration_Spe_Coupee
1 ucodeCoupe >EXFDD.dhsd CodeFiche
1 suffixeInutile A 3
Beginf
	Spe_Coupee.Where.PK(ucodeCoupe, \
	                    ' ')
	FReturn( A5_Select_recordSql(Spe_Coupee) )
Endf
;*
Public Function Int Res_SPE_DEPART_UnLock(Siret, Departcod)
1 		Siret 			>EXFDD.dhsd	Siret
1		Departcod		>EXFDD.dhsd	Departcod
Record EXFDD.dhsd SPE_DEPART SPE_DEPART
Beginf
	SPE_DEPART.Siret = Siret
	SPE_DEPART.Siret = Siret
	FReturn(Reservation_SPE_DEPART_UnLock(SPE_DEPART))
Endf
"""

# --- casse des champs pour MCHK08 : un parametre type en minuscules sur un champ de
# la cle, un autre en MAJUSCULES sur un champ hors cle ----------------------------
MCHK_CASSE_DICO = r"""
;*
Public function int Load_EX_FICHE(ucode, lib, allcolumns)
1     ucode             >EXFDD.dhsd codefiche
1     lib               >EXFDD.dhsd LIBFICHE
1     allcolumns     1,0 = false
beginf
	FReturn(SeekAndLoad_EX_FICHE(RS_X, ucode, lib, allcolumns))
endf
"""

# --- un corps que rien ne ferme : le fichier en cours d'edition (ou tronque) -------
# `Seek_Spe_SansFin` n'a pas son `Endf`. Si le balayage du corps ne s'arretait qu'a un
# `endf`/`endp`, il avalerait la fonction SUIVANTE et lui prendrait ses lignes : le
# parametre passerait pour employe (il l'est, mais par une AUTRE fonction), et la
# fonction suivante ne serait jamais analysee.
MCHK_SANS_FIN = r"""
;*
Public Function Int Seek_Spe_SansFin(&Spe_SansFin, ucodeSansFin)
Declaration_Spe_SansFin
1 ucodeSansFin >EXFDD.dhsd CodeFiche
Beginf
	FReturn( A5_Select_recordSql(Spe_SansFin) )
;* le Endf manque : fichier en cours d'edition
;*
Public Function Int Seek_Spe_Apres(&Spe_Apres, ucodeApres)
Declaration_Spe_Apres
1 ucodeApres >EXFDD.dhsd CodeFiche
Beginf
	Spe_Apres.Where.PK(ucodeSansFin)
	FReturn( A5_Select_recordSql(ucodeApres) )
Endf
"""

FORMES = ecrire_diva("extmchkex_formes.dhsp", MCHK_FORMES)
SANS_FIN = ecrire_diva("extmchkex_sansfin.dhsp", MCHK_SANS_FIN)
CASSE_DICO = ecrire_diva("extmchkex_cassedico.dhsp", MCHK_CASSE_DICO)
DHSD_OUTIL = ecrire_diva("rtlfdd_outil.dhsd", DICO_OUTIL)
DHSD_ALIAS = ecrire_diva("exfddu_alias.dhsd", DICO_ALIAS)


def mchk09(js):
    return {(c.get("fonction"), c.get("parametre")) for c in regle(js, "MCHK09")}


@cas("3. avec le dictionnaire et l'index DESIGNE : le champ hors cle est un WARNING, qui nomme les fonctions")
def cas3():
    code, js, err = valider(FANTOME, "--dhsd", DHSD, "--table", "Ex_Fiche",
                            "--index", "Index_A")
    # Code de retour : 1 des que le rapport porte une erreur (#1003), 0 sinon -- jamais 2.
    assert js is not None and code == (0 if js.get("valid") else 1), "code=%s %s" % (code, err[:300])
    hors = regle(js, "MCHK08")
    assert len(hors) == 1 and hors[0]["severity"] == "warning", hors
    assert hors[0].get("champ") == "LibFiche", hors[0]
    # Give_* porte aussi le parametre, mais n'est pas une des quatre familles controlees :
    # il appelle Load_*, qui l'est -- le defaut est vu en amont de la chaine.
    assert hors[0].get("fonctions") == [
        "Seek_Ex_Fiches", "SeekAndLoad_EX_FICHE", "Load_EX_FICHE",
        "Res_ex_fiche_Lock", "Res_ex_fiche_Share",
        "Res_ex_fiche_UnLock"], hors[0].get("fonctions")
    assert "CodeFiche" in hors[0]["message"] and "Index_A" in hors[0]["message"], \
        hors[0]["message"]


@cas("4. la cle est l'index DESIGNE -- pas l'union des index de la table")
def cas4():
    code, js, err = valider(FANTOME, "--dhsd", DHSD, "--table", "Ex_Fiche",
                            "--index", "Index_A")
    cle = (js or {}).get("cle_primaire") or {}
    assert cle.get("index") == "Index_A", cle
    assert [c.lower() for c in cle.get("champs", [])] == ["dos", "cebin", "codefiche"], cle
    # l'index secondaire porte LibFiche : s'il comptait, MCHK08 se tairait
    assert regle(js, "MCHK08"), "MCHK08 absent : l'index secondaire a ete pris pour la cle"


@cas("4b. sans --index, rien n'est devine : ni la lettre A, ni l'index seul de la table")
def cas4b():
    code, js, err = valider(FANTOME, "--dhsd", DHSD, "--table", "Ex_Fiche")
    nv = " ".join((js or {}).get("non_verifie") or [])
    assert not regle(js, "MCHK08") and "cle_primaire" not in (js or {}), str(js)[:300]
    assert "--index" in nv and "Index_A" in nv and "Index_B" in nv, \
        "la sortie doit nommer --index et les index de la table : %r" % nv
    # la table soeur n'a QU'UN index : il n'est pas pris pour autant
    code2, js2, err2 = valider(SOEUR, "--dhsd", DHSD, "--table", "Ex_Voisine")
    nv2 = " ".join((js2 or {}).get("non_verifie") or [])
    assert "cle_primaire" not in (js2 or {}) and "--index" in nv2, str(js2)[:300]


@cas("5. temoin : l'entite soeur, sans parametre hors cle, ne remonte rien")
def cas5():
    code, js, err = valider(SOEUR, "--dhsd", DHSD, "--table", "Ex_Voisine",
                            "--index", "Index_A")
    assert js is not None, err[:200]
    assert not regle(js, "MCHK08") and not regle(js, "MCHK09"), \
        [c for c in js.get("checks", []) if c.get("rule") in ("MCHK08", "MCHK09")]
    assert ((js.get("cle_primaire") or {}).get("champs") or []) == ["Dos", "CodeVoisine"], \
        js.get("cle_primaire")


@cas("6. le Module Check GENERE par le skill ne declenche ni MCHK08 ni MCHK09")
def cas6():
    sortie = os.path.join(TMP, "rttmchkrtlfamrglt.dhsp")
    r = subprocess.run([sys.executable, GENERATEUR, "--params", "--domaine", "Retail",
                        "--entite", "FamRglt", "--table", "RtlFamRglt", "--champ-cle",
                        "RgltFam", "--description", "Famille de reglement", "--ce", "Ce1,5",
                        "--msg-non-trouve", "9001", "--output", sortie], capture_output=True, cwd=SCRIPTS)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[:300]
    dico = ecrire_diva("rtlfdd.dhsd",
                       "[INDEX]\nNom=Index_A,Par code,1\nCLE=RtlFamRglt,A,Ce1,2,1,o,1,n\n"
                       "[CHAMPS]\nNom=Dos,1,0,\nNom=RgltFam,9,0,\n[/CHAMPS]\n[/INDEX]\n"
                       "[INDEXL]\nNom=RtlFamRglt,RtlFamRglt,Index_A,0\n[/INDEXL]\n")
    code, js, err = valider(sortie, "--dhsd", dico, "--table", "RtlFamRglt",
                            "--index", "Index_A")
    assert js is not None, err[:200]
    faux = [c for c in js.get("checks", []) if c.get("rule") in ("MCHK08", "MCHK09")]
    assert not faux, "faux positif sur le template du skill : %s" % faux
    assert (js.get("cle_primaire") or {}).get("index") == "Index_A", js.get("cle_primaire")


@cas("6b. un dictionnaire comme le produit le generateur de blocs : aucune devinette, aucun faux positif")
def cas6b():
    sortie = os.path.join(TMP, "rttmchkrtlfamrglt_outil.dhsp")
    r = subprocess.run([sys.executable, GENERATEUR, "--params", "--domaine", "Retail",
                        "--entite", "FamRglt", "--table", "RtlFamRglt", "--champ-cle",
                        "RgltFam", "--description", "Famille de reglement", "--ce", "Ce1,5",
                        "--msg-non-trouve", "9001", "--output", sortie], capture_output=True, cwd=SCRIPTS)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[:300]
    # L'ancienne regle prenait `Index_Activite` (lettre A) et levait MCHK08 sur le vrai
    # champ cle, dans 7 fonctions, avec `non_verifie: []`.
    code, js, err = valider(sortie, "--dhsd", DHSD_OUTIL, "--table", "RtlFamRglt")
    assert not regle(js, "MCHK08") and "cle_primaire" not in (js or {}), str(js)[:300]
    assert "--index" in " ".join((js or {}).get("non_verifie") or []), js.get("non_verifie")
    code2, js2, err2 = valider(sortie, "--dhsd", DHSD_OUTIL, "--table", "RtlFamRglt",
                               "--index", "Index_Code")
    assert not regle(js2, "MCHK08") and \
        (js2.get("cle_primaire") or {}).get("index") == "Index_Code", str(js2)[:300]


@cas("7. sans --dhsd, la sortie DIT que la cle n'a pas ete confrontee")
def cas7():
    code, js, err = valider(SOEUR)
    nv = " ".join((js or {}).get("non_verifie") or [])
    assert "MCHK08" in nv and "--dhsd" in nv, "non_verifie = %r" % nv
    assert not regle(js, "MCHK08"), "MCHK08 emis sans dictionnaire"


@cas("8. table absente du dictionnaire fourni : dit, pas devine, pas de plantage")
def cas8():
    code, js, err = valider(FANTOME, "--dhsd", DHSD, "--table", "SPE_Inconnue",
                            "--index", "Index_A")
    assert js is not None and code == (0 if js.get("valid") else 1), "code=%s %s" % (code, err[:200])
    nv = " ".join(js.get("non_verifie") or [])
    assert "SPE_Inconnue" in nv and not regle(js, "MCHK08"), nv


@cas("9. --index qui ne designe aucun index de la table : dit ; un index designe est pris tel quel")
def cas9():
    code, js, err = valider(FANTOME, "--dhsd", DHSD_AMBIGU, "--table", "Ex_Fiche",
                            "--index", "Idx_Inexistant")
    nv = " ".join((js or {}).get("non_verifie") or [])
    assert "Idx_Inexistant" in nv and "Idx_Code" in nv and not regle(js, "MCHK08"), nv
    code2, js2, err2 = valider(FANTOME, "--dhsd", DHSD_AMBIGU, "--table", "Ex_Fiche",
                               "--index", "Idx_Code")
    assert regle(js2, "MCHK08") and (js2.get("cle_primaire") or {}).get("index") == "Idx_Code", \
        str(js2)[:300]


@cas("10. un index de surcharge se designe par son `Alias=`")
def cas10():
    code, js, err = valider(FANTOME, "--dhsd", DHSD_ALIAS, "--table", "Ex_Fiche",
                            "--index", "Idx_Fiche_Code")
    cle = (js or {}).get("cle_primaire") or {}
    assert cle.get("index") == "Idx_Fiche_Code" and [c.lower() for c in cle.get("champs", [])] \
        == ["dos", "cebin", "codefiche"], str(js)[:300]
    assert regle(js, "MCHK08"), "la cle designee par l'alias doit etre confrontee"


@cas("11. la table s'identifie sans la casse (token TABLE_MAJUSCULE) ; sans table, c'est dit")
def cas11():
    tokens = os.path.join(TMP, "tokens_maj.json")
    io.open(tokens, "w", encoding="utf-8").write(json.dumps({"TABLE_MAJUSCULE": "EX_FICHE"}))
    code, js, err = valider(FANTOME, "--dhsd", DHSD, "--tokens", tokens, "--index", "Index_A")
    assert (js or {}).get("cle_primaire", {}).get("index") == "Index_A" and regle(js, "MCHK08"), \
        str(js)[:300]
    code2, js2, err2 = valider(FANTOME, "--dhsd", DHSD, "--index", "Index_A")
    nv = " ".join((js2 or {}).get("non_verifie") or [])
    assert "table inconnue" in nv and not regle(js2, "MCHK08"), nv


@cas("12. MCHK08 compare les champs sans la casse")
def cas12():
    code, js, err = valider(CASSE_DICO, "--dhsd", DHSD, "--table", "Ex_Fiche",
                            "--index", "Index_A")
    champs = {c.get("champ") for c in regle(js, "MCHK08")}
    # `codefiche` (minuscules) EST la cle ; `LIBFICHE` (majuscules) n'en est pas
    assert champs == {"LIBFICHE"}, champs


@cas("13. MCHK09 ignore la casse (DIVA ne la distingue pas)")
def cas13():
    code, js, err = valider(FORMES)
    assert ("Seek_Spe_Casse", "UCODECASSE") not in mchk09(js), mchk09(js)


@cas("14. une ligne continuee par `\\` en fin de CODE se recolle : en-tete et corps")
def cas14():
    code, js, err = valider(FORMES)
    fautes = mchk09(js)
    # l'en-tete coupe n'est reconnu que recolle : sans lui, le parametre inutile echappe
    assert ("Seek_Spe_Coupee", "suffixeInutile") in fautes, fautes
    assert ("Seek_Spe_Coupee", "ucodeCoupe") not in fautes, fautes


@cas("15. une procedure (Beginp/Endp) est analysee sur SON corps -- pas celui de la fonction suivante")
def cas15():
    fautes = mchk09(valider(FORMES)[1])
    # elle emploie son parametre, et une fonction sans parentheses la suit
    assert ("Load_Spe_Defauts", "UcodeProc") not in fautes, fautes
    # une procedure de la famille qui n'emploie pas le sien est signalee
    assert ("Load_Spe_Oublie", "UcodeOublie") in fautes, fautes


@cas("16. un parametre employe a travers une macro `Define` est un usage")
def cas16():
    fautes = mchk09(valider(FORMES)[1])
    assert ("Seek_Spe_Macro", "ucodeMacro") not in fautes, fautes
    # temoin : la macro n'est employee que par la premiere fonction
    assert ("Seek_Spe_MacroNonEmployee", "ucodeSansMacro") in fautes, fautes


@cas("17. un commentaire finissant par `\\` ne se continue pas sur la ligne suivante")
def cas17():
    fautes = mchk09(valider(FORMES)[1])
    assert ("Seek_Spe_Chemin", "ucodeChemin") not in fautes, fautes


@cas("18. un parametre employe par ses sous-zones (niveau 2) est un usage")
def cas18():
    fautes = mchk09(valider(FORMES)[1])
    assert ("Res_SPE_PIECE_Lock_FullPiNo", "FullPiNo") not in fautes, fautes
    # temoin : ni le parametre ni ses sous-zones ne sont employes
    assert ("Res_SPE_PIECE_Share_FullPiNo", "FullPiNo") in fautes, fautes


@cas("19. le defaut reel du standard (une cle affectee deux fois, l'autre jamais) reste trouve")
def cas19():
    fautes = mchk09(valider(FORMES)[1])
    assert ("Res_SPE_DEPART_UnLock", "Departcod") in fautes, fautes
    assert ("Res_SPE_DEPART_UnLock", "Siret") not in fautes, fautes


@cas("19b. un corps que rien ne ferme s'arrete a l'en-tete suivant, pas a la fin du fichier")
def cas19b():
    fautes = mchk09(valider(SANS_FIN)[1])
    # sans la garde, `ucodeSansFin` paraitrait employe -- par la fonction d'apres
    assert ("Seek_Spe_SansFin", "ucodeSansFin") in fautes, fautes
    # et la fonction suivante, avalee, ne serait jamais analysee : elle l'est, et son
    # parametre est bien employe (aucun constat pour elle)
    assert not [f for f in fautes if f[0] == "Seek_Spe_Apres"], fautes


@cas("20. le niveau de MCHK09 tient dans UNE constante, et c'est elle qui est emise")
def cas20():
    import ast as _ast
    arbre = _ast.parse(io.open(VALIDATEUR, encoding="utf-8").read())
    constantes = [n for n in arbre.body if isinstance(n, _ast.Assign)
                  and any(isinstance(t, _ast.Name) and t.id == "NIVEAU_MCHK09" for t in n.targets)]
    assert len(constantes) == 1 and isinstance(constantes[0].value, _ast.Constant), \
        "NIVEAU_MCHK09 doit etre une constante unique du module"
    niveau = constantes[0].value.value
    # aucun autre niveau ecrit en dur a cote du code MCHK09
    for n in _ast.walk(arbre):
        if isinstance(n, _ast.Dict):
            cles = {getattr(k, "value", None): v for k, v in zip(n.keys, n.values)}
            if getattr(cles.get("rule"), "value", None) == "MCHK09":
                assert isinstance(cles.get("severity"), _ast.Name) and \
                    cles["severity"].id == "NIVEAU_MCHK09", "MCHK09 : niveau ecrit en dur"
    emis = {c["severity"] for c in regle(valider(FORMES)[1], "MCHK09")}
    assert emis == {niveau}, (emis, niveau)


@cas("20b. MCHK09 reste un AVERTISSEMENT, jamais une erreur")
def cas20b():
    # Un parametre inutilise suit souvent une convention de signature du standard (79
    # signalements dans 48 des 1 264 Module Check livres) : en erreur, le validateur
    # refuserait du code conforme. Le niveau est une decision ; ce cas la garde.
    assert niveau_mchk09() == "warning", niveau_mchk09()


@cas("21. les pages et l'eval disent le MEME niveau de MCHK09 que la constante")
def cas21():
    # Le niveau se change en un point : les cas 1 a 20 suivent la constante, pas les pages. Sans
    # ce cas, basculer la constante laisserait le tableau du SKILL.md, la page des anti-patterns
    # et l'eval affirmer l'ancien niveau -- une regle vraie dans le code et fausse dans la page.
    niveau = niveau_mchk09()
    lu = lambda *p: io.open(os.path.join(SKILL, *p), encoding="utf-8").read()
    ligne_skill = [l for l in lu("SKILL.md").splitlines() if l.startswith("| MCHK09 |")]
    assert len(ligne_skill) == 1, ligne_skill
    assert ligne_skill[0].split("|")[2].strip() == niveau, \
        "SKILL.md dit %r, la constante %r" % (ligne_skill[0].split("|")[2].strip(), niveau)
    page = lu("reference", "mchk-anti-patterns.md")
    lignes = [l for l in page.splitlines() if l.startswith("| MCHK09 |")]
    assert len(lignes) == 1, lignes
    assert lignes[0].split("|")[2].replace("*", "").strip() == niveau, lignes[0][:60]
    titre = [l for l in page.splitlines() if l.startswith("### MCHK09")]
    assert len(titre) == 1 and ("(%s)" % {"error": "ERREUR", "warning": "WARNING"}[niveau]) in titre[0], titre
    assert ("MCHK09 (%s)" % niveau) in lu("evals.json"), "l'eval ne dit pas MCHK09 (%s)" % niveau
    return "niveau %r partout" % niveau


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
                print("         %s" % str(e)[:400])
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
