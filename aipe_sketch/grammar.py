"""Global drawing grammar: semantic relations to placement constraints.

This is the only auto-planning layer that knows rows, orientations or spacing.
No circuit name or reference designator has drawing significance here.
"""
from .plan import Group, Item, LayoutPlan, ROWS, ROWS_TALL, Slot
from .electrical import power_ports
from .analysis import POLARITY
from .pins import PARTS, COARSE


def specs_offset(kind, port):
    """Horizontal offset of a port from its symbol's anchor, in grid steps."""
    return PARTS[kind]['pins'][port][0] / COARSE


def lower(plan, netlist):
    repeated_legs = max((len(b.legs) for b in plan.blocks), default=0)
    seeds, centred = _winding_rows(plan, netlist)
    rows = dict(ROWS_TALL if repeated_legs > 2 or centred or
                sum(b.motif == 'bridge' for b in plan.blocks) > 1 else ROWS)
    seeds = {net: rows['mid'] + offset for net, offset in seeds.items()}
    under = _switch_under_winding(plan, netlist)
    hung = set(under.values())
    groups, locations, trunks = [], {}, {}
    net_rows = {n: 'dc_neg' for n in plan.return_nets}
    controls = {}
    for ref, target, port in plan.control_interfaces:
        if target:
            controls.setdefault(target, []).append((ref, port))
    level = 'dc_pos'
    # Equivalent series paths (the phases of a three-phase circuit) are drawn
    # as parallel lanes: each on a row of its own, their members in shared
    # columns.  A lane is a property of a net; a part takes the lane of the
    # net it is fed from and passes it on.
    family = {ref: i for i, refs in enumerate(plan.repeated) for ref in refs}
    lane_slots = {}
    source_rows = _source_lanes(plan, netlist, family, rows)

    def slot(ref, row, rot=0):
        s = Slot(Item(ref, row, rot=rot))
        locations[ref] = s
        for gate, port in controls.get(ref, ()):
            # The renderer co-locates this invisible control interface with
            # the actual gate.  The switch symbol already supplies the visible
            # gate lead, so no additional control-line stub is drawn.
            s.items.append(Item(gate, row))
            locations[gate] = s
        return s

    def row_for(net):
        return net_rows.get(net, level)

    for block in plan.blocks:
        motif = block.motif
        if len(block.members) == 1 and block.members[0] in hung:
            continue                    # drawn under its transformer winding
        for net in seeds:
            if net in net_rows:
                net_rows[net] = seeds[net]
        if block.incoming in net_rows and block.incoming not in plan.return_nets:
            level = net_rows[block.incoming]
        slots = []
        if motif == 'bridge':
            for hi, lo, mid in block.legs:
                s = slot(hi, 'high')
                other = slot(lo, 'low')
                s.items.extend(other.items)
                locations[lo] = s
                for item in other.items:
                    locations[item.ref] = s
                slots.append(s)
                net_rows[mid] = 'mid'
                # Every bridge has its own rails, including an isolated one.
                for ref, port in ((hi, POLARITY[netlist.components[hi].kind][0]),
                                  (lo, POLARITY[netlist.components[lo].kind][1])):
                    net = netlist.net_of(ref, port)
                    net_rows[net] = 'dc_pos' if ref == hi else 'dc_neg'
            for net, row in _midpoint_lanes(block, plan, netlist, family, rows).items():
                net_rows[net] = row
            level = 'dc_pos' if block.incoming in [l[2] for l in block.legs] else 'mid'
        elif motif == 'source':
            slots = [slot(r, ('dc_pos', 'dc_neg')) for r in block.members]
            for r in block.members:
                for net, p in netlist.ports_of(r):
                    if net not in plan.return_nets:
                        net_rows[net] = source_rows.get(net, 'dc_pos')
            level = 'dc_pos'
        elif motif in ('shunt_branch', 'parallel_block'):
            slots = [slot(r, (level, 'dc_neg')) for r in block.members]
            for r in block.members:
                for net, p in netlist.ports_of(r):
                    if net not in plan.return_nets and p in power_ports(netlist.components[r]):
                        net_rows[net] = level
            if motif == 'shunt_branch':
                r = block.members[0]
                # A local vertical tap keeps incoming/outgoing chain ports
                # straight even when a third member hangs below their node.
                if netlist.components[r].kind in ('nmos', 'nmos_don', 'igbt', 'diode'):
                    trunks[block.incoming] = ('v', r)
        elif motif == 'isolation':
            r = block.members[0]
            winding_nets = {netlist.net_of(r, p) for p in ('p1', 'p2', 's1', 's2')}
            bridge_mids = {l[2] for b in plan.blocks for l in b.legs}
            between_bridges = winding_nets <= bridge_mids
            # The dotted primary terminal is the one drawn on the series
            # path, whichever primary net was reached first.
            first = netlist.net_of(r, 'p1')
            if first in net_rows and first not in plan.return_nets:
                level = net_rows[first]
            # Port alignment is lowered using actual symbol offsets at placement.
            slots = [slot(r, 'mid' if between_bridges else level)]
            if not between_bridges:
                slots[0].items[0].align_port = 'p1'
            for p in ('p1', 's1'):
                net_rows[netlist.net_of(r, p)] = level
            if r in under:
                # The switch that closes the primary to the return hangs in
                # the transformer's own column, straight under the winding
                # (a flyback or a forward converter).
                switch = slot(under[r], 'low')
                offset = specs_offset(netlist.components[r].kind, 'p2')
                for item in switch.items:
                    item.dx = offset
                    slots[0].items.append(item)
                    locations[item.ref] = slots[0]
        else:
            for r in block.members:
                c = netlist.components[r]
                nets = {net for net, p in netlist.ports_of(r) if p in power_ports(c)}
                bridge = next((b for b in plan.blocks
                               if len(b.legs) == 2 and nets == {l[2] for l in b.legs}), None)
                if bridge and len(c.ports) == 2:
                    # A transverse two-terminal branch between repeated legs.
                    s = locations[bridge.legs[0][0]]
                    s.items.append(Item(r, 'mid', rot=-90, dx=5))
                    locations[r] = s
                    continue
                incoming_port = next((p for net, p in netlist.ports_of(r)
                                      if net == block.incoming and p in power_ports(c)), None)
                # a/b passives enter at a; a diode enters at its anode.
                top_port = 'k' if c.kind == 'diode' else power_ports(c)[0]
                rotation = -90 if incoming_port == top_port else 90
                shared = lane_slots.get(family.get(r))
                if shared is not None and not isinstance(level, str) and all(
                        item.row != level for item in shared.items):
                    # a sibling on another lane: same column, own row
                    shared.items.append(Item(r, level, rot=rotation))
                    locations[r] = shared
                else:
                    slots.append(slot(r, level, rot=rotation))
                    if r in family and not isinstance(level, str):
                        lane_slots[family[r]] = slots[-1]
                for net in nets - set(plan.return_nets):
                    net_rows[net] = level
        if slots:
            groups.append(Group(block.id, 'bridge' if motif == 'bridge' else
                                'source' if motif == 'source' else 'filter', slots))

    # Attach ground/reference glyphs to a nearby branch on their actual net.
    for ref, net in plan.references:
        candidates = [r for r, p in netlist.nets[net] if r in locations
                      and netlist.components[r].kind != 'terminal']
        order = {item.ref: (gi, si) for gi, group in enumerate(groups)
                 for si, sl in enumerate(group.slots) for item in sl.items}
        candidates.sort(key=lambda r: order[r])
        target = next((r for r in candidates
                       if netlist.components[r].kind in ('nmos', 'igbt', 'diode')),
                      next((r for r in reversed(candidates)
                            if netlist.components[r].kind != 'transformer'), candidates[-1]))
        locations[target].items.append(Item(ref, 'dc_neg'))
        locations[ref] = locations[target]

    if plan.power_interfaces:
        # One boundary column; independent midpoint takeoffs get equal corridors.
        slots, inputs = [], []
        mids = [net for _, net in plan.power_interfaces
                if any(net == l[2] for b in plan.blocks for l in b.legs)]
        taps = {net: rows['mid'] + 2 * i - (len(mids) - 1)
                for i, net in enumerate(sorted(set(mids)))}
        for ref, net in plan.power_interfaces:
            row = taps.get(net, row_for(net))
            component = netlist.components[ref]
            inferred_input = bool(plan.blocks and net == plan.blocks[0].incoming
                                  and plan.blocks[0].motif != 'source')
            is_input = component.attrs.get('direction') == 'input' or component.role == 'source'
            (inputs if is_input or inferred_input else slots).append(Item(ref, row))
        if inputs:
            groups.insert(0, Group('inputs', 'source', [Slot(*inputs)]))
        if slots:
            groups.append(Group('interfaces', 'output', [Slot(*slots)]))
    for ref, target, net in plan.control_interfaces:
        if not target:
            groups.append(Group('control_' + ref, 'control', [slot(ref, 'dc_neg')]))
    for net, row in net_rows.items():
        # Bridge midpoint nets use local vertical trunks in Schematic.
        if any(net == l[2] for b in plan.blocks for l in b.legs):
            continue
        trunks.setdefault(net, ('h', row))
    result = LayoutPlan(groups, rows=rows)
    result.trunks = trunks
    result.semantic = plan
    return result


