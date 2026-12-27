"""Single-line diagrams: buses, elements and devices in, a drawing whose
lines read back as that network out, or nothing written."""
import copy
import json
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from aipe_sketch.diagrams import canvas, single_line, single_line_check
from test_cli import TempDir, run_json

FEEDER = {
    'version': 1, 'diagram': 'single_line', 'name': 'Feeder',
    'buses': [{'name': 'B1', 'label': '110 kV'}, {'name': 'B2', 'label': '20 kV'}],
    'elements': [
        {'name': 'Grid', 'kind': 'grid', 'at': 'B1'},
        {'name': 'T1', 'kind': 'transformer', 'between': ['B1', 'B2'], 'note': '40 MVA'},
        {'name': 'Q1', 'kind': 'breaker', 'in': 'T1', 'side': 'B1', 'label': 'Q1'},
        {'name': 'Q2', 'kind': 'breaker', 'in': 'T1', 'side': 'B2'},
        {'name': 'F1', 'kind': 'load', 'at': 'B2'},
        {'name': 'QS', 'kind': 'disconnector', 'in': 'F1'},
        {'name': 'Q3', 'kind': 'breaker', 'in': 'F1'},
    ],
}
RING = {
    'version': 1, 'diagram': 'single_line',
    'buses': [{'name': '1'}, {'name': '2'}, {'name': '3'}],
    'elements': [
        {'name': 'G', 'kind': 'generator', 'at': '1'},
        {'name': 'a', 'kind': 'line', 'between': ['1', '2']},
        {'name': 'b', 'kind': 'line', 'between': ['1', '3']},
        {'name': 'c', 'kind': 'line', 'between': ['2', '3']},
        {'name': 'd', 'kind': 'load', 'at': '3'},
    ],
}


def drawn(document=FEEDER, **options):
    model, problems = single_line.check(copy.deepcopy(document))
    assert not problems, problems
    layout = single_line.Layout(model, **options)
    return model, layout, single_line.draw(layout)


def problems_of(**changes):
    document = copy.deepcopy(FEEDER)
    document.update(changes)
    return '\n'.join(single_line.check(document)[1])


