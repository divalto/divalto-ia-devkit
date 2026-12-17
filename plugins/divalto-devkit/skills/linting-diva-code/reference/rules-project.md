# Regles Projet (P01-P16), Dictionnaire (D04-D11), Masque (E01-E15, E22-E23)

## Projet (.dhpt, .dhps)

| Code | Severite | Type | Description |
|------|----------|------|-------------|
| P01 | error | .dhpt/.dhps | Encodage UTF-8 au lieu de ISO-8859-1 |
| P02 | error | .dhpt/.dhps | Fins de ligne LF au lieu de CRLF |
| P03 | *V2* | — | Utilisation Edit/Write sur fichier Divalto |
| P04 | error | **.dhps** | En-tete invalide : attendu `xwin-sprojet`, ou `xwin-s-sprojet` pour un sous-projet de **surcharge** -- legitime, cf. `managing-diva-projects` P08/P17 (#293/#307) |
| P05 | error | **.dhpt** | En-tete invalide : attendu `xwin-projet`, ou `xwin-s-projet` pour un projet de **surcharge**. **Un code par extension** : P04 controle le `.dhps`, P05 le `.dhpt`. Auparavant P04 etait dispatche sur les deux ET P05 testait une sous-chaine, si bien qu'un `.dhpt` mal en-tete remontait **les deux codes** pour un seul defaut, tandis que `xwin-s-sprojet` echappait a P05 (la sous-chaine `xwin-sprojet` n'y figure pas) |
| P06 | error | .dhps | Syntaxe `fic="x"," "` dans `[includes]` (doit etre sans `," "`) |
| P07 | error | .dhps | Syntaxe `fic="x"` dans `[fichiers]` (manque `," "`) |
| P08 | *V2* | — | Sous-projet non reference dans .dhpt parent |
| P09 | `info` **hors defaut** | .dhps | `zdiva.dhsp` manquant dans `[includes]` -- **convention**, `--rules P09`. Le standard livre ne le fait **jamais** (0/2304 `.dhps`), un specifique partenaire mesure le fait a 80-98 % : active par defaut, la regle remonte 100 % des sous-projets du standard -- or les linter comme **modele de reference** est un usage courant. |
| P10 | *V2* | — | Groupes communs dict/rsql manquants |
| P11 | *V2* | — | Prefixes domaine mixtes dans les fichiers |
| P12 | warning | .dhps | Section `[autres]` manquante |
| P13 | warning | .dhpt | Sections obligatoires manquantes |
| P14 | warning | .dhpt | `developpement` sans accent dans profil |
| P15 | warning | .dhpt | `developpement_x13.txt` sans accent |
| P16 | *V2* | — | Verification encodage non faite |

## Dictionnaire (.dhsd)

| Code | Severite | Description |
|------|----------|-------------|
| D04 | warning | Champ utilise dans [CHAMPS] sans declaration [CHAMP] |
| D05 | error | Encodage UTF-8 au lieu de ISO-8859-1 |
| D06 | error | Fins de ligne LF au lieu de CRLF |
| D07 | error | Tag `[/CHAMPS]` fermant manquant |
| D08 | error | Tag `[/TABLES]` fermant manquant |
| D09 | error | Tag `[/INDEX]` fermant manquant |
| D10 | warning | Valeur CE incorrecte dans CLE d'index |
| D11 | warning | Base non prefixee selon le dictionnaire |

> **D01 et D02 retirees (2026-11-03)** : elles cherchaient un chevauchement (D01) ou un trou (D02)
> entre deux lignes `<nom>=<position>,<taille>` d'une section `[CHAMPS]`. Un dictionnaire Divalto
> place ses champs par des lignes `Nom=<champ>,<position>,...`, dont la taille vient de la Nature
> declaree dans `[CHAMP]` (pour un `Filler`, de la 6e valeur de la ligne) : aucune n'a cette forme.
> Mesure sur les 27 dictionnaires du standard X.13 (6 394 sections `[CHAMPS]`, 75 225 lignes
> `Nom=`) : les seules lignes lues etaient 10 `TailleUnion=` d'un bloc `[UNION]`, une par section --
> 0 constat. Une regle qui ne peut pas se declencher ne mesure rien : supprimee. Pour les positions
> d'une table (chevauchement, trou), utiliser `validate_dhsd.py` du skill `managing-diva-dictionaries`
> (DICT01, DICT02), qui calcule les tailles a partir des Natures.

## Masque (.dhsf)

