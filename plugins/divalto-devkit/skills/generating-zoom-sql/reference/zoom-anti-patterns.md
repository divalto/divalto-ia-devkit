# Anti-patterns Zoom SQL — Regles ZSQL01-ZSQL11

Anti-patterns Zoom SQL : le digest livré avec ce skill.

---

## Regles verifiees par validate_zoom.py

| Regle | Severite | Description | Detection | Regle linter |
|-------|----------|-------------|-----------|--------------|
| ZSQL01 | **error** | Procedure obligatoire manquante : ZoomDebut ou ZoomApresCle | Definition `Procedure` hors commentaire ; ZoomApresCleCreation absente : `non_verifie` ; pas sur une surcharge | `Z01` |
| ZSQL02 | warning | `preturn` absent apres `Zoom.OK = 'I'/'S'/'C'` (convention du generateur) | Avec `--tokens` seulement : analyse ligne par ligne ; pas sur une surcharge | -- |
| ZSQL03 | **error** | Melange de prefixes domaine (RT_ dans un zoom GT_, etc.) | Recherche des appels Pre/Post avec mauvais prefixe | `Z03` |
| ZSQL04 | **error** | Module ficsql absent | Pour chaque prefixe de framework appele (`XX_..._RecordSql`, `XX_ClearAllCondition`...), `Module xxpmficsql.dhop` dans le zoom ou un fichier inclus | `Z08` |
| ZSQL05 | warning | Zoom genere avec libelle sans test du prefixe `-` de ZOOM.Scevaleur | Avec `--tokens` et `has_libelle` vrai seulement : une comparaison de `Scevaleur` a `'-'` dans le code hors commentaire (`Mid(...,1,1) = '-'`, `Left(...,1) = '-'`) ; pas sur une surcharge | `Z10` |
| ZSQL06 | warning | OverWrittenBy absent ou incoherent | Directive `OverWrittenBy`, avec ou sans guillemets, hors commentaire + comparaison avec token ; pas sur une surcharge | -- |
| ZSQL07 | **error** | `majuser=true` absent dans PreUpdate | Recherche dans l'appel PreUpdate_recordSql | `M04` |
| ZSQL08 | warning | Zoom.Valretour non initialise dans ZoomValidation (convention du generateur) | Avec `--tokens` seulement : analyse de la section ZoomValidation ; pas sur une surcharge | `S08` |
| ZSQL09 | **error** | Fichier pas en ISO-8859-1 + CRLF | Analyse binaire | -- |
| ZSQL10 | warning | 4e lettre du nom de fichier differente de `z` | Lue **seulement si la 3e lettre est `e`** -- convention `[prefixe 2 lettres]ez[id]_sql.dhsp` | -- |
| ZSQL11 | warning | Nommage incoherent avec les tokens | Comparaison RecordSql et _Sel avec tokens | -- |

> **La colonne « Regle linter ».** `validate_zoom.py` et `lint_diva.py` verifient
> parfois la meme chose et le disent avec deux codes : c'est le prix d'un prefixe par
> outil, et cette colonne fait le lien. Six cellules sur onze portent un code. Et
> trois de ces six meritent un mot :
> `Z01`, `Z10` et `S08` sont **declares** par le linter mais absents de son registre,
> donc jamais executes (marques *V2* dans ses pages). Ici, ils le sont.
>
> Une cellule vide dit que la verification n'existe que du cote producteur. Celle de
> `ZSQL02` l'est parce que le linter ne verifie plus le `preturn` apres `Zoom.Ok` : la
> documentation Divalto ne l'exige pas, c'est une convention du gabarit. `ZSQL06`
> merite la meme precision : le linter a bien une regle sur `OverWrittenBy` en
> `.dhsp`, mais elle verifie que sa VALEUR pointe un `.dhop` -- pas sa presence ni sa
> coherence avec le token. Ce n'est pas la meme regle. Et pour `ZSQL09`, le linter
> controle l'encodage sur quatre extensions, jamais sur `.dhsp`.

---

## Detail des regles principales

### ZSQL01 — Procedures obligatoires (ERREUR)

La documentation Divalto (page « Module Diva du Zoom ») : « Les procedures suivantes sont
obligatoires. Toutes les autres sont facultatives. ZoomDebut. ZoomApresCle. ZoomApresCleCreation
(si la creation est autorisee). » La regle leve donc en erreur sur une ZoomDebut ou une
ZoomApresCle absente (une definition en commentaire ne compte pas). Le zoom seul ne dit pas si la
creation est autorisee : une ZoomApresCleCreation absente est rendue dans `non_verifie`, sans effet
sur `valid`. Les 24 autres procedures du gabarit ([zoom-procedures.md](zoom-procedures.md)) sont
facultatives et ne sont pas exigees.

Au standard X.13, les 1 121 `*_sql.dhsp` qui portent une procedure `Zoom*` definissent tous
ZoomDebut et ZoomApresCle ; 181 d'entre eux n'ont pas de ZoomApresCleCreation. Les 91 autres
`*_sql.dhsp` ne sont pas des zooms (aucune procedure `Zoom*`) : ZSQL01 les signale -- ce validateur
ne juge que des zooms.

### ZSQL02 — preturn apres Zoom.OK (WARNING, convention du generateur)

**Ce que la regle verifie :** que le zoom genere sort de la procedure (`preturn`) dans les trois
lignes qui suivent `Zoom.OK = 'I'`, `'S'` ou `'C'` -- ce que fait le gabarit, pour ne rien executer
apres avoir refuse.

