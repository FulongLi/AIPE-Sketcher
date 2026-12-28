"""Block diagrams: blocks, summing points and signals in, a drawing whose
arrows read back as those signals out, or nothing written."""
import copy
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from aipe_sketch.diagrams import block, block_check, canvas
from aipe_sketch.diagrams.ortho import Grid
from test_cli import TempDir, run_json

N = None
LOOP = {
    'version': 1, 'diagram': 'block', 'name': 'Loop with a sensor',
    'blocks': [{'name': 's', 'kind': 'sum'}, {'name': 'C', 'label': 'C(s)'},
               {'name': 'G', 'label': 'G(s)'}, {'name': 'H', 'label': 'H(s)', 'sub': 'sensor'}],
    'signals': [
        {'name': 'r', 'from': N, 'to': [{'block': 's', 'sign': '+'}]},
        {'name': 'e', 'from': 's', 'to': ['C']},
        {'name': 'u', 'from': 'C', 'to': ['G']},
        {'name': 'y', 'from': 'G', 'to': [N, 'H']},
        {'name': 'y_m', 'from': 'H', 'to': [{'block': 's', 'sign': '-'}]},
    ],
}


def drawn(document=LOOP, **options):
    model, problems = block.check(copy.deepcopy(document))
    assert not problems, problems
    layout = block.Layout(model, **options)
    return model, layout, block.draw(layout)


def problems_of(document=LOOP, **changes):
    document = copy.deepcopy(document)
    document.update(changes)
    return '\n'.join(block.check(document)[1])


class Description(unittest.TestCase):
    def test_problems_name_the_part_and_the_rule(self):
        blocks, signals = LOOP['blocks'], LOOP['signals']
        cases = [
            (dict(blocks=blocks + [{'name': 'C'}]), "block 'C': the name is used twice"),
            (dict(blocks=blocks + [{'name': 'X', 'kind': 'delay'}]),
             "block 'X': kind must be one of block, sum, gain, limiter"),
            (dict(blocks=blocks + [{'name': 'X'}]), "block 'X': drives no signal"),
            (dict(blocks=blocks + [{'name': 'X', 'x': 3}]), "unknown field(s) ['x']"),
            (dict(signals=signals + [{'name': 'z', 'from': 'G', 'to': [N]}]),
             "signal 'z': 'G' already drives signal 'y'; a block has one output"),
            (dict(signals=signals[:4] + [{'from': 'H', 'to': ['s']}]), None),
            (dict(signals=signals[:4] + [{'from': 'H', 'to': [{'block': 's', 'sign': 'x'}]}]),
             "the signal from 'H': its sign at 's' must be \"+\" or \"-\""),
            (dict(signals=signals[:4] + [{'from': 'H', 'to': [{'block': 'C', 'sign': '+'}]}]),
             "a sign is given at 'C', which is not a summing point"),
            (dict(signals=signals[:4] + [{'from': 'H', 'to': ['nobody']}]),
             "goes to 'nobody', which is not a block"),
            (dict(signals=signals[:4] + [{'from': 'H', 'to': ['H']}]),
             "goes straight back into 'H'"),
            (dict(signals=signals[:4]), "block 'H': drives no signal"),
            (dict(where='left'), "unknown field(s) ['where']; a description says what"),
        ]
        for changes, sentence in cases:
            with self.subTest(sentence):
                text = problems_of(**changes)
                if sentence is None:
                    self.assertEqual(text, '')           # a sign defaults to plus
                else:
                    self.assertIn(sentence, text)

    def test_a_summing_point_takes_two_or_three_signals(self):
        text = problems_of(signals=LOOP['signals'][:4] + [{'from': 'H', 'to': ['C']}])
        self.assertIn("block 's': a summing point takes two or three signals, this one 1", text)

    def test_minus_is_one_sign_however_it_is_written(self):
        model, _ = block.check(copy.deepcopy(LOOP))
        self.assertEqual(model['signals'][4]['sinks'][0]['sign'], '\u2212')


