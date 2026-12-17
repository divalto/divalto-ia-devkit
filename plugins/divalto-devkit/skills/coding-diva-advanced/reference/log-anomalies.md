# Journal des anomalies -- `*_Log_Ano`

Ecrire dans le **livre de bord** (table SQL `M8`, entite `LIVREDEBORD`) depuis du code DIVA.

## La regle : le premier parametre est un NUMERO DE MESSAGE

```diva
G3_Log_Ano(<NumErr>, '<texte>' [, applic = '<APPLIC>'])
```

`<NumErr>` est une **cle dans le fichier des messages du domaine** (`XXferr`), pas une donnee
metier.

> **Ce n'est JAMAIS `MZ.Dos`, ni aucune variable de contexte metier.**
>
> ```diva
> ; FAUX -- compile, et pollue le livre de bord
> G3_Log_Ano(MZ.Dos, 'Traitement termine', applic = 'MON_APPLIC')
>
> ; JUSTE -- 9999 = message libre
> G3_Log_Ano(9999, 'Traitement termine', applic = 'MON_APPLIC')
> ```
>
> L'erreur **compile sans un message** : le numero de dossier part comme code d'erreur, et le
> livre de bord se remplit de codes qui n'en sont pas. Le defaut ne se voit qu'en relisant le
> journal, longtemps apres.

## Une fonction par domaine

Le prefixe suit le domaine, comme les enregistrements de contexte :

| Fonction | Domaine | Fichier de messages |
|---|---|---|
| `G3_Log_Ano` | gestion commerciale | `gtferr` |
| `A5_Log_Ano` | socle | `a5ferr` |
| `C3_Log_Ano` | comptabilite | `ccferr` |
| `R3_Log_Ano` | reglements | `rcferr` |

Le code du standard ecrit aussi `Log_Ano`, sans prefixe : c'est un alias que l'include du domaine
definit (`define Log_Ano = G3_Log_Ano`, `gttc000.dhsp` ; `define Log_Ano = A5_Log_Ano`,
`a5tc000.dhsp`). Au standard X.13, 40 sources portent un tel `define`, et les 44 sources qui
appellent `Log_Ano` sans prefixe en incluent toutes un.

## `9999` : pourquoi c'est la valeur du texte libre

Ce n'est pas une convention arbitraire -- **c'est une entree concue pour ca**. Le libelle
stocke pour le code `9999` est **`$1`** : un pur passe-plat. Le message affiche **est** le
parametre passe a l'appel, sans rien autour.

Un code catalogue ordinaire, lui, porte un vrai libelle avec ses substitutions -- par exemple
`9000` vaut `Fichier $2 absent`. Passer `9000` avec un texte n'ecrit donc **pas** ce texte.

### Deux pieges mesures

**1. Le socle prefixe.** Le `9999` de `a5ferr` ne vaut pas `$1` mais **`Erreur $1`**.

```diva
A5_Log_Ano(9999, 'Traitement termine')   ; ecrit "Erreur Traitement termine"
```

Sur les 11 fichiers de messages qui portent `9999`, **10 valent exactement `$1`** ; `a5ferr`
est le seul a prefixer. Si le libelle compte, verifier avant d'ecrire.

**2. `9999` n'existe pas partout.** Sur les **13** fichiers de messages d'un pack standard
recent, **2 ne portent pas `9999`**. La convention n'est donc pas universelle d'un domaine a
l'autre. Les quatre domaines du tableau ci-dessus, eux, la portent tous.

### Verifier un code avant de l'ecrire

C'est le role du skill **`managing-diva-error-messages`** -- il lit le `XXferr` et rend le
libelle :

```bash
py managing-diva-error-messages/scripts/manage_error_messages.py \
   --file <objets>/gtferr.dhfi \
   --check 9999
```

La reponse donne `found` **et** `message` -- c'est le libelle qui dit ce que l'appel produira
reellement.

## Ce qu'une trace ecrit dans le livre de bord

Une trace `G3_Log_Ano(9999, '<texte>')`, sans parametre nomme, arrive dans la table `M8` avec
ces valeurs (essai dans un projet X.13) :

| Colonne | Valeur ecrite |
|---|---|
| `NIVALERTE` | `2` |
| `APPLIC` | `DAV` |
| `ERRNUM` | `9999` |
| `LOGTXT` | le texte passe (colonne `char(200)`) |
| `PRG` | le programme lance |
| `USERX` | l'utilisateur |
| `DOS` | le dossier |

Aucun appel du standard X.13 ne passe de niveau : sur ses 368 appels -- 154 de `<XX>_Log_Ano`,
214 de l'alias `Log_Ano` --, les parametres nommes sont `applic` (28 appels), `txt` (10) et
`fichier` (9), et aucun n'est `nivalerte`. La trace de l'essai, elle, est arrivee au niveau 2 (avertissement) : un filtre de lecture qui
ecarte ce niveau la cache. On relit le livre de bord sans filtre de niveau -- skill
`querying-client-sql`, page `reference/livre-de-bord.md`.

## Tracer une ecriture : ou poser la sonde

