---
name: coding-diva-advanced
description: >
  Reference des patterns avances du langage DIVA : HTTP/REST, JSON/XML, integration .NET,
  surcharge (OverWrite), portee de Module, module table (mtab),
  RecordSql avance (Reader, Collate, Paging, condition qui reste posee,
  colonne d'une table jointe, explorateur),
  tunnels et appel de programme
  (Ping/Pong, ProgramCall, contexte avant le Ping), evenements Harmony.
  Journal des anomalies (`*_Log_Ano`, livre de bord).
  Hooks de la saisie et de l'impression d'une piece (ENT_Write_Av...).
  Couvre aussi la syntaxe de base la ou elle piege : faux amis (ElseIf, EndFor, Str$, Round),
  les 4 boucles et leurs Exit/Redo, FReturn/PReturn, Beginf/Beginp, Nature=A, Record sans niveau.
  Et le code d'un Zoom SQL qui compile puis casse a l'execution : cle de masque
  (`Zoom.MsqEcran`, pas `MZ.MeCle`), selection multiple, rafraichissement de la liste, hooks Zoom*.
  A consulter pour generer du code DIVA, diagnostiquer un mot-cle qui ne compile pas,
  un programme lance sans son contexte metier, ou du code de zoom qui casse a l'execution.
---

# coding-diva-advanced

## Contenu

- Quand utiliser ce skill
- **Syntaxe de base : ce que le langage n'a pas**
- Domaines couverts
- Anti-patterns avances
- References

---

## Quand utiliser ce skill

Ce skill est une **reference**, pas un generateur. Le consulter quand :
- L'utilisateur demande un appel HTTP/REST depuis DIVA
- L'utilisateur veut parser du JSON ou XML
- L'utilisateur veut integrer une DLL .NET
- L'utilisateur veut surcharger un module standard (OverWrite)
- L'utilisateur veut creer un module table (mtab) avec controles
- L'utilisateur veut utiliser Reader, Collate, ou Paging sur un RecordSql
- L'utilisateur veut communiquer entre modules (tunnels Ping/Pong)
- L'utilisateur veut gerer des evenements clavier/souris dans un Zoom (Harmony)
- L'utilisateur ecrit du code dans un Zoom SQL (hook `Zoom*`, tableau, selection multiple, rafraichissement de la liste) : ce qui compile peut y casser a l'execution
- L'utilisateur pose du code dans un hook de la saisie ou de l'impression d'une piece (`ENT_Write_Av`, `ENT_Controle_Fin`, `Piece_Imp_*`...), ou cherche le point ou refuser, controler ou selectionner : quand chaque hook part, et ce qui n'existe pas

Ce skill ne couvre PAS la syntaxe de base (types, procedures, fonctions, boucles, chaines) : elle est implicite dans les autres skills de generation.

---

## Syntaxe de base : ce que le langage n'a pas

DIVA **ressemble** a BASIC. Quand une construction manque, le reflexe -- humain comme
machine -- est de combler avec l'analogie la plus proche. **DIVA diverge precisement a ces
endroits**, et le code produit ne compile pas (ou pire : compile et casse a l'execution).

| Ecrit par reflexe | Origine | Realite DIVA |
|---|---|---|
| `ElseIf` | VB | orthographe : **`Elsif` existe** (un seul « e ») -- ne pas contourner |
| `EndFor` | Pascal | **n'existe pas** -- le terminateur du `For` est `Next` |
| `Str$(x)` | BASIC | la fonction est `Str(x)`, sans suffixe |
| `Round(x)` | style fonction | **piege** : `Round` existe, mais c'est une **instruction de mode** sans parametre |
| `break` / `continue` | C, Python | **existent**, mais dans `Switch` et avec un **autre sens** : `Break` sort du `Switch`, `Continue` enchaine sur le `Case` suivant. Sortir d'une boucle = `Exit*`, la relancer = `Redo*` |
| `Exit` seul | C, VB | **n'existe pas** -- `ExitFor`, `ExitLoop`, `ExitDo`, `ExitRepeat` |

Il n'y a **pas** de sortie de boucle universelle : `ExitFor`, `ExitLoop`, `ExitDo`,
`ExitRepeat` -- et autant d'instructions `Redo*` pour le « continue ».

Les conditions se chainent avec **`Elsif`** (un seul « e »), et `Endif` est
**obligatoire** -- autant de `Endif` que de `If` imbriques.

Un **prototype** (`Proto Function` / `Proto Procedure`) reprend la declaration
**complete** des parametres, et se termine par **`EndProto`** -- obligatoire.

Un **enregistrement** (parametre ou local) ne se declare pas comme une variable
numerotee : `Record <dico> <mnemo> [<instance>]`, **sans niveau**, l'instance **en
dernier** ; le `&` du passage par adresse s'ecrit dans la signature.

**On ne sort JAMAIS d'un `Switch` par un `ExitFor`/`ExitLoop`/`ExitDo`/`ExitRepeat` ni
par un `Goto`** : le selecteur est empile. Sortir du `Switch` par `Break`, puis quitter
la boucle **apres `Endswitch`**. Le motif fautif -- boucler, tester, sortir des qu'on a
trouve -- est le plus naturel qui soit.

Et pour arrondir, preferer l'indicateur `[ A ]` / `[ T ]` / `[ S ]` porte par
l'affectation : la portee du mode global `Round`/`Truncate` n'est pas documentee.

Deux asymetries qui cassent a l'**execution**, pas a la compilation :

- `FReturn` est **obligatoire** dans une `Function` et prend la valeur de retour ; son absence
  **interrompt le programme**. `PReturn` est **facultatif** et sans parametre.
- `Nature=A` n'a de sens que sur un **parametre formel** (la taille vient de l'appelant).

Et une trace qui ment : une valeur de type L (le retour de ListCount, un ticket de liste)
entre dans une chaine par `ToString(...)` -- `NoSpaces` ne convertit rien, et la trace sort
vide ou illisible.

Detail complet, matrice des boucles et pieges du `For` :
[reference/syntaxe-de-base.md](reference/syntaxe-de-base.md).

> Chaque affirmation d'existence **ou d'inexistence** de cette page est verifiee contre le
> graphe de connaissance et consignee, datee, dans
> [reference/keywords-verifies.json](reference/keywords-verifies.json). C'est la seule
> protection contre une inexistence affirmee a tort : « Round n'existe
> pas » est faux -- il existe.

---

## Domaines couverts

| # | Domaine | Cas d'usage | Reference |
|---|---------|-------------|-----------|
| 1 | HTTP/REST | Appel API externe, WebRequest, WebServiceDiva | [http-rest.md](reference/http-rest.md) |
| 2 | JSON/XML | Parsing JSON (JsonOpen), lecture XML (XmlRead), HMP | [json-xml.md](reference/json-xml.md) |
| 3 | Integration .NET | Appel DLL .NET (AssemblyLoad/Invoke) | [dotnet-integration.md](reference/dotnet-integration.md) |
| 4 | Surcharge | OverWrittenBy/OverWrite, le nom se LIT (substitution `t`->`u` pour 99,4 % des modules, suffixe `u` pour 100 % des RecordSql), codes retour hooks Zoom* | [overwrite-pattern.md](reference/overwrite-pattern.md), [zoom-hooks-reference.md](reference/zoom-hooks-reference.md) |
| 5 | Module table (mtab) | Controles en cascade Switch TRUE, initialisation defauts | [module-table.md](reference/module-table.md) |
| 6 | RecordSql avance | Reader, Collate, Paging, mise a jour (`Update`, `InitForUpdateWhere` → `UpdateWhere`), Where fluent (`OR` accumule, condition nommee qui reste posee : instance dediee), RecordSqlPtr, colonne d'une table jointe (`<Instance>.<Alias>_<Champ>`), explorateur (le masque lit le record de travail ; un critere vit dans l'enregistrement de selection, jamais sur l'instance des colonnes) | [recordsql-advanced.md](reference/recordsql-advanced.md) |
| 7 | Tunnels et appel de programme | Ping/Pong, PingLocal, ProgramCall, **contrat de contexte avant le Ping** | [tunnels.md](reference/tunnels.md) |
| 8 | Harmony | Record Harmony, codes touches, timer, ZoomArret, retour `'O'` / `'N'` d'un hook `Function Char` (sens fixe par l'appelant) | [harmony-events.md](reference/harmony-events.md) |
| 9 | Journal des anomalies | `*_Log_Ano`, code 9999, livre de bord | [log-anomalies.md](reference/log-anomalies.md) |
| 10 | Zoom SQL | Ce qui le distingue d'un programme classique (cle de masque `Zoom.MsqEcran`, `ZoomTraiterSelection`, rafraichissement de la liste) ; dans les hooks : phases d'execution, unicite au point d'ecriture, recherche sur une instance distincte, hooks `Apres*` | [zoom-vs-programme.md](reference/zoom-vs-programme.md), [zoom-hooks-reference.md](reference/zoom-hooks-reference.md) |
| 11 | Points d'accroche de la piece | Quand part chaque hook de la saisie (creation, modification, validation : `ENT_Write_Av` / `ENT_Principale_Rewrite_Av`, `ENTOri`, controle avant l'ecriture), selection d'un traitement par lot ; impression : aucun point de refus, ce qui existe en amont, qui lance l'impression | [points-accroche-piece.md](reference/points-accroche-piece.md), [points-accroche-impression-piece.md](reference/points-accroche-impression-piece.md) |

