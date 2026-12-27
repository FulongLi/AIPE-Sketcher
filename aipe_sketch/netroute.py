"""Net-aware rerouting: a second pass for nets the trunk router got wrong.

The trunk router in ``router.py`` draws each net on its own, which is how a
rail or a bridge midpoint should look, but it cannot see the wires of other
nets.  On a circuit outside the shapes it was tuned for, two nets can end up
touching, or a wire can run through a body.  This module finds those nets and
routes them again on a lattice, with every other wire, every foreign port and
every body as an obstacle.

The rules are the ones ``validate.py`` reads connectivity back with, stated
from the router's side:

* a wire may cross a wire of another net at right angles, in the interior of
  both, and never turn, end or branch at the crossing;
* a wire never lies along, touches the end of, or ends on a wire of another
  net, and never passes over a port of another net;
* a wire never passes through a body.

Nothing here decides whether a drawing is correct.  The result goes through
``validate.check`` like any other drawing, and a net this pass cannot route
is left as it was, for that check to refuse.
"""
import heapq

from .pins import COARSE as G
from .router import TOL, path_segments, seg_penetrates
from .validate import _on_segment, _segments_connect

BEND_COST = 3.0 * G          # a corner costs as much as three grid steps
CROSS_COST = 5.0 * G         # a crossing is worse than a corner
NEAR_FACTOR = 2.5            # running along a body, within half a step of it
SHARE_FACTOR = 0.9           # slight preference for reusing the net's own wire
MARGIN_STEPS = 4             # lattice extends this far beyond the drawing


# ------------------------------------------------------------------ analysis
def _net_segments(paths):
    return {net: [s for pts in net_paths for s in path_segments(pts)]
            for net, net_paths in paths.items()}


def _port_nets(netlist, placed):
    """[(point, net)] for every placed port that belongs to a net."""
    out = []
    for net, members in netlist.nets.items():
        for ref, port in members:
            if ref in placed:
                out.append((placed[ref].port(port), net))
    return out


def _bodies(placed):
    return [(ref, part.bbox) for ref, part in placed.items()
            if not part.spec.is_terminal and part.interface != 'control'
            and (part.bbox[2] - part.bbox[0] > TOL or part.bbox[3] - part.bbox[1] > TOL)]


def conflicts(netlist, placed, paths):
    """Nets whose drawn wires break a routing rule.  Returns a sorted list."""
    segs = _net_segments(paths)
    ports = _port_nets(netlist, placed)
    bodies = _bodies(placed)
    bad = set()
    names = sorted(segs)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if any(_segments_connect(s, t) for s in segs[a] for t in segs[b]):
                bad.update((a, b))
    for net, own in segs.items():
        for seg in own:
            if any(other != net and _on_segment(pt, seg) for pt, other in ports):
                bad.add(net)
            if any(seg_penetrates(seg, box) for _, box in bodies):
                bad.add(net)
    return sorted(bad)


