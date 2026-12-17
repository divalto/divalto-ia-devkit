#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bouton de toolbar qui declenche du code : la page `reference/bouton-toolbar-arret.md`.

Quatre retours de partenaires sans page dans le skill :
- #566 : un bouton de toolbar personnalise sur un zoom -- comment le relier a du code ;
- #577 : une page popup ouverte depuis le bouton par `Saisie_Page` -- le code qui suit ne voyait pas
  la valeur saisie ;
- #832 : un bouton ajoute sans `wid_ressource` -- un message d'erreur a l'execution, jamais reproduit ;
- #833 : quel numero d'arret prendre.
Et quatre regles : le bouton se traite dans `ZoomArret` (le standard reprend ses
numeros dans `ZoomConsult`) ; un bouton sans `wid_ressource` ni `wnom` compile et s'ouvre (essai), et
le message rapporte n'est pas ecrit ; les numeros 1000 a 1999 sont reserves au specifique, a verifier
par masque ; un outil propose le premier numero libre.

Les cas lisent les faits ecrits dans la page (et dans les pages qui y renvoient), pas des formulations.

Lancer :
    py manipulating-dhsf-screens/tests/run_all.py
"""
import importlib.util
import io
import os
import re
import sys

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
REF = os.path.join(SKILL, "reference")
PAGE = os.path.join(REF, "bouton-toolbar-arret.md")
CHAMP = os.path.join(REF, "composant-champ.md")
SKILL_MD = os.path.join(SKILL, "SKILL.md")
SCRIPT = os.path.join(SKILL, "scripts", "find_free_arret.py")
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(p):
    """Le texte d'une page ; '' si elle n'existe pas (rejouee sur l'etat d'avant, la suite echoue cas par cas)."""
    return io.open(p, encoding="utf-8").read() if os.path.isfile(p) else ""


def plat(t):
    return " ".join(re.sub(r"[*`]", "", t).split())


def section(texte, titre):
    """La section `## <titre>...` jusqu'a la section de meme niveau suivante ; '' si absente."""
    m = re.search(r"(?m)^## " + re.escape(titre) + r".*?(?=^## |\Z)", texte, re.S)
    return m.group(0) if m else ""


def blocs_de_code(texte):
    return re.findall(r"(?ms)^```[a-z]*\n(.*?)^```", texte.replace("\r\n", "\n"))


@cas("1. #566 -- un bouton de toolbar declenche du code par un point d'arret : la puce du § 1 (wetype_trait=arret "
     "+ warret), la phrase du § 2 (le numero arrive dans Harmony.DataArret), la liste du § 3, canal par canal, "
     "confrontee aux canaux que lit l'outil")
