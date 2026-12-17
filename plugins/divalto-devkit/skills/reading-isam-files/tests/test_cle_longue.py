#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`read_isam.py --key-value` : la valeur de cle n'est plus tronquee a 8 caracteres.

Defaut ancien : la valeur etait coupee a 8 caracteres.
Un Nc plus long positionnait sur un voisin de meme debut, et la rupture de cle rendait ZERO
enregistrement -- mesure sur une copie du `gtfdmc` du standard : `AFFETAT_12` (3 choix),
`ACPTFACFL_2` (2), `ACPTECLATEMENT` (1) ne rendaient rien ; 171 multi-choix du standard
partagent ainsi leurs 8 premiers caracteres avec un multi-choix range avant eux.

La DLL est simulee : lecture en avant, premier enregistrement de cle superieure ou egale.

Les cas 3 a 5 gardent un second defaut ancien de la meme rupture : elle comparait toujours le 2e
champ de la structure a `--key-value`. Mesure avec la vraie DLL sur une copie du menu livre
`g3f.dhfi` : `--key A --key-value 2` (tous les choix `Ce=2`) lisait le premier choix, comparait son
`Reg` (vide) a `2`, s'arretait, et rendait `success: false` sans message. Le champ compare se deduit
desormais de l'index declare dans `Keys` ; zero enregistrement s'explique sur stderr.

Les cas 6 a 9 gardent quatre autres defauts, mesures sur la meme copie du menu :
`--filter` qui ecarte tout faisait accuser la cle (« Aucun enregistrement dont Reg vaut 'FIC' » alors que
19 choix `Reg=FIC` existent) ; `--key C --key-value 1325` (index C = `EnrNo`, 9, cadre a droite) rendait
zero (la valeur etait completee a droite : `1325     `) alors que le choix « Articles indices » porte
`EnrNo` 1325 ; une cle qui commence un champ (`--key A2FI`) et deux index de la meme lettre n'avaient
aucun cas.

Lancer :
    py reading-isam-files/tests/test_cle_longue.py
