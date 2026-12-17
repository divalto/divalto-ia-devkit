# Lexique metier -> technique DIVA / ERP Divalto Infinity

## Sommaire

- Principe
- Parametrage dossier (SOC.EntCodN, Soc_Gerer_*)
- Entites et tables (Client, Tiers, Etablissement, Dossier)
- Zooms SQL (grez002, a5rsrub, etc.)
- Modules Check (creation / controle / init des tiers)
- Reglement / Comptabilite
- DAV (devis / commande / facture / contremarque)
- Unites et conversion d'unites (achat / stock / vente, T005, UntFl)
- Contexte utilisateur (MZ.*, Give_ETS, fourchettes)
- Debogage -- ou trouver les erreurs
- Traitements automatiques -- filtres date dynamiques (MPVAR)
- Module Processus (OPEENT.ProcEtat, taches, suites)
- Taxes complementaires (ecotaxe, T100, ArtTax)
- Noms remplaces (code ecrit pour une version anterieure)
- Symptomes courants et pistes
- Comment enrichir ce lexique

---

Traduction des termes conversationnels (ceux qu'emploient les collaborateurs
en chat) vers les symboles techniques a grep dans le code du client (standard de sa version
et specifique). Ce lexique alimente l'etape 2 du skill `assisting-functional-question`.

La colonne « Fichier X.13 » dit ou le symbole se trouve **en X.13**. Dans une autre version,
le fichier ou la ligne peuvent differer, et un programme peut n'etre livre qu'en objet
(`gtpp150` : `.dhop` seul dans le pack X.13) : chercher le symbole, pas la ligne.

---

## Principe

Le collaborateur dit ce qu'il **voit** ou ce qu'il **fait** dans l'ERP
("j'active l'option", "je cree un client", "le zoom...").
Claude doit traduire chaque formulation en symboles DIVA grep-ables pour
localiser le code source responsable.

Une entree du lexique = un concept (gauche) + un ou plusieurs symboles techniques
(droite) + un fichier de reference ou le grep commence.

---

## Parametrage dossier

