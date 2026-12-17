# x12-advisory-rules.md

Regles strictes d'usage des resultats Neo4j `diva-mcp`. Ces regles sont **obligatoires** -- leur violation constitue une regression metier critique.

## Le probleme : le graphe n'est pas le code du client

Le graphe est servi **par version** (X.7 a X.13) : on interroge celui de la version du projet, confirmee par l'utilisateur. Il decrit le standard livre de cette version, construit a une date donnee. Consequences :

- Le specifique et les add-ons du client n'y figurent pas
- Un correctif (service pack, hot fix) pose apres la construction du graphe peut avoir modifie une fonction ou une table
- Interroger une autre version que celle du projet rend des fonctions et des tables qui n'existent pas chez lui, ou en omet
- Un pattern frequent dans une version peut avoir disparu dans une autre (reecriture)

## Deuxieme dimension de fraicheur : retard sur les revisions

Au-dela de l'ecart entre versions, le graphe indexe une **revision donnee** du standard
et peut **retarder sur les ouvertures recentes** : une procedure introduite dans un service pack
recent peut etre **absente du graphe** sans avertissement, **meme sur la version indexee**.

Consequence operationnelle : un `search_code` ou un `get_call_graph` qui retourne `[]` sur un
programme **existant** ne prouve **pas** l'absence -- c'est peut-etre un simple retard
d'indexation. **Verifier dans les sources locales** (`grep` du `.dhsp`) avant de conclure a
l'absence d'un appel ou d'une procedure. C'est precisement le role de `searching-erp-sources`
(filet de verification dans le code du workspace).

Une **erreur** explicite du graphe (index absent, type inconnu de la base) ne prouve pas davantage
l'absence : c'est le graphe qui manque. Pour un module **livre compile sans source** (pas de
`.dhsp` a `grep`), la verification locale lit le bloc de prototypes de l'objet compile :
`searching-erp-sources`, script `extract_dhop_protos.py` -- signature exacte, commentaires du
developpeur compris.

## Regle 1 -- Marquage systematique

Toute valeur extraite de Neo4j porte obligatoirement :

```json
{
  "source": "diva-mcp-x12",
  "status": "X.12"
}
```

Le status evolue en phase 3 (verification dans le code du workspace) vers l'un de :
- `CONFIRME` -- present dans le code lu (specifique ou standard du workspace)
- `DISPARU` -- absent du code lu (refactor, renommage)
- `NOUVEAU` -- trouve dans le code lu, hors du graphe

Le statut ne porte pas de version : la version du standard lu est dans `scope.version_verifiee`.

## Regle 2 -- Disclaimers dans le rapport

Le JSON `candidates_x12.json` contient toujours :

```json
{
  "disclaimers": [
    "Graphe diva-mcp du standard <version interrogee> (advisory)",
    "Toute recommandation d'action doit etre verifiee par searching-erp-sources"
  ]
}
```

Si MCP indisponible, ajouter :

```
"Neo4j status = unavailable. La phase de verification dans le code du workspace devient source principale (searching-erp-sources en mode direct)."
```

Si une partie seulement des requetes a echoue, la consolidation passe d'elle-meme a `partial`, garde ce qui a repondu et ajoute « Neo4j status = partial : N requete(s) en echec sur M ... ».

## Regle 3 -- Jamais de garde-fou bloquant

Aucun script ou workflow ne doit **refuser** une modification sur la base d'une donnee du graphe. Exemples interdits :

- "La fonction X n'existe pas dans le graphe, donc on refuse de creer un appel a X"
- "La table Y n'a pas le champ Z dans le graphe, donc on refuse d'ajouter une reference a Z"

Toute contradiction apparente est a trancher par la phase 3 (code du workspace) ou par le developpeur.

## Regle 4 -- Bornes de requete

Toute requete Cypher executee par `querying-diva-graph` ou par l'orchestrateur LLM doit inclure :

- `LIMIT N` avec `N <= 25` (`N <= 15` pour les entites couteuses)
- Pas de `COLLECT` sans borne -- borne posee **apres** l'agregat (`collect(x) AS l` puis `l[..10]`) : `collect(x)[..10]` dans un `WITH` rend `null` sur ce moteur ([mcp-query-pitfalls.md](mcp-query-pitfalls.md), section 5.5)
- Timeout cote MCP : si une requete traine > 30 s, l'orchestrateur annule et continue sans ce resultat

## Regle 5 -- Read-only

Ce skill utilise **exclusivement** l'outil de lecture `mcp__plugin_divalto-devkit_diva-mcp__query_cypher` (nom stable). Le MCP `diva-mcp` est **en lecture seule** : `query_cypher` **rejette toute ecriture** (CREATE/MERGE/SET/DELETE/DROP...) -- modifier le graphe depuis un skill de lecture introduirait de toute facon une inconsistance. Aucune exception.

## Regle 6 -- Degradation gracieuse obligatoire

Si le MCP est inaccessible (deconnexion, timeout global, aucune requete qui reponde), le skill **ne plante pas**. Il retourne un `candidates_x12.json` vide avec `neo4j_status: "unavailable"` et permet a la phase 3 de prendre le relais en mode "recherche directe dans le code du workspace". Si une partie seulement echoue, il garde ce qui a repondu (`partial`) et la phase 3 elargit sa recherche comme en mode direct. Une reponse d'erreur rangee dans les resultats bruts ne le fait pas planter.

Test recommande : scenario `neo4j-indispo` dans `evals.json`.

## Regle 7 -- Pas de cache local

Les resultats Neo4j ne sont pas caches entre les appels. Chaque demande relance le pipeline complet. Raison : le graphe peut etre rafraichi entre deux sessions, et un cache local entrainerait un decalage supplementaire graphe / code / cache.

## Regle 8 -- Distribution : diva-mcp est une dependance optionnelle

Ce skill **est distribue** dans le zip des skills DIVA, mais sa dependance au MCP `diva-mcp` est **optionnelle** :

- Le skill lui-meme ne contient aucun secret
- Le token du MCP reside uniquement dans `.mcp.json` (non distribue)
- Chez un collaborateur qui n'a pas configure `diva-mcp`, les invocations MCP echouent : l'orchestrateur passe `--neo4j-status unavailable` (mode direct) -- le script ne peut pas le deviner, il n'appelle jamais le MCP

**Consequence cote orchestrateur `analyzing-diva-request`** : il gere la degradation gracieuse automatiquement. Le rapport final porte la mention "Couverture Neo4j : absente" et `searching-erp-sources` cherche les keywords techniques puis les 5 premiers keywords metier dans le code du workspace (specifique et standard).

**Installation cote collaborateur** : si le collaborateur souhaite activer la recherche Neo4j, il doit configurer `.mcp.json` avec une URL `diva-mcp`. Sans cette configuration, le skill fonctionne quand meme en mode degrade.

## References

- [cypher-recipes.md](cypher-recipes.md) -- recettes, limites APOC et equivalents sans APOC
- [mcp-query-pitfalls.md](mcp-query-pitfalls.md) -- pieges de requetage, corps de programme protege
- skill `searching-erp-sources`, page `reference/search-strategies.md` -- cadrage de la recherche dans les sources
