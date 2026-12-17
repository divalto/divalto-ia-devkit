# Regles de conversion des lectures DIVA vers les objets metier

Regles validees une par une avec un expert Divalto des objets metier (Seek_xxx, Load_xxx_Record,
Load_xxx, Give_xxx, Find_xxx), 09/2026 - 10/2026. Chaque regle est etayee par le code du standard et
par sa migration reelle X.3 -> X.10.

## Les fonctions des objets metier

| Fonction | Pointeur OM | Colonnes | Permet `UpDate_` | Permet `Get_xxx_Lib` |
|---|---|---|---|---|
| `Seek_<RS>(&RS, cle)` | non | table principale, jointures desactivees | oui | non |
| `Load_<E>_Record(&RS, record)` | non | toutes | oui | non |
| `Load_<E>(cle, allcolumns)` | oui | parametrable | non | oui |
| `Give_<E>(&record, cle)` | oui | toutes | non | oui |
| `Find_<E>(&cle, ..., allcolumns, context)` | oui | minimales par defaut | non | oui |

`UpDate_<RS>` est un alias de `GT_UpDate_recordSql(InstanceRS, majUser)` (gtpmficsql).

## R1 / R1bis : Lectab -> Find_ ou Give_

Le 3e argument de `Lectab(nn, cle, err, dt)` ne sert pas a deviner l'intention : il constate ce que
faisait l'ancien code (`if err <> 0 | Mes_Alert(err) | Harmony.Retour = ...`).

- **Avec numero d'erreur (litteral)** -> `Find_Tnnn(cle)`. `Find_` emet lui-meme l'erreur `11nn`
  (code en dur dans `Find_Tnnn_PK`) via `GT_GererErreurCheck`, routee selon le mode de sortie, et
  traite la cle blanche comme `Lectab` (vide l'enreg, renvoie 0).
  **Seulement si le numero passe est `1100 + nn`** (verifie dans le standard X.13 livre : `Find_T011`
  emet 1111, `Find_T037` 1137, `Find_T072` 1172). Un autre numero (`Lectab(11, cle, 1110)`) ne serait
  plus affiche -> `;@OMTODO` : `Give_` + message a la main, ou `Find_` si le message standard convient.
- **Silencieux** (absent, `' '`, `0`) -> `Give_Tnnn(Tnnn, cle)`. `Give_` ne garde pas la cle blanche :
  il renvoie 1 et vide l'enreg. On ajoute donc la garde, avec l'appel en PREMIER operande pour rester
  juste quelle que soit l'evaluation de `and` / `or` :
  - `Lectab(...) = 0` -> `(Give_Tnnn(Tnnn, cle) = 0 or cle = ' ')`
  - `Lectab(...) <> 0` -> `(Give_Tnnn(Tnnn, cle) <> 0 and cle <> ' ')`
  - instruction seule -> `Give_Tnnn(Tnnn, cle)` (garde inutile)
  - `x = Lectab(...)` -> `x = Give_...` puis `if cle = ' ' | x = 0 | endif`
  - garde deja ecrite et qui protege l'appel -> pas de garde ajoutee. Elle protege si la condition
    n'est faite que de `and` dont un operande est `cle <> ' '`, ou que de `or` dont un operande est
    `cle = ' '` : le resultat ne depend alors plus de l'appel quand la cle est blanche. Un autre test
    de la cle (`and cle = ' '`), un nom qui la contient (`libcod = ' '` pour `cod`) ou un melange de
    `and` / `or` ne suffisent pas : la garde est ajoutee.
  - cle lue dans l'enreg lu (`Lectab(54, T054.SalGrp)`) -> `;@OMTODO`. `Give_` vide l'enreg en cas
    d'echec : une garde placee apres l'appel lirait une cle blanche et serait toujours vraie. Elle est
    a placer avant, ou a omettre si la cle n'est jamais blanche a cet endroit (c'est le choix fait
    dans `a5tz200_sql` du standard X.10, ou la cle est testee non blanche plus haut).
- **Variable** (`err`) -> `;@OMTODO`.
- Cle blanche « a la Lectab » : tables 1, 2, 12, 14, 29, 34, 35, 72 -> partie apres le prefixe
  (TiCod, famno, statno) ; table 24 -> numerique `= 0` ; autres -> cle entiere.
