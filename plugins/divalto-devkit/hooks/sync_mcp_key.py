#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Hook SessionStart : reprend la cle API diva-mcp de la version precedente du plugin.

LE DEFAUT
---------
Les skills installes par la marketplace vivent dans un repertoire VERSIONNE :

    ~/.claude/plugins/cache/<marketplace>/<plugin>/<version>/.mcp.json

La cle API saisie par le collaborateur est ecrite dans ce fichier. Une mise a jour cree
un NOUVEAU repertoire de version, qui recoit le `.mcp.json` du modele livre : la cle n'y
est pas. Le MCP cesse de repondre, et rien ne le signale.

CE QUE FAIT CE HOOK
-------------------
Au demarrage de session, si le `.mcp.json` de la version courante ne porte pas de cle, il
la reprend dans le repertoire de la version precedente -- la plus recente qui en ait une --
et l'ecrit. Rien d'autre. Le collaborateur n'a aucune manip a faire.

POURQUOI CA MARCHE
------------------
Claude Code **conserve les repertoires de version cote a cote**. Mesure par une vraie
mise a jour (`claude plugin update divalto-devkit@divalto`, 0.0.2 -> 0.1.1) : `0.0.2/`
reste en place avec son en-tete intact, `0.1.1/` arrive avec le modele livre.

POURQUOI L'EN-TETE ET PAS LE FICHIER ENTIER
-------------------------------------------
Recopier tout l'ancien `.mcp.json` ecraserait ce que la nouvelle version apporte -- une
URL changee, un serveur ajoute. On ne reprend donc que ce que le collaborateur a saisi :
la valeur de `X-Api-Key`.

OU IL REFUSE DE CHERCHER
------------------------
**Uniquement** sous `plugins/cache/<marketplace>/<plugin>/<version>/`. Ailleurs -- par
exemple sous `plugins/marketplaces/<owner>/plugins/<plugin>/`, qui est aussi un
emplacement d'installation reel -- les repertoires freres sont d'AUTRES PLUGINS, pas
d'autres versions : y prendre une cle ecrirait un secret etranger dans la configuration.
Garde : cas 12 de la suite du hook.

CE QU'IL NE FAIT JAMAIS
-----------------------
Rien qui demande une action, aucune ecriture dans le registre, aucune copie du secret
ailleurs sur le disque, et aucun affichage de la cle -- ce qu'il imprime part dans le
contexte de Claude. Il ne laisse jamais de fichier temporaire derriere lui, meme quand
l'ecriture echoue : ce fichier porterait la cle en clair.

Il ne fait pas echouer une session : toute erreur est avalee et rendue en code 0. Un
demarrage casse par un hook couterait plus cher que le defaut qu'il repare. Il ne lit pas
non plus son entree standard -- il n'en a pas besoin, et une lecture bloquante hors de
Claude Code gelerait la commande.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

SERVEUR = "diva-mcp"
ENTETE = "X-Api-Key"

# Deux sessions qui demarrent ensemble se disputent la cible : sur Windows,
# `os.replace` rend PermissionError tant qu'un autre processus la tient ouverte.
ESSAIS_ECRITURE = 5
ATTENTE_ENTRE_ESSAIS = 0.05      # secondes, croissante


def _version_key(nom: str):
    """Cle de tri d'un nom de repertoire de version.

    Deux pieges, tous deux mesures :
      - `'0.0.10'` doit passer APRES `'0.0.2'` : d'ou la comparaison par entiers ;
      - un nom NON numerique (`backup`, `0.0.11-beta`) ne doit pas passer devant une
        vraie version. Il est donc classe dans un rang inferieur, pas superieur.
    `int()` est protege : `'²'.isdigit()` est vrai et `int('²')` leve.
    """
    numerique, parts = True, []
    for chunk in re.split(r"[._-]", nom):
        try:
            parts.append(int(chunk))
        except ValueError:
            numerique = False
            break
    return (1, parts) if numerique and parts else (0, [])


def versions_precedentes(ici: Path):
    """Rend (`.mcp.json` courant, autres versions) -- ou (None, []) hors du cache versionne.

    Tout se deduit du chemin de ce fichier :
        <...>/plugins/cache/<marketplace>/<plugin>/<version>/hooks/sync_mcp_key.py
    La forme est VERIFIEE : ailleurs, les repertoires freres ne sont pas des versions.
    """
    courante = ici.parents[1]
    dossier_plugin = courante.parent
    try:
        cache, plugins = courante.parents[2], courante.parents[3]
    except IndexError:
        return None, []
    if cache.name != "cache" or plugins.name != "plugins":
        return None, []

    autres = []
    try:
        for d in dossier_plugin.iterdir():
            if d.is_dir() and d != courante and (d / ".mcp.json").is_file():
                autres.append(d)
    except OSError:
        return courante / ".mcp.json", []
    autres.sort(key=lambda d: _version_key(d.name), reverse=True)
    return courante / ".mcp.json", autres


def _charger(p: Path):
    """Lit un JSON, ou None. `utf-8-sig` : PowerShell 5.1 pose un BOM, mesure sur poste."""
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception:            # noqa: BLE001 -- un voisin abime ne doit RIEN interrompre
        return None
    return data if isinstance(data, dict) else None


