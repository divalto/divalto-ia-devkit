---
name: linting-diva-code
description: >
  Analyse les fichiers source DIVA (.dhsp, .dhsq, .dhsd, .dhsf, .dhsi, .dhse, .dhpt, .dhps, .sql)
  -- un fichier, ou tout un repertoire (audit du specifique d'un client : synthese par regle et
  par fichier, compagnons de surcharge ecartes, constats herites du standard retires) -- et
  produit un rapport de constats a verifier classes par severite, au regard de 95 regles, dont 11
  controles qualite CI (shift-left des moulinettes nightly) : anti-patterns connus (dont regles
  dictionnaire D04/D10/D11, masque E12-E23 incluant normes graphiques) et regles de syntaxe DIVA.
  Liste aussi les candidats d'un audit d'optimisation (modules en double, lectures SQL dans une
  boucle), a qualifier avant de les restituer. A utiliser pour controler
  la qualite du code avant compilation ou apres generation, et pour auditer un pack client.
---

# Linting DIVA Code

## Contenu

- Utilisation rapide (options, code de sortie, audit d'un repertoire, compagnons et herites)
- Regles implementees (V1)
- Regles reportees (V2)
- Interpretation du rapport
- Candidats d'un audit d'optimisation
- Metriques d'un masque (`dhsf_info.py`)
- References

---

## Utilisation rapide

```
py linting-diva-code/scripts/lint_diva.py --path "chemin/fichier.dhsp"
py linting-diva-code/scripts/lint_diva.py --path "chemin/sources_client" --recursive --format summary
```

Sortie JSON : `{file, type, errors[], warnings[], infos[], summary: {total, errors, warnings, infos}, non_verifie[]}`,
plus `herites_du_standard` sur un masque de surcharge (voir plus bas)

`non_verifie[]` (`{rule, line, raison}`) : ce qu'une regle n'a pas pu trancher -- un fichier inclus
ou un dictionnaire introuvable. Ni constat, ni silence ; **sans effet sur le code de sortie** : un
exit 0 avec des `non_verifie` n'est pas un fichier verifie. Sur du specifique, passer
`--search-dir` vers les sources et les dictionnaires du standard livre.

Chaque element de `errors[]` / `warnings[]` :
```json
{
  "rule": "S01",
  "severity": "error",
  "line": 42,
  "message": "Concatenation avec + au lieu de &",
  "context": "  s = a + b"
}
```

### Options

| Option | Description |
|--------|-------------|
| `--path` | Fichier a analyser, ou **repertoire** (audit, voir plus bas) -- obligatoire. Une sauvegarde ou une copie de travail (`ecran.dhsp.bak`, `ecran.dhsp.devkit.bak`, `ecran.dhsp.bak_1234`, `ecran.dhsp.new`) est lintee **sous son nom d'origine** (`ecran.dhsp`) : stderr le dit (« lu comme ») |
| `--rules` | Filtrer par codes de regles (ex: `S01,S02,Z03`) — **et seul moyen d'activer les regles hors defaut**. Aucun code connu : code 2 |
| `--severity` | Filtrer le rapport par severite (`error`, `warning`, `info`, `all`) -- **filtre, pas seuil** : `--severity warning` ne garde que les avertissements, et le code de sortie se calcule sur ce qui reste |
| `--format` | Format de sortie (`json`, `text`, `summary` -- la synthese seule) — defaut: `json` |
| `--search-dir` | Repertoire ou chercher les fichiers inclus (Z08, Z15), les sources des modules declares (S15) -- Z15 y cherche aussi la `Find_<X>` publique qu'un `Check_*_Field_*` appelle --, les dictionnaires (CI08, R01, R13) et les dictionnaires de RecordSql `.dhsq` (R09-R11), apres celui du fichier -- repetable. Pour un specifique : les sources et les dictionnaires du standard livre |
| `--fail-on` | Severite a partir de laquelle un constat fait sortir en 1 : `error` (defaut), `warning`, `info` (tout constat) |
| `--recursive` | Repertoire : parcourir aussi les sous-repertoires (sinon ils sont comptes, pas parcourus). `_back` et les repertoires dont le nom commence par un point ne le sont jamais |
| `--extensions` | Repertoire : extensions a analyser (ex. `dhsp,dhsf`) -- defaut : les 9 du linter |
| `--exclude-pattern` | Repertoire : motifs de **nom** de fichier a ecarter (ex. `*_old.*,zz*`), casse ignoree. Les fichiers ecartes sont comptes |
| `--include-base` | Repertoire : analyser aussi les compagnons de surcharge `<masque>_base.dhsf` / `.dhsi`, ecartes et comptes par defaut |

### Code de sortie

| Code | Sens |
|------|------|
| `0` | Aucun constat rapporte au seuil `--fail-on` -- par defaut, **aucune erreur** (avertissements et infos possibles : ils ne sont pas bloquants) |
| `1` | Au moins un constat rapporte au seuil -- par defaut, au moins une erreur |
| `2` | Pas de verdict : option invalide, fichier introuvable ou illisible, extension non supportee, aucune regle connue dans `--rules` ou aucune qui s'applique au type du fichier, erreur interne d'une regle -- le message, sur stderr, nomme l'endroit (en mode fichier, rien sur stdout ; un audit rend son rapport, voir plus bas) |

Le code se calcule sur les constats **rapportes**, apres `--rules`, `--severity` et le retrait
des constats herites du standard : il se verifie sur `summary`. `non_verifie[]` est sans effet sur lui. Mode strict, pour une CI qui
doit echouer aussi sur les avertissements : `--fail-on warning`. Un `--severity` qui exclut
toutes les severites du seuil (`--severity warning` avec le seuil par defaut) ne peut jamais
faire echouer : stderr le dit.

> **Quel nom est reconnu comme sauvegarde ?** Tout nom ou une extension traitee est suivie
> d'au moins un suffixe -- pas seulement `.bak` : `rapport.dhsp.log`, nomme explicitement, est
> lui aussi linte comme `rapport.dhsp`, et `notes.sql.txt` comme du `.sql`. Il faut un radical :
> `.dhsp.bak` reste refuse (extension non supportee). stderr dit toujours sous quel nom le fichier
> a ete lu.

> **Comparer avant / apres un patch** : linter la sauvegarde que pose le patch
> (`ecran.dhsp.devkit.bak`), puis le fichier. La sauvegarde est lue sous le nom d'origine :
> les regles qui lisent le nom (S14, R04, D11...) rendent le meme verdict sur le meme
> contenu. Elle est glissante : elle porte l'etat d'avant le **dernier** patch.

### Audit d'un repertoire

`--path` sur un repertoire analyse chaque fichier, dans la meme execution et par le meme
traitement que le mode fichier (memes constats), et rend la synthese d'une revue. Avec
`--format summary`, la synthese seule :

- **le perimetre** : regles jouees (et celles du jeu hors defaut, non executees), severite
  rapportee, seuil `--fail-on`, repertoires de recherche (`--search-dir` : le resultat en depend) ;
- **les fichiers** : analyses, ignores avec leur raison (extension non supportee, sauvegarde ou
  copie de travail, nom commencant par un point, hors `--extensions`, `--exclude-pattern`),
  compagnons de surcharge non analyses, repertoires non parcourus, fichiers en echec. **Aucun
  n'est ecarte en silence** ;
- **les constats a verifier** par severite, les constats herites du standard retires, les
  fichiers sans constat -- dont ceux qui ont des points non verifies : sans constat n'est pas
  verifie ;
- **les regles**, par severite puis par nombre de constats, avec le nombre de fichiers touches et
  un exemple ; **les fichiers les plus charges** (erreurs, puis avertissements, puis infos), et ce
  qui reste, chiffre. Ni score ni taux de « conformite ».

En JSON : `{perimetre, summary, by_rule[], top_files[], ignored[], companions_not_analysed[],
directories_not_walked[], failed[], files[]}`, chaque element de `files[]` ayant la forme d'un
rapport de fichier. Un fichier illisible, ou qui fait planter une regle, est liste dans
`failed[]` et l'audit continue.

**Code de sortie d'un audit** : la regle du mode fichier, sur l'ensemble -- `1` si un constat
rapporte atteint le seuil (les fichiers en echec sont alors signales sur stderr : le verdict ne
les couvre pas) ; sinon `2` si un fichier est en echec, si `--rules` n'a rien joue ou si rien
n'est analysable ; sinon `0`. Le rapport est rendu meme en `2`, pour les fichiers analyses.

Le repertoire `_back` n'est jamais parcouru : Xwin y sauvegarde la surcharge et son masque de
base avant une mise a niveau, suffixes d'un indice -- chaque masque serait compte plusieurs fois.
Une sauvegarde (`x.dhsp.devkit.bak`) n'est pas non plus ramassee : elle se linte en la nommant.
Un lien ou une jonction n'est pas suivi (il menerait hors de l'arborescence auditee, ou bouclerait
sur elle) : il est compte. Un repertoire illisible est en echec, comme un fichier illisible.

