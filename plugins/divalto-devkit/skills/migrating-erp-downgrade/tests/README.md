# Tests de `migrating-erp-downgrade`

```
py migrating-erp-downgrade/tests/test_montee_version_verifiee.py
py migrating-erp-downgrade/tests/test_paire_surcharge.py
py migrating-erp-downgrade/tests/test_controle_sources_objets.py
```

## `test_montee_version_verifiee.py` -- montee de version d'une surcharge (#230, 9 cas)

Le retour terrain avait reconstruit la semantique de deux actions `xwin7` **en extrayant les
chaines du binaire**, faute de documentation accessible. **Mesure refaite** : ce que le
binaire permet de verifier se verifie, y compris son point le plus
utile. Ce qui ne s'y verifie pas n'est pas ecrit dans la page.

### Ce que ces cas gardent

| Cas | Ce qu'il empeche |
|---|---|
| 1 | qu'un parametre perde **sa ligne de tableau** (la simple presence du mot ailleurs ne suffit pas) |
| 2 | que le piege **`-Base_Nm1`** redevienne une prescription, **ou perde sa preuve** |
| 3-4 | que les **deux niveaux de preuve** (`[binaire]`, `[observe]`) soient effaces, ou qu'un point non reproduit (marque `[rapporte]`, vocabulaire d'un journal non observe, code de sortie « cosmetique ») revienne dans la page |
| 5 | que la demarche perde l'analyse a blanc, la raison de vider le journal, ou le run par `.dhpt` |
| 6 | que la table de `compiling-diva-projects` **redocumente** la syntaxe au lieu de renvoyer -- ou qu'elle perde les deux actions, alors que c'est **la page ou le partenaire a cherche** |
| 7 | qu'une **URL de wiki interne** ou un chemin de poste entre dans une page distribuee |
| 9 | que la page cesse d'expliquer pourquoi une **montee** de version est documentee dans un skill nomme `downgrade` |

### Validation : 12 mutations, 12 discriminantes

Deux faiblesses des cas, **toutes deux « satisfait par une autre occurrence »** :

1. Le cas 1 cherchait le parametre **dans la page entiere** ; supprimer sa ligne de tableau
   ne le faisait pas tomber, le mot survivant dans la demarche. Il lit desormais **les lignes
   de tableau**.
2. Le cas 4 cherchait une marque de preuve dans une **fenetre de 400 caracteres** autour du
   point : la fenetre attrapait la marque d'un point **voisin**. Les cas lisent desormais **la
   phrase** qui porte le point.

Et une faiblesse de l'**outil** de decoupage, corrigee en deux temps :

3. Couper sur chaque fin de ligne hachait les phrases d'un markdown a la ligne dure -- la
   negation d'une phrase pouvait tomber sur la ligne suivante, et « ...un `-Base_Nm1` **qui
   n'existe / pas** » etait lu comme une **prescription**. Puis, une fois les lignes
   recollees, couper a chaque ligne de **citation** (`>`) rehachait les encadres. Le
   decoupeur recolle donc les lignes d'un meme paragraphe et retire le marqueur de citation
   avant de decouper.

> **Deux de ces trois corrections ont porte sur la PAGE, pas sur le test** : les marques de
> preuve etaient placees **apres** le point de la phrase qu'elles qualifiaient. Un lecteur
> qui s'arrete a la phrase ne les voyait pas non plus.

## test_paire_surcharge.py -- deux objets, une paire (#966)

Le skill affirmait qu'une surcharge `OverWrite` est fusionnee dans l'objet standard, et un
script cherchait cette fusion sur le disque. Elle n'existe pas : le partenaire ne recompile
jamais le standard, et le runtime assemble les deux objets **en memoire**. Mesure : apres un
`buildall` complet, l'objet standard garde sa date de livraison.

| Cas | Ce qu'il refuse |
|---|---|
| 1 | le retour d'une forme **affirmative** de la fusion -- pas le mot seul, que la correction emploie en le niant. Les formes propres a la fusion se cherchent dans **tout le plugin** ; « recompile le standard », trop generique, dans les pages de ce skill seulement |
| 2 | le retour du script, d'un renvoi vers lui, ou d'une **description** de la verification retiree (« integrite des surcharges », « verificateur overWrite »...) dans tout le plugin, catalogues compris |
| 3 | la perte de la moitie **vraie** : deux sources, deux objets, un lien a double sens, une paire en memoire |
| 4 | la disparition de la raison : le partenaire ne recompile jamais le standard |
| 5 | un scenario qui prescrit a nouveau la fusion au lieu de la faire corriger |
| 6 | la disparition de la mesure qui fonde la correction, dans **les deux** pages qui portent la paire |
| 7 | la perte de la restriction aux `.dhsp`, et de l'exception des masques (copie `_base`) |

