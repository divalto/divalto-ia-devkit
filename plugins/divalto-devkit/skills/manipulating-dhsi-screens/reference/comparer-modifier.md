# Comparer deux versions d'un masque d'impression, et le modifier

Deux scripts, qui partagent le parseur `dhsi_parser.py` :

- `compare_dhsi.py` compare deux versions d'un masque, objet par objet (lecture seule) ;
- `dhsi_modify.py` contrôle un masque (`validate`), change une valeur (`set-attribut`,
  `rattacher-colonne`, `set-cle-bloc`) ou insère une ligne (`set-cle-bloc`,
  `ajouter-enregistrement`), en annulant l'écriture si la modification introduit un constat.

Un masque qui n'est pas en ISO-8859-1 + CRLF (UTF-8, double encodage, BOM, LF sans CR, CR isolé,
pas de CRLF final) est refusé par les deux scripts (code 2) : ni lu ni écrit. Il se répare avec
le skill `writing-diva-files`. Aucun des 811 masques d'impression du standard X.13, ni des 802 du
X.12, ne déclenche ce refus.

## 1. Comparer -- `compare_dhsi.py`

```
py manipulating-dhsi-screens/scripts/compare_dhsi.py <avant.dhsi> <apres.dhsi> [--json]
```

Cas d'usage :

- **porter une surcharge d'une version à l'autre** : comparer le standard d'origine au standard
  cible, puis la surcharge à son standard ;
- **comparer une surcharge (ou son compagnon `_base`) au standard** : le même appel, le
  **standard en « avant »**, la surcharge en « après » ;
- **contrôler sa propre modification** : le masque d'avant, le masque d'après.

### Appariement

| Règle | Pourquoi (mesure 222 / 223 du standard, 97 masques modifiés) |
|---|---|
| un objet s'apparie par son `id` | 19 666 `id` présents des deux côtés, aucun ne change de type ; les 1 004 nouveaux `id` sont au-dessus de l'ancien `dernier_id` |
| un `id` porté par plusieurs objets d'un côté ou de l'autre n'apparie rien (`DHSI09`, `DHSI10`) | l'`id` est unique dans les 811 masques du standard : un doublon ne dit pas lequel de ses objets est le bon |
| un objet supprimé puis recréé s'apparie par type + donnée (ou texte) + `ident_unique` de son bloc, puis par position | 102 `id` disparus, dont une partie recréés sous un nouvel `id` dans des masques reconstruits ; type + donnée/texte + bloc + position distingue 96,7 % des objets du standard |
| un bloc s'identifie par son `ident_unique` | 103 objets sur 113 qui changent de numéro de bloc gardent l'`ident_unique` et le libellé de leur bloc : renumérotation, pas déplacement |
| un `ident_unique` porté par plusieurs blocs d'un côté ou de l'autre n'apparie aucun bloc (`DHSI13`, `DHSI14`) | l'`ident_unique` est unique dans les 811 masques du standard X.13 et les 802 du X.12 (4 blocs sans `ident_unique` dans chacun) : un doublon ne dit pas lequel de ses blocs est le bon |
| l'ordre des objets dans le fichier ne compte pas | un objet qui ne fait que changer de rang (hors de la plus longue suite conservée dans son bloc) sort en `neutre` |

Restent sans appariement : un objet sans donnée ni texte (cadre, colonne) dont l'`id` a changé, et
deux objets de même donnée dans un même bloc à la même position. Ils sortent en
`seulement_avant` / `seulement_apres`.

### Ce que le comparateur rend

