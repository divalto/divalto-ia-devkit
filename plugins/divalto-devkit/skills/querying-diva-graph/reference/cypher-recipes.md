# cypher-recipes.md

Recettes Cypher exploitees par `querying-diva-graph`. Les limites APOC et leurs equivalents sans APOC sont plus bas dans cette page. Les pieges de requetage vivent dans [mcp-query-pitfalls.md](mcp-query-pitfalls.md), les regles d'usage du graphe dans [x12-advisory-rules.md](x12-advisory-rules.md).

## Conventions

- Toutes les requetes incluent `LIMIT` (15 a 25) -- aucune requete ouverte ; une recette qui rend son total (`total_appels`) et se dit coupee se relance avec un `LIMIT` egal a ce total
- Le graphe courant (schema `mcp-1`, `get_schema`) : une routine est un noeud `Routine` (`kind` = procedure | function | main, `file` = son source), un fichier un noeud `File`, une table de dictionnaire un noeud `DictTable`, un champ un `DictChamp` ; un appel est une relation `CALLS` de `mode` `static`, `dynamic` ou `xmt`. Une etiquette par motif (piege `LABELS`) : jamais `(n:A OR n:B)`
- Le `name` d'une `Routine` ou d'une `DictTable` garde sa casse (`A5_Log_Ano`, `Cli`) : comparer en minuscules **des deux cotes**, `toLower(r.name) = toLower('<valeur>')` ; `File.name` est en minuscules, avec son extension (`gtpm000.dhsp`)
- Le noeud deja lie s'ecrit en premier dans un `MATCH` (ArcadeDB planifie depuis le premier noeud, piege `P3`) ; une `DictTable` se filtre sur les dictionnaires courants (`is_version = false`, piege `VERSIONS`)
- **Mesure du 2026-10-20** : les anciennes etiquettes (`Program`, `Function`, `Procedure`, `DObj`, `DbTable`, `DbField`, `RecordSQL`, `Const`) et relations (`XMT_CALL`, `DYNAMIC_CALL`) sont a 0 en X.13 comme en X.12 : les recettes qui les interrogeaient ne rendaient rien. Les sept ci-dessous sont reecrites et rejouees au serveur (X.13), chacune avec son exemple
- Les colonnes rendues gardent leurs noms (`name`, `domain`, `path_x12`, `caller_name`, `program_name`...) : `query_neo4j.py` les consolide sans changement. Leurs valeurs ont change de forme : `name` et `program_name` sont des noms de fichier avec leur extension (`gtpm000.dhsp`, `wmez039_sql.dhsf`), `domain` un module en minuscules (`achat-vente`), `path_x12` le chemin du fichier relatif a la racine du corpus (`achat-vente/source/dav/gtpm000.dhsp`). `searching-erp-sources` (`verify_x13.py`) et `building-preaction-report` (`build_report.py`) acceptent ces formes
- Les resultats sont **advisory** (graphe de la version interrogee) -- marquage systematique dans le JSON consolide

## 7 templates

Chaque recette est le corps du gabarit `scripts/templates/queries/<nom>.cypher` (commentaires `//` en moins).

### by_keyword -- fuzzy search sur noms

```cypher
MATCH (f:File)
WHERE toLower(f.name) CONTAINS toLower('$keyword')
OPTIONAL MATCH (f)-[:BELONGS_TO_MODULE]->(m:ERPModule)
RETURN f.name AS name, coalesce(m.name, 'unknown') AS domain, f.path AS path_x12
LIMIT 25
UNION
MATCH (r:Routine)
WHERE toLower(r.name) CONTAINS toLower('$keyword')
MATCH (r)<-[:CONTAINS]-(f:File)
OPTIONAL MATCH (f)-[:BELONGS_TO_MODULE]->(m:ERPModule)
RETURN f.name AS name, coalesce(m.name, 'unknown') AS domain, f.path AS path_x12
LIMIT 25;
```

Usage : decouvrir des fichiers par leur nom ou par celui de leurs routines ("famille", "reglement", "rtl"). Rejoue (X.13, `contremarque`) : 14 fichiers, dont `gtppctm310.dhsp`, remontes par leurs routines. Chaque branche porte son `LIMIT 25` : un `LIMIT` final ne borne que la derniere branche d'un `UNION` (mesure, X.13 : sans lui, `gtpp` rendait les 288 fichiers de la branche `File` ; avec, 30 lignes).

