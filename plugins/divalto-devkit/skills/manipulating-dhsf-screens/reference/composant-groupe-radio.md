# Composant `groupe_radio` -- groupe de radio boutons

> Grammaire relevee dans l'editeur xwin 7.0 : une propriete modifiee a la fois, fichier
> compare avant / apres. Ce qui vient de l'editeur n'est **pas reverifie ici** : le
> workspace n'a pas l'editeur. Frequences mesurees sur les masques du pack standard
> X.13 sp223c (2443 `.dhsf`) : 1724 `[groupe_radio]` et 5096 `[radio_bouton]` dans 704 masques. Releve date dans
> [mesures-corpus.json](mesures-corpus.json).

## Contenu

- Quand utiliser
- Grammaire generale
- Ordre canonique des sous-blocs
- Sous-sections detaillees
- Blocs enfants `[radio_bouton]`
- Effets de bord a la creation
- Comportements du writer xwin (a respecter pour la fidelite byte-a-byte)
- Anti-patterns
- Template de generation

---

## Quand utiliser

`groupe_radio` est le composant **choix exclusif parmi N options** : un cadre titre contenant
des radio boutons dont un seul est selectionnable. La **liaison donnee est portee par le
groupe** (via `[description].donnee=`), pas par les radios : chaque radio declare la `valeur`
affectee au champ lie quand il est selectionne.

Distinct du `groupbox` (cf. [composant-groupbox.md](composant-groupbox.md)) qui est un cadre
decoratif sans donnee, et du `champ` (cf. [composant-champ.md](composant-champ.md)) qui est
une zone de saisie libre.

---

## Grammaire generale

```ini
[groupe_radio]
[presentation]                ; obligatoire
position=Y,X
taille=H,L
id=N                          ; >= 1000001 en surcharge
wstyle="STD"
[description]                 ; obligatoire -- LIAISON DATA (portee par le GROUPE)
donnee=record,champ,instance  ; reference au .dhsd
[info_bulle]                  ; optionnel (tooltip du groupe)
[param_groupe]                ; obligatoire
titre="<X>"                   ; titre affiche du cadre
[radio_bouton]                ; repetable -- un bloc par radio (cf. section dediee)
[aide_page]                   ; frequent (aide F1 contextuelle, 44% du corpus)
[touches]                     ; frequent (pieges touches, 87% du corpus)
[traitements]                 ; majoritaire (hooks microbol / DIVA, 74% du corpus)
[boutons]                     ; rare (activation contextuelle des boutons toolbar)
[commentaires]                ; optionnel (bloc verbatim, cf. syntaxe speciale)
```

---

## Ordre canonique des sous-blocs

Ordre d'ecriture observe (xwin insere chaque sous-bloc a sa place fixe, quel que soit
l'ordre de saisie dans l'AGL) :

