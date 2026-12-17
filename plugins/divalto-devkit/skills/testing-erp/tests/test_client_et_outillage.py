#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests du client et de l'outillage de `testing-erp` -- #675, #692 et trois decisions.

- #675 : le collaborateur testait dans le client natif ; le skill a ouvert une session web
  qu'il n'utilisait pas. Le skill demande desormais dans quel client il teste.
- #692 : la session n'avait que l'extension Claude in Chrome. Le skill exigeait Playwright, et
  sa seule regle (« si les outils `browser_*` ne sont pas disponibles, redemarrer la session »)
  concluait a tort « disponible » : l'extension expose `browser_batch`, et aucun des outils que
  le skill emploie.
- Trois decisions : une requete sur la base verifie une synchro, pas un programme ; apres une
  recompilation, relancer le client natif est le plus sur ; gerer Playwright n'est pas
  l'affaire du plugin -- le preconiser, et signaler son absence.
- Defaut ancien corrige : deux renvois de section faux (« N4, section 7 »,
  « section 8, N5 »).

Ces cas lisent les pages : ils prouvent que la consigne est ecrite au bon endroit, pas que
Claude la suit (cela releve des evals).

Lancer :
    py testing-erp/tests/test_client_et_outillage.py
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
PLUGIN = os.path.abspath(os.path.join(SKILL, "..", ".."))
PAGE = os.path.join(SKILL, "SKILL.md")
EVALS = os.path.join(SKILL, "evals.json")
REFERENCE = os.path.join(SKILL, "reference")

# Les trois familles d'outils de navigateur, noms complets, telles que les exposait une session
# de l'application de bureau le 2026-10-14 : l'extension Claude in Chrome (22 outils), le
# navigateur integre (19), et Playwright installe comme plugin (25).
CHROME = ["mcp__claude-in-chrome__" + n for n in (
    "browser_batch", "computer", "file_upload", "find", "form_input", "get_page_text",
    "gif_creator", "javascript_tool", "list_connected_browsers", "navigate",
    "read_console_messages", "read_network_requests", "read_page", "resize_window",
    "select_browser", "shortcuts_execute", "shortcuts_list", "switch_browser", "tabs_close_mcp",
    "tabs_context_mcp", "tabs_create_mcp", "upload_image")]
INTEGRE = ["mcp__Claude_Browser__" + n for n in (
    "browser_batch", "computer", "find", "form_input", "get_page_text", "javascript_tool",
    "navigate", "preview_list", "preview_logs", "preview_start", "preview_stop",
    "read_console_messages", "read_network_requests", "read_page", "resize_window",
    "tabs_close", "tabs_context", "tabs_create", "tabs_select")]
PLAYWRIGHT = ["mcp__plugin_playwright_playwright__browser_" + n for n in (
    "click", "close", "console_messages", "drag", "drop", "emulate_media", "evaluate",
    "file_upload", "fill_form", "find", "handle_dialog", "hover", "navigate", "navigate_back",
    "network_request", "network_requests", "press_key", "resize", "run_code_unsafe",
    "select_option", "snapshot", "tabs", "take_screenshot", "type", "wait_for")]

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def lire(p):
    return io.open(p, encoding="utf-8").read()


def section1(t):
    i = t.index("## 1. Prerequis")
    return t[i:t.index("\n## 2. ", i)]


def sous_section(t, titre):
    i = t.find("### " + titre)
    assert i >= 0, "sous-section absente : « %s »" % titre
    fins = [k for k in (t.find("\n### ", i + 1), t.find("\n## ", i + 1)) if k > 0]
    return t[i:min(fins + [len(t)])]


def scenario(nom):
    d = json.load(io.open(EVALS, encoding="utf-8"))
    for s in d["scenarios"]:
        if s["name"] == nom:
            return s
    raise AssertionError("scenario d'eval absent : %s" % nom)


def outils_listes(bloc):
    """Les outils que la sous-section declare employes (le contre-exemple exclu)."""
    return {n for n in re.findall(r"`(browser_\w+)`", bloc) if n != "browser_batch"}


def outils_employes(t):
    """Les outils `browser_*` qu'emploient les workflows : SKILL.md hors section 1, et reference/."""
    s1 = section1(t)
    textes = [t.replace(s1, "")]
    for nom in sorted(os.listdir(REFERENCE)):
        if nom.endswith(".md"):
            textes.append(lire(os.path.join(REFERENCE, nom)))
    return set(re.findall(r"\b(browser_[a-z_]+[a-z])\b", "\n".join(textes)))