# ------------------------------------------------------------------ lattice
class _Lattice:
    """Grid lines, with what each edge and node may be used for."""

    def __init__(self, xs, ys):
        self.xs, self.ys = xs, ys
        self.blocked_h, self.blocked_v = set(), set()   # (i, j): edge to i+1 / j+1
        self.cross_h, self.cross_v = {}, {}             # crossings inside an edge
        self.cross_node = {}                            # crossings at a node
        self.pass_h, self.pass_v = set(), set()         # node passable only straight
        self.near_h, self.near_v = set(), set()

    # .............................................................. lookup
    @staticmethod
    def _index(values, value):
        lo, hi = 0, len(values) - 1
        while lo <= hi:
            mid = (lo + hi) // 2
            if abs(values[mid] - value) < TOL:
                return mid
            if values[mid] < value:
                lo = mid + 1
            else:
                hi = mid - 1
        return None

    def node(self, pt):
        i, j = self._index(self.xs, pt[0]), self._index(self.ys, pt[1])
        return None if i is None or j is None else (i, j)

    def point(self, node):
        return (self.xs[node[0]], self.ys[node[1]])

    @staticmethod
    def _span(values, lo, hi):
        """Indices k with values[k] within [lo - TOL, hi + TOL]."""
        return [k for k, v in enumerate(values) if lo - TOL <= v <= hi + TOL]

    # .............................................................. obstacles
    def add_body(self, box, grow=0.0, near=False):
        x0, y0, x1, y1 = box[0] - grow, box[1] - grow, box[2] + grow, box[3] + grow
        target_h = self.near_h if near else self.blocked_h
        target_v = self.near_v if near else self.blocked_v
        for j, y in enumerate(self.ys):
            if y0 + TOL < y < y1 - TOL:
                for i in range(len(self.xs) - 1):
                    if min(self.xs[i + 1], x1) - max(self.xs[i], x0) > TOL:
                        target_h.add((i, j))
        for i, x in enumerate(self.xs):
            if x0 + TOL < x < x1 - TOL:
                for j in range(len(self.ys) - 1):
                    if min(self.ys[j + 1], y1) - max(self.ys[j], y0) > TOL:
                        target_v.add((i, j))

    def _block_node(self, i, j):
        self.blocked_h.update(((i - 1, j), (i, j)))
        self.blocked_v.update(((i, j - 1), (i, j)))

    def add_port(self, pt):
        """A port of another net: nothing may touch it."""
        i, j = self._index(self.xs, pt[0]), self._index(self.ys, pt[1])
        if i is not None and j is not None:
            self._block_node(i, j)
        elif j is not None:
            for k in range(len(self.xs) - 1):
                if self.xs[k] < pt[0] < self.xs[k + 1]:
                    self.blocked_h.add((k, j))
        elif i is not None:
            for k in range(len(self.ys) - 1):
                if self.ys[k] < pt[1] < self.ys[k + 1]:
                    self.blocked_v.add((i, k))

    def add_wire(self, seg):
        """A wire of another net."""
        (ax, ay), (bx, by) = seg
        if abs(ay - by) < TOL:
            self._add_line(min(ax, bx), max(ax, bx), ay, self.xs, self.ys, True)
        else:
            self._add_line(min(ay, by), max(ay, by), ax, self.ys, self.xs, False)

    def _add_line(self, lo, hi, at, along, across, horizontal):
        """Rasterise one foreign segment running ``along`` at ``across == at``."""
        blocked_same = self.blocked_h if horizontal else self.blocked_v
        blocked_perp = self.blocked_v if horizontal else self.blocked_h
        cross_perp = self.cross_v if horizontal else self.cross_h
        only_perp = self.pass_v if horizontal else self.pass_h
        key = (lambda a, c: (a, c)) if horizontal else (lambda a, c: (c, a))
        row = self._index(across, at)
        inside = [k for k, v in enumerate(along) if lo + TOL < v < hi - TOL]
        ends = [k for k, v in enumerate(along) if abs(v - lo) < TOL or abs(v - hi) < TOL]
        if row is not None:
            # lying along the segment, or touching its end, is a connection
            for k in range(len(along) - 1):
                if along[k + 1] >= lo - TOL and along[k] <= hi + TOL:
                    blocked_same.add(key(k, row))
            for k in inside:                      # crossing at a lattice node
                only_perp.add(key(k, row))
                self.cross_node[key(k, row)] = self.cross_node.get(key(k, row), 0) + 1
            for k in ends:                        # the segment's own end
                blocked_perp.update((key(k, row - 1), key(k, row)))
        else:
            below = max((k for k, v in enumerate(across) if v < at), default=None)
            if below is None or below + 1 >= len(across):
                return
            for k in inside:                      # crossing inside a lattice edge
                cross_perp[key(k, below)] = cross_perp.get(key(k, below), 0) + 1
            for k in ends:
                blocked_perp.add(key(k, below))
        # a segment end that falls between two lattice lines blocks the edge
        # of the perpendicular line it lands on
        for end in (lo, hi):
            if self._index(along, end) is None and row is not None:
                for k in range(len(along) - 1):
                    if along[k] < end < along[k + 1]:
                        blocked_same.add(key(k, row))

    # .............................................................. search
    def neighbours(self, node, heading):
        """Yield (next node, heading, cost) for legal moves out of ``node``."""
        i, j = node
        only_h, only_v = node in self.pass_h, node in self.pass_v
        for di, dj, name in ((1, 0, 'h'), (-1, 0, 'h'), (0, 1, 'v'), (0, -1, 'v')):
            ni, nj = i + di, j + dj
            if not (0 <= ni < len(self.xs) and 0 <= nj < len(self.ys)):
                continue
            # a node on a foreign wire may only be crossed straight through,
            # at right angles to that wire
            if heading is not None and (only_h or only_v) and heading != (di, dj):
                continue
            if (only_h and name != 'h') or (only_v and name != 'v'):
                continue
            edge = (min(i, ni), min(j, nj))
            if name == 'h':
                if edge in self.blocked_h:
                    continue
                length = abs(self.xs[ni] - self.xs[i])
                cost = length * (NEAR_FACTOR if edge in self.near_h else 1.0)
                cost += CROSS_COST * self.cross_h.get(edge, 0)
            else:
                if edge in self.blocked_v:
                    continue
                length = abs(self.ys[nj] - self.ys[j])
                cost = length * (NEAR_FACTOR if edge in self.near_v else 1.0)
                cost += CROSS_COST * self.cross_v.get(edge, 0)
            cost += CROSS_COST * self.cross_node.get((ni, nj), 0)
            if heading is not None and heading != (di, dj):
                if heading == (-di, -dj):
                    continue
                cost += BEND_COST
            yield (ni, nj), (di, dj), cost

    def joinable(self, node):
        """A node where a wire may end, turn or branch."""
        return node not in self.pass_h and node not in self.pass_v


