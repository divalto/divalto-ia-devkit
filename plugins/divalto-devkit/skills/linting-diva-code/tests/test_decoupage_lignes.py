"""Un 0x85 dans un commentaire ne change ni les constats ni leurs lignes (lint_diva, audit_candidats).

Les deux scripts decoupaient le source par str.splitlines(), qui coupe aussi sur l'octet 0x85 --
une ellipse saisie sous Windows dans un commentaire. Les numeros de ligne qui suivent etaient
decales d'une unite, et la suite du commentaire passait pour du code (un faux candidat de lecture
dans une boucle). Chaque cas compare la sortie d'un source portant l'octet a celle de son temoin,
ou l'octet est remplace par `x` (#746).

Lancer :
    py linting-diva-code/tests/test_decoupage_lignes.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.abspath(os.path.join(HERE, "..", "scripts"))

CAS = [
    ("lint_diva : la ligne du constat CI09 suit le CRLF", "lint_diva.py", "zz.dhsq", ["--rules", "CI09"],
     ["; requete d'essai{E} a revoir", "<SELECT>", "SELECT TOP 1 Dos FROM T", "</SELECT>"], "CI09"),
    ("audit_candidats : la ligne d'une lecture dans une boucle suit le CRLF", "audit_candidats.py",
     "zz.dhsp", ["--format", "json"],
     ["Procedure ZzP()", ";* zz revoir{E} avec le client", "\tDo While I < 10", "\t\tSeek_Zz(I)",
      "\t\tI = I + 1", "\tLoop", "EndProcedure"], "Seek_Zz"),
    ("audit_candidats : la suite d'un commentaire n'est pas un faux candidat", "audit_candidats.py",
     "zz.dhsp", ["--format", "json"],
     ["Procedure ZzP()", "\tDo While I < 10", "\t\tSeek_Zz(I)", "\t\tI = I + 1",
      "\t\t; ancien acces{E} Give_T013(I)", "\tLoop", "EndProcedure"], "Seek_Zz"),
]


def sortie(script, nom, args, lignes, rep):
    os.makedirs(rep)
    p = os.path.join(rep, nom)
    with open(p, "wb") as fh:
        fh.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))
    r = subprocess.run([sys.executable, "-B", os.path.join(SCRIPTS, script), "--path", p] + args,
                       capture_output=True)
    texte = r.stdout.decode("utf-8", "replace")
    for forme in (rep, rep.replace("\\", "\\\\"), rep.replace("\\", "/")):
        texte = texte.replace(forme, "<REP>")
    return r.returncode, texte.replace("\\u0085", "x").replace("\x85", "x")


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []
    tmp = tempfile.mkdtemp(prefix="lint_decoupe_")
    try:
        for k, (titre, script, nom, args, gabarit, attendu) in enumerate(CAS):
            nel = sortie(script, nom, args, [l.replace("{E}", "\x85") for l in gabarit],
                         os.path.join(tmp, "%d_nel" % k))
            temoin = sortie(script, nom, args, [l.replace("{E}", "x") for l in gabarit],
                            os.path.join(tmp, "%d_temoin" % k))
            ok = nel == temoin and attendu in temoin[1]
            print(("  OK    " if ok else "  ECHEC ") + "#746 -- " + titre)
            if not ok:
                echecs.append(titre)
                print("         temoin %r" % (temoin[1][:300],))
                print("         0x85   %r" % (nel[1][:300],))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("")
    if echecs:
        print("BILAN : %d cas en echec" % len(echecs))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
