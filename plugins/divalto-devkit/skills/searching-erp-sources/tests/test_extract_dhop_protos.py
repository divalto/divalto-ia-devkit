#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""`extract_dhop_protos.py` -- les signatures d'un module livre compile sans source.

#925 : un partenaire migrait des appels d'un module standard vers son equivalent. Le module
etait livre compile seul (pas de `.dhsp`) et le graphe ne rendait rien : le `grep` des sources,
seul repli documente, n'avait rien a lire. Les signatures exactes etaient pourtant dans l'objet,
qui porte son interface publique en texte ; le partenaire avait du inventer sur le moment la
facon de la lire. Le cas 1 rejoue sa situation, les cas 2 a 4 gardent trois
regles :
- l'outil vit dans `searching-erp-sources`, pas dans un skill de plus (cas 2) ;
- l'interface sort telle quelle, commentaires du developpeur compris (cas 3) ;
- face a un fichier de prototypes livre, l'objet compile fait foi et l'ecart s'affiche (cas 4).

Les cas 7 a 9 gardent trois defauts, mesures sur les objets du standard :
un parametre homonyme pris pour le nom de la fonction, la taille d'un type `Num(9,2)` prise pour
la liste des parametres, un en-tete continue par `\\` lu sur sa premiere ligne seulement. Les cas
10 et 11 gardent deux autres defauts : les structures publiques qui ouvrent
l'interface (230 objets du standard) etaient perdues, et `--compare` disait « aucun ecart » sans
confronter la nature de la fonction.

Aucun poste Divalto requis : les objets sont fabriques a la forme mesuree sur le standard X.13
(apres un run de 0xFF, des enregistrements `00 <longueur> <texte ISO-8859-1>` jusqu'a
` endmodule`), dans un repertoire temporaire supprime a la fin.

Lancer :
    py searching-erp-sources/tests/test_extract_dhop_protos.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.abspath(os.path.join(HERE, ".."))
SCRIPT = os.path.join(SKILL, "scripts", "extract_dhop_protos.py")
PLUGIN_SKILLS = os.path.abspath(os.path.join(SKILL, ".."))
TMP = tempfile.mkdtemp(prefix="zz_dhop_")

CAS = []


def cas(titre):
    def deco(fn):
        CAS.append((titre, fn))
        return fn
    return deco


# L'interface d'un module protege, a la forme lue dans les objets du standard (noms neutres) : des
# structures publiques (`Public` y devient des blancs), puis les prototypes.
STRUCT_RESSOURCE = [
    "       Structure Zz_Ressource",
    "   1 Entite    >a5dd.dhsd Entite                ; entité A5",
    "   1 Lib       A 40",
    "EndStructure",
]
STRUCT_AUTRE = [
    "       Structure Zz_Autre",
    "   1 Code      A 8",
    "EndStructure",
]
TELECHARGER = [
    "proto  Function Int Zz_TelechargerFichier(&Url, &Chemin, Options);",
    "; Télécharge un fichier distant ; Retour : 0 si OK",
    "   1     Url           S              ; adresse complete",
    "   1     Chemin        S",
    "   1     Options       1,0=0          ; 0 : rien, 1 : ecraser",
    " endproto",
]
AFFICHER = [
    "proto  function char Zz_Afficher (&Ressource, &Avant);",
    "; Entrees : Ressource",
    "RecordDiva Zz_Ressource Ressource",
    "RecordDiva Zz_Ressource Avant",
    " endproto",
]
# une structure qualifiee par son module, et une que l'objet ne decrit pas, citee deux fois
MIGRER = [
    "proto  Procedure Zz_Migrer (&Champ, a, b);",
    "RecordDiva zzpmicp.Zz_ChampDst Champ",
    "RecordDiva Zz_Param a",
    "RecordDiva Zz_Param b",
    " endproto",
]
# la structure utilisee vient juste avant les prototypes : sans son EndStructure, elle les avalerait
BLOC = STRUCT_AUTRE + STRUCT_RESSOURCE + TELECHARGER + [
    "proto  Procedure Zz_Cible;",
    " endproto",
    "proto  Function Int Zz_Copier(Zz_Cible, mode);",
    "   1     Zz_Cible      S",
    "   1     mode          1,0",
    " endproto",
    "proto  Function Num(9,2) Zz_Montant(a, b);",
    "   1     a             S",
    "   1     b             S",
    " endproto",
    "proto  function int Zz_Extrait(cpt, exoddt, \\;",
    "                               perddt, perfdt, \\",
    "                               zzcrit)",
    "; Extrait de compte",
    "   1     cpt           S",
    " endproto",
] + AFFICHER + MIGRER + [" endmodule"]


