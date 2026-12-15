# -*- coding: utf-8 -*-
"""
check_instruments.py
====================
Connexion rapide à chaque instrument et lecture de quelques valeurs,
pour vérifier le câblage et les adresses. Exécuter cellule par cellule.
"""

from instruments import Keithley7001, MercuryiTC, PerkinElmer7225, YokogawaFG120

#%% Lock-in PerkinElmer 7225
li = PerkinElmer7225("lockin1", "GPIB0::13::INSTR")
print(li.get_idn())
print("X, Y      :", li.xy())
print("R, phase  :", li.r(), li.phase())
print("Osc       :", li.oscillator_frequency(), "Hz,", li.oscillator_amplitude(), "Vrms")
print("Sens      :", li.sensitivity(), "→", li.sensitivity_value(), "V")
print("TC        :", li.time_constant(), "→", li.time_constant_value(), "s")
print("DAC1      :", li.dac1(), "V")

#%% Mercury iTC
itc = MercuryiTC(
    "ITC", "ASRL14::INSTR",
    serial={"baud_rate": 115200, "data_bits": 8, "parity": "none", "stop_bits": 1},
    sensors={"A": "MB1.T1"},
    loops={1: {"sensor": "MB1.T1", "heater": "MB0.H1"}},
)
print(itc.catalog())
print("T_A :", itc.A.temperature(), "K")

#%% Matrice Keithley 7001
matrix = Keithley7001("matrix", "GPIB0::22::INSTR")
print("Config :", matrix.state())     # -1 = ligne non connectée

#%% Générateur Yokogawa FG120
yoko = YokogawaFG120("yoko", "GPIB0::2::INSTR")
print(yoko.frequency(), "Hz |", yoko.amplitude(), "Vpp =", yoko.Vac_rms(), "Vrms |",
      yoko.offset(), "V")
