# Tests — `compiling-diva-projects`

Tests **exécutables** des scripts du skill, et des suites qui confrontent les pages au
code. **Aucun xwin7 ni poste Divalto requis** : les rapports sont des fixtures, les `.dhpt`
modèles sont fabriqués dans un dossier temporaire, et `compile_project.py` est exercé par
ses fonctions pures, en `--no-execute`, et **réellement** -- son `.ps1` lance soit un
`--xwin7-path` inexistant, soit un **faux xwin7** (`xwin7.cmd` fabriqué dans le dossier
temporaire, qui délègue à un petit script Python et fait ce que le cas lui demande : copier
un rapport sur `-output`, ne rien écrire, sortir avec un code donné).

## Lancer

```
py compiling-diva-projects/tests/run_all.py
```

…ou une suite à la fois :

```
py compiling-diva-projects/tests/test_parse_compilation.py
py compiling-diva-projects/tests/test_generate_harness.py
py compiling-diva-projects/tests/test_compile_project.py
py compiling-diva-projects/tests/test_enonces_compilation.py
py compiling-diva-projects/tests/test_diagnostic_clip_grille.py
py compiling-diva-projects/tests/test_decoupage_lignes.py
py compiling-diva-projects/tests/test_tous_les_projets.py
py compiling-diva-projects/tests/test_catalogue_erreurs.py
```

Exit `0` = tous les comportements attendus ; exit `1` = au moins un écart.

Un test ne laisse rien derrière lui : `run_all.py` (et `test_compile_project.py` pour lui-même) tombe si un
fichier `compile_project_*` neuf apparaît dans le dossier temporaire du système pendant le passage. Le repli
de l'outil vers ce dossier (un `.ps1` dont le chemin ferait 260 caractères ou plus à côté du log) est voulu ;
les cas qui l'exercent orientent `TEMP` / `TMP` vers un dossier du test, supprimé avec lui. Avant ce
correctif, chaque passage laissait trois `.ps1` et six captures dans le temp du système. Un usage réel du
skill pendant les tests ferait aussi tomber ce contrôle.