def objet(lignes):
    """Les octets d'un objet a la forme mesuree : en-tete binaire, un faux debut de bloc, run de
    0xFF, enregistrements, 0xFF."""
    corps = b"".join(b"\x00" + bytes([len(t)]) + t.encode("iso-8859-1") for t in lignes)
    return (b"D\x01i\x02V\x03a\x04" + b"\x00" * 64 + b"\x00\x0bproto texte"
            + b"\xff" * 12 + corps + b"\xff\xff\xff\x0c\x00\x01" + b"\x00" * 40)


def binaire(nom, data):
    p = os.path.join(TMP, nom)
    with open(p, "wb") as f:
        f.write(data)
    return p


def dhop(nom, lignes):
    return binaire(nom, objet(lignes))


def texte(nom, contenu):
    """Un fichier texte DIVA (ISO-8859-1 + CRLF)."""
    p = os.path.join(TMP, nom)
    with open(p, "wb") as f:
        f.write(contenu.replace("\n", "\r\n").encode("iso-8859-1"))
    return p


def lancer(*args):
    assert os.path.isfile(SCRIPT), "aucun outil ne lit le bloc d'un objet compile : %s absent" % SCRIPT
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, "-B", SCRIPT] + list(args), capture_output=True, env=env,
                       timeout=60)
    return r.returncode, r.stdout.decode("utf-8", "replace").replace("\r\n", "\n").split("\n")


def protos(lignes):
    return [l for l in lignes if l.strip().lower().startswith("proto")]


def lire(chemin):
    with open(chemin, encoding="utf-8") as f:
        return f.read()


@cas("cas 1 -- #925 : module livre compile seul, signature lue dans l'objet")
def cas1():
    p = dhop("zzpmsaas.dhop", BLOC)
    rc, out = lancer(p)
    assert rc == 0, "code %d" % rc
    assert "non deduite" in out[0] and "objet compile" in out[0], out[0]
    assert out[1:] == BLOC + [""], "sortie differente du bloc (ordre, manque ou ajout) : %r" % out[1:]
    rc, out = lancer(p, "--function", "zz_telechargerfichier")
    assert rc == 0, "code %d" % rc
    assert out[1:] == TELECHARGER + [""], out[1:]


@cas("cas 2 -- decision : l'outil est dans searching-erp-sources, et le repli y mene")
def cas2():
    skill_md = lire(os.path.join(SKILL, "SKILL.md"))
    entete = skill_md.split("\n---", 2)[0]
    assert ".dhop" in entete, "la description ne dit pas que le skill lit un objet .dhop"
    assert "## Module livre sans source" in skill_md, "section absente du SKILL.md"
    section = skill_md.split("## Module livre sans source", 1)[1].split("\n## ", 1)[0]
    assert "extract_dhop_protos.py" in section, "la section ne nomme pas le script"
    for page in (os.path.join(SKILL, "reference", "search-strategies.md"),
                 os.path.join(PLUGIN_SKILLS, "querying-diva-graph", "reference",
                              "x12-advisory-rules.md")):
        assert "extract_dhop_protos.py" in lire(page), \
            "le repli documente ne mene pas a l'objet compile : %s" % page


@cas("cas 3 -- decision : l'interface sort telle quelle, commentaires compris")
def cas3():
    p = dhop("zzpmcom.dhop", BLOC)
    commentaires = [TELECHARGER[1], TELECHARGER[2], TELECHARGER[4], STRUCT_RESSOURCE[1]]
    for args in ((), ("--function", "Zz_TelechargerFichier"), ("--function", "Zz_Afficher")):
        rc, out = lancer(p, *args)
        assert rc == 0, "code %d" % rc
        for l in commentaires:
            if args and l not in (TELECHARGER if args[1] == "Zz_TelechargerFichier"
                                  else STRUCT_RESSOURCE):
                continue
            assert l in out, "commentaire absent ou retouche (%r) : %r" % (args, l)


