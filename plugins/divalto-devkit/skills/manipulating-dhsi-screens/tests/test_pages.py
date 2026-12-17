#!/usr/bin/env python3
"""Les pages du skill disent ce qui est etabli, et le disent comme le script le fait.

1. execution-imprime.md : la documentation n'etablit le rejeu a chaque impression que pour les
   traitements Avant et Apres ; rien ne l'etend au traitement Avant gestion ni a « tout
   traitement » d'un bloc.
2. Les citations du standard sont mot pour mot (`'List_coupure'&ToString(system.Zpage)`).
3. Le compte de `XmiSetAttribut` (304) dit qu'il est hors commentaire, partout ou il est cite.
4. composer-champ.md : chaque etape de la recette a son outil -- les actions nommees existent dans
   dhsi_modify.py (ajouter-enregistrement declare l'instance, l'editeur Xwin restant l'autre voie),
   le `[champ]` reste a l'editeur Xwin ; l'exemple du standard est decrit avec la cle qui nomme
   vraiment sa procedure (`diva_avantgestion`).
5. Les pages, SKILL.md et les evals ne citent que les actions du script ; `[enregistrements]` et
   l'ordre des cles d'un bloc sont decrits par ce qui est mesure, sans sens tire d'un champ.
6. Le § 6 d'execution-imprime.md ne range plus l'Avant gestion sous « ne doit pas se repeter » ;
   DHSI11 est un ecart a la forme du standard, pas une erreur de structure.
7. ajouter-enregistrement : la taille et le nombre de champs sont dits par un comportement et une
   mesure, pas par une nature ; l'eval « prenom + nom » declare l'instance par le script.
8. La description du skill annonce la declaration d'une instance, sans perdre un declencheur.
9. composer-champ.md : l'instance est aussi declaree dans le code du masque (Public Record, l'une
   des deux formes mesurees : 3 des 9 masques) ; le critere des 43 affectations est dit, et
   pourquoi 61 est un autre compte ; rien n'est dit de la compilation.
10. comparer-modifier.md : un .dhoq declare n'est pas verifie ; un traitement s'ecrit entre `"`.
11. composer-champ.md : les commandes patch_file.py de l'etape 2, jouees telles qu'ecrites sur des
   masques fabriques, posent le Public Record avant la premiere procedure ou fonction du [diva],
   sans la procedure de l'etape 3, sur un [diva] sans procedure et sur une surcharge.
13. editions-dhvw.md : les champs d'en-tete et les signatures sont ceux de compare_dhvw.py, les
   mesures et la limite sont dites, aucun sens n'est prete a la version ni aux octets hors des
   quatre champs ; la page dit ce qui est compare (pages comprises), les enregistrements de
   texte non lus, l'edition coupee et le flux '$$' qui porte 1f 9d 90.
14. editions-dhvw.md et SKILL.md : un EMR_EXTTEXTOUTW en index de glyphes qui porte un caractere
   est refuse (mesure et specification citees) ; --textes a deux editions et --positions a une
   sont un usage incorrect.

Lancer :
    py manipulating-dhsi-screens/tests/test_pages.py
"""
import ast
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fabrique as F  # noqa: E402

SKILL = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
REF = os.path.join(SKILL, "reference")

cas = F.Cas()


def lire(nom):
    return io.open(os.path.join(REF, nom), encoding="utf-8").read()


def plat(t):
    return " ".join(re.sub(r"[*`]", "", t).split())


def section(texte, numero):
    m = re.search(r"(?ms)^## %d\. .*?(?=^## |\Z)" % numero, texte)
    return m.group(0) if m else ""


def actions_ecriture():
    src = io.open(os.path.join(SKILL, "scripts", "dhsi_modify.py"), encoding="utf-8").read()
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "ACTIONS_ECRITURE"
                                             for t in n.targets):
            return [e.value for e in n.value.elts]
    return []


