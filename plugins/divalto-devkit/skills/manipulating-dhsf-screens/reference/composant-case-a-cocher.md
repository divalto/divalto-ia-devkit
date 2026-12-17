# Composant `case_a_cocher` -- case a cocher (choix binaire)

> Grammaire relevee dans l'editeur xwin 7.0 : une propriete modifiee a la fois, fichier
> compare avant / apres. Ce qui vient de l'editeur n'est **pas reverifie ici** : le
> workspace n'a pas l'editeur. Frequences mesurees sur les masques du pack standard
> X.13 sp223c (2443 `.dhsf`) : 6866 `[case_a_cocher]` dans 1193 masques. Releve date dans
> [mesures-corpus.json](mesures-corpus.json).

## Contenu

- Quand utiliser
- Grammaire generale
- Ordre canonique des sous-blocs
- Sous-sections detaillees
- Effets de bord a la creation
- Comportements du writer xwin
- Anti-patterns
- Template de generation

---

## Quand utiliser

`case_a_cocher` est le composant **choix binaire** (coche / non coche) lie a un champ du
dictionnaire. Troisieme composant le plus frequent du corpus standard apres `champ` et
`obj_texte`.

Contrairement au `radio_bouton` (qui n'existe qu'imbrique dans un
[groupe_radio](composant-groupe-radio.md) et delegue la liaison donnee au groupe), la case
a cocher est **autonome** : elle porte sa propre `[description].donnee=` et son couple de
valeurs coche/non-coche.

---

## Grammaire generale

```ini
[case_a_cocher]
[presentation]                ; obligatoire
position=Y,X
taille=H,L                    ; typique 9,74 a 9,150
id=N                          ; >= 1000001 en surcharge
wstyle="STD"
[description]                 ; obligatoire -- LIAISON DATA
donnee=record,champ,instance  ; reference au .dhsd
[param_case]                  ; obligatoire
texte="<libelle>"
cadrage=droite
valeur="<coche>","<non coche>"
[aide_page]                   ; frequent (34% du corpus)
[touches]                     ; majoritaire (86% du corpus)
[traitements]                 ; majoritaire (58% du corpus)
[boutons]                     ; rare
[info_bulle]                  ; optionnel (tooltip) -- EN DERNIER (cf. ordre canonique)
```

Sous-section obsolete : `[reaffichage]` (3 reliques corpus, ne pas generer).

---

## Ordre canonique des sous-blocs

1. `[presentation]`
2. `[description]`
3. `[param_case]`
4. `[aide_page]`
5. `[touches]`
6. `[traitements]`
7. `[boutons]`
8. `[info_bulle]` (toujours en dernier)
9. `[commentaires]`

**Attention, asymetrie avec `groupe_radio`** : sur une case a cocher, `[info_bulle]` est
ecrite **en fin de composant** (verifie sur les 443 occurrences corpus), alors que sur un
`groupe_radio` elle est ecrite juste apres `[description]`. La position de `[info_bulle]`
n'est donc **pas homogene entre composants** -- le parseur doit l'accepter partout.

---

## Sous-sections detaillees

### `[presentation]`

Ordre d'ecriture des attributs : `position`, `taille`, `noms`, `attache_x`, `attache_y`,
`attache_lgx`, `attache_lgy`, `id`, `wstyle`.

| Propriete | Valeur |
|-----------|--------|
| `position=Y,X` | Coordonnees en orteils |
| `taille=H,L` | Hauteur et longueur en orteils. Hauteur canonique 9 |
| `noms="<X>"` | Identifiant logique pour `XmeSetAttribut` (30% du corpus) |
| `attache_x` / `attache_y` / `attache_lgx` / `attache_lgy` | Ancrages (cf. [composant-groupe-radio.md](composant-groupe-radio.md)) : seuls les `oui` sont persistes, absence = `non` |
| `id=N` | Identifiant unique du widget. **>= 1000001 en surcharge** |
| `wstyle="<X>"` | Distribution corpus : `"STD"` 82%, `"CHAMP_SAISI"` 13%, `"CHAMP_NON_SAISI"` 4% |
| `wnom_couleur="<X>"` | Tres rare (2 occurrences : `"TRANS"`, `"WHITE"`). Couleur de fond via feuille de style |

### `[description]`

| Propriete | Valeur |
|-----------|--------|
| `donnee=record,champ,instance[,indice1[,indice2]]` | **Obligatoire**. La case porte sa propre liaison (contrairement au radio). Pattern standard dominant : `donnee=xq,choix,g3xq,<n>` (tableau `Choix` des ecrans de traitement) |
| `sequence=N` | Point de sequence (`XMENEXT_POINT_SEQUENCE`), cf. [composant-champ.md](composant-champ.md) |
| `minmaj=majuscules` | Conversion a la saisie (43% du corpus, seule valeur observee) |
| `saisie=non` | Bloque la case au runtime (lecture seule). Correspond au parametre AGL "Saisie" positionne a **"Affichage"** |

Ordre d'ecriture observe (aucun contre-exemple corpus) : `donnee`, `sequence`, `minmaj`,
`saisie`.

### `[param_case]`

