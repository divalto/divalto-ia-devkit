#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Ce que les pages du skill affirment sur le push, confronte AU CODE.

Une regle vraie rangee dans une page n'est confrontee par rien : deux passages de SKILL.md et
d'issue-format.md contredisaient le code (le « conflit de tracking » annoncait une recreation que
le code ne fait jamais ; le gabarit du commentaire de mise a jour n'etait pas celui qui part sur
GitHub) sans qu'aucun cas le voie. Ces cas lisent les pages ET les constantes du code : un nombre
ou un nom qui change d'un seul cote fait tomber le cas.

Lancer : py pushing-retex-to-github/tests/test_enonces_pages.py
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

RESULTATS = []


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition), detail))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom,
                           ("  -- " + detail) if detail and not condition else ""))


def lire(*p):
    with io.open(os.path.join(SKILL, *p), encoding="utf-8") as f:
        return f.read()


def plat(t):
    return re.sub(r"\s+", " ", re.sub(r"(?m)^\s*>\s?", "", t))


def section(texte, titre):
    """Le corps d'une section, du titre jusqu'au titre de meme niveau suivant (blocs ``` ignores)."""
    lignes, dans_bloc, masque = texte.split("\n"), False, []
    for l in lignes:
        if l.lstrip().startswith("```"):
            dans_bloc = not dans_bloc
        masque.append(" " * len(l) if dans_bloc and l.startswith("#") else l)
    m = "\n".join(masque)
    d = re.search(r"(?m)^(#{2,3})\s*%s.*$" % re.escape(titre), m)
    if not d:
        return ""
    fin = re.search(r"(?m)^#{1,%d}\s" % len(d.group(1)), m[d.end():])
    return texte[d.end():d.end() + fin.start()] if fin else texte[d.end():]


def constante(source, nom):
    m = re.search(r"(?m)^%s\s*=\s*(.+?)\s*(?:#.*)?$" % re.escape(nom), source)
    return eval(m.group(1)) if m else None      # constantes litterales du module, lues, jamais copiees


SKILL_MD = lire("SKILL.md")
FORMAT = lire("reference", "issue-format.md")
SETUP = lire("reference", "setup-gh-cli.md")
PUSH_NEW = lire("scripts", "push_new_entries.py")
PUSH_ONE = lire("scripts", "push_entry.py")
EVALS = lire("evals.json")

print("=== Conflit de tracking : le code ne recree rien ===")
tracking = plat(section(SKILL_MD, "Conflit de tracking"))
cas("la section existe", len(tracking) > 150, "%d caracteres" % len(tracking))
cas("elle dit que RIEN n'est recree, et ce qui se passe a la place",
    "RIEN n'est recree" in tracking and "`unchanged`" in tracking and "la fiche est GARDEE" in tracking
    and "retente la meme mise a jour" in tracking, tracking[:160])
cas("elle n'annonce plus « re-create »", "re-create" not in tracking and "recree + warning" not in tracking)
cas("le code confirme : une entree suivie ne part JAMAIS en creation (issue connue -> --update)",
    'update_issue = existing.get("issue") if existing else None' in PUSH_NEW
    and 'reason": "unchanged"' in PUSH_NEW, "")

print("=== Gabarit du commentaire de mise a jour ===")
m = re.search(r'comment_body = f"(\*\*Mise a jour de l\'entree RETEX \(nouveau hash : `)\{[^}]*\}(`\)\*\*)', PUSH_ONE)
gabarit = (m.group(1) + "<8 chars>" + m.group(2)) if m else None
cas("le code emet un commentaire de mise a jour dont on sait lire le gabarit", gabarit is not None)
cas("issue-format.md montre CE gabarit, et plus l'ancien",
    gabarit is not None and gabarit in FORMAT and "a ete modifie cote partenaire" not in FORMAT
    and "_Nouveau hash" not in FORMAT, "")

print("=== Issue creee sans ses labels ===")
labels = plat(section(SKILL_MD, "Issue creee sans ses labels"))
ETAT = constante(PUSH_NEW, "ETAT_ATTENTE")
cas("la section nomme l'etat que le code emet (constante lue dans push_new_entries.py)",
    ETAT == "pending-labels" and "`%s`" % ETAT in labels, "ETAT_ATTENTE=%r" % ETAT)
