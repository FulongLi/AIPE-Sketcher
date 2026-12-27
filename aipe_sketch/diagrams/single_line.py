"""Single-line diagrams: busbars and what hangs from or lies between them,
placed by the engine.

A description names the buses, the elements at one bus (a generator, a
load) or between two (a line, a transformer), and the switching devices in
each branch.  It never says where anything goes.  The engine lays the buses
out as bars, level under level from the infeed, hangs every branch from its
bar, leads the branches that close a ring round the others, and writes the
drawing only when ``single_line_check.read_back`` finds, with every busbar
as one node, the connectivity the description gives.

The symbols are this project's own drawings in common usage, made of plain
strokes, circles and letters; most are adapted from the single-line symbols
of AIPE Academy's schematic kit (MIT, same owner).  None is taken from the
figure or the symbol table of any standard.
"""
import json
import math
import os

from . import Refused
from .canvas import Canvas, INK, LINE, PAGE, SMALL_SIZE, label_size
from .ortho import Grid
from ..labels import LABEL_SIZE

G = 2.5                      # mm per step
BUS_WIDTH = 0.9              # mm: a busbar is a thick line
TEXT_FLOOR_PX = 11.0         # labels in the narrow edition, as for every kind
TEXT_CAP = 1.6               # the largest text scale beside symbols of fixed size
LIMITATIONS = [
    'The read-back proves that the drawn lines connect the elements and busbars '
    'as the description says; it does not establish that the network is right, '
    'rated or protected as it should be.',
    'A single-line diagram shows one conductor for all phases; nothing about '
    'phases, earthing or ratings is checked.',
]
SHUNT = ('grid', 'generator', 'motor', 'load', 'battery', 'pv')
SERIES = ('line', 'transformer', 'converter', 'impedance')
DEVICES = ('breaker', 'disconnector', 'relay')
SWITCHES = ('breaker', 'disconnector')     # devices with a state, drawn and read back
STATES = ('closed', 'open')
NEEDS = {'grid': 'ac', 'generator': 'ac', 'motor': 'ac', 'battery': 'dc', 'pv': 'dc'}
NOT_YET = {'transformer_3w': 'a three-winding transformer', 'bus_coupler': 'a bus coupler',
           'fuse': 'a fuse', 'ct': 'a current transformer', 'vt': 'a voltage transformer',
           'earthing_switch': 'an earthing switch', 'capacitor': 'a capacitor bank',
           'reactor': 'a shunt reactor', 'surge_arrester': 'a surge arrester'}
ABOVE = ('grid', 'generator')         # what feeds a bus hangs above it
SUPPLY = ('=', '~', '3~')
FIELDS = {'version', 'diagram', 'name', 'buses', 'elements'}


def _circle(cx, cy, r):
    return ('circle', cx, cy, r)


def _line(*points):
    return ('line',) + points


# Symbols in steps, upright, hanging down: the first terminal at (0, -2), the
# second, where there is one, at (0, 2).  ``leads`` run from a terminal to the
# body; ``half`` is how far the body reaches left and right of its axis.
SYMBOLS = {
    'generator': dict(leads=[((0, -2), (0, -1.5))], shapes=[_circle(0, 0.25, 1.75)],
                      texts=[(0, -0.2, 'G', 1.0), (0, 0.85, '~', 0.9)], centre=(0, 0.25),
                      half=1.75),
    'motor': dict(leads=[((0, -2), (0, -1.5))], shapes=[_circle(0, 0.25, 1.75)],
                  texts=[(0, -0.2, 'M', 1.0), (0, 0.85, '~', 0.9)], centre=(0, 0.25),
                  half=1.75),
    'load': dict(leads=[((0, -2), (0, 1.1))],
                 shapes=[('fill', (0, 2), (-0.45, 1.1), (0.45, 1.1))], half=0.45),
    # the network that feeds the diagram: a hatched square
    'grid': dict(leads=[((0, -2), (0, -1.0))],
                 shapes=[_line((-1.25, -1.0), (1.25, -1.0), (1.25, 1.5), (-1.25, 1.5), (-1.25, -1.0)),
                         _line((-1.25, 0.25), (0, -1.0)), _line((-1.25, 1.5), (1.25, -1.0)),
                         _line((0, 1.5), (1.25, 0.25)), _line((0, -1.0), (1.25, 0.25)),
                         _line((-1.25, -1.0), (1.25, 1.5)), _line((-1.25, 0.25), (0, 1.5))],
                 half=1.25),
    'battery': dict(leads=[((0, -2), (0, -0.7))],
                    shapes=[_line((-0.8, -0.7), (0.8, -0.7)), _line((-0.4, -0.3), (0.4, -0.3)),
                            _line((-0.8, 0.5), (0.8, 0.5)), _line((-0.4, 0.9), (0.4, 0.9)),
                            _line((0, -0.15), (0, 0.0)), _line((0, 0.2), (0, 0.35))],
                    half=0.8),
    'pv': dict(leads=[((0, -2), (0, -1.2))],
               shapes=[_line((-1.1, -1.2), (1.1, -1.2), (1.1, 1.6), (-1.1, 1.6), (-1.1, -1.2)),
                       _line((-1.1, -1.2), (0, -0.2), (1.1, -1.2))], half=1.1),
    'line': dict(leads=[((0, -2), (0, 0)), ((0, 2), (0, 0))], shapes=[], half=0.0),
    'transformer': dict(leads=[((0, -2), (0, -1.75)), ((0, 2), (0, 1.75))],
                        shapes=[_circle(0, -0.65, 1.1), _circle(0, 0.65, 1.1)], half=1.1),
    'converter': dict(leads=[((0, -2), (0, -1.5)), ((0, 2), (0, 1.5))],
                      shapes=[_line((-1.5, -1.5), (1.5, -1.5), (1.5, 1.5), (-1.5, 1.5), (-1.5, -1.5)),
                              _line((-1.5, 1.5), (1.5, -1.5))], half=1.5),
    'impedance': dict(leads=[((0, -2), (0, -1.25)), ((0, 2), (0, 1.25))],
                      shapes=[_line((-0.4, -1.25), (0.4, -1.25), (0.4, 1.25), (-0.4, 1.25),
                                    (-0.4, -1.25))], half=0.4),
    'breaker': dict(leads=[((0, -2), (0, -0.6)), ((0, 2), (0, 0.6))],
                    shapes=[_line((-0.6, -0.6), (0.6, -0.6), (0.6, 0.6), (-0.6, 0.6), (-0.6, -0.6))],
                    half=0.6),
    # the blade is drawn by state: straight across the gap when closed, swung
    # aside when open; a breaker is a filled square when closed, hollow when open
    'disconnector': dict(leads=[((0, -2), (0, -0.8)), ((0, 2), (0, 0.8))],
                         shapes=[_line((-0.45, -0.8), (0.45, -0.8))], half=0.9),
    # a protection relay in a branch: a small circle on the line, named by its label
    'relay': dict(leads=[((0, -2), (0, -0.7)), ((0, 2), (0, 0.7))],
                  shapes=[_circle(0, 0, 0.7)], half=0.7),
}


