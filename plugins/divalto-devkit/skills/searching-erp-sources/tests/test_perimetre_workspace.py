#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le perimetre de `verify_x13.py` : le specifique et le standard du workspace, rien d'autre.

Hors poste : chaque cas fabrique un decor (specifique du workspace, add-on partage, standard,
autre projet) en ISO-8859-1 + CRLF dans un dossier temporaire.

Ce que la suite refuse de laisser revenir :
  * #732 -- `--erp-root` unique : pour couvrir le specifique ET le standard, il fallait leur
    ancetre commun, qui contient aussi les autres projets -- une analyse a lu l'homonyme d'un
    autre client au lieu de la surcharge du workspace ;
  * #899 -- une demande qui porte sur le specifique n'avait pas de place : la verification
    ne savait regarder que le standard ;
  * regle -- standard et specifique se lisent comme un tout, le specifique
    d'abord (il masque le standard), et chaque trouvaille dit d'ou elle vient ;
  * decision -- le perimetre est exactement les lignes de l'implicite : un autre dossier
    `specifs/` que l'implicite cite (add-on partage) en fait partie ;
  * #659 -- une panne partielle du graphe elargit la recherche aux mots metier, comme une
    panne totale ;
  * le graphe courant -- un programme nomme avec son extension, un module en minuscules.

Lancer :
    py searching-erp-sources/tests/test_perimetre_workspace.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
VERIFY = os.path.abspath(os.path.join(HERE, "..", "scripts", "verify_x13.py"))


def ecrire(path, contenu):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(contenu.replace("\r\n", "\n").replace("\n", "\r\n").encode("iso-8859-1"))


ERREURS = {}  # stderr du dernier lancement


