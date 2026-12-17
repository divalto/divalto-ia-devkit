#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Invariants de coherence du catalogue de regles.

La table `RULES` n'est PAS lue par le moteur : elle ne sert qu'a valider les codes
passes a `--rules`. Le comportement reel vit dans les dictionnaires `rule_map` de
chaque dispatcher et dans la severite codee en dur de chaque `check_*`. Rien
n'empeche donc les deux de deriver -- et c'est exactement ce qui s'est produit :
`R07` a ete declaree, documentee, et n'a jamais eu d'implementation.

Ces tests verrouillent les invariants qui rendent le catalogue digne de confiance.
Une regle annoncee qui ne s'execute pas est pire qu'une regle absente : un agent
croit disposer d'un controle qu'il n'a pas.

Lancer :
    py linting-diva-code/tests/test_coherence_catalogue.py
"""
import importlib.util
import io
import json
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
LINT = os.path.join(SKILL, "scripts", "lint_diva.py")
SKILL_MD = os.path.join(SKILL, "SKILL.md")

# `CI01`, `P09` et `S17` sont HORS JEU PAR DEFAUT : le SKILL.md les traite dans leur propre
# table, jamais dans les listes par severite. L'exemption porte sur ces listes seules --
# elles doivent rester citees quelque part dans la page, et l'invariant 7 le verifie.
# `S17` (declaration jamais citee) y est entree par decision : un nettoyage, lance a la demande.
HORS_DEFAUT = {"CI01", "P09", "S17"}

# Regles actives non encore documentees dans reference/*.md -- dette CONNUE et GELEE.
# Ce test bloque la 10e : toute nouvelle regle doit etre documentee. Ne JAMAIS
# allonger cette liste pour faire passer le test -- documenter la regle a la place.
DETTE_DOC = {"D12", "D13", "D14", "F02", "F03", "Z14", "Z15", "Z16"}


def codes_cites(texte):
    """Codes de regle cites dans un texte, plages `E12-E21` developpees.

    Une table ecrit des plages, pas des codes un a un : un inventaire qui ne les developpe
    pas conclut a tort qu'une regle du milieu de plage est absente.
    """
    vus = set()
    for pref, deb, fin in re.findall(
            r"\b([A-Z]{1,3})(\d{2})-(?:[A-Z]{1,3})?(\d{2})\b", texte):
        for n in range(int(deb), int(fin) + 1):
            vus.add("%s%02d" % (pref, n))
    for c in re.findall(r"\b([A-Z]{1,3}\d{2})\b", texte):
        vus.add(c)
    return vus

def sans_accents(texte):
    """Le texte sans accents : « 94 règles, dont 11 contrôles » se lit comme « 94 regles, dont 11 controles »."""
    t = unicodedata.normalize("NFKD", texte)
    return "".join(c for c in t if not unicodedata.combining(c))


def charge():
    spec = importlib.util.spec_from_file_location("_lint", LINT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["_lint"] = mod
    spec.loader.exec_module(mod)
    return mod


def dispatch_reel(src, mod):
    """{code: {extensions ou la regle est reellement cablee}} d'apres les rule_map."""
    ext_de = {f.__name__: e for e, f in mod.DISPATCHERS.items()}
    out = {}
    for m in re.finditer(r"def (lint_\w+)\(.*?\n(.*?)\n    for rule_id", src, re.S):
        fn, corps = m.group(1), m.group(2)
        for code in re.findall(r'"([A-Z]+\d+)":\s*lambda', corps):
            out.setdefault(code, set()).add(ext_de.get(fn, fn))
    return out


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    mod = charge()
    src = io.open(LINT, encoding="utf-8").read()
    fails = []

    def check(label, cond, detail=""):
        print(("OK   " if cond else "FAIL ") + label + ("" if cond else "  -> " + detail))
        if not cond:
            fails.append(label)

    declarees = set(mod.RULES)
    dispatchees = dispatch_reel(src, mod)
    actives = set(dispatchees)

    # 1. aucune regle morte : declaree au catalogue mais jamais executee
    mortes = sorted(declarees - actives)
    check("aucune regle MORTE (declaree dans RULES, jamais dispatchee)",
          not mortes,
          "%s -- soit implementer, soit sortir de RULES et marquer *V2*" % mortes)

    # 2. aucune regle fantome : dispatchee sans etre declaree
    fantomes = sorted(actives - declarees)
    check("aucune regle FANTOME (dispatchee sans declaration dans RULES)",
          not fantomes, "%s" % fantomes)

    # 3. RULES['types'] doit decrire les extensions REELLEMENT cablees
    ecarts = []
    for code in sorted(actives & declarees):
        reel = sorted(dispatchees[code])
        dit = sorted(mod.RULES[code].get("types") or [])
        if reel != dit:
            ecarts.append("%s declare %s execute %s" % (code, dit, reel))
    check("RULES['types'] == extensions reellement dispatchees",
          not ecarts, " | ".join(ecarts))

    # 4. la severite declaree doit etre celle qui est emise
    emis = {}
    for m in re.finditer(r'"rule":\s*"([A-Z]+\d+)",\s*"severity":\s*"(\w+)"', src):
        emis.setdefault(m.group(1), set()).add(m.group(2))
    mauvais = []
    for code, sv in sorted(emis.items()):
        declaree = mod.RULES.get(code, {}).get("severity")
        if declaree and (len(sv) > 1 or declaree not in sv):
            mauvais.append("%s declare %s emet %s" % (code, declaree, sorted(sv)))
    check("severite declaree == severite emise", not mauvais, " | ".join(mauvais))

    # 5. les regles V2 (reportees) ne doivent PAS etre declarees dans RULES
    #    -- c'est la convention du skill, et c'est celle que R07 violait.
    skill = io.open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read()
    m = re.search(r"Necessitent analyse semantique ou cross-file\s*:\s*([^\r\n]+)", skill)
    v2 = set()
    if m:
        for tok in re.findall(r"([A-Z]+)(\d+)(?:-[A-Z]*(\d+))?", m.group(1)):
            fam, a, b = tok[0], int(tok[1]), tok[2]
            for n in range(a, (int(b) if b else a) + 1):
                v2.add("%s%02d" % (fam, n))
    check("la liste V2 du SKILL.md a pu etre lue", bool(v2), "regex a vide")
    intruses = sorted(v2 & declarees)
    check("aucune regle V2 declaree dans RULES", not intruses,
          "%s -- une regle reportee ne doit pas figurer au catalogue actif" % intruses)

    # 6. toute regle active doit etre documentee dans reference/*.md
    ref = os.path.join(SKILL, "reference")
    doc = "".join(io.open(os.path.join(ref, f), encoding="utf-8").read()
                  for f in sorted(os.listdir(ref)) if f.endswith(".md"))
    nondoc = {c for c in actives if not re.search(r"\b" + c + r"\b", doc)}
    nouvelles = sorted(nondoc - DETTE_DOC)
    check("aucune NOUVELLE regle non documentee dans reference/*.md",
          not nouvelles,
          "%s -- documenter la regle (ne pas l'ajouter a DETTE_DOC)" % nouvelles)
    resorbees = sorted(DETTE_DOC - nondoc)
    check("DETTE_DOC a jour (pas de regle documentee restee dans la liste)",
          not resorbees,
          "%s desormais documentee(s) : les retirer de DETTE_DOC" % resorbees)

    # 7. les tables de synthese du SKILL.md citent toutes les regles du dictionnaire.
    # C'est le sommaire que lit le partenaire, et le seul endroit qu'aucun des six
    # invariants precedents ne regardait. La demande etait de GENERER ces tables ; le
    # devkit n'a pas d'etape de build chez le partenaire, et un invariant qui refuse le
    # decrochage donne la meme garantie en tournant a chaque execution de cette suite.
    md = io.open(SKILL_MD, encoding="utf-8").read()
    cites = codes_cites(md)
    jamais = sorted(c for c in declarees if c not in cites)
    check("toute regle declaree est citee quelque part dans le SKILL.md",
          not jamais,
          "%s -- le partenaire lit ce sommaire ; une regle qui n'y figure pas "
          "n'existe pas pour lui" % jamais)

    for sev, motif in (("error", "**Errors**"), ("warning", "**Warnings**"),
                       ("info", "**Infos**")):
        ligne = next((l for l in md.splitlines() if l.startswith(motif)), "")
        cites_sev = codes_cites(ligne) & declarees
        attendus = {c for c in declarees
                    if mod.RULES[c]["severity"] == sev} - HORS_DEFAUT
        manquants = sorted(attendus - cites_sev)
        intrus = sorted({c for c in cites_sev
                         if mod.RULES[c]["severity"] != sev} - HORS_DEFAUT)
        check("liste %s du SKILL.md exacte" % motif.strip("*"),
              ligne and not manquants and not intrus,
              "manquent %s ; severite differente %s" % (manquants, intrus))

    # 7c. la table PAR TYPE cite les regles de chaque extension.
    # L'invariant 7 ne regardait que les listes par severite : retirer `E12-E21` de la
    # ligne `.dhsf` le laissait vert, c'est-a-dire exactement le defaut
    # garde ici -- une table qui omet une regle.
    for ext in (".dhsf", ".dhsp", ".dhsq"):
        ligne = next((l for l in md.splitlines()
                      if l.startswith("| `%s` |" % ext)), "")
        cites_ext = codes_cites(ligne) & declarees
        attendus = {c for c in declarees
                    if ext in (mod.RULES[c].get("types") or [])} - HORS_DEFAUT
        manquants = sorted(attendus - cites_ext)
        # Symetrique de l'invariant 7 : ne compter que les manquants laissait passer une
        # ligne fourre-tout (`S01-S12, E01-E21`) ou une ligne qui annonce des regles d'un
        # AUTRE type. Une table trop large est aussi fausse qu'une table trop courte.
        intrus = sorted(c for c in cites_ext
                        if ext not in (mod.RULES[c].get("types") or []))
        check("table par type : ligne %s complete" % ext,
              ligne and not manquants,
              "manquent %s" % manquants)
        check("table par type : ligne %s sans intrus" % ext,
              ligne and not intrus,
              "%s ne s'appliquent pas a %s" % (intrus, ext))

    # 7d. l'exemption elle-meme est gardee.
    # Le README dit « une exemption qui couvrirait les deux desarmerait le controle ».
    # Rien ne s'y opposait : gonfler HORS_DEFAUT suffisait a rendre n'importe quelle
    # regle invisible aux verifications ci-dessus. `DETTE_DOC`, a deux metres, est gardee
    # par un cas anti-croissance ; celle-ci ne l'etait pas.
    check("HORS_DEFAUT ne contient QUE les trois regles hors jeu par defaut",
          HORS_DEFAUT == {"CI01", "P09", "S17"},
          "%s -- ne jamais allonger cette liste pour faire passer le test"
          % sorted(HORS_DEFAUT))
    # On lit le MECANISME (`REGLES_HORS_DEFAUT`, la liste que le linter applique),
    # pas le libelle `desc`. Reformuler une description ne doit pas pouvoir desarmer
    # l'exemption -- et un `or not hors_jeu_reel` la desarmait des que la lecture rendait
    # l'ensemble vide.
    hors_jeu_reel = set(getattr(mod, "REGLES_HORS_DEFAUT", ()))
    check("l'exemption est EXACTEMENT celle que le linter applique",
          hors_jeu_reel and HORS_DEFAUT == hors_jeu_reel,
          "test : %s | code : %s" % (sorted(HORS_DEFAUT), sorted(hors_jeu_reel)))

    # 7e. la table « Hors jeu par defaut » du SKILL.md nomme exactement l'exemption.
    # Les listes par severite excluent ces regles : cette table est leur seul sommaire.
    # Retirer `S17` de la table laissait la suite verte -- il restait cite ailleurs.
    lignes_md = md.splitlines()
    debut = next((k for k, l in enumerate(lignes_md) if l.startswith("**Hors jeu par defaut**")), None)
    table_hd = set()
    for l in (lignes_md[debut + 1:] if debut is not None else []):
        if l.startswith("|"):
            m = re.match(r"\|\s*`(\w+)`\s*\|", l)
            if m:
                table_hd.add(m.group(1))
        elif table_hd:
            break
    check("table Hors jeu par defaut du SKILL.md exacte",
          debut is not None and table_hd == hors_jeu_reel,
          "table : %s | linter : %s" % (sorted(table_hd), sorted(hors_jeu_reel)))

    # 8. le nombre de regles annonce est celui du dictionnaire, et les controles CI n'y sont comptes
    # qu'une fois. La description disait « 93 anti-patterns ... et aux 11 controles qualite CI » :
    # les 11 CI etaient deja dans les 93, comptes deux fois. Le compte est repris dans la
    # description, dans le resume du catalogue et dans CATALOG.md : les trois sont confrontes.
    n_ci = sum(1 for c in declarees if c.startswith("CI"))
    attendu = (len(declarees), n_ci)
    m = re.search(r"description: >\s*\n(.*?)\n---", md, re.S)
    desc = " ".join(m.group(1).split()) if m else ""
    lu = re.search(r"(\d+) regles, dont (\d+) controles qualite CI", sans_accents(desc))
    check("description du SKILL.md : %d regles, dont %d controles CI" % attendu,
          lu and (int(lu.group(1)), int(lu.group(2))) == attendu,
          "lu : %r" % ((lu.groups() if lu else "aucun compte au format attendu"),))
    racine_skills = os.path.dirname(SKILL)
    catalogue = os.path.join(racine_skills, "discovering-skills", "reference", "catalog.json")
    resume = json.load(io.open(catalogue, encoding="utf-8"))["skills"]["linting-diva-code"]["summary"]
    lu = re.search(r"(\d+) regles, dont (\d+) controles CI", sans_accents(resume))
    check("resume du catalogue : %d regles, dont %d controles CI" % attendu,
          lu and (int(lu.group(1)), int(lu.group(2))) == attendu, "resume : %s" % resume)
    catalog_md = os.path.join(os.path.dirname(racine_skills), "instructions", "CATALOG.md")
    if os.path.isfile(catalog_md):
        # Les deux lignes du skill, trouvees par son NOM, pas par leurs mots : le paragraphe qui suit
        # le titre « ### `linting-diva-code` », et la ligne de l'index « | `linting-diva-code` | ».
        # Une ligne reformulee, ou dont le compte a disparu, tombe ici au lieu d'echapper.
        cm = io.open(catalog_md, encoding="utf-8").read().splitlines()
        lignes = {}
        for k, l in enumerate(cm):
            if l.strip() == "### `linting-diva-code`":
                lignes["paragraphe"] = next((s for s in cm[k + 1:] if s.strip()), "")
            elif l.startswith("| `linting-diva-code` |"):
                lignes["index"] = l
        comptes = {}
        for nom in ("paragraphe", "index"):
            m = re.search(r"(\d+) regles, dont (\d+) controles CI", sans_accents(lignes.get(nom, "")))
            comptes[nom] = (int(m.group(1)), int(m.group(2))) if m else None
        check("CATALOG.md (paragraphe et index du skill) : %d regles, dont %d controles CI" % attendu,
              comptes == {"paragraphe": attendu, "index": attendu}, "comptes : %s" % comptes)
    else:
        print("     (CATALOG.md absent de cette installation : non confronte)")

    print()
    print("  declarees=%d  actives=%d  dette doc=%d" % (len(declarees), len(actives), len(nondoc)))
    print("=== " + ("TOUS OK" if not fails else "%d ECHEC(S)" % len(fails)) + " ===")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