"""
import ctypes
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.abspath(os.path.join(HERE, "..", "scripts", "read_isam.py"))
_spec = importlib.util.spec_from_file_location("_read_isam", SCRIPT)
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)

TAILLE = 40
STRUCTURE = {"TailleEnreg": TAILLE, "Structure": [
    {"Nom": "Ce", "Offset": 0, "Taille": 1},
    {"Nom": "Nc", "Offset": 1, "Taille": 16},
    {"Nom": "choix", "Offset": 17, "Taille": 23}]}


def enreg(nc, texte):
    return (b"2" + nc.ljust(16) + texte.ljust(23))[:TAILLE]


class LectureEnAvant:
    """treadlong : premier enregistrement de cle >= TDF.KEY, puis les suivants."""
    def __init__(self, enregistrements):
        self.enr = sorted(enregistrements, key=lambda e: e[1:17])
        self.rang = None

    def xisam_begin(self, t):
        return t.value

    def xisam_end(self, _t):
        return 0

    def xisam_topenlong(self, _t, _tdf, _m):
        self.rang = None
        return 0

    def xisam_tcloselong(self, _t, _tdf):
        return 0

    def xisam_treadlong(self, _t, tdf, rec, _lg, _m):
        if self.rang is None:
            demande = bytes(b & 0xFF for b in tdf[262:262 + 16])
            self.rang = next((k for k, e in enumerate(self.enr) if e[1:17] >= demande),
                             len(self.enr))
        else:
            self.rang += 1
        if self.rang >= len(self.enr):
            return 2
        ctypes.memmove(rec, self.enr[self.rang], TAILLE)
        return 0


FICHIER = [enreg(b"ZZETAT_1", b"Un"), enreg(b"ZZETAT_10", b"Dix"),
           enreg(b"ZZETAT_12", b"Douze a"), enreg(b"ZZETAT_12", b"Douze b"),
           enreg(b"ZZETAT_12", b"Douze c"), enreg(b"ZZETAT_2", b"Deux")]

# Un menu reduit a la forme de M2 : index A = Ce (1), Reg (8), Ordre (8), declare dans Keys.
MENU = {"TailleEnreg": 30, "Keys": {"Index_A_M2": {"Letter": "A", "Fields": ["Ce", "Reg", "Ordre"]}},
        "Structure": [{"Nom": "Ce", "Offset": 0, "Taille": 1}, {"Nom": "Reg", "Offset": 1, "Taille": 8},
                      {"Nom": "Ordre", "Offset": 9, "Taille": 8, "Justify": "right"},
                      {"Nom": "Lib", "Offset": 17, "Taille": 13}]}


def choix(ce, reg, ordre, lib):
    return (ce + reg.ljust(8) + ordre.rjust(8) + lib.ljust(13))[:30]


class MenuEnAvant:
    """treadlong sur la cle A complete (Ce + Reg + Ordre) : premier enregistrement >= TDF.KEY."""
    def __init__(self, enregistrements):
        self.enr = sorted(enregistrements, key=lambda e: e[:17])
        self.rang = None

    def xisam_begin(self, t):
        return t.value

    def xisam_end(self, _t):
        return 0

    def xisam_topenlong(self, _t, _tdf, _m):
        self.rang = None
        return 0

    def xisam_tcloselong(self, _t, _tdf):
        return 0

    def xisam_treadlong(self, _t, tdf, rec, _lg, _m):
        if self.rang is None:
            demande = bytes(b & 0xFF for b in tdf[262:262 + 17])
            self.rang = next((k for k, e in enumerate(self.enr) if e[:17] >= demande), len(self.enr))
        else:
            self.rang += 1
        if self.rang >= len(self.enr):
            return 2
        ctypes.memmove(rec, self.enr[self.rang], 30)
        return 0


class ChampEnAvant:
    """treadlong sur une cle d'un seul champ (offset, taille) : premier enregistrement >= TDF.KEY."""
    def __init__(self, enregistrements, offset, taille, lg):
        self.o, self.t, self.lg = offset, taille, lg
        self.enr = sorted(enregistrements, key=lambda e: e[offset:offset + taille])
        self.rang = None

    def xisam_begin(self, t):
        return t.value

    def xisam_end(self, _t):
        return 0

    def xisam_topenlong(self, _t, _tdf, _m):
        self.rang = None
        return 0

    def xisam_tcloselong(self, _t, _tdf):
        return 0

    def xisam_treadlong(self, _t, tdf, rec, _lg, _m):
        if self.rang is None:
            demande = bytes(b & 0xFF for b in tdf[262:262 + self.t])
            self.rang = next((k for k, e in enumerate(self.enr) if e[self.o:self.o + self.t] >= demande),
                             len(self.enr))
        else:
            self.rang += 1
        if self.rang >= len(self.enr):
            return 2
        ctypes.memmove(rec, self.enr[self.rang], self.lg)
        return 0


# Un menu reduit a la forme de M2 pour l'index C : `EnrNo`, 9 caracteres, cadre a droite.
MENU_C = {"TailleEnreg": 30, "Keys": {"Index_C": {"Letter": "C", "Fields": ["EnrNo"]}},
          "Structure": [{"Nom": "Ce", "Offset": 0, "Taille": 1}, {"Nom": "Lib", "Offset": 1, "Taille": 20},
                        {"Nom": "EnrNo", "Offset": 21, "Taille": 9, "Justify": "right"}]}


def choix_c(lib, enrno):
    return (b"2" + lib.ljust(20) + enrno.rjust(9))[:30]


MENU_FICHIER = [choix(b"0", b"", b"", b"Entete"), choix(b"2", b"", b"10", b"Fichiers"),
                choix(b"2", b"", b"20", b"Ventes"), choix(b"2", b"FIC", b"10", b"Articles"),
                choix(b"2", b"FIC", b"20", b"Clients"), choix(b"2", b"VEN", b"10", b"Commandes"),
                choix(b"3", b"", b"10", b"Autre code")]


