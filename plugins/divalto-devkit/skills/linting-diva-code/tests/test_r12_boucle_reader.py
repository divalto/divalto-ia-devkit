#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R12 : `Init()` ou recherche sur l'instance d'un Reader, dans sa boucle (#967).

#967 : dans une procedure de surcharge, une instance sert de Reader et, dans la boucle, la MEME
instance est remise a espaces (`Init()`), reconditionnee et relue (`Select()`) pour une recherche
secondaire -- la ligne courante est remplacee, et le lint complet du fichier ne remontait rien sur
ces lignes. Le cas 1 rejoue ce schema (noms neutres) avec son temoin :
la meme recherche sur une instance dediee, comme le faisait la procedure jumelle du partenaire.

Regles gardees ici : une regle de lint pour ce motif (pas pour l'`OR` accumule
puis un `AND` -- #608 : la page explique le piege, le linter ne leve rien) ; ni les conditions
seules ni `GetCount` ne sont signales ; la fenetre est la boucle, pas « entre ReaderOpen et
ReaderClose ». Et la severite : un avertissement, la regle ne sachant pas si la recherche rend une
autre ligne (au standard X.13, son seul constat relit la ligne courante par sa propre cle).

Les fichiers DIVA sont ecrits en ISO-8859-1 + CRLF, dans un repertoire temporaire.

Lancer :
    py linting-diva-code/tests/test_r12_boucle_reader.py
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
SKILL = os.path.dirname(HERE)
LINT = os.path.join(SKILL, "scripts", "lint_diva.py")
PAGE = os.path.join(SKILL, "reference", "rules-recordsql.md")
SOMMAIRE = os.path.join(SKILL, "SKILL.md")

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lint(lignes, *regles):
    """Tous les constats du linter sur un .dhsp fabrique : [(regle, ligne, severite)]."""
    tmp = tempfile.mkdtemp(prefix="lint_r12_")
    try:
        p = os.path.join(tmp, "zztmtraitement.dhsp")
        with open(p, "wb") as f:
            f.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))
        cmd = [sys.executable, "-B", LINT, "--path", p]
        if regles:
            cmd += ["--rules", ",".join(regles)]
        r = subprocess.run(cmd, capture_output=True)
        out = r.stdout.decode("utf-8", "replace")
        js = json.loads(out[out.find("{"):]) if "{" in out else {}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return [(c.get("rule"), c.get("line"), c.get("severity"))
            for cle in ("errors", "warnings", "infos") for c in js.get(cle) or []]


def r12(lignes):
    return sorted(l for regle, l, _ in lint(lignes) if regle == "R12")


def no(lignes, motif):
    """Numero (1-based) de la ligne qui porte `motif` -- unique dans le fichier fabrique."""
    trouvees = [i for i, l in enumerate(lignes, 1) if motif in l]
    assert len(trouvees) == 1, "motif %r : %s" % (motif, trouvees)
    return trouvees[0]


# Schema de #967 : deux instances du meme RecordSql ; le Reader sur Objet_A ; dans la boucle, la
# recherche secondaire par Init(), trois conditions et Select(). Objet_B, declaree, n'est pas citee.
def procedure(instance_recherche):
    x = instance_recherche
    return [
        "Procedure Traiter_Lignes",
        "RecordSql 'zzrsobjet.dhoq' Objet Objet_A",
        "RecordSql 'zzrsobjet.dhoq' Objet Objet_B",
        "1 IdLect L",
        "1 Valeur_Condition S",
        "BeginP",
        "    ZZ_ClearAllCondition(Objet_A, TRUE)",
        "    Objet_A.Init()",
        "    Objet_A.Where.Equal_Statut(1) | Objet_A.Where.Equal_Statut.AddAndCondition(Valeur_Condition)",
        "    Objet_A.Where.AddCondition('Lecture', Valeur_Condition)",
        "    Objet_A.OrderBy.Par_Code()",
        "    ReaderOpen_Objet(Objet_A, IdLect)",
        "    ReaderSelect_Objet(Objet_A, IdLect)",
        "    Do While ReaderNext_Objet(Objet_A, IdLect) = 0",
        "        Valeur_Condition = ' '",
        "        %s.Init()                                      ; recherche secondaire" % x,
        "        %s.Where.Equal_Code(Objet_A.Parent) | %s.Where.Equal_Code.AddAndCondition(Valeur_Condition)" % (x, x),
        "        %s.Where.Equal_Statut(2) | %s.Where.Equal_Statut.AddAndCondition(Valeur_Condition)" % (x, x),
        "        %s.Where.Equal_Type(3) | %s.Where.Equal_Type.AddAndCondition(Valeur_Condition)" % (x, x),
        "        %s.Where.AddCondition('Recherche', Valeur_Condition)" % x,
        "        If %s.Select() <> 0" % x,
        "            Objet_A.Libelle = %s.Libelle" % x,
        "        EndIf",
        "    Wend",
        "    ReaderClose_Objet(Objet_A, IdLect)",
        "EndP",
    ]


