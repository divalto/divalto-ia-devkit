#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dhsf_info.py compte les declarations du [diva] d'un masque quelle que soit leur casse.

« Tous les caracteres en minuscule sont traduits en caracteres majuscules par le compilateur » (Manuel de
reference Diva, « Alphabet »). Les compteurs `modules_count`, `includes_count`, `procedures_count` et
`functions_count` ne lisaient que `Module`, `Include`, `Public Procedure` et `Public Function` ecrits dans
cette casse : dans les [diva] du standard X.13, 22 % des `Module`, 35 % des `Include` et 20 % des
`Public Procedure` sont ecrits autrement, et n'etaient pas comptes. Masque fabrique au nom neutre,
ISO-8859-1 + CRLF.

Lancer :
    py linting-diva-code/tests/test_dhsf_info_declarations.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
INFO = os.path.abspath(os.path.join(HERE, "..", "scripts", "dhsf_info.py"))

MASQUE = """;>xwin4obj 1.0 20260101000000
[masque]
 libelle="ZZ exemple"
[page]
 numero=1
 libelle="P"
 nb_lig=30
 nb_col=90
 ident_unique=1
[diva]
;Module "zzcommente.dhop"
Module "zza.dhop"
module 'zzb.dhop'
MODULE zzc.dhop ; commentaire
Include "zza.dhsp"
include 'zzb.dhsp'
INCLUDE\tzzc.dhsp
Public Procedure ZzUn
public procedure ZzDeux
PUBLIC PROCEDURE ZzTrois
Procedure ZzSansPublic
Public Function Int ZzF1
public function Int ZzF2
[/diva]
"""
ATTENDU = {"modules_count": 3, "includes_count": 3, "procedures_count": 3, "functions_count": 2}


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="dhsf_info_")
    try:
        p = os.path.join(tmp, "zzdiva.dhsf")
        with open(p, "wb") as f:
            f.write(MASQUE.replace("\n", "\r\n").encode("iso-8859-1"))
        r = subprocess.run([sys.executable, INFO, "--path", p], capture_output=True)
        js = json.loads(r.stdout.decode("utf-8")) if r.returncode == 0 else {}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    vu = {k: js.get(k) for k in ATTENDU}
    ok = vu == ATTENDU
    print(("  OK    " if ok else "  ECHEC ") + "Module / Include / Public Procedure / Public Function comptes en casse "
          "libre et sous toutes leurs formes ; une ligne commentee et une procedure sans Public ne comptent pas")
    if not ok:
        print("         attendu %s\n         lu      %s" % (ATTENDU, vu))
    print("")
    print("BILAN : tous les cas passent" if ok else "BILAN : 1 cas en echec")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
