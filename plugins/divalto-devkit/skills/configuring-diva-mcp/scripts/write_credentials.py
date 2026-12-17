"""
Patche un `.mcp.json` pour injecter le header X-Api-Key dans la config de diva-mcp.

Construit le header au format documente :

    X-Api-Key: <site>-<env>@<apikey>

Atomic write : ecrit dans un fichier `.tmp` adjacent puis rename. Backup `.bak` cree
avant ecriture, seulement s'il n'existait pas deja : un `.bak` present (celui d'une
configuration precedente, ou une copie faite a la main) n'est jamais touche.

Sortie JSON sur stdout :

    {
      "status":   "ok" | "error",
      "mcp_path": "<chemin>",
      "backup":   "<chemin .bak>" | null,      cree par CET appel : le .mcp.json d'avant
      "backup_preexistant": "<chemin .bak>" | null,
                  existait deja, pas touche : il ne porte PAS l'etat d'avant cet appel
      "header":   "X-Api-Key: <site>-<env>@<masque>",
      "error":    "<message si status=error>"
    }

L'apikey est **masquee** dans la sortie (10 premiers chars + "..." + 4 derniers) pour
ne pas la logger en clair. Le fichier `.mcp.json` lui contient la cle complete.

Exit codes : 0 succes, 1 erreur applicative, 2 erreur d'usage.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path


def mask_apikey(apikey: str) -> str:
    if len(apikey) <= 14:
        return "*" * len(apikey)
    return f"{apikey[:10]}...{apikey[-4:]}"


def validate_inputs(site: str, env: str, apikey: str) -> str | None:
    """Renvoie un message d'erreur si validation echoue, None sinon."""
    if not site or not re.match(r"^[A-Za-z0-9_-]+$", site):
        return f"site invalide : '{site}'. Attendu : alphanumerique / tirets / underscores."
    if not env or not re.match(r"^[A-Za-z0-9_-]+$", env):
        return f"env invalide : '{env}'. Attendu : alphanumerique / tirets / underscores."
    if not apikey or len(apikey) < 8:
        return f"apikey invalide : longueur {len(apikey)}. Attendu : >= 8 caracteres."
    return None


def patch_mcp_json(mcp_path: Path, site: str, env: str, apikey: str) -> dict:
    """Patche le .mcp.json en injectant le bloc headers dans la config diva-mcp.

    Supporte les deux formats Claude Code :
      - Plugin root (sans wrapper) : { "diva-mcp": {...} }
      - Project scope (avec wrapper mcpServers) : { "mcpServers": { "diva-mcp": {...} } }

    Le plugin marketplace utilise le format sans wrapper (cf. doc plugins).
    """
    text = mcp_path.read_text(encoding="utf-8")
    data = json.loads(text)

    # Determine le format
    if "mcpServers" in data and isinstance(data["mcpServers"], dict):
        servers = data["mcpServers"]
        format_used = "wrapped"
    else:
        servers = data
        format_used = "flat"

    if "diva-mcp" not in servers:
        raise RuntimeError(
            f"Section 'diva-mcp' absente du .mcp.json ({mcp_path}, format {format_used}). "
            f"Le fichier doit declarer diva-mcp avant que ce skill puisse injecter les headers."
        )

    diva = servers["diva-mcp"]
    if "headers" not in diva or not isinstance(diva["headers"], dict):
        diva["headers"] = {}
    diva["headers"]["X-Api-Key"] = f"{site}-{env}@{apikey}"

    return data
def atomic_write(path: Path, content: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, path)