LANE_PITCH = 4      # one component dimension between neighbouring lanes


def _series_feed(netlist, net, exclude):
    """The one two-terminal part a net feeds besides ``exclude``, or None."""
    from .electrical import CONTROL_PORTS
    others = {r for r, p in netlist.nets[net] if r not in exclude
              and p not in CONTROL_PORTS.get(netlist.components[r].kind, ())}
    if len(others) != 1:
        return None
    ref = next(iter(others))
    component = netlist.components[ref]
    if component.kind == 'terminal' or len(component.ports) != 2:
        return None
    return ref


def _source_lanes(plan, netlist, family, rows):
    """Rows for the outputs of equivalent sources that feed separate paths."""
    groups = {}
    for block in plan.blocks:
        if block.motif != 'source' or len(block.members) != 1:
            continue
        ref = block.members[0]
        live = [net for net, _ in netlist.ports_of(ref) if net not in plan.return_nets]
        if ref in family and len(live) == 1 and _series_feed(netlist, live[0], {ref}):
            groups.setdefault(family[ref], []).append(live[0])
    out = {}
    for nets in groups.values():
        if len(nets) > 1 and len(set(nets)) == len(nets):
            for i, net in enumerate(nets):
                # the first source is the leftmost and takes the top lane, so
                # no lane has to cross the riser of a later source
                out[net] = rows['dc_pos'] - LANE_PITCH * (len(nets) - 1 - i)
    return out


