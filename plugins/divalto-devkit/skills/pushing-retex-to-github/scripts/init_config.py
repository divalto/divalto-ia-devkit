"""
Initialise la configuration locale pour pushing-retex-to-github :

1. Cree .retex-github.json (config repo cible + mapping labels)
2. Cree .retex-pushed.json en marquant TOUTES les entrees existantes du RETEX
   comme "deja poussees" (issue=null, hash=actuel). Cela evite le backfill accidentel
   au premier hook : seules les futures entrees R-NNN seront poussees.
3. Lit le niveau de droit du compte sur le depot cible, AVANT le premier push, et le dit.

Sortie JSON sur stdout :

    {
      "config": "<path>", "tracking": "<path>", "entries_marked": N, "repo": "<owner/name>",
      "viewer_permission": "READ" | "TRIAGE" | "WRITE" | "ADMIN" | null,
      "labels_applicables": true | false | null,
      "avertissement": "<message>" | null
    }

Exit codes : 0 succes, 1 erreur applicative, 2 erreur d'usage.
"""

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent

# Niveaux de droit GitHub, du plus faible au plus fort. Poser un label exige `triage`.
NIVEAUX = ["NONE", "READ", "TRIAGE", "WRITE", "MAINTAIN", "ADMIN"]
NIVEAU_MINIMAL_POUR_LABELLISER = "TRIAGE"

DEFAULT_CONFIG = {
    "repo": "",
    "labels_default": ["retex"],
    "labels_categorie": {
        "BUG-SKILL":    "bug-skill",
        "BUG-DOC":      "bug-doc",
        "SUGGESTION":   "suggestion",
        "ENV":          "env",
        "CLAUDE-TOOL":  "claude-tool",
    },
    "labels_severite": {
        "CRITIQUE": "severite:critique",
        "HAUTE":    "severite:haute",
        "MOYENNE":  "severite:moyenne",
        "BASSE":    "severite:basse",
        "INFO":     "severite:info",
    },
}


