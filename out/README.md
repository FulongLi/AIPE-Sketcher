# Generated files

Everything in this directory is generated; do not edit it by hand.

| Files | Produced by |
| --- | --- |
| `<reference circuit>.svg` (24) | `aipe-sketcher examples --all -o out` (or `python3 build.py`); a test compares each with a fresh render |
| `block_*.svg` (5) | `aipe-sketcher examples --diagram block --all -o out`; a test compares each with a fresh render |
| `single_line_*.svg` (4) | `aipe-sketcher examples --diagram single_line --all -o out`; a test compares each with a fresh render |
| `phasor_*.svg` (5) | `aipe-sketcher examples --diagram phasor --all -o out`; a test compares each with a fresh render |
| `catalog*.svg` | `python3 tools/catalog.py`, review sheets of the symbol library |
| `transformer_candidates/` | `python3 tools/inspect_symbol.py`, the sheet's transformer symbols considered when one was chosen |

The symbol geometry in these files comes from the CC0 symbol sheet; see
[THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).
