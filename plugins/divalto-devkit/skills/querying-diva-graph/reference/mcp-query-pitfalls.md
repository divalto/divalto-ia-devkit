# Pièges d'interrogation du graphe MCP (diva-mcp)

Les outils du serveur `diva-mcp` (`get_schema`, `get_table_schema`, `query_cypher`…)
ont quelques comportements qui induisent en erreur si on ne les connaît pas. Ce skill
ne peut pas corriger le serveur : il documente les **contournements**. Tout ce qui suit, sauf date
donnée dans la section, a été vérifié le 2026-10-21 sur le graphe X.13 (schéma `mcp-1`, celui que décrit `get_schema`), et
sur X.12 pour les étiquettes et relations à 0. **Commencer par la section 5** : elle dit comment
lire un échec avant d'en conclure quoi que ce soit.

---

## 1. `get_schema` décrit les propriétés -- pas forcément toutes

**Ce qu'il dit.** `get_schema` rend, pour chaque étiquette chargée, son compte, le format de sa
clé (`key`) et ses propriétés typées. Une `Routine` porte `name`, `file`, `kind` (`procedure` |
`function` | `main`), `line_start`, `line_end`, `params_raw`, `return_type`, `visibility` et
**`body`** -- le code source de la routine, qui permet de lire une ouverture **sans accéder au
disque**. Un nœud n'a qu'une étiquette : le sous-type est une propriété (`Routine.kind`,
`File.kind`, `File.is_screen`).

**Ce qu'il ne garantit pas.** Une propriété peut manquer au contrat -- `get_schema` le dit
lui-même de `ErpMenuGroup.label` et de `HAS_FIELD.repetition` -- ou n'être posée que sur une
partie des nœuds (`params_raw` est vide sur 1 622 routines). Et le graphe a déjà changé de
schéma : les étiquettes d'avant (section 5.1) sont à 0, et une requête écrite contre elles rend
vide, sans erreur.

**Contournement.** Avant d'écrire une requête utile, faire une **requête de découverte**, ancrée
sur une clé :

```cypher
MATCH (f:File {key: 'File:gttt545.dhsp'})-[:CONTAINS]->(r:Routine) WITH r LIMIT 1 RETURN keys(r)
```

Seule la requête de découverte fait foi pour les propriétés ; le compte de l'étiquette dit si
elle est chargée (section 5.1).

---

## 2. `body` = « Programme protégé, non livré. » sur les programmes protégés (`xxpm*` / `xxpp*`)