@cas("1. execution-imprime.md : le rejeu est dit pour les traitements Avant et Apres, jamais "
     "etendu a l'Avant gestion ni a tout traitement")
def cas1():
    page = lire("execution-imprime.md")
    s2, s4 = plat(section(page, 2)), plat(section(page, 4))
    assert s2 and s4, "sections 2 / 4 introuvables"
    assert "les traitements Avant et Après sont dans la boucle de l'algorithme" in s2, s2[:400]
    assert "« Ymig applique toujours le même algorithme lorsqu'il procède à l'impression d'un " \
           "bloc »" in s2, "la phrase de la documentation n'est plus citee telle quelle"
    for refuse in ("un point de traitement s'exécute à chaque fois",
                   "chaque impression d'un bloc :", "Avant gestion ne s'exécute qu'une fois",
                   "dans le traitement d'un bloc imprimé plusieurs fois"):
        assert refuse not in s2, "section 2 : %s" % refuse
    assert "combien de fois le traitement d'un bloc s'exécute" not in s4, s4[:300]
    assert "combien de fois les traitements Avant et Après d'un bloc s'exécutent" in s4
    return "sections 2 et 4 : Avant et Apres seulement"


@cas("2. Citation du standard mot pour mot (pvii001a)")
def cas2():
    p = plat(lire("execution-imprime.md"))
    assert "'List_coupure'&ToString(system.Zpage)" in p and "'List_coupure' & ToString" not in p
    return "'List_coupure'&ToString(system.Zpage)"


@cas("3. Le compte de XmiSetAttribut est dit hors commentaire, partout")
def cas3():
    vus = []
    for nom in sorted(os.listdir(REF)) + ["../SKILL.md"]:
        t = plat(io.open(os.path.join(REF, nom), encoding="utf-8").read())
        for m in re.finditer(r"\b304\b", t):
            suite = t[m.end():m.end() + 60]
            assert "hors commentaire" in suite, "%s : « 304%s »" % (nom, suite)
            vus.append(nom)
    assert len(vus) >= 3, "moins de citations que prevu : %s" % vus
    return "%d citations : %s" % (len(vus), sorted(set(vus)))


@cas("4. composer-champ.md : chaque etape a un outil qui existe ; le [champ] reste a Xwin ; "
     "l'exemple decrit la vraie cle")
def cas4():
    t = lire("composer-champ.md")
    actions = actions_ecriture()
    assert actions, "ACTIONS_ECRITURE introuvable dans dhsi_modify.py"
    lignes = [plat(l) for l in t.splitlines() if l.startswith("| ") and "---" not in l]
    table = {l.split("|")[1].strip(): l.split("|")[2].strip() for l in lignes[1:]}
    cites = set(re.findall(r"--action ([a-z-]+)", " ".join(table.values())))
    assert cites and cites <= set(actions), "actions citees %s, livrees %s" % (cites, actions)
    assert {"ajouter-enregistrement", "set-cle-bloc"} <= cites, cites
    champ = [v for k, v in table.items() if "[champ]" in k]
    assert champ and "l'éditeur Xwin" in champ[0], table
    instance = [v for k, v in table.items() if "[enregistrements]" in k]
    assert instance and instance[0].startswith("dhsi_modify.py --action ajouter-enregistrement ") \
        and "--dictionnaire" in instance[0] and "l'éditeur Xwin" in instance[0] and \
        "« Pour ajouter un enregistrement à la liste, garnissez les zones Dictionnaire, " \
        "Enregistrement et Instance puis cliquez sur le bouton Ajouter. »" in instance[0], table
    traitement = [v for k, v in table.items() if "diva_avant=" in k]
    assert traitement and "set-cle-bloc" in traitement[0] and "l'éditeur Xwin" in traitement[0], \
        table
    p = plat(t)
    assert 'diva_avantgestion="Bloc_2_Av"' in p, "l'exemple ne dit pas quelle cle nomme Bloc_2_Av"
    for refuse in ("la forme de nom des traitements Avant de bloc",
                   "se posent dans l'éditeur Xwin, ou par une modification d'attribut existant"):
        assert refuse not in p, refuse
    return "actions %s ; [champ] -> Xwin" % sorted(cites)


