# Composant `rich_edit` -- champ de saisie texte multiligne

> Grammaire relevee dans l'editeur xwin 7.0 : une propriete modifiee a la fois, fichier
> compare avant / apres. Ce qui vient de l'editeur n'est **pas reverifie ici** : le
> workspace n'a pas l'editeur. Les frequences sont mesurees sur le corpus (cf. la section
> « Ce que la mesure dit »).

## Contenu

- Quand utiliser
- Grammaire
- Ordre des sous-blocs
- `[presentation]` et ancrages
- `[description]`
- `[param_rich_edit]` -- les 4 cles
- Les `wstyle` reellement employes
- `[touches]`, `[traitements]`, `[aide_page]`, `[info_bulle]`
- Comportements de l'editeur
- Ce que la mesure dit, et ce qu'elle ne dit pas
- Anti-patterns
- Template de generation

---

## Quand utiliser

`rich_edit` est le composant de **saisie de texte multiligne** d'un masque, en texte enrichi
(RTF) ou brut : note, commentaire libre, description longue. Usage dominant du standard :
liaison au record de travail `mw` (**287** blocs sur 355), typique des ecrans de notes
appeles par Maj+F6.

> **Pour un texte sur plusieurs lignes, le standard emploie `[rich_edit]`, pas `[champ]`** :
> 166 des 2 438 masques `.dhsf` du standard X.13 portent un `[rich_edit]`, et aucun `[champ]`
> n'y porte `multi_lignes=` -- cet attribut n'apparait que dans `[param_onglet]`. La
> documentation Divalto conseille, pour un « simple commentaire », un texte riche au format
> « Texte » (Ywpf, « Stockage des textes riches et programmation »).

C'etait le **7e type de composant** documente par ce skill, apres `obj_texte`, `champ`,
`groupbox`, `cadre`, `bitmap_constante` et `bitmap_variable` ; `groupe_radio`,
`case_a_cocher`, `multi_choix` et `bouton_graphique` l'ont rejoint depuis.

Deux modes de stockage, choisis par `mode_ecriture` :

1. **La donnee contient un nom de fichier** (defaut, rien n'est ecrit) : le champ lie stocke
   le chemin d'un fichier RTF, que le composant charge et ecrit.
2. **La donnee contient le texte** (`mode_ecriture=2`) : le champ lie stocke le contenu.

Cette page vaut pour un masque **ecran** (`.dhsf`). Un `[rich_edit]` de masque d'impression
(`.dhsi`) se lit et se modifie avec le skill `manipulating-dhsi-screens`.

---

## Grammaire

Le bloc `[rich_edit]` se declare directement sous une `[page]`, comme les autres composants.

```
  [rich_edit]
   [presentation]
    position=<lig>,<col>
    taille=<hauteur>,<largeur>        ; en orteils
    id=<id>                           ; >= 1000001 en surcharge
    wstyle="<style>"
   [description]
    donnee=<enregistrement>,<champ>,<instance>[,<indice>]
   [param_rich_edit]
    largeur=<n>                       ; en millimetres (cf. plus bas)
```

Quatre sections seulement sont **systematiques** -- presentes dans les **355** blocs du
standard :

| Section | Cles systematiques | Cles optionnelles observees |
|---|---|---|
| `[presentation]` | `position`, `taille`, `id`, `wstyle` | `noms`, `attache_lgx`, `attache_lgy`, `attache_y`, `attache_x`, `wnom_encadr` |
| `[description]` | `donnee` | `saisie`, `minmaj`, `sequence` |
| `[param_rich_edit]` | **`largeur`** | `entree_saisie_clav`, `format`, `mode_ecriture` |

Les sous-blocs communs aux autres composants s'utilisent normalement : `[touches]` (60 % des
blocs), `[traitements]` (42 %), `[aide_page]` (8 %), `[info_bulle]` (3 %). Ni `[boutons]` ni
`[reaffichage]` ne sont observes sur ce composant.

---

## Ordre des sous-blocs

1. `[presentation]`
2. `[description]`
3. `[param_rich_edit]`
4. `[aide_page]`
5. `[touches]`
6. `[traitements]`
7. `[info_bulle]`
8. `[commentaires]`

