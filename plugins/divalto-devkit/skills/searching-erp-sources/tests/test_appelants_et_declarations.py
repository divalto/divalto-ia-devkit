#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Les appelants et les declarations que `verify_x13.py` rend : ce qu'il cherche, sous quelle forme.

Hors poste : chaque cas fabrique des sources `zz*` en ISO-8859-1 + CRLF dans un dossier temporaire,
supprime a la fin ; le script est lance par son CLI.

Ce que la suite refuse de laisser revenir :
  * #634 -- une cle de reservation deplacee : les appels a migrer s'ecrivaient aussi sans parentheses
    (procedure) et par le nom (`Xmt_Call`, `GetAdressProcedure`) ; le script ne voyait que `nom(` ;
  * #750 -- une fonction de comparaison de liste n'a pas d'appelant ecrit : elle est atteinte par son nom
    (`GetAdressFunction`), et la ligne de sa declaration etait rendue comme un appelant ;
  * #901 -- le mecanisme demande existait dans 8 programmes (`Complement_Impression`, 5 signatures) : la
    recherche en mot entier de `impression` ne les trouvait pas ;
  * #328 (garde) -- le mot entier reste la regle de `new_findings` ; un terme court n'ouvre pas de
    recherche dans les declarations ;
  * un appel ecrit en commentaire n'est pas un appelant, une affectation (`=`, `:=`) non plus ;
  * la borne des declarations : 4 caracteres en ouvrent une recherche, 3 non ;
  * le schema de sortie du `SKILL.md` porte les cles que le script emet ;
  * la page `reference/x13-impact-patterns.md` dit ce que le script cherche, et rien de plus.

Lancer :
    py searching-erp-sources/tests/test_appelants_et_declarations.py
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
SKILLS = os.path.dirname(SKILL)
VERIFY = os.path.join(SKILL, "scripts", "verify_x13.py")
X13 = os.path.join(SKILL, "reference", "x13-impact-patterns.md")
SKILL_MD = os.path.join(SKILL, "SKILL.md")
STRATEGIES = os.path.join(SKILL, "reference", "search-strategies.md")
WORKFLOW_ADR = os.path.join(SKILLS, "analyzing-diva-request", "reference", "workflow.md")


def ecrire(path, contenu):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(contenu.replace("\r\n", "\n").replace("\n", "\r\n").encode("iso-8859-1"))


