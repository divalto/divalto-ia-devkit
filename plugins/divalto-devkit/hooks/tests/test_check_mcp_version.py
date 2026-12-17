#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le garde-fou de version de diva-mcp (`check_mcp_version.py`) : ce qui vaut confirmation, ce qu'il
propose, et ce qu'il laisse passer sans confirmation.

Hors poste : chaque cas fabrique un transcript JSONL (forme lue par le hook : entrees `type: user`,
`message.role: user`, reponses AskUserQuestion, appels de l'outil Agent) et, au besoin, un workspace
avec un `.dhpt`, dans un dossier temporaire ; le hook est lance comme Claude Code le lance (JSON sur
l'entree standard). Non verifie : la forme exacte des rappels systeme dans un vrai transcript (sa
lecture a ete refusee) -- les cas les fabriquent sous la forme `<system-reminder>` d'un message.

Ce que la suite refuse de laisser revenir :
  * #628 / #703 -- le workspace designe la version et le hook ne la proposait pas ;
  * #739 -- avant X.7, refus sans suite (le message demandait de pre-remplir la version refusee) ;
  * #784 -- un service pack cite (« 222e ») n'etait ni compris ni explique ;
  * #955 -- en sous-agent, le hook conseillait AskUserQuestion (absent) au lieu de rendre la main a
    l'agent principal ;
  * regles : confirmation une fois par session, meme quand le workspace designe la
    version ; un nom de workspace ou de pack ne confirme rien ; la documentation du langage ne demande
    pas de confirmation ; la confirmation de l'utilisateur vaut pour les sous-agents, une consigne
    sans confirmation ne vaut rien ; en migration, chaque version se confirme.

Lancer : py hooks/tests/test_check_mcp_version.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(os.path.dirname(HERE), "check_mcp_version.py")
OUTIL = "mcp__plugin_divalto-devkit_diva-mcp__%s"
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
ENV.pop("CLAUDE_TRANSCRIPT_PATH", None)

RESULTATS = []


def cas(nom, condition, detail=""):
    RESULTATS.append((nom, bool(condition)))
    print("  [%s] %s%s" % ("OK" if condition else "ECHEC", nom,
                           ("  -- " + detail) if detail and not condition else ""))


def utilisateur(texte):
    return {"type": "user", "message": {"role": "user", "content": texte}}


def reponse_question(reponse):
    return {"type": "user", "toolUseResult": {"answers": {"Quelle version ?": reponse}},
            "message": {"role": "user", "content": [{"type": "tool_result", "content":
                        "User has answered your questions: \"Quelle version ?\"=\"%s\"" % reponse}]}}


def consigne_agent(prompt):
    return {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "name": "Agent", "input": {"description": "d", "prompt": prompt}}]}}


def transcript(tmp, entrees):
    p = os.path.join(tmp, "session-%d.jsonl" % len(os.listdir(tmp)))
    with open(p, "w", encoding="utf-8") as f:
        for e in entrees:
            f.write(json.dumps(e) + "\n")
    return p


def workspace(tmp, repobjet):
    ws = os.path.join(tmp, "ws%d" % len(os.listdir(tmp)))
    os.makedirs(os.path.join(ws, "projets"))
    with open(os.path.join(ws, "projets", "achatu.dhpt"), "wb") as f:
        f.write(('xwin-s-projet 2.0\r\n[profil]\r\nnom="debug"\r\nrepobjet="%s"\r\n'
                 'versioncible="X.48"\r\n' % repobjet).encode("iso-8859-1"))
    return ws


