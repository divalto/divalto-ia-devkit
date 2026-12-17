"""Une ecriture SQL sur une base client suit un gabarit qui passe, sur la bonne cible, et s'annule d'abord.

Deux partenaires ont ecrit dans la base d'un client sans que le skill les guide : il ne parlait que
de lecture, et sa description ne parlait pas d'ecrire des donnees, donc il n'a pas ete invoque.
- #869 : un UPDATE lance par sqlcmd tombe sur le message 1934. sqlcmd ouvre la session en
  QUOTED_IDENTIFIER OFF, et SQL Server refuse alors toute ecriture sur une table a index filtre
  (ENT, T2, ART...). Les SELECT passent : le piege ne se voit qu'a l'ecriture.
- #868 : un INSERT de jeu de test est bloque par Claude Code ; le partenaire passe par un script
  donne au collaborateur, avec son retour arriere, et demande qu'on dise qu'un refus n'annule rien.

Les cas lisent la page livree et en extraient les scripts SQL : chaque garde est verifiee a sa
PLACE dans le script (avant la transaction, avant l'ecriture), pas seulement par sa presence. Le
comportement de SQL Server ne se mesure pas ici (aucune base) ; il a ete mesure sur une base X.13.

Lancer :
    py querying-client-sql/tests/test_ecriture_sql.py
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
PAGE = os.path.join(SKILL, "reference", "sql-client-ecriture.md")


def lire(chemin):
    with open(chemin, encoding="utf-8") as fh:
        return fh.read().replace("\r\n", "\n")


def page():
    if not os.path.exists(PAGE):
        raise AssertionError("page absente : reference/sql-client-ecriture.md")
    return lire(PAGE)


def prose(texte):
    """Le texte d'une page sur une seule ligne, pour chercher une phrase coupee par le retour a la ligne."""
    return re.sub(r"\s+", " ", texte)


def description():
    texte = lire(os.path.join(SKILL, "SKILL.md"))
    entete = texte.split("---\n")[1]
    return prose(entete.split("description:", 1)[1])


def corps_skill():
    return prose(lire(os.path.join(SKILL, "SKILL.md")).split("---\n", 2)[2])


def blocs_sql(texte):
    blocs = []
    for m in re.finditer(r"^( *)```sql\n(.*?)^\1```", texte, re.M | re.S):
        retrait = len(m.group(1))
        blocs.append("\n".join(l[retrait:] for l in m.group(2).split("\n")))
    return blocs


def instructions(sql):
    """Decoupe un script en instructions : commentaires retires, coupe sur ';' hors chaines."""
    sans_commentaire, dans_chaine, i = [], False, 0
    while i < len(sql):
        c = sql[i]
        if c == "'":
            dans_chaine = not dans_chaine
        if not dans_chaine and sql.startswith("--", i):
            while i < len(sql) and sql[i] != "\n":
                i += 1
            continue
        sans_commentaire.append(c)
        i += 1
    morceaux, courant, dans_chaine = [], [], False
    for c in "".join(sans_commentaire):
        if c == "'":
            dans_chaine = not dans_chaine
        if c == ";" and not dans_chaine:
            morceaux.append("".join(courant))
            courant = []
        else:
            courant.append(c)
    morceaux.append("".join(courant))
    resultat = []
    for m in morceaux:
        m = re.sub(r"\s+", " ", m).strip()
        if not m:
            continue
        if m.upper().startswith("ELSE ") and resultat:
            resultat[-1] += " " + m
        else:
            resultat.append(m)
    return resultat


SORTES = [
    ("SET_QI", r"SET QUOTED_IDENTIFIER ON$"),
    ("SET_XA", r"SET XACT_ABORT ON$"),
    ("AFFICHE", r"SELECT @@SERVERNAME\b.*\bDB_NAME\(\)"),
    ("GARDE_CIBLE", r"IF ISNULL\(@@SERVERNAME, N''\) <> N'<SERVEUR>' OR DB_NAME\(\) <> N'<BASE>' THROW\b"),
    ("GARDE_MODE", r"IF '\$\(MODE_ECRITURE\)' NOT IN \('ANNULER', 'VALIDER'\) THROW\b"),
    ("BEGIN", r"BEGIN TRAN(SACTION)?$"),
    ("GARDE_DOUBLON", r"IF EXISTS \(SELECT\b.*\) THROW\b"),
    ("GARDE_COMPTE", r"IF @@ROWCOUNT <> <NOMBRE> THROW\b"),
    ("ECRIT", r"(INSERT|UPDATE|DELETE)\b"),
    ("FIN", r"IF '\$\(MODE_ECRITURE\)' = 'VALIDER' COMMIT TRAN(SACTION)? ELSE ROLLBACK TRAN(SACTION)?$"),
    ("USE", r"USE\b"),
    ("SELECT", r"SELECT\b"),
]


