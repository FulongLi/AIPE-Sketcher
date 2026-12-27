"""Circuits beyond the reference set: layout rules, rerouting and honesty.

``tests/fixtures/circuits`` holds Circuit IR for everyday circuits that are
not reference circuits.  Each must be drawn from structured placement alone,
pass the unchanged connectivity read-back and be acceptable; two that the
engine cannot yet lay out well must be reported as not acceptable instead
of being handed over as good drawings.
"""
import json
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET

from aipe_sketch import Netlist, Schematic, netroute, validate
from aipe_sketch.circuit_io import load_circuit
from aipe_sketch.planner import graph_analysis
from aipe_sketch.router import path_segments
from aipe_sketch.validate import _segments_connect

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(ROOT, 'tests', 'fixtures', 'circuits')

# Drawn by placement rules alone: no net needs the second routing pass.
STRUCTURED = (
    'active_three_phase_rectifier', 'bidirectional_battery',
    'boost_half_bridge_inverter', 'boost_pfc', 'boost_then_buck', 'bridge_rectifier',
    'buck_boost', 'buck_damped_input_filter', 'buck_series_string',
    'chinese_designators', 'chinese_terminals', 'cllc', 'cuk',
    'current_fed_full_bridge', 'current_source_network', 'current_source_two_branches',
    'dab_series_inductor', 'flyback', 'flyback_dot_at_drain', 'flyback_rcd_clamp',
    'flyback_same_dots', 'flyback_with_values', 'inverter_with_values',
    'schottky_buck_fuse', 'zener_regulator', 'thyristor_rectifier', 'pnp_highside',
    'pmos_buck', 'pmos_highside', 'flyback_coupled_inductors',
    'buck_with_notes', 'inverter_with_notes', 'buck_voltages_between_nodes', 'forward', 'four_switch_buck_boost', 'full_bridge_lcl_filter',
    'full_bridge_llc', 'h_bridge_lc_filter', 'half_bridge_isolated',
    'half_bridge_split_link', 'half_wave_rectifier', 'igbt_buck_battery',
    'interleaved_boost', 'interleaved_buck', 'inverter_output_inductors',
    'inverter_rl_load', 'lcc_resonant_inverter', 'llc_bridge_rectifier',
    'llc_split_capacitors', 'long_labels', 'parallel_rlc', 'phase_shifted_full_bridge',
    'pi_filter', 'rc_ladder', 'sepic', 'series_resonant_full_bridge',
    'six_parallel_branches', 'synchronous_boost', 'synchronous_buck_input_filter',
    't_network', 'three_phase_rectifier', 'three_phase_source_load', 'totem_pole_pfc',
    'two_mesh_resistive', 'two_sources', 'two_switch_forward', 'voltage_divider',
    'voltage_doubler', 'wheatstone_bridge', 'zeta',
)
# Electrically right only with the second routing pass, and therefore not
# acceptable: no layout rule places these yet.
REROUTED = ()
NOT_ACCEPTABLE = ('led_npn_driver', 'mains_rectifier_varistor',
                  'flying_capacitor_leg', 'inverter_delta_load', 'inverter_lc_filter',
                  'lcl_three_terminals', 'npc_leg', 'two_bucks_one_supply')


def circuit(name):
    with open(os.path.join(FIXTURES, name + '.json'), encoding='utf-8') as fh:
        return load_circuit(json.load(fh))


def drawn(name):
    """A routed, labelled schematic and its scorecard."""
    schematic = Schematic.from_netlist(circuit(name))
    if not schematic.paths:
        schematic.route()
        schematic.build_labels()
    return schematic, schematic.evaluate()


def anonymous(netlist, reverse=False):
    """The same graph with every name replaced and, optionally, reversed."""
    data = netlist.to_dict()
    names = {c['ref']: f'X{i}' for i, c in enumerate(data['components'])}
    nodes = {n: f'node{i}' for i, n in enumerate(data['nets'])}
    for c in data['components']:
        c['ref'] = names[c['ref']]
    data['nets'] = {nodes[n]: [names[t.rsplit('.', 1)[0]] + '.' + t.rsplit('.', 1)[1]
                               for t in members] for n, members in data['nets'].items()}
    if reverse:
        data['components'].reverse()
        data['nets'] = {net: list(reversed(members))
                        for net, members in reversed(list(data['nets'].items()))}
    return Netlist.from_dict(data)


class FixtureCoverage(unittest.TestCase):
    def test_every_fixture_is_classified(self):
        names = {f[:-5] for f in os.listdir(FIXTURES) if f.endswith('.json')}
        self.assertEqual(names, set(STRUCTURED) | set(REROUTED) | set(NOT_ACCEPTABLE))


