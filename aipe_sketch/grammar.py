"""Global drawing grammar: semantic relations to placement constraints.

This is the only auto-planning layer that knows rows, orientations or spacing.
No circuit name or reference designator has drawing significance here.
"""
from .electrical import TRANSFORMERS
from .plan import Group, Item, LayoutPlan, ROWS, ROWS_TALL, Slot
from .electrical import (DIODES, DOTTED_SWITCHES, ROLES, SOURCES, SWITCHES,
                         is_reference, power_ports)
from .analysis import POLARITY
from .pins import PARTS, COARSE


def specs_offset(kind, port, rot=0):
    """Horizontal offset of a port from its symbol's anchor, in grid steps."""
    from .placement import _transform
    return _transform(PARTS[kind]['pins'][port], rot, False)[0] / COARSE


def lower(plan, netlist, text_scale=1.0):
    repeated_legs = max((len(b.legs) for b in plan.blocks), default=0)
    seeds, centred, standing, late = _winding_rows(plan, netlist)
    all_mids = {mid for b in plan.blocks for _, _, mid in b.legs}
    rows = dict(ROWS_TALL if repeated_legs > 2 or centred or
                sum(b.motif == 'bridge' for b in plan.blocks) > 1 else ROWS)
    seeds = {net: rows['mid'] + offset for net, offset in seeds.items()}
    under = _switch_under_winding(plan, netlist)
    hung = set(under.values())
    clamps = {}
    for transformer, switch in under.items():
        supply = next(b.incoming for b in plan.blocks if b.members == (transformer,))
        switched = next(netlist.net_of(transformer, p) for p in ('p1', 'p2')
                        if netlist.net_of(transformer, p) != supply)
        clamp = _primary_clamp(netlist, switched, supply, switch, transformer)
        if clamp:
            clamps[transformer] = clamp + (switched,)
            hung.update((clamp[0], *clamp[1]))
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
    # two-line labels (a designator and its value) need a wider lane
    from .presentation import value_of
    lane_pitch = LANE_PITCH + (1 if any(value_of(c) for c in netlist.components.values())
                               else 0)
    lane_slots = {}
    stacked = {}                    # source lying on a lane -> its row
    source_rows, mid_lanes = _source_lanes(plan, netlist, family, rows,
                                           lane_pitch - LANE_PITCH)
    for block in plan.blocks:
        if not any(mid in mid_lanes for _, _, mid in block.legs):
            mid_lanes.update(_midpoint_lanes(block, plan, netlist, family, rows, lane_pitch))

    def slot(ref, row, rot=0, mirror=False):
        s = Slot(Item(ref, row, rot=rot, mirror=mirror))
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

    blocks = list(plan.blocks)
    for members, upper in late.items():
        # a branch that closes a series path is drawn after the parts before
        # it on that path, however early the other midpoint was reached
        own = next(i for i, b in enumerate(blocks) if set(members) <= set(b.members))
        prior = min((i for i, b in enumerate(blocks) if i != own and any(
            r in b.members for r, _ in netlist.nets[upper])), default=own)
        if own < prior:
            blocks.insert(prior, blocks.pop(own))
    stacks = _shunt_stacks(blocks, netlist, plan.return_nets)
    hung.update(stacks.values())
    for upper in stacks:
        # a stack across the rails of a bridge is part of its DC link and is
        # drawn before the legs
        own = next(i for i, b in enumerate(blocks) if b.members == (upper,))
        bridge = next((i for i, b in enumerate(blocks) if b.legs and any(
            netlist.net_of(hi, p) == blocks[own].incoming
            for hi, _, _ in b.legs for p in power_ports(netlist.components[hi]))), None)
        fed_by_rails = bridge is not None and blocks[bridge].incoming not in {
            mid for _, _, mid in blocks[bridge].legs}
        if fed_by_rails and bridge < own:
            blocks.insert(bridge, blocks.pop(own))
    for block in blocks:
        motif = block.motif
        if all(member in hung for member in block.members):
            continue                    # drawn with its transformer winding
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
                for ref in (hi, lo):
                    net = next(net for net, p in netlist.ports_of(ref) if net != mid
                               and p in power_ports(netlist.components[ref]))
                    net_rows[net] = 'dc_pos' if ref == hi else 'dc_neg'
                if netlist.components[hi].kind not in POLARITY:
                    # a leg of passives: its tap runs down the leg's own axis,
                    # and each part stands with the terminal that is on the
                    # tap towards it
                    trunks[mid] = ('v', hi)
                    for ref, item in ((hi, s.items[0]), (lo, other.items[0])):
                        if _upside_down(netlist, ref, None if ref == lo else
                                        net_rows_top(netlist, ref, mid), plan.return_nets,
                                        upper=mid if ref == lo else None):
                            item.rot, item.mirror = 180, True
            for _, _, mid in block.legs:
                if mid in mid_lanes:
                    net_rows[mid] = mid_lanes[mid]
            level = 'dc_pos' if block.incoming in [l[2] for l in block.legs] else 'mid'
        elif motif == 'source':
            live = [net for r in block.members for net, _ in netlist.ports_of(r)
                    if net not in plan.return_nets]
            if len(block.members) == 1 and live and live[0] in source_rows:
                # Equivalent sources are stacked in one column, each lying on
                # its own lane with its positive terminal towards the path
                # it feeds (the three sources of a three-phase supply).
                r = block.members[0]
                shared, _ = lane_slots.get(family[r], (None, None))
                stacked[r] = source_rows[live[0]]
                if shared is None:
                    slots = [slot(r, source_rows[live[0]], rot=90)]
                    slots[0].items[0].label_side = 'above'
                    lane_slots[family[r]] = (slots[0], None)
                else:
                    shared.items.append(Item(r, source_rows[live[0]], rot=90,
                                             label_side='above'))
                    locations[r] = shared
                    slots = []
            else:
                slots = [slot(r, ('dc_pos', 'dc_neg')) for r in block.members]
            for r in block.members:
                for net, p in netlist.ports_of(r):
                    if net not in plan.return_nets:
                        net_rows[net] = source_rows.get(net, 'dc_pos')
            level = 'dc_pos'
        elif motif in ('shunt_branch', 'parallel_block'):
            slots = []
            # A branch between two lanes stands between them; any other
            # hangs from its node to the return rail.
            foot, far = 'dc_neg', None
            ends = {netlist.net_of(block.members[0], p)
                    for p in power_ports(netlist.components[block.members[0]])}
            other = next(iter(ends - {block.incoming}), None)
            if other in net_rows and other not in plan.return_nets \
                    and not isinstance(level, str) and not isinstance(net_rows[other], str) \
                    and net_rows[other] != level:
                foot, far = net_rows[other], other
            upper = far if far is not None and foot < level else block.incoming
            for r in block.members:
                # A part whose upper terminal as drawn belongs on the lower
                # net is turned upside down, about its own vertical axis, so
                # its wires do not have to cross (a diode with its cathode
                # on the return).
                flip = _upside_down(netlist, r, upper, plan.return_nets)
                # a branch hanging from a lane above the top rail stands at
                # the usual height, level with its siblings; its tap rises
                head = level
                if not isinstance(level, str) and level < rows['dc_pos'] and far is None:
                    head = 'dc_pos'
                slots.append(slot(r, (head, foot), rot=180 if flip else 0, mirror=flip))
            for r in block.members:
                for net, p in netlist.ports_of(r):
                    if net not in plan.return_nets and net != far \
                            and p in power_ports(netlist.components[r]):
                        net_rows[net] = level
            if motif == 'shunt_branch':
                r = block.members[0]
                # A local vertical tap keeps incoming/outgoing chain ports
                # straight even when a third member hangs below their node.
                if netlist.components[r].kind in SWITCHES + DIODES:
                    trunks[block.incoming] = ('v', r)
        elif motif == 'isolation':
            r = block.members[0]
            winding_nets = {netlist.net_of(r, p) for p in ('p1', 'p2', 's1', 's2')}
            bridge_mids = {l[2] for b in plan.blocks for l in b.legs}
            between_bridges = winding_nets <= bridge_mids
            # Each winding is drawn with the terminal that belongs on the
            # series path at the top and the one on the return at the foot.
            # The symbol is turned over or drawn with its secondary dot at
            # the lower end accordingly, so the dots stay with 'p1' and 's1'.
            upper_p, upper_s = _winding_tops(netlist, r, net_rows, plan.return_nets)
            if between_bridges:
                upper_p, upper_s = 'p1', 's1'
            first = netlist.net_of(r, upper_p)
            if first in net_rows and first not in plan.return_nets:
                level = net_rows[first]
            # Port alignment is lowered using actual symbol offsets at placement.
            slots = [slot(r, 'mid' if between_bridges else level)]
            body = slots[0].items[0]
            if upper_p == 'p2':
                body.rot, body.mirror = 180, True
            if (upper_p == 'p1') != (upper_s == 's1'):
                body.variant = f'_{netlist.components[body.ref].kind}_secondary_reversed'
            if not between_bridges:
                body.align_port = upper_p
            for p in (upper_p, upper_s):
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
                top = rows.get(level, level)
                if r in clamps and rows['low'] - 2 >= top + 8:
                    # A clamp across the winding stands beside it: its
                    # network between the supply row and the row of the
                    # winding's foot, its diode under the part nearest the
                    # winding, from that row down to the switched node.
                    diode, parts, switched = clamps[r]
                    held = next(net for net, _ in netlist.ports_of(diode) if net != switched)
                    supply = netlist.net_of(r, upper_p)
                    beside = []
                    for part in parts:
                        flip = _upside_down(netlist, part, supply, plan.return_nets)
                        beside.append(slot(part, top + 2, rot=180 if flip else 0, mirror=flip))
                    flip = _upside_down(netlist, diode, held, plan.return_nets)
                    beside[-1].items.append(Item(diode, top + 6, rot=180 if flip else 0,
                                                 mirror=flip))
                    locations[diode] = beside[-1]
                    slots = beside + slots
                    net_rows[held] = top + 4
                    trunks[switched] = ('v', '%s.%s' % (
                        r, 'p2' if upper_p == 'p1' else 'p1'))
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
                top_port = 'k' if c.kind in DIODES else power_ports(c)[0]
                rotation = -90 if incoming_port == top_port else 90
                # a part that feeds a bridge midpoint is drawn on the lane
                # of that midpoint, so it meets the leg without a step
                ahead = [mid_lanes[net] for net in sorted(nets - {block.incoming})
                         if net in mid_lanes]
                if ahead:
                    level = ahead[0]
                elif isinstance(level, str) and (nets - {block.incoming}) & all_mids \
                        and block.incoming not in all_mids:
                    # ... and one that feeds a midpoint from a rail row is
                    # drawn on the middle row, where the leg's tap is
                    level = 'mid'
                if r in stacks and level == 'dc_pos':
                    # A two-part branch from the supply row to the return (a
                    # damping or snubber branch) is one upright stack, like
                    # the two devices of a leg.
                    below = stacks[r]
                    inner = next(iter(nets - {block.incoming}))
                    flip = _upside_down(netlist, r, None, plan.return_nets, upper=block.incoming)
                    stack = slot(r, 'high', rot=180 if flip else 0, mirror=flip)
                    flip = _upside_down(netlist, below, None, plan.return_nets, upper=inner)
                    stack.items.append(Item(below, 'low', rot=180 if flip else 0, mirror=flip))
                    locations[below] = stack
                    slots.append(stack)
                    continue
                if r in stacks:
                    hung.discard(stacks[r])     # no room here: drawn the plain way
                if r in standing:
                    # The last part of a series path between two midpoints
                    # stands between their two lanes and closes the path.
                    upper, lower = standing[r]
                    head, foot = net_rows.get(upper, level), net_rows.get(lower, 'dc_neg')
                    flip = _upside_down(netlist, r, None, plan.return_nets, upper=upper)
                    slots.append(slot(r, (head, foot), rot=180 if flip else 0, mirror=flip))
                    continue
                shared, fed_from = lane_slots.get(family.get(r), (None, None))
                taken = {rows.get(item.row, item.row) for item in shared.items
                         if item.ref in family} if shared else set()
                if shared is not None and rows.get(level, level) not in taken:
                    # a sibling on another lane: same column, own row
                    shared.items.append(Item(r, level, rot=rotation))
                    locations[r] = shared
                elif shared is not None and fed_from == block.incoming:
                    # a sibling fed from the same node (the phases of an
                    # interleaved converter): a new lane above the others
                    level = min(taken) - lane_pitch
                    shared.items.append(Item(r, level, rot=rotation))
                    locations[r] = shared
                else:
                    slots.append(slot(r, level, rot=rotation))
                    if r in family:
                        lane_slots[family[r]] = (slots[-1], block.incoming)
                for net in nets - set(plan.return_nets):
                    if net != block.incoming or net not in net_rows:
                        net_rows[net] = level
        if slots:
            groups.append(Group(block.id, 'bridge' if motif == 'bridge' else
                                'source' if motif == 'source' else 'filter', slots))
            if motif in ('parallel_block', 'source') and len(slots) > 2 \
                    and all(len(s.items) == 1 for s in slots):
                # Between more than two parallel parts a label has no outer
                # side to stand on: every label goes to the right of its
                # part, and the next part keeps clear of it.
                groups[-1].label_room = True
                for s in slots:
                    if ROLES.get(netlist.components[s.items[0].ref].kind) != 'source':
                        s.items[0].label_side = 'right'

    # The common node of stacked sources is a vertical line through their
    # terminals; a reference on it hangs from the foot of that line.
    star = {}
    for net in plan.return_nets:
        members = [(r, p) for r, p in netlist.nets[net]
                   if not is_reference(netlist.components[r])]
        if members and all(r in stacked for r, _ in members):
            star[net] = members
            trunks[net] = ('v', '%s.%s' % members[0])
            net_rows.pop(net, None)
    for ref, net in plan.references:
        if net in star:
            source, port = star[net][0]
            home = locations[source]
            foot = max(stacked[r] for r, _ in star[net]) + 2
            home.items.append(Item(ref, foot, dx=specs_offset(
                netlist.components[source].kind, port, rot=90)))
            locations[ref] = home
    # Attach ground/reference glyphs to a nearby branch on their actual net.
    for ref, net in plan.references:
        if net in star:
            continue
        candidates = [r for r, p in netlist.nets[net] if r in locations
                      and netlist.components[r].kind != 'terminal']
        order = {item.ref: (gi, si) for gi, group in enumerate(groups)
                 for si, sl in enumerate(group.slots) for item in sl.items}
        candidates.sort(key=lambda r: order[r])
        # Under a diode's foot when there is one, else under a plain part.
        # A switch drawn with its diode has a node dot of its own just above
        # its terminal; a reference hung there puts two dots side by side.
        dotted = DOTTED_SWITCHES
        target = next((r for r in candidates if netlist.components[r].kind in DIODES),
                      next((r for r in reversed(candidates)
                            if netlist.components[r].kind not in dotted + TRANSFORMERS),
                           next((r for r in candidates
                                 if netlist.components[r].kind in dotted), candidates[-1])))
        locations[target].items.append(Item(ref, 'dc_neg'))
        locations[ref] = locations[target]

    if plan.power_interfaces:
        # One boundary column; independent midpoint takeoffs get equal corridors.
        slots, inputs = [], []
        mids = [net for _, net in plan.power_interfaces
                if any(net == l[2] for b in plan.blocks for l in b.legs)]
        taps = {net: rows['mid'] + 2 * i - (len(mids) - 1)
                for i, net in enumerate(sorted(set(mids)))}
        if text_scale > 1.03 and len(taps) > 1:
            # enlarged terminal names need more than two steps between taps
            taps = dict(zip(sorted(taps), _window_lanes(rows, len(taps), 3)))
        for ref, net in plan.power_interfaces:
            row = taps.get(net, row_for(net))
            component = netlist.components[ref]
            inferred_input = bool(plan.blocks and net == plan.blocks[0].incoming
                                  and plan.blocks[0].motif != 'source')
            is_input = component.attrs.get('direction') == 'input' or component.role == 'source'
            column = inputs if is_input or inferred_input else slots
            # two interfaces never stand on one point: a second one on the
            # same row moves two steps down, however its net arrives
            taken = {rows.get(item.row, item.row) for item in column}
            while rows.get(row, row) in taken:
                row = rows.get(row, row) + 2
            column.append(Item(ref, row))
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
    # Nothing stands between the rails but upright parts and a source: the
    # rails are as far apart as such a part needs with a lead at each end,
    # not as far as a leg of two devices would need.
    tall = {'high', 'low', 'mid', 'gate_high', 'gate_low'}

    def plain(row):
        if isinstance(row, (tuple, list)):
            return all(plain(r) for r in row)
        return row in ('dc_pos', 'dc_neg') or (
            not isinstance(row, str) and row <= rows['dc_pos'])

    if not any(b.legs for b in plan.blocks) and all(
            plain(item.row) and not item.dy for g in groups for s in g.slots for item in s.items):
        rows['dc_neg'] = rows['dc_pos'] + 8
    result = LayoutPlan(groups, rows=rows)
    result.trunks = trunks
    result.semantic = plan
    return result


