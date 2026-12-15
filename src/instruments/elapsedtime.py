# -*- coding: utf-8 -*-
"""
Created on Wed Feb  4 17:42:03 2026

@author: bjouault
"""

import time
from qcodes.parameters import Parameter


class ElapsedTime(Parameter):
    def __init__(self, name="elapsed_time", **kwargs):
        super().__init__(
            name=name,
            label="Elapsed time",
            unit="s",
            **kwargs,
        )
        self._t0 = None

    def reset(self):
        self._t0 = time.time()

    def get_raw(self):
        if self._t0 is None:
            return 0.0
        return time.time() - self._t0