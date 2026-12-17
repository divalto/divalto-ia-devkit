# Tests de `testing-erp`

```
py testing-erp/tests/test_connexion_verifiee.py
py testing-erp/tests/test_attente_fichiers.py
py testing-erp/tests/test_client_et_outillage.py
py testing-erp/tests/test_service_web.py
```

## `test_client_et_outillage.py` -- le client et l'outillage (#675, #692, 8 cas)

Deux retours terrain : un collaborateur testait dans le **client natif** pendant que le skill
ouvrait une session web qu'il n'utilisait pas (#675) ; une session n'avait que l'extension
Claude in Chrome, et la seule regle du skill (« si les outils `browser_*` ne sont pas
disponibles, redemarrer la session ») concluait a tort « disponible » -- l'extension expose
`browser_batch`, et aucun des huit outils que le skill emploie (#692).

| Cas | Ce qu'il empeche |
|---|---|
| 1 | que le skill agisse avant de savoir dans quel client le collaborateur teste, ou ouvre un navigateur pour le client natif ; qu'un autre skill (`SKILL.md` ou `reference/`) le reduise a Playwright (#675) |
| 2 | que la liste des outils Playwright diverge de ceux qu'emploient les workflows, ou que la regle ecrite accepte une autre extension (listes d'outils reelles de trois familles) (#692) |
| 3 | qu'une requete sur la base passe pour la verification d'un programme : elle verifie une synchro (decision) |
| 4 | que le client natif soit teste sans avoir ete relance apres une recompilation (decision) |
| 5 | que le skill gere Playwright a la place de l'utilisateur, ou propose de redemarrer la session au lieu de signaler l'absence des outils (decision) |
| 6 | un renvoi « Nk, section m » qui vise une autre section (defaut ancien : « N4, section 7 », « section 8, N5 ») |
| 7 | un titre attendu en `(vX.12)`, ou portant `Papyrus` en dur : en X.13 la page d'accueil affiche `Divalto infinity - {Dossier} (vX.13)`, `Papyrus` n'etant que le dossier de demonstration (defaut ancien, confirme) |
| 8 | que la connexion ERP perde son lien avec le compte Windows : elle passe par la page de connexion, ou le collaborateur saisit son compte Windows -- un 401 n'est donc pas le cas normal (decision) |

Ces cas lisent les pages : ils prouvent que la consigne est ecrite au bon endroit, pas que
Claude la suit (cela releve des evals `test-dans-le-client-natif`,
`session-sans-outils-playwright`, `service-web-en-erreur`).

## `test_service_web.py` -- le pre-controle du service web (#927, 16 cas)

Le retour terrain : le client leger Web repondait une erreur `MachineToApplication`
(repertoire virtuel non converti en application IIS), le navigateur l'a decouverte apres coup,
et le lot a ete clos sur la compilation et le lint. Les reponses sont **fabriquees** par un
serveur local (`127.0.0.1`, port libre) : aucun service reel n'est interroge.

| Cas | Ce qu'il rejoue |
|---|---|
| 1 | l'erreur `MachineToApplication` -> `application_iis`, exit 1, geste a elevation |
| 2, 3, 4 | service sain (302 puis 200) -> exit 0, et un 302 vers la page d'erreur livre l'erreur (la redirection est suivie) ; 404 -> `introuvable`, URL a demander ; port ferme -> `injoignable` |
| 5 | 401 -> `authentification`, exit 1 : la documentation Harmony fait passer l'authentification Windows par le formulaire de l'ERP, un 401 n'est pas prouve sain -- et il pourrait masquer l'erreur que le pre-controle doit voir |
| 6 | 403 -> `refuse`, 503 -> `erreur_serveur`, exit 1 |
| 7 | un proxy d'environnement ne repond pas a la place du serveur |
| 8 | une URL qui porte un identifiant est refusee sans le recopier ; une URL sans schema aussi |
| 9 | sans `--url`, la sortie le dit (`url_par_defaut`) -- l'adresse par defaut est remplacee par le faux serveur, le vrai port 8080 n'est jamais interroge |
| 10 | la procedure lance le pre-controle avant la connexion, dit de ne pas ouvrir le navigateur sur exit 1 sauf l'exception `authentification` (reprise par l'eval de connexion), et quoi faire de chaque verdict |
| 11 | une redirection qui n'aboutit pas (boucle, sans adresse, vers `ftp://`) -> `redirection`, exit 1 -- elle donnait `repond` |
| 12 | https dont le certificat n'est pas reconnu -> `certificat`, et non « aucune reponse » (l'erreur d'urllib est simulee, aucun certificat n'est fabrique) |
| 13 | un `--delai` nul, negatif ou infini est une erreur d'usage (exit 2) -- il plantait ou donnait `injoignable` |
| 14 | l'extrait est decode dans le jeu de caracteres que declare le serveur |
| 15 | le marqueur `MachineToApplication` n'est lu que sur une erreur : une page saine qui le cite repond |
| 16 | https sur un port qui parle http : la cause dit que la negociation https a echoue, et non « aucune reponse » |

