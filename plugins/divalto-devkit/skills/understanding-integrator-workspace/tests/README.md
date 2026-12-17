# Tests du skill understanding-integrator-workspace

```
py understanding-integrator-workspace/tests/run_all.py
```

Aucun poste Divalto requis : chaque cas fabrique un workspace minimal (un `.dhpt` en
ISO-8859-1 + CRLF, un fichier implicite vide) dans un repertoire temporaire.

---

## test_convention_nommage.py

`check_workspace_coherence.py` compare le **nom** d'un `.dhpt` a son **en-tete**. Il
avait donc les deux signaux sous la main -- et faisait confiance au mauvais : un nom
finissant par la lettre `u` declenchait une **`error`** conseillant de passer l'en-tete
en `xwin-s-projet 2.0`.

Or le suffixe `u` est une **convention de nommage**, pas un marqueur. Mesure sur un
workspace reel : un projet nomme comme `addon zz ieu.dhpt` (ie-**u**) porte l'en-tete `xwin-projet`,
qui est **parfaitement correct**. Suivre le conseil du script transformait un projet
standard en surcharge declaree : un conseil **activement nuisible**, et le seul de
cette classe de defauts a ne pas se contenter de signaler a tort.

Le constat subsiste -- une divergence nom/en-tete vaut d'etre mentionnee -- mais en
`warning`, sans plus rien prescrire, et en disant explicitement que l'en-tete fait foi
et qu'un nom peut finir par `u` sans etre une surcharge.

| Cas | Ce qui est verifie |
|-----|--------------------|
| Nom en `u` + en-tete standard | le constat existe toujours, **en `warning`**, et **ne compte pas** dans `summary.errors` |
| Contenu du message | il dit que l'en-tete fait foi, **ne prescrit plus** de changer l'en-tete, et mentionne qu'un nom peut finir par `u` sans etre une surcharge |
| Nom en `u` + en-tete de surcharge | aucun constat (les deux signaux concordent) |
| Nom ordinaire + en-tete standard | aucun constat |

**Verification de discrimination** : jouee contre la version anterieure du script, la
suite tombe sur **5 cas** -- dont `severite=error` et `summary.errors=1` -- et 3 gardes
passent dans les deux versions.

---

## test_enonces_resolution.py

Garde ce que les pages du skill affirment sur la lecture des `.dhfd`, et qu'une mesure ou le
code etablit : **R-8** (`reference/sql-resolution.md`), **R-4** (`reference/harmony-paths.md`),
**R-9**, les tables de precedence, la ligne R-9 de `SKILL.md` et l'eval qui la cite.

| Cas | Ce qui est verifie |
|-----|--------------------|
| Tableau de R-8 | `SQLPATH` a +172 et `NAME` a +6, chacun sur sa ligne ; type de serveur a +70 |
| Longueur | les 2 octets qui precedent le `C` sont decrits, et leur lecture exigee |
| Portee de la mesure | la page dit qu'elle vient d'**un seul** enregistrement, et comment (saisie temoin) |
| Ancien marqueur | `C 5XX` n'est plus donne comme marqueur : ce code varie |
| Implementation | la page dit le repli implemente dans `_resolver.py`, avec le type de serveur **4** exige, et le type filtre **avant** le controle de doublon |
| R-8, fichier lu | l'entree et la procedure parlent du `.dhfd`, plus d'un parcours du `.dhfi` |
| R-4 | positions mesurees (alias +1 a +32, chemin a partir de +33), octets `^Y` ecartes avec leur raison, entree `fconfig.dhfd`, plus de renvoi a `reading-isam-files`, refus d'un fconfig illisible **qui remonte a la sortie des scripts**, refus d'un alias ambigu |
| R-9 | titre sur `fhsql.dhfd`, plus de lecture par regex d'octets ni par parcours ISAM, lecture enregistrement par enregistrement, refus de chaines `BCONNECT` distinctes dit implemente |
| Precedence, vue d'ensemble | les tables designent le `.dhfd` comme source de R-4 et R-8 ; la porte Harmony ne dit plus « `fhsql.dhfi/.dhfd` cle C » |
| `SKILL.md`, `evals.json` | la ligne R-9 et l'eval nomment `fhsql.dhfd` |

