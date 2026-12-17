# -*- coding: utf-8 -*-
"""Faux `gh` des tests : simule GitHub sur un etat local, journalise CHAQUE appel. Aucun reseau.

Il n'est jamais lance directement : `sitecustomize.py` (meme repertoire) redirige vers lui
tout appel a `gh` des processus de test -- y compris ceux que les scripts du skill lancent
eux-memes. Il ne s'active que si FAUX_GH_ETAT est posee.

Etat (FAUX_GH_ETAT, fichier JSON), toutes les clefs facultatives :
    permission   "READ" | "TRIAGE" | ...   viewerPermission du compte (defaut READ)
    issues       {"901": {"labels", "body", "comments", "title", "url", "state"}}
                 state : "open" (defaut) | "closed"
    edit_ko      true : `issue edit --title` / `--body-file` echoue (refus de GitHub simule)
    prochaine    numero de la prochaine issue (defaut 901)
    lent         {"issue create": s, "issue edit": s, "issue view": s}  attente AVANT d'agir
    lent_apres   {"issue create": s}   attente APRES avoir agi (l'effet a eu lieu, la reponse tarde)
    relecture_ko   true : `issue view` echoue
    liste_ko       true : la liste des issues du compte echoue
    auth_ko        true : `auth status` echoue (compte non authentifie)
    depot          "org/depot" : STRICT -- toute commande qui vise un depot doit le designer,
                   et ce depot-la ; sinon le faux refuse (code 99). Sans cette clef il ignore
                   le depot, et un script qui oublierait `--repo` passerait pour bon.
Journal (FAUX_GH_JOURNAL) : une ligne JSON {"argv": [...]} par appel, ecrite AVANT d'agir.

Ce que ce faux reproduit, tel que les partenaires l'ont mesure : `issue create --label X`
cree l'issue et IGNORE les labels en silence en dessous du droit TRIAGE (code 0) ;
`issue edit --add-label` est refuse franchement en dessous de TRIAGE. `issue edit --title` /
`--body-file` passent sous READ : l'auteur edite sa propre issue (hypothese sur GitHub, non
mesuree). `api repos/o/d/issues/N` rend le corps avec `--jq`, l'issue en JSON sans `--jq`
(numero, etat, titre, corps, url). Ce qu'il ne prouve pas :
le comportement reel de GitHub (voir la section des verifications en environnement reel).
"""
import json
import os
import sys
import time
from pathlib import Path

NIVEAUX = ["NONE", "READ", "TRIAGE", "WRITE", "MAINTAIN", "ADMIN"]
COMPTE = "moi"


def _opt(args, nom):
    return [args[i + 1] for i, a in enumerate(args) if a == nom and i + 1 < len(args)]