class StructuredCircuits(unittest.TestCase):
    def test_drawn_by_placement_alone_and_acceptable(self):
        for name in STRUCTURED:
            with self.subTest(name):
                schematic, card = drawn(name)
                self.assertEqual(schematic.rerouted_nets, (), 'needed rerouting')
                self.assertEqual(
                    netroute.conflicts(schematic.netlist, schematic.placed, schematic.paths), [])
                self.assertEqual(
                    validate.check(schematic.netlist, schematic.placed, schematic.paths), [])
                self.assertTrue(card.acceptable, card.faults)
                self.assertEqual(card.sub['connectivity'], 100)
                self.assertEqual(card.sub['collision'], 100)

    def test_each_renders_to_well_formed_svg(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in STRUCTURED:
                with self.subTest(name):
                    path = os.path.join(tmp, name + '.svg')
                    Schematic.from_netlist(circuit(name)).render(path)
                    self.assertTrue(ET.parse(path).getroot().tag.endswith('svg'))

    def test_layout_does_not_depend_on_names_or_order(self):
        for name in ('flyback', 'three_phase_source_load', 'interleaved_boost',
                     'h_bridge_lc_filter', 'full_bridge_llc', 'cuk'):
            for reverse in (False, True):
                with self.subTest(name, reverse=reverse):
                    schematic = Schematic.from_netlist(anonymous(circuit(name), reverse))
                    if not schematic.paths:
                        schematic.route()
                        schematic.build_labels()
                    self.assertEqual(schematic.rerouted_nets, ())
                    self.assertEqual(validate.check(
                        schematic.netlist, schematic.placed, schematic.paths), [])
                    self.assertTrue(schematic.evaluate().acceptable)


class LayoutRules(unittest.TestCase):
    def blocks(self, name):
        return [(b.motif, b.members) for b in graph_analysis(circuit(name)).blocks]

    def test_dc_link_is_ordered_before_the_bridge_it_feeds(self):
        blocks = self.blocks('synchronous_buck_input_filter')
        link = next(i for i, (motif, refs) in enumerate(blocks) if set(refs) == {'C1', 'Cf'})
        bridge = next(i for i, (motif, _) in enumerate(blocks) if motif == 'bridge')
        self.assertLess(link, bridge)
        placed = drawn('synchronous_buck_input_filter')[0].placed
        self.assertLess(placed['C1'].x, placed['Q1'].x)
        self.assertLess(placed['Cf'].x, placed['Q1'].x)

    def test_two_devices_sharing_the_reference_are_not_a_leg(self):
        self.assertNotIn('bridge', [motif for motif, _ in self.blocks('cuk')])

    def test_source_across_two_legs_keeps_the_legs(self):
        bridges = [refs for motif, refs in self.blocks('bridge_rectifier') if motif == 'bridge']
        self.assertEqual([set(refs) for refs in bridges], [{'D1', 'D2', 'D3', 'D4'}])

    def test_transformer_follows_the_series_path_into_its_winding(self):
        placed = drawn('full_bridge_llc')[0].placed
        self.assertLess(placed['Cr'].x, placed['Lr'].x)
        self.assertLess(placed['Lr'].x, placed['T1'].x)
        # the tank and the dotted primary terminal are on one line
        self.assertAlmostEqual(placed['Lr'].port('b')[1], placed['T1'].port('p1')[1], places=3)
        # both secondary terminals meet their legs inside the midpoint window
        for port, upper, lower in (('s1', 'D1', 'D2'), ('s2', 'D3', 'D4')):
            y = placed['T1'].port(port)[1]
            self.assertGreater(y, placed[upper].port('a')[1])
            self.assertLess(y, placed[lower].port('k')[1])

    def test_phases_are_parallel_lanes_in_shared_columns(self):
        placed = drawn('three_phase_source_load')[0].placed
        for family in (('Va', 'Vb', 'Vc'), ('La', 'Lb', 'Lc'), ('Ra', 'Rb', 'Rc')):
            xs = {round(placed[r].x, 3) for r in family}
            ys = sorted(placed[r].y for r in family)
            self.assertEqual(len(xs), 1, family)
            self.assertAlmostEqual(ys[1] - ys[0], ys[2] - ys[1], places=3)
        for phase in 'abc':
            row = {round(placed[r + phase].y, 3) for r in ('V', 'L', 'R')}
            self.assertEqual(len(row), 1, phase)
        # each source lies on its lane with its positive terminal towards the path
        self.assertGreater(placed['Va'].port('p')[0], placed['Va'].port('n')[0])

    def test_star_point_is_one_vertical_line_with_the_reference_at_its_foot(self):
        schematic = drawn('three_phase_source_load')[0]
        xs = {round(x, 3) for pts in schematic.paths['N'] for x, _ in pts}
        self.assertEqual(len(xs), 1)
        foot = max(y for pts in schematic.paths['N'] for _, y in pts)
        self.assertAlmostEqual(schematic.placed['GND1'].port('t')[1], foot, places=3)

    def test_inverter_phases_leave_on_lanes_inside_the_window(self):
        placed = drawn('inverter_rl_load')[0].placed
        rows = [placed[r].y for r in ('La', 'Lb', 'Lc')]
        self.assertEqual(rows, sorted(rows))
        self.assertGreater(rows[0], placed['Q1'].port('e')[1])
        self.assertLess(rows[2], placed['Q2'].port('c')[1])
        self.assertEqual(len({round(placed[r].x, 3) for r in ('La', 'Lb', 'Lc')}), 1)

    def test_load_between_two_midpoints_stands_between_two_lanes(self):
        placed = drawn('h_bridge_lc_filter')[0].placed
        top, foot = placed['C2'].port('a')[1], placed['C2'].port('b')[1]
        self.assertAlmostEqual(placed['L1'].y, top, places=3)
        self.assertLess(top, foot)
        self.assertAlmostEqual(placed['R1'].port('b')[1], foot, places=3)
        self.assertLess(foot, placed['Q2'].port('d')[1])

    def test_shunt_part_with_its_upper_terminal_on_the_return_is_turned_over(self):
        d1 = drawn('cuk')[0].placed['D1']
        self.assertLess(d1.port('a')[1], d1.port('k')[1])     # anode drawn on top
        self.assertEqual((d1.rot, d1.mirror), (180, True))

    def test_many_parallel_parts_have_their_labels_on_one_side_with_room(self):
        schematic, card = drawn('six_parallel_branches')
        sides = {schematic.placed[r].label_side for r in ('C1', 'C2', 'L1', 'R1', 'R2', 'R3')}
        self.assertEqual(sides, {'right'})
        self.assertEqual(schematic.homeless_labels, [])


class MoreLayoutRules(unittest.TestCase):
    """Rules found on circuits that were not used to develop the first ones."""

    def blocks(self, name):
        return [(b.motif, b.members) for b in graph_analysis(circuit(name)).blocks]

    def test_first_source_is_the_input_and_another_is_drawn_as_a_load(self):
        blocks = self.blocks('bidirectional_battery')
        self.assertEqual(blocks[0], ('source', ('V1', 'C1')))
        self.assertIn(('parallel_block', ('B1', 'C2')), blocks)
        placed = drawn('bidirectional_battery')[0].placed
        self.assertGreater(placed['B1'].x, placed['L1'].x)
        self.assertEqual((placed['B1'].label, placed['B1'].sub), ('B', '1'))

    def test_like_passives_across_the_rails_are_a_leg_of_the_bridge(self):
        for name, legs in (('half_bridge_split_link', {('C1', 'C2', 'M'), ('Q1', 'Q2', 'A')}),
                           ('llc_split_capacitors', {('Ca', 'Cb', 'M'), ('Q1', 'Q2', 'A')}),
                           ('wheatstone_bridge', {('R1', 'R2', 'L'), ('R3', 'R4', 'R')})):
            with self.subTest(name):
                plan = graph_analysis(circuit(name))
                self.assertEqual({leg for b in plan.blocks for leg in b.legs}, legs)
        placed = drawn('wheatstone_bridge')[0].placed
        self.assertAlmostEqual(placed['R1'].x, placed['R2'].x, places=3)
        self.assertLess(placed['R1'].y, placed['R2'].y)
        self.assertEqual(placed['R5'].rot % 180, 90)                  # across, between the legs
        self.assertLess(placed['R1'].x, placed['R5'].x)
        self.assertLess(placed['R5'].x, placed['R3'].x)

    def test_one_passive_pair_alone_is_a_divider_not_a_leg(self):
        self.assertNotIn('bridge', [m for m, _ in self.blocks('voltage_divider')])
        self.assertNotIn('bridge', [m for m, _ in self.blocks('two_sources')])
        self.assertNotIn('bridge', [m for m, _ in self.blocks('flyback_rcd_clamp')])

    def test_unlike_legs_are_one_bridge_only_when_a_branch_joins_them(self):
        # boost stage and buck stage on one bus: two stages
        cascade = self.blocks('boost_then_buck')
        self.assertEqual([refs for motif, refs in cascade if motif == 'bridge'], [('Q2', 'D2')])
        self.assertIn(('shunt_branch', ('Q1',)), cascade)
        # the two legs of a two-switch forward carry its primary winding
        forward = self.blocks('two_switch_forward')
        self.assertEqual([set(refs) for motif, refs in forward if motif == 'bridge'],
                         [{'Q1', 'D1', 'D2', 'Q2'}])

    def test_bridge_waits_for_the_series_path_into_its_midpoint(self):
        placed = drawn('cllc')[0].placed
        self.assertLess(placed['T1'].x, placed['Lr2'].x)
        self.assertLess(placed['Lr2'].x, placed['Cr2'].x)
        self.assertLess(placed['Cr2'].x, placed['Q5'].x)
        self.assertAlmostEqual(placed['Cr2'].y, placed['T1'].port('s1')[1], places=3)

    def test_sources_through_series_parts_are_level_with_the_bridge(self):
        schematic, _ = drawn('active_three_phase_rectifier')
        placed = schematic.placed
        for phase, upper, lower in (('a', 'Q1', 'Q2'), ('b', 'Q3', 'Q4'), ('c', 'Q5', 'Q6')):
            row = placed['V' + phase].y
            self.assertAlmostEqual(placed['L' + phase].y, row, places=3)
            self.assertGreater(row, placed[upper].port('e')[1])
            self.assertLess(row, placed[lower].port('c')[1])
        totem = drawn('totem_pole_pfc')[0].placed
        self.assertAlmostEqual(totem['L1'].y, totem['V1'].port('p')[1], places=3)
        self.assertGreater(totem['V1'].port('n')[1], totem['Q3'].port('s')[1])
        self.assertLess(totem['V1'].port('n')[1], totem['Q4'].port('d')[1])

    def test_last_part_of_a_path_between_two_midpoints_stands_between_their_lanes(self):
        for name, chain, closing in (('series_resonant_full_bridge', ('Lr', 'Cr'), 'R1'),
                                     ('half_bridge_split_link', ('L1',), 'R1')):
            with self.subTest(name):
                placed = drawn(name)[0].placed
                part = placed[closing]
                self.assertEqual(part.rot % 180, 0)                   # upright
                top = min(pt[1] for pt in part.ports.values())
                for ref in chain:
                    self.assertAlmostEqual(placed[ref].y, top, places=3)
                    self.assertLess(placed[ref].x, part.x)

    def test_part_feeding_a_midpoint_from_a_rail_row_is_on_the_middle_row(self):
        schematic, _ = drawn('boost_then_buck')
        l2, q2, d2 = (schematic.placed[r] for r in ('L2', 'Q2', 'D2'))
        self.assertGreater(l2.y, q2.port('s')[1])
        self.assertLess(l2.y, d2.port('k')[1])
        self.assertLess(schematic.placed['C1'].x, q2.x)               # DC link before its leg

    def test_split_link_supports_its_leg_and_is_a_leg_itself(self):
        plan = graph_analysis(circuit('boost_half_bridge_inverter'))
        self.assertEqual({leg for b in plan.blocks for leg in b.legs},
                         {('Q2', 'Q3', 'A'), ('C1', 'C2', 'M')})
        # the boost stage in front of it is a shunt switch and a series diode
        self.assertIn(('shunt_branch', ('Q1',)), [(b.motif, b.members) for b in plan.blocks])

    def test_doubler_capacitors_are_a_leg_fed_at_their_tap(self):
        plan = graph_analysis(circuit('voltage_doubler'))
        self.assertEqual({leg for b in plan.blocks for leg in b.legs},
                         {('D1', 'D2', 'A'), ('C1', 'C2', 'B')})
        placed = drawn('voltage_doubler')[0].placed
        self.assertAlmostEqual(placed['C1'].x, placed['C2'].x, places=3)
        self.assertLess(placed['V1'].x, placed['D1'].x)

    def test_a_tap_at_a_supply_terminal_is_not_a_leg(self):
        # Cc from the clamp node to the supply, C1 from the supply to the
        # return: in series across a rail pair, but tapped at the supply
        plan = graph_analysis(circuit('flyback_rcd_clamp'))
        self.assertFalse([b for b in plan.blocks if b.legs])

    def test_several_branches_between_two_midpoints_each_stand_in_order(self):
        placed = drawn('full_bridge_lcl_filter')[0].placed
        self.assertLess(placed['L1'].x, placed['C2'].x)
        self.assertLess(placed['C2'].x, placed['L2'].x)
        self.assertLess(placed['L2'].x, placed['R1'].x)
        row = placed['L1'].y
        self.assertAlmostEqual(placed['L2'].y, row, places=3)
        for ref in ('C2', 'R1'):
            self.assertEqual(placed[ref].rot % 180, 0)
            self.assertAlmostEqual(min(pt[1] for pt in placed[ref].ports.values()), row, places=3)
        self.assertAlmostEqual(placed['C2'].port('b')[1], placed['R1'].port('b')[1], places=3)

    def test_load_network_follows_the_whole_series_path(self):
        placed = drawn('lcc_resonant_inverter')[0].placed
        self.assertLess(placed['Ls'].x, placed['Cs'].x)
        self.assertLess(placed['Cs'].x, placed['Cp'].x)
        self.assertLess(placed['Cs'].x, placed['R1'].x)
        self.assertAlmostEqual(placed['Cp'].port('a')[1], placed['Cs'].y, places=3)

    def test_inductors_joined_at_the_supply_are_not_a_path_between_midpoints(self):
        placed = drawn('interleaved_buck')[0].placed
        self.assertEqual(placed['L1'].rot % 180, 90)
        self.assertEqual(placed['L2'].rot % 180, 90)

    def test_two_part_branch_to_the_return_is_one_stack_before_the_leg(self):
        schematic, _ = drawn('buck_damped_input_filter')
        placed = schematic.placed
        self.assertAlmostEqual(placed['Rd'].x, placed['Cd'].x, places=3)
        self.assertLess(placed['Rd'].y, placed['Cd'].y)
        self.assertLess(placed['Rd'].x, placed['Q1'].x)
        self.assertGreater(placed['Rd'].x, placed['Cf'].x)
        # joined by one straight wire down the stack
        points = {tuple(round(v, 3) for v in pt) for pts in schematic.paths['d'] for pt in pts}
        self.assertEqual(points, {tuple(round(v, 3) for v in placed['Rd'].port('b')),
                                  tuple(round(v, 3) for v in placed['Cd'].port('a'))})

    def test_parts_in_line_are_not_taken_for_a_stack(self):
        from aipe_sketch.synthetic import CIRCUITS as SYNTHETIC
        placed = Schematic.from_netlist(SYNTHETIC['series_rlc']()).placed
        self.assertEqual(placed['L1'].rot % 180, 90)                  # still in line

    def test_circuit_without_a_source_is_entered_from_its_interface(self):
        schematic, card = drawn('t_network')
        placed = schematic.placed
        self.assertLess(placed['IN'].x, placed['R1'].x)
        self.assertEqual(placed['R1'].port('a')[1], placed['IN'].port('t')[1])
        self.assertTrue(card.acceptable)

    def test_two_interfaces_never_stand_on_one_point(self):
        placed = drawn('lcl_three_terminals')[0].placed
        points = [placed[r].port('t') for r in ('IN', 'OUT', 'RET')]
        self.assertEqual(len(set(points)), 3)

    def test_battery_leads_end_on_the_wires(self):
        schematic, card = drawn('igbt_buck_battery')
        self.assertEqual(card.raw['wire_component_collision'], 0)
        self.assertTrue(card.acceptable)


class DrawingDefaults(unittest.TestCase):
    """What 0.3.0 draws differently on every circuit, the references included."""

    def render(self, netlist, **options):
        schematic = Schematic.from_netlist(netlist, **options)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'x.svg')
            schematic.render(path)
            root = ET.parse(path).getroot()
        circles = [(float(el.get('cx')), float(el.get('cy')), el.get('r'), el.get('style'))
                   for el in root.iter() if el.tag.endswith('circle')]
        return schematic, circles

    def test_open_gate_lead_ends_in_a_small_ring(self):
        from aipe_sketch.topologies import CIRCUITS
        schematic, circles = self.render(CIRCUITS['half_bridge']())
        rings = [c for c in circles if c[2] == '0.45']
        self.assertEqual(len(rings), 2)
        for gate, switch in (('G1', 'Q1'), ('G2', 'Q2')):
            x, y = schematic.placed[switch].port('g')
            ring = min(rings, key=lambda c: abs(c[0] - x) + abs(c[1] - y))
            self.assertAlmostEqual(ring[1], y, places=3)
            self.assertAlmostEqual(x - ring[0], 0.45, places=3)       # beyond the lead's end
            self.assertIn('fill:#ffffff', ring[3])
            self.assertIsNone(schematic.placed[gate].marker)          # not a boundary marker
        # the read-back is unaffected: the ring is not a wire
        self.assertEqual(validate.check(schematic.netlist, schematic.placed, schematic.paths), [])

    def test_bare_gate_leads_on_request(self):
        from aipe_sketch.topologies import CIRCUITS
        _, circles = self.render(CIRCUITS['half_bridge'](), gate_marks=False)
        self.assertFalse([c for c in circles if c[2] == '0.45'])

    def test_wired_gate_has_no_ring(self):
        n = Netlist('driven')
        n.add('V1', 'vsource')
        n.add('Q1', 'nmos')
        n.add('Rg', 'resistor')
        n.add('R1', 'resistor')
        n.add('DRV', 'terminal', interface='power')
        n.connect('P', 'V1.p', 'R1.a')
        n.connect('D', 'R1.b', 'Q1.d')
        n.connect('G', 'Q1.g', 'Rg.b')
        n.connect('X', 'Rg.a', 'DRV.t')
        n.connect('N', 'V1.n', 'Q1.s')
        schematic = Schematic.from_netlist(n)
        if not schematic.paths:
            schematic.route()
        schematic.resolve_markers()
        self.assertFalse([p for p in schematic.placed.values() if p.gate_mark])

    def test_reference_hangs_clear_of_a_switch_and_tee_dots_are_not_doubled(self):
        from aipe_sketch.topologies import CIRCUITS
        schematic, circles = self.render(CIRCUITS['half_bridge']())
        placed = schematic.placed
        self.assertAlmostEqual(placed['GND1'].x, placed['C1'].x, places=3)
        dots = [(c[0], c[1]) for c in circles if c[2] == '0.4']
        for switch, port in (('Q1', 'd'), ('Q2', 's')):
            x, y = placed[switch].port(port)
            self.assertFalse([d for d in dots if abs(d[0] - x) < 0.05 and abs(d[1] - y) < 0.05],
                             f'{switch}.{port} carries a second dot')
        # the tap of the leg, between the devices, keeps its dot
        tap = placed['VOUT'].port('t')[1]
        self.assertTrue([d for d in dots if abs(d[0] - placed['Q1'].x) < 0.05
                         and abs(d[1] - tap) < 0.05])

    def test_dot_stays_where_four_lines_meet(self):
        schematic = drawn('synchronous_boost')[0]
        self.assertEqual(Schematic._branches_at([[(0, 0), (4, 0)], [(2, 0), (2, 3)]], (2, 0)), 3)
        self.assertEqual(Schematic._branches_at([[(0, 0), (4, 0)], [(2, -3), (2, 3)]], (2, 0)), 4)
        self.assertEqual(Schematic._branches_at([[(0, 0), (2, 0)], [(2, 0), (2, 3)]], (2, 0)), 2)

    def test_rails_are_closer_when_only_upright_parts_stand_between_them(self):
        from aipe_sketch.synthetic import CIRCUITS as SYNTHETIC
        from aipe_sketch.topologies import CIRCUITS
        g = netroute.G

        def height(netlist):
            schematic = Schematic.from_netlist(netlist)
            return (schematic.plan.rows['dc_neg'] - schematic.plan.rows['dc_pos'])

        self.assertEqual(height(SYNTHETIC['series_rlc']()), 8)
        self.assertEqual(height(CIRCUITS['boost']()), 8)
        self.assertEqual(height(CIRCUITS['buck']()), 12)              # a leg needs the height
        self.assertEqual(height(circuit('flyback')), 12)             # so does a switch under a winding

    def test_interleaved_boost_is_drawn_like_a_boost(self):
        blocks = [(b.motif, b.members) for b in graph_analysis(circuit('interleaved_boost')).blocks]
        self.assertNotIn('bridge', [motif for motif, _ in blocks])
        placed = drawn('interleaved_boost')[0].placed
        for inductor, switch, diode in (('L1', 'Q1', 'D1'), ('L2', 'Q2', 'D2')):
            self.assertLess(placed['V1'].x, placed[inductor].x)
            self.assertLess(placed[inductor].x, placed[switch].x)
            self.assertLess(placed[switch].x, placed[diode].x)
            self.assertAlmostEqual(placed[inductor].y, placed[diode].y, places=3)
            self.assertLess(placed[inductor].y, placed[switch].port('d')[1])   # on the upper rail
        self.assertAlmostEqual(placed['L1'].x, placed['L2'].x, places=3)
        self.assertAlmostEqual(placed['Q1'].y, placed['Q2'].y, places=3)


