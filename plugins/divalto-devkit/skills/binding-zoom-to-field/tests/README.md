# Tests du skill binding-zoom-to-field

Suites executables, **sans poste Divalto** : chaque cas fabrique un Module Check et des modules de
controle (`.dhsp` en ISO-8859-1 + CRLF) dans un repertoire temporaire, puis lance le script du skill
dessus.

```
py binding-zoom-to-field/tests/run_all.py
```

A lancer apres **toute** modification de `scripts/dhsp_add_fk.py`. Une suite posee dans `tests/` et
absente de la liste `SUITES` de `run_all.py` fait tomber le passage.

---

## test_dhsp_add_fk.py

Couvre `scripts/dhsp_add_fk.py` : il s'execute, son verdict vient d'une relecture, et le module de
controle de chaque cible se lit dans les sources (`--search-dir`, dossier de modules fabrique).

| Cas | Ce qu'il garde |
|---|---|
| 1 | Le script s'execute (il plantait sur une `NameError`) et rend `success: true`. |
| 2 | La sauvegarde `<fichier>.devkit.bak` precede la reecriture ; `--no-backup` la supprime. |
| 3 | Une ecriture tronquee (detournee de l'exterieur) rend `success: false`, exit 1. |
| 4 | Une ecriture de meme taille dont un octet change est vue : relecture octet pour octet. |
| 5 | Relance avec la meme FK : rien n'est duplique (idempotence). |
| 6 | La sauvegarde et la relecture vendorees restent celles de `manipulating-dhsf-screens/scripts/dhsf_modify.py`. |
| 7 | `c3` en minuscules -> `cctmchkc3.dhop` (jamais `Gttmchkc3`), la caisse -> `pvtmchkpar.dhop` ; C6, C7, C9, qu'aucun module ne porte (un module range dans un sous-dossier n'est pas lu) : ni Module ni appel, `Check_` rend 0, un avertissement qui nomme la cible et le dossier lu ; les pages le disent. |
| 8 | Une cible sans fonction de libelle (commentee ou d'un autre nom) : aucun appel, un avertissement ; une recherche a plusieurs parametres sans defaut (en-tete sur deux lignes) : un avertissement d'arite ; le temoin T013 : rien a dire. |
| 9 | Une cible dont la recherche n'est pas publique (T108) : aucun appel, `Check_` rend 0 et le dit, un avertissement. |
| 10 | `C3REV` -> `cctmchkc3rev.dhop` ; T999 : ni Module ni appel, un avertissement ; une entite du specifique trouvee dans le second `--search-dir` ; le temoin T013 (`Get_T013_lib` sans parentheses) sans avertissement. |
| 11 | `--fk` sans `--search-dir`, ou un `--search-dir` qui n'est pas un dossier : refus, code 2, fichier intact. |
| 12 | Deux modules definissent la meme `Find_<cible>` : le premier par ordre alphabetique, et un avertissement qui nomme les deux. |
| 13 | `context=true` n'est ecrit que si la `Find_<cible>` lue porte un parametre `context` (en-tete sur une ou deux lignes). |
| 14 | Regle de choix du module : celui qui definit `Find_<cible>` l'emporte sur le premier par ordre alphabetique ; un meme nom dans deux dossiers, seule la copie du premier dossier donne est lue (les deux ordres). |
| 15 | Les formes de declaration `Module` du standard (apostrophes, sans guillemets, commentaire en fin de ligne, sans blanc avant le guillemet, casse libre, formes melees) : le module de la cible est insere une fois, juste apres la derniere declaration. Le script ne lisait que `Module "x.dhop"` seul sur sa ligne : rien n'etait insere, les procedures si. |
| 16 | La cible deja declaree sous une autre forme : rien n'est ajoute, une seule declaration (le script la redeclarait). |
| 17 | Un fichier sans aucune declaration `Module` : refus, code 1, octets intacts, pas de sauvegarde ; temoin : une cible sans module (C6), rien a declarer, procedures ajoutees. |
| 18 | Deux FK vers la meme cible : son module n'est declare qu'une fois. |
