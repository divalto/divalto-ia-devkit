# -*- coding: utf-8 -*-
"""Execute un fichier de requetes Cypher (scan.py, catalogue.py) directement sur diva-mcp.

  py interroger_mcp.py --requetes <travail>/requetes_mcp.json --version X.13 --out <travail>/mcp
                       [--mcp-json <chemin du .mcp.json du plugin>]

Chaque entree {"fichier", "cypher"} est envoyee a l'outil query_cypher de diva-mcp pour la version
donnee ; la reponse JSON est ecrite telle quelle dans <out>/<fichier>, ou catalogue.py la lit.

Connexion : l'URL et la cle (en-tete X-Api-Key) sont lues dans le .mcp.json du plugin divalto-devkit,
celui que le skill configuring-diva-mcp renseigne. La cle n'est jamais affichee.

La version n'a pas de valeur par defaut : elle doit avoir ete validee par l'utilisateur avant l'appel.

Sortie JSON sur stdout. Exit 0 succes, 1 echec (connexion, cle refusee, requete en erreur), 2 usage.
"""
import argparse
import glob
import json
import os
import re
import sys
import urllib.error
import urllib.request

PROTOCOLE = "2025-03-26"
DELAI = 120


def _cle_version(nom):
    return [(0, int(x)) if x.isdigit() else (1, x) for x in re.split(r"[._-]", nom)]


def trouver_mcp_json(explicite=None):
    """Chemin du .mcp.json du plugin qui declare diva-mcp avec une cle, ou None."""
    if explicite:
        return explicite
    home = os.path.expanduser("~")
    cand = []
    if os.environ.get("CLAUDE_PLUGIN_ROOT"):
        cand.append(os.path.join(os.environ["CLAUDE_PLUGIN_ROOT"], ".mcp.json"))
    for base in (os.path.join(home, ".claude", "plugins"), os.path.join(home, ".config", "claude", "plugins")):
        cache = sorted(glob.glob(os.path.join(base, "cache", "*", "divalto-devkit", "*", ".mcp.json")),
                       key=lambda p: _cle_version(os.path.basename(os.path.dirname(p))), reverse=True)
        cand += cache + glob.glob(os.path.join(base, "marketplaces", "*", "plugins", "divalto-devkit", ".mcp.json"))
    for p in cand:
        try:
            if lire_config(p)[1]:
                return p
        except (OSError, ValueError, KeyError):
            continue
    return None


def lire_config(chemin):
    """(url, en-tetes) de diva-mcp dans un .mcp.json (forme plugin ou mcpServers)."""
    d = json.load(open(chemin, encoding="utf-8-sig"))
    s = d.get("diva-mcp") or d.get("mcpServers", {}).get("diva-mcp")
    if not s or not s.get("url"):
        raise KeyError("diva-mcp absent de %s" % chemin)
    return s["url"], dict(s.get("headers") or {})


class Erreur(Exception):
    pass


class Client:
    """Client MCP minimal, transport HTTP (reponse JSON ou flux SSE)."""

    def __init__(self, url, entetes):
        self.url, self.entetes, self.session, self.n = url, entetes, None, 0

    def _post(self, corps, notification=False):
        h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        h.update(self.entetes)
        if self.session:
            h["Mcp-Session-Id"] = self.session
        req = urllib.request.Request(self.url, data=json.dumps(corps).encode("utf-8"), headers=h, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=DELAI) as r:
                self.session = r.headers.get("Mcp-Session-Id") or self.session
                brut = r.read().decode("utf-8", errors="replace")
                ctype = r.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise Erreur("cle refusee par diva-mcp (HTTP %d) : relancer le skill configuring-diva-mcp" % e.code)
            raise Erreur("diva-mcp a repondu HTTP %d" % e.code)
        except (urllib.error.URLError, OSError) as e:
            raise Erreur("diva-mcp injoignable : %s" % getattr(e, "reason", e))
        if notification:
            return None
        if "text/event-stream" in ctype:
            msgs = [json.loads(l[5:].strip()) for l in brut.splitlines() if l.startswith("data:") and l[5:].strip()]
            msgs = [m for m in msgs if m.get("id") == corps.get("id")] or msgs
            if not msgs:
                raise Erreur("reponse SSE vide")
            rep = msgs[-1]
        else:
            rep = json.loads(brut)
        if "error" in rep:
            raise Erreur("diva-mcp : %s" % rep["error"].get("message", rep["error"]))
        return rep.get("result")

    def appel(self, methode, params=None):
        self.n += 1
        return self._post({"jsonrpc": "2.0", "id": self.n, "method": methode, "params": params or {}})

    def ouvrir(self):
        self.appel("initialize", {"protocolVersion": PROTOCOLE, "capabilities": {},
                                  "clientInfo": {"name": "converting-diva-lectures", "version": "1"}})
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"}, notification=True)

    def cypher(self, requete, version):
        r = self.appel("tools/call", {"name": "query_cypher", "arguments": {"query": requete, "version": version}})
        texte = "".join(c.get("text", "") for c in (r or {}).get("content", []) if c.get("type") == "text")
        if (r or {}).get("isError"):
            raise Erreur("query_cypher en erreur : %s" % texte[:300])
        try:
            return json.loads(texte)
        except ValueError:
            raise Erreur("reponse de query_cypher illisible : %s" % texte[:300])


def masquer(texte, entetes):
    for v in entetes.values():
        if v:
            texte = texte.replace(v, "***")
    return texte


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--requetes", required=True, help="fichier de requetes (requetes_mcp.json, requetes_phase2.json...)")
    ap.add_argument("--version", required=True, help="version ERP interrogee, validee par l'utilisateur (ex. X.13)")
    ap.add_argument("--out", required=True, help="dossier ou ecrire les reponses")
    ap.add_argument("--mcp-json", help="chemin du .mcp.json du plugin (sinon recherche dans l'installation)")
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if not re.fullmatch(r"X\.\d+|\d+\.\d+[a-z]?", a.version):
        ap.error("version inattendue : %s" % a.version)
    requetes = json.load(open(a.requetes, encoding="utf-8"))
    chemin = trouver_mcp_json(a.mcp_json)
    if not chemin:
        print(json.dumps({"status": "erreur", "message": "aucun .mcp.json du plugin avec une cle diva-mcp : "
                          "lancer le skill configuring-diva-mcp, ou passer --mcp-json"}, ensure_ascii=False))
        return 1
    url, entetes = lire_config(chemin)
    os.makedirs(a.out, exist_ok=True)
    client, faits, lignes = Client(url, entetes), [], 0
    try:
        client.ouvrir()
        for q in requetes:
            rep = client.cypher(q["cypher"], a.version)
            json.dump(rep, open(os.path.join(a.out, q["fichier"]), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            faits.append(q["fichier"])
            lignes += len(rep) if isinstance(rep, list) else 1
    except Erreur as e:
        print(json.dumps({"status": "erreur", "message": masquer(str(e), entetes), "faits": faits}, ensure_ascii=False))
        return 1
    print(json.dumps({"status": "ok", "version": a.version, "serveur": url, "requetes": len(faits),
                      "lignes": lignes, "out": a.out}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