class NewKinds(unittest.TestCase):
    def test_diode_family_is_laid_out_like_a_diode(self):
        placed = drawn('zener_regulator')[0].placed
        self.assertLess(placed['D1'].port('k')[1], placed['D1'].port('a')[1])  # cathode on the node
        self.assertEqual(placed['D1'].rot, 0)
        buck = graph_analysis(circuit('schottky_buck_fuse'))
        self.assertEqual([b.members for b in buck.blocks if b.motif == 'bridge'], [('Q1', 'D1')])

    def test_thyristor_legs_are_a_bridge_and_their_gates_end_in_rings(self):
        schematic, _ = drawn('thyristor_rectifier')
        plan = graph_analysis(circuit('thyristor_rectifier'))
        self.assertEqual({leg for b in plan.blocks for leg in b.legs},
                         {('T1', 'T2', 'a'), ('T3', 'T4', 'b')})
        schematic.resolve_markers()
        for gate, device in (('G1', 'T1'), ('G4', 'T4')):
            mark = schematic.placed[gate].gate_mark
            self.assertIsNotNone(mark)
            # the thyristor's gate lead leaves to the right, and so does the ring
            self.assertGreater(mark[0], schematic.placed[device].port('g')[0])
        # the load after a rectifier stands after the legs, not before them
        self.assertGreater(schematic.placed['L1'].x, schematic.placed['T3'].x)

    def test_fuse_label_stands_by_the_fuse(self):
        schematic, _ = drawn('schottky_buck_fuse')
        box = dict(schematic.labels)['F1']
        fuse = schematic.placed['F1']
        self.assertLess(abs((box[0] + box[2]) / 2 - fuse.x), 6.0)
        self.assertLess(abs((box[1] + box[3]) / 2 - fuse.y), 8.0)


