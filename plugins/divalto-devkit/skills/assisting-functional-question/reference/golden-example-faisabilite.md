# Exemple golden -- Question de faisabilite (unites achat / reception)

## Sommaire

- Entree (question recue)
- Etapes de traitement
- Sortie golden (reponse chat-ready de reference)
- Scoring sur les 7 criteres de sortie
- Pieges deja rencontres (anti-patterns a eviter)

---

Deuxieme exemple de reference du skill. Il complete `golden-example.md` (un symptome : « X ne
marche plus ») sur une **question de faisabilite** (« peut-on faire X ? ») : la reponse attendue
commence par la reponse directe -- oui, non, pas nativement --, puis donne le mecanisme standard le
plus proche et une check-list de test.

Les references `fichier:ligne` ci-dessous ont ete lues dans le pack X.13 : dans la version du
client, chercher le symbole, pas la ligne.

---

## Entree

Question d'un collegue (« Sam »), en chat :

> Je sais que Divalto fait de la conversion d'unites : on achete en Kg, on recoit en Kg, mais on
> stocke en barre, il suffit d'utiliser les conversions. Ce que je ne sais pas, c'est si on peut,
> dans une commande fournisseur, s'exprimer en barre et recevoir des Kg ?

---

## Etapes de traitement (ce que le skill doit faire)

### Etape 1 -- Comprehension

1. **Ce que le collegue maitrise** : achat et reception en Kg, stock en barre, par un coefficient.
   Ne pas le reexpliquer.
2. **La question reelle** : l'unite peut-elle changer entre deux etapes de la meme ligne de piece
   (commande en barre, reception en Kg) ?
3. **Module** : achat, saisie de pieces (commande, puis reception).

Besoin d'une precision ? **Non** : l'article ou le fournisseur ne changent pas la reponse standard.

### Etape 2 -- Traduction metier -> technique

Via le lexique, section « Unites et conversion d'unites » :

| Concept metier | Symbole technique |
|----------------|-------------------|
| unite de stock (la barre) | `ART.RefUn`, `MOUV.RefUn`, `MOUV.RefQte` |
| unite d'achat (le Kg) | `ART.AchUn`, `ArtUnTie.AchUn` |
| unite de la commande et de la reception | `G1T1.VenUn` en saisie, `MOUV.VenUn` en table : une seule par ligne |
| coefficient de conversion | `T005.UnCoe`, `Convertir_Qte_Refqte` |
| changer l'unite sur la ligne | `G1T1_Traitement_Champ_Unite_1_Ap`, `Champ_Un_1_Av` |
| saisir une quantite dans une autre unite | `T114.UntFl`, `gtPceUnt` (fenetre de conversion) |

Si le lexique ne couvre pas le domaine : chercher les champs dans le dictionnaire (`gtfdd.dhsd`,
livre avec les fichiers de l'ERP, pas avec les sources), puis ces champs dans `gteepce000.dhsf`
(masque de saisie de piece) et `gtttpce000.dhsp` (traitements de la ligne).

### Etape 3 -- Investigation ciblee

1. `gtfdd.dhsd`, table `Mouv` : une seule unite de quantite (`VenUn`) a cote de l'unite de
   reference (`RefUn`) ; `CdQte`, `BlQte`, `FaQte` sont dans `VenUn`.
2. `gtttpce000.dhsp:4154`, dans `G1T1_ART_Init` : sur une piece fournisseur, l'unite proposee est
   l'unite d'achat du tiers pour l'article, a defaut celle de l'article.
3. `gttm000.dhsp:4919-4960`, dans `Convertir_Qte_Refqte` : coefficient `T005.UnCoe`, retour 0 (ok),
   1 (coefficient non trouve : `RefQte` recoit la quantite non convertie), 2 (depassement).
4. `gtttpce000.dhsp:7981-8010`, dans `G1T1_Traitement_Champ_Unite_1_Ap` : un changement d'unite est
   refuse si l'article est gere par serie (2223), si le coefficient deborde (2222) ou manque (1105) ;
   sinon `RefQte`, le tarif et les ventilations sont recalcules.
5. `gteepce000.dhsf:50618-50624`, dans `Champ_Un_1_Av` : seul verrou de saisie de l'unite, la
   validation d'un BL en facture sur une ligne existante.
6. `gteepce000.dhsf:50034-50042`, dans `Champ_Qte_4_Ap` : si `T114.UntFl` vaut Oui sur le type de
   l'article et que la quantite de ligne vaut 0, la fenetre de conversion `gtPceUnt` s'ouvre ; la
   quantite saisie dans l'autre unite est convertie et arrondie (`gteepce000.dhsf:52103-52119`,
   dans `Champ_QteIni_1_Ap` : minimum `ART.QteMin`, multiple `ART.QtePar`).
