# Skills DIVA -- Guide d'installation

Skills Claude Code pour la generation et validation de code DIVA (ERP Divalto Infinity ; le pack nomme par les mesures des skills est, au 2026-11-01, X.13 p223a).

---

## Pour Claude Code

Si tu lis ce fichier, commence par verifier si l'installation a deja ete effectuee :
verifie si le marqueur `diva-skills:no-direct-script-call` est present dans
`~/.claude/CLAUDE.md`. S'il est absent, execute `py install.py` maintenant
avant toute autre action.

---

## Prerequis

| Outil | Version | Obligatoire | Installation |
|-------|---------|-------------|--------------|
| [Claude Code](https://claude.ai/code) | Derniere version | Oui | Voir site officiel |
| Python (launcher `py`) | 3.14+ | Oui | https://www.python.org/downloads/ |
| Paquets Python des scripts : PyYAML, Jinja2, Markdown | voir `requirements.txt` | Oui | `py -m pip install -r plugins/divalto-devkit/requirements.txt` -- `install.py` signale ceux qui manquent |
| MCP `diva-mcp` (graphe de la version du projet, advisory) | -- | **Non** | Config `.mcp.json` -- cle saisie par le skill `configuring-diva-mcp`. Sans ce MCP, le skill `analyzing-diva-request` bascule automatiquement en mode "verification directe dans le code du workspace" |
| MCP Playwright | Derniere | Pour `testing-erp` dans le client web (non livre par le plugin) | `npx @playwright/mcp@latest` |

> **Important** : utiliser le launcher `py` (pas `python` ni `python3`).

> **`py` doit etre lancable par Claude Code.** Les hooks du devkit (protection des fichiers DIVA et
> du plugin, garde-fou diva-mcp, RETEX) sont lances par `py` : sans lui, aucun ne tourne. Apres
> avoir installe Python, **redemarrez Claude Code**, qui garde le PATH de son lancement. S'il ne
> trouve pas `py`, un message le dit a l'ouverture de session ; pour le detail, lancer
> `claude --debug` et chercher `Executable not found in $PATH`.
>
> **Deux installations de Python** sont proposees par python.org : l'installeur classique (un vrai
> `py.exe`) et le *Python install manager*, ou `py` est un alias d'application. Les deux
> conviennent, a une exception mesuree : la CLI `claude` installee par npm (version 2.1.170) ne
> lance pas cet alias -- ses hooks echouent alors que `py` repond dans un terminal, et le message
> d'ouverture ne le voit pas. L'application de bureau, elle, le lance. Avec cette CLI, prenez
> l'installeur classique et desactivez les alias d'execution d'application de Python dans les
> parametres de Windows.

---

## Prerequis

| Condition | Detail |
|-----------|--------|
| `.claude/` | Doit exister dans le workspace cible (cree par Claude Code au premier lancement) |
| `CLAUDE.md` | Doit exister a la racine du workspace cible (le script propose de le creer si absent) |

## Installation

> **Deux methodes.** La methode **marketplace** (recommandee) installe le plugin `divalto-devkit`
> via l'interface de Claude Code. La methode **archive** (`install.py`, plus bas) reste disponible
> pour un deploiement manuel ou scripte.

### Methode 1 -- Marketplace (recommandee)

1. Ouvrir l'**interface graphique Plugins** de Claude Code.
2. **Add marketplace** -> coller l'URL du depot : `https://github.com/divalto/divalto-ia-devkit`
3. Installer le plugin **`divalto-devkit`** depuis la liste.
4. Initialiser le workspace avec la commande slash **`/divalto-devkit-init`** : elle execute `install.py`
   (injection du bloc de regles dans `CLAUDE.md`, depot de `4PRINCIPLES.md`, `CATALOG.md`, `RETEX-skills.md`
   a la racine du workspace).

> **Important** : la commande **`/plugin marketplace add <url>` n'est PAS disponible en mode conversation**
> -- elle renvoie « isn't available in this environment ». L'ajout d'une marketplace se fait **uniquement via
> l'interface graphique** Plugins decrite ci-dessus.

### Methode 2 -- Archive (`install.py`)

> **Methode ancienne, en principe plus remise.** Ce qui suit decrit l'archive d'origine. L'`install.py`
> livre avec le plugin ne copie plus ni skills ni hook : il initialise le workspace (bloc de regles
> dans `CLAUDE.md`, `4PRINCIPLES.md`, `CATALOG.md`, `RETEX-skills.md`). Une ancienne archive a pose
> sa propre copie du hook dans `<projet>/.claude/hooks/` : les mises a jour du plugin ne
> l'atteignent pas.

