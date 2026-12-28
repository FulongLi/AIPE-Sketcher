"""Control block diagrams: blocks, summing points and signals, placed by the
engine.

A description names the blocks and summing points and, for every signal, its
one source and its sinks with the sign each carries at a summing point.  It
never says where anything goes.  The engine finds the forward paths, puts
each on a line of its own, leads returns and links round them at right
angles, places every name, and writes the drawing only when
``block_check.read_back`` finds every signal's source, sinks and signs in
the drawn arrows.

The conventions (forward path left to right, returns below it, signs beside
the arrow they belong to, names above their arrow) are those of the block
kit of AIPE Academy (MIT, same owner); the placement and routing are new.
"""
import json
import math
import os

from . import Refused
from .canvas import Canvas, INK, LINE, PAGE, SMALL_SIZE, label_size, plain
from .ortho import Grid
from ..labels import LABEL_SIZE

G = 2.5                      # mm per grid step
HEAD, HEAD_HALF = 2.0, 0.7
DOT_R = 0.45
SIGN_SIZE = 2.6
NARROW_MIN = 80.0            # mm: a narrow edition is at least this wide
TEXT_FLOOR_PX = 11.0         # main text, at 390 px in the narrow edition and at 1000 px
SCORE_FLOOR = 55             # below this a faithful drawing is still not acceptable


def score(measured):
    """Layout score out of 100 from the measured items, and why it is low."""
    wire, bends = measured['wire_to_forward_path'], measured['bends_per_arrow']
    crossings, empty = measured['crossings'], measured['empty_share']
    parts = {'wire_length': round(15 * max(0.0, wire - 2.0), 1),
             'bends': round(20 * max(0.0, bends - 0.5), 1),
             'crossings': 4 * crossings,
             'empty_sheet': round(40 * max(0.0, empty - 0.6), 1)}
    total = max(0, round(100 - sum(parts.values())))
    reasons = []
    if total < SCORE_FLOOR or wire > 4.5 or empty > 0.75:
        if wire > 2.0:
            reasons.append(f'its arrows are {wire} times as long as its forward paths')
        if crossings:
            reasons.append(f'{crossings} arrow(s) cross')
        if bends > 0.5:
            reasons.append(f'its arrows turn {bends} times each on average')
        if empty > 0.6:
            reasons.append(f'{round(empty * 100)} % of the sheet is empty')
        reasons = [f'layout score {total} is under {SCORE_FLOOR}: ' + '; '.join(reasons)]
    return total, parts, reasons
MINUS = '\u2212'
SIDES = {'left': (-1, 0), 'right': (1, 0), 'top': (0, -1), 'bottom': (0, 1)}
LIMITATIONS = [
    'The read-back proves that the drawn arrows connect the blocks and summing '
    'points as the description says, with the signs it gives; it does not '
    'establish that the control structure is right or stable.',
]
FIELDS = {'version', 'diagram', 'name', 'blocks', 'signals'}
# a gain is drawn as a triangle, a limiter as a box with its characteristic;
# everything else is a block with a label
KINDS = ('block', 'sum', 'gain', 'limiter')


