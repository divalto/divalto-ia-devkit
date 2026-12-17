# Verification post-installation et operation de diva-mcp

A lire **apres** avoir ecrit les credentials et redemarre Claude Code, si les outils
`mcp__...diva-mcp__*` ne repondent pas comme attendu.

---

## 1. Diagnostic : diva-mcp est-il charge ?

Apres un redemarrage **complet**, verifier le journal de Claude Code (`main.log`).

- Localisation typique (Windows) : repertoire de logs de l'application Claude Code
  (selon la version installee).
- Chercher les marqueurs, sur la ligne mentionnant `divalto-devkit` / `diva-mcp` :
  - `Shadowing with no-ops to prevent SDK double-load`
  - `remote: 0`

**Si l'un de ces marqueurs est present** : Claude Code a **neutralise** le serveur MCP
HTTP distant declare par le plugin. Les outils `mcp__...diva-mcp__*` ne seront pas
disponibles, **meme avec des credentials corrects**. Passer aux sections suivantes.

**Si aucun marqueur** : le probleme est ailleurs -- cle invalide (-> 401), URL
injoignable, ou `.mcp.json` pas patche (relancer le workflow du skill).

---

## 2. Piege BOM sur `settings.json` (PowerShell)

Une edition de `~/.claude/settings.json` via **PowerShell** ajoute souvent un **BOM
UTF-8** (octets `EF BB BF`) en tete de fichier. Claude Code echoue alors au parsing
(`Unexpected token BOM`) et **desactive silencieusement** `enableAllProjectMcpServers`
/ `enabledMcpjsonServers`.

- Detecter : ouvrir le fichier en binaire ; s'il commence par `EF BB BF`, le BOM est la.
- Corriger : reecrire le fichier **sans BOM** (UTF-8 simple). En PowerShell, utiliser
  `[System.IO.File]::WriteAllText($chemin, $contenu)` (n'ecrit pas de BOM), **pas**
  `Out-File` / `Set-Content` par defaut.

---

## 3. Redemarrage complet (obligatoire)

Fermer la fenetre ne suffit pas : Claude Code peut laisser des processus actifs. Fermer
**tous** les processus Claude (gestionnaire des taches Windows), puis relancer. Le
`.mcp.json` et `settings.json` ne sont relus qu'au demarrage.

---

## 4. « Shadowing » -- DEPENDANT DE LA VERSION DE CLAUDE CODE

> Le « shadowing with no-ops » est un comportement **du systeme de plugins de Claude
> Code** (protection anti double-load des MCP distants), **pas** un defaut du skill.
> Aucun contournement n'est documente ici : **confirmer la procedure officielle
> d'activation aupres de l'equipe IA Divalto.**

Verifier le chargement : les outils `mcp__plugin_divalto-devkit_diva-mcp__*` apparaissent et
`get_schema` (avec une `version`) repond. Tester par `get_schema` seul : un outil d'apercu
(`get_program_overview`...) peut rendre une erreur de couche absente (« Type with name 'File'
was not found ») alors que la cle est bonne -- c'est le serveur qui ne sert pas cet outil,
pas la cle. Une cle refusee se lit 401 / unauthorized, sur tous les outils.

---

## 5. Garde-fou de version ERP (hook `check_mcp_version.py`)

Tout appel a un outil `mcp__...diva-mcp__*` doit porter une `version` (ou `versions`)
ERP **valide** (X.7 -> X.13) et **validee par l'utilisateur**. Ce n'est pas une
contrainte du serveur : c'est un garde-fou contre une reponse rendue pour la mauvaise
version. En **migration** (ex. X.9 -> X.13), on peut vouloir interroger l'existant *ou*
la cible -- l'intention **n'est pas deductible automatiquement**, d'ou la validation.

Comportement attendu cote Claude :

- Si la version n'a pas encore ete fixee, **proposer les versions plausibles via
  `AskUserQuestion`** (version installee + cible de migration le cas echeant) et laisser
  l'utilisateur **choisir**. Ce choix est l'action de validation.
- Une version **tapee** par l'utilisateur (« ... en X.13 ») vaut aussi validation.
- La confirmation vaut pour **toute la session** : une version validee n'est plus
  redemandee ; seule une version **encore jamais mise en jeu** declenche une nouvelle
  confirmation (1 fois par version, par session).

Le hook **bloque** (et renvoie un message d'aide) tant que la version n'est pas presente,
valide et confirmee. Il n'affiche pas lui-meme de question : c'est Claude qui pose
l'`AskUserQuestion` suite au message de blocage. Le message **propose** la version que designe
le `repobjet` du workspace, ou celle d'un service pack cite (numerotation 2NN -> X.(NN-10)),
avec sa preuve : une proposition, jamais une confirmation.

Ce qui ne vaut **pas** confirmation : un nom de workspace ou de pack (`client_x12`,
`v2026_erpX12_sp222e`) -- le partenaire nomme ses repertoires comme il veut ; une version
citee par un rappel systeme (CLAUDE.md, memoire).

Cas particuliers :

- **Sous-agent** : il ne peut pas poser la question. L'agent principal fait confirmer la
  version, puis la transmet dans la consigne du sous-agent : la confirmation de l'utilisateur
  vaut pour lui, la consigne seule ne vaut rien. Bloque,
  un sous-agent rend la main a l'agent principal.
- **Documentation du langage** (`search_documentation`) et **schema** (`get_schema`) : version
  exigee et couverte, sans confirmation -- le langage ne depend pas de la version de l'ERP.
- **Projet anterieur a X.7** : diva-mcp ne le couvre pas ; le code se lit dans les sources du
  standard de sa version (`searching-erp-sources`), le langage dans la documentation d'une
  version couverte, en le disant.