@cas("#967 -- Init() et Select() sur l'instance du Reader, dans sa boucle : signales ; temoin "
     "(instance dediee) : rien")
def cas_967():
    fautif, temoin = procedure("Objet_A"), procedure("Objet_B")
    attendu = [no(fautif, "; recherche secondaire"), no(fautif, "If Objet_A.Select()")]
    vu = r12(fautif)
    assert vu == attendu, "fautif : R12 sur %s, attendu %s" % (vu, attendu)
    assert r12(temoin) == [], "temoin : R12 sur %s" % r12(temoin)
    return "fautif : lignes %s ; temoin : aucun constat" % vu


@cas("Decision -- les conditions seules, GetCount, ReaderOpen et ReaderSelect dans la boucle ne sont "
     "pas signales (ReaderSelect rend l'identifiant d'un Reader, page « ReaderSelect »)")
def cas_conditions():
    lignes = [
        "Procedure Compter",
        "RecordSql 'zzrsobjet.dhoq' Objet Objet_A",
        "1 IdLect L",
        "1 IdAutre L",
        "1 Nb 9,0",
        "BeginP",
        "    ReaderSelect_Objet(Objet_A, IdLect)",
        "    Loop ReaderNext_Objet(Objet_A, IdLect) = 0",
        "        Objet_A.Where.Equal_Code(Objet_A.Code) | Objet_A.Where.AddCondition('Equal_Code')",
        "        Nb = Objet_A.GetCount()",
        "        ReaderOpen_Objet(Objet_A, IdAutre)",
        "        ReaderSelect_Objet(Objet_A, IdAutre)",
        "        IdAutre = Objet_A.ReaderSelect(IdAutre)",
        "        IdAutre = Objet_A.DirectReaderSelect(IdAutre)",
        "        GT_PagingReaderSelect_recordSql(Objet_A, IdAutre, 0, 10, Nb)",
        "    EndLoop",
        "EndP",
    ]
    assert r12(lignes) == [], "R12 sur %s" % r12(lignes)
    return "aucun constat"


@cas("Temoin (limite ecrite) -- un second Reader ouvert sur la meme instance dans la boucle : 0 "
     "constat, et la page le range sous « Non vu »")
def cas_second_reader():
    lignes = [
        "Procedure Deux_Readers",
        "RecordSql 'zzrsobjet.dhoq' Objet Objet_A",
        "1 IdLect L",
        "1 IdAutre L",
        "BeginP",
        "    Do While Objet_A.ReaderNext(IdLect)",
        "        IdAutre = Objet_A.ReaderSelect()",
        "        Do While Objet_A.ReaderNext(IdAutre)",
        "            Objet_A.Statut = 0",
        "        Wend",
        "    Wend",
        "    Loop ReaderNext_Objet(Objet_A, IdLect) = 0",
        "        ReaderSelect_Objet(Objet_A, IdAutre)",
        "        If ReaderNext_Objet(Objet_A, IdAutre) = 0",
        "            Objet_A.Statut = 1",
        "        EndIf",
        "    EndLoop",
        "EndP",
    ]
    assert r12(lignes) == [], "R12 sur %s" % r12(lignes)
    texte = io.open(PAGE, encoding="utf-8").read()
    i = texte.find("## R12 --")
    section = " ".join(texte[i:].split()) if i >= 0 else ""
    non_vu = section[section.find("**Non vu**"):section.find("**Un avertissement")]
    assert "**un second Reader ouvert sur la meme instance dans la boucle**" in non_vu, (
        "la limite n'est pas ecrite sous « Non vu » : %s" % non_vu[:300])
    return "aucun constat, limite ecrite"


