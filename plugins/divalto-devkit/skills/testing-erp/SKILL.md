---
name: testing-erp
description: >
  Teste dans l'ERP Divalto le resultat de modifications. Client web : pilote le
  navigateur (Playwright MCP, installe par l'utilisateur) apres un pre-controle du
  service web -- connexion, navigation dans le menu, ouverture de zoom, consultation
  du zoom des zooms, verification post-compilation. Client natif : guide le test que
  fait le collaborateur. Dit ce qui n'a pas pu etre teste.
  A utiliser apres une compilation/synchro SQL pour tester le resultat dans l'ERP,
  ou de maniere autonome pour naviguer et consulter l'ERP.
---

# testing-erp

## Contenu

1. Prerequis
2. Regles critiques
3. Connexion a l'ERP (N1)
4. Navigation dans le menu (N2)
5. Consultation d'un zoom (N3)
6. Verification post-compilation (N6)
7. Coherence technique via F1 "A propos du Zoom" (CP3)
8. Zoom des zooms (N4)
9. Configuration du menu (N5)
10. Gestion de la session (N7)
11. Fichier produit par l'ERP : attendre qu'il soit libere (N8)
12. References

---

## 1. Prerequis

- Pour N6 (verification post-compilation) : compilation 0 erreur et synchro SQL terminee
- Client web : les outils Playwright presents et le service web qui repond (ci-dessous)

### Avant tout : dans quel client le collaborateur teste-t-il ?

Quand la demande est de **tester** une modification sans dire ou, **le demander** avant toute
action : client web (Claude pilote le navigateur) ou client natif (l'application Divalto
installee sur le poste). Ne pas le deviner : une session web peut etre ouverte alors que le
collaborateur teste dans le client natif (#675). Une demande qui charge Claude de se connecter
ou de naviguer dans l'ERP vaut client web.

- **Client web** : les deux controles ci-dessous, puis la connexion (section 3).
- **Client natif** : Claude ne le pilote pas, et n'ouvre **aucun** navigateur. Il remet au
  collaborateur ce qu'il faut ouvrir et verifier (CP2, CP3), puis consigne ce que le
  collaborateur observe. Les ecrans decrits ici sont ceux du client web ; qu'ils soient
  identiques dans le client natif n'est pas verifie. **Apres une recompilation : fermer et
  relancer le client natif** avant de tester -- c'est le plus sur, il peut garder des objets
  en memoire.

### Client web : les outils Playwright

Preconise : **Playwright MCP**, que l'utilisateur installe lui-meme -- le plugin ne le livre
pas. Ce skill emploie huit outils : `browser_navigate`, `browser_snapshot`, `browser_click`,
`browser_type`, `browser_tabs`, `browser_press_key`, `browser_take_screenshot`,
`browser_close`. Verifier qu'ils sont **tous** dans la liste des outils de la session, outils
differes compris (nom seul, schema a charger), reconnus a la **fin** de leur nom : le prefixe
varie d'une installation a l'autre. Un autre outil dont le nom commence par `browser_` ne
compte pas -- une extension de navigateur peut exposer `browser_batch` sans aucun des huit.

**S'il en manque : le signaler** au collaborateur -- outils Playwright absents, test dans le
client web impossible dans cette session, Playwright MCP a installer de son cote -- et
s'arreter la.

### Client web : le service repond-il ?

Avant d'ouvrir le navigateur, une requete GET, sans identifiant ni proxy :

```
py testing-erp/scripts/verifier_service_web.py [--url <url du client leger Web>]
```

- Exit 0 (`repond`) : derouler la connexion (section 3).
- Exit 1 : **ne pas ouvrir le navigateur.** Presenter `verdict`, `cause` et `geste`. Seule
  exception : `authentification`, ci-dessous.
  - `injoignable` ou `introuvable` sur l'adresse par defaut (`url_par_defaut: true`) : le
    port 8080 et l'application `LCWeb` sont les valeurs que propose l'installateur, un poste
    peut en avoir d'autres -- **demander l'URL** au collaborateur et relancer avec `--url`.
  - `authentification` : le serveur exige une authentification HTTP avant la page de
    connexion de l'ERP. Or la connexion normale passe par cette page, ou le collaborateur
    saisit son compte Windows (section 3) --
    demander au collaborateur ce que son navigateur affiche a cette adresse ; s'il y voit la
    page de connexion de l'ERP, derouler la connexion. Non verifie : que le navigateur pilote
    negocie cette authentification comme le sien.
  - Les autres cas (`application_iis`, `redirection`, `certificat`, `refuse`,
    `erreur_serveur`, ou l'URL du collaborateur qui ne repond pas) relevent du
    **deploiement** du client leger Web, hors perimetre (voir « Ce qui n'est PAS du ressort
    de ce skill », section 3).

### Ce qui ne remplace pas le test

Sans test dans l'ERP, le programme **n'est pas verifie**. Ni la compilation sans erreur, ni
le lint, ni une requete sur la base ne le remplacent : une requete sur la base verifie qu'une
synchro s'est bien passee (skill `syncing-diva-sql`), pas un programme. Quand le test n'a pas
pu se faire -- outils absents, service web en erreur, pas de retour du collaborateur dans le
client natif -- le dire au compte rendu : **programme non teste**, la recette revient au
collaborateur.

---

## 2. Regles critiques

**R1 -- Credentials** : Claude ne doit JAMAIS stocker, afficher ou manipuler les identifiants. Toujours demander a l'utilisateur de les saisir dans le navigateur.

**R2 -- Snapshot avant interaction** : les refs Playwright sont dynamiques et invalidees a chaque changement de page. Toujours faire `browser_snapshot` avant `browser_click` ou `browser_type`.

**R3 -- Gestion des onglets** : chaque zoom/ecran s'ouvre dans un nouvel onglet navigateur. Utiliser `browser_tabs action=select index=N` pour basculer, `browser_tabs action=close` pour fermer. L'onglet 0 est toujours la page principale ERP.

**R4 -- Reset navigateur** : si l'etat du navigateur est inconnu, faire `browser_close` puis `browser_navigate` pour repartir de zero.

---

## 3. Connexion a l'ERP (N1)

### Workflow

1. `browser_navigate` vers `http://localhost:8080/LCWeb` (ou l'URL que le pre-controle a validee, section 1)
2. `browser_snapshot` -- verifier la presence de la page de login (champs Identifiant, Mot de passe, Profil)
3. **Si le formulaire n'apparait pas** (shell infinity charge, mais ni Identifiant ni Mot de passe) :
   naviguer **explicitement** sur `http://localhost:8080/LCWeb/login/login.aspx` (ou
   `<URL validee>/login/login.aspx`), puis refaire un `browser_snapshot`. Voir « Le formulaire n'apparait pas » ci-dessous.
4. **Demander a l'utilisateur** de saisir ses identifiants -- ceux de son compte Windows : la connexion ERP s'appuie dessus -- et de choisir le profil (ex: X13)
5. Attendre la confirmation de l'utilisateur
6. `browser_snapshot` -- rafraichir les refs (invalidees apres la saisie utilisateur)
7. `browser_click` sur le bouton "Se connecter"
8. Verifier : le titre de page doit contenir "Divalto infinity"

### Le formulaire n'apparait pas

Le formulaire de login est la page `/LCWeb/login/login.aspx`, et `/LCWeb` y **redirige** de
lui-meme : mesure sur une installation qui repond, `GET /LCWeb` rend une redirection (302) vers
`/LCWeb/login/login.aspx?ReturnUrl=%2fLCWeb`, page qui porte les champs Identifiant et mot de
passe. L'URL de depart reste donc `/LCWeb` ; si le
formulaire manque malgre tout, y naviguer explicitement (etape 3) est un **repli**.

**C'est ce formulaire qui fournit le compte Windows au moteur.** En client leger Web, `xrtdiva`
est lance par le service `DhsDivaAgent`, qui fait une authentification Windows avec le code
utilisateur et le mot de passe saisis (documentation Harmony, page « Identification en mode
client leger Web »).

> **Ne PAS creer `utilisateurHtml5.txt` pour le portail.** La meme page decrit ce fichier
> (`/divalto/sys/`), qui stocke ces identifiants, mot de passe compris, en clair, et ajoute :
> « Ce fonctionnement n'est valable que pour les programmes lances depuis XWIN ».

**Ce qui n'est PAS du ressort de ce skill** : si la page ne repond pas du tout, ou renvoie une
erreur de configuration serveur (`MachineToApplication`), c'est le **deploiement** qui est en
cause -- repertoire virtuel non converti en application IIS, pool arrete, compte de service.
Ces gestes demandent une elevation et se font cote serveur, pas depuis une session Claude.
La documentation Harmony les decrit (page « Installation automatisee du serveur de clients
legers Web ») : l'installateur `xLcwebInstall.dhop` (menu Harmony, « Parametrage : Installation
serveur client leger Web »), lance avec les droits d'administrateur, cree l'application IIS et
fixe le port et le nom d'application.

### Validation page d'accueil

Apres connexion reussie :
- Titre : `Divalto infinity - {Dossier} (vX.13)` en X.13 -- `{Dossier}` est le nom du dossier ouvert
  (`Papyrus` sur le dossier de demonstration) ; la version affichee suit celle de l'ERP
- Menu lateral gauche visible (section "Favoris")
- Barre d'outils en haut droite (Autres actions, Aide, Zoom, Imprimante)

### « Utilisateur inconnu » apres une connexion reussie

Si le formulaire a ete accepte mais que l'ERP repond **utilisateur inconnu**, le lancement web
**fonctionne** : le probleme est au niveau **Harmony** -- profil, environnement ou identifiant a
ajuster. Ne pas repartir sur le deploiement web, c'est une autre couche.

> **CHECKPOINT CP1 -- Connexion ERP**
> Presenter au collaborateur :
> - URL chargee et titre de la page d'accueil
> - Modules visibles dans le menu lateral
> Attendre validation avant de naviguer.

---

## 4. Navigation dans le menu (N2)

Le menu ERP est **un graphe de regroupements plats** (pas une arborescence imbriquee) :
chaque entree appartient a un regroupement, et certaines entrees de type `Page` naviguent
vers un autre regroupement. Les "niveaux" visuels sont le resultat de navigations successives
via des entrees `Page`.

**Types de choix** (combobox) :
- `Zoom` : feuille, l'enchainement est un **numero de zoom** -> ouvre un onglet
- `Programme` : feuille, l'enchainement est un **nom de fichier .dhop** -> ouvre un onglet
- `Page` : navigation, l'enchainement est un **code de regroupement cible** -> deploie

### Workflow

1. Cliquer sur **"Menu"** en bas a gauche pour deployer le menu
2. `browser_snapshot` -- identifier les modules (selecteur de regroupement racine)
3. Cliquer sur le **module** cible (ex: "Commerce & logistique")
4. `browser_snapshot` -- identifier les entrees du regroupement racine du module
5. Cliquer sur une entree **Page** (ex: "Fichiers" -> regroupement FIC) pour deployer
6. Repeter l'etape 4-5 tant qu'il reste des entrees `Page` a traverser
7. Cliquer sur une entree **Zoom ou Programme** (ex: "Articles")
8. `browser_tabs action=select index=1` -- basculer sur le nouvel onglet

**Indices visuels** :
- Entree `Page` cliquee : un nouveau panneau s'ajoute sur la droite (pas d'onglet)
- Entree `Zoom` / `Programme` cliquee : un nouvel onglet navigateur s'ouvre

Pour la liste complete des modules et regroupements principaux : voir
[reference/menu-structure.md](reference/menu-structure.md)

---

## 5. Consultation d'un zoom (N3)

Apres ouverture depuis le menu (N2), le zoom s'affiche dans un nouvel onglet.

### Identification

- **Titre de page** : `{Entite} - {Dossier} (vX.13) - {Mode} - {Ref} {Designation}` (deduit du titre de la page d'accueil X.13, non verifie)
  - Mode : Consultation, Modification, Creation
- `browser_snapshot` pour lire la structure

### Elements communs

- **Barre de navigation** : Premiere (Home), Precedente (Shift+F2), Suivante (F2), Derniere (End)
- **Actions** : Filtrer, Dupliquer (Ctrl+Inser), Creer (Inser), Modifier (F4), Supprimer (Suppr)
- **Zone de selection** : onglets Selection 1/2/3 avec filtres
- **Liste** : grille des enregistrements
- **Onglets detail** : sections de la fiche en bas

### Fermeture

`browser_tabs action=close` ferme l'onglet du zoom. L'onglet principal ERP reste ouvert.

Pour les patterns de lecture detailles : voir [reference/zoom-patterns.md](reference/zoom-patterns.md)

---

## 6. Verification post-compilation (N6)

**Cas d'usage principal du skill.** Apres creation/modification d'une entite, compilation et synchro SQL, verifier que le zoom fonctionne dans l'ERP.

### Prerequis

- Compilation terminee avec 0 erreur (skill `compiling-diva-projects`)
- Synchro SQL terminee (skill `syncing-diva-sql`)
- Si l'ERP etait ouvert avant la recompilation : le fermer (`browser_close`) et se reconnecter (les objets compiles sont charges au demarrage de session) ; dans le client natif, le collaborateur le ferme et le relance (section 1)

### Workflow

**Etape 1 -- Session ERP**

Si l'ERP n'est pas ouvert : executer la connexion (section 3, N1).
Si l'ERP etait ouvert avant recompilation : `browser_close` puis reconnecter (N1).
Si l'ERP est ouvert et pas de recompilation entre-temps : reutiliser la session.

**Etape 2 -- Ouvrir le zoom**

Option A -- **Via le menu** (N2) : naviguer dans l'arborescence jusqu'a l'entree du zoom. Verifier que l'entree est presente a l'emplacement prevu (module > sous-menu).

Option B -- **Via le zoom des zooms** (N4, section 8) : rechercher par numero de zoom. Utile si l'entree menu n'est pas encore creee.

**Etape 3 -- Verifier le zoom**

Apres ouverture, `browser_snapshot` et verifier :

| Element | Verification |
|---------|-------------|
| Titre de page | Contient le nom de l'entite et "Consultation" |
| Barre de navigation | Boutons Premiere/Precedente/Suivante/Derniere visibles |
| Mode | Consultation ou Liste selon la config du zoom |
| Onglets | Les onglets detail sont presents |
| Donnees | Au moins un enregistrement visible (si table existante) ou ecran vide avec bouton Creer (si table nouvelle) |

Si un element ne correspond pas aux attentes, prendre un `browser_take_screenshot` pour diagnostic visuel.

**Etape 4 -- Verification menu (optionnel)**

Verifier que l'entree est presente dans le menu au bon emplacement. Clic droit > "Modifier via F4" pour confirmer le numero de zoom et le regroupement (voir section 9, N5).

> **CHECKPOINT CP2 -- Verification post-compilation**
> Presenter au collaborateur :
> - Zoom ouvert : titre, mode, numero
> - Structure de l'ecran : onglets, champs, barre de navigation
> - Donnees : premier enregistrement ou ecran vide (table nouvelle)
> - Menu : entree presente a l'emplacement prevu (si applicable)
> - Screenshot si anomalie detectee
> Attendre validation.

---

## 7. Coherence technique via F1 "A propos du Zoom" (CP3)

Apres CP2, valider que le binaire reellement charge correspond aux specifications de
generation. La dialog **F1 "A propos du Zoom"** expose les metadonnees techniques du
zoom actif : RecordSQL, Table SQL, Masque, Module, Base, Power Search.

### Workflow

1. S'assurer d'etre sur l'onglet du zoom ouvert (pas l'onglet ERP principal)
2. `browser_press_key` avec `F1` (ou menu Aide > "A propos du Zoom")
3. `browser_snapshot` ou `browser_take_screenshot` pour capturer la dialog
4. Extraire les champs affiches (voir [reference/apropos-dialog.md](reference/apropos-dialog.md))
5. Comparer avec les valeurs attendues (voir tableau ci-dessous)
6. `browser_click` sur "OK" pour fermer la dialog

### Tableau de coherence

| Champ F1 | Source attendue cote generation |
|----------|--------------------------------|
| RecordSQL | Token `recordsql` de naming-diva-entities |
| Table | Nom de la table SQL (parametre `--table`) |
| Masque | Fichier .dhof genere par manipulating-dhsf-screens (token `fichier_masque`) |
| Module | Fichier .dhop genere par generating-zoom-sql (token `fichier_zoom`) |
| Base donnees | Base active du dossier -- typiquement `BaseXrpX13` en dev |
| Power Search / Reference | Nom de l'entite (token `entite`) |

**Power Search** est un moteur de recherche integre de l'ERP, sans impact sur la generation.
Le champ `Reference` doit simplement correspondre au nom d'entite.

### Diagnostic en cas d'ecart

| Ecart observe | Cause probable |
|---------------|----------------|
| RecordSQL differe | Mauvais nom calcule par naming-diva-entities ou erreur dans le mchk |
| Table differe | Dictionnaire .dhsd non synchronise ou mauvais parametre --table |
| Masque .dhof non trouve | manipulating-dhsf-screens n'a pas produit le fichier au bon emplacement, ou compilation echouee |
| Module .dhop non trouve | generating-zoom-sql n'a pas ete compile, ou .dhsp absent du sous-projet |
| Base != BaseXrpX13 | Dossier incorrect a l'ouverture, ou config de session erronee |
| Version module ancienne | L'ERP n'a pas ete relance apres recompilation (redemarrer la session ERP) |

> **CHECKPOINT CP3 -- Coherence technique F1**
> Presenter au collaborateur un tableau 2 colonnes :
> - Valeur observee dans F1 (RecordSQL, Table, Masque, Module, Base)
> - Valeur attendue (calculee a partir des tokens de naming-diva-entities)
> Mettre en evidence les lignes avec des ecarts.
> Attendre validation avant de passer a la suite (integration menu, tests fonctionnels).

---

## 8. Zoom des zooms (N4)

Consulter la definition technique d'un zoom enregistre dans l'ERP.

### Acces

1. Sur la page d'accueil ERP, cliquer sur **"Autres actions"** (icone 3 points verticaux, haut droite)
2. `browser_snapshot` -- identifier le menu deroulant
3. Cliquer sur **"Gestion des Zooms"** (raccourci Shift+F7)
4. `browser_tabs action=select index=1` -- basculer sur le nouvel onglet

### Rechercher un zoom par numero

1. `browser_snapshot` -- la page affiche "Description des zooms applications"
2. Cliquer sur **"Rechercher"** dans la barre d'outils
3. `browser_snapshot` -- une boite de dialogue apparait avec "Chaine a rechercher"
4. `browser_type` le numero du zoom (ex: "9000")
5. `browser_click` sur "Valider" dans la boite de dialogue
6. La liste se positionne sur le zoom trouve

### Mode fiche

Pour voir le detail complet : cliquer sur la ligne du zoom puis sur **"Mode fiche ou mode liste"** (Shift+F4).

Pour la description des champs : voir [reference/zoom-fields.md](reference/zoom-fields.md)

---

## 9. Configuration du menu (N5)

Consulter la definition technique d'une entree du menu.

### Workflow

1. **Clic droit** (`button: "right"`) sur l'entree dans le menu lateral
2. `browser_snapshot` -- menu contextuel avec 4 options
3. Cliquer sur **"Modifier via F4"**
4. `browser_tabs action=select index=1` -- basculer sur le nouvel onglet
5. "Choix du Menu {module} - Consultation" s'affiche en mode liste

### Basculer en mode fiche

Cliquer sur l'entree souhaitee dans la liste puis sur **"Mode fiche ou mode liste"** (Shift+F4) pour voir le detail.

Pour la description des champs : voir [reference/menu-config-fields.md](reference/menu-config-fields.md)

---

## 10. Gestion de la session (N7)

### Garder l'ERP ouvert

- Entre deux consultations de zoom, ne pas fermer l'ERP
- Permet d'enchainer navigation, verification, consultation sans redemander les credentials
- `browser_tabs action=list` pour verifier l'etat des onglets

### Fermer l'ERP

Fermer **uniquement** quand :
- Une recompilation a ete effectuee (les objets compiles sont charges au demarrage)
- La session est terminee

Procedure : `browser_close` ferme tous les onglets. A la prochaine operation, reconnecter via N1.

---

## 11. Fichier produit par l'ERP : attendre qu'il soit libere (N8)

**Quand** : un controle porte sur un fichier que l'ERP **produit** -- export CSV, fichier
d'echange -- pendant ou juste apres le traitement qui l'ecrit.

**Le piege (#913).** Un programme DIVA peut ouvrir le fichier qu'il ecrit en acces
exclusif (`WinCreateFile(..., GENERIC_WRITE, 0, ...)` : le `0` est le mode de partage).
Tant qu'il ne l'a pas ferme, aucun autre processus ne peut le lire : `PermissionError:
[Errno 13] Permission denied`. Il n'y a donc **pas de controle anticipe** possible sur un
fichier en cours d'ecriture. Et **compter les fichiers ne suffit pas** : le dernier existe
deja alors qu'il est encore verrouille.

**Le second piege : un fichier deja la n'est pas le bon.** Le dossier de sortie garde
ceux du traitement precedent, sous les memes noms. Sans instant de reference, un fichier
laisse par un traitement precedent est declare pret aussitot -- l'attente rend la main en
0 seconde, sur les anciennes donnees. `--depuis` donne cet instant : un fichier ne compte
que s'il a ete ecrit apres.

**La procedure** : avant toute lecture, attendre sur **existence et deverrouillage** de
chaque fichier attendu -- pas sur l'un des deux -- en donnant l'instant a partir duquel
le fichier doit avoir ete ecrit.

```
py testing-erp/scripts/attendre_fichiers.py --dossier <dossier_de_sortie> \
    --motif "<motif, ex. liste_*.csv>" --nombre <N> \
    --depuis maintenant [--delai 900] [--intervalle 2]
py testing-erp/scripts/attendre_fichiers.py --fichier <chemin> [--fichier <chemin> ...] \
    --depuis "AAAA-MM-JJTHH:MM"
```

- Pret = le fichier existe, une ouverture en lecture suivie de la lecture d'un octet
  reussit, **et** il a ete ecrit apres l'instant donne. Un fichier vide mais libere est
  pret (`octets: 0`) : le verrou est le signal, pas la taille.
- `--depuis maintenant` = l'instant du lancement : a lancer **avant** de declencher le
  traitement dans l'ERP (en tache de fond), sinon donner l'horodatage du declenchement.
- Exit 0 : tous prets. Exit 1 : delai depasse, avec la liste des `manquants`, des
  `verrouilles` et des `perimes` (presents, mais ecrits avant l'instant de reference ;
  en mode `--dossier` ils ne bloquent pas, ils ne comptent simplement pas dans `trouves`).
  Pour un traitement long (plusieurs minutes), lancer l'attente en tache de fond et ne
  lire les fichiers qu'apres son exit 0.
- Sans `--depuis`, rien n'est faux, mais rien n'est promis non plus : la sortie porte
  `fraicheur.exigee: false` et le dit.
- Le dire dans la procedure de test remise au collaborateur : un fichier produit par
  l'ERP se verifie **apres** sa liberation, jamais en cours d'ecriture.

**Mesure et limites.**
- **Mesure** : la semantique Windows du mode de partage 0 -- un fichier ouvert ainsi
  existe, et un autre processus echoue a l'ouvrir avec `Errno 13`. Reproduit hors ligne
  par `CreateFileW` dans `tests/test_attente_fichiers.py` (cas 1), qui rejoue aussi le
  verrou relache pendant l'attente, et le fichier d'un traitement precedent (cas 8 a 11).
- **Non verifie** : que tout programme DIVA qui ecrit un fichier l'ouvre ainsi.
  Et un programme qui
  fermerait puis rouvrirait son fichier en cours de traitement (non observe) paraitrait
  libre entre deux ecritures : l'attente rendrait la main trop tot, `--depuis` n'y change
  rien (le fichier est alors frais **et** libre).
- **Limite de l'horodatage** : la date d'un fichier vient de l'**horloge** de la machine
  qui l'a ecrit. Sur un partage reseau desynchronise du poste qui attend, un fichier neuf
  peut paraitre ancien (attente inutile jusqu'au delai) ou l'inverse. Ecart non mesure :
  en cas de doute, vider le dossier de sortie avant de lancer le traitement.
- **Le mode dossier n'interdit pas le surplus** : `--nombre N` attend **au moins** N
  fichiers frais ; `trouves` dit combien ont ete comptes.

---

## 12. References

### Fichiers de reference du skill
- [reference/menu-structure.md](reference/menu-structure.md) -- graphe de regroupements, Zoom/Programme/Page, modules
- [reference/zoom-patterns.md](reference/zoom-patterns.md) -- structure ecran, raccourcis, lecture de donnees
- [reference/zoom-fields.md](reference/zoom-fields.md) -- champs du zoom des zooms, mapping M4
- [reference/menu-config-fields.md](reference/menu-config-fields.md) -- champs de la fiche menu
- [reference/apropos-dialog.md](reference/apropos-dialog.md) -- dialog F1 "A propos du Zoom" (CP3)

