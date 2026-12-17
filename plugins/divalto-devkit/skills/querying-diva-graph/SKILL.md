---
name: querying-diva-graph
description: >
  Interroge le graphe diva-mcp de la version du projet (advisory) pour explorer le standard
  ERP Divalto. Produit une liste priorisee de candidats (programs, fonctions, tables,
  entites, relations) a partir d'un request.json issu du parser de demande. Toutes les
  sorties portent un disclaimer qui nomme la version interrogee et sont destinees a etre verifiees
  dans le specifique et le standard du workspace par le skill searching-erp-sources. A utiliser a partir d'un
  `request.json` pour obtenir une liste priorisee de candidats avant verification dans
  les sources. Gere la degradation gracieuse si diva-mcp est indisponible (rapport avec
  candidates vides et `neo4j_status: unavailable`) ou ne repond qu'en partie (`partial`, ce
  qui a repondu est garde), et dit comment lire un echec d'outil avant d'en conclure une panne.
---

# Querying DIVA Graph

## Contenu

- Utilisation rapide
- Appeler un outil diva-mcp
- Mode generate : produire les requetes Cypher
- Mode consolidate : fusionner les resultats bruts
- Templates Cypher
- Disclaimers obligatoires
- Degradation gracieuse (MCP indispo)
- Pièges d'interrogation MCP
- Scripts disponibles
- References

---

## Utilisation rapide

Le workflow complet se fait en **deux appels** orchestres par le LLM :

### Etape 1 -- generer les requetes

```
py querying-diva-graph/scripts/query_neo4j.py \
    --mode generate --request request.json
```

Sortie : liste de requetes Cypher parametrees (stdout JSON). L'orchestrateur LLM les execute via `mcp__plugin_divalto-devkit_diva-mcp__query_cypher` (nom d'outil stable -- PAS `read_neo4j_cypher` ni un prefixe UUID), **avec `version=`** : la version du projet, confirmee par l'utilisateur une fois pour la session (regle R-17 du skill `understanding-integrator-workspace`). Le graphe est servi par version, de X.7 a X.13, et il change de l'une a l'autre ; avant X.7, le dire et passer aux sources.

### Etape 2 -- consolider les resultats

```
py querying-diva-graph/scripts/query_neo4j.py \
    --mode consolidate --request request.json --results raw_results.json --version <version confirmee>
```

Sortie : `candidates_x12.json` avec programs, fonctions, tables, entites priorisees et disclaimers.

---

## Appeler un outil diva-mcp

Dans une session ou les outils MCP sont **differes** (Claude connait leur nom, pas leurs parametres), charger leur schema avant le premier appel, en une seule recherche `ToolSearch` (`select:` suivi des noms complets des outils), limitee aux outils de la tache -- ici `query_cypher` et `get_schema`. Ne jamais deviner le nom d'un parametre : il change d'un outil a l'autre.

Avant de croire un outil de haut niveau, lire une fois `get_schema` : il donne le compte de chaque etiquette chargee -- une etiquette a 0 fait echouer ou rendre vide les outils qui s'appuient dessus. Trois formes d'echec, a ne pas confondre ([reference/mcp-query-pitfalls.md](reference/mcp-query-pitfalls.md), section 5.2) :
- `An error occurred invoking '<outil>'.` sans detail : appel mal forme. Charger le schema de l'outil, corriger les arguments, relancer **une** fois -- ce n'est pas une panne ;
- une erreur qui porte sa cause (`Type with name 'File' was not found`, `not found`) : le serveur a repondu, l'outil vise une couche absente. Repli : `query_cypher` sur les etiquettes reelles ;
- `[]` sans erreur : ne prouve pas une absence tant que le compte de l'etiquette interrogee n'est pas lu.

---

## Mode generate : produire les requetes Cypher

Le script lit `request.json`, selectionne les templates pertinents selon les keywords detectes, et genere les requetes Cypher prêtes a executer.

Les templates sont dans `scripts/templates/queries/` :

