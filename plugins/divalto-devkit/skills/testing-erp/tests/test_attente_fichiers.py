#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Attendre un fichier produit par l'ERP : existence ET deverrouillage (#913).

Le retour terrain : pour valider au plus tot le format de CSV produits par un traitement
de l'ERP, la lecture du fichier en cours d'ecriture echouait (`PermissionError: [Errno
13]`). Le programme DIVA ouvrait le fichier par `WinCreateFile(..., GENERIC_WRITE, 0,
...)` : le troisieme parametre est le mode de PARTAGE, et `0` interdit a tout autre
processus de l'ouvrir tant qu'il n'est pas ferme. Et **compter les fichiers ne suffit
pas** : le dernier existe deja alors qu'il est encore verrouille.

Ces cas reproduisent le verrou HORS ligne, avec l'appel Windows que le retour cite :
`CreateFileW` en mode de partage 0, tenu par le processus du test pendant que le script
d'attente tourne dans un AUTRE processus -- la situation du collaborateur.

Hors Windows, les cas qui posent le verrou sont sautes (le verrou de partage est une
semantique Windows) ; les autres tournent partout.

Lancer :
    py testing-erp/tests/test_attente_fichiers.py
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
SCRIPT = os.path.join(SKILL, "scripts", "attendre_fichiers.py")
SKILL_MD = os.path.join(SKILL, "SKILL.md")
WINDOWS = os.name == "nt"

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