class FlybackTransformer(unittest.TestCase):
    def test_secondary_dot_is_drawn_at_the_lower_end(self):
        schematic, _ = drawn('flyback')
        t1 = schematic.placed['T1']
        self.assertEqual(t1.kind, 'transformer')
        self.assertEqual(t1.symbol, '_transformer_secondary_reversed')
        self.assertLess(t1.port('p1')[1], t1.port('p2')[1])
        self.assertGreater(t1.port('s1')[1], t1.port('s2')[1])
        # the rectifier is on the top line, fed from the undotted terminal
        self.assertAlmostEqual(schematic.placed['D1'].y, t1.port('s2')[1], places=3)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'flyback.svg')
            schematic.render(path)
            root = ET.parse(path).getroot()
        dots = [el for el in root.iter() if el.tag.endswith('circle') and el.get('r') == '0.529']
        self.assertEqual(len(dots), 1)
        dot = (float(dots[0].get('cx')), float(dots[0].get('cy')))
        self.assertGreater(dot[0], schematic.placed['T1'].x)          # secondary side
        self.assertGreater(dot[1], schematic.placed['T1'].y)          # lower end
        self.assertLess(abs(dot[1] - schematic.placed['T1'].port('s1')[1]), 1.0)

    def test_switch_hangs_under_the_primary(self):
        placed = drawn('flyback')[0].placed
        self.assertAlmostEqual(placed['Q1'].port('d')[0], placed['T1'].port('p2')[0], places=3)
        self.assertGreater(placed['Q1'].port('d')[1], placed['T1'].port('p2')[1])

    def test_dot_at_the_drain_turns_the_symbol_over(self):
        t1 = drawn('flyback_dot_at_drain')[0].placed['T1']
        self.assertEqual((t1.rot, t1.mirror), (180, True))
        self.assertGreater(t1.port('p1')[1], t1.port('p2')[1])
        self.assertLess(t1.port('p1')[0], t1.port('s1')[0])           # sides unchanged

    def test_same_dots_use_the_sheet_symbol_unchanged(self):
        t1 = drawn('flyback_same_dots')[0].placed['T1']
        self.assertEqual((t1.symbol, t1.rot, t1.mirror), ('transformer', 0, False))

    def test_variant_is_not_a_kind(self):
        from aipe_sketch import symlib
        from aipe_sketch.parts import Registry
        from aipe_sketch.paths import master_path
        registry = Registry(symlib.load_shared(master_path())[1])
        self.assertNotIn('_transformer_secondary_reversed', registry.port_table())
        self.assertNotIn('_transformer_secondary_reversed', list(registry))
        self.assertEqual(sorted(registry['_transformer_secondary_reversed'].ports),
                         sorted(registry['transformer'].ports))
        self.assertEqual(registry['_transformer_secondary_reversed'].role, 'isolation')