class Placement(unittest.TestCase):
    def test_the_forward_path_runs_left_to_right_on_one_line(self):
        _, layout, _ = drawn()
        self.assertEqual(layout.chains, [['s', 'C', 'G']])
        xs = [layout.nodes[n].x for n in layout.chains[0]]
        self.assertEqual(xs, sorted(xs))
        self.assertEqual(len({layout.nodes[n].y for n in layout.chains[0]}), 1)

    def test_a_block_on_the_return_stands_below_and_faces_back(self):
        _, layout, _ = drawn()
        sensor = layout.nodes['H']
        self.assertEqual(layout.vias, ['H'])
        self.assertGreater(sensor.y, layout.nodes['G'].y + layout.nodes['G'].hh)
        self.assertTrue(sensor.reversed)
        self.assertLess(layout.nodes['s'].x, sensor.x)
        self.assertLess(sensor.x, layout.nodes['G'].x + layout.nodes['G'].hw)

    def test_the_return_enters_the_summing_point_from_below_with_its_sign(self):
        _, layout, _ = drawn()
        heads = {(h['to'], h['sign']): h for h in layout.heads}
        self.assertEqual(heads[('s', '+')]['dir'], (1, 0))            # the input, from the left
        self.assertEqual(heads[('s', '\u2212')]['dir'], (0, -1))     # the return, upwards

    def test_all_blocks_have_one_height(self):
        for name, document in block.examples().items():
            _, layout, _ = drawn(document)
            self.assertEqual(len({n.hh for n in layout.nodes.values() if n.kind != 'sum'}), 1,
                             name)

    def test_two_paths_lie_on_two_lines_with_the_links_between(self):
        _, layout, _ = drawn(block.examples()['block_dq_current_control'])
        self.assertEqual([c[0] for c in layout.chains], ['sum_d', 'sum_q'])
        d, q = layout.nodes['sum_d'].y, layout.nodes['sum_q'].y
        for name in ('wl_d', 'wl_q'):
            self.assertTrue(d < layout.nodes[name].y < q)

    def test_an_element_on_no_forward_path_stands_beside_what_it_connects(self):
        import json
        with open(os.path.join(ROOT, 'tests', 'fixtures', 'diagrams',
                               'block_anti_windup.json'), encoding='utf-8') as fh:
            _, layout, _ = drawn(json.load(fh))
        self.assertEqual(layout.vias, ['s3', 'Kt'])              # a summing point among them
        row = layout.nodes['I'].y
        for name in ('s3', 'Kt'):
            node = layout.nodes[name]
            self.assertTrue(layout.nodes['s2'].x <= node.x <= layout.nodes['sat'].x + 6, name)
            self.assertLess(node.y - row, 16, name)              # in the lane just below

    def test_the_upper_of_two_paths_returns_above_itself(self):
        _, layout, _ = drawn(block.examples()['block_dq_current_control'])
        heads = {(h['to'], h['sign']): h for h in layout.heads}
        self.assertEqual(heads[('sum_d', '\u2212')]['dir'], (0, 1))      # from above, downwards
        self.assertEqual(heads[('sum_q', '\u2212')]['dir'], (0, -1))     # from below, upwards
        top = layout.nodes['sum_d'].y
        d_return = [p for route in layout.paths[4] for p in route]
        self.assertLess(min(y for _, y in d_return), top - 2)

    def test_gain_and_limiter_are_drawn_as_their_own_shapes(self):
        model, layout, svg = drawn(block.examples()['block_limiter_and_gain'])
        ids = canvas.by_id(canvas.parse(svg))
        self.assertEqual(len(canvas.points_of(ids['block-4'])), 3)          # a triangle
        tip = canvas.points_of(ids['block-4'])[2]
        self.assertLess(tip[0], canvas.points_of(ids['block-4'])[0][0])     # pointing back
        self.assertEqual(block_check.read_back(model, svg)[0], [])
        self.assertIn("block 'k': a gain takes one signal, this one 2", '\n'.join(block.check({
            'version': 1, 'diagram': 'block',
            'blocks': [{'name': 'k', 'kind': 'gain'}],
            'signals': [{'from': None, 'to': ['k']}, {'from': None, 'to': ['k']},
                        {'from': 'k', 'to': [None]}]})[1]))

    def test_ports_are_part_of_the_form_and_refused_in_this_version(self):
        text = problems_of(signals=LOOP['signals'][:4] + [
            {'from': {'block': 'H', 'port': 'q'}, 'to': [{'block': 's', 'sign': '-'}]}])
        self.assertIn('names a port; ports of a block are not drawn in this version', text)

    def test_names_are_clear_of_blocks_lines_and_each_other(self):
        for name, document in block.examples().items():
            with self.subTest(name):
                _, layout, _ = drawn(document)
                boxes = list(layout.names.values())
                for i, a in enumerate(boxes):
                    for b in boxes[i + 1:]:
                        self.assertFalse(block._overlap(a, b))
                    for node in layout.nodes.values():
                        self.assertFalse(block._overlap(a, tuple(v * block.G for v in node.box())))