| Concept conversationnel | Symboles techniques | Commentaire |
|-------------------------|---------------------|-------------|
| "option dans le dossier" | `SOC.EntCodN(N) = 2` | Codage standard DIVA : EntCodN est un tableau de flags booleans (1 = non, 2 = oui) sur la table SOC |
| "case a cocher du dossier" | `SOC.<nom>Fl = Oui` | Option dossier Oui/Non propre de SOC, hors EntCodN (ex. `SOC.PuMemFl`, memorisation du prix d'origine, initialisee dans `Initialize_SOC_New`) ; une option ajoutee par une version : cf. P19 |
| "confidentialite des enregistrements" | `SOC.ConfEnr(N) = Oui` | Gestion de la confidentialite, active = Oui |
| "gestion des etablissements" | `Soc_Gerer_Etablissements` -> `SOC.EntCodN(22) = 2` | Prerequis de toutes les sous-options par etablissement |
| "gestion des tiers par etablissement" | `Soc_Gerer_Tiers_Etablissement` -> `SOC.EntCodN(24) = 2` | Prerequis : `EntCodN(22) = 2` |
| "gestion des commerciaux par etablissement" | `Soc_Gerer_Commerciaux_InterEtablissement` -> `SOC.EntCodN(48) = 2` | Prerequis : `EntCodN(22) = 2` |
| "gestion des autres tiers par etablissement" | `Soc_Gerer_AutreTiers_InterEtablissement` -> `SOC.EntCodN(49) = 2` | Prerequis : `EntCodN(22) = 2` |
| "etablissement gere comme une societe (compta)" | `SOC.EntCodN(97) = 2` | Paramétrage comptable |
| "inter-agences" | `Soc_Gerer_InterAgence` | Voir `cctm000.dhsp:1340` |
| "referencement client" | `Soc_Gerer_Referencement_Client` -> `SOC.EntCodN(31) = 2` ; `CLI.RfcCtrCod` | Option dossier + flag `RfcCtrCod` de la fiche client : les deux a Oui pour que le controle joue ; a la creation du client, `RfcCtrCod` recopie l'option (`Initialize_CLI_New`). Fonction de `gtpm000` (objet seul) : son lien avec la case du dossier se deduit du code qui l'entoure. Cf. P18 |
| "referencement fournisseur" | `Soc_Gerer_Referencement_Fournisseur` -> `SOC.EntCodN(32) = 2` ; `FOU.RfcCtrCod` | Idem cote fournisseur (`Initialize_FOU_New`), meme lien deduit. Ancien nom du controle dans le code d'un client : section Noms remplaces. Cf. P18 |

---

## Entites et tables

| Concept | Table SQL | DObj DIVA | Commentaire |
|---------|-----------|-----------|-------------|
| "client" | `CLIENT` | `CLI`, `Client` (RecordSql) | Type de tiers Ce1='3' |
| "prospect" | `PROSPECT` | `PRO` | Ce1='2' |
| "fournisseur" | `FOURNISSEUR` | `FOU` | Ce1='4' |
| "commercial" / "VRP" / "representant" | `TIERS` avec Ce1='5' | `VRP` | |
| "autre tiers" | `TIERS` avec Ce1='6' | `TIA` | |
| "individu" / "contact" | `TIERS` avec Ce1='7' | | Pas de gestion par etab |
| "etablissement" | `ETS` | `ETS`, `Etab`, `Etab_loc` | Table maitre des etablissements |
| "societe" / "dossier" | `SOC` | `SOC`, `Soc` | Table maitre du parametrage dossier |
| "contexte utilisateur" | n/a | `MZ.Dos`, `MZ.Etb`, `MZ.DosCpt` | Globales systemes |

---

## Zooms SQL

| Concept | Fichier X.13 | Symboles |
|---------|--------------|----------|
| "zoom client" / "zoom tiers" | `grez002_sql.dhsf` + `grtz002_sql.dhsp` | `ZoomDebut` |
| "rubriques zoom partagees A5" | `a5rsrub.dhsq` | `CLI_Equal_Etb`, `CLI_Between_Etb`, `CLI_Like_Etb`, equivalents pour Fournisseur/Prospect |
| "zoom etablissement" | `gtez026_sql.dhsf` + `gttz026_sql.dhsp` | |
| "zoom famille de reglement" | `rcez*.dhsf` | |
| "zoom inter-societe" | `gtez021_sql.dhsf` | |

---

## Modules Check (creation / controle / init)

| Concept | Symboles | Fichier X.13 |
|---------|----------|--------------|
| "creer un client" | `Initialize_CLI_New`, `Check_CLI_Field_*`, `Initialize_CLI_Key` | `gttmchkcli.dhsp` |
| "creer un prospect" | `Initialize_PRO_New`, `Check_PRO_Field_*`, `Initialize_PRO_Key` | `gttmchkpro.dhsp` |
| "creer un fournisseur" | `Initialize_FOU_New`, `Check_FOU_Field_*`, `Initialize_FOU_Key` | `gttmchkfou.dhsp` |
| "creer un etablissement" | `Initialize_ETS_New` | `gttmchkets.dhsp` |
| "creer un commercial" | `Initialize_VRP_New` | `gttmchkvrp.dhsp` |
| "creer un autre tiers" | `Initialize_TIA_New` | `gttmchktia.dhsp` |
| "article non reference" (saisie ou integration de piece) | `Find_ARTICLE_Fournisseur` (retour 4), `Find_ARTICLE_Client` (retour 4), `Find_ReapproFour`, `Find_RefClient` | `gttmchkart.dhsp`, `gttmchkrfo.dhsp`, `gttmchkrcl.dhsp` |

---

## Reglement / Comptabilite

| Concept | Fichier X.13 | Symboles |
|---------|--------------|----------|
| "reglement" / "encaissement" | `rctm000.dhsp` | |
| "famille de reglement" | `rctmrecouvrement.dhsp` | |
| "ecriture comptable" | `cctmecr.dhsp` | `EnteteDHb`, `DHBENT` |
| "lettrage" | `cctt026_sql.dhsp` (lettrage manuel) | |

---

## DAV (devis / commande / facture)

| Concept | Fichier X.13 | Symboles |
|---------|--------------|----------|
| "entete piece" | `gttmdhb000.dhsp` | `DHBENT`, `DHBChamp(*)`, `DHB_CHAMP_ETB` |
| "contremarque" | `gttmctm000.dhsp`, `gttmaction.dhsp` | `ActionERP_Contremarque_*` |
| "integration de pieces" / "integration facture fournisseur" | `gttt150.dhsp`, `gtee150.dhsf` | `Find_ReapproFour`, `Find_RefClient`, `Controle_Article_Externe` ; objet seul : `gtpp150`, `Accepter_GRREF` -- cf. P18 |
| "imprimer la facture" / "impression des pieces" | `gttmpce.dhsp`, `gttcpce000.dhsp` | `ModeReadImpr`, `Mode_Lecture_Impression`, `G4MouvementImpr` -- mode de lecture de l'impression, cf. P20 |
| "livraison" | | |
| "tarif" | `gttmtar*.dhsp` | |
| "facture integree en compta" (flag entete) | `gttmpce.dhsp` (`STA_ENT_Selection`, test `ENT.Ce2`) | `ENT.Ce2` = flag d'integration comptable de la facture, valeurs metier `' '` / `1` / `2` -- **sens hardcode cote code, NON inferable du dico ni d'un multichoix** |

> **⚠️ Piege : les `Ce<n>` d'entete DAV sont polysemiques et leur sens est souvent HARDCODE dans le code** (pas dans le dico, pas dans le multichoix bindé). Ex. `ENT.Ce2` = flag d'integration comptable ; **ne pas** deduire son sens du multichoix `STATUSENT_C2`, qui est bindé sur **`ENT.Status`** (statut de preparation) et **pas** sur `Ce2`. Devant un `Ce<n>` d'entete : chercher son usage reel dans le code (`grep ENT.Ce<n>`) plutot que de se fier a un multichoix qui porte sur un autre champ.

---

## Unites et conversion d'unites (achat / stock / vente)

Une ligne de piece porte une seule unite de quantite (`G1T1.VenUn` en saisie, `MOUV.VenUn` en
table), en achat comme en vente : les quantites commandee, livree et facturee sont dans cette
unite. `RefQte` est la quantite de la ligne en unite de reference (`RefUn`), calculee par le
coefficient de la table des unites.

| Concept | Fichier X.13 | Symboles |
|---------|--------------|----------|
| "unite de stock" / "unite de reference" | `gtfdd.dhsd` | `ART.RefUn`, `ART.StUn`, `MOUV.RefUn`, `MOUV.RefQte` |
| "unite d'achat" / "unite de vente" (fiche article) | `gtfdd.dhsd` | `ART.AchUn`, `ART.VenUn`, `ART.AchUnRef`, `ArtUnTie.AchUn` |
| "unite de la ligne" / "unite de mouvement" | `gtttpce000.dhsp` | `G1T1.VenUn`, `MOUV.VenUn` ; ligne fournisseur : `ArtUnTie.AchUn`, a defaut `ART.AchUn` (`G1T1_ART_Init`) |
| "changer l'unite sur la ligne" | `gtttpce000.dhsp`, `gteepce000.dhsf` | `G1T1_Traitement_Champ_Unite_1_Ap` (appelle `Convertir_Qte_Refqte`), `Champ_Un_1_Av` (seul refus : validation de BL en facture, ligne existante) |
| "coefficient de conversion" / "table des unites" | `gttmchkt005.dhsp` | `T005.UnCoe` (cle `Ref`, `Sref1`, `Sref2`, `VenUn`, `RefUn`), `Load_T005_GrRef` (article, puis generique `Ref = ' '`), `Seek_Unite` |
| "convertir une quantite en unite de reference" | `gttm000.dhsp` | `Convertir_Qte_Refqte` (0 ok ; 1 coefficient absent, `RefQte` recoit la quantite non convertie ; 2 depassement), `Convertir_Refqte_Qte` |
| "fenetre de conversion d'unites" | `gteepce000.dhsf`, `gtez154_sql.dhsf` | `UntFl` (champ du type d'article `T114`, pas de l'article ; case du masque des types d'article), `gtPceUnt`, `Calcul_Conversion_VenUn_OrgUn`, `Champ_Qte_4_Ap` (quantite destination) et `Champ_Qte_5_Ap` (validation en facture) si la quantite de ligne vaut 0, `Champ_QteIni_1_Ap` (arrondi `ART.QteMin` / `ART.QtePar`) |
| "unite par defaut en saisie" | `gtfdd.dhsd` | `ArtUnTie.UnTypFl`, `G1T1.UnTyp` |
| "controle des unites renseignees sur l'article" | `gtfdd.dhsd` | `ART.CtrlUniteFl` |

Messages : 1105 et 2919 (coefficient inexistant ou nul), 1123 (unite inexistante), 2222
(depassement de capacite), 2223 (article gere par serie : l'unite de ligne est ramenee a l'unite de
reference), 2359 / 2267 (arrondi `QteMin` / `QtePar`).

---

## Contexte utilisateur

| Concept | Symbole | Fichier de reference |
|---------|---------|----------------------|
| "l'utilisateur connecte" | `System.User`, `Utilisateur` | `divaltouserdrt_sql.dhsp` |
| "dossier courant" | `MZ.Dos` | Initialise dans `DOS_1_Ap` |
| "etablissement courant" | `MZ.Etb` | Initialise dans `DOS_1_Ap` via `Find_Ets_Premier` |
| "dossier comptable courant" | `MZ.DosCpt` | Initialise dans `DOS_1_Ap` |
| "commercial associe a l'utilisateur" | `Util.ReprUser`, `Commercial.SalCod` | |
| "autorisation sur etablissement" | `Give_ETS(Etab, code_etb)`, `G3_Protection(Conf)` | `gttmchkets.dhsp` |
| "fourchettes de tiers par etab" | `ETS.Tiers1(n)`, `ETS.Tiers2(n)` -- n = 1 prospects, 2 clients, 3 fournisseurs | Charges dans `grtz002_sql.dhsp:247` |

---

## Debogage -- ou trouver les erreurs

Reflexes quand « ca ne marche pas » sans message clair (verify-actions).

| Situation | Ou regarder | Details |
|-----------|-------------|---------|
| Plantage sans message / traitement automatique ou de nuit / process sans IHM | **`ferror.log`** | Journal technique des erreurs runtime (alimente par `ErrorFatal`, `SystemLogWrite`...). Chemin par defaut `C:\Divalto\DivaltoLog\ferror.log` -- **configurable** via `ServeurLog` dans `divalto.ini`. 1er reflexe quand il n'y a pas d'IHM pour afficher l'erreur. |
| Erreur / alerte **metier** pendant un traitement | **table SQL `M8`** (livre de bord) | Entite `LIVREDEBORD` (dico `A5DD.DHSD`). A lire sans filtre de niveau : une trace ecrite par `G3_Log_Ano(9999, ...)` arrive au niveau 2 (lecture : skill `querying-client-sql`, page `reference/livre-de-bord.md`). Complement de `ferror.log` (qui, lui, est technique). |

> Interroger `M8` suppose une connexion SQL client resolue : c'est le ressort de `understanding-integrator-workspace` (`sql-resolution.md`, R-7 a R-12) -- pas de ce skill.

---

## Traitements automatiques -- filtres date dynamiques (MPVAR)

| Situation | Mecanisme | Details |
|-----------|-----------|---------|
| "le filtre date de mon traitement auto ne prend pas les bonnes dates" / plage glissante | **MPVAR** (parametres variables du traitement) | Un critere date d'un traitement automatique peut etre stocke **non comme une date fixe mais comme une formule** evaluee a l'execution (plage glissante), aboutissant in fine a la fonction native `Hdate([date],[op_jour],[op_mois],[op_annee])`. **Verifier MPVAR** pour voir si le critere est une formule dynamique plutot qu'une date figee. |

> **Prudence** : la fonction de formule et son mapping de parametres exact **ne sont pas verifiables sur le snapshot du graphe** ; seule `Hdate` est confirmee comme fonction native. Documenter le **mecanisme** (formule dynamique MPVAR -> `Hdate`), pas une signature figee.

---

## Module Processus (moteur operationnel)

Les sources du moteur de processus (`sppm000`, `spppwebscru`) ne sont livrees qu'en objet
(`.dhop`) dans le pack X.13 : leurs fonctions se nomment, leurs lignes ne se citent pas. Le reste
(constantes, RecordSql, zooms) est livre en source.

| Concept | Symboles | Fichier X.13 |
|---------|----------|--------------|
| "processus operationnel" | `OPEENT.ProcNo`, `OPEENT.ProcEtat`, table `SOPEENT` | `sprsope.dhsq` (RecordSql `OPEENT`) |
| "etat du processus" | `OPEENT.ProcEtat` ; `Processus_Operationnel_Etat_Encours` (1), `_Suspendu` (2), `_Fini` (3), `_Erreur` (4), `_NonValide` (5), `_Annule` (6) | `sptc000.dhsp` |
| "etat de la tache" | `SOPETACHE.TacheEtat` ; `Tache_Etat_Termine` (6) et `Tache_Etat_Fini` (7) sont deux etats distincts | `sptc000.dhsp` |
| "suite de fin de processus" | `SMODTACSUI.SuiteTyp` ; `SuiteTyp_Fin` (7), `SuiteTyp_Fin_Relance` (8) -- libelle « Fin de processus » | `sptc000.dhsp`, `sptmweb.dhsp` |
| "terminer le processus" (moteur, objet seul) | objet seul : `SP_Processus_Finir`, `SP_Processus_finir_tache`, `Declencher_tache_suivante` | `sppm000.dhop`, `spppwebscru.dhop` |

---

## Taxes complementaires (ecotaxe, eco-contribution, DEEE)

L'ecotaxe est une seule taxe, qu'elle porte sur une ligne de piece ou sur une ligne de ticket de
caisse. Son parametrage est commun : la table des taxes `T100` (code taxe, date d'effet, montant
`DeeePu`, unite `DeeeUn`) et le rattachement article -> code taxe `ArtTax`, lus par le RecordSql
`EcoTaxeArticle` a la date de la piece. Le montant et l'unite ne sont plus sur la ligne de
mouvement : `Rechercher_EcoTaxe_G1T1` (`gttmpce.dhsp`) a un corps vide.

| Concept | Symboles | Fichier X.13 | Commentaire |
|---------|----------|--------------|-------------|
| "taxe complementaire" / "ecotaxe" / "eco-contribution" / "deee" | `T100`, `ArtTax`, `EcoTaxeArticle`, `PceTax`, `MouvTax`, `ENT.TaxCplFFl`, `Soc_Calculer_EcoTaxes`, `EcoTaxeArticle_Selection_Av`, `Charger_TaxesComplementaires_Av`, `Traiter_EcoTaxes`, `Calculer_Montant_Deee`, `Calculer_MontantTaxeComplementaire`, `P1T1.DeeePu`, `FabDisTaxeCpl` ; objet seul : `Initialisation_Saisie_TaxesCpl`, `Charger_TaxesComplementaires` | `gtrsart.dhsq`, `gtttpce000.dhsp`, `gttmpce.dhsp`, `pvtt001.dhsp`, `gttmfabdis.dhsp` | Ligne de piece : points de surcharge livres en source `EcoTaxeArticle_Selection_Av` (filtre pays), `Charger_TaxesComplementaires_Av` ; calcul `Traiter_EcoTaxes`, `Calculer_Montant_Deee` (seulement si `Soc_Calculer_EcoTaxes`) ; ajout a la ligne par `Initialisation_Saisie_TaxesCpl` (saisie de la reference, changement de tarif) et `Charger_TaxesComplementaires` (chargement de la piece), dans `gtpppce000` / `gtpmpce000`. Ligne de ticket : `Calculer_MontantTaxeComplementaire`, appele par la recherche de tarif du ticket (`pvtt001.dhsp`). Import du catalogue FAB-DIS : `FabDisTaxeCpl` (rubrique 04_REGLEMENTAIRE). `ENT.TaxCplFFl` = taxes complementaires sur pieces financieres |

---

## Noms remplaces (code ecrit pour une version anterieure)

Un nom lu dans le code d'un client -- son specifique, une surcharge -- peut ne plus exister dans le
standard de la version cible : le standard l'a remplace. Chercher ici l'**ancien** nom. La colonne
« Verifie en » donne la version ou le remplacant a ete lu : dans la version du client, verifier
que le remplacant existe (chercher le symbole) et lire sa signature avant de convertir un appel --
les parametres ne sont pas les memes. Le standard montre souvent la conversion : l'ancien appel
laisse en commentaire juste au-dessus du nouveau.

| Ancien nom | Remplacant | Verifie en | Fichier | Commentaire |
|------------|------------|------------|---------|-------------|
| "Recherche_RFO" | `Find_ReapproFour` | X.13 | `gttmchkrfo.dhsp` | Referencement fournisseur (cf. P18). Le commentaire qui precede `Find_ReapproFour` le dit : « doit pouvoir remplacer recherche_rfo et recherche_reapprofour ». Appels convertis : `cotm000.dhsp`, `ggtmcol000.dhsp` |
| "Recherche_ReapproFour" | `Find_ReapproFour` | X.13 | `gttmchkrfo.dhsp` | Meme remplacant, meme commentaire |
| "Recherche_RCL" | `Find_RefClient` | X.13 | `gttmchkrcl.dhsp` | Referencement client (cf. P18). Appels convertis : `cotm000.dhsp`, `dotm000.dhsp` |

---

## Symptomes courants et pistes

| Symptome conversationnel | Pistes immediates |
|--------------------------|-------------------|
| "je ne vois plus les X dans le zoom" | Filtrage par contexte utilisateur (`MZ.Etb`, `MZ.Dos`), reprise des donnees existantes |
| "X ne fonctionne plus comme avant, j'ai change une option" | Prerequis de l'option (chaine `SOC.EntCodN(N)` + `ConfEnr(N)`) |
| "X ne s'enregistre pas" | Module check : la validation rejette silencieusement (`Check_*_Field_*` avec `Message_*`) |
| "impossible de creer Y" | Module check `Initialize_<E>_New` + conditions `Field_*` |
| "l'option est activee mais rien ne change" | Restart de tache requis ? Recompilation ? Ordre d'init dans `DOS_1_Ap` ? |
| "acces refuse / confidentialite" | `SOC.ConfEnr(N)`, `G3_Protection`, droits utilisateur |
| "ca a plante sans message" / "le traitement de nuit a echoue" | `ferror.log` (technique) puis table `M8` livre de bord (erreurs metier) -- cf. section Debogage |
| "mon filtre date d'un traitement auto ne renvoie rien" | Critere date = formule dynamique dans MPVAR (plage glissante -> `Hdate`) ? -- cf. section Traitements automatiques |
| "le processus reste en cours" | `OPEENT.ProcEtat` = 1 sans transition vers la fin : suite `SuiteTyp_Fin` absente du modele, tache soeur ouverte -- cf. section Module Processus et pattern P15 |
| "traitement lance en arriere-plan, etat fige" | `ProgramCall` en mode `CALL_NOWAIT` -- l'etat n'est remis a jour que par la tache lancee : qui ecrit l'etat final ? -- cf. catalogue de patterns, P16 |
| "numerotation impossible" | `Initialize_<E>_Key`, `Cli_Next_Numero`, `ETS.ClNo`, `SOCNO.ClNo` -- cf. P17 du catalogue |
| "max pool size was reached" / "pool de connexions" / "0x302d" | `ReaderOpen_<RecordSql>`, `ReaderSelect_<RecordSql>`, `ReaderClose_<RecordSql>` -- un Reader ouvert puis abandonne avant la fin de sa lecture, dans un code qui se repete (bloc de detail, boucle), surcharges du specifique comprises -- cf. P12 du catalogue |
| "plus alimente depuis la migration" / "ne marche plus depuis la montee de version" | Option dossier ajoutee par la nouvelle version, a Non par defaut (`SOC.<nom>Fl`) ; notes de version -- cf. P19 |
| "menu grise" / "choix de menu sans effet" | `XmeMenuEnableItem`, `XmeMenuValidateItem`, `warret`, `wid_ressource`, `Harmony.DataArret` -- bloc `[menu]` du masque ; ne jamais conclure « non implemente » -- cf. P7 |
| "commander dans une unite et receptionner dans une autre" | Une ligne n'a qu'une unite de quantite (`G1T1.VenUn`) ; seul verrou de saisie : `Champ_Un_1_Av` (validation de BL en facture) ; le changement est aussi refuse si le coefficient manque ou deborde, ou si l'article est gere par serie (`G1T1_Traitement_Champ_Unite_1_Ap`) ; mecanisme le plus proche : fenetre de conversion (`UntFl` du type d'article `T114`) + coefficient `T005.UnCoe`, si la quantite de ligne vaut 0 -- `gteepce000.dhsf` -- cf. section Unites |
| "coefficient inexistant ou nul" | `T005.UnCoe` absent pour (`VenUn`, `RefUn`), sur l'article et en generique : `Convertir_Qte_Refqte` rend 1 -- `gttm000.dhsp` -- cf. section Unites |
| "juste en premiere-page, faux au-dela" / "cumul remis-a-zero au saut-de-page" | Traitements Avant et Apres d'un bloc de masque d'impression rejoues a chaque impression du bloc : `chainage`, `debordement`, `diva_avant`, `diva_apres` du `[bloc]` ; gardes du standard `SYSTEM.ZPAGE`, booleen de premiere impression -- cf. P21 |
| "ce flag Ce<n> ne veut pas dire ce que le multichoix affiche" | Sens hardcode cote code -- `grep ENT.Ce<n>` ; ne pas se fier au multichoix (souvent bindé sur un autre champ, ex. Status) -- cf. section DAV |

---

## Comment enrichir ce lexique

Ce lexique est livre avec le plugin : il ne se modifie pas chez le collaborateur. Un concept
nouveau se propose par une entree de `RETEX-skills.md` (categorie SUGGESTION ; regles communes :
`SKILL.md`, section « Enrichissement continu ») :
1. Le **concept conversationnel**, dans les mots du collaborateur : un libelle absent de la page
2. Le **symbole technique** du standard livre qui a permis de debloquer, le fichier ou il a ete
   lu, la version, et l'ecran ou le programme ou il a ete vu
3. La ligne de table proposee, au format de la section ou elle entre -- ou, si aucune ne convient,
   le titre de la section a creer
4. Un nom lu dans le code d'un client et remplace dans le standard : une ligne de « Noms
   remplaces » (ancien nom, remplacant, version ou le remplacant a ete lu)

Objectif : couvrir les 80% des questions recurrentes en < 50 concepts.