LANE_PITCH = 4      # one component dimension between neighbouring lanes
SOURCE_LANE_PITCH = 5   # stacked sources: room for each name above its circle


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


def _source_lanes(plan, netlist, family, rows, extra=0):
    """Rows for the outputs of equivalent sources that feed separate paths.

    Returns ({source output net: row}, {bridge midpoint: row}).  The second
    is filled when the sources feed the legs of one bridge directly; the
    window between its devices is then made tall enough for the lanes.
    """
    groups = {}
    for block in plan.blocks:
        if block.motif != 'source' or len(block.members) != 1:
            continue
        ref = block.members[0]
        live = [net for net, _ in netlist.ports_of(ref) if net not in plan.return_nets]
        if ref in family and len(live) == 1 and len(netlist.components[ref].ports) == 2:
            groups.setdefault(family[ref], []).append(live[0])
    out, mids = {}, {}
    for nets in groups.values():
        if len(nets) < 2 or len(set(nets)) != len(nets):
            continue
        ends = [_trace(netlist, plan, net, [r for r, _ in netlist.nets[net]
                                            if netlist.components[r].kind in SOURCES])
                for net in nets]
        bridge = next((b for b in plan.blocks
                       if b.legs and set(ends) == {mid for _, _, mid in b.legs}), None)
        if bridge is not None and len(set(ends)) == len(ends):
            # directly, or each through its own series path
            lanes = _window_lanes(rows, len(nets), SOURCE_LANE_PITCH + extra)
            for net, end, row in zip(nets, ends, lanes):
                out[net] = mids[end] = row
        elif all(_series_feed(netlist, net, {r for r, _ in netlist.nets[net]
                                               if netlist.components[r].kind in SOURCES})
                 for net in nets):
            for i, net in enumerate(nets):
                out[net] = rows['dc_pos'] - (SOURCE_LANE_PITCH + extra) * (len(nets) - 1 - i)
    return out, mids


