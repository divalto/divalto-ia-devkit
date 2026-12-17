"""
Bootstrap d'un workspace pour le plugin divalto-devkit.

Le plugin lui-meme (skills, hooks, commandes, agents) est installe par la
marketplace Claude Code et reside dans le cache (`~/.claude/plugins/cache/`).
Ce script ne touche donc PAS a `.claude/skills/` ni a `.claude/hooks/`.

Son role : initialiser les artefacts cote workspace (a la racine) qui
accompagnent l'usage du plugin :
  - CLAUDE.md (creation si absent, injection des regles)
  - 4PRINCIPLES.md (reference pour les 4 principes de generation)
  - CATALOG.md (catalogue des skills, ecrasable)
  - RETEX-skills.md (template de retour d'experience, non ecrase si present)

Usage:
    py install.py [--oui] [--path CHEMIN] [--create-claude-md | --skip-claude-md]

Options:
    --oui                Passer les confirmations (pour usage scripte)
    --path CHEMIN        Chemin du workspace cible (bypass du prompt interactif)
    --create-claude-md   Creer CLAUDE.md sans demander s'il est absent (bypass du prompt)
    --skip-claude-md     Refuser la creation de CLAUDE.md sans demander (bypass du prompt)

Les options --path / --create-claude-md / --skip-claude-md evitent d'utiliser stdin,
ce qui contourne le piege du BOM UTF-16 introduit par PowerShell quand le script est
appele avec une redirection ou un pipe depuis l'outil PowerShell de Claude Code.
"""

import argparse
import shutil
import sys
from pathlib import Path

MARKER_START = "<!-- diva-skills:rules -->"
MARKER_END = "<!-- /diva-skills:rules -->"