---

## Anti-patterns avances

**NE JAMAIS generer :**
- `+` pour concatener → utiliser `&`
- `ForEach` → DIVA n'en a pas, utiliser `ListBegin` puis `ListNext` (`ListEnd` positionne en fin de liste sans delivrer d'element : il prepare un parcours a rebours par `ListPrevious`) ou Reader
- `Try/Catch` → DIVA n'a pas d'exceptions, utiliser codes retour + `ErrorFatal`/`ErrorWarning`
- `Class` → DIVA n'a pas d'OOP, utiliser les modules mchk
- Threads → utiliser `ProgramCall` pour l'execution parallele
- Oublier `WebRequestClose(ticket)` apres un appel HTTP (fuite)
- Oublier `JsonClose(ticket)` apres parsing JSON
- `GG_*` pour un module DAV → utiliser `GT_*`
- `GT_*` pour un module Production → utiliser `GG_*`

**Pieges de syntaxe DIVA (a priori mainstream souvent faux) :**
- `;` introduit un **commentaire** (pas une fin d'instruction) ; le separateur de ligne logique est `|` (ni un OU, ni un commentaire)
- drapeaux de `MessageBox` : `MB_YESNO+MB_ICONQUESTION`, jamais `|` -- le separateur d'instructions, qui coupe l'appel en deux. Voir `reference/syntaxe-de-base.md`
- constante booleenne standard (convention `Oui` / `Non`, le cas general -- la convention depend du champ) : **`NON = 1`, `OUI = 2`** -- ne jamais supposer `OUI = 1` ni `NON = 0` ; **`0` (ou l'espace) veut dire « non renseigne »**, pas « non ». Voir la section dediee de `reference/syntaxe-de-base.md`
- une comparaison **s'affecte** : `(a = b)` vaut `1` si vrai, `0` si faux. Affectee a un drapeau Oui / Non, vrai ecrit donc **Non** -- ecrire `Condition(a = b, Oui, Non)`. Voir `reference/syntaxe-de-base.md`
- date du jour : `today()` -- le champ `MZ.DateJour` n'existe pas
- borne / valeur par defaut : variable locale typee + `init` (ex `init InvNo_Defaut = '9'`) plutot qu'une constante en dur
- `_` n'est **pas** le caractere de continuation DIVA. Le bon caractere est `\`, et il fonctionne dans un `If` (mesure). La regle complete -- comptage brut, limite de l'editeur -- est dans `writing-diva-files`, page `reference/encoding-rules.md`
- parametre `&` dans la signature = passage **par adresse** : lui passer une constante ou un calcul est refuse a la compilation (natives comprises) ; passer une variable, reaffectee avant chaque appel. Le mode de passage d'une routine du standard **se lit** (source livre, ou prototype extrait du `.dhop`), il ne se devine pas -- voir la section dediee de `reference/syntaxe-de-base.md`

---

## References

- [Syntaxe de base](reference/syntaxe-de-base.md) -- faux amis, matrice des 4 boucles (sortie + continue), FReturn/PReturn, Beginf/Beginp, Nature=A
- [Mots-cles verifies](reference/keywords-verifies.json) -- le releve date des verifications, avec le niveau de preuve de chaque entree
- [Tolerances du langage](reference/tolerances-du-langage.md) -- ce que le compilateur accepte et qu'il ne faut pas signaler : la casse des instructions et des noms, la virgule facultative entre deux colonnes d'un `<Select>` / `<OrderBy>`, l'indicateur d'arrondi apres l'expression, un `Record` nomme comme son mnemonique, la graphie du dictionnaire d'un `Record`, une declaration `Record` repetee a l'identique ; et la date d'une balise `$Id:`, qui ne dit pas l'age du code
- [HTTP/REST](reference/http-rest.md) -- WebRequest API, WebServiceDiva
- [JSON/XML](reference/json-xml.md) -- JsonOpen/Parse, XmlOpen/Read, HMP
- [Integration .NET](reference/dotnet-integration.md) -- AssemblyLoad, codes erreur
- [Surcharge](reference/overwrite-pattern.md) -- OverWrittenBy/OverWrite, le nom se LIT et ne se deduit pas, pattern canonique de procedure surchargee, portee de `Module` (non transitive), un enregistrement se declare dans le programme qui l'utilise, le traitement a surcharger est celui que nomme le choix de menu lance
- [Points d'accroche de la piece](reference/points-accroche-piece.md) -- l'ordre des hooks en creation, modification et validation (essai dans l'ERP), la carte de l'en-tete, les conduites a tenir, la selection d'un traitement par lot
- [Points d'accroche de l'impression](reference/points-accroche-impression-piece.md) -- aucun point de refus, la selection de l'impression par lot, les 28 fichiers qui lancent l'impression, les 60 points `Piece_Imp_*`
- [Hooks Zoom*](reference/zoom-hooks-reference.md) -- grille de codes retour O/N/I/C, couverture validee, pattern d'utilisation, hooks executes dans plusieurs phases, unicite au point d'ecriture, recherche sur une instance distincte, hooks `Apres*` executes aussi apres un abandon
- [Zoom ou programme classique](reference/zoom-vs-programme.md) -- cle de masque `Zoom.MsqEcran` (jamais `MZ.MeCle`), selection multiple par `ZoomTraiterSelection`, rafraichir la liste (ou le standard l'appelle)
- [Module table](reference/module-table.md) -- mtab, Switch TRUE, controles
- [RecordSql avance](reference/recordsql-advanced.md) -- Reader (et sa ligne courante), Collate, Paging, Direct, Transactions, Performance, Callbacks ; le contrat de la condition (`OR` accumule, accumulateur a vider, condition nommee qui reste posee d'un appel a l'autre : instance dediee)
- [Tunnels](reference/tunnels.md) -- Ping/Pong, PingLocal, ProgramCall (extension `.dhop` obligatoire, contrat de contexte a remplir avant le `Ping`, piege du `ProgramExit` silencieux)
- [Harmony](reference/harmony-events.md) -- Evenements, codes touches, timer, retour d'un hook `Function Char`
- [Journal des anomalies](reference/log-anomalies.md) -- `*_Log_Ano` : le 1er parametre est un **numero de message**, jamais `MZ.Dos` ; le code `9999` et ses deux pieges mesures

> **Ecrans a tableaux A5PMTAB** -- callbacks `DefProcInterro_*` / `DefProcSaisie_*`,
> `Creer_Parametre`, `AP_Interroger_Tableaux` / `AP_Saisir_Tableaux` : ce n'est PAS ici.
> Voir le skill [`coding-a5pmtab-screens`](../coding-a5pmtab-screens/SKILL.md). Les ecarts
> de declaration d'une callback A5PMTAB **compilent** et cassent a l'execution sans message.
