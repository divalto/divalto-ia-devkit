#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""La cle diva-mcp ne doit pas disparaitre a chaque mise a jour du plugin.

Les skills installes par la marketplace vivent dans un repertoire VERSIONNE. Une mise a
jour cree un NOUVEAU repertoire de version portant le modele livre : la cle n'y est pas,
le MCP cesse de repondre, et rien ne le signale.

Le montage livre ne demande **aucune manip au collaborateur**, n'ecrit **rien dans le
registre** et ne recopie le secret **nulle part** : la cle reste dans le `.mcp.json` de la
version courante, et le hook `sync_mcp_key.py` (SessionStart) la reprend dans le
repertoire de la version precedente -- que Claude Code conserve a cote du nouveau.

Ce que ces cas gardent, et pourquoi :

- **Le cycle complet, bout en bout** (cas 3). C'est le seul qui relie l'ecrivain au
  lecteur, et il a trouve un defaut que les cas unitaires ne pouvaient pas voir : une
  version anterieure de ce montage transmettait la cle NUE, donc la premiere mise a jour
  restituait un en-tete ampute de son prefixe `<site>-<env>@`. Chaque fixture ecrite a la
  main partageait l'hypothese fausse -- seul le cycle reel ne la partageait pas.
- **Un modele non renseigne n'est pas une cle** (cas 5). Sans cette distinction, la
  recuperation annoncerait une trouvaille a chaque fois.
- **Rien n'affiche la cle en clair** (cas 4, 6) : ces sorties finissent dans une
  conversation et dans des logs.

Aucune connexion requise : tout se joue en repertoire temporaire.

Lancer :
    py configuring-diva-mcp/tests/test_reprise_cle_mcp.py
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
SCRIPTS = os.path.join(SKILL, "scripts")
PLUGIN = os.path.dirname(os.path.dirname(SKILL))
MODELE = os.path.join(PLUGIN, ".mcp.json")
HOOK = os.path.join(PLUGIN, "hooks", "sync_mcp_key.py")

CLE = "MACLEAPIDETEST987654"
SITE, ENV = "699170", "PROD"
ENTETE_ATTENDU = "%s-%s@%s" % (SITE, ENV, CLE)

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


def poser_version(plugins, version):
    """Deploie le plugin livre dans un repertoire de version, comme le fait la marketplace."""
    v = os.path.join(plugins, "cache", "divalto", "divalto-devkit", version)
    os.makedirs(os.path.join(v, "hooks"), exist_ok=True)
    shutil.copy(MODELE, os.path.join(v, ".mcp.json"))
    shutil.copy(HOOK, os.path.join(v, "hooks", "sync_mcp_key.py"))
    return v


def faux_poste():
    base = tempfile.mkdtemp(prefix="mcp_")
    return base, os.path.join(base, ".claude", "plugins")


def configurer(mcp_path, cle=CLE, backup=False):
    """`backup=False` par defaut pour la plupart des cas ; le cas 2 exerce le mode REEL.

    Mesure : tester la promesse « nulle part ailleurs » uniquement avec `--no-backup`,
    c'est la tester dans la seule configuration ou la copie ne peut pas se produire.
    """
    cmd = [sys.executable, os.path.join(SCRIPTS, "write_credentials.py"),
           "--mcp-path", mcp_path, "--site", SITE, "--env", ENV, "--apikey-stdin"]
    if not backup:
        cmd.append("--no-backup")
    r = subprocess.run(cmd, input=cle.encode("utf-8"), capture_output=True)
    return json.loads(r.stdout.decode("utf-8", "replace")), r.returncode


def hook(v):
    r = subprocess.run([sys.executable, os.path.join(v, "hooks", "sync_mcp_key.py")],
                       input=b"{}", capture_output=True)
    return r.returncode, r.stdout.decode("utf-8", "replace")


def entete(v):
    d = json.loads(io.open(os.path.join(v, ".mcp.json"), encoding="utf-8").read())
    return d["diva-mcp"].get("headers", {}).get("X-Api-Key")


@cas("1. Le modele LIVRE ne porte aucun en-tete d'authentification")
def cas1():
    """Ni cle, ni reference a une variable d'environnement : une URL, rien d'autre."""
    d = json.loads(io.open(MODELE, encoding="utf-8").read())
    diva = d.get("mcpServers", d).get("diva-mcp")
    assert diva, "section diva-mcp absente du modele livre"
    assert "headers" not in diva, "le modele livre porte un bloc headers : %s" % diva
    assert diva.get("url", "").startswith("https://"), "URL perdue : %s" % diva
    return "url seule"