def pages_et_skill():
    noms = sorted(f for f in os.listdir(REF) if f.endswith(".md"))
    return [(n, io.open(os.path.join(REF, n), encoding="utf-8").read()) for n in noms] + \
        [("SKILL.md", io.open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read()),
         ("evals.json", io.open(os.path.join(SKILL, "evals.json"), encoding="utf-8").read())]


@cas("5. Les pages ne citent que les actions du script ; elles ecrivent ce qui est mesure de "
     "[enregistrements] (pas d'instance « de travail » tiree du 2e champ) et de l'ordre des cles "
     "d'un bloc")
def cas5():
    actions = set(actions_ecriture()) | {"validate"}
    for nom, t in pages_et_skill():
        cites = set(re.findall(r"--action[ \\]+([a-z-]+)", t))
        assert cites <= actions, "%s cite %s, le script n'a que %s" % (nom, cites - actions,
                                                                    sorted(actions))
        p = plat(t)
        for refuse in ("instance de travail", "sans table", "deuxième champ vide)",
                       "l'ordre des clés d'un bloc est le même dans tout le standard"):
            assert refuse not in p, "%s : %s" % (nom, refuse)
    cm = plat(lire("comparer-modifier.md"))
    assert "43 paires sur 253 ne s'y rencontrent jamais" in cm and \
        "0 bloc sur 13 374 les porte tous deux" in cm, "ordre des cles : la mesure n'est pas dite"
    st = plat(lire("structure-dhsi.md"))
    assert "le 2e champ vide dans 5 598 lignes" in st and "<table>" not in st, st[:200]
    return "actions citees connues ; mesures dites"


@cas("6. Le § 6 d'execution-imprime.md et DHSI11 disent ce qui est etabli")
def cas6():
    page = lire("execution-imprime.md")
    assert re.search(r"(?m)^## 6\. Ne faire agir un traitement qu'à la première page : formes du "
                     r"standard$", page), "titre du § 6"
    assert "ne doit pas se répéter" not in section(page, 6)
    for nom, t in (("SKILL.md", io.open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read()),
                   ("comparer-modifier.md", lire("comparer-modifier.md"))):
        p = plat(t)
        assert "écart neuf à la forme du standard (DHSI11)" in p, nom
        assert not re.search(r"erreur de structure nouvelle \([^)]*DHSI11", p), nom
    return "§ 6 sans « garde » ; DHSI11 = ecart a la forme du standard"


@cas("7. ajouter-enregistrement : la taille et le nombre de champs sont dits par ce que fait le "
     "script et ce qui est mesure, sans nature ni sens prete a un champ ; l'eval prenom + nom suit")
def cas7():
    for nom, t in pages_et_skill():
        p = plat(t).lower()
        for refuse in ("la taille est la taille=", "drapeau", "taille perimee", "taille périmée"):
            assert refuse not in p, "%s : %s" % (nom, refuse)
    cm = plat(lire("comparer-modifier.md"))
    for exige in ("le script écrit la Taille= de la table lue dans le dictionnaire passé par "
                  "--dictionnaire, jamais recopiée d'un autre masque, comme l'action add-record du "
                  "skill manipulating-dhsf-screens",
                  "le 5e champ égale cette Taille= dans 4 146 lignes sur 6 148 (plus petit 1 968, "
                  "plus grand 34)",
                  "761 masques n'ont que des lignes à 6 champs, 45 que des lignes à 5, aucun ne "
                  "mélange les deux, 5 ont la section vide",
                  "a ses 8 lignes égales à la Taille= du dictionnaire X.13",
                  "« S'il n'est pas précisé, son nom est le même que celui de l'enregistrement »"):
        assert exige in cm, exige
    evals = __import__("json").loads(io.open(os.path.join(SKILL, "evals.json"),
                                             encoding="utf-8").read())
    prenom = [e for e in evals if "prenom" in e["query"].lower()]
    assert len(prenom) == 1 and any("--action ajouter-enregistrement" in b
                                    for b in prenom[0]["expected_behavior"]), prenom
    return "comportement + mesure ; eval prenom + nom -> ajouter-enregistrement"