Aucun contre-exemple dans le corpus. Comme sur la [case a cocher](composant-case-a-cocher.md)
(et contrairement au [groupe radio](composant-groupe-radio.md)), `[info_bulle]` s'ecrit en
fin de composant. `[commentaires]` n'apparait pas dans le corpus : sa place vient de
l'editeur.

---

## `[presentation]` et ancrages

Ordre d'ecriture : `position`, `taille`, `noms`, `attache_x`, `attache_y`, `attache_lgx`,
`attache_lgy`, `id`, `wstyle`, `wnom_encadr` (aucun contre-exemple dans le corpus).

| Propriete | Valeur |
|---|---|
| `taille=H,L` | En **orteils** -- ne pas confondre avec `largeur` de `[param_rich_edit]`, en millimetres |
| `noms="<X>"` | Identifiant pour `XmeSetAttribut` (24 % des blocs) |
| `wnom_encadr="<X>"` | Tres rare (2 blocs, `"SIMPLE"`) : encadrement via la feuille de style |

Ancrages du corpus : `attache_lgy` 64, `attache_lgx` 57, `attache_y` 6, `attache_x` 2 -- **tous
a `oui`**, aucun `=non` sur les 355 blocs.

> **Observe dans l'editeur, non reverifie ici** : sur ce composant, xwin 7.0 ecrit le couple
> complet des qu'un ancrage est actif (`attache_lgx=oui` **et** `attache_x=non`). Le corpus ne
> contient que la forme `=oui` seule. Un parseur accepte les deux ; un generateur ecrit la
> forme du corpus, comme pour les autres composants de ce skill.

---

## `[description]`

Ordre d'ecriture : `donnee`, `sequence`, `minmaj`, `saisie` (aucun contre-exemple).

| Propriete | Valeur |
|---|---|
| `donnee=...` | **Obligatoire**. Quatre composants dans 330 blocs sur 355 (`mw,rtfnom,mw,1`) |
| `saisie=non` | Lecture seule (175 blocs, 49 %). C'est elle qui bloque la saisie, pas le `wstyle` |
| `minmaj=majuscules` | 156 blocs (44 %), seule valeur observee |
| `sequence=N` | 9 blocs (3 %) |

---

## `[param_rich_edit]` -- les 4 cles

Ordre d'ecriture : `mode_ecriture`, `largeur`, `format`, `entree_saisie_clav` (aucun
contre-exemple).

| Cle | Occurrences | Valeur et sens |
|---|---|---|
| `largeur` | **355 / 355** | **obligatoire en pratique** : aucun `[rich_edit]` du standard ne s'en passe. Valeurs du standard : 177 a 183 le plus souvent, 90 a 130 pour les petits encarts. Libelle de l'editeur : « largeur en millimetres du document a editer », defaut 190 a la creation |
| `entree_saisie_clav` | 74 | `oui` seul observe. Libelle de l'editeur : « entree en saisie au clavier » |
| `format` | 46 | `en_croix` seul observe : format **texte brut** ; absent = RTF. Token historique, a recopier tel quel |
| `mode_ecriture` | 24 | `2` seul observe : la donnee contient le texte ; absent = nom de fichier |

Aucune autre cle n'apparait dans ce bloc sur l'ensemble du corpus.

---

## Les `wstyle` reellement employes

| `wstyle` | Occurrences |
|---|---|
| `CHAMP_NON_SAISI` | **126** |
| `STD` | **105** |
| `CHAMP_SAISI` | **85** |
| `RTF_NOTE` | 28 |
| `CHAMP_AFF` | 9 |
| `CHAMP_TPV_AFF` | 1 |
| `CHAMP_TPV_NON_SAISI` | 1 |

> **Correction d'une idee recue.** `RTF_NOTE` est souvent presente comme *le* style du
> `rich_edit`. Il est le **quatrieme** en frequence. Les trois dominants sont
> `CHAMP_NON_SAISI`, `STD` et `CHAMP_SAISI` -- c'est-a-dire les memes styles que les autres
> composants de saisie. Choisir le style selon que le champ est saisissable ou non, pas par
> habitude. Les 28 `RTF_NOTE` du standard sont des notes du record `mw` en mode fichier,
> saisissables pour 26 d'entre elles.

---

## `[touches]`, `[traitements]`, `[aide_page]`, `[info_bulle]`

Grammaire commune aux composants -- cf. [composant-groupe-radio.md](composant-groupe-radio.md).