@cas("Temoin -- une chaine ou un commentaire qui nomme l'appel, dans la boucle : rien")
def cas_chaines():
    lignes = [
        "Procedure Tracer",
        "RecordSql 'zzrsobjet.dhoq' Objet Objet_A",
        "1 IdLect L",
        "1 Msg S",
        "BeginP",
        "    Do While ReaderNext_Objet(Objet_A, IdLect) = 0",
        "        Msg = \"Objet_A.Init() puis Select_Objet(Objet_A)\"",
        "        Msg = 'Objet_A.Select()'                         ; Objet_A.Init()",
        "    Wend",
        "EndP",
    ]
    assert r12(lignes) == [], "R12 sur %s" % r12(lignes)
    return "aucun constat"


@cas("Couverture -- en-tete Loop / Do While (methode), Do seul avec ReaderNext avant le While, "
     "premiere ligne lue avant la boucle, boucle imbriquee, Repeat ... Until ReaderNext")
def cas_formes():
    lignes = [
        "Procedure Formes",
        "RecordSql 'zzrsobjet.dhoq' Objet Objet_A",
        "RecordSql 'zzrsobjet.dhoq' Objet Objet_B",
        "1 IdLect L",
        "1 IdB L",
        "1 Err 2,0",
        "BeginP",
        "    Do While Objet_A.ReaderNext(IdLect)",                       # methode d'instance
        "        Seek_Objet(Objet_A, Objet_B.Code)                ; F1",
        "    Wend",
        "    Do",                                                         # Do seul
        "        Objet_A.Init()                                   ; avant le ReaderNext du tour",
        "        Err = ReaderNext_Objet(Objet_A, IdLect)",
        "    While Err = 0",
        "        Select_Objet(Objet_A)                            ; F2",
        "    Wend",
        "    Err = ReaderNext_Objet(Objet_A, IdLect)",                    # premiere ligne lue avant
        "    Do While Err = 0",
        "        Objet_A.Init()                                   ; F3",
        "        Err = ReaderNext_Objet(Objet_A, IdLect)",
        "    Wend",
        "    Loop ReaderNext_Objet(Objet_A, IdLect) = 0",
        "        ReaderSelect_Objet(Objet_B, IdB)",
        "        Loop ReaderNext_Objet(Objet_B, IdB) = 0",
        "            SeekAndLoad_Objet(Objet_A, Objet_B.Code, false)  ; F4",
        "        EndLoop",
        "    EndLoop",
        "    Repeat",                                                     # page « Repeat - Until »
        "        Select_Objet(Objet_A)                            ; F5",
        "    Until ReaderNext_Objet(Objet_A, IdLect) <> 0",
        "EndP",
    ]
    attendu = sorted(no(lignes, "; F%d" % k) for k in (1, 2, 3, 4, 5))
    vu = r12(lignes)
    assert vu == attendu, "R12 sur %s, attendu %s (l'Init() d'avant le ReaderNext du tour : L%d)" % (
        vu, attendu, no(lignes, "avant le ReaderNext du tour"))
    return "F1 a F5 signales, l'Init() d'avant le ReaderNext du tour ne l'est pas"


@cas("Decision -- un avertissement, pas une erreur ; la relecture par sa propre cle est signalee "
     "aussi (la regle ne sait pas si la ligne change)")
def cas_severite():
    lignes = [
        "Procedure Relire",
        "RecordSql 'zzrsobjet.dhoq' Objet Objet_A",
        "1 IdLect L",
        "BeginP",
        "    Do While ReaderNext_Objet(Objet_A, IdLect) = 0",
        "        If Seek_Objet(Objet_A, Objet_A.Code) = 0",
        "            Objet_A.Statut = 0",
        "        EndIf",
        "    Wend",
        "EndP",
    ]
    vus = [(l, s) for regle, l, s in lint(lignes) if regle == "R12"]
    assert vus == [(6, "warning")], vus
    src = io.open(LINT, encoding="utf-8").read()
    m = re.search(r'"R12":\s*\{"severity":\s*"(\w+)"', src)
    assert m and m.group(1) == "warning", "severite declaree : %s" % (m and m.group(1))
    return "R12 en warning, declaree et emise"


