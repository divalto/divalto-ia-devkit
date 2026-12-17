# Surcharge masque `.dhsf` -- pattern complet

## Contenu

- Quand surcharger un masque
- Convention de nommage du masque user
- Mecanique reelle -- le `.dhsf` user est une **COPIE COMPLETE** du standard
- 3 proprietes a AJOUTER dans `[masque]`
- 2 proprietes a MODIFIER dans `[masque]`
- Sections `[diva]` / `[diva_base]` -- asymetrie surcharge code vs composants
- Regles de compilation `[diva]` / `[diva_base]` -- pieges terrain (`[enregistrements]`, includes par section, `.dhop`, `diva_apres` (la procedure est dans le code du masque), `[onglet]`, erreur 210)
- Modifier un composant standard -- edition en place (pas de "vrai override")
- Masquer un composant standard -- `XmeSetAttribut` (bonne pratique)
- Fichier compagnon `_base.dhsf`
- Sous-projet `.dhps` de surcharge
- Workflow complet
- Points non etablis
- Anti-patterns
- Contournements invalides

---

## Quand surcharger un masque

Surcharger un masque permet d'**ajouter ou modifier des champs** (composants, callbacks, validations) sur un masque du standard livre, **sans modifier le fichier standard**. Le masque de surcharge se declare par 3 proprietes de sa section `[masque]` (`surcharge`, `date_modif_base`, `niveau_surcharge`) : leurs noms figurent, parmi ceux des autres proprietes de `[masque]` (`dernier_id`, `dernier_id_page`, `module_surcharge`...), dans le compilateur de masques et dans l'editeur (chaines relevees dans `xFormCompiler7.exe` et `Xwin7.exe`), et aucun des 2 438 masques du standard X.13 n'en porte une. `date_modif_base` recopie l'horodatage d'en-tete du standard d'origine.

Cas typiques :

- Ajouter un champ custom (issu d'une surcharge dictionnaire) dans un zoom existant
- Modifier le comportement d'un masque (validation supplementaire, callback specifique)
- Ajouter une page custom dans un masque multi-pages

---

## Convention de nommage du masque user

```
Standard  : <base>_sql.dhsf       (ex: gtez097_sql.dhsf)
Surcharge : <base>_sqlu.dhsf      (ex: gtez097_sqlu.dhsf)
```

Le suffixe `u` est **AJOUTE A LA FIN du nom de base, AVANT l'extension `.dhsf`**.

**Different du pattern `.dhsp`** : pour les sources DIVA, la convention est `gttz<X>_sql.dhsp` → `gtuz<X>_sql.dhsp` (le `t` devient `u` en position 3-4). Mais pour les masques, la regle universelle est "`e` en position 3 invariant" (cf. [dhsf-structure.md](dhsf-structure.md)), donc le suffixe `u` se place differemment, en fin de nom.

Exemples :

- `gtez000_sql.dhsf` (standard zoom Article) -> `gtez000_sqlu.dhsf` (surcharge)
- `cceq701.dhsf` (standard query Compta) -> `cceq701u.dhsf` (surcharge)
- `a5ee014.dhsf` (standard ecran Transverse) -> `a5ee014u.dhsf` (surcharge)

---

## Mecanique reelle -- le `.dhsf` user est une COPIE COMPLETE du standard

**Le `.dhsf` user n'est PAS un fichier differentiel** pour les sections INI graphiques (`[page]`, `[obj_texte]`, `[champ]`, `[groupbox]`, ...). C'est une **copie complete** du standard, editee directement en place. Tous les composants standards y sont presents avec leurs ids d'origine. Le runtime DIVA charge ce fichier seul, sans fusion avec le standard.

Consequences directes :

- **Ajouter** un composant custom -> nouveau bloc avec `id >= 1000001` (cf. `[masque].dernier_id`)
- **Modifier** un composant standard (position, taille, libelle, wstyle, page parente) -> **editer en place** le bloc existant. **L'id standard est preserve** (id=10 reste id=10).
- **Supprimer** un composant (standard ou custom) -> **retirer purement le bloc** du fichier user. Aucun marqueur, aucune historisation. `dernier_id` n'est pas decremente (compteur monotone d'allocation).
- **Masquer** un composant standard (pratique recommandee plutot que supprimer) -> poser `noms="<id_logique>"` dans `[presentation]` (`dhsf_modify.py --action set-noms`) puis `XmeSetAttribut(<id_logique>, AN_VISIBILITE, AV_CACHE)` dans `[diva]`. Voir [xmesetattribut-dynamique.md](xmesetattribut-dynamique.md).
- **Ajouter une page** -> `dhsf_modify.py --action add-page` : dans une surcharge, la premiere page propre vient apres **5 pages vides de reserve** (une page que le standard ajouterait ne prendra pas son numero) ; jamais de saut de numero. Voir [edition-masque-existant.md](edition-masque-existant.md) section 1.

> **Pourquoi cette mecanique** : asymetrie volontaire entre code DIVA (override formel via `[diva]`/`[diva_base]`, necessaire pour le compilateur) et UI (copie editable, suffisante car positions/libelles sont volontairement specifiques au projet). Voir section "Sections `[diva]` / `[diva_base]`" ci-dessous.

### Role du `_base.dhsf` confirme

Le fichier compagnon `<basename_complet>_base.dhsf` (voir section dediee plus bas pour la convention de nommage) n'est **pas** une "reference passive". C'est la **reference utilisee par l'AGL pour detecter l'evolution du standard et proposer un re-merge** :