def lire_permission(repo: str):
    """(niveau, raison) : le droit du compte sur `repo`, en majuscules, ou None et POURQUOI.

    Lecture seule : `gh repo view --json viewerPermission`. Rien n'est ecrit sur GitHub.

    Pourquoi ici, avant le premier push : creer une issue sur un depot public ne demande
    aucun droit particulier, mais poser un label exige `triage`. Un compte en lecture
    voit donc ses issues partir et ses labels disparaitre EN SILENCE -- `gh issue create
    --label X` sort en code 0 sans rien dire (issues #848, #851, #940, #974, #1042).
    Le decouvrir apres 9 issues coute plus cher que de le lire une fois au depart.

    La raison compte : un depot mal orthographie (« Could not resolve to a Repository »)
    et un reseau coupe rendaient le meme « non verifie », et la reponse de `gh` etait
    jetee -- alors que, dans le premier cas, tous les pushes suivants echoueront.
    """
    try:
        r = subprocess.run(
            ["gh", "repo", "view", repo, "--json", "viewerPermission",
             "--jq", ".viewerPermission"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
        )
    except FileNotFoundError:
        return None, "gh introuvable dans le PATH"
    except (subprocess.TimeoutExpired, OSError) as e:
        return None, f"gh n'a pas repondu ({e.__class__.__name__})"
    if r.returncode != 0:
        return None, (r.stderr or "").strip()[:300] or f"gh a rendu le code {r.returncode}"
    niveau = (r.stdout or "").strip().upper()
    return (niveau, None) if niveau else (None, "gh n'a rien rendu")


def diagnostic_droits(niveau, raison=None):
    """(labels_applicables, message) a partir du niveau lu. Trois etats, pas deux.

    `None` n'est pas `False` : quand la lecture n'aboutit pas, on ne sait pas, et on le
    dit -- avec la raison rendue par `gh`. Annoncer « les labels ne passeront pas » sans
    l'avoir mesure serait le meme defaut que celui qu'on repare, retourne.
    """
    if niveau is None:
        return None, (
            "Droit sur le depot NON VERIFIE (`gh repo view --json viewerPermission` : "
            + (raison or "rien rendu") + "). Si le depot est introuvable, verifier --repo : "
            "les pushes echoueront. Si les issues arrivent sans label, c'est la premiere "
            "chose a regarder : poser un label exige le droit `Triage`."
        )
    if niveau not in NIVEAUX:
        return None, (
            f"Droit sur le depot : `{niveau}` -- niveau inconnu de ce script, non "
            "interprete. Poser un label exige au moins `Triage`."
        )
    if NIVEAUX.index(niveau) >= NIVEAUX.index(NIVEAU_MINIMAL_POUR_LABELLISER):
        return True, None
    return False, (
        f"Droit sur le depot : `{niveau}`. Les issues RETEX partiront normalement, mais "
        "les labels NE SERONT PAS APPLIQUES : GitHub les ignore en silence pour un compte "
        "sans droit `Triage` (mesure sur ce cas). Demander le droit `Triage` a "
        "l'administrateur de l'organisation : c'est le niveau que GitHub documente pour "
        "poser un label (non verifie sur ce depot, voir reference/setup-gh-cli.md ; s'il "
        "ne suffisait pas, le signaler). La categorie et la severite restent portees en "
        "clair dans le corps de chaque issue, donc rien n'est perdu ; c'est le tri par "
        "label qui manque. Les issues creees sans leurs labels sont suivies en attente : "
        "un push ulterieur fait avec ce droit tentera de les poser, puis relira l'issue."
    )


def parse_entries(retex_file: Path) -> list:
    r = subprocess.run(
        ["py", str(SCRIPT_DIR / "parse_retex_entries.py"), "--retex-file", str(retex_file)],
        capture_output=True,
        text=True,
        # Le parseur ecrit en UTF-8 : lire sa sortie dans l'encodage du poste (cp1252) faisait
        # echouer l'initialisation sur un titre portant un caractere hors de cette page.
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    if r.returncode != 0:
        raise RuntimeError(f"parse_retex_entries.py echec : {r.stderr}")
    return json.loads(r.stdout)["entries"]


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retex-file", required=True, help="Chemin vers RETEX-skills.md")
    parser.add_argument("--repo", required=True, help="Repo GitHub cible (owner/name)")
    parser.add_argument("--force", action="store_true", help="Overwrite config existante")
    parser.add_argument("--reset-tracking", action="store_true",
                        help="Reinitialise le tracking (efface l'existant, numeros d'issue compris : "
                             "une entree deja publiee n'est plus reliee a son issue)")
    parser.add_argument(
        "--global",
        dest="global_config",
        action="store_true",
        help="Ecrit la config dans ~/.claude/.retex-github.json (partagee entre workspaces). Le tracking reste local.",
    )
    args = parser.parse_args()

    retex_file = Path(args.retex_file).resolve()
    if not retex_file.exists():
        print(f"ERROR: RETEX introuvable : {retex_file}", file=sys.stderr)
        return 1

    retex_dir = retex_file.parent
    # --global : config partagee dans ~/.claude/. Sinon config locale au workspace.
    # Le tracking est TOUJOURS local (numerotation R-NNN propre au workspace).
    if args.global_config:
        config_path = Path.home() / ".claude" / ".retex-github.json"
        config_path.parent.mkdir(parents=True, exist_ok=True)
    else:
        config_path = retex_dir / ".retex-github.json"
    tracking_path = retex_dir / ".retex-pushed.json"

    # Config
    config_reprise = False
    if config_path.exists() and not args.force:
        try:
            existante = json.loads(config_path.read_text(encoding="utf-8"))
            if not isinstance(existante, dict):
                raise ValueError("la config n'est pas un objet JSON")
        except (OSError, ValueError):
            print(f"ERROR: config existante illisible : {config_path}. La corriger a la main, "
                  "ou la remplacer par --force.", file=sys.stderr)
            return 1
        depot_existant = existante.get("repo")
        if depot_existant == args.repo:
            # Relancer la meme commande est sans effet sur la config : elle est reprise telle
            # quelle (labels personnalises compris) et l'on passe au suivi, qui peut manquer
            # (nouveau workspace sous une config globale, premier passage interrompu).
            config_reprise = True
            print(f"INFO: config deja conforme (depot {args.repo}), reprise sans modification : "
                  f"{config_path}", file=sys.stderr)
        else:
            vise = (f"elle vise le depot `{depot_existant}`, pas `{args.repo}`" if depot_existant
                    else "elle ne designe aucun depot (cle `repo` absente ou vide)")
            print(f"ERROR: config existe deja : {config_path} ; {vise}. Pour la remplacer "
                  "(labels personnalises compris) : --force.", file=sys.stderr)
            return 1
    if not config_reprise:
        config = dict(DEFAULT_CONFIG)
        config["repo"] = args.repo
        config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")

    # Tracking : marquer toutes les entrees existantes comme deja poussees (sans issue)
    if tracking_path.exists() and not args.reset_tracking:
        print(f"INFO: suivi existant conserve, non modifie : {tracking_path}", file=sys.stderr)
        entries_marked = 0
    else:
        try:
            entries = parse_entries(retex_file)
        except Exception as e:
            print(f"ERROR: parsing RETEX : {e}", file=sys.stderr)
            return 1
        tracking = {}
        now = datetime.now().isoformat(timespec="seconds")
        for entry in entries:
            tracking[entry["id"]] = {
                "issue":     None,
                "hash":      entry["hash"],
                "url":       None,
                "last_push": None,
                "skipped_at_init": now,
            }
        tracking_path.write_text(
            json.dumps(tracking, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        entries_marked = len(tracking)
        if entries:
            dernier = entries[-1]["id"]
            print(f"INFO: {len(entries)} entree(s) existante(s) marquee(s) comme deja envoyee(s), "
                  f"la derniere du fichier comprise ({dernier}). Pour l'envoyer seule : "
                  f"py .../push_new_entries.py --retex-file \"{retex_file}\" --ids {dernier} ; "
                  "pour toutes : --backfill --yes-i-want-to-push-everything.", file=sys.stderr)

    # Droits sur le depot cible, lus une fois, avant le premier push.
    niveau, raison = lire_permission(args.repo)
    labels_applicables, avertissement = diagnostic_droits(niveau, raison)
    if avertissement:
        print("WARN: " + avertissement, file=sys.stderr)

    print(
        json.dumps(
            {
                "config":             str(config_path),
                "tracking":           str(tracking_path),
                "entries_marked":     entries_marked,
                "repo":               args.repo,
                "viewer_permission":  niveau,
                "labels_applicables": labels_applicables,
                "avertissement":      avertissement,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
