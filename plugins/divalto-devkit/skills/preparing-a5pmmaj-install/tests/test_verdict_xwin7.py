#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests du verdict de `xwin_fusiondico.py` et de son effet sur `check_overloads_matrix.py`, avec
un FAUX xwin7 (un `.cmd` qui lance un petit script Python) : ni xwin7 ni projet reel.

Ce que ces cas gardent, et pourquoi (projet reel 7.5e -> X.13) :

- **Rien d'ecrit** (cas 1) : un dictionnaire valide controle depuis le scratchpad d'une session
  Claude Code ne produit ni journal ni fusion, et xwin7 rend 0. Le verdict etait « KO » avec
  `total_errors: null` : plusieurs minutes perdues a chercher une erreur qui n'existait pas.
- **Journal a 0 sans fusion** (cas 2) : meme dictionnaire, sorties ecrites ailleurs : journal
  `[TOTAL_ERRORS]0`, fusion absente. Rien ne prouve une erreur non plus.
- **Le vrai KO** (cas 3) et **le OK** (cas 4) ne changent pas.
- **La matrice** (cas 5 et 6) : un controle INDETERMINE n'est jamais une rupture ; une rupture
  qui le suit le signale ; le bilan ne dit pas « toutes passent » quand un controle n'est pas OK.
- **La cause** (cas 7 et 8) : xwin7 coupe au premier tiret un argument passe sans guillemets, et
  Python n'en met qu'aux arguments qui contiennent un espace. Le scratchpad
  (`.../claude/C--Developpements-...`) en est un cas, `%TEMP%/x-y` un autre. Le faux xwin7
  reproduit ce comportement mesure : il lit sa ligne de commande brute.
- **Deux reglages du verdict** (cas 9 et 10) : la boite « il y a eu des erreurs lors du
  chargement » prouve un KO meme sans journal ; un journal present sans `[TOTAL_ERRORS]` n'est
  pas decrit comme absent.

Lancer :
    py <skill>/tests/test_verdict_xwin7.py
