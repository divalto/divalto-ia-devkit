#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Recenser les appelants d'une routine, code des masques compris ; dire un symbole cible absent.

Hors poste : chaque cas fabrique des sources `zz*` en ISO-8859-1 + CRLF dans un dossier temporaire,
supprime a la fin ; les scripts sont lances par leur CLI.

Ce que la suite refuse de laisser revenir :
  * #863 -- une routine renommee avait 3 appelants de plus, dans le `[diva]` de masques d'impression :
    aucun point d'entree ne partait du nom de la routine, et `verify_x13.py` est borne. `find_callers.py`
    lit les modules et le code des masques ecran et imprimante, sans plafond ;
  * #863 -- une sauvegarde `x.dhsp.bak` etait rendue comme appelant `CONFIRME` par `verify_x13.py` ;
  * #863 -- le plafond des appelants de `verify_x13.py` (20) etait atteint en silence ;
  * #854 -- `verify_x13.py --symbols` rendait `CONFIRME` pour un point d'accroche absent, sans nommer
    le symbole : `symbols_absents` le nomme, et la sortie d'erreur le redit.

Lancer :
    py searching-erp-sources/tests/test_recensement_appelants.py
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
VERIFY = os.path.join(SKILL, "scripts", "verify_x13.py")
CALLERS = os.path.join(SKILL, "scripts", "find_callers.py")
SKILL_MD = os.path.join(SKILL, "SKILL.md")
STRATEGIES = os.path.join(SKILL, "reference", "search-strategies.md")
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")


def ecrire(path, contenu):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(contenu.replace("\r\n", "\n").replace("\n", "\r\n").encode("iso-8859-1"))


def lire(chemin):
    return io.open(chemin, encoding="utf-8").read() if os.path.isfile(chemin) else ""


def json_de(texte):
    i = texte.find("{")
    try:
        return json.loads(texte[i:]) if i >= 0 else {}
    except ValueError:
        return {}


def find_callers(*args):
    if not os.path.isfile(CALLERS):
        return {}, None, "find_callers.py absent"
    p = subprocess.run([sys.executable, "-B", CALLERS] + list(args), capture_output=True, env=ENV)
    return json_de(p.stdout.decode("utf-8", "replace")), p.returncode, p.stderr.decode("utf-8", "replace")


def verify(tmp, std, fonctions=(), programmes=(), symboles=None, timeout="40"):
    req = {"type": "feature", "domaine_pressenti": "GT_", "keywords_techniques": [], "keywords_metier": []}
    cand = {"neo4j_status": "ok", "functions": [{"name": f} for f in fonctions],
            "programs": [{"name": p, "domain": "unknown"} for p in programmes]}
    p_req, p_can = os.path.join(tmp, "request.json"), os.path.join(tmp, "candidates.json")
    with open(p_req, "w", encoding="utf-8") as fh:
        json.dump(req, fh)
    with open(p_can, "w", encoding="utf-8") as fh:
        json.dump(cand, fh)
    cmd = [sys.executable, "-B", VERIFY, "--candidates", p_can, "--request", p_req, "--erp-root", std,
           "--domain-scope", "all", "--timeout", timeout, "--max-files", "500"]
    if symboles:
        cmd += ["--symbols", symboles]
    p = subprocess.run(cmd, capture_output=True, env=ENV)
    return json_de(p.stdout.decode("utf-8", "replace")), p.returncode, p.stderr.decode("utf-8", "replace")


