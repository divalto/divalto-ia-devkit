# Tests du skill writing-isam-files

Suites executables, **sans DLL et sans fichier ISAM reel**. Les defauts corriges vivent
dans des fonctions pures (`encoder_champ`, `build_tdf_key`, `record_matches_key_fields`)
ou dans une copie de fichier -- tous testables sans `DhxIsam64.dll` et **sans jamais
toucher a un `.dhfi` de production**.

```
py writing-isam-files/tests/run_all.py
```

A lancer apres **toute** modification de `scripts/write_isam.py`.

---

## test_cadrage_binaire_backup.py

Couvre les trois correctifs de : cadrage de la cle (#334), champs binaires et
sauvegarde (#290).

### Pourquoi ces tests

Les trois defauts ont le meme profil : **ils ne font pas de bruit**. Un enregistrement
ecrit au mauvais endroit, un champ binaire rempli d'espaces ou un fichier modifie sans
copie de secours ne produisent aucune erreur -- on s'en apercoit plus tard, ou jamais.

| Defaut | Ce que faisait le code |
|--------|------------------------|
| **#334** | `build_record` lisait `Justify`, `build_tdf_key` faisait un `ljust` inconditionnel. Un champ numerique cadre a DROITE partait dans la cle cadre a GAUCHE : une cle totalement differente en tri octet par octet |
| **le jumeau** | `record_matches_key_fields` comparait avec un simple `rstrip` : les espaces de **tete** d'un champ cadre a droite subsistaient, la verification echouait meme apres un positionnement correct |
| **#290** binaire | La lecture rend un champ `Type: "B"` en hexadecimal ; l'ecriture n'avait aucun equivalent (`str().encode(cp1252)` ne permet pas d'exprimer un octet arbitraire) |
| **#290** sauvegarde | **Aucune** copie de securite, alors que le voisin d'ecriture texte en fait une par defaut |

### Le defaut jumeau, que l'issue ne nommait pas

L'issue #334 designe `build_tdf_key`. Mais le message d'erreur qu'elle cite --
`Enreg cible introuvable (match approximatif refuse)` -- est emis par **une autre
fonction**, `record_matches_key_fields`, qui portait la meme classe de defaut sous une
autre forme. **Corriger seulement la fonction nommee aurait laisse `update`/`delete`
casses** : la cle aurait bien positionne, et la verification aurait refuse.

Les cas 5 et 6 verrouillent ce second site ; le cas 3 verrouille l'invariant qui manquait
-- la cle et l'enregistrement doivent porter **les memes octets** pour un meme champ.

### Deux temoins

- **cas 2** re-implemente le `ljust` inconditionnel et exige que la cle produite soit
  **differente**, et se trie ailleurs. Sans lui, le cas 1 n'affirmerait rien.
- **cas 6** re-implemente la comparaison par `rstrip` et exige qu'elle **echoue** la ou la
  nouvelle reussit.

Le cas 7 est leur contrepoids : un enregistrement **voisin** doit rester **refuse**.
L'assouplissement porte sur le cadrage, jamais sur l'identite de la cle -- sans quoi on
ouvrirait la porte a l'ecrasement d'un enregistrement tiers.

### La sauvegarde couvre la paire

Une copie `.bak` du seul **`.dhfi`** ne suffit pas (#290). Un ISAM Divalto est une **paire** :
`.dhfi` (index) + `.dhfd` (donnees), et un `.dhfi` sans son `.dhfd` ne s'ouvre meme pas.
Une sauvegarde du seul `.dhfi` **ne permet pas de restaurer** -- le skill de lecture le
documentait deja, celui d'ecriture l'ignorait. Le cas 13 verrouille les deux fichiers.

### Table des cas

| # | Ce qui est verifie |
|---|--------------------|
| 1 | un champ `Justify: right` est cadre a droite **dans la cle** |
| 2 | **temoin** : le cadrage fautif produit une cle differente, qui se trie ailleurs |
| 3 | la cle et l'enregistrement portent les **memes octets** pour chaque champ de cle |
| 4 | idempotence : `"131"` et `"     131"` donnent le meme resultat |
| 5 | la verification post-lecture accepte un enreg dont la cle est cadree a droite |
| 6 | **temoin** : l'ancienne comparaison par `rstrip` aurait refuse |
| 7 | **non-regression** : un enreg voisin reste refuse (garde anti-corruption) |
| 8 | un champ `Type: "B"` accepte l'hexadecimal et ecrit les octets exacts |
| 9 | hexadecimal invalide -> refus |
| 10 | mauvaise longueur -> refus, **jamais** de troncature |
| 11 | champ binaire non fourni -> reste a `0x20` mais est **signale** |
| 12 | aller-retour lecture -> ecriture sans perte |
| 12b | #879 : un hexadecimal malforme est refuse par le **script** (insert et update, `--dry-run` compris), pas seulement par `encoder_champ` |
| 12c | defaut ancien : un texte non encodable en windows-1252 est refuse (il etait laisse a espaces) |
| 13 | la sauvegarde couvre **`.dhfi` ET `.dhfd`** |
| 14 | la sauvegarde `<fichier>.devkit.bak` est fidele a l'original (empreinte) |
| 15 | **une seule** sauvegarde par fichier et par execution, meme sur un lot |
| 16 | `.dhfd` absent -> pas de plantage |
| 16b | regle commune : `.devkit.bak`, glissante ; la copie `.bak` du collaborateur n'est jamais touchee |
| 17 | retrait (#290) : `reference/champs-binaires.md` garde la mesure du standard sur `datemc` (463 enregistrements, 172 multichoix sur 880) et sa conclusion, sans le symptome rapporte, non reproduit ; tombe sur la page d'avant |

### Verification de discrimination

Jouee contre la version anterieure de `write_isam.py` (`git show HEAD:...`, mise en place,
restauration **prouvee par empreinte**), la suite tombe sur **14 cas sur 16**. Les deux qui
passent sont le **temoin** du cas 6 -- qui rejoue l'ancien comportement, donc passe par
construction -- et la garde de non-regression du cas 7, dont c'est precisement le role.

---

## test_update_partiel.py

`--op update` fidele (#976) : relire puis reinjecter en changeant un champ ne doit faire
bouger que ce champ. DLL simulee (`_fausse_dll.py`), fidele a la vraie : `tpreadlong` rend
le dernier enregistrement de cle inferieure ou egale, puis les precedents ; une lettre
d'index que le fichier n'a pas rend 2.

| # | Ce qui est verifie |
|---|--------------------|
| 1 | #976 : relire (comme `read_isam.py`) puis reinjecter en changeant `Enchain` : seul `Enchain` bouge |
| 2 | un champ absent de `Donnees` garde ses octets (il etait efface) |
| 3 | `""` vide encore un champ |
| 4 | defaut ancien : une cle que portent plusieurs enregistrements est refusee, en update et en delete |
| 5 | **temoin** : une cle unique se met a jour et se supprime |
| 6 | `ProductCode` cadre a droite, identique dans les quatre copies de la structure M2 (dont celle d'`allocating-menu-enrno`) |
| 7 | defaut ancien : `ZoomNum`, `Ordre`, `SceNoCle`, `ZoomAide`, `ProductCode` de M4 cadres a droite, deux copies identiques |
| 7b | defaut ancien : `ZoomNum`, `Ordre` de M1 cadres a droite, deux copies identiques (elles divergeaient) |
| 8 | defaut ancien : les index B et C de M2 sont ceux du dictionnaire (`Mnemo`, `EnrNo` seuls) ; un choix a cle A partagee se vise par son `EnrNo` |
| 9 | defaut ancien : `ChoixActif` / `ChoixVisible` valent 1 = non, 2 = oui (`a5tc900.dhsp`, libelle du dictionnaire, menu livre) dans les quatre copies de la structure M2, retrouvees par balayage du plugin ; les fichiers de donnees d'exemple qui les posent ecrivent 2 |

## test_multichoix.py

Ecrire un multi-choix comme l'outil natif (#879 et decisions), par `main()` et la DLL simulee.

| # | Ce qui est verifie |
|---|--------------------|
| 1 | #879 : un choix insere sans `datemc` recoit l'heure de l'ecriture (FILETIME, poids fort d'abord) |
| 2 | decision : ajouter un choix redate tout le multi-choix, et rien d'autre |
| 3 | decision : une date fournie est ecrite telle quelle, sans redatage |
| 3b | temoin : une autre entree du lot, sans date, sur le meme multi-choix le redate en entier, date fournie comprise |
| 4 | decision : le texte d'un choix Normal s'ecrit dans `choix` (octet 18, 104 octets), la valeur est facultative |
| 5 | les deux vues d'une meme zone, fournies ensemble et differentes : refus |
| 5b | #879 : un choix relu par `read_isam.py` (les deux vues de sa zone) se reinjecte, en insertion et en mise a jour, sans deplacer un octet |
| 5c | un texte qui commence par des espaces (Type 3 sans enreg, choix « Oui » decale) se relit et se reinjecte intact |
| 5d | deux vues dont l'etroite porte des espaces de tete : insertion et mise a jour ecrivent la meme chose |
| 6 | modifier un choix par son `Nc` : refus (cle partagee), rien ne bouge |
| 6b | un multi-choix a un seul choix se modifie : seuls le texte et la date bougent |
| 6c | une structure qui horodate sans redater : la date est posee a l'insertion et rafraichie a la mise a jour |
| 7 | la structure du multi-choix est la meme dans le skill de lecture et dans celui d'ecriture |
| 8 | decision : retirer le choix de rang 2 le retire, redate le multi-choix et signale la renumerotation des suivants |
| 9 | rang 0, rang au-dela du multi-choix, rang non entier : refus, rien ne bouge |
| 10 | des valeurs explicites ne bougent pas : pas d'avertissement de renumerotation |
| 11 | le texte fourni avec le rang doit etre celui du choix : un lot « rang 2 puis rang 3 » ne vise pas l'ancien 4 |
| 12 | le choix change entre la relecture et la suppression : refus |
| 12b | temoin : `--dry-run` annonce le retrait par rang, rien ne bouge |
| 12c | une cle non encodable dans un lot de retraits : l'entree est refusee, le lot continue et rend son rapport (`--dry-run` compris) |
| 13 | une structure sans liste ordonnee (`Rang`) : retrait par rang refuse |
| 13b | `Rang` hors `--op delete` : refus, rien n'est ecrit |
| 14 | decision : retirer le premier choix fait du deuxieme le premier (`Ce=1`), qui garde la definition (`modbitmap`) |
| 15 | rang 1 d'un multi-choix a un seul choix, ou structure sans `Definition` : refus |
| 16 | la lettre de l'index declare part dans la cle : une lettre que le fichier n'a pas ne trouve rien |

## test_unc.py

Un chemin UNC est refuse avant la DLL. Mesure sur une copie designee par `\\localhost\c$\...` :
`xisam_topenlong` leve `0xE0434352`, puis `xisam_end` leve la meme ; par le chemin local, l'ouverture passe.

| # | Ce qui est verifie |
|---|--------------------|
| 1 | les deux formes d'UNC sont reconnues, les chemins locaux ne le sont pas |
| 2 | l'operation est refusee avant tout appel a la DLL (code -1) |
| 3 | le message donne la marche a suivre (copie locale, comparaison d'octets, recopie) |
| 4 | le message ne propose aucune voie non essayee |

## test_sonde_cle.py

La cle declaree d'une structure confrontee a sa cle physique, et les ecarts mesures de la page `isam-api.md`.

| # | Ce qui est verifie |
|---|--------------------|
| 1-2 | #291 : la cle du multi-choix ne contient plus `Ce` ; celle du menu M2 le garde |
| 3 | tout champ de cle declare existe dans la structure |
| 4-5 | le message d'echec nomme la cause probable et l'outil de verification, en update comme en delete |
| 6-8 | #240, #241, #291(b) : code 9, fonction absente, `treadlong` / `tpreadlong` |
| 9-10 | la sonde rend un verdict sans DLL ; elle detecte un index inexistant et un champ de cle fantome |
| 11 | defaut ancien : une structure qui declare sa table se sonde sur un enregistrement de cette table |

## test_overlay.py

Une ecriture qui vise `a5f.dhfi` ou `g3f.dhfi` est signalee : la cible est l'overlay `a5fu` / `g3fu` (#228, #250).

| # | Ce qui est verifie |
|---|--------------------|
| 1-2 | viser le fichier standard avertit ; viser l'overlay n'avertit pas |
| 3-5 | l'overlay ne se deduit pas du nom ; detection insensible a la casse ; liste courte et explicite |
| 6-7 | la page du zoom dit d'ecrire dans `a5fu` ; les deux regles sont atteignables du SKILL.md |
| 8 | le skill du menu documente l'union `g3f` + `g3fu` |
| 9 | chaque `Fichier` des exemples (SKILL.md, `reference/*.md`, `scripts/data/*.json`) passe par `avertissement_overlay` sans le declencher : un zoom specifique va dans `a5fu.dhfi`, un choix de menu dans `g3fu.dhfi` ; aucun n'ecrit dans le `fhsqldivalto.dhfi` du runtime (ni la page jumelle de `reading-isam-files`), ni dans l'un des 16 `XXfdmc` du pack des sources X.13 (un multi-choix va dans le `XXfdmc` propre du partenaire) ; `json-formats.md` renvoie a `cible-overlay.md` ; `case-1` des evals redirige « dans a5f.dhfi » vers `a5fu.dhfi` |

---

## Convention

- Aucun chemin absolu, aucun fichier de production : tout se passe dans un
  `tempfile.mkdtemp()` nettoye en `finally`.
- Les cas de sauvegarde reinitialisent `_DEJA_SAUVEGARDES` pour rester independants les
  uns des autres.
- Les champs de test sont calques sur la structure que le skill livre reellement
  (`structure_xmenuf_m2.json`), pas sur un cas fabrique : c'est elle qui declenche #334.
