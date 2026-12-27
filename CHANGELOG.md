# Changelog

What a user of AIPE Sketcher would notice, newest first. Version numbers are
those of the package, the two plugin manifests, `aipe.yaml` and the README,
which a test keeps in step.

## Unreleased (towards 0.3.0)

### Changed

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
