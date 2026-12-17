---
name: assisting-functional-question
description: >-
  Assiste un collaborateur qui pose une question fonctionnelle conversationnelle sur le
  standard ERP Divalto (formulations du type "ne comprends pas pourquoi X ne marche pas", "il
  manque une info pour que Y fonctionne", "quand l'option Z est activee, W n'apparait plus").
  Produit une reponse **chat-ready** courte (< 40 lignes) identifiant 3 a 5 causes probables
  classees par probabilite, chacune avec une reference fichier:ligne dans le code du client --
  son standard (sa version) ou son specifique -- et une action de verification concrete. Cycle court (< 5 min). Ne genere aucun fichier disque. A utiliser
  quand un collegue colle un message de chat, une capture d'ecran Teams/Slack, ou reformule a
  l'oral une question sur un parametrage ou un comportement du standard -- pas quand le
  collaborateur s'apprete a coder (voir `analyzing-diva-request`).
---

# Assisting Functional Question

Reponse a une question conversationnelle sur le fonctionnement
du standard ERP Divalto. Contrairement a `analyzing-diva-request`, qui prepare
un developpeur a **coder**, ce skill aide un collaborateur a **comprendre** un
comportement standard ou debloquer un parametrage.

---

## Quand utiliser

Signaux declencheurs (au moins un doit matcher) :

| Forme d'entree | Exemple |
|----------------|---------|
| Chat paste (Teams / Slack / mail) | "je suis bloque sur X, j'ai active Y et maintenant Z ne fonctionne plus" |
| Capture d'ecran de chat | Image d'une conversation Teams avec une question |
| Question orale transcrite | "quelqu'un sait pourquoi le zoom client ne montre rien quand on active les etablissements ?" |
| Question relayee par un collegue | "Un utilisateur m'a demande X, tu peux l'aider ?" |

Signaux anti-declencheurs (**ne PAS utiliser** ce skill) :

- User story formelle avec "En tant que / je veux / afin de" -> utiliser `analyzing-diva-request`
- Ticket myService avec numero -> `analyzing-diva-request`
- Demande de generation de code ("cree une entite X") -> `creating-diva-entity`
- Demande de documentation -> `documenting-erp`

---

## Principes directeurs

1. **Cycle court** : objectif < 5 min, 6-10 invocations d'outils (grep + read).
2. **Sortie chat-ready** : < 40 lignes, aucun fichier disque. Voir `reference/chat-ready-format.md`.
3. **Verifiabilite** : chaque cause citee pointe au moins un `fichier:ligne` du code du client -- le standard **de sa version** ou son specifique (etape 3) : d'une version a l'autre, le fichier et la ligne changent. Pour une cause logee dans un module livre en objet seul (controle global de l'objet metier, `Cli_Next_Numero`, moteur de processus), l'ancre est le point d'appel livre, dans sa procedure.
4. **Classement par probabilite** : 1ere cause = la plus probable, derniere = cas rare.
5. **Une seule precision a la fois** : si la question est ambigue, demander UNE precision ciblee et continuer.
6. **Signaler les prerequis implicites** : une option DIVA en requiert souvent une autre.

---

## Workflow (4 etapes, 2 checkpoints)

### Etape 1 -- Comprehension (CP1 si besoin)

Lire la question telle qu'elle a ete transmise (chat, capture, texte libre).
Identifier :
- **Action du demandeur** : qu'a-t-il fait ? (active option, cree un enreg, lance un traitement)
- **Comportement attendu** : qu'attendait-il de voir ?
- **Comportement observe** : que voit-il reellement ?
- **Module ou zone** : dossier, zoom, saisie, batch, menu...

> **CHECKPOINT CP1 -- Besoin d'une precision ?** *(conditionnel)*
>
> Ne declencher que si la question est trop ambigue pour avancer. Exemples :
> - module non identifiable (DAV / compta / regl / tiers ?)
> - symptome evasif ("ca ne marche pas" sans preciser quoi)
> - date relative ambigue ("comme hier")
>
> Demander **une seule** question ciblee (pas une batterie). Exemple :
> "Juste pour cadrer : c'est sur un zoom, un ecran de saisie, ou un traitement batch ?"
>
> Si la question est suffisamment claire (cas le plus frequent avec les collegues
> experimentes) : **ne pas declencher CP1**, passer direct etape 2.

### Etape 2 -- Traduction metier -> technique

Utiliser le lexique `reference/lexique-metier-technique.md` pour traduire chaque
terme conversationnel en **symbole DIVA grep-able** :

- "option dans le dossier" -> `SOC.EntCodN(N)`, ou une case Oui/Non propre de `SOC` (`SOC.<nom>Fl`)
- "zoom client" -> `a5rsrub.dhsq`, `grtz002_sql.dhsp`
- "gestion des X par Y" -> `Soc_Gerer_X_Y`
- un nom du code d'un client absent du standard -> section « Noms remplaces » du lexique
- etc.

Produire une liste mentale de **5-8 symboles candidats** a investiguer.

Si un concept n'est pas dans le lexique : faire une inference raisonnable a partir
des conventions DIVA (prefixe domaine + type de fichier) et noter le nouveau concept
pour une proposition (section « Enrichissement continu »).

### Etape 3 -- Investigation ciblee

**Budget** : 4-6 appels d'outils en PARALLELE, pas plus. Chaque appel doit etre une
recherche / lecture precise, pas une exploration large.

**Ou chercher -- le standard et le specifique du client, comme un tout.** Les racines et la
version viennent du **contrat de session** de `understanding-integrator-workspace` (sa page
`reference/contrat-session.md`) : `{CHEMIN_SPECIFIQUE}`, `{CHEMIN_ERP_STANDARD}` (sources **et**
fichiers -- un dictionnaire du standard est dans `Fichiers`) et la version ERP.

- Workspace ouvert : lire le contrat ; s'il n'est pas encore etabli, lancer ce skill d'abord.
- Aucun workspace : demander la version du client et le chemin de son standard, dans la
  precision unique de CP1.
- **Jamais de racine ni de version par defaut.** Un client en X.11 a son pack X.11, sur son poste
  ou sur un serveur joint par un chemin Harmony (#756 : un site en X.3, #1041 : un client en X.11,
  tous deux traites comme du X.13). La version du contrat est aussi celle a passer a `diva-mcp`.

Types d'appels :
- **Grep** sur les symboles techniques dans `{CHEMIN_SPECIFIQUE}` **et** `{CHEMIN_ERP_STANDARD}` :
  une surcharge du specifique masque le standard (P9), y compris pour une erreur d'execution
  (P12, #790). Chaque cause dit d'ou elle vient : standard ou specifique.
- **Read** cible sur une ligne precise d'un fichier identifie
- **Neo4j Cypher** (MCP `diva-mcp`) pour explorer les definitions de fonctions, si disponible, avec
  `version=` : celle du client, **confirmee** une fois pour la session (`AskUserQuestion`, jointe a la
  precision unique de CP1 si elle se declenche) -- #753 : une question lue en X.13 pour un client en
  X.12. La documentation du langage (`search_documentation`) ne depend pas de la version : une version
  couverte suffit, sans confirmation.

> **Verifier que `{CHEMIN_ERP_STANDARD}` existe AVANT de chercher dedans.** Sur un poste
> d'integrateur, cette racine peut tout simplement ne pas etre la : le `Grep` rend alors
> zero resultat, ce qui se lit comme « ce symbole n'existe pas dans le standard » alors
> que cela signifie « je n'ai rien regarde ».
>
> Si elle est absente : **le dire au collaborateur et lui demander le chemin** de son standard
> (sur son poste, ou sur un serveur par un chemin Harmony), plutot que conclure. En attendant,
> la section `[diva_base]` du fichier de **surcharge** concerne -- **si elle n'est pas vide**
> -- peut servir d'indice, dit comme tel : elle porte la copie du code standard de reference,
> ce qui suffit a comparer surcharge et standard. Une surcharge peut porter une section
> `[diva_base]` vide : elle ne prouve alors rien, le dire. Le repli ne vaut que pour un masque
> (`.dhsf`, `.dhsi`) : un traitement `.dhsp` n'a pas de `[diva_base]`.

Contraintes :
- Lancer **tous** les grep en parallele dans un seul message
- Limiter chaque Grep a `head_limit: 20-30` pour eviter la sur-information
- Cibler en priorite les fichiers `*.dhsq` (filtres SQL), `*.dhsp` (logique), `*.dhsf` (masques),
  `*.dhsi` (masques imprimante -- le bloc de detail d'un etat y vit, cf. P12)

Pour chaque symbole matche, noter :
- `fichier:ligne` precis
- procedure ou fonction englobante -- une ligne, un commentaire surtout, ne prouve rien hors d'elle ; casse, recherche vide, sigle, champ : `searching-erp-sources`, "Ce qu'une recherche dans les sources ne prouve pas"
- snippet de 5-10 lignes pour comprendre la condition

### Etape 4 -- Classement + formatage chat-ready

**4a.** Parcourir `reference/patterns-causes.md` et selectionner les patterns
compatibles avec les symptomes.

**4b.** Pour chaque pattern selectionne, formuler :
- Une formulation courte (1 phrase) de la cause
- La reference `fichier:ligne` issue de l'etape 3
- L'action de verification concrete (requete SQL, lecture de parametre ERP, lecture de fichier)

**4c.** Classer par probabilite decroissante. Regles de priorisation :
- Erreur d'execution (`0x302d`, « max pool size was reached ») : P12 en tete, puis P9 -- la
  signature technique explique le symptome quel que soit le parametrage
- Symptome qui oppose deux chemins (refuse a l'import ou par API, accepte a l'ecran, ou
  l'inverse) : P13 en tete -- la divergence designe le controle qui manque sur un des chemins
- Case ou option de selection qui produit l'effet **inverse** de son libelle : P14 en tete,
  puis P9 -- le test inverse vit souvent dans un programme specifique ou une surcharge
- Etat reste « En cours » : P16 en tete si le traitement est lance en arriere-plan
  (`CALL_NOWAIT`), sinon P15 ; puis P10 (`ferror.log`)
- Creation dont le code est attribue automatiquement (numerotation impossible, bascule en saisie
  du code, creation qui ne rend pas la main) : P17 en tete, puis P4 -- le code retour dit la cause
- « Article non reference » a la saisie ou a l'integration d'une piece : P18 en tete, puis P3
  (tiers cree avant l'activation de l'option)
- Symptome apparu apres une migration, sans changement de parametrage (champ plus alimente,
  fonction qui ne marche plus) : P19 en tete, puis P20, puis P9
- Meme document, deux resultats selon le programme qui le traite, ou specifique qui ne joue plus
  que d'un cote depuis la montee de version : P20 en tete, puis P9
- Edition juste sur une page, fausse des qu'elle en a plusieurs (cumul, total ou liste remis a
  zero) : P21 en tete
- Prerequis standard d'abord (pattern P1) : "sans ca tout tombe"
- Puis symptomes lies aux donnees historiques (P3)
- Puis contexte utilisateur (P2, P8)
- Puis parametrage fin (P4, P5, P11)
- Puis cas rares (P6, P7, P9, P10)

**4d.** Rediger la reponse dans le format `reference/chat-ready-format.md` :
- Paragraphe d'intro (< 3 lignes) nommant le symbole principal
- Causes numerotees avec gras
- Check-list finale ordonnee
- Ligne de conclusion

> **CHECKPOINT CP2 -- Red team sur le chat-ready**
>
> Avant d'afficher la reponse, Claude verifie mentalement :
>
> 1. **CA1 -- < 40 lignes ?** Compter. Si > 40, condenser.
> 2. **CA2 -- 1 a 5 causes classees ?** La premiere est-elle la plus probable ?
> 3. **CA3 -- Chaque cause a `fichier:ligne` et, quand la ligne est dans une procedure ou une fonction, son nom ?** Sinon, soit trouver la ref, soit retirer la cause. La ligne citee a l'appui d'un comportement est dans la meme procedure que lui (#453).
> 4. **CA4 -- Check-list ordonnee ?** Commence par le controle le plus critique.
> 5. **CA7 -- Prerequis implicites signales ?** Ex: si `EntCodN(24)`, mentionner `EntCodN(22)`.
> 6. **Format** : pas de `#`/`##`/`###`, pas de tableaux, pas de blocs code multi-lignes, pas de jargon pipeline.
> 7. **Destinataire** peut-il copier-coller sans reformuler ?
>
> Si un point manque, corriger avant d'afficher. Pas de CP5-style "validation par humain"
> explicite -- la reponse est directement affichee au collaborateur qui jugera lui-meme.

---

## Exemple de reference

Voir `reference/golden-example.md` pour un cas complet (chat interne sur
"tiers par etablissement"), avec le scoring des 7 CA.

Voir `reference/golden-example-faisabilite.md` pour une **question de faisabilite** (« peut-on
commander dans une unite et receptionner dans une autre ? ») : la reponse directe d'abord, puis le
mecanisme standard le plus proche et une check-list de test.

---

## Scripts

Ce skill est majoritairement **LLM-driven**. Il fournit un seul helper optionnel :

- `scripts/translate_keywords.py` -- prend un texte en francais et liste les symboles
  candidats du lexique, accelerant l'etape 2.

Pas de script d'orchestration : le SKILL.md guide directement Claude.

---

## References

- `reference/chat-ready-format.md` -- spec du format de sortie
- `reference/lexique-metier-technique.md` -- traduction concept conversationnel -> symboles DIVA
- `reference/patterns-causes.md` -- catalogue des 21 patterns de causes recurrentes
- `reference/golden-example.md` -- exemple de reference (cas "tiers par etablissement")
- `reference/golden-example-faisabilite.md` -- exemple de reference (question de faisabilite, unites
  achat / reception)

---

## Enrichissement continu

Le lexique, le catalogue de patterns et les exemples de reference sont livres avec le plugin :
chez le collaborateur, ils sont en lecture seule et remplaces a chaque mise a jour. On ne les
modifie pas sur place. Apres une invocation reelle qui a appris quelque chose, proposer au
collaborateur une entree dans son `RETEX-skills.md` (categorie SUGGESTION, `Skill(s)` :
`assisting-functional-question`), la proposition dans le champ Suggestion :
- **Sans numero.** Un pattern se propose sans `Pn` : le numero est attribue a l'integration par
  Divalto, qui seul voit toutes les propositions. Un complement a un pattern existant le designe
  par son titre.
- **Le standard livre, pas le specifique.** Les symboles proposes sont ceux du standard livre
  (presents dans le pack de la version du client), chacun avec le fichier ou il a ete lu, la
  version, et l'ecran ou le programme ou il a ete vu. Un symbole du specifique n'entre ni dans les
  symboles d'un pattern ni dans le lexique, et un defaut propre au code specifique n'est pas une
  proposition pour ces catalogues.
- **Un nom remplace.** Un nom lu dans le code d'un client et remplace dans le standard se propose
  en correspondance « ancien nom -> remplacant », avec la version ou le remplacant a ete lu
  (lexique, section « Noms remplaces »).
- **Des libelles neufs** pour le lexique, absents de la page, et pas un mot seul trop general.
- **Des noms de fichiers, pas des chemins** : `gttmchkrfo.dhsp`, jamais un chemin du poste ni le
  nom du client. Aucune ligne de la proposition ne commence par `- **` : le champ s'y arrete.

Un correctif deja redige (bloc de pattern, lignes de table, diff) est recu comme une proposition :
il est toujours relu, reverifie sur le standard et reecrit a l'integration. Format attendu par
page : sections « Comment enrichir » de `reference/lexique-metier-technique.md` et de
`reference/patterns-causes.md`.

L'efficacite du skill augmente avec la taille du lexique et du catalogue.