def sorte(instr):
    for nom, motif in SORTES:
        if re.match(motif, instr, re.I):
            return nom
    return "AUTRE"


def scripts_complets():
    """Les blocs qui sont un script a lancer (ils ouvrent une transaction), dans l'ordre de la page."""
    complets = [b for b in blocs_sql(page()) if any(sorte(i) == "BEGIN" for i in instructions(b))]
    if len(complets) < 2:
        raise AssertionError("attendu : le gabarit d'ecriture et son retour arriere, trouve %d script(s)" % len(complets))
    return complets


def position(sortes, nom):
    return sortes.index(nom) if nom in sortes else None


def dernier(sortes, nom):
    return len(sortes) - 1 - sortes[::-1].index(nom)


def commandes_sqlcmd():
    lignes = [l.strip() for l in page().split("\n") if l.strip().startswith("sqlcmd ")]
    if not lignes:
        raise AssertionError("aucune commande sqlcmd dans la page")
    return lignes


def commandes_ecriture():
    """Les commandes qui lancent un script d'ecriture : celles qui passent le mode."""
    lignes = [l for l in commandes_sqlcmd() if "-v" in l.split()]
    if not lignes:
        raise AssertionError("aucune commande d'ecriture (avec -v) dans la page")
    return lignes


def controle_relit(sortes, instr):
    """Un SELECT entre la derniere ecriture et la fin relit la table sur le critere de la garde."""
    fin = position(sortes, "FIN")
    ecrit = dernier(sortes, "ECRIT")
    return fin is not None and any(sortes[k] == "SELECT" and re.search(r"FROM dbo\.<TABLE> WHERE <CRITERE>$", instr[k])
                                   for k in range(ecrit + 1, fin))


# ---------------------------------------------------------------- #869

def cas_869_qi_avant_ecriture():
    """#869 : QUOTED_IDENTIFIER avant l'ecriture, XACT_ABORT avant la transaction, et une requete de controle."""
    for script in scripts_complets():
        instr = instructions(script)
        s = [sorte(i) for i in instr]
        assert "ECRIT" in s, "script sans ecriture : %s" % s
        qi = position(s, "SET_QI")
        assert qi is not None and qi < s.index("ECRIT"), "SET QUOTED_IDENTIFIER ON absent ou apres l'ecriture : %s" % s
        xa = position(s, "SET_XA")
        assert xa is not None and xa < s.index("BEGIN"), "SET XACT_ABORT ON absent ou apres la transaction : %s" % s
        assert controle_relit(s, instr), "pas de requete de controle sur la table entre l'ecriture et la fin : %s" % s


def cas_869_commande():
    """#869 : la commande d'ecriture porte -I et -b, passe par un fichier, sans -Q ni mot de passe."""
    for ligne in commandes_sqlcmd():
        assert not any(t.startswith("-P") for t in ligne.split()), "mot de passe sur la ligne de commande : " + ligne
    for texte in (page(), corps_skill()):
        assert "SQLCMDPASSWORD" not in texte, "mot de passe passe par une variable d'environnement"
    for ligne in commandes_ecriture():
        options = ligne.split()
        for opt in ("-I", "-b", "-i"):
            assert opt in options, "%s absent de : %s" % (opt, ligne)
        assert "-Q" not in options, ligne
    premiere = commandes_ecriture()[0].split()
    assert premiere[premiere.index("-v") + 1] == "MODE_ECRITURE=ANNULER", "la commande donnee n'est pas le lancement en annulation"
    for script in scripts_complets():
        assert not re.search(r"^\s*GO\s*$", script, re.M | re.I), "GO dans le script : il doit rester un seul lot"


def cas_869_piege_dans_le_skill():
    """#869 : le piege est dit la ou Claude le lit en premier -- SKILL.md et la description (message 1934)."""
    corps = corps_skill()
    for attendu in ("QUOTED_IDENTIFIER OFF", "1934", "-I -b", "reference/sql-client-ecriture.md"):
        assert attendu in corps, "SKILL.md ne dit pas : %s" % attendu
    assert "1934" in description(), "la description ne nomme pas le message 1934"


# ---------------------------------------------------------------- #868

def cas_868_description():
    """#868 : « ajoute un contact de test » doit invoquer le skill -- la description parle d'ecrire des donnees."""
    d = description()
    assert re.search(r"\bINSERT\b", d) and "jeu de test" in d, "la description ne parle pas d'ecrire des donnees : " + d[:200]


