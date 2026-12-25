# Link models, their formulas and their decks

Each link type has one circuit. The hand formulas and the ngspice deck both describe that circuit, so their results can be compared; where they differ by more than the formula's stated roughness, one of them is wrong.

## ngspice

ngspice is a free circuit simulator (https://ngspice.sourceforge.io). `wiremodel` looks for `ngspice` (or `ngspice_con` on Windows) on the PATH, or takes the full path from the environment variable `NGSPICE`.

- Linux: `sudo apt-get install ngspice`.
- Windows: download the 64-bit package from the ngspice site, unzip it (for example to `C:\Spice64`), and either add `C:\Spice64\bin` to the PATH or set `NGSPICE=C:\Spice64\bin\ngspice_con.exe`. No internet is needed afterwards.

Without ngspice everything else still works; the report then carries calculated results only.

A deck is plain text. Its head lists every parameter value it was written with and that value's label. It can be opened and changed in any SPICE program for a what-if, but a changed deck is a scratch copy: the build writes the decks again.

`python -m wiremodel run decks/<name>.cir` runs one deck and prints its measurements. Each deck also writes `waves.data` beside itself when run by hand (time in the first column, one voltage per further column) for plotting against a scope capture.

## `rs485`

**Circuit.** Differential: every node voltage is A minus B. The cable between neighbouring stations is a ladder of inductors, capacitors and the conductors' resistance, with the cable's impedance and delay, in sections shorter than a third of the driver's edge. Each station hangs on a stub (a short ladder) and consists of the receiver's resistance and capacitance, the termination when switched on, and bias resistors to the station's supply. The first powered station drives one 0 bit and lets go.

For a module whose `drive` is `low_only` (automatic direction: the driver is on only while a 0 is sent) the driver is a source behind a switch. For `both` it is a source that swings both ways behind a resistor.

**Formulas.** The idle level and the driven level are the DC solution of bias, terminations and receivers, with the cable's resistance left out. The time for a released line to read 1 again is the time constant of the total capacitance (cable and inputs) against all conductances, from the driven level up to the threshold.

**Checks.**

| Check | Limit | Basis |
| --- | --- | --- |
| Idle level | at least 200 mV | TIA-485 receiver threshold |
| Driven level | at least 200 mV | TIA-485 receiver threshold |
| Time to read 1 again (`low_only`) | at most 0.35 bit | assumed: a UART samples mid-bit |
| Echo's round trip (information) | at most 0.1 bit | assumed: below that, termination is not needed for signal quality |

**Left out.** Common-mode voltage between stations' grounds; the receivers' own delay and hysteresis; loss in the cable at high frequency; a second station driving at the same time.

## `pulse`

**Circuit.** A source with a linear edge behind its output resistance, an optional resistor before the runs split, then one lossless line per input with an optional resistor at its start and the input's capacitance at its end.

**Formulas.** The waves on every run are followed in time (Bergeron's method), so reflections from each far end, and their effect on the other runs through the shared source node, are included. Tested against the textbook cases: a matched source, a strong source into an open line (the far end doubles), a weak source (the far end climbs in steps) and a run short enough to be a resistor and a capacitor.

**Checks.**

| Check | Limit | Basis |
| --- | --- | --- |
| High level above the highest input threshold | at least 0.3 V | assumed noise margin |
| Highest voltage at an input | at most that input's limit | the input's absolute maximum |
| Difference between inputs in arrival | `skew_limit_s`, 1 µs if not given | what the receiving clock resolves |
| First to last crossing of the threshold (information) | at most 1 ns | one clean edge |

**Left out.** The inputs' protection diodes, which clamp an overshoot in practice (so the calculated peak is an upper bound); loss; coupling from neighbouring pairs.

## `feed`

**Circuit.** A DC source with its resistance, the fuse's resistance, the cable's loop resistance and inductance (pairs in parallel share both), the load's capacitance, and a load current that steps from typical to peak in 1 µs.

**Formulas.** Voltage at the load at typical and at peak current from the loop resistance. The dip in the step is bounded by the current step times the square root of inductance over capacitance, below the settled voltage.

**Checks.** Voltage at peak current and lowest voltage in the step against the load's minimum; the source's voltage against the load's maximum.

**Left out.** The supply's own response to a load step; the load's regulator; a fuse's resistance rising as it warms.

## Typical and worst

For each check the formulas are evaluated at the typical values and at every combination of minimum and maximum of the parameters that move it most (up to twelve; seven for a pulse link, whose formula is slower). The deck named `__worst` is written at the combination that gives the least margin on the tightest real check; the report names that check.