# ------------------------------------------------------------------ checking
def check(document):
    problems = []
    if document.get('version') != 1:
        problems.append('version: must be 1')
    extra = set(document) - FIELDS
    if extra:
        problems.append(f'unknown field(s) {sorted(extra)}; a description says what to '
                        'show, never where')
    rows = document.get('buses')
    if not isinstance(rows, list) or not rows:
        return None, problems + ['buses: must be a nonempty list']
    buses, bus_index, names = [], {}, set()
    for i, row in enumerate(rows):
        if not isinstance(row, dict) or not isinstance(row.get('name'), str) or not row['name']:
            problems.append(f'buses[{i}]: must be an object with a name')
            continue
        name = row['name']
        where = f'bus {name!r}'
        if name in names:
            problems.append(f'{where}: the name is used twice')
            continue
        names.add(name)
        if set(row) - {'name', 'label', 'note', 'kind'}:
            problems.append(f'{where}: unknown field(s) '
                            f'{sorted(set(row) - {"name", "label", "note", "kind"})}')
        if row.get('kind', 'ac') not in ('ac', 'dc'):
            problems.append(f'{where}: kind must be "ac" (the default) or "dc"')
            continue
        bus_index[name] = len(buses)
        buses.append(dict(name=name, label=row.get('label', name), note=row.get('note'),
                          kind=row.get('kind', 'ac'), where=where))
    elements, devices, el_index = [], [], {}
    rows = document.get('elements')
    if not isinstance(rows, list) or not rows:
        return None, problems + ['elements: must be a nonempty list']
    pending = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict) or not isinstance(row.get('name'), str) or not row['name']:
            problems.append(f'elements[{i}]: must be an object with a name')
            continue
        name, kind = row['name'], row.get('kind')
        where = f'element {name!r}'
        if name in names:
            problems.append(f'{where}: the name is used twice')
            continue
        names.add(name)
        if kind in NOT_YET:
            problems.append(f'{where}: {NOT_YET[kind]} is not yet drawn in this version')
            continue
        if kind not in SHUNT + SERIES + DEVICES:
            problems.append(f'{where}: unknown kind {kind!r}; at one bus: {", ".join(SHUNT)}; '
                            f'between two: {", ".join(SERIES)}; in a branch: '
                            f'{", ".join(DEVICES)}')
            continue
        allowed = {'name', 'kind', 'label', 'note'} | (
            {'at'} if kind in SHUNT else {'between', 'supply'} if kind == 'converter'
            else {'between'} if kind in SERIES
            else {'in', 'side', 'state'} if kind in SWITCHES else {'in', 'side'})
        if set(row) - allowed:
            problems.append(f'{where}: unknown field(s) {sorted(set(row) - allowed)} for a '
                            f'{kind}')
        label = row.get('label', None if kind in DEVICES else name)
        note = row.get('note')
        if any(v is not None and not isinstance(v, str) for v in (label, note)):
            problems.append(f'{where}: label and note must be strings')
            continue
        entry = dict(name=name, kind=kind, label=label, note=note, where=where)
        if kind in SHUNT:
            if row.get('at') not in bus_index:
                problems.append(f'{where}: a {kind} stands at one bus; "at" names '
                                f'{row.get("at")!r}, which is not a bus')
                continue
            need = NEEDS.get(kind)
            have = buses[bus_index[row['at']]]['kind']
            if need and need != have:
                problems.append(f'{where}: a {kind} stands at {"an AC" if need == "ac" else "a DC"} '
                                f'bus; {row["at"]!r} is {"an AC" if have == "ac" else "a DC"} bus '
                                '(put a converter between)')
                continue
            entry.update(buses=[row['at']], devices=[[]])
        elif kind in SERIES:
            pair = row.get('between')
            missing = [b for b in pair if b not in bus_index] \
                if isinstance(pair, list) and all(isinstance(b, str) for b in pair) else []
            if missing:
                problems.append(f'{where}: "between" names '
                                f'{" and ".join(repr(b) for b in missing)}, which is not a bus')
                continue
            if not (isinstance(pair, list) and len(pair) == 2 and pair[0] != pair[1]
                    and all(b in bus_index for b in pair)):
                problems.append(f'{where}: a {kind} lies between two different buses; '
                                f'"between" is {pair!r}')
                continue
            entry.update(buses=list(pair), devices=[[], []])
            kinds = [buses[bus_index[b]]['kind'] for b in pair]
            if kind != 'converter' and (kinds[0] != kinds[1] or
                                        kind == 'transformer' and kinds[0] == 'dc'):
                problems.append(f'{where}: a {kind} cannot lie between '
                                f'{" and ".join(f"{b!r} ({k.upper()})" for b, k in zip(pair, kinds))}; '
                                'only a converter joins an AC and a DC bus, and a transformer '
                                'joins two AC buses')
                continue
            if kind == 'converter' and kinds[0] == kinds[1]:
                problems.append(f'{where}: a converter lies between an AC and a DC bus; '
                                f'{pair[0]!r} and {pair[1]!r} are both {kinds[0].upper()}')
                continue
            if kind == 'converter':
                supply = row.get('supply')
                if supply is not None and not (isinstance(supply, list) and len(supply) == 2
                                               and all(s in SUPPLY for s in supply)):
                    problems.append(f'{where}: supply names the kind of supply on each side, '
                                    f'in the order of "between", each one of '
                                    f'{", ".join(SUPPLY)}')
                    continue
                if supply and any((s == '=') != (k == 'dc') for s, k in zip(supply, kinds)):
                    problems.append(f'{where}: its supply {supply} does not agree with its '
                                    f'buses ({", ".join(k.upper() for k in kinds)})')
                    continue
                # the supply on each side follows the kind of its bus when not given
                entry['supply'] = supply or ['=' if k == 'dc' else '~' for k in kinds]
        else:
            pending.append((entry, row))
            continue
        el_index[name] = len(elements)
        elements.append(entry)
    for entry, row in pending:                       # devices, once every branch is known
        where = entry['where']
        host = row.get('in')
        if host not in el_index:
            problems.append(f'{where}: a {entry["kind"]} sits in a branch; "in" names '
                            f'{host!r}, which is not an element at or between buses')
            continue
        element = elements[el_index[host]]
        side = row.get('side', element['buses'][0] if len(element['buses']) == 1 else None)
        if side not in element['buses']:
            problems.append(f'{where}: {host!r} lies between {element["buses"][0]!r} and '
                            f'{element["buses"][-1]!r}; "side" must name one of them, not '
                            f'{side!r}')
            continue
        if entry['kind'] in SWITCHES:
            entry['state'] = row.get('state', 'closed')
            if entry['state'] not in STATES:
                problems.append(f'{where}: state must be "closed" (the default) or "open"')
                continue
        entry.update(host=host, side=side)
        element['devices'][element['buses'].index(side)].append(len(devices))
        devices.append(entry)
    if problems:
        return None, problems
    return dict(name=document.get('name') or 'Single-line diagram', buses=buses,
                bus_index=bus_index, elements=elements, devices=devices), []