@cas("cas 4 -- decision : face au fichier de prototypes livre, l'objet compile fait foi")
def cas4():
    p = dhop("zzpmtab.dhop", BLOC)
    livre = texte("zzproto_tab.dhsp",
                  "; fichier de prototypes livré\n"
                  "Function Int Zz_Copier(Zz_Cible, mode)\n"
                  "Function Int Zz_TelechargerFichier(Url, &Chemin, Options)\n"
                  "Function Int Zz_RappelApres(&Id)\n")
    rc, out = lancer(p, "--compare", livre)
    assert rc == 0, "code %d" % rc
    joint = "\n".join(out)
    assert "l'objet compile fait foi" in joint, joint
    assert ";   Zz_TelechargerFichier : fichier livre function int (url, &chemin, options) / objet " \
           "compile function int (&url, &chemin, options)" in out, joint
    assert "Zz_Copier :" not in joint, "fonction identique signalee en ecart"
    absentes = [l for l in out if "absentes de l'objet" in l]
    assert len(absentes) == 1 and absentes[0].endswith(": Zz_RappelApres"), absentes
    identique = texte("zzproto_ok.dhsp", "Public Function Int Zz_Copier(Zz_Cible, mode)\n")
    rc, out = lancer(p, "--compare", identique)
    assert rc == 0 and "; Aucun ecart avec le fichier de prototypes livre sur les 1 fonction(s) " \
           "commune(s)." in out, out
    rappels = texte("zzproto_rap.dhsp", "Function Int Zz_RappelApres(&Id)\n")
    rc, out = lancer(p, "--compare", rappels)
    assert rc == 0 and any("Aucune fonction commune" in l for l in out), out
    vide = texte("zzproto_vide.dhsp", "; rien que des inclus\nInclude \"zzproto_tab.dhsp\"\n")
    rc, out = lancer(p, "--compare", vide)
    assert rc == 0 and any("Aucune declaration de fonction lue" in l for l in out), out
    rc, out = lancer(p, "--function", "Zz_TelechargerFichier", "--compare", livre)
    joint = "\n".join(out)
    assert rc == 0 and "Zz_TelechargerFichier : fichier livre" in joint \
        and "absentes de l'objet" not in joint, joint
    rc, out = lancer(p, "--function", "Zz_Montant", "--compare", livre)
    assert rc == 0 and "; Zz_Montant : absente du fichier livre, rien a confronter." in out, out
    # la forme reelle du seul fichier de prototypes livre : des rappels avec leur corps, et un
    # homonyme `(XMT) Procedure` -- l'objet n'en porte aucun
    reel = texte("zzproto_reel.dhsp",
                 ";*\nFunction int Zz_RappelApres(Id)\n;*\n   ; parametres de la fonction\n\n"
                 "  1 Id                L\n\nbeginf\n freturn (0)\nendf\n\n"
                 ";*\n(XMT) Procedure Zz_RappelApres\n;*\nbeginp\nendp\n")
    rc, out = lancer(p, "--compare", reel)
    assert rc == 0 and any("Aucune fonction commune" in l for l in out) \
        and any(l.endswith(": Zz_RappelApres") for l in out), out


@cas("cas 5 -- sans interface lisible, code 1 et un message par cause ; ce qui suit endmodule ne compte pas")
def cas5():
    rc, out = lancer(binaire("zzsans.dhop", b"D\x01i\x02" + b"\xff" * 12 + b"\x00\x05texte\xff\xff"
                             + b"\x00" * 40))
    assert rc == 1 and out[0].startswith("Aucune interface publique lisible"), (rc, out[:2])
    rc, out = lancer(binaire("zzvide.dhop", b"D\x01i\x02" + b"\xff" * 12 + b"\x00\x0a endmodule"
                             + b"\xff\xff" + b"\x00" * 40))
    assert rc == 1 and out[0].startswith("Interface publique vide"), (rc, out[:2])
    rc, out = lancer(binaire("zztronque.dhop", objet(BLOC)[:-120]))
    assert rc == 1 and out[0].startswith("Interface illisible"), (rc, out[:2])
    # un enregistrement annonce 3 octets de trop (la 1re, la 2e ou la 13e ligne) : la lecture repart du
    # `proto` suivant, mais ne le tait pas -- code 3 et une ligne ATTENTION, jamais une interface
    # partielle presentee comme entiere
    for k in (0, 1, 12):
        abime = b"".join(b"\x00" + bytes([len(t) + (3 if i == k else 0)]) + t.encode("iso-8859-1")
                         for i, t in enumerate(BLOC))
        rc, out = lancer(binaire("zzabime%d.dhop" % k, b"D\x01i\x02" + b"\xff" * 12 + abime + b"\xff\xff"))
        assert rc == 3 and out[1].startswith("; ATTENTION : un debut d'interface plus haut"), \
            "ligne %d abimee : %r" % (k, (rc, out[:3]))
    corps = b"".join(b"\x00" + bytes([len(t)]) + t.encode("iso-8859-1") for t in BLOC)
    # un faux debut suivi d'un enregistrement incoherent : le vrai bloc sort en entier, et l'alerte
    rc, out = lancer(binaire("zzfaux.dhop", b"D\x01i\x02\x00\x0bproto texte\x00\x04a\x00bc"
                             + b"\xff" * 12 + corps + b"\xff\xff"))
    assert rc == 3 and out[1].startswith("; ATTENTION") and out[2:] == BLOC + [""], (rc, out[:3])
    for suite in (b"\x00\x00\x00\x00", b"\x00\x03abc"):
        rc, out = lancer(binaire("zzsuite.dhop", b"D\x01i\x02" + b"\xff" * 12 + corps + suite))
        assert rc == 0 and out[1:] == BLOC + [""], "octets apres endmodule %r : %r" % (suite, out[:2])