class Description(unittest.TestCase):
    def test_problems_name_the_part_and_the_rule(self):
        elements = FEEDER['elements']
        cases = [
            ([{'name': 'X', 'kind': 'widget', 'at': 'B1'}], "element 'X': unknown kind 'widget'"),
            ([{'name': 'X', 'kind': 'load', 'at': 'B9'}],
             "element 'X': a load stands at one bus; \"at\" names 'B9', which is not a bus"),
            ([{'name': 'X', 'kind': 'line', 'between': ['B1', 'B1']}],
             "element 'X': a line lies between two different buses"),
            ([{'name': 'X', 'kind': 'breaker', 'in': 'T9'}],
             "\"in\" names 'T9', which is not an element at or between buses"),
            ([{'name': 'X', 'kind': 'breaker', 'in': 'T1'}],
             "'T1' lies between 'B1' and 'B2'; \"side\" must name one of them, not None"),
            ([{'name': 'X', 'kind': 'load', 'at': 'B1', 'x': 4}], "unknown field(s) ['x'] for a load"),
            ([{'name': 'T1', 'kind': 'load', 'at': 'B1'}], "element 'T1': the name is used twice"),
            ([{'name': 'X', 'kind': 'converter', 'between': ['B1', 'B2'], 'supply': ['dc', '~']}],
             'a converter lies between an AC and a DC bus'),
        ]
        for extra, sentence in cases:
            with self.subTest(sentence):
                self.assertIn(sentence, problems_of(elements=elements + extra))
        self.assertIn("unknown field(s) ['where']", problems_of(where='top'))

    def test_bus_kinds_say_what_may_stand_where(self):
        buses = [{'name': 'B1'}, {'name': 'B2', 'kind': 'dc'}]
        cases = [
            ([{'name': 'L', 'kind': 'line', 'between': ['B1', 'B2']}],
             "a line cannot lie between 'B1' (AC) and 'B2' (DC); only a converter joins"),
            ([{'name': 'P', 'kind': 'pv', 'at': 'B1'}], "a pv stands at a DC bus; 'B1' is an AC bus"),
            ([{'name': 'G', 'kind': 'generator', 'at': 'B2'}],
             "a generator stands at an AC bus; 'B2' is a DC bus"),
            ([{'name': 'C', 'kind': 'converter', 'between': ['B1', 'B2'], 'supply': ['=', '~']}],
             'does not agree with its buses (AC, DC)'),
            ([{'name': 'T', 'kind': 'transformer_3w', 'between': ['B1', 'B2']}],
             'a three-winding transformer is not yet drawn in this version'),
            ([{'name': 'Q', 'kind': 'breaker', 'in': 'N', 'state': 'tripped'}],
             'state must be "closed" (the default) or "open"'),
            ([{'name': 'X', 'kind': 'load', 'at': 'B3'}], "\"at\" names 'B3', which is not a bus"),
            ([{'name': 'L', 'kind': 'line', 'between': ['B1', 'B3']}],
             "element 'L': \"between\" names 'B3', which is not a bus"),
            ([{'name': 'C', 'kind': 'converter', 'between': ['B1', 'B4']}],
             "\"between\" names 'B4', which is not a bus"),
        ]
        base = [{'name': 'N', 'kind': 'grid', 'at': 'B1'}]
        for extra, sentence in cases:
            with self.subTest(sentence):
                text = '\n'.join(single_line.check({
                    'version': 1, 'diagram': 'single_line', 'buses': buses,
                    'elements': base + extra})[1])
                self.assertIn(sentence, text)
        model, problems = single_line.check({
            'version': 1, 'diagram': 'single_line', 'buses': buses,
            'elements': base + [{'name': 'C', 'kind': 'converter', 'between': ['B1', 'B2']}]})
        self.assertEqual(problems, [])
        self.assertEqual(model['elements'][1]['supply'], ['~', '='])     # from the bus kinds

    def test_what_the_description_says_is_connected(self):
        model, _ = single_line.check(copy.deepcopy(FEEDER))
        nodes = single_line.connectivity(model)
        b1 = next(ends for ends, bus in nodes if bus == 'B1')
        self.assertEqual(b1, frozenset({('element', 0, 0), ('device', 0, 0)}))   # Grid, Q1
        # Q1's far end meets the first end of T1; F1 is reached through QS then Q3
        self.assertIn((frozenset({('device', 0, 1), ('element', 1, 0)}), None), nodes)
        self.assertIn((frozenset({('device', 2, 1), ('device', 3, 0)}), None), nodes)
        self.assertIn((frozenset({('device', 3, 1), ('element', 2, 0)}), None), nodes)
        self.assertEqual(len(nodes), 2 + 4)


