#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""La cle API diva-mcp survit-elle a une mise a jour du plugin ?

Les skills installes par la marketplace vivent dans un repertoire VERSIONNE. Une mise a
jour cree un NOUVEAU repertoire de version, portant le `.mcp.json` du modele livre : la
cle saisie par le collaborateur n'y est pas, le MCP cesse de repondre, et rien ne le dit.

Le hook `sync_mcp_key.py` la reprend dans le repertoire de la version precedente, au
demarrage de session, sans rien demander. Ces cas rejouent l'arborescence REELLE :

    <...>/plugins/cache/<marketplace>/<plugin>/<version>/.mcp.json

**Cela marche parce que Claude Code conserve les repertoires de version cote a cote** --
mesure par une vraie mise a jour (0.0.2 -> 0.1.1) : l'ancien reste en place, avec sa cle.

CE QUE CES CAS GARDENT, ET POURQUOI
-----------------------------------
Chaque cas ci-dessous porte le defaut qu'il ferme.

- **Le placeholder n'est pas une cle** (cas 4). L'ancienne version de ce cas restait
  VERTE quand on retirait la regle : ses deux temoins portaient le placeholder des deux
  cotes, donc « le reprendre comme cle » reecrivait la meme valeur et l'assertion ne
  pouvait pas echouer. Le cas oppose desormais un voisin au placeholder a un voisin
  portant une vraie cle.
- **On compare les OCTETS** (cas 2). Comparer le texte laissait passer une reecriture qui
  ne changeait que les fins de ligne.
- **Un voisin corrompu ne doit pas interrompre la recherche** (cas 9). Un `.mcp.json`
  dont la racine est une liste levait `AttributeError`, la boucle etait abandonnee et la
  cle jamais reprise -- en silence.
- **Aucun fichier temporaire ne survit a un echec** (cas 10). Il portait la cle en clair :
  un second exemplaire du secret, invisible et jamais nettoye.
- **Un echec de reparation se DIT** (cas 10). Le hook dont le metier est de signaler la
  perte se taisait quand il n'arrivait pas a la reparer.
- **Le tri ne se laisse pas depasser par un nom non numerique** (cas 11). Un repertoire
  `backup/` battait `0.0.10`, et `'0.0.²'` faisait lever la cle de tri.
- **Hors du cache versionne, il ne cherche RIEN** (cas 12). Ailleurs -- sous
  `plugins/marketplaces/<owner>/plugins/<plugin>/`, un emplacement d'installation reel --
  les repertoires freres sont d'AUTRES PLUGINS : le hook y empruntait une cle etrangere.
- **Un BOM ne rend pas le fichier invisible** (cas 13). PowerShell 5.1 en pose un.

Aucun poste configure requis : tout se joue en repertoire temporaire.

Lancer :
    py hooks/tests/test_sync_mcp_key.py