| Template | Declencheur (dans request.json) | Variable Cypher |
|----------|--------------------------------|-----------------|
| `by_keyword.cypher` | `keywords_techniques` non vide | `$keyword` (un appel par keyword) |
| `by_module.cypher` | `domaine_pressenti` non null | `$module_prefix` |
| `accesses_table.cypher` | `donnees` contient nom MAJUSCULE | `$table_name` |
| `callers_of.cypher` | `keywords_techniques` contient un nom de routine (PascalCase, ou a soulignes : `Piece_Imprimer`) | `$function_name` (les deux cotes en minuscules : le `name` d'une `Routine` garde sa casse) |
| `dynamic_callers_of.cypher` | idem `callers_of` -- appelants dynamiques : `CALLS` de `mode` `'dynamic'` | `$function_name` (idem) |
| `xmt_callers_of.cypher` | idem `callers_of` -- appelants transactionnels : `CALLS` de `mode` `'xmt'` entre `Routine` | `$function_name` (les deux cotes en minuscules : le `name` d'une `Routine` garde sa casse) |
| `similar_entity.cypher` | `donnees` contient 1+ element | `$entity_pattern` |

Chaque requete est parametree avec `LIMIT 25` (voir `reference/x12-advisory-rules.md`).

## Mode consolidate : fusionner les resultats bruts

Le script attend en `--results` un JSON de la forme :

```json
{
  "by_keyword:famille": [ { /* rows Neo4j */ } ],
  "by_module:RT_": [ { /* rows */ } ],
  ...
}
```

(Les cles sont `<template_name>:<parameter_value>`, l'orchestrateur LLM genere ces cles apres execution MCP.) Une requete en echec garde sa reponse d'erreur telle quelle (`{"error": "..."}`), **jamais** `[]` : `[]` veut dire « le graphe a repondu, rien trouve ».

La consolidation :
- Deduplique par `program.name` / `function.name` / `table.name`
- Additionne les scores (plus une entite apparait dans plusieurs requetes, plus elle est pertinente)
- Ajoute `disclaimers` systematiques ; une liste d'appelants coupee par son `LIMIT` (recette qui rend `total_appels`) y est dite, avec `coupee_sur` dans `query_trace`
- Retourne `candidates_x12.json` (format decrit dans [reference/x12-advisory-rules.md](reference/x12-advisory-rules.md))

---

## Templates Cypher

Les 7 templates couvrent les cas d'usage principaux :

| Fichier | Cas d'usage |
|---------|-------------|
| `by_keyword.cypher` | Fichiers (`File`) dont le nom, ou celui d'une de leurs routines, contient un mot-cle |
| `by_module.cypher` | Lister les fichiers d'un module ERP (`File` -> `BELONGS_TO_MODULE` -> `ERPModule`) |
| `accesses_table.cypher` | Fichiers dont une routine accede a une table (`Routine` -> `ACCESSES_TABLE` -> `DictTable`, nom ou nom SQL) |
| `callers_of.cypher` | Appelants statiques d'une routine (`CALLS` de `mode` `'static'`) |
| `dynamic_callers_of.cypher` | Appelants dynamiques (`CALLS` de `mode` `'dynamic'`) -- invocations non resolues statiquement |
| `xmt_callers_of.cypher` | Appelants via pattern transaction XMT (`CALLS` de `mode` `'xmt'`), avec la declaration appelee (`callee_file`) et le total des appels (`total_appels` : plus grand que le nombre de lignes, la liste est coupee) |
| `similar_entity.cypher` | Tables de dictionnaire proches d'un nom (`DictTable` : nom ou nom SQL), avec leurs champs -- le graphe ne porte pas d'entite metier |

Voir `reference/cypher-recipes.md` pour les details et les limites.

---

## Disclaimers obligatoires

Tout candidat retourne par ce skill porte les champs :

- `source: "diva-mcp-x12"`
- `status: "X.12"` (a passer en CONFIRME/DISPARU/NOUVEAU par la phase 3)

Ce sont des **codes** historiques du statut « vu dans le graphe », pas une version : la version interrogee est `version_graphe` (option `--version`).

Le JSON de sortie contient toujours une section `disclaimers` :

```json
{
  "disclaimers": [
    "Graphe diva-mcp du standard X.13 (advisory)",
    "Toute recommandation d'action doit etre verifiee par searching-erp-sources"
  ]
}
```

Voir `reference/x12-advisory-rules.md` pour les regles d'usage strict.

---

## Degradation gracieuse (MCP indispo)

**Panne partielle** -- une partie des requetes echoue : la consolidation normale suffit. Elle compte les reponses d'erreur, garde ce qui a repondu et passe d'elle-meme `neo4j_status` a `partial` (« N requete(s) en echec sur M » dans les `disclaimers`), ou a `unavailable` si aucune n'a repondu. La verification dans le code du workspace couvre le trou, avec une recherche elargie comme en mode direct.

**Panne totale** -- le MCP est deconnecte ou ne repond a aucune requete. Un `An error occurred invoking` n'en est pas une avant d'avoir verifie les arguments (section « Appeler un outil diva-mcp »). L'orchestrateur invoque :

```
py querying-diva-graph/scripts/query_neo4j.py \
    --mode consolidate --request request.json --results "{}" \
    --neo4j-status unavailable
```

Le script retourne un `candidates_x12.json` vide avec :
- `neo4j_status: "unavailable"`
- `disclaimers` incluant "Neo4j status = unavailable. La phase de verification dans le code du workspace devient source principale (searching-erp-sources en mode direct)."
- Tous les tableaux de candidats vides

L'orchestrateur continue avec `searching-erp-sources` en mode "recherche directe" dans le workspace (sans orientation Neo4j).

---

## Pièges d'interrogation MCP (à connaître)

Les outils diva-mcp ont des comportements qui induisent en erreur -- détail, dates de vérification et contournements dans [reference/mcp-query-pitfalls.md](reference/mcp-query-pitfalls.md) :

- **Lire un échec** : le compte de l'étiquette dans `get_schema` d'abord ; message opaque = arguments, erreur détaillée = couche absente (repli `query_cypher`), `[]` ne prouve rien (section 5).
- **Schéma courant** : `Routine`, `File`, `DictTable`, `DictChamp` ; les étiquettes d'avant (`Function`, `Procedure`, `Program`, `DObj`, `DbTable`…) sont à 0. Avant d'écrire du Cypher, une requête de découverte ancrée sur une clé : `MATCH (f:File {key: 'File:gttt545.dhsp'})-[:CONTAINS]->(r:Routine) WITH r LIMIT 1 RETURN keys(r)` (sections 1 et 5.1).
- **Casse** : le `name` d'une `Routine` ou d'une `DictTable` garde sa casse ; comparer les deux côtés en minuscules dans le `WHERE`, jamais d'expression dans `{name: ...}` (section 5.4).
- **Propriétés réelles** : `Routine.file` / `line_start`, `DictTable.nomodbc` (pas d'`entity`, pas de libellé) ; le libellé d'une table est dans son dictionnaire `.dhsd` (section 5.3).
- **Agrégat tranché** : `collect(x)[..10]` rend `null` ; agréger puis trancher (section 5.5).
- **`get_table_schema`** : lui passer la table (`Ent`, `dico="gtfdd"`) ou son nom SQL, pas le dictionnaire ; un `not found` ne prouve pas l'absence (section 3).
- **`body` protégé** : sur les programmes `xxpm*`/`xxpp*`, `body` = « Programme protégé, non livré. ». Analyser via les **ouvertures `xxtt*`/`xxtm*`** (livrées), pas via les `xxpp*`/`xxpm*` ; leur signature reste lisible par `HAS_PARAM` (section 4).
- **Champs génériques `CEx`** : leur libellé n'est que « Code enregistrement N » ; le sens est dans le `sql_name` que rend `get_table_schema` (le NomOdbc local du `[PROPLOC]`), à défaut dans le module check `cctmchk*` (section 3).
- **`get_screen_commands`** : un item de menu sans `stop_handlers` n'est pas un item non câblé ; une réponse tronquée se lit par `_truncated` et `summary` (section 6).

---

## Scripts disponibles

```
scripts/query_neo4j.py                       # Mode generate + mode consolidate
scripts/templates/queries/
  by_keyword.cypher
  by_module.cypher
  accesses_table.cypher
  callers_of.cypher
  dynamic_callers_of.cypher
  xmt_callers_of.cypher
  similar_entity.cypher
tests/                                       # py -B tests/<fichier>.py
```

Les `.cypher` sont des templates texte avec `$variable`. Le script les formate en Cypher executable pret pour le MCP.

---

## References

- `reference/cypher-recipes.md` -- recettes detaillees par cas d'usage (copier-coller vers le MCP)
- `reference/x12-advisory-rules.md` -- regles d'usage advisory-only et format des disclaimers
- `reference/mcp-query-pitfalls.md` -- lire un échec, propriétés réelles, casse, pièges des outils diva-mcp (get_schema / get_table_schema / body protégé) et recettes de repli