class RotatedSourceMarks(unittest.TestCase):
    def test_polarity_marks_stay_inside_a_source_that_lies_on_its_side(self):
        schematic, _ = drawn('three_phase_source_load')
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 's.svg')
            schematic.render(path)
            root = ET.parse(path).getroot()
        marks = [(float(el.get('x')), float(el.get('y')), ''.join(el.itertext()))
                 for el in root.iter() if el.tag.endswith('text')
                 and ''.join(el.itertext()) in ('+', '\u2212')]
        self.assertEqual(len(marks), 6)
        for ref in ('Va', 'Vb', 'Vc'):
            part = schematic.placed[ref]
            near = [m for m in marks if abs(m[1] - part.y) < 2.0 and abs(m[0] - part.x) < 2.5]
            self.assertEqual(sorted(m[2] for m in near), ['+', '\u2212'], ref)
            plus = next(m for m in near if m[2] == '+')
            self.assertGreater(plus[0], part.x)                       # towards 'p'


class NotAcceptableIsSaid(unittest.TestCase):
    def test_strained_drawings_are_right_but_not_acceptable(self):
        for name in NOT_ACCEPTABLE:
            with self.subTest(name):
                schematic, card = drawn(name)
                self.assertEqual(validate.check(
                    schematic.netlist, schematic.placed, schematic.paths), [])
                self.assertTrue(schematic.rerouted_nets)
                self.assertFalse(card.acceptable)
                self.assertTrue(card.faults)

    def test_not_acceptable_is_refused_unless_forced(self):
        schematic, card = drawn('npc_leg')
        self.assertTrue(card.faults)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'x.svg')
            with self.assertRaises(RuntimeError):
                Schematic.from_netlist(circuit('npc_leg')).render(path)
            self.assertFalse(os.path.exists(path))
            Schematic.from_netlist(circuit('npc_leg')).render(path, force=True)
            self.assertTrue(os.path.exists(path))

    def test_every_rerouted_net_is_named_and_blocks_acceptance(self):
        """A net placed by the second pass was placed by a search, not by a
        layout rule; the drawing is right but is not handed over as good."""
        for name in REROUTED + NOT_ACCEPTABLE:
            with self.subTest(name):
                schematic, card = drawn(name)
                self.assertTrue(schematic.rerouted_nets)
                self.assertEqual(card.raw['tangled'], len(schematic.rerouted_nets))
                for net in schematic.rerouted_nets:
                    self.assertTrue([f for f in card.faults if f.startswith(
                        f'net {net} had to be led round other wires')], (net, card.faults))
                self.assertFalse(card.acceptable)

    def test_a_wire_hard_against_another_net_is_named(self):
        from aipe_sketch.pipeline import _runs_beside
        g = netroute.G
        self.assertTrue(_runs_beside(((0, 0), (4 * g, 0)), ((0, 0.5 * g), (4 * g, 0.5 * g))))
        self.assertFalse(_runs_beside(((0, 0), (4 * g, 0)), ((0, g), (4 * g, g))))
        self.assertFalse(_runs_beside(((0, 0), (g, 0)), ((0, 0.5 * g), (g, 0.5 * g))))
        self.assertFalse(_runs_beside(((0, 0), (4 * g, 0)), ((g, -g), (g, g))))


