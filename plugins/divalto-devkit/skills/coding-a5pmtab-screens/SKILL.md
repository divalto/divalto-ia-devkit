---
name: coding-a5pmtab-screens
description: >
  Ecrans specifiques a tableaux A5PMTAB : callbacks DefProcInterro_* / DefProcSaisie_*,
  invocation par Creer_Parametre + AP_Interroger_Tableaux / AP_Saisir_Tableaux, options HMP,
  ecrans multi-tableaux et tableaux imbriques.
  A consulter des qu'un developpement met en jeu un tableau A5PMTAB -- et IMPERATIVEMENT
  avant d'ecrire ou de modifier la signature d'une callback : A5PMTAB l'appelle a
  l'execution, et rien a la compilation ne confronte sa declaration a cet appel.
---

# coding-a5pmtab-screens

Les ecrans a tableaux **A5PMTAB** sont massivement utilises dans le standard -- **7 663
callbacks declarees dans 661 programmes**.

## Contenu

| # | Sujet | Reference |
|---|---|---|
| 1 | Les callbacks, la **regle du suffixe**, le catalogue complet | [callbacks-catalogue.md](reference/callbacks-catalogue.md) |
| 2 | Declarer les modules, `Creer_Parametre`, `AP_*_Tableaux`, les options HMP | [invocation.md](reference/invocation.md) |
| 3 | **Les pieges qui compilent** et cassent au runtime | [pieges-execution.md](reference/pieges-execution.md) |
| -- | Le releve date des verifications, ses sources et ses limites | [keywords-verifies.json](reference/keywords-verifies.json) |

---

## Ce qu'il faut savoir avant d'ecrire une ligne

### A5PMTAB est un moteur : il appelle votre code

Apres `AP_Interroger_Tableaux(...)` (ou `AP_Saisir_Tableaux(...)`), **vous n'ecrivez plus le
flux** -- le standard commente cette ligne « *Passage de relai au tableau* ». A5PMTAB prend
le controle et appelle vos callbacks aux moments prevus.

**Elles sont optionnelles** : un ecran du standard confie un tableau en saisie sans en
declarer **aucune**, et le moteur tourne sur ses defauts. Et **le retour de `AP_*_Tableaux`
dit quelle callback a mis fin au tableau** -- 1 abandon, 2 validation, 3 apres, 4 arret
specifique.

### Le retour d'une callback

Le prototype d'une callback a retour `Int` rend `0`, et le commentaire de l'extrait de code
s'arrete sur une virgule (`; 0 => A5PMTAB testera le parametre sortie,`). Le sens general
d'un retour `0` ou `1` n'est ecrit ni dans l'un ni dans l'autre : ne pas le deduire du
squelette. Pour sortir du tableau, les deux voies lues dans les fichiers livres sont dans
[pieges-execution.md](reference/pieges-execution.md), section 4.

### `Fperso` decide de la forme des callbacks appelees

| Ouverture du tableau | Forme appelee | 1er parametre |
|---|---|---|
| `Creer_Parametre(..., Fperso = <vrai>, Nom = '<X>')` | `DefProcInterro_<X>_Apres` | **aucun `Id`** |
| `Creer_Parametre(...)` sans `Fperso` | `DefProcInterro_Apres` | **`&Id`** |

**Le suffixe ne s'invente pas : c'est la valeur passee dans `Nom=`.** Ce n'est pas le nombre
de tableaux qui commande -- c'est `Fperso`, tableau par tableau. Une forme declaree qui n'est
pas celle appelee ne recoit pas le nombre de parametres qu'A5PMTAB lui passe.

Un ecran du standard porte **les deux formes cote a cote** : tableau principal sans `Perso`,
tableau imbrique avec `Fperso` et `Nom='Detail'`.

### Le fichier de prototypes se trompe sur `Id`

`objet/proto_a5pmtab.dhsp` ecrit `DefProcInterro_Apres(Id)`, **sans esperluette**, sur ses
**90** callbacks non suffixees. **`Id` est passe par adresse** : la forme correcte est
`(&Id)`, celle des extraits de code et des ecrans du standard.