@cas("cas 6 -- un fichier introuvable rend 2")
def cas6():
    rc, _ = lancer(os.path.join(TMP, "zzabsent.dhop"))
    assert rc == 2, "objet absent : code %d" % rc
    p = dhop("zzpmabs.dhop", BLOC)
    rc, _ = lancer(p, "--compare", os.path.join(TMP, "zzabsent.dhsp"))
    assert rc == 2, "fichier livre absent : code %d" % rc
    rc, out = lancer(p, "--function", "Zz_Inconnue")
    assert rc == 1 and "absente des prototypes" in out[0], (rc, out[:2])


@cas("cas 7 -- --function retient le nom declare, pas un parametre homonyme")
def cas7():
    rc, out = lancer(dhop("zzpmhom.dhop", BLOC), "--function", "Zz_Cible")
    assert rc == 0 and protos(out) == ["proto  Procedure Zz_Cible;"], protos(out)


@cas("cas 8 -- les parametres suivent le nom, pas la taille d'un type Num(9,2)")
def cas8():
    p = dhop("zzpmnum.dhop", BLOC)
    livre = texte("zzproto_num.dhsp", "Public Function Num(9,2) Zz_Montant(a, b)\n")
    rc, out = lancer(p, "--compare", livre)
    assert rc == 0 and "; Aucun ecart avec le fichier de prototypes livre sur les 1 fonction(s) " \
           "commune(s)." in out, out
    # lus sur la taille du type, les deux cotes vaudraient (9, 2) : l'ecart disparaitrait
    autre = texte("zzproto_num2.dhsp", "Public Function Num(9,2) Zz_Montant(a, &b)\n")
    rc, out = lancer(p, "--compare", autre)
    assert ";   Zz_Montant : fichier livre function num(9,2) (a, &b) / objet compile function " \
           "num(9,2) (a, b)" in out, out
    rc, out = lancer(p, "--function", "Zz_Montant")
    assert rc == 0 and protos(out) == ["proto  Function Num(9,2) Zz_Montant(a, b);"], protos(out)


@cas("cas 9 -- un en-tete continue par \\ est lu en entier")
def cas9():
    p = dhop("zzpmlong.dhop", BLOC)
    meme = texte("zzproto_long.dhsp",
                 "Public function int Zz_Extrait(cpt, exoddt, \\\n"
                 "                               perddt, perfdt, \\  ; dates\n"
                 "                               zzcrit)\n")
    rc, out = lancer(p, "--compare", meme)
    assert rc == 0 and "; Aucun ecart avec le fichier de prototypes livre sur les 1 fonction(s) " \
           "commune(s)." in out, out
    court = texte("zzproto_court.dhsp", "Function int Zz_Extrait(cpt, exoddt, perddt, perfdt)\n")
    rc, out = lancer(p, "--compare", court)
    assert ";   Zz_Extrait : fichier livre function int (cpt, exoddt, perddt, perfdt) / objet " \
           "compile function int (cpt, exoddt, perddt, perfdt, zzcrit)" in out, out