**Pourquoi elle ne juge que le zoom genere :** la documentation Divalto ne demande pas de
`preturn` apres `Zoom.Ok`, et le standard X.13 laisse le plus souvent la procedure finir : sur
1 157 affectations sans `preturn` proche, 1 080 sont suivies d'un `Else`, `Endif`, `EndP`,
`Elsif`, `Case`... La regle s'applique donc avec `--tokens` seulement.

### ZSQL03 — Melange de prefixes (ERREUR)

**Anti-pattern :** Un zoom Retail utilisant `GT_PreInsert_recordSql` au lieu de `RT_PreInsert_recordSql`.

**Risque :** Appel a la mauvaise implementation framework.

### ZSQL04 — Module ficsql absent (ERREUR)

**Anti-pattern :** le zoom appelle une fonction du framework sans declarer
`Module '{domaine}pmficsql.dhop'`. Fonctions reconnues : toute `XX_..._RecordSql`, et
`XX_Seek_RecordSql_Id`, `XX_ClearAllCondition`, `XX_InitForUpdateWhere`, `XX_DeactivateJoin`,
`XX_Insert_Table_Temporaire` -- les noms que le graphe X.13 donne a `gtpmficsql`, `ggpmficsql` et
`rtpmficsql`. Une routine definie dans le zoom lui-meme n'est pas le framework.

**Risque :** Erreur compilateur "Mot inconnu : GT_*" (ou RT_*, GG_*).

**Ce qui compte comme declaration** : `Module "x.dhop"`, `Module 'x.dhop'` ou `Module x.dhop`, casse
libre, dans le zoom **ou dans un fichier qu'il inclut** -- un `Include` insere le source, et ce que
le fichier inclus declare vaut pour le zoom. Le fichier inclus est cherche a cote du zoom, puis
dans les repertoires `--search-dir` (les sources du standard livre, pour `GTTCZ00.dhsp`) ;
introuvable, le controle ne conclut pas et le rend dans `non_verifie`. Un zoom qui n'appelle aucune
fonction du framework n'a rien a declarer. Une declaration en commentaire ne compte pas.

### ZSQL05 — Prefixe `-` de ZOOM.Scevaleur (WARNING, convention du generateur)

**Ce que la regle verifie :** qu'un zoom genere avec un libelle porte la branche du gabarit qui,
quand `ZOOM.Scevaleur` commence par `-`, positionne sur le libelle au lieu du code.

**Pourquoi elle ne juge que le zoom genere :** pour la documentation Divalto, `Zoom.SceValeur`
permet « de passer une valeur en parametre au zoom » (page « Zoom.SceValeur ») ; aucune page ne
decrit le prefixe `-`. Sur les 1 212 `*_sql.dhsp`
du standard X.13, 187 testent le prefixe `-`, 359 lisent `Scevaleur` sans le tester, 666 ne le
lisent pas : ce n'est pas une norme du standard. La regle s'applique donc avec `--tokens` et
`has_libelle` vrai, le seul cas ou le gabarit emet la branche (cle absente : faux, comme pour le
gabarit). Un `Mid(ZOOM.Scevaleur, 1, 8)` n'est pas un test du prefixe -- c'est une troncature.

### Surcharge (`OverWrite`)

Un fichier qui porte la directive `OverWrite <module>` -- guillemets doubles, simples ou aucun,
casse libre, hors commentaire -- est une surcharge : « la declarative OverWrite indique que le
module courant est un module de surcharge » (documentation Divalto, page « OverWrite »), et une
procedure qu'il ne redefinit pas reste celle du module qu'il surcharge (page « Surcharge des
fonctions/procedures »). `OverWrittenBy` seul ne fait pas une surcharge : c'est le module qui
peut etre surcharge qui le porte -- 1 205 des 1 212 `*_sql.dhsp` du standard X.13, qui ne contient
lui-meme aucune surcharge (aucune ligne `OverWrite`).

Sur une surcharge, le validateur ne juge que ce qu'elle porte :

- ZSQL01 (procedures obligatoires) et ZSQL06 (`OverWrittenBy`) ne s'appliquent pas ;
- ZSQL02, ZSQL05 et ZSQL08, conventions du gabarit qui genere un zoom complet, non plus, meme
  avec `--tokens` ;
- les autres regles jugent son code -- ZSQL04 lit les `Module` et `Include` de la surcharge
  elle-meme, pas ceux du module qu'elle surcharge.

Le rapport nomme ce module sous la cle `surcharge` (`null` pour un zoom complet).

### ZSQL08 — Zoom.Valretour dans ZoomValidation (WARNING, convention du generateur)

**Ce que la regle verifie :** que la ZoomValidation du zoom genere renvoie une valeur par
`Zoom.Valretour =` -- le gabarit y renvoie la cle.

**Pourquoi elle ne juge que le zoom genere :** pour la documentation Divalto (page
« ZoomValidation »), la procedure est facultative ; elle « permet de renvoyer une valeur a
l'appelant », placee dans `Zoom.ValRetour` (page « Zoom.ValRetour »), et une valeur peut aussi
revenir par `Pong`. Au standard X.13, sur 1 116 ZoomValidation,
903 initialisent `Zoom.Valretour`, 193 sont vides et 14 renvoient par `Pong`. La regle s'applique
donc avec `--tokens` seulement.

### ZSQL07 — majuser=true (ERREUR)

**Anti-pattern :** `{PREFIX_}PreUpdate_recordSql({NomVue})` sans `majuser = true`.

**Risque :** Les champs `UserMo` et `UserMoDh` ne sont pas mis a jour en base.

**Bonne pratique :** `{PREFIX_}PreUpdate_recordSql({NomVue},majuser = true)`

### ZSQL09 — Encodage (ERREUR)

Tous les fichiers `.dhsp` doivent etre en ISO-8859-1 + CRLF.
