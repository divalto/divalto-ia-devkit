# Structure d'un Module Check (.dhsp)

## Contenu

- Sections du fichier (dans l'ordre)
- Fonctions obligatoires par categorie
- Fonctions qui affichent un message
- Fonctions de reservation : le mode `f` attend par defaut
- Conventions de nommage dans le mchk
- Tokens Jinja2 utilises

---


Source : `rttmchkrtlfamrglt.dhsp` (737 lignes, ERP X.13).

---

## Sections du fichier (dans l'ordre)

### 1. En-tete

```
;>xdiva
SetModuleInfo('$Id: fichier.dhsp 1 date user $')
;*  Module fonctions et procedures de controle objet tables Description
;@!<ZETA
;@!>
```

### 2. OverWrittenBy

```
OverWrittenBy "{moduleprefix_u}mchk{prefix_db}{entity_lower}.dhop"
```

### 3. Includes (4 fichiers)

```
Include   "a5tczoom.dhsp"
include   "{domaine_2l}tcficsql.dhsp"
include   "gttcdav000.dhsp"
include   "a5tcchk000.dhsp"
```

### 4. Modules (5 fichiers)

```
Module  "A5PM000.dhop"
Module  "A5PMCHK000.dhop"
Module  "gttmchk000.dhop"
Module  "{domaine_2l}pmficsql.dhop"
Module  "{domaine_2l}tmchk000.dhop"
```

### 5. Declarations

```
Shared   Record '{DICT}.dhsd'  {table_minuscule} {table_minuscule}_INIT

Record 'a5dd.dhsd'   A5ChkData   ChkData_{TABLE_MAJUSCULE}
Define {TABLE_MAJUSCULE}_FieldNames_Min   = '{CHAMPCLE};LIBELLE'
1  FieldNames_Min  S = {TABLE_MAJUSCULE}_FieldNames_Min

Declaration_{NomVue}  RS_{NomVue}  ;instance globale
```

`Declaration_{NomVue}` est une macro `Define`, portee par `{domaine_2l}tcficsql.dhsp` (include de
la section 3) : elle n'existe que dans un source qui inclut ce fichier. Hors de l'objet metier, ou sans
l'include, ecrire la forme directe `RecordSql '<fichier>.dhoq' {NomVue} <instance>` -- voir le skill
coding-diva-advanced, page `recordsql-advanced.md`, section « Declarer une instance RecordSql » (#575).

### 6. Proto + Init_Module

```
Proto function int Initialize_{TABLE_MAJUSCULE}_New(&{TABLE_MAJUSCULE})
Record {DICT}.dhsd {TABLE_MAJUSCULE} {TABLE_MAJUSCULE}
EndProto

Function int Init_Module
beginF
    Init_Module_DAV
    ChkData_{TABLE} = {PREFIX_}Get_CheckObject_Data(RS_{NomVue})
    ChkData_{TABLE}.ImportTableurFl = OUI
    Initialize_{entity}_New({table}_INIT)
    FReturn(0)
endF
1   InitModule 1,0 = Init_Module()
```

---

## Fonctions obligatoires par categorie

| # | Categorie | Fonctions | Nb |
|---|-----------|-----------|:--:|
| 1 | Initialisation | `Init_Module` | 1 |
| 2 | Proprietes | `Get_{TABLE}_ChkData`, `Get_{TABLE}_FieldProperties` | 2 |
| 3 | Cache | `Set_{TABLE}_Cache_Mode`, `Put_{TABLE}_Cache_Data` | 2 |
| 4 | Recherche | `Seek_{NomVue}` | 1 |
| 5 | Exposition | `Get_{table}_Record`, `Get_{TABLE}_Lib`, `GET_{TABLE}_INIT_Record`, `Set_{TABLE}_init_record`, `Get_{table}_Reservation`, `Get_{table}_Key` | 6 |
| 6 | Champs min/all | `Get_{TABLE}_FieldNames_Min`, `Stack_{TABLE}_FieldNames_Min`, `Reset_{TABLE}_FieldNames_Min`, `Get_{TABLE}_FieldNames_All` | 4 |
| 7 | Recherche/Chargement | `SeekAndLoad_{TABLE}`, `Load_{TABLE}_Record`, `Load_{TABLE}`, `Give_{TABLE}` | 4 |
| 8 | Controle existence | `Find_{TABLE}_PK`, `Find_{TABLE}_Lib`, `Find_{TABLE}`, `Exists_{TABLE}`, `Exists_{TABLE}_Record` | 5 |
| 9 | Controle donnees | `Check_{TABLE}_Key`, `Check_{TABLE}`, `Check_{table}_FieldCod` | 3 |
| 10 | Init enregistrements | `Initialize_{table}_CE`, `Initialize_{table}_New`, `Initialize_{table}_PostFetch`, `Initialize_{table}_Duplication` | 4 |
| 11 | Pre/Post actions | `Initialize_{table}_PreInsert`, `PreUpdate`, `PostInsert`, `PostUpdate`, `PreDelete`, `PostDelete` | 6 |
| 12 | Autorisations | `Authorize_{table}_Insert`, `Update`, `Delete` | 3 |
| 13 | Reservation | `Reservation_{table}_Lock/Shift/Share/UnLock` + `Res_{table}_Lock/Shift/Share/UnLock` | 8 |
| 14 | Utilitaires | `Call_{TABLE}_OpenZoom`, `Load_{TABLE}_ID`, `GET_{TABLE}_TRANSLATE_LIBELLE` | 3 |

**Total : ~52 fonctions** pour une entite de reference (Retail FamRglt).

---

## Fonctions qui affichent un message

Certaines fonctions generees appellent `<X>_GererErreurCheck`, qui affiche un message du fichier
de messages. Ni leur nom ni leur signature ne le disent. Les appeler dans un controle qui affiche
ensuite son propre message produit **deux messages** a l'ecran (#361).

| Fonction generee | Affiche un message ? | Quand | Test silencieux equivalent |
|------------------|----------------------|-------|----------------------------|
| `Seek_{NomVue}`, `SeekAndLoad_{TABLE}`, `Load_{TABLE}`, `Load_{TABLE}_Record`, `Give_{TABLE}` | non | -- | elles-memes : retour `0` = trouve |
| `Find_{TABLE}_PK`, `Find_{TABLE}_Lib`, `Find_{TABLE}` | oui | enregistrement **non trouve** (message `--msg-non-trouve`) | `Give_{TABLE}(&enreg, cle) = 0` |
| `Exists_{TABLE}`, `Exists_{TABLE}_Record` | oui | enregistrement **trouve** (message 9500, « existe deja ») ; retour `true` | `Give_{TABLE}(&enreg, cle) = 0` |

`Exists_{TABLE}` n'est donc pas un predicat neutre : c'est le controle d'unicite avant une creation.
Son commentaire d'en-tete (« controle d'existence simple »), repris du standard, ne le dit pas.
Le standard X.13 suit la meme convention : sur ses Module Check, 1 195 des 1 209 `Exists_<X>`
appellent un message dans leur corps, aucun des 1 232 `Give_<X>`.

---

## Fonctions de reservation : le mode `f` attend par defaut

Les fonctions `Reservation_{table}_Lock/Shift/Share` et `Res_{table}_Lock/Shift/Share` generees
transmettent leur parametre `f` a la fonction `{PREFIX_}Proc_Lock_SQL` (`_Shift_SQL`, `_Share_SQL`)
du module, declaree dans le `*tmchk000.dhsp` du domaine. Sa valeur par defaut, `0`, **attend** :
rien dans le nom ni dans la signature ne le dit (#643). Comportement documente dans l'en-tete de ces
fonctions, identique dans les 17 `*tmchk000.dhsp` du standard X.13 :

| `f` | Si l'entite est deja reservee |
|-----|-------------------------------|
| `0` (defaut genere) | la fonction reessaie : tant que l'operateur n'a pas abandonne si `err <> 0` (cas du defaut genere, `err = C_MsgErr_Res_Generique`), 10 secondes en interactif et 10 minutes en batch si `err = 0` |
| `NoStatus` | la fonction ne rend la main que si la reservation a reussi |
| `NoWait` | la fonction rend la main immediatement apres le premier essai, avec un retour `<> 0` |
| `NoWaitMsg` | une boite de dialogue propose de reessayer ou d'abandonner : a n'employer que dans un traitement interactif |

Constantes declarees dans `a5tc900.dhsp` : `NoStatus = 1`, `NoWait = 2`, `NoWaitMsg = 3`.

**Regle.** La reservation **exclusive** d'une entite que l'utilisateur vient de designer (saisie
d'une cle, chargement d'une ligne, lecture d'une douchette) -- un `Res_{table}_Lock` ou un
`Reservation_{table}_Lock` -- passe `f = NoWait` et traite le retour `<> 0` (message, refus de la
valeur). Exemple du standard : `Res_PieceEtb_Lock` (`cctmchk000.dhsp`) appelle
`CC_Proc_Lock_SQL(..., NoWait)`. Hors traitement interactif, `NoWait` et non `NoWaitMsg`, dont la
boite de dialogue attend une reponse.

```
If Res_{table}_Lock({ChampCle}, f = NoWait) <> 0
	; entite deja reservee : prevenir l'utilisateur et refuser la valeur
EndIf
```

Les autres reservations gardent le defaut genere, ou le mode du standard : un traitement par lot
doit attendre, et le partage du dossier a l'ouverture d'un zoom attend que la reservation reussisse
(`Res_Soc_Share(MZ.Dos, f=NoStatus)`, la forme des zooms du standard).

Le Zoom SQL genere n'est pas concerne : il reserve par `Zoom.Res`, et le framework affiche
« Fiche reservee » et annule la modification en cas d'erreur de partage (manuel Zoom SQL,
`ZoomModification`).

---

## Conventions de nommage dans le mchk

| Element | Convention | Exemple |
|---------|-----------|---------|
| Fonctions de donnees | `{TABLE_MAJUSCULE}` | `Check_RTLFAMRGLT` |
| Fonctions d'init/autorisation | `{entity}` (PascalCase) ou `{table_minuscule}` | `Initialize_rtlfamrglt_New`, `Authorize_rtlfamrglt_Insert` |
| Instance RecordSql | `RS_{NomVue}` | `RS_FamRgltRtl` |
| ChkData | `ChkData_{TABLE_MAJUSCULE}` | `ChkData_RTLFAMRGLT` |
| Record INIT | `{table_minuscule}_INIT` | `rtlfamrglt_INIT` |
| FieldNames_Min | `{TABLE_MAJUSCULE}_FieldNames_Min` | `RTLFAMRGLT_FieldNames_Min` |
| Domaine de valeurs d'un champ | `GetValues_{TABLE_MAJUSCULE}_Field_{Champ}` (non generee par le template : a ajouter pour chaque champ case a cocher ou liste -- `GetValues_OuiNon()` rend 1 = Non, 2 = Oui) | `GetValues_RTLFAMRGLT_Field_ActifFl` |

---

## Tokens Jinja2 utilises

Le template `mchk.dhsp.j2` utilise les tokens suivants de `compute_names.py` :

| Token | Usage dans le template |
|-------|----------------------|
| `fichier_mchk` | SetModuleInfo, nom du fichier |
| `date` | SetModuleInfo |
| `Description` | Commentaire d'en-tete |
| `overwrittenby_mchk` | OverWrittenBy |
| `domaine_2l` | Includes et Modules |
| `DICT` | Dictionnaire (.dhsd) |
| `table_minuscule` | Records, variables, fonctions init/autorisation |
| `TABLE_MAJUSCULE` | ChkData, FieldNames, fonctions de donnees |
| `CHAMPCLE` | FieldNames_Min, FieldProperties |
| `ChampCle` | Parametres de fonctions |
| `NomVue` | RS_instance, Seek, reservation |
| `PREFIX_` | Appels framework (RT_, GT_, etc.) |
| `prefix_db` | Module ficsql |
| `base` | Fichier .dhoq |
| `PREFIXRES` | Reservation |
| `entity` | Fonctions init/autorisation |

Tokens derives (calcules par `generate_mchk.py`) :

| Token | Derivation |
|-------|-----------|
| `NOMVUE_MAJUSCULE` | `NomVue.upper()` |
| `ChampCle_lower` | `ChampCle` avec 1ere lettre minuscule |
| `CE_CHAMP`, `CE_VALEUR` | Code enregistrement de la table : ligne `CE=` du dictionnaire (`--dhsd`), sinon `--ce` ; obligatoire |
| `MSG_NON_TROUVE` | Numero du message « non trouve » (`--msg-non-trouve`) ; obligatoire |
