# Tests du skill managing-diva-dictionaries

Suites executables, **sans poste Divalto** : chaque cas fabrique ses dictionnaires `.dhsd`
en ISO-8859-1 + CRLF dans un repertoire temporaire, puis lance le script du skill dessus.

```
py managing-diva-dictionaries/tests/run_all.py
```

A lancer apres **toute** modification des scripts couverts.

---

## test_compare_dhsd_versions.py

Couvre `scripts/compare_dhsd_versions.py` -- « quelles tables ont change de taille entre
deux versions, donc quel specifique recompiler » (RETEX #110).

### Pourquoi ces tests

La question a une **fausse reponse evidente** : comparer le nombre de champs. Elle se
trompe dans les deux sens, et c'est mesure :

- **faux positifs** : 129 tables gagnent des champs a taille constante, l'editeur
  consommant sa reserve `Filler` -- un controle par comptage les signalerait a tort ;
- **faux negatifs** : 7 des 16 tables qui changent de taille sur un pas de Service Pack
  le font a nombre de champs **identique** -- un controle par comptage les manquerait,
  et ce sont exactement celles qui obligent a recompiler.

Les cas 1 et 2 verrouillent ces deux sens. Le cas 1 verifie explicitement que son propre
fixture a un nombre de champs constant : sans cela il ne prouverait rien.

### Le cas 5 est un temoin, pas un test de comportement

La capacite d'un container `U<NomTable>` **n'est pas** sur sa ligne de placement
`[CHAMPS]`, ou la 6e position vaut toujours 0 -- contrairement au `Filler`, qui y porte
bien sa taille. Elle vit dans la `Nature=` de sa declaration `[CHAMP]` globale.

La premiere version du script lisait la 6e position : elle comparait donc des zeros et
concluait « aucun container modifie » sur n'importe quelle paire de fichiers. Le cas 5
**re-implemente cette lecture fautive** et verifie qu'elle ne voit rien la ou la lecture
correcte voit une reduction de 1501 a 1000 octets. C'est ce qui garantit que les cas 4, 6,
7 et 8 discriminent reellement.

### Ce que les cas ont fait tomber

| Cas | Defaut attrape |
|-----|----------------|
| **17** | La comparaison portait sur le couple `(nom, capacite)`. Un simple changement de casse du nom (`UArt` -> `UART`) etait donc rapporte comme un changement -- avec le libelle absurde « capacite augmentee 1500 -> 1500 octets ». Corrige : on compare la **presence** et la **capacite**, jamais le nom. |
| **5** | Le temoin lui-meme, ecrit trop large, ramassait la ligne `Nom=UArt,...` du bloc `[CHAMP]` global (3 champs) en plus de la ligne de placement (8 champs). Cadre sur `[CHAMPS]`. |

### Table des cas

| # | Ce qui est verifie |
|---|--------------------|
| 1 | `Taille=` change a nombre de champs constant -> `incompatibles`, exit 1 |
| 2 | champs ajoutes a `Taille=` constante -> `compatibles_nb_champs_change`, exit 0 |
| 3 | `Filler` consomme sans ajout de champ -> **aucun constat** (transparent pour l'integrateur) |
| 4 | container `U` reduit -> `REDUITE` + « a remonter a Divalto » |
| 5 | temoin de la lecture fautive en 6e position |
| 6 | container `U` agrandi -> signale, **non** qualifie anomalie |
| 7 | container `U` disparu -> anomalie (perte du point d'ancrage) |
| 8 | container `U` apparu -> « sans risque » |
| 9 | tables ajoutees / supprimees |
| 10 | dictionnaires identiques -> exit 0, rien a signaler |
| 11 | fichier introuvable -> exit 2 + message sur stderr |
| 12 | `--only-incompatible` vide les listes annexes, garde `incompatibles` |
| 13 | `--format text` porte le message actionnable et la note `Filler` |
| 14 | lecture ISO-8859-1 : un libelle accentue ne fait pas deriver l'analyse |
| 15 | casse du nom de table : `Art` et `ART` sont la meme table |
| 16 | capacite `U` indeterminable -> le script le **dit** au lieu de comparer des `None` |
| 17 | casse du nom de container a capacite egale -> **aucun** faux constat |
| 18 | nombre de champs qui **baisse** a `Taille=` constante -> `compatibles_nb_champs_change`, jamais dit « ajoute » (cle JSON, resume, sortie texte) ; la categorie s'appelait « champs ajoutes » et contenait des tables dont le compte baisse |


---

## test_options_table_specifique.py

Couvre les options de **table specifique integrateur** dans `generate_dhsd_block.py`,
`validate_dhsd.py` et `insert_dhsd_blocks.py` (RETEX #207 / #245).

### Pourquoi ces tests

Les trois defauts avaient le meme effet : le partenaire ne pouvait **pas passer** par
l'outil et a genere son `blocs.json` a la main.

| Defaut | Ce que faisait le code |
|--------|------------------------|
| **#245** | Toutes les lignes `Version=` portaient `"Claude"` -- alors que le script voisin `generate_surcharge_field.py` exigeait deja `--user`. Tracabilite rompue. |
| **#207** -- champs imposes | `u_field_size=0` ne desactivait rien : le script **refusait de tourner** (`Nature invalide pour le champ 'U...': 0`). Les champs d'audit et le container U etaient inconditionnels. |
| **#207** -- base existante | L'insertion echouait sur `Base 'X' existe deja`, sans dire quoi faire. |

### Le cas 12 est un temoin

Une table propre a l'integrateur sans container U est valide (#430) : la zone U n'est plus
controlee. Le cas 11 le verifie sur des blocs et sur un fichier ; le cas 12 decale une position
des memes blocs et exige une **erreur** de position. Sans lui, on ne saurait pas si le validateur
des blocs a simplement ete desarme.

### Ce que la suite a fait tomber

| Cas | Defaut attrape |
|-----|----------------|
| **19** | Ecrit d'abord avec des blocs referencant une autre base, il declenchait le controle de coherence au lieu du controle d'existence -- il ne testait donc pas ce qu'il annoncait (doublon du cas 20). Recadre. |
| **21** | La verification d'encodage etait **creuse** (`assert utf8 or True`). Le fixture porte maintenant un libelle accentue, et le cas exige que l'octet ISO-8859-1 survive **et** que le fichier ne decode pas en UTF-8. |

### Ce que les cas verrouillent, par theme

**Identite du developpeur (#245)** -- cas 1 a 5 : refus sans `--user` ; propagation dans
**toutes** les lignes `Version=` (champ, table, base, index) et disparition de `"Claude"` ;
refus de la virgule (elle casserait la ligne) ; refus au-dela de 20 caracteres, **sans
troncature silencieuse** ; priorite du CLI sur la cle `creator` du JSON.

**Champs standard (#207)** -- cas 6 a 10 : pas de container U par defaut, ni declaration
`[CHAMP]` ni ligne de placement ; `--u-field-size 500` en ajoute un ; `--no-audit` retire
les 4 champs d'audit ; **`Ce1` toujours genere** avec sa ligne `CE=`, y compris avec toutes
les options desactivantes -- decision assumee : une table peut exister sans discriminateur,
mais en prevoir un fait partie des bonnes pratiques ; positions contigues et `Taille=`
coherente dans les **4** combinaisons d'options.

**Zone U (#430)** -- cas 11 a 13 : une table sans container U est valide, en blocs comme en
fichier, sans aucun constat ; un decalage de position reste une erreur ; `--migration` et
`--no-u-field` sont acceptes sans effet.

**Base existante (#207)** -- cas 14 a 23 : l'erreur `existe deja` **nomme desormais
l'option** a utiliser ; `--attach-to-base` rattache la table **sans** creer de bloc
`[BASE]` ; rang alphabetique respecte au milieu comme en fin de liste (convention mesuree
sur 10 bases multi-tables reelles) ; table deja rattachee, base introuvable et incoherence
base/index refusees **avec fichier inchange, prouve par empreinte** ; encodage
ISO-8859-1 + CRLF preserve ; la validation post-insertion d'une table sans container U est propre ;
et une base **nouvelle** continue de fonctionner (non-regression).

**Ecriture sure** -- cas 24 : un caractere hors ISO-8859-1 dans un bloc est refuse **avant**
l'ouverture du dictionnaire (exit 2), qui reste intact, prouve par empreinte. Ouvrir d'abord
le vidait.

### Verification de discrimination

Jouee contre la version anterieure des trois scripts (`git show HEAD:...`, mise en place,
puis restauration prouvee par empreinte), la suite tombe sur **23 cas sur 23**. Le cas 24,
ajoute ensuite, tombe contre `HEAD` (2026-09-30), ou les 23 autres passent. La suite
`test_compare_dhsd_versions.py` passe **17/17 dans les deux sens** : le correctif ne touche pas
a la comparaison de versions.


---

## test_coherence_doc.py

Invariants entre la **documentation** du skill et son **code**.

### Pourquoi cette suite

Ce correctif est purement documentaire, et **une documentation ne tombe pas en erreur : elle
derive en silence**. Un lecteur ne peut pas savoir qu'une affirmation est devenue fausse.

La lecon vient d'un autre skill, ou une regle de lint avait ete **declaree au catalogue,
documentee dans une page de reference, et n'avait jamais eu d'implementation**. Une regle
annoncee qui ne s'execute pas est pire qu'une regle absente : un agent croit disposer d'un
controle qu'il n'a pas, et ne verifie donc pas a la main.

### Ce que la suite a fait tomber, des sa premiere execution

| Cas | Trouvaille |
|-----|-----------|
| **4** | **Deux regles fantomes.** `DICT10` (« Valeur CE dans CLE incoherente ») n'existe que dans une docstring -- aucun code. `DICT11` (« Prefixe base ») a bien une boucle dans `validate_dhsd.py`, mais elle se termine sur un `pass` commente « Verification complexe, on laisse en warning simple » : **rien n'est remonte**. Les deux etaient documentees comme actives, l'une en `error`. Elles sont desormais marquees **non implementee** dans la page de reference, et gelees dans `DETTE`. |
| **5** | La nouvelle page de reference n'etait pas au catalogue de `discovering-skills`, donc **invisible**. C'est exactement la derive qui avait laisse **trois** pages hors catalogue pendant longtemps. |

### Une erreur de la suite elle-meme, corrigee

Le cas 4 a d'abord accuse `DICT12` et `DICT13` d'etre fantomes. **C'etait faux** : elles sont bien
implementees, mais en **garde-fous pre-generation** dans `generate_dhsd_block.py`
(`validate_ce_value`, controle de la lettre cle) et non dans `validate_dhsd.py` -- que le
test etait seul a scanner. Le test regarde maintenant les **deux** fichiers, et les deux
garde-fous portent un marqueur `Regle DICT12` / `Regle DICT13` lisible par machine.

C'est le meme piege que celui qu'on cherche a eviter : une affirmation plausible, non
verifiee. Ici c'est l'outil de verification qui s'est trompe.

### Table des cas

| # | Invariant | Ce qu'il empeche |
|---|-----------|------------------|
| 1 | Les 5 lignes documentees obligatoires (`Version`, `Nom`, `Gel`, `Nature`, `Flags`) sont celles que le generateur emet, et **pas** de `DateM` | Que la page enumere une liste que le code a cesse de respecter |
| 2 | Toute page `reference/` citee par le SKILL.md existe | Un lien mort vers une page renommee ou supprimee |
| 3 | Aucune page **orpheline** (presente mais jamais citee) | Une page qui ne sera jamais chargee, donc du contenu mort |
| 4 | Toute regle `D-NN` citee par la doc est implementee (validateur **ou** garde-fou pre-generation), hors dette gelee | La regle fantome -- un controle annonce qui n'existe pas |
| 5 | L'inventaire `references` du catalogue == les pages reelles | Une page invisible de `discovering-skills` |
| 6 | Les liens `../../<skill>/SKILL.md` pointent sur des skills existants | Un renvoi inter-skills casse par un renommage |
| 7 | Toute option `--x` citee par `modify_field_nature.py` (docstring, messages) existe dans son analyseur d'arguments | Une option documentee que l'analyseur refuse -- `--tables` l'etait, et un avertissement la citait. Tombe sur l'etat d'avant |

**`DETTE` ne doit jamais s'allonger** pour faire passer le test : soit on implemente la
regle, soit on retire sa mention de la documentation. Le test est la pour bloquer la
troisieme.

### Verification de discrimination

Jouee contre l'etat d'avant le correctif (`git show HEAD:` sur les 4 fichiers touches + retrait de
la nouvelle page + catalogue d'avant, restauration **prouvee par empreinte**), la suite tombe
sur **2 cas sur 6** -- les deux qui portent du contenu neuf (1 et 4), plus le 5 observe en
echec pendant le developpement. Les cas 2, 3 et 6 passent avant comme apres : ce sont des
gardes de non-regression, c'est leur role.

---

## test_nature_decimales.py

La conversion Nature -> taille (`scripts/nature_to_size.py`, et sa copie vendoree
`modifying-diva-entity/scripts/_nature_to_size.py`), sur les formes reellement presentes
au dictionnaire, et la Nature qu'ecrit `generate_surcharge_field.py`.

### Pourquoi ces tests

- La forme `N,D<m>` (quantites, montants : `12,D2`, #554) n'etait reconnue que pour
  `m = 0`. Sa taille est `N` octets : mesure **par positions** sur les dictionnaires du
  standard, citee dans `reference/nature-types.md`.
- Le correctif avait ouvert un trou en sens inverse : `0,D2` et `-3,D2` rendaient 0 et -3
  octets, `12,D99` passait pour 12, `12,D²` levait une exception. Une taille nulle ou
  negative fait chevaucher les positions en aval, sans erreur. Le trou `n <= 0` existait
  deja, avant ce correctif, sur `N,M` et `N,D0`.
- `generate_surcharge_field.py` jugeait la Nature qu'il ECRIT avec sa propre conversion,
  plus tolerante : `12,DX` valait 12 octets, `0,D2` et `0` valaient 0, `D6` valait 6.

### Table des cas

| Cas | Ce qu'il garde |
|---|---|
| 1, 2 | les formes deja traitees (`13,D0`, `6,2`) ne bougent pas |
| 3 | `N,D1` a `N,D9` (et `d` minuscule) rendent `N` octets |
| 4, 4b | le `m` est DIT dans la description, et pour ce qu'il est : des decimales **variables** de type `m`, pas « m decimales » (documentation Divalto) -- `D0` compris |
| 5 | temoin inverse, par la ligne de commande : 21 formes invalides sont refusees **proprement** (exit 1 et « Nature invalide » -- une exception non rattrapee sort aussi en 1) |
| 5b | la meme table, par le **comportement** de chacune des deux copies (aucune exception, `None`) |
| 6 | les deux copies sont identiques octet pour octet |
| 7, 7b, 7c | la page ne reduit plus la forme a `D0`, cite la mesure par positions **dans la section de la regle**, et ne classe plus la famille en « BCD packed » (non mesure) |
| 8, 8b | `generate_surcharge_field.py` refuse, pour la Nature qu'il ecrit, les formes que le convertisseur refuse ; temoin : une Nature valide passe |

Les exemples a deux chiffres apres le `D` sont `D25` et `D99`, pas la plage des anciens codes
de regle du skill : le cas 4 de `test_codes_regles.py` y verrait un reste de l'ancienne
numerotation. La forme `D` suivie de 10 est rejouee par la suite de `modifying-diva-entity`.

### Verification de discrimination

Rejouee contre l'etat d'avant le correctif, la suite tombe sur les cas 5 (11 formes sur les 15
que comptait alors la table), 5b (les deux copies), 7, 7b, 7c et 8. Contre HEAD, sur les cas 3
et 4 (la forme `D<m>` y etait refusee), 5 (9 des 21 formes, que HEAD acceptait : les 5 formes
`N,M` ou `N,D0` de taille nulle ou negative et les decimales negatives, plus `٢٠`, `２０`,
`1_2` et `+20` -- recompte du 2026-09-30), 5b, 7, 7b, 7c et 8. Les temoins 1, 2, 4b, 6 et 8b
passent des deux cotes. Chaque regle a ete mutee une a une sur une copie (garde `n <= 0` retiree,
plusieurs chiffres apres le `D`, `\d` au lieu de `[0-9]`, copie vendoree seule revenue,
mesure retiree de la page ou deplacee hors de sa section, « BCD packed » ou « Uniquement
`D0` » revenus, Nature ecrite jugee par l'ancienne conversion) : chaque mutation tombe sur
son cas.

---

## test_page_dhsd_surcharge_synchro.py

Garde la page `reference/dhsd-surcharge-pattern.md` (section « Verification synchroauto »)
sur ce qu'une synchro permet de conclure. Un compte de colonnes inchange n'a pas pour
premiere cause « le merge surcharge/standard a echoue » : la synchro peut etre partie sur un
autre environnement Harmony, donc une autre base (fausse piste rapportee par #1039).

8 cas, tous sur le texte de la page : elle ne renvoie plus lire le **script** d'audit (qui ne
porte ni la base ni les erreurs SQL) mais le **journal** et la preuve en base ; la base ou
l'environnement actif vient **avant** le merge dans la liste des causes ; aucune frequence de
cause n'est donnee pour acquise ; le piege `NomOdbc` est dit **a sa place** ; la condition de la
fiche parametre (valide, numero de version renseigne) est citee comme cause, avec la page de la
documentation Divalto qui la porte (Xlan SQL, « Synchronisation du schema de la base »,
« Description »), sans « non verifie ». Ils tombent sur la page d'avant (7 cas sur 8) et sous
chaque retour de la fausse piste.

---

## test_table_de_surcharge.py

Une table propre a l'integrateur, dans un dictionnaire de surcharge (#430) : elle sortait
`valid: false` sur une table en production. Noms neutres.

| Cas | Ce qu'il verifie |
|---|---|
| #430 | Discriminant `CE=` de 1 octet, pas de zone U exigee, `Zonei` du socle ; un champ declare seulement dans la base : `non_verifie` sans `--dhsd-standard` (sa declaration, et la position du champ qui le suit), accepte avec. |
| chevauchement | Un champ herite suivi d'un chevauchement : `non_verifie` sans la base, `DICT01` avec -- pas un silence. |
| non verifie | `modify_field_nature.py` sur une surcharge rend le `non_verifie` du validateur dans `validation[]`. |
| temoin | Hors surcharge, un champ non declare reste `DICT04` et un chevauchement `DICT01`. |

---

## test_dict16_dictionnaire_propre.py

DICT16 sur le dictionnaire **propre** de l'integrateur (#656) : un homonyme plus court qu'un
champ standard est le debut d'une recopie qui perd la valeur. Noms neutres.

| Cas | Ce qu'il verifie |
|---|---|
| #656 | `EnrNo 4,0` homonyme du standard `14,0` : DICT16, qui le dit plus court -- pas « option C interdite », le message de la surcharge. |
| decision | Sur un dictionnaire propre, c'est un **avertissement** : le rapport reste `valid`. |
| | Le message dit le risque de la recopie, et ce qui le voit a l'affectation (S13 du linter). |
| | Un homonyme de meme Nature et un champ neuf (option B) : muets. |
| | Gel seul different (`Mt`) : muet -- il ne change aucune valeur. |
| | Homonyme plus long (`Code 30`, standard `20`) : muet -- il recoit le standard sans perte. |
| | Decimales variables (`Qte 8,D2`, standard `12,D2`) : ne se compare pas. |
| | Alphanumerique face a un numerique (`Ref 4`, standard `8,0`) : ne se compare pas. |
| | La virgule occupe une position (page « Natures ») : `Vol 10,2` face a `10,0` (7 chiffres entiers sur 10) et `Cpt 10,2` face a `8,0` (7 contre 8) sont plus courts ; `Mnt 7,0` face a `10,2` (7 contre 7) ne l'est pas. |
| | Constats exacts : `Cpt`, `EnrNo` et `Vol`. |
| temoin | Sur une **surcharge**, la meme redeclaration reste une erreur (option C). |
| | Une surcharge se reconnait a son en-tete, qui porte le nom du standard : au nom du fichier standard (autre repertoire), ou avec un en-tete apres 40 lignes, elle reste une erreur ; un dictionnaire propre renomme reste un avertissement. |

Chaque dictionnaire de test porte un `[CHAMPR]`, comme les 27 du standard : ce bloc ne marque pas
une surcharge.

Le code d'avant signalait deja tout homonyme aux attributs differents quand on lui donnait
`--dhsd-standard`, mais en erreur et avec le message de la surcharge : **10 cas sur 16** tombent
sur HEAD. Passent avant comme apres : l'homonyme identique et le champ neuf, `Vol` et `Cpt` (que
le code d'avant signalait deja, en erreur), et les trois surcharges.
Comparer Gel et Flags sur un dictionnaire propre donnait 3 873 constats sur 26 dictionnaires du
standard confrontes a `gtfdd.dhsd`, contre 138 homonymes plus courts : c'est ce qui a fixe la
regle sur la seule Nature.

---

## test_filet_ecritures.py

Un filet sous chaque ecriture de dictionnaire (#910) : `generate_surcharge_field.py --append-to`
reecrivait la surcharge sans sauvegarde ni apercu. Regle commune aux scripts qui reecrivent un
dictionnaire : `<fichier>.devkit.bak`, remplacee a chaque ecriture, la copie `<fichier>.bak` du
collaborateur jamais touchee, sauvegarde impossible = rien ecrit. Noms neutres.

| Cas | Ce qu'il verifie |
|---|---|
| #910 | `--append-to` sauvegarde l'etat d'avant, dans une sauvegarde cachee ; `--dry-run` (en ajout comme en creation) n'ecrit rien et rend l'offset et la place restante de l'ecriture (41 octets libres, comme le partenaire) ; il refuse d'avance le champ de Nature 50. |
| decision | La sauvegarde porte l'etat d'avant la DERNIERE ecriture (`backup_replaced`) ; la copie `.bak` du collaborateur reste intacte ; `--no-backup` ; sauvegarde impossible : refus, surcharge intacte. |
| regle commune | `insert_dhsd_blocks.py` et `modify_field_nature.py` : `.devkit.bak`, copie `.bak` intacte. |
| defaut ancien | Les deux memes, sauvegarde impossible : refus propre (code 2, sans trace de pile), fichier intact. |
| | Dictionnaire en lecture seule, avec ou sans `--no-backup` : refus propre, ni ecriture ni sauvegarde. |
| defaut ancien | Un dictionnaire cache reste cache apres l'ecriture (l'ecriture atomique met un fichier neuf en place). |

---

## test_ajout_index.py

Ajouter un index a une table existante (#993) avec `add_index.py`, et la regle `DICT17` du
validateur. Fichier a deux tables, index de A a R sauf O ; `Dos` y vaut 3 octets, pour qu'une
taille codee en dur se voie. Noms neutres.

| Cas | Ce qu'il verifie |
|---|---|
| #993 | Bloc `[INDEX]` a la fin du groupe de son fichier, ligne `[INDEXL]` au rang du fichier, positions de la cle d'apres les `Nature=` ; rien d'autre ne change ; la table reste valide. Un fichier sans index : rang alphabetique. Un champ sans `Nature=` : taille par le champ suivant ou la `Taille=`. |
| #993 | `DICT17` : un index sans ligne `[INDEXL]`, et une ligne sans index, sont des erreurs -- dans un dictionnaire de surcharge aussi ; une ligne qui cite l'`Alias=` au lieu du `Nom=` aussi, et le message le dit ; un dictionnaire sain ne leve rien. |
| decision | Index nomme : lettre a blanc + `Alias=` (`--key-name`). `DateMIndex` du fichier mis a jour (ajoute s'il manquait). |
| decision | Type : `1` par defaut, condition = identifiant de la table (`,1,032` sans identifiant) ; condition d'egalite : `1`, ou `4` sur demande ; autre operateur, types `2`/`3`/`5`, `4` sans condition : refus, fichier intact. |
| filet | `.devkit.bak`, copie `.bak` intacte ; `--dry-run` n'ecrit rien ; un refus d'encodage ne laisse pas de sauvegarde ; sauvegarde impossible ou lecture seule : refus en JSON, rien ecrit. |
| | `DateM` en FILETIME du jour, 16 hexa majuscules ; `Version=` a 5 valeurs, login sur 20. |
| refus | Nom deja pris dans le fichier, champ absent (ou de structure, ou d'une table inseree : le message le dit), table rattachee a aucun fichier, table du standard (surcharge). Table dans deux fichiers : `--base` exige, fichiers nommes comme le dictionnaire. |

---

## test_identifiant_fichier.py

Deux tables d'un meme fichier ne portent jamais le meme identifiant `CE=` (#751). Noms neutres.

| Cas | Ce qu'il verifie |
|---|---|
| #751 | La table complementaire avec l'identifiant de la principale : rattachement refuse, rien ecrit, le message nomme la table et la valeur. |
| decision | Une valeur libre est acceptee ; la meme valeur dans un AUTRE fichier aussi. |
| | Une valeur sur trois chiffres (`CeBin,002`) est comparee en entier : `002` et `003` different. L'identifiant espace (`CE=Ce1, `) est lu ; une espace de fin ne fait pas une autre valeur. |
| decision prudente | La casse ne fait pas une autre valeur : `A` pris, `a` refuse. |
| decision | Rattacher a un fichier du standard (`[BASEU]`) : refus qui dit pourquoi -- une table specifique va dans un fichier specifique. |

---

## test_generateur_datem_lettre.py

Deux defauts anciens du generateur de blocs (#993).

| Cas | Ce qu'il verifie |
|---|---|
| defaut ancien | `DateM` et `DateMIndex` : l'heure de generation en FILETIME, 16 chiffres hexa majuscules -- ils etaient aleatoires, en minuscules. |
| defaut ancien | Lettre cle : jamais un chiffre, la minuscule gardee (`A` differe de `a`). |
| defaut ancien | DICT12 : un discriminant que le generateur n'ecrit pas (`CeBin`, que son propre message conseillait) est refuse, avec `200` comme avec `A`, et rien n'est ecrit -- il sortait `CE=Ce1,200`, exit 0. |
| defaut ancien | DICT12 : `discriminator` a `null` vaut `Ce1` -- `200` reste refuse ; il sautait le controle. |
| temoin | `Ce1` + `A`, explicite ou absent : exit 0, `CE=Ce1,A` dans la table et `Ce1,2,A` dans la ligne `CLE=` de l'index. |

Les deux cas DICT12 tombent sur l'etat d'avant.

---

## test_champ_ancre_taille_inconnue.py

`generate_surcharge_field.py --append-to` place le champ ajoute apres le dernier champ deja ancre
dans la zone `U<Table>`. Un champ ancre de taille inconnue comptait 0 octet : le champ ajoute etait
pose par-dessus lui, `status: ok`.

| Cas | Ce qu'il verifie |
|---|---|
| temoin | Second champ de Nature connue (8 octets en 21) : le champ ajoute part en 29. |
| defaut ancien | Nature non reconnue (`DM`) : refus (exit 2), surcharge intacte, aucune sauvegarde. |
| defaut ancien | Champ ancre sans declaration `[CHAMP]`, ni dans la surcharge ni dans le standard : refus, `--dry-run` compris. |
| defaut ancien | Champ ancre declare seulement au standard (reutilise tel quel) : sa Nature standard compte (10 octets en 21 -> 31), pas de refus. |
| defaut ancien | Offset illisible sur la ligne `[CHAMPL]` : refus -- la ligne etait ignoree. |

Les quatre derniers tombent sur l'etat d'avant.

---

## test_fenetres_unions.py

Les positions d'une table a fenetre `TableInsere=` ou a union `[UNION]` (`validate_dhsd.py --path --table`).
Mesure sur les 27 dictionnaires du standard X.13 : 35 tables valides sortaient invalides (30 a fenetre,
5 a union) ; apres, 0 erreur sur les 3 411 tables et rapports identiques sur les 2 772 autres.

| Cas | Ce qu'il verifie |
|---|---|
| defaut ancien | Un champ avant une fenetre : la fenetre occupe sa longueur, pas de DICT02. |
| defaut ancien | Une union : membres superposes sans DICT01, l'union occupe `TailleUnion`. |
| temoin | Un vrai trou apres une fenetre reste un DICT02 qui nomme la fenetre ; apres une fenetre en tete de table aussi (avant : non compare). |
| temoin | Un champ mal place apres une union reste un DICT02 ou un DICT01. |
| temoin | Un membre d'union sans declaration reste un DICT04. |
| | Union sans `TailleUnion=` ou sans `[/UNION]`, fenetre a position illisible : dites dans `non_verifie`, sans exception. |
| defaut ancien | Une table sans `[CHAMPS]` (3 au standard X.13 : `NoteTexte`, `Xml`, `Xqe`) ne prend ni le `[CHAMPS]` ni la `Taille=` de la table qui la suit ; celle-ci garde son propre constat. |

Les huit tombent sur l'etat d'avant (les temoins aussi : l'etat d'avant y ajoutait de faux DICT01/DICT02).

---

## test_inventorier_surcharge.py

Quelles tables standard un dictionnaire de surcharge etend-il (#906). Noms neutres.

| Cas | Ce qu'il verifie |
|---|---|
| #906 | La recherche sur `[TABLE]` voit une table ; l'inventaire rend les trois `[TABLEU]`, les champs de leur zone `U<Table>` avec leur decalage, la `[TABLEU]` sans champ, le record logique a part ; `SKILL.md` et la page des surcharges le citent. |
| defaut ancien | DICT15 (`validate_dhsd.py`) : un record `U...` que la surcharge declare n'est pas une zone ; une vraie zone sans table standard reste une erreur. |
| | L'inventaire range ce record a part, et signale une zone `U` remplie sans `[TABLEU]` ; une zone dont la casse differe de la table (`GTZZ` / `UGtZz`, forme reelle) est rattachee et nommee comme dans le fichier ; un second `[CHAMPR]` est rendu a part. |
| | Un dictionnaire de base n'est pas une surcharge ; un fichier sans `[Dictionnaire]` ou absent sort en 2. |

---

## test_colonne_sql.py

Champ reel ou groupe : ce qui a une colonne SQL (#637), dans `reference/dhsd-5-zones.md`.

| Cas | Ce qu'il verifie |
|---|---|
| #637 | Chaque dictionnaire fictif de la page, lu par la regle (4e drapeau effectif, descente dans `[CHAMPR]` sous tout niveau), donne exactement les colonnes que la page annonce. |
| essai de synchro | Un groupe a `n` dont les sous-champs sont a `n` : la page porte l'exemple de l'essai, et la regle donne le groupe ET ses sous-champs ; « jamais les deux » est retire ; la documentation est citee par le titre de sa page, l'essai pour un seul niveau de composition. |
| decision | La page dit que le 4e drapeau est la case « Masque pour SQL » ; dans son `[PROPLOC]`, le `Flags=` precede le `Nom=`, `i` = herite. |
| defaut ancien | Aucune page ne donne `NomOdbc=` pour le nom de la colonne SQL ; la ligne `Full` de la taxonomie dit groupe et 4e drapeau. |

---

## test_groupes_audit.py

Les groupes de champs d'audit (#754). Mesure sur les 27 dictionnaires du standard X.13 : `UserTrace`
dans 687 tables, `UserInfoCommun` dans 150, `Zonei` dans aucune.

| Cas | Ce qu'il verifie |
|---|---|
| defaut ancien | Aucun fichier livre ne dit `UserTrace` absent, obsolete ou a retirer (quatre le disaient) ; la garde est eprouvee sur les trois formes du defaut. |
| #754 | Le `SKILL.md` dit que `UserTrace` et `UserInfoCommun` sont des groupes presents au standard, dont les champs d'audit se cherchent en `[CHAMPR]` / `[CHAMPL]`. |
| defaut ancien | Le gabarit `[CHAMPS]` de `reference/dhsd-5-zones.md` pose les champs d'audit du generateur, dans son ordre (`UserCrDh`, `UserMoDh`, pas `UserTrace`). |
| defaut ancien | `Zonei` n'est plus presente comme le groupe du socle (page DICT04, `SKILL.md`, commentaire du validateur) : les trois disent seulement qu'il n'existe pas au standard X.13, ou le groupe d'audit s'appelle `UserInfoCommun`, sans le qualifier davantage ; `UserTrace` et `Zonei` restent exemptes de declaration. |
| temoin | DICT04 ne leve rien sur une table qui emploie `UserInfoCommun` declare dans le fichier. Vrai avant comme apres : il garde la mesure qui a evite de toucher au code. |

Les quatre premiers tombent sur l'etat d'avant.

---

## test_retrouver_structure.py

#606 : `grep -n "^nom=xz,"` ne trouve pas `Nom=Xz,...` ; la copie des dictionnaires de la synchronisation SQL a
ete lue a la place du dictionnaire de l'implicite.

| Cas | Ce qu'il garde |
|-----|----------------|
| 1 | la commande `grep` que la section documente, EXECUTEE sur un mini-dictionnaire fabrique (ISO-8859-1 + CRLF) avec le nom en minuscules, trouve `Nom=Xz,` sous son `[TABLE]` |
| 2 | la table du sens d'une ligne `Nom=` : `[TABLE]`, `[CHAMPS]`, `[TABLES]`, `[CHAMPR]`, lue selon la section au-dessus |
| 3 | decision : lire le dictionnaire de l'implicite, jamais la copie de la synchronisation (structures memoire absentes, copie possiblement perimee) |
| 4 | la ligne des references du `SKILL.md` mene a la section |

Les quatre tombent sur l'etat d'avant.

---

## test_taxonomie_fk.py

#957 : la taxonomie « suffixe -> cible FK -> zoom -> module » de `suggest_nature.py` donnait un zoom ou un
module faux pour cinq suffixes, et trois pages en portaient des copies divergentes.

| Cas | Ce qu'il garde |
|-----|----------------|
| 1 | les donnees : `Cpt`, `Col`, `Axe` sans zoom (le standard en a plusieurs) ; modules `cctmchkc3`, `cctmchkc5`, `cctmchkc4` et `pvtmchkpar` ; `Cpostal` sans fonction de libelle |
| 2 | decision (une seule source) : l'extrait de `reference/taxonomie-suffixes.md` dit ce que dit le script |
| 3 | decision : ni le `SKILL.md` ni `binding-zoom-to-field/reference/fk-pattern.md` ne recopient la table |
| 4 | `fk-pattern.md` libelle T014 et T027 comme le dictionnaire |
| 5 | decision (lire le standard du client) : les consommateurs de la cible FK -- generateurs de Module Check de `binding-zoom-to-field` et `generating-objet-metier`, regle Z15 de `linting-diva-code` -- ne portent plus aucune table de cibles (lu par `ast` : ni les noms retires, ni un litteral a trois chaines de forme cible, une copie renommee comprise) ; les deux generateurs lisent le module comme cette suite (`sans_commentaire`, `mesure_lib_find`, arbres identiques) et de la meme facon l'un que l'autre (`modules_de_controle`, `parametres_find`, `resoudre_cible`) |
| pack | avec `DIVA_PACK_SOURCES` : chaque module existe en source et porte ses fonctions, chaque zoom est une constante d'`a5tczoom.dhsp`, et chaque constante de zoom que la page cite y existe sous ce nom et ce numero ; les fonctions que `fk-pattern.md` section 3 dit appelees par le pattern sont publiques dans le module de ses cibles ; les deux generateurs, lances avec `--search-dir` sur le pack pour les cibles de la taxonomie et `C3REV`, `CETS`, `ACTIONREL`, `ART`, `C6`, `ALOGRP1` (Find_ sans parametre `context`), ecrivent le module qui definit `Find_<cible>` (celui de la taxonomie pour ses cibles), les appels que ce module permet (`context=true` seulement si l'en-tete lu de la Find_ porte ce parametre), et les avertissements libelle / arite / module absent que `mesure_lib_find` annonce, ni plus ni moins. Avec `DIVA_PACK_FICHIERS` en plus : chaque zoom designe la table annoncee, et les libelles de `fk-pattern.md` sont ceux du dictionnaire. Sans ces variables ils ne sont pas joues, et la sortie le dit |

Le cas 5 et le cas pack des generateurs tombent sur l'etat d'avant les tables retirees (tables presentes ; `--search-dir` inconnu des generateurs).

## test_ecriture_sure.py

Un caractere impossible a encoder en ISO-8859-1 ne vide jamais le dictionnaire. Les scripts
ouvraient le fichier en ecriture avant d'encoder : `open(path, "w")` tronquait a 0 octet
(`modify_field_nature.py`, `generate_surcharge_field.py --append-to`).

| # | Ce qui est verifie |
|---|--------------------|
| 0 | temoin : l'enchainement reel du skill (`--output` puis `--append-to`) atteint bien l'ecriture |
| 1, 2 | le `.dhsd` reste intact, octet pour octet |
| 1b, 2b | le message nomme le caractere et dit que le fichier est intact |
| 1c, 1d | aucun `.bak` pour une ecriture qui n'a pas lieu ; intact aussi avec `--no-backup` |
| 3, 3b | ecriture atomique : ni fichier a moitie ecrit, ni temporaire abandonne |
| 4 | aucun script du skill n'ouvre un fichier en ecriture hors de `_ecriture_sure.py` |

## test_pas_de_verdict.py

`validate_dhsd.py` rend 2 quand il n'a rien verifie (fichier introuvable ou illisible, erreur
d'utilisation), et non 1, le code d'un dictionnaire invalide. Contrat : 0 = valide, 1 = invalide,
2 = pas de verdict.

---

## Convention

- Les dictionnaires de test sont ecrits en **ISO-8859-1 + CRLF**, comme de vrais fichiers
  DIVA -- pas en UTF-8.
- Aucun chemin absolu, aucune reference a une arborescence de sources ni a une version
  d'ERP : tout se passe dans un `tempfile.mkdtemp()` nettoye en `finally`.
- Les cas lisent la sortie **JSON** du script et, pour le cas 13, sa sortie **texte**.
- Les codes retour font partie du contrat teste (0 / 1 / 2) : le script est concu pour
  servir de garde-fou dans un script d'integration.