@cas("cas 10 -- les structures publiques sortent, et --function joint celles de ses parametres")
def cas10():
    p = dhop("zzpmagenda.dhop", BLOC)
    rc, out = lancer(p)
    tete = STRUCT_AUTRE + STRUCT_RESSOURCE
    assert rc == 0 and out[1:1 + len(tete)] == tete, out[1:9]
    rc, out = lancer(p, "--function", "Zz_Afficher")
    assert rc == 0 and out[1:] == STRUCT_RESSOURCE + AFFICHER + [""], \
        "la structure du parametre doit preceder le prototype, seule : %r" % out[1:]
    rc, out = lancer(dhop("zzppseules.dhop", STRUCT_AUTRE + [" endmodule"]))
    assert rc == 0 and out[1:] == STRUCT_AUTRE + [" endmodule", ""], (rc, out)
    rc, out = lancer(p, "--function", "Zz_Migrer")
    assert rc == 0 and out[1:] == MIGRER + [
        "; Structure zzpmicp.Zz_ChampDst d'un parametre : a lire dans l'interface de zzpmicp.dhop.",
        "; Structure Zz_Param d'un parametre : non decrite dans cet objet, qui ne dit pas ou elle l'est.",
        ""], "structure citee hors de l'objet ni jointe a tort ni signalee : %r" % out[1:]


@cas("cas 11 -- --compare confronte aussi la nature et le type de retour, et dit ce qu'il confronte")
def cas11():
    p = dhop("zzpmnat.dhop", BLOC)
    proc = texte("zzproto_proc.dhsp", "Public Procedure Zz_TelechargerFichier(&Url, &Chemin, Options)\n")
    rc, out = lancer(p, "--compare", proc)
    assert rc == 0 and ";   Zz_TelechargerFichier : fichier livre procedure (&url, &chemin, options) / " \
           "objet compile function int (&url, &chemin, options)" in out, out
    char = texte("zzproto_char.dhsp", "Function Char Zz_TelechargerFichier(&Url, &Chemin, Options)\n")
    rc, out = lancer(p, "--compare", char)
    assert any(l.startswith(";   Zz_TelechargerFichier : fichier livre function char") for l in out), out
    rc, out = lancer(p, "--compare", texte("zzproto_ok2.dhsp", "Function Int Zz_Copier(Zz_Cible, mode)\n"))
    assert any(l.startswith(";   confrontes : la nature") and "pas la declaration" in l for l in out), out
    # la casse et les blancs du type ne font pas un ecart
    meme = texte("zzproto_casse.dhsp", "FUNCTION INT Zz_TelechargerFichier(&url, &chemin, options)\n"
                                       "Public Function Num(9, 2) Zz_Montant(a, b)\n")
    rc, out = lancer(p, "--compare", meme)
    assert rc == 0 and "; Aucun ecart avec le fichier de prototypes livre sur les 2 fonction(s) " \
           "commune(s)." in out, out


@cas("cas 12 -- #830 : du nom au module -- le dossier des objets avec --function nomme l'objet dont "
     "l'INTERFACE declare la fonction, pas celui qui ne fait que l'appeler")
def cas12():
    d = os.path.join(TMP, "objets")
    os.makedirs(d)
    declarant = ["proto  function int Zz_Next_Lot (p1, &k);", "   1     p1            S", " endproto",
                 " endmodule"]
    with open(os.path.join(d, "zzpmsocle.dhop"), "wb") as f:
        f.write(objet(declarant))
    # l'appelant porte le nom dans son code compile, hors de son interface (au standard, gtpmpce.dhop
    # et gtpmpce000.dhop portent ainsi Next_Mouv en entier sans la declarer)
    with open(os.path.join(d, "zzpmappel.dhop"), "wb") as f:
        f.write(b"\x01\x02Zz_Next_Lot\x03" + objet(["proto  Procedure Zz_Autre;", " endproto", " endmodule"]))
    texte(os.path.join("objets", "zzpmsocle.dhsp"), "; un source n'est pas un objet\n")
    os.makedirs(os.path.join(d, "zzcasse.dhop"))  # un .dhop qu'on ne peut pas lire
    rc, out = lancer(d, "--function", "zz_next_lot")
    assert rc == 0, "code %d : %r" % (rc, out)
    assert "zzpmsocle.dhop : proto  function int Zz_Next_Lot (p1, &k);" in out, out
    assert not any(l.startswith("zzpmappel.dhop") for l in out), "un objet qui APPELLE est donne pour declarant"
    assert any("2 objet(s) .dhop lu(s)" in l for l in out), "le nombre d'objets lus n'est pas dit : %r" % out
    assert any(l.startswith("; ILLISIBLE : zzcasse.dhop") for l in out), "l'illisible n'est pas nomme : %r" % out
    rc, out = lancer(d, "--function", "Zz_Inconnue")
    assert rc == 1 and any("aucun ne declare Zz_Inconnue" in l and "define" in l for l in out), (rc, out)
    sources = os.path.join(TMP, "sources")
    os.makedirs(sources)
    texte(os.path.join("sources", "zzpmsocle.dhsp"), "; aucun objet ici\n")
    rc, out = lancer(sources, "--function", "Zz_Next_Lot")
    assert rc == 2, "dossier sans objet : code %d, attendu 2 (pas de verdict)" % rc
    assert lancer(d)[0] == 2, "un dossier sans --function doit rendre 2"
    assert lancer(d, "--function", "Zz_Next_Lot", "--compare", os.path.join(d, "zzpmsocle.dhsp"))[0] == 2


