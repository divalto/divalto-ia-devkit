# Points d'accroche de la piece -- quand chacun part, et ce qu'il recoit

Un hook d'un module de traitement `TT` (livre, surchargeable) est appele par le programme
principal `PP`, protege. **C'est l'appelant qui decide quand le hook part** -- creation,
modification, validation -- **et ce que vaut son retour** (voir [harmony-events.md](harmony-events.md),
section « Retour d'un hook `Function Char` »). Ni le nom du hook ni son commentaire ne le disent a
coup sur : une logique posee sur le mauvais hook compile, ne leve aucune erreur, et ne part
simplement jamais dans le mode oublie.

Sources de cette page, nommees ligne par ligne : un **essai dans l'ERP** (saisie et validation
d'une commande client, validation d'une commande fournisseur, programme `gtpppce000`, standard
X.13, une trace dans chaque hook) ; le **code livre du standard** (`gtttpce000.dhsp`, `gttt420_sql.dhsp`) ; la
**structure du graphe** `diva-mcp` (qui appelle quoi).

## Contenu

- La saisie d'une piece : l'ordre des hooks
- Carte des hooks de l'en-tete
- Conduites a tenir
- Selection des pieces d'un traitement par lot
- Le verifier soi-meme sur un autre hook

---

## La saisie d'une piece : l'ordre des hooks

Essai dans l'ERP (programme `gtpppce000`, hooks de `gtttpce000.dhsp`) ; creation et modification
jouees sur une commande client, validation sur une commande client et sur une commande
fournisseur :

| Action | Hooks, dans l'ordre ou ils partent |
|---|---|
| Creation d'une piece | `ENT_Creation_Init` -> `ENT_Controle_Fin` -> `ENT_Write_Av` -> `ENT_Chargement_Ap` |
| Modification d'une piece existante | `ENT_Modification_Av` -> `ENT_Chargement_Ap` -> `ENT_Controle_Fin` -> `ENT_Principale_Rewrite_Av` -> `ENT_Chargement_Ap` |
| Validation (commande en BL) | `ENT_Validation_Av` -> `ENT_Creation_Init` (deux fois) -> `ENT_Controle_Fin` -> `ENT_Write_Av` ; **aucun** `ENT_Chargement_Ap` |
| Interrogation | `ENT_Chargement_Ap`, a chaque piece affichee |

Ce que l'essai etablit :

- **le controle precede l'ecriture**, en creation comme en modification ;
- **`ENT_Write_Av` ne part pas en modification ; `ENT_Principale_Rewrite_Av` ne part pas en
  creation**, ni en validation ;
- **en validation, la piece d'origine est dans `ENTOri`** (dans `ENT_Creation_Init`,
  `ENT_Controle_Fin` et `ENT_Write_Av`), et la nouvelle piece n'a pas de numero avant
  `ENT_Write_Av` ;
- la validation donne la meme sequence pour la commande client et pour la commande fournisseur.

