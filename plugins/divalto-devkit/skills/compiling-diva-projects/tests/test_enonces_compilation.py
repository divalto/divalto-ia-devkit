#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Les affirmations du skill de compilation, confrontees a ce que le code fait.

**Un controle ne peut pas avoir le defaut qu'on lui a prete** (s'alarmer d'une hausse
de taille) : `--check-outputs` est un
no-op tant que le log n'est pas vide, et sa seule comparaison de taille est un plancher
-- un plancher ne peut pas signaler une hausse. Les cas 1 a 4 le prouvent par execution,
plutot que de le faire croire sur parole.

La suite garde aussi le perimetre reellement compile (`compiled_files`) : le cas que
les fixtures ne portent pas, celui d'un resume qui TOMBE JUSTE, et la preuve qu'un ecart
reste un constat -- `success` n'en bouge pas.

Le reste est un ancrage d'enonce -- des durees et des libelles, que ce depot ne peut pas
mesurer. Ce qu'ils gardent : que le resume du SKILL.md ne reparte pas sans la restriction
(c'est lui que le partenaire avait lu), que les durees ne soient plus indexees sur le
mode, et que `-source` reste documente.

Lancer :
    py compiling-diva-projects/tests/test_enonces_compilation.py
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
PARSE = os.path.join(SKILL, "scripts", "parse_compilation.py")
SKILL_MD = os.path.join(SKILL, "SKILL.md")
SYNTAX = os.path.join(SKILL, "reference", "xwin7-syntax.md")
ERREURS = os.path.join(SKILL, "reference", "compilation-errors.md")


def aplati(markdown):
    """Rend un markdown cherchable PHRASE par phrase.

    Les enonces de ce skill vivent dans des blocs `>` replies a 95 colonnes : une
    affirmation y est coupee en deux par un retour a la ligne, et un test qui la cherche
    telle qu'elle se LIT ne la trouve pas. On enleve donc les marques de citation et on
    ecrase les blancs -- l'ancre porte alors sur la phrase, pas sur sa mise en page (qui
    peut changer sans que l'enonce change).
    """
    return re.sub(r"\s+", " ", markdown.replace("\n>", " "))


def ligne_de_table(markdown, cas, verdict):
    """La ligne de TABLE markdown dont la 1re colonne porte `cas` et dont la 2e VAUT
    exactement `verdict`, ou None.

    Colonne par colonne, et non sur la ligne entiere : la ligne « la meme `.dhps`,
    **non** listee » porte deja `**non**` dans son cas -- une ancre sur la ligne entiere
    passait encore si son verdict etait inverse, et un debut de cellule laissait
    passer « -sousproject l'accepte » (mutations du 2026-09-29).
    """
    for ligne in markdown.splitlines():
        if not ligne.lstrip().startswith("|"):
            continue
        cellules = [c.strip() for c in ligne.strip().strip("|").split("|")]
        if len(cellules) >= 2 and cas in cellules[0] and cellules[1] == verdict:
            return ligne
    return None


def parser(log, *extra):
    r = subprocess.run([sys.executable, PARSE, "--path", log] + list(extra),
                       capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    try:
        return json.loads(out[out.index("{"):])
    except Exception:
        return {}


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    tmp = tempfile.mkdtemp(prefix="compil_")
    echecs = []

    def check(titre, cond, detail=""):
        if cond:
            print("  OK    %s" % titre)
        else:
            print("  ECHEC %s  %s" % (titre, detail))
            echecs.append(titre)

    try:
        vide = os.path.join(tmp, "vide.txt")
        io.open(vide, "w", encoding="iso-8859-1", newline="").write("")
        plein = os.path.join(tmp, "plein.txt")
        io.open(plein, "w", encoding="iso-8859-1", newline="").write(
            "Compilation\r\nErreur(s)=0 Avertissement(s)=0\r\n")

        gros = os.path.join(tmp, "gros.dhop")
        io.open(gros, "wb").write(b"\x00" * (2 * 1024 * 1024))     # 2 Mo
        petit = os.path.join(tmp, "petit.dhop")
        io.open(petit, "wb").write(b"\x00" * 620 * 1024)           # 620 Ko
        stub = os.path.join(tmp, "stub.dhop")
        io.open(stub, "wb").write(b"\x00" * 1024)                  # 1 Ko

        # --- 1. log NON vide : l'option ne fait rien, meme sur un objet ABSENT ---------
        absent = os.path.join(tmp, "nexiste_pas.dhop")
        js = parser(plein, "--check-outputs", absent)
        # On lit le MESSAGE, pas le JSON entier. La version precedente formait un
        # `or` dont le second operande etait toujours vrai sur ce fixture : le cas ne
        # pouvait pas echouer. Il portait pourtant la preuve qui autorise a fermer
        # l'issue -- une preuve qu'aucune mutation ne pouvait faire tomber.
        # On compare les DEUX sorties plutot que de chercher un libelle : le verdict
        # doit etre IDENTIQUE avec et sans `--check-outputs`. Chercher « Absents » ne
        # gardait que l'orthographe du message ; changer le libelle, ou ajouter le
        # constat dans un autre champ, passait.
        ref = parser(plein)
        check("1. log non vide : --check-outputs ne change RIEN au verdict",
              js == ref,
              "avec=%s\nsans=%s" % (json.dumps(js, ensure_ascii=False)[:150],
                                     json.dumps(ref, ensure_ascii=False)[:150]))

        # --- 2. log vide + objet 2 Mo : rattrapage --------------------------------------
        js2 = parser(vide, "--check-outputs", gros)
        check("2. log vide + objet valide : le verdict est rattrape",
              js2.get("success") is True, json.dumps(js2, ensure_ascii=False)[:160])

        # --- 3. TEMOIN : le facteur 3 ne change RIEN au verdict -------------------------
        # C'est le coeur du dossier : 620 Ko et 2 Mo donnent le meme verdict, donc le
        # controle ne peut pas « s'alarmer d'une hausse ». Si ces deux verdicts
        # differaient, une alarme sur la hausse aurait un objet.
        js3 = parser(vide, "--check-outputs", petit)
        check("3. temoin : 620 Ko et 2 Mo donnent le MEME verdict",
              js3.get("success") == js2.get("success") is True,
              "petit=%s gros=%s" % (js3.get("success"), js2.get("success")))

        # --- 4. seul le plancher fait echouer --------------------------------------------
        js4 = parser(vide, "--check-outputs", stub)
        check("4. un stub de 1 Ko, lui, fait echouer (c'est le plancher)",
              js4.get("success") is False, json.dumps(js4, ensure_ascii=False)[:160])

        # --- 5. le resume du SKILL.md porte la restriction --------------------------------
        md = io.open(SKILL_MD, encoding="utf-8").read()
        check("5. le SKILL.md dit que l'option n'a aucun effet sur un log non vide",
              "N'a aucun effet tant que le log n'est pas vide" in md)
        check("5b. et qu'il n'y a aucune borne haute", "Aucune borne haute" in md)

        # --- 6. les durees ne sont plus indexees sur le mode ------------------------------
        check("6. la duree est indexee sur la volumetrie",
              "depend de la VOLUMETRIE, pas du mode" in md)
        check("6b. le buildall d'un projet de surcharge est distingue",
              "Projet de **surcharge** -- buildall" in md)
        # La borne basse (~20s sur un patch de 2 sources) etait la duree mesuree par un
        # partenaire, jamais reproduite : elle ne s'ecrit plus, ni la comparaison qu'elle portait.
        check("6c. l'incremental n'annonce ni minimum ni la duree d'un partenaire",
              "jusqu'a ~4.5 min" in md and "~4.5 min minimum" not in md
              and "~20s" not in md and "patch localise" not in md
              and "competitive avec le harness" not in md)

        # --- 7. le silence sur les secrets est comble ---------------------------------------
        check("7. le SKILL.md dit qu'aucun secret n'est transmis",
              "Aucun secret n'est requis ni ecrit dans le `.ps1`" in md)

        # --- 8. `-source` est documente, et `-sousproject` porte son extension --------------
        syn = io.open(SYNTAX, encoding="utf-8").read()
        check("8. `-source` figure dans la table de syntaxe", "| `-source` |" in syn)
        # Regle « rien de non confirme » : la reexpansion des includes et son « facteur 3 »
        # etaient rapportes par un partenaire, jamais mesures ici -- ils ne s'ecrivent plus.
        check("8b. et elle ne pretend plus une reexpansion des includes ni un facteur de taille",
              "Reexpanse les includes" not in syn and "facteur 3" not in syn
              and "reexpansion des includes" not in io.open(SKILL_MD, encoding="utf-8").read())
        check("8c. `-sousproject` exige l'extension .dhps",
              "avec l'extension `.dhps`" in syn)

        # --- 9. le piege [communs] distingue mesure et non mesure ----------------------------
        check("9. l'encadre [communs] qualifie l'action",
              "avec `-action build`" in md and "-action buildall" in md)
        check("9b. et il dit ce que personne n'a mesure",
              "La reciproque n'a ete mesuree par personne" in md)

        # --- 9, 9b. le `--help` du script, pas seulement la page ----------------------
        # Deux endroits a corriger : la table de syntaxe ET le `--help`.
        # Seule la
        # table avait un cas. Le mot « basename », qui signifie ailleurs dans ce skill
        # « nom sans chemin », se lisait ici « nom nu » -- c'est ce qui a fait perdre une
        # compilation au partenaire.
        aide = subprocess.run(
            [sys.executable, os.path.join(SKILL, "scripts", "compile_project.py"),
             "--help"], capture_output=True).stdout.decode("utf-8", "replace")
        # Le bloc d'OPTION, pas la ligne d'usage : `find` sur le nom nu tombait
        # sur la premiere occurrence, qui ne porte aucune description.
        # Le bloc d'OPTION est le seul ou le nom est en debut de ligne, indente
        # de deux espaces : la ligne `usage:` porte `[--sousproject SOUSPROJECT]`.
        marque = "\n  --sousproject SOUSPROJECT"
        i = aide.replace("\r\n", "\n").find(marque)
        # Borner au bloc de CETTE option : une fenetre de 320 caracteres deborde sur
        # l'option suivante, et le mot « AVEC » se lisait chez le voisin `--source`.
        plat = aide.replace("\r\n", "\n")
        fin = plat.find("\n  --", i + 1)
        bloc = plat[i:fin if fin > 0 else i + 320] if i >= 0 else ""
        check("10. le bloc d'option --sousproject a bien ete trouve",
              i >= 0, "marque absente du --help")
        check("10b. le --help de --sousproject exige l'extension .dhps",
              "AVEC l'extension .dhps" in bloc, bloc[:200])
        # La famille des formulations qui reintroduisent l'ambiguite, pas seulement
        # l'orthographe exacte qui l'avait causee.
        flou = [m for m in ("basename", "ou sans", "sans l'extension",
                            "avec ou sans") if m in bloc.lower()]
        check("10c. et aucune formulation ne rend l'extension optionnelle",
              not flou, "%s dans : %s" % (flou, bloc[:160]))

        # --- 11. perimetre compile : la concordance ne produit AUCUN constat ----------
        # Le seul etat que les fixtures ne portent pas : un resume dont les compteurs
        # TOMBENT sur le nombre de fichiers nommes. Sans ce cas, rien ne garde le fait
        # que le constat d'ecart ne s'emet pas en permanence.
        concordant = os.path.join(tmp, "perimetre_concordant.txt")
        with io.open(concordant, "w", encoding="iso-8859-1", newline="") as f:
            f.write("[TOTAL_ERRORS]0\r\n"
                    "[INFO]</src/masource.dhsq>  version : 2021-406\r\n"
                    "========== Erreur(s)=0   Warning(s)=0   Diva=0   Masques=0   "
                    "Dictionnaires=0   Sql=1 ==========\r\n")
        js11 = parser(concordant)
        check("11. perimetre concordant : aucun constat d'ecart n'est emis",
              js11.get("compiled_files_count") == 1
              and "info_compiled_files_ecart" not in js11,
              json.dumps(js11, ensure_ascii=False)[:200])

        # --- 11b. l'ecart est un CONSTAT, pas un verdict -------------------------------
        desaccord = os.path.join(tmp, "perimetre_ecart.txt")
        with io.open(desaccord, "w", encoding="iso-8859-1", newline="") as f:
            f.write("[TOTAL_ERRORS]0\r\n"
                    "[INFO]</src/masource.dhsq>  version : 2021-406\r\n"
                    "========== Erreur(s)=0   Warning(s)=0   Diva=0   Masques=0   "
                    "Dictionnaires=0   Sql=3 ==========\r\n")
        js11b = parser(desaccord)
        check("11b. un ecart est signale ET laisse le verdict a success:true",
              js11b.get("info_compiled_files_ecart") is not None
              and js11b.get("success") is True,
              json.dumps(js11b, ensure_ascii=False)[:220])

        # --- 12. les enonces corriges ---------------------------------------------------
        # Ancrage sur la PHRASE (cf. aplati) -- et sur la CONSIGNE qu'elle porte : quel nom
        # viser, dans quel sens git deplace les dates, quel code a ete observe, ce que fait
        # `-sousproject` d'une `.dhps` non listee. Un titre en gras ou un debut de cellule
        # se garde mal : une consigne inversee le laisse intact (mutations du 2026-09-29).
        # Une ancre NEGATIVE ne porte que sur une phrase qui a reellement figure, fausse,
        # dans une version de ces pages : elle garde son retour, elle ne garde rien d'autre.
        md_plat = aplati(md)
        syn_plat = aplati(syn)
        err_plat = aplati(io.open(ERREURS, encoding="utf-8").read())

        # 12. Perimetre de compilation : les QUATRE cas mesures le 2026-09-29. La cellule de
        # verdict est comparee EN ENTIER : « -sousproject la refuse » inverse en « l'accepte »,
        # ou « build et buildall » reduit a « buildall seulement », doit tomber.
        cas_mesures = (
            ("`.dhps` listee dans `[sousprojets]` du `.dhpt`",
             "**oui** (`build` et `buildall` ; `-sousproject` accepte)"),
            ("la meme `.dhps`, **non** listee",
             "**non** (ni `build` ni `buildall`) ; `-sousproject` la refuse (« inexistant »)"),
            ("surcharge `<nom>u.dhps` (en-tete `xwin-s-sprojet`), jamais listee",
             "**oui**, avec son sous-projet standard ; `-sousproject` doit viser le nom standard"),
            ("source declaree dans aucun `.dhps` ni `.dhpt`", "**non**"),
        )
        for cas, verdict in cas_mesures:
            check("12. perimetre, cas mesure : %s -> %s" % (cas[:40], verdict[:40]),
                  bool(ligne_de_table(syn, cas, verdict)), "ligne absente ou verdict change")
        # #892 / #674 : ce que les partenaires ont vu est VRAI -- pour des SURCHARGES `u`
        # (troisieme cas) ; l'explication « balaye le repertoire » est refutee par le deuxieme.
        check("12l. #892/#674 : l'observation confirmee, limitee aux .dhps dont le NOM finit en u -- en-tete non lu",
              "**#892 et #674 ont bien vu** : leurs sources etaient declarees dans des `.dhps` "
              "absentes de `[sousprojets]` et dont le **nom se termine en `u`** (les retours ne "
              "donnent pas l'en-tete : ce sont des surcharges d'apres leur nom, en-tete non lu), "
              "et elles ont ete compilees -- c'est le troisieme cas." in syn_plat)
        check("12l-a. ... et l'explication « balaye le repertoire » refutee par le cas 2",
              "« xwin7 balaye le repertoire du projet » ne tient pas : la meme `.dhps` "
              "**ordinaire**, posee a cote et non listee, n'est **pas** compilee (deuxieme cas)."
              in syn_plat)
        # Le lien surcharge/standard n'est pas attribue au NOM des fichiers (decision 2).
        check("12l-b. pas de « par le nom » : la mesure ne le dit pas, ne pas s'y fier",
              "decrit par `managing-diva-projects` (en-tete `xwin-s-sprojet`" in syn_plat
              and "La mesure ne dit pas s'il passe par le **nom** des fichiers : ne pas "
                  "s'appuyer sur le suffixe `u` pour predire ce qui sera compile." in syn_plat
              and syn_plat.count("par le **nom**") == 1
              and "par le nom" not in md_plat.replace("par le nom STANDARD", "")
              and "par son nom" not in syn_plat + md_plat)
        check("12l-c. l'ancienne refutation de #892 n'est plus dans le SKILL.md",
              "Le retour d'origine rapportait l'inverse" not in md_plat
              and "(#674) **n'est pas mesure**" not in md_plat)
        check("12m. et la consigne de lire le log survit a la correction",
              "**lire le log**, que `compiled_files` rend directement exploitable" in syn_plat)
        check("12b. l'ecart de perimetre est dit consultatif, jamais bloquant",
              "prefixe `info_` = **consultatif, jamais bloquant**" in md_plat
              and "`success` n'en depend pas" in md_plat)
        check("12b-2. ... et sa cause dite NON etablie (plus « un ecart est normal »)",
              "sa cause n'est pas etablie" in md_plat and "Un ecart est normal" not in md_plat)
        # Regle « rien de non confirme » : la recompilation d'un source d'un AUTRE sous-projet
        # (#801) a ete observee une fois et jamais reproduite : elle ne s'ecrit plus. Reste ce
        # qui tient sans elle -- la commande dit ce qu'on vise, le log ce qui est compile.
        check("12c. `-source` dit ce qu'on vise ; ce qui est compile se lit dans compiled_files",
              "`-source` dit ce qu'on vise, pas ce que xwin7 fait" in md_plat
              and "lire `compiled_files`" in md_plat
              and "appartenant a un **autre** sous-projet" not in md_plat
              and "non reproduit ici" not in syn_plat)
        # #926 : un volet avait ete redocumente avec un mecanisme non
        # mesure. Le piege [communs] existant suffit ; le paragraphe ajoute est retire.
        check("12d. #926 : plus de mecanisme invente pour un fichier neuf de [communs]",
              "Fichier NEUF dans `[communs]` : ignore par `-sousproject`" not in md_plat
              and "il n'a jamais ete compile, il n'y a donc rien a" not in md_plat
              and "n'y est de toute facon pas pris" not in syn_plat)
        check("12d-2. ... et le piege [communs] documente reste en place",
              "`-sousproject` ne recompile **pas** les fichiers des groupes `[communs]`"
              in md_plat)
        # #954 : le mecanisme vient de la documentation Xwin (un build choisit ses fichiers
        # par leurs dates) ; git rend le source plus RECENT (mesure). Le symptome vu par le
        # partenaire (« Donnee inconnue » dans l'editeur) n'a pas ete reproduit : il ne
        # s'ecrit plus.
        check("12e. `Erreur(s)=0` ne vaut pas preuve de regeneration, mecanisme documente",
              "ne prouve pas que les objets ont ete REGENERES" in md_plat
              and "« en fonction des dates de modification des fichiers » (documentation "
                  "Xwin, « Pour construire un projet »)" in md_plat
              and "Donnee inconnue" not in md_plat)
        check("12e-2. #954 : git rend le source plus RECENT que l'objet -- les deux pages",
              "un `git checkout` ecrit les fichiers a l'heure du checkout (mesure : le source "
              "devient plus **recent**)" in md_plat
              and "git ecrit les fichiers a l'heure du checkout, le source devient donc plus "
                  "**recent** que l'objet (mesure)" in err_plat
              and "qui remet les horodatages en arriere" not in md_plat
              and "remet le **mtime du source en arriere**" not in err_plat)
        # Rien de non confirme : le controle rapide donne par le partenaire (le champ cherche dans
        # le binaire d'un .dhoq), sa decouverte (« le partenaire a trouve ») et le symptome qu'il
        # a vu (« Donnee inconnue » dans l'editeur de masque) ne s'ecrivent plus ; le mecanisme
        # documente, si.
        check("12f. la page de reference dit le mecanisme, sans le symptome ni le controle non reproduits",
              "Donnee inconnue" not in err_plat and "Erreur numero 19" not in err_plat
              and "« en fonction des dates de modification des fichiers » (documentation Xwin, "
                  "« Pour construire un projet »)" in err_plat
              and "----DebutChamp----" not in err_plat
              and "donne par le partenaire" not in err_plat
              and "Le partenaire a trouve" not in err_plat)
        check("12f-2. ... et ne pretend pas plus que l'observe sur les objets",
              "Un objet compile porte la declaration de chaque champ" not in err_plat
              and "qui detecte le meme genre de decalage" not in err_plat)
        # #1015 : le code `3221226525` et son etiquette d'origine ont ete vus par un partenaire,
        # jamais reproduits : ils ne s'ecrivent plus. Reste ce qui a ete observe ici (retour
        # interne de mai 2026 : `AccessViolationException`, exit code 3, sans invalider la
        # compilation) et la regle du script -- le verdict ne vient jamais de l'exit code (12h).
        _cp = io.open(os.path.join(SKILL, "scripts", "compile_project.py"), encoding="utf-8").read()
        check("12g. crash de fin de processus : la forme observee ici, sans le code rapporte par #1015",
              "forme observee : `AccessViolationException` (exit code 3), qui n'invalide pas la "
              "compilation." in md_plat
              and not re.search(r"3221226|0xC00004|retour d'origine|Formes rencontrees", md_plat)
              and "(STACK_BUFFER_OVERRUN) et son equivalent signe" not in md_plat)
        check("12g-2. ... ni dans le script",
              not re.search(r"3221226|0xC00004|observe par #1015|crashe couramment", _cp))
        check("12h. et le verdict ne vient jamais de l'exit code",
              "**jamais** de l'exit code" in md_plat)
        check("12h-2. la taille des objets n'entre dans le verdict que sur un log vide",
              "La taille des objets n'entre dans le verdict que sur un log **vide**" in md_plat
              and "et de la **taille des objets** produits" not in md_plat)
        check("12i. `--project` vise le `.dhpt` de surcharge du workspace",
              "`--project` doit etre le `.dhpt` **de surcharge du workspace**" in md_plat
              and "Viser le standard recompile le standard" not in md_plat)
        # #799/#801 (decision 1) : la CONSIGNE -- viser le nom standard -- partout ou elle
        # est donnee. Le retour contraire, non reproduit, ne s'ecrit plus (rien de non confirme).
        check("12i-2. Piege surcharge : viser le nom STANDARD (titre, refus du nom u, resultat)",
              "**Piege surcharge -- viser le nom STANDARD, pas le nom `u` (#224/#308).**" in md_plat
              and "`-sousproject \"<nom>u.dhps\"` repond `Sous projet <nom>u.dhps inexistant "
                  "dans le projet` (0 fichier compile)" in md_plat
              and "`-sousproject \"<nom>.dhps\"` -- le nom **standard** -- donne 0 erreur" in md_plat
              and "**sans** recompiler les sources standard" in md_plat
              and "n'est **jamais** ciblable directement par `-sousproject`" not in md_plat)
        check("12i-3. ... le retour contraire non reproduit n'est plus ecrit ; sur un refus, lire "
              "[sousprojets] et laisser le log trancher",
              "Retour contraire" not in md_plat and "#801" not in md_plat
              and "Sur un refus (« inexistant », 0 fichier compile), lire `[sousprojets]` du "
                  "`.dhpt` vise, essayer l'autre nom, et laisser le log trancher." in md_plat)
        check("12i-3b. ... ni dans la table de syntaxe (`-sousproject`)",
              "retour contraire" not in syn_plat.lower() and "#801" not in syn_plat)
        check("12i-4. ... et l'arbre de decision le rappelle pour un fichier de surcharge",
              "Pour un fichier de **surcharge**, `--sousproject` vise le sous-projet "
              "**STANDARD**, pas la `.dhps` `u` que xwin7 refuse" in md_plat)
        check("12j. le harness ne prouve pas que le source TOURNE",
              "**l'ERP ne les charge jamais**" in md_plat
              and "prouve que le source **compile**, pas qu'il **tourne**" in md_plat)
        check("12j-2. ... et la moitie actionnable : vrai .dhpt, puis test dans l'ERP",
              "compiler dans le **vrai `.dhpt`**" in md_plat
              and "puis tester dans l'ERP" in md_plat)
        # La table de syntaxe porte la meme consigne que le SKILL.md.
        check("12k. la table de syntaxe : une surcharge se vise par le nom STANDARD",
              "une `.dhps` de **surcharge** se vise par le nom **standard**" in syn_plat
              and "cf. « Perimetre de compilation » ci-dessous" in syn_plat
              and "ce qu'il a compile se lit dans `compiled_files` du rapport" in syn_plat
              and "(#674) n'est pas mesure" not in syn_plat)

        # --- 13. ce que les correctifs doivent dire au partenaire ----------------------
        # #561 : l'echec « chemins implicites » a une conduite ecrite (le verdict reste un
        # echec), et la doctrine ne prete plus d'office un mauvais implicite actif.
        check("13a. #561 : les causes hors compilation sont documentees, avec la conduite",
              "`info_other_errors_causes`" in md_plat
              and "**meme a `Erreur(s)=0`** (#561)" in md_plat
              and "la compilation n'a pas eu lieu dans l'environnement du projet" in md_plat)
        check("13a-2. ... sans imputer d'office un mauvais implicite actif",
              "souvent un **mauvais implicite actif**" not in md_plat
              and "(sources non résolues → **mauvais implicite**)" not in md_plat
              and "« faux positif mauvais implicite »" not in md_plat)
        check("13b. `info_auto_recompiled` est documente", "`info_auto_recompiled`" in md_plat)
        # #622 : lister les projets qui declarent le fichier AVANT de conclure.
        check("13c. #622 : l'etape « avant de conclure » et sa commande",
              "**Avant de conclure « compile » (#622)**" in md_plat
              and "--declarations <fichier>" in md_plat)
        # #733 (mesure du 2026-09-29) : une surcharge compile dans un harness --from-dhpt.
        check("13d. #733 : la page dit la mesure -- une surcharge compile dans le harness",
              "Une **surcharge** `.dhsp` (`OverWrite '<base>.dhop'`), elle, s'y compile : "
              "mesure du 2026-09-29" in md_plat
              and "**une seule** surcharge mesuree : une surcharge qui reference des modules du "
              "standard n'a pas ete essayee" in md_plat
              and "L'echec rapporte par #733" not in md_plat
              and "**une surcharge n'y est pas compilable**" not in md_plat
              and "**Ce succes ne prouve pas**, lui, que la surcharge est **prise** a l'execution"
              in md_plat
              and "**Refuse une surcharge**" not in md_plat)
        check("13d-2. ... et les replis #200/#308 par le harness sont bornes aux sources programme",
              "une surcharge `.dhsp` y compile (mesure), un masque non" in md_plat
              and "(cf. #200) -- sources programme seulement" in md_plat)
        # Faux succes : le rapport doit etre celui de CETTE compilation, ecrit par xwin7.
        check("13e. log perime / xwin7 non demarre : un succes exige xwin7_demarre=true",
              "`log_perime: true`" in md_plat
              and "Un succes exige aussi `xwin7_demarre: true`" in md_plat)
        check("13e-2. ... exit_code est celui de xwin7, null quand il n'a pas demarre",
              "`exit_code` est le code de xwin7, `null` quand il n'a pas demarre" in md_plat)
        check("13e-3. ... et la limite NON mesuree (en-tete seul puis crash) est ecrite",
              "Limite **non mesuree** : un xwin7 qui n'ecrirait que l'en-tete "
              "`[TOTAL_ERRORS]0` puis mourrait donnerait un succes" in md_plat)
        # #355 : plus de profil fige dans un exemple, et la lecture des [profil] reste une
        # etape des prerequis.
        textes_exemples = md + syn + io.open(os.path.join(SKILL, "scripts", "compile_project.py"),
                                             encoding="utf-8").read()
        figes = [f for f in ('profile "developpement"', 'profile "développement"')
                 if f in textes_exemples]
        etape1 = md[md.find("### Etape 1"):md.find("### Etape 2")]
        check("13f. #355 : aucun exemple ne fige le profil (accentue ou non)",
              not figes and '--profile "<PROFIL>"' in md, repr(figes))
        check("13f-2. #355 : l'etape 1 fait lire les [profil] du .dhpt",
              "- Profil lu dans les `[profil]` du `.dhpt` (`--list-profiles`), jamais presume "
              "(#355)" in etape1)
        # #1021 (mesure du 2026-09-29) : le nom du log est RELU sur le disque.
        check("13g. #1021 : log_file est le nom relu sur le disque, et la mesure est citee",
              "**`log_file` : le nom relu sur le disque apres la compilation** (#1021)" in md_plat
              and "`Casse_Test.txt` demande, `casse_test.txt` ecrit" in md_plat
              and "xwin7 recoit en `-output` le chemin **resolu**" in md_plat
              and "`log_file` rend la casse EXACTE de `--log-path`" not in md_plat)
        # #926 : le log vide rapporte par un partenaire n'a pas ete reproduit -- ni lui, ni
        # l'hypothese qu'on lui opposait (alias 8.3) ne s'ecrivent plus. Reste la regle.
        check("13h. #926 : le log vide rapporte et l'hypothese 8.3 ne s'ecrivent plus ; la regle reste",
              "#926" not in md_plat and "alias 8.3 dans le chemin" not in md_plat
              and "a ete rapporte" not in md_plat
              and "Log vide = echec (xwin7 ecrit toujours un resume quand il termine "
                  "normalement)." in md_plat)
        # La remontee des cles : la page dit la meme exclusion que le test de compile_project.
        check("13i. la page dit les deux seules cles non remontees : file et warnings",
              "**Toutes** les cles du parseur remontent (sauf `file` et `warnings`)" in md_plat)
        # Quitus : une affirmation qui reposait sur la fusion de la surcharge est qualifiee.
        check("13j. quitus : ce qu'il detecte est dit non verifie (pas de fusion affirmee)",
              "Ce qu'il detecte au juste n'est **pas verifie** ici" in err_plat
              and "il detecte notamment le piege" not in err_plat)

        # --- 14. les evals ne contredisent plus les pages ------------------------------
        evals = json.load(io.open(os.path.join(SKILL, "evals.json"), encoding="utf-8"))
        par_id = {s["id"]: " ".join(s["expected_behavior"]) for s in evals["scenarios"]}
        c14 = par_id.get("case-14-sousproject-surcharge-nom-standard", "")
        check("14a. case-14 (#224/#799) : recommande le nom STANDARD, sans le retour contraire non reproduit",
              "Recommande de passer le nom STANDARD sans 'u'" in c14
              and "Recommande de passer le nom 'u'" not in c14
              and "jamais ciblable" not in c14 and "#801" not in c14
              and "laisse le log trancher" in c14)
        check("14b. case-19 (#892/#674) : les quatre cas, plus « #674 non mesure »",
              "n'est pas mesure" not in par_id.get("case-19-perimetre-compile", "")
              and "surcharge" in par_id.get("case-19-perimetre-compile", "")
              and "est normal" not in par_id.get("case-19-perimetre-compile", ""))
        check("14c. case-17 (#216) : la .dhps orpheline se lit par son en-tete d'abord",
              "xwin-s-sprojet" in par_id.get("case-17-dhps-orpheline", ""))
        c22 = par_id.get("case-22-harness-surcharge", "")
        check("14d. case-22 (#733) : le harness compile une surcharge (mesure), nom STANDARD",
              "OUI, c'est possible : un harness --from-dhpt" in c22
              and "--sousproject vise le sous-projet STANDARD" in c22
              and "refuse une surcharge" not in c22)
        check("14e. case-15 (#200) : le chirurgical d'une surcharge vise le sous-projet STANDARD",
              "pour une surcharge, -sousproject vise le sous-projet STANDARD"
              in par_id.get("case-15-build-bloque-fichiers-tiers", ""))

        # ---- 15. N1 (chemin du .ps1), N2 (#355) et la FAMILLE de phrases
        # interdites (N4). Les ancres ci-dessus prouvent la PRESENCE d'une phrase ; aucune ne
        # prouve l'ABSENCE d'une phrase CONTRAIRE ajoutee ailleurs (mutations :
        # « xwin7 relie la surcharge a la standard par le nom », « xwin7 balaye le repertoire »,
        # « le nom `u` est accepte » passaient toutes). La famille est jugee phrase par phrase,
        # sur toutes les pages et les evals : une phrase qui affirme une consigne INVERSE est
        # refusee, sauf si elle porte, dans la meme phrase, ce qui la retourne (« ne tient pas »).
        evals_brut = io.open(os.path.join(SKILL, "evals.json"), encoding="utf-8").read()
        txt = {"SKILL.md": aplati(io.open(SKILL_MD, encoding="utf-8").read()),
               "xwin7-syntax.md": aplati(io.open(SYNTAX, encoding="utf-8").read()),
               "compilation-errors.md": aplati(io.open(ERREURS, encoding="utf-8").read()),
               "evals.json": aplati(evals_brut)}
        script = io.open(os.path.join(SKILL, "scripts", "compile_project.py"), encoding="utf-8").read()
        limite = int(re.search(r"(?m)^LIMITE_CHEMIN_PS1 = (\d+)", script).group(1))
        check("15a. N1 : SKILL.md dit la limite du chemin du .ps1 (celle du script, moins un) et l'evitement",
              ("%d caracteres, pas %d" % (limite - 1, limite)) in txt["SKILL.md"]
              and "`ps1_deplace`" in txt["SKILL.md"]
              and "un `--ps1-dir` trop long est refuse" in txt["SKILL.md"], "limite=%d" % limite)
        check("15b. N1 : la cause MESUREE remplace « antivirus : non mesure » (SKILL.md, evals)",
              "strategie d'execution, antivirus : non mesure" not in txt["SKILL.md"]
              and "260 caracteres ou plus, que le script evite" in txt["SKILL.md"]
              and "n'a rien rapporte (strategie d'execution, antivirus)" not in txt["evals.json"]
              and "cause mesuree : un chemin de .ps1 de %d caracteres" % limite in txt["evals.json"])
        check("15c. N1 : xwin7-syntax.md dit ou le .ps1 est pose, et l'exception a %d caracteres" % limite,
              ("sauf si son chemin y atteindrait %d caracteres" % limite) in txt["xwin7-syntax.md"])
        _i = txt["compilation-errors.md"].find("Premiere cause a ecarter (#355)")
        _j = txt["compilation-errors.md"].find("Seconde cause, script contourne")
        check("15d. N2 (#355) : « Profil absent du projet » ecarte d'abord le profil NON declare, l'encodage vient ensuite",
              0 <= _i < _j and "pas declare" in txt["compilation-errors.md"][_i:_i + 200]
              and "--list-profiles" in txt["compilation-errors.md"][_i:_j])
        _c3 = par_id.get("case-3", "")
        check("15e. N2 : case-3 ouvre sur le profil NON declare, plus sur l'encodage",
              0 <= _c3.find("NON DECLARE") < _c3.find("encodage du nom de profil"), _c3[:120])

        # La recette express (#355) continuait ses lignes par DEUX barres inverses : dans un bloc
        # bash, la commande ne se poursuit pas -- c'est la recette que #355 visait.
        _bs = chr(92)
        _doubles = [(nom, i + 1) for nom in ("SKILL.md", "xwin7-syntax.md", "compilation-errors.md")
                    for i, l in enumerate(io.open({"SKILL.md": SKILL_MD, "xwin7-syntax.md": SYNTAX,
                                                   "compilation-errors.md": ERREURS}[nom],
                                                  encoding="utf-8").read().splitlines())
                    if l.rstrip().endswith(_bs * 2)]
        check("15g. aucune ligne d'un bloc de commande ne se poursuit par DEUX barres inverses",
              not _doubles, "%s" % _doubles[:4])

        INTERDITES = [
            (r"(?i)(relie|lie|rattache|associe)\w*[^;]{0,80}\bpar le \*{0,2}nom",
             r"(?i)ne dit pas|ne pas|non discrimine|non mesure|n'est pas etabli",
             "decision 2 : le lien surcharge/standard n'est pas etabli « par le nom »"),
            (r"(?i)\bbalai(e|ent|e)\b|\bbalaye\b", r"(?i)ne tient pas|fausse|explication avancee",
             "decision 2 : xwin7 ne balaie pas le repertoire du projet"),
            (r"(?i)nom \W?u\W? (est|reste|serait|sera) (accepte|valide|ciblable|utilisable)", None,
             "decision 1 : le nom `u` est REFUSE par -sousproject"),
            (r"(?i)\b(cibler|viser|passer|utiliser)\b[^;]{0,40}(nom \W?u\W?|dhps \W?u\W?|<nom>u\b)",
             r"(?i)refuse|inexistant|ne pas|jamais|plutot que|au lieu|non |pas ",
             "decision 1 : on vise le nom STANDARD, pas le nom `u`"),
        ]
        contraires = []
        for page, texte in txt.items():
            for phrase in re.split(r"(?<=[.!?;])\s+", texte):
                for motif, exception, decision in INTERDITES:
                    if re.search(motif, phrase) and not (exception and re.search(exception, phrase)):
                        contraires.append("%s [%s] : %.110s" % (page, decision[:9], phrase))
        check("15f. N4 : aucune phrase des pages ni des evals n'affirme une consigne contraire aux decisions 1 et 2",
              not contraires, " | ".join(contraires[:3]))

        # ---- 16. ce qu'un partenaire a vecu et que nous n'avons pas reproduit ne s'ecrit pas.
        # Chaque garde porte sur la PHRASE retiree (accents ignores, markdown aplati), pas sur le
        # numero d'issue, qui reste en provenance des regles verifiees. Le mecanisme qui reste
        # est ancre a cote, sur sa source (documentation Harmony, documentation Microsoft).
        def _sa(t):
            return "".join(c for c in unicodedata.normalize("NFKD", t)
                           if not unicodedata.combining(c))
        _scripts = {nom: _sa(io.open(os.path.join(SKILL, "scripts", nom), encoding="utf-8").read())
                    for nom in ("compile_project.py", "generate_harness.py", "parse_compilation.py")}
        _pages = {nom: _sa(t) for nom, t in txt.items()}
        RETIRES = [
            ("SKILL.md", r"#799 passait le nom du fichier de base",
             "#799 : le nom passe par le partenaire a `-source`"),
            ("SKILL.md", r"source frequente de compils",
             "#235 : la frequence d'une compilation sous le mauvais utilisateur"),
            ("SKILL.md", r"autre branche", "#345 : des objets construits depuis une autre branche"),
            ("SKILL.md", r"dialogue de demarrage", "#196 : xwin7 bloque sur un dialogue de demarrage"),
            ("SKILL.md", r"fausses erreurs bloquent", "#196 : la cascade de fausses erreurs"),
            ("SKILL.md", r"\bEDR\b|\bIOC\b|bloque/signale", "#217 : le blocage par l'EDR"),
            ("xwin7-syntax.md", r"\bEDR\b|\bIOC\b|bloque/signale|process tue", "#217 : le blocage par l'EDR"),
            ("evals.json", r"\bEDR\b|\bIOC\b|process tue", "#217 : le blocage par l'EDR"),
            ("evals.json", r"cause frequente", "la frequence d'un environnement mal charge"),
            ("evals.json", r"autre branche", "#345 : des objets construits depuis une autre branche"),
            ("compile_project.py", r"\bEDR\b|\bIOC\b|bloque/signale|process tue",
             "#217 : le blocage par l'EDR"),
            # Coherence de #217 une fois l'EDR retire : RemoteSigned n'est pas la strategie par
            # defaut d'un poste client (Restricted, documentation Microsoft).
            ("xwin7-syntax.md", r"usuelle RemoteSigned", "#217 : « la policy usuelle RemoteSigned »"),
            ("evals.json", r"usuelle RemoteSigned", "#217 : « la policy usuelle RemoteSigned »"),
            ("compile_project.py", r"usuelle RemoteSigned", "#217 : « la policy usuelle RemoteSigned »"),
            ("generate_harness.py", r"rapportait l'inverse",
             "#733 : l'echec rapporte avec l'ancien harness"),
            ("parse_compilation.py", r"deja rencontree", "#310/#161 : une cause « deja rencontree »"),
        ]
        for n, (nom, motif, quoi) in enumerate(RETIRES, 1):
            texte = _pages.get(nom, _scripts.get(nom))
            m = re.search(motif, texte or "", re.I)
            check("16a-%d. %s -- retire, pas revenu : %s" % (n, nom, quoi),
                  texte is not None and not m, m.group(0) if m else "")
        check("16b. ... et le mecanisme garde est ancre sur sa source : les chemins implicites",
              "(documentation Harmony, « Chemins implicites »)" in _pages["SKILL.md"]
              and "xwin7 doit tourner **dans l'environnement deja charge** (#196)." in _pages["SKILL.md"])
        check("16c. ... et la strategie d'execution requise, GPO comprise (documentation Microsoft), "
              "sans promettre de la contourner",
              "Une strategie fixee par Group Policy l'emporte sur toutes les autres, `-ExecutionPolicy` "
              "en ligne de commande compris (documentation Microsoft, `about_Execution_Policies`)"
              in _pages["xwin7-syntax.md"]
              and "pas `Restricted`, valeur par defaut d'un poste client Windows" in _pages["xwin7-syntax.md"]
              and "documentation Microsoft about_Execution_Policies" in _pages["evals.json"]
              and "Ne promet PAS que l'operateur d'appel contourne une GPO" in _pages["evals.json"])

    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