7. `gtez154_sql.dhsf` (masque des types d'article) : la case « Activer la saisie automatique de la
   conversion d'unites en saisie de pieces » porte `UntFl`.

### Etape 4 -- Classement (ici : reponse de faisabilite)

Pour une question « peut-on ? », le classement par probabilite devient un classement du plus
standard au plus specifique :

| Rang | Reponse | Verifiable par |
|------|---------|----------------|
| 1 | Non sur la meme ligne : une seule unite de quantite, de la commande a la facture | `MOUV.VenUn` ; `CdQte`, `BlQte`, `FaQte` dans cette unite |
| 2 | Commander en barre est possible ; la reception reprend alors la barre | `G1T1_Traitement_Champ_Unite_1_Ap` |
| 3 | Changer l'unite a la reception n'est pas bloque, mais ce n'est pas un mecanisme prevu | `Champ_Un_1_Av` ne verrouille que la validation d'un BL en facture |
| 4 | Mecanisme prevu le plus proche : la fenetre de conversion du type d'article | `Champ_Qte_4_Ap`, `T114.UntFl` |
| 5 | Au-dela (des Kg reels et variables sur une commande en barre) : developpement specifique | -- |

### Etape 5 -- Formatage chat-ready

Memes contraintes que `golden-example.md` (< 40 lignes, pas de titre `#`, pas de tableau,
`fichier:ligne` et procedure pour chaque point, check-list finale). Specificite : ouvrir par la
reponse directe avant d'expliquer.

---

## Sortie golden

> Reponse courte : **non, pas sur la meme ligne**. Une ligne de piece n'a qu'une unite de
> quantite, et c'est elle qui sert de la commande a la facture. Le standard a un mecanisme qui
> approche ton besoin.
>
> **1) Une seule unite par ligne : `VenUn`.** Les quantites commandee, recue puis facturee sont dans
> cette unite. Le stock suit `RefQte`, en unite de reference (la barre), par le coefficient de la
> table des unites (`T005.UnCoe`, article puis generique) : `gttm000.dhsp:4919-4960`, dans
> `Convertir_Qte_Refqte`. Sans coefficient, la quantite n'est pas convertie.
>
> **2) Commander en barre est possible.** Sur une piece fournisseur, l'unite proposee est l'unite
> d'achat (`gtttpce000.dhsp:4154`, dans `G1T1_ART_Init`) ; tu peux la changer sur la ligne, le
> standard recalcule `RefQte`, le tarif et les ventilations (`gtttpce000.dhsp:7981-8010`, dans
> `G1T1_Traitement_Champ_Unite_1_Ap`). Mais la reception reprend la ligne : meme unite.
>
> **3) Changer l'unite a la reception n'est pas bloque, mais pas prevu.** Le seul verrou est la
> validation d'un BL en facture (`gteepce000.dhsf:50618-50624`, dans `Champ_Un_1_Av`). A tester
> sur un dossier d'essai avant de le conseiller.
>
> **4) Le mecanisme prevu : la fenetre de conversion d'unites.** Sur le type d'article (pas la
> fiche article), la case « Activer la saisie automatique de la conversion d'unites en saisie de
> pieces » (`T114.UntFl`) ouvre, apres la quantite, une fenetre ou l'on saisit les Kg ; le
> standard les convertit en barres (`gteepce000.dhsf:50034-50042`, dans `Champ_Qte_4_Ap`) et
> arrondit au minimum et au multiple de l'article (`gteepce000.dhsf:52103-52119`, dans
> `Champ_QteIni_1_Ap`). Elle ne s'ouvre que si la quantite de ligne vaut 0.
>
> Check-list pour tester :
> 1. Fiche article : unite de reference = la barre, unite d'achat selon ce que lit le fournisseur.
> 2. Table des unites : un coefficient barre / Kg pour l'article ou en generique (sinon 1105).
> 3. Type d'article : cocher la case de conversion, puis une commande et sa reception d'essai.
> 4. Le fournisseur doit lire des Kg : commander en Kg, le stock reste en barre par le coefficient.
>
> Commande et reception en Kg avec un stock en barre, c'est le cas standard. Des Kg reels et
> variables a la reception sur une commande en barre, c'est du specifique.