| Suite | Couvre |
|---|---|
| `test_parse_compilation.py` | La **règle de verdict** sur des logs réels + les gardes de régression (`--check-outputs`, attribution du fichier source, lignes de continuation), le **périmètre réellement compilé** (`compiled_files` : les deux formes de ligne, l'écart au résumé qui reste consultatif), la **classification des erreurs hors compilation** (`info_other_errors_causes`, cause par cause, formes **voisines** comprises) et `info_auto_recompiled`. Une seconde liste, `CONSTRUITS`, porte des journaux écrits par le test : les formes qu'aucune capture ne porte encore mais que le code promet de traiter |
| `test_generate_harness.py` | L'**emprunt de config** `--from-dhpt`, l'isolation des objets, les garde-fous (profil ambigu, `implicites=`/`nom=` manquants), le périmètre `.dhsp`/`.dhsq`, l'encodage des fichiers produits, une **surcharge** `OverWrite` **acceptée** (**#733** : le refus a été retiré, la mesure le contredit) et l'**avertissement** de sortie (**#1045**) |
| `test_compile_project.py` | La résolution de l'utilisateur (**#235**), le `Set-Location` dérivé (**#301**), l'encodage ISO-8859-1 du `.ps1`, la validation du profil, la délégation du verdict, le **nom du log relu sur le disque** (**#1021**) et le chemin **résolu** transmis à xwin7, le **rapport qui n'est pas celui de cette compilation** (`log_perime`, `xwin7_demarre`, `succes_final`, `exit_code`/`powershell_exit_code`, et les quatre formes qui piègent une empreinte : log réécrit **à l'identique**, contenu changé à **date inchangée**, log écrit par un **tiers** sans que xwin7 démarre, log qui n'apparaît que **2,5 s** après la fin), les **causes** d'un log non parsable (**#355**), la **remontée de toutes les clés du parseur**, les chemins portant une **apostrophe** (dans **tous** les arguments du `.ps1`, pas seulement `-ArgumentList`), `--declarations` (**#622**, en-tête non reconnu compris), et le **`.ps1` posé hors du dossier du log** quand son chemin atteindrait 260 caractères (frontière 259 / 260, `ps1_deplace`, refus d'un `--ps1-dir` trop long) |
| `test_enonces_compilation.py` | Les affirmations des pages, confrontées au code (voir plus bas) |
| `test_diagnostic_clip_grille.py` | Le diagnostic d'un « Objet en dehors de la clip grille » juge la page comme `manipulating-dhsf-screens` : la hauteur à `9 x nb_lig`, la borne mesurée sur le standard, incluse ; ce qui est sous un tableau et une taille 65530 ne comptent pas, un bouton de groupe radio pose apres le tableau compte |
| `test_decoupage_lignes.py` | Un 0x85 dans un projet ne tronque pas un nom de profil (`compile_project.py`, `generate_harness.py`) -- `splitlines()` coupait sur cet octet (#746) |
| `test_fin_de_valeur.py` | La copie vendorisee de `_resolver.py` (celle qu'utilise `find_orphan_objects.py`) garde l'octet 0x85 ou 0xA0 qui finit un chemin de `divaltopath.cfg`, un alias, le `SQLPATH` ou le commentaire d'un serveur, et les chemins de `fconfig.dhfd` : `str.strip()` sans argument les retirait comme des blancs. Seuls l'espace et la tabulation se retirent, et un cas garde qu'ils partent toujours. Une ligne d'implicite qui finit par l'octet le garde aussi dans `resolve_harmony_path` et `resolve_sql_url`, et le repertoire objet d'un profil le garde dans `find_orphan_objects.resoudre` (absolu ou harmony), qui retirait l'octet avant meme d'appeler `_resolver`. Meme suite que dans `understanding-integrator-workspace` (les cas des lecteurs de l'implicite, absents ici, sont sautes ; ceux de `find_orphan_objects` ne tournent qu'ici) : 20 cas sur 21 tombent sur l'etat d'avant ; mutations toutes tuees, dont `strip()` nu remis dans `resoudre` (4 cas) |
| `test_tous_les_projets.py` | `--all-projects` (**#616**) : projets l'un **apres** l'autre (prouve par le journal d'un faux xwin7), un dossier par projet, arret au premier echec ; l'ordre (modules communs d'abord, `--order`) ; surcharges et specifiques compiles, projet **standard** ecarte et refuse seul ; profil verifie partout ; profil de **production** refuse sans `--confirm-production`. `find_orphan_objects.py` (**#618**) : objets sans source declaree dans un repertoire partage, `.dhse`, dictionnaire de surcharge, rien supprime, chemin non resolu = pas de verdict ; un chemin harmony se resout dans les `.cfg` OU dans fconfig, jamais l'un pour completer l'autre (defaut ancien, doc Harmony) ; sans aucune table des chemins lisible, la raison ne cite plus de numero de regle d'un autre skill, que la sortie ne porte pas (le cas 9 tombe sur l'etat d'avant ; mutations tuees : un numero remis dans le message, « aucune table des chemins » retire) |
| `test_catalogue_erreurs.py` | Chaque entree du catalogue `reference/compilation-errors.md` ancree, lue dans sa section, par son sens (accents ignores) : un cas par retour de partenaire (#551 Erreur fatale 9, #594 Erreur 93, #917 objet perime, #922 Erreur 99, #642 la meme cause dans le `[diva]` d'un masque, #947 Erreur 105, l'Erreur 94, mesuree par compilation, et « lire la premiere erreur d'une cascade ») ; rien de non reproduit (l'Erreur 87 de #991, l'Erreur 79 de #1027, la cascade de #1026, les Erreur 239 de #360, l'Erreur 41 de #1006, l'Erreur 101 et le Warning 5 de #646, observes chez des partenaires : retires, et gardes absents) ; un par regle retenue (la structure d'un module redefinie par le programme ; l'Erreur 93 causee par l'ordre -- structure definie par un `Include` avant la ligne `Module` d'un module qui la porte, mesure par compilation un fichier par build --, premier correctif « `Module` avant la definition », qui ne vaut que pour la structure en double (hors de ce cas, l'ordre du standard est `Module` apres les `Include` : 3 619 `.dhsp` sur 3 703), et « compiler le fichier seul » pour confirmer ; un enregistrement public d'un module redeclare par sa declaration classique, la notation pointee `RecordDiva <module>.<Structure>` dite non privilegiee, rien de cela sous l'Erreur 93 ; l'objet perime d'un autre projet sous l'Erreur 99 (mesure), sans l'Erreur 98 rapportee ni le correctif rapporte de #594 ; l'Erreur 56 d'une surcharge de RecordSql mal nommee, la 105 aux modules ; pas de controle outille de l'Erreur 93 ; seules les instructions du langage controlees) ; un par defaut ancien (« `Module` n'apporte que des fonctions et des procedures », le `grep` ancre, la seconde cause de l'Erreur 106 dite non verifiee, l'eval de l'Erreur 99 qui annoncait « trois causes », l'erreur sur l'objet d'un module attribuee par `parse_compilation.py` a l'inclus du message). La portee de l'essai sur l'objet perime (projets specifiques, appel direct) est exigee la ou le resultat est repris. **Gardes a liste fermee** -- l'ordre de l'Erreur 93, sa consigne de confirmation, la forme classique : deux gardes par mots ont laisse passer une negation (« Ne pas placer la ligne `Module` avant la definition », « Inutile de compiler le fichier seul », « redeclarer avec sa declaration classique n'est pas la forme a privilegier ») et refuse des phrases justes ; meme conception que la garde `Init()` de `coding-diva-advanced` (`tests/test_contrat_condition.py`) : toute phrase des pages du plugin (tous les `.md` des skills hors `tests/`, et `instructions/`) qui nomme le declencheur doit etre l'une des phrases relues du test (`RELUES_ORDRE_93`, `RELUES_CONSIGNE_93`, `RELUES_FORME`, forme normalisee), chacune commentee de ce qui la rend juste ; toute autre est refusee, fausse ou juste, avec un message qui dit de la faire relire puis de l'ajouter a la liste ; une phrase relue disparue des pages est refusee aussi. Declencheurs : l'ordre -- `Module(s)` et (`Include(s)` ou « definition ») et un mot d'ordre (avant, apres, ordre, au-dessus, au-dessous, devant, precede, suit, en tete, en premier, en dernier ; pluriel compris) ; la consigne -- toute phrase de l'entree Erreur 93 qui dit « compil » ou « build » (relue au titre de la consigne ou de l'ordre ; sans « build », « Un build complet suffit pour confirmer » n'etait pas vue) ; la forme -- (`RecordDiva`, « notation pointee » ou « declaration classique ») et un mot de preference (privilegi, recommand, classique, eviter, prefer), sur-ensemble de « `RecordDiva` ou notation pointee, et privilegier / recommand / classique » qui voit aussi la phrase de la forme classique. Unite : la phrase (lignes de suite recollees, coupee aux points suivis d'un blanc) ; une ligne de table, cellule par cellule, precedee de sa premiere cellule. Normalisation : emphase, accents graves, accents, marque de puce, de numero ou de citation, espaces et retours a la ligne, ponctuation finale. Auto-controle : les formes fausses connues (12 pour l'ordre et la consigne, 5 pour la forme) vues et refusees, un reformatage accepte. **Limite** : la garde lit par phrase -- une affirmation repartie sur deux phrases, ou qui designe le module, la definition ou l'ordre sans les nommer (un pronom, « d'abord »), n'est pas vue ; le declencheur est une liste de mots, une phrase a qui il en manque un n'est pas vue (« la notation pointee est la bonne » : aucun mot de preference) ; pages non lues : `tests/`, `evals.json`, gabarits, code des scripts ; et la relecture reste humaine -- la liste oblige a relire, elle ne prouve pas qu'une phrase relue est juste. Les 20 cas tombent sur l'etat d'avant la correction |
| `test_module_introuvable.py` | #830 : le « piege de la cause 3 » de l'`Erreur 99` -- un module « pas toujours greppable » -- nomme l'outil de `searching-erp-sources` qui passe du nom a l'objet dont l'interface le declare (le dossier des objets avec `--function`), et ce qu'il reste a chercher dans les sources quand aucun objet ne le declare : un alias `define` porte par un include, ou une constante (cause 5). Les 2 cas tombent sur l'etat d'avant |
| `test_description_declencheurs.py` | #620 : la description porte les phrases du collaborateur qui declenchent le skill (« compile le projet », « fais un buildall »...), exactement celles-la -- aucune ne nomme l'outil (decision : « lance xwin7 » ne decrit pas une intention, xwin7 sert a beaucoup de choses) ; 1024 caracteres au plus. Les cas 1 et 2 tombent sur l'etat d'avant (le 3e est une garde) |
| `test_guillemets_powershell.py` | Aucune commande xwin7 d'un bloc de code des pages du plugin (skills hors `tests/`, et `instructions/`) ne passe une variable PowerShell sans guillemets : xwin7 coupe au premier tiret une valeur recue sans guillemets, et PowerShell 5.1 n'en ajoute qu'a une valeur qui contient un espace (mesure du 2026-11-05 : `-dicoOrigine $Dico` n'ecrit rien, `('"' + $Dico + '"')` passe). Les guillemets dans la valeur, en place ou par une variable du meme bloc (`$Sortie = '"' + ... + '"'`), passent ; lignes de suite recollees. La page de syntaxe dit la regle, la forme PowerShell, et que PowerShell 7 n'est pas verifie. Auto-controle du detecteur (3 formes). Les cas 2 et 3 tombent sur l'etat d'avant |

---

## Fixtures (`tests/fixtures/*.txt`)

Logs de compilation **au format réel xwin7** (marqueurs `[TOTAL_ERRORS]`, `[INFO]`,
`[WARNING]`, `[ERROR]`, `Erreur(s)=`, `N ERREUR(S) autre(s)`, `Compilation interrompue`…).
Capturés sur un vrai projet puis **anonymisés** : noms de projet / sources / profil
génériques — aucun nom partenaire. Encodage **ISO-8859-1 + CRLF** (comme les vrais rapports),
à une exception près, fidèle : xwin7 écrit un **LF isolé** avant le bloc `N ERREUR(S)
autre(s)` (mesuré sur les captures brutes du 2026-09-28 et sur deux captures du 2026-09-29) ;
les deux fixtures `harness_implicites_*` le conservent.

| Fixture | Cas réel | Verdict attendu |
|---|---|---|
| `build_ajour_success.txt` | build incrémental, projet à jour (`[TOTAL_ERRORS]0`, **pas** de `Erreur(s)=`) | succès |
| `buildall_success.txt` | buildall complet 0 erreur (+ un `[WARNING]` clip grille) | succès |
| `buildall_projet_commun_repris.txt` | `buildall` du **projet** (capture du 2026-09-28) : 68 fichiers nommés pour 68 comptés, un « sera automatiquement recompilé » | succès, `info_auto_recompiled` |
| `buildall_sousprojet_surcharge.txt` | `buildall -sousproject` sur le nom **standard** d'un sous-projet surchargé (capture du 2026-09-29) : le masque de surcharge `…u.dhsi` est compilé, « sera automatiquement recompilé » y sort aussi | succès, 5 fichiers pour 5 comptés |
| `echec_syntaxe.txt` | `[ERROR] … Erreur 99 : Mot inconnu` + `Erreur(s)=1` | échec |
| `echec_mauvais_implicite_310.txt` | `[TOTAL_ERRORS]0` + « à jour » + `N ERREUR(S) autre(s)` + `Erreur ouverture du fichier … absent … Code=0x14` (**#310**) | échec, cause `objet_absent` |
| `echec_include_absent.txt` | `[ERROR] … Erreur fatale 7 : include absent` + `Erreur(s)=1` | échec |
| `harness_implicites_absents.txt` | harness pointé vers un fichier d'implicites absent (capture **provoquée** du 2026-09-28) : `Erreur(s)=100` + pied « chemins implicites » | échec, cause `chemins_implicites` |
| `harness_implicites_seuls_561.txt` | **reconstruite** : la combinaison de **#561** (`Erreur(s)=0` + pied « chemins implicites » **seul**) ; pied repris octet pour octet de la capture précédente | échec, cause `chemins_implicites` |
| `interrompu_ide.txt` | `Compilation interrompue. Erreur(s) 0` (build stoppé par l'utilisateur) | échec (`build_incomplet`) |
| `interrompu_abandon_236.txt` | **reconstruite** : `[TOTAL_ERRORS]0` + `Fin anormale` / `Construction du projet arrêtée` (**#236**) | échec (`build_incomplet`) |
| `log_vide.txt` | log vide — **seul** état où `--check-outputs` peut rattraper le verdict | succès *si* les objets sont valides |
| `deux_erreurs_fichiers.txt` | deux erreurs consécutives, chacune portant son fichier | échec, un fichier **par** erreur |
| `noms_avec_espaces.txt` | nom DIVA contenant des espaces (`gt_piece nouvellepiece.dhps`) | échec, nom capturé **entier** |
| `erreur_avec_continuation.txt` | une erreur + sa continuation ` Fichier:… Erreur numéro N` | échec, **une seule** erreur comptée |

Deux fixtures sont **reconstruites** : `interrompu_abandon_236.txt`, à partir des chaînes
verbatim de l'issue #236 (la version de xwin7 utilisée pour les captures ne produit pas ce
message d'abandon), et `harness_implicites_seuls_561.txt` (la combinaison de #561 n'a pas été
capturée ; son pied l'est). `log_vide.txt`, `deux_erreurs_fichiers.txt`,
`noms_avec_espaces.txt` et `erreur_avec_continuation.txt` sont des **gardes de régression**
construits à partir de formats observés. Toutes les autres sont des captures réelles.

---

## Pourquoi ces gardes existent

Chacun rejoue un défaut qui a **réellement** été livré puis corrigé :

- `--check-outputs` rendait `success:true` sur un build interrompu (`build_incomplet:true`
  dans le même JSON, exit 0) — la sentinelle `summary.errors == -1` servait à deux états.
- Le fichier source était cherché uniquement sur la ligne précédente : sur deux erreurs
  consécutives, la seconde héritait du fichier de la première.
- La regex tronquait les noms DIVA contenant des espaces.
- Les lignes de continuation étaient comptées comme des erreurs distinctes.
- `log_file` était **deviné** (le chemin demandé, ou sa forme résolue) au lieu d'être relu
  sur le disque. La correction d'abord appliquée -- rendre la saisie -- allait **contre**
  le besoin de #1021 : mesure du 2026-09-29, xwin7 écrit le nom du log en **minuscules**
  (`Casse_Test.txt` demandé, `casse_test.txt` écrit), et c'est ce nom-là qui permet de
  retrouver le fichier. Le chemin demandé est rendu à côté (`log_file_demande`).
- « Log absent » et « log présent mais résumé non reconnu » recevaient le **même** message
  constant, et celui du parseur — le seul qui disait laquelle — était écrasé.
- Un rapport de **succès** laissé à l'emplacement du log par une passe précédente était lu
  comme le résultat de la compilation : `success:true`, `exit_code:0`, alors que xwin7
  n'existait pas. Et `Start-Process` en échec sortait en code 0.
- `compile_project.py` ne reprenait qu'une **liste** de clés du parseur : les constats
  consultatifs (`info_*`) et `log_vide` n'arrivaient pas au partenaire.
- Une **apostrophe** dans un chemin cassait le `.ps1` : xwin7 ne démarrait pas.
- Le discriminant « chemins implicites » n'était lu par **aucun** cas, ses deux captures
  étaient orphelines, et une ligne « absent » de forme inconnue recevait d'office la cause
  « mauvais implicite actif ».
- L'empreinte du log ne retenait que la **taille** : un rapport réécrit à l'identique
  passait pour périmé, et un contenu changé à date inchangée passait pour frais. Les deux
  formes sont rejouées (le faux xwin7 sait rendre la date d'origine).
- Un log **frais** peut avoir été écrit par autre chose que xwin7 : la fraîcheur prouve
  qu'un fichier a été écrit, pas **par qui**. Le cas `xwin7_demarre: false` était déjà
  refusé ; celui où le démarrage n'est **pas mesuré** (`null` -- le `.ps1` lui-même n'a
  pas tourné) ne l'était pas, et aucun cas ne portait cette politique dans un sens ni dans
  l'autre. `succes_final` exige les deux preuves, et ses quatre cas la gardent.
- `exit_code` rendait le code du `.ps1` quand xwin7 n'avait pas démarré -- un `0` de
  PowerShell se lisait comme un `0` de compilateur. Il est `null` dans ce cas, et le code
  du `.ps1` a sa propre clé.
- Un `.dhps` d'en-tête **non reconnu** était rangé parmi les « non compilés (mesure) » :
  la mesure ne portait que sur les deux en-têtes connus. Il est désormais dit non classé.
- L'échappement de l'apostrophe ne couvrait que `-ArgumentList` : `Set-Location`,
  `-FilePath` et les deux redirections restaient nus. Le `.ps1` produit est maintenant
  **analysé** par PowerShell dans le test, ce qui garde les quatre à la fois.

- PowerShell **refuse de charger un `.ps1` dont le chemin fait 260 caractères ou plus** et le
  dit trompeusement (« n'est pas signé numériquement »). Le `.ps1` était posé à côté du log :
  un log dans un dossier profond faisait échouer la compilation sans un mot de la vraie cause.
  `compile_project.py` le pose désormais dans le dossier temporaire quand son chemin atteindrait
  `LIMITE_CHEMIN_PS1`, le dit (`ps1_deplace`), et refuse net un `--ps1-dir` qui ferait pareil.
  `test_compile_project` porte la **frontière mesurée** (259 charge, 260 est déplacé) sur un
  vrai `.ps1` exécuté par PowerShell, alias 8.3 développé -- sans quoi le chemin réel dépasse
  celui que l'on croit mesurer.
- Le discriminant des erreurs hors compilation (`classer_causes`) n'était gardé que par ses
  fixtures, c'est-à-dire par la forme exacte. Six **formes voisines** (`test_parse_compilation`,
  étiquetées « voisine ») gardent qu'un motif élargi à `implicites` seul, à `ouverture` seul, ou
  deux branches permutées, ne change pas le verdict : chacune de ces mutations a fait tomber un
  cas.

Un test qui ne tomberait pas en panne sur le code d'avant ne garde rien : ces cas ont été
**rejoués contre les versions précédentes** (mesures des 2026-09-29 et 30, tests actuels contre
les scripts d'avant) -- contre la plus ancienne : `test_compile_project` **61** échecs,
`test_parse_compilation` **6**, `test_generate_harness` **2**, et `test_enonces_compilation`
**plante** (il lit `LIMITE_CHEMIN_PS1` dans le script, la constante n'y est pas) ; contre
la plus récente : `test_compile_project` **63**, `test_generate_harness` **2**, et
`test_parse_compilation` (`classer_causes` n'existe pas) comme `test_enonces_compilation`
**plantent**. Un plantage est un échec qui ne se compte pas ; ces deux suites ne disent
donc rien de plus fin que « rouge ». Ceux qui passent sur le code d'avant (le discriminant, les
promesses de `extract_compiled_files`) sont des gardes ajoutées sur un comportement déjà
juste : leur preuve est la **mutation** -- casser la règle sur une copie du skill fait
tomber le cas.

## `test_enonces_compilation.py` -- les affirmations, confrontees au code

| Cas | Ce qu'il rejoue | Nature |
|---|---|---|
| 1 | Log **non vide** + objet **absent** : `--check-outputs` ne produit rien. L'option est un no-op hors du cas « log vide ». | comportement |
| 2 | Log vide + objet valide : le verdict est rattrape. | comportement |
| **3** | **Temoin** : un objet de 620 Ko et un de 2 Mo donnent le **meme verdict**. C'est ce qui prouve qu'un controle a plancher ne peut pas s'alarmer d'une hausse -- et donc que la suggestion de #359 n'a pas d'objet. | comportement |
| 4 | Un stub de 1 Ko fait echouer : le plancher, lui, fonctionne. | comportement |
| 5 a 10c | Le resume du SKILL.md porte la restriction, les durees sont indexees sur la **volumetrie** (l'incremental sans minimum, ni la duree mesuree par un partenaire), le silence sur les secrets est comble, `-source` est documente, `-sousproject` exige son extension (page et `--help`), et l'encadre `[communs]` distingue ce qui est mesure de ce qui ne l'est pas. | ancrage |
| **11**, 11b | Un resume dont les compteurs **tombent juste** (aucun constat emis), et son inverse (constat emis, `success` **inchange**). | comportement |
| 12 a 12m | Le **perimetre de compilation** (les quatre cas mesures le 2026-09-29, chacun avec son verdict sur la meme ligne de table), #892/#674 (observation confirmee, explication refutee), `-source` qui dit ce qu'on vise (le log dit ce qui est compile ; la recompilation d'un autre sous-projet, observee une fois et jamais reproduite, ne s'ecrit plus), le mecanisme retire de #926, #954 (le mecanisme documente -- un build choisit ses fichiers par leurs dates --, le fait mesure sur git ; ni le symptome vu par le partenaire ni son controle binaire), #1015 (la forme observee ici, `AccessViolationException` en exit code 3, et la regle -- jamais d'exit code dans le verdict --, sans le code ni l'etiquette rapportes ; la taille des objets hors verdict sur un log non vide), #799/#801 (la mesure, le retour contraire dans son sens, l'hypothese dite hypothese, et l'arbre de decision qui fait viser le sous-projet **STANDARD**), le harness qui ne prouve pas qu'un source tourne **et** sa moitie actionnable. | ancrage |
| 13a a 13j | Ce que les correctifs doivent dire : conduite de #561, doctrine sans cause imputee d'office, `info_auto_recompiled`, #622 (`--declarations`), #733 (la **mesure** : une surcharge compile dans le harness -- et les replis #200/#308 bornes aux sources programme), `log_perime` / `xwin7_demarre` (un succes **exige** `xwin7_demarre=true`, `exit_code` est celui de xwin7, et la limite **non mesuree** est ecrite), les exemples sans profil fige (#355) et l'etape qui fait lire les `[profil]`, le nom du log **relu** (#1021), le log vide de #926 et son hypothese 8.3 retires (la regle « log vide = echec » reste), les **deux** seules cles non remontees, et le Quitus dont l'effet est dit non verifie. | ancrage |
| 14a a 14e | Les evals ne contredisent plus les pages (cases 14, 15, 17, 19, 22). | ancrage |
| 15a a 15g | Le chemin du `.ps1` : la page dit la limite **lue dans le script** (pas un nombre recopie), la cause mesuree remplace « antivirus : non mesure », et l'exception est ecrite dans `xwin7-syntax.md` ; `[profil]` non declare ecarte avant l'encodage (#355) ; **aucune phrase** des pages ni des evals n'affirme une consigne contraire aux decisions de perimetre (nom `u` refuse, xwin7 ne balaie pas le repertoire, lien surcharge/standard non etabli « par le nom ») ; aucune ligne de commande ne se poursuit par **deux** barres inverses. | ancrage |
| 16a-1 a 16c | Ce qu'un partenaire a vecu et que nous n'avons pas reproduit ne s'ecrit pas : une garde par phrase retiree (pages, evals, docstrings et messages des scripts ; accents ignores) -- le nom passe a `-source` (#799), la frequence d'un mauvais utilisateur (#235), les objets d'une autre branche (#345), le dialogue de demarrage et sa cascade (#196), le blocage par l'EDR (#217) et, une fois l'EDR retire, « la policy usuelle RemoteSigned » (Restricted est le defaut d'un poste client), l'echec de l'ancien harness (#733), la cause « deja rencontree » (#310/#161) -- et le mecanisme garde, ancre sur sa source (documentation Harmony « Chemins implicites » ; documentation Microsoft `about_Execution_Policies` : la strategie requise, la GPO qui l'emporte sur tout lancement, sans promettre de la contourner). Les 24 cas changes ou neufs (6c, 12e, 12f, 12g, 12g-2, 13h, 16a-1 a 16a-16, 16b, 16c) tombent sur les pages de `HEAD` d'avant ce retrait. | ancrage |

**Tombe sur la doc d'avant** (mesures des 2026-09-29 et 30, tests actuels, pages remplacees) :
**46** cas sur les pages d'avant ces corrections, **51** sur celles de la version precedente
du depot (scripts actuels dans les deux mesures). Une ancre **negative** ne porte que sur une phrase qui a reellement figure,
fausse, dans une version de ces pages : elle garde son retour, rien d'autre.

> **Ce que les cas 12\* a 14\* ancrent, et comment.** Ils cherchent la **phrase**, pas le
> numero d'issue ni la mise en page : le markdown est aplati avant la recherche (les blocs
> `>` sont replies a 95 colonnes, une affirmation y est coupee en deux). Un numero seul se
> reecrirait n'importe ou dans le fichier sans rien garder.

> **Ce que ces cas ne peuvent pas garder** : les durees elles-memes, et le comportement de
> xwin7. `>45 min`, `~4.5 min`, `~20s` ne sont pas mesurables dans ce depot -- il faut un
> `xwin7.exe`. Les deux premieres viennent du commit de livraison initiale et n'ont **aucune
> mesure tracable** ; les bornes basses viennent d'un partenaire. Les quatre cas de perimetre
> et le ciblage d'une surcharge sont des mesures faites sur un poste Divalto le 2026-09-29 :
> ces cas gardent que la page les dit, pas qu'xwin7 s'y tient. Il en va de meme de la
> surcharge compilee dans un harness (#733) : la page cite la mesure, le test garde la
> phrase.