def main():
    if hasattr(sys.stdout, "reconfigure") and (sys.stdout.encoding or "").lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    echecs = []

    def check(titre, cond, detail=""):
        print(("  OK    %s" if cond else "  ECHEC %s  " + str(detail)[:300]) % titre)
        if not cond:
            echecs.append(titre)

    lus, err = R.read_records(LectureEnAvant(FICHIER), "zzfdmc.dhfi", STRUCTURE, "A",
                              key_value="ZZETAT_12", max_records=50)
    check("1. un Nc de plus de 8 caracteres rend tous ses choix (3), pas zero",
          err is None and [x["choix"] for x in lus] == ["Douze a", "Douze b", "Douze c"], (err, lus))
    lus, err = R.read_records(LectureEnAvant(FICHIER), "zzfdmc.dhfi", STRUCTURE, "A",
                              key_value="ZZETAT_2", max_records=50)
    check("2. temoin : un Nc court rend ses choix", [x["choix"] for x in lus] == ["Deux"], lus)

    lus, err = R.read_records(MenuEnAvant(MENU_FICHIER), "zzg3f.dhfi", MENU, "A", key_value="2", max_records=50)
    check("3. --key A --key-value 2 rend tous les choix Ce=2 (il en rendait zero : il comparait Reg a 2)",
          err is None and [x["Lib"] for x in lus] == ["Fichiers", "Ventes", "Articles", "Clients", "Commandes"],
          (err, lus))
    lus, err = R.read_records(MenuEnAvant(MENU_FICHIER), "zzg3f.dhfi", MENU, "A2", key_value="FIC",
                              max_records=50)
    check("4. temoin : --key A2 --key-value FIC rend le seul regroupement FIC",
          [x["Lib"] for x in lus] == ["Articles", "Clients"], lus)
    check("4b. le champ vise se deduit de l'index : Ce sous --key A, Reg sous --key A2, 2e champ sans Keys",
          (R.champ_de_rupture(MENU, "A")[0], R.champ_de_rupture(MENU, "A2")[0],
           R.champ_de_rupture(STRUCTURE, "A")[0]) == ("Ce", "Reg", "Nc"),
          (R.champ_de_rupture(MENU, "A"), R.champ_de_rupture(MENU, "A2"), R.champ_de_rupture(STRUCTURE, "A")))

    # 5. zero enregistrement avec --key-value : stderr nomme le champ compare (la sortie etait muette)
    import contextlib
    import io
    import json
    import tempfile
    with tempfile.TemporaryDirectory(prefix="zzri_") as d:
        fic = os.path.join(d, "zzg3f.dhfi")
        open(fic, "wb").close()
        st = os.path.join(d, "s.json")
        with open(st, "w", encoding="utf-8") as f:
            json.dump(MENU, f)
        R.load_dll = lambda _chemin: MenuEnAvant(MENU_FICHIER)
        argv, sys.argv = sys.argv, ["read_isam.py", "--file", fic, "--structure", st, "--key", "A2",
                                    "--key-value", "ZZZ"]
        err_buf, out_buf = io.StringIO(), io.StringIO()
        code = None
        try:
            with contextlib.redirect_stderr(err_buf), contextlib.redirect_stdout(out_buf):
                R.main()
        except SystemExit as e:
            code = e.code
        finally:
            sys.argv = argv
    message = err_buf.getvalue()
    check("5. zero enregistrement avec --key-value : code 1, et stderr nomme le champ compare",
          code == 1 and "Aucun enregistrement dont Reg vaut 'ZZZ'" in message
          and "champ de l'index A" in message, (code, message, out_buf.getvalue()[:200]))

    def lancer_main(fichier_dll, structure, *args):
        with tempfile.TemporaryDirectory(prefix="zzri_") as d:
            fic = os.path.join(d, "zzg3f.dhfi")
            open(fic, "wb").close()
            st = os.path.join(d, "s.json")
            with open(st, "w", encoding="utf-8") as f:
                json.dump(structure, f)
            R.load_dll = lambda _chemin: fichier_dll
            argv, sys.argv = sys.argv, ["read_isam.py", "--file", fic, "--structure", st] + list(args)
            err_b, out_b = io.StringIO(), io.StringIO()
            rc = None
            try:
                with contextlib.redirect_stderr(err_b), contextlib.redirect_stdout(out_b):
                    R.main()
            except SystemExit as e:
                rc = e.code
            finally:
                sys.argv = argv
        return rc, err_b.getvalue(), out_b.getvalue()

    # 6. la cle rend des enregistrements, un --filter les ecarte tous : le message ne doit pas accuser la cle
    code, message, _ = lancer_main(MenuEnAvant(MENU_FICHIER), MENU, "--key", "A2", "--key-value", "FIC",
                                   "--filter", "Lib=ZZZ")
    check("6. --filter qui ecarte tout : stderr dit que la cle a rendu 2 enregistrements et qu'aucun ne passe "
          "le filtre -- jamais « aucun enregistrement dont Reg vaut 'FIC' »",
          code == 1 and "2 enregistrement(s) lu(s) dont Reg vaut 'FIC', aucun ne passe le(s) filtre(s)" in message
          and "Aucun enregistrement dont" not in message and "--max" not in message, (code, message))
    code, message, _ = lancer_main(MenuEnAvant(MENU_FICHIER), MENU, "--key", "A2", "--key-value", "FIC",
                                   "--filter", "Lib=ZZZ", "--max", "1")
    check("6b. le nombre lu est plafonne par --max : le message le dit quand la limite est atteinte",
          code == 1 and "1 enregistrement(s) lu(s) dont Reg vaut 'FIC' (lecture arretee a --max 1, il peut y en "
          "avoir d'autres), aucun ne passe le(s) filtre(s)" in message, (code, message))

    # 7. champ d'index cadre a droite : la valeur se cadre a droite
    fichier_c = [choix_c(b"Fichiers", b"10"), choix_c(b"Articles indices", b"1325"),
                 choix_c(b"Autre", b"13250")]
    lus, err = R.read_records(ChampEnAvant(fichier_c, 21, 9, 30), "zzg3f.dhfi", MENU_C, "C", key_value="1325",
                              max_records=50)
    check("7. --key C --key-value 1325 (EnrNo, 9, cadre a droite) rend « Articles indices », seul",
          err is None and [x["Lib"] for x in lus] == ["Articles indices"], (err, lus))
    check("7b. la valeur se pose cadree a droite sur un champ d'index Justify right, completee a 8 sinon",
          (R.valeur_de_cle(MENU_C, "C", "1325"), R.valeur_de_cle(MENU, "A2", "FIC"),
           R.valeur_de_cle(STRUCTURE, "A", "ZZETAT_12")) == ("     1325", "FIC     ", "ZZETAT_12"),
          (R.valeur_de_cle(MENU_C, "C", "1325"), R.valeur_de_cle(MENU, "A2", "FIC")))

    # 8. une cle qui commence un champ : --key-value le termine
    lus, err = R.read_records(MenuEnAvant(MENU_FICHIER), "zzg3f.dhfi", MENU, "A2FI", key_value="C", max_records=50)
    check("8. --key A2FI --key-value C : le champ vise est Reg, que la cle commence ; rend le regroupement FIC",
          R.champ_de_rupture(MENU, "A2FI")[0::2] == ("Reg", "FI")
          and [x["Lib"] for x in lus] == ["Articles", "Clients"], (R.champ_de_rupture(MENU, "A2FI"), lus))

    # 9. deux index de la meme lettre : aucun n'est choisi au hasard, repli sur le 2e champ, dit
    double = dict(STRUCTURE, Keys={"I1": {"Letter": "A", "Fields": ["Ce", "Nc"]},
                                   "I2": {"Letter": "A", "Fields": ["Nc"]}})
    c9 = R.champ_de_rupture(double, "A")
    check("9. deux index A declares : repli sur le 2e champ de la structure (Nc), et l'origine le dit",
          c9[0] == "Nc" and "unique" in c9[1], c9)

    print("")
    if echecs:
        print("BILAN : %d cas en echec -- %s" % (len(echecs), ", ".join(echecs)))
        return 1
    print("BILAN : tous les cas passent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
