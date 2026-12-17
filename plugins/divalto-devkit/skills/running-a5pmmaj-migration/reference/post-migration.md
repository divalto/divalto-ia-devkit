# Post-migration : ce qui reste apres "Migration terminee avec succes"

Etabli sur une migration reelle (X.5 -> X.13, 2026-10-20). Ordre conseille :

1. bilan et sauvegarde de la base migree (etape 5 du SKILL.md) ;
2. controle des dictionnaires specifiques (ci-dessous) ;
3. script des objets metiers standard ;
4. nettoyage, puis nouvelle sauvegarde ;
5. specificites par version (unites de reference, opportunites) ;
6. injection de donnees clients si demandee ;
7. installation de la base migree (hors de ce skill).

## Dictionnaires specifiques : ont-ils ete migres ?

A5PMMAJ migre un dictionnaire specifique place dans les dossiers de version **s'il a reellement
change** pour XPSQL : Nature du champ, decomposition `[CHAMPL]` (colonnes SQL) et `Versionbase=`
du `[BASE]`. Controle : `compare_fhsql.py --pack 223` liste les fichiers du specifique qui ne sont
pas au pack cible ; une table attendue avec une colonne nouvelle (ex. `FT.ARTIND` apres `GrRef`
41 -> 49) se verifie dans `INFORMATION_SCHEMA.COLUMNS`. Si un fichier n'a pas bouge : la variante
etait incomplete (`align_spe_dictionary.py` du skill de preparation) ; corriger la variante, puis
refaire une migration complete depuis la base de depart (le rattrapage par une synchro XPSQL a
l'ecran, nouveau dossier des dictionnaires = dossier de version final, n'est qu'un depannage).
Jamais de dictionnaire depose a la main dans le dossier FHSQL.

## Script des objets metiers (programme a l'ecran)

Programme ERP `a5p9chk.dhop` ("Mise a jour des donnees objet metier", menu Administration >
Parametres > Utilitaires ; masque `a5p9chk.dhof`, moteur `a5tcchk000`, generation du script par
`a5pmchkscript`). Livre compile et sans mode batch : il se lance a l'ecran, **depuis le menu de
l'ERP** : activer les implicites de migration (`activate_implicites.py --activate` : base + pack
final, sans les sources specifiques de l'ancienne version), ouvrir l'ERP (`C:\divalto\sys\Xwpf.exe`
sans argument), se connecter, menu Administration > Parametres > Utilitaires > "Mise a jour des
donnees objet metier". Ne pas utiliser `Xwpf.exe -program "a5p9chk.dhop"` seul : `Prog_Init`
(A5PC000) fait `ProgramExit` sans les pings `zechange` / `zechange_GTPCE` que le menu envoie, donc
le programme se termine aussitot, sans fenetre ni trace. Mode job queue possible (pings `XQ`,
`zechange`, `zechange_GTPCE` poses par un lanceur DIVA ou par `a5ppdac018.dhop` + fichier
`.daction`) : a valider avant de l'automatiser. Ne pas utiliser non plus `xRtDiva.exe` (runtime
classique : cherche des masques `.dhoe` que le pack X.13 ne livre plus, erreur 1013 sur
`A5EM000.DHOE`). Puis a l'ecran : Dossier vide (tous),
Modules ERP "Tout selectionner" (tout sauf SPE), option "Generer un Script SQL", valider ; le
script s'ouvre dans le bloc-notes : l'enregistrer dans `<migration>\post\` et l'executer sur la
base (il initialise les champs apparus pendant la migration via `Initialize_XXX_PostFetch`). Une
seconde passe avec le module SPE une fois les objets metiers specifiques crees (migration des
sources). La generation peut echouer sur des sous-fiches absentes d'un dossier (ex.
immobilisations) : les creer puis relancer.

## Nettoyage : `post_cleanup.py`

- tables `<table>_oldcolumns` / `<table>_old` : copies faites par XPSQL a chaque changement de
  colonne, seul moyen de retrouver une colonne supprimee -> supprimer **apres** la sauvegarde de
  la base migree (le script refuse sans sauvegarde complete dans `msdb`) ;
- journal LDF : `DBCC SHRINKFILE` en mode SIMPLE (en FULL, sauvegarder le journal d'abord) ;
  observe : 3 398 Mo -> 555 Mo ;
- MDF : ne pas reduire (gain faible, index fragmentes).

## Unites de reference (cible X.12 et plus) : `post_units_check.py`

Regle du standard X.13 (`gttmchkart.dhsp`, `Controler_ART_Unite`) : article gere en stock
(`STCOD = 2`) sans unite -> unites initialisees avec `SOC.REFUN` (unite par defaut du dossier) ;
`SOC.REFUN` vide aussi -> erreur 2193 ; hors stock (`STCOD = 1`) exempte ; `REFUN` controlee
contre `T023`. La procedure dit de "voir avec le client quelle unite" : decision client par dossier. Le
script fait l'etat des lieux et ecrit `03_unites_reference.sql` (table de decision, controle
`T023`, apercu, mise a jour identique a celle de l'objet metier, controle final). Alternative :
renseigner `SOC.REFUN` par dossier puis laisser `a5p9chk` "Corriger les donnees".

## Opportunites (cible X.12 et plus)

Avec la gestion des affaires industrielles, les opportunites passent de `PRJAV` a `PRJAP`. Pas de
script du pack ; X.12 : export/import ; X.13 : bouton de l'ERP. Verifier d'abord `PRJAV` : s'il ne
contient que des lignes de test (dossiers de demonstration, dates anciennes), c'est sans objet.

## Vigilance donnees venant de la preparation

Colonnes specifiques reprises par le standard (ex. `ART.CLASCODBFA`) : verifier apres migration
qu'elles ont garde leurs valeurs (pas de `<table>_oldcolumns` pour la table = colonne conservee
telle quelle). Attention aux noms : la vigilance est souvent notee avec les `NomOdbc` du
dictionnaire (`TvaArticleVente`, `DateEffet`), alors que la colonne SQL porte le nom du champ, en
majuscules (`TVAART` pour `Nom=TvaArt`, `EFFETDT` pour `Nom=EffetDt`).