class VerrouExclusif:
    """Un fichier ouvert comme le fait le programme DIVA du retour terrain :
    CreateFileW(chemin, GENERIC_WRITE, 0 /* aucun partage */, NULL, CREATE_ALWAYS, ...)."""

    def __init__(self, chemin, contenu=b"a;b;c\r\n"):
        import ctypes
        from ctypes import wintypes
        self._k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._k32.CreateFileW.restype = wintypes.HANDLE
        self._k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                          wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD,
                                          wintypes.HANDLE]
        self._k32.WriteFile.argtypes = [wintypes.HANDLE, wintypes.LPCVOID, wintypes.DWORD,
                                        ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
        self._k32.CloseHandle.argtypes = [wintypes.HANDLE]
        GENERIC_WRITE, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL = 0x40000000, 2, 0x80
        self.h = self._k32.CreateFileW(chemin, GENERIC_WRITE, 0, None, CREATE_ALWAYS,
                                       FILE_ATTRIBUTE_NORMAL, None)
        if self.h in (None, wintypes.HANDLE(-1).value):
            raise OSError(ctypes.get_last_error(), "CreateFileW a echoue")
        ecrits = wintypes.DWORD(0)
        self._k32.WriteFile(self.h, contenu, len(contenu), ctypes.byref(ecrits), None)

    def liberer(self):
        if self.h:
            self._k32.CloseHandle(self.h)
            self.h = None


TMP = tempfile.mkdtemp(prefix="attente_erp_")


def lancer(*args):
    r = subprocess.run([sys.executable, SCRIPT] + list(args), capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    try:
        js = json.loads(out[out.index("{"):]) if "{" in out else None
    except Exception:
        js = None
    return r.returncode, js, r.stderr.decode("utf-8", "replace")


def chemin(nom):
    return os.path.join(TMP, nom)


@cas("1. temoin : un fichier tenu en mode de partage 0 est illisible par un autre processus")
def cas1():
    if not WINDOWS:
        return "saute (verrou de partage Windows)"
    p = chemin("temoin.csv")
    v = VerrouExclusif(p)
    try:
        r = subprocess.run([sys.executable, "-c",
                            "import sys; open(sys.argv[1], 'rb').read(1)", p],
                           capture_output=True)
        err = r.stderr.decode("utf-8", "replace")
        assert r.returncode != 0 and "PermissionError" in err and "Errno 13" in err, \
            "la lecture aurait du echouer comme chez le partenaire : %s" % err[-200:]
        assert os.path.exists(p), "le fichier doit EXISTER pendant qu'il est verrouille"
    finally:
        v.liberer()


@cas("2. fichier absent : delai depasse, dit comme manquant, exit 1")
def cas2():
    p = chemin("absent.csv")
    code, js, err = lancer("--fichier", p, "--delai", "1", "--intervalle", "0.2")
    assert code == 1 and js and js.get("success") is False, "code=%s %s" % (code, str(js)[:200])
    assert js.get("manquants") == [p] and js.get("verrouilles") == [], str(js)[:200]


@cas("3. fichier present et libre : pret tout de suite, taille mesuree")
def cas3():
    p = chemin("libre.csv")
    with open(p, "wb") as f:
        f.write(b"a;b\r\n1;2\r\n")
    code, js, err = lancer("--fichier", p, "--delai", "5", "--intervalle", "0.2")
    assert code == 0 and js and js.get("success") is True, "code=%s %s" % (code, str(js)[:200])
    assert js["fichiers"][0]["octets"] == 10 and js.get("attente_s", 99) < 2, str(js)[:200]


@cas("4. fichier PRESENT mais verrouille : pas pret -- l'existence ne suffit pas")
def cas4():
    if not WINDOWS:
        return "saute (verrou de partage Windows)"
    p = chemin("verrouille.csv")
    v = VerrouExclusif(p)
    try:
        code, js, err = lancer("--fichier", p, "--delai", "1", "--intervalle", "0.2")
        assert os.path.exists(p), "temoin : le fichier existe bien"
        assert code == 1 and js and js.get("success") is False, \
            "code=%s %s" % (code, str(js)[:200])
        assert js.get("verrouilles") == [p] and js.get("manquants") == [], str(js)[:200]
        f = js["fichiers"][0]
        assert f["existe"] is True and f["deverrouille"] is False, f
    finally:
        v.liberer()


@cas("5. verrou relache pendant l'attente : le script le voit et rend la main")
def cas5():
    if not WINDOWS:
        return "saute (verrou de partage Windows)"
    p = chemin("relache.csv")
    v = VerrouExclusif(p)
    minuteur = threading.Timer(1.5, v.liberer)
    minuteur.start()
    try:
        debut = time.time()
        code, js, err = lancer("--fichier", p, "--delai", "20", "--intervalle", "0.2")
        duree = time.time() - debut
    finally:
        minuteur.cancel()
        v.liberer()
    assert code == 0 and js and js.get("success") is True, "code=%s %s" % (code, str(js)[:200])
    # Le minuteur part AVANT le lancement du processus : le compte du script demarre plus
    # tard, et d'autant plus tard que la machine est chargee. Exiger 1,5 s de son cote
    # faisait tomber ce cas au hasard -- mesure : 1,5 s de verrou pour 0,8 s comptees.
    # Ce qui est verifie ici, c'est qu'il a ATTENDU au lieu de rendre la main aussitot.
    assert js.get("attente_s", 0) >= 0.4 and duree < 15, "attente=%s duree=%.1f" % (
        js.get("attente_s"), duree)


@cas("6. mode dossier : N fichiers attendus, TOUS presents et TOUS deverrouilles")
def cas6():
    d = os.path.join(TMP, "sortie")
    os.makedirs(d)
    with open(os.path.join(d, "liste_1.csv"), "wb") as f:
        f.write(b"x\r\n")
    code, js, err = lancer("--dossier", d, "--motif", "liste_*.csv", "--nombre", "2",
                           "--delai", "1", "--intervalle", "0.2")
    assert code == 1 and js and js.get("success") is False, "1 sur 2 : %s" % str(js)[:200]
    assert js.get("trouves") == 1, str(js)[:200]
    if not WINDOWS:
        return "partie verrou sautee"
    v = VerrouExclusif(os.path.join(d, "liste_2.csv"))
    try:
        code, js, err = lancer("--dossier", d, "--motif", "liste_*.csv", "--nombre", "2",
                               "--delai", "1", "--intervalle", "0.2")
        assert code == 1 and js and js.get("success") is False \
            and js.get("trouves") == 2 and len(js.get("verrouilles") or []) == 1, \
            "2 presents dont 1 verrouille : %s" % str(js)[:240]
    finally:
        v.liberer()
    code, js, err = lancer("--dossier", d, "--motif", "liste_*.csv", "--nombre", "2",
                           "--delai", "5", "--intervalle", "0.2")
    assert code == 0 and js and js.get("success") is True, str(js)[:200]


@cas("7. la procedure de test le dit : existence ET deverrouillage, et le script est nomme")
def cas7():
    page = io.open(SKILL_MD, encoding="utf-8").read()
    # Ancre sur le TITRE de section : le meme libelle figure aussi dans le sommaire, et
    # une recherche de la premiere occurrence lirait le sommaire au lieu de la section.
    m = re.search(r"\n## \d+\. Fichier produit par l'ERP", page)
    assert m, "section absente de SKILL.md"
    debut = m.start() + 1
    fin = page.find("\n## ", debut)
    section = re.sub(r"\s+", " ", page[debut:fin if fin > 0 else len(page)])
    assert "scripts/attendre_fichiers.py" in section, "le script n'est pas nomme"
    # Phrase affirmative COMPLETE : une negation (« inutile d'attendre sur existence et
    # deverrouillage ») garderait les mots-cles, pas la consigne. L'ancre porte donc de
    # « avant toute lecture » jusqu'a l'objet de l'attente.
    assert "avant toute lecture, attendre sur existence et deverrouillage de chaque " \
           "fichier attendu" in section.replace("**", "").lower(), \
        "les deux conditions ne sont pas dites comme une consigne"
    assert "compter les fichiers ne suffit pas" in section.lower(), \
        "le piege du dernier fichier (present mais verrouille) n'est pas dit"
    assert "non verifie" in section.lower(), \
        "la page doit dire ce qui n'a pas ete verifie (le programme DIVA lui-meme)"


def vieux_fichier(nom, age_s=3600, contenu=b"a;b;c\r\n"):
    """Un fichier ecrit par un traitement PRECEDENT : present, libre, mais ancien."""
    p = chemin(nom)
    with open(p, "wb") as f:
        f.write(contenu)
    t = time.time() - age_s
    os.utime(p, (t, t))
    return p


@cas("8. sans --depuis : l'age n'est pas regarde, et la sortie le DIT")
def cas8():
    p = vieux_fichier("precedent.csv")
    code, js, err = lancer("--fichier", p, "--delai", "1", "--intervalle", "0.2")
    assert code == 0 and js and js.get("success") is True, \
        "sans --depuis le script reste permissif : %s" % str(js)[:200]
    fr = js.get("fraicheur") or {}
    assert fr.get("exigee") is False and fr.get("depuis") is None, fr
    assert "traitement PRECEDENT" in (fr.get("non_verifie") or ""), \
        "la sortie ne dit pas que la date n'est pas regardee : %s" % fr
    assert js.get("perimes") == [] and (js["fichiers"][0]["frais"] is None), str(js)[:300]
    assert js["fichiers"][0]["mtime"], "la date mesuree n'est pas rendue"


@cas("9. --depuis maintenant : un fichier d'un traitement precedent n'est PAS pret")
def cas9():
    p = vieux_fichier("a_reecrire.csv")
    code, js, err = lancer("--fichier", p, "--depuis", "maintenant",
                           "--delai", "1", "--intervalle", "0.2")
    assert code == 1 and js and js.get("success") is False, \
        "un fichier anterieur au lancement doit bloquer : %s" % str(js)[:240]
    assert js.get("perimes") == [p] and js.get("manquants") == [] \
        and js.get("verrouilles") == [], str(js)[:300]
    assert js["fichiers"][0]["frais"] is False and js["fichiers"][0]["deverrouille"] is True, \
        "present et libre, mais trop ancien : %s" % str(js["fichiers"][0])[:200]
    assert "avant l'instant de reference" in err, err[:200]
    fr = js.get("fraicheur") or {}
    assert fr.get("exigee") is True and fr.get("depuis"), fr

    # reecrit PENDANT l'attente : il devient pret, sans changer de nom ni de taille
    def reecrire():
        with open(p, "wb") as f:
            f.write(b"a;b;c\r\n")
    minuteur = threading.Timer(1.0, reecrire)
    minuteur.start()
    try:
        code, js, err = lancer("--fichier", p, "--depuis", "maintenant",
                               "--delai", "15", "--intervalle", "0.2")
    finally:
        minuteur.cancel()
    assert code == 0 and js and js.get("success") is True and js.get("perimes") == [], \
        "reecrit apres le lancement : %s" % str(js)[:240]
    # Il a ATTENDU la reecriture au lieu d'accepter le fichier deja present (le minuteur
    # part a 1 s, le compte du script demarre apres le lancement du processus).
    assert js.get("attente_s", 0) >= 0.4, js.get("attente_s")


@cas("10. mode dossier avec --depuis : les fichiers du traitement precedent ne comptent pas")
def cas10():
    d = os.path.join(TMP, "sortie_depuis")
    os.makedirs(d)
    for nom in ("liste_1.csv", "liste_2.csv"):
        p = os.path.join(d, nom)
        with open(p, "wb") as f:
            f.write(b"x\r\n")
        t = time.time() - 7200
        os.utime(p, (t, t))
    # Instant de reference FIXE (l'horodatage du declenchement du traitement) : les
    # lancements suivants le rejouent a l'identique, contrairement a `maintenant`.
    t0 = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())
    base = ["--dossier", d, "--motif", "liste_*.csv", "--nombre", "2",
            "--depuis", t0, "--delai", "1", "--intervalle", "0.2"]
    code, js, err = lancer(*base)
    assert code == 1 and js and js.get("success") is False and js.get("trouves") == 0, \
        "deux fichiers anciens ne sont pas deux fichiers attendus : %s" % str(js)[:240]
    assert sorted(js.get("perimes") or []) == sorted(
        os.path.join(d, n) for n in ("liste_1.csv", "liste_2.csv")), str(js)[:300]
    # sans --depuis, les memes fichiers suffisent : c'est le defaut que --depuis corrige
    code, js, err = lancer("--dossier", d, "--motif", "liste_*.csv", "--nombre", "2",
                           "--delai", "1", "--intervalle", "0.2")
    assert code == 0 and js.get("trouves") == 2, "temoin : %s" % str(js)[:200]
    # un seul fichier frais : toujours pas les deux attendus
    with open(os.path.join(d, "liste_1.csv"), "wb") as f:
        f.write(b"y\r\n")
    code, js, err = lancer(*base)
    assert code == 1 and js.get("trouves") == 1, "1 frais sur 2 : %s" % str(js)[:240]
    with open(os.path.join(d, "liste_2.csv"), "wb") as f:
        f.write(b"z\r\n")
    code, js, err = lancer(*base)
    assert code == 0 and js.get("success") is True and js.get("trouves") == 2, str(js)[:240]


@cas("11. --depuis accepte un horodatage, et refuse ce qui n'en est pas un (exit 2)")
def cas11():
    p = vieux_fichier("horodate.csv", age_s=3600)
    avant = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - 7200))
    code, js, err = lancer("--fichier", p, "--depuis", avant,
                           "--delai", "1", "--intervalle", "0.2")
    assert code == 0 and js and js.get("success") is True, \
        "ecrit apres l'instant donne : %s" % str(js)[:240]
    assert (js.get("fraicheur") or {}).get("depuis", "")[:10] == avant[:10], js.get("fraicheur")
    apres = time.strftime("%Y-%m-%dT%H:%M", time.localtime(time.time() + 3600))
    code, js, err = lancer("--fichier", p, "--depuis", apres,
                           "--delai", "1", "--intervalle", "0.2")
    assert code == 1 and js.get("perimes") == [p], "ecrit avant : %s" % str(js)[:240]
    code, js, err = lancer("--fichier", p, "--depuis", "hier", "--delai", "1")
    assert code == 2 and "--depuis" in err, "code=%s err=%s" % (code, err[:200])