**Verification de discrimination.** La version d'origine de la suite (10 cas, R-8 seul),
jouee contre la page d'avant, tombe sur **8 cas** et 2 gardes passent (la section existe, le
repli `<DIVA_ROOT>/<db>/` est ecrit). La suite, a 28 cas au moment de cette mesure (30
aujourd'hui), jouee contre l'etat d'avant la correction, tombe sur **13 cas** : ceux de R-4, de R-9,
des tables de precedence, de `SKILL.md` et de l'eval, et l'entree de R-8. Mutations : retirer
les positions de R-4, ou y remettre le renvoi a `reading-isam-files`, fait tomber le cas vise.

---

## test_dhfd.py

`_resolver.py` lit `fconfig.dhfd` et `fhsql.dhfd` **enregistrement par enregistrement**.
Chaque cas fabrique un `.dhfd` au format mesure sur 14 fichiers d'un poste (signature,
en-tete de 1024 octets, enregistrements [longueur][donnees] jusqu'a la fin exacte).

| Cas | Ce qui est verifie |
|-----|--------------------|
| Format | signature absente, fin inexacte, longueur qui deborde, **longueur nulle** : fichier **refuse** ; un fichier **reduit a l'en-tete** est lu (0 enregistrement), pas refuse |
| R-4 | un alias est resolu -- **y compris dans un enregistrement de 300 octets**, que l'ancienne recherche de `^Y` ne voyait pas ; alias de **32 caracteres** (l'alias finit a +32, le chemin commence a +33) ; champ **termine par NUL** coupe au NUL ; alias et chemin **accentues**, decodes en ISO-8859-1 |
| R-4, le constat au dernier niveau | un fconfig **hors format**, **absent** ou **verrouille** par un autre programme rend un message qui le dit -- jamais une exception, jamais « alias non trouve » -- et ce message arrive dans la sortie de **`find_canonical_file`** et de **`check_workspace_coherence`** (poste simule) ; un alias **declare deux fois avec des chemins differents** est refuse, deux fois le meme chemin ne l'est pas |
| R-8 | chemin lu a +172 (l'octet de **+171** n'en fait pas partie) ; nom de **64 caracteres** lu en entier ; chemin vide rendu vide ; base declaree deux fois refusee ; serveur qui n'est pas une base (type 3 ou 1) refuse ; un serveur non-base **homonyme** d'une base n'en fait pas une base « declaree 2 fois » ; fconfig verrouille -> message, pas exception |
| R-7 -> R-8 | `resolve_sql_url` : repli par fconfig, chemin vide -> `<DIVA_ROOT>/<base>/`, `divaltoserver.cfg` prioritaire, erreur sans chemin invente |
| R-9 | la chaine `BCONNECT` d'un enregistrement de type espace n'est pas lue ; un fichier hors format est refuse ; **deux chaines distinctes** sont refusees, deux fois la meme ne l'est pas |
| R-10 | un DSN trouve dans le registre (simule) est rendu sans planter, mot de passe masque -- les emplacements etaient etiquetes `32-bit` quand le resultat attend `32bit` : tout DSN trouve levait `KeyError`. C'etait atteint des que **R-7** (`divaltoserver.cfg`, la source primaire) ou R-8 resolvait une base dont le DSN existe : l'audit complet plantait sur le chemin nominal (mesure par un poste simule, sur le code d'avant) |
| Poste reel | se saute sans installation ; sinon `fconfig.dhfd` du poste se lit jusqu'a la fin exacte, chaque alias se resout, et le chemin rendu est **exactement** le champ lu a +33 |

Les enregistrements de **type espace** ne sont jamais lus : 8 enregistrements de 508
octets dans un `fconfig.dhfd`, 19 dans un `fhsql.dhfd` -- probablement liberes, non
verifie. C'est ce que garde le cas R-9 : une chaine perimee dans un enregistrement libere.
Les vrais enregistrements de type 3 ont un nom **vide** a +6 (mesure sur un poste) : les
cas « type 3 » sont defensifs.

**Verification de discrimination.** Jouee contre l'etat d'avant la correction, la suite tombe
sur **11 cas** (le constat de R-4 jete au dernier niveau, sur les deux CLI ; la lecture
verrouillee qui leve une exception, en R-4 et en R-8 ; l'alias ambigu ; l'homonyme de type 3 ;
les `BCONNECT` distincts) ; les cas de bornes passent dans les deux etats -- ils gardent le code,
ils ne reproduisent pas un defaut. Mutations, une par copie, **15 sur 15 tuees** par le cas vise :
constat de R-4 rejete, `OSError` non attrape, alias ambigu -> premier, doublon juge avant le type,
`BCONNECT` distincts -> premier, fin de l'alias +33 -> +32, debut du chemin +33 -> +32,
`SQLPATH` +172 -> +171, fin du nom +70 -> +69, coupure au NUL retiree, decodage UTF-8, longueur
nulle acceptee, fichier reduit a l'en-tete refuse (et, pour la suite des enonces, positions de R-4
retirees, renvoi a `reading-isam-files` remis).

