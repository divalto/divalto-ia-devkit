# Anti-patterns Dictionnaire -- Regles DICT01-DICT17

## Contenu

- Regles verifiees par validate_dhsd.py
- Detail des regles
- Regles de surcharge (DICT14, DICT15, DICT16) -- verifiees avec `--dhsd-standard`
- Validation croisee
- Garde-fous integres dans generate_dhsd_block.py (DICT12, DICT13)
- DICT17 -- Index et lignes [INDEXL]

---


Anti-patterns dictionnaire `.dhsd` : le digest livré avec ce skill.

---

## Regles verifiees par validate_dhsd.py

| Regle | Severite | Description | Detection | Regle linter |
|-------|----------|-------------|-----------|--------------|
| DICT01 | **error** | Champs qui se chevauchent dans la table | Position suivante != Position courante + Taille courante | -- |
| DICT02 | **error** | Trous entre les champs (positions decalees) | Position suivante != Position courante + Taille courante | -- |
| DICT04 | **error** | Champ utilise dans [CHAMPS] sans declaration [CHAMP] | Cross-reference [CHAMPS] vs [CHAMP] du fichier, et de la base pour une surcharge (cf. detail) | `D04` |
| DICT05 | **error** | Encodage du fichier .dhsd modifie (pas ISO-8859-1) | Analyse binaire | `D05` |
| DICT06 | **error** | Fins de ligne LF au lieu de CRLF | Analyse binaire | `D06` |
| DICT07 | **error** | Section [/CHAMPS] manquante pour fermer la table | Analyse structurelle | `D07` |
| DICT08 | **error** | Section [/TABLES] manquante pour fermer la base | Analyse structurelle | `D08` |
| DICT09 | **error** | Section [/INDEX] manquante pour fermer un index | Analyse structurelle | `D09` |
| DICT10 | *non implementee* | Valeur CE dans CLE de l'index incoherente avec la table | -- (regle **annoncee, jamais codee** : le validateur ne la remonte pas) | `D10` |
| DICT11 | *non implementee* | Base nommee sans le prefixe du dictionnaire | -- (le code s'arrete sur un `pass` : rien n'est remonte) | `D11` |
| DICT12 | **error** | Discriminant autre que `Ce1`, ou `ce_value` qui n'est pas 1 caractere A-Z / 0-9 : le generateur n'ecrit que `CE=Ce1,<1 caractere>` | Garde-fou pre-generation | -- |
| DICT13 | **error** | Lettre cle d'index qui n'est pas une lettre (A-Z, a-z) | Garde-fou pre-generation | -- |
| DICT14 | warning (error si `--dhsd-standard`) | Metadonnees `[BASEU]`/`[TABLEU]` divergentes du standard | Cross-reference avec le `.dhsd` standard | -- |
| DICT15 | **error** | `[CHAMPR] nom=U<X>` sans container `U<X>` dans la table standard correspondante | Cross-reference avec le `.dhsd` standard | -- |
| DICT16 | **error** ; warning sur un dictionnaire propre | Redeclaration d'un `[CHAMP]` global du standard avec Nature/Gel/Flags differents (option C interdite) ; sur le dictionnaire propre de l'integrateur, homonyme plus court qu'un champ standard | Cross-reference avec le `.dhsd` standard | -- |
| DICT17 | **error** (`--path --table`) | Index d'un fichier de la table sans ligne `[INDEXL]`, ou ligne `[INDEXL]` de la table sans `[INDEX]` | Cross-reference `[INDEX]` vs `[INDEXL]` | -- |

