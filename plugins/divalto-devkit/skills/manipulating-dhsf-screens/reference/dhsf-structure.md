# Structure d'un fichier `.dhsf` (masque ecran)

## Contenu

- Convention de nommage
- Encodage
- Les 8 sections d'un masque
- Section `[masque]` -- proprietes globales
- Section `[diva]` -- code DIVA executable
- Sections visuelles (`[onglet]`, `[page]`, ...)
- **Section `[ressources]`** -- portee MASQUE, et le piege de l'adjacence
- **La chaine des pages** -- `suiv=` / `prec=`
- **Ou vont les sous-sections** -- `[param_case]`, `[param_saisie]`, `esp_si_zero`
- **`col_depl`** -- facultatif, et son nombre n'est pas etabli
- Anti-patterns courants

---

## Convention de nommage

La regle de nommage des masques `.dhsf` est **universelle dans le standard** :

| Position | Role | Exemples |
|----------|------|----------|
| 1-2 | Code domaine | `gt`=DAV, `cc`=Compta, `a5`=Transverse, `gg`=Production, `co`=Configuration, `rt`=Retail, `wm`=WMS, `pp`=Paie, `cv`=Convivial, `ga`=Affaires, `gr`=Relation tiers, ... |
| **3** | **Toujours `e`** (= "ecran") | invariant -- **regle universelle** |
| 4+ | Type + identifiant | `z<num>` zoom, `m<X>` module/maintenance, `q<num>` query, `e<num>` ecran libre, `mp<num>` module piece, etc. |

**Verification empirique** : 100 % des 100 masques inspectes du pack standard `v2026_erpX13_p223a` ont `e` en position 3.

Exemples valides :

- `gtez000_sql.dhsf` -- DAV / ecran / zoom 000 (Article)
- `gteepce.dhsf` -- DAV / ecran / edition piece commerciale
- `gtempce000.dhsf` -- DAV / ecran / module piece 000
- `cceq701.dhsf` -- Compta / ecran / query 701
- `a5ee014.dhsf` -- Transverse / ecran / ecran libre 014

> **Bias courant** : confondre la convention "DAV avec suffixe `_sql`" (`gtez<num>_sql.dhsf`) avec une regle generale. C'est seulement une declinaison du domaine DAV ; la **regle universelle est "`e` en position 3"**, pas le suffixe `_sql`.

Le script `is_dhsf_filename.py` automatise la verification de cette regle.

---

## Encodage

Encodage du fichier : **ISO-8859-1 + CRLF**, y compris la section `[diva]`, comme tout source DIVA (les 4 541 `.dhsp` du standard X.13 sont tous en CRLF).

**Ne jamais** editer un `.dhsf` via Edit/Write de Claude Code -- la conversion silencieuse UTF-8 corrompt les accents (cf. anti-pattern PROJ03 du skill `managing-diva-projects` et hook `protect_encoding.py`). Utiliser le skill `writing-diva-files` (dans le code propre du masque, entre `[diva]` et `[/diva]`, `patch_file.py --op substitute` est admis), jamais un script Python maison : une lecture en mode texte fait passer les CRLF pour des LF, et le fichier ressort en LF.

---

## Les 8 sections d'un masque

Un `.dhsf` est un **format hybride** : INI declaratif (visuel : pages, champs, onglets) + section `[diva]` qui contient du **vrai code DIVA executable**.

Sections observees sur un masque standard complet (ex: `gtez000_sql.dhsf`) :

| Section | Role | Type |
|---------|------|------|
| `[masque]` | Proprietes globales (libelle, style, ID counters, dictionnaire associe) | declaratif |
| `[defaut]` | Aide, touches par defaut (F1, F8, ...) | declaratif |
| `[enregistrements]` | Records DIVA et RecordSql utilises par le masque | declaratif |
| `[onglet]` | Structure des onglets de navigation | declaratif |
| `[page]` | Definition pages + champs + layout (le gros du fichier) | declaratif |
| `[ressources]` | Ressources externes (images, libelles localises, ...) | declaratif |
| `[diva]` | **Code DIVA executable** (controles, callbacks, validations) | code |
| `[diva_base]` | Code DIVA de base (heritage/framework, typiquement vide ou framework) | code |