RULE_BLOCK = f"""\
{MARKER_START}
## Regles DIVA Skills

**Portee de ce bloc** : ces regles s'appliquent au travail mene avec le plugin
`divalto-devkit`. Elles ne regissent **pas** les skills d'autres plugins (`divalto-one`,
etc.), ni le reste de votre workspace.

**Ne jamais appeler directement un script interne d'un skill SANS avoir d'abord invoque le Skill correspondant via l'outil `Skill` dans la session courante.**

Une fois le skill invoque via `Skill("<nom>")`, la doc retournee peut instruire l'execution
de scripts internes -- c'est le pattern de **progressive disclosure** (le SKILL.md est une
table des matieres, les scripts sont les outils detailles). Ce qui reste interdit, c'est
l'appel "a froid" : executer un script `scripts/*.py` d'un skill (ou lire son SKILL.md
directement) sans passer par l'outil `Skill` au prealable -- on court-circuite alors la
boucle de retraction et l'orchestration du skill.

| Interdit | Correct |
|----------|---------|
| Lancer `py .../skills/<X>/scripts/<Y>.py` sans `Skill("<X>")` prealable dans la session | `Skill("<X>")` puis suivre la doc retournee (qui peut elle-meme inviter a executer un script) |

**Collaboration humain/Claude : ne JAMAIS enchainer deux etapes significatives sans validation.**
A chaque etape qui produit ou modifie un fichier, ou qui prend une decision metier, suivre ce cycle :

1. **Executer** : lancer l'action (script, generation, modification)
2. **Verifier** : lancer les controles automatiques (linter, validation, cross-check)
3. **Expliquer** : decrire ce qui a ete fait, les fichiers touches, les choix effectues et pourquoi
4. **Attendre** : demander explicitement la validation du collaborateur avant de passer a l'etape suivante

Les skills d'orchestration contiennent des blocs `> CHECKPOINT` qui marquent les points d'arret obligatoires.
Ne jamais sauter un checkpoint. Ne jamais presumer que le silence vaut approbation.

**Remplissage du RETEX AU FUR ET A MESURE -- regle imperative.**

Le fichier `RETEX-skills.md` a la racine du workspace doit etre alimente **immediatement**,
pas en fin de session. A chacun des declencheurs suivants, ecrire une nouvelle entree :

1. **Fin d'une invocation d'un skill `divalto-devkit`** (creating-diva-entity,
   compiling-diva-projects, etc.) : ecrire une entree "OK" si tout s'est bien passe, "KO"
   sinon. Meme si tout fonctionne. **PAS les skills d'autres plugins** : ce RETEX est le
   journal du devkit DIVA, une entree sur un skill etranger le pollue sans l'aider.
2. **Friction ou erreur detectee** : script qui echoue, doc contradictoire, parametre mal
   documente, comportement inattendu -- ecrire l'entree immediatement, avant de chercher
   un contournement.
3. **Checkpoint franchi avec une decision metier** : si le collaborateur fait un choix
   non trivial (nom d'entite, domaine, surcharge d'une convention), ecrire une entree
   de type SUGGESTION pour tracer le raisonnement.
4. **Idee d'amelioration qui surgit** : meme sans bug, tout ce qui pourrait rendre un
   skill plus simple ou plus fiable.

**Interdictions :**
- Ne pas attendre la fin de la session / la fin d'une longue tache.
- Ne pas batcher plusieurs sujets dans une seule entree : **une entree = un sujet**.
- Ne pas demander l'autorisation avant d'ecrire dans `RETEX-skills.md` : le faire
  systematiquement, c'est de l'hygiene, pas une modification du code du collaborateur.

**Format de l'entree** (copier le bloc tel quel) :

```
### R-NNN -- YYYY-MM-DD -- [Titre court]

- **Skill(s)** : [noms des skills utilises]
- **Categorie** : [BUG-SKILL / BUG-DOC / ENV / CLAUDE-TOOL / SUGGESTION]
- **Severite** : [CRITIQUE / HAUTE / MOYENNE / BASSE]
- **Resultat** : [OK / KO + description courte]
- **Description** : [ce qui s'est passe]
- **Reproduction** : [commande ou etape pour reproduire]
- **Contournement** : [solution temporaire trouvee, ou "Aucun"]
- **Suggestion** : [amelioration souhaitee]
```

Incrementer R-NNN depuis le dernier ID present dans le fichier (ou R-001 si vide).

**Ecrire l'entree pour un depot public.** Les entrees remontent en issues sur un depot qui peut
etre public. En redigeant l'entree, ecrire tout chemin du poste sous une forme generique, entre
accolades : la racine du workspace devient `{{workspace}}` (`{{workspace}}/sources/monfichier.dhsp`) ;
tout autre chemin -- profil Windows compris -- se reduit a son role, sans ses dossiers
(`{{pack standard}}/...`, `{{partage reseau}}/...`).
N'y ecrire non plus ni adresse e-mail, ni nom de serveur, ni le nom du client : ecrire
`le client`, `le serveur`.
L'en-tete `### R-NNN -- ...` commence une ligne, apres une ligne vide : collee a la fin de la
ligne precedente, elle oblige l'envoi a corriger le fichier.

**Piege d'encodage des scripts `.ps1`.**

PowerShell 5.1 -- la version installee par defaut sous Windows -- lit un `.ps1` **sans BOM**
en **ANSI/CP1252**, pas en UTF-8. Un chemin accentue ecrit **en dur** dans le script est donc
corrompu a l'execution (`Developpements` devient `DA(c)veloppements`), et l'ecriture echoue
sur un repertoire introuvable. Le corps du script s'execute normalement : **seule** l'operation
qui touche au chemin casse, ce qui rend le diagnostic trompeur.

Ce n'est pas propre au devkit -- c'est une propriete de PowerShell -- mais ca se produit des
qu'on genere un `.ps1` depuis une session Claude, l'outil d'ecriture produisant de l'UTF-8.

- **Ne pas** coder en dur un chemin accentue dans un `.ps1` destine a PowerShell 5.1.
- **Passer le chemin en parametre** depuis l'appelant, ou ecrire le fichier en **ISO-8859-1**.
- Detail et cas voisins : skill `writing-diva-files`.

**Qualite de la generation DIVA.**

Source canonique des 4 principes : `4PRINCIPLES.md` a la racine de votre workspace (EN, generique).
Au-dela du processus (cycle executer-verifier-expliquer-attendre), 4 regles encadrent ce que Claude produit :

1. **Penser avant de generer** : si un parametre est ambigu (Nature du champ, dossier cible, surcharge existante), demander plutot que choisir silencieusement. Les choix silencieux creent des entites qu'il faudra jeter.
2. **Minimum viable** : ne generer que ce qui est demande. Cote DIVA : pas de `OverWrittenBy` spontane, pas de `U-Filler` non requis, pas de procedure vide "au cas ou".
3. **Modifications chirurgicales** : sur un fichier existant (.dhsd, .dhsf, .dhsp, votre CLAUDE.md), toucher uniquement les lignes liees a la demande. Ne pas reformater, ne pas reorganiser, ne pas renumeroter. Le code mort adjacent est signale, pas corrige sans demande.
4. **Critere de succes d'abord** : avant de lancer la generation, Claude enonce ce qui vaudra "fait" (lint OK, compil 0 erreur, synchro SQL OK, test ERP OK si applicable). La boucle `generer -> valider -> corriger` cible ce critere.

Si Claude devie de l'une de ces regles, signalez-le : une entree RETEX avec categorie `BUG-SKILL` ou `SUGGESTION` permet de reajuster les skills.

**Requetes SQL sur la base client.**

Quand vous ecrivez ou faites ecrire une requete SQL contre la base d'un client Divalto : noms de tables et de colonnes **en MAJUSCULES** (= nom du dictionnaire, distinct du `NomOdbc` local), collation binaire **sensible a la casse et aux accents**, schema `dbo`. Devant un nom incertain ou un resultat a `0 ligne`, **decouvrir via `INFORMATION_SCHEMA`** avant de conclure a une absence. Detail des conventions et helper de portee de table : skill `querying-client-sql`.

**Skills du devkit : lecture seule.**

Ne jamais modifier un fichier d'un skill du devkit (`SKILL.md`, `reference/`, `scripts/`, `tests/`), **ni par Edit/Write ni par un script ou une commande shell** : la modification serait ecrasee a la mise a jour du plugin, et elle masquerait le defaut au lieu de le faire corriger. Si un skill est en defaut : contourner **dans le workspace du projet** (par exemple une copie corrigee du script sous `out/`), puis ecrire une entree RETEX (categorie `BUG-SKILL`) avec le diagnostic et la correction proposee. Le hook `protect_skills` bloque Edit/Write sous `.claude/skills/` mais ne voit pas un script : c'est cette regle qui protege, pas le hook.

**Edition des fichiers DIVA.**

Pour creer ou modifier un fichier texte DIVA (`.dhsp`, `.dhsq`, `.dhpt`, `.dhps`...), toujours passer par le skill `writing-diva-files` (scripts `write_file.py` / `patch_file.py`, ISO-8859-1 + CRLF). **Jamais** l'outil Edit/Write (ils reecrivent le fichier ENTIER en UTF-8 et corrompent tous les accents, meme pour une ligne ASCII), **ni un script Python maison** (`bytes.replace`, patch ad-hoc). Le hook `protect_encoding` bloque Edit/Write sur ces fichiers -- mais **PAS** les scripts du skill : ils sont la voie sanctionnee, non bloquee (aucune raison de contourner par un script raw). Fichiers structures : `.dhsd` -> `managing-diva-dictionaries` ; `.dhsf` (masque ecran) -> `manipulating-dhsf-screens` ; `.dhsi` (masque d'impression) -> `manipulating-dhsi-screens`, dans la limite de ce que sait `dhsi_modify.py` (ajouter, supprimer ou deplacer un objet : editeur Xwin).
{MARKER_END}
"""