Une trace decrit l'instance **la ou elle est posee**, pas la ou l'enregistrement est ecrit.
Entre les deux, deux choses changent ce que l'instance porte :

- **Un appel qui recoit la meme instance peut la recharger.** Forme lue au standard X.13,
  `gttzcea101_sql.dhsp`, procedure `Liste_Articles_Enregistrer` : elle prepare un champ de
  l'instance (`ArtCont.Dos = MZ.Dos`), puis, pour une ligne deja en base, passe cette meme
  instance a la recherche `Seek_ArtCont_Id (ArtCont,GtCea101T1.ID)`, reaffecte les autres champs
  -- pas `Dos` -- et l'ecrit (`Update_ArtCont (ArtCont,True)`). `Seek_ArtCont_Id` n'est defini
  dans aucune source du pack (sa seule occurrence est cet appel) ; la recherche livree sur la meme
  table, `Seek_ArtCont(&ArtCont, ContratCod, Ref)` (`gttmchkcontratart.dhsp`), finit par
  `GT_Select_recordSql(ArtCont)` : elle selectionne dans l'instance qu'elle recoit. Une trace posee
  juste apres la preparation decrit une instance que la recherche a pu recharger depuis.
- **Le `PreInsert` reecrit lui-meme des champs.** Au standard X.13, 1 241 des 1 251
  `Initialize_<T>_PreInsert` appellent une routine `Initialize_..._CE` dont le corps affecte un
  champ de l'enregistrement (`Ce1`, par exemple) : la leur, sauf `Initialize_modelart_PreInsert`,
  qui appelle `Initialize_art_CE`. Une trace posee avant le `PreInsert` ne voit pas ces champs.

Pour savoir ce qu'une ecriture ecrit :

1. poser la sonde **juste avant l'instruction d'ecriture** (`Insert_<T>(inst)`,
   `Update_<T>(inst)`, `inst.Insert`), **apres le `PreInsert`** quand le code l'appelle
   lui-meme ;
2. la doubler d'une sonde **apres** l'ecriture, qui journalise son **code retour** ;
3. ne rien conclure d'une sonde posee dans le bloc de preparation : elle ne prouve rien sur ce
   qui est ecrit.

La consigne vise le code qui lance lui-meme l'instruction d'ecriture, pas l'ecriture que fait
un zoom.

## Ecrire une trace exploitable

- **Un prefixe propre au developpement** en tete du texte (`ZZTEST`, un numero de ticket...) :
  c'est par lui qu'on retrouve ses traces au relu, parmi celles du standard. Le filtre par
  prefixe est sensible a la casse (collation binaire des bases X.13 mesurees) : garder la meme
  graphie partout.
- **Une trace par sortie**, echecs compris : chaque `FReturn` ou `PReturn` de la routine tracee
  a la sienne, avec le **code retour** dans le texte. Une sortie sans trace ne se distingue pas
  d'un passage qui n'a pas eu lieu.
- **Relire** : skill `querying-client-sql`, page `reference/livre-de-bord.md` (la table, ses
  colonnes, l'ordre du standard, le filtre par prefixe et par date, la lecture sans perte des
  accents).

## Niveaux de preuve

| Affirmation | Etabli comment |
|---|---|
| `9999` porte le libelle `$1`, `9000` porte `Fichier $2 absent` | **mesure** sur les fichiers de messages d'un pack standard, 2026-08-30 |
| `9999` present dans 11 des 13 fichiers, `a5ferr` prefixe | **mesure**, meme date |
| Le 1er parametre est le numero du message : un litteral numerique dans 349 des 358 appels du standard qui passent un parametre positionnel, une variable qui porte ce numero dans les 9 autres | **mesure** sur les sources d'un pack standard X.13, 2026-11-03 |
| Parametres nommes : `applic` (28 appels), `txt` (10), `fichier` (9) sur 368 appels (154 `<XX>_Log_Ano`, 214 `Log_Ano`), aucun `nivalerte` | **mesure**, meme pack, meme date |
| `Log_Ano` sans prefixe est l'alias du domaine : 40 `define Log_Ano = <XX>_Log_Ano` dans 40 sources, et les 44 sources qui l'appellent en incluent toutes un | **mesure**, meme pack, meme date |
| Une trace `G3_Log_Ano(9999, '<texte>')` sans parametre nomme s'ecrit avec `NIVALERTE` 2, `APPLIC` `DAV`, `ERRNUM` 9999 | **essai** dans un projet X.13, 2026-11-03 |
| Le rechargement de l'instance (`Liste_Articles_Enregistrer`), 1 241 `PreInsert` sur 1 251 qui reecrivent un champ | **mesure** statique sur les sources du meme pack, meme date |

## Voir aussi

- `managing-diva-error-messages` -- lire, verifier et gerer les codes des `XXferr`
- `querying-client-sql` -- relire le livre de bord (`reference/livre-de-bord.md`)
- `assisting-functional-question` -- ou atterrit le journal (table `M8`, `LIVREDEBORD`)
- [keywords-verifies.json](keywords-verifies.json) -- le releve date et ses reserves