Les enonces se cherchent **dans leur section** et sur le texte **sans accents graves**.

**Ce que des mutations ont mesure.** Sur quatre mutations ciblees, trois survivaient : la mesure retiree de la page
de reference (le cas 6 ne lisait que `SKILL.md`), une fusion paraphrasee dans `SKILL.md`,
l'ancien ordre de compilation reformule. Deux autres passaient aussi : une fusion
reaffirmee dans un autre skill (le cas 1 ne lisait que 3 pages), une description perimee
dans un catalogue (le cas 2 ne cherchait que le nom du script). Et le cas 1 refusait une
phrase **vraie** : il interdisait « regle d'or », que le plugin emploie six fois pour
d'autres regles. Sur le code d'avant, les 7 cas tombent -- mais 4 d'entre eux (3, 4,
6, 7) sur « section introuvable », c'est-a-dire sur la **structure** de la page, pas sur son
contenu.

**Ce qui est desormais garde** : la mesure dans les deux pages (cas 6), la fusion dans tout
le plugin (cas 1), les descriptions perimees (cas 2) ; « regle d'or » n'est plus interdite.
Les paraphrases ne le sont pas (limite ci-dessous).

**Limite, mesuree** : ce sont des gardes **litterales**. Une fusion reaffirmee en d'autres
mots, ou l'ancien ordre de compilation reformule, les traversent. Elles empechent le retour
des phrases retirees ; elles ne remplacent pas la relecture.

**Dependance a deux fichiers partages** : le cas 2 lit `discovering-skills/reference/catalog.json`
et `instructions/CATALOG.md`. Il reste en echec tant que leurs descriptions du skill
evoquent la verification retiree.

## `test_controle_sources_objets.py` -- fin de migration : chaque source a son objet (17 cas)

L'ancienne verification (symbole de la surcharge dans l'objet standard, dates des objets) a
ete retiree avec son script : le processus finissait sans aucune etape de verification. Le
controle qui la remplace, `scripts/check_sources_objets.py`, se juge sur un faux projet
construit dans un repertoire temporaire.

| Cas | Ce qu'il garde |
|---|---|
| 1 | la source sans objet est listee, **et elle seule** ; les decomptes (trouvees, ecartees, controlees) |
| 2, 2b | les copies `_base` des masques ecartees et annoncees **en tete** (JSON et resume) ; une copie `_base` qui aurait un objet n'est **pas tue** |
| 2c | chaque `--sources` est lu, pas seulement le dernier |
| 2d | le suffixe `_base` est reconnu quelle que soit la casse |
| 2e | `--objets` absent : erreur d'usage, pas une trace de pile |
| 2f | un include (nom `<xx>pc` / `<xx>tc`, ou en-tete `;>include`) est ecarte, pas declare sans objet ; une source ordinaire sans objet reste signalee |
| 3 | exit 0 quand chaque source a son objet |
| 4 | **aucun faux vert** : un repertoire sans source rend « rien a controler », exit 1 |
| 5 | repertoire absent : exit 2 |
| 6 | **aucune date** : un objet plus ancien ou plus recent que sa source ne change pas le verdict |
| 7, 8 | l'extension de l'objet est celle de SA correspondance ; la casse est ignoree |
| 9 | ce qui n'est pas controle est dit (sous-repertoires, autres extensions) |
| 10 | le controle est la **derniere** etape de la carte du processus (`SKILL.md`) |
| 11 | la table de correspondance de la page est **celle du script** |
| 12 | la page dit pourquoi l'ancienne verification a ete retiree |

Sur le code d'avant, le script n'existe pas : les 17 cas tombent. Chaque regle a ete mutee
une a une sur une copie (correspondance fausse, `_base` non ecartee ou tue, faux vert,
comparaison de dates ajoutee, casse respectee, ordre du rapport, page et carte) : chaque
mutation tombe sur son cas.
