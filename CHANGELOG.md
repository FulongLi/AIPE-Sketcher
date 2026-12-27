# Changelog

What a user of AIPE Sketcher would notice, newest first. Version numbers are
those of the package, the two plugin manifests, `aipe.yaml` and the README,
which a test keeps in step.

## Unreleased (towards 0.3.0)

### Added

- Many everyday circuits that 0.2.0 refused now draw, from placement rules
  alone and with the connectivity read-back unchanged: flyback (three dot
  arrangements) and forward converters, buck-boost, SEPIC and Cuk, single-phase
  and three-phase diode rectifiers, a boost PFC stage, an interleaved boost,
  a synchronous buck with input filter, a four-switch buck-boost, a
  full-bridge LLC and an LLC with bridge rectifier, an H-bridge with LC
  filter, three-phase inverters with output inductors or an RL load, a
  three-phase source with star load, two sources feeding one node, RC
  ladders and blocks of many parallel branches, and a flyback with an RCD
  clamp beside its primary. The rules are listed in
  [docs/layout-rules.md](docs/layout-rules.md); 30 such circuits are kept as
  regression inputs in `tests/fixtures/circuits`.
- A transformer's winding dots are drawn where the circuit puts them: the
  symbol is turned over, or drawn with the dot of its secondary at the lower
  end, so a flyback shows its dots at opposite ends. Circuit IR is unchanged:
  `p1` and `s1` are the dotted terminals.
- A second, net-aware routing pass for nets the first pass leaves touching
  another net. The report lists them under `layout.rerouted_nets`.

### Changed

- A drawing in which a rerouted net takes a detour, or runs less than one
  grid step beside another net, is reported as not acceptable, with a fault
  naming the net, instead of being written as a good drawing. One known
  case: a three-level NPC leg.
- When a layout is not acceptable the report says why in plain words under
  `layout.not_acceptable_because`, and the human summary prints it first;
  the detailed measurements follow under a heading that says an acceptable
  drawing may have some of them.
- Labels: a source keeps its own designator when the circuit has several
  sources or when the user named it (three sources no longer all read
  V<sub>in</sub>); the only source with a plain ref (`V1`, `Vin`) is still
  drawn V<sub>in</sub>. A designator that is a word (`Rsense_shunt_1`) or does
  not begin with a Latin letter (a Chinese name) is drawn whole and upright
  instead of as one character with the rest as a subscript. `R_sense` asks for
  a subscript with an underscore.
- `parallel_rc_block` (reference circuit): the label of C1 no longer stands
  between C1 and R1; with three or more parts in parallel every label goes
  to the right of its part and the next part keeps clear of it. The other 13
  reference drawings are byte-for-byte unchanged.

- Rendering is several times faster: the symbol sheet is read once per run
  instead of once per layout candidate. All 14 reference circuits now render
  in about 1 s instead of 10 s. The drawings are byte-for-byte the same.
- An unknown component kind is reported as such, with the nearest known kind
  and the list of kinds, instead of "declare unique electrical ports". A net
  that is short only because of a component already reported is no longer
  reported a second time.
- When the engine cannot lay a circuit out without wires of different nets
  touching, the report says so in plain words under
  `drawing_connectivity.explanation`: it is a limit of the engine, the Circuit
  IR is not at fault, and no SVG was written. Internal layout hints moved from
  the fault list to `drawing_connectivity.engine_hints` and are no longer
  printed in the human summary.

## 0.2.0

- Codex and Claude Code plugin with one shared Skill, the `aipe-sketcher`
  command line (`validate`, `render`, `examples`, `kinds`, `state`), a JSON
  report for every drawing, and packaging as a Python wheel that carries the
  symbol sheet.
- Product renamed from AIPE Sketch to AIPE Sketcher; every machine identifier
  (`aipe.sketch`, the Engineering State extension, the Python package
  `aipe_sketch`) is unchanged.
- Licence changed to MIT for code and documentation on 2026-12-12
  ([history](docs/licence-history.md)); the symbol sheet stays CC0 1.0.

## 0.1.0

- Circuit IR as the electrical source of truth, automatic planning from the
  circuit graph, 14 reference circuits, connectivity read back from the drawn
  wires, and the AIPE Engineering State adapter with a provenance sidecar.