class ReadBack(unittest.TestCase):
    def test_a_faithful_drawing_passes_and_says_what_was_checked(self):
        model, _, svg = drawn()
        faults, checked = block_check.read_back(model, svg)
        self.assertEqual(faults, [])
        self.assertEqual(checked['signals'], 5)
        self.assertEqual(checked['arrowheads'], 6)
        self.assertEqual(checked['signs'], 2)
        self.assertEqual(checked['names_on_their_arrow'], 5)

    def _spoil(self, pattern, replacement):
        model, _, svg = drawn()
        spoiled, n = re.subn(pattern, replacement, svg, count=1, flags=re.S)
        self.assertEqual(n, 1, pattern)
        return '\n'.join(block_check.read_back(model, spoiled)[0])

    def test_a_wrong_sign_is_found(self):
        text = self._spoil(r'(class="sign"><tspan[^>]*>)\u2212', r'\1+')
        self.assertIn("the signal from 'H'", text.replace("signal 'y_m'", "the signal from 'H'"))
        self.assertIn('described from H to s (\u2212); drawn from H to s (+)', text)

    def test_a_missing_sign_is_found(self):
        text = self._spoil(r'<text [^>]*class="sign">.*?</text>', '')
        self.assertIn("carries no sign", text)

    def test_a_missing_arrowhead_is_found(self):
        text = self._spoil(r'(<g id="signal-3">.*?)<path [^>]*class="head" />', r'\1')
        self.assertIn("signal 'y': described from G to", text)

    def test_a_missing_dot_disconnects_the_branch(self):
        text = self._spoil(r'<circle [^>]*class="dot" />', '')
        self.assertRegex(text, 'a line ends on another line|lines part at')

    def test_an_arrow_led_to_the_wrong_block_is_found(self):
        # the head of 'u' moved off G's edge: it now ends in the open
        text = self._spoil(r'(<g id="signal-2">.*?<path d="M )([-\d.]+)(,[-\d.]+ L [-\d.]+,[-\d.]+ '
                           r'L [-\d.]+,[-\d.]+ Z"[^>]*class="head")',
                           lambda m: f'{m.group(1)}{float(m.group(2)) - 1.0}{m.group(3)}')
        self.assertIn("signal 'u': described from C to G; drawn from C to out of the diagram",
                      text)

    def test_an_extra_arrow_is_found(self):
        text = self._spoil(r'(<g id="signal-0">)',
                           r'\1<path d="M 1,1 L 2,1" class="signal" style="fill:none" />')
        self.assertIn('a drawn signal has 2 beginnings', text)

    def test_a_name_on_the_wrong_arrow_is_found(self):
        model, layout, svg = drawn()
        ids = canvas.by_id(canvas.parse(svg))
        u, y = ids['signal-name-2'], ids['signal-name-3']
        swapped = svg.replace(f'x="{u.get("x")}" y="{u.get("y")}"', 'x="@" y="@"') \
            .replace(f'x="{y.get("x")}" y="{y.get("y")}"', f'x="{u.get("x")}" y="{u.get("y")}"') \
            .replace('x="@" y="@"', f'x="{y.get("x")}" y="{y.get("y")}"')
        text = '\n'.join(block_check.read_back(model, swapped)[0])
        self.assertIn("the name of signal 'u' stands nearer to another arrow", text)

    def test_every_try_from_the_fixtures_reads_back(self):
        folder = os.path.join(ROOT, 'tests', 'fixtures', 'diagrams')
        names = sorted(n for n in os.listdir(folder) if n.startswith('block_'))
        self.assertEqual(len(names), 12)
        import json
        for name in names:
            with self.subTest(name):
                with open(os.path.join(folder, name), encoding='utf-8') as fh:
                    model, _, svg = drawn(json.load(fh))
                self.assertEqual(block_check.read_back(model, svg)[0], [])


