# Patterns de causes frequentes -- Catalogue

## Sommaire

- P1 -- Option activee, prerequis manquant
- P2 -- Filtrage par contexte utilisateur
- P3 -- Donnees historiques non reprises
- P4 -- Fourchettes par etab mal parametrees
- P5 -- Confidentialite / autorisation
- P6 -- Valeur silencieuse rejetee par le module check
- P7 -- Menu ou ecran cache conditionnellement
- P8 -- Ordre d'initialisation des globales
- P9 -- Surcharge (OverWrittenBy) dans un sous-projet
- P10 -- Moulinette / traitement de nuit pas execute
- P11 -- Filtre date dynamique d'un traitement (MPVAR)
- P12 -- Fuite de ressources RecordSql Reader (pool de connexions)
- P13 -- Obligatoire a l'import, facultatif en saisie manuelle
- P14 -- Case a cocher ou multichoix teste a l'envers de son libelle
- P15 -- Etat d'instance non clos faute de transition declenchee
- P16 -- Etat fige « En cours » apres un lancement detache
- P17 -- Numerotation automatique impossible : un code retour que personne n'affiche
- P18 -- Article non reference : controle du referencement client / fournisseur
- P19 -- Champ standard conditionne par une option dossier ajoutee par une version
- P20 -- Mode de lecture introduit par une version : le specifique n'est plus sur le chemin
- P21 -- Edition juste sur une page, fausse au-dela : un traitement Avant ou Apres de bloc rejoue a chaque impression
- Comment enrichir ce catalogue

---

Catalogue des **patterns de causes** recurrents pour les questions fonctionnelles.
Chaque pattern propose :
- une **signature** (symptome + declencheur)
- les **symboles techniques** a chercher
- le **diagnostic verifiable** (ce que le demandeur doit regarder)
- le **taux de succes estime** (a consolider dans le temps)

Utilisation : a l'etape 4a du skill, Claude parcourt ce catalogue et selectionne les
patterns compatibles avec le symptome decrit, puis confirme par un grep cible dans le code du
client -- le standard de sa version et son specifique (etape 3).

---

## P1 -- Option activee, prerequis manquant

**Signature** : "j'ai active l'option X dans le dossier, <Y> ne marche plus / pas comme avant"

**Cause** : l'option X a un prerequis (autre option SOC.EntCodN, parametre dossier,
ou option utilisateur) qui n'a pas ete activee.

**Symboles** : chercher tous les usages de l'option dans le standard du client et identifier les
conditions `If SOC.EntCodN(X) = 2 And SOC.EntCodN(Y) = 2` ou `If Soc_Gerer_X And Soc_Gerer_Y`.

**Diagnostic** :
1. Lister les prerequis deduits du code standard
2. Verifier chacun dans la fiche dossier ERP

**Exemples reels** :
- `EntCodN(24)` (tiers par etab) requiert `EntCodN(22)` (etablissements)
- `EntCodN(48)` (commerciaux par etab) requiert `EntCodN(22)`
- `EntCodN(97)` (etab = societe compta) requiert parametrage DCPT

---

## P2 -- Filtrage par contexte utilisateur

**Signature** : "je ne vois plus les `X` dans le zoom / la liste"

**Cause** : le zoom filtre par un champ du contexte utilisateur (`MZ.Etb`, `MZ.Dos`,
`MZ.DosCpt`, commercial affecte) qui n'est pas initialise, ou les donnees n'ont pas
la valeur attendue.

**Symboles** : chercher le zoom (`<entite>_sql.dhsf` ou `a5rsrub.dhsq`) et reperer
les clauses `Where.*Equal_*` ou `$Join.<champ> = <MZ.*>`.

**Diagnostic** :
1. Requete SQL brute : les donnees existantes ont-elles la valeur du contexte ?
2. Valeur du contexte utilisateur : est-elle initialisee ?

**Exemples reels** :
- Zoom client filtre sur `Client.Etb = MZ.Etb` si `SOC.EntCodN(24) = 2`
- Zoom piece filtre sur `DHBENT.Dos = MZ.Dos`
- Zoom reglement filtre sur `REC.DosCpt = MZ.DosCpt`

---

## P3 -- Donnees historiques non reprises

**Signature** : "j'ai active X, je ne vois plus mes `<objets>` existants" + creer un nouveau les fait apparaitre

**Cause** : le flag / champ introduit par l'activation n'est pas renseigne sur les
enregistrements anterieurs. Le filtre du zoom / de la liste les exclut.

**Symboles** : chercher le `Init_<Entite>_Record` du module check : la ligne
`<Entite>.<champ> = <defaut>` indique la valeur qui aurait du etre reprise.

**Diagnostic** :
1. Requete SQL : `SELECT COUNT(*) FROM <table> WHERE <champ> = <valeur_defaut>`
2. Si > 0, script de reprise necessaire

**Exemples reels** :
- `EntCodN(24)` + clients avec `Etb = ' '`
- Gestion multi-devises introduite, enregistrements avec `Devise = ' '`
- Nouveau flag `FlgArchive`, enregistrements sans valeur

---

## P4 -- Fourchettes par etab mal parametrees

**Signature** : "l'option est active, l'user a son etab, mais le nouveau `<objet>` n'apparait toujours pas"

**Cause** : le zoom ne filtre pas juste par etab, il borne aussi via des fourchettes
numerotation (`ETS.Tiers1..Tiers2`, `Etab.ArticleD..ArticleF`). Sur un nouvel
etablissement, ces fourchettes sont souvent vides ou a `' '`.

**Symboles** : chercher `Etab.<X>1(*)`, `Etab.<X>2(*)`, `Give_ETS(Etab, code)`.

**Diagnostic** :
1. Ouvrir la fiche etablissement
2. Verifier les fourchettes : non vides, couvrant le code de l'objet concerne

