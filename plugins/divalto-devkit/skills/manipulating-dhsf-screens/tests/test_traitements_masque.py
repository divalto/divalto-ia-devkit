#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le code d'un masque et le module du zoom : traitements, constantes, reprise de la saisie.

Trois retours de partenaires :
- #570 : un `diva_apres` dont la procedure etait codee dans le `.dhsp` du zoom -- « Erreur 45 » ;
- #642 : une constante employee partout dans le projet donne « Erreur 99 : Mot inconnu » dans le
  `[diva]` d'un masque ;
- #580 : `Harmony.Retour = XMENEXT_TRAITEMENT_AVANT` pose apres un traitement reussi -- la page popup
  ne se fermait plus.
Deux regles : l'Erreur 45 n'est pas liee a l'absence d'`id_traitements` (la page
le disait) ; les controles d'une saisie se font d'abord dans le masque (traitement apres champ), le
point d'arret quand il faut les procedures du module.
Et deux defauts anciens : des noms de procedure (`ApresSaisie_<champ>`...) que le
standard n'emploie pas (0 sur 2 438 masques), et un `Include "zdiva.dhsp"` a ecrire alors que le
compilateur l'integre d'office.

Lancer :
    py manipulating-dhsf-screens/tests/run_all.py
"""
import glob
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
REF = os.path.join(SKILL, "reference")
STRUCTURE = os.path.join(REF, "dhsf-structure.md")
SURCHARGE = os.path.join(REF, "dhsf-overwrite-pattern.md")
CHAMP = os.path.join(REF, "composant-champ.md")
XMESET = os.path.join(REF, "xmesetattribut-dynamique.md")
RELEVE = os.path.join(REF, "mesures-corpus.json")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(p):
    return io.open(p, encoding="utf-8").read() if os.path.isfile(p) else ""


def plat(t):
    return " ".join(re.sub(r"[*`]", "", t).split())


def pages():
    """SKILL.md et reference/**/*.md : {nom relatif: texte}."""
    res = [os.path.join(SKILL, "SKILL.md")] + sorted(glob.glob(os.path.join(REF, "**", "*.md"), recursive=True))
    return {os.path.relpath(p, SKILL): lire(p) for p in res}


def sans_code(t):
    return re.sub(r"(?ms)^```.*?^```", "", t.replace("\r\n", "\n"))


def blocs(t):
    """Paragraphes et puces (une puce, lignes de suite comprises, est un bloc), hors blocs de code."""
    out, courant = [], []
    for l in sans_code(t).split("\n"):
        if not l.strip() or re.match(r"\s*(\d+\.\s|[-*|]\s|#)", l):
            if courant:
                out.append(" ".join(courant))
            courant = [l.strip()] if l.strip() else []
        else:
            courant.append(l.strip())
    if courant:
        out.append(" ".join(courant))
    return [plat(b) for b in out]


def sous_section():
    t = lire(STRUCTURE)
    m = re.search(r"(?ms)^### Le `\[diva\]` du masque se compile seul\n(.*?)(?=^---|^#{2,3} |\Z)", t)
    return m.group(1) if m else ""


def puce(texte, debut):
    return next((b for b in blocs(texte) if b.startswith(plat(debut))), "")


@cas("1. #570 -- le [diva] du masque se compile seul : un traitement nomme par le masque vit dans son code ; "
     "le message du compilateur de masques est cite")
def cas1():
    s = sous_section()
    assert s, "sous-section « Le [diva] du masque se compile seul » absente de dhsf-structure.md"
    intro = blocs(s)[0]
    for attendu in ("deux unites de compilation", "gtez000_sql.dhsf", "gttz000_sql.dhsp", "ni les Include / Module"):
        assert attendu in intro, "introduction -- absent : %s" % attendu
    p = puce(s, "- **Un traitement nomme par le masque vit dans le code du masque.**")
    for attendu in ("diva_apres", "[diva]", "46 787 renvois sur 46 787", "Le compilateur de masques porte le "
                    "message « Procedure non definie dans le source des traitements » (xFormCompiler7.exe)"):
        assert attendu in p, "puce du traitement -- absent : %s" % attendu
    return "regle et message du compilateur"


@cas("2. decision -- le controle d'une saisie se fait d'abord dans le masque (diva_apres), le point d'arret "
     "quand le traitement a besoin des procedures du module")
def cas2():
    p = puce(sous_section(), "- **Ou placer le traitement.**")
    for attendu in ("La plupart du temps", "dans le masque, en traitement apres champ (diva_apres)",
                    "Quand le traitement a besoin des procedures du module du zoom", "microbol_apres=<N>",
                    "Harmony.DataArret", "dans ZoomArret pour un zoom", "microbol_apres=5037",
                    "plage du specifique"):
        assert attendu in p, "puce « Ou placer le traitement » -- absent : %s" % attendu
    lien = re.search(r"\]\((bouton-toolbar-arret\.md)\)", p)
    assert lien and os.path.isfile(os.path.join(REF, lien.group(1))), "renvoi a la plage du specifique"
    t = lire(SURCHARGE)
    assert "privilegier la validation **cote `.dhsp`**" not in t, "l'ancienne consigne (.dhsp d'abord) est retiree"
    note = puce(t, "> **Ou placer le controle d'une saisie**")
    assert "d'abord dans le traitement apres champ du masque (diva_apres)" in note and "seulement quand" in note, note
    return "le masque d'abord"


@cas("3. decision -- « Procedure non definie » n'est pas liee a id_traitements : aucun bloc des pages ne les "
     "rapproche, le titre « exige id_traitements » est retire ; id_traitements reste decrit dans les tables de [masque]")
def cas3():
    lies = []
    for nom, t in pages().items():
        for b in blocs(t):
            if ("erreur 45" in b.lower() or "procedure non definie" in b.lower()) and "id_traitements" in b:
                lies.append("%s : %s" % (nom, b[:100]))
    assert not lies, "« Procedure non definie » et id_traitements dans un meme bloc : %s" % lies
    s = lire(SURCHARGE)
    assert "exige `id_traitements`" not in s, "titre « diva_apres / diva_avant exige id_traitements »"
    assert "### `diva_apres` / `diva_avant` : la procedure est dans le code du masque" in s
    p = puce(s, "« Procedure non definie dans le source des traitements »")
    assert "doit etre dans le code du masque" in p and "Le [diva] du masque se compile seul" in p, p
    assert "| `id_traitements=<N>` |" in lire(STRUCTURE) and "id_traitements=235" in s, (
        "id_traitements reste decrit comme propriete de [masque]")
    return "aucun lien, propriete toujours decrite"


@cas("4. #642 -- le [diva] ne voit que ses propres Include, pas ceux des programmes du projet ; ZDIVA d'office ; "
     "le correctif est l'Include du .dhsp qui declare la constante")
def cas4():
    p = puce(sous_section(), "- **Ce que voit le `[diva]` : ses propres `Include`, rien d'autre.**")
    for attendu in ("les Include (constantes, Define), les Module (routines externes), les records",
                    "Les Include des programmes du projet -- zoom compagnon compris -- ne s'heritent pas",
                    "Erreur 99 : Mot inconnu", "#642", "ZDIVA.dhsp", "integre d'office"):
        assert attendu in p, "puce « Ce que voit le [diva] » -- absent : %s" % attendu
    s = plat(sans_code(sous_section()))
    for attendu in ("l'Include du .dhsp qui declare la constante", "C_GICOD_ENQTE est declaree dans gttcart000.dhsp",
                    "les 15 blocs [diva]", "Une constante qui passe ne prouve rien pour sa voisine",
                    "compiler le masque"):
        assert attendu in s, "absent : %s" % attendu
    return "regle, exception, correctif"


@cas("5. defaut ancien (#642) -- aucune page du skill ne fait ecrire Include \"zdiva.dhsp\" : le compilateur "
     "integre Zdiva d'office")
def cas5():
    ecrit = [nom for nom, t in pages().items() if re.search(r'Include\s+"zdiva\.dhsp"', t, re.I)]
    assert not ecrit, "Include \"zdiva.dhsp\" ecrit dans : %s" % ecrit
    t = plat(lire(XMESET))
    assert "que le compilateur integre d'office en tete de chaque source -- aucun Include a ecrire" in t
    assert "integre d'office par le compilateur (aucun Include a ecrire)" in t
    return "aucun Include zdiva"


@cas("6. #580 -- XMENEXT_TRAITEMENT_AVANT reprend la meme donnee (le champ est re-presente) ; une valeur "
     "acceptee ne positionne rien (XMENEXT_DEFAUT) ; renvoi a harmony-events.md")
def cas6():
    t = lire(CHAMP)
    m = re.search(r"(?ms)^#### Apres le `diva_apres` : ou reprend la saisie \(`Harmony\.Retour`\)\n(.*?)(?=^#{2,4} |\Z)", t)
    assert m, "sous-section « Apres le diva_apres : ou reprend la saisie » absente de composant-champ.md"
    s = plat(m.group(1))
    for attendu in ("| XMENEXT_TRAITEMENT_AVANT (2) | Meme donnee", "| XMENEXT_DEFAUT (0, valeur par defaut) |",
                    "re-presente le champ, il ne valide pas", "Valeur acceptee : ne rien positionner",
                    "6 013 affectations, dont 5 047 dans un traitement Apres", "#580"):
        assert attendu in s, "absent : %s" % attendu
    lien = re.search(r"\]\((\.\./\.\./coding-diva-advanced/reference/harmony-events\.md)\)", m.group(1))
    assert lien and os.path.isfile(os.path.normpath(os.path.join(REF, lien.group(1)))), "renvoi a harmony-events.md"
    b = json.loads(lire(RELEVE)).get("harmony_retour_traitement_avant", {})
    assert b.get("affectations_xmenext_traitement_avant") == 6013 and b.get("dans_un_traitement_apres") == 5047, (
        "le releve porte les chiffres cites")
    assert "15. **`Harmony.Retour = XMENEXT_TRAITEMENT_AVANT` apres un `diva_apres` reussi**" in t, "piege 15"
    return "reprise, valeur acceptee, releve"


@cas("7. #580 -- aucun exemple de traitement apres champ du skill n'affiche une erreur sans positionner "
     "Harmony.Retour (la valeur refusee serait gardee)")
def cas7():
    fautifs, vus = [], 0
    for nom, t in pages().items():
        for bloc in re.findall(r"(?ms)^```diva\s*\n(.*?)^```", t.replace("\r\n", "\n")):
            morceaux = re.split(r"(?im)^\s*(?:public\s+)?procedure\s+([\w<>]+)", bloc)
            for k in range(1, len(morceaux), 2):
                proc, corps = morceaux[k], morceaux[k + 1]
                if not (proc.lower().endswith("_ap") or proc.lower().startswith("apressaisie")):
                    continue
                if re.search(r"\b(messagebox|errorwarning)\s*\(", corps, re.I):
                    vus += 1
                    if not re.search(r"harmony\.retour\s*=", corps, re.I):
                        fautifs.append("%s : %s" % (nom, proc))
    assert vus and not fautifs, "exemples de refus lus : %d ; sans Harmony.Retour : %s" % (vus, fautifs)
    return "%d exemple(s) de refus, tous avec Harmony.Retour" % vus


@cas("8. defaut ancien -- les noms de traitement sont ceux du standard (Champ_<champ>_<id>_Ap / _Av), pas "
     "ApresSaisie_<champ> / AvantSaisie_<champ> / Apres_Zoom_<champ> (0 masque du standard)")
def cas8():
    restes = ["%s : %s" % (nom, m) for nom, t in pages().items()
              for m in re.findall(r"\b(ApresSaisie_\w*|AvantSaisie_\w*|Apres_Zoom_\w*)", t)]
    assert not restes, restes
    t = plat(lire(STRUCTURE))
    assert "Champ_<champ>_<id>_Ap -- traitement apres champ (diva_apres)" in t and "26 990 des 29 017" in t
    assert "Champ_<champ>_<id>_Av -- traitement avant champ (diva_avant, 14 614 des 17 712)" in t
    assert "Procedure Champ_Ref_<id>_Ap" in lire(STRUCTURE), "l'exemple porte un nom du standard"
    return "noms du standard"


@cas("9. une procedure de traitement absente du code du masque : le message cite est celui que porte le "
     "compilateur de masques, sans numero ni cause rapportes et non verifies")
def cas9():
    # Le message est releve dans xFormCompiler7.exe ; son numero (45) et la cause racontee par #570
    # ne sont etablis nulle part : ils ne sont plus ecrits.
    s = lire(SURCHARGE)
    para = puce(s, "« Procedure non definie dans le source des traitements »")
    ap12 = puce(s, "13. **`diva_apres` / `diva_avant` qui nomme une procedure absente du code du masque**")
    p1 = puce(sous_section(), "- **Un traitement nomme par le masque vit dans le code du masque.**")
    for nom, bloc in (("paragraphe", para), ("anti-pattern 13", ap12), ("dhsf-structure.md", p1)):
        assert "Procedure non definie dans le source des traitements" in bloc and "compilateur de masques" in bloc, (
            "%s : le message du compilateur de masques doit etre cite -- %s" % (nom, bloc[:200]))
        restes = [m for m in ("Erreur 45", "#570", "non verifie", "rapporte") if m in bloc]
        assert not restes, "%s : %s encore ecrit -- %s" % (nom, restes, bloc[:200])
    return "message du compilateur, aux trois endroits"


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            print("  OK   %s\n         -> %s" % (titre, fn()))
        except Exception as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s: %s" % (titre, type(e).__name__, str(e)[:400]))
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