@cas("cas 13 -- dossier des objets : une interface abimee ou illisible qui porte le nom est nommee, "
     "et le code 3 du mode fichier est rendu -- jamais « aucun » sans le dire")
def cas13():
    declarant = ["proto  function int Zz_Next_Lot (p1, &k);", "   1     p1            S", " endproto",
                 " endmodule"]
    d = os.path.join(TMP, "objets_douteux")
    os.makedirs(d)
    with open(os.path.join(d, "zzpmsocle.dhop"), "wb") as f:
        f.write(objet(declarant))
    # tronque : le bloc n'aboutit pas a ` endmodule` (le dernier enregistrement est coupe)
    tronque = objet(declarant)[:-(46 + 12)]
    with open(os.path.join(d, "zzpmtronque.dhop"), "wb") as f:
        f.write(tronque)
    # abime : un enregistrement annonce 3 octets de trop, la lecture repart du `proto` suivant
    lignes = ["proto  Procedure Zz_Autre;", " endproto"] + declarant
    abime = b"".join(b"\x00" + bytes([len(t) + (3 if i == 0 else 0)]) + t.encode("iso-8859-1")
                     for i, t in enumerate(lignes))
    with open(os.path.join(d, "zzpmabime.dhop"), "wb") as f:
        f.write(b"D\x01i\x02" + b"\xff" * 12 + abime + b"\xff\xff")
    rc, out = lancer(d, "--function", "Zz_Next_Lot")
    assert rc == 3, "code %d, attendu 3 : %r" % (rc, out)
    assert "zzpmsocle.dhop : proto  function int Zz_Next_Lot (p1, &k);" in out, out
    assert any(l.startswith("; INTERFACE DOUTEUSE : zzpmtronque.dhop -- Interface illisible") for l in out), out
    assert any(l.startswith("; INTERFACE DOUTEUSE : zzpmabime.dhop -- ATTENTION") for l in out), out
    # seul l'objet tronque porte le nom : pas de « aucun » sans reserve
    seul = os.path.join(TMP, "objets_tronque")
    os.makedirs(seul)
    with open(os.path.join(seul, "zzpmtronque.dhop"), "wb") as f:
        f.write(tronque)
    with open(os.path.join(seul, "zzpmautre.dhop"), "wb") as f:
        f.write(objet(["proto  Procedure Zz_Autre;", " endproto", " endmodule"]))
    rc, out = lancer(seul, "--function", "Zz_Next_Lot")
    assert rc == 3 and any("verdict incomplet" in l for l in out), (rc, out)


@cas("cas 14 -- mode fichier : une fonction absente de la partie lue d'une interface abimee rend 3, "
     "« verdict incomplet » -- comme le mode dossier, jamais 1 « absente » sans reserve")
