# -*- coding: utf-8 -*-
"""Analyse lexicale minimale des sources DIVA (.dhsp / .dhsf / .dhsi).

Fournit : lecture/ecriture ISO-8859-1 en preservant les fins de ligne, separation
code / commentaire tenant compte des chaines, masquage des chaines, decoupage en
procedures, reperage des blocs [diva] des masques, extraction d'appels a
parentheses equilibrees, decoupage d'arguments et d'instructions (|).
"""
import re

ENC = "latin-1"

# En-tete de procedure : `Public` ou `Private` (ou rien). `Proto` (declaration sans corps) n'en est pas une.
PROC_RE = re.compile(r"^\s*((?:public|private)\s+)?(function|procedure)\b\s*(.*)$", re.I)
BEGIN_RE = re.compile(r"^\s*begin[pf]\b", re.I)
END_RE = re.compile(r"^\s*end[pf]\b", re.I)
DIVA_OPEN_RE = re.compile(r"^\s*\[diva\]\s*$", re.I)
DIVA_ANY_OPEN_RE = re.compile(r"^\s*\[diva[^\]/]*\]\s*$", re.I)
DIVA_CLOSE_RE = re.compile(r"^\s*\[/diva\]\s*$", re.I)
# Seuls CR, LF et CRLF terminent une ligne. str.splitlines couperait aussi sur \x85 (« … » en CP1252),
# \x0b, \x0c et \x1c-\x1e : la suite d'un commentaire deviendrait du code.
LIGNE_RE = re.compile(r"[^\r\n]*(?:\r\n|\n|\r)|[^\r\n]+\Z")
# Delimiteurs de chaine : apostrophe, guillemet, apostrophe inversee (documentation Divalto de l'editeur).
QUOTES = ("'", '"', "`")

# Structure de controle : premier mot d'une instruction. `while` est le test de sortie d'un `do ... wend`.
OUVRANTS = {"if", "switch", "do", "loop", "for", "repeat"}
BOUCLES = {"do", "loop", "for", "repeat"}
FERMANTS = {"endif", "endswitch", "wend", "endloop", "next", "until"}
BRANCHES = {"elsif", "else", "case", "default"}


# --------------------------------------------------------------------------- E/S
def read_file(path):
    """Retourne (lignes_sans_eol, eols, eol_dominante)."""
    raw = open(path, "rb").read().decode(ENC)
    parts = LIGNE_RE.findall(raw)
    lines, eols = [], []
    for p in parts:
        if p.endswith("\r\n"):
            lines.append(p[:-2]); eols.append("\r\n")
        elif p.endswith("\n") or p.endswith("\r"):
            lines.append(p[:-1]); eols.append(p[-1])
        else:
            lines.append(p); eols.append("")
    with_eol = [e for e in eols if e]
    crlf = sum(1 for e in with_eol if e == "\r\n")
    dom = "\r\n" if (not with_eol or crlf * 2 >= len(with_eol)) else "\n"
    return lines, eols, dom


def write_file(path, lines, eols):
    out = []
    for l, e in zip(lines, eols):
        out.append(l + e)
    open(path, "wb").write("".join(out).encode(ENC, errors="strict"))


# ------------------------------------------------------------ code / commentaire
def split_code_comment(line):
    """Separe le code du commentaire ';' en ignorant les ';' dans les chaines. Une chaine se delimite
    par des apostrophes, des guillemets ou des apostrophes inversees (documentation Divalto de l'editeur
    de textes)."""
    q = None
    i = 0
    n = len(line)
    while i < n:
        c = line[i]
        if q:
            if c == q:
                if i + 1 < n and line[i + 1] == q:
                    i += 2
                    continue
                q = None
        else:
            if c in QUOTES:
                q = c
            elif c == ";":
                return line[:i], line[i:]
        i += 1
    return line, ""


def is_comment_line(line):
    return line.lstrip().startswith(";")