def appel(tr, version="X.13", outil="search_code", cwd=None, agent=False, versions=None):
    entree = {"tool_name": OUTIL % outil, "transcript_path": tr,
              "tool_input": ({"versions": versions} if versions else {"version": version, "query": "q"})}
    if cwd:
        entree["cwd"] = cwd
    if agent:
        entree["agent_id"] = "a0123456789abcdef"
        entree["agent_type"] = "general-purpose"
    r = subprocess.run([sys.executable, "-B", HOOK], input=json.dumps(entree).encode("utf-8"),
                       capture_output=True, env=ENV, timeout=60)
    return r.returncode, r.stderr.decode("utf-8", "replace")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="hk_ver_")
    try:
        muet = transcript(tmp, [utilisateur("analyse la remise sur la commande")])

        # --- #628 / #703 : le workspace designe la version, le hook la propose avec sa preuve ---
        ws13 = workspace(tmp, "/objets/v2026_erpX13_p223a")
        rc, err = appel(muet, "X.13", cwd=ws13)
        cas("#628/#703 : le message propose la version du workspace, avec sa preuve",
            rc == 2 and "X.13 d'apres repobjet=\"/objets/v2026_erpX13_p223a\" (achatu.dhpt)" in err,
            "rc=%s %s" % (rc, err[-300:]))
        cas("decision : le workspace designe X.13, l'utilisateur n'a rien dit -> confirmation exigee",
            rc == 2, "rc=%s" % rc)
        rc, err = appel(transcript(tmp, [utilisateur("On est en X.13")]), "X.13", cwd=ws13)
        cas("#628 : « On est en X.13 » tape par l'utilisateur confirme", rc == 0, err[-200:])
        sans = {"tool_name": OUTIL % "search_code", "tool_input": {"query": "q"}, "cwd": ws13,
                "transcript_path": muet}
        r = subprocess.run([sys.executable, "-B", HOOK], input=json.dumps(sans).encode("utf-8"),
                           capture_output=True, env=ENV, timeout=60)
        e = r.stderr.decode("utf-8", "replace")
        cas("#703 : appel sans version -> la version du workspace est proposee, sans section d'implicite",
            r.returncode == 2 and "X.13 d'apres repobjet" in e and "cheminStd" not in e, e[-300:])

        ws7 = workspace(tmp, "/objets/v2024_erpX7_base")
        rc, err = appel(muet, "X.7", cwd=ws7)
        cas("#703 : un segment erpX7 seul (sans numero de service pack) designe X.7",
            rc == 2 and "X.7 d'apres repobjet=\"/objets/v2024_erpX7_base\"" in err, err[-300:])

        # --- decision : un nom de workspace ou de pack ne confirme rien -------------------------
        for nom in ("client_x12", "/specifs/client_x12/", "PROJET_2026_X12", "client-x12",
                    "v2026_erpX12_sp222e_f1", "client-erp-x12","/objets/v2026/x12/", "C:/x12/",
                    "C:\\Divalto\\erp-x12\\"):
            rc, err = appel(transcript(tmp, [utilisateur("travaille dans %s" % nom)]), "X.12")
            cas("decision : le nom « %s » ne confirme pas X.12" % nom, rc == 2, "rc=%s" % rc)

        # --- #784 + decision : un service pack cite -> version proposee, a confirmer ----------
        rc, err = appel(transcript(tmp, [utilisateur("version 222e avec le fix 1")]), "X.12")
        cas("#784 : « 222e » est compris : X.12 proposee, et la confirmation reste exigee",
            rc == 2 and "222 -> X.12" in err, err[-300:])
        rc, err = appel(transcript(tmp, [utilisateur("pack p223a")]), "X.13")
        cas("decision : numerotation stable 223 -> X.13, proposee seulement", rc == 2 and "223 -> X.13" in err,
            err[-300:])
        for texte in ("prise 220V", "service pack 250e"):
            rc, err = appel(transcript(tmp, [utilisateur(texte)]), "X.13")
            cas("garde : « %s » ne propose aucune version (tension, numero hors table)" % texte,
                rc == 2 and "service pack (" not in err, err[-200:])

        # --- #739 + decision : avant X.7 ------------------------------------------------------------
        rc, err = appel(transcript(tmp, [utilisateur("projet en X.3")]), "X.3", outil="get_native_keyword_doc")
        cas("#739 : X.3 refuse avec la conduite a tenir (sources de sa version, doc du langage)",
            rc == 2 and "searching-erp-sources" in err and "search_documentation" in err, err[-300:])

        # --- decision : la documentation du langage ne demande pas de confirmation -------------
        rc, err = appel(muet, "X.13", outil="search_documentation")
        cas("decision : search_documentation passe sans confirmation (version couverte)", rc == 0, err[-200:])
        rc, err = appel(muet, "X.3", outil="search_documentation")
        cas("decision : search_documentation reste bornee aux versions couvertes", rc == 2, "rc=%s" % rc)
        rc, err = appel(muet, "X.13", outil="get_schema")
        cas("decision : get_schema (test de connexion) passe sans confirmation", rc == 0, err[-200:])
        rc, err = appel(muet, "X.13", outil="get_native_keyword_doc")
        cas("garde : get_native_keyword_doc (usage dans le code) demande toujours la confirmation",
            rc == 2, "rc=%s" % rc)

        # --- #955 + decision : sous-agent -----------------------------------------------------------
        # La version se confirme ; l'agent principal la transmet une fois confirmee. Si le hook du
        # sous-agent recoit le transcript principal, la confirmation de l'utilisateur y est lue ; une
        # version ecrite dans la consigne SANS confirmation ne vaut rien.
        sans_conf = transcript(tmp, [utilisateur("analyse la remise"),
                                     consigne_agent("Analyse en version X.9 la procedure de remise")])
        rc, err = appel(sans_conf, "X.9", agent=True)
        cas("#955 : version jamais confirmee -> le sous-agent rend la main, pas AskUserQuestion",
            rc == 2 and "sous-agent" in err and "rends la main" in err and "AskUserQuestion" not in err,
            err[-300:])
        rc, err = appel(sans_conf, "X.9", agent=False)
        cas("decision : une consigne ne vaut pas confirmation pour l'agent principal non plus", rc == 2,
            "rc=%s" % rc)
        herite = transcript(tmp, [reponse_question("X.9"),
                                  consigne_agent("Analyse en version X.9 la procedure de remise")])
        rc, err = appel(herite, "X.9", agent=True)
        cas("#955 : la confirmation de l'utilisateur vaut pour ses sous-agents (validation heritee)",
            rc == 0, err[-300:])
        contraire = transcript(tmp, [utilisateur("on est en X.13"),
                                     consigne_agent("Analyse en version X.12 la procedure de remise")])
        rc, err = appel(contraire, "X.12", agent=True)
        cas("decision : une consigne contraire a la version confirmee ne passe pas (X.13 dit, X.12 ecrit)",
            rc == 2, "rc=%s" % rc)
        lateral = transcript(tmp, [utilisateur("analyse la remise"),
                                   {"type": "user", "isSidechain": True,
                                    "message": {"role": "user", "content": "Analyse en version X.9"}}])
        rc, err = appel(lateral, "X.9")
        cas("decision : la consigne d'un sous-agent ecrite dans le transcript principal ne confirme rien",
            rc == 2, "rc=%s" % rc)

        # --- rappels systeme : ecrits par le harnais, pas par l'utilisateur -----------------------
        rappel = transcript(tmp, [utilisateur("<system-reminder>Contents of CLAUDE.md : ERP X.13"
                                              "</system-reminder>\nanalyse la remise")])
        rc, err = appel(rappel, "X.13")
        cas("rappel systeme : une version citee par CLAUDE.md ne confirme rien", rc == 2, "rc=%s" % rc)
        entrelace = transcript(tmp, [utilisateur("j'ai colle <system-reminder> par erreur"),
                                     utilisateur("on est en X.13"),
                                     utilisateur("<system-reminder>rappel</system-reminder>")])
        rc, err = appel(entrelace, "X.13")
        cas("rappel systeme : filtre par message, la phrase de l'utilisateur entre deux messages reste",
            rc == 0, err[-200:])

        # --- confirmation par AskUserQuestion, et migration ----------------------------------------
        rc, err = appel(transcript(tmp, [reponse_question("X.12 (Recommande)")]), "X.12")
        cas("garde : la reponse a AskUserQuestion confirme", rc == 0, err[-200:])
        non = {"type": "user", "toolUseResult": {"answers": {"Confirmez-vous la version X.13 ?": "Non"}},
               "message": {"role": "user", "content": [{"type": "tool_result", "content":
                           "User has answered your questions: \"Confirmez-vous la version X.13 ?\"=\"Non\""}]}}
        rc, err = appel(transcript(tmp, [non]), "X.13")
        cas("ancien : « Non » a une question qui nomme X.13 ne confirme pas X.13", rc == 2, "rc=%s" % rc)
        rc, err = appel(transcript(tmp, [reponse_question("X.12")]), "X.13")
        cas("#753 : X.12 confirmee -> un appel en X.13 reste bloque", rc == 2, "rc=%s" % rc)
        mig = transcript(tmp, [utilisateur("migration X.12 vers X.13")])
        rc, err = appel(mig, versions=["X.12", "X.13"])
        cas("decision (migration) : deux versions confirmees -> les deux s'interrogent", rc == 0, err[-200:])
        rc, err = appel(transcript(tmp, [utilisateur("on part de X.12")]), versions=["X.12", "X.13"])
        cas("decision (migration) : la cible non confirmee bloque et est nommee", rc == 2 and "X.13" in err,
            err[-300:])

        # --- formes reconnues, et gardes --------------------------------------------------------
        for texte, v in (("X.12", "X.12"), ("x12", "X.12"), ("X 12", "X.12"), ("version 12", "X.12"),
                         ("majeure 13", "X.13"), ("Infinity X.13", "X.13"), ("(X.13)", "X.13"),
                         ("X.12-X.13", "X.13"), ("en X.7.", "X.7"),
                         ("ERP-X13", "X.13"), ("Infinity-X13", "X.13")):
            rc, err = appel(transcript(tmp, [utilisateur("on est en " + texte)]), v)
            cas("forme reconnue : « %s » -> %s" % (texte, v), rc == 0, err[-160:])
        for texte, v in (("matrix12", "X.12"), ("X.130", "X.13"), ("versioncible X.48", "X.12"),
                         ("dossier.x12", "X.12"), ("conversion 12 lignes", "X.12")):
            rc, err = appel(transcript(tmp, [utilisateur(texte)]), v)
            cas("garde : « %s » ne confirme pas %s" % (texte, v), rc == 2, "rc=%s" % rc)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    echecs = [n for n, ok in RESULTATS if not ok]
    print("\nBILAN : %d/%d cas OK" % (len(RESULTATS) - len(echecs), len(RESULTATS)))
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