def canonical(model):
    return {'diagram': 'single_line',
            'buses': [{k: b[k] for k in ('name', 'label', 'note', 'kind')}
                      for b in model['buses']],
            'elements': [dict(name=e['name'], kind=e['kind'], label=e['label'], note=e['note'],
                              buses=e['buses'], supply=e.get('supply'),
                              devices=[[model['devices'][d]['name'] for d in side]
                                       for side in e['devices']])
                         for e in model['elements']],
            'devices': [{k: d.get(k) for k in ('name', 'kind', 'label', 'note', 'state')}
                        for d in model['devices']]}


def connectivity(model):
    """What the description says is connected, as groups: for every node, the
    terminals on it and the bus it is, if it is one.  A terminal is
    ('element' | 'device', index, 0 | 1); the first terminal of a device
    faces its bus."""
    on_bus = {b['name']: set() for b in model['buses']}
    pairs = []
    for i, e in enumerate(model['elements']):
        for side, bus in enumerate(e['buses']):
            previous = None                           # walking from the bus to the element
            for d in e['devices'][side]:
                first, second = ('device', d, 0), ('device', d, 1)
                if previous is None:
                    on_bus[bus].add(first)
                else:
                    pairs.append(frozenset((previous, first)))
                previous = second
            terminal = ('element', i, side)
            if previous is None:
                on_bus[bus].add(terminal)
            else:
                pairs.append(frozenset((previous, terminal)))
    groups = {(frozenset(terminals), bus) for bus, terminals in on_bus.items()}
    groups |= {(pair, None) for pair in pairs}
    return groups


