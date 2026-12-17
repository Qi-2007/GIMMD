import importlib.util
import json
from pathlib import Path
import struct
import tempfile
import unittest


_spec = importlib.util.spec_from_file_location('ornament_preview',
    Path(__file__).resolve().parents[1] / 'scripts' / 'ornament_preview.py')
preview = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(preview)


class PreviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'preview.glb'
        # Two connected faces at the left anchor, one straddling the right anchor
        # (all its corners outside the sphere), two far-away ornament faces.
        self.base = [(99, 99, 99), (.01, 0, .02), (.03, 0, .02), (.03, .02, .02), (.01, .02, .02),
                     (6, 0, 1), (7, 0, 1), (1.6, -.4, -.1), (2.4, -.4, -.1), (2, .8, -.1),
                     (4, 0, .7), (4.2, 0, .7), (4, .2, .7), (4.2, .2, .7)]
        self.stretch = [(x + i / 13, y - .3, z * 1.6) for i, (x, y, z) in enumerate(self.base)]
        self.correct = [(x - i / 17, y + .4, z - i / 23) for i, (x, y, z) in enumerate(self.stretch)]
        self.faces = [(3, 1, 2), (1, 5, 6), (4, 1, 3), (8, 9, 7), (10, 11, 12), (12, 11, 13)]
        self.args = dict(baseline=self.base, stretched=self.stretch, corrected=self.correct,
                         indices=[i for face in self.faces for i in face],
                         centers_lr=[(0, 0, 0), (2, 0, -.1)], ornament_ids=range(10, 14))

    def read_glb(self):
        data = self.path.read_bytes()
        self.assertEqual(struct.unpack_from('<4sII', data), (b'glTF', 2, len(data)))
        length, tag = struct.unpack_from('<I4s', data, 12)
        self.assertEqual((tag, length % 4), (b'JSON', 0))
        text = data[20:20 + length].decode('utf-8')
        doc, end = json.JSONDecoder().raw_decode(text)
        self.assertEqual(text[end:], ' ' * (-end % 4))
        offset = 20 + length
        size, tag = struct.unpack_from('<I4s', data, offset)
        binary = data[offset + 8:]
        self.assertEqual((tag, size, size % 4), (b'BIN\0', len(binary), 0))
        used = doc['buffers'][0]['byteLength']
        self.assertEqual(size - used, -used % 4)
        self.assertEqual(binary[used:], bytes(size - used))
        self.assertNotIn('uri', doc['buffers'][0])
        self.assertEqual(doc['asset']['version'], '2.0')

        def rows(accessor):
            a = doc['accessors'][accessor]
            v = doc['bufferViews'][a['bufferView']]
            fmt = struct.Struct('<' + {'SCALAR': '1', 'VEC3': '3', 'VEC4': '4'}[a['type']] +
                                {5121: 'B', 5123: 'H', 5125: 'I', 5126: 'f'}[a['componentType']])
            self.assertEqual(v['buffer'], 0)
            start = v.get('byteOffset', 0) + a.get('byteOffset', 0)
            self.assertEqual(start % 4, 0)
            stop = v.get('byteOffset', 0) + v['byteLength']
            self.assertLessEqual(stop, used)
            self.assertEqual(start + a['count'] * fmt.size, stop)
            result = list(fmt.iter_unpack(binary[start:stop]))
            if a['type'] == 'VEC3':
                columns = list(zip(*result))
                self.assertEqual(a['min'], list(map(min, columns)))
                self.assertEqual(a['max'], list(map(max, columns)))
            return result

        return doc, rows

    def test_drawn_triangles_and_morph_endpoints(self):
        preview.write_glb(self.path, **self.args)
        doc, rows = self.read_glb()
        scene = doc['scenes'][doc['scene']]
        node = doc['nodes'][scene['nodes'][0]]
        mesh = doc['meshes'][node['mesh']]
        self.assertEqual(mesh['extras']['targetNames'], ['Original 1.6', 'Upper mount correction 1.6'])
        self.assertEqual(node.get('weights', mesh['weights']), [0, 1])
        prim, = mesh['primitives']
        self.assertEqual(prim.get('mode', 4), 4)
        mat = doc['materials'][prim['material']]
        self.assertTrue(mat['doubleSided'])
        self.assertEqual(mat['pbrMetallicRoughness']['metallicFactor'], 0)
        pos = rows(prim['attributes']['POSITION'])
        color_accessor = prim['attributes']['COLOR_0']
        colors = rows(color_accessor)
        self.assertTrue(doc['accessors'][color_accessor]['normalized'])
        deltas = [rows(t['POSITION']) for t in prim['targets']]
        self.assertEqual(len(deltas), 2)
        indices = [i for (i,) in rows(prim['indices'])]
        expected = [i for f in self.faces[:1] + self.faces[2:] for i in (f[0], f[2], f[1])]
        self.assertEqual(len(indices), len(expected))
        self.assertEqual(set(indices), set(range(len(set(expected)))))
        self.assertEqual(len(set(expected)), len(pos))
        self.assertTrue(all(len(a) == len(pos) for a in [colors, *deltas]))
        by_group = {True: set(), False: set()}
        for src, slot in zip(expected, indices):
            by_group[src in self.args['ornament_ids']].add(colors[slot])
            for weights, pose in [((0, 0), self.base), ((1, 0), self.stretch), (mesh['weights'], self.correct)]:
                x, y, z = pose[src]
                for axis, want in enumerate((x, y, -z)):
                    got = pos[slot][axis] + sum(w * d[slot][axis] for w, d in zip(weights, deltas))
                    self.assertAlmostEqual(got, want, delta=5e-7)
        self.assertEqual([len(s) for s in by_group.values()], [1, 1])
        self.assertTrue(by_group[True].isdisjoint(by_group[False]))

    def test_coincident_vertices_are_not_welded(self):
        # Distinct source IDs at one position have different baked endpoints.
        self.base[4] = self.base[2]
        preview.write_glb(self.path, **self.args)
        doc, rows = self.read_glb()
        prim = doc['meshes'][0]['primitives'][0]
        indices = rows(prim['indices'])
        a, = indices[1]  # source 2
        b, = indices[3]  # source 4
        self.assertNotEqual(a, b)
        pos = rows(prim['attributes']['POSITION'])
        self.assertEqual(pos[a], pos[b])
        delta = rows(prim['targets'][1]['POSITION'])
        self.assertNotEqual(delta[a], delta[b])

    def test_invalid_inputs_not_written(self):
        for override in [dict(corrected=self.correct[:-1]), dict(stretched=[(float('nan'), 0, 0)] + self.stretch[1:]),
                         dict(corrected=self.correct[:-1] + [(0, 0)]), dict(indices=[0, 1]), dict(indices=[-1, 1, 2]),
                         dict(indices=[1, 2, len(self.base)]), dict(indices=[True, 1, 2]), dict(ornament_ids=[len(self.base)]),
                         dict(ornament_ids=[1]), dict(radius=0), dict(radius=float('inf')), dict(centers_lr=[(0, 0, 0)]),
                         dict(indices=[1, 5, 6]), dict(corrected=self.correct[:-1] + [(1e40, 0, 0)])]:
            with self.subTest(override=override):
                with self.assertRaises(ValueError):
                    preview.write_glb(self.path, **{**self.args, **override})
                self.assertFalse(self.path.exists())


if __name__ == '__main__':
    unittest.main()
