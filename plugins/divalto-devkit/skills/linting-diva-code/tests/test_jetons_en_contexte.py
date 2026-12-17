#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Z08, Z15, CI08, CI10, F04, R01 : des regles qui cherchaient un jeton sans regarder son contexte.

Sur le standard X.13, elles levaient ensemble plus de 2 000 constats, presque tous faux : un
Module ecrit en quotes doubles, un CeBin compare a un nombre, une instance nommee ScrollBar, un
ticket JSON rendu a l'appelant, une surcharge de RecordSql. Chaque cas rejoue la situation d'une
issue, ou garde une decision, sur un exemple aux noms neutres -- et porte un temoin qui leve, pour
qu'une regle devenue muette ne passe pas.

Lancer :
    py linting-diva-code/tests/run_all.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LINT = os.path.abspath(os.path.join(HERE, "..", "scripts", "lint_diva.py"))


def lint(path, regle, *repertoires):
    """(constats de la regle, non_verifie de la regle) du linter sur ce fichier."""
    cmd = [sys.executable, LINT, "--path", path, "--rules", regle]
    for rep in repertoires:
        cmd += ["--search-dir", rep]
    out = subprocess.run(cmd, capture_output=True).stdout.decode("utf-8", "replace")
    i = out.find("{")
    js = json.loads(out[i:]) if i >= 0 else {}
    tous = [f for cle in ("errors", "warnings", "infos") for f in js.get(cle) or []]
    return ([f for f in tous if f.get("rule") == regle],
            [n for n in js.get("non_verifie") or [] if n.get("rule") == regle])


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="jetons_")
    fails = []

    def check(label, cond, detail=""):
        print(("OK   " if cond else "FAIL ") + label + ("" if cond else "  -> " + detail))
        if not cond:
            fails.append(label)

    def f(nom, lignes, rep=tmp):
        os.makedirs(rep, exist_ok=True)
        p = os.path.join(rep, nom)
        with open(p, "wb") as fh:
            fh.write(("\r\n".join(lignes) + "\r\n").encode("iso-8859-1"))
        return p

    lecture = ["Public Procedure Zz_Lire(&Rs)", "BeginP", "    GG_Select_RecordSql(Rs)", "EndP"]
    try:
        # --- #822 : la casse n'y est pour rien, c'est le quotage
        a, _ = lint(f("zz822a.dhsp", ['Module "GGPMFICSQL.dhop"'] + lecture[:3]
                      + ['    Zz_Tracer("GT_Select_RecordSql")'] + lecture[3:]), "Z08")
        b, _ = lint(f("zz822b.dhsp", lecture[:2] + ["    gg_select_recordsql(Rs)"] + lecture[3:]), "Z08")
        check("#822 -- Module en quotes doubles et en majuscules : Z08 se tait (un nom dans une chaine "
              "n'est pas un appel) ; sans Module, l'appel leve, en minuscules aussi, et nomme ggpmficsql.dhop",
              not a and len(b) == 1 and "ggpmficsql.dhop" in b[0]["message"] and b[0]["line"] == 3,
              "avec Module %s | sans Module %s" % (a, b))

        # --- #921 : les trois formes de Module, pour Z08 comme pour Z15
        check_z15 = ["Public Function Int Check_ZzObj_Field_ZzRef(&Rec)", "BeginF",
                     "    If Find_ZzRef(Rec.ZzRef) <> 0", "        FReturn 1", "    EndIf",
                     "    FReturn 0", "EndF"]
        a, _ = lint(f("zz921a.dhsp", ["Module ggpmficsql.dhop"] + lecture), "Z08")
        b, _ = lint(f("zz921b.dhsp", ["Module 'gttmchkzzref.dhop'"] + check_z15), "Z15")
        c, _ = lint(f("zz921c.dhsp", ['; Module "gttmchkzzref.dhop"'] + check_z15), "Z15")
        check("#921 -- Module sans quotes (Z08) et en quotes simples (Z15) : rien ; un Module en "
              "commentaire ne declare rien", not a and not b and len(c) == 1,
              "Z08 sans quotes %s | Z15 simples %s | Z15 commente %s" % (a, b, c))

        # --- decision : Z15 cherche le module qui DEFINIT Find_<X>, il ne le deduit pas du nom de la cible
        def z15(cible):
            return ["Public Function Int Check_ZzObj_Field_ZzCpt(&Rec)", "BeginF",
                    "    If Find_%s(Rec.ZzCpt) <> 0" % cible, "        FReturn 1", "    EndIf", "    FReturn 0",
                    "EndF"]
        modules = os.path.join(tmp, "modules")   # sources de modules fabriquees, lues par --search-dir
        f("cctmchkc3.dhsp", ["Public Function Int Find_C3(&Cpt)", "BeginF", "    FReturn 0", "EndF",
                             ";Public Function Int Find_Commente(&Cpt)",
                             "Function Int Find_Prive(&Cpt)", "BeginF", "    FReturn 0", "EndF",
                             "Public Function Int Find_Compte(&Cpt)", "BeginF", "    FReturn 0", "EndF"], modules)
        a, na = lint(f("zzc3a.dhsp", z15("C3")), "Z15", modules)
        b, nb = lint(f("zzc3b.dhsp", ['Module "CCTMCHKC3.dhop"'] + z15("C3")), "Z15")
        c, nc = lint(f("zzc3c.dhsp", ['Module "Gttmchkc3.dhop"'] + z15("C3")), "Z15")
        d, nd = lint(f("zzpar.dhsp", ['Module "pvtmchkpar.dhop"'] + z15("PAR")), "Z15")
        g, ng = lint(f("cctmchkc3.dhsp", z15("C3")), "Z15")
        h, nh = lint(f("zzcets.dhsp", ['Module "cctmchkcets.dhop"'] + z15("CETS")), "Z15")
        check("decision -- Z15 cherche le module qui definit la fonction : Find_C3 sans aucun module leve, dit que "
              "l'appel ne compile pas et nomme cctmchkc3.dhop, trouve par --search-dir ; un module declare nomme "
              "<ff>tmchk<cible> fait taire la regle quelle que soit sa famille (CCTMCHKC3, pvtmchkpar, cctmchkcets), "
              "Gttmchkc3 compris -- la regle ne sait pas s'il existe, la compilation le refuse (Erreur fatale 8) ; "
              "dans cctmchkc3.dhsp lui-meme : rien -- sans lire aucune source (ni constat ni non_verifie)",
              len(a) == 1 and not na and "cctmchkc3.dhop" in a[0]["message"] and "ne compile pas" in a[0]["message"]
              and not (b or nb or c or nc or d or nd or g or ng or h or nh),
              "sans %s %s | avec %s %s | Gttmchkc3 %s %s | caisse %s %s | module lui-meme %s %s | CETS %s %s"
              % (a, na, b, nb, c, nc, d, nd, g, ng, h, nh))

        # --- decision (inversee) : Find_C6, qu'aucun module ne definit, leve -- le compilateur le refuse
        e, ne = lint(f("zzc6.dhsp", z15("C6")), "Z15")
        e2, ne2 = lint(f("zzc6inc.dhsp", ["Include 'zzabsent.dhsp'"] + z15("C6")), "Z15")
        check("decision -- Find_C6, qu'aucun module ne definit : un constat (l'appel ne compile pas, Mot inconnu) ; "
              "avec un fichier inclus introuvable : non_verifie, pas de constat",
              len(e) == 1 and "Find_C6" in e[0]["message"] and "Mot inconnu" in e[0]["message"] and not ne
              and not e2 and len(ne2) == 1 and "zzabsent.dhsp" in ne2[0]["raison"],
              "C6 %s %s | inclus introuvable %s %s" % (e, ne, e2, ne2))

        # --- decision : une fonction du module d'une autre cible (Find_Compte, definie dans cctmchkc3)
        compte = ['Module "cctmchkc3.dhop"'] + z15("Compte")
        a, na = lint(f("zzcpt.dhsp", compte, os.path.join(tmp, "src_cpt")), "Z15", modules)
        b, nb = lint(f("zzcpt.dhsp", compte, os.path.join(tmp, "src_cpt")), "Z15")
        c, nc = lint(f("zzcom.dhsp", ['Module "cctmchkc3.dhop"'] + z15("Commente"), os.path.join(tmp, "src_cpt")),
                     "Z15", modules)
        p, np_ = lint(f("zzpriv.dhsp", ['Module "cctmchkc3.dhop"'] + z15("Prive"), os.path.join(tmp, "src_cpt")),
                      "Z15", modules)
        g, ng = lint(f("zzsans.dhsp", z15("Compte")), "Z15", modules)
        check("decision -- Find_Compte, defini dans cctmchkc3 declare : sa source lue par --search-dir, rien ; sans "
              "--search-dir, la source du module est introuvable : non_verifie qui la nomme, pas de constat ; une "
              "Find_ commentee, ou privee, dans la source ne compte pas : constat ; aucun module declare : constat",
              not a and not na and not b and len(nb) == 1 and "cctmchkc3.dhop" in nb[0]["raison"]
              and len(c) == 1 and not nc and len(p) == 1 and not np_ and len(g) == 1 and not ng,
              "lue %s %s | sans --search-dir %s %s | commentee %s %s | privee %s %s | sans module %s %s"
              % (a, na, b, nb, c, nc, p, np_, g, ng))

        # --- decision : un module declare au nom de la cible n'est cru sur son nom que si sa source est introuvable
        f("gttmchkt108.dhsp", ["Function Int Find_T108(&Cod)", "BeginF", "    FReturn 0", "EndF",
                               "Public Function Int Get_T108_Lib(&Cod)", "BeginF", "    FReturn 0", "EndF"], modules)
        t108 = ['Module "gttmchkt108.dhop"'] + z15("T108")
        a, na = lint(f("zzt108.dhsp", t108, os.path.join(tmp, "src_t108")), "Z15", modules)
        b, nb = lint(f("zzt108.dhsp", t108, os.path.join(tmp, "src_t108")), "Z15")
        check("decision -- Module gttmchkt108.dhop declare : sa source lue (--search-dir) ne definit pas Find_T108 en "
              "public -> un constat qui le dit ; source introuvable (sans --search-dir) -> cru sur son nom, rien",
              len(a) == 1 and not na and "gttmchkt108.dhop est declare, mais sa source ne definit pas Find_T108"
              in a[0]["message"] and "la definit" not in a[0]["message"] and not b and not nb,
              "lue %s %s | introuvable %s %s" % (a, na, b, nb))

        # --- decision : une Find_ definie dans un fichier inclus compte comme definie dans le fichier
        inc = os.path.join(tmp, "src_inc")
        f("zzinc.dhsp", ["Public Function Int Find_ZzInc(&Cod)", "BeginF", "    FReturn 0", "EndF",
                         "Function Int Find_ZzPriv(&Cod)", "BeginF", "    FReturn 0", "EndF"], inc)
        f("zzautre.dhsp", ["Public Function Int Zz_Autre(&Cod)", "BeginF", "    FReturn 0", "EndF"], inc)
        a, na = lint(f("zzavecinc.dhsp", ['Include "zzinc.dhsp"'] + z15("ZzInc"), inc), "Z15")
        b, nb = lint(f("zzavecpriv.dhsp", ['Include "zzinc.dhsp"'] + z15("ZzPriv"), inc), "Z15")
        c, nc = lint(f("zzsansinc.dhsp", ['Include "zzautre.dhsp"'] + z15("ZzInc"), inc), "Z15")
        check("decision -- Find_ZzInc definie dans un fichier inclus (publique, ou privee : l'inclusion est textuelle) "
              ": rien ; inclus qui ne la definit pas : un constat",
              not a and not na and not b and not nb and len(c) == 1 and not nc,
              "inclus publique %s %s | inclus privee %s %s | autre inclus %s %s" % (a, na, b, nb, c, nc))


        # --- decision : un Module declare dans un fichier inclus vaut declaration
        inclus = os.path.join(tmp, "inclus")
        f("zzcz00.dhsp", ["Module 'GGPMFICSQL.dhop'"], inclus)
        principal = f("zzinc.dhsp", ["Include 'ZZCZ00.dhsp'"] + lecture, os.path.join(tmp, "src"))
        a, na = lint(principal, "Z08", inclus)
        b, nb = lint(principal, "Z08")
        c, nc = lint(f("zz15inc.dhsp", ["Include 'zzabsent.dhsp'"] + check_z15), "Z15")
        check("decision -- Module dans un fichier inclus, trouve par --search-dir : rien ; inclus "
              "introuvable : non_verifie, pas de constat (Z08 comme Z15)",
              not a and not na and not b and len(nb) == 1 and "zzcz00.dhsp" in nb[0]["raison"]
              and not c and len(nc) == 1, "trouve %s %s | introuvable %s %s | Z15 %s %s" % (a, na, b, nb, c, nc))

        # --- decision : le graphe fait foi (module par fonction, pas par prefixe)
        a, _ = lint(f("zzgraphe.dhsp", ['Module "gtpmdial.dhop"', "Public Procedure GT_Texte_Recherche()",
                                        "BeginP", "EndP", "Public Procedure Zz_Arret(&Rs)", "BeginP",
                                        "    GG_Scrut_Message_Arret()", "    GT_Texte_Recherche()",
                                        "    GT_Init_Liste_Ressource_Domaine",
                                        "    GT_Select_RecordSql(Rs)", "EndP"]), "Z08")
        par_ligne = {x["line"]: x["message"] for x in a}
        check("decision -- graphe : GG_ expose par gtpmdial suffit ; une fonction definie dans le "
              "fichier n'a pas de module ; une procedure appelee sans parenthese compte ; chaque "
              "constat nomme ses modules",
              sorted(par_ligne) == [9, 10] and "a5tt201.dhop" in par_ligne[9]
              and "gtpmficsql.dhop" in par_ligne[10], "constats %s" % a)

        # --- #975 : seul le TYPE d'une declaration Record de DDSYS compte
        a, _ = lint(f("zz975a.dhsp", ["Public Record DDSYS.dhsd SCROLLBAR32 SCROLLBAR",
                                      "Record zzfdd.dhsd ScrollBar ZzBarreAMoi",
                                      "Public Procedure Zz_Passer(&Liste, Scrollbar)", "BeginP",
                                      "    Zz_Appeler(Liste, Scrollbar)", "EndP"]), "CI10")
        b, _ = lint(f("zz975b.dhsp", ['Record "DDSYS.dhsd" ScrollBar ZzAncien']), "CI10")
        check("#975 -- instance et parametre nommes ScrollBar, ScrollBar d'un autre dictionnaire : "
              "rien ; le type ScrollBar de DDSYS : CI10",
              not a and len(b) == 1 and b[0]["line"] == 1, "instance %s | ancien type %s" % (a, b))

        # --- #978 et decision : CeBin est un nombre ; Ce se juge a sa Nature, lue au dictionnaire
        dico = ["[CHAMPS]", "[CHAMP]", "Nom=Ce1,Code enregistrement,1", "Nature=1", "[CHAMP]",
                "Nom=Ce4,Code numerique,1", "Nature=1,0", "[/CHAMPS]"]
        rsql = ["<DictionarySql DefaultDictionary=zzfdd.dhsd Database=DAV OverWrittenBy='zzrsparu.dhoq'>",
                "<RecordSql Name=ZzPar>", "<SELECT>", "\tZZPAR.*", "<FROM>", "\tZZPAR", "<WHERE>",
                "\tZZPAR.Dos = MZ.Dos"]
        a, _ = lint(f("zzrscebin.dhsq", rsql + ["\tZZPAR.CeBin = 10", "\tCase Texte(char C)",
                                                "\t\tZZPAR.CeBin = '10'"]), "CI08")
        check("#978 -- CeBin compare a un nombre : rien ; compare a une chaine : CI08",
              [x["line"] for x in a] == [11], "constats %s" % a)

        avec = os.path.join(tmp, "avec_dico")
        f("zzfdd.dhsd", dico, avec)
        ce = rsql + ["\tZZPAR.Ce1 = 1", "\tZZPAR.Ce1 = '1'", "\tZZPAR.Ce4 = 1", "\tZZPAR.Ce4 = '1'"]
        a, na = lint(f("zzrsce.dhsq", ce, avec), "CI08")
        b, nb = lint(f("zzrsce.dhsq", ce, os.path.join(tmp, "sans_dico")), "CI08")
        deux = rsql[:6] + ["<LEFTJOIN>", "\tzzautre.dhsd ZZAUT", "\tON ZZAUT.Cod = ZZPAR.Cod"] + rsql[6:]
        c, nc = lint(f("zzrsdeux.dhsq", deux + ["\tZZPAR.Ce1 = 1"], avec), "CI08")
        check("decision -- Ce : alphanumerique compare a un nombre et numerique compare a une "
              "chaine leve ; un dictionnaire du fichier introuvable : non_verifie, pas de constat",
              [x["line"] for x in a] == [9, 12] and not na and not b
              and sorted(n["raison"].split()[0] for n in nb) == ["CE1", "CE4"]
              and not c and len(nc) == 1 and "zzautre.dhsd" in nc[0]["raison"],
              "avec dictionnaire %s %s | sans %s %s | un des deux %s %s" % (a, na, b, nb, c, nc))

        # --- #1012 : un wrapper qui rend le ticket par & n'a pas a le fermer
        a, _ = lint(f("zz1012a.dhsp", ["Public Function Int Zz_Json_Ouvrir(&hTicket, Texte)", "BeginF",
                                       "    hTicket = JsonOpen()", "    FReturn 0", "EndF"]), "F04")
        b, _ = lint(f("zz1012b.dhsp", ["Public Procedure Zz_Exporter()", "1 hT L", "BeginP",
                                       "    Do While Zz_Suivant() = 0", "        hT = JsonOpen()",
                                       "    Wend", "EndP"]), "F04")
        check("#1012 -- ticket rendu par un parametre & : rien ; ouverture en boucle sans fermeture : "
              "F04 a sa ligne", not a and [x["line"] for x in b] == [5], "wrapper %s | fuite %s" % (a, b))

        # --- decision : freturn exempte aussi, et le compte se fait routine par routine
        a, _ = lint(f("zzf04.dhsp", ["Public Function L Zz_Json_Creer()", "1 hT L", "BeginF",
                                     "    hT = JsonOpen()", "    FReturn(hT)", "EndF",
                                     "Public Procedure Zz_Fermer(hT)", "BeginP", "    JsonClose(hT)",
                                     "EndP", "Public Procedure Zz_Fuite()", "1 hX L", "BeginP",
                                     "    hX = JsonOpen()", "EndP"]), "F04")
        check("decision -- F04 : ticket rendu par freturn, entre parentheses : rien ; la fermeture d'une autre routine ne "
              "compense pas une fuite", [x["line"] for x in a] == [14] and "Zz_Fuite" in a[0]["message"],
              "constats %s" % a)

        # --- decision : ouvert dans une boucle, seul le dernier ticket est rendu -- signale
        a, _ = lint(f("zzf04b.dhsp", ["Public Function L Zz_Json_Dernier()", "1 hT L", "BeginF",
                                      "    Do While Zz_Suivant() = 0", "        hT = JsonOpen()",
                                      "    Wend", "    FReturn hT", "EndF"]), "F04")
        b, _ = lint(f("zzf04c.dhsp", ["Public Function Int Zz_Json_Lot(&hT)", "1 i L", "BeginF",
                                      "    For i = 1 To 10", "        hT = JsonOpen()", "    Next",
                                      "    FReturn 0", "EndF"]), "F04")
        check("decision -- F04 : un ticket ouvert dans une boucle puis rendu (freturn, &) est signale",
              [x["line"] for x in a] == [5] and [x["line"] for x in b] == [5],
              "Do..Wend + freturn %s | For..Next + & %s" % (a, b))

        # Dictionnaire voisin des RecordSql : ZZSAN a un champ Dos, ZZJOUR n'en a pas -- son index
        # nomme Dos, et le [CHAMPS] d'un [INDEX] n'est pas celui de la table (11 tables du standard).
        f("zzfdd.dhsd", ["[TABLE]", "Nom=ZZSAN,Avec dossier,1", "[CHAMPS]", "Nom=Ce1,1,2,N,0,0,N,3",
                         "Nom=Dos,2,2,N,0,0,N,3", "[/CHAMPS]", "[/TABLE]",
                         "[TABLE]", "Nom=ZZJOUR,Journal,1", "[CHAMPS]", "Nom=Ce1,1,2,N,0,0,N,3",
                         "Nom=Cod,2,2,N,0,0,N,3", "[/CHAMPS]",
                         "[INDEX]", "Nom=Index_A,cle,1", "[CHAMPS]", "Nom=Dos,1,0,", "[/CHAMPS]", "[/INDEX]",
                         "[/TABLE]"])

        # --- #968 : une surcharge ne repete pas le filtre dossier du standard
        a, _ = lint(f("zzrsobjetu.dhsq", ["<DictionarySql DefaultDictionary=zzfdd.dhsd DataBase=DAV "
                                          "OverWrite='zzrsobjet.dhoq'>", "<RecordSql Name=Objet>",
                                          "<WHERE>", "\tCase Zz_ParFamille (char Fam)",
                                          "\t\tZZOBJ.Fam = Fam"]), "R01")
        sans = ["<DictionarySql DefaultDictionary=zzfdd.dhsd DataBase=DAV OverWrittenBy='zzrssansu.dhoq'>",
                "<RecordSql Name=Sans>", "<SELECT>", "\tZZSAN.*", "<FROM>", "\tZZSAN", "<WHERE>",
                "\tCase PK (char Cod)", "\t\tZZSAN.Cod = Cod"]
        b, _ = lint(f("zzrssans.dhsq", sans), "R01")
        formes = {
            "parametre": (["\tCase Pour_Dos(char Dos)", "\t\tZZSAN.Dos = Dos"], 0),
            "jointure": (["\tZZSAN.Cod = (SELECT max(Z2.Cod) FROM ZZSAN AS Z2 WHERE Z2.Dos = ZZSAN.Dos)"], 1),
            "aiguillage": (["\tSwitchSql ZZPAR.Typ(1)", "\t\tCaseSql 2", "\t\t\tZZSAN.Ce1 = 'A'",
                            "\tEndSwitchSql"], 1),
        }
        obtenus = {k: len(lint(f("zzrsforme.dhsq", sans[:7] + v), "R01")[0]) for k, (v, _) in formes.items()}
        attendus = {k: n for k, (_, n) in formes.items()}
        c, _ = lint(f("zzrsvide.dhsq", [sans[0].replace(">", " OverWrite=\"\">")] + sans[1:]), "R01")
        check("#968 -- surcharge (OverWrite=) sans filtre dossier : rien ; standard sans filtre : R01 ; "
              "dossier en parametre : rien ; une jointure ou un SwitchSql qui ne filtre pas, un "
              "OverWrite vide : R01",
              not a and len(b) == 1 and obtenus == attendus and len(c) == 1,
              "surcharge %s | standard %s | formes %s | OverWrite vide %s" % (a, b, obtenus, c))

        # --- decision : l'absence voulue se declare par un commentaire dans le <WHERE>
        a, _ = lint(f("zzrsmulti.dhsq", sans[:7] + [";!Pas de MZ.Dos car lecture multi-dossier"] + sans[7:]),
                    "R01")
        b, _ = lint(f("zzrsmulti2.dhsq", sans[:1] + ["; Pas de MZ.Dos : multi-dossier"] + sans[1:]), "R01")
        c, _ = lint(f("zzrsmulti3.dhsq", sans + ["\t\tZZSAN.Cod = Cod ; ZZSAN.Dos = MZ.Dos"]), "R01")
        d, _ = lint(f("zzrssanswhere.dhsq", sans[:6]), "R01")
        check("decision -- R01 : `; Pas de MZ.Dos` dans le <WHERE> fait taire la regle ; hors du "
              "<WHERE>, non ; un filtre en commentaire de fin de ligne ne filtre rien ; un fichier "
              "sans <WHERE> reste muet",
              not a and len(b) == 1 and len(c) == 1 and not d,
              "dans le WHERE %s | hors %s | fin de ligne %s | sans WHERE %s" % (a, b, c, d))

        # --- decision : une table sans champ Dos n'a rien a filtrer (lu au dictionnaire)
        journal = [l.replace("ZZSAN", "ZZJOUR").replace("zzrssansu", "zzrsjouru") for l in sans]
        a, na = lint(f("zzrsjour.dhsq", journal), "R01")
        b, nb = lint(f("zzrsjour.dhsq", journal, os.path.join(tmp, "sans_dico")), "R01")
        c, _ = lint(f("zzrsjouru.dhsq", ["<DictionarySql DataBase=DAV OverWrite='zzrsjour.dhoq'>",
                                         "<RecordSql Name=Journal>", "<SELECT>", "\tZZJOUR.Cod"]), "R02")
        check("decision -- R01 : aucune table du FROM n'a de champ Dos : rien ; dictionnaire introuvable : "
              "non_verifie ; R02 muet sur une surcharge",
              not a and not na and not b and len(nb) == 1 and "ZZJOUR" in nb[0]["raison"] and not c,
              "dictionnaire %s %s | sans %s %s | R02 surcharge %s" % (a, na, b, nb, c))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print()
    if fails:
        print("%d cas en echec." % len(fails))
        sys.exit(1)
    print("Tous les cas passent.")


if __name__ == "__main__":
    main()
