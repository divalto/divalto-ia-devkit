# Anti-patterns Module Check — Regles MCHK01-MCHK13

## Contenu

- Regles verifiees par validate_mchk.py
- Detail des regles
- Signature des fonctions d'acces par cle (MCHK08, MCHK09)
- Code enregistrement (MCHK10)
- Numeros d'erreur et fichier de messages (MCHK11, MCHK12)
- Bloc pre/post (MCHK13)
- Fonctions obligatoires verifiees (MCHK06)

---


Anti-patterns Module Check : le digest livré avec ce skill.

---

## Regles verifiees par validate_mchk.py

| Regle | Severite | Description | Detection | Regle linter |
|-------|----------|-------------|-----------|--------------|
| MCHK01 | **error** | `Init_Module` absent ou sans `Get_CheckObject_Data` | Recherche de `Function int Init_Module` + `Get_CheckObject_Data(` | `M01` |
| MCHK02 | **error** | Record `_INIT` non initialise dans `Init_Module` | Recherche de `Initialize_*_New(*_INIT)` | `M02` |
| MCHK03 | warning | `A5_Stack_OutputMode` / `A5_UnStack_OutputMode` absent dans PostFetch | Recherche dans le fichier si PostFetch existe | `M03` |
| MCHK04 | warning | `OverWrittenBy` absent ou incoherent avec les tokens | Directive `OverWrittenBy` sur une ligne de code (guillemets facultatifs) + comparaison avec token | -- |
| MCHK05 | **error** | Fichier pas en ISO-8859-1 + CRLF | Analyse binaire du fichier | -- |
| MCHK06 | **error** | Fonctions obligatoires manquantes (21 verifiees) | Chaque fonction lue a sa **declaration** (un nom cite en commentaire ou appele ne compte pas) ; les six procedures pre/post par entite (voir MCHK13) | -- |
| MCHK07 | warning | Nommage incoherent avec les tokens | Comparaison ChkData_ et RS_ avec tokens | -- |
| MCHK08 | warning | Parametre d'une fonction d'acces par cle type sur un champ du dictionnaire qui n'appartient pas a la cle primaire | Avec `--dhsd`, `--table` et `--index` : champs de l'index DESIGNE (`[INDEXL]` + `[INDEX]`), confrontes aux parametres `>dico Champ` de `Seek_*`, `SeekAndLoad_*`, `Load_*`, `Res_*`. Sans `--index` : non verifie, dit dans `non_verifie` | -- |
| MCHK09 | warning | Parametre de signature jamais utilise dans le corps d'une fonction d'acces par cle | Identifiants du corps (`beginf`..`endf`, `beginp`..`endp`) ; commentaires, chaines et champs de record (`rec.x`) exclus ; sous-zones (niveau 2) et macros `Define` comptees comme usages | -- |
| MCHK10 | warning | Code enregistrement pose par le Module Check different du `CE=` de la table | Avec `--dhsd` et `--table` : affectations `<record de la table>.<champ nomme par CE=> = <litteral ou Const>`. Valeur calculee, table sans `CE=` ou seulement surchargee (`[TABLEU]`) : non verifie | -- |
| MCHK11 | warning | Numero d'erreur appele (`<X>_GererErreurCheck(n, ...)`) absent du fichier de messages | Cles du `.dhfi` du fichier `<x>ferr`, deduit du prefixe (a cote du fichier, puis `--search-dir`), sinon `--messages` ; introuvable : non verifie | -- |
| MCHK12 | warning | Fichier de messages desynchronise : numero present dans les donnees (`.dhfd`), absent de l'index (`.dhfi`) | Lecture binaire des deux fichiers de chaque paire lue, que le numero soit appele ou non | -- |
| MCHK13 | warning | Bloc pre/post a 5/6 : `Initialize_<entite>_PreDelete` absente | Declarations des six procedures, par entite | -- |

> **La colonne « Regle linter ».** `validate_mchk.py` et `lint_diva.py` verifient
> parfois la meme chose et le disent avec deux codes : c'est le prix d'un prefixe par
> outil, et cette colonne fait le lien. Une cellule vide n'est pas un oubli -- elle
> dit que la verification n'existe que du cote producteur.

