# Tests du skill linting-diva-code

Suites executables, **sans poste Divalto** : chaque cas fabrique un fichier DIVA minimal
en ISO-8859-1 + CRLF dans un repertoire temporaire, lance `scripts/lint_diva.py` dessus et
compare les codes de regles remontes.

```
py linting-diva-code/tests/run_all.py
```

A lancer apres **toute** modification de `scripts/lint_diva.py`.

---

## Pourquoi ces tests

Un faux positif systematique ne degrade pas un peu le rapport : il le rend **inutile**.
Un agent (ou un developpeur) qui voit le meme avertissement sur tous les fichiers d'une
famille arrete de lire le rapport, et rate les vrais defauts au passage. Les cas ci-dessous
rejouent chacun un faux positif **reellement remonte par un partenaire**, et gardent en
meme temps la detection legitime que la correction ne doit pas casser.

---

## test_faux_positifs.py

| Groupe | Ce qui est rejoue |
|--------|-------------------|
| **En-tetes de surcharge** (#293, #307) | Un `.dhpt` de surcharge s'annonce `xwin-s-projet` et un sous-projet de surcharge `xwin-s-sprojet`. L'ancien controle testait la **sous-chaine** `xwin-projet`, que `xwin-s-projet` ne contient pas -> constat sur tous les fichiers de surcharge. Le controle est desormais un motif **ancre** en debut de ligne acceptant les 4 formes. Mesure sur projet reel : **211 constats -> 0** sur 211 fichiers projet de surcharge. |
| **Matrice complete** | Les 8 croisements (2 extensions x 4 en-tetes) : un en-tete valide pour un type ne doit jamais etre accepte pour l'autre. La matrice verifie le **code exact** remonte, pas seulement sa presence -- **UN code par extension** : `P04` pour le `.dhps`, `P05` pour le `.dhpt`. Auparavant un `.dhpt` mal en-tete remontait **les deux** pour un seul defaut, et `xwin-s-sprojet` echappait a P05 (la sous-chaine `xwin-sprojet` n'y figure pas -- meme faiblesse que celle corrigee sur P04, laissee deux lignes plus loin). Plus les tolerances du motif : espaces de tete, insensibilite a la casse. |
| **Gardes** | Un `.dhpt` portant un en-tete de sous-projet reste signale (P05, vrai melange) ; un en-tete absent ou invalide reste signale (P04 sur `.dhps`, P05 sur `.dhpt`). |
| **CI01 -- audit de convention** (#243) | `SetModuleInfo` **n'est pas obligatoire** : son absence ne provoque aucune erreur de compilation -- mais l'information est lue a l'execution par `ModuleInfo`, dont Divalto se sert pour afficher la version du module. Le standard la pose systematiquement, le specifique est **libre**. CI01 est donc un audit de convention : **muette par defaut**, activable par `--rules CI01`. |
| **CI01 -- fenetre de recherche** (#243) | La cause reelle du bruit n'etait pas le type de fichier mais la fenetre des **100 premieres lignes** : un masque decrit d'abord `[masque]`/`[enregistrements]`/`[bloc]`, son bloc `[diva]` (et donc `SetModuleInfo`) arrive bien au-dela. Les cas verifient qu'un masque dont le marqueur est **apres la ligne 100** est desormais muet, et qu'un masque qui en est reellement depourvu reste signale. |
| **Garde-fou du mecanisme** | Le retrait de CI01 du jeu par defaut passe par un ensemble `REGLES_HORS_DEFAUT` cable dans les 9 points de dispatch. Deux cas verifient qu'une regle normale (S01, L01) reste bien active par defaut -- sinon le mecanisme aurait desactive tout le linter en silence. |
| **Retour d'un hook** (#836) | `FReturn('N')` seul dans un hook `Function Char` (`_Av` comme `_Ap`, litteral `'N'` comme `"N"`) ne porte aucun constat de plus que le meme hook rendant `'O'`, ni avec le jeu par defaut ni avec le catalogue entier : le sens de `'N'` est fixe par l'appelant, et en surcharge c'est souvent la bonne forme. La comparaison au temoin attrape une regle qui signalerait le retour sur n'importe quelle ligne. Garde d'une decision : le cas passe avant comme apres, et tombe si une regle se met a le signaler. |
| **R04 -- prefixe a chiffre** | Un `.dhsq` dont le prefixe porte un chiffre (`a5zzcal.dhsq`, forme de 39 des 267 `.dhsq` du standard X.13) n'est pas signale ; la garde : un nom qui commence par un chiffre (`9zzcal.dhsq`) l'est toujours. |

**Verification de discrimination** : jouee contre la version anterieure de `lint_diva.py`,
la suite tombe sur **13 cas** (6 P04, 5 CI01, 1 fenetre x2, 1 severite) et les 16 autres
passent -- ce sont les gardes de non-regression. Mesure faite sur les 29 cas d'alors ; la suite
en compte aujourd'hui 36, et les cas ajoutes depuis (dont les deux gardes #836, vraies avant
comme apres, et les deux cas R04 -- le prefixe a chiffre, qui tombe sur l'etat d'avant, et sa
garde) ne sont pas dans ce compte.

---

## test_casse.py -- S02, L02, L03, L04 (5 cas)

Le compilateur ignore la casse (page « Alphabet ») ; quatre regles cherchaient leur mot dans une
seule graphie (#677). Une source de reference leve les quatre regles (temoin) ; recrite en
minuscules, puis en majuscules, elle doit lever les memes constats. S02 sur `vrai` propose `True`.
Et la decision : S03 est retiree -- la page « Declaration des variables locales » permet une
declaration apres `beginp` / `beginf` --, ni au catalogue, ni dans le moteur.

---

## test_r15_updatewhere.py -- R15 (13 cas)

La documentation reserve `InitForUpdateWhere` a `UpdateWhere` (#579). Les trois formes d'appel (`<inst>.UpdateWhere()`, `UpdateWhere_<Vue>(inst, ...)`,
`<DOM>_UpdateWhere_recordSql(inst, ...)`) et les deux formes d'init ; l'init se compte par routine et
par instance ; casse ignoree ; l'en-tete d'une routine `UpdateWhere_<Vue>_Av` et un commentaire ne sont
pas des appels. Mesure citee : 0 constat sur les 32 `UpdateWhere` du standard X.13. Et la fiche dit
ce que R15 signale a tort (une init faite dans une routine appelee) et ce qu'elle ne voit pas
(`Rec.Inst.UpdateWhere()`, `UpdateWhere_(inst)`, une init posee dans une branche) ; un cas fige ce
dernier silence (init dans un `If`, `UpdateWhere` apres le `Endif` : muet). L'erreur d'execution
rapportee dans #579 n'a pas ete reproduite : un cas garde que ni la page ni le message ne la citent
(il tombe sur la page et le linter d'avant).

---

## test_coherence_catalogue.py

Invariants du **catalogue de regles** lui-meme. La table `RULES` n'est pas lue par le
moteur : elle ne sert qu'a valider les codes passes a `--rules`. Le comportement reel vit
dans les `rule_map` de chaque dispatcher et dans la severite codee en dur de chaque
`check_*`. Rien n'empeche donc les deux de deriver -- et c'est arrive : **`R07` a ete
declaree au catalogue, documentee dans `rules-recordsql.md`, et n'a jamais eu
d'implementation**. Une regle annoncee qui ne s'execute pas est pire qu'une regle absente :
un agent croit disposer d'un controle qu'il n'a pas.

| Invariant | Ce qu'il empeche |
|-----------|------------------|
| Aucune regle **morte** | Une regle declaree dans `RULES` sans etre dispatchee (le cas `R07`) |
| Aucune regle **fantome** | Une regle dispatchee sans figurer au catalogue |
| `RULES['types']` == extensions reellement cablees | Un catalogue qui annonce une portee differente de la portee reelle |
| Severite declaree == severite emise | Une regle annoncee `warning` qui remonte en `error` |
| Aucune regle **V2 declaree dans `RULES`** | La convention du skill : une regle reportee vit dans la page de reference avec la mention `*V2*`, jamais au catalogue actif. C'est celle que `R07` violait. |
| Aucune **nouvelle** regle non documentee | La dette actuelle (9 regles) est **gelee** dans `DETTE_DOC` : le test bloque la 10e. Ne jamais allonger la liste pour faire passer le test -- documenter la regle a la place. Le test signale aussi une regle devenue documentee restee dans la liste. |

**Verification de discrimination** : jouee contre la version anterieure de `lint_diva.py`,
la suite tombe sur **2 cas**, tous deux nommant `R07`.

---

## Convention

- Les fichiers de test sont ecrits en **ISO-8859-1 + CRLF** (comme de vrais fichiers DIVA),
  jamais en UTF-8 : le linter controle l'encodage, un fichier de test mal encode ferait
  remonter des faux constats (P01/D05/E10).
- Les cas lisent la sortie **JSON** du linter (le script prefixe une ligne
  `Analyse de ...` sur stderr, le helper la saute).
- Aucun chemin absolu : tout se passe dans un `tempfile.mkdtemp()` nettoye en `finally`.

## `test_formule_groupbox.py` -- la formule du groupbox compte des LIGNES

| Cas | Ce qu'il rejoue |
|---|---|
| 1 | Une grille 2x2 (4 enfants, **2 lignes**) n'est plus rejetee. Le linter exigeait `4*10+18 = 58` la ou 2 lignes n'en demandent que 38. |
| 2 | Un vrai sous-dimensionnement (4 lignes distinctes, H=40) est toujours attrape -- on ne desarme pas la regle pour supprimer le faux positif. |
| 2b | Le message parle de **lignes**, plus seulement d'enfants. Il citait deja la bonne formule tout en appliquant la mauvaise. |
| 3 | L'extracteur rend `n_lines` **distinct** de `n_children`. Sans ce cas, un `n_lines` qui vaudrait toujours `n_children` ferait passer 1 et 2 par accident. |
| 4 | **Temoin** : rejoue la lecture fautive (compter les enfants) et exige un verdict DIFFERENT sur le fixture du cas 1. Si les deux lectures concordaient, le cas 1 ne prouverait rien. |
| 5 | Un enfant sans `position=` lisible fait retomber `n_lines` sur `n_children` -- repli, pas disparition de la regle. |

**Tombe sur le code d'avant** : 3 cas (1, 2b, 3b), verifie par restauration de la version
`HEAD` de `lint_diva.py` et comparaison d'empreinte.

**Ce que ces cas NE gardent pas, et c'est mesure** : E20 ne se declenche sur **aucun**
masque reel. Sur le pack X.13 -- 2 438 masques, 10 787 `[groupbox]` -- et sur l'ensemble des packs
livres -- 13 161 masques, 56 590 `[groupbox]` : **0 avec un enfant vu** dans les deux cas -- parce que les enfants d'un groupbox sont ses **freres**, au meme niveau
d'indentation, et que l'appartenance est **geometrique**. Les fixtures ci-dessus emploient
la forme imbriquee, la seule ou la regle s'execute. Reparer cela est un changement de
comportement, traite separement.

## `test_message_s12.py` -- le message de remediation nomme le bon caractere

| Cas | Ce qu'il rejoue |
|---|---|
| 1 | S12 se declenche toujours sur une ligne de 260 caracteres. |
| 2, 2b, 2c | Le message **nomme** `\`, ne le double pas, et dit qu'il fonctionne dans un `If`. Le conseil ne nommait aucun caractere : une remontee d'`Erreur 37` employait `_`, qui n'en est pas un (une autre avait une autre cause, `(*)`). |
| **3** | **Temoin** : le fixture fait 250 caracteres bruts et plus de 251 en rendu `expandtabs(4)`. Sans cette verification, le cas 3b passerait pour de mauvaises raisons. |
| 3b | Et S12 ne le signale pas -- le comptage est **brut**, c'est exactement l'ecart de mesure que le partenaire avait dans son propre outillage. |
| 4, 4b | Le `CRLF` final n'entre pas dans le compte ; 252 caracteres, si. |

## Invariant 7 -- les tables du SKILL.md citent toutes les regles

Les six invariants precedents regardent le **code** et les pages de **reference**. Aucun
ne confrontait le **sommaire que lit le partenaire** au dictionnaire. L'invariant 6
cherche le code n'importe ou dans `reference/*.md` : `E20` et `E21` y etaient documentees
en sections, il passait pendant que les tables du SKILL.md s'arretaient a `E19`.

| Verification | Ce qu'elle refuse |
|---|---|
| Toute regle declaree est citee quelque part dans le SKILL.md | Une regle qui n'existe pas pour le lecteur. |
| Listes `Errors` / `Warnings` / `Infos` exactes | Un code absent de sa liste, **ou range sous la mauvaise severite** -- le second cas n'etait mesure par rien. |
| Table « Hors jeu par defaut » exacte | Une regle exemptee absente de sa table (elle restait citee ailleurs dans la page : retirer `S17` de la table passait), ou une regle de la table que le linter applique par defaut. |

**Tombe sur le SKILL.md d'avant** : 4 verifications sur 4, avec les codes exacts
(`E20`, `E21`, `D12`-`D14`, `Z14`).

**Exemption declaree** : `CI01`, `P09` et `S17` sont hors jeu par defaut et traitees dans
leur propre table. L'exemption porte sur les **listes par severite** seules -- elles doivent
rester citees dans la page, et la premiere verification s'en assure. Une exemption qui
couvrirait les deux desarmerait le controle sur ces trois regles.

> **Pourquoi un invariant plutot qu'une generation.** La demande etait de generer ces
> tables depuis le dictionnaire « au build de distribution ». Le devkit n'a pas d'etape de
> build chez le partenaire : il faudrait en creer une, et personne ne la lancerait. Un
> invariant qui **refuse le decrochage** donne la meme garantie, tourne a chaque execution
> de cette suite, et emploie le mecanisme que ce skill utilise deja six fois.

## Invariant 8 -- le nombre de regles annonce

La description du `SKILL.md` disait « 93 anti-patterns connus ... et aux 11 controles qualite
CI » : les 11 `CI` etaient deja dans les 93, comptes deux fois, et aucun cas ne liait ce nombre
au dictionnaire. L'invariant 8 lit « `<N>` regles, dont `<M>` controles » dans la description,
dans le resume du catalogue (`discovering-skills/reference/catalog.json`) et dans
`instructions/CATALOG.md` (quand il est installe a cote : ses deux lignes du skill, trouvees par le
nom `linting-diva-code` -- le paragraphe sous son titre et sa ligne d'index --, pas par leurs mots :
une ligne reformulee ou sans compte tombe ; les accents sont ignores, « 94 règles, dont 11 contrôles »
se lit comme sans accents), et exige `N` = taille de `RULES`,
`M` = nombre de codes `CI`. Tombe sur la description d'avant (pas de compte au format, et 94
« anti-patterns » plus 11 « CI »).

## test_ci03_conditions.py -- CI03, plusieurs Case directs sans composition

La regle d'origine (`.WHERE` sans `AddCondition` dans les 10 lignes) levait **283**
avertissements sur le standard X.13, aucun fonde, et ratait le defaut vecu : des `Case` directs
enchaines, dont seul le dernier s'applique. Chaque cas rejoue la situation d'une issue, sur un
exemple aux noms neutres ; deux gardent une decision, le dernier un defaut ancien du message.

| Cas | Ce qu'il rejoue |
|---|---|
| #765 | Accumulation par `Ajouter_Condition`, injection une seule fois en fin de routine : muet. |
| #775 | `Case` seul suivi d'une lecture, prefixe hors de l'ancienne liste blanche (`Ent_`, `PK`), ou un par branche exclusive d'un `If` ou d'un `Switch2` : muet. |
| #777 | `Case` seul dans une boucle, sans `AddCondition` : muet. |
| #979 | Les deux familles du partenaire -- helper, `Case` directs seuls (`Existe_`, `Pour_Identifiant`) -- et une lecture par un helper maison entre deux `Case` : muet. |
| #982 | Quatre `Case` enchaines dans le `[diva]` d'un masque : **un** constat, qui nomme les quatre et dit que seul le dernier s'applique ; la forme corrigee, dans le meme fichier, est muette, et le bloc `[diva_base]` n'est pas lu. |
| decision | `AddCondition` du meme nom repose en boucle : muet -- il ne s'empile pas (verifie sur la requete generee), et la page le dit. |
| decision | Le message donne la pratique du standard (vider, poser, `AddCondition`), et la page de `coding-diva-advanced` recommande la meme. |
| #612 | Defaut ancien : le message et la fiche CI03 mettaient `RemoveCondition` sur le meme plan que `<XX>_ClearAllCondition` (« la vider d'abord (... ou `RemoveCondition`) ») ; ils disent desormais que l'un retire toutes les conditions, l'autre celle de ce nom seulement. Le cas lit le SENS, pas un libelle : la puce entiere, accents et accents graves ignores, `ClearAllCondition` et « toutes » dans une meme proposition, `RemoveCondition`, « ce nom » et « seul(e)/seulement » dans une autre ; il refuse une portee bornee (« celle du zoom ») et l'ancienne equivalence. Tombe sur le linter et la fiche d'avant. |
| retrait | La fiche CI03 garde le mecanisme (chaque `Case` direct remplace le precedent ; une accumulation sans `AddCondition(nom, var)` final n'injecte rien) sans le recit des defauts vecus de #982 et #163, non reproduits. Tombe sur la fiche d'avant. |

## test_jetons_en_contexte.py -- Z08, Z15, CI08, CI10, F04, R01 lus dans leur contexte

Ces regles cherchaient un jeton sans regarder ou il etait : un `Module` en quotes doubles, un
`CeBin` compare a un nombre, une instance nommee `ScrollBar`, un ticket JSON rendu a l'appelant,
une surcharge de RecordSql. Chaque cas rejoue une issue ou garde une decision, et porte un
temoin qui leve. (Le cas de Z02, regle retiree depuis, est sorti de cette suite :
`test_patron_du_standard.py`.)

| Cas | Ce qu'il rejoue |
|---|---|
| #822 | `Module "GGPMFICSQL.dhop"` (quotes doubles, majuscules) : Z08 muet ; sans Module, un constat qui nomme le module. |
| #921 | `Module x.dhop` sans quotes (Z08) et en quotes simples (Z15) : muets ; un `Module` en commentaire ne declare rien. |
| decision | Z15 cherche le module qui definit la fonction, sans le deduire du nom de la cible : `Find_C3` sans aucun module leve (l'appel ne compile pas) et nomme `cctmchkc3.dhop`, trouve par `--search-dir` (un module qui la definit) ; un module declare nomme `<ff>tmchk<cible>` dont la source est introuvable est cru sur son nom, quelle que soit sa famille (`CCTMCHKC3`, `pvtmchkpar`, `cctmchkcets`), `Gttmchkc3` compris (la regle ne sait pas s'il existe : la compilation le refuse, `Erreur fatale 8`) ; dans `cctmchkc3.dhsp` lui-meme : muet -- ni constat ni `non_verifie`. |
| decision | `Module "gttmchkt108.dhop"` declare : sa source lue par `--search-dir` ne definit pas `Find_T108` en public, un constat qui le dit ; source introuvable : cru sur son nom, muet. |
| decision | Une `Find_` definie dans un fichier inclus, publique ou privee (l'inclusion est textuelle) : muet ; un inclus qui ne la definit pas : un constat. |
| decision | `Find_C6`, qu'aucun module ne definit : un constat, le compilateur le refuse (Mot inconnu) ; avec un fichier inclus introuvable : `non_verifie`, pas de constat. |
| decision | `Find_Compte`, defini dans la source de `cctmchkc3` declare : lue par `--search-dir`, muet ; sans `--search-dir`, source du module introuvable : `non_verifie` ; une `Find_` commentee ou privee dans la source ne compte pas ; aucun module declare : un constat. |
| decision | Un `Module` declare dans un fichier inclus vaut declaration (`--search-dir`) ; inclus introuvable : `non_verifie`, pas de constat. |
| decision | Le graphe fait foi : une fonction `GG_` exposee par `gtpmdial` ; une procedure appelee sans parenthese ; chaque constat nomme ses modules. |
| #975 | Instance, parametre et `ScrollBar` d'un autre dictionnaire : muets ; le type `ScrollBar` de `DDSYS.dhsd` : CI10. |
| #978 | `CeBin` compare a un nombre : muet ; a une chaine : CI08. |
| decision | `Ce` jugee a sa Nature lue au dictionnaire ; dictionnaire introuvable : `non_verifie`. |
| #1012 | Ticket rendu par un parametre `&` : muet ; ouverture en boucle sans fermeture : F04 a sa ligne. |
| decision | Ticket rendu par `FReturn(x)` : muet ; la fermeture d'une autre routine ne compense pas une fuite. |
| decision | Ticket ouvert dans une boucle (`Do`..`Wend`, `For`..`Next`) puis rendu par `freturn` ou `&` : F04, seul le dernier est rendu. |
| #968 | Surcharge (`OverWrite=`) sans filtre dossier : muette ; standard sans filtre : R01 ; dossier en parametre : muet ; une jointure `X.Dos = Y.Dos`, un `SwitchSql` qui ne filtre pas, un `OverWrite` vide : R01. |
| decision | `; Pas de MZ.Dos` dans le `<WHERE>` fait taire R01 ; hors du `<WHERE>`, non ; un filtre en commentaire de fin de ligne ne compte pas ; un fichier sans `<WHERE>` reste muet. |
| decision | Aucune table du `<FROM>` n'a de champ `Dos` (lu au dictionnaire voisin) : R01 muet ; dictionnaire introuvable : `non_verifie`, qui nomme la table ; R02 muet sur une surcharge. |

## test_recopie_plus_courte.py -- S13, un champ recopie dans un champ plus court

Un compteur de 14 chiffres recopie dans un champ de 4 recoit 0 au-dela de 9 999, sans erreur ni
message (#656). Fixtures fabriquees (un faux standard, le dictionnaire de l'integrateur, un
traitement), lancees par le CLI. **13 cas sur 20** tombent sur le code d'avant ; les sept
autres sont des temoins de silence (decimales, elargissement, etiquette de depassement, meme
Nature, `10,2` vers `7,0`, alphanumerique vers numerique, ligne commentee), qui passent
forcement sans la regle.

| Cas | Ce qu'il verifie |
|---|---|
| #656 | `14,0` vers `4,0` : S13, et le message dit 0 (des `#` sous `SharpOnOverflow`) ; vers un champ **renomme** du dictionnaire de l'integrateur : S13 aussi. |
| decision | S13 est un avertissement : il ne bloque pas. |
| | Un libelle de 40 vers 20 : S13, tronque a droite. |
| decision | Des decimales en moins (`10,2` vers `10,1`) : muet -- l'arrondi est documente. |
| decision | Une Nature `N,D<m>` (decimales variables) : non comparee, dite dans `non_verifie`. |
| | Vers un champ plus large : muet ; avec une etiquette de depassement : muet ; meme Nature : muet. |
| | Non verifies et comptes : un enregistrement non declare dans le fichier, un champ absent de sa table, une instance declaree sur deux tables (52 au standard). |
| | La virgule occupe une position (page « Natures ») : `10,0` vers `10,2` garde 7 chiffres entiers sur 10, S13 ; `8,0` vers `10,2` (7 contre 8), S13 ; `10,2` vers `7,0` (7 contre 7), muet. |
| | Un champ indice (`inst.champ(i)`) : compte dans `non_verifie`, pas compare (3 523 lignes du standard). |
| | Alphanumerique vers numerique : une conversion, muet. |
| | Commentaire en fin de ligne (651 recopies du standard) : comparee ; ligne commentee : non lue. |
| | Une instance qui ne porte pas le nom de sa table (`Record ... Src Autre`) : resolue. |
| | Le dictionnaire du standard ailleurs : `non_verifie` sans `--search-dir`, S13 avec. |
| defaut ancien | La fiche S13 donne l'exemption pour une etiquette de depassement apres `A`, `T` ou `S`, comme le code (elle ne citait que `A`). |

Ces derniers cas viennent des mutations : sept des quatorze mutations de la regle survivaient au
premier jeu de cas (meme Nature signalee, partie entiere prise pour la largeur, types melanges
compares, commentaire de fin de ligne, instance prise pour sa table, champ hors de la table,
instance ambigue). Et un cas garde ce qu'aucune mutation ne pouvait voir : la
formule de la partie entiere (`N - M`) etait fausse des qu'il y a des decimales, et le cas qui
la gardait **figeait l'erreur** -- une mutation ne s'ecarte que de ce que le code fait, jamais
de ce que la documentation dit.

## test_modules_et_sections.py -- S14, E22, S16 (25 cas)

Ce que le compilateur refuse autour des modules : un module qui se declare lui-meme par le commun
qu'il inclut (S14, #908), un `Module` de `[diva_base]` appele dans `[diva]` (E22, #992), un
`Return` sans `Gosub` (S16, #992). **14 cas sur 25** tombent sur le code d'avant ; les onze
autres sont des temoins de silence (Include commente, ligne `Module` commentee dans le commun --
le contournement du partenaire --, nom prefixe, Module redeclare -- avec ou sans source --, champ,
variable (avec ou sans `Public`), instance de `Record` ou parametre nomme homonymes d'une routine, `Return` d'un sous-programme).

| Cas | Ce qu'il verifie |
|---|---|
| #908 | Le module inclut le commun qui le declare : S14 sur la ligne `Include`, en erreur, qui conseille de retirer l'`Include` (decision) ; par un inclus d'inclus, le message nomme le fichier qui porte la ligne `Module` ; en direct aussi. |
| | Include commente, ligne `Module` commentee dans le commun (`;` ou `;*` -- `//` n'est pas un commentaire DIVA), nom qui n'est qu'un prefixe : muets ; inclus introuvable : `non_verifie`. |
| #992 | `Give_Cli` appele dans `[diva]`, son `Module` seulement dans `[diva_base]` : E22, en erreur (decision), dans un masque d'impression (`.dhsi`) aussi ; `Module` redeclare, champ `Fiche.Give_Cli`, variable `Give_Cli` declaree dans `[diva]` (avec ou sans `Public`), instance de `Record` `Give_Cli`, parametre nomme `Give_Cli = 1` : muets ; source du module introuvable, ou `Module` de `[diva]` sans source : `non_verifie`. |
| #992 | `Return` sans `Gosub` : S16 en erreur (decision), qui dit `PReturn` en procedure et `FReturn` en fonction ; dans le bloc `[diva]` d'un masque aussi ; le `Return` d'un sous-programme : muet. |

## test_parametre_adresse.py -- S15 (24 cas)

Un calcul ou un litteral passe a un parametre declare par adresse (#629). **10 cas sur 19** tombent
sur le code d'avant. Dans un masque, seul le bloc `[diva]` est lu. Deux cas gardent ce que la
mesure au standard a appris : des arguments separes par une **espace** (`Zz_Controle(wD wF, 1)`)
et une concatenation **entre crochets** restent bien comptes -- sinon un litteral glisse sur le
parametre par adresse, comme sur 13 appels du standard qui compilent. Le resultat d'une fonction
passe par adresse est muet (decision : il compile). Trois cas gardent aussi :
des arguments **nommes** se rattachent par leur nom (un calcul nomme pour le parametre par adresse,
place en second, est signale ; le meme ordre avec une variable est muet), et la routine **privee**
d'un module n'est pas lue. Et un argument positionnel qui suit un argument nomme n'est pas
rattache par son rang : le standard en ecrit, et la page ne dit pas quel parametre le recoit.
Deux cas gardent les instructions natives dont le prototype documente marque `&` : une
concatenation passee a `SortCompare` est signalee (sa page l'interdit), `DictionaryNext` avec
des variables est muet.
Deux cas viennent de #559 : un module declare dont le source est introuvable va dans
`non_verifie` (le linter ne peut pas lire ses `&`), et rien n'y va quand le source est trouve.
Deux cas gardent un retrait (#629, #819) : les numeros d'erreur rapportes par ces issues n'ont pas
ete reproduits -- ni le message (litteral, calcul, `XmeListSetOffset`) ni la page ne les citent ; les
deux tombent sur le linter et la page d'avant.
Un cas garde un defaut ancien : la ligne `--search-dir` du `SKILL.md` cite S15 parmi les regles qui
en dependent.

## test_declarations_orphelines.py -- S17 et E13 (18 cas)

S17 (#1031) hors jeu par defaut (decision), le piege `s1` / `S1_SQL`, les declarations publiques
et les fichiers sans routine non juges, l'inclus qui consomme la declaration. Et E13, qui cherchait
l'alias dans tout le fichier, sa propre declaration comprise : elle ne s'etait jamais declenchee.
**10 cas sur 18** tombent sur le code d'avant ; les huit autres sont des temoins de silence. Un
alias seulement contenu dans un autre nom (`ZZ` dans `ZZT`) est signale : le mot entier compte. Et
deux bornes sont gardees : les membres d'une `Structure` ne sont pas des
donnees du module (la declaration qui la suit reste jugee), et un fichier **inclus par un autre source** du repertoire n'est pas juge (un
temoin montre qu'il l'est, seul).

## test_code_sortie.py -- le contrat de sortie, et le lint d'une sauvegarde (18 cas)

| Cas | Ce qu'il rejoue | Nature |
|---|---|---|
| 1 a 1c | **#687** : 0 erreur et des avertissements, ou une information seule, sortent en 0 -- et les avertissements restent dans le rapport ; la page ecrit le contrat 0 / 1 / 2. Le linter sortait en 1 des le premier constat, alors que la page dit les avertissements « pas bloquants ». | comportement, ancrage |
| 2 a 2d | **#891** : `--fail-on warning / error / info` ; une erreur sort en 1 ; une regle qui plante sort en 2 avec un message qui nomme l'endroit, fichier et ligne (elle sortait en 1 avec une trace Python, comme « une erreur trouvee ») ; fichier introuvable : 2. | comportement ; 2b, 2d gardes |
| 3, 3b | **#688** : `x.dhsp.devkit.bak` est linte sous le nom `x.dhsp` et rend le meme rapport que l'original, sur trois regles qui lisent le nom (S14, R04, D11) ; la sauvegarde d'un fichier non DIVA reste refusee. | comportement ; 3b garde |
| 4 | **#632** : un suffixe libre (`x.dhsp.bak_refnum`) aussi -- et S14 y reste (forcer le seul type le perdait : un faux 0). | comportement |
| D1 | Decision : par defaut, seules les erreurs font echouer ; l'aide le dit. | comportement |
| E1 a E4 | `--rules` sans aucun code connu sortait en 0 sans rien verifier (2 maintenant) ; le total du format texte ne comptait pas les infos ; l'aide oubliait `.dhsi`, `.dhse`, `.sql` ; la ligne CI01 de la page etait tronquee. | comportement, ancrage |
| E5 a E7 | Des codes `--rules` connus dont aucun ne s'applique au type (`CI07` sur un `.dhsp`) rendaient un vert sans rien verifier (2 maintenant) ; un nom sans radical (`.dhsp`, `..dhsp`, `...dhsp.bak`) doit dire « extension non supportee » en nommant ce qui est refuse (le message etait vide pour `..dhsp`), ni « erreur interne » ni une trace en code 1 ; `--severity warning` avec le seuil par defaut ne peut jamais echouer, et stderr le dit. | comportement |

**Tombe sur le code d'avant** : 15 cas sur 18. Les 3 gardes (2b, 2d, 3b) passent dans les deux
etats.

## test_audit_repertoire.py -- l'audit d'un repertoire, la synthese, les compagnons (21 cas)

Les valeurs attendues viennent du **mode fichier**, lance fichier par fichier (le contournement du
partenaire), jamais de constantes.

| Cas | Ce qu'il rejoue | Nature |
|---|---|---|
| 1 a 1g | **#969** : `--path <repertoire>` rend, fichier par fichier, le rapport du mode fichier ; code d'audit ; synthese par regle (constats et fichiers touches) ; tout fichier est analyse, ignore avec sa raison (extension, sauvegarde, nom en point) ou compte comme compagnon ; sans `--recursive` les sous-repertoires sont comptes ; avec, `_back` et `.git` ne sont jamais parcourus ; `--extensions`, `--exclude-pattern` (casse ignoree) ; un masque et un `.dhps` dont le nom CONTIENT `_base` sont analyses. | comportement |
| 1h | Un sous-repertoire illisible etait saute en silence (il est en echec, code 2) ; une jonction etait suivie, hors de l'arborescence ou en boucle sur elle (elle est comptee, pas suivie). | comportement |
| 2, 2b | **#997** : `--format summary` (perimetre, fichiers, constats a verifier, regles par severite, fichiers charges, sans le mot « conforme ») ; `--format text`. | comportement |
| 3 a 3e | Code d'audit : avertissements seuls 0 (1 avec `--fail-on warning`) ; rien d'analysable 2 ; `--rules` sans regle pour ces fichiers 2 ; un fichier qui fait planter une regle est liste en echec et l'audit continue (2, ou 1 si une erreur ailleurs, avec un avertissement). | comportement |
| D1 a D1d | Decision : en audit, les compagnons `<masque>_base` (casse ignoree) ne sont pas analyses, ils sont comptes et listes, la synthese renvoie au controle des couples -- pour les seuls `.dhsf`, les `.dhsi` y etant listes sans etre examines (#885) ; `--include-base` les analyse ; nomme dans `--path`, un compagnon est analyse et stderr le dit. | comportement |
| D3 | Decision : « a verifier, la compilation fait foi » -- dans la page et les sorties ; plus de « bugs garantis » ni de « fichier conforme ». | ancrage, comportement |

**Tombe sur le code d'avant** : 20 cas sur 20 ; D1d, ajoute ensuite, tombe sur le renvoi d'avant.

## test_compagnons_herites.py -- une surcharge ne rapporte pas les defauts du standard (11 cas)

| Cas | Ce qu'il rejoue | Nature |
|---|---|---|
| 1 | **#996** : un pack avec un compagnon et une surcharge non modifiee ne rapporte aucun defaut du standard. | comportement |
| D2 a D2f | Decision : un constat present a l'identique dans le compagnon est herite -- retire, compte, sans effet sur le code ; le numero de ligne ne compte pas (E09 cite une autre ligne) ; ce que le partenaire ajoute reste rapporte, et seulement cela ; apparier, pas compter (deux constats identiques, un seul herite) ; sans compagnon, tout est rapporte et le rapport dit pourquoi ; la synthese compte herites et surcharges. | comportement ; D2e garde |
| D2g | Seules les regles de mise en page s'heritent -- un constat sur le code `[diva]` (S16), qui dans une surcharge est celui du partenaire, reste rapporte meme s'il existe a l'identique dans le compagnon. | comportement |
| E2 | Defaut ancien : E09 comptait comme ID d'objet une affectation du code `[diva]` (`ZzRs.Id = 5`) ; il ne lit plus que la description du masque, y compris apres un bloc `[diva]` non referme, et une ligne de code qui commence par `[` n'est pas prise pour une section -- ce qui rend vrai le critere « une regle de mise en page ne lit pas le code ». | comportement |
| E1 | Defaut ancien : la page decrivait E08 « manquant en fin de fichier », la regle verifie la presence de `[diva_base]`. | comportement, ancrage |

**Tombe sur le code d'avant** : 10 cas sur 11. La garde D2e (un masque ordinaire n'a pas de
`herites_du_standard`) passe dans les deux etats.

## test_audit_candidats.py -- les candidats d'un audit d'optimisation (21 cas)

| Cas | Ce qu'il rejoue | Nature |
|---|---|---|
| 1 a 2b | **#1011** : deux modules identiques a ~97 % sont un doublon candidat (code 0 : a verifier, pas une erreur) ; marque `doublon-voulu` des deux cotes : ecartee et comptee ; d'un seul cote : rapportee avec une note ; un `Select` dans une boucle est candidat, avec sa boucle ; un module `jetable` : sa lecture est ecartee. | comportement |
| 1d | 21 copies identiques ne donnaient aucun doublon (une ligne portee par plus de 20 modules n'etait pas indexee) -- un groupe maintenant ; deux copies identiques, une seule entree. | comportement |
| 1e | Dans un groupe de copies identiques, seule la premiere par ordre alphabetique portait les paires avec les voisins -- marquee jetable, elle effacait le doublon des autres copies. | comportement |
| 1f | Deux groupes de copies voisins donnent UNE entree (15 + 15 donnaient 225 paires) ; les marques doublon-voulu s'appliquent au groupe -- chaque fichier nomme un fichier de l'autre groupe. | comportement |
| 3, 3b | Une lecture dans une boucle : `Seek_<vue>`, la condition d'un `Do While` ou d'un `Until` (reevaluee a chaque tour), la borne d'un `For` imbrique -- ni `ReaderNext`, ni une methode de `.Where`/`.OrderBy`, ni une chaine, ni une lecture hors boucle, ni la borne d'un `For` de premier niveau ; `lecture-en-boucle-voulue` (casse et espaces libres) ecarte la lecture qui la suit, pas la suivante. | comportement |
| 3c a 3e | Les fonctions d'acces d'un Module Check (`Give_`, `Find_`...) sont des lectures, pas `Select_` (un rappel dans le standard) ; dans un masque, seul `[diva]` est lu, ni `[diva_base]` ni un compagnon ; une marque suivie d'un texte libre est reconnue, et des commentaires (`;`, `;*`) peuvent la separer de la lecture ; une marque ecrite avec `//` n'en est pas une (3g) : `//` n'est pas un commentaire DIVA, elle est rapportee. | comportement |
| 3f | Une marque posee hors du bloc `[diva]` d'un masque etait ignoree en silence -- elle est rapportee. | comportement |
| D4 a D4e | Decisions : une marque inconnue ou posee apres du code est rapportee ; compagnon, sauvegarde, fichier en point comptes avec leur raison ; pas de verdict (2) avec la raison de l'outil -- pas seulement le code, qu'un script absent rend aussi ; la page documente les trois marques `devkit:` ; `--recursive` ne parcourt jamais `_back` ni `.git`, et sans lui les sous-repertoires sont comptes. | comportement, ancrage |
| D4f | Un repertoire illisible est en echec, une jonction n'est pas suivie. | comportement |

**Tombe sur le code d'avant** : 21 cas sur 21 (l'outil n'existait pas).

## test_commentaires.py -- un commentaire DIVA : `;` et `;*`, jamais `//` (4 cas)

« Le caractere ; indique que tout ce qui suit dans la ligne est a considerer comme etant un
commentaire » (Manuel de reference Diva) ; le standard X.13 a 562 968 lignes de `.dhsp` en `;`
et aucune ligne de source en `//`. Le linter disait l'inverse : `is_comment_line` ne reconnaissait
que `//`, `strip_comment` et l'analyseur de structure prenaient `//` pour un commentaire. Defaut
ancien. Sur le standard entier, la correction ne change aucun constat (mesure) : les regles
retiraient deja le `;` par `strip_comment`. Ces cas gardent donc le contrat des fonctions.

| Cas | Ce qu'il garde | Nature |
|---|---|---|
| 1 | `is_comment_line` : `;` et `;*` (apres des espaces) sont des commentaires, `//` non. | contrat |
| 2 | `strip_comment` : retire `;` hors chaine et la suite ; `// x ; y` garde `// x `. | contrat |
| 3 | L'analyseur de structure saute `;` et `;*`, pas `//`. | contrat |
| 4 | La page ne presente plus `//` comme un commentaire DIVA. | ancrage |

**Tombe sur le code d'avant** : 4 cas sur 4.

## test_decoupage_lignes.py -- un 0x85 dans un commentaire ne change rien (3 cas)

`str.splitlines()` coupe aussi sur l'octet 0x85 (une ellipse saisie sous Windows dans un commentaire), 0x0B, 0x0C, 0x1C a 0x1E et un CR nu ; le script decoupe desormais sur LF seulement, comme l'outil de lecture et Grep (#746). Chaque cas compare la sortie sur un fichier portant l'octet a celle de son temoin, ou l'octet est remplace par `x` : la ligne d'un constat CI09 de `lint_diva.py` ; la ligne d'une lecture dans une boucle et l'absence de faux candidat dans `audit_candidats.py`.

## test_ci06_groupby.py -- CI06 se declenche, RecordSql par RecordSql (3 cas)

CI06 (GROUP BY avec INSERT/UPDATE/DELETE=YES) cherchait `<FROM>(.*?)</FROM>` : les attributs sont dans la balise ouvrante et aucun `.dhsq` du standard n'ecrit `</FROM>` -- la regle ne pouvait pas se declencher. Elle juge maintenant chaque RecordSql sur son propre `<GroupBy>` et son propre FROM.

| Cas | Ce qui est verifie | Nature |
|-----|--------------------|--------|
| 1 | GROUP BY et `Insert=Yes` dans le meme RecordSql : CI06 sur la ligne du FROM | contrat |
| 2 | Temoin : un RecordSql modifiable et un RecordSql d'agregat `Insert=No` dans le meme fichier ne levent pas | contrat |
| 3 | La page des regles RecordSql donne les types de parametre de la grammaire (`char`, `int`, `date`, `dh` et leurs listes), ni `bool` ni `float` | ancrage |

**Tombe sur le code d'avant** : 2 cas sur 3 (le temoin passe dans les deux etats). Sur le standard X.13, la regle corrigee leve sur un seul RecordSql (`ccrsvtl.dhsq`, `VTLPIECEBAL`).

## test_recordsql_consomme.py -- R09, R10, R11 : un RecordSql et ses consommateurs, une surcharge et sa base (5 cas)

#1002 : un RecordSql renomme, des consommateurs qui portent l'ancien nom, et une compilation qui le dit
tard et mal (aucune ligne pour un ecran ; mesure sur un vrai projet : la compilation qui echoue
ecrase l'objet de l'ecran). #1025 : une surcharge que la base ne charge pas.

| Cas | Ce qui est verifie | Nature |
|-----|--------------------|--------|
| 1 | #1002, un module : l'ancien nom est signale a sa ligne (R09, avec les noms definis) ; la casse seule, un nom defini dans la seule surcharge et une ligne commentee restent muets ; un `.dhsq` introuvable va en `non_verifie` | contrat |
| 2 | #1002, un masque : le `[enregistrements]` et le `[diva]` sont lus, le `[diva_base]` jamais | contrat |
| 3 | Decision : un masque d'impression aussi ; R09 dans la liste des erreurs du SKILL.md ; le skill de compilation dit ce que la mesure a montre | contrat, ancrage |
| 4 | Une macro `Define` qui nomme un RecordSql absent : R10, un avertissement, pas une erreur | contrat |
| 5 | #1025 : surcharge que la base nomme autrement, ou ne nomme pas -> R11 ; la bonne surcharge est muette ; base introuvable -> `non_verifie` ; la base dont la surcharge declaree n'existe pas n'est pas en defaut | contrat |

---

## test_patron_du_standard.py -- M02, Z02, Z11 : ce que le standard ecrit ne leve plus ; D01 / D02 retirees (22 verifications)

Trois regles levaient sur le code que le standard X.13 et le gabarit de `generating-objet-metier`
ecrivent. **M02** ne cherchait que `= INIT`, qu'aucun des 1 264 Module Check du standard ne porte
(1 263 constats) : elle reconnait `Initialize_<entite>_New(<X>_INIT)` (1 202 Module Check, et le
gabarit), et ne leve que si un record `<X>_INIT` est declare et cite -- 1 constat sur le standard.
**Z11** et **Z02** sont retirees : ni la documentation Divalto (recherche X.13) ni le standard
n'exigent un PostFetch apres un `Seek_*` (4 024 constats), et la page « Zoom.Ok » dit que la donnee
est testee au retour de la procedure (1 208 constats). La fiche de chaque retrait est dans `reference/rules-architecture.md`.

| Cas | Ce qu'il verifie |
|---|---|
| 1, 4 | M02 : `Initialize_<entite>_New(<X>_INIT)`, en casse quelconque, ne leve pas. |
| 2, 3 | M02, temoins : le record cite et jamais initialise leve, et le constat nomme le record ; une initialisation en commentaire ne compte pas. |
| 5, 6 | M02 : un module commun sans record `<X>_INIT`, ou un record declare et cite nulle part, ne leve pas. |
| 7, 8 | Z11 et Z02 ne sont ni au catalogue ni dans le moteur ; `--rules Z11` / `--rules Z02` sortent en 2. |
| 9, 10 | Au jeu par defaut, le patron `ret = Seek_*` d'un Module Check et la structure « tester l'acceptation » d'une surcharge ne levent ni Z11, ni M02, ni Z02. |
| 11, 12, 13 | La page ne range plus Z02 ni Z11 dans sa table et dit pourquoi ; la ligne M02 nomme la forme reconnue ; le SKILL.md ne les cite plus. |
| 14, 15 | `evals.json` ne cite que des fichiers qui existent, et n'attend plus Z02 ni Z11. |
| 16 | Aucun fichier du skill ne porte un numero interne dans son nom. |
| 17 | Aucun nom n'est assigne deux fois au niveau du module de `lint_diva.py` (repris de l'ancienne suite de Z11 : `_PROTO` l'etait, et Z08 lisait la seconde valeur). |
| 18, 19 | D01 / D02 retirees : ni au catalogue ni dans le moteur ; `--rules D01,D02` sort en 2. Elles ne lisaient que des lignes `<nom>=<position>,<taille>`, forme qu'aucun dictionnaire Divalto n'a (0 constat sur les 27 du standard X.13). |
| 20 | `reference/rules-project.md` ne range plus D01 / D02 dans sa table, dit pourquoi elles sont retirees et renvoie a `validate_dhsd.py` (DICT01, DICT02) ; le SKILL.md ne les cite plus. |

Rejouee contre le skill d'avant, la suite tombe sur 20 de ses 22 verifications (le temoin 2
aussi : le constat levait, sans nommer le record) ; le temoin 3 et la verification 17 passent avant
comme apres.

---

## test_r12_boucle_reader.py -- R12, `Init()` ou recherche sur l'instance d'un Reader, dans sa boucle (9 cas)

#967 : une instance sert de Reader et, dans la boucle, la meme instance est remise a espaces,
reconditionnee et relue pour une recherche secondaire -- la ligne courante est remplacee, et le lint
ne disait rien. Mesure sur le standard X.13 (4 541 `.dhsp`, 857 boucles qui lisent un Reader) : un
seul constat, une relecture de la ligne courante par sa propre cle avant sa mise a jour.

| Cas | Ce qu'il verifie |
|---|---|
| #967 | Le schema du partenaire (noms neutres) : `Init()` et `Select()` sur l'instance du Reader, dans sa boucle, sont signales a leur ligne ; le temoin -- la meme recherche sur une instance dediee -- ne leve rien. |
| decision | Les conditions seules, `GetCount`, `ReaderOpen` et `ReaderSelect` (methode, `DirectReaderSelect`, `ReaderSelect_<Nom>`, `PagingReaderSelect_`) dans la boucle ne sont pas signales : la documentation dit que `ReaderSelect` rend l'identifiant d'un Reader, pas qu'il charge une ligne. |
| temoin (limite) | Un second Reader ouvert sur la meme instance dans la boucle (`ReaderSelect` sous un autre identifiant, puis son `ReaderNext`) : 0 constat -- la regle ne le voit pas, et la page de R12 le range sous « Non vu » (le cas le verifie). |
| temoin | Une chaine ou un commentaire qui nomme `Init()` ou `Select()` dans la boucle : rien (les chaines sont neutralisees comme dans les autres regles). |
| couverture | En-tete `Do While` (methode d'instance) et `Loop`, `Do` seul avec le `ReaderNext` avant le `While`, premiere ligne lue juste avant la boucle, boucle imbriquee sur une autre instance, `Repeat ... Until ReaderNext` ; un `Init()` place avant le `ReaderNext` du tour n'est pas signale. |
| decision | Un avertissement, declare et emis : une relecture de la meme ligne par sa propre cle est signalee aussi, la regle ne sait pas si la ligne change. |
| decision #608 | Un `OR` accumule puis un `AND`, sans parentheses : aucun constat, toutes regles par defaut -- la page explique le piege, le linter ne le signale pas. |
| page | La ligne R12 de `reference/rules-recordsql.md` (severite), sa section (ce qui n'est pas signale, la fenetre, ce qui n'est pas vu, la mesure) et la liste Warnings du `SKILL.md`. |
| retrait | La section R12 garde le mecanisme (citation de la page « Init », exemple `gttmwea000.dhsp` du standard) et ne raconte plus le defaut de #967, non reproduit. Tombe sur la page d'avant. |

Les cas #967, couverture, severite et page tombent sur le linter d'avant (R12 n'existait pas) ; les
deux decisions « rien n'est signale » et le temoin des chaines passent avant comme apres (le temoin du
second Reader tombe sur la page d'avant, qui ne range pas la limite) : ils
gardent une decision ou une limite, ils ne corrigent rien.

---

## test_erreurs_compilation.py -- les erreurs de compilation vues avant la compilation (17 cas)

Chaque cas rejoue la situation d'un partenaire, noms neutres, avec son temoin juste. Mesure de chaque
regle neuve sur le standard X.13 : 0 constat (detail dans `reference/rules-syntax.md` et
`reference/rules-recordsql.md`).

| Cas | Ce qu'il verifie |
|---|---|
| #551 | R09 lit `RecordSql <x>.dhoq <instance>` **sans guillemets** (le nom d'instance pris pour le nom du RecordSql : Erreur fatale 9) ; la forme a trois mots ne leve rien ; le message nomme la seconde cause ; une macro `Define` sans guillemets reste R10, pas R09. |
| #646 | R14 : colonne typee sans `Name=` sous `ZoomOptimize=yes`, ligne logique continuee par `\` comprise ; avec `Name`, `CAST(... AS VARCHAR(n))`, et hors `ZoomOptimize` : rien. Le message dit la regle documentee, sans le message d'erreur rapporte (non reproduit). |
| #991 | S18 : une `Function` ouverte par `Beginp` et fermee par `Endp`, dans un `.dhsp` et dans le `[diva]` d'un masque ; le `[diva_base]` n'est pas lu. Ni le message ni la description de la regle ne promettent l'Erreur 87 et sa cascade, observees chez un partenaire et non reproduites. |
| #1027 | S18 : `FReturn` dans une `Procedure` (avec et sans valeur) et `PReturn` dans une `Function` ; une chaine ou un commentaire qui nomme `FReturn`, et les routines justes : rien. Ni le message ni la description de la regle ne promettent l'Erreur 79, observee chez un partenaire et non reproduite. La regle reste : elle repose sur le manuel (pages « Beginf/Endf Beginp/Endp », « Preturn », « Freturn ») et ne leve rien sur les 10 340 fichiers du pack X.13 (mesure du 2026-11-04). |
| #1006 | R13 : un champ masque pour SQL (4e drapeau du `[CHAMP]`, ou redefini par le `[PROPLOC]` de la table) cite dans un `<SELECT>`, le message disant la documentation sans le message d'erreur rapporte (non reproduit) ; le champ groupe qui porte la colonne et un alias inconnu : rien ; dictionnaire introuvable : `non_verifie`. |
| #1006 | R13 : le cas meme de l'issue -- la table d'un autre dictionnaire que le dictionnaire par defaut, prefixee dans le `<FROM>`, et son alias de jointure, signales ; un alias homonyme dans un autre RecordSql du fichier, qui designe une autre table : rien (les alias se lisent par RecordSql). Deux formes du standard, chacune dans son RecordSql : le prefixe entre apostrophes ou guillemets (`'<dico>.dhsd' <TABLE>`, 55 lignes au standard) et l'alias d'une section `<JOIN01>` (118), signales. |
| #1026 | S19 : `1 sMsg S` et `1 Message 80` (Erreur 94, refus mesure) ; `wLib` : rien ; le `[diva]` d'un masque lu, le `[diva_base]` non ; le message ne promet plus de cascade (non reproduite). |
| #922 | Une constante d'`Include` absente d'une surcharge : lint a 0 erreur (le linter ne resout ni `Include` ni constantes), et « Interpretation du rapport » du `SKILL.md` le dit. |
| Erreur 56 | R11 : le message dit l'Erreur 56 de la compilation et le nom canonique peut-etre pris, plus « elle compile » ; la section R11 de la page aussi. |
| decision | Aucune regle ne vise l'Erreur 93 (structures publiques d'un objet) : la configuration de #594 ne leve rien. |
| decision | S19 suit la mesure par compilation (145 instructions declarees en variable de module : 144 refusees, `affectation` acceptee) : `1 affectation S` n'est pas signale, `smsg`, `Message`, `Init` le sont ; la liste du code est la liste mesuree, nom pour nom -- les 144 refuses recopies dans le test comme donnee de reference datee (`S19_REFUSES_MESURE`) : un nom echange, qui garderait le compte, fait tomber le cas. |
| decision | La liste de S19 compte les 144 instructions refusees et aucune fonction native ; `1 Index S`, `1 Count`, `1 Today` : rien. |
| defaut | S04 voit `Public Function` / `Private Function` et nomme la fonction, pas son type de retour (au standard : 70 757 declarations lues au lieu de 4 767, 0 constat). |
| limites | Les formes que R14 (`ZoomOptimize` sur une ligne de suite de la balise) et S19 (groupe sans type) ne lisent pas sont ecrites sous « Non vu » des pages de regle, avec leur mesure au standard (aucune occurrence). |
| defaut | R05 lit `<DICTIONARYSQL` sans casse (11 faux avertissements au standard) ; un fichier sans balise reste signale. |
| defaut | Aucun exemple des pages du linter ne declare un identifiant au nom d'une instruction : la fiche S17 montrait `1 Init 1,0 = ...` (le standard ecrit `InitModule`) ; seule exemption, `1 sMsg S`, le contre-exemple de la fiche S19. |
| retrait | Aucun message d'erreur rapporte par un partenaire et non reproduit (Erreurs 30, 33, 35, 41, 73, 101, 0x3049, Warning 5), ni vecu presente comme un fait, dans toutes les pages (`reference/*.md`), tous les scripts (`scripts/*.py`), le `SKILL.md` et les evals ; les descriptions de R08, R13, R14, R15, S15 et les messages emis par R08 et S15 non plus. Tombe sur l'etat d'avant. L'Erreur 56 (essai), l'Erreur 94 et la fatale 9 (mesurees) restent. |

Rejoue contre l'etat d'avant ces cas : 15 cas tombent ; la decision « aucune regle ne vise l'Erreur 93 »
passe avant comme apres -- elle garde une decision, elle ne corrige rien.

## test_snippet_borne.py -- le snippet ne deborde pas de la procedure qu'il annonce (5 cas)

#453 : un commentaire `; = K_RETURN` lu dans une AUTRE procedure du meme fichier a ete pris pour une
preuve sur la procedure etudiee. `extract_snippet` (`_structural_parser.py`, canonique ici, vendore
dans `searching-erp-sources` et `reviewing-erp-doc`) reproduisait le piege : pour une procedure plus
longue que la fenetre, il centrait le snippet sur la ligne et ne le bornait qu'au fichier.
Mesure sur le standard X.13 : 212 640 lignes sur 1 889 474 (11,3 %) -> 0.

| Cas | Ce qu'il garde | Nature |
|---|---|---|
| 1 | La fenetre s'arrete a la fin de la procedure : le commentaire de la voisine n'y est pas. | #453 |
| 2 | Elle commence a la declaration : rien de la procedure precedente. | #453 |
| 3 | Un bloc plus court que la fenetre est rendu entier -- un bloc de 25 lignes vise a sa premiere ligne, qu'une fenetre bornee au bloc couperait 15 lignes plus loin ; une ligne hors bloc garde une fenetre bornee au fichier. | contrat |
| 4 | Les deux copies vendorees sont identiques au canonique a l'octet. | vendoring |
| 5 | Un bloc non ferme (pas de `EndP`) s'arrete avant la declaration suivante : une ligne du bloc suivant porte le nom de celui-ci (`find_enclosing_block`), et le snippet du bloc ouvert ne montre pas son voisin (`extract_snippet`). Variante fabriquee : 0 bloc non ferme sur les 4 541 `.dhsp` du standard X.13, sous-dossiers compris. | #453 |

**Tombe sur le code d'avant** : cas 1, 2 et 5 ; les cas 3 et 4 passent avant comme apres.

## test_e19_telnet.py -- E19 ne juge pas un ecran Telnet (5 cas)

E19 signalait comme « hors normes » les 59 ecrans Telnet du standard X.13 (terminaux radio,
douchettes, en 17x40 ou 22x40). Regle : E19 ne s'applique pas aux ecrans Telnet ;
le format Telnet est hors perimetre par defaut. Critere, mesure : un style `TNT_` (58 masques, tous
Telnet) **ou** un enregistrement `a5tnt*` declare dans `[enregistrements]` (6 masques, tous Telnet,
dont le menu general des douchettes `gteerf001.dhsf`, sans style `TNT_`). Apres : E19 au standard
242 -> 183, les 59 retires sont exactement les ecrans Telnet, les 183 autres constats inchanges.

| Cas | Ce qu'il garde | Nature |
|---|---|---|
| 1 | Un ecran Telnet fabrique, 17x40 avec un style `TNT_` : pas d'E19. | decision |
| 2 | Un ecran Telnet sans style `TNT_`, avec un enregistrement `a5tnt*` : pas d'E19. | decision |
| 3 | Un ecran ordinaire hors normes : E19 toujours leve. | contrat |
| 4 | Le critere n'est pas la taille : un 17x40 sans style `TNT_` ni enregistrement `a5tnt*` reste signale. | contrat |
| 5 | La section E19 de `rules-dhsf-normes.md` et `normes-graphiques.md` de `manipulating-dhsf-screens` disent le critere complet et pourquoi le format Telnet n'est pas couvert. | page |

**Tombe sur le code d'avant** : cas 1, 2 et 5 ; les cas 3 et 4 passent avant comme apres. La mutation qui
retire le second critere (enregistrement `a5tnt*`) fait tomber le cas 2.

## test_e23_bouton_identifiant.py -- E23, bouton de toolbar ou de menu sans identifiant (9 cas)

#832 : un bouton ajoute a la toolbar d'un zoom surcharge, sans `wid_ressource`. La documentation
impose l'identifiant (pages « Boutons » et « XmeToolbarAddButton ») ; aucun bouton a traitement du
standard X.13 n'en manque (0 constat sur 42 780 boutons de toolbar et 24 146 choix de menu, dans les
2 438 `.dhsf`). Essai : sans `wid_ressource` ni `wnom`, le masque compile et s'ouvre -- E23 est un
**warning**. L'erreur d'execution rapportee dans #832 n'a pas ete reproduite : ni le message ni la
fiche ne la citent.

| Cas | Ce qu'il garde | Nature |
|---|---|---|
| 1 | La situation du partenaire : un bouton de toolbar a `warret` sans `wid_ressource`, a cote d'un bouton correct -> un seul E23, `warning`, a la ligne du `[param_bouton]` fautif, message qui nomme `wid_ressource` sans « 73 ». | retour + decision |
| 2 | `wid_ressource=""` (present mais vide) -> E23. | contrat |
| 3 | Un choix de `[menu]` a `wtrait_chaine`, sans identifiant -> E23. | contrat |
| 4 | Un `[bouton_graphique]` de page a `warret`, sans identifiant -> rien (hors toolbar et menu ; 870 sur 892 au standard). | garde |
| 5 | Un separateur de toolbar, sans traitement ni identifiant -> rien. | garde |
| 6 | Le gabarit `template_zoom_sql.dhsf` de `manipulating-dhsf-screens` -> rien ; prive du `wid_ressource` de son bouton `PREMIER` -> un E23 a ce bouton. Ses attributs ne sont indentes que d'un espace sous `[param_bouton]` : une lecture qui les perdrait ne verrait aucun traitement, et le seul temps « rien » passerait. | garde |
| 7 | `reference/rules-project.md` : ligne de table et fiche E23, `warning` ; l'erreur rapportee dans #832, non reproduite, n'y est pas ecrite (tombe sur la page d'avant). | page |
| 8 | Un bouton a **procedure Diva** (`wetype_trait=procedure` + `wtrait_diva`) sans `wid_ressource` -> E23 ; `wtrait_diva` seul (sans `wetype_trait`) -> rien : c'est `wetype_trait` qui declare le type. | contrat |
| 9 | Un `[toolbar]` / `[param_bouton]` a `warret` sans `wid_ressource` ecrit dans le `[diva]` et le `[diva_base]` -> rien : le code n'est pas du masque (fiche E23, commentaire de `check_E23`) ; les memes lignes dans les ressources -> un E23, temoin que le contenu serait vu s'il etait lu. | garde |

**Tombe sur le code d'avant** : les 7 premiers cas (la regle n'existait pas : `--rules E23` est refuse) ; le cas 8 tombe sur une version de E23 qui ne lisait que `warret` et `wtrait_chaine`. Le cas 9 est une garde, vraie sur le code d'avant : il tombe sur une lecture des blocs `[diva]` / `[diva_base]` comme du masque.

## test_dhsf_info_declarations.py -- dhsf_info.py, declarations du [diva] en casse libre (1 cas)

Le compilateur ne distingue pas la casse des mots-cles (Manuel de reference Diva, page « Alphabet ») ;
`dhsf_info.py` ne comptait `Module`, `Include`, `Public Procedure` et `Public Function` que dans cette casse. Sur
les 2 438 `.dhsf` du standard X.13 : 6 785 `Module` comptes 5 290, 3 133 `Include` comptes 2 044, 28 649
`Public Procedure` comptees 22 951, 166 `Public Function` comptees 72. Le cas compte un `[diva]` qui porte chaque
forme (casse, guillemets doubles, simples ou sans, commentaire final), plus une ligne commentee et une procedure
sans `Public`, qui ne comptent pas. Tombe sur l'etat d'avant.

## test_s11_s12_e18.py -- S11, S12 et E18 (15 cas)

S11 : une procedure ou fonction locale appelee avant sa definition, sans `Proto` (mesure du standard X.13 :
37 appels anticipes, tous prototypes) ; un appel qualifie `Module.Proc()` ou un nom en commentaire ne compte
pas. S12 : une ligne physique de plus de 251 caracteres dans un `.dhsp` ou un `.dhsf`, avec son numero et sa
longueur ; les `.dhpt` hors portee (le standard livre une ligne de 282 caracteres dans un `.dhpt`, qui marche).
E18 : un seul constat pour toutes les positions hors normes d'un masque, qui nomme leurs lignes.