def _window_lanes(rows, count, pitch=LANE_PITCH):
    """``count`` lane rows between the upper and lower devices of a bridge.

    The window is made tall enough for them, a component dimension apart
    and clear of both devices.
    """
    first = rows['high'] + 4
    last = first + pitch * (count - 1)
    rows['mid'] = (first + last) / 2
    rows['low'] = max(rows['low'], last + 4)
    rows['gate_low'] = rows['low'] + 1
    rows['dc_neg'] = rows['low'] + 2
    return [first + pitch * i for i in range(count)]


def _midpoint_lanes(block, plan, netlist, family, rows, pitch=LANE_PITCH):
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
    return {mid: row for (_, _, mid), row in
            zip(block.legs, _window_lanes(rows, len(block.legs), pitch))}


def _trace(netlist, plan, net, came_from):
    came_from = set(came_from) if isinstance(came_from, (set, tuple, list)) else {came_from}
    return _trace_from(netlist, plan, net, came_from)


def _trace_from(netlist, plan, net, seen):
    """Follow a series path back from ``net`` to the net it starts on.

    The path continues through any two-terminal part that is the only other
    power member of the net.  Returns the last net reached.
    """
    from .electrical import CONTROL_PORTS, power_ports
    seen = set(seen)
    while True:
        others = [(r, p) for r, p in netlist.nets[net] if r not in seen
                  and p not in CONTROL_PORTS.get(netlist.components[r].kind, ())
                  and netlist.components[r].kind != 'terminal']
        if len(others) != 1:
            return net
        ref, port = others[0]
        component = netlist.components[ref]
        ports = power_ports(component)
        if len(ports) != 2 or component.kind in POLARITY or component.kind in SOURCES \
                or net in plan.return_nets:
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
    seeds, centred, standing = {}, False, {}
    order = {r: i for i, b in enumerate(plan.blocks) for r in b.members}
    late = {}                       # block members -> net they are drawn after
    for mids in bridges:
        # Series parts between the two midpoints.  Those on one midpoint
        # start the path and lie on the upper lane; those on the other close
        # it and stand between the lanes.  The closing side is the one with
        # more such parts, or the one reached later.
        sides = {mid: [] for mid in mids}
        for block in plan.blocks:
            if block.motif != 'series_chain' or len(block.members) != 1:
                continue
            ref = block.members[0]
            part = netlist.components[ref]
            if len(part.ports) != 2 or part.kind in POLARITY or part.kind in SOURCES:
                continue
            nets = [net for net, _ in netlist.ports_of(ref)]
            for direct, far in (nets, nets[::-1]):
                if direct in mids and far not in mids and \
                        _leads_to(netlist, plan, far, next(iter(mids - {direct})), direct, ref):
                    sides[direct].append((ref, far))
        first, second = sorted(mids)
        if not sides[first] or not sides[second]:
            continue
        rank = lambda mid: (len(sides[mid]), max(order[r] for r, _ in sides[mid]))
        lower = max(mids, key=rank)
        upper = next(iter(mids - {lower}))
        centred = True
        seeds[upper], seeds[lower] = -2, 2
        for ref, far in sides[lower]:
            standing[ref] = (far, lower)
            late[(ref,)] = far
    for block in plan.blocks:
        # a load network slung between the two midpoints, behind a series part
        if block.motif not in ('shunt_branch', 'parallel_block'):
            continue
        first = netlist.components[block.members[0]]
        if len(first.ports) != 2 or first.kind in POLARITY:
            continue
        nets = [net for net, _ in netlist.ports_of(block.members[0])]
        ends = {net: _trace(netlist, plan, net, block.members) for net in nets}
        if any(set(ends.values()) == mids for mids in bridges) and set(nets) not in bridges:
            centred = True
            # the side reached through a series part is drawn on top
            upper = next((net for net in nets if ends[net] != net),
                         block.incoming if block.incoming in ends else nets[0])
            for net in nets:
                seeds[ends[net]] = -2 if net == upper else 2
            if ends[upper] != upper:
                late[block.members] = upper
    for ref, component in sorted(netlist.components.items()):
        if component.kind in TRANSFORMERS:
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
            nets = {port: net for net, port in netlist.ports_of(ref)}
            ends = {port: _trace(netlist, plan, net, ref) for port, net in nets.items()}
            if any(set(ends.values()) == mids for mids in bridges):
                # level with the bridge; a series part between a terminal and
                # its leg is drawn on that terminal's own row
                centred = True
                for port, offset in (('p', -2), ('n', 2)):
                    if port in nets and ends[port] != nets[port]:
                        seeds[nets[port]] = offset
    return seeds, centred, standing, late


