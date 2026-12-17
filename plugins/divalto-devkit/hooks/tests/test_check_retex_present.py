#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Le hook qui signale un workspace DIVA sans RETEX-skills.md.

Le dispositif de retour d'experience avait un mode ou il etait TOTALEMENT muet :
le hook de push ne se declenche que sur l'edition d'un `RETEX-skills.md`, donc
jamais si le fichier n'existe pas. Mesure du partenaire (#807) : un seul
workspace sur trois en avait un, **31 sessions sur 37** sans aucun retour.

Trois familles de cas, et chacune compte autant que les autres :
- **il parle quand il faut** -- workspace portant la trace du devkit, sans RETEX ;
- **il se tait quand il faut** -- le plugin s'applique a TOUS les workspaces, y
  compris etrangers a DIVA. Un avertissement systematique y serait du bruit a
  chaque session, et c'est la reserve que le retour formule lui-meme ;
- **il parle a la bonne personne** -- sur un `SessionStart`, un texte brut sur la
  sortie standard part dans le CONTEXTE DU MODELE, pas a l'ecran. Le message est
  destine au collaborateur : il sort en `systemMessage`, et le modele recoit a part
  un contexte (`additionalContext`) qui lui dit quoi en faire.

Le cas 4 garde un invariant : un hook de demarrage ne doit jamais gener l'ouverture
d'une session. Aucune entree, si degradee soit-elle, ne doit produire autre chose que 0.

Lancer :
    py hooks/tests/test_check_retex_present.py
"""
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
HOOKS = os.path.dirname(HERE)
HOOK = os.path.join(HOOKS, "check_retex_present.py")
DECL = os.path.join(HOOKS, "hooks.json")


def env_propre(**extra):
    """L'environnement du hook, sans ce que le lanceur pourrait lui passer par hasard.

    `CLAUDE_PROJECT_DIR` est consulte par le hook AVANT le repertoire courant : herite du
    shell qui lance les tests, il faisait echouer (ou passer) le cas 5 selon le poste.
    """
    env = dict(os.environ)
    env.pop("CLAUDE_PROJECT_DIR", None)
    env.update(extra)
    return env


def lancer(racine, entree=None, cwd=None, env=None):
    """Rend (exit, sortie brute). L'entree par defaut est le contrat documente."""
    if entree is None:
        entree = json.dumps({"cwd": racine, "hook_event_name": "SessionStart",
                             "source": "startup"}).encode("utf-8")
    r = subprocess.run([sys.executable, HOOK], input=entree, capture_output=True,
                       cwd=cwd, timeout=60, env=env if env is not None else env_propre())
    return r.returncode, (r.stdout or b"").decode("utf-8", "replace").strip()


def lire_sortie(out):
    """La sortie du hook, lue comme Claude Code la lit : un objet JSON, ou rien."""
    if not out:
        return None
    try:
        return json.loads(out)
    except ValueError:
        return "TEXTE BRUT"