**Non verifie** : le texte d'une page d'erreur IIS reelle (sa langue ; ASP.NET masque le detail
aux requetes distantes, le verdict serait alors `erreur_serveur`), et ce que repond un client
leger Web sain a un GET anonyme.

## `test_connexion_verifiee.py` -- le flux de connexion (#222, 8 cas)

Le retour terrain a l'origine de ces cas est un **feuilleton de debogage en cinq episodes**,
et **les trois du milieu sont une fausse piste** : le remede a ete cherche du cote de
`utilisateurHtml5.txt` pendant trois sessions, jusqu'a ce que le dernier episode etablisse
que **c'est la page de login qui alimente le lancement du moteur**.

Quatre des cinq issues sont **hors perimetre** (deploiement serveur : application IIS, pool,
compte de service -- gestes a elevation). Seul le dernier episode a produit du livrable.

### Ce que ces cas gardent

| Cas | Ce qu'il empeche |
|---|---|
| 1 | que l'URL de repli quitte le **mode operatoire** pour ne survivre que dans le texte |
| 2 | que la **fausse piste redevienne une prescription** |
| 3 | que l'**incertitude** sur la redirection soit effacee, **ou** que l'URL de depart change alors qu'elle n'est pas levee |
| 4 | qu'une insertion casse la **numerotation** du workflow |
| 5 | que la **frontiere avec le deploiement** disparaisse, et invite a repartir dans un terrier ou Claude ne peut rien |
| 6 | que « utilisateur inconnu » soit relu comme un probleme de deploiement |
| 8 | qu'un mot de passe en clair soit **suggere**, ou qu'un chemin de poste entre dans une page distribuee |

### Validation : 9 mutations, 9 discriminantes

Le harnais a montre **deux faiblesses des cas**, toutes deux de la meme famille --
**une assertion satisfaite ailleurs que la ou elle croyait regarder** :

1. Le cas 1 cherchait l'URL **dans la page entiere**. La supprimer du mode operatoire ne le
   faisait pas tomber : elle subsistait dans le texte explicatif. Il s'ancre desormais sur
   **l'etape numerotee**.