- Codes retour : `Lectab` renvoyait 2 si non trouve, les objets metier 1 -> `= 2` devient `<> 0`.
  Quand le code retour est garde dans une variable (`ret = Lectab(...)` converti), les comparaisons
  de `ret` a une valeur non nulle plus loin dans la procedure (`if ret = 2`) sont signalees par
  `;@OMTODO` ; la forme `(ret := Lectab(...))` est laissee entiere en `;@OMTODO`.

Mesure sur le standard (1749 Lectab) : avec numero -> Find_ 99,1 % ; silencieux -> Give_ 97,5 %.

## R2 : colonnes et enregistrement apres Find_

Analyse de l'usage de `Tnnn` sur les chemins qui suivent l'appel, en suivant la structure du code :
- une relecture de la table (ou `Tnnn = ...`) ne prend le relais que si elle est sur tous les chemins :
  dans le meme bloc que l'appel, et dans une condition seulement en premier operande. Une relecture
  dans un `if` ne masque pas ce qui est lu apres le `endif` ; ses arguments (`Lectab(37, T037.Suiv)`)
  sont lus avant elle ;
- une branche soeur (`else`, `elsif`, `case` suivants) n'est pas atteinte depuis une lecture faite
  dans la branche precedente ; elle l'est depuis une lecture faite dans la condition du `if` ;
- dans une boucle (`do` / `wend`, `loop` / `endloop`, `for` / `next`, `repeat` / `until`), tout le corps
  est atteint au tour suivant ; une procedure qui contient un `goto` est traitee comme une boucle ;
- l'enreg est global (lu ailleurs) si une procedure le lit sans lecture qui couvre ce point : une
  lecture faite dans une branche ou une boucle ne couvre pas la suite du bloc.

Selon ce qui est lu :
- aucun champ lu -> `Find_Tnnn(cle)` ;
- seul le champ libelle lu (champ renvoye par `Get_Tnnn_Lib`, ex. `T037.Nom`) -> les lectures
  `Tnnn.Lib` deviennent `Get_Tnnn_Lib()` ;
