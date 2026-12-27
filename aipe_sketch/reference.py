"""Reference circuits kept as Circuit IR documents.

The first reference circuits are built in ``topologies.py`` and
``synthetic.py``.  Those added in 0.3.0 are plain Circuit IR, the form a user
or an agent writes, stored beside this module: what ``examples NAME --ir-only``
writes is the file itself.
"""
import json
import os

_HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_circuits')

NAMES = ('flyback', 'forward', 'sepic', 'cuk', 'synchronous_buck', 'bridge_rectifier',
         'totem_pole_pfc', 'full_bridge_llc', 'three_phase_inverter_rl',
         'three_phase_source_load')


def _loader(name):
    def build():
        from .circuit_io import load_circuit
        with open(os.path.join(_HERE, name + '.json'), encoding='utf-8') as fh:
            return load_circuit(json.load(fh))
    build.__name__ = name
    return build


CIRCUITS = {name: _loader(name) for name in NAMES}
