# -*- coding: utf-8 -*-
"""Tests sans matériel : lock-in simulé (pyvisa-sim), logique matrice, parseurs."""

from pathlib import Path

import numpy as np
import pytest
from qcodes.instrument import Instrument

from instruments import Keithley7001, PerkinElmer7225
from instruments.mercury_itc import _extract_value, _parse_pressure_mbar, _parse_value
from instruments.perkinelmer_7225 import _parse_float, _parse_xy

SIM = str(Path(__file__).with_name("sim_7225.yaml"))


# ---------------------------------------------------------------------------
# PerkinElmer 7225 (simulé)
# ---------------------------------------------------------------------------

@pytest.fixture
def lockin():
    li = PerkinElmer7225("li", "GPIB0::13::INSTR", visalib=f"{SIM}@sim")
    yield li
    Instrument.close_all()


def test_7225_measurements(lockin):
    assert lockin.x() == pytest.approx(1e-3)
    assert lockin.y() == pytest.approx(-2.5e-4)
    assert lockin.xy() == pytest.approx((1e-3, -2.5e-4))
    assert lockin.r() == pytest.approx(1.031e-3)      # était toujours 0
    assert lockin.phase() == pytest.approx(-14.04)
    assert lockin.frequency() == pytest.approx(17.0)


def test_7225_sens_tc(lockin):
    assert lockin.sensitivity() == 21                 # index (SENS)
    assert lockin.sensitivity_value() == pytest.approx(1e-3)   # volts (SENS.)
    assert lockin.time_constant() == 10
    assert lockin.time_constant_value() == pytest.approx(0.1)
    lockin.sensitivity(24)
    assert lockin.sensitivity() == 24


def test_7225_oscillator_and_dac(lockin):
    lockin.oscillator_frequency(123.0)
    assert lockin.oscillator_frequency() == pytest.approx(123.0)
    lockin.oscillator_amplitude(0.05)
    assert lockin.oscillator_amplitude() == pytest.approx(0.05)
    lockin.dac1(-1.5)
    assert lockin.dac1() == pytest.approx(-1.5)
    with pytest.raises(ValueError):
        lockin.dac1(13)                               # hors ±12 V
    with pytest.raises(ValueError):
        lockin.oscillator_amplitude(6)                # hors 0–5 Vrms


def test_7225_frequency_read_only(lockin):
    assert not lockin.frequency.settable


def test_7225_idn(lockin):
    assert lockin.get_idn()["model"] == "7225"


def test_7225_parsers():
    assert _parse_float(" 1.5E-03\r\n\x00") == pytest.approx(1.5e-3)
    assert _parse_xy("1.0,2.0\x00") == (1.0, 2.0)
    with pytest.raises(ValueError):
        _parse_xy("1.0")


# ---------------------------------------------------------------------------
# Keithley 7001 (logique de la matrice, sans VISA)
# ---------------------------------------------------------------------------

class FakeKeithley:
    """Méthodes du vrai driver, communication VISA remplacée par un état en mémoire."""

    for _m in ("_channel_str", "_build_list", "_matrix_from_config",
               "_config_from_matrix", "_close", "_open", "_read_matrix",
               "_read_config", "_set_config"):
        locals()[_m] = Keithley7001.__dict__[_m]

    def __init__(self):
        self.slot = 1
        self.closed = np.zeros((4, 10), dtype=bool)
        self.log = []

    def ask(self, cmd):
        return ",".join("0" if c else "1" for c in self.closed.flat)

    def write(self, cmd):
        self.log.append(cmd)
        action, chans = cmd.split(" ", 1)
        for ch in chans.strip("(@)").split(","):
            _, r, c = (int(v) for v in ch.split("!"))
            self.closed[r - 1, c - 1] = action == ":CLOSE"


def test_7001_set_and_read():
    k = FakeKeithley()
    assert k._read_config() == [-1, -1, -1, -1]     # avant : [0, 0, 0, 0]
    k._set_config([0, 1, 2, 3])
    assert k._read_config() == [0, 1, 2, 3]
    assert k._read_matrix().dtype == bool
    k.log.clear()
    k._set_config([0, 1, 2, 5])
    assert k.log == [":OPEN (@1!4!4)", ":CLOSE (@1!4!6)"]   # break-before-make
    k._set_config([0, -1, 2, 5])
    assert k._read_config() == [0, -1, 2, 5]


def test_7001_bad_config():
    with pytest.raises(ValueError):
        Keithley7001._matrix_from_config([0, 1, 2])
    with pytest.raises(ValueError):
        Keithley7001._matrix_from_config([0, 1, 2, 10])


# ---------------------------------------------------------------------------
# Mercury iTC (parseurs)
# ---------------------------------------------------------------------------

def test_mercury_parsers():
    assert _extract_value("STAT:DEV:MB1.T1:TEMP:SIG:TEMP:4.2312K") == "4.2312K"
    assert _extract_value("STAT:DEV:MB1.T1:TEMP:SIG:VOLT:12.345:mV:VALID") == "12.345mV"
    assert _extract_value("STAT:DEV:MB1.T1:TEMP:LOOP:ENAB:ON") == "ON"
    assert _parse_value("4.2312K") == pytest.approx(4.2312)
    assert _parse_value("12.5mW") == pytest.approx(0.0125)
    assert _parse_value("1.0K/m") == pytest.approx(1.0)
    assert _parse_pressure_mbar("15.0mB") == pytest.approx(15.0)
    assert _parse_pressure_mbar("1.2kPa") == pytest.approx(12.0)
