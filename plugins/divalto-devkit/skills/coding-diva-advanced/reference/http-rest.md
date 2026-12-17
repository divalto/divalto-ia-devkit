# HTTP/REST -- WebRequest API

## WebRequest -- client HTTP complet

```
1   ticket      L
1   statusCode  L = 0
1   response    S

ticket = WebRequestNew()
WebRequestSetUrl(ticket, "https://api.example.com/data")
WebRequestSetMethod(ticket, "GET", -1)    ; -1 = timeout par defaut
WebRequestSetHeader(ticket, "Content-Type", "application/json")
WebRequestSetHeader(ticket, "Authorization", "Bearer " & token)

st = WebRequestSend(ticket, "", response, statusCode)
If st = 0 And statusCode = 200
    ; Traiter la reponse
EndIf
WebRequestClose(ticket)
```

### Fonctions WebRequest

| Fonction | Role |
|----------|------|
| `WebRequestNew()` | Cree un ticket HTTP, retourne identifiant |
| `WebRequestSetUrl(ticket, url)` | Definit l'URL cible |
| `WebRequestSetMethod(ticket, method, timeout)` | Methode HTTP (GET, POST, PUT, DELETE), timeout en ms (-1 = defaut) |
| `WebRequestSetHeader(ticket, name, value)` | Ajoute un header HTTP |
| `WebRequestSend(ticket, body, &response, &statusCode)` | Envoie la requete, retourne 0=OK |
| `WebRequestClose(ticket)` | **OBLIGATOIRE** -- libere les ressources |

### Anti-pattern

**Ne jamais oublier `WebRequestClose(ticket)`** -- provoque une fuite de ressources.

### Pattern POST avec body JSON

```
ticket = WebRequestNew()
WebRequestSetUrl(ticket, url)
WebRequestSetMethod(ticket, "POST", 30000)   ; timeout 30s
WebRequestSetHeader(ticket, "Content-Type", "application/json")

body = '{"ref":"' & MonRS.Code & '","qty":' & ToString(MonRS.Quantite) & '}'
st = WebRequestSend(ticket, body, response, statusCode)
WebRequestClose(ticket)
```

## WebServiceDivaExecute -- appel de service Diva

```
st = WebServiceDivaExecute(URL, "<action>MONACTION", params, retour)
If st = 0
    ; Traiter retour
EndIf
```

Appel synchrone a un service web Divalto. Les parametres et retours utilisent generalement le format HMP (voir json-xml.md) ; le client du standard passe du XML (ci-dessous).

### Programme standard d'exemple a lire

Le standard livre un client complet des services web Diva : `clientswdhub.dhsp` (et son
masque `clientswdhub.dhsf`), client d'exemple du service web DataHub. Il est livre en source au moins depuis X.5 ; pour une
version plus ancienne, verifier sa presence dans le pack.

| Routine de `clientswdhub.dhsp` | Ce qu'elle illustre |
|--------------------------------|---------------------|
| `Appel_sw_dataset` | Demande XML `<dem><action nom="creer_dataset">` + fichier joint, envoyee par `WebServiceDivaExecute` (mode SOAP) ou, en mode REST, par la procedure `ExecuterWebServiceRest` du meme fichier (`RecordSQLRestOpen` puis `RecordSQLRestDiva`) |
| `Appel_sw_integrer_piece` | Operation `creer_piece` |
| `Appel_sw_ajoutFicJoint_evtCRM` | Operation `ajouter_ficjoint_evt` : fichier joint a un evenement, contenu encode par `FromByteToBase64` |
| `Fichier_Joint_Principal` | Lecture d'un fichier par blocs, encodage Base64, balise `<fichier nom="...">` |
| `Test_piece_dhub` | Scenario complet : pivot de piece + fichier joint principal, puis `Appel_sw_dataset` |

Les routines d'appel (`Appel_sw_*`) passent toutes la **meme** action : `<action>SYNCHRO_INFINITY_AGILEO`
a `WebServiceDivaExecute` en mode SOAP ; en mode REST (trois d'entre elles), `ExecuterWebServiceRest` passe
`SYNCHRO_INFINITY_AGILEO`, sans `<action>`, a `RecordSQLRestDiva`. L'operation demandee est l'attribut `nom` de
la balise `<action>` du XML passe en parametre, pas la chaine d'action.

**Cote serveur** : `creer_dataset` est traite par le module `gtpmswdhub`, livre en **objet
seul** (`gtpmswdhub.dhop`, aucune source dans le pack). Seuls ses points d'entree
surchargeables se lisent, dans `gttmswdhub.dhsp`. Le graphe diva-mcp peut montrer la source
de ce module : elle n'est pas livree, ne pas y renvoyer. Pour ecrire soi-meme un service web
Diva (reception `PingReceive`, retour `Pong`), voir [tunnels.md](tunnels.md) et les pages
« Exemple de service Web Diva » et « Exemple de client Diva d'un service Web Diva » de la
documentation Divalto (chapitre « Services Web »), lisibles par l'outil `search_documentation`
de diva-mcp.