- autres champs, enreg entier, ecriture, lecture placee avant l'appel (boucle), ou enreg global lu
  ailleurs sans relecture (dans une autre procedure, ou champ de masque lie a `Tnnn.xxx`) ->
  `Find_Tnnn(cle, allcolumns = true)` puis
  `Tnnn = Get_Tnnn_Record()` **inconditionnellement** juste apres (Find_ vide l'instance en cas
  d'echec : comportement identique a Lectab).
  - instruction seule / affectation -> enchainement sur la ligne avec `|` ;
  - `if Lectab(...)` en premier operande -> hissage dans `OMMIG_St` (declare `1 OMMIG_St 2,0`) ;
  - autre contexte -> `;@OMTODO`.
- `Get_Tnnn_Lib` n'existe pas pour toutes les tables -> repli sur `Get_Record`.

## R3 / R3bis : seek_

Trois familles selon la cible (fonction publique ou non dans la version cible, lu dans diva-mcp) :
1. **Wrapper disparu** (absent, prive, ou public seulement dans un programme principal `xxPP...` : depuis
   X.5, `Seek_Tiers` n'existe plus que dans l'ecran `rcpp050_sql`) -> remplacement observe dans le standard : `seek_soc` / `seek_dossier` ->
   `Load_Gtfdos(1er argument)` ; `seek_ets` -> `Load_GtfDos_ETS(memes arguments)` ; sinon
   `Give_<E>(<instance>, memes arguments)` (`seek_cli` -> `Give_Cli(CLI, ...)`). `seek_ca`, `seek_muser`,
   `seek_tiers`, `seek_pcfidx` -> `;@OMTODO` avec suggestion.
2. **Survivant, signature modifiee** -> arguments remis en correspondance PAR NOM entre la signature
   source et la signature cible (`deactivateJoin` retire...). Signature source lue dans diva-mcp a partir
   de X.7, figee dans `reference/signatures` avant ; sans elle, ces changements ne sont pas vus (sur un
   projet X.2b, 4 appels ou `deactivateJoin` etait devenu `artind` seraient restes faux). Un nouveau parametre (ex. `artind` insere
   au milieu de 50 signatures) -> `;@OMTODO` : appel qui compilerait avec un decalage silencieux.
   **R3ter (valide)** : quand le seul parametre nouveau est `artind`, il est ajoute automatiquement si
   `ref` et, s'ils sont passes, `sref1` / `sref2` sont des champs du MEME enregistrement ; le champ est
   celui de la reference avec son dernier « Ref » remplace par « ArtInd » (`SART.Ref` -> `SART.ArtInd`,
   `BB.REFCO` -> `BB.ARTINDCO`). Sinon `;@OMTODO` avec la proposition. Mesure sur la migration du
   standard X.3 -> X.10 : valeur identique au code X.10 dans 707 cas, differente dans 4 (reference
   `GrRefCo` remplacee par `RefCo` dans le code X.10).
3. **Survivant inchange** -> rien (`Seek_Ent`, `Seek_Mouv`, `Seek_MVTL`, `Seek_C3`...).

Un survivant (familles 2 et 3) dont le programme a change entre la source et la cible (`Seek_Article` :
`gtpmficsql` -> `gttmchkart`, `Seek_Client` : `gtpmficsql` -> `gttmchkcli`) recoit le `Module` de son nouveau
programme (R4). Non verifie a la compilation : le specifique en herite peut-etre deja par un autre module.

Un `seek_E` remplace (familles 1 et R3) ne declenche plus les points d'entree `E_Seek_Av` /
`E_Seek_Ap` du wrapper : ceux que le specifique surcharge sont signales au rapport. Un `seek_E`
conserve les declenche toujours.

**R3** : `seek_E` suivi d'un `Rewrite_E` APRES lui dans la meme procedure, et `Rewrite_E` disparu de
la cible -> `Declaration_<RS> wOM_<RS>`, `Seek_<RS>(wOM_<RS>, cle)`, `E = wOM_<RS>.E`, ...,
`wOM_<RS>.E = E | UpDate_<RS>(wOM_<RS>[, maj])`. Pas de `Res_E_Lock` ajoute s'il n'y en avait pas.
`<RS>` = premier parametre de `Load_E_Record` (ex. `Client` pour CLI).
La forme R3 n'est retenue que si la lecture a **effectivement** ete convertie en `Seek_<RS>(wOM_<RS>, ...)` :
une lecture laissee en `;@OMTODO` (nombre d'arguments different) ou un `seek_E` conserve (encore public
dans la cible) ne remplit pas l'instance. Le `Rewrite_E` prend alors la forme R5 (relecture par la cle),
sans quoi `UpDate_` partirait d'une instance vide.

## R4 : directives

`Module "<programme>.dhop"` pour chaque objet metier introduit, ou conserve mais deplace (programme lu dans le catalogue,
ex. `Load_Gtfdos` -> gtpmfdos, `Give_C4` -> cctmchkc4) ; `Include "gttcficsql.dhsp"` pour les
`Declaration_<RS>`. Un `Module` s'insere apres le dernier `Module` existant (a defaut apres le dernier
`Include`, sinon avant la premiere ligne de code), un `Include` apres le dernier `Include` (a defaut avant
le premier `Module`, sinon avant la premiere ligne de code), dans le bloc `[diva]` pour un masque.
Dedoublonnage insensible a la casse.

Une directive deja presente est reconnue sous toutes ses formes : entre guillemets, entre apostrophes
ou sans guillemets, guillemet colle au mot-cle ou non, blancs de bord retires (`"x.dhop "`). Le
standard X.13 les emploie toutes (lignes `Module` des `.dhsp` : 19 190 entre guillemets, 3 880 entre
apostrophes, 794 sans ; `Module"x.dhop"` : 3, `Include"x.dhsp"` : 1) : ne lire que les guillemets
ferait declarer une seconde fois un module deja la.

Masque de surcharge : le moteur ne modifie que le bloc `[diva]` et y restreint l'insertion des
directives `Module` / `Include` ; `[diva_base]`, copie figee du standard, n'est jamais touche (le
modifier casserait le diff de surcharge). Il le verifie sur chaque masque produit : si une ligne hors
du bloc `[diva]` a change, le masque n'est pas ecrit et le rapport le liste.

## R5 : Rewrite_ orphelin

`Rewrite_E[(maj)]` sans lecture de E dans la procedure (64 % des Rewrite du standard), wrapper
disparu de la cible -> `Load_E_Record(wOM_<RS>, E) | wOM_<RS>.E = E | UpDate_<RS>(wOM_<RS>[, maj])`.
La reaffectation apres le Load est indispensable (Load relit la base par la seule cle).
Une surcharge `<E>_Rewrite_Av` du specifique ne sera plus appelee : signalee au rapport.

## R6 : completion des objets metier

Le skill ne cree ni ne surcharge jamais d'objet metier. Fonction cible absente -> ligne intacte +
`;@OMTODO`. Instance recordSQL toujours LOCALE (les instances partagees `RS_xxx` peuvent avoir des
colonnes restreintes par un Find_ precedent). Zone u : la RecordSql est deja surchargee en migration.