> **La colonne « Regle linter ».** Un producteur et `lint_diva.py` verifient parfois
> la meme chose et le disent avec deux codes : c'est le prix d'un prefixe par outil,
> et cette colonne fait le lien. Ici elle est remplie **huit fois sur seize** -- les
> `D04`-`D11` du linter enoncent les memes regles, dans le meme ordre. Le numero 3 manque
> des deux cotes : la zone `U<Table>` n'est plus controlee (voir plus bas). Les
> chevauchements et les trous (DICT01, DICT02) ne sont verifies que par `validate_dhsd.py` :
> le linter n'a pas de regle equivalente, ses anciennes `D01`/`D02` ne lisaient pas la forme
> des dictionnaires Divalto et ne se declenchaient jamais.
>
> **Une cellule vide ne veut pas dire que ce numero n'existe pas ailleurs.**
> Le linter a bien un `D12`, un `D13` et un `D14` -- mais ils designent chez lui des
> regles sans rapport avec les notres : PascalCase des champs, des bases et des
> index. Ne pas les lire comme des equivalents : c'est precisement pour cela que
> chaque outil a desormais son prefixe.
>
> **Et pour `DICT10` / `DICT11`, la cellule repare une promesse.** Ces deux regles sont
> annoncees ici sans etre codees dans ce skill. Le linter, lui, les implemente : la
> verification existe, elle est simplement ailleurs. Lancer `lint_diva.py` sur le
> `.dhsd` les couvre.

---

## Detail des regles

### DICT01 / DICT02 -- Positions des champs (ERREUR CRITIQUE)

**Anti-pattern :** Les positions des champs ne sont pas contigues.

**Risque :** Le compilateur signale "il y a un trou devant le champ X" ou les donnees sont corrompues en base.

**Regle :** `Position(N+1) = Position(N) + Taille(Nature(N))`

```ini
# INCORRECT : trou entre Dos et Ref
Nom=Ce1,1,2,N,0,0,N,3      # pos=1, Nature=1 -> suivant=2
Nom=Dos,2,2,N,0,0,N,3       # pos=2, Nature=8 -> suivant=10
Nom=Ref,15,2,N,0,0,N,3      # ERREUR : devrait etre 10, pas 15

# CORRECT
Nom=Ce1,1,2,N,0,0,N,3       # pos=1, Nature=1 -> suivant=2
Nom=Dos,2,2,N,0,0,N,3       # pos=2, Nature=8 -> suivant=10
Nom=Ref,10,2,N,0,0,N,3      # OK : 10 = 2 + 8
```

**Fenetres et unions.** Le validateur lit aussi les deux constructions du `[CHAMPS]` qui ne
sont pas des lignes de champ (format dans [dhsd-5-zones.md](dhsd-5-zones.md)) : une fenetre
`TableInsere=<table>,<position>,<longueur>,...` et une union `[UNION]` (`TailleUnion=<position>,<longueur>,...`)
occupent chacune `longueur` octets, et l'element suivant doit commencer a `position + longueur`.
Les membres d'une union, superposes et a positions relatives, ne sont pas compares entre eux ;
ils restent soumis a DICT04. Une union sans `TailleUnion=` ou sans `[/UNION]`, ou une fenetre
illisible, est rendue dans `non_verifie`. Mesure sur les 27 dictionnaires du standard X.13 :
635 fenetres et 10 unions ; avant cette lecture, 35 tables valides sortaient invalides -- 30
tables a fenetre en trou (le « trou » etait la fenetre), les 5 tables a union en chevauchement
et en trou -- et le controle ne lisait pas la position d'un champ qui suit une fenetre en tete
de table. Apres : 0 erreur sur les 3 411 tables, rapports inchanges sur les 2 772 tables sans
fenetre ni union.

**Le discriminant.** Le champ que nomme la ligne `CE=` de la table vaut **1 octet** s'il n'est
pas declare dans le fichier -- le cas normal d'une table de surcharge : au standard X.13, le
discriminant fait 1 octet dans 1 184 tables sur 1 184, alors qu'un homonyme `Ce` est declare sur
10 octets dans quatre dictionnaires sans jamais servir de discriminant.

### Zone `U<Table>` -- plus controlee

Une table dont l'**integrateur est proprietaire** sans zone `U` est **valide** : le validateur
ne la controle plus, ni sur les blocs generes ni sur un fichier. Mesures : **0 des 103 tables**
d'un dictionnaire specifique reel en ont une, **67 %** des tables specifiques et **45 %** des
tables standard en sont depourvues. `--migration` et `--no-u-field`, qui assouplissaient ce
controle, sont acceptees sans effet.