# -------------------------------------------------------------------- layout
class Part:
    """One drawn symbol: an element or a device, upright, turned over or not."""

    def __init__(self, ref, kind, x, y, turned, label, note, supply=None, state=None):
        self.ref, self.kind, self.x, self.y, self.turned = ref, kind, x, y, turned
        self.label, self.note, self.supply, self.state = label, note, supply, state
        self.symbol = SYMBOLS[kind]
        self.flat = False               # lying on its side, its first end to the left
        self.above = True               # where the label of a flat part stands

    def at(self, point):
        dx, dy = point
        if self.flat:
            return (self.x - dy, self.y + dx) if self.turned else (self.x + dy, self.y - dx)
        return (self.x - dx, self.y - dy) if self.turned else (self.x + dx, self.y + dy)

    def terminal(self, k):
        return self.at(self.symbol['leads'][k][0])

    def box(self):
        half = self.symbol['half']
        if self.flat:
            return (self.x - 2, self.y - half, self.x + 2, self.y + half)
        return (self.x - half, self.y - 2, self.x + half, self.y + 2)


class Layout:
    def __init__(self, model, text_scale=1.0):
        self.model = model
        self.size = LABEL_SIZE * text_scale
        self.small = SMALL_SIZE * text_scale
        self._tree()
        self._slots()
        self._widths()
        self._place()
        self._links()
        self._frame()

    # -- 1. levels -----------------------------------------------------------
    def _tree(self):
        model = self.model
        buses = [b['name'] for b in model['buses']]
        feeds = {b: 9 for b in buses}
        for e in model['elements']:
            if e['kind'] in ABOVE:
                feeds[e['buses'][0]] = min(feeds[e['buses'][0]], ABOVE.index(e['kind']))
        order = sorted(buses, key=lambda b: (feeds[b], buses.index(b)))
        self.level, self.parent, self.children, self.roots = {}, {}, {b: [] for b in buses}, []
        series = [(i, e) for i, e in enumerate(model['elements']) if len(e['buses']) == 2]
        used = set()
        for root in order:
            if root in self.level:
                continue
            self.level[root] = 0
            self.roots.append(root)
            queue = [root]
            while queue:
                bus = queue.pop(0)
                for i, e in series:
                    if i in used or bus not in e['buses']:
                        continue
                    other = e['buses'][1 - e['buses'].index(bus)]
                    if other in self.level:
                        continue
                    used.add(i)
                    self.level[other] = self.level[bus] + 1
                    self.parent[other] = (bus, i)
                    self.children[bus].append((other, i))
                    queue.append(other)
        self.tree_elements = used
        self.links = []                     # branches that close a ring: (element, from, to)
        for i, e in series:
            if i not in used:
                a, b = e['buses']
                if self.level[b] < self.level[a]:
                    a, b = b, a
                self.links.append((i, a, b))

    # -- 2. what hangs where -------------------------------------------------
    def _chain(self, element_index, from_bus):
        """The symbols of a branch in order from one of its buses."""
        e = self.model['elements'][element_index]
        side = e['buses'].index(from_bus)
        chain = [('device', d, False) for d in e['devices'][side]]
        chain.append(('element', element_index, side == 1))     # turned over when hung by its second end
        if len(e['buses']) == 2:
            chain += [('device', d, True) for d in reversed(e['devices'][1 - side])]
        return chain

    def _entry(self, ref):
        kind, index = ref[0], ref[1]
        return self.model['elements' if kind == 'element' else 'devices'][index]

    def _slot(self, kind, chain=(), **more):
        left, right = 2, 2
        for ref in chain:
            entry = self._entry(ref)
            half = SYMBOLS[entry['kind']]['half']
            left = max(left, math.ceil(half) + 1)
            texts = [label_size(t, self.size if k == 0 else self.small)[0]
                     for k, t in enumerate((entry['label'], entry['note'])) if t]
            right = max(right, math.ceil(half + (max(texts, default=0.0) + 1.4) / G) + 1)
        return dict(kind=kind, chain=list(chain), left=left, width=left + right, **more)

    def _slots(self):
        model = self.model
        self.top = {b['name']: [] for b in model['buses']}
        self.bottom = {b['name']: [] for b in model['buses']}
        for bus, (parent, i) in self.parent.items():
            self.top[bus].append(dict(kind='incoming', chain=[], left=0, width=0, element=i))
        for i, e in enumerate(model['elements']):
            if len(e['buses']) == 1:
                where = self.top if e['kind'] in ABOVE else self.bottom
                where[e['buses'][0]].append(self._slot('shunt', self._chain(i, e['buses'][0])))
            elif i in self.tree_elements:
                child = next(c for c, k in self.parent.items() if k[1] == i)
                parent = self.parent[child][0]
                self.bottom[parent].append(self._slot('tree', self._chain(i, parent),
                                                      child=child, element=i))
        # A tie between two bars of one level that stand side by side is drawn
        # straight between their facing ends: the first two buses under one
        # parent, joined by one element.
        self.ties = {}
        for i, a, b in list(self.links):
            pa, pb = self.parent.get(a), self.parent.get(b)
            if not pa or not pb or pa[0] != pb[0] or self.level[a] != self.level[b]:
                continue
            kids = [c for c, _ in self.children[pa[0]]]
            if {kids.index(a), kids.index(b)} != {0, 1} or \
                    any(a in pair or b in pair for pair in self.ties.values()):
                continue
            left, right = sorted((a, b), key=kids.index)
            self.ties[i] = (left, right)
            self.links.remove((i, a, b))
        for i, a, b in self.links:
            self.bottom[a].append(self._slot('link', self._chain(i, a), element=i, to=b))
        for i, a, b in self.links:                    # where a ring branch arrives
            side = self.top if self.level[b] > self.level[a] else self.bottom
            side[b].append(dict(kind='arrival', chain=[], left=2, width=4, element=i))

    # -- 3. widths -----------------------------------------------------------
    def _widths(self):
        self.width_of = {}

        def width(bus):
            entry = self.model['buses'][self.model['bus_index'][bus]]
            texts = [label_size(t, self.size if k == 0 else self.small)[0]
                     for k, t in enumerate((entry['label'], entry['note'])) if t]
            self.label_steps = getattr(self, 'label_steps', {})
            self.label_steps[bus] = math.ceil((max(texts, default=0.0) + 2.0) / G) + 1
            for i, (left, right) in self.ties.items():
                if bus == left:          # its label moves to its left end; the tie needs room
                    self.label_steps[bus] = 5 * len(self._chain(i, left)) + 2
            bottom = 0
            for slot in self.bottom[bus]:
                if slot['kind'] == 'tree':
                    slot['span'] = max(slot['width'], width(slot['child']))
                else:
                    slot['span'] = slot['width']
                bottom += slot['span']
            for slot in self.top[bus]:
                if slot['kind'] == 'incoming':
                    branch = next(s for s in self.bottom[self.parent[bus][0]]
                                  if s['kind'] == 'tree' and s['child'] == bus)
                    slot['left'], slot['width'] = branch['left'], branch['width']
                slot['span'] = slot['width']
            top = sum(s['span'] for s in self.top[bus])
            self.bar = getattr(self, 'bar', {})
            self.shift = getattr(self, 'shift', {})
            self.shift[bus] = 2 if bus in self.parent else 0
            self.bar[bus] = max(top, bottom + self.shift[bus], 4)
            self.width_of[bus] = self.bar[bus] + self.label_steps[bus]
            return self.width_of[bus]

        for root in self.roots:
            width(root)

    # -- 4. positions --------------------------------------------------------
    def _place(self):
        model = self.model
        levels = max(self.level.values()) + 1
        below, above = [1] * levels, [1] * levels
        for bus in self.level:
            lv = self.level[bus]
            for slot in self.bottom[bus]:
                extra = 2 if slot['kind'] == 'tree' else 1
                below[lv] = max(below[lv], 5 * len(slot['chain']) + extra)
            for slot in self.top[bus]:
                above[lv] = max(above[lv], 5 * len(slot['chain']) + 1)
        ring = [0] * levels                            # room for ring branches to turn in
        for i, a, b in self.links:
            ring[self.level[a]] += 2
        self.bar_y, y = {}, 0
        for lv in range(levels):
            y += above[lv] + 1
            for bus, level in self.level.items():
                if level == lv:
                    self.bar_y[bus] = y
            y += below[lv] + 2 + ring[lv]
        self.bottom_y = y
        self.parts, self.wires, self.bar_x, self.attach = [], [], {}, {}

        def hang(slot, x, bus, upwards):
            """Draw a slot's chain from its bar; return where it ends."""
            y = self.bar_y[bus]
            way = -1 if upwards else 1
            end = (x, y)
            for ref in slot['chain']:
                entry = self._entry(ref)
                centre = y + way * 3
                turned = ref[2] != upwards
                part = Part(ref[:2], entry['kind'], x, centre, turned, entry['label'],
                            entry['note'], entry.get('supply'), entry.get('state'))
                self.parts.append(part)
                near = (x, centre - way * 2)
                self.wires.append([end, near])
                end = (x, centre + way * 2)
                y = centre + way * 2
            return end

        def place(bus, x0):
            # a bar reaches from its first attachment to its last, not across
            # everything that hangs under its branches
            reach = [0, 4]
            for slots in (self.bottom[bus], self.top[bus]):
                x = 0
                for slot in slots:
                    reach.append(x + slot['width'])
                    x += slot['span']
            self.bar_x[bus] = (x0, x0 + max(reach) + self.shift.get(bus, 0))
            arriving = {x0 + slot['left'] for slot in self.top[bus][:1]
                        if slot['kind'] == 'incoming'}
            x = x0
            for slot in self.bottom[bus]:
                if x + slot['left'] in arriving:         # not straight under the line that
                    x += 2                               # comes in: it would read as one line
                axis = x + slot['left']
                slot['x'] = axis
                if slot['kind'] == 'arrival':
                    self.attach[(slot['element'], bus)] = (axis, 'bottom')
                else:
                    end = hang(slot, axis, bus, False)
                    if slot['kind'] == 'tree':
                        child = slot['child']
                        place(child, x)
                        self.wires.append([end, (axis, self.bar_y[child])])
                    elif slot['kind'] == 'link':
                        slot['end'] = end
                x += slot['span']
            x = x0
            for slot in self.top[bus]:
                axis = x + slot['left']
                if slot['kind'] == 'arrival':
                    self.attach[(slot['element'], bus)] = (axis, 'top')
                elif slot['kind'] == 'shunt':
                    hang(slot, axis, bus, True)
                x += slot['span']

        x = 0
        for root in self.roots:
            place(root, x)
            x += self.width_of[root] + 2
        self.right = x
        self._straighten()
        self._tie()

    def _tie(self):
        for i, (left, right) in self.ties.items():
            y = self.bar_y[left]
            end = (self.bar_x[left][1], y)
            for k, ref in enumerate(self._chain(i, left)):
                entry = self._entry(ref)
                centre = end[0] + 3
                part = Part(ref[:2], entry['kind'], centre, y, ref[2], entry['label'],
                            entry['note'], entry.get('supply'), entry.get('state'))
                part.flat, part.above = True, k % 2 == 0
                self.parts.append(part)
                self.wires.append([end, (centre - 2, y)])
                end = (centre + 2, y)
            self.wires.append([end, (self.bar_x[right][0], y)])

    def _straighten(self):
        """A second branch to the bus one level below drops straight: the
        lower bar is made long enough to stand under it, where nothing else
        is in the way."""
        for bus in self.bottom:
            for slot in self.bottom[bus]:
                if slot['kind'] != 'link':
                    continue
                to, x = slot['to'], slot['x']
                if self.level[to] != self.level[bus] + 1 or \
                        self.attach[(slot['element'], to)][1] != 'top':
                    continue
                x0, x1 = self.bar_x[to]
                lo, hi = min(x0, x - 2), max(x1, x + 2)
                y = self.bar_y[to]
                others = [self.bar_x[b] for b in self.bar_x
                          if b != to and self.bar_y[b] == y]
                room = self.label_steps[to] + 1
                if any(lo - 1 <= b1 and b0 <= hi + room for b0, b1 in others):
                    continue                     # another bar of that level is in the way
                if any(lo <= p.x <= hi and abs(p.y - y) <= 3 and p.x != x for p in self.parts
                       if not (x0 <= p.x <= x1)):
                    continue                     # so is something that hangs there
                self.bar_x[to] = (lo, hi)
                self.attach[(slot['element'], to)] = (x, 'top')

    # -- 5. branches that close a ring ----------------------------------------
    def _label_boxes(self):
        """Every text of the drawing with its box, in millimetres."""
        out = []
        for part in self.parts:
            x = (part.x + part.symbol['half']) * G + 1.2
            y = part.y * G
            lines = [(t, self.size if k == 0 else self.small)
                     for k, t in enumerate((part.label, part.note)) if t]
            if part.flat:                    # over or under a part that lies on its side
                high = sum(s * 1.2 for _, s in lines)
                edge = part.symbol['half'] * G + 1.0
                top = y - edge - high if part.above else y + edge
                for text, size in lines:
                    w = label_size(text, size)[0]
                    out.append(dict(text=text, size=size, x=part.x * G, y=top + size * 0.85,
                                    anchor='middle', part=part,
                                    box=(part.x * G - w / 2, top, part.x * G + w / 2,
                                         top + size * 1.15)))
                    top += size * 1.2
                continue
            top = y - sum(s for _, s in lines) * 0.6
            for text, size in lines:
                w = label_size(text, size)[0]
                out.append(dict(text=text, size=size, x=x, y=top + size * 0.85, anchor='start',
                                box=(x, top, x + w, top + size * 1.15), part=part))
                top += size * 1.2
        for bus, (x0, x1) in self.bar_x.items():
            entry = self.model['buses'][self.model['bus_index'][bus]]
            x, y = x1 * G + 1.5, self.bar_y[bus] * G
            lines = [(t, self.size if k == 0 else self.small)
                     for k, t in enumerate((entry['label'], entry['note'])) if t]
            top = y - (lines[0][1] * 0.6 if lines else 0)
            at_left = any(bus == left for left, _ in self.ties.values())
            for text, size in lines:
                w = label_size(text, size)[0]
                if at_left:                  # the right end carries the tie
                    x = x0 * G - 1.5 - w
                out.append(dict(text=text, size=size, x=x, y=top + size * 0.85, anchor='start',
                                box=(x, top, x + w, top + size * 1.15), bus=bus))
                top += size * 1.2
        return out

    def _links(self):
        self.labels = self._label_boxes()
        if not self.links:
            return
        xs = [x for pair in self.bar_x.values() for x in pair]
        grid = Grid((min(xs) - 6, -8, self.right + 8, self.bottom_y + 6 + 2 * len(self.links)))
        for part in self.parts:
            x0, y0, x1, y1 = part.box()
            grid.block((math.floor(x0) - 1, math.floor(y0), math.ceil(x1) + 1, math.ceil(y1)))
        for bus, (x0, x1) in self.bar_x.items():
            grid.block((x0 - 1, self.bar_y[bus], x1 + 1, self.bar_y[bus]))
        for label in self.labels:
            x0, y0, x1, y1 = label['box']
            grid.block((math.floor(x0 / G), math.floor(y0 / G), math.ceil(x1 / G),
                        math.ceil(y1 / G)))
        for k, wire in enumerate(self.wires):
            grid.lay(('wire', k), wire, branch=False)
        ends = {}
        for bus in self.bottom:
            for slot in self.bottom[bus]:
                if slot['kind'] == 'link':
                    ends[slot['element']] = slot['end']
        for i, a, b in self.links:
            entry = self.model['elements'][i]
            start = ends[i]
            axis, side = self.attach[(i, b)]
            way = 1 if side == 'bottom' else -1
            tip = (axis, self.bar_y[b])
            goal = (axis, self.bar_y[b] + 2 * way)
            stub = (start[0], start[1] + 1)
            for point in (stub, goal, (axis, self.bar_y[b] + way)):
                grid.free(point)
            net = ('link', i)
            grid.lay(net, [start, stub])
            route = grid.route(net, {stub}, goal)
            if route is None:
                raise Refused(f'{entry["where"]} could not be led from {a!r} to {b!r} '
                              'without running along another line or through a symbol')
            grid.lay(net, route)
            grid.lay(net, [goal, tip], branch=False)
            self.wires.append([start] + route + [tip] if route[0] != start else route + [tip])

    def _frame(self):
        xs, ys = [], []
        for part in self.parts:
            x0, y0, x1, y1 = part.box()
            xs += [x0 * G, x1 * G]
            ys += [y0 * G, y1 * G]
        for bus, (x0, x1) in self.bar_x.items():
            xs += [x0 * G, x1 * G]
            ys += [self.bar_y[bus] * G - 1, self.bar_y[bus] * G + 1]
        for wire in self.wires:
            xs += [p[0] * G for p in wire]
            ys += [p[1] * G for p in wire]
        for label in self.labels:
            xs += [label['box'][0], label['box'][2]]
            ys += [label['box'][1], label['box'][3]]
        margin = 3.0
        self.dx, self.dy = margin - min(xs), margin - min(ys)
        self.width = max(xs) - min(xs) + 2 * margin
        self.height = max(ys) - min(ys) + 2 * margin

    def mm(self, point):
        return (point[0] * G + self.dx, point[1] * G + self.dy)


