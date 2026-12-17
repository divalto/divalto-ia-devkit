#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CI03 : plusieurs Case directs sur le meme RecordSql, sans composition, avant la lecture.

La regle d'origine (`.WHERE` sans AddCondition dans les 10 lignes) levait 283 avertissements
sur le standard X.13, aucun fonde, et ratait le defaut vecu : des Case directs enchaines, dont
seul le dernier s'applique (#982). Chaque cas ci-dessous rejoue la situation d'une issue, sur
un exemple aux noms neutres ; deux gardent une decision, le dernier un defaut ancien du message.

Lancer :
    py linting-diva-code/tests/run_all.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
LINT = os.path.abspath(os.path.join(HERE, "..", "scripts", "lint_diva.py"))
PAGE_RS = os.path.abspath(os.path.join(HERE, "..", "..", "coding-diva-advanced", "reference",
                                       "recordsql-advanced.md"))
PAGE_CI = os.path.abspath(os.path.join(HERE, "..", "reference", "rules-ci.md"))


def _plat(texte):
    """Minuscules, sans accents ni accents graves, espaces ramenees a une."""
    t = unicodedata.normalize("NFKD", texte.replace("`", ""))
    return " ".join("".join(c for c in t if not unicodedata.combining(c)).lower().split())


def distingue_les_gestes(texte):
    """Le texte dit que ClearAllCondition retire TOUTES les conditions et RemoveCondition celle de CE
    nom SEULEMENT, chacun dans sa proposition ; ni « celle du zoom », ni « ... ou RemoveCondition) »."""
    t = _plat(texte)
    props = re.split(r"[,;:]|\.(?:\s|$)", t)
    clear = any("clearallcondition" in p and re.search(r"\btoutes\b", p) for p in props)
    remove = any("removecondition" in p and "ce nom" in p and re.search(r"\bseul", p) for p in props)
    return clear and remove and "celle du zoom" not in t and "ou removecondition)" not in t