---

## Detail des regles

### MCHK01 — Init_Module (ERREUR CRITIQUE)

**Anti-pattern :** Module check sans `Init_Module` ou `Init_Module` sans appel a `{PREFIX_}Get_CheckObject_Data`.

**Risque :** Le module ne s'initialise pas. Les donnees ChkData sont vides, tous les controles echouent.

**Bonne pratique :**
```
Function int Init_Module
beginF
    Init_Module_DAV
    ChkData_{TABLE} = {PREFIX_}Get_CheckObject_Data(RS_{NomVue})
    ChkData_{TABLE}.ImportTableurFl = OUI
    Initialize_{entity}_New({table}_INIT)
    FReturn(0)
endF
1   InitModule 1,0 = Init_Module()
```

### MCHK02 — Record INIT (ERREUR)

**Anti-pattern :** `{table}_INIT` non initialise dans `Init_Module`.

**Risque :** Le record de reference est vide. Les comparaisons avant/apres dans PostFetch echouent. Les valeurs par defaut dans Duplication sont incorrectes.

**Bonne pratique :** Appeler `Initialize_{entity}_New({table}_INIT)` dans `Init_Module`.

### MCHK03 — Stack/UnStack OutputMode (WARNING)

**Anti-pattern :** `Initialize_*_PostFetch` sans `A5_Stack_OutputMode` / `A5_UnStack_OutputMode`.

**Risque :** Les messages d'erreur s'affichent a l'ecran alors que l'appel devrait etre silencieux. PostFetch est appele dans des contextes de chargement ou les erreurs de validation ne doivent pas etre visibles.

**Bonne pratique :**
```
Function int Initialize_{table}_PostFetch(&{table})
beginf
    A5_Stack_OutputMode
    A5_Set_OutputMode(C_SORTIE_AUCUNE)
    ; ... validations ...
    A5_UnStack_OutputMode
    freturn(0)
endf
```

### MCHK04 — OverWrittenBy (WARNING)

**Anti-pattern :** `OverWrittenBy` absent du fichier mchk -- lu sur une ligne de **code** (une
directive en commentaire ne surcharge rien), avec ou sans guillemets autour du module.
Avertissement, et non erreur : un objet metier specifique peut s'en passer (decision).

**Risque :** Impossible de surcharger le module check cote client (personnalisation bloquee).

**Bonne pratique :**
```
OverWrittenBy "{moduleprefix_u}mchk{prefix_db}{entity}.dhop"
```

### MCHK05 — Encodage (ERREUR)

**Anti-pattern :** Fichier en UTF-8 ou avec des fins de ligne LF.

**Risque :** Corruption a la compilation. Tous les fichiers `.dhsp` doivent etre en ISO-8859-1 + CRLF.

---

## Signature des fonctions d'acces par cle (MCHK08, MCHK09)

**L'anti-pattern.** Un champ passe en parametre des fonctions d'acces par cle comme s'il
faisait partie de la cle, alors que l'index de la cle primaire ne le contient pas : la lecture
l'ignore, et s'il entre dans une cle de cache, **le cache est indexe sur un champ que la
lecture ignore**.

**Familles controlees** : les fonctions -- et les procedures -- dont le nom commence par
`Seek_`, `SeekAndLoad_`, `Load_` ou `Res_`. `Give_*`
passe par `Load_*` et `Find_*_PK` par `SeekAndLoad_*` : un parametre fantome y est vu en
amont de la chaine.

### MCHK09 — Parametre jamais utilise (WARNING)

**Anti-pattern :** un parametre declare dans la signature et **jamais employe** dans le
corps (`beginf`..`endf` d'une fonction, `beginp`..`endp` d'une procedure).

**Ce qui n'est pas un usage** : une mention en **commentaire** (`; ...`), dans une
**chaine** (`'...'`), ou comme **champ d'un record** (`rec.x` designe le champ `x` du
record, pas le parametre `x`). Ce controle ne demande pas le dictionnaire.