- `[touches]` : dominants du corpus `f7` 148 (zoom, `135` ou `8000`), `shift_f6` 107 (notes),
  `ctrl_f6` 76, `f1` 55. F9 et F10 s'ecrivent `f9w` / `f10w`.
- `[traitements]` : dominant `microbol_click=8002` (111 blocs). Noms generes par l'editeur
  `Champ_<NomChamp>_<n>_Av` / `_Ap` / `_Clic`, squelettes crees dans `[diva]`.
- `[info_bulle]` : 12 blocs. `texte=` est ecrit a l'indentation de l'en-tete `[info_bulle]`,
  pas a celle des attributs -- releve sur les 12.

---

## Comportements de l'editeur

Observes dans xwin 7.0, **non reverifies ici** ; ceux que le corpus confirme le disent.

1. `largeur` toujours ecrite, meme a la valeur par defaut -- confirme : 355 / 355.
2. Couple d'ancrage complet des qu'un ancrage est actif -- le corpus ne montre que `=oui`.
3. `format=en_croix` : token historique du format « Texte ».
4. Creation : `[masque].dernier_id` incremente (id jamais reutilises), declaration du record
   dans `[enregistrements]` et `Public Record` dans `[diva]` s'il n'est pas deja reference.
5. Ordre fixe des sous-blocs et des attributs, independant de l'ordre de saisie -- confirme
   par le corpus pour tous les ordres de cette page.

---

## Ce que la mesure dit, et ce qu'elle ne dit pas

**Mesure** : **355 blocs `[rich_edit]` dans 166 masques** d'un pack standard X.13. Toutes les
frequences de cette page en viennent, et elles sont consignees dans
[mesures-corpus.json](mesures-corpus.json).

**Ce qui n'est PAS etabli par la mesure** : le sens de `largeur` dans `[param_rich_edit]`. Le
corpus dit seulement qu'elle est toujours ecrite et independante du
`taille=<hauteur>,<largeur>` de `[presentation]` ; les millimetres viennent du libelle de
l'editeur. Interroger le graphe de connaissance avant d'en faire une regle de calcul.

---

## Anti-patterns

| A ne pas faire | Pourquoi |
|---|---|
| Utiliser un `[champ]` avec une grande hauteur pour du multiligne | le standard ne le fait pas (aucun `[champ]` ne porte `multi_lignes=`) ; c'est `rich_edit` qu'il faut |
| Ecrire `wstyle="RTF_NOTE"` par defaut | c'est le 4e style en frequence, pas la norme |
| Omettre `largeur` dans `[param_rich_edit]` | aucun `[rich_edit]` du standard ne le fait |
| Confondre `largeur` et `taille` | millimetres du document d'un cote, orteils du widget de l'autre |
| Normaliser `format=en_croix` en `format=texte` ou `format=rtf` | `en_croix` est la seule valeur observee ; pour du RTF, omettre la cle |
| Ecrire `mode_ecriture=1` | seule la valeur `2` est observee ; le mode fichier est l'absence de cle |
| Ecrire des `attache_*=non` | aucun dans le corpus |
| Bloquer la saisie par le `wstyle` | c'est `[description].saisie=non` qui bloque (cf. [composant-champ.md](composant-champ.md)) |
| `id < 1000001` en surcharge | collision avec un id du standard |
| Ecrire `[boutons]` ou `[reaffichage]` | jamais observes sur ce composant |

---

## Template de generation

### Note RTF saisissable -- forme de 26 des 28 `RTF_NOTE` du standard

```ini
[rich_edit]
[presentation]
position=8,5
taille=209,350
attache_lgx=oui
attache_lgy=oui
id=1000005
wstyle="RTF_NOTE"
[description]
donnee=mw,rtfnom,mw,1
minmaj=majuscules
[param_rich_edit]
largeur=183
```

Pour un texte en lecture seule, ajouter `saisie=non` dans `[description]` et prendre
`wstyle="CHAMP_NON_SAISI"`, le style dominant du composant.

---

## Voir aussi

- [dhsf-structure.md](dhsf-structure.md) -- les sections d'un masque et les regles de grammaire
- [composant-champ.md](composant-champ.md) -- le champ ordinaire, mono-ligne
- [mesures-corpus.json](mesures-corpus.json) -- le releve date de toutes les mesures citees ici