class ClampBesideAWinding(unittest.TestCase):
    def test_clamp_stands_beside_the_primary(self):
        schematic, card = drawn('flyback_rcd_clamp')
        placed = schematic.placed
        t1, q1 = placed['T1'], placed['Q1']
        for part in ('Cc', 'Rc'):
            self.assertLess(placed[part].x, t1.x)
            self.assertGreater(placed[part].x, placed['C1'].x)
            # between the supply row and the row of the winding's foot
            self.assertAlmostEqual(placed[part].port('a')[1], t1.port('p1')[1], places=3)
            self.assertAlmostEqual(placed[part].port('b')[1], t1.port('p2')[1], places=3)
        dc = placed['Dc']
        self.assertAlmostEqual(dc.x, placed['Rc'].x, places=3)
        self.assertEqual(dc.port('k'), placed['Rc'].port('b'))      # joined directly
        self.assertGreater(dc.port('a')[1], dc.port('k')[1])
        # the diode reaches the switched node between the winding and the switch
        self.assertLessEqual(dc.port('a')[1], q1.port('d')[1] + 1e-3)
        self.assertGreater(dc.port('a')[1], t1.port('p2')[1])
        self.assertAlmostEqual(q1.port('d')[0], t1.port('p2')[0], places=3)

    def test_other_parts_on_the_switched_node_are_not_taken_for_a_clamp(self):
        data = circuit('flyback_rcd_clamp').to_dict()
        data['components'].append({'ref': 'Cx', 'kind': 'cap', 'ports': ['a', 'b'],
                                   'role': None, 'interface': None, 'attrs': {}})
        data['nets']['CL'].append('Cx.a')
        data['nets']['RTN'].append('Cx.b')          # the clamp node is no longer a clamp's own
        schematic = Schematic.from_netlist(Netlist.from_dict(data))
        if not schematic.paths:
            schematic.route()
        self.assertEqual(validate.check(schematic.netlist, schematic.placed, schematic.paths), [])