class Router(unittest.TestCase):
    def grid(self):
        grid = Grid((0, 0, 20, 20))
        grid.lay(1, [(0, 5), (20, 5)])
        return grid

    def test_a_route_crosses_another_line_straight_and_never_runs_along_it(self):
        grid = self.grid()
        route = grid.route(2, {(10, 0)}, (10, 10))
        self.assertEqual(route, [(10, 0), (10, 10)])
        route = grid.route(2, {(2, 5 - 1)}, (18, 5 - 1))
        self.assertTrue(all(y != 5 for _, y in route))

    def test_a_route_cannot_end_or_bend_on_another_line(self):
        grid = self.grid()
        self.assertIsNone(grid.route(2, {(10, 0)}, (10, 5)))
        grid.block((0, 6, 9, 20))
        grid.block((11, 6, 20, 20))
        self.assertEqual(grid.route(2, {(10, 0)}, (10, 12)), [(10, 0), (10, 12)])

    def test_a_further_route_of_one_signal_may_start_anywhere_on_it(self):
        grid = self.grid()
        route = grid.route(1, set(grid.trees[1]), (7, 9))
        self.assertEqual(route, [(7, 5), (7, 9)])

    def test_bodies_are_not_entered(self):
        grid = Grid((0, 0, 10, 10))
        grid.block((4, 0, 6, 8))
        route = grid.route(1, {(0, 2)}, (10, 2))
        self.assertTrue(all(not (4 <= x <= 6 and y <= 8) for x, y in route))