**Symptôme.** Pour les routines des **programmes protégés** du standard (préfixes `xxpm*` /
`xxpp*`, p. ex. `gtpm*`, `gtpp*` ; pour `get_schema`, les `.dhsp` dont la troisième lettre est
`p`), la propriété `body` ne contient pas de code mais la chaîne littérale
`Programme protégé, non livré.`. La structure reste exploitable (noms de routines,
`line_start` / `line_end`, paramètres, tables accédées, graphe d'appels) — seul le corps est vide.

**À l'inverse**, les modules d'**ouvertures** `xxtt*` / `xxtm*` sont livrés intégralement
(code réel, commentaires inclus).

**Pourquoi c'est LA clé de lecture du graphe pour un intégrateur.** Cette asymétrie dit
**où l'on peut lire et où l'on peut surcharger** : analyser un besoin passe par les
**ouvertures `xxtt` / `xxtm`**, pas par la lecture des `xxpp` / `xxpm`. Un `body` vide sur
un `xxpp*` n'est **pas** une lacune d'indexation — inutile d'aller chercher les sources sur
le disque ou en SVN (le standard livré n'inclut pas les `xxpp*`).

**Pour les `xxpp*` / `xxpm*`**, exploiter ce qui reste : liste des routines, `line_end -
line_start` comme proxy de complexité, paramètres (section 4), tables accédées, appels croisés.

Vérifié : `gtpm000.dhsp` / `Soc_BP_Valider_Auto_HorsStock` → `Programme protégé, non livré.` ;
`gttt542.dhsp` / `ENT_BL_Creation_Ap` → code réel.

**Mesuré en masse sur X.13** (`Routine.file`, 2026-10-21) — l'asymétrie n'a rien d'anecdotique :

| Famille | Routines | Corps = le marqueur |
|---|---|---|
| `..pp<nnn>..` | 11 558 | **11 558 (100 %)** |
| `..tt<nnn>..` | 6 392 | **0** |

> **Aucune propriété ne dit « protégé ».** Le seul test fiable est le contenu —
> `body STARTS WITH 'Programme prot'`.

Corollaire côté écriture : un `xxpp*` n'est pas seulement illisible, il est **non
surchargeable** (`Erreur 106`). Voir
[overwrite-pattern.md](../../coding-diva-advanced/reference/overwrite-pattern.md), section
`PP` / `TT`.

---

## 3. `get_table_schema` : quoi lui passer, et le NomOdbc local

**L'argument est le nom de la table**, le mot qui suit le dictionnaire dans
`Record gtfdd.dhsd Ent ent` : `table_name="Ent"` (avec `dico="gtfdd"`, ou `"gtfdd.Ent"`), ou son
NomOdbc (`table_name="Table_Depot"` rend `T017`). Pas le nom du dictionnaire (`GTFDD`). Sans
`dico`, l'outil cherche dans les dictionnaires courants ; les dictionnaires de version
(`gtfdd61`…) ne sont que listés, sauf `include_versions=true`. Un `not found` ne prouve pas que
la table n'existe pas : vérifier l'argument, puis la recette « schéma d'une table » de la
section 5.6.
Une réponse n'est pas non plus une preuve : `table_name="depot"` rend la vue `depot` du fichier de
vues `gtrstab` (0 champ, aucun avertissement ; mesuré sur le serveur le 2026-10-23, X.13), pas la table des dépôts
`T017`. Une réponse à 0 champ désigne une vue homonyme : chercher le concept dans `nomodbc` ou le
libellé (recette « tables comparables » de `reference/cypher-recipes.md`).

**Champs génériques `CEx`.** Pour chaque colonne, l'outil rend `field` (mnémonique DIVA),
`nature`, `label` (libellé français) et, quand le dictionnaire en déclare un, `sql_name` : le
**NomOdbc local** du bloc `[PROPLOC]`. Pour un champ générique `CEx`, le libellé n'est que
« Code enregistrement N » : le sens est dans `sql_name`. Vérifié sur `C8` (dictionnaire `ccfdd`) :
`Ce4` = `IndicateurLettrage`, `Ce5` = `IndicateurPointage` ; `Ce1` n'en a pas.

> Le dico est **fiable** : se méfier de toute affirmation « le dico est faux ». Sur C8, dico
> (`CE4=Lettrage`, `CE5=Pointage`) et code concordent. Un `CEx` sans `sql_name` se lit dans le
> module check `cctmchk*` (le code fait foi).

---

## 4. La signature d'une routine : `HAS_PARAM`, même protégée

**Symptôme.** Pour écrire une surcharge ou un appel, on cherche la liste des paramètres
formels d'une routine — surtout quand son corps n'est pas livré. La propriété `params_raw` n'en
donne que les **noms**, en une chaîne (`ticod,picod,fullpino,...` pour `Piece_Imprimer`), et elle
est vide sur 1 622 routines : ni type, ni passage.

**La signature est dans la relation `HAS_PARAM`** (`Routine` → `Variable`, ou `Record` pour un
paramètre enregistrement), avec `position`, `direction` (`byval` / `byref`) et le type de la
variable (`type_raw` ; `type_dico` + `type_field` pour un type du dictionnaire) -- y compris pour
une routine **protégée** :

```cypher
MATCH (f:File {key: 'File:gtpmpce.dhsp'})-[:CONTAINS]->(r:Routine)
WHERE toLower(r.name) = toLower('Piece_Imprimer')
MATCH (r)-[p:HAS_PARAM]->(v:Variable)
RETURN p.position AS position, p.direction AS direction, v.name AS name, v.type_raw AS type_raw
ORDER BY position
```

Vérifié : `Piece_Imprimer` (protégée) rend ses 12 paramètres, de `ticod` (`>GTFDD.dhsd TiCod`)
à `afficherMessage` (`1,0`), tous `byval`.

**Recouper par un appelant livré.** Le **site d'appel** dans du code livré montre les arguments
réellement passés :

```cypher
MATCH (f:Routine)
WHERE toLower(f.name) = toLower('<la_routine_protegee>')
MATCH (f)<-[c:CALLS]-(s:Routine)
  WHERE NOT s.body STARTS WITH 'Programme prot'
RETURN s.file AS appelant, s.name AS depuis, s.body AS corps
LIMIT 3
```

Vérifié : `Piece_Imprimer` est appelée depuis `gttt545.dhsp` / `Integration_BL_Ap` — un `xxtt*`,
donc livré —, avec 6 arguments là où `HAS_PARAM` en déclare 12. La convergence avec la section 2
n'est pas un hasard : **ce sont les ouvertures `xxtt*` qui appellent les programmes protégés**,
donc ce sont elles qui montrent comment on les appelle.

**Le sens inverse : un module protégé qui appelle le point d'accroche d'une ouverture.** La recette
ci-dessus ne garde que les appelants livrés. Quand le point d'accroche n'est appelé que par des
modules protégés, elle rend **0 ligne** -- vérifié le 2026-11-03 (X.13) sur `Bb_chargement_ap`,
déclaré vide dans `ggtt003.dhsp`, dont les six appelants sont dans `ggpp003` et `ggpp004`. Ce zéro ne
prouve pas que le point n'est jamais appelé : inverser le filtre.

```cypher
MATCH (f:Routine)
WHERE toLower(f.name) = toLower('<le_point_d_accroche>')
MATCH (f)<-[c:CALLS]-(s:Routine)
  WHERE s.body STARTS WITH 'Programme prot'
RETURN f.file AS appele, s.file AS appelant, s.name AS depuis, c.mode AS mode,
       c.xmt_function AS xmt_function, c.resolution AS resolution
ORDER BY appelant, depuis LIMIT 25
```

Vérifié : sur `Bb_chargement_ap`, 6 lignes, toutes en `mode` `xmt` (`xmt_call`), 4 depuis
`ggpp003.dhsp` (dont `Remplir_G6T1sql`), 2 depuis `ggpp004.dhsp`. Le corps de l'appelant reste
masqué : on lit la routine, le mode d'appel et, par `ACCESSES_FIELD` (`access_type` contenant
`write`), les champs qu'elle écrit -- pas l'ordre de ses instructions. La démarche complète, outil
hors ligne compris, est dans `searching-erp-sources`, section « Module livre sans source ».

---

## 5. Lire un échec, et ce que la base porte vraiment

Les outils de haut niveau (aperçu d'un programme ou d'un fichier, schéma d'une table, recherche
de programmes ou de code, doc d'un mot-clé) sont écrits pour un schéma ; la base chargée peut
en porter un autre. Ce qui marche alors, c'est `query_cypher` sur les étiquettes **réelles** --
le repli officiel des outils spécialisés -- et `search_documentation`.

### 5.1 Compter l'étiquette avant de croire un vide

`get_schema` rend chaque étiquette chargée avec son compte (`count`). Une étiquette à 0, ou
absente de la liste, rend vide tout outil et toute requête qui s'appuient dessus, sur **tout**
nom. Avant de conclure d'un vide, relire ce compte, ou le mesurer -- une étiquette par requête :
en `UNION`, une étiquette absente ne rend aucune ligne, pas même un compte à 0.

> **Mesure du 2026-10-21.** En X.13, `Routine` (228 401), `File` (10 965), `DictTable` (30 885)
> et `DictChamp` (235 017) sont chargées. Les étiquettes d'un schéma antérieur -- `Function`,
> `Procedure`, `Program`, `DObj`, `DbTable`, `DbField`, `RecordSQL`, `Const` -- sont à 0 en X.13
> comme en X.12, ainsi que les relations `XMT_CALL` et `DYNAMIC_CALL` : un appel est une
> relation `CALLS` de `mode` `static`, `dynamic` ou `xmt`. Les gabarits et les recettes de ce
> skill sont écrits sur le schéma courant.

La description de `query_cypher` cite elle aussi les étiquettes principales : ne pas en tirer de
noms de propriétés sans requête de découverte.

### 5.2 Trois formes d'échec

| Réponse | Ce qu'elle veut dire | Réflexe |
|---|---|---|
| `An error occurred invoking '<outil>'.`, sans autre détail | appel mal formé : un paramètre obligatoire absent ou mal nommé, souvent deviné parce que le schéma de l'outil n'était pas chargé | charger le schéma de l'outil, corriger les arguments, relancer **une** fois. Seul le même message avec des arguments conformes compte comme un échec |
| `{"error": "... Type with name 'File' was not found"}`, « needs the FULL_TEXT index », `not found` | le serveur a répondu : l'outil vise une couche absente de la base | ne pas réessayer ; repli `query_cypher` sur les étiquettes réelles |
| `[]`, ou des comptes à 0, sans erreur | un `MATCH` sur une étiquette absente rend 0 ligne | ne rien conclure avant d'avoir compté l'étiquette (section 5.1) : un vide ne prouve pas une absence |

Une requête en échec garde sa réponse d'erreur dans les résultats bruts, jamais `[]` :
`[]` veut dire « le graphe a répondu, rien trouvé ».

### 5.3 Propriétés réelles

| Étiquette | Propriétés (requête de découverte : section 1) |
|---|---|
| `Routine` | `name` (dans sa casse), `file` (le fichier, avec son extension), `kind`, `line_start`, `line_end`, `body`, `params_raw`, `visibility` (`public` / `local`)… -- **pas** de `program` ni de `line` |
| `File` | `name` et `path` (en minuscules, `name` avec l'extension), `kind`, `is_screen` -- **pas** de `domain` : le module est un `ERPModule`, par `BELONGS_TO_MODULE` |
| `DictTable` | `name` (dans sa casse : `Cli` ; c'est aussi le nom de la table SQL, `CLI`), `nomodbc` (le NomOdbc : `Client`, voir ci-dessous), `dico`, `family`, `is_version`… -- **pas** de propriété `entity`, ni de libellé |
| `DictChamp` | `name`, `dico`, `nature`, `label` (le libellé du champ), `nomodbc`… ; sa position est sur la relation `HAS_FIELD` (`offset`) |

> **`nomodbc` n'est pas le nom SQL**, même si `get_schema` l'écrit (« nomodbc is the SQL name ») et si
> `get_table_schema` le rend sous `sql_name`. Une table SQL porte le nom de la table (`name`, en
> majuscules) : dans les 1 310 scripts SQL du standard X.13 (223c), `CLI` revient 378 fois, `T017` 54,
> `SOC` 1 615 ; `Client`, `Table_Depot`, `Societe` jamais. Même règle pour une colonne : le nom du
> champ en majuscules, jamais son NomOdbc (`querying-client-sql`). Ne pas « corriger » cette page sur
> la foi de `get_schema`.

Le **libellé d'une table n'est pas dans le graphe** : il est dans son dictionnaire `.dhsd`
(`Nom=T017,Dépôt,1`) ; la table `T017` n'y porte que `nomodbc` (`Table_Depot`) et le champ de
libellé de son zoom (`zoom_lib_field` = `Lib`). Chercher « la table des dépôts » se fait donc
dans le dictionnaire ; `Depo` est un **champ** (`DictChamp`, libellé « Dépôt »), pas une table.

### 5.4 Casse et égalité

- Le `name` d'une `Routine` garde sa casse (`Piece_Imprimer`, `MenuBoutonNote`), celui d'une
  `DictTable` aussi (`Cli`) ; `File.name` et `ERPModule.name` sont en minuscules
  (`gtpm000.dhsp`, `achat-vente`), comme le nom dans une clé
  (`Function:File:gtpmpce.dhsp:piece_imprimer`). Un mot-clé de la demande n'a pas forcément la
  casse de la déclaration : `r.name = 'menuboutonnote'` ne trouve pas `MenuBoutonNote`.
  Comparer **les deux côtés** en minuscules : `WHERE toLower(r.name) = toLower('MenuBoutonNote')`.
  `toLower` et `lower` sont acceptés, `toLowerCase` est refusé.
- Une valeur dans une carte de propriétés s'écrit **en clair** : `{key: 'File:' + 'gtpm000.dhsp'}`
  rend 0 ligne là où `{key: 'File:gtpm000.dhsp'}` en rend une (piège `A5` de `get_schema`). Et
  une carte ne peut pas ramener la casse : `{name: ...}` ne trouve que la casse exacte. Jamais
  d'expression dans `{name: ...}` : filtrer dans le `WHERE`.

### 5.5 Agrégat tranché

`collect(x)[..10]` dans un `WITH` rend `null` ; dans un `RETURN`, la même tranche marche (c'est
celle que `get_schema` dit sûre). Agréger d'abord, trancher ensuite :
`WITH t, collect(DISTINCT c.name) AS champs` puis `champs[..10]`.

### 5.6 Recettes de repli (`query_cypher`, vérifiées sur X.13)

```cypher
// Fichiers dont le nom commence par un prefixe, avec leur module
MATCH (f:File) WHERE f.name STARTS WITH 'gtpped'
OPTIONAL MATCH (f)-[:BELONGS_TO_MODULE]->(m:ERPModule)
RETURN f.name, f.path, m.name LIMIT 25

// Routines d'un fichier, avec leur ligne (fichier:ligne = file + line_start)
MATCH (f:File {key: 'File:rctcz000.dhsp'})-[:CONTAINS]->(r:Routine)
RETURN r.name, r.line_start ORDER BY r.line_start LIMIT 50

// Schema d'une table : ses champs et leur libelle, dans l'ordre de l'enregistrement
MATCH (t:DictTable {key: 'DictTable:gtfdd:ent'})-[h:HAS_FIELD]->(c:DictChamp)
RETURN c.name, c.nature, c.label, h.offset ORDER BY h.offset LIMIT 300
```

---

## 6. `get_screen_commands` : un arrêt sans traitement n'est pas un arrêt orphelin

`get_screen_commands(<écran>)` rend les items de menu d'un écran ; un item qui lève un arrêt
(`stop`) peut porter des `stop_handlers`, les routines qui traitent cet arrêt. Mesuré le
2026-10-23 sur l'écran `gteepce000` (X.13, base du 2026-10-02) :

- la réponse était **tronquée** (`_truncated` : 24 menus sur 49, items limités aux 400
  premières lignes) ; le résumé du serveur (`summary`) donnait 23 arrêts traités sur 278 ;
- sur les 242 items rendus qui lèvent un arrêt, **14** seulement avaient des `stop_handlers`, tous
  dans `gtpppce000.dhsp`, tous en `"resolution": "literal"` (numéro d'arrêt écrit en clair) ;
- parmi les items sans traitement figurait « Valider en BL » (arrêt 5531), une fonction de base de
  la saisie de pièces.

Donc : **un item sans `stop_handlers` n'est pas un item non câblé** -- ne pas conclure d'une
absence. Compter sur `summary`, jamais sur une réponse tronquée.

---

## En résumé

| Outil | Piège | Réflexe |
|-------|-------|---------|
| `get_schema` | une propriété manque au contrat, ou à une partie des nœuds ; une étiquette à 0 | requête de découverte `RETURN keys(r)` ancrée sur une clé ; lire le compte de l'étiquette (sections 1 et 5.1) |
| `query_cypher` (`body`) | `xxpm*` / `xxpp*` → « Programme protégé, non livré. » | lire/analyser via les ouvertures `xxtt*` / `xxtm*` |
| `query_cypher` (signature) | `params_raw` n'a que les noms, et pas toujours | `HAS_PARAM` (position, passage, type), recoupé par un **appelant livré** via `CALLS` (section 4) |
| `query_cypher` (appelant protégé) | « recouper par un appelant livré » rend 0 ligne quand seul un module protégé appelle le point d'accroche | inverser le filtre : `s.body STARTS WITH 'Programme prot'` (section 4) |
| `get_table_schema` | `CEx` = « Code enregistrement N » | lire `sql_name` (le NomOdbc local) ; à défaut, le module check `cctmchk*` (section 3) |
| `get_table_schema` (argument) | le dictionnaire (`GTFDD`) au lieu de la table ; `not found` lu comme une absence | passer la table (`Ent`, `dico="gtfdd"`) ou son nom SQL ; repli `query_cypher` (section 5.6) |
| tout outil | `An error occurred invoking`, erreur détaillée ou `[]` | message opaque = arguments ; erreur détaillée = couche absente, repli `query_cypher` ; `[]` : compter l'étiquette (section 5.2) |
| `query_cypher` (noms) | `r.name = 'menuboutonnote'` ne trouve pas `MenuBoutonNote` ; une expression dans une carte ne trouve rien | `toLower` des deux côtés, dans le `WHERE` ; jamais d'expression dans `{name: ...}` (section 5.4) |
| `query_cypher` (propriétés) | `DictTable.entity`, `Routine.program`, `File.domain` : `null` | `nomodbc`, `file`, `line_start`, `ERPModule` ; libellé de table dans le `.dhsd` (section 5.3) |
| `query_cypher` (agrégat) | `collect(x)[..10]` rend `null` | `collect(x) AS l` puis `l[..10]` (section 5.5) |
| `get_screen_commands` | un item sans `stop_handlers` lu comme non câblé ; un compte fait sur une réponse tronquée | ne pas conclure d'une absence ; lire `_truncated` et `summary` (section 6) |
