# Composant `bouton_graphique` -- bouton poussoir

> Grammaire relevee dans l'editeur xwin 7.0 : une propriete modifiee a la fois, fichier
> compare avant / apres. Ce qui vient de l'editeur n'est **pas reverifie ici** : le
> workspace n'a pas l'editeur. Frequences mesurees sur les masques du pack standard
> X.13 sp223c (2443 `.dhsf`) : 2312 `[bouton_graphique]` dans 570 masques. Releve date dans
> [mesures-corpus.json](mesures-corpus.json).
>
> Deux masques d'ecran de caisse en portent a eux seuls 501 (`pvee001`, `pveeold001`) : ils
> pesent sur toutes les frequences de cette page.

## Contenu

- Quand utiliser
- Grammaire generale
- Ordre canonique des sous-blocs
- Sous-sections detaillees
- Le traitement du bouton (chaine / arret / procedure)
- Effets de bord a la creation
- Comportements du writer xwin (a respecter pour la fidelite byte-a-byte)
- Anti-patterns
- Templates de generation
- Points ouverts

---

## Quand utiliser

`bouton_graphique` est le composant **bouton poussoir** : un clic declenche une action --
generation de caracteres (simulation d'une touche), point d'arret, ou procedure DIVA.

**Pas de liaison donnee** : contrairement a `champ`, `groupe_radio` ou `case_a_cocher`,
le bouton ne porte **jamais de sous-bloc `[description]`** (pas de `donnee=`). Il ne porte
pas non plus de sous-bloc `[traitements]` : son traitement est decrit par les attributs
`w*` de `[param_bouton]`.

Distinct du triplet bouton zoom F8 d'un `champ` (cf. [composant-champ.md](composant-champ.md))
qui est un bouton accole a une zone de saisie.

---

## Grammaire generale

```ini
[bouton_graphique]
[presentation]                ; obligatoire
position=Y,X
taille=H,L
id=N                          ; >= 1000001 en surcharge
wstyle="STD"                  ; minoritaire (9% du corpus), toujours "STD"
[param_bouton]                ; obligatoire -- identite + traitement (attributs prefixes w)
wnom="<X>"                    ; modele ou ressource du bouton (cf. detail)
wtexte="<X>"                  ; libelle (69% du corpus)
wtrait_chaine="#<touche>"     ; traitement par defaut : generation de caracteres
[touches]                     ; rare (2.1%) -- pieges touches, meme grammaire que champ
[boutons]                     ; rare (0.2%) -- noms de selection actives au focus
[info_bulle]                  ; frequent (32%) -- tooltip
[aide_page]                   ; rare (0.4%) -- aide F1 contextuelle
[commentaires]                ; optionnel (bloc verbatim, toujours dernier)
```

---

## Ordre canonique des sous-blocs

Ordre d'ecriture observe (xwin insere chaque sous-bloc a sa place fixe, quel que soit
l'ordre de saisie dans l'AGL) :

1. `[presentation]`
2. `[param_bouton]`
3. `[touches]`
4. `[boutons]`
5. `[info_bulle]`
6. `[aide_page]`
7. `[commentaires]` (toujours en dernier)

**Attention, ordre different de `groupe_radio`** : sur le bouton, `[info_bulle]` vient
**apres** `[touches]` et `[boutons]` (sur `groupe_radio`, l'info-bulle est en 3e position,
avant les pieges touches).

---

## Sous-sections detaillees

### `[presentation]`

Ordre d'ecriture des attributs : `position`, `taille`, `noms`, `attache_x`, `attache_y`,
`attache_lgx`, `attache_lgy`, `id`, `wstyle`.

| Propriete | Valeur |
|-----------|--------|
| `position=Y,X` | Coordonnees en orteils |
| `taille=H,L` | Hauteur et longueur en orteils. Typique : `14,14` (bouton image seul, 20% du corpus), `17,39`, `27,79` |
| `noms="<X>"` | AGL "Nom de l'objet". Identifiant logique pour `XmeSetAttribut` (cf. [xmesetattribut-dynamique.md](xmesetattribut-dynamique.md)). 28% du corpus |
| `attache_x=oui` | AGL "Attachement droite : attache a droite" |
| `attache_y=oui` | AGL "Attachement bas : attache au bas" |
| `attache_lgx=oui` | AGL "Attachement droite : largeur variable". Exclusif avec `attache_x` : le dialogue bascule l'autre a `non` |
| `attache_lgy=oui` | AGL "Attachement bas : hauteur variable". Exclusif avec `attache_y` |
| `id=N` | Identifiant unique du widget. **>= 1000001 en surcharge**. Met a jour `[masque].dernier_id` |
| `wstyle="<X>"` | Reference vers `fstylewpf.dhfi`. Ecrit sur 9% du corpus seulement, toujours `"STD"` |