2. Le cas 2 ne tombait pas quand la mise en garde devenait une prescription, et la cause est
   plus profonde : **le decoupeur de phrases etait mis en defaut par le gras markdown**.
   `...txt`.** Ce fichier` ne coupe pas -- le caractere avant l'espace est `*`, pas `.` --
   donc toute la mise en garde formait **une seule phrase**, et son marqueur de refutation
   couvrait la prescription voisine.

> **Le meme decoupeur naif vit dans 5 suites soeurs** (`coding-diva-advanced` x2,
> `manipulating-dhsf-screens` x3), et le motif qui le met en defaut apparait **133 fois**
> dans les pages qu'elles controlent. **Signale, non corrige ici** : ces suites appartiennent
> a d'autres skills.

## `test_attente_fichiers.py` -- un fichier produit par l'ERP (#913, 16 cas)

Le retour terrain : la lecture d'un CSV en cours de production echouait
(`PermissionError: [Errno 13]`), parce que le programme DIVA ouvre le fichier en mode de
partage 0. Et le dernier fichier existe deja alors qu'il est encore verrouille : compter
les fichiers ne suffit pas.

| Cas | Ce qu'il rejoue | Nature |
|---|---|---|
| 1 | **Temoin** : un fichier tenu par `CreateFileW(..., GENERIC_WRITE, 0, ...)` -- l'appel que cite le retour -- **existe**, et un autre processus echoue a l'ouvrir avec `Errno 13`. C'est la mesure hors ligne de la semantique du verrou. | mesure |
| 2, 3 | Fichier absent : delai depasse, `manquants`, exit 1. Fichier libre : pret tout de suite, taille mesuree. | comportement |
| 4 | Fichier **present mais verrouille** : pas pret, `verrouilles`, exit 1 -- l'existence ne suffit pas. | comportement |
| 5 | Verrou **relache pendant l'attente** : le script le voit et rend la main. | comportement |
| 6 | Mode dossier : N fichiers attendus, tous presents **et** tous deverrouilles. | comportement |
| 7 | La procedure de `SKILL.md` dit les deux conditions, nomme le script, et ce qui n'est pas verifie. L'ancre porte sur la phrase entiere (« avant toute lecture, attendre sur existence et deverrouillage de chaque fichier attendu ») : une negation qui garderait les mots-cles ne passe plus. | ancrage |
| 8 | Sans `--depuis`, l'age n'est pas regarde -- et la sortie le DIT (`fraicheur.exigee: false`). Le script restait permissif ; ce qui change, c'est qu'il ne le tait plus. | comportement |
| 9 | `--depuis maintenant` : un fichier laisse par le traitement PRECEDENT n'est pas pret (`perimes`, exit 1) ; reecrit pendant l'attente, il le devient. Sans cela, l'attente rendait la main en 0 seconde sur les anciennes donnees. | comportement |
| 10 | Mode dossier : deux fichiers anciens ne sont pas deux fichiers attendus (`trouves: 0`), puis 1, puis 2 a mesure que le traitement les reecrit. Le temoin montre que **sans** `--depuis` les memes fichiers suffisaient. | comportement |
| 11 | `--depuis` accepte un horodatage `AAAA-MM-JJTHH:MM[:SS]` et refuse ce qui n'en est pas un (exit 2, usage). | comportement |
| 12 | La page dit la limite : sans instant de reference, un fichier d'un traitement precedent est declare pret ; et l'horodatage vient de l'horloge qui a ecrit le fichier. | ancrage |
| 13 | Mode dossier : un **sous-dossier** dont le nom correspond au motif n'est pas un fichier -- il comptait comme pret, avec ou sans `--depuis`. | comportement |
| 13b | Mode dossier : un fichier **disparu** entre la liste et la mesure ne compte pas (la liste est simulee, `mesurer` est appelee directement). | comportement |
| 14 | Mode dossier : un fichier **perime** ne bloque pas, il ne compte pas dans `trouves` -- et la page le dit. | comportement et ancrage |
| 15 | L'eval exige `--depuis` et fait rapporter les fichiers perimes. | ancrage |

Le verrou est tenu par le processus du test pendant que le script d'attente tourne dans un
**autre** processus : la situation du collaborateur. Hors Windows, les cas qui posent le
verrou sont sautes.

**Contre l'etat d'avant** : le script n'existait pas ; les cas 2 a 7 tombent donc pour une
raison de structure (script absent, section absente), et le cas 1 -- la mesure -- passe dans
les deux etats. C'est lui qui etablit que le defaut rapporte est reel.

**Les cas 8 a 12 gardent un second defaut** : le script declarait prets les
fichiers d'un traitement precedent (exit 0 en 0 s). Rejoues contre la version qui precede leur
correction -- le script existait alors, avec ses 7 cas verts -- **les cinq tombent** ; les cas
1 a 7 y passent. Le defaut ne se voyait donc pas dans le resultat de la suite : il se voyait
dans ce que la suite ne demandait pas.

> **Un piege rencontre en ecrivant le cas 7** : il cherchait la premiere occurrence du titre
> de la section, qui figure aussi dans le sommaire -- il lisait le sommaire. Il s'ancre sur
> la ligne de titre `## N. Fichier produit par l'ERP`.