"""
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
HOOKS = os.path.dirname(HERE)
HOOK = os.path.join(HOOKS, "sync_mcp_key.py")
MODELE_LIVRE = os.path.join(os.path.dirname(HOOKS), ".mcp.json")
DECLARATION = os.path.join(HOOKS, "hooks.json")

CLE = "699170-PROD@UNECLEDETEST1234"
AUTRE = "699170-TEST@AUTRECLEDETEST99"
PLACEHOLDER = "${DIVA_MCP_API_KEY}"

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def mcp(cle=None, url="https://mcp-diva-partner.example/"):
    d = {"diva-mcp": {"type": "http", "url": url}}
    if cle is not None:
        d["diva-mcp"]["headers"] = {"X-Api-Key": cle}
    return json.dumps(d, indent=2) + "\n"


def arbre(versions, disposition="cache"):
    """Fabrique l'arborescence. `disposition` : 'cache' (versionnee) ou 'marketplace'.

    Rend (base, racine des versions, {version: chemin du .mcp.json}).
    """
    base = tempfile.mkdtemp(prefix="mcpsync_")
    if disposition == "cache":
        racine = os.path.join(base, ".claude", "plugins", "cache", "divalto",
                              "divalto-devkit")
    else:
        # Emplacement d'installation reel ou les freres sont d'AUTRES PLUGINS.
        racine = os.path.join(base, ".claude", "plugins", "marketplaces", "divalto",
                              "plugins")
    fichiers = {}
    for nom, contenu in versions.items():
        v = os.path.join(racine, nom)
        os.makedirs(os.path.join(v, "hooks"))
        shutil.copy(HOOK, os.path.join(v, "hooks", "sync_mcp_key.py"))
        if contenu is not None:
            p = os.path.join(v, ".mcp.json")
            if isinstance(contenu, bytes):
                open(p, "wb").write(contenu)
            else:
                io.open(p, "w", encoding="utf-8", newline="\n").write(contenu)
            fichiers[nom] = p
    return base, racine, fichiers


def lancer(racine, version):
    hook = os.path.join(racine, version, "hooks", "sync_mcp_key.py")
    r = subprocess.run([sys.executable, hook], input=b"{}", capture_output=True)
    return r.returncode, r.stdout.decode("utf-8", "replace")


def cle_de(chemin):
    d = json.loads(io.open(chemin, encoding="utf-8-sig").read())
    return d["diva-mcp"].get("headers", {}).get("X-Api-Key")


def temporaires(racine):
    return [os.path.join(r, f) for r, _, fs in os.walk(racine)
            for f in fs if f.endswith(".tmp")]


@cas("1. Apres une mise a jour, la cle est reprise dans la version precedente")
def cas1():
    base, racine, f = arbre({"0.0.2": mcp(CLE), "0.0.3": mcp(PLACEHOLDER)})
    code, sortie = lancer(racine, "0.0.3")
    assert code == 0, sortie
    assert cle_de(f["0.0.3"]) == CLE, "cle non reprise : %r" % cle_de(f["0.0.3"])
    assert "0.0.2" in sortie, "la provenance n'est pas dite : %r" % sortie
    assert not temporaires(racine), "fichier temporaire laisse : %s" % temporaires(racine)
    shutil.rmtree(base, ignore_errors=True)
    return "reprise de 0.0.2"


@cas("2. La cle est deja la : le fichier n'est pas reecrit -- compare aux OCTETS")
def cas2():
    """Comparer le TEXTE laissait passer une reecriture qui ne changeait que les fins de
    ligne. On compare donc les octets, et le mtime."""
    base, racine, f = arbre({"0.0.2": mcp(AUTRE), "0.0.3": mcp(CLE)})
    avant = io.open(f["0.0.3"], "rb").read()
    mtime = os.path.getmtime(f["0.0.3"])
    code, sortie = lancer(racine, "0.0.3")
    assert code == 0, sortie
    assert io.open(f["0.0.3"], "rb").read() == avant, "le fichier a ete reecrit"
    assert os.path.getmtime(f["0.0.3"]) == mtime, "le fichier a ete touche"
    assert sortie.strip() == "", "le hook parle pour ne rien dire : %r" % sortie
    shutil.rmtree(base, ignore_errors=True)
    return "octets et mtime inchanges"


@cas("3. Entre plusieurs versions, la PLUS RECENTE qui porte une cle gagne")
def cas3():
    """Trier les noms de repertoire en texte mettrait `0.0.10` avant `0.0.2`."""
    base, racine, f = arbre({"0.0.2": mcp("699170-PROD@VIEILLE"),
                             "0.0.10": mcp("699170-PROD@RECENTE"),
                             "0.0.11": mcp(PLACEHOLDER)})
    code, sortie = lancer(racine, "0.0.11")
    assert code == 0, sortie
    assert cle_de(f["0.0.11"]) == "699170-PROD@RECENTE", \
        "mauvaise version reprise : %r" % cle_de(f["0.0.11"])
    assert "0.0.10" in sortie, sortie
    shutil.rmtree(base, ignore_errors=True)
    return "0.0.10 retenue, pas 0.0.2"


@cas("4. Le placeholder n'est une cle NI comme source NI comme cible")
def cas4():
    """L'ancienne version de ce cas restait verte quand on retirait la regle : ses deux
    temoins portaient le placeholder, donc « le reprendre » reecrivait la meme valeur.
    Ici un voisin au placeholder est OPPOSE a un voisin portant une vraie cle."""
    base, racine, f = arbre({"0.0.2": mcp(CLE),            # vraie cle, plus ancienne
                             "0.0.10": mcp(PLACEHOLDER),   # placeholder, plus recente
                             "0.0.11": mcp(PLACEHOLDER)})  # cible
    code, sortie = lancer(racine, "0.0.11")
    assert code == 0, sortie
    assert cle_de(f["0.0.11"]) == CLE, (
        "le placeholder a ete pris pour une cle : la cible porte %r"
        % cle_de(f["0.0.11"]))
    assert "0.0.2" in sortie, "la reprise ne vient pas de la version a vraie cle : %r" % sortie
    shutil.rmtree(base, ignore_errors=True)
    return "placeholder saute des deux cotes"


@cas("14. Le modele LIVRE ne porte AUCUN en-tete d'authentification")
def cas14():
    """Claim distinct de celui du cas 4 : celui-ci porte sur le FICHIER livre, pas sur le
    comportement du hook. Les melanger rendait le cas 4 sensible a tout et a rien.

    Le modele ne porte aucun bloc `headers` : il a un temps reference une variable
    d'environnement (`${DIVA_MCP_API_KEY}`), conception abandonnee -- Claude Code
    developpe reellement cette reference, donc un poste ayant suivi l'ancienne consigne
    aurait vu sa variable utilisee en silence. Le hook n'en a pas besoin : il cree le
    bloc quand il est absent."""
    livre = json.loads(io.open(MODELE_LIVRE, encoding="utf-8").read())
    diva = livre["diva-mcp"]
    assert "headers" not in diva, "le modele livre porte un bloc headers : %s" % diva
    assert diva.get("url", "").startswith("https://"), "URL perdue : %s" % diva
    return "url seule, aucun en-tete"


@cas("15. Le hook est declare sur `startup`, pas sur un matcher invente")
def cas15():
    """Claim sur la DECLARATION, pas sur le code : un hook parfait qui ne se declenche
    jamais ne repare rien.

    `*` avait ete ecrit ici. Ce n'est pas une valeur reconnue -- les matchers de
    `SessionStart` sont `startup`, `resume`, `clear`, `compact`, `fork` -- et rien ne
    l'aurait signale : le hook restait vert, sa suite aussi, l'export aussi. `startup`
    est de surcroit le seul moment utile, une mise a jour du plugin ne pouvant s'etre
    produite qu'entre deux demarrages."""
    d = json.loads(io.open(DECLARATION, encoding="utf-8").read())
    bloc = d.get("hooks", d)
    entrees = bloc.get("SessionStart") or []
    notres = [e for e in entrees
              if any("sync_mcp_key.py" in a
                     for k in e.get("hooks", []) for a in k.get("args", []))]
    assert len(notres) == 1, "declarations du hook : %d" % len(notres)
    m = notres[0].get("matcher")
    assert m == "startup", "matcher = %r, attendu 'startup'" % m
    return "SessionStart/startup"

