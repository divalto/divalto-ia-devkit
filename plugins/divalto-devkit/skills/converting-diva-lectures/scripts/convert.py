# -*- coding: utf-8 -*-
"""Phase 3 : conversion des lectures DIVA (Lectab, seek_, Rewrite_) vers les objets metier.

  py convert.py --src <sources> --out <dossier_sortie> --catalogue <catalogue_cible.json>
                [--catalogue-source <catalogue_version_source.json>]
                [--extensions dhsp,dhsf,dhsi] [--exclude _base.] [--dry-run]

Ecrit en miroir dans --out les seuls fichiers modifies (originaux intacts), plus :
  rapport_conversion.md   synthese, @OMTODO par fichier, points d'attention
  decisions.json          une entree par appel traite (fichier, ligne, regle, action)

Regles appliquees : voir reference/regles.md (R1 a R8, marqueurs ;@OMMIG / ;@OMTODO).
"""
import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import divaparse as dp  # noqa: E402
import regles as R  # noqa: E402
from catalogue import load as load_cat, resolve_fn, recordsql_program  # noqa: E402
from scan import local_constants, signatures_figees  # noqa: E402

CMP_RE = re.compile(r"^\s*(<>|>=|<=|=|<|>)\s*(\d+)\b")
# Programme bibliotheque : module (xxPM), traitement / objet metier (xxTM), include (xxTC).
BIBLIO_RE = re.compile(r"^[a-z0-9]{2}(pm|tm|tc)", re.I)
# Directive deja presente : entre guillemets, entre apostrophes ou sans guillemets, guillemet colle au mot-cle
# ou non, blancs de bord retires (`"x.dhop "`). Le standard X.13 emploie toutes ces formes (lignes `Module`
# des .dhsp : 19 190 entre guillemets, 3 880 entre apostrophes, 794 sans ; `Module"x.dhop"` : 3,
# `Include"x.dhsp"` : 1). Sans guillemets, un blanc reste exige (`Modulex` n'est pas une directive).
MODULE_RE = re.compile(r"""^\s*module(?:\s*"(?P<dq>[^"]+)"|\s*'(?P<sq>[^']+)'|\s+(?P<nu>[^"'\s;]+))""", re.I)
INCLUDE_RE = re.compile(r"""^\s*include(?:\s*"(?P<dq>[^"]+)"|\s*'(?P<sq>[^']+)'|\s+(?P<nu>[^"'\s;]+))""", re.I)
# R8 : appel d'une ancienne fonction de recherche remplacee par le standard.
NOMS_REMPLACES_RE = "|".join(sorted(R.NOMS_REMPLACES))


def nom_declare(m):
    """Le nom d'une directive reconnue par MODULE_RE / INCLUDE_RE, sans ses blancs de bord."""
    return (m.group("dq") or m.group("sq") or m.group("nu")).strip()


# ------------------------------------------------------------------ utilitaires
def pretty(name, args=None):
    """Nom lisible : find_t017 -> Find_T017, update_client -> UpDate_Client.
    Si un parametre porte l'entite (ex. '&CLI', 'FOU'), on reprend son orthographe."""
    if any(c.isupper() for c in name):
        return name
    m = re.match(r"^(give|find|load|seek)_(\w+?)(_record)?$", name)
    if m and args:
        for a in args:
            a2 = a.lstrip("&").strip()
            if a2.lower() == m.group(2):
                return "%s_%s%s" % (m.group(1).capitalize(), a2, "_Record" if m.group(3) else "")
    parts = name.split("_")
    out = []
    for p in parts:
        if re.fullmatch(r"t\d{3}", p):
            out.append(p.upper())
        elif p == "update":
            out.append("UpDate")
        else:
            out.append(p[:1].upper() + p[1:])
    return "_".join(out)


def norm(s):
    return re.sub(r"\s+", "", s).lower().replace("\"", "'").replace("' '", "''")


def is_simple(expr):
    return re.fullmatch(r"[\w.]+(\(\d+\))?", expr.strip()) is not None


def paren(expr):
    return expr if (is_simple(expr) or (expr.startswith("[") and expr.endswith("]"))) else "(%s)" % expr


def bracket_tokens(key):
    """'[a b c]' -> ['a','b','c'] (niveau 0, hors chaines) ou None."""
    k = key.strip()
    if not (k.startswith("[") and k.endswith("]")):
        return None
    m = dp.mask_strings(k)
    depth = 0
    for i, ch in enumerate(m):
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
            if depth == 0 and i != len(m) - 1:
                return None
    inner = k[1:-1]
    mi = dp.mask_strings(inner)
    toks, cur, d = [], "", 0
    for i, ch in enumerate(mi):
        if ch in "([":
            d += 1
        elif ch in ")]":
            d -= 1
        if ch.isspace() and d == 0:
            if cur.strip():
                toks.append(cur.strip())
            cur = ""
        else:
            cur += inner[i]
    if cur.strip():
        toks.append(cur.strip())
    return toks


def key_arity(fn_info, kind):
    args = [a.lstrip("&").strip() for a in fn_info["args"]]
    if kind == "give":
        return len(args) - 1
    n = 0
    for a in args:
        if a.lower() in R.FIND_OPTIONS:
            break
        n += 1
    return n


FIELD_RE = re.compile(r"^([A-Za-z_]\w*(?:\(\w+\))?)\.(\w+)$")


def artind_field(ref_expr):
    """Champ artind correspondant a l'expression de reference : dernier 'Ref' -> 'ArtInd'
    (BB.REFCO -> BB.ARTINDCO, SART.Ref -> SART.ArtInd)."""
    e = ref_expr.strip()
    hits = list(re.finditer(r"ref", e, re.I))
    if not hits or not re.fullmatch(r"[\w.()]+", e):
        return None
    k = hits[-1]
    rep = "ARTIND" if e[k.start():k.end()].isupper() else "ArtInd"
    return e[:k.start()] + rep + e[k.end():]


def deduce_artind(vals):
    """artind deduit seulement si ref (et sref1 / sref2 s'ils sont passes) sont des champs
    du MEME enregistrement (regle validee) ; sinon None."""
    ref = vals.get("ref")
    if not ref:
        return None
    m = FIELD_RE.match(ref.strip())
    if not m or not re.search(r"ref", m.group(2), re.I):
        return None
    rec = m.group(1).lower()
    for p in ("sref1", "sref2"):
        if p in vals:
            ms = FIELD_RE.match(vals[p].strip())
            if not ms or ms.group(1).lower() != rec:
                return None
    return artind_field(ref)


def allcolumns_name(fn_info):
    for a in fn_info["args"]:
        if a.lstrip("&").lower() == "allcolumns":
            return a.lstrip("&")
    return None


def cmp_find(c):
    """Comparaison du code retour de Lectab (0 trouve, 2 non trouve) -> celle de l'objet metier (0 / 1).
    '' sans comparaison, None si non geree."""
    if c is None:
        return ""
    o, v = c
    if v == 2:
        return " <> 0" if o == "=" else (" = 0" if o == "<>" else None)
    if v == 0 and o in ("=", "<>", ">"):
        return " %s 0" % o
    return None


def operandes_logiques(expr):
    """Operandes de premier niveau d'une expression et connecteurs (`and` / `or`) qui les lient."""
    m = dp.mask_strings(expr)
    ops, liens, depth, st = [], set(), 0, 0
    for mm in re.finditer(r"[()\[\]]|(?<![\w.])(and|or)(?![\w.])", m, re.I):
        t = mm.group(0)
        if t in "([":
            depth += 1
        elif t in ")]":
            depth -= 1
        elif depth == 0:
            ops.append(expr[st:mm.start()])
            liens.add(t.lower())
            st = mm.end()
    ops.append(expr[st:])
    res = []
    for o in ops:
        o = o.strip()
        while entoure(o):
            o = o[1:-1].strip()
        res.append(o)
    return res, liens


def entoure(o):
    """Vrai si o est entierement pris dans une paire de parentheses : `(a = 1)`, pas `(a) and (b)`."""
    if not (o.startswith("(") and o.endswith(")")):
        return False
    m, d = dp.mask_strings(o), 0
    for k, ch in enumerate(m):
        if ch in "([":
            d += 1
        elif ch in ")]":
            d -= 1
            if d == 0 and k != len(m) - 1:
                return False
    return True


def garde_ecrite(seg, blank, notblank):
    """Vrai si la condition protege deja l'appel contre la cle blanche : suite de `and` dont un operande
    est `cle <> ' '`, ou suite de `or` dont un operande est `cle = ' '`. Dans les deux cas le resultat ne
    depend plus de l'appel quand la cle est blanche. Un melange de `and` / `or`, ou un autre test de la
    meme cle (`and cle = ' '`), ne protege pas."""
    m = re.match(r"^\s*(if|elsif|while|case|loop|until)\b", seg, re.I)
    if not m:
        return False
    ops, liens = operandes_logiques(seg[m.end():])
    if len(liens) != 1:
        return False
    attendu = norm(notblank) if "and" in liens else norm(blank)
    return any(norm(o) == attendu for o in ops)


