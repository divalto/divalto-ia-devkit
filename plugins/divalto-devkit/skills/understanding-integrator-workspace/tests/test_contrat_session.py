#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Le contrat de session est la seule source du standard, du specifique et de la version.

Ces cas balaient TOUT le plugin : le contrat appartient a ce skill, ses consommateurs sont
partout. Ce que la suite refuse de laisser revenir :

  * defaut « le skill ignore ce que le workspace sait deja » (#666, #732, #756, #790, #1041...) --
    `{CHEMIN_ERP_STANDARD}` etait utilise dans une quinzaine de skills sans qu'aucun ne dise
    d'ou il venait : chacun re-supposait un standard unique a un chemin par defaut. Chaque page
    qui utilise une valeur du contrat y renvoie, dans le SKILL.md de son skill ou en place ;
  * regle -- les sections `[cheminStd]` / `[cheminSpe]` / `[cheminAO]` sont
    un specifique de partenaire : le plugin ne les cite plus (un implicite n'a pas de sections) ;
  * decision -- la casse d'un chemin Harmony est sans effet : aucune page ne la dit fragile ;
  * #961 -- `versioncible` n'est jamais donnee comme la version de l'ERP.

Lancer : py understanding-integrator-workspace/tests/test_contrat_session.py
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SKILLS = os.path.dirname(SKILL)
PLUGIN = os.path.dirname(SKILLS)

VALEUR = re.compile(r"[{<]CHEMIN_(?:ERP_STANDARD|SPECIFIQUE)[}>]")
# Un catalogue cite les descriptions des autres skills : il ne resout rien lui-meme.
EXEMPTES = {"discovering-skills": "catalogue des skills, recopie leurs descriptions"}

RESULTATS = []


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition), detail))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom,
                           ("  -- " + detail) if detail and not condition else ""))


def fichiers_texte(racine):
    for dossier, sous, noms in os.walk(racine):
        sous[:] = [s for s in sous if s != "__pycache__" and not s.startswith(".")]
        if os.sep + "tests" in dossier + os.sep and dossier.startswith(SKILLS):
            # les tests citent les valeurs pour les verifier
            if os.path.basename(dossier) == "tests" or (os.sep + "tests" + os.sep) in dossier + os.sep:
                continue
        for nom in noms:
            if nom.endswith((".md", ".py", ".json", ".j2", ".txt")):
                yield os.path.join(dossier, nom)


def lire(chemin):
    try:
        with open(chemin, encoding="utf-8") as f:
            return f.read()
    except UnicodeDecodeError:
        return ""


def renvoie(texte):
    return "understanding-integrator-workspace" in texte and "contrat de session" in texte


# --- Chaque usage d'une valeur du contrat dit d'ou elle vient ----------------------------
sans_renvoi = []
for skill in sorted(os.listdir(SKILLS)):
    base = os.path.join(SKILLS, skill)
    if not os.path.isdir(base) or skill == os.path.basename(SKILL) or skill in EXEMPTES:
        continue
    skill_md = lire(os.path.join(base, "SKILL.md"))
    for chemin in fichiers_texte(base):
        t = lire(chemin)
        if VALEUR.search(t) and not renvoie(skill_md) and not renvoie(t):
            sans_renvoi.append(os.path.relpath(chemin, SKILLS))
cas("chaque page qui utilise {CHEMIN_ERP_STANDARD} / {CHEMIN_SPECIFIQUE} renvoie au contrat",
    not sans_renvoi, "sans renvoi : %s" % sans_renvoi)

page = os.path.join(SKILL, "reference", "contrat-session.md")
cas("la page du contrat existe et nomme les quatre valeurs",
    os.path.isfile(page) and all(v in lire(page) for v in
                                 ("{CHEMIN_SPECIFIQUE}", "{CHEMIN_ERP_STANDARD}", "version ERP", "connexions")),
    page)