def cas_868_retour_et_rejeu():
    """#868 : le retour arriere est livre avec le script -- meme critere que la garde, nombre verifie -- et un refus n'annule rien."""
    instr = instructions(scripts_complets()[1])
    s = [sorte(i) for i in instr]
    ecritures = [k for k, x in enumerate(s) if x == "ECRIT"]
    assert len(ecritures) == 1 and instr[ecritures[0]] == "DELETE FROM dbo.<TABLE> WHERE <CRITERE>", \
        "le retour arriere ne supprime pas les lignes reperees par le critere de la garde : %s" % [instr[k] for k in ecritures]
    assert ecritures[0] + 1 < len(s) and s[ecritures[0] + 1] == "GARDE_COMPTE", \
        "le nombre de lignes supprimees n'est pas verifie juste apres le DELETE : %s" % s
    assert "GARDE_CIBLE" in s and "FIN" in s, "le retour arriere n'a pas les gardes du gabarit : %s" % s
    texte = prose(page())
    for attendu in ("Un refus n'annule rien", "avant de rejouer", "doublon, sans erreur",
                    "a pu ecrire tout ce qui precede l'erreur",
                    "s'ecrit apres la premiere validation : il remet, ligne par ligne (par `<TABLE>_ID`)"):
        assert attendu in texte, "la page ne dit pas : " + attendu


def cas_868_blocage_claude_code():
    """#868 : si Claude Code refuse la commande, Claude ne contourne pas et la donne au collaborateur."""
    texte = prose(page())
    assert "Claude ne contourne pas" in texte and "Il donne la commande au collaborateur" in texte, \
        "la conduite a tenir devant un refus de Claude Code n'est pas ecrite"


# ---------------------------------------------------------------- decisions

def cas_d1_qui_lance():
    """Decision : le collaborateur lance ; Claude seulement sur autorisation expresse, pour un seul script, sur la base confirmee."""
    texte = prose(page())
    for attendu in ("Par defaut, le collaborateur",
                    "seulement si le collaborateur l'y autorise expressement",
                    "n'est pas une autorisation de lancer",
                    "un seul script, sur la base confirmee",
                    "ne passe pas au script suivant",
                    "Cette consigne ne leve que cette question",
                    "une base que la consigne ne nomme pas se confirme toujours"):
        assert attendu in texte, "la page ne dit pas : " + attendu
    corps = corps_skill()
    for attendu in ("Le collaborateur lance", "autorise expressement", "un seul script, sur la base confirmee"):
        assert attendu in corps, "SKILL.md ne dit pas : " + attendu


def cas_d6_authentification_sql():
    """Decision : en auth SQL, Claude ne lance que la lecture d'identification, apres avoir averti ; jamais l'ecriture."""
    texte = prose(page())
    for attendu in ("lancee par Claude, seulement apres avoir averti que le mot de passe passera dans sa commande",
                    "une ecriture se lance toujours dans le terminal du collaborateur, meme avec une autorisation expresse"):
        assert attendu in texte, "la page ne dit pas : " + attendu


def cas_d7_delete_sans_retour():
    """Decision : un DELETE n'a pas de retour arriere generique ; l'etat avant montre les lignes, la validation attend l'accord."""
    texte = prose(page())
    for attendu in ("Le devkit ne fournit pas de retour arriere pour un `DELETE`",
                    "l'etat avant affiche les lignes visees en entier",
                    "la validation attend l'accord du collaborateur sur ces lignes",
                    "un `DELETE` n'en a pas"):
        assert attendu in texte, "la page ne dit pas : " + attendu
    assert "apres la premiere validation pour un `UPDATE`" in corps_skill() and "DELETE" not in \
        corps_skill().split("Le retour arriere est fourni", 1)[1].split(".", 1)[0], "SKILL.md annonce un retour pour un DELETE"


def cas_d2_garde_de_cible():
    """Decision : toute base ; le script affiche serveur et base, puis refuse une autre cible, AVANT la transaction."""
    for script in scripts_complets():
        s = [sorte(i) for i in instructions(script)]
        a, g, b = position(s, "AFFICHE"), position(s, "GARDE_CIBLE"), position(s, "BEGIN")
        assert None not in (a, g, b) and a < g < b, "ordre attendu : affichage, garde de cible, transaction -- %s" % s
        assert g < s.index("ECRIT")
        assert "USE" not in s, "USE dans le script : il changerait de base apres la garde"
    texte = prose(page())
    for attendu in ("de test comme de production", "rien ne se lance avant", "telles que la requete les rend"):
        assert attendu in texte, "la page ne dit pas : " + attendu