DECLENCHEURS = ("masque d'impression", ".dhsi", "edition", "facture", "bordereau", "texte riche",
                "colonne", "comparer deux versions", "quel programme imprime", "XmiSetAttribut",
                "traitement d'un bloc", "composer un champ", "comparer deux editions .dhvw",
                "DivaltoViewer")
INSTANCE = "declarer une instance dans [enregistrements]"


def description_frontmatter(texte):
    """La description du frontmatter, en scalaire plat ou en bloc plie (`>-`, un seul paragraphe :
    lignes jointes par une espace, comme YAML le lit). None si elle manque."""
    lignes = texte.split("\n---", 1)[0].splitlines()
    for i, l in enumerate(lignes):
        if l.startswith("description:"):
            v = l[len("description:"):].strip()
            if v[:1] not in (">", "|"):
                return v
            suite = []
            for s in lignes[i + 1:]:
                if s[:1] not in (" ", "\t"):
                    break
                suite.append(s.strip())
            return " ".join(suite)
    return None


@cas("8. La description (frontmatter et when_to_use du catalogue) annonce la declaration d'une "
     "instance, sans perdre un declencheur, sous 1 024 caracteres")
def cas8():
    skill = io.open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read()
    desc = description_frontmatter(skill)
    assert desc, "description du frontmatter introuvable"
    assert len(desc) <= 1024, len(desc)
    manquants = [x for x in DECLENCHEURS + (INSTANCE,) if x not in desc]
    assert not manquants, manquants
    catalogue = os.path.join(SKILL, "..", "discovering-skills", "reference", "catalog.json")
    if os.path.isfile(catalogue):
        e = __import__("json").loads(io.open(catalogue, encoding="utf-8").read())["skills"][
            "manipulating-dhsi-screens"]
        assert e["description"] == desc, "catalogue : description desynchronisee"
        assert INSTANCE in e["when_to_use"], e["when_to_use"]
        for cle in ("when_to_use", "summary"):
            assert ".dhvw" in e[cle] and "DivaltoViewer" in e[cle], "catalogue %s : %s" % (cle, e[cle])
    return "%d caracteres, %d declencheurs" % (len(desc), len(DECLENCHEURS) + 1)


@cas("9. composer-champ.md et l'eval prenom + nom : l'instance est declaree aussi dans le code du "
     "masque (Public Record, l'une des deux formes mesurees, par patch_file.py) ; le critere des "
     "43 est dit ; rien n'est dit de la compilation")