def _leads_to(netlist, plan, start, goal, barred, came_from):
    """Whether series parts lead from ``start`` to ``goal`` without ``barred``."""
    from .electrical import CONTROL_PORTS, power_ports
    seen, queue = {start}, [start]
    used = {came_from}
    while queue:
        net = queue.pop()
        if net == goal:
            return True
        # a node on a return or at a source terminal is a supply node, not a
        # point on a path between the two midpoints
        if net in plan.return_nets or any(
                netlist.components[r].kind in SOURCES for r, _ in netlist.nets[net]):
            continue
        # nor is a node with a branch to the return: that is an output node,
        # where two phases meet, not a point on a path from leg to leg
        if any(other in plan.return_nets for r, _ in netlist.nets[net]
               for other, _ in netlist.ports_of(r)):
            continue
        for ref, port in netlist.nets[net]:
            component = netlist.components[ref]
            ports = power_ports(component)
            if ref in used or port in CONTROL_PORTS.get(component.kind, ()) \
                    or len(ports) != 2 or component.kind in POLARITY \
                    or component.kind in SOURCES or component.kind == 'terminal':
                continue
            used.add(ref)
            other = netlist.net_of(ref, ports[1] if port == ports[0] else ports[0])
            if other != barred and other not in seen:
                seen.add(other)
                queue.append(other)
    return False