cas("elle dit que ce n'est PAS un succes (dans `errors`, avec l'issue), et le rattrapage",
    "ce n'est pas un succes" in labels and "`errors`" in labels and "--relabel" in labels
    and "l'issue existe" in labels and "`labels_en_attente`" in labels, labels[:160])
cas("le droit qui manque est nomme Triage, et l'ecriture n'est pas exigee pour creer",
    "Triage" in SETUP and "n'est pas necessaire pour creer une issue" in SETUP)
cas("setup-gh-cli.md garde sa reserve : Triage suffit -- documente par GitHub, jamais verifie ici",
    re.search(r"(?i)jamais verifi", plat(SETUP)) is not None or "n'a pas ete verifi" in plat(SETUP), "")

print("=== Push interrompu ===")
inter = plat(section(SKILL_MD, "Push interrompu"))
INCERTAIN = constante(PUSH_NEW, "ETAT_INCERTAIN")
DELAI = constante(PUSH_NEW, "DELAI_AVANT_RECREATION_S")
cas("la section nomme l'etat d'incertitude que le code emet (constante lue)",
    INCERTAIN == "creation-incertaine" and ('"etat": "%s"' % INCERTAIN) in inter, "ETAT_INCERTAIN=%r" % INCERTAIN)
cas("elle dit « jamais recreee a l'aveugle », et le suivi ecrit des la creation",
    "jamais recreee a l'aveugle" in inter and "des qu'une issue est creee" in inter, inter[:120])