def cas14():
    lignes = ["proto  Procedure Zz_Autre;", " endproto", "proto  function int Zz_Next_Lot (p1, &k);",
              "   1     p1            S", " endproto", " endmodule"]
    # Zz_Autre annonce 3 octets de trop : la lecture repart du `proto` suivant, Zz_Autre est perdue
    abime = b"".join(b"\x00" + bytes([len(t) + (3 if i == 0 else 0)]) + t.encode("iso-8859-1")
                     for i, t in enumerate(lignes))
    d = os.path.join(TMP, "objets_abime")
    os.makedirs(d)
    p = binaire(os.path.join("objets_abime", "zzpmabime.dhop"), b"D\x01i\x02" + b"\xff" * 12 + abime + b"\xff\xff")
    rc, out = lancer(p, "--function", "Zz_Autre")
    assert rc == 3, "mode fichier : code %d, attendu 3 : %r" % (rc, out)
    assert out[0].startswith("; ATTENTION") and "verdict incomplet" in out[1], out[:2]
    rc_d, out_d = lancer(d, "--function", "Zz_Autre")
    assert rc_d == 3 and any("verdict incomplet" in l for l in out_d), (rc_d, out_d)
    # une fonction absente d'un objet sain reste 1 (cas 6)
    sain = dhop("zzpmsain14.dhop", lignes)
    assert lancer(sain, "--function", "Zz_Inconnue")[0] == 1
    puce = " ".join(lire(os.path.join(SKILL, "SKILL.md")).split())
    assert "une fonction absente de cette partie lue rend aussi 3, « verdict incomplet », jamais 1" in puce, \
        "la puce « Codes de retour » du mode fichier ne le dit pas"


@cas("cas 15 -- dossier des objets : les objets qui portent le nom SANS le declarer sont nommes a part "
     "(appelant ou mention, non departages) ; ni le declarant ni un objet douteux n'y figurent")
def cas15():
    declarant = ["proto  Procedure Zz_Charger_Ap;", " endproto", " endmodule"]
    # l'appelant porte le nom hors de son interface ; la mention, dans le commentaire d'un de ses
    # prototypes (la forme de ggttnga001.dhop, qui porte ainsi Bb_chargement_ap au standard X.13)
    appel = b"\x01\x02Zz_Charger_Ap\x03" + objet(["proto  Procedure Zz_Autre;", " endproto", " endmodule"])
    mention = objet(["proto  Procedure Zz_Insertion_Av;", "; avant insertion (ex Zz_Charger_Ap)",
                     " endproto", " endmodule"])
    d = os.path.join(TMP, "objets_porteurs")
    os.makedirs(d)
    for nom, data in (("zzttsocle.dhop", objet(declarant)), ("zzppappel.dhop", appel),
                      ("zzttmention.dhop", mention),
                      ("zzppneutre.dhop", objet(["proto  Procedure Zz_Autre;", " endproto", " endmodule"]))):
        with open(os.path.join(d, nom), "wb") as f:
            f.write(data)
    rc, out = lancer(d, "--function", "Zz_Charger_Ap")
    assert rc == 0, "code %d : %r" % (rc, out)
    assert "zzttsocle.dhop : proto  Procedure Zz_Charger_Ap;" in out, out
    porteurs = sorted(l for l in out if l.startswith("; porte le nom sans le declarer : "))
    assert porteurs == ["; porte le nom sans le declarer : zzppappel.dhop",
                        "; porte le nom sans le declarer : zzttmention.dhop"], \
        "porteurs non declarants : %r" % porteurs
    joint = "\n".join(out)
    assert "ne departage pas un appel d'une mention" in joint, joint
    assert "l'ordre des occurrences n'est pas un ordre d'appel" in joint, joint
    # un objet a l'interface douteuse qui porte le nom : nomme avec sa reserve, jamais parmi les porteurs
    tronque = objet(declarant)[:-(46 + 12)]
    with open(os.path.join(d, "zzpptronque.dhop"), "wb") as f:
        f.write(tronque)
    rc, out = lancer(d, "--function", "Zz_Charger_Ap")
    assert rc == 3, "code %d, attendu 3 : %r" % (rc, out)
    assert any(l.startswith("; INTERFACE DOUTEUSE : zzpptronque.dhop") for l in out), out
    assert not any(l.startswith("; porte le nom sans le declarer : zzpptronque") for l in out), \
        "un objet douteux (il peut declarer le nom) est range parmi les porteurs : %r" % out
    # aucun declarant : le verdict reste 1, et les porteurs sont nommes
    seul = os.path.join(TMP, "objets_sans_declarant")
    os.makedirs(seul)
    with open(os.path.join(seul, "zzppappel.dhop"), "wb") as f:
        f.write(appel)
    rc, out = lancer(seul, "--function", "Zz_Charger_Ap")
    assert rc == 1, "code %d : %r" % (rc, out)
    assert "; porte le nom sans le declarer : zzppappel.dhop" in out, out
    section = " ".join(lire(os.path.join(SKILL, "SKILL.md")).split("## Module livre sans source", 1)[1]
                       .split("\n## ", 1)[0].split())
    for attendu in ("Qui appelle un point d'accroche que le standard declare vide",
                    "l'outil ne departage pas un appel d'une mention", "incoming_xmt_calls",
                    "Jamais un ordre d'appel tire des chaines d'un objet"):
        assert attendu in section, "SKILL.md, section « Module livre sans source » -- absent : %s" % attendu