## R7 : Lectab date

Le 4e argument de `Lectab` n'agit que sur la table 64 (classe d'affaire : `HsDt`, message 5864).
Ailleurs il est supprime. Table 64 -> deplie selon la version intermediaire du standard
(gtez031_sql) : lecture, `T064 = Get_T064_Record()`, test `HsDt`, message si numero d'erreur.
Le depliage est place avant la ligne : seulement quand la lecture ouvre la ligne (`x = Lectab(...)`,
`if Lectab(...)`), sinon `;@OMTODO` (il sortirait d'un `if ... | ... | endif` ecrit sur une ligne).
`if Lectab(64, ...)` sans comparaison (vrai si la lecture echoue) devient `if OMMIG_St`.

## R8 : anciennes fonctions de recherche

Le standard a remplace trois fonctions de recherche, et leurs remplacants n'ont pas les memes
parametres. Au standard X.13 (`cotm000.dhsp`), `Recherche_RFO (ref,sref1,sref2,tiers,depo=mz.depo)`
devient `Find_ReapproFour (ref,artind,sref1,sref2,tiers,depo=mz.depo,allcolumns=true,handleError=false)` :
un indice article insere, deux options ajoutees. La valeur d'un parametre neuf ne se devine pas : l'appel
reste **intact** et recoit un `;@OMTODO` qui nomme le remplacant et son objet metier -- et dit si le
remplacant est absent de la version cible. Une ligne commentee, un commentaire de fin de ligne, ou une
fonction du specifique qui porte le meme nom, n'est pas signale.

| Ancien nom | Remplacant | Objet metier |
|------------|------------|--------------|
| `Recherche_RFO` | `Find_ReapproFour` | `gttmchkrfo` |
| `Recherche_ReapproFour` | `Find_ReapproFour` | `gttmchkrfo` |
| `Recherche_RCL` | `Find_RefClient` | `gttmchkrcl` |

Meme table que `NOMS_REMPLACES` dans `scripts/regles.py`, et que la section « Noms remplaces » du
lexique du skill `assisting-functional-question`, dont une suite confronte les trois.

## Decoupage du source

- Fins de ligne : CR, LF ou CRLF seulement. L'octet `0x85` (« … » en CP1252) n'en est pas une.
- Commentaire de fin de ligne : le code s'arrete au premier `;` hors chaine. Une chaine se delimite par
  des apostrophes, des guillemets ou des apostrophes inversees (documentation Divalto de l'editeur de
  textes) : un `;` dans une chaine n'ouvre pas de commentaire. Le commentaire ressort mot pour mot, et un
  appel cite dedans n'est ni converti ni compte -- le standard X.13 y garde lui-meme l'ancienne lecture
  apres migration (`Find_T017(...) <> 0 ; Lectab(17, ..., 1117) <> 0`).
- Masque : les appels laisses dans `[diva_base]` (copie figee du standard) et dans une variante
  `[diva_xxx]` ne sont jamais convertis ; le rapport les compte, au total et par fichier (meme detection
  que la conversion), comme il compte les fichiers ecartes par `--exclude`. Sans ce compte, une recherche
  textuelle sur un pack de surcharges fait prendre la dette du standard pour celle du specifique.
- Procedures et fonctions : en-tetes `Public`, `Private` ou sans qualificatif (`Proto` est une
  declaration sans corps, ignoree). Un helper local `Private Function ... seek_xxx(...)` est un helper
  du specifique : ni son en-tete ni ses appels ne sont touches.
- Instruction continuee (ligne terminee par `\`) : traitee d'un bloc. Les marqueurs et l'instruction
  d'origine entiere, en commentaire, sont places avant elle ; l'instruction convertie reste contigue.
  (Le compilateur ignore les commentaires au milieu d'une instruction continuee -- constate dans du code
  specifique compile -- c'est donc une question de lisibilite, pas de compilation.)

## Limites connues

- Analyse a l'echelle du fichier : un enreg global lu dans un AUTRE fichier n'est pas detecte.
- Code retour : seules les comparaisons de la variable dans la meme procedure sont signalees ; un
  code retour renvoye a l'appelant (`freturn(ret)`) n'est pas suivi.
- Appels sur plusieurs lignes, lectures imbriquees, contextes `while` / `elsif` avec hissage -> `;@OMTODO`.
- Valeurs par defaut des programmes proteges (gtpmfic, gtpmfdos...) inconnues : un nouveau parametre
  est toujours signale.