def cas1():
    t = lire(PAGE)
    assert t, "page reference/bouton-toolbar-arret.md absente"
    s1, s2, s3 = (section(t, n) for n in ("1.", "2.", "3."))
    assert "wetype_trait=arret + warret=<code> : le traitement du bouton est le point d'arret" in plat(s1), (
        "§ 1 : la puce du bouton a point d'arret")
    assert "Le numero arrive dans Harmony.DataArret (et Harmony.Arret)" in plat(s2) and "ZoomArret" in s2, (
        "§ 2 : le numero arrive dans Harmony.DataArret, traite dans ZoomArret")
    m = re.search(r"(?ms)^Avant d'allouer un numero, le chercher dans .*?:\n\n(- `warret=`.*?)(?=^- )", s3)
    assert m, "§ 3 : la liste « le chercher dans » introuvable"
    puce = m.group(1)
    assert os.path.isfile(SCRIPT), "scripts/find_free_arret.py absent"
    spec = importlib.util.spec_from_file_location("zz_find_free_arret_bt", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    canaux = ["`%s=`" % a for a in mod.ATTRIBUTS_ARRET] + ["valeurs de `[touches]`"]
    absents = [c for c in canaux if c not in puce]
    assert not absents, "§ 3 : canaux lus par l'outil absents de la liste : %s" % absents
    return "§ 1, § 2 ; § 3 : %d canaux, ceux de l'outil" % len(canaux)


@cas("2. decision -- le bouton se traite dans ZoomArret (gttz000_sql.dhsp ; page « ZoomArret » : point d'arret "
     "declenche a l'occasion de la saisie) ; en consultation, ZoomConsult -- le standard y reprend ses numeros")
def cas2():
    s = plat(section(lire(PAGE), "2."))
    assert s, "section 2 absente"
    for attendu in ("traiter le bouton dans ZoomArret", "gttz000_sql.dhsp", "Public Procedure ZoomArret",
                    "executee si point d'arret en mode fiche ou liste",
                    "lorsqu'un point d'arret est declenche a l'occasion de la saisie", "(page « ZoomArret »)",
                    "apres une action de l'utilisateur en consultation (tous modes d'affichage)",
                    "reprendre les memes numeros dans ZoomConsult", "l. 3740-3817"):
        assert attendu in s, "section 2 -- absent : %s" % attendu
    code = [b for b in blocs_de_code(section(lire(PAGE), "2.")) if "Harmony.DataArret" in b]
    assert code and "Public Procedure ZoomArret" in code[0], "l'exemple de code est dans ZoomArret"
    assert "| Le zoom est" not in s, "la table « consultation -> ZoomConsult / saisie -> ZoomArret » est retiree"
    return "ZoomArret, reprise dans ZoomConsult en consultation"


@cas("3. #577 -- Saisie_Page rend la main quand la saisie de la page s'interrompt : le code qui suit teste "
     "Harmony.Key = K_F10 avant de lire les champs ; le controle de la valeur renvoie au traitement apres champ")
def cas3():
    t = lire(PAGE)
    s = section(t, "4.")
    assert s, "section 4 (page popup) absente"
    p = plat(s)
    assert "ne rend la main a l'instruction suivante qu'une fois cette saisie interrompue" in p, (
        "dire que Saisie_Page rend la main a la fin de la saisie de la page")
    vu = False
    for bloc in blocs_de_code(s):
        lignes = [l.split(";", 1)[0] for l in bloc.split("\n")]
        for i, l in enumerate(lignes):
            if re.search(r"\bSaisie_Page\s*\(", l) and any(re.search(r"\bHarmony\.Key\s*=\s*K_F10\b", x)
                                                            for x in lignes[i + 1:i + 9]):
                vu = True
    assert vu, "aucun exemple : Saisie_Page( suivi, sous 8 lignes, d'un test Harmony.Key = K_F10"
    lien = re.search(r"\[composant-champ\.md\]\((composant-champ\.md)\), section \[traitements\]", p)
    assert lien and os.path.isfile(os.path.join(REF, lien.group(1))), "renvoi au traitement apres champ"
    assert "XMENEXT_TRAITEMENT_AVANT" in p and "jamais apres un traitement reussi" in p, (
        "le refus d'une valeur, et sa limite")
    assert "### Controler, puis traiter la valeur" in s, "le controle et le traitement de la valeur"
    return "contrat d'appel montre, renvoi resolu"


@cas("4. #832 -- le bouton doit etre identifie (wid_ressource dans le masque ; la feuille de styles peut porter "
     "l'identifiant, page « XmeToolbarAddButton », citee en entier) ; wnom est le nom du bouton dans la feuille de "
     "styles (.TOOLBAR pour un libelle propre) ; le message rapporte, jamais reproduit, n'est pas ecrit")
def cas4():
    p = plat(section(lire(PAGE), "1."))
    assert p, "section 1 absente"
    for attendu in ("Le bouton doit etre identifie", "l'identifiant est wid_ressource", "Boutons",
                    "« En final, le bouton doit etre obligatoirement identifie : si ce parametre est absent, il faut "
                    "que le parametre <Bouton> soit present et que la zone Identifiant du cadre Ressources soit "
                    "renseignee dans la feuille de styles »", "aucun des 42 780",
                    "wnom=\".TOOLBAR\"", "nom du bouton dans la feuille de styles"):
        assert attendu in p, "section 1 -- absent : %s" % attendu
    assert "Erreur 73" not in lire(PAGE), "le message rapporte a l'execution (#832), jamais reproduit, est encore ecrit"
    exemple = blocs_de_code(section(lire(PAGE), "1."))
    assert exemple and 'wid_ressource="' in exemple[0] and 'wnom=".TOOLBAR"' in exemple[0], (
        "l'exemple porte wid_ressource et wnom=\".TOOLBAR\"")
    return "identification, citation entiere, wnom ; pas de message rapporte"


@cas("5. decision -- un bouton sans wid_ressource ni wnom compile et s'ouvre (essai) ; le bouton reste a "
     "identifier par la documentation, et le linter le signale (E23) ; le cas rapporte n'est pas raconte")
def cas5():
    puce = next((b for b in re.split(r"\n(?=- )", section(lire(PAGE), "1.")) if "(essai" in b), "")
    p = plat(puce)
    for attendu in ("ni wnom compile, et le masque s'ouvre sans erreur (essai", "#832",
                    "Le bouton reste a identifier parce que la documentation l'impose",
                    "E23", "linting-diva-code", "sans lire la feuille de styles"):
        assert attendu in p, "puce de l'essai -- absent : %s" % attendu
    for retire in ("rapporte", "corrige deux choses a la fois", "Sa cause n'est pas etablie"):
        assert retire not in p, "puce de l'essai -- le cas rapporte est encore raconte : %s" % retire
    return "essai, documentation, E23"


@cas("6. #833 -- les plages a eviter : 1..999 (zoom), 7000..7099, 8000..8299, 9000..9999 et 11000..65000 (numeros "
     "de zoom), 10000..10999 ; les numeros de zoom sont aiguilles par le standard, parfois sous condition")
def cas6():
    t = lire(PAGE)
    m = re.search(r"(?ms)^### Plages a eviter\n(.*?)(?=^#{2,3} |\Z)", t)
    assert m, "sous-section « Plages a eviter » absente"
    lignes = [l for l in m.group(1).split("\n") if l.startswith("| `")]
    premieres = [plat(l.split("|")[1]) for l in lignes]
    assert premieres == ["1..999", "7000..7099", "8000..8299", "9000..9999 et 11000..65000", "10000..10999"], premieres
    zoom = plat(next(l for l in lignes if l.startswith("| `9000..9999`")))
    for attendu in ("aiguille des arrets de ces plages vers l'ouverture d'un zoom", "104 gardes", "dans 100 sources",
                    "parfois sous condition", "seulement sous Harmony.Key = K_F8",
                    "peut donc declencher un comportement du standard"):
        assert attendu in zoom, "ligne des numeros de zoom -- absent : %s" % attendu
    assert "ouvre le zoom 9052" not in t, "l'exemple 9052, dementi par gttz000_sql.dhsp, est retire"
    assert "f1=7000 (4 170)" in plat(m.group(1)) and "shift_f6=10000 (33 733" in plat(m.group(1))
    return "cinq plages"


@cas("7. decision -- les numeros 1000 a 1999 sont reserves au specifique, a verifier pour le masque vise ; la "
     "table [touches] de composant-champ.md le dit aussi")
def cas7():
    t = lire(PAGE)
    m = re.search(r"(?ms)^### Plage du specifique : 1000 a 1999\n(.*?)(?=^#{2,3} |\Z)", t)
    assert m, "sous-section « Plage du specifique : 1000 a 1999 » absente"
    p = plat(m.group(1))
    for attendu in ("1000 a 1999 sont reserves au specifique", "71 valeurs warret= sur 24 010",
                    "verifier, pour le masque vise, qu'un numero y est libre"):
        assert attendu in p, "absent : %s" % attendu
    assert t.index("### Plage du specifique") < t.index("### Plages a eviter"), "la plage du specifique d'abord"
    assert "n'est pas documentee" not in t, "la phrase « plage ... n'est pas documentee ici » est retiree"
    c = lire(CHAMP)
    ligne = next((l for l in c.split("\n") if l.startswith("| **`1000..1999`** |")), "")
    assert "Plage reservee au specifique" in ligne and "(bouton-toolbar-arret.md)" in ligne, ligne
    assert "Traitement utilisateur" not in c and "| **`9000+`** |" not in c, (
        "la table [touches] ne dit plus « Traitement utilisateur » ni « 9000+ »")
    return "plage, verification par masque, table [touches]"


@cas("8. decision -- un outil propose le premier numero libre : la page nomme scripts/find_free_arret.py, qui "
     "existe ; le SKILL.md mene a la page et dit, comme elle, le bouton identifie")
def cas8():
    p = plat(lire(PAGE))
    assert "scripts/find_free_arret.py" in p and os.path.isfile(SCRIPT), "outil nomme et present"
    s = lire(SKILL_MD)
    lien = re.search(r"\]\((reference/bouton-toolbar-arret\.md)\)", s)
    assert lien and os.path.isfile(os.path.join(SKILL, lien.group(1))), "ligne d'index du SKILL.md"
    ligne = next(l for l in s.split("\n") if "(reference/bouton-toolbar-arret.md)" in l)
    assert "find_free_arret.py" in ligne and "1000..1999" in ligne and "ZoomArret" in ligne, ligne
    assert "bouton identifie (`wid_ressource`, forme du standard)" in ligne, ("index aligne sur la page : %s" % ligne)
    return "outil et index"


@cas("9. un bouton a trois types de traitement (page « Boutons ») : chaine de touches, point d'arret, procedure Diva "
     "du masque (wetype_trait=procedure + wtrait_diva) ; la page traite du point d'arret, forme du standard")
def cas9():
    t = lire(PAGE)
    p = plat(t)
    for attendu in ("Choisissez entre generation de caracteres, point d'arret ou point de traitement",
                    "wetype_trait=procedure + wtrait_diva=\"<procedure>\"", "wmez205_sql.dhsf",
                    "21 074 wetype_trait=arret contre 23 wetype_trait=procedure",
                    "il n'est pas possible ici de generer un point de traitement",
                    "pour un point d'arret, ecrire wetype_trait=arret",
                    "sans wetype_trait, un warret est toujours accompagne d'une chaine",
                    "aucun bouton ne porte un warret seul"):
        assert attendu in p, "absent : %s" % attendu
    assert "un point d'arret **ou** une chaine de touches" not in t, (
        "l'ancienne regle (« un point d'arret ou une chaine ») est retiree")
    lien = re.search(r"\]\((dhsf-structure\.md)\), « Le", t)
    assert lien and os.path.isfile(os.path.join(REF, lien.group(1))), "la procedure renvoie a la compilation du [diva]"
    return "trois types, point d'arret principal"


@cas("10. la page dit ce que lit l'outil (Switch et Switch2, Vsw, <Arret> de XmeToolbarAddButton) et que ce qui "
     "n'est pas resolu va dans non_resolus, dont les numeros proposes ne tiennent pas compte")
def cas10():
    m = re.search(r"(?ms)^### Plage du specifique : 1000 a 1999\n(.*?)(?=^#{2,3} |\Z)", lire(PAGE))
    p = plat(m.group(1)) if m else ""
    for attendu in ("les Case d'un Switch ou d'un Switch2 sur Harmony.DataArret", "Case Vsw = <n>",
                    "Vsw est la valeur du Switch", "<Arret>n des boutons ajoutes par XmeToolbarAddButton",
                    "une comparaison >=, <=, <>", "les numeros proposes n'en tiennent pas compte",
                    "relire non_resolus avant de retenir un numero"):
        assert attendu in p, "absent : %s" % attendu
    return "formes lues, non resolus"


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
