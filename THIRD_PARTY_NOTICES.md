# Third-party notices

AIPE Sketcher's own code and documentation are under the MIT License
([LICENSE](LICENSE)). The material below is not covered by that licence: it
either belongs to others and keeps its own terms, or is a name or logo that is
not licensed at all.

## Electric Symbols for Inkscape (UPB-LEA)

| | |
| --- | --- |
| Files | `assets/master/Inkscape_Symbols_All.svg` (also shipped in the Python wheel as `aipe_sketch/_data/Inkscape_Symbols_All.svg`) |
| Source | <https://github.com/upb-lea/Inkscape_electric_Symbols> |
| Authors | Paderborn University, Department of Power Electronics and Electrical Drives (LEA), and the project's contributors |
| Licence | Creative Commons CC0 1.0 Universal (public domain dedication) — <https://creativecommons.org/publicdomain/zero/1.0/> |

The licence was confirmed on 2026-10-20 from the upstream repository's
`LICENSE` file (CC0 1.0 Universal) and from the CC0 declaration embedded in the
sheet's own `<metadata>` block. The local copy has not been matched byte-for-byte
to a specific upstream revision and may have been re-saved or edited; it is
treated as a CC0-derived copy.

CC0 places no conditions on use. This notice is a courtesy credit and a record
of provenance, not a licence condition, and nothing in the MIT License for AIPE Sketcher
restricts, revokes or conditions anyone's rights in this sheet.

### Material derived from the sheet

These files reproduce symbol geometry or metadata taken from the sheet. The
symbol geometry inside them remains CC0; the MIT License applies only
to the original selection, arrangement, port maps and tooling that produced them.

- `assets/symbol_registry.json` — index of the sheet's symbols with provenance.
- `assets/generated_symbols/` and `assets/extracted_library/` — regenerable
  extracts (not tracked in git; produced by `tools/`).
- `out/*.svg`, `out/transformer_candidates/*.svg` — reference schematics and
  review catalogues rendered from the sheet.
- Every SVG schematic that AIPE Sketcher generates embeds symbols from the sheet.

No symbol comes from any other source. One symbol is not from the sheet
at all: the p-channel MOSFET (`pmos`), which the sheet lacks, is drawn by
AIPE Sketcher from plain strokes; it is original to this project, copied
from no datasheet, textbook or standard's figure, and under its MIT License.
`coupled_inductors` is the sheet's transformer without its core lines. Marks drawn over the sheet's symbols
by AIPE Sketcher itself (source polarity signs, the current-source arrow, the
sine of the AC source, the winding dot of the transformer variant, terminal
and gate rings, junction dots) are original to this project and under its
MIT License.

## Code adapted from AIPE Academy

The placement of names and angle arcs in phasor diagrams
(`aipe_sketch/diagrams/phasor.py`) is adapted from `scripts/phasor_kit.py`
of AIPE Academy (github.com/FulongLi/AIPE-Academy), MIT License, same
owner. The drawing conventions of block diagrams
(`aipe_sketch/diagrams/block.py`: forward path left to right, returns
below, signs beside their arrowhead, one block height) follow
`scripts/block_kit.py` of the same repository; its code is not copied.
The symbols of single-line diagrams
(`aipe_sketch/diagrams/single_line.py`) are adapted from the single-line
symbols of `scripts/schematic_kit.py` of the same repository, which are
that repository's own drawings; the hatched network square, the load
arrow, the breaker, the disconnector, the two-circle transformer, the
machine circle, the converter square, the battery plates and the PV
rectangle are redrawn here as plain strokes. They are in common usage and
are not taken from the figure or the symbol table of any standard.
No lesson content is copied and nothing here imports the Academy.

## Logos and names (not covered by the MIT License)

These files are in the repository only as sources for the tutorial video
(`docs/media/video/`). They are not part of the Python package or the plugin
skills, and the MIT License does not grant any right in them.

| Files | What it is | Terms |
| --- | --- | --- |
| `docs/media/video/public/apps/claude.png` | Application icon of Anthropic's Claude | Third-party logo and trademark of its owner; origin of this copy not verified; not licensed by this project |
| `docs/media/video/public/apps/codex.png` | Application icon of OpenAI Codex | Third-party logo and trademark of its owner; origin of this copy not verified; not licensed by this project |
| `docs/media/video/public/brand/AIPE_logo_black.svg` | AIPE logo | The names "AIPE", "AIPE Sketcher" and "AIPE Labs" and the AIPE logo are not licensed; all rights reserved by their owner |

The MIT License grants no trademark rights. Using the name or logo to refer to
this project is fine; using them to name or brand another product is not
granted.

## Not distributed with AIPE Sketcher

Audited on 2026-10-20. None of the following is bundled; each is listed so the
licensing boundary is explicit.

| Item | Use | Licence |
| --- | --- | --- |
| Python standard library | Run-time; the engine has no third-party Python dependencies | PSF License |
| Hatchling | Build back end, downloaded by `pip`/`uv` at build time only | MIT |
| Times New Roman (by name) | Font family requested in generated SVG text; no font file is embedded | Viewer-supplied |
| GitHub Actions (`actions/checkout`, `actions/setup-python`) | Continuous integration only | MIT |
| OpenAI Codex, Anthropic Claude Code | Optional agent hosts that load the plugin | Their own terms |
