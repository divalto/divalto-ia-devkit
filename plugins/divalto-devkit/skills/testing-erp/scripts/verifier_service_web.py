#!/usr/bin/env python3
"""Pre-controle du service web de l'ERP, AVANT d'ouvrir un navigateur (#927).

Une seule requete GET sur l'URL du client leger Web, sans identifiant, puis un verdict :
le service repond-il assez pour que la connexion (N1) ait un sens ? Si non, la cause est
le plus souvent le DEPLOIEMENT (IIS), pas le code DIVA, et elle se traite cote serveur,
avec des droits d'administrateur -- pas depuis une session Claude.

Usage :
    py testing-erp/scripts/verifier_service_web.py [--url <url>] [--delai <secondes>]

`--url` : l'URL du client leger Web. Defaut : http://localhost:8080/LCWeb (le port 8080 et
le nom d'application LCWeb sont les valeurs que propose l'installateur Divalto ; un poste
peut en avoir d'autres -- les demander au collaborateur et les passer ici). Une URL qui
porte un identifiant (`http://nom:mot@...`) est refusee : les identifiants se saisissent
dans le navigateur, jamais ailleurs.

Sortie JSON : {success, url, url_par_defaut, verdict, statut_http, cause, geste, extrait}
Verdicts :
    repond            -> 2xx, redirections suivies comprises : lancer la connexion (N1)
    redirection       -> 3xx qui n'aboutit pas (boucle, sans adresse, vers un autre
                         protocole que http/https)
    authentification  -> 401 : le serveur exige une authentification HTTP avant la page
                         de connexion de l'ERP, alors que la connexion normale passe par
                         cette page (le collaborateur y saisit son compte Windows) :
                         demander au collaborateur ce que son navigateur affiche a cette
                         adresse
    certificat        -> https : le certificat du serveur n'est pas reconnu par le poste
    injoignable       -> aucune reponse (connexion refusee, delai depasse, nom inconnu), ou
                         negociation https en echec (https sur un port qui parle http)
    application_iis   -> 4xx/5xx portant l'erreur MachineToApplication : repertoire
                         virtuel non converti en application IIS
    introuvable       -> 404 : application IIS ou port differents de l'URL donnee
    refuse            -> 403 : le serveur repond mais refuse l'acces
    erreur_serveur    -> autre 4xx / 5xx (dont 503) : lire `extrait`
Exit : 0 = repond ; 1 = tout autre verdict ; 2 = erreur d'usage.

Le script ne modifie rien, n'envoie aucun identifiant et ne passe par aucun proxy. Il ne
lit que les 64 premiers Ko de la reponse : un marqueur place au-dela ne serait pas vu
(la page d'erreur ASP.NET le porte en tete).
"""
import argparse
import json
import math
import socket
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request

URL_DEFAUT = "http://localhost:8080/LCWeb"
MARQUEUR_APPLICATION = "machinetoapplication"
LIMITE = 65536
PASSANTS = ("repond",)


def verdict_depuis(statut, corps):
    """(verdict, cause, geste) a partir du statut HTTP et du debut du corps."""
    texte = (corps or "").lower()
    if statut >= 400 and MARQUEUR_APPLICATION in texte:
        return ("application_iis",
                "le repertoire virtuel n'est pas configure comme application IIS",
                "deploiement : creer l'application IIS (ou relancer l'installateur du "
                "client leger Web de Harmony), avec des droits d'administrateur")
    if 200 <= statut < 300:
        return ("repond", "le service web repond", "lancer la connexion (N1)")
    if 300 <= statut < 400:
        # urllib suit les redirections : un 3xx ne remonte ici que s'il n'a pas abouti.
        return ("redirection",
                "une redirection n'aboutit pas (boucle, adresse absente ou autre protocole)",
                "deploiement : a voir avec l'administrateur du poste")
    if statut == 401:
        return ("authentification",
                "le serveur exige une authentification HTTP avant la page de connexion de "
                "l'ERP",
                "demander au collaborateur ce que son navigateur affiche a cette adresse : "
                "s'il y voit la page de connexion de l'ERP, lancer la connexion (N1) ; "
                "sinon, deploiement")
    if statut == 404:
        return ("introuvable", "aucune application a cette adresse",
                "demander au collaborateur l'URL de son client leger Web (port et nom "
                "d'application), puis relancer avec --url")
    if statut == 403:
        return ("refuse", "le serveur repond mais refuse l'acces",
                "deploiement ou droits : a voir avec l'administrateur du poste")
    return ("erreur_serveur", "le serveur repond une erreur (statut %s)" % statut,
            "lire l'extrait ; une erreur de configuration est un sujet de deploiement")


