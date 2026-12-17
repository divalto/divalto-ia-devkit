# workflow.md -- Enchainement detaille des 4 phases

## Contenu

- Phase 1 -- PARSE
- Phase 2 -- QUERY NEO4J
- Phase 3 -- VERIFY dans le code du workspace
- Phase 4 -- FOND (facts.json) + FORME (livrable)
- Recapitulatif des fichiers intermediaires

---


Complement au `SKILL.md` avec les commandes copier-coller et les patterns specifiques.

`{REPERTOIRE_SORTIE}` : chemin absolu d'un dossier du workspace du collaborateur, fixe avant la phase 1 --
jamais un chemin relatif ni un dossier sous le repertoire du plugin, ou le hook refuse l'`Edit` des fichiers
produits (`SKILL.md`, « Prerequis »).

## Phase 1 -- PARSE

### Commande

```bash
# Depuis stdin (developpeur colle dans la conversation, Claude redirige via heredoc)
py parsing-diva-request/scripts/parse_request.py > "{REPERTOIRE_SORTIE}/request.json"
```

### Lecture du resultat

```python
import json
request = json.load(open("{REPERTOIRE_SORTIE}/request.json", encoding="utf-8"))
# Champs a verifier : type, titre, acteurs, domaine_pressenti, ca_detectes,
#                     message_erreur, needs_clarification
```

### Decisions au CP1

