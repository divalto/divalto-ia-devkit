# Regles Architecture Zoom (Z01-Z12), Module Check (M01-M05) et objet JSON (F04)

## Architecture Zoom

| Code | Severite | Description | Detection |
|------|----------|-------------|-----------|
| Z01 | *V2* | Procedures zoom obligatoires manquantes | Obligatoires selon la documentation Divalto (page « Module Diva du Zoom ») : `ZoomDebut`, `ZoomApresCle`, et `ZoomApresCleCreation` si la creation est autorisee -- toutes les autres sont facultatives |
| Z03 | warning | Prefixes de domaine mixtes dans un meme zoom | Regex: detecter GT_*, RT_*, GG_* dans un meme fichier |
| Z04-Z07 | *V2* | Mauvais prefixe domaine selon le module | Necessite metadata module |
| Z08 | warning | Fonction GT_/RT_/GG_ appelee sans aucun des modules qui l'exposent | Table du graphe (`scripts/modules_fonctions.json`), fichiers inclus lus -- voir ci-dessous |
| Z09 | *V2* | Alias manquants dans gtpmficsql.dhop | Analyse cross-file |
| Z10 | *V2* | Mode selection `-` non gere | Analyse semantique |
| Z12 | warning | `SetPrefixeModule` manquant dans fonction wrapper | Regex: Procedure/Function avec prefixe domaine, sans SetPrefixeModule |

> **Z02 retiree (2026-11-03)** : elle exigeait un `preturn` dans les 3 lignes qui suivent
> `Zoom.Ok = 'I'`, `'S'` ou `'C'`. La documentation Divalto (page « Zoom.Ok ») dit que la donnee
> « est testée par le zoom au retour des procédures de traitement », et la page « Preturn » que
> l'instruction est facultative : sans elle, la procedure rend la main a sa fin. Dans
> `ZoomCreation` et `ZoomDuplication`, `'C'` fait sauter la saisie de la cle : ce n'est pas un
> refus. 1 208 constats sur les `.dhsp` du standard X.13. Regle
> supprimee, sans regle inverse. Pour la structure d'une surcharge, voir
> [overwrite-pattern.md](../../coding-diva-advanced/reference/overwrite-pattern.md), « Pattern
> canonique de surcharge de procedure ».

> **Z11 retiree (2026-11-03)** : elle exigeait un `Initialize_*_PostFetch` dans les 5 lignes qui
> suivent un appel `Seek_*`. Dans la documentation Divalto (X.13), la recherche de `PostFetch` et
> de `Initialize_ART_PostFetch` ne rend aucune page. Au standard X.13, aucune des 4 030 lignes qui
> appellent un `Seek_*` n'est suivie d'un PostFetch sur l'enregistrement lu (les 6 qui en ont un
> dans les 5 lignes l'appellent dans la branche `Else`, sur un autre enregistrement) ; aucune des 1 364 fonctions `Seek_*` des Module Check n'en appelle ; 1 200 des
> 1 324 appels de PostFetch sont faits dans `Initialize_<X>_Duplication`. 4 024 constats sur les
> `.dhsp` du standard, dont 1 517 dans les Module Check, et un sur l'objet metier que genere le
> skill `generating-objet-metier`. Regle supprimee, sans regle inverse.

## Module Check (mchk)

