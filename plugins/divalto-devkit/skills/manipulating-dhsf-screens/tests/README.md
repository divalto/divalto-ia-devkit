# Tests du skill manipulating-dhsf-screens

```
py manipulating-dhsf-screens/tests/run_all.py
```

Aucun poste Divalto requis (ni xwin7, ni base, ni DLL ISAM, ni pack livre). Les cas lancent ou importent
les scripts du skill sur des masques fabriques ou sur les gabarits de `templates/`, et confrontent les pages
a ce que font ces scripts. Ils lisent aussi le reste du plugin : `patch_file.py` et `write_file.py` du skill
`writing-diva-files` (lances), `lint_diva.py` de `linting-diva-code` (lu), des pages de skills voisins et
`instructions/CATALOG.md`.

`run_all.py` donne a chaque suite un temporaire propre (`TEMP`, `TMP`, `TMPDIR`) et tombe, en nommant la
suite, sur tout ce qu'elle y laisse. Mesure du 2026-10-22 : aucune des 17 suites n'y laisse rien ; un
dossier `dhsf_*` dont le nettoyage aurait saute (cas 9 et 13 de `test_grammaire_verifiee.py`) laissait
pourtant la suite seule au vert.

---

## test_surcharge_presomption.py

`is_dhsf_filename.py` ne recoit qu'un **nom de fichier** -- il n'ouvre rien. Le signe
d'une surcharge est dans le fichier : `surcharge=oui` dans `[masque]`, qu'ecrit
`surcharge_mask.py` et qu'**aucun des 2438 masques** du standard X.13 ne porte (mesure :
ni `surcharge=`, ni `date_modif_base=`, ni `niveau_surcharge=`), ou le compagnon
`<nom>_base.dhsf` a cote. Le suffixe `u` du nom est donc le **seul** signal dont ce
script dispose.

La consequence est inevitable : tout nom finissant par la lettre `u` est presume
surcharge, y compris pour des raisons purement lexicales. Les **5 masques du standard
X.13** concernes n'en sont **aucun** :

| Masque | Pourquoi il finit par `u` |
|--------|---------------------------|
| `a5eepersmenu.dhsf` | me**nu** |
| `rceebordereau.dhsf` | bordere**au** |
| `rcembordereau.dhsf` | bordere**au** |
| `rceztreressimu.dhsf` | ressi**mu** |
| `speewebscru.dhsf` | websc**ru** |

**On ne peut pas corriger la deduction ; ce qui se corrige, c'est de cesser de la
presenter comme un fait.** La sortie porte desormais `is_surcharge_base`
(« suffixe du nom de fichier -- PRESOMPTION ») et, quand la presomption est positive,
`is_surcharge_avertissement` qui nomme la mesure, cite les contre-exemples du standard
et dit **comment confirmer** (dans le fichier, `surcharge=oui` dans `[masque]` ou le
compagnon `_base` ; a defaut, emplacement en zone specifique ou en-tete du `.dhps`).

| Groupe de cas | Ce qui est verifie |
|---------------|--------------------|
| Masque ordinaire | `is_surcharge` faux, et la base de la deduction est annoncee **meme quand la reponse est faux** |
| Les 5 faux positifs mesures | `is_surcharge` reste `true` (on ne peut pas faire mieux) **mais** l'avertissement accompagne toujours la reponse |
| Contenu de l'avertissement | il nomme la base, le signe a lire dans le fichier (`surcharge=oui` dans `[masque]`) sans plus le nier, les contre-exemples, et la marche a suivre |
| Vrai nom de surcharge | reste presume surcharge : la deduction garde son utilite |
| Non-regression | la regle universelle du masque (`pos 3 = 'e'`) n'est pas touchee |

