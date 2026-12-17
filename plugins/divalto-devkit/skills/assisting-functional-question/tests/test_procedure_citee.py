#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""La reponse courte nomme la procedure de chaque ligne citee.

#453 : une ligne -- un commentaire `; = K_RETURN` -- lue dans une AUTRE procedure du meme fichier a
ete prise pour une preuve sur la procedure etudiee. L'ecart entre « ligne 508 » et « ligne 508, dans
la boucle de selection, alors que le controle est dans la procedure de saisie » est ce qui rend
l'erreur visible. Regle : la reponse courte destinee a un collegue fonctionnel
nomme la procedure ou se trouve la ligne citee -- dans le controle final (CA3), dans la specification
du format, et dans l'exemple de reference, qui est la specification de sortie.

Defauts anciens de l'exemple de reference et du catalogue, gardes ici :
  * il citait `grpp001.dhsp`, dont le source n'est livre dans aucun pack (seul l'objet l'est) : le
    lecteur ne pouvait ni ouvrir la ligne, ni en nommer la procedure ;
  * son score annoncait 38 lignes pour une sortie qui en comptait 35 : le compte est recalcule ici ;
  * le catalogue (P5) citait `gatmauth.dhsp`, qui n'existe dans aucun pack, et un symbole
    `Check_Auth_<Entite>_<Action>` sans aucune occurrence au standard X.13 : remplaces par
    `gttmchkart.dhsp:634`, dans `Check_ART_CONF`, lu au standard.

Ce skill est pilote par Claude : ces cas verifient la CONSIGNE ecrite, pas le comportement.

Lancer :
    py assisting-functional-question/tests/test_procedure_citee.py