def _switch_under_winding(plan, netlist):
    """{transformer: switch} where one switch closes the primary to a return.

    The switched node may also carry a clamp: a diode into a network that
    returns to the other end of the winding (see ``_primary_clamp``).
    """
    from .electrical import CONTROL_PORTS
    shunts = {b.members[0] for b in plan.blocks
              if b.motif == 'shunt_branch' and len(b.members) == 1}
    out = {}
    for block in plan.blocks:
        if block.motif != 'isolation':
            continue
        ref = block.members[0]
        nets = {p: netlist.net_of(ref, p) for p in ('p1', 'p2')}
        live = [p for p in nets if nets[p] == block.incoming]
        if len(live) != 1:
            continue
        net = nets['p2' if live[0] == 'p1' else 'p1']
        others = [(r, p) for r, p in netlist.nets[net] if r != ref
                  and p not in CONTROL_PORTS.get(netlist.components[r].kind, ())]
        switches = [(r, p) for r, p in others
                    if netlist.components[r].kind in SWITCHES]
        if len(switches) != 1:
            continue
        switch, port = switches[0]
        rest = [r for r, _ in others if r != switch]
        clamp = _primary_clamp(netlist, net, block.incoming, switch, ref)
        if rest and (clamp is None or set(rest) != {clamp[0]}):
            continue
        kind = netlist.components[switch].kind
        if switch in shunts and port == POLARITY[kind][0] \
                and netlist.net_of(switch, POLARITY[kind][1]) in plan.return_nets:
            out[ref] = switch
    return out


