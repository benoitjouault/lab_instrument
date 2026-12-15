# -*- coding: utf-8 -*-
"""
keithley7001.py
===============
Driver QCoDeS pour le Keithley 7001 avec une carte matrice 4 lignes × 10 colonnes.

État de la matrice : liste de 4 entiers, la colonne fermée sur chaque ligne
(0 à 9), ou -1 si la ligne n'est connectée à aucune colonne.
    matrix.state([0, 1, 2, 3])
    matrix.state()   → [0, 1, 2, 3]

Created on Mon Feb 16 17:50:01 2026
@author: bjouault
"""

import time
import warnings

import numpy as np
from qcodes.instrument import VisaInstrument
from qcodes.parameters import Parameter

N_ROWS, N_COLS = 4, 10


class MatrixState(Parameter):
    """Configuration de la matrice : une colonne par ligne (-1 = ligne ouverte)."""

    def get_raw(self):
        return self.instrument._read_config()

    def set_raw(self, config):
        self.instrument._set_config(config)


class Keithley7001(VisaInstrument):
    """
    Driver for Keithley 7001 mainframe with 10x4 matrix card
    """

    def __init__(self, name, address, slot=1, **kwargs):
        super().__init__(name, address, **kwargs)

        self.slot = slot  # emplacement de la carte matrice

        self.add_parameter(
            "state",
            label="Matrix configuration",
            parameter_class=MatrixState,
        )

        self.connect_message()

    # ------------------------------------------------------
    # Helpers internes
    # ------------------------------------------------------

    def _channel_str(self, row, col):
        """row/col (base 0) → canal SCPI 'slot!ligne!colonne' (base 1)."""
        return f"{self.slot}!{row + 1}!{col + 1}"

    def _build_list(self, mask):
        """mask : tableau booléen 4×10 → 'c1,c2,...' ou None si vide."""
        channels = [
            self._channel_str(r, c)
            for r in range(N_ROWS)
            for c in range(N_COLS)
            if mask[r, c]
        ]
        return ",".join(channels) if channels else None

    @staticmethod
    def _matrix_from_config(config):
        """[c0, c1, c2, c3] → tableau booléen 4×10 (-1 ou None = ligne ouverte)."""
        if len(config) != N_ROWS:
            raise ValueError(f"Config must contain {N_ROWS} integers")
        M = np.zeros((N_ROWS, N_COLS), dtype=bool)
        for row, col in enumerate(config):
            if col is None or col == -1:
                continue
            if not (0 <= col < N_COLS):
                raise ValueError(f"Column index must be 0–{N_COLS - 1} (or -1)")
            M[row, col] = True
        return M

    @staticmethod
    def _config_from_matrix(M):
        """Tableau booléen 4×10 → [c0, c1, c2, c3] (-1 si aucune colonne fermée)."""
        config = []
        for row in range(N_ROWS):
            closed = np.flatnonzero(M[row])
            if len(closed) > 1:
                warnings.warn(
                    f"Ligne {row} : plusieurs colonnes fermées {closed.tolist()}, "
                    f"seule la première est rapportée"
                )
            config.append(int(closed[0]) if len(closed) else -1)
        return config

    # ------------------------------------------------------
    # Communication SCPI
    # ------------------------------------------------------

    def _close(self, mask):
        channels = self._build_list(mask)
        if channels:
            self.write(f":CLOSE (@{channels})")

    def _open(self, mask):
        channels = self._build_list(mask)
        if channels:
            self.write(f":OPEN (@{channels})")

    def _read_matrix(self):
        """État complet 4×10, True = fermé."""
        res = self.ask(
            f":OPEN? (@{self.slot}!1!1:{self.slot}!{N_ROWS}!{N_COLS})"
        )
        values = np.array([int(x) for x in res.split(",")])
        return values.reshape((N_ROWS, N_COLS)) == 0   # :OPEN? renvoie 1 si ouvert

    # ------------------------------------------------------
    # Interface haut niveau
    # ------------------------------------------------------

    def _read_config(self):
        return self._config_from_matrix(self._read_matrix())

    def _set_config(self, config):
        Mnew = self._matrix_from_config(config)
        Mold = self._read_matrix()

        to_close = Mnew & ~Mold
        to_open = ~Mnew & Mold

        # Break-before-make : on ouvre d'abord, puis on ferme
        self._open(to_open)
        time.sleep(0.1)
        self._close(to_close)

    def open_all(self):
        """Ouvre tous les canaux de la carte."""
        self.write(f":OPEN (@{self.slot}!1!1:{self.slot}!{N_ROWS}!{N_COLS})")


if __name__ == "__main__":
    matrix = Keithley7001("matrix", "GPIB0::22::INSTR")
    print(matrix.state())