**Bonne pratique :** quand la table est destinee a etre etendue par un tiers, ajouter
`U{NomTable}` en dernier champ avec une Nature de reserve suffisante (typiquement 40 a
1500 octets). Sur une table standard que l'on surcharge, ce container est au contraire
le **seul** ancrage legitime -- voir
[dhsd-surcharge-pattern.md](dhsd-surcharge-pattern.md), section « `Filler` vs container `U` »,
et `DICT15`.

### DICT04 -- Champ non declare (ERREUR)

**Anti-pattern :** Un champ est reference dans `[CHAMPS]` d'une table sans avoir de `[CHAMP]` correspondant.

**Exceptions :** `Filler` est un mot-cle special qui ne necessite pas de declaration ; les champs
du socle (`Ce`..., `Dos`, `UserCr`, `UserMo`, `UserCrDh`, `UserMoDh`, le groupe `UserTrace`...) non
plus, ni `Zonei`, qui n'existe pas au standard X.13 : le groupe d'audit s'y appelle `UserInfoCommun`
et se declare en `[CHAMP]` dans chaque dictionnaire qui l'emploie (150 tables, 3 dictionnaires).

**Table d'une surcharge.** Elle peut employer un champ declare seulement dans le dictionnaire de
base. Un dictionnaire de surcharge se reconnait a son en-tete : le `Nom=` de `[Dictionnaire]` est
celui du standard, pas celui du fichier (au standard X.13, il porte toujours le nom du fichier
lui-meme, 27 dictionnaires sur 27). Avec `--dhsd-standard`, les declarations de la base sont
lues ; sans lui, le champ est rendu dans `non_verifie` au lieu d'une erreur.

### DICT05 / DICT06 -- Encodage et fins de ligne (ERREUR)

**Anti-pattern :** Le fichier .dhsd a ete converti en UTF-8 ou les fins de ligne ont ete changees en LF.

**Bonne pratique :** Toujours utiliser le skill `writing-diva-files` pour ecrire dans un .dhsd.

#### Le piege ne vient pas que de l'encodage : une edition STRUCTURELLE suffit

Apres une insertion **reussie** par `insert_dhsd_blocks.py` (CRLF preserve), une petite
edition Python **supplementaire** -- ajouter une ligne dans le `[TABLES]` d'une base
existante -- peut convertir **tout le fichier** en LF.

La cause n'a rien a voir avec l'encodage de caracteres : **Python en mode texte convertit
les CRLF en LF a la lecture**, et la reecriture peut produire un fichier LF pur. Le script
"marche", le diff parait minuscule, et le fichier est corrompu. `DICT06` le detecte -- mais
apres coup.

**Regle** : toute edition d'un `.dhsd` passe par les scripts de ce skill ou par
[writing-diva-files](../../writing-diva-files/SKILL.md) -- **jamais** par un script maison,
meme d'une seule ligne, meme apres une operation reussie. Les pieges detailles (mode texte,
BOM PowerShell, CRLF final manquant -> **Erreur 135**) sont dans
`writing-diva-files/reference/safe-methods.md`.

> **Cette edition-la n'est plus necessaire.** Rattacher une table a une base existante est
> desormais outille : `insert_dhsd_blocks.py --attach-to-base <NomBase>` insere la ligne
> dans le `[TABLES]` au bon rang, en preservant l'encodage. Voir le SKILL.md, section
> « Base deja existante : rattacher, pas recreer ».

### DICT07 / DICT08 / DICT09 -- Sections non fermees (ERREUR)

**Anti-pattern :** Oublier les balises fermantes `[/CHAMPS]`, `[/TABLES]`, `[/INDEX]`.

**Risque :** Structure INI malformee, erreur de parsing a la compilation.

### DICT10 -- Valeur CE incoherente (**non implementee**)

