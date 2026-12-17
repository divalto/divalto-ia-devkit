# Corriger une surcharge de dictionnaire pour une version cible

Quand la matrice montre une **rupture** (une surcharge OK jusqu'a la version N-1, KO a partir de
N), il faut une **variante** de cette surcharge valable de N a la version finale. On ne touche
jamais a la surcharge d'origine du projet : on travaille sur une copie
(`<migration>\surcharges\<N>\<dico>u.dhsd`).

## Contenu

- [Lire l'ecart avant de toucher au fichier](#lire-lecart-avant-de-toucher-au-fichier)
- [Les gestes, cas par cas](#les-gestes-cas-par-cas)
- [Outillage et discipline de patch](#outillage-et-discipline-de-patch)
- [Donnees : point de vigilance](#donnees--point-de-vigilance)
- [Une ou plusieurs variantes ? (cas a / cas b)](#une-ou-plusieurs-variantes--cas-a--cas-b)
- [Exemple reel : gtfddu X5 -> X7](#exemple-reel--gtfddu-x5---x7)

## Lire l'ecart avant de toucher au fichier

1. `managing-diva-dictionaries` : `validate_dhsd.py --path <surcharge> --dhsd-standard
   <VersionN>\<dico>.dhsd`. Filtrer la sortie par regle : `DICT14` (metadonnees `Version=`/`DateM=`
   divergentes) est du bruit entre versions ; `DICT16` liste les `[CHAMP]` redeclares avec des
   attributs differents.
2. Comparer chaque objet cite par xwin7 entre la surcharge et le standard N : `[CHAMP]` (Nature,
   Flags, NomOdbc), `[TABLE]` (champs, positions, `Taille=`), rattachement `[BASE]`/`[BASEU]`,
   `[INDEX]`/`[INDEXL]`. Chercher la **cause** : champ standard agrandi (`GrRef` 41 -> 49 en X.7,
   indice article ; prefixes de numero de piece en X.2 ; adresse en X.9) ou objet specifique
   repris par le standard.
3. Presenter l'ecart et les gestes au collaborateur **avant** d'editer : c'est lui qui sait si
   les objets repris par le standard ont la meme semantique que le specifique.

## Les gestes, cas par cas

| Message xwin7 | Cause | Geste sur la variante |
|---------------|-------|------------------------|
| `Le champ <X> existe deja dans le dictionnaire` | `[CHAMP]` specifique repris par le standard N | si Nature/Flags/NomOdbc identiques (seul `Gel` differe : 1 surcharge, 3 standard) : supprimer le bloc `[CHAMP]` (option A). Sinon : arbitrage (renommer avec prefixe = option B, jamais redeclarer = option C interdite) |
| `La table <T> existe deja dans le dictionnaire` / `existe deja dans le fichier <F>` | `[TABLE]` specifique reprise par le standard | supprimer le `[TABLE]`, la ligne `Nom=T,0` du `[BASEU]` (et le `[BASEU]` entier s'il ne portait que cette table), les `[INDEX]` de la table et leurs lignes `[INDEXL]` ; verifier que le standard porte les memes index |
| `Le champ X est defini plusieurs fois dans la table T` | champ ajoute par la surcharge dans le container `U<T>` et devenu colonne standard de T | retirer la ligne du groupe `nom=U<T>` dans `[CHAMPR]` ; si le groupe devient vide, le supprimer avec son `[TABLEU] T` ; si des champs suivent, les decaler de la taille retiree (ou laisser un `Filler` de cette taille pour figer les offsets) |
| `Dans la table T, les champs A et B se chevauchent` (T specifique) | un champ standard utilise dans T a grandi | decaler de `delta` tous les champs apres A dans `[CHAMPS]` ; verifier `Taille=` (dernier champ + taille <= Taille), l'augmenter sinon |
| `il y a un trou devant le champ X` | un champ a ete retire sans decaler ni combler | decaler, ou poser un `Filler` de la bonne taille |
| `La taille des champs depasse ... la taille de la table T` | table specifique embarquant (`TableInsere=`) une table standard qui a grandi | augmenter `Taille=` de T (les deux valeurs) |

Les tables **de travail** (non rattachees a une `[BASE]`, pas de ligne `Nom=T,0` dans un
`[TABLES]`) n'ont pas de donnees SQL : les decaler est sans risque. Les tables rattachees
ont des colonnes en base : voir la vigilance donnees.

## Outillage et discipline de patch

- Lire d'abord `managing-diva-dictionaries` (`reference/dhsd-surcharge-pattern.md`,
  `reference/dhsd-5-zones.md`) : structure des blocs, bloc `[CHAMPR]` unique, `TableInsere`.
- Editer avec `writing-diva-files` : `patch_file.py --force-structured --op delete|replace
  --line-range A:B --expect-content-file attendu.txt [--content-file nouveau.txt]`. Le script
  refuse les `.dhsd` sans `--force-structured` ; `managing-diva-dictionaries` n'a pas (encore) de
  script de suppression de bloc ni de decalage de positions dans une table specifique.
- Appliquer les patches **de bas en haut** du fichier pour que les numeros de ligne d'origine
  restent valables.
- Le contenu attendu (`--expect-content-file`) doit etre **ecrit en clair depuis l'analyse**,
  jamais extrait du fichier aux memes numeros de ligne : sinon le garde-fou ne protege plus de
  rien (erreur vecue : une ligne de decalage dans la lecture du listing, un champ supprime et
  un autre en double, rattrapes seulement par le controle xwin7).
- Apres les patches : `verify_encoding.py` (ISO-8859-1 + CRLF), `diff` origine/variante
  (seules les lignes prevues doivent differer), `validate_dhsd.py --dhsd-standard` (plus de
  DICT16), puis le controle xwin7 de la variante sur **toutes** les versions de N a la finale
  **et** sur les versions precedentes (pour savoir si une seule variante suffit).

## Donnees : point de vigilance

Quand le standard reprend un objet specifique sous le meme nom de champ, la colonne SQL existe
deja dans la base client : elle porte le nom du champ (`Nom=`), en majuscules, jamais son
`NomOdbc`. La synchronisation A5PMMAJ devrait la conserver, mais c'est a verifier sur la base
migree (etape de lancement A5PMMAJ) : noter la liste des colonnes et tables concernees dans les
sorties de l'etape. Si le standard reprend l'objet sous un autre nom de champ, la colonne change
de nom : prevoir un script de reprise de donnees post-migration.

## Une ou plusieurs variantes ? (cas a / cas b)

- **Cas a** : toutes les surcharges passent telles quelles sur toutes les versions du
  cheminement. Un seul dossier `dicos_spes` suffit, renseigne dans "Dossier des dictionnaires de
  surcharge" d'A5PMMAJ.
- **Cas b** : au moins une rupture. La surcharge n'est pas la meme pour toutes les versions : il
  faut copier les surcharges **dans chaque dossier de version** (`place_overloads.py` avec
  `--variant`), et laisser vide le champ "Dossier des dictionnaires de surcharge".
- Une variante corrigee pour N est en general valable jusqu'a la version finale (verifier par la
  matrice) ; elle ne l'est pas pour les versions precedant N si elle contient des decalages
  (trous sur l'ancien standard). Lancer la matrice de la variante sur toutes les versions
  tranche la question.

## Exemple reel : gtfddu X5 -> X7

Rupture en X.7, 13 erreurs identiques de X7 a X13 :

- le standard X7 reprend le specifique BFA : `[CHAMP]` `ClasCodBfa`, `ClasUCodArtBfa`,
  `ClasUCodArtBfaEntiteFl`, `UBfaClasParam` (identiques, seul `Gel` differe), `[TABLE]
  BfaClasParam` (meme table, meme `Index_E`), `TvaArt`/`EffetDt` dans `UBFALien`,
  `ErrFlag`/`BFALG` dans `UGTbfa100t1`, `ClasCodBfa` dans `UArt` ;
- `GrRef` passe de 41 a 49 : les tables de travail `MiImpLstColisage` (`Taille` 250 -> 260) et
  `MiLigManquant` decalent de 8 tout ce qui suit `GrRef`.

Onze patches de bas en haut (suppressions de `[BASEU]`+`[INDEX]`+`[INDEXL]`, decalages, deux
`[TABLEU]`, un `[TABLE]`, deux groupes `[CHAMPR]`, trois champs de `UArt` decales de -40,
cinq `[CHAMP]`) : 1159 -> 1057 lignes. Variante OK de X7 a X13, KO sur X6 (deux trous attendus)
: cas b, surcharge d'origine pour X6, variante pour X7 a X13.