**Deux mutants ne sont pas tues, et c'est dit.** « Doublon R-4 : le dernier au lieu du
premier » est devenu **equivalent** : deux chemins differents sont refuses, deux chemins egaux
donnent le meme resultat. « L'ancienne coupure du chemin a 8 espaces » n'est tuee par aucun
cas : sur le poste mesure, aucun chemin ne porte 8 espaces et rien n'est ecrit apres le
chemin (14 enregistrements sur 14). Savoir si Harmony range d'autres champs apres le chemin
(MULTIBASE, SHARENAME) n'est **pas mesure** -- figer l'un ou l'autre comportement par un cas
serait affirmer ce qu'on ne sait pas.

---

## Convention

- Le workspace de test est jetable : `tempfile.mkdtemp()` nettoye en `finally`.
- Le `.dhpt` est ecrit en **ISO-8859-1 + CRLF** comme un vrai fichier projet.
- Le script exige `--implicit` et `--confirmed-by-user` (garde-fou R-1 : le
  collaborateur doit avoir valide le fichier implicite). Les cas passent un implicite
  **vide**, suffisant pour l'audit de convention de nommage.

## test_decoupage_lignes.py

`str.splitlines()` coupe aussi sur l'octet 0x85 (une ellipse saisie sous Windows dans un commentaire), 0x0B, 0x0C, 0x1C a 0x1E et un CR nu ; le script decoupe desormais sur LF seulement, comme l'outil de lecture et Grep (#746). Chaque cas compare la sortie sur un fichier portant l'octet a celle de son temoin, ou l'octet est remplace par `x` : `parse_implicit.py` (plus d'entree fantome), `find_canonical_file.py` et `check_workspace_coherence.py` (lignes justes, pas de faux constat), la lecture de `divaltopath.cfg` (l'alias reste) et de `divaltoserver.cfg` (le serveur reste).

## test_msys_pathconv.py

Depuis Git Bash, la couche MSYS prefixe tout argument commencant par `/` par la racine d'installation de Git : un chemin harmony arrive au resolveur sous la forme `C:/Users/<login>/AppData/Local/Programs/Git/specifs/...`. Les cas gardent : la forme recue est reconnue et le chemin tape est rendu (`harmony_path_tape`) ; le message nomme ce chemin, Git Bash, PowerShell et les deux variables `MSYS2_ARG_CONV_EXCL` / `MSYS_NO_PATHCONV` ; un chemin Windows legitime qui contient un nom d'alias n'est pas signale ; le detecteur exige une racine MSYS connue devant l'alias ; un chemin harmony intact se resout ; une entree vide ou absurde ne le fait pas tomber.

## test_fin_de_valeur.py

`_resolver.py` retirait les blancs de bord des valeurs lues en ISO-8859-1 par `str.strip()` sans argument, qui retire aussi U+0085 (l'ellipse saisie sous Windows, octet 0x85), U+00A0 (espace insecable) et 0x1C a 0x1F : un chemin de `divaltopath.cfg`, un alias, le `SQLPATH` ou le commentaire d'un serveur de `divaltoserver.cfg`, et les chemins lus dans `fconfig.dhfd` (R-4, R-8) perdaient l'octet final. Seuls l'espace et la tabulation se retirent desormais (le remplissage mesure d'un champ de fconfig est l'espace). Chaque cas compare la valeur lue, qui finit par 0x85 ou 0xA0, a celle de son temoin (l'octet remplace par `x`) ; un dernier cas garde que les espaces et tabulations de bord partent toujours. Meme defaut, meme correctif, sur la **ligne du fichier implicite** : `parse_implicit.py`, `find_canonical_file.py` et `check_workspace_coherence.py` la lisent sans perdre l'octet final, et `resolve_harmony_path` / `resolve_sql_url`, qui la recoivent telle quelle, non plus (`C:\zz\Specs<0x85>` etait lu `C:\zz\Specs`, `//zzhost/ZZBASE<0x85>` cherchait `ZZBASE`). Joue contre l'etat d'avant : **22 cas sur 23 tombent**, le cas des bords passe. Mutations, une par copie, toutes tuees : `strip()` remis sur le chemin de `divaltopath.cfg` (2 cas), sur un champ de fconfig (4), sur le `SQLPATH` (2), plus aucun retrait des bords (5), et sur la ligne d'implicite dans chacun des trois lecteurs, `resolve_sql_url` et `resolve_harmony_path` (2 chacun). La meme suite garde la copie vendorisee de `compiling-diva-projects` (sans les trois lecteurs, absents de ce skill).

## test_contrat_connexion.py

L'audit ne publiait le serveur\instance SQL nulle part : le seul « serveur » qu'il tirait etait l'hote de `//localhost/<base>`, et `sqlcmd -S localhost` echoue sur un poste en instance nommee alors que la base repond (#1007). Chaque cas fabrique un poste (racine Divalto, `connexions.xml`, `fhsql.dhfd`, registre ODBC simule) et lance l'audit en memoire, sans lire le poste reel. Il verifie : `contrat.connexions` publie une connexion **par porte** (Harmony pour la synchro, ADO.NET pour les RecordSql), avec son serveur\instance, sa base et une recette `sqlcmd` en `-E`, sans mot de passe ; deux instances differentes donnent un **avertissement** et chaque porte garde la sienne ; sans `fhsql.dhfd`, la porte ADO.NET est lue quand meme. Deux defauts anciens : une ligne `//<serveur>/<a>/<b>` est un chemin reseau, plus une base SQL (audit et `parse_implicit.py`) ; les cles `dsn=` / `Database=` d'une chaine BCONNECT sont lues sans tenir compte de la casse.

## test_cheminbases.py

`cheminbases` n'etait jamais confronte a l'implicite (#886). Chaque cas fabrique un workspace (`.dhpt` de surcharge, implicite, repertoires de pack) et lance l'audit en memoire. Il verifie : un pack de `cheminbases` absent de l'implicite est une **erreur** ; un correctif plus recent (repertoire qui prolonge le nom du pack, vu dans l'implicite ou a cote sur le disque) est **presume**, en avertissement, avec sa date -- le nom ne prouve rien, le collaborateur confirme ; meme regle pour le `repobjet` du profil, un constat par valeur ; un voisin au numero plus bas n'est pas presume ; la casse ne compte pas ; un AddOn n'est pas compare au standard.

## test_contrat_session.py

Balaie **tout le plugin** : chaque page qui utilise `{CHEMIN_ERP_STANDARD}` ou `{CHEMIN_SPECIFIQUE}` renvoie au contrat de session (dans le SKILL.md de son skill ou en place) ; aucune page ne cite de section `[cheminStd]` (specifique d'un partenaire) ; aucune ne dit la casse d'un chemin versionne fragile ; aucun exemple ne donne `versioncible` egale a une version d'ERP (#961).

## test_recette_sql.py

La recette de joignabilite en authentification SQL mettait le mot de passe sur la ligne de commande (`-P "<Password>"`) : il reste dans l'historique du terminal et, lance avec le prefixe `!` de Claude Code, il entre dans la conversation (#868). Sans `-P`, `sqlcmd` le demande a l'invite (mesure). Le cas A1 refuse un `-P` dans toute recette `sqlcmd` des pages du skill, et un mot de passe ecrit dans `SQLCMDPASSWORD` ; le cas A2, que la page annonce comme « a construire » `check_table_scope.py`, livre dans `querying-client-sql`. Le cas D6 garde la decision : en authentification SQL, Claude ne lance lui-meme qu'une verification, apres avoir averti le collaborateur que le mot de passe passera dans sa commande ; une ecriture reste lancee par le collaborateur. Les trois tombent sur l'etat d'avant.

## test_tables_harmony.py

Defaut ancien : la brique repliait **alias par alias** de `divaltopath.cfg` (et `divaltoserver.cfg`) vers fconfig. La doc Harmony dit : « Lorsque ces fichiers sont presents, le fichier Fconfig.dhfi n'est plus utilise. Les deux fichiers doivent alors obligatoirement exister. » Chaque cas fabrique une racine Divalto (avec ou sans `.cfg`, un `fconfig.dhfd` au format mesure qui declare l'alias `sources` et la base `BASEFC`) et verifie : les `.cfg` presents, un alias ou une base absents ne sont **pas** cherches dans fconfig, et le constat le dit ; sans `.cfg`, fconfig resout, avec une **information** et plus deux avertissements a tort ; un seul `.cfg`, une **erreur** et fconfig non consulte, sans pretendre savoir ce que fait Harmony ; `find_canonical_file.py` suit la meme regle ; sans chemin de fconfig dans le registre, `<DIVA_ROOT>/sys/fconfig.dhfd` est lu ; aucune table lisible, les messages le disent sans nommer un fichier non lu ; un `.cfg` illisible donne une erreur, pas une trace ; la page de `syncing-diva-sql` ne place plus la table des serveurs dans fconfig sans condition.

## test_profil_implicite.py

#972 : audite avec un autre implicite que celui des profils, l'audit levait un avertissement par couple (profil, champ) -- 55 chez le partenaire, qui noyaient les 2 vraies erreurs. Desormais un profil n'est confronte qu'a l'implicite qu'il declare (nom de fichier, casse ignoree ; un profil sans `implicites=` reste confronte), les autres font **un** avertissement `coherence-profil-implicite-non-evaluee` -- l'audit reste a presenter (decision). #1019 : ce constat dit aussi qu'aucun profil ne declare l'implicite audite. Decision : une ligne d'implicite a variable `%NOM%` est une **erreur** (`implicite-variable`, une par variable avec ses lignes), jamais remplacee, meme definie dans l'environnement ; `parse_implicit.py` la classe aussi (type `variable`, exit 1) ; `%20` n'est pas une variable. Meme famille que #972 : le `cheminbases` d'un `.dhpt` dont aucun profil ne declare l'implicite audite, et le `repobjet` d'un profil non evalue, ne sont plus confrontes a l'implicite substitue. Les constats sont documentes.

## test_references_serveur.py

#1020 : avant de retirer une entree de `divaltoserver.cfg`, `scripts/chercher_references_serveur.py` cherche le nom du serveur dans le workspace et `<DIVA_ROOT>/sys` : casse ignoree, en 8 bits et en UTF-16 (`grep` ne voit pas l'UTF-16, l'outil de recherche de Claude ecarte les binaires), objets compiles ecartes, fichiers de donnees **gardes** (decision : un `.dhfi` peut contenir n'importe quelle donnee). Fichiers fabriques : un point d'arret du Studio en minuscules, le meme en UTF-16, un `.dhfi`, un objet compile, un implicite du poste. Gardes : un nom a cheval sur deux blocs de lecture ; un fichier ou un dossier illisible fait sortir en 1 (jamais « aucune reference » sans avoir tout lu) ; la table des serveurs elle-meme, dans `<DIVA_ROOT>/sys` (et fconfig quand les `.cfg` sont la), est `table` et ne compte pas, une copie rangee ailleurs ou un fconfig sans `.cfg` comptent. La page porte le garde-fou.

## test_protocole_session.py

#1019 : le protocole lit les `.dhpt` (`implicites=`) avant R-1, demande le profil courant si plusieurs implicites sont declares ; `classification.md` et l'eval d'ouverture suivent ; R-12 dit qu'un test de port ne prouve rien. Defauts anciens : le « niveau (d) » d'une echelle definie nulle part, et les « trois types » de lignes d'un garde-fou qui en liste quatre. Lit les pages : prouve que la consigne est ecrite, pas que Claude la suit. Rien de non reproduit : aucun fichier livre du skill (hors `tests/`) ne raconte plus un vecu de partenaire que rien ici ne reproduit (#972, #1019, #1020, « constate terrain ») -- tombe sur l'etat d'avant ; le message Named Pipes de #1007, reproduit par essai, reste ecrit et le dit.