def cas_d3_annulation_d_abord():
    """Decision : rien n'est valide sans MODE_ECRITURE=VALIDER, ni avant la transaction ; pas de :setvar."""
    for script in scripts_complets():
        instr = instructions(script)
        s = [sorte(i) for i in instr]
        assert s[-1] == "FIN", "le script ne finit pas par le choix VALIDER/ANNULER : %s" % instr[-1]
        for k, i in enumerate(instr):
            if s[k] != "FIN":
                assert not re.search(r"\bCOMMIT\b", i, re.I), "COMMIT hors du choix final : " + i
        m, b = position(s, "GARDE_MODE"), position(s, "BEGIN")
        assert m is not None and m < b, "garde sur MODE_ECRITURE absente ou apres la transaction : %s" % s
        assert b < s.index("ECRIT"), "une ecriture avant la transaction : l'annulation ne l'annulerait pas -- %s" % s
        assert not re.search(r"^\s*:", script, re.M), "commande sqlcmd (:setvar...) dans le script"
    texte = prose(page())
    for attendu in ("Premier lancement en annulation", "-v MODE_ECRITURE=VALIDER", "Jamais de `:setvar` dans le script"):
        assert attendu in texte, "la page ne dit pas : " + attendu


def cas_d5_reglages_du_collaborateur():
    """Decision : le devkit ne parle pas des reglages de Claude Code au-dela de « ils sont au collaborateur »."""
    for racine, _, fichiers in os.walk(SKILL):
        if os.sep + "tests" in racine:
            continue
        for nom in fichiers:
            if nom.endswith((".md", ".json", ".py")):
                t = lire(os.path.join(racine, nom))
                for interdit in ("autoMode", "/permissions", "settings.json"):
                    assert interdit not in t, "%s cite %s" % (nom, interdit)
    assert "releve de Claude Code et des reglages du collaborateur ; le devkit ne les modifie pas" in prose(page())


# ---------------------------------------------------------------- mesures

def cas_sans_output():
    """Mesure : sur une table a triggers (13 tables), SQL Server refuse OUTPUT sans INTO (message 334)."""
    for script in scripts_complets():
        for i in instructions(script):
            assert not re.search(r"\bOUTPUT\b", i, re.I), "clause OUTPUT : refusee sur une table a triggers -- " + i


def cas_ligne_modele():
    """Mesure : aucune colonne Divalto n'a de valeur par defaut -- la ligne neuve recopie une ligne modele."""
    ecrit = [i for i in instructions(scripts_complets()[0]) if sorte(i) == "ECRIT"]
    assert ecrit and re.match(r"INSERT INTO dbo\.<TABLE> \(<COLONNES>\) SELECT <COLONNES_MODIFIEES> "
                              r"FROM dbo\.<TABLE> WHERE <TABLE>_ID = <ID_MODELE>$", ecrit[0]), ecrit
    s = [sorte(i) for i in instructions(scripts_complets()[0])]
    d = position(s, "GARDE_DOUBLON")
    assert d is not None and position(s, "BEGIN") < d < s.index("ECRIT"), "garde anti-doublon absente ou mal placee : %s" % s
    assert "Pour un `DELETE`**, la garde 1 disparait aussi" in prose(page()), "la page n'ecarte pas la garde anti-doublon d'un DELETE"


def cas_colonnes_remplies_par_sql_server():
    """Mesure : la colonne horodateur (1 261 tables) et l'identifiant refusent une valeur -- la liste les exclut."""
    listes = [b for b in blocs_sql(page()) if "INFORMATION_SCHEMA.COLUMNS" in b]
    assert listes, "la page ne donne pas la requete qui liste <COLONNES>"
    sql = prose(listes[0])
    assert "TABLE_NAME = '<TABLE>'" in sql, sql
    assert "DATA_TYPE <> 'timestamp'" in sql, "la liste garde la colonne horodateur (message 273) : " + sql
    assert "'IsIdentity') = 0" in sql, "la liste garde l'identifiant auto-incremente : " + sql


CAS = [
    ("869", cas_869_qi_avant_ecriture),
    ("869b", cas_869_commande),
    ("869c", cas_869_piege_dans_le_skill),
    ("868", cas_868_description),
    ("868b", cas_868_retour_et_rejeu),
    ("868c", cas_868_blocage_claude_code),
    ("D1", cas_d1_qui_lance),
    ("D2", cas_d2_garde_de_cible),
    ("D3", cas_d3_annulation_d_abord),
    ("D5", cas_d5_reglages_du_collaborateur),
    ("D6", cas_d6_authentification_sql),
    ("D7", cas_d7_delete_sans_retour),
    ("M1", cas_sans_output),
    ("M2", cas_ligne_modele),
    ("M3", cas_colonnes_remplies_par_sql_server),
]


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = 0
    for nom, fn in CAS:
        try:
            fn()
            print("[OK]   cas %-5s %s" % (nom, fn.__doc__.split("\n")[0]))
        except Exception as e:
            echecs += 1
            print("[FAIL] cas %-5s %s\n       %s: %s" % (nom, fn.__doc__.split("\n")[0], type(e).__name__, e))
    print("\n%d/%d cas OK" % (len(CAS) - echecs, len(CAS)))
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