# ------------------------------------------------------------------ checking
def check(document):
    problems = []
    if document.get('version') != 1:
        problems.append('version: must be 1')
    extra = set(document) - FIELDS
    if extra:
        problems.append(f'unknown field(s) {sorted(extra)}; a description says what to '
                        'show, never where')
    rows = document.get('blocks')
    if not isinstance(rows, list) or not rows:
        return None, problems + ['blocks: must be a nonempty list']
    elements, index = [], {}
    for i, row in enumerate(rows):
        where = f'blocks[{i}]'
        if not isinstance(row, dict) or not isinstance(row.get('name'), str) or not row['name']:
            problems.append(f'{where}: must be an object with a name')
            continue
        name = row['name']
        where = f'block {name!r}'
        kind = row.get('kind', 'block')
        if name in index:
            problems.append(f'{where}: the name is used twice')
            continue
        if kind not in KINDS:
            problems.append(f'{where}: kind must be one of {", ".join(KINDS)}')
            continue
        if set(row) - {'name', 'kind', 'label', 'sub'}:
            problems.append(f'{where}: unknown field(s) '
                            f'{sorted(set(row) - {"name", "kind", "label", "sub"})}')
        label, sub = row.get('label', name if kind in ('block', 'gain') else None), row.get('sub')
        if kind == 'sum' and (row.get('label') or sub):
            problems.append(f'{where}: a summing point has no text; its signs are given '
                            'with the signals that enter it')
        if any(v is not None and not isinstance(v, str) for v in (label, sub)):
            problems.append(f'{where}: label and sub must be strings')
            continue
        index[name] = len(elements)
        elements.append(dict(name=name, kind=kind, label=label, sub=sub))
    signals, names, drives, enters = [], set(), {}, {}
    rows = document.get('signals')
    if not isinstance(rows, list) or not rows:
        return None, problems + ['signals: must be a nonempty list']
    for i, row in enumerate(rows):
        where = f'signals[{i}]'
        if not isinstance(row, dict) or not isinstance(row.get('to'), list) or not row['to']:
            problems.append(f'{where}: must be an object with a nonempty list "to"')
            continue
        name = row.get('name')
        if name is not None and (not isinstance(name, str) or not name):
            problems.append(f'{where}: name must be a string, or left out for a signal '
                            'without a name')
            continue
        if name:
            where = f'signal {name!r}'
        elif row.get('from') is not None:
            where = f'the signal from {row.get("from")!r}'
        else:
            where = f'the signal that enters (signals[{i}])'
        if name and name in names:
            problems.append(f'{where}: the name is used twice')
        names.add(name)
        if set(row) - {'name', 'label', 'from', 'to'}:
            problems.append(f'{where}: unknown field(s) '
                            f'{sorted(set(row) - {"name", "label", "from", "to"})}')
        source = row.get('from')
        ported = isinstance(source, dict) or any(isinstance(k, dict) and 'port' in k
                                                 for k in row['to'])
        if ported:
            problems.append(f'{where}: names a port; ports of a block are not drawn in this '
                            'version: an element has one output and its inputs have no names')
            continue
        if source is not None and source not in index:
            problems.append(f'{where}: comes from {source!r}, which is not a block')
            continue
        if source is not None:
            if source in drives:
                problems.append(f'{where}: {source!r} already drives '
                                f'{drives[source]}; a block has one output, which may '
                                'go to several places')
            drives[source] = where
        sinks, seen = [], set()
        for sink in row['to']:
            if isinstance(sink, dict) and set(sink) <= {'block', 'sign'} and 'block' in sink:
                to, sign = sink['block'], sink.get('sign')
            elif sink is None or isinstance(sink, str):
                to, sign = sink, None
            else:
                problems.append(f'{where}: a sink is a block name, null (the signal leaves '
                                'the diagram) or {"block": name, "sign": "+" or "-"}')
                continue
            if to is not None and to not in index:
                problems.append(f'{where}: goes to {to!r}, which is not a block')
                continue
            if to in seen:
                problems.append(f'{where}: goes to {to!r} twice' if to else
                                f'{where}: leaves the diagram twice')
                continue
            seen.add(to)
            if to is not None and to == source:
                problems.append(f'{where}: goes straight back into {to!r}')
                continue
            is_sum = to is not None and elements[index[to]]['kind'] == 'sum'
            if is_sum:
                sign = {'-': MINUS, MINUS: MINUS, '+': '+', None: '+'}.get(sign)
                if sign is None:
                    problems.append(f'{where}: its sign at {to!r} must be "+" or "-"')
                    continue
            elif sign is not None:
                problems.append(f'{where}: a sign is given at {to!r}, which is not a '
                                'summing point')
                continue
            sinks.append(dict(to=to, sign=sign))
            if to is not None:
                enters.setdefault(to, []).append(where)
        label = row.get('label', name)
        signals.append(dict(name=name, label=label, source=source, sinks=sinks,
                            where=where))
    for e in elements:
        where = f'block {e["name"]!r}'
        count = len(enters.get(e['name'], ()))
        if e['name'] not in drives:
            problems.append(f'{where}: drives no signal; every block and summing point '
                            'has one output')
        if e['kind'] == 'sum' and not 2 <= count <= 3:
            problems.append(f'{where}: a summing point takes two or three signals, '
                            f'this one {count}')
        elif e['kind'] == 'gain' and count != 1:
            problems.append(f'{where}: a gain takes one signal, this one {count}')
        elif e['kind'] in ('block', 'limiter') and not 1 <= count <= 3:
            problems.append(f'{where}: a block takes one to three signals, this one {count}')
    if problems:
        return None, problems
    return dict(name=document.get('name') or 'Block diagram', elements=elements,
                index=index, signals=signals), []


def canonical(model):
    return {'diagram': 'block',
            'blocks': [{k: e[k] for k in ('name', 'kind', 'label', 'sub')}
                       for e in model['elements']],
            'signals': [{'name': s['name'], 'label': s['label'], 'from': s['source'],
                         'to': sorted(([k['to'], k['sign']] for k in s['sinks']),
                                      key=lambda v: (v[0] is None, v[0] or ''))}
                        for s in model['signals']]}


# -------------------------------------------------------------------- layout
class Node:
    def __init__(self, name, kind, hw=0, hh=0):
        self.name, self.kind, self.hw, self.hh = name, kind, hw, hh
        self.x = self.y = 0
        self.row = self.col = None
        self.reversed = self.turned = False
        self.shape = kind
        self.taken = {}                 # side -> signal index entering there

    def port(self, side):
        dx, dy = SIDES[side]
        return (self.x + dx * self.hw, self.y + dy * self.hh)

    @property
    def out_side(self):
        return 'left' if self.reversed else 'right'

    @property
    def in_side(self):
        return 'right' if self.reversed else 'left'

    def box(self):
        return (self.x - self.hw, self.y - self.hh, self.x + self.hw, self.y + self.hh)


