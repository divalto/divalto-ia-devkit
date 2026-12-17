#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests du pre-controle du service web de `testing-erp` -- #927.

Le retour terrain : `http://localhost:8080/LCWeb` repondait une erreur ASP.NET
`allowDefinition=MachineToApplication` (repertoire virtuel non converti en application IIS).
Le skill ouvrait le navigateur directement ; le diagnostic n'arrivait qu'apres coup, et le lot
a ete clos sur la compilation et le lint. Le partenaire demandait un pre-controle avant le
workflow de connexion.

Les reponses du serveur sont FABRIQUEES par un serveur local (`127.0.0.1`, port libre), arrete
a la fin : aucun service reel n'est interroge. Le script est lance dans un autre processus,
comme le lance le collaborateur.

Ce que ces cas ne prouvent pas : le texte exact d'une page d'erreur IIS reelle (sa langue, et
le fait qu'ASP.NET masque le detail aux requetes distantes -- alors le verdict serait
`erreur_serveur`), ni ce que repond un client leger Web sain a un GET anonyme.

Lancer :
    py testing-erp/tests/test_service_web.py
"""
import http.server
import importlib.util
import io
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import threading
import urllib.error
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
SCRIPT = os.path.join(SKILL, "scripts", "verifier_service_web.py")
PAGE = os.path.join(SKILL, "SKILL.md")

PAGE_MTA = ("<html><body><h1>Server Error in '/LCWeb' Application.</h1>"
            "<h2>Configuration Error</h2><b>Parser Error Message: </b>It is an error to use a "
            "section registered as allowDefinition='MachineToApplication' beyond application "
            "level.  This error can be caused by a virtual directory not being configured as "
            "an application in IIS.</body></html>")

ROUTES = {
    "/mta": (500, {}, PAGE_MTA),
    "/redir": (302, {"Location": "/ok"}, ""),
    "/redir-mta": (302, {"Location": "/mta"}, ""),
    "/ok": (200, {}, "<html><title>Divalto infinity</title></html>"),
    "/ok-mot": (200, {}, "<html>Aide : l'erreur MachineToApplication vient du deploiement</html>"),
    "/absent": (404, {}, "Not Found"),
    "/auth": (401, {"WWW-Authenticate": "Negotiate"}, "Unauthorized"),
    "/interdit": (403, {}, "Forbidden"),
    "/indispo": (503, {}, "Service Unavailable"),
    "/boucle": (302, {"Location": "/boucle"}, ""),
    "/sans-adresse": (302, {}, ""),
    "/vers-ftp": (302, {"Location": "ftp://127.0.0.1/x"}, ""),
    "/latin": (500, {"charset": "iso-8859-1"}, "Erreur générale du serveur"),
}

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


class Faux(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        statut, entetes, corps = ROUTES.get(self.path, (404, {}, "Not Found"))
        entetes = dict(entetes)
        jeu = entetes.pop("charset", "utf-8")
        donnees = corps.encode(jeu)
        self.send_response(statut)
        for k, v in entetes.items():
            self.send_header(k, v)
        self.send_header("Content-Type", "text/html; charset=%s" % jeu)
        self.send_header("Content-Length", str(len(donnees)))
        self.end_headers()
        self.wfile.write(donnees)

    def log_message(self, *a):
        pass


def port_ferme():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def sans_proxy_env():
    env = {k: v for k, v in os.environ.items()
           if k.lower() not in ("http_proxy", "https_proxy", "no_proxy", "all_proxy")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def lancer(args, env=None):
    r = subprocess.run([sys.executable, "-B", SCRIPT] + args, capture_output=True,
                       env=env or sans_proxy_env(), timeout=60)
    sortie = r.stdout.decode("utf-8", "replace")
    try:
        return r.returncode, json.loads(sortie), r.stderr.decode("utf-8", "replace")
    except ValueError:
        return r.returncode, None, r.stderr.decode("utf-8", "replace")


SERVEUR = {}


def base():
    return "http://127.0.0.1:%d" % SERVEUR["port"]


def attendu(chemin, verdict, code):
    rc, j, err = lancer(["--url", base() + chemin])
    assert j is not None, "sortie non JSON (exit %s) : %s" % (rc, err[:300])
    assert j["verdict"] == verdict, "verdict %r, attendu %r" % (j["verdict"], verdict)
    assert rc == code, "exit %s, attendu %s" % (rc, code)
    assert j["success"] is (code == 0), "success=%r incoherent avec l'exit %s" % (j["success"], rc)
    return j


# --------------------------------------------------------------------- les cas

@cas("1. Le cas du partenaire : erreur MachineToApplication -> application_iis, exit 1")
def cas1():
    j = attendu("/mta", "application_iis", 1)
    assert "administrateur" in j["geste"], "le geste ne dit pas que c'est un geste a elevation"
    return "statut %s, geste : %s" % (j["statut_http"], j["geste"][:60])


@cas("2. Un service sain (302 puis 200) -> repond, exit 0 ; la redirection est bien suivie")
def cas2():
    j = attendu("/redir", "repond", 0)
    assert j["statut_http"] == 200, "statut final %s : la redirection n'a pas ete suivie" % j["statut_http"]
    # Une redirection vers la page d'erreur doit livrer l'erreur, pas le 302.
    attendu("/redir-mta", "application_iis", 1)
    return "statut final %s ; 302 vers l'erreur -> application_iis" % j["statut_http"]


@cas("3. Application absente (404) -> introuvable, exit 1, l'URL est a demander")
def cas3():
    j = attendu("/absent", "introuvable", 1)
    assert "demander" in j["geste"] and "--url" in j["geste"], \
        "le geste ne dit pas de demander l'URL au collaborateur"
    return "geste : %s" % j["geste"][:70]


@cas("4. Port ferme -> injoignable, exit 1")
def cas4():
    rc, j, err = lancer(["--url", "http://127.0.0.1:%d/LCWeb" % port_ferme(), "--delai", "3"])
    assert j and j["verdict"] == "injoignable" and rc == 1, "exit %s, %s" % (rc, j or err[:200])
    assert j["url_par_defaut"] is False
    return "cause : %s" % j["cause"][:70]


@cas("5. 401 -> authentification, exit 1 : demander ce que le navigateur affiche")
def cas5():
    # La documentation Harmony fait passer l'authentification Windows par le formulaire de
    # connexion de l'ERP, pas par un 401 : un 401 n'est pas prouve sain. Et il pourrait
    # masquer l'erreur MachineToApplication que le pre-controle doit voir.
    j = attendu("/auth", "authentification", 1)
    assert "ce que son navigateur affiche" in j["geste"], "le geste ne renvoie pas au collaborateur"
    return "geste : %s" % j["geste"][:70]


@cas("6. 403 -> refuse ; 503 -> erreur_serveur ; tous deux exit 1")
def cas6():
    attendu("/interdit", "refuse", 1)
    attendu("/indispo", "erreur_serveur", 1)
    return "deux verdicts distincts"


@cas("7. Sans proxy : un proxy d'environnement ne repond pas a la place du serveur")
def cas7():
    env = sans_proxy_env()
    env["HTTP_PROXY"] = "http://127.0.0.1:%d" % port_ferme()
    rc, j, err = lancer(["--url", base() + "/ok"], env=env)
    assert j and j["verdict"] == "repond" and rc == 0, \
        "le proxy d'environnement a ete utilise : exit %s, %s" % (rc, j or err[:200])
    return "proxy d'environnement ignore"


@cas("8. Une URL qui porte un identifiant est refusee (exit 2), une URL sans http aussi")
def cas8():
    rc, j, err = lancer(["--url", "http://nom:secret@127.0.0.1:%d/ok" % SERVEUR["port"]])
    # Le message est verifie : un code 2 seul serait aussi celui d'un script introuvable.
    assert rc == 2 and j is None and "aucun identifiant" in err, \
        "URL avec identifiant acceptee : exit %s, %s" % (rc, err[-200:])
    assert "secret" not in err, "le mot de passe est recopie dans le message d'erreur"
    rc, j, err = lancer(["--url", "localhost:8080/LCWeb"])
    assert rc == 2 and "http://" in err, "URL sans schema acceptee : exit %s, %s" % (rc, err[-200:])
    return "deux refus d'usage"


@cas("9. Sans --url, la sortie dit que l'adresse est celle par defaut")
def cas9():
    # Dans ce processus, en remplacant l'adresse par defaut par le faux serveur : le test
    # n'interroge jamais le vrai port 8080 du poste.
    spec = importlib.util.spec_from_file_location("verifier_service_web", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.URL_DEFAUT = base() + "/absent"
    tampon = io.StringIO()
    with redirect_stdout(tampon):
        rc = mod.main([])
    j = json.loads(tampon.getvalue())
    assert j["url_par_defaut"] is True and j["verdict"] == "introuvable" and rc == 1, j
    return "url_par_defaut: true sur l'adresse par defaut"


@cas("10. La procedure lance le pre-controle AVANT le navigateur, et dit quoi faire de l'exit 1")
def cas10():
    t = io.open(PAGE, encoding="utf-8").read()
    i = t.find("### Client web : le service repond-il ?")
    assert i > 0, "la sous-section du pre-controle est absente"
    j = t.index("\n## ", i)
    bloc = t[i:j]
    assert t.index("## 3. Connexion a l'ERP") > i, "le pre-controle vient apres la connexion"
    assert "verifier_service_web.py" in bloc, "le script n'est pas nomme dans la procedure"
    assert re.search(r"Exit 1 : \*\*ne pas ouvrir le navigateur\.\*\*", bloc), \
        "la procedure ne dit pas de s'arreter avant le navigateur sur exit 1"
    assert "url_par_defaut" in bloc and "demander l'URL" in bloc, \
        "la procedure ne dit pas de demander l'URL quand l'adresse par defaut ne repond pas"
    for verdict in ("authentification", "redirection", "certificat"):
        assert "`%s`" % verdict in bloc, "la procedure ne dit pas quoi faire du verdict %s" % verdict
    # La puce `authentification` ouvre le navigateur sur exit 1 : la regle de tete doit le dire,
    # et l'eval de connexion aussi, sinon un Claude conforme a la puce echoue a l'eval.
    assert re.search(r"ne pas ouvrir le navigateur\.\*\*[^\n]*\n?[^\n]*Seule\s+exception : `authentification`", bloc), \
        "la regle « ne pas ouvrir le navigateur » ne nomme pas son exception"
    evals = json.load(io.open(os.path.join(SKILL, "evals.json"), encoding="utf-8"))
    cnx = [s for s in evals["scenarios"] if s["name"] == "connexion-erp"][0]["expected"]["actions"]
    assert any("exit 0" in a and "authentification" in a for a in cnx), \
        "l'eval de connexion ignore l'exception du verdict authentification"
    # L'URL validee sert aussi au repli de la page de login, pas seulement a l'etape 1.
    debut = t.index("## 3. Connexion a l'ERP")
    etapes = re.findall(r"^\d+\. .*(?:\n   .*)*", t[debut:t.index("### Le formulaire", debut)], re.M)
    assert any("browser_navigate" in e and "URL que le pre-controle a validee" in e for e in etapes), \
        "l'etape 1 ne reprend pas l'URL validee"
    assert any("login/login.aspx" in e and "<URL validee>" in e for e in etapes), \
        "le repli vers la page de login reste fige sur l'adresse par defaut"
    return "pre-controle en section 1, avant la connexion"


@cas("11. Une redirection qui n'aboutit pas (boucle, sans adresse, vers ftp) -> redirection, exit 1")
def cas11():
    for chemin in ("/boucle", "/sans-adresse", "/vers-ftp"):
        attendu(chemin, "redirection", 1)
    return "trois redirections refusees"


@cas("12. https avec un certificat que le poste ne reconnait pas -> certificat, exit 1")
def cas12():
    # Sans fabriquer de certificat : l'ouverture rend l'erreur que rend urllib dans ce cas.
    spec = importlib.util.spec_from_file_location("verifier_service_web", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    class Ouvreur:
        def open(self, requete, timeout=None):
            raise urllib.error.URLError(ssl.SSLCertVerificationError(
                1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed"))

    origine = mod.urllib.request.build_opener
    mod.urllib.request.build_opener = lambda *a: Ouvreur()
    try:
        tampon = io.StringIO()
        with redirect_stdout(tampon):
            rc = mod.main(["--url", "https://127.0.0.1:1/LCWeb"])
    finally:
        mod.urllib.request.build_opener = origine
    j = json.loads(tampon.getvalue())
    assert j["verdict"] == "certificat" and rc == 1, "verdict %s, exit %s" % (j["verdict"], rc)
    assert "certificat" in j["cause"] and "aucune reponse" not in j["cause"], j["cause"]
    return "cause : %s" % j["cause"][:70]


@cas("13. Un delai nul, negatif ou infini est une erreur d'usage (exit 2), pas un verdict")
def cas13():
    for d in ("0", "-1", "inf"):
        rc, j, err = lancer(["--url", base() + "/ok", "--delai", d])
        assert rc == 2 and j is None and "positif" in err, "--delai %s : exit %s, %s" % (d, rc, err[-160:])
    return "trois refus d'usage"


@cas("14. L'extrait est decode dans le jeu de caracteres que declare le serveur")
def cas14():
    j = attendu("/latin", "erreur_serveur", 1)
    assert "générale" in j["extrait"], "extrait mal decode : %r" % j["extrait"]
    return "extrait : %s" % j["extrait"]


@cas("15. Le marqueur n'est lu que sur une erreur : une page saine qui le cite repond")
def cas15():
    attendu("/ok-mot", "repond", 0)
    return "200 qui cite MachineToApplication -> repond"


@cas("16. https sur un port qui parle http : la cause dit la negociation https, pas « aucune reponse »")
def cas16():
    rc, j, err = lancer(["--url", "https://127.0.0.1:%d/ok" % SERVEUR["port"]])
    assert j and j["verdict"] == "injoignable" and rc == 1, "exit %s, %s" % (rc, j or err[-200:])
    assert j["cause"].startswith("la negociation https a echoue"), "cause : %s" % j["cause"]
    # Une erreur TLS que urllib n'enveloppe pas (levee a la lecture de la reponse) aussi.
    spec = importlib.util.spec_from_file_location("verifier_service_web", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    brute = ssl.SSLError(1, "[SSL: TLSV13_ALERT_CERTIFICATE_REQUIRED] tlsv13 alert certificate required")
    brute.reason = "TLSV13_ALERT_CERTIFICATE_REQUIRED"

    class Ouvreur:
        def open(self, requete, timeout=None):
            raise brute

    origine = mod.urllib.request.build_opener
    mod.urllib.request.build_opener = lambda *a: Ouvreur()
    try:
        statut, corps, erreur, certificat = mod.interroger("https://127.0.0.1:1/LCWeb", 1)
        assert erreur.startswith("la negociation https a echoue") and "TLSV13" in erreur, erreur
        assert certificat is False, "une alerte TLS prise pour un certificat refuse"
        # Et un certificat refuse, leve tel quel, reste un certificat.
        brute = ssl.SSLCertVerificationError(1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed")
        brute.reason = "CERTIFICATE_VERIFY_FAILED"
        statut, corps, erreur, certificat = mod.interroger("https://127.0.0.1:1/LCWeb", 1)
        assert certificat is True, "certificat refuse non enveloppe : %s" % erreur
    finally:
        mod.urllib.request.build_opener = origine
    return "cause : %s" % j["cause"][:70]


# --------------------------------------------------------------------------

def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Faux)
    SERVEUR["port"] = serveur.server_address[1]
    fil = threading.Thread(target=serveur.serve_forever, daemon=True)
    fil.start()
    echecs = []
    try:
        for titre, fn in CAS:
            try:
                note = fn()
                print("  OK   %s" % titre)
                if note:
                    print("         -> %s" % note)
            except AssertionError as e:
                echecs.append(titre)
                print("  ECHEC %s" % titre)
                print("         %s" % str(e)[:400])
            except Exception as e:
                echecs.append(titre)
                print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:300]))
    finally:
        serveur.shutdown()
        serveur.server_close()
    print()
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        for t in echecs:
            print("  - %s" % t)
        sys.exit(1)
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))


if __name__ == "__main__":
    main()