1. `[presentation]`
2. `[description]`
3. `[info_bulle]`
4. `[param_groupe]`
5. `[radio_bouton]` (repete, dans l'ordre de creation)
6. `[aide_page]`
7. `[touches]`
8. `[traitements]`
9. `[boutons]`
10. `[commentaires]` (toujours en dernier)

---

## Sous-sections detaillees

### `[presentation]`

Ordre d'ecriture des attributs : `position`, `taille`, `noms`, `attache_x`, `attache_y`,
`attache_lgx`, `attache_lgy`, `id`, `wstyle`.

| Propriete | Valeur |
|-----------|--------|
| `position=Y,X` | Coordonnees en orteils |
| `taille=H,L` | Hauteur et longueur en orteils |
| `noms="<X>"` | Identifiant logique pour `XmeSetAttribut` (cf. [xmesetattribut-dynamique.md](xmesetattribut-dynamique.md)) |
| `attache_x=oui` | AGL "Attachement droite : attache a droite" (l'objet suit le bord droit) |
| `attache_y=oui` | AGL "Attachement bas : attache au bas" |
| `attache_lgx=oui` | AGL "Attachement droite : largeur variable" (l'objet s'etire). Exclusif avec `attache_x` |
| `attache_lgy=oui` | AGL "Attachement bas : hauteur variable". Exclusif avec `attache_y` |
| `id=N` | Identifiant unique du widget. **>= 1000001 en surcharge**. Met a jour `[masque].dernier_id` |
| `wstyle="<X>"` | Reference vers `fstylewpf.dhfi`. Distribution corpus : `"STD"` 87%, `"CHAMP_SAISI"` 9%, `"CHAMP_NON_SAISI"` 2%, `"CHAMP_AFF"` 1% |
| `adapterfond=oui` | Rare (11 occurrences corpus). Adapte le fond du groupe a celui du conteneur |

**Persistance des `attache_*`** : xwin n'ecrit durablement que les valeurs `oui`. Un
`attache_*=non` peut apparaitre transitoirement apres le passage dans le dialogue, mais
disparait a la reecriture suivante du masque. **L'absence de l'attribut vaut `non`** --
le parseur doit les traiter comme optionnels a defaut `non`, le generateur ne doit jamais
ecrire de `attache_*=non`.

### `[description]`

| Propriete | Valeur |
|-----------|--------|
| `donnee=record,champ,instance` | **Obligatoire**. Reference au dictionnaire DIVA. C'est le champ qui recoit la `valeur` du radio selectionne. Pour un champ multi-dimension : `donnee=record,champ,instance,indice1[,indice2]`. Pattern standard tres courant : `donnee=xq,choix,g3xq,<n>` (tableau `Choix` des ecrans de traitement, un indice par groupe) |
| `sequence=N` | Point de sequence pour repositionner la saisie (`XMENEXT_POINT_SEQUENCE`), cf. [composant-champ.md](composant-champ.md) |
| `minmaj=<X>` | Conversion a la saisie, `majuscules` dans 100% des cas observes (57% du corpus) |
| `saisie=non` | Bloque la selection au runtime (groupe en lecture seule) |

Ordre d'ecriture observe : `donnee`, `sequence`, `minmaj`.

### `[info_bulle]`

Tooltip au survol souris. Propriete `texte="<X>"`.

**Piege d'indentation** : xwin ecrit `texte=` avec l'indentation du header `[info_bulle]`
(2 espaces au niveau composant), et non avec l'indentation des attributs (3 espaces).
Reproduire tel quel pour rester byte-identique au writer natif.

### `[param_groupe]`

| Propriete | Valeur |
|-----------|--------|
| `titre="<X>"` | Titre affiche en en-tete du cadre du groupe |
| `choix="<fichier>","<code>"` | Liaison a une **table multichoix** : fichier `.dhfi` multichoix du domaine (`gtfdmc.dhfi`, `cofdmc.dhfi`, `spfdmc.dhfi`...) + code du multichoix (ex. `"spfdmc.dhfi","PERIODICITEJOUR"`). Les libelles/valeurs des radios proviennent alors du multichoix (cf. skill `reading-multichoix`) |
| `notifier=oui` | Notification du code DIVA au changement de selection (31% du corpus ; typiquement couple aux hooks `[traitements]`) |

Ordre d'ecriture observe : `titre`, `choix`, `notifier`.

### `[touches]`

Pieges touches, syntaxe `<touche>=<numero de piege>`. Grammaire des noms de touches :

| Forme | Exemple | Signification |
|-------|---------|---------------|
| `fN=<num>` | `f7=7` | Touche fonction rangee "Normale" |
| `f9w=<num>` / `f10w=<num>` | `f9w=9` | **Exception** : F9 et F10 normales s'ecrivent avec un suffixe `w` |
| `shift_fN=<num>` | `shift_f7=107` | Rangee "Maj" |
| `ctrl_fN=<num>` | `ctrl_f7=207` | Rangee "Ctrl" |
| `shift_ctrl_fN=<num>` | `shift_ctrl_f7=307` | Rangee "Maj + Ctrl" (toujours `shift_` avant `ctrl_`) |
| `ctrl_<lettre>=<num>` | `ctrl_e=10101` | Touches lettre avec Ctrl (corpus : `ctrl_b/e/f/n/o/q/r/s/t`) |
| `insert=<num>` | `insert=1` | Touche Inser |

Ordre d'ecriture observe (non strictement croissant) : `f1..f8`, `f11..f16`, `f9w`, `f10w`,
puis les combinaisons modifiees. Codes d'action : memes conventions que pour `champ`
(cf. [composant-champ.md](composant-champ.md) section `[touches]`). Dominants corpus sur
`groupe_radio` : `f1=129` (a propos), `f7=8000`/`f7=135` (zoom generalise),
`shift_f6=150`/`10000` (notes).

### `[aide_page]`

Aide F1 contextuelle du groupe (44% du corpus). Place **entre le dernier `[radio_bouton]`
et `[touches]`**.

| Propriete | Valeur |
|-----------|--------|
| `aide=N` | Numero d'aide |
| `fichier="<X>FAIDE"` | Fichier ISAM d'aide du domaine (`GTFAIDE`, `RCFAIDE`, `grfaide`...) |

### `[traitements]`

Hooks appeles au cours du cycle de vie du groupe. Ordre d'ecriture canonique :

| Propriete | AGL | Valeur |
|-----------|-----|--------|
| `microbol_avant=N` | Point d'arret avant | Numero de microbol |
| `microbol_apres=N` | Point d'arret apres | Numero de microbol |
| `microbol_click=N` | Arret clic souris | Numero de microbol |
| `diva_avant="<Proc>"` | Traitement avant | Nom de procedure DIVA |
| `diva_apres="<Proc>"` | Traitement apres | Nom de procedure DIVA |
| `diva_click="<Proc>"` | Traitement clic | Nom de procedure DIVA |

Noms auto-generes par l'AGL : `Champ_<NomChamp>_<n>_Av` / `_Ap` / `_Clic` (base sur le champ
lie du groupe, ex. `Champ_TriSens_1_Av` ; pour les groupes lies au tableau `Choix`, `<n>`
correspond a l'indice de dimension : `Champ_Choix_2_Ap` pour `donnee=xq,choix,g3xq,2`).
Dominants corpus : `microbol_click=8002` (1046 occurrences -- pattern quasi systematique
des ecrans de traitement) et `diva_apres` (528). `microbol_avant` et `diva_click` sont
absents du corpus standard sur ce composant (mais acceptes par l'AGL). A la saisie dans
l'AGL, xwin genere aussi le squelette de la procedure dans `[diva]` :

```diva
;*
Public Procedure Champ_TriSens_1_Av
;
Beginp

Endp
```

**Les procedures auto-generees sont maintenues en ordre alphabetique** dans `[diva]`
(`_Ap` < `_Av` < `_Clic`), pas en ordre de creation.

### `[boutons]`

Rare (6 occurrences corpus). Place **apres `[traitements]`**. Liste de noms de boutons
toolbar quotes (un par ligne, ex. `"zoom"`, `"filtre"`, `"valider"`) : quand le focus
arrive sur le groupe, ces boutons s'activent contextuellement. Meme mecanique que pour
`champ` (cf. [composant-champ.md](composant-champ.md) section `[boutons]`).

### `[commentaires]`

Commentaire libre du developpeur. **Syntaxe speciale, pas du cle=valeur** :

```ini
  [commentaires]
ceci est un commentaire
sur 2 lignes
[diva]
```

- Texte **brut, sans guillemets, en colonne 0** (aucune indentation), une ligne physique
  par ligne de commentaire
- Le contenu s'etend jusqu'a la prochaine section -- le parseur doit lire en mode verbatim
- Toujours le **dernier sous-bloc** du composant

---

## Blocs enfants `[radio_bouton]`

Chaque radio est un bloc `[radio_bouton]` **imbrique dans le `[groupe_radio]`** (un niveau
d'indentation de plus), place entre `[param_groupe]` et `[touches]`, repete dans l'ordre
de creation.

```ini
[radio_bouton]
[presentation]
position=Y,X                  ; coordonnees ABSOLUES (page), pas relatives au groupe
taille=H,L                    ; typique 9,64 a 9,102
noms="<X>"                    ; optionnel (XmeSetAttribut par radio)
id=N                          ; id propre, distinct de celui du groupe
wstyle="STD"
[param_radio]
texte="<libelle>"
cadrage=droite                ; presence = texte a droite de la puce ; ABSENT = texte a gauche
valeur="<v>"                  ; valeur affectee au champ lie quand selectionne
[info_bulle]                  ; optionnel (tooltip propre au radio, 17% du corpus)
texte="<X>"
```

### `[presentation]` du radio

- `position=Y,X` : coordonnees **absolues** dans la page (deplacer le groupe implique de
  deplacer aussi chaque radio)
- `noms="<X>"` : supporte au niveau radio (889 occurrences corpus) -- permet de piloter
  individuellement un radio via `XmeSetAttribut` (masquer/griser une option)
- `id=N` : chaque radio consomme un id propre (incremente `[masque].dernier_id`)
- **Pas de `[description]`** : la liaison donnee est portee par le groupe uniquement

### `[param_radio]`

| Propriete | Valeur |
|-----------|--------|
| `texte="<X>"` | Libelle du radio. Quasi systematique (99% du corpus) mais optionnel |
| `cadrage=droite` | Texte a **droite** de la puce (defaut a la creation, ecrit explicitement -- 99.9% du corpus). **Attribut absent = texte a gauche** (AGL "Texte a gauche du bouton" = oui). Aucune valeur `gauche` observee |
| `valeur="<v>"` | Valeur affectee au champ lie du groupe quand ce radio est selectionne. **Toujours quotee**, meme numerique. Optionnelle dans la grammaire (absente sur 6 radios du corpus) mais a toujours renseigner (comportement runtime indefini si absente) |

### `[info_bulle]` du radio

Chaque radio peut porter sa propre info-bulle (867 occurrences corpus), placee **apres
`[param_radio]`**. Meme piege d'indentation que sur le groupe : `texte=` est ecrit au
niveau du header `[info_bulle]`, pas au niveau des attributs.

---

## Effets de bord a la creation

La creation d'un `groupe_radio` dans l'AGL modifie aussi, hors du bloc composant :

1. `[masque].dernier_id` incremente (le groupe puis chaque radio consomment un id)
2. `[enregistrements]` : declaration du dictionnaire portant le champ lie, ex.
   `"gtfdd.dhsd",,xq,xq,13500,0`
3. `[diva]` : declaration `Public Record "gtfdd.dhsd" xq xq`

Un generateur qui ajoute un `groupe_radio` a un masque existant doit reproduire ces trois
effets si le record n'est pas deja declare.

---

## Comportements du writer xwin (a respecter pour la fidelite byte-a-byte)

1. **`attache_*=non` non persistes** : ne jamais generer, absence = `non`.
2. **Indentation atypique de `[info_bulle].texte=`** : alignee sur le header, pas sur les
   attributs.
3. **Contenu `[commentaires]` en colonne 0**, verbatim, sans quotes.
4. **Procedures auto-generees triees alphabetiquement** dans `[diva]`.
5. **Ordre fixe** des sous-blocs et des attributs (cf. sections ci-dessus), independant de
   l'ordre de saisie dans l'AGL.

---

## Anti-patterns

1. **Oublier `[description].donnee` sur le groupe** -- groupe sans liaison data, non fonctionnel.
2. **Mettre une `donnee=` sur un `[radio_bouton]`** -- la liaison est portee par le groupe seul.
3. **Omettre `valeur=` sur un radio** -- correspondance radio/valeur du champ indefinie.
   Toujours expliciter `valeur="<v>"` sur chaque radio.
4. **`valeur=` non quotee** -- toujours une chaine quotee, meme pour un numerique.
5. **`id < 1000001`** sur un nouveau groupe ou radio en surcharge -- collision avec id standard.
6. **Generer `attache_x=oui` ET `attache_lgx=oui`** (idem Y) -- exclusivite mutuelle.
7. **Generer des `attache_*=non`** -- le writer natif ne les persiste pas ; absence = non.
8. **Positionner les radios en coordonnees relatives au groupe** -- les `position=` des
   `[radio_bouton]` sont absolues (page).
9. **Oublier les effets de bord** (`[enregistrements]` + `Public Record`) en ajoutant un
   groupe sur un record non encore declare dans le masque.
10. **Ecrire `cadrage=gauche`** -- valeur jamais emise par l'AGL ; pour un texte a gauche,
    omettre l'attribut.
11. **Re-indenter `[info_bulle].texte=` ou le contenu de `[commentaires]`** -- casse la
    fidelite byte-a-byte avec le writer xwin.

---

## Template de generation

### Groupe de 2 radios lie a un champ, avec hook DIVA apres

```ini
[groupe_radio]
[presentation]
position=11,23
taille=78,132
noms="grp_trisens"
id=1000002
wstyle="STD"
[description]
donnee=xq,trisens,xq
[param_groupe]
titre="Sens du tri"
[radio_bouton]
[presentation]
position=27,35
taille=9,102
id=1000003
wstyle="STD"
[param_radio]
texte="Croissant"
valeur="1"
[radio_bouton]
[presentation]
position=41,35
taille=9,102
id=1000004
wstyle="STD"
[param_radio]
texte="Decroissant"
valeur="2"
[traitements]
diva_apres="Champ_TriSens_1_Ap"
```

Ne pas oublier dans `[diva]` (si record non declare) :

```diva
Public Record "gtfdd.dhsd" xq xq

;*
Public Procedure Champ_TriSens_1_Ap
;
Beginp

Endp
```
