# Ordre de compilation en migration / rebase

> Lors d'une migration de pack (rebase sur un nouveau Service Pack ou une nouvelle
> version X.N), le partenaire recompile son **specifique** -- jamais le standard, livre
> compile par Divalto. Ce fragment dit comment surcharge et standard forment une paire, et
> couvre le piege des dependances non declarees.

## Contenu

- Sources `.dhsp` : deux objets, une paire a l'execution
- Dependances inter-projets non declarees : le contournement deux passes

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
  ([arbitrage des sources](downgrade-source-arbitration.md)).
- **Aucun controle sur disque ne peut constater l'assemblage.** Mesure : apres un `buildall`
  complet d'un projet de surcharge, l'objet standard garde sa date de livraison ; seul l'objet
  de surcharge est reecrit, dans son propre repertoire. Chercher les procedures de la
  surcharge dans l'objet standard ne peut donc rien prouver -- elles n'y sont jamais.

**Les masques ecran et impression suivent une autre mecanique** : la surcharge est un seul
fichier qui porte le standard et le specifique, et une copie `_base` garde le standard
d'origine pour le re-merge (cf. `manipulating-dhsf-screens` pour la copie `_base.dhsf`, et
`converting-diva-lectures` pour les blocs `[diva]` / `[diva_base]` des `.dhsf` et `.dhsi`).

---

## Dependances inter-projets non declarees -- contournement deux passes

En reconstruction (`buildall`), certains projets echouent avec
« **Erreur dictionnaire : Erreur lors de la lecture d'un dictionnaire de RecordSql.
Veuillez recompiler les dictionnaires** » sur des `.dhoq` standard. Cause : des
**dependances entre projets** ne sont pas declarees dans les `.dhps` -> mauvais
**ordre de compilation** (un projet compile avant celui dont il depend).

**Contournement eprouve** : enchainer une **2e passe** en mode construction (`build`)
apres le `buildall` -- les objets compiles au 1er passage servent de base, les
dependances sont alors disponibles, les erreurs residuelles se resolvent.

**Correctif durable** : declarer les dependances manquantes dans les `.dhps` concernes
pour que le `buildall` seul suffise. L'identification precise (quel projet doit compiler
avant quel autre) se fait projet par projet -- voir `managing-diva-projects` pour la
structure `[sousprojets]` / `[communs]` et `compiling-diva-projects` pour la passe de
compilation.
