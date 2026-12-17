# Compiler tous les projets d'un repertoire, et trouver les objets orphelins

## Compiler tous les projets (`--all-projects`)

```
py compiling-diva-projects/scripts/compile_project.py --all-projects "<repertoire des .dhpt>" \
    --profile "<PROFIL>" --log-dir "<repertoire des rapports>" [--action buildall]
```

- **Ce qui est compile** : les projets de **surcharge** et les projets **specifiques** du
  repertoire (pas de ses sous-repertoires). Un add-on est l'un ou l'autre : un sous-projet
  specifique dans un projet de surcharge, ou un projet specifique. **Un projet standard ne se
  recompile jamais** : il est ecarte et nomme dans la sortie (`ecartes`), et le mode
  `--project` le refuse aussi.
- **Comment le type est reconnu** -- mesure du 2026-10-12 sur les 14 projets du standard X.13
  et les 7 projets de deux workspaces de partenaire :

  | Type | 1re ligne du `.dhpt` | Repertoire objet du profil |
  |---|---|---|
  | surcharge | `xwin-s-projet` | `repobjetsurcharge` (son `repobjet` : les objets du standard) |
  | specifique | `xwin-projet` | `repobjet` |
  | standard | `xwin-projet` | aucun `repobjet` dans aucun profil |

  Les profils sont lus dans le `.dhpt` seul -- pas dans les fichiers `.user` de l'IDE -- ; un
  `repobjet=""` compte comme absent.

- **Jamais en parallele.** Les projets d'un partenaire ecrivent souvent dans le **meme**
  repertoire objet, et partagent des fichiers : chacun passe par `compile_project.py` en mode
  projet unique (memes garde-fous, meme verdict), le suivant demarre a la fin du precedent.
  Un projet en echec arrete la serie ; les suivants sont listes dans `non_lances`.
- **L'ordre.** On ne sait pas, chez un partenaire, quel projet depend d'un autre. Par defaut :
  la surcharge du projet « divalto modules communs » d'abord (les autres la surchargent
  souvent), puis les autres par nom. C'est un conseil, pas une regle : `--order <x.dhpt>`
  (repetable) fait passer des projets en tete, dans l'ordre donne.
- **Le profil est verifie dans tous les projets avant le premier lancement.** S'il manque a un
  seul, rien n'est genere ni lance, et la sortie nomme les projets qui ne l'ont pas. Comme en
  mode projet unique, un projet dont aucun profil n'est lu ne bloque pas.
- **Chaque projet a son dossier** dans `--log-dir` (`NN_<nom>/` : rapport, `.ps1`, captures) --
  sauf si le chemin du `.ps1` y atteindrait 260 caracteres : le `.ps1` et ses captures vont
  alors dans le dossier temporaire, comme en mode projet unique.
- Sortie : `ordre`, `ecartes`, `projets[]` (type, code de retour, resultat complet du mode
  projet unique), `arret_apres`, `non_lances`, `success`, `up_to_date`. Codes : 0 / 1 / 3
  (`--no-execute`).

## Un profil de production exige une confirmation

Un profil peut ecrire les objets sur le serveur de production -- forme relevee dans un projet
de partenaire, que la documentation Xwin ne decrit pas :

```
[profil]
nom="<profil> production"
repobjetsurcharge="//<serveur>/divalto_erp/env/production/specifs/objets"
environnement="Production"
```

Compiler avec ce profil remplace les objets que la production execute. `compile_project.py`
le **refuse**, en mode `--project` comme en mode `--all-projects`, et nomme le repertoire objet
et le serveur vises. Montrer ce message au collaborateur ; **seul lui** autorise
`--confirm-production`. `--no-execute` ne compile rien : il rend la cible (`production`) sans
la confirmation.

## La reconstruction complete ne supprime pas les objets orphelins

`buildall` -- « Reconstruire tout le projet » -- se fait, pour chaque sous-projet, en deux
etapes : « suppression de tous les fichiers objets du sous-projet », puis « compilation de
tous les sources du sous-projet » (documentation Xwin, « Pour reconstruire tout un projet »).
Elle supprime donc les objets des sources **declarees**, pas le repertoire. Un objet dont la
source a ete retiree du projet n'est plus un objet du sous-projet : **il reste**, et aucun
rapport ne le dit (#618). Tant que son repertoire figure dans les chemins implicites, il reste
trouvable par son nom : Harmony cherche un fichier dont le chemin n'est pas precise « en suivant
le premier chemin implicite puis, si nécessaire, en suivant le second, le troisième et ainsi de
suite jusqu'à trouver le fichier » (documentation Harmony, « Chemins implicites »).

Dans un projet de surcharge, « seuls les fichiers se trouvant dans les dossiers de surcharge
sont compiles » (documentation Xwin, « Construction / compilation d'un sous-projet
surcharge ») : un programme standard n'est reconstruit dans le repertoire de surcharge que si
on l'y a place.

```
py compiling-diva-projects/scripts/find_orphan_objects.py --projects-dir "<repertoire des .dhpt>" --profile "<PROFIL>"
```

- **Detection seule** : rien n'est supprime. Le collaborateur verifie, puis supprime a la main.
- Lit le repertoire objet de chaque projet pour le profil (un chemin harmony `/specifs/...`
  se resout par `divaltopath.cfg`, ou par `fconfig` si les deux fichiers `.cfg` sont absents) ;
  les projets qui ecrivent dans le meme
  repertoire sont lus **ensemble** : un objet n'est signale que si aucun d'eux ne declare sa
  source.
- Sources declarees : les `fic=` du `.dhpt`, de ses sous-projets listes, et des `.dhps` de
  surcharge du repertoire. Objet -> source, mesure sur deux workspaces de partenaire :
  `.dhop` <- `.dhsp`, `.dhof` <- `.dhsf` **ou `.dhse`**, `.dhoi` <- `.dhsi`, `.dhoq` <- `.dhsq`,
  `.dhod` <- `.dhsd` -- et, dans un projet de surcharge, `<dictionnaire>u.dhod` <- le
  dictionnaire standard declare (`gtfdd.dhsd` ecrit `gtfddu.dhod`).
- Objets lus : `.dhop .dhof .dhoi .dhoq .dhod`, au seul niveau du repertoire objet.
- « Sans source declaree dans les projets lus » n'est pas forcement orphelin : un objet peut
  venir d'un projet range ailleurs, ou d'un add-on livre compile.
- Mesures du 2026-10-12 : un workspace d'un projet, 73 objets, 0 signale ; un workspace de six
  projets partageant un repertoire objet, 1 260 objets, 30 signales -- 28 programmes aux noms
  du standard qu'aucun dossier de surcharge ne declare, un RecordSql et un dictionnaire.
- Codes : 0 rien a signaler ; 1 objets signales ; 2 verdict incomplet (repertoire objet non
  resolu ou illisible, profil absent, sous-projet liste mais introuvable :
  `sous_projets_introuvables`, ses objets seraient signales a tort). Un objet signale
  l'emporte (code 1), et le constat dit alors le verdict incomplet.