> **Attention : ce controle n'existe pas dans `validate_dhsd.py`.** La regle etait
> declaree et documentee sans avoir jamais ete codee -- la lire ne doit pas faire croire
> qu'un garde-fou automatique existe. La coherence CLE/CE reste a verifier **a la main**.
> Le controle a ecrire est decrit ci-dessous.

**Anti-pattern :** La valeur CE dans la ligne CLE de l'index ne correspond pas a la valeur CE declaree dans la table.

**Exemple :**
```ini
# Dans [TABLE]
CE=Ce1,A

# Dans [INDEX] -> CLE
CLE=GtfBase,A,Ce1,2,A,n,1,n    # OK : ValeurCE=A correspond
CLE=GtfBase,A,Ce1,2,B,n,1,n    # ERREUR : ValeurCE=B != A
```

### DICT11 -- Prefixe base (**non implementee**)

> **Attention : ce controle ne remonte rien.** `validate_dhsd.py` contient bien une
> boucle pour DICT11, mais elle se termine sur un `pass` commente
> « Verification complexe, on laisse en warning simple » -- aucun constat n'est emis.
> La convention ci-dessous reste donc **a verifier a la main**.

**Anti-pattern :** Le nom de la base ne suit pas la convention de prefixe du dictionnaire.

**Convention :**
| Dictionnaire | Prefixe base |
|-------------|-------------|
| gtfdd.dhsd | Gtf |
| ccfdd.dhsd | Ccf |
| rtlfdd.dhsd | Rtl |
| ggfdd.dhsd | Ggf |
| wmsfdd.dhsd | Wms |

---

### DICT12 -- ce_value Ce1 (ERREUR pre-generation)

**Anti-pattern :** passer `ce_value` multi-caracteres (ex `"200"`) alors que
le discriminator par defaut `Ce1` est `Nature=1` (un seul caractere).

**Symptome compilation :** `La lettre cle doit etre un seul caractere`.

**Regle :** le generateur n'ecrit que `CE=Ce1,<1 caractere>` : `ce_value` doit matcher
`^[A-Z0-9]$`, et tout autre discriminant demande (`discriminator` du JSON, par exemple
`CeBin`) est refuse -- il n'etait pas ecrit, et le bloc sortait en `CE=Ce1,200`.
`discriminator` absent ou `null` vaut `Ce1`. Un autre discriminant se declare dans
l'editeur de dictionnaire.

Le garde-fou est dans `generate_dhsd_block.py` (fonction `validate_ce_value`)
et coupe immediatement avec exit 1.

### DICT13 -- Lettre cle d'index (ERREUR pre-generation)

**Anti-pattern :** un index nomme `Index_Pay` (suffixe multi-char) donnait
une lettre cle `Pay` (ou pire `0` apres derivation buggee) dans `CLE=`,
incompatible avec la Nature du discriminator (1 char).

