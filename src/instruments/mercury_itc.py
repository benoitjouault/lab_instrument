# -*- coding: utf-8 -*-
"""
mercury_itc.py
==============
Driver QCoDeS pour le contrôleur de température Oxford Instruments Mercury iTC.

Il n'existe pas de driver Mercury iTC dans QCoDeS ni dans qcodes_contrib_drivers
(seulement l'ancien ITC503, protocole différent) : celui-ci est écrit sur le
modèle du driver QCoDeS du Mercury iPS (même langage de commande Oxford).

Interface volontairement identique au LakeshoreModel336 utilisé jusqu'ici :
    itc.A.temperature()            → lecture capteur (K)
    itc.output_1.setpoint(4.2)     → consigne de la boucle 1 (K)
En plus, capteurs de pression (carte PRES, UID du type "DB8.P1") et leur
boucle de régulation (vanne pointeau) :
    itc.P1.pressure()              → pression (mbar)
    itc.P1.setpoint(15)            → consigne de pression (mbar)
    itc.P1.enabled(True)           → régulation PID de la pression
Ainsi wait_stabilization, les sweeps en T et la collecte automatique des
températures (_collect_params cherche les canaux A, B, D) marchent sans
toucher au worker.

Chaque lettre / boucle est associée à un UID Mercury (ex. "MB1.T1", "DB6.T1",
"MB0.H1"). Pour connaître les UID de votre appareil :
    itc.catalog()          (envoie READ:SYS:CAT)

Protocole (rappel) :
    lecture   : READ:DEV:MB1.T1:TEMP:SIG:TEMP
                → STAT:DEV:MB1.T1:TEMP:SIG:TEMP:4.2312K
    écriture  : SET:DEV:MB1.T1:TEMP:LOOP:TSET:4.2
                → STAT:SET:DEV:MB1.T1:TEMP:LOOP:TSET:4.2:VALID
    Le Mercury répond aussi aux SET : la réponse est toujours lue (sinon le
    buffer se décale) et une réponse INVALID lève une erreur.

Connexion :
    Ethernet : "TCPIP0::<ip>::7020::SOCKET"   (comme le Mercury iPS)
    GPIB     : "GPIB0::<n>::INSTR"
    USB      : port COM virtuel "ASRL<n>::INSTR" + serial={...} avec les MÊMES
               réglages que ceux affichés sur le Mercury (Settings → General),
               sinon VISA ouvre le port en 9600 bauds 8N1 par défaut.
    Une seule interface est active à la fois sur le Mercury : choisir la
    bonne dans Settings → General → Remote Access, puis Apply.
"""

from __future__ import annotations

import re

from pyvisa.constants import Parity, StopBits
from qcodes.instrument import InstrumentChannel, VisaInstrument
from qcodes import validators as vals

_PARITY = {"none": Parity.none, "odd": Parity.odd, "even": Parity.even,
           "mark": Parity.mark, "space": Parity.space}
_STOP_BITS = {1: StopBits.one, 2: StopBits.two}


# ---------------------------------------------------------------------------
# Décodage des réponses
# ---------------------------------------------------------------------------