@cas("Decision #608 -- l'OR accumule puis un AND, sans parentheses : le linter ne leve rien")
def cas_608():
    lignes = [
        "Procedure Filtrer",
        "RecordSql 'zzrsobjet.dhoq' Objet Objet_A",
        "1 Valeur_Condition S",
        "BeginP",
        "    ZZ_ClearAllCondition(Objet_A, TRUE)",
        "    Objet_A.Where.Inf_Date(1)     | Objet_A.Where.Inf_Date.AddAndCondition(Valeur_Condition)",
        "    Objet_A.Where.IsNull_Date()   | Objet_A.Where.IsNull_Date.AddOrCondition(Valeur_Condition)",
        "    Objet_A.Where.Equal_Code('A') | Objet_A.Where.Equal_Code.AddAndCondition(Valeur_Condition)",
        "    Objet_A.Where.AddCondition('Filtre', Valeur_Condition)",
        "    If Objet_A.Select() <> 0",
        "        Objet_A.Statut = 0",
        "    EndIf",
        "EndP",
    ]
    constats = lint(lignes)
    assert constats == [], "constats : %s" % constats
    return "aucun constat, toutes regles par defaut"


@cas("Page -- la ligne R12 et sa section disent la severite, ce qui n'est pas signale et ce qui "
     "n'est pas vu")
def cas_page():
    texte = io.open(PAGE, encoding="utf-8").read()
    ligne = next((l for l in texte.splitlines() if l.startswith("| R12 |")), "")
    cellules = [c.strip() for c in ligne.strip("|").split("|")]
    assert len(cellules) == 4 and cellules[1] == "warning", "ligne R12 : %r" % ligne
    i = texte.find("## R12 --")
    assert i >= 0, "section R12 absente"
    section = " ".join(texte[i:].split())
    for attendu in ("**Pas signale** : les conditions seules", "`GetCount`",
                    "`ReaderOpen` et `ReaderSelect`", "« La méthode retourne l'identifiant du Reader. »",
                    "hors chaines et commentaires", "le `Until` d'un `Repeat`",
                    "**La fenetre est la boucle**", "**Non vu** : une recherche faite dans une procedure appelee",
                    "**Un avertissement, pas une erreur**", "857 boucles qui lisent un Reader"):
        assert attendu in section, "absent de la section : %s" % attendu
    assert "ReaderSelect" not in cellules[3], "la ligne de table annonce ReaderSelect signale : %r" % cellules[3]
    sommaire = io.open(SOMMAIRE, encoding="utf-8").read()
    warnings = next((l for l in sommaire.splitlines() if l.startswith("**Warnings**")), "")
    assert re.search(r"\bR12\b", warnings), "R12 absente de la liste Warnings du SKILL.md"
    return "ligne de table, section et liste Warnings"


@cas("Retrait -- la section R12 dit le mecanisme (documentation, exemple du standard), pas le recit du "
     "defaut de #967, qui n'a pas ete reproduit")
def cas_retrait():
    texte = io.open(PAGE, encoding="utf-8").read()
    i = texte.find("## R12 --")
    section = " ".join(texte[i:texte.find("\n## ", i + 5)].split())
    assert "« La méthode Init initialise un RecordSql à espaces. »" in section and "`gttmwea000.dhsp`" in section, \
        "le mecanisme documente ou l'exemple du standard a disparu"
    assert not re.search(r"[Dd]efaut v[eé]cu|procedure jumelle|trouve seulement a la relecture", section), \
        "le recit du defaut de #967, non reproduit, est encore ecrit"
    return "mecanisme garde, recit retire"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            print("  OK   %s\n         -> %s" % (titre, fn()))
        except Exception as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s: %s" % (titre, type(e).__name__, str(e)[:400]))
    print("\nBILAN : %d/%d cas OK" % (len(CAS) - len(echecs), len(CAS)) if not echecs
          else "\nBILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
