#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""La regle d'ecriture du RETEX : une entree part sur un depot qui peut etre public.

Decision : en redigeant une entree, Claude ecrit tout chemin du poste sous une forme generique,
entre accolades (`{workspace}/sources/...`, `{pack standard}/...` : tout chemin hors du workspace,
profil compris, se reduit a son role) et n'ecrit ni adresse e-mail, ni nom de serveur, ni
nom du client (« le client ») ; l'envoi rattrape ce qui reste. La regle doit vivre la ou Claude
la lit avant d'ecrire : le bloc que `install.py` depose dans le CLAUDE.md, et le gabarit
`RETEX-collaborateur.md`. Le meme bloc demande qu'une en-tete d'entree commence une ligne.

Chaque cas TOMBE sur l'etat d'avant (la regle n'existait pas).

Lancer :
    py instructions/tests/test_regle_ecriture_retex.py
"""
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
INSTRUCTIONS = os.path.dirname(HERE)
_spec = importlib.util.spec_from_file_location("install", os.path.join(INSTRUCTIONS, "install.py"))
install = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(install)


def _plat(texte):
    return re.sub(r"\s+", " ", texte)


def cas_regle_dans_le_bloc():
    """Le bloc du CLAUDE.md porte la regle : depot public, formes generiques, ni adresse ni serveur ni client."""
    bloc = _plat(install.RULE_BLOCK)
    for attendu in ("depot qui peut etre public", "entre accolades", "`{workspace}`",
                    "`{workspace}/sources/monfichier.dhsp`", "profil Windows compris",
                    "`{pack standard}/...`", "adresse e-mail", "nom de serveur", "le nom du client",
                    "`le client`"):
        assert attendu in bloc, "le bloc ne dit pas : %s" % attendu
    assert "<profil>" not in bloc and "`<workspace>" not in bloc, "le bloc parle encore en chevrons"


def cas_entete_en_debut_de_ligne():
    """Le bloc dit que l'en-tete `### R-NNN` commence une ligne, apres une ligne vide."""
    bloc = _plat(install.RULE_BLOCK)
    assert "`### R-NNN -- ...` commence une ligne, apres une ligne vide" in bloc, \
        "la regle de l'en-tete n'est pas dans le bloc"


def cas_bloc_sans_caractere_de_controle():
    """`RULE_BLOCK` est une f-string non brute : une barre oblique inverse y devient un caractere de controle."""
    controles = sorted({hex(ord(c)) for c in install.RULE_BLOCK if ord(c) < 32 and c != "\n"})
    assert not controles, "caracteres de controle dans le bloc : %s" % controles
    assert "Ecrire l'entree pour un depot public" in install.RULE_BLOCK, "la regle manque au bloc"


def cas_gabarit_retex():
    """Le gabarit `RETEX-collaborateur.md` porte la regle, et reste entierement en CRLF."""
    with open(os.path.join(INSTRUCTIONS, "RETEX-collaborateur.md"), "rb") as f:
        octets = f.read()
    assert octets.count(b"\n") == octets.count(b"\r\n"), "le gabarit n'est plus entierement en CRLF"
    texte = _plat(octets.decode("utf-8"))
    for attendu in ("depot qui peut etre public", "entre accolades", "`{workspace}/sources/...`",
                    "`{pack standard}/...`", "adresse e-mail", "nom de serveur", "nom du client",
                    "`le client`"):
        assert attendu in texte, "le gabarit ne dit pas : %s" % attendu
    assert "<profil>" not in texte and "`<workspace>" not in texte, "le gabarit parle encore en chevrons"


def cas_readme_ce_qui_part():
    """Le README partenaire dit ce qui reste local, et qu'un workspace non initialise n'envoie rien."""
    with open(os.path.join(INSTRUCTIONS, "README.md"), encoding="utf-8") as f:
        texte = _plat(f.read())
    for attendu in ("Seules partent les entrees qui concernent le devkit",
                    "garde l'entree dans votre journal",
                    "workspace dont l'envoi n'a jamais ete initialise n'envoie rien"):
        assert attendu in texte, "le README ne dit pas : %s" % attendu


CAS = [("1", cas_regle_dans_le_bloc), ("2", cas_entete_en_debut_de_ligne),
       ("3", cas_bloc_sans_caractere_de_controle), ("4", cas_gabarit_retex),
       ("5", cas_readme_ce_qui_part)]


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