@cas("12. la page dit la limite : sans instant de reference, un ancien fichier passe")
def cas12():
    page = io.open(SKILL_MD, encoding="utf-8").read()
    m = re.search(r"\n## \d+\. Fichier produit par l'ERP", page)
    assert m, "section absente de SKILL.md"
    debut = m.start() + 1
    fin = page.find("\n## ", debut)
    section = re.sub(r"\s+", " ", page[debut:fin if fin > 0 else len(page)]).replace("**", "")
    assert "--depuis" in section, "l'option n'est pas dans la procedure"
    # Phrase affirmative complete : une negation ne peut pas la garder telle quelle.
    assert "un fichier laisse par un traitement precedent est declare pret" in section.lower(), \
        "la page ne dit pas ce qui se passe SANS instant de reference"
    assert "horloge" in section.lower(), \
        "la limite de l'horodatage (horloge du partage reseau) n'est pas dite"


@cas("13. mode dossier : un SOUS-DOSSIER dont le nom correspond au motif n'est pas un fichier")
def cas13():
    d = os.path.join(TMP, "sortie_rep")
    os.makedirs(os.path.join(d, "liste_rep.csv"))
    with open(os.path.join(d, "liste_1.csv"), "wb") as f:
        f.write(b"x\r\n")
    for depuis in ([], ["--depuis", "2020-01-01T00:00"]):
        code, js, err = lancer("--dossier", d, "--motif", "liste_*.csv", "--nombre", "2",
                               "--delai", "0", *depuis)
        assert code == 1 and js and js.get("success") is False and js.get("trouves") == 1, \
            "un fichier et un dossier ne sont pas deux fichiers (%s) : %s" % (depuis, str(js)[:240])
        assert all(not e["chemin"].endswith("liste_rep.csv") for e in js["fichiers"]), \
            "le sous-dossier est liste parmi les fichiers : %s" % str(js["fichiers"])[:240]