class Rerouting(unittest.TestCase):
    def test_rerouted_nets_never_touch_another_net(self):
        for name in REROUTED + NOT_ACCEPTABLE:
            with self.subTest(name):
                schematic, _ = drawn(name)
                self.assertTrue(schematic.rerouted_nets)
                self.assertEqual(netroute.conflicts(
                    schematic.netlist, schematic.placed, schematic.paths), [])
                segments = {net: [s for pts in wires for s in path_segments(pts)]
                            for net, wires in schematic.paths.items()}
                names = sorted(segments)
                for i, a in enumerate(names):
                    for b in names[i + 1:]:
                        self.assertFalse(any(_segments_connect(s, t)
                                             for s in segments[a] for t in segments[b]),
                                         f'{a} touches {b}')
                self.assertEqual(validate.check(
                    schematic.netlist, schematic.placed, schematic.paths), [])

    def test_conflicts_names_both_nets_of_a_short(self):
        schematic, _ = drawn('voltage_divider')
        self.assertEqual(netroute.conflicts(
            schematic.netlist, schematic.placed, schematic.paths), [])
        paths = dict(schematic.paths)
        a = schematic.placed['V1'].port('p')
        b = schematic.placed['V1'].port('n')
        paths['A'] = list(paths['A']) + [[a, b]]          # a wire from A onto N
        self.assertEqual(netroute.conflicts(schematic.netlist, schematic.placed, paths),
                         ['A', 'N'])
        self.assertTrue(validate.check(schematic.netlist, schematic.placed, paths))

    def test_reference_circuits_need_no_rerouting(self):
        from aipe_sketch.synthetic import CIRCUITS as SYNTHETIC
        from aipe_sketch.topologies import CIRCUITS
        for name, build in {**CIRCUITS, **SYNTHETIC}.items():
            with self.subTest(name):
                schematic = Schematic.from_netlist(build())
                if not schematic.paths:
                    schematic.route()
                self.assertEqual(schematic.rerouted_nets, ())


class _Part:
    """The little of a placed part the second routing pass reads."""

    class spec:
        is_terminal = False

    interface = None

    def __init__(self, ports, bbox):
        self.ports, self.bbox = ports, bbox

    def port(self, name):
        return self.ports[name]


class _Nets:
    def __init__(self, nets):
        self.nets = nets


G = netroute.G


