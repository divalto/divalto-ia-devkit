#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""La taxonomie « suffixe -> cible FK -> zoom -> module » dit-elle vrai, et une seule fois ?

#957 : un partenaire a cherche « la table des depots » et l'a trouvee par l'exemple de cette
taxonomie (`Depo` -> T017, zoom 9057 : juste). Mais la meme table se trompait ailleurs, et
`suggest_nature.py --name RacCpt` proposait ses erreurs a 0.97, donc d'office au CP3 de
`creating-diva-entity` :
  * `Cpt` et `Col` -> zoom 9055, qui est la « Classe de commission » ; `Axe` -> zoom 9056, le
    « Code langue » (le standard a plusieurs zooms de plan comptable et d'axes) ;
  * le module de controle deduit `Gttmchk<cible>` n'existe pas pour C3, C5, C4 (`cctmchk<cible>`)
    ni pour PAR (`pvtmchkpar`) ;
  * `Get_T057_Lib` n'existe pas (le module des codes postaux rend la ville) ;
  * trois copies divergentes de la table (SKILL.md, `reference/taxonomie-suffixes.md`, et
    `binding-zoom-to-field/reference/fk-pattern.md`, qui donnait `Cpt` -> T027 / zoom 9067, la
    grille transporteur, et `TiCod` -> zoom 9000, les articles) ; `fk-pattern.md` libellait aussi
    T014 et T027 a tort.

Decision : la table du script est la seule source ; la page en donne un extrait confronte au script,
les autres pages y renvoient. Elle n'est pas promue en annuaire des tables. Ses consommateurs -- les
deux generateurs de Module Check et la regle Z15 du linter -- ne portent plus de table de cibles : des
tables mesurees sur 182 des 1 264 modules de controle du pack X.13 p223a laissaient dehors des cibles
legitimes (ART, SOC, PRJAP), et le nom `Gttmchk<cible>` n'est celui que d'une famille de modules sur 17
(mesure du 2026-11-01). Ils lisent le module de controle
dans les sources du client (`--search-dir`) : un cas verifie qu'aucune table n'y reste et que les deux
generateurs lisent le module comme cette suite (`mesure_lib_find`), un cas pack qu'ils ecrivent le
module qui definit `Find_<cible>` et les avertissements que la mesure du pack annonce.

Quatre cas confrontent la table au pack quand `DIVA_PACK_SOURCES` (sources : `a5tczoom.dhsp`, modules
de controle) et `DIVA_PACK_FICHIERS` (dictionnaires `.dhsd`) le designent ; sans elles ils ne sont
pas joues, la sortie le dit, et ils n'entrent pas dans le compte.

Lancer :
    py managing-diva-dictionaries/tests/test_taxonomie_fk.py
"""
import ast
import importlib.util
import io
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SKILLS = os.path.dirname(SKILL)
SCRIPT = os.path.join(SKILL, "scripts", "suggest_nature.py")
PAGE = os.path.join(SKILL, "reference", "taxonomie-suffixes.md")
SKILL_MD = os.path.join(SKILL, "SKILL.md")
FK_PATTERN = os.path.join(SKILLS, "binding-zoom-to-field", "reference", "fk-pattern.md")
SOURCES = os.environ.get("DIVA_PACK_SOURCES", "")
FICHIERS = os.environ.get("DIVA_PACK_FICHIERS", "")
CAS, NON_JOUES = [], []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(chemin):
    return io.open(chemin, encoding="utf-8").read()


def module():
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("suggest_nature_taxo", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def table():
    m = module()
    return {suf: m.enrich_fk_target(e) for suf, e in m.SUFFIX_FK_TARGET.items()}


@cas("#957 -- les donnees : Cpt, Col, Axe sans zoom ; modules cctmchkc3 / c5 / c4 et pvtmchkpar ; Cpostal sans "
     "fonction de libelle")
def cas_donnees():
    t = table()
    for suf in ("Cpt", "Col", "Axe"):
        assert t[suf]["zoom_num"] is None, "%s : zoom %s" % (suf, t[suf]["zoom_num"])
    attendu = {"Cpt": "cctmchkc3.dhop", "Col": "cctmchkc3.dhop", "Axe": "cctmchkc5.dhop", "Jnl": "cctmchkc4.dhop",
               "Caisse": "pvtmchkpar.dhop", "Pay": "Gttmchkt013.dhop"}
    faux = {s: t[s]["module_dhop"] for s, v in attendu.items() if t[s]["module_dhop"] != v}
    assert not faux, faux
    assert t["Cpostal"]["get_lib_fn"] is None and t["Pay"]["get_lib_fn"] == "Get_T013_Lib", t["Cpostal"]
    assert all("module" not in e and "lib" not in e for e in t.values()), "une clef interne sort du script"
    return "%d suffixes" % len(t)


@cas("Decision (une seule source) -- l'extrait de reference/taxonomie-suffixes.md dit ce que dit le script ; "
     "la page dit qu'elle n'est pas un annuaire des tables")
def cas_extrait():
    t = table()
    page = lire(PAGE).splitlines()
    debut = next((i for i, l in enumerate(page) if l.startswith("| Suffixe | Cible FK | Zoom | Module |")), None)
    assert debut is not None, "en-tete de l'extrait introuvable dans la page"
    lignes = []
    for l in page[debut + 2:]:
        if not l.startswith("|"):
            break
        lignes.append(l)
    assert lignes, "extrait vide"
    ecarts = []
    for l in lignes:
        c = [x.strip() for x in l.strip().strip("|").split("|")]
        for suf in re.findall(r"`(\w+)`", c[0]):
            e = t.get(suf)
            if e is None:
                ecarts.append("%s : absent du script" % suf)
                continue
            zoom = "--" if e["zoom_num"] is None else str(e["zoom_num"])
            fiab = "%d %%" % round(e["confidence"] * 100)
            vu = (c[1].split()[0], c[2], c[3].strip("`"), c[4])
            if vu != (e["target"], zoom, e["module_dhop"], fiab):
                ecarts.append("%s : page %s, script %s" % (suf, vu, (e["target"], zoom, e["module_dhop"], fiab)))
    assert not ecarts, ecarts
    texte = " ".join(lire(PAGE).split())
    assert "ce n'est pas un annuaire des tables" in texte and "ISO-8859-1" in texte, \
        "la page ne dit plus qu'elle n'est pas un annuaire, ni ou chercher une table (dictionnaire en ISO-8859-1)"
    return "%d lignes conformes" % len(lignes)


@cas("Decision (une seule source) -- aucune autre copie : ni le SKILL.md ni fk-pattern.md (binding-zoom-to-field) ne "
     "recopient la table")
def cas_pas_de_copie():
    sk = lire(SKILL_MD)
    assert not re.search(r"\b\w+->(T\d{3}|C\d)\b", sk), re.findall(r"\b\w+->(?:T\d{3}|C\d)[^,)]*", sk)
    fk = lire(FK_PATTERN)
    s4 = re.search(r"(?ms)^## 4\..*?(?=^## )", fk)
    assert s4 and not re.search(r"(?m)^\| `", s4.group(0)), "fk-pattern.md section 4 recopie encore la table"
    assert "managing-diva-dictionaries" in s4.group(0) and "suggest_nature.py" in s4.group(0), "renvoi absent"
    # Les renvois ne tournent pas en rond : aucune page ne dit plus que fk-pattern.md PORTE la taxonomie.
    renvois = [(n, l) for n, p in (("managing-diva-dictionaries/SKILL.md", SKILL_MD),
                                   ("binding-zoom-to-field/SKILL.md", os.path.join(SKILLS, "binding-zoom-to-field",
                                                                                   "SKILL.md")),
                                   ("generating-objet-metier/SKILL.md", os.path.join(SKILLS, "generating-objet-metier",
                                                                                     "SKILL.md")),
                                   ("fk-pattern.md", FK_PATTERN))
               for l in lire(p).splitlines()
               if re.search(r"fk-pattern\.md.*\+ taxonomie suffixes|taxonomie des suffixes y sont", l)]
    assert not renvois, "renvoi circulaire vers fk-pattern.md pour la taxonomie : %s" % renvois
    return "SKILL.md, fk-pattern.md, renvois"


@cas("#957 -- fk-pattern.md ne libelle plus T014 « Zones geographiques » ni T027 « Conditions de reglement »")
def cas_libelles():
    fk = lire(FK_PATTERN)
    assert "| `T014` | `Gttmchkt014.dhop` | Libelle code tarif |" in fk, "T014"
    assert "| `T027` | `Gttmchkt027.dhop` | Grille transporteur |" in fk, "T027"
    assert "Zones geographiques" not in fk and "Conditions de reglement" not in fk, "ancien libelle"
    return "T014, T027"


# Les consommateurs de la cible FK -- les deux generateurs de Module Check et la regle Z15 du linter -- ne portent
# plus aucune table de cibles mesuree sur un pack : ils lisent le module de controle dans les sources du client
# (--search-dir). Chaque generateur garde sa copie de la lecture (un skill n'importe rien d'un autre) :
# `sans_commentaire` et `mesure_lib_find` sont celles de cette suite ; `modules_de_controle` et `resoudre_cible` sont
# les memes d'un generateur a l'autre. Lus par ast, sans importer les scripts (le generateur s'arrete a l'import sans
# Jinja2).
CONSOMMATEURS = ("binding-zoom-to-field/scripts/dhsp_add_fk.py", "generating-objet-metier/scripts/generate_mchk.py",
                 "linting-diva-code/scripts/lint_diva.py")
GENERATEURS = CONSOMMATEURS[:2]
CETTE_SUITE = "managing-diva-dictionaries/tests/test_taxonomie_fk.py"
TABLES_RETIREES = ("MODULE_CIBLE", "CC_EXEMPT", "SANS_LIB", "SANS_FIND", "FIND_MULTI", "_Z15_MODULE_CIBLE",
                   "_Z15_EXEMPT_TARGETS")
FORME_CIBLE = re.compile(r"^(T\d+|C\d+|PAR)$")


def arbre(rel):
    return ast.parse(lire(os.path.join(SKILLS, *rel.split("/"))))


def tables_de_cibles(rel):
    """(noms de tables retirees encore affectes, litteraux qui portent au moins trois chaines de forme cible --
    `T013`, `C3`, `PAR` -- en cle de dict ou en element de set, liste ou tuple) : une copie renommee compte."""
    noms, litteraux = [], []
    for n in ast.walk(arbre(rel)):
        if isinstance(n, (ast.Assign, ast.AnnAssign)):
            cibles = n.targets if isinstance(n, ast.Assign) else [n.target]
            noms += [c.id for c in cibles if isinstance(c, ast.Name) and c.id in TABLES_RETIREES]
        elts = n.keys if isinstance(n, ast.Dict) else n.elts if isinstance(n, (ast.Set, ast.List, ast.Tuple)) else []
        chaines = sorted(e.value for e in elts if isinstance(e, ast.Constant) and isinstance(e.value, str)
                         and FORME_CIBLE.match(e.value))
        if len(chaines) >= 3:
            litteraux.append("ligne %d : %s" % (n.lineno, chaines[:6]))
    return noms, litteraux


def corps(rel, nom):
    """La signature et le corps de la fonction `nom` du script `rel`, docstring exclue (elle seule peut differer), ou
    None si le script ne la definit pas."""
    for n in arbre(rel).body:
        if isinstance(n, ast.FunctionDef) and n.name == nom:
            c = list(n.body)
            if c and isinstance(c[0], ast.Expr) and isinstance(c[0].value, ast.Constant) \
                    and isinstance(c[0].value.value, str):
                c = c[1:]
            return "|".join([ast.dump(n.args)] + [ast.dump(s) for s in c])
    return None


@cas("Decision (lire le standard du client) -- les consommateurs de la cible FK (generateurs de Module Check de "
     "binding-zoom-to-field et generating-objet-metier, regle Z15 du linter) ne portent plus aucune table de cibles, "
     "pas meme renommee ; les deux generateurs lisent le module comme cette suite (sans_commentaire, "
     "mesure_lib_find), et de la meme facon l'un que l'autre (modules_de_controle, parametres_find, resoudre_cible)")
def cas_consommateurs():
    ecarts = []
    for rel in CONSOMMATEURS:
        noms, litteraux = tables_de_cibles(rel)
        ecarts += ["%s : table %s" % (rel, n) for n in noms] + ["%s : table de cibles %s" % (rel, l) for l in litteraux]
    for nom in ("sans_commentaire", "mesure_lib_find"):
        reference = corps(CETTE_SUITE, nom)
        assert reference, "%s absente de cette suite" % nom
        ecarts += ["%s : %s absente, ou differente de celle de cette suite" % (rel, nom)
                   for rel in GENERATEURS if corps(rel, nom) != reference]
    for nom in ("modules_de_controle", "parametres_find", "resoudre_cible"):
        copies = [corps(rel, nom) for rel in GENERATEURS]
        if None in copies or copies[0] != copies[1]:
            ecarts.append("%s : absente d'un generateur, ou differente de l'un a l'autre" % nom)
    assert not ecarts, ecarts
    return "%d consommateurs sans table, lecture identique dans les %d generateurs" % (len(CONSOMMATEURS),
                                                                                     len(GENERATEURS))


def norm(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()


def mots(s):
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", s)
    return {w for w in re.split(r"[^a-z0-9]+", norm(s)) if len(w) >= 4 and w not in {"table", "code", "libelle"}}


def proches(a, b):
    return any(x[:5] == y[:5] for x in a for y in b)


def zooms():
    out = {}
    with open(os.path.join(SOURCES, "a5tczoom.dhsp"), "rb") as f:
        for l in f.read().decode("iso-8859-1").splitlines():
            m = re.match(r"^\s*Const\s+C_ZOOM_(\w+?)_(\d+)\s*=\s*(\d+)\s*;?(.*)$", l)
            if m:
                out[int(m.group(3))] = (m.group(1), m.group(4).strip())
    return out


def cas_pack_sources():
    """Chaque module annonce existe en source, porte la fonction de recherche et la fonction de libelle annoncees ;
    chaque zoom annonce est une constante d'a5tczoom.dhsp."""
    assert os.path.isdir(SOURCES), "DIVA_PACK_SOURCES ne designe pas un dossier : %s" % SOURCES
    noms = {n.lower(): n for n in os.listdir(SOURCES)}
    z, ecarts = zooms(), []
    for suf, e in table().items():
        src = noms.get(e["module_dhop"].lower().replace(".dhop", ".dhsp"))
        if not src:
            ecarts.append("%s : %s sans source" % (suf, e["module_dhop"]))
            continue
        with open(os.path.join(SOURCES, src), "rb") as f:
            code = f.read().decode("iso-8859-1")
        for fn in (e["find_fn"], e["get_lib_fn"]):
            if fn and not re.search(r"(?im)^\s*public\s+function\s+\w*\s*%s\b" % re.escape(fn), code):
                ecarts.append("%s : %s absente de %s" % (suf, fn, src))
        if e["zoom_num"] is not None and e["zoom_num"] not in z:
            ecarts.append("%s : zoom %s absent d'a5tczoom.dhsp" % (suf, e["zoom_num"]))
    assert not ecarts, ecarts
    # Les constantes de zoom que la page cite -- une constante, une famille `C_ZOOM_<Fam>_*`, ou une plage
    # `C_ZOOM_<Fam>_<n1>` a `_<n2>` -- existent dans a5tczoom.dhsp, avec ce nom et ce numero.
    page = lire(PAGE)
    cites = []
    for fam, n1, n2 in re.findall(r"`C_ZOOM_([A-Za-z]+)_(\d+)` a `_(\d+)`", page):
        cites += [(fam, n) for n in range(int(n1), int(n2) + 1)]
    cites += [(fam, int(n)) for fam, n in re.findall(r"`C_ZOOM_([A-Za-z]+)_(\d+)`", page)]
    familles = re.findall(r"`C_ZOOM_([A-Za-z]+)_\*`", page)
    assert cites or familles, "la page ne cite plus aucune constante de zoom"
    faux = sorted({"C_ZOOM_%s_%d" % (fam, n) for fam, n in cites if z.get(n, ("",))[0] != fam})
    faux += ["C_ZOOM_%s_*" % f for f in familles if not any(v[0] == f for v in z.values())]
    assert not faux, "constantes de zoom citees par la page, absentes d'a5tczoom.dhsp sous ce nom : %s" % faux

    return "%d suffixes : modules, fonctions et zooms presents" % len(table())


def cas_pack_dictionnaire():
    """Le zoom annonce designe la table annoncee (son nom de constante ou son commentaire partage un mot avec le
    libelle ou le NomOdbc de la table au dictionnaire) ; les libelles de fk-pattern.md section 3 sont ceux du
    dictionnaire."""
    assert os.path.isdir(SOURCES) and os.path.isdir(FICHIERS), "DIVA_PACK_SOURCES / DIVA_PACK_FICHIERS"
    tables = {}
    for n in sorted(os.listdir(FICHIERS)):
        if not n.lower().endswith(".dhsd"):
            continue
        with open(os.path.join(FICHIERS, n), "rb") as f:
            ls = f.read().decode("iso-8859-1").splitlines()
        for i, l in enumerate(ls):
            m = re.match(r"^Nom=([^,]+),([^,]+),1\s*$", l)
            if m:
                odbc = next((x[8:].strip() for x in ls[i + 1:i + 6] if x.startswith("NomOdbc=")), "")
                tables.setdefault(m.group(1).strip().lower(), (m.group(2).strip(), odbc))
    z, ecarts = zooms(), []
    for suf, e in table().items():
        lib, odbc = tables.get(e["target"].lower(), ("", ""))
        assert lib, "%s : table %s absente des dictionnaires" % (suf, e["target"])
        if e["zoom_num"] is not None:
            nom, com = z[e["zoom_num"]]
            if not proches(mots(nom) | mots(com), mots(lib) | mots(odbc)):
                ecarts.append("%s : zoom %s (%s) pour %s (%s)" % (suf, e["zoom_num"], nom, e["target"], lib))
    for cible, libelle in re.findall(r"(?m)^\| `(T\d{3})` \| `[^`]+` \| ([^|]+)\|", lire(FK_PATTERN)):
        lib, odbc = tables.get(cible.lower(), ("", ""))
        if not proches(mots(libelle), mots(lib) | mots(odbc)):
            ecarts.append("fk-pattern.md : %s « %s », dictionnaire « %s »" % (cible, libelle.strip(), lib))
    assert not ecarts, ecarts
    return "zooms et libelles conformes au dictionnaire"


def publique(noms, module, fn):
    """`fn` est une fonction publique du source du module `module` (dans DIVA_PACK_SOURCES)."""
    src = noms.get(module.lower().replace(".dhop", ".dhsp"))
    if not src:
        return False
    with open(os.path.join(SOURCES, src), "rb") as f:
        code = f.read().decode("iso-8859-1")
    return bool(re.search(r"(?im)^\s*public\s+function\s+\w*\s*%s\b" % re.escape(fn), code))


def cas_pack_fonctions_fk():
    """fk-pattern.md section 3 : chaque fonction qu'elle dit appelee par le pattern (`..._<CIBLE>...`) est publique
    dans le module d'au moins une cible de sa table, `Find_<CIBLE>` dans celui de chacune ; une cible qu'elle dit
    sans fonction de libelle n'en a pas."""
    assert os.path.isdir(SOURCES), "DIVA_PACK_SOURCES ne designe pas un dossier : %s" % SOURCES
    s3 = re.search(r"(?ms)^## 3\..*?(?=^## )", lire(FK_PATTERN))
    assert s3, "section 3 de fk-pattern.md introuvable"
    phrase = next((l for l in s3.group(0).splitlines() if l.startswith("Les fonctions")), "")
    gabarits = re.findall(r"`(\w*<CIBLE>\w*)(?:\([^`]*\))?`", phrase)
    cibles = re.findall(r"(?m)^\| `(T\d{3})` \| `([^`]+)` \|", s3.group(0))
    assert gabarits and cibles, "phrase des fonctions ou table de la section 3 introuvable"
    noms = {n.lower(): n for n in os.listdir(SOURCES)}
    ecarts = ["%s : publique dans aucun module de la section 3" % g for g in gabarits
              if not any(publique(noms, m, g.replace("<CIBLE>", c)) for c, m in cibles)]
    ecarts += ["Find_%s absente de %s" % (c, m) for c, m in cibles if not publique(noms, m, "Find_%s" % c)]
    sans_lib = re.search(r"\(([^()]*)n'en ont pas\)", phrase)
    ecarts += ["Get_%s_Lib existe, la page dit le contraire" % c
               for c in re.findall(r"`(T\d{3})`", sans_lib.group(1) if sans_lib else "")
               if publique(noms, "gttmchk%s.dhop" % c.lower(), "Get_%s_Lib" % c)]
    assert not ecarts, ecarts
    return "%d fonctions sur %d cibles" % (len(gabarits), len(cibles))


def sans_commentaire(l):
    """La ligne DIVA sans son commentaire `;` (hors chaine entre apostrophes)."""
    dedans = False
    for i, c in enumerate(l):
        if c == "'":
            dedans = not dedans
        elif c == ";" and not dedans:
            return l[:i]
    return l


def mesure_lib_find(chemin, cible):
    """(Get_<cible>_Lib publique ?, parametres de Find_<cible> sans valeur par defaut, ou None si pas de Find public)."""
    with open(chemin, "rb") as f:
        lignes = f.read().decode("iso-8859-1").splitlines()
    lib = any(re.match(r"(?i)^\s*public\s+function\s+(\w+\s+)?Get_%s_Lib\b" % re.escape(cible), l) for l in lignes)
    i = next((k for k, l in enumerate(lignes)
              if re.match(r"(?i)^\s*public\s+function\s+(\w+\s+)?Find_%s\s*\(" % re.escape(cible), l)), None)
    if i is None:
        return lib, None
    entete, k = lignes[i], i
    while ")" not in sans_commentaire(entete) and k + 1 < len(lignes) and k - i < 5:
        k += 1
        entete += " " + lignes[k]
    m = re.search(r"\((.*?)\)", sans_commentaire(entete))
    params = [p.strip().lstrip("&").strip() for p in (m.group(1).split(",") if m else [])]
    defaut = {}
    for l in lignes[k + 1:]:
        code = sans_commentaire(l)
        if re.match(r"(?i)^\s*beginf\b", code):
            break
        d = re.match(r"^\s*\d+\s+(\w+)\b(.*)$", code)
        if d:
            defaut.setdefault(d.group(1).lower(), "=" in d.group(2))
    return lib, tuple(p for p in params if p and not defaut.get(p.lower(), False))


# Cibles d'autres familles de modules que `gttmchk`, une cible qu'aucun module ne porte, et une cible dont la
# Find_ n'a pas de parametre `context` (gttmchkalogrp1 au pack X.13 p223a).
AUTRES_CIBLES = ("C3REV", "CETS", "ACTIONREL", "ART", "C6", "ALOGRP1")


def porte_context(chemin, cible):
    """La Find_<cible> publique de `chemin` a-t-elle un parametre `context` ? En-tete lu sur cinq lignes au plus,
    commentaires retires -- lecture de cette suite, independante des generateurs."""
    with open(chemin, "rb") as f:
        lignes = f.read().decode("iso-8859-1").splitlines()
    i = next((k for k, l in enumerate(lignes)
              if re.match(r"(?i)^\s*public\s+function\s+(\w+\s+)?Find_%s\s*\(" % re.escape(cible), l)), None)
    entete = " ".join(sans_commentaire(l) for l in lignes[i:i + 6])
    m = re.search(r"\((.*?)\)", entete)
    return "context" in [p.strip().lstrip("&").strip().lower() for p in (m.group(1).split(",") if m else [])]
MCHK_VIDE = "; Module Check ZZPACK\r\nModule   \"gtpmficsql.dhop\"\r\nRecord GTFDD.dhsd ZZPACK ZZPACK_INIT\r\n"


def mesure_pack(cibles):
    """{CIBLE: (module .dhop, Get_<CIBLE>_Lib publique ?, parametres sans defaut ou None) ou None} : le module
    `<ff>tmchk<cible>.dhsp` de DIVA_PACK_SOURCES qui definit Find_<CIBLE> en public (a defaut, le premier qui porte
    ce nom), lu par mesure_lib_find -- sans passer par les generateurs."""
    noms = sorted(os.listdir(SOURCES))
    out = {}
    for c in cibles:
        rx = re.compile(r"(?i)^[a-z0-9]{2}tmchk%s\.dhsp$" % re.escape(c.lower()))
        trouves = [(n, mesure_lib_find(os.path.join(SOURCES, n), c)) for n in noms if rx.match(n)]
        retenus = [t for t in trouves if t[1][1] is not None] or trouves
        out[c] = None if not retenus else (retenus[0][0].lower()[:-len(".dhsp")] + ".dhop",) + retenus[0][1]
    return out


def lancer_generateurs(cibles):
    """{generateur: (modules ecrits, texte ecrit, avertissements)} : les deux generateurs lances sur les cibles avec
    --search-dir = DIVA_PACK_SOURCES, une FK par cible."""
    import json
    import shutil
    import subprocess
    import tempfile
    rep = tempfile.mkdtemp(prefix="taxo_pack_")
    fks = [a for i, c in enumerate(cibles) for a in ("--fk", "Zz%d:%s" % (i, c))]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    out = {}
    try:
        p = os.path.join(rep, "zzpack.dhsp")
        with open(p, "wb") as f:
            f.write(MCHK_VIDE.encode("iso-8859-1"))
        lancements = {
            GENERATEURS[0]: [p, ["--path", p, "--src-table", "ZZPACK", "--no-backup"]],
            GENERATEURS[1]: [os.path.join(rep, "zzgen.dhsp"),
                             ["--params", "--domaine", "Retail", "--entite", "FamZz", "--table", "RtlZzFam",
                              "--description", "Essai", "--ce", "Ce1,5", "--msg-non-trouve", "1", "--champ-cle",
                              "ZzCod", "--output", os.path.join(rep, "zzgen.dhsp")]],
        }
        for rel, (sortie, args) in lancements.items():
            r = subprocess.run([sys.executable, "-B", os.path.join(SKILLS, *rel.split("/"))] + args + fks
                               + ["--search-dir", SOURCES], capture_output=True, env=env, cwd=rep)
            texte = r.stdout.decode("utf-8", "replace")
            assert r.returncode == 0 and "{" in texte, "%s : code %s, %s" % (rel, r.returncode,
                                                                           r.stderr.decode("utf-8", "replace")[-300:])
            js = json.loads(texte[texte.index("{"):])
            ecrit = open(sortie, "rb").read().decode("iso-8859-1")
            modules = {m.lower() for m in re.findall(r'(?im)^\s*Module\s+"([^"]+)"', ecrit)}
            out[rel] = (modules, ecrit, js.get("avertissements") or [])
    finally:
        shutil.rmtree(rep, ignore_errors=True)
    return out


def cas_pack_lib_find():
    """Les generateurs lances sur le pack (--search-dir) ecrivent, pour les cibles de la taxonomie et des cibles
    d'autres familles, le module qui definit Find_<cible> -- celui de la table du script pour les cibles de la
    taxonomie --, les appels que ce module permet, et les avertissements libelle / arite / module absent que
    mesure_lib_find annonce, ni plus ni moins."""
    assert os.path.isdir(SOURCES), "DIVA_PACK_SOURCES ne designe pas un dossier : %s" % SOURCES
    taxo = {e["target"].upper(): e["module_dhop"].lower() for e in table().values()}
    cibles = sorted(set(taxo) | set(AUTRES_CIBLES))
    mesure = mesure_pack(cibles)
    ecarts = ["%s : la taxonomie dit %s, le pack %s" % (c, m, mesure[c] and mesure[c][0])
              for c, m in sorted(taxo.items()) if not mesure[c] or mesure[c][0] != m]
    noms_bas = {n.lower(): n for n in os.listdir(SOURCES)}
    for rel, (modules, ecrit, avs) in lancer_generateurs(cibles).items():
        attendus = {m[0] for m in mesure.values() if m}
        if not attendus <= modules:
            ecarts.append("%s : modules manquants %s" % (rel, sorted(attendus - modules)))
        en_trop = {m for m in modules if "tmchk" in m and "tmchk000" not in m} - attendus
        if en_trop:
            ecarts.append("%s : modules inventes %s" % (rel, sorted(en_trop)))
        nb = 0
        for c in cibles:
            m = mesure[c]
            lib, requis = (m[1], m[2]) if m else (False, None)
            for fn, voulu in (("Find_%s(" % c, requis is not None), ("Get_%s_Lib" % c, lib)):
                if (fn in ecrit) != voulu:
                    ecarts.append("%s : %s %s" % (rel, fn, "absente" if voulu else "ecrite a tort"))
            appel = re.search(r"Find_%s\(([^)\n]*)\)" % re.escape(c), ecrit) if requis is not None else None
            if appel and ("context=true" in appel.group(1)) != porte_context(
                    os.path.join(SOURCES, noms_bas[m[0][:-len(".dhop")] + ".dhsp"]), c):
                ecarts.append("%s : %s, context=true %s" % (rel, appel.group(0), "ecrit a tort" if "context=true"
                                                             in appel.group(1) else "absent"))
            a_lib = [a for a in avs if "aucune fonction de libelle livree pour la cible %s " % c in a]
            a_ari = [a for a in avs if a.startswith("Find_%s attend " % c)]
            a_mod = [a for a in avs if "aucun module de controle ne porte la cible %s " % c in a]
            voulu = {"libelle": bool(m) and not lib, "module absent": not m,
                     "arite": bool(requis) and len(requis) > 1}
            for nom, vu in (("libelle", a_lib), ("module absent", a_mod), ("arite", a_ari)):
                if bool(vu) != voulu[nom]:
                    ecarts.append("%s : %s, avertissement %s %s" % (rel, c, nom, "manquant" if voulu[nom] else "en trop"))
            if a_ari and "attend %d parametres (%s)" % (len(requis), ", ".join(requis)) not in a_ari[0]:
                ecarts.append("%s : %s, arite annoncee %s, mesuree %s" % (rel, c, a_ari[0], requis))
            nb += len(a_lib) + len(a_ari) + len(a_mod) + (1 if m and requis is None else 0)
        if nb != len(avs):
            ecarts.append("%s : %d avertissements, %d attendus : %s" % (rel, len(avs), nb, avs))
    assert not ecarts, ecarts[:12]
    return "%d cibles (%d de la taxonomie), %d sans module, %d sans fonction de libelle, %d recherches a plusieurs " \
        "parametres -- les deux generateurs conformes" % (
            len(cibles), len(taxo), sum(1 for m in mesure.values() if not m),
            sum(1 for m in mesure.values() if m and not m[1]),
            sum(1 for m in mesure.values() if m and m[2] and len(m[2]) > 1))


if SOURCES:
    CAS.append(("Pack -- modules, fonctions et zooms annonces existent ; les constantes de zoom citees par la "
                "page aussi (DIVA_PACK_SOURCES)", cas_pack_sources))
    CAS.append(("Pack -- les fonctions que fk-pattern.md section 3 dit appelees par le pattern sont "
                "publiques dans le module de ses cibles (DIVA_PACK_SOURCES)", cas_pack_fonctions_fk))
    CAS.append(("Pack -- les generateurs lances avec --search-dir sur le pack ecrivent le module qui definit "
                "Find_<cible> (celui de la taxonomie pour ses cibles) et les avertissements libelle / arite / module "
                "absent de la mesure du pack (DIVA_PACK_SOURCES)", cas_pack_lib_find))
else:
    NON_JOUES.append("modules, fonctions et zooms confrontes au pack : DIVA_PACK_SOURCES non defini")
    NON_JOUES.append("fonctions de fk-pattern.md section 3 confrontees au pack : DIVA_PACK_SOURCES non "
                     "defini")
    NON_JOUES.append("generateurs lances sur le pack : DIVA_PACK_SOURCES non defini")
if SOURCES and FICHIERS:
    CAS.append(("Pack -- chaque zoom designe la table annoncee ; libelles de fk-pattern.md (DIVA_PACK_FICHIERS)",
                cas_pack_dictionnaire))
else:
    NON_JOUES.append("zooms et libelles confrontes au dictionnaire : DIVA_PACK_SOURCES et DIVA_PACK_FICHIERS requis")


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            print("  OK   %s\n         -> %s" % (titre, fn()))
        except AssertionError as e:
            echecs.append(titre)
            print("  ECHEC %s\n         %s" % (titre, str(e)[:500]))
        except Exception as e:
            echecs.append(titre)
            print("  ERREUR %s\n         %s: %s" % (titre, type(e).__name__, str(e)[:500]))
    for n in NON_JOUES:
        print("  (non joue) %s" % n)
    print("\nBILAN : %d/%d cas OK" % (len(CAS) - len(echecs), len(CAS)) if not echecs
          else "\nBILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
    return 1 if echecs else 0


if __name__ == "__main__":
    raise SystemExit(main())