**Persistance des `attache_*`** : meme regle que sur `groupe_radio` -- le passage dans le
dialogue d'attachement emet aussi les valeurs `non` (transitoires), purgees a une
reecriture ulterieure. **L'absence de l'attribut vaut `non`** ; le generateur ne doit
jamais ecrire de `attache_*=non`.

### `[param_bouton]`

Tous les attributs de ce sous-bloc sont **prefixes `w`** (particularite du composant).
Ordre d'ecriture canonique observe (corpus + diffs) :

`wnom` > `wtexte` > `wfic1` > `wid_ressource` > `wpolice` > `wdans_ordre` > `wlocal` >
`wetype_trait` > `warret` > `wtrait_diva` > `wnom_sel` > `wtrait_chaine`

(`wpolice` precede `wdans_ordre` et `wlocal` : mesure sur le pack, 10 et 18 cas, aucun
contre-exemple. Sa position par rapport a `wfic1` et `wid_ressource` n'est pas observee --
jamais ensemble dans le corpus. Les attributs cosmetiques rares -- `wtaille_fonte`,
`wpadding`, `wcouleur_*`, `wraccourci` -- n'ont pas ete positionnes dans l'editeur.)

| Propriete | Valeur |
|-----------|--------|
| `wnom="<X>"` | **Obligatoire** (100% du corpus). Modele ou ressource du bouton. **Prefixe point** (`".BOUTON"`, `".TNTBOUTON"`) = modele generique ; **sans point** (`"ABANDON"`, `"OK"`, `"ALLER"`, `"ACTION360"`) = ressource bouton nommee de la bibliotheque standard. Distribution corpus : `".TNTBOUTON"` 33%, `"ABANDON"` 19%, `".BOUTON"` 16%, `"TPV_FOND_GRIS"` 8% (ecrans de caisse) |
| `wtexte="<X>"` | Libelle du bouton (69% du corpus ; optionnel pour un bouton image seul). Conventions du corpus : `\t` separe libelle et raccourci affiche (`"Abandonner\tEchap"`), variante `|` (`"Zoom|F8"`), `_` devant la lettre mnemonique (`"_Aller a\tF11"`) |
| `wfic1="<fichier>",N` | AGL "Fichier image". Image du bouton ; alias standard possibles (`"#tbr_abandon"`). Second composant numerique toujours `0` dans le corpus (role a confirmer) |
| `wid_ressource="<X>"` | **Genere par l'AGL, ne pas saisir** : present uniquement quand `wnom` est une ressource nommee (sans point), et toujours egal a `wnom` (479 cas sur 480 dans le corpus) |
| `wdans_ordre=1` | Jamais `0`. Specifique au bouton (aucune occurrence sur d'autres composants). Hypothese : inclut le bouton dans l'ordre de saisie clavier du masque (libelle AGL exact non identifie) |
| `wlocal=1` | Jamais `0` (30% du corpus ; 614 fois sur 687 avec une ressource nommee). Role a confirmer |
| `wpolice="<X>"` | Reference police de la feuille de style (`"ATELIER_1"`, `"HFPOLICE"`...) |
| `wetype_trait=arret\|procedure` | Type de traitement. **Absent = generation de caracteres (defaut)**. Cf. section dediee |
| `warret=N` | Numero de point d'arret (dominants corpus : `8007`, `9057`) |
| `wtrait_diva="<Proc>"` | Procedure DIVA du traitement. Nom propose par defaut par l'AGL : `Btn_<Texte>_Clic` (derive du libelle, ex. `"Mon bouton"` -> `Btn_MonBouton_Clic`), modifiable a la saisie |
| `wnom_sel="<X>"` | AGL "Nom pour la selection". Nom sous lequel ce bouton est reference par les listes `[boutons]` d'autres objets (activation contextuelle au focus) |
| `wtrait_chaine="#<touche>"` | Chaine generee au clic (sur les 1713 boutons qui la portent : `"#escape"` 33%, `"#f14"` 14%, `"#f8"` 10%, `"#return"` 10%) |
| `wfonte="<X>"` | Nom de fonte directe (`"Consolas"`). **Absent du pack mesure** (0 occurrence) |
| `wraccourci="<X>"` | Rare (8 occ.) : une lettre (`"Z"`, `"A"`, `"K"`, `"N"`). Role non etabli |
| `wtaille_fonte=N` | Rare (12 occ.) |
| `wpadding="<X>"` | Rare (7 occ.) : `"BOUTON"`, `"SANS"` |
| `wcouleur_fond="<X>"` | Rare (6 occ.) : reference feuille de style (`"BOUTON_FOND"`) |
| `wcouleur_fond_det=R,V,B,0,0,0` | Rare (2 occ.) : couleur RGB directe |
| `wcouleur_fonte=R,V,B,0,0,0` | Rare (1 occ.) |

### `[touches]`

Pieges touches, rare sur ce composant (2.1% du corpus). Meme grammaire que pour `champ`
et `groupe_radio` (cf. [composant-champ.md](composant-champ.md) section `[touches]`,
y compris l'exception `f9w`/`f10w`). Dominants corpus sur `bouton_graphique` : `f7=135`,
`f1=1`/`129`, `f6=134`.

### `[boutons]`

Produit par l'option AGL "bouton valide". Liste de **noms de selection** quotes (un par
ligne, indentation attribut), references aux `wnom_sel` d'autres boutons du masque :

```ini
  [boutons]
   "nom_selection"
```

Place **entre `[touches]` et `[info_bulle]`** (different de `groupe_radio` ou `[boutons]`
suit `[traitements]`).

### `[info_bulle]`

Tooltip au survol souris. Propriete `texte="<X>"`.

**Piege d'indentation** (identique a `groupe_radio`) : xwin ecrit `texte=` avec
l'indentation du header `[info_bulle]` (2 espaces au niveau composant), et non avec
l'indentation des attributs (3 espaces). Reproduire tel quel.

### `[aide_page]`

Aide F1 contextuelle (0.5% du corpus). Proprietes `aide=N` et `fichier="<X>FAIDE"`
(`"GFBAIDE"`, `"RCFAIDE"`...).

### `[commentaires]`

Commentaire libre du developpeur, **toujours dernier sous-bloc**. Syntaxe speciale
identique a `groupe_radio` : texte **brut, sans guillemets, en colonne 0**, une ligne
physique par ligne, jusqu'a la prochaine section (lecture verbatim).

```ini
  [commentaires]
commentaire
sur 2 lignes
[diva]
```

---

## Le traitement du bouton (chaine / arret / procedure)

Le dialogue AGL propose un **selecteur de type** et un champ valeur unique. Mapping :

| Libelle AGL | `wetype_trait` | Attribut valeur |
|-------------|----------------|-----------------|
| Generation de caracteres | *(absent -- defaut)* | `wtrait_chaine="#<touche>"` |
| Point d'arret | `arret` | `warret=N` |
| Point de traitement | `procedure` | `wtrait_diva="<Proc>"` |

**C'est `wetype_trait` seul qui discrimine le traitement actif.** Quand on change le type
dans l'AGL, xwin ecrit le nouvel attribut valeur mais **ne purge pas les anciens** : les
trois attributs `warret` / `wtrait_diva` / `wtrait_chaine` peuvent coexister. Le corpus
standard porte massivement ces residus (~20% des boutons) :

| Profil corpus (2312 boutons) | Nb | Lecture |
|------------------------------|----|---------|
| chaine seule (`wetype_trait` absent) | 1249 | cas nominal |
| `warret` residuel + chaine | 346 | mode chaine, arret ignore |
| `wetype_trait=arret` + `warret` | 586 | cas arret propre |
| `arret` + `warret` + chaine residuelle | 115 | mode arret, chaine ignoree |
| `wetype_trait=procedure` + `wtrait_diva` | 11 | cas procedure |
| autres combinaisons (`wtrait_diva` ou chaine residuels) | 5 | seul `wetype_trait` fait foi |

### Cas procedure : squelette genere dans `[diva]`

A la selection du type "point de traitement", l'AGL propose le nom `Btn_<Texte>_Clic` et
genere le squelette dans `[diva]` (precede de lignes vides) :

```diva
;*
Public Procedure Btn_MonBouton_Clic
;
Beginp

Endp
```

**xwin ne supprime pas ce squelette** (ni l'attribut `wtrait_diva`) quand on repasse a un
autre type de traitement : le nettoyage est manuel.

---

## Effets de bord a la creation

Contrairement aux composants a liaison donnee (`groupe_radio`, `champ`...), la creation
d'un `bouton_graphique` ne touche **ni `[enregistrements]` ni la declaration `Record`**
(pas de `donnee=`). Effets de bord :

1. `[masque].dernier_id` incremente (le bouton consomme un id)
2. Si traitement de type procedure : squelette `Public Procedure` dans `[diva]`
   (cf. ci-dessus)

---

## Comportements du writer xwin (a respecter pour la fidelite byte-a-byte)

1. **Attributs de traitement residuels non purges** au changement de type : ne jamais se
   fier a la presence de `warret`/`wtrait_diva`/`wtrait_chaine`, seul `wetype_trait`
   (defaut chaine) fait foi.
2. **`wid_ressource` auto-genere** (= `wnom`, ressources nommees uniquement).
3. **`attache_*=non` transitoires** : emis au passage dans le dialogue, purges plus tard ;
   ne jamais les generer, absence = `non`.
4. **Indentation atypique de `[info_bulle].texte=`** : alignee sur le header.
5. **Contenu `[commentaires]` en colonne 0**, verbatim, sans quotes.
6. **Ordre fixe** des sous-blocs et des attributs (cf. sections ci-dessus), independant de
   l'ordre de saisie dans l'AGL.
7. **Squelette procedure non supprime** quand le traitement change de type.

---

## Anti-patterns

1. **Determiner le traitement d'apres `warret`/`wtrait_chaine`/`wtrait_diva`** -- ces
   attributs peuvent etre residuels ; seul `wetype_trait` (absent = chaine) discrimine.
2. **Ecrire `wetype_trait=chaine`** -- valeur inexistante ; pour une generation de
   caracteres, omettre l'attribut.
3. **Saisir ou inventer `wid_ressource`** -- attribut auto-genere, toujours egal a `wnom`,
   uniquement sur ressource nommee.
4. **Generer les trois attributs valeur a la fois** -- un generateur propre n'emet que
   l'attribut du type actif (les residus du standard sont des scories, pas un modele).
5. **Ajouter un `[description]` ou un `[traitements]`** -- ces sous-blocs n'existent pas
   sur `bouton_graphique`.
6. **Oublier le squelette `Public Procedure` dans `[diva]`** quand
   `wetype_trait=procedure`.
7. **Generer des `attache_*=non`** ou **`attache_x=oui` ET `attache_lgx=oui`** (idem Y) --
   exclusivite par axe, absence = non.
8. **`id < 1000001`** sur un nouveau bouton en surcharge -- collision avec id standard.
9. **Re-indenter `[info_bulle].texte=` ou le contenu de `[commentaires]`** -- casse la
   fidelite byte-a-byte.
10. **Placer `[info_bulle]` avant `[touches]`/`[boutons]`** -- l'ordre du bouton differe
    de celui de `groupe_radio`.

---

## Templates de generation

### Bouton "generation de caracteres" (cas nominal, 54% du corpus)

```ini
[bouton_graphique]
[presentation]
position=39,75
taille=17,39
noms="btn_zoom"
id=1000002
wstyle="STD"
[param_bouton]
wnom=".BOUTON"
wtexte="Zoom|F8"
wtrait_chaine="#f8"
[info_bulle]
texte="Zoom <F8>"
```

### Bouton "point de traitement" (procedure DIVA)

```ini
[bouton_graphique]
[presentation]
position=39,75
taille=17,39
id=1000003
wstyle="STD"
[param_bouton]
wnom=".BOUTON"
wtexte="Calculer"
wetype_trait=procedure
wtrait_diva="Btn_Calculer_Clic"
```

Ne pas oublier dans `[diva]` :

```diva
;*
Public Procedure Btn_Calculer_Clic
;
Beginp

Endp
```

---

## Points ouverts

- Libelle AGL exact et semantique de `wdans_ordre=1` (hypothese : inclusion dans l'ordre
  de saisie clavier ; specifique au bouton, jamais 0).
- Role de `wlocal=1` (30% du corpus, jamais 0, 9 fois sur 10 avec une ressource nommee).
- Signification du second composant de `wfic1="<fichier>",N` (toujours 0 dans le corpus).
- Moment exact de la purge des `attache_*=non` transitoires.
- Attributs cosmetiques (`wpolice`, `wfonte`, `wtaille_fonte`, `wpadding`, `wcouleur_*`,
  `wraccourci`) non testes dans l'editeur : frequences et valeurs issues du corpus
  uniquement, position dans l'ordre canonique a confirmer (sauf `wpolice`, cf. ci-dessus).