Ordre d'ecriture : `texte`, `cadrage`, `valeur`, `choix`, `notifier`.

| Propriete | Valeur |
|-----------|--------|
| `texte="<X>"` | Libelle de la case (95% du corpus ; optionnel, ex. case dans un tableau) |
| `cadrage=droite` | Texte a **droite** de la puce (defaut a la creation, ecrit explicitement -- 92% du corpus). **Attribut absent = texte a gauche** (AGL "Texte a gauche du bouton" = oui) |
| `valeur="<coche>","<non coche>"` | **Obligatoire, DEUX valeurs quotees** : la premiere est affectee au champ lie quand la case est **cochee**, la seconde quand elle est **decochee**. Dominant corpus : `"2","1"` (96.5% -- convention Divalto 2=oui/1=non), aussi `"X"," "` et `"1","0"` |
| `choix="<fichier>","<code>"` | Liaison a une table **multichoix** du domaine (`gtfdmc.dhfi`, `ppfdmc.dhfi`...). Present sur 41% du corpus, tres souvent avec un code vide (`"gtfdmc.dhfi",""`) |
| `notifier=oui` | Notification du code DIVA au changement d'etat (19% du corpus ; typiquement couple aux hooks `[traitements]`) |

### `[aide_page]`, `[touches]`, `[traitements]`, `[boutons]`, `[commentaires]`

Grammaire identique a celle du `groupe_radio` -- cf.
[composant-groupe-radio.md](composant-groupe-radio.md) :

- `[aide_page]` : `aide=N` + `fichier="<X>FAIDE"`
- `[touches]` : `fN` / `f9w` / `f10w` / `shift_` / `ctrl_` / `shift_ctrl_` / `ctrl_<lettre>`
  / `insert`. Dominants corpus sur la case : `f7=135` ou `8000` (zoom), `f1=129`,
  `shift_f6=10000`/`150` (notes), `ctrl_f6=10300` (aide variant)
- `[traitements]` : `microbol_avant/apres/click`, `diva_avant/apres/click`. Noms
  auto-generes `Champ_<NomChamp>_<n>_Av`/`_Ap`/`_Clic` (squelette cree dans `[diva]`,
  maintenu en ordre alphabetique). Dominant corpus : `microbol_click=8002` (3295
  occurrences)
- `[boutons]` : noms de boutons toolbar quotes (20 occurrences corpus)

### `[info_bulle]`

Tooltip au survol (6% du corpus). Propriete `texte="<X>"`, ecrite avec l'indentation du
header (meme piege que sur `groupe_radio`). Position : **derniere sous-section** du
composant.

---

## Effets de bord a la creation

Identiques au `groupe_radio` : increment de `[masque].dernier_id`, declaration du
dictionnaire dans `[enregistrements]` et `Public Record` dans `[diva]` si le record
n'est pas deja reference.

**Suppression d'un composant** : les id consommes ne sont **pas reutilises**
(`dernier_id` ne redescend jamais) ; la declaration `[enregistrements]` et le
`Public Record` restent en place meme si plus aucun composant ne reference le record.

---

## Comportements du writer xwin

1. **`attache_*=non` non persistes** : absence = `non`, ne jamais generer.
2. **Indentation atypique de `[info_bulle].texte=`** : alignee sur le header.
3. **`[info_bulle]` en fin de composant** (difference avec `groupe_radio`).
4. **Ordre fixe** des sous-blocs et attributs, independant de l'ordre de saisie AGL.
5. **Id jamais reutilises** apres suppression d'un composant.

---

## Anti-patterns

1. **Oublier `[description].donnee`** -- case sans liaison data, non fonctionnelle.
2. **Une seule valeur dans `valeur=`** -- il en faut DEUX (coche, non coche), chacune
   quotee.
3. **Inverser le couple** -- la premiere valeur est celle du **coche**. Convention
   standard : `valeur="2","1"`.
4. **`id < 1000001`** sur une nouvelle case en surcharge -- collision avec id standard.
5. **Generer des `attache_*=non`** -- le writer natif ne les persiste pas.
6. **Generer `[reaffichage]`** -- OBSOLETE.
7. **Placer `[info_bulle]` avant `[param_case]`** (copie du pattern `groupe_radio`) --
   sur une case, elle se place en dernier.
8. **Ecrire `cadrage=gauche`** -- valeur jamais emise par l'AGL ; pour un texte a gauche,
   omettre l'attribut.
9. **`wstyle="CHAMP_AFF"` ou `"STD"` avec l'intention de bloquer la saisie** -- c'est
   `[description].saisie=non` qui bloque reellement (cf. regle wstyle vs saisie de
   [composant-champ.md](composant-champ.md)).

---

## Template de generation

### Case a cocher standard liee au tableau Choix, avec notification

```ini
[case_a_cocher]
[presentation]
position=48,55
taille=9,82
noms="ma_case"
id=1000005
wstyle="STD"
[description]
donnee=xq,choix,xq,1
[param_case]
texte="Imprimer les notes"
cadrage=droite
valeur="2","1"
notifier=oui
[touches]
f1=129
f7=135
[traitements]
microbol_click=8002
```