def lance(tmp, keywords, std_roots, spec_roots=(), programmes=(), fonctions=(), max_files=500,
          max_matches=50, statut="ok", metier=(), domaine="Achat-Vente", portee="all"):
    req = {"type": "ticket", "domaine_pressenti": "GT_",
           "keywords_techniques": list(keywords), "keywords_metier": list(metier)}
    cand = {"neo4j_status": statut, "functions": [{"name": f} for f in fonctions],
            "programs": [{"name": p, "domain": domaine} for p in programmes]}
    p_req, p_can = os.path.join(tmp, "request.json"), os.path.join(tmp, "candidates.json")
    with open(p_req, "w", encoding="utf-8") as fh:
        json.dump(req, fh)
    with open(p_can, "w", encoding="utf-8") as fh:
        json.dump(cand, fh)
    cmd = [sys.executable, VERIFY, "--candidates", p_can, "--request", p_req,
           "--domain-scope", portee, "--timeout", "40", "--max-files", str(max_files),
           "--max-matches", str(max_matches)]
    for r in std_roots:
        cmd += ["--erp-root", r]
    for r in spec_roots:
        cmd += ["--spec-root", r]
    p = subprocess.run(cmd, capture_output=True)
    ERREURS["dernier"] = p.stderr.decode("utf-8", "replace")
    out = p.stdout.decode("utf-8", "replace")
    i = out.find("{")
    return (json.loads(out[i:]) if i >= 0 else {}), p.returncode


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="serp_perim_")
    fails = []

    def check(label, cond, detail=""):
        print(("OK   " if cond else "FAIL ") + label + ("" if cond else "  -> " + detail))
        if not cond:
            fails.append(label)

    try:
        specifs = os.path.join(tmp, "specifs")
        ws = os.path.join(specifs, "clienta", "sources")
        addon = os.path.join(specifs, "addonpartage", "sources")
        autre = os.path.join(specifs, "clientb", "sources")
        std = os.path.join(tmp, "standard")
        # La surcharge du workspace, l'homonyme d'un autre client, le programme standard.
        ecrire(os.path.join(ws, "zzez550_sqlu.dhsf"), "; surcharge\n  ZzZoomFiltre = 1\n")
        ecrire(os.path.join(autre, "zzuz550_sql.dhsp"), "Procedure P\nBeginP\n  ZzZoomFiltre = 2\nEndP\n")
        ecrire(os.path.join(std, "zzez550_sql.dhsf"), "; standard\n  ZzZoomFiltre = 0\n")
        ecrire(os.path.join(addon, "zzao_calc.dhsp"), "Procedure Q\nBeginP\n  ZzZoomFiltre = 3\nEndP\n")
        # Un programme present dans le specifique ET dans le standard.
        ecrire(os.path.join(ws, "zzpm000.dhsp"), "Procedure S\nBeginP\n  ZzSpe = 1\nEndP\n")
        ecrire(os.path.join(std, "zzpm000.dhsp"), "Procedure S\nBeginP\n  ZzStd = 1\nEndP\n")

        js, rc = lance(tmp, ["ZzZoomFiltre"], [std], [ws])
        fichiers = {os.path.basename(f["file_path"]): f.get("origine") for f in js.get("new_findings", [])}
        check("#732 : le specifique ET le standard du workspace sont lus",
              rc == 0 and fichiers.get("zzez550_sqlu.dhsf") == "specifique"
              and fichiers.get("zzez550_sql.dhsf") == "standard", "rc=%s fichiers=%s" % (rc, fichiers))
        check("#732 : l'homonyme d'un autre projet n'est pas lu",
              "zzuz550_sql.dhsp" not in fichiers, "fichiers=%s" % fichiers)
        check("decision : chaque trouvaille dit d'ou elle vient",
              fichiers and all(o in ("specifique", "standard") for o in fichiers.values()), "%s" % fichiers)
        rac = js.get("scope", {}).get("racines") or []
        check("decision : le specifique passe avant le standard (ordre de l'implicite)",
              [r.get("origine") for r in rac] == ["specifique", "standard"], "racines=%s" % rac)
        check("compatibilite : une seule racine standard reste une chaine dans scope.erp_root",
              js.get("scope", {}).get("erp_root") == std, "erp_root=%r" % js.get("scope", {}).get("erp_root"))

        # #899 : une trouvaille qui n'existe que dans le specifique.
        ecrire(os.path.join(ws, "zzcalc_spe.dhsp"), "Procedure T\nBeginP\n  ZzSeulSpe = 1\nEndP\n")
        js, rc = lance(tmp, ["ZzSeulSpe"], [std], [ws])
        nf = js.get("new_findings", [])
        check("#899 : une demande sur du specifique trouve le specifique, etiquete",
              rc == 0 and len(nf) == 1 and nf[0].get("origine") == "specifique", "rc=%s nf=%s" % (rc, nf))

        # Decision : la surcharge masque le standard -- premier trouve dans l'ordre de l'implicite.
        js, rc = lance(tmp, [], [std], [ws], programmes=["zzpm000"])
        conf = js.get("confirmed", [])
        check("decision : un programme du specifique masque celui du standard",
              len(conf) == 1 and conf[0].get("origine") == "specifique"
              and os.path.dirname(conf[0]["file_path"]) == ws, "confirmed=%s" % conf)

        # Decision : le perimetre est exactement l'implicite -- un add-on qu'il cite en fait partie.
        js, rc = lance(tmp, ["ZzZoomFiltre"], [std], [ws, addon])
        fichiers = {os.path.basename(f["file_path"]): f.get("origine") for f in js.get("new_findings", [])}
        check("decision : un add-on partage cite par l'implicite est lu, comme specifique",
              fichiers.get("zzao_calc.dhsp") == "specifique" and "zzuz550_sql.dhsp" not in fichiers,
              "fichiers=%s" % fichiers)

        # Une racine absente est refusee, specifique compris -- et le message la nomme (le seul
        # code 2 ne prouve rien : argparse rend aussi 2 sur une option inconnue).
        absente = os.path.join(tmp, "absent")
        js, rc = lance(tmp, ["ZzZoomFiltre"], [std], [absente])
        check("une racine specifique absente est refusee (code 2), et nommee",
              rc == 2 and "ERP root introuvable" in ERREURS["dernier"] and absente in ERREURS["dernier"],
              "rc=%s stderr=%r" % (rc, ERREURS["dernier"][-300:]))

        # Budget par origine : un specifique plus gros que --max-files n'aveugle plus le standard.
        gros = os.path.join(tmp, "gros", "sources")
        for i in range(25):
            ecrire(os.path.join(gros, "zzneutre%02d.dhsp" % i), "Procedure N\nBeginP\n  X = 1\nEndP\n")
        ecrire(os.path.join(std, "zzseulstd.dhsp"), "Procedure U\nBeginP\n  ZzSeulStd = 1\nEndP\n")
        js, rc = lance(tmp, ["ZzSeulStd"], [std], [gros], max_files=20)
        nf = [os.path.basename(f["file_path"]) for f in js.get("new_findings", [])]
        check("budget : un specifique de 25 fichiers n'empeche pas de chercher dans le standard",
              rc == 0 and "zzseulstd.dhsp" in nf, "rc=%s nf=%s" % (rc, nf))
        check("budget : la troncature du specifique est dite dans scope",
              js.get("scope", {}).get("budget_fichiers_atteint") == ["specifique"],
              "scope=%r" % js.get("scope", {}).get("budget_fichiers_atteint"))

        # Meme regle pour le plafond de trouvailles : celles du specifique, rangees en premier,
        # n'evincent pas celles du standard.
        for i in range(3):
            ecrire(os.path.join(gros, "zzplaf%d.dhsp" % i), "Procedure P\nBeginP\n  ZzPlafond = 1\nEndP\n")
        ecrire(os.path.join(std, "zzplafstd.dhsp"), "Procedure P\nBeginP\n  ZzPlafond = 0\nEndP\n")
        js, rc = lance(tmp, ["ZzPlafond"], [std], [gros], max_matches=2)
        nf = [f.get("origine") for f in js.get("new_findings", [])]
        check("plafond : --max-matches vaut par origine, le standard garde ses trouvailles",
              rc == 0 and "standard" in nf, "rc=%s origines=%s" % (rc, nf))
        check("plafond : l'origine ou --max-matches a ecarte des trouvailles est dite dans scope",
              js.get("scope", {}).get("plafond_trouvailles_atteint") == ["specifique"],
              "scope=%r" % js.get("scope", {}).get("plafond_trouvailles_atteint"))
        # Le plafond se cumule sur les mots-cles : trois mots, une trouvaille chacun, plafond 2.
        trois = os.path.join(tmp, "trois", "sources")
        for i, mot in enumerate(("ZzKa", "ZzKb", "ZzKc")):
            ecrire(os.path.join(trois, "zzk%d.dhsp" % i), "Procedure K\nBeginP\n  %s = 1\nEndP\n" % mot)
        js, rc = lance(tmp, ["ZzKa", "ZzKb", "ZzKc"], [std], [trois], max_matches=2)
        check("plafond : atteint en cumulant les mots-cles, il est dit aussi",
              rc == 0 and js.get("scope", {}).get("plafond_trouvailles_atteint") == ["specifique"],
              "rc=%s scope=%r nf=%s" % (rc, js.get("scope", {}).get("plafond_trouvailles_atteint"),
                                        [os.path.basename(f["file_path"]) for f in js.get("new_findings", [])]))

        # Decision (un tout) : la copie standard d'un fichier que le specifique porte sous le
        # meme nom ne s'execute pas chez le client -- elle est marquee.
        ecrire(os.path.join(ws, "zzmasq.dhsp"), "Procedure M\nBeginP\n  ZzMasque = 1\nEndP\n")
        ecrire(os.path.join(std, "zzmasq.dhsp"), "Procedure M\nBeginP\n  ZzMasque = 0\nEndP\n")
        js, rc = lance(tmp, ["ZzMasque"], [std], [ws])
        par_origine = {f.get("origine"): f.get("masque_par") for f in js.get("new_findings", [])}
        check("decision : la copie standard masquee par le specifique est marquee",
              par_origine.get("standard") == os.path.join(ws, "zzmasq.dhsp")
              and "specifique" in par_origine and par_origine["specifique"] is None,
              "%r" % par_origine)

        # Decision : chaque trouvaille dit d'ou elle vient -- appelants compris.
        ecrire(os.path.join(ws, "zzappel.dhsp"), "Procedure A\nBeginP\n  ZzCalcRem(1)\nEndP\n")
        js, rc = lance(tmp, [], [std], [ws], fonctions=["ZzCalcRem"])
        app = js.get("impact", {}).get("callers", [])
        check("decision : un appelant du specifique dit son origine",
              app and all(c.get("origine") == "specifique" for c in app), "callers=%s" % app)

        # Une racine du specifique placee sous celle du standard reste du specifique.
        imbrique = os.path.join(std, "zzspe")
        ecrire(os.path.join(imbrique, "zzimb.dhsp"), "Procedure I\nBeginP\n  ZzImbrique = 1\nEndP\n")
        js, rc = lance(tmp, ["ZzImbrique"], [std], [imbrique])
        orig = {f.get("origine") for f in js.get("new_findings", [])}
        check("decision : la racine la plus precise decide de l'origine (specifique sous le standard)",
              orig == {"specifique"}, "origines=%s" % orig)

        # #659 : une panne PARTIELLE du graphe elargit la recherche aux mots metier, comme une
        # panne totale -- les requetes en echec ont laisse un trou. Temoin : `ok` ne l'elargit pas.
        ecrire(os.path.join(ws, "zzmetier.dhsp"), "Procedure W\nBeginP\n  zzmotmetier = 1\nEndP\n")
        trouve = {}
        for statut in ("ok", "partial", "unavailable"):
            js, rc = lance(tmp, [], [std], [ws], statut=statut, metier=["zzmotmetier"])
            trouve[statut] = any(os.path.basename(f["file_path"]) == "zzmetier.dhsp"
                                 for f in js.get("new_findings", []))
        check("#659 : partial elargit aux mots metier comme unavailable, ok non",
              trouve == {"ok": False, "partial": True, "unavailable": True}, "%r" % trouve)

        # Le graphe courant nomme un programme par son fichier (`gtpm000.dhsp`) et son module en
        # minuscules (`relation-tiers`). Avant : le nom etait cherche en `zzpm000.dhsp.dhsp`
        # (faux DISPARU), et le cadrage `auto` ignorait le module.
        js, rc = lance(tmp, [], [std], [ws], programmes=["zzpm000.dhsp"])
        conf = [os.path.basename(c["file_path"]) for c in js.get("confirmed", [])]
        check("graphe courant : un programme nomme avec son extension est trouve",
              rc == 0 and conf == ["zzpm000.dhsp"], "rc=%s confirmed=%s" % (rc, conf))
        pack = os.path.join(tmp, "pack")
        ecrire(os.path.join(pack, "Achat-Vente", "source", "Dav", "zzav.dhsp"), "Procedure V\nBeginP\nEndP\n")
        ecrire(os.path.join(pack, "Relation-Tiers", "source", "zzrt.dhsp"), "Procedure R\nBeginP\nEndP\n")
        js, rc = lance(tmp, [], [pack], programmes=["zzrt"], domaine="relation-tiers", portee="auto")
        conf = [os.path.basename(c["file_path"]) for c in js.get("confirmed", [])]
        check("graphe courant : le cadrage auto suit un module nomme en minuscules (relation-tiers)",
              rc == 0 and conf == ["zzrt.dhsp"], "rc=%s confirmed=%s" % (rc, conf))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n%d echec(s)" % len(fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