@cas("13b. mode dossier : un fichier DISPARU entre la liste et la mesure ne compte pas")
def cas13b():
    # La course ne se provoque pas de facon fiable : la liste est simulee (un nom qui n'existe
    # plus), et c'est `mesurer` elle-meme qui est appelee.
    import importlib.util
    spec = importlib.util.spec_from_file_location("attendre_fichiers", SCRIPT)
    af = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(af)

    class Args:
        dossier, motif, nombre, fichier = TMP, "*", 1, []

    vrai_glob = af.glob.glob
    af.glob.glob = lambda motif: [os.path.join(TMP, "disparu_entre_temps.csv")]
    try:
        etats, manquants, verrouilles, perimes, trouves = af.mesurer(Args(), depuis=None)
    finally:
        af.glob.glob = vrai_glob
    assert trouves == 0 and manquants, \
        "un fichier qui n'existe plus est compte comme pret : trouves=%s" % trouves


@cas("14. mode dossier : un fichier PERIME ne bloque pas, il ne compte pas -- et la page le dit")
def cas14():
    d = os.path.join(TMP, "sortie_melange")
    os.makedirs(d)
    ancien = os.path.join(d, "liste_0.csv")
    with open(ancien, "wb") as f:
        f.write(b"x\r\n")
    t = time.time() - 7200
    os.utime(ancien, (t, t))
    for nom in ("liste_1.csv", "liste_2.csv"):
        with open(os.path.join(d, nom), "wb") as f:
            f.write(b"y\r\n")
    t0 = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - 600))
    code, js, err = lancer("--dossier", d, "--motif", "liste_*.csv", "--nombre", "2",
                           "--depuis", t0, "--delai", "0")
    assert code == 0 and js and js.get("success") is True and js.get("trouves") == 2, \
        "deux fichiers frais suffisent, l'ancien ne bloque pas : %s" % str(js)[:240]
    assert js.get("perimes") == [ancien], "l'ancien est rendu dans perimes : %s" % js.get("perimes")
    page = io.open(SKILL_MD, encoding="utf-8").read()
    plat = re.sub(r"\s+", " ", page).replace("**", "")
    assert "en mode `--dossier` ils ne bloquent pas, ils ne comptent simplement pas dans " \
           "`trouves`" in plat, "la page ne dit plus ce que fait un fichier perime en mode dossier"


@cas("15. l'eval exige --depuis et la lecture des fichiers perimes")
def cas15():
    evals = json.loads(io.open(os.path.join(os.path.dirname(SKILL_MD), "evals.json"),
                               encoding="utf-8").read())
    lignes = [e for e in evals["scenarios"] if e.get("name") == "fichier-produit-par-l-erp"]
    assert len(lignes) == 1, "eval fichier-produit-par-l-erp absente"
    actions = " ".join(lignes[0]["expected"]["actions"])
    assert "Donner --depuis" in actions, "l'eval n'exige plus --depuis : %s" % actions[:200]
    assert "perimes" in actions, "l'eval ne fait plus rapporter les fichiers perimes"


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass
    echecs = []
    try:
        for titre, fn in CAS:
            try:
                note = fn()
                print("  OK   %s%s" % (titre, ("  (%s)" % note) if note else ""))
            except AssertionError as e:
                echecs.append(titre)
                print("  ECHEC %s" % titre)
                print("         %s" % str(e)[:300])
            except Exception as e:
                echecs.append(titre)
                print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:300]))
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
