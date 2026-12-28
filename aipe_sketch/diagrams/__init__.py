"""Kinds of diagram other than the schematic.

One field at the top of a document, ``diagram``, names its kind.  A document
without it is a schematic (Circuit IR), so every earlier document stays
valid.  Each further kind lives in a module here and offers the same four
things:

``check(document)``            -> (model, problems): the description checked,
                                  nothing drawn
``render(model, out_dir, stem, **options)`` -> report: the drawing placed by
                                  the engine, read back, and written only if
                                  the read-back equals the description
``examples()``                 -> {name: document}
``elements()``                 -> rows describing what a description may hold

The principle is the schematic's: a description says what, never where; the
engine places; a drawing that does not read back as its description is not
written.  The schematic's own read-back, ``aipe_sketch/validate.py``, is not
touched by anything here; each kind's check lives beside its module.
"""
import importlib

SCHEMATIC = 'schematic'
_MODULES = {'phasor': 'phasor', 'block': 'block', 'single_line': 'single_line'}
KINDS = (SCHEMATIC,) + tuple(_MODULES)


class Refused(ValueError):
    """The engine cannot draw this description; the sentence says why."""


def kind_of(document):
    """The diagram kind a document names; a problem sentence if it is unknown."""
    if not isinstance(document, dict):
        return SCHEMATIC, None
    kind = document.get('diagram', SCHEMATIC)
    if kind not in KINDS:
        return None, (f'diagram: unknown kind {kind!r}; it is one of '
                      f'{", ".join(KINDS)} (schematic when left out)')
    return kind, None


def module(kind):
    return importlib.import_module(f'.{_MODULES[kind]}', __name__)


from . import report  # noqa: E402  (the shared report form)


def all_examples():
    """{name: (kind, document)} for every kind but the schematic."""
    out = {}
    for kind in _MODULES:
        for name, document in module(kind).examples().items():
            out[name] = (kind, document)
    return out
