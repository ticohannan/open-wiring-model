# The system file

One JSON file describes a system. Schema name: `wiremodel/1`.

```json
{
  "schema": "wiremodel/1",
  "name": "what this is",
  "boards": { "<board id>": { ... } },
  "links": { "<link id>": { ... } },
  "modules": { },
  "cables": { }
}
```

`modules` and `cables` are optional: they add to the library shipped with the package, or replace entries of the same id. A project can also keep its own library folder with a `modules.json` and a `cables.json`.

## Quantities

Every electrical value is written as a quantity:

```json
{"typ": 100, "min": 95, "max": 105, "unit": "ohm", "label": "assumed", "source": "", "date": "", "note": "5 % resistor"}
```

| Key | Meaning |
| --- | --- |
| `typ` | The value used in the typical case. May be left out when `min` and `max` are given: the middle is used, the geometric middle when the range is wider than a decade |
| `min`, `max` | The range the value may lie in. Leave both out for a value without spread |
| `unit` | `ohm`, `F`, `H`, `V`, `A`, `s`, `m`, `ohm/m`, `s/m` |
| `label` | `documented`, `measured`, `calculated`, `simulated` or `assumed`. Required |
| `source`, `date` | For `documented`: the data sheet or standard and when it was read. For `measured`: who, with which instrument, when |
| `note` | Anything a reader should know, such as how to measure it |

Documented and measured quantities count as known. An unknown is an assumed quantity; give it a range as wide as the doubt. The drawings show assumed values in orange with a question mark, and the report ranks them by how much they matter.

## Boards

A board is the set of parts around one controller, joined on a protoboard with jumpers and sockets or on a circuit board.

```json
"logger_far": {
  "label": "Far logger",
  "construction": "protoboard with jumpers",
  "controller": {"module": "teensy41", "label": "Teensy 4.1"},
  "parts": {
    "rs485": {"module": "xy485", "label": "XY-485", "blackbox": true}
  },
  "wires": [
    {"from": ["controller", "1"], "to": ["rs485", "TXD"], "signal": "tx"},
    {"from": ["controller", "VIN"], "to": ["cable", "+5 V"], "signal": "5 V", "via": "0.5 A fuse", "label": "assumed"}
  ]
}
```

A wire runs from a controller pin to a pin of a part. `via` names a component in the wire; `label` colours the wire like a quantity. The check reports a controller pin that carries two different signals (unless the wire says `"shared": true`, as on an I2C or SPI bus) and a wire to a part that does not exist.

## Links

A link joins boards. Three types have a model; other types are refused.

### `rs485`

```json
"rs485": {
  "type": "rs485", "label": "RS485 control bus", "baud": 115200, "cable": "cat5e_pair",
  "stations": [
    {"board": "logger_far", "module": "xy485", "termination": false},
    {"board": "logger_near", "module": "xy485", "termination": false, "stub_m": {...}},
    {"board": "master", "module": "xy485", "termination": true, "bias_ohm": {...}, "powered": true}
  ],
  "segments_m": [{...}, {...}]
}
```

Stations are listed in the order they sit along the cable; `segments_m` holds the cable length between neighbours, so there is one entry fewer than stations. `stub_m` is the length from the main cable to the module. `bias_ohm` is added bias at that station: the sum of the resistor from A to the supply and the one from B to ground. `"powered": false` marks a station that is connected but off (its bias is then left out).

### `pulse`

```json
"pps": {
  "type": "pulse", "label": "GPS pulse per second", "skew_limit_s": 1e-6,
  "source": {"board": "master", "module": "gps_pps", "port": "PPS"},
  "series_ohm": {...},
  "runs": [
    {"to": {"board": "logger_far", "module": "teensy41", "port": "gpio_in"},
     "cable": "cat5e_pair", "length_m": {...}, "series_ohm": {...}}
  ]
}
```

Each input has its own run from the source. `series_ohm` at the link is a resistor at the output before the runs split; `series_ohm` in a run is a resistor at the start of that run only.

### `feed`

```json
"feed_far": {
  "type": "feed", "label": "5 V to the far logger",
  "source": {"board": "master", "module": "supply_5v", "port": "out"},
  "load": {"board": "logger_far", "module": "teensy41", "port": "VIN"},
  "cable": "cat5e_pair", "pairs": 2, "length_m": {...}, "fuse_ohm": {...},
  "i_typ": {...}, "i_peak": {...}
}
```

`pairs` is the number of pairs carrying the current in parallel. `i_typ` and `i_peak` replace the load module's own figures for this link.

## What is made

| File | Content |
| --- | --- |
| `system.svg` | Boards in a row, one lane per link, coloured by the link's worst verdict |
| `board-<id>.svg` | One board's wires |
| `link-<id>.svg` | One link with every quantity and the calculated checks |
| `decks/<link>__typ.cir` | ngspice deck at the typical values |
| `decks/<link>__worst.cir` | ngspice deck at the values that give the least margin |
| `waves-<link>.svg` | The voltages the two decks gave, with the levels the checks use; only when ngspice ran |
| `report.md` | Everything in one page |
| `results.json` | The same as data, with the fingerprint of the system file it was made from |