def cas9():
    t = lire("composer-champ.md")
    p = plat(t)
    lignes = [plat(l) for l in t.splitlines() if l.startswith("| ") and "---" not in l]
    table = {l.split("|")[1].strip(): l.split("|")[2].strip() for l in lignes[1:]}
    record = [(k, v) for k, v in table.items() if "Public Record" in k]
    assert len(record) == 1 and "[enregistrements]" not in record[0][0] and \
        record[0][1].startswith("patch_file.py du skill writing-diva-files"), table
    for exige in ('Public Record "ppfdd.dhsd" pplib pplib', "la ligne 629 du masque",
                  "ppiiecr001.dhsi ligne 629, l'une des deux formes mesurées (3 masques sur 9 ; "
                  "les 6 autres écrivent Public Record <dico>.dhsd <nom>)",
                  "ligne Public Record de son [diva], placée avant la première procédure du "
                  "[diva] (43 sur 43, 9 instances distinctes)",
                  '3 des 9 masques l\'écrivent Public Record "<dico>.dhsd" <enregistrement> '
                  "<instance>",
                  "les 6 autres sans guillemets et avec un seul nom",
                  "porte un & et au moins deux données x.y distinctes",
                  "61 affectations dans 15 masques : ce n'est pas le même compte",
                  "13 affectations dont le membre droit ne nomme qu'une donnée x.y et 5 qui n'en "
                  "nomment aucune"):
        assert exige in p, exige
    for refuse in ("C'est la forme mesurée", "avant la procédure qui compose",
                   "<ligne de la procédure>", "après la première procédure"):
        assert refuse not in p, refuse
    # Aucun effet sur la compilation n'est mesure ni documente : la page n'en dit rien, quelle que
    # soit la phrase (« Sans cette declaration, le masque ne se compile pas » ne nomme pas Record).
    assert "compil" not in t.lower(), "composer-champ.md parle de compilation"
    evals = __import__("json").loads(io.open(os.path.join(SKILL, "evals.json"),
                                             encoding="utf-8").read())
    prenom = [e for e in evals if "prenom" in e["query"].lower()][0]["expected_behavior"]
    forme = 'Public Record "<dico>.dhsd" <enregistrement> <instance>'
    assert forme in p, "la recette ne donne pas la forme %s" % forme
    assert any(forme in b and "patch_file.py" in b
               and "l'une des deux formes mesurees (3 masques sur 9 ; les 6 autres ecrivent "
                   "Public Record <dico>.dhsd <nom>)" in b
               and "avant la premiere procedure ou fonction du [diva]" in b for b in prenom), prenom
    assert not any("la forme du standard" in b or "avant la procedure" in b for b in prenom), prenom
    assert "la forme du standard" not in p, "la forme du standard (singulier, hors titre)"
    return "etape Public Record -> patch_file.py ; 3 des 9 ; critere et 61 dits ; pas de compilation"


@cas("10. comparer-modifier.md : un .dhoq declare n'est pas verifie ; set-cle-bloc ecrit entre "
     "guillemets et refuse les apostrophes")
def cas10():
    cm = plat(lire("comparer-modifier.md"))
    for exige in ("Pour un .dhoq, le nom déclaré n'est pas vérifié : le script ne cherche pas le "
                  "RecordSql",
                  "les 2 359 valeurs des trois traitements le sont (diva_avant 872, diva_apres "
                  "1 035, diva_avantgestion 452 ; aucune entre ')",
                  "sauf pour set-cle-bloc, qui refuse '...'"):
        assert exige in cm, exige
    return ".dhoq non verifie ; 2 359 valeurs entre guillemets"


PATCH = os.path.join(SKILL, "..", "writing-diva-files", "scripts", "patch_file.py")
DECL = re.compile(r"(?i)^\s*(?:(?:public|private|protected)\s+)?(?:procedure|function)\b")
LIGNE_RECORD = 'Public Record "zzdd.dhsd" zz zz'


def commandes_etape2():
    """Les commandes patch_file.py de la ligne 2 du tableau « Qui fait quoi », telles qu'ecrites."""
    rangs = [l for l in lire("composer-champ.md").splitlines()
             if l.startswith("| ") and "Public Record" in l.split("|")[1]]
    assert len(rangs) == 1, rangs
    return re.findall(r"`(patch_file\.py [^`]*)`", rangs[0])