def present(regle, outils):
    """La regle ecrite : TOUS les outils listes, reconnus a la fin de leur nom."""
    return all(any(o == n or o.endswith("__" + n) for o in outils) for n in regle)


# --------------------------------------------------------------------- les cas

@cas("1. #675 -- le client est demande avant toute action, et le client natif n'ouvre aucun navigateur")
def cas1():
    t = lire(PAGE)
    s1 = section1(t)
    bloc = sous_section(s1, "Avant tout : dans quel client le collaborateur teste-t-il ?")
    assert "**le demander**" in bloc, "la sous-section ne dit pas de DEMANDER le client"
    natif = [l for l in re.split(r"\n(?=- )", bloc) if l.startswith("- **Client natif**")]
    assert natif, "aucune consigne pour le client natif"
    assert "ne le pilote pas" in natif[0] and re.search(r"\*\*aucun\*\*\s+navigateur", natif[0]), \
        "la consigne du client natif n'exclut pas le navigateur"
    premiere = t.index("1. `browser_navigate`")
    assert t.index(bloc) < premiere, "la question vient apres la premiere action navigateur"
    s = scenario("test-dans-le-client-natif")
    actions = s["expected"]["actions"]
    assert "AUCUN outil navigateur" in actions[0], "l'eval n'exclut pas le navigateur d'emblee"
    assert not any(re.search(r"\bbrowser_[a-z]", a) for a in actions), "l'eval appelle un outil navigateur"
    # Les skills qui renvoient a testing-erp ne le reduisent plus au navigateur : Playwright
    # cite sur la meme ligne, a 60 caracteres au plus apres son nom, dans SKILL.md comme dans
    # reference/ (aucune ligne legitime de cette forme mesuree le 2026-10-14).
    motif = re.compile(r"testing-erp[^\n]{0,60}Playwright", re.I)
    reducteurs = []
    racine = os.path.join(PLUGIN, "skills")
    for nom in sorted(os.listdir(racine)):
        if nom == "testing-erp" or not os.path.isdir(os.path.join(racine, nom)):
            continue
        pages = [os.path.join(racine, nom, "SKILL.md")]
        ref = os.path.join(racine, nom, "reference")
        if os.path.isdir(ref):
            pages += [os.path.join(ref, n) for n in sorted(os.listdir(ref)) if n.endswith(".md")]
        reducteurs += ["%s/%s" % (nom, os.path.basename(p)) for p in pages
                       if os.path.isfile(p) and motif.search(lire(p))]
    assert not reducteurs, "renvoi qui reduit testing-erp a Playwright : %s" % ", ".join(reducteurs)
    return "question en section 1, avant la premiere action navigateur"


@cas("2. #692 -- les outils Playwright listes sont ceux qu'emploie le skill, et la regle ecrite rejette une autre extension")
def cas2():
    t = lire(PAGE)
    bloc = sous_section(section1(t), "Client web : les outils Playwright")
    listes, employes = outils_listes(bloc), outils_employes(t)
    assert listes, "la sous-section ne liste aucun outil"
    assert listes == employes, ("liste et emploi divergent : listes seulement %s, employes seulement %s"
                                % (sorted(listes - employes), sorted(employes - listes)))
    assert re.search(r"\*\*tous\*\*", bloc), "la regle n'exige pas TOUS les outils"
    assert re.search(r"outils\s+differes\s+compris", bloc), "les outils differes ne sont pas comptes"
    assert re.search(r"a la \*\*fin\*\* de leur nom", bloc), "la regle ne reconnait pas les outils a la fin du nom"
    assert "browser_batch" in bloc, "le contre-exemple (`browser_batch`) n'est pas ecrit"
    assert not present(listes, CHROME), "la regle ecrite accepte la session Claude in Chrome seule"
    assert not present(listes, INTEGRE), "la regle ecrite accepte le navigateur integre seul"
    assert present(listes, PLAYWRIGHT), "la regle ecrite refuse une session Playwright complete"
    incomplet = [o for o in PLAYWRIGHT if not o.endswith("__browser_snapshot")]
    assert not present(listes, incomplet), "la regle ecrite accepte Playwright sans browser_snapshot"
    ancienne = any("browser_" in o for o in CHROME)
    s = scenario("session-sans-outils-playwright")
    assert any("browser_batch" in a and a.startswith("Ne pas conclure") for a in s["expected"]["actions"]), \
        "l'eval ne garde pas le piege browser_batch"
    return "%d outils ; Chrome seul : absent (l'ancienne regle `browser_*` disait %s)" \
        % (len(listes), "disponible" if ancienne else "absent")


