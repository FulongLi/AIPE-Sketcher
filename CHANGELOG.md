# Changelog

What a user of AIPE Sketcher would notice, newest first. Version numbers are
those of the package, the two plugin manifests, `aipe.yaml` and the README,
which a test keeps in step.

## Unreleased

### Fixed

- `aipe.yaml` names single-line, block and phasor diagrams among its
  capabilities, inputs and outputs, so an agent that matches on them finds
  the tool. In 0.4.0 only its description did. Every earlier id is
  unchanged, and a test now holds the lists to the kinds the package draws.

## 0.4.0

### Added

- Kinds of diagram. A document may name its kind in a top-level `diagram`
  field; without it a document is a schematic, as before. `validate`,
  `render`, `kinds --diagram KIND` and `examples --diagram KIND` dispatch on
  it, `--narrow` and `--style light` apply to every kind, and every report
  carries the same keys (`diagram`, `description`, `validation`,
  `read_back`, `layout`, `outputs`, `status`); a schematic's report keeps
  its older keys beside them.
- Phasor diagrams (`"diagram": "phasor"`): complex values as arrows. The
  description gives each phasor's value and scale, the sums that close and
  the angles to mark; the engine finds scales and origin and places the
  names. The drawing is read back from its SVG and written only if every
  drawn tip equals its value at the stated scale and every sum closes.
  Five examples (`examples --diagram phasor`). The placement of names and
  arcs is adapted from the phasor kit of AIPE Academy (MIT, same owner).
- Block diagrams (`"diagram": "block"`): blocks, summing points and
  signals. The description gives each signal's source and sinks and the
  sign each carries at a summing point; the engine finds the forward
  paths, leads returns and links at right angles and places signs and
  names. The drawing is read back from its SVG as geometry and written
  only if every drawn arrow has exactly the source, sinks and signs
  described. A layout score with a floor keeps a faithful but sprawling
  drawing from being written. The narrow edition runs a long path top to
  bottom and holds main text to 11 px. Kinds: block, summing point, gain,
  limiter. Five
  examples (`examples --diagram block`). The conventions are those of the
  block kit of AIPE Academy; placement, routing and read-back are new.
- Single-line diagrams (`"diagram": "single_line"`): busbars, elements at
  one bus or between two, and switching devices in each branch, each
  breaker and disconnector with its state (closed or open), drawn and
  read back. A bus is AC or DC; only a converter joins the two. The
  engine lays the bars out level under level from the infeed and leads
  ring branches round the others. The drawing is read back from its SVG
  with every busbar as one node and written only if its connectivity
  equals the description. The symbols are this project's own drawings in
  common usage, most adapted from AIPE Academy's kit; none follows or
  copies a standard's symbol table. Four examples
  (`examples --diagram single_line`).
- The README, `aipe.yaml`, the plugin manifests and the package
  description now say what the tool draws: schematics, single-line, block
  and phasor diagrams. The Registry id `aipe.sketch` is unchanged.
- `examples --list` now also lists the examples of other kinds, each row
  with its `diagram`; `examples --all` renders them too.

## 0.3.0

### Added

- Annotations: an optional `annotations` list in the Circuit IR document
  names voltages across parts or between two nodes (`+`, `−` and a name), currents through parts
  (an arrowhead on the wire and a name) and nodes. The engine places them;
  they are not part of the circuit's hash and add no wire.
- `--style light`: the same drawing on the AIPE website's paper and ink
  (page `#fdfcf9`, ink `#241c10`). The default look is unchanged.
- Narrow edition: `--narrow` (390 px) or `--width-px PX` enlarges the label
  text, and the room reserved for it, so that a wide drawing is still
  readable in a narrow column; the report says what text and symbol size it
  achieves, and a circuit too wide for the column is refused with that
  reason. Of the 24 reference circuits, 10 need larger text (up to 1.8
  times) and all fit.
- Ten more reference circuits (24 in all): `flyback`, `forward`, `sepic`,
  `cuk`, `synchronous_buck`, `bridge_rectifier`, `totem_pole_pfc`,
  `full_bridge_llc`, `three_phase_inverter_rl`, `three_phase_source_load`.
  Their assumptions are listed in the skill's reference-circuits page.
