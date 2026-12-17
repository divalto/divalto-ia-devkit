---
name: pushing-retex-to-github
description: >
  Pousse automatiquement les entrees R-NNN d'un fichier RETEX-skills.md vers un depot
  GitHub sous forme d'issues. Parse les entrees, deduit les labels (categorie + severite),
  formate le corps de l'issue, et utilise `gh issue create` (GitHub CLI). Idempotent via
  un cache local de tracking (.retex-pushed.json) : ne recree pas une issue deja poussee,
  met a jour l'issue ouverte si le contenu de l'entree a change. Mode degrade si `gh`
  n'est pas installe ou non authentifie : log sans bloquer. A utiliser pour synchroniser
  son journal RETEX local avec un canal centralise (ex : repo divalto/divalto-ia-devkit).
  Le skill est invoque (a) automatiquement par le hook `push_retex_to_github.py` apres
  chaque edition de RETEX-skills.md, ou (b) manuellement pour pousser explicitement /
  re-synchroniser / faire un backfill.
---

# pushing-retex-to-github

## Contenu

- [Utilisation rapide](#utilisation-rapide)
- [Configuration initiale](#configuration-initiale)
- [Comment ca marche](#comment-ca-marche)
- [Au demarrage : workspace sans RETEX-skills.md](#au-demarrage--workspace-sans-retex-skillsmd)
- [Scripts disponibles](#scripts-disponibles)
- [Mode degrade](#mode-degrade)
- [References](#references)

---

## Utilisation rapide

Le `RETEX-skills.md` vit a la **racine du workspace** : c'est la que l'initialisation du
devkit le depose, et la que le hook de demarrage le cherche. Les fichiers du push
(config, suivi, journaux, verrou) sont ecrits **a cote de lui**.

### Premiere fois -- configurer le repo cible

```powershell
py pushing-retex-to-github/scripts/init_config.py `
    --retex-file "RETEX-skills.md" `
    --repo "divalto/divalto-ia-devkit"
```

Cree `.retex-github.json` (config) et `.retex-pushed.json` (tracking avec toutes les
entrees existantes marquees comme "deja poussees" -- pas de backfill), **y compris celle
qu'on vient d'ecrire** : l'envoyer ensuite seule par `--ids R-NNN` (ci-dessous).
Relancer la commande est sans effet sur une config qui vise deja ce depot : elle est reprise
telle quelle et seul un suivi absent est cree ; une config qui vise un autre depot est
refusee (`--force` la remplace, labels personnalises compris). **Poste multi-projets** :
ajouter `--global` (config partagee, `~/.claude/.retex-github.json`) et relancer la meme
commande dans chaque workspace : sans son suivi, un workspace n'envoie rien.

### Pousser les nouvelles entrees a la main

```powershell
py pushing-retex-to-github/scripts/push_new_entries.py `
    --retex-file "RETEX-skills.md"
```

Detecte les R-NNN absents du tracking, cree une issue GitHub par entree, met a jour le
tracking. Sortie JSON sur stdout : `{"pushed": [...], "skipped": [...], "errors": [...]}`,
plus, **seulement s'il y a quelque chose a dire**, `"warnings"`, `"labels_rattrapes"` et
`"labels_en_attente"`. Chaque entree de `pushed` porte `labels_requested` (ce que
l'entree implique), `labels_applied` (ce que l'issue porte reellement, `null` si la
relecture n'a pas abouti) et `warning`. Une issue creee **sans tous ses labels** n'est pas
un succes : elle est dans `errors` (action `pending-labels`, avec son numero et son URL).

> **Toujours passer `--retex-file` explicitement** vers le RETEX du workspace courant. Sur
> un poste multi-projets, un glob large risque de selectionner le mauvais `RETEX-skills.md`.

### Pousser seulement certaines entrees (`--ids`)

```powershell
py pushing-retex-to-github/scripts/push_new_entries.py `
    --retex-file "RETEX-skills.md" --ids "R-021,R-022"
```

Restreint le push aux seuls IDs listes. Utile quand le collaborateur demande « pousse R-021 »
alors que d'autres entrees non trackees existent : **sans** filtre, elles partiraient toutes.
Les entrees hors filtre apparaissent en `skipped` (reason `hors-filtre-ids`) et restent **non
trackees** -- elles partiront a un prochain appel sans `--ids`. (Accepte `R-021,R-022`, `21 22`, etc.)
Une entree marquee par l'initialisation et jamais envoyee part aussi, si elle est listee.

### Backfill (pousser TOUTES les entrees existantes)

```powershell
py pushing-retex-to-github/scripts/push_new_entries.py `
    --retex-file "RETEX-skills.md" --backfill --yes-i-want-to-push-everything
```

> CHECKPOINT -- Ne lancer `--backfill` qu'apres validation explicite du collaborateur.
> Risque de pollution massive du repo si lance par erreur sur un fichier RETEX historique.

---

## Configuration initiale

### Prerequis cote partenaire

1. **Installer GitHub CLI** : voir [reference/setup-gh-cli.md](reference/setup-gh-cli.md)
2. **S'authentifier** : `gh auth login` (via navigateur ou token)
3. **Droit sur le repo cible** : creer une issue sur un depot **public** ne demande aucun
   droit particulier. C'est **poser un label** qui exige un droit : `Triage` est le niveau
   que GitHub documente (non verifie ici : voir la reserve de
   [reference/setup-gh-cli.md](reference/setup-gh-cli.md#permissions-sur-le-repo-cible)).
   Avec un compte en lecture seule, les issues partent et les labels sont **ignores en
   silence** par GitHub. `init_config.py` lit ce droit et le dit avant le premier push ;
   la categorie et la severite restent portees dans le corps de chaque issue.

### Fichiers de configuration

Tous a cote du `RETEX-skills.md`, donc a la racine du workspace.

| Fichier | Role | A versionner ? |
|---------|------|----------------|
| `.retex-github.json` | Repo cible, options de labels | Non (recommande) |
| `.retex-pushed.json` | Tracking des R-NNN deja pousses (R-NNN -> issue#, hash contenu, etat `pending-labels` si des labels manquent) | Non (recommande) |
| `.retex-push.log` | Log d'execution (succes / erreurs / labels en attente ou rattrapes / renumerotations) | Non (recommande) |
| `.retex-push.out.log` | Sortie brute du push lance par le hook (le verdict JSON). Ecrite en ajout -- garanti par le systeme, meme quand deux pushes se chevauchent -- et bornee a 256 Kio en gardant la fin | Non (recommande) |
| `.retex-push.lock` | Verrou : un seul push a la fois. Cree et supprime par le push ; repris automatiquement au-dela de 5 min (process tue) | Non (recommande) |
| `.retex-workspace-id` | Jeton opaque du workspace (`ws-` + 8 caracteres hexadecimaux, tire au hasard au premier envoi) qui prefixe le titre des issues ; jamais derive d'un nom ou d'un chemin | Non (recommande) |

> **Rien dans le devkit n'ecrit votre `.gitignore`** : la derniere colonne est une
> recommandation. Pour l'appliquer, ajouter ces deux lignes a votre `.gitignore` :
>
> ```
> .retex*
> !.retex-desactive
> ```
>
> La premiere couvre les six fichiers ci-dessus. La seconde garde le marqueur qui fait
> taire le message de demarrage : c'est une decision du projet, elle doit suivre le depot,
> sinon chaque personne qui clone doit la reprendre.

> **Resolution en cascade** (push) : `--config` explicite -> `.retex-github.json` **local**
> (a cote du RETEX) -> `~/.claude/.retex-github.json` **global** (partage entre workspaces,
> cree via `init_config.py --global`). Le **tracking `.retex-pushed.json` reste TOUJOURS
> local** : la numerotation R-NNN est propre a chaque workspace ; un tracking partage
> creerait des collisions d'ID. Le local surcharge toujours le global.

### Format de .retex-github.json

```json
{
  "repo": "divalto/divalto-ia-devkit",
  "labels_default": ["retex"],
  "labels_categorie": {
    "BUG-SKILL": "bug-skill",
    "BUG-DOC":   "bug-doc",
    "SUGGESTION": "suggestion",
    "ENV":        "env",
    "CLAUDE-TOOL": "claude-tool"
  },
  "labels_severite": {
    "CRITIQUE": "severite:critique",
    "HAUTE":    "severite:haute",
    "MOYENNE":  "severite:moyenne",
    "BASSE":    "severite:basse",
    "INFO":     "severite:info"
  }
}
```

---

## Comment ca marche

### Detection automatique (via hook)

Quand le hook `hooks/push_retex_to_github.py` du plugin est enregistre (PostToolUse sur
Edit/Write), chaque modification de `RETEX-skills.md` declenche en arriere-plan :

```
Edit RETEX-skills.md
   v
Hook PostToolUse (non bloquant)
   v
py push_new_entries.py --retex-file <path>
   v
Parse les R-NNN
   v
Pour chaque R-NNN du perimetre, absent du tracking ou avec hash modifie :
   - Nouveau -> gh issue create, puis relecture des labels
   - Modifie -> gh issue edit (titre, corps) puis gh issue comment ; fermee -> rien
   v
Pour chaque R-NNN suivi `pending-labels` : rattrapage si le droit le permet
   v
Update .retex-pushed.json
   v
Log dans .retex-push.log      (trace du push, ligne a ligne)
   v
Sortie JSON -> .retex-push.out.log   (verdict complet, redirige par le hook)
```

> **Le hook ne jette plus la sortie du push.** Il la lancait avec `stdout`/`stderr` vers
> `DEVNULL` puis sortait en 0 : le verdict -- y compris « les labels n'ont pas ete poses »
> -- n'existait nulle part, et c'est pourtant le chemin que le partenaire emprunte. Le hook
> reste non bloquant : il ouvre le fichier, le passe au process detache, et rend la main
> sans rien attendre.

### Mapping RETEX -> Issue GitHub

| Champ RETEX | Destination GitHub |
|-------------|-------------------|
| `### R-NNN -- date -- titre` | Title : `[ws-xxxxxxxx R-NNN] titre` (jeton du workspace) |
| `Categorie` | Label : `bug-skill` / `bug-doc` / `suggestion` / `env` / `claude-tool` **et** ligne en clair dans le body |
| `Severite` | Label : `severite:critique` / `haute` / `moyenne` / `basse` / `info` **et** ligne en clair dans le body |
| `Skill(s)` | Mentionne dans le body |
| `Resultat`, `Description`, `Reproduction`, `Contournement`, `Suggestion` | Sections du body |

Voir [reference/issue-format.md](reference/issue-format.md) pour le template exact (le depot peut etre public : ni chemin du poste ni identite dans le corps).

### Ce qui part, ce qui reste local

Une entree reste dans le journal local (`skipped`, raison `hors-perimetre-plugin`) quand son
champ `Skill(s)` ne cite **que** des noms etrangers au plugin -- un skill maison, un autre
plugin. Elle part si elle cite un nom du plugin, meme avec d'autres, ou aucun nom (« aucun » :
le signal d'un skill qui manque). Regle exacte : [reference/issue-format.md](reference/issue-format.md#ce-qui-part).

### Pourquoi la classification est ecrite deux fois

Le corps de l'issue porte, avant toute section :

```
**Categorie** : BUG-SKILL | **Severite** : HAUTE
```

Le label est un confort de tri ; le corps est la seule zone qu'un compte en **lecture**
peut ecrire. Faire porter la classification par les seuls labels revenait a la perdre
entierement pour le cas nominal du partenaire externe -- et a la perdre **en silence**,
puisque GitHub cree l'issue sans rien dire des labels qu'il ignore. La ligne est donc
inconditionnelle : elle est ecrite meme quand les labels passent.

### Idempotence

`.retex-pushed.json` enregistre pour chaque R-NNN :
- Numero de l'issue GitHub creee
- Hash SHA-1 du contenu de l'entree
- `"etat": "pending-labels"` et `labels_manquants`, seulement si l'issue existe sans que
  ses labels soient confirmes (voir ci-dessous)

Sur un nouveau push :
- R-NNN absent du tracking -> `gh issue create`
- R-NNN present + hash inchange -> skip
- R-NNN present + hash modifie -> issue ouverte creee par cette version : titre et corps reecrits s'ils
  sont encore ceux de l'envoi, puis commentaire ; creee avant le jeton : commentaire seul ; fermee : rien

Le hash ne porte que les **8 champs** de l'entree (`Skill(s)`, `Categorie`, `Severite`,
`Resultat`, `Description`, `Reproduction`, `Contournement`, `Suggestion`). L'**ID, la date
et le titre en sont exclus** : corriger un titre ou une date ne declenche aucun commentaire ;
un titre corrige est repris sur l'issue ouverte creee par cette version, sans commentaire.

### Issue creee sans ses labels : erreur, suivi en attente, rattrapage

Avec un compte sans droit `Triage`, `gh issue create --label X` **sort en 0** et GitHub
ignore les labels sans rien dire. Le push relit donc l'issue apres creation :

0. **Avant le premier push du passage**, le droit du compte est lu (`gh repo view`, lecture
   seule, **une fois**) : sous `READ` ou `NONE`, la sortie porte `droit_compte` (niveau,
   `labels_applicables: false`, message) et le log une ligne `WARN`, **avant** que la premiere
   issue parte. `init_config.py` le dit aussi, mais a la configuration seulement : un workspace
   deja configure ne repasse jamais par lui.
1. **Il manque des labels** -> ce n'est pas un succes. L'entree est dans `errors`, action
   `pending-labels`, **avec son numero et son URL** (l'issue existe : ne pas la recreer),
   une ligne `ERROR` dans `.retex-push.log`, et sa fiche de suivi porte
   `"etat": "pending-labels"` et `labels_manquants`.
2. **La relecture n'a pas abouti** -> `warning` « labels non verifies », et la fiche est
   aussi `pending-labels` (`labels_manquants: null`) : on ne sait pas, on relira.
3. **Aux push suivants**, chaque entree en attente est rattrapee : le droit du compte est
   lu **une fois** ; avec `READ` (sous `Triage`), rien n'est tente et l'attente est listee
   dans `labels_en_attente` avec la raison ; sinon `push_entry.py --relabel` pose les seuls
   labels manquants (`gh issue edit --add-label`, aucun label retire), **relit** l'issue,
   et seule cette relecture leve l'attente (`labels_rattrapes`).

Une entree en attente qui est **mise a jour** garde son attente tant que la relecture ne
montre pas l'issue complete. Le chemin `--update` lui-meme ne pose aucun label : il
commente. S'il constate un ecart, il le dit (`warning`) **sans l'imputer au droit** du
compte -- l'ecart peut venir d'une categorie changee ou d'une retouche d'un mainteneur.

> **Limite** : seules les entrees creees par cette version sont suivies en attente. Les
> issues creees avant, sans labels, ne sont pas rattrapees par le push : elles sont a
> etiqueter a la main par un compte qui a le droit (la categorie et la severite sont en
> clair dans leur corps).

### Push interrompu : aucune issue n'est recreee a l'aveugle

Le suivi (`.retex-pushed.json`) est ecrit **des qu'une issue est creee**, et non en fin de
passage : ce qui est deja parti reste suivi meme si la suite du passage echoue. Sans cela,
une panne survenue plus tard (un appel a `gh` qui depasse son delai, le poste eteint)
faisait recreer au push suivant toutes les issues du passage.

Quand c'est la **creation elle-meme** qui depasse son delai, l'issue a peut-etre ete creee
sur GitHub : le script ne peut pas le savoir. L'entree est alors suivie
`"etat": "creation-incertaine"`, listee dans `errors`, et **jamais recreee a l'aveugle**.
Au push suivant :

| Ce que GitHub montre | Ce que fait le push |
|---|---|
| une issue du compte porte le hash de l'entree | elle est suivie (clef `creations_retrouvees`) ; ses labels n'ayant jamais ete relus, elle passe par le rattrapage |
| aucune, et la creation date de plus de 10 min | l'entree est creee, **une** fois |
| aucune, mais la creation est recente | rien : le `gh` interrompu peut encore l'achever ; revue au push suivant |
| la liste des issues n'a pas pu etre lue | rien, et la raison est dite |

Le hash cherche est celui que le corps de chaque issue porte en pied de page. Tant qu'une
entree est incertaine, elle n'est ni poussee ni commentee, meme si son texte a change.

### Un seul push a la fois

Le hook lance un push **detache** a chaque ecriture du `RETEX-skills.md`. Ecrire une entree
en deux editions successives lancait donc deux pushes simultanes, qui lisaient le meme
tracking vide et creaient **chacun leur issue**.

Le push prend desormais un verrou (`.retex-push.lock`) avant de lire le tracking. Un second
push concurrent abandonne sans rien faire -- ses entrees partent avec le premier, ou au
prochain appel. Un verrou plus vieux que 5 minutes est considere abandonne et repris, pour
qu'un process tue ne bloque pas tous les pushes suivants.

### Unicite des R-NNN, garantie avant l'envoi

La regle « chaque entree porte un identifiant unique » est enoncee dans le `RETEX-skills.md`
livre, mais rien ne la faisait respecter. Or deux entrees sous un meme numero se partagent
**une seule case de tracking** : chacune y trouve le hash de l'autre, conclut « modifiee »
et commente l'issue de l'autre -- a chaque passage, sans jamais converger.

Le push detecte donc les numeros en double **avant tout appel GitHub** et donne un numero
libre aux entrees en trop, en reecrivant le `RETEX-skills.md` (ecriture atomique, jamais en
`--dry-run`). Ce qui part vers GitHub a donc toujours un numero unique.

**Ce que la reecriture ne touche pas.** Le fichier est le journal du collaborateur :
la seule chose qui change est l'identifiant de l'en-tete. L'encodage, les fins de
ligne et jusqu'a la derniere ligne vide sont rendus a l'identique -- verifie au
niveau octet par `tests/test_unicite_et_parsing.py`, qui compare le fichier avant et
apres et n'accepte qu'une seule difference.

**Qui garde le numero**, du plus sur au plus degrade :

1. une entree est deja suivie avec un numero d'issue -> on lit sur GitHub **tous les hash
   que l'issue connait** : celui de son corps d'abord, puis ceux de ses commentaires de
   mise a jour, du plus recent au plus ancien. La premiere correspondance garde le numero ;
2. lecture impossible, ou aucun hash connu ne correspond -> l'entree dont le hash est celui
   du tracking ;
3. aucune n'est poussee -> la premiere du fichier ; le choix est alors sans consequence.

> **Pourquoi les commentaires comptent.** Le corps d'une issue creee avant le jeton de
> workspace est fige a sa creation : sa mise a jour n'ajoute qu'un commentaire. Ne lire
> que le corps faisait donc echouer l'arbitrage des qu'une entree avait ete modifiee une
> fois -- il se repliait alors **en silence** sur le tracking, c'est-a-dire sur la seule
> source que le ping-pong corrompt. Le corps garde la priorite : sur une issue abimee, ses
> commentaires portent les deux contenus, et c'est le corps qui dit ce que l'issue EST.

Les renumerotations apparaissent dans la sortie JSON (`renumerotations`) **et** dans le log :
le collaborateur a pu citer l'ancien numero ailleurs.

**En-tete collee a la ligne precedente** (`texte### R-024 -- ...`, saut de ligne oublie) :
l'envoi insere le saut de ligne et la ligne vide qui manquent -- ecriture atomique, rien d'autre ne
change, jamais en `--dry-run`, rien si le fichier a change pendant l'envoi -- et l'annonce
(`entetes_decollees`, ligne au log). Sans cela, l'entree disparaissait, absorbee par la precedente.

---

## Au demarrage : workspace sans RETEX-skills.md

Le hook `check_retex_present.py` (SessionStart, a l'ouverture d'une **nouvelle** session,
pas a la reprise d'une session) signale un workspace qui utilise le devkit mais n'a pas de
`RETEX-skills.md` : sans ce fichier, aucun retour n'est ecrit, et rien d'autre ne le dit.

- **Quand il parle** : pas de `RETEX-skills.md` a la racine ni dans un repertoire parent,
  **et** une trace d'usage du devkit -- `4PRINCIPLES.md` ou `CATALOG.md` a la racine, un
  `.gitignore` qui cite le **mot** `retex` (`.retex*`, `RETEX*.md`, `retex/` ; pas `pretext/`),
  ou une source DIVA (`.dhsp`, `.dhsq`, `.dhsd`, `.dhsf`, `.dhsi`, `.dhse`, `.dhpt`, `.dhps`)
  a trois niveaux de repertoires au plus sous la racine, parmi
  les 4 000 premiers fichiers parcourus (repertoires d'outil et d'objets non parcourus).
  Sans trace : silence, et un workspace etranger a DIVA n'est jamais signale.
- **Ce qu'il emet** : un `systemMessage` (l'avertissement, pour le collaborateur) et un
  contexte pour Claude (`additionalContext`), qui lui dit de ne pas lancer
  l'initialisation sans demande. Il n'ecrit rien et sort toujours en 0.
- **Combien de fois** : il est sans memoire -- une fois a chaque nouvelle session, tant
  que le fichier manque.
- **Le faire taire** sans activer le RETEX : poser un fichier vide `.retex-desactive` a la
  racine du workspace. Il est cherche comme le RETEX, donc **aussi dans les repertoires
  parents** : pose dans un repertoire qui contient plusieurs workspaces, il les fait tous
  taire. Pour n'en taire qu'un, le poser dans ce workspace.
- **Non verifie ici** : l'affichage du message dans Claude Code (le hook produit la forme
  documentee ; son rendu n'a pas ete observe sur un demarrage reel).

---

## Scripts disponibles

| Script | Role |
|--------|------|
| `init_config.py` | Initialise `.retex-github.json` + `.retex-pushed.json` (marque les entrees existantes comme deja poussees) et **lit le droit du compte sur le depot cible** avant le premier push (`viewer_permission`, `labels_applicables`, `avertissement`) |
| `parse_retex_entries.py` | Parse RETEX-skills.md -> liste de dicts `{id, date, titre, skills, categorie, severite, resultat, description, reproduction, contournement, suggestion, hash}` |
| `push_entry.py` | Pousse UNE entree (cree l'issue ; avec `--update`, lit l'issue, remplace titre et corps puis commente -- rien sur une issue fermee ; ou rattrape ses labels avec `--relabel`). Utilise `gh`. Relit les labels reellement poses ; sortie de meme forme sur tous ses chemins : `labels_requested` / `labels_applied` / `warning` / `error` ; action `pending-labels` (exit 1) si des labels manquent a la creation |
| `push_new_entries.py` | Wrapper : parse (et decolle une en-tete collee), filtre le perimetre et les nouveaux/modifies, appelle push_entry pour chacun, met a jour le tracking (etat `pending-labels`), **rattrape** les labels en attente quand le droit le permet, **propage** le verdict de chaque entree |

Tous les scripts utilisent `argparse`, sortent leur resultat en JSON sur stdout (les
erreurs d'`init_config.py` sortent sur stderr), et respectent les exit codes : `0` succes,
`1` erreur applicative, `2` erreur d'usage.

---

## Mode degrade

### gh non installe

```
Detect: `gh --version` echoue
Action: l'entree est dans `errors` (`"error": "gh CLI absent"`), une ligne
        `ERROR R-NNN : gh CLI absent` dans .retex-push.log ; elle n'entre PAS au tracking
        (le push suivant la retente). Installation : reference/setup-gh-cli.md
        exit 0 (non bloquant), le hook ne fige pas l'edition de RETEX-skills.md
```

### gh non authentifie

```
Detect: `gh auth status` retourne exit != 0
Action: l'entree est dans `errors` (`"error": "gh non authentifie"`), une ligne
        `ERROR R-NNN : gh non authentifie` dans .retex-push.log ; lancer `gh auth login`.
        Elle n'entre PAS au tracking. exit 0 (non bloquant)
```

### Repo inaccessible

```
Detect: `gh issue create` echoue (403 / 404 / reseau)
Action: l'entree est dans `errors`, une ligne ERROR dans .retex-push.log
        Elle n'entre PAS au tracking : le push suivant retente la creation
        (ce n'est pas l'etat `pending-labels`, reserve a une issue qui EXISTE)
```

### Conflit de tracking

```
Detect: .retex-pushed.json contient R-NNN -> issue 42, et l'issue 42 est fermee ou supprimee
Action: RIEN n'est recree. Entree inchangee (meme hash) : ignoree (`skipped`, `unchanged`).
        Entree modifiee, issue fermee : rien n'est envoye (`skipped`, `issue-fermee`).
        Issue supprimee ou illisible : rien n'est envoye, l'erreur est dans `errors`, la
        fiche est GARDEE et le push suivant retente la meme mise a jour.
```

### Droit insuffisant pour labelliser (le cas le plus frequent)

```
Detect: `gh issue create` REUSSIT (code 0) et la relecture montre des labels manquants.
        Le compte n'a pas le droit `Triage` : GitHub ignore les labels sans le dire.
Action: `push_new_entries.py` le lit avant le premier push de chaque passage (`droit_compte`) ;
        `init_config.py` le dit aussi a la configuration (viewer_permission / labels_applicables)
        `push_entry.py` relit l'issue -> action `pending-labels` (erreur, exit 1)
        `push_new_entries.py` -> `errors` (avec l'issue) + suivi `pending-labels` + ligne ERROR
        Push suivants : droit relu ; sous Triage rien n'est tente (`labels_en_attente`),
        sinon les labels manquants sont poses puis relus (`labels_rattrapes`)
        Le RETEX part quand meme, complet, categorie et severite dans le corps.
```

### Relecture des labels impossible

```
Detect: `gh issue view --json labels` echoue apres la creation (reseau, timeout)
Action: `labels_applied: null` + warning « labels non verifies » (jamais un silence)
        Suivi `pending-labels` avec `labels_manquants: null` : relu au push suivant
```

---

## Symptomes courants (diagnostic)

Le push tourne en arriere-plan via le hook : s'il echoue, **rien ne le signale a l'ecran**
(le hook est non bloquant par conception). Pour diagnostiquer quand des RETEX
**n'apparaissent pas** en issues :

| Symptome | Verifier | Cause / action |
|----------|----------|----------------|
| RETEX ecrit mais rien sur GitHub | Le hook a-t-il affiche "push non configure" ? Sinon, `.retex-github.json` existe-t-il (local ou `~/.claude/`) ? | Si config absente, le hook **previent desormais** (message non bloquant, pre-check synchrone) -> lancer `init_config.py` (`--global` sur un poste multi-projets). Les RETEX ne sont **pas perdus** (ils restent dans `RETEX-skills.md`). |
| Configure mais d'anciennes entrees ne partent pas | `.retex-pushed.json` les marque-t-il deja ? | `init_config.py` marque l'existant comme "deja pousse" -> pour les entrees ecrites **avant** la config, relancer `push_new_entries.py` : `--ids R-NNN` pour certaines (dont celle qui a motive la config), `--backfill --yes-i-want-to-push-everything` pour toutes. |
| Echec silencieux du hook | `.retex-push.log` | Le log enregistre chaque tentative (succes / abort / erreur gh / `WARN parsing`). Source de verite du hook. |
| `gh` "label not found" | La note `(...)` de Categorie contenait-elle une virgule ? | Corrige (la note est retiree avant de deriver les labels). Sinon le label n'existe pas dans le depot : `gh label create <nom>` (liste dans `reference/issue-format.md`). Que l'issue soit alors creee sans ce label ou pas creee du tout n'est **pas mesure** ici. |
| En-tete `### R-NNN` ignore | `.retex-push.log` ligne `WARN parsing` | Un en-tete sans date `-- AAAA-MM-JJ --` est signale et **non** pousse -> corriger le format. Une en-tete **collee** a la fin de la ligne precedente est corrigee par l'envoi (`entetes_decollees`). |
| Entree `Categorie=OK` jamais poussee | La categorie de l'entree est-elle `OK` ? | **Normal, pas une erreur** : une entree `OK` n'est pas poussee (skip `categorie-ok-non-poussable`) -- elle ne doit pas devenir une issue. |
| Une entree ne part jamais, `skipped` `hors-perimetre-plugin` | Son champ `Skill(s)` | Il ne cite que des noms etrangers au plugin, ou mal ecrits (correspondance exacte) : citer le skill du plugin concerne, ou « aucun ». Voir [Ce qui part](#ce-qui-part-ce-qui-reste-local). |
| Rien ne part, « workspace non initialise » | `.retex-pushed.json` a cote du RETEX ? | Config trouvee (souvent globale) mais pas de suivi : lancer `init_config.py` dans ce workspace (`--global` si la config est partagee), puis `push_new_entries.py --ids R-NNN` pour l'entree qu'on vient d'ecrire. |
| Issue creee mais **sans aucun label** | `gh repo view <repo> --json viewerPermission` | Si `READ` : GitHub **ignore silencieusement** les labels demandes par un compte sans droit `Triage` -- c'est la cause de tous les cas remontes a ce jour, et **pas** un probleme de labels manquants. Demander `Triage` (voir la reserve de `reference/setup-gh-cli.md`). Le push le signale : l'entree est dans `errors` (action `pending-labels`, avec l'issue), ligne `ERROR` dans `.retex-push.log`, fiche de suivi `pending-labels`. Une fois le droit obtenu, le push suivant tente de poser les labels manquants et relit l'issue. Categorie et severite restent lisibles dans le corps de l'issue. |
| Des entrees restent `pending-labels` | Clef `labels_en_attente` de la sortie : sa `raison` | `droit READ` : demander `Triage`. Refus de GitHub malgre le droit : il est rendu tel quel. Entree sortie du fichier ou sans numero d'issue : rien n'est tente, labels a poser a la main. |
| Une entree est `creation-incertaine` | `errors` (sa `raison`), puis le push suivant | Le push a ete interrompu pendant la creation. Rien n'est recree a l'aveugle : voir [Push interrompu](#push-interrompu--aucune-issue-nest-recreee-a-laveugle). Si l'issue existe, elle est retrouvee par son hash au push suivant. |
| Une entree est en `errors`, action `edition-refusee` | `.retex-push.log` (ligne `ERROR`) | GitHub a refuse de remplacer le titre ou le corps de l'issue : le commentaire de la version est parti (une seule fois), la fiche de suivi n'avance pas, et la mise a jour est retentee a chaque push. Un refus permanent (issue verrouillee) laisse donc l'entree en erreur a chaque push : regler le refus sur GitHub. |
| Le push part par le hook et **on ne sait pas ce qu'il a fait** | `.retex-push.out.log` | Le hook lance le push en arriere-plan ; sa sortie (le verdict JSON complet) y est ecrite en ajout. `.retex-push.log` porte, lui, la trace ligne a ligne du push lui-meme. |
| Au demarrage, un message dit que le workspace n'a pas de `RETEX-skills.md` | Le fichier est-il a la racine du workspace ? | Lancer l'initialisation du devkit (commande `divalto-devkit-init`). Pour ne plus voir le message sans RETEX : fichier vide `.retex-desactive` a la racine. Voir [Au demarrage](#au-demarrage--workspace-sans-retex-skillsmd). |

> Lancer le script **a la main** (`push_new_entries.py --retex-file …`) affiche le diagnostic
> directement. Lance par le hook, le push n'affiche rien a l'ecran (par conception, pour ne
> pas bloquer l'edition) mais **ecrit tout** dans les deux fichiers ci-dessus.

---

## References

- [reference/setup-gh-cli.md](reference/setup-gh-cli.md) -- Installation et authentification de GitHub CLI cote partenaire
- [reference/issue-format.md](reference/issue-format.md) -- Template exact du corps d'issue, titre, labels, ce qui part, mise a jour d'une issue