_NUMBER = re.compile(r"^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?")
_PREFIX = {"n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3}


def _extract_value(resp: str) -> str:
    """
    Garde la valeur (avec son unité) d'une réponse READ. Gère les deux formats
    rencontrés :
        STAT:DEV:MB1.T1:TEMP:SIG:TEMP:4.2312K
        STAT:DEV:MB1.T1:TEMP:SIG:VOLT:12.345:mV:VALID   (exemple du manuel)
    Pour les réponses non numériques (ON/OFF...), renvoie le dernier champ.
    """
    parts = resp.strip().split(":")
    if parts and parts[-1] == "VALID":
        parts = parts[:-1]
    for i in range(len(parts) - 1, -1, -1):
        if _NUMBER.match(parts[i]):
            value = parts[i]
            if i + 1 < len(parts) and not _NUMBER.match(parts[i + 1]):
                value += parts[i + 1]          # unité dans un champ séparé
            return value
    return parts[-1]


def _parse_pressure_mbar(value: str) -> float:
    """
    Pression convertie en mbar quelle que soit l'unité renvoyée :
    'mB'/'mbar' → tel quel ; 'B'/'bar' → ×1000 ; 'Pa' → /100 ; 'kPa' → ×10.
    Sans unité reconnue, la valeur est renvoyée telle quelle (à vérifier sur
    la réponse brute : itc.visa_handle.query("READ:DEV:<UID>:PRES:SIG:PRES")).
    """
    v = value.strip()
    m = _NUMBER.match(v)
    if m is None:
        raise ValueError(f"Pression Mercury iTC non numérique : {value!r}")
    number = float(m.group(0))
    unit = v[m.end():].strip().lower()
    factor = {"mb": 1.0, "mbar": 1.0, "b": 1e3, "bar": 1e3,
              "pa": 1e-2, "kpa": 10.0}.get(unit, 1.0)
    return number * factor


def _parse_value(value: str) -> float:
    """
    '4.2312K' → 4.2312 ; '50.000%' → 50.0 ; '12.5mW' → 0.0125 ; '1.0K/m' → 1.0
    Les préfixes n/u/m/k sont convertis en SI (le 'K' de kelvin n'est pas un
    préfixe : il est en majuscule).
    """
    if value.strip().lower() in ("inf", "+inf", "-inf", "nan"):
        return float(value.strip().lower())
    m = _NUMBER.match(value.strip())
    if m is None:
        raise ValueError(f"Réponse Mercury iTC non numérique : {value!r}")
    number = float(m.group(0))
    unit = value.strip()[m.end():]
    if len(unit) > 1 and unit[0] in _PREFIX:
        number *= _PREFIX[unit[0]]
    return number


# ---------------------------------------------------------------------------
# Canaux
# ---------------------------------------------------------------------------

class MercuryiTCSensor(InstrumentChannel):
    """Capteur de température (UID du type 'MB1.T1', 'DB6.T1', ...)."""

    def __init__(self, parent: "MercuryiTC", name: str, uid: str, **kwargs):
        super().__init__(parent, name, **kwargs)
        self.uid = uid
        base = f"DEV:{uid}:TEMP"

        self.add_parameter(
            "temperature",
            label=f"T {name} ({uid})",
            unit="K",
            get_cmd=f"READ:{base}:SIG:TEMP",
            get_parser=_parse_value,
        )
        self.add_parameter(
            "sensor_voltage",
            label=f"Tension capteur {name} ({uid})",
            unit="V",
            get_cmd=f"READ:{base}:SIG:VOLT",
            get_parser=_parse_value,
        )


class MercuryiTCPressure(InstrumentChannel):
    """
    Capteur de pression (carte PRES, UID du type 'DB5.P1') et sa boucle de
    régulation, qui agit sur la vanne pointeau associée (AUX).

    Mots-clés de la boucle relevés sur l'appareil (READ:DEV:<UID>:PRES:LOOP) ;
    la consigne est PRST (en mB), et non TSET comme l'indique le manuel.
    """

    def __init__(self, parent: "MercuryiTC", name: str, uid: str,
                 valve_uid: str | None = None, **kwargs):
        super().__init__(parent, name, **kwargs)
        self.uid = uid
        self.valve_uid = valve_uid
        base = f"DEV:{uid}:PRES:SIG"
        loop = f"DEV:{uid}:PRES:LOOP"

        # --- Boucle de régulation -------------------------------------------
        self.add_parameter(
            "setpoint",
            label=f"Consigne pression {name}",
            unit="mbar",
            get_cmd=f"READ:{loop}:PRST",
            get_parser=_parse_pressure_mbar,
            set_cmd=f"SET:{loop}:PRST:{{:.4f}}",
            vals=vals.Numbers(0, 2000),
        )
        self.add_parameter(
            "enabled",
            label=f"Régulation PID pression {name}",
            get_cmd=f"READ:{loop}:ENAB",
            set_cmd=f"SET:{loop}:ENAB:{{}}",
            val_mapping={True: "ON", False: "OFF"},
        )
        self.add_parameter(
            "flow_auto",
            label=f"Débit (vanne) en automatique {name}",
            get_cmd=f"READ:{loop}:FAUT",
            set_cmd=f"SET:{loop}:FAUT:{{}}",
            val_mapping={True: "ON", False: "OFF"},
        )
        self.add_parameter(
            "flow_percent",
            label=f"Débit manuel {name}",
            unit="%",
            get_cmd=f"READ:{loop}:FSET",
            get_parser=_parse_value,
            set_cmd=f"SET:{loop}:FSET:{{:.3f}}",
            vals=vals.Numbers(0, 100),
        )
        for term in ("P", "I", "D"):
            self.add_parameter(
                term,
                label=f"PID {term} pression {name}",
                get_cmd=f"READ:{loop}:{term}",
                get_parser=_parse_value,
                set_cmd=f"SET:{loop}:{term}:{{:g}}",
            )
        self.add_parameter(
            "pid_table",
            label=f"PID automatique (table) {name}",
            get_cmd=f"READ:{loop}:PIDT",
            set_cmd=f"SET:{loop}:PIDT:{{}}",
            val_mapping={True: "ON", False: "OFF"},
        )
        self.add_parameter(
            "valve",
            label=f"Vanne associée {name}",
            get_cmd=f"READ:{loop}:AUX",
        )
        if valve_uid is not None:
            self.add_parameter(
                "valve_percent",
                label=f"Ouverture vanne {name} ({valve_uid})",
                unit="%",
                get_cmd=f"READ:DEV:{valve_uid}:AUX:SIG:PERC",
                get_parser=_parse_value,
            )

        # --- Mesures du capteur ---------------------------------------------

        self.add_parameter(
            "pressure",
            label=f"P {name} ({uid})",
            unit="mbar",
            get_cmd=f"READ:{base}:PRES",
            get_parser=_parse_pressure_mbar,
        )
        self.add_parameter(
            "sensor_voltage",
            label=f"Tension capteur {name} ({uid})",
            unit="V",
            get_cmd=f"READ:{base}:VOLT",
            get_parser=_parse_value,
        )
        self.add_parameter(
            "sensor_current",
            label=f"Courant capteur {name} ({uid})",
            unit="A",
            get_cmd=f"READ:{base}:CURR",
            get_parser=_parse_value,
        )


class MercuryiTCLoop(InstrumentChannel):
    """
    Boucle de régulation (PID) : portée par le capteur qu'elle régule
    (sensor_uid) et le chauffage qu'elle pilote (heater_uid).
    """

    def __init__(self, parent: "MercuryiTC", name: str,
                 sensor_uid: str, heater_uid: str | None = None, **kwargs):
        super().__init__(parent, name, **kwargs)
        self.sensor_uid = sensor_uid
        self.heater_uid = heater_uid
        loop = f"DEV:{sensor_uid}:TEMP:LOOP"

        self.add_parameter(
            "setpoint",
            label=f"Consigne {name}",
            unit="K",
            get_cmd=f"READ:{loop}:TSET",
            get_parser=_parse_value,
            set_cmd=f"SET:{loop}:TSET:{{:.4f}}",
            vals=vals.Numbers(0, 2000),
        )
        self.add_parameter(
            "enabled",
            label=f"Régulation PID {name}",
            get_cmd=f"READ:{loop}:ENAB",
            set_cmd=f"SET:{loop}:ENAB:{{}}",
            val_mapping={True: "ON", False: "OFF"},
        )
        self.add_parameter(
            "heater_percent",
            label=f"Chauffage {name} (consigne manuelle)",
            unit="%",
            get_cmd=f"READ:{loop}:HSET",
            get_parser=_parse_value,
            set_cmd=f"SET:{loop}:HSET:{{:.3f}}",
            vals=vals.Numbers(0, 100),
        )
        self.add_parameter(
            "ramp_rate",
            label=f"Vitesse de rampe {name}",
            unit="K/min",
            get_cmd=f"READ:{loop}:RSET",
            get_parser=_parse_value,
            set_cmd=f"SET:{loop}:RSET:{{:.4f}}",
            vals=vals.Numbers(0, 100000),
        )
        self.add_parameter(
            "ramp_enabled",
            label=f"Rampe active {name}",
            get_cmd=f"READ:{loop}:RENA",
            set_cmd=f"SET:{loop}:RENA:{{}}",
            val_mapping={True: "ON", False: "OFF"},
        )
        for term in ("P", "I", "D"):
            self.add_parameter(
                term,
                label=f"PID {term} {name}",
                get_cmd=f"READ:{loop}:{term}",
                get_parser=_parse_value,
                set_cmd=f"SET:{loop}:{term}:{{:g}}",
            )
        if heater_uid is not None:
            self.add_parameter(
                "heater_power",
                label=f"Puissance chauffage {name} ({heater_uid})",
                unit="W",
                get_cmd=f"READ:DEV:{heater_uid}:HTR:SIG:POWR",
                get_parser=_parse_value,
            )


# ---------------------------------------------------------------------------
# Instrument
# ---------------------------------------------------------------------------

class MercuryiTC(VisaInstrument):
    """
    Parameters
    ----------
    name, address : comme tout VisaInstrument.
    sensors : dict
        Lettre → UID du capteur. Ex. {"A": "MB1.T1", "B": "DB6.T1", "D": "DB7.T1"}.
        Les lettres A, B et D sont celles que le worker enregistre
        automatiquement dans les données.
    loops : dict
        Numéro → {"sensor": UID régulé, "heater": UID du chauffage}.
        Crée output_1, output_2, ... comme sur le Lakeshore.
    pressures : dict | None
        Nom → UID du capteur de pression. Ex. {"P1": "DB5.P1"} → itc.P1.pressure().
        Pour lire aussi l'ouverture de la vanne de la boucle :
        {"P1": {"uid": "DB5.P1", "valve": "DB4.G1"}} → itc.P1.valve_percent()
    serial : dict | None
        Uniquement en USB / RS232 (adresse ASRL...). Réglages du port, à
        recopier depuis le Mercury, ex. :
        {"baud_rate": 115200, "data_bits": 8, "parity": "none", "stop_bits": 1}
    """

    default_terminator = "\n"

    def __init__(
        self,
        name: str,
        address: str,
        sensors: dict[str, str] | None = None,
        loops: dict[int, dict] | None = None,
        pressures: dict[str, str | dict] | None = None,
        serial: dict | None = None,
        **kwargs,
    ):
        super().__init__(name, address, **kwargs)

        if serial:
            handle = self.visa_handle
            if "baud_rate" in serial:
                handle.baud_rate = int(serial["baud_rate"])
            if "data_bits" in serial:
                handle.data_bits = int(serial["data_bits"])
            if "parity" in serial:
                handle.parity = _PARITY[str(serial["parity"]).lower()]
            if "stop_bits" in serial:
                handle.stop_bits = _STOP_BITS[int(serial["stop_bits"])]

        sensors = sensors or {"A": "MB1.T1"}
        loops = loops or {1: {"sensor": "MB1.T1", "heater": "MB0.H1"}}

        for letter, uid in sensors.items():
            self.add_submodule(letter, MercuryiTCSensor(self, letter, uid))

        for pname, cfg in (pressures or {}).items():
            if isinstance(cfg, str):
                cfg = {"uid": cfg}
            self.add_submodule(
                pname, MercuryiTCPressure(self, pname, cfg["uid"], cfg.get("valve")),
            )

        for n, cfg in loops.items():
            self.add_submodule(
                f"output_{n}",
                MercuryiTCLoop(self, f"output_{n}", cfg["sensor"], cfg.get("heater")),
            )

        self.connect_message()

    # -- Communication ------------------------------------------------------

    def ask_raw(self, cmd: str) -> str:
        """
        Le Mercury répond à toutes les commandes (READ et SET) en répétant la
        commande : on ne garde que la valeur. Une réponse INVALID lève une
        erreur explicite.
        """
        resp = super().ask_raw(cmd).strip()
        if resp.endswith(":INVALID") or ":INVALID:" in resp or resp.endswith("N/A"):
            raise RuntimeError(f"{self.name} : commande refusée {cmd!r} → {resp!r}")
        if cmd.startswith("SET:"):
            if not resp.endswith(":VALID"):
                raise RuntimeError(f"{self.name} : réponse inattendue à {cmd!r} → {resp!r}")
            return resp
        if cmd.startswith("READ:"):
            return _extract_value(resp)
        return resp

    def write_raw(self, cmd: str) -> None:
        """
        Les SET renvoient une réponse : on la lit (et vérifie) systématiquement,
        sinon elle resterait dans le buffer et décalerait la lecture suivante.
        """
        self.ask_raw(cmd)

    def get_idn(self) -> dict[str, str | None]:
        """*IDN? renvoie 'IDN:OXFORD INSTRUMENTS:MERCURY ITC:<série>:<firmware>'."""
        parts = self.ask("*IDN?").split(":")
        parts += [None] * (5 - len(parts))
        return {"vendor": parts[1], "model": parts[2],
                "serial": parts[3], "firmware": parts[4]}

    # -- Outils -------------------------------------------------------------

    def catalog(self) -> list[str]:
        """
        Liste des cartes présentes (READ:SYS:CAT), ex.
        ['DEV:MB1.T1:TEMP', 'DEV:MB0.H1:HTR', 'DEV:DB8.P1:PRES', ...]
        TEMP = capteur de température, HTR = chauffage, PRES = pression.
        """
        resp = super().ask_raw("READ:SYS:CAT").strip()
        resp = resp.removeprefix("STAT:SYS:CAT:")
        items = resp.split("DEV:")[1:]
        return [f"DEV:{it.rstrip(':')}" for it in items]