| Code | Severite | Description | Detection |
|------|----------|-------------|-----------|
| M01 | warning | `Init_Module` sans `GT_Get_CheckObject_Data` | Regex: Procedure Init_Module sans appel GT_Get_CheckObject_Data |
| M02 | warning | Record de reference `<X>_INIT` non initialise | Fichier qui a un `Init_Module` et declare un `Record` `<X>_INIT` cite hors de sa declaration, sans appel `Initialize_<entite>_New(<X>_INIT)` -- la forme de 1 202 des 1 264 Module Check du standard X.13, et du gabarit de `generating-objet-metier`. Un module sans record `<X>_INIT` (modules communs `<domaine>tmchk000`), ou dont le record n'est cite nulle part ailleurs, n'est pas concerne ; `= INIT`, seule forme que la regle cherchait auparavant, reste acceptee. Au standard : 1 constat (`gttmchkprofil.dhsp`, dont une fonction rend `Profil_init` qu'`Init_Module` n'initialise pas), contre 1 263 avant |
| M03 | warning | `A5_Stack_OutputMode`/`A5_UnStack_OutputMode` non apparies | Regex: compter Stack vs UnStack |
| M04 | warning | `GT_PreUpdate_recordSql` sans `majuser=true` | Regex: appel sans parametre majuser |
| M05 | warning | Validation de champ optionnel sans test `<> ' '` | Regex: Check_*_Field_* sans test non-vide |

## Detection des prefixes domaine

Les fonctions framework sont prefixees par domaine :
- `GT_*` : gestion commerciale (DAV)
- `RT_*` : Retail
- `GG_*` : Production

Un fichier zoom ne doit utiliser qu'un seul prefixe domaine.

## Z08 -- quel module declarer

Pour chaque fonction `GT_`/`RT_`/`GG_` appelee, Z08 lit les modules qui l'exposent dans
`scripts/modules_fonctions.json`, un releve du graphe Divalto : **le graphe fait foi**. Un
prefixe a plusieurs modules, et le prefixe ne dit pas le module : `gtpmdial`, module `gt`,
expose six fonctions `GG_`. Le constat porte la ligne du premier appel, les modules
acceptables et la version du graphe.

- **Appel** : tout identifiant prefixe du code, hors commentaires et chaines -- une procedure
  sans argument s'appelle sans parenthese (`GT_Init_Liste_Ressource_Domaine`).
- **Declaration** : `Module "x.dhop"`, `Module 'x.dhop'` et `Module x.dhop` compilent tous, casse
  libre. Une declaration en commentaire ne compte pas.
- **Fichiers inclus** : un `Module` declare dans un fichier inclus vaut declaration dans le
  fichier qui l'inclut, et une fonction qui y est definie n'a pas de module a declarer. Le fichier
  inclus est cherche a cote du source, puis dans les repertoires `--search-dir` (les sources du
  standard livre, pour un `Include 'GTTCZ00.dhsp'`). Introuvable : la regle ne conclut pas, elle
  le dit dans `non_verifie`.
- **Fonction inconnue du graphe** (autre version de l'ERP) : jugee au mieux, au prefixe -- un
  module qui expose des fonctions du meme prefixe suffit. Si le fichier declare un module que le
  graphe ne connait pas, il peut l'exposer : `non_verifie`.
- **Autre version** que celle du releve : relever la table de la meme facon (la requete est
  ecrite dans le fichier).

## F04 -- JsonOpen sans JsonClose

| Code | Severite | Description | Detection |
|------|----------|-------------|-----------|
| F04 | warning | Une routine ouvre plus d'objets JSON qu'elle n'en ferme | `JsonOpen` contre `JsonClose`, routine par routine (`Function`/`Procedure` ... `EndF`/`EndP`), hors commentaires |

- **Routine par routine** : une fermeture dans une autre routine du fichier ne compense pas une
  fuite. Le constat porte la ligne du premier `JsonOpen` non apparie.
- **Ticket rendu a l'appelant** : `JsonOpen` rend un ticket ; une fonction qui le rend -- par
  `freturn` ou par un parametre passe par adresse (`&`) -- laisse la fermeture a l'appelant. Ce
  `JsonOpen`-la ne compte pas, **sauf dans une boucle** (`For`..`Next`, `Loop`..`Endloop`,
  `Repeat`..`Until`, `Do`..`Wend`) : seul le dernier ticket est rendu, les autres sont perdus.
- **Limite** : un ticket perdu chez l'appelant (valeur de retour ignoree) n'est pas signale : il
  faudrait suivre les appels d'une routine a l'autre.
