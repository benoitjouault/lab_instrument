# -*- coding: utf-8 -*-
from __future__ import annotations

import re

from qcodes.instrument import VisaInstrument
from qcodes.parameters import Parameter
from qcodes.validators import Numbers


def _parse_float(raw: str) -> float:
    """
    Extrait le premier float d'une réponse instrument.
    Exemple :
        'OFFS 0.100 V'
        'AMPL 0.020 Vpp'
        'FREQ 17.000 Hz'
    """
    match = re.search(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", raw)
    if match is None:
        raise ValueError(f"Cannot parse float from: {raw}")
    return float(match.group(0))


class YokogawaFG120(VisaInstrument):
    """
    QCoDeS driver minimal pour le Yokogawa FG120.
    """

    offset: Parameter
    amplitude: Parameter
    frequency: Parameter
    Vac_rms: Parameter

    def __init__(
        self,
        name: str,
        address: str,
        **kwargs,
    ) -> None:

        super().__init__(name=name, address=address, terminator="\n", **kwargs)

        self.offset = self.add_parameter(
            "offset",
            label="Offset",
            unit="V",
            get_cmd="OFFS?",
            get_parser=_parse_float,
            set_cmd="OFFS {:.6f}V",
            vals=Numbers(-10, 10),
        )

        self.amplitude = self.add_parameter(
            "amplitude",
            label="Amplitude",
            unit="V",
            get_cmd="AMPL?",
            get_parser=_parse_float,
            set_cmd="AMPL {:.6f}Vpp",
            vals=Numbers(0, 20),
        )

        self.frequency = self.add_parameter(
            "frequency",
            label="Frequency",
            unit="Hz",
            get_cmd="FREQ?",
            get_parser=_parse_float,
            set_cmd="FREQ {:.6f}Hz",
            vals=Numbers(1e-6, 1e7),
        )

        # Amplitude en Vrms (valable pour une sinusoïde : Vpp = 2√2 · Vrms)
        self.Vac_rms = self.add_parameter(
            "Vac_rms",
            label="Amplitude (rms, sine)",
            unit="V",
            get_cmd=lambda: self.amplitude() / (2 * 2 ** 0.5),
            set_cmd=lambda v: self.amplitude(v * 2 * 2 ** 0.5),
            vals=Numbers(0, 20 / (2 * 2 ** 0.5)),
        )

        self.connect_message()