@cas("3. Decision -- une requete sur la base verifie une synchro, pas un programme")
def cas3():
    t = lire(PAGE)
    bloc = sous_section(section1(t), "Ce qui ne remplace pas le test")
    for mot in ("compilation", "lint", "requete sur la base", "synchro", "pas un programme",
                "**programme non teste**"):
        assert mot in bloc, "la regle ne dit pas : %s" % mot
    pages = [t] + [lire(os.path.join(REFERENCE, n)) for n in os.listdir(REFERENCE) if n.endswith(".md")]
    assert not any("sqlcmd" in p for p in pages), "une page du skill prescrit une requete SQL"
    for nom in ("test-dans-le-client-natif", "session-sans-outils-playwright", "service-web-en-erreur"):
        assert any("programme non teste" in a for a in scenario(nom)["expected"]["actions"]), \
            "l'eval %s ne fait pas ecrire « programme non teste »" % nom
    return "regle ecrite en section 1, reprise par trois evals"


@cas("4. Decision -- apres une recompilation, le client natif est ferme et relance")
def cas4():
    t = lire(PAGE)
    bloc = sous_section(section1(t), "Avant tout : dans quel client le collaborateur teste-t-il ?")
    assert re.search(r"Apres une recompilation : fermer et\s+relancer le client natif", bloc), \
        "la consigne du client natif ne dit pas de le relancer apres une recompilation"
    i = t.index("## 6. Verification post-compilation")
    prerequis = t[i:t.index("### Workflow", i)]
    assert re.search(r"client natif.{0,60}relance", prerequis), \
        "les prerequis de la verification post-compilation oublient le client natif"
    a0 = scenario("session-management-recompile")["expected"]["actions"][0]
    assert "client natif" in a0 and "relancer" in a0, "l'eval de recompilation oublie le client natif"
    a = scenario("test-dans-le-client-natif")["expected"]["actions"]
    assert any("relancer le client natif" in x for x in a), "l'eval du client natif ne le fait pas relancer"
    return "ecrit en section 1 et en section 6, repris par deux evals"


@cas("5. Decision -- Playwright preconise et installe par l'utilisateur ; s'il manque, on le signale")
def cas5():
    t = lire(PAGE)
    s1 = section1(t)
    bloc = sous_section(s1, "Client web : les outils Playwright")
    assert "Preconise" in bloc and "installe lui-meme" in bloc, "Playwright n'est pas preconise"
    assert re.search(r"le plugin ne le livre\s+pas", bloc), "la page ne dit pas que le plugin ne le livre pas"
    assert re.search(r"S'il en manque : le signaler", bloc) and re.search(r"s'arreter\s+la", bloc), \
        "l'absence des outils n'est pas signalee, ou le skill continue"
    assert not re.search(r"red[eé]marr", s1, re.I), "la section 1 propose encore de redemarrer la session"
    mcp = lire(os.path.join(PLUGIN, ".mcp.json")).lower()
    assert "playwright" not in mcp, "le plugin livre Playwright : la page dit le contraire"
    readme = lire(os.path.join(PLUGIN, "instructions", "README.md"))
    ligne = [l for l in readme.splitlines() if l.startswith("| MCP Playwright")]
    assert ligne and "non livre par le plugin" in ligne[0], "le README ne dit pas que Playwright n'est pas livre"
    return "preconise, non livre, absence signalee"


@cas("6. Defaut ancien -- chaque renvoi « Nk, section m » vise la bonne section")
def cas6():
    t = lire(PAGE)
    titres = {code: int(num) for num, code in re.findall(r"^## (\d+)\. .*\((N\d+)\)\s*$", t, re.M)}
    renvois = [(int(m), c) for c, m in re.findall(r"\((N\d+), section (\d+)\)", t)]
    renvois += [(int(m), c) for m, c in re.findall(r"section (\d+), (N\d+)\)", t)]
    assert len(renvois) >= 3, "trop peu de renvois trouves (%d) : le motif ne voit plus la page" % len(renvois)
    faux = ["section %d pour %s (titre : %s)" % (m, c, titres.get(c)) for m, c in renvois if titres.get(c) != m]
    assert not faux, "renvois faux : %s" % "; ".join(faux)
    return "%d renvois, tous justes" % len(renvois)