En-tete obligatoire avant la 1ere section :

```
;>xwin4obj   7.0   <date>
```

Le `<date>` est un timestamp `YYYYMMDDHHMMSS` qui sert de reference de version (utilise notamment par les surcharges via `date_modif_base` -- voir [dhsf-overwrite-pattern.md](dhsf-overwrite-pattern.md)).

---

## Section `[masque]` -- proprietes globales

```ini
[masque]
 libelle="Article"
 utilisateur="SN"
 date_modification="27/06/2011"
 feuille_style="fstylewpf.dhfi"
 id_traitements=130
 type_masque=2
 dernier_id=87
 dernier_id_page=12
```

Proprietes, relevees sur les 2 438 masques du standard X.13 (indentees d'une espace) :

| Propriete | Role |
|-----------|------|
| `libelle="..."` | Titre du masque (1 553 masques) |
| `utilisateur`, `date_modification` | Auteur et date de la derniere modification (tous) |
| `feuille_style="<X>.dhfi"` | Feuille de styles (tous) |
| `id_traitements=<N>` | Identifiant pose par l'editeur a la liaison ecran / programme (1 914) |
| `type_masque=2` | Masque de zoom (1 131) |
| `dernier_id=<N>` | Compteur des `id` d'objets : un objet ajoute prend la valeur au-dessus |
| `dernier_id_page=<N>` | Compteur des `ident_unique` de page -- **pas** le numero de la prochaine page (il depasse le dernier numero dans 1 722 masques) ; une page ajoutee prend le numero qui suit la derniere |

**Cas surcharge** : 3 proprietes additionnelles + 2 modifiees. Voir [dhsf-overwrite-pattern.md](dhsf-overwrite-pattern.md).

---

## Section `[diva]` -- code DIVA executable

La section `[diva]` contient du **vrai code DIVA** au format `.dhsp` standard. C'est la principale source d'erreur quand on traite un `.dhsf` comme du pur INI.

```diva
[diva]
SetModuleInfo('$Id: gtez000_sql.dhsf 186748 ... $')
Include  "GTTCFICSQL.dhsp"
Module   "GTTMCHKART.dhop"

Public Record GTFDD.dhsd ART

Procedure Champ_Ref_<id>_Ap
BeginP
    if ART.Ref = ' '
        MessageBox("La reference est obligatoire.")
        Harmony.Retour = XMENEXT_TRAITEMENT_AVANT   ; refus : le champ est ressaisi
    endif
EndP

Procedure Champ_RacPays_<id>_Ap
BeginP
    ; callback FK : recharge le libelle pays
    Check_T013_Field_RacPays_Lib(<args>)
EndP
[/diva]
```

Types de procedures courantes :

- `Champ_<champ>_<id>_Ap` -- traitement apres champ (`diva_apres`) : controle a la sortie du champ (26 990 des 29 017 `diva_apres` du standard X.13)
- `Champ_<champ>_<id>_Av` -- traitement avant champ (`diva_avant`, 14 614 des 17 712)
- `Champ_<champ>_<id>_Ap` -- callback FK genere par `dhsf_add_fk.py` (pattern 3 couches)

**Implication majeure** : modifier la section `[diva]` ne se limite PAS a editer le visuel. **Toutes les regles DIVA s'appliquent** :

- Pas de `Public/Private/Protected` sur une procedure surchargee (cf. `coding-diva-advanced/reference/overwrite-pattern.md`)
- Redeclarer les records utilises localement
- Pattern canonique `Standard.<proc>()` d'abord, test du flag d'acceptation ensuite

Voir [coding-diva-advanced/reference/overwrite-pattern.md](../../coding-diva-advanced/reference/overwrite-pattern.md) pour les regles DIVA.

### Le `[diva]` du masque se compile seul

Le `[diva]` d'un masque se compile avec le masque, pas avec le `.dhsp` du zoom qui l'affiche
(au standard, le zoom article associe `gtez000_sql.dhsf` et `gttz000_sql.dhsp` dans un meme
sous-projet : ce sont deux fichiers, deux unites de compilation). Rien ne passe de l'un a
l'autre a la compilation : ni les `Include` / `Module`, ni les variables, ni les procedures.
Au standard X.13, chaque masque porte son propre code, 1 965 sur 2 438 leurs propres
`Include` et 1 688 leurs propres `Module`.

- **Un traitement nomme par le masque vit dans le code du masque.** `diva_apres`, `diva_avant`,
  `diva_click` et `diva_init` designent une procedure du `[diva]` (ou du `[diva_base]` d'une
  surcharge) : au standard, 46 787 renvois sur 46 787 s'y resolvent. Le compilateur de masques
  porte le message « Procedure non definie dans le source des traitements » (`xFormCompiler7.exe`).
- **Ce que voit le `[diva]` : ses propres `Include`, rien d'autre.** Tout ce qu'un traitement du
  masque appelle se declare dans le `[diva]` : les `Include` (constantes, `Define`), les `Module`
  (routines externes), les records. Une constante (`Const`) ou un `Define` n'y est visible que
  s'il est declare dans le bloc, ou dans un `.dhsp` que le bloc inclut (directement ou par un
  `Include` de ce `.dhsp`). Les `Include` des programmes du projet -- zoom compagnon compris --
  ne s'heritent pas : une constante employee sans erreur dans tous les `.dhsp` du projet peut
  donner `Erreur 99 : Mot inconnu` dans le `[diva]` (#642). Seule exception : `ZDIVA.dhsp`
  (`K_*`, `XMENEXT_*`, `AN_*`...), que le compilateur integre d'office en tete de chaque source
  -- aucun masque du standard ne l'inclut.
  - **Correctif** : ajouter dans l'en-tete du `[diva]` l'`Include` du `.dhsp` qui **declare** la
    constante. Pour le trouver, chercher `Const <NOM>` sur une ligne non commentee des sources du
    standard, puis voir ce qu'incluent les masques du standard qui l'emploient. Exemple mesure au
    standard X.13 : `C_GICOD_ENQTE` est declaree dans `gttcart000.dhsp`, et les 15 blocs `[diva]`
    du standard qui l'emploient incluent tous `gttcart000.dhsp`. Une valeur litterale commentee
    compile aussi, mais ne suit plus la constante si sa valeur change.
  - **Une constante qui passe ne prouve rien pour sa voisine** : `Oui` compile dans un bloc qui
    n'inclut que `GTTCZ00.dhsp` et `GTTCFICSQL.dhsp`, parce que `gttcz00.dhsp` inclut
    `gttcdav000.dhsp`, qui la declare ; `C_GICOD_ENQTE` n'est dans aucun des quatre fichiers
    ainsi inclus.
  - **Verifier** : compiler le masque (skill `compiling-diva-projects`), plutot que conclure de
    la presence de la constante ailleurs dans le projet.
- **Ce qui est partage a l'execution, ce sont les donnees `Public`.** Documentation Divalto,
  page « Public » : les donnees publiques sont communes a tous les modules et masques qui les ont
  declarees `Public`, et les enregistrements utilises dans un masque sont toujours publics. Un
  record declare `Public` des deux cotes designe donc le meme buffer. Une variable simple
  (`1 W_X L`) du `.dhsp` n'est pas vue par le masque, et la page « Public » ne cite pas les
  donnees simples : pour partager un etat, le porter par un record (non verifie a l'execution).
- **Ou placer le traitement.** La plupart du temps, les traitements et controles lies a la
  saisie d'une zone se font dans le masque, en traitement apres champ (`diva_apres`) : c'est la
  forme du standard. Quand le traitement a besoin des procedures du module du zoom, poser plutot
  sur le champ un point d'arret Apres (`[traitements] microbol_apres=<N>`) : Ywpf rend la main au
  programme, qui lit `<N>` dans `Harmony.DataArret` -- dans `ZoomArret` pour un zoom. Au standard :
  `microbol_apres=5037` dans `gtez000_sql.dhsf`, teste par `Case Harmony.Dataarret = 5037` dans le
  `ZoomArret` de `gttz000_sql.dhsp`. Un numero ajoute se prend dans la plage du specifique :
  [bouton-toolbar-arret.md](bouton-toolbar-arret.md).

---

## Sections visuelles

Les sections `[onglet]`, `[page]`, `[ressources]` sont du pur INI declaratif. Le parser `dhsf_parser.py` les expose comme un arbre JSON.

### `[onglet]`

Un groupe d'onglets : sa position et son nom. Une page d'onglet porte un objet `[onglet_page]`,
ou vit le nom de l'onglet (`[param_onglet_page]`) :

```ini
[onglet]
 [presentation]
  position=1,0
  taille=186,278
  id=28
 [param_onglet]
  nom="PARAM"
  multi_lignes=non
```

### `[page]`

La grosse section du fichier. Une `[page]` par ecran logique, numerotees de 1 a N **sans trou**
(les 2 438 masques du standard X.13 le sont), avec ses objets
(`[obj_texte]`, `[champ]`, `[tableau]`, `[groupbox]`...). Chaque objet porte ses sous-sections,
indentees d'un cran de plus :

```ini
[page]
 numero=11
 libelle="Fiche"
 fond="STD"
 nb_lig=25
 nb_col=90
 offset_lig=1
 offset_col=1
 ident_unique=11
 [obj_texte]
  [presentation]
   position=20,5
   taille=9,45
   id=1
   wstyle="STD"
  [texte]
   texte="Reference"
 [champ]
  [presentation]
   position=20,51
   taille=9,80
   id=2
   wstyle="CHAMP_SAISI"
  [description]
   donnee=art,ref,art
```

Voir [normes-graphiques.md](normes-graphiques.md) pour les regles d'ergonomie (espacements canoniques, formules de placement).

### `[enregistrements]`

Les instances que les objets du masque lient (`donnee=<table>,<champ>,<instance>`) : une ligne par
instance, `"<fichier>",,<table>,<instance>,<taille>,<drapeau>`, indentee d'une espace.

```ini
[enregistrements]
 "gtrstiers.dhoq",,client,client,1024,1
 "gtfdd.dhsd",,cli,cli_sel,3700,0
 "ddsys.dhsd",,rowinfo,zoomselection,120,0
```

Un RecordSql `.dhoq` : taille 1024, drapeau 1 ; un dictionnaire `.dhsd` : la `Taille=` de la table,
drapeau 0. Le 2e terme est vide dans 10 084 lignes du standard sur 10 201 (117 lignes `.dhsd` le
renseignent, sens non etabli). Un objet lie a une instance exige sa ligne dans la liste -- les
148 965 liaisons du standard ont la leur ; le `Public Record` du code ne la remplace pas. Declarer
une instance : `dhsf_modify.py --action add-record`. Detail :
[edition-masque-existant.md](edition-masque-existant.md) section 2.

---

## Section `[ressources]` -- portee MASQUE, et le piege de l'adjacence

Le bloc `[ressources]` porte les **menus** et les **toolbars**. Sa portee est le **masque
entier**, jamais une page.

> **Il se place APRES la derniere `[page]`.** Mesure : sur les **2 340** masques du corpus qui
> en portent un, **2 340** le placent la. **Aucune exception.**

C'est precisement ce qui rend le piege efficace : le bloc **touche** la derniere page, sans lui
appartenir. Une lecture lineaire conclut a l'inverse.

**Regle** : une edition qui remplace la derniere page d'un masque **s'arrete a la fin de cette
page**. Le `[ressources]` qui suit n'en fait pas partie.

### Le garde-fou : compter avant, compter apres

`dhsf_parser.py --summary` rend un bloc `metrics` avec les compteurs structurants. La recette,
avant toute edition qui **supprime ou remplace** du contenu :

```bash
py manipulating-dhsf-screens/scripts/dhsf_parser.py --path <masque>.dhsf --summary   # avant  -> garder metrics
# ... edition ...
py manipulating-dhsf-screens/scripts/dhsf_parser.py --path <masque>.dhsf --summary   # apres  -> comparer
```

Les compteurs a surveiller :

| Compteur | Ce qu'il attrape |
|---|---|
| `pages_count` | une page perdue |
| `widgets_total` | des champs, tableaux, groupbox perdus |
| `toolbars_count`, `menus_count` | un toolbar ou un menu entier perdu |
| **`ressources_items_count`** | **un bouton perdu DANS un toolbar conserve** |
| `enregistrements_count` | un enregistrement perdu |

> **Le dernier est celui qui manquait.** Perdre un bouton custom dans un toolbar qui existe
> toujours laisse `toolbars_count` inchange : seul le compte des **items** le voit. Il a ete
> ajoute pour cette raison.

**Toute baisse non voulue est un signal d'arret**, pas un detail a expliquer apres coup.

---

## La chaine des pages -- `suiv=` / `prec=`

Les pages se chainent par `suiv=` (page suivante) et `prec=` (page precedente). C'est ce qui
lie les onglets entre eux.

**Une page sans successeur n'a PAS de ligne `suiv=`** : l'omission est la fin de chaine, il n'y
a pas de valeur « aucune ».

> **Le piege : un lien orphelin.** Un `suiv=` ou un `prec=` doit designer une page presente du
> masque.

**Cas typique, et il vient du template de ce skill.** `template_zoom_sql.dhsf` porte une page
12 « Identifiants » (`usercr`, `usercrdh`, `usermo`, `usermodh`) et la paire `suiv=12` /
`prec=11` qui la chaine a la page 11. Ces champs n'existent **que si la table a ete creee avec
le socle audit standard**. Sur une table sans ce socle, il faut supprimer la page 12 -- et
alors **les deux liens doivent partir avec elle**. Page et liens sont indissociables.

`dhsf_modify.py --action validate` croise desormais les `suiv=`/`prec=` avec la liste des pages
reellement presentes et signale les liens orphelins.

---

## Ou vont les sous-sections -- `[param_case]`, `[param_saisie]`, `esp_si_zero`

Les sous-sections d'un composant ne sont pas interchangeables. Deux regles mesurees sur le
corpus des masques du standard, consignees dans [mesures-corpus.json](mesures-corpus.json).

### `[param_case]` : deux composants, et il y est systematique

| | |
|---|---|
| Occurrences | **7 729** dans **1 217** masques |
| Parents observes | `case_a_cocher` (**6 854**), `case_a_cocher_tableau` (**875**) |
| Ailleurs | **0** |

Le compte est **un pour un** avec le nombre de ces blocs : `[param_case]` n'est pas seulement
*autorise* dans ces deux composants, il y est **systematique**.

> La **valeur** cochee et la valeur non cochee se declarent case par case, dans la ligne
> `valeur=` de `[param_case]` (documentation « Objet Case a cocher » : « Valeur cochee », « Valeur
> non cochee »). Le standard X.13 ecrit `valeur="2","1"` -- cochee = `2`, non cochee = `1` -- sur
> 8 226 des 8 564 cases de ses masques ecran et imprimante, mais 40 declarent `valeur="1","2"` :
> lire la ligne avant de juger un test. Le booleen stocke (`Oui` / `Non`) : skill
> `coding-diva-advanced`, `reference/syntaxe-de-base.md`.

### `esp_si_zero` : une regle de PLACEMENT, pas de validite

| | |
|---|---|
| Occurrences | **33 576** dans **2 014** masques sur 2 438 |
| Sous-section | **`[param_saisie]`** -- **0 occurrence ailleurs** |
| Composants porteurs | `champ_tableau`, `champ`, `multi_choix_tableau`, `multi_choix`, `case_a_cocher_tableau` |
| Avec `saisie=non` | **22 451, soit 67 %** |

**`esp_si_zero` est parfaitement valide**, et massivement employe. Ce qui ne l'est pas, c'est
de le placer **hors de `[param_saisie]`** -- en particulier dans `[description]`, forme que le
corpus ne montre jamais.

> **Une conclusion fausse.** Il est tentant de conclure
> que « `esp_si_zero=oui` n'est pas un attribut valide dans cette version : ne pas
> l'inclure » : la mesure dit l'inverse. Appliquer cette conclusion reviendrait a retirer un
> attribut d'affichage legitime de dizaines de milliers d'endroits. Et `saisie=non` n'y est
> pour rien : c'est **le cas dominant**, pas une exception.

---

## `col_depl` -- facultatif, et son nombre n'est pas etabli

`col_depl` se declare dans le `[param_tableau]` d'un `[tableau]`, juste apres `fl_trait_lig`.

| | |
|---|---|
| Occurrences | **1 704** dans **1 309** masques |
| Valeurs observees | de **1 a 17** ; dominantes `3` (569) et `2` (555) |
| `[param_tableau]` **sans** `col_depl` | **1 113 sur 2 817**, soit **40 %** |

**Ce n'est donc pas une propriete obligatoire** -- 40 % des tableaux du standard s'en passent.
C'est pourquoi ce skill **n'emet pas** d'avertissement quand elle manque : la regle produirait
1 113 faux positifs sur du code livre.

> **Ce qui n'est pas etabli** : la semantique du nombre. La distribution de 1 a 17 est
> coherente avec un **indice de colonne**, mais rien ne le demontre -- la documentation n'en
> porte aucune occurrence, et le corpus ne l'explique pas. Ne pas le deviner : le reprendre
> d'un tableau comparable du meme domaine, comme on le fait pour la semantique d'un indice de
> champ tableau.

---

## Anti-patterns courants

1. **Traiter `.dhsf` comme du pur INI** -- la section `[diva]` contient du DIVA executable, soumis aux regles du langage (cf. `coding-diva-advanced`).
2. **Confondre "convention DAV `gtez_sql`" et "convention universelle"** -- la regle est `e` en position 3, pas le suffixe `_sql`.
3. **Editer `.dhsf` via Edit/Write** -- conversion UTF-8 silencieuse, accents corrompus. Toujours via `writing-diva-files`.
4. **Oublier d'incrementer `dernier_id`** apres un ajout de widget -- collision d'IDs au prochain ajout. Le script `dhsf_modify.py` le gere automatiquement.
5. **Lister un masque de surcharge dans `[fichiers]` standard** au lieu de la convention surcharge -- cf. [dhsf-overwrite-pattern.md](dhsf-overwrite-pattern.md).
6. **Supprimer une page sans retirer les `suiv=`/`prec=` qui la designent** -- lien orphelin ; `validate` le signale (DHSF06/DHSF07).
7. **Retirer `esp_si_zero` en croyant l'attribut invalide** -- il l'est seulement hors de `[param_saisie]`.
8. **Utiliser un `[champ]` haut pour du texte multiligne** -- c'est `rich_edit` qu'il faut, cf. [composant-rich-edit.md](composant-rich-edit.md).
