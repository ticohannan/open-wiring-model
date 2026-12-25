# Proposals: keeping a configuration current when several people change it

A configuration describes the hardware as it is wired. A change that is only planned does not go into it. It goes into a **proposal**: a small file beside the configuration that changes only what it names. Many proposals can be open at once, from different people working on different things.

## A proposal file

```json
{
  "proposal": "wiremodel.proposal/1",
  "id": "pps-on-pair-4",
  "title": "PPS to the far logger over pair 4",
  "by": "Tico",
  "date": "2026-12-24",
  "status": "open",
  "reason": "The far logger needs the edge; pair 4 of the bus cable is free.",
  "expects": {"devices.pps_b.pins.in": "3"},
  "changes": {
    "devices": {"pps_b": {"components": [{"type": "resistor", "role": "series", "value_ohm": 100}]}}
  }
}
```

| Key | Meaning |
| --- | --- |
| `id` | Short name, unique in the folder |
| `status` | `open` (planned), `built` (the hardware now matches), `withdrawn` |
| `changes` | Merged into the configuration. An object is merged key by key; any other value replaces what was there; `null` removes a key. A list is replaced whole |
| `expects` | Values the proposal was written against, as dotted paths (`links.rs485.stations.0.node`). When the configuration no longer holds them, the proposal is reported as stale |
| `reason` | One or two sentences. The why is what a later reader cannot rebuild |

File names sort the order in which proposals are applied: `10-bus-order.json`, `20-pps-on-pair-4.json`.

## The cycle

1. **Propose.** Write the file. Change nothing else.
2. **Check.** `python -m wiremodel proposals config.json proposals/ --write merged.json` applies every open and built proposal, prints each one's changes in plain lines, and reports
   - a **conflict**: two proposals set the same value differently, or one replaces something another changes part of;
   - a **stale** proposal: the configuration moved under it.
   Exit code 1 on either.
3. **Build** drawings, checks and decks from the merged file. A check that was ok and now fails is the proposal's doing: the report says which.
4. **Wire it.** When the hardware matches, set `status` to `built`.
5. **Fold in.** Someone with the hardware in front of them copies the proposal's changes into the configuration and deletes the proposal file, in one commit. The merged result is the same before and after, which the check confirms.

Withdrawn proposals stay in the folder as long as their reason is worth keeping, then go.

## Rules that keep it working

- One topic per proposal. Two things that can be decided separately are two files.
- A proposal never edits the configuration, and the configuration is never edited to match a plan.
- Nothing made by the build is edited by hand.
- A proposal that replaces a list (such as the order of stations on a bus) conflicts with any other proposal touching that list. That is intended: the two authors have to agree.
- Measured values are not proposals. They go straight into the configuration with the label `measured`, the instrument and the date.