def ci03(path):
    """Les constats CI03 du linter sur ce fichier."""
    r = subprocess.run([sys.executable, LINT, "--path", path, "--rules", "CI03"],
                       capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    i = out.find("{")
    js = json.loads(out[i:]) if i >= 0 else {}
    tous = []
    for cle in ("errors", "warnings", "infos"):
        tous += js.get(cle) or []
    return [f for f in tous if f.get("rule") == "CI03"]


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp(prefix="ci03_")
    fails = []

    def check(label, cond, detail=""):
        print(("OK   " if cond else "FAIL ") + label + ("" if cond else "  -> " + detail))
        if not cond:
            fails.append(label)

    def f(nom, contenu):
        p = os.path.join(tmp, nom)
        with open(p, "wb") as fh:
            fh.write(contenu.replace("\r\n", "\n").replace("\n", "\r\n").encode("iso-8859-1"))
        return p

    try:
        # --- #765 : accumulation par Ajouter_Condition, injection une fois en fin de routine
        p = f("zz765_sql.dhsp", "\n".join([
            "Public Procedure Construire_Condition_Selection(Nom, Premier)",
            "1 Valeur_Condition S = ' '",
            "BeginP",
            "    If Sel.Code <> ' '",
            "        Rs.Where.equalCode(Sel.Code)",
            "        Ajouter_Condition(Valeur_Condition, 'equalCode')",
            "    EndIf",
            "    If Sel.Famille <> ' '",
            "        Rs.Where.equalFamille(Sel.Famille)",
            "        Ajouter_Condition(Valeur_Condition, 'equalFamille')",
            "    EndIf",
            "    If Sel.Statut <> 0",
            "        Rs.Where.equalStatut(Sel.Statut)",
            "        Ajouter_Condition(Valeur_Condition, 'equalStatut')",
            "    EndIf",
            "    If Sel.Depot <> ' '",
            "        Rs.Where.equalDepot(Sel.Depot)",
            "        Ajouter_Condition(Valeur_Condition, 'equalDepot')",
            "    EndIf",
            "    Rs.Where.AddCondition(Nom, Valeur_Condition)",
            "EndP", ""]))
        r = ci03(p)
        check("#765 -- accumulation Ajouter_Condition + injection finale : aucun CI03",
              r == [], str([x["line"] for x in r]))

        # --- #775 : condition unique, prefixes hors liste blanche anglaise
        p = f("zz775.dhsp", "\n".join([
            "Function Char Libelle_Tarif(Code)",
            "BeginF",
            "    Tarif.Where.Ent_CodeTarif(Code)",
            "    If Tarif.Select() <> 0",
            "        FReturn(Tarif.Lib)",
            "    EndIf",
            "    Prime.Where.PK(Code, 1)",
            "    If Select_Prime(Prime) = 0",
            "        FReturn(Prime.Lib)",
            "    EndIf",
            "    If Code = ' '",
            "        Prime.Where.Ent_Defaut()",
            "    Else",
            "        Prime.Where.Ent_CodePrime(Code)",
            "    EndIf",
            "    Trouve = Select_Prime(Prime)",
            "    Switch2 Code",
            "    Case '1'",
            "        Prime.Where.Ent_Un()",
            "    Case '2'",
            "        Prime.Where.Ent_Deux()",
            "    EndSwitch",
            "    FReturn(Select_Prime(Prime))",
            "EndF", ""]))
        r = ci03(p)
        check("#775 -- Case seul suivi d'une lecture (Ent_, PK), ou un par branche exclusive (If, Switch2) : "
              "aucun CI03", r == [], str([x["line"] for x in r]))

        # --- #777 : Case seul, sans AddCondition, dans une boucle
        p = f("zz777.dhsp", "\n".join([
            "Procedure Charger_Validations",
            "BeginP",
            "    Do Lignes.Next() <> 0",
            "        Etat.Where.PK(Lignes.Id)",
            "        If Etat.Select() <> 0",
            "            Lignes.Etat = Etat.Code",
            "        EndIf",
            "    Wend",
            "EndP", ""]))
        r = ci03(p)
        check("#777 -- Case seul en boucle, sans AddCondition : aucun CI03",
              r == [], str([x["line"] for x in r]))

        # --- #979 : les deux familles du partenaire -- helper, et Case directs hors liste
        p = f("zz979_sql.dhsp", "\n".join([
            "Public Procedure Filtrer(Nom)",
            "1 Valeur_Condition S = ' '",
            "BeginP",
            "    Mvt.Where.Filtre_Client(Sel.Client)",
            "    Ajouter_Condition(Valeur_Condition, 'Filtre_Client')",
            "    Mvt.Where.AddCondition(Nom, Valeur_Condition)",
            "EndP",
            "Function Int Niveau_Existe(Cod)",
            "BeginF",
            "    Niv.Where.Existe_Niveau(Cod)",
            "    FReturn(Niv.Select())",
            "EndF",
            "Function Int Lire_Par_Id(Id)",
            "BeginF",
            "    Ent.Where.Pour_Identifiant(Id)",
            "    Lire_Entete(Ent)",
            "    Ent.Where.Pour_Code(Id)",
            "    FReturn(Ent.Select())",
            "EndF", ""]))
        r = ci03(p)
        check("#979 -- helper maison, Case directs seuls, lecture par un helper maison : aucun CI03",
              r == [], str([x["line"] for x in r]))

        # --- #982 : Case directs enchaines, dans le bloc [diva] d'un masque de surcharge
        p = f("zzez900_sqlu.dhsf", "\n".join([
            ";>xwin4obj                              7.0       20260930000000",
            "[masque]",
            " dernier_id=1000000",
            "[diva]",
            "Function Int Fiche_Deja_Presente(Mail)",
            "BeginF",
            "    Fic.Where.Equal_Code(Mail)",
            "    Fic.Where.Est_Active()",
            "    Fic.Where.Est_Publiee()",
            "    Fic.Where.Autre_Fiche(Sel.Id)",
            "    FReturn(Fic.Select())",
            "EndF",
            "Function Int Fiche_Corrigee(Mail)",
            "BeginF",
            "    Fic.Where.Equal_Code(Mail)",
            "    Fic.Where.AddCondition('Equal_Code')",
            "    Fic.Where.Est_Active()",
            "    Fic.Where.AddCondition('Est_Active')",
            "    FReturn(Fic.Select())",
            "EndF",
            "[/diva]",
            "[diva_base]",
            "Function Int Fiche_Standard(Mail)",
            "BeginF",
            "    Fic.Where.Equal_Code(Mail)",
            "    Fic.Where.Est_Active()",
            "    FReturn(Fic.Select())",
            "EndF",
            "[/diva]", ""]))
        r = ci03(p)
        check("#982 -- 4 Case enchaines sans composition dans le [diva] d'un masque : 1 CI03",
              len(r) == 1 and r[0]["line"] == 10, str([(x["line"], x["message"][:60]) for x in r]))
        check("#982 -- le message dit que seul le dernier s'applique, et nomme les 4 Case",
              bool(r) and "seul le dernier s'applique" in r[0]["message"]
              and all(c in r[0]["message"] for c in ("Equal_Code", "Est_Active",
                                                     "Est_Publiee", "Autre_Fiche")),
              r[0]["message"] if r else "aucun constat")

        # --- Decision : AddCondition repose avec le meme nom ne s'empile pas -- pas de regle
        #     en boucle (verifie par la requete generee : une seule condition)
        p = f("zzboucle.dhsp", "\n".join([
            "Procedure Relire_Articles",
            "BeginP",
            "    Do Lst.Next() <> 0",
            "        Art.Where.Equal_Ref(Lst.Ref)",
            "        Art.Where.AddCondition('Equal_Ref')",
            "        If Art.Select() <> 0",
            "            Lst.Lib = Art.Lib",
            "        EndIf",
            "    Wend",
            "EndP", ""]))
        r = ci03(p)
        page = open(PAGE_RS, encoding="utf-8").read() if os.path.isfile(PAGE_RS) else ""
        check("decision -- AddCondition du meme nom repose en boucle : aucun CI03, et la page "
              "dit que la reutilisation d'un nom ecrase (verifie)",
              r == [] and "trois `AddCondition('Equal_Ref')`" in page,
              "constats=%s, page trouvee=%s" % ([x["line"] for x in r], bool(page)))

        # --- Decision : la pratique recommandee est celle du standard -- vider, poser, AddCondition
        p = f("zzpratique.dhsp", "\n".join([
            "Function Int Lire(Code)",
            "BeginF",
            "    Tarif.Where.Equal_Code(Code)",
            "    Tarif.Where.Equal_Actif(1)",
            "    FReturn(GT_Select_recordSql(Tarif))",
            "EndF", ""]))
        r = ci03(p)
        msg = r[0]["message"] if r else ""
        check("decision -- le message donne la forme du standard (vider, poser, AddCondition)",
              "ClearAllCondition" in msg and "AddCondition('<Case>')" in msg, msg)
        check("decision -- la page recommande la meme pratique",
              "vider l'instance, poser la condition, puis `AddCondition`" in " ".join(page.split()),
              "phrase absente de %s" % os.path.basename(PAGE_RS))

        # --- #612 : RemoveCondition(nom) ne retire que ce nom ; le message et la fiche le mettaient
        # sur le meme plan que ClearAllCondition (« la vider d'abord (... ou RemoveCondition) »)
        fiche = open(PAGE_CI, encoding="utf-8").read() if os.path.isfile(PAGE_CI) else ""
        # La puce « Message » de la fiche CI03, avec ses lignes de suite : un retour a la ligne ne
        # doit pas faire tomber le cas.
        ci03_fiche = fiche.split("## CI03", 1)[1].split("\n## ", 1)[0] if "## CI03" in fiche else ""
        puce, dedans = [], False
        for l in ci03_fiche.splitlines():
            st = l.strip()
            if st.startswith("- **Message**"):
                dedans = True
            elif dedans and (not st or st.startswith(("- ", "#"))):
                break
            if dedans:
                puce.append(st)
        puce = " ".join(" ".join(puce).split())
        # Le SENS, pas un libelle : dans une meme proposition, ClearAllCondition et « toutes » ; dans
        # une autre, RemoveCondition, « ce nom » et « seul(e)/seulement » -- accents et accents graves
        # ignores ; refus d'une portee bornee (« celle du zoom ») et de l'ancienne equivalence.
        check("#612 -- le message distingue ClearAllCondition (toutes) de RemoveCondition (ce nom "
              "seulement), et la fiche CI03 aussi",
              distingue_les_gestes(msg) and distingue_les_gestes(puce),
              "message : %s | fiche : %s" % (msg, puce))

        # --- retrait : la fiche dit le mecanisme, pas le defaut que le partenaire a vecu (#982, #163),
        # qui n'a pas ete reproduit
        ci03_plat = " ".join(ci03_fiche.split())
        check("retrait (#982, #163) -- la fiche CI03 garde le mecanisme (chaque Case direct remplace le "
              "precedent ; l'accumulation sans injection) sans le recit des defauts vecus",
              "**remplace** le precedent" in ci03_plat and "**cloture** le motif" in ci03_plat
              and not re.search(r"[Dd]efaut v[eé]cu|quatre criteres poses|aurait refuse tous les cas",
                                ci03_plat), ci03_plat[:200])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print()
    print("%d echec(s)" % len(fails) if fails else "Tous les cas passent.")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