class Placement(unittest.TestCase):
    def test_the_fed_bus_lies_below_the_feeding_one_under_its_branch(self):
        _, layout, _ = drawn()
        self.assertEqual(layout.level, {'B1': 0, 'B2': 1})
        self.assertLess(layout.bar_y['B1'], layout.bar_y['B2'])
        t1 = next(p for p in layout.parts if p.ref == ('element', 1))
        self.assertTrue(layout.bar_x['B2'][0] <= t1.x <= layout.bar_x['B2'][1])
        self.assertTrue(layout.bar_y['B1'] < t1.y < layout.bar_y['B2'])

    def test_what_feeds_stands_above_and_the_rest_hangs_below(self):
        _, layout, _ = drawn()
        by = {p.ref: p for p in layout.parts}
        self.assertLess(by[('element', 0)].y, layout.bar_y['B1'])                # the network
        self.assertGreater(by[('element', 2)].y, layout.bar_y['B2'])             # the feeder

    def test_devices_stand_in_order_from_their_bus(self):
        _, layout, _ = drawn()
        by = {p.ref: p for p in layout.parts}
        ys = [by[('device', 0)].y, by[('element', 1)].y, by[('device', 1)].y]    # Q1, T1, Q2
        self.assertEqual(ys, sorted(ys))
        ys = [by[('device', 2)].y, by[('device', 3)].y, by[('element', 2)].y]    # QS, Q3, F1
        self.assertEqual(ys, sorted(ys))

    def test_a_branch_that_closes_a_ring_is_led_round(self):
        with open(os.path.join(ROOT, 'tests', 'fixtures', 'diagrams',
                               'single_line_double_feed.json'), encoding='utf-8') as fh:
            model, layout, svg = drawn(json.load(fh))
        self.assertEqual(len(layout.links) + len(layout.ties), 0)      # a tree: nothing to lead
        with open(os.path.join(ROOT, 'tests', 'fixtures', 'diagrams',
                               'single_line_five_bus_mesh.json'), encoding='utf-8') as fh:
            model, layout, svg = drawn(json.load(fh))
        self.assertTrue(layout.links)                                  # led round by search
        self.assertEqual(single_line_check.read_back(model, svg)[0], [])

    def test_a_tie_between_two_bars_of_one_level_runs_straight_between_them(self):
        model, layout, svg = drawn(RING)
        self.assertEqual(layout.level, {'1': 0, '2': 1, '3': 1})
        self.assertEqual(layout.ties, {3: ('2', '3')})
        y = layout.bar_y['2']
        self.assertEqual(layout.bar_y['3'], y)
        tie = next(p for p in layout.parts if p.ref == ('element', 3))
        self.assertTrue(tie.flat)
        self.assertEqual(tie.y, y)
        self.assertTrue(layout.bar_x['2'][1] <= tie.x <= layout.bar_x['3'][0])
        self.assertEqual(single_line_check.read_back(model, svg)[0], [])
        # with its switchgear in the run, in order from the first bar
        example = single_line.examples()['single_line_substation_bus_section']
        model, layout, svg = drawn(example)
        flat = sorted((p.x, layout.model['devices' if p.ref[0] == 'device' else 'elements']
                       [p.ref[1]]['name']) for p in layout.parts if p.flat)
        self.assertEqual([name for _, name in flat], ['QT', 'Tie'])
        self.assertEqual(single_line_check.read_back(model, svg)[0], [])

    def test_a_converter_between_two_buses_of_one_kind_is_refused(self):
        text = '\n'.join(single_line.check({
            'version': 1, 'diagram': 'single_line', 'buses': [{'name': 'a'}, {'name': 'b'}],
            'elements': [{'name': 'N', 'kind': 'grid', 'at': 'a'},
                         {'name': 'C', 'kind': 'converter', 'between': ['a', 'b']}]})[1])
        self.assertIn("a converter lies between an AC and a DC bus; 'a' and 'b' are both AC", text)

    def test_a_second_branch_to_the_bus_below_drops_straight(self):
        with open(os.path.join(ROOT, 'tests', 'fixtures', 'diagrams',
                               'single_line_two_transformers_parallel.json'),
                  encoding='utf-8') as fh:
            model, layout, svg = drawn(json.load(fh))
        t2 = next(p for p in layout.parts if p.ref == ('element', 2))
        self.assertTrue(layout.bar_x['L'][0] <= t2.x <= layout.bar_x['L'][1])
        for wire in layout.wires:                       # every line of it is upright
            self.assertEqual(len({x for x, _ in wire}), 1)
        self.assertEqual(single_line_check.read_back(model, svg)[0], [])

    def test_nothing_hangs_straight_under_the_line_that_comes_in(self):
        _, layout, _ = drawn(RING)
        for bus in ('2', '3'):
            coming = [w[-1][0] for w in layout.wires if w[-1][1] == layout.bar_y[bus]
                      and w[0][1] < layout.bar_y[bus]]
            leaving = [w[0][0] for w in layout.wires if w[0][1] == layout.bar_y[bus]
                       and w[-1][1] > layout.bar_y[bus]]
            self.assertFalse(set(coming) & set(leaving), bus)


