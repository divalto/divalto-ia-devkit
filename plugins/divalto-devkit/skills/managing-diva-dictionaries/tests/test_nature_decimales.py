#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""La conversion Nature -> taille, sur les formes reellement presentes au dictionnaire.

Le convertisseur ne reconnaissait `<n>,D<m>` que pour `m = 0` et sortait en erreur sur
les neuf autres (`Nature invalide`). La forme est pourtant courante : c'est celle des
quantites et des montants (#554, `Qte` en `12,D2`). Sa taille est `n` octets -- mesure
PAR POSITIONS sur les dictionnaires du standard, citee dans `reference/nature-types.md`.

Le cas 3 rejoue le convertisseur sur ces formes. Ce n'est PAS la commande de #554 : celle-la
lisait les tailles des champs existants sur la disposition de la table, et passait deja
avant ce correctif. Ce qui echouait vraiment, c'etait une Nature `D<m>` DEMANDEE
(`--nature 12,D2`, `--new-nature 12,D2`) : `modifying-diva-entity` le rejoue sur son script,
dans sa propre suite.

Les cas 5 et 5b sont le **temoin en sens inverse** : des formes qui doivent RESTER
invalides. Sans eux, « accepter n'importe quoi apres la virgule » passerait -- et c'est ce
qui etait arrive : `0,D2` et `-3,D2` rendaient une taille de 0 et de -3 octets, `12,D99`
passait pour 12, et `12,D²` (le `²` existe en ISO-8859-1) levait une exception au lieu
d'etre refuse. Une taille nulle ou negative ne se voit pas : elle fait chevaucher les
positions de la table en aval.

Lancer :
    py managing-diva-dictionaries/tests/test_nature_decimales.py
"""
import importlib.util
import io
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
CONV = os.path.join(SKILL, "scripts", "nature_to_size.py")
PAGE = os.path.join(SKILL, "reference", "nature-types.md")
# La copie vendoree, qui doit rester identique -- un correctif applique d'un seul
# cote est le mode de defaillance propre au vendoring.
JUMEAU = os.path.join(os.path.dirname(SKILL), "modifying-diva-entity",
                      "scripts", "_nature_to_size.py")

# Formes qui doivent rester refusees. Les quatre premieres gardent la syntaxe du suffixe ;
# les suivantes gardent la VALEUR (taille nulle ou negative, plus d'un chiffre de
# decimales, chiffre non ASCII, decimales negatives). Les exemples a deux chiffres
# evitent la plage des anciens codes de regle de ce skill (D suivi de 01 a 16) : le cas 4
# de test_codes_regles.py y verrait un reste de l'ancienne numerotation. La forme `D`
# suivie de 10 est rejouee, elle, par la suite de modifying-diva-entity. Deux chiffres non ASCII, parce
# qu'ils ne tombent pas de la meme facon : `²` passe `isdigit()` et fait lever `int()` ;
# le `٢` arabe (U+0662) passe `\d` ET `int()`, qui le lit 2.
# Les six dernieres gardent la forme SIMPLE, qui passait par `int()` : il accepte les
# chiffres arabes et pleine chasse, le separateur `_` et le signe `+`, et ces Natures
# partaient telles quelles dans le dictionnaire (les non-ASCII y etant de surcroit
# impossibles a encoder). Et `12 , D2` : un espace INTERNE, ecrit tel quel lui aussi.
INVALIDES = ("12,D", "12,DX", "12,D2X", "12,X2",
             "0,D2", "-3,D2", "12,D25", "12,D99", "12,D²", "12,D٢",
             "0,2", "-3,2", "0,D0", "-3,D0", "12,-2",
             "٢٠", "２０", "1_2", "+20", "12 , D2", "12, D2")


def convertir(nature):
    r = subprocess.run([sys.executable, CONV, "--nature", nature],
                       capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    err = r.stderr.decode("utf-8", "replace")
    try:
        return json.loads(out[out.index("{"):]), r.returncode, err
    except ValueError:
        return None, r.returncode, err


def charger(chemin, nom):
    spec = importlib.util.spec_from_file_location(nom, chemin)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.nature_to_size


def section(texte, titre):
    """Le corps de la section `### <titre...>` jusqu'au titre suivant (tout niveau)."""
    m = re.search(r"(?m)^### " + re.escape(titre) + r".*$", texte)
    if not m:
        return ""
    suite = re.search(r"(?m)^#{1,3} ", texte[m.end():])
    return texte[m.end(): m.end() + suite.start()] if suite else texte[m.end():]


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    echecs = []

    def check(titre, cond, detail=""):
        if cond:
            print("  OK    %s" % titre)
        else:
            print("  ECHEC %s  %s" % (titre, detail))
            echecs.append(titre)

    # --- 1 a 2. les formes deja traitees ne bougent pas -------------------------
    d, code, _ = convertir("13,D0")
    check("1. `13,D0` rend 13 octets", code == 0 and d and d["size"] == 13,
          "code=%d d=%s" % (code, d))
    d, code, _ = convertir("6,2")
    check("2. `6,2` (sans D) rend 6 octets",
          code == 0 and d and d["size"] == 6, "code=%d" % code)

    # --- 3. les formes `N,D<m>` rendent N octets ---------------------------------
    for n, taille, dec in (("12,D2", 12, 2), ("16,D5", 16, 5),
                           ("8,D1", 8, 1), ("10,D9", 10, 9), ("12,d2", 12, 2)):
        d, code, _ = convertir(n)
        check("3. `%s` rend %d octets" % (n, taille),
              code == 0 and d and d["size"] == taille, "code=%d d=%s" % (code, d))

    # --- 4. le `m` est DIT, et pour ce qu'il est -------------------------------
    # Accepter la forme sans rendre le `m` laisserait le correctif a mi-chemin : la taille
    # serait juste et l'information perdue. Et le `m` n'est pas un nombre de decimales : les
    # decimales d'un `N,D<m>` sont VARIABLES, le `m` en designe le type (documentation
    # Divalto, page « DDInterface : Champs »). Ecrire « 2 decimales » pour `12,D2` faisait
    # lire une precision fixe qui n'existe pas.
    d, _, _ = convertir("12,D2")
    check("4. la description dit decimales variables de type 2 -- pas « 2 decimales »",
          d is not None and "decimales variables" in d["description"]
          and "type 2" in d["description"] and "2 decimales" not in d["description"]
          and d.get("type") == "numerique_decimales_variables", str(d))
    d, _, _ = convertir("13,D0")
    check("4b. et D0 aussi : decimales variables, type 0",
          d is not None and "decimales variables" in d["description"]
          and "type 0" in d["description"], (d or {}).get("description", ""))

    # --- 5. TEMOIN en sens inverse : ce qui doit rester invalide ---------------
    # Un REFUS, pas une sortie non nulle : une exception non rattrapee sort aussi en 1,
    # et c'est exactement ce que faisait `12,D²`. On exige donc le message de refus.
    for mauvais in INVALIDES:
        _, code, err = convertir(mauvais)
        check("5. `%s` est refuse proprement par le convertisseur" % mauvais,
              code == 1 and "Nature invalide" in err and "Traceback" not in err,
              "code=%d err=%s" % (code, err.strip()[-120:]))

    # --- 5b. chaque copie, par son COMPORTEMENT --------------------------------
    # Le cas 6 compare les octets des deux copies ; ce cas-ci fait tourner chacune.
    # Sans lui, la copie vendoree n'etait gardee que par l'egalite d'octets : retirer
    # le cas 6 la laissait sans aucun temoin.
    for chemin, libelle in ((CONV, "copie maitre"), (JUMEAU, "copie vendoree")):
        try:
            fn = charger(chemin, "nts_" + libelle.replace(" ", "_"))
        except Exception as exc:
            check("5b. %s chargeable" % libelle, False, str(exc))
            continue
        acceptees = []
        for mauvais in INVALIDES:
            try:
                r = fn(mauvais)
            except Exception as exc:
                r = "EXCEPTION %s" % type(exc).__name__
            if r is not None:
                acceptees.append("%s -> %s" % (mauvais, r if isinstance(r, str)
                                               else r.get("size")))
        check("5b. %s : les %d formes invalides rendent None, sans exception"
              % (libelle, len(INVALIDES)), not acceptees, "; ".join(acceptees))

    # --- 6. les deux copies vendorees sont identiques --------------------------
    a = io.open(CONV, "rb").read()
    b = io.open(JUMEAU, "rb").read()
    check("6. la copie vendoree est identique (correctif applique des deux cotes)",
          a == b, "%d vs %d octets" % (len(a), len(b)))

    # --- 7. la page dit la regle ----------------------------------------------
    page = io.open(PAGE, encoding="utf-8").read()
    # Le motif se cherche sur le texte DEBARRASSE des accents graves : la page
    # ecrit `N,M` ou `N,D0`, et un motif litteral ne voyait donc rien. La
    # contradiction a vecu dans la page livree, gardee par ce cas, vert.
    nu = page.replace(chr(96), "")
    check("7. la page ne reduit plus la forme a D0, accents graves compris",
          "N,M ou N,D0" not in nu and "N,D0 |" not in nu
          and "Uniquement D0" not in nu,
          "une ligne dit encore que seul D0 est documente")

    # --- 7b. la page cite la MESURE PAR POSITIONS, dans la section de la regle ---
    # Un comptage d'occurrences prouve que la forme EXISTE, pas qu'elle mesure N octets.
    # La preuve est l'ecart de position entre un champ et le suivant : c'est elle que la
    # section doit porter, avec son pouvoir discriminant (les hypotheses concurrentes a 0)
    # et ce qu'elle a ecarte. Cherche DANS la section : un chiffre pris ailleurs dans la
    # page ne prouverait pas que la regle est fondee.
    # Les blancs sont NORMALISES : la page est un markdown a la ligne dure, et une phrase
    # coupee en fin de ligne (« le dernier » puis « champ » sur la suivante) echappait a
    # une recherche litterale -- un cas vert qui ne mesurait rien.
    corps = re.sub(r"\s+", " ", section(page, "Nature numerique").replace(chr(96), ""))
    # Les NOMBRES se cherchent avec leurs bornes : « 23 » se trouve dans « 230 », et une
    # mutation qui multipliait le chiffre par dix laissait le cas vert (mesure du
    # 2026-09-29). Les autres ancres restent des chaines.
    requis = ("par positions", "1 155", "27 dictionnaires", "N+1", "N+m", "dernier champ")
    nombres = ("23", "18", "5", "622")
    manque = [r for r in requis if r not in corps]
    manque += [n for n in nombres
               if not re.search(r"(?<![0-9])%s(?![0-9])" % n, corps)]
    check("7b. la section de la regle cite la mesure par positions et ce qu'elle ecarte",
          corps != "" and not manque, "manque : %s" % manque)
    # Chercher des MENTIONS ne suffit pas : une page qui garderait tous ces nombres en
    # concluant l'inverse passerait (mutation mesuree). On exige donc la CONCLUSION, et
    # le fait que les hypotheses concurrentes valent ZERO -- c'est tout leur pouvoir.
    conclusion = re.search(r"1 155 champs.{0,120}?exactement N octets", corps, re.S)
    zeros = re.search(r"N\+1 octets, 0 champ\s*;\s*N\+m octets, 0 champ", corps)
    check("7b2. la section CONCLUT que ces champs valent N octets, et que les hypotheses "
          "concurrentes tiennent sur ZERO champ",
          conclusion is not None and zeros is not None,
          "conclusion=%s hypotheses a zero=%s" % (bool(conclusion), bool(zeros)))
    contraires = [f for f in ("occupent N+1", "occupent N+m", "N+1 octets, %d" % 1,
                              "ne vaut pas N octets") if f in corps]
    check("7b3. et elle n'affirme nulle part le contraire", not contraires,
          "affirmations contraires : %s" % contraires)
    check("7c. la page ne classe plus la famille en BCD packed (non mesure, et en "
          "tension avec N octets)", "bcd packed" not in nu.lower())

    # --- 8. la Nature qu'ECRIT generate_surcharge_field se juge pareil --------------
    # Troisieme conversion du skill, plus tolerante : elle rendait 12 octets pour
    # `12,DX` ou `12,X2`, 0 pour `0,D2` et `0`, 6 pour `D6` -- une Nature que le reste du
    # skill refuse partait dans le dictionnaire de surcharge. La Nature DEMANDEE est jugee
    # avant la lecture du standard : un standard inexistant suffit a distinguer « Nature
    # refusee » de « Nature acceptee, standard introuvable ».
    gsf = os.path.join(SKILL, "scripts", "generate_surcharge_field.py")
    absent = os.path.join(HERE, "standard-qui-n-existe-pas.dhsd")

    def surcharger(nature):
        r = subprocess.run([sys.executable, gsf, "--dhsd-standard", absent, "--table", "T1",
                            "--field-name", "ChampTest", "--nature", nature, "--label", "L",
                            "--user", "essai", "--output", absent + ".u"], capture_output=True)
        return r.returncode, r.stderr.decode("utf-8", "replace")

    refus_manquants = []
    for mauvais in INVALIDES + ("0", "D6", "H4"):
        code, err = surcharger(mauvais)
        if not (code != 0 and "Nature du champ invalide" in err):
            refus_manquants.append("%s (exit %s)" % (mauvais, code))
    check("8. generate_surcharge_field refuse, pour la Nature qu'il ecrit, les formes que "
          "le convertisseur refuse", not refus_manquants, "acceptees : %s" % refus_manquants)
    faux_refus = []
    for bonne in ("12,D2", "13,D0", "6,2", "20", "D8", "DH"):
        code, err = surcharger(bonne)
        if "Nature du champ invalide" in err or "introuvable" not in err:
            faux_refus.append("%s (exit %s : %s)" % (bonne, code, err.strip()[-90:]))
    check("8b. temoin : une Nature valide passe le controle (l'erreur est le standard absent)",
          not faux_refus, "; ".join(faux_refus))

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