def _midpoint_lanes(block, plan, netlist, family, rows):
    """Rows for bridge midpoints that each feed an equivalent series path.

    The window between the upper and the lower devices is made tall enough
    for one lane per leg, a component dimension apart.
    """
    if len(block.legs) < 2:
        return {}
    feeds = [_series_feed(netlist, mid, {hi, lo}) for hi, lo, mid in block.legs]
    mids = {mid for _, _, mid in block.legs}
    if None in feeds or len({family.get(f, f) for f in feeds}) != 1 or feeds[0] not in family:
        return {}
    if any({net for net, _ in netlist.ports_of(f)} <= mids for f in feeds):
        return {}                      # a branch between two legs, not a lane
    first = rows['high'] + 4
    lanes = {mid: first + LANE_PITCH * i for i, (_, _, mid) in enumerate(block.legs)}
    last = first + LANE_PITCH * (len(block.legs) - 1)
    rows['mid'] = (first + last) / 2
    rows['low'] = max(rows['low'], last + 4)
    rows['gate_low'] = rows['low'] + 1
    rows['dc_neg'] = rows['low'] + 2
    return lanes


def _trace(netlist, plan, net, came_from):
    """Follow a series path back from ``net`` to the net it starts on.

    The path continues through any two-terminal part that is the only other
    power member of the net.  Returns the last net reached.
    """
    from .electrical import CONTROL_PORTS, power_ports
    seen = {came_from}
    while True:
        others = [(r, p) for r, p in netlist.nets[net] if r not in seen
                  and p not in CONTROL_PORTS.get(netlist.components[r].kind, ())
                  and netlist.components[r].kind != 'terminal']
        if len(others) != 1:
            return net
        ref, port = others[0]
        component = netlist.components[ref]
        ports = power_ports(component)
        if len(ports) != 2 or component.kind in POLARITY or net in plan.return_nets:
            return net
        seen.add(ref)
        net = netlist.net_of(ref, ports[1] if port == ports[0] else ports[0])


def _winding_rows(plan, netlist):
    """Rows that put a two-port part level with the bridge it joins.

    A transformer winding, or a source, across the two midpoints of a bridge
    has its terminals one component dimension apart.  Each must meet its leg
    inside the window between the upper and the lower devices, never at the
    end of a leg, where the wire of one midpoint would touch the other.  The
    tall rows give that window; the series path into the upper terminal is
    then drawn half a dimension above the middle row.

    Returns ({net: offset from the middle row}, whether tall rows are needed).
    """
    from .electrical import ROLES
    bridges = [{mid for _, _, mid in b.legs} for b in plan.blocks if len(b.legs) == 2]
    seeds, centred = {}, False
    for ref, component in sorted(netlist.components.items()):
        if component.kind == 'transformer':
            nets = {p: netlist.net_of(ref, p) for p in ('p1', 'p2', 's1', 's2')}
            if any(set(nets.values()) <= mids for mids in bridges):
                continue                # between two bridges: already centred
            ends = {p: _trace(netlist, plan, net, ref) for p, net in nets.items()}
            across = [pair for pair in (('p1', 'p2'), ('s1', 's2'))
                      if any({ends[pair[0]], ends[pair[1]]} == mids for mids in bridges)]
            if across:
                centred = True
                seeds[ends['p1']] = -2
        elif (component.role == 'source' or ROLES.get(component.kind) == 'source') \
                and len(component.ports) == 2:
            nets = {net for net, _ in netlist.ports_of(ref)}
            if any(nets == mids for mids in bridges):
                centred = True
    return seeds, centred


def _switch_under_winding(plan, netlist):
    """{transformer: switch} where one switch closes the primary to a return."""
    from .electrical import CONTROL_PORTS
    shunts = {b.members[0] for b in plan.blocks
              if b.motif == 'shunt_branch' and len(b.members) == 1}
    out = {}
    for block in plan.blocks:
        if block.motif != 'isolation':
            continue
        ref = block.members[0]
        if netlist.net_of(ref, 'p1') != block.incoming:
            continue
        net = netlist.net_of(ref, 'p2')
        others = [(r, p) for r, p in netlist.nets[net] if r != ref
                  and p not in CONTROL_PORTS.get(netlist.components[r].kind, ())]
        if len(others) != 1:
            continue
        switch, port = others[0]
        kind = netlist.components[switch].kind
        if switch in shunts and kind in ('nmos', 'nmos_don', 'igbt') \
                and port == POLARITY[kind][0] \
                and netlist.net_of(switch, POLARITY[kind][1]) in plan.return_nets:
            out[ref] = switch
    return out