# ------------------------------------------------------------------- drawing
def draw(layout, style='default'):
    model = layout.model
    canvas = Canvas(layout.width, layout.height, model['name'], layer_id='single-line-diagram')
    for i, bus in enumerate(model['buses']):
        x0, x1 = layout.bar_x[bus['name']]
        y = layout.bar_y[bus['name']]
        canvas.path([layout.mm((x0, y)), layout.mm((x1, y))], BUS_WIDTH, gid=f'bus-{i}', cls='bus')
    for wire in layout.wires:
        if wire[0] != wire[-1]:
            canvas.path([layout.mm(p) for p in wire], LINE, cls='wire')
    for part in layout.parts:
        group = canvas.group(f'{part.ref[0]}-{part.ref[1]}')
        group.set('class', 'symbol')
        for outer, inner in part.symbol['leads']:
            canvas.path([layout.mm(part.at(outer)), layout.mm(part.at(inner))], LINE,
                        parent=group, cls='lead')
        for shape in part.symbol['shapes']:
            if shape[0] == 'circle':
                cx, cy = layout.mm(part.at(shape[1:3]))
                canvas.circle(cx, cy, shape[3] * G, parent=group, fill='none', stroke=INK)
            elif shape[0] == 'fill':
                canvas.path([layout.mm(part.at(p)) for p in shape[1:]], 0.1, parent=group,
                            closed=True, fill=INK)
            elif part.kind == 'breaker':                 # filled when closed, hollow when open
                canvas.path([layout.mm(part.at(p)) for p in shape[1:-1]], LINE, parent=group,
                            closed=True, cls='contact',
                            fill=INK if part.state == 'closed' else 'none')
            else:
                canvas.path([layout.mm(part.at(p)) for p in shape[1:]], LINE, parent=group)
        if part.kind == 'disconnector':                  # the blade, by state
            end = (0, -0.8) if part.state == 'closed' else (0.85, -0.65)
            canvas.path([layout.mm(part.at((0, 0.8))), layout.mm(part.at(end))], LINE,
                        parent=group, cls='blade')
        for dx, dy, text, scale in part.symbol.get('texts', ()):
            cx, cy = part.at(part.symbol.get('centre', (0, 0)))  # letters stay upright
            x, y = layout.mm((cx + dx, cy + dy))
            canvas.text(x, y + 0.35 * layout.size * scale, text, layout.size * scale,
                        italic=False, parent=group)
        if part.kind == 'converter' and part.supply:
            first, second = part.supply if not part.turned else reversed(part.supply)
            for (dx, dy), text in (((-0.65, -0.6), first), ((0.65, 0.75), second)):
                x, y = layout.mm((part.x + dx, part.y + dy))
                canvas.text(x, y + 0.3 * layout.small, text, layout.small, italic=False,
                            parent=group)
    for k, label in enumerate(layout.labels):
        canvas.text(label['x'] + layout.dx, label['y'] + layout.dy, label['text'], label['size'],
                    anchor=label['anchor'], italic=False, gid=f'label-{k}')
    return canvas.to_string(style)