Utiliser le prototype pour la **liste** des callbacks et leur **nombre** de parametres --
**pas** pour leur mode de passage.

Les fonctions qu'A5PMTAB **exporte** (`Creer_Parametre`, `AP_Interroger_Tableaux`, les `AP_*`)
se lisent, elles, dans l'objet compile `a5pmtab.dhop` (module livre sans source) : skill
`searching-erp-sources`, `extract_dhop_protos.py`. Les callbacks n'y figurent pas -- c'est
l'appelant qui les ecrit --, l'objet ne tranche donc pas le mode de passage de `Id`.

### Les faux amis de declaration : `1A` n'est pas un pointeur

`1A` est le **niveau 1 avec forçage d'alignement** sur adresse paire, pas un type adresse.
Sur un parametre de callback, **reproduire exactement le niveau du prototype**, sans ajouter
`A` « comme la ligne du dessus ».

---

## Les cinq pieges

| Piege | La regle |
|---|---|
| Suffixe / nombre de parametres | la forme que commande `Fperso` ; le suffixe est la valeur de `Nom=` |
| `Id` sans `&` | `&Id`, comme les extraits et les ecrans du standard |
| `1A` sur un parametre | le niveau du prototype |
| retour d'une callback | son sens n'est pas ecrit dans les fichiers livres : ne pas le deduire du prototype |
| reprise de la saisie par `XmeNext` apres le tableau | le standard ne le fait jamais (0 des 56 routines) |

**Reflexe de diagnostic** : un tableau qui se comporte mal -> verifier d'abord la
**declaration des callbacks** contre le prototype, les extraits et le standard. Les options
d'affichage changent l'interface ; elles ne reparent pas une signature.

Detail des cinq : [pieges-execution.md](reference/pieges-execution.md).

---

## Ce que ce skill ne pretend pas

### Trois points encore ouverts

Ecrits comme tels dans le releve plutot que tranches en silence :

1. **Le sens du retour d'une callback.** Ni le prototype ni les extraits ne l'ecrivent.
2. **Ce que produit `1A` sur un parametre de callback.** Ce qui est etabli : `A` est un
   modificateur d'alignement, et le niveau 1 est deja aligne automatiquement.
3. **Comment A5PMTAB resout ses callbacks.** Rien ne les enregistre -- contraste avec les
   fonctions `Collate` des RecordSql, qui recoivent les noms de procedures en chaine.

### Ce que ce skill ne couvre pas ENCORE

Demandes des RETEX volontairement differees, listees dans le releve sous `differe_declare`
pour qu'on ne croie pas ce skill complet :

- le **squelette complet** d'un ecran mono-tableau, `Main` compris ;
- le **critere `Interro` vs `Saisie`** -- privilege Consultation d'un cote, Modification /
  Suppression de l'autre, une meme table pouvant avoir les deux selon le contexte d'appel ;
- le motif **« selection + tableau simultanes »** par empilement de pages, et le partage avec
  `grille_wpf` / `panel_wpf` pour les tableaux cote a cote ;
- le **mecanisme de retour vers la selection** ;
- la **regle de lint** demandee pour le piege `1A` : sa faisabilite n'a pas ete mesuree. Le
  repli que propose la demande elle-meme -- documenter -- est celui que ce skill applique.

---

## Sources

- **`objet/proto_a5pmtab.dhsp`** -- le fichier de prototypes livre : **188 declarations**
  pour **180 noms distincts**, 90 suffixees / 90 non suffixees. Autoritaire pour la liste et le nombre de parametres.
- **`ExtraitErp/divalto_a5pmtab_*.dhsp`** -- 34 extraits de code, 45 routines,
  aucune protegee. Autoritaires pour les **corps** et le **mode de passage**.
- **Un ecran du standard livre**, lu en entier, pour l'invocation et les options.
- Mesures sur le corpus du standard X.13, consignees dans
  [keywords-verifies.json](reference/keywords-verifies.json).
