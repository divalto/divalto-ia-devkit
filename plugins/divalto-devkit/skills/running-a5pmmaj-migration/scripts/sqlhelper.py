#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Requetes SQL Server sans dependance Python : PowerShell + System.Data.SqlClient (authentification
Windows). `sqlcmd` ne resout pas toujours une instance nommee depuis un poste ; SqlClient y arrive.

    from sqlhelper import run_sql, fingerprint
    rows = run_sql(server, base, "SELECT name FROM sys.tables")[0]

`run_sql` renvoie une liste de tables (une par jeu de resultats), chaque table etant une liste de
dict colonne -> valeur. Une instruction sans resultat (ALTER, BACKUP) renvoie [].
`fingerprint` calcule l'empreinte du schema (INFORMATION_SCHEMA.COLUMNS) : elle sert a verifier
qu'une base est bien revenue a son etat de depart avant une relance.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile

PS_RUNNER = r'''
$ErrorActionPreference = "Stop"
$cs = [IO.File]::ReadAllText($args[0])
$sql = [IO.File]::ReadAllText($args[1], [Text.Encoding]::UTF8)
$cn = New-Object System.Data.SqlClient.SqlConnection $cs
$cn.Open()
$cmd = $cn.CreateCommand()
$cmd.CommandText = $sql
$cmd.CommandTimeout = [int]$args[2]
$da = New-Object System.Data.SqlClient.SqlDataAdapter $cmd
$ds = New-Object System.Data.DataSet
[void]$da.Fill($ds)
$cn.Close()
$out = New-Object System.Collections.ArrayList
foreach ($t in $ds.Tables) {
  $rows = New-Object System.Collections.ArrayList
  foreach ($r in $t.Rows) {
    $h = [ordered]@{}
    foreach ($c in $t.Columns) { $v = $r[$c]; if ($v -is [DBNull]) { $v = $null } elseif ($v -is [DateTime]) { $v = $v.ToString("s") }; $h[$c.ColumnName] = $v }
    [void]$rows.Add($h)
  }
  [void]$out.Add($rows)
}
ConvertTo-Json -InputObject $out -Depth 6 -Compress
'''


def conn_string(server, base):
    return "Data Source=%s;Database=%s;Trusted_Connection=Yes;Connect Timeout=20" % (server, base)


def run_sql(server, base, sql, timeout=120):
    """Execute `sql` et renvoie [[row, ...], ...]. Leve RuntimeError avec le message SQL en cas d'echec."""
    tmp = tempfile.mkdtemp(prefix="sqlhelper_")
    ps1 = os.path.join(tmp, "run.ps1"); csf = os.path.join(tmp, "cs.txt"); sqf = os.path.join(tmp, "q.sql")
    try:
        open(ps1, "w", encoding="ascii").write(PS_RUNNER)
        open(csf, "w", encoding="utf-8").write(conn_string(server, base))
        open(sqf, "w", encoding="utf-8").write(sql)
        p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                            "-File", ps1, csf, sqf, str(timeout)], capture_output=True, text=True, timeout=timeout + 60)
        if p.returncode != 0:
            raise RuntimeError("SQL KO (%s/%s) : %s" % (server, base, (p.stderr or p.stdout).strip()[:800]))
        out = p.stdout.strip()
        if not out:
            return []
        data = json.loads(out)
        # ConvertTo-Json aplatit une liste a un element : normaliser en liste de tables
        if isinstance(data, dict):
            data = [[data]]
        elif data and isinstance(data[0], dict):
            data = [data]
        return [t if isinstance(t, list) else [t] for t in data]
    finally:
        for f in (ps1, csf, sqf):
            try:
                os.remove(f)
            except OSError:
                pass
        try:
            os.rmdir(tmp)
        except OSError:
            pass


def run_one(server, base, sql, timeout=120):
    tables = run_sql(server, base, sql, timeout)
    return tables[0] if tables else []


FINGERPRINT_SQL = ("SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH "
                   "FROM INFORMATION_SCHEMA.COLUMNS ORDER BY TABLE_NAME, COLUMN_NAME")


def fingerprint_from_rows(rows):
    """Empreinte deterministe du schema a partir des lignes INFORMATION_SCHEMA.COLUMNS."""
    lines = sorted("%s|%s|%s|%s" % (r.get("TABLE_NAME"), r.get("COLUMN_NAME"), r.get("DATA_TYPE"),
                                    r.get("CHARACTER_MAXIMUM_LENGTH")) for r in rows)
    h = hashlib.sha1("\n".join(lines).encode("utf-8")).hexdigest()
    return {"nb_tables": len(set(r.get("TABLE_NAME") for r in rows)), "nb_colonnes": len(rows), "empreinte": h}


def fingerprint(server, base):
    return fingerprint_from_rows(run_one(server, base, FINGERPRINT_SQL, timeout=300))


def database_state(server, base):
    sql = ("SELECT d.name, d.state_desc, d.user_access_desc, d.recovery_model_desc, d.compatibility_level, "
           "SUSER_SNAME(d.owner_sid) AS owner_login, d.collation_name, "
           "(SELECT SUM(size)*8/1024 FROM sys.master_files WHERE database_id = d.database_id AND type = 0) AS data_mo, "
           "(SELECT SUM(size)*8/1024 FROM sys.master_files WHERE database_id = d.database_id AND type = 1) AS log_mo "
           "FROM sys.databases d WHERE d.name = '%s'" % base.replace("'", "''"))
    rows = run_one(server, "master", sql)
    return rows[0] if rows else None


def sessions(server, base):
    sql = ("SELECT session_id, login_name, host_name, program_name, status, login_time FROM sys.dm_exec_sessions "
           "WHERE database_id = DB_ID('%s') AND session_id <> @@SPID" % base.replace("'", "''"))
    return run_one(server, "master", sql)


def free_space(server, base):
    sql = ("SELECT DISTINCT vs.volume_mount_point, vs.total_bytes/1024/1024/1024 AS total_go, "
           "vs.available_bytes/1024/1024/1024 AS libre_go FROM sys.master_files mf "
           "CROSS APPLY sys.dm_os_volume_stats(mf.database_id, mf.file_id) vs "
           "WHERE mf.database_id = DB_ID('%s')" % base.replace("'", "''"))
    return run_one(server, "master", sql)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # JSON accentue lu en UTF-8 par l'appelant
    import argparse
    ap = argparse.ArgumentParser(description="Execute une requete SQL (SqlClient via PowerShell) et affiche le JSON")
    ap.add_argument("--server", required=True); ap.add_argument("--base", required=True)
    ap.add_argument("--sql", required=True); ap.add_argument("--timeout", type=int, default=120)
    a = ap.parse_args()
    print(json.dumps(run_sql(a.server, a.base, a.sql, a.timeout), ensure_ascii=False, indent=2))