def charger_hook():
    spec = importlib.util.spec_from_file_location("hook_retex_present", HOOK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    tmp = tempfile.mkdtemp(prefix="hookretex_")
    echecs = []

    # Precondition : le hook cherche `RETEX-skills.md` et `.retex-desactive` dans TOUS les
    # parents. Un tel fichier au-dessus du dossier temporaire du poste (un workspace qui
    # contient le repertoire TEMP, par exemple) ferait rougir 17 cas pour une raison qui n'est
    # pas le hook. On le dit une fois, et on s'arrete avec un code distinct des echecs (2).
    parasites = [str(q) for q in (Path(tmp), *Path(tmp).parents)
                 if (q / "RETEX-skills.md").is_file() or (q / ".retex-desactive").is_file()]
    if parasites:
        shutil.rmtree(tmp, ignore_errors=True)
        print("ENVIRONNEMENT NON CONFORME : %s porte deja RETEX-skills.md ou .retex-desactive "
              "au-dessus du dossier temporaire -- les cas de cette suite mesureraient ce fichier, "
              "pas le hook. Lancer la suite avec TEMP hors de ce repertoire." % parasites[0])
        return 2

    def check(titre, cond, detail=""):
        if cond:
            print("  OK    %s" % titre)
        else:
            print("  ECHEC %s  %s" % (titre, detail))
            echecs.append(titre)

    def ws(nom, fichiers):
        d = os.path.join(tmp, nom)
        os.makedirs(d, exist_ok=True)
        for f, contenu in fichiers.items():
            chemin = os.path.join(d, f)
            os.makedirs(os.path.dirname(chemin), exist_ok=True)
            with io.open(chemin, "w", encoding="utf-8") as fh:
                fh.write(contenu)
        return d

    try:
        # --- 1. il parle : les signaux d'intention ----------------------------------
        for nom, fichiers, motif in (
                ("src", {"module.dhsp": "x"}, "une source DIVA"),
                ("gi", {".gitignore": "RETEX*.md\n.retex*"}, "le .gitignore"),
                ("init", {"4PRINCIPLES.md": "x"}, "un fichier d'initialisation"),
                ("cat", {"CATALOG.md": "# Catalog des skills DIVA\n\n**40 skills**\n"},
                 "le catalogue depose"),
                ("dhsi", {os.path.join("sources", "masque_u.dhsi"): "x"},
                 "un masque de surcharge .dhsi seul")):
            code, out = lancer(ws("parle_" + nom, fichiers))
            check("1. il signale sur %s" % motif, code == 0 and bool(out),
                  "code=%d out=%r" % (code, out[:40]))

        # Le catalogue REELLEMENT livre, a cote des hooks (meme disposition dans le depot
        # aval) : si on le regenere un jour avec un autre titre, le signal deviendrait
        # aveugle sans que rien ne rougisse -- sauf ce cas.
        livre = os.path.join(os.path.dirname(HOOKS), "instructions", "CATALOG.md")
        if os.path.isfile(livre):
            d_livre = ws("catalogue_livre", {})
            shutil.copy2(livre, os.path.join(d_livre, "CATALOG.md"))
            code, out = lancer(d_livre)
            check("1b. le CATALOG.md reellement livre est reconnu", code == 0 and bool(out),
                  "out=%r" % out[:40])
        else:
            # Copie isolee du seul repertoire des hooks (banc de mutation) : rien a
            # confronter. Ce n'est pas un echec -- sinon ce cas tuerait toute mutation.
            print("  SAUTE 1b. aucun CATALOG.md livre a cote des hooks (%s)" % livre)

        # --- 2. il se tait : cout nul quand tout est en place ------------------------
        code, out = lancer(ws("ok", {"module.dhsp": "x", "RETEX-skills.md": "x"}))
        check("2. silence quand le RETEX est present", code == 0 and not out,
              "out=%r" % out[:60])

        # Session ouverte dans un SOUS-REPERTOIRE d'un workspace initialise : le RETEX
        # est a la racine du workspace, pas dans le repertoire de lancement. Le signaler
        # serait une fausse alerte, et le remede propose -- initialiser ICI -- creerait
        # un second journal.
        base = ws("sous_rep", {"RETEX-skills.md": "x",
                               os.path.join("sources", "module.dhsp"): "x"})
        code, out = lancer(os.path.join(base, "sources"))
        check("2b. silence dans un sous-repertoire d'un workspace qui a son RETEX",
              code == 0 and not out, "out=%r" % out[:60])

        # Un workspace qui ne veut pas de RETEX (le workspace de fabrication du devkit,
        # par exemple : il RECOIT les retours, il n'en ecrit pas) doit pouvoir faire
        # taire le message sans creer un faux journal.
        code, out = lancer(ws("opt_out", {"module.dhsp": "x", ".retex-desactive": ""}))
        check("2c. silence si le workspace porte le fichier .retex-desactive",
              code == 0 and not out, "out=%r" % out[:60])

        # Portee ASSUMEE et documentee : le marqueur est cherche comme le RETEX, donc aussi
        # dans les parents -- sinon une session ouverte dans un sous-repertoire d'un
        # workspace qui l'a pose reparlerait.
        base_ss = ws("opt_out_parent", {".retex-desactive": "",
                                        os.path.join("client", "module.dhsp"): "x"})
        code, out = lancer(os.path.join(base_ss, "client"))
        check("2d. et le marqueur d'un repertoire parent vaut pour ce qu'il contient",
              code == 0 and not out, "out=%r" % out[:60])

        # --- 3. il se tait sur un workspace ETRANGER --------------------------------
        # Le plugin est installe globalement. Sans ce cas, un avertissement a
        # chaque session sur tout projet non-DIVA passerait inapercu ici.
        # `CATALOG.md` est un nom courant : celui d'un autre projet n'est pas une trace du
        # devkit. Seul compte le catalogue que l'initialisation depose, reconnu a son titre.
        for nom, fichiers in (("vide", {}),
                              ("python", {"app.py": "print(1)",
                                          "README.md": "projet sans rapport"}),
                              ("gi_muet", {".gitignore": "node_modules\n*.pyc"}),
                              ("catalogue_etranger", {"CATALOG.md": "# Catalogue produits\n"})):
            code, out = lancer(ws("etranger_" + nom, fichiers))
            check("3. silence sur un workspace etranger (%s)" % nom,
                  code == 0 and not out, "out=%r" % out[:60])

        # --- 3b. le mot `retex` d'un .gitignore, pas une sous-chaine -----------------
        for nom, contenu, parle in (
                ("point_retex", ".retex*\n", True), ("majuscules", "RETEX*.md\n", True),
                ("repertoire", "retex/\n", True), ("apres_tiret", "x-retex/\n", True),
                ("pretext", "pretext/\n", False), ("context_retexture", "context-retexture/\n", False),
                ("sous_chaine", "subretex\n", False)):
            code, out = lancer(ws("gi_" + nom, {".gitignore": contenu}))
            check("3b. .gitignore %r : le hook %s" % (contenu.strip(), "parle" if parle else "se tait"),
                  code == 0 and bool(out) == parle, "out=%r" % out[:40])
        code, out = lancer(ws("menu_dhse", {os.path.join("menus", "principal.dhse"): "x"}))
        check("3c. un menu .dhse est une source DIVA (le hook parle)", code == 0 and bool(out),
              "out=%r" % out[:40])

        # --- 4. jamais autre chose que 0 --------------------------------------------
        # Un hook de demarrage ne doit jamais gener l'ouverture d'une session.
        racine = ws("degrade", {"module.dhsp": "x"})
        for nom, entree in (("entree vide", b""),
                            ("entree non-JSON", b"pas du json"),
                            ("JSON sans cwd", b'{"hook_event_name":"SessionStart"}'),
                            ("cwd inexistant", b'{"cwd":"Z:/nexiste/pas/du/tout"}'),
                            ("cwd vide", b'{"cwd":""}'),
                            ("cwd null", b'{"cwd":null}'),
                            ("cwd numerique", b'{"cwd":12}'),
                            ("JSON qui n'est pas un objet", b'["a"]'),
                            ("JSON tronque", b'{"cwd":'),
                            ("entree binaire", bytes([0, 1, 2, 255]))):
            code, _ = lancer(racine, entree=entree, cwd=racine)
            check("4. exit 0 sur %s" % nom, code == 0, "code=%d" % code)

        # Le filet de main() lui-meme. Les entrees ci-dessus sont toutes traitees
        # proprement EN AMONT : sans ce cas, remplacer le filet par `return 2` restait
        # vert (mutation mesuree).
        mod = charger_hook()

        def _panne(_racine):
            raise RuntimeError("panne simulee")

        # L'entree standard du processus de TEST ne doit pas etre lue : elle peut rester
        # ouverte sans jamais se fermer, et le cas gelerait au lieu d'echouer.
        mod.racine_workspace = lambda: Path(racine)
        mod.verdict = _panne
        tampon, vieux = io.StringIO(), sys.stdout
        sys.stdout = tampon
        try:
            rendu = mod.main()
        finally:
            sys.stdout = vieux
        check("4b. une exception dans le verdict rend 0, et ne sort rien",
              rendu == 0 and not tampon.getvalue(),
              "rendu=%r sortie=%r" % (rendu, tampon.getvalue()[:60]))

        # --- 5. le repli quand l'entree ne porte pas la racine ----------------------
        # Sans repli, une entree degradee rendrait le hook aveugle en silence --
        # ce qui est exactement le defaut qu'il corrige.
        code, out = lancer(racine, entree=b"", cwd=racine)
        check("5. sans cwd dans l'entree, il retombe sur le repertoire courant",
              code == 0 and bool(out), "out=%r" % out[:40])
        vide = ws("lancement_vide", {})
        code, out = lancer(racine, entree=b"", cwd=vide,
                           env=env_propre(CLAUDE_PROJECT_DIR=racine))
        check("5b. et la variable de projet passe AVANT le repertoire courant",
              code == 0 and bool(out), "out=%r" % out[:40])

        # Le `cwd` de l'ENTREE est le contrat documente : il passe AVANT la variable de projet.
        # Une variable qui pointe un workspace DIVA, et un cwd etranger : la session est dans le
        # cwd, le hook se tait. (L'inverse -- variable etrangere, cwd DIVA -- parle.)
        etranger = ws("cwd_etranger", {"app.py": "print(1)"})
        code, out = lancer(etranger, cwd=vide, env=env_propre(CLAUDE_PROJECT_DIR=racine))
        check("5c. le cwd de l'entree passe AVANT la variable de projet (cwd etranger : silence)",
              code == 0 and not out, "out=%r" % out[:40])
        code, out = lancer(racine, cwd=vide, env=env_propre(CLAUDE_PROJECT_DIR=etranger))
        check("5d. ... et un cwd DIVA parle meme si la variable pointe un projet etranger",
              code == 0 and bool(out), "out=%r" % out[:40])

        # --- 6. il parle au collaborateur, et le modele sait quoi en faire ---------
        code, out = lancer(ws("msg", {"module.dhsp": "x"}))
        sortie = lire_sortie(out)
        check("6. la sortie est un objet JSON, pas du texte brut",
              isinstance(sortie, dict), "sortie=%r" % out[:80])
        sortie = sortie if isinstance(sortie, dict) else {}
        ecran = sortie.get("systemMessage") or ""
        specifique = sortie.get("hookSpecificOutput") or {}
        contexte = specifique.get("additionalContext") or ""
        check("6b. le message a l'ecran nomme le fichier attendu",
              "RETEX-skills.md" in ecran, ecran[:80])
        check("6c. et l'action a lancer", "divalto-devkit-init" in ecran, ecran[:80])
        check("6d. et ce qui est perdu", "perdues" in ecran.lower(), ecran[:80])
        check("6e. et comment le faire taire", ".retex-desactive" in ecran, ecran[:120])
        check("6f. le contexte du modele est declare pour SessionStart",
              specifique.get("hookEventName") == "SessionStart", str(specifique)[:80])
        check("6g. et il dit au modele de ne pas initialiser sans demande",
              "sans sa demande" in contexte, contexte[:120])
        # La commande de repli doit etre LANCABLE sans entree standard : sans `--oui` ni
        # `--create-claude-md`, le bootstrap pose des questions et s'arrete sur EOFError.
        repli = contexte.split("a defaut de la commande :", 1)[-1]
        check("6h. la commande de repli ne demande rien sur l'entree standard",
              "install.py" in repli and "--oui" in repli and "--create-claude-md" in repli,
              repli[:200])

        # --- 7. il ne descend pas dans les repertoires d'outil -----------------------
        # Un .dhsp sous .git ou objet/ n'est pas du code du partenaire : le
        # prendre pour un signal ferait parler le hook sur un workspace etranger.
        code, out = lancer(ws("outil", {os.path.join(".git", "x.dhsp"): "x",
                                        os.path.join("objet", "y.dhsp"): "x",
                                        os.path.join("node_modules", "z.dhsp"): "x"}))
        check("7. un .dhsp sous .git / objet / node_modules ne compte pas",
              code == 0 and not out, "out=%r" % out[:60])
        # Chaque repertoire d'outil de la liste, un a un : le retrait de l'un d'eux ne fait
        # tomber que son propre cas.
        for rep in ("dist", "build", "venv", ".venv", "__pycache__", ".pytest_cache", ".claude",
                    "objets", "OBJET", "Node_Modules"):
            code, out = lancer(ws("outil_" + rep.strip("."), {os.path.join(rep, "x.dhsp"): "x"}))
            check("7. un .dhsp sous %s ne compte pas" % rep, code == 0 and not out,
                  "out=%r" % out[:60])

        # --- 7b. les bornes du balayage sont celles qui sont annoncees ---------------
        # Le seul signal qui pouvait jouer pour #845 (workspace sans aucun fichier
        # d'initialisation) est celui des sources. Ses bornes n'etaient pas testees :
        # `PROFONDEUR_MAX = 0` passait la suite.
        profond3 = os.path.join("a", "b", "c", "module.dhsp")
        code, out = lancer(ws("prof3", {profond3: "x"}))
        check("7b. une source a trois niveaux sous la racine est trouvee",
              code == 0 and bool(out), "out=%r" % out[:40])
        profond4 = os.path.join("a", "b", "c", "d", "module.dhsp")
        code, out = lancer(ws("prof4", {profond4: "x"}))
        check("7c. a quatre niveaux, elle ne l'est plus (borne de cout annoncee)",
              code == 0 and not out, "out=%r" % out[:40])

        # Un repertoire d'objets compiles nomme avec une majuscule (`Objets`) etait
        # parcouru : la comparaison etait sensible a la casse, alors que NTFS ne l'est
        # pas. Ses milliers de fichiers epuisaient le budget avant les sources.
        grand = ws("objets_majuscule", {os.path.join("sources", "module.dhsp"): "x"})
        os.makedirs(os.path.join(grand, "Objets"))
        for i in range(6):
            with open(os.path.join(grand, "Objets", "o%d.dhop" % i), "wb"):
                pass
        mod = charger_hook()
        mod.FICHIERS_MAX = 5
        motif = mod.indices_devkit(Path(grand))
        check("7d. un repertoire `Objets` n'epuise pas le budget du balayage",
              motif == "sources", "motif=%r" % motif)

        # Le budget EXISTE : le hook doit couter zero sur un workspace enorme. Sans lui, un
        # repertoire de dizaines de milliers de fichiers serait parcouru a chaque demarrage.
        # Mesure sur le hook livre, avec son budget REEL abaisse -- la borne elle-meme reste
        # ce que la page annonce (cas 7e).
        # La source est placee APRES le gros repertoire dans l'ordre du balayage (les
        # fichiers de la racine sont vus en premier : un `.dhsp` a la racine serait trouve
        # avant que le budget ne s'epuise, et le cas ne mesurerait rien).
        budget = ws("budget", {os.path.join("zz_sources", "module.dhsp"): "x"})
        os.makedirs(os.path.join(budget, "aa_donnees"))
        for i in range(8):
            with open(os.path.join(budget, "aa_donnees", "f%d.txt" % i), "wb"):
                pass
        mod = charger_hook()
        mod.FICHIERS_MAX = 4
        check("7e. au-dela du budget, le balayage s'arrete (aucun signal)",
              mod.indices_devkit(Path(budget)) == "",
              "motif=%r" % mod.indices_devkit(Path(budget)))
        mod = charger_hook()
        check("7f. et le budget du code est celui qu'annonce cette suite (4 000 fichiers, 3 niveaux)",
              (mod.FICHIERS_MAX, mod.PROFONDEUR_MAX) == (4000, 3),
              "budget=%s profondeur=%s" % (mod.FICHIERS_MAX, mod.PROFONDEUR_MAX))
        # ... et la PAGE le dit avec les memes chiffres (elle ne se lisait pas : ce cas ne
        # confrontait que le code a des nombres ecrits ici).
        page = os.path.join(os.path.dirname(HOOKS), "skills", "pushing-retex-to-github", "SKILL.md")
        if os.path.isfile(page):
            with io.open(page, encoding="utf-8") as fh:
                texte = re.sub(r"\s+", " ", fh.read())
            check("7g. la page annonce le budget du code",
                  ("les %s premiers fichiers" % format(mod.FICHIERS_MAX, ",").replace(",", " ")) in texte
                  and ("a %s niveaux de repertoires au plus" % {3: "trois"}.get(mod.PROFONDEUR_MAX, "?")) in texte,
                  "budget=%s profondeur=%s" % (mod.FICHIERS_MAX, mod.PROFONDEUR_MAX))
            check("7h. et cite toutes les extensions de source DIVA du code",
                  all(("`%s`" % e) in texte for e in mod.EXT_DIVA),
                  str([e for e in mod.EXT_DIVA if ("`%s`" % e) not in texte]))
        else:
            print("  SAUTE 7g. aucune page du skill a cote des hooks (%s)" % page)

        # --- 8. le hook est DECLARE, et en SessionStart ------------------------------
        # Un hook ecrit mais non declare ne tourne jamais : c'est la moitie
        # invisible du livrable.
        with io.open(DECL, encoding="utf-8") as fh:
            d = json.loads(fh.read())
        entrees = d.get("hooks", {}).get("SessionStart", [])
        declares = [h.get("args", [""])[0].replace("\\", "/").rsplit("/", 1)[-1]
                    for e in entrees for h in e.get("hooks", [])]
        check("8. le hook est declare en SessionStart",
              "check_retex_present.py" in declares, str(declares))
        check("8b. et il n'a pas chasse celui qui etait la",
              "sync_mcp_key.py" in declares, str(declares))
        matchers = [e.get("matcher") for e in entrees]
        check("8c. sous le matcher startup", "startup" in matchers, str(matchers))

        # La declaration EXACTE : commande, chemin dans le plugin, fichier existant. Comparer le
        # seul nom de base laissait passer un chemin faux (`hook/`, `hooks/sous/`) ou un autre
        # lanceur (`python` au lieu de `py`) : le hook restait muet, sans qu'aucun cas rougisse.
        attendu = "${CLAUDE_PLUGIN_ROOT}/hooks/check_retex_present.py"
        declarations = [h for e in entrees for h in e.get("hooks", [])
                        if (h.get("args") or [""])[0].endswith("check_retex_present.py")]
        check("8d. il est declare UNE fois, avec le chemin exact du plugin",
              len(declarations) == 1 and declarations[0].get("args") == [attendu], str(declarations))
        check("8e. avec le meme lanceur et le meme type que les autres hooks",
              len(declarations) == 1 and declarations[0].get("type") == "command"
              and declarations[0].get("command") == "py", str(declarations))
        tous = [(evt, h) for evt, es in d.get("hooks", {}).items() for e in es
                for h in e.get("hooks", [])]
        # Une seule exception, nommee : le controle du lanceur, en PowerShell au demarrage --
        # ecrit en Python, il ne pourrait pas dire que Python manque. Reconnu a sa forme exacte et
        # sans fichier : un autre hook PowerShell, ou un controle qui lance un script du plugin,
        # retombe sous la regle commune.
        controle = [(evt, h) for evt, h in tous if evt == "SessionStart" and h.get("command") == "powershell"
                    and "& py -c 'import sys' *>$null" in (h.get("args") or [""])[-1]
                    and "${CLAUDE_PLUGIN_ROOT}" not in " ".join(h.get("args") or [])]
        racine_plugin = "${CLAUDE_PLUGIN_ROOT}/hooks/"
        anormaux = [(evt, h.get("args")) for evt, h in tous if (evt, h) not in controle and (
                    h.get("command") != "py" or not (h.get("args") or [""])[0].startswith(racine_plugin)
                    or not os.path.isfile(os.path.join(HOOKS, (h.get("args") or [""])[0][len(racine_plugin):])))]
        check("8f. TOUS les hooks declares : meme lanceur, chemin du plugin, fichier present "
              "(hors le controle du lanceur, une fois au plus)",
              tous and not anormaux and len(controle) <= 1, str(anormaux or controle))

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