`ENT_Reliquat_Rewrite_Av` (« avant reecriture de l'en-tete de piece en reliquat ») n'est pas dans
cette carte : l'essai n'a pas joue de reliquat, ni de facture. L'impression a sa propre page :
[points-accroche-impression-piece.md](points-accroche-impression-piece.md).

---

## Carte des hooks de l'en-tete

Valeurs relevees par l'essai : `Flg.ProgrammeMode` vaut 1 en interrogation, 2 en modification, 3 en
creation (`C_Mode_Interrogation`, `C_Mode_Modification`, `C_Mode_Creation` de `gttcpce000.dhsp`) ;
`LireProgrammeFonction` vaut 1 en saisie, 2 en validation (`C_Fonction_Saisie`,
`C_Fonction_Validation`). La colonne « Appele par » est la routine de `gtpppce000` que le graphe
donne pour appelante (appel transactionnel) ; la colonne « Retour » dit ce que le standard livre en
fait, pas ce que l'appelant protege fait d'un retour. « Validation » est ici la validation d'une
commande en BL, client et fournisseur : la seule que l'essai a jouee (le passage d'un BL en facture ne
l'a pas ete).

| Hook | Genre | Part en | `ENT` / `ENTOri` quand il part | Retour | Appele par |
|---|---|---|---|---|---|
| `ENT_Creation_Init` | `Procedure` | creation (mode 3) ; validation (mode 3, fonction 2), **deux fois** ; pas en modification | `ENT` : la nouvelle piece, **sans numero** ; en validation, `ENTOri` : la piece d'origine | aucun | `Init_Entete`, `Init_Piece` |
| `ENT_Modification_Av` | `Function Char` | a l'entree en modification, **mode encore a 1** (interrogation) | `ENT` : la piece existante, numerotee | le standard rend `'O'` ou `'N'` (« avant de passer en modification ») | `Piece_Demande_Modifications`, `Piece_Demande_Modifications_EntetePied`, `Gestion_Message_Explorateur` |
| `ENT_Chargement_Ap` | `Procedure` | creation (apres l'ecriture) ; modification (a l'entree, et apres la reecriture) ; interrogation (chaque affichage) ; **pas pendant la validation d'une commande en BL** | `ENT` : la piece, numerotee | aucun | `Charger_Entete`, `Init_Entete` |
| `ENT_Controle_Fin` | `Function Char` | creation, modification, validation -- **avant l'ecriture** | creation et validation : `ENT` **sans numero**, pas encore d'en-tete en base (le numero vient a `ENT_Write_Av`) ; modification : l'en-tete n'est pas encore reecrit (`ENT_Principale_Rewrite_Av` vient apres) ; en validation, `ENTOri` : la piece d'origine | dans `gtttpce000.dhsp`, le standard rend `'N'` sur ses controles bloquants -- son commentaire : « Controle les erreurs bloquantes qui n'ont pas ete corrigees au moment de la validation » ; une partie de ses `Mes_Alert` ne posent pas de `'N'` (depot, RIB, seuil tarifaire, reference ou numero de piece du tiers deja saisis...), et certains `'N'` sont poses sans `Mes_Alert` dans la fonction (`Recherche_Pied_Pce` qui rend 2, numero de TVA controle en mode bloquant) | `Piece_Demande_Validation_Saisie` |
| `ENT_Write_Av` | `Procedure` | creation, validation ; **pas en modification** | `ENT` : numero attribue ; en validation, `ENTOri` : la piece d'origine | aucun | `Maj_Entete` |
| `ENT_Principale_Rewrite_Av` | `Procedure` | modification ; **pas en creation, ni en validation** | `ENT` : la piece modifiee | aucun | `Maj_Entete` |
| `ENT_Validation_Av` | `Function Char` | a l'**entree** en validation (mode 1, fonction 2) ; jamais a la creation ni a la modification d'une piece saisie | `ENT` **et** `ENTOri` : la piece d'origine | dans `gtttpce000.dhsp`, le standard rend `'N'` sur ses controles bloquants (feu rouge, encours, tests sur `ENTOri`) | `Piece_Validation_Init` |

Les controles de fin de ligne -- `G1T1_Controle_Fin_Sortie` et `G1T1_Controle_Fin_Entree` (la
ligne), `G1T2_Controle_Fin_Sortie` et `G1T2_Controle_Fin_Entree` (la ventilation), `Function Char`
de `gtttpce000.dhsp` -- ne sont pas dans l'essai. Le standard les commente ainsi : « controle d'une
ligne de sortie en phase de validation permet de revenir en saisie » (de meme pour la ligne
d'entree et pour les ventilations).

---

## Conduites a tenir

**1. Une logique a chaque enregistrement de l'en-tete : une procedure, appelee des deux hooks
d'ecriture.** `ENT_Write_Av` part en creation et en validation, `ENT_Principale_Rewrite_Av` en
modification. C'est ce que fait le standard : `G1_ENT_Maj_EnCours`, la mise a jour de l'encours,
est appelee dans l'un et dans l'autre (`gtttpce000.dhsp`). Posee sur `ENT_Write_Av` seul, une
ecriture en base part a la creation de la piece et jamais quand on la reprend en modification --
sans message : l'essai le confirme.

**2. Pendant une validation, lire la piece d'origine dans `ENTOri`.** La nouvelle piece est dans
`ENT`, sans numero (`ENT.FullPino` vide) jusqu'a `ENT_Write_Av`. **Un calcul pose dans
`ENT_Chargement_Ap` ne part pas pendant la validation d'une commande en BL** (la seule validation
jouee) : le poser dans `ENT_Creation_Init`, garde par
`LireProgrammeFonction = C_Fonction_Validation` (le standard y teste la fonction six fois).
`ENT_Creation_Init` part deux fois en validation : ecrire ce calcul pour qu'il puisse s'executer
deux fois -- par affectation, sans cumul ni ecriture en base repetee.

Le mode ne suffit pas a reconnaitre une validation : dans `ENT_Creation_Init`, `ENT_Controle_Fin`
et `ENT_Write_Av`, `Flg.ProgrammeMode` vaut la creation (3) en validation comme en saisie ; seule
`LireProgrammeFonction` les distingue. Et dans `ENT_Modification_Av`, le mode vaut encore
l'interrogation (1) : un test `Flg.ProgrammeMode = C_Mode_Modification` y est faux. Pour lire
`Flg` dans une surcharge, l'y declarer comme le standard : `Public RecordDiva gtpmpce.IndicateursPiece Flg`
(`gtttpce000.dhsp`) -- l'essai l'a fait ; c'est la regle « redeclarer localement » de
[overwrite-pattern.md](overwrite-pattern.md).

**3. Pendant le controle, l'en-tete controle est celui de la memoire.**

- En creation et en validation, la piece n'a pas encore de numero (`ENT.FullPino` vide dans
  `ENT_Controle_Fin`), donc pas encore d'en-tete en base : le numero vient a `ENT_Write_Av`, apres le
  controle. Controler sur les records que le hook recoit : `ENT` pour l'en-tete.
