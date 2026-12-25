# open-wiring-model

Wiring models kept as configuration files. From one JSON file, `wiremodel` makes

- a **system drawing**: every board and the links between them;
- a **board drawing** for each board (a controller and the parts around it, on a protoboard or a circuit board): which pin goes to which part;
- a **link drawing** for each link between boards, with every electrical quantity on it and where that quantity comes from;
- **checks** on each link, calculated by hand formulas, with the unknowns allowed to move over their ranges;
- **ngspice decks** for the same circuits, run when ngspice is installed, so that a simulated figure stands beside each calculated one;
- a **report** listing every quantity as documented, measured, calculated or assumed, and which assumed ones to measure first.

Nothing made is edited by hand: change the configuration and build again.

Python 3.10 or later, no other Python package needed. BSD-3-Clause, copyright Tico Hannan.

## Try it

```
pip install .
python -m wiremodel check examples/two-loggers.json
python -m wiremodel build examples/two-loggers.json out
```

`out/report.md` is the place to start reading. With ngspice on the PATH (or its path in the environment variable `NGSPICE`) the build also runs the decks; without it the report says so and gives the calculated figures alone.

## Commands

| Command | Does |
| --- | --- |
| `python -m wiremodel check SYSTEM [--strict]` | Problems in the file and each check's verdict. Exit code 1 on a problem or a failing check; with `--strict` also on a check that depends on an unknown |
| `python -m wiremodel build SYSTEM FOLDER [--no-sim]` | Writes drawings, decks, `report.md` and `results.json` |
| `python -m wiremodel current SYSTEM FOLDER` | Exit code 1 when the folder was built from another version of the file |
| `python -m wiremodel proposals CONFIG FOLDER [--write MERGED]` | Applies a folder of proposed changes to any JSON configuration; reports conflicts and stale proposals |
| `python -m wiremodel run DECK` | Runs one deck in ngspice and prints its measurements |
| `python -m wiremodel library` | Lists the modules and cables known |

## The ideas

**Every number carries its label.** A quantity is `{"typ": ..., "min": ..., "max": ..., "unit": ..., "label": ...}` with the label `documented`, `measured`, `calculated`, `simulated` or `assumed`. A bare number is refused. An unknown is an assumed quantity with a wide range. See [docs/system-file.md](docs/system-file.md).

**Modules are black boxes.** A Teensy, a Raspberry Pi or a sensor breakout is described by its ports only, each by the handful of quantities a link needs (thresholds, output resistance, capacitance, supply limits). How to fill those in from a data sheet, and how to measure them when no data sheet says, is in [docs/black-box-modules.md](docs/black-box-modules.md).

**A check has three verdicts.** `ok` when it passes wherever the unknowns land, `fails` when it fails at the typical values, and `depends` when the unknowns decide it. For the last two the report ranks the unknowns by how far each moves the result: that is the list of what to measure.

**Changes arrive as proposals.** A proposal is a small file that changes only what it names. A folder of them is applied to the configuration, conflicts between two proposals are reported, and the drawings and checks are made again. See [docs/proposals.md](docs/proposals.md).

**Decks and formulas describe the same circuit.** What each link model contains, what it leaves out, and how to install ngspice: [docs/links-and-decks.md](docs/links-and-decks.md).

## Link models so far

| Type | Circuit | Checks |
| --- | --- | --- |
| `rs485` | Stations in cable order, each with receiver, optional termination and bias; stubs; one station sends a 0 bit and lets go | Idle level, driven level, time to read 1 again (modules that drive only the 0), echo time against the bit |
| `pulse` | One logic output to several inputs, each over its own run, with optional series resistors | High level above the threshold, highest voltage at each input, difference in arrival time, crossing the threshold more than once |
| `feed` | Supply, fuse, cable, load with its capacitance and a step in current | Voltage at peak current, lowest voltage in the step, supply above the load's maximum |

The drawings are block drawings with every value written on them, not symbol schematics.

## State

The formulas are tested against hand calculation. The comparison of each deck with its formulas runs in CI, where ngspice is installed. Nothing here has been compared with a measurement yet.
