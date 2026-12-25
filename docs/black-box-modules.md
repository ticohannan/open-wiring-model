# Describing a module without its schematic

A Teensy, a Raspberry Pi, a GPS board or a cheap transceiver module comes without a full schematic, or with none. A link model does not need one. It needs, for each pin or port that takes part in a link, a handful of numbers. This page says which, where to find them, and how to measure the ones nobody documents.

## Three levels, used together

1. **The port table.** What the data sheet, the maker's page or a standard says: thresholds, output level, supply range. Label `documented`, with the source and the date it was read.
2. **A stand-in circuit.** Each port becomes a few ideal parts in the deck: an output is a source behind a resistor with an edge time; an input is a capacitor and a threshold; a supply input is a capacitor and a current. Values nobody documents start as `assumed` with a wide range.
3. **Measurement.** A value measured on the actual module replaces the assumed one: label `measured`, source "who, instrument, date". The range shrinks to the measurement's uncertainty and the checks that depended on it settle.

A maker's own SPICE or IBIS model, where one exists, belongs with the project's third-party files under its own licence. Refer to it; do not copy its content into a module description.

## Port kinds and their quantities

| Kind | Quantities | Meaning |
| --- | --- | --- |
| `logic_out` | `v_high`, `r_out`, `t_edge` | High level, output resistance, 10 to 90 % edge time |
| `logic_in` | `v_ih`, `v_il`, `v_max`, `c_in` | Thresholds, highest voltage allowed, capacitance |
| `rs485` | `vcc`, `v_open`, `r_out`, `t_edge`, `r_in`, `c_in`, `bias`, `termination`, `threshold`, and `drive` (`both` or `low_only`) | Differential driver and receiver; `bias` is the sum of the module's own pull-up on A and pull-down on B, left out when it has none |
| `supply_out` | `volts`, `r_out` | A supply |
| `supply_in` | `v_min`, `v_max`, `i_typ`, `i_peak`, `c_bulk` | What a board needs at its supply pin |

Add a module by writing its entry in a `modules.json` (a project's library folder) or in the system file's `modules` section. Use `"blackbox"` for a sentence on what is and is not known about it.

## Measuring the unknowns

With power off unless stated. Write down the instrument and its range with every value.

| Quantity | How | Instrument |
| --- | --- | --- |
| Bias resistors on an RS485 module | Resistance from A to the module's supply pin and from B to ground, module unpowered and off the bus. Enter their sum | Multimeter |
| Termination | Resistance between A and B with the jumper fitted, unpowered and off the bus | Multimeter |
| Idle level of a bus | Voltage between A and B with every station powered and silent | Multimeter |
| Capacitance between A and B of a module, or of an input pin with its wiring | Capacitance at 10 kHz or more, unpowered. Subtract the leads: measure them open first | LCR meter |
| Capacitance of a cable run | Capacitance between the two conductors with the far end open, at 1 kHz to 10 kHz. Divide by the length for the per-metre value | LCR meter |
| Inductance of a cable run | Inductance with the far end shorted, at 10 kHz to 100 kHz | LCR meter |
| Characteristic impedance | The square root of inductance over capacitance from the two rows above | Calculated |
| Delay per metre | The square root of inductance times capacitance, divided by the length | Calculated |
| Conductor resistance | Resistance of the loop with the far end shorted, divided by twice the length. Subtract the meter leads | Multimeter (four-wire if it has it) |
| Output level and edge time of a logic output | The pin on a scope with a short ground lead and nothing else connected. A slow scope shows its own edge time: note the scope's bandwidth; the true edge is at most what is seen | Oscilloscope |
| Output resistance of a logic output | High level with no load, then with a known resistor to ground (for example 330 Ω): r_out = R x (V_open / V_loaded - 1) | Multimeter or scope |
| Driver of an RS485 module | Voltage between A and B while the module sends a long run of zeros (a break), with no load and then with 120 Ω across: gives `v_open` and `r_out` the same way | Scope, or multimeter if the break is held long enough |
| Supply current of a board | A meter in series, or the voltage across a small series resistor on a scope for the peak | Multimeter, scope |
| Fuse or lead resistance | Voltage across it at a known current | Multimeter |

An old oscilloscope is enough for most of these. Its bandwidth limits what edge it can show: the edge seen is about the square root of (true edge squared plus (0.35 / bandwidth) squared). Enter the result as a maximum when the scope is the slower of the two.

## From measurement to file

Replace the quantity, keep the old one in version control:

```json
"bias": {"typ": 9400, "min": 9300, "max": 9500, "unit": "ohm", "label": "measured",
         "source": "M. Roach, Fluke 87V, both resistors summed, module 2 of 4", "date": "2026-12-29"}
```

Build again. The report's "measure first" lists show what is still worth measuring.