class ReadBack(unittest.TestCase):
    def test_a_faithful_drawing_passes_and_says_what_was_checked(self):
        model, _, svg = drawn()
        faults, checked = single_line_check.read_back(model, svg)
        self.assertEqual(faults, [])
        self.assertEqual(checked['busbars'], 2)
        self.assertEqual(checked['terminals'], 12)
        self.assertEqual(checked['nodes'], 6)

    def _spoil(self, pattern, replacement, document=FEEDER):
        model, _, svg = drawn(document)
        spoiled, n = re.subn(pattern, replacement, svg, count=1, flags=re.S)
        self.assertEqual(n, 1, pattern)
        return '\n'.join(single_line_check.read_back(model, spoiled)[0])

    def test_a_missing_line_is_found(self):
        text = self._spoil(r'<path [^>]*class="wire" />', '')
        self.assertRegex(text, 'described with|described as joined; not drawn so')

    def test_a_line_that_stops_short_is_found(self):
        text = self._spoil(r'(<path d="M [-\d.]+,[-\d.]+ L [-\d.]+,)([-\d.]+)("[^>]*class="wire")',
                           lambda m: f'{m.group(1)}{float(m.group(2)) - 0.6}{m.group(3)}')
        self.assertIn('a line ends in the open', text)

    def test_a_symbol_drawn_the_wrong_way_round_is_found(self):
        # exchange the two leads of the transformer: its first end now faces B2
        text = self._spoil(
            r'(<g id="element-1" class="symbol">)(<path [^>]*class="lead" />)(<path [^>]*class="lead" />)',
            r'\1\3\2')
        self.assertIn('T1 (its end towards B1)', text)
        self.assertIn('not drawn so', text)

    def test_a_missing_symbol_is_found(self):
        text = self._spoil(r'<g id="device-1" class="symbol">.*?</g>', '')
        self.assertIn("element 'Q2' is not drawn", text)

    def test_two_bars_joined_by_a_plain_line_are_found(self):
        model, layout, svg = drawn()
        a = layout.mm((layout.bar_x['B1'][1], layout.bar_y['B1']))
        b = layout.mm((layout.bar_x['B1'][1], layout.bar_y['B2']))
        extra = (f'<path d="M {a[0]},{a[1]} L {b[0]},{b[1]}" class="wire" style="fill:none" />')
        spoiled = svg.replace('<g id="element-0"', extra + '<g id="element-0"', 1)
        text = '\n'.join(single_line_check.read_back(model, spoiled)[0])
        self.assertRegex(text, 'busbars B1 and B2 are joined by a plain line|ends in the open')

    def test_a_shortened_bar_drops_what_hung_from_it(self):
        text = self._spoil(r'(<path d="M [-\d.]+,[-\d.]+ L )([-\d.]+)(,[-\d.]+"[^>]*id="bus-1")',
                           lambda m: f'{m.group(1)}{float(m.group(2)) - 60}{m.group(3)}')
        self.assertIn("busbar 'B2': described with", text)

    def test_a_label_on_the_wrong_symbol_is_found(self):
        text = self._spoil(r'>40<', '>63<')
        self.assertIn("element 'T1' does not carry its label '40 MVA'", text)

    def test_every_try_from_the_fixtures_reads_back(self):
        folder = os.path.join(ROOT, 'tests', 'fixtures', 'diagrams')
        names = sorted(n for n in os.listdir(folder) if n.startswith('single_line_'))
        self.assertEqual(len(names), 12)
        for name in names:
            with self.subTest(name):
                with open(os.path.join(folder, name), encoding='utf-8') as fh:
                    document = json.load(fh)
                if name == 'single_line_wind_farm_collector.json':
                    # written before buses had a kind: a battery straight at an AC bus
                    self.assertIn("a battery stands at a DC bus; 'col' is an AC bus",
                                  '\n'.join(single_line.check(document)[1]))
                    continue
                model, _, svg = drawn(document)
                self.assertEqual(single_line_check.read_back(model, svg)[0], [])

    def test_the_state_of_a_switch_is_drawn_and_read_back(self):
        document = copy.deepcopy(FEEDER)
        document['elements'][2]['state'] = 'open'             # Q1
        document['elements'][5]['state'] = 'open'             # QS
        model, _, svg = drawn(document)
        self.assertEqual(single_line_check.read_back(model, svg)[0], [])
        closed, _, closed_svg = drawn()
        # the same drawing read against the other description: the states differ
        text = '\n'.join(single_line_check.read_back(closed, svg)[0])
        self.assertIn("element 'Q1' is described closed and drawn open", text)
        self.assertIn("element 'QS' is described closed and drawn open", text)
        text = '\n'.join(single_line_check.read_back(model, closed_svg)[0])
        self.assertIn("element 'Q1' is described open and drawn closed", text)
        # the conductors are the same whatever the state
        self.assertEqual(single_line.connectivity(model), single_line.connectivity(closed))