# ---------------------------------------------------------------------------
# Fonctions utilitaires
# ---------------------------------------------------------------------------

def _strip_bom(s: str) -> str:
    """Retire un BOM UTF-16/UTF-8 (U+FEFF) eventuellement colle en tete par PowerShell.

    PowerShell encode stdin en UTF-16 LE avec BOM quand on pipe une chaine via
    `"..." | py install.py`. Le BOM (U+FEFF) se colle alors devant la 1ere ligne
    lue par `input()`. Sans nettoyage, un chemin du type "C:/..." est interprete
    comme un chemin relatif et concatene avec cwd, produisant un chemin invalide.
    """
    return s.lstrip("﻿")


def prompt_install_path(cli_path: str | None = None) -> Path:
    """Determine le chemin du workspace cible.

    Si --path est fourni, l'utilise directement (bypass du prompt interactif,
    evite le piege du BOM PowerShell). Sinon, demande a l'utilisateur via input().
    """
    if cli_path:
        return Path(_strip_bom(cli_path.strip())).resolve()
    default = Path.cwd()
    reponse = _strip_bom(input(f"Chemin du workspace [{default}] : ").strip())
    if not reponse:
        return default
    return Path(reponse).resolve()


def validate_target(target: Path) -> None:
    """Verifie que le workspace cible existe."""
    if not target.is_dir():
        print(f"ERREUR : le chemin n'existe pas : {target}", file=sys.stderr)
        sys.exit(1)