**Verification de discrimination** : jouee contre la version anterieure du script, la
suite tombe sur **10 cas** (l'aveu etait absent) et 9 gardes passent dans les deux
versions. Les deux controles du signe (l'avertissement indique `surcharge=oui` dans
`[masque]` et ne nie plus qu'un `.dhsf` en porte un) tombent sur le message d'avant.

## `test_grammaire_verifiee.py` -- grammaire du .dhsf (18 cas)

Deux familles de cas. **doc <-> releve** : les pages citent des chiffres mesures sur le corpus
des masques du standard, `reference/mesures-corpus.json` les porte et les qualifie, un cas
verifie que les deux concordent. **Fonctionnel** : le controle de chaine des pages est execute
sur un masque reellement casse, fabrique depuis le template livre avec le skill.

Ce que les cas gardent :

- **Deux conclusions fausses sont refutees.** `esp_si_zero` est un attribut valide -- il est
  employe **33 576 fois**, dans 2 014 des 2 438 masques. `RTF_NOTE` n'est pas LE style du
  `rich_edit` -- c'est le **4e**, derriere
  `CHAMP_NON_SAISI`, `STD` et `CHAMP_SAISI`. Les cas 3 et 4 gardent la mesure **et** la
  refutation : une conclusion fausse citee pour etre refutee ne doit pas pouvoir revenir sous
  forme de prescription. Le cas 4 controle donc la **phrase**, pas le fichier.
- **Une regle de lint demandee a ete mesuree puis ECARTEE.** 40 % des `[param_tableau]` du
  standard n'ont pas de `col_depl` : l'avertissement reclame produirait 1 113 faux positifs sur
  du code livre. Le cas 6 garde le chiffre qui le refute -- sans lui, une modification
  ulterieure reintroduirait la regle.
- **Ce qu'un partenaire a vecu et que rien ici ne reproduit n'est pas ecrit.** Le tableau
  « fige » sans `col_depl` (#283), ce qu'un `[champ]` ferait d'un `[param_case]` (#254), le lien
  orphelin qui « compile a 0 erreur et meurt a l'ouverture » (#259) : les cas 5, 6, 7 et 9
  refusent qu'ils reviennent, dans la page, le releve et le message de DHSF06.
- **Le skill se contredisait lui-meme.** Trois composants qu'il **documente** -- `cadre`,
  `bitmap_constante`, `bitmap_variable` -- etaient absents de la liste blanche de son propre
  parser : un masque qui en contient etait parse sans les voir. Le cas 8 en fait un
  **invariant** : toute page `composant-*.md` doit avoir son type reconnu.
- **Deux codes etaient emis et decrits nulle part.** `validate_page_chain()` est arrive
  avec ses deux codes, et la table de `SKILL.md` ne couvrait que le layout des groupbox :
  le partenaire pouvait lire un code en sortie sans rien pour le comprendre. Le cas 12
  confronte la table aux emissions **dans les deux sens** -- un code emis sans ligne est
  indocumente, une ligne sans emission est un code qu'on cherchera en vain dans une
  sortie. Il enumere par `ast`, pas par motif : c'est un motif `R[1-5]` qui avait rate
  ces deux codes-la. Ajoute au passage au prefixe `DHSF`, avec sa preuve : les deux
  mutations (les lignes retirees, une ligne inventee) le font tomber, et lui seul.
- **La post-validation ne voyait qu une des deux familles.** `--action validate`
  cumule le layout des groupbox et la chaine des pages ; la post-validation qui suit
  une MODIFICATION n appelait que le premier. Deux verdicts differents sur le meme
  fichier, selon la commande. Le cas 13 verifie la SORTIE d une action modifiante --
  le JSON que l orchestrateur lit -- et que sa forme `{valid, violations, stats}`
  n a pas bouge.

Validation : **11 mutations, 11 discriminantes**, et le rejeu des versions d'avant fait
tomber **11 des 11 cas**. Le cas 5 confronte les 7 729 occurrences au releve : changer le
chiffre le fait tomber.

**Cas 14 a 18 -- quatre fiches de composants recues, et une page fusionnee.** Les fiches
`groupe_radio`, `case_a_cocher`, `multi_choix` et `bouton_graphique` sont arrivees avec leur
grammaire, relevee dans l'editeur xwin, et leurs chiffres. Le workspace n'a pas l'editeur : la
grammaire n'est pas reverifiee, seulement **confrontee au corpus**, et chaque fiche le dit en
tete (cas 18). Les chiffres ont ete remesures sur un pack X.13 (bloc
`composants_a_choix_et_bouton` du releve, cas 14) :

- **Trois fiches sur quatre se retrouvent**, chiffre pour chiffre. Un seul ecart : « STD le
  reste » pour la liste multichoix, alors que STD pese 3 %, derriere ETAT.
- **La quatrieme non.** La fiche du bouton annoncait 1 849 boutons dans 566 masques ; aucun des
  quatre packs X.13 presents ne donne ces chiffres (2 050 a 2 312). Remplaces par la mesure ;
  le cas 15 empeche qu'ils reviennent, le releve garde la trace de la correction.
- **Un ordre d'attributs etait faux** : `wpolice`, annonce apres `wlocal`, le precede dans le
  corpus (cas 16). Tous les autres ordres annonces par les fiches -- sous-blocs et attributs --
  ont ete confrontes paire par paire : aucun contre-exemple.
- **Le modele de la page `rich_edit` recue n'existait pas dans le standard** (`RTF_NOTE` +
  lecture seule + texte dans la donnee, et des `attache_*=non`). Les 28 `RTF_NOTE` du standard
  sont en mode fichier, 26 saisissables ; le corpus n'a aucun `attache_*=non`. La page fusionnee
  porte la forme reelle (cas 17).

Validation : rejoues sur le contenu recu tel quel, les cas 2, 3 et 14 a 18 tombent ; **13
mutations, 13 discriminantes**, chacune sur le cas qui la vise.

> **Style.** Cette suite emploie le decorateur `@cas`, comme celles des autres skills du
> plugin. `test_surcharge_presomption.py` utilise une forme anterieure.

## `test_edition_verifiee.py` -- garde-fous d'edition (13 cas)

Memes deux familles que la suite de grammaire, avec **trois cas fonctionnels** -- les cas 4,
6 et 13 : les correctifs de script sont **executes** sur de vrais fichiers, pas
seulement decrits. Le cas 6 enchaine trois invocations (parse, add-column, re-parse) ;
ce sont bien trois appels, mais **un seul cas**.

> **Le cas 12 garde ce compte-la meme.** Il recalcule sur les fichiers les nombres que ce
> README annonce -- cas par suite, et cas fonctionnels -- et **echoue aussi si la phrase
> qu'il verifie a disparu**, pour ne pas passer par absence de sa cible.

Ce que les cas gardent :

- **Le defaut de #268 avait une cause plus profonde que son symptome.** `compute_max_id`
  ignorait `dernier_id`, que le parser expose pourtant. `action_add_page` ne faisait pas
  mieux avec `dernier_id_page` : il ne l'abaissait pas, mais allouait en dessous (corrige avec
  #781). Le correctif retenu alors : un **plancher** `max(id present, dernier_id)`. La
  detection de `surcharge=oui`, demandee des #268 et ecartee alors, est venue avec #781 : un
  masque abime par l'ancien defaut declarait un compteur sous la plage de la surcharge, et le
  plancher l'y suivait. Le cas 6 joue le plancher sur un masque a `dernier_id=1000000` **fabrique par
  substitution** : il passait pendant que le pipeline reel echouait (#781), ce que garde
  `test_pipeline_surcharge.py`.
- **Le compteur qui manquait.** Perdre un bouton dans un toolbar **conserve** laisse
  `toolbars_count` inchange : seul le compte des ITEMS le voit. Les cas 3 et 4 le gardent,
  documente et execute. Le cas vecu qui l'a fait ajouter (#173), jamais reproduit, n'est plus
  raconte : le cas 2 le refuse, et garde la regle mesuree.
- **La regle de #187 ne se verifie pas** : 23 % des 336 grilles au mieux. Le cas 9 garde les
  deux sens -- le refus doit rester ecrit **avec son chiffre**, et la formule ne doit pas
  revenir comme prescription.
- **Une borne mesuree, une reserve gardee** : `DHSF05` utilise `nb_lig * 9`, mesure sur les objets
  des pages du standard ; le **8** du releve porte sur la hauteur d'un panel, une autre chose. Le
  cas 10 verifie que le releve le dit, et que la page en panel reste **non verifiee**.
- **Le defaut d'`add-column`** (cas 13, ajoute avec #820) : une colonne ajoutee sans `fl_aff`
  partait en `fl_aff=non`, sans raison ecrite -- masquee au depart, et un tri demande sur elle
  n'etait pas applique. Elle part desormais « Toujours » (aucune ligne `fl_aff`), comme une
  colonne creee dans Xwin ; `fl_aff=non` s'ecrit quand on le demande ; une valeur inconnue ou vide
  (`zz`, `""`) est ramenee a Toujours, comme le dit le `SKILL.md`. Tombe sur le script d'avant ; les deux
  valeurs, ajoutees ensuite, tombent sur un script qui les ramenerait a `non`.

Validation : **11 mutations, 11 discriminantes**, et le rejeu des versions d'avant fait tomber
**11 des 11 cas**. Le cas 2 s'ancre sur la phrase entiere, pas sur le mot « touche », trop
commun dans une page qui documente aussi la section `[touches]` : ancre sur le mot, il laissait
passer le remplacement de la phrase. Meme classe que chercher un chiffre nu : **ancrer sur la
phrase, pas sur le mot**.

## `test_clip_grille.py` -- clip grille et post-validation (6 cas)

La borne mesuree (`9 x nb_lig`, #1048), l'exemption de ce qui est sous un tableau (#699), le niveau
avertissement, la post-validation qui separe ce que la modification ajoute de ce qui
preexistait, et la taille 65530. Masques fabriques aux noms neutres ; les 6 cas tombent sur le
code d'avant.

| Cas | Ce qu'il verifie |
|---|---|
| #1048 | Un tableau qui descend sous `9 x nb_lig` : DHSF05 sur le tableau ; a 270 exactement : rien ; a 271 : DHSF05. |
| #699 | Ce qui est sous un tableau (colonnes de tous types, un `arbre`, un `obj_texte`, au-dela des bornes de la page) : rien, y compris apres un `[commentaires]` ecrit en colonne 0 -- le parseur le prenait pour la fin du tableau et detachait les colonnes ; il le lit maintenant comme du texte, et le cas garde que les colonnes restent sous leur tableau ; un champ de la page qui deborde : DHSF04 ; un bouton de groupe radio (imbrique, en coordonnees de page) qui deborde : DHSF05. |
| decision | Clip grille en avertissement : `valid: true`, `--action validate` sort en 0. |
| decision | Apres `add-groupbox`, le constat neuf en tete ; un ancien constat de meme regle et meme page (DHSF04) et l'erreur preexistante (DHSF06) a la suite ; modification `valid`, masque non (`masque_valide`) ; temoin : 0 preexistant. |
| decision | Une taille de 65530, en hauteur comme en largeur, ne fait pas deborder la page ; temoin : un `panel_wpf` de taille reelle qui deborde est juge (il n'est plus exempte par son type). |
| decision | `dhsf_add_fk.py` suit la meme regle : les avertissements que le masque portait deja sont comptes a part, aucun n'est annonce comme ajoute. |

## `test_masquage_colonne_verifiee.py` -- masquer une colonne (13 cas)

La demarche tient en **quatre etapes**, toutes mesurees sur les **8 022 sources livrees** du
pack (dont une **corrigee**). Changer l'affichage par `COLUMNINFO.Affichage` ne l'est pas : le
standard ne le fait jamais, et la page ne le propose pas -- c'est ce que les cas gardent.

- **Les deux contextes sont mesures**, pas devines : `ZoomEnteteTableau` vit dans **718**
  programmes, **tous** de la famille zoom ; `XmeListGetId` dans **119**, dont **89 % sans
  aucun `Zoom.Idtableau`**.
- **La forme a un argument est fausse.** `XmeListGetId("NomDuTableau")` : un argument, le nom
  en premier. Le standard en passe **quatre**, le nom en **troisieme**. Le cas
  4 rejoue la forme fautive.
- **Le champ existe, les valeurs non.** `COLUMNINFO.Affichage` est verifie dans le dictionnaire
  systeme (position 903, sur 40 champs) ; le standard ne l'emploie jamais. Le cas 7 garde **la
  distinction** champ / valeurs, et qu'aucun nom de valeur rapporte par un tiers ne soit livre ;
  le cas 8, que la demarche ne propose que ses etapes mesurees.
- **Defaut ancien, cas 10 (#574).** « `Zoom.Idtableau` n'est pas disponible hors contexte Zoom SQL : c'est
  ce qui rend `XmeListGetId` necessaire » laissait croire la fonction reservee au hors-zoom. Dans un zoom,
  elle s'emploie aussi, avec la cle `Zoom.MsqEcran` et jamais `MZ.MeCle` (`Erreur 0x1E67`) ; le paragraphe
  le dit et renvoie, par un lien qui se resout, a la page de `coding-diva-advanced`. Il tombe sur la page
  d'avant.
- **#820, #821 -- le numero de colonne se resout par le nom (cas 5, 11).** La page disait « il n'existe
  aucune fonction de correspondance nom vers numero » : la documentation Ywpf donne
  `XmeListGetColumnNumberByName`, qui rend 0 pour une colonne absente ou cachee. Le cas 5 exige la
  fonction et sa note (« La fonction rend 0 si la donnee n'est pas une colonne du tableau ») ; le cas 11
  garde la section neuve sur les colonnes que l'utilisateur ne voit pas
  (`fl_aff=non`, 21 735 colonnes sur 52 588 ; l'option Xwin qui montre tout ; `XmeListGetUserColumns`,
  page courante seulement) ; le tri silencieux rapporte, non reproduit, n'y est plus. Les deux tombent
  sur la page d'avant.
- **Regle, cas 12.** Une colonne qui sert de critere de tri reste
  toujours affichee (aucune ligne `fl_aff`) ; le `SKILL.md` et le defaut d'`add-column` (`toujours`) le
  suivent ; aucune page du skill ni de `coding-a5pmtab-screens` ne donne pour modele le tri d'un
  programme du standard qui vise des colonnes masquees ; la ligne d'index du `SKILL.md` dit la
  fonction et « 0 a tester ». Tombe sur la page d'avant.
- **Defaut ancien, cas 13.** Le gabarit de zoom posait `fl_aff=oui` sur la colonne du libelle, qui porte
  l'un des deux criteres de tri du RecordSql genere (`Par_Code`, `Par_<Libelle>` de
  `generating-recordsql`) : l'utilisateur pouvait la retirer. La ligne est retiree (decision : une
  colonne critere de tri reste toujours affichee) ; une colonne ajoutee par `dhsf_template.py` (`fields`),
  hors tri, garde `fl_aff=oui`. Le cas tombe sur le gabarit d'avant.

Validation : **9 mutations, 9 discriminantes**. Trois cas sont ancres sur **leur ligne de
tableau** : une assertion peut etre satisfaite par **une autre occurrence** du meme texte.
`119` apparait deux fois dans la page (« 119 » et « 106 sur 119 ») ; « ne pas confondre »
apparait aussi dans le titre de section et le sommaire, sans rapport avec les deux champs
qu'il protege.

> **La regle** : **ancrer sur la phrase entiere, jamais sur un mot ni sur un nombre isole.**

## `test_enonces_masque.py` -- les enonces de la reference, confrontes a la production

| Cas | Ce qu'il rejoue | Nature |
|---|---|---|
| 1 | Les trois templates livres portent **2** `[/diva]`. | comportement |
| 2, 2b, 2c | `surcharge_mask.py` produit un masque a **2** terminateurs, avec `[diva]` ET `[diva_base]`. | comportement |
| 3, 3b | La page n'annonce plus un terminateur **unique** -- enonce faux qui contredisait quatre autres passages de sa propre page. | ancrage |
| 4, 5 | `colonnes_saisie` : la page n'enseigne plus `<= Nature` ni « plafonner » -- l'enonce d'origine. | ancrage |
| 6 a 6f | Et elle n'affirme plus l'inegalite **inverse** comme regle generale : le corpus livre **4 594 champs** en dessous de la longueur, dans **1 021 masques sur 2 024**. Les cas gardent la mesure, le contre-exemple chiffre, la nature temporelle (`D8` -> 10, `jj/mm/aaaa`) et l'interdiction d'ecrire un controle sur cette cle ; le 6d refuse l'`Erreur 34` d'un integrateur (#767), jamais reproduite. | mesure |
| 7, 7b, 7c | La section « Ordre de saisie » existe, dit que `id=` n'y joue aucun role, et avertit sur `add-field` avec `y_pos` force. | ancrage |

**Tombe sur la doc d'avant** : 12 cas, verifie par restauration des versions `HEAD` des deux
pages et comparaison d'empreinte.

> **Les cas 3 a 7 sont des ancrages de phrase, pas des tests de comportement**, et il faut
> le dire : aucun script du skill n'emet `colonnes_saisie`, il n'y a donc rien a confronter.
> Ce qui justifie la correction est ailleurs -- une mesure sur les masques livres :
> **63 720** occurrences de `colonnes_saisie` sur les 2 438 masques du pack X.13
> (dont 1 177 >= 250), et **324 570** sur les 13 161 masques de l'ensemble des packs
> (dont 6 186 >= 250 et 11 a 10 000). Divalto fait donc
> massivement ce que la page interdisait. Le cas 6 garde le **sens de l'inegalite**, seul
> endroit ou une inversion peut se reintroduire.

## `test_relecture_effet.py` -- les ecrivains relisent leur effet (16 cas)

Les quatre scripts qui ecrivent un `.dhsf` rendaient leur verdict **sans relire** le fichier :
`dhsf_modify.py` posait `success: true` juste apres l'ecriture dans ses quatre actions,
`dhsf_template.py` aussi, `dhsf_add_fk.py` et `surcharge_mask.py` sortaient en 0. Ils relisent
desormais le fichier et le comparent, octet pour octet, a ce qu'ils voulaient ecrire ; `success`
se deduit de cette relecture (cle `relecture`).

| Cas | Ce qu'il rejoue |
|---|---|
| 1, 6 | Chemin nominal des actions de `dhsf_modify` qui ecrivent (`add-*`, `set-noms`) : `success: true` **venant de la relecture**, `octets` = taille sur le disque. `add-page` sans numero (le numero 20 laissait un trou sur ce masque de 12 pages, ce que l'action refuse desormais). |
| 2 a 5, 15 | L'ecriture de chaque action est faite **mentir** (le fichier est tronque apres sa premiere ligne) : `success: false`, exit 1. Chaque cas verifie d'abord que le pilote a bien altere le fichier. |
| 7 | `dhsf_template` : nominal conforme, ecriture alteree -> `success: false`, exit 1. |
| 8, 9 | `dhsf_add_fk` **s'execute** -- il levait une `NameError` a chaque lancement reel : l'appel a la sauvegarde avait ete ajoute sans l'import qui la definit -- puis ecriture alteree -> `success: false`, exit 1. |
| 10, 11 | `surcharge_mask` : deux fichiers ecrits, deux relectures ; le masque user altere -> exit 1. |
| 14 | Le compagnon `<base>_base.dhsf` altere -> exit 1 **aussi** : il est livre au meme titre, sa relecture compte dans le verdict. Sans ce cas, sortir le `_base` du verdict passait inapercu. |
| 12 | Une seule relecture : definie dans `dhsf_modify.py`, **appelee** par les quatre ecrivains (un appel, pas une mention). |
| 13 | Une alteration de **meme taille** (un octet du milieu change, hors fin de ligne) : vue. Sans ce cas, une relecture qui ne compare que des tailles restait verte. |
| 16 | `dhsf_template` sans `vue_lower` / `vue_camel` (leurs valeurs par defaut) : masque genere, relu conforme -- il levait une `TypeError`. |

**Comment on fait mentir l'ecriture sans rien presupposer du script** : un pilote remplace
`open` et `io.open` (que `Path.write_bytes` appelle) pendant l'execution, par `runpy`. Le meme
pilote tourne contre le code d'avant : **12 cas sur 12 y tombent** (verifie sur une copie de
l'etat de depart), dont les deux cas de `dhsf_add_fk` sur la `NameError` elle-meme. Les cas
13 et 14, ajoutes apres coup, tombent eux aussi sur l'etat de depart -- et ils tombent sur la
version corrigee des que la fidelite se reduit a une taille ou que le `_base` sort du verdict.

**Defaut vu en ecrivant ces cas, corrige ensuite (cas 16)** : avec les valeurs par defaut de
`vue_lower` / `vue_camel`, `dhsf_template.py` levait une `TypeError` (une entree `None` deballee
avant d'etre filtree, dans `build_replacements`). Le filtre passe desormais avant le deballage ; le
cas 16 joue les valeurs par defaut et tombe sur le script d'avant. Le cas 7 garde des valeurs
realistes, celles du chemin orchestre.

## `test_pipeline_surcharge.py` -- le pipeline de surcharge, joue tel quel (16 cas)

`surcharge_mask.py` puis une action de `dhsf_modify.py` : l'id alloue retombait dans la plage du
standard (#781). La cause etait en amont du plancher : les proprietes `[masque]` ecrites en
colonne 0, et le parser qui lisait alors la section vide. Chaque cas part de la sortie reelle de
`surcharge_mask.py`.

| Cas | Ce qu'il rejoue |
|---|---|
| 1 | La section `[masque]` de la surcharge est lue entiere : compteurs, zoom, `surcharge`, `date_modif_base`, `niveau_surcharge`. |
| 2 | Aucune propriete en colonne 0 : l'indentation est celle du bloc standard. |
| 3 a 6 | `add-column`, `add-field`, `add-groupbox`, `add-page` allouent au-dessus de 1000000 (id) ou de 100000 (`ident_unique`), et le compteur suit. `add-page` passe `sans_reserve` : la reserve de pages vides d'une surcharge a son propre cas (`test_edition_existant.py`). |
| 7 | Une surcharge ecrite en colonne 0 par les versions precedentes du script est lue entiere. |
| 8 | Sur un masque standard dont le compteur depasse le plus grand `ident_unique`, `add-page` (sans numero : la page qui suit la derniere) alloue au-dessus du compteur. |
| 9 | L'exemple de bloc `[masque]` de la page a la forme que produit le script. |
| 10, 11 | Surcharge abimee -- un compteur ramene sous la plage, comme l'ancien defaut le laissait : l'id et l'`ident_unique` repartent au-dessus de la plage, et la sortie porte `avertissements`. |
| 12 | Sur un masque standard, pas de plage de surcharge : l'id suit le compteur du fichier. |
| 13 a 15 | Une surcharge de surcharge est refusee, exit 1, sortie vide, refus motive : une surcharge redonnee en entree (`--niveau 2` comme niveau 1 ; le script sortait en 0 avec deux `[diva_base]` et `dernier_id` 1000002 ramene a 1000000), `--niveau 2` sur un standard, une surcharge reconnue a son seul `[diva_base]` non vide. Les trois tombent sur le script d'avant. |
| 16 | Un masque sans section `[masque]` : exit 1 et sortie vide -- le script d'avant sortait en 1 en laissant le compagnon `_base` deja ecrit. |

## `test_compagnons_surcharge.py` -- le compagnon `_base` est-il le standard de sa surcharge (23 cas)

Un compagnon reecrit apres la construction de sa surcharge fausse la comparaison au nouveau
standard (#888, #889). Les couples sont produits par `surcharge_mask.py`, puis alteres comme
sur le terrain. Les cas 13 a 23 (#885) comparent chaque compagnon au standard source et au
standard cible d'une montee de version, ecrits directement en ISO-8859-1 + CRLF ; ils tombent
tous sur le code d'avant, qui ne connaissait ni ces options ni ces champs.

| Cas | Ce qu'il rejoue |
|---|---|
| 1 | Un couple produit par `surcharge_mask.py` est coherent, exit 0 ; le compagnon n'est pas compte comme un masque. |
| 2 | Compagnon remplace par une version plus recente : `ecart_date_modif_base`, exit 1, et l'explication dit les deux causes et leur effet. |
| 3 | Compagnon modifie sans changer d'en-tete : non vu -- et la sortie le dit. |
| 4 | Surcharge sans compagnon : `compagnon_absent`, avec le nom attendu. |
| 5 | Un masque qui finit par `u` sans etre une surcharge est ignore ; sans surcharge, exit 1. |
| 6 | Une surcharge sans `surcharge=oui` est reconnue par son compagnon. |
| 7 | Surcharge sans `date_modif_base` : `date_illisible`. |
| 8 | Les sous-repertoires ne sont pas parcourus, et sont listes. |
| 9 | Repertoire absent : exit 2. |
| 10 | Un ecart d'une seconde est un ecart : l'horodatage est compare en entier. |
| 11 | Surcharge de surcharge (couple ecrit par le cas : `surcharge_mask.py` refuse le niveau 2) : le compagnon de `<nom>uu.dhsf` est `<nom>u_base.dhsf`. |
| 12 | La page porte la regle, la commande et la limite ; le `SKILL.md` documente le script. |
| 13 | #885 : compagnons egal a la source, a la cible, aux deux, modifie a en-tete intact (`desynchronise`, que les dates disent coherent), sans antecedent, absent de la source ; partage 3 standards modifies / 1 inchange ; exit 1. |
| 14 | Decision : `compagnon_sans_surcharge` (statut, vu meme sans standard) et `sans_antecedent` (empreinte) sont deux constats distincts ; un compagnon sans surcharge est compare sous le nom de son standard. |
| 15 | Decision : un compagnon `.dhsi` est liste dans `non_controle.compagnons_dhsi`, jamais classe ; aucun skill non livre n'est nomme ; seuls des `.dhsi` : pas de renvoi au chemin. |
| 16 | Decision : sans standard source, `non_concluant` / `non_mesure`, et `STANDARD NON MESURE` en tete du resume. |
| 17 | Decision : verdict sur la comparaison exacte, cote source et cote cible ; « identique apres normalisation » affiche a cote (en-tete, `$Id:`, fins de ligne LF), et l'explication ne parle plus de faux point de reference. |
| 18 | Decision : la cible se lit dans le `cheminbases` du `.dhpt` (`--projet`, cle en casse quelconque) ; chemin Harmony, cle absente ou vide, meme repertoire des deux cotes (nom court et nom long compris) : exit 2. |
| 19 | Decision : l'AddOn d'origine d'un compagnon sans antecedent est signale ; copie exacte : rien a traiter ; un compagnon qui a son standard n'est pas cherche dans les AddOns ; `--addon` sans standard : exit 2. |
| 20 | Indices : revision `$Id:` plus ancienne que la cible ; sous-repertoire `_back` signale, casse ignoree. |
| 21 | Surcharge de niveau 2 : non comparee aux standards (`non_mesure`) ; orpheline, son compagnon est explique. |
| 22 | Un correctif passe avant son pack : le compagnon egal au pack est identique a la cible, et l'explication comme le resume disent la version masquee ; le masque effectif du standard est celui du correctif. |
| 23 | La page et le `SKILL.md` portent l'empreinte ; `migrating-erp-downgrade` renvoie au controle. |

## `test_audit_obligatoires.py` -- champ obligatoire de l'objet metier, sans halo a l'ecran (18 cas)

`audit_champs_obligatoires.py` (#693) sur un objet metier, son zoom et son masque fabriques. Le
script n'existait pas : les cas 1 a 6 et 8 a 10 tombent sur le code d'avant, et le cas 7 sur le
gabarit d'avant. Les cas 11 a 14 tombent sur le script d'avant l'appel au controle global et le
constat sous condition (aucune cle `condition` ni `appel_controle`).

| Cas | Ce qu'il verifie |
|---|---|
| 1 | #693 : `LIB`, obligatoire dans l'objet metier, saisissable sans `obligatoire=oui` : signale, comme halo manquant, avec le masque. |
| 2 | Decision : l'inverse (`NOTE`, obligatoire a l'ecran seulement) est muet -- une liberte de l'ecran. |
| 3 a 6 | Une case a cocher (`ACTIF`) n'est pas comparee ; un champ absent du masque (`DOS`) n'est pas signale ; constats exacts, exit 0 ; `--format texte` rend le tableau. |
| 7 | Decision : le gabarit de zoom marque le libelle de la fiche `obligatoire=oui`, comme la cle. |
| 8, 9 | Les formes du standard : `Module` et `RecordSql` sans guillemets ; un seul nom apres le fichier RecordSql, la forme du manuel des zooms SQL (`Public RecordSql gtrsart.dhoq Article`). |
| 10 | Une instance de selection (`_Sel`) seule ne declare pas l'enregistrement du masque : rien n'est compare. |
| 11 | #652 : un champ obligatoire sous un `If` du `case` (`QTE`), saisissable sans halo, est un constat a part (`condition`), a verifier -- jamais compte comme halo manquant ; `LIB` reste signale ; le resume compte 1 sans appel (pas le conditionnel) ; la sortie texte porte la colonne « Constat » et ses deux valeurs, et la ligne « Dont sans appel direct ... : 1 ». |
| 12 | Decision : sans appel direct a `Check_<E>` dans le zoom, le constat dit que les controles ne sont pas lances et que l'ecran ne refuse pas le champ vide (`appel_controle: false`). |
| 13 | Decision : un zoom dont `ZoomAvantWrite` appelle `Check_ZZTAB(...)` : `appel_controle: true`, verdict d'avant inchange. |
| 14 | Un `Check_ZZTAB(` ecrit en commentaire (ligne ou fin de ligne apres `;`) n'est pas un appel. |
| 15 | Un `If ... \| ... \| EndIf` ecrit sur une ligne ouvre et ferme son niveau : `If ... \| FieldIsMandatory = true \| EndIf` est un obligatoire sous condition (le script le rangeait dans les obligatoires), un obligatoire pose apres lui dans le meme `case` ne l'est pas. |
| 16 | Un obligatoire pose apres l'`EndIf`, dans le meme `case`, n'est pas sous condition. |
| 17 | Un switch tout entier sous un `If` : ce n'est pas une condition du `case`, `LIB` reste un halo manquant. |
| 18 | Une entite dont les seuls obligatoires sont sous condition est comparee (1 couple) et son conditionnel signale. |

## `test_audit_filtres.py` -- critere de selection d'un zoom sans colonne dans la liste (17 cas)

`audit_filtres_sans_colonne.py` (#624) sur un masque de zoom fabrique. Le script n'existait pas :
les 15 premiers cas tombent sur le code d'avant ; les 16e et 17e tombent sur celui d'avant leur correction.

| Cas | Ce qu'il verifie |
|---|---|
| 1 | #624 : un critere de la zone de selection (`cat`) sans colonne dans la liste : signale. |
| 2, 4, 5 | Un critere qui a sa colonne, un critere en `saisie=non`, le meme champ en colonne sous une autre vue : muets. |
| 3 | Decision : une case a cocher et un groupe radio (des options) sont muets -- un choix metier, sans regle universelle. |
| 6 | Decision : une recommandation -- constats exacts (`cat` seul), et l'audit sort en 0. |
| 7 a 9 | `--format texte` rend le tableau ; le gabarit de zoom du skill donne 0 constat ; une source introuvable sort en 1. |
| 10 | Un champ de la fiche (alias principal) n'est pas un critere : muet. |
| 11 | Toute colonne compte : un critere dont la colonne est un multi-choix ou une case a cocher de tableau est muet. |
| 12 | Un masque que le parseur ne lit pas est dit (`illisibles`, et une ligne `Illisible :` en texte), pas ignore. |
| 13 | Un masque sans tableau : la recommandation n'a pas de liste ou s'appliquer -- muet. |
| 14 | Un fichier qui n'est pas un masque `.dhsf` est refuse : code 1. |
| 15 | Un tableau dont aucune colonne n'est lue : le constat est marque `aucune_colonne_lue`, et « a verifier » en texte. |
| 16 | Un repertoire : les compagnons `<masque>_base.dhsf` (casse ignoree) et les repertoires `_back` ne sont pas lus -- copies du standard et sauvegardes Xwin, que l'audit comptait comme les masques du partenaire --, ils sont comptes ; un compagnon nomme dans `--sources` est lu. |
| 17 | Un repertoire illisible est dit dans `illisibles` -- il etait saute en silence ; un lien ou une jonction n'est pas suivi (il menait hors de l'arborescence auditee, ou bouclait sur elle), il est compte dans `liens_non_suivis`. |

## `test_edition_existant.py` -- modifier un masque existant (21 cas)

Les gestes qui manquaient pour toucher un masque deja ecrit (#571, #592, #672, #764, #916) et les
regles marquees « decision » dans la table, sur des masques fabriques aux noms neutres. Les cas qui
appellent `patch_file.py` le prennent dans `writing-diva-files`.

| Cas | Ce qu'il verifie |
|---|---|
| #571 | Une page au numero `dernier_id_page + 1` (un trou) : refusee, le numero libre dit, sans l'`Erreur 30` rapportee et jamais reproduite ; sans numero : la page qui suit ; un masque troue : DHSF08 par page manquante, et `add-page` comble le premier trou, a sa place dans l'ordre des pages. |
| #571 / #592 | Un champ lie a une instance declaree seulement par `Public Record` : DHSF09 apres `add-field` et dans `validate`, qui nomme `add-record` -- sans l'`Erreur 18` rapportee, jamais reproduite. |
| #592, temoin | Une instance declaree dans `[enregistrements]` et absente du code : aucun constat ; l'instance se compare sans la casse. |
| decision | `add-record` : `Taille=` lue dans le dictionnaire, 1024 pour un `.dhoq`, doublon sans ecriture, dictionnaire absent refuse. |
| decision | Surcharge sans page propre : 5 pages vides de reserve a la forme de l'editeur, puis la page ; ensuite la suivante ; `sans_reserve` ; hors surcharge, rien ; un numero qui ignorerait la reserve est refuse, et le refus dit la reserve (pas un trou). |
| #672 | Le `[diva]` d'une surcharge se corrige sans `--force-structured` (substitute, insert) ; une ancre double est refusee ; un `[diva]` vide se remplit. |
| decision standard | `[diva_base]` refuse, meme avec `--force-structured`, insertion a sa borne comprise, et le refus dit comment surcharger ; la partie declarative demande l'override. |
| decision standard | Le compagnon `_base` : `dhsf_modify`, `dhsf_add_fk`, `patch_file` (`.dhsf` et `.dhsi`, force comprise) et `write_file` refusent, fichier intact, aucune sauvegarde ; `validate` passe. |
| decision dates | `date_modif_base` intacte apres une ecriture ; l'horodatage de la ligne 1 et `date_modification` suivent. |
| #764 | `remap` : le plan en lecture seule, `squelette_champs`, ce qui serait supprime (champ, libelle, cadre) ; application refusee tant qu'une decision manque, et sur un champ inconnu ; puis liaisons, declarations (taille lue), liste convertie, objets retires, code intact. |
| #764 | Une colonne dont une ligne commence par une tabulation garde sa liaison : une liaison oubliee y est vue (DHSF09). |
| #764 | `remap` : le libelle d'un autre champ (`"Quantite" [qte] [unite]`) et un texte d'une autre ligne restent ; un objet lie garde dans un objet supprime est signale ; deux entrees sur une meme source ou une meme cible, ou une cible deja declaree, sont refusees ; les instances liees non remappees (le frere des filtres) sont dites. |
| #916 | `set-noms` pose `noms=` apres `taille` (ou `angle`), complete par `;`, n'ecrit rien en double, refuse un id inconnu ou un separateur. |
| decision onglets | La ligne `set-noms` de `SKILL.md` dit qu'un onglet se nomme a la main. |
| decision `Public Record` | La page des surcharges ne dit plus qu'un `Public Record` exige sa ligne `[enregistrements]`. |
| defaut ancien | `add-field` sur une page sans objet pose le champ dans cette page (il tombait dans la suivante). |
| defaut ancien | La sauvegarde est `<fichier>.devkit.bak` : une copie `.bak` du collaborateur n'est plus ecrasee. |
| defaut ancien | Le texte d'un `[commentaires]`, en colonne 0, ne ferme plus l'objet qui le porte. |
| defaut ancien | La colonne « Regle linter » nomme E20 et E21, les doubles de DHSF01 et DHSF03. |
| defaut ancien | La part des composants nommes suit la mesure du standard (groupbox, cadre, images) : les trois pages donnaient 16 %, 58 % et 14 %. |
| defaut ancien | Le parseur voit les procedures declarees sans `Public` (celles d'une surcharge) ou `Private` -- le resume en annoncait 0 -- et rend le nom d'une fonction (`Function <type> <nom>`), pas son type. |

## `test_decoupage_lignes.py` -- un 0x85 dans un commentaire (2 cas)

`str.splitlines()` coupe aussi sur l'octet 0x85 (une ellipse saisie sous Windows dans un commentaire), 0x0B, 0x0C, 0x1C a 0x1E et un CR nu ; le script decoupe desormais sur LF seulement, comme l'outil de lecture et Grep (#746). Chaque cas compare la sortie sur un fichier portant l'octet a celle de son temoin, ou l'octet est remplace par `x` : `dhsf_add_fk.py` fait ses injections et conserve l'octet (un `[touches]` qui suivait l'octet etait pris pour un en-tete) ; `audit_champs_obligatoires.py` lit le bon champ (la suite d'un commentaire changeait le `case` courant).

## `test_bouton_toolbar.py` -- bouton de toolbar et point d'arret (10 cas)

La page `reference/bouton-toolbar-arret.md` est neuve : quatre retours de partenaires n'avaient rien a
lire dans le skill (#566 relier un bouton a du code, #577 la page popup ouverte par `Saisie_Page`, #832
`wid_ressource`, #833 le choix du numero), et quatre regles (cas « decision ») la
fixent. Les cas lisent les faits ecrits dans la page, pas une formulation.

| Cas | Ce qu'il verifie |
|---|---|
| #566 | Chaque fait a sa place : la puce du § 1 (`wetype_trait=arret` + `warret=<code>` : le point d'arret), la phrase du § 2 (le numero arrive dans `Harmony.DataArret`, traite dans `ZoomArret`), et la liste « le chercher dans » du § 3, confrontee canal par canal aux canaux que lit `scripts/find_free_arret.py` (`warret=`, `microbol_click=`, `microbol_avant=`, `microbol_apres=`, `point_arret=`, `arret=`, `arret_dem_saisie=`, `[touches]`). |
| decision | Le bouton se traite dans `ZoomArret` (`gttz000_sql.dhsp`, sa procedure commentee « executee si point d'arret en mode fiche ou liste » ; page « ZoomArret » : point d'arret declenche a l'occasion de la saisie) ; en consultation, `ZoomConsult` (page « ZoomConsult ») -- le standard y reprend ses numeros (l. 3740-3817) ; l'exemple de code est dans `ZoomArret` ; la table par etat du zoom est retiree. |
| #577 | `Saisie_Page` rend la main a la fin de la saisie de la page ; un exemple teste `Harmony.Key = K_F10` sous 8 lignes ; le controle de la valeur renvoie au traitement apres champ (`composant-champ.md`, lien resolu), refus par `XMENEXT_TRAITEMENT_AVANT` jamais apres un traitement reussi. |
| #832 | Le bouton doit etre identifie : `wid_ressource` dans le masque, la feuille de styles pouvant porter l'identifiant (page « XmeToolbarAddButton », citee en entier) ; 42 780 boutons a traitement du standard, aucun sans ; `wnom` = nom du bouton dans la feuille de styles, `.TOOLBAR` pour un libelle propre ; l'exemple porte les deux ; le message d'erreur rapporte a l'execution, jamais reproduit, n'est plus ecrit. |
| decision | Un bouton sans `wid_ressource` ni `wnom` compile et s'ouvre (essai) ; le bouton reste a identifier par la documentation ; E23 de `linting-diva-code`, qui ne lit pas la feuille de styles ; le cas rapporte n'est plus raconte. |
| #833 | Les plages a eviter, dans l'ordre : `1..999`, `7000..7099`, `8000..8299`, `9000..9999` et `11000..65000`, `10000..10999` ; les numeros de zoom sont aiguilles par le standard (104 gardes dans 100 sources), parfois sous condition (`gttz000_sql.dhsp`) ; l'exemple « `warret=9052` ouvre le zoom 9052 », dementi par le source, est retire. |
| decision | `1000 a 1999` reserves au specifique, peu employes par le standard (71 `warret=` sur 24 010), a verifier pour le masque vise, avant les plages a eviter ; la phrase « plage ... n'est pas documentee » est retiree ; la table `[touches]` de `composant-champ.md` dit la plage et ne dit plus « Traitement utilisateur » ni « `9000+` ». |
| decision | La page nomme `scripts/find_free_arret.py`, qui existe ; la ligne d'index du `SKILL.md` mene a la page et cite l'outil, `1000..1999` et `ZoomArret` ; elle dit, comme la page, le bouton identifie (`wid_ressource`, forme du standard). |
| #566 | Un bouton a trois types de traitement (page « Boutons ») : chaine de touches, point d'arret, **procedure Diva** du masque (`wetype_trait=procedure` + `wtrait_diva`, `wmez205_sql.dhsf`) ; la page traite du point d'arret (21 074 contre 23) ; sans `wetype_trait`, un `warret` est toujours accompagne d'une chaine et aucun `warret` n'est seul ; ce qui s'execute n'est pas verifie ; l'ancienne regle « un point d'arret ou une chaine » est retiree. |
| decision | La page dit les formes que lit l'outil (`Switch` et `Switch2`, `Vsw`, `<Arret>n`) et que ce qu'il ne resout pas va dans `non_resolus`, dont les numeros proposes ne tiennent pas compte. |

**Tombe sur la doc d'avant** : les 8 premiers cas (la page n'existait pas ; la table `[touches]` disait « Traitement utilisateur ») ; sur sa premiere version, les cas 2, 4, 5, 6, 8, 9 et 10 (`ZoomArret` sans la page de la documentation, citation tronquee, deux plages et l'exemple 9052, l'index qui disait `wid_ressource` obligatoire, les trois types, les formes de l'outil).

Le cas 1 cherchait ses jetons n'importe ou dans la page, ou chacun figure plusieurs fois : il les verifie
desormais a leur place. La liste du § 3 ne nommait pas `microbol_avant=` ni `microbol_apres=`, que
l'outil lit et que la page « Traitements » de la documentation range avec le clic souris (arret avant /
apres / clic souris, numero recu dans `Harmony.Arret` ou `Harmony.DataArret`) : elle les nomme.

## `test_find_free_arret.py` -- le premier numero d'arret libre (21 cas)

`scripts/find_free_arret.py` (un outil pour la plage du specifique) lit tous les canaux qui arrivent dans `Harmony.DataArret`, dans les masques passes et dans
le code (sources et blocs `[diva]`). Masques et sources fabriques en ISO-8859-1 + CRLF, noms `zz*`,
repertoire temporaire supprime.

| Cas | Ce qu'il verifie |
|---|---|
| 1 | La situation du partenaire : `warret=1000`, `1001` au masque, `Case Harmony.DataArret = 1002` au source -> 1003, rc 0, chaque numero pris rendu avec son canal. |
| 2 | Le second `--masque` (la surcharge, `warret=1003`) compte -> 1004. |
| 3 | Les canaux de champ et de page, places comme au standard : `microbol_click=1000`, `[touches] f5=1001`, `point_arret=1002`, `microbol_avant=1003`, `microbol_apres=1004` (sous `[traitements]`), `arret=1005` (sous `[param_onglet]`), `arret_dem_saisie=1006` (au niveau de la page) -> 1007, chacun rendu avec son canal. |
| 4 | Une garde `Harmony.DataArret in (1000..1500)` prend toute sa plage -> 1501, et elle est rendue dans `gardes_de_plage`. |
| 5 | Un `Case 1000` sous un `Switch2 Harmony.DataArret` -> 1001. |
| 6 | `Case Harmony.DataArret = C_ZZ` : rendu dans `non_resolus`, jamais decide -- 1000 reste propose. |
| 7 | Une ligne commentee (`; Case Harmony.DataArret = 1000`) n'est pas lue. |
| 8 | Le code du `[diva]` d'un masque est lu. |
| 9 | Une plage pleine : rc 1, `libres` vide. |
| 10 | `--plage 0-10` et `70000-70010` : rc 2 et une erreur qui dit `1..65535` (page « XmeToolbarAddButton ») ; la plage par defaut du script (`1000-1999`) est celle que donne la page -- les deux ne peuvent pas diverger. |
| 11 | Le gabarit `templates/template_zoom_sql.dhsf` (attributs indentes d'un espace) : ses `warret` 5, 6, 8, 9, 10 et son `microbol_click=8002` sont lus ; en `1-20`, 5 n'est pas propose (premier libre : 4). |
| 12 | Un `Switch` simple sur `Harmony.DataArret` : `Case <n>`, `Case Vsw = <n>`, `Vsw in (...)` prennent leur numero (au standard, `grtz017_sql.dhsp` l. 113-114 et `grtz012_sql.dhsp` l. 225-226 faisaient rendre `5001` et `8002` libres). |
| 13 | `<Arret>n` dans les caracteristiques d'un bouton ajoute par `XmeToolbarAddButton` prend son numero ; un `<Arret>` calcule (`"<Arret>" ToString(...)`) va dans `non_resolus`. |
| 14 | Une comparaison `>=` sur `Harmony.DataArret` va dans `non_resolus`, et les limites le disent. |
| 15 | Garde : `Vsw` sous un `Switch Harmony.Key` n'est pas un numero d'arret. |
| 16 | `If Harmony.Arret = 1000` (sans `Data`) prend son numero -> 1001. |
| 17 | La garde du standard a deux elements, `in(9000..9999, 11000..65000)`, sous ses deux formes (`Harmony.DataArret in`, `Vsw in` sous un `Switch`) : en `--plage 11000-11010`, rc 1, aucun libre, la garde `11000..65000` rendue. |
| 18 | Le code du `[diva_base]` d'un masque est lu, comme celui du `[diva]` (docstring du script). |
| 19 | Un masque introuvable : rc 2, `success: false`, et l'erreur nomme le fichier. |
| 20 | La table de `scripts/README.md` inscrit l'outil, avec exactement les options que le script declare. |
| 21 | La ligne Scripts de `manipulating-dhsf-screens` dans `instructions/CATALOG.md` nomme les scripts du skill, outil compris. |

**Tombe sur le code d'avant** : les 11 premiers cas (le script n'existait pas) ; sur sa premiere version,
les cas 12, 13 et 14 (le cas 15 est une garde, vraie des deux cotes). Mesure de controle
(2026-10-21) : sur `gtez000_sql.dhsf` + `gttz000_sql.dhsp` du standard, en `5000-5999`, l'outil et un
`grep` des memes canaux rendent les memes 2 324 occurrences (84 numeros, dont `5001`, `5002`, `5037`),
avant comme apres la correction ; en `1000-1999`, aucun numero pris, 1000 propose. Sur `grtz017_sql.dhsp`
et `grtz012_sql.dhsp`, `5001` et `8002`, que la premiere version rendait libres, sont pris.

Le cas 3 etendu et les cas 16 a 21 sont des gardes : l'outil faisait deja juste, aucun ne tombe sur le code
d'avant. Chacun tombe sur la mutation de ce qu'il garde -- un canal non lu, `Harmony.Arret` ignore, une
garde reduite a son premier element, le `[diva_base]` saute, le code retour 1 au lieu de 2, la ligne de
la table ou de `CATALOG.md` retiree.

## `test_traitements_masque.py` -- le code d'un masque et le module du zoom (9 cas)

Trois retours de partenaires (#570 une procedure de `diva_apres` codee dans le `.dhsp` du zoom,
« Procedure non definie dans le source des traitements » ; #642 une constante du projet inconnue du `[diva]`, `Erreur 99` ; #580
`XMENEXT_TRAITEMENT_AVANT` apres un traitement reussi), deux regles (cas « decision ») et deux
defauts anciens.

| Cas | Ce qu'il verifie |
|---|---|
| #570 | `dhsf-structure.md`, sous-section « Le `[diva]` du masque se compile seul » : deux unites de compilation ; un traitement nomme par le masque vit dans son code (46 787 renvois sur 46 787) ; le message du compilateur de masques (`xFormCompiler7.exe`) est cite. |
| decision | Le controle d'une saisie se fait d'abord dans le masque (`diva_apres`), le point d'arret Apres (`microbol_apres=<N>`, recu dans `ZoomArret`) quand il faut les procedures du module ; renvoi a la plage du specifique ; `dhsf-overwrite-pattern.md` ne dit plus « privilegier la validation cote `.dhsp` ». |
| decision | « Procedure non definie » n'est pas liee a `id_traitements` : aucun bloc des pages ne rapproche les deux ; le titre « exige `id_traitements` » est retire ; `id_traitements` reste decrit dans les tables de `[masque]`. |
| #642 | Le `[diva]` ne voit que ses propres `Include` (pas ceux du projet, zoom compagnon compris) ; ZDIVA d'office ; correctif : l'`Include` du `.dhsp` qui declare la constante (`C_GICOD_ENQTE` -> `gttcart000.dhsp`, 15 blocs) ; une constante qui passe ne prouve rien ; compiler le masque. |
| defaut ancien | Aucune page ne fait ecrire `Include "zdiva.dhsp"` : `xmesetattribut-dynamique.md` dit que le compilateur l'integre d'office. |
| #580 | `composant-champ.md` : `XMENEXT_TRAITEMENT_AVANT` reprend la meme donnee, `XMENEXT_DEFAUT` est la valeur par defaut, valeur acceptee = ne rien positionner (6 013 / 5 047, portes par le releve) ; renvoi resolu a `harmony-events.md` ; piege 15. |
| #580 | Aucun exemple de traitement apres champ des pages n'affiche une erreur sans positionner `Harmony.Retour` (l'exemple de `dhsf-structure.md` le faisait). |
| defaut ancien | Les noms de traitement sont ceux du standard (`Champ_<champ>_<id>_Ap` / `_Av`, 26 990 / 29 017 et 14 614 / 17 712) : plus de `ApresSaisie_` / `AvantSaisie_` / `Apres_Zoom_` (0 masque du standard). |
| statut | Une procedure nommee par un `diva_apres` absente du code du masque : le message cite est celui que porte le compilateur de masques (releve dans `xFormCompiler7.exe`), dans le paragraphe et l'anti-pattern 13 de `dhsf-overwrite-pattern.md` et dans `dhsf-structure.md` ; ni le numero 45 ni la cause racontee (rapportes, non verifies) n'y sont plus. |

**Tombe sur la doc d'avant** : les 8 cas.

## `test_variante_tableau.py` -- colorer une ligne de tableau (4 cas)

Deux retours de partenaires (#776 la couleur posee sur une ligne ne se voyait pas ; #865 un nom de
ligne pose pour colorer a casse « Effacer le marquage ») et une decision tranchee par la documentation
(page « Objet Image variable ») : la donnee d'une image variable contient un nom de fichier, un bitmap de
la feuille de styles ou un nom interne `#`, en tableau compris.

| Cas | Ce qu'il verifie |
|---|---|
| #776 | Toute signature `XmeListSetAttribut(<...>, <...>, ...)` donne le nom de ligne en 1er ; l'ancienne (inversee) est retiree ; prerequis `var_controle=oui`, `donnee=rowinfo,...`, `NomLigne` avant l'ajout, `XmeListModifyRowName` ; la ligne courante garde la couleur de selection. |
| #865 | Une ligne ne porte qu'un seul nom, deja pris par le pointage du standard (`'MARQUE'` / `'NONMARQUE'`, `gttq622_sql.dhsp`, 26 objets compiles) ; marquage par une colonne `[bitmap_variable_tab]`, que la documentation prevoit (lien resolu), sans le contournement rapporte ; `RowInfo.Selection` ; ordre des sous-sections. |
| decision | `composant-bitmap-variable.md` dit les trois contenus et cite la page « Objet Image variable », tableau compris ; plus de « CHEMIN D'ACCES » comme regle ; la ligne d'index du `SKILL.md` alignee ; la variante tableau dit avec quoi alimenter la colonne image. |
| sommaire | La ligne « Variante tableau » du sommaire de la page annonce le nom de ligne d'abord, `RowInfo` et le nom unique. |

**Tombe sur la doc d'avant** : les 4 cas.

## `test_verrou_conditionnel.py` -- verrou de masque ou regle conditionnelle (8 cas)

#652 : une nouvelle sorte de ligne butait sur des `saisie=non` / `obligatoire=oui` poses pour toutes les
fiches. Les pages du composant `champ` et de `XmeSetAttribut` lues ; la section 8 du `SKILL.md`.

| Cas | Ce qu'il verifie |
|---|---|
| 1 | #652 : la sous-section « Verrou de masque ou regle conditionnelle » suit le paragraphe « Distinction » ; obligatoire, verrou (`AV_GRISE`) et valeur imposee conditionnels ; le halo n'est qu'un affichage, dans les deux pages. |
| 2 | Decision : la page dit que l'audit signale un obligatoire sous condition, a verifier. |
| 3 | Decision : l'obligatoire de l'objet metier ne s'applique a l'ecran que si le zoom appelle `Check_<E>`. |
| 4 | Defaut ancien : `AV_ILLISIBLE` n'est pas « lecture seule » (documentation « XmeSetAttribut »). |
| 5 | Defaut ancien (decision) : la section 8 du `SKILL.md` ne dit plus que l'ecran refuse quand meme le champ vide ; regle d'appel, constat sous condition ; moins de 500 lignes. |
| 6 | #708 (defaut ancien) : `dhsf-structure.md` ne pose plus « non coche = `1`, coche = `2` » en regle absolue ; la valeur cochee et non cochee se lisent case par case (`valeur=`), avec la mesure du standard (`valeur="2","1"` -- cochee = `2` -- sur 8 226 des 8 564 cases, 40 `valeur="1","2"`). |
| 7 | Defaut ancien : les restrictions de `AV_ILLISIBLE` sont celles de la page « XmeSetAttribut » (groupes, groupes de radio-boutons ; dans un tableau, l'arbre et le multi-choix), chacune une fois ; `AV_GRISE` s'applique aussi a ces objets. |
| 8 | La phrase de mesure du `SKILL.md` dit pourquoi l'audit ne signale aucun obligatoire sous condition : le standard en porte 23, tous hors de la comparaison (17 case a cocher / multi-choix / groupe radio, 4 sans masque apparie, 2 absents des masques). |

**Tombe sur la doc d'avant** : les cas 1 a 6 ; les cas 7 et 8, sur la version des pages d'avant leur correction.

## `test_champ_sans_table.py` -- un champ sans table naturelle (3 cas)

#603 : un champ d'une table metier detourne pour porter le parametre d'une popup. La sous-section du composant
`champ` lue, et la section du skill des dictionnaires a laquelle elle renvoie.

| Cas | Ce qu'il verifie |
|---|---|
| 1 | #603 : ne pas detourner un champ metier ; `xq` / `xz` de `gtfdd.dhsd` ; une instance dediee (`g3xz_sel` de `gteepce500.dhsf`) ; la ligne du sommaire ; le renvoi a « Retrouver une structure dans un dictionnaire » se resout (saute, et dit, si le skill voisin est absent). |
| 2 | Decision : le record generique d'abord, la structure de travail propre en repli -- dans cet ordre. |
| 3 | Rien de non reproduit : « une declaration `Module` n'apporte aucun enregistrement » (constat de partenaire, retire de `coding-diva-advanced`) ne revient sous aucune de ses formes ; la declaration de l'instance renvoie a la convention mesuree, dans la section « Un enregistrement se declare dans le programme qui l'utilise », qui doit exister (saute, et dit, si le skill voisin est absent). |

**Tombe sur la doc d'avant** : les 2 cas.

## `test_arbre_masque.py` -- l'arbre rendu par dhsf_parser.py

Quatre cas, nommes `cas_grille`, `cas_clip`, `cas_boutons` et `cas_declarations` (le compte du cas 12 de
`test_edition_verifiee.py` ne lit que les fonctions `cas<N>` : il n'est pas annonce en titre).

Trois lectures rendaient un arbre faux sans le dire. La `grille_wpf` prenait l'id, la position et la taille du
`[presentation]` de sa derniere `[cellule]` : les 397 grilles du standard X.13, aucun `grille_parent` de panel ne
designait plus sa grille, 77 cles (page, id, type) partagees. Les attributs d'un `[param_bouton]` de toolbar ou de
menu, un espace sous lui comme dans tout le standard (110 429 sur 110 429), allaient sur l'`[item]` (#566).
`Module` / `Include` n'etaient lus que dans cette casse, `Include` qu'entre guillemets doubles, un nom de module
gardait ses guillemets ; `Public Record` / `Public RecordSql` aussi en casse fixe.

| Cas | Ce qu'il garde |
|---|---|
| 1 | Deux grilles a cellules : chacune porte l'id, la position, la taille et le style de son propre `[presentation]`, ids distincts, le `grille_parent` du panel designe une grille lue. |
| 2 | Clip grille (`--action validate`) juge sur les coordonnees de la grille : DHSF04 sur celle qui deborde alors que sa cellule tient, rien sur celle qui tient alors que sa derniere cellule debordait. |
| 3 | `[param_bouton]` a un espace (forme du standard) et a deux : attributs dans `param_bouton` ; `niveau`, `type`, `dessin`, `info_bulle` restent a l'item. |
| 4 | `[diva]` : `Module` / `Include` en casse libre, guillemets doubles, simples ou sans, commentaire final, espace avant le guillemet fermant ; ligne commentee exclue ; `Public Record` / `Public RecordSql` en casse libre. |

Tous tombent sur l'etat d'avant.

## `test_masque_impression.py` -- un `.dhsi` n'est pas un masque ecran

#665, #339 : sur un `.dhsi`, `dhsf_parser.py` rendait 0 page et `dhsf_modify.py --action validate`
`valid: true` -- un vert silencieux sur un masque que le skill ne lit pas. Chaque script qui recoit un
chemin de masque (`dhsf_parser`, `dhsf_modify` pour chaque action, `dhsf_add_fk`, `find_free_arret`,
`surcharge_mask`, `audit_filtres_sans_colonne`, `dhsf_template`, `is_dhsf_filename`) refuse un `.dhsi`,
sans rien lire ni ecrire, et renvoie au skill `manipulating-dhsi-screens` ; un `.dhsf` se lit toujours
(non-regression) ; la page du `rich_edit` dit qu'elle vaut pour l'ecran.

## `test_vecu_non_reproduit.py` -- aucun vecu de partenaire non reproduit

Le skill n'ecrit que ce qui est verifie (documentation Divalto, mesure sur le standard, essai, test).
Le message qu'un partenaire a obtenu, le symptome qu'il a vu, son contournement ne s'ecrivent pas tant
que rien ne les reproduit -- ni comme fait, ni comme « cas rapporte ». Une garde par vecu retire, avec
son issue : #767, #832, #566 / #865 / #935, #571, #592, #259, #283, #254, #187, #580, #173, #14 / #95,
#180 ; chacune lit **tous** les fichiers livres du skill (pages, `SKILL.md`, `evals.json`, releve,
scripts), hors `tests/`, parce qu'une reformulation survit a une correction faite page par page. Un
temoin verifie que la garde voit le mecanisme garde a dessein (l'essai dirige, les 4 594 champs, les
2 340 masques, `wid_ressource`, les numeros d'issue donnes en provenance). Toutes les gardes tombent
sur l'etat d'avant ; le temoin passe dans les deux etats.
