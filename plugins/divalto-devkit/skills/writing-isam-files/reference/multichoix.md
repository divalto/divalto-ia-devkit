# Ecrire dans un fichier de multi-choix (`XXfdmc.dhfi`)

## Contenu

- Ce qu'ecrit l'outil natif -- mesure
- Le texte et la valeur d'un choix
- La date : posee a l'ecriture, et tout le multi-choix redate
- Ajouter ou retirer un choix, pas en modifier un
- Retirer un choix : par son rang, et les suivants sont renumerotes
- Exemples

Structure : `scripts/structures/structure_gtfdmc_ch60.json` (copie identique a celle de
`reading-isam-files`).

---

## Ce qu'ecrit l'outil natif -- mesure

Un multi-choix cree dans l'outil natif (« Dictionnaire des Multi-Choix »), puis modifie, a
ete relu octet par octet :

- **chaque enregistrement porte une date** dans `datemc` : l'heure de son ecriture, en
  FILETIME Windows (centaines de nanosecondes depuis 1601, UTC), **octets de poids fort
  d'abord** -- a la seconde pres l'heure de modification du fichier ;
- **modifier UN choix redate TOUS les choix du multi-choix** (la definition `Ce=1` comprise) :
  l'outil reenregistre le multi-choix entier ; les autres multi-choix du fichier ne bougent pas ;
- **retirer un choix redate ceux qui restent**, et le choix qui suivait le choix retire garde
  `Ce=2` ;
- **retirer le premier choix fait du deuxieme le premier** : il passe en `Ce=1`, a
  l'emplacement du premier.

`write_isam.py` fait de meme (ci-dessous). Retirer le deuxieme choix, puis le premier, donne
avec le devkit les memes enregistrements qu'avec l'outil natif, dates exceptees ; pour le
premier, les memes octets, hors date.

## Le texte et la valeur d'un choix

Un choix de Type `1` (« Normal ») porte deux champs distincts, comme dans la fenetre de
l'outil natif :

| Champ | Octets | Role |
|-------|--------|------|
| `choix` | 18 a 121 (104) | **Texte** affiche du choix |
| `valeur` | 131 a 210 (80) | **Valeur** du choix, **facultative** |

- Une `valeur` vide vaut **le rang du choix** dans le multi-choix, a partir de 1 : c'est ce que
  recoit une donnee **numerique** ; une donnee alphanumerique recoit le texte du choix
  (documentation Divalto, « Les multi-choix »). Au standard
  X.13, sur 793 multi-choix de Type 1 : 393 n'ont que des valeurs vides, 269 des valeurs
  egales a leur rang, 129 au moins une autre valeur (`ACPTECLATCATPIE` : `9` pour
  « Implicite »).
- **L'ordre fait donc la valeur** quand elle est vide : un choix ajoute prend le rang suivant ;
  en inserer un au milieu changerait la valeur de tous ceux qui le suivent.
- La zone 18 a 121 sert aussi aux choix de Type `3` (`choix_enreg`, `choix_donnee`,
  `choix_prefixe`, `choix_ideb`, `choix_ifin`). `read_isam.py` rend les deux vues : un
  choix relu se reinjecte tel quel, la vue large fait foi. Deux vues qui ne disent **pas la
  meme chose** sont refusees, rien n'est ecrit.

## La date : posee a l'ecriture, et tout le multi-choix redate

La structure le declare : `datemc` porte `"Horodatage": true`, et la structure
`"Redater": "Index_A"` (la cle `Nc`, donc tout le multi-choix).

- Un choix ecrit **sans** `datemc` recoit l'heure de l'ecriture.
- Apres les ecritures du lot, **chaque multi-choix touche est redate en entier**, une fois ;
  la sortie JSON le rapporte dans `redates[]` (`groupe`, `enregistrements`). Seuls les octets
  de la date changent.
- Une `datemc` **fournie** est ecrite telle quelle, et cette entree ne redate pas le
  multi-choix : l'appelant a pris la main sur la date (pour recopier un choix a l'identique,
  par exemple). Mais si une **autre entree du lot** ecrit dans le meme multi-choix sans date,
  le redatage couvre tout le multi-choix, ce choix compris -- comme l'outil natif.
- `--dry-run` n'ecrit et ne redate rien ; il n'ouvre pas le fichier : un rang absent n'est vu
  qu'a l'execution.

## Ajouter ou retirer un choix, pas en modifier un

Tous les choix d'un multi-choix partagent la meme cle (`Nc`) : aucun index ne designe UN
choix. `--op update` et `--op delete` **refusent** une cle que portent plusieurs
enregistrements (« Cle partagee », rien n'est ecrit) -- l'outil visait auparavant, sans un
mot, le dernier choix du multi-choix.

- **Ajouter** un choix : `--op insert` ; il se range **en dernier** (mesure).
- **Retirer** un choix : `--op delete` avec son **rang** (section suivante).
- **Modifier** un choix existant : dans l'outil natif.

## Retirer un choix : par son rang, et les suivants sont renumerotes

L'entree porte la cle `Rang` (2 pour le deuxieme choix) a cote de `Donnees`, qui donne le
`Nc`. La structure le permet en declarant `"Rang": {"Valeur": "valeur", "Libelle": "choix",
"Definition": ["Ce", "modbitmap"]}`.

- **Les choix qui suivent sont renumerotes.** Une `valeur` vide valant le rang, chacun de ces
  choix perd 1 : une donnee numerique qui les stocke change de valeur, et le code DIVA qui
  teste ces valeurs est **a adapter**. La sortie le dit dans `avertissements[]`, choix par
  choix (`'Trois' : 3 -> 2`). Un choix a `valeur` explicite ne bouge pas.
- **Le premier choix** porte la definition du multi-choix (`Ce=1`). Le retirer (rang 1) fait
  du deuxieme le premier : le premier enregistrement prend le contenu du deuxieme mais garde
  ses champs `Definition` -- `Ce`, et `modbitmap`, qu'au standard seul le premier enregistrement
  remplit -- puis le deuxieme est retire. Ce que l'outil natif fait d'un `modbitmap` rempli
  n'est pas verifie (le multi-choix observe ne le remplissait pas). Un multi-choix a un seul
  choix ne se vide pas ainsi : `--op delete` sans `Rang` le supprime (sa cle n'est pas
  partagee).
- **Donner aussi le texte** (`choix`) est conseille : la suppression verifie que le choix de ce
  rang porte bien ce texte, sinon refus. Les rangs se decalent a chaque suppression ; dans un
  lot, retirer du **plus grand rang au plus petit**.
- Un rang au-dela du multi-choix, ou un choix modifie entre la relecture et la suppression :
  refus, rien n'est retire.
- Le multi-choix est ensuite redate, comme a l'ajout (`redates[]`).

## Exemples

Ajouter un choix :

```json
{
    "Fichier": "<repertoire du client>\\zzfdmc.dhfi",
    "Structure": "structure_gtfdmc_ch60.json",
    "Donnees": {"Ce": "2", "Nc": "MONCHOIX", "Type": "1", "choix": "Quatrieme option"}
}
```

`Ce` vaut `1` pour le premier choix d'un multi-choix, `2` pour les suivants.

Retirer le deuxieme choix (`--op delete`) :

```json
{
    "Fichier": "<repertoire du client>\\zzfdmc.dhfi",
    "Structure": "structure_gtfdmc_ch60.json",
    "Key": "Index_A",
    "Rang": 2,
    "Donnees": {"Nc": "MONCHOIX", "choix": "Deuxieme option"}
}
```