# --- Le standard est une liste de lignes a plat : jamais un sous-chemin accole -----------------
# Mesure : le pack livre est a plat (`Sources/<pack>/a5tczoom.dhsp`, `Fichiers/<pack>/gtfdd.dhsd`) ;
# `{CHEMIN_ERP_STANDARD}\A5\source\a5tczoom.dhsp` supposait une arborescence par module que le
# partenaire n'a pas, et ne dit pas laquelle des lignes (correctif, pack, fichiers) prefixer.
SOUS_CHEMIN = re.compile(r'[{<]CHEMIN_ERP_STANDARD[}>][\\/](?!")')
accoles = [os.path.relpath(c, PLUGIN) for c in fichiers_texte(PLUGIN) if SOUS_CHEMIN.search(lire(c))]
cas("decision : aucun sous-chemin accole a {CHEMIN_ERP_STANDARD} (premiere copie trouvee, R-13)",
    not accoles, "%s" % accoles)

# --- #1007 : les consommateurs SQL prennent la connexion de LEUR porte ------------------------
usages = {"syncing-diva-sql": "connexions.harmony", "querying-client-sql": "connexions.ado_net"}
mal = []
for skill, cle in usages.items():
    t = re.sub(r"\s+", " ", lire(os.path.join(SKILLS, skill, "SKILL.md")))
    if cle not in t or not re.search(r"jamais(?:\*\*)? l'hote de (?:la ligne )?`//<hote>/<base>`", t):
        mal.append(skill)
cas("#1007 : la synchro lit la porte Harmony, les requetes la porte ADO.NET, jamais l'hote de l'implicite",
    not mal, "%s" % mal)

# --- Decision : pas de sections [cheminStd] ------------------------------------------------
sections = [os.path.relpath(c, PLUGIN) for c in fichiers_texte(PLUGIN)
            if re.search(r"\[chemin(?:Std|Spe|AO)\]", lire(c))]
cas("decision : le plugin ne cite plus de section [cheminStd] / [cheminSpe] / [cheminAO]",
    not sections, "%s" % sections)

# --- Decision : la casse ne casse rien -------------------------------------------------------
fragiles = [os.path.relpath(c, PLUGIN) for c in fichiers_texte(PLUGIN)
            if re.search(r"fonctionne sur certains postes mais pas sur d'autres|\*\*tout en minuscule\*\*"
                         r"|casse lowercase|Casse version", lire(c))]
cas("decision : aucune page ne dit la casse d'un chemin versionne fragile", not fragiles, "%s" % fragiles)

# --- #961 : versioncible n'est pas la version de l'ERP ---------------------------------------
exemples = [os.path.relpath(c, PLUGIN) for c in fichiers_texte(PLUGIN)
            if re.search(r'versioncible="X\.1[0-3]"', lire(c))]
cas("#961 : aucun exemple ne donne versioncible egale a une version d'ERP (X.10-X.13)",
    not exemples, "%s" % exemples)

# --- R-17 : ce qui confirme une version, et ce qui ne fait que la proposer ---------------------
r17 = re.sub(r"\s+", " ", lire(os.path.join(SKILL, "SKILL.md")))
manque = [libelle for libelle, motif in (
    ("un nom ne confirme pas", r"un nom de workspace ou de pack tape par l'utilisateur ne vaut pas confirmation"),
    ("le service pack se propose", r"2NN -> X\.\(NN-10\).{0,120}se \*\*propose\*\*"),
    ("la confirmation vaut pour le sous-agent, pas la consigne seule",
     r"\*\*confirmation de l'utilisateur\*\* vaut pour ses sous-agents ; une version ecrite dans une consigne sans confirmation ne vaut rien"),
    ("la doc du langage sans confirmation", r"`search_documentation`.{0,200}sans confirmation"),
    ("avant X.7 : les sources", r"\*\*Projet anterieur a X\.7\*\*.{0,120}sources du standard de sa version"),
    ("migration : chaque version se confirme", r"\*\*Migration\*\*.{0,120}Chacune se confirme"),
) if not re.search(motif, r17)]
cas("decisions R-17 (#628 #703 #739 #784 #955) : confirmer, proposer, transmettre", not manque, "%s" % manque)

echecs = [n for n, ok, _ in RESULTATS if not ok]
print("\n%d/%d cas OK" % (len(RESULTATS) - len(echecs), len(RESULTATS)))
sys.exit(1 if echecs else 0)