def jouer(commande, masque, contenu):
    """(code, sortie, lignes lues, index de la cible) : la commande de la page, ses gabarits
    remplis d'apres l'option qui les precede -- --path le masque, --anchor et --expect-content le
    texte de la cible, --line son numero, --content-file la ligne a inserer. La cible : la
    premiere procedure ou fonction du [diva], a defaut le [/diva] qui le ferme."""
    lignes = open(masque, "rb").read().decode("latin-1").split("\r\n")
    i = [k for k, l in enumerate(lignes) if l.strip().lower() == "[diva]"][0]
    j = [k for k in range(i + 1, len(lignes)) if lignes[k].strip().lower() == "[/diva]"][0]
    cible = ([k for k in range(i + 1, j) if DECL.match(lignes[k])] + [j])[0]
    valeurs = {("--path", "<masque>"): masque,
               ("--anchor", "<ligne de la première procédure ou fonction du [diva]>"): lignes[cible],
               ("--line", "<N>"): str(cible + 1),
               ("--expect-content", "<texte exact de la ligne N>"): lignes[cible],
               ("--content-file", "<fichier UTF-8 qui porte la ligne Public Record>"): contenu}
    jetons = re.findall(r'"[^"]*"|<[^>]*>|\S+', commande)
    assert jetons[0] == "patch_file.py", jetons
    args = []
    for option, jeton in zip(jetons, jetons[1:]):
        nu = jeton[1:-1] if jeton.startswith('"') else jeton
        args.append(valeurs[(option, nu)] if nu.startswith("<") else nu)
    r = subprocess.run([sys.executable, "-B", PATCH] + args, capture_output=True,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    return (r.returncode, r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace"),
            lignes, cible)


@cas("11. composer-champ.md, etape 2 : les commandes patch_file.py de la page, jouees telles "
     "qu'ecrites, posent le Public Record avant la premiere procedure ou fonction du [diva] -- "
     "sans la procedure de l'etape 3, [diva] sans procedure, surcharge dont le [diva_base] "
     "repete la ligne")
def cas11():
    assert os.path.isfile(PATCH), "patch_file.py du skill writing-diva-files introuvable"
    cmds = commandes_etape2()
    ancre = [c for c in cmds if "--anchor" in c]
    numero = [c for c in cmds if "--line" in c and "--expect-content" in c]
    assert len(cmds) == 2 and len(ancre) == 1 and len(numero) == 1, cmds
    p = plat(lire("composer-champ.md"))
    for exige in ("Si le [diva] n'a aucune procédure ni fonction (326 des 811 masques du standard), ou si",
                  "dans la zone [diva], avant la première procédure ou fonction du [diva] : "
                  "patch_file.py",
                  "dans le [diva], avant la première procédure ou fonction du [diva] -- la forme",
                  "placé avant sa première procédure : une mesure",
                  "le script refuse, « Ancre matchee 2 fois, attendu 1 », et n'écrit rien",
                  "N étant la ligne de la première procédure ou fonction du [diva] ou, s'il n'en a "
                  "aucune, celle du [/diva] qui le ferme"):
        assert exige in p, exige
    d = tempfile.mkdtemp(prefix="dhsi_record_")
    try:
        contenu = os.path.join(d, "record.txt")
        with io.open(contenu, "w", encoding="utf-8", newline="") as f:
            f.write(LIGNE_RECORD + "\n")
        surcharge = F.fabriquer(diva=["Procedure Bloc_Fond_Av", "BeginP", "EndP"],
                                diva_base=F.DIVA_DEFAUT)
        sans_proc = F.fabriquer(diva=["SetModuleInfo('zz')", 'Public Record "a5dd.dhsd" mz mz'],
                                diva_base=F.DIVA_DEFAUT)
        jeux = (("sans la procedure de l'etape 3, par l'ancre", F.fabriquer(), ancre[0], 0),
                ("surcharge, par l'ancre (revient dans [diva_base])", surcharge, ancre[0], 1),
                ("surcharge, par numero", surcharge, numero[0], 0),
                ("[diva] sans procedure, par numero", sans_proc, numero[0], 0))
        notes = []
        for k, (quoi, texte, cmd, refus) in enumerate(jeux):
            masque = F.ecrire(os.path.join(d, "zzii%03d.dhsi" % k), texte)
            avant = open(masque, "rb").read()
            rc, out, lignes, cible = jouer(cmd, masque, contenu)
            apres = open(masque, "rb").read()
            if refus:
                assert rc == 1 and apres == avant and "matchee 2 fois" in out, (quoi, rc, out[:300])
            else:
                attendu = "\r\n".join(lignes[:cible] + [LIGNE_RECORD] + lignes[cible:])
                assert rc == 0 and apres == attendu.encode("latin-1"), (quoi, rc, out[:300])
            notes.append("%s : rc %d" % (quoi, rc))
        return " ; ".join(notes)
    finally:
        shutil.rmtree(d)


@cas("12. La case « Eviter les lignes orphelines pour les rich-edit » est nommee par sa cle "
     "bloc_tmaxi, observee dans l'editeur Xwin ; plus de « cle non etablie »")
def cas12():
    e = plat(section(lire("execution-imprime.md"), 5))
    assert "bloc_tmaxi=oui" in e, "execution-imprime.md § 5 ne nomme pas bloc_tmaxi=oui"
    assert "observé dans l'éditeur Xwin sur gtii230pla.dhsi" in e, "l'observation n'est pas citee"
    assert "13 blocs dans 13 masques" in e, "le compte du standard manque"
    assert "pas établie" not in e, "le § 5 dit encore la cle non etablie"
    s = [l for l in lire("structure-dhsi.md").splitlines() if l.startswith("| `bloc_tmaxi` |")]
    assert len(s) == 1 and "Éviter les lignes orphelines pour les rich-edit" in s[0], s
    return "bloc_tmaxi nomme dans les deux pages"


def constante(script, nom):
    """La valeur litterale d'une constante de module d'un script du skill."""
    src = io.open(os.path.join(SKILL, "scripts", script), encoding="utf-8").read()
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == nom for t in n.targets):
            return ast.literal_eval(n.value)
    return None


