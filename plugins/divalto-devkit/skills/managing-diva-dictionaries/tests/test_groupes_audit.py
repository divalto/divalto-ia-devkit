#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Les groupes de champs d'audit : `UserTrace`, `UserInfoCommun`, et `Zonei`.

#754 : un partenaire a cru qu'une table n'avait pas de champs d'audit, parce que ses `[CHAMPS]`
ne portaient pas `UserCrDh` / `UserMoDh` ; ils etaient les sous-champs d'un groupe, declares en
`[CHAMPR]`. Le plugin l'aurait conforte : quatre fichiers livres disaient `UserTrace` absent du
standard (« 0 occurrence X.13 »). Mesure sur les 27 dictionnaires du standard X.13 : **687
tables** portent le groupe `UserTrace` (declare en `[CHAMP]` dans 15 dictionnaires), 150 le
groupe `UserInfoCommun` (`UserCrDh`, `UserMoDh`, `UserCr`, `UserMo`, declare en `[CHAMP]` dans
chacun des 3 dictionnaires qui l'emploient), et **aucune** `Zonei` -- le nom que la page DICT04
et le validateur donnaient au groupe « du socle » n'existe pas au standard X.13. Les pages et le
validateur le disent, sans rien affirmer de plus sur ce nom.

Defauts anciens corriges, chacun garde ici :
- « `UserTrace` : 0 occurrence » (SKILL.md, commentaire du validateur, `creating-diva-entity`,
  `generating-objet-metier`) ;
- le gabarit `[CHAMPS]` de `reference/dhsd-5-zones.md` posait `UserTrace`, alors que le
  generateur pose `UserCrDh` et `UserMoDh` ;
- `Zonei` presente comme le groupe d'audit du socle (page DICT04, SKILL.md, validateur).

Le comportement du validateur ne change pas : `UserTrace` et `Zonei` restent exemptes de
declaration ; `UserInfoCommun`, toujours declare au standard dans le fichier qui l'emploie, n'a
pas besoin de l'etre (le temoin le rejoue).

Lancer :
    py managing-diva-dictionaries/tests/test_groupes_audit.py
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
SKILLS = os.path.dirname(SKILL)
SKILL_MD = os.path.join(SKILL, "SKILL.md")
ZONES = os.path.join(SKILL, "reference", "dhsd-5-zones.md")
ANTI = os.path.join(SKILL, "reference", "dhsd-anti-patterns.md")
VAL = os.path.join(SKILL, "scripts", "validate_dhsd.py")
GEN = os.path.join(SKILL, "scripts", "generate_dhsd_block.py")

# Une ligne qui dit UserTrace absent, obsolete ou a retirer (forme du defaut, quatre fichiers).
ABSENT = re.compile(r"usertrace[^\n]{0,80}?(?:0 occurrence|obsolete|a \*\*retirer\*\*|a retirer|retire 20)"
                    r"|(?:0 occurrence)[^\n]{0,40}?usertrace", re.I)

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(p):
    return io.open(p, encoding="utf-8").read()


def nu(t):
    return re.sub(r"[*`]", "", t)


def bloc(texte, debut):
    """La ligne qui commence par `debut` et ses lignes de suite (jusqu'a une ligne vide, une puce,
    un titre, une table ou un bloc de code), aplatie sur une ligne ; '' si elle n'existe pas."""
    ls = texte.splitlines()
    for i, l in enumerate(ls):
        if l.lstrip().startswith(debut):
            out = [l.strip()]
            for s in ls[i + 1:]:
                st = s.strip()
                if not st or st.startswith(("- ", "#", "|", ">", "```")) or re.match(r"\d+\.\s", st):
                    break
                out.append(st)
            return " ".join(out)
    return ""


@cas("1. defaut ancien (#754) : aucun fichier livre ne dit UserTrace absent du standard -- 687 tables le "
     "portent")
def cas1():
    trouves = []
    for racine, dossiers, fichiers in os.walk(SKILLS):
        dossiers[:] = [d for d in dossiers if d not in ("tests", "__pycache__")]
        for nom in fichiers:
            if nom.endswith((".md", ".py", ".json", ".j2")):
                p = os.path.join(racine, nom)
                for n, l in enumerate(lire(p).splitlines(), 1):
                    if ABSENT.search(l):
                        trouves.append("%s:%d" % (os.path.relpath(p, SKILLS), n))
    # auto-controle : les quatre formes du defaut sont reconnues, la forme corrigee non
    for faux in ("ni `UserTrace` (obsolete, 0 occurrence X.13)", "`UserTrace` a **retirer** (0 occurrence corpus).",
                 "# UserTrace (Nature=28) etait historique, retire 2026-04-17 (0 occurrence X.13)"):
        assert ABSENT.search(faux), "la garde ne reconnait plus : %s" % faux
    assert not ABSENT.search("Le groupe `UserTrace` (Nature=28) n'est pas ajoute : 687 tables le portent.")
    assert not trouves, "UserTrace dit absent : %s" % ", ".join(trouves)
    return "0 ligne, garde eprouvee sur 3 formes"


@cas("2. #754 : le SKILL.md dit que UserTrace et UserInfoCommun sont des groupes, presents au standard, "
     "dont les champs d'audit se cherchent en [CHAMPR] / [CHAMPL]")
def cas2():
    b = bloc(nu(lire(SKILL_MD)), "Les champs du socle audit canonique sont ajoutes automatiquement")
    for k in ("groupe UserTrace", "[CHAMPR]", "687 tables", "UserInfoCommun", "existent",
              "[CHAMPR]/[CHAMPL]", "#754"):
        assert k in b, "absent du bloc : %r -- %s" % (k, b[:200])
    return "groupes nommes, mesure et lieu de recherche"


@cas("3. defaut ancien : le gabarit [CHAMPS] de dhsd-5-zones.md pose les champs d'audit que pose le "
     "generateur, dans le meme ordre")
def cas3():
    gen = lire(GEN)
    m = re.search(r"STANDARD_FIELDS_AFTER\s*=\s*\[(.*?)\]", gen, re.S)
    assert m, "STANDARD_FIELDS_AFTER introuvable dans generate_dhsd_block.py"
    attendus = re.findall(r'"name":\s*"(\w+)"', m.group(1))
    page = lire(ZONES)
    z2 = page[page.find("## Zone 2"):]
    gabarit = re.search(r"```ini\n(.*?)```", z2, re.S)
    assert gabarit, "gabarit de la zone 2 introuvable"
    noms = re.findall(r"^Nom=(\w+),\{", gabarit.group(1), re.M)
    apres = noms[noms.index("UserCr"):noms.index("Filler")] if "UserCr" in noms and "Filler" in noms else noms
    assert apres == attendus, "gabarit %s, generateur %s" % (apres, attendus)
    ordre = bloc(nu(z2), "6.")
    assert "UserCrDh puis UserMoDh" in ordre and "UserTrace" in ordre and "687" in ordre, ordre[:200]
    return "gabarit = generateur : %s" % ", ".join(attendus)


@cas("4. defaut ancien : Zonei n'est plus presente comme le groupe d'audit du socle -- au standard X.13, "
     "ce groupe s'appelle UserInfoCommun (page DICT04, SKILL.md, commentaire du validateur)")
def cas4():
    # Ce que les trois endroits disent de Zonei : seulement qu'il n'existe pas au standard X.13, ou le groupe
    # d'audit s'appelle UserInfoCommun (rien de plus n'est affirme sur l'origine du nom).
    page = bloc(nu(lire(ANTI)), "Exceptions :")
    for k in ("Zonei", "n'existe pas au standard X.13", "UserInfoCommun"):
        assert k in page, "page DICT04, absent : %r -- %s" % (k, page[:200])
    sk = bloc(nu(lire(SKILL_MD)), "Zonei ")
    assert "n'existe pas au standard X.13" in sk and "UserInfoCommun" in sk and "champ du socle" not in sk, sk
    src = lire(VAL)
    i = src.find("STANDARD_FIELDS = {")
    commentaire = "\n".join(l for l in src[:i].splitlines()[-12:] if l.startswith("#"))
    for k in ("UserInfoCommun", "Zonei n'existe pas au standard X.13", "687 tables"):
        assert k in commentaire, "commentaire du validateur, absent : %r" % k
    for nom, texte in (("page DICT04", page), ("SKILL.md", sk), ("validateur", commentaire)):
        assert "partenaire" not in texte, "%s : Zonei est encore qualifie de nom de partenaire" % nom
    for faux in ("actuel ou ancien", "0 occurrence", "compat anciennes tables"):
        assert faux not in src, "le validateur dit encore : %r" % faux
    # le comportement ne change pas : les deux noms restent exemptes de declaration
    arbre = ast.parse(src)
    exemptes = next(ast.literal_eval(n.value) for n in arbre.body
                    if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "STANDARD_FIELDS")
    assert {"UserTrace", "Zonei"} <= exemptes, sorted(exemptes)
    return "3 endroits corriges, exemptions inchangees"


@cas("temoin -- DICT04 ne leve rien sur une table qui emploie UserInfoCommun declare en [CHAMP] dans le "
     "fichier (forme des 150 tables du standard)")
def cas5():
    lignes = [";>xwinobj      dictionnaire", "[Dictionnaire]", "Version=1,,,20260101120000,ROOT",
              "Nom=zzadd.dhsd,zzadd.dhsd,1"]
    for nom, nature in (("UserInfoCommun", "68"), ("ZzCode", "20")):
        lignes += ["[CHAMP]", "Version=1,20260101120000,ROOT,20260101120000,ROOT", "Nom=%s,%s,1" % (nom, nom),
                   "Gel=1", "Nature=%s" % nature, "Flags=n,1,n,n,n,n,n,n,n", "[/CHAMP]"]
    lignes += ["[TABLE]", "Version=1,20260101120000,ROOT,20260101120000,ROOT", "Nom=ZzAudit,Audit,1",
               "Taille=97,97", "Pack=0,0", "CE=Ce1,A", "[CHAMPS]", "Nom=Ce1,1,2,N,0,0,N,3",
               "Nom=Dos,2,2,N,0,0,N,3", "Nom=ZzCode,10,2,N,0,0,N,3", "Nom=UserInfoCommun,30,2,N,0,0,N,3",
               "[/CHAMPS]", "[/TABLE]"]
    tmp = tempfile.mkdtemp(prefix="dhsd_audit_")
    try:
        p = os.path.join(tmp, "zzadd.dhsd")
        with open(p, "wb") as f:
            f.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))
        r = subprocess.run([sys.executable, VAL, "--path", p, "--table", "ZzAudit"], capture_output=True)
        out = r.stdout.decode("utf-8", "replace")
        js = json.loads(out[out.find("{"):])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    dict04 = [e for e in js.get("errors", []) if e.get("rule") == "DICT04"]
    assert not dict04, "DICT04 : %s" % dict04
    return "aucun DICT04"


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
    print("%d/%d cas OK" % (len(CAS) - len(echecs), len(CAS)))
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
