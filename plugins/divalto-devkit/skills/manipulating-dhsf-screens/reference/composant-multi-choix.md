# Composant `multi_choix` -- liste deroulante liee a une table multichoix

> Grammaire relevee dans l'editeur xwin 7.0 : une propriete modifiee a la fois, fichier
> compare avant / apres. Ce qui vient de l'editeur n'est **pas reverifie ici** : le
> workspace n'a pas l'editeur. Frequences mesurees sur les masques du pack standard
> X.13 sp223c (2443 `.dhsf`) : 5966 `[multi_choix]` dans 1218 masques. Releve date dans
> [mesures-corpus.json](mesures-corpus.json).

## Contenu

- Quand utiliser
- Grammaire generale
- Ordre canonique des sous-blocs
- Sous-sections detaillees
- Regle de persistance `obligatoire` (defaut oui)
- Effets de bord et comportements du writer
- Anti-patterns
- Template de generation

---

## Quand utiliser

`multi_choix` est le composant **liste deroulante fermee** dont les entrees proviennent
d'une **table multichoix** du domaine (fichier `<XX>fdmc.dhfi` + code, cf. skill
`reading-multichoix`). Le champ lie recoit la valeur de l'entree selectionnee.

C'est un hybride entre le `champ` (il porte un `[param_saisie]` et sa propre
`[description].donnee=`) et les composants a choix fermes (`groupe_radio`,
`case_a_cocher`). A choisir quand les options viennent d'un multichoix parametrable ;
prendre un `groupe_radio` quand les 2-4 options sont fixes et doivent etre toutes
visibles.

---

## Grammaire generale

```ini
[multi_choix]
[presentation]                ; obligatoire
position=Y,X
taille=9,L
id=N                          ; >= 1000001 en surcharge
wstyle="CHAMP_SAISI"
[description]                 ; obligatoire -- LIAISON DATA
donnee=record,champ,instance
[param_saisie]                ; quasi-obligatoire (96% du corpus)
esp_si_zero=oui               ; ecrit d'office a la creation
[param_multi]                 ; obligatoire -- LIAISON MULTICHOIX
choix="<XX>fdmc.dhfi","<CODE>"
[aide_page]                   ; optionnel (19% du corpus)
[touches]                     ; majoritaire (84% du corpus)
[traitements]                 ; frequent (49% du corpus)
[boutons]                     ; rare
[info_bulle]                  ; optionnel -- EN DERNIER
```

Sous-section obsolete : `[reaffichage]` (2 reliques corpus, ne pas generer).

---

## Ordre canonique des sous-blocs

1. `[presentation]`
2. `[description]`
3. `[param_saisie]`
4. `[param_multi]`
5. `[aide_page]`
6. `[touches]`
7. `[traitements]`
8. `[boutons]`
9. `[info_bulle]` (en dernier, comme `case_a_cocher`)
10. `[commentaires]`

---

## Sous-sections detaillees

### `[presentation]`

| Propriete | Valeur |
|-----------|--------|
| `position=Y,X` | Coordonnees en orteils |
| `taille=9,L` | Hauteur canonique 9 |
| `noms="<X>"` | Identifiant pour `XmeSetAttribut` (25% du corpus). **Peut contenir plusieurs noms separes par `;`** (ex. `"interro;strtcodf3"`) -- le composant repond alors a chacun des noms |
| `attache_x` / `attache_y` / `attache_lgx` / `attache_lgy` | Ancrages, seuls les `oui` persistes (cf. [composant-groupe-radio.md](composant-groupe-radio.md)) |
| `id=N` | **>= 1000001 en surcharge** |
| `wstyle="<X>"` | Distribution corpus : `"CHAMP_SAISI"` 47%, `"CHAMP_NON_SAISI"` 28%, `"CHAMP_AFF"` 12%, puis `"ETAT"` 5%, `"STD"` 3%, `"ZOOM_SAISI"` 1%. **L'AGL ecrit `"STD"` a la creation** mais la convention standard est un style `CHAMP_*` |
| `wcouleur=R,V,B,R,V,B` / `wnom_couleur="<X>"` / `wnom_encadr="<X>"` | Tres rares (couleur/encadrement via feuille de style) |
| `colonnes_saisie=N` | Relique (1 occurrence corpus), ne pas generer |

### `[description]`

| Propriete | Valeur |
|-----------|--------|
| `donnee=record,champ,instance[,indice1[,indice2]]` | **Obligatoire**. Le champ lie recoit la valeur du choix selectionne |
| `sequence=N` | Point de sequence (`XMENEXT_POINT_SEQUENCE`) |
| `minmaj=majuscules` | Conversion a la saisie (42% du corpus) |
| `saisie=non` | Liste en lecture seule (50% du corpus !). Parametre AGL "Saisie" a "Affichage" |

Ordre d'ecriture : `donnee`, `sequence`, `minmaj`, `saisie`.

### `[param_saisie]`

| Propriete | Valeur |
|-----------|--------|
| `esp_si_zero=oui` | **Ecrit d'office a la creation** (91% du corpus) : affiche des espaces si la valeur est zero |
| `defaut="<X>"` | Valeur par defaut a l'initialisation (6%) |
| `obligatoire=oui` | Rare (30 occurrences) -- champ requis a la saisie, halo colore |
| `table_associee=oui` | Rare (35 occurrences) -- mecanique zoom F8 en complement de la liste |

