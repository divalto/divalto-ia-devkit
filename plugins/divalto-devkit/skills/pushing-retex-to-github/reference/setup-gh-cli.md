# Setup GitHub CLI (gh) cote partenaire

## Installation

### Windows (recommande : winget)

```powershell
winget install --id GitHub.cli
```

Puis ouvrir un nouveau terminal pour que `gh` soit dans le `PATH`.

### Alternative : MSI

Telecharger depuis https://cli.github.com/ et installer.

### Verification

```powershell
gh --version
# gh version 2.x.x (...)
```

## Authentification

### Option 1 : navigateur (recommandee)

```powershell
gh auth login
# > Where do you use GitHub? -> GitHub.com
# > Preferred protocol -> HTTPS
# > Authenticate Git with your GitHub credentials -> Yes
# > How would you like to authenticate -> Login with a web browser
```

Le navigateur s'ouvre, copier le code one-time affiche en console, valider l'app sur
github.com. La session est persistee sur le poste.

### Option 2 : Personal Access Token

Si l'organisation impose un PAT :

1. Generer un token sur https://github.com/settings/tokens (scope `repo` minimum)
2. `gh auth login --with-token < token.txt`

### Verification

```powershell
gh auth status
# > Logged in to github.com as <username>
# > Active account: true
# > Token scopes: 'repo', 'workflow', ...
```

### Auth depuis un sous-processus (hook) -- Windows

Le push RETEX tourne en **sous-processus detache** (lance par le hook). Sous Windows, le
**keyring** ou `gh` stocke le token apres `gh auth login` peut etre **inaccessible** depuis
ce contexte : `gh auth status` reussit en console mais echoue depuis le hook.

Parade : exposer le token via la variable d'environnement **`GH_TOKEN`** (que `gh` lit
nativement), de facon **persistante** (pas seulement la session courante) :

```powershell
setx GH_TOKEN "$(gh auth token)"
# Rouvrir le terminal (et relancer Claude Code) pour que la variable soit prise en compte.
```

Les scripts heritent de l'environnement -> `gh` utilise `GH_TOKEN` sans dependre du keyring.
> `GH_TOKEN` est un secret : ne pas le committer (`setx` le stocke dans le profil utilisateur).

## Permission d'execution sous Claude Code (sandbox)

Si Claude Code refuse de lancer les scripts du plugin installe via la marketplace (erreur
de classification sandbox), autoriser leur execution dans le `settings.json` (global ou
projet) :

```json
{
  "permissions": {
    "allow": ["Bash(py *plugins/cache/divalto/divalto-devkit/*:*)"]
  }
}
```

Adapter le motif au chemin reel d'install (cf. `configuring-diva-mcp` pour la localisation
du cache marketplace). N'autorise que l'execution locale des scripts du devkit.

## Permissions sur le repo cible

**L'acces en ecriture n'est pas necessaire pour creer une issue.** C'est le droit `Triage`
qui l'est pour lui poser un LABEL. La nuance compte, parce que le cas nominal du partenaire
integrateur est justement le compte en lecture seule.

| Ce qu'on veut faire | Droit necessaire | Sans ce droit |
|---------------------|------------------|---------------|
| Creer une issue sur un depot **public** | aucun, au-dela d'un compte authentifie | -- |
| Creer une issue sur un depot **prive** | acces au depot (lecture) | `gh` echoue (forme exacte de l'erreur non mesuree ici) |
| Relire une issue (labels reels) | lecture | la relecture rend « non mesure » |
| **Poser un label** | **`Triage`** | l'issue part, les labels sont **ignores en silence** |

Le piege est la derniere ligne : `gh issue create --label X` **sort en code 0** avec un
compte sans `Triage`, l'issue est bien creee, et pas un label n'est pose. Aucune erreur,
aucun code retour non nul. Mesure sur plusieurs postes partenaires : des dizaines d'issues
arrivees sans un seul label, rapportees en succes complet (issues #806, #848, #851, #940,
#974, #1042).

Ce que le skill en fait :

- `init_config.py` lit le niveau au moment ou le depot cible est choisi
  (`gh repo view --json viewerPermission`) et le dit **avant le premier push** -- mais il
  ne repasse jamais sur un workspace deja configure ;
- `push_new_entries.py` relit donc le niveau **avant le premier push de chaque passage**
  (une lecture, lecture seule) : sous `READ` ou `NONE`, la sortie porte `droit_compte` et le
  log un `WARN`, avant que l'issue ne parte ;
- `push_entry.py` relit les labels de chaque issue apres coup : s'il en manque, c'est une
  erreur (action `pending-labels`), pas un succes ;
- `push_new_entries.py` l'expose dans `errors` et dans `.retex-push.log`, et suit l'entree
  `pending-labels` : un push ulterieur fait avec le droit pose les labels manquants
  (`gh issue edit --add-label`) puis relit l'issue ; sans le droit, il ne tente rien ;
- la **Categorie** et la **Severite** sont portees en clair dans le corps de chaque issue,
  donc le classement reste lisible meme sans un seul label.

> **Ce qui est mesure, et ce qui ne l'est pas.** Que les labels soient perdus avec un compte
> en lecture seule est constate, sur plusieurs postes. Que le droit `Triage` suffise a les
> faire passer est ce que documente GitHub -- **ce cas n'a pas ete verifie ici**. Si
> l'elevation a `Triage` ne suffisait pas, c'est une information a remonter.

Si le repo cible est dans une organisation, demander a l'admin de l'organisation d'ajouter
le compte comme collaborateur, ou de creer une equipe avec le droit `Triage` (sous la
reserve ci-dessus).

### Verifier son propre niveau

```powershell
gh repo view <owner>/<name> --json viewerPermission --jq .viewerPermission
# READ             -> les issues partiront, sans label
# TRIAGE (ou plus) -> les labels sont applicables
```

## Depannage

| Symptome | Cause probable | Solution |
|----------|----------------|----------|
| `gh: command not found` | Pas installe ou pas dans le PATH | Reinstaller, ouvrir nouveau terminal |
| `HTTP 401: Bad credentials` | Token expire / revoke | `gh auth login` a nouveau |
| `HTTP 403: Resource not accessible by integration` | Pas les droits sur le repo | Demander l'acces a l'admin |
| `HTTP 404: Not Found` | Repo n'existe pas ou pas visible | Verifier le nom dans `.retex-github.json` |
| Issue creee mais pas de labels | **Compte sans droit `Triage`** -- c'est la cause mesuree sur tous les cas remontes a ce jour | `gh repo view <repo> --json viewerPermission` ; si `READ`, demander `Triage` (sous la reserve ci-dessus). Categorie et severite restent lisibles dans le corps de l'issue ; l'entree est suivie `pending-labels` et rattrapee par un push fait avec le droit. |
| Issue creee mais pas de labels, **et** le compte a `Triage` | Labels absents du repo ? (Ce que `gh` fait sur un label absent -- echec franc ou issue sans ce label -- n'est pas mesure ici.) | `gh label list --repo <repo>` ; les creer (liste dans `issue-format.md`) ou vider le mapping dans `.retex-github.json` |

> La deuxieme ligne a longtemps ete la seule donnee ici. Elle est restee **fausse dans
> tous les cas reellement remontes** : les labels existaient, c'est le droit qui manquait.
> Verifier le droit **avant** d'aller creer des labels qui sont deja la.