def resolve_apikey(args):
    """Resout la cle API depuis une seule source (stdin / fichier / argv).

    Retourne (apikey, erreur). Lire la cle hors argv evite que le shell
    n'interprete '$$' (PID), '$VAR' ou '!' avant que Python ne la voie
    (mesure sous bash : "ab$$cd" arrive en ab<PID>cd).
    """
    chosen = [bool(args.apikey), bool(args.apikey_file), bool(args.apikey_stdin)]
    if sum(chosen) == 0:
        return None, "Aucune cle fournie. Utiliser --apikey-stdin (recommande), --apikey-file <fichier>, ou --apikey."
    if sum(chosen) > 1:
        return None, "Une seule source de cle a la fois (--apikey / --apikey-file / --apikey-stdin)."
    if args.apikey_stdin:
        return sys.stdin.read().strip(), None
    if args.apikey_file:
        try:
            return Path(args.apikey_file).read_text(encoding="utf-8").strip(), None
        except OSError as e:
            return None, f"Lecture --apikey-file impossible : {e}"
    return args.apikey, None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mcp-path", required=True, help="Chemin absolu vers le .mcp.json a patcher")
    parser.add_argument("--site", required=True, help="Code site (ex: GENEVE)")
    parser.add_argument("--env", required=True, help="Environnement (ex: PROD)")
    parser.add_argument("--apikey", help="API key en clair via argv. DECONSEILLE sous bash : '$$' y est expanse en PID et corrompt la cle. Preferer --apikey-stdin / --apikey-file (ou, en dernier recours, des guillemets simples).")
    parser.add_argument("--apikey-file", help="Lit la cle depuis un fichier UTF-8 (echappe toute interpretation shell de $, $$, !...).")
    parser.add_argument("--apikey-stdin", action="store_true", help="Lit la cle depuis stdin (echappe toute interpretation shell). Recommande.")
    parser.add_argument("--no-backup", action="store_true", help="Ne cree pas de .bak avant ecriture")
    args = parser.parse_args()

    mcp_path = Path(args.mcp_path)
    if not mcp_path.exists():
        print(
            json.dumps({"status": "error", "error": f".mcp.json introuvable : {mcp_path}", "mcp_path": str(mcp_path), "backup": None, "header": None}),
            file=sys.stdout,
        )
        return 1

    apikey, key_err = resolve_apikey(args)
    if key_err:
        print(json.dumps({"status": "error", "error": key_err, "mcp_path": str(mcp_path), "backup": None, "header": None}))
        return 2

    err = validate_inputs(args.site, args.env, apikey)
    if err:
        print(json.dumps({"status": "error", "error": err, "mcp_path": str(mcp_path), "backup": None, "header": None}))
        return 2

    # Backup. `backup` ne nomme que la copie faite par CET appel : un `.bak` deja present
    # n'est jamais touche, et il ne porte pas l'etat d'avant cet appel -- il est rendu a part.
    backup_path = None
    backup_preexistant = None
    candidat = mcp_path.with_suffix(mcp_path.suffix + ".bak")
    if candidat.exists():
        backup_preexistant = candidat
    elif not args.no_backup:
        candidat.write_text(mcp_path.read_text(encoding="utf-8"), encoding="utf-8")
        backup_path = candidat

    try:
        data = patch_mcp_json(mcp_path, args.site, args.env, apikey)
    except (json.JSONDecodeError, RuntimeError) as e:
        print(json.dumps({"status": "error", "error": str(e), "mcp_path": str(mcp_path), "backup": str(backup_path) if backup_path else None, "backup_preexistant": str(backup_preexistant) if backup_preexistant else None, "header": None}))
        return 1

    new_content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    atomic_write(mcp_path, new_content)

    # La copie doit porter la valeur COMPLETE de l'en-tete, pas la cle nue : c'est
    # elle que le hook remet telle quelle dans le fichier. Mesure : passer `apikey`
    # ici faisait perdre le prefixe `<site>-<env>@` a la premiere mise a jour, et le
    # serveur refusait une cle amputee.
    # La cle reste dans CE fichier, et rien n'en est copie ailleurs. A la prochaine
    # mise a jour, le hook `sync_mcp_key.py` la reprendra dans ce repertoire de version,
    # que Claude Code conserve a cote du nouveau.
    print(json.dumps({
        "status":   "ok",
        "mcp_path": str(mcp_path),
        "backup":   str(backup_path) if backup_path else None,
        "backup_preexistant": str(backup_preexistant) if backup_preexistant else None,
        "header":   f"X-Api-Key: {args.site}-{args.env}@{mask_apikey(apikey)}",
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    # Sur Windows la console est en cp1252 : un accent dans le JSON en sort en
    # octet isole (illisible en UTF-8), et un caractere hors cp1252 leve
    # UnicodeEncodeError -- sortie vide, code 1.
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
