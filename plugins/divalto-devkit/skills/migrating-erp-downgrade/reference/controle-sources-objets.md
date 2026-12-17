# Fin de migration -- chaque source a-t-elle son objet ?

> Derniere etape du processus de migration (carte du `SKILL.md`). Apres la recompilation
> du specifique, on verifie que **chaque source du repertoire des sources a un objet**. Une
> source sans objet n'a pas ete compilee : c'est ainsi que passent a cote, sans aucune
> erreur de compilation, les sources qui ne sont declarees nulle part.

## Contenu

- La commande
- La correspondance source -> objet
- Ce qui est ecarte : les copies `_base` des masques
- Ce qui est ecarte : les includes
- Lire le resultat
- Ce que le controle ne verifie pas
- Pourquoi l'ancienne verification a ete retiree

---

## La commande

```
py migrating-erp-downgrade/scripts/check_sources_objets.py \
    --sources "<repertoire des sources du projet>" \
    [--sources "<autre repertoire de sources, par exemple celui des dictionnaires>"] \
    --objets "<repertoire d'objets du projet>"
```

Les repertoires se lisent dans le `.dhpt` du projet (`understanding-integrator-workspace`
resout les chemins) : le script ne les devine pas. `--sources` se repete quand les sources
du projet vivent dans plusieurs repertoires.

Sortie JSON sur stdout, resume lisible sur stderr.

| Exit | Signification |
|---|---|
| 0 | chaque source controlee a son objet |
| 1 | au moins une source **sans objet** -- ou **aucune** source trouvee : rien n'a ete controle, et ce n'est pas un succes |
| 2 | erreur d'usage (repertoire absent) |

---

## La correspondance source -> objet

L'objet porte le **meme nom** que sa source (casse ignoree) et se trouve dans le
repertoire d'objets du projet, avec l'extension suivante :

| Source | Objet |
|---|---|
| `.dhsp` | `.dhop` |
| `.dhsf` | `.dhof` |
| `.dhsi` | `.dhoi` |
| `.dhsq` | `.dhoq` |
| `.dhsd` | `.dhod` |

**Mesure du 2026-09-29**, sur un projet de surcharge X.13. Le journal d'un `buildall` nomme
**72** sources compilees ; **71** ont leur objet dans le repertoire d'objets du projet, selon
la table ci-dessus. La 72e est un **dictionnaire du pack standard**, compile depuis son
repertoire d'origine : son objet n'est pas dans le projet, et le controle ne le voit pas --
il ne lit que les repertoires qu'on lui passe. L'essai a blanc qui a suivi portait sur 73
sources (les 71, plus 2 `.dhsd` du repertoire `fichiers/`), toutes avec leur objet.

> La ligne `.dhsd` -> `.dhod` repose sur **peu de cas** : 1 dictionnaire dans le `buildall`
> mesure, 2 dans l'essai a blanc. Les quatre autres correspondances portent sur des dizaines
> de sources chacune.

Les autres fichiers du
repertoire (`.dhpt`, `.dhps`...) ne sont pas controles ; le rapport les compte
(`non_controle`).

---

## Ce qui est ecarte : les copies `_base` des masques

Un masque surcharge (`.dhsf`, `.dhsi`) garde a cote de lui une copie `<nom>_base.dhsf` ou
`<nom>_base.dhsi` : le **standard d'origine**, conserve pour le re-merge. Cette copie n'est
**jamais compilee** -- mesure dans le meme projet : 22 copies `_base`, 22 sans objet.

Le controle les **ecarte**, et le dit **en tete** du rapport (`ecartees_base`, et premiere
ligne du resume), avant tout decompte. Une copie `_base` qui aurait pourtant un objet
contredit cette regle : elle est listee a part (`dont_avec_objet`), jamais tue.

---

## Ce qui est ecarte : les includes

Un include (`.dhsp` compile **dans** le programme qui l'inclut) n'a jamais d'objet a lui. Le
controle l'ecarte et le dit en tete du rapport (`ecartes_includes`, et deuxieme ligne du
resume). Il le reconnait :

- a son **nom** : `<xx>pc...` ou `<xx>tc...` -- deux caracteres, puis `pc` ou `tc`. Mesure du
  2026-09-30 sur le pack X.13 livre : 291 `.dhsp` nommes ainsi, **aucun** avec un objet ;
- a son **en-tete** `;>include`, dans ses cinq premieres lignes non vides : 6 fichiers du meme
  pack, aucun avec un objet.

« Declarations communes » et `Public Record` ne distinguent **pas** un include : 964 et 2 705
fichiers du pack qui les portent ont un objet. Un include peut aussi porter des procedures
(32 des 291). Un include qui aurait pourtant un objet est liste a part (`dont_avec_objet`).
Un include du specifique qui ne suit aucune des deux formes reste dans `sans_objet` : le
nommage du specifique n'a pas ete mesure.

---

## Lire le resultat

`sans_objet` liste chaque source sans objet et l'objet attendu, une fois ecartes les copies
`_base` et les includes (sections ci-dessus). Pour chacune, chercher
pourquoi elle n'a pas ete compilee. Deux causes sont **mesurees** (2026-09-29, perimetre de
compilation decrit par `compiling-diva-projects`) :

- la source n'est declaree dans **aucun** `.dhps` ni `.dhpt` -- elle n'est jamais compilee ;
- elle est declaree dans un `.dhps` que le `.dhpt` **ne liste pas** dans `[sousprojets]`
  -- ni `build` ni `buildall` ne la compilent.

Une troisieme est possible et **non mesuree** ici : la compilation de la source a echoue
(ce que xwin7 laisse alors sur le disque n'a pas ete verifie). Le rapport de compilation le
dit (`compiling-diva-projects`).

`rien a controler` (exit 1) : aucune source des cinq extensions dans les repertoires passes
-- verifier le chemin donne a `--sources`.

---

## Ce que le controle ne verifie pas

Le rapport le repete dans `ne_verifie_pas` :

- **aucune date** n'est comparee : un objet present peut etre plus ancien que sa source ;
- le **contenu** des objets n'est pas lu : un objet present n'est pas un objet valide ;
- les **sous-repertoires** ne sont pas parcourus (ils sont listes dans `non_controle`) ;
- seules les extensions de la table ci-dessus sont controlees.

---

## Pourquoi l'ancienne verification a ete retiree

Ce skill fournissait un script qui controlait, apres migration, deux signaux par paire
surcharge / standard. Les deux ont ete retires (#966) :

- **Le symbole** : il cherchait les procedures de la surcharge **dans l'objet standard**, en
  supposant que la surcharge y etait fusionnee a la compilation. Il n'y a pas de fusion : le
  standard et le specifique restent deux objets distincts, assembles **en memoire** a
  l'execution (section « Sources `.dhsp` » du `SKILL.md`). Les procedures de la surcharge ne
  sont donc jamais dans l'objet standard : le verdict etait inexploitable.
- **La date** : il comparait la date de l'objet standard a celle de l'objet de surcharge. Le
  retour #966 proposait de ne garder que ce signal ; **il n'est pas
  repris** : la date d'un objet est un signal de peu de valeur. Le controle de ce document
  ne compare donc aucune date.

Les deux premieres suggestions du retour #966 -- accepter deux repertoires d'objets
(`--base-dir` / `--overlay-dir`), tirer les paires des declarations `OverWrite` --
amenageaient ce script : elles tombent avec lui.

Ce qui le remplace repond a une question plus simple, que le disque tranche sans hypothese
sur le runtime : **chaque source a-t-elle ete compilee ?**
