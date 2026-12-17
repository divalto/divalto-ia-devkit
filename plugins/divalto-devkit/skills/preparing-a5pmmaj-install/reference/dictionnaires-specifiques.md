# Finir un dossier de version : standard, cannibalisations, dictionnaires specifiques

Les surcharges (`<dico>u.dhsd`) sont traitees par la matrice et le placement ; il reste trois
points pour que chaque dossier `Version<V>` soit complet.

## Contenu

- [1. Passe sur les dictionnaires standard](#1-passe-sur-les-dictionnaires-standard)
- [2. Cannibalisations](#2-cannibalisations)
- [3. Dictionnaires specifiques](#3-dictionnaires-specifiques)
- [4. Dictionnaires hors pack](#4-dictionnaires-hors-pack)
- [Exemple reel](#exemple-reel)

## 1. Passe sur les dictionnaires standard

Les anciens runtimes toleraient des tables dont la taille memoire etait inferieure a la
description ; l'editeur actuel refuse de sauvegarder un tel dictionnaire et xwin7 le signale a
l'ouverture : "Table T invalide, la taille de la table (n) est plus grande que la taille memoire
(m)". Regle : `taille memoire >= taille + 2 x LgPack` (`Taille=<taille>,<taille memoire>`,
`Pack=<position>,<LgPack>` dans chaque `[TABLE]`).

`check_std_memory.py --install-dir ... --versions ...` l'applique hors ligne a tous les
dictionnaires standard du cheminement en quelques secondes. Sur un repertoire d'installation
recent (pack X.13), attendre 0 anomalie : la regle vise surtout les versions 6.x et 7.x. Une anomalie sur un
standard ne se corrige pas (standard protege) : la remonter a Divalto.

Le meme script sert a verifier un dictionnaire specifique apres une modification par script
(`--dhsd <fichier>`) : `modify_field_nature.py` (devkit) agrandit `Taille=` mais pas la taille
memoire, et xwin7 refuse ensuite le dictionnaire.

## 2. Cannibalisations

Une cannibalisation est un dictionnaire standard modifie par l'integrateur et place avant le pack
dans les implicites (`fichiers\` du projet). On ne copie jamais le dictionnaire cannibalise dans un
dossier de version (il ecraserait les nouveautes du standard) : on reporte la modification sur le
standard de chaque version qui ne l'a pas encore.

`find_cannibalisations.py --pack-dir <dossier fichiers du pack initial> --project-files <fichiers>
--fhsql-dir <FHSQL de depart> --install-dir ... --versions ...` (le dossier `fichiers` du pack, pas
`sources` ni `objets` qui n'ont pas de `.dhsd` ; le FHSQL de la base avant migration) :

| Sortie | Sens | Geste |
|--------|------|-------|
| cannibalisation | standard du projet different du pack (hors lignes `Version=`/`DateM=`), lignes ajoutees et retirees listees, "en service" si le FHSQL client porte la meme version | arbitrer : garder (reporter) ou abandonner |
| rattrapee des V | le standard de la version V contient toutes les lignes ajoutees | ne reporter que sur les versions precedant V |
| copie sans objet | standard du projet identique au pack | rien pour la base ; a supprimer du projet migre (cote sources) |
| FHSQL client different du pack sans cannibalisation dans le projet | dictionnaire en service modifie hors projet | comprendre d'ou vient l'ecart avant de continuer |

Reporter une cannibalisation = inserer les lignes ajoutees au meme endroit du standard de la
version, par `writing-diva-files` (`patch_file.py --force-structured --op insert --line <n>
--position after`), apres avoir verifie l'ancrage (lignes precedente et suivante) dans chaque
version : les numeros de ligne different d'une version a l'autre. Pas de `.bak` dans les dossiers
de version. Les lignes `Version=` et `DateM=` ne se reportent pas.

> CHECKPOINT -- Chaque cannibalisation se decide avec le collaborateur : il sait pourquoi elle
> existe (ici "champ rendu multilingue"), si elle a un effet sur la structure SQL, et si le
> standard l'a reprise.

## 3. Dictionnaires specifiques

Un dictionnaire specifique (`mifdd.dhsd`, declare dans les `[communs]` des `.dhpt`) est autonome :
ses propres `[CHAMP]`, ses tables, ses bases. xwin7 ne le met jamais en conflit avec le standard.
Mais quand il reprend par son nom un champ standard dont la Nature change au cours du
cheminement, ses tables doivent suivre, sinon les donnees copiees du standard y sont tronquees.
Cas connus : prefixes de numero de piece en X.2, indice article en X.7 (`GrRef` 41 ->
49), zone adresse en X.9 (`Adr` 450 -> 500, `AdrTb` 450*5 -> 500*5).

`compare_spe_fields.py --spe <dico> --std-from-dir Version<initiale> --std-to-dir Version<finale>`
liste les champs homonymes et distingue :

- **a aligner** : Nature du specifique = Nature standard initiale, et le standard change ; les
  tables qui l'utilisent sont donnees avec leur rattachement (SQL ou travail) ;
- **semantique propre** : Nature du specifique deja differente du standard initial (meme nom,
  autre usage) : rien a faire ;
- **change sans table** : champ declare mais inutilise : aligner par coherence, sans effet ;
- **a convertir** : le champ est devenu, dans le standard final, le SOUS-CHAMP d'un champ compose
  qui n'existait pas dans le standard initial, et le standard ne l'emploie plus seul dans ses
  tables (`BlNo` -> `FullBlNo` = `PrefBlno` + `BlNo`) : changer sa Nature ne suffit pas, il faut le
  remplacer dans les tables (etape 3ter). Ce verdict ne regarde pas la Nature ;
- **a verifier** : le standard a remplace le sous-champ par le compose dans certaines tables et
  le garde seul dans d'autres (`Ref` / `FullRef`) : pas de conversion automatique, decision du
  collaborateur.

Aligner, sur une copie (`<migration>\surcharges\<V>\<dico>.dhsd`) :

1. champ simple : `managing-diva-dictionaries` `modify_field_nature.py --path <copie> --field
   GrRef --new-nature 49` (dry-run d'abord ; decale les tables et les index) ; **puis corriger la
   taille memoire** de chaque table touchee (`Taille=5008,5000` -> `Taille=5008,5008`,
   `check_std_memory.py --dhsd` le detecte) ;
2. champ tableau (`450*5`) : refuse par le script, patch manuel par `writing-diva-files` : ligne
   `Nature=` du `[CHAMP]`, puis les champs qui suivent dans chaque table decales de
   `(nouvelle - ancienne) x occurrences`, `Taille=` verifiee ;
3. controle xwin7 du dictionnaire seul (`xwin_fusiondico.py --dico-origine <copie>`) : il
   fonctionne sans surcharge et applique le controle complet ;
3bis. **reprendre la couche `[CHAMPL]`** du champ aligne : un champ compose (ex. `GrRef`) a un
   bloc `nom=<champ>` / `[CHAMPL]` qui le decompose en champs locaux, donc en colonnes SQL.
   `modify_field_nature.py` ne le re-propage pas (il previent). Il faut la decomposition du
   standard cible et les `[CHAMP]` / `[CHAMPL]` qu'elle reference et qui manquent (X.13 :
   `GrRef` = `FullRef,1` + `Sref,34` ; `FullRef` Nature 33 = `Ref,1` + `ArtInd,26` ; `ArtInd`
   Nature 8). Sans cela, la Nature annonce 49 octets mais la synchro SQL ne cree pas `ARTIND`,
   et ni `validate_dhsd` ni xwin7 ne le signalent (constate en migration reelle) ;
3ter. **champ devenu sous-champ d'un compose** (verdict "a convertir") :
   `align_spe_dictionary.py --spe <copie> --std-to-dir Version<finale> --convert blno,cdno,fano
   --pack 223 --user <login>` remplace le champ par le compose dans chaque table du specifique
   (champs suivants decales, `Taille=` conservee si le compose y tient, refus sinon), ajoute les
   `[CHAMP]` du compose et des autres sous-champs et le `[CHAMPL]` du standard final (copies,
   `Gel=1` ; section `[CHAMPR]` creee si le specifique n'en a pas), aligne la Nature du sous-champ
   (il sert desormais a la decomposition) et `Versionbase=` des bases touchees. **Refuse** un
   champ present dans un `[INDEX]` du specifique : le recalcul des cles n'est pas gere, conversion
   a la main. Lancer `modify_field_nature.py` (champs simples) et `--fields GrRef` avant : le
   decalage se calcule sur les positions du moment. Table rattachee a une base SQL : le compose
   est un surchamp, il n'a pas de colonne -- `BLNO` reste (donnees conservees), `PREFBLNO` est
   ajoutee, vide sur les lignes existantes ;
4. **incrementer `Versionbase=`** des blocs `[BASE]` dont une table change (seules les tables
   listees sous `[TABLES]` d'un `[BASE]` existent en SQL ; une table de travail n'a pas de base),
   avec la valeur du pack final (`223`) : sans changement de version du fichier, XPSQL n'a rien
   a resynchroniser.

   Les etapes 3bis et 4 sont faites par `align_spe_dictionary.py --spe <copie> --std-to-dir
   Version<finale> --fields GrRef --pack 223 --user <login>` : il affiche le plan (operations de
   bas en haut, contenu attendu et nouveau) et `--apply` l'execute par `patch_file.py`, copie
   embarquee dans `scripts/` de celui de `writing-diva-files`. Relance a vide = 0 operation. Verifie sur la
   migration reelle : le plan reproduit exactement la correction faite a la main ;
5. placement dans les dossiers de version : `place_overloads.py --spe-dicos mifdd --variant
   <V>=<dossier>`.

Ce qu'A5PMMAJ fait d'un specifique place dans les dossiers de version : il le migre comme
le standard, **a condition que le dictionnaire ait reellement change** (decomposition `[CHAMPL]`
et `Versionbase=` du fichier, pas seulement la Nature). Premiere migration reelle : la variante
n'avait que la Nature 49 (`[CHAMPL]` encore `Ref,1` + `Sref,26`, `Versionbase` inchange) :
A5PMMAJ n'a rien eu a faire, `ft` est restee sans `ARTIND` et `mifdd` en service est reste celui
de depart. Les etapes 3bis et 4 (`align_spe_dictionary.py`) evitent cela ; apres un oubli, il
faut corriger la variante et refaire une passe complete de migration (base de depart restauree),
pas une synchro a part. **Ne jamais copier la variante dans le dossier FHSQL de la base** : ce
dossier est l'image du schema SQL, XPSQL y copie lui-meme le dictionnaire apres la synchro.

Strategie de variante : un specifique etant autonome, une seule variante alignee sur la version
finale convient pour toutes les versions (elle n'est lue qu'a la synchro finale). Les variantes
par version de rupture ne s'imposent que si l'integrateur veut suivre strictement l'evolution du
standard.

> CHECKPOINT -- Le collaborateur choisit la strategie et relit le diff de la variante. Vigilance
> donnees a transmettre a l'etape A5PMMAJ / post-migration : si le standard transforme les valeurs
> d'un champ (ex. `GrRef` avec indice article en X.7), les valeurs copiees dans les tables du
> specifique ne sont pas transformees par les scripts du pack.

### Champs devenus sous-champs d'un compose (mesure 7.5e -> X.13)

Composes de 2 ou 3 sous-champs absents du standard 7.5e, dont le sous-champ n'est plus employe
seul dans aucune table du standard X.13 qui le portait (nombre de tables ou le standard l'a
remplace) :

| Compose (X.13) | = | Tables remplacees |
|---|---|---|
| `FullPiNo` | `PrefPiNo` + `PiNo` | 112 |
| `FullCdNo` | `PrefCdno` + `CdNo` | 22 |
| `FullPiece` | `PrefPiece` + `Piece` | 22 |
| `FullOfNo` | `PrefOfno` + `OfNo` | 20 |
| `FullBlNo` | `PrefBlno` + `BlNo` | 19 |
| `FullDvNo` | `PrefDvNo` + `DvNo` | 17 |
| `FullOmNo` | `PrefOmNo` + `OmNo` | 17 |
| `FullFaNo` | `PrefFaNo` + `Fano` | 10 |
| 30 autres | `FullPiNoD`, `FullPiNoF`, `FullCdnoPere`, `FullRlvno`, `FullAcNo`, `FullRefCo` (= `RefCo` + `ArtIndCo`), `FullNumCde` (= `PrefCdno` + `NumCde`)... | 1 a 7 |

Motif de 38 des 41 composes mesures (ceux-ci et les cas mixtes ci-dessous) : prefixe (Nature 10)
en position 1 + numero (10,0) en position 11, pour un compose de Nature 20. Les trois autres
associent une reference a son indice : `FullRef` et `FullRefCo` (33 = 25 + 8), `FullReffo`
(60 = 40 + 20). Ces decompositions sont absentes du standard 7.5e (et de `Version75d`) et
presentes des `VersionW3` (47 `[CHAMPL]` `Full*` a 2 sous-champs, 55 en W4) : pour une origine
7.5e, c'est le standard du premier dossier W du cheminement qui les montre.

Cas mixtes, signales "a verifier" : `FullRef` (`Ref` remplace dans 7 tables, garde seul dans
27), `FullReffo` (`RefFo` : 6 / 15), `Numero_Piece_Entier` (8 / 1). Ecartes du critere : les
`[CHAMPL]` de plus de 3 sous-champs (`communpve`, `zoneparam`), qui sont des zones de
regroupement, pas des composes.

`fano` de `gafdd` 7.5e porte la Nature `8` (alphanumerique) quand tous les autres
dictionnaires le declarent `8,0` : erreur du standard, corrigee des X.1 (`FullFaNo` comme
ailleurs). Le verdict "a convertir" ne depend pas de la Nature, il n'en est pas affecte.

## 4. Dictionnaires hors pack

Le FHSQL client peut declarer des dictionnaires absents du pack ERP et du repertoire
d'installation (ex. `ppfdsndd.dhsd`, `ppfnqdsdd.dhsd` : Divalto Paie). A5PMMAJ ne les migre pas ;
ils restent tels quels et leurs declarations doivent etre conservees dans le FHSQL de la version
finale. A confirmer avec le collaborateur (autre produit a migrer separement ?).

## Exemple reel

Projet X.5 -> x.13, 8 versions :

- passe standard : 176 dictionnaires, 25 190 tables, 0 anomalie ;
- une cannibalisation `gtfdd.dhsd` (bloc `[PROPLOC] ZoomRes=1 Nom=Lib80` sur `PrdtAssor`,
  "champ rendu multilingue"), en service, rattrapee par le standard des X9 : reportee sur X6, X7,
  X8 (3 insertions de 4 lignes) ; `ggfdd.dhsd` copie sans objet ;
- `mifdd.dhsd` (315 champs, 14 tables) : `GrRef` 41 -> 49 (table `ft`, SQL : 181 champs et un
  index decales, taille memoire corrigee a la main), `AdrTb` 450*5 -> 500*5 (table de travail,
  18 champs decales de +250), `Adr` declare mais inutilise ; variante unique alignee sur X13,
  controle xwin7 OK, placee dans les 8 dossiers ;
- `ppfdsndd`, `ppfnqdsdd` : Paie, hors perimetre.

Projet 7.5e -> x.13 : `mifdd.dhsd`, table de travail `miStatVRp` : `cdno`, `blno`, `fano` (8,0)
"a convertir" en `FullCdNo`, `FullBlNo`, `FullFaNo` (20) ; `GrRef`, `Dos`, `repr` "a aligner".
Chaine rejouee sur une copie (`modify_field_nature.py` pour `repr`, `Dos`, `GrRef`, puis
`--fields GrRef`, puis `--convert cdno,blno,fano`) : positions des 11 tables, 22 `[CHAMPL]` et
Natures des 116 `[CHAMP]` identiques a la variante faite a la main et validee par xwin7 (0
erreur). Ecarts : `Taille=` agrandies par `modify_field_nature.py` (mode par defaut, la variante
manuelle les avait gardees), `Flags=` et libelles des `[CHAMP]` copies du standard. Controle
xwin7 du resultat rejoue : KO tant que la taille memoire des 5 tables agrandies par
`modify_field_nature.py` n'est pas corrigee (`Taille=512,500`...), 0 erreur ensuite --
`--convert` garde `Taille=`, il n'ajoute pas d'anomalie.