**Exemples reels** :
- `ETS.Tiers1(n)` / `ETS.Tiers2(n)`, n = 1 prospects, 2 clients, 3 fournisseurs (chargees
  par `grtz002_sql.dhsp:247`, dans `ZoomDebut` ; plage client controlee en `gttmchkcli.dhsp:1945`,
  dans `Check_CLI_Field_Tiers`)
- Fourchettes articles dans `gafdd.dhsd`

---

## P5 -- Confidentialite / autorisation

**Signature** : "j'ai acces refuse", "ca dit que je n'ai pas le droit", "l'utilisateur X ne voit pas Y"

**Cause** : `SOC.ConfEnr(N) = Oui` + l'utilisateur n'a pas l'autorisation sur
l'etablissement / le dossier / la rubrique confidentielle.

**Symboles** : `G3_Protection(Conf)`, `Give_ETS(Etab, code)`, `SOC.ConfEnr(N)`,
`Check_ART_CONF` (module check de l'article).

**Diagnostic** :
1. Consulter la fiche utilisateur : autorisations confidentialite
2. Cross-checker avec le ConfEnr actif

**Exemples reels** :
- Confidentialite etab : `gttm000.dhsp:2913-2922`, dans `Controle_Ets`
- Confidentialite article : `gttmchkart.dhsp:634`, dans `Check_ART_CONF`
  (`SOC.CONFENR(7)=OUI and G3_Protection(ART.Conf) <> 0`)

---

## P6 -- Valeur silencieuse rejetee par le module check

**Signature** : "je saisis X, ca ne s'enregistre pas, pas de message d'erreur visible"

**Cause** : le module check `gttmchk<entite>.dhsp` a une procedure `Check_<Entite>_Field_<champ>`
qui retourne une erreur silencieuse (retour <> 0 sans message), ou la procedure
`PostInsert`/`PreInsert` rejette.

**Symboles** : dans le module check : `Check_<Entite>_Field_<X>`, `PreInsert_<Entite>`,
`PostInsert_<Entite>`.

**Diagnostic** :
1. Reproduire avec trace active (xWin /t)
2. Grep des `Mes_Alert` / `ret = 2` dans les procedures check

**Exemples reels** :
- Champ `Etb` vide rejete si `Soc_Gerer_Tiers_Etablissement`
- Code tiers hors fourchette rejete sans message

---

## P7 -- Menu ou ecran cache conditionnellement

**Signature** : "l'ecran / menu n'est pas accessible", "l'option n'apparait pas dans le menu",
"le choix de menu est grise", "le choix de menu ne fait rien"

**Cause** : trois mecanismes, a separer d'abord par ce que voit le collaborateur :
- choix **invisible** : invalide par programme (`XmeMenuValidateItem`), ou conditionne a une
  option dossier ou a un droit utilisateur ;
- choix **grise** : desactive par programme (`XmeMenuEnableItem`, `XmeMenuEnable`), grisage
  contextuel d'un choix **nomme** (`wnom` du choix), ou option « Licence consultation » (les quatre
  voies de la documentation Divalto, page « Desactivation et invalidation des choix ») ;
- choix **actif sans effet visible** : le point d'arret qu'il leve (`warret`) n'a pas de
  traitement visible dans les sources livrees.

**Symboles** : bloc `[ressources]` / `[menu]` du masque `.dhsf` (`[item]` puis `[param_bouton]` :
`wid_ressource`, `wnom`, `wetype_trait=arret`, `warret=<n>`) ; constante `Arret_*` de meme valeur
(`Define` dans les constantes du module) ; `XmeMenuEnableItem`, `XmeMenuValidateItem`,
`Harmony.DataArret` ; conditions `SOC.EntCodN(N)`.

**Diagnostic** :
1. Ouvrir le bloc `[menu]` du masque, relever `wid_ressource`, `wnom` et `warret` du choix.
2. Grise : chercher `XmeMenuEnableItem` sur ce choix et sa condition ; regarder si le choix est
   nomme. Invisible : `XmeMenuValidateItem`, option dossier, droit.
3. Sans effet : chercher le traitement de `warret` (la valeur et la constante). **Limite** : le
   programme qui pilote un ecran du standard peut n'etre livre qu'en objet (la saisie de pieces :
   `gtpppce000`, `gtpmpce*`). Ne rien trouver dans les sources livrees ne prouve pas l'absence de
   traitement : « Valider en BL » donne le meme resultat.