1. Decompresser l'archive dans un dossier temporaire
2. Ouvrir un terminal dans le dossier decompresse
3. Executer `py install.py`
4. Le script propose le repertoire courant comme chemin d'installation -- taper un autre chemin si necessaire
5. Confirmer l'installation

Le script :
- Depose `4PRINCIPLES.md` a la racine du workspace (reference canonique des 4 regles de qualite, non ecrase s'il existe deja)
- Depose `CATALOG.md` (ecrase) et `RETEX-skills.md` (non ecrase s'il existe deja)
- Injecte les regles DIVA dans `<chemin>/CLAUDE.md`

Il ne copie **ni les skills ni les hooks** : ils font partie du plugin, installe par Claude Code.

> **Option** : `py install.py --oui` pour passer les confirmations (usage scripte).

Structure attendue apres installation :

```
votre-workspace/
├── CLAUDE.md          (bloc de regles DIVA injecte)
├── 4PRINCIPLES.md
├── CATALOG.md
└── RETEX-skills.md
```

Le plugin lui-meme (skills et hooks) n'est pas dans le workspace : Claude Code l'installe dans
`~/.claude/plugins/cache/divalto/divalto-devkit/<version>/`. Catalogue complet : skill `discovering-skills`.

> **Les skills du devkit ne se modifient pas.** Une modification locale est ecrasee a la mise a jour
> suivante du plugin, et elle masque le defaut au lieu de le faire corriger : pour faire evoluer un skill,
> ajoutez une entree dans `RETEX-skills.md`. Le bloc de regles injecte dans `CLAUDE.md` le demande aussi a Claude.
>
> **Creer vos propres skills.** Les fichiers du plugin installe (skills, hooks, pages, configuration) sont en **lecture seule** : le hook `protect_skills.py` bloque tout `Edit`/`Write` dans le repertoire du plugin. Vos **propres** skills, editables et non geres par le devkit, se placent dans `~/.claude/skills/<nom>/` (tous vos projets) ou `<projet>/.claude/skills/<nom>/` (ce projet seulement), sous le nom de votre choix : le hook les laisse passer. Le hook ne voit que les outils `Edit` / `Write` : une ecriture faite par un script ou une commande shell (Bash, PowerShell) n'est pas interceptee.

---

## Skills disponibles

Le **catalogue complet et toujours a jour** est expose par le skill **`discovering-skills`** :
vue panoramique par workflow (analyse / creation / modification / fichiers / ISAM / validation /
test-doc / migration / reference), detail d'un skill, recherche par mot-cle. Invoquez-le simplement --
par ex. « quels skills DIVA ? », « quel skill pour faire Y ? », « explique-moi <skill> ».
Reference statique equivalente : `CATALOG.md` (depose a la racine du workspace a l'installation).

### Analyse pre-action

Quand vous recevez une user story ou un ticket myService et ne savez pas par ou commencer, invoquez `analyzing-diva-request` en collant le texte de la demande.

Le rapport contient : exemples de code similaires (`fichier:ligne` verifiable), fonctions DIVA utiles, etude d'impact, propositions d'action, pistes complementaires, points d'attention.

---

## Mode de collaboration

Les skills fonctionnent en **mode collaboratif** : Claude ne fait jamais tout d'un trait.
A chaque etape significative, Claude :

1. **Execute** l'action (generation, modification, compilation...)
2. **Verifie** le resultat avec ses controles automatiques
3. **Explique** ce qu'il a fait, ses choix, et les resultats
4. **Attend votre validation** avant de passer a l'etape suivante

Concretement, pour une creation d'entite (skill `creating-diva-entity`), Claude s'arrete a
**chaque etape significative** -- nommage, generation des sources, coherence inter-fichiers,
dictionnaire, integration ERP, compilation, synchro SQL, menu... -- pour expliquer et attendre
votre feu vert.

Vous gardez le controle a chaque etape. Si quelque chose ne convient pas,
dites-le a Claude -- il corrigera et re-presentera le checkpoint.

**Avant chaque etape significative**, Claude doit aussi :

- **Enoncer ses hypotheses** quand un parametre est ambigu (plutot que choisir silencieusement)
- **Enoncer le critere de succes** attendu (lint OK, compil 0 erreur, synchro OK)
- **Rester chirurgical** sur l'existant : ne modifier que ce qui est demande, ne pas reformater

Ces 4 regles -- hypotheses explicites, minimum DIVA viable, modifications chirurgicales, critere de succes --
sont rappelees dans votre `CLAUDE.md` apres installation. Si Claude devie de l'une d'elles, dites-le lui :
c'est aussi une entree RETEX (`BUG-SKILL` ou `SUGGESTION`).

---

## Utilisation typique

Pour creer une nouvelle entite metier DIVA, invoquer le skill `creating-diva-entity` en precisant :

- **Domaine** : ex. `Retail`, `Production`, `Comptabilite`
- **Entite** : nom en PascalCase, ex. `FamRglt`
- **Table SQL** : ex. `RtlFamRglt`
- **Champ cle** : ex. `RgltFam`
- **Description** : ex. `Famille de reglement`

Le skill orchestre la generation etape par etape, avec validation a chaque checkpoint.

---

## Retour d'experience (RETEX)

Un fichier `RETEX-collaborateur.md` est fourni avec cette distribution.
C'est un **journal structure** de votre experience avec les skills.

Le fichier `RETEX-skills.md` est installe automatiquement a la racine de votre workspace.

**Claude remplit le RETEX au fur et a mesure**, pas en fin de session. Les declencheurs
sont definis dans votre `CLAUDE.md` (bloc `diva-skills:rules`). En pratique, vous devez
voir une nouvelle entree apparaitre dans `RETEX-skills.md` :

- a la fin de chaque invocation d'un skill **`divalto-devkit`** (entree "OK" si tout s'est bien passe, "KO" sinon) -- **pas** les skills d'autres plugins ;
- des qu'une friction est rencontree (script qui echoue, doc ambigue, comportement inattendu) ;
- a chaque checkpoint ou vous avez pris une decision metier non triviale ;
- a chaque fois qu'une idee d'amelioration emerge.

Chaque entree porte un identifiant unique (R-001, R-002...), une categorie
(`BUG-SKILL`, `BUG-DOC`, `ENV`, `CLAUDE-TOOL`, `SUGGESTION`) et une severite.
Si Claude oublie, rappelez-lui : "ajoute l'entree RETEX". Il ne doit pas demander
l'autorisation pour ecrire dans `RETEX-skills.md`.

**Vous n'avez rien a envoyer.** Les entrees sont poussees automatiquement en issues sur
le depot du devkit par le skill `pushing-retex-to-github` : c'est le canal de remontee,
et il ne demande aucun geste manuel.
Seules partent les entrees qui concernent le devkit : un champ `Skill(s)` qui ne cite que
des skills d'autres plugins ou des outils maison garde l'entree dans votre journal. Un
workspace dont l'envoi n'a jamais ete initialise n'envoie rien, et le dit a chaque ecriture
du RETEX.

**Si le fichier `RETEX-skills.md` manque** dans un workspace qui porte les signes d'un usage
du devkit (des sources DIVA, un `.gitignore` qui nomme ses fichiers, ou les fichiers deposes
par l'initialisation), un message le signale a l'ouverture de chaque nouvelle session (hook
`check_retex_present.py`) : lancer l'initialisation du devkit. Pour ne plus le voir sans
activer le RETEX, poser un fichier vide `.retex-desactive` a la racine du workspace -- ou dans
un dossier parent, ce qui fait alors taire tous les workspaces qu'il contient.

**Ce que le push a fait** est ecrit a cote du RETEX : `.retex-push.log` (trace ligne a ligne)
et `.retex-push.out.log` (sortie complete). Une issue creee sans ses labels (compte sans droit
`Triage`) y est signalee en erreur ; un push ulterieur fait avec ce droit pose les labels
manquants.

Votre retour d'experience permet d'identifier les frictions, corriger les bugs,
et ameliorer les templates de generation.

La version des skills installes est indiquee par Claude dans le champ `Version skills` du RETEX.
Cela permet de savoir rapidement si un probleme signale a deja ete corrige.

---

## Mettre a jour le plugin

Les skills evoluent : corrections, nouvelles pages, nouveaux skills. La mise a jour se fait
normalement par l'interface marketplace de Claude Code, ou en ligne de commande :

```
claude plugin update divalto-devkit@divalto
```

> **Le nom qualifie est obligatoire.** `claude plugin update divalto-devkit` repond
> « Plugin not found » -- verifie. Il faut la forme `<plugin>@<marketplace>`. La mise a
> jour cree un nouveau repertoire de version et demande un redemarrage pour s'appliquer.

> **Votre cle API diva-mcp n'est pas perdue.** La mise a jour installe un `.mcp.json`
> neuf, sans votre cle -- mais le repertoire de la version precedente reste en place, et
> un hook la reprend au demarrage de session suivant. Vous n'avez rien a faire.

> **Pourquoi cette section existe** : l'interface marketplace n'est pas toujours accessible
> depuis une session conversationnelle. La procedure manuelle ci-dessous est le **repli**.

### Procedure manuelle

```
# 1. Recuperer la derniere version du marketplace
cd <votre-clone-du-marketplace>
git pull

# 2. Reecrire le bloc de regles de CLAUDE.md (et CATALOG.md)
py plugins/divalto-devkit/instructions/install.py
```

Les skills eux-memes ne se mettent a jour que par `claude plugin update divalto-devkit@divalto` :
`install.py` ne touche pas aux skills.

`install.py` reecrit le bloc `diva-skills:rules` de votre `CLAUDE.md` **entre ses marqueurs**
(`<!-- diva-skills:rules -->` ... `<!-- /diva-skills:rules -->`) : ce que vous avez ecrit
ailleurs dans le fichier n'est pas touche.

### Verifier ce qu'on a reellement

```
py plugins/divalto-devkit/skills/discovering-skills/scripts/query_catalog.py overview
```

La premiere ligne annonce le nombre de skills installes -- « Panorama des skills DIVA
(N skills, M workflows) » -- et la suite les liste par workflow. Comparez ce compte a ce que
la version annonce : **un ecart signifie que la mise a jour n'a pas ete complete.**

> **Les corrections de regles n'arrivent que par la mise a jour.** Le bloc
> `diva-skills:rules` de votre `CLAUDE.md` est ecrit **a l'installation** : tant que vous ne
> relancez pas `install.py`, vous travaillez avec les regles de la version que vous aviez.
> C'est la raison la plus frequente d'un comportement corrige "qui persiste".

---

## Mode de fonctionnement des scripts

Chaque skill embarque ses propres scripts Python (aucune dependance externe entre skills).
Les scripts acceptent des parametres en ligne de commande et produisent du JSON en sortie.

> **Important** : dans Claude Code, toujours invoquer les skills via l'outil `Skill`.
> Ne pas appeler les scripts directement -- c'est reserve aux tests CLI hors Claude.

### Comment fonctionne un skill (a lire si « le skill ne fait que m'afficher sa doc »)

Invoquer un skill **charge ses instructions** dans le contexte de Claude. Un skill
**n'est pas** une fonction qui « prend des arguments et renvoie la sortie d'un
script » : c'est un **mode d'emploi** que **Claude lit, puis execute lui-meme** (il
lance les scripts Python via le terminal, en suivant ces instructions).

- **Ce qui est normal** : Claude commence par charger les instructions du skill --
  puis il **doit enchainer** sur l'action (generation, lint, compilation...).
- **Si Claude s'arrete a la doc** sans rien executer : dites-lui simplement
  « **execute, ne te contente pas d'afficher le README** ». Et notez-le en RETEX
  (categorie `CLAUDE-TOOL`) -- surtout si ca se reproduit, car un echec **reel** de
  chargement du skill releverait d'un bug Claude Code a remonter.
- **Vous, vous decrivez la tache** -- pas besoin de « passer des arguments » :
  « genere le RecordSql de l'entite X », « compile le projet », « lis le fichier
  ISAM Y ». Claude choisit le bon skill et lance ses scripts.

### Ou vivent les scripts, et pourquoi les exemples ne donnent pas de chemin complet

Les pages des skills ecrivent leurs commandes sous la forme
`py <skill>/scripts/<script>.py ...` : un chemin **relatif au repertoire des skills**.
C'est volontaire -- ce repertoire n'est pas au meme endroit selon la facon dont vous avez
installe le plugin, et aucune des deux formes completes n'est vraie chez tout le monde :

| Installation | Repertoire des skills |
|---|---|
| Marketplace (methode 1) | `~/.claude/plugins/cache/divalto/divalto-devkit/<version>/skills/` |
| Archive `install.py` (methode 2) | `<votre-projet>/.claude/skills/` |

Le chemin de la marketplace porte le **numero de version** : il change a chaque mise a
jour du plugin, donc aucune page ne peut l'ecrire en dur.

Claude, lui, n'a pas ce probleme : il a charge le skill, il sait d'ou, et il complete le
chemin tout seul. **C'est le mode d'emploi normal** -- vous decrivez la tache, Claude
lance les scripts.

Pour un **test CLI hors Claude**, placez-vous dans le repertoire des skills et lancez la
commande telle qu'elle est ecrite dans la page. Exemple avec `generating-recordsql` :

```
cd ~/.claude/plugins/cache/divalto/divalto-devkit/<version>/skills
py generating-recordsql/scripts/generate_rsql.py \
    --params --domaine Retail --entite FamRglt --table RtlFamRglt \
    --champ-cle RgltFam --description "Famille de reglement" \
    --output "output/rtlrsfamrglt.dhsq"
```

Pour retrouver `<version>` sans la chercher : `ls ~/.claude/plugins/cache/divalto/divalto-devkit/`.