# ---------------------------------------------------------------- conversion
class FileConv:
    def __init__(self, path, rel, cat, cat_src, local_names, local_consts=None):
        self.path, self.rel, self.cat, self.cat_src = path, rel, cat, cat_src
        self.local = local_names
        self.local_consts = local_consts or {}
        self.lines, self.eols, self.dom = dp.read_file(path)
        self.ext = rel.rsplit(".", 1)[-1].lower()
        self.is_mask = self.ext in ("dhsf", "dhsi")
        self.prog = os.path.splitext(os.path.basename(rel))[0].lower()
        self.scope = (0, len(self.lines) - 1)
        self.skip_reason = None
        self.ecartes = Counter()     # balise d'un bloc non modifiable -> appels qu'il porte (jamais convertis)
        if self.is_mask:
            blk, why = dp.diva_block(self.lines)
            if blk is None:
                self.skip_reason = why
            else:
                self.scope = (blk[0] + 1, blk[1] - 1)
                self.compter_ecartes()
        self.procs = dp.procedures(self.lines)
        self.new_code = {}
        self.notes = defaultdict(list)
        self.todos = defaultdict(list)
        self.hoist = defaultdict(list)
        self.post = defaultdict(list)
        self.decls = defaultdict(list)
        self.modules, self.includes = set(), set()
        self.lib_subst = []          # (table, champ, [(ligne, debut, fin) des lectures du libelle], Get_Tnnn_Lib)
        self.decisions = []
        self.hooks_needed = set()
        self.seek_convertis = set()  # entites dont un seek_ est remplace : ses <E>_Seek_Av/_Ap ne sont plus appeles
        self.rs_lus = {}             # (en-tete de procedure, entite) -> ligne du Seek_<RecordSql> genere

    def compter_ecartes(self):
        """Appels laisses dans [diva_base] (copie figee du standard) et les variantes [diva_xxx] : jamais
        convertis, et c'est juste -- mais le rapport le dit, sinon une recherche textuelle sur le pack de
        surcharges fait croire a une dette du specifique qui est celle du standard. Meme detection que la
        conversion : ni ligne commentee, ni commentaire de fin de ligne, ni fonction definie dans le lot."""
        motif = r"lectab|seek_\w+|rewrite_\w+|" + NOMS_REMPLACES_RE
        for balise, a, b in dp.blocs_non_modifiables(self.lines):
            for i in range(a + 1, b):
                if dp.is_comment_line(self.lines[i]):
                    continue
                code = dp.split_code_comment(self.lines[i])[0]
                self.ecartes[balise] += sum(1 for c in dp.find_calls(code, motif) if c[3].lower() not in self.local)

    # ----------------------------------------------------------- utilitaires
    def editable(self, i):
        return self.scope[0] <= i <= self.scope[1]

    def hors_diva_intact(self, out):
        """Masque : les lignes avant et apres le bloc [diva] (dont [diva_base], copie figee du standard)
        ressortent a l'identique. Verifie sur le resultat, pas sur l'intention."""
        a, b = self.scope
        avant, apres = self.lines[:a], self.lines[b + 1:]
        return out[:len(avant)] == avant and (not apres or out[len(out) - len(apres):] == apres)

    def fn(self, name):
        r = resolve_fn(self.cat, name)
        return r if (r and r.get("public")) else None

    def fname(self, info, fallback):
        n = info.get("name") or fallback
        if info.get("kind") == "alias":
            n = fallback
        return pretty(n)

    def add_module(self, info):
        prog = (info or {}).get("program")
        if prog and prog != self.prog:
            self.modules.add(prog)

    def decide(self, i, kind, rule, action, detail, target=None):
        self.decisions.append({"fichier": self.rel, "ligne": i + 1, "type": kind, "regle": rule,
                               "action": action, "detail": detail, "cible": target})

    def todo(self, i, kind, rule, text):
        self.todos[i].append(text)
        self.decide(i, kind, rule, "OMTODO", text)

    def nom_remplace(self, i, nom):
        """R8 : ancienne fonction de recherche. Le remplacant n'a pas les memes parametres (un indice article
        insere, des options ajoutees) et leur valeur ne se devine pas : l'appel reste intact, le marqueur
        nomme le remplacant, son objet metier, et dit s'il manque a la cible."""
        remplacant, om = R.NOMS_REMPLACES[nom.lower()]
        absent = "" if self.fn(remplacant) else " ; %s absent de la version cible %s" % (
            remplacant, self.cat.get("version"))
        self.todo(i, "Recherche_", "R8", "%s remplace par %s (%s), parametres differents : a convertir a la main%s"
                  % (nom, remplacant, om, absent))

    def declare(self, proc, text):
        if proc is None or proc.get("begin") is None:
            return False
        lst = self.decls[proc["begin"]]
        if text not in lst:
            lst.append(text)
        return True

    def indent(self, i):
        return re.match(r"^\s*", self.lines[i]).group(0)

    # ------------------------------------------------- analyse d'usage T0nn
    def table_refs(self, code, tname):
        """Lectures/ecritures de Tnnn dans un code : liste de (pos, champ|None, ecriture)."""
        m = dp.mask_strings(code)
        out = []
        for mm in re.finditer(r"(?<![\w.])%s\b(?:\.(\w+))?" % tname, m, re.I):
            field = mm.group(1)
            nxt = m[mm.end():]
            if field is None and re.match(r"\s*\(", nxt):
                continue
            seg_a, _ = dp.statement_segment(code, mm.start())
            before = m[seg_a:mm.start()].strip()
            write = before == "" and re.match(r"\s*=(?!=)", nxt) is not None
            out.append((mm.start(), field, write))
        return out

    def is_table_read_call(self, code, nn):
        return re.search(r"(?<![\w.])(lectab\s*\(\s*%d\s*,|(give|find|load)_t%03d\s*\()" % (nn, nn),
                         dp.mask_strings(code), re.I) is not None

    def code_of(self, i):
        if dp.is_comment_line(self.lines[i]):
            return ""
        return dp.split_code_comment(self.lines[i])[0]

    def dependent_global(self, nn):
        """Vrai si Tnnn est lu quelque part sans avoir ete relu juste avant dans la
        meme procedure (enreg global alimente ailleurs), ou s'il apparait dans la
        description d'un masque (champ lie a Tnnn.xxx hors code)."""
        if not hasattr(self, "_dep"):
            self._dep = {}
        if nn in self._dep:
            return self._dep[nn]
        tname = "T%03d" % nn
        dep = False
        if self.is_mask:
            for i, l in enumerate(self.lines):
                if not self.editable(i) and re.search(r"(?<![\w.])%s\." % tname, l, re.I):
                    if not l.lstrip().startswith(";"):
                        dep = True
                        break
        if not dep:
            # Une lecture de la table ne couvre que la suite de son bloc : apres `endif` / `else` / `case`
            # (ou la fin d'une boucle), on revient a l'etat d'avant le bloc.
            for p in self.procs:
                ins, _, _ = self.structure_proc(p)
                filled, pile = False, []
                for (j, a, b, kw) in ins:
                    if kw in dp.BRANCHES and pile:
                        filled = pile[-1]
                    code = self.code_of(j)
                    events = []
                    for mm in re.finditer(r"(?<![\w.])(lectab\s*\(\s*%d\s*,|(give|find|load)_t%03d\s*\()"
                                          % (nn, nn), dp.mask_strings(code), re.I):
                        if a <= mm.start() < b:
                            events.append((mm.start(), "fill"))
                    for (pos, field, write) in self.table_refs(code, tname):
                        if a <= pos < b:
                            events.append((pos, "write" if write else "read"))
                    for pos, ev in sorted(events):
                        if ev in ("fill", "write"):
                            filled = True
                        elif not filled:
                            dep = True
                            break
                    if dep:
                        break
                    if kw in dp.FERMANTS and pile:
                        filled = pile.pop()
                    if kw in dp.OUVRANTS:
                        pile.append(filled)
                if dep:
                    break
        self._dep[nn] = dep
        return dep

    def structure_proc(self, proc):
        """Instructions de la procedure et blocs qui les englobent (voir dp.structure), en cache."""
        if not hasattr(self, "_struct"):
            self._struct = {}
        if proc["header"] not in self._struct:
            ins = dp.instructions(self.lines, proc["header"] + 1, proc["end"])
            self._struct[proc["header"]] = (ins,) + dp.structure(ins)
        return self._struct[proc["header"]]

    def usage_after(self, proc, i, pos, nn):
        """Lectures de Tnnn que la lecture de la ligne i (appel termine en pos) peut alimenter.

        Suit la structure du code : une relecture ne prend le relais que si elle est sur tous les chemins
        (meme bloc que l'appel, pas dans une condition apres un autre operande) ; une branche soeur
        (`else`, `case` suivant) n'est pas atteinte depuis l'appel ; dans une boucle, tout le corps l'est
        au tour suivant, et une procedure qui contient un `goto` est traitee comme une boucle.
        Les arguments d'une relecture sont lus avant elle.
        Renvoie (champs lus, enreg entier lu, ecriture, positions des lectures de champ
        [(ligne, debut, fin)], lecture placee avant l'appel)."""
        tname = "T%03d" % nn
        ins, pile, fin = self.structure_proc(proc)
        k0 = next((k for k, (j, a, b, _) in enumerate(ins) if j == i and a <= pos <= b), None)
        if k0 is None:
            return set(), True, False, [], False
        lus = []
        conditions = dp.OUVRANTS | {"elsif", "case", "while", "until"}

        def relais(k, depuis):
            """Premiere relecture de la table (ou affectation de l'enreg entier) dans l'instruction k apres
            depuis : (debut, effet) ; ce qui est lu avant `effet` vient encore de la lecture suivie."""
            j, a, b, kw = ins[k]
            code = self.code_of(j)
            res = None
            for (s2, op2, e2, nm2) in dp.find_calls(code, r"lectab|(?:give|find|load)_t%03d" % nn):
                if a <= s2 < b and s2 >= depuis and (nm2.lower() != "lectab"
                                                     or re.match(r"\(\s*%d\s*," % nn, code[op2:])):
                    # dans une condition, seul le premier operande est evalue a coup sur
                    if kw in conditions and not re.fullmatch(r"\s*\w+[\s(]*", code[a:s2]):
                        return None
                    res = (s2, e2 or b)
                    break
            for (p, field, write) in self.table_refs(code, tname):
                if write and field is None and a <= p < b and p >= depuis and (res is None or p < res[0]):
                    res = (p, p)
            return res

        def lire(k, depuis=0, jusqua=None):
            j, a, b, _ = ins[k]
            code = self.code_of(j)
            for (p, field, write) in self.table_refs(code, tname):
                if max(a, depuis) <= p < (b if jusqua is None else min(b, jusqua)):
                    lus.append((j, p, field, write, code))

        def suivre(k, depth, depuis=0):
            """Lit l'instruction k ; vrai si une relecture y prend le relais."""
            r = relais(k, depuis) if depth == 0 else None
            lire(k, depuis, r[1] if r else None)
            return r is not None

        kw0 = ins[k0][3]
        boucles = [o for o in pile[k0] if ins[o][3] in dp.BOUCLES]
        if kw0 in dp.BOUCLES:
            boucles.append(k0)
        elif kw0 == "until":
            boucles += [o for o, f in fin.items() if f == k0]
        if any(x[3] == "goto" for x in ins):
            # `goto` vers un `Label` place avant ou apres : tout le corps peut suivre l'appel
            boucles, fin = [0], dict(fin)
            fin[0] = len(ins) - 1
        if boucles:
            # appel dans une boucle : tout le corps de la boucle la plus externe est atteint
            debut = min(boucles)
            fin_b = fin.get(debut, len(ins) - 1)
            for k in range(debut, fin_b + 1):
                lire(k)
            k, depth = fin_b + 1, 0
        else:
            if suivre(k0, 1 if kw0 in conditions else 0, pos):
                k = len(ins)
            else:
                k = k0 + 1
            depth = 1 if kw0 in dp.OUVRANTS or kw0 in ("elsif", "case") else 0
        while k < len(ins):
            kw = ins[k][3]
            if kw in dp.BRANCHES and depth == 0:
                # branche soeur du bloc qui contient l'appel : on saute jusqu'a son fermant
                d, k = 0, k + 1
                while k < len(ins):
                    if ins[k][3] in dp.OUVRANTS:
                        d += 1
                    elif ins[k][3] in dp.FERMANTS:
                        if d == 0:
                            break
                        d -= 1
                    k += 1
                continue
            if kw in dp.FERMANTS and depth > 0:
                depth -= 1
            if suivre(k, depth):
                break
            if kw in dp.OUVRANTS:
                depth += 1
            k += 1
        fields, whole, writes, positions, avant = set(), False, False, [], False
        for (j, p, field, write, code) in lus:
            if j < i or (j == i and p < pos):
                avant = True
            if write:
                writes = True
            elif field is None:
                whole = True
            else:
                fin_c = p + len(tname) + 1 + len(field)
                if re.match(r"\s*\(", code[fin_c:]):
                    whole = True            # T037.Lib(3) : pas une lecture simple du libelle
                fields.add(field.lower())
                positions.append((j, p, fin_c))
        return fields, whole, writes, positions, avant

    # -------------------------------------------------------- contexte appel
    def context(self, code, s, e):
        seg_a, seg_b = dp.statement_segment(code, s)
        m = dp.mask_strings(code)
        pre = code[seg_a:s]
        cm = CMP_RE.match(m[e:seg_b])
        cmp, cmp_end = (None, e)
        if cm:
            cmp = (cm.group(1), int(cm.group(2)))
            cmp_end = e + cm.end()
        rest = code[cmp_end:seg_b].strip()
        single = len(dp.split_top(code, "|")) == 1
        kw = re.match(r"^\s*(if|elsif|while)\b\s*\(?\s*$", pre, re.I)
        if pre.strip() == "" and rest == "" and cmp is None:
            kind = "bare"
        elif kw:
            kind = "cond_first"
        elif re.match(r"^\s*(if|elsif|while)\b", pre, re.I):
            kind = "cond_other"
        else:
            am = re.match(r"^\s*([A-Za-z_][\w.]*(?:\(\w+\))?)\s*=\s*$", pre)
            kind = "assign" if (am and rest == "" and cmp is None) else "expr"
        return {"seg_a": seg_a, "seg_b": seg_b, "cmp": cmp, "cmp_end": cmp_end, "kind": kind,
                "kw": kw.group(1).lower() if kw else None, "single": single,
                "var": (re.match(r"^\s*([A-Za-z_][\w.]*(?:\(\w+\))?)", pre).group(1)
                        if kind == "assign" else None),
                "seg": code[seg_a:seg_b]}

    # ------------------------------------------------------------- Lectab
    def conv_lectab(self, i, code, call, edits, proc):
        n0 = len(self.decisions)
        self.convertir_lectab(i, code, call, edits, proc)
        if any(d["action"] == "OMMIG" for d in self.decisions[n0:]):
            ctx = self.context(code, call[0], call[2])
            if ctx["kind"] == "assign":
                self.retour_garde(i, proc, ctx)

    def retour_garde(self, i, proc, ctx):
        """`var = Lectab(...)` converti : var vaut desormais 1 si non trouve, Lectab renvoyait 2. Les
        comparaisons de var a une valeur non nulle, plus loin dans la procedure, sont signalees."""
        if proc is None:
            return
        var = ctx["var"]
        rx = re.compile(r"(?<![\w.])%s\s*(<>|>=|<=|=|<|>)\s*(\d+)\b" % re.escape(var), re.I)
        ins, _, _ = self.structure_proc(proc)
        for (j, a, b, _) in ins:
            if j < i or (j == i and a < ctx["seg_b"]):
                continue
            c = self.code_of(j)
            m = dp.mask_strings(c)
            for mm in rx.finditer(m, a, b):
                # comparaison a 0 : inchangee ; `var = 2` en tete d'instruction : une affectation
                if int(mm.group(2)) == 0 or not m[a:mm.start()].strip():
                    continue
                self.todo(j, "Lectab", "R1", "%s recoit ligne %d le code retour de l'objet metier (1 si non trouve, "
                          "Lectab renvoyait 2) : `%s` a revoir" % (var, i + 1, c[mm.start():mm.end()].strip()))

    def convertir_lectab(self, i, code, call, edits, proc):
        s, op, e, nm = call
        args = dp.call_args(code, op, e)
        if len(args) < 2:
            return self.todo(i, "Lectab", "R1", "Lectab a moins de 2 arguments : a convertir a la main")
        notes = []
        if re.fullmatch(r"\d+", args[0]):
            nn = int(args[0])
        else:
            cname = args[0].strip().lower()
            vals = self.cat.get("consts", {}).get(cname, [])
            svals = (self.cat_src or {}).get("consts", {}).get(cname, [])
            if cname in self.local_consts:
                nn = self.local_consts[cname]
            elif len(svals) == 1:
                nn = svals[0]
            elif len(vals) == 1:
                nn = vals[0]
            else:
                return self.todo(i, "Lectab", "R1", "numero de table non litteral (%s) : a convertir a la main" % args[0])
            notes.append("table %s = %d" % (args[0].strip(), nn))
        key = args[1]
        err = args[2].strip() if len(args) > 2 else ""
        dt = args[3].strip() if len(args) > 3 else ""
        if err in ("", "' '", '" "', "''", "0"):
            mode = "give"
        elif re.fullmatch(r"\d+", err):
            mode = "find"
            # Find_Tnnn emet toujours le message 1100 + nn (code en dur dans Find_Tnnn_PK) : un autre
            # numero ne serait plus affiche.
            if int(err) != 1100 + nn:
                return self.todo(i, "Lectab", "R1", "numero d'erreur %s : Find_T%03d emettrait %d, pas %s ; "
                                 "Give_ + message %s a la main, ou Find_ si le message standard convient"
                                 % (err, nn, 1100 + nn, err, err))
        else:
            return self.todo(i, "Lectab", "R1", "numero d'erreur variable (%s) : Give_ si silencieux, Find_ sinon" % err)
        dated = dt not in ("", "' '", '" "', "''")
        if dated and nn != R.TABLE_DATEE:
            notes.append("4e argument date ignore (sans effet hors table %d)" % R.TABLE_DATEE)
            dated = False
        toks = bracket_tokens(key)
        if toks is not None:
            if any(t[:1] in "*!=" for t in toks):
                return self.todo(i, "Lectab", "R1", "cle entre crochets avec remplissage (%s) : a convertir a la main" % key)
            segs = toks
        else:
            segs = [key[a:b].strip() for a, b in dp.split_top(key, "&")]
        tn = "t%03d" % nn
        give, find = self.fn("give_" + tn), self.fn("find_" + tn)
        tgt = find if mode == "find" else give
        if tgt is None:
            return self.todo(i, "Lectab", "R1", "%s_%s absent de la cible : a convertir a la main"
                             % ("Find" if mode == "find" else "Give", tn.upper()))
        ar = key_arity(tgt, mode)
        if ar != len(segs):
            if len(segs) == 1 and ar > 1:
                return self.todo(i, "Lectab", "R1", "cle concatenee dans une seule expression (%s) : la separer en %d champs %s"
                                 % (key, ar, [a.lstrip("&") for a in tgt["args"][(1 if mode == "give" else 0):][:ar]]))
            return self.todo(i, "Lectab", "R1", "cle en %d morceaux pour %d champs attendus par %s"
                             % (len(segs), ar, pretty(tgt["name"], tgt["args"])))
        ctx = self.context(code, s, e)
        if re.search(r":=\s*$", code[ctx["seg_a"]:s]):
            return self.todo(i, "Lectab", "R1bis" if mode == "give" else "R1",
                             "code retour garde par := : Lectab renvoyait 2 si non trouve, Find_ / Give_ "
                             "renvoient 1 ; a convertir a la main avec les tests de la variable")
        TN = "T%03d" % nn
        # expression de cle blanche (comportement Lectab X.3)
        if nn in R.TABLES_CLE_NUM:
            blank, notblank = "%s = 0" % paren(segs[0]), "%s <> 0" % paren(segs[0])
        else:
            base = segs[1:] if nn in R.TABLES_PREFIXE else segs
            if not base:
                return self.todo(i, "Lectab", "R1", "cle sans partie apres le prefixe : a convertir a la main")
            bx = paren(base[0]) if len(base) == 1 else "[%s]" % " ".join(base)
            blank, notblank = "%s = ' '" % bx, "%s <> ' '" % bx
        guard_present = garde_ecrite(ctx["seg"], blank, notblank)
        give_call = "%s(%s, %s)" % (pretty(give["name"], give["args"]) if give else "", (give["args"][0].lstrip("&") if give else TN),
                                     ", ".join(segs)) if give else None
        cmp = ctx["cmp"]
        # Give_ vide l'enreg en cas d'echec : une garde ecrite apres l'appel et qui lit la cle dans ce meme
        # enreg serait toujours vraie.
        cle_relue = re.search(r"(?<![\w.])%s\b" % TN, blank, re.I) is not None

        def garde_impossible(proposition):
            return self.todo(i, "Lectab", "R1bis", "cle lue dans %s, que %s vide en cas d'echec : la garde `%s` ne peut "
                             "pas suivre l'appel ; la placer avant, ou %s seul si la cle n'est jamais blanche ici"
                             % (TN, pretty(give["name"], give["args"]), blank, proposition))

        if dated:
            return self.conv_lectab_datee(i, code, call, edits, proc, ctx, mode, segs, key, dt, give, find, blank)

        if mode == "give":
            self.add_module(give)
            if cmp is None:
                if ctx["kind"] == "bare":
                    edits.append((s, e, give_call))
                    self.decide(i, "Lectab", "R1bis", "OMMIG", "Give_ (instruction seule, garde inutile)", give_call)
                    self.notes[i].append("R1bis Lectab(%d) -> %s" % (nn, pretty(give["name"], give["args"])))
                elif ctx["kind"] == "assign" and ctx["single"]:
                    if cle_relue:
                        return garde_impossible("`%s = %s`" % (ctx["var"], give_call))
                    edits.append((s, e, give_call))
                    self.post[i].append("if %s | %s = 0 | endif" % (blank, ctx["var"]))
                    self.decide(i, "Lectab", "R1bis", "OMMIG", "Give_ + garde cle blanche apres affectation", give_call)
                    self.notes[i].append("R1bis Lectab(%d) -> %s + garde cle blanche (non trouve : 1 au lieu de 2)"
                                         % (nn, pretty(give["name"], give["args"])))
                else:
                    return self.todo(i, "Lectab", "R1bis", "Lectab silencieux dans un contexte non gere : %s + garde cle blanche"
                                     % give_call)
            else:
                o, v = cmp
                if (o == "=" and v == 0) or (o == "<>" and v == 2):
                    seul, garde = "%s = 0" % give_call, "or %s" % blank
                elif (o in ("<>", ">") and v == 0) or (o == "=" and v == 2):
                    seul, garde = "%s <> 0" % give_call, "and %s" % notblank
                else:
                    return self.todo(i, "Lectab", "R1bis", "comparaison %s %d non geree : %s" % (o, v, give_call))
                if guard_present:
                    rep = seul
                elif cle_relue:
                    return garde_impossible("`%s`" % seul)
                else:
                    rep = "(%s %s)" % (seul, garde)
                edits.append((s, ctx["cmp_end"], rep))
                self.decide(i, "Lectab", "R1bis", "OMMIG",
                            "Give_ %s garde" % ("sans (deja presente)" if guard_present else "avec"), rep)
                self.notes[i].append("R1bis Lectab(%d) -> %s%s" % (nn, pretty(give["name"], give["args"]),
                                                                  "" if guard_present else " + garde cle blanche"))
            for n in notes:
                self.notes[i].append(n)
            return

        # ---- mode Find_
        self.add_module(find)
        cmpt = cmp_find(cmp)
        if cmp is not None and cmpt is None:
            return self.todo(i, "Lectab", "R1", "comparaison %s %d non geree : %s" % (cmp[0], cmp[1], pretty(find["name"], find["args"])))
        fields, whole, writes, lib_pos, avant = (set(), False, False, [], False)
        if proc is not None:
            fields, whole, writes, lib_pos, avant = self.usage_after(proc, i, e, nn)
        dep = self.dependent_global(nn)
        libinfo = self.fn("get_%s_lib" % tn)
        libfield = self.cat.get("libfield", {}).get("get_%s_lib" % tn)
        # lecture placee avant l'appel (corps de boucle, tour suivant) : pas de substitution en arriere
        if dep or whole or writes or avant or (fields and not (libinfo and libfield and fields == {libfield.lower()})):
            usage = "full"
        elif fields:
            usage = "lib"
        else:
            usage = "plain"
        if usage == "full":
            acn = allcolumns_name(find)
            if not acn:
                return self.todo(i, "Lectab", "R2", "%s sans parametre allcolumns : a convertir a la main" % pretty(find["name"], find["args"]))
            fcall = "%s(%s, %s = true)" % (pretty(find["name"], find["args"]), ", ".join(segs), acn)
            getrec = self.fn("get_%s_record" % tn)
            grn = pretty(getrec["name"], getrec["args"]) if getrec else "Get_%s_Record" % TN
            why = ("enreg global lu ailleurs" if dep else "enreg modifie ensuite" if writes else
                   "lu avant l'appel, au tour suivant (boucle ou goto)" if avant else
                   "champs lus : %s" % ", ".join(sorted(fields)) if fields else "enreg utilise")
            if ctx["kind"] == "bare":
                edits.append((s, e, "%s | %s = %s()" % (fcall, TN, grn)))
            elif ctx["kind"] == "assign":
                edits.append((s, e, fcall))
                edits.append((ctx["seg_b"], ctx["seg_b"], " | %s = %s()" % (TN, grn)))
            elif ctx["kind"] == "cond_first" and ctx["kw"] == "if" and ctx["seg_a"] == 0:
                if not self.declare(proc, "1\t%s\t\t%s\t\t%s" % (R.VAR_STATUT, R.VAR_STATUT_DECL, R.MARQ_OK)):
                    return self.todo(i, "Lectab", "R2", "appel hors procedure : %s + %s() a placer a la main" % (fcall, grn))
                self.hoist[i] += ["%s = %s" % (R.VAR_STATUT, fcall), "%s = %s()" % (TN, grn)]
                edits.append((s, ctx["cmp_end"], R.VAR_STATUT + (cmpt or " = 0" if cmp else "")))
            else:
                return self.todo(i, "Lectab", "R2", "Find_ + Get_Record non insere dans ce contexte : %s puis %s = %s()"
                                 % (fcall, TN, grn))
            self.decide(i, "Lectab", "R2", "OMMIG", "Find_ allcolumns + Get_Record (%s)" % why, fcall)
            self.notes[i].append("R1/R2 Lectab(%d) -> %s + %s (%s)" % (nn, pretty(find["name"], find["args"]), grn, why))
        else:
            fcall = "%s(%s)" % (pretty(find["name"], find["args"]), ", ".join(segs))
            edits.append((s, ctx["cmp_end"], fcall + (cmpt or "")))
            if usage == "lib":
                self.add_module(libinfo)
                self.lib_subst.append((nn, libfield, lib_pos, pretty(libinfo["name"], libinfo["args"])))
                self.decide(i, "Lectab", "R2", "OMMIG", "Find_ + Get_Lib (seul le libelle est lu)", fcall)
                self.notes[i].append("R1/R2 Lectab(%d) -> %s (libelle via %s)" % (nn, pretty(find["name"], find["args"]), pretty(libinfo["name"], libinfo["args"])))
            else:
                self.decide(i, "Lectab", "R1", "OMMIG", "Find_ (enreg non lu ensuite)", fcall)
                self.notes[i].append("R1 Lectab(%d) -> %s" % (nn, pretty(find["name"], find["args"])))
        for n in notes:
            self.notes[i].append(n)

    def conv_lectab_datee(self, i, code, call, edits, proc, ctx, mode, segs, key, dt, give, find, blank):
        s, op, e, nm = call
        TN = "T%03d" % R.TABLE_DATEE
        # Le depliage est hisse avant la ligne : seulement si la lecture ouvre la ligne, sinon il sortirait
        # d'un `if ... | ... | endif` ecrit sur une ligne.
        if ctx["seg_a"] != 0 or not (ctx["kind"] == "assign" or (ctx["kind"] == "cond_first" and ctx["kw"] == "if")):
            return self.todo(i, "Lectab", "R7", "Lectab date (table 64) dans un contexte non gere : deplier a la main")
        cond = "" if ctx["kind"] == "assign" else cmp_find(ctx["cmp"])
        if cond is None:
            return self.todo(i, "Lectab", "R7", "Lectab date (table 64), comparaison %s %d non geree : deplier a la main"
                             % ctx["cmp"])
        if mode == "give" and re.search(r"(?<![\w.])%s\b" % TN, blank, re.I):
            return self.todo(i, "Lectab", "R7", "Lectab date (table 64), cle lue dans %s que la lecture vide en cas "
                             "d'echec : garde de cle blanche a placer avant, deplier a la main" % TN)
        if not self.declare(proc, "1\t%s\t\t%s\t\t%s" % (R.VAR_STATUT, R.VAR_STATUT_DECL, R.MARQ_OK)):
            return self.todo(i, "Lectab", "R7", "Lectab date hors procedure : deplier a la main")
        V = R.VAR_STATUT
        h = []
        if mode == "find":
            acn = allcolumns_name(find) or "allcolumns"
            h.append("%s = %s(%s, %s = true)" % (V, pretty(find["name"], find["args"]), ", ".join(segs), acn))
            h.append("%s = Get_%s_Record()" % (TN, TN))
            self.add_module(find)
        else:
            h.append("%s = %s(%s, %s)" % (V, pretty(give["name"], give["args"]), give["args"][0].lstrip("&"), ", ".join(segs)))
            h.append("if %s | %s = 0 | endif" % (blank, V))
            self.add_module(give)
        h.append("if %s = 0 and %s.HsDt <> ' ' and %s > %s.HsDt" % (V, TN, dt, TN))
        if mode == "find":
            h.append("\tMes_Alert(%d, %s)" % (R.MSG_VALIDITE_T064, key))
            h.append("\tHarmony.Retour = Xmenext_Traitement_Avant")
        h.append("\t%s = 1" % V)
        h.append("endif")
        self.hoist[i] += h
        if ctx["kind"] == "assign":
            edits.append((s, e, V))
        else:
            # `if Lectab(...)` sans comparaison : vrai si la lecture echoue, comme `if OMMIG_St`
            edits.append((s, ctx["cmp_end"], V + cond))
        self.decide(i, "Lectab", "R7", "OMMIG", "Lectab date table 64 deplie (validite HsDt)", h[0])
        self.notes[i].append("R7 Lectab(64, date) deplie : lecture + controle de validite HsDt")

    # --------------------------------------------------------------- seek_
    def seek_rewrite_pairs(self, proc):
        """Entites ayant un Rewrite_ apres un seek_ dans la procedure : {entite: [lignes rewrite]}."""
        res = defaultdict(list)
        if proc is None:
            return res
        first_seek = {}
        for j in range(proc["header"], proc["end"] + 1):
            code = self.code_of(j)
            if not code:
                continue
            for (s, op, e, nm) in dp.find_calls(code, r"seek_\w+"):
                ent = nm.lower()[5:]
                first_seek.setdefault(ent, j)
            for (s, op, e, nm) in dp.find_calls(code, r"rewrite_\w+"):
                ent = nm.lower()[8:]
                if ent in first_seek and first_seek[ent] <= j:
                    res[ent].append(j)
            for (s, e2, nm) in dp.find_bare_names(code, r"rewrite_\w+"):
                ent = nm.lower()[8:]
                if ent in first_seek and first_seek[ent] <= j:
                    res[ent].append(j)
        return res

    def rs_info(self, ent):
        lr = self.fn("load_%s_record" % ent)
        if not lr or len(lr["args"]) < 1:
            return None, "Load_%s_Record absent de la cible" % ent.upper()
        rs = lr["args"][0].lstrip("&").strip()
        rec = lr["args"][1].lstrip("&").strip() if len(lr["args"]) > 1 else ent.upper()
        seek_rs = self.fn("seek_" + rs.lower())
        upd = self.fn("update_" + rs.lower())
        decl_prog = recordsql_program(self.cat, "declaration_" + rs.lower())
        missing = [n for n, v in (("Seek_" + rs, seek_rs), ("UpDate_" + rs, upd), ("Declaration_" + rs, decl_prog)) if not v]
        if missing:
            return None, "absent(s) de la cible : %s" % ", ".join(missing)
        return {"rs": rs, "rec": rec, "lr": lr, "seek": seek_rs, "upd": upd, "decl_prog": decl_prog,
                "inst": R.PREFIXE_INSTANCE + rs}, None

    def use_rs(self, proc, info):
        ok = self.declare(proc, "Declaration_%s\t%s\t%s" % (info["rs"], info["inst"], R.MARQ_OK))
        self.includes.add(info["decl_prog"])
        self.add_module(info["seek"])
        self.add_module(info["upd"])
        return ok

    def conv_seek(self, i, code, call, edits, proc, pairs):
        s, op, e, nm = call
        ent = nm.lower()[5:]
        if e is None:
            return self.todo(i, "seek_", "R3bis", "%s sur plusieurs lignes : a convertir a la main" % nm)
        args = dp.call_args(code, op, e)
        info = self.seek_bibliotheque("seek_" + ent)
        if info:
            n0 = len(self.decisions)
            self.conv_seek_survivant(i, code, call, edits, ent, args, info)
            # Fonction conservee mais passee dans un autre programme (ex. Seek_Article : gtpmficsql -> gttmchkart) :
            # comme pour tout objet metier introduit (R4), le Module du programme cible est declare.
            src = resolve_fn(self.cat_src, "seek_" + ent) if self.cat_src else None
            if src and src.get("program") and info.get("program") and src["program"] != info["program"] \
                    and any(d["action"] != "OMTODO" for d in self.decisions[n0:]):
                self.add_module(info)
                quoi = "%s passe de %s a %s : Module ajoute" % (nm, src["program"], info["program"])
                self.notes[i].append(quoi)
                for d in self.decisions[n0:]:
                    d["detail"] += " ; " + quoi
            return
        # wrapper disparu (absent ou prive dans la cible, ou seulement dans un programme principal)
        rew_lines = [j for j in pairs.get(ent, []) if j > i or j == i]
        rew_info = resolve_fn(self.cat, "rewrite_" + ent)
        if rew_lines and not (rew_info and rew_info.get("public")):
            return self.conv_seek_maj(i, code, call, edits, proc, ent, args)
        d = R.SEEK_DISPARUS.get(ent)
        if d and d.get("todo"):
            return self.todo(i, "seek_", "R3bis", d["todo"])
        if d and d.get("cible"):
            tgt = self.fn(d["cible"])
            if not tgt:
                return self.todo(i, "seek_", "R3bis", "%s disparu ; %s absent de la cible" % (nm, pretty(d["cible"])))
            if d["args"] == "aucun":
                newc = "%s()" % pretty(tgt["name"], tgt["args"])
                dropped = [a for a in args if a.strip() not in ("", "0")]
                if dropped:
                    self.notes[i].append("arguments abandonnes : %s" % ", ".join(dropped))
            elif d["args"] == "premier":
                k = 0
                src = resolve_fn(self.cat_src, "seek_" + ent) if self.cat_src else None
                if src and src["args"] and src["args"][0].startswith("&"):
                    k = 1
                if len(args) <= k or dp.split_named(args[k])[0]:
                    return self.todo(i, "seek_", "R3bis", "%s sans argument dossier positionnel : a convertir a la main" % nm)
                newc = "%s(%s)" % (pretty(tgt["name"], tgt["args"]), args[k])
                dropped = [a for a in args[k + 1:] if a.strip() not in ("", "0")]
                if dropped:
                    self.notes[i].append("arguments abandonnes : %s" % ", ".join(dropped))
            else:
                newc = "%s(%s)" % (pretty(tgt["name"], tgt["args"]), ", ".join(args))
            edits.append((s, e, newc))
            self.add_module(tgt)
            self.seek_convertis.add(ent)
            self.decide(i, "seek_", "R3bis", "OMMIG", "%s disparu -> %s (correspondance standard)" % (nm, pretty(tgt["name"], tgt["args"])), newc)
            self.notes[i].append("R3bis %s -> %s" % (nm, pretty(tgt["name"], tgt["args"])))
            return
        g = self.fn("give_" + ent)
        if g:
            if len(args) > len(g["args"]) - 1:
                return self.todo(i, "seek_", "R3bis", "%s disparu ; %s attend %d argument(s) apres l'instance"
                                 % (nm, pretty(g["name"], g["args"]), len(g["args"]) - 1))
            inst = g["args"][0].lstrip("&")
            newc = "%s(%s%s)" % (pretty(g["name"], g["args"]), inst, "".join(", " + a for a in args))
            edits.append((s, e, newc))
            self.add_module(g)
            self.seek_convertis.add(ent)
            self.decide(i, "seek_", "R3bis", "OMMIG", "%s disparu -> %s" % (nm, pretty(g["name"], g["args"])), newc)
            self.notes[i].append("R3bis %s -> %s (remplit %s)" % (nm, pretty(g["name"], g["args"]), inst))
            return
        return self.todo(i, "seek_", "R3bis", "%s absent de la cible et aucun Give_%s : equivalent a trouver" % (nm, ent.upper()))

    def seek_bibliotheque(self, nom):
        """Definition publique de nom dans un programme bibliotheque de la cible (xxPM, xxTM, xxTC : modules,
        objets metier), ou None. Une fonction publique d'un programme principal (xxPP...) ne compte pas : en
        X.5, Seek_Tiers a quitte gtpmfic pour rcpp050_sql, et l'appel est a traiter comme disparu."""
        r = resolve_fn(self.cat, nom)
        if not (r and r.get("public")):
            return None
        if BIBLIO_RE.match(r.get("program") or ""):
            return r
        for d in self.cat.get("functions", {}).get(nom.lower(), []):
            if d.get("decla") == "public" and BIBLIO_RE.match(d.get("program") or ""):
                return dict(d, kind="function", ambiguous=False, public=True)
        return None

    def conv_seek_survivant(self, i, code, call, edits, ent, args, info):
        s, op, e, nm = call
        sig = [a.lstrip("&").lower() for a in info["args"]]
        if self.cat_src:
            src = resolve_fn(self.cat_src, "seek_" + ent)
            if src and src.get("public"):
                if [a.lstrip("&").lower() for a in src["args"]] == sig:
                    self.decide(i, "seek_", "R3bis", "garde", "%s : signature identique en source et cible" % nm)
                    return
                return self.remap_seek(i, call, edits, nm, args, src, info)
        pos = [a for a in args if not dp.split_named(a)[0]]
        named = [(dp.split_named(a)[0], a) for a in args if dp.split_named(a)[0]]
        drop = [a for (n, a) in named if n.lower() not in sig]
        if len(pos) > len(sig):
            return self.todo(i, "seek_", "R3bis", "%s : %d arguments pour la signature cible (%s)"
                             % (nm, len(pos), ", ".join(info["args"])))
        if not self.cat_src and ent in R.SEEK_SIGNATURE_CHANGEE and len(pos) < len(sig):
            src = dict(info, args=[a for a in info["args"] if a.lstrip("&").lower() != "artind"])
            return self.remap_seek(i, call, edits, nm, args, src, info)
        if drop:
            keep = [a for a in args if a not in drop]
            newc = "%s(%s)" % (nm, ", ".join(keep))
            edits.append((s, e, newc))
            self.decide(i, "seek_", "R3bis", "OMMIG", "argument(s) nomme(s) absent(s) de la signature retire(s)", newc)
            self.notes[i].append("R3bis %s : retire %s (absent de la signature cible)" % (nm, ", ".join(drop)))
        else:
            self.decide(i, "seek_", "R3bis", "garde", "%s existe dans la cible : inchange" % nm)

    def remap_seek(self, i, call, edits, nm, args, src, tgt):
        """Remet les arguments en correspondance par nom de parametre (signature source -> cible)."""
        s, op, e, _ = call
        sa = [a.lstrip("&") for a in src["args"]]
        ta = [a.lstrip("&") for a in tgt["args"]]
        sl, tl = [a.lower() for a in sa], [a.lower() for a in ta]
        vals, k = {}, 0
        for a in args:
            n, v = dp.split_named(a)
            if n:
                vals[n.lower()] = v
                continue
            if k >= len(sl):
                return self.todo(i, "seek_", "R3bis", "%s : plus d'arguments que la signature source (%s)"
                                 % (nm, ", ".join(src["args"])))
            if a.strip():
                vals[sl[k]] = a
            k += 1
        if sa and ta and src["args"][0].startswith("&") and tgt["args"][0].startswith("&") and sl[0] != tl[0]:
            if sl[0] in vals:
                vals[tl[0]] = vals.pop(sl[0])
            sl = [tl[0]] + sl[1:]
        added = [ta[j] for j, p in enumerate(tl) if p not in sl]
        missing = [p for p in added if p.lower() not in vals]
        deduced = None
        if missing and all(p.lower() == "artind" for p in missing):
            deduced = deduce_artind(vals)
            if deduced:
                vals["artind"] = deduced
                missing = []
        dropped = ["%s=%s" % (sa[j], vals[p]) for j, p in enumerate(sl) if p not in tl and p in vals]
        out, gap = [], False
        for j, p in enumerate(tl):
            if p in vals:
                out.append(("%s = %s" % (ta[j], vals[p])) if gap else vals[p])
            else:
                gap = True
        newc = "%s(%s)" % (nm, ", ".join(out))
        if missing:
            prop = ""
            if all(p.lower() == "artind" for p in missing) and vals.get("ref"):
                guess = artind_field(vals["ref"])
                if guess:
                    v2 = dict(vals, artind=guess)
                    out2, gap2 = [], False
                    for j, p in enumerate(tl):
                        if p in v2:
                            out2.append(("%s = %s" % (ta[j], v2[p])) if gap2 else v2[p])
                        else:
                            gap2 = True
                    prop = " ; proposition : %s(%s) (ref hors enregistrement, ou ref/sref1/sref2 sur des enregistrements differents)" % (nm, ", ".join(out2))
            return self.todo(i, "seek_", "R3bis", "signature modifiee %s(%s) -> (%s) : nouveau(x) parametre(s) %s a "
                             "renseigner%s" % (nm, ", ".join(src["args"]), ", ".join(tgt["args"]), ", ".join(missing),
                                               prop or " ; appel sans eux : %s" % newc))
        if dp.mask_strings(", ".join(out)).replace(" ", "") == dp.mask_strings(", ".join(args)).replace(" ", ""):
            self.decide(i, "seek_", "R3bis", "garde", "%s : arguments compatibles avec la signature cible" % nm)
            return
        edits.append((s, e, newc))
        self.decide(i, "seek_", "R3bis", "OMMIG", "arguments remis en correspondance avec la signature cible", newc)
        self.notes[i].append("R3bis %s : signature (%s) -> (%s)%s%s" % (
            nm, ", ".join(src["args"]), ", ".join(tgt["args"]),
            (" ; retire " + ", ".join(dropped)) if dropped else "",
            (" ; artind deduit = %s (meme enregistrement que ref/sref)" % deduced) if deduced else ""))

    def conv_seek_maj(self, i, code, call, edits, proc, ent, args):
        s, op, e, nm = call
        info, why = self.rs_info(ent)
        if not info:
            return self.todo(i, "seek_", "R3", "%s suivi de Rewrite_%s : schema recordSQL impossible (%s)" % (nm, ent.upper(), why))
        nkey = len(info["seek"]["args"]) - 1
        if len(args) != nkey:
            return self.todo(i, "seek_", "R3", "%s : %d argument(s), %s en attend %d apres l'instance"
                             % (nm, len(args), pretty(info["seek"]["name"], info["seek"]["args"]), nkey))
        ctx = self.context(code, s, e)
        newc = "%s(%s%s)" % (pretty(info["seek"]["name"], info["seek"]["args"]), info["inst"], "".join(", " + a for a in args))
        copy = "%s = %s.%s" % (info["rec"], info["inst"], info["rec"])
        if ctx["kind"] in ("bare", "assign"):
            edits.append((s, e, newc))
            edits.append((ctx["seg_b"], ctx["seg_b"], " | " + copy))
        elif ctx["kind"] == "cond_first" and ctx["kw"] == "if" and ctx["cmp"] == ("=", 0):
            edits.append((s, e, newc))
            segs = dp.split_top(code, "|")
            if len(segs) > 1:
                edits.append((ctx["seg_b"], ctx["seg_b"], " | " + copy))
            else:
                self.post[i].append("\t" + copy)
        else:
            return self.todo(i, "seek_", "R3", "%s suivi de Rewrite_%s : contexte non gere (%s puis %s)"
                             % (nm, ent.upper(), newc, copy))
        if not self.use_rs(proc, info):
            return self.todo(i, "seek_", "R3", "appel hors procedure : declarer %s a la main" % info["inst"])
        self.rs_lus.setdefault((proc["header"], ent), i)
        self.seek_convertis.add(ent)
        self.decide(i, "seek_", "R3", "OMMIG", "lecture avant mise a jour -> recordSQL", newc)
        self.notes[i].append("R3 %s -> %s + copie dans %s" % (nm, pretty(info["seek"]["name"], info["seek"]["args"]), info["rec"]))

    # ------------------------------------------------------------ Rewrite_
    def conv_rewrite(self, i, code, s, e, nm, args, edits, proc, pairs):
        ent = nm.lower()[8:]
        info0 = resolve_fn(self.cat, "rewrite_" + ent)
        if info0 and info0.get("public"):
            self.decide(i, "Rewrite_", "R5", "garde", "%s existe dans la cible : inchange" % nm)
            return
        ctx = self.context(code, s, e)
        if ctx["seg"].strip().lower() != code[s:e].strip().lower():
            return self.todo(i, "Rewrite_", "R5", "%s n'est pas une instruction seule : a convertir a la main" % nm)
        info, why = self.rs_info(ent)
        if not info:
            return self.todo(i, "Rewrite_", "R5", "%s disparu de la cible ; schema recordSQL impossible (%s)" % (nm, why))
        maj = ""
        if args:
            maj = ", " + args[0]
        upd = "%s(%s%s)" % ("UpDate_" + info["rs"], info["inst"], maj)
        # R3 seulement si la lecture de la procedure a bien ete convertie en Seek_<RecordSql> sur l'instance :
        # une lecture laissee en TODO, ou un seek_ conserve, ne remplit pas l'instance -> relecture R5.
        lu = self.rs_lus.get((proc["header"] if proc else -1, ent))
        paired = i in pairs.get(ent, []) and lu is not None and lu <= i
        if paired:
            rep = "%s.%s = %s | %s" % (info["inst"], info["rec"], info["rec"], upd)
            rule, det = "R3", "Rewrite_ apres lecture -> UpDate_ sur l'instance recordSQL"
        else:
            rep = "%s(%s, %s) | %s.%s = %s | %s" % (pretty(info["lr"]["name"], info["lr"]["args"]), info["inst"], info["rec"],
                                                   info["inst"], info["rec"], info["rec"], upd)
            if i in pairs.get(ent, []):
                rule, det = "R5", "Rewrite_ apres une lecture non convertie en Seek_%s -> Load_Record + UpDate_" % info["rs"]
            else:
                rule, det = "R5", "Rewrite_ orphelin -> Load_Record + UpDate_"
            self.add_module(info["lr"])
        edits.append((s, e, rep))
        if not self.use_rs(proc, info):
            return self.todo(i, "Rewrite_", rule, "appel hors procedure : declarer %s a la main" % info["inst"])
        self.hooks_needed.add(ent)
        self.decide(i, "Rewrite_", rule, "OMMIG", det, rep)
        self.notes[i].append("%s %s -> %s" % (rule, nm, "UpDate_" + info["rs"]))

    # ------------------------------------------------------------ par ligne
    def process(self):
        if self.skip_reason:
            return
        pairs_cache = {}
        for i in range(self.scope[0], self.scope[1] + 1):
            line = self.lines[i]
            if dp.is_comment_line(line):
                continue
            code, comment = dp.split_code_comment(line)
            if not code.strip():
                continue
            proc = dp.proc_at(self.procs, i)
            if proc is not None and proc["header"] == i:
                continue
            pk = proc["header"] if proc else -1
            if pk not in pairs_cache:
                pairs_cache[pk] = self.seek_rewrite_pairs(proc)
            pairs = pairs_cache[pk]
            for c in dp.find_calls(code, NOMS_REMPLACES_RE):
                if c[3].lower() not in self.local:
                    self.nom_remplace(i, c[3])
            edits = []
            calls = []
            if "lectab" not in self.local:
                calls += [("L", c) for c in dp.find_calls(code, r"lectab")]
            calls += [("S", c) for c in dp.find_calls(code, r"seek_\w+") if c[3].lower() not in self.local]
            rew = [("W", c) for c in dp.find_calls(code, r"rewrite_\w+") if c[3].lower() not in self.local]
            rew += [("WB", (b[0], None, b[1], b[2])) for b in dp.find_bare_names(code, r"rewrite_\w+")
                    if b[2].lower() not in self.local]
            calls += rew
            spans = sorted([(c[0], c[2] if c[2] else len(code)) for _, c in calls])
            nested = any(spans[k + 1][0] < spans[k][1] for k in range(len(spans) - 1))
            if nested:
                self.todo(i, "ligne", "-", "plusieurs lectures imbriquees sur la ligne : a convertir a la main")
                continue
            for kind, c in calls:
                if kind == "L":
                    if c[2] is None:
                        self.todo(i, "Lectab", "R1", "Lectab sur plusieurs lignes : a convertir a la main")
                    else:
                        self.conv_lectab(i, code, c, edits, proc)
                elif kind == "S":
                    self.conv_seek(i, code, c, edits, proc, pairs)
                elif kind == "W":
                    if c[2] is None:
                        self.todo(i, "Rewrite_", "R5", "%s sur plusieurs lignes : a convertir a la main" % c[3])
                    else:
                        self.conv_rewrite(i, code, c[0], c[2], c[3], dp.call_args(code, c[1], c[2]), edits, proc, pairs)
                else:
                    self.conv_rewrite(i, code, c[0], c[2], c[3], [], edits, proc, pairs)
            # substitutions Tnnn.<libelle> -> Get_Tnnn_Lib(), aux lectures que l'analyse R2 a rattachees a l'appel
            for (nn, field, positions, gname) in self.lib_subst:
                for (j, p0, p1) in positions:
                    if j != i or any(a <= p0 < b for a, b, _ in edits):
                        continue
                    edits.append((p0, p1, gname + "()"))
                    self.notes[i].append("R2 T%03d.%s -> %s()" % (nn, field, gname))
            if edits:
                new = code
                for a, b, t in sorted(edits, key=lambda x: (x[0], x[1]), reverse=True):
                    new = new[:a] + t + new[b:]
                self.new_code[i] = new + comment

    # ---------------------------------------------------------- en-tetes
    def header_lines(self):
        a, b = self.scope
        mod_have, inc_have = set(), set()
        last_mod = last_inc = first_code = None
        for i in range(a, b + 1):
            l = self.lines[i]
            if dp.is_comment_line(l):
                continue
            code = dp.split_code_comment(l)[0]
            mm, im = MODULE_RE.match(code), INCLUDE_RE.match(code)
            if mm:
                mod_have.add(nom_declare(mm).lower().rsplit(".", 1)[0])
                last_mod = i
            elif im:
                inc_have.add(nom_declare(im).lower().rsplit(".", 1)[0])
                last_inc = i
            elif first_code is None and code.strip() and dp.proc_at(self.procs, i) is None:
                first_code = i
            if dp.PROC_RE.match(code) and first_code is None:
                first_code = i
        mods = sorted(m for m in self.modules if m not in mod_have)
        incs = sorted(x for x in self.includes if x not in inc_have)
        ins = defaultdict(list)
        if incs:
            at = (last_inc, "after") if last_inc is not None else \
                 (last_mod, "before_first_mod") if last_mod is not None else (first_code, "before")
            for x in incs:
                ins[at].append('Include\t"%s.dhsp"\t\t%s' % (x, R.MARQ_OK))
        if mods:
            at = (last_mod, "after") if last_mod is not None else \
                 (last_inc, "after") if last_inc is not None else (first_code, "before")
            for x in mods:
                ins[at].append('Module\t"%s.dhop"\t\t%s' % (x, R.MARQ_OK))
        return ins, mods, incs

    def instructions_continuees(self):
        """{premiere ligne: derniere ligne} des instructions ecrites sur plusieurs lignes (ligne de code
        terminee par '\\', hors commentaire)."""
        fins, debut = {}, None
        for i, l in enumerate(self.lines):
            suite = not dp.is_comment_line(l) and dp.split_code_comment(l)[0].rstrip().endswith("\\")
            if suite and debut is None:
                debut = i
            elif not suite and debut is not None:
                fins[debut] = i
                debut = None
        if debut is not None:
            fins[debut] = len(self.lines) - 1
        return fins

    def render(self):
        ins, mods, incs = self.header_lines()
        if not self.new_code and not self.todos and not mods and not incs and not self.decls:
            return None
        first_mod = None
        for i in range(self.scope[0], self.scope[1] + 1):
            if MODULE_RE.match(dp.split_code_comment(self.lines[i])[0]) and not dp.is_comment_line(self.lines[i]):
                first_mod = i
                break
        out_l, out_e = [], []
        E = self.dom

        def emit(text, eol=None):
            out_l.append(text)
            out_e.append(E if eol is None else eol)

        def avant(i):
            for (at, how), lst in ins.items():
                if at == i and how == "before":
                    for t in lst:
                        emit(t)
                if how == "before_first_mod" and first_mod == i:
                    for t in lst:
                        emit(t)
            if i in self.decls:
                for t in self.decls[i]:
                    emit(t)

        def apres(i):
            for (at, how), lst in ins.items():
                if at == i and how == "after":
                    for t in lst:
                        emit(t)

        fins = self.instructions_continuees()
        i = 0
        while i < len(self.lines):
            j = fins.get(i, i)
            touchee = any(k in self.new_code or self.todos.get(k) for k in range(i, j + 1))
            if j > i and touchee:
                # Instruction continuee par '\' : rien ne peut s'intercaler entre une ligne et sa suite.
                # Marqueurs, puis l'instruction d'origine entiere en commentaire, puis l'instruction
                # convertie d'un seul tenant ; les lignes hissees avant, les lignes ajoutees apres.
                ind = self.indent(i)
                for k in range(i, j + 1):
                    avant(k)
                for k in range(i, j + 1):
                    for t in self.todos.get(k, []):
                        emit("%s%s %s" % (ind, R.MARQ_TODO, t))
                convertie = [k for k in range(i, j + 1) if k in self.new_code]
                for k in convertie:
                    emit("%s%s %s" % (ind, R.MARQ_OK, " ; ".join(self.notes.get(k, [])) or "conversion"))
                if convertie:
                    for k in range(i, j + 1):
                        emit(";" + self.lines[k])
                for k in convertie:
                    for t in self.hoist.get(k, []):
                        emit(ind + t)
                for k in range(i, j + 1):
                    if k in self.new_code:
                        emit(self.new_code[k], self.eols[k] or E)
                    else:
                        emit(self.lines[k], self.eols[k])
                for k in convertie:
                    for t in self.post.get(k, []):
                        emit(ind + t)
                for k in range(i, j + 1):
                    apres(k)
                i = j + 1
                continue
            line = self.lines[i]
            avant(i)
            ind = self.indent(i)
            for t in self.todos.get(i, []):
                emit("%s%s %s" % (ind, R.MARQ_TODO, t))
            if i in self.new_code:
                emit("%s%s %s" % (ind, R.MARQ_OK, " ; ".join(self.notes.get(i, [])) or "conversion"))
                emit(";" + line)
                for t in self.hoist.get(i, []):
                    emit(ind + t)
                emit(self.new_code[i], self.eols[i] or E)
                for t in self.post.get(i, []):
                    emit(ind + t)
            else:
                emit(line, self.eols[i])
            apres(i)
            i += 1
        if out_e and self.eols and self.eols[-1] == "":
            out_e[-1] = ""
        return out_l, out_e, mods, incs