### Compagnons de surcharge et constats herites du standard

Un masque surcharge `<masque>u.dhsf` a un **compagnon** `<masque>_base.dhsf` (ou `.dhsi`) : la
copie du masque standard sur lequel il a ete construit, gardee pour generer les surcharges de la
version suivante. Il n'y a rien a y corriger.

- **En audit, les compagnons ne sont pas analyses** : ils sont comptes et listes
  (`--include-base` les analyse). Ils sont reconnus a leur nom, suffixe `_base` exact -- pas a
  leur contenu, identique a un masque du standard. La presence et la coherence des compagnons
  `.dhsf`, utiles a une migration, se controlent avec
  `manipulating-dhsf-screens/scripts/check_compagnons_surcharge.py` (les `.dhsi` y sont listes,
  sans etre examines).
  Un compagnon nomme dans `--path` est analyse : stderr rappelle que c'est une copie du standard.
- **Dans une surcharge, un defaut de mise en page herite du standard n'est pas rapporte** : un
  constat d'une regle de mise en page (`E01`, `E09`, `E14` a `E21`, `Z16`) present a l'identique
  dans le compagnon (meme regle, meme severite, meme message, meme ligne de source -- le numero
  de ligne ne compte pas, la surcharge le decale) est retire du rapport, compte dans
  `herites_du_standard` (`{compagnon, nombre, constats[]}`) et sans effet sur le code de sortie.
  Un constat sur le **code** n'est jamais herite (`S15`, `S16`, `CI03`, `E22`, `E12`...) : dans
  une surcharge, le bloc `[diva]` est le code du partenaire, celui du standard est passe en
  `[diva_base]`. Ce que le partenaire a modifie reste rapporte. Une surcharge dont le compagnon
  est absent garde tous ses constats, et `herites_du_standard.raison` le dit. Valable en mode
  fichier comme en audit. Limite : les constats s'apparient un a un, au nombre -- un constat
  sans identifiant propre (`E01` : `[champ]` sans `[presentation]`) que le partenaire corrige a
  un endroit et reproduit a un autre reste compte comme herite.