"""
import io
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
SKILL_MD = os.path.join(SKILL_DIR, "SKILL.md")
FORMAT = os.path.join(SKILL_DIR, "reference", "chat-ready-format.md")
GOLDEN = os.path.join(SKILL_DIR, "reference", "golden-example.md")
# Tous les exemples de reference : chacun est une specification de sortie, la regle vaut pour chacun.
GOLDENS = sorted(os.path.join(SKILL_DIR, "reference", f) for f in os.listdir(os.path.join(SKILL_DIR, "reference"))
                 if f.startswith("golden-example") and f.endswith(".md"))
PATTERNS = os.path.join(SKILL_DIR, "reference", "patterns-causes.md")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(chemin):
    return io.open(chemin, encoding="utf-8").read()


def plat(t):
    """Aplati, sans emphase, sans accents graves, sans accents, en minuscules."""
    t = re.sub(r"\n[ \t]*>", "\n", t)
    t = "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[*`]", "", t).lower().split())


def bloc(texte, debut):
    """La ligne qui commence par `debut` (marque de citation ignoree) et ses lignes de suite."""
    ls = [re.sub(r"^\s*>\s?", "", l) for l in texte.splitlines()]
    for i, l in enumerate(ls):
        if l.strip().startswith(debut):
            out = [l.strip()]
            for s in ls[i + 1:]:
                st = s.strip()
                if not st or st.startswith(("- ", "#", "|", "```")) or re.match(r"\d+\.\s", st):
                    break
                out.append(st)
            return " ".join(out)
    return ""


def sortie_golden(chemin=GOLDEN):
    t = lire(chemin)
    m = re.search(r"## Sortie golden\s*\n(.*?)\n---", t, re.S)
    assert m, "section « Sortie golden » introuvable"
    return [l for l in m.group(1).splitlines() if l.startswith(">")]


def bon_exemple():
    t = lire(FORMAT)
    m = re.search(r"### Bon\s*\n(.*?)\n### ", t, re.S)
    assert m, "exemple « Bon » introuvable"
    return m.group(1)


def refs_sans_procedure(texte):
    """Les references `fichier.dhsp:ligne` que ne suit pas, dans la meme phrase, « dans <nom> »."""
    t = " ".join(re.sub(r"^\s*>\s?", "", l) for l in texte.splitlines())
    t = " ".join(t.split())
    manque = []
    for m in re.finditer(r"`(\w+\.dhsp):(\d+(?:-\d+)?)`", t):
        suite = t[m.end():m.end() + 60]
        if not re.match(r"[,)]?\s*,?\s*dans `\w+`", suite):
            manque.append("%s:%s" % (m.group(1), m.group(2)))
    return manque


@cas("Regle (#453) --CA3 exige la procedure de la ligne citee, et la meme procedure "
     "que le comportement")
def cas_ca3():
    ca3 = plat(bloc(lire(SKILL_MD), "3. **CA3"))
    assert ca3, "controle CA3 introuvable"
    for attendu in ("fichier:ligne", "quand la ligne est dans une procedure ou une fonction, son nom",
                    "meme procedure", "#453"):
        assert attendu in ca3, "CA3 : absent : %s -- %s" % (attendu, ca3)
    return "CA3 : fichier:ligne et procedure"


@cas("Regle (#453) --la specification du format exige la procedure")
def cas_format():
    p4 = plat(bloc(lire(FORMAT), "4. **Verifiabilite systematique**"))
    assert p4, "principe 4 introuvable"
    assert "fichier:ligne" in p4 and "son nom" in p4 and "dans initialize_fou_new" in p4, p4
    return "principe 4"


@cas("Regle (#453) --l'exemple de reference et l'exemple « Bon » nomment la "
     "procedure de chaque ligne de traitement citee")
def cas_exemples():
    golden = "\n".join(sortie_golden())
    manque = refs_sans_procedure(bon_exemple())
    for chemin in GOLDENS:
        manque += ["%s : %s" % (os.path.basename(chemin), r)
                   for r in refs_sans_procedure("\n".join(sortie_golden(chemin)))]
    assert not manque, "reference(s) sans procedure : %s" % manque
    n = len(re.findall(r"\.dhsp:\d", golden)) + len(re.findall(r"\.dhsp:\d", bon_exemple()))
    assert n >= 6, "trop peu de references lues (%d) : l'ancre a bouge ?" % n
    score = [l for l in lire(GOLDEN).splitlines() if l.startswith("| CA3 ")]
    assert score and "procedure" in plat(score[0]) and "dans controle_ets" in plat(score[0]), score
    return "%d reference(s) .dhsp, toutes avec leur procedure ; score CA3 a jour" % n


@cas("#453 -- l'investigation renvoie a « Ce qu'une recherche dans les sources ne prouve pas »")
def cas_renvoi():
    puce = plat(bloc(lire(SKILL_MD), "- procedure ou fonction englobante"))
    assert puce, "puce « procedure ou fonction englobante » introuvable a l'etape 3"
    for attendu in ("ne prouve rien hors d'elle", "commentaire", "searching-erp-sources",
                    "ce qu'une recherche dans les sources ne prouve pas"):
        assert attendu in puce, "absent : %s" % attendu
    return "etape 3"


@cas("Defaut ancien -- plus aucune reference a un source non livre (grpp001.dhsp) ; la confidentialite "
     "pointe une ligne livree")
def cas_non_livre():
    for p in (GOLDEN, FORMAT, PATTERNS):
        assert "grpp001.dhsp" not in lire(p), "source non livre cite dans %s" % os.path.basename(p)
    for p in (GOLDEN, PATTERNS):
        t = plat(lire(p))
        assert "gttm000.dhsp:2913-2922" in t and "controle_ets" in t, os.path.basename(p)
    return "exemple, format et catalogue"


@cas("Defaut ancien -- P5 ne cite que des exemples verifies au standard X.13 (plus gatmauth.dhsp ni "
     "Check_Auth_*, qui n'existent pas)")
def cas_p5():
    t = lire(PATTERNS)
    m = re.search(r"## P5 --.*?(?=\n## )", t, re.S)
    assert m, "section P5 introuvable"
    p5 = m.group(0)
    # gatmauth.dhsp : ni source ni objet dans aucun pack ; Check_Auth_* : 0 occurrence au standard X.13
    for absent in ("gatmauth", "Check_Auth_"):
        assert absent not in p5, "P5 cite encore %s, qui n'existe pas au standard" % absent
    plat5 = plat(p5)
    for attendu in ("gttmchkart.dhsp:634", "dans check_art_conf", "soc.confenr(7)=oui and g3_protection(art.conf)",
                    "gttm000.dhsp:2913-2922", "dans controle_ets"):
        assert attendu in plat5, "P5 -- absent : %s" % attendu
    return "exemples verifies, chacun avec sa procedure"


@cas("Defaut ancien -- le score CA1 annonce le nombre de lignes reel de la sortie de reference")
def cas_ca1():
    notes = []
    for chemin in GOLDENS:
        n = len(sortie_golden(chemin))
        ligne = next((l for l in lire(chemin).splitlines() if l.startswith("| CA1 ")), "")
        m = re.search(r"\|\s*(\d+) lignes\s*\|\s*$", ligne)
        nom = os.path.basename(chemin)
        assert m, "%s : ligne de score CA1 illisible : %r" % (nom, ligne)
        assert int(m.group(1)) == n, "%s : le score annonce %s lignes, la sortie en compte %d" % (nom, m.group(1), n)
        assert n < 40, "%s : la sortie de reference depasse 40 lignes (%d)" % (nom, n)
        notes.append("%s %d" % (nom, n))
    assert len(GOLDENS) >= 2, "exemples de reference attendus : 2, lus : %s" % GOLDENS
    return "lignes annoncees et comptees : " + ", ".join(notes)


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
