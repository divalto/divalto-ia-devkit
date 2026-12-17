#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Retrouve une cle API diva-mcp deja saisie, avant d'en redemander une.

POURQUOI CE SCRIPT EXISTE
-------------------------
Une mise a jour du plugin restaure `.mcp.json` au modele livre : le bloc
`headers` saisi par le partenaire disparait, et le MCP cesse de repondre sans
qu'aucun message ne le dise. Le reflexe -- relancer la configuration -- fait
ressaisir une cle que le partenaire n'a pas forcement sous la main.

Or l'install marketplace est **versionnee** :

    ~/.claude/plugins/cache/<owner>/divalto-devkit/<version>/.mcp.json

La version precedente peut encore etre sur le disque avec sa cle intacte. Ce
script les liste toutes et dit lesquelles en portent une, pour proposer la
reprise plutot que la ressaisie.

QUAND IL NE TROUVE RIEN
-----------------------
Il le dit, au lieu de laisser chercher. C'est alors au skill `configuring-diva-mcp` de
redemander la cle. En usage normal ce script ne sert plus : le hook `sync_mcp_key.py`
reprend la cle au demarrage de session. Il reste pour verifier a la main quand le MCP ne
repond pas, et pour un poste venant d'une version anterieure a ce hook.

La cle n'est jamais affichee en clair : seul un masque l'est.

Usage :
    py recover_credentials.py [--home <chemin>] [--json]

Sortie JSON sur stdout. Exit 0 si au moins une cle est retrouvee, 1 sinon,
2 sur erreur d'usage.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path


def _version_key(name: str):
    """Cle de tri d'un nom de repertoire de version ('0.0.10' > '0.0.2')."""
    parts = []
    for chunk in re.split(r"[._-]", name):
        parts.append((0, int(chunk)) if chunk.isdigit() else (1, chunk))
    return parts


def masque(cle: str) -> str:
    """Rend la cle reconnaissable sans la divulguer."""
    if not cle:
        return ""
    if len(cle) <= 8:
        return cle[0] + "*" * (len(cle) - 1)
    return "%s...%s (%d caracteres)" % (cle[:4], cle[-2:], len(cle))


def emplacements(home: Path) -> list:
    """Tous les `.mcp.json` du plugin, versions du cache comprises, recent d'abord."""
    trouves = []
    for base in (home / ".claude" / "plugins", home / ".config" / "claude" / "plugins"):
        if not base.is_dir():
            continue
        cache = base / "cache"
        if cache.is_dir():
            for p in sorted(cache.glob("*/divalto-devkit/*/.mcp.json"),
                            key=lambda q: _version_key(q.parent.name), reverse=True):
                trouves.append((p, "cache %s, version %s"
                                % (p.parent.parent.parent.name, p.parent.name)))
        marches = base / "marketplaces"
        if marches.is_dir():
            for p in sorted(marches.glob("*/plugins/divalto-devkit/.mcp.json")):
                trouves.append((p, "source marketplace %s"
                                % p.parent.parent.parent.name))
    return trouves


def cle_du_fichier(p: Path):
    """Rend (cle, erreur). La cle est None si le fichier n'en porte pas."""
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        return None, str(e)
    bloc = data.get("mcpServers", data)
    diva = bloc.get("diva-mcp") if isinstance(bloc, dict) else None
    if not isinstance(diva, dict):
        return None, None
    entetes = diva.get("headers")
    if not isinstance(entetes, dict):
        return None, None
    valeur = entetes.get("X-Api-Key")
    if not valeur:
        return None, None
    # Un modele non renseigne porte le placeholder : ce n'est pas une cle.
    if valeur.strip().startswith("${"):
        return None, None
    return valeur, None


def auditer(home: Path) -> dict:
    lieux = emplacements(home)
    avec, sans, illisibles = [], [], []
    for p, quoi in lieux:
        cle, err = cle_du_fichier(p)
        entree = {"chemin": str(p), "emplacement": quoi}
        if err:
            illisibles.append(dict(entree, erreur=err))
        elif cle:
            # La cle complete n'est JAMAIS rendue : ce rapport peut finir dans un log.
            site_env = cle.split("@")[0] if "@" in cle else ""
            avec.append(dict(entree, apercu=masque(cle), site_env=site_env))
        else:
            sans.append(entree)
    return {
        "emplacements_examines": len(lieux),
        "avec_cle": avec,
        "sans_cle": sans,
        "illisibles": illisibles,
    }


def rapporter(r: dict) -> None:
    print("cles diva-mcp retrouvables -- %d emplacement(s) examine(s)"
          % r["emplacements_examines"])
    if r["avec_cle"]:
        print("\n  CLE(S) RETROUVEE(S) -- reprendre plutot que ressaisir :")
        for e in r["avec_cle"]:
            print("    %s" % e["emplacement"])
            print("      %s" % e["chemin"])
            print("      site-env : %s   cle : %s"
                  % (e["site_env"] or "(non lisible)", e["apercu"]))
    else:
        print("\n  Aucune cle retrouvee.")
        if r["emplacements_examines"] <= 1:
            print("    Un seul emplacement existe : il n'y a rien a reprendre.")
        print("    Il faudra la redemander au partenaire, via le skill")
        print("    configuring-diva-mcp. Une fois saisie, le hook sync_mcp_key.py la")
        print("    reprendra tout seul aux mises a jour suivantes.")
    for e in r["illisibles"]:
        print("    ILLISIBLE %s : %s" % (e["chemin"], e["erreur"]))


def main() -> int:
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(
        description="Retrouve une cle API diva-mcp deja saisie dans une autre version "
                    "du plugin, avant d'en redemander une.")
    p.add_argument("--home", help="Repertoire personnel a explorer (defaut : celui de "
                                  "l'utilisateur courant)")
    p.add_argument("--json", action="store_true", help="Sortie machine")
    a = p.parse_args()

    home = Path(a.home) if a.home else Path.home()
    if not home.is_dir():
        print(json.dumps({"erreur": "repertoire introuvable : %s" % home},
                         ensure_ascii=False))
        return 2
    r = auditer(home)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        rapporter(r)
    return 0 if r["avec_cle"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
