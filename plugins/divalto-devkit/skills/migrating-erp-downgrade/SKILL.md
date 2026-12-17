---
name: migrating-erp-downgrade
description: >-
  A utiliser lors de la migration du specifique d'un client d'une version ERP Divalto a une
  autre (rebase sur un nouveau Service Pack / version X.N), ou pour arbitrer ce qu'un
  downgrade conserve, rebase ou abandonne | Guide la migration de pack : paire surcharge /
  standard des sources .dhsp (deux sources et deux objets distincts, lies par OverWrite /
  OverWrittenBy,
  assembles en memoire a l'execution -- le partenaire ne recompile que son specifique),
  contournement deux passes quand des dependances inter-projets ne sont pas declarees dans
  les .dhps, arbitrage des sources downgrade (un SP
  ne livre qu'un sous-ensemble des sources : croiser diff textuel, existence de l'objet
  compile et couplage au dictionnaire downgrade -- jamais 'supprimable' sur la seule absence
  de source standard), controle de fin de migration (liste des sources sans objet
  compile). Complete les
  references downgrade de managing-diva-dictionaries et la compilation de
  managing-diva-projects / compiling-diva-projects.
---

# migrating-erp-downgrade -- Migration / rebase de pack et arbitrage downgrade

## Contenu

- Quand l'utiliser
- Carte du processus de migration
- Sources `.dhsp` : deux objets, une paire
- Ordre de compilation : les dependances non declarees
- Fin de migration : chaque source a-t-elle son objet ?
- Arbitrer les sources d'un downgrade
- Monter une surcharge de version (Service Pack)
- References

---

## Quand l'utiliser

- **Migrer le specifique d'un client** d'une version ERP Divalto a une autre (rebase
  d'un projet downgrade sur un nouveau Service Pack ou une version X.N).
- **Arbitrer un downgrade** : decider, source par source, quoi conserver + rebaser, quoi
  abandonner, au passage d'un SP.

**Ne pas utiliser** pour :
- **Compiler** un projet (boucle de developpement) -> `compiling-diva-projects`.
- **Creer / structurer** un `.dhpt` / `.dhps` -> `managing-diva-projects`.
- **Modifier / surcharger un dictionnaire** ou diffuser ses 3 couches -> `managing-diva-dictionaries`.
- Preparer une **livraison / quitus** -> skill de livraison dedie.

---

## Carte du processus de migration

```
Nouveau pack standard (SP cible)
   │
   ▼
1. Arbitrer les sources downgrade   ── croiser 3 signaux (diff / objet / couplage)
   │                                   → reference/downgrade-source-arbitration.md
   ▼
2. Comparer les signatures           ── routines standard que le specifique surcharge :
   │                                   ancien standard contre nouveau (un parametre ajoute ?)
   ▼
3. Rebaser le specifique a conserver  ── (dico : managing-diva-dictionaries)
   │
   ▼
4. Recompiler le specifique          ── jamais le standard, livre compile par Divalto
   │                                   → reference/migration-build-order.md
   ▼
5. Chaque source a son objet ?       ── check_sources_objets.py (sources non compilees)
   │                                   → reference/controle-sources-objets.md
   ▼
Pack migre
```

**Etape 2 -- comparer les signatures.** Pour chaque routine standard que le specifique surcharge
(le lien `OverWrite` / `OverWrittenBy`, section suivante), comparer sa liste de parametres dans
l'ancien standard et dans le nouveau. Un parametre ajoute -- un mode de lecture, par exemple -- est
un chemin que le specifique peut ne plus suivre : **diagnostiquer** ce que le standard fait dans le
nouveau mode et ce que le specifique y lit, **ne pas surcharger le mode** pour revenir a l'ancien
chemin. Diagnostic detaille : pattern « Mode de lecture introduit par une version » du skill
`assisting-functional-question`. La comparaison demande les sources du standard des deux versions ;
la signature d'une routine livree en objet seul ne s'y lit pas.

---

## Sources `.dhsp` : deux objets, une paire a l'execution

Pour une source `.dhsp`, une surcharge **ne modifie pas** l'objet standard. Sur le disque,
il y a **deux sources et deux objets distincts** :

| | Source | Objet |
|---|---|---|
| **Standard** | `<base>.dhsp`, livre par Divalto | `<base>.dhop`, dans le repertoire d'objets du pack (`repobjet`) |
| **Specifique** | `<surcharge>.dhsp`, ecrit par le partenaire | `<surcharge>.dhop`, dans le repertoire d'objets de surcharge (`repobjetsurcharge`) |

**Le lien est declare des deux cotes** : `OverWrite <base>.dhop` dans la source specifique,
`OverWrittenBy '<surcharge>.dhop'` dans la source standard. Le nom de la surcharge **se lit**
dans `OverWrittenBy`, il ne se deduit pas (graphies et forme par type de fichier :
`coding-diva-advanced`).

**A l'execution, les deux fonctionnent en paire** : le runtime charge les deux objets et
appelle surcharge et standard dans le bon ordre. Cet assemblage vit **en memoire** ; il ne se
materialise **pas** sur le disque.

Deux consequences :

- **Hors downgrade, le partenaire ne recompile pas le standard.**
  Il est livre compile par Divalto ; seul le specifique se recompile. Un downgrade fait
  exception : des modules standard y sont recompiles contre le dictionnaire downgrade
  ([arbitrage des sources](reference/downgrade-source-arbitration.md)).
- **Aucun controle sur disque ne peut constater l'assemblage.** Mesure : apres un `buildall`
  complet d'un projet de surcharge, l'objet standard garde sa date de livraison ; seul l'objet
  de surcharge est reecrit, dans son propre repertoire. Chercher les procedures de la
  surcharge dans l'objet standard ne peut donc rien prouver -- elles n'y sont jamais.

**Les masques ecran et impression suivent une autre mecanique** : la surcharge est un seul
fichier qui porte le standard et le specifique, et une copie `_base` garde le standard
d'origine pour le re-merge (cf. `manipulating-dhsf-screens` pour la copie `_base.dhsf`, et
`converting-diva-lectures` pour les blocs `[diva]` / `[diva_base]` des `.dhsf` et `.dhsi`).

---

## Ordre de compilation -- les dependances non declarees

Detail complet : [reference/migration-build-order.md](reference/migration-build-order.md).

**Dependances `.dhps` non declarees** -- en `buildall`, un mauvais ordre provoque « Erreur
dictionnaire ... recompiler les dictionnaires » sur des `.dhoq` standard. **Contournement :
2e passe** en mode `build`. **Correctif durable** : declarer les dependances dans les `.dhps`
(cf. `managing-diva-projects`).

---

## Fin de migration -- chaque source a-t-elle son objet ?

Detail complet : [reference/controle-sources-objets.md](reference/controle-sources-objets.md).

Derniere etape du processus. Une source sans objet n'a pas ete compilee, et rien ne le
signale a la compilation : c'est le cas d'une source declaree dans aucun `.dhps`, ou dans un
`.dhps` que le `.dhpt` ne liste pas. Le controle sort **la liste des sources sans objet**.

```
py migrating-erp-downgrade/scripts/check_sources_objets.py \
    --sources "<repertoire des sources du projet>" \
    --objets "<repertoire d'objets du projet>"
```

- Correspondance mesuree (71 sources compilees sur 72, la 72e etant un dictionnaire du pack
  standard, dont l'objet ne va pas dans le projet) : `.dhsp`->`.dhop`, `.dhsf`->`.dhof`,
  `.dhsi`->`.dhoi`, `.dhsq`->`.dhoq`, `.dhsd`->`.dhod`, objet de meme nom dans le
  repertoire d'objets du projet.
- Les copies `<nom>_base.dhsf` / `_base.dhsi` (standard d'origine d'un masque surcharge,
  jamais compile) sont **ecartees et annoncees en tete** du rapport, comme les includes
  (`<xx>pc...` / `<xx>tc...`, ou en-tete `;>include`), qui n'ont jamais d'objet.
- **Aucune date n'est comparee**, et le contenu des objets n'est pas lu. Exit 0 = chaque
  source a son objet ; 1 = sources sans objet, ou aucune source trouvee ; 2 = usage.

> **L'ancienne verification a ete retiree** : elle cherchait les procedures de la surcharge
> dans l'objet standard (elles n'y sont jamais, voir ci-dessus) et comparait les dates des
> objets (jugees de peu de valeur). Le pourquoi, en detail, dans la page de reference.

---

## Arbitrer les sources d'un downgrade

Detail complet : [reference/downgrade-source-arbitration.md](reference/downgrade-source-arbitration.md).

Un Service Pack ne livre qu'un **sous-ensemble** des sources standard ; le reste n'existe
qu'en **objet compile**. **Ne jamais conclure « supprimable » sur la seule absence de
source standard.** Croiser **3 signaux** :

1. **diff textuel** (si la source standard est livree) ;
2. **existence de l'objet standard** (indexer aussi `objets/`) -> source absente + objet
   present = standard recompile en contexte downgrade, pas un custom ;
3. **couplage** au dictionnaire / RecordSQL downgrade (raisonner par dependance).

L'arbitrage des RecordSQL se joue sur le record relationnel `[CHAMPL]` du dictionnaire --
voir le diff 3 couches / 3 voies de
[managing-diva-dictionaries](../managing-diva-dictionaries/reference/dhsd-diff-downgrade.md).

---

## Monter une surcharge de version (Service Pack)

Deux actions `xwin7` reportent une surcharge sur un nouveau standard :
`creerprojetsurcharge` (cree la surcharge N depuis N-1) et `mettreAJourMasquesSurcharge`
(reporte les pages du masque d'origine).

**Trois pieges, tous verifiables :**

| Piege | Ce qu'il faut savoir |
|---|---|
| `-Base_N` | designe le standard **CIBLE**, pas celui d'ou l'on part |
| `-Base_Nm1` | **n'existe pas** -- l'inventer par symetrie avec `-OverLoad_Nm1` est le reflexe a bloquer |
| Le resultat | tombe dans `FUpgrade.log`, **pas** sur `-output` ; se fier au journal, pas au code de sortie |

Toujours commencer par **`-AnalyzeOnly`** (n'ecrit rien) avec **`-ClearFUpgrade`** (sinon on
lit le journal du run precedent), et **un run par `.dhpt`** : un projet ne couvre que ses
propres sources.

Detail des parametres, forme reelle du journal et **niveau de preuve de chaque affirmation**
dans [reference/montee-version-surcharge.md](reference/montee-version-surcharge.md).

**Ou en est la mise a niveau des masques ?** Ni le journal ni les dates ne le disent ; le
contenu des compagnons `_base` le dit. Les comparer au standard d'origine et au standard cible
avec `manipulating-dhsf-screens/scripts/check_compagnons_surcharge.py` (`--standard-source`,
`--standard-cible` ou `--projet`) : compagnon encore egal au standard d'origine, deja egal a la
cible, egal a aucun des deux (modifie hors process), ou sans antecedent ; et le partage des
couples entre standard modifie (vrai merge) et inchange.

---

## References

- [reference/migration-build-order.md](reference/migration-build-order.md) -- paire surcharge / standard, deux passes
- [reference/controle-sources-objets.md](reference/controle-sources-objets.md) -- fin de migration : chaque source a son objet, et pourquoi l'ancienne verification a ete retiree
- [reference/downgrade-source-arbitration.md](reference/downgrade-source-arbitration.md) -- 3 signaux d'arbitrage source
- Skills lies : `compiling-diva-projects` (compilation), `managing-diva-projects` (structure `.dhpt`/`.dhps`), `managing-diva-dictionaries` (dico, diff 3 couches/3 voies)
