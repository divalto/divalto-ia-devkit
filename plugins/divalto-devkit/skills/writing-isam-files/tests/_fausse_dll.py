# -*- coding: utf-8 -*-
"""Une DhxIsam64.dll simulee, fidele a ce qui a ete MESURE avec la vraie sur des copies.

- `xisam_tpreadlong` : une lettre d'index (TDF.KEY[0]) que le fichier n'a pas rend 2, comme
  la vraie DLL (mesure sur un fichier de multi-choix : `Z` -> 2 ; `A` et `B`, qu'il a, -> 0).
  Le fichier simule n'a qu'un index, de lettre `lettre`. Si la cle
  posee dans TDF.KEY est neuve, rend le DERNIER enregistrement
  de cle inferieure ou egale ; appele a nouveau sans reposer la cle, il rend le precedent.
  Apres chaque lecture, la DLL ecrit dans TDF.KEY la cle de l'enregistrement lu (suivie
  d'octets nuls) : c'est ce qui distingue « continuer » de « repositionner ».
- `xisam_treadlong` : la lecture en avant, symetrique (premier enregistrement de cle
  superieure ou egale, puis les suivants).
- `xisam_trewritelong` remplace l'enregistrement lu en dernier ; `xisam_tdeletelong` le retire.
- `xisam_twritelong` insere apres les enregistrements de meme cle (un choix ajoute a un
  multi-choix se range en dernier, mesure).

Le fichier est une liste d'enregistrements (bytearray) ; la cle d'index est la concatenation
des champs `champs_cle` (offset, taille).
"""
import ctypes


class FausseDll:
    def __init__(self, enregistrements, champs_cle, taille, lettre="A"):
        self.enr = [bytearray(e) for e in enregistrements]
        self.champs_cle = champs_cle          # [(offset, taille)]
        self.lettre = lettre                  # lettre de l'index simule
        self.taille = taille
        self.courant = None                   # indice de l'enregistrement lu en dernier
        self.posee = None                     # cle ecrite dans TDF par la derniere lecture
        self.reecritures = 0

    # -- outils ---------------------------------------------------------------------------
    def cle(self, enr):
        return b"".join(bytes(enr[o:o + t]) for o, t in self.champs_cle)

    def _lg(self):
        return sum(t for _o, t in self.champs_cle)

    def _ordre(self):
        """Indices des enregistrements dans l'ordre de l'index (stable : insertion)."""
        return sorted(range(len(self.enr)), key=lambda i: self.cle(self.enr[i]))

    # -- API ------------------------------------------------------------------------------
    def xisam_begin(self, t):
        return getattr(t, "value", t)

    def xisam_end(self, _t):
        return 0

    def xisam_topenlong(self, _t, _tdf, _mode):
        self.courant, self.posee = None, None
        return 0

    def xisam_tcloselong(self, _t, _tdf):
        return 0

    def xisam_tpreadlong(self, _t, tdf, rec, _lg, _mode):
        if tdf[261] != ord(self.lettre):
            return 2
        lg = self._lg()
        cle_tdf = bytes(tdf[262:262 + lg + 4])
        ordre = self._ordre()
        if self.posee is not None and cle_tdf == self.posee and self.courant in ordre:
            rang = ordre.index(self.courant) - 1          # continuer : le precedent
        else:
            demande = bytes(tdf[262:262 + lg])
            rang = -1
            for k, i in enumerate(ordre):
                if self.cle(self.enr[i]) <= demande:
                    rang = k
        if rang < 0:
            return 2
        self.courant = ordre[rang]
        e = self.enr[self.courant]
        ctypes.memmove(rec, bytes(e), self.taille)
        lue = self.cle(e) + b"\x00" * 4
        for j, b in enumerate(lue):
            tdf[262 + j] = b
        self.posee = lue
        return 0

    def xisam_treadlong(self, _t, tdf, rec, _lg, _mode):
        """Lecture en avant : cle neuve -> le premier enregistrement de cle superieure ou
        egale ; appele a nouveau sans reposer la cle -> le suivant."""
        if tdf[261] != ord(self.lettre):
            return 2
        lg = self._lg()
        ordre = self._ordre()
        if self.posee is not None and bytes(tdf[262:262 + lg + 4]) == self.posee and self.courant in ordre:
            rang = ordre.index(self.courant) + 1
        else:
            demande = bytes(tdf[262:262 + lg])
            rang = next((k for k, i in enumerate(ordre) if self.cle(self.enr[i]) >= demande), len(ordre))
        if rang >= len(ordre):
            return 2
        self.courant = ordre[rang]
        e = self.enr[self.courant]
        ctypes.memmove(rec, bytes(e), self.taille)
        lue = self.cle(e) + b"\x00" * 4
        for j, x in enumerate(lue):
            tdf[262 + j] = x
        self.posee = lue
        return 0

    def xisam_trewritelong(self, _t, _tdf, rec, _lg):
        if self.courant is None:
            return 12
        self.enr[self.courant] = bytearray(bytes(rec)[:self.taille])
        self.reecritures += 1
        return 0

    def xisam_tdeletelong(self, _t, _tdf, _rec, _lg):
        if self.courant is None:
            return 12
        del self.enr[self.courant]
        self.courant = None
        return 0

    def xisam_twritelong(self, _t, _tdf, rec, _lg, _mode):
        self.enr.append(bytearray(bytes(rec)[:self.taille]))
        return 0