def _primary_clamp(netlist, switched, supply, switch, transformer):
    """(diode, [parts]) of a clamp across a switched primary winding, or None.

    The diode leaves the switched node; the parts (a capacitor and a
    resistor, as a rule) join its other end to the supply end of the
    winding.  Nothing else may hang on the node between them.
    """
    diodes = [r for r, _ in netlist.nets[switched]
              if netlist.components[r].kind in DIODES]
    if len(diodes) != 1:
        return None
    diode = diodes[0]
    held = next(net for net, _ in netlist.ports_of(diode)
                if net != switched) if len({n for n, _ in netlist.ports_of(diode)}) == 2 else None
    if held is None or held == supply:
        return None
    parts = [r for r, _ in netlist.nets[held] if r != diode]
    if not parts or len(set(parts)) != len(parts):
        return None
    for r in parts:
        component = netlist.components[r]
        if len(component.ports) != 2 or component.kind in POLARITY \
                or {net for net, _ in netlist.ports_of(r)} != {held, supply}:
            return None
    return diode, sorted(parts)


def net_rows_top(netlist, ref, mid):
    """The net of a leg member that is not the leg's midpoint."""
    return next(net for net, _ in netlist.ports_of(ref) if net != mid)


def _upside_down(netlist, ref, incoming, returns, upper=None):
    """Whether an upright two-terminal part must be drawn top to bottom.

    ``upper`` names the net that belongs at its upper terminal outright.
    """
    from .electrical import power_ports
    component = netlist.components[ref]
    ports = power_ports(component)
    pins = PARTS.get(component.kind, {}).get('pins')
    if len(ports) != 2 or not pins:
        return False
    top = min(ports, key=lambda port: pins[port][1])
    bottom = next(port for port in ports if port != top)
    top_net, bottom_net = netlist.net_of(ref, top), netlist.net_of(ref, bottom)
    if top_net == bottom_net:
        return False
    if upper is not None:
        return bottom_net == upper
    if bottom_net == incoming and top_net != incoming:
        return True
    return top_net in returns and bottom_net not in returns