### by_module -- fichiers d'un domaine

```cypher
MATCH (f:File)-[:BELONGS_TO_MODULE]->(m:ERPModule)
WHERE f.name STARTS WITH toLower(replace('$module_prefix', '_', ''))
   OR toLower(m.name) = toLower('$module_prefix')
RETURN f.name AS name, m.name AS domain, f.path AS path_x12
ORDER BY name
LIMIT 25;
```

Usage : lister les fichiers d'un domaine (RT_, GT_, CC_...) ou d'un module ERP nomme (`achat-vente`). `ERPModule` n'a que `key` et `name` : le prefixe d'un domaine est celui du nom de ses fichiers. Rejoue (X.13, `GT_`) : 25 fichiers `gt*` d'`achat-vente` (4 427 fichiers dans ce module).

### accesses_table -- qui touche une table

```cypher
MATCH (t:DictTable)
WHERE t.is_version = false
  AND (toLower(t.name) = toLower('$table_name') OR toLower(t.nomodbc) = toLower('$table_name'))
MATCH (t)<-[:ACCESSES_TABLE]-(r:Routine)
MATCH (r)<-[:CONTAINS]-(f:File)
OPTIONAL MATCH (f)-[:BELONGS_TO_MODULE]->(m:ERPModule)
RETURN DISTINCT f.name AS name, m.name AS domain, f.path AS path_x12, t.dico AS dico
ORDER BY name
LIMIT 25;
```

Usage : impact analysis sur une table (qui accede a CLI, RTFTAB, etc.) -- par son nom (`Cli`, qui est aussi celui de la table SQL, `CLI`) ou son NomOdbc (`Client`). Rejoue (X.13, `CLI`) : 25 fichiers (la table `Cli` de `gtfdd` est lue par 332 routines).

### callers_of -- remonter les appelants

```cypher
MATCH (callee:Routine)
WHERE toLower(callee.name) = toLower('$function_name')
MATCH (callee)<-[c:CALLS]-(caller:Routine)
  WHERE c.mode = 'static'
RETURN caller.name AS caller_name, caller.file AS program_name,
       caller.kind AS caller_kind, c.resolution AS resolution
ORDER BY caller_name LIMIT 25;
```

Usage : impact analysis sur une fonction (Check_*, Get_*, Construire_*). Rejoue (X.13, `A5_Log_Ano`) : 25 appelants (273 en tout). Un appel depuis du code hors routine part d'un `File` (`File-[:CALLS]->Routine`) : il n'est pas rendu ici.

### dynamic_callers_of -- appelants dynamiques

```cypher
MATCH (callee:Routine)
WHERE toLower(callee.name) = toLower('$function_name')
MATCH (callee)<-[c:CALLS]-(caller:Routine)
  WHERE c.mode = 'dynamic'
RETURN caller.name AS caller_name, caller.file AS program_name,
       caller.kind AS caller_kind, c.call_type AS call_type
ORDER BY caller_name LIMIT 25;
```

Usage : completer `callers_of` (statique) par les invocations dynamiques -- utile pour impact analysis exhaustif. Volumes au graphe X.13 : 3 321 appels dynamiques resolus vers une `Routine`, contre 345 401 statiques (1 %) -- la plupart des fonctions n'ont aucun appelant dynamique. Un appel dynamique **non resolu** aboutit a un `DynamicCallSite` (195), nomme « dyn-call @ <ligne> » : il ne porte pas le nom de la cible, aucune recherche par nom ne le trouve. Rejoue (X.13, `Sort_Liste_Ctax`) : 16 appelants.

### xmt_callers_of -- appelants XMT (transactions)

```cypher
MATCH (callee:Routine)
WHERE toLower(callee.name) = toLower('$function_name')
MATCH (callee)<-[r:CALLS]-(caller:Routine)
  WHERE r.mode = 'xmt'
WITH count(r) AS total_appels
MATCH (callee:Routine)
WHERE toLower(callee.name) = toLower('$function_name')
MATCH (callee)<-[r:CALLS]-(caller:Routine)
  WHERE r.mode = 'xmt'
RETURN caller.name AS caller_name, caller.file AS program_name,
       caller.kind AS caller_kind, callee.file AS callee_file,
       r.xmt_function AS xmt_function, r.resolution AS resolution,
       total_appels
ORDER BY program_name, caller_name LIMIT 25;
```

