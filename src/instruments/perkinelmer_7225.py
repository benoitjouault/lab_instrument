# -*- coding: utf-8 -*-
"""
perkinelmer_7225.py
===================
Driver QCoDeS pour le lock-in PerkinElmer / EG&G 7225.

Commandes avec point (« X. », « OA. »...) : valeurs en unités physiques
(V, Hz, s). Sans point (« SENS », « TC ») : index entier de la table du manuel.

Created on Thu Jan 29 17:32:39 2026
@author: bjouault
"""

from qcodes.instrument import VisaInstrument
from qcodes.validators import Ints, Numbers


def _parse_float(raw: str) -> float:
    """Réponse numérique du 7225 (nettoie les \\x00, \\r, \\n parasites)."""
    return float(
        raw
        .replace("\x00", "")
        .replace("\r", "")
        .replace("\n", "")
        .strip()
    )


def _parse_int(raw: str) -> int:
    return int(_parse_float(raw))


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

        # -------- Mesures --------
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
        # X et Y lus dans la même requête (même instant)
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
            get_parser=_parse_float,
        )
        self.add_parameter(
            "phase",
            label="Phase",
            unit="deg",
            get_cmd="PHA.",
            get_parser=_parse_float,
        )
        # Fréquence de la référence mesurée par le lock-in : lecture seule.
        # (la fréquence de l'oscillateur se règle avec oscillator_frequency)
        self.add_parameter(
            "frequency",
            label="Reference frequency",
            unit="Hz",
            get_cmd="FRQ.",
            get_parser=_parse_float,
        )

        # -------- Oscillateur interne --------
        self.add_parameter(
            "oscillator_frequency",
            label="Oscillator frequency",
            unit="Hz",
            get_cmd="OF.",
            set_cmd="OF. {}",
            get_parser=_parse_float,
            vals=Numbers(1e-3, 120e3),
        )
        self.add_parameter(
            "oscillator_amplitude",
            label="Oscillator amplitude (rms)",
            unit="V",
            get_cmd="OA.",
            set_cmd="OA. {:.8f}",
            get_parser=_parse_float,
            vals=Numbers(0, 5),
        )

        # -------- Sensibilité et constante de temps --------
        # Index (tables du manuel) : réglage et lecture
        self.add_parameter(
            "sensitivity",
            label="Sensitivity index",
            get_cmd="SENS",
            set_cmd="SENS {}",
            get_parser=_parse_int,
            vals=Ints(1, 27),
        )
        self.add_parameter(
            "time_constant",
            label="Time constant index",
            get_cmd="TC",
            set_cmd="TC {}",
            get_parser=_parse_int,
            vals=Ints(0, 29),
        )
        # Valeurs physiques correspondantes : lecture seule
        self.add_parameter(
            "sensitivity_value",
            label="Full-scale sensitivity",
            unit="V",
            get_cmd="SENS.",
            get_parser=_parse_float,
        )
        self.add_parameter(
            "time_constant_value",
            label="Time constant",
            unit="s",
            get_cmd="TC.",
            get_parser=_parse_float,
        )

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

    def get_idn(self) -> dict[str, str | None]:
        """
        Le 7225 ne connaît pas *IDN? : on utilise ID (modèle) et VER (firmware),
        ce qui évite un timeout à chaque connexion.
        """
        try:
            model = self.ask("ID").replace("\x00", "").strip()
            firmware = self.ask("VER").replace("\x00", "").strip()
        except Exception:
            model, firmware = None, None
        return {"vendor": "PerkinElmer", "model": model,
                "serial": None, "firmware": firmware}


if __name__ == "__main__":
    l1 = PerkinElmer7225("l1", "GPIB0::13::INSTR")
    print(l1.get_idn(), l1.x(), l1.y())
