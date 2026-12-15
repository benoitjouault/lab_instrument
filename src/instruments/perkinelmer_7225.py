# -*- coding: utf-8 -*-
"""
Created on Thu Jan 29 17:32:39 2026

@author: bjouault
"""

from qcodes.instrument import VisaInstrument
from qcodes.parameters import Parameter
from qcodes.validators import Numbers

def _parse_float(raw: str) -> float:
    return float(
        raw
        .replace("\x00", "")
        .replace("\r", "")
        .replace("\n", "")
        .strip()
    )
    

def _parse_float_0(reaw: str) -> float:
    return float(0.0)

def _parse_xy(raw: str) -> tuple[float, float]:
    raw = raw.strip().replace("\x00", "")
    parts = raw.replace(",", " ").split()
    if len(parts) != 2:
        raise ValueError(f"Unexpected XY response: {raw!r}")
    return float(parts[0]), float(parts[1])


class PerkinElmer7225(VisaInstrument):
    """
    QCoDeS driver for PerkinElmer / EG&G 7225 Lock-in Amplifier
    """

    def __init__(self, name, address, **kwargs):
        super().__init__(name, address, terminator="\n", **kwargs)

        # -------- Measurements --------
        self.add_parameter(
            "x",
            label="X",
            unit="V",
            get_cmd="X.",
            get_parser=_parse_float,
        )

        self.add_parameter(
            "y",
            label="Y",
            unit="V",
            get_cmd="Y.",
            get_parser=_parse_float,
        )
        
        self.add_parameter(
            "xy",
            label="XY",
            unit="V",
            get_cmd="XY.",
            get_parser=_parse_xy,
        )
        
        self.add_parameter(
            "x_from_xy",
            label="X (from XY)",
            unit="V",
            get_cmd=lambda: self.xy()[0],
        )
        
        self.add_parameter(
            "y_from_xy",
            label="Y (from XY)",
            unit="V",
            get_cmd=lambda: self.xy()[1],
        )

        self.add_parameter(
            "r",
            label="R",
            unit="V",
            get_cmd="MAG.",
            get_parser=_parse_float_0,
        )

        self.add_parameter(
            "phase",
            label="Phase",
            unit="deg",
            get_cmd="PHA.",
            get_parser=_parse_float,
        )

        self.add_parameter(
            "frequency",
            label="Reference frequency",
            unit="Hz",
            get_cmd="FRQ.",
            set_cmd="FRQ. {}",
            get_parser=_parse_float,
        )
        # -------- Control parameters --------
        self.add_parameter(
            "oscillator_frequency",
            label="oscillator frequency",
            unit="Hz",
            get_cmd="OF.",
            set_cmd="OF. {}",
            get_parser=_parse_float,
        )

        self.add_parameter(
            "sensitivity",
            label="Sensitivity index",
            set_cmd="SENS {}",
            get_cmd="SENS.",
            get_parser=int,
        )

        self.add_parameter(
            "time_constant",
            label="Time constant index",
            set_cmd="TC {}",
            get_cmd="TC.",
            get_parser=int,
        )


        self.add_parameter(
            "oscillator_amplitude",
            get_parser=_parse_float,
            get_cmd="OA.",
            set_cmd="OA. {:.8f}",
            label="Voltage",
            unit="V",)

        # -------- Sorties auxiliaires DAC1 / DAC2 (panneau arrière) --------
        # Commande "DAC[.] n1 [n2]" : n1 = sortie (1 ou 2), n2 = tension ;
        # avec le point, en volts, de -12 V à +12 V. Sans n2 : lecture.
        for n in (1, 2):
            self.add_parameter(
                f"dac{n}",
                label=f"DAC{n}",
                unit="V",
                get_cmd=f"DAC. {n}",
                get_parser=_parse_float,
                set_cmd=f"DAC. {n} {{:.4f}}",
                vals=Numbers(-12, 12),
            )
              
        self.connect_message()


if __name__ == "__main__":
    l1= PerkinElmer7225("l1",  "GPIB0::13::INSTR")
    print(dir(l1))

