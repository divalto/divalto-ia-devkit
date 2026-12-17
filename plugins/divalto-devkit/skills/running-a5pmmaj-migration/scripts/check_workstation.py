#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Controles du poste avant A5PMMAJ (points de controle de la procedure de migration), tous par commande,
sans ouvrir d'ecran : mode de recuperation, DSN ODBC 32 et 64 bits, base declaree dans Harmony
(`xlib.txt`), chaine CONNECT du FHSQL (audit XPSQL deja fait), option REST, sessions SQL, espace disque.
Avec `--prelaunch` : alimentation secteur, carte reseau active, processus Divalto, fichier
`a5pmmaj_sql.txt` parasite. Avec `--post` : bilan de la base migree.

Le script ne modifie rien : il dit ce qui manque et quelle commande le corrige (sous checkpoint).

    py check_workstation.py --server <SERVEUR\\INSTANCE> --base <BASE> --fhsql-dir C:\\divalto\\<BASE> [--dsn IMPLTMP]
        [--prelaunch --install-dir <copie de travail>\\erpdivalto --migration-dir <migration>] [--post] [--json]
Codes retour : 0 tout OK, 1 au moins un KO, 2 erreur d'execution.
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sqlhelper  # noqa: E402

STRUCT_BFSQL = os.path.join(os.path.dirname(HERE), "reference", "structures", "structure_fhsql_bfsql.json")


def check_xlib(text, base):
    """La base est declaree dans Parametrage > Serveurs si une ligne de xlib.txt la cite."""
    b = base.lower()
    return any(b in l.lower() for l in text.splitlines())


def parse_connect(texte):
    """Chaine ODBC 'DSN=X;DATABASE=Y;...' -> dict cle majuscule -> valeur (sans secret : on ne renvoie que DSN/DATABASE/SERVER)."""
    out = {}
    for part in (texte or "").split(";"):
        k, _, v = part.partition("=")
        if k.strip().upper() in ("DSN", "DATABASE", "SERVER", "TRUSTED_CONNECTION", "DRIVER"):
            out[k.strip().upper()] = v.strip()
    return out


def read_dsn(name):
    """DSN utilisateur et systeme, vues 64 et 32 bits : liste de (portee, plateforme, valeurs)."""
    import winreg
    found = []
    for hive, portee in ((winreg.HKEY_CURRENT_USER, "utilisateur"), (winreg.HKEY_LOCAL_MACHINE, "systeme")):
        for flag, plat in ((winreg.KEY_WOW64_64KEY, "64 bits"), (winreg.KEY_WOW64_32KEY, "32 bits")):
            try:
                k = winreg.OpenKey(hive, r"Software\ODBC\ODBC.INI\%s" % name, 0, winreg.KEY_READ | flag)
            except OSError:
                continue
            vals = {}
            try:
                i = 0
                while True:
                    n, v, _ = winreg.EnumValue(k, i); vals[n] = v; i += 1
            except OSError:
                pass
            winreg.CloseKey(k)
            found.append((portee, plat, vals))
    return found


def read_norunrest():
    import winreg
    try:
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Divalto\divalto.ini\xpsqlsynchro")
        v, _ = winreg.QueryValueEx(k, "NoRunREST"); winreg.CloseKey(k)
        return str(v)
    except OSError:
        return None


def read_connect(fhsql_dir):
    ri = os.path.join(os.path.dirname(os.path.abspath(__file__)), "read_isam.py")   # copie embarquee
    if not os.path.isfile(ri):
        return None, "read_isam.py introuvable a cote du script (copie embarquee manquante)"
    dhfi = os.path.join(os.path.abspath(fhsql_dir), "fhsql.dhfi")
    p = subprocess.run([sys.executable, "-I", ri, "--file", dhfi, "--structure", STRUCT_BFSQL, "--key", "C",
                        "--filter", "Ce=B", "--fields", "Param,Texte", "--max", "50"], capture_output=True, text=True)
    if not p.stdout.strip():
        return None, (p.stderr or "lecture vide").strip()[:200]
    for r in json.loads(p.stdout).get("records", []):
        if (r.get("Param") or "").strip().upper() == "CONNECT":
            return parse_connect(r.get("Texte")), None
    return None, "enregistrement CONNECT absent"


def powershell(cmd):
    p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True, text=True)
    return p.stdout.strip()


def add(results, nom, ok, detail, correctif=None, level=None):
    results.append({"controle": nom, "statut": level or ("OK" if ok else "KO"), "detail": detail, "correctif": correctif})


