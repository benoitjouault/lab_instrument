# lab_instrument

QCoDeS drivers for the lab instruments, packaged so that `import instruments` works from any folder and on every computer.

| module | class | instrument |
|---|---|---|
| `perkinelmer_7225` | `PerkinElmer7225` | PerkinElmer / EG&G 7225 lock-in amplifier |
| `mercury_itc` | `MercuryiTC` | Oxford Instruments Mercury iTC temperature controller (+ pressure / needle valve) |
| `keithley7001` | `Keithley7001` | Keithley 7001 switch mainframe with a 4×10 matrix card |
| `Yokogawa_FG120` | `YokogawaFG120` | Yokogawa FG120 function generator |
| `elapsedtime` | `ElapsedTime` | QCoDeS parameter: time elapsed since `reset()` |

## Installation

In the Anaconda environment used for measurements:

```bash
git clone git@github.com:benoitjouault/lab_instrument.git
cd lab_instrument
pip install -e .
```

With `-e` (editable), a fix in a driver is picked up right away, without reinstalling.

## Usage

```python
from instruments import PerkinElmer7225

li = PerkinElmer7225("lockin1", "GPIB0::13::INSTR")
li.oscillator_amplitude(0.01)   # Vrms
li.oscillator_frequency(17)     # Hz
li.dac1(-0.5)                   # V, rear-panel DAC output
x, y = li.xy()                  # X and Y read at the same instant
```

The old import paths still work: `from instruments.perkinelmer_7225 import PerkinElmer7225`.

`examples/check_instruments.py` connects to each instrument and prints a few readings, which is handy for checking addresses and wiring.

## PerkinElmer 7225: parameters

| parameter | command | unit | access |
|---|---|---|---|
| `x`, `y`, `xy`, `r`, `phase` | `X.` `Y.` `XY.` `MAG.` `PHA.` | V, deg | read |
| `frequency` | `FRQ.` | Hz | read (reference frequency) |
| `oscillator_frequency` | `OF.` | Hz | read / write, 1 mHz – 120 kHz |
| `oscillator_amplitude` | `OA.` | V rms | read / write, 0 – 5 V |
| `sensitivity`, `time_constant` | `SENS`, `TC` | index | read / write (tables in the manual) |
| `sensitivity_value`, `time_constant_value` | `SENS.`, `TC.` | V, s | read |
| `dac1`, `dac2` | `DAC. n` | V | read / write, ±12 V |

## Tests

```bash
pip install -e ".[dev]"
pytest
```

No hardware needed: the 7225 is simulated with pyvisa-sim (`tests/sim_7225.yaml`), the matrix logic runs on an in-memory state, and the Mercury response parsers are tested on sample replies.
