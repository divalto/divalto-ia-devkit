# Points d'accroche de l'impression d'une piece

Ce qui existe, et ce qui n'existe pas, pour intervenir a l'impression d'une piece. Sources : les
sources livrees du standard X.13 (declarations, appels depuis le code livre), le graphe
`diva-mcp` (appels depuis le moteur d'impression, protege) et la documentation Divalto. Le moteur,
`Piece_Imprimer` (`gtpmpce.dhsp`), est protege : son corps ne se lit pas, et cette page ne dit pas
ce qu'il fait d'un retour. Le sens d'un retour est fixe par l'appelant : voir
[harmony-events.md](harmony-events.md), section « Retour d'un hook `Function Char` ».

## Contenu

- Ce qui n'existe pas : un point qui refuse l'impression
- Ce qui existe en amont : la selection de l'impression par lot
- Qui lance l'impression
- Les 60 points `Piece_Imp_*`

---

## Ce qui n'existe pas : un point qui refuse l'impression

- **Aucun des 60 points `Piece_Imp_*` n'est declare comme un refus de l'impression.** Mesure sur
  les sources livrees : 50 procedures, donc sans retour, et 10 fonctions dont aucun commentaire ne
  dit un refus de l'impression (tri d'une liste, regroupement de lignes, edition d'un bloc...). Des
  fonctions rendent `'N'` : `Piece_Imp_Traiter_Une_Ligne_Devis`
  (`ggttdto001.dhsp`, « pour impression des lignes d'offres ») rend `'N'` quand le resultat de
  l'offre est refuse (`DTSynOffEpx.ResultatTyp in (C_RESULT_REFUSEE)`), `'O'` sinon ; son appelant
  est `Piece_Imp_Traiter_Une_Ligne`, dans le moteur protege -- ce qu'il fait de ce `'N'` n'est pas
  dans cette page. Tableau complet plus bas.
- **`Piece_Imp_Document_Av`**, le plus en amont, est une procedure sans parametre ni retour
  (`gttmpce.dhsp`, « avant debut document - correspond a la reservation de l'imprimante »),
  appelee par `Piece_Imprimer` (graphe).
- **Un masque d'impression n'abandonne pas le document.** Apres un point de traitement, il ne
  connait que trois valeurs de `Harmony.Retour` : `XMINEXT_DEFAUT` (imprimer le bloc courant, ou
  poursuivre), `XMINEXT_SAUT_BLOC` (annuler l'impression du bloc courant) et `XMINEXT_AUTRE_BLOC`
  (imprimer un autre bloc a la place, ou en plus) -- documentation Divalto, page « Retour a
  l'impression apres un point de traitement ». Aucune n'arrete le document.

Le moteur appelle aussi cinq fonctions surchargeables de `gttmpce.dhsp` qui ne sont pas des
`Piece_Imp_*` : `Recherche_Pied_Pce`, `Piece_Charger_Adresse`, `Client_EstOrganismePublic`,
`Piece_GenererPdfSigne`, `Piece_EnvoyerPdfSigne_API` (graphe, appels statiques depuis
`Piece_Imprimer`). Ce qu'il fait de leur retour est dans son corps, protege : ce ne sont pas des
points de refus documentes, et cette page ne les presente pas comme tels.

Quand une demande suppose un tel point (« refuser l'impression d'une piece non conforme »), la
reponse est « ce point n'existe pas », avec ce qui precede ; et ce qui existe se trouve en amont,
ci-dessous.

---

## Ce qui existe en amont : la selection de l'impression par lot

L'impression des pieces par lot (programme `GTPP420_SQL`, que lancent les choix « Impression
des ... » du menu livre) passe par deux points du traitement `gttt420_sql.dhsp`
(`OverWrittenBy "GTUT420_SQL.dhop"`) :

| Point | Forme | Ce que le standard y fait | Appele par (graphe) |
|---|---|---|---|
| `Selection_Entete` | `Function Int` | pose les criteres de selection des en-tetes sur le RecordSql `EntetePiece` ; rend 0 | `BouclePrincipale` de `gtpp420_sql` |
| `Traitement_impression_av` | `Function Char` | commentaire « traitement avant selection » : rend `'O'` quand la piece repond aux criteres de la selection (statut, origine, tiers), `'N'` sinon | `Imprimer_Une_Piece` de `gtpp420_sql` |

Ces points n'existent que dans ce traitement : au graphe, aucun des 27 autres fichiers qui
appellent `Piece_Imprimer` n'appelle `Traitement_impression_av`. La variante historique
(`GTPP420`, traitement `gttt420.dhsp`) porte `ENT_Critere` (« Selection des en-tetes ») ; le graphe
lui rattache aussi, par le nom seul, des appels de `gtpp430`, `gtpp435` et `gtpp436`, alors que
`gttt430`, `gttt435` et `gttt436` declarent chacun un `ENT_Critere`. Laquelle des deux variantes
sert : celle que lance le choix de menu, voir [overwrite-pattern.md](overwrite-pattern.md),
section « Ou aller quand la cible est un `PP` ». Ajouter un critere de selection :
[points-accroche-piece.md](points-accroche-piece.md), section « Selection des pieces d'un
traitement par lot ».

---

## Qui lance l'impression

`Piece_Imprimer` a **34 routines appelantes dans 28 fichiers** (graphe X.13, appels statiques). Un
seul de ces fichiers est livre, `gttt545.dhsp` (`Integration_BL_Ap`) ; les 27 autres sont des
modules proteges.

| Fichier | Routine(s) appelante(s) |
|---|---|
| `gappgpa100.dhsp` | `Facturation_Imprimer` |
| `ggppdto001.dhsp` | `Devis_Imprimer` |
| `ggppsti100.dhsp` | `STR_Imprimer_Cde` |
| `ggppsti110.dhsp` | `BL_TransfertDepot_Fournisseur_Enregistrer`, `Cmd_Interne_WMS_Enregistrer` |
| `ggppsti120.dhsp` | `BL_Interne_Envoi_Enregistrer`, `BL_Interne_Retour_Enregistrer`, `Cmd_Interne_WMS_Enregistrer` |
| `ggppsti300.dhsp` | `Imprimer_Piece` |
| `ggppstr100_sql.dhsp` | `STR_Imprimer_Cde` |
| `ggppstr110.dhsp` | `BL_Fournisseur_Enregistrer`, `Cmd_Interne_WMS_Enregistrer` |
| `ggppstr120.dhsp` | `BL_Fournisseur_Envoi_Enregistrer`, `BL_Fournisseur_Retour_Enregistrer`, `Cmd_Interne_WMS_Enregistrer` |
| `ggppstr300_sql.dhsp` | `Imprimer_Piece` |
| `ggppstr500.dhsp` | `STR_Imprimer_Cde` |
| `gtpp240_sql.dhsp` | `Traiter_Facture_Pied` |
| `gtpp300_sql.dhsp` | `Imprimer_Piece` |
| `gtpp420.dhsp` | `Traiter_Impression` |
| `gtpp420_sql.dhsp` | `Traiter_Impression` |
| `gtppbex100.dhsp` | `CaseCommun` |
| `gtppbex300.dhsp` | `Imprimer_BL` |
| `gtppctm200.dhsp` | `BL_Client_Valider` |
| `gtppdtrfa200.dhsp` | `Impression_Facture` |
| `gtppgim010.dhsp` | `PieceImprimer` |
| `gtppgim300.dhsp` | `BL_Imprimer` |
| `gtpppceexp_sql.dhsp` | `Imprimer_Piece_Select` |
| `gtpppmom001.dhsp` | `Saisie_Page_15_Imprimer_Piece` |
| `gtppslr002.dhsp` | `BL_Imprimer` |
| `gtppstn100.dhsp` | `STN_Imprimer_Cde` |
| `gttt545.dhsp` | `Integration_BL_Ap` |
| `wmpm000.dhsp` | `Piece_Imprimer_WMS` |
| `wmpprf004.dhsp` | `ImprimerPiece` |

---

## Les 60 points `Piece_Imp_*`

Declares dans les sources livrees : 59 dans `gttmpce.dhsp` (`OverWrittenBy "GTUMPCE.dhop"`), 1 dans
`ggttdto001.dhsp`. « Appels dans les sources livrees » compte les sites d'appel hors commentaire :
dans le code `[diva]` des masques d'impression `.dhsi` du standard, ou dans les modules.
« Appelants au graphe » nomme les routines qui l'appellent hors masques -- dans le moteur protege
`gtpmpce.dhsp`, ou dans `gttmpce.dhsp`. `Piece_Imp_Cumul_Taxe_Total` est declare dans les sources
livrees mais absent du graphe interroge : quand les deux different, les sources livrees font foi.

| Point d'accroche | Genre | Appels dans les sources livrees | Appelants au graphe (hors masques) |
|---|---|---|---|
| `Piece_Imp_Allo_Imprimer` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imprimer` |
| `Piece_Imp_AlloGrp_Imprimer` (`gttmpce.dhsp`) | `Procedure` | modules : 3 site(s) | `gttmpce.dhsp:Piece_Imp_Allo_Imprimer` |
| `Piece_Imp_Ap` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imprimer` |
| `Piece_Imp_Bl_Debut` (`gttmpce.dhsp`) | `Procedure` | aucun appel trouve, ni ici ni au graphe | -- |
| `Piece_Imp_Bl_Fin` (`gttmpce.dhsp`) | `Procedure` | masques d'impression : 92 site(s) | -- |
| `Piece_Imp_Bloc_Ctm_Av` (`gttmpce.dhsp`) | `Procedure` | masques d'impression : 4 site(s) | -- |
| `Piece_Imp_Bloc_Entete_Ap` (`gttmpce.dhsp`) | `Procedure` | masques d'impression : 56 site(s) | -- |
| `Piece_Imp_Bloc_Entete_Av` (`gttmpce.dhsp`) | `Procedure` | masques d'impression : 56 site(s) | -- |
| `Piece_Imp_Calcul_Report` (`gttmpce.dhsp`) | `Procedure` | modules : 2 site(s) | `gttmpce.dhsp:Piece_Imp_Ligne_Ap`, `gttmpce.dhsp:Piece_Imp_Ligne_Cpl` |
| `Piece_Imp_Calculer_QuantiteCde` (`gttmpce.dhsp`) | `Procedure` | aucun appel trouve, ni ici ni au graphe | -- |
| `Piece_Imp_Cde_Debut` (`gttmpce.dhsp`) | `Procedure` | aucun appel trouve, ni ici ni au graphe | -- |
| `Piece_Imp_Cde_Fin` (`gttmpce.dhsp`) | `Procedure` | masques d'impression : 92 site(s) | -- |
| `Piece_Imp_Cgv` (`gttmpce.dhsp`) | `Procedure` | masques d'impression : 42 site(s) | -- |
| `Piece_Imp_Cgv_Ap` (`gttmpce.dhsp`) | `Procedure` | masques d'impression : 42 site(s) | -- |
| `Piece_Imp_Composant_Av` (`gttmpce.dhsp`) | `Procedure` | masques d'impression : 92 site(s) | -- |
| `Piece_Imp_Controle_Vtl_Perso` (`gttmpce.dhsp`) | `Function Char` | aucun appel trouve, ni ici ni au graphe | -- |
| `Piece_Imp_Cumul_Taxe` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imp_Traiter_Ligne`, `gtpmpce.dhsp:Piece_Imp_Traiter_Une_Ligne` |
| `Piece_Imp_Cumul_Taxe_Total` (`gttmpce.dhsp`) | `Procedure` | aucun appel trouve, ni ici ni au graphe | absent du graphe |
| `Piece_Imp_Date_factureAssociee` (`gttmpce.dhsp`) | `Procedure` | modules : 1 site(s) | `gttmpce.dhsp:Piece_Imp_Entete_Av` |
| `Piece_Imp_Document_Ap` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imprimer` |
| `Piece_Imp_Document_Av` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imprimer` |
| `Piece_Imp_Echeance` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imp_Traiter_Pied` |
| `Piece_Imp_EcoTaxes` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imp_Imprimer_Ligne` |
| `Piece_Imp_Ecotaxes_Av` (`gttmpce.dhsp`) | `Function Int` | modules : 3 site(s) | -- |
| `Piece_Imp_Ecotaxes_Ligne_Av` (`gttmpce.dhsp`) | `Procedure` | modules : 1 site(s) | `gttmpce.dhsp:Traiter_EcoTaxes` |
| `Piece_Imp_Entete_Av` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imprimer` |
| `Piece_Imp_EST_STI` (`gttmpce.dhsp`) | `Function Char` | aucun appel trouve, ni ici ni au graphe | -- |
| `Piece_Imp_Fct_Info_Cli` (`gttmpce.dhsp`) | `Function Int` | modules : 1 site(s) | `gttmpce.dhsp:Piece_Imp_Entete_Av` |
| `Piece_Imp_G4MVTL_Insertion` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imp_Charger_Vtl` |
| `Piece_Imp_G4T1_Write_Av` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imp_Imprimer_Ligne` |
| `Piece_Imp_Imprimer_Ligne_Attributs_Cfg` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imp_Imprimer_Ligne` |
| `Piece_Imp_Ligne_Achat_Av` (`gttmpce.dhsp`) | `Procedure` | masques d'impression : 21 site(s) | -- |
| `Piece_Imp_Ligne_Ap` (`gttmpce.dhsp`) | `Procedure` | masques d'impression : 3 site(s) | -- |
| `Piece_Imp_Ligne_Cpl` (`gttmpce.dhsp`) | `Procedure` | masques d'impression : 181 site(s) | -- |
| `Piece_Imp_Ligne_CplSousRef` (`gttmpce.dhsp`) | `Procedure` | masques d'impression : 89 site(s) | -- |
| `Piece_Imp_Ligne_Cumul` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imp_Traiter_Une_Ligne` |
| `Piece_Imp_Ligne_Read_Ap` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imp_Imprimer_Ligne` |
| `Piece_Imp_Ligne_Rupture` (`gttmpce.dhsp`) | `Function Char` | -- | `gtpmpce.dhsp:Piece_Imp_Traiter_Une_Ligne` |
| `Piece_Imp_Ligne_Secable` (`gttmpce.dhsp`) | `Function Int` | modules : 2 site(s) | -- |
| `Piece_Imp_Ligne_Vente_Av` (`gttmpce.dhsp`) | `Procedure` | masques d'impression : 71 site(s) | -- |
| `Piece_Imp_Mention_Garantie` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imprimer` |
| `Piece_Imp_Mentions_CERFA` (`gttmpce.dhsp`) | `Procedure` | modules : 1 site(s) | `gttmpce.dhsp:Piece_Imp_Entete_Av` |
| `Piece_Imp_Mentions_Obligatoires` (`gttmpce.dhsp`) | `Procedure` | modules : 1 site(s) | `gttmpce.dhsp:Piece_Imp_Entete_Av` |
| `Piece_Imp_Offre_Decomposition` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imp_Imprimer_Ligne` |
| `Piece_Imp_Offre_Qte_Affectation` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imp_Imprimer_Ligne` |
| `Piece_Imp_Reglement_Imprimer` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imprimer` |
| `Piece_Imp_Reliquat_Av` (`gttmpce.dhsp`) | `Procedure` | masques d'impression : 29 site(s) | -- |
| `Piece_Imp_RemisesAttribuees` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imp_Imprimer_Ligne` |
| `Piece_Imp_Rewrite_ENT` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imp_Traiter_Pied` |
| `Piece_Imp_Stn_Nomenclature` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imp_Imprimer_Ligne` |
| `Piece_Imp_Traite` (`gttmpce.dhsp`) | `Procedure` | masques d'impression : 2 site(s) | -- |
| `Piece_Imp_Traiter_Ligne_Ap` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imp_Traiter_Ligne` |
| `Piece_Imp_Traiter_Pied_av` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imp_Traiter_Pied` |
| `Piece_Imp_Traiter_Une_Ligne_Av` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imp_Traiter_Une_Ligne` |
| `Piece_Imp_Traiter_Une_Ligne_Devis` (`ggttdto001.dhsp`) | `Function Char` | -- | `gtpmpce.dhsp:Piece_Imp_Traiter_Une_Ligne` |
| `Piece_Imp_Tri_Liste_alo` (`gttmpce.dhsp`) | `Function Long` | modules : 1 site(s) | `gttmpce.dhsp:Piece_Imp_Allo_Imprimer` |
| `Piece_Imp_Tri_Liste_Vtl` (`gttmpce.dhsp`) | `Function Long` | -- | `gtpmpce.dhsp:Piece_Imp_Traiter_Une_Ligne`, `gtpmpce.dhsp:Piece_Imprimer` |
| `Piece_Imp_Tri_Liste_Vtl_Manutcod` (`gttmpce.dhsp`) | `Function Long` | -- | `gtpmpce.dhsp:Piece_Imp_Traiter_Une_Ligne` |
| `Piece_Imp_TTC_Pied` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imp_Traiter_Pied` |
| `Piece_Imp_Vtl_LotFabrique` (`gttmpce.dhsp`) | `Procedure` | -- | `gtpmpce.dhsp:Piece_Imp_Imprimer_Ligne` |