Usage : identifier les invocations via le pattern transaction Divalto (`xmt_call`, `g3_xmt_call`, `tnt_xmt_call`, `ga_xmt_call`, `xmt_call_sql`, ...). Volume au graphe X.13 : 13 588 appels transactionnels (`CALLS` de `mode` `'xmt'`). Complete `callers_of` et `dynamic_callers_of` pour une couverture d'impact analysis complete.

**Deux colonnes a lire avant de conclure** (mesures du 2026-11-03, X.13) :

- **`total_appels`** compte tous les appels. Plus grand que le nombre de lignes rendues, la liste est
  coupee par le `LIMIT`, et l'appelant qui compte peut etre dans la partie coupee : `ENT_Write_Av` a
  48 appels transactionnels, la recette en rend 25, et `Maj_Entete` de `gtpppce000.dhsp` (le
  programme de saisie des pieces) n'en fait pas partie. Relancer alors la meme requete avec un
  `LIMIT` egal a `total_appels`. `query_neo4j.py` le signale : `coupee_sur` dans `query_trace`, et
  une ligne dans `disclaimers`.
- **`callee_file`** nomme la declaration a laquelle le graphe rattache l'appel. Un meme nom est
  souvent declare par plusieurs fichiers, et le graphe ne departage pas : les 48 appels de
  `ENT_Write_Av` sont rattaches a `gtttpce000.dhsp` (resolution `module`), alors que 24 fichiers
  declarent ce nom, dont `gttt150.dhsp`, `gttt542.dhsp` et `wmtt642.dhsp`, de la famille de trois des
  appelants (`gtpp150`, `gtpp542`, `wmpp642`) ; les 6 appels de `Bb_chargement_ap` sont rattaches a
  `ggtt003.dhsp` (resolution `fallback`, par le nom seul), ceux de `ggpp004.dhsp` compris, alors que
  `ggtt004.dhsp` declare le meme nom. Le rattachement ne dit donc pas, a lui seul, quelle declaration
  est appelee.

> **Pourquoi cette forme.** Dans le graphe courant (X.13 comme X.12), une routine est un noeud
> `Routine`, dont le `name` garde sa casse (`Remplir_Wmtnt028`) -- d'ou `toLower` des deux cotes --,
> et un appel transactionnel est une relation `CALLS` de `mode` `'xmt'`. L'ancienne recette cherchait
> des labels `Function` / `Procedure` / `Program` et une relation `XMT_CALL` : 0 noeud, 0 relation en
> X.13 comme en X.12, elle ne rendait rien. Mesure : la recette ci-dessus rend les 2 appelants de
> `Remplir_Wmtnt028` (`wmttrf028.dhsp`, par `tnt_xmt_call`), l'ancienne une liste vide. Le gabarit
> `scripts/templates/queries/xmt_callers_of.cypher` porte la meme requete.