def main(argv=None):
    ap = argparse.ArgumentParser(description="Controles du poste avant / apres A5PMMAJ")
    ap.add_argument("--server", required=True); ap.add_argument("--base", required=True)
    ap.add_argument("--fhsql-dir", required=True); ap.add_argument("--dsn", default=None, help="nom du DSN attendu (defaut : nom de la base)")
    ap.add_argument("--sys-dir", default=r"C:\divalto\sys")
    ap.add_argument("--prelaunch", action="store_true"); ap.add_argument("--post", action="store_true")
    ap.add_argument("--install-dir", default=None, help="copie de travail ...\\erpdivalto (recherche d'un a5pmmaj_sql.txt)")
    ap.add_argument("--migration-dir", default=None, help="pour comparer l'empreinte avec etat_depart.json (--post ou --prelaunch)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    R = []

    # SQL : etat de la base, recuperation, sessions, espace
    try:
        st = sqlhelper.database_state(a.server, a.base)
        if not st:
            add(R, "base", False, "%s absente de l'instance %s" % (a.base, a.server))
        else:
            add(R, "base en ligne", st["state_desc"] == "ONLINE", "%s, acces %s, compatibilite %s, donnees %s Mo, journal %s Mo" % (
                st["state_desc"], st["user_access_desc"], st["compatibility_level"], st["data_mo"], st["log_mo"]))
            add(R, "mode de recuperation SIMPLE", st["recovery_model_desc"] == "SIMPLE", st["recovery_model_desc"],
                "ALTER DATABASE [%s] SET RECOVERY SIMPLE" % a.base)
        ses = sqlhelper.sessions(a.server, a.base)
        add(R, "aucune session SQL sur la base", not ses, "%d session(s) : %s" % (len(ses), ", ".join(
            "%s/%s" % (s.get("login_name"), s.get("program_name")) for s in ses)) if ses else "aucune")
        for v in sqlhelper.free_space(a.server, a.base):
            add(R, "espace libre volume %s" % v["volume_mount_point"], float(v["libre_go"] or 0) >= 3 * float(st["data_mo"] or 0) / 1024 if st else True,
                "%s Go libres sur %s" % (v["libre_go"], v["total_go"]), level=None)
    except RuntimeError as e:
        add(R, "connexion SQL", False, str(e)[:300])

    # ODBC
    dsn = a.dsn or a.base
    found = read_dsn(dsn)
    plats = {}
    for portee, plat, vals in found:
        db = (vals.get("Database") or "").lower(); srv = vals.get("Server") or ""
        plats[plat] = "%s : serveur %s, base %s, pilote %s" % (portee, srv, vals.get("Database"), vals.get("Driver"))
        add(R, "DSN %s %s pointe sur la base" % (dsn, plat), db == a.base.lower(), plats[plat],
            None if db == a.base.lower() else "corriger la base du DSN (Administrateur ODBC %s)" % plat)
    for plat, platform in (("64 bits", "64-bit"), ("32 bits", "32-bit")):
        if plat not in plats:
            add(R, "DSN %s %s" % (dsn, plat), False, "absent (utilisateur et systeme)",
                'Add-OdbcDsn -Name %s -DsnType System -Platform %s -DriverName "ODBC Driver 17 for SQL Server" -SetPropertyValue @("Server=%s", "Database=%s", "Trusted_Connection=Yes")' % (dsn, platform, a.server, a.base))

    # Harmony
    xlib = os.path.join(a.sys_dir, "xlib.txt")
    try:
        add(R, "base declaree dans Harmony (xlib.txt)", check_xlib(open(xlib, encoding="cp1252", errors="replace").read(), a.base),
            xlib, "Parametrage > Serveurs : ajouter la base (ecran, pas de pilotage connu)")
    except OSError:
        add(R, "xlib.txt", False, "illisible : %s" % xlib)
    conn, err = read_connect(a.fhsql_dir)
    if conn is None:
        add(R, "chaine CONNECT du FHSQL", False, err, "XPSQL : Audit par fichier avec choix de la source ODBC", level="WARN")
    else:
        ok = (conn.get("DATABASE", "").lower() == a.base.lower()) and (conn.get("DSN", "").lower() == dsn.lower() or not conn.get("DSN"))
        add(R, "chaine CONNECT du FHSQL (DSN et base)", ok, "DSN=%s DATABASE=%s" % (conn.get("DSN"), conn.get("DATABASE")),
            None if ok else "XPSQL : Audit par fichier en choisissant le DSN %s" % dsn)
    rest = read_norunrest()
    if rest is None:
        # un Python installe par le gestionnaire du Store (AppData\Local\Python) voit un registre HKCU
        # virtualise : la cle peut exister sans etre visible d'ici. On ne conclut pas, on fait verifier.
        add(R, "option REST desactivee apres synchro (NoRunREST)", False, "non lisible depuis ce Python (registre virtualise ?)",
            r'verifier dans PowerShell : reg query "HKCU\Software\Divalto\divalto.ini\xpsqlsynchro" /v NoRunREST ; sinon reg add ... /v NoRunREST /t REG_SZ /d 1 /f', level="WARN")
    else:
        add(R, "option REST desactivee apres synchro (NoRunREST)", rest == "1", "NoRunREST=%s" % rest,
            r'reg add "HKCU\Software\Divalto\divalto.ini\xpsqlsynchro" /v NoRunREST /t REG_SZ /d 1 /f')

    if a.prelaunch:
        bat = powershell("(Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue | Select-Object -First 1).BatteryStatus")
        if bat:
            add(R, "poste sur secteur", bat.strip() == "2", "BatteryStatus=%s (2 = secteur)" % bat.strip(), "brancher le portable : une coupure reseau pendant une synchro arrete la migration")
        net = powershell("(Get-NetAdapter | Where-Object Status -eq 'Up' | ForEach-Object { $_.Name + ' ' + $_.LinkSpeed }) -join ' ; '")
        add(R, "reseau filaire de preference", "ethernet" in net.lower(), net or "aucune carte active", "preferer une liaison filaire pour la duree de la migration", level=None if "ethernet" in net.lower() else "WARN")
        procs = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
        divalto = [l.split('","')[0].strip('"') for l in procs.splitlines() if l.lower().startswith(('"xwpf.exe', '"xrtdiva.exe', '"xwin7.exe'))]
        add(R, "aucun programme Divalto en cours", not divalto, ", ".join(divalto) or "aucun", "fermer Xwpf / xwin7 avant le lancement")
        dirs = [a.sys_dir, a.fhsql_dir] + ([a.install_dir] if a.install_dir else [])
        para = [os.path.join(d, "a5pmmaj_sql.txt") for d in dirs if os.path.isfile(os.path.join(d, "a5pmmaj_sql.txt"))]
        add(R, "aucun a5pmmaj_sql.txt dans les implicites", not para, ", ".join(para) or "aucun", "ce fichier prend le pas sur les variables MIGRATION_*")
        impl = os.path.join(a.sys_dir, "impltmp.txt")
        try:
            lines = [l.strip() for l in open(impl, encoding="cp1252", errors="replace") if l.strip()]
            add(R, "implicites de migration actifs", any(("//localhost/%s" % a.base).lower() == l.lower() for l in lines) and any("scripts_std" in l.lower() for l in lines),
                "%d lignes, base %s, scripts_std %s" % (len(lines), any(a.base.lower() in l.lower() for l in lines), any("scripts_std" in l.lower() for l in lines)),
                "py activate_implicites.py --migration-dir <migration> --activate")
        except OSError:
            add(R, "impltmp.txt", False, "illisible : %s" % impl)

    if a.post or (a.prelaunch and a.migration_dir):
        try:
            rows = sqlhelper.run_one(a.server, a.base, "SELECT COUNT(*) AS nb_tables, SUM(CASE WHEN name LIKE '%oldcolumns%' THEN 1 ELSE 0 END) AS nb_oldcolumns, SUM(CASE WHEN name LIKE '%[_]old' THEN 1 ELSE 0 END) AS nb_old FROM sys.tables")[0]
            add(R, "tables de la base", True, "%s tables, %s oldcolumns, %s _old (copies XPSQL a nettoyer apres migration)" % (rows["nb_tables"], rows["nb_oldcolumns"], rows["nb_old"]), level="INFO")
            if a.migration_dir and os.path.isfile(os.path.join(a.migration_dir, "etat_depart.json")):
                ref = json.load(open(os.path.join(a.migration_dir, "etat_depart.json"), encoding="utf-8"))
                fp = sqlhelper.fingerprint(a.server, a.base)
                same = fp["empreinte"] == ref["empreinte"]
                add(R, "schema identique a l'etat de depart", same, "%d tables / %d colonnes maintenant, %d / %d au depart" % (
                    fp["nb_tables"], fp["nb_colonnes"], ref["nb_tables"], ref["nb_colonnes"]),
                    None if same else "base deja modifiee : restaurer la sauvegarde de depart avant de (re)lancer", level=None if a.prelaunch else "INFO")
        except RuntimeError as e:
            add(R, "bilan SQL", False, str(e)[:300])

    if a.json:
        print(json.dumps(R, ensure_ascii=False, indent=2))
    else:
        for r in R:
            print("%-5s %s : %s" % (r["statut"], r["controle"], r["detail"]))
            if r["correctif"] and r["statut"] in ("KO", "WARN"):
                print("      -> %s" % r["correctif"])
    return 1 if any(r["statut"] == "KO" for r in R) else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # JSON accentue lu en UTF-8 par l'appelant
    sys.exit(main())