"""
import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import xwin_fusiondico as xf         # noqa: E402
import check_overloads_matrix as cm  # noqa: E402

# Faux xwin7 : le comportement est choisi par FAUX_XWIN7, "<mode>" ou "<version>:<mode>,..." (la
# version est lue dans le chemin du dictionnaire, `...\Version<V>\...`).
FAUX = r'''import ctypes, os, sys
a = sys.argv[1:]
val = lambda o: a[a.index(o) + 1]
dico, out, fus = val("-dicoOrigine"), val("-output"), val("-dicoFusion")
k32 = ctypes.windll.kernel32
k32.GetCommandLineW.restype = ctypes.c_wchar_p
brute = k32.GetCommandLineW()
if any("-" in v and ('"%s"' % v) not in brute for v in (dico, out, fus)):
    sys.exit(0)      # comme xwin7 : argument sans guillemets coupe au tiret, rien n'est ecrit, code 0
spec = os.environ.get("FAUX_XWIN7", "ok")
mode = spec
if ":" in spec:
    modes = dict(x.split(":") for x in spec.split(","))
    mode = next(m for v, m in modes.items() if ("version" + v.lower()) in dico.lower())
def journal(lignes):
    with open(out, "w", encoding="cp1252", newline="\r\n") as fh:
        fh.write("\n".join(lignes) + "\n")
if mode == "zero":
    journal(["[TOTAL_ERRORS]0"])
elif mode == "erreur":
    journal(["[TOTAL_ERRORS]2", "[ERROR]Dans la table T, les champs A et B se chevauchent.",
             "[ERROR]Dans la table T, les champs A et B se chevauchent."])
elif mode == "vide":
    journal([])
elif mode == "ok":
    journal(["[TOTAL_ERRORS]0"])
    with open(fus, "w") as fh:
        fh.write("fusion")
'''


@unittest.skipUnless(os.name == "nt", "xwin_fusiondico pilote des fenetres Windows")
class TestVerdict(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        with open(os.path.join(self.tmp, "faux_xwin7.py"), "w", encoding="utf-8") as fh:
            fh.write(FAUX)
        self.xwin7 = os.path.join(self.tmp, "xwin7.cmd")
        with open(self.xwin7, "w", encoding="ascii", newline="\r\n") as fh:
            fh.write('@"%s" "%%~dp0faux_xwin7.py" %%*\n' % sys.executable)
        self.projet = os.path.join(self.tmp, "projetu.dhpt")
        open(self.projet, "w").close()
        self.dico = os.path.join(self.tmp, "dicos", "mifdd.dhsd")
        os.makedirs(os.path.dirname(self.dico))
        open(self.dico, "w").close()
        self.env = os.environ.get("FAUX_XWIN7")

    def tearDown(self):
        if self.env is None:
            os.environ.pop("FAUX_XWIN7", None)
        else:
            os.environ["FAUX_XWIN7"] = self.env
        shutil.rmtree(self.tmp)

    def controle(self, mode):
        os.environ["FAUX_XWIN7"] = mode
        return xf.run_control(self.dico, self.projet, "profil", xwin7=self.xwin7, timeout_sec=60, poll_sec=0.05)

    def test_1_rien_ecrit_indetermine(self):
        r = self.controle("rien")
        self.assertEqual((r["exit_code"], r["total_errors"], r["fusion_written"]), (0, None, False))
        self.assertEqual(r["verdict"], "INDETERMINE", "rien ne prouve une erreur de dictionnaire")
        self.assertIn("ni journal ni fusion", r["motif"])
        self.assertIn("sous le projet", r["motif"], "le message oriente vers le contournement mesure")

    def test_2_journal_a_zero_sans_fusion_indetermine(self):
        r = self.controle("zero")
        self.assertEqual((r["total_errors"], r["fusion_written"]), (0, False))
        self.assertEqual(r["verdict"], "INDETERMINE")
        self.assertIn("fusion non ecrite", r["motif"])

    def test_3_vrai_ko(self):
        r = self.controle("erreur")
        self.assertEqual(r["verdict"], "KO")
        self.assertEqual(r["errors"], ["Dans la table T, les champs A et B se chevauchent."])
        self.assertEqual(r["motif"], "")

    def test_4_ok(self):
        r = self.controle("ok")
        self.assertEqual((r["verdict"], r["fusion_written"], r["motif"]), ("OK", True, ""))

    def matrice(self, spec):
        install = os.path.join(self.tmp, "erpdivalto")
        sur = os.path.join(self.tmp, "fichiers")
        os.makedirs(sur, exist_ok=True)
        open(os.path.join(sur, "gtfddu.dhsd"), "w").close()
        versions = sorted({x.split(":")[0] for x in spec.split(",")})
        for v in versions:
            os.makedirs(os.path.join(install, "Version" + v), exist_ok=True)
            open(os.path.join(install, "Version" + v, "gtfdd.dhsd"), "w").close()
        os.environ["FAUX_XWIN7"] = spec
        work = os.path.join(self.tmp, "controle_dicos")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cm.main(["--install-dir", install, "--versions", ",".join(versions), "--surcharge-dir", sur,
                            "--work-dir", work, "--project", self.projet, "--profile", "profil",
                            "--xwin7", self.xwin7, "--timeout", "60"])
        with open(os.path.join(work, "rapport_controle_dicos.md"), encoding="utf-8") as fh:
            return code, out.getvalue(), fh.read()

    def test_5_matrice_indetermine_n_est_pas_une_rupture(self):
        code, out, rapport = self.matrice("X6:ok,X7:rien,X8:ok")
        self.assertEqual(code, 1, "un controle n'est pas OK")
        self.assertNotIn("RUPTURE", out)
        self.assertNotIn("toutes les surcharges passent", out, out)
        self.assertIn("1 controle(s) non OK (INDETERMINE)", out)
        self.assertIn("| gtfddu | OK | INDETERMINE | OK |", rapport)
        self.assertIn("ni journal ni fusion", rapport, "le motif figure dans le detail")

    def test_6_rupture_apres_indetermine_signalee(self):
        code, out, rapport = self.matrice("X6:ok,X7:rien,X8:erreur")
        self.assertEqual(code, 1)
        self.assertIn("RUPTURE : gtfddu KO a partir de X8 (derniere OK : X6 ; X7 INDETERMINE", out)
        self.assertIn("X7 INDETERMINE", rapport)

    def test_7_chemin_avec_tiret_sans_espace(self):
        self.dico = os.path.join(self.tmp, "x-y", "mifdd.dhsd")
        os.makedirs(os.path.dirname(self.dico))
        open(self.dico, "w").close()
        r = self.controle("ok")
        self.assertEqual(r["verdict"], "OK", "un tiret dans un chemin sans espace ne doit plus couper l'argument")

    def test_8_valeurs_entre_guillemets_options_nues(self):
        cmd = xf.build_command(r"C:\divalto\sys\xwin7.exe",
                               [("-action", "fusiondico"), ("-dicoOrigine", r"C:\a-b\gtfdd.dhsd")], ["-outputall"])
        self.assertEqual(cmd, r'C:\divalto\sys\xwin7.exe -action "fusiondico" -dicoOrigine "C:\a-b\gtfdd.dhsd" -outputall',
                         "options sans guillemets : entre guillemets, xwin7 ne les reconnait plus (TIMEOUT mesure)")

    def test_9_boite_d_erreurs_sans_journal_est_un_ko(self):
        boite = (r"16:35:11 [Xwin - Dictionnaire] Dictionnaire : \x\mifdd.dhsd Attention, il y a eu des erreurs "
                 "lors du chargement et controle du dictionnaire.")
        self.assertEqual(xf.compute_verdict(False, 0, False, None, [], [boite], False), ("KO", ""))

    def test_10_journal_sans_total(self):
        r = self.controle("vide")
        self.assertEqual(r["verdict"], "INDETERMINE")
        self.assertIn("sans [TOTAL_ERRORS]", r["motif"])
        self.assertNotIn("ni journal", r["motif"], "le journal existe")


if __name__ == "__main__":
    unittest.main(verbosity=2)