> **`get_call_graph` ne suffit PAS pour l'impact analysis** -- mais il rend bien les appels
> transactionnels : pour un programme, l'outil MCP separe les trois modes de `CALLS` --
> `outgoing_calls` / `incoming_calls` (statiques), `outgoing_xmt_calls` / `incoming_xmt_calls` (avec
> `xmt_function`), `outgoing_dynamic_calls`. Verifie le 2026-11-03 (X.13) :
> `get_call_graph(wmttrf028.dhsp, outgoing)` rend les deux appels `tnt_xmt_call` vers
> `Remplir_Wmtnt028`, et `get_call_graph(ggtt003.dhsp, incoming)` les appels de `ggpp003` vers
> `Bb_chargement_ap`. Ce qui le borne : il part d'un **programme**, et ses listes sont plafonnees
> (200 appels statiques, 100 transactionnels ou dynamiques, d'apres la description de l'outil).
> **Couverture complete** d'une routine sur tout le graphe = `callers_of` (`CALLS` de `mode` `'static'`) **+** `dynamic_callers_of`
> (`'dynamic'`) **+** `xmt_callers_of` (`CALLS` de `mode` `'xmt'`) via `query_cypher`, **complete par un `grep`** du nom de procedure
> dans les sources locales (cote programme appelant, le grep retrouve les cibles `TNT_Xmt_Call`
> **d'un source livre**). Un appelant livre compile seul echappe au grep : au graphe X.13, 56
> des 57 fichiers qui appellent par `TNT_Xmt_Call` (dont 53 programmes Telnet `*pprf*`) n'ont pas
> de source dans le pack -- une recherche vide n'y prouve rien (`searching-erp-sources`, "Ce qu'une
> recherche dans les sources ne prouve pas").

### similar_entity -- tables proches

```cypher
MATCH (t:DictTable)
WHERE t.is_version = false
  AND (toLower(t.name) CONTAINS toLower('$entity_pattern')
       OR toLower(t.nomodbc) CONTAINS toLower('$entity_pattern'))
OPTIONAL MATCH (t)-[:HAS_FIELD]->(c:DictChamp)
WITH t, collect(DISTINCT c.name) AS all_fields
RETURN t.name AS entity_name, t.nomodbc AS nomodbc, t.dico AS dico, all_fields[..10] AS fields
ORDER BY CASE WHEN toLower(nomodbc) = toLower('$entity_pattern') THEN 0
              WHEN toLower(entity_name) = toLower('$entity_pattern') THEN 1 ELSE 2 END, nomodbc
LIMIT 15;
```

La table de ce nom sort en tete : sans ce tri, `ENT` etait noye par les tables qui contiennent « ent ».

Agreger d'abord, trancher ensuite : `collect(...)[..10]` dans le `WITH` rend `fields` **toujours nul**
sur ce moteur (voir [mcp-query-pitfalls.md](mcp-query-pitfalls.md), section 5.5).

Usage : trouver des tables comparables (Client, Article, FamRglt), par leur nom ou leur NomOdbc, avec leurs premiers champs. `DictTable` n'a **pas** de propriete d'entite metier : `entity_name` porte le nom de la table (`T017`, qui est aussi celui de la table SQL), `nomodbc` son NomOdbc (`Table_Depot`). Rejoue (X.13, `DEPOT`) : 7 tables, dont `T017` (`Table_Depot`, `gtfdd`).

## Limitations connues

| Limitation | Impact | Reference |
|-----------|--------|-----------|
| Graphe d'une version, pas le code du client | Faux positifs/negatifs sur le specifique et sur une autre version | constat de ce skill |
| Champs d'un RecordSql partiels | `SELECTS_FIELD` ne porte que les champs qu'une vue selectionne explicitement (la vue `Avenant` de `gtrsproj` : aucun) : le `.dhsq` fait foi | remesure 2026-10-21 |
| Procedures de catalogue refusees | `query_cypher` refuse `CALL apoc.meta.schema()` et `CALL db.labels()` (resultats synthetiques sur ArcadeDB) : l'introspection passe par `get_schema` | remesure 2026-10-21 |
| Surcharge d'un module `.dhsp` non portee | Le graphe porte celle d'un fichier de vues (`RecordSqlFile.overwritten_by`), pas celle d'un module : detection = grep dans le code du workspace (searching-erp-sources) | remesure 2026-10-21 |
| `get_call_graph` part d'un programme, listes plafonnees (200 statiques, 100 transactionnels ou dynamiques) | Les appelants d'une routine sur tout le graphe ne s'y lisent pas | recettes `callers_of` + `dynamic_callers_of` + `xmt_callers_of` (`query_cypher`) + grep local ; remesure 2026-11-03 |
| `xmt_callers_of` : un nom declare par plusieurs fichiers | Tous les appels peuvent etre rattaches a une seule declaration (`callee_file`) | lire `callee_file`, et le source de l'appelant quand il est livre ; remesure 2026-11-03 |
| Graphe en retard sur revisions recentes | `[]` sur programme existant != absence | verifier en local (`searching-erp-sources`) |

## Ajouter une nouvelle recette

Procedure :
1. Ecrire le `.cypher` avec des `$variable` et `LIMIT` defini
2. L'ajouter dans `scripts/query_neo4j.py` section "generate_queries" avec son declencheur
3. Ajouter un scenario dans `evals.json`
4. Documenter ici avec usage + version du graphe interroge

Limites : `LIMIT 25` max pour les listes, `LIMIT 15` pour les entites (plus coûteuses). Jamais de requete ouverte.