- En modification, l'en-tete n'est pas encore reecrit quand le controle part
  (`ENT_Principale_Rewrite_Av` vient apres). Le standard relit l'en-tete en base pour comparer :
  dans `ENT_Controle_Fin`, `Seek_EntetePiece` sous `Flg.ProgrammeMode = C_Mode_Modification`.

**4. `ENT_Validation_Av` n'est pas le controle de fin.** Il part a l'entree en validation, sur la
piece d'origine, avant que la nouvelle piece existe. Le controle de fin d'une piece -- saisie, ou
issue d'une validation -- est `ENT_Controle_Fin`, qui part avant l'ecriture.

---

## Selection des pieces d'un traitement par lot

Exemple : l'impression des pieces par lot (programme `GTPP420_SQL`, traitement `GTTT420_SQL`).
Deux points ajoutent un critere de selection :

| Point | Ou | Forme | Recoit | Retour |
|---|---|---|---|---|
| `Selection_Entete` | le traitement que lance le menu : `gttt420_sql.dhsp`, `OverWrittenBy "GTUT420_SQL.dhop"` | `Public Function Int Selection_Entete(&entetepiece_loc)` -- « Selection des en-tetes » | le RecordSql `EntetePiece` (`gtrspce.dhoq`), par reference ; le standard y accumule ses criteres puis les pose par `.Where.AddCondition` | le standard rend 0 ; l'appelant (`BouclePrincipale` de `gtpp420_sql`, au graphe) est protege |
| `<Nom>_ReaderSelect_Av` | le hook du lecteur RecordSql, prefixe par le nom du RecordSql que lit le programme, pas par celui de l'instance ; exemple du standard, dans le traitement `rctt050_sql.dhsp` : `Facture_ReaderSelect_Av(&Facture)` ; la regle et sa mesure : [recordsql-advanced.md](recordsql-advanced.md). Le programme de l'impression par lot, `gtpp420_sql`, est protege : ses declarations ne sont dans aucun source livre | `Procedure` | l'instance | aucun |

**Lequel choisir** : le point d'accroche du RecordSql est le plus
optimise, puisque la requete SQL filtre ; mais tous les criteres ne s'y expriment pas. Un critere
qui ne s'exprime pas en SQL se pose dans la fonction de selection du traitement. Le nommage des
hooks du lecteur : [recordsql-advanced.md](recordsql-advanced.md).

**Un filtre ne se recopie pas d'un traitement a l'autre.** Deux programmes qui lisent le meme
RecordSql ne partagent pas leur point de selection : `gttt410` (integration comptable) n'a ni
variante `_sql` ni fonction `Selection_*`. Le filtre se reecrit dans le traitement que lance le
menu -- celui que nomme le choix de menu, voir [overwrite-pattern.md](overwrite-pattern.md),
section « Ou aller quand la cible est un `PP` ».

---

## Le verifier soi-meme sur un autre hook

- **Qui appelle** : le graphe. `get_call_graph(<traitement>, direction incoming)` rend
  `incoming_xmt_calls` ; la recette `xmt_callers_of` rend `total_appels` (la liste est-elle coupee
  ?) et `callee_file` (a quelle declaration le graphe rattache l'appel) -- skill
  `querying-diva-graph`, page `reference/cypher-recipes.md`. Le graphe dit qui appelle, pas sous
  quelle condition ni dans quel ordre.
- **Quand** : un essai. Cette carte vient d'une surcharge de chaque hook qui appelle le standard,
  rend son retour tel quel et ecrit une trace `G3_Log_Ano(9999, ...)` -- le hook, le mode, la
  fonction, le numero de piece d'`ENT` et d'`ENTOri` -- puis d'une creation, d'une modification et
  d'une validation dans l'ERP ; la trace se lit dans le livre de bord
  ([log-anomalies.md](log-anomalies.md)).