# -------------------------------------------------------------------- render
def render(model, out_dir, stem, width_px=None, style='default', force_layout=False, **_):
    from . import report as reports, single_line_check
    report, svg_path = reports.start(
        'single_line', model['name'], canonical(model), out_dir, stem,
        counts={'buses': len(model['buses']), 'elements': len(model['elements']),
                'devices': len(model['devices'])})
    try:
        layout, text_scale = Layout(model), 1.0
        if width_px:
            for _ in range(12):                      # larger text widens the drawing a little
                px = width_px / max(layout.width, 80.0)
                if LABEL_SIZE * text_scale * px >= TEXT_FLOOR_PX or text_scale > TEXT_CAP:
                    break
                text_scale = min(text_scale * TEXT_FLOOR_PX / (LABEL_SIZE * text_scale * px)
                                 * 1.05, TEXT_CAP + 0.01)
                layout = Layout(model, text_scale)
            px = width_px / max(layout.width, 80.0)
            report['narrow'] = narrow = {
                'width_px': width_px, 'text_scale': round(text_scale, 3),
                'text_px': round(LABEL_SIZE * text_scale * px, 1),
                'small_text_px': round(SMALL_SIZE * text_scale * px, 1),
                'subscript_px': round(LABEL_SIZE * 0.72 * text_scale * px, 1),
                'symbol_px': round(4 * G * px, 1),
                # labels at 11 px, notes at 9 px; text much larger than the symbols it
                # names no longer reads as a label, so the scale has a cap
                'fits': (LABEL_SIZE * text_scale * px >= TEXT_FLOOR_PX - 0.05
                         and SMALL_SIZE * text_scale * px >= 8.95
                         and 4 * G * px >= 14.0 and text_scale <= TEXT_CAP)}
            if not narrow['fits'] and not force_layout:
                raise Refused(f'too wide for a column of {width_px} px: at the largest text '
                              f'scale allowed ({TEXT_CAP}) its labels would be '
                              f'{narrow["text_px"]} px, under {TEXT_FLOOR_PX:g} px, beside '
                              f'symbols {narrow["symbol_px"]} px high; split the network or '
                              'show it wider')
        svg = draw(layout, style)
    except Refused as exc:
        return reports.refuse(report, str(exc), LIMITATIONS)
    faults, checked = single_line_check.read_back(model, svg)
    report['read_back'] = {'status': 'failed' if faults else 'passed', 'faults': faults,
                           'checked': checked}
    if faults:
        return reports.finish(report, LIMITATIONS,
                              error='the drawing did not read back as the description; '
                                    'nothing was written')
    report['layout'] = {'acceptable': True, 'forced': False, 'not_acceptable_because': [],
                        'size_mm': [round(layout.width, 3), round(layout.height, 3)],
                        'text_scale': round(text_scale, 3),
                        'levels': {b: layout.level[b] for b in layout.level},
                        'ring_branches': [model['elements'][i]['name']
                                          for i, _, _ in layout.links]}
    reports.write_svg(report, svg_path, svg)
    return reports.finish(report, LIMITATIONS)