class Layout:
    def __init__(self, model, text_scale=1.0, downwards=False, min_width=0.0):
        """``downwards`` runs the forward paths top to bottom, with returns
        at their right: the same placement with the two axes exchanged."""
        self.model, self.downwards, self.min_width = model, downwards, min_width
        self.size = LABEL_SIZE * text_scale
        self.small = SMALL_SIZE * text_scale
        self.sign_size = SIGN_SIZE * text_scale
        self._nodes()
        self._chains()
        self._place()
        self._route()
        if downwards:
            self._turn()
        self._names()
        self._frame()

    # -- 1. sizes ------------------------------------------------------------
    def _nodes(self):
        self.nodes = {}
        for e in self.model['elements']:
            if e['kind'] == 'sum':
                node = Node(e['name'], 'sum', 1, 1)
            else:
                widths = [label_size(t, self.size if i == 0 else self.small)[0]
                          for i, t in enumerate((e['label'], e['sub'])) if t]
                hw = max(3, math.ceil((max(widths, default=0.0) / 2 + 1.6) / G))
                if e['kind'] == 'gain':                  # the text sits in the wide half
                    hw = max(3, math.ceil((max(widths, default=0.0) + 2.0) / G))
                hh = 3 if e['sub'] else 2
                if self.size > LABEL_SIZE * 1.3:
                    hh += 1
                node = Node(e['name'], 'block', hw, hh)
            node.label, node.sub, node.shape = e['label'], e['sub'], e['kind']
            if e['kind'] == 'limiter' and not e['label']:
                node.hw = max(node.hw, 3)
            self.nodes[e['name']] = node
        tall = max((n.hh for n in self.nodes.values() if n.kind == 'block'), default=2)
        wide = max((n.hw for n in self.nodes.values() if n.kind == 'block'), default=3)
        for node in self.nodes.values():                 # one height for all blocks
            if node.kind != 'sum':
                node.hh = tall
                if self.downwards:                       # and one width, placed along the flow
                    node.hw, node.hh = tall, wide

    def _turn(self):
        """Exchange the axes of everything placed and routed."""
        swap = lambda p: (p[1], p[0])
        for node in self.nodes.values():
            node.x, node.y, node.hw, node.hh = node.y, node.x, node.hh, node.hw
            node.turned = True
        self.paths = {i: [[swap(p) for p in route] for route in routes]
                      for i, routes in self.paths.items()}
        self.tails = {i: swap(p) for i, p in self.tails.items()}
        for head in self.heads:
            head['tip'], head['dir'] = swap(head['tip']), swap(head['dir'])

    def _name_steps(self, signal):
        if not signal['label'] or self.downwards:
            return 3
        return math.ceil((label_size(signal['label'], self.size)[0] + 3.0) / G) + 1

    # -- 2. forward paths ----------------------------------------------------
    def _chains(self):
        """Each forward path is a chain: a signal's first listed sink that is
        not yet on a path continues it; a signal that leaves the diagram ends
        its path there."""
        signals, nodes = self.model['signals'], self.nodes
        drives = {s['source']: i for i, s in enumerate(signals) if s['source']}
        inputs = {}
        for i, s in enumerate(signals):
            for k in s['sinks']:
                if k['to']:
                    inputs.setdefault(k['to'], []).append(i)
        self.drives, self.inputs = drives, inputs
        chained, self.chains = set(), []

        def follow(start):
            chain = [start]
            chained.add(start)
            while True:
                signal = signals[drives[chain[-1]]]
                if any(k['to'] is None for k in signal['sinks']):
                    break
                nxt = next((k['to'] for k in signal['sinks'] if k['to'] not in chained), None)
                if nxt is None:
                    break
                chain.append(nxt)
                chained.add(nxt)
            self.chains.append(chain)

        for s in signals:                               # paths that begin at an input
            if s['source'] is None:
                first = s['sinks'][0]['to']
                if first and first not in chained:
                    follow(first)
        self.vias = []
        for e in self.model['elements']:                # what is left
            name = e['name']
            if name in chained:
                continue
            # an element that no path from an input reaches stands on a lane
            # beside the elements it connects, not on a line of its own
            if self.chains:
                self.vias.append(name)                  # a block on a return or a link
                chained.add(name)
            else:
                follow(name)

    # -- 3. positions --------------------------------------------------------
    def _place(self):
        signals, nodes = self.model['signals'], self.nodes
        col_of, row_of = {}, {}
        for r, chain in enumerate(self.chains):
            feeders = [col_of[signals[i]['source']] for i in self.inputs.get(chain[0], ())
                       if signals[i]['source'] in col_of]
            start = max(feeders, default=0) + 1 if r else 1
            for k, name in enumerate(chain):
                col_of[name], row_of[name] = start + k, r
                nodes[name].col, nodes[name].row = start + k, r
        self.col_of, self.row_of = col_of, row_of
        # column positions: wide enough for the widest element and for the
        # name of any signal that runs from one column to the next
        ncol = max(col_of.values())
        half = {c: max((nodes[n].hw for n, cc in col_of.items() if cc == c), default=1)
                for c in range(1, ncol + 1)}
        gap = {c: 5 for c in range(1, ncol + 2)}        # gap before column c
        for s in signals:
            if s['source'] in col_of:
                c = col_of[s['source']] + 1
                gap[c] = max(gap[c], self._name_steps(s) + 2)
            elif s['source'] is None and s['sinks'][0]['to'] in col_of:
                c = col_of[s['sinks'][0]['to']]
                if c == 1 or True:
                    gap[c] = max(gap[c], self._name_steps(s) + 2)
        x, self.col_x = 0, {}
        for c in range(1, ncol + 1):
            x += gap[c] + half[c]
            self.col_x[c] = x
            x += half[c]
        self.right = x
        self.gap = gap
        # via blocks: which chain nodes they lie between
        self.via_runs = []
        seen = set()
        for name in self.vias:
            if name in seen:
                continue
            run = [name]
            while signals[self.drives[run[-1]]]['sinks'][0]['to'] in self.vias and \
                    len(signals[self.drives[run[-1]]]['sinks']) == 1:
                run.append(signals[self.drives[run[-1]]]['sinks'][0]['to'])
            head = run[0]
            while True:                                  # walk back to the run's start
                src = signals[self.inputs[head][0]]['source']
                if src in self.vias and src not in run:
                    run.insert(0, src)
                    head = src
                else:
                    break
            seen.update(run)
            src = signals[self.inputs[run[0]][0]]['source']
            dst = signals[self.drives[run[-1]]]['sinks'][0]['to']
            self.via_runs.append(dict(blocks=run, src=src, dst=dst))
        # lanes under each row: one for every run of via blocks that starts or
        # ends in that row (the upper row of the two it joins)
        nrow = len(self.chains)
        lanes = {r: [] for r in range(nrow)}
        for run in self.via_runs:
            rows = [row_of[n] for n in (run['src'], run['dst']) if n in row_of]
            if not rows:
                raise Refused(f'block {run["blocks"][0]!r} lies on no path between two '
                              'elements of a forward path; the engine cannot place it')
            run['row'] = min(rows)
            lanes[run['row']].append(run)
        returns = {r: 0 for r in range(nrow)}
        for s in signals:                                # arrows that need room under a row
            for k in s['sinks']:
                ends = [row_of[n] for n in (s['source'], k['to']) if n in row_of]
                if ends and s['source'] and k['to'] and \
                        not self._is_chain_edge(s['source'], k['to']):
                    returns[min(ends)] += 1
        y, self.row_y = 0, {}
        for r in range(nrow):
            tall = max(nodes[n].hh for n in self.chains[r])
            y += tall + 5 + (returns[r] if r == 0 and nrow > 1 else 0)   # room above
            self.row_y[r] = y
            depth = tall + 2
            for run in lanes[r]:
                via_tall = max(nodes[n].hh for n in run['blocks'])
                run['y'] = y + depth + via_tall + 1
                depth += 2 * via_tall + 3
            depth += returns[r] + 1
            y += depth + 1
        self.bottom = y
        for name, c in col_of.items():
            nodes[name].x, nodes[name].y = self.col_x[c], self.row_y[row_of[name]]
        for run in self.via_runs:
            xs = [nodes[n].x for n in (run['src'], run['dst']) if n in row_of]
            x0, x1 = (min(xs), max(xs)) if len(xs) == 2 else (xs[0] - 12, xs[0])
            src_x = nodes[run['src']].x if run['src'] in row_of else x0
            dst_x = nodes[run['dst']].x if run['dst'] in row_of else x1
            backwards = dst_x <= src_x
            # the blocks of a run stand side by side, 5 steps apart, about the
            # middle of the stretch they bridge, in the order the signal meets them
            need = sum(2 * nodes[n].hw for n in run['blocks']) + 5 * (len(run['blocks']) - 1)
            at = (x0 + x1 - need) // 2
            if run['src'] in row_of and run['dst'] in row_of:
                src, dst = nodes[run['src']], nodes[run['dst']]
                if backwards:                            # between the target and the take-off
                    lo, hi = dst.x + 2, src.x + src.hw + 2
                    at = min(hi - need, (lo + hi - need) // 2)
                else:                                    # after the take-off, before the target
                    lo, hi = src.x + src.hw + 4, dst.x - 1
                    at = max(lo, (lo + hi - need) // 2)
            order = list(reversed(run['blocks'])) if backwards else run['blocks']
            for name in order:
                node = nodes[name]
                node.x = at + node.hw
                at += 2 * node.hw + 5
                node.y, node.reversed = run['y'], backwards
                node.row = run['row']

    # -- 4. arrows -----------------------------------------------------------
    def _side_for(self, node, signal_index, source):
        """Which side of an element a signal enters."""
        if node.kind == 'block' and not node.taken and (
                node.name in self.vias or self._is_chain_edge(source, node.name)):
            return node.in_side
        if source is None:                               # an input
            chain = self.chains[self.row_of[node.name]] if node.name in self.row_of else []
            leads = chain and chain[0] == node.name and 'left' not in node.taken and \
                self.model['signals'][signal_index]['sinks'][0]['to'] == node.name
            prefer = ['left'] if leads else ['top', 'bottom', 'left']
        elif self._is_chain_edge(source, node.name):
            prefer = ['left', 'top', 'bottom']
        else:
            src = self.nodes[source]
            if src.y > node.y:
                prefer = ['bottom', 'top', 'left']
            elif src.y < node.y:
                prefer = ['top', 'bottom', 'left']
            elif src.x >= node.x and self._outer_is_above(node):
                prefer = ['top', 'bottom', 'left']      # the upper path returns above itself
            elif src.x >= node.x:
                prefer = ['bottom', 'top', 'left']      # a return comes from below
            else:
                prefer = ['top', 'bottom', 'left']      # a link forward passes above
        for side in prefer:
            if side not in node.taken and side != node.out_side:
                return side
        raise Refused(f'block {node.name!r} has no free side left for the signal from '
                      f'{source!r}; an element takes signals on three sides')

    def _outer_is_above(self, node):
        """With several forward paths the first returns above itself, so that
        the room between the paths is left to what couples them."""
        return len(self.chains) > 1 and self.row_of.get(node.name) == 0

    def _is_chain_edge(self, source, target):
        for chain in self.chains:
            for a, b in zip(chain, chain[1:]):
                if a == source and b == target:
                    return True
        return False

    def _route(self):
        signals, nodes = self.model['signals'], self.nodes
        jobs = []                        # (order, signal index, sink index)
        for i, s in enumerate(signals):
            for k, sink in enumerate(s['sinks']):
                to = sink['to']
                if s['source'] is None or to is None:
                    rank = 1
                elif self._is_chain_edge(s['source'], to):
                    rank = 0
                else:
                    a, b = nodes[s['source']], nodes[to]
                    rank = 2 + abs(a.x - b.x) + abs(a.y - b.y)
                jobs.append((rank, i, k))
        jobs.sort()
        # entry sides first, in routing order, so that the forward path has the left
        for _, i, k in jobs:
            sink = signals[i]['sinks'][k]
            if sink['to']:
                node = nodes[sink['to']]
                side = self._side_for(node, i, signals[i]['source'])
                node.taken[side] = i
                sink['side'] = side
        xs = [n.x for n in nodes.values()]
        ys = [n.y for n in nodes.values()]
        lead = max([self._name_steps(s) for s in signals], default=4) + 4
        self.grid = grid = Grid((min(xs) - lead - 8, min(ys) - 10,
                                 max(xs) + lead + 10, max(max(ys), self.bottom) + 8))
        for node in nodes.values():
            x0, y0, x1, y1 = node.box()
            grid.block((x0 - 1, y0 - 1, x1 + 1, y1 + 1))
        self.paths = {i: [] for i in range(len(signals))}       # corner lists
        self.heads, self.tails, self.out_ends = [], {}, {}
        starts = {}
        for i, s in enumerate(signals):                          # where each signal begins
            if s['source'] is not None:
                node = nodes[s['source']]
                dx, dy = SIDES[node.out_side]
                port = node.port(node.out_side)
                stub = (port[0] + 2 * dx, port[1] + 2 * dy)
                grid.lay(i, [port, stub])
                grid.no_branch(i, [port, (port[0] + dx, port[1] + dy)])
                self.paths[i].append([port, stub])
                starts[i] = stub
            else:
                first = s['sinks'][0]
                node = nodes[first['to']]
                dx, dy = SIDES[first['side']]
                port = node.port(first['side'])
                length = self._name_steps(s) + 1 if first['side'] == 'left' else 5
                start = (port[0] + dx * length, port[1] + dy * length)
                starts[i] = start
                self.tails[i] = start
                grid.trees.setdefault(i, set()).add(start)
                grid.nodes[start] = i
        for rank, i, k in jobs:
            s, sink = signals[i], signals[i]['sinks'][k]
            if sink['to'] is None:
                node = nodes[s['source']]
                dx, dy = SIDES[node.out_side]
                length = self._name_steps(s) + 3
                port = node.port(node.out_side)
                goal = (port[0] + dx * length, port[1] + dy * length)
                tip, final = goal, None
            else:
                node = nodes[sink['to']]
                dx, dy = SIDES[sink['side']]
                tip = node.port(sink['side'])
                goal = (tip[0] + 2 * dx, tip[1] + 2 * dy)
                final = [goal, tip]
            source_row_y = nodes[s['source']].y if s['source'] else None
            is_return = (s['source'] is not None and sink['to'] is not None and rank >= 2
                         and s['source'] in self.row_of and sink['to'] in self.row_of
                         and self.row_of[s['source']] == self.row_of[sink['to']])
            above = is_return and sink.get('side') == 'top'

            def penalty(point, y=source_row_y, on=is_return, above=above):
                if not on:
                    return 0
                return 2 if (point[1] > y if above else point[1] < y) else 0

            route = grid.route(i, set(grid.trees[i]), goal, penalty)
            if route is None:
                target = repr(sink['to']) if sink['to'] else 'the edge of the diagram'
                raise Refused(f'{s["where"]} could not be led to {target} without running '
                              'along another arrow or through a block')
            if len(route) > 1:
                cells = grid.lay(i, route)
                self.paths[i].append(route)
                if final is None:                        # nothing leaves an arrow's tip
                    grid.no_branch(i, cells[-2:])
            if final:
                grid.lay(i, final, branch=False)
                grid.no_branch(i, [goal] if len(route) == 1 and goal != starts.get(i) else [])
                self.paths[i].append(final)
                grid.nodes[tip] = i
            direction = (-dx, -dy) if final else (dx, dy)
            self.heads.append(dict(signal=i, tip=tip, dir=direction, to=sink['to'],
                                   sign=sink['sign'], side=sink.get('side')))

    # -- 5. names and signs --------------------------------------------------
    def _segments(self, only=None):
        for i, routes in self.paths.items():
            if only is not None and i != only:
                continue
            for route in routes:
                for a, b in zip(route, route[1:]):
                    yield i, a, b

    def _names(self):
        mm = lambda p: (p[0] * G, p[1] * G)
        boxes = [tuple(v * G for v in n.box()) for n in self.nodes.values()]
        lines = [(mm(a), mm(b)) for _, a, b in self._segments()]
        self.signs, taken = [], []
        for head in self.heads:
            if not head['sign']:
                continue
            tx, ty = mm(head['tip'])
            dx, dy = head['dir']                         # the way the arrow points
            s = self.sign_size
            if dx:                                       # enters sideways: sign above the arrow
                x, y = tx - dx * (1.3 + 0.3 * s), ty - 0.45 * s
            else:                                        # enters upright: sign to its left
                x, y = tx - 0.55 * s, ty - dy * (1.2 + 0.35 * s) + 0.33 * s
            box = (x - 0.3 * s, y - 0.75 * s, x + 0.3 * s, y + 0.15 * s)
            self.signs.append(dict(x=x, y=y, text=head['sign'], box=box, head=head))
            taken.append(box)
        self.names = {}
        for i, s in enumerate(self.model['signals']):
            if not s['label']:
                continue
            w = label_size(s['label'], self.size)[0]
            h = self.size
            options = []
            own = [(mm(a), mm(b)) for _, a, b in self._segments(i)]
            # level stretches of the arrow, pieces in one line joined; the one
            # that leaves the source first, then the longest
            runs = []
            for (ax, ay), (bx, by) in sorted(
                    (seg for seg in own if abs(seg[0][1] - seg[1][1]) < 1e-9),
                    key=lambda seg: (seg[0][1], min(seg[0][0], seg[1][0]))):
                lo, hi = min(ax, bx), max(ax, bx)
                if runs and abs(runs[-1][2] - ay) < 1e-9 and lo <= runs[-1][1] + 1e-9:
                    runs[-1][1] = max(runs[-1][1], hi)
                else:
                    runs.append([lo, hi, ay])
            begin = mm(self.tails[i]) if i in self.tails else own[0][0]
            runs.sort(key=lambda r: (not (abs(r[2] - begin[1]) < 1e-9
                                         and r[0] - 1e-9 <= begin[0] <= r[1] + 1e-9),
                                     -(r[1] - r[0])))
            flat = [((lo, y), (hi, y)) for lo, hi, y in runs]
            for (ax, ay), (bx, by) in flat:
                lo, hi = min(ax, bx), max(ax, bx)
                if hi - lo < w + 1.0:
                    centres = [(lo + hi) / 2]
                else:
                    centres = [(lo + hi) / 2, lo + w / 2 + 1.0, hi - w / 2 - 1.0]
                for cx in centres:
                    options.append((cx - w / 2, ay - 0.9 - h * 1.05, cx + w / 2, ay - 0.9))
                for cx in centres:
                    options.append((cx - w / 2, ay + 0.9, cx + w / 2, ay + 0.9 + h * 1.05))
            for (ax, ay), (bx, by) in own:
                if abs(ax - bx) < 1e-9 and abs(ay - by) > h + 1.0:
                    cy = (ay + by) / 2
                    options.append((ax + 1.0, cy - h / 2, ax + 1.0 + w, cy + h / 2))
                    options.append((ax - 1.0 - w, cy - h / 2, ax - 1.0, cy + h / 2))
            for box in options:
                grown = (box[0] - 0.4, box[1] - 0.1, box[2] + 0.4, box[3] + 0.3)
                if any(_overlap(grown, b) for b in boxes + taken):
                    continue
                if any(_meets(a, b, grown) for a, b in lines):
                    continue
                self.names[i] = box
                taken.append(grown)
                break
            else:
                raise Refused(f'no free place for the name of {s["where"]} beside its '
                              'arrow; shorten the name')

    def _frame(self):
        xs, ys = [], []
        for node in self.nodes.values():
            x0, y0, x1, y1 = node.box()
            xs += [x0 * G, x1 * G]
            ys += [y0 * G, y1 * G]
        for _, a, b in self._segments():
            xs += [a[0] * G, b[0] * G]
            ys += [a[1] * G, b[1] * G]
        for box in list(self.names.values()) + [s['box'] for s in self.signs]:
            xs += [box[0], box[2]]
            ys += [box[1], box[3]]
        margin = 3.0
        self.dx, self.dy = margin - min(xs), margin - min(ys)
        self.width = max(xs) - min(xs) + 2 * margin
        if self.width < self.min_width:                  # a slim drawing is not blown up
            self.dx += (self.min_width - self.width) / 2
            self.width = self.min_width
        self.height = max(ys) - min(ys) + 2 * margin

    def mm(self, point):
        return (point[0] * G + self.dx, point[1] * G + self.dy)

    def measure(self, crossings=0):
        """What the layout score is made of, measured on the placed drawing."""
        wire = sum(abs(a[0] - b[0]) + abs(a[1] - b[1]) for _, a, b in self._segments()) * G
        forward = 0.0
        for chain in self.chains:
            first, last = self.nodes[chain[0]], self.nodes[chain[-1]]
            along = abs(last.x - first.x) + abs(last.y - first.y) + first.hw + last.hw
            forward += (along + 10) * G                  # with the arrows in and out
        bends = sum(max(len(route) - 2, 0) for routes in self.paths.values()
                    for route in routes)
        arrows = len(self.heads)
        used = sum((2 * n.hw + 2) * (2 * n.hh + 2) * G * G for n in self.nodes.values())
        used += wire * 2 * G
        used += sum((b[2] - b[0]) * (b[3] - b[1]) for b in self.names.values())
        natural = self.width - 2 * max(self.dx - 3.0, 0) if self.min_width else self.width
        empty = max(0.0, 1.0 - used / (natural * self.height))
        return {'wire_to_forward_path': round(wire / forward, 2),
                'bends_per_arrow': round(bends / max(arrows, 1), 2),
                'crossings': crossings, 'empty_share': round(empty, 2)}


def _overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _meets(a, b, box):
    from .phasor import _meets as meets
    return meets(a, b, box)


# ------------------------------------------------------------------- drawing
def draw(layout, style='default'):
    model = layout.model
    canvas = Canvas(layout.width, layout.height, model['name'], layer_id='block-diagram')
    for i, e in enumerate(model['elements']):
        node = layout.nodes[e['name']]
        cx, cy = layout.mm((node.x, node.y))
        if node.kind == 'sum':
            canvas.circle(cx, cy, node.hw * G, gid=f'sum-{i}', fill=PAGE, stroke=INK,
                          width=LINE)
            continue
        x0, y0 = layout.mm((node.x - node.hw, node.y - node.hh))
        x1, y1 = layout.mm((node.x + node.hw, node.y + node.hh))
        if node.shape == 'gain':                          # a triangle pointing the way it runs
            way = -1 if node.reversed else 1
            if node.turned:
                base, tip = (y0, y1) if way > 0 else (y1, y0)
                corners = [(x0, base), (x1, base), (cx, tip)]
            else:
                base, tip = (x0, x1) if way > 0 else (x1, x0)
                corners = [(base, y0), (base, y1), (tip, cy)]
            canvas.path(corners, LINE, gid=f'block-{i}', closed=True, fill=PAGE)
            lx = cx if node.turned else cx - way * (x1 - x0) * 0.16
            ly = cy - way * (y1 - y0) * 0.16 if node.turned else cy
            canvas.text(lx, ly + 0.33 * layout.small, node.label, layout.small, italic=False,
                        gid=f'block-text-{i}')
            continue
        canvas.path([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], LINE, gid=f'block-{i}',
                    closed=True, fill=PAGE)
        if node.shape == 'limiter':                       # its characteristic, always upright
            w, h = (x1 - x0) * 0.32, (y1 - y0) * 0.26
            lift = h * 0.5 if node.label else 0.0
            canvas.path([(cx - w, cy + h - lift), (cx - w * 0.4, cy + h - lift),
                         (cx + w * 0.4, cy - h - lift), (cx + w, cy - h - lift)], LINE)
            if node.label:
                canvas.text(cx, y1 - 0.5 * layout.small, node.label, layout.small,
                            italic=False, gid=f'block-text-{i}')
            continue
        if node.sub:
            canvas.text(cx, cy - 0.5 * layout.size, node.label, layout.size, italic=False,
                        gid=f'block-text-{i}')
            canvas.text(cx, cy + 1.4 * layout.small, node.sub, layout.small, italic=False,
                        gid=f'block-sub-{i}')
        elif node.label:
            canvas.text(cx, cy + 0.33 * layout.size, node.label, layout.size, italic=False,
                        gid=f'block-text-{i}')
    for i, routes in layout.paths.items():
        group = canvas.group(f'signal-{i}')
        ends = {}
        for route in routes:
            for p in (route[0], route[-1]):
                ends[p] = ends.get(p, 0) + 1
        tips = {h['tip']: h for h in layout.heads if h['signal'] == i}
        for route in routes:
            points = [layout.mm(p) for p in route]
            if route[-1] in tips:                         # stop the line at the head's base
                dx, dy = tips[route[-1]]['dir']
                points[-1] = (points[-1][0] - dx * HEAD, points[-1][1] - dy * HEAD)
            canvas.path(points, LINE, parent=group, cls='signal')
        # a dot wherever a further arrow leaves the line
        inner = {}
        for route in routes:
            cells = _cells(route)
            for k, p in enumerate(cells):
                inner.setdefault(p, []).append(0 < k < len(cells) - 1)
        for p, uses in inner.items():
            degree = sum(2 if mid else 1 for mid in uses)
            if degree >= 3:
                x, y = layout.mm(p)
                canvas.circle(x, y, DOT_R, parent=group).set('class', 'dot')
        for head in layout.heads:
            if head['signal'] != i:
                continue
            tx, ty = layout.mm(head['tip'])
            dx, dy = head['dir']
            bx, by = tx - dx * HEAD, ty - dy * HEAD
            canvas.path([(tx, ty), (bx - dy * HEAD_HALF, by + dx * HEAD_HALF),
                         (bx + dy * HEAD_HALF, by - dx * HEAD_HALF)], 0.1, parent=group,
                        cls='head', closed=True, fill=INK)
    for k, sign in enumerate(layout.signs):
        canvas.text(sign['x'] + layout.dx, sign['y'] + layout.dy, sign['text'],
                    layout.sign_size, italic=False, gid=f'sign-{k}').set('class', 'sign')
    for i, box in layout.names.items():
        canvas.text((box[0] + box[2]) / 2 + layout.dx, box[1] + layout.dy + layout.size * 0.85,
                    model['signals'][i]['label'], layout.size, gid=f'signal-name-{i}')
    return canvas.to_string(style)


def _cells(route):
    out = [route[0]]
    for a, b in zip(route, route[1:]):
        dx = (b[0] > a[0]) - (b[0] < a[0])
        dy = (b[1] > a[1]) - (b[1] < a[1])
        p = a
        while p != b:
            p = (p[0] + dx, p[1] + dy)
            out.append(p)
    return out


# -------------------------------------------------------------------- render
def render(model, out_dir, stem, width_px=None, style='default', force_layout=False, **_):
    from . import block_check, report as reports
    report, svg_path = reports.start(
        'block', model['name'], canonical(model), out_dir, stem,
        counts={'blocks': sum(e['kind'] == 'block' for e in model['elements']),
                'summing_points': sum(e['kind'] == 'sum' for e in model['elements']),
                'signals': len(model['signals'])})
    try:
        layout, text_scale = Layout(model), 1.0
        if width_px:
            for downwards in (False, True):
                # a path too long for the column runs top to bottom instead
                text_scale = 1.0
                layout = Layout(model, text_scale, downwards, NARROW_MIN)
                for _ in range(10):                      # larger text widens the drawing
                    px = width_px / layout.width
                    if LABEL_SIZE * text_scale * px >= TEXT_FLOOR_PX or text_scale > 1.6:
                        break
                    text_scale *= TEXT_FLOOR_PX / (LABEL_SIZE * text_scale * px) * 1.04
                    layout = Layout(model, text_scale, downwards, NARROW_MIN)
                px = width_px / layout.width
                narrow = {
                    'width_px': width_px, 'text_scale': round(text_scale, 3),
                    'text_px': round(LABEL_SIZE * text_scale * px, 1),
                    'small_text_px': round(SMALL_SIZE * text_scale * px, 1),
                    'subscript_px': round(LABEL_SIZE * 0.72 * text_scale * px, 1),
                    'flow': 'top to bottom' if downwards else 'left to right',
                    'fits': (LABEL_SIZE * text_scale * px >= TEXT_FLOOR_PX - 0.05
                             and text_scale <= 1.6)}
                if narrow['fits']:
                    break
            report['narrow'] = narrow
            if not narrow['fits'] and not force_layout:
                raise Refused(f'too wide for a column of {width_px} px: its text would be '
                              f'{narrow["text_px"]} px, under {TEXT_FLOOR_PX:g} px, even at '
                              f'text scale {narrow["text_scale"]} and top to bottom; split '
                              'the diagram or show it wider')
        svg = draw(layout, style)
    except Refused as exc:
        return reports.refuse(report, str(exc), LIMITATIONS)
    faults, checked = block_check.read_back(model, svg)
    report['read_back'] = {'status': 'failed' if faults else 'passed', 'faults': faults,
                           'checked': checked}
    if faults:
        return reports.finish(report, LIMITATIONS,
                              error='the drawing did not read back as the description; '
                                    'nothing was written')
    measured = layout.measure(checked.get('crossings', 0))
    total, parts, reasons = score(measured)
    at_1000 = round(LABEL_SIZE * text_scale * 1000 / layout.width, 1)
    if not width_px and at_1000 < TEXT_FLOOR_PX:
        reasons.append(f'too wide: its text would be {at_1000} px when shown 1000 px wide, '
                       f'under {TEXT_FLOOR_PX:g} px')
    report['layout'] = {'acceptable': not reasons, 'forced': bool(reasons) and force_layout,
                        'not_acceptable_because': reasons,
                        'overall_score': total, 'score_floor': SCORE_FLOOR,
                        'measured': measured, 'deductions': parts,
                        'size_mm': [round(layout.width, 3), round(layout.height, 3)],
                        'text_scale': round(text_scale, 3), 'text_px_at_1000': at_1000,
                        'forward_paths': [list(c) for c in layout.chains]}
    if reasons and not force_layout:
        return reports.finish(report, LIMITATIONS, error=reasons[0])
    reports.write_svg(report, svg_path, svg)
    return reports.finish(report, LIMITATIONS)


def examples():
    folder = os.path.join(os.path.dirname(os.path.dirname(__file__)), '_diagrams')
    out = {}
    for name in sorted(os.listdir(folder)):
        if name.startswith('block_') and name.endswith('.json'):
            with open(os.path.join(folder, name), encoding='utf-8') as fh:
                out[name[:-5]] = json.load(fh)
    return out


def elements():
    return [
        {'element': 'blocks[]', 'fields': ['name', 'kind', 'label', 'sub'],
         'meaning': 'kind "block" (a box with its label and an optional second line) or '
                    '"sum" (a summing point); every element has one output'},
        {'element': 'signals[]', 'fields': ['name', 'label', 'from', 'to'],
         'meaning': 'from: the block that drives it, or null when it enters the diagram; '
                    'to: its sinks, each a block name, null (it leaves the diagram) or '
                    '{block, sign} at a summing point; list the sink on the forward path '
                    'first'},
    ]
