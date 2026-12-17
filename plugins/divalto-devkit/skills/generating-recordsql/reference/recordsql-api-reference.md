# RecordSql -- Complements API et structure

Reference complementaire pour la generation de RecordSql.
Pour le detail exhaustif : la documentation Diva, chapitre RecordSql.

---

## Callbacks modules

Procedures appelees automatiquement par le framework lors des operations sur un RecordSql.
`XXXX` = le **nom du RecordSql** sur lequel porte l'operation, pas un prefixe de module :
`Facture_ReaderSelect_Av(&Facture)` (hook declare dans `rctt050_sql.dhsp`), ou `Facture` est le nom
que donne au RecordSql la macro `Define Declaration_Facture = RecordSql 'rcrsfac.dhoq' Facture`
(`rctcficsql.dhsp`) ; employee sans nom sous l'en-tete du hook (`Declaration_Facture`), la macro
declare le parametre `Facture`. Dans `RecordSql '<fichier>' <Nom> [<instance>]`, `<Nom>` est le nom
du RecordSql ; l'instance, facultative, se nomme a l'usage de la macro
(`Declaration_Facture RS_Facture`, `rctmchkr1.dhsp`). Dans `Seek_Effet` (`rctmchkr2.dhsp`,
ci-dessous), l'instance, declaree par `Declaration_Effet` seul, porte le nom du RecordSql ; le
standard declare aussi des instances d'un autre nom, comme `RS_Facture`. Quand l'instance porte un
autre nom, le prefixe reste le nom du RecordSql, pas celui de l'instance : avec
`Declaration_Facture RS_Facture`, le hook reste `Facture_ReaderSelect_Av`, et de meme pour les autres
hooks du lecteur de la meme table. Mesure au
standard X.13 : 18 des
20 declarations de hooks Reader (`_ReaderSelect_`, `_ReaderNext_`, `_ReaderUpdate_`,
`_ReaderDelete_`) portent le nom d'un RecordSql declare au pack, aucune un prefixe de module ; les
deux autres (`GPA_CalculPV_ReaderNext_Ap`) portent celui d'un traitement. Le nom du parametre est
libre (`VtlPiece_ReaderUpdate_Av(&Effet)`). Pour `Select`, le standard le dit en commentaire de
`Seek_Effet` (`rctmchkr2.dhsp`) : « Deux procedures externes sont appelees : "Effet_Select_Av" et
"Effet_Select_Ap" », `Effet` etant le nom du RecordSql et du parametre.

### Operations Reader

| Callback | Moment | Retour special |
|----------|--------|---------------|
| `XXXX_ReaderSelect_Av` | Avant execution SQL du reader | |
| `XXXX_ReaderSelect_Ap` | Apres execution SQL du reader | |
| `XXXX_ReaderNext_Av` | Avant lecture ligne suivante | |
| `XXXX_ReaderNext_Ap` | Apres lecture d'une ligne | `"I"` = skip ligne, `"N"` = fin |
| `XXXX_ReaderUpdate_Av` | Avant reecriture ligne courante | |
| `XXXX_ReaderDelete_Av` | Avant suppression ligne courante | |

### Operations Direct

| Callback | Moment |
|----------|--------|
| `XXXX_Select_Av` | Avant execution SQL directe |
| `XXXX_Select_Ap` | Apres execution SQL directe |
| `XXXX_Insert_Av` | Avant insertion |
| `XXXX_Update_Av` | Avant reecriture |
| `XXXX_Delete_Av` | Avant suppression |

### Operations multi-enregistrements

| Callback | Moment |
|----------|--------|
| `XXXX_UpdateWhere_Av` | Avant reecriture multiple |
| `XXXX_DeleteWhere_Av` | Avant suppression multiple |

---

## Complements structure XML

### MandatoryColumns

Champs restitues meme apres desactivation de toutes les jointures :

```xml
<MandatoryColumns>
    {TableSQL}.{ChampCle}
    {TableSQL}.Dos
</MandatoryColumns>
```

Restrictions :
- Un champ `NoActivate` ne peut pas figurer dans MandatoryColumns
- Un champ d'une jointure `NoActivate` ne peut pas y figurer
- Utiliser l'alias si le champ en a un dans le Select

### Attributs avances des jointures

```xml
<LeftJoin Name='Zoom'>
    TABLEBASE as BASE
    On BASE.DOS = {TableSQL}.DOS and BASE.CODE = {TableSQL}.CODEBASE
<LeftJoin Name='Zoom' Dependencies='BASE' ColumnNames='LibJoint' NoActivate>
    TABLEJOINTE as ALIAS
    On ALIAS.DOS = BASE.DOS and ALIAS.CODE = BASE.CODEREF
```

| Attribut | Role |
|----------|------|
| `Name` | Un ou plusieurs noms de la jointure (separes par `;`), pour l'activer ou la desactiver (`RecordSql.Join.Activate` / `Deactivate`). Sans `Name`, une jointure porte le nom de sa table, ou de son alias |
| `Dependencies` | Jointures qui doivent etre actives quand celle-ci l'est, designees par l'alias de leur table (ou la table, sans alias), separees par `;` |
| `ColumnNames` | Valeurs de l'attribut `Name` des expressions du Select dont l'activation active cette jointure (separees par `;`) |
| `NoActivate` | Jointure desactivee par defaut |

`Dependencies` designe une jointure par l'alias de sa table (ou la table, sans alias) : c'est ce que
dit la documentation Divalto (page « Join ») et ce que fait le standard X.13 -- 1 710 des 1 715
valeurs `Dependencies` de ses jointures designent l'alias ou la table d'une autre jointure, aucune
un `Name` (`gtrsoaa.dhsq` : `Dependencies='Mouvement'` pour la jointure `MOUV AS Mouvement`).

Le `Name` d'une colonne calculee renvoie a une jointure par sa liste `ColumnNames=` (ou par son nom
par defaut) : [recordsql-structure.md](recordsql-structure.md), section « Colonnes calculees et
jointures ».

### Join01 vs LeftJoin

`Join01` : recherche dans une table jointe, existante ou non. Retourne 1 seul resultat (NULL si absent). **Chaque champ genere une sous-requete** — preferer `LeftJoin` si plus d'un champ est necessaire.