def _search(lattice, starts, goals, own_edges):
    """Cheapest legal path from any start node to any goal node."""
    best, parent, heap = {}, {}, []
    counter = 0
    for node in sorted(starts):
        best[(node, None)] = 0.0
        heap.append((0.0, counter, node, None))
        counter += 1
    heapq.heapify(heap)
    while heap:
        cost, _, node, heading = heapq.heappop(heap)
        state = (node, heading)
        if cost > best.get(state, float('inf')) + 1e-9:
            continue
        if node in goals and heading is not None:
            trail = [node]
            while state in parent:
                state = parent[state]
                trail.append(state[0])
            return trail[::-1]
        for nxt, nheading, step in lattice.neighbours(node, heading):
            if (min(node, nxt), max(node, nxt)) in own_edges:
                step *= SHARE_FACTOR
            total = cost + step
            nstate = (nxt, nheading)
            if total < best.get(nstate, float('inf')) - 1e-9:
                best[nstate] = total
                parent[nstate] = state
                counter += 1
                heapq.heappush(heap, (total, counter, nxt, nheading))
    return None


def _simplify(points):
    """Drop repeated points and the middle of every straight run."""
    out = []
    for p in points:
        if out and abs(out[-1][0] - p[0]) < TOL and abs(out[-1][1] - p[1]) < TOL:
            continue
        if len(out) >= 2:
            a, b = out[-2], out[-1]
            if (abs(a[0] - b[0]) < TOL and abs(b[0] - p[0]) < TOL) or \
               (abs(a[1] - b[1]) < TOL and abs(b[1] - p[1]) < TOL):
                out[-1] = p
                continue
        out.append(p)
    return out