# ---------------------------------------------------------------------- main
def iter_sources(src, exts, exclude, exclus=None):
    """Sources a traiter ; ceux qu'ecarte --exclude (compagnons `*_base`) sont ajoutes a `exclus` : le rapport
    les compte."""
    for dirpath, _, files in os.walk(src):
        for fn in sorted(files):
            ext = fn.rsplit(".", 1)[-1].lower() if "." in fn else ""
            if ext not in exts:
                continue
            if any(x.lower() in fn.lower() for x in exclude):
                if exclus is not None:
                    exclus.append(os.path.join(dirpath, fn))
            else:
                yield os.path.join(dirpath, fn)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--catalogue", required=True)
    ap.add_argument("--version-source", required=True,
                    help="version d'origine des sources (ex. X.5, 7.5f) ou 'inconnue'")
    ap.add_argument("--catalogue-source", help="catalogue de la version source construit avec diva-mcp (a partir de X.7) ; "
                                               "sans lui, signatures figees de reference/signatures (avant X.7)")
    ap.add_argument("--extensions", default="dhsp,dhsf,dhsi")
    ap.add_argument("--exclude", default="_base.")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--fichiers", help="liste de chemins relatifs a traiter (un par ligne)")
    ap.add_argument("--local-scope", choices=["all", "file"], default="all",
                    help="helpers locaux : definis dans tout le lot (defaut) ou dans le fichier seulement (banc)")
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # JSON non ASCII (accents des sources)
    cat = load_cat(a.catalogue)
    cat_src = None
    if a.catalogue_source:
        cat_src = load_cat(a.catalogue_source)
    elif signatures_figees(a.version_source):
        cat_src = load_cat(signatures_figees(a.version_source))
    if cat_src is not None and not cat_src.get("functions"):
        cat_src = None          # version que diva-mcp ne connait pas : reponses vides
    a.signatures_source = cat_src.get("origine") if cat_src else None
    exts = {x.strip().lower() for x in a.extensions.split(",") if x.strip()}
    excl = [x for x in a.exclude.split(",") if x]
    a.exclus = []
    files = list(iter_sources(a.src, exts, excl, a.exclus))
    if a.fichiers:
        keep = {l.strip().lower().replace("/", "\\") for l in open(a.fichiers, encoding="utf-8") if l.strip()}
        files = [p for p in files if os.path.relpath(p, a.src).lower().replace("/", "\\") in keep]
    local, local_consts = set(), {}
    if a.local_scope == "all":
        all_lines = [dp.read_file(p)[0] for p in files]
        for fl in all_lines:
            local |= dp.defined_names(fl)
        local_consts = local_constants(all_lines)
    os.makedirs(a.out, exist_ok=True)
    decisions, skipped, written, hooks = [], [], [], set()
    seek_hooks = defaultdict(set)   # <e>_seek_av / _ap surcharges -> seek_ convertis qui les declenchaient
    stats = Counter()
    a.ecartes = []              # (masque, Counter balise -> appels laisses dans un bloc non modifiable)
    for p in files:
        rel = os.path.relpath(p, a.src)
        if a.local_scope == "all":
            loc, lcs = local, local_consts
        else:
            flines = dp.read_file(p)[0]
            loc, lcs = dp.defined_names(flines), local_constants([flines])
        fc = FileConv(p, rel, cat, cat_src, loc, lcs)
        if fc.skip_reason:
            skipped.append((rel, fc.skip_reason))
            continue
        if fc.is_mask:
            a.ecartes.append((rel, fc.ecartes))
        fc.process()
        decisions += fc.decisions
        for ent in fc.hooks_needed:
            h = "%s_rewrite_av" % ent
            if h in local:
                hooks.add(h)
        for ent in fc.seek_convertis:
            # pas de <E>_Key_Seek_Av/_Ap dans le standard X.13 livre : par prudence, ceux de <E> sont signales
            for e2 in {ent, re.sub(r"_key$", "", ent)}:
                for h in ("%s_seek_av" % e2, "%s_seek_ap" % e2):
                    if h in local:
                        seek_hooks[h].add("seek_" + ent)
        r = fc.render()
        if r is None:
            continue
        lines, eols, mods, incs = r
        if fc.is_mask and not fc.hors_diva_intact(lines):
            skipped.append((rel, "une ligne hors du bloc [diva] aurait change : masque non ecrit"))
            continue
        for m in mods:
            stats["module"] += 1
        for x in incs:
            stats["include"] += 1
        if not a.dry_run:
            dst = os.path.join(a.out, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            dp.write_file(dst, lines, eols)
        written.append((rel, mods, incs))
    for d in decisions:
        stats[(d["type"], d["regle"], d["action"])] += 1
    json.dump(decisions, open(os.path.join(a.out, "decisions.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    write_report(a, cat, files, decisions, skipped, written, hooks, stats, seek_hooks)
    print(json.dumps({"status": "ok", "fichiers": len(files), "ecrits": len(written),
                      "ignores": len(skipped),
                      "OMMIG": sum(1 for d in decisions if d["action"] == "OMMIG"),
                      "OMTODO": sum(1 for d in decisions if d["action"] == "OMTODO"),
                      "gardes": sum(1 for d in decisions if d["action"] == "garde"),
                      "hooks_rewrite_av": sorted(hooks), "hooks_seek": sorted(seek_hooks),
                      "dry_run": a.dry_run}, ensure_ascii=False))


def write_report(a, cat, files, decisions, skipped, written, hooks, stats, seek_hooks=None):
    L = []
    L.append("# Rapport de conversion des lectures DIVA vers les objets metier\n")
    L.append("- Sources : `%s`" % a.src)
    L.append("- Sortie : `%s`%s" % (a.out, " (simulation, rien ecrit)" if a.dry_run else ""))
    L.append("- Catalogue cible : version %s (%s)" % (cat.get("version"), cat.get("origine")))
    if a.signatures_source:
        L.append("- Signatures de la version source %s : %s" % (a.version_source, a.signatures_source))
    else:
        L.append("- **Signatures de la version source indisponibles (%s)** : les changements de signature "
                 "des seek_ conserves ne sont PAS detectes (ex. parametre artind insere). Relire ces appels. "
                 "A partir de X.7, construire le catalogue source avec diva-mcp (`--catalogue-source`)."
                 % a.version_source)
    L.append("- Fichiers analyses : %d, fichiers produits : %d" % (len(files), len(written)))
    L.append("- Fichiers exclus (`--exclude %s`) : %d\n" % (a.exclude, len(getattr(a, "exclus", []))))
    L.append("## Synthese par regle\n")
    L.append("| Type | Regle | Action | Nombre |")
    L.append("|---|---|---|---|")
    for k, v in sorted(((k, v) for k, v in stats.items() if isinstance(k, tuple)), key=lambda x: (x[0][0], x[0][1], x[0][2])):
        L.append("| %s | %s | %s | %d |" % (k[0], k[1], k[2], v))
    L.append("\nDirectives ajoutees : %d `Module`, %d `Include`.\n" % (stats["module"], stats["include"]))
    ecartes = getattr(a, "ecartes", [])
    if ecartes:
        # dit meme a 0 : le lecteur sait que le filtre a regarde
        tot = Counter()
        for _rel, c in ecartes:
            tot.update(c)
        L.append("Appels laisses dans [diva_base] (copie figee du standard, jamais convertie) : %d"
                 % tot["[diva_base]"])
        for balise in sorted(b for b in tot if b != "[diva_base]" and tot[b]):
            L.append("Appels laisses dans %s (bloc non modifiable) : %d" % (balise, tot[balise]))
        for rel, c in sorted(ecartes):
            if sum(c.values()):
                L.append("- `%s` : %s" % (rel, ", ".join("%d en %s" % (c[b], b) for b in
                                                        sorted(c, key=lambda b: (b != "[diva_base]", b)) if c[b])))
        L.append("")
    if hooks or seek_hooks:
        L.append("## Surcharges qui ne seront plus appelees\n")
        for h in sorted(hooks):
            L.append("- `%s` : l'ancien `Rewrite_` l'appelait ; `UpDate_` passe par les points d'entree de la "
                     "RecordSql. A reporter dans le point d'entree `<RecordSql>_UpDate_Av`." % h)
        for h in sorted(seek_hooks or {}):
            L.append("- `%s` : l'ancien `%s` la declenchait ; les appels convertis ne la declenchent plus. "
                     "Verifier ce qu'elle fait et le reporter apres la lecture convertie."
                     % (h, "` / `".join(sorted(seek_hooks[h]))))
        L.append("")
    if skipped:
        L.append("## Masques ignores par securite\n")
        for rel, why in skipped:
            L.append("- `%s` : %s" % (rel, why))
        L.append("")
    todo = [d for d in decisions if d["action"] == "OMTODO"]
    if todo:
        L.append("## A reprendre a la main (`;@OMTODO`)\n")
        cur = None
        for d in sorted(todo, key=lambda x: (x["fichier"], x["ligne"])):
            if d["fichier"] != cur:
                cur = d["fichier"]
                L.append("\n### %s\n" % cur)
            L.append("- ligne %d (%s %s) : %s" % (d["ligne"], d["type"], d["regle"], d["detail"]))
        L.append("")
    L.append("## Recherche dans les sources\n")
    L.append("Toutes les conversions portent `;@OMMIG` (ligne d'origine en commentaire juste dessous), "
             "les points a reprendre `;@OMTODO`.")
    open(os.path.join(a.out, "rapport_conversion.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