@cas("7. Decision -- en X.13, le titre porte le dossier ouvert et (vX.13), pas Papyrus ni (vX.12) en dur")
def cas7():
    t = lire(PAGE)
    pages = {"SKILL.md": t}
    pages.update({n: lire(os.path.join(REFERENCE, n)) for n in os.listdir(REFERENCE) if n.endswith(".md")})
    anciens = [n for n, p in pages.items() if "(vX.12)" in p]
    assert not anciens, "titre X.12 attendu dans un skill X.13 : %s" % ", ".join(sorted(anciens))
    assert "`Divalto infinity - {Dossier} (vX.13)`" in t, "le titre de la page d'accueil X.13 n'est pas ecrit"
    # Papyrus est le dossier de DEMONSTRATION : jamais une constante du titre, seulement un exemple.
    for nom, p in pages.items():
        for m in re.finditer(r"papyrus", p, re.I):
            assert "dossier de demonstration" in p[m.start():m.start() + 60].replace("\n", " "), \
                "%s : Papyrus cite sans dire que c'est le dossier de demonstration" % nom
        # Une page de reference se lit seule : toute page qui emploie {Dossier} le definit.
        if "{Dossier}" in p:
            assert "`{Dossier}` est le nom du dossier ouvert" in p, "%s : {Dossier} employe sans definition" % nom
    assert "{Dossier}" in t, "SKILL.md n'emploie plus {Dossier}"
    # Le titre d'un zoom est DEDUIT de celui de l'accueil (le seul releve) : la
    # page doit le dire, sans quoi ce cas protegerait une deduction comme un fait verifie.
    for nom in ("SKILL.md", "zoom-patterns.md"):
        ligne = [l for l in pages[nom].replace("\n", " ").split("{Dossier} (vX.13) - {Mode}")[1:2]]
        assert ligne, "%s : le format du titre d'un zoom n'est pas celui de X.13" % nom
        assert re.match(r"[^`]*`[^(]{0,40}\(deduit du titre de\s+la page d'accueil X\.13, non verifie\)",
                        ligne[0]), "%s : le titre d'un zoom est ecrit comme un fait verifie" % nom
    return "page d'accueil et zooms en {Dossier} (vX.13), Papyrus seulement en exemple"


@cas("8. Decision -- la connexion ERP passe par la page de connexion, avec le compte Windows")
def cas8():
    t = lire(PAGE)
    debut = t.index("## 3. Connexion a l'ERP")
    etape4 = re.search(r"^4\. .*$", t[debut:], re.M)
    assert etape4 and "compte Windows" in etape4.group(0), \
        "l'etape de saisie des identifiants ne dit pas qu'il s'agit du compte Windows"
    bloc = sous_section(section1(t), "Client web : le service repond-il ?")
    puce = bloc[bloc.index("`authentification` : le serveur"):]
    puce = puce[:puce.index("\n  - ")]
    assert re.search(r"connexion\s+normale\s+passe\s+par\s+cette\s+page", puce) and "compte Windows" in puce, \
        "la puce `authentification` ne dit pas que la connexion normale passe par la page de connexion"
    aide = lire(os.path.join(SKILL, "scripts", "verifier_service_web.py")).split('"""')[1]
    assert re.search(r"connexion normale passe\s+par\s+cette page", aide) and "compte Windows" in aide, \
        "l'aide du script ne dit pas que la connexion normale passe par la page de connexion"
    return "etape 4, puce `authentification` et aide du script"


# --------------------------------------------------------------------------

def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    for titre, fn in CAS:
        try:
            note = fn()
            print("  OK   %s" % titre)
            if note:
                print("         -> %s" % note)
        except AssertionError as e:
            echecs.append(titre)
            print("  ECHEC %s" % titre)
            print("         %s" % str(e)[:400])
        except Exception as e:
            echecs.append(titre)
            print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:300]))
    print()
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        for t in echecs:
            print("  - %s" % t)
        sys.exit(1)
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))


if __name__ == "__main__":
    main()