class Editions(TempDir):
    def test_a_path_too_long_for_a_column_runs_top_to_bottom(self):
        path = self.write('b.json', block.examples()['block_cascaded_speed_current'])
        status, report = run_json('render', path, '-o', self.dir, '--narrow')
        self.assertEqual(status, 0)
        self.assertEqual(report['narrow']['flow'], 'top to bottom')
        self.assertGreaterEqual(report['narrow']['text_px'], 11.0)
        self.assertEqual(report['read_back']['status'], 'passed')
        model, layout, svg = drawn(block.examples()['block_cascaded_speed_current'],
                                   downwards=True)
        ys = [layout.nodes[n].y for n in layout.chains[0]]
        self.assertEqual(ys, sorted(ys))
        self.assertEqual(block_check.read_back(model, svg)[0], [])

    def test_layout_score_is_reported_and_a_poor_layout_is_not_written(self):
        from unittest import mock
        path = self.write('b.json', LOOP)
        _, report = run_json('render', path, '-o', self.dir)
        layout = report['layout']
        self.assertEqual(layout['overall_score'], 100)
        self.assertEqual(set(layout['measured']), {'wire_to_forward_path', 'bends_per_arrow',
                                                   'crossings', 'empty_share'})
        total, parts, reasons = block.score({'wire_to_forward_path': 5.2, 'bends_per_arrow': 0.9,
                                             'crossings': 3, 'empty_share': 0.7})
        self.assertLess(total, block.SCORE_FLOOR)
        self.assertIn('its arrows are 5.2 times as long as its forward paths', reasons[0])
        self.assertIn('3 arrow(s) cross', reasons[0])
        with mock.patch.object(block.Layout, 'measure', return_value={
                'wire_to_forward_path': 5.2, 'bends_per_arrow': 0.9, 'crossings': 3,
                'empty_share': 0.7}):
            status, report = run_json('render', path, '-o', self.dir, '--name', 'poor')
            self.assertEqual(status, 1)
            self.assertFalse(report['layout']['acceptable'])
            self.assertEqual(report['read_back']['status'], 'passed')
            self.assertNotIn('poor.svg', os.listdir(self.dir))
            status, report = run_json('render', path, '-o', self.dir, '--name', 'poor',
                                      '--force-layout')
            self.assertEqual(status, 0)
            self.assertTrue(report['layout']['forced'])

    def test_narrow_text_is_at_least_eleven_pixels_or_the_edition_is_refused(self):
        for name, document in block.examples().items():
            path = self.write(name + '.json', document)
            status, report = run_json('render', path, '-o', self.dir, '--narrow')
            self.assertEqual(status, 0, name)
            self.assertGreaterEqual(report['narrow']['text_px'], 10.95, name)
        status, report = run_json('render', path, '-o', self.dir, '--width-px', '120')
        self.assertEqual(status, 1)
        self.assertRegex(report['error'], 'under 11 px|no free place')

    def test_a_short_path_stays_left_to_right(self):
        path = self.write('b.json', LOOP)
        _, report = run_json('render', path, '-o', self.dir, '--narrow')
        self.assertEqual(report['narrow']['flow'], 'left to right')

    def test_light_style_changes_colours_only(self):
        model, _ = block.check(copy.deepcopy(LOOP))
        plain = block.draw(block.Layout(model))
        light = block.draw(block.Layout(model), 'light')
        geometry = lambda svg: re.findall(r' d="[^"]+"| cx="[^"]+"| x="[^"]+"', svg)
        self.assertEqual(geometry(plain), geometry(light)[1:])
        self.assertNotIn('#000000', light)
        self.assertEqual(block_check.read_back(model, light)[0], [])

    def test_report_form_and_nothing_written_on_failure(self):
        from unittest import mock
        model, _ = block.check(copy.deepcopy(LOOP))
        with mock.patch.object(block_check, 'read_back', return_value=(['made up'], {})):
            report = block.render(model, self.dir, 'x')
        self.assertEqual(report['status'], 'failed')
        self.assertEqual(os.listdir(self.dir), ['x.report.json'])
        report = block.render(model, self.dir, 'y')
        self.assertEqual(report['diagram'], 'block')
        self.assertEqual(report['description']['signals'], 5)
        self.assertEqual(report['layout']['forward_paths'], [['s', 'C', 'G']])


class TrackedBlockDrawings(unittest.TestCase):
    def test_every_example_reads_back_and_matches_its_tracked_drawing(self):
        examples = block.examples()
        self.assertEqual(len(examples), 5)
        for name, document in examples.items():
            with self.subTest(name):
                model, _, svg = drawn(document)
                self.assertEqual(block_check.read_back(model, svg)[0], [])
                with open(os.path.join(ROOT, 'out', name + '.svg'), 'rb') as fh:
                    self.assertEqual(svg.encode('utf-8'), fh.read().replace(b'\r\n', b'\n'))


if __name__ == '__main__':
    unittest.main()
