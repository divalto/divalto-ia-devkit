---
name: analyzing-diva-request
description: >
  Orchestre l'analyse pre-action d'une demande DIVA (user story + criteres d'acceptation,
  ou ticket myService d'anomalie) en mode collaboratif. Produit un rapport de preparation
  pour le developpeur : exemples de code similaires dans le code du client, fonctions du langage
  DIVA reutilisables, etude d'impact, points d'action concrets (fichiers/fonctions a toucher),
  pistes complementaires et points d'attention. Strategie hybride : interroge en priorite
  le graphe `diva-mcp` de la version du projet (advisory) puis verifie systematiquement dans
  le specifique et le standard du workspace. 6 checkpoints de validation humaine -- Claude s'arrete apres chaque
  etape significative pour expliquer et attendre le feu vert. A utiliser quand un developpeur
  colle une user story ou un ticket dans la conversation et demande par ou commencer.
---

# Analyzing DIVA Request

## Contenu

- Quand utiliser
- Prerequis
- Carte des checkpoints
- Workflow complet (4 phases)
- Mode direct (MCP indispo)
- Exemple d'invocation
- Scripts disponibles
- References

---

## Quand utiliser

Un developpeur arrive avec :
- une **user story + criteres d'acceptation** (feature), ou
- un **ticket myService / JIRA** (anomalie).

Il colle le texte dans la conversation et ne sait pas par ou commencer. Ce skill produit un **rapport d'analyse pre-action** qui contient, **selectionnes par pertinence** parmi un catalogue de 9 types :
1. Exemples de code DIVA similaires cibles sur symbole nomme
2. Fonctions du langage DIVA utiles (feature surtout)
3. Etude d'impact (callers + propagation)
4. Endroit ou agir (propositions d'action amorcees)
5. Pistes de recherche complementaires
6. Points d'attention (surcharges/effets de bord reels)
7. Constantes et conventions metier (Ce4, TiCod, ...)
8. Parametrage dossier (si detecte dans keywords)
10. Verification prealable (commandes a lancer avant de coder)

**Seuls les types pertinents pour CETTE demande sont inclus** (tracabilite dans `metrics.json` via `types_included`). Pour un ticket anomalie, le type 2 est generalement omis (le dev connait le langage). Pour une feature, les types 7/8 sont moins souvent pertinents.

Le resultat final est un markdown dans `{REPERTOIRE_SORTIE}/preaction-<slug>-<YYYYMMDD>.md` + des metriques JSON avec tracabilite de la selection.

> **Mode plan / lecture seule** : ce skill ecrit sur disque a chaque phase. En **mode plan**, le pipeline file-based ne s'execute pas -- voir la section [« Mode plan / lecture seule »](#mode-plan--lecture-seule) pour l'approche read-only adaptee.

---

## Prerequis

- **Skills consommes** (installes avec ce plugin, a cote de celui-ci) :
  - `parsing-diva-request`
  - `querying-diva-graph`
  - `searching-erp-sources`
  - `building-preaction-report` (fond) et `rendering-preaction-livrable` (forme)
- **MCP** : `diva-mcp` (graphe de la version du projet, advisory) -- optionnel, degradation gracieuse si indispo
- **Racines et version** : `{CHEMIN_SPECIFIQUE}`, `{CHEMIN_ERP_STANDARD}` et version ERP du contrat de session de `understanding-integrator-workspace` (sa page `reference/contrat-session.md`) -- aucune valeur par defaut
- **Dossier de sortie** : `{REPERTOIRE_SORTIE}`, chemin **absolu** d'un dossier du workspace du collaborateur (par exemple `<workspace>/output`), fixe avant la phase 1 ; tous les fichiers de l'analyse y sont ecrits. Jamais un chemin relatif ni un dossier sous le repertoire du plugin : les scripts des commandes sont nommes depuis le repertoire des skills du plugin, une sortie relative y atterrirait, et le hook du plugin y refuse l'`Edit` que demandent les CP1, CP3, CP5a et l'enrichissement de la phase 4b
- **Python** : launcher `py`, Jinja2 3.1+

---

## Carte des checkpoints

```
Developpeur colle user story / ticket
         |
         v
  Phase 1 : PARSE
         |
   CP1 -- Comprehension / reformulation
         |
         v
   decision CP2 : perimetre de recherche
         |
         v
  Phase 2 : QUERY GRAPHE (advisory)
         |
   CP3 -- Candidats Neo4j priorises
         |
         v
  Phase 3 : VERIFY dans le code du workspace (source de verite)
         |
   CP4 -- Confirme / disparu / nouveau
         |
         v
  Phase 4a : BUILD FACTS (fond, refs sources)
         |
   CP5a -- Validation du fond (facts.json)
         |
         v
  Phase 4b : RENDER LIVRABLE (forme, 3 couches)
         |
   CP5b -- Validation de la forme (livrable.md)
         |
         v
     Livrable developpeur (autonomie documentaire)
```

Separation fond / forme : le fond (`facts.json`) porte les refs aux sources ; le
livrable (`.md` 3 couches : strategique / tactique / technique) est autonome et
n'affiche aucune ref. Un auditeur qui veut verifier ouvre le facts.json.

Format des checkpoints : `> **CHECKPOINT CPn -- titre**`. A chaque CP, Claude doit :
1. Presenter ce qui a ete fait, les choix, le resultat
2. Attendre la validation humaine
3. Si refus : corriger et represenrer

Ne jamais sauter un checkpoint, meme trivial.

---

## Workflow complet (4 phases)

### Phase 1 -- Parse de la demande

Le developpeur colle le texte de la demande dans la conversation. Fixer d'abord `{REPERTOIRE_SORTIE}` (Prerequis) avec lui.

> **Sources de la demande** : texte colle par le collaborateur. Une reference de carte (numero, adresse) ou son JSON brut est refusee par le parser (`input_not_text`) : le devkit ne lit aucun outil de suivi, demander le texte ; PDF illisible : demander un export texte -- detail dans [reference/workflow.md](reference/workflow.md).

```
echo "<texte colle par le developpeur>" | \
  py parsing-diva-request/scripts/parse_request.py \
    > "{REPERTOIRE_SORTIE}/request.json"
```

Sortie : `request.json` avec type, resume, acteurs, donnees, domaine_pressenti, keywords, CA, message_erreur, needs_clarification.

Lire `request.json` et presenter au developpeur ce que Claude a compris.

**Limites connues du parser** : sur une US longue au format narratif (multi-CA entrelaces, messages d'erreur avec placeholders `JJ/MM/DDDD`), `parse_request.py` produit souvent :
- `domaine_pressenti` errone (ex: matche "reglement" au lieu d'"affaire" comme domaine dominant)
- `keywords_techniques` faibles (1-2 items)
- `donnees` polluees par des placeholders (`DDDD`, `PREFPINO`) detectes comme data
- `ca_detectes` vide

**Claude doit systematiquement red-team le parse au CP1** et proposer des corrections :
1. Verifier le domaine contre la liste canonique des prefixes ERP (GT_, RT_, GG_, CC_, RC_, PP_, GA_, QU_, GR_, A5)
2. Enrichir `keywords_techniques` avec les noms metier DIVA canoniques (Situation, PaiementDirect, SousTraitant, Autoliquidation, etc.)
3. Nettoyer `donnees` des placeholders
4. Extraire les CA depuis le texte narratif et les inscrire dans `ca_detectes` (format "CAn: <description>")

L'edition manuelle du `request.json` au CP1 est acceptee -- c'est meme le role du LLM : le parser fait le gros oeuvre, le LLM affine avec le contexte metier.

> **CHECKPOINT CP1 -- Comprehension de la demande**
> Presenter au developpeur :
> - Type detecte (feature / ticket / unknown)
> - Resume de la reformulation (1-3 phrases)
> - Acteurs metier, donnees manipulees, domaine ERP pressenti
> - Keywords techniques et metier extraits
> - CA et regles `RGn` detectes (si feature) ou message d'erreur (si ticket) ; une regle a critere Oui/Non : verifier que le cas contraire est traite, sinon le demander avant tout code (#564)
> - Flag `needs_clarification` si leve
> - **Perimetre et version du projet** : lire le contrat de session de `understanding-integrator-workspace` -- `{CHEMIN_SPECIFIQUE}` et `{CHEMIN_ERP_STANDARD}` (exactement les lignes de l'implicite, specifique et standard lus comme un tout) et la version ERP du standard resolu (segment versionne de `repobjet` / des lignes STANDARD ; **jamais** `versioncible`, version du runtime : `"X.48"` sur un projet X.13). Rien ne garantit un standard X.13. Faire **confirmer** la version via `AskUserQuestion` avant tout appel `diva-mcp` (une fois pour la session, version deduite en option recommandee, sa preuve dans l'intitule ; en migration, source **et** cible ; un « oui » ne la contient pas). Passer chaque racine en `--spec-root` / `--erp-root`, la version en `--version` et en `version=` de chaque appel `diva-mcp`, et borner **toute** recherche (scripts, `Grep`, `Glob`, agent Explore) a ces racines -- voir `reference/workflow.md`, « Perimetre de recherche ».
>
> Question : **Ma comprehension est-elle correcte ? Des precisions a ajouter ?**
>
> Si `needs_clarification=true` OU type=unknown : demander explicitement au developpeur de completer avant de continuer.
> Attendre validation avant phase 2.

---

### Phase 2 -- Query du graphe (advisory, version du projet)

Generer les requetes Cypher parametrees :

```
py querying-diva-graph/scripts/query_neo4j.py \
    --mode generate --request "{REPERTOIRE_SORTIE}/request.json" \
    > "{REPERTOIRE_SORTIE}/queries.json"
```

Lire `queries.json` pour obtenir la liste des requetes a executer.

**Pour chaque requete**, invoquer l'outil MCP d'execution Cypher :

```
mcp__plugin_divalto-devkit_diva-mcp__query_cypher(query=<cypher>, version=<version confirmee au CP1>)
```

> **Nom d'outil stable** : c'est bien `mcp__plugin_divalto-devkit_diva-mcp__query_cypher` -- **PAS** un prefixe UUID dynamique (`mcp__<uuid>__...`) ni l'ancien nom `read_neo4j_cypher`. Appeler un nom inexistant fait echouer l'appel et bascule a tort en « mode direct » degrade (grep aveugle) alors que le graphe repond. Outils differes : charger leur schema (`ToolSearch`, ceux de la tache) avant le premier appel. Commencer par `get_schema` : le compte de chaque etiquette dit quels outils de haut niveau la base ne sert pas ; un echec d'outil se lit avant de conclure (`querying-diva-graph/reference/mcp-query-pitfalls.md`, section 5.2), `query_cypher` est le repli -- tous avec `version=`. Le graphe est servi de X.7 a X.13 : avant X.7, le dire et passer en mode direct.

Collecter les resultats bruts dans un dict Python dont les cles sont `<template>:<parameter>` et les valeurs sont les listes de rows retournees ; une requete en echec garde sa reponse d'erreur (`{"error": ...}`), jamais `[]`. Ecrire dans `{REPERTOIRE_SORTIE}/raw_results.json`.

**Si une partie des requetes echoue** (timeout, erreur) : continuer ; la consolidation garde ce qui a repondu, passe `neo4j_status` a `partial` et le CP3 le dit (« N requetes sur M en echec ») ; la phase 3 elargit sa recherche comme en mode direct. Si toutes echouent : mode direct (voir section "Mode direct").

Consolider :

```
py querying-diva-graph/scripts/query_neo4j.py \
    --mode consolidate --request "{REPERTOIRE_SORTIE}/request.json" \
    --results "{REPERTOIRE_SORTIE}/raw_results.json" --version "<version confirmee au CP1>" \
    > "{REPERTOIRE_SORTIE}/candidates_x12.json"
```

Cadrage CP2 avant le CP3 : **3 scenarios** declenchent ce checkpoint conditionnel :
- `> 50` candidats : perimetre trop large, restreindre avant phase 3
- `0 candidat` (ou < 2) : requete Cypher muette, **ne pas avancer en phase 3 sur un graphe vide**
- Doute du LLM sur la pertinence des keywords

> **CHECKPOINT CP2 -- Perimetre et mots-cles (si > 50 candidats, 0 candidat, OU doute)**
> Ce CP est conditionnel mais **obligatoire** dans les 3 cas ci-dessus.
>
> **Cas "> 50 candidats"** : presenter top 10, distribution par module, keywords utilises. Proposer de restreindre (ajouter keywords, restreindre domaine).
>
> **Cas "0 candidat"** : c'est un signal fort que le pipeline Neo4j est degradé. Avant d'avancer en phase 3 :
> 1. Verifier les keywords extraits par le parser (sont-ils specifiques et corrects ?). Rappel : `parse_request.py` expanse automatiquement les abreviations du catalogue [`abreviations-divalto.md`](../parsing-diva-request/reference/abreviations-divalto.md) (ctm <-> contremarque, pce <-> piece, cmde <-> commande, ...). Les expansions apparaissent deja dans `request.keywords_metier`.
> 2. Proposer **2-3 reformulations concretes** au developpeur :
>    - synonymes metier (ex: "piece" -> "document", "bon")
>    - abreviations DIVA **non listees** dans le catalogue (si une pertinente manque, l'ajouter au catalogue pour les prochains runs)
>    - desambiguisation du domaine si `domaine_pressenti` semble faible
> 3. Verifier que `domaine_pressenti` est correct (prefixe parmi GT_, RT_, GG_, CC_, RC_, PP_, GA_, QU_, GR_, A5).
> 4. Si Neo4j est disponible mais 0 candidat apres ces ajustements : basculer en mode direct (code du workspace) en informant explicitement le developpeur que la phase 2 n'a rien apporte.
>
> **Cas "zone d'action = SPECIFIQUE partenaire"** : 0 candidat du graphe ne veut pas dire « rien trouve » -- le graphe ne decrit que le standard. Verifier que la phase 3 recoit bien les racines du specifique (`--spec-root`) : `reference/workflow.md`, « Perimetre de recherche ».
> **Ne pas continuer en silence avec `candidates_x12` vide** -- sans signal amont, la phase 3 grep aveugle produit majoritairement du bruit.
>
> Question : **Ces candidats te semblent pertinents ? Faut-il restreindre les keywords / les elargir / changer de domaine ?**

> **CHECKPOINT CP3 -- Candidats du graphe priorises (advisory)**
> Presenter :
> - Nombre de candidats par categorie (programs, functions, tables, entities)
> - Top 10 candidats avec score
> - **Disclaimer** explicite sur chaque liste : "Graphe <version interrogee>, a verifier dans le code du workspace"
> - Pistes ecartees et pourquoi (hors-scope) -- jamais sur un sigle non resolu ; un ecran Telnet n'entre que sur demande du collaborateur : `searching-erp-sources`, "Ce qu'une recherche dans les sources ne prouve pas"
>
> Question : **Ces candidats sont-ils pertinents ? Je lance la verification dans le code du workspace ?**
>
> Si le developpeur retire des candidats : editer `candidates_x12.json` en consequence avant la phase 3.
> Attendre validation avant phase 3.

---

### Phase 3 -- Verify dans le code du workspace (source de verite)

**Etape 3a** -- Identifier les symboles metier a cibler dans les snippets. Parcourir `candidates_x12.json.functions` et extraire les noms de procedures/fonctions qui matchent le domaine du ticket (ex: pour contremarque : `ActionERP_Contremarque_Client_SupprLienCtm`, `ActionERP_Contremarque_*`). Si `candidates_x12.json.functions` est vide (cas frequent quand Neo4j n'a pas remonte de symbole precis), deriver depuis `request.keywords_techniques` et proposer la liste au developpeur. Avant de proposer une action, recenser ce que la demande touche en plusieurs points (valeur de champ fixee, nouvelle sorte de ligne, libelle signale, mecanisme deja programme) : `reference/workflow.md`, « Recenser avant de modifier ».

Lancer la verification avec le flag `--symbols` pour centrer les snippets sur les symboles cibles :

```
py searching-erp-sources/scripts/verify_x13.py --candidates "{REPERTOIRE_SORTIE}/candidates_x12.json" \
    --request "{REPERTOIRE_SORTIE}/request.json" --spec-root "{CHEMIN_SPECIFIQUE}" --erp-root "{CHEMIN_ERP_STANDARD}" \
    --version "<version du contrat>" --domain-scope auto --symbols "<Symbol1>,..." \
    --max-matches 50 --max-files 10000 --timeout 300 > "{REPERTOIRE_SORTIE}/evidence_x13.json"
```

Lire `evidence_x13.json` : `confirmed` (chacun avec potentiellement `targeted_symbol`), `disappeared`, `new_findings`, `impact.callers`.

Si peu de confirmes (< 3) et domaine-scope etait limite : proposer au developpeur d'elargir avec `--domain-scope all` (consentement explicite car plus lent).

> **CHECKPOINT CP4 -- Verification (confirme / disparu / nouveau, avec leur origine)**
> Presenter :
> - Nombre de confirmes / disparus / nouveaux
> - Liste des confirmes avec `fichier:ligne` + fonction englobante + `targeted_symbol` (si present)
> - Liste des disparus (candidats du graphe absents du code lu)
> - Liste des nouveaux (decouvertes hors graphe), chacune dite standard ou specifique
> - Metrique : duree, fichiers examines, bornes atteintes
>
> Question : **Ces pistes confirmees sont-elles les bonnes ? Besoin de cibler d'autres symboles ou d'approfondir un element ?**
>
> **Zone d'action = specifique partenaire** (phase 2 vide, trouvailles d'origine `specifique` en phase 3) : l'analyse est faisable telle quelle, la phase 4 l'accepte -- `reference/workflow.md`, « Perimetre de recherche ».
>
> Si le developpeur veut cibler d'autres symboles : relancer `verify_x13.py` avec une liste `--symbols` etendue. Si un fichier/ligne merite un approfondissement : relancer `extract_context.py`. Attendre validation avant phase 4.

---

### Phase 4 -- Fond (facts.json) + Forme (livrable 3 couches)

**Phase 4a -- Generer le FOND** via `build_facts.py` :

```
py building-preaction-report/scripts/build_facts.py \
    --request "{REPERTOIRE_SORTIE}/request.json" \
    --candidates "{REPERTOIRE_SORTIE}/candidates_x12.json" \
    --evidence "{REPERTOIRE_SORTIE}/evidence_x13.json" --erp-root "{CHEMIN_ERP_STANDARD}" \
    --output-dir "{REPERTOIRE_SORTIE}"    # --erp-root se repete : une fois par ligne STANDARD, dans l'ordre
```

Le script :
1. Calcule un `ReportContext` depuis les 3 JSON.
2. Evalue chaque type du catalogue (`content_types.py`) -> `selection` avec score, inclus/omis, raison.
3. Amorce le contenu de chaque type (seeds heritage de `build_report.py`).
4. Transforme chaque seed en `Claim` typees (`example`, `call_chain`, `action_site`, `verification`, `literal_table`, `overwrite_warning`, `dossier_param`, `hint`, `impact_caller`, `function`).
5. Nettoie les textes narratifs (supprime les paths absolus, les `foo.dhsp:123`).
6. Assemble un `FactsDocument` valide (schema v1.0).
7. Ecrit `{REPERTOIRE_SORTIE}/preaction-<slug>-<YYYYMMDD>.facts.json` + `{REPERTOIRE_SORTIE}/preaction-<slug>-<YYYYMMDD>.metrics.json`.

> **CHECKPOINT CP5a -- Validation du fond**
>
> Presenter :
> - Chemin du facts.json et du metrics.json
> - Nombre de claims par layer (strategic / tactical / technical)
> - `selection` : types inclus (ids, raisons) et types omis (ids, raisons)
> - Verdict synthese extrait du fond
>
> Questions :
> - **Les claims reflechissent-ils correctement ce qui a ete trouve en phase 3 ?**
> - **La selection est-elle adequate ? Un type important est-il omis ou surrepresente ?**
>
> Si le dev veut corriger (enlever un claim errone, forcer l'inclusion d'un type omis, ajouter un constat etabli
> hors fichier source -- sa source : `{"nature": "documentation"}` ou `"constat"`, et sa provenance en clair dans `path`) :
> editer le facts.json directement, puis le valider : `py building-preaction-report/scripts/facts_schema.py <facts.json>` (code 0, sinon il nomme le claim fautif). Il reste la source de verite pour le rendu. Attendre validation avant la phase 4b.

---

**Phase 4b -- Generer la FORME** via `render_livrable.py` :

```
py rendering-preaction-livrable/scripts/render_livrable.py \
    --facts "{REPERTOIRE_SORTIE}/preaction-<slug>-<YYYYMMDD>.facts.json" \
    --output-dir "{REPERTOIRE_SORTIE}"
```

Le renderer :
1. Charge le facts.json.
2. Filtre les claims dont le content_type_id est exclu par `selection`.
3. Assemble les 3 couches (strategique / tactique / technique) via Jinja2.
4. Applique le validator anti-regression (stubs, chemins absolus, marqueurs X.12/X.13,
   refs fichier:ligne, balises HTML non supportees Mermaid, fragments pronom-relatif).
5. Ecrit `{REPERTOIRE_SORTIE}/preaction-<slug>-<YYYYMMDD>.md` (UTF-8 + LF).

Le livrable n'affiche **aucune** reference aux sources : chemins absolus, balises
statut X.12/X.13, `foo.dhsp:123` -- tout cela reste dans le facts.json. Le dev
qui veut auditer une affirmation ouvre le facts.json : chaque source y porte son chemin
absolu et sa ligne, ou sa nature et sa provenance. Un rendu refuse nomme le claim a corriger.

**Enrichissement LLM marginal** (contrairement a V1) : le script amorce **deterministiquement** la matiere de chaque type retenu. Le LLM intervient avant la validation de la forme (CP5b) uniquement pour :

1. **Preciser l'hypothese** dans les propositions de la section "Endroit ou agir" (type 4) -- 1 ligne par proposition.
2. **Ajouter le "pourquoi"** sur 1 ligne par exemple de la section "Exemples" (type 1) si le symbole cible ne suffit pas.
3. **Categoriser les fonctions par famille** si le type 2 est inclus (feature).
4. **Verifier la coherence de la selection** -- proposer au developpeur de surcharger manuellement si un type pertinent a ete omis ou inversement.

Utiliser l'outil `Edit` sur le **facts.json**, jamais sur le livrable rendu (il se regenere, cf. CP5b), puis le valider (`facts_schema.py`, comme au CP5a) et relancer le rendu. Ne **pas** reecrire le fond entier -- modifications chirurgicales (principe 3 de `4PRINCIPLES.md`).

**Etape obligatoire avant CP5b -- Auto-reception dev persona + scoring grille**

Avant de presenter le rapport au developpeur, Claude doit appliquer les **3 rituels** ci-dessous + un **scoring structure** :

**Rituel R1 -- Red team (3 questions)** lues sur le markdown final :
1. Si j'etais le collaborateur sans contexte, qu'est-ce qui me sauterait aux yeux comme bizarre ?
2. Chaque phrase est-elle un enonce complet (sujet + verbe + complement) ?
3. Chaque balise (MD, Mermaid, HTML) va-t-elle effectivement rendre comme prevu dans Claude Desktop ?

**Rituel R2 -- Non-superlatif** : interdit de dire "TRES satisfaisant / parfait / excellent" sans score mesure.

**Rituel R3 -- Max 2 reruns** : si 2 rendus `render_livrable.py` ne suffisent pas, basculer en `Edit` chirurgical du facts.json + signaler bug amont.

**Scoring structure** : noter chaque axe 0-3, calculer la moyenne :

| Axe | Questions a se poser pendant la lecture |
|-----|------------------------------------------|
| 1. Comprehension anomalie | Observe est-il une phrase complete ? Attendu est-il precis ? Declencheur UI identifie ? |
| 2. Chaine d'appels | Labels Mermaid lisibles (pas de HTML non rendu) ? Causalite correcte (lignes attribuees a la bonne fonction) ? Gap marque en orange ? |
| 3. Plan d'action | Commandes concretes et copiables ? Critere de succes explicite ? |
| 4. Tracabilite | Chaque affirmation a sa source dans le facts.json (chemin absolu et ligne, ou nature et provenance) ? Le livrable ne cite que des noms de fichiers courts, sans chemin ni ligne ? |
| 5. Reference metier | Tables de codes (Ce4...) presentes quand pertinent ? |
| 6. Densite / signal | Taille < 200L (cf `metrics.report_size_lines`) ? Signal/bruit eleve ? |

**Seuils** :
- Score moyen **>= 2.8/3** : presenter au CP5b (palier "tres satisfaisant").
- Score moyen **2.3-2.8** : corriger chirurgicalement (`Edit`) puis re-scorer. NE PAS presenter tel quel.
- Score moyen **< 2.3** : le probleme est amont (pipeline, inputs). Ne pas bricoler le rapport -- remonter au CP2/CP3/CP4 pour ajuster la source.

**Violations bloquantes** (score 0 sur l'axe concerne si presentes) :
- Un observe commence par un pronom relatif ("qui", "que", "dont")
- Une balise HTML non rendue dans Mermaid (`<code>`, `<em>`)
- Un italique `_..._` contient un placeholder `<X>` (casse le rendu)
- Un stub `(cf. ticket d'origine)`, `a completer`, `TODO`, `FIXME`
- Une attribution causale fausse dans la chaine d'appels

**Verification automatique** : `render_livrable.py` lance `validate_livrable()` avant d'ecrire et echoue (exit 4, rien n'est ecrit) si un pattern interdit est detecte ; le message nomme les claims du facts.json qui le portent. Ne **pas** corriger le markdown : corriger ces claims et relancer le rendu. Si aucun claim n'est nomme, le motif vient des gabarits du skill `rendering-preaction-livrable`, qui sont dans le plugin installe (le hook y refuse l'`Edit`) : le dire au collaborateur et le remonter en RETEX.

Livrer au CP5b **uniquement** le rapport qui :
1. Passe `validate_livrable()` (exit 0)
2. Score >= 2.8/3 sur la grille dev persona
3. Ne contient aucune violation bloquante ci-dessus

> **CHECKPOINT CP5b -- Validation de la forme (livrable)**
>
> Presenter :
> - Chemin du livrable `.md`
> - Taille (lignes), cible < 200 pour un ticket typique
> - Extrait de chaque couche (3 premieres lignes de strategique / tactique / technique)
> - Resultat du validator (0 violation attendue -- sinon le rendu a echoue en amont)
> - Rituels R1/R2/R3 (red team, non-superlatif, max 2 reruns) appliques au livrable
> - Scoring grille 6 axes applique au livrable, moyenne attendue >= 2.8/3
>
> Questions :
> - **Le livrable est-il lisible et actionnable ? La couche tactique donne-t-elle une vraie carte d'implementation ?**
> - **La couche strategique est-elle autonome (chef projet peut-il s'y arreter) ?**
> - **Ajustements visuels avant livraison ? (tailles sections, wording...)**
>
> Si le developpeur veut ajuster :
> - Modification du *contenu* (claim errone, type omis a forcer) -> editer le facts.json et relancer render_livrable.py.
> - Modification de la *forme* (ordre, ton, structure) -> les gabarits Jinja2 du skill `rendering-preaction-livrable` sont dans le plugin installe, ou le hook refuse l'`Edit` : retoucher le livrable rendu, dans `{REPERTOIRE_SORTIE}`, apres le dernier rendu (un nouveau rendu ecrase ces retouches), sans y mettre ce que `validate_livrable()` refuse ; une forme a changer pour tous les rendus se remonte en RETEX.
>
> **Le contenu ne se corrige pas dans le livrable.md** : il se regenere a partir du fond, la correction vise le facts.json. Seules les retouches de forme ci-dessus se font sur le livrable rendu, en dernier.

---

## Mode direct (MCP indispo)

Si `diva-mcp` est inaccessible (erreur reseau, token expire, timeout global) :

1. A la phase 2, `mcp__plugin_divalto-devkit_diva-mcp__query_cypher` echoue **reellement** (reseau / token expire / timeout) -- et NON parce que le nom d'outil ou un argument est faux (`An error occurred invoking` sans detail : verifier les arguments, relancer une fois). Ne basculer en mode direct que sur un echec reel.
2. Invoquer la consolidation en mode unavailable :
   ```
   py querying-diva-graph/scripts/query_neo4j.py \
       --mode consolidate --request "{REPERTOIRE_SORTIE}/request.json" \
       --neo4j-status unavailable \
       > "{REPERTOIRE_SORTIE}/candidates_x12.json"
   ```
3. Presenter un CP3 allege : "Neo4j inaccessible, verification directe dans le code du workspace"
4. Phase 3 : `verify_x13.py` cherche `request.keywords_techniques` puis les 5 premiers `keywords_metier` (de meme sous `partial`). Toutes les trouvailles sont `[NOUVEAU]`, chacune avec son origine (specifique / standard).
5. Phase 4 : le rapport indique "Couverture Neo4j : absente" en en-tete.

Le workflow ne plante jamais.

---

## Mode plan / lecture seule

Ce skill est un **orchestrateur qui ecrit sur disque** a chaque phase (`{REPERTOIRE_SORTIE}/request.json`,
`{REPERTOIRE_SORTIE}/queries.json`, `{REPERTOIRE_SORTIE}/evidence_x13.json`, `{REPERTOIRE_SORTIE}/*.facts.json`, livrable `.md`) et
lance des scripts `py`. En **mode plan** (session en lecture seule, un seul fichier plan
editable), ces ecritures sont **interdites** -- la phase 1 echoue des la premiere ecriture
(`{REPERTOIRE_SORTIE}/request.json`).

**Approche adaptee (lecture seule)** -- garder la strategie de fond, retirer la persistance :

1. **Ne pas executer le pipeline file-based.** Mener l'analyse **read-only** :
   - exploration ciblee via agents **Explore** + **Read**, **bornee aux racines du contrat** (CP1) ;
   - graphe **`diva-mcp`** de la version confirmee (advisory) pour les candidats ;
   - meme logique hybride **graphe -> verification dans le specifique et le standard du workspace**
     (cf. phases 2-3), mais **sans** ecrire les `{REPERTOIRE_SORTIE}/*.json`.
2. **Restituer l'analyse directement** dans le fichier plan (via `ExitPlanMode`) ou en
   conversation, a la place du livrable `{REPERTOIRE_SORTIE}/*.md` -- reprendre en texte la structure du
   rapport (les types de contenu pertinents de « Quand utiliser »), sans generer de fichier.
3. Les scripts restent une **reference de logique** (ce qu'ils calculent guide l'analyse),
   mais ne sont **pas** lances tant qu'ils ecrivent sur disque.

**A defaut** (analyse complete file-based requise) : signaler que ce skill n'est pas
compatible mode plan et proposer de **sortir du mode plan d'abord**, puis relancer le pipeline
normal.

> Le fond (strategie hybride, catalogue de types de contenu, regles de marquage graphe / verifie dans le code)
> reste pleinement valable en mode plan ; seule la **couche de persistance** (ecritures
> `{REPERTOIRE_SORTIE}`) est court-circuitee.

---

## Exemple d'invocation

Developpeur colle :

```
En tant que gestionnaire reglement, je veux saisir la famille de reglement
sur la fiche client, afin de regrouper les reglements par famille.

Criteres d'acceptation :
- Le zoom famille reglement est accessible depuis le menu Retail
- La saisie de la famille est obligatoire sur la fiche client
- La suppression d'une famille est bloquee si des reglements existent
```

Claude enchaine :
1. **Phase 1** : parse_request.py -> CP1 "Ma comprehension..."
2. **Phase 2** : query_neo4j.py generate + MCP -> consolidate -> CP3 "Candidats pertinents..."
3. **Phase 3** : verify_x13.py -> CP4 "Pistes confirmees..."
4. **Phase 4** : build_facts.py -> CP5a, puis render_livrable.py -> CP5b "Rapport final..."

Livrable : `{REPERTOIRE_SORTIE}/preaction-famille-reglement-fiche-client-<YYYYMMDD>.md` (slug calcule par `build_facts.py`, repris par `render_livrable.py`).

---

## Scripts disponibles

Cet orchestrateur n'a **aucun script propre** -- il chaine les scripts des 5 skills atomiques. Voir :

- `parsing-diva-request/scripts/parse_request.py`
- `querying-diva-graph/scripts/query_neo4j.py`
- `searching-erp-sources/scripts/verify_x13.py`
- `searching-erp-sources/scripts/extract_context.py`
- `building-preaction-report/scripts/build_facts.py` puis `rendering-preaction-livrable/scripts/render_livrable.py`

Pour les details de chaque script, voir les `SKILL.md` correspondants.

---

## References

- `reference/workflow.md` -- detail etape par etape avec commandes copier-coller
- `reference/report-template.md` -- rappel de la structure du rapport final