**Ce qui en est un** :
- un emploi par une **sous-zone** : une declaration de niveau 2 sous le parametre en occupe
  une partie (`1 FullPiNo ...` puis `2 PrefPiNo ...`, `2 PiNo ...` : employer `PiNo`, c'est
  lire `FullPiNo`) ;
- un emploi a travers une **macro `Define`** du fichier, developpee textuellement ;
- un emploi en casse differente : DIVA ignore la casse (`NomVue` et `NOMVUE` sont le meme
  identifiant).

**Lecture du source.** Une ligne dont le CODE finit par `\` se continue sur la suivante, en
tete comme dans le corps. Un `\` qui termine un **commentaire** (un chemin, le plus souvent)
ne continue rien : le comportement de XWin dans ce cas n'est pas mesure, et avaler la ligne
suivante la ferait disparaitre de l'analyse. Une fonction s'arrete a la ligne d'en-tete
suivante, avec ou sans parentheses.

**Mesure sur les 1 264 Module Check du standard X.13** (lecture seule, 2026-09-29) :
**79 occurrences dans 48 fichiers**. Avant la prise en compte des sous-zones et des
procedures, 103 occurrences dans 57 fichiers : 29 etaient des emplois par sous-zones, et
5 occurrences nouvelles viennent des procedures, analysees depuis. Echantillon relu : des
parametres reellement inutilises -- `err` ou `f` de fonctions `Res_*`, record de
`Load_<T>_Record`, fonctions laissees vides, parametre de cle jamais affecte dans une
reservation -- dont au moins un vrai defaut (une cle affectee deux fois, l'autre jamais).

**Risque :** les appelants passent une valeur que la fonction ignore ; la signature ment
sur ce qui est lu.

**Pourquoi un avertissement, et pas une erreur.** La mesure ci-dessus dit ce qu'une erreur couterait : une part des occurrences est de la **convention de signature** -- le record de `Load_<T>_Record`, `err` et `f` des fonctions `Res_*` --, pas un defaut, et une erreur ferait refuser un Module Check qui suit le standard. Un validateur qui refuse du code conforme apprend a etre ignore. Les vrais defauts (un parametre de cle que la fonction n'emploie jamais) sont dits, avec la fonction et le parametre. Le niveau tient dans **une seule constante**, `NIVEAU_MCHK09` de `validate_mchk.py`, et un cas du skill refuse qu'elle devienne une erreur.

### MCHK08 — Parametre hors cle primaire (WARNING)

**Anti-pattern :** un parametre type sur un champ du dictionnaire
(`1 <parametre> ><dictionnaire>.dhsd <Champ>`) alors que ce champ **n'appartient pas** a la cle primaire de
la table. Un seul constat par champ, qui nomme toutes les fonctions concernees.

**La cle primaire ne se devine pas : elle se designe.** `--dhsd <dictionnaire> --table
<Table> --index <NomIndex>`. L'index se designe par son nom dans `[INDEXL]`
(`Nom=<base>,<table>,<index>,0`), par le nom de son bloc `[INDEX]` ou par son `Alias=` ;
ses champs sont les lignes `Nom=` du `[CHAMPS]` de ce bloc (de meme base :
`CLE=<base>,...`).

**Pourquoi aucune convention.** Mesure sur les Module Check du standard X.13 : avec la regle
« l'index de lettre `A`, sinon l'index seul de la table », MCHK08 levait **502
avertissements dans 141 fichiers**, dont des champs de cle reels de fonctions d'acces (un
etablissement, une date d'effet, hors de l'index `A`) : la convention est fausse. Et le
generateur de blocs du plugin derive la lettre du NOM de l'index (`Index_Code` recoit `C`) :
la regle prenait un autre index pour la cle d'un Module Check genere par le skill.

**Sans `--index`** -- comme sans `--dhsd`, ou pour une table absente du dictionnaire --
MCHK08 n'est pas verifie, et la sortie le **dit** dans `non_verifie`, avec la liste des
index de la table : `valid: true` ne certifie alors que ce qui a ete confronte. Mesure : sur
les 1 187 Module Check du standard confrontes a leur dictionnaire sans `--index`, 0 MCHK08
et 1 187 `non_verifie` qui le disent. La cle designee est rendue dans `cle_primaire`
(`{table, index, champs}`).

**Limite** : un parametre de SORTIE (`&`) type sur un champ hors cle est signale lui aussi,
alors qu'il ne « voyage » pas comme une cle : a juger au cas par cas.

---

## Code enregistrement (MCHK10)

Quand plusieurs tables partagent un fichier physique, la ligne `CE=<champ>,<valeur>` de chaque
table du dictionnaire dit quel code les distingue. Ce code est **stocke tel que le programme l'a
pose** : un Module Check qui pose le code d'une autre table range l'enregistrement dans cette
autre table.

MCHK10 compare chaque affectation du champ que nomme `CE=`, sur un record de la table, a la
valeur du dictionnaire. Le record se lit sous ses formes (`Public`, `Shared`, `Extern`, dictionnaire
entre quotes simples ou doubles, sans instance : elle porte alors le nom de la table), et une
instance designe la table de sa declaration -- celle de la routine, sinon celle du module. La valeur : un litteral (`'5'`, `7`) ou une constante `Const` du module. `CeBin` est
un nombre : `7` et `007` sont la meme valeur. Un autre champ (`TabNo`, `CeNote`, `Ce2`...) n'est
jamais compare. Une valeur calculee n'est pas jugee, et la sortie le dit dans `non_verifie` ; de
meme sans `--dhsd` / `--table`, ou pour une table seulement surchargee (`[TABLEU]`, sans `CE=`) :
donner alors le dictionnaire standard a `--dhsd`.

**Pourquoi un avertissement.** Sur les 1 264 Module Check du standard X.13, 14 posent un code
different de celui de leur dictionnaire -- 13 fois le code d'une table voisine du meme fichier
(`ALOGRP2` pose `'4'`, le code d'`ALOGRP1`, quand son dictionnaire declare `CE=Ce1,5`). En
erreur, ces 14 objets metier livres seraient refuses. Le niveau tient dans `NIVEAU_MCHK10`.

Le gabarit du skill posait `Ce1 = '5'` quelle que soit la table : `generate_mchk.py` lit
maintenant le code dans le `CE=` du dictionnaire (`--dhsd`), ou le recoit par `--ce`, et refuse de
generer sans l'un ou l'autre.

---

## Numeros d'erreur et fichier de messages (MCHK11, MCHK12)

`<X>_GererErreurCheck(n, ...)` affiche le message `n` d'un fichier de messages. Ce fichier est une
paire ISAM : `<x>ferr.dhfd` porte les donnees (les libelles), `<x>ferr.dhfi` les cles. Un numero
absent des cles ne se resout pas a l'execution, meme present dans les donnees : c'est le symptome
d'un index non regenere apres un ajout, muet a la compilation.

- **MCHK11** : un numero appele (litteral) absent de l'index. Le message dit s'il est dans les
  donnees (index a regenerer) ou nulle part (message jamais cree). Un numero passe par une variable
  ou une expression n'est pas juge : `non_verifie` le compte (74 appels de ce type au standard).
- **MCHK12** : un numero present dans les donnees et absent de l'index, qu'il soit appele ou non.
- **Quel fichier.** Il se deduit du prefixe (`GT_GererErreurCheck` -> `gtferr.dhfi`), cherche a
  cote du fichier, puis dans les repertoires `--search-dir`. S'il n'existe pas, `--messages
  <fichier.dhfi>` le donne ; sinon le controle n'est pas fait et la sortie le dit dans
  `non_verifie`. `--messages` n'accepte que le `.dhfi` de la paire. Au standard X.13, `GG_`, `RT_`,
  `WM_`, `MO_` et `RCEBC_` passent par un autre code application et n'ont pas de fichier a leur nom.
- **Corriger** : creer le message, ou regenerer l'index (xtools) ; livrer toujours les deux
  fichiers de la paire.
- **Niveau** : avertissement, les deux.
- **Lecture binaire**, sans la DLL, d'apres la disposition relevee sur les 13 fichiers de messages
  du standard X.13 (elle n'est pas specifiee) : sur ces 13 fichiers, elle rend les memes numeros que
  la DLL. Au standard : 0 MCHK11, 0 MCHK12. Un message supprime par la DLL disparait des donnees ;
  supprime par une autre voie, le comportement n'est pas verifie.

Le gabarit du skill appelait le message 30002 pour « non trouve » : au standard, ce numero
n'existe que dans `gtferr`, ou il vaut « Famille de reglement $1 inexistante. ».
`generate_mchk.py` demande maintenant le numero (`--msg-non-trouve`).

---

## Bloc pre/post (MCHK13)

Les six procedures `Initialize_<entite>_<Pre|Post><Insert|Update|Delete>` se lisent a leur
**declaration**, casse ignoree : un nom cite en commentaire, ou la procedure d'une autre entite, ne
vaut pas declaration. Le bloc juge est celui de l'entite qui en declare le plus ; une autre entite
du meme fichier n'est pas jugee (au standard, 9 entites de ce type dans 6 fichiers, qui n'en
declarent chacune qu'une).

- **Seule `PreDelete` absente** : MCHK13, avertissement -- « 5/6 presentes, PreDelete absente ».
  Le standard X.13 livre 18 objets metier ainsi (pas de traitement avant suppression).
- **Une autre absente, ou plusieurs** : MCHK06, erreur, avec le compte (« 5/6 presentes pour
  <entite>, absente(s) : ... »). Au standard, cette lecture trouve deux absences que la recherche
  d'une simple citation ne voyait pas : une procedure apres suppression laissee en commentaire,
  une procedure de mise a jour declaree sous le nom d'une autre entite (leur effet a l'execution
  n'est pas verifie).

---

## Fonctions obligatoires verifiees (MCHK06)

21 signatures de fonctions sont verifiees comme obligatoires, chacune a sa **declaration**
(`[Public] Function <type> <nom>` ou `[Public] Procedure <nom>`, commentaires et chaines
retires) : un modele abime par un renommage global peut perdre une declaration et garder le
nom dans ses commentaires -- cite, il passait pour declare. `Get_{TABLE}_Lib` n'en est pas : une
entite sans libelle n'en a pas (587 des 1 264 objets metier du standard la declarent). Ce sont les
fonctions d'un objet metier d'entite complet : au standard, MCHK06 signale encore 78 fichiers, dont
17 modules communs (`<domaine>tmchk000.dhsp`) et 38 objets metier plus legers auxquels manquent les
dix memes fonctions.

1. `Get_{TABLE}_ChkData` — proprietes objet metier
2. `Get_{TABLE}_FieldProperties` — proprietes par champ
3. `Get_{TABLE}_FieldNames_Min` — champs minimum du SELECT
4. `Get_{TABLE}_FieldNames_All` — tous les champs
5. `Get_{TABLE}_Record` — record entier
6. `Get_{TABLE}_Key` — cle primaire concatenee
7. `Get_{entity}_Reservation` — chaine de reservation
8. `Check_{TABLE}_Key` — controle cles
9. `Check_{TABLE}_FieldCod` — controle champ par code
10. `Initialize_{entity}_New` — creation
11. `Initialize_{entity}_PostFetch` — post-lecture
12. `Initialize_{entity}_Duplication` — duplication
13. `Initialize_{entity}_PreInsert` — avant insertion
14. `Initialize_{entity}_PostInsert` — apres insertion
15. `Initialize_{entity}_PreUpdate` — avant mise a jour
16. `Initialize_{entity}_PostUpdate` — apres mise a jour
17. `Initialize_{entity}_PreDelete` — avant suppression
18. `Initialize_{entity}_PostDelete` — apres suppression (13 a 18 : lues a leur declaration, par entite -- voir MCHK13)
19. `Authorize_{entity}_Insert` — autorisation creation
20. `Authorize_{entity}_Update` — autorisation modification
21. `Authorize_{entity}_Delete` — autorisation suppression