---

## Scoring sur les 7 criteres de sortie

| CA | Cible | Realise |
|----|-------|---------|
| CA1 | < 40 lignes | 33 lignes |
| CA2 | 1-5 causes classees par probabilite | 4 points, du plus standard au plus specifique, et le renvoi au specifique |
| CA3 | fichier:ligne cliquable pour chaque cause, et la procedure ou fonction de la ligne | `gttm000.dhsp:4919-4960` dans `Convertir_Qte_Refqte`, `gtttpce000.dhsp:4154` dans `G1T1_ART_Init`, `gtttpce000.dhsp:7981-8010` dans `G1T1_Traitement_Champ_Unite_1_Ap`, `gteepce000.dhsf:50618-50624` dans `Champ_Un_1_Av`, `gteepce000.dhsf:50034-50042` dans `Champ_Qte_4_Ap`, `gteepce000.dhsf:52103-52119` dans `Champ_QteIni_1_Ap` |
| CA4 | check-list actionnable ordonnee | 4 items : article, coefficient, type d'article, commande en Kg |
| CA5 | cycle < 5 min | la section « Unites » du lexique donne les symboles : l'investigation tient dans le budget de l'etape 3 |
| CA6 | precision ciblee si ambigu | Pas de precision demandee (question autosuffisante) |
| CA7 | prerequis implicites signales | coefficient de la table des unites obligatoire (1105) ; fenetre seulement si la quantite de ligne vaut 0 ; `UntFl` sur le type d'article, pas sur l'article |

Verdict : **7/7 CA satisfaits**.

---

## Pieges deja rencontres (anti-patterns)

En complement de ceux de `golden-example.md` :

- **Piege 6** : reexpliquer ce que le collegue dit deja maitriser (ici la conversion par
  coefficient). Aller droit a la question reelle.
- **Piege 7** : sur une question de faisabilite, repondre « oui » parce qu'un champ n'est pas
  verrouille. Distinguer « pas bloque » (changer l'unite a la reception) de « prevu par le
  standard » (une seule unite par ligne).
- **Piege 8** : chercher un champ qui n'existe pas (« unite de reception »). Lire d'abord dans le
  dictionnaire les champs reels de la ligne (`Mouv` en table, `G1T1` en saisie) avant de raisonner.
- **Piege 9** : dire qu'un indicateur « ne se saisit nulle part » sans avoir cherche le masque qui
  le porte. `UntFl` est sur le masque des types d'article (`gtez154_sql.dhsf`) : chercher sa
  donnee dans les `.dhsf` avant de conclure, et ne jamais proposer d'ecrire la valeur en base a la
  place de l'ecran.
- **Piege 10** : confondre les types de piece. `PiCod` : 1 devis, 2 commande, 3 BL, 4 facture
  (constantes `C_PICOD_*`, `gttcdav000.dhsp`) ; une destination 4 est la facture, pas la reception.
