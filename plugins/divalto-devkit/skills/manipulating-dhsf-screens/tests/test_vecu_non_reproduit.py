#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le skill n'ecrit que ce qui est verifie : aucun vecu de partenaire non reproduit.

Un message d'erreur obtenu chez un partenaire, un symptome qu'il a vu, son contournement : tant
que rien ici ne le reproduit (documentation Divalto, mesure sur le standard, essai, test), il ne
s'ecrit pas -- ni comme fait, ni comme « cas rapporte », ni etiquete « non verifie ». Le mecanisme
verifie autrement reste ecrit ; un numero d'issue reste permis en simple provenance.

Chaque cas lit TOUS les fichiers livres du skill (pages, SKILL.md, evals.json, releve, scripts),
hors `tests/` : c'est la qu'une reformulation survit a une correction faite page par page.

Lancer :
    py manipulating-dhsf-screens/tests/run_all.py
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def livres():
    """{chemin relatif: texte} des fichiers livres du skill, hors tests/ et caches."""
    textes = {}
    for racine, dossiers, fichiers in os.walk(SKILL):
        dossiers[:] = [d for d in dossiers if d not in ("tests", "__pycache__") and not d.startswith(".")]
        for nom in fichiers:
            if nom.endswith((".md", ".py", ".json")):
                p = os.path.join(racine, nom)
                textes[os.path.relpath(p, SKILL)] = io.open(p, encoding="utf-8").read()
    return textes


def absent(motif):
    """Les lignes livrees qui portent le motif ; [] si aucune."""
    rx = re.compile(motif)
    vus = []
    for chemin, texte in sorted(livres().items()):
        # Un commentaire ou une phrase coupe en fin de ligne : on lit aussi le texte rejoint.
        plat = re.sub(r"\s*\n\s*(?:#\s*|>\s*)?", " ", texte)
        for m in rx.finditer(plat):
            vus.append("%s : ...%s..." % (chemin, plat[max(0, m.start() - 40):m.end() + 40]))
    return vus


GARDES = [
    ("#767", "colonnes_saisie : l'Erreur 34 d'un integrateur, et la consigne qui en dependait",
     r"Erreur (?:numero )?34|incident reel|seul declencheur connu"),
    ("#832", "Erreur 73 rapportee a l'execution, jamais reproduite (l'essai compile et s'ouvre)",
     r"Erreur 73"),
    ("#566 #865 #935", "l'etiquette « cas rapporte » / « contournement rapporte »",
     r"(?i)\b(?:cas|contournement) rapporte"),
    ("#935", "le critere qui prenait la valeur de la derniere ligne chargee",
     r"derniere ligne chargee"),
    ("#571", "l'Erreur 30 obtenue par un partenaire sur une page posee en 20",
     r"Erreur 30|Page/Bloc non defini|partenaire qui a pose sa page"),
    ("#571 #592", "l'Erreur 18 a la compilation du masque",
     r"Erreur 18|Enregistrement inconnu"),
    ("#259", "le lien orphelin qui compile a 0 erreur et meurt a l'ouverture",
     r"masque inexistante|compile (?:a )?(?:\*\*)?(?:a )?0 erreur|meurt a l'"),
    ("#283", "le tableau qui se fige sans col_depl",
     r"fleches du clavier|se fige|ni le clavier ni la souris|figer un tableau"),
    ("#254", "[param_case] dans un [champ] et la valeur numerique brute ; les erreurs de compilation du partenaire",
     r"valeur numerique brute|fait echouer la compilation|ne compile pas\. saisie|Apres des erreurs de compilation"),
    ("#187", "les panels ecrases, « constat de terrain »",
     r"ecrase les\s+panels|panels s'ecrasent|constat de terrain"),
    ("#580", "la popup qui ne se ferme plus",
     r"ne se ferme (?:plus|pas)|agir une fois de plus"),
    ("#173", "le [ressources] absorbe : menu, toolbars et bouton perdus, sauves par un backup",
     r"cas_vecu|Le cas vecu|cinq toolbars|5 toolbars|backup a sauve|s'est produit"),
    ("#14 #95", "la consequence a la compilation d'un [diva_base] double",
     r"compilateur ignore"),
    ("#180", "des noms de valeurs rapportes par un tiers (AFFCOL_*)",
     r"AFFCOL"),
    ("#283 #580 #820", "un retour de partenaire cite comme source, ou etiquete « retour terrain »",
     r"observe_partenaire|retour (?:du )?partenaire|retour terrain"),
]


for _issue, _quoi, _motif in GARDES:
    def _fabrique(issue=_issue, quoi=_quoi, motif=_motif):
        @cas("%s -- plus ecrit nulle part dans le skill livre : %s" % (issue, quoi))
        def _cas():
            vus = absent(motif)
            assert not vus, "%d occurrence(s) : %s" % (len(vus), " | ".join(vus[:3]))
            return "absent des %d fichiers livres" % len(livres())
        return _cas
    _fabrique()


@cas("temoin -- la garde lit bien les fichiers livres : elle voit ce que le skill garde a dessein")
def temoin():
    # Le mecanisme verifie reste ecrit : si la garde ne le trouvait pas, elle ne prouverait rien.
    # Des marques presentes avant comme apres le retrait : le temoin passe dans les deux etats.
    for motif in (r"essai dirige", r"4 594 champs", r"2 340", r"wid_ressource", r"#259\b", r"#865\b"):
        assert absent(motif), "la garde ne voit pas %r : elle ne lit pas les fichiers livres" % motif
    return "6 temoins vus"


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            print("  OK   %s\n         -> %s" % (titre, fn()))
        except Exception as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s: %s" % (titre, type(e).__name__, str(e)[:500]))
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
