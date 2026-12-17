#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""audit_champs_obligatoires.py -- un champ obligatoire dans l'objet metier, sans halo a l'ecran (#693).

Le partenaire a audite ses tables a la main : des champs obligatoires a l'import (objet metier)
etaient saisissables a l'ecran sans `obligatoire=oui`. Decision : l'ecran ne les refuse vides que si
le zoom appelle le controle global de l'objet metier (`Check_<E>`) -- il ne manque alors que le halo ;
sans cet appel, les controles de l'objet metier ne sont pas lances (cas 12 a 14). Un obligatoire sous
condition est signale a part, a verifier (#652, decision : cas 11 ; la condition se lit instruction par
instruction : cas 15 a 18). L'inverse est une liberte de
l'ecran (decision) : muet.
Et le gabarit de masque du skill est aligne sur l'objet metier genere (decision) : son libelle
porte `obligatoire=oui`.

Fixtures fabriquees (noms neutres), ISO-8859-1 + CRLF ; le script est lance par son CLI.

Lancer :
    py manipulating-dhsf-screens/tests/test_audit_obligatoires.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
AUDIT = os.path.join(SKILL, "scripts", "audit_champs_obligatoires.py")
GABARIT = os.path.join(SKILL, "templates", "template_zoom_sql.dhsf")

OBJET_METIER = [
    'OverWrittenBy "ZZUMCHKZZTAB.dhop"',
    "public procedure Get_ZZTAB_FieldProperties(FieldCod,&ExtProp)",
    "beginP",
    "\tSwitchString FieldCod",
    "\t\tcase 'DOS'   | ExtProp.FieldIsKey = true | ExtProp.FieldIsMandatory = true",
    "\t\tcase 'CODE'  | ExtProp.FieldIsKey = true | ExtProp.FieldIsMandatory = true",
    "\t\tcase 'LIB'                               | ExtProp.FieldIsMandatory = true",
    "\t\tcase 'ACTIF'                             | ExtProp.FieldIsMandatory = true",
    "\t\tcase 'NOTE'                              | ExtProp.FieldIsMandatory = false",
    "\tEndSwitch",
    "endP",
]
ZOOM = [
    "Module  'ZZTMCHKZZTAB.dhop'",
    'Public RecordSql "zzrstab.dhoq" ZzTab ZzTab',
    'Public RecordSql "zzrstab.dhoq" ZzTab ZzTab_Sel',
]
OBJET_METIER_CONDITION = OBJET_METIER[:-2] + [        # #652 : QTE obligatoire pour une partie des fiches
    "\t\tcase 'QTE'",
    "\t\t\tIf ZzTab.TypeLigne = 2           | ExtProp.FieldIsMandatory = true",
    "\t\t\tEndIf",
] + OBJET_METIER[-2:]
OBJET_METIER_IF_UNE_LIGNE = OBJET_METIER[:-2] + [     # If ... EndIf ecrit sur UNE ligne : il ouvre et ferme
    "\t\tcase 'QTE'",
    "\t\t\tIf ZzTab.TypeLigne = 2 | ExtProp.FieldIsMandatory = true | EndIf",
    "\t\tcase 'REF'",
    "\t\t\tIf ZzTab.TypeLigne = 2 | ExtProp.FieldRank = 2 | EndIf",
    "\t\t\tExtProp.FieldIsMandatory = true",
] + OBJET_METIER[-2:]
OBJET_METIER_APRES_ENDIF = OBJET_METIER[:-2] + [      # un If ferme, puis un obligatoire sans condition, meme case
    "\t\tcase 'REF'",
    "\t\t\tIf ZzTab.TypeLigne = 2 | ExtProp.FieldRank = 2",
    "\t\t\tEndIf",
    "\t\t\tExtProp.FieldIsMandatory = true",
] + OBJET_METIER[-2:]
OBJET_METIER_SWITCH_SOUS_IF = [                        # tout le switch sous un If : pas une condition du case
    'OverWrittenBy "ZZUMCHKZZTAB.dhop"',
    "public procedure Get_ZZTAB_FieldProperties(FieldCod,&ExtProp)",
    "beginP",
    "\tIf ZzTab.Actif = 2",
    "\t\tSwitchString FieldCod",
    "\t\t\tcase 'LIB'                               | ExtProp.FieldIsMandatory = true",
    "\t\tEndSwitch",
    "\tEndIf",
    "endP",
]
OBJET_METIER_CONDITION_SEULE = [                       # aucun obligatoire sans condition : l'entite est comparee
    'OverWrittenBy "ZZUMCHKZZTAB.dhop"',
    "public procedure Get_ZZTAB_FieldProperties(FieldCod,&ExtProp)",
    "beginP",
    "\tSwitchString FieldCod",
    "\t\tcase 'QTE'",
    "\t\t\tIf ZzTab.TypeLigne = 2           | ExtProp.FieldIsMandatory = true",
    "\t\t\tEndIf",
    "\tEndSwitch",
    "endP",
]

