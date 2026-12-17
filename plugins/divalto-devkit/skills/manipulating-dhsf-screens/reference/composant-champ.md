# Composant `champ` -- saisie ou affichage d'une donnee

## Contenu

- Quand utiliser (dont : un champ sans table naturelle)
- Grammaire generale
- Sous-sections detaillees
- wstyle vs saisie -- regle critique
- Distinction `[presentation].cadrage` vs `[description].cadrage`
- Triplet bouton zoom contextuel (F8)
- Cas particulier `saisie=objgraph`
- Codes touches `[touches]`
- Hooks DIVA `[traitements]`
- Anti-patterns
- Templates de generation

---

## Quand utiliser

`champ` est le composant **saisie/affichage d'une donnee** liee a un record DIVA. C'est le composant le plus dense d'un masque (~3683 occurrences sur l'echantillon des 136 masques standard).

Distinct du `obj_texte` (libelle statique sans donnee) : un `champ` est **toujours lie** a une donnee record via `[description].donnee=`.

### Un champ sans table naturelle (parametre de popup, critere de selection)

Un `champ` ne se lie qu'a un enregistrement **declare d'un dictionnaire** : la documentation
Divalto de l'editeur de masques (boite « Enregistrements ») dit que les donnees du masque sont
recherchees dans les enregistrements declares, une variable DIVA isolee ne se lie pas. Pour une
valeur qui n'appartient a aucune table -- un « nombre a generer » dans une popup, une date de
debut de periode -- **ne pas detourner un champ d'une table metier** : `<entite>.OFNO` lu
« nombre a generer » ne veut rien dire pour le lecteur suivant (issue #603).

Le dictionnaire commun `gtfdd.dhsd` porte deux enregistrements generiques, a regarder en premier :

| Enregistrement | Libelle au dictionnaire | Au standard X.13 (masques) | Champs utiles (a verifier dans le `.dhsd` cible) |
|----------------|-------------------------|----------------------------|--------------------------------------------------|
| `xq` | Jobqueue -- criteres de selection et de lancement | 17 928 liaisons, 999 masques sur 2 438 | `DatD`, `DatF`, `Choix`, `FamD`/`FamF`, `Qte1`, `Qte2` |
| `xz` | Communication zoom - programme | 28 liaisons, 16 masques | `Qte`, `Lib`, `DatD`, `Tiers`, `Depo` |

Pour retrouver une structure et ses champs dans le dictionnaire (casse du nom, champs groupes comme
la zone `Sel` de `xq`) : skill `managing-diva-dictionaries`, page `reference/dhsd-5-zones.md`,
« Retrouver une structure dans un dictionnaire ». Chaque domaine a sa copie (`ccfdd.dhsd`,
`gafdd.dhsd`... declarent aussi un `xq` / `xz`) : prendre celle du dictionnaire du masque.

**Prendre une instance dediee**, pas l'instance partagee du programme. `g3xz` est ecrit par les
zooms (332 programmes de zoom SQL du standard y affectent un champ, par exemple `G3XZ.PONG = True`) et
`g3xq` part avec le programme quand il en lance un autre (`Ping('XQ', G3XQ)`) : un parametre de
popup pose sur ces instances serait relu ou ecrase par un appel qui ne le concerne pas. Le
standard fait ainsi : `gteepce500.dhsf` lie `donnee=xz,datd,g3xz_sel` sur une instance `g3xz_sel`
declaree a cote de `g3xz`.

1. Declarer l'instance dans `[enregistrements]` : `dhsf_modify.py --action add-record` avec
   `{"fichier": "gtfdd.dhsd", "table": "xz", "alias": "<instance>"}` -- la taille est lue dans
   le dictionnaire.
2. La declarer dans le code qui lit la valeur : `Public Record "gtfdd.dhsd" xz <instance>`. Le
   lien entre le masque et le programme se fait par le **nom d'instance** ; chaque programme
   declare lui-meme l'enregistrement qu'il utilise (skill `coding-diva-advanced`,
   `reference/overwrite-pattern.md`, « Un enregistrement se declare dans le programme qui
   l'utilise »).
3. Lier l'objet : `donnee=xz,qte,<instance>`.

Si aucun champ generique n'a la nature voulue, declarer sa propre structure de travail (une
`[TABLE]` sans `[BASE]`, en memoire seulement) dans son dictionnaire : skill
`managing-diva-dictionaries`, `reference/ajout-champ-table-existante.md`.

---

## Grammaire generale

```ini
[champ]
[presentation]                ; obligatoire
position=Y,X
taille=H,L
id=N                          ; >= 1000001 en surcharge
wstyle="CHAMP_SAISI"          ; cf. wstyles ci-dessous
colonnes_saisie=20            ; optionnel -- la regle n'est PAS une simple inegalite, cf. table
[description]                 ; obligatoire -- LIAISON DATA
donnee=record,champ,instance  ; reference au .dhsd
[param_saisie]                ; quasi-obligatoire
[touches]                     ; frequent (binding touches F-keys)
[traitements]                 ; majoritaire (hooks DIVA)
[boutons]                     ; optionnel (activation contextuelle des boutons toolbar)
[aide_page]                   ; optionnel (aide F1 contextuelle)
[info_bulle]                  ; rare (tooltip)
```

Sous-sections rares ou obsoletes : `[reaffichage]` est **obsolete** (relique d'une version anterieure, ne pas generer).

---

## Sous-sections detaillees

### `[presentation]`

| Propriete | Valeur |
|-----------|--------|
| `position=Y,X` | Coordonnees en orteils |
| `taille=H,L` | Hauteur et longueur en orteils |
| `id=N` | Identifiant unique du widget. **>= 1000001 en surcharge** |
| `wstyle="<X>"` | Reference vers `fstylewpf.dhfi`. Trois valeurs dominantes : `"CHAMP_SAISI"` (saisissable, 38%), `"CHAMP_NON_SAISI"` (lecture seule avec bordure grisee, 33%), `"CHAMP_AFF"` (affichage sans bordure, 24%) |
| `colonnes_saisie=N` | **La regle generale n'est pas etablie** -- voir la section dediee plus bas. Ce qui est sur : la largeur **visible** ne se regle PAS par cette cle, mais par `taille=H,L` (et `largeur_col` en colonne de tableau). |
| `noms="<X>"` | Identifiant logique pour `XmeSetAttribut` (cf. [xmesetattribut-dynamique.md](xmesetattribut-dynamique.md)) |
| `attache_x` / `attache_lgx` | Ancrage droite / largeur variable. Mutuellement exclusifs |
| `cadrage=<X>` | `gauche`/`centre`/`droite` -- aligne la **presentation visuelle de la zone** (purement cosmetique) |

### `[description]`

| Propriete | Valeur |
|-----------|--------|
| `donnee=record,champ,instance` | **Obligatoire**. Reference au dictionnaire DIVA. Ex: `devise,dev,devise` lie le champ au record `Devise`, champ `Dev`, instance `devise`. Pour un champ multi-dimension : `donnee=record,champ,instance,indice1[,indice2]` (chaque dimension en slot positionnel separe). |
| `saisie=<X>` | `non` pour bloquer la saisie au runtime. **Independant de `wstyle`** -- voir section "wstyle vs saisie" ci-dessous. Valeur speciale `objgraph` pour les objets graphiques pilotes par code (cf. ci-dessous). |
| `format="<X>"` | Format d'affichage (alpha, numerique, date, duree, ou dynamique). 4 familles documentees dans `xwin-ecran.chm` (`L`/`M`/`R` cadrage, `0`/`9`/`*` chiffres, `JJ`/`MM`/`AAAA` dates, etc.). Reference complementaire DIVA : fonctions `Format`, `Formatd`, `Fstring`. |
| `sequence=N` | Numero unique de "point de sequence" pour repositionner la saisie via `Harmony.Retour = XMENEXT_POINT_SEQUENCE` + `Harmony.CplRetour = N`. Distinct de l'ordre de saisie (qui suit l'ordre physique des blocs dans le fichier). |
| `cadrage=<X>` | `gauche`/`droite`/`centre` -- aligne le **contenu dans le buffer** de N caracteres (affecte la chaine stockee, distribution des espaces). Equivalent aux codes `L`/`R`/`M` du `format=`. |
| `minmaj=<X>` | `majuscules` / `minuscules` / `minuscules_ss_accents` -- conversion automatique a la saisie. Cas typique : `majuscules` sur les codes SQL (alignement avec la regle MAJUSCULES SQL Server, cf. [diva-case-sensitivity.md](diva-case-sensitivity.md)). |

### `[param_saisie]`

Sous-section optionnelle, presente sur 94.5% des champs.

| Propriete | Valeur |
|-----------|--------|
| `type_date=<X>` | Format date attendu. Valeurs : `jj/mm/aaaa` (94%), `jj/mm/aaaa+hh:mm:ss` (5%), `hh:mm:ss`, `h:m`, `h:m:s`, `dmmm/aaaa` |
| `table_associee=oui` | Active la mecanique zoom F8 (couple avec `[touches].f8=<num>` et `[boutons] "zoom"`) |
| `obligatoire=oui` | Champ requis a la saisie. Halo colore visible au runtime. |
| `cache=oui` | Champ masque (saisie type mot de passe) |
| `esp_si_zero=oui` | Pour les numeriques : afficher des espaces si la valeur est zero. |
| `defaut=<X>` | Valeur par defaut a l'initialisation |

### `[touches]`

Liste de couples `(touche, code_action)`. Le code DIVA standard `A5_Saisie_Page_CaseCommun` route les codes via `Harmony.DataArret` et `Harmony.Key`. Codes courants :

| Code | Action |
|------|--------|
| `129` ou `K_F1` | A propos |
| `135` ou `8000` (`K_F7`) | Zoom generalise |
| `5997`/`5998` (`K_SF1`) | Aide contextuelle |
| `8100..8199` | Aide variant |
| **`1000..1999`** | **Plage reservee au specifique** (bouton, touche, point d'arret) -- verifier que le numero est libre dans le masque et ses sources : [bouton-toolbar-arret.md](bouton-toolbar-arret.md) |
| **`9000..9999`**, **`11000..65000`** | **Numero de zoom** (typiquement `f8=<NumZoom>`) -- le standard aiguille des arrets de ces plages vers l'ouverture d'un zoom (104 gardes, parfois sous condition) : a eviter pour un traitement |
| `10000..10099` | Appel de note |

Exemple : `f8=9047` ouvre le zoom Devise (numero 9047).

### `[traitements]`

Hooks DIVA appeles au cours du cycle de vie du champ. Propriete principale : `diva_apres="Champ_<X>_<id>_Ap"`. Le nom est convention `Champ_<NomChamp>_<id_widget>_Ap`. La procedure doit exister dans la section `[diva]` (ou `[diva_base]` du standard, cf. [dhsf-overwrite-pattern.md](dhsf-overwrite-pattern.md)).

Pour une procedure de surcharge, suivre [overwrite-pattern.md](../../coding-diva-advanced/reference/overwrite-pattern.md) -- pas de `Public/Private/Protected`, redeclaration locale des records, pattern canonique `Standard.<proc>()` d'abord.

#### Apres le `diva_apres` : ou reprend la saisie (`Harmony.Retour`)

Au retour de la procedure, Ywpf reprend la saisie au point que designe `Harmony.Retour`
(documentation Ywpf, page « Points de reprise dans la saisie du masque ») :

| `Harmony.Retour` | Reprise |
|------------------|---------|
| `XMENEXT_DEFAUT` (0, valeur par defaut) | En sequence : la saisie continue (Entree valide la page, Tab passe a la donnee suivante) |
| `XMENEXT_TRAITEMENT_AVANT` (2) | **Meme donnee**, au test de son traitement Avant : le champ est re-presente en saisie |
| `XMENEXT_RESSAISIE` (3) | **Meme donnee**, directement a l'input |
| `XMENEXT_DONNEE_SUIVANTE` (7) | Donnee suivante |
| `XMENEXT_POINT_SEQUENCE` (10) | Donnee dont le `sequence=` vaut `Harmony.CplRetour` |

Les autres valeurs (16 en tout, meme page de la documentation) et `Harmony.Cplretour` : [harmony-events.md](../../coding-diva-advanced/reference/harmony-events.md) du skill `coding-diva-advanced`.

**`XMENEXT_TRAITEMENT_AVANT` re-presente le champ, il ne valide pas.** Le standard X.13 l'emploie
surtout pour refuser une valeur (6 013 affectations, dont 5 047 dans un traitement Apres, toutes
sous condition) : le champ est ressaisi. Pose apres un traitement **reussi**, il re-presente le meme champ (#580).
Valeur acceptee : **ne rien positionner**.

```diva
Procedure Champ_<NomChamp>_<id_widget>_Ap
BeginP
    if <controle en echec>
        MessageBox(Translate("<message>"), Translate("Erreur"), MB_ICONSTOP + MB_OK)
        Harmony.Retour = XMENEXT_TRAITEMENT_AVANT   ; refus : le champ est ressaisi
        PReturn
    endif
    <traitement de la valeur>
    ; valeur acceptee : Harmony.Retour n'est pas positionne, la saisie continue
EndP
```

### `[boutons]`

Liste de `wnom_sel` (lowercase) matchant les boutons de toolbar definis dans `[ressources] > [toolbar] > [item] > [param_bouton]`. Quand le focus arrive sur le champ, ces boutons s'activent contextuellement.

Distribution corpus : `"zoom"` est dominant (98%). Voir aussi "Triplet bouton zoom contextuel" ci-dessous.

### `[aide_page]`

Aide F1 contextuelle. Propriete `aide=N` (numero d'aide) + `fichier="<X>FAIDE"` (un fichier ISAM d'aide par domaine : `GTFAIDE`, `CCFAIDE`, etc.).

### `[info_bulle]`

Tooltip au survol souris. Propriete `texte="<X>"`. Pas besoin de `noms=`.

---

## wstyle vs saisie -- regle critique

**`wstyle` est purement visuel. `saisie` est ce qui bloque vraiment la saisie au runtime.** Les deux sont **independants** et doivent etre combines correctement :

| Combinaison | Aspect visuel | Comportement runtime | Cas d'usage |
|-------------|---------------|---------------------|-------------|
| `wstyle="CHAMP_SAISI"` (defaut) | Saisissable (bordure visible) | Saisie possible | Champ classique de saisie |
| `wstyle="CHAMP_NON_SAISI"` + `saisie=non` | Bordure grisee visible | Saisie bloquee | Champ lecture seule dans un groupe de saisissables (hierarchie visuelle preservee) |
| `wstyle="CHAMP_AFF"` + `saisie=non` | **Sans** bordure | Saisie bloquee | Champ d'affichage pur (typique : champs audit `UserCr`, `UserMo`) |
| `wstyle="CHAMP_AFF"` **SANS** `saisie=non` | Sans bordure | **Saisie POSSIBLE** -- ANTI-PATTERN | Bug : le champ apparait grise mais reste cliquable et saisissable |

Pour un champ lecture seule, **toujours combiner les deux** : `wstyle` (cosmetique) + `saisie=non` (comportement).

**Distinction `CHAMP_NON_SAISI` vs `CHAMP_AFF`** : tous deux lecture seule, mais avec rendus differents. `CHAMP_NON_SAISI` garde une bordure grisee (utile dans un groupe de champs saisissables pour la coherence visuelle). `CHAMP_AFF` n'a aucune bordure (utile pour les champs audit purs).

### Verrou de masque ou regle conditionnelle

`saisie=non` et `obligatoire=oui` valent pour **toutes** les fiches que montre le masque. Avant
d'en poser un pour garantir une regle (« une ligne par numero, donc quantite 1 », « le numero est
toujours saisi »), verifier que la regle vaut pour toutes les lignes de la table -- y compris
celles d'un mode ou d'un type de ligne qui n'existe pas encore. Si elle depend d'un champ de la
fiche (type de ligne, mode de gestion, parametre), la porter la ou ce champ est connu :

| Besoin | Forme conditionnelle |
|--------|----------------------|
| Champ obligatoire pour une partie des fiches | Le test dans l'objet metier (`FieldIsMandatory = true` sous un `if`, comme le standard l'ecrit dans `Get_<E>_FieldProperties`, ou le controle du champ) -- applique a l'ecran seulement si le zoom appelle le controle global de l'objet metier (`Check_<E>`) ; le halo par `XmeSetAttribut("<objet>", AN_HALO_CHAMP_OBLIGATOIRE, TRUE)`, qui ne fait que l'afficher. L'audit `audit_champs_obligatoires.py` signale un tel champ a part, a verifier : un halo conditionnel a pu etre oublie |
| Champ non saisissable pour une partie des fiches | `XmeSetAttribut("<objet>", AN_VISIBILITE, AV_GRISE)` : un objet dont la visibilite n'est pas `AV_VISIBLE` n'est plus saisissable |
| Valeur imposee | Imposee par le controle de l'objet metier, sous la condition, plutot qu'une seule fois a la creation |

`obligatoire=oui` ne peut pas etre leve par programme : `AN_HALO_CHAMP_OBLIGATOIRE` n'efface pas
son halo (documentation Divalto, page « XmeSetAttribut » ; detail dans
[xmesetattribut-dynamique.md](xmesetattribut-dynamique.md)).

---

## Distinction `[presentation].cadrage` vs `[description].cadrage`

Les deux proprietes operent a **niveaux differents** -- ne pas les confondre :

| Propriete | Niveau | Effet |
|-----------|--------|-------|
| `[presentation].cadrage` | **PRESENTATION VISUELLE** (zone graphique) | Aligne le rendu visuel dans la boite -- purement cosmetique, n'affecte pas la donnee stockee. |
| `[description].cadrage` | **DONNEE / BUFFER** | Positionne le contenu dans les N caracteres de la donnee. Affecte la chaine stockee, distribution des espaces de remplissage. |

**Exemple canonique** : champ "Code devise" 4 caracteres avec valeur `"1"` :

- `[description].cadrage=gauche` -> stocke `"1   "` (3 espaces a droite materialises)
- `[description].cadrage=droite` -> stocke `"   1"` (3 espaces a gauche)

`[description].cadrage` fait le meme travail que les codes alpha du `[description].format` (`L`=gauche, `R`=droite, `M`=centre). Coexistence techniquement possible mais convention : utiliser l'un OU l'autre, pas les deux.

---

## Triplet bouton zoom contextuel (F8)

Pour declencher un zoom contextuel sur un champ avec le bouton loupe affichable :

1. `[param_saisie].table_associee=oui` -- active la mecanique zoom
2. `[touches].f8=<NumZoom>` -- numero de zoom a appeler (typiquement >= 9000)
3. `[boutons]` contient `"zoom"` -- affiche le bouton loupe contextuellement (matche le `wnom_sel="zoom"` de la toolbar du masque)

Sans ce triplet, le bouton apparait mais ne fonctionne pas (ou inversement).

---

## Cas particulier `saisie=objgraph`

Variante du champ avec `[description].saisie=objgraph` -- sert a afficher un **objet graphique pilote programmatiquement par le code DIVA** (typique : barre de progression, jauge, indicateur visuel). Cas rare (0.08% du corpus standard).

Caracteristiques distinctives vs champ classique :

| Aspect | Champ classique | Champ `saisie=objgraph` |
|--------|-----------------|--------------------------|
| Saisie utilisateur | Oui | **Non** |
| Hooks DIVA | Frequents | **Aucun** (pas de `diva_avant`/`diva_apres`) |
| `[description].sequence` | Possible | **Aucun** |
| Rendu visuel | Widget WPF natif | **Genere par code DIVA** -- chaine de directives a balises affectee a `G7.Chemin` |

Pilotage par code DIVA : assignation a la variable `G7.Chemin` avec syntaxe a balises. Exemple observe :

```diva
G7.Chemin = "<hog>"
if couleur <> " "  | G7.Chemin &= "<c>" & couleur            | endif
if taille  <> " "  | G7.Chemin &= "<e>" & tostring(taille)    | endif
G7.Chemin &= "<bafv>" & tostring(showProgress)
if maxi    <> " "  | G7.Chemin &= "<max>" & tostring(maxi)    | endif
G7.Chemin &= "<b>" & tostring(valeur) & ";0"
```

Balises identifiees : `<hog>` (init), `<c>` (couleur), `<e>` (taille), `<bafv>` (mode affichage progression), `<max>` (max), `<b>` (valeur courante). Documentation complete : a chercher dans `xwin-ecran.chm` section "Affichage des objets" ou "Affichage des valeurs des barres".

---

## Ordre de saisie -- l'ordre des blocs, pas les `id=`

L'ordre dans lequel la tabulation parcourt les champs d'une page est **l'ordre de
declaration des blocs `[champ]` dans le fichier**. Trois consequences qu'on ne devine pas :

- **`id=` n'y joue aucun role.** Permuter deux `id=` ne change pas l'ordre de saisie.
  L'identifiant sert au code DIVA et a la surcharge, pas au parcours.
- **`sequence=N` est autre chose** : un point de repositionnement pour
  `Harmony.Retour = XMENEXT_POINT_SEQUENCE`, pas un rang dans la sequence.
- **Un champ `saisie=non` est hors sequence** : il est saute, mais il reste a sa place
  dans le fichier. Le reordonner n'a aucun effet ; le deplacer non plus.

Donc **un champ correctement place visuellement peut etre parcouru en dernier** si son
bloc est declare en dernier. Le defaut est silencieux -- rien ne le signale, ni a la
compilation ni au lint -- et il se voit en production, quand un operateur tabule de la
ligne 1 a la ligne 5 puis revient a la ligne 3.

> **Piege d'outillage** : `dhsf_modify.py --action add-field` insere toujours le bloc **en
> fin de page**. Tant que `y_pos` est omis, le champ est calcule en bas de page et l'ordre
> reste sain. **Des que `y_pos` est force** pour intercaler un champ, le bloc reste en
> derniere position : il faut le deplacer a la main apres coup.

> **Et si vous reordonnez** : laissez les `[groupbox]` ou ils sont. Un groupbox doit etre
> declare **avant** les composants qu'il englobe (cf. [composant-groupbox.md](composant-groupbox.md)) --
> l'ordre physique porte ici deux effets differents, le z-order et la tabulation. Un tri
> naif par `position=` casse le rendu.

**Non mesure** : quels widgets autres que `[champ]` entrent dans la sequence.
`[case_a_cocher]`, `[bouton_radio]`, `[champ_tableau]` et `[rich_edit]` n'ont pas ete
observes sur ce point.

## `colonnes_saisie` -- ce qui est mesure, et ce qui ne l'est pas

**Il n'y a pas de regle generale etablie.** Deux faits, et aucun ne se reduit a
une inegalite :

| Fait | Etabli par |
|---|---|
| Un `colonnes_saisie` **superieur** a la longueur du champ compile sans erreur | essai dirige : dictionnaire ramene a 250, valeur laissee a 600 |
| Le standard livre **4 594 champs** ou il est **inferieur** a la longueur, dans **1 021 masques sur 2 024** | mesure sur les 2 438 masques du pack X.13, 33 223 couples masque -> dictionnaire resolus |

Le second interdit de tenir un `colonnes_saisie` inferieur a la longueur pour une
erreur de compilation en general : ces masques sont livres, donc ils compilent. Deux
cas ont ete verifies a la main de bout en bout, dont un masque ordinaire
(`wstyle="CHAMP_SAISI"`) : `colonnes_saisie=8` sur un champ `Chemin` de **256** octets.

**Consigne pratique.** Ne pas regler `colonnes_saisie` sur la largeur voulue a
l'ecran : c'est `taille=` qui la regle. Ne pas ecrire de controle automatique sur
cette cle -- il crierait sur 1 021 masques Divalto.

### La longueur, ce n'est pas toujours des octets

Sur les natures **temporelles**, `colonnes_saisie` suit la **largeur formatee**,
jamais la taille en octets. Mesure sur le meme corpus :

| Nature | Octets | `colonnes_saisie` dominant | Part |
|---|---|---|---|
| `D8` | 8 | **10** (`jj/mm/aaaa`) | 95,6 % |
| `DH` | 14 | **19** | 95,2 % |
| `H6` | 6 | **8** | 97,6 % |
| `DM` | 6 | **7** | 100 % |

Sur les 1 928 champs de nature `D<n>`, **0,8 %** seulement ont `colonnes_saisie`
egal aux octets. Comparer aux octets sur ces natures est donc un contresens.
## Anti-patterns

1. **Oublier `[description].donnee`** -- champ sans liaison data, non fonctionnel.
2. **`wstyle="STD"`** au lieu d'un `"CHAMP_*"` -- rendu incoherent (style libelle sur un champ).
3. **`format="JJ/MM/AAAA"`** sur un champ non-date -- format inadapte.
4. **`id < 1000001`** sur un nouveau champ en surcharge -- collision avec id standard. Pour modifier un champ standard, editer en place.
5. **Mismatch `diva_apres=` et procedure DIVA** -- la procedure doit exister dans `[diva]` ou `[diva_base]` avec la bonne signature.
6. **Plafonner `colonnes_saisie` sur la largeur voulue a l'ecran** -- c'est `taille=` qui regle la largeur, jamais cette cle (section `colonnes_saisie` ci-dessus).
7. **Confondre `[description].cadrage` (buffer) et `[presentation].cadrage` (visuel)** -- meme attribut, niveaux distincts.
8. **Confondre `sequence` et l'ordre de saisie** -- `sequence` est un identifiant pour code DIVA (`XMENEXT_POINT_SEQUENCE`), l'ordre de saisie est gere par l'ordre PHYSIQUE des blocs.
9. **Combiner `attache_x=oui` ET `attache_lgx=oui`** (idem Y) -- exclusivite mutuelle.
10. **Generer `[reaffichage]`** -- OBSOLETE.
11. **`[boutons] "zoom"` sans le triplet complet** (`table_associee=oui` + `f8=<num>`) -- bouton loupe affiche mais non fonctionnel.
12. **`wstyle="CHAMP_AFF"` SANS `saisie=non`** -- le champ apparait grise mais reste saisissable au runtime (cf. section "wstyle vs saisie").
13. **Reference `[boutons] "<X>"`** ou `<X>` n'existe pas dans les toolbars du masque -- bouton orphelin.
14. **`XmeSetAttribut("<X>", ...)`** sans `noms=` correspondant -- appel silencieux ignore.
15. **`Harmony.Retour = XMENEXT_TRAITEMENT_AVANT` apres un `diva_apres` reussi** -- re-presente le meme champ au lieu de continuer. Valeur acceptee : ne rien positionner (section `[traitements]`).

---

## Templates de generation

### Champ saisissable minimal lie a un U-container

```ini
[champ]
[presentation]
position=120,30
taille=9,80
id=1000003
wstyle="CHAMP_SAISI"
colonnes_saisie=20
[description]
donnee=devise,udev_moncode,devise
```

### Champ avec zoom F8 + bouton zoom contextuel + hook DIVA + aide F1

```ini
[champ]
[presentation]
position=120,30
taille=9,80
id=1000003
wstyle="CHAMP_SAISI"
colonnes_saisie=8
[description]
donnee=devise,udev_pays,devise
[param_saisie]
table_associee=oui                ; <-- 1
obligatoire=oui
[touches]
f1=129
f7=135
f8=9053                           ; <-- 2 (zoom Pays)
[traitements]
diva_apres="Champ_UDev_Pays_1_Ap"
[aide_page]
aide=12345
fichier="gtfaide"
[boutons]
"zoom"                            ; <-- 3 (bouton loupe contextuel)
```

### Champ d'affichage pur (lecture seule, audit)

```ini
[champ]
[presentation]
position=120,30
taille=9,80
id=1000003
wstyle="CHAMP_AFF"                ; aspect "champ d'affichage" (sans bordure)
[description]
donnee=devise,usercr,devise
saisie=non                         ; <-- BLOQUE la saisie au runtime (independant de wstyle)
```

### Champ pilote dynamiquement (visibilite via XmeSetAttribut)

```ini
[champ]
[presentation]
position=120,30
taille=9,80
noms="form_admin"                  ; <-- cle pour XmeSetAttribut
id=1000003
wstyle="CHAMP_SAISI"
[description]
donnee=devise,udev_admincode,devise
```

```diva
; Cote code DIVA dans [diva] :
if user_is_admin = 'O'
    XmeSetAttribut("form_admin", AN_VISIBILITE, AV_VISIBLE)
else
    XmeSetAttribut("form_admin", AN_VISIBILITE, AV_CACHE)
endif
```

Voir [xmesetattribut-dynamique.md](xmesetattribut-dynamique.md) pour le pilotage dynamique complet.
