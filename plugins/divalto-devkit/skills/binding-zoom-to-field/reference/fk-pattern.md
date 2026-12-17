# Pattern FK / controle d'existence -- Fragment de reference

> Pattern FK / zoom : le digest livré avec ce skill -- le strict minimum pour l'appliquer. Le mapping des cibles y est résumé, pas exhaustif ; la taxonomie des suffixes est celle du skill `managing-diva-dictionaries` (section 4).

## Sommaire

- Variantes A et B (quand utiliser quoi)
1. Pattern A -- 3 couches (FK structurelle dans l'objet metier)
2. Cardinalite 1:1 (la seule supportee en V1)
3. Mapping cible -> module (les cibles les plus courantes)
4. Taxonomie des suffixes predicteurs
5. Naming des callbacks
6. Liens anti-patterns et regles linter
7. Repartition entre skills (`FK-01` a `FK-05`)
- Pattern B -- Controle d'existence en surcharge de masque

## Variantes A et B -- quand utiliser quoi

Deux facons de garantir qu'un champ pointe vers une valeur valide d'une table cible :

| | **A -- FK structurelle (objet metier)** | **B -- Controle d'existence (surcharge masque)** |
|--|------------------------------------------|---------------------------------------------------|
| **Ou** | objet metier `.dhsp` (+ masque) | **surcharge de masque `.dhsf`** (`[diva]`) seule |
| **Quoi** | `Module Check` + `Check_<SRC>_Field_<CHAMP>` + **zoom de saisie** (`f8`) | `Module 'GTTMCHKT0xx.dhop'` + `Find_T0xx(champ)` en `diva_apres` |
| **Quand** | entite **qu'on possede** : binding reutilisable + selecteur pour l'utilisateur | **valider un code saisi sur un ecran existant**, sans toucher l'objet metier |
| **Retour** | capture (la procedure `Check_` exploite le code retour) | **bare** : `Find_T0xx` auto-affiche l'erreur standard, pas de check (capture possible si gestion custom) |

Sections 1 a 6 ci-dessous = **pattern A**. Le **pattern B** est decrit en fin de fragment.

## 1. Pattern A -- 3 couches (FK structurelle dans l'objet metier)

Une foreign key "par zoom standard" se declare via 3 couches solidaires :

| Couche | Fichier | Contenu |
|--------|---------|---------|
| **Module Check** | `.dhsp` (objet metier) | `Module` de controle de la cible (section 3) + `Check_<SRC>_Field_<CHAMP>` + `Check_<SRC>_Field_<CHAMP>_Lib` |
| **Masque structurel** | `.dhsf` section `[champ]` | `[param_saisie] table_associee=oui` + `[touches] f8=<numero_zoom>` + `[traitements] diva_apres="Champ_<CHAMP>_<id>_Ap"` + `[boutons] "zoom"` |
| **Masque callback** | `.dhsf` section `[diva]` | procedure `Champ_<CHAMP>_<id>_Ap` qui appelle `Check_<SRC>_Field_<CHAMP>_Lib` |

Les 3 couches doivent exister ensemble. Une couche orpheline = bug silencieux (zoom non declenche, ou symbole non resolu a la compilation).

## 2. Cardinalite 1:1 (V1)

Un champ source pointe vers une cle unique dans une table cible. 1 455 cas sur 2 408 procedures `Check_*_Field_*` dans X.13 (60 %).

Format CLI : `--fk <CHAMP>:<TARGET>[:<ZOOM>]`.
Ex : `--fk RacPays:T013:9053` (champ RacPays -> table pays T013 via zoom 9053).

Cardinalites **non supportees** par le script :
- **Composee** : N champs -> 1 cle composee. 318 cas X.13.
- **Filtre borne** : 2 champs d/f -> meme cible (plage). 982 paires X.13.
- **Polymorphique** : 1 champ -> N cibles via `Zoom_Call(C_ZOOM_*)` dynamique. 610 cas X.13.

## 3. Mapping cible -> module (les cibles les plus courantes)

345 cibles distinctes appelees par `Find_<X>` dans les procedures `Check_*_Field_*` du pack X.13 p223a (mesure du 2026-11-01), dont 158 ont un module `gttmchk<x>`. Les plus courantes :

| Cible | Module Check | Domaine |
|-------|--------------|---------|
| `T013` | `Gttmchkt013.dhop` | Pays |
| `T007` | `Gttmchkt007.dhop` | Devises |
| `T017` | `Gttmchkt017.dhop` | Depots |
| `T014` | `Gttmchkt014.dhop` | Libelle code tarif |
| `T027` | `Gttmchkt027.dhop` | Grille transporteur |

`Gttmchk<cible-en-minuscules>.dhop` est le nom le plus frequent, pas une regle. Mesure sur le pack X.13 p223a (2026-11-01) : 1 264 modules de controle `<ff>tmchk<x>.dhsp`, en 17 familles (`gt`, `a5`, `pp`, `cc`, `ga`, `wm`, `rc`...) ; 1 195 cibles y ont leur `Find_<X>` publique, dont 412 dans un `gttmchk<x>` -- les autres dans `cctmchk<cible>.dhop` (comptabilite), `pvtmchkpar.dhop` (caisse), `rctmchk<x>`, etc. Le module d'une cible se lit donc dans les sources : c'est le fichier `<ff>tmchk<cible>.dhsp` (`<ff>` : deux caracteres) qui definit `Find_<CIBLE>` en public.

Les fonctions du module cible qu'appelle le pattern : `Find_<CIBLE>` (dans `Check_<SRC>_Field_<CHAMP>`) et `Get_<CIBLE>_Lib` (dans `Check_<SRC>_Field_<CHAMP>_Lib`). Toutes les cibles n'ont pas de fonction de libelle (`T027` et `T057` n'en ont pas) : la verifier dans le source du module. Le mapping complet de ces cibles n'est pas livre ; les plus courantes sont en section 3.

Les generateurs (`scripts/dhsp_add_fk.py`, et `--fk` de `generating-objet-metier`) le signalent : sans fonction de libelle, la procedure `_Lib` laisse le libelle a blanc ; sans `Find_<CIBLE>`, la procedure `Check_` rend 0 sans controler l'existence. Un `Find_<CIBLE>` qui attend plus d'un parametre (`C5`, `T057`, ...) est genere avec la seule cle, et signale : a completer avant compilation.

Les deux generateurs lisent le module dans les dossiers `--search-dir` (obligatoire avec `--fk`, repetable : les sources du standard du client, plus celles du specifique si la cible est une entite du partenaire) -- la fonction de libelle et les parametres de `Find_<CIBLE>` aussi ; l'appel ne passe `context=true` que si la signature lue de `Find_<CIBLE>` porte un parametre `context` (18 des 1 195 `Find_<X>` publiques du pack X.13 p223a n'en ont pas). Un meme nom de module dans deux dossiers : seule la copie du premier dossier est lue -- donner les dossiers dans l'ordre de l'implicite. Entre deux modules de noms differents, celui qui definit `Find_<CIBLE>` l'emporte. Si aucun module ne porte la cible dans les dossiers lus (`C6`, `C7`, `C9` au pack X.13 p223a, ou une faute de frappe) : ni `Module` ni appel -- un `Module` absent arrete la compilation --, `Check_` rend 0, libelle a blanc, et un avertissement nomme la cible et les dossiers lus.

## 4. Taxonomie des suffixes predicteurs

Le suffixe d'un champ annonce souvent sa cible FK (`RacPays` -> T013, zoom 9053). La table qui fait
reference est celle du skill `managing-diva-dictionaries` : `scripts/suggest_nature.py --name <champ>`
rend la cible, le zoom quand le standard n'en a qu'un pour elle, le module de controle et la fiabilite
mesuree ; sa page `reference/taxonomie-suffixes.md` en donne un extrait. Ces valeurs ne sont pas
recopiees ici.

Usage : lors de la detection automatique FK (ex: etape CP1bis de `creating-diva-entity`), scanner les suffixes des champs metier pressentis et proposer au developpeur les FK candidates. **Toujours valider** avec le developpeur -- la fiabilite n'est pas 100 %.

## 5. Naming des callbacks `Champ_<CHAMP>_<id>_Ap`

Dans `[diva]` du masque, chaque callback FK est nomme :

```
Champ_<nom_champ_lower>_<id>_Ap
```

Ou `<id>` est un **compteur sequentiel global** alloue parmi les procedures `Champ_*_Ap` du fichier (pas l'id widget DOM). 17 740 procedures `Champ_*_Ap` recensees dans les masques X.13.

Corps type :

```diva
Procedure Champ_RacPays_1_Ap()
  Check_RACECHIEN_Field_RacPays_Lib(ent.RacPays)
EndP
```

## 6. Liens anti-patterns linter

| Anti-pattern | Cible | Automatise ? |
|--------------|-------|--------------|
| **Z14** | Champ avec suffixe FK predicteur mais aucune procedure `Check_<SRC>_Field_<Champ>` | Partiellement (suffixes catalogues) |
| **Z15** | Procedure `Check_<SRC>_Field_<Champ>` qui appelle un `Find_<CIBLE>` qu'aucun module declare ne definit : l'appel ne compile pas (Mot inconnu). Muet si `Find_<CIBLE>` est definie dans le fichier ou dans un fichier qu'il inclut ; si un module declare se nomme `<ff>tmchk<cible>` et que sa source est introuvable (il est cru sur son nom ; si sa source est lue, elle doit definir la fonction) ; ou si la source d'un module declare (lue par `--search-dir`) definit `Find_<CIBLE>` en public. Source d'un autre module ou fichier inclus introuvable : `non_verifie`. `Find_C6` (aucun module ne le definit) : constat | Oui (regex + cross-file) |

Le skill `linting-diva-code` implemente ces regles (FK-05).

## Pattern B -- Controle d'existence en surcharge de masque

Variante **legere** : verifier qu'un code saisi existe dans une table standard
`T0xx`, **sans creer de FK dans l'objet metier ni de zoom de saisie**. Tout se passe
dans la **surcharge de masque** (`.dhsf`).

### Recette

1. Dans la section `[diva]` de la surcharge : importer le module de controle
   `Module 'GTTMCHKT0xx.dhop'` (T0xx = table cible ; ex. `T013` = pays).
2. Sur le champ a controler, declarer un handler `diva_apres="Champ_<Champ>_<id>_Ap"`.
3. Dans ce handler, appeler **directement** `Find_T0xx(<champ>)` si le champ est non vide.

```diva
Procedure Champ_PayD_1_Ap()
  if g3xq.PayD <> ' '
    Find_T013(g3xq.PayD)
  endif
EndP
```

### Points cles

- **`Find_T0xx` affiche automatiquement l'erreur standard Harmony** si le code n'existe
  pas -> **pas besoin de checker le retour** (style « bare », le plus simple). Capturer
  le retour reste possible si l'on veut une gestion d'erreur custom.
- **Generalisable a toute table `T0xx`** : `Module 'GTTMCHKT0xx.dhop'` + `Find_T0xx(champ)`.
- **Champs en fourchette** (d/f, ex. `PayD`/`PayF`) : appeler `Find_T0xx` **avant** le
  controle de fourchette.

### Ancrage corpus (X.13)

Pattern tres repandu : **546** masques importent un `Module GTTMCHKT0xx`, **355**
appellent `Find_T0xx` (1389 appels, dont **499 en style « bare »**). Cibles frequentes :
`T019`, `T007`, `T037`, `T023`, `T017`... Exemples standard : `gree001.dhsf` (formulaire
filtre), `a5em000.dhsf` (formulaire saisie).

### Ou se fait l'edition du `.dhsf` ?

Ce fragment documente le **pattern**. La **manipulation** de la surcharge de masque
(`[diva]`, `diva_apres`) releve du skill **`manipulating-dhsf-screens`**.

## 7. Repartition entre skills (`FK-01` a `FK-05`)

Les 3 couches ne sont pas ecrites par un seul outil. Cinq skills se partagent la chaine,
et les renvois `FK-0n` du plugin designent ces cinq roles :

| Code | Skill / script | Ce qu'il fait des couches |
|------|----------------|---------------------------|
| **FK-01** | `generating-objet-metier --fk` | genere la couche 1 a la creation : import du `Module` de controle de la cible (lu dans les sources, section 3) + procedures `Check_<SRC>_Field_<CHAMP>(+_Lib)` |
| **FK-02** | `manipulating-dhsf-screens/scripts/dhsf_add_fk.py` | ecrit les couches 2 et 3 (masque structurel + callback `[diva]`) |
| **FK-03** | `creating-diva-entity` | orchestre les deux precedents : validation des FK detectees, puis `--fk` aux etapes 3 et 5ter |
| **FK-04** | `binding-zoom-to-field` (**ce skill**) | ajoute les 3 couches a une entite **deja existante** ; `scripts/dhsp_add_fk.py` pour la couche 1 |
| **FK-05** | `linting-diva-code` | verifie qu'aucune couche n'est orpheline (regles Z14 et Z15, section 6 ci-dessus) |

## 8. Voir aussi (dans ce skill)

- Les variantes de cardinalite non couvertes en V1 : section 2 ci-dessus.
- Le pattern B (controle d'existence sans FK structurelle) : fin de ce fragment.