def check_claude_md(target: Path, force_create: bool = False, force_skip: bool = False) -> Path:
    """Verifie que CLAUDE.md existe ; propose de le creer si absent.

    Si force_create=True (--create-claude-md), cree sans demander.
    Si force_skip=True (--skip-claude-md), refuse sans demander -> exit 1.
    Sinon, demande a l'utilisateur via input().
    """
    claude_md = target / "CLAUDE.md"
    if claude_md.exists():
        return claude_md
    print(f"CLAUDE.md introuvable dans {target}")
    if force_skip:
        print("Bootstrap annule (--skip-claude-md).", file=sys.stderr)
        sys.exit(1)
    if force_create:
        claude_md.write_text("", encoding="utf-8")
        print(f"CLAUDE.md cree : {claude_md}")
        return claude_md
    reponse = _strip_bom(input("Creer un CLAUDE.md vide ? [O/n] : ").strip().lower())
    if reponse in ("", "o", "oui", "y", "yes"):
        claude_md.write_text("", encoding="utf-8")
        print(f"CLAUDE.md cree : {claude_md}")
        return claude_md
    print("Bootstrap annule.", file=sys.stderr)
    sys.exit(1)


def confirm(message: str = "Continuer ?") -> bool:
    """Demande confirmation a l'utilisateur."""
    reponse = _strip_bom(input(f"{message} [O/n] : ").strip().lower())
    return reponse in ("", "o", "oui", "y", "yes")


def show_summary(target: Path) -> None:
    """Affiche le resume des actions a effectuer."""
    print()
    print("=== Resume du bootstrap ===")
    print()
    print(f"  Workspace cible : {target}")
    print()
    print("  Actions :")
    print(f"    - CLAUDE.md          : injection du bloc de regles (idempotent)")
    print(f"    - 4PRINCIPLES.md     : copie a la racine (non ecrase si present)")
    print(f"    - CATALOG.md         : copie a la racine (ecrase)")
    print(f"    - RETEX-skills.md    : copie a la racine (non ecrase si present)")
    print()


# ---------------------------------------------------------------------------
# Etapes de bootstrap
# ---------------------------------------------------------------------------

def copy_4principles(target: Path) -> Path | None:
    """Copie 4PRINCIPLES.md a la racine du workspace (non ecrasant).

    Retourne le chemin qui DOIT exister a l'arrivee, ou None si la source est
    absente : il n'y avait alors rien a faire, et ce n'est pas un effet manquant.
    """
    source = Path(__file__).resolve().parent / "4PRINCIPLES.md"
    dest = target / "4PRINCIPLES.md"
    if not source.exists():
        print(f"ATTENTION : 4PRINCIPLES.md absent de la source ({source}), ignore.", file=sys.stderr)
        return None
    if dest.exists():
        print(f"4PRINCIPLES.md deja present a {dest} (non ecrase)")
        return dest
    shutil.copy2(source, dest)
    print(f"4PRINCIPLES.md installe : {dest}")
    return dest


def copy_catalog_md(target: Path) -> Path | None:
    """Copie CATALOG.md a la racine du workspace (ecrasant).

    Retourne le chemin final, ou None si la source est absente.
    """
    source = Path(__file__).resolve().parent / "CATALOG.md"
    dest = target / "CATALOG.md"
    if not source.exists():
        print(f"ATTENTION : CATALOG.md absent de la source ({source}), ignore.", file=sys.stderr)
        return None
    shutil.copy2(source, dest)
    print(f"CATALOG.md installe : {dest}")
    return dest