ZOOM_AVEC_CONTROLE = ZOOM + [             # le zoom appelle le controle global de l'objet metier
    "Public Procedure ZoomAvantWrite",
    "BeginP",
    "\tret = Check_ZZTAB(ZzTab)",
    "EndP",
]
ZOOM_CONTROLE_EN_COMMENTAIRE = ZOOM + [   # un appel en commentaire n'est pas un appel
    "Public Procedure ZoomAvantWrite",
    "BeginP",
    "\t; ret = Check_ZZTAB(ZzTab)",
    "\tret = 0     ; Check_ZZTAB(ZzTab)",
    "EndP",
]
ZOOM_SANS_GUILLEMETS = [                  # le standard ecrit aussi ces deux lignes sans guillemets
    "module\tZZTMCHKZZTAB.dhop",
    "Public recordSQL zzrstab.dhoq  ZzTab ZzTab",
    "Public recordSQL zzrstab.dhoq  ZzTab ZzTab_Sel",
]
ZOOM_FORME_DU_MANUEL = [                  # « Public RecordSql gtrsart.dhoq Article » : un seul nom
    "Module 'ZZTMCHKZZTAB.dhop'",
    "Public RecordSql 'zzrstab.dhoq' ZzTab",
    "Public RecordSql 'zzrstab.dhoq' ZzTab ZzTab_Sel",
]
ZOOM_SELECTION_SEULE = [                  # le type n'est declare que par son instance de selection
    "Module 'ZZTMCHKZZTAB.dhop'",
    "Public RecordSql 'zzrstab.dhoq' ZzTab ZzTab_Sel",
]


def objet(type_, champ, obligatoire=False):
    lignes = [" [%s]" % type_, "  [presentation]", "   position=10,10", "  [description]",
              "   donnee=zztab,%s,zztab" % champ]
    return lignes + (["  [param_saisie]", "   obligatoire=oui"] if obligatoire else [])


MASQUE = (["xwin-masque 2.0", "[masque]", "[page]"]
          + objet("champ", "code", obligatoire=True)          # obligatoire des deux cotes : muet
          + objet("champ", "lib")                             # obligatoire cote objet metier seul
          + objet("case_a_cocher", "actif")                   # une case porte toujours une valeur
          + objet("champ", "note", obligatoire=True)          # obligatoire a l'ecran seul (inverse)
          + ["[diva_base]", "[diva]"])                        # DOS : absent du masque

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def ecrire(rep, nom, lignes):
    with open(os.path.join(rep, nom), "wb") as f:
        f.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))


_RAPPORT = {}