class _Redirections(urllib.request.HTTPRedirectHandler):
    """Ne suit une redirection que vers http ou https : sinon le 3xx remonte tel quel."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).scheme.lower() not in ("http", "https"):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _texte(brut, entetes):
    jeu = (entetes.get_content_charset() if entetes is not None else None) or "utf-8"
    try:
        return brut.decode(jeu, "replace")
    except LookupError:
        return brut.decode("utf-8", "replace")


def interroger(url, delai):
    """(statut, corps, erreur, certificat) -- erreur non vide si aucune reponse HTTP."""
    requete = urllib.request.Request(url, method="GET",
                                     headers={"User-Agent": "testing-erp-precheck"})
    # Sans proxy : le serveur de l'ERP est sur le poste ou l'intranet, et un proxy
    # d'entreprise repondrait a sa place (verdict faux dans les deux sens).
    ouvreur = urllib.request.build_opener(urllib.request.ProxyHandler({}), _Redirections())
    try:
        with ouvreur.open(requete, timeout=delai) as rep:
            return rep.status, _texte(rep.read(LIMITE), rep.headers), None, False
    except urllib.error.HTTPError as e:
        try:
            corps = _texte(e.read(LIMITE), e.headers)
        except Exception:
            corps = ""
        return e.code, corps, None, False
    except (urllib.error.URLError, socket.timeout, ConnectionError, OSError) as e:
        # urllib enveloppe l'erreur TLS de la connexion (`reason`), pas celle d'une lecture :
        # une `ssl.SSLError` levee telle quelle porte un libelle OpenSSL dans `reason`.
        raison = e if isinstance(e, ssl.SSLError) else getattr(e, "reason", e)
        message = "%s: %s" % (type(raison).__name__, raison)
        if isinstance(raison, ssl.SSLCertVerificationError):
            return None, "", message, True
        if isinstance(raison, ssl.SSLError):
            # Le serveur a repondu, mais pas en https (typiquement : https sur un port http).
            message = ("la negociation https a echoue, le serveur ne parle peut-etre pas "
                       "https sur ce port -- %s" % message)
        return None, "", message, False


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Pre-controle du service web de l'ERP "
                                "avant un test navigateur.")
    p.add_argument("--url", default=URL_DEFAUT, help="URL du client leger Web "
                   "(defaut : %s)" % URL_DEFAUT)
    p.add_argument("--delai", type=float, default=5.0, help="delai en secondes (defaut 5)")
    a = p.parse_args(argv)
    if not a.url.lower().startswith(("http://", "https://")):
        p.error("--url doit commencer par http:// ou https://")
    if urllib.parse.urlsplit(a.url).username is not None:
        p.error("--url ne doit porter aucun identifiant : il se saisit dans le navigateur")
    if not (a.delai > 0 and math.isfinite(a.delai)):
        p.error("--delai doit etre un nombre de secondes positif et fini")

    statut, corps, erreur, certificat = interroger(a.url, a.delai)
    if certificat:
        verdict, cause, geste = ("certificat",
                                 "le serveur repond en https, mais son certificat n'est pas "
                                 "reconnu par le poste : %s" % erreur,
                                 "le navigateur risque de le refuser aussi : faire "
                                 "reconnaitre le certificat par l'administrateur du poste")
    elif erreur is not None:
        cause = erreur if erreur.startswith("la negociation https") else "aucune reponse : %s" % erreur
        verdict, cause, geste = ("injoignable", cause,
                                 "verifier l'adresse (la demander au collaborateur si "
                                 "c'est celle par defaut), puis que le site IIS est "
                                 "demarre et ecoute sur ce port ; sinon, deploiement")
    else:
        verdict, cause, geste = verdict_depuis(statut, corps)
    sortie = {"success": verdict in PASSANTS, "url": a.url,
              "url_par_defaut": a.url == URL_DEFAUT, "verdict": verdict,
              "statut_http": statut, "cause": cause, "geste": geste,
              "extrait": " ".join(corps.split())[:300]}
    print(json.dumps(sortie, ensure_ascii=False, indent=2))
    return 0 if verdict in PASSANTS else 1


if __name__ == "__main__":
    sys.exit(main())