cas("le delai avant recreation cite par la page est CELUI du code (%s s)" % DELAI,
    isinstance(DELAI, int) and ("plus de %d min" % (DELAI // 60)) in inter, "DELAI=%r" % DELAI)

print("=== Evals ===")
cas("plus aucun eval n'exige l'acces « Write » pour labelliser (c'est Triage)",
    "(pas Write)" not in EVALS and "acces write" not in EVALS.lower().replace("l'acces write n'est pas", ""), "")

print("=== Ce que chaque demande de documentation a laisse dans une page ===")
# Chaque bloc ci-dessous a ete SUPPRIME, un a un, sur une copie du skill : aucune suite ne
# tombait. Une demande de documentation (#848 : la ligne du tableau des symptomes ; #974 : le
# tableau du mode degrade et setup-gh-cli.md ; #807 : la section « Au demarrage ») n'avait
# donc pour garde que la vigilance de celui qui relit.
_SK = plat(SKILL_MD)
cas("SKILL.md : le tableau des symptomes porte « issue creee sans aucun label » et la commande qui tranche (#848)",
    re.search(r"\| Issue creee mais \*\*sans aucun label\*\* \| `gh repo view <repo> --json viewerPermission` "
              r"\| Si `READ` : GitHub \*\*ignore silencieusement\*\* les labels", _SK), "")
_DEG = plat(section(SKILL_MD, "Droit insuffisant pour labelliser"))
cas("SKILL.md : le mode degrade « droit insuffisant » dit qui lit le droit, quand, et ce qui part quand meme (#974)",
    len(_DEG) > 300 and "`push_new_entries.py` le lit avant le premier push de chaque passage (`droit_compte`)" in _DEG
    and "`init_config.py` le dit aussi a la configuration" in _DEG and "action `pending-labels`" in _DEG
    and "Le RETEX part quand meme, complet, categorie et severite dans le corps" in _DEG, _DEG[:120])
_SETUP = plat(SETUP)
cas("setup-gh-cli.md : « Verifier son propre niveau » donne la commande, et le niveau qui suffit (#974)",
    re.search(r"Verifier son propre niveau", SETUP)
    and "gh repo view <owner>/<name> --json viewerPermission --jq .viewerPermission" in _SETUP
    and "relit donc le niveau **avant le premier push de chaque passage**" in _SETUP, "")
cas("issue-format.md : « Droits requis » dit que poser un label exige triage ou push (#974)",
    "**Droits requis** : poser un label exige le droit `triage` ou `push` sur le repo" in plat(FORMAT), "")
_DEM = plat(section(SKILL_MD, "Au demarrage"))
cas("SKILL.md : « Au demarrage » nomme le hook, quand il parle, comment le faire taire, et ce qui n'est pas verifie (#807, #845)",
    len(_DEM) > 600 and "`check_retex_present.py` (SessionStart" in _DEM
    and "**Quand il parle**" in _DEM and "`.retex-desactive`" in _DEM
    and "**Non verifie ici**" in _DEM and "`.dhse`" in _DEM, _DEM[:120])
_PN = plat(FORMAT)
cas("issue-format.md : la sortie de push_new_entries.py annonce `droit_compte` et son ordre (apres pushed, skipped, errors)",
    "`droit_compte` (droit `READ` / `NONE`, lu **avant le premier push du passage**, une seule fois)" in _PN
    and "**apres** `pushed`, `skipped` et `errors`" in _PN and "en tete de la sortie" not in _PN, "")
cas("push_new_entries.py annonce la meme clef dans sa docstring, et ne dit plus « reprend en tete »",
    '"droit_compte": {"niveau": "READ"' in PUSH_NEW and "reprend en tete" not in PUSH_NEW
    and "viennent APRES `pushed`, `skipped` et `errors`" in re.sub(r"\s+", " ", PUSH_NEW), "")

_VERROU = constante(PUSH_NEW, "VERROU_PERIME_S")
cas("SKILL.md : le verrou repris « au-dela de 5 min » est celui du code (VERROU_PERIME_S)",
    isinstance(_VERROU, int) and ("repris automatiquement au-dela de %d min" % (_VERROU // 60)) in _SK,
    "VERROU_PERIME_S=%r" % _VERROU)
_HOOK = os.path.join(SKILL, "..", "..", "hooks", "push_retex_to_github.py")
if os.path.isfile(_HOOK):
    with io.open(_HOOK, encoding="utf-8") as _f:
        _J = constante(_f.read(), "JOURNAL_MAX_OCTETS")
    cas("SKILL.md : le journal du hook « borne a 256 Kio » est celui du code (JOURNAL_MAX_OCTETS)",
        isinstance(_J, int) and ("bornee a %d Kio en gardant la fin" % (_J // 1024)) in _SK,
        "JOURNAL_MAX_OCTETS=%r" % _J)
else:
    print("  SAUTE : le hook n'est pas a cote du skill (%s)" % _HOOK)

import json as _json
_EV = _json.loads(EVALS)
_QUERIES = {e["query"][:40]: e["expected_behavior"] for e in _EV}


def _eval(debut):
    return next((v for k, v in _QUERIES.items() if k.startswith(debut)), "")


cas("evals : le contrat du push est celui d'aujourd'hui (labels_applied, pending-labels, plus de champ `labels`)",
    len(_EV) >= 19 and all(m in _eval("Je pousse depuis un compte")
                           for m in ("labels_applied", "labels_requested", "pending-labels", "n'existe plus")), "")
cas("evals : « comment savoir AVANT de pousser » cite aussi la lecture au push, sur un workspace deja configure",
    all(m in _eval("Mon compte n'a que READ") for m in
        ("init_config.py lit le droit", "DEJA configure", "droit_compte", "avant le premier push de chaque passage")), "")
cas("evals : la classification est dans le corps, et le hook de demarrage a son eval",
    "**Categorie** : <valeur> | **Severite** : <valeur>" in _eval("Sans labels, comment")
    and "check_retex_present.py" in _eval("Au demarrage de Claude Code")
    and ".retex-desactive" in _eval("Au demarrage de Claude Code"), "")
cas("evals : le rattrapage lit le droit UNE fois et ne tente rien sous READ",
    "lit le droit UNE fois" in _eval("J'ai enfin obtenu le droit Triage")
    and "Tant que le droit est READ, rien n'est tente" in _eval("J'ai enfin obtenu le droit Triage"), "")

echecs = [n for n, ok, _ in RESULTATS if not ok]
print("\n%d/%d cas OK" % (len(RESULTATS) - len(echecs), len(RESULTATS)))
if echecs:
    print("ECHECS : " + ", ".join(echecs))
sys.exit(1 if echecs else 0)