def _winding_tops(netlist, ref, net_rows, returns):
    """(primary port, secondary port) drawn at the upper end of a transformer."""
    def top(first, second):
        a, b = netlist.net_of(ref, first), netlist.net_of(ref, second)
        on_path = lambda net: net in net_rows and net not in returns
        if on_path(b) and not on_path(a):
            return second               # fed through its undotted terminal
        if a in returns and b not in returns:
            return second               # the dotted terminal is on the return
        return first
    return top('p1', 'p2'), top('s1', 's2')


def _shunt_stacks(blocks, netlist, returns):
    """{upper part: lower part} of two-part branches from a node to a return.

    The upper part is a series part whose far node holds nothing but the
    lower part, and the lower part goes straight to a return.
    """
    from .electrical import CONTROL_PORTS, power_ports
    single = {b.members[0]: b for b in blocks if len(b.members) == 1}
    out = {}
    for ref, block in single.items():
        part = netlist.components[ref]
        if block.motif != 'series_chain' or len(part.ports) != 2 \
                or part.kind in POLARITY or part.kind in SOURCES:
            continue
        nets = {net for net, _ in netlist.ports_of(ref)}
        if block.incoming not in nets or len(nets) != 2:
            continue
        # a branch leaves a node that goes on elsewhere; two parts in line
        # with nothing else on the node are simply in series
        if len({r for r, p in netlist.nets[block.incoming]
                if p not in CONTROL_PORTS.get(netlist.components[r].kind, ())}) < 3:
            continue
        inner = next(iter(nets - {block.incoming}))
        others = [r for r, p in netlist.nets[inner] if r != ref
                  and p not in CONTROL_PORTS.get(netlist.components[r].kind, ())]
        if len(others) != 1 or others[0] not in single:
            continue
        below = others[0]
        lower = netlist.components[below]
        if single[below].motif != 'shunt_branch' or len(power_ports(lower)) != 2 \
                or lower.kind in POLARITY or lower.kind in SOURCES:
            continue
        if {net for net, _ in netlist.ports_of(below)} - {inner} <= set(returns):
            out[ref] = below
    return out