class Lattice(unittest.TestCase):
    """The routing rules, on hand-made geometry."""

    def two_points(self, a, b, others=None, wires=None, bodies=()):
        placed = {'A': _Part({'t': a}, (a[0], a[1], a[0], a[1])),
                  'B': _Part({'t': b}, (b[0], b[1], b[0], b[1]))}
        nets = {'N': [('A', 't'), ('B', 't')]}
        for i, pt in enumerate(others or ()):
            placed[f'O{i}'] = _Part({'t': pt}, (pt[0], pt[1], pt[0], pt[1]))
            nets.setdefault('F', []).append((f'O{i}', 't'))
        for i, box in enumerate(bodies):
            placed[f'BODY{i}'] = _Part({}, box)
        paths = {'F': [list(w) for w in (wires or ())], 'N': []}
        return netroute.reroute(_Nets(nets), placed, paths, ['N'])

    def test_crosses_a_foreign_wire_straight_through(self):
        wire = [(-4 * G, 2 * G), (4 * G, 2 * G)]
        result = self.two_points((0.0, 0.0), (0.0, 4 * G), wires=[wire],
                                 others=[wire[0], wire[1]])
        self.assertEqual(result['N'], [[(0.0, 0.0), (0.0, 4 * G)]])
        (segment,) = path_segments(result['N'][0])
        self.assertFalse(_segments_connect(segment, tuple(wire)))

    def test_never_ends_on_or_runs_along_a_foreign_wire(self):
        # the goal lies beyond a wire that the path may cross but not follow
        wire = [(0.0, 2 * G), (6 * G, 2 * G)]
        result = self.two_points((2 * G, 0.0), (4 * G, 4 * G), wires=[wire],
                                 others=[wire[0], wire[1]])
        for pts in result['N']:
            for segment in path_segments(pts):
                self.assertFalse(_segments_connect(segment, tuple(wire)))
            for corner in pts[1:-1]:
                self.assertNotAlmostEqual(corner[1], 2 * G, places=3)

    def test_a_crossing_is_passed_straight_and_is_no_place_to_turn_or_join(self):
        lines = [k * G for k in range(-3, 4)]
        lattice = netroute._Lattice(lines, lines)
        lattice.add_wire(((-2 * G, 0.0), (2 * G, 0.0)))
        node = lattice.node((0.0, 0.0))
        down = (0, 1)
        self.assertEqual([(nxt, heading) for nxt, heading, _ in lattice.neighbours(node, down)],
                         [((node[0], node[1] + 1), down)])
        self.assertFalse(lattice.joinable(node))
        # along the wire, and at its ends, nothing may pass at all
        end = lattice.node((2 * G, 0.0))
        self.assertEqual(list(lattice.neighbours(end, down)), [])
        before = lattice.node((-G, -G))
        self.assertNotIn(lattice.node((-G, 0.0)),
                         [nxt for nxt, _, _ in lattice.neighbours(lattice.node((-2 * G, 0.0)), None)])
        self.assertIn(lattice.node((-G, 0.0)),
                      [nxt for nxt, _, _ in lattice.neighbours(before, down)])

    def test_goes_round_a_body_and_a_foreign_port(self):
        body = (-G, G, G, 3 * G)
        result = self.two_points((0.0, 0.0), (0.0, 4 * G), bodies=[body],
                                 others=[(2 * G, 2 * G), (2 * G, 3 * G)])
        from aipe_sketch.router import seg_penetrates
        for pts in result['N']:
            for segment in path_segments(pts):
                self.assertFalse(seg_penetrates(segment, body))
                self.assertFalse(validate._on_segment((2 * G, 2 * G), segment))
                self.assertFalse(validate._on_segment((2 * G, 3 * G), segment))

    def test_no_route_is_reported_not_invented(self):
        # the goal is fenced in by a closed foreign loop it may only cross:
        # crossing is allowed, so make the fence two wires thick at a corner
        # by putting a foreign port on every way in
        goal = (0.0, 0.0)
        ring = [(G, 0.0), (-G, 0.0), (0.0, G), (0.0, -G)]
        result = self.two_points((6 * G, 0.0), goal, others=ring)
        self.assertIsNone(result)

    def test_multi_terminal_net_is_one_tree(self):
        placed = {name: _Part({'t': pt}, (pt[0], pt[1], pt[0], pt[1]))
                  for name, pt in (('A', (0.0, 0.0)), ('B', (6 * G, 0.0)),
                                   ('C', (3 * G, 4 * G)))}
        nets = {'N': [('A', 't'), ('B', 't'), ('C', 't')]}
        result = netroute.reroute(_Nets(nets), placed, {'N': []}, ['N'])

        class Circuit:
            def partition(self):
                return {frozenset([('A', 't'), ('B', 't'), ('C', 't')])}

        self.assertEqual(validate.check(Circuit(), placed, result), [])


class ReferenceCircuitsAsCircuitIR(unittest.TestCase):
    def test_each_is_valid_acceptable_and_drawn_by_rules(self):
        from aipe_sketch import reference
        self.assertEqual(len(reference.CIRCUITS), 10)
        for name, build in reference.CIRCUITS.items():
            with self.subTest(name):
                schematic = Schematic.from_netlist(build())
                if not schematic.paths:
                    schematic.route()
                    schematic.build_labels()
                self.assertEqual(schematic.rerouted_nets, ())
                self.assertTrue(schematic.evaluate().acceptable)

    def test_ir_only_writes_the_stored_document(self):
        from aipe_sketch import cli, reference
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(cli.main(['examples', 'flyback', '--ir-only', '-o', tmp, '--json']), 0)
            with open(os.path.join(tmp, 'flyback.json'), encoding='utf-8') as fh:
                written = json.load(fh)
        self.assertEqual(written, reference.CIRCUITS['flyback']().to_dict())
        self.assertEqual(written['name'], 'Flyback Converter')


class TrackedDrawings(unittest.TestCase):
    def test_every_reference_circuit_matches_its_tracked_drawing(self):
        """A layout change that alters a reference drawing must be deliberate:
        regenerate ``out/<name>.svg`` and say so in the changelog."""
        from aipe_sketch.cli import _catalogue
        self.assertEqual(len(_catalogue()), 24)
        with tempfile.TemporaryDirectory() as tmp:
            for name, build in _catalogue().items():
                with self.subTest(name):
                    path = os.path.join(tmp, name + '.svg')
                    Schematic.from_netlist(build()).render(path)
                    with open(path, 'rb') as a, \
                            open(os.path.join(ROOT, 'out', name + '.svg'), 'rb') as b:
                        self.assertEqual(a.read().replace(b'\r\n', b'\n'),
                                         b.read().replace(b'\r\n', b'\n'))


if __name__ == '__main__':
    unittest.main()