| Code | Severite | Description |
|------|----------|-------------|
| E01 | warning | Element graphique sans bloc `[presentation]` |
| E02-E07 | *V2* | Coherence champs/colonnes (analyse semantique) |
| E08 | warning | Section `[diva_base]` absente du fichier. Seule sa **presence** est verifiee, pas sa place : le standard la pose toujours en fin de fichier, `[diva_base]` puis `[/diva]` (2 438 masques sur 2 438) |
| E09 | warning | IDs dupliques dans le masque -- les `id=` de sa description ; le code des blocs `[diva...]` n'est pas lu (`ZzRs.Id = 5` y est une affectation) |
| E10 | error | Encodage UTF-8 au lieu de ISO-8859-1 |
| E11 | *V2* | Generation .dhsf from scratch |
| E12 | warning | Code DIVA excessif dans [diva] (> 200 lignes) |
| E13 | info | Enregistrement declare mais non reference (alias cherche hors de la section `[enregistrements]`) |
| E14 | info | Melange WPF/classique detecte |
| E15 | info | Page vide hors convention zoom |
| E22 | error | Routine d'un module declare seulement dans `[diva_base]`, appelee dans `[diva]` (`.dhsf`, `.dhsi`) |
| E23 | warning | Bouton de `[toolbar]` ou choix de `[menu]` a traitement (`wetype_trait=arret` ou `procedure`, `warret` ou `wtrait_chaine`) sans `wid_ressource` |

E16-E21 : voir [rules-dhsf-normes.md](rules-dhsf-normes.md).

### E13 -- elle ne s'etait jamais declenchee

E13 cherchait l'alias d'un enregistrement dans **tout** le fichier, sa propre ligne de
`[enregistrements]` comprise : elle le trouvait toujours, et n'a jamais rien signale (0 sur les
2 438 masques du standard). L'alias se cherche maintenant en mot entier, hors de la section
`[enregistrements]` -- dans les `donnee=` comme dans le code. Mesure au standard : 33 alias
jamais cites, dans 33 masques, sur 10 201.

### E22 -- un Module de `[diva_base]` utilise dans `[diva]`

Dans un masque de surcharge, les `Module` declares dans `[diva_base]` ne s'heritent pas : une
routine d'un de ces modules appelee dans `[diva]` est une erreur de compilation (« Mot
inconnu ») -- il faut redeclarer le `Module` dans `[diva]`. La regle lit les routines publiques
du module dans son source (`<module>.dhsp`, cherche comme un inclus). Ne sont pas pris pour des
routines : un nom precede d'un point (`Rec.Nom`, un champ), une variable (`[Public] 1 Nom`) ou une
instance de `Record` declaree dans `[diva]`, un nom suivi de `=` (une affectation, ou un parametre nomme). Source du module introuvable,
inclus de `[diva]` introuvable, ou `Module` de `[diva]` sans source (il peut fournir la
routine) : `non_verifie`. Non lus : l'appel prefixe par son module (`Module.Routine`), et les
routines que le source du module tient d'un inclus. Une etiquette homonyme d'une routine du
module (`Gosub Nom`) est prise pour un appel. Le
generateur de surcharge ne recopie pas les `Module` (decision : declarer ce dont le `[diva]` se
sert). Mesure au standard (2 438 `.dhsf`, 811 `.dhsi`) : 0 constat.

### E23 -- un bouton de toolbar ou de menu sans identifiant

Un bouton de `[toolbar]` ou un choix de `[menu]` qui porte un traitement doit avoir un
`wid_ressource` non vide. Le traitement se lit sur `wetype_trait` (`arret` ou `procedure` -- page
« Boutons » : « generation de caracteres, point d'arret ou point de traitement »), sur `warret` ou
sur `wtrait_chaine` ; la seule presence de `wtrait_diva` ne compte pas (188 boutons de toolbar du
standard la portent sans etre a procedure : c'est `wetype_trait` qui declare le type). La
documentation impose que le bouton soit identifie : page « Boutons », « Identifiant -- Mnemonique
permettant d'identifier le bouton (ou le choix) de maniere unique dans la barre d'outils (ou le
menu) » ; page « XmeToolbarAddButton » : « En final, le bouton doit etre obligatoirement
identifie : si ce parametre est absent, il faut que le parametre <Bouton> soit present et que la
zone Identifiant du cadre Ressources soit renseignee dans la feuille de styles ». L'identifiant
peut donc venir de la feuille de styles, que le linter ne lit pas : un bouton sans `wid_ressource`
dont le bouton de style porte un Identifiant est signale quand meme.

Ce qui est vise : un `[param_bouton]` dont un ancetre est `[toolbar]` ou `[menu]`, a traitement,
sans `wid_ressource` ou avec `wid_ressource=""`. Ce qui ne l'est pas : un bouton pose dans une
page (`[bouton_graphique]`) -- au standard, 870 des 892 qui portent un `warret` n'ont pas
d'identifiant ; un separateur ou un bouton sans traitement.

**Warning**, pas error : un bouton sans `wid_ressource` ni `wnom` compile, et le masque s'ouvre
sans erreur (essai). Le constat se traite en renseignant `wid_ressource` (#832).

Lecture par indentation (les sections d'un masque s'emboitent par l'indentation : un parseur qui
attend une indentation fixe lit vide un `[param_bouton]` dont les attributs ne sont indentes que
d'un espace, comme dans le gabarit de zoom), blocs `[diva]` et `[diva_base]` sautes ; `.dhsf`
seulement -- un masque d'impression n'a pas de toolbar (aucun bouton dans les 811 `.dhsi` du
standard). Mesure au standard X.13 : 0 constat sur 42 780 boutons de toolbar et 24 146 choix de
menu a traitement, dans les 2 438 `.dhsf`.
