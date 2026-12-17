# Tests -- allocating-zoom-numbers

La constante centrale du skill -- la plage d'allocation par defaut -- touche la doc, le
script et les evals : sans garde, les trois divergent sans que rien ne le dise.
`test_lecture_sources.py` garde la lecture des sources du used-set.

Lancer :

```bash
py allocating-zoom-numbers/tests/run_all.py
```

## `test_plage_allocation.py`

| Cas | Ce qu'il garde |
|---|---|
| 1, 1b | L'allocation par defaut **demarre a 60000**, et ne s'arrete pas a une borne de convention : le haut de plage est le plafond **technique** `99999`. |
| 2, 2b | Le plafond **technique** `99999` ne bouge pas, et sa raison est ecrite : `ZoomNum` fait 5 caracteres dans la structure M4. Confondre la convention et la borne dure ferait sauter les deux ensemble. |
| 3, 3b, 3c | Les **trois surfaces** disent la meme chose : le SKILL.md, l'`evals.json` et l'origine rendue par le script. |
| 4 | La convention borne l'**allocation**, jamais la **detection** : un zoom hors plage doit rester vu, sinon on realloue un numero deja pris. |
| **5, 5b** | **Le cas le plus utile, et ce n'est pas celui de la plage.** Il refuse la reapparition d'une justification **fausse** qui circule (« >= 90000 est reserve a Divalto ») et exige que la page dise le contraire. Une bonne conclusion ne rend pas juste la raison qui la porte. |
| 6 | La page dit sur **quelle part** de la plage les gardes se declenchent : la garde du standard (104 dans 100 sources X.13) teste `in(9000..9999,11000..65000)`, donc un candidat entre 60000 et 65000 y tombe, un candidat au-dela n'y tombe pas. Dire « tout candidat y tombe » etait vrai de la plage fermee et ne l'est plus. |
| 6b | La garde `in(9000..9999,11000..65000)` est **celle du standard** (104 gardes dans 100 sources X.13, `ZoomArret` 99 fois), pas « le specifique d'un seul client » (#833) : le SKILL.md porte la mesure, la ligne « Garde de plage F8 » de la page des patterns le dit. Tombe sur la page d'avant. |
| **7** | **Temoin** : le haut de la plage par defaut **est** le plafond que `--range` refuse de depasser. Ce sont deux expressions du MEME plafond technique, que rien ne reliait : changer l'une sans l'autre se serait fait en silence. *(Il remplace un temoin devenu impossible -- il verifiait que l'ancienne plage `90000-99999` et la nouvelle etaient disjointes ; sans borne haute, la nouvelle contient l'ancienne.)* |

> **Nature** : majoritairement des ancrages d'enonce. Ce qui fonde la plage n'est pas
> le test mais une **convention** (60000 **sans borne haute**) -- une convention
> metier, pas un fait mesurable dans ce depot.

## `test_lecture_sources.py`

Une source du used-set qu'on ne peut pas lire **arrete** le script (exit 2, rien sur stdout) : le
remplacer par un ensemble vide faisait proposer comme libres des numeros deja enregistres. Aucune
DLL requise : un faux lecteur tient la place de `read_isam.py` et reproduit sa sortie mesuree
(exit 2, « code 20 » sur un chemin relatif).

| Cas | Ce qu'il garde |
|---|---|
| 1 | Lecteur en erreur (code 20), par `--a5fu`, `--a5f-local` et `--a5f-versionx9` : exit 2, aucun numero propose, le message nomme le fichier et la cause. |
| 2 | `--a5fu` en chemin **relatif** : le chemin est passe absolu au lecteur, le zoom enregistre est vu. |
| 3 | Lecteur qui plante (exit 1, stdout vide) ou qui sort en 0 sans JSON : exit 2. |
| 4 | **Temoin** : un `.dhfi` lu sans aucun enregistrement n'est pas une erreur (zero zoom, exit 0). |
| 5 | Un `.dhfi` absent, `a5tczoom` absent, un `--specifs-root` qui n'est pas un dossier : exit 2. |
| 6 | **Temoin** : chemin absolu, lecture nominale. |
| 7 | Le skill copie **seul** lit `--a5fu` par sa copie locale `scripts/_read_isam.py` et sa structure `scripts/structure_a5f_m4.json`, sans option. Il exigeait `--read-isam-script` et `--structure` d'un autre skill (exit 2 sinon). |