> **Regles hors du jeu par defaut.** Certaines regles auditent une **convention maison**,
> pas un defaut : leur constat n'est ni une erreur de compilation ni un dysfonctionnement.
> Elles ne s'executent donc **que si on les demande** par `--rules`. Aujourd'hui :
> **`CI01`** (`SetModuleInfo` absent — l'information lue par `ModuleInfo`, dont Divalto se sert pour afficher les versions : systematique dans le
> standard, libre en specifique). A activer si la politique du projet est de tracer les
> releases : `--rules CI01`. Detail : [reference/rules-ci.md](reference/rules-ci.md).
> Et **`S17`** (declaration jamais citee : un nettoyage, a lancer a la demande, `--rules S17`).

---

## Regles implementees (V1)

### Par type de fichier

| Type | Categories | Regles |
|------|-----------|--------|
| `.dhsp` | S, L, Z, M, F, R, CI | S01-S02, S04, S10-S19, L01-L04, Z03, Z08, Z12, Z15, M01-M05, F02-F04, R09-R10, R12, R15, CI02-CI04, CI10-CI11 |
| `.dhsq` | S, R, CI | S07, R01-R05, R08, R11, R13-R14, CI05-CI06, CI08-CI09 |
| `.dhsd` | D, Z | D04-D14, Z14 |
| `.dhsf` | S, E, Z, R, CI | S06, S12, E01, E08-E10, E12-E23, Z16, CI03, S15-S16, S18-S19 (bloc `[diva]`), R09-R10 (`[diva]` et `[enregistrements]`) |
| `.dhsi` | E, R | E22, R09-R10 |
| `.dhse` | _(aucune par defaut)_ | — |
| `.dhpt` | P | P01-P02, P05, P13-P15 |
| `.dhps` | P | P01-P02, P04, P06-P07, P12 |
| `.sql` | CI | CI07 |