def copy_retex(target: Path) -> Path | None:
    """Copie le template RETEX a la racine du workspace (non ecrasant).

    Source : RETEX-collaborateur.md (a cote du script).
    Destination : RETEX-skills.md (nom standard cote workspace).

    Meme convention de retour que copy_4principles : le chemin attendu, ou None
    quand il n'y avait rien a faire.
    """
    source = Path(__file__).resolve().parent / "RETEX-collaborateur.md"
    dest = target / "RETEX-skills.md"
    if not source.exists():
        print(f"ATTENTION : RETEX-collaborateur.md absent de la source ({source}), ignore.", file=sys.stderr)
        return None
    if dest.exists():
        print(f"RETEX-skills.md deja present a {dest} (non ecrase)")
        return dest
    shutil.copy2(source, dest)
    print(f"RETEX-skills.md installe : {dest}")
    return dest


def refus_claude_md(claude_md: Path) -> str | None:
    """Raison de NE PAS toucher a CLAUDE.md, ou None s'il peut recevoir le bloc.

    Trois cas finissaient en trace Python, apres les copies, sans rien dire d'utile :
      - un CLAUDE.md en UTF-16 -- c'est ce qu'ecrit `Out-File` sous PowerShell 5.1 ;
      - un CLAUDE.md qui n'est pas de l'UTF-8 ;
      - un marqueur ouvrant sans marqueur fermant apres lui.
    Dans les trois, le fichier n'est pas touche : le reecrire risquerait d'abimer ce
    que le collaborateur y a mis.
    """
    try:
        brut = claude_md.read_bytes()
    except OSError as e:
        return f"CLAUDE.md illisible ({e}) : {claude_md}"
    if brut.startswith((b"\xff\xfe", b"\xfe\xff")):
        return (f"{claude_md} est encode en UTF-16 (ecriture par defaut de `Out-File` sous "
                "PowerShell 5.1) : le reconvertir en UTF-8, puis relancer. Il n'a pas ete modifie.")
    try:
        texte = brut.decode("utf-8")
    except UnicodeDecodeError as e:
        return (f"{claude_md} n'est pas lisible en UTF-8 ({e}) : le reconvertir en UTF-8, "
                "puis relancer. Il n'a pas ete modifie.")
    debut = texte.find(MARKER_START)
    if debut >= 0 and texte.find(MARKER_END, debut) < 0:
        return (f"{claude_md} contient le marqueur ouvrant {MARKER_START} sans marqueur "
                f"fermant {MARKER_END} apres lui : reparer ou supprimer ce bloc a la main, "
                "puis relancer. Il n'a pas ete modifie.")
    return None


def patch_claude_md(claude_md: Path) -> None:
    """Injecte le bloc de regles dans CLAUDE.md (idempotent via marqueurs).

    Suppose `refus_claude_md` passe : le fichier se lit en UTF-8 et ses marqueurs
    s'ouvrent et se ferment.
    """
    existing = claude_md.read_text(encoding="utf-8")

    if MARKER_START in existing:
        start = existing.index(MARKER_START)
        end = existing.index(MARKER_END, start) + len(MARKER_END)
        tail = existing[end:].lstrip("\r\n")
        separator = "\n" if tail else ""
        updated = existing[:start] + RULE_BLOCK + separator + tail
        claude_md.write_text(updated, encoding="utf-8")
        print(f"Regles mises a jour dans {claude_md}")
        return

    with claude_md.open("a", encoding="utf-8") as f:
        if existing and not existing.endswith("\n"):
            f.write("\n")
        f.write("\n" + RULE_BLOCK)
    print(f"Regles ajoutees dans {claude_md}")