def main():
    # Meme regle que tout script livre qui ecrit du JSON non-ASCII : la console d'un poste
    # Windows est en cp1252, et un corps d'issue accentue y sortirait en octets isoles (JSON
    # indecodable, echec silencieux) ou leverait. Ce faux rend des corps d'issue : il force
    # donc son encodage, comme les scripts qu'il sert a tester.
    try:
        for flux in (sys.stdout, sys.stderr):
            if hasattr(flux, "reconfigure") and (flux.encoding or "").lower() != "utf-8":
                flux.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    args = sys.argv[1:]
    journal = os.environ.get("FAUX_GH_JOURNAL")
    if journal:
        with open(journal, "a", encoding="utf-8") as f:
            f.write(json.dumps({"argv": args}, ensure_ascii=False) + "\n")
    chemin_etat = os.environ.get("FAUX_GH_ETAT")
    if not chemin_etat:
        sys.stderr.write("faux gh : FAUX_GH_ETAT absent, appel refuse\n")
        return 97
    etat_path = Path(chemin_etat)
    etat = json.loads(etat_path.read_text(encoding="utf-8")) if etat_path.exists() else {}
    niveau = etat.get("permission", "READ")
    rang = NIVEAUX.index(niveau) if niveau in NIVEAUX else 1
    issues = etat.setdefault("issues", {})
    commande = " ".join(args[:2])

    def sauver():
        tmp = etat_path.with_name(etat_path.name + ".%d.tmp" % os.getpid())
        tmp.write_text(json.dumps(etat, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, etat_path)

    attente = (etat.get("lent") or {}).get(commande)
    if attente:
        time.sleep(float(attente))

    depot = etat.get("depot")
    if depot:
        vise = "absent"
        if commande in ("issue create", "issue view", "issue comment", "issue edit"):
            vise = (_opt(args, "--repo") or [None])[0]
        elif commande == "repo view":
            vise = args[2] if len(args) > 2 else None
        elif args[:1] == ["api"] and len(args) > 1 and args[1].startswith("repos/"):
            vise = "/".join(args[1].split("?")[0].split("/")[1:3])
        if vise != "absent" and vise != depot:
            sys.stderr.write("faux gh : depot vise %r, attendu %r (%s)\n" % (vise, depot, commande))
            return 99

    if args[:1] == ["--version"]:
        print("gh version 0.0.0 (faux)")
        return 0
    if commande == "auth status":
        if etat.get("auth_ko"):
            sys.stderr.write("You are not logged into any GitHub hosts. Run gh auth login\n")
            return 1
        return 0
    if commande == "repo view":
        print(niveau)
        return 0
    if commande == "issue create":
        n = int(etat.get("prochaine", 901))
        etat["prochaine"] = n + 1
        corps = ""
        fichier_corps = _opt(args, "--body-file")
        if fichier_corps:
            corps = Path(fichier_corps[0]).read_text(encoding="utf-8")
        url = "https://github.invalid/org/depot/issues/%d" % n
        demandes = _opt(args, "--label")
        issues[str(n)] = {"title": (_opt(args, "--title") or [""])[0], "body": corps,
                          "labels": demandes if rang >= NIVEAUX.index("TRIAGE") else [],
                          "comments": [], "url": url, "state": "open"}
        sauver()
        apres = (etat.get("lent_apres") or {}).get(commande)
        if apres:
            time.sleep(float(apres))
        print(url)
        return 0
    if commande == "issue view":
        if etat.get("relecture_ko"):
            sys.stderr.write("HTTP 502 (simule)\n")
            return 1
        issue = issues.get(args[2])
        if issue is None:
            sys.stderr.write("issue introuvable\n")
            return 1
        for lbl in issue["labels"]:
            print(lbl)
        return 0
    if commande == "issue comment":
        issue = issues.get(args[2])
        if issue is None:
            return 1
        fichier_corps = _opt(args, "--body-file")
        issue["comments"].append(Path(fichier_corps[0]).read_text(encoding="utf-8")
                                 if fichier_corps else "")
        sauver()
        print(issue["url"] + "#commentaire")
        return 0
    if commande == "issue edit":
        ajouts = _opt(args, "--add-label")
        titre, fichier_corps = _opt(args, "--title"), _opt(args, "--body-file")
        if ajouts and rang < NIVEAUX.index("TRIAGE"):
            sys.stderr.write("GraphQL: %s does not have the correct permissions to execute "
                             "`AddLabelsToLabelable` (addLabelsToLabelable)\n" % COMPTE)
            return 1
        if (titre or fichier_corps) and etat.get("edit_ko"):
            sys.stderr.write("HTTP 422: edition de l'issue refusee (simule)\n")
            return 1
        issue = issues.get(args[2])
        if issue is None:
            return 1
        for lbl in ajouts:
            if lbl not in issue["labels"]:
                issue["labels"].append(lbl)
        if titre:
            issue["title"] = titre[0]
        if fichier_corps:
            issue["body"] = Path(fichier_corps[0]).read_text(encoding="utf-8")
        sauver()
        return 0
    if args[:1] == ["api"] and len(args) > 1:
        chemin, _, requete = args[1].partition("?")
        if chemin == "user":
            print(COMPTE)
            return 0
        morceaux = chemin.split("/")
        if len(morceaux) == 4 and morceaux[3] == "issues":
            if etat.get("liste_ko"):
                sys.stderr.write("HTTP 502 (simule)\n")
                return 1
            if ("creator=%s" % COMPTE) not in requete:
                print("[]")
                return 0
            liste = [{"number": int(n), "html_url": i["url"], "body": i["body"],
                      "title": i.get("title", ""), "state": i.get("state", "open"),
                      "user": {"login": COMPTE}}
                     for n, i in sorted(issues.items(), key=lambda kv: -int(kv[0]))]
            print(json.dumps(liste, ensure_ascii=False))
            return 0
        if len(morceaux) >= 5 and morceaux[3] == "issues":
            issue = issues.get(morceaux[4])
            if issue is None:
                return 1
            if len(morceaux) == 6 and morceaux[5] == "comments":
                for c in issue["comments"]:
                    print(c)
            else:
                if "--jq" in args:
                    print(issue["body"])
                else:
                    print(json.dumps({"number": int(morceaux[4]),
                                      "state": issue.get("state", "open"),
                                      "title": issue.get("title", ""), "body": issue["body"],
                                      "html_url": issue["url"]}, ensure_ascii=False))
            return 0
    sys.stderr.write("faux gh : commande non simulee %r\n" % args)
    return 98


if __name__ == "__main__":
    sys.exit(main())