### Par severite

**Errors** (risque fort : refus a la compilation, dysfonctionnement ou corruption probable -- a verifier en priorite) : S01, S04, S06-S07, S10-S12, S14 (le fichier se declare lui-meme comme Module), S15 (calcul ou litteral passe par adresse), S16 (`Return` sans `Gosub`), S18 (mot-cle de l'autre nature dans une routine : `Beginp` ou `PReturn` dans une `Function`, `Beginf` ou `FReturn` dans une `Procedure`), S19 (identifiant au nom d'une instruction du langage -- Erreur 94), E22 (Module de `[diva_base]` appele dans `[diva]`), R08, R09 (RecordSql consomme, absent de son `.dhsq` -- renomme ? instance prise pour le nom ?), R11 (surcharge que sa base ne nomme pas -- Erreur 56), R13 (champ masque pour SQL dans un `<SELECT>` : pas de colonne dans la table), R14 (colonne typee sans `Name=` sous `ZoomOptimize`), L01-L04, P01-P02, P04-P07, D05-D09, E10, E16 (champ audit absent de l'onglet Identifiants), E20 (groupbox sous-dimensionne -- **ne se declenche que sur un groupbox aux enfants imbriques ; mesure : 0 sur les masques reels**, cf. `reference/rules-dhsf-normes.md`), CI02, CI04, CI06, CI08

**Warnings** (best practice manquante) : S02, S13 (champ de dictionnaire recopie dans un champ plus court : valeur tronquee, ou 0 au-dela de la partie entiere -- `reference/rules-syntax.md`), Z03, Z08, Z12, Z15, Z16 (suffixe FK fiable sans f8=<zoom> dans [touches] du masque), M01-M05, R01-R05, R10 (macro `Define` qui nomme un RecordSql absent), R12 (`Init()` ou recherche sur l'instance d'un Reader, dans sa boucle -- `reference/rules-recordsql.md`), R15 (`UpdateWhere` sans `InitForUpdateWhere` sur la meme instance), P12-P15, D04, D10-D14, E01, E08-E09, E12, E17 (ordre onglet Identifiants non canonique), E19 (taille ecran hors normes), E21 (gap insuffisant entre groupbox), E23 (bouton de toolbar ou de menu a traitement sans `wid_ressource`), F02-F04, CI03, CI05, CI07, CI09-CI11

**Infos** (indication non bloquante) : E13-E15, Z14 (suffixe FK standard, rappel Check_*), E18 (espacement hors valeurs canoniques 5, 8, 10, 12, 14, 16, 18, 26 -- tolerance pratique constatee en X.13)

**Hors jeu par defaut** -- audit de **convention** : le constat n'est ni une erreur de compilation ni un dysfonctionnement. Activation explicite par `--rules <code>`.

| Regle | Severite | Convention auditee | Pourquoi hors defaut |
|-------|----------|--------------------|----------------------|
| `CI01` | `info` | `SetModuleInfo` present -- information lue a l'execution par `ModuleInfo` (`.dhsp`, `.dhsq`, `.dhsf`, `.dhsi`, `.dhse`) | Non obligatoire : aucun effet a la compilation, mais un module sans elle n'expose pas sa version a l'execution. Systematique dans le standard, **libre en specifique** -- ~860 constats sur un specifique mesure. |
| `P09` | `info` | `zdiva.dhsp` dans `[includes]` d'un `.dhps` | Le standard livre ne le fait **jamais** (0/2304), un specifique le fait a 80-98 %. Active par defaut, elle remonte 100 % des sous-projets du standard -- que l'on linte couramment comme **modele de reference**. |
| `S17` | `info` | Declaration de portee module (`HFile`, `Record`, variable) jamais citee dans le fichier ni ses inclus (`.dhsp`) | Un nettoyage, pas un defaut : 619 constats dans 414 fichiers du standard. Declarations publiques, fichiers inclus et membres de `Structure` exclus -- `reference/rules-syntax.md`. |

---

## Regles reportees (V2)

Necessitent analyse semantique ou cross-file : S08, Z01, Z04-Z07, Z09-Z10, R06, R07, P03, P08, P10, P16, E02-E07, E11, F01

---

## Interpretation du rapport

**Un constat est un point a verifier ; la compilation fait foi.** Le linter n'est pas assez
developpe pour trancher seul : un standard qui compile porte des « erreurs » (sur 60 fichiers du
standard mesures, la regle S03 -- retiree depuis, la documentation permettant ce qu'elle refusait -- en signalait 45 dans 3 fichiers). Un audit se restitue apres qualification, le volume
brut a part.

- **Erreurs** : risque fort (refus a la compilation, dysfonctionnement ou corruption probable) --
  a verifier en priorite avant de compiler ; ce sont elles qui font sortir en 1
- **Warnings** : best practices — corriger idealement, mais pas bloquant (code 0, sauf `--fail-on warning`)
- **Infos** : indications, non bloquantes
- **Aucun constat** n'est pas « conforme » : un fichier peut avoir des points `non_verifie` (un
  inclus ou un dictionnaire introuvable), et le jeu par defaut n'execute pas `CI01`, `P09`, `S17`
- **Le linter ne verifie pas qu'un identifiant est declare** : une constante qu'une surcharge
  attend d'un `Include` qu'elle n'a pas (`Erreur 99 : Mot inconnu`, #922) ne se voit qu'a la
  compilation -- `compiling-diva-projects`, `reference/compilation-errors.md`

### Boucle de retroaction

```
Generer (script) → Valider (lint_diva.py) → Corriger (LLM) → Re-valider
```

---

## Candidats d'un audit d'optimisation

Le linter ne detecte ni la duplication entre modules ni les lectures repetees dans une boucle.
Un outil a part les liste, comme **candidats a verifier -- pas des defauts** :

```
py linting-diva-code/scripts/audit_candidats.py --path "chemin/sources_client" --recursive --format text
```

- **Doublons** : modules `.dhsp` dont les lignes de code significatives se recouvrent a
  `--seuil` (defaut 0,8 ; `--lignes-min` 20). Des copies identiques forment **un** groupe, quel
  que soit leur nombre ; les autres paires se trouvent par une ligne rare -- portee par 20 modules
  au plus : au-dela de 20 modules quasi identiques mais pas identiques, la ressemblance n'est
  pas vue.
- **Lectures SQL dans une boucle**, dans les `.dhsp` et dans le code `[diva]` des masques
  (`.dhsf`, `.dhsi` ; pas `[diva_base]`, ni les compagnons `_base`) : un appel RecordSql qui
  interroge la base (`Select`, `ReaderSelect`, `Exists`, `GetCount`... -- pas une methode de
  `.Where` ou de `.OrderBy`, qui construit la requete) ou une fonction d'acces de Module Check
  (`Seek_`, `SeekAndLoad_`, `Load_`, `Give_`, `Find_`, `Exists_` -- eventuellement servie par
  son cache), a l'interieur d'une boucle `For`, `Do`, `Loop` ou `Repeat` -- la condition d'un
  `Do While` ou d'un `Until` comprise (reevaluee a chaque tour) ; la borne d'un `For` ne compte
  que dans une boucle englobante. `Select_` et `ReaderSelect_` ne sont pas retenus : dans le
  standard, ces prefixes nomment aussi des rappels. Ni une lecture faite dans une procedure
  appelee depuis la boucle, ni la cardinalite de la boucle ne sont vues.
- **Volume mesure sur le standard** (4 506 modules compares, 7 755 sources lus) : 104 doublons
  candidats, 605 lectures en boucle dans 213 sources (dont 21 masques), presque toutes des
  fonctions de Module Check appelees ligne a ligne -- le plus souvent legitimes. D'ou l'etape de
  qualification.

**Qualifier avant de restituer**, avec le collaborateur : combien de tours fait la boucle en
production ? la lecture met-elle a jour par cle naturelle (legitime) ou relit-elle la meme cle a
chaque tour (un cache) ? le doublon est-il voulu ? Ne restituer que ce qui est verifie, le volume
brut a part.

**Marquer ce qui est qualifie**, dans le source du partenaire seulement (specifique et
surcharges ; le standard ne se modifie pas ; dans un masque, dans le bloc `[diva]`) : un
commentaire DIVA (`;`, `;*` compris), seul sur sa ligne, qui porte toujours le mot cle `devkit:`, pour
qu'une recherche de `devkit:` retrouve toutes les marques. Un texte libre peut suivre la valeur
(`; devkit: jetable -- reprise SIRH, a supprimer`).

| Marque | Ou | Effet |
|--------|----|-------|
| `; devkit: doublon-voulu de <autre fichier>` | dans **chacun** des fichiers du doublon | le doublon est ecarte quand chaque fichier en nomme un autre -- pour deux groupes de copies voisins (une entree), un fichier de l'autre groupe (sinon : rapporte, avec une note qui dit ou la marque manque) |
| `; devkit: jetable` | dans le module destine a disparaitre | ses lectures sont ecartees ; il sort de ses doublons |
| `; devkit: lecture-en-boucle-voulue` | avant la lecture -- des lignes de commentaire peuvent s'intercaler | la premiere ligne de code qui suit la marque : sa lecture est ecartee |

Ce qui est ecarte est compte (`ecartes_par_marque`) ; une marque que l'outil ne reconnait pas,
ou posee hors du bloc `[diva]` d'un masque, est rapportee (`marques_non_reconnues`). Un repertoire illisible est en echec (`en_echec`) ; un
lien ou une jonction n'est pas suivi. Code de sortie : `0` quand l'analyse est faite, candidats
ou non ; `2` sans verdict (usage, chemin introuvable, aucun source analysable). L'outil se lance
sur les sources du partenaire : sur le standard, un candidat ne peut pas etre marque.

---

## Metriques d'un masque (`dhsf_info.py`)

```
py linting-diva-code/scripts/dhsf_info.py --path "<masque.dhsf>"
```

Un releve, pas un constat : JSON avec la taille du fichier, `is_zoom`, le dernier identifiant
(`dernier_id`, `dernier_id_page`), les nombres de pages, d'onglets et d'enregistrements, les widgets
par type (`widgets`, `widgets_total`), les lignes du bloc `[diva]`, ses `Public Procedure`,
`Public Function`, `Include` et `Module`, et les pages vides (`empty_pages`).

---

## Tests

Les corrections de **faux positifs** ont une suite executable (un faux positif systematique
fait ignorer le rapport entier) :

```
py linting-diva-code/tests/run_all.py
```

Chaque cas garde une correction **et** la detection legitime qu'elle ne doit pas casser.
A lancer apres toute modification de `scripts/lint_diva.py` ou de `scripts/audit_candidats.py`
(l'audit de repertoire, les compagnons et les herites, les candidats ont chacun leur suite).

> `versions/v1/` est une **archive figee** (jeu de regles anterieur) : ne jamais l'editer.
> Le seul fichier vivant est `scripts/lint_diva.py`.

---

## References

- **Regles syntaxe + langage** : Voir [reference/rules-syntax.md](reference/rules-syntax.md)
- **Regles architecture zoom + mchk** : Voir [reference/rules-architecture.md](reference/rules-architecture.md)
- **Regles RecordSql** : Voir [reference/rules-recordsql.md](reference/rules-recordsql.md)
- **Regles projet + dict + masque** : Voir [reference/rules-project.md](reference/rules-project.md)
- **Regles CI (shift-left moulinettes)** : Voir [reference/rules-ci.md](reference/rules-ci.md)
- **Normes graphiques masques E16-E19** : Voir [reference/rules-dhsf-normes.md](reference/rules-dhsf-normes.md) (E16 champ audit absent de l'onglet Identifiants, E17 ordre non canonique, E18 espacements, E19 taille ecran)