@cas("cas 16 -- le nom se compare en entier : `Zz_Charger` ne designe ni le declarant de `Zz_Charger_Ap`, "
     "ni un porteur, ni un objet douteux")
def cas16():
    d = os.path.join(TMP, "objets_prefixe")
    os.makedirs(d)
    with open(os.path.join(d, "zzttsocle.dhop"), "wb") as f:
        f.write(objet(["proto  Procedure Zz_Charger_Ap;", " endproto", " endmodule"]))
    with open(os.path.join(d, "zzppappel.dhop"), "wb") as f:
        f.write(b"\x01\x02Zz_Charger_Ap\x03" + objet(["proto  Procedure Zz_Autre;", " endproto", " endmodule"]))
    with open(os.path.join(d, "zzpptronque.dhop"), "wb") as f:
        f.write(objet(["proto  Procedure Zz_Charger_Ap;", " endproto", " endmodule"])[:-(46 + 12)])
    # le nom dans un nom plus long, par devant, par derriere ou des deux cotes (les formes de
    # `ReaderNext_MouvCA` et `Next_Mouvement_Tiers`, seules occurrences dans dix gtpmpce*.dhop)
    with open(os.path.join(d, "zzppmilieu.dhop"), "wb") as f:
        f.write(b"\x01\x02ReaderZz_Charger\x03ReaderZz_ChargerCA\x03Zz_Chargerment_Tiers\x03"
                + objet(["proto  Procedure Zz_Autre;", " endproto", " endmodule"]))
    rc, out = lancer(d, "--function", "Zz_Charger")
    assert rc == 1, "code %d, attendu 1 (aucun objet ne porte Zz_Charger en entier) : %r" % (rc, out)
    assert not any("porte le nom sans le declarer" in l or "INTERFACE DOUTEUSE" in l for l in out), out
    # temoin : le nom entier, lui, est trouve, declare et porte
    rc, out = lancer(d, "--function", "Zz_Charger_Ap")
    assert rc == 3 and "zzttsocle.dhop : proto  Procedure Zz_Charger_Ap;" in out \
        and "; porte le nom sans le declarer : zzppappel.dhop" in out, (rc, out)
    puce = " ".join(lire(os.path.join(SKILL, "SKILL.md")).split())
    assert "nom entier : `Bb_chargement` ne designe pas `Bb_chargement_ap`" in puce, "la puce du SKILL.md ne le dit pas"
    # le chiffre qui illustre la regle est celui de la regle : 2 porteurs en entier, pas 12 (mesure du 2026-11-03)
    assert "12 des 13" not in puce and "`gtpmpce.dhop` et `gtpmpce000.dhop` portent `Next_Mouv` en entier" in puce \
        and "dix autres `gtpmpce*.dhop` n'ont `next_mouv` que dans un nom plus long" in puce, \
        "la puce du SKILL.md illustre la regle par un compte fait en sous-chaine"


def main():
    try:
        if hasattr(sys.stdout, "reconfigure") and \
                (sys.stdout.encoding or "").lower() != "utf-8":
            sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError, OSError):
        pass
    echecs = []
    try:
        for titre, fn in CAS:
            try:
                fn()
                print("  OK   %s" % titre)
            except AssertionError as e:
                echecs.append(titre)
                print("  ECHEC %s" % titre)
                print("         %s" % str(e)[:300])
            except Exception as e:
                echecs.append(titre)
                print("  ERREUR %s : %s: %s" % (titre, type(e).__name__, str(e)[:300]))
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print("")
    if echecs:
        print("BILAN : %d/%d cas en ECHEC" % (len(echecs), len(CAS)))
        return 1
    print("BILAN : %d/%d cas OK" % (len(CAS), len(CAS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