def verifier_effets(claude_md: Path, attendus: list[Path],
                    deja_presents: frozenset = frozenset()) -> list[str]:
    """Relit ce qui vient d'etre fait et rend la liste des ecarts constates.

    Le message final de ce script etait affiche sans condition : il annoncait
    « Bootstrap termine. » que le bloc de regles ait ete injecte ou non, et que les
    fichiers soient arrives ou non. Un bootstrap qui ment sur son resultat coute plus
    cher qu'un bootstrap absent -- le collaborateur enchaine en croyant son workspace
    prepare.

    Ce qui se relit ici :
      - le `CLAUDE.md` contient bien le bloc qui vient d'y etre ecrit, et une seule fois
        (l'injection se veut idempotente : deux marqueurs d'ouverture, c'est un defaut) ;
      - chaque fichier attendu existe et n'est pas vide.

    Ce qui n'est PAS un ecart, et le reste : une source absente (il n'y avait rien a
    faire, `attendus` ne la contient pas), un fichier deja present non ecrase (il est
    la, c'est tout ce qui compte -- MEME VIDE : il n'est pas de notre fait, et l'exiger
    non vide faisait echouer le bootstrap a chaque passage, avec un remede qui ne
    corrigeait rien), un paquet Python manquant (signale a part, jamais bloquant).
    Chaque ecart porte le remede qui corrige SA cause. Cette fonction ne leve jamais :
    un bootstrap ne doit pas se terminer sur une trace Python.
    """
    ecarts: list[str] = []
    remede_ecriture = ("verifier les droits d'ecriture sur le workspace, l'espace disque, "
                       "et que le fichier n'est pas ouvert ailleurs")

    try:
        contenu = claude_md.read_text(encoding="utf-8")
    except OSError as e:
        return [f"CLAUDE.md illisible apres injection ({e}) : {claude_md}"]
    except UnicodeDecodeError as e:
        return [f"CLAUDE.md n'est plus lisible en UTF-8 apres injection ({e}) : {claude_md}"]

    if MARKER_START not in contenu or MARKER_END not in contenu:
        ecarts.append(f"le bloc de regles est introuvable dans {claude_md} apres injection "
                      f"-- {remede_ecriture}.")
    elif RULE_BLOCK not in contenu:
        ecarts.append(f"les marqueurs sont bien dans {claude_md}, mais le bloc relu n'est "
                      f"pas celui qui vient d'etre ecrit (injection partielle) -- "
                      f"{remede_ecriture}.")
    elif contenu.count(MARKER_START) != 1:
        ecarts.append(f"le marqueur d'ouverture apparait {contenu.count(MARKER_START)} fois "
                      f"dans {claude_md} : l'injection n'est plus idempotente -- n'en garder "
                      f"qu'un bloc (supprimer les autres, marqueurs compris), puis relancer.")

    for dest in attendus:
        try:
            if not dest.is_file():
                ecarts.append(f"fichier annonce installe mais absent a la relecture : {dest} "
                              f"-- {remede_ecriture}.")
            elif dest.stat().st_size == 0 and dest not in deja_presents:
                ecarts.append(f"fichier annonce installe mais vide a la relecture : {dest} "
                              f"-- {remede_ecriture}.")
        except OSError as e:
            ecarts.append(f"fichier annonce installe mais illisible ({e}) : {dest}")

    return ecarts


def check_dependances() -> list[str]:
    """Signale les paquets Python manquants, sans bloquer le bootstrap.

    Neuf scripts livres s'arretent a `import yaml`, huit a `import jinja2`, un a
    `import markdown` -- et l'arret est brut : le collaborateur voit une trace Python et
    conclut a un defaut du skill. Mesure du 2026-09-22 : PyYAML etait absent d'un poste
    ou `CLAUDE.md` l'annonce pourtant en prerequis.

    On SIGNALE plutot que de bloquer : ces paquets ne concernent qu'une partie des skills,
    et un bootstrap refuse pour une dependance optionnelle couterait plus qu'il ne protege.
    """
    manquants = []
    for module, paquet in (("yaml", "PyYAML"), ("jinja2", "Jinja2"), ("markdown", "Markdown")):
        try:
            __import__(module)
        except ImportError:
            manquants.append(paquet)
    if manquants:
        print()
        print("ATTENTION : paquet(s) Python absent(s) -- %s" % ", ".join(manquants))
        print("  Les skills qui en dependent s'arreteront a l'import, sans message utile.")
        print("  Installation :  py -m pip install %s" % " ".join(manquants))
    return manquants