class Symbols(unittest.TestCase):
    def test_every_kind_has_a_symbol_with_as_many_ends_as_it_connects(self):
        for kind in single_line.SHUNT:
            self.assertEqual(len(single_line.SYMBOLS[kind]['leads']), 1, kind)
        for kind in single_line.SERIES + single_line.DEVICES:
            self.assertEqual(len(single_line.SYMBOLS[kind]['leads']), 2, kind)
        for kind, symbol in single_line.SYMBOLS.items():
            self.assertEqual(symbol['leads'][0][0], (0, -2), kind)       # ends on the grid
            if len(symbol['leads']) == 2:
                self.assertEqual(symbol['leads'][1][0], (0, 2), kind)

    def test_symbols_are_plain_strokes_drawn_here(self):
        _, _, svg = drawn()
        self.assertNotIn('<use', svg)                # nothing from the symbol sheet
        self.assertNotIn('<image', svg)

    def test_a_converter_shows_the_supply_on_each_side(self):
        document = {'version': 1, 'diagram': 'single_line',
                    'buses': [{'name': 'ac'}, {'name': 'dc', 'kind': 'dc'}],
                    'elements': [{'name': 'N', 'kind': 'grid', 'at': 'ac'},
                                 {'name': 'C', 'kind': 'converter', 'between': ['ac', 'dc'],
                                  'supply': ['3~', '=']},
                                 {'name': 'B', 'kind': 'battery', 'at': 'dc'}]}
        model, layout, svg = drawn(document)
        group = canvas.by_id(canvas.parse(svg))['element-1']
        marks = [(float(t.get('y')), canvas.text_of(t)) for t in canvas.children(group, 'text')]
        self.assertEqual([text for _, text in sorted(marks)], ['3~', '='])     # AC side on top
        self.assertEqual(single_line_check.read_back(model, svg)[0], [])


class Editions(TempDir):
    def test_report_form_light_style_and_narrow_edition(self):
        path = self.write('s.json', FEEDER)
        status, report = run_json('render', path, '-o', self.dir, '--narrow', '--style', 'light')
        self.assertEqual(status, 0)
        self.assertEqual(report['diagram'], 'single_line')
        self.assertEqual(report['read_back']['status'], 'passed')
        self.assertEqual(report['description']['buses'], 2)
        self.assertTrue(report['narrow']['fits'])
        self.assertGreaterEqual(report['narrow']['text_px'], 10.95)        # labels
        self.assertGreaterEqual(report['narrow']['small_text_px'], 9.0)    # notes
        self.assertEqual(report['layout']['levels'], {'B1': 0, 'B2': 1})
        with open(report['outputs']['svg'], encoding='utf-8') as fh:
            self.assertNotIn('#000000', fh.read())

    def test_a_network_too_wide_for_the_column_is_refused(self):
        path = self.write('s.json', single_line.examples()['single_line_dc_plant'])
        status, report = run_json('render', path, '-o', self.dir, '--narrow')
        self.assertEqual(status, 1)
        self.assertIn('too wide for a column of 390 px', report['error'])
        self.assertIn('under 11 px', report['error'])
        self.assertLess(report['narrow']['text_px'], 11.0)                 # the measured size
        self.assertEqual([f for f in os.listdir(self.dir) if f.endswith('.svg')], [])

    def test_nothing_is_written_when_the_read_back_fails(self):
        from unittest import mock
        model, _ = single_line.check(copy.deepcopy(FEEDER))
        with mock.patch.object(single_line_check, 'read_back', return_value=(['made up'], {})):
            report = single_line.render(model, self.dir, 'x')
        self.assertEqual(report['status'], 'failed')
        self.assertEqual(os.listdir(self.dir), ['x.report.json'])

    def test_kinds_lists_what_a_description_may_hold(self):
        _, rows = run_json('kinds', '--diagram', 'single_line')
        self.assertEqual(len(rows), 4)
        self.assertIn('breaker', rows[3]['meaning'])
        self.assertIn('state', rows[3]['fields'])


class TrackedSingleLineDrawings(unittest.TestCase):
    def test_every_example_reads_back_and_matches_its_tracked_drawing(self):
        examples = single_line.examples()
        self.assertEqual(len(examples), 4)
        for name, document in examples.items():
            with self.subTest(name):
                model, _, svg = drawn(document)
                self.assertEqual(single_line_check.read_back(model, svg)[0], [])
                with open(os.path.join(ROOT, 'out', name + '.svg'), 'rb') as fh:
                    self.assertEqual(svg.encode('utf-8'), fh.read().replace(b'\r\n', b'\n'))


if __name__ == '__main__':
    unittest.main()