MASQUE_IMPRESSION = """;>xwin4obj     imprimante               6.0       20260101120000
[masque]
 diva_init="Zz_Init"
[enregistrements]
 "gtfdd.dhsd",,g4,g4,1000,0
[bloc]
 numero=1
 diva_avant="Zz_Bloc_Av"
 nom=Zz_Lire_Nouveau
[/bloc]
[diva]
module zzi1mod.dhop
Procedure Zz_Bloc_Av
BeginP
  Zz_Lire_Nouveau(G4.Ref)
  ; Zz_Lire_Nouveau(G4.Ref) en commentaire
EndP
[/diva]
[diva_base]
Procedure Zz_Bloc_Av
BeginP
  Zz_Lire_Nouveau(G4.Ref)
EndP
[/diva]
[bloc]
 numero=2
 nom=Zz_Lire_Nouveau(1)
"""
# Au standard X.13 (masques .dhsi et .dhsf) : 3 248 `[diva_base]` (810 + 2 438), aucun `[/diva_base]`,
# et autant de `[/diva]` (6 497) que de `[diva]` et `[diva_base]` ouvrants. La partie declarative qui
# suit ici n'est pas du code : elle ne doit pas sortir en appel du `[diva_base]`.


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="serp_recense_")
    fails = []

    def check(label, cond, detail=""):
        print(("OK   " if cond else "FAIL ") + label + ("" if cond else "  -> " + str(detail)[:600]))
        if not cond:
            fails.append(label)

    try:
        # --- find_callers : modules et code des masques ecran et imprimante --------------------------
        sp = os.path.join(tmp, "specifique")
        ecrire(os.path.join(sp, "zzi1mod.dhsp"),
               "Public Procedure Zz_Lire_Nouveau(Ref)\nBeginP\n  x = Ref\nEndP\n")
        ecrire(os.path.join(sp, "zzpm001.dhsp"), "Procedure P1\nBeginP\n  Zz_Lire_Nouveau(Cle)\nEndP\n")
        ecrire(os.path.join(sp, "zzpm002.dhsp"),
               "Procedure P2\nBeginP\n  GetAdressProcedure(\" \", \"Zz_Lire_Nouveau\", adr)\n"
               "  x = 'Zz_Lire_Nouveau ; pas un commentaire'\nEndP\n")
        ecrire(os.path.join(sp, "zzi1msk.dhsi"), MASQUE_IMPRESSION)
        ecrire(os.path.join(sp, "zzee001.dhsf"),
               "[masque]\n[page]\n[/page]\n[diva]\nProcedure Champ_Ap\nBeginP\n  Zz_Lire_Nouveau(Cle)\nEndP\n"
               "[/diva]\n")
        ecrire(os.path.join(sp, "zzpm001.dhsp.bak"), "Procedure P1\nBeginP\n  Zz_Lire_Nouveau(Cle)\nEndP\n")
        ecrire(os.path.join(sp, "_back", "zzpm009.dhsp"), "Procedure P9\nBeginP\n  Zz_Lire_Nouveau(Cle)\nEndP\n")
        js, rc, err = find_callers("--symbol", "zz_lire_nouveau", "--root", sp)

        def sites(cle):
            return sorted((os.path.basename(s["fichier"]), s["ligne"]) for s in js.get(cle, []))
        check("#863 : find_callers rend l'appel du `[diva]` d'un masque d'impression, d'un masque ecran et "
              "d'un module, casse ignoree",
              rc == 0 and sites("appels") == [("zzee001.dhsf", 7), ("zzi1msk.dhsi", 15), ("zzpm001.dhsp", 3)],
              "rc=%s appels=%s err=%s" % (rc, sites("appels"), err[-300:]))
        check("#863 : le `[diva_base]` d'une surcharge (copie du standard) est rendu a part",
              sites("diva_base") == [("zzi1msk.dhsi", 22)], sites("diva_base"))
        check("la ligne qui declare la routine est une declaration, pas un appel",
              sites("declarations") == [("zzi1mod.dhsp", 1)], sites("declarations"))
        check("le nom entre guillemets (appel par le nom) est rendu a part ; une chaine qui le contient "
              "parmi d'autres mots ne l'est pas", sites("par_le_nom") == [("zzpm002.dhsp", 3)],
              sites("par_le_nom"))
        check("#863 : une sauvegarde `.dhsp.bak` n'est pas lue, et elle est nommee",
              [os.path.basename(s) for s in js.get("sauvegardes_ecartees", [])] == ["zzpm001.dhsp.bak"],
              js.get("sauvegardes_ecartees"))
        check("un repertoire `_back` (sauvegardes de xwin) n'est pas lu, et il est nomme",
              [os.path.basename(s) for s in js.get("repertoires_back", [])] == ["_back"]
              and "zzpm009.dhsp" not in json.dumps(js.get("appels", [])), js.get("repertoires_back"))

        # Sans plafond : 30 appelants, 30 rendus.
        nb = os.path.join(tmp, "nombreux")
        for k in range(30):
            ecrire(os.path.join(nb, "zzpm%03d.dhsp" % k), "Procedure P%d\nBeginP\n  Zz_Lire_Nouveau(Cle)\nEndP\n" % k)
        js, rc, err = find_callers("--symbol", "Zz_Lire_Nouveau", "--root", nb)
        check("#863 : find_callers n'a pas de plafond (30 appelants, 30 rendus)",
              rc == 0 and len(js.get("appels", [])) == 30 and js.get("fichiers_lus") == 30,
              "rc=%s n=%s" % (rc, len(js.get("appels", []))))
        js, rc, err = find_callers("--symbol", "Zz_Lire_Nouveau", "--root", os.path.join(tmp, "absent"))
        check("une racine introuvable rend 2", rc == 2, "rc=%s err=%s" % (rc, err[-200:]))

        # --- verify_x13 : sauvegarde, plafond des appelants ------------------------------------------
        st = os.path.join(tmp, "standard")
        ecrire(os.path.join(st, "zztm001.dhsp"), "Public Procedure Zz_Lire_Nouveau(Ref)\nBeginP\n  x = Ref\nEndP\n")
        ecrire(os.path.join(st, "zzpm001.dhsp"), "Procedure P1\nBeginP\n  Zz_Lire_Nouveau(Cle)\nEndP\n")
        ecrire(os.path.join(st, "zzpm001.dhsp.bak"), "Procedure P1\nBeginP\n  Zz_Lire_Nouveau(Cle)\nEndP\n")
        js, rc, err = verify(tmp, st, fonctions=["Zz_Lire_Nouveau"])
        appelants = sorted(os.path.basename(c["file_path"]) for c in (js.get("impact") or {}).get("callers", []))
        check("#863 : verify_x13 ne rend plus une sauvegarde `.dhsp.bak` comme appelant CONFIRME",
              rc == 0 and appelants == ["zzpm001.dhsp"], "rc=%s appelants=%s err=%s" % (rc, appelants, err[-200:]))
        check("verify_x13 : 1 appelant, plafond non atteint -> rien n'est signale",
              (js.get("scope") or {}).get("plafond_trouvailles_atteint") == [], js.get("scope"))
        for k in range(25):
            ecrire(os.path.join(st, "zzpq%03d.dhsp" % k), "Procedure Q%d\nBeginP\n  Zz_Lire_Nouveau(Cle)\nEndP\n" % k)
        js, rc, err = verify(tmp, st, fonctions=["Zz_Lire_Nouveau"])
        n = len((js.get("impact") or {}).get("callers", []))
        check("#863 : 26 appelants -- verify_x13 en rend 20 et le dit dans scope.plafond_trouvailles_atteint",
              rc == 0 and n == 20 and (js.get("scope") or {}).get("plafond_trouvailles_atteint") == ["standard"],
              "rc=%s n=%s scope=%s" % (rc, n, (js.get("scope") or {}).get("plafond_trouvailles_atteint")))

        # --- verify_x13 : au-dela de 5 fonctions candidates, les appelants ne sont pas cherches : c'est dit --
        js, rc, err = verify(tmp, st, fonctions=["Zz_F%d" % k for k in range(1, 8)])
        check("verify_x13 : 7 fonctions candidates -- les 2 dont les appelants ne sont pas cherches sont nommees "
              "(scope et sortie d'erreur)",
              rc == 0 and (js.get("scope") or {}).get("fonctions_appelants_ecartees") == ["Zz_F6", "Zz_F7"]
              and "Zz_F6, Zz_F7" in err,
              "rc=%s scope=%s err=%s" % (rc, (js.get("scope") or {}).get("fonctions_appelants_ecartees"), err[-200:]))
        js, rc, err = verify(tmp, st, fonctions=["Zz_Lire_Nouveau"])
        check("verify_x13 : une seule fonction candidate -> aucune ecartee, rien sur la sortie d'erreur",
              rc == 0 and (js.get("scope") or {}).get("fonctions_appelants_ecartees") == []
              and "non cherches" not in err, err[-200:])

        # --- verify_x13 --symbols : un point d'accroche absent est nomme ----------------------------
        pc = os.path.join(tmp, "piece")
        ecrire(os.path.join(pc, "zzttpce000.dhsp"),
               "Public Function char G1T1_Suppression_Av\nBeginF\n  FReturn('O')\nEndF\n;*\n"
               "Public Procedure Ligne_Validation_Ap\nBeginP\n  x = 1\nEndP\n")
        js, rc, err = verify(tmp, pc, programmes=["zzttpce000"],
                             symboles="G1T1_Suppression_Av,Ligne_Validation_Ap,G1T1_Suppression_Ap")
        conf = [c.get("status") for c in js.get("confirmed", [])]
        check("#854 : `G1T1_Suppression_Ap` (absent du programme confirme) est dans symbols_absents ; les deux "
              "symboles declares n'y sont pas, meme le second du fichier",
              rc == 0 and conf == ["CONFIRME"] and js.get("symbols_absents") == ["G1T1_Suppression_Ap"],
              "rc=%s conf=%s absents=%s" % (rc, conf, js.get("symbols_absents")))
        check("#854 : la sortie d'erreur nomme le symbole absent", "G1T1_Suppression_Ap" in err, err[-300:])
        js, rc, err = verify(tmp, pc, programmes=["zzttpce000"], symboles="g1t1_suppression_av")
        check("#854 : symboles tous declares (casse ignoree) -> symbols_absents vide, rien sur la sortie d'erreur",
              rc == 0 and js.get("symbols_absents") == [] and "ATTENTION" not in err,
              "absents=%s err=%s" % (js.get("symbols_absents"), err[-200:]))
        js, rc, err = verify(tmp, pc, programmes=["zzttpce000"])
        check("sans --symbols, symbols_absents est vide", rc == 0 and js.get("symbols_absents") == [],
              js.get("symbols_absents"))
        js, rc, err = verify(tmp, pc, programmes=["zzttpce000"],
                             symboles="G1T1_Suppression_Av,G1T1_Suppression_Ap", timeout="0")
        check("verification coupee par --timeout : aucun symbole annonce absent (JSON ni sortie d'erreur), "
              "les deux sont non concluants",
              rc == 0 and (js.get("scope") or {}).get("matches_truncated") is True
              and js.get("symbols_absents") == []
              and js.get("symbols_non_concluants") == ["G1T1_Suppression_Av", "G1T1_Suppression_Ap"]
              and "declare(s) dans aucun programme" not in err and "non concluante" in err,
              "absents=%s non_concluants=%s err=%s" % (js.get("symbols_absents"),
                                                       js.get("symbols_non_concluants"), err[-300:]))

        # --- les pages ------------------------------------------------------------------------------
        skill = " ".join(lire(SKILL_MD).split())
        strat = " ".join(lire(STRATEGIES).split())
        check("SKILL.md : le point d'entree par symbole, ce qu'il lit (`[diva]` des `.dhsf` et des `.dhsi`) et "
              "ce que veut dire symbols_absents",
              "find_callers.py --symbol" in skill and "`.dhsi`" in skill and "`[diva]`" in skill
              and "`symbols_absents` : les symboles passes par `--symbols` qu'aucun programme confirme ne declare"
              in skill and "sauvegardes_ecartees" in skill
              and "`symbols_non_concluants`" in skill, "")
        check("search-strategies.md : le plafond des appelants est signale, et le recensement renvoie a "
              "find_callers.py", "scope.plafond_trouvailles_atteint" in strat and "find_callers.py --symbol" in strat,
              "")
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