def mask_strings(code):
    """Remplace le contenu des chaines par '_' (meme longueur) pour l'analyse."""
    out = list(code)
    q = None
    i = 0
    n = len(code)
    while i < n:
        c = code[i]
        if q:
            if c == q:
                if i + 1 < n and code[i + 1] == q:
                    out[i] = "_"
                    out[i + 1] = "_"
                    i += 2
                    continue
                q = None
            else:
                out[i] = "_"
        elif c in QUOTES:
            q = c
        i += 1
    return "".join(out)


# --------------------------------------------------------------- appels / args
def find_calls(code, name_regex):
    """Liste des appels (start, open_paren, end_exclu, nom) trouves dans code.

    name_regex : motif sans parenthese, ex. r"lectab" ou r"seek_\\w+".
    end = None si les parentheses ne se referment pas sur la ligne.
    """
    m_code = mask_strings(code)
    res = []
    for m in re.finditer(r"(?<![\w.])(" + name_regex + r")\s*\(", m_code, re.I):
        start = m.start(1)
        op = m.end() - 1
        depth = 0
        end = None
        for j in range(op, len(m_code)):
            ch = m_code[j]
            if ch in "([":
                depth += 1
            elif ch in ")]":
                depth -= 1
                if depth == 0:
                    end = j + 1
                    break
        res.append((start, op, end, code[start:m.end(1)]))
    return res


def find_bare_names(code, name_regex):
    """Occurrences d'un nom NON suivi de '(' (ex. Rewrite_CLI sans parentheses)."""
    m_code = mask_strings(code)
    res = []
    for m in re.finditer(r"(?<![\w.])(" + name_regex + r")\b(?!\s*\()", m_code, re.I):
        res.append((m.start(1), m.end(1), code[m.start(1):m.end(1)]))
    return res


def split_top(text, sep):
    """Decoupe text sur sep (',' '|' '&') au niveau 0, hors chaines.
    Retourne la liste des (debut, fin) dans text."""
    m = mask_strings(text)
    spans = []
    depth = 0
    st = 0
    i = 0
    n = len(m)
    while i < n:
        ch = m[i]
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        elif depth == 0 and ch == sep:
            if sep == "&" and ((i + 1 < n and m[i + 1] == "&") or (i > 0 and m[i - 1] == "&")):
                i += 1
                continue
            spans.append((st, i))
            st = i + 1
        i += 1
    spans.append((st, n))
    return spans


def call_args(code, op, end):
    """Arguments (texte brut, sans espaces de bord) d'un appel."""
    inner = code[op + 1:end - 1]
    if inner.strip() == "":
        return []
    return [inner[a:b].strip() for a, b in split_top(inner, ",")]


NAMED_RE = re.compile(r"^\s*([A-Za-z_]\w*)\s*=(?!=)\s*(.*)$")


def split_named(arg):
    """'nom = valeur' -> ('nom', 'valeur') ; sinon (None, arg)."""
    m = NAMED_RE.match(mask_strings(arg))
    if m:
        return arg[m.start(1):m.end(1)], arg[m.start(2):].strip()
    return None, arg


def statement_segment(code, pos):
    """Segment d'instruction (separateur '|') contenant pos : (debut, fin)."""
    for a, b in split_top(code, "|"):
        if a <= pos <= b:
            return a, b
    return 0, len(code)


# ---------------------------------------------------------- procedures / blocs
def header_name(rest):
    """Nom et arguments d'un en-tete : 'int Nom(a,b)', 'Nom(a)', 'char Nom'."""
    rest = rest.split(";")[0]
    m = re.match(r"^\s*(\w+)(?:\s+(\w+))?\s*(\(([^)]*)\))?", rest)
    if not m:
        return None, []
    name = m.group(2) if m.group(2) else m.group(1)
    args = []
    if m.group(4) is not None and m.group(4).strip():
        args = [a.strip() for a in m.group(4).split(",")]
    return name, args