def examples():
    folder = os.path.join(os.path.dirname(os.path.dirname(__file__)), '_diagrams')
    out = {}
    for name in sorted(os.listdir(folder)):
        if name.startswith('single_line_') and name.endswith('.json'):
            with open(os.path.join(folder, name), encoding='utf-8') as fh:
                out[name[:-5]] = json.load(fh)
    return out


def elements():
    return [
        {'element': 'buses[]', 'fields': ['name', 'label', 'note', 'kind'],
         'meaning': 'a busbar: one node however long it is drawn; kind "ac" (default) or "dc"'},
        {'element': 'elements[] at a bus', 'fields': ['name', 'kind', 'at', 'label', 'note'],
         'meaning': 'kind ' + ', '.join(SHUNT)},
        {'element': 'elements[] between buses',
         'fields': ['name', 'kind', 'between', 'label', 'note', 'supply'],
         'meaning': 'kind ' + ', '.join(SERIES) + '; supply (converter only) names = , ~ or '
                    '3~ on each side'},
        {'element': 'elements[] in a branch',
         'fields': ['name', 'kind', 'in', 'side', 'state', 'label'],
         'meaning': 'kind ' + ', '.join(DEVICES) + ': a device in the branch of the element '
                    'named by "in", on the side of the bus named by "side"; several on one '
                    'side are listed from the bus towards the element; a breaker or disconnector has '
                    'state "closed" (default) or "open"'},
    ]