**Regle :** la lettre cle doit matcher `^[A-Za-z]$` -- « de A-Z et de a-z », et la lettre `A`
differe de `a` (documentation de l'editeur de dictionnaire, page Index). Au standard X.13 :
2 553 majuscules, 253 minuscules, aucun chiffre. La derivation suit :
1. Si `Index_<X>` avec `X` une lettre : reutiliser `X`, dans sa casse
2. Sinon, prendre la 1re lettre du suffixe (`Index_Pay` -> `P`)
3. Si conflit avec un autre index : allouer la 1re lettre libre A-Z, puis a-z

Le garde-fou est dans `generate_dhsd_block.py` (fonction
`derive_index_letter`).

---

## DICT17 -- Index et lignes [INDEXL]

**Anti-pattern :** un bloc `[INDEX]` ajoute sans sa ligne `Nom=<fichier>,<table>,<index>,0`
dans `[INDEXL]` -- l'index est ignore, sans erreur de compilation ; ou une ligne `[INDEXL]`
qui cite un index qui n'existe pas.

**Detection :** avec `--path --table`, pour les fichiers (`[BASE]`) de la table : chaque
`[INDEX]` doit etre cite par une ligne `[INDEXL]` (par son `Nom=`, casse ignoree -- jamais par son
`Alias=` : au standard, 139 index ont un alias different de leur nom, et la ligne cite le nom), et chaque ligne `[INDEXL]` de la table doit designer un `[INDEX]`. Au standard X.13 :
2 989 index, 2 996 lignes, **0 constat** sur les 3 411 tables. Une erreur aussi dans un dictionnaire
de surcharge : la table visee y est declaree en `[TABLE]`, ses index et ses lignes aussi.

**Correction :** `add_index.py` ecrit le bloc et la ligne ensemble.

---

## Regles de surcharge (DICT14, DICT15, DICT16)

Ces regles s'appliquent aux fichiers `.dhsd` de surcharge (`<dict>u.dhsd`) -- et DICT16 aussi au dictionnaire propre de l'integrateur (voir sa fiche). Elles necessitent un acces au `.dhsd` standard correspondant pour la verification croisee :

```bash
py validate_dhsd.py --path <surcharge>u.dhsd --dhsd-standard <standard>.dhsd
```

Sans `--dhsd-standard`, ces regles passent en mode warning (impossibilite de verifier) ou sont skippees selon le cas.

### DICT14 -- Metadonnees [BASEU]/[TABLEU] divergentes du standard

**Anti-pattern :** un bloc `[BASEU]` ou `[TABLEU]` dans la surcharge a un `Nom=`, `Version=` ou `DateM=` different du `[BASE]`/`[TABLE]` standard correspondant.

**Risque :** corruption silencieuse du merge surcharge/standard. xwin7 peut interpreter la base comme obsolete (-> merge abandonne) ou en avance (-> incoherences runtime) selon les valeurs. Comportement non garanti et non deterministe.

**Regle :** **toujours recopier** `Version=`, `Nom=` et `DateM=` du bloc standard correspondant. Seuls `DateMIndex=` (BASEU) et le 2e `DateM=` (TABLEU, FILETIME courant) sont propres a la surcharge.

```ini
; MAUVAIS -- libelle invente et DateM arbitraire
[BASEU]
Nom=GtfPcf,Tiers principaux,1                    <-- "Tiers principaux" invente
DateM=0000000000000001                           <-- timestamp arbitraire

; BON -- repris a l'identique du [BASE] standard
[BASEU]
Nom=GtfPcf,Tiers,1                               <-- libelle reel "Tiers"
DateM=FEADA18CBB8CD901                           <-- DateM reel
```

Severite : warning si `--dhsd-standard` absent (cross-ref impossible), error sinon.

### DICT15 -- Table sans U-container

**Anti-pattern :** ajout dans `[CHAMPR] nom=U<X>` d'une surcharge alors que la table `<X>` standard **n'a pas** de container `U<X>` dans son `[CHAMPS]`.

**Risque :** la table n'a pas ete concue pour etre surchargeable. La surcharge peut compiler "sans erreur" mais :
- Au prochain upgrade du standard, l'offset choisi peut entrer en conflit avec un nouveau champ standard -> corruption silencieuse
- Pattern non documente, non supporte par xwin7

**Regle :** verifier que la table cible declare bien `Nom=U<NomTable>,<offset>,...` dans son `[CHAMPS]` du `.dhsd` standard. Sinon refuser la surcharge et proposer les options legitimes :

- Demander a Divalto d'ajouter un U-container dans une prochaine release
- Rediriger vers une autre table surchargeable
- Abandonner la demande

Severite : error -- regle dure.

### DICT16 -- Redeclaration de [CHAMP] standard avec attributs differents (option C)

**Anti-pattern :** un bloc `[CHAMP]` dans la surcharge redeclare un champ qui existe deja dans le `.dhsd` standard, avec `Nature=`, `Gel=` ou `Flags=` differents.

**Risque :** dans le meilleur cas, xwin7 rejette la redeclaration (compile echoue). Dans le pire cas, il accepte et **applique le changement globalement** -- toutes les tables qui utilisent ce champ heritent de la nouvelle Nature, casse silencieusement la chaine d'utilisateurs du champ.

**Regle :** quand un champ existe deja cote standard, 3 options se presentent et **seules A et B sont valides** :

| Option | Action | Valide ? |
|--------|--------|----------|
| A | Reutiliser le champ tel quel (Nature standard inchangee) | OK |
| B | Creer un nouveau champ prefixe (`<prefixe><X>`, ex. `spe<X>`) avec Nature librement choisie | OK |
| C | Redeclarer le `[CHAMP]` standard avec Nature/Gel/Flags differents | **INTERDIT** |

Exemple : standard declare `Nom=Ref,Reference,1 Nature=25`. Pour ajouter un Ref Nature=8 sur une table, refuser l'option C, proposer A (reutiliser Nature=25) ou B (creer `speRef` Nature=8).

> **Option B et recopie.** La Nature d'un champ neuf est libre. Mais si ce champ recoit la
> valeur d'un champ standard plus long, la recopie change la valeur sans message : tronquee
> en alphanumerique, **0** au-dela de la partie entiere en numerique. Ce n'est pas le
> dictionnaire qui le voit, c'est l'affectation : la regle S13 de `linting-diva-code`.

Severite : error.

**Sur le dictionnaire propre de l'integrateur** (pas une surcharge : son `[Dictionnaire]`
porte son propre nom), DICT16 signale aussi un champ **homonyme plus court** qu'un champ
standard, en **avertissement** : le standard ne change pas, mais une recopie du champ standard
dans l'homonyme perd la valeur -- un compteur de 14 chiffres recopie dans un homonyme de 4
recoit 0 au-dela de 9 999. Si le champ porte la meme donnee, reprendre la Nature du champ
standard ; sinon, lui donner un autre nom.