4. Ne jamais conclure « non implemente » : un choix present sur un ecran du standard a un debut
   d'implementation. Renvoyer aux notes de version de la version du client, sur le portail
   documentaire Divalto (page « ERP resume des nouveautes par version » :
   https://divalto.atlassian.net/wiki/spaces/VP/pages/10534912055/ERP+r+sum+des+nouveaut+s+par+version) :
   elles disent ce que fait la fonction et ce qu'elle demande.

Le point d'arret d'un bouton ou d'un choix est decrit dans le skill `manipulating-dhsf-screens`
([bouton-toolbar-arret.md](../../manipulating-dhsf-screens/reference/bouton-toolbar-arret.md)).

---

## P8 -- Ordre d'initialisation des globales

**Signature** : "j'ai tout parametre correctement, ca ne marche que si je redemarre / reconnecte"

**Cause** : les globales (`MZ.Etb`, `MZ.Dos`, ...) sont initialisees dans une
procedure `*_Ap` qui n'est plus declenchee si le contexte existe deja en memoire.

**Symboles** : `DOS_1_Ap`, `ETB_1_Ap`, `Init_Mz`, `Find_Ets_Premier`.

**Diagnostic** :
1. Reconnexion / redemarrage
2. Lire la procedure d'init concernee pour comprendre l'ordre

**Exemples reels** :
- `divaltouserdrt_sql.dhsp:286` : DOS_1_Ap initialise MZ.Etb via Find_Ets_Premier

---

## P9 -- Surcharge (OverWrittenBy) dans un sous-projet

**Signature** : "sur ma version, ca fait X, mais sur la demo standard ca fait Y" / "personne ne sait pourquoi"

**Cause** : un fichier du sous-projet specifique surcharge le standard.

**Symboles** : grep `OverWrittenBy` dans le sous-projet client.

**Diagnostic** :
1. Chercher le fichier surcharge dans le repertoire specifique
2. Comparer avec le standard

---

## P10 -- Moulinette / traitement de nuit pas execute

**Signature** : "les X n'ont pas ete generes", "le batch n'a pas tourne"

**Cause** : la tache planifiee (scheduler ou batch) n'a pas tourne / a echoue /
a ete desactivee.

**Symboles** : `.dhst` (taches planifiees), `mo<entite>.dhsp`, `ferror.log`, table `M8`.

**Diagnostic** :
1. Verifier le scheduler Divalto (tache active ? derniere execution ?)
2. **`ferror.log`** (erreurs techniques / crash sans IHM) : chemin par defaut
   `C:\Divalto\DivaltoLog\ferror.log`, **configurable** via `ServeurLog` dans `divalto.ini`.
   1er reflexe pour un process automatique sans interface qui echoue silencieusement.
3. **Table SQL `M8`** (livre de bord, entite `LIVREDEBORD` / `A5DD.DHSD`) : erreurs
   **metier**, a lire **sans filtre de niveau** -- une trace ecrite par `G3_Log_Ano(9999, ...)`
   arrive au niveau 2. Lecture (requete, script, ordre, pieges) : skill `querying-client-sql`,
   page `reference/livre-de-bord.md`. Complement de `ferror.log` (technique).
   (Connexion SQL resolue par `understanding-integrator-workspace`, pas ici.)

---

## P11 -- Filtre date dynamique d'un traitement (MPVAR)

**Signature** : "mon traitement auto ne prend pas les bonnes dates", "la plage de dates
semble decalee ou vide", "pourtant j'ai bien saisi une date".

**Cause** : le critere date du traitement n'est pas une date figee mais une **formule
dynamique** (plage glissante) stockee dans **MPVAR**, evaluee a l'execution.

**Symboles** : `MPVAR`, formule date -> fonction native `Hdate([date],[op_jour],[op_mois],[op_annee])`.

**Diagnostic** :
1. Verifier dans MPVAR si le critere date est une formule (dynamique) plutot qu'une date saisie.
2. Rejouer la formule a la date d'execution reelle du traitement.
   Prudence : la fonction de formule n'est pas confirmable sur le graphe ; seule `Hdate`
   l'est. Raisonner sur le **mecanisme**,
   pas sur une signature figee.

---

## P12 -- Fuite de ressources RecordSql Reader (pool de connexions)

**Signature** : "Timeout expired... max pool size was reached", "l'ecran rame puis se
bloque au bout de quelques minutes", "ca marche le matin et plus l'apres-midi",
erreur `0x302d`.

**Cause** : un `Reader` de RecordSql ouvert dans une boucle ou un bloc de detail **sans
fermeture** sur tous les chemins de sortie. Chaque passage consomme une connexion du pool
et ne la rend pas ; le pool s'epuise, puis toute la session tombe. L'erreur remonte
**loin** du coupable -- elle frappe le premier code qui demande une connexion apres
l'epuisement, pas celui qui fuit.

**Symboles** : `ReaderOpen`, `ReaderSelect`, `ReaderClose`, `ReaderNext` -- un Reader ouvert (par
`ReaderOpen` ou `ReaderSelect`) puis **abandonne** avant la fin de sa lecture (sortie de boucle sur
condition, retour anticipe), en particulier dans un bloc de detail d'etat ou une boucle de
parcours. Un Reader lu jusqu'au bout se referme seul (documentation Divalto, « Les Readers ») : un
`ReaderOpen` sans `ReaderClose` n'est pas forcement une fuite.

**Diagnostic** :
1. Ne pas partir du fichier ou l'erreur s'affiche : chercher les `ReaderOpen` du
   **perimetre appele**, surcharge locale comprise.
2. Pour chaque `ReaderOpen`, verifier qu'un `ReaderClose` est atteint sur **tous** les
   chemins, y compris les sorties anticipees.
3. La fuite peut etre dans une **surcharge** du workspace specifique, pas dans le
   standard : le pattern P9 (surcharge) s'applique donc aussi a une erreur **runtime**,
   pas seulement a un comportement fonctionnel -- y penser des qu'une erreur technique ne
   se reproduit pas sur un poste sans specifique.

> **Ou lire le code standard quand la racine ERP est absente.** Le dire au collaborateur et lui
> demander le chemin de son standard (etape 3 du skill). En attendant, la section `[diva_base]`
> d'une surcharge de **masque** (`.dhsf`, `.dhsi`) -- **si elle n'est pas vide** -- sert d'indice,
> presente comme tel : elle porte la copie du code standard de reference. C'est ce qui a permis
> de conclure sur un poste ou le chemin standard n'existait pas.

---

## P13 -- Obligatoire a l'import, facultatif en saisie manuelle

**Signature** : "le champ est refuse vide a l'import (ou par une API, une interco) alors qu'a
l'ecran je peux l'enregistrer vide", ou l'inverse "a l'ecran il est obligatoire, pas a l'import".

**Cause** : les deux chemins n'appliquent pas la meme regle. L'objet metier declare ses champs
obligatoires dans `Get_<E>_FieldProperties` (`ExtProp.FieldIsMandatory = true`), et son
`Check_<E>` les controle (`A5_Check_Fields` : « obligatoires puis non obligatoires par rang »,
retour 2 = erreur sur un champ obligatoire). Un import qui passe par l'objet metier applique
cette declaration. La saisie, elle, ne l'applique que si le zoom appelle `Check_<E>` dans
`ZoomAvantWrite` / `ZoomAvantRewrite` ; sinon seuls jouent les controles du masque
(`obligatoire=oui`, procedures du champ). Sans cet appel, les controles de l'objet metier ne sont
pas lances a l'ecran. Ce n'est pas un cas rare : dans le standard aussi, des zooms adosses a un
objet metier n'appellent pas `Check_<E>` (ex. `cctz003_sql.dhsp`, qui declare `cctmchkcn.dhop`
sans aucun appel `Check_`).