| Situation | Action |
|-----------|--------|
| `needs_clarification=true` | Demander au developpeur de completer avant phase 2 |
| `type=unknown` | Demander clarification sur la nature de la demande |
| `type=feature` mais `ca_detectes=[]` | Demander les criteres d'acceptation |
| `ca_detectes` ne contient que des regles `RGn` | Demander aussi les criteres d'acceptation : une regle n'en est pas un, et `needs_clarification` ne le signale pas |
| `type=ticket` mais `message_erreur=null` | Demander le message d'erreur precis |
| `type=ticket` et le texte porte des regles `RGn :` | Les relire dans le texte : le parseur ne les extrait que d'une `feature`, et une user story qui dit « erreur » ou « anomalie » peut etre classee ticket |
| Regle `RGn` a critere Oui/Non | Verifier que le cas contraire est traite ; sinon le demander avant tout code (#564) |
| Domaine pressenti incorrect | Editer `request.json` pour corriger |
| Perimetre et version du projet | Les lire dans le contrat de session de `understanding-integrator-workspace` : racines specifique et standard (exactement les lignes de l'implicite) et version ERP du standard resolu (segment versionne de `repobjet` / des lignes STANDARD). **Jamais** `versioncible` : c'est la version du runtime (`"X.48"` sur un projet X.13, #961). Rien ne garantit un standard X.13 (#191). Passer les racines en `--spec-root` / `--erp-root`, la version en `--version` |

### Sources de la demande

La demande arrive en texte colle par le collaborateur, ou dans un **PDF de spec**. Le devkit ne lit aucun outil de suivi (carte, ticket, work item) :

- **Une reference de carte au lieu du texte (#890)** : un numero, une adresse, ou le JSON brut d'une carte n'est pas la demande. `parse_request.py` le refuse (`input_not_text`, code 2) : demander au collaborateur le texte -- titre, description, criteres, et les *discussions*, qui portent souvent des precisions metier absentes de la spec (le commentaire le plus recent peut fixer le perimetre reel) ; et les captures jointes, qui portent souvent le libelle exact attendu.
- **PDF de spec illisible (#190)** : si `Read` sur le PDF echoue, ne **rien installer** (un skill ne modifie pas l'installation Python du poste) : demander au collaborateur un export texte du PDF. **Ne pas** faire de `print` direct d'un texte extrait (console Windows cp1252 : plante sur `U+F0B7` et autres non-ASCII).

### Piege inter-versions (#191)

La structure des points d'extension (hooks) DIFFERE entre majeures du standard : un symbole candidat (hook vide, fonction) peut exister en X.13 mais PAS dans la version cible du projet -- ou etre construit « en dur » ailleurs. Toujours re-verifier l'existence d'un symbole dans **la version cible** (`--erp-root` fixe au CP1), jamais dans « la derniere » par defaut -- sinon on propose au client un point de surcharge qui n'existe pas chez lui.

### Un point d'extension qui n'existe pas

Une demande peut supposer un point d'accroche que le standard n'offre pas : refuser, interrompre,
remplacer un traitement. La reponse est alors « ce point n'existe pas », mesure a l'appui -- pas le
point voisin le plus proche, qui donnerait un developpement qui ne fait pas ce qui est demande. La
mesure tient en trois elements : les declarations recensees (procedure ou fonction) ; le contrat de
chacune, lu chez son appelant (ce qu'il fait du retour quand son corps est lisible ; s'il est
protege, seulement qu'il le lit) ; ce qui existe ailleurs dans la chaine, avec le meme contrat.
Exemple mesure au standard X.13, l'impression d'une piece : les 60 points `Piece_Imp_*` sont 50
procedures, sans retour (dont `Piece_Imp_Document_Av`, « avant debut document »), et 10 fonctions
dont aucun commentaire ne dit un refus (tri, regroupement de lignes, edition d'un bloc) ; et aucune
des trois valeurs de retour d'un point de traitement de masque d'impression n'abandonne le document
(documentation Divalto, page « Retour a l'impression apres un point de traitement » : poursuivre,
annuler le bloc courant, imprimer un autre bloc). Aucun de ces points n'est declare comme un refus
de l'impression ; des fonctions rendent `'N'` -- `Piece_Imp_Traiter_Une_Ligne_Devis`
(`ggttdto001.dhsp`) pour une ligne d'offre au resultat refuse --, et ce que le moteur protege fait de
ce retour n'est pas lu. La
carte de ces points, et ce qui existe en amont : skill `coding-diva-advanced`, page
`reference/points-accroche-impression-piece.md` ; celle de la saisie d'une piece (quand part chaque
hook, en creation, modification et validation) : page `reference/points-accroche-piece.md` du meme
skill.

---

## Phase 2 -- QUERY NEO4J

### Etape 2a -- Generer les requetes Cypher

```bash
py querying-diva-graph/scripts/query_neo4j.py \
    --mode generate --request "{REPERTOIRE_SORTIE}/request.json" \
    > "{REPERTOIRE_SORTIE}/queries.json"
```

`queries.json` contient une liste d'objets `{template, parameter, cypher}`.

### Etape 2b -- Executer via le MCP

Pour chaque requete dans `queries.json` :

```python
# Pseudo-code Claude :
for q in queries["queries"]:
    # version confirmee au CP1 : le graphe interroge est celui de la version du projet
    result = mcp__plugin_divalto-devkit_diva-mcp__query_cypher(query=q["cypher"], version=version_cp1)
    raw_results[f"{q['template']}:{q['parameter']}"] = result
```

**Gestion d'erreur** :
- Requete en echec (timeout, erreur du serveur) : continuer, et ranger la reponse d'erreur **telle quelle**
  sous sa cle (`{"error": "<message du MCP>"}`), jamais `[]` : `[]` veut dire « le graphe a repondu, rien
  trouve ». La consolidation compte les echecs et passe d'elle-meme `neo4j_status` a `partial` (une partie a
  repondu) ou `unavailable` (aucune).
- `An error occurred invoking` sans detail : appel mal forme, pas une panne -- charger le schema de l'outil,
  corriger les arguments, relancer une fois (`querying-diva-graph/reference/mcp-query-pitfalls.md`, section 5.2).
- Erreur reseau globale : basculer en mode direct (voir SKILL.md)

### Etape 2c -- Ecrire les resultats bruts

```python
json.dump(raw_results, open("{REPERTOIRE_SORTIE}/raw_results.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
```

### Etape 2d -- Consolider

```bash
py querying-diva-graph/scripts/query_neo4j.py \
    --mode consolidate --request "{REPERTOIRE_SORTIE}/request.json" \
    --results "{REPERTOIRE_SORTIE}/raw_results.json" --version "<version confirmee au CP1>" \
    > "{REPERTOIRE_SORTIE}/candidates_x12.json"
```

### Decisions au CP3

| Situation | Action |
|-----------|--------|
| `> 50` candidats dans `programs` | Declencher CP2 supplementaire pour restreindre |
| 0 candidats | **Declencher CP2 "0 candidat"** (voir SKILL.md) : verifier keywords (le parser expanse deja les abreviations du catalogue `parsing-diva-request/reference/abreviations-divalto.md`), proposer 2-3 reformulations, verifier `domaine_pressenti`, basculer mode direct si Neo4j up mais 0 match |
| Developpeur ecarte certains candidats | Editer `candidates_x12.json` manuellement avant phase 3 |

---

## Phase 3 -- VERIFY dans le code du workspace

### Commande

```bash
py searching-erp-sources/scripts/verify_x13.py \
    --candidates "{REPERTOIRE_SORTIE}/candidates_x12.json" \
    --request "{REPERTOIRE_SORTIE}/request.json" \
    --spec-root "{CHEMIN_SPECIFIQUE}" \
    --erp-root "{CHEMIN_ERP_STANDARD}" --version "<version du contrat>" \
    --domain-scope auto \
    --max-matches 50 --max-files 10000 --timeout 300 \
    > "{REPERTOIRE_SORTIE}/evidence_x13.json"
```

`--max-files 10000` couvre le pack des sources livre, qui est a plat (8 075 sources sur X.13 p223a) ; le defaut
(20) n'en lit qu'un echantillon. Bornes et mesure : skill `searching-erp-sources`, « Strategies de recherche et bornes ».

### Perimetre de recherche

Le standard et le specifique du workspace se lisent **comme un tout** : une surcharge du
specifique masque le standard, et une demande peut porter sur l'un, l'autre ou les deux (#732,
#899).

1. **Etablir** le perimetre au CP1 : les racines du contrat de session de
   `understanding-integrator-workspace` -- exactement les lignes de l'implicite. Un autre
   dossier `specifs/` que l'implicite cite (add-on partage) en fait partie ; un dossier
   absent de l'implicite, meme voisin, non.
2. **Passer chaque racine** a `verify_x13.py` : `--spec-root` et `--erp-root` se repetent, le
   specifique est cherche avant le standard, et chaque trouvaille porte son `origine`
   (`specifique` / `standard`). Le rapport la reprend : le lecteur voit d'ou vient chaque piste.
3. **Ne jamais remplacer deux racines par leur ancetre commun** : c'est la racine Divalto, qui
   contient tous les autres projets, et leurs homonymes (#732).
4. **Recherches hors scripts** (`Grep`, `Glob`, `find`, agent Explore) : memes racines, rien
   d'autre. Un fichier trouve hors de ces racines n'est pas une preuve ; s'il semble utile, le
   dire au collaborateur sans l'exploiter.

Une demande entierement specifique n'a pas de commande a part : le graphe, qui ne decrit que
le standard, n'y trouve rien, et la phase 4 l'accepte quand la preuve vient du specifique. Les
statuts ne portent pas de version : `scope.version_verifiee` dit celle du standard lu.

> **Si le script repond `ERP root introuvable : <chemin>` (code de retour 2)**, la racine
> n'existe pas sur ce poste. C'est un echec de configuration, **pas un resultat** : ne
> jamais le lire comme « le symbole n'existe pas dans le standard ». Demander le bon
> chemin au developpeur avant de continuer.

`{CHEMIN_SPECIFIQUE}` et `{CHEMIN_ERP_STANDARD}` sont les valeurs du contrat de session de
`understanding-integrator-workspace`. Sans workspace, les demander au collaborateur ; ne jamais
les deviner.

### Interpretation des statuts

| Statut | Signification |
|--------|--------------|
| `CONFIRME` | Le candidat du graphe existe dans les sources verifiees, snippet extrait |
| `DISPARU` | Le candidat du graphe est introuvable dans les sources verifiees (refactor ou supprime) |
| `NOUVEAU` | Match textuel dans les sources, non couvert par les candidats du graphe |

> **Les statuts ne portent pas de numero de version.** Le script lit la racine qu'on lui
> donne et n'a aucun moyen de savoir quelle version elle contient -- or **la cible n'est
> pas forcement X.13** (cf. CP1 : un projet peut compiler contre X.12). La version
> **declaree** par `--version` est rapportee dans `scope.version_verifiee` ; si l'option
> est omise, le champ vaut `null` et **rien n'est affirme**.
>
> Ne pas remettre la version dans le statut : le consommateur aval teste `X.12` **avant**
> `CONFIRME`, donc un statut `CONFIRME X.12` serait retrograde en simple piste advisory
> et la confirmation sur disque serait perdue.

### Recenser avant de modifier

La chose a changer existe souvent en plusieurs exemplaires ; une analyse qui ne traite que celui
qui est signale laisse les autres en l'etat, sans erreur. Quatre situations se reconnaissent a la
demande, chacune avec sa methode. Les listes produites entrent dans l'etude d'impact du rapport
(skill `building-preaction-report`, page `reference/report-sections.md`, sections 4.2 et 4.4).

#### Demande qui fixe la valeur d'un champ

Une decision du type « desormais tous les articles sont geres en quantite » (un champ ne prend
plus qu'une valeur) ne produit ni erreur ni warning : chaque test de ce champ devient constant,
un aiguillage `If / Elsif / Else` ne passe plus que par une branche, et l'ecran continue de
fonctionner avec un seul de ses modes (#644). Avant de proposer une action :

1. **Recenser les sites qui testent le champ**, dans le specifique puis dans le standard (memes
   racines) : toutes les formes -- `=`, `<>`, `In (...)`, `Switch` / `Case`, `Condition(...)`,
   termes combines par `and` / `or` -- et sur ses constantes autant que sur son nom.
2. **Donner un verdict par site**, pour la valeur desormais unique : *toujours vrai*, *toujours
   faux*, ou *inchange* (le test se reduit aux autres termes de la condition). Le code derriere
   un test *toujours faux* est mort.
3. **Relire chaque verdict a la source** avant de le presenter : une branche morte n'est une
   regression que si la population qu'elle servait entre encore dans la fonction. Un verdict
   rendu par une exploration (agent, recherche) est une piste, pas une conclusion.
4. **Confronter aux donnees** : la repartition des valeurs du champ dans la base du client dit si
   la decision est deja appliquee. Proposer la requete (`SELECT <CHAMP>, COUNT(*) FROM <TABLE>
   GROUP BY <CHAMP>`, conventions de `querying-client-sql`), et ne la lancer, en lecture, qu'apres
   accord du developpeur sur la base.
5. **Si la decision remplace le champ par de nouveaux parametres**, verifier qu'au moins un site
   fonctionnel les lit : declares, affiches et filtrables ne veut pas dire consommes.

#### Une nouvelle sorte de ligne dans une table

Une decision du type « desormais on gere aussi par reference » fait entrer dans une table une
population que ses verrous n'avaient pas prevue : une valeur imposee a la creation, un champ
`saisie=non` ou `obligatoire=oui` du masque, poses pour « une ligne par numero », deviennent faux
pour la nouvelle sorte de ligne et la rendent inutilisable (#652). Lister d'office :
1. les verrous d'ecran de la table : `saisie=non` et `obligatoire=oui` de ses masques -- ils valent
   pour **toutes** les fiches (skill `manipulating-dhsf-screens`, page `reference/composant-champ.md`,
   « Verrou de masque ou regle conditionnelle ») ;
2. les valeurs que l'objet metier impose sans condition (initialisation a la creation, controle
   d'un champ) ;
3. pour chacun, s'il vaut encore pour la nouvelle sorte de ligne ; sinon, sa forme conditionnelle
   (meme page).

#### Un libelle signale par un ticket

Ni `parse_request.py` ni `verify_x13.py` ne cherchent le texte d'un libelle (`message_erreur`)
dans le code : le chercher soi-meme (`Grep` borne aux racines du perimetre, specifique **et**
standard) sur un fragment stable du libelle -- sans `$N` ni mot propre a l'ecran --, plus son
numero s'il vient d'un fichier de messages (`Mes_Alert(<numero>)`). Presenter le **nombre de
points d'emission et de formulations** avant de corriger celui qui est signale : un libelle
signale sur un ecran existe souvent en plusieurs exemplaires qui ont derive, et n'en corriger
qu'un garantit un nouveau retour de recette (#893). Etendre la correction aux autres points est
une decision du developpeur ; elle s'ecrit dans le rapport. Ou placer un libelle emis en plusieurs
points : skill `managing-diva-error-messages`.

#### Le mecanisme demande existe-t-il deja ?

Avant de concevoir quoi que ce soit, chercher si le **comportement** demande est deja
programme, dans le specifique puis dans le standard (memes racines). Exemple (#901) :
« imprimer une etiquette supplementaire apres chaque etiquette transport ». Si une procedure
d'impression complementaire existe deja, appelee apres chaque impression, le travail passe de
« creer un mecanisme » a « completer les procedures existantes » : c'est le chiffrage qui change.

1. **Chercher par le nom et par le commentaire**, pas seulement par les mots de la demande.
   Les procedures DIVA portent des noms composes (`Complement_Impression`) : une recherche en
   mot entier sur `impression` ne les trouve pas, `_` fait partie du mot. `verify_x13.py`
   cherche les mots-cles en mot entier ; il rend a part, dans `declarations`, les lignes de
   declaration de procedure ou de fonction qui contiennent le terme (4 caracteres au moins) --
   son nom, le plus souvent. Chercher le terme **dans** les declarations (`Grep`, insensible
   a la casse : `^\s*(public\s+)?(procedure|function)\s.*impression`) et dans les commentaires
   `;` qui les suivent, avec les synonymes du comportement (complement, supplementaire, ajout,
   apres...).
2. **Compter les exemplaires** : un mecanisme de specifique est souvent copie dans chaque
   programme qui en a besoin, avec des signatures qui ont derive. Lister chaque declaration
   (fichier, signature) et chaque point d'appel : ce nombre est le perimetre de la modification.
3. **Un point d'accroche unique ne couvre que ce qu'il aiguille** : avant de proposer « une
   seule ligne dans le dispatcher », compter les cas qu'il traite contre les cas existants
   (#901).
4. **Dire ce qu'il couvre deja** : pour chaque critere d'acceptation, couvert / a completer /
   non couvert par le mecanisme en place -- en lisant son code : le nom fait trouver, il ne
   prouve rien (#635).
5. **Le presenter au CP4 comme tel** -- « le mecanisme existe deja, ici, en N points » -- et non
   comme un exemple a imiter : la proposition d'action presente les deux voies, chacune avec son
   cout : **completer les N exemplaires** (modification minimale, mais les copies continuent de
   diverger) ou **les faire appeler une fonction commune** (plus de fichiers touches, mais la
   derive s'arrete) -- le developpeur choisit. Le rapport le porte en section 5
   (`building-preaction-report`, page `reference/report-sections.md`, « Mecanisme deja en place »).

### Approfondissement

Si le developpeur veut approfondir un fichier :

```bash
py searching-erp-sources/scripts/extract_context.py \
    --file "<chemin>" --line 42 --window 50
```

Retourne : snippet 50 lignes + fonction englobante.

### Decisions au CP4

| Situation | Action |
|-----------|--------|
| Moins de 3 `CONFIRME` | Proposer `--domain-scope all` pour elargir |
| `matches_truncated=true` | Bornes atteintes, informer le developpeur |
| Beaucoup de `DISPARU` | Snapshot du graphe tres decale par rapport aux sources -- noter dans le rapport |
| **`scope.couverture_keywords_complete=false`** | Des mots-cles n'ont **pas** ete cherches (`keywords_ecartes` au-dela du budget de 5, `keywords_non_atteints` faute de temps). La recherche N'EST PAS exhaustive : le dire au developpeur |
| **`scope.cadrage.repli_sur_erp_root=true`** | Une racine standard sans arborescence de modules a ete lue en entier (`scope.cadrage.par_racine` dit laquelle) : normal pour le pack des sources livre, qui est a plat (mesure sur X.13 p223a), comme pour un repertoire `Fichiers` ou un correctif. Le cadrage par domaine ne restreint que les racines rangees par module (`<Module>/source/...`, la forme des chemins du graphe) |
| **`scope.budget_fichiers_atteint` / `plafond_trouvailles_atteint` non vide** | `--max-files` / `--max-matches` a arrete la recherche dans cette origine avant la fin : elle N'EST PAS exhaustive. Le dire, ou relancer avec un plafond plus haut |
| Trouvaille avec `masque_par` | Copie standard d'un fichier que le specifique porte sous le meme nom : elle ne s'execute pas chez le client. A comparer, jamais a presenter comme piste |
| **`scope.version_verifiee=null`** | Aucune version declaree : ne pas ecrire "X.13" dans le rapport, on ne sait pas |

---

## Phase 4 -- FOND (facts.json) + FORME (livrable)

### Etape 4a -- Fond

```bash
py building-preaction-report/scripts/build_facts.py \
    --request "{REPERTOIRE_SORTIE}/request.json" \
    --candidates "{REPERTOIRE_SORTIE}/candidates_x12.json" \
    --evidence "{REPERTOIRE_SORTIE}/evidence_x13.json" --erp-root "{CHEMIN_ERP_STANDARD}" \
    --output-dir "{REPERTOIRE_SORTIE}"
```

Puis le CP5a. Toute edition du facts.json se valide avant le rendu :

```bash
py building-preaction-report/scripts/facts_schema.py "{REPERTOIRE_SORTIE}/preaction-<slug>-<YYYYMMDD>.facts.json"
```

Code 0 attendu ; sinon chaque erreur nomme son claim (`claim C3 source #0: ...`).

### Etape 4b -- Forme

```bash
py rendering-preaction-livrable/scripts/render_livrable.py \
    --facts "{REPERTOIRE_SORTIE}/preaction-<slug>-<YYYYMMDD>.facts.json" \
    --output-dir "{REPERTOIRE_SORTIE}"
```

### Enrichissement LLM, sur le facts.json (avant le CP5b)

Le LLM complete le texte des claims via `Edit` sur le **facts.json** (jamais sur le livrable, qui se regenere) : hypothese de chaque proposition d'action, « pourquoi » d'un exemple, familles de fonctions. Un constat etabli hors fichier source (documentation du langage, observation du developpeur) s'ajoute en claim, avec une source `{"nature": "documentation"}` ou `"constat"` et sa provenance en clair dans `path`. Puis valider le facts.json et relancer le rendu (etape 4b).

### Regles d'enrichissement

- **Pas d'hallucination `fichier:ligne`** : toute reference doit provenir des JSON intermediaires ou de scripts
- **Aucune ref `fichier:ligne` ni chemin dans le texte d'un claim** : elle va dans ses `sources`. Le rendu la refuse (code 4) et nomme le claim a corriger
- **Max 3 propositions** : si plus sont pertinentes, basculer les extras en pistes
- **Langue** : francais systematique, pas d'anglicismes sauf termes techniques DIVA

### Decisions au CP5b

| Situation | Action |
|-----------|--------|
| Developpeur demande un ajout | Editer le facts.json, le valider, relancer le rendu et re-presenter |
| Confiance = faible | Verifier que la couche strategique l'affiche (« Confiance globale ») et que le verdict ne promet pas plus |
| Graphe indisponible | Verifier la ligne « Couverture exploration » de la couche strategique |

---

## Recapitulatif des fichiers intermediaires

```
{REPERTOIRE_SORTIE}/
  request.json                  # Phase 1
  queries.json                  # Phase 2a
  raw_results.json              # Phase 2b (Neo4j brut)
  candidates_x12.json           # Phase 2d
  evidence_x13.json             # Phase 3
  preaction-<slug>-<YYYYMMDD>.facts.json    # Phase 4a (fond, source de verite)
  preaction-<slug>-<YYYYMMDD>.metrics.json  # Phase 4a (metriques)
  preaction-<slug>-<YYYYMMDD>.md            # Phase 4b (livrable humain)
```

Ces fichiers peuvent etre conserves ou supprimes apres le CP5b. Le livrable pertinent est le `.md`, avec le `.facts.json` qui le regenere.