Seule la **Nature** y compte : Gel et Flags ne changent aucune valeur. En numerique, « plus
court » se lit sur la partie entiere, ou la virgule occupe une position : un `10,2` a sept
chiffres entiers, moins qu'un `8,0`. Mesure : 26 dictionnaires du standard, confrontes a
`gtfdd.dhsd` comme s'ils etaient des dictionnaires propres, ont **138** homonymes plus courts ;
comparer aussi Gel et Flags en donnait 3 873.

Est une **surcharge** le fichier dont l'en-tete `[Dictionnaire]` porte le nom du dictionnaire
standard qu'on lui oppose (quel que soit le nom du fichier), ou qui porte un bloc `[BASEU]` ou
`[TABLEU]` ; un `[CHAMPR]` ne suffit pas, les 27 dictionnaires du standard en ont un.
Ne se comparent pas : un homonyme plus long (il recoit le champ standard sans perte), une
Nature a decimales variables (`N,D<m>`), ni un alphanumerique face a un numerique.

```bash
py validate_dhsd.py --path <propre>.dhsd --dhsd-standard <standard>.dhsd
```

> Voir [dhsd-surcharge-pattern.md](dhsd-surcharge-pattern.md) section "Options A/B/C" pour le contexte complet.

---

## Validation croisee

Le script `validate_dhsd.py` effectue des verifications croisees entre les zones :
- [CHAMPS] de [TABLE] vs [CHAMP] existants (DICT04)
- CLE de [INDEX] vs CE= de [TABLE] -- **annonce, non implemente** (DICT10)
- [TABLES] de [BASE] vs [TABLE] existantes -- **annonce, non implemente**
- [INDEXL] vs [INDEX], pour les fichiers de la table (DICT17)

Avec `--dhsd-standard <path>`, des verifications supplementaires sont effectuees pour les regles de surcharge (sur un fichier `<dict>u.dhsd`) :
- [BASEU]/[TABLEU] vs [BASE]/[TABLE] standards (DICT14)
- [CHAMPR] nom=U<X> vs container U<X> dans la table standard (DICT15)
- [CHAMP] surcharge vs [CHAMP] standard de meme nom (DICT16)