- **écarts** (code de retour 0 à eux seuls) : `fonctionnel` (tout attribut hors position et
  taille, dont une donnée liée changée à `id` égal), `geometrique` (`position`, `taille`), `bloc`
  (objet passé dans un autre bloc), `neutre` (ordre seul), `seulement_avant` / `seulement_apres`,
  `blocs` (renumérotés, modifiés, d'un seul côté), `entete` (`[masque]`) ;
- **constats en delta** -- ils n'existaient pas avant et existent après -- qui rendent le **code
  de retour 1** ;
- **informations** : ce qui existait déjà avant (hérité) ou ce qui relève d'un usage permis ; jamais
  bloquant. On signale, on ne propose pas de correction automatique.

### Les codes

| Code | Nature | Outil | Condition | Regle linter |
|---|---|---|---|---|
| DHSI01 | delta | compare_dhsi.py | un nom `noms=` porté avant par un objet, porté par aucun après, et encore visé par un `XmiSetAttribut` / `XmiResetAttribut` du code du masque d'après (`[diva]` ou `[diva_base]`) : l'appel ne touchera plus rien, sans erreur | -- |
| DHSI02 | delta | compare_dhsi.py | un rattachement `id_colonne_xmi` qui ne se résout pas après (la colonne n'est plus dans le tableau), alors qu'il se résolvait avant, ou n'existait pas, ou visait une autre colonne | -- |
| DHSI03 | delta | compare_dhsi.py | un objet dont l'abscisse sort de l'intervalle de sa colonne, alors qu'elle y était avant | -- |
| DHSI04 | info | compare_dhsi.py | un nom retiré qu'aucun appel du code du masque ne vise : un programme peut le viser -- le chercher dans les sources `.dhsp` avant de conclure | -- |
| DHSI05 | info | compare_dhsi.py, dhsi_modify.py | un rattachement non résolu déjà présent avant (hérité), ou, pour `validate`, dans le masque seul | -- |
| DHSI06 | info | compare_dhsi.py | un objet hors de sa colonne qui l'était déjà, ou qui vient d'être rattaché : la documentation le permet (propriété Colonne), à vérifier à l'œil | -- |
| DHSI07 | error | dhsi_modify.py | un `id` porté par plusieurs objets du masque | -- |
| DHSI08 | error | dhsi_modify.py | la somme des `largeur_colonne` d'un tableau n'est pas sa largeur moins 1 | -- |
| DHSI09 | delta | compare_dhsi.py | un `id` porté par plusieurs objets après, et par plus d'objets qu'avant (doublon créé, ou un porteur de plus) ; ses objets ne sont pas appariés par `id` | -- |
| DHSI10 | info | compare_dhsi.py | un `id` porté par plusieurs objets après, et déjà par autant d'objets (ou plus) avant (hérité) : ses objets ne sont pas appariés par `id` | -- |
| DHSI11 | error | dhsi_modify.py | une valeur sans délimiteurs pour une clé que le standard écrit toujours entre `"` (ou `'`) : `wstyle`, `noms`, `texte`, `libelle`, `diva_avant`... -- 43 clés, liste mesurée sur les 811 masques du standard X.13. C'est un écart à la forme du standard ; ce que Xwin ou Ymig font d'une valeur nue n'est pas connu | -- |
| DHSI12 | error | dhsi_modify.py | un `ident_unique` porté par plusieurs blocs du masque | -- |
| DHSI13 | delta | compare_dhsi.py | un `ident_unique` porté par plusieurs blocs après, et par plus de blocs qu'avant ; ces blocs ne sont pas appariés | -- |
| DHSI14 | info | compare_dhsi.py | un `ident_unique` porté par plusieurs blocs après, et déjà par autant de blocs (ou plus) avant (hérité) ; ces blocs ne sont pas appariés | -- |

La colonne « Regle linter » fait le lien avec un code du skill `linting-diva-code` qui contrôlerait
la même chose : il n'en existe aucun pour les masques d'impression.

### Pourquoi en delta, et ce que ça donne sur des masques réels

Un contrôle **absolu** sonne sur le standard lui-même : 25 appels `XmiSetAttribut` dans 8 masques
visent un nom absent du masque (usage permis : [api-xmi.md](api-xmi.md) section 3), 4 rattachements
ne se résolvent pas, 913 objets rattachés sont hors de leur colonne. Le comparateur ne bloque que
sur ce qu'une modification **crée**. Mesures faites avec ce script :

| Couples comparés | Constats en delta | Informations |
|---|---|---|
| 97 masques du standard modifiés entre 222 et 223 (800 communs, 703 identiques) | **0** | 1 `DHSI04`, 12 `DHSI06` (7 masques) |
| 7 surcharges réelles d'un workspace d'essai, contre leur compagnon `_base` et contre le standard | 30 `DHSI03`, dans 2 surcharges | 14 `DHSI06` |

Dans l'une de ces surcharges, 7 textes riches restés rattachés à la première colonne du tableau ont
été déplacés dans la colonne suivante : exactement ce que `DHSI03` est fait pour montrer. Le
comparateur ne dit pas si c'est voulu ; il le montre.

## 2. Modifier -- `dhsi_modify.py`

```
py manipulating-dhsi-screens/scripts/dhsi_modify.py --path <m.dhsi> --action validate
py manipulating-dhsi-screens/scripts/dhsi_modify.py --path <m.dhsi> --action set-attribut \
    --id <N> --cle <K> --valeur <V> [--section <S>] [--dry-run] [--no-backup]
py manipulating-dhsi-screens/scripts/dhsi_modify.py --path <m.dhsi> --action rattacher-colonne \
    --id <N> --colonne <C> [--dry-run] [--no-backup]
py manipulating-dhsi-screens/scripts/dhsi_modify.py --path <m.dhsi> --action set-cle-bloc \
    --bloc <ident_unique> --cle <diva_avant|diva_apres|diva_avantgestion> --valeur <V> \
    [--dry-run] [--no-backup]
py manipulating-dhsi-screens/scripts/dhsi_modify.py --path <m.dhsi> --action ajouter-enregistrement \
    --fichier <x.dhsd|x.dhoq> --enregistrement <E> [--instance <I>] [--dictionnaire <chemin du .dhsd>] \
    [--dry-run] [--no-backup]
```

- **`validate`** (lecture seule) : `DHSI07`, `DHSI08`, `DHSI11`, `DHSI12` (erreurs), `DHSI05`
  (information). Mesuré sur le standard X.13 : `id` uniques dans 811 masques sur 811 ;
  `ident_unique` de bloc uniques dans 811 masques sur 811 (802 sur 802 au X.12) ; somme des
  largeurs = largeur − 1 pour 240 tableaux sur 240 ; aucune valeur nue pour les 43 clés toujours
  délimitées ; 4 rattachements non résolus. Sur les 14 masques d'un workspace d'essai (7
  surcharges et leurs compagnons `_base`) : aucune erreur, aucune information. Code 0 sans
  erreur, 1 avec.
- **`set-attribut`** : change la valeur d'une clé **existante** d'un objet, par exemple la `largeur`
  du `[param_rich_edit]` d'un texte riche (`--cle largeur`). Refusé : une clé absente de l'objet (on
  ne crée pas de clé d'objet), une clé présente dans plusieurs sections de l'objet sans
  `--section`, `id`, et les clés de rattachement. Pour le sens de `largeur` :
  [structure-dhsi.md](structure-dhsi.md) section 5.
- **`rattacher-colonne`** : rattache un objet déjà rattaché à un tableau à une autre colonne **de
  ce tableau** (`id_colonne_xmi`). Refusé : une colonne absente du tableau, une colonne d'un autre
  tableau, un objet sans rattachement (à rattacher dans l'éditeur Xwin).
- **`set-cle-bloc`** : nomme le traitement d'un bloc, désigné par son `ident_unique` :
  `diva_avant`, `diva_apres` ou `diva_avantgestion`, et rien d'autre -- toute autre clé d'un bloc
  est refusée et se règle dans l'éditeur Xwin (boîte de dialogue « Bloc »).
  - Le nom s'écrit entre `"` : au standard X.13, les 2 359 valeurs des trois traitements le
    sont (`diva_avant` 872, `diva_apres` 1 035, `diva_avantgestion` 452 ; aucune entre `'`). Une
    valeur passée entre `'`, ou qui le serait en gardant les délimiteurs d'origine, est refusée.
  - **Changer** le nom d'un traitement présent : accepté, sans question d'ordre.
  - **Poser** un traitement absent : seulement si sa place est fixée par une paire de clés
    **observée** au standard X.13 entre lui et **chacune** des clés présentes dans le bloc (mesure
    directe sur les 13 374 blocs des 811 masques, aucune paire déduite d'une autre). Sinon :
    refus, à faire dans l'éditeur Xwin. Mesure : 23 clés de bloc, 210 paires de clés se
    rencontrent dans un même bloc, toujours dans le même ordre ; 43 paires sur 253 ne s'y
    rencontrent jamais -- dont `diva_avant` et `diva_avantgestion` (0 bloc sur 13 374 les porte
    tous deux). Poser `diva_avant` dans un bloc qui porte `diva_avantgestion` est donc refusé.
    La ligne posée prend l'indentation de la ligne `numero=` du bloc.
  - La sortie dit si la procédure est déjà dans le code du masque (`procedure_presente`) : sinon,
    l'écrire dans `[diva]` (`patch_file.py` du skill `writing-diva-files`).
- **`ajouter-enregistrement`** : déclare une instance dans `[enregistrements]`. Forme mesurée sur
  les 6 299 lignes des 811 masques du standard X.13 :
  `"<fichier>",<2e champ>,<enregistrement>,<instance>,<5e champ>[,<6e champ>]`, une espace
  d'indentation, en minuscules ; le script laisse le 2e champ vide (vide dans 5 598 lignes).
  - **Nombre de champs** : celui que portent déjà les lignes du masque. Au standard, 761 masques
    n'ont que des lignes à 6 champs, 45 que des lignes à 5, aucun ne mélange les deux, 5 ont la
    section vide. Section vide : 6 champs ; mélange : refus. Les 305 lignes à 5 champs déclarent
    toutes un `.dhsd` : un `.dhoq` dans un masque à 5 champs est refusé.
  - **5e et 6e champs** : pour un RecordSql `.dhoq`, 1024 et 1 (151 lignes sur 151 au standard) ;
    pour un dictionnaire `.dhsd`, 6e champ 0 (5 843 lignes à 6 champs sur 5 843), et en 5e champ
    le script écrit la `Taille=` de la table lue dans le dictionnaire passé par `--dictionnaire`,
    jamais recopiée d'un autre masque, comme l'action `add-record` du skill
    `manipulating-dhsf-screens` ; au standard X.13, le 5e champ égale cette `Taille=` dans 4 146
    lignes sur 6 148 (plus petit 1 968, plus grand 34). `pvii001a.dhsi`, dont la
    `date_modification` passe de 19/07/2019 (X.12) à 26/12/2025 (X.13), a ses 8 lignes égales à
    la `Taille=` du dictionnaire X.13 ; sa version X.12 en avait 4, dont 3 différentes de cette
    `Taille=`. D'une `Taille=a,b`, le script lit la première valeur, le choix du skill écran ; au
    standard X.13, une seule table porte deux valeurs différentes (`ddsys.dhsd`, `Triage`,
    `Taille=50,500`) et aucun masque d'impression ne la déclare.
  - L'instance vaut l'enregistrement si `--instance` n'est pas donnée (page « Enregistrements »
    de l'éditeur de masques imprimante : « S'il n'est pas précisé, son nom est le même que celui
    de l'enregistrement »). Refusé : une instance déjà déclarée, une table absente du
    dictionnaire, un masque sans section `[enregistrements]` (811 masques du standard X.13 sur 811
    en ont une). Pour un `.dhoq`, le nom déclaré n'est pas vérifié : le script ne cherche pas le
    RecordSql. La ligne insérée est dans la sortie (`modification.inseree`,
    `nombre_de_champs`) : le comparateur ne compare pas `[enregistrements]`.
  - L'autre voie, et celle d'un refus : l'éditeur Xwin, boîte de dialogue « Enregistrements »
    (page « Enregistrements », chapitre « Utiliser l'éditeur de Masques imprimante : Manuel de
    référence ») : « Pour ajouter un enregistrement à la liste, garnissez les zones Dictionnaire,
    Enregistrement et Instance puis cliquez sur le bouton Ajouter. »

**Délimiteurs d'une valeur** (`set-attribut`, `set-cle-bloc`) : une valeur d'origine entre `"` (ou
`'`) garde ses délimiteurs -- une valeur nue est remise entre les mêmes ; une clé que le standard
écrit **toujours** entre délimiteurs (43 clés, dont `wstyle`, `noms`, `texte`, `libelle` et les
trois traitements) reçoit des `"` si la valeur est nue. Huit de ces clés sont rares au standard, et
leur « toujours » repose sur peu de lignes : `sujet1` (1), `wnom_encadr` (3), `commentaires` (5),
`defaut` et `fond` (6), `_blocs_transparence` (12), `couleur_fond_col` (14), `fichier` (16) ; les
autres en comptent de 47 à plus de 90 000. On les ajoute plutôt que de refuser : c'est
la seule forme que le standard emploie. Une valeur déjà délimitée s'écrit telle quelle (le standard
passe à `'...'` quand la valeur porte un `"`), sauf pour `set-cle-bloc`, qui refuse `'...'` ; une
valeur nue qui porte le délimiteur est refusée.
`validate` signale une valeur nue restante (`DHSI11`).

**Ce que le script ne fait pas** : ajouter, supprimer ou déplacer un objet (un `[champ]`, un
texte), un bloc ou un tableau, ajouter une clé à un objet, régler une clé d'un bloc autre que
son traitement. Le donner au collaborateur comme une modification exacte à faire dans l'éditeur
Xwin.

Comment une action écrit :

1. elle change **une valeur** ou insère **une ligne**, et rien d'autre : les autres octets du
   fichier ne bougent pas -- ni l'horodatage de la ligne 1, ni `date_modification`, ni
   `dernier_id` ;
2. elle écrit un **fichier temporaire** à côté du masque, le relit, le valide et le compare au
   masque d'avant ; une **erreur de structure nouvelle** (`DHSI07`, `DHSI08`, `DHSI12`), un
   **écart neuf à la forme du standard** (`DHSI11`) ou un **constat en delta** (`DHSI01` à
   `DHSI03`, `DHSI09`, `DHSI13`) **annule l'écriture** : le temporaire est
   supprimé, le masque est intact, la sortie dit pourquoi (`success: false`, code 1) ;
3. sinon elle sauvegarde le masque en `<masque>.devkit.bak` (fichier caché, remplacé à chaque
   écriture), remplace le masque par le temporaire, et **relit** le fichier écrit octet pour octet
   (`relecture.conforme`) ;
4. `--dry-run` fait les contrôles sans rien écrire.

Toujours refusé : un compagnon `<nom>_base.dhsi` (la copie du standard d'une surcharge) ; le code
(`[diva]` / `[diva_base]`), qui se modifie avec `patch_file.py` du skill `writing-diva-files`.

Le script **n'écrit rien de ce que l'éditeur Xwin recalcule peut-être** (boîte d'un texte riche,
position des objets d'une colonne) : ce n'est pas connu. Après une modification, ouvrir le masque
dans Xwin et le compiler (skill `compiling-diva-projects`).

### Exemple : réattacher un texte riche à sa colonne

Un texte riche posé dans la colonne 326 d'un tableau (abscisse 80, colonne de 74 à 393) mais
rattaché à la colonne 325 (de 2 à 73) :

```
py manipulating-dhsi-screens/scripts/dhsi_modify.py --path <m.dhsi> --action rattacher-colonne --id 331 --colonne 326 --dry-run
py manipulating-dhsi-screens/scripts/dhsi_modify.py --path <m.dhsi> --action rattacher-colonne --id 331 --colonne 326
```

Avant : l'objet est hors de sa colonne (comparé à un masque où il l'était déjà, il sort en
`DHSI06`). Après : l'objet est dans sa colonne, aucun constat ; seule la ligne `id_colonne_xmi=`
a changé. Le rattacher à une colonne où
il n'est pas (`--colonne 325` depuis la 326) sortirait `DHSI03` et serait annulé.
