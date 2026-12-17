# report-template.md -- Rappel de la structure du rapport final

Le rapport markdown produit a la phase 4 suit la structure decrite dans le skill `building-preaction-report`, page `reference/report-sections.md`. Ce fichier est un rappel rapide pour l'enrichissement LLM qui precede le CP5b.

## 7 sections + annexe

| # | Section | Source principale | Enrichissement LLM |
|---|---------|-------------------|---------------------|
| En-tete | Metadonnees | request.json + metrics | Aucun (deterministe) |
| 1 | Comprehension de la demande | request.json | Mineur : reformulation finale post-CP1 |
| 2 | Exemples de code DIVA similaires | evidence.confirmed + evidence.new_findings | Aucun (deterministe, borne a 5) |
| 3 | Fonctions du langage DIVA utiles | Fonctions extraites des snippets | **Majeur** : categoriser + ajouter canoniques |
| 4.1 | Appelants potentiels | evidence.impact.callers | Aucun (deterministe, borne a 15) |
| 4.2 | Propagation des changements | -- | **Majeur** : a rediger selon le type de modif |
| 4.3 | Surcharges existantes | -- | **Majeur** : chercher OverWrittenBy dans section 2 |
| 4.4 | Autres points qui portent le meme controle | -- | **Majeur** : lister d'office tous les ecrans qui portent le controle |
| 5 | Endroit ou agir | -- | **Majeur** : 1-3 propositions avec lien section 2 |
| 6 | Pistes complementaires | Suggestions deterministes | Majeur : 3-5 items contextuels |
| 7 | Points d'attention | Metriques | Mineur : conventions domaine |
| Annexe | Sources consultees | evidence.scope | Aucun (deterministe) |

## Enrichissements a faire avant le CP5b

### Section 3 -- Fonctions du langage DIVA utiles

Familles standard :
- `Framework` : `Get_CheckObject_Data`, `Check_*_Field_*`, `Init_Zoom`, `Init_Module`
- `RecordSql` : `Select`, `AddCondition`, `Orderby.Par_*`, `PreInsert`, `PostInsert`
- `ISAM` : `HFileVersion`, `Load_*`, `Check_*`, `Exists_*`
- `HTTP/REST` : `RestCall`, `JsonParse`, `XmlParse`
- `UI/Masque` : methodes Zoom, callbacks cycle de vie
- `Utilitaires` : `Translate`, `Formater_*`, `Trace_SOX_*`

Sources : les skills `coding-diva-advanced` (patterns de langage) et `creating-diva-entity` (architecture d'entite).

### Section 4.2 -- Propagation des changements

Selon le type d'intervention envisage :

- **Ajout de champ** : dictionnaire + masque + RecordSql + audit
- **Modification de signature** : tous les appelants -- la section 4.1 n'en est qu'une recherche bornee
- **Cle partagee deplacee** (reservation, cache, comparaison de liste, index applicatif) : changer la signature dans le code d'un projet client (le compilateur designe chaque appel a migrer, si le nouveau parametre n'a pas de valeur d'initialisation, hors appels par le nom, sur les projets qu'il recompile) ; variante et retrait programme de l'ancienne pour une fonction publique d'add-on (#634)
- **Suppression** : verifier qu'aucun appelant n'existe (sinon blocage)
- **Nouveau zoom** : integration menu, zoom des zooms, constante
- **Cle d'identite etendue** (fonction de comparaison de liste, critere de doublon) : tous les sites qui recherchent par cette cle. La fonction de comparaison est atteinte par son nom (`GetAdressFunction`), la section 4.1 ne la voit pas ; un `ListSeek` / `ListSearch` qui ne renseigne pas le champ ajoute ne trouve plus rien (recherche infructueuse). Detail : skill `building-preaction-report`, section 4.2.
- **Valeur d'un champ fixee** (« desormais tous les X sont Y ») : sites qui testent le champ, verdict toujours vrai / toujours faux / inchange -- `workflow.md`, « Recenser avant de modifier »

Detail, et comment ces listes arrivent dans le livrable (type 3 a forcer au CP5a quand il n'a pas d'appelant) : skill `building-preaction-report`, page `reference/report-sections.md`, section 4.2.

### Section 4.3 -- Surcharges existantes

Grep regex dans les snippets section 2 :

```regex
^\s*OverWrittenBy\s+['"]([^'"]+)['"]
```

Pour chaque match : `Fichier X surcharge par Y dans le domaine Z`. Implication : `toute modification a porter dans la surcharge aussi`.

### Section 4.4 -- Autres points qui portent le meme controle

Une demande qui touche un controle (unicite, doublon, existence, obligatoire) : lister d'office tous les points qui le portent -- creation ET modification, puis les autres ecrans de la table -- avec, pour chacun, la colonne que teste son `Case`. Detail : skill `building-preaction-report`, page `reference/report-sections.md`, section 4.4 (#635).

### Section 5 -- Endroit ou agir (critique)

Format par proposition (1-3 max ; la borne compte les actions, pas les sites -- une proposition liste tous ses sites) :

```markdown
### Proposition N : <titre imperatif en 1 ligne>
- **Fichier(s)** a creer/modifier : <chemins>
- **Fonction(s)** a creer/modifier : <noms>
- **Pattern de reference** : section 2.M (lien interne)
- **Impact estime** : faible | moyen | fort -- <justification 1 ligne>
- **Skill de generation suggere** : `creating-diva-entity` | `modifying-diva-entity` | `binding-zoom-to-field` | aucun
```

Regle absolue : chaque proposition doit citer un exemple concret de la section 2.

#### Mecanisme deja en place

Si le CP4 a etabli que le comportement demande existe deja (`reference/workflow.md`, « Recenser
avant de modifier ») : la proposition liste ses N exemplaires (fichier, signature), dit ce qu'il
couvre deja critere par critere, presente les deux voies quand les copies ont diverge (completer
chaque exemplaire, ou une fonction commune), chacune avec son cout, et chiffre les N sites -- pas
« creer sur ce modele ».

Recommandations courantes :
- Creer une entite -> `creating-diva-entity`
- Modifier une entite existante -> `modifying-diva-entity`
- Surcharger un zoom -> `binding-zoom-to-field`
- Debugger une anomalie -> aucun (l'analyse suffit)

### Section 6 -- Pistes complementaires

3-5 items parmi :
- Requete Cypher supplementaire (advisory) avec code copier-coller
- Grep cible dans le code du workspace, avec commande complete
- Fichier du workspace a lire en entier
- Page de reference d'un skill du devkit a consulter
- Skill existant a invoquer (ex : `testing-erp` pour valider visuellement)

### Section 7 -- Points d'attention

En plus des elements deterministes (bornes, duree, disparus), le LLM ajoute :

- Convention domaine (prefixe, champ cle canonique)
- Effets de bord identifies (cascade compilation, synchro SQL, moulinette CI)
- Disclaimers metier specifiques au domaine

## Regles transverses

1. **Jamais d'invention `fichier:ligne`** : toute reference vient des JSON intermediaires
2. **Toujours lier sections 5 et 2** : chaque proposition d'action doit citer un pattern existant
3. **Marquage graphe / verifie systematique** : verifier avant livraison qu'aucun `[X.12]` n'est nu
4. **Max 3 propositions en section 5** : si plus, basculer en section 6 -- la borne compte les actions ; une proposition liste tous ses sites
5. **Langue francaise** : pas d'anglicismes sauf termes techniques DIVA (RecordSql, OverWrittenBy)
