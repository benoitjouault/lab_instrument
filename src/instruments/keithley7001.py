# -*- coding: utf-8 -*-
"""
Created on Mon Feb 16 17:50:01 2026

@author: bjouault
"""

import numpy as np
import time
from qcodes.instrument.visa import VisaInstrument
from qcodes.parameters import Parameter
from qcodes.validators import Arrays



# ==========================================================
# Matrix State Parameter
# ==========================================================

class MatrixState(Parameter):
    """
    Represents 4x10 matrix configuration.
    Value format: list of 4 integers (column index per row)
    Example: [0,1,2,3]
    """

    def get_raw(self):
        return self.instrument._read_config()

    def set_raw(self, config):
        self.instrument._set_config(config)


# ==========================================================
# Keithley 7001 Driver
# ==========================================================

class Keithley7001(VisaInstrument):
    """
    Driver for Keithley 7001 mainframe with 10x4 matrix card
    """

    def __init__(self, name, address, slot=1, **kwargs):
        super().__init__(name, address, **kwargs)

        self.slot = slot  # matrix card slot number

        self.add_parameter(
            "state",
            parameter_class=MatrixState,
        )

        self.connect_message()

    # ------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------

    def _channel_str(self, row, col):
        """
        Convert row/col (0-based) to SCPI channel string.
        """
        return f"{self.slot}!{row+1}!{col+1}"

    def _build_list(self, mask):
        """
        mask: 4x10 boolean array
        """
        channels = []
        for r in range(4):
            for c in range(10):
                if mask[r, c]:
                    channels.append(self._channel_str(r, c))

        if not channels:
            return None

        return ",".join(channels)

    def _matrix_from_config(self, config):
        """
        Convert [c0,c1,c2,c3] to 4x10 matrix
        """
        M = np.zeros((4, 10), dtype=bool)

        if len(config) != 4:
            raise ValueError("Config must contain 4 integers")

        for row, col in enumerate(config):
            if not (0 <= col < 10):
                raise ValueError("Column index must be 0–9")
            M[row, col] = True

        return M

    # ------------------------------------------------------
    # SCPI communication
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
        """
        Read full 4x10 state (True = closed)
        """
        res = self.ask(
            f":OPEN? (@{self.slot}!1!1:{self.slot}!4!10)"
        )
        values = np.array([int(x) for x in res.split(",")])
        return 1 - values.reshape((4, 10)).astype(bool)

    # ------------------------------------------------------
    # High-level config interface
    # ------------------------------------------------------

    def _read_config(self):
        M = self._read_matrix()
        return np.argmax(M, axis=1).tolist()

    def _set_config(self, config):
        Mnew = self._matrix_from_config(config)
        Mold = self._read_matrix()

        to_close = Mnew & ~Mold
        to_open  = ~Mnew & Mold

        # Break-before-make safety
        self._open(to_open)
        time.sleep(0.1)
        self._close(to_close)


# def Rijkl_format(conf):
#     return tuple((n, conf[n]) for n in range(4))


# class MatrixStateParameter(Parameter):
#     """
#     QCoDeS Parameter representing full 4x10 matrix state.
#     """

#     def __init__(self, instrument, **kwargs):
#         super().__init__(
#             instrument=instrument,
#             #vals=Arrays(shape=(4, 10)),
#             **kwargs,
#         )
        
#     def get_raw(self):
#         #return self.instrument._matrix_read()
#         M0= self.instrument._matrix_read()
#         return np.argmax(M0, axis=1)

#     def set_raw(self, value):

#         # --- Case 1: config list like [0,1,2,3]
#         if isinstance(value, (list, tuple)) and len(value) == 4:
#             Mnew = self.instrument._matrix_from_tuple(
#                 Rijkl_format(value)
#             )
    
#         # --- Case 2: full matrix
#         elif isinstance(value, np.ndarray):
#             if value.shape != (4, 10):
#                 raise ValueError("Matrix must have shape (4,10)")
#             Mnew = value.astype(int)
    
#         else:
#             raise TypeError(
#                 "Value must be list/tuple of length 4 "
#                 "or numpy array (4,10)"
#             )

        
#         #Mnew= self.instrument._matrix_from_tuple( Rijkl_format(lconfig))
#         Mold= self.instrument._matrix_read()  
#         #we will have to close all channels for which Mold==1 and Mnew =0
#         Mtobeclosed= 1-(Mold) * (1-Mnew)
#         self.instrument._matrix_close(Mnew)
#         time.sleep(0.2)
#         self.instrument._matrix_open(Mtobeclosed)
#         print(Mnew)


# class Matrix(VisaInstrument):
#     """
#     4x10 Matrix Switch – QCoDeS compliant driver
#     """

#     def __init__(self, name: str, address: str, **kwargs):
#         super().__init__(name=name, address=address, **kwargs)

#         # Add full matrix parameter
#         self.add_parameter(
#             "state",
#             parameter_class=MatrixStateParameter,
#         )

#         self.connect_message()

#     # ------------------------------------------------------------------
#     # Internal helpers
#     # ------------------------------------------------------------------

#     def _matrix_from_tuple(self, data):
#         M = np.zeros((4, 10), dtype=int)
#         for (i, j) in data:
#             M[i, j] = 1
#         return M

#     def _build_command(self, action: str, M):
#         strings = []
#         for i in range(4):
#             for j in range(10):
#                 if (action == "close" and M[i, j] == 1) or \
#                    (action == "open" and M[i, j] == 0):
#                     strings.append(f"1!{i+1}!{j+1}")

#         if not strings:
#             return None


#         return f":{action} (@{','.join(strings)})"

#     def _matrix_close(self, M):
#         command = self._build_command("close", M)
#         if command:
#             self.write(command)

#     def _matrix_open(self, M):
#         command = self._build_command("open", M)
#         if command:
#             self.write(command)

#     def _matrix_read(self):
#         res = self.ask(
#             ":open? (@1!1!1:1!1!10, 1!2!1:1!2!10, "
#             "1!3!1:1!3!10, 1!4!1:1!4!10)"
#         )
#         values = np.array([int(x) for x in res.split(",")])
#         return 1 - np.reshape(values, (4, 10))

#     def _matrix_set(self, Mnew):
#         Mold = self._matrix_read()

#         # Close channels needed
#         self._matrix_close(Mnew)
#         time.sleep(0.2)

#         # Open channels no longer needed
#         Mtobeopened = Mold * (1 - Mnew)
#         self._matrix_open(1 - Mtobeopened)
        
        
        
if __name__ == "__main__":
    matrix= Keithley7001("matrix",  "GPIB0::22::INSTR")
    print(matrix)