def auditer(*options, zoom=ZOOM, objet_metier=OBJET_METIER, masque=None):
    """Le rapport de l'audit sur les trois fichiers fabriques (une fois par jeu de fichiers et d'options)."""
    masque = MASQUE if masque is None else masque
    cle = (options, tuple(zoom), tuple(objet_metier), tuple(masque))
    if cle not in _RAPPORT:
        d = tempfile.mkdtemp(prefix="audit693_")
        try:
            ecrire(d, "zztmchkzztab.dhsp", objet_metier)
            ecrire(d, "zztzzztab_sql.dhsp", zoom)
            ecrire(d, "zzezzztab_sql.dhsf", masque)
            r = subprocess.run([sys.executable, AUDIT, "--sources", d, *options], capture_output=True,
                               env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
            _RAPPORT[cle] = (r.returncode, r.stdout.decode("utf-8", "replace"))
        finally:
            shutil.rmtree(d, ignore_errors=True)
    return _RAPPORT[cle]


def constats():
    rc, sortie = auditer()
    return rc, json.loads(sortie).get("constats", [])


@cas("1. #693 -- LIB obligatoire dans l'objet metier, saisissable sans obligatoire=oui : signale comme halo manquant")
def cas1():
    _, cs = constats()
    lib = [c for c in cs if c["champ"] == "LIB"]
    assert lib and "halo" in lib[0]["verdict"] and lib[0]["masque"] == "zzezzztab_sql.dhsf", cs
    return "LIB, masque zzezzztab_sql.dhsf"


@cas("2. decision -- l'inverse (NOTE, obligatoire a l'ecran seulement) n'est pas signale")
def cas2():
    _, cs = constats()
    assert "NOTE" not in [c["champ"] for c in cs], cs


@cas("3. une case a cocher (ACTIF) n'est pas comparee : elle porte toujours une valeur")
def cas3():
    _, cs = constats()
    assert "ACTIF" not in [c["champ"] for c in cs], cs


@cas("4. un champ absent du masque (DOS) n'est pas signale")
def cas4():
    _, cs = constats()
    assert "DOS" not in [c["champ"] for c in cs], cs


@cas("5. constats exacts : LIB seul, et un audit sort en 0")
def cas5():
    rc, cs = constats()
    assert sorted(c["champ"] for c in cs) == ["LIB"] and rc == 0, (rc, cs)


@cas("6. --format texte rend le tableau entite / champ")
def cas6():
    _, texte = auditer("--format", "texte")
    assert "| ZZTAB | LIB |" in texte, texte[:300]


@cas("7. decision -- le gabarit de zoom marque le libelle de la fiche obligatoire=oui, comme la cle")
def cas7():
    gabarit = open(GABARIT, "rb").read().decode("iso-8859-1")
    lib = re.search(r"donnee=mavue,lib,mavue\r\n((?:  .*\r\n)*?)  \[touches\]", gabarit)
    assert lib and "obligatoire=oui" in lib.group(1), lib.group(1) if lib else "bloc libelle introuvable"
    assert re.search(r"donnee=mavue,codecle,mavue\r\n  \[param_saisie\]\r\n   obligatoire=oui", gabarit), \
        "la cle a perdu son obligatoire=oui"


@cas("8. un zoom qui ecrit Module et RecordSql sans guillemets, comme le standard : apparie, LIB signale")
def cas8():
    _, sortie = auditer(zoom=ZOOM_SANS_GUILLEMETS)
    cs = json.loads(sortie).get("constats", [])
    assert sorted(c["champ"] for c in cs) == ["LIB"], cs


@cas("9. la forme du manuel des zooms SQL, un seul nom apres le fichier (le nom vaut instance) : apparie, LIB signale")
def cas9():
    _, sortie = auditer(zoom=ZOOM_FORME_DU_MANUEL)
    cs = json.loads(sortie).get("constats", [])
    assert sorted(c["champ"] for c in cs) == ["LIB"], cs


@cas("10. une instance de selection (`_Sel`) seule ne declare pas l'enregistrement du masque : rien n'est compare")
def cas10():
    _, sortie = auditer(zoom=ZOOM_SELECTION_SEULE)
    rapport = json.loads(sortie)
    assert not rapport.get("constats") and rapport["resume"]["couples_compares"] == 0, rapport


MASQUE_AVEC_QTE = MASQUE[:-2] + objet("champ", "qte") + MASQUE[-2:]   # QTE saisissable, sans halo


@cas("11. #652 -- QTE obligatoire sous condition (sous un If du case), saisissable sans halo : un constat a "
     "part, a verifier, jamais compte comme halo manquant ; LIB reste signale")
def cas11():
    _, sortie = auditer(objet_metier=OBJET_METIER_CONDITION, masque=MASQUE_AVEC_QTE)
    rapport = json.loads(sortie)
    cs = {c["champ"]: c for c in rapport.get("constats", [])}
    assert "QTE" in cs and cs["QTE"].get("condition") is True, cs
    v = cs["QTE"]["verdict"]
    for attendu in ("obligatoire sous condition", "a verifier", "oubli possible", "AN_HALO_CHAMP_OBLIGATOIRE",
                    "jamais par obligatoire=oui"):
        assert attendu in v, "verdict de QTE -- absent : %s -- %s" % (attendu, v)
    assert "halo manquant" not in v, v
    assert "LIB" in cs and cs["LIB"].get("condition") is False, cs
    assert rapport["resume"].get("sous_condition") == 1, rapport["resume"]
    _, texte = auditer("--format", "texte", objet_metier=OBJET_METIER_CONDITION, masque=MASQUE_AVEC_QTE)
    assert "1 halo(s) manquant(s) ;" in texte and "sous condition, a verifier (oubli possible) : 1" in texte, texte
    # Le resume ne compte parmi les « sans appel » que le halo manquant (LIB), pas le conditionnel (QTE).
    assert rapport["resume"].get("sans_appel_controle") == 1, rapport["resume"]
    # La sortie texte : la colonne « Constat » et ce qu'elle dit de chaque ligne.
    lignes = texte.splitlines()
    assert "| Entite | Champ | Cle | Masque | Page(s) | Constat |" in lignes, lignes[:2]
    assert "| ZZTAB | LIB | non | zzezzztab_sql.dhsf | 1 | halo manquant, sans appel a Check_ |" in lignes, lignes
    assert "| ZZTAB | QTE | non | zzezzztab_sql.dhsf | 1 | sous condition, a verifier |" in lignes, lignes
    assert "Dont sans appel direct a Check_<E> dans le zoom (le champ vide passe) : 1" in lignes, lignes
    return "QTE a verifier, LIB halo manquant"


@cas("12. Decision -- sans appel au controle global de l'objet metier, l'ecran ne refuse pas "
     "le champ vide : le constat le dit")
def cas12():
    _, cs = constats()
    lib = [c for c in cs if c["champ"] == "LIB"]
    assert lib and lib[0].get("appel_controle") is False, cs
    v = lib[0]["verdict"]
    for attendu in ("aucun appel direct a Check_ZZTAB dans le zoom", "ne sont pas lances",
                    "ne refuse pas le champ vide", "un appel indirect n'est pas vu"):
        assert attendu in v, "absent : %s -- %s" % (attendu, v)
    return "LIB : sans appel, le vide passe"


@cas("13. Decision -- le zoom appelle Check_<E> dans ZoomAvantWrite : il ne manque que le "
     "halo (verdict d'avant inchange)")
def cas13():
    _, sortie = auditer(zoom=ZOOM_AVEC_CONTROLE)
    rapport = json.loads(sortie)
    lib = [c for c in rapport.get("constats", []) if c["champ"] == "LIB"]
    assert lib and lib[0].get("appel_controle") is True, rapport
    assert lib[0]["verdict"] == ("halo manquant : obligatoire dans l'objet metier, saisissable a l'ecran "
                                 "sans obligatoire=oui"), lib[0]["verdict"]
    assert rapport["resume"].get("sans_appel_controle") == 0, rapport["resume"]
    return "appel vu, halo manquant"


@cas("14. Un Check_<E>( ecrit en commentaire (ligne ou fin de ligne apres `;`) n'est pas un appel")
def cas14():
    _, sortie = auditer(zoom=ZOOM_CONTROLE_EN_COMMENTAIRE)
    rapport = json.loads(sortie)
    lib = [c for c in rapport.get("constats", []) if c["champ"] == "LIB"]
    assert lib and lib[0].get("appel_controle") is False, rapport
    assert rapport["resume"].get("sans_appel_controle") == 1, rapport["resume"]
    return "commentaire ignore"


MASQUE_AVEC_REF = MASQUE[:-2] + objet("champ", "ref") + MASQUE[-2:]   # REF saisissable, sans halo
MASQUE_QTE_REF = MASQUE_AVEC_QTE[:-2] + objet("champ", "ref") + MASQUE_AVEC_QTE[-2:]


def classement(objet_metier, masque):
    """{champ: "condition" | "halo"} des constats de l'audit, et le resume."""
    _, sortie = auditer(objet_metier=objet_metier, masque=masque)
    rapport = json.loads(sortie)
    return ({c["champ"]: ("condition" if c.get("condition") else "halo") for c in rapport.get("constats", [])},
            rapport.get("resume", {}))


@cas("15. Un If ... | ... | EndIf ecrit sur UNE ligne ouvre et ferme son niveau : l'obligatoire qu'il porte est "
     "sous condition (« sous un if du case »), celui pose apres lui dans le meme case ne l'est pas")
def cas15():
    cs, _ = classement(OBJET_METIER_IF_UNE_LIGNE, MASQUE_QTE_REF)
    assert cs == {"QTE": "condition", "REF": "halo", "LIB": "halo"}, cs
    return "QTE sous condition, REF et LIB halo manquant"


@cas("16. Un obligatoire pose apres l'EndIf, dans le meme case, n'est pas sous condition")
def cas16():
    cs, _ = classement(OBJET_METIER_APRES_ENDIF, MASQUE_AVEC_REF)
    assert cs.get("REF") == "halo", cs
    return "REF halo manquant"


@cas("17. Un switch tout entier sous un If : la condition n'est pas celle d'un case, LIB reste un halo manquant")
def cas17():
    cs, _ = classement(OBJET_METIER_SWITCH_SOUS_IF, MASQUE)
    assert cs == {"LIB": "halo"}, cs
    return "LIB halo manquant"


@cas("18. Une entite dont les seuls obligatoires sont sous condition est comparee, et son conditionnel signale")
def cas18():
    cs, resume = classement(OBJET_METIER_CONDITION_SEULE, MASQUE_AVEC_QTE)
    assert cs == {"QTE": "condition"} and resume.get("couples_compares") == 1, (cs, resume)
    return "QTE sous condition, 1 couple"


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            note = fn()
            print("  OK   %s" % titre)
            if note:
                print("         -> %s" % note)
        except AssertionError as e:
            echecs.append(titre)
            print("  ECHEC %s" % titre)
            print("         %s" % str(e)[:400])
        except Exception as e:
            echecs.append(titre)
            print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:300]))
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