def show_onboarding(target: Path, catalog_path: Path | None) -> None:
    """Affiche le message de bienvenue pointant vers les skills."""
    print()
    print("=== Pour commencer ===")
    print()
    if catalog_path and catalog_path.exists():
        print(f"1. Ouvrir {catalog_path.name} a la racine du workspace pour voir le")
        print("   catalogue complet des skills disponibles, classes par workflow.")
    print("2. Demander a Claude dans une session :")
    print('   - "Que peux-tu faire ?" -> panorama des skills')
    print('   - "Explique-moi <nom-du-skill>" -> fiche detaillee')
    print('   - "Quel skill pour <besoin> ?" -> recherche par mot-cle')
    print("   (Claude invoquera automatiquement le skill `discovering-skills`.)")
    print()


# ---------------------------------------------------------------------------
# Point d'entree
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Bootstrap d'un workspace pour le plugin divalto-devkit"
    )
    parser.add_argument("--oui", action="store_true", help="Passer les confirmations")
    parser.add_argument(
        "--path",
        default=None,
        help="Chemin du workspace cible (bypass du prompt interactif, evite le piege BOM PowerShell)",
    )
    claude_md_group = parser.add_mutually_exclusive_group()
    claude_md_group.add_argument(
        "--create-claude-md",
        action="store_true",
        help="Creer CLAUDE.md sans demander s'il est absent",
    )
    claude_md_group.add_argument(
        "--skip-claude-md",
        action="store_true",
        help="Refuser la creation de CLAUDE.md sans demander (annule le bootstrap si absent)",
    )
    args = parser.parse_args()

    print("=== Bootstrap workspace divalto-devkit ===")
    print()

    target = prompt_install_path(args.path)
    validate_target(target)
    claude_md = check_claude_md(
        target,
        force_create=args.create_claude_md,
        force_skip=args.skip_claude_md,
    )

    show_summary(target)

    if not args.oui:
        if not confirm():
            print("Bootstrap annule.")
            sys.exit(0)

    # Ce qu'on ne saura pas faire se dit AVANT d'ecrire quoi que ce soit. Sinon le
    # bootstrap laissait derriere lui un `RETEX-skills.md` sans bloc de regles : rien n'y
    # est ecrit, et le hook de demarrage -- qui ne regarde que la presence du fichier --
    # se tait pour toujours. Un refus tardif fabriquait le silence qu'il faut signaler.
    refus = refus_claude_md(claude_md)
    if refus:
        print()
        print("ECHEC : rien n'a ete installe -- le bloc de regles ne peut pas etre injecte.",
              file=sys.stderr)
        print(f"  - {refus}", file=sys.stderr)
        sys.exit(1)

    # Les fichiers deja la AVANT ce passage ne sont pas ecrases : leur contenu n'est pas
    # de notre fait, et seule leur presence se verifie a la fin.
    deja_presents = frozenset(p for p in (target / "4PRINCIPLES.md", target / "RETEX-skills.md")
                              if p.exists())
    principes_path = copy_4principles(target)
    catalog_path = copy_catalog_md(target)
    retex_path = copy_retex(target)
    patch_claude_md(claude_md)

    # Signale avant le verdict : un paquet manquant n'est pas un effet manquant, et
    # l'avertissement doit rester visible meme si le bootstrap echoue par ailleurs.
    check_dependances()

    # Relire ce qu'on vient de faire : le message final rapporte un resultat mesure.
    attendus = [p for p in (principes_path, catalog_path, retex_path) if p is not None]
    ecarts = verifier_effets(claude_md, attendus, deja_presents)

    print()
    if ecarts:
        print("ECHEC : le bootstrap n'a pas produit tous ses effets.", file=sys.stderr)
        for e in ecarts:
            print(f"  - {e}", file=sys.stderr)
        print("  Rien n'a ete detruit. Corriger la cause indiquee pour chaque ecart, "
              "puis relancer.", file=sys.stderr)
        sys.exit(1)

    print(f"Bootstrap termine -- effets relus : bloc de regles present dans "
          f"{claude_md.name}, {len(attendus)} fichier(s) verifie(s) a la racine.")
    show_onboarding(target, catalog_path)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nBootstrap annule.", file=sys.stderr)
        sys.exit(1)