- Component kinds, each the symbol sheet's own symbol: `schottky`, `zener`,
  `led`, `thyristor`, `npn`, `pnp`, `fuse`, `varistor`, `chassis_ground`; and
  `vsource_ac`, the sheet's source circle with a sine drawn over it;
  `coupled_inductors`, the sheet's transformer without its core; and `pmos`,
  a p-channel MOSFET, which the sheet lacks and which is drawn here.
- Values: a part's value is drawn as a second line under its designator,
  from `attrs.value` as written or from `resistance_ohm`, `capacitance_f`,
  `inductance_h`, `voltage_v` or `current_a` with an SI prefix. `--no-values`
  (and `values=False`) draws designators only. A circuit without such
  attributes is drawn as before.
- Many everyday circuits that 0.2.0 refused now draw, from placement rules
  alone and with the connectivity read-back unchanged: flyback (three dot
  arrangements, also with an RCD clamp), forward and two-switch forward,
  buck-boost, SEPIC, Cuk and Zeta, synchronous buck with input filter (plain
  or damped), synchronous boost, boost followed by buck, four-switch
  buck-boost, interleaved boost and buck, single-phase and three-phase diode
  rectifiers, a voltage doubler, boost and totem-pole PFC stages, an active
  three-phase rectifier, half and full bridges with LC or LCL filters or a
  split DC link, three-phase inverters with output inductors or an RL load,
  full-bridge LLC, LLC with bridge rectifier or split resonant capacitors,
  CLLC, LCC and series resonant converters, DAB with series inductor,
  isolated half-bridge and phase-shifted and current-fed full bridges, a
  bidirectional converter with a battery, a three-phase source with star
  load, a Wheatstone bridge, and passive networks (ladders, pi and T
  networks, many parallel branches). The rules are listed in
  [docs/layout-rules.md](docs/layout-rules.md), which also says how far they
  have been tried: on two sets of circuits not looked at before, about half
  were acceptable at the first attempt and none was drawn wrongly. 78
  circuits are kept as regression inputs in `tests/fixtures/circuits`: 70
  drawn by the rules, 8 as known limits.
- A transformer's winding dots are drawn where the circuit puts them: the
  symbol is turned over, or drawn with the dot of its secondary at the lower
  end, so a flyback shows its dots at opposite ends. Circuit IR is unchanged:
  `p1` and `s1` are the dotted terminals.
- A second, net-aware routing pass for nets the first pass leaves touching
  another net. A circuit the rules cannot place is then still drawn right
  when the layout is forced, instead of not at all. The report lists the
  nets under `layout.rerouted_nets`.
- With several sources that are not equivalent, the first one named is the
  input and the others (a battery being charged, a second DC bus) are drawn
  where a load would be.

- `--bare-gate-leads` (and `Schematic.from_netlist(gate_marks=False)`) leaves
  a gate lead that goes nowhere bare, as 0.2.0 drew it.

### Changed

- A gate joined to nothing but its control terminal ends in a small open
  ring, so the lead reads as a terminal and not as an unfinished wire. A
  gate that is wired to something is drawn as before.
- A reference symbol hangs under a diode or a plain part, not under a switch
  drawn with its diode, and a wire ending on such a switch's terminal gets
  no junction dot of its own: the symbol's own node dot is half a step away
  and two dots side by side read as a blot. Where four lines meet the dot
  stays.
- The rails are drawn closer together (eight grid steps instead of twelve)
  when nothing stands between them but upright parts and a source, so a
  small loop is no longer as tall as a bridge leg.
- All 14 reference drawings change for these three reasons and are
  regenerated in `out/`; their placement and routing are otherwise as in
  0.2.0, except `parallel_rc_block` (below).
- A drawing in which any net had to be led round other wires by the second
  routing pass is reported as not acceptable, with the nets named, and is
  written only with `--force-layout`. Such a drawing is electrically right;
  it was placed by a search, not by a layout rule.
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
- `battery`: the square the symbol sheet frames its battery in is left out,
  so the leads end on the wires instead of inside a box. A battery is two
  grid steps tall.
- A circuit whose symmetry no conventional drawing shows (a T network) is
  drawn instead of failing with "placement breaks a repeated structure".
- `parallel_rc_block` (reference circuit): the label of C1 no longer stands
  between C1 and R1; with three or more parts in parallel every label goes
  to the right of its part and the next part keeps clear of it.
- Rendering is several times faster: the symbol sheet is read once per run
  instead of once per layout candidate. All 14 reference circuits now render
  in about 1 s instead of 10 s.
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