@cas("13. editions-dhvw.md : les champs d'en-tete et les signatures sont ceux du script, les "
     "mesures et la limite (le rendu) sont dites, aucun sens n'est prete a la version ni aux "
     "octets hors des quatre champs ; ce qui est compare et refuse est dit")
def cas13():
    t = lire("editions-dhvw.md")
    p = plat(t)
    champs = constante("compare_dhvw.py", "CHAMPS")
    signatures = constante("compare_dhvw.py", "SIGNATURES")
    assert champs and signatures, "CHAMPS / SIGNATURES introuvables dans compare_dhvw.py"
    lignes = {m.group(3): (int(m.group(1)), int(m.group(2))) for m in
              re.finditer(r"(?m)^\| (\d+) à (\d+) \| `(\w+)` \|", t)}
    attendu = {nom: (o, o + n - 1) for nom, o, n in champs}
    assert lignes == attendu, "page %s, script %s" % (lignes, attendu)
    for s in signatures:
        assert "`%s`" % s.decode("ascii") in t, s
    # Ce que portent les octets hors des quatre champs n'est pas etabli : la page dit seulement
    # que le script ne les lit pas.
    assert "De l'en-tête, le script ne lit que ces quatre champs : il n'en extrait rien " \
           "d'autre, en particulier pas l'utilisateur." in p, "en-tete : les quatre champs seuls"
    assert not any(o <= 112 < o + n or o < 116 <= o + n for _, o, n in champs), champs
    non_lus = constante("compare_dhvw.py", "TEXTES_NON_LUS")
    assert non_lus and sorted(non_lus) == [83, 96, 97, 108], non_lus
    s2, s4 = plat(section(t, 2)), plat(section(t, 4))
    for exige in ("| Éditions lues / refusées | 176 / 0 | 1 / 0 |", "| Pages (EMF complets) | 409 | 3 |",
                  "| Textes | 81 621 | 378 |", "pas ce que le viewer en affiche",
                  "« Sauvegarde de l'état affiché sur fichier »",
                  "« Aperçus avant impression par DivaltoViewer »",
                  "(types 83, 96, 97, 108), commentaires EMF+",
                  "il les compte page par page et, s'il en trouve, refuse l'édition (code 2, « lecture "
                  "non concluante » ou « comparaison non concluante »)",
                  "les textes que le moteur a écrits par EMR_EXTTEXTOUTW sont les mêmes"):
        assert exige in p, exige
    for exige in ("Une page en plus ou en moins, même vide, est une différence, avec ou sans "
                  "--positions",
                  "le nombre de pages, le nombre de textes d'une page ou un texte diffère",
                  "imprimées à des minutes différentes",
                  "Une édition coupée entre deux pages, dans ce qui sépare deux flux, se lit sans "
                  "refus, avec moins de pages",
                  "EMF qui s'annonce plus court que son en-tête",
                  "toute autre erreur de décodage"):
        assert exige in s4, "§ 4 : %s" % exige
    assert "si les octets compressés du flux $$ portent eux-mêmes 1f 9d 90, le script y lit un " \
           "flux, et refuse l'édition" in s2, "§ 2 : le flux $$ qui porte 1f 9d 90"
    for nom, texte in pages_et_skill():
        bas = plat(texte).lower()
        for refuse in ("version du moteur", "version du viewer", "version du format",
                       "version du logiciel", "la version désigne", "la version est l'année",
                       "portent le code utilisateur", "code utilisateur de l'en-tête",
                       "à des moments différents"):
            assert refuse not in bas, "%s : %s" % (nom, refuse)
    skill = plat(io.open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read())
    assert "compare_dhvw.py" in skill and "pas le rendu du viewer" in skill, "SKILL.md"
    assert "rien d'autre n'en est extrait, en particulier pas l'utilisateur" in skill \
        and "une page en plus, même vide, est une différence" in skill, "SKILL.md"
    script = io.open(os.path.join(SKILL, "scripts", "compare_dhvw.py"), encoding="utf-8").read()
    assert "utilisateur" not in script.lower(), "compare_dhvw.py nomme encore l'utilisateur"
    return "%d champs alignes sur le script ; mesures, limite et refus du sens de la version" \
        % len(champs)


