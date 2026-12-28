"""Right-angled routes on a grid, for diagrams whose lines are signals or
single-line connections.

Points are integer grid coordinates.  A route never passes through a body,
never runs along a line of another net, never bends on, starts on or ends on
another net's line, and crosses another net only straight through, at a
price.  One net may branch: a further route of the same net may start at any
point of what is already drawn of it.
"""
import heapq

DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))


class Grid:
    def __init__(self, bounds):
        self.x0, self.y0, self.x1, self.y1 = bounds
        self.blocked = set()            # points inside a body or its clearance
        self.edges = {}                 # frozenset({a, b}) -> net, for unit edges
        self.through = {}               # point -> (net, 'h' | 'v'): a line passes straight
        self.nodes = {}                 # point -> net: a line bends, branches or ends here
        self.trees = {}                 # net -> set of points where it may branch

    def block(self, box):
        x0, y0, x1, y1 = box
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                self.blocked.add((x, y))

    def free(self, point):
        self.blocked.discard(point)

    # -- recording a drawn route -------------------------------------------
    def lay(self, net, points, branch=True):
        """Record a route given as its corner points."""
        steps = []
        for a, b in zip(points, points[1:]):
            dx = (b[0] > a[0]) - (b[0] < a[0])
            dy = (b[1] > a[1]) - (b[1] < a[1])
            p = a
            while p != b:
                q = (p[0] + dx, p[1] + dy)
                steps.append((p, q))
                p = q
        cells = [steps[0][0]] + [q for _, q in steps] if steps else list(points)
        for p, q in steps:
            self.edges[frozenset((p, q))] = net
        for i, p in enumerate(cells):
            ends = i in (0, len(cells) - 1)
            straight = not ends and (cells[i - 1][0] == cells[i + 1][0]
                                     or cells[i - 1][1] == cells[i + 1][1])
            if straight and p not in self.nodes:
                self.through[p] = (net, 'v' if cells[i - 1][0] == cells[i + 1][0] else 'h')
            else:
                self.through.pop(p, None)
                self.nodes[p] = net
        if branch:
            self.trees.setdefault(net, set()).update(cells)
        return cells

    def no_branch(self, net, points):
        self.trees.setdefault(net, set()).difference_update(points)

    # -- searching ---------------------------------------------------------
    def route(self, net, starts, goal, penalty=None, bend=3, cross=8):
        """Corner points of the cheapest route from any of ``starts`` to
        ``goal``, or None.  ``penalty(point)`` adds to the price of a step."""
        if goal in starts:
            return [goal]
        heap, best, back = [], {}, {}
        for s in starts:
            best[(s, None)] = 0
            heapq.heappush(heap, (0, 0, s, None))
        count = 0
        while heap:
            cost, _, p, d = heapq.heappop(heap)
            if cost > best.get((p, d), 1e18):
                continue
            if p == goal:
                cells, state = [p], (p, d)
                while state in back:
                    state = back[state]
                    cells.append(state[0])
                cells.reverse()
                return _corners(cells)
            for nd in DIRS:
                if d is not None and (nd[0] == -d[0] and nd[1] == -d[1]):
                    continue
                q = (p[0] + nd[0], p[1] + nd[1])
                if not (self.x0 <= q[0] <= self.x1 and self.y0 <= q[1] <= self.y1):
                    continue
                if q in self.blocked or frozenset((p, q)) in self.edges:
                    continue
                if q != goal and q in self.nodes:
                    continue                    # another line's corner, branch or end
                if q == goal and self.nodes.get(q, net) != net:
                    continue
                step = 1 + (bend if d is not None and nd != d else 0)
                passing = self.through.get(p)
                if passing and p not in starts:
                    if passing[0] == net or d != nd:
                        continue                # no bend on a line, no loop into one's own
                if q in self.through:
                    other, way = self.through[q]
                    if other == net or (way == 'h') == (nd[1] == 0) or q == goal:
                        continue                # never along a line, nor ending on one
                    step += cross
                if penalty:
                    step += penalty(q)
                state = (q, nd)
                if cost + step < best.get(state, 1e18):
                    best[state] = cost + step
                    back[state] = (p, d)
                    count += 1
                    heapq.heappush(heap, (cost + step, count, q, nd))
        return None


def _corners(cells):
    out = [cells[0]]
    for i in range(1, len(cells) - 1):
        a, b, c = cells[i - 1], cells[i], cells[i + 1]
        if (b[0] - a[0], b[1] - a[1]) != (c[0] - b[0], c[1] - b[1]):
            out.append(b)
    if len(cells) > 1:
        out.append(cells[-1])
    return out