def procedures(lines):
    """Liste de dict {name, public, header, begin, end, args} (indices de lignes)."""
    procs = []
    cur = None
    for i, l in enumerate(lines):
        if is_comment_line(l):
            continue
        code = split_code_comment(l)[0]
        m = PROC_RE.match(code)
        if m:
            if cur is not None:
                cur["end"] = i - 1
                procs.append(cur)
            name, args = header_name(m.group(3))
            cur = {"name": name, "public": (m.group(1) or "").strip().lower() == "public", "header": i,
                   "begin": None, "end": None, "args": args}
            continue
        if cur is not None:
            if cur["begin"] is None and BEGIN_RE.match(code):
                cur["begin"] = i
            elif cur["begin"] is not None and END_RE.match(code):
                cur["end"] = i
                procs.append(cur)
                cur = None
    if cur is not None:
        cur["end"] = len(lines) - 1
        procs.append(cur)
    return procs


def instructions(lines, debut, fin):
    """Instructions des lignes debut..fin, dans l'ordre : (ligne, debut, fin, mot-cle). Positions dans le
    code de la ligne (hors commentaire) ; mot-cle = premier mot en minuscules, None pour la suite d'une
    instruction continuee par '\\'."""
    res, suite = [], False
    for j in range(debut, fin + 1):
        if is_comment_line(lines[j]):
            continue
        code = split_code_comment(lines[j])[0]
        if not code.strip():
            continue
        for n, (a, b) in enumerate(split_top(code, "|")):
            m = None if (suite and n == 0) else re.match(r"\s*([A-Za-z]+)\b", code[a:b])
            res.append((j, a, b, m.group(1).lower() if m else None))
        suite = code.rstrip().endswith("\\")
    return res


def structure(ins):
    """(pile, fin) : pour chaque instruction, les indices des ouvrants qui l'englobent (du plus externe
    au plus interne) ; pour chaque ouvrant, l'indice de son fermant."""
    pile, res, fin = [], [], {}
    for k, (_, _, _, kw) in enumerate(ins):
        if kw in FERMANTS and pile:
            fin[pile.pop()] = k
        res.append(tuple(pile))
        if kw in OUVRANTS:
            pile.append(k)
    return res, fin


def proc_at(procs, i):
    for p in procs:
        if p["header"] <= i <= p["end"]:
            return p
    return None


def diva_block(lines):
    """Pour un masque : ((debut, fin), None) du bloc [diva] modifiable,
    ou (None, raison) si la structure est inattendue."""
    stack = None
    blocks = []
    for i, l in enumerate(lines):
        if DIVA_ANY_OPEN_RE.match(l):
            if stack is not None:
                return None, "balise [diva...] imbriquee ligne %d" % (i + 1)
            stack = (i, bool(DIVA_OPEN_RE.match(l)))
        elif DIVA_CLOSE_RE.match(l):
            if stack is None:
                return None, "[/diva] orphelin ligne %d" % (i + 1)
            blocks.append((stack[0], i, stack[1]))
            stack = None
    if stack is not None:
        return None, "bloc [diva] non ferme"
    editable = [b for b in blocks if b[2]]
    if not editable:
        return None, "aucun bloc [diva]"
    if len(editable) > 1:
        return None, "plusieurs blocs [diva]"
    b = editable[0]
    return (b[0], b[1]), None


def blocs_non_modifiables(lines):
    """Masque : [(balise, debut, fin)] des blocs [diva_xxx] -- [diva_base], copie figee du standard, et
    variantes -- que la conversion ne touche jamais. A appeler sur un masque dont diva_block a accepte la
    structure."""
    out, ouvert = [], None
    for i, l in enumerate(lines):
        if DIVA_ANY_OPEN_RE.match(l) and not DIVA_OPEN_RE.match(l):
            ouvert = (l.strip().lower(), i)
        elif DIVA_OPEN_RE.match(l):
            ouvert = None
        elif DIVA_CLOSE_RE.match(l) and ouvert is not None:
            out.append((ouvert[0], ouvert[1], i))
            ouvert = None
    return out


def defined_names(lines):
    """Noms de fonctions/procedures definis dans un source (minuscules)."""
    out = set()
    for l in lines:
        if is_comment_line(l):
            continue
        m = PROC_RE.match(split_code_comment(l)[0])
        if m:
            name, _ = header_name(m.group(3))
            if name:
                out.add(name.lower())
    return out
