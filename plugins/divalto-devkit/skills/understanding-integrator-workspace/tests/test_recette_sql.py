"""Les recettes SQL de la page de resolution ne mettent pas de mot de passe sur la ligne de commande.

La verification de joignabilite donnait, en authentification SQL, une commande `sqlcmd ... -P
"<Password>"` que le collaborateur completait lui-meme. Un mot de passe sur la ligne de commande
reste dans l'historique du terminal, et, lance avec le prefixe `!` de Claude Code, il entre dans la
conversation (#868 : la commande d'un partenaire portait `-P <pwd>`). Sans `-P`, `sqlcmd` demande
le mot de passe a l'invite (mesure).

La meme page annoncait `check_table_scope.py` comme un helper « a construire » alors qu'il est livre
dans `querying-client-sql`.

Lancer :
    py understanding-integrator-workspace/tests/test_recette_sql.py
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
PAGE = os.path.join(SKILL, "reference", "sql-resolution.md")


def lire(chemin):
    with open(chemin, encoding="utf-8") as fh:
        return fh.read().replace("\r\n", "\n")


def cas_a1_pas_de_mot_de_passe():
    """Aucune commande sqlcmd des pages du skill ne porte -P ; la recette en auth SQL garde -U."""
    commandes = []
    for racine, _, fichiers in os.walk(os.path.join(SKILL, "reference")):
        for nom in fichiers:
            for ligne in lire(os.path.join(racine, nom)).split("\n"):
                if re.match(r"\s*sqlcmd\s", ligne):
                    commandes.append((nom, ligne.strip()))
    assert commandes, "aucune recette sqlcmd trouvee"
    for nom, ligne in commandes:
        assert not re.search(r"(^|\s)-P", ligne), "%s : mot de passe sur la ligne de commande -- %s" % (nom, ligne)
    assert any(re.search(r"(^|\s)-U(\s|$)", l) for _, l in commandes), "la recette en authentification SQL a disparu"
    for racine, _, fichiers in os.walk(os.path.join(SKILL, "reference")):
        for nom in fichiers:
            assert "SQLCMDPASSWORD" not in lire(os.path.join(racine, nom)), \
                "%s : mot de passe ecrit dans une variable d'environnement" % nom


def cas_a2_helper_livre():
    """check_table_scope.py est livre dans querying-client-sql : la page ne l'annonce plus comme a venir."""
    helper = os.path.join(SKILL, "..", "querying-client-sql", "scripts", "check_table_scope.py")
    assert os.path.exists(helper), "check_table_scope.py introuvable"
    phrases = [p for p in re.split(r"(?<=[.;])\s|\n\s*\n", lire(PAGE)) if "check_table_scope" in p]
    assert phrases, "la page ne cite plus check_table_scope"
    for phrase in phrases:
        phrase = re.sub(r"\s+", " ", phrase)
        assert not re.search(r"differe|a construire|viendra", phrase, re.I), "annonce comme a venir : " + phrase.strip()


def cas_d6_verification_annoncee():
    """Decision : en auth SQL, Claude ne lance lui-meme qu'une verification, apres avoir averti le collaborateur."""
    texte = re.sub(r"\s+", " ", lire(PAGE))
    assert "en tant qu'argument runtime" not in texte, "la page fait encore passer le mot de passe sans avertir"
    for attendu in ("Claude ne l'execute lui-meme que **pour une verification**",
                    "**apres avoir averti** le collaborateur que le mot de passe passera dans sa commande",
                    "Une ecriture en auth SQL est toujours lancee par le collaborateur."):
        assert attendu in texte, "la page ne dit pas : " + attendu


CAS = [("A1", cas_a1_pas_de_mot_de_passe), ("A2", cas_a2_helper_livre), ("D6", cas_d6_verification_annoncee)]


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = 0
    for nom, fn in CAS:
        try:
            fn()
            print("[OK]   cas %-3s %s" % (nom, fn.__doc__.split("\n")[0]))
        except Exception as e:
            echecs += 1
            print("[FAIL] cas %-3s %s\n       %s: %s" % (nom, fn.__doc__.split("\n")[0], type(e).__name__, e))
    print("\n%d/%d cas OK" % (len(CAS) - echecs, len(CAS)))
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