def cle_du_mcp(p: Path):
    """Rend la cle portee par un `.mcp.json`, ou None.

    Ne leve jamais : un seul voisin corrompu interromprait sinon toute la recherche, et
    la cle ne serait jamais reprise -- en silence. Garde : cas 9 de la suite du hook.
    Le placeholder du modele n'est pas une cle.
    """
    data = _charger(p)
    if data is None:
        return None
    bloc = data.get("mcpServers") if isinstance(data.get("mcpServers"), dict) else data
    serveur = bloc.get(SERVEUR) if isinstance(bloc, dict) else None
    if not isinstance(serveur, dict):
        return None
    entetes = serveur.get("headers")
    if not isinstance(entetes, dict):
        return None
    valeur = entetes.get(ENTETE)
    if not isinstance(valeur, str):
        return None
    valeur = valeur.strip()
    if not valeur or valeur.startswith("${"):
        return None
    return valeur


def ecrire_cle(p: Path, cle: str):
    """Ecrit l'en-tete atomiquement. Rend None si ecrit, sinon la raison de l'echec.

    Le fichier temporaire porte la cle en clair : il est supprime quoi qu'il arrive.
    Sans ce nettoyage, un `os.replace` refuse (cible en lecture seule, fichier tenu
    ouvert par un antivirus) laissait un second exemplaire du secret sur le disque,
    invisible et jamais nettoye. Garde : cas 10 de la suite du hook.
    """
    data = _charger(p)
    if data is None:
        return "fichier illisible ou JSON invalide"
    bloc = data.get("mcpServers") if isinstance(data.get("mcpServers"), dict) else data
    if not isinstance(bloc, dict) or not isinstance(bloc.get(SERVEUR), dict):
        return "section '%s' absente" % SERVEUR
    serveur = bloc[SERVEUR]
    if not isinstance(serveur.get("headers"), dict):
        serveur["headers"] = {}
    serveur["headers"][ENTETE] = cle

    # Le temporaire porte le PID : deux sessions qui demarrent ensemble ne doivent pas
    # se partager un chemin. Mesure avant correction : le `finally` d'un processus
    # supprimait le temporaire d'un autre, et la cible pouvait DISPARAITRE -- le hook ne
    # la recreant jamais, le partenaire perdait la declaration entiere du serveur.
    tmp = p.with_suffix("%s.%d.tmp" % (p.suffix, os.getpid()))
    contenu = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    derniere = None
    try:
        # Sur Windows, `os.replace` echoue en PermissionError tant qu'un autre processus
        # tient la cible ouverte. Deux sessions qui demarrent ensemble se marchent donc
        # dessus, et l'echec est TRANSITOIRE. Mesure sans ces essais : 73 faux echecs sur
        # 720 lancements simultanes, chacun annoncant au collaborateur une configuration
        # cassee qui ne l'etait pas.
        for essai in range(ESSAIS_ECRITURE):
            try:
                tmp.write_text(contenu, encoding="utf-8")
                os.replace(tmp, p)
                return None
            except OSError as e:
                derniere = e
                if essai + 1 < ESSAIS_ECRITURE:
                    time.sleep(ATTENTE_ENTRE_ESSAIS * (essai + 1))
        return "ecriture refusee (%s)" % derniere.__class__.__name__
    finally:
        try:
            tmp.unlink(missing_ok=True)      # le NOTRE, jamais celui d'un autre
        except OSError:
            pass


def reprendre(ici: Path) -> str:
    """Rend le message a afficher -- chaine vide quand il n'y a rien a dire."""
    mcp, autres = versions_precedentes(ici)
    if mcp is None or not mcp.is_file() or cle_du_mcp(mcp):
        return ""                      # hors cache versionne, pas de fichier, ou deja la

    for precedente in autres:
        cle = cle_du_mcp(precedente / ".mcp.json")
        if not cle:
            continue
        echec = ecrire_cle(mcp, cle)
        if echec and cle_du_mcp(mcp) == cle:
            # Sous lancements simultanes, un processus frere a pu remettre la cle entre
            # notre echec et maintenant. Mesure : 64 faux negatifs sur 400 lancements.
            # Un « n'a pas pu etre remise » part dans le contexte de Claude et fait
            # croire la configuration cassee alors qu'elle est bonne.
            return ""
        if echec:
            # Le hook dont le metier est de signaler la perte doit parler quand il
            # n'arrive pas a la reparer. Sans cela, l'echec est aussi muet que le defaut.
            return ("diva-mcp : la cle API a disparu du fichier de configuration (mise a "
                    "jour du plugin). Elle existe encore dans la version %s, mais n'a pas "
                    "pu etre remise : %s. Relancer le skill configuring-diva-mcp."
                    % (precedente.name, echec))
        return ("diva-mcp : la cle API avait disparu du fichier de configuration (mise a "
                "jour du plugin). Elle a ete reprise de la version %s. Si les outils "
                "diva-mcp ne repondent pas encore, redemarrer Claude Code une fois."
                % precedente.name)
    return ""                          # rien a reprendre : configuring-diva-mcp prend le relais


def main() -> int:
    # Sur Windows la console est en cp1252, et le message porte un NOM DE REPERTOIRE que
    # rien ne garantit ASCII -- un `0.0.²` suffirait a lever UnicodeEncodeError.
    # Signale par le controle d'exposition JSON une fois elargi a tout le livrable.
    try:
        encodage = (sys.stdout.encoding or "").lower()
        if hasattr(sys.stdout, "reconfigure") and encodage != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass

    # L'entree standard n'est pas lue : ce hook n'en a pas besoin, et une lecture
    # bloquante gelerait la commande pour qui la lance a la main hors de Claude Code.
    try:
        message = reprendre(Path(__file__).resolve())
        if message:
            print(message)
    except Exception:                  # noqa: BLE001
        # Un hook de demarrage ne fait jamais echouer une session.
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