### `[param_multi]`

Ordre d'ecriture : `ouverture`, `choix`, `notifier`, `obligatoire`.

| Propriete | Valeur |
|-----------|--------|
| `ouverture=oui` | Ouverture automatique de la liste a l'arrivee du focus (2% du corpus) |
| `choix="<fichier>","<code>"` | **Obligatoire**. Table multichoix du domaine + code du multichoix, ex. `"gtfdmc.dhfi","REMTYP"`. Contrairement a `case_a_cocher`, le code est toujours renseigne |
| `notifier=oui` | Notification du code DIVA au changement de selection (8% du corpus) |
| `obligatoire=non` | L'utilisateur peut laisser le choix vide. **Defaut = oui** (cf. regle de persistance ci-dessous) |

### `[aide_page]`, `[touches]`, `[traitements]`, `[boutons]`, `[info_bulle]`, `[commentaires]`

Grammaire identique aux autres composants -- cf.
[composant-groupe-radio.md](composant-groupe-radio.md) et
[composant-case-a-cocher.md](composant-case-a-cocher.md) :

- `[touches]` dominants corpus : `f7=135`/`8000` (zoom), `f1=129`, `shift_f6=10000`/`150`
  (notes), `ctrl_f6=10300` (aide variant)
- `[traitements]` dominant : `microbol_click=8002` (2227 occurrences) ; noms auto-generes
  `Champ_<NomChamp>_<n>_Av`/`_Ap`/`_Clic`
- `[info_bulle]` : **derniere sous-section** (comme `case_a_cocher`, contrairement a
  `groupe_radio`)

---

## Regle de persistance `obligatoire` (defaut oui)

Verifie empiriquement sur l'AGL :

| Parametre AGL "Obligatoire" | Fichier |
|-----------------------------|---------|
| oui (defaut) | attribut **absent** |
| non | `obligatoire=non` ecrit explicitement |

C'est la logique **inverse** des `attache_*` (dont le defaut est `non` et ou seuls les
`oui` sont persistes) : xwin ne persiste que les valeurs **non-defaut**. Le corpus
confirme : 725 occurrences de `obligatoire=non`, aucune de `obligatoire=oui` dans
`[param_multi]`.

Ne pas confondre avec `[param_saisie].obligatoire=oui` (rare, semantique "champ requis a
la saisie" comme sur un `champ`).

---

## Effets de bord et comportements du writer

Identiques aux autres composants (cf. [composant-case-a-cocher.md](composant-case-a-cocher.md)) :
increment de `dernier_id`, declaration `[enregistrements]` + `Public Record` si record non
reference, id jamais reutilises, `attache_*=non` non persistes, indentation atypique de
`[info_bulle].texte=`, ordre fixe des sous-blocs et attributs.

---

## Anti-patterns

1. **Oublier `[param_multi].choix=`** -- liste sans source de donnees, non fonctionnelle.
2. **Code multichoix vide** (`choix="gtfdmc.dhfi",""`) -- valide sur `case_a_cocher` mais
   jamais observe sur `multi_choix` : toujours renseigner le code.
3. **Ecrire `obligatoire=oui` dans `[param_multi]`** -- jamais emis par l'AGL (defaut) ;
   pour rendre le choix obligatoire, omettre l'attribut.
4. **Oublier `esp_si_zero=oui` dans `[param_saisie]`** a la generation -- l'AGL l'ecrit
   d'office, un masque genere sans lui diverge du writer natif.
5. **`wstyle="STD"`** laisse tel quel -- l'AGL l'ecrit a la creation mais la convention
   standard est `CHAMP_SAISI` (saisissable) / `CHAMP_NON_SAISI` / `CHAMP_AFF` +
   `saisie=non` (lecture seule), cf. regle wstyle vs saisie de
   [composant-champ.md](composant-champ.md).
6. **`id < 1000001`** en surcharge -- collision avec id standard.
7. **Generer `[reaffichage]` ou `colonnes_saisie`** -- reliques, ne pas generer.
8. **Placer `[info_bulle]` ailleurs qu'en fin de composant** -- position canonique = derniere.

---

## Template de generation

### Multi-choix saisissable lie a un multichoix du domaine

```ini
[multi_choix]
[presentation]
position=32,64
taille=9,60
noms="mon_choix"
id=1000006
wstyle="CHAMP_SAISI"
[description]
donnee=xq,ticod,xq
[param_saisie]
esp_si_zero=oui
[param_multi]
choix="gtfdmc.dhfi","TICOD_3"
notifier=oui
[touches]
f1=129
f7=135
[traitements]
microbol_click=8002
```

### Multi-choix en affichage seul

```ini
[multi_choix]
[presentation]
position=32,64
taille=9,60
id=1000007
wstyle="CHAMP_AFF"
[description]
donnee=xq,ticod,xq
saisie=non
[param_saisie]
esp_si_zero=oui
[param_multi]
choix="gtfdmc.dhfi","TICOD_3"
```