**Symboles** :
- objet metier `<xx>tmchk<entite>.dhsp` : `Get_<E>_FieldProperties`, `FieldIsMandatory`,
  `Check_<E>` ;
- zoom `<xx>tz<nom>_sql.dhsp` : `ZoomAvantWrite`, `ZoomAvantRewrite` -- appellent-ils `Check_<E>` ?
- chemin d'import : le moteur standard lit `Get_<E>_FieldProperties` (`a5tcimpexp_sql.dhsp:834`, dans
  `Integrer_Enregistrement`) ;
  un moteur d'import specifique peut avoir son propre controle des champs obligatoires -- le lire.

**Diagnostic** :
1. Dans l'objet metier, lire la ligne du champ dans `Get_<E>_FieldProperties` : obligatoire ?
   A-t-il une condition (`If ... | ExtProp.FieldIsMandatory = true`) ?
2. Dans le zoom de saisie, lire `ZoomAvantWrite` / `ZoomAvantRewrite` : un appel a `Check_<E>`
   applique la meme regle a l'ecran ; son absence explique la divergence.
3. Dans le chemin d'import (standard ou specifique), reperer ou il rejette un champ obligatoire
   vide.
4. Trancher avec le demandeur quelle regle est la bonne : le champ est-il vraiment obligatoire
   (alors l'ecran doit l'exiger : marquer `obligatoire=oui` ou appeler `Check_<E>`), ou
   facultatif (alors c'est la declaration de l'objet metier qui est trop stricte) ? Le
   diagnostic ne decide pas a sa place.

**Exemple reel** (standard X.13) :
- Zoom qui applique la regle a l'ecran : `a5tzapicrmentsce_sql.dhsp:157-159`, dans
  `ZoomAvantWrite`, qui appelle `Check_ApiCRMEntSce` ; objet metier
  `a5tmchkapicrmentsce.dhsp:342-356`, dans `Check_ApiCRMEntSce`.

Voir aussi P6 (rejet silencieux par le module check) : P6 est un rejet sans message sur un seul
chemin, P13 une regle appliquee sur un chemin et pas sur l'autre.

---

## P14 -- Case a cocher ou multichoix teste a l'envers de son libelle

**Signature** : "je decoche l'option mais l'effet est l'inverse", "cocher ou decocher ne
change rien", "les X apparaissent alors que j'ai decoche la case qui les prend en compte".

**Cause** : le programme teste la valeur de la case dans le mauvais sens. Typiquement, la
case dit une **inclusion** ("Prendre en compte les ...") et le programme ajoute une
condition d'**exclusion** quand la case vaut la valeur **cochee** -- au lieu de quand elle
vaut la valeur non cochee. Rien ne plante, rien ne s'affiche : le resultat est juste faux.

**Symboles** : la donnee de la case dans le masque (`donnee=` du composant
`[case_a_cocher]`), sa sous-section `[param_case]` (`texte=` = libelle, `valeur=` =
valeurs cochee puis non cochee), et les `if <donnee> = <v>` / `if <donnee> <> <v>` du
programme qui construisent la selection.

**Diagnostic** :
1. Lire dans le masque la ligne `valeur=` de la case : ne pas presupposer coche = `2`.
   C'est la regle dominante (`valeur="2","1"` sur 8 226 des 8 564 cases des masques
   ecran et imprimante du standard X.13), mais 40 cases du standard declarent `valeur="1","2"` (ex.
   `ccez620_sql.dhsf`, "Inverser le sens du poste a l'impression").
2. Dans le programme, reperer le test de la donnee et ce qu'il declenche : une condition
   qui **retire** des lignes (exclusion) ou qui en **ajoute** (inclusion).
3. Confronter les deux : libelle d'inclusion + exclusion declenchee sur la valeur cochee
   = test inverse. Le correctif est d'inverser le test (`=` <-> `<>`), pas la case.
