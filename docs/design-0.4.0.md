# Design of 0.4.0: three further kinds of diagram

0.4.0 adds phasor diagrams, control block diagrams and single-line
diagrams beside the schematic. This page fixes what the kinds share and
the form of each description, so that the forms can be read before code
depends on them. The phasor and block forms are implemented; the single-line form is the
intended form and may change in its pull request.

## What every kind shares

- One top-level field, `diagram`, names the kind: `schematic` (the default
  when the field is absent, so every earlier document stays valid),
  `phasor`, `block`, `single_line`.
- A description says what, never where. No kind has a field for a position,
  a size, a route or a colour; an unknown field is refused.
- The engine places everything. What it cannot place well it refuses in one
  sentence naming the part and the rule; nothing is written.
- Every drawing is read back from the SVG text that would be written and
  compared with the description. If the two differ, nothing is written.
  The schematic's read-back (`aipe_sketch/validate.py`) is untouched; each
  further kind has its own check beside its module
  (`aipe_sketch/diagrams/<kind>_check.py`).
- `validate`, `render`, `kinds --diagram KIND` and `examples [--diagram
  KIND]` dispatch on the kind. `--narrow`, `--width-px` and `--style light`
  apply to every kind.
- One report form: `diagram`, `description` (name, sha256, counts),
  `validation`, `read_back`, `layout` (`acceptable`,
  `not_acceptable_because`), `outputs`, `svg`, `status`, `limitations`. A
  schematic's report keeps its older keys and carries these beside them.

## Phasor diagram (implemented)

See [phasor-diagram.md](phasor-diagram.md). Read-back: every drawn tip
equals its complex value at the stated scale; every sum said to close
closes.

## Block diagram (implemented)

See [block-diagram.md](block-diagram.md).

```json
{"version": 1, "diagram": "block", "name": "Speed control with an inner current loop",
 "blocks": [
   {"name": "sum_w", "kind": "sum"},
   {"name": "pi_w", "kind": "block", "label": "PI"},
   {"name": "sum_i", "kind": "sum"},
   {"name": "pi_i", "kind": "block", "label": "PI"},
   {"name": "plant_e", "kind": "block", "label": "1/(R + sL)"},
   {"name": "plant_m", "kind": "block", "label": "1/(Js)"}],
 "signals": [
   {"name": "w_ref", "from": null, "to": [{"block": "sum_w", "sign": "+"}]},
   {"name": "e_w", "from": "sum_w", "to": ["pi_w"]},
   {"name": "i_ref", "from": "pi_w", "to": [{"block": "sum_i", "sign": "+"}]},
   {"name": "e_i", "from": "sum_i", "to": ["pi_i"]},
   {"name": "u", "from": "pi_i", "to": ["plant_e"]},
   {"name": "i", "from": "plant_e", "to": ["plant_m", {"block": "sum_i", "sign": "-"}]},
   {"name": "w", "from": "plant_m", "to": [null, {"block": "sum_w", "sign": "-"}]}]}
```

A signal has one source (`null`: it enters the diagram) and one or more
sinks (`null`: it leaves the diagram); a sink at a summing point carries a
sign. The first listed sink continues the forward path. The engine puts
each forward path on a line and leads returns and links round them. Read-back, from the drawn arrows: every
signal's source and set of sinks, and every sign at every summing point,
equal the description.

## Single-line diagram (intended form)

```json
{"version": 1, "diagram": "single_line", "name": "Two-bus feeder",
 "buses": [{"name": "B1", "label": "110 kV"}, {"name": "B2", "label": "20 kV"}],
 "elements": [
   {"name": "G1", "kind": "generator", "at": "B1"},
   {"name": "T1", "kind": "transformer", "between": ["B1", "B2"]},
   {"name": "Q1", "kind": "breaker", "in": "T1", "side": "B1"},
   {"name": "L1", "kind": "line", "between": ["B2", "B3"]},
   {"name": "Ld1", "kind": "load", "at": "B2"}]}
```

A bus is one node however long it is drawn. An element hangs `at` one bus
or lies `between` two; a switching or measuring device sits `in` a branch
on the side of one bus. Read-back, from the drawn lines with each busbar
as one node: the connectivity equals the description. Symbols come from
the CC0 sheet where it has them, otherwise they are this project's own
drawings in common usage (adapted from AIPE Academy's kit where it has
them); no standard's symbol table is copied.

## Order

1. The architecture of kinds, with the phasor diagram.
2. The block diagram.
3. The single-line diagram; version 0.4.0 in the files; README, `aipe.yaml`
   and the plugin descriptions reworded for what the tool then draws.