@cas("14. editions-dhvw.md et SKILL.md : un EMR_EXTTEXTOUTW en index de glyphes non vide est "
     "refuse, mesure a l'appui ; --textes a deux editions et --positions a une sont refuses")
def cas14():
    t = lire("editions-dhvw.md")
    s2, s3, s4 = plat(section(t, 2)), plat(section(t, 3)), plat(section(t, 4))
    assert constante("compare_dhvw.py", "ETO_GLYPH_INDEX") == 0x10, "ETO_GLYPH_INDEX du script"
    for exige in ("EMR_EXTTEXTOUTW dont les options portent ETO_GLYPH_INDEX (0x10) et qui porte au "
                  "moins un caractère",
                  "« [MS-EMF]: Enhanced Metafile Format », page « ExtTextOutOptions Enumeration »",
                  "Sans caractère, il est lu comme un texte vide",
                  "| EMR_EXTTEXTOUTW en index de glyphes (ETO_GLYPH_INDEX), sans caractère / avec |"):
        assert exige in s2, "§ 2 : %s" % exige
    assert "EMR_EXTTEXTOUTW en index de glyphes qui porte au moins un caractère" in s3, "§ 3"
    regle = "--textes ne vaut que pour une édition, --positions que pour deux"
    assert regle in s4 and "usage incorrect (code 2)" in s4, "§ 4 : les options"
    skill = plat(io.open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read())
    assert "--textes avec deux éditions, --positions avec une seule : usage incorrect" in skill, \
        "SKILL.md : les options"
    script = io.open(os.path.join(SKILL, "scripts", "compare_dhvw.py"), encoding="utf-8").read()
    assert "--textes avec deux editions, --positions avec une seule : usage incorrect" in script, \
        "compare_dhvw.py : l'usage"
    return "index de glyphes et options dits dans la page, SKILL.md et l'usage du script"


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(cas.jouer())