def _route_net(lattice, terminals):
    """A tree joining every terminal.  Returns polylines or None."""
    nodes = []
    for pt in terminals:
        node = lattice.node(pt)
        if node is None:
            return None
        if node not in nodes:
            nodes.append(node)
    if len(nodes) < 2:
        return []
    # start from the terminal nearest the centre of the net, so a rail grows
    # outwards instead of trailing from one end
    cx = sum(lattice.xs[i] for i, _ in nodes) / len(nodes)
    cy = sum(lattice.ys[j] for _, j in nodes) / len(nodes)
    first = min(nodes, key=lambda n: (abs(lattice.xs[n[0]] - cx) + abs(lattice.ys[n[1]] - cy), n))
    tree = {first}
    own_edges = set()
    pending = [n for n in nodes if n != first]
    polylines = []
    while pending:
        trail = _search(lattice, {n for n in tree if lattice.joinable(n)}, set(pending), own_edges)
        if trail is None:
            return None
        # a path that runs back along the tree before leaving it starts where
        # it leaves, so a branch is drawn once
        start = 0
        for k in range(len(trail) - 1):
            if (min(trail[k], trail[k + 1]), max(trail[k], trail[k + 1])) in own_edges:
                start = k + 1
        trail = trail[start:]
        if len(trail) > 1:
            if not lattice.joinable(trail[0]):
                return None
            for a, b in zip(trail, trail[1:]):
                own_edges.add((min(a, b), max(a, b)))
            polylines.append(_simplify([lattice.point(n) for n in trail]))
        tree.update(trail)
        pending = [n for n in pending if n not in tree]
    return polylines


def _lines(lo, hi, extra):
    """Coarse grid lines over [lo, hi] plus the exact coordinates in ``extra``."""
    first = int(lo // G) - MARGIN_STEPS
    last = int(hi // G) + 1 + MARGIN_STEPS
    values = [k * G for k in range(first, last + 1)]
    for v in extra:
        if all(abs(v - w) > TOL for w in values):
            values.append(v)
    values.sort()
    return values


def reroute(netlist, placed, paths, nets):
    """Route ``nets`` again around everything else.

    Returns ``{net: polylines}`` for all of them, or ``None`` when one of
    them has no legal route; the caller then keeps what it had.
    """
    nets = list(nets)
    if not nets:
        return {}
    terminals = {net: [placed[ref].port(port) for ref, port in netlist.nets[net]
                       if ref in placed] for net in nets}
    points = [pt for part in placed.values() for pt in part.ports.values()]
    for net_paths in paths.values():
        for pts in net_paths:
            points.extend(pts)
    for part in placed.values():
        points.extend(((part.bbox[0], part.bbox[1]), (part.bbox[2], part.bbox[3])))
    own_points = [pt for net in nets for pt in terminals[net]]
    xs = _lines(min(p[0] for p in points), max(p[0] for p in points), [p[0] for p in own_points])
    ys = _lines(min(p[1] for p in points), max(p[1] for p in points), [p[1] for p in own_points])

    kept = {net: [s for pts in net_paths for s in path_segments(pts)]
            for net, net_paths in paths.items() if net not in nets}
    ports = _port_nets(netlist, placed)
    bodies = _bodies(placed)

    def attempt(order):
        done = {}
        for net in order:
            lattice = _Lattice(xs, ys)
            for _, box in bodies:
                lattice.add_body(box)
                lattice.add_body(box, grow=0.5 * G, near=True)
            for pt, other in ports:
                if other != net:
                    lattice.add_port(pt)
            for other, segs in kept.items():
                for seg in segs:
                    lattice.add_wire(seg)
            for other, polylines in done.items():
                for pts in polylines:
                    for seg in path_segments(pts):
                        lattice.add_wire(seg)
            polylines = _route_net(lattice, terminals[net])
            if polylines is None:
                return None
            done[net] = polylines
        return done

    def span(net):
        pts = terminals[net]
        return (max(p[0] for p in pts) - min(p[0] for p in pts) +
                max(p[1] for p in pts) - min(p[1] for p in pts))

    short_first = sorted(nets, key=lambda net: (span(net), len(terminals[net]), net))
    for order in (short_first, short_first[::-1],
                  sorted(nets, key=lambda net: (len(terminals[net]), net))):
        result = attempt(order)
        if result is not None:
            return result
    return None