@cas("5. Aucune version precedente : le hook ne touche a rien")
def cas5():
    base, racine, f = arbre({"0.0.3": mcp(PLACEHOLDER)})
    avant = io.open(f["0.0.3"], "rb").read()
    code, sortie = lancer(racine, "0.0.3")
    assert code == 0, sortie
    assert io.open(f["0.0.3"], "rb").read() == avant, "fichier modifie"
    assert sortie.strip() == "", "le hook parle pour ne rien dire : %r" % sortie
    assert not temporaires(racine), "temporaire cree sans rien a reprendre : %s" % temporaires(racine)
    shutil.rmtree(base, ignore_errors=True)
    return "aucun effet"


@cas("6. Le hook n'affiche jamais la cle -- sa sortie part dans le contexte de Claude")
def cas6():
    base, racine, f = arbre({"0.0.2": mcp(CLE), "0.0.3": mcp(PLACEHOLDER)})
    _, sortie = lancer(racine, "0.0.3")
    assert CLE not in sortie, "la cle est affichee : %r" % sortie
    assert "UNECLEDETEST" not in sortie, "un fragment de cle est affiche : %r" % sortie
    shutil.rmtree(base, ignore_errors=True)
    return "sortie sans secret"


@cas("7. Rien ne fait echouer la session -- y compris une panne interne")
def cas7():
    for quoi, contenu in (("json invalide", "{ ceci n'est pas du json"),
                          ("serveur absent", json.dumps({"autre-chose": {}})),
                          ("racine en liste", "[]"),
                          ("en-tete numerique", json.dumps(
                              {"diva-mcp": {"headers": {"X-Api-Key": 42}}})),
                          ("fichier absent", None)):
        base, racine, _ = arbre({"0.0.2": contenu})
        code, sortie = lancer(racine, "0.0.2")
        assert code == 0, "%s -> code %d (%s)" % (quoi, code, sortie[:120])
        shutil.rmtree(base, ignore_errors=True)

    # Ces entrees sont traitees PROPREMENT : elles ne levent pas, donc elles ne disent
    # rien du filet de derniere ligne. Mesure par mutation : remplacer ce filet par
    # `return 1` laissait le cas VERT. On l'exerce donc directement.
    import importlib.util
    spec = importlib.util.spec_from_file_location("sync_mcp_key", HOOK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    def exploser(_):
        raise RuntimeError("panne simulee au coeur du hook")

    module.reprendre = exploser
    code = module.main()
    assert code == 0, ("le filet de derniere ligne a disparu : une panne interne rend %d "
                       "et casse le demarrage de la session" % code)
    return "5 entrees degradees + le filet, code 0"


@cas("8. On reprend l'EN-TETE, pas le fichier : la nouvelle config est conservee")
def cas8():
    """Recopier l'ancien `.mcp.json` en entier ecraserait ce que la nouvelle version
    apporte."""
    base, racine, f = arbre({"0.0.2": mcp(CLE, url="https://ancienne-url/"),
                             "0.0.3": mcp(PLACEHOLDER, url="https://nouvelle-url/")})
    lancer(racine, "0.0.3")
    d = json.loads(io.open(f["0.0.3"], encoding="utf-8").read())
    assert d["diva-mcp"]["url"] == "https://nouvelle-url/", \
        "l'ancienne configuration a ecrase la nouvelle : %s" % d
    assert d["diva-mcp"]["headers"]["X-Api-Key"] == CLE, d
    assert d["diva-mcp"]["type"] == "http", d
    shutil.rmtree(base, ignore_errors=True)
    return "url de la nouvelle version conservee"


@cas("9. Un voisin CORROMPU n'interrompt pas la recherche")
def cas9():
    """Un `.mcp.json` dont la racine est une liste levait `AttributeError` : la boucle
    etait abandonnee et la cle jamais reprise, en silence. Le cas 7 ne le voyait pas --
    ses temoins n'avaient qu'une seule version, donc aucun voisin a parcourir."""
    base, racine, f = arbre({"0.0.1": mcp(CLE),          # la vraie cle, la plus ancienne
                             "0.0.2": "[]",               # corrompu, plus recent
                             "0.0.3": "{ casse",          # corrompu aussi
                             "0.0.4": mcp(PLACEHOLDER)})  # cible
    code, sortie = lancer(racine, "0.0.4")
    assert code == 0, sortie
    assert cle_de(f["0.0.4"]) == CLE, (
        "la recherche s'est arretee au premier voisin corrompu : cible = %r"
        % cle_de(f["0.0.4"]))
    shutil.rmtree(base, ignore_errors=True)
    return "2 voisins corrompus sautes, cle reprise"


@cas("10. Ecriture impossible : aucun temporaire ne survit, et le hook le DIT")
def cas10():
    """Le fichier temporaire porte la cle en clair. S'il survit a un echec, c'est un
    second exemplaire du secret, invisible et jamais nettoye. Et un hook dont le metier
    est de signaler la perte doit parler quand il n'arrive pas a la reparer."""
    base, racine, f = arbre({"0.0.2": mcp(CLE), "0.0.3": mcp(PLACEHOLDER)})
    cible = f["0.0.3"]
    os.chmod(cible, stat.S_IREAD)
    try:
        code, sortie = lancer(racine, "0.0.3")
        assert code == 0, "un echec d'ecriture casse la session : code %d" % code
        restes = temporaires(racine)
        assert not restes, "temporaire laisse derriere, il porte la cle : %s" % restes
        assert sortie.strip(), "l'echec de reparation est muet"
        # Et il doit dire qu'il a ECHOUE. Mesure par mutation : sans cette assertion, un
        # hook qui annonce la reussite apres un echec d'ecriture laissait le cas VERT.
        assert "n'a pas pu" in sortie, (
            "le hook annonce une reparation qui n'a pas eu lieu : %r" % sortie)
        assert "a ete reprise" not in sortie,             "le hook annonce la reussite alors que l'ecriture a echoue : %r" % sortie
        # La provenance doit y etre AUSSI : sans elle, le collaborateur ne sait pas ou
        # sa cle se trouve encore. Sans cette assertion, un echec qui la tait passait.
        assert "0.0.2" in sortie, "l'echec ne dit pas ou la cle se trouve : %r" % sortie
        assert CLE not in sortie, "la cle est affichee : %r" % sortie
    finally:
        os.chmod(cible, stat.S_IWRITE | stat.S_IREAD)
        shutil.rmtree(base, ignore_errors=True)
    return "aucun temporaire, echec annonce"


@cas("11. Un nom de repertoire non numerique ne depasse pas une vraie version")
def cas11():
    """`backup/` battait `0.0.10`, et `'0.0.²'` faisait LEVER la cle de tri
    (`'²'.isdigit()` est vrai, `int('²')` echoue)."""
    base, racine, f = arbre({"0.0.10": mcp(CLE),
                             "backup": mcp("699170-PROD@PERIMEE"),
                             "0.0.²": mcp("699170-PROD@EXOTIQUE"),
                             "0.0.11": mcp(PLACEHOLDER)})
    code, sortie = lancer(racine, "0.0.11")
    assert code == 0, sortie
    assert cle_de(f["0.0.11"]) == CLE, (
        "un repertoire non numerique a gagne le tri : cible = %r" % cle_de(f["0.0.11"]))
    assert "0.0.10" in sortie, sortie
    shutil.rmtree(base, ignore_errors=True)
    return "0.0.10 gagne contre backup et 0.0.<exposant>"


@cas("12. HORS du cache versionne, le hook ne cherche RIEN")
def cas12():
    """Sous `plugins/marketplaces/<owner>/plugins/`, les repertoires freres sont d'AUTRES
    PLUGINS. Y prendre une cle ecrirait un secret etranger dans la configuration."""
    base, racine, f = arbre({"divalto-devkit": mcp(PLACEHOLDER),
                             "un-autre-plugin": mcp(CLE)},
                            disposition="marketplace")
    avant = io.open(f["divalto-devkit"], "rb").read()
    code, sortie = lancer(racine, "divalto-devkit")
    assert code == 0, sortie
    assert io.open(f["divalto-devkit"], "rb").read() == avant, \
        "une cle etrangere a ete ecrite dans la configuration"
    assert sortie.strip() == "", "le hook parle alors qu'il ne doit rien faire : %r" % sortie
    shutil.rmtree(base, ignore_errors=True)
    return "aucune cle empruntee a un plugin voisin"


@cas("13. Un BOM UTF-8 ne rend pas le fichier invisible")
def cas13():
    """PowerShell 5.1 pose un BOM. Lu en `utf-8` strict, le fichier devenait illisible :
    la cle etait perdue comme source, et la reparation echouait en silence comme cible."""
    base, racine, f = arbre({"0.0.2": ("﻿" + mcp(CLE)).encode("utf-8"),
                             "0.0.3": ("﻿" + mcp(PLACEHOLDER)).encode("utf-8")})
    code, sortie = lancer(racine, "0.0.3")
    assert code == 0, sortie
    assert cle_de(f["0.0.3"]) == CLE, (
        "le BOM rend la cle invisible : cible = %r" % cle_de(f["0.0.3"]))
    shutil.rmtree(base, ignore_errors=True)
    return "BOM lu des deux cotes"


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = 0
    for titre, fn in CAS:
        try:
            note = fn()
            print("  OK    %-70s %s" % (titre[:70], note or ""))
        except AssertionError as e:
            echecs += 1
            print("  ECHEC %-70s %s" % (titre[:70], e))
        except Exception as e:  # noqa: BLE001
            echecs += 1
            print("  ERR   %-70s %s: %s" % (titre[:70], type(e).__name__, e))
    print("\n  BILAN : %d/%d cas OK" % (len(CAS) - echecs, len(CAS)))
    return 1 if echecs else 0


if __name__ == "__main__":
    raise SystemExit(main())