def lance(tmp, std, keywords=(), fonctions=()):
    req = {"type": "feature", "domaine_pressenti": "GT_", "keywords_techniques": list(keywords),
           "keywords_metier": []}
    cand = {"neo4j_status": "ok", "functions": [{"name": f} for f in fonctions], "programs": []}
    p_req, p_can = os.path.join(tmp, "request.json"), os.path.join(tmp, "candidates.json")
    with open(p_req, "w", encoding="utf-8") as fh:
        json.dump(req, fh)
    with open(p_can, "w", encoding="utf-8") as fh:
        json.dump(cand, fh)
    p = subprocess.run([sys.executable, "-B", VERIFY, "--candidates", p_can, "--request", p_req,
                        "--erp-root", std, "--domain-scope", "all", "--timeout", "40", "--max-files", "500"],
                       capture_output=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    out = p.stdout.decode("utf-8", "replace")
    i = out.find("{")
    return (json.loads(out[i:]) if i >= 0 else {}), p.returncode, p.stderr.decode("utf-8", "replace")


def lire(chemin):
    return io.open(chemin, encoding="utf-8").read() if os.path.isfile(chemin) else ""


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="serp_appel_")
    fails = []

    def check(label, cond, detail=""):
        print(("OK   " if cond else "FAIL ") + label + ("" if cond else "  -> " + str(detail)[:600]))
        if not cond:
            fails.append(label)

    try:
        std = os.path.join(tmp, "standard")
        # #634 -- la fonction de reservation, et ses quatre facons d'etre appelee.
        ecrire(os.path.join(std, "zztmres.dhsp"),
               "Public Procedure Zz_Reserver(a, b)\nBeginP\n  x = a\nEndP\n")
        ecrire(os.path.join(std, "zzpm001.dhsp"),
               "Procedure P1\nBeginP\n  Zz_Reserver(MZ.Dos, Cle)\nEndP\n")
        ecrire(os.path.join(std, "zzpm002.dhsp"),
               "Procedure P2\nBeginP\n  Zz_Reserver MZ.Dos, Cle\nEndP\n")
        ecrire(os.path.join(std, "zzpm003.dhsp"),
               "Procedure P3\nBeginP\n  ret = Xmt_Call(\"Zz_Reserver\")\nEndP\n")
        ecrire(os.path.join(std, "zzpm004.dhsp"),
               "Procedure P4\nBeginP\n  GetAdressProcedure(\" \", \"Zz_Reserver\", adr)\n  ProcedureCall(adr, MZ.Dos, Cle)\nEndP\n")
        # un appel en commentaire, sur une ligne seule et en fin de ligne
        ecrire(os.path.join(std, "zzpm005.dhsp"),
               "Procedure P5\nBeginP\n  ; Zz_Reserver(MZ.Dos, Cle)\n  x = 1   ; Zz_Reserver MZ.Dos, Cle\nEndP\n")
        # une affectation a une donnee du meme nom n'est pas un appel (`=` et `:=`)
        ecrire(os.path.join(std, "zzpm006.dhsp"),
               "Procedure P6\nBeginP\n  Zz_Reserver = 1\n  Zz_Reserver := 2\nEndP\n")
        js, rc, err = lance(tmp, std, fonctions=["Zz_Reserver"])
        appels = [c for c in (js.get("impact") or {}).get("callers", []) if c.get("callee") == "Zz_Reserver"]
        formes = {os.path.basename(c["file_path"]): c.get("forme") for c in appels}
        check("#634 : les quatre appels sont rendus, chacun avec sa forme",
              rc == 0 and formes == {"zzpm001.dhsp": "appel", "zzpm002.dhsp": "appel sans parentheses",
                                     "zzpm003.dhsp": "appel par le nom", "zzpm004.dhsp": "appel par le nom"},
              "rc=%s formes=%s err=%s" % (rc, formes, err[-300:]))
        check("#634 : le status reste CONFIRME (le rapport le reprend tel quel)",
              appels and all(c.get("status") == "CONFIRME" for c in appels), appels)
        check("#634 : la declaration de la procedure n'est pas un appelant",
              "zztmres.dhsp" not in formes, formes)
        check("un appel ecrit en commentaire (ligne ou fin de ligne apres ;) n'est pas un appelant",
              "zzpm005.dhsp" not in formes, formes)
        check("une affectation `Zz_Reserver = 1` ou `Zz_Reserver := 2` n'est pas un appelant",
              "zzpm006.dhsp" not in formes, formes)
        js_appelants = js

        # #750 -- une fonction de comparaison : declaree, puis atteinte par son nom.
        ecrire(os.path.join(std, "zztmliste.dhsp"),
               "Public Function Long Zz_Compare(&i, &j)\nBeginF\n  FReturn(0)\nEndF\n;*\n"
               "Procedure Zz_Charger\nBeginP\n  Liste = ListCreate\n"
               "  GetAdressFunction(\" \", \"Zz_Compare\", p)\n  ListMode(Liste, 1, p)\nEndP\n")
        js, rc, err = lance(tmp, std, fonctions=["Zz_Compare"])
        appels = [(os.path.basename(c["file_path"]), c["line"], c.get("forme"))
                  for c in (js.get("impact") or {}).get("callers", []) if c.get("callee") == "Zz_Compare"]
        check("#750 : la fonction de comparaison a un seul site, par son nom ; sa declaration n'en est pas un",
              rc == 0 and appels == [("zztmliste.dhsp", 9, "appel par le nom")], "rc=%s appels=%s" % (rc, appels))

        # #901 -- 8 programmes declarent Complement_Impression, sous 5 signatures.
        sp = os.path.join(tmp, "specifique")
        signatures = ["Public Procedure Complement_Impression(Colis)",
                      "Public Procedure Complement_Impression(Colis, NbEtiq)",
                      "Procedure Complement_Impression(&Transp)",
                      "public procedure complement_impression",
                      "Public Function Int Complement_Impression(Colis, Mode)"]
        for k in range(8):
            ecrire(os.path.join(sp, "zzpmtrsp%02d.dhsp" % k),
                   "%s\n; etiquette supplementaire apres chaque etiquette transport\nBeginP\n  x = %d\nEndP\n"
                   % (signatures[k % 5], k))
        js, rc, err = lance(tmp, sp, keywords=["impression"])
        decl = [d for d in js.get("declarations", []) if d.get("terme") == "impression"]
        check("#901 : les 8 declarations qui contiennent le terme sont rendues dans `declarations`",
              rc == 0 and sorted(os.path.basename(d["file_path"]) for d in decl)
              == ["zzpmtrsp%02d.dhsp" % k for k in range(8)] and all(d.get("line") == 1 for d in decl),
              "rc=%s decl=%s err=%s" % (rc, decl, err[-300:]))
        check("#901 : chaque declaration dit son texte et son origine",
              decl and all(d.get("text", "").lower().startswith(("public ", "procedure")) and d.get("origine")
                           for d in decl), decl[:2])
        nf = [f for f in js.get("new_findings", []) if f.get("pattern") == "impression"]
        check("#328 (garde) : la recherche en mot entier ne change pas -- `impression` seul n'est dans aucune ligne",
              nf == [], nf)
        js_declarations = js

        # La borne des declarations : 4 caracteres en ouvrent une recherche, 3 non.
        js, rc, err = lance(tmp, sp, keywords=["impr"])
        decl4 = [d for d in js.get("declarations", []) if d.get("terme") == "impr"]
        check("un terme de 4 caracteres (`impr`) ouvre la recherche dans les declarations : les 8 sont rendues",
              rc == 0 and len(decl4) == 8, "rc=%s decl=%s" % (rc, decl4))
        js, rc, err = lance(tmp, sp, keywords=["imp"])
        check("un terme de 3 caracteres (`imp`) n'ouvre aucune recherche dans les declarations",
              rc == 0 and js.get("declarations") == [], "rc=%s decl=%s" % (rc, js.get("declarations")))

        # Le schema de sortie du SKILL.md, confronte aux cles que le script emet reellement.
        schema = re.search(r'(?s)```json\n(\{\n  "scope".*?\n\})\n```', lire(SKILL_MD))
        schema = schema.group(1) if schema else ""
        racine_doc = set(re.findall(r'(?m)^  "(\w+)":', schema))

        def bloc(cle):
            m = re.search(r'(?s)"%s": \[(.*?)\n\s*\]' % cle, schema)
            return m.group(1) if m else ""
        decl_doc = set(re.findall(r'"(\w+)":', bloc("declarations")))
        appel_doc = set(re.findall(r'"(\w+)":', bloc("callers")))
        appel_emis = set().union(*[set(c) for c in (js_appelants.get("impact") or {}).get("callers", [])])
        decl_emis = set().union(*[set(d) for d in js_declarations.get("declarations", [])])
        check("SKILL.md : les cles racine du schema sont celles que le script emet",
              racine_doc and racine_doc == set(js_declarations), "doc=%s emis=%s" % (sorted(racine_doc),
                                                                               sorted(js_declarations)))
        check("SKILL.md : une entree de `declarations` du schema porte exactement les cles emises",
              decl_doc and decl_doc == decl_emis, "doc=%s emis=%s" % (sorted(decl_doc), sorted(decl_emis)))
        # `masque_par` n'est emise que pour une copie standard masquee par le specifique (decrite sous le schema).
        check("SKILL.md : un appelant du schema porte `forme` et `status`, et exactement les cles emises",
              {"forme", "status"} <= appel_doc and appel_doc == appel_emis - {"masque_par"},
              "doc=%s emis=%s" % (sorted(appel_doc), sorted(appel_emis)))

        # #328 -- un terme de moins de 4 caracteres n'ouvre pas de recherche dans les declarations.
        ecrire(os.path.join(sp, "zzpmab.dhsp"), "Public Procedure Calcul_AB(x)\nBeginP\n  y = x\nEndP\n")
        js, rc, err = lance(tmp, sp, keywords=["AB"])
        check("#328 (garde) : un terme de moins de 4 caracteres n'a aucune entree dans `declarations`",
              rc == 0 and js.get("declarations") == [], "rc=%s decl=%s" % (rc, js.get("declarations")))

        # La page dit ce que le script cherche.
        x13 = " ".join(lire(X13).split())
        check("la page ne dit plus que le script remonte `Module`, `HFileVersion` et `OverWrittenBy`",
              "remonte les 3" not in x13 and "`Module`, `HFileVersion` et `OverWrittenBy` ne sont pas cherches par "
              "le script" in x13, x13[-600:])
        # Les valeurs de `forme` que le script EMET, lues dans son code : une valeur emise que la page ne
        # dit pas serait expliquee nulle part.
        code = lire(VERIFY)
        emises = re.findall(r'\("([a-z][a-z ]*)", rf\'', code)
        repli = re.search(r'for f, p in par_forme if p\.search\(m\["text"\]\)\), "([^"]+)"\)', code)
        emises += [repli.group(1)] if repli else []
        check("la page nomme chaque valeur de `forme` que le script emet",
              len(emises) == 4 and all(("`%s`" % f) in x13 for f in emises)
              and "un site a lire, pas la preuve que la fonction s'execute" in x13.replace("**", ""),
              "emises : %s" % emises)
        strat = " ".join(lire(STRATEGIES).split())
        renvoi = ("skill `analyzing-diva-request`, page `reference/workflow.md`, « Recenser avant de modifier »")
        check("le renvoi de search-strategies.md vers « Recenser avant de modifier » existe et se resout",
              renvoi in strat and ("### Recenser avant de modifier" in lire(WORKFLOW_ADR)
                                   if os.path.isfile(WORKFLOW_ADR) else True), strat[-300:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("")
    if fails:
        print("BILAN : %d cas en ECHEC" % len(fails))
        return 1
    print("BILAN : tous les cas OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