@cas("2. La configuration ecrit la cle dans le fichier, et NULLE PART ailleurs")
def cas2():
    base, plugins = faux_poste()
    v = poser_version(plugins, "0.0.2")
    sortie, code = configurer(os.path.join(v, ".mcp.json"), backup=True)
    assert code == 0, sortie
    assert entete(v) == ENTETE_ATTENDU, "en-tete ecrit : %r" % entete(v)
    # Mode REEL, avec le `.bak` : il n'est cree que s'il n'existe pas encore. Sur une premiere
    # configuration il porte le modele, donc pas de cle ; une ROTATION ne le touche plus (il
    # garde le modele, et l'ancienne cle n'est recopiee nulle part) -- garde par
    # test_sauvegarde_mcp.py.
    # Aucun autre fichier du poste ne doit porter le secret.
    ailleurs = []
    for racine, _, fichiers in os.walk(base):
        for f in fichiers:
            p = os.path.join(racine, f)
            if p == os.path.join(v, ".mcp.json"):
                continue
            try:
                if CLE in io.open(p, encoding="utf-8", errors="ignore").read():
                    ailleurs.append(os.path.relpath(p, base))
            except OSError:
                pass
    assert not ailleurs, "la cle a ete recopiee ailleurs : %s" % ailleurs
    shutil.rmtree(base, ignore_errors=True)
    return "une seule copie, dans le .mcp.json"


@cas("3. CYCLE COMPLET : configuration -> mise a jour -> la cle est reprise a l'IDENTIQUE")
def cas3():
    """Le seul cas qui relie l'ecrivain au lecteur. Il a trouve le defaut que les fixtures
    ecrites a la main ne pouvaient pas voir : un en-tete restitue ampute de
    `<site>-<env>@`."""
    base, plugins = faux_poste()
    v2 = poser_version(plugins, "0.0.2")
    configurer(os.path.join(v2, ".mcp.json"))
    assert entete(v2) == ENTETE_ATTENDU

    v3 = poser_version(plugins, "0.0.3")        # la marketplace deploie la nouvelle version
    assert entete(v3) is None, "la fixture ne simule pas une mise a jour : %r" % entete(v3)

    code, message = hook(v3)
    assert code == 0, message
    assert entete(v3) == ENTETE_ATTENDU, (
        "la cle reprise differe de celle qui avait ete saisie : %r au lieu de %r"
        % (entete(v3), ENTETE_ATTENDU))
    assert message.strip(), "la reprise est silencieuse : le collaborateur ne sait pas"
    shutil.rmtree(base, ignore_errors=True)
    return "cle identique apres mise a jour"


@cas("4. La recuperation retrouve une cle, et ne l'affiche jamais en clair")
def cas4():
    base, plugins = faux_poste()
    v2 = poser_version(plugins, "0.0.2")
    configurer(os.path.join(v2, ".mcp.json"))
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "recover_credentials.py"),
                        "--home", base, "--json"], capture_output=True)
    brut = r.stdout.decode("utf-8", "replace")
    d = json.loads(brut)
    assert r.returncode == 0, "une cle existe et le script rend %d" % r.returncode
    assert len(d["avec_cle"]) == 1, "emplacements avec cle : %s" % d["avec_cle"]
    assert d["avec_cle"][0]["site_env"] == "%s-%s" % (SITE, ENV), d["avec_cle"][0]
    assert CLE not in brut, "la cle complete apparait dans le rapport"
    shutil.rmtree(base, ignore_errors=True)
    return "1 emplacement, cle masquee"


@cas("5. Un modele NON renseigne n'est pas pris pour une cle")
def cas5():
    base, plugins = faux_poste()
    poser_version(plugins, "0.0.3")             # modele livre, jamais configure
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "recover_credentials.py"),
                        "--home", base, "--json"], capture_output=True)
    d = json.loads(r.stdout.decode("utf-8", "replace"))
    assert d["avec_cle"] == [], "le placeholder est pris pour une cle : %s" % d["avec_cle"]
    assert r.returncode == 1, "rien n'est trouve et le script rend 0"
    shutil.rmtree(base, ignore_errors=True)
    return "placeholder ignore"


@cas("6. Aucune sortie n'affiche la cle en clair")
def cas6():
    base, plugins = faux_poste()
    v2 = poser_version(plugins, "0.0.2")
    sortie, _ = configurer(os.path.join(v2, ".mcp.json"))
    v3 = poser_version(plugins, "0.0.3")
    _, message = hook(v3)
    for quoi, texte in (("write_credentials", json.dumps(sortie, ensure_ascii=False)),
                        ("hook SessionStart", message)):
        assert CLE not in texte, "%s affiche la cle : %r" % (quoi, texte[:150])
    shutil.rmtree(base, ignore_errors=True)
    return "2 sorties sans secret"


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = 0
    for titre, fn in CAS:
        try:
            note = fn()
            print("  OK    %-72s %s" % (titre[:72], note or ""))
        except AssertionError as e:
            echecs += 1
            print("  ECHEC %-72s %s" % (titre[:72], e))
        except Exception as e:  # noqa: BLE001
            echecs += 1
            print("  ERR   %-72s %s: %s" % (titre[:72], type(e).__name__, e))
    print("\n  BILAN : %d/%d cas OK" % (len(CAS) - echecs, len(CAS)))
    return 1 if echecs else 0


if __name__ == "__main__":
    raise SystemExit(main())