4. Si un **programme voisin** existe (meme masque de selection, meme famille d'etats),
   comparer son test sur la meme donnee : s'il fait l'inverse, l'un des deux est faux.
5. Verifier aussi la **valeur initiale** de la case : deux initialisations successives du
   meme indice (une a la valeur non cochee, puis une a la valeur cochee) rendent le defaut
   par defaut invisible au premier essai.
6. Un **multichoix** a plus de deux valeurs suit le meme raisonnement : lire la liste de
   ses valeurs (skill `reading-multichoix`) avant de juger le sens du test.

---

## P15 -- Etat d'instance non clos faute de transition declenchee

**Signature** : "le processus reste En cours", "la derniere tache est terminee mais le
processus n'est jamais fini", plus generalement un etat d'entete qui ne suit pas ses lignes.

**Cause** : l'etat de l'entete n'est pas recalcule a partir de ses lignes ; il ne change que
lorsqu'une transition l'y amene. Pour le moteur de processus, `OPEENT.ProcEtat` reste a
`Processus_Operationnel_Etat_Encours` (1) tant qu'aucune suite de fin n'est declenchee : une
tache a `Tache_Etat_Termine` (6) ne clot pas le processus a elle seule. Cause rapportee (#738) :
le moteur de processus est livre en objet seul, elle ne se lit pas dans les sources livrees.

**Symboles** : `OPEENT.ProcEtat` (table `SOPEENT`), `SOPETACHE.TacheEtat`,
`SMODTACSUI.SuiteTyp` (`SuiteTyp_Fin` = 7, `SuiteTyp_Fin_Relance` = 8), constantes de
`sptc000.dhsp`. Les fonctions du moteur (`SP_Processus_Finir`, `Declencher_tache_suivante`)
ne sont livrees qu'en objet : les nommer, sans ligne.

**Diagnostic** :
1. Lire l'etat reel : `ProcEtat` dans `SOPEENT`, `TacheEtat` de chaque tache dans `SOPETACHE`
   pour le meme `ProcNo`.
2. Toutes les taches terminees et `ProcEtat` = 1 : ouvrir le modele et verifier qu'une suite
   « Fin de processus » (`SuiteTyp` 7 ou 8) part de la derniere tache.
3. Etape en parallele : une tache soeur encore ouverte retient la suite.
4. Toutes les taches terminees et le processus toujours « En cours » : l'etat est anormal,
   quelque chose ne s'est pas bien passe. Une action manuelle est a prevoir ; le diagnostic ne
   la prescrit pas.

Un etat fige apres un lancement en arriere-plan (`CALL_NOWAIT`) : P16.

---

## P16 -- Etat fige « En cours » apres un lancement detache

**Signature** : "le traitement est lance, la main est rendue, mais l'etat reste En cours",
"le processus ne passe jamais a Fini", "c'est en cours depuis hier".

**Cause** : le traitement est lance par `ProgramCall` en mode `CALL_NOWAIT` : l'appelant et la
tache lancee se deroulent alors de facon autonome (documentation Divalto de `ProgramCallMode`),
l'appelant n'attend pas la fin. Si l'etat (« En cours » puis « Fini » / « Erreur ») n'est ecrit
**que par la tache detachee**, tout arret de cette tache avant sa mise a jour finale fige l'etat
indefiniment : plantage, blocage sur une operation longue (copie de fichier, piece jointe, appel
`CALL_WAIT` interne), ou mise a jour conditionnee a une lecture qui echoue sans message.

**Symboles** : `ProgramCall` avec `CALL_NOWAIT` cote lanceur ; dans le programme lance, la pose de
« En cours » et la mise a jour finale de l'etat ; `ProgramCallMode`, `GetChildTask`. Dans le module
Processus du standard, l'etat d'une instance est `OPEENT.ProcEtat` (constantes
`Processus_Operationnel_Etat_*` : `Encours` = 1, `Fini` = 3, `Erreur` = 4 -- `sptc000.dhsp` en X.13).

**Diagnostic** :
1. Trouver **qui** ecrit l'etat final. Si seule la tache lancee l'ecrit, ce pattern s'applique :
   le lanceur n'y est pour rien.
2. Lire la tache entre la pose de « En cours » et la mise a jour finale : tout ce qui peut planter
   ou bloquer a cet endroit laisse l'etat fige. Une mise a jour finale deplacee **apres** une
   boucle longue elargit cette fenetre.
3. Verifier que la mise a jour finale n'est pas conditionnee a une lecture de l'instance qui peut
   echouer en silence (cle d'instance a zero ou mal transmise : rien n'est ecrit, rien n'est dit).
4. `ferror.log` (P10) a l'heure du lancement : la tache detachee n'a pas d'IHM pour afficher son
   erreur.

Le moteur de processus du standard qui reste « En cours » sans lancement detache : P15.

---

## P17 -- Numerotation automatique impossible : un code retour que personne n'affiche

**Signature** : "je cree un client (un fournisseur, un article...) sans saisir le code : message
de numerotation impossible, puis on me demande le code", "la creation par import / par mon
traitement ne cree rien et ne dit rien", "l'ecran de creation ne rend plus la main".

**Cause** : le code est attribue juste avant l'ecriture par `Initialize_<E>_Key` de l'objet
metier, qui delegue a une fonction de numerotation. Pour le client, `Initialize_CLI_Key`
(`gttmchkcli.dhsp:4440`, dans `Initialize_CLI_Key`) rend tel quel le code de `Cli_Next_Numero`,
fonction du programme protege `gtpm000`, livre compile seulement : son corps ne se lit pas. Son
en-tete, fourni par l'editeur, donne cinq codes, tous distincts : 0 = code attribue ;
1 = incrementation impossible ; 2 = dossier reserve ; 3 = dossier ou etablissement non retrouve ;
4 = etablissement reserve. `Initialize_<E>_Key` n'affiche rien : c'est l'**appelant** qui traduit
le code. Le zoom client (`gttz021_sql.dhsp:2583-2617`, dans `ZoomAvantWrite`) affiche le **meme**
message 2010 « Numerotation automatique impossible. Voulez-vous introduire un code? » pour 1 et
pour 3, puis bascule en saisie du code ; 1009 « Dossier $3 reserve » pour 2 ; 1401 « Etablissement
$3 reserve » pour 4. Le message ne dit donc pas laquelle des deux causes, 1 ou 3, est en jeu. Un
appelant qui ne teste pas le retour -- import, traitement specifique -- echoue sans rien dire ; un
appelant qui ne sort de sa boucle que sur 0 ne rend plus la main, d'apres son code
(`gttz021a_sql.dhsp:481-492`, dans `ZoomAvantWrite`).

**Le meme commentaire ne vaut pas le meme contrat.** Le commentaire de code retour de
`Initialize_CLI_Key` se lit sur 19 des 21 `Initialize_<E>_Key` du standard X.13, mais il ne prouve
rien pour les autres : cinq n'attribuent aucun numero (`Initialize_MUSER_Key`, `_AdrIso_`, `_T1_`,
`_T3_`, `_VRP_` rendent 0), `Initialize_DOINT_Key` ramene tout echec a 1, et les fonctions de
numerotation livrees en source ne documentent pas les memes codes : `TrspOrder_Next_Numero`
(`gttmchktrsporder.dhsp:761`, dans `TrspOrder_Next_Numero`) donne 0 a 3 -- 3 = dossier non retrouve
-- sans code 4 ; `ArtHisto_Next_Numero`, `BexEnt_Next_Numero` et `ContratEvt_Next_Numero`
(`gttmchkarthisto.dhsp`, `gttmchkbexent.dhsp`, `gttmchkcontratevt.dhsp`) donnent 0 = OK,
1 = incrementation impossible, 9 = reservation impossible ; `DoInt_Next_Numero`
(`dotmchkdoint.dhsp:726`, dans `DoInt_Next_Numero`) et `Contextplm_Next_Numero` n'en documentent
aucun en en-tete. Pour une autre entite, lire l'en-tete de la fonction a laquelle
`Initialize_<E>_Key` delegue quand elle est livree en source ; sinon, ne pas presumer le sens de 1
et de 3.

**Symboles** : `Initialize_<E>_Key`, sa fonction de numerotation (`<E>_Next_Numero`, ou
`<Entite>_NumeroSuivant` pour d'autres entites), `Mes_Alert(2010`. Pour les tiers : plage
`ETS.Tiers1(n)` / `ETS.Tiers2(n)` (colonnes SQL `TIERS1_000n` / `TIERS2_000n` ; n = 1 prospects,
2 clients, 3 fournisseurs : `gttmchkpro.dhsp:854`, dans `Check_PRO_Field_Tiers` ;
`gttmchkcli.dhsp:1945`, dans `Check_CLI_Field_Tiers` ; `gttmchkfou.dhsp:1638`, dans
`Check_FOU_Field_Tiers`) et compteur client `CLNO`, present a la fois sur l'etablissement (`ETS`)
et sur la table de numerotation du dossier (`SOCNO`, `gttmchksocno.dhsp:417`, dans
`Check_SOCNO_Field_CLNO`).

**Diagnostic** :
1. Lire ce que **l'appelant** (zoom, import, specifique) fait de chaque code : un appelant qui
   ignore le retour explique le silence. Le message 2010 couvre 1 et 3 : pour savoir lequel a ete
   rendu, lire le code lui-meme, pas le message.
2. Le compteur est pris sur l'etablissement ou sur le dossier selon le parametrage du dossier
   (compteurs par dossier ou par etablissement) : lire ce parametrage avant de choisir la table,
   il n'y a pas de regle fixe ; s'il n'est pas connu, lire les deux tables. Puis la ligne qui
   porte le compteur existe-t-elle, et sa plage est-elle encore ouverte ? Par etablissement :
   `SELECT ETB, TIERS1_0002, TIERS2_0002, CLNO FROM ETS WHERE DOS = '<dossier>'` ; par dossier :
   `SELECT CLNO FROM SOCNO WHERE DOS = '<dossier>'`.
3. Code 2 ou 4 : une autre session tient le dossier ou l'etablissement ; le zoom propose de
   reessayer -- chercher la session qui le garde.
4. Pour lire le mecanisme sans le source de `Cli_Next_Numero` : `TrspOrder_Next_Numero` (codes en
   en-tete) ou `a5tmchkmplmctx.dhsp:747`, dans `Contextplm_Next_Numero` (`flag = 1` = plus de
   numero disponible).

**Dossier sans aucune ligne `ETS`** : precision de l'editeur, ce cas peut rendre 1 ou 3. Sans numerotation
par etablissement, le compteur est lu sur le dossier ; le dossier peut etre introuvable, comme
l'etablissement peut l'etre -- c'est le code 3 (dossier ou etablissement non retrouve) ; le code 1
dit que l'incrementation est impossible. L'absence de ligne `ETS` ne fixe donc pas le code : lire
le parametrage (point 2 du diagnostic), puis la ligne qui porte le compteur.

Frontiere avec P4 : en P4 la plage **borne ce que le zoom montre** ; ici elle **empeche
d'attribuer** un code.

---

## P18 -- Article non reference : controle du referencement client / fournisseur

**Signature** : "article non reference" a la saisie d'une piece ou a l'integration d'une piece
(facture fournisseur, commande client...), pour un article qui existe pourtant.

**Cause** : le dossier controle le referencement et le tiers le demande : il faut alors une ligne
de referencement pour le couple article / tiers (table `RFO` cote fournisseur, `RCL` cote
client). Deux conditions, toutes deux necessaires : l'option dossier
(`Soc_Gerer_Referencement_Fournisseur` / `Soc_Gerer_Referencement_Client`, fonctions de `gtpm000`,
livre en objet seul : leur lien avec les cases du dossier citees plus bas se deduit du code qui les
entoure) **et** le flag `RfcCtrCod` = Oui sur la fiche du tiers. A la creation du
tiers, `RfcCtrCod` recopie l'option dossier : `SOC.EntCodN(32)` pour un fournisseur
(`gttmchkfou.dhsp:3562`, dans `Initialize_FOU_New`), `SOC.EntCodN(31)` pour un client
(`gttmchkcli.dhsp:4035`, dans `Initialize_CLI_New`). Un tiers cree avant l'activation de l'option
n'est donc pas controle (voir P3).

**Symboles** : `Find_ARTICLE_Fournisseur` / `Find_ARTICLE_Client`, retour 4 = « article non
reference » (`gttmchkart.dhsp:1465`, dans `Find_ARTICLE_Fournisseur` ; `gttmchkart.dhsp:1387`, dans
`Find_ARTICLE_Client`) ; `Find_ReapproFour` (`gttmchkrfo.dhsp`) ; `Find_RefClient`
(`gttmchkrcl.dhsp`) ; `RfcCtrCod`. A l'integration de pieces, le programme `gtpp150` (objet seul)
appelle `Find_ReapproFour` et `Find_RefClient` depuis `Accepter_GRREF`. Un code de client qui
appelle encore un ancien nom de ce
controle : lexique, section « Noms remplaces ».

**Diagnostic** :
1. Option dossier active ? Flag `RfcCtrCod` de la fiche tiers a Oui ? Si l'un des deux est Non,
   ce pattern ne s'applique pas.
2. Lire la ligne de referencement : `SELECT * FROM RFO WHERE DOS = '<dossier>' AND REF = '<ref>'
   AND TIERS = '<fournisseur>'`. Le depot : `Find_ReapproFour` accepte le depot de la ligne ou un
   depot a blanc (`Equal_Depo_OrVide`, `gtrsart.dhsq`) ; un referencement saisi sur un **autre**
   depot ne compte pas.
3. Cote client : substitution du tiers (GMS) et recherche par groupe quand `SOC.RclRechFlg = 2`
   (`gttmchkart.dhsp`, dans `Find_ARTICLE_Client`) -- le tiers cherche n'est pas toujours celui de
   la piece.
4. Article gere en sous-references : le controle passe par la grille (`SART_Read_Grille_Ap`,
   `gtttpce000.dhsp`) ; les autres rejets de la meme ligne (article inexistant, sous-reference
   introuvable, article externe sans reference valide -- `Controle_Article_Externe`) donnent
   d'autres messages : ne pas les confondre.

---

## P19 -- Champ standard conditionne par une option dossier ajoutee par une version

**Signature** : "depuis la migration / la montee de version, `<champ>` n'est plus alimente" ou
"`<fonction>` ne marche plus", **sans** que personne ait change le parametrage.

**Cause** : la nouvelle version a ajoute une option dossier qui conditionne l'alimentation du
champ, et sa valeur d'initialisation la laisse a Non. Une option dossier n'est pas toujours un
`SOC.EntCodN(N)` : c'est souvent un indicateur Oui/Non propre de `SOC` (`SOC.<nom>Fl`). L'option ne
joue qu'a l'ecriture : une ligne ecrite pendant qu'elle valait Non garde 0 (voir P3).

**Symboles** : dans le standard de la version du client, toutes les affectations du champ
(`<table>.<champ> =`) et leurs gardes `Condition(SOC.<option> = Oui, ..., 0)` ou `If SOC.<option>` ;
la valeur d'initialisation de l'option dans `Initialize_SOC_New` (`gttmchksoc.dhsp`) ; dans le
dictionnaire, la ligne `Version=` du `[CHAMP]` de l'option porte sa date de creation (un indice
qu'elle est recente, pas une preuve).

**Diagnostic** :
1. Lister les affectations du champ dans le standard de la version du client, chemins indirects
   compris (une fonction qui rend 0 quand l'option est a Non).
2. Si le standard complet de l'ancienne version est present, faire la meme recherche et comparer :
   la garde apparait. Un dossier de surcharges ou un Service Pack partiel n'est pas un standard
   complet : ne pas le prendre pour reference.
3. Lire la valeur de l'option dans la fiche dossier.
4. Renvoyer aux notes de version de la version du client, sur le portail documentaire Divalto
   (page « ERP resume des nouveautes par version » :
   https://divalto.atlassian.net/wiki/spaces/VP/pages/10534912055/ERP+r+sum+des+nouveaut+s+par+version) :
   elles decrivent l'option ajoutee et ce qu'elle change. Le diagnostic s'arrete la : le choix de
   l'option appartient au client.

**Exemple reel** : `PuNetOri` (prix net origine) n'est alimente que si `SOC.PuMemFl = Oui`
(`gtttpce000.dhsp:4569`, dans `G1T1_Creation_Init`, et quatre autres affectations du meme fichier ;
chemin indirect `gttt150.dhsp:3180`, dans `G1T1_Client_Creation_Init`, par
`Piece_Ligne_Punet_Recherche`, qui rend 0 si `PuMemFl = Non` : `gttmpce.dhsp:6637`, dans
`Piece_Ligne_Punet_Recherche`). `PuMemFl` vaut Non a l'initialisation (`gttmchksoc.dhsp:3433`, dans
`Initialize_SOC_New`) et cache aussi le prix d'origine a l'ecran (`gtttpce000.dhsp:1912`, dans
`Charger_Lib_Fiche`).

Frontiere avec P1 : en P1 quelqu'un a **active** une option ; ici personne n'a rien change, c'est la
version qui a ajoute l'option.

---

## P20 -- Mode de lecture introduit par une version : le specifique n'est plus sur le chemin

**Signature** : "le meme document imprime (ou traite) depuis deux programmes donne deux
resultats", "depuis la montee de version, mon specifique ne joue plus que d'un cote".

**Cause** : une version ajoute un mode de lecture, et le specifique reste accroche a l'ancien
chemin. Pour l'impression des pieces : `ModeReadImpr` (constantes `C_ModeReadImpr_Sequential` 0,
`C_ModeReadImpr_G1T1` 1, `C_ModeReadImpr_SQL` 2, dans `gttcpce000.dhsp`) ; `Mode_Lecture_Impression`
rend le mode SQL (`gttmpce.dhsp:16072`, dans `Mode_Lecture_Impression`) ; en mode SQL, des routines
du standard lisent `G4MouvementImpr` au lieu de `G4MOUV` (`gttmpce.dhsp:10395-10396`, dans
`Piece_Imp_Ligne_Vente_Av`). Un specifique qui lit l'ancien record, ou qui s'accroche a l'ancienne
lecture, peut alors ne plus jouer. Un programme qui imprime n'est pas toujours livre en source
(`gtpp420` : objet seul) : le mode qu'il passe ne se lit pas.

**Symboles** : `ModeReadImpr`, `C_ModeReadImpr_*`, `Mode_Lecture_Impression`, `G4MouvementImpr` ;
les routines dont la signature porte le mode : `Piece_Imp_Traiter_Une_Ligne_Av`,
`Piece_Imp_Ligne_Cumul`, `Piece_Imp_EcoTaxes` (`gttmpce.dhsp`),
`FacturX_PceImp_XML_MajValeurLigneDetail` (`gttmfacturx.dhsp`).

**Diagnostic** :
1. Dans le standard de la version du client, chercher un parametre de mode dans la signature des
   routines que le specifique surcharge.
2. Dans le specifique, reperer ce qui lit l'ancien record (`G4MOUV`, hooks `*_Read_Ap`) depuis une
   routine appelee dans le nouveau mode.
3. Le standard livre en objet seul ne se lit pas : constater par l'essai (meme piece, deux
   programmes) plutot que par une recherche vide.
4. La correction adapte le specifique au nouveau mode ; le diagnostic s'arrete au constat.

Frontiere avec P13 (deux chemins qui n'appliquent pas la meme regle) : ici c'est la **version** qui
a deplace le chemin.

---

## P21 -- Edition juste sur une page, fausse au-dela : un traitement Avant ou Apres de bloc rejoue a chaque impression

**Signature** : "l'edition est juste quand elle tient sur une page, fausse des qu'elle en a
plusieurs" : un cumul, un total ou une liste qui ne garde que la derniere page, ou qui repart de
zero a chaque page.

**Cause** : les traitements **Avant** et **Apres** d'un bloc d'un masque d'impression s'executent
**a chaque impression du bloc**, pas une fois par document. Ymig « applique toujours le même
algorithme lorsqu'il procède à l'impression d'un bloc », et les traitements Avant et Apres sont
dans sa boucle : test de debordement, traitement avant, impression, traitement apres, puis
chainage (documentation Divalto, page « Algorithme de l'impression des blocs »).
L'en-tete des pages suivantes est imprime par Ymig lui-meme, « du fait du chaînage entre le bloc
pied de page et le bloc en-tête » (page « Principes généraux de l'impression d'un masque ») : ses
traitements Avant et Apres s'executent donc a chaque page. Une initialisation qui ne vaut qu'une
fois par document -- remise a zero d'un cumul, vidage d'une liste -- placee dans le traitement
Avant ou Apres d'un bloc reimprime s'execute a chaque page. Le standard s'en garde (exemple reel).

**Symboles** : dans les `[bloc]` du masque `.dhsi`, `chainage=` (numero du bloc imprime
systematiquement apres celui-ci) et `debordement=` (numero du bloc imprime quand celui-ci ne tient
plus sur la page) -- page « Bloc » ; les cles `diva_avant=` et `diva_apres=` du `[bloc]`, qui
nomment ses procedures de traitement Avant et Apres dans le `[diva]` ; dans ces procedures,
`ListErase` ou une affectation `= 0` sur un cumul ; les gardes du standard : `SYSTEM.ZPAGE` (numero
de la page courante, page « Bloc ») et un booleen de premiere impression.

**Diagnostic** :
1. Reperer la procedure qui remet a zero (dans le `[diva]` du masque) et le `[bloc]` dont une cle
   `diva_avant=` ou `diva_apres=` la nomme.
2. Chercher, dans les `[bloc]` du meme masque, un `chainage=` ou un `debordement=` qui vise le numero
   de ce bloc, directement ou en cascade : le bloc est alors reimprime, et ses traitements Avant et
   Apres avec lui. Un bloc que le programme appelant fait imprimer plusieurs fois (`XmiPrint`) ne se
   voit pas dans le masque.
3. Confronter a l'edition : juste sur une page, faux au-dela.
4. Le diagnostic s'arrete au constat. La correction garde l'initialisation, comme le standard : un
   test de premiere page (`SYSTEM.ZPAGE = 1`) ou un booleen de premiere impression. L'execution d'un
   masque d'impression et sa modification : skill `manipulating-dhsi-screens`.

**Exemple reel** (standard X.13) :
- `ggiq074.dhsi` : les blocs 4 a 7, 9 et 10 debordent sur le bloc 8 « Débordement », qui chaine au bloc 1
  « Fond » (`chainage=1`) ; le bloc 1 a pour traitement apres `Bloc_Fond_Ap`. Celle-ci ne fait son
  travail qu'une fois : `If Premier` puis `Premier = false` (`ggiq074.dhsi:1880-1881`, dans
  `Bloc_Fond_Ap`, X.13), sous le commentaire « pour la première page uniquement » ; le booleen est
  declare `Premier B = true` dans le `[diva]` (`ggiq074.dhsi:1848`, X.13).
- `cciq030a.dhsi` : le standard teste aussi `SYSTEM.ZPAGE` dans un traitement Avant gestion --
  `Bloc_DebutListe_1_AvGestion` ne remet `CPT` a blanc que sur la premiere page : `if SYSTEM.ZPAGE
  = 1 | CPT = ' ' | endif` (`cciq030a.dhsi:1515`, dans `Bloc_DebutListe_1_AvGestion`, X.13).

---

## Comment enrichir ce catalogue

Ce catalogue est livre avec le plugin : il ne se modifie pas chez le collaborateur. Une cause
nouvelle se propose par une entree de `RETEX-skills.md` (categorie SUGGESTION ; regles communes :
`SKILL.md`, section « Enrichissement continu ») :
1. Verifier d'abord qu'aucun pattern ne la couvre. S'il la couvre en partie, proposer un
   complement (exemple reel, symbole, etape de diagnostic) en le designant par son titre.
2. Sinon, rediger le bloc complet -- signature, cause, symboles, diagnostic, exemple reel --
   **sans numero** : le `Pn` est attribue a l'integration, dans l'ordre d'arrivee au catalogue. Un
   numero cite dans un RETEX n'est jamais le numero final.
3. Chaque ligne citee (`fichier:ligne`) nomme sa procedure et la version ou elle a ete lue.
4. Joindre la ligne de lexique du pattern : le symptome dans les mots du demandeur, qui renvoie au
   pattern.

Objectif : couvrir 90% des questions recurrentes avec ~20 patterns.
