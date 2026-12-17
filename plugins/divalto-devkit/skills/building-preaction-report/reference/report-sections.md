# report-sections.md

## Contenu

- Section 1 -- Comprehension de la demande
- Section 2 -- Exemples de code DIVA similaires
- Section 3 -- Fonctions du langage DIVA utiles
- Section 4 -- Etude d'impact
- Section 5 -- Endroit ou agir
- Section 6 -- Pistes de recherche complementaires
- Section 7 -- Points d'attention
- Annexe -- Sources consultees
- JSON de metriques

---


Detail de chaque section du rapport genere par `build_report.py`.

## Section 1 -- Comprehension de la demande

Source : `request.json`.
Contenu genere deterministe. Le LLM, a l'etape de redaction finale, peut ajouter une note "reformulation finale apres clarifications".

## Section 2 -- Exemples de code DIVA similaires

Source : `evidence.confirmed` + `evidence.new_findings`, tries par ordre d'apparition.

Borne dure : **max 5 exemples**. Si plus sont disponibles, les 5 premiers (tri : score Neo4j decroissant puis ordre d'apparition).

Format par exemple :
- Titre = `ex.from_x12` (candidat Neo4j) ou `ex.pattern` (new finding)
- Fichier + lignes + statut obligatoires
- Fonction englobante affichee si `context_sample.enclosing_block` present
- Snippet dans un bloc de code

Section "Non retrouves dans le code du workspace" separee en fin de section 2 pour les `disappeared`.

## Section 3 -- Fonctions du langage DIVA utiles

Source : fonctions englobantes extraites des `context_sample` des confirmed.

Le template remplit automatiquement les fonctions detectees. A la redaction finale, le LLM **doit** :
- Categoriser chaque fonction en famille (`Framework`, `RecordSql`, `ISAM`, etc.)
- Ajouter des fonctions du langage DIVA pertinentes a la demande (skill `coding-diva-advanced`)
- Borner a 12 fonctions maximum

## Section 4 -- Etude d'impact

### 4.1 Appelants potentiels

Source : `evidence.impact.callers` (tronque a 15 max).
Format : `fichier:ligne -- appelle fonction [STATUT]` + citation de la ligne.

### 4.2 Propagation des changements

**Pas deterministe**. A la redaction finale, le LLM redige selon le type de modification envisagee :
- Ajout de champ -> impact sur les masques, dictionnaire, RecordSql
- Modification de signature -> impact sur tous les appelants. **4.1 n'en est pas la liste** : c'est
  une recherche bornee (5 fonctions candidates, 15 sites retenus) ; un appel au-dela de la borne, ou
  par un nom construit a l'execution, n'y figure pas.
- Cle partagee deplacee (cle de reservation, de cache, de comparaison de liste, index applicatif)
  -> deux voies : **changer la signature** de la fonction existante, ou **ajouter une variante** a
  cote d'elle. Dans le code d'un projet client, changer la signature : cela permet de corriger tous
  les appelants, le compilateur designant chaque appel a migrer. Pour une fonction publique d'un
  add-on, appelee par le code de plusieurs clients, une variante, et le retrait programme de
  l'ancienne : changer la signature casserait la compilation des clients a la livraison suivante.
  Une variante laisse tout site oublie sur l'ancienne cle, sans erreur : deux cles pour la meme
  chose, qui cessent de se voir (#634). Le compilateur ne designe les appels qu'a trois conditions :
  - le nouveau parametre n'a **pas de valeur d'initialisation** -- un parametre formel initialise
    est facultatif (documentation Divalto, « Appel d'une fonction/procedure ») : les anciens appels
    compilent sans rien signaler, exactement comme avec une variante ;
  - les **appels par le nom** (`GetAdressFunction` / `GetAdressProcedure` puis `FunctionCall` /
    `ProcedureCall`, `Xmt_Call`) echappent au compilateur : les chercher par le nom entre guillemets ;
  - le compilateur ne signale que ce qu'il recompile : compiler tout le projet, et recenser a part
    les projets qui appellent la fonction sans etre compiles avec lui.
- Cle d'identite etendue (fonction de comparaison d'une liste triee, critere de doublon, filtre
  d'existence) -> lister **tous** les sites qui recherchent par cette cle, pas seulement celui de la
  demande :
  - une fonction de comparaison n'a pas d'appelant ecrit : elle est atteinte par son nom
    (`GetAdressFunction(" ", "<Nom>", adr)` puis `ListMode(<liste>, 1, adr)`). Chercher `"<Nom>"`
    entre guillemets, en deduire la liste, puis chaque `ListSeek(<liste>` et `ListSearch(<liste>` ;
  - pour chaque site, dire si la valeur recherchee renseigne le champ ajoute. `ListSeek` cherche
    la cle exacte avec la fonction de comparaison : un site qui ne le renseigne pas ne trouve plus
    rien (« recherche infructueuse »), sans erreur de compilation ;
  - une cle qui reprend par ses composants l'identite d'une autre entite (lignes rattachees a une
    adresse par rue, ville...) suit la meme extension, sinon deux lignes de meme nom sous deux
    parents devenus distincts se rejettent comme doublons (#750).
- Valeur d'un champ fixee (« desormais tous les X sont Y ») -> liste des sites qui testent le
  champ, avec pour chacun le verdict toujours vrai / toujours faux / inchange (methode : skill
  `analyzing-diva-request`, page `reference/workflow.md`, « Recenser avant de modifier »).
- Suppression -> verifier qu'aucun appelant n'existe

**Ou ces listes arrivent dans le livrable.** Le rendu (skill `rendering-preaction-livrable`) n'a
pas de section « Propagation » : une liste ecrite ici entre au facts.json comme claims
`impact_caller` du type 3 (« Etude d'impact »), un par site, avec sa source `fichier:ligne`. Or la
selection ne retient le type 3 que s'il y a des appelants, ou au moins un site confirme et plus de
trois trouvailles nouvelles (`content_types.py`, `score_type_3_etude_impact`) : une demande qui
fixe une valeur ou etend une cle d'identite n'en a souvent pas. Forcer alors l'inclusion du type 3
au CP5a ; sinon le rendu filtre ces claims. Meme regle pour la section 4.4.

### 4.3 Surcharges existantes

A la redaction finale, le LLM :
- Cherche les patterns `OverWrittenBy` dans les snippets de la section 2
- Liste chaque surcharge detectee avec son domaine
- Explique l'impact : "le projet X surcharge cette fonction, toute modification devra etre portee la-bas"

### 4.4 Autres points qui portent le meme controle

Les appelants (4.1) disent qui appelle une fonction ; ils ne disent pas ou **le meme controle** est
ecrit autrement. Quand la demande touche un controle (unicite, doublon, existence, valeur
obligatoire), le LLM liste **d'office tous** les points qui le portent sur la meme donnee -- au
minimum la creation ET la modification (hook de cle a la creation, controle en fiche), puis les
autres ecrans de la meme table (saisie simplifiee, terminal portable, import) -- et dit pour chacun
**comment** il teste : quel `Case` du RecordSql, donc quelle colonne (skill `coding-diva-advanced`,
page `reference/recordsql-advanced.md`). Un controle juste en creation et faux en modification laisse
passer le doublon sans aucune erreur (#635) ; corriger le seul point signale laisse les autres en
l'etat.

## Section 5 -- Endroit ou agir

**Totalement redigee par le LLM a l'etape de redaction finale**. Le template fournit un squelette avec une proposition placeholder.

Regles :
- 1 a 3 propositions (pas plus) -- la borne compte les **actions**, pas les sites : une proposition liste tous ses sites (un controle porte en N points, N exemplaires d'un mecanisme)
- Chacune justifiee par un exemple de la section 2 (lien `section 2.N`)
- Indiquer le skill de generation suggere (`creating-diva-entity` pour creer, `modifying-diva-entity` pour modifier)
- Impact estime `faible/moyen/fort`

### Mecanisme deja en place

Quand l'analyse a etabli que le comportement demande est **deja programme** (orchestrateur
`analyzing-diva-request`, page `reference/workflow.md`, « Recenser avant de modifier »), la
proposition ne dit pas « creer sur ce modele » mais :
- le mecanisme et **chacun de ses N exemplaires** (fichier, signature, point d'appel) -- la
  liste entiere, pas un exemple ;
- ce qu'il couvre deja, critere d'acceptation par critere : couvert / a completer / non couvert ;
- quand les exemplaires ont diverge, les deux voies avec leur cout, sans en recommander une :
  completer chaque exemplaire, ou les faire appeler une fonction commune (#901) ;
- l'impact estime compte les N exemplaires, pas un seul.

## Section 6 -- Pistes de recherche complementaires

Mixte : suggestions deterministes (Grep elargi dans le code du workspace, requete Cypher type) + suggestions contextuelles du LLM.

Regles :
- 3 a 5 items
- Types acceptes : Cypher, Grep, fichier, doc, skill
- Chaque item inclut la commande/lien/reference precise

## Section 7 -- Points d'attention

Deterministe depuis les metriques :
- Disclaimer global du graphe (version interrogee)
- Bornes atteintes oui/non
- Duree + fichiers examines
- Nombre de candidats disparus
- Clarification requise oui/non

A la redaction finale, le LLM peut ajouter des points contextuels (effets de bord, conventions domaine).

## Annexe -- Sources consultees

Statistiques de collecte. Deterministe depuis les JSON.

## JSON de metriques

Schema canonique :

```json
{
  "date": "YYYY-MM-DD",
  "slug": "<slug>",
  "request_type": "feature|ticket|unknown",
  "domaine": "RT_|GT_|...|null",
  "metrics": {
    "exemples_similaires": N,
    "fonctions_utiles": N,
    "appelants_potentiels": N,
    "propositions_action": N,
    "pistes_complementaires": N,
    "disclaimers_x12": N,
    "confirmed_x13": N,
    "disappeared_x13": N,
    "new_x13": N,
    "confiance_globale": "faible|moyenne|forte",
    "couverture_neo4j": "disponible|partielle|absente"
  },
  "confiance_globale": "...",
  "couverture_neo4j": "..."
}
```

Utilisation : comparaison de rapports sur plusieurs scenarios, calibration du skill (voir `scoring/`).