1. A la 1ere edition de surcharge, l'AGL cree `_base.dhsf` = copie exacte du standard de l'epoque
2. A chaque ouverture ulterieure, l'AGL compare `_base.dhsf` avec le standard courant
3. Si different, le standard a evolue -> l'AGL propose un re-merge (re-application des modifications custom sur le nouveau standard)
4. Apres re-merge, `_base.dhsf` est mis a jour vers le nouveau standard

Ce mecanisme est **necessaire** car le `.dhsf` user est autonome au runtime. Sans `_base.dhsf`, on perdrait toute trace du standard d'origine et le re-merge serait impossible.

---

## 3 proprietes a AJOUTER dans `[masque]`

| Propriete | Exemple | Role |
|-----------|---------|------|
| `surcharge=oui` | (constant) | **Marqueur explicite** de la surcharge : aucun masque du standard X.13 ne le porte ; `Xwin7.exe` porte la chaine `surcharge=` suivie de `oui` parmi les messages de sa fusion de projets de surcharge (« Masque surchargé par : ») ; dans le skill, `dhsf_modify.py` et `check_compagnons_surcharge.py` reconnaissent la surcharge par elle |
| `date_modif_base="<TIMESTAMP>"` | `"20211115165338"` | **Coherence de version** : timestamp du standard d'origine. Permet de detecter une mise a jour du standard et signaler les divergences potentielles |
| `niveau_surcharge=1` | `1` | Niveau de la surcharge (nom releve parmi les proprietes de `[masque]` du compilateur et de l'editeur). `surcharge_mask.py` ecrit `1` et refuse le niveau 2, dont la structure n'est pas etablie |

`date_modif_base` se lit dans l'en-tete du masque standard correspondant :

```
;>xwin4obj   7.0   20211115165338    <-- recopier ce timestamp dans date_modif_base
[masque]
...
```

---

## 2 proprietes a MODIFIER dans `[masque]`

| Propriete | Standard | Surcharge | Pourquoi |
|-----------|----------|-----------|----------|
| `dernier_id` | typiquement 50-100 | **>= 1000000** | Demarrer les IDs custom dans une zone disjointe pour eviter les collisions avec les IDs du standard. Analogue a la plage `custom` (a partir de 100000) du skill `allocating-menu-enrno`. |
| `dernier_id_page` | typiquement 10-50 | **>= 100000** | Idem pour les IDs de page custom |

**Exemple final** de bloc `[masque]` apres surcharge :

```ini
[masque]
 surcharge=oui
 date_modif_base="20211115165338"
 niveau_surcharge=1
 libelle="Article"
 utilisateur="MCD"
 date_modification="25/10/2021"
 feuille_style="fstylewpf.dhfi"
 id_traitements=235
 dernier_id=1000000
 dernier_id_page=100000
...
```

Chaque propriete est indentee d'**une espace**, comme dans tous les masques du standard. Ecrites
en colonne 0, elles n'etaient plus lues par le parser du skill : la section paraissait vide,
`dernier_id` valait 0, et les ajouts suivants repartaient dans la plage du standard (#781).

---


### Allouer un id dans un masque de surcharge

La plage est **declaree par le fichier lui-meme** : `surcharge_mask.py` positionne
`dernier_id=1000000` (et `dernier_id_page=100000`) au moment de creer la surcharge. Tout
element ajoute ensuite doit prendre son id **au-dessus de ce plancher**, pas au-dessus du plus
grand id present -- lesquels restent ceux du masque standard.

> **Ce defaut a ete celui de l'outil, reproduit puis corrige** : `add-column` sur un masque de surcharge a attribue un id
> **standard** a une colonne ajoutee en surcharge, parce que l'allocation se basait sur le max
> des id **presents** et ignorait `dernier_id`. Convention cassee, collision possible avec un id
> du masque de base.

`dhsf_modify.py` applique desormais un **plancher d'allocation** :

```
id_alloue = max( plus grand id present , dernier_id declare ) + 1
            -- et jamais moins de 1000001 si le masque declare surcharge=oui
```

Sur un masque standard bien tenu, les deux valeurs coincident -- mesure sur un masque du
standard : `max_id_found=2623`, `dernier_id=2623`.

**Sur un masque qui declare `surcharge=oui`, le plancher ne descend pas sous la plage de la
surcharge** : 1000000 pour les id, 100000 pour les `ident_unique` de page. Un compteur plus bas
veut dire que la numerotation a ete perdue -- par l'ancien defaut (#781) ou a la main. L'element
ajoute est quand meme numerote dans la plage, et la sortie de l'action le signale
(`avertissements`) -- une seule fois : l'action suivante trouve un compteur revenu dans la
plage. Ceux ajoutes avant avec une valeur du standard restent a renumeroter a la main,
**au-dessus du compteur** (qui suit), pour ne pas reprendre une valeur deja allouee depuis ;
candidat : une valeur presente dans la surcharge, absente du compagnon `_base` et inferieure a
1000000.

`add-page` applique le meme plancher aux pages : `ident_unique` est alloue au-dessus du plus
grand present **et** de `dernier_id_page`, qui compte les `ident_unique` (sur le standard X.13, il
vaut le plus grand ou le depasse, jamais moins).

> **Le symptome est revenu une fois** (#781) : le plancher lisait `dernier_id` a 0, parce que
> la section `[masque]` ecrite en colonne 0 n'etait pas lue. Le plancher suppose une section
> lue ; les deux sont desormais gardes par des cas qui jouent `surcharge_mask.py` puis l'action.


## Sections `[diva]` / `[diva_base]` -- asymetrie surcharge code vs composants

Contrairement aux sections INI graphiques (copie complete editee en place), le code DIVA fonctionne par **vrai differentiel** :

| Section | Contenu dans une surcharge masque |
|---------|----------------------------------|
| `[diva_base]` | **Copie EXACTE du `[diva]` standard** (records `Public Record`, procedures `public procedure`, modules, includes, SetModuleInfo -- tout est preserve). C'est la ligne de base utilisee par xwin7 / AGL pour detecter une evolution du standard. |
| `[diva]` | **Surcharge propre** : redeclarations en lowercase derivees de `[enregistrements]` (cf. ci-dessous) + procedures de surcharge a ajouter. Prime sur `[diva_base]` au runtime. |

Le compilateur DIVA tolere `public procedure` dans `[diva_base]` (pas considere comme surcharge la-bas, donc pas d'erreur 210). Les vraies surcharges vont dans `[diva]`, ou les procedures doivent suivre les regles de [overwrite-pattern.md](../../coding-diva-advanced/reference/overwrite-pattern.md) (pas de modificateur de visibilite sur une procedure surchargee, pattern canonique `Standard.<proc>()` d'abord, etc.).

> **Nuance importante pour un masque, ajoutee le 2026-08-28.** « Pas de modificateur de
> visibilite » vaut pour une procedure qui **surcharge** une procedure du standard. Ce n'est
> pas la regle pour une procedure **neuve**, absente du module de base : la documentation
> Divalto demande alors `Private` -- *« dans les traitements de surcharge des masques, les
> fonctions doivent etre declarees Private si elles n'existent pas dans le code de base »*.
> C'est **l'inverse** d'une surcharge de dictionnaire, ou une fonction neuve doit etre
> `Public`.
>
> La raison : dans un module de surcharge, **toute fonction declaree ni `Public` ni
> `Private` est traitee comme une surcharge** -- donc une fonction neuve sans modificateur
> ne surcharge rien et devient non conforme. Le compilateur ne le signale toutefois que si
> l'option de profil « Verifier que les fonctions non private sont des surcharges » est
> active, d'ou du code qui passe malgre tout. Detail et piege de montee de version :
> [overwrite-pattern.md](../../coding-diva-advanced/reference/overwrite-pattern.md), section
> « Declaration des procedures surchargees ».

### Pattern `[diva]` user -- derivation depuis `[enregistrements]`

Empiriquement (datapoint canonique gtez113 / gtez047, 2026-05-06), le `[diva]` user genere par l'AGL **n'est PAS** une copie de `[diva]` standard. Il est derive de la section INI **`[enregistrements]`** :

```
[enregistrements] standard                  -> [diva] user
"<file.dhsd>",,<rec>,<alias>,...               Public Record "<file>" <rec> <alias>
"<file.dhoq>",,<rec>,<alias>,...               Public RecordSql "<file>" <rec> <alias>
```

Regles de derivation :

- Tout en lowercase (file, rec, alias)
- Distinction Record/RecordSql par extension (`.dhsd` -> Record, `.dhoq` -> RecordSql)
- Ordre preserve
- Colonnes `<size>` et `<flag>` de `[enregistrements]` ignorees

> **Pourquoi cette derivation** : `[enregistrements]` est la source de verite declarative pour les records du masque. Le code DIVA a besoin des memes records pour ses procedures. La derivation systematique garantit la coherence et permet a l'AGL de regenerer `[diva]` user de facon deterministe.

> **Cas observe** : sur zoom Competence (gtez113), le `[diva]` standard ne contient QU'1 ligne (`Public Record DDSYS.dhsd ROWINFO zoomselection`), mais `[enregistrements]` en contient 3 (2 RecordSql + 1 Record). L'AGL recopie les 3 dans `[diva]` user (lowercase) -- pas seulement la ligne du `[diva]` standard.

### Structure attendue du `[diva]` user

```ini
[diva]
Public Record "ddsys.dhsd" rowinfo zoomselection
Public RecordSql "gtrstab.dhoq" competence competence
Public RecordSql "gtrstab.dhoq" competence competence_sel

; <-- Apres les redeclarations, les procedures de surcharge propres
; (sans modificateur de visibilite -- cf. skill coding-diva-advanced)

[/diva]
[diva_base]
;; Copie EXACTE du [diva] standard, sans modification
SetModuleInfo('$Id: gtez113_sql.dhsf ...$')
Include "GTTCFICSQL.dhsp"
Module "GTTMCHKCOMPETENCE.dhop"

Public Record DDSYS.dhsd ROWINFO ZoomSelection

Public Procedure Champ_Code_<N>_Ap
BeginP
    ...
EndP

[/diva]
```

> **Terminateur** : **chaque section porte son propre `[/diva]`** -- un premier ferme
> `[diva]` juste avant l'ouverture de `[diva_base]`, un second ferme `[diva_base]` en fin
> de fichier. Mesure : les trois templates livres portent 2 terminateurs, et
> `surcharge_mask.py` en produit 2. La reserve qui figurait ici (« un unique `[/diva]` »)
> etait fausse et contredisait quatre autres passages de cette meme page.

### Application automatique par `surcharge_mask.py`

Le script `scripts/surcharge_mask.py` applique automatiquement la migration `[diva]` -> `[diva_base]` + la derivation `[diva]` user depuis `[enregistrements]` (extensions `.dhsd` -> `Public Record`, `.dhoq`/`.dhsq` -> `Public RecordSql`, lowercase). Le JSON de sortie inclut un objet `diva_migration` avec `migrated`, `derived_records_count`, `derived_records`, et le tableau `rappels` documente l'etat de la migration ou alerte si elle n'a pas pu etre faite. Verifier ce JSON apres invocation du script avant de compiler -- une migration absente est detectable a ce stade sans recompilation echouee.

> **Doublon `[diva_base]` -- corrige par l'outil** : le `.dhsf` standard contient deja un bloc `[diva_base]` **vide** (placeholder `[diva_base]` suivi immediatement de `[/diva]`). Cette forme est **universelle** dans le standard livre. Lors de la migration `[diva]` -> `[diva_base]`, recopier le code sans retirer ce placeholder produirait **deux** `[diva_base]` -> erreur de link "Procedure non definie". `surcharge_mask.py` supprime donc d'abord le `[diva_base]` vide pre-existant (cle `removed_empty_diva_base` du JSON). Si tu construis une surcharge **a la main**, applique la meme regle : un seul `[diva_base]`, qui contient la copie exacte du code standard.

---

## Regles de compilation `[diva]` / `[diva_base]` -- pieges terrain

Ces regles concernent la phase de **compilation/link** d'une surcharge `_sqlu.dhsf`, distincte des regles de placement graphique.

### Toujours ecrire dans `[diva]`, jamais dans `[diva_base]`

Dans un fichier de surcharge `*u.dhsf` :

- `[diva]...[/diva]` = **zone de surcharge** -> c'est **la seule** ou ajouter des procedures et des `Public Record` de surcharge.
- `[diva_base]...[/diva]` = **zone heritee** = copie exacte du standard -> **intouchable**.

Erreur classique : chercher la section `[diva_base]` (souvent plus volumineuse, donc trouvee en premier par un grep naif) et y ajouter la procedure / le `Public Record`. La procedure compile mais n'est pas prise comme surcharge -> comportement standard inchange au runtime. **Inserer toujours dans `[diva]`, avant `[diva_base]`.**

### `[enregistrements]` : exigee pour un objet lie, pas pour un `Public Record`

Un **objet** du masque lie a une donnee (`donnee=<table>,<champ>,<instance>`) exige son instance
dans la section **`[enregistrements]`** du masque -- les 148 965 liaisons du standard ont la
leur. Les communs du `.dhpt` ne la remplacent pas, ni le `Public Record` du code. La declarer avec `dhsf_modify.py --action add-record`, qui lit la taille
de la table dans le dictionnaire ; DHSF09 signale l'oubli.

```ini
[enregistrements]
 "<dico>.dhsd",,<table>,<instance>,<Taille= de la table>,0
```

Un `Public Record` du code (`[diva]`) **sans** ligne `[enregistrements]` ne pose pas de probleme tant
qu'aucun objet ne s'en sert : au standard, 7 095 declarations `Public Record` / `Public RecordSql`
du code sur 15 587 n'ont pas de ligne, et aucune surcharge n'a ete vue refuser de compiler pour
cette raison. La derivation
`[enregistrements]` -> `[diva]` user documentee plus haut va dans l'autre sens : un record absent de
`[enregistrements]` n'est pas derive, et le code qui s'en sert doit alors le declarer lui-meme.
Detail : [edition-masque-existant.md](edition-masque-existant.md) section 2.

### Includes et appels disponibles par section

L'asymetrie `[diva]` (le code de la surcharge, qui ne voit pas les declarations du `[diva_base]`) / `[diva_base]` (code standard copie) a plusieurs corollaires sur les dependances de code :

1. **`Include` par section** : une procedure qui utilise un `Define` d'un `.dhsp` compile dans `[diva_base]` (ou le `.dhsp` est inclus via le standard) mais **echoue dans `[diva]`** si ce `.dhsp` n'y est pas inclus. Solution : ajouter l'`Include` requis dans l'en-tete de `[diva]`.
1. **`Module` par section** : un `Module` declare dans `[diva_base]` ne s'herite pas -- une routine de ce module appelee dans `[diva]` est une erreur de compilation (« Mot inconnu »). Solution : redeclarer le `Module` dans l'en-tete de `[diva]`. La regle E22 de `linting-diva-code` le signale. `surcharge_mask.py` ne recopie pas les `Module` du `[diva_base]` : on ne declare que ce dont le `[diva]` se sert.
2. **Procedures d'un module overwrite `.dhop`** : elles ne sont **pas** appelables par nom depuis `[diva]`. Il faut **redefinir la procedure localement** dans `[diva]`.
3. **`RecordSql` direct** : un `RecordSql` peut etre declare directement dans `[diva]` (en recuperant le nom de type, ex. via grep) plutot que d'inclure un gros `.dhsp` standard.

### `diva_apres` / `diva_avant` : la procedure est dans le code du masque

« Procedure non definie dans le source des traitements » (message que porte le compilateur de masques, `xFormCompiler7.exe`) : la procedure nommee par un `diva_apres` / `diva_avant` doit etre dans le code du masque (`[diva]`, ou `[diva_base]` pour un traitement du standard) -- au standard, 46 787 renvois de traitement (`diva_apres`, `diva_avant`, `diva_click`, `diva_init`) sur 46 787 s'y resolvent. Cf. [dhsf-structure.md](dhsf-structure.md), section « Le `[diva]` du masque se compile seul ».

> **Ou placer le controle d'une saisie** : d'abord dans le traitement apres champ du masque (`diva_apres`), avec tout ce qu'il appelle declare dans `[diva]` ; un point d'arret traite dans le `.dhsp` du zoom seulement quand le traitement a besoin des procedures de son module -- meme section de [dhsf-structure.md](dhsf-structure.md).

### Structure d'une surcharge SQL `_sqlu.dhsf` -- pieges de compilation

Une surcharge `_sqlu.dhsf` correcte contient le **contenu COMPLET** du formulaire standard (tous les objets + les additions custom), **pas** seulement les ajouts. Pieges recurrents observes a la compilation :

- **`Public` interdit sur une procedure du standard re-declaree dans `[diva]`** -> **Erreur 210** ("Elle ne peut etre PUBLIC"). Les overrides dans `[diva]` n'ont pas de modificateur de visibilite (cf. anti-pattern 11 et "Contournements invalides").
- **`[onglet]` manquant** : si le formulaire de base utilise des onglets, le bloc `[onglet]` doit etre present **entre `[enregistrements]` et `[page]`**. Son absence est une erreur de compilation.
- **`[/diva]` en double** : un seul `[/diva]` de cloture par bloc (`[diva]` et `[diva_base]`). Un `[/diva]` surnumeraire casse la compilation.
- **`[boutons]` "zoom" parasites** : ne pas inclure de `[boutons]` "zoom" si le formulaire SQL de base n'en definit pas -> genere un Warning 3 inoffensif mais du bruit inutile.

> **Violations pre-existantes** : inutile de figer une baseline a la main avant de modifier. La post-validation de `dhsf_modify.py` et de `dhsf_add_fk.py` compare au masque d'avant : ce que la modification ajoute est en tete (`nouvelles`), ce que le masque portait deja est compte a part (`preexistantes`). On ne confond donc pas une violation pre-existante avec une regression introduite par la modification (cf. [normes-graphiques.md](normes-graphiques.md), « Apres une modification »).

---

## Modifier un composant standard -- edition en place

Pour modifier un composant standard (changer position, taille, libelle, wstyle, ou page parente), **trouver le bloc dans le `.dhsf` user et l'editer en place**. L'id standard est **preserve**.

```ini
; AVANT (page 11) -- bloc standard hérité
[obj_texte]
[presentation]
id=10
position=106,10
taille=9,69
wstyle="STD"
[description]
texte="Masquage compte"

; APRES (deplacement vers page 12) -- meme bloc, edition en place
[obj_texte]
[presentation]
id=10                       ; <-- id PRESERVE
position=133,89             ; <-- nouvelle position
taille=9,69
wstyle="STD"
[description]
texte="Masquage compte"
```

**Anti-pattern courant** : creer un nouveau bloc avec `id >= 1000001` au lieu d'editer l'original. Resultat : **doublon visuel** au runtime (le composant standard reste affiche en parallele).

---

## Masquer un composant standard -- `XmeSetAttribut`

La **bonne pratique** pour faire disparaitre un composant standard est de le **masquer dynamiquement** plutot que de le supprimer. Cela preserve la coherence si le standard evolue (le composant existe toujours dans `_base.dhsf`).

Procedure :

1. Dans le `.dhsf` user, poser `noms="<id_logique>"` dans la `[presentation]` du composant a cacher : `dhsf_modify.py --action set-noms` (page, id des objets, nom)
2. Dans la section `[diva]`, appeler `XmeSetAttribut("<id_logique>", AN_VISIBILITE, AV_CACHE)` au point de traitement approprie

Detail complet : [xmesetattribut-dynamique.md](xmesetattribut-dynamique.md).

> **Suppression pure** : retirer purement le bloc du fichier user fonctionne aussi (datapoint canonique 2026-05-07). Aucun marqueur, aucune historisation. Mais perd l'option de revenir en arriere et casse la coherence si le standard evolue.

---

## Fichier compagnon `_base.dhsf`

L'editeur de masque graphique cree **automatiquement** un fichier compagnon `<basename_complet>_base.dhsf` dans `sources/` lors de la 1ere edition de surcharge. C'est une **copie exacte du standard a un instant T**, conservee pour :

- Detecter les divergences si le standard evolue (comparaison `date_modif_base` du `.dhsf` user vs timestamp en-tete du standard actuel)
- Permettre un eventuel re-merge automatique si le standard change

### Convention de nommage du compagnon

Le suffixe `_base` est colle au **basename complet du standard** (extension exclue), pas au prefixe. Si le standard s'appelle `gtez097_sql.dhsf`, le basename complet est `gtez097_sql` -- donc le compagnon est `gtez097_sql_base.dhsf` (et **pas** `gtez097_base.dhsf` comme on pourrait le supposer par analogie avec le pattern `<prefixe>u.dhsf` du masque user).

```
sources/
  gtez097_sqlu.dhsf          <-- masque de surcharge edite par l'integrateur
  gtez097_sql_base.dhsf      <-- copie figee du standard (suffixe _base apres le basename complet _sql)
```

Comportement reproduit par le script `scripts/surcharge_mask.py` (fonction `derive_base_mask_name`) : sortie observee `gtez097_sql_base.dhsf` pour standard `gtez097_sql.dhsf`.

**Convention :** ne JAMAIS editer manuellement le `<basename_complet>_base.dhsf` -- il est gere par l'outil (editeur graphique ou script `surcharge_mask.py`).

**Ne jamais rafraichir un `_base` sans rejouer le merge.** Le remplacer par le standard courant
efface la seule trace de la version sur laquelle la surcharge a ete construite, et ne laisse
aucun signal.

### Controler un couple surcharge / compagnon

Dans un couple sain, l'horodatage d'en-tete du compagnon **est** la valeur de `date_modif_base`
du masque de surcharge : les deux viennent du meme standard, au moment ou la surcharge a ete
construite (`surcharge_mask.py` les ecrit ainsi ; constate sur 26 couples sur 27 d'un projet
reel, le 27e etant un compagnon remplace). Un ecart dit que le compagnon a ete reecrit apres
coup, et la comparaison au nouveau standard ne donne plus un resultat fiable :

| Le compagnon a ete... | Ce que devient la comparaison au nouveau standard |
|---|---|
| remplace par une autre version du standard, sans rejouer le merge | elle ne voit **aucun ecart** : le compagnon est deja le standard compare. Les evolutions entre la version d'origine et celle-ci sont perdues, en silence |
| modifie dans l'editeur (objets ajoutes) | ses ajouts sont lus comme des **suppressions** du standard, et propages dans la surcharge |

La seconde cause n'est vue par ce controle que si l'editeur reecrit l'horodatage d'en-tete du
compagnon en l'enregistrant. Il le fait pour le masque de surcharge qu'il produit (il y ecrit la
date de l'enregistrement) ; sur un compagnon, ce n'est pas verifie.

```
py manipulating-dhsf-screens/scripts/check_compagnons_surcharge.py --sources <repertoire des sources du projet>
```

Chaque couple sort `coherent`, `ecart_date_modif_base`, `compagnon_absent` ou `date_illisible`,
avec les deux horodatages ; exit 1 si un couple n'est pas coherent, ou si aucune surcharge n'a
ete trouvee. A passer **avant** toute comparaison au nouveau standard.

Ce que le controle ne voit pas : un compagnon modifie sans que son horodatage d'en-tete change.
Seule une comparaison au standard d'origine le montre : c'est l'empreinte, ci-dessous.

Un `<nom>_base.dhsf` sans `<nom>u.dhsf` a cote sort `compagnon_sans_surcharge` (reste apres la
suppression ou le renommage de sa surcharge) : a examiner, exit 1. Les compagnons des masques
imprimante `.dhsi` ne sont pas examines : ils sont listes dans `non_controle.compagnons_dhsi`, et le
skill `manipulating-dhsi-screens` les compare.

### Empreinte : de quel standard le compagnon est-il la copie ?

Les dates ne disent pas ou en est une montee de version. Le contenu le dit : chaque compagnon est
la copie exacte d'un standard (mesure sur un projet reel : 14 compagnons `.dhsf` sur 15
identiques **octet pour octet** au standard X.13, en-tete et ligne `$Id:` compris -- 21 sur 22 en
comptant les `.dhsi`). On le compare donc au masque du meme nom dans les deux standards :

```
py manipulating-dhsf-screens/scripts/check_compagnons_surcharge.py --sources <repertoire des sources du projet> \
    --standard-source <sources du standard de la version d'origine> \
    --standard-cible <sources du standard de la version cible>
```

- **Standard cible** : `--standard-cible`, ou `--projet <projet>.dhpt`, qui lit son
  `cheminbases` (relatif au `.dhpt`, `/../../../sources/<pack>`). Un `cheminbases` ecrit en
  chemin Harmony n'est pas resolu par le script : le resoudre avec
  `understanding-integrator-workspace` et le passer a `--standard-cible` (exit 2 sinon).
- **Standard source** : `--standard-source`, a demander au collaborateur -- le projet ne
  declare que la cible.
- Chaque option se repete, **correctif d'abord** (hot fix avant son pack) : le compagnon est
  egal au standard s'il est egal a l'une des versions donnees ; egal a une version qu'un
  correctif passe avant remplace, l'explication le dit (`version_masquee`). Le masque effectif
  d'un standard est le premier qui le porte.
- Le meme repertoire des deux cotes est refuse (exit 2) : ce n'est pas une mesure -- ou c'est un
  projet dont le `cheminbases` pointe encore le standard d'origine.
- `--addon <sources de l'AddOn>` (repetable) : les AddOns declares dans l'implicite, cherches
  pour un compagnon absent des standards donnes ; sans aucun standard, refuse (exit 2).

Chaque couple porte alors un champ `empreinte` :

| `empreinte.etat` | Ce qu'il dit | A traiter |
|---|---|---|
| `identique_source` | encore le standard d'origine : la mise a niveau n'est pas passee sur ce couple | non |
| `identique_cible` | deja le standard cible : la mise a niveau est passee, ou la surcharge a ete construite sur la cible | non |
| `identique_source_et_cible` | le standard n'a pas change : l'empreinte ne dit rien de la mise a niveau | non |
| `desynchronise` | egal a aucun des deux : modifie hors process, le merge partirait d'un faux point de reference -- ou ne differe que par l'en-tete, les lignes `$Id:` ou les fins de ligne, ce que l'explication dit alors | **oui** |
| `sans_antecedent` | aucun masque du meme nom dans les deux standards : compagnon d'un AddOn, d'un masque specifique, d'une surcharge de niveau 2 ou d'une duplication | **oui**, sauf copie exacte d'un masque d'AddOn passe a `--addon` (`empreinte.addon`) |
| `non_concluant` | un seul standard donne, et le compagnon en differe ou n'y est pas | non |
| `non_mesure` | surcharge de niveau 2 : son compagnon est une surcharge, pas un standard | non |

« La mise a niveau est passee » est **presume** : la documentation xwin (« Mise a niveau des
projets de surcharge ») dit que la mise a niveau cherche une nouvelle version de chaque masque
dans le repertoire du service pack, et sauvegarde d'abord la surcharge et son masque de base ;
qu'elle reecrive le compagnon a l'identique du nouveau standard n'est pas verifie ici.

Le champ `empreinte.standard` partage les couples pour chiffrer la phase : `modifie` (vrai merge)
ou `inchange` (passage mecanique) entre les deux versions, `absent_de_la_source`,
`absent_de_la_cible`, `sans_antecedent` ; `non_mesure` sans l'un des deux standards -- le resume
le dit alors **en tete** (`STANDARD NON MESURE`). Les totaux sont dans `bilan_empreinte` et
`bilan_standard`.

**Le verdict porte sur la comparaison exacte.** Tout masque livre porte un en-tete horodate et
une ligne `$Id:` (mesure : les 3 249 masques du standard X.13), qui peuvent changer d'une
livraison a l'autre sans que le masque change ; rien n'est normalise en silence, mais la sortie
dit a cote ce que donnerait la normalisation de
l'en-tete, des lignes `$Id:` et des fins de ligne : `identique_apres_normalisation` pour un
compagnon desynchronise, `standard_identique_normalise` (et
`bilan_standard.dont_modifie_par_entete_ou_id_seuls`) pour un standard modifie.

Deux **indices**, jamais des preuves :

- la revision `$Id:` du compagnon, comparee a celle de chaque standard (`empreinte.indice`) :
  « plus ancienne que la cible » se dit sans le standard d'origine ;
- un sous-repertoire `_back` dans les sources (`traces_mise_a_niveau`) : xwin y sauvegarde la
  surcharge et son masque de base avant chaque mise a niveau. Son absence ne prouve rien : il a
  pu etre nettoye.

Le controle ne cherche aucun standard de lui-meme : seuls les repertoires passes sont lus.

Sortie JSON : `{ok, verdict, bilan, couples, masques_sans_surcharge, repertoires_sources,
traces_mise_a_niveau, non_controle, ne_verifie_pas, standards}`, plus `bilan_empreinte` et
`bilan_standard` quand un standard est donne ; resume lisible sur stderr ; exit 2 sur un
repertoire absent, un `cheminbases` vide, illisible ou non relatif, le meme repertoire des deux
cotes, ou `--addon` sans standard.

> **Question ouverte (a remonter a Divalto)** : le compagnon `_base.dhsf` est-il REQUIS par xwin7 ou seulement utile a l'outillage ? Comportement xwin7 si absent ?

---

## Sous-projet `.dhps` de surcharge

Le masque de surcharge doit etre reference depuis un `.dhps` de surcharge (cf. skill `managing-diva-projects`). Structure type :

```ini
xwin-s-sprojet     2.0                   ; en-tete surcharge
[general]
date="<timestamp>"
util="<USER>"
progexec="<programme>.dhop"              ; le mchk associe, observe sur ce cas
[communs]
[fichiers]
fic="gtez097_sqlu.dhsf"," "              ; masque user en [fichiers]
[includes]
[autres]
```

Conventions cles (cf. skill `managing-diva-projects/reference/dhps-structure.md`) :

- En-tete `xwin-s-sprojet 2.0` (variante surcharge, **PAS** `xwin-sprojet`)
- Suffixe `u` final dans le nom du `.dhps` (ex: `gt_table code postal t057u.dhps`)
- **NE PAS** ajouter ce `.dhps` dans `[sousprojets]` du `.dhpt` parent -- xwin7 fait l'auto-detection via `cheminbases` (anti-pattern PROJ17 du skill `managing-diva-projects`)

> Voir [managing-diva-projects/reference/dhps-structure.md](../../managing-diva-projects/reference/dhps-structure.md) section "En-tete -- variantes standard vs surcharge" et anti-pattern PROJ17.

---

## Workflow complet

Sequence canonique pour creer une surcharge masque :

1. **Identifier le masque standard** -- localiser le fichier dans le pack standard livre (`<base>_sql.dhsf` : premiere copie trouvee dans les lignes de `{CHEMIN_ERP_STANDARD}`, R-13 de `understanding-integrator-workspace`)
2. **Lire le timestamp du standard** -- recuperer `<TIMESTAMP>` depuis `;>xwin4obj 7.0 <TIMESTAMP>` en en-tete
3. **Copier le standard** vers `<projet_surcharge>/sources/<base>_sqlu.dhsf`
4. **Modifier les 5 proprietes** du `[masque]` (3 ajouts + 2 modifications)
5. **Creer le compagnon** `<basename_complet>_base.dhsf` (suffixe `_base` colle au basename complet, ex: `gtez097_sql_base.dhsf`) -- copie exacte du standard
6. **Creer ou enrichir le `.dhps` de surcharge** -- ajouter le masque dans `[fichiers]`, suffixe `u` final, en-tete `xwin-s-sprojet`, NE PAS ajouter dans `[sousprojets]` du `.dhpt` parent
7. **Compiler** (`buildall`) le sous-projet de surcharge
8. **Verifier** au runtime : ouvrir le zoom/ecran, confirmer que la surcharge est active

Etapes 3, 4, 5 sont automatisables via le script `surcharge_mask.py` (cf. SKILL.md).

### Indicateur de succes

Apres `buildall`, le rapport mentionne le nombre de masques compiles (`Masques=N`). Verifier que `<base>_sqlu.dhof` est present dans le repertoire des binaires compiles.

---

## Points non etablis

Ce que cette page ne dit pas, faute de mesure -- ne pas s'appuyer dessus :

- **`niveau_surcharge=2`** : le comportement d'une surcharge a plusieurs niveaux n'est pas mesure.
- **Compagnon `_base.dhsf` absent** : le comportement de xwin7 sans compagnon n'est pas mesure.
- **Derive de `date_modif_base`** : qu'un outil Divalto compare cet horodatage au standard n'est pas etabli. Cote skill, `check_compagnons_surcharge.py` le compare a l'en-tete du compagnon (cf. « Controler un couple surcharge / compagnon »).

---

## Anti-patterns

1. **Convention de nommage `<base>u.dhsf` incorrecte** -- mettre `u` ailleurs que juste avant `.dhsf` (ex: `gtuez097_sql.dhsf` au lieu de `gtez097_sqlu.dhsf`). La regle "e en pos 3 invariant" interdit de toucher au prefixe.
2. **Convention de nommage du compagnon `<basename_complet>_base.dhsf` incorrecte** -- nommer le compagnon `<prefixe>_base.dhsf` (ex: `gtez097_base.dhsf`) au lieu de `<basename_complet>_base.dhsf` (ex: `gtez097_sql_base.dhsf`). Le suffixe `_base` se colle au basename complet du standard (extension exclue), pas au prefixe. Cf. section "Fichier compagnon `_base.dhsf`" -> "Convention de nommage du compagnon".
3. **Oublier `surcharge=oui`** dans `[masque]` -- c'est par elle que les outils du skill reconnaissent la surcharge : sans elle, `dhsf_modify.py` ne tient plus le plancher de la plage (un compteur ramene sous 1000000 n'est plus remonte ni signale), et `check_compagnons_surcharge.py` ne reconnait le couple que par son compagnon `_base`.
4. **`date_modif_base` invente** -- timestamp arbitraire au lieu de recopier l'en-tete du standard. Casse le mecanisme de detection de derive.
5. **`dernier_id` < 1000000** dans la surcharge -- collision potentielle avec un ID du standard si le standard evolue (nouveau widget avec un ID que la surcharge utilisait deja).
6. **Editer manuellement le compagnon `_base.dhsf`** -- gere par l'outillage, modifier manuellement casse le mecanisme de detection de derive.
7. **Lister le masque de surcharge dans `[sousprojets]` du `.dhpt`** -- doit etre en `[fichiers]` du `.dhps` de surcharge, jamais en `[sousprojets]` (cf. PROJ17 de `managing-diva-projects`).
8. **Ajouter un nouveau bloc avec `id >= 1000001` pour "remplacer" un composant standard** -- cree un doublon visuel. Pour modifier un composant standard, editer en place le bloc existant (id < 1000001 preserve).
9. **Mettre les procedures de surcharge dans `[diva_base]`** au lieu de `[diva]` -- `[diva_base]` doit rester la copie EXACTE du standard. Les surcharges propres vont dans `[diva]`.
10. **Recopier `[diva]` standard dans `[diva]` user** -- l'AGL derive `[diva]` user de `[enregistrements]` (records lowercase), pas de `[diva]` standard.
11. **Transformer `public procedure` en `private procedure` dans `[diva_base]`** -- contournement invalide. `[diva_base]` doit conserver les declarations originales du standard sans modification (cf. section "Contournements invalides" ci-dessous).
12. **Objet lie a une instance absente de `[enregistrements]`** -- les communs du `.dhpt` et le `Public Record` du code ne suffisent pas ; declarer l'instance dans `[enregistrements]` du masque (`add-record`).
13. **`diva_apres` / `diva_avant` qui nomme une procedure absente du code du masque** (codee dans le `.dhsp` du zoom, par exemple) -- « Procedure non definie dans le source des traitements » (message du compilateur de masques). La procedure va dans `[diva]`, avec tout ce qu'elle appelle ; si elle a besoin des procedures du module du zoom, un point d'arret sur le champ, traite par le `.dhsp`.
14. **Appeler par nom une procedure d'un `.dhop` overwrite depuis `[diva]`** -- non resolu ; redefinir la procedure localement dans `[diva]`.
15. **`[onglet]` absent (base a onglets) ou `[/diva]` en double** -- erreurs de compilation classiques d'une surcharge `_sqlu.dhsf` : `[onglet]` entre `[enregistrements]` et `[page]`, un seul `[/diva]` par bloc.
16. **Rafraichir le compagnon `_base.dhsf` sans rejouer le merge** -- la comparaison au nouveau standard ne voit plus rien, et les evolutions manquees ne sont signalees nulle part. `check_compagnons_surcharge.py` le voit : l'en-tete du compagnon ne vaut plus `date_modif_base`.

---

## Contournements invalides

Deux contournements qui semblent fonctionner, et que la mecanique documentee plus haut contredit :

### Biais 1 -- "Transformer `Public Procedure` en `Private Procedure` dans `[diva]`"

**Contournement** : si la section `[diva]` du masque de surcharge contient des `Public Procedure` du standard, le compilateur leve une erreur 210 ("Elle ne peut etre PUBLIC") car la surcharge est detectee par `surcharge=oui`. Solution proposee : transformer toutes les `Public Procedure` en `Private Procedure`.

**Pourquoi c'est faux** : la place canonique du DIVA original du standard est `[diva_base]`, **pas `[diva]`**. Dans `[diva_base]`, les `public procedure` ne sont **pas** considerees comme surcharges (donc pas d'erreur 210, sans aucune transformation). La regle correcte : `[diva_base]` = standard inchange / `[diva]` = surcharge propre.

### Biais 2 -- "Pas de vrai remplacement possible pour un composant graphique"

**Contournement** : les composants graphiques standards d'un masque (`obj_texte`, `champ`, `groupbox`, ...) ne peuvent pas etre vraiment surcharges. Solution proposee : ajouter des composants `id >= 1000001` en complement (mais le composant standard reste visible -> doublons).

**Pourquoi c'est faux** : le `.dhsf` user est une **COPIE COMPLETE** du standard, editee directement en place. Pour modifier un composant standard, il faut **editer le bloc existant** (id < 1000001 preserve), pas creer un nouveau bloc. Pour supprimer, retirer purement le bloc (pattern symetrique). Pour masquer proprement, utiliser `XmeSetAttribut`.